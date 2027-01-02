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
    pointer("mousemove", *start)
    pointer("mousedown", 1)
    for n in range(1, 9):
        pointer("mousemove", *(round(a + (b-a)*n/8) for a, b in zip(start, end)))
    pump(.05)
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
        desk.audio.prepare_track(np.zeros(2 * 48000, "i2"), None, dict(start=0, end=1, loop=True, bpm=120))
        desk.audio.call("launch_at", -1, 0)
        desk.audio.call("transport", 0, 1)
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
        lead = desk.midi_map.maps.controls["mic.4.vocal_mode"].w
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

    def test_default_knobs_fit_in_chains_as_window_resizes(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("desk.STATE", Path(directory) / "session.json"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.windows = self.enterContext(ExitStack())
        desk = self.desk()
        desk.set_screen("audio")
        desk.window.unmaximize()
        for width, height in ((1280, 1024), (1024, 768)):
            with self.subTest(width=width, height=height):
                desk.window.resize(width, height)
                pump(.2)
                self.assertEqual(desk.window.get_size(), (width, height))
                self.assertEqual(desk.mic_mix.get_allocated_height(), height)
                for key in ("dj.filter", "dj.eq.low", "dj.eq.mid", "dj.eq.high", "master.ceiling"):
                    dial = desk.chains_view.backing_chain.dials[key]
                    self.assertTrue(dial.get_mapped())
                    x, y = dial.translate_coordinates(desk.window, 0, 0)
                    self.assertLessEqual(y + dial.get_allocated_height(), height)
                    self.assertLessEqual(x + dial.get_allocated_width(), width)

    def test_scrolling_over_knobs_does_not_turn_them_while_dragging_does(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("desk.STATE", Path(directory) / "session.json"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.windows = self.enterContext(ExitStack())
        desk = self.desk()
        desk.set_screen("audio")
        desk.window.unmaximize()
        desk.window.resize(1260, 720)
        desk.window.present()
        desk.window.get_window().raise_()
        pump(.2)

        chain = desk.chains_view.mic_chains[0]
        chain._toggle_fold(next(i for i, dev in enumerate(chain.devices) if dev["kind"] == "comp"))
        pump(.08)
        dial = chain.dials["mic.1.compressor.ratio"]
        before = dial.get_value()
        alloc = dial.get_allocation()
        center = point(dial, alloc.width // 2, alloc.height // 2)

        # Mouse wheel scrolling over a knob does not turn it.
        pointer("mousemove", *center, "click", 5)
        self.assertEqual(dial.get_value(), before)
        pointer("mousemove", *center, "click", 4)
        self.assertEqual(dial.get_value(), before)

        # Dragging the knob turns it, and scrolling mid-drag does not interrupt it.
        cx, cy = center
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
        desk.mic_mix.studio.set_active(True)  # Exact levels in, exact levels out.
        self.windows.callback(desk.window.destroy)
        # Exercise the production mixer in-process, disconnected from JACK.
        desk.open_audio = lambda: True
        desk.set_screen("compose")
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

    def test_batch_tempo_uses_longer_beat_this_spans_without_switching_to_double_time(self):
        from clip_clock import recording_bpm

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
        self.assertEqual(desk.library.items["Hook"].bpm_label.get_text(), "97")
        self.assertEqual(desk.library.items["Other"].bpm_label.get_text(), "98")
        self.assertEqual(desk.songs[desk.loops["Hook"]["main"].source]["bpm"], 126)
        self.assertEqual(desk.songs["studio/full"]["bpm"], 99)
        # A replacement backing invalidates the review. Fall back to the Full edition.
        os.utime(backing, ns=(st.st_atime_ns, st.st_mtime_ns + 1000000000))
        desk.reload_songs()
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
        desk.jobs.close()  # Keep the real import poll from clearing the synthetic pending row.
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
        library.search.set_text("s")
        self.assertEqual([key for key, _ in visible()], ["Slow", "Fast", "Missing"])
        library.search.emit("activate")
        self.assertEqual(self.order(desk), ["Middle", "Slow"])
        library.search.set_text("")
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
        library = desk.library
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
        click(library.header, bpm, start)
        click(library.header, title, start)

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
            item["version"] = take["id"]
            self.assertFalse(d.audio.call("playing"))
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
        self.assertEqual(d.version_rack.active["dj.eq.low"].get_value(), 100)
        # Touching a displayed chain dial arms its persistent target in this version.
        d.set_screen("audio")
        d.window.present()
        d.window.get_window().raise_()
        d.midi_map.toggle.set_active(True)
        pump()
        face = d.chains_view.backing_chain.dials["dj.eq.low"]
        pointer("mousemove", *point(face, face.get_allocated_width() // 2, 16), "click", 1)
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
        pump()
        self.assertEqual(d.dj.controls["dj.eq.low"].get_value(), 112)
        self.assertNotIn("dj.eq.low", d.midi_map.maps.room)

    def test_prestaged_mix_skip_reuses_decoded_audio_and_never_blocks_on_background_work(self):
        import threading
        import desk as desk_mod
        from song_builder_desk_native_test import database

        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, KARAOKE_SONG_BUILDER_DB=str(directory / "takes.sqlite3")))
        self.enterContext(patch("desk.STATE", directory / "session.json"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.windows = self.enterContext(ExitStack())
        store, draft = database()
        sources = store.sources(draft["id"])
        takes = [
            store.save(dict(draft, name=f"Mix Node {n}",
                            performanceControls=[dict(id="dj.eq.low", value=80 + 10 * n)]), sources)
            for n in (1, 2, 3)
        ]

        decode_calls = []
        real_loader = desk_mod.load_backing_with_stems

        def counted_loader(song, path, *, stripped=False):
            decode_calls.append((song.get("builderVersion"), str(path), stripped))
            return real_loader(song, path, stripped=stripped)

        self.enterContext(patch("desk.load_backing_with_stems", side_effect=counted_loader))
        d = self.desk()
        q = d.playlist
        for take in takes:
            q.enqueue("fixture")
            q.entries[-1]["version"] = take["id"]

        def wait_ready(take, timeout=8.0):
            limit = time.monotonic() + timeout
            while not (d.ready and d.version_rack.scope == take["id"]) and time.monotonic() < limit:
                pump(.01)
            self.assertTrue(d.ready, d.info)
            self.assertEqual(d.version_rack.scope, take["id"], d.info)

        d.play.clicked()
        wait_ready(takes[0])

        # Wait until takes[1] is fully pre-staged (both version metadata AND decoded backing audio).
        limit = time.monotonic() + 8.0
        while time.monotonic() < limit:
            ver_fut = d._prestaged_versions.get((takes[1]["id"], d.two_player))
            aud_done = any(
                k[0] == f"built-{takes[1]['id']}" and fut.done()
                for k, fut in d._prestaged_audio.items()
            )
            if ver_fut is not None and ver_fut.done() and aud_done:
                break
            pump(.01)
        self.assertTrue(
            any(k[0] == f"built-{takes[1]['id']}" and fut.done() for k, fut in d._prestaged_audio.items()),
            "Next song audio should be pre-decoded before skipping",
        )

        # Saturate BOTH background pools (prestage_pool and bg_pool) to prove a busy background
        # compile or drum-hit analysis can never block skipping to the next song.
        unblock = threading.Event()
        self.addCleanup(unblock.set)
        for _ in range(2):
            d.prestage_pool.submit(unblock.wait, 10.0)
            d.bg_pool.submit(unblock.wait, 10.0)

        calls_before = len(decode_calls)
        t0 = time.monotonic()
        q.controls["next"].clicked()
        wait_ready(takes[1], timeout=1.5)
        elapsed = time.monotonic() - t0
        self.assertTrue(d.audio.call("playing"))
        self.assertLess(elapsed, 0.8, f"Pre-staged skip took too long: {elapsed:.2f}s")
        # Decoded audio came straight from _prestaged_audio without re-decoding takes[1].
        new_calls = [c for c in decode_calls[calls_before:] if c[0] == takes[1]["id"]]
        self.assertEqual(new_calls, [], f"Expected zero re-decodes on pre-staged skip, got {new_calls}")

        # Keyboard shortcuts Ctrl+Shift+Right / Ctrl+Shift+Left step through the mix even while
        # background pools remain blocked.
        d.window.set_focus(None)
        ev_next = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
        ev_next.keyval = Gdk.KEY_Right
        ev_next.state = Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK
        self.assertTrue(d.transport_key(d.window, ev_next))
        wait_ready(takes[2], timeout=3.0)
        self.assertEqual(q.current["version"], takes[2]["id"])

        ev_prev = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
        ev_prev.keyval = Gdk.KEY_Left
        ev_prev.state = Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK
        self.assertTrue(d.transport_key(d.window, ev_prev))
        wait_ready(takes[1], timeout=3.0)
        self.assertEqual(q.current["version"], takes[1]["id"])
        unblock.set()

    def test_continuous_barline_handoff_preserves_rhythm_and_bpm_toggle_locks_or_glides(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        sr = 48000

        def write_pulse_song(name, bpm, intro_s, n_bars, tail_s, amp):
            bar_s = 240.0 / bpm
            total_s = intro_s + n_bars * bar_s + tail_s
            downbeats = [intro_s + k * bar_s for k in range(n_bars + 1)]
            samples = np.zeros((int(round(total_s * sr)), 2), dtype="<i2")
            for k in range(n_bars):
                i0 = int(round(downbeats[k] * sr))
                i1 = min(len(samples), i0 + 480)  # crisp 10 ms downbeat click
                samples[i0:i1] = amp
            with wave.open(str(root / (name + ".wav")), "wb") as wav:
                wav.setparams((2, 2, sr, 0, "NONE", ""))
                wav.writeframes(samples.tobytes())
            return dict(
                id=name, title=name, label=name, track=name, bpm=bpm,
                beat_zero=intro_s, downbeats=downbeats,
                start=0.0, end=total_s, loop=False, rows={},
            )

        # SongA: 120 BPM (bar=2.0s), 0.30s intro, 3 bars (downbeats at 0.3, 2.3, 4.3, 6.3), 1.4s trailing fadeout tail.
        # SongB: 132 BPM, 0.45s leading silence before Bar 1 downbeat, 6 bars.
        songs = {
            "SongA": write_pulse_song("SongA", 120.0, 0.30, 3, 1.40, 12000),
            "SongB": write_pulse_song("SongB", 132.0, 0.45, 6, 0.50, 24000),
        }
        self.enterContext(patch("desk.STATE", root / "session.json"))
        self.enterContext(patch("desk.catalog", return_value=songs))
        self.enterContext(patch("desk.playback_files", side_effect=lambda s: (root / (s["id"] + ".wav"),) * 2))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.windows = self.enterContext(ExitStack())

        d = self.desk()
        self.assertTrue(d.bpm_follow_button.get_mapped())
        self.assertEqual(d.bpm_follow_button.get_name(), "transport.bpm_follow")

        # 1. Turn Auto-adjust BPM OFF -> Global BPM stays locked at 120 BPM across SongA -> SongB.
        d.bpm_follow_button.set_active(False)
        self.assertFalse(d.bpm_follow)
        d.tempo.set_value(120.0)

        q = d.playlist
        q.enqueue("SongA")
        q.enqueue("SongB")
        q.activate(q.entries[0]["id"], True)
        d.install()
        self.assertTrue(d.ready)
        self.assertTrue(d.audio.call("playing"))

        # Wait until SongB is pre-staged in _prestaged_audio.
        limit = time.monotonic() + 5.0
        while time.monotonic() < limit:
            if any(k[0] == "SongB" and fut.done() for k, fut in d._prestaged_audio.items()):
                break
            pump(.01)
        self.assertTrue(any(k[0] == "SongB" and fut.done() for k, fut in d._prestaged_audio.items()))

        # Render SongA up to t=4.8s (within 2 bars of exit barline at 6.3s), tick to arm native handoff.
        render(d, int(4.8 * sr))
        d.tick()
        self.assertIsNotNone(d._pending_handoff, "Expected native sample-exact barline handoff to be armed")
        self.assertAlmostEqual(d._pending_handoff["boundary"], 6.3, delta=0.01)
        self.assertAlmostEqual(d._pending_handoff["entry_offset"], 0.45, delta=0.01)

        # Render continuously across the 6.3s barline (from 4.8s -> 8.8s = 4.0s = 2 full bars at 120 BPM).
        chunk = render(d, int(4.0 * sr))
        self.assertTrue(d.audio.call("playing"), "Playback must stay continuous across song boundary")
        d.tick()
        self.assertEqual(q.current["song"], "SongB")
        self.assertAlmostEqual(d.tempo.get_value(), 120.0, delta=0.05)

        # Verify rhythm continuity on the actual rendered stereo PCM:
        # At 4.8s, next barline is 1.5s later (6.3s -> SongB Bar 1 at amp=24000),
        # and SongB Bar 2 lands exactly 2.0s after that (3.5s into chunk = 168000 samples)!
        mono = np.abs(chunk[0])
        bar1_at = int(1.5 * sr)
        bar2_at = int(3.5 * sr)
        # Immediately before bar1 (trailing end of SongA Bar 3): quiet (< 0.05), then SongB Bar 1 hits!
        self.assertLess(float(mono[bar1_at - 400 : bar1_at - 40].max()), 0.05)
        self.assertGreater(float(mono[bar1_at - 64 : bar1_at + 600].max()), 0.4)
        # SongB Bar 2 hits exactly 1 bar (2.000s at locked 120 BPM) later!
        peak1 = bar1_at - 64 + int(np.argmax(mono[bar1_at - 64 : bar1_at + 600]))
        peak2 = bar2_at - 400 + int(np.argmax(mono[bar2_at - 400 : bar2_at + 600]))
        self.assertAlmostEqual((peak2 - peak1) / sr, 2.0, delta=0.02)

        # 2. Now turn Auto-adjust BPM ON -> smoothly glides Global BPM from 120 -> 132 BPM!
        d.bpm_follow_button.set_active(True)
        self.assertTrue(d.bpm_follow)
        self.assertIsNotNone(d._tempo_ramp)
        seen = [d.tempo.get_value()]
        for _ in range(12):
            render(d, int(0.5 * sr))
            d.tick()
            seen.append(d.tempo.get_value())
        # Smooth monotonic rise from 120.0 -> 132.0 (intermediate values strictly between 120 and 132)
        self.assertTrue(any(120.5 < b < 131.5 for b in seen), f"Expected smooth BPM glide, got {seen}")
        self.assertAlmostEqual(d.tempo.get_value(), 132.0, delta=0.1)
        self.assertIsNone(d._tempo_ramp)

    def test_skipping_between_similar_bpm_built_songs_never_spikes_to_room_tempo(self):
        from song_builder_desk_native_test import database

        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, KARAOKE_SONG_BUILDER_DB=str(directory / "takes.sqlite3")))
        self.enterContext(patch("desk.STATE", directory / "session.json"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.windows = self.enterContext(ExitStack())

        store, draft = database()
        base_sources = store.sources(draft["id"])

        def save_at_bpm(name, bpm):
            bar_s = 240.0 / bpm
            sources = {}
            for k, src in base_sources.items():
                s = dict(src)
                n_bars = len(s["bars"])
                s["bars"] = [i * bar_s for i in range(n_bars)]
                sources[k] = s
            return store.save(dict(draft, name=name), sources)

        song_a = save_at_bpm("Similar BPM A", 136.0)
        song_b = save_at_bpm("Similar BPM B", 135.2)

        d = self.desk()
        # Room starts at 120 BPM before loading the ~136 BPM songs.
        d.tempo.set_value(120.0)
        q = d.playlist
        for take in (song_a, song_b):
            q.enqueue("fixture")
            q.entries[-1]["version"] = take["id"]

        def wait_ready(take):
            limit = time.monotonic() + 8.0
            while not (d.ready and d.version_rack.scope == take["id"]) and time.monotonic() < limit:
                pump(.01)
            self.assertTrue(d.ready, d.info)
            self.assertEqual(d.version_rack.scope, take["id"], d.info)

        d.play.clicked()
        wait_ready(song_a)
        self.assertAlmostEqual(d.tempo.get_value(), 136.0, delta=0.1)

        # Record EVERY tempo ever sent to the native engine while skipping song_a -> song_b!
        sent_bpms = []
        orig_call = d.audio.call

        def spy_call(name, *args):
            if name == "tempo":
                sent_bpms.append(float(args[0]))
            return orig_call(name, *args)

        d.audio.call = spy_call
        q.controls["next"].clicked()
        wait_ready(song_b)
        self.assertTrue(all(134.5 <= b <= 136.5 for b in sent_bpms),
                        f"BPM spiked outside [134.5, 136.5] during skip: {sent_bpms}")

        # Also verify with Auto-adjust BPM OFF: skipping back keeps tempo locked with zero 120 BPM spike!
        d.bpm_follow_button.set_active(False)
        d.tempo.set_value(135.2)
        sent_bpms.clear()
        q.controls["previous"].clicked()
        wait_ready(song_a)
        self.assertTrue(all(134.5 <= b <= 136.5 for b in sent_bpms),
                        f"BPM spiked with bpm_follow=False: {sent_bpms}")
        self.assertAlmostEqual(d.tempo.get_value(), 135.2, delta=0.05)

    def test_activate_entry_reuses_compiled_version_even_after_disk_oke_changes(self):
        """Double-clicking a compiled playlist row must not re-run play_edits()
        ('Preparing arrangement…') just because the .oke file changed on disk;
        it must only recompile when the row's own text was edited or has no build."""
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, KARAOKE_SONG_BUILDER_DB=str(directory / "takes.sqlite3")))
        self.enterContext(patch("desk.STATE", directory / "session.json"))
        self.enterContext(patch("desk.catalog", return_value={
            "alpha": dict(id="alpha", title="Alpha", artist="", bpm=110.0,
                          start=0.0, end=8.0, downbeats=[0.0, 2.0, 4.0, 6.0, 8.0],
                          beats=[i * 0.5 for i in range(17)], track=""),
        }))
        self.enterContext(patch.object(DeskAudio, "resources"))
        self.windows = self.enterContext(ExitStack())

        d = self.desk()
        song_a = "alpha"
        comp = d.compose_view
        q = d.playlist

        built_text = "A leads Alpha.full\n  drums = -2 dB\n"
        disk_text_edited = "A leads Alpha.full\n  drums = -4 dB\n"
        piece_key = "oke:Continuous Mix/alpha.oke"

        d.versions.details["ver-alpha-1"] = dict(lead=song_a, text=built_text, sources=[song_a])
        comp.catalog.works[piece_key] = dict(
            path=Path("alpha.oke"), title="Alpha", version=None, text=disk_text_edited, song=song_a,
        )

        item = q.enqueue(song_a, version="ver-alpha-1", piece=piece_key, title="Alpha", text=built_text)
        # External disk edit makes _entry_dirty True, yet version matches pieceText!
        self.assertTrue(comp._entry_dirty(item))
        self.assertFalse(comp._entry_needs_compile(item))

        with patch.object(comp, "play_edits", wraps=comp.play_edits) as play_edits, \
                patch.object(q, "activate") as activate:
            self.assertTrue(comp.activate_entry(item["id"]))
            play_edits.assert_not_called()
            activate.assert_called_once_with(item["id"], True)

        # Actually editing the row's pieceText in the editor invalidates its compiled version.
        item["pieceText"] = "A leads Alpha.full\n  drums = -6 dB\n"
        self.assertTrue(comp._entry_needs_compile(item))
        with patch.object(comp, "play_edits", return_value=True) as play_edits:
            self.assertTrue(comp.activate_entry(item["id"]))
            play_edits.assert_called_once_with(replace_id=item["id"])

        # An uncached row whose disk work is now cached matching its text adopts that version directly.
        comp.catalog.works[piece_key]["version"] = "ver-alpha-2"
        d.versions.details["ver-alpha-2"] = dict(lead=song_a, text=disk_text_edited, sources=[song_a])
        item2 = q.enqueue(song_a, version="", piece=piece_key, title="Alpha", text=disk_text_edited)
        self.assertFalse(comp._entry_needs_compile(item2))
        self.assertEqual(item2["version"], "ver-alpha-2")

    @unittest.skipUnless(os.environ.get("KARAOKE_TEST_INSTALLED_PLAYLIST"), "requires installed recordings")
    def test_installed_library(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("desk.STATE", Path(directory) / "session.json"))
        self.windows = self.enterContext(ExitStack())
        desk = self.desk()
        desk.library.rows.select_row(desk.library.items["Blue Monday"])
        pump(.1)
        width = desk.window.get_allocated_width()
        self.assertLess(desk.mic_mix.get_allocated_width(), width * .2)
        self.assertEqual(desk.mic_mix.translate_coordinates(desk.window, 0, 0), (0, 0))
        view = desk.compose_view
        columns = (desk.mic_mix, desk.library, view.editor)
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
