"""Rank the entire local donor pool against recorded arps and a held-string control.

Case names choose *evaluation* examples only. The matcher never receives their
identities as preferences. Target bars were picked from target MIDI before
examining any donor ranks. The output includes every score for both the complete
arrangement and fixed track/window, a one-to-one audit of unquantized timed
words, and a separate acoustic onset estimate on the recorded vocal guide.
"""

import argparse
from functools import lru_cache
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
import wave

import numpy as np
from scipy.ndimage import median_filter
from scipy.signal import find_peaks

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from song_builder import Builder
from song_builder_audio import bar_phase, compile_draft, render_phrase, render_preview
from song_builder_rhythm import MIN_ATTACK_SECONDS, OFFSETS, RATES, _project_attacks, draft_speed_violations, rank_donors

# The numbered bar uses the internal measured grid index. The operator-facing bar
# number is emitted separately because published grids may have early pickup bars.
CASES = [
    ("blue-monday", "blue-monday-6fc295", "synth bass", 45, 4),
    ("la-la", "around-the-world-9fed42", "vibraphone", 1, 4),
    ("i-feel-love", "i-feel-love-228959", "synth bass", 7, 4),
    ("hang-with-me", "hang-with-me-de7cbc", "synth lead", 2, 4),
    ("2fly", "2fly-b1321c", "synth lead", 1, 4),
    ("held-strings", "stand-by-me-orchestral-full-b246bd", "string ensemble", 1, 4),
]
SIXTEENTH_CASES = {"i-feel-love", "hang-with-me", "2fly"}
NAMED = {
    "Technologic": "technologic-cd4715",
    "Get Low": "get-low-970afa",
    "Stronger · Daft Punk edition": "studio-stronger-daft-punk-full-40a567",
    "Stronger · Kanye edition": "studio-stronger-full-dc457d",
    "Stronger · separate playlist extraction": "playlist-kanye-west-stronger--b95371cb8cd812",
    "Gucci Gucci": "playlist-kreayshawn-gucci-gucci--489d11f3371c04",
}


def save(path, data):
    staged = path.with_suffix(".part")
    staged.write_text(json.dumps(data, indent=2, allow_nan=False, ensure_ascii=False) + "\n")
    staged.replace(path)


def source_inventory(app):
    available = {e["id"] for e in app.catalog()}
    rows = {}
    for label, key in NAMED.items():
        row = rows[label] = dict(id=key, available=key in available)
        if not row["available"]:
            continue
        song = app.source(key)
        words = {(w, a, b) for sec in song["sections"] for w, a, b in sec["words"]}
        row.update(
            seconds=song["seconds"],
            sections=len(song["sections"]),
            distinctTimedWords=len(words),
            voices=[dict(name=v["label"], notes=len(v["notes"])) for v in song["voices"]],
            stems=song["stemStatus"],
        )
    root = app.zone.parent.parent / "private/playlist-masters"
    manifest = root / "manifest.json"
    if manifest.is_file():
        record = json.loads(manifest.read_text()).get("Kreayshawn - Gucci Gucci", {})
        if record.get("file"):
            local = root / record["file"]
            row = rows["Gucci Gucci"]
            row.update(
                masterFile=record["file"], masterExists=local.is_file(), masterSeconds=record.get("duration")
            )
            meta = root / "work" / record.get("source_id", "") / "source.info.json"
            if meta.is_file():
                data = json.loads(meta.read_text())
                row["captionLanguages"] = sorted(
                    set(data.get("subtitles", {})) | set(data.get("automatic_captions", {}))
                )
            if not row["available"]:
                row["reason"] = (
                    "The master is local. A completed recording with timed words and vocal MIDI is required for ranking."
                )
    # While an extraction is active, only its completion marker makes that
    # donor eligible. Record partial artifacts separately from published data.
    extraction = app.zone.parent.parent / "private/playlist-extraction/recordings"
    job = extraction / NAMED["Gucci Gucci"].removeprefix("playlist-")
    if job.is_dir():
        row = rows["Gucci Gucci"]
        row["extractionComplete"] = (job / "complete.json").is_file()
        partial = job / "rows.json"
        if partial.is_file():
            row["transcriptWords"] = sum(len(words) for words, _ in json.loads(partial.read_bytes()))
        timing = job / "lyric-timing.json"
        if timing.is_file():
            row["lyricTimingMethod"] = json.loads(timing.read_bytes()).get("method")
        if not row["available"] and not row["extractionComplete"]:
            row["reason"] = (
                "Timing work is in progress. The finished recording is not yet eligible for ranking."
            )
    return rows


