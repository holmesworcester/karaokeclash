"""Measure what the recorded singer does with the pitch, so that a live mic can be tuned to it.

    python3 linux-four/lead_pitch.py RECORDING_FOLDER [LIBRARY_SONG_FOLDER ...]
    python3 linux-four/lead_pitch.py --library [--workers 3]

The first folder has the guide stem. Every folder's analysis.json gets the same `leadPitch`.
`--library` measures every vocal that has none yet, then writes them all in one go. An interrupted
run carries on where it stopped.
"""
import argparse
from collections import defaultdict
from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

STEP_MS = 10  # At 6 Hz of vibrato, a straight line between two points is within a cent or two.
HOLD, REACH = 1.5, .5  # Seconds a phrase is held for a late singer, and offered to an early one.
SOURCE = "Guide stem / RMVPE, checked against WORLD"


def runs(mask):
    edges = np.flatnonzero(np.diff(np.r_[0, np.asarray(mask, dtype=int), 0]))
    return list(zip(edges[::2], edges[1::2]))


def curve(pitch):
    """The fractional MIDI note of every step, for the engine. NaN leaves the mic to the key.

    A live singer is never exactly on the record. A phrase is held after it ends, and its first
    note is ready before it starts. In a short rest the two meet halfway."""
    if not pitch:
        return np.empty(0, "f4")
    if pitch.get("stepMs") != STEP_MS:
        raise ValueError(f"Expected a pitch every {STEP_MS} ms")
    notes = np.array([np.nan if c is None else c / 100 for c in pitch["cents"]], dtype="f4")
    phrases, result = runs(np.isfinite(notes)), notes.copy()
    hold, reach = (round(s * 1000 / STEP_MS) for s in (HOLD, REACH))
    for (first, end), (after, _) in zip(phrases, [*phrases[1:], (len(notes) + hold, 0)]):
        result[end:min(end + hold, (end + after) // 2)] = np.median(notes[max(first, end - 5):end])
    for (_, before), (first, end) in zip([(-reach, -reach), *phrases], phrases):
        result[max(0, first - reach, (before + first) // 2):first] = np.median(notes[first:min(end, first + 5)])
    return result


def cleaned(hz, strength, other, floor=.3):
    """Cents of the frames that carry a sung pitch. `other` is a second tracker on the same clock."""
    notes = 69 + 12 * np.log2(np.where(hz > 0, hz, np.nan) / 440)
    second = 69 + 12 * np.log2(np.where(other > 0, other, np.nan) / 440)
    keep = np.isfinite(notes) & (strength > floor)
    # An octave disagreement is a tracker's mistake and not a note anybody sang.
    keep &= ~(np.abs(notes - second) > 7)
    # Bridge the few frames a tracker loses inside a held note, then drop specks.
    good = runs(keep)
    for (_, a), (b, _) in zip(good, good[1:]):
        if b - a <= 4 and abs(notes[b] - notes[a-1]) < 1.5:
            notes[a:b] = np.interp(np.arange(a, b), (a-1, b), (notes[a-1], notes[b]))
            keep[a:b] = True
    for a, b in runs(keep):
        if b - a < 8:
            keep[a:b] = False
    return [round(float(100 * n)) if k else None for n, k in zip(notes, keep)]


def track(jobs):
    """Write the cents of each [guide, output]. One bad recording must not stop the others.

    RMVPE hears through reverb and leaking instruments. WORLD catches its octave errors."""
    from concurrent.futures import ProcessPoolExecutor
    import torch
    root = Path(os.environ["KARAOKE_RVC"])
    sys.path[:0] = [str(root / "deps"), str(root / "rvc"), str(root / "rvc/infer")]
    os.chdir(root / "rvc")
    from rmvpe import RMVPE
    torch.set_num_threads(6)
    model = RMVPE(str(root / "models/rmvpe.pt"), False, "cpu")
    with ProcessPoolExecutor(6) as pool:
        for guide, output in zip(jobs[::2], jobs[1::2]):
            try:
                cents = heard(guide, model, pool)
            except Exception as exc:
                print(f"{guide}: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
                continue
            part = Path(output + ".part")
            part.write_text(json.dumps(cents))
            part.replace(output)
            print(f"{guide}: {sung_seconds(cents):.0f} s of sung pitch", flush=True)


def heard(guide, model, pool):
    pcm = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-i", guide, "-ac", "1", "-ar", "16000",
                                   "-f", "f32le", "-"])
    x = np.frombuffer(pcm, "<f4")
    second = 16000
    pieces = [(x[max(0, a - second):a + 31 * second].astype(float), a and 1.) for a in range(0, len(x), 30 * second)]
    other = pool.map(_world, pieces)
    mel = model.extract_mel(x.copy())
    frames, size, pad = mel.shape[-1], 2048, 64
    parts = []
    for a in range(0, frames, size):
        lo = max(0, a - pad)
        hidden = model.mel2hidden(mel[:, :, lo:min(frames, a + size + pad)]).squeeze(0).numpy()
        parts.append(hidden[a-lo:a-lo+min(size, frames - a)])
    salience = np.concatenate(parts)
    hz = model.decode(salience, thred=.03)
    other = np.concatenate(list(other))
    n = min(len(hz), len(other))
    return cleaned(hz[:n], salience[:n].max(1), other[:n])


def _world(piece):
    import pyworld
    x, skip = piece
    hz, times = pyworld.harvest(x, 16000, f0_floor=65, f0_ceil=1100, frame_period=STEP_MS)
    hz = pyworld.stonemask(x, hz, times, 16000)
    first = round(skip * 1000 / STEP_MS)
    return hz[first:first + min(30 * 1000 // STEP_MS, len(hz) - first)]


def sung_seconds(cents):
    return sum(c is not None for c in cents) * STEP_MS / 1000


def measure(guides, folder, workers=1):
    """Run the trackers in the analysis environment. Each guide's cents go to its own file in `folder`."""
    voices = data_folder() / "private/voice-transform"
    python = os.environ.get("KARAOKE_ANALYSIS_PYTHON", voices / "env/bin/python")
    env = dict(os.environ, KARAOKE_RVC=os.environ.get("KARAOKE_RVC", str(voices / "framework-rvc")),
               CUDA_VISIBLE_DEVICES="", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    env.pop("PYTHONPATH", None)
    # The longest first, so that the workers finish together.
    guides = sorted(guides.items(), key=lambda row: -Path(row[1]).stat().st_size)
    shares = [guides[i::workers] for i in range(min(workers, len(guides)))]
    running = [subprocess.Popen([python, Path(__file__).resolve(), "--track", *(
        str(p) for name, guide in share for p in (Path(guide).resolve(), Path(folder).resolve() / f"{name}.json"))],
        env=env) for share in shares]
    return [worker.wait() for worker in running]


def measured(guides):
    """The pitch of each guide in which somebody sings. A song plays without one, so an instrumental or a
    missing analysis environment never stops an import."""
    result = {}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            measure(guides, tmp)
            for name, guide in guides.items():
                path = Path(tmp) / f"{name}.json"
                cents = json.loads(path.read_bytes()) if path.is_file() else []
                if sung_seconds(cents):
                    result[name] = pitch_record(cents)
                else:
                    print(f"{guide}: No sung pitch, so Force to tune stays off", flush=True)
    except OSError as exc:
        print(f"The singer's pitch was not measured: {exc}", flush=True)
    return result


def data_folder():
    return Path(os.environ.get("KARAOKE_DATA", "/mnt/storage/holmes-karaoke"))


def pitch_record(cents):
    return dict(stepMs=STEP_MS, cents=cents, source=SOURCE)


def digest(path):
    with open(path, "rb") as audio:
        return file_digest(audio, "sha256").hexdigest()


def archived(guide):
    """The pitch of a saved version's own vocal. Its snapshot stays as it was saved."""
    path = Path(guide or "")
    if path.parent.name != "Media":
        return None
    record = path.parent.with_name("Pitch") / f"{path.name}.json"
    return json.loads(record.read_bytes()) if record.is_file() else None


def unmeasured(library, recordings, versions):
    """Every vocal without a pitch: its guide, the file its pitch belongs in, and which edition there."""
    from library_songs import SongFolders
    disk = SongFolders(library)
    disk.refresh()
    for path, error in disk.errors.items():
        print(f"{path}: {error}", file=sys.stderr)
    for key, (folder, item) in disk.items.items():
        if "editions" in item:
            for edition in item["editions"]:
                if edition.get("guide") and not edition.get("leadPitch"):
                    yield folder / edition["guide"], folder / "song.json", edition["id"]
        elif "analysis" in item:
            # A later import step starts from the recording's own folder, so it gets the pitch too.
            for place in (folder, recordings / key.removeprefix("playlist-")):
                path = place / item["analysis"]
                if place.is_dir() and path.is_file():
                    data = json.loads(path.read_bytes())
                    if not data.get("leadPitch") and data.get("lyricTiming", {}).get("method") != "Instrumental edition":
                        yield place / item["guide"], path, None
    for guide in versions:
        if archived(guide) is None:
            yield Path(guide), Path(guide).parent.with_name("Pitch") / f"{Path(guide).name}.json", None


def saved_vocals():
    """The lead vocal inside every saved version."""
    from song_builder_store import VersionStore, database_path
    from contextlib import closing
    store = VersionStore(database_path(), read_only=True)
    with closing(store.connect()) as db:
        versions = [row[0] for row in db.execute("SELECT id FROM versions")]
    leads = (store.sources(v)[store.read(v)["song"]].get("_stems", {}).get("guide") for v in versions)
    return sorted({guide for guide in leads if guide})


def write_pitches(path, pitches):
    """Add pitches to one file as it is now. Somebody may have edited it since it was measured."""
    from import_queue import save
    from karaoke_files import read_json, write_json
    if path.parent.name == "Pitch":
        path.parent.mkdir(exist_ok=True)
        return save(path, pitches[None])
    data = read_json(path)
    if None in pitches:
        return save(path, dict(data, leadPitch=pitches[None]))
    for edition in data["editions"]:
        if edition["id"] in pitches:
            edition["leadPitch"] = pitches[edition["id"]]
    write_json(path, data)


def measure_library(library, recordings, versions, work, workers):
    """Returns what could not be measured, with the reason."""
    from karaoke_files import stamp
    failed, places, guides = {}, defaultdict(list), {}
    for guide, path, edition in unmeasured(library, recordings, versions):
        if not guide.is_file():
            failed[guide] = "The guide stem is missing"
            continue
        name = digest(guide)
        guides[name] = guide
        places[name].append((guide, stamp(guide), path, edition))
    work.mkdir(parents=True, exist_ok=True)
    todo = {name: guide for name, guide in guides.items() if not (work / f"{name}.json").is_file()}
    print(f"{len(guides)} vocals without a pitch, {len(guides) - len(todo)} of them measured in an earlier run", flush=True)
    measure(todo, work, workers)
    writes = defaultdict(dict)
    for name, rows in places.items():
        result = work / f"{name}.json"
        cents = json.loads(result.read_bytes()) if result.is_file() else None
        for guide, seen, path, edition in rows:
            if cents is None:
                failed[guide] = "The trackers failed"
            elif not sung_seconds(cents):
                failed[guide] = "No sung pitch in the guide stem"
            elif stamp(guide) != seen:
                failed[guide] = "The guide stem changed while it was measured"
            else:
                writes[path][edition] = pitch_record(cents)
    for path, pitches in writes.items():
        try:
            write_pitches(path, pitches)
        except (OSError, ValueError, KeyError) as exc:
            failed[path] = str(exc)
    print(f"Wrote {sum(map(len, writes.values()))} pitches into {len(writes)} files", flush=True)
    return failed


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--track", nargs="+", metavar="GUIDE OUTPUT", help=argparse.SUPPRESS)
    parser.add_argument("--library", action="store_true", help="measure every vocal in the library that has no pitch")
    parser.add_argument("--workers", type=int, default=1, help="recordings measured at once, on up to 6 cores each")
    parser.add_argument("folders", nargs="*", type=Path)
    args = parser.parse_args()
    if args.track:
        track(args.track)
        return
    if args.library:
        import karaoke_files
        library = karaoke_files.root()
        if library is None:
            parser.error("No song library")
        failed = measure_library(library, data_folder() / "private/playlist-extraction/recordings", saved_vocals(),
                                 data_folder() / "private/lead-pitch", args.workers)
        for path, reason in failed.items():
            print(f"{path}: {reason}", file=sys.stderr)
        sys.exit(bool(failed))
    if not args.folders:
        parser.error("Name a recording folder")
    guide = next((args.folders[0] / name for name in ("guide.wv", "guide.wav") if (args.folders[0] / name).is_file()), None)
    if guide is None:
        parser.error(f"No guide stem in {args.folders[0]}")
    pitch = measured({"pitch": guide}).get("pitch")
    if pitch is None:
        sys.exit(1)
    for folder in args.folders:
        write_pitches(folder / "analysis.json", {None: pitch})
        print(f"{folder.name}: {sung_seconds(pitch['cents']):.0f} s of sung pitch")


if __name__ == "__main__":
    main()
