"""Recover sustained pitches from a separated instrument on the recording clock."""

import numpy as np
from scipy import fft, ndimage, signal


def salience(samples, rate, low, high, hop_ms=10):
    """Measure narrow spectral peaks and subtract partials attributable to lower pitches."""
    hop = round(rate * hop_ms / 1000)
    width = round(rate * (0.24 if low < 32 else 0.105))
    size = fft.next_fast_len(width * 4)
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(samples, (width // 2, width)), width)[::hop]
    frames = frames[: (len(samples) + hop - 1) // hop]
    keys = np.arange(max(18, low - 24), high + 1)
    centers = 440 * 2 ** ((keys - 69) / 12) * size / rate
    bins = lambda offset: np.rint(centers * 2 ** (offset / 12)).astype(int)
    window = signal.windows.hann(width).astype("f4")
    out = np.zeros((len(frames), 128), "f4")
    for i in range(0, len(frames), 256):
        spec = abs(fft.rfft(frames[i : i + 256] * window, size)) * (2 / window.sum())
        center = np.maximum.reduce([spec[:, bins(delta)] for delta in (-0.22, 0, 0.22)])
        left, right = spec[:, bins(-0.88)], spec[:, bins(0.88)]
        peak = np.maximum(0, center - np.minimum(left, right))
        peak *= center >= 0.94 * np.maximum(left, right)
        clean = peak.copy()
        for interval, share in (
            (12, 0.72),
            (19, 0.60),
            (24, 0.45),
            (28, 0.32),
            (31, 0.24),
        ):
            clean[:, interval:] -= share * peak[:, :-interval]
        out[i : i + len(clean), low : high + 1] = np.maximum(0, clean[:, low - keys[0] :])
    return out


def phrases(strength, *, voices, minimum_ms, relative=0.28, floor_ratio=0.06, hop_ms=10):
    """Follow audible pitches through tremolo, retaining rests and fresh same-key attacks."""
    if not len(strength) or not np.any(strength):
        return []
    smooth = ndimage.median_filter(strength, size=(3, 1), mode="nearest")
    peak = smooth.max(axis=1)
    floor = max(0.0007, floor_ratio * np.percentile(peak, 96))
    frame_limit = np.partition(smooth, -voices, axis=1)[:, -voices]
    gate = np.maximum(floor, relative * peak)
    notes = []
    for k in np.flatnonzero(smooth.max(0) >= floor):
        amp = smooth[:, k]
        core = (amp >= gate) & (amp >= frame_limit)
        # Use a looser release threshold. Never join over a silent gap or a
        # stronger competing bass note just because the first pitch returns.
        audible = (amp >= 0.42 * gate) & (amp >= 0.65 * frame_limit)
        limits = np.flatnonzero(np.diff(np.r_[False, audible, False])).reshape(-1, 2)
        for a, b in limits:
            if (b - a) * hop_ms < minimum_ms or core[a:b].sum() * hop_ms < minimum_ms * 0.62:
                continue
            active = np.flatnonzero(core[a:b])
            a0, b0 = a + active[0], a + active[-1] + 1
            a = max(a, a0 - 3)
            b = min(b, b0 + 6)
            # A true repeat dips deeply between two attacks. A held pad or a
            # sidechained synth stays one note through shallow amplitude pulses.
            env = amp[a:b]
            valleys = signal.find_peaks(-env, distance=max(3, minimum_ms // hop_ms))[0]
            breaks = [a]
            for v in valleys:
                reach = max(5, minimum_ms // hop_ms)
                around = min(env[max(0, v - reach) : v].max(), env[v + 1 : v + 1 + reach].max())
                if env[v] < 0.16 * around and a + v - breaks[-1] >= reach and len(env) - v >= reach:
                    breaks.append(a + v)
            for start, end in zip(breaks, [*breaks[1:], b]):
                if (end - start) * hop_ms >= minimum_ms:
                    level = np.percentile(amp[start:end], 75) / floor
                    notes.append(
                        [
                            int(start * hop_ms),
                            int(end * hop_ms),
                            int(k),
                            int(np.clip(58 + 9 * np.log2(max(1, level)), 52, 100)),
                        ]
                    )
    return sorted(notes)


def syllable_releases(notes, envelope, *, hop_ms=10, valley=0.38):
    """Split a sustained pitch at a new source attack and leave its intervening breath open."""
    out = []
    smooth = ndimage.median_filter(np.asarray(envelope), size=3)
    for start, end, key, *velocity in notes:
        env = smooth[max(0, start // hop_ms) : min(len(smooth), end // hop_ms)]
        if len(env) < 12:
            out.append([start, end, key, *velocity])
            continue
        peaks = signal.find_peaks(np.r_[0, env, 0], distance=9, prominence=0.10 * env.max())[0] - 1
        last = start
        for left, right in zip(peaks, peaks[1:]):
            trough = left + int(np.argmin(env[left : right + 1]))
            shoulder = min(env[left], env[right])
            if shoulder <= 0 or env[trough] >= valley * shoulder:
                continue
            release = left + np.flatnonzero(env[left : trough + 1] <= 0.50 * env[left])[0]
            onset = trough + np.flatnonzero(env[trough : right + 1] >= 0.48 * env[right])[0]
            off, on = start + int(release) * hop_ms, start + int(onset) * hop_ms
            if off - last >= 60 and end - on >= 60:
                out.append([last, off, key, *velocity])
                last = on
        out.append([last, end, key, *velocity])
    return sorted(out)


def bass_gestures(frequencies, envelope, *, hop_ms=10, slide=False):
    """Score a bass attack once when its pitch settles after an initial bend."""
    hz = np.asarray(frequencies)
    env = np.asarray(envelope)
    if len(env) != len(hz):
        raise ValueError("Pitch and amplitude must share a frame clock")
    if not np.any(hz > 0):
        return []
    pitch = 69 + 12 * np.log2(np.maximum(1, hz) / 440)
    peak = np.percentile(env, 95)
    active = (hz > 0) & (env > max(0.001, peak * 0.035))
    idx = np.flatnonzero(active)
    if not len(idx):
        return []
    smooth = ndimage.median_filter(
        np.interp(np.arange(len(hz)), idx, pitch[idx]), size=11 if slide else 7
    )
    active = ndimage.binary_closing(active, structure=np.ones(4, bool))
    spans = np.flatnonzero(np.diff(np.r_[False, active, False])).reshape(-1, 2)
    result = []
    for a, b in spans:
        splits = [a]
        # Mark a new pitch only after it settles on both sides of the boundary.
        for i in range(a + 6, b - 7):
            if i - splits[-1] < 8:
                continue
            limit = 2.5 if slide else 0.84
            before = np.median(smooth[max(splits[-1], i - 8) : i])
            after = np.median(smooth[i : i + 8])
            if abs(after - before) > limit and abs(smooth[i] - after) < 0.40:
                splits.append(i)
        for x, y in zip(splits, [*splits[1:], b]):
            if y - x < 8:
                continue
            settled = smooth[x + (y - x) // 3 : y]
            descending = slide and np.median(smooth[x : x + 4]) - np.median(settled) > 0.45
            key = int(round(np.percentile(settled, 30) if descending else np.median(settled)))
            if not 23 <= key <= 68:
                continue
            result.append(
                [
                    int(x * hop_ms),
                    int(y * hop_ms),
                    key,
                    int(
                        np.clip(
                            77 + 12 * np.log2(max(0.3, np.percentile(env[x:y], 75) / max(0.001, peak))),
                            50,
                            99,
                        )
                    ),
                ]
            )
    return syllable_releases(result, env, hop_ms=hop_ms, valley=0.34)


def recurring_attacks(notes, downbeats, strength, *, hop_ms=10):
    """Confirm short riff notes by returns at the same phase of nearby performed bars."""
    if len(downbeats) < 2:
        raise ValueError("Two downbeats are needed to place a riff")
    grid = np.asarray(downbeats) * 1000
    starts = np.array([n[0] for n in notes])
    bars = np.clip(np.searchsorted(grid, starts, side="right") - 1, 0, len(grid) - 2)
    phase = bars + (starts - grid[bars]) / (grid[bars + 1] - grid[bars])
    by_pitch = {k: np.sort(phase[[n[2] == k for n in notes]]) for k in {n[2] for n in notes}}
    kept = []
    for pos, (a, b, k, *rest) in zip(phase, notes):
        distance = np.abs(by_pitch[k] - pos)
        bars_apart = np.rint(distance)
        repeats = (bars_apart >= 1) & (bars_apart <= 8) & (abs(bars_apart - distance) <= 0.035)
        segment = strength[a // hop_ms : max(a // hop_ms + 1, b // hop_ms), :]
        if not len(segment):
            continue
        relative = np.median(segment[:, k] / np.maximum(0.0005, segment.max(1)))
        if np.any(repeats) or (b - a >= 220 and relative >= 0.32) or relative >= 0.84:
            kept.append([a, b, k, *rest])
    return kept


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path
    from catalog_rhythm import samples

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stem", type=Path)
    parser.add_argument(
        "output",
        type=Path,
        help="Recording-clock [start ms, end ms, key, velocity] notes",
    )
    parser.add_argument("--range", nargs=2, type=int, metavar=("LOW", "HIGH"), default=None)
    parser.add_argument("--voices", type=int, default=2)
    parser.add_argument("--minimum-ms", type=int, default=110)
    parser.add_argument(
        "--syllables",
        action="store_true",
        help="Recover distinct attacks of a repeated vowel",
    )
    parser.add_argument(
        "--bent-bass",
        action="store_true",
        help="Track the settled pitch of each bass gesture with Praat",
    )
    parser.add_argument(
        "--downbeats",
        type=Path,
        help="JSON array of recording downbeats in seconds for checking repeated attacks",
    )
    args = parser.parse_args()
    low, high = args.range or ((23, 60) if args.bent_bass else (36, 88))
    if not 18 <= low <= high <= 110 or not 1 <= args.voices <= high - low + 1 or args.minimum_ms < 10:
        parser.error("Choose a valid pitch range, polyphony and minimum duration")
    pcm = samples(args.stem, 16000)
    strength = salience(pcm, 16000, low, high)
    blocks = np.pad(pcm, (0, (-len(pcm)) % 160)).reshape(-1, 160)
    envelope = np.sqrt(np.mean(blocks**2, axis=1))
    if args.bent_bass:
        import parselmouth

        track = parselmouth.Sound(pcm, 16000).to_pitch_ac(
            time_step=0.01, pitch_floor=27, pitch_ceiling=240, voicing_threshold=0.48
        )
        f0 = np.interp(
            np.arange(len(envelope)) * 0.01,
            track.xs(),
            track.selected_array["frequency"],
            left=0,
            right=0,
        )
        notes = [n for n in bass_gestures(f0, envelope, slide=True) if low <= n[2] <= high]
    else:
        notes = phrases(strength, voices=args.voices, minimum_ms=args.minimum_ms)
    if args.syllables:
        notes = syllable_releases(notes, envelope)
    if args.downbeats:
        notes = recurring_attacks(notes, json.loads(args.downbeats.read_text()), strength)
    args.output.write_text(json.dumps(notes))
