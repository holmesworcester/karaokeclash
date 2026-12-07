"""Split the isolated guide with MDX Karaoke 2 on its original clock."""

import os
from pathlib import Path
import subprocess

import numpy as np
import onnxruntime as ort
from scipy import signal
from scipy.io import wavfile

MODEL = Path(__file__).resolve().parents[1] / "build/backing-vocals/karaoke-2.onnx"


def separate_guide(guide, dest):
    rate, fft, hop, frames, bins = 44100, 5120, 1024, 256, 2048
    data = subprocess.check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-i",
            guide,
            "-ar",
            str(rate),
            "-ac",
            "2",
            "-f",
            "f32le",
            "-",
        ]
    )
    x = np.frombuffer(data, "<f4").reshape(-1, 2).T
    config = ort.SessionOptions()
    config.intra_op_num_threads = config.inter_op_num_threads = 1
    net = ort.InferenceSession(
        os.environ.get("KARAOKE_BACKING_MODEL", str(MODEL)), config, providers=["CPUExecutionProvider"]
    )
    length, step = (frames - 1) * hop, 192 * hop
    overlap = length - step
    pad = overlap // 2
    padded = np.pad(x, ((0, 0), (pad, length)))
    backing = np.zeros_like(padded)
    weights = np.zeros(padded.shape[1], "f4")
    ramp = np.ones(length, "f4")
    ramp[:overlap] = np.linspace(0, 1, overlap)
    ramp[-overlap:] = 1 - ramp[:overlap]
    for start in range(0, x.shape[1] + pad, step):
        block = slice(start, start + length)
        _, _, z = signal.stft(padded[:, block], nperseg=fft, noverlap=fft - hop, padded=False)
        z = z[:, :bins] * (fft / 2)
        packed = np.stack((z.real, z.imag), axis=1).reshape(1, 4, bins, frames)
        packed[:, :, :3] = 0
        name = net.get_inputs()[0].name
        y = (net.run(None, {name: packed})[0] - net.run(None, {name: -packed})[0]) * 0.5
        y = y.reshape(2, 2, bins, frames)
        z = (y[:, 0] + 1j * y[:, 1]) / (fft / 2)
        _, audio = signal.istft(
            np.pad(z, ((0, 0), (0, fft // 2 + 1 - bins), (0, 0))), nperseg=fft, noverlap=fft - hop
        )
        backing[:, block] += ramp * audio
        weights[block] += ramp
    center = slice(pad, pad + x.shape[1])
    backing = backing[:, center] * (1.065 / weights[center])
    wavfile.write(dest / "backing-vocals.wav", rate, backing.T)
    wavfile.write(dest / "lead.wav", rate, (x - backing).T)
