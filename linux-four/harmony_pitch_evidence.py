"""Check polyphonic guide notes against the fundamentals in the isolated backing singer."""

import subprocess

import numpy as np
from scipy import ndimage


def spectrum(path, start, seconds):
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
    taper = np.hanning(window).astype("f4")
    for first in range(0, len(frames), 128):
        z = np.fft.rfft(frames[first : first + 128] * taper, n=bins)
        result[first : first + len(z)] = np.sqrt(np.mean(abs(z) ** 2, axis=1))
    return result, np.fft.rfftfreq(bins, 1 / rate)


def pitched_backing(lead, backing, start_ms, end_ms, candidates):
    """Keep a guide pitch when a sustained local peak at its fundamental belongs to the backing."""
    start, length = start_ms / 1000, (end_ms - start_ms) / 1000
    front, freq = spectrum(lead, start, length)
    back, _ = spectrum(backing, start, length)
    n = min(len(front), len(back))
    front, back = front[:n], back[:n]
    scale = back[:, freq.searchsorted(65) : freq.searchsorted(2500)].max(axis=1)
    vocal_band = slice(freq.searchsorted(65), freq.searchsorted(3000))
    l, r = front[:, vocal_band], back[:, vocal_band]
    lead_power, back_power = (np.sum(x * x, axis=1) for x in (l, r))
    gain = np.sqrt(back_power / np.maximum(1e-10, lead_power))
    copy = np.sum(l * r, axis=1) > 0.95 * np.sqrt(lead_power * back_power)
    keys = sorted({k for a, b, k, v in candidates if a < end_ms and b > start_ms})
    masks, levels = {}, {}
    for k in keys:
        f = 440 * 2 ** ((k - 69) / 12)

        def band(cents):
            return slice(
                freq.searchsorted(f * 2 ** (-cents / 1200)),
                freq.searchsorted(f * 2 ** (cents / 1200), side="right"),
            )

        core, wide = band(53), band(115)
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
        masks[k] = plausible & belongs
        levels[k] = level
    notes = []
    for k, original in masks.items():
        mask = original.copy()
        # Reject an upper partial when a measured, louder lower fundamental
        # explains it. Separate octave entries and stronger upper voices survive.
        for interval in (12, 19, 24, 28, 31, 34, 36):
            parent = k - interval
            if parent in masks:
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