def pulses(at, minimum_gap=0.035):
    distinct = []
    for a in sorted(at):
        if not distinct or a - distinct[-1] >= minimum_gap:
            distinct.append(a)
    return distinct


def compare_attacks(anchors, sung, bars):
    """Count at most one timed event for each distinct note onset and vice versa."""
    i = 0
    matched = []
    for a in anchors:
        idx = min(len(bars) - 2, max(0, int(bar_phase(bars, a))))
        tolerance = min(0.075, (bars[idx + 1] - bars[idx]) * 0.03)
        while i < len(sung) and sung[i] < a - tolerance:
            i += 1
        if i < len(sung) and sung[i] <= a + tolerance:
            matched.append(abs(a - sung[i]))
            i += 1
    return dict(
        targetAttacks=len(anchors),
        sungAttacks=len(sung),
        aligned=len(matched),
        recall=round(len(matched) / len(anchors), 4) if anchors else 0,
        precision=round(len(matched) / len(sung), 4) if len(sung) else 0,
        medianErrorMs=round(statistics.median(matched) * 1000, 1) if matched else None,
    )


def register(ranking):
    return {r["id"]: dict(r, rank=n + 1) for n, r in enumerate(ranking)}


def prepared_window(song, donor, track, first, end, row):
    part = dict(
        mic=1,
        startBar=first,
        endBar=end,
        sourceSong=donor["id"],
        section=row["section"],
        voice=row["voice"],
        instruments=[track["id"]],
        rate=row["rate"],
        offsetBeats=row["phaseBeats"],
        mode="gated",
        repeat=True,
    )
    return dict(song=song["id"], arrangement=song["arrangement"], parts=[part])


