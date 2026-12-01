"""Transcribe a separated piano with the Kong et al. onset/offset regression model."""

import argparse
import json
from pathlib import Path
import subprocess

import numpy as np
from scipy.signal import find_peaks


def decode(onset, offset, frame, velocity, threshold=0.38):
    """Keep each struck key, including a new attack while its previous sound is decaying."""
    notes = []
    for column in range(onset.shape[1]):
        starts = find_peaks(np.pad(onset[:, column], 1), height=threshold, distance=4)[0] - 1
        ends = find_peaks(offset[:, column], height=0.3, distance=3)[0]

        def time_at(curve, i):
            # Interpolate the apex of the three neighboring regression samples.
            a, b, c = np.pad(curve[max(0, i - 1) : i + 2], (int(i == 0), int(i + 1 == len(curve))))
            curvature = 2 * b - a - c
            delta = (c - a) / (2 * curvature) if curvature > 1e-6 else 0
            return max(0, round(10 * (i + np.clip(delta, -0.5, 0.5))))

        for i, limit in zip(starts, np.r_[starts[1:], len(frame)]):
            if frame[i : min(limit, i + 7), column].max() < 0.18:
                continue
            quiet = np.flatnonzero(frame[i + 3 : limit, column] < 0.13)
            last = min(limit, i + 3 + quiet[0]) if len(quiet) else limit
            j = ends.searchsorted(i + 3)
            release = ends[j] if j < len(ends) and ends[j] < min(last + 4, limit) else last
            start = time_at(onset[:, column], i)
            end = min(
                int(release * 10),
                time_at(onset[:, column], limit) if limit < len(frame) else int(limit * 10),
            )
            if end - start >= 28:
                notes.append(
                    [start, end, column + 21, int(np.clip(round(128 * velocity[i, column]), 1, 127))]
                )
    return sorted(notes)


def transcribe(path, model):
    import onnxruntime as ort

    x = np.frombuffer(
        subprocess.check_output(
            ["ffmpeg", "-v", "error", "-i", str(path), "-ar", "16000", "-ac", "1", "-f", "f32le", "-"]
        ),
        "<f4",
    )
    config = ort.SessionOptions()
    config.intra_op_num_threads = 4
    session = ort.InferenceSession(str(model), config, providers=["CPUExecutionProvider"])
    names = ["reg_onset_output", "reg_offset_output", "frame_output", "velocity_output"]
    frames = (len(x) + 159) // 160
    outputs = [np.zeros((frames, 88), np.float32) for _ in names]
    # Both directions of the recurrent network see a second of real context at each internal seam.
    padded = np.pad(x, (16000, 160000))
    for start in range(0, frames, 800):
        window = padded[start * 160 : start * 160 + 160000]
        prediction = session.run(names, {"waveform": window[None]})
        size = min(800, frames - start)
        for out, p in zip(outputs, prediction, strict=True):
            out[start : start + size] = p[0, 100 : 100 + size]
    limit_ms = round(1000 * len(x) / 16000)
    return [[a, min(b, limit_ms), k, v] for a, b, k, v in decode(*outputs) if a < limit_ms]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("stem", "model", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(transcribe(args.stem, args.model)))
