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


def consonant_losses(mic, rendered, rate, delay_ms):
    """Flag sustained losses of consonant-band energy relative to the same mic take."""
    hop = round(rate * .010)
    start = round(rate * delay_ms / 1000)
    count = min(len(mic), len(rendered) - start) // hop
    if count < 1:
        return []
    def levels(pcm):
        pcm = np.asarray(pcm[:count*hop], dtype=float)
        high = signal.sosfilt(signal.butter(4, [3000, 10500], btype="bandpass",
                                           fs=rate, output="sos"), pcm)
        def rms(x):
            return np.sqrt(np.mean(x.reshape(count, hop)**2, axis=1))
        total, hiss = rms(pcm), rms(high)
        scale = max(1e-8, np.percentile(total, 90))
        return total, hiss, 20*np.log10(np.maximum(hiss/scale, 1e-6))
    total, high, source_db = levels(mic)
    _, _, output_db = levels(rendered[start:])
    # Score audible, noise-rich mic frames. Silence in a separated backing stem
    # cannot veto this check because separation can put all of the /s/ on the lead.
    consonant = (high > .3*total) & (source_db > -30)
    loss = source_db - output_db
    edges = np.flatnonzero(np.diff(np.r_[False, consonant & (loss >= 18), False]))
    return [dict(startMs=int(a)*10, endMs=int(b)*10, lossDb=round(float(np.median(loss[a:b])), 1))
            for a, b in edges.reshape(-1, 2) if b-a >= 3]


