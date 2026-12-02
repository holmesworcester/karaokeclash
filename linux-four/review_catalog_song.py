"""Compare a full catalog edition with its recording, preserving the published baseline."""

import argparse
import json
from pathlib import Path

import numpy as np

from catalog_rhythm import (
    agreed_melody,
    align_attacks,
    anchors,
    check_singer,
    compare_instruments,
    hit_count,
    instrument_evidence,
    is_voice,
    isolated_voice_scores,
    read_notes,
    review_stereo_backing,
    transient_clock,
    voice_candidate,
)
from performance_midi import write_parts


def load(path):
    return json.loads(path.read_text())


def save(path, data):
    path.write_text(json.dumps(data, separators=(",", ":")))


def proposed_singer(item, parts, work, neural=None):
    old = [n for p in parts if "lead" in p["name"].lower() and is_voice(p) for n in p["notes"]]
    solo = Path(item["root"]) / "lead-vocal.mid"
    if solo.is_file() and not item["start"]:
        baseline = [n for p in read_notes(solo) for n in p["notes"]]
    elif item.get("melody"):
        baseline = [n for p in read_notes(item["melody"]) for n in p["notes"]]
    else:
        baseline = old
    if (work / "voice-ref.json").is_file():
        fast = load(work / "voice-ref.json")
    else:
        fast = check_singer(item["guide"], item["start"], item["duration"])
        save(work / "voice-ref.json", fast)
    proposed = voice_candidate(item, baseline)
    versions = [old, baseline, proposed]
    if neural is not None:
        proposed = agreed_melody(neural["f"], neural["world"], neural["rms"], item["phrases"])
        versions[2] = proposed
    if baseline and neural is None:
        # In dense duets or early imports the previous guide may itself contain
        # two simultaneous pitches. Test a performance without those guessed holds.
        blank = voice_candidate(item, [])
        versions.append(blank)
    scores = isolated_voice_scores(
        item["guide"], item["start"], item["duration"], item["phrases"], versions
    )
    for score, notes in zip(scores, versions):
        score.update(fast=hit_count(fast, notes, 55), events=len(fast))
    if len(versions) > 3:
        main, blank = scores[2:]
        if (
            blank["precision"] > main["precision"] + 0.025
            and blank["coverage"] >= main["coverage"] - 0.045
            and blank["fast"] >= main["fast"] * 0.90
        ):
            scores[2], proposed = blank, versions[3]
        scores = scores[:3]
    prior, solo_score, new = scores
    accept = (
        len(proposed) >= 5
        and new["precision"] >= 0.85
        and new["coverage"] >= 0.32
        and new["fast"] >= prior["fast"]
        and new["coverage"] + 0.015 >= prior["coverage"]
        and new["precision"] + 0.02 >= prior["precision"]
    )
    use_saved = (
        len(baseline) > 0 and not old and solo_score["precision"] >= 0.82 and solo_score["coverage"] >= 0.32
    )
    if use_saved and (
        not accept or (solo_score["fast"] > new["fast"] and solo_score["coverage"] >= new["coverage"])
    ):
        return baseline, scores, 1
    return (proposed if accept else old), scores, (2 if accept else 0)


