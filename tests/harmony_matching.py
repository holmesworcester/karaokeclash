"""Measure whether an isolated harmony carries the same sung phrase as its reference."""

import numpy as np
from scipy import ndimage, signal


def phrase_match(mic, recorded, rendered, rate):
    """Compare synchronous mono takes on the recording clock, including consonants."""
    hop = round(rate * 0.010)
    count = min(map(len, (mic, recorded, rendered))) // hop
    if not count:
        raise ValueError("Need at least 10 ms of audio")

    def envelope(pcm):
        frames = pcm[: count * hop].astype(float).reshape(count, hop)
        level = np.sqrt(np.mean(frames**2, axis=1))
        # Independent P90 levels cancel the different mic and return gains.
        scale = max(1e-8, np.percentile(level, 90))
        return np.maximum(-60, 20 * np.log10(np.maximum(level, 1e-12) / scale))

    lead, backing, output = map(envelope, (mic, recorded, rendered))
    sung = (lead > -24) & (backing > -24)
    if not sung.any():
        raise ValueError("No simultaneous recorded vocals")

    # Isolated peaks in curvature are a proxy for audible edit clicks. Compare
    # against the surrounding millisecond to reject regular glottal pulses.
    y = np.asarray(rendered[: count * hop], dtype=float)
    curvature = np.abs(np.diff(y, n=2))
    radius = round(rate * 0.001)
    peaks = signal.find_peaks(curvature, distance=radius)[0]
    local = ndimage.maximum_filter1d(curvature, 2 * (radius // 2) + 1)
    peaks = peaks[(curvature[peaks] >= local[peaks]) & (curvature[peaks] > 0.005 * np.max(np.abs(y)))]
    impulses = 0
    for i in peaks:
        if i < radius or i + radius >= len(curvature) or not sung[i // hop]:
            continue
        neighbors = max(curvature[i-radius:i-2].max(), curvature[i+3:i+radius+1].max())
        if curvature[i] > 3 * neighbors:
            impulses += 1
    return dict(
        sungFrames=int(sung.sum()),
        nearSilentFrames=int(np.sum(output[sung] < -42)),
        envelopeErrorDb=float(np.mean(np.abs(output[sung] - backing[sung]))),
        isolatedImpulses=impulses,
    )
