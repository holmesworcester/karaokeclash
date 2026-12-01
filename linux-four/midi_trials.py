"""Compare extraction methods and prepare a chart-assisted score on an exact recording clock."""

import json
import subprocess
from pathlib import Path
import numpy as np
from import_job import duration, phrase_grid
from performance_midi import write_parts
from reviewed_arrangement import merge_notes
from midi_patterns import (
    fill_melody,
    comparisons,
    pulse_grid,
    matched_chart,
    repeat_patterns,
    roll,
    transfer_bars,
)

GM = {
    "bass": ("Bass", 33),
    "piano": ("Keys", 0),
    "guitar": ("Guitar", 29),
    "other": ("Strings and synths", 49),
    "choir": ("Backing vocals", 52),
    "lead": ("Lead melody", 53),
}
STEMS = {
    "bass": "bass",
    "piano": "six-piano",
    "guitar": "six-guitar",
    "other": "six-other",
    "choir": "background-voices",
    "lead": "vocals",
}


def pack(parts):
    return [
        (
            name,
            pg,
            round(
                63.5 + 63.5 * np.clip(np.median(list(parts[r].get("pan", {}).values()) or [0]), -1, 1)
            ),
            merge_notes(parts[r]["notes"]),
        )
        for r, (name, pg) in GM.items()
        if r in parts and parts[r]["notes"]
    ]