def transient_seconds(mono):
    """Estimate consonant/energy attacks from a 16 kHz recording at 10 ms resolution."""
    # Log spectral flux measures energy increases across pitches. A local median
    # rejects steady vibrato. Limit FFT batches for long unsegmented sections.
    window, hop = 480, 160
    mono = np.pad(mono, (window // 2, window // 2))
    frames = np.lib.stride_tricks.sliding_window_view(mono, window)[::hop]
    taper = np.hanning(window)
    previous = np.zeros(window // 2 + 1)
    flux = []
    for left in range(0, len(frames), 1024):
        spectrum = np.log1p(5 * np.abs(np.fft.rfft(frames[left : left + 1024] * taper)))
        inc = np.maximum(np.diff(spectrum, axis=0, prepend=previous[None, :]), 0.0)
        flux.extend(inc[:, 3:181].mean(axis=1))
        previous = spectrum[-1]
    flux = np.array(flux)
    if len(flux) < 5 or not np.any(flux):
        return []
    flux = np.convolve(flux, [0.25, 0.5, 0.25], mode="same")
    excess = flux - median_filter(flux, size=19)
    noise = np.median(np.abs(excess - np.median(excess)))
    peaks, _ = find_peaks(
        excess, height=max(0.001, 2.5 * noise), prominence=max(0.001, 2 * noise), distance=6
    )
    # Hard releases can broaden a spectrum even as its energy disappears.
    rms = np.sqrt(np.mean(frames**2, axis=1))
    return [
        float(i * hop / 16000) for i in peaks if rms[min(i + 2, len(rms) - 1)] >= 0.8 * rms[max(0, i - 2)]
    ]


@lru_cache(maxsize=256)
def recorded_attacks(guide, start, end):
    result = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-ss",
            str(start),
            "-i",
            guide,
            "-t",
            str(end - start),
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "f32le",
            "pipe:1",
        ],
        check=True,
        stdout=subprocess.PIPE,
    )
    return transient_seconds(np.frombuffer(result.stdout, "<f4"))


def verify_transient_detector():
    # Five distinct synthetic voiced syllables and silence catch zero-output
    # detectors and frame/hop timebase mistakes before using a real guide.
    time_axis = np.arange(16000) / 16000
    signal = np.zeros_like(time_axis)
    starts = [0.1, 0.28, 0.46, 0.64, 0.82]
    for start in starts:
        active = (time_axis >= start) & (time_axis < start + 0.085)
        signal[active] = 0.6 * np.sin(2 * np.pi * 220 * time_axis[active])
    measured = transient_seconds(signal)
    assert all(any(abs(t - s) < 0.025 for t in measured) for s in starts)
    assert len(measured) == len(starts) and not transient_seconds(signal * 0)


def measured_sixteenths(track, bars, first, end):
    rows = []
    for i in range(first, end):
        cells, pitches = set(), set()
        for a, b, key, velocity in track["notes"]:
            if not (bars[i] <= a < bars[i + 1] and velocity > 0 and b > a):
                continue
            phase = (a - bars[i]) / (bars[i + 1] - bars[i]) * 16
            if abs(phase - round(phase)) <= 0.24 and round(phase) < 16:
                cells.add(round(phase))
                pitches.add(key)
        rows.append({"cells": len(cells), "pitches": len(pitches)})
    return rows


def timing_evidence(song, donor, track, first, end, draft):
    bars = song["bars"]
    lo, hi = max(0, bars[first]), min(song["seconds"], bars[end])
    anchors = pulses(a for a, b, _, _ in track["notes"] if lo <= a < hi)
    part = draft["parts"][0]
    guide = donor.get("_stems", {}).get("guide")
    section = next(s for s in donor["sections"] if s["id"] == part["section"])
    if guide:
        cut = donor.get("cutStart", 0)
        hits = recorded_attacks(guide, cut + section["start"], cut + section["end"])
        # Project detected transients via the *same* placement clock as words.
        observed = dict(
            section, words=[["onset", section["start"] + t, section["start"] + t + 0.001] for t in hits]
        )
        acoustic_source = dict(donor, sections=[observed])

    def timings(p):
        score = compile_draft(song, {donor["id"]: donor}, dict(parts=[p]))
        words = pulses(w["start"] for w in score["words"] if lo <= w["start"] < hi)
        # The playable gate is independent of how often the words articulate.
        # A held syllable can cover several carrier attacks.
        events = sorted((e["start"], e["end"]) for e in score["events"])
        intervals = []
        for a, b in events:
            if intervals and a <= intervals[-1][1] + 0.001:
                intervals[-1][1] = max(intervals[-1][1], b)
            else:
                intervals.append([a, b])
        gate_hits = sum(any(a - 0.002 <= t < b for a, b in intervals) for t in anchors)
        audit = compare_attacks(anchors, words, bars)
        audit["carrierAttackGatedOpen"] = round(gate_hits / len(anchors), 4) if anchors else 0
        audit["dryVoicedSeconds"] = round(sum(b - a for a, b in intervals), 3)
        if guide:
            mapped = compile_draft(song, {donor["id"]: acoustic_source}, dict(parts=[p]), words_only=True)
            acoustic = pulses(w["start"] for w in mapped["words"] if lo <= w["start"] < hi)
            audit["recordedGuideTransients"] = compare_attacks(anchors, acoustic, bars)
        return audit

    return dict(fitted=timings(part), unshiftedNormal=timings(dict(part, rate=1, offsetBeats=0)))


def encode(wav, out):
    run = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(wav),
        "-codec:a",
        "libmp3lame",
        "-b:a",
        "128k",
        str(out),
    ]
    subprocess.run(run, check=True)
    with wave.open(str(wav)) as stream:
        pcm = np.frombuffer(stream.readframes(stream.getnframes()), "<i2").astype(np.float32) / 32768
    return dict(
        file=out.name,
        rms=round(float(np.sqrt(np.mean(pcm**2))), 5),
        bytes=out.stat().st_size,
        sha256=sha256(out.read_bytes()).hexdigest(),
    )


def original_phrase(song, section, output):
    guide = song.get("_stems", {}).get("guide")
    if not guide:
        return None
    duration = min(12.0, section["end"] - section["start"])
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            str(song.get("cutStart", 0) + section["start"]),
            "-i",
            guide,
            "-t",
            str(duration),
            "-codec:a",
            "libmp3lame",
            "-b:a",
            "128k",
            str(output),
        ],
        check=True,
    )
    return dict(file=output.name, seconds=round(duration, 3))


