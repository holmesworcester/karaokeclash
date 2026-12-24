"""GTK input, audience rendering and native stereo output, on an isolated X display."""
import ctypes
import os
from contextlib import ExitStack
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
import wave
from unittest.mock import patch

import cairo
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from desk import Desk, Gdk, GLib, Gtk
from desk_audio import DeskAudio
from audio import FP, decode
from clip_clock import grid_position
from playback import playback_files


def pump(seconds=.025):
    until = time.monotonic() + seconds
    while True:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if time.monotonic() >= until:
            return
        time.sleep(.003)


def render(desk, frames):
    left, right = np.zeros((2, frames), dtype="f4")
    desk.audio.call("render", None, left.ctypes.data_as(FP), right.ctypes.data_as(FP), frames)
    return np.stack((left, right))


def point(widget, x, y):
    top = widget.get_toplevel()
    tx, ty = widget.translate_coordinates(top, x, y)
    _, ox, oy = top.get_window().get_origin()
    return tx + ox, ty + oy


def pointer(*args):
    with subprocess.Popen(["xdotool", *map(str, args)]) as proc:
        while proc.poll() is None:
            pump(.005)
        if proc.returncode:
            raise subprocess.CalledProcessError(proc.returncode, proc.args)
    pump()


def drag(start, end):
    pointer("mousemove", *start, "mousedown", 1)
    for n in range(1, 9):
        pointer("mousemove", *(round(a + (b-a)*n/8) for a, b in zip(start, end)))
    pointer("mouseup", 1)


def tap(widget, serial, held=0):
    # Xvfb has no touchscreen. Feed paired GDK touch events through GTK's
    # normal event dispatcher; each contact has its own opaque sequence token.
    window = widget.get_window()
    device = window.get_display().get_default_seat().get_pointer()
    offset = next(f.get_offset() for f in Gdk.EventTouch.__info__.get_fields() if f.get_name() == "sequence")
    _, ox, oy = window.get_origin()
    for kind in (Gdk.EventType.TOUCH_BEGIN, Gdk.EventType.TOUCH_END):
        event = Gdk.Event.new(kind)
        event.touch.window = window
        event.touch.x = event.touch.y = 8
        event.touch.x_root, event.touch.y_root = ox + 8, oy + 8
        event.touch.time = int(time.monotonic()*1000) % 2**32
        event.touch.emulating_pointer = True
        event.set_device(device)
        event.set_source_device(device)
        ctypes.c_void_p.from_address(hash(event) + offset).value = serial
        Gtk.main_do_event(event)
        pump(held if kind == Gdk.EventType.TOUCH_BEGIN and held else .01)


