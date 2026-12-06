"""Shape an independent spoken take on the song clock before it enters the vocoder."""

from math import gcd

import numpy as np
from scipy import signal


def align_speech(pcm, rate, points):
    """Pitch-preserving overlap-add using source/destination landmarks in seconds."""
    points = np.asarray(points, dtype=float)
    if (
        points.ndim != 2
        or points.shape[1] != 2
        or len(points) < 2
        or not np.isfinite(points).all()
        or np.any(points[0] != 0)
        or np.any(np.diff(points, axis=0) <= 0)
        or abs(points[-1, 0] * rate - len(pcm)) > 2
    ):
        raise ValueError("Speech landmarks must increase from zero to the end of the dry take")
    source, destination = points.T
    length = round(destination[-1] * rate)
    hop = max(1, round(0.008 * rate))
    window = 4 * hop
    search = round(0.009 * rate)
    padded = np.pad(pcm, (window, 2 * window))
    summed = np.zeros(length + 2 * window)
    weights = np.zeros_like(summed)
    hann = np.hanning(window)
    for position in range(0, length, hop):
        center = round(np.interp(position / rate, destination, source) * rate) + window // 2
        lo, hi = max(0, center - search), min(len(padded) - window, center + search)
        offset = center
        if position and lo < hi:
            # Match phase in the overlap, always searching around the scored
            # source time. A long hold cannot accumulate drift into the next word.
            previous = summed[position : position + window - hop]
            candidates = padded[lo : hi + len(previous)]
            corr = signal.correlate(candidates, previous, mode="valid", method="fft")
            integral = np.r_[0.0, np.cumsum(candidates.astype(float) ** 2)]
            power = integral[len(previous) :] - integral[: -len(previous)]
            offset = lo + int(np.argmax(corr / np.sqrt(np.maximum(power, 0) + 1e-12)))
        summed[position : position + window] += padded[offset : offset + window] * hann
        weights[position : position + window] += hann
    extent = slice(window // 2, window // 2 + length)
    return (summed[extent] / np.maximum(weights[extent], 1e-8)).astype("f4")


def speech_eq(pcm, rate, controls):
    """Interpolate four pre-vocoder gains in dB across word centers."""
    data = np.asarray(controls, dtype=float)
    if (
        data.ndim != 2
        or data.shape[1] != 5
        or not len(data)
        or not np.isfinite(data).all()
        or np.any(np.diff(data[:, 0]) <= 0)
    ):
        raise ValueError("Supply increasing times and four finite EQ gains per time")
    lows = [signal.sosfilt(signal.butter(2, hz, fs=rate, output="sos"), pcm) for hz in (300, 900, 2800)]
    bands = (lows[0], lows[1] - lows[0], lows[2] - lows[1], pcm - lows[2])
    t = np.arange(len(pcm)) / rate
    return sum(b * 10 ** (np.interp(t, data[:, 0], db) / 20) for b, db in zip(bands, data[:, 1:].T)).astype(
        "f4"
    )


def speech_stages(voice, score, rate):
    recipe = score["speechAlignment"]
    raw = voice.utterance(recipe["utterance"], score["speaker"])
    divisor = gcd(rate, voice.rate)
    dry = signal.resample_poly(raw, rate // divisor, voice.rate // divisor).astype("f4")
    aligned = align_speech(dry, rate, recipe["timeMap"])
    if len(aligned) != round(score["seconds"] * rate):
        raise ValueError("Speech timing must cover the full excerpt")
    return dry, aligned, speech_eq(aligned, rate, recipe["eq"])