def bounded_articulation(target, profiles, anchors, rows, first, end):
    """Measure source syllables on the real lead clock, independent of the ranker's tick-grid score."""
    phrases = {p["id"]: {(s["section"], s["voice"]): s["attacks"] for s in p["phrases"]} for p in profiles}
    verified = []
    fastest_alternatives = {}
    dense = len(anchors) > 2 * (end-first)
    for rank, row in enumerate(rows, 1):
        pattern = phrases[row["id"]][row["section"], row["voice"]]

        def measure(rate, offset):
            words, gates, joined = _project_attacks(target, pattern, first, end, rate, offset, True)
            separation = min((float(min(np.diff(stream))) for stream in (words, gates, joined) if len(stream) > 1),
                             default=float("inf"))
            return dict(rate=rate, phaseBeats=offset,
                        playable=bool(len(gates) and separation >= MIN_ATTACK_SECONDS - 1e-8),
                        minimumMs=round(separation*1000, 3) if np.isfinite(separation) else None,
                        wordHits=compare_attacks(anchors, words, target["bars"])["aligned"],
                        singerAttacks=compare_attacks(anchors, joined, target["bars"])["aligned"])

        placement = measure(row["rate"], row["phaseBeats"])
        assert placement["playable"], (target["id"], row["id"], placement)
        verified.append(dict(placement, rank=rank, id=row["id"], title=row["title"]))
        # Enumerate the exact 15 placements of these vocals so a poor lyric
        # rank cannot be excused merely by calling its normal tempo too fast.
        if row["id"] in NAMED.values() or rank == 1:
            alternatives = [measure(rate, offset) for rate in RATES for offset in OFFSETS]
            playable = [p for p in alternatives if p["playable"]]
            fastest = max(p["rate"] for p in playable)
            fastest_alternatives[row["id"]] = dict(selected=placement, fastestPlayableRate=fastest,
                fastestPlayableBest=max((p for p in playable if p["rate"] == fastest), key=lambda p:p["wordHits"]),
                bestPlayableLyrics=max(playable, key=lambda p:p["wordHits"]),
                bestLyricsIgnoringPace=max(alternatives, key=lambda p:p["wordHits"]),
                legalPlacements=len(playable), considered=len(alternatives))
    by_word = lambda r: (r["wordHits"], r["singerAttacks"], -r["rank"])
    by_attack = lambda r: (r["singerAttacks"], r["wordHits"], -r["rank"])
    top, all_words = max(verified[:10], key=by_word), max(verified, key=by_word)
    top_attacks, all_attacks = max(verified[:10], key=by_attack), max(verified, key=by_attack)
    # With no alignment tolerance, this is the maximum number of original
    # carrier attacks a single singer could hit precisely at their onsets.
    exact_grid_max = len(pulses(anchors, MIN_ATTACK_SECONDS - 1e-8))
    # Compare the ten suggestions a member can scan with the best actual
    # playable placement returned for any donor. A dense figure must also
    # offer words on at least half its distinct backing attacks.
    return dict(verifiedPool=len(verified), minimumPermittedMs=MIN_ATTACK_SECONDS*1000,
                maximumExactCarrierOnsetsAtThisPace=exact_grid_max,
                alignmentTolerance="within 3% of the local bar, capped at 75 ms, one-to-one",
                topTenWords=top, bestReturnedWords=all_words,
                topTenArticulation=top_attacks, bestReturnedArticulation=all_attacks,
                sameSectionAlternatives=fastest_alternatives, dense=dense,
                passes=(not dense or (top["wordHits"] >= .5*len(anchors)
                        and top["wordHits"] >= .75*all_words["wordHits"]
                        and top_attacks["singerAttacks"] >= .75*all_attacks["singerAttacks"])))


