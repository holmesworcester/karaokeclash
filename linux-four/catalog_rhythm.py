"""Measure a published MIDI against pitched attacks on its own backing and guide."""

from collections import defaultdict
from pathlib import Path
import subprocess

import numpy as np
from scipy import ndimage, signal, fft

from midi_reference import read_parts
from rhythm_review import fast_pitch_arrivals, performed_melody, track_voice


def samples(path, rate, start=0, duration=None, channels=1):
    args = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-threads",
        "1",
        "-ss",
        str(start),
        "-i",
        str(path),
    ]
    if duration is not None:
        args += ["-t", str(duration)]
    raw = subprocess.check_output(
        args + ["-vn", "-ac", str(channels), "-ar", str(rate), "-f", "f32le", "-"]
    )
    return np.frombuffer(raw, "<f4")


def instrument_evidence(backing, drums, start, duration):
    """Measure pitched energy in overlapping windows after discounting the isolated drums."""
    rate, width, hop, nfft = 11025, 1280, 110, 4096
    wave = samples(backing, rate, start, duration)
    if not len(wave):
        raise ValueError(f"Empty recording: {backing}")
    drum = samples(drums, rate, start, duration) if drums and drums.is_file() else np.zeros(0, "f4")
    drum = np.pad(drum[: len(wave)], (0, max(0, len(wave) - len(drum))))

    def windows(x):
        return np.lib.stride_tricks.sliding_window_view(np.pad(x, width // 2), width)[::hop]

    x, d = windows(wave), windows(drum)
    step = hop / rate
    strength = np.zeros((len(x), 128), "f4")
    taper = signal.windows.hann(width).astype("f4")
    keys = np.arange(32, 99)
    pos = 440 * 2 ** ((keys - 69) / 12) * nfft / rate
    bins = lambda cents: np.rint(pos * 2 ** (cents / 1200)).astype(int)
    for i in range(0, len(x), 256):
        mag = abs(fft.rfft(x[i : i + 256] * taper, nfft))
        dm = abs(fft.rfft(d[i : i + 256] * taper, nfft))
        spec = np.maximum(mag - 0.85 * dm, 0)
        peak = np.maximum.reduce([spec[:, bins(c)] for c in (-22, 0, 22)])
        floor = np.minimum(spec[:, bins(-83)], spec[:, bins(83)])
        narrow = np.maximum(0, peak - floor)
        narrow *= peak >= 0.94 * np.maximum(spec[:, bins(-83)], spec[:, bins(83)])
        clean = narrow.copy()
        for delta, weight in ((12, 0.55), (19, 0.36), (24, 0.24), (28, 0.16)):
            clean[:, delta:] -= weight * narrow[:, :-delta]
        strength[i : i + len(mag), keys] = np.maximum(clean, 0)
    return strength, step


def anchors(strength, step):
    """Find strong note attacks with a fundamental that persists beyond its transient."""
    strong = strength.max(1)
    threshold = max(0.025, np.percentile(strong, 88) * 0.042)
    local = ndimage.median_filter(strength, size=(3, 1))
    before = np.pad(local, ((5, 0), (0, 0)))[: len(local)]
    growth = np.maximum(0, local - before)
    out = []
    for k in np.flatnonzero(local.max(0) >= threshold):
        rises = signal.find_peaks(growth[:, k], distance=7, prominence=threshold * 0.65)[0]
        for j in rises:
            if j < 6 or j + 7 >= len(local):
                continue
            after = local[j : j + 7, k]
            level = np.median(after)
            if level < max(threshold, 0.20 * np.median(strong[j : j + 7])):
                continue
            if growth[j, k] < 0.43 * level or np.median(local[j - 6 : j - 3, k]) > 0.58 * level:
                continue
            # A symmetric spectral window begins rising before the audible attack.
            # Its half-height crossing estimates the centre of the attack.
            segment = local[j - 5 : j + 1, k]
            edge = j - 5 + int(np.argmax(segment >= 0.5 * local[j, k]))
            end = j + 4
            while end < min(len(local), j + 130) and local[end, k] > max(threshold * 0.42, level * 0.27):
                end += 1
            out.append(
                [
                    round(edge * step * 1000),
                    round(end * step * 1000),
                    int(k),
                    round(float(level), 3),
                ]
            )
    return sorted(out)


def hit_count(reference, notes, tolerance):
    """One-to-one pitch and attack matches. A single long note cannot earn repeat credit."""
    by_key = defaultdict(list)
    for a, _, k, *_ in sorted(notes):
        by_key[k].append(a)
    used = defaultdict(int)
    hits = 0
    for a, _, k, *_ in sorted(reference):
        starts = by_key[k]
        i = used[k]
        while i < len(starts) and starts[i] < a - tolerance:
            i += 1
        if i < len(starts) and starts[i] <= a + tolerance:
            i += 1
            hits += 1
        used[k] = i
    return hits


def read_notes(path):
    parts = read_parts(path)
    for p in parts:
        p["notes"] = sorted([round(a * 1000), round(b * 1000), k, v] for a, b, k, v in p["notes"])
    return parts


def check_singer(path, start, duration):
    import parselmouth

    rate = 16000
    x = samples(path, rate, start, duration).astype(float)
    if len(x) < rate / 10:
        return []
    pitch = parselmouth.Sound(x, sampling_frequency=rate).to_pitch_ac(
        time_step=0.005, pitch_floor=82, pitch_ceiling=830
    )
    t = pitch.xs()
    power = ndimage.uniform_filter1d(x * x, 400)[np.minimum((t * rate).astype(int), len(x) - 1)]
    return [
        [round(a * 1000), round(a * 1000) + 1, int(k)]
        for a, k in fast_pitch_arrivals(
            t,
            pitch.selected_array["frequency"],
            pitch.selected_array["strength"],
            power,
        )
    ]


def voice_candidate(item, baseline):
    frequency, rms = track_voice(Path(item["guide"]))
    offset = round(item["start"] * 200)
    frames = round(item["duration"] * 200)
    frequency, rms = frequency[offset : offset + frames], rms[offset : offset + frames]
    delta = round(item["start"] * 1000)
    phrases = [(a - delta, b - delta) for a, b in item["phrases"]]
    measured = sorted(n[:3] for n in baseline)
    return performed_melody(measured, measured, frequency, rms, phrases)


def compare_instruments(reference, parts):
    notes = [n for p in parts if not is_voice(p) for n in p["notes"]]
    # Multiple constituents of a chord count once per key. Include reattacks.
    rapid = []
    last = {}
    for note in reference:
        a, _, k, *_ = note
        if k in last and 80 <= a - last[k] <= 350:
            rapid.append(note)
        last[k] = a
    return dict(
        attacks=len(reference),
        matched=hit_count(reference, notes, 55),
        fast=len(rapid),
        fastMatched=hit_count(rapid, notes, 40),
    )


def is_voice(part):
    name = part["name"].lower()
    return any(w in name for w in ("lead vocal", "backing vocal", "written lead", "chant", "choir"))


def transient_clock(path, drums, start, duration):
    """Short-window flux of the harmonic backing. A separated kick cannot set the note clock."""
    rate = 16000
    x = samples(path, rate, start, duration)
    if drums and drums.is_file():
        d = samples(drums, rate, start, duration)
        size = min(len(x), len(d))
        x = x.copy()
        x[:size] -= d[:size]
    f, t, transform = signal.stft(x, rate, nperseg=384, noverlap=304)
    bands = np.log1p(1000 * abs(transform[(f >= 160) & (f <= 4600)]))
    rise = np.maximum(0, np.diff(bands, axis=1, prepend=0)).mean(0)
    scale = np.maximum(0.008, ndimage.uniform_filter1d(rise, 101))
    peaks = signal.find_peaks(rise / scale, distance=10, prominence=1.0, height=1.6)[0]
    return np.rint(t[peaks] * 1000).astype(int)


def align_attacks(parts, clocks, limit=45):
    """Move a near-simultaneous chord together and preserve each reattack and note release."""
    revised = []
    for p in parts:
        clock = clocks.get(p["name"])
        if clock is None or not len(clock):
            revised.append(p)
            continue
        groups = []
        for note in sorted(p["notes"]):
            if not groups or note[0] - groups[-1][0][0] > 18:
                groups.append([])
            groups[-1].append(note)
        groups_out = []
        for group in groups:
            a = round(np.median([n[0] for n in group]))
            i = np.searchsorted(clock, a)
            close = clock[max(0, i - 1) : i + 1]
            time = int(min(close, key=lambda t: abs(t - a)))
            delta = time - a
            if abs(delta) > limit or abs(delta) < 6:
                delta = 0
            # A fast pickup cannot cross the next release or the beginning of the file.
            if min(n[1] - n[0] for n in group) - delta < 35:
                delta = 0
            groups_out.extend([[max(0, n[0] + delta), *n[1:]] for n in group])
        by_key = defaultdict(list)
        for n in sorted(groups_out):
            prev = by_key[n[2]]
            if prev:
                prev[-1][1] = min(prev[-1][1], n[0])
            prev.append(n)
        revised.append(
            dict(
                p,
                notes=sorted(n for group in by_key.values() for n in group if n[1] > n[0]),
            )
        )
    return revised


def isolated_voice_scores(path, start, duration, phrases, candidates):
    """Independent voiced-frame precision and coverage in timed lyrics for each proposed lead."""
    import parselmouth

    rate = 16000
    x = samples(path, rate, start, duration).astype(float)
    pitch = parselmouth.Sound(x, sampling_frequency=rate).to_pitch_ac(
        time_step=0.01, pitch_floor=82, pitch_ceiling=830
    )
    t = pitch.xs()
    freq = pitch.selected_array["frequency"]
    keys = 69 + 12 * np.log2(np.maximum(freq, 1) / 440)
    rms = ndimage.uniform_filter1d(x * x, 400)[np.minimum((t * rate).astype(int), len(x) - 1)]
    phrase = np.zeros(len(t), bool)
    for a, b in phrases:
        lo, hi = np.searchsorted(t, [a / 1000 - start, b / 1000 - start])
        phrase[lo:hi] = True
    valid = phrase & (freq > 0) & (pitch.selected_array["strength"] > 0.78) & (rms > 0.00065)
    scores = []
    for notes in candidates:
        match, active = np.zeros(len(t), bool), np.zeros(len(t), bool)
        for a, b, k, *_ in notes:
            lo, hi = np.searchsorted(t, [a / 1000, b / 1000])
            active[lo:hi] = True
            match[lo:hi] |= abs(keys[lo:hi] - k) < 0.5
        right = int(np.count_nonzero(match & valid))
        scores.append(
            dict(
                precision=round(right / max(1, np.count_nonzero(active & valid)), 3),
                coverage=round(right / max(1, np.count_nonzero(valid)), 3),
                frames=int(valid.sum()),
            )
        )
    return scores


def agreed_melody(neural, world, rms, phrases):
    """Preserve settled sung notes where two trackers agree on pitch class and register.

    Period doubling in a mixed duet can give WORLD an octave error while the
    vocal model holds the fundamental. Brief ambiguous transitions stay rests.
    """
    n = min(len(neural), len(world), len(rms))
    neural = np.array(neural[:n], copy=True)
    delta = abs(12 * np.log2(np.maximum(1, neural) / np.maximum(1, world[:n])))
    neural[(delta > 0.9) & (abs(delta - 12) > 0.7)] = 0
    keys = np.rint(69 + 12 * np.log2(np.maximum(neural, 1) / 440)).astype(int)
    keys[neural <= 0] = -1
    keys = ndimage.median_filter(keys, 5)
    edges = np.r_[0, np.flatnonzero(np.diff(keys)) + 1, n]
    guide = [
        [int(a * 5), int(b * 5), int(keys[a])]
        for a, b in zip(edges, edges[1:])
        if keys[a] > 0 and b - a >= 9
    ]
    return performed_melody([], guide, neural, rms[:n], phrases)


def stereo_pitch_review(parts, mono, mono_step, stereo, stereo_step):
    """Flag notes without a sustained fundamental in either analysis, preserving repeats and bass."""
    findings = []
    maximum = [m.max(1) for m in (mono, stereo)]
    updated = []
    for part in parts:
        if is_voice(part):
            updated.append(part)
            continue
        checked = []
        for note in part["notes"]:
            a, b, k, *_ = note
            supported = False
            for m, step, peak in zip((mono, stereo), (mono_step, stereo_step), maximum):
                lo = max(0, round(a / 1000 / step))
                hi = min(len(m), max(lo + 1, round(b / 1000 / step)))
                if lo >= hi:
                    continue
                level = m[lo:hi, k]
                floor = max(1e-9, np.max(peak) * 0.00035)
                ratio = level / np.maximum(floor, peak[lo:hi])
                # Retain quiet notes when their fundamental lasts on either channel.
                if np.mean((ratio > 0.075) & (level > floor)) >= 0.18:
                    supported = True
                    break
            checked.append((note, supported))
        onsets = defaultdict(list)
        for n, ok in checked:
            if ok:
                onsets[n[2]].append(n[0])
        keep = []
        for n, ok in checked:
            a, b, k, *_ = n
            neighbors = onsets[k]
            i = np.searchsorted(neighbors, a)
            repeats = any(abs(t - a) < 950 for t in neighbors[max(0, i - 1) : i + 1])
            if ok or repeats or k < 50 or b - a > 1200:
                keep.append(n)
            else:
                findings.append(n)
        updated.append(dict(part, notes=keep))
    return updated, findings


def review_stereo_backing(item, parts, mono, mono_step):
    """Cross-check notes against stereo fundamentals after in-phase drum subtraction."""
    from stem_score_review import pitch_strength

    path = Path(item["back"])
    rate = 10000

    def stereo(file):
        return samples(file, rate, item["start"], item["duration"], channels=2).reshape(-1, 2)

    x = stereo(path)
    drums = path.with_name("drums.wav")
    if drums.is_file():
        y = stereo(drums)
        n = min(len(x), len(y))
        a, b = x[:n:23], y[:n:23]
        gain = np.clip(np.sum(a * b, axis=0) / (1e-8 + np.sum(b * b, axis=0)), 0, 1)
        x = x.copy()
        x[:n] -= gain * y[:n]
    stereo_strength = pitch_strength(x, rate, hop_ms=40)
    return stereo_pitch_review(parts, mono, mono_step, stereo_strength, 0.040)
