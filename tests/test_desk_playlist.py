"""GTK input, audience rendering and native stereo output, on an isolated X display."""
import ctypes
import json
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

    def test_tempo_box_drags_types_steps_and_returns_the_keyboard_to_play(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("desk.STATE", Path(directory) / "session.json"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.windows = self.enterContext(ExitStack())
        desk = self.desk()
        desk.stage.hide()
        desk.window.unmaximize()
        desk.window.resize(1120, 720)
        desk.window.move(0, 80)
        desk.window.present()
        desk.window.set_focus(None)
        pump(.2)
        tempo, sent = desk.tempo, []
        call = desk.audio.call
        desk.audio.call = lambda name, *args: (sent.append(args[0]) if name == "tempo" else None, call(name, *args))[1]
        x, y = point(tempo, tempo.get_allocated_width() // 2, tempo.get_allocated_height() // 2)
        # Tempo is pinned just above the Compose transport.
        seek = point(desk.seek, desk.seek.get_allocated_width(), desk.seek.get_allocated_height() // 2)
        self.assertGreater(seek[1], y)
        self.assertGreater(x, desk.window.get_allocated_width() // 2)
        self.assertEqual(tempo.get_text(), "126.0")

        drag((x, y), (x, y - 16))
        self.assertEqual(tempo.get_value(), 134)
        self.assertFalse(tempo.has_focus())
        pointer("keydown", "shift")
        drag((x, y), (x, y + 20))
        pointer("keyup", "shift")
        self.assertEqual(tempo.get_value(), 133)

        def typed(*keys):
            pointer("mousemove", x, y, "click", 1)
            self.assertTrue(tempo.has_focus())
            pointer("key", *keys)

        typed("9", "8", "period", "5", "Return")
        self.assertEqual((tempo.get_value(), tempo.get_text()), (98.5, "98.5"))
        self.assertFalse(tempo.has_focus())
        typed("7", "Escape")
        self.assertEqual((tempo.get_value(), tempo.get_text()), (98.5, "98.5"))
        typed("x", "Return")
        self.assertEqual((tempo.get_value(), tempo.get_text()), (98.5, "98.5"))
        typed("5", "Return")
        self.assertEqual(tempo.get_value(), 20)
        typed("1", "2", "0", "Up", "Up", "Down", "Return")
        self.assertEqual(tempo.get_value(), 121)

        for arrow, expected in zip(tempo.arrows, (122, 121)):
            pointer("mousemove", *point(arrow, arrow.get_allocated_width() // 2, arrow.get_allocated_height() // 2),
                    "click", 1)
            self.assertEqual(tempo.get_value(), expected)
        pointer("mousemove", *point(tempo.arrows[0], 8, 6), "mousedown", 1)
        pump(.8)
        pointer("mouseup", 1)
        held = tempo.get_value()
        self.assertGreater(held, 124)
        pump(.2)
        self.assertEqual(tempo.get_value(), held)
        self.assertEqual(sent[-1], held)

        # Clicking in and out keeps a song's exact, unrounded tempo.
        tempo.set_value(123.456)
        typed("Return")
        self.assertEqual(tempo.get_value(), 123.456)
        with patch.object(desk, "play_pause") as play:
            pointer("key", "space")
            play.assert_called_once()
        control = desk.midi_map.maps.controls["transport.bpm"]
        control.write(0)
        self.assertEqual(tempo.get_value(), 20)
        desk.midi_map.toggle.set_active(True)
        pump(.1)
        x, y = point(tempo, tempo.get_allocated_width() // 2, tempo.get_allocated_height() // 2)
        pointer("mousemove", x, y, "click", 1)
        self.assertEqual(desk.midi_map.selected, "transport.bpm")
        self.assertEqual(tempo.get_value(), 20)

    def test_lead_selector_changes_the_rendered_harmony_while_the_fader_meters_input(self):
        from clip_clock import ClipClock
        from test_backing_harmonies import RATE, hz, vowel

        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("desk.STATE", Path(directory) / "session.json"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.windows = self.enterContext(ExitStack())
        desk = self.desk()
        desk.midi_map.maps.controls["mic.4.setup"].w.clicked()
        lead = desk.midi_map.maps.controls["mic.4.vocal_mode"].w
        self.assertTrue(lead.get_mapped())
        self.assertEqual(lead.get_active_id(), "autoharmony")
        mic = vowel(np.full(RATE, 60.0))
        clip = dict(start=0., end=1., bpm=120, track="recording", key="C major",
                    backingHarmonyMs=[[0, 1000, [4]]])
        blue = 3
        inputs = (FP * 4)()
        inputs[blue] = mic.ctypes.data_as(FP)
        levels = {}
        for mode in ("autoharmony", "autotune", "off"):
            lead.set_active_id(mode)
            self.assertEqual(desk.vocal_modes[blue].get_active_id(), mode)
            desk.audio.prepare_track(np.zeros(2 * RATE, "i2"), None, clip)
            desk.audio.call("stage_clock", *desk.audio.clock_args(ClipClock(clip)))
            desk.audio.call("launch_at", -1, 0)
            desk.audio.call("transport", 0, 1)
            desk.audio.call("live", blue, 1)
            left, right = np.zeros((2, RATE), "f4")
            desk.audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), RATE)
            desk.tick()
            self.assertAlmostEqual(desk.mic_mix.volumes[blue].level, 20*np.log10(abs(mic).max()), delta=.2)
            # Measure the extracted major third apart from the lead and its overtones.
            settled = (left + right)[RATE // 2:] * np.hanning(RATE // 2)
            freq = np.fft.rfftfreq(len(settled), 1/RATE)
            spectrum = abs(np.fft.rfft(settled))
            self.assertGreater(spectrum[abs(freq - hz(60)) < 4].max(), 5.)
            levels[mode] = spectrum[abs(freq - hz(64)) < 4].max()
        self.assertGreater(levels["autoharmony"], 5.)
        self.assertLess(max(levels["off"], levels["autotune"]), levels["autoharmony"] * .02)

    def test_default_knobs_fit_in_all_mics_as_window_resizes(self):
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
                self.assertEqual(desk.mic_mix.get_allocated_height(), height)
                desk.all_mics_button.clicked()
                desk.all_mics.resize(width - 120, height - 100)
                pump(.15)
                faces = desk.version_rack.visible_dials
                for prefix in ("mic.4.", "mic.backing."):
                    row = [w for key, w in faces.items() if key.startswith(prefix)]
                    points = [w.translate_coordinates(desk.all_mics, 0, 0) for w in row]
                    self.assertEqual(len(row), 7)
                    self.assertEqual(len({y for _,y in points}), 1)
                    for (x,y), dial in zip(points, row):
                        self.assertTrue(dial.get_mapped())
                        self.assertLessEqual(y + dial.get_allocated_height(), height - 100)
                        self.assertLessEqual(x + dial.get_allocated_width(), width - 120)
                    self.assertEqual(sorted(set(x for x,_ in points)), [x for x,_ in points])

    def test_scrolling_over_knobs_scrolls_window_while_dragging_turns_them(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("desk.STATE", Path(directory) / "session.json"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.windows = self.enterContext(ExitStack())
        desk = self.desk()
        setup = desk.all_mics
        setup.resize(920, 240)
        setup.move(0, 100)
        setup.present()
        setup.get_window().raise_()
        pump(.2)

        dial = desk.mic_mix.compression["ratio"]
        scroll = dial.get_ancestor(Gtk.ScrolledWindow)
        self.assertIsNotNone(scroll)
        vadj = scroll.get_vadjustment()
        self.assertGreater(vadj.get_upper(), vadj.get_page_size())
        vadj.set_value(0)
        pump()

        before = dial.get_value()
        alloc = dial.get_allocation()
        center = point(dial, alloc.width // 2, alloc.height // 2)

        # Mouse wheel scrolling over a knob scrolls the window without turning the knob.
        pointer("mousemove", *center, "click", 5)
        self.assertEqual(dial.get_value(), before)
        self.assertGreater(vadj.get_value(), 0)
        pointer("mousemove", *center, "click", 4)
        self.assertEqual(dial.get_value(), before)
        self.assertEqual(vadj.get_value(), 0)

        # Touchpad smooth scroll over the knob also scrolls the window freely.
        event_window = next(
            child for child in dial.get_window().get_children()
            if child.get_geometry()[:4] == (alloc.x, alloc.y, alloc.width, alloc.height)
        )
        smooth = Gdk.Event.new(Gdk.EventType.SCROLL)
        smooth.window = event_window
        smooth.device = setup.get_display().get_default_seat().get_pointer()
        smooth.x = alloc.width / 2
        smooth.y = alloc.height / 2
        smooth.direction = Gdk.ScrollDirection.SMOOTH
        smooth.delta_x = 0.0
        smooth.delta_y = 1.0
        Gtk.main_do_event(smooth)
        pump()
        self.assertEqual(dial.get_value(), before)
        self.assertGreater(vadj.get_value(), 0)
        vadj.set_value(0)
        pump(.25)

        # Dragging the knob still turns it, and scrolling mid-drag does not interrupt it.
        cx, cy = point(dial, alloc.width // 2, alloc.height // 2)
        self.windows.callback(pointer, "mouseup", 1)
        pointer("mousemove", cx, cy, "mousedown", 1)
        for delta in (5, 10, 15, 20):
            pointer("mousemove", cx, cy - delta)
        pump(.10)
        mid = dial.get_value()
        self.assertGreater(mid, before)
        pointer("click", 5)
        self.assertEqual(dial.get_value(), mid)
        for delta in (25, 30, 35, 40):
            pointer("mousemove", cx, cy - delta)
        pump(.10)
        self.assertGreater(dial.get_value(), mid)
        pointer("mouseup", 1)

    def desk(self):
        desk = Desk()
        self.windows.callback(desk.window.destroy)
        # Exercise the production mixer in-process, disconnected from JACK.
        desk.open_audio = lambda: True
        desk.set_screen("compose")
        desk.jobs.poll()
        desk.show_stage()
        desk.window.get_window().raise_()
        pump()
        return desk

    def mount_queue(self, desk):
        # The legacy queue still drives saved playlists, previous/next and MIDI.
        # Mount that component alongside Compose just for its GTK gesture tests.
        queue = desk.playlist
        queue.get_parent().remove(queue)
        desk.window.get_child().pack_end(queue, False, True, 0)
        queue.show_all()
        pump(.1)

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

    def bpm_cells(self, playlist):
        self.assertTrue(playlist.rows.get_headers_visible())
        column = next(c for c in playlist.rows.get_columns() if c.get_title() == "BPM")
        self.assertTrue(column.get_button().get_mapped())
        cells = []
        for row in playlist.store:
            column.cell_set_cell_data(playlist.store, row.iter, False, False)
            cells.append(column.get_cells()[0].get_property("text"))
        return cells

    def test_batch_tempo_uses_longer_beat_this_spans_without_switching_to_double_time(self):
        from performance_playlist import recording_bpm

        # Beat This! reports timestamps to the nearest 20 ms. At 126 BPM the
        # median interval is 480 ms, which gives a single-beat estimate of 125.
        beats = np.round(np.arange(161) * 60/126 * 50) / 50
        bpm = 60 / np.median(np.diff(beats))
        self.assertAlmostEqual(bpm, 125)
        self.assertEqual(recording_bpm(dict(playlist=True, bpm=bpm, downbeats=beats[::4])), 126)
        self.assertEqual(recording_bpm(dict(playlist=True, bpm=bpm, downbeats=beats[::4], reviewedBpm=125)), 125)
        self.assertEqual(recording_bpm(dict(playlist=True, bpm=bpm, downbeats=beats[::2])), 125)
        self.assertEqual(recording_bpm(dict(playlist=True, bpm=bpm, downbeats=beats[::8])), 125)

    def test_playlist_uses_full_recording_and_its_reviewed_bars_without_retiming_the_loop(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        backing = root / "backing.wav"
        with wave.open(str(backing), "wb") as wav:
            wav.setparams((2, 2, 48000, 0, "NONE", ""))
            wav.writeframes(bytes(12 * 48000 * 4))
        st = backing.stat()
        backing.with_suffix(".reviewed-bars.json").write_text(json.dumps({
            "studio/full": dict(audio=[st.st_size, st.st_mtime_ns], downbeats=[0, 2.5, 4.97, 7.42, 9.89]),
        }))
        loop = dict(id="Hook", title="Hook", label="Hook", track="Hook", artist="Band",
                    bpm=126, start=0, end=240/126, loop=True, rows={"lead": []})
        full = dict(loop, id="studio/full", track="studio/full", loopFamily="Hook", loopRole="full",
                    bpm=99, end=12, loop=False, carrierBacking=backing)
        other = dict(loop, id="Other", title="Other", track="Other", bpm=98)
        self.enterContext(patch("desk.STATE", root / "session.json"))
        self.enterContext(patch("desk.catalog", return_value={s["id"]: s for s in (loop, full, other)}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.windows = self.enterContext(ExitStack())
        desk = self.desk()
        q = desk.playlist
        self.mount_queue(desk)
        q.enqueue("Other")
        q.enqueue("Hook")
        self.assertEqual(self.bpm_cells(q), ["98", "97"])
        self.assertEqual(desk.library.items["Hook"].bpm_label.get_text(), "97")
        next(c for c in q.rows.get_columns() if c.get_title() == "BPM").clicked()
        self.assertEqual(self.order(desk), ["Hook", "Other"])
        self.assertEqual(desk.songs[desk.loops["Hook"]["main"].source]["bpm"], 126)
        self.assertEqual(desk.songs["studio/full"]["bpm"], 99)
        # A replacement backing invalidates the review. Fall back to the Full edition.
        os.utime(backing, ns=(st.st_atime_ns, st.st_mtime_ns + 1000000000))
        desk.reload_songs()
        self.assertEqual(self.bpm_cells(q), ["99", "98"])
        self.assertEqual(desk.library.items["Hook"].bpm_label.get_text(), "99")

    def test_library_header_sorts_visible_songs_without_reordering_the_queue(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, KARAOKE_MIDI_ZONE=str(root / "zone"),
                                     KARAOKE_SONG_BUILDER_DB=str(root / "versions.sqlite3")))
        songs = {key: dict(id=key, title=key, track=key, label=key, artist="Band",
                           bpm=bpm, start=0, end=2, loop=False, rows={"lead": []})
                 for key, bpm in (("Fast", 125.5), ("Slow", 89.3), ("Middle", 101.2))}
        self.enterContext(patch("desk.STATE", root / "session.json"))
        self.enterContext(patch("desk.catalog", return_value=songs))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.windows = self.enterContext(ExitStack())
        desk = self.desk()
        desk.stage.hide()
        desk.window.unmaximize()
        desk.window.resize(1024, 768)
        desk.window.present()
        desk.playlist.enqueue("Middle")
        library = desk.library
        desk.songs["Missing"] = dict(songs["Slow"], id="Missing", title="Missing", track="Missing", bpm=None)
        desk.refresh_lists()
        library.show_requests({root: dict(source="Pending", state="running", notes="")}, lambda *_: None)
        pump(.15)

        def visible():
            return [(row.key, row.bpm_label.get_text()) for row in library.rows.get_children()
                    if hasattr(row, "key") and row.get_child_visible()]

        bpm = next(c for c in library.header.get_columns() if c.get_title() == "BPM")
        button = bpm.get_button()
        self.assertTrue(button.get_mapped())
        x, y = point(button, button.get_allocated_width() // 2, 10)
        label = library.items["Fast"].bpm_label
        self.assertTrue(label.get_mapped())
        self.assertAlmostEqual(x, point(label, label.get_allocated_width() // 2, 0)[0], delta=6)
        self.assertLessEqual(label.translate_coordinates(library, 0, 0)[0] + label.get_allocated_width(),
                             library.get_allocated_width())
        pointer("mousemove", x, y, "click", 1)
        self.assertTrue(bpm.get_sort_indicator())
        self.assertEqual(visible(), [("Slow", "89"), ("Middle", "101"), ("Fast", "126"), ("Missing", "—")])
        self.assertIs(library.rows.get_row_at_index(0), library.request_rows[root])
        self.assertEqual(self.order(desk), ["Middle"])
        library.search.set_text("Band")
        library.search.emit("activate")
        self.assertEqual(self.order(desk), ["Middle", "Slow"])
        pointer("mousemove", x, y, "click", 1)
        self.assertEqual(bpm.get_sort_order(), Gtk.SortType.DESCENDING)
        self.assertEqual(visible(), [("Fast", "126"), ("Middle", "101"), ("Slow", "89"), ("Missing", "—")])
        self.assertEqual(library.selected_key(), "Slow")
        desk.refresh_song_browser()
        self.assertEqual(visible()[0], ("Fast", "126"))
        library.title_column.clicked()
        self.assertFalse(bpm.get_sort_indicator())
        self.assertEqual([key for key, _ in visible()], ["Fast", "Middle", "Missing", "Slow"])
        self.assertEqual(self.order(desk), ["Middle", "Slow"])

    def test_artist_sort_and_header_positions_when_the_active_arrow_changes(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, KARAOKE_MIDI_ZONE=str(root / "zone"),
                                     KARAOKE_SONG_BUILDER_DB=str(root / "versions.sqlite3")))
        songs = {key: dict(id=key, title=key, track=key, label=key, artist=artist,
                           bpm=tempo, start=0, end=2, loop=False, rows={"lead": []})
                 for key, artist, tempo in (("Fast", "Zebra Band", 125.5), ("Slow", "Écho Band", 89.3),
                                            ("Middle", "echo band", 101.2), ("Missing", "", 92))}
        self.enterContext(patch("desk.STATE", root / "session.json"))
        self.enterContext(patch("desk.catalog", return_value=songs))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.windows = self.enterContext(ExitStack())
        desk = self.desk()
        desk.stage.hide()
        desk.window.unmaximize()
        desk.window.resize(1024, 768)
        desk.window.present()
        self.mount_queue(desk)
        library, queue = desk.library, desk.playlist
        for key in songs:
            queue.enqueue(key)
        pump(.15)

        def geometry(view):
            return [(point(c.get_button(), 0, 0), c.get_width()) for c in view.get_columns()]

        def click(view, column, expected):
            pointer("mousemove", *point(column.get_button(), 15, 10), "click", 1)
            self.assertEqual([c for c in view.get_columns() if c.get_sort_indicator()], [column])
            self.assertEqual(geometry(view), expected)

        columns = library.header.get_columns()
        self.assertEqual([c.get_title() for c in columns], ["Song", "Artist", "BPM"])
        title, artist, bpm = columns
        start = geometry(library.header)
        for key in ("Slow", "Middle", "Fast"):
            labels = library.items[key].get_child().get_child().get_children()
            self.assertEqual(labels[1].get_text(), songs[key]["artist"])
            self.assertAlmostEqual(point(labels[1], 0, 0)[0], start[1][0][0], delta=8)
        # Equal artist names retain title order. Missing credits sort last both ways.
        for expected in (["Middle", "Slow", "Fast", "Missing"], ["Fast", "Middle", "Slow", "Missing"]):
            click(library.header, artist, start)
            self.assertEqual([row.key for row in library.rows.get_children()], expected)
            self.assertEqual(self.order(desk), list(songs))
        click(library.header, bpm, start)
        click(library.header, title, start)

        start = geometry(queue.rows)
        for column in queue.rows.get_columns():
            click(queue.rows, column, start)
            self.assertEqual([row[0] for row in queue.store], [item["id"] for item in queue.entries])
        click(queue.rows, queue.rows.get_column(0), start)
        queue.rows.set_cursor(Gtk.TreePath.new_from_indices([1]))
        queue.move(-1)
        pump()
        self.assertFalse(any(c.get_sort_indicator() for c in queue.rows.get_columns()))
        self.assertEqual(geometry(queue.rows), start)

    def test_bpm_header_sorts_the_playing_queue_and_keeps_duplicate_occurrences(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        songs = {key: dict(id=key, title=key, track=key, label=key, artist="Band",
                           bpm=tempo, start=0, end=2, loop=False, rows={"lead": []})
                 for key, tempo in (("Fast", 125.5), ("Slow", 89.3), ("Middle", 101.2))}
        audio = root / "silence.wav"
        with wave.open(str(audio), "wb") as wav:
            wav.setparams((2, 2, 48000, 0, "NONE", ""))
            wav.writeframes(bytes(2 * 48000 * 4))
        self.enterContext(patch("desk.STATE", root / "session.json"))
        self.enterContext(patch("desk.catalog", return_value=songs))
        self.enterContext(patch("desk.playback_files", return_value=(audio, audio)))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.windows = self.enterContext(ExitStack())
        desk = self.desk()
        desk.stage.hide()
        desk.window.unmaximize()
        desk.window.resize(1024, 768)
        desk.window.present()
        q = desk.playlist
        self.mount_queue(desk)
        for key in ("Fast", "Middle", "Slow", "Slow"):
            q.enqueue(key)
        q.entries.insert(1, dict(id="missing", song="Removed", targets={}))
        fast, missing, current, first, second = q.entries
        q.activate(current["id"], True)
        desk.install()
        desk.tempo.set_value(137)
        q.rows.set_cursor(Gtk.TreePath.new_from_indices([4]))
        pump(.1)
        self.assertEqual(self.bpm_cells(q), ["126", "—", "101", "89", "89"])
        bpm = next(c for c in q.rows.get_columns() if c.get_title() == "BPM")
        for direction, expected, values in (
            (Gtk.SortType.ASCENDING, [first, second, current, fast, missing], ["89", "89", "101", "126", "—"]),
            (Gtk.SortType.DESCENDING, [fast, current, first, second, missing], ["126", "101", "89", "89", "—"]),
        ):
            button = bpm.get_button()
            pointer("mousemove", *point(button, button.get_allocated_width() // 2, 10), "click", 1)
            self.assertTrue(bpm.get_sort_indicator())
            self.assertEqual(bpm.get_sort_order(), direction)
            self.assertLessEqual(sum(c.get_width() for c in q.rows.get_columns()), q.rows.get_allocated_width())
            self.assertEqual(q.entries, expected)
            self.assertEqual(self.bpm_cells(q), values)
            self.assertEqual([row[0] for row in q.store if row[1]], [current["id"]])
            self.assertEqual(q.selected(), second["id"])
            self.assertTrue(desk.audio.call("playing"))
            self.assertEqual(desk.tempo.get_value(), 137)
        q.save_named("Tempo order")
        q.controls["next"].clicked()
        desk.install()
        self.assertEqual(q.current, first)
        q.move(-1)
        self.assertFalse(bpm.get_sort_indicator())
        self.assertEqual(self.order(desk), ["Fast", "Slow", "Middle", "Slow", "Removed"])
        q.load_named("Tempo order")
        self.assertEqual(self.order(desk), ["Fast", "Middle", "Slow", "Slow", "Removed"])

    def queue_actions(self, desk, a, b, c):
        self.mount_queue(desk)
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
        self.assertEqual(q.current["song"], c)
        self.assertTrue(all(s["lyrics"] == c for s in desk.strips))
        q.rows.row_activated(Gtk.TreePath.new_from_indices([0]), q.rows.get_column(0))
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
                self.mount_queue(restored)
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
                restored.install()
                self.assertTrue(restored.audio.call("playing"))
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
        self.mount_queue(d)
        for take in (bright, dark):
            q.enqueue("fixture")
            item = q.entries[-1]
            q.rows.get_selection().select_path(Gtk.TreePath.new_from_indices([len(q.entries)-1]))
            row = next(r for r in d.versions.store if r[0] == take["id"])
            d.versions.rows.get_selection().select_iter(row.iter)
            self.assertEqual(item["version"], take["id"])
            self.assertFalse(d.audio.call("playing"))
        self.assertEqual(self.bpm_cells(q), ["120", "120"])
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
        d.all_mics_button.clicked()
        pump()
        self.assertTrue(d.version_rack.get_mapped())
        self.assertEqual(list(d.version_rack.visible_dials), ["dj.eq.low"])
        self.assertEqual(d.version_rack.active["dj.eq.low"].get_value(), 100)
        # Touching a displayed face arms its persistent target in this
        # version, even though the advanced control lives in a second window.
        d.all_mics.present()
        d.all_mics.get_window().raise_()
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
        d.all_mics_button.clicked()
        pump()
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
        q.hide()
        pump(.1)
        width = desk.window.get_allocated_width()
        self.assertLess(desk.mic_mix.get_allocated_width(), width * .2)
        self.assertEqual(desk.mic_mix.translate_coordinates(desk.window, 0, 0), (0, 0))
        view = desk.compose_view
        columns = (desk.mic_mix, desk.library, view.oke_view_box, view.editor)
        positions = [widget.translate_coordinates(desk.window, 0, 0)[0] for widget in columns]
        self.assertEqual(positions, sorted(set(positions)))
        self.assertFalse(any(w.get_visible() for w in (*desk.mic_setups, desk.all_mics)))
        self.assertLess(desk.seek.translate_coordinates(desk.window, 0, 0)[1],
                        view.editor.translate_coordinates(desk.window, 0, 0)[1])
        mix = desk.mic_mix
        for widget in (*columns, desk.midi_map.toggle, *mix.volumes, *mix.mutes, *mix.solos, *mix.test_buttons):
            self.assertTrue(widget.get_mapped(), widget.get_name())
        surface = Gdk.pixbuf_get_from_window(desk.window.get_window(), 0, 0, width, desk.window.get_allocated_height())
        output = Path("build/evidence/playlist")
        output.mkdir(parents=True, exist_ok=True)
        surface.savev(str(output / "operator.png"), "png", [], [])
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
        q.show()
        pump(.1)
        for key in desk.browser_songs.keys() - set(self.order(desk)):
            self.assertTrue(q.enqueue(key))
        bpm = next(c for c in q.rows.get_columns() if c.get_title() == "BPM")
        bpm.clicked()
        tempos = self.bpm_cells(q)
        for entry, value in zip(q.entries, tempos, strict=True):
            self.assertTrue(value.isdecimal(), entry["song"])
        by_song = dict(zip(self.order(desk), tempos, strict=True))
        self.assertEqual({k: desk.library.items[k].bpm_label.get_text() for k in desk.browser_songs}, by_song)
        self.assertEqual(by_song["Milkshake"], "113")
        self.assertEqual(by_song["Constant Headache"], "97")
        if "studio-give-your-heart-a-break/full" in by_song:
            self.assertEqual(by_song["studio-give-your-heart-a-break/full"], "119")
        self.assertEqual(tempos, sorted(tempos, key=int))
        print(f"Checked BPM for {len(desk.library.items)} library recordings and four audience panes", flush=True)
