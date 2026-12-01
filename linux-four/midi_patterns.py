"""Evaluate recording-clock polyphony and recover recurring instrumental patterns from repeated bars."""

import numpy as np
from bisect import bisect_left


def roll(notes, frames, hop=50):
    result = np.zeros((frames, 128), bool)
    for a, b, k in notes:
        lo = max(0, int(np.ceil(a / hop - 0.5)))
        hi = min(frames, int(np.ceil(b / hop - 0.5)))
        if hi > lo:
            result[lo:hi, k] = True
    return result


def bar_grid(bars, duration):
    grid = list(bars)
    while grid[-1] < duration:
        grid.append(grid[-1] + np.median(np.diff(grid[-5:])))
    return np.asarray(grid)


def repeat_patterns(notes, spectra, bars, duration):
    """Vote among acoustically similar bars. Sounding local pitches decide which votes survive."""
    if not notes:
        return []
    grid = bar_grid(bars, duration)
    times = grid[:-1, None] + np.diff(grid)[:, None] * (np.arange(16) + 0.5) / 16
    ix = np.rint(times / 0.05).astype(int).clip(0, len(spectra) - 1)
    magnitude = spectra[ix].copy()
    magnitude /= np.maximum(magnitude.max(axis=2, keepdims=True), 0.12)
    profile = np.sqrt(magnitude.reshape(len(times), 8, 2, 128).mean(axis=2)).reshape((len(times), -1))
    profile /= np.maximum(np.linalg.norm(profile, axis=1, keepdims=True), 0.001)
    similar = profile @ profile.T
    current = roll(notes, len(spectra))[ix]
    retained = [n for n in notes if n[0] < grid[0] * 1000]
    strength = spectra[ix] / np.maximum(spectra[ix].max(axis=2, keepdims=True), 0.15)
    for i, (start, stop) in enumerate(zip(grid, grid[1:])):
        neighbors = np.argsort(-similar[i])[:8]
        neighbors = neighbors[similar[i, neighbors] > 0.77]
        if len(neighbors) < 3:
            retained.extend([a, b, k] for a, b, k in notes if start * 1000 <= a < stop * 1000)
            continue
        votes = current[neighbors].mean(axis=0)
        supported = (votes >= 0.52) & (strength[i] > 0.08)
        # Keep live timing and reattacks. Add only missing repetitions from the bar vote.
        written = current[i].copy()
        for a, b, k in notes:
            if not start * 1000 <= a < stop * 1000:
                continue
            u = min(15, max(0, int((a / 1000 - start) / (stop - start) * 16)))
            v = min(16, max(u + 1, int(np.ceil((b / 1000 - start) / (stop - start) * 16))))
            if votes[u:v, k].max() >= 0.25 or strength[i, u:v, k].mean() > 0.42:
                retained.append([a, b, k])
        missing = supported & ~written
        for k in np.flatnonzero(missing.any(0)):
            edges = np.flatnonzero(np.diff(np.r_[False, missing[:, k], False]))
            for u, v in edges.reshape(-1, 2):
                a = round(1000 * (start + u / 16 * (stop - start)))
                b = min(round(duration * 1000), round(1000 * (start + v / 16 * (stop - start))))
                if b - a >= 90:
                    retained.append([a, b, int(k)])
    return sorted(retained)


def fill_melody(sung, candidates):
    """Place corroborated guide notes in exact gaps between measured sung notes."""
    from bisect import bisect_right

    notes = sorted(sung)
    starts = [n[0] for n in notes]
    # Every accepted candidate also becomes a boundary for subsequent notes.
    for start, end, key in sorted(candidates):
        i = bisect_right(starts, start)
        if i:
            start = max(start, notes[i - 1][1])
        if i < len(notes):
            end = min(end, notes[i][0])
        if end - start >= 55:
            notes.insert(i, [start, end, key])
            starts.insert(i, start)
    return notes


def matched_chart(notes, observed, spectra, duration, *, minimum=0.12):
    """Use chart pitches and reattacks supported by this recording; fit nearby measured attacks."""
    by_key = {}
    for a, b, k in sorted(observed):
        by_key.setdefault(k, []).append((a, b))
    result = []
    for a, b, k in sorted(notes):
        lo, hi = max(0, round(a / 50)), min(len(spectra), max(round(a / 50) + 1, round(b / 50)))
        if hi <= lo:
            continue
        energy = spectra[lo:hi]
        strength = energy[:, k] / np.maximum(0.18, energy.max(1))
        same = by_key.get(k, [])
        j = bisect_left(same, (a, -1))
        neighbors = same[max(0, j - 1) : j + 1]
        hit = min(neighbors, key=lambda n: abs(n[0] - a), default=None)
        if hit and abs(hit[0] - a) <= 95:
            a = round(0.12 * a + 0.88 * hit[0])
            if abs(hit[1] - b) < 130:
                b = round(0.27 * b + 0.73 * hit[1])
        elif np.quantile(strength, 0.55) < minimum or np.quantile(energy[:, k], 0.62) < 0.20:
            continue
        a = max(0, a)
        b = min(b, round(duration * 1000))
        if b - a >= 55:
            result.append([a, b, k])
    # A note with a weak fundamental can be a genuine member of a repeated
    # ostinato. Two locally corroborated repeats and energy at its own pitch
    # support the written attack even when a higher partial dominates it.
    verified = {}
    for a, b, k in result:
        verified.setdefault(k, []).append(a)
    for a, b, k in sorted(notes):
        hits = sorted(verified.get(k, ()))
        j = bisect_left(hits, a)
        if any(abs(t - a) <= 100 for t in hits[max(0, j - 1) : j + 1]):
            continue
        near = [abs(t - a) for t in hits[max(0, j - 6) : j + 6] if 0.11 < abs(t - a) / 1000 < 1.3]
        if len(near) < 2:
            continue
        # At least two hits lie on a common subdivision of this pitch's pulse.
        pulse = min(near)
        if pulse > 600 or not any(abs(d / pulse - round(d / pulse)) < 0.12 for d in sorted(near)[1:]):
            continue
        u, v = max(0, round(a / 50)), min(len(spectra), max(round(a / 50) + 1, round(b / 50)))
        window = spectra[u:v]
        if (
            len(window)
            and np.quantile(window[:, k] / np.maximum(0.2, window.max(1)), 0.65) > 0.055
            and np.max(window[:, k]) > 0.35
        ):
            result.append([a, b, k])
    return sorted(result)


