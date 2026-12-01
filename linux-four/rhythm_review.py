"""Recover score rhythms on the attack clock of a specific recording."""

from collections import defaultdict

import numpy as np
from scipy import ndimage, signal
import subprocess


def attack_envelope(path):
    rate = 16000
    x = np.frombuffer(
        subprocess.check_output(
            ["ffmpeg", "-v", "error", "-i", str(path), "-ar", str(rate), "-ac", "1", "-f", "f32le", "-"]
        ),
        "<f4",
    )
    freq, times, transform = signal.stft(x, rate, nperseg=384, noverlap=304)
    magnitude = np.log1p(1000 * abs(transform[(freq > 120) & (freq < 5000)]))
    flux = np.maximum(0, np.diff(magnitude, axis=1, prepend=0)).mean(0)
    baseline = ndimage.uniform_filter1d(flux, 101)
    return times, np.clip((flux - baseline) / np.maximum(baseline, 0.012), 0, 5)


def attack_clock(mapping, observations):
    """Refit the chroma alignment to repeated attacks without shifting individual chord members."""
    x, y = np.asarray(mapping["chart"]), np.asarray(mapping["recording"])
    if len(x) < 6:
        return mapping
    slope = np.median((y[5:] - y[:-5]) / (x[5:] - x[:-5]))
    knots = np.unique(np.r_[0, np.arange(4, x[-1], 4), x[-1]])
    offsets = []
    for at in knots:
        mask = abs(x - at) <= 7
        base = np.median((y - slope * x)[mask])
        shifts = base + np.arange(-0.105, 0.106, 0.005)
        scores = np.zeros_like(shifts)
        for attacks, (times, flux) in observations:
            near = attacks[abs(attacks - at) <= 6]
            if len(near) >= 3:
                locations = near[:, None] * slope + shifts
                scores += np.interp(locations, times, flux, left=0, right=0).mean(0)
        offsets.append(shifts[(scores - 0.45 * abs(shifts - base)).argmax()] if scores.max() else base)
    # Adjacent chart sections can have extra beats. Smooth only within one local alignment.
    clean = []
    for i, delta in enumerate(offsets):
        neighbors = np.asarray(offsets[max(0, i - 2) : i + 3])
        clean.append(np.median(neighbors[abs(neighbors - delta) < 0.075]))
    new = knots * slope + clean
    if np.any(np.diff(new) <= 0):
        raise ValueError("Nonmonotone attack clock")
    return dict(mapping, chart=knots.tolist(), recording=new.tolist())


