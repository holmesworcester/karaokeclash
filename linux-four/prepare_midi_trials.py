"""Measure the separated recording and fit local MIDI references for a comparison session."""

import argparse
import json
from pathlib import Path
import subprocess

import numpy as np
from scipy.ndimage import uniform_filter1d

from midi_reference import align, evidence, fitted, read_parts
from stem_score_review import review_stems


def voice_evidence(samples, rate):
    import pyworld

    frequency, times = pyworld.dio(
        samples,
        rate,
        frame_period=10.0,
        f0_floor=82.0,
        f0_ceil=830.0,
        allowed_range=0.12,
        channels_in_octave=3,
    )
    frequency = pyworld.stonemask(samples, frequency, times, rate)
    keys = 69 + 12 * np.log2(np.maximum(frequency, 1) / 440)
    valid = (frequency > 0) & (abs(keys - np.rint(keys)) < 0.46)
    out = np.zeros((int(np.ceil(len(samples) / rate / 0.05)) + 1, 128), "f4")
    np.add.at(out, ((times[valid] / 0.05).astype(int), np.rint(keys[valid]).astype(int)), 1)
    return out


def evaluate_voice(samples, rate, rows, methods):
    """Check the result against confident Praat frames, using a tracker excluded from the fit."""
    import parselmouth

    pitch = parselmouth.Sound(samples, sampling_frequency=rate).to_pitch_ac(
        time_step=0.01, pitch_floor=82, pitch_ceiling=830
    )
    times = pitch.xs()
    frequency = pitch.selected_array["frequency"]
    keys = 69 + 12 * np.log2(np.maximum(frequency, 1) / 440)
    rms = np.sqrt(np.maximum(0.0, uniform_filter1d(samples * samples, round(0.03 * rate))))
    voiced = (frequency > 0) & (pitch.selected_array["strength"] > 0.75)
    voiced &= rms[np.minimum((times * rate).astype(int), len(rms) - 1)] > 0.022
    lyrics = np.zeros(len(times), bool)
    for _, words in rows:
        lyrics |= (times >= words[0][0] / 1000) & (times < words[-1][1] / 1000)
    voiced &= lyrics
    result = []
    for label, notes in methods.items():
        predictions = np.zeros(len(times), int)
        matches = np.zeros(len(times), bool)
        for a, b, k in notes:
            lo, hi = times.searchsorted([a / 1000, b / 1000])
            predictions[lo:hi] += 1
            matches[lo:hi] |= abs(keys[lo:hi] - k) < 0.5
        hit = np.sum(matches & voiced)
        result.append(
            dict(
                method=label,
                voicedFrames=int(voiced.sum()),
                precision=round(float(hit / max(1, predictions[voiced].sum())), 3),
                recall=round(float(hit / max(1, voiced.sum())), 3),
            )
        )
    return result


def prepare(args):
    run, src = args.experiment, args.source
    run.mkdir(parents=True, exist_ok=True)
    rate = 16000
    samples = np.frombuffer(
        subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(src / "lead-voice.wav"),
                "-ar",
                str(rate),
                "-ac",
                "1",
                "-f",
                "f32le",
                "-",
            ]
        ),
        "<f4",
    ).astype(float)
    if args.check_voice:
        raw = json.loads((src / "part-lead.json").read_text())["earlier"]
        new = json.loads((run / "hybrid.json").read_text())["lead"]["notes"]
        stats = evaluate_voice(
            samples,
            rate,
            json.loads((src / "rows.json").read_text()),
            {"Raw extraction": raw, "Chart-assisted": new},
        )
        (run / "lead-check.json").write_text(json.dumps(stats))
        print(json.dumps(stats))
        return
    roles = {
        "recording": "master.webm",
        "vocals": "lead-voice.wav",
        "bass": "bass.wav",
        **{
            name: name + ".wav" for name in ("six-guitar", "six-piano", "six-other", "background-voices")
        },
    }
    for role, file in roles.items():
        np.save(run / (role + ".npy"), evidence(src / file))
    solo = voice_evidence(samples, rate)
    np.save(run / "solo.npy", solo)
    (run / "stem-review.json").write_text(json.dumps(review_stems(src)))
    recording, bass = (np.load(run / (name + ".npy"), mmap_mode="r") for name in ("recording", "bass"))
    duration = float(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=nw=1:nk=1",
                str(src / "backing.wav"),
            ]
        )
    )
    for name, spec in json.loads(args.recipes.read_text())[args.slug].items():
        parts = read_parts(args.charts / (name + ".mid"))
        mapping = align(parts, recording, bass, vocal=solo, lead_channel=spec["lead"])
        fit = dict(
            mapping=mapping, parts=fitted(parts, mapping, duration), source={"url": spec["source"]}
        )
        (run / (name + "-fit.json")).write_text(json.dumps(fit))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug")
    parser.add_argument(
        "source", type=Path, help="Prepared recording with its stems, note candidates and rows"
    )
    parser.add_argument(
        "charts", type=Path, help="Private directory containing the MIDI files named by the recipe"
    )
    parser.add_argument("experiment", type=Path, help="Private output directory for this recording")
    parser.add_argument(
        "--recipes",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "midi-zone/reference-sessions.json",
    )
    parser.add_argument(
        "--check-voice",
        action="store_true",
        help="After running midi_trials.py, evaluate the lead with Praat",
    )
    prepare(parser.parse_args())