class PlaylistDesk(unittest.TestCase):
    def setUp(self):
        # Window destruction flushes session data. Catch writes outside a
        # test's own state patch, even when run directly without the launcher.
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        guard = folder / "outside-session.json"
        self.enterContext(patch("desk.STATE", guard))
        self.addCleanup(lambda: self.assertFalse(guard.exists(), "Leaked a test session on close"))

    def fader_pixels(self, fader):
        width, height = fader.get_allocated_width(), fader.get_allocated_height()
        image = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
        fader.draw(cairo.Context(image))
        image.flush()
        return np.frombuffer(image.get_data(), dtype=np.uint8).reshape(height, width, 4)[..., 2::-1] / 255

    def test_fader_tracks_meter_each_input_under_the_volume_handle(self):
        from mic_fader import FLOOR, ZONES

        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("desk.STATE", Path(directory) / "session.json"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.windows = self.enterContext(ExitStack())
        desk = self.desk()
        faders = desk.mic_mix.volumes
        for lane in range(3):
            desk.audio.call("live", lane, 1)
        # The fourth mic hears a loud singer with Live off.
        levels, shown = (-50, -20, -1, -6), (-50, -20, -1, FLOOR)
        frames = 4800
        tone = np.sin(2 * np.pi * 480 * np.arange(frames) / 48000)
        signals = np.array([10**(level / 20) * tone for level in levels], "f4")

        def feed(signals):
            inputs = (FP * 4)(*(lane.ctypes.data_as(FP) for lane in signals))
            left, right = np.zeros((2, frames), "f4")
            desk.audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), frames)
            desk.tick()

        for volume in (0, 100, 200):
            for fader in faders:
                fader.set_value(volume)
            pump()
            feed(signals)
            for fader, level in zip(faders, shown):
                with self.subTest(fader=fader.get_name(), volume=volume):
                    self.assertAlmostEqual(fader.level, level, delta=.1)
                    pixels = self.fader_pixels(fader)
                    np.testing.assert_allclose(pixels[1, 1], fader.color, atol=.01)
                    x, top, width, height = fader.track()
                    # The track's edge column is covered only by the handle.
                    # At either end the handle sits partly beyond the track.
                    column = pixels[top:top + height, x + 1]
                    white = column.min(axis=1) > .9
                    handle = np.flatnonzero(white)
                    self.assertTrue(2 <= len(handle) <= 8, handle)
                    self.assertAlmostEqual(handle.mean() / height, 1 - volume / 200, delta=.06)
                    clear = np.ones(height, bool)
                    clear[max(0, handle[0] - 2):handle[-1] + 3] = False
                    y = np.arange(height) + .5
                    lit = y > height * level / FLOOR
                    edge = abs(y - height * level / FLOOR) < 3
                    np.testing.assert_array_equal((column.max(axis=1) > .5)[clear & ~edge], lit[clear & ~edge])
                    if level > FLOOR:
                        color = [color for start, color in ZONES if start <= level][-1]
                        peak = np.flatnonzero(lit & clear)[0]
                        if peak < height * level / FLOOR + 3:
                            np.testing.assert_allclose(column[peak + 1], color, atol=.01)
        # A pause drops the bar while its peak line stays, then the line follows.
        for _ in range(200):
            feed(np.zeros_like(signals))
        self.assertEqual(faders[1].level, FLOOR)
        self.assertAlmostEqual(faders[1].held, -20, delta=.1)
        faders[1].show_level(0, faders[1].held_at + 2)
        self.assertEqual(faders[1].held, FLOOR)

    def test_lead_selector_changes_the_rendered_harmony_while_the_fader_meters_input(self):
        from clip_clock import ClipClock
        from test_backing_harmonies import RATE, hz, vowel

        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("desk.STATE", Path(directory) / "session.json"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.windows = self.enterContext(ExitStack())
        desk = self.desk()
        desk.mic_setup.present()
        desk.rack_picker.set_active(3)
        lead = desk.midi_map.maps.controls["mic.4.vocal_mode"].w
        self.assertTrue(lead.get_mapped())
        self.assertEqual(lead.get_active_id(), "autoharmony")
        mic = vowel(np.full(RATE, 60.0))
        clip = dict(start=0., end=1., bpm=120, track="recording", key="C major",
                    backingHarmonyMs=[[0, 1000, [4]]])
        gold = 3
        inputs = (FP * 4)()
        inputs[gold] = mic.ctypes.data_as(FP)
        levels = {}
        for mode in ("autoharmony", "autotune", "off"):
            lead.set_active_id(mode)
            self.assertEqual(desk.vocal_modes[gold].get_active_id(), mode)
            desk.audio.prepare_track(np.zeros(2 * RATE, "i2"), None, clip)
            desk.audio.call("stage_clock", *desk.audio.clock_args(ClipClock(clip)))
            desk.audio.call("launch_at", -1, 0)
            desk.audio.call("transport", 0, 1)
            desk.audio.call("live", gold, 1)
            left, right = np.zeros((2, RATE), "f4")
            desk.audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), RATE)
            desk.tick()
            self.assertAlmostEqual(desk.mic_mix.volumes[gold].level, 20*np.log10(abs(mic).max()), delta=.2)
            # Measure the extracted major third apart from the lead and its overtones.
            settled = (left + right)[RATE // 2:] * np.hanning(RATE // 2)
            freq = np.fft.rfftfreq(len(settled), 1/RATE)
            spectrum = abs(np.fft.rfft(settled))
            self.assertGreater(spectrum[abs(freq - hz(60)) < 4].max(), 5.)
            levels[mode] = spectrum[abs(freq - hz(64)) < 4].max()
        self.assertGreater(levels["autoharmony"], 5.)
        self.assertLess(max(levels["off"], levels["autotune"]), levels["autoharmony"] * .02)

    def assert_mixer_alignment(self, desk):
        mix = desk.mic_mix
        volumes = [desk.backing_volume, *mix.volumes]
        mutes = [desk.backing_mute, *mix.mutes]
        for row in (volumes, mutes):
            rects = [(*w.translate_coordinates(mix, 0, 0), w.get_allocated_width(),
                      w.get_allocated_height()) for w in row]
            self.assertEqual(len({r[1:] for r in rects}), 1, rects)
            self.assertEqual(len({b[0] - a[0] for a, b in zip(rects, rects[1:])}), 1, rects)
            self.assertLess(rects[0][0], rects[1][0])
        self.assertTrue(all(f.track() == volumes[0].track() for f in volumes))
        self.assertEqual(mutes[0].get_allocated_width(), mutes[0].get_allocated_height())
        self.assertFalse(mutes[0].get_label())
        self.assertFalse(any(isinstance(w, Gtk.Label) for w in volumes[0].get_parent().get_children()))
        color = self.fader_pixels(volumes[0])[2, 2]
        self.assertLess(np.ptp(color), .01)
        self.assertTrue(.3 < color.mean() < .8)

    def test_default_knobs_fit_under_playlist_as_window_resizes(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("desk.STATE", Path(directory) / "session.json"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.windows = self.enterContext(ExitStack())
        desk = self.desk()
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
                browser = desk.mic_mix.get_parent()
                self.assertLess(browser.get_allocated_height(), height * .39)
                faces = desk.version_rack.visible_dials
                for prefix in ("mic.4.", "mic.backing."):
                    row = [w for key, w in faces.items() if key.startswith(prefix)]
                    points = [w.translate_coordinates(desk.window, 0, 0) for w in row]
                    self.assertEqual(len(row), 7)
                    self.assertEqual(len({y for _,y in points}), 1)
                    for (x,y), dial in zip(points, row):
                        self.assertGreaterEqual(y, browser.translate_coordinates(desk.window, 0, 0)[1]
                                                + browser.get_allocated_height())
                        self.assertLessEqual(y + dial.get_allocated_height(), height)
                        self.assertLessEqual(x + dial.get_allocated_width(), width)
                    self.assertEqual(sorted(set(x for x,_ in points)), [x for x,_ in points])

    def desk(self):
        desk = Desk()
        self.windows.callback(desk.window.destroy)
        # Exercise the production mixer in-process, disconnected from JACK.
        desk.open_audio = lambda: True
        desk.jobs.poll()
        desk.show_stage()
        desk.window.get_window().raise_()
        pump()
        return desk

    def result(self, desk, key, query):
        desk.library.search.set_text(query)
        pump()
        row = desk.library.items[key]
        self.assertTrue(row.get_child_visible())
        rect = row.get_allocation()
        desk.library.scroll.get_vadjustment().clamp_page(rect.y, rect.y + rect.height)
        pump()
        return row.get_child()

    def order(self, desk):
        return [row["song"] for row in desk.playlist.entries]

    def queue_actions(self, desk, a, b, c):
        q = desk.playlist
        for key in ("enqueue", "play_next", "insert", "up", "down", "remove", "clear", "save", "load"):
            control = q.controls[key]
            self.assertIs(desk.midi_map.maps.controls["playlist." + key].w, control)
            self.assertFalse(control.get_mapped(), key)
        names = [desk.songs[key]["title"] for key in (a, b, c)]
        first = self.result(desk, a, names[0])
        tap(first, 1001)
        self.assertEqual(desk.library.selected_key(), a)
        self.assertEqual(self.order(desk), [])
        tap(first, 1002)
        self.assertEqual(self.order(desk), [a])
        third = self.result(desk, c, names[2])
        pointer("mousemove", *point(third, 12, 12), "click", "--repeat", 2, "--delay", 80, 1)
        self.assertEqual(self.order(desk), [a, c])
        self.assertIsNone(q.current)
        self.assertFalse(desk.audio.call("playing"))
        self.assertTrue(all(s["lyrics"] is None for s in desk.strips))
        desk.play.clicked()
        desk.install()
        self.assertTrue(desk.audio.call("playing"))
        self.assertEqual(q.current["song"], a)
        self.assertTrue(desk.stage.get_mapped())
        first_id = q.current["id"]
        second = self.result(desk, b, names[1])
        def row_point(i, bottom=False):
            path = Gtk.TreePath.new_from_indices([i])
            rect = q.rows.get_background_area(path, q.rows.get_column(0))
            xy = q.rows.convert_bin_window_to_widget_coords(12, rect.y + (rect.height-2 if bottom else 2))
            return point(q.rows, *xy)
        drag(point(second, 12, 12), row_point(1))
        self.assertEqual(self.order(desk), [a, b, c])
        drag(row_point(2, True), row_point(0))
        self.assertEqual(self.order(desk), [c, a, b])
        self.assertEqual(q.current["id"], first_id)
        third = self.result(desk, c, names[2])
        tap(third, 1003, held=.9)
        self.assertTrue(q.controls["play_next"].get_mapped(), "Long press opens result actions")
        self.assertFalse(q.controls["save"].get_mapped())
        pointer("mousemove", *point(q.controls["play_next"], 12, 12), "click", 1)
        self.assertEqual(self.order(desk), [c, a, c, b])
        self.assertEqual(q.current["id"], first_id)
        self.assertEqual(desk.active_assignment, a)
        self.assertTrue(desk.audio.call("playing"))

    def named_dialog(self, desk, name, save):
        q = desk.playlist
        pointer("mousemove", *point(q.menu, 12, 12), "click", 1)
        self.assertTrue(q.controls["save"].get_mapped())
        self.assertTrue(q.after.get_mapped())
        self.assertFalse(q.controls["play_next"].get_mapped())

        def choose():
            dlg = next(w for w in Gtk.Window.list_toplevels() if isinstance(w, Gtk.Dialog) and w.get_visible())
            names = dlg.get_content_area().get_children()[0]
            if save:
                names.get_child().set_text(name)
            dlg.response(Gtk.ResponseType.OK)
            return False
        GLib.idle_add(choose)
        desk.playlist.controls["save" if save else "load"].clicked()

    def test_previous_restarts_then_steps_back_and_next_always_advances(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        songs = {}
        for name, level in (("Alpha", 400), ("Bravo", 800)):
            songs[name] = dict(id=name, title=name, label=name, track=name, bpm=120,
                               start=0, end=6, loop=False, rows={})
            with wave.open(str(root / (name + ".wav")), "wb") as wav:
                wav.setparams((2, 2, 48000, 0, "NONE", ""))
                samples = np.full((6*48000, 2), level, dtype="<i2")
                samples[:1000] //= 2
                wav.writeframes(samples.tobytes())
        self.enterContext(patch("desk.STATE", root / "session.json"))
        self.enterContext(patch("desk.catalog", return_value=songs))
        self.enterContext(patch("desk.playback_files", side_effect=lambda s: (root/(s["id"]+".wav"),)*2))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.windows = self.enterContext(ExitStack())
        d = self.desk()
        d.tempo.set_value(120)
        q = d.playlist
        for key in songs:
            q.enqueue(key)
        q.activate(q.entries[1]["id"], True)
        d.install()
        prev = q.controls["previous"]
        # The display still shows zero when the audio clock reaches 3 seconds.
        self.assertAlmostEqual(render(d, 3*48000)[0,-1]*32768, 800)
        prev.clicked()
        self.assertEqual(q.current["song"], "Bravo")
        self.assertEqual(d.elapsed(), 0)
        self.assertAlmostEqual(render(d, 128)[0,-1]*32768, 400)
        prev.clicked()
        d.install()
        self.assertEqual(q.current["song"], "Alpha")
        self.assertAlmostEqual(render(d, 128)[0,-1]*32768, 200)
        prev.clicked()
        self.assertEqual(d.elapsed(), 0)
        d.play.clicked()
        d.seek.set_value(4)
        q.controls["next"].clicked()
        d.install()
        self.assertEqual(q.current["song"], "Bravo")
        self.assertFalse(d.audio.call("playing"))
        d.tick()  # Refresh the seek slider for the newly loaded track.
        d.seek.set_value(4)
        self.assertEqual(d.elapsed(), 4)
        prev.clicked()
        self.assertEqual(q.current["song"], "Bravo")
        self.assertEqual(d.elapsed(), 0)
        self.assertFalse(d.audio.call("playing"))
        d.seek.set_value(2.99)
        prev.clicked()
        d.install()
        self.assertEqual(q.current["song"], "Alpha")
        self.assertFalse(d.audio.call("playing"))

    def test_gestures_audio_targets_end_behavior_and_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            songs = {}
            for i, key in enumerate(("Alpha", "Bravo", "Charlie"), 1):
                song = songs[key] = dict(id=key, title=key, track=key, label=key, artist="Band "+str(i),
                    bpm=120, start=0, end=2, loop=False, rows={"lead": [([key, "refrain"], [(50, 400), (410, 900)])]})
                with wave.open(str(root / (key+".wav")), "wb") as wav:
                    wav.setparams((2, 2, 48000, 0, "NONE", ""))
                    frames = np.tile([i*700, i*300], (96000, 1)).astype("i2")
                    wav.writeframes(frames.tobytes())
            with patch("desk.catalog", return_value=songs), patch("desk.STATE", root/"session.json"), \
                    patch("desk.playback_files", side_effect=lambda s: (root/(s["id"]+".wav"),)*2), \
                    patch.object(DeskAudio, "resources"), patch("song_import.IMPORTS", root), ExitStack() as self.windows:
                desk = self.desk()
                desk.tempo.set_value(120)
                self.result(desk, "Alpha", "refrain band 1")
                desk.set_song_assignment(3, "anchor", "mic:0")
                desk.source_buttons[2].set_active(True)
                self.queue_actions(desk, "Alpha", "Bravo", "Charlie")
                self.assertEqual(desk.playing_slot, 2)
                self.assertEqual(desk.strips[3]["anchor"], "mic:0")
                np.testing.assert_allclose(render(desk, 2000)[:, -1]*32768, (700, 300), atol=1)
                q = desk.playlist
                self.assertEqual(q.after.get_active_id(), "continue")
                desk.pair_panes(1, 2)
                desk.cells[1][0].assign("Bravo")
                desk.cells[2][1].assign("Charlie")
                desk.strips[2]["reverb"] = 23
                q.controls["next"].clicked()
                desk.install()
                self.assertTrue(all(s["lyrics"] == "Charlie" for s in desk.strips))
                self.assertEqual(desk.strips[2]["reverb"], 23)
                np.testing.assert_allclose(render(desk, 300)[:, -1]*32768, (2100, 900), atol=1)
                q.controls["previous"].clicked()
                desk.install()
                self.assertEqual(desk.strips[2]["anchor"], "Charlie")
                self.assertEqual(desk.bar_pairs[2]["lyrics"], "Bravo")
                self.assertEqual(desk.stage.panes[1].song_for(desk.backing, None)["id"], "Bravo")
                name = "Friday / early set"
                self.named_dialog(desk, name, True)
                # The audio callback stops on the exact outgoing boundary.
                desk.seek.set_value(1.99)
                ending = render(desk, 2000)
                np.testing.assert_allclose(ending[:, :480]*32768, [[700]*480, [300]*480], atol=1)
                np.testing.assert_array_equal(ending[:, 480:], 0)
                desk.tick()
                desk.install()
                self.assertEqual(q.current["song"], "Charlie")
                self.assertTrue(desk.audio.call("playing"))
                q.after.set_active_id("stop")
                desk.seek.set_value(1.99)
                render(desk, 1000)
                desk.tick()
                self.assertEqual(q.current["song"], "Charlie")
                self.assertFalse(desk.audio.call("playing"))
                self.named_dialog(desk, name, False)
                desk.install()
                self.assertEqual(q.current["song"], "Alpha")
                self.assertFalse(desk.audio.call("playing"))
                desk.window.destroy()
                restored = self.desk()
                restored.install()
                self.assertEqual(self.order(restored), ["Charlie", "Alpha", "Charlie", "Bravo"])
                self.assertEqual(restored.playlist.current["song"], "Alpha")
                self.assertEqual(restored.strips[1]["lyrics"], "Bravo")
                self.assertEqual(restored.strips[3]["anchor"], "mic:0")
                self.assertFalse(restored.audio.call("playing"))
                self.assertEqual(restored.playlist.after.get_active_id(), "stop")
                self.assertIn(name, restored.playlist.named)
                # The final occurrence stops without wrapping, even with Continue enabled.
                rq = restored.playlist
                rq.after.set_active_id("continue")
                rq.rows.row_activated(Gtk.TreePath.new_from_indices([3]), rq.rows.get_column(0))
                restored.install()
                restored.seek.set_value(1.99)
                render(restored, 2000)
                restored.tick()
                self.assertEqual(rq.current["song"], "Bravo")
                self.assertFalse(restored.audio.call("playing"))
                # Keyboard entry enqueues, Alt+Up moves that occurrence, and Delete removes it.
                restored.library.search.grab_focus()
                restored.library.search.set_text("refrain band 1")
                restored.library.search.emit("activate")
                self.assertEqual(self.order(restored)[-1], "Alpha")
                self.assertFalse(restored.audio.call("playing"))
                path = Gtk.TreePath.new_from_indices([4])
                rq.rows.set_cursor(path)
                rq.rows.grab_focus()
                restored.window.get_window().focus(Gdk.CURRENT_TIME)
                pointer("key", "alt+Up")
                self.assertEqual(self.order(restored)[-2:], ["Alpha", "Bravo"])
                pointer("key", "Delete")
                self.assertEqual(self.order(restored)[-1], "Bravo")
                rq.rows.set_cursor(Gtk.TreePath.new_from_indices([1]))
                rq.rows.grab_focus()
                pointer("key", "shift+F10")
                self.assertTrue(rq.controls["remove"].get_mapped())
                self.assertFalse(rq.controls["clear"].get_mapped())
                pointer("mousemove", *point(rq.controls["remove"], 12, 12), "click", 1)
                self.assertEqual(self.order(restored), ["Charlie", "Charlie", "Bravo"])
                pointer("mousemove", *point(rq.menu, 12, 12), "click", 1)
                self.assertTrue(rq.controls["clear"].get_mapped())
                pointer("mousemove", *point(rq.controls["clear"], 12, 12), "click", 1)
                self.assertEqual(self.order(restored), [])
                self.assertFalse(restored.ready)
                restored.window.destroy()

    def test_versions_recall_knobs_midi_and_four_screens_on_the_playing_row(self):
        from desk_midi import decode
        from song_builder_desk_native_test import database
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, KARAOKE_SONG_BUILDER_DB=str(directory / "takes.sqlite3")))
        self.enterContext(patch("desk.STATE", directory / "session.json"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.windows = self.enterContext(ExitStack())
        store, draft = database()
        sources = store.sources(draft["id"])
        cc = dict(source=["*", 2, "cc", 21], mode="absolute", min=0, max=1)
        bright = store.save(dict(draft, name="Open",
                                performanceControls=[dict(id="dj.eq.low", value=100, mapping=cc)]), sources)
        dark = store.save(dict(draft, name="Kill", performanceControls=[
            dict(id="dj.eq."+band, value=0, **({"mapping":cc} if band=="mid" else {}))
            for band in ("low", "mid", "high")]), sources)
        d = self.desk()
        d.mic_mix.volumes[0].set_value(83)
        d.ceiling.set_value(-9)
        d.dj.controls["dj.eq.low"].set_value(112)
        q = d.playlist
        for take in (bright, dark):
            q.enqueue("fixture")
            item = q.entries[-1]
            q.rows.get_selection().select_path(Gtk.TreePath.new_from_indices([len(q.entries)-1]))
            row = next(r for r in d.versions.store if r[0] == take["id"])
            d.versions.rows.get_selection().select_iter(row.iter)
            self.assertEqual(item["version"], take["id"])
            self.assertFalse(d.audio.call("playing"))
        q.save_named("Soundcheck")
        def ready(take):
            limit = time.monotonic()+8
            while not (d.ready and d.version_rack.scope == take["id"]) and time.monotonic()<limit:
                pump(.02)
            self.assertTrue(d.ready, d.info)
            self.assertEqual(d.version_rack.scope, take["id"], d.info)
        d.play.clicked()
        ready(bright)
        self.assertTrue(d.audio.call("playing"))
        self.assertGreater(np.max(abs(render(d, 40000))), .015)
        for i, pane in enumerate(d.stage.panes):
            self.assertTrue(pane.get_mapped())
            self.assertEqual(pane.song_for(d.backing, None)["builderMic"], i+1)
        self.assertTrue(d.version_rack.get_mapped())
        self.assertEqual(list(d.version_rack.visible_dials), ["dj.eq.low"])
        self.assertEqual(d.version_rack.active["dj.eq.low"].get_value(), 100)
        # Touching a displayed face arms its persistent target in this
        # version, even though the advanced control lives in a second window.
        d.window.present()
        d.window.get_window().raise_()
        d.midi_map.toggle.set_active(True)
        pump()
        face = d.version_rack.visible_dials["dj.eq.low"]
        pointer("mousemove", *point(face, face.get_allocated_width() // 2, 22), "click", 1)
        self.assertEqual(d.midi_map.maps.armed, "dj.eq.low")
        d.midi_map.maps.event(decode("Actual controller", 0xb1, 21, 64), 0)
        self.assertEqual(d.session["version_midi"][bright["id"]]["dj.eq.low"]["source"][0], "Actual controller")
        d.midi_map.toggle.set_active(False)
        q.controls["next"].clicked()
        ready(dark)
        self.assertTrue(d.audio.call("playing"))
        self.assertLess(np.max(abs(render(d, 40000)[:, 24000:])), .0001)
        maps = d.midi_map.maps
        maps.event(decode("Actual controller", 0xb1, 21, 127), 1)
        maps.advance(2)
        self.assertEqual(d.dj.controls["dj.eq.mid"].get_value(), 200)
        self.assertEqual(d.dj.controls["dj.eq.low"].get_value(), 0)
        q.controls["previous"].clicked()
        ready(bright)
        maps.event(decode("Actual controller", 0xb1, 21, 0), 3)
        maps.advance(4)
        self.assertEqual(d.dj.controls["dj.eq.low"].get_value(), 0)
        self.assertEqual(d.dj.controls["dj.eq.mid"].get_value(), 100)
        self.assertEqual(d.ceiling.get_value(), -9)
        self.assertEqual(d.mic_mix.volumes[0].get_value(), 83)
        d.window.destroy()
        d = self.desk()
        ready(bright)
        self.assertFalse(d.audio.call("playing"))
        self.assertEqual(d.dj.controls["dj.eq.low"].get_value(), 100)
        self.assertEqual(d.mic_mix.volumes[0].get_value(), 83)
        d.playlist.clear()
        self.assertTrue(d.version_rack.get_mapped())
        self.assertIn("mic.backing.reverb", d.version_rack.visible_dials)
        self.assertEqual(d.dj.controls["dj.eq.low"].get_value(), 112)
        self.assertNotIn("dj.eq.low", d.midi_map.maps.room)
        self.assertEqual(d.session["named_playlists"]["Soundcheck"]["entries"][1]["version"], dark["id"])

    @unittest.skipUnless(os.environ.get("KARAOKE_TEST_INSTALLED_PLAYLIST"), "requires installed recordings")
    def test_installed_library(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("desk.STATE", Path(directory) / "session.json"))
        self.windows = self.enterContext(ExitStack())
        desk = self.desk()
        a, b, c = ("studio-firework/full", "studio-closing-time/full", "Get Low")
        self.queue_actions(desk, a, b, c)
        q = desk.playlist
        desk.library.search.set_text("")
        q.enqueue("Blue Monday")
        q.rows.set_cursor(Gtk.TreePath.new_from_indices([len(q.entries)-1]))
        q.title.set_text("Friday set")
        desk.library.rows.select_row(desk.library.items["Blue Monday"])
        q.select_row()
        pump()
        width = desk.window.get_allocated_width()
        self.assertLess(desk.mic_mix.get_allocated_width(), width * .2)
        top = desk.mic_mix.get_parent()
        x, y = top.translate_coordinates(desk.window, 0, 0)
        self.assertEqual(x, 0)
        self.assertGreater(y, 0)
        self.assertLess(y, 70, "only the transport sits above the browser")
        self.assertEqual(top.get_allocated_width(), width)
        self.assertGreater(desk.versions.translate_coordinates(top, 0, 0)[0],
                           q.translate_coordinates(top, 0, 0)[0])
        self.assertFalse(desk.mic_setup.get_visible())
        self.assertLess(desk.seek.translate_coordinates(desk.window, 0, 0)[1], y)
        self.assertGreater(desk.ceiling.translate_coordinates(desk.window, 0, 0)[1], y + top.get_allocated_height())
        for widget in (desk.ceiling, desk.midi_map.toggle, *desk.version_rack.visible_dials.values(), *desk.mic_mix.volumes):
            self.assertTrue(widget.get_mapped(), widget.get_name())
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, desk.window.get_allocated_height())
        desk.window.draw(cairo.Context(surface))
        output = Path("build/evidence/playlist")
        output.mkdir(parents=True, exist_ok=True)
        surface.write_to_png(str(output / "operator.png"))
        for key in (a, c):
            sheet = desk.stage.panes[0].song_for(desk.backing, None)
            self.assertEqual(sheet["id"], key)
            self.assertIn("MIDI", desk.library.items[key].get_accessible().get_description())
            self.assertIn("Vocals", desk.library.items[key].get_accessible().get_description())
            if key == a:
                self.assertIn("Sections", desk.library.items[key].get_accessible().get_description())
            region = desk.backing
            cue = next(spans[0][0]/1000 for rows in sheet["rows"].values() for _, spans in rows
                       if spans and spans[0][0]/1000 > region["start"]+3)
            pos = cue - region["start"]
            bar = int(grid_position(region, cue))
            bar_length = grid_position(region, bar+1, True) - grid_position(region, bar, True)
            desk.tempo.set_value(240/bar_length)
            desk.seek.set_value(pos)
            pcm = render(desk, 4096)
            ref = decode(playback_files(sheet)[0], 2, start=cue, seconds=.15).reshape(-1, 2)[:4096].T
            correlation = np.corrcoef(pcm.ravel(), ref.ravel())[0, 1]
            rms = np.sqrt(np.mean(pcm**2))
            print(f"{sheet['title']}: rendered RMS {rms:.4f}, backing correlation {correlation:.4f}", flush=True)
            self.assertGreater(rms, .002)
            self.assertGreater(correlation, .93)
            for i, pane in enumerate(desk.stage.panes):
                self.assertEqual(desk.strips[i]["anchor"], key)
                self.assertTrue(desk.carrier_names[i])
                lines, _ = pane.lines_at(sheet, region, pos, None)
                self.assertTrue(lines)
                surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, pane.get_allocated_width(), pane.get_allocated_height())
                pane.draw(cairo.Context(surface))
                self.assertGreater(np.ptp(np.frombuffer(surface.get_data(), dtype="u1")), 80)
            desk.seek.set_value(desk.duration-.03)
            render(desk, 9600)
            desk.tick()
            desk.install()
        self.assertEqual(q.current["song"], b)
        print(f"Checked {len(desk.library.items)} library recordings and four audience panes", flush=True)
