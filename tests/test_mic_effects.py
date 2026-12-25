"""Compare the two mic inputs at the output of the production mixer."""

import ctypes as C
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from audio import FP, PARAMS, SP, VOICES
from desk import Desk, TAL_VOCODER
from desk_audio import DeskAudio


class MicEffects(unittest.TestCase):
    @staticmethod
    def _start_playback(audio, seconds=1.0, loop=True):
        audio.prepare_track(
            np.zeros(2 * round(seconds * 48000), "i2"),
            None,
            dict(start=0, end=seconds, loop=loop, bpm=120),
        )
        audio.call("launch_at", -1, 0)
        audio.call("transport", 0, 1)

    def test_mics_stay_silent_when_stopped_paused_or_ended(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("desk.STATE", Path(tmp) / "session"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        desk = Desk()
        self.addCleanup(desk.window.destroy)
        for lane in range(4):
            desk.vocal_modes[lane].set_active_id("off")
            desk.compressor_controls[lane]["enabled"].set_active(False)
            desk.dynamics_controls[lane]["gate_db"].set_value(-80)
            desk.dynamics_controls[lane]["limiter_db"].set_value(0)
            desk.audio.call("reverb", lane, .35)
            desk.audio.call("live", lane, 1)
        frames = 24000
        t = np.arange(frames) / 48000
        signals = np.array([.12 * np.sin(2 * np.pi * hz * t) for hz in (180, 260, 380, 520)], "f4")
        inputs = (FP * 4)(*(row.ctypes.data_as(FP) for row in signals))

        def render():
            left, right = np.zeros((2, frames), "f4")
            desk.audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), frames)
            return left, right

        # Before any song plays, live mics remain completely silent and unmetered.
        left, right = render()
        np.testing.assert_array_equal(left, 0)
        np.testing.assert_array_equal(right, 0)
        for lane in range(4):
            self.assertEqual(desk.audio.call("peak", lane), 0)

        # Pressing Play makes live mics audible immediately.
        self._start_playback(desk.audio, seconds=1.0, loop=False)
        left, right = render()
        self.assertGreater(left.std(), .05)
        self.assertGreater(desk.audio.call("peak", 0), .05)

        # Pausing immediately silences live mics and clears reverb/delay tails.
        desk.audio.call("transport", 0, 0)
        left, right = render()
        np.testing.assert_array_equal(left, 0)
        np.testing.assert_array_equal(right, 0)
        for lane in range(4):
            self.assertEqual(desk.audio.call("peak", lane), 0)

        # Resuming and running past the end of a non-looping song cuts mics at EOF.
        desk.audio.call("transport", 0, 1)
        left, right = render()
        self.assertGreater(left.std(), .05)
        self.assertFalse(desk.audio.call("playing"))
        left, right = render()
        np.testing.assert_array_equal(left, 0)
        np.testing.assert_array_equal(right, 0)

    def test_gate_closes_on_room_and_limiter_caps_only_its_mic_after_fader(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("desk.STATE", Path(tmp) / "session"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        desk = Desk()
        self.addCleanup(desk.window.destroy)
        for lane in range(4):
            desk.compressor_controls[lane]["enabled"].set_active(False)
            desk.dynamics_controls[lane]["gate_db"].set_value(-80)
            desk.dynamics_controls[lane]["limiter_db"].set_value(0)
        for i in range(2):
            desk.vocal_modes[i].set_active_id("off")
            desk.audio.call("live", i, 1)
        self._start_playback(desk.audio)
        desk.mic_mix.volumes[0].set_value(150)
        frames = 48000
        t = np.arange(frames) / frames
        signals = np.zeros((4, frames), "f4")
        signals[0] = .002 * np.sin(2*np.pi*350*t)
        signals[0, 9600:19200] *= 100
        signals[1] = .015 * np.sin(2*np.pi*225*t)
        inputs = (FP * 4)(*(row.ctypes.data_as(FP) for row in signals))

        def render():
            left, right = np.zeros((2, frames), "f4")
            desk.audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), frames)
            np.testing.assert_array_equal(left, right)
            return left - signals[1]

        np.testing.assert_allclose(render(), signals[0]*1.5, atol=1.e-7)
        desk.dynamics_controls[0]["gate_db"].set_value(-40)
        gated = render()
        np.testing.assert_allclose(gated[:9500], 0, atol=1.e-7)
        np.testing.assert_allclose(gated[10500:19200], signals[0, 10500:19200]*1.5, atol=1.e-7)
        np.testing.assert_allclose(gated[-4800:], 0, atol=1.e-7)
        desk.dynamics_controls[0]["limiter_db"].set_value(-20)
        self.assertAlmostEqual(np.abs(render()).max(), .1, places=6)
        desk.compressor_controls[0]["enabled"].set_active(True)
        signals[1].fill(0)
        self.assertAlmostEqual(np.abs(render()).max(), .1, places=6)
        desk.flush()
        from desk import settings
        saved = settings()["strips"]
        self.assertEqual([(s["gate_db"], s["limiter_db"]) for s in saved],
                         [(-40, -20), (-80, 0), (-80, 0), (-80, 0)])

    def test_four_faders_and_shared_compression_in_the_rendered_mix(self):
        with tempfile.TemporaryDirectory() as tmp, patch("desk.STATE", Path(tmp) / "session"), \
                patch("desk.catalog", return_value={}), patch.object(DeskAudio, "resources"):
            desk = Desk()
            try:
                mix = desk.mic_mix
                self.assertEqual([w.get_name() for w in mix.volumes],
                                 [f"mic.{n}.volume" for n in range(1, 5)])
                mix.compression["enabled"].set_active(False)
                mix.dynamics["gate_db"].set_value(-80)
                mix.dynamics["limiter_db"].set_value(0)
                for lane in range(4):
                    desk.vocal_modes[lane].set_active_id("off")  # Measure the written FFT bins.
                    desk.audio.call("live", lane, 1)
                self._start_playback(desk.audio)
                frames = 48000
                t = np.arange(frames) / frames
                pitches = [134, 326, 562, 874]
                signals = np.array([.05*np.sin(2*np.pi*hz*t) for hz in pitches], "f4")
                inputs = (FP * 4)(*(lane.ctypes.data_as(FP) for lane in signals))

                def render():
                    left, right = np.zeros((2, frames), "f4")
                    desk.audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), frames)
                    np.testing.assert_array_equal(left, right)
                    return left

                gains = [0, .25, 1, 1.5]
                for widget, gain in zip(mix.volumes, gains):
                    widget.set_value(gain * 100)
                expected = np.array(gains) @ signals
                np.testing.assert_allclose(render(), expected, atol=1.e-7)
                # A live fader jump ramps from the previous gain.
                mix.volumes[1].set_value(0)
                fading = render()
                self.assertGreater(abs(fading[30] - (expected - .25*signals[1])[30]), .003)
                np.testing.assert_allclose(fading[1000:], (expected - .25*signals[1])[1000:], atol=1.e-7)
                mix.volumes[1].set_value(25)
                desk.compressor_controls[2]["threshold"].set_value(-32)
                self.assertEqual(mix.compression["threshold"].value_text(0), "Mixed")
                mix.compression["enabled"].set_active(True)
                mix.compression["threshold"].set_value(-36)
                self.assertTrue(all(s["compressor"] and s["values"][8] == -36 for s in desk.strips))
                self.assertTrue(all(s["volume"] == g*100 for s, g in zip(desk.strips, gains)))
                # All four compressors use the same curve; the post-effect
                # faders retain their ratios when the louder phrases are reduced.
                wet = np.abs(np.fft.rfft(render()[frames//2:]))[np.array(pitches)//2]
                dry = np.abs(np.fft.rfft(expected[frames//2:]))[np.array(pitches)//2]
                self.assertLess(wet[0], .1)
                ratio = wet[1:] / dry[1:]
                self.assertTrue(np.all((.4 < ratio) & (ratio < .7)), ratio)
                desk.ceiling.set_value(-24)
                self.assertLessEqual(np.abs(render()).max(), 10**(-24/20) + 1.e-6)
                desk.flush()
                from desk import settings
                self.assertEqual([s["volume"] for s in settings()["strips"]], [0, 25, 100, 150])
            finally:
                desk.window.destroy()

    def test_mute_buttons_silence_their_mic_keep_the_fader_and_survive_a_restart(self):
        import cairo
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("desk.STATE", Path(tmp) / "session"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        desk = Desk()
        self.addCleanup(lambda: desk.window.destroy())
        frames, pitches = 48000, np.array([134, 326, 562, 874])
        waves = (.05 * np.sin(2*np.pi*pitches[:, None]*np.arange(frames)/frames)).astype("f4")
        inputs = (FP * 4)(*(lane.ctypes.data_as(FP) for lane in waves))

        def heard():
            self._start_playback(desk.audio)
            for lane in range(4):
                desk.audio.call("live", lane, 1)
            left, right = np.zeros((2, frames), "f4")
            desk.audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), frames)
            # Autotune can move each singer half a semitone. Measure the peak in
            # that band's settled audio, suppressing leakage from the other mics.
            settled = left[frames//2:]
            window = np.hanning(len(settled))
            spectrum = 2 * abs(np.fft.rfft(settled * window)) / window.sum()
            hz = np.fft.rfftfreq(len(settled), 1/48000)
            return [spectrum[abs(hz - pitch) < .04 * pitch].max() > .008 for pitch in pitches]

        def middle(widget):
            width, height = widget.get_allocated_width(), widget.get_allocated_height()
            image = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
            widget.draw(cairo.Context(image))
            image.flush()
            return np.frombuffer(image.get_data(), "u1").reshape(height, width, 4)[height//2, width//2, :3].mean()

        mix = desk.mic_mix
        self.assertEqual([w.get_name() for w in mix.mutes], [f"mic.{n}.mute" for n in range(1, 5)])
        for button in mix.mutes:
            self.assertEqual(button.get_allocated_width(), button.get_allocated_height())
        self.assertEqual(heard(), [True]*4)
        lit = middle(mix.mutes[1])
        mix.volumes[1].set_value(140)
        mix.mutes[1].clicked()
        self.assertLess(middle(mix.mutes[1]), lit * .5)
        self.assertEqual(heard(), [True, False, True, True])
        self.assertAlmostEqual(desk.audio.call("peak", 1), .05, delta=.001)
        # Moving a muted fader sets the level for later without letting it through.
        mix.volumes[1].set_value(90)
        self.assertEqual(heard(), [True, False, True, True])
        desk.window.destroy()
        desk = Desk()
        mix = desk.mic_mix
        self.assertEqual([w.get_active() for w in mix.mutes], [False, True, False, False])
        self.assertEqual(mix.volumes[1].get_value(), 90)
        self.assertEqual(heard(), [True, False, True, True])
        mix.mutes[1].clicked()
        self.assertEqual(heard(), [True]*4)

    def test_version_backing_knob_changes_three_rendered_mics_and_recalls_mixed_room(self):
        from desk_midi import decode
        from performance_controls import validate_controls
        from version_rack import DEFAULT_ROWS
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("desk.STATE", Path(tmp) / "session"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        desk = Desk()
        self.addCleanup(desk.window.destroy)
        mix, rack = desk.mic_mix, desk.version_rack
        threshold = "mic.backing.compressor.threshold"
        lead = "mic.4.compressor.threshold"
        defaults = [key for _, keys in DEFAULT_ROWS for key in keys]
        self.assertEqual(list(rack.visible_dials), defaults)
        for key, dial in rack.visible_dials.items():
            self.assertEqual(dial.get_name(), key)
            target = desk.midi_map.maps.controls[key]
            self.assertIs(target.face.get_adjustment(), dial.get_adjustment())
            self.assertTrue(hasattr(dial, 'midi_gesture'))
            self.assertIs(target.w.get_adjustment(), dial.get_adjustment())
        for lane in range(4):
            desk.vocal_modes[lane].set_active_id("off")
            desk.audio.call("live", lane, 1)
        self._start_playback(desk.audio)
        mix.compression["enabled"].set_active(True)
        mix.compression["max_lift"].set_value(0)
        mix.compression["threshold"].set_value(-8)
        pitches = np.array([134, 326, 562, 874])
        frames = 48000
        waves = (.05 * np.sin(2*np.pi*pitches[:, None]*np.arange(frames)/frames)).astype("f4")
        inputs = (FP * 4)(*(lane.ctypes.data_as(FP) for lane in waves))

        def amplitudes():
            left, right = np.zeros((2, frames), "f4")
            desk.audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), frames)
            return np.abs(np.fft.rfft(left[frames//2:]))[pitches//2]

        # Let each independent compressor settle at the starting level.
        amplitudes()
        baseline = amplitudes()
        # The first backing mic already has the authored value. The other
        # two must still follow it, without disturbing the fourth mic.
        desk.compressor_controls[0]["threshold"].set_value(-36)
        self.assertEqual(rack.visible_dials[threshold].value_text(-36), "Mixed")
        assignment = dict(source=["*", 1, "cc", 21], mode="absolute", min=0., max=1.)
        rows = [dict(id=threshold, value=-36, mapping=assignment), dict(id="dj.filter", value=0)]
        validate_controls(rows)
        rack.select("backing-compression", rows)
        self.assertEqual(list(rack.visible_dials), [threshold, "dj.filter"])
        self.assertEqual([s["values"][8] for s in desk.strips], [-36, -36, -36, -8])
        amplitudes()
        wet = amplitudes() / baseline
        self.assertTrue(np.all(wet[:3] < .7), wet)
        self.assertAlmostEqual(wet[3], 1., delta=.015)
        maps = desk.midi_map.maps
        maps.event(decode("Live controller", 0xb0, 21, 127), 1)
        maps.advance(2)
        self.assertEqual([s["values"][8] for s in desk.strips], [-8]*4)
        rack.select("original:other")
        self.assertEqual(list(rack.visible_dials), defaults)
        self.assertEqual([s["values"][8] for s in desk.strips], [-36, -8, -8, -8])
        rack.visible_dials[threshold].set_value(-36)
        self.assertEqual([s["values"][8] for s in desk.strips], [-36, -36, -36, -8])
        rack.visible_dials[lead].set_value(-24)
        self.assertEqual([s["values"][8] for s in desk.strips], [-36, -36, -36, -24])
        rack.select()
        self.assertEqual([s["values"][8] for s in desk.strips], [-36, -8, -8, -8])
        rack.select("original:other")
        self.assertEqual([s["values"][8] for s in desk.strips], [-36, -36, -36, -24])
        rack.select("backing-compression", rows)
        self.assertEqual([s["values"][8] for s in desk.strips], [-36, -36, -36, -8])
        # Switching from three backing mics to two still writes the second
        # mic when the first already holds the authored value. The duet lead
        # on mic 3 retains its independent room threshold.
        rack.select("duet", rows, backing_mics=(1, 2))
        self.assertEqual([s["values"][8] for s in desk.strips], [-36, -36, -8, -8])
        self.assertFalse(rack.visible_dials[threshold].mixed)
        # In a trio version only mic 1 is a backing singer. The same
        # authored control and its CC must leave both extra leads alone.
        rack.select("trio", rows, backing_mics=(1,))
        maps.event(decode("Live controller", 0xb0, 21, 127), 3)
        maps.advance(4)
        rack.visible_dials[threshold].set_value(-22)
        self.assertEqual([s["values"][8] for s in desk.strips], [-22, -8, -8, -8])

    def test_calibrated_defaults_level_quiet_mics_gate_room_and_link_all_mics_controls(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("desk.STATE", Path(tmp) / "session"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        desk = Desk()
        self.addCleanup(desk.window.destroy)
        mix = desk.mic_mix

        # Global All mics controls include compressor, room floor, gate and limiter.
        self.assertEqual(desk.ceiling.get_value(), -1)
        self.assertEqual(mix.compression["threshold"].get_value(), -8)
        self.assertEqual(mix.compression["ratio"].get_value(), 8)
        self.assertEqual(mix.compression["max_lift"].get_value(), 45)
        self.assertEqual(mix.compression["room_floor"].get_value(), -66)
        self.assertEqual(mix.dynamics["gate_db"].get_value(), -68)
        self.assertEqual(mix.dynamics["limiter_db"].get_value(), -1)

        for lane in range(4):
            desk.vocal_modes[lane].set_active_id("off")
            desk.audio.call("live", lane, 1)
        self._start_playback(desk.audio)

        frames = 48000
        t = np.arange(frames) / frames

        def measure_lane(lane, peak_db):
            signals = np.zeros((4, frames), "f4")
            signals[lane] = (10 ** (peak_db / 20)) * np.sin(2 * np.pi * 300 * t)
            inputs = (FP * 4)(*(row.ctypes.data_as(FP) for row in signals))
            left, right = np.zeros((2, frames), "f4")
            desk.audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), frames)
            settled = left[frames // 2:]
            rms = float(np.sqrt(np.mean(settled ** 2)))
            return (20 * np.log10(rms) if rms > 1e-9 else -180.0), float(np.abs(settled).max())

        # Idle MOTU room noise (-85 dBFS) is gated silent; even a quiet rear line input
        # (-53 dBFS peak / -56 dBFS RMS) lifts right up alongside a loud backing track,
        # matches a -15 dBFS preamp mic closely, and 0 dBFS peaks cap at -1 dBFS.
        idle_rms, idle_peak = measure_lane(0, -85)
        self.assertLess(idle_peak, 1e-6)
        quiet_line_rms, _ = measure_lane(2, -53)
        mid_rms, _ = measure_lane(1, -35)
        hot_rms, _ = measure_lane(0, -15)
        scream_rms, scream_peak = measure_lane(3, 0)
        self.assertGreater(quiet_line_rms, -15.0)
        self.assertGreater(mid_rms, -13.0)
        self.assertLess(abs(hot_rms - quiet_line_rms), 6.0)
        self.assertLessEqual(scream_peak, 10 ** (-1 / 20) + 1e-4)
        self.assertGreater(scream_rms, -10.0)

        # Diverging one mic shows Mixed on the global Gate/Limiter dials, and Calibrated defaults restores all four.
        desk.dynamics_controls[0]["gate_db"].set_value(-35)
        desk.dynamics_controls[1]["limiter_db"].set_value(-26)
        desk.compressor_controls[0]["enabled"].set_active(False)
        self.assertEqual(mix.dynamics["gate_db"].value_text(0), "Mixed")
        self.assertEqual(mix.dynamics["limiter_db"].value_text(0), "Mixed")
        self.assertTrue(mix.compression["enabled"].get_inconsistent())

        desk.midi_map.maps.controls["mic.all.reset_dynamics"].w.clicked()
        self.assertTrue(all(s["compressor"] for s in desk.strips))
        self.assertTrue(all(s["gate_db"] == -68 and s["limiter_db"] == -1 for s in desk.strips))
        self.assertTrue(all(s["values"][8:] == [-8, 8, 8, 100, 45, -66] for s in desk.strips))
        self.assertFalse(mix.dynamics["gate_db"].mixed)
        self.assertFalse(mix.dynamics["limiter_db"].mixed)

    def test_carrier_assignment_and_character_rehearsal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            t = np.arange(48000) / 48000
            guide = (2400 * np.sin(2*np.pi*300*t)).astype("<i2")
            for name, samples in (("guide", guide), ("bed", np.zeros_like(guide))):
                with wave.open(str(root / (name + ".wav")), "wb") as file:
                    file.setparams((1, 2, 48000, 0, "NONE", ""))
                    file.writeframes(samples.tobytes())
            song = dict(id="A", title="A", label="A", track="A", start=0, end=1,
                        bpm=120, loop=True, guide=root / "guide.wav", rows={}, key="D minor",
                        score=dict(events=[[0, [69]]], duration=1))
            bed = root / "bed.wav"
            with patch("desk.catalog", return_value={"A": song}), patch("desk.STATE", root / "session"), \
                    patch("desk.playback_files", return_value=(bed, bed)), patch.object(DeskAudio, "resources"):
                desk = Desk()
                try:
                    desk.open_audio = lambda: True
                    desk.cells[0][0].assign("A")
                    self.assertEqual(desk.strips[0]["voice"], TAL_VOCODER)
                    desk.strips[0]["anchor"] = "autotune"
                    desk.configure()
                    self.assertIn("D minor", desk.cells[0][1].get_accessible().get_name())
                    # A carrier on a later strip must still be configured.
                    desk.set_song_assignment(2, "anchor", "mic:1")
                    desk.cells[1][1].assign("A")
                    self.assertEqual(desk.cells[1][2].get_label(), "TAL Vocoder")
                    self.assertEqual(desk.cells[2][2].get_label(), "TAL Vocoder")
                    desk.voice(1, 1)
                    desk.voice(2, 1)
                    self.assertEqual(desk.cells[1][2].get_label(), "Vocoder Clear")
                    self.assertEqual(desk.cells[2][2].get_label(), "Vocoder Clear")
                    self.assertEqual(desk.cells[2][2].get_tooltip_text(), "Vocoder notes from A")
                    # With a natural Hear assignment, explicitly choosing the
                    # vocoder on Red uses Red's own displayed song score.
                    desk.set_song_assignment(0, "anchor", "natural")
                    desk.voice(0, 1)
                    self.assertEqual(desk.cells[0][2].get_tooltip_text(), "Vocoder notes from A")
                    desk.voice(0, 0)
                    desk.install()
                    desk.test.refresh()
                    desk.vocal_modes[1].set_active_id("off")  # Compare original guide and carrier frequencies.
                    desk.test.buttons[1].clicked()

                    def spectrum():
                        timeout = time.monotonic() + 5
                        while any(desk.test.pending) and time.monotonic() < timeout:
                            desk.test.refresh()
                            time.sleep(.005)
                        self.assertFalse(any(desk.test.pending))
                        self.assertTrue(desk.audio.call("playing"))
                        left, right = np.zeros((2, 48000), "f4")
                        desk.audio.call("render", None, left.ctypes.data_as(FP), right.ctypes.data_as(FP), len(left))
                        return abs(np.fft.rfft(left * np.hanning(len(left))))

                    desk.mix_controls[1].set_active_id("mute")
                    wet = spectrum()
                    self.assertGreater(wet[440], 15)
                    desk.voice(1, 0)
                    dry = spectrum()
                    self.assertGreater(dry[300], 300)
                    self.assertLess(dry[440], .001 * dry[300])

                    # A busy GPU leaves the unconverted guide on the strip.
                    # Its selected character must not silently apply a MIDI carrier.
                    with patch("desk.character_worker", side_effect=OSError("GPU in use")):
                        desk.voice(1, 3)
                        desk.cells[1][1].assign("A")
                        self.assertEqual(desk.worker_status[1], "GPU in use")
                        mix = spectrum()
                        self.assertGreater(mix[300], 300)
                        self.assertLess(mix[440], .01 * mix[300])
                finally:
                    desk.window.destroy()

    def test_switching_effects_releases_and_reacquires_the_score_on_live_audio(self):
        audio = DeskAudio()
        self.addCleanup(audio.close)
        t = np.arange(24000) / 48000
        mic = (.065 * np.sin(2*np.pi*300*t)).astype("f4")
        inputs = (FP * 4)()
        inputs[1] = mic.ctypes.data_as(FP)
        values = (C.c_float * len(PARAMS))(*(p[3] for p in PARAMS))
        for key, note in [(b"red", 69), (b"green", 81)]:
            audio.call("note", key, 0, 1, note)
            audio.call("score", key, 1, None, 0)
        audio.prepare_track(np.zeros(96000, "i2"), None, dict(start=0, end=1, bpm=120))
        audio.call("launch_at", -1, 0)
        audio.call("live", 1, 1)
        audio.call("transport", 0, 1)
        # A half-second block contains 150 input cycles, so changes below are
        # driven by control transitions on one mixer with continuous input.
        for voice, key in [(1, b"red"), (3, b"red"), (3, b"green"), (2, b"green"),
                           (1, b"green"), (0, b"green"), (1, b"red"), (1, b"missing")]:
            with self.subTest(voice=VOICES[voice], key=key):
                audio.call("config", 1, voice, key, 0, 0, values)
                left, right = np.zeros((2, len(t)), "f4")
                audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), len(t))
                spectrum = np.abs(np.fft.rfft(left * np.hanning(len(t))))
                if voice == 1 and key in (b"red", b"green"):
                    hz = 440 if key == b"red" else 880
                    self.assertGreater(spectrum[hz // 2], 5)
                else:
                    self.assertLess(spectrum[440 // 2], 1)
                    self.assertLess(spectrum[880 // 2], 1)
                    self.assertGreater(left.std(), .01)

    def test_blue_monday_bass_rests_do_not_cut_syllables(self):
        from test_singing import spoken_word

        audio = DeskAudio()
        self.addCleanup(audio.close)
        # Select original note lengths to hear the dry syllable in the bass rest.
        audio.call("glide", 0, 0)
        # First note and first rest of the installed Blue Monday MIDI score.
        audio.call("note", b"Blue Monday", 0, .11561, 41)
        audio.call("note", b"Blue Monday", .23121, .34634, 41)
        audio.call("score", b"Blue Monday", 1, None, 0)
        region = dict(track="Blue Monday", start=0, end=1, bpm=130.29)
        audio.prepare_track(np.zeros(96000, "i2"), None, region)
        audio.call("launch_at", -1, 0)
        values = (C.c_float * len(PARAMS))(*(p[3] for p in PARAMS))
        audio.call("config", 0, 1, b"Blue Monday", 0, 0, values)
        audio.call("live", 0, 1)
        audio.call("transport", 0, 1)
        word = spoken_word("sister").astype("f4")
        speech = .15 * np.resize(word, 24000) / max(abs(word))
        inputs = (FP * 4)()
        inputs[0] = speech.ctypes.data_as(FP)
        left, right = np.zeros((2, len(speech)), "f4")
        audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), len(left))
        rest = slice(6000, 10800)
        self.assertGreater(speech[rest].std(), .001)
        # The master limiter can still release during a rest.
        self.assertGreater(left[rest].std() / speech[rest].std(), .7)
        self.assertGreater(np.corrcoef(left[rest], speech[rest])[0, 1], .99)
        held = slice(480, 5200)
        # The consonant's amplitude contour survives on the modulated upper
        # bands, even though its original waveform is absent from a wet voice.
        def envelopes(pcm):
            bright = np.diff(pcm[held])
            return np.sqrt(np.mean(bright[:len(bright)//240*240].reshape(-1, 240)**2, axis=1))
        self.assertGreater(np.corrcoef(envelopes(speech)[:-1], envelopes(left)[1:])[0, 1], .65)
        self.assertGreater(np.std(left[held] - speech[held]), .002)

    def test_vocal_matches_mic_through_each_effect(self):
        t = np.arange(48000) / 48000
        # Off-key, with harmonics to excite the vocoder and a gap for effect tails.
        pcm = (1800 * (np.sin(2*np.pi*276*t) + .4*np.sin(2*np.pi*552*t))
               * (t < .65)).astype("i2")
        dry = pcm.astype("f4") / 32768
        song = dict(track="guide", start=0, end=1, loop=True, bpm=120)
        bed = np.zeros(2 * len(t), "i2")
        values = (C.c_float * len(PARAMS))(*(p[3] for p in PARAMS))
        carrier = np.repeat((12000 * np.sin(2*np.pi*400*t)).astype("i2"), 2)

        def render(test, anchor=b"notes", voice=0, mask=0, flags=0, reverb=0):
            audio = DeskAudio()
            try:
                audio.call("note", b"notes", 0, 1, 69)  # A4, 440 Hz
                audio.call("score", b"notes", 1, None, 0)
                audio.call("note", b"Doin' It Right", 0, 1, 64)
                audio.call("score", b"Doin' It Right", 1, None, 0)
                audio.call("score", b"recording", 1, carrier.ctypes.data_as(SP), len(carrier))
                audio.prepare_track(bed, None, song)
                audio.call("launch_at", -1, 0)
                audio.call("config", 2, voice, anchor, mask, flags, values)
                audio.call("reverb", 2, reverb)
                audio.call("live", 2, int(not test))
                inputs = (FP * 4)()
                if test:
                    audio.test_source(2, pcm, song, song)
                    audio.call("test_lanes", 1 << 2)
                else:
                    inputs[2] = dry.ctypes.data_as(FP)
                audio.call("transport", 0, 1)
                left, right = np.zeros((2, len(t)), "f4")
                audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), len(t))
                np.testing.assert_array_equal(left, right)
                return left
            finally:
                audio.close()

        for test in (False, True):
            np.testing.assert_array_equal(render(test, anchor=b"missing", voice=1), render(test))
            for voice in (0, 2, *range(3, len(VOICES))):
                baseline = render(test, anchor=b"natural", voice=voice)
                for anchor in (b"notes", b"recording"):
                    with self.subTest(rehearsal=test, voice=VOICES[voice], anchor=anchor):
                        np.testing.assert_array_equal(render(test, anchor=anchor, voice=voice), baseline)
        for name, settings in (
            ("MIDI carrier", dict(voice=1)),
            ("transcribed carrier", dict(voice=1, anchor=b"recording")),
            ("Technologic", dict(voice=2, anchor=b"natural")),
            ("pitch", dict(mask=1)),
            ("pulse", dict(flags=1)),
            ("delay", dict(flags=2)),
            ("compression", dict(flags=4)),
            ("reverb", dict(reverb=.5)),
            ("combined", dict(voice=1, mask=1, flags=7, reverb=.5)),
        ):
            with self.subTest(effect=name):
                mic = render(False, **settings)
                rehearsal = render(True, **settings)
                np.testing.assert_allclose(rehearsal, mic, rtol=0, atol=1e-6)
                self.assertGreater(rehearsal.std(), .001)
                self.assertGreater((rehearsal - dry).std(), .001)
                if settings.get("voice") and settings.get("anchor") != b"natural":
                    hz = 392 if settings.get("anchor") == b"recording" else 440  # G4 or A4
                    # The carrier frequency is absent from the guide.
                    window = slice(4800, 24000)
                    signal = rehearsal[window] * np.hanning(19200)
                    self.assertGreater(abs(np.fft.rfft(signal))[round(hz * 19200 / 48000)], 5)