def review(item, work, *, protected=False, preferred=None, neural=None, harmonics=False):
    work.mkdir(exist_ok=True, parents=True)
    back = Path(item["back"])
    drums = back.with_name("drums.wav")
    inputs = [back, drums]
    if item.get("guide"):
        inputs.append(Path(item["guide"]))
    stamp = [
        item["start"],
        item["duration"],
        [[str(p), p.stat().st_size, p.stat().st_mtime_ns] for p in inputs if p.is_file()],
    ]
    cache = work / "evidence-source.json"
    fresh = cache.is_file() and load(cache) == stamp
    if not fresh:
        (work / "voice-ref.json").unlink(missing_ok=True)
    if fresh and not harmonics and (work / "anchors.json").is_file():
        ref = load(work / "anchors.json")
    else:
        strength, step = instrument_evidence(back, drums, item["start"], item["duration"])
        ref = anchors(strength, step)
        save(work / "anchors.json", ref)
        save(cache, stamp)
    current = read_notes(item["midi"])
    counts = compare_instruments(ref, current)
    src = Path(item["src"])
    clock = transient_clock(back, drums, item["start"], item["duration"])
    clocks = {p["name"]: clock for p in current if not is_voice(p)}
    candidate = align_attacks(current, clocks)
    attempt = compare_instruments(ref, candidate)
    # Listen side by side when the independent, pitch-specific detector cannot
    # establish a gain. Small sample counts cannot establish one on a long song.
    retimed = attempt["matched"] >= counts["matched"] + max(3, 0.015 * counts["matched"]) and (
        attempt["fastMatched"] >= counts["fastMatched"]
    )
    selected = candidate if retimed and not protected else current
    piano = {}
    keyfile = work / "piano.json"
    if keyfile.is_file() and any(p["name"] == "Piano" for p in current):
        stem = src / "six-piano.wav"
        strength, step = instrument_evidence(stem, None, 0, item["duration"])
        marks = anchors(strength, step)
        old = next(p for p in current if p["name"] == "Piano")["notes"]
        new = load(keyfile)
        before, after = hit_count(marks, old, 45), hit_count(marks, new, 45)

        # Also check note specificity. Excess detections cannot earn a replacement
        # merely by placing a dense cloud around every measured attack.
        def supported(notes):
            count = 0
            for a, b, k, *_ in notes:
                seg = strength[
                    round((a + 15) / 1000 / step) : max(
                        round((a + 15) / 1000 / step) + 1,
                        round(min(b, a + 170) / 1000 / step),
                    )
                ]
                if len(seg) and np.mean(seg[:, k] > 0.14 * np.maximum(0.15, seg.max(1))) > 0.45:
                    count += 1
            return round(count / max(1, len(notes)), 3)

        old_support = supported(old)
        # A piano detector can place quiet keys on upper partials of a synth.
        # Keep a key only when its fundamental persists in this isolated stem.
        measured = []
        for note in new:
            a, b, k, v = note
            lo = round((a + 12) / 1000 / step)
            seg = strength[lo : max(lo + 1, round(min(b, a + 200) / 1000 / step))]
            if len(seg) and np.mean(seg[:, k] > 0.14 * np.maximum(0.15, seg.max(1))) > 0.45:
                measured.append(note)
        if supported(new) < old_support - 0.025:
            new = measured
        after = hit_count(marks, new, 45)
        new_support = supported(new)
        choose = (
            len(new) > 12 and after > before + max(4, before * 0.03) and new_support >= old_support - 0.025
        )
        piano = dict(
            matches=[before, after],
            events=len(marks),
            supported=[old_support, new_support],
            used=bool(choose and not protected),
        )
        if piano["used"]:
            selected = [dict(p, notes=new) if p["name"] == "Piano" else p for p in selected]
    if preferred and not protected:
        selected = preferred
    voice, choice = [], 0
    if item["guide"] and item["phrases"]:
        lead, voice, choice = proposed_singer(item, current, work, neural)
        if protected:
            choice = 0
        if choice:
            existing = next((p for p in selected if is_voice(p) and "lead" in p["name"].lower()), {})
            selected = [p for p in selected if not (is_voice(p) and "lead" in p["name"].lower())]
            selected.append(
                dict(
                    name=existing.get("name", "Lead vocal melody"),
                    program=existing.get("program", 53),
                    pan=existing.get("pan", 64),
                    notes=lead,
                )
            )
    changed = selected != current
    after = compare_instruments(ref, selected)
    if piano.get("used") and after["matched"] < 0.94 * counts["matched"]:
        # A separately scored keyboard can be intentional doubling of another
        # instrument. Retain it if replacement removes too much of the full arrangement.
        earlier = next(p for p in current if p["name"] == "Piano")
        selected = [earlier if p["name"] == "Piano" else p for p in selected]
        piano["used"] = False
        changed = selected != current
        after = compare_instruments(ref, selected)
    sections = []
    for a, b in [(0, 0.25), (0.25, 0.5), (0.5, 0.75), (0.75, 1)]:
        subset = [n for n in ref if a * item["duration"] * 1000 <= n[0] < b * item["duration"] * 1000]
        sections.append(
            [
                len(subset),
                compare_instruments(subset, current)["matched"],
                compare_instruments(subset, selected)["matched"],
            ]
        )
    save(
        work / "decision.json",
        dict(
            before=counts,
            after=after,
            attempt=attempt,
            voice=voice,
            choice=choice,
            piano=piano,
            changed=changed,
            retimed=retimed and not protected and not preferred,
            sections=sections,
        ),
    )
    if harmonics:
        filtered, weak = review_stereo_backing(item, selected, strength[::3], step * 3)
        sparse = work / "sparse.mid"
        size = sum(len(p["notes"]) for p in selected if not is_voice(p))
        if (
            not protected
            and len(weak) >= max(10, size * 0.035)
            and all(len(new["notes"]) >= 0.55 * len(old["notes"]) for old, new in zip(selected, filtered))
        ):
            write_trial(item, sparse, filtered)
        else:
            sparse.unlink(missing_ok=True)
        save(
            work / "harmonic-review.json",
            dict(
                screened=size,
                unconfirmed=len(weak),
                upper=sum(n[2] >= 76 for n in weak),
                trial=sparse.is_file(),
            ),
        )
    save(work / "selected.json", selected)
    if changed:
        write_trial(item, work / "candidate.mid", selected)
    else:
        (work / "candidate.mid").unlink(missing_ok=True)
    return changed


