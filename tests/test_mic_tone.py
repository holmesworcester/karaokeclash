"""Authored mic tone, measured at the output of the production mixer."""

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from audio import FP
from desk import Desk
from desk_audio import DeskAudio
from oke_playback import MicCues
from oke_sounds import assignment

RATE = 48000


class MicTone(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("desk.STATE", Path(tmp) / "session"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.desk = Desk()
        self.addCleanup(self.desk.window.destroy)
        for lane in range(4):
            self.desk.vocal_modes[lane].set_active_id("off")
            self.desk.compressor_controls[lane]["enabled"].set_active(False)
            self.desk.dynamics_controls[lane]["gate_db"].set_value(-80)
            self.desk.dynamics_controls[lane]["limiter_db"].set_value(0)
            self.desk.audio.call("reverb", lane, 0)
            self.desk.audio.call("live", lane, int(lane == 0))
        self.desk.audio.prepare_track(np.zeros(20 * RATE, "i2"), None,
                                      dict(start=0, end=10, loop=True, bpm=120))
        self.desk.audio.call("launch_at", -1, 0)
        self.desk.audio.call("transport", 0, 1)

    def write(self, key, value):
        for name, setting in assignment(key, value).items():
            self.desk.set_lane_control(0, name, setting)

    def render(self, signal):
        silent = np.zeros(len(signal), "f4")
        rows = [np.ascontiguousarray(signal, "f4"), silent, silent, silent]
        inputs = (FP * 4)(*(row.ctypes.data_as(FP) for row in rows))
        left, right = np.zeros((2, len(signal)), "f4")
        self.desk.audio.call("render", inputs, left.ctypes.data_as(FP),
                             right.ctypes.data_as(FP), len(signal))
        return left, right

    @staticmethod
    def tone(hz, seconds):
        return .1 * np.sin(2 * np.pi * hz * np.arange(round(seconds * RATE)) / RATE)

    def level(self, hz):
        left, _ = self.render(self.tone(hz, 2))
        return float(np.sqrt(np.mean(left[RATE:] ** 2)))

    def test_highpass_and_lowpass_cut_outside_the_band_and_release(self):
        plain = {hz: self.level(hz) for hz in (60, 800, 6000)}
        self.write("highpass", "300Hz")
        self.write("lowpass", "2000Hz")
        self.assertLess(self.level(60), .02 * plain[60])
        self.assertLess(self.level(6000), .05 * plain[6000])
        self.assertGreater(self.level(800), .9 * plain[800])
        self.write("highpass", "off")
        self.write("lowpass", "off")
        for hz in plain:
            self.assertAlmostEqual(self.level(hz), plain[hz], delta=.05 * plain[hz])

    def echoes(self):
        for name, value in assignment("delay", "on").items():
            self.desk.set_lane_control(0, name, value)
        for key, value in (("delay.time", "1/8"), ("delay.mix", "50%"), ("delay.feedback", "60%")):
            self.write(key, value)
        self.desk.audio.call("tempo", 120.0)
        burst = np.zeros(RATE, "f4")
        burst[:1200] = self.tone(1000, .025)
        left, right = self.render(burst)
        step = RATE // 4  # An eighth note at 120 BPM.
        peak = lambda x, k: float(np.abs(x[k * step:k * step + 2400]).max())
        return [(peak(left, k), peak(right, k)) for k in (1, 2, 3)]

    def test_pingpong_repeats_alternate_sides(self):
        self.write("delay.pingpong", "on")
        first, second, third = self.echoes()
        self.assertGreater(first[0], 8 * first[1])
        self.assertGreater(second[1], 8 * second[0])
        self.assertGreater(third[0], 8 * third[1])
        self.assertGreater(first[0], second[1])

    def test_filtered_echo_stays_centred(self):
        self.write("delay.lowpass", "3000Hz")
        for left, right in self.echoes():
            self.assertGreater(left, 0)
            self.assertAlmostEqual(left, right, delta=1e-5)

    def test_written_note_replaces_the_key(self):
        self.desk.vocal_modes[0].set_active_id("autotune")
        for key, value in (("autotune", "on"), ("engine", "rubberband"), ("retune", "0ms"),
                           ("tune.notes", "G")):
            self.write(key, value)
        # Sing E3, three semitones under the written G3.
        t = np.arange(3 * RATE) / RATE
        voice = sum(.06 / n * np.sin(2 * np.pi * 164.81 * n * t) for n in range(1, 6))
        left, _ = self.render(voice)
        heard = left[2 * RATE:2 * RATE + 16384] * np.hanning(16384)
        spectrum = np.abs(np.fft.rfft(heard, 1 << 17))
        hz = np.fft.rfftfreq(1 << 17, 1 / RATE)
        band = (hz > 130) & (hz < 260)
        self.assertAlmostEqual(float(hz[band][spectrum[band].argmax()]), 196.0, delta=3)

    def test_cues_apply_on_time_and_leaving_the_arrangement_restores_the_mic(self):
        rack = type("Rack", (), dict(suspended=set(), active=set()))()
        lanes = [{} for _ in range(4)]
        events = [dict(time=0, mic=0, values=assignment("lowpass", "600Hz")),
                  dict(time=4, mic=0, values=assignment("lowpass", "off"))]
        cues = MicCues(self.desk, events)
        cues.start(rack, lanes, 0)
        self.assertEqual(self.desk.mic_tones[3]["lowpass"], 600)
        cues.apply(5)
        self.assertEqual(self.desk.mic_tones[3]["lowpass"], 0)
        cues.apply(1)
        self.assertEqual(self.desk.mic_tones[3]["lowpass"], 600)
        self.desk.session["builder_previous_mix"] = dict(lanes=lanes, tempo=120, slot=1)
        self.desk.restore_builder_mix()
        self.assertEqual(self.desk.mic_tones[3]["lowpass"], 0)

    def test_settings_parse(self):
        self.assertEqual(assignment("tune.notes", "G D"), {"tone.tune.notes": 1 << 7 | 1 << 2})
        self.assertEqual(assignment("highpass", "180Hz"), {"tone.highpass": 180})
        self.assertEqual(assignment("delay.pingpong", "on"), {"tone.delay.pingpong": 1})
        self.assertEqual(assignment("tune.follow", "off"), {"tone.tune.follow": 0})
        for key, value in (("tune.notes", "H"), ("tune.follow", "C"), ("lowpass", "5Hz"), ("highpass", "180")):
            with self.assertRaises(ValueError):
                assignment(key, value)


if __name__ == "__main__":
    unittest.main()