def compare(src, run, charts, *, primary, slug):
    load = lambda p: json.loads(p.read_text())
    original = {role: load(src / ("part-" + role + ".json")) for role in GM}
    steady = load(run / "stem-review.json")
    meta = load(src / ("export-" + slug) / "analysis.json")
    length = duration(src / "backing.wav")
    bars = meta["downbeats"]
    title = meta["title"]
    features = {r: np.load(run / (stem + ".npy"), mmap_mode="r") for r, stem in STEMS.items()}
    mix = np.load(run / "recording.npy", mmap_mode="r")
    solo = np.load(run / "solo.npy")
    all_notes = lambda p: merge_notes(n for layer in p.values() for n in layer["notes"])
    versions = []

    def save(identifier, label, parts, description, **extra):
        file = identifier + ".mid"
        write_parts(run / file, title, parts, length, meta["bpm"], bars)
        versions.append(dict(id=identifier, label=label, file=file, description=description, **extra))

    raw = {r: dict(v, notes=v["earlier"]) for r, v in original.items()}
    save(
        "raw",
        "Raw extraction",
        pack(raw),
        "First-pass stem pitch candidates, including unconfirmed harmonics.",
    )
    save(
        "stems",
        "Stem-checked",
        pack(steady),
        "Isolated stem fundamentals with a separately tracked singing voice.",
    )
    pattern_grid, locked = pulse_grid(src / "drums.wav", bars, length)
    patterns = {}
    for r, v in steady.items():
        notes = (
            v["notes"]
            if r in ("lead", "choir", "bass")
            else repeat_patterns(v["notes"], features[r], pattern_grid, length)
        )
        patterns[r] = dict(v, notes=notes)
    save(
        "patterns",
        "Repeated patterns",
        pack(patterns),
        "Rhythmic notes shared by similar bars, checked against the local stem.",
    )
    fitted = []
    findings = [
        f"Repeated-pattern search used a drum-confirmed {240 / np.median(np.diff(pattern_grid)):.2f} BPM grid."
        if locked
        else "Repeated-pattern search followed this performance’s measured bars."
    ]
    reference = []
    bounds = []
    hybrid = {r: dict(v, notes=list(v["notes"])) for r, v in patterns.items()}
    for filename, spec in charts.items():
        chart = load(run / (filename + "-fit.json"))
        named = []
        mapped = {r: [] for r in GM}
        start = max(0, chart["mapping"]["recording"][0])
        stop = min(length, chart["mapping"]["recording"][-1])
        partial = stop - start < 0.85 * length
        for layer in chart["parts"]:
            ch = layer["channel"]
            if ch in spec.get("exclude", []):
                continue
            role = spec["roles"].get(ch)
            label = (
                spec.get("names", {}).get(ch)
                or (layer["name"] if len(set(x["name"] for x in chart["parts"])) > 1 else "")
                or GM.get(role, ("Channel " + str(ch + 1), 0))[0]
            )
            performance = [n if len(n) == 4 else [*n, 82] for n in layer["notes"]]
            ns = [n[:3] for n in performance]
            pg = layer["program"]
            if role == "lead":
                # Many karaoke arrangements play the melody an octave above the singer.
                written = roll(ns, len(solo))
                voiced = (solo.max(1) >= 2) & written.any(1)
                if voiced.any():
                    frequency = solo.argmax(1)
                    offsets = (-24, -12, 0, 12)
                    scores = [
                        np.mean(np.roll(written, delta, axis=1)[np.arange(len(solo)), frequency][voiced])
                        for delta in offsets
                    ]
                    delta = offsets[int(np.argmax(scores))]
                    if max(scores) > 0.33 and delta:
                        performance = [
                            [a, b, k + delta, v] for a, b, k, v in performance if 0 <= k + delta < 128
                        ]
                        ns = [n[:3] for n in performance]
                        findings.append(
                            f"{spec['label']} places the guide melody {abs(delta) // 12} octave{'s' if abs(delta) > 12 else ''} {'above' if delta < 0 else 'below'} the measured singer. The comparison uses the singer’s register."
                        )
                pg = 53
            named.append((label, pg, layer["pan"], performance))
            if role in mapped:
                mapped[role].extend(ns)
        props = {"url": chart["source"]["url"]}
        if partial:
            props["range"] = [round(start, 3), round(stop, 3)]
        save(
            spec["id"],
            spec["label"],
            named,
            "Sequenced parts fitted to the recording. Percussion and effect programs are excluded.",
            **props,
        )
        if filename != primary:
            continue
        reference = merge_notes(n for ns in mapped.values() for n in ns)
        bounds = [start, stop]
        written_by_role = {}
        fallback_by_role = {}
        for r, ns in mapped.items():
            ns = merge_notes(ns)
            if not ns:
                continue
            if r == "lead":
                # Only fill holes in the recording's actual melody with independently corroborated chart tones.
                occupied = roll(hybrid[r]["notes"], len(solo)).any(1)
                fill = []
                for a, b, k in ns:
                    u, v = max(0, round(a / 50)), max(1, round(b / 50))
                    sample = solo[u:v]
                    if len(sample) and (sample[:, k] >= 2).mean() > 0.45 and not occupied[u:v].any():
                        fill.append([a, b, k])
                hybrid[r]["notes"] = fill_melody(hybrid[r]["notes"], fill)
                continue
            if r == "choir":
                continue
            observed = original[r]["notes"]
            # Some separators put the piano into the guitar/other stem. Evaluate a
            # sequenced keyboard voicing against the pitched accompaniment in that case.
            e = features[r]
            if r in ("piano", "other", "guitar"):
                size = min(len(e), len(mix))
                e = np.maximum(e[:size], mix[:size] * 0.38)
            if r == "piano" and not observed:
                observed = original["guitar"]["notes"] + original["other"]["notes"]
            observed = sorted(observed)
            confirmed = matched_chart(ns, observed, e, length, minimum=0.20)
            if not confirmed:
                continue
            extension = []
            if partial and r in ("guitar", "piano", "other"):
                extension, used = transfer_bars(confirmed, bounds, features[r], bars, length)
                if used:
                    findings.append(
                        f"The {GM[r][0].lower()} figure also had recording support in {len(used)} bars outside the sequenced passage."
                    )
            accepted = merge_notes(confirmed + extension)
            # Preserve real introductions, solos, and passages the chart didn't arrange.
            first_attack = min(n[0] for n in accepted)
            clock = roll(accepted, max(len(e), round(length * 20) + 2)).any(1)
            source = patterns[r]["notes"]
            keep = []
            for a, b, k in source:
                u, v = (
                    max(0, round(a / 50) - 2),
                    min(len(clock), max(round(a / 50) + 1, round(b / 50) + 2)),
                )
                if a + 90 < first_attack or not clock[u:v].any():
                    keep.append([a, b, k])
            written_by_role[r] = accepted
            fallback_by_role[r] = keep
        for r, accepted in written_by_role.items():
            other = {}
            for role, notes in written_by_role.items():
                if role != r:
                    for a, b, k in notes:
                        other.setdefault(k, []).append((a, b))
            keep = []
            for a, b, k in fallback_by_role[r]:
                if not any(
                    abs(u - a) <= 90 and min(v, b) - max(u, a) > 0.55 * (b - a)
                    for u, v in other.get(k, ())
                ):
                    keep.append([a, b, k])
            hybrid[r]["notes"] = merge_notes(accepted + keep)
        fitted = reference
    if not fitted:
        raise ValueError("The primary chart has no assigned melodic parts")
    methods = {
        "Raw extraction": all_notes(raw),
        "Stem-checked": all_notes(steady),
        "Repeated patterns": all_notes(patterns),
        "Chart-assisted": all_notes(hybrid),
    }
    measures = comparisons(reference, methods, *bounds)
    save(
        "hybrid",
        "Chart-assisted",
        pack(hybrid),
        "Chart-supported pitched parts, isolated backing voices and the singer on the recording clock.",
    )
    chorus = phrase_grid(bars, meta["hooks"][0])[0]
    (run / "hybrid.json").write_text(json.dumps(hybrid))
    (run / "trials.json").write_text(
        json.dumps(dict(versions=versions, findings=findings, measures=measures, chorus=chorus))
    )
    if not (run / "recording.mp3").is_file():
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-i",
                str(src / "master.webm"),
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
    return measures


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug")
    parser.add_argument("source", type=Path)
    parser.add_argument("experiment", type=Path)
    parser.add_argument(
        "--recipes",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "midi-zone/reference-sessions.json",
    )
    args = parser.parse_args()
    charts = json.loads(args.recipes.read_text())[args.slug]
    for spec in charts.values():
        for name in ("roles", "names"):
            spec[name] = {int(ch): v for ch, v in spec.get(name, {}).items()}
    for row in compare(args.source, args.experiment, charts, primary=next(iter(charts)), slug=args.slug):
        print(row)
