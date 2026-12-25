"""Check actual stereo output for backing ownership, follow links and test vocals."""
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from audio import FP
from desk import Desk, Gtk, TAL_VOCODER, VOCODER_HOLD, settings
from desk_audio import DeskAudio


class AudioRouting(unittest.TestCase):
    # Each song and stem has a distinct stereo sample. The guide is mono.
    STEMS = {
        "red": ((100, 220), (310, 460), 1100),
        "blue": ((510, 630), (710, 890), 2100),
        "green": ((920, 1050), (1220, 1370), 3100),
    }

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = root = Path(temp.name)
        songs, paths = {}, {}
        for name, (full, drums, guide) in self.STEMS.items():
            files = []
            for stem, frame in (("full", full), ("drums", drums), ("guide", (guide,))):
                path = root / f"{name}-{stem}.wav"
                with wave.open(str(path), "wb") as wav:
                    wav.setparams((len(frame), 2, 48000, 0, "NONE", ""))
                    wav.writeframes(np.asarray(frame, dtype="<i2").tobytes() * 48000)
                files.append(path)
            songs[name] = dict(id=name, title=name, label=name, track=name, bpm=240,
                               start=0, end=1, loop=True, guide=files[2], rows={})
            paths[name] = files[:2]
        for ctx in (patch("desk.catalog", return_value=songs), patch("desk.STATE", root / "session"),
                    patch("desk.playback_files", side_effect=lambda s: paths[s["id"]]),
                    patch.object(DeskAudio, "resources")):
            ctx.start()
            self.addCleanup(ctx.stop)
        d = self.desk = Desk()
        self.addCleanup(d.window.destroy)
        d.tempo.set_value(240)
        d.open_audio = lambda: True
        for strip in d.strips:
            # Isolate sample routing from the room's dynamics and pitch settings.
            strip["vocal_mode"] = "off"
            strip["compressor"] = False
            strip.update(gate_db=-80, limiter_db=0)
        d.cells[0][1].assign("red")
        d.install()
        d.cells[1][0].assign("blue")
        self.follow(1, 0)
        d.quant.set_active_id(".25")

    def follow(self, lane, leader):
        d = self.desk
        d.set_song_assignment(lane, "anchor", f"mic:{leader}")
        d.configure()
        d.assignment_changed(lane + 1)

    def render(self, frames):
        left, right = np.zeros((2, frames), dtype="f4")
        self.desk.audio.call("render", None, left.ctypes.data_as(FP), right.ctypes.data_as(FP), frames)
        return np.rint(np.stack((left, right), axis=1) * 32768).astype(int)

    def assert_output(self, pcm, stereo, guide=0):
        expected = np.broadcast_to(np.array(stereo) + guide, pcm.shape)
        np.testing.assert_array_equal(pcm, expected)

    def test_carrier_backing_plays_scored_pitches_and_rests_without_a_mic(self):
        d = self.desk
        # Use a different score ID from the backing asset, as on imported recordings.
        d.songs["red"].update(scoreId="red MIDI", score={
            "duration": 1, "events": [[0, [57]], [.3, []], [.5, [69]], [.8, []]]})
        d.audio.import_scores(d.songs)
        d.cells[0][0].assign("red")
        d.set_song_assignment(0, "anchor", "natural")
        d.configure()
        d.mix_controls[1].set_active_id("carrier")
        d.play.clicked()

        def assert_pitch(hz):
            pcm = self.render(4800)
            np.testing.assert_array_equal(pcm[:, 0], pcm[:, 1])
            bins = abs(np.fft.rfft(pcm[:, 0] * np.hanning(len(pcm))))
            self.assertGreater(pcm[:, 0].std(), 500)
            self.assertEqual(10 * np.argmax(bins), hz)

        assert_pitch(220)
        d.play.clicked()
        self.assert_output(self.render(256), (0, 0))
        d.play.clicked()
        d.tempo.set_value(120)
        d.seek.set_value(.4)
        self.assert_output(self.render(4800), (0, 0))
        d.seek.set_value(.52)
        assert_pitch(440)
        d.seek.set_value(.99)
        self.render(960)  # Cross the loop seam at half speed.
        assert_pitch(220)
        d.tick()
        self.assertIn("MIDI carrier · red MIDI", d.status.get_text())
        d.flush()
        self.assertEqual(settings()["strips"][0]["playback_mode"], "carrier")
        # Switching the accompaniment leaves the playhead and live voice settings intact.
        frame = d.audio.call("clock")
        bar = d.conductor_bar()
        d.mix_controls[1].set_active_id("full")
        self.assertEqual(d.audio.call("clock"), frame % round(d.duration * 48000))
        self.assertAlmostEqual(d.conductor_bar(), bar)
        self.assert_output(self.render(256), self.STEMS["red"][0])

    def test_dj_eq_kills_drums_and_midi_monitor_together(self):
        d = self.desk
        d.songs["red"]["score"] = {"duration": 1, "events": [[0, [57]]]}
        d.audio.import_scores(d.songs)
        d.cells[0][0].assign("red")
        d.mix_controls[1].set_active_id("stripped_midi")
        d.install()
        d.play.clicked()
        self.assertGreater(self.render(4800)[:, 0].std(), 500)
        for band in ("low", "mid", "high"):
            d.dj.controls["dj.eq." + band].set_value(0)
        self.render(2400)
        self.assert_output(self.render(4800), (0, 0))

    def test_stripped_plus_midi_shares_clock_and_exposes_the_playing_panes_glide(self):
        d = self.desk
        d.songs["red"]["score"] = {"duration": 1, "events": [[0, [57]], [.32, []], [.68, [69]]]}
        d.audio.import_scores(d.songs)
        d.cells[0][0].assign("red")
        d.mix_controls[1].set_active_id("stripped_midi")
        d.install()
        dial = d.vocoder_panels[0]
        self.assertEqual(d.strips[0]["voice"], TAL_VOCODER)
        self.assertIs(dial.fields[7].get_parent(), dial.glide_row)
        self.assertTrue(dial.fields[7].get_visible())
        # A dry mic still needs the separate Glide control for the monitor.
        d.voice(0, 0)
        self.assertTrue(dial.monitor_glide.get_visible())
        self.assertIs(dial.fields[7].get_parent(), dial.monitor_glide)
        dial.controls[7].set_value(0)
        self.assertEqual(d.strips[0]["vocoder"][7], 0)
        self.assertNotEqual(d.strips[1]["vocoder"][7], 0)
        d.play.clicked()
        samples = self.render(3600)
        drums = self.STEMS["red"][1]
        residual = samples-np.asarray(drums)
        np.testing.assert_array_equal(residual[:, 0], residual[:, 1])
        self.assertGreater(residual[:, 0].std(), 500)
        bins = abs(np.fft.rfft(residual[:, 0]*np.hanning(len(residual))))
        self.assertAlmostEqual(np.argmax(bins)*48000/len(residual), 220, delta=7)
        d.seek.set_value(.45)
        self.assert_output(self.render(1024), drums)
        d.tick()
        self.assertIn("Stripped + MIDI", d.status.get_text())
        d.flush()
        self.assertEqual(settings()["strips"][0]["playback_mode"], "stripped_midi")
        d.mix_controls[1].set_active_id("mute")
        self.assert_output(self.render(256), (0, 0))
        self.assertFalse(dial.monitor_glide.get_visible())

    def test_midi_hold_sustains_the_current_chord_through_repeated_beats(self):
        d = self.desk
        d.songs["red"]["score"] = {"duration": 1, "events": [
            [0, []], [.08, [57, 64]], [.14, []], [.38, [57, 64]],
            [.42, []], [.69, [74]], [.75, []]]}
        d.audio.import_scores(d.songs)
        d.cells[0][0].assign("red")
        d.mix_controls[1].set_active_id("carrier")
        d.play.clicked()
        self.render(8640)  # .18 s, inside the first gap
        self.assert_output(self.render(2400), (0, 0))

        def hold_control(lane):
            return next(w for w in d.midi_controls[lane].get_parent()
                        if isinstance(w, Gtk.CheckButton) and w.get_label() == "Hold notes")

        hold = hold_control(0)
        frame = d.audio.call("clock")
        hold.set_active(True)
        self.assertEqual(d.audio.call("clock"), frame)
        pcm = self.render(33120)[:, 0]  # .23–.92 s

        def level(samples, hz):
            t = np.arange(len(samples)) / 48000
            return abs(np.dot(samples * np.hanning(len(t)), np.exp(-2j*np.pi*hz*t))) / len(t)

        # The entire first chord sounds in each gap and across the repeated attack.
        for window in np.split(pcm[:19200], 8):
            for hz in (220, 329.63):
                self.assertGreater(level(window, hz), 100)
        final = pcm[-4800:]
        self.assertGreater(level(final, 587.33), 100)
        self.assertLess(level(final, 220), 5)
        self.assertLess(level(final, 329.63), 5)

        d.tick()  # Update the seek control to the rendered position.
        d.seek.set_value(0)
        self.assert_output(self.render(2400), (0, 0))  # Silence before the first note.
        d.seek.set_value(.8)
        self.assertGreater(level(self.render(2400)[:, 0], 587.33), 100)
        hold_control(1).set_active(True)
        hold.set_active(False)
        self.assert_output(self.render(2400), (0, 0))
        d.flush()
        self.assertEqual([s["midi_hold"] for s in settings()["strips"]], [False, True, False, False])

    def test_carrier_backing_follows_the_selected_mic_and_reports_a_missing_score(self):
        d = self.desk
        d.audio.call("note", b"red", 0, 1, 60)
        d.audio.call("score", b"red", 1, None, 0)
        d.configure()
        d.mix_controls[2].set_active_id("carrier")
        d.play.clicked()
        d.source_buttons[2].clicked()
        d.install()
        self.assert_output(self.render(12000), self.STEMS["red"][0])
        self.assertGreater(self.render(3000)[:, 0].std(), 500)
        d.tick()
        self.assertIn("MIDI carrier · red", d.status.get_text())
        d.seek.set_value(0)
        self.assertGreater(self.render(3000)[:, 0].std(), 500)
        d.mix_controls[2].set_active_id("mute")
        self.assert_output(self.render(256), (0, 0))
        d.cells[1][1].assign("blue")
        d.mix_controls[2].set_active_id("carrier")
        d.tick()
        self.assertIn("No carrier score", d.status.get_text())
        self.assert_output(self.render(256), (0, 0))

    @unittest.skipUnless((Path(__file__).resolve().parents[1]/"linux-four"/"sweet-dreams-arp.json").is_file(),
                         "requires the installed recording chart")
    def test_following_mic_vocodes_sweet_dreams_on_drop_and_rejoins_the_recording(self):
        d = self.desk
        title = "Sweet Dreams"
        songs = dict(d.songs)
        songs[title] = dict(id=title, track=title, label=title, title=title, start=0, end=0,
                            loop=False, bpm=126, beat_zero=1.0064, rows={})
        path = self.root / "sweet.wav"
        with wave.open(str(path), "wb") as wav:
            wav.setparams((2, 2, 48000, 0, "NONE", ""))
            wav.writeframes(bytes(5 * 48000 * 4))

        def listen(seconds):
            t = np.arange(round(seconds * 48000)) / 48000
            voice = (.12 * np.sin(2*np.pi*190*t)).astype("f4")
            inputs = (FP * 4)()
            inputs[1] = voice.ctypes.data_as(FP)
            left, right = np.zeros((2, len(t)), "f4")
            d.audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), len(t))
            return left

        def level(pcm, hz):
            t = np.arange(len(pcm)) / 48000
            return abs(np.dot(pcm * np.hanning(len(t)), np.exp(-2j*np.pi*hz*t))) / len(t)

        with patch("desk.catalog", return_value=songs), patch("desk.playback_files", return_value=(path, path)):
            d.reload_songs()
            d.tempo.set_value(126)
            d.voice(1, 1)
            d.audio.call("vocoder", 1, 100, 0, 5, 40)
            d.audio.call("glide", 1, 0)
            d.audio.call("live", 1, 1)
            d.cells[0][0].assign(title)
            d.set_song_assignment(0, "anchor", "natural")
            d.configure()
            d.assignment_changed(1)
            self.assertIn(title, d.cells[1][2].get_tooltip_text())
            # The scoring selection must reach the follower before the new bed installs.
            preview = listen(.69)
            self.assertGreater(level(preview[1440:8880], 65.406), .001)
            self.assertGreater(level(preview[24480:32000], 130.813), .001)
            d.install()
            d.tick()
            d.audio.call("transport", 1, 0)
            d.play.clicked()
            # The recording begins with about one second of rest, then its C2 arp.
            playing = listen(1.23)
            self.assertLess(level(playing[2400:14400], 65.406), .0001)
            self.assertGreater(level(playing[2400:14400], 190), .015)
            self.assertGreater(level(playing[51000:58000], 65.406), .001)
            d.voice(1, VOCODER_HOLD)
            self.assertGreater(level(listen(.17)[960:], 65.406), .001)

    def test_new_test_vocal_prepares_while_first_backing_is_loading(self):
        d = Desk()
        self.addCleanup(d.window.destroy)
        d.open_audio = lambda: True
        d.cells[0][0].assign("red")
        d.test.refresh()
        d.test.buttons[0].clicked()
        self.assertFalse(d.ready)
        self.assertTrue(d.test.pending[0])
        # Wait for the real guide decoder while withholding the backing launch.
        d.test.jobs[("red", "auto")][0].result(timeout=5)
        self.assertFalse(d.audio.call("playing"))
        d.install()
        d.test.refresh()
        self.assertEqual(d.test.messages[0], "Test vocal")
        self.assertTrue(d.audio.call("playing"))

    def test_red_to_blue_changes_backing_at_global_boundary_even_while_following_red(self):
        d = self.desk
        d.mix_controls[1].set_active_id("stripped")
        d.install()
        d.play.clicked()
        self.assert_output(self.render(137), self.STEMS["red"][1])
        d.source_buttons[2].clicked()
        d.install()
        # At 240 BPM the first quarter-bar ends exactly at frame 12000.
        pcm = self.render(12000 - 137 + 32)
        self.assert_output(pcm[:-32], self.STEMS["red"][1])
        self.assert_output(pcm[-32:], self.STEMS["blue"][0])
        d.tick()
        self.assertEqual(d.playing_slot, 2)
        self.assertEqual(d.backing["id"], "blue")
        self.assertEqual(d.strips[1]["anchor"], "mic:0")

    def test_rewind_after_a_pane_handoff_keeps_the_selected_backing(self):
        d = self.desk
        d.play.clicked()
        self.render(4800)
        d.source_buttons[2].clicked()
        d.install()
        self.assert_output(self.render(7200), self.STEMS["red"][0])
        self.assert_output(self.render(2400), self.STEMS["blue"][0])
        d.tick()
        self.assertEqual(d.playing_slot, 2)
        token = d.audio.call("active")

        # Replay the entire interval on both sides of the old handoff at .25 s.
        for paused in (False, True):
            if paused:
                d.play.clicked()
            d.seek.set_value(0)
            self.assertEqual(d.audio.call("clock"), 0)
            self.assertEqual(d.audio.call("active"), token)
            if paused:
                self.assertFalse(d.audio.call("playing"))
                self.assert_output(self.render(256), (0, 0))
                d.play.clicked()
            self.assert_output(self.render(14400), self.STEMS["blue"][0])
            d.tick()
            self.assertTrue(d.source_buttons[2].get_active())

    def test_rewind_while_a_pane_switch_is_queued_uses_the_selected_pane(self):
        d = self.desk
        d.play.clicked()
        self.render(4800)
        d.tick()
        d.source_buttons[2].clicked()
        d.install()
        token = d.pending["token"]
        d.seek.set_value(0)
        self.assertEqual(d.audio.call("active"), token)
        self.assertEqual(d.audio.call("clock"), 0)
        self.assert_output(self.render(14400), self.STEMS["blue"][0])
        d.tick()
        self.assertEqual(d.playing_slot, 2)

        # Switch back, then rewind after the audio callback has crossed the
        # launch boundary but before GTK's next tick acknowledges the switch.
        d.source_buttons[1].clicked()
        d.install()
        self.assert_output(self.render(10000)[-128:], self.STEMS["red"][0])
        d.seek.set_value(0)
        self.assert_output(self.render(14400), self.STEMS["red"][0])
        self.assertEqual(d.playing_slot, 1)

    def test_scrubbing_while_the_selected_backing_decodes_uses_the_last_position(self):
        d = self.desk
        d.play.clicked()
        self.render(4800)
        d.tick()
        d.source_buttons[2].clicked()
        d.seek.set_value(.5)
        self.assert_output(self.render(256), (0, 0))
        # GTK's timer must leave the thumb at the requested position.
        with patch.object(d.loading, "done", return_value=False):
            d.tick()
        self.assertEqual(d.seek.get_value(), .5)
        d.seek.set_value(0)
        d.install()
        self.assertEqual(d.audio.call("clock"), 0)
        self.assert_output(self.render(14400), self.STEMS["blue"][0])
        d.tick()
        self.assertEqual(d.playing_slot, 2)

    def fader_pixels(self, widget):
        import cairo
        width, height = widget.get_allocated_width(), widget.get_allocated_height()
        image = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
        widget.draw(cairo.Context(image))
        image.flush()
        return np.frombuffer(image.get_data(), dtype=np.uint8).reshape(height, width, 4)[..., :3] / 255

    def assert_mixer_alignment(self, desk):
        mix = desk.mic_mix
        volumes = [desk.backing_volume, *mix.volumes]
        mutes = [desk.backing_mute, *mix.mutes]
        solos = [desk.backing_solo, *mix.solos]
        for row in (volumes, mutes, solos):
            rects = [(*w.translate_coordinates(mix, 0, 0), w.get_allocated_width(),
                      w.get_allocated_height()) for w in row]
            self.assertEqual(len({(x,w) for x,_,w,_ in rects}), 1, rects)
            steps = [b[1] - a[1] for a, b in zip(rects, rects[1:])]
            self.assertGreater(min(steps), 0)
            self.assertLessEqual(max(steps) - min(steps), 1, rects)
        # GTK distributes spare pixels over the equal-height dock rows.
        tracks = [f.track() for f in volumes]
        self.assertEqual(len({t[:3] for t in tracks}), 1)
        self.assertLessEqual(max(t[3] for t in tracks) - min(t[3] for t in tracks), 1)
        self.assertEqual(mutes[0].get_allocated_width(), mutes[0].get_allocated_height())
        self.assertFalse(mutes[0].get_label())
        self.assertEqual(solos[0].get_allocated_width(), solos[0].get_allocated_height())
        self.assertTrue(all(button.get_label() == "S" for button in solos))
        self.assertFalse(any(isinstance(w, Gtk.Label) for w in volumes[0].get_parent().get_children()))
        color = self.fader_pixels(volumes[0])[2, 2]
        from audience import BACKING_BACKGROUND
        np.testing.assert_allclose(color * 255, [(BACKING_BACKGROUND >> shift) & 255 for shift in (0, 8, 16)], atol=1)

    def test_backing_strip_matches_mic_faders_at_both_window_sizes(self):
        from test_desk_playlist import pump
        desk = self.desk
        desk.window.unmaximize()
        for width, height in ((1280, 1024), (1024, 768)):
            with self.subTest(width=width, height=height):
                desk.window.resize(width, height)
                pump(.2)
                self.assertEqual(desk.window.get_size(), (width, height))
                self.assert_mixer_alignment(desk)
                mute = desk.backing_mute
                lit = self.fader_pixels(mute).mean()
                mute.clicked()
                pump()
                self.assertFalse(mute.get_label())
                self.assertLess(self.fader_pixels(mute).mean(), lit * .5)
                self.assertFalse(any(button.get_active() for button in desk.mic_mix.mutes))
                self.assert_mixer_alignment(desk)
                mute.clicked()
                solo = desk.backing_solo
                unlit = self.fader_pixels(solo).mean()
                solo.clicked()
                pump()
                self.assertEqual(solo.get_label(), "S")
                self.assertGreater(self.fader_pixels(solo).mean(), unlit * 1.5)
                self.assert_mixer_alignment(desk)
                solo.clicked()

    def test_solo_buttons_follow_ableton_exclusive_and_additive_routing(self):
        from test_desk_playlist import point, pointer, pump
        d = self.desk
        d.window.get_window().raise_()
        pump(.1)
        controls = d.midi_map.maps.controls
        solos = [controls[name].w for name in ("backing.solo", *(f"mic.{i}.solo" for i in range(1, 5)))]
        self.assertEqual(solos, [d.backing_solo, *d.mic_mix.solos])
        self.assertTrue(all(button.get_mapped() and not button.get_active() for button in solos))

        # Run backing ("red") alongside test vocals on Red (lane 0) and Blue (lane 1).
        d.cells[0][0].assign("red")
        d.install()
        for lane in (0, 1):
            button = d.mic_mix.test_buttons[lane]
            self.assertTrue(button.get_mapped())
            self.assertIsNone(button.get_label())
            button.clicked()
            self.assertTrue(d.test.buttons[lane].get_active())
        self.assertEqual(d.test.active, [True, True, False, False])
        deadline = time.monotonic() + 3
        while (d.test.pending[0] or d.test.pending[1]) and time.monotonic() < deadline:
            d.test.refresh()
            time.sleep(.002)
        backing = self.STEMS["red"][0]
        red_vocal = self.STEMS["red"][2]
        blue_vocal = self.STEMS["blue"][2]
        self.assert_output(self.render(1024)[-64:], backing, red_vocal + blue_vocal)

        # Plain click solos Backing exclusively and greys out unsoloed meters without muting them.
        d.backing_solo.clicked()
        self.assert_output(self.render(1024)[-64:], backing)
        self.assertFalse(d.backing_volume.muted)
        self.assertTrue(all(f.muted for f in d.mic_mix.volumes))
        self.assertFalse(any(m.get_active() for m in (d.backing_mute, *d.mic_mix.mutes)))

        # Clicking another Solo button without Ctrl/Shift switches solo exclusively (Ableton default).
        d.mic_mix.solos[1].clicked()
        self.assertFalse(d.backing_solo.get_active())
        self.assertTrue(d.mic_mix.solos[1].get_active())
        self.assert_output(self.render(1024)[-64:], (0, 0), blue_vocal)
        self.assertTrue(d.backing_volume.muted)
        self.assertFalse(d.mic_mix.volumes[1].muted)

        # Mic check temporarily isolates a different voice with the backing.
        d.mic_mix.solo_mic(0)
        self.assert_output(self.render(1024)[-64:], backing, red_vocal)
        d.mic_mix.solo_mic(None)
        self.assertTrue(d.mic_mix.solos[1].get_active())
        self.assert_output(self.render(1024)[-64:], (0, 0), blue_vocal)

        # Ctrl-clicking Backing adds it to the solo group; Shift-clicking Red adds Red too.
        def mod_click(widget, key):
            alloc = widget.get_allocation()
            x, y = point(widget, alloc.width // 2, alloc.height // 2)
            pointer("mousemove", x, y, "keydown", key, "click", 1, "keyup", key)

        mod_click(d.backing_solo, "Control_L")
        self.assertTrue(d.backing_solo.get_active() and d.mic_mix.solos[1].get_active())
        self.assert_output(self.render(1024)[-64:], backing, blue_vocal)

        mod_click(d.mic_mix.solos[0], "Shift_L")
        self.assertTrue(d.backing_solo.get_active() and d.mic_mix.solos[0].get_active() and d.mic_mix.solos[1].get_active())
        self.assert_output(self.render(1024)[-64:], backing, red_vocal + blue_vocal)

        # Like Ableton's Track Activator, muting a soloed channel still silences it.
        d.mic_mix.mutes[0].clicked()
        self.assert_output(self.render(1024)[-64:], backing, blue_vocal)
        self.assertTrue(d.mic_mix.volumes[0].muted)

        # Solo and mute states persist across desk restarts.
        d.flush()
        restored = Desk()
        self.addCleanup(restored.window.destroy)
        self.assertTrue(restored.backing_solo.get_active())
        self.assertTrue(restored.mic_mix.solos[0].get_active())
        self.assertTrue(restored.mic_mix.solos[1].get_active())
        self.assertFalse(restored.mic_mix.solos[2].get_active())
        self.assertTrue(restored.mic_mix.mutes[0].get_active())

        # Unsoloing everything restores each channel's individual mute state.
        for button in (d.backing_solo, d.mic_mix.solos[0], d.mic_mix.solos[1]):
            button.clicked()
        self.assertFalse(any(button.get_active() for button in solos))
        self.assert_output(self.render(1024)[-64:], backing, blue_vocal)
        self.assertTrue(d.mic_mix.mutes[0].get_active())
        d.mic_mix.mutes[0].clicked()
        self.assert_output(self.render(1024)[-64:], backing, red_vocal + blue_vocal)

    def test_backing_fader_keeps_test_vocals_and_follows_the_queued_song(self):
        d = self.desk
        controls = d.midi_map.maps.controls
        volume, mute = (controls["backing." + name].w for name in ("volume", "mute"))
        self.assertTrue(volume.get_mapped() and mute.get_mapped())
        self.assertEqual(volume.get_value(), 100)
        self.assertFalse(mute.get_active())
        d.test.buttons[1].clicked()
        deadline = time.monotonic() + 3
        while d.test.pending[1] and time.monotonic() < deadline:
            d.test.refresh()
            time.sleep(.002)
        singer = self.STEMS["blue"][2]
        self.assert_output(self.render(256), (100, 220), singer)
        volume.set_value(50)
        self.assert_output(self.render(512)[-64:], (50, 110), singer)
        mute.clicked()
        self.assertEqual(volume.get_value(), 50)
        self.assert_output(self.render(512)[-64:], (0, 0), singer)
        d.tick()
        self.assertTrue(volume.muted)
        self.assertGreater(volume.level, -60)
        d.source_buttons[2].clicked()
        d.install()
        self.assert_output(self.render(12000), (0, 0), singer)
        d.tick()
        self.assertEqual(d.playing_slot, 2)
        volume.set_value(150)
        self.assert_output(self.render(128), (0, 0), singer)
        d.flush()
        restored = Desk()
        self.addCleanup(restored.window.destroy)
        self.assertTrue(restored.backing_mute.get_active())
        self.assertEqual(restored.backing_volume.get_value(), 150)
        mute.clicked()
        self.assert_output(self.render(512)[-64:], (765, 945), singer)
        self.assertFalse(d.mute.get_active())

    def test_backing_fader_mutes_drums_and_midi_without_stopping_the_clock(self):
        d = self.desk
        d.songs["red"]["score"] = {"duration": 1, "events": [[0, [57]]]}
        d.audio.import_scores(d.songs)
        d.cells[0][0].assign("red")
        d.mix_controls[1].set_active_id("stripped_midi")
        d.install()
        d.play.clicked()
        self.assertGreater(self.render(4800)[:, 0].std(), 500)
        before = d.audio.call("clock")
        d.backing_mute.clicked()
        self.assert_output(self.render(4800)[512:], (0, 0))
        self.assertEqual(d.audio.call("clock"), before + 4800)
        d.backing_mute.clicked()
        self.assertGreater(self.render(4800)[512:, 0].std(), 500)
        self.assertEqual(d.mix_controls[1].get_active_id(), "stripped_midi")

    def test_backing_and_test_vocal_stems_can_be_muted_independently(self):
        d = self.desk
        d.test.buttons[1].clicked()
        deadline = time.monotonic() + 3
        while d.test.pending[1] and time.monotonic() < deadline:
            d.test.refresh()
            time.sleep(.002)
        self.assertEqual(d.test.messages[1], "Test vocal")
        self.assert_output(self.render(128), self.STEMS["red"][0], self.STEMS["blue"][2])
        d.mix_controls[2].set_active_id("mute")
        self.assert_output(self.render(64), self.STEMS["red"][0], self.STEMS["blue"][2])
        d.mix_controls[2].set_active_id("stripped")
        d.source_buttons[2].clicked()
        d.install()
        self.render(12000)
        d.tick()
        self.assert_output(self.render(64), self.STEMS["blue"][1], self.STEMS["blue"][2])
        d.mix_controls[2].set_active_id("mute")
        self.assert_output(self.render(64), (0, 0), self.STEMS["blue"][2])
        d.test.buttons[1].clicked()
        self.assert_output(self.render(64), (0, 0))
        d.mix_controls[2].set_active_id("stripped")
        self.assert_output(self.render(64), self.STEMS["blue"][1])

    def test_test_level_trims_only_the_selected_recording_and_leaves_the_live_mic_alone(self):
        d = self.desk
        d.songs["red"]["rows"] = {"lead": [(["Ready"], [[0, 1000]])]}
        d.cells[1][0].assign("red")
        d.test.refresh()
        d.test.all_button.clicked()
        deadline = time.monotonic() + 5
        while any(d.test.pending) and time.monotonic() < deadline:
            d.test.refresh()
            time.sleep(.002)
        self.assertEqual(d.test.messages[:2], ["Test vocal"] * 2)
        bed, _, guide = self.STEMS["red"]
        self.assert_output(self.render(2400), bed, 2*guide)
        pos = d.audio.call("clock")
        d.test.levels[1].set_value(25)
        self.assertEqual(d.audio.call("clock"), pos)
        self.render(1200)  # Allow the fader ramp to settle.
        self.assert_output(self.render(2400), bed, guide + guide//4)
        d.mic_mix.volumes[1].set_value(200)
        self.render(1200)
        self.assert_output(self.render(2400), bed, guide + guide//2)
        # A mic with a low ceiling should still respond to the test dial.
        # Applying the trim before the limiter produces almost no change.
        d.audio.call("mic_dynamics", 1, -80, -36)
        self.render(1200)
        ceiling = 32768 * 10**(-36/20)
        self.assert_output(self.render(2400), bed, guide + round(ceiling / 4))
        d.audio.call("mic_dynamics", 1, -80, 0)
        d.test.buttons[1].clicked()
        d.audio.call("live", 1, 1)
        signal = np.full(4800, guide/32768, dtype="f4")
        left, right = np.zeros((2, len(signal)), "f4")
        inputs = (FP*4)()
        inputs[1] = signal.ctypes.data_as(FP)
        d.audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), len(signal))
        self.assert_output(np.rint(np.stack((left,right), axis=1)[-2400:] * 32768), bed, 3*guide)
        d.flush()
        self.assertEqual([s["test_level"] for s in settings()["strips"]], [100,25,100,100])
        self.assertEqual(d.mic_mix.volumes[1].get_value(), 200)

    def test_switch_vocal_source_while_two_mics_rehearse_the_same_song(self):
        d = self.desk
        song = d.songs["red"]
        song["rows"] = {"lead": [(["Ready"], [[0, 1000]])]}
        d.cells[1][0].assign("red")
        lead, other = d.test.sources[:2]
        for lane in (1, 2):
            d.midi_map.maps.controls[f"mic.{lane}.setup"].w.clicked()
        self.assertTrue(lead.get_mapped())
        self.assertEqual(other.get_active_id(), "auto")

        def ready():
            deadline = time.monotonic() + 5
            while any(d.test.pending) and time.monotonic() < deadline:
                d.test.refresh()
                time.sleep(.002)
            self.assertEqual(d.test.messages[:2], ["Test vocal"] * 2)

        lead.set_active_id("extracted")
        d.test.buttons[0].clicked()
        d.test.buttons[1].clicked()
        ready()
        bed, _, guide = self.STEMS["red"]
        self.assert_output(self.render(4800), bed, 2 * guide)
        d.mix_controls[1].set_active_id("mute")
        self.assert_output(self.render(64), (0, 0), 2 * guide)
        at = d.audio.call("clock")
        with patch.dict("os.environ", KARAOKE_TTS_MODEL_DIR=str(self.root)):
            lead.set_active_id("computer")
            ready()
        self.assertTrue(d.audio.call("playing"))
        self.assertEqual(d.audio.call("clock"), at)
        self.assertEqual(other.get_active_id(), "auto")
        # The second mic still supplies its guide. The first now sings an
        # audible, time-varying waveform through both stereo channels.
        voice = self.render(20000) - guide
        self.assertGreater(voice[:, 0].std(), 500)
        np.testing.assert_allclose(voice[:, 0], voice[:, 1], rtol=0, atol=1)
        d.flush()
        self.assertEqual([s["test_source"] for s in settings()["strips"]], ["computer", "auto", "auto", "auto"])
        lead.set_active_id("extracted")
        ready()
        self.render(96000)  # Let the room limiter release after the louder computer voice.
        self.assert_output(self.render(1000), (0, 0), 2 * guide)
        d.mix_controls[1].set_active_id("full")
        self.assert_output(self.render(1000), bed, 2 * guide)

    def test_nested_follow_and_leader_reassignment_do_not_replace_selected_backing(self):
        d = self.desk
        d.cells[2][0].assign("green")
        self.follow(2, 1)
        d.source_buttons[3].clicked()
        d.install()
        d.play.clicked()
        self.assert_output(self.render(64), self.STEMS["green"][0])
        d.cells[0][1].assign("blue")
        d.install()
        self.assert_output(self.render(14000), self.STEMS["green"][0])
        self.assertEqual(d.test.song_key(2), "green")
        # A directly assigned Hear song still supplies the backing on that pane.
        d.cells[2][1].assign("red")
        d.install()
        self.render(12000)
        d.tick()
        self.assert_output(self.render(64), self.STEMS["red"][0])
        self.assertEqual(d.test.song_key(2), "green")

    def test_empty_following_slot_supplies_no_backing_and_reselecting_recovers(self):
        d = self.desk
        self.follow(3, 1)
        d.play.clicked()
        d.source_buttons[4].clicked()
        d.install()
        self.assert_output(self.render(64), (0, 0))
        self.assertTrue(d.audio.call("playing"))
        d.source_buttons[1].clicked()
        d.install()
        self.assert_output(self.render(64), self.STEMS["red"][0])

    def test_selecting_new_backing_from_silence_never_previews_the_last_song(self):
        d = self.desk
        d.play.clicked()
        d.source_buttons[4].clicked()
        self.assert_output(self.render(500), (0, 0))
        d.source_buttons[2].clicked()
        d.install()
        pcm = self.render(12000 - 500 + 64)
        self.assert_output(pcm[:-64], (0, 0))
        self.assert_output(pcm[-64:], self.STEMS["blue"][0])

    def test_replacing_queued_blue_with_green_never_leaks_blue(self):
        d = self.desk
        d.cells[2][0].assign("green")
        d.play.clicked()
        d.source_buttons[2].clicked()
        d.install()
        self.assert_output(self.render(500), self.STEMS["red"][0])
        d.source_buttons[3].clicked()
        d.install()
        pcm = self.render(12000 - 500 + 64)
        self.assert_output(pcm[:-64], self.STEMS["red"][0])
        self.assert_output(pcm[-64:], self.STEMS["green"][0])

    def test_failed_blue_backing_cannot_play_red_under_the_blue_indicator(self):
        d = self.desk
        path = self.root / "blue-full.wav"
        original = path.read_bytes()
        d.play.clicked()
        path.unlink()
        d.source_buttons[2].clicked()
        for failure in ("missing", "corrupt"):
            with self.subTest(failure=failure):
                if failure == "corrupt":
                    path.write_bytes(b"invalid recording")
                    d.select_source()
                    d.install()
                d.tick()
                self.assertIn("without backing", d.status.get_text())
                self.assertTrue(d.source_buttons[2].get_active())
                self.assert_output(self.render(128), (0, 0))
        path.write_bytes(original)
        d.select_source()
        d.install()
        self.render(12000)
        d.tick()
        self.assert_output(self.render(64), self.STEMS["blue"][0])
