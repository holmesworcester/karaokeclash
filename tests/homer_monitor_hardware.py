"""Pace the production mixer and Homer worker from recorded mic input on the Radeon."""

import ctypes as C
import json
import os
from pathlib import Path
import threading
import time
import unittest
from unittest.mock import patch

import numpy as np

from audio import PARAMS, ROOT, decode
from character_monitor import character_worker
from desk_audio import DeskAudio, FP
from homer_timbre import monitor_delay


def render_paced(audio, source, *, step=64, lane=0):
    # Stress the 64-frame low-latency override and drain the monitor.
    padded = np.pad(source, (0, -len(source) % step)).astype("f4")
    result = np.empty_like(padded)
    zero, right = np.zeros(step, "f4"), np.empty(step, "f4")
    inputs = (FP * 4)(*[zero.ctypes.data_as(FP)] * 4)
    wake_lag = []
    start = time.perf_counter()
    for pos in range(0, len(padded), step):
        scheduled = start + pos / 48000
        time.sleep(max(0, scheduled - time.perf_counter()))
        wake_lag.append(time.perf_counter() - scheduled)
        inputs[lane] = padded[pos:].ctypes.data_as(FP)
        audio.call("render", inputs, result[pos:].ctypes.data_as(FP), right.ctypes.data_as(FP), step)
    return result[:len(source)], max(wake_lag)


def capture(source, packets, factory=character_worker, *, step=64, lane=0):
    audio = DeskAudio()
    hop = 960
    ready = threading.Event()
    messages = []
    def status(message):
        messages.append(message)
        ready.set()

    worker = None
    try:
        with patch.dict(os.environ, KARAOKE_GPU_TIMINGS="1"):
            worker = factory(audio, lane, "homer", 1, status, packets=packets)
        if not ready.wait(90) or messages != ["ready"]:
            raise RuntimeError(f"Homer initialization failed: {messages}")
        audio.call("config", lane, 3, b"natural", 0, 0, (C.c_float * len(PARAMS))(*(p[3] for p in PARAMS)))
        audio.call("master", 0., 0)
        audio.call("buffer", packets * 2)
        audio.prepare_track(np.zeros(2 * 48000, "i2"), None, dict(start=0, end=1, loop=True, bpm=120))
        audio.call("launch_at", -1, 0)
        audio.call("transport", 0, 1)
        audio.call("live", lane, 1)
        audio.call("character", lane, 1)
        result, clock_lag = render_paced(audio, np.pad(source, (0, hop * 6)), step=step, lane=lane)
        if messages != ["ready"] or not worker.timings:
            raise RuntimeError(f"Homer stopped during replay: {messages}")
        # Native wet includes both paths. Subtract even filtered packets
        # still in flight so the model count is a conservative lower bound.
        returned, held = audio.call("wet", lane), getattr(worker, "held", 0)
        report = dict(packets=packets, returned=returned, late=audio.call("misses", lane),
                      converted=max(0, returned - held), held_tone=held,
                      compute_p50_ms=round(float(np.median(worker.timings)), 2),
                      compute_p95_ms=round(float(np.percentile(worker.timings, 95)), 2),
                      compute_max_ms=round(max(worker.timings), 2),
                      clock_lag_max_ms=round(1000 * clock_lag, 2))
        return result, report
    finally:
        if worker:
            worker.stop()
        audio.close()


class LiveHomer(unittest.TestCase):
    def test_stable_model_reaches_second_mic_at_demo_level_and_desk_period(self):
        speech = decode(ROOT / "assets/voice-check.flac", 1, seconds=6, floating=True)
        # The demo peaked at 0.049–0.058. A timely filtered mic used to
        # satisfy the native wet counter even when no predictions made it.
        speech = speech * .055 / np.max(np.abs(speech))
        rendered, report = capture(speech, 2, step=256, lane=1)
        out = Path("build/evidence/homer-speech")
        out.mkdir(parents=True, exist_ok=True)
        (out / "demo-mic.json").write_text(json.dumps(report, indent=2))
        print(report, flush=True)
        self.assertGreater(report["converted"], .90 * len(speech) / 960, report)
        self.assertLess(report["held_tone"], .10 * report["returned"], report)
        self.assertLessEqual(report["late"], .01 * report["returned"], report)
        self.assertGreater(rendered[4800:].std(), .005)

    def test_deadlines_and_sustained_pitch_on_both_monitor_settings(self):
        from scipy.io import wavfile

        out = Path("build/evidence/homer-speech")
        out.mkdir(parents=True, exist_ok=True)
        speech = decode(ROOT / "assets/voice-check.flac", 1, seconds=6, floating=True)
        t = np.arange(48000) / 48000
        vowel = sum(.15 / i * np.sin(2*np.pi*125*i*t) for i in range(1, 13))
        source = np.r_[np.zeros(9600), speech, np.zeros(9600), vowel, np.zeros(9600)]
        for packets in (1, 2):
            with self.subTest(packets=packets):
                rendered, report = capture(source, packets)
                offset = packets * 1920 + monitor_delay(packets)
                result = rendered[offset:offset + len(source)]
                wavfile.write(out / f"live-{packets * 40}ms.wav", 48000, result)
                (out / f"live-{packets * 40}ms.json").write_text(json.dumps(report, indent=2))
                print(report, flush=True)
                self.assertGreater(report["returned"], len(source) // 960 * .97)
                self.assertLessEqual(report["late"], max(2, .01 * report["returned"]))
                # Most packets must carry a fresh prediction, even in fast mode.
                self.assertLess(report["held_tone"], report["returned"] * (.5 if packets == 1 else .1))
                self.assertLess(report["compute_p95_ms"], packets * 20)
                held = result[-48000:-19200]
                self.assertGreater(held.std(), .005)
                # A held note must repeat at the singer's period, including across GPU hops.
                period = 48000 // 125
                self.assertGreater(np.corrcoef(held[:-period], held[period:])[0, 1], .85)
