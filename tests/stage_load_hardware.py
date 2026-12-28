"""Homer sings on the Radeon while the game screen draws beside him. Neither may notice the other.

One process paces recorded speech through the mixer and Homer's worker, as homer_monitor_hardware
does. Another runs a whole desk with the stage at 1920x1080 and four windows. The stage is off, on
with the heaviest themes one after the other while the crowd chants, and off again, so the machine's own
noise is measured too.
"""
import ctypes as C
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import unittest

import numpy as np

SEGMENTS = ("off", *os.environ.get("KARAOKE_LOAD_THEMES", "flight robots impossible rio ducks").split(), "off")
SECONDS = float(os.environ.get("KARAOKE_LOAD_SECONDS", 9))
OUT = Path(__file__).resolve().parents[1] / "build/evidence/stage"


def percentiles(values):
    return dict(zip(("p50", "p95", "p99", "max"), (round(float(v), 3) for v in np.percentile(values, (50, 95, 99, 100)))))


def stage_process():
    """A desk that shows the theme named on each line of stdin, and answers with what it cost."""
    from stage_live import Room
    from test_stage import Singing, fixture
    case = Singing()
    case.setUp()
    try:
        desk = case.open("panes = 4\n" + fixture.DRY + "B sings DuetFixture.nate\n")
        show = desk.stage_show
        desk.stage.move(0, 0)
        desk.stage.resize(1920, 1080)
        desk.show_stage()
        show.crowd.pick("hey")
        room = Room(desk, None)
        tell = show.send_changed
        sent = {}

        def send(key, message):
            sent[key] = dict(message, busy=True) if key == "gpu" else message
            return tell(key, sent[key])
        show.send_changed = send
        room.play()
        print("ready", flush=True)
        for line in sys.stdin:
            name = line.strip()
            if name == "off":
                show.stop()
            else:
                show.choose(name)
                show.start()
                assert room.run(60, lambda: show.live), show.status
                room.run(2)
            print("showing", flush=True)
            room.cost.clear()
            stats = []
            room.run(SECONDS, lambda: stats.append(dict(show.stats)) or False)
            assert name == "off" or sent["crowd"]["calls"], "Nobody chants"
            seen = list({json.dumps(s): s for s in stats if s}.values()) if name != "off" else []
            print(json.dumps(dict(audio_ms=percentiles(np.array(room.cost) * 1000), stage=seen[1:])), flush=True)
        show.stop()
    finally:
        case.doCleanups()


class Load(unittest.TestCase):
    def test_homer_keeps_his_deadlines_beside_the_heaviest_themes(self):
        from audio import PARAMS, ROOT, decode
        from character_monitor import character_worker
        from desk_audio import DeskAudio, FP

        child = subprocess.Popen([sys.executable, __file__, "--stage"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(child.wait)
        self.addCleanup(child.stdin.close)
        audio, ready, messages = DeskAudio(), threading.Event(), []
        self.addCleanup(audio.close)
        os.environ["KARAOKE_GPU_TIMINGS"] = "1"
        worker = character_worker(audio, 0, "homer", 1, lambda m: (messages.append(m), ready.set()), packets=2)
        self.addCleanup(worker.stop)
        self.assertTrue(ready.wait(90) and messages == ["ready"], messages)
        self.assertEqual(child.stdout.readline().strip(), "ready")
        audio.call("config", 0, 3, b"natural", 0, 0, (C.c_float * len(PARAMS))(*(p[3] for p in PARAMS)))
        audio.call("master", 0., 0)
        audio.call("buffer", 4)
        audio.prepare_track(np.zeros(2 * 48000, "i2"), None, dict(start=0, end=1, loop=True, bpm=120))
        audio.call("launch_at", -1, 0)
        audio.call("transport", 0, 1)
        audio.call("live", 0, 1)
        audio.call("character", 0, 1)
        speech = decode(ROOT / "assets/voice-check.flac", 1, seconds=6, floating=True).astype("f4")
        stop, lag = threading.Event(), []

        def mixer():
            block, zero, out = 256, np.zeros(256, "f4"), np.empty((2, 256), "f4")
            begin, n = time.perf_counter(), 0
            while not stop.is_set():
                due = begin + n * block / 48000
                time.sleep(max(0, due - time.perf_counter()))
                lag.append(time.perf_counter() - due)
                at = n * block % (len(speech) - block)
                inputs = (FP * 4)(speech[at:].ctypes.data_as(FP), *[zero.ctypes.data_as(FP)] * 3)
                audio.call("render", inputs, *(x.ctypes.data_as(FP) for x in out), block)
                n += 1
        thread = threading.Thread(target=mixer)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(stop.set)
        rows = []
        count = lambda: (audio.call("wet", 0), audio.call("misses", 0), getattr(worker, "held", 0), len(worker.timings), len(lag))  # noqa: E731
        for name in SEGMENTS:
            child.stdin.write(name + "\n")
            child.stdin.flush()
            self.assertEqual(child.stdout.readline().strip(), "showing")
            before = count()
            report = json.loads(child.stdout.readline())
            after = count()
            rows.append(dict(show=name, packets=after[0]-before[0], late=after[1]-before[1], held=after[2]-before[2],
                             homer_ms=percentiles(worker.timings[before[3]:after[3]]), **report))
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "load.json").write_text(json.dumps(rows, indent=1))
        for row in rows:
            print(json.dumps(row), flush=True)
        self.assertEqual(messages, ["ready"])
        for row in rows:
            with self.subTest(row["show"]):
                self.assertGreater(row["packets"], SECONDS * 50 * .95)
                self.assertLessEqual(row["late"], max(2, .01 * row["packets"]))
                self.assertLess(row["held"], .1 * row["packets"])
                self.assertLess(row["homer_ms"]["p95"], 40)       # Two 20 ms packets of room.
                self.assertLess(row["audio_ms"]["p99"], 2.5)      # Under half of one 256-frame period.
                if row["show"] != "off":
                    self.assertGreater(np.median([s["fps"] for s in row["stage"]]), 55)


if __name__ == "__main__":
    stage_process() if "--stage" in sys.argv else unittest.main()