def focused_results(app, target, profiles, case, out, tmp, make_audio):
    label, _, instrument, first, count = case
    end = first + count
    track = next(p for p in target["parts"] if p["label"].casefold() == instrument.casefold())
    before = time.monotonic()
    pool = [p for p in profiles if p and p.get("id") != target["id"]]
    rows = rank_donors(
        target, pool, limit=len(pool), instrument_ids=[track["id"]], first_bar=first, end_bar=end
    )
    focused = register(rows)
    duration = time.monotonic() - before
    assert rows and all(rows[i]["score"] >= rows[i + 1]["score"] for i in range(len(rows) - 1))
    whole = register(app.rhythm_candidates(target))
    assert target["id"] not in whole and target["id"] not in focused
    a, b = target["bars"][first], target["bars"][end]
    attacks = pulses(n[0] for n in track["notes"] if a <= n[0] < b)
    evidence = dict(
        anchor=label,
        id=target["id"],
        label=target["title"],
        track=track["label"],
        arrangement=target["arrangement"],
        firstBar=first,
        displayBar=target["firstBar"] + first,
        endBar=end,
        seconds=[a, b],
        targetAttacks=len(attacks),
        targetAttacksPerBeat=round(len(attacks) / (4 * count), 3),
        focusedPool=len(focused),
        wholePool=len(whole),
        searchSeconds=round(duration, 3),
        wholeTop10=list(whole.values())[:10],
        focusedTop10=rows[:10],
        named={},
        examples=[],
    )
    evidence["paceAudit"] = bounded_articulation(target, pool, attacks, rows, first, end)
    evidence["gridAudit"] = measured_sixteenths(track, target["bars"], first, end)
    if label in SIXTEENTH_CASES:
        assert all(r["cells"] >= 12 and r["pitches"] >= 3 for r in evidence["gridAudit"]), evidence[
            "gridAudit"
        ]
    if label == "held-strings":
        assert len(attacks) <= count and all(r["cells"] <= 2 for r in evidence["gridAudit"])
    path = out / (label + "-all-ranks.json")
    save(path, dict(whole=list(whole.values()), focused=list(focused.values())))
    evidence["rankFile"] = path.name
    wanted = [rows[0]["id"]]
    for name, key in NAMED.items():
        row = focused.get(key)
        evidence["named"][name] = {"whole": whole.get(key), "focused": row}
        if row:
            donor = app.source(key)
            draft = prepared_window(target, donor, track, first, end, row)
            evidence["named"][name]["attackAudit"] = timing_evidence(target, donor, track, first, end, draft)
            assert not draft_speed_violations(target, {key: donor}, draft["parts"])
            alt = evidence["paceAudit"]["sameSectionAlternatives"][key]["selected"]
            fitted = evidence["named"][name]["attackAudit"]["fitted"]
            assert alt["wordHits"] == fitted["aligned"], (name, label, alt, fitted)
            if name in ("Technologic", "Get Low"):
                assert fitted["dryVoicedSeconds"] > 0, (name, label, fitted)
                wav = tmp / "named-audition.wav"
                render_preview(target, {key: donor}, draft, first, end, 1, wav)
                with wave.open(str(wav)) as stream:
                    pcm = np.frombuffer(stream.readframes(stream.getnframes()), "<i2").astype(float) / 32768
                rms = float(np.sqrt(np.mean(pcm ** 2)))
                assert rms > .0001, (name, label, rms)
                evidence["named"][name]["soloRms"] = round(rms, 6)
    # Include a named donor even if it ranked poorly. The top candidate is always present.
    for key in (NAMED["Technologic"], NAMED["Get Low"], NAMED["Stronger · Daft Punk edition"], NAMED["Gucci Gucci"]):
        if key in focused and key not in wanted:
            wanted.append(key)
    ref = dict(id="measured-window", start=a, end=b)
    if make_audio:
        render_phrase(dict(target, sections=[ref], voices=[track]), ref["id"], track["id"], tmp / "audio.wav")
        evidence["targetAudio"] = encode(tmp / "audio.wav", out / (label + "-target.mp3"))
    for index, key in enumerate(wanted):
        donor = app.source(key)
        row = focused[key]
        sec = next(s for s in donor["sections"] if s["id"] == row["section"])
        voice = next(v for v in donor["voices"] if v["id"] == row["voice"])
        draft = prepared_window(target, donor, track, first, end, row)
        prefix = label + "-" + str(index + 1)
        test = dict(
            title=donor["title"],
            artist=donor["artist"],
            id=key,
            rank=row["rank"],
            section=sec["label"],
            voice=voice["label"],
            rate=row["rate"],
            phaseBeats=row["phaseBeats"],
            score=row["score"],
            attackAudit=timing_evidence(target, donor, track, first, end, draft),
        )
        evidence["examples"].append(test)
        if not make_audio:
            continue
        for suffix, solo in [("mix", None), ("vox", 1)]:
            render_preview(target, {key: donor}, draft, first, end, solo, tmp / "audio.wav")
            test[suffix] = encode(tmp / "audio.wav", out / (prefix + "-" + suffix + ".mp3"))
        test["guide"] = original_phrase(donor, sec, out / (prefix + "-guide.mp3"))
    return evidence


