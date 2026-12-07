"""Recover simultaneous lyric and pitch evidence on a playlist recording's own clock."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
import fcntl
import hashlib
import errno
import os
import subprocess
import json
import re
from pathlib import Path
import tempfile

import numpy as np
from scipy.io import wavfile

from backing_harmonies import (
    articulate_notes,
    intervals,
    merge_spans,
    shared_articulation,
    shared_words,
    singer_notes,
    split_notes,
    vocal_activity,
)
from backing_stems import separate_guide
from import_queue import read, save
from transcript_audit import digest, recognizer, tokens
import harmony_word_alignment
from harmony_pitch_evidence import pitched_backing

VERSION = 4


def lead_rows(data):
    rows = data["rows"]
    if isinstance(rows, dict):
        return rows.get(data["extraction"]["lyricPart"], rows.get("lead", []))
    return rows


def independent_passages(data):
    ext = data["extraction"]
    spans = []
    for ident, part in ext.get("parts", {}).items():
        if ident == ext["lyricPart"] or ident in (
            "recorded-lead",
            "recorded-lead-harmony",
        ):
            continue
        if part.get("separateLyrics") or part.get("role") in (
            "lead-vocal",
            "backing-vocal",
            "backing-vocal-loop",
        ):
            spans.extend(part.get("phraseSpansMs", ()))
            for _, times in part.get("rows", ()):
                if times:
                    spans.append([times[0][0], times[-1][1]])
    return merge_spans(spans)


def input_stamp(job, data, *, version=VERSION):
    source = read(job / "source.json")
    guide = read(job / "stems-verified.json")["guide"]
    payload = [
        version,
        source["sha256"],
        source["seconds"],
        guide,
        digest(job / "vocals-notes.json"),
        data["rows"],
        [data.get("lyricTiming", {}).get(k) for k in ("language", "method")],
        data["extraction"]["lyricPart"],
    ]
    excluded = independent_passages(data)
    if excluded:
        payload.append(excluded)
    return hashlib.sha256(
        json.dumps(payload, separators=(",", ":")).encode()
    ).hexdigest()


def candidate_spans(events):
    """Use the existing polyphonic guide transcription to locate sustained simultaneous pitches."""
    active, spans = [], []
    for a, b, key, velocity in sorted(events):
        active = [note for note in active if note[1] > a]
        for _, end, other, strength in active:
            stop = min(end, b)
            if (
                abs(key - other) >= 2
                and stop - a >= 90
                and min(strength, velocity) >= 43
            ):
                spans.append([a, stop])
        active.append([a, b, key, velocity])
    return merge_spans(spans)


def observations(lead, backing, candidates, language, scratch):
    """Recognize short normalized passages so a quiet backing is audible after an instrumental intro."""
    from scipy import ndimage

    rate, hop = 16000, 320

    def mono(path):
        raw = subprocess.check_output(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-i",
                path,
                "-ar",
                str(rate),
                "-ac",
                "1",
                "-f",
                "f32le",
                "-",
            ]
        )
        return np.frombuffer(raw, "<f4")

    left, right = mono(lead), mono(backing)
    if abs(len(left) - len(right)) > hop:
        raise ValueError("Separated vocals have different sample clocks")
    count = min(len(left), len(right)) // hop
    if not count:
        return [], []

    def energy(x):
        return np.sqrt(np.mean(x[: count * hop].reshape(count, hop) ** 2, axis=1))

    front, back = energy(left), energy(right)
    active = (
        (back > max(0.001, 0.035 * np.percentile(back, 98)))
        & (front > max(0.001, 0.035 * np.percentile(front, 98)))
        & (back > 0.06 * front)
    )
    plausible = np.zeros(count, bool)
    for a, b in candidates:
        plausible[max(0, a // 20 - 8) : min(count, b // 20 + 9)] = True
    active &= plausible
    edges = np.flatnonzero(np.diff(np.r_[False, active, False])).reshape(-1, 2)
    regions = merge_spans(
        ([max(0, a * 20 - 450), min(count * 20, b * 20 + 450)] for a, b in edges),
        gap=1400,
    )
    observe, _, _ = recognizer(scratch / "words", language)
    heard = [[], []]
    for lo, hi in regions:
        if hi - lo < 650:
            continue
        while lo < hi:
            stop = min(lo + 24000, hi)
            if stop < hi:
                # Cut a long chorus in a rest within the last four seconds.
                i = int(
                    np.argmin(
                        ndimage.uniform_filter1d(
                            back[(stop - 4000) // 20 : stop // 20], 9
                        )
                    )
                )
                stop = stop - 4000 + i * 20
            for s, pcm in enumerate((right, left)):
                clip = pcm[lo * 16 : stop * 16]
                scale = np.percentile(np.abs(clip), 99.5)
                if scale < 0.001:
                    continue
                path = scratch / "phrase.wav"
                wavfile.write(
                    path,
                    rate,
                    (32760 * np.clip(0.78 * clip / scale, -1, 1)).astype("<i2"),
                )
                words = observe(path)["words"]
                if s == 0 and not words:
                    break
                heard[s].extend(
                    [[word], [[a + lo, min(stop, b + lo)]]]
                    for a, b, word in words
                    if 0 <= a < b and a + lo < stop
                )
            lo = stop
    return heard[1], heard[0]


def matching_phrases(rows, lead, backing, *, estimated_clock=False):
    # Whisper word offsets are approximate. The two singers must independently
    # produce a consecutive sequence. Only use the guide to corroborate its text.
    both = shared_words(lead, backing, aligned=False)
    if not both:
        return []
    reference = {}
    for words, times in rows:
        for word, (a, b) in zip(words, times):
            for token in tokens(word):
                reference.setdefault(token, []).append((a, b))
    result = []
    for a, b in both:
        matched = []
        for words, times in backing:
            for word, (lo, hi) in zip(words, times):
                if (
                    lo < b
                    and hi > a
                    and any(
                        x <= hi + 1500 and lo <= y + 1500
                        for x, y in reference.get(word, ())
                    )
                ):
                    matched.append([max(lo, a), min(hi, b)])
        if len(matched) >= 2:
            result.extend(merge_spans(matched))
        elif estimated_clock:
            # A language guessed from an intro can leave a nonsense lyric sheet.
            # Require a longer coincident sequence on both isolated microphones.
            def heard_in(lane):
                return {
                    token
                    for labels, times in lane
                    for w, (lo, hi) in zip(labels, times)
                    if lo < b and hi > a
                    for token in tokens(w)
                }

            shared = heard_in(lead) & heard_in(backing)
            if len(shared) >= 3 and sum(map(len, shared)) >= 9:
                result.append([a, b])
    return merge_spans(result)


def pitch_chart(lead, backing, seconds, spans, guide_notes):
    """Track the separated performances only around corroborated lyrics, including consonants."""
    front, frication = vocal_activity(lead, seconds)
    back, _ = vocal_activity(backing, seconds)
    size = min(len(front), len(back))
    shared = shared_articulation(front[:size], frication[:size], back[:size])
    from collections import defaultdict

    by_key = defaultdict(list)
    for a, b, k, v in guide_notes:
        by_key[k].append([a, b])
    for k, ranges in by_key.items():
        by_key[k] = merge_spans(ranges)
    lead_events, backing_events = [], []
    for lo, hi in merge_spans(
        [[max(0, a - 350), min(round(seconds * 1000), b + 350)] for a, b in spans],
        gap=1200,
    ):
        start, duration = lo / 1000, (hi - lo) / 1000
        lead_events.extend(
            [a + lo, b + lo, k, v] for a, b, k, v in singer_notes(lead, start, duration)
        )
        solo = [
            [a + lo, b + lo, k, v]
            for a, b, k, v in singer_notes(backing, start, duration)
        ]
        candidates = [
            note for note in guide_notes if note[0] < hi and note[1] > lo
        ] + solo
        backing_events.extend(pitched_backing(lead, backing, lo, hi, candidates))

    def supported(events):
        clipped = []
        for note in events:
            a, b, k, v = note
            pieces, _ = split_notes([note], by_key[k])
            if sum(y - x for x, y, _, _ in pieces) < min(65, 0.55 * (b - a)):
                continue
            # Basic Pitch starts on the vowel. Retain articulation near a
            # supported pitch, but never bridge an entire unsupported note.
            around = merge_spans(
                [[max(a, x - 85), min(b, y + 85)] for x, y, _, _ in pieces]
            )
            clipped.extend([x, y, k, v] for x, y in around)
        return clipped

    left = supported(articulate_notes(lead_events, front, seconds))
    right = articulate_notes(backing_events, shared, seconds)
    chart = intervals(left, right)
    pitched = intervals(supported(lead_events), backing_events)
    result = []
    for a, b in spans:
        owned, _ = split_notes(chart, [[a, b]])
        # Reject bleed and momentary pitch disagreement during an attack.
        # Keep unisons that are part of a line with a sustained distinct pitch.
        observed, _ = split_notes(pitched, [[a, b]])
        if (
            sum(y - x for x, y, keys in observed if any(abs(k) >= 2 for k in keys))
            >= 180
        ):
            result.extend(owned)
    return result


def archived_singers(job, scratch, isolates=None):
    # The original mixed guide is immutable. A content-addressed directory lets
    # independent lyric and pitch passes reuse the exact same two singer stems.
    guide_hash = read(job / "stems-verified.json")["guide"]
    if not re.fullmatch(r"[0-9a-f]{64}", guide_hash):
        raise ValueError("Missing verified vocal guide hash")
    target = job / ("mdx-karaoke2-" + guide_hash)
    names = ("lead", "backing-vocals")
    paths = tuple(target / (name + ".flac") for name in names)
    if not all(path.is_file() for path in paths):
        if isolates is None:
            guide = next(
                (
                    job / name
                    for name in ("guide.wv", "guide.wav")
                    if (job / name).is_file()
                ),
                None,
            )
            if guide is None:
                raise FileNotFoundError(f"Missing verified vocal guide in {job}")
            isolates = scratch
            separate_guide(guide, isolates)
        with tempfile.TemporaryDirectory(dir=job, prefix=".harmony-audio-") as tmp:
            folder = Path(tmp)
            for name in names:
                subprocess.run(
                    [
                        "ffmpeg",
                        "-nostdin",
                        "-v",
                        "error",
                        "-i",
                        isolates / (name + ".wav"),
                        "-c:a",
                        "flac",
                        "-sample_fmt",
                        "s16",
                        "-compression_level",
                        "2",
                        folder / (name + ".flac"),
                    ],
                    check=True,
                )
            try:
                folder.rename(target)
            except OSError as error:
                if error.errno not in (errno.EEXIST, errno.ENOTEMPTY):
                    raise
                for path in paths:
                    if not path.is_file():
                        try:
                            os.link(folder / path.name, path)
                        except FileExistsError:
                            pass
    return paths


def analyze(job, data, scratch, isolates=None):
    notes = read(job / "vocals-notes.json")
    candidate = candidate_spans(notes)
    meta = dict(
        version=VERSION,
        input=input_stamp(job, data),
        candidateMs=sum(b - a for a, b in candidate),
    )
    if data.get("lyricTiming", {}).get("method") == "Instrumental edition":
        return dict(meta, status="instrumental"), []
    rows = lead_rows(data)
    if not rows or not candidate:
        return dict(
            meta, status="no-words" if not rows else "no-simultaneous-pitches"
        ), []
    lead, backing = archived_singers(job, scratch, isolates)
    meta["stems"] = {
        key: str(path.relative_to(job))
        for key, path in (("lead", lead), ("backing", backing))
    }
    seconds = read(job / "source.json")["seconds"]
    timing = data.get("lyricTiming", {})
    language = timing.get("language") or "auto"
    uncertain_language = (
        not language.startswith("en")
        and timing.get("method") == "Whisper word-timing estimates"
    )
    previous = data.get("harmonyExtraction", {})
    if (
        not uncertain_language
        and previous.get("version") == 3
        and "phraseSpansMs" in previous
        and previous.get("wordEvidence")
        and previous.get("input") == input_stamp(job, data, version=3)
    ):
        # Version four changes the pitch evidence. A verified word alignment on
        # these exact stems and this lyric clock can be reused.
        spans = previous["phraseSpansMs"]
        meta["wordEvidence"] = previous["wordEvidence"]
    elif language.startswith("en") and harmony_word_alignment.tools():
        spans = harmony_word_alignment.corroborate(rows, lead, backing, candidate)
        meta["wordEvidence"] = (
            "independent English CTC letter probabilities and timing on both singers"
        )
    else:
        recognition_language = "auto" if uncertain_language else language
        front, back = observations(
            lead, backing, candidate, recognition_language, scratch
        )
        spans = matching_phrases(rows, front, back, estimated_clock=uncertain_language)
        meta["wordEvidence"] = (
            "independent overlapping recognized words on both singers"
        )
    _, spans = split_notes(spans, independent_passages(data))
    chart = pitch_chart(lead, backing, seconds, spans, notes) if spans else []
    status = (
        "detected" if chart else "no-distinct-pitch" if spans else "no-shared-words"
    )
    return dict(
        meta,
        status=status,
        phraseSpansMs=spans,
        role="lead-harmony",
        follows=data["extraction"]["lyricPart"],
        separateLyrics=False,
    ), chart


@contextmanager
def lease(job):
    with (job / ".lease").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def publish(job, metadata, evidence, chart):
    # Caller holds the recording lease. Concurrent lyric/key updates are retained.
    if input_stamp(job, metadata) != evidence["input"]:
        raise ValueError("Recording or lyric timing changed during harmony extraction")
    ext = metadata["extraction"]
    primary = ext["lyricPart"]
    parts = ext.setdefault("parts", {})
    by_lead = metadata.setdefault("backingHarmonyByLead", {})
    if evidence.get("stems"):
        lead = primary
        if parts.get(primary, {}).get("role") != "lead-vocal":
            lead = "recorded-lead"
            parts[lead] = dict(
                role="lead-vocal",
                label="Isolated lead",
                audio=evidence["stems"]["lead"],
            )
        evidence["follows"] = lead
        by_lead[lead] = chart
        spans = evidence.get("phraseSpansMs", [])
        if spans:
            parts["recorded-lead-harmony"] = dict(
                role="lead-harmony",
                label="Same-word backing",
                follows=lead,
                separateLyrics=False,
                phraseSpansMs=spans,
                intervalsMs=chart,
                source=evidence["wordEvidence"],
            )
        else:
            parts.pop("recorded-lead-harmony", None)
    else:
        parts.pop("recorded-lead-harmony", None)
        parts.pop("recorded-lead", None)
        by_lead.pop("recorded-lead", None)
    by_lead[primary] = chart
    metadata.update(harmonyExtraction=evidence, backingHarmonyMs=chart)
    save(job / "analysis.json", metadata)


def current(job, data):
    evidence = data.get("harmonyExtraction", {})
    if not evidence and data.get("backingHarmonyMs"):
        return True
    if evidence.get("phraseSpansMs") and "recorded-lead-harmony" not in data[
        "extraction"
    ].get("parts", {}):
        return False
    return (
        data.get("harmonyExtraction", {}).get("input") == input_stamp(job, data)
        and "backingHarmonyMs" in data
        and all(
            (job / name).is_file()
            for name in data["harmonyExtraction"].get("stems", {}).values()
        )
    )


def recover(job, *, isolates=None, locked=False):
    data = read(job / "analysis.json")
    if current(job, data):
        return data.get("harmonyExtraction", {}).get("status", "existing-chart")
    with tempfile.TemporaryDirectory(prefix="playlist-harmony-") as tmp:
        evidence, chart = analyze(job, data, Path(tmp), isolates)
    with nullcontext() if locked else lease(job):
        data = read(job / "analysis.json")
        if not data.get("harmonyExtraction") and data.get("backingHarmonyMs"):
            return "existing-chart"
        publish(job, data, evidence, chart)
    return evidence["status"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recordings", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument(
        "--list",
        action="store_true",
        help="List current playable charts in the queue without running the models",
    )
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive")
    jobs = sorted(p.parent for p in args.recordings.glob("*/complete.json"))
    if args.list:
        for job in jobs:
            data = read(job / "analysis.json")
            if data.get("backingHarmonyMs") and current(job, data):
                duration = sum(b - a for a, b, _ in data["backingHarmonyMs"]) / 1000
                print(
                    f"{data['artist']} — {data['title']}\t{duration:.1f} s\t{job.name}"
                )
        return 0

    def run(job):
        try:
            status = recover(job)
            print(f"{job.name}\t{status}", flush=True)
            return True
        except Exception as error:
            print(f"{job.name}\terror\t{error}", flush=True)
            return False

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        return int(sum(pool.map(run, jobs)) != len(jobs))


if __name__ == "__main__":
    raise SystemExit(main())
