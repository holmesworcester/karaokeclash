"""Measure the production control path and stereo render during playback."""
import ctypes as C
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from audio import FP, PARAMS, decode
from desk import Desk, settings
from desk_audio import DeskAudio

RATE = 48000
FREQUENCIES = (40, 800, 10000)


class DeskDJ(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for ctx in (patch("desk.STATE", Path(temp.name) / "session"), patch("desk.catalog", return_value={}),
                    patch.object(DeskAudio, "resources")):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.desk = Desk()
        self.addCleanup(self.desk.window.destroy)
        self.desk.mic_mix.studio.set_active(True)  # Exact levels in, exact levels out.
        self.audio = self.desk.audio
        self.knobs = self.desk.dj.controls

    def play(self, bed, guide=None):
        frames = len(bed)
        to_pcm = lambda a: np.rint(a * 32768).astype("i2").ravel()
        self.audio.prepare_track(to_pcm(bed), None if guide is None else to_pcm(guide),
                                 dict(start=0, end=frames/RATE, bpm=120))
        self.audio.call("tempo", 120)
        self.audio.call("launch_at", -1, 0)
        self.audio.call("transport", 0, 1)

    def render(self, frames, mic=None):
        left, right = np.zeros((2, frames), dtype="f4")
        inputs = (FP * 4)()
        if mic is not None:
            inputs[0] = mic.ctypes.data_as(FP)
        self.audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), frames)
        return np.stack((left, right))

    def test_eq_and_filter_on_playing_stereo_music(self):
        axis = 2*np.pi*np.arange(RATE)/RATE
        tones = np.sin(np.outer(axis, FREQUENCIES)) * .035
        bed = np.stack((tones.sum(axis=1), tones @ [.7, -.6, .4]), axis=1)
        self.play(bed)
        np.testing.assert_array_equal(self.render(RATE), np.rint(bed.T * 32768) / 32768)

        def levels():
            block = self.render(RATE // 2)[:, -RATE//4:]
            spectrum = np.abs(np.fft.rfft(block))
            return spectrum[:, np.array(FREQUENCIES) // 4]

        flat = levels()
        for i, key in enumerate(("dj.eq.low", "dj.eq.mid", "dj.eq.high")):
            knob = self.knobs[key]
            self.assertEqual(knob.get_name(), key)
            knob.set_value(0)
            change = levels() / flat
            self.assertTrue(np.all(change[:, i] < .0631), change)
            self.assertTrue(np.all(np.delete(change, i, axis=1) > .85), change)
            knob.set_value(100)
        sweep = self.knobs["dj.filter"]
        self.assertEqual(sweep.get_name(), "dj.filter")
        sweep.set_value(-100)
        lp = levels() / flat
        self.assertTrue(np.all(lp[:, 2] < .001) and np.all(lp[:, 0] > .6), lp)
        sweep.set_value(100)
        hp = levels() / flat
        self.assertTrue(np.all(hp[:, 0] < .001) and np.all(hp[:, 2] > .3), hp)
        sweep.set_value(0)
        self.knobs["dj.eq.high"].set_value(200)
        self.assertTrue(np.all((levels() / flat)[:, 2] > 1.8))
        self.desk.flush()
        self.assertEqual(settings()["dj"]["dj.eq.high"], 200)

    def test_instrumental_fader_ramps_both_channels_without_touching_guide_or_live_mic(self):
        bed = np.tile([.125, -.0625], (RATE, 1))
        guide = np.tile([.03125, -.03125], (RATE, 1))
        self.play(bed, guide)
        self.audio.call("transport", 2, 1)
        values = (C.c_float * len(PARAMS))(*(p[3] for p in PARAMS))
        self.audio.call("config", 0, 0, b"", 0, 0, values)
        self.audio.call("live", 0, 1)
        # Measure the backing ramp independently of the mic gate opening.
        self.audio.call("mic_dynamics", 0, -80, 0)
        mic = np.linspace(-.04, .04, 1024, dtype="f4")
        voices = mic + .8 * guide[:len(mic)].T

        def instrumental():
            return self.render(len(mic), mic) - voices

        original = bed[:len(mic)].T
        np.testing.assert_allclose(instrumental(), original, atol=1e-7)
        self.desk.backing_volume.set_value(25)
        quiet = instrumental()
        np.testing.assert_allclose(quiet[:, 256:], .25 * original[:, 256:], atol=1e-7)
        self.assertLess(np.max(abs(np.diff(quiet))), .001)
        self.desk.backing_mute.clicked()
        np.testing.assert_allclose(instrumental()[:, 256:], 0, atol=1e-7)
        self.desk.backing_mute.clicked()
        np.testing.assert_allclose(instrumental()[:, 256:], .25 * original[:, 256:], atol=1e-7)

    def test_a_live_singer_stands_six_db_further_in_front_without_studio_mics_and_switching_never_clicks(self):
        t = np.arange(RATE)/RATE
        self.play(np.stack(2*[.2*np.sin(2*np.pi*100*t)], axis=1))
        values = (C.c_float * len(PARAMS))(*(p[3] for p in PARAMS))
        self.audio.call("config", 0, 0, b"", 0, 0, values)
        self.audio.call("mic_dynamics", 0, -80, 0)
        self.audio.call("live", 0, 1)
        mic = (.1*np.sin(2*np.pi*300*t)).astype("f4")
        button = self.desk.mic_mix.studio

        def levels(pcm):
            spectrum = np.abs(np.fft.rfft(pcm[0, -RATE//2:]))
            return 20*np.log10(spectrum[[50, 150]] / (RATE//4))   # The music, then the singer.

        studio = levels(self.render(RATE, mic))
        for on, change in ((False, (-4, 2)), (True, (0, 0))):
            button.set_active(on)
            switching = self.render(RATE, mic)
            np.testing.assert_allclose(levels(switching) - studio, change, atol=.02)
            self.assertLess(np.abs(np.diff(switching[0], 2)).max(), 1.5e-3, "The switch clicks")
        button.set_active(False)
        self.desk.mic_mix.mutes[0].clicked()
        self.desk.backing_mute.clicked()
        np.testing.assert_allclose(self.render(RATE, mic)[:, RATE//2:], 0, atol=1e-7)

    def test_all_band_kill_leaves_live_mic_and_recorded_guide(self):
        t = np.arange(RATE)/RATE
        bed = np.stack((.17*np.sin(2*np.pi*137*t), .12*np.cos(2*np.pi*700*t)), axis=1)
        guide = .035*np.sin(2*np.pi*440*t)
        self.play(bed, np.stack((guide, -guide), axis=1))
        self.audio.call("transport", 2, 1)
        values = (C.c_float * len(PARAMS))(*(p[3] for p in PARAMS))
        self.audio.call("config", 0, 0, b"", 0, 0, values)
        self.audio.call("live", 0, 1)
        for key in ("dj.eq.low", "dj.eq.mid", "dj.eq.high"):
            self.knobs[key].set_value(0)
        mic = (.065*np.sin(2*np.pi*289*t)).astype("f4")
        output = self.render(RATE, mic)
        wanted = .8 * np.rint(guide * 32768) / 32768
        np.testing.assert_allclose(output[:, RATE//2:], np.stack((mic + wanted, mic - wanted))[:, RATE//2:],
                                   atol=1.e-7)

    def test_recorded_backing_sweep(self):
        # Point at a provisioned full-band backing. Private audio stays on disk.
        path = os.environ.get("KARAOKE_DJ_TEST_RECORDING")
        if not path and (os.environ.get("KARAOKE_DJ_INSTALLED") or os.environ.get("KARAOKE_TEST_LIVE_DEADLINES")):
            from library import IMPORTS
            path = next(iter(sorted(IMPORTS.glob("*/backing.wav"))), None)
            self.assertIsNotNone(path, "The installed library needs a stereo backing")
        if not path:
            self.skipTest("Set KARAOKE_DJ_TEST_RECORDING to a private stereo backing")
        bed = decode(Path(path), 2, start=30, seconds=4).reshape(-1, 2) / 131072
        self.assertEqual(len(bed), 4 * RATE)
        self.play(bed)
        def spectrum(setting):
            self.knobs["dj.filter"].set_value(setting)
            self.audio.call("transport", 1, 0)
            audio = self.render(len(bed))[:, RATE:]
            return (abs(np.fft.rfft(audio * np.hanning(audio.shape[1])))**2).sum(axis=0)
        hz = np.fft.rfftfreq(3 * RATE, 1 / RATE)
        flat = spectrum(0)
        def change(wet, lo, hi):
            bins = (hz >= lo) & (hz < hi)
            self.assertGreater(flat[bins].sum(), 1)
            return 10 * np.log10(wet[bins].sum() / flat[bins].sum())
        lp, hp = spectrum(-100), spectrum(100)
        highs, lows = change(lp, 4000, 12000), change(hp, 40, 180)
        print(f"Recorded backing · LP treble {highs:.1f} dB, HP bass {lows:.1f} dB")
        self.assertLess(highs, -45)
        self.assertLess(lows, -45)

    def test_abrupt_dial_jumps_during_music_are_smoothed(self):
        # A sustained low note makes a discontinuity at the command audible.
        t = np.arange(RATE)/RATE
        note = .15*np.cos(2*np.pi*30*t)
        self.play(np.stack((note, note), axis=1))
        last = self.render(1600)
        for key, position in (("dj.eq.low", 0), ("dj.eq.low", 200), ("dj.filter", 100),
                              ("dj.filter", -100), ("dj.filter", 0)):
            self.knobs[key].set_value(position)
            block = self.render(1600)
            delta = np.diff(np.concatenate((last[:, -1:], block), axis=1))
            self.assertLess(np.abs(delta).max(), .003, key)
            last = block
