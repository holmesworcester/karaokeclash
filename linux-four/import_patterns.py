"""Analyze the imported MIDI on the accepted recording grid using the MIDI Zone detector."""
import json
from pathlib import Path
import subprocess

from midi_reference import read_parts


def midi_tracks(path):
    return [dict(name=p["name"] or f"Channel {p['channel'] + 1}", channel=p["channel"],
                 program=p["program"], notes=sorted(
                     [round(a * 1000), round(b * 1000), k, v] for a, b, k, v in p["notes"]))
            for p in read_parts(path)]


def recording_patterns(extraction, directory, bars, seconds):
    arrangements = []
    for version in ("rawMidi", "arrangementMidi"):
        if version in extraction:
            arrangements.append(dict(id=version, tracks=midi_tracks(directory / extraction[version])))
    tracks = []
    for ident, part in extraction.get("parts", {}).items():
        if "midi" in part:
            for track in midi_tracks(directory / part["midi"]):
                track["name"] = f"{part.get('label', ident)} · {track['name']}"
                tracks.append(track)
    if tracks:
        arrangements.append(dict(id="parts", tracks=tracks))
    if not arrangements:
        return None
    driver = Path(__file__).resolve().parents[1] / "midi-zone/import-patterns.mjs"
    payload = dict(bars=bars, seconds=seconds, arrangements=arrangements)
    run = subprocess.run(["node", driver], input=json.dumps(payload), text=True,
                         stdout=subprocess.PIPE, check=True)
    return json.loads(run.stdout)
