"""Prepare a rhythm-reviewed all-parts score and matching review trial for one recording."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import subprocess

import numpy as np

from import_job import duration, phrase_grid
from midi_reference import fitted, read_parts
from reviewed_arrangement import desk_tracks
from performance_midi import write_parts
from piano_attacks import transcribe
from rhythm_review import (
    performed_melody,
    track_voice,
    check_voice_rhythm,
    attack_clock,
    attack_envelope,
    repeated_hook,
    restore_chart_voice,
    retrigger_notes,
    supported_groups,
    vocal_fingerprints,
)


def load(path):
    return json.loads(path.read_text())


def layer_notes(parts, channel):
    return sorted(n for p in parts if p["channel"] == channel for n in p["notes"])


def pitched_pulse(written, notes, energy):
    """Recover chord retriggers using the chart clock, with dynamics from nearby measured attacks."""
    supported = supported_groups(written, energy, floor=0.65, relative=0.075)
    result = []
    observed = defaultdict(list)
    for a, b, k, v in notes:
        observed[k].append([a, b, v])
    for a, b, k in supported:
        close = [n for n in observed[k] if abs(n[0] - a) < 55]
        if close:
            start, end, v = min(close, key=lambda n: abs(n[0] - a))
            result.append([start, max(start + 35, min(b, max(end, a + round(0.76 * (b - a))))), k, v])
        else:
            result.append([a, b, k, 76])
    return result


def combine_performance(notes):
    dynamics = defaultdict(dict)
    for a, b, k, *velocity in notes:
        dynamics[k][a] = max(dynamics[k].get(a, 0), velocity[0] if velocity else 82)
    return [[a, b, k, dynamics[k][a]] for a, b, k in retrigger_notes(notes)]


def without_passages(notes, passages):
    return [n for n in notes if not any(a - 45 <= n[0] < b for a, b in passages)]


def align_recording(source, charts, run, recipe, length):
    name = recipe["chart"]
    raw = read_parts(charts / (name + ".mid"))
    coarse = load(run / (name + "-fit.json"))["mapping"]
    observations = []
    for channel, stem in [(recipe["clockChannel"], recipe["clockStem"]), (9, "drums")]:
        times = np.unique([n[0] for n in layer_notes(raw, channel)])
        if len(times):
            observations.append((times, attack_envelope(source / (stem + ".wav"))))
    mapping = attack_clock(coarse, observations)
    parts = fitted(raw, mapping, length)
    return parts


def review_piano(source, run, model, recipe, parts, layers):
    file = run / "piano-attacks.json"
    if model:
        file.write_text(json.dumps(transcribe(source / (recipe["pianoStem"] + ".wav"), model)))
    if not file.exists():
        raise ValueError("Provide --piano-model to transcribe this edition")
    piano = load(file)
    if "writtenPulse" in recipe:
        energy = np.load(run / "six-piano.npy")
        written = layer_notes(parts, recipe["writtenPulse"])
        pulse = pitched_pulse(written, piano, energy)
        # The arranger sometimes assigns unrelated parts to the keyboard.
        # Add corroborated written reattacks only near this measured piano line.
        stamps = defaultdict(list)
        for a, b, k, _ in piano:
            stamps[k].append(a)
        pulse = [n for n in pulse if any(abs(a - n[0]) < 1350 for a in stamps[n[2]])]
        # The separated synth can trigger a weak non-chord key on a strong
        # chord strike. Reserve unmatched detections for distinct sounding notes.
        strikes = defaultdict(set)
        for a, b, k, _ in pulse:
            strikes[round(a / 60)].add(k)
        measured = []
        for a, b, k, v in piano:
            neighbors = set().union(
                *(strikes.get(j, set()) for j in range(round(a / 60) - 1, round(a / 60) + 2))
            )
            if k in neighbors:
                continue
            f = energy[round(a / 50) : round(a / 50) + 3]
            if len(neighbors) < 2 or (len(f) and np.max(f[:, k] / np.maximum(0.2, f.max(1))) > 0.43):
                measured.append([a, b, k, v])
        layers["piano"]["notes"] = combine_performance(measured + pulse)
    else:
        layers["piano"]["notes"] = piano


def review_strings(source, run, model, recipe, parts, layers):
    stem = recipe["pitchStem"]
    energy = np.load(run / (stem + ".npy"))
    comp = layer_notes(parts, recipe["writtenPulse"])
    notes = supported_groups(comp, energy, floor=0.5, relative=0.07)
    by_time = {(a, k): v for a, b, k, v in comp}
    layers["piano"].update(
        name="Pulsing strings",
        program=45,
        volume=99,
        notes=[[a, a + round(0.77 * (b - a)), k, by_time[a, k]] for a, b, k in notes],
    )
    # The full string stack is prominent in the other stem. Recover its upper
    # octave only when the corresponding pitched attack is independently present.
    upper = layer_notes(parts, recipe["pluckedDoubles"])
    attacks = supported_groups(upper, energy, floor=0.8, relative=0.15)
    clock = sorted({a for a, b, k, _ in comp})
    for n in attacks:
        t = min(clock, key=lambda t: abs(t - n[0]))
        if abs(t - n[0]) <= 70:
            n[0], n[1] = t, t + n[1] - n[0]
    if model:
        detected = transcribe(source / (stem + ".wav"), model)
        (run / "string-attacks.json").write_text(json.dumps(detected))
    detected = load(run / "string-attacks.json")
    octaves = defaultdict(list)
    for a, b, k, v in detected:
        octaves[k].append((a, v))
    for a, b, k in notes:
        higher = k + 12
        if higher > 84:
            continue
        i = min(len(energy) - 1, round((a + 40) / 50))
        if energy[i, higher] < max(1, 0.48 * energy[i].max()):
            continue
        if any(abs(t - a) <= 40 for t, _ in octaves[higher]):
            attacks.append([a, a + round(0.76 * (b - a)), higher])
    occupied_start = min(a for a, b, k in attacks)
    occupied_end = max(b for a, b, k in attacks)
    old = without_passages(layers["other"]["notes"], [(occupied_start, occupied_end)])
    # Later orchestral entries coexist with the plucked figure in the chart.
    for ch in (5, 8):
        old += supported_groups(layer_notes(parts, ch), energy, floor=1.0, relative=0.16)
    layers["other"].update(
        name="Strings and synths", program=48, volume=82, notes=retrigger_notes(old + attacks)
    )


def review_chant(source, run, recipe, parts, layers):
    bars = recipe["chantBar"]
    hook, occurrences = repeated_hook(
        vocal_fingerprints(source / "background-voices.wav"),
        recipe["chantSeeds"],
        layer_notes(parts, recipe["chantChannel"]),
        bars,
    )
    passages = [(t, t + 1000 * bars) for t, _ in occurrences]
    rest = without_passages(layers["choir"]["notes"], passages)
    layers["choir"].update(
        name="Backing vocals and chant", volume=116, program=53, notes=retrigger_notes(rest + hook)
    )
    # Keep the chant in the ensemble voice; separator leakage can also leave
    # the same line in the lead estimate, especially during the outro.
    layers["lead"]["notes"] = [
        n
        for n in layers["lead"]["notes"]
        if not any(abs(a - n[0]) <= 85 and k == n[2] for a, b, k in hook)
    ]
    (run / "chant-returns.json").write_text(json.dumps(occurrences))
    return len(occurrences)


def review(slug, source, charts, run, model, recipe):
    meta = load(source / ("export-" + slug) / "analysis.json")
    length = duration(source / "backing.wav")
    base = run / "hybrid.json"
    layers = load(base if base.exists() else run / "stem-review.json")
    measured = layers["lead"]["notes"]
    layers["lead"] = layers["lead"].copy()
    findings = []
    parts = []
    if "chart" in recipe:
        parts = align_recording(source, charts, run, recipe, length)
        layers["lead"]["notes"] = restore_chart_voice(
            layers["lead"]["notes"], layer_notes(parts, recipe["lead"]), np.load(run / "solo.npy")
        )
    frequency, rms = track_voice(source / "lead-voice.wav")
    phrases = [(words[0][0], words[-1][1]) for _, words in load(source / "rows.json")]
    layers["lead"]["notes"] = performed_melody(
        measured, layers["lead"]["notes"], frequency, rms, phrases
    )
    if "pianoStem" in recipe:
        review_piano(source, run, model, recipe, parts, layers)
        findings.append(
            "The piano was transcribed from this edition’s isolated keyboard with separate attack and release detection."
        )
    if "pluckedDoubles" in recipe:
        review_strings(source, run, model, recipe, parts, layers)
        findings.append(
            "The repeated string chords share one measured attack clock. Their accents come from the sequenced part."
        )
    if "chantChannel" in recipe:
        count = review_chant(source, run, recipe, parts, layers)
        findings.append(
            f"The backing-vocal part follows the five-note chant in {count} bars matched to the isolated group vocals."
        )
    for layer in layers.values():
        layer["notes"] = combine_performance(layer["notes"])
    (run / "rhythm-parts.json").write_text(json.dumps(layers))
    trial = run / "trials.json"
    spec = (
        load(trial)
        if trial.is_file()
        else dict(versions=[], findings=[], chorus=phrase_grid(meta["downbeats"], meta["hooks"][0])[0])
    )
    if not (run / "recording.mp3").is_file():
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-i",
                str(source / "master.webm"),
                "-map",
                "0:a:0",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "160k",
                str(run / "recording.mp3"),
            ],
            check=True,
        )
    tracks, levels = desk_tracks(layers, {r: layer["notes"] for r, layer in layers.items()})
    write_parts(
        run / "rhythm.mid",
        meta["title"],
        tracks.values(),
        length,
        meta["bpm"],
        meta["downbeats"],
        levels=levels,
    )
    spec["versions"] = [v for v in spec["versions"] if v["id"] != "rhythm"]
    spec["versions"].append(
        dict(id="rhythm", label="Rhythm-reviewed", file="rhythm.mid", description=" ".join(findings))
    )
    trial.write_text(json.dumps(spec))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug")
    for arg in ("source", "charts", "experiment"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--piano-model", type=Path)
    parser.add_argument(
        "--check-against",
        type=Path,
        metavar="PREVIOUS_SOLO_MIDI",
        help="Check rapid sung pitch changes against the prior solo MIDI using Praat",
    )
    args = parser.parse_args()
    if args.check_against:
        notes = load(args.experiment / "rhythm-parts.json")["lead"]["notes"]
        result = check_voice_rhythm(args.source / "lead-voice.wav", args.check_against, notes)
        (args.experiment / "rhythm-check.json").write_text(json.dumps(result))
        print(result)
    else:
        recipe = load(Path(__file__).resolve().parents[1] / "midi-zone/rhythm-sessions.json")[args.slug]
        review(args.slug, args.source, args.charts, args.experiment, args.piano_model, recipe)
