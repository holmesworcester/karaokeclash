"""Measure recording-clock beat times and the number of beats between adjacent bar starts."""
from pathlib import Path
import subprocess

import numpy as np
from scipy.ndimage import maximum_filter1d

MODELS = Path(__file__).resolve().parents[1] / "build/downbeat-model"
SOURCE = "Beat This! small0 (50 fps)"


def peaks(logits):
    frames = np.flatnonzero((logits > 0) & (logits == maximum_filter1d(logits, 7)))
    if not frames.size:
        return frames
    groups = np.split(frames, np.where(np.diff(frames) > 1)[0] + 1)
    return np.array([group.mean() for group in groups])


class BeatTracker:
    def __init__(self):
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        def load(name):
            return ort.InferenceSession(str(MODELS / name), options, providers=["CPUExecutionProvider"])
        self.frontend = load("logmel.onnx")
        self.network = load("small0.onnx")

    def measure(self, path):
        raw = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
                                       "-map", "0:a:0", "-ac", "1", "-ar", "22050", "-f", "f32le", "-"])
        audio = np.frombuffer(raw, dtype="<f4")
        if len(audio) < 1024:
            raise ValueError("Recording is too short for beat analysis")
        spect, = self.frontend.run(None, {"audio": audio})
        # Match the training window, overlapping six context frames on each side.
        # Move the final window back so its predictions have full musical context.
        padded = np.pad(spect, ((6, 6), (0, 0)))
        logits = np.empty((2, len(spect)), np.float32)
        for first in reversed(range(0, len(spect), 1488)):
            start = min(first, max(0, len(padded) - 1500))
            chunk = padded[start:start + 1500]
            outputs = self.network.run(["beat", "downbeat"], {"spect": chunk[None]})
            logits[:, start:start + len(chunk) - 12] = np.vstack(outputs)[:, 6:-6]
        beats, downs = map(peaks, logits)
        # The model emits separate peaks. Snap each downbeat to its closest beat.
        indices = sorted({int(np.abs(beats - d).argmin()) for d in downs}) if beats.size else []
        return dict(beatSource=SOURCE, beats=(beats / 50).tolist(),
                    downbeats=(beats[indices] / 50).tolist(), beatsPerBar=np.diff(indices).tolist())