def _mono_pitch_frames(pcm, rate):
    """Waveform-repetition pitch in centered 50 ms windows, on a 10 ms clock."""
    from math import gcd
    div = gcd(rate, 12000)
    x = signal.resample_poly(np.asarray(pcm, dtype=float), 12000//div, rate//div)
    window, hop = 600, 120
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(x, window//2), window)[::hop]
    notes = np.full(len(frames), np.nan)
    floor = max(1e-7, np.percentile(np.sqrt(np.mean(frames**2, axis=1)), 90)*.035)
    lags = np.arange(145)
    candidates = [[] for _ in frames]
    for first in range(0, len(frames), 256):
        chunk = frames[first:first+256].copy()
        chunk -= chunk.mean(axis=1, keepdims=True)
        power = np.c_[np.zeros(len(chunk)), np.cumsum(chunk**2, axis=1)]
        cov = np.fft.irfft(abs(np.fft.rfft(chunk, 2048))**2, 2048)[:, :len(lags)]
        corr = cov / np.sqrt(np.maximum(1e-14, power[:, window-lags]*(power[:, -1:] - power[:, lags])))
        for i, row in enumerate(corr):
            if power[i, -1] < window*floor**2:
                continue
            peaks = signal.find_peaks(row)[0]
            peaks = peaks[peaks >= 15]
            if len(peaks):
                for k in peaks[row[peaks] >= .75]:
                    delta = .5*(row[k+1]-row[k-1])/(2*row[k]-row[k-1]-row[k+1])
                    key = 69 + 12*np.log2(12000/((k+delta)*440))
                    # Repetition at twice the true period is also strong. Bias
                    # toward the first period and resolve ambiguity across frames.
                    cost = 1-row[k] + .035*np.log2(k/15)
                    candidates[first+i].append((key, cost))
    voiced = np.array([bool(row) for row in candidates])
    edges = np.flatnonzero(np.diff(np.r_[False, voiced, False]))
    for lo, hi in edges.reshape(-1, 2):
        previous, cost = np.array(candidates[lo]).T
        parents = []
        for i in range(lo+1, hi):
            current, evidence = np.array(candidates[i]).T
            paths = cost[:, None] + .024*np.abs(previous[:, None]-current)
            parent = paths.argmin(axis=0)
            parents.append(parent)
            cost = evidence + paths[parent, np.arange(len(current))]
            previous = current
        best = cost.argmin()
        for i in range(hi-1, lo-1, -1):
            notes[i] = candidates[i][best][0]
            if i > lo:
                best = parents[i-lo-1][best]
    return notes


def pitch_excursions(recorded, rendered, rate, delay_ms):
    """Flag excess pitch swing on a held studio note in independently sung mono parts."""
    start = round(rate*delay_ms/1000)
    a, b = _mono_pitch_frames(recorded, rate), _mono_pitch_frames(rendered[start:], rate)
    count = min(len(a), len(b))
    flags, error = [], []
    for i in range(0, count-24, 2):
        ref, wet = a[i:i+25], b[i:i+25]
        voiced = np.isfinite(ref) & np.isfinite(wet)
        if voiced.sum() < 24:
            continue
        ref, wet = ref[voiced], wet[voiced]
        ref_span, wet_span = [float(np.diff(np.percentile(v, [10, 90]))[0]) for v in (ref, wet)]
        if ref_span > .45:
            continue
        delta = float(np.median(wet-ref))
        error.append(delta)
        excess = wet_span - ref_span
        if excess > .55 or abs(delta) > .55:
            flags.append(dict(startMs=i*10, endMs=(i+24)*10,
                              studioSwingCents=round(100*ref_span), renderedSwingCents=round(100*wet_span),
                              offsetCents=round(100*delta)))
    # A single scoop can trip several overlapping analysis windows. Keep the
    # strongest example of each event so a reader can check it once by ear.
    def severity(row):
        return max(row["renderedSwingCents"]-row["studioSwingCents"], abs(row["offsetCents"]))
    selected = []
    for row in sorted(flags, key=severity, reverse=True):
        if not any(row["startMs"] < x["endMs"] and row["endMs"] > x["startMs"] for x in selected):
            selected.append(row)
    return dict(steadyWindows=len(error), medianOffsetCents=round(100*float(np.median(error))) if error else None,
                flags=sorted(selected, key=lambda x: x["startMs"]))


def word_endings(mic, recorded, rendered, rate, delay_ms, words):
    """Review the last 160 ms of each aligned word and the following 100 ms of release."""
    hop, lag = round(rate*.01), round(rate*delay_ms/1000)
    count = min(len(mic), len(recorded), len(rendered)-lag)//hop
    def level(wave):
        win = wave[:count*hop].astype(float).reshape(-1, hop)
        rms = np.sqrt(np.mean(win**2, axis=1))
        return 20*np.log10(np.maximum(1e-6, rms/max(1e-8, np.percentile(rms, 90))))
    source, backing, wet = map(level, (mic, recorded, rendered[lag:]))
    t = np.arange(count)*10+5
    report = []
    for i, (word, a, b) in enumerate(words):
        end = min(b+100, words[i+1][1] if i+1 < len(words) else count*10)
        inside = (t>=max(a,b-160)) & (t<end)
        audible = inside & (source>-26)
        both = audible & (backing>-26)
        missing = audible & (wet < source-18)
        report.append(dict(word=word, startMs=a, endMs=b, audibleLeadMs=int(audible.sum())*10,
                           missingLeadMs=int(missing.sum())*10,
                           bothAudibleMs=int(both.sum())*10, missingBothMs=int((missing & both).sum())*10))
    return report


def print_review(mic, recorded, rendered, rate, delay_ms, *, mono_backing=False, words=()):
    """Print time-addressable findings. A zero count covers only the selected checks."""
    losses = consonant_losses(mic, rendered, rate, delay_ms)
    flags = len(losses)
    missing_ms = (min(len(mic), len(recorded))-len(rendered))*1000/rate
    if missing_ms >= 10:
        print(f"TRUNCATED  render ends {missing_ms:.0f} ms before the source files")
        flags += 1
    for row in losses:
        loss = "at least 60" if row["lossDb"] >= 60 else f"{row['lossDb']:.0f}"
        print("CONSONANT  {startMs:5d}–{endMs:5d} ms  high band down ".format(**row) + loss + " dB")
    if words:
        for row in word_endings(mic, recorded, rendered, rate, delay_ms, words):
            print("WORD       {startMs:5d}–{endMs:5d} ms  {word}  {missingLeadMs}/{audibleLeadMs} ms"
                  " lost at release ({missingBothMs} ms with both source singers audible)".format(**row))
            flags += int(row["missingLeadMs"] >= 30)
    if mono_backing:
        pitch = pitch_excursions(recorded, rendered, rate, delay_ms)
        print(f"Steady reference windows: {pitch['steadyWindows']}, "
              f"median signed pitch difference: {pitch['medianOffsetCents']} cents")
        if not pitch["steadyWindows"]:
            print("UNSCORED   no jointly voiced, steady studio windows")
            flags += 1
        for row in pitch["flags"]:
            print("PITCH      {startMs:5d}–{endMs:5d} ms  studio {studioSwingCents} cents,"
                  " rendered {renderedSwingCents}, signed difference {offsetCents:+d}".format(**row))
        flags += len(pitch["flags"])
    print(f"{flags} findings for listening review")
    return flags


if __name__ == "__main__":
    import argparse
    import json
    import subprocess
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mic")
    parser.add_argument("recorded", help="independent recorded backing")
    parser.add_argument("rendered", help="isolated generated backing")
    parser.add_argument("--delay-ms", required=True, type=float, help="measured mic-to-render latency")
    parser.add_argument("--mono-backing", action="store_true", help="both backing files contain one singer")
    parser.add_argument("--words", type=Path, help="JSON rows of [word, startMs, endMs] on the mic file clock")
    args = parser.parse_args()
    if not np.isfinite(args.delay_ms) or args.delay_ms < 0:
        parser.error("delay must be finite and nonnegative")
    def decode(filename):
        pcm = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-i", filename,
                                      "-ac", "1", "-ar", "48000", "-f", "f32le", "-"])
        return np.frombuffer(pcm, "<f4")
    mic, recorded, rendered = map(decode, (args.mic, args.recorded, args.rendered))
    if min(len(mic), len(recorded), len(rendered)-round(48*args.delay_ms)) < 480:
        parser.error("need at least 10 ms of overlapping audio after latency compensation")
    words = [row[:3] for row in json.loads(args.words.read_text())] if args.words else []
    raise SystemExit(int(bool(print_review(mic, recorded, rendered, 48000, args.delay_ms,
                                           mono_backing=args.mono_backing, words=words))))
