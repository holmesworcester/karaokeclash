"""Check polyphonic guide notes against the fundamentals in the isolated backing singer."""

import subprocess

import numpy as np
from scipy import ndimage


def spectrum(path, start, seconds, keys=()):
    rate, window, hop, bins = 16000, 2048, 160, 4096
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-ss",
            str(start),
            "-i",
            path,
            "-t",
            str(seconds),
            "-ac",
            "2",
            "-ar",
            str(rate),
            "-f",
            "f32le",
            "-",
        ]
    )
    x = np.frombuffer(raw, "<f4").reshape(-1, 2)
    frames = np.lib.stride_tricks.sliding_window_view(
        np.pad(x, ((window // 2, window // 2), (0, 0))), window, axis=0
    )[::hop]
    result = np.empty((len(frames), bins // 2 + 1), dtype="f4")
    freq = np.fft.rfftfreq(bins, 1 / rate)
    bands = {k: note_band(freq, k, 53) for k in keys}
    bands = {k: band for k, band in bands.items() if band.start < band.stop}
    phase = {k: np.empty((len(frames), 2), "c8") for k in bands}
    # A centered phase refers to the same instant even when a sliding note
    # crosses an FFT bin boundary.
    center = np.exp(2j * np.pi * np.arange(len(freq)) * (window - 1) / (2 * bins))
    taper = np.hanning(window).astype("f4")
    for first in range(0, len(frames), 128):
        z = np.fft.rfft(frames[first : first + 128] * taper, n=bins)
        block = slice(first, first + len(z))
        power = np.mean(abs(z) ** 2, axis=1)
        result[block] = np.sqrt(power)
        for k, band in bands.items():
            peak = band.start + power[:, band].argmax(axis=1)
            phase[k][block] = z[np.arange(len(z)), :, peak] * center[peak, None]
    return result, freq, phase


def note_band(freq, key, cents):
    mid = 440 * 2 ** ((key - 69) / 12)
    return slice(
        freq.searchsorted(mid * 2 ** (-cents / 1200)),
        freq.searchsorted(mid * 2 ** (cents / 1200), side="right"),
    )


def phase_locked(upper, lower, multiple):
    """Test whether the partial follows each cycle of a lower note in the same stem."""

    def unit(z):
        return z / np.maximum(abs(z), 1e-10)

    relative = unit(upper) * unit(lower).conj() ** multiple
    weight = np.sqrt(abs(upper) * abs(lower))

    # A harmonic has a stable phase relationship even when EQ makes it louder
    # than the fundamental. Two singers' intonation and vibrato drift apart.
    def mean(x):
        return ndimage.uniform_filter1d(x, 19, axis=0, mode="nearest")

    coherent = abs(mean(relative * weight))
    return coherent.sum(axis=1) > 0.955 * np.maximum(1e-7, mean(weight).sum(axis=1))


def pitched_backing(lead, backing, start_ms, end_ms, candidates):
    """Keep a guide pitch when a sustained local peak at its fundamental belongs to the backing."""
    start, length = start_ms / 1000, (end_ms - start_ms) / 1000
    keys = sorted({k for a, b, k, v in candidates if a < end_ms and b > start_ms})
    front, freq, _ = spectrum(lead, start, length)
    back, _, phases = spectrum(backing, start, length, keys)
    n = min(len(front), len(back))
    front, back = front[:n], back[:n]
    scale = back[:, freq.searchsorted(65) : freq.searchsorted(2500)].max(axis=1)
    vocal_band = slice(freq.searchsorted(65), freq.searchsorted(3000))
    l, r = front[:, vocal_band], back[:, vocal_band]
    lead_power, back_power = (np.sum(x * x, axis=1) for x in (l, r))
    gain = np.sqrt(back_power / np.maximum(1e-10, lead_power))
    copy = np.sum(l * r, axis=1) > 0.95 * np.sqrt(lead_power * back_power)
    masks, levels, fundamentals = {}, {}, {}
    for k in keys:
        core, wide = note_band(freq, k, 53), note_band(freq, k, 115)
        if core.start == core.stop or core.stop > len(freq):
            continue
        level = back[:, core].max(axis=1)
        plausible = (
            (level > np.maximum(0.10, 0.065 * scale))
            & (level >= 0.90 * back[:, wide].max(axis=1))
            & (level > 0.24 * front[:, core].max(axis=1))
        )
        # Normalize against the overall gain too. A quieter copy of one
        # singer has the same spectral envelope, including all its overtones.
        plausible &= ~copy | (level > 1.7 * gain * front[:, core].max(axis=1))
        belongs = np.zeros(n, bool)
        for a, b, key, _ in candidates:
            if key == k and a < end_ms and b > start_ms:
                belongs[
                    max(0, (a - start_ms) // 10) : min(n, (b - start_ms + 9) // 10)
                ] = True
        fundamentals[k] = (
            belongs
            & (level > np.maximum(0.05, 0.035 * scale))
            & (level >= 0.90 * back[:, wide].max(axis=1))
        )
        masks[k] = plausible & belongs
        levels[k] = level
    notes = []
    for k, original in masks.items():
        mask = original.copy()
        # Reject an upper partial when a measured, louder lower fundamental
        # explains it. Separate octave entries and stronger upper voices survive.
        for order, interval in enumerate((12, 19, 24, 28, 31, 34, 36), 2):
            parent = k - interval
            if parent in masks:
                if np.any(mask & fundamentals[parent]):
                    locked = phase_locked(phases[k][:n], phases[parent][:n], order)
                    # Allow for the 128 ms spectral window and the phase estimator
                    # settling at note edges. Only reject while the lower peak is present.
                    sustained = ndimage.binary_opening(
                        locked & fundamentals[parent], np.ones(7, bool)
                    )
                    locked = ndimage.maximum_filter1d(sustained, 21)
                    mask &= ~(fundamentals[parent] & locked)
                mask &= ~(masks[parent] & (levels[k] < 0.78 * levels[parent]))
        mask = ndimage.binary_closing(mask, structure=np.ones(4, bool))
        edges = np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2)
        for a, b in edges:
            if b - a >= 8:
                v = int(
                    np.clip(
                        100
                        + 18
                        * np.log10(
                            np.median(levels[k][a:b] / np.maximum(0.1, scale[a:b]))
                        ),
                        1,
                        120,
                    )
                )
                notes.append(
                    [start_ms + int(a) * 10, min(end_ms, start_ms + int(b) * 10), k, v]
                )
    return sorted(notes)
