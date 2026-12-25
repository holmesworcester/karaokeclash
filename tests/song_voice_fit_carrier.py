"""Fit static synth harmonics to a short performance through the desk's speech bands."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy import linalg, ndimage, signal, sparse
from song_voice_presets import SOUNDS
from song_voice_regenerate import SpeechMic
from song_voice_render import RATE, render_voice
from song_voice_review import decode, recorded_voice


def fit_carriers(mic, reference, key, notes, bpm, reserve):
    """Return one full-clip fit and a second fit with the reserved audio excluded."""
    preset = SOUNDS[key]
    seconds = len(mic) / RATE

    def play(score, partials):
        return render_voice(mic, score, [(0, seconds, key)], bpm=bpm, carrier=partials).mean(axis=1)

    # Difference against the zero-amplitude probe removes the parallel articulation
    # path. Quadrature probes then give the native mic envelope for each band.
    probe = [[0, seconds, 0]]
    quiet = play(probe, [[0, 1, 0, 0, 0]])
    envelope = []
    for band in range(preset.bands):
        cosine = play(probe, [[0, 1, band, 1, 0]]) - quiet
        sine = play(probe, [[0, 1, band, 0, 1]]) - quiet
        envelope.append(signal.resample_poly(np.hypot(cosine, sine), 1, 4).clip(0))
    envelope = np.array(envelope)
    rate = RATE // 4
    r = signal.resample_poly(reference, 1, 4)
    silent_oscillators = [[i, 1, 0, 0, 0] for i in range(len(notes))]
    base = signal.resample_poly(play(notes, silent_oscillators), 1, 4)
    t = np.arange(len(r)) / rate
    centers = np.geomspace(preset.low, preset.high, preset.bands)

    # Each pair of columns is one persistent sine/cosine on one MIDI note.
    # Two overlapping speech filters articulate it. No recorded waveform or
    # target envelopes are stored in the oscillator score.
    blocks, tones = [], []
    for i, (start, end, pitch) in enumerate(notes):
        lo, hi = round(start * rate), min(len(t), round(end * rate))
        hz = 440 * 2 ** ((pitch - 69) / 12)
        for harmonic in range(1, min(24 if pitch < 45 else 15, int(3600 / hz)) + 1):
            center = max(160, hz * harmonic)
            band = int(np.argmin(abs(np.log(centers / center))))
            neighbor = int(np.clip(band + (-3 if band > 12 else 3), 4, preset.bands - 2))
            phase = 2 * np.pi * hz * harmonic * (t[lo:hi] - start)
            pair = np.column_stack((np.cos(phase), np.sin(phase)))
            for index in sorted({band, neighbor}):
                active = sparse.csr_matrix(pair * envelope[index, lo:hi, None])
                blocks.append(
                    sparse.vstack([sparse.csr_matrix((lo, 2)), active, sparse.csr_matrix((len(t) - hi, 2))])
                )
                tones.append((i, harmonic, index))
    basis = sparse.hstack(blocks, format="csr")

    def fit(use):
        selected = basis[use]
        gram = (selected.T @ selected).toarray()
        ridge = 0.09 * np.diag(gram) + 0.003
        chol = linalg.cho_factor(gram + np.diag(ridge))

        def project(target):
            return linalg.cho_solve(chol, selected.T @ (target - base)[use])

        weights = project(r)
        # Match both samples and spectrograms. Matching samples alone can
        # suppress entirely audible consonants whose phases differ.
        for _ in range(5):
            prediction = basis @ weights + base
            target = np.zeros_like(r)
            for window in (256, 768):
                hop = window // 4

                def stft(x, size):
                    return signal.stft(x, rate, nperseg=size, noverlap=3 * size // 4)

                _, times, actual = stft(prediction, window)
                _, _, wanted = stft(r, window)
                inside = ndimage.minimum_filter1d(use.astype(int), window, mode="constant")
                allowed = inside[np.minimum(len(t) - 1, np.rint(times * rate).astype(int))]
                ratio = np.clip(abs(wanted) / (abs(actual) + 1e-5), 0.22, 4)
                spectrum = actual * (1 + allowed[None, :] * (ratio - 1))
                _, adjusted = signal.istft(spectrum, rate, nperseg=window, noverlap=window - hop)
                target += adjusted[: len(r)] / 2
            weights = project(0.33 * r + 0.67 * target)

        pairs = dict(zip(tones, weights.reshape(-1, 2)))
        # A note entirely inside the reserved word uses a previously heard
        # oscillator of the same pitch. Its reference audio stays out of fitting.
        usable = [use[round(a * rate) : round(b * rate)].sum() / rate for a, b, _ in notes]
        for i, (start, _, pitch) in enumerate(notes):
            if usable[i] >= 0.09:
                continue
            choices = [j for j, (a, _, n) in enumerate(notes) if a < start and n == pitch and usable[j] > 0.15]
            if choices:
                j = choices[-1]
                for ii, h, band in tones:
                    if ii == i and (j, h, band) in pairs:
                        pairs[i, h, band] = pairs[j, h, band]
        return [
            [*tone, float(pair[0]), float(pair[1])]
            for tone, pair in pairs.items()
            if np.linalg.norm(pair) > 0.012
        ]

    return fit(np.ones(len(t), bool)), fit((t < reserve[0]) | (t >= reserve[1]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("input", type=Path, help="Aligned recorded microphone or Piper .onnx model")
    parser.add_argument("output", type=Path)
    parser.add_argument("--preset", default="doin-it-right")
    args = parser.parse_args()
    row = json.loads(args.manifest.read_text())[args.preset]
    mic = (SpeechMic(args.input).perform(row) if args.input.suffix.lower() == ".onnx"
           else recorded_voice(args.input))
    if len(mic) != round(row["seconds"] * RATE):
        parser.error("The microphone must cover the full scored passage")
    ref = decode(args.manifest.parent / row["reference"])[: len(mic)]
    full, validation = fit_carriers(
        mic, ref, args.preset, row["notes"], row["bpm"], row["validation"]["exclude"]
    )
    args.output.write_text(
        json.dumps({"carrier": full, "validationCarrier": validation}, allow_nan=False) + "\n"
    )
