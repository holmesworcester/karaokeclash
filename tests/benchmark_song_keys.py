"""Compare the installed detector and Essentia on labeled PCM, MIDI on matched editions."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess

import essentia.standard as es
import numpy as np

from song_key import KeyDetector, RATE, key_id
from midi_reference import read_parts

PROFILES = np.array([[6.35,2.23,3.48,2.33,4.38,4.09,2.52,5.19,2.39,3.66,2.29,2.88],
                     [6.33,2.68,3.52,5.38,2.6,3.53,2.54,4.75,3.98,2.69,3.34,3.17]])
KEYS = [f"{r} {m}" for m in ("major", "minor") for r in "C Db D Eb E F Gb G Ab A Bb B".split()]


def profile(chroma):
    if chroma.std() == 0:
        return "Unknown"
    scores = [np.corrcoef(chroma, np.roll(p, k))[0, 1] for p in PROFILES for k in range(12)]
    return KEYS[np.argmax(scores)]


def symbolic(path, beats):
    # Baseline one is the scripted import's duration/velocity-weighted note profile.
    # Baseline two quantizes the extracted score to a triad on each measured beat.
    intervals = np.zeros((len(beats)-1, 12))
    notes = np.zeros(12)
    for part in read_parts(path):
        if part["channel"] == 9:
            continue
        for a, b, pitch, velocity in part["notes"]:
            notes[pitch % 12] += (b-a) * velocity
            left = max(0, np.searchsorted(beats, a, "right")-1)
            right = min(len(intervals), np.searchsorted(beats, b))
            if left < right:
                overlap = np.minimum(b, beats[left+1:right+1]) - np.maximum(a, beats[left:right])
                intervals[left:right, pitch % 12] += velocity * overlap
    triads = np.array([np.roll(np.isin(np.arange(12), [0, third, 7]), k)
                       for third in (4, 3) for k in range(12)], dtype=float)
    chosen = np.argmax(intervals @ triads.T, axis=1)
    chords = np.sum(triads[chosen] * (np.diff(beats) * intervals.any(axis=1))[:, None], axis=0)
    return {"MIDI notes": profile(notes), "MIDI beat chords": profile(chords)}


def scored_chords(score):
    """Pool pitch classes from the desk's already extracted, timed chord events."""
    events = score["events"]
    chroma = np.zeros(12)
    for (start, pitches), (end, _) in zip(events, [*events[1:], (score["duration"], [])]):
        for pitch_class in {int(note) % 12 for note in pitches}:
            chroma[pitch_class] += max(0, end-start)
    return profile(chroma)


def relation(reference, predicted):
    r, m = key_id(reference)
    p = key_id(predicted)
    if p is None:
        return "unknown"
    delta = (p[0]-r) % 12
    if p[1] == m:
        if delta == 0:
            return "exact"
        if delta in (5, 7):
            return "fifth"
    elif delta == 0:
        return "parallel"
    elif delta == (9 if m == "major" else 3):
        return "relative"
    return "other"


def compare(inputs):
    detector = KeyDetector()
    extractors = {p: es.KeyExtractor(profileType=p, hpcpSize=36) for p in ("bgate", "edma", "temperley")}
    results = []
    for dataset, track, reference, audio, job in inputs:
        raw = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-i", audio,
                                       "-map", "0:a:0", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"])
        signal = np.frombuffer(raw, "<f4")
        predictions = {"madmom": detector.measure(audio)["key"]}
        for name, extractor in extractors.items():
            root, mode, _ = extractor(signal)
            predictions[name] = f"{root} {mode}"
        if dataset == "desk backing":
            doc = json.loads((job/"song.json").read_text())
            full = next(c for c in doc["cuts"] if c["id"] == "full")
            predictions["Rendered score chords"] = scored_chords(full["score"])
        elif job:
            grid = json.loads((job / "detected-bars.json").read_text())
            predictions.update(symbolic(job / "dettato-raw.mid", np.unique([0, *grid["beats"], len(signal)/RATE])))
        results.append(dict(dataset=dataset, track=track, reference=reference, predictions=predictions))
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio", type=Path, help="Folder with GTZAN genre.NNNNN.wav clips")
    p.add_argument("labels", type=Path, help="Schreiber and Müller gtzan_key.tsv")
    p.add_argument("output", type=Path)
    p.add_argument("--private", type=Path, help="Provisioned private folder containing playlist-extraction and playlist-masters")
    p.add_argument("--desk-songs", type=Path, help="Optional published song folders for the six backing/chord checks")
    args = p.parse_args()
    inputs = []
    cohort = set(Path(__file__).with_name("song-key-gtzan.txt").read_text().splitlines())
    seen = set()
    for row in args.labels.read_text().splitlines():
        name, _, ref, _ = row.split("\t")
        path = args.audio / (name+".wav")
        if name in cohort:
            if name in seen:
                raise ValueError(f"Duplicate GTZAN label for {name}")
            seen.add(name)
            root, mode = key_id(ref)
            inputs.append(("GTZAN", name, KEYS[root + (12 if mode == "minor" else 0)], path, None))
    if seen != cohort:
        raise ValueError("Missing labels for the GTZAN comparison cohort")
    if args.private:
        jobs = {json.loads(p.read_text())["track"]: p.parent for p in
                (args.private/"playlist-extraction/recordings").glob("*/source.json")}
        for line in Path(__file__).with_name("song-key-references.tsv").read_text().splitlines():
            name, ref, _ = line.split("\t")
            job = jobs[name]
            manifest = json.loads((job/"source.json").read_text())["manifest"]
            inputs.append(("playlist", name, ref, args.private/"playlist-masters"/manifest["file"], job))
    if args.desk_songs:
        for line in Path(__file__).with_name("song-key-desk-references.tsv").read_text().splitlines():
            slug, ref, _ = line.split("\t")
            job = args.desk_songs / slug
            record = json.loads((job/"song.json").read_text())
            full = next(c for c in record["cuts"] if c["id"] == "full")
            inputs.append(("desk backing", record["artist"]+" - "+record["title"], ref,
                           job/full["audio"]/"backing.wav", job))
    rows = compare(inputs)
    totals = {}
    for row in rows:
        group = totals.setdefault(row["dataset"], {})
        for model, pred in row["predictions"].items():
            group.setdefault(model, Counter())[relation(row["reference"], pred)] += 1
    args.output.write_text(json.dumps(dict(counts=totals, tracks=rows), indent=2))
    print(json.dumps(totals, indent=2))


if __name__ == "__main__":
    main()
