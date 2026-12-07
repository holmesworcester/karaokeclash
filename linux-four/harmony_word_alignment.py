"""Corroborate consecutive sung words against two independent English CTC observations."""

from functools import lru_cache
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import re

import numpy as np
from backing_harmonies import merge_spans


@lru_cache(maxsize=1)
def tools():
    kit = Path(
        os.environ.get(
            "KARAOKE_SKILL_TOOLS", "/mnt/storage/holmes-wt/karaoke-is-all-you-need"
        )
    )
    model = kit / "build/models/align.onnx"
    vocab = kit / "build/models/vocab.json"
    script = kit / "scripts/align.py"
    if not all(path.is_file() for path in (model, vocab, script)):
        return None
    spec = spec_from_file_location("karaoke_word_aligner", script)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.infer, model, json.loads(vocab.read_bytes())


def trace(emission, left, right, sequence, skip):
    """Find the best CTC spelling anywhere in the local window, then locate each letter's peak."""
    if right - left < len(sequence) // 2:
        return None
    count = len(sequence)
    cost = np.full(count, -np.inf, np.float32)
    cost[0] = 0
    choices = np.zeros((right - left, count), np.uint8)
    ways = np.full((3, count), -np.inf, np.float32)
    best = -np.inf
    for j, frame in enumerate(emission[left:right]):
        ways[0] = cost
        ways[1, 1:] = cost[:-1]
        ways[2, 2:] = np.where(skip, cost[:-2], -np.inf)
        choices[j] = ways.argmax(axis=0)
        cost = ways.max(axis=0) + frame[sequence]
        cost[0] = 0
        if cost[-2] > best:
            best, end = cost[-2], j
    if not np.isfinite(best):
        return None
    state = count - 2
    peaks = np.full(count // 2, -np.inf)
    times = np.zeros(count // 2, int)
    for j in range(end, -1, -1):
        i = state // 2
        if state % 2:
            value = emission[left + j, sequence[state]]
            if value > peaks[i]:
                peaks[i], times[i] = value, (left + j) * 20
        state -= int(choices[j, state])
        if state == 0:
            break
    return np.exp(peaks), times


def word_pairs(rows, left, right, vocab, candidates):

    words = [
        (re.sub("[^A-Z']", "", w.upper().replace("’", "'")), a, b)
        for labels, spans in rows
        for w, (a, b) in zip(labels, spans)
    ]
    ends = np.array([b for _, b in candidates])
    limit = min(len(left), len(right))
    result = []
    for (first, a, b), (second, c, d) in zip(words, words[1:]):
        # Whisper can leave singing on either side of a rough word boundary.
        # Never bridge a rest or the overlap of two separately timed lyric lanes.
        if not first or not second or c < a or c - b > 500 or d - a > 8000:
            continue
        i = ends.searchsorted(a - 450)
        if i >= len(ends) or candidates[i][0] >= d + 450:
            continue
        spelling = first + "|" + second
        if len(first + second) < 5 or not all(ch in vocab for ch in spelling):
            continue
        seq = np.full(2 * len(spelling) + 1, vocab["<pad>"], int)
        seq[1::2] = [vocab[ch] for ch in spelling]
        skip = (seq[2:] != seq[:-2]) & (seq[2:] != vocab["<pad>"])
        lo, hi = max(0, (a - 1350) // 20), min(limit, (d + 1350) // 20)
        lead = trace(left, lo, hi, seq, skip)
        backing = trace(right, lo, hi, seq, skip)
        if lead is None or backing is None:
            continue
        probabilities, times = (
            np.stack([lead[0], backing[0]]),
            np.stack([lead[1], backing[1]]),
        )
        for part in (slice(0, len(first)), slice(len(first) + 1, None)):
            evidence = probabilities[:, part]
            drift = np.abs(np.diff(times[:, part], axis=0)[0])
            # Both words need acoustic support from each singer, at the same
            # attacks. A forced path through silence also spells the supplied text.
            if (
                np.any(evidence.mean(axis=1) < 0.18)
                or np.any((evidence > 0.10).mean(axis=1) < 0.40)
                or np.median(drift) > 100
                or (drift <= 180).mean() < 0.67
            ):
                break
        else:
            # The last CTC letter often precedes the vowel release. Bound its
            # extension by the source word clock and the isolated sounding notes.
            start = max(0, int(times[:, 0].max()) - 60)
            end = int(times[:, -1].min()) + 100
            end = max(end, min(d, end + 250))
            if start < end:
                result.append([start, end])
    return merge_spans(result)


def corroborate(rows, lead, backing, candidates):
    infer, model, vocab = tools()
    return word_pairs(
        rows, infer(lead, model), infer(backing, model), vocab, candidates
    )