def supported_groups(notes, energy, *, floor, relative, phrase=4, low=0, high=127):
    """Keep the rhythm of locally corroborated pitch patterns, including softer retriggers.

    Pool the evidence for the same written pitch over a short phrase. A quiet reattack
    between two repetitions can have much less spectral energy than its neighbors.
    """
    grouped = defaultdict(list)
    for a, b, k, *_ in notes:
        if low <= k <= high:
            grouped[k, a // (1000 * phrase)].append((a, b, k))
    accepted = []
    for (key, _), group in grouped.items():
        samples = []
        for a, b, _ in group:
            lo = max(0, round(a / 50))
            hi = min(len(energy), max(lo + 1, round(min(b, a + 220) / 50)))
            f = energy[lo:hi]
            if not len(f):
                samples.append((0.0, 0.0))
                continue
            samples.append(
                (np.quantile(f[:, key], 0.7), np.quantile(f[:, key] / np.maximum(0.12, f.max(1)), 0.7))
            )
        confirm = [a >= floor and r >= relative for a, r in samples]
        repeated = len(group) >= 3 and np.mean(confirm) >= 0.5
        accepted.extend(
            list(note)
            for note, ok, (a, r) in zip(group, confirm, samples)
            if ok or (repeated and a > 0.22 * floor and r > 0.18 * relative)
        )
    return sorted(accepted)


def retrigger_notes(notes, separation_ms=18):
    """Union simultaneous doublings, but release a sounding key when it is struck again."""
    by_key = defaultdict(list)
    for start, end, key, *_ in sorted(notes):
        spans = by_key[key]
        if spans and start <= spans[-1][0] + separation_ms:
            spans[-1][1] = max(spans[-1][1], end)
        else:
            if spans:
                spans[-1][1] = min(spans[-1][1], start)
            spans.append([start, end, key])
    return sorted(n for spans in by_key.values() for n in spans)


def restore_chart_voice(measured, written, solo):
    """Place corroborated sung attacks on the chart rhythm; keep measured singing in other gaps."""
    keys = np.asarray([n[2] for n in written])
    centers = np.asarray([round((0.55 * a + 0.45 * b) / 50) for a, b, *_ in written]).clip(
        0, len(solo) - 1
    )
    delta = max((-24, -12, 0, 12), key=lambda d: solo[centers, (keys + d).clip(0, 127)].sum())
    accepted = []
    for a, b, k, *_ in written:
        k += delta
        if not 0 <= k < 128:
            continue
        lo, hi = max(0, round(a / 50)), min(len(solo), max(round(a / 50) + 1, round(b / 50)))
        f = solo[lo:hi]
        if len(f) and f[:, k].sum() >= max(2, 0.20 * f.sum()) and (f[:, k] > 0).mean() >= 0.18:
            voiced = np.flatnonzero(f[:, k] > 0)
            # Leave the written attack intact for a briefly scooped syllable. A
            # long rest at either edge of an arranger's guide should stay silent.
            if (voiced[0] + lo) * 50 - a > 105:
                a = int((voiced[0] + lo) * 50)
            b = int(min(b, (voiced[-1] + lo + 1) * 50 + 25))
            if b - a >= 35:
                accepted.append([a, b, k])
    # Melodic lines are monophonic. Where the chart misses the recording, retain
    # all uncovered measured intervals, including pickups before a written note.
    bounds = []
    for a, b, _ in sorted(accepted):
        if bounds and a <= bounds[-1][1] + 28:
            bounds[-1][1] = max(b, bounds[-1][1])
        else:
            bounds.append([a, b])
    for a, b, k in measured:
        for lo, hi in bounds:
            if hi <= a:
                continue
            if lo >= b:
                break
            if lo - a >= 55:
                accepted.append([a, lo, k])
            a = max(a, hi)
        if b - a >= 55:
            accepted.append([a, b, k])
    # A guide channel can briefly voice two pitches at once. Resolve that overlap
    # against the solo fundamental rather than playing a chord in the singer's lane.
    melody = []
    for a, b, k in sorted(accepted):
        if melody and a == melody[-1][0]:
            frame = solo[round(a / 50) : max(round(a / 50) + 1, round(min(b, melody[-1][1]) / 50))]
            if frame[:, k].sum() <= frame[:, melody[-1][2]].sum():
                continue
            melody.pop()
        if melody:
            melody[-1][1] = min(melody[-1][1], a)
        melody.append([a, b, k])
    return [n for n in melody if n[1] - n[0] >= 28]


def vocal_fingerprints(path):
    rate = 8000
    x = np.frombuffer(
        subprocess.check_output(
            ["ffmpeg", "-v", "error", "-i", str(path), "-ar", str(rate), "-ac", "1", "-f", "f32le", "-"]
        ),
        "<f4",
    )
    f, _, spectrum = signal.stft(x, rate, nperseg=640, noverlap=560)
    bands = np.sqrt(abs(spectrum[(f >= 110) & (f <= 3400)]))
    return bands / np.maximum(np.linalg.norm(bands, axis=0), 0.065)


def repeated_hook(features, seeds, chart, period, *, minimum=0.16):
    """Locate actual returns of a reviewed vocal hook; a written repeat alone cannot trigger it.

    Features are normalized spectral magnitudes at 10 ms. Seed attacks are in recording
    seconds. Read the upper ensemble line and subdivisions from the aligned arrangement.
    """
    width = round((period - 0.10) * 100)
    count = features.shape[1] - width + 1
    if count < 1:
        return [], []
    kernel = np.ones(width)
    norm = np.zeros(count)
    for band in features:
        norm += np.maximum(
            0,
            signal.convolve(band**2, kernel, "valid")
            - signal.convolve(band, kernel, "valid") ** 2 / width,
        )
    norm = np.sqrt(norm)
    scores, patterns = [], []
    for start in seeds:
        idx = round(start * 100)
        template = features[:, idx : idx + width].copy()
        if template.shape[1] != width:
            raise ValueError("Vocal seed extends past recording")
        template -= template.mean(1, keepdims=True)
        cross = sum(signal.correlate(b, h, "valid", method="fft") for b, h in zip(features, template))
        scores.append(cross / np.maximum(0.0001, norm * np.linalg.norm(template)))
        top = {}
        for a, b, k, *_ in chart:
            if start * 1000 - 90 <= a < (start + period) * 1000 - 90:
                top[a] = max(k, top.get(a, 0))
        if not top:
            raise ValueError("Vocal seed has no written part")
        attacks = sorted(top)
        patterns.append([(a - attacks[0], top[a]) for a in attacks])
    scores = np.asarray(scores)
    seeds_ms = np.asarray(seeds) * 1000
    result, occurrences = [], []
    for candidate in np.arange(seeds[0], count / 100 + 0.18, period):
        lo, hi = max(0, round((candidate - 0.18) * 100)), min(count, round((candidate + 0.18) * 100) + 1)
        if lo >= hi:
            continue
        local = scores[:, lo:hi]
        part, j = np.unravel_index(local.argmax(), local.shape)
        if local[part, j] < minimum:
            continue
        onset = int(10 * (lo + j))
        # Use the measured seed clock where available, with sub-frame precision.
        near = seeds_ms[abs(seeds_ms - onset) <= 6]
        if len(near):
            onset = round(near[0])
        pattern = patterns[part]
        for i, (delay, k) in enumerate(pattern):
            stop = pattern[i + 1][0] if i + 1 < len(pattern) else round(1000 * period)
            result.append([onset + delay, onset + stop - min(55, round(0.14 * (stop - delay))), k])
        occurrences.append([onset, round(float(local[part, j]), 3)])
    return result, occurrences


def track_voice(path):
    """Measure the actual singer on a 5 ms clock, separate from chart timing."""
    import pyworld

    rate = 16000
    x = np.frombuffer(
        subprocess.check_output(
            ["ffmpeg", "-v", "error", "-i", str(path), "-ar", str(rate), "-ac", "1", "-f", "f32le", "-"]
        ),
        "<f4",
    ).astype(float)
    frequency, times = pyworld.dio(
        x, rate, frame_period=5.0, f0_floor=82.0, f0_ceil=880.0, allowed_range=0.16, channels_in_octave=3
    )
    frequency = pyworld.stonemask(x, frequency, times, rate)
    energy = np.sqrt(np.maximum(0, ndimage.uniform_filter1d(x * x, 400)))
    return frequency, energy[np.minimum((times * rate).astype(int), len(energy) - 1)]


def performed_melody(measured, guide, frequency, rms, phrases):
    """Follow performed pitch changes and use written reattacks inside a sustained pitch."""
    count = len(rms)
    active = np.zeros(count, bool)
    for a, b in phrases:
        active[max(0, (a - 95) // 5) : min(count, (b + 110) // 5)] = True
    midi = 69 + 12 * np.log2(np.maximum(frequency, 1) / 440)
    key = np.rint(midi).astype(int)
    valid = (
        active
        & (frequency > 0)
        & (abs(midi - key) < 0.48)
        & (rms > max(0.002, 0.027 * np.percentile(rms, 95)))
    )
    observed = np.where(valid, key, -1)
    observed = ndimage.median_filter(observed, 3)
    nearby = np.zeros((count, 128), bool)
    for a, b, k in measured + guide:
        nearby[max(0, (a - 70) // 5) : min(count, (b + 70) // 5 + 1), k] = True

    # A short loss of voicing can still belong to a measured syllable.
    lane = np.full(count, -1)
    for a, b, k in measured:
        lane[max(0, round(a / 5)) : min(count, round(b / 5))] = k
    lane[~active] = -1
    for k in np.unique(observed[observed >= 0]):
        core = observed == k
        joined = ndimage.binary_closing(core, structure=np.ones(5))
        edges = np.flatnonzero(np.diff(np.r_[False, joined, False]))
        for lo, hi in edges.reshape(-1, 2):
            length = hi - lo
            heard = core[lo:hi]
            written = nearby[lo:hi, k].mean() > 0.4
            if length < (7 if written else 17) or heard.mean() < 0.68:
                continue
            if not written and np.median(abs(midi[lo:hi][heard] - k)) > 0.29:
                continue
            lane[lo:hi] = k
    # A long unvoiced interval is a rest. Preserve a short consonant within a syllable.
    silent = ndimage.binary_opening((frequency == 0) & (rms < 0.014), structure=np.ones(15))
    lane[silent] = -1
    # Release a guessed note when the singer sustains a different pitch.
    mismatch = valid & (abs(midi - lane) > 0.65)
    lane[ndimage.binary_opening(mismatch, structure=np.ones(5))] = -1
    edges = np.r_[0, np.flatnonzero(np.diff(lane)) + 1, count]
    # Pin repeated guide syllables to audible envelope dips where the singer
    # actually makes one. A pitch transition already provides its own attack.
    candidates = defaultdict(list)
    for a, b, k in sorted(guide):
        candidates[k].append(a)
    result = []
    for lo, hi in zip(edges, edges[1:]):
        k = int(lane[lo])
        if k < 0 or hi - lo < 7:
            continue
        a, b = int(lo * 5), int(hi * 5)
        for onset in candidates[k]:
            if onset - a < 75 or b - onset < 65:
                continue
            i = round(onset / 5)
            left, right = max(lo + 3, i - 5), min(hi - 3, i + 6)
            if left >= right:
                continue
            valley = left + int(np.argmin(rms[left:right]))
            before, after = rms[max(lo, valley - 12) : valley], rms[valley + 1 : min(hi, valley + 13)]
            if len(before) and len(after) and rms[valley] < 0.78 * min(before.max(), after.max()):
                boundary = int(valley * 5)
            else:
                # Explicit repeated attacks in the chart survive continuous voicing.
                boundary = onset
            result.append([a, boundary, k])
            a = boundary
        result.append([a, b, k])
    return result


def fast_pitch_arrivals(times, frequency, confidence, power):
    """Confident sung pitch transitions 80–280 ms apart, measured at 5 ms."""
    midi = 69 + 12 * np.log2(np.maximum(1, frequency) / 440)
    keys = np.rint(midi).astype(int)
    keys[(frequency < 80) | (abs(midi - keys) > 0.41) | (power < 0.00065) | (confidence < 0.78)] = -1
    keys = ndimage.median_filter(keys, size=5)
    edges = np.r_[0, np.flatnonzero(np.diff(keys)) + 1, len(times)]
    stable = [(times[a], keys[a]) for a, b in zip(edges, edges[1:]) if keys[a] >= 0 and b - a >= 8]
    return [(t, k) for (u, j), (t, k) in zip(stable, stable[1:]) if j != k and 0.08 < t - u < 0.28]


def check_voice_rhythm(stem, previous, revised):
    """Check the previous and revised solo against an independent Praat pitch track."""
    import parselmouth
    from midi_reference import read_parts

    rate = 16000
    samples = np.frombuffer(
        subprocess.check_output(
            ["ffmpeg", "-v", "error", "-i", str(stem), "-ar", str(rate), "-ac", "1", "-f", "f32le", "-"]
        ),
        "<f4",
    ).astype(float)
    pitch = parselmouth.Sound(samples, sampling_frequency=rate).to_pitch_ac(
        time_step=0.005, pitch_floor=82, pitch_ceiling=830
    )
    t = pitch.xs()
    power = ndimage.uniform_filter1d(samples * samples, 400)[
        np.minimum((t * rate).astype(int), len(samples) - 1)
    ]
    fast = fast_pitch_arrivals(
        t, pitch.selected_array["frequency"], pitch.selected_array["strength"], power
    )

    def matched(notes):
        starts = defaultdict(list)
        for a, k in notes:
            starts[k].append(a)
        return sum(any(abs(t - a) <= 0.055 for a in starts[k]) for t, k in fast)

    earlier = [(a, k) for p in read_parts(previous) for a, b, k, v in p["notes"]]
    return dict(
        total=len(fast), previous=matched(earlier), revised=matched((n[0] / 1000, n[2]) for n in revised)
    )