def sequence_comparison(app, target, donor, out, tmp, make_audio):
    drafts = {}
    summaries = []
    for mode in ("loop", "ordered"):
        result = app.rhythm_draft(target, donor, sequence=mode)
        draft = result.get("draft", result)
        parts = draft["parts"]
        sections = Counter(p["section"] for p in parts)
        mics = sorted({p["mic"] for p in parts})
        assert parts and all(p["sourceSong"] == donor["id"] for p in parts)
        assert not draft_speed_violations(target, {donor["id"]:donor}, parts)
        assert sections.keys() <= {s["id"] for s in donor["sections"]}
        assert len(sections) == 1 if mode == "loop" else len(sections) > 1
        assert mics == [1, 2, 3]
        drafts[mode] = draft
        summaries.append(
            dict(
                mode=mode,
                target=target["id"],
                targetTitle=target["title"],
                donor=donor["id"],
                donorTitle=donor["title"],
                chunks=len(parts),
                distinctSections=len(sections),
                selectedMics=mics,
                sectionUses=dict(sections),
            )
        )
    if not make_audio:
        return summaries
    # Use the same six bars including a donor section change. An intro with
    # identical music in both modes is a poor demonstration of their difference.
    first_mic = sorted((p for p in drafts["ordered"]["parts"] if p["mic"] == 1), key=lambda p: p["startBar"])
    for prev, part in zip(first_mic, first_mic[1:]):
        if prev["section"] == part["section"]:
            continue
        change = part["startBar"]
        first = max(0, change - 2)
        end = min(len(target["bars"]) - 1, first + 6)
        waves, signals = [], []
        for summary in summaries:
            mode = summary["mode"]
            wav = tmp / (mode + ".wav")
            render_preview(target, {donor["id"]: donor}, drafts[mode], first, end, None, wav)
            waves.append(wav)
            with wave.open(str(wav)) as stream:
                signals.append(
                    np.frombuffer(stream.readframes(stream.getnframes()), "<i2").astype(float) / 32768
                )
        diff = np.sqrt(np.mean((signals[0] - signals[1]) ** 2))
        if diff < 0.002:
            continue
        for summary, wav in zip(summaries, waves):
            filename = target["id"] + "-" + summary["mode"] + "-sequence.mp3"
            summary.update(
                firstBar=first,
                endBar=end,
                displayBar=first + target["firstBar"],
                transitionBar=change,
                mixDifferenceRms=round(float(diff), 5),
                mix=encode(wav, out / filename),
            )
        return summaries
    raise AssertionError(
        f"No audible six-bar loop/ordered difference at a source transition for {target['title']}"
    )


def sixteenth_regression(cases):
    """A growing catalog may move exact ranks. Enforce a measured relative floor."""
    dense = [c for c in cases if c["anchor"] in SIXTEENTH_CASES]
    control = next(c for c in cases if c["anchor"] == "held-strings")
    rows = []
    for case in dense:
        donor = case["named"]["Technologic"]
        fitted, normal = (donor["attackAudit"][mode] for mode in ("fitted", "unshiftedNormal"))
        rows.append(
            dict(
                target=case["label"],
                rank=donor["focused"]["rank"],
                pool=case["focusedPool"],
                wholeRank=donor["whole"]["rank"],
                wordRecall=fitted["recall"],
                acousticRecall=fitted["recordedGuideTransients"]["recall"],
                normalWordRecall=normal["recall"],
            )
        )
    good = sum(
        r["rank"] / r["pool"] <= 0.25 and r["wordRecall"] >= 0.65 and r["wordRecall"] > r["normalWordRecall"]
        for r in rows
    )
    held = control["named"]["Technologic"]["focused"]["rank"] / control["focusedPool"]
    relative = statistics.median(r["rank"] / r["pool"] for r in rows)
    assert len(dense) == 3
    return dict(
        cases=rows,
        focusedTopTen=sum(r["rank"] <= 10 for r in rows),
        wholeSongTopTen=sum(r["wholeRank"] <= 10 for r in rows),
        upperQuartileWithAlignment=good,
        medianSixteenthRankFraction=relative,
        heldControlRankFraction=held,
        passesRegressionFloor=good >= 2 and relative < held,
        passesFocusedTopTenGoal=sum(r["rank"] <= 10 for r in rows) >= 2,
    )


