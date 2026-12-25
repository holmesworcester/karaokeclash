"""Rebuild private timing sidecars from the installed recordings. No media edits."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from hashlib import file_digest
import json
import os
from pathlib import Path
import threading

from recording_timing import analyze, attacks, publish, read_timing, timing_path

local = threading.local()


def measure(path):
    if not hasattr(local, "tracker"):
        from downbeats import BeatTracker
        local.tracker = BeatTracker()
    return local.tracker.measure(path)


def playlist_input(folder, root):
    source = json.loads((folder/"source.json").read_bytes())
    data = json.loads((folder/"analysis.json").read_bytes())
    path = root/"private/playlist-masters"/source["manifest"]["file"]
    with path.open("rb") as f:
        if file_digest(f, "sha256").hexdigest() != source["sha256"]:
            raise ValueError(f"Master changed for {folder.name}")
    return (source["seconds"], data["downbeats"], source["sha256"],
            data["extraction"]["detectedGrid"], path, 0)


def legacy_input(zone, entry):
    from song_builder_audio import _edition, _find_stems
    root = zone.parent.parent
    data, cut = _edition(zone, entry["id"])
    name = data.get("key", entry["id"])
    stems, _ = _find_stems(root, name, cut)
    path = Path(stems["drums"]).with_name("backing.wav")
    master = root/"private/linux-four/sources"/name.split("/")[0]/"master.webm"
    # Only accept an album master if it has the exact edition length and a
    # synchronous backing. Otherwise analyze the desk backing for review only.
    start = cut.get("start", 0)
    if "/" in name and master.is_file() and same_recording(master, path, start+cut["seconds"]):
        path = master
    return cut["seconds"], cut["bars"], [name,start], None, path, start


def same_recording(master, backing, seconds):
    import numpy as np
    import subprocess
    def decode(path):
        return np.frombuffer(subprocess.check_output(
            ["ffmpeg","-nostdin","-v","error","-i",str(path),"-map","0:a:0","-ar","4000",
             "-ac","1","-f","f32le","-"]),"<f4")
    a,b = decode(master), decode(backing)
    if max(abs(len(t)/4000-seconds) for t in (a,b))>.15:
        return False
    size = min(len(a),len(b))
    scores = [np.corrcoef(a[i:i+32000], b[i:i+32000])[0,1] for i in range(0,size-32000,32000)
              if np.std(b[i:i+32000])>.001]
    return bool(scores and np.median(scores) > .5)


def rebuild(zone, entry, output):
    key = entry["id"]
    path = output/(key+".json")
    legacy = not entry.get("playlist")
    if legacy:
        fields = legacy_input(zone,entry)
    else:
        root = zone.parent.parent
        fields = playlist_input(root/"private/playlist-extraction/recordings"/key[9:], root)
    seconds, bars, identity, raw, audio, offset = fields
    if raw is None:
        obs = measure(audio)
        raw = dict(obs, beats=[t-offset for t in obs["beats"]], downbeats=[t-offset for t in obs["downbeats"]])
    peaks = attacks(audio) - offset
    old = read_timing(timing_path(zone,key), seconds, bars, identity, for_review=True)
    result = analyze(seconds,bars,identity,raw,peaks,legacy=legacy,review=old and old.get("review"))
    result.update(source=audio.name, seconds=seconds, offset=offset,
                  detected=raw["beats"], evidence=peaks.round(4).tolist())
    if old and old.get("history"):
        result["history"] = old["history"]
    if not path.exists() or result != json.loads(path.read_bytes()):
        publish(path, result)
    return key, len(result["changes"]), Counter(result["status"])


def main():
    from song_builder_playlist import FinishedRecordings
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,default=os.environ.get("KARAOKE_DATA","/mnt/storage/holmes-karaoke"))
    parser.add_argument("--output",type=Path)
    parser.add_argument("--workers",type=int,default=3)
    args = parser.parse_args()
    zone = args.data/"tracks/midi-zone"
    target = args.output or args.data/"private/recording-timing"
    entries = FinishedRecordings.for_zone(zone).library()
    from song_builder_store import VersionStore
    db = args.data/"private/song-builder/versions.sqlite3"
    saved = {s["song"] for s in VersionStore(db,read_only=True).list_versions()} if db.is_file() else set()
    entries.sort(key=lambda e:e["id"] not in saved)
    done, updated, bars = 0, 0, Counter()
    with ThreadPoolExecutor(args.workers) as pool:
        for i,(key,edits,counts) in enumerate(pool.map(lambda row:rebuild(zone,row,target),entries),1):
            done += edits
            updated += bool(edits)
            bars.update(counts)
            if key in saved or i%50==0:
                print(i, key, edits, dict(counts),flush=True)
    print(len(entries), "recordings", updated, "repaired grids", done, "repairs",dict(bars))


if __name__ == "__main__":
    main()
