"""Measure repeated pitched figures on a separated instrument's recording clock."""

import numpy as np


def recurring_cells(strength, attacks, times, pitches, cells_per_bar, *, hop, floor, gate):
    """Use neighboring performances of the same bar to identify the moving note.

    The incoming times are subdivisions of the performance, including silent cells.
    An onset and pitched energy must also be present in the current performance.
    """
    pitches = np.asarray(pitches)
    times = np.asarray(times)
    if len(times) < 2 or not len(pitches):
        return []
    step = float(np.median(np.diff(times)))
    frames = np.rint(times / hop).astype(int)
    after = np.arange(max(1, round(.012 / hop)), max(3, round(min(.077, .65 * step) / hop)))
    before = np.arange(-max(3, round(.046 / hop)), -1)

    def window(offsets):
        ix = np.clip(frames[:, None] + offsets, 0, len(strength) - 1)
        return strength[ix].mean(1)

    current = window(after)
    distinct = np.maximum(0, current - .74 * window(before))
    pad = -len(times) % cells_per_bar
    bars = np.pad(distinct, ((0, pad), (0, 0))).reshape(-1, cells_per_bar, len(pitches))
    flat = bars.reshape(len(bars), -1)
    flat = flat / np.maximum(1e-9, np.linalg.norm(flat, axis=1, keepdims=True))
    similarity = flat @ flat.T
    pat = distinct.copy()
    for i, matches in enumerate(similarity):
        best = np.argsort(matches)[-7:]
        best = best[matches[best] >= .74]
        if len(best) < 3:
            continue
        votes = bars[best] / np.maximum(floor * .2, bars[best].max(2, keepdims=True))
        count = min(cells_per_bar, len(times) - i * cells_per_bar)
        section = slice(i * cells_per_bar, i * cells_per_bar + count)
        pat[section] *= .25 + np.median(votes, axis=0)[:count]

    threshold = max(.002, np.percentile(attacks, 85) * .12)
    radius = max(1, round(min(.026, step / 6) / hop))
    notes = []
    for i, frame in enumerate(frames):
        lo = max(0, frame - radius)
        hi = min(len(attacks), frame + radius + 1)
        if hi <= lo:
            continue
        peak = lo + int(np.argmax(attacks[lo:hi]))
        key = int(pat[i].argmax())
        if (attacks[peak] < threshold or distinct[i, key] < floor
                or current[i, key] < .24 * current[i].max()):
            continue
        start = max(0, round(1000 * peak * hop))
        end = min(round(len(attacks) * hop * 1000), start + round(step * gate * 1000))
        if end > start:
            notes.append([start, end, int(pitches[key]), 80])
    return notes