def comparisons(reference, candidates, first, stop):
    """Frame precision and recall against an aligned arrangement, split by its sounding keys."""
    frames = int(np.ceil(stop * 20)) + 2
    truth = roll(reference, frames)
    times = (np.arange(frames) + 0.5) * 0.05
    count = truth.sum(1)
    groups = {"sparse": (count >= 1) & (count <= 2), "dense": count >= 4}
    result = []
    for label, notes in candidates.items():
        guess = roll(notes, frames)
        row = {"method": label}
        for band, mask in groups.items():
            take = mask & (times >= first) & (times <= stop)
            hit = (guess[take] & truth[take]).sum()
            row[band] = {
                "frames": int(take.sum()),
                "precision": round(hit / max(1, guess[take].sum()), 3),
                "recall": round(hit / max(1, truth[take].sum()), 3),
            }
        result.append(row)
    return result


def transfer_bars(notes, bounds, spectra, bars, duration):
    """Extend a chart excerpt only to bars with matching pitched sound on the same stem."""
    grid = bar_grid(bars, duration)
    sample = grid[:-1, None] + np.diff(grid)[:, None] * (np.arange(16) + 0.5) / 16
    features = spectra[np.rint(sample / 0.05).astype(int).clip(0, len(spectra) - 1)].copy()
    features /= np.maximum(features.max(2, keepdims=True), 0.4)
    flat = features.reshape(len(sample), -1)
    flat /= np.maximum(np.linalg.norm(flat, axis=1, keepdims=True), 0.001)
    known = np.flatnonzero((grid[:-1] >= bounds[0]) & (grid[1:] <= bounds[1]))
    if not len(known):
        return [], []
    matches = flat @ flat[known].T
    addition = []
    used = []
    for i, (lo, hi) in enumerate(zip(grid, grid[1:])):
        if lo < bounds[1] and hi > bounds[0]:
            continue
        j = known[matches[i].argmax()]
        if matches[i].max() < 0.85:
            continue
        src, stop = grid[j : j + 2]
        bar = []
        for a, b, k in notes:
            if not src <= a / 1000 < stop:
                continue
            aa = lo + (a / 1000 - src) * (hi - lo) / (stop - src)
            bb = min(duration, lo + (min(b / 1000, stop) - src) * (hi - lo) / (stop - src))
            u = max(0, min(15, int((aa - lo) / (hi - lo) * 16)))
            if features[i, u, k] > 0.13 and bb - aa > 0.05:
                bar.append([round(aa * 1000), round(bb * 1000), k])
        if bar:
            addition.extend(bar)
            used.append(int(i))
    return sorted(addition), used


def pulse_grid(path, measured, duration):
    """Use a steady drum clock only when successive sections independently support the same pulse."""
    import subprocess
    from scipy import signal, ndimage

    sr = 8000
    x = np.frombuffer(
        subprocess.check_output(
            ["ffmpeg", "-v", "error", "-i", str(path), "-ar", str(sr), "-ac", "1", "-f", "f32le", "-"]
        ),
        "<f4",
    )
    f, t, z = signal.stft(x, sr, nperseg=320, noverlap=240)
    onset = np.maximum(0, np.diff(np.log1p(500 * abs(z)), axis=1, prepend=0))
    pulse = onset[f < 4200].mean(0)
    pulse = np.minimum(2, pulse / (ndimage.uniform_filter1d(pulse, 151) + 0.001))
    bpm = 240 / np.median(np.diff(measured))
    rates = np.arange(0.96 * bpm, 1.04 * bpm + 0.01, 0.025) / 60
    blocks = []
    for left in np.arange(0, duration - 12, 16):
        keep = (t >= left) & (t < left + 16)
        if pulse[keep].sum() < 15:
            continue
        wave = np.exp(-2j * np.pi * rates[:, None] * t[keep])
        blocks.append(wave @ pulse[keep] / pulse[keep].sum())
    if len(blocks) < 4:
        return np.asarray(measured), False
    amplitudes = np.asarray(blocks)
    mean = amplitudes.mean(0)
    j = int(abs(mean).argmax())
    coherence = abs(mean[j]) / max(0.001, np.mean(abs(amplitudes[:, j])))
    if coherence < 0.82 or abs(mean[j]) < 0.15:
        return np.asarray(measured), False
    beat = 1 / rates[j]
    phase = (-np.angle(mean[j]) / (2 * np.pi) * beat - 0.012) % beat
    start = phase + round((measured[0] - phase) / beat) * beat
    return np.arange(start, duration + 4 * beat, 4 * beat), True
