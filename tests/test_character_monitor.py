"""The shipping monitor must identify filtered mic audio during an inference stall."""

import ctypes as C
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from audience import MIC_NAMES
from character_monitor import character_worker
from character_priority import LIVE_QUOTA, live_priority
from desk import Desk, GLib
from desk_audio import DeskAudio, FP
from session_log import SessionLog


def wait_for(condition):
    deadline = time.monotonic() + 5
    while not condition():
        if time.monotonic() >= deadline:
            raise AssertionError("Timed out waiting for monitor")
        time.sleep(.002)


class CharacterMonitor(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.quota = self.root / "karaoke-backing-midi.service/cpu.max"
        self.quota.parent.mkdir()
        self.enterContext(patch("character_priority.MIDI_QUOTA", self.quota))

    def test_service_start_restart_and_operator_limit_are_respected(self):
        with live_priority():
            self.quota.write_bytes(b"max 100000\n")
            wait_for(lambda: self.quota.read_bytes().strip() == LIVE_QUOTA)
            old = self.quota.rename(self.root / "old")
            self.quota.write_bytes(b"max 100000\n")
            wait_for(lambda: self.quota.read_bytes().strip() == LIVE_QUOTA)
            self.assertEqual(old.read_bytes().strip(), b"max 100000")
            # An operator changed the limit while the character was active.
            self.quota.write_bytes(b"2500 5000\n")
        self.assertEqual(self.quota.read_bytes().strip(), b"2500 5000")

    def test_crash_releases_the_background_limit(self):
        self.quota.write_bytes(b"max 100000\n")
        # Simulate losing the GUI without running its cleanup handlers.
        code = """
import os, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import character_priority as priority
priority.MIDI_QUOTA = Path(sys.argv[2])
with priority.live_priority():
    while priority.MIDI_QUOTA.read_bytes().strip() != priority.LIVE_QUOTA:
        time.sleep(.01)
    os._exit(0)
"""
        modules = Path(__file__).resolve().parents[1] / "linux-four"
        subprocess.run([sys.executable, "-I", "-c", code, modules, self.quota], timeout=5, check=True)
        wait_for(lambda: self.quota.read_bytes().strip() == b"max 100000")

    def test_stall_and_recovery_on_the_same_mic(self):
        self.quota.write_bytes(b"max 100000\n")
        self.enterContext(patch("desk.STATE", self.root / "state"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        desk = Desk()
        self.addCleanup(desk.window.destroy)
        self.addCleanup(desk.close)
        log = SessionLog(desk, self.root)
        self.addCleanup(log.close)
        lane = 1
        desk.mic_connected = lambda i: i == lane
        desk.strips[lane].update(vocal_mode="off", compressor=False)
        desk.audio.prepare_track(np.zeros(2 * 48000, "i2"), None, dict(start=0, end=1, loop=True, bpm=120))
        desk.audio.call("launch_at", -1, 0)
        desk.audio.call("transport", 0, 1)
        desk.audio.call("live", lane, 1)
        # Fast mode sends one 20 ms hop at a time so this test can step the
        # actual mixer by hand and wait for each decision without clock jitter.
        desk.session["gpu_hops"] = 2
        desk.audio.call("buffer", 2)
        block = self.root / "stall"
        block.touch()
        command = [sys.executable, "-I", "-u", "-c", """
import os, sys, time
from array import array
print("READY 16000", file=sys.stderr)
while chunk := sys.stdin.buffer.read(640):
    while os.path.exists(sys.argv[1]):
        time.sleep(.002)
    # Double the frequency to distinguish the model from the mic.
    sys.stdout.buffer.write((array("h", chunk)[::2] * 2).tobytes())
""", str(block)]

        def start(*args, **kwargs):
            return character_worker(*args, command=command, **kwargs)

        with patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.root), KARAOKE_GPU_TIMINGS="1"), \
                patch("desk.character_worker", side_effect=start):
            desk.voice(lane, 3)
            worker = desk.workers[lane]
            context = GLib.MainContext.default()

            def ready():
                context.iteration(False)
                return desk.worker_status[lane] == "GPU live"
            wait_for(ready)
            wait_for(lambda: self.quota.read_bytes().strip() == LIVE_QUOTA)

            mic = (.055 * np.sin(2 * np.pi * 300 * np.arange(960) / 48000)).astype("f4")
            left, right = np.empty((2, len(mic)), "f4")
            inputs = (FP * 4)()
            inputs[lane] = mic.ctypes.data_as(FP)

            def render_hop():
                target = worker.converted + worker.held + 1
                desk.audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), len(mic))
                wait_for(lambda: worker.converted + worker.held == target)

            for _ in range(10):
                render_hop()
            # The native mixer is receiving packets on time, all filtered.
            self.assertGreater(desk.audio.call("wet", lane), 0)
            self.assertEqual(desk.audio.call("misses", lane), 0)
            self.assertEqual(worker.counts(), dict(converted=0, filtered=10))
            self.assertEqual(np.argmax(abs(np.fft.rfft(left))) * 50, 300)
            desk.tick()
            state, tip = desk.gpu_indicator(lane)
            self.assertEqual(state, "error")
            self.assertIn("100% filtered mic", tip)
            log.poll()
            log.poll()
            log.stats()

            block.unlink()
            # Only the in-flight packet and the newest packet can still be queued.
            wait_for(lambda: len(worker.timings) >= 2)
            worker.wait = 1.0  # The recovery check is independent of scheduler jitter.
            for _ in range(50):
                render_hop()
            self.assertEqual(len(worker.timings), 52)
            self.assertEqual(worker.counts(), dict(converted=50, filtered=10))
            self.assertEqual(np.argmax(abs(np.fft.rfft(left))) * 50, 600)
            desk.tick()
            self.assertEqual(desk.gpu_indicator(lane), ("live", ""))
            self.assertIn("50 converted", worker.status())
            log.poll()
            desk.voice(lane, 0)
        self.assertEqual(self.quota.read_bytes().strip(), b"max 100000")
        records = [json.loads(line) for line in log.path.read_text().splitlines()]
        events = [r for r in records if r.get("kind") == MIC_NAMES[lane] + " Homer fallback"]
        self.assertEqual([r["event"] for r in events], ["problem", "resolved"])
        self.assertEqual(events[0]["filtered"], 10)
        self.assertIn("filtered mic", events[0]["scene"]["gpu"][lane])
        stats = next(r for r in records if r["event"] == "stats")
        self.assertEqual(stats["homer"][MIC_NAMES[lane]], dict(converted=0, filtered=10))