def write_trial(item, path, parts):
    length = item["duration"]
    end = round(length * 1000)
    tracks = []
    for part in parts:
        notes = [[a, min(b, end), *rest] for a, b, *rest in part["notes"] if 0 <= a < min(b, end)]
        if notes:
            tracks.append((part["name"], part["program"], part["pan"], notes))
    bars = [t - item["start"] for t in item["bars"] if item["start"] <= t <= length + item["start"]]
    write_parts(
        path,
        item["title"],
        tracks,
        length,
        item["bpm"],
        bars,
        levels={
            "Lead vocal melody": 100,
            "Upper violin hook": 110,
            "Backing vocals": 87,
        },
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", type=Path, help="One recording with MIDI, stems and phrase ranges")
    cli.add_argument("work", type=Path)
    cli.add_argument("--keep-default", action="store_true")
    cli.add_argument("--instrument-reference", type=Path)
    cli.add_argument("--piano-model", type=Path, help="Kong waveform ONNX model for separated piano")
    cli.add_argument("--neural-f0", type=Path, help="Aligned 5 ms RMVPE f, WORLD world and rms arrays")
    cli.add_argument(
        "--check-harmonics", action="store_true", help="Also compare mono and stereo fundamentals"
    )
    args = cli.parse_args()
    manifest = load(args.manifest)
    batch = isinstance(manifest, list)
    if batch and (args.instrument_reference or args.neural_f0):
        cli.error("Provide edition-specific references with a single recording manifest")
    for item in manifest if batch else [manifest]:
        run = args.work / item["id"] if batch else args.work
        run.mkdir(exist_ok=True, parents=True)
        if args.piano_model:
            stem = Path(item["src"]) / "six-piano.wav"
            if stem.is_file() and any(p["name"] == "Piano" for p in read_notes(item["midi"])):
                from piano_attacks import transcribe

                save(run / "piano.json", transcribe(stem, args.piano_model))
        changed = review(
            item,
            run,
            protected=args.keep_default,
            harmonics=args.check_harmonics,
            preferred=read_notes(args.instrument_reference) if args.instrument_reference else None,
            neural=np.load(args.neural_f0) if args.neural_f0 else None,
        )
        print(item["title"], "trial available" if changed else "current arrangement retained", flush=True)