def chant_regression(cases):
    """Check the unweighted donor rank on the existing fixed backing recordings."""
    ranks = []
    for case in cases:
        result = case["named"]["Get Low"]
        if not result["whole"]:
            raise AssertionError(f"Get Low unavailable against {case['label']}")
        ranks.append(dict(target=case["label"], rank=result["whole"]["rank"], pool=case["wholePool"],
                          section=result["whole"]["sectionLabel"]))
    # Allow the pool to grow. A broadly usable chant should remain a candidate
    # across several different arrangements without needing to win any of them.
    upper_quarter = sum(row["rank"] * 4 <= row["pool"] for row in ranks)
    return dict(recordings=ranks, upperQuarter=upper_quarter, passes=upper_quarter >= 4)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--zone",
        type=Path,
        default=Path(os.environ.get("KARAOKE_MIDI_ZONE", "/mnt/storage/holmes-karaoke/tracks/midi-zone")),
    )
    cli.add_argument("--output-dir", type=Path, default=Path("build/evidence/song-builder/rhythm"))
    cli.add_argument(
        "--audio", action="store_true", help="Render matched/reference MP3s for verification"
    )
    args = cli.parse_args()
    verify_transient_detector()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output_dir, prefix="rhythm-") as temp:
        tmp = Path(temp)
        app = Builder(args.zone, tmp / "scratch.sqlite3")
        entries = app.catalog()
        report = dict(
            sources=source_inventory(app), catalogSize=len(entries), excluded=[], cases=[], sequences=[]
        )
        profiles = []
        for entry in entries:
            try:
                profile = app.profile_cached(entry["id"], entry["revision"])
            except (KeyError, FileNotFoundError, ValueError) as e:
                report["excluded"].append(dict(id=entry["id"], reason=str(e)))
                continue
            if not profile.get("phrases"):
                report["excluded"].append(
                    dict(id=entry["id"], reason="No lyric sections with usable sung MIDI")
                )
                continue
            profiles.append(profile)
        for case in CASES:
            target = app.source(case[1])
            item = focused_results(app, target, profiles, case, args.output_dir, tmp, args.audio)
            report["cases"].append(item)
            print(
                item["label"],
                item["wholePool"],
                item["focusedPool"],
                {
                    k: (v["whole"]["rank"], v["focused"]["rank"])
                    for k, v in item["named"].items()
                    if v["whole"] and v["focused"]
                },
                flush=True,
            )
            save(args.output_dir / "report.json", report)
        donor = app.source(NAMED["Technologic"])
        for case in CASES[:2]:
            target = app.source(case[1])
            report["sequences"].extend(
                sequence_comparison(app, target, donor, args.output_dir, tmp, args.audio)
            )
        report["sixteenthAcceptance"] = dict(sixteenth_regression(report["cases"]), historicalGoal=True)
        report["chantAcceptance"] = dict(chant_regression(report["cases"]), historicalGoal=True)
        active = []
        for case in report["cases"]:
            audit = case["paceAudit"]
            active.append(dict(target=case["label"], pool=audit["verifiedPool"], attacks=case["targetAttacks"],
                               highestWordHitsInTopTen=audit["topTenWords"]["wordHits"],
                               highestWordHitsInPool=audit["bestReturnedWords"]["wordHits"], passes=audit["passes"]))
        report["paceLimitedAcceptance"] = dict(minimumMs=MIN_ATTACK_SECONDS*1000,
                                               cases=active, passes=all(row["passes"] for row in active))
        save(args.output_dir / "report.json", report)
        print("Pace-limited articulation:", json.dumps(report["paceLimitedAcceptance"]), flush=True)
        print("Sixteenth cohort:", json.dumps(report["sixteenthAcceptance"]), flush=True)
        print("Get Low across backing recordings:", json.dumps(report["chantAcceptance"]), flush=True)
        # The historical rank goals stay in the report. They predate the
        # maximum singer pace and do not authorize faster suggestions.
        for case in report["cases"]:
            audit = case["paceAudit"]
            assert audit["verifiedPool"] == case["focusedPool"] and audit["passes"], (case["anchor"], audit)
            for name in ("Technologic", "Get Low"):
                assert case["named"][name]["whole"] and case["named"][name]["focused"], (case["anchor"], name)


if __name__ == "__main__":
    main()
