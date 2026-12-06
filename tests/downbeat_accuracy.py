"""End-to-end beat tracker regression using a rendered groove with a known bar score."""
from pathlib import Path
import tempfile
import unittest

import numpy as np
from scipy.io.wavfile import write

from audit_downbeats import compare
from bar_agreement import matching_runs
from downbeats import BeatTracker


class RecordingGrid(unittest.TestCase):
    def test_matching_stops_at_missing_bars_and_meter_changes(self):
        grid = dict(downbeats=[.25, 2.25, 4.25, 6.25, 8.25, 12.25, 14.25, 16.25],
                    beatsPerBar=[4, 4, 3, 4, 8, 4, 4])
        reference = [i * 2 + .27 for i in range(9)]
        runs = matching_runs(reference, grid)
        self.assertEqual([(r["firstIndex"], r["endIndex"]) for r in runs], [(0, 2), (3, 4), (5, 7)])
        self.assertEqual(matching_runs([t + .5 for t in reference], grid), [])

    def test_silent_intro_only_has_no_matchable_bars(self):
        with tempfile.TemporaryDirectory() as tmp:
            audio = Path(tmp) / "silence.wav"
            write(audio, 22050, np.zeros(22050 * 5, np.float32))
            grid = BeatTracker().measure(audio)
        self.assertEqual(grid["downbeats"], [])
        self.assertEqual(grid["beatsPerBar"], [])

    def test_pickup_accelerating_groove_and_chunk_joins(self):
        rate = 22050
        offset = .37
        pulse = np.linspace(.54, .43, 96)
        times = offset + np.r_[0, np.cumsum(pulse[:-1])]
        samples = np.zeros(round((times[-1] + .45) * rate))
        rng = np.random.default_rng(7)
        t = np.arange(round(.4 * rate)) / rate
        for i, (start, period) in enumerate(zip(times, pulse)):
            index = round(start * rate)
            freq = (65.4, 87.3, 98, 73.4)[i // 4 % 4]
            tone = .22 * np.sin(2 * np.pi * freq * t) * np.exp(-9*t)
            if i % 2 == 0:
                tone += .55 * np.sin(2*np.pi*(52*t + 1.2*(1-np.exp(-40*t)))) * np.exp(-15*t)
            else:
                tone += .24 * rng.normal(size=len(t)) * np.exp(-27*t)
            if i % 4 == 0:
                tone += .18 * np.sin(2*np.pi*4*freq*t) * np.exp(-8*t)
            samples[index:index + len(t)] += tone
            for eighth in (0, period/2):
                h = round((start + eighth) * rate)
                samples[h:h+1000] += .12*rng.normal(size=1000)*np.exp(-80*t[:1000])
        with tempfile.TemporaryDirectory() as tmp:
            audio = Path(tmp) / "groove.wav"
            write(audio, rate, samples.astype(np.float32))
            grid = BeatTracker().measure(audio)
        for name, expected in (("beats", times), ("downbeats", times[::4])):
            score = compare(expected.tolist(), grid[name])
            print(name, score)
            self.assertGreaterEqual(score["f1"], .95)
        self.assertGreaterEqual(grid["beatsPerBar"].count(4), 21)
        self.assertLess(compare((times[::4] + pulse[::4]).tolist(), grid["downbeats"])["f1"], .1)


if __name__ == "__main__":
    unittest.main()
