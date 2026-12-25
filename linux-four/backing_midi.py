"""Transcribe only the accompaniment. Keep the original score and vocal stem separate."""
import argparse
import concurrent.futures
import fcntl
import json
from pathlib import Path
import subprocess
import tempfile
import traceback

import mido

SCORE = "backing-only.mid"
OPTION = "backing-only"
LABEL = "Instruments from backing + separate vocals"


def publish(source, target):
    score = mido.MidiFile(source)
    if score.type != 1:
        raise ValueError("Expected Dettato multitrack MIDI")
    # Dettato can still infer a voice from a residual vocal or synth.
    score.tracks[:] = [t for t in score.tracks if t.name.strip().casefold() != "voice"]
    if not any(m.type == "note_on" and m.velocity for t in score.tracks for m in t):
        raise ValueError("Empty accompaniment")
    score.save(target)


def extract(stem):
    from scripted_song import model_command
    job = stem.parent
    output = job / SCORE
    with (job / ".backing-midi.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if output.exists():
            return
        print("Starting", job, flush=True)
        with tempfile.TemporaryDirectory(dir=job) as tmp:
            work = Path(tmp)
            wav = work / "bed.wav"
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", stem,
                            "-c:a", "pcm_f32le", wav], check=True)
            model_command(["-m", "dettato.cli", "--device", "cpu", wav, "-o", work])
            publish(work / "bed.mid", work / SCORE)
            (work / SCORE).replace(output)
        print("Published", job, flush=True)


def guide_path(zone, song_id):
    return zone.parent.parent / "private/backing-midi" / (song_id + ".json")


def legacy_inputs(zone):
    from song_builder_audio import catalog, _edition, _find_stems
    for entry in catalog(zone):
        data, cut = _edition(zone, entry["id"])
        stems, _ = _find_stems(zone.parent.parent, data["key"], cut)
        yield (Path(stems["drums"]).with_name("backing.wav"), stems.get("guide"),
               cut.get("start", 0), cut["seconds"], guide_path(zone, entry["id"]))


def prepare(stem, guide=None, start=0, seconds=None, target=None):
    if target and not target.exists():
        from dettato_voices import hear_voices
        events = hear_voices(guide, start, seconds) if guide else []
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            path = Path(tmp) / target.name
            path.write_text(json.dumps(events))
            path.replace(target)
    extract(stem)


def library(root):
    jobs = [(f,) for f in sorted((root / "private/playlist-extraction/recordings").glob("*/backing.wv"))
            if not (f.parent / SCORE).exists()]
    jobs += [job for job in legacy_inputs(root / "tracks/midi-zone")
             if not job[-1].exists() or not (job[0].parent / SCORE).exists()]
    return sorted(jobs, key=lambda job: ("found-love" not in job[0].parent.name,
                                         "chandelier" not in job[0].parent.name,
                                         "starships" not in job[0].parent.name))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stems", nargs="*", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--library", type=Path, help="KARAOKE_DATA directory")
    args = parser.parse_args()
    if not args.library and not args.stems:
        parser.error("Supply --library or backing stems")
    jobs = [(stem,) for stem in args.stems]
    if args.library:
        jobs.extend(library(args.library))
    print(f"{len(jobs)} backing MIDI jobs", flush=True)
    failed = []
    if any(len(job) > 1 for job in jobs):
        # Initialize the shared ONNX session once before the worker threads.
        from carrier import network
        network()
    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        tasks = {pool.submit(prepare, *job): job[0] for job in jobs}
        for task in concurrent.futures.as_completed(tasks):
            try:
                task.result()
            except Exception:
                traceback.print_exc()
                failed.append(str(tasks[task]))
    if failed:
        raise SystemExit("Failed: " + ", ".join(failed))


def lanes(path, start, seconds):
    """Place the whole backing's performed MIDI on the selected cut clock."""
    from midi_reference import read_parts
    parts, percussion = [], []
    for i, track in enumerate(read_parts(path, with_banks=True)):
        notes = [[max(0., a-start), min(seconds, b-start), k, v]
                 for a,b,k,v in track["notes"] if b > start and a < start+seconds]
        if notes:
            collection = percussion if track["channel"] == 9 else parts
            collection.append(dict(id=f"bed-{i}", label=track["name"], notes=sorted(notes),
                                   channel=track["channel"], bank=track["bank"], program=track["program"]))
    return parts, percussion


if __name__ == "__main__":
    main()
