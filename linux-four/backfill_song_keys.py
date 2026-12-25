"""Backfill edition-specific recordings, then attach completed playlist measurements."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import time

from import_queue import read, save
from song_key import METHOD, KeyDetector, apply_detection, audio_stamp, cached_measurement, migrate_midi_key


def short_cut_key(observation, master, recording_id):
    """A two-second drum pickup can have too little tonal evidence to name the song."""
    sections = observation.get("sections", [])
    if (observation["key"] != "Unknown" or not sections or sections[-1]["endMs"] >= 8000
            or not master or master["key"] == "Unknown"):
        return observation
    return dict(observation, key=master["key"], confidence=master["confidence"],
                shortCutEstimate="Unknown", sourceRecording=recording_id,
                sections=[dict(s, key=master["key"], confidence=master["confidence"],
                               source="recording") if s["key"] == "Unknown" else s for s in sections])


def desk_import(manifest, detector):
    song = read(manifest)
    by_audio = {}
    for cut in song["cuts"]:
        audio = manifest.parent / cut["audio"] / "backing.wav"
        by_audio[cut["audio"]] = cached_measurement(audio, audio.with_suffix(".key.json"), detector,
                                             cut.get("downbeats", ()))
    # Fetch the latest hand edits after the expensive audio work.
    before = manifest.read_bytes()
    song = json.loads(before)
    cuts = song["cuts"]
    main = next((cut for cut in cuts if cut["id"] == "full"),
                max(cuts, key=lambda c: c["end"] - c["start"]))
    # Older imports can label a one-bar rehearsal splice "Full". Require
    # matching edition IDs before consulting the retained original recording.
    review = song.get("review")
    recording_id = review.get("recording") if isinstance(review, dict) else None
    source = manifest.resolve().parents[2] / "sources" / manifest.parent.name
    if (recording_id and by_audio[main["audio"]]["key"] == "Unknown"
            and (source/"master.info.json").is_file() and (source/"master.webm").is_file()
            and read(source/"master.info.json").get("id") == recording_id):
        master = cached_measurement(source/"master.webm", source/"master.key.json", detector)
        by_audio = {name: short_cut_key(value, master, recording_id) for name,value in by_audio.items()}
    observation = by_audio[main["audio"]]
    original = song.get("keyDetection", {})
    if (original.get("method") == METHOD and original.get("input") == "recording"
            and original.get("backingStamp") == observation["audioStamp"]):
        # The exact full mix used during import remains the best source.
        observation = {k: v for k, v in original.items() if k != "disagreesWith"}
    migrate_midi_key(song, manifest.parent, main.get("extraction", {}).get("rawMidi"))
    apply_detection(song, dict(observation, referenceCut=main["id"]))
    for cut in cuts:
        if cut is not main or cut.get("key"):
            # The runtime merges song then cut. Keep authored root keys inheritable.
            observation = dict(by_audio[cut["audio"]], referenceCut=cut["id"])
            if cut.get("key"):
                apply_detection(cut, observation)
            else:
                cut["keyDetection"] = observation
    if song != json.loads(before):
        if manifest.read_bytes() != before:
            raise ValueError(f"Manifest changed during backfill, retry {manifest}")
        save(manifest, song)


def desk(private, detector):
    for path in sorted((private/"linux-four/songs").glob("*/song.json")):
        desk_import(path, detector)
    for audio in sorted((private/"linux-four/playback").glob("*/backing.wav")):
        cached_measurement(audio, audio.with_suffix(".key.json"), detector)


def job_name(track, item):
    # The playlist driver identifies an edition by row, file and source ID.
    ident = hashlib.sha256((track+"\n"+item["file"]+"\n"+str(item.get("source_id"))).encode()).hexdigest()[:14]
    return re.sub(r"[^a-z0-9]+", "-", track.lower()).strip("-")[:80] + "--" + ident


def attach(job, item, observation):
    if not (job/"complete.json").is_file():
        return False
    # Never wait on or modify an in-flight extraction.
    with (job/".lease").open("a") as lease:
        try:
            fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        source = read(job/"source.json")
        manifest = source["manifest"]
        if (manifest["file"], manifest.get("source_id")) != (item["file"], item.get("source_id")):
            raise ValueError(f"Playlist edition mismatch: {job.name}")
        if source["sha256"] != observation["audioSha256"]:
            raise ValueError(f"Master differs from completed extraction: {job.name}")
        path = job / "analysis.json"
        data = read(path)
        before = {k: data.get(k) for k in ("key", "keySource", "keyDetection")}
        migrate_midi_key(data, job, data.get("extraction", {}).get("rawMidi"), batch=True)
        apply_detection(data, observation)
        if any(data.get(k) != value for k, value in before.items()):
            save(path, data)
    return True


def playlist(private, detector, *, only_finished=False, attached_stamps=None):
    if attached_stamps is None:
        attached_stamps = {}
    batch = private / "playlist-extraction"
    masters = private / "playlist-masters"
    output = private / "playlist-keys"
    output.mkdir(exist_ok=True)
    items = read(masters / "manifest.json")
    supplement = batch / "supplemental.json"
    if supplement.is_file():
        items = {**read(supplement), **items}
    entries = [(track, item, batch/"recordings"/job_name(track, item))
               for track, item in items.items() if item.get("status") == "ready"]
    entries.sort(key=lambda e: not (e[2]/"complete.json").is_file())
    attached = 0
    for track, item, job in entries:
        done = (job/"complete.json").is_file()
        if only_finished and not done:
            continue
        audio = masters / item["file"]
        cache = output / (job.name+".json")
        analysis = job / "analysis.json"
        if done and cache.is_file() and attached_stamps.get(job) == (audio_stamp(audio), audio_stamp(analysis), audio_stamp(cache)):
            attached += 1
            continue
        observation = cached_measurement(audio, cache, detector)
        if "audioSha256" not in observation:
            with audio.open("rb") as stream:
                observation["audioSha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
            if audio_stamp(audio) != observation["audioStamp"]:
                raise ValueError(f"Master changed during verification: {audio}")
            save(cache, observation)
        if done and attach(job, item, observation):
            attached_stamps[job] = (audio_stamp(audio), audio_stamp(analysis), audio_stamp(cache))
            attached += 1
    return attached, len(entries)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("private", type=Path)
    p.add_argument("--desk", action="store_true")
    p.add_argument("--playlist", action="store_true")
    p.add_argument("--follow", action="store_true", help="Recheck completed playlist jobs every minute")
    args = p.parse_args()
    if not (args.desk or args.playlist) or (args.follow and not args.playlist):
        p.error("select --desk and/or --playlist; --follow requires --playlist")
    os.nice(19)
    detector = KeyDetector()
    if args.desk:
        desk(args.private, detector)
    if args.playlist:
        attached_stamps = {}
        finished, total = playlist(args.private, detector, attached_stamps=attached_stamps)
        print(f"Attached {finished}/{total} playlist records", flush=True)
        while args.follow and finished < total:
            time.sleep(60)
            finished, total = playlist(args.private, detector, only_finished=True, attached_stamps=attached_stamps)
            print(f"Attached {finished}/{total} playlist records", flush=True)


if __name__ == "__main__":
    main()
