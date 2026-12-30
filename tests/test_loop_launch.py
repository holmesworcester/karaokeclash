"""Drive loop launches from two mic panes through the real desk mixer."""
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from audio import D, FP, SP
from clip_clock import ClipClock
from desk import Desk
from desk_audio import DeskAudio
from panes import assign, play_from, play_mix
from routing import SongLibrary


class LoopLaunch(unittest.TestCase):
    def test_pane_and_room_moves_shift_the_rendered_tracks_on_the_launch_grid(self):
        rate, frames = 48000, 19200  # One bar at 600 BPM.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            songs = {}
            for key, bars in (("Backing", 8), ("Singer", 4)):
                songs[key] = dict(id=key, track=key, title=key, label=key, bpm=600,
                                  start=0, end=bars * frames / rate, loop=True,
                                  loopBar=4, mainBars=2, rows={})
                marker = np.repeat(np.arange(1, bars + 1, dtype="i2") * 100, frames)
                with wave.open(str(root / (key + ".wav")), "wb") as wav:
                    wav.setparams((2, 2, rate, 0, "NONE", ""))
                    wav.writeframes(np.column_stack((np.zeros_like(marker), marker)).tobytes())
            def files(song):
                return (root / (song["id"] + ".wav"),) * 2

            with patch("desk.catalog", return_value=songs), patch("desk.STATE", root / "state"), \
                    patch("desk.playback_files", side_effect=files), patch.object(DeskAudio, "resources"):
                desk = Desk()
                self.addCleanup(desk.window.destroy)
                desk.mic_mix.studio.set_active(True)  # Exact levels in, exact levels out.
                desk.open_audio = lambda: True
                desk.tempo.set_value(600)
                desk.quantization = ".5"
                assign(desk, 0, "Backing")
                desk.install()
                assign(desk, 1, "Singer")
                # The right channel carries bar markers from the backing. The
                # second pane's rehearsal vocal has separate markers in both ears.
                vocal = np.repeat(np.arange(1, 5, dtype="i2") * 1000, frames)
                desk.test.dry_sources["Singer"] = vocal
                desk.strips[1]["compressor"] = False
                # Read the transport's sample boundary directly from the dry bar markers.
                desk.vocal_modes[1].set_active_id("off")
                desk.test.buttons[1].clicked()
                self.assertTrue(desk.audio.call("playing"))

                def render(count):
                    left, right = np.zeros((2, count), dtype="f4")
                    desk.audio.call("render", None, left.ctypes.data_as(FP), right.ctypes.data_as(FP), count)
                    return np.rint(np.stack((right - left, left)) * 32768).astype(int)

                def positions():
                    result = []
                    for pane in (0, 1):
                        region, elapsed, _ = desk.pane_transport(pane)
                        local = elapsed % (region["end"] - region["start"])
                        result.append((region["start"] + local) * rate / frames)
                    return result

                rendered = 100
                render(rendered)
                def cross(edge, before, after, bars):
                    nonlocal rendered
                    end = round(edge * frames) + 1
                    pcm = render(end - rendered)
                    rendered = end
                    np.testing.assert_array_equal(pcm[:, -2], before)
                    np.testing.assert_array_equal(pcm[:, -1], after)
                    desk.tick()
                    np.testing.assert_allclose(positions(), np.array(bars) + 1 / frames, atol=1e-6)

                # Neither pane has moved since assignment.
                desk.skip_bar(1, 1)
                cross(.5, (100, 1000), (200, 1000), (1.5, .5))
                # A third pane with the same recording joins at the current
                # position, then keeps its own offset through mixed moves.
                assign(desk, 2, "Backing")
                desk.skip_bar(3, 1)
                desk.skip_bar(2, -1)
                cross(1, (200, 1000), (300, 1000), (2, 0))
                self.assertAlmostEqual(desk.pane_transport(2)[1] * rate / frames, 3 + 1 / frames)
                desk.queue_moves(range(1, 5), 1)
                desk.skip_bar(3, -1)
                cross(1.5, (300, 1000), (400, 2000), (3.5, 1.5))
                self.assertAlmostEqual(desk.pane_transport(2)[1] * rate / frames, 3.5 + 1 / frames)
                desk.queue_moves(range(1, 5), -1)
                cross(2, (400, 2000), (400, 2000), (3, 1))

                desk.choose_loop(1, "main")
                cross(2.5, (400, 2000), (500, 2000), (4.5, 1.5))
                desk.play.clicked()
                for expected in ((5.5, .5), (4.5, 3.5)):
                    desk.queue_moves(range(1, 5), -1)
                    np.testing.assert_allclose(positions(), np.array(expected) + 1 / frames, atol=1e-6)
                self.assertFalse(desk.audio.call("playing"))
                desk.play.clicked()
                np.testing.assert_array_equal(render(1)[:, 0], (500, 4000))

    def test_constant_headache_sections_from_a_seen_and_a_heard_song(self):
        title = "Constant Headache"
        chorus = title + " - Chant"
        duration = 16 * 60 / 126
        full_duration = 184.306
        guitar = dict(id=title, title=title, label=title + " · Guitar", part="Guitar",
                      track=title, start=0, end=0, loop=False, bpm=98.5, beat_zero=6.122,
                      rows={}, cue=["Instrumental"])
        chant = dict(guitar, id=chorus, label=title + " · Chorus", part="Chorus", track=chorus,
                     bpm=126, beat_zero=0, loop=True, end=duration, rows={"lead": [
                         (["But", "I'm", "a", "constant", "headache"], [(223, 505), (581, 751),
                          (751, 816), (891, 1573), (1644, 2322)]),
                         (["They"], [(3990, 4230)])]})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def files(song):
                bed = root / (song["id"] + ".wav")
                return bed, bed

            for song, seconds, rate in ((guitar, full_duration, 8000), (chant, duration, 48000)):
                with wave.open(str(files(song)[0]), "wb") as stream:
                    stream.setparams((1, 2, rate, 0, "NONE", ""))
                    stream.writeframes(bytes(round(seconds * rate) * 2))
            with patch("desk.catalog", return_value={title: guitar, chorus: chant}), \
                    patch("desk.STATE", root / "state"), patch("desk.playback_files", side_effect=files), \
                    patch.object(DeskAudio, "resources"):
                desk = Desk()
                try:
                    desk.library.search.set_text(title)
                    matches = [row for row in desk.library.items.values() if row.get_child_visible()]
                    self.assertEqual([row.get_accessible().get_name() for row in matches], [title])
                    # Exercise See on the first mic and Hear alone on the second.
                    for slot, field in ((1, "lyrics"), (2, "anchor")):
                        assign(desk, slot - 1, title, field)
                        play_from(desk, slot)
                        desk.install()
                        for mode, source in (("teaser", chorus), ("main", chorus), ("full", title)):
                            with self.subTest(slot=slot, mode=mode):
                                desk.choose_loop(slot, mode)
                                desk.install()
                                self.assertEqual(desk.selected_mix[:2], (title, mode))
                                self.assertEqual(desk.source_key(slot), title)
                                self.assertEqual(desk.test.song_key(slot - 1), source)
                                self.assertAlmostEqual(desk.duration, full_duration if mode == "full" else duration, places=4)
                                if mode == "teaser":
                                    self.assertEqual(desk.backing["vocal_window"], (0, 3.990))
                                else:
                                    self.assertNotIn("vocal_window", desk.backing)
                        pane = desk.stage.panes[slot - 1]
                        sheet = pane.song_for(desk.backing, None, desk.source_key(slot))
                        self.assertEqual(len(sheet["rows"]["lead"]), 20)
                        self.assertNotIn("Instrumental", sheet["cue"])
                        # Word sweeps on the matched guide, including the first
                        # and final chorus releases and the long instrumental outro.
                        for at, word in [(27.5, "hear"), (47.1, "constant"), (67.5, "mine"),
                                         (72., None), (86.35, "you"), (146.5, "mine"), (170., None)]:
                            desk.seek.set_value(at)
                            backing, pos, _ = desk.pane_transport(slot - 1)
                            lines, _ = pane.lines_at(sheet, backing, pos, None, lead_ms=0)
                            swept = [w for _, _, words, spans, ms in lines
                                     for w, (a, b) in zip(words, spans) if a <= ms < b]
                            self.assertEqual(swept, [word] if word else [], (slot, at))
                finally:
                    desk.window.destroy()

    def test_inactive_mic_rewinds_inside_loop_on_shared_half_bar(self):
        audio = DeskAudio()
        self.addCleanup(audio.close)
        region = dict(track="bed", start=0, end=1.6, bpm=600)
        master = ClipClock(region)
        silence = np.zeros(76800 * 2, dtype="i2")
        self.assertTrue(audio.prepare_track(silence, None, region))
        audio.call("stage_clock", *audio.clock_args(master))
        audio.call("launch_at", -1, 0)
        source = dict(region, track="mic", end=.8)
        # Rewinding from halfway through bar one wraps into bar two.
        audio.call("pane_clock", 1, .5, *audio.clock_args(ClipClock(source), "mic"),
                   *audio.clock_args(ClipClock(source, 1), "mic"))
        vocal = np.repeat(np.array([1000, -1000], dtype="i2"), 19200)
        spec = (D * 12)(*([0, .8, 600, 0, 0, 1] * 2))
        audio.call("test_source", 1, vocal.ctypes.data_as(SP), len(vocal),
                   True, spec, None, 0, None, 0)
        audio.call("test_lanes", 1 << 1)
        audio.call("live", 1, 1)
        audio.call("transport", 0, 1)
        left, right = np.zeros((2, 9601), dtype="f4")
        audio.call("render", None, left.ctypes.data_as(FP), right.ctypes.data_as(FP), len(left))
        self.assertGreater(left[-2], 0)
        self.assertLess(left[-1], 0)

    def test_launch_on_outgoing_grid_with_replacement_and_named_cuts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sample_rate = 48000
            bar = .4
            frames = int(bar * sample_rate)
            data = np.repeat(np.arange(24, dtype="i2") * 50 + 100, frames)
            paths = [root / "full.wav", root / "stripped.wav"]
            for path, gain in zip(paths, (1, 2)):
                with wave.open(str(path), "wb") as stream:
                    stream.setparams((2, 2, sample_rate, 0, "NONE", ""))
                    stream.writeframes(np.repeat(data * gain, 2).tobytes())

            song = dict(id="A", title="A", label="A", track="A", bpm=600, beat_zero=0,
                        key="C major", start=0, end=0, loop=False, loopBar=6,
                        teaserVoiceBar=1, rows={"lead": [[["Here"], [[2850, 3050]]]]},
                        loops=[dict(id="bridge", label="Bridge", firstBar=20, bars=2)])
            with patch("desk.catalog", return_value={"A": song}), patch("desk.STATE", root / "state"), \
                    patch("desk.playback_files", return_value=paths), patch.object(DeskAudio, "resources"):
                desk = Desk()
                self.addCleanup(desk.window.destroy)
                desk.mic_mix.studio.set_active(True)  # Exact levels in, exact levels out.
                desk.tempo.set_value(song["bpm"])
                desk.open_audio = lambda: True
                self.assertIsInstance(desk.library, SongLibrary)
                desk.play.clicked()
                self.assertTrue(desk.audio.call("playing"))
                desk.play.clicked()
                self.assertFalse(desk.audio.call("playing"))
                assign(desk, 2, "A")
                desk.install()
                self.assertEqual(desk.shown_source, (3, "A"))
                self.assertEqual(desk.section_menu("A"), [("full", "Full song")])

                def render(n):
                    left, right = np.zeros((2, n), dtype="f4")
                    desk.audio.call("render", None, left.ctypes.data_as(FP),
                                    right.ctypes.data_as(FP), n)
                    np.testing.assert_array_equal(left, right)
                    return np.round(left * 32768).astype(int)

                # Enter the sparse teaser, then replace a queued Main with Bridge.
                desk.choose_loop(3, "teaser")
                self.assertAlmostEqual(desk.duration, 4*bar)
                lo, hi = desk.backing["vocal_window"]
                self.assertLess(lo, 2.850)
                self.assertGreater(hi, 3.050)
                self.assertGreater(desk.backing["end"] - hi, bar)
                desk.play.clicked()
                render(3*frames + 400)
                desk.choose_loop(3, "main")
                self.assertEqual(desk.selected_mix[1], "teaser")
                self.assertAlmostEqual(desk.pending["boundary"], 4*bar)
                desk.choose_loop(3, "bridge")
                desk.tick()
                self.assertEqual(desk.pending["target"][1], "bridge")
                remaining = frames - 400
                actual = render(remaining + 500)
                np.testing.assert_array_equal(actual[:remaining], 100 + 9*50)
                np.testing.assert_array_equal(actual[remaining:], 100 + 20*50)
                desk.sync_launch()
                self.assertEqual(desk.selected_mix[1], "bridge")
                self.assertAlmostEqual(desk.elapsed(), 500 / sample_rate)

                # Assigning another mic source preserves Mic 3's loop choice.
                assign(desk, 0, "A")
                desk.quantization = ".25"
                play_from(desk, 1)
                self.assertEqual(desk.pending["target"][1], "full")
                self.assertAlmostEqual(desk.pending["boundary"], bar / 4)
                self.assertIsNone(desk.pane_transport(2)[2])
                # Mic 1's Full loop is already at room bar four when it
                # takes over the backing from Mic 3's Bridge.
                self.assertEqual(render(int(frames / 4))[-1], 100 + 4*50)
                desk.sync_launch()
                self.assertEqual(desk.selected_mix[1], "full")
                play_from(desk, 3)
                self.assertEqual(desk.pending["target"][1], "bridge")
                desk.choose_loop(3, "full")
                self.assertIsNone(desk.pending)
                self.assertEqual(desk.selected_mix[1], "full")

                # A mix change keeps the clock and the same region.
                pos = desk.elapsed()
                play_mix(desk, 3, "stripped")
                desk.install()
                self.assertAlmostEqual(desk.elapsed(), pos)
                np.testing.assert_array_equal(render(10), 200 + 4*100)
                # Both panes move on the same fractional grid.
                # The sample before that edge is still in the outgoing bar.
                desk.quantization = ".5"
                desk.seek.set_value(.04)
                desk.tick()
                playing = desk.conductor_bar()
                edge = desk.master_clock.next_edge(desk.elapsed(), ".5")
                until = round((edge - desk.elapsed()) * sample_rate)
                desk.skip_bar(3, 1)
                desk.skip_bar(1, 1)
                self.assertAlmostEqual(desk.pending["boundary"], edge)
                self.assertAlmostEqual(desk.actions[1][3], desk.actions[3][3])
                before = int(edge / bar + 1e-6)
                actual = render(until + 1)
                self.assertEqual(actual[-2], 200 + int((edge - 1/sample_rate) / bar)*100)
                self.assertEqual(actual[-1], 200 + ((before + 1) % 24)*100)
                desk.tick()
                self.assertNotIn(1, desk.actions)
                self.assertAlmostEqual(desk.conductor_bar(), playing + (until+1)/frames, places=5)
                inactive = desk.slot_clocks[1][2]
                self.assertAlmostEqual(inactive.bar(inactive.seconds(desk.conductor_bar())),
                                       desk.conductor_bar())
                # Opposite moves before the edge cancel without rewinding the grid.
                desk.skip_bar(3, 1)
                desk.skip_bar(3, -1)
                self.assertIsNone(desk.pending)
                self.assertNotIn(3, desk.actions)
                # A pane without a song has no backing to offer, so the one
                # already playing carries on in time.
                play_from(desk, 2)
                self.assertEqual(desk.shown_source, (3, "A"))
                pos = desk.elapsed()
                self.assertTrue(desk.audio.call("playing"))
                self.assertGreater(render(960).min(), 0)
                self.assertAlmostEqual(desk.elapsed(), pos + .02)
                desk.tick()
                desk.play.clicked()
                desk.play.clicked()
                self.assertTrue(desk.audio.call("playing"))
                play_from(desk, 3)
                self.assertGreater(render(1)[0], 0)
                desk.close()
