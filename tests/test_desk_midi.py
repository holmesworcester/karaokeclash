"""Exercise the desk UI, two hot-plugged JACK controllers and the actual 48 kHz return."""
import ctypes as C
import json
import sys
import os
from pathlib import Path
from threading import Event as ThreadEvent
import subprocess
import tempfile
import time
import unittest
import warnings
import wave

import cairo
from unittest.mock import Mock, patch

import numpy as np

from desk import Desk, Gtk, GLib, TAL_VOCODER
from desk_audio import DeskAudio, FP
from audio import decode as decode_audio
from desk_midi import decode, Mappings, MidiInput
from midi_map_ui import MidiMap, WidgetControl
from tal_pad import TalPad


def setUpModule():
    warnings.filterwarnings("ignore", category=DeprecationWarning, module=r"gi\.events")


def pump(seconds):
    end = time.monotonic() + seconds
    ctx = GLib.MainContext.default()
    while time.monotonic() < end:
        ctx.iteration(False)
        time.sleep(.0005)


def until(predicate, why, timeout=4):
    end = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > end:
            raise AssertionError(why)
        pump(.005)


def shown(chain, wanted):
    """The widgets on this chain in the audio view."""
    def walk(w):
        yield w
        if isinstance(w, Gtk.Container):
            for child in w.get_children():
                yield from walk(child)
    return [w for w in walk(chain.strip) if wanted(w)]


class Controller:
    """A real JACK source and optional mic tone/desk recorder, on the test graph only."""
    callback = C.CFUNCTYPE(C.c_int, C.c_uint, C.c_void_p)

    def __init__(self, lib, name, sound=False):
        self.lib, self.name = lib, name
        ptr, string, frames = C.c_void_p, C.c_char_p, C.c_uint
        for key, restype, args in (
            ("client_open", ptr, [string, frames, ptr]), ("client_close", C.c_int, [ptr]),
            ("port_register", ptr, [ptr, string, string, C.c_ulong, C.c_ulong]),
            ("set_process_callback", C.c_int, [ptr, self.callback, ptr]), ("activate", C.c_int, [ptr]),
            ("port_get_buffer", ptr, [ptr, frames]), ("port_connected_to", C.c_int, [ptr, string]),
            ("midi_clear_buffer", None, [ptr]),
            ("midi_event_write", C.c_int, [ptr, frames, string, C.c_size_t]), ("get_time", C.c_uint64, []),
        ):
            f = getattr(lib, "jack_" + key)
            f.argtypes, f.restype = args, restype
        self.client = lib.jack_client_open(name.encode(), 1, None)
        assert self.client, "private JACK graph unavailable"
        def port(label, kind, flags):
            result = lib.jack_port_register(self.client, label, kind, flags, 0)
            assert result, label
            return result
        self.midi = port(b"keys", b"8 bit raw midi", 2)
        self.send_queue, self.sent, self.blocks = [], [], []
        if sound:
            self.tone = port(b"tone", b"32 bit float mono audio", 2)
            self.returned = port(b"capture", b"32 bit float mono audio", 1)
        # A 375 Hz tone has exactly two periods per 256-frame callback.
        wave = (.4*np.sin(np.arange(65536)*2*np.pi/128)).astype("f4")

        @self.callback
        def process(n, _):
            data = lib.jack_port_get_buffer(self.midi, n)
            lib.jack_midi_clear_buffer(data)
            if self.send_queue:
                msg = self.send_queue.pop(0)
                assert lib.jack_midi_event_write(data, 0, msg, 3) == 0
                self.sent.append(lib.jack_get_time())
            if sound:
                C.memmove(lib.jack_port_get_buffer(self.tone, n), wave.ctypes.data, 4*n)
                pcm = C.string_at(lib.jack_port_get_buffer(self.returned, n), 4*n)
                self.blocks.append((lib.jack_get_time(), np.frombuffer(pcm, dtype="f4")))
            return 0

        self.process = process
        assert lib.jack_set_process_callback(self.client, process, None) == 0
        assert lib.jack_activate(self.client) == 0

    def send(self, *msg):
        sent = len(self.sent)
        self.send_queue.append(bytes(msg))
        until(lambda: len(self.sent) > sent, "virtual controller didn't transmit")
        return self.sent[-1]

    def close(self):
        if self.client:
            self.lib.jack_client_close(self.client)
            self.client = None


class MidiMapping(unittest.TestCase):
    def test_later_dj_and_mic_controls_join_by_name_and_unavailable_mappings_can_be_cleared(self):
        window = Gtk.Window()
        self.addCleanup(window.destroy)
        box = Gtk.Box()
        window.add(box)
        window.show_all()
        ui = MidiMap(window, {}, lambda: None, Mock())
        self.addCleanup(ui.close)
        ui.maps.mode(True)
        for key in ("dj.eq.low", "dj.filter", "mic.3.volume"):
            knob = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 200, 1)
            knob.set_name(key)
            box.add(knob)
            knob.show()
            self.assertIs(ui.maps.controls[key].w, knob)
            ui.select(key)
            ui.maps.event(decode("surface", 0xb0, 7, 0), 0)
        ui.maps.mode(False)
        ui.maps.event(decode("surface", 0xb0, 7, 127), .1)
        ui.maps.advance(.2)
        self.assertTrue(all(c.w.get_value() == 200 for c in ui.maps.controls.values()))
        knob.destroy()
        self.assertNotIn("mic.3.volume", ui.maps.controls)
        self.assertIn("mic.3.volume", ui.target_rows)
        ui.select("mic.3.volume")
        ui.clear.clicked()
        self.assertNotIn("mic.3.volume", ui.maps.entries)
        self.assertNotIn("mic.3.volume", ui.target_rows)

    def test_relative_ticks_repeat_an_action_and_absolute_cc_needs_a_release(self):
        button = Gtk.Button()
        clicks = []
        button.connect("clicked", lambda _: clicks.append(1))
        maps = Mappings({}, lambda: None)
        maps.controls["transport.next_bar"] = WidgetControl(button)
        cc = lambda value: decode("Encoder", 0xb0, 41, value)
        maps.mode(True)
        maps.armed = "transport.next_bar"
        maps.event(cc(1), 0)
        maps.mode(False)
        entry = maps.entries["transport.next_bar"]
        entry["mode"] = "twos"
        for raw in (1, 1, 127, 1):
            maps.event(cc(raw), 1)
        self.assertEqual(len(clicks), 3)
        entry["mode"] = "absolute"
        for raw in (127, 126, 0, 126):
            maps.event(cc(raw), 2)
        self.assertEqual(len(clicks), 5)

    def test_events_follow_frame_offsets_while_a_new_port_is_connecting(self):
        lib = Mock()
        midi = MidiInput(lib)
        self.addCleanup(midi.shutdown)
        midi.sources = {"Keys": b"Keys", "Knobs": b"Knobs"}
        midi.handle = 123
        started, finish = ThreadEvent(), ThreadEvent()
        self.addCleanup(finish.set)
        def scan(handle):
            started.set()
            finish.wait(3)
            return 0
        lib.desk_midi_scan.side_effect = scan
        midi.scan()
        self.assertTrue(started.wait(1))
        bursts = {b"Keys": [(980, 910, 60)], b"Knobs": []}
        def read(handle, port, buf, capacity):
            messages = bursts.pop(port, [])
            # The period ends mid-drain. The first poll must keep its original cutoff.
            lib.desk_midi_now.return_value = 1030
            for i, (when, received, note) in enumerate(messages):
                buf[i].when, buf[i].cycle_end, buf[i].received = when, 1000, received
                buf[i].data[:] = (0x90, note, 96)
            return len(messages)
        lib.desk_midi_read.side_effect = read
        lib.desk_midi_now.return_value = 990
        self.assertEqual(midi.read()[0], [])
        bursts[b"Knobs"] = [(940, 995, 64)]
        lib.desk_midi_now.return_value = 1030
        result, lost = midi.read()
        self.assertEqual([event.source[3] for _, event in result], [64, 60])
        self.assertFalse(lost)
        self.assertFalse(finish.is_set())

    def test_transport_harmony_bindings_move_to_the_original_mic(self):
        entry = dict(source=["Pedal", 1, "note", 44], mode="toggle", min=0, max=1)
        session = dict(midi_mappings={"desk.harmony_mix": entry, "desk.lead_vocal_mode": entry,
                                      "mic.4.vocal_mode": dict(entry, source=["Pedal", 1, "note", 52])})
        maps = Mappings(session, lambda: None)
        self.assertEqual(set(maps.entries), {"mic.4.harmony_mix", "mic.4.vocal_mode"})
        self.assertEqual(maps.entries["mic.4.harmony_mix"]["source"][-1], 44)
        self.assertEqual(maps.entries["mic.4.vocal_mode"]["source"][-1], 52)

    def test_relative_encodings_reverse_range_and_saved_data(self):
        fader = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 127, 1)
        session = {"midi_mappings": {"bad": {"source": []}}}
        maps = Mappings(session, lambda: None)
        maps.controls["mic.1.volume"] = WidgetControl(fader)
        cc = lambda value: decode("EQ", 0xb2, 12, value)
        maps.mode(True)
        maps.armed = "mic.1.volume"
        maps.event(cc(1), 0)
        maps.mode(False)
        entry = maps.entries["mic.1.volume"]
        self.assertNotIn("bad", maps.entries)
        self.assertEqual(entry["source"], ["EQ", 3, "cc", 12])
        for mode, up, down in (("twos", 1, 127), ("offset", 65, 63), ("sign", 1, 65)):
            entry.update(mode=mode, min=.8, max=.2)
            fader.set_value(64)
            for v in [up]*8 + [down]*3:
                maps.event(cc(v), 1)
            maps.advance(1.1)
            self.assertAlmostEqual(fader.get_value(), 59)
            for _ in range(200):
                maps.event(cc(up), 2)
            maps.advance(2.1)
            self.assertAlmostEqual(fader.get_value(), .2*127)


@unittest.skipUnless(os.environ.get("PIPEWIRE_RUNTIME_DIR") and os.environ.get("KARAOKE_TEST_MIDI"),
                     "requires the private test-desk-midi graph")
class VirtualDesk(unittest.TestCase):
    def test_new_port_begins_delivery_when_the_desk_admits_it(self):
        lib = C.CDLL(os.environ["KARAOKE_DESK_ENGINE"])
        keyboard = Controller(lib, "Startup keys")
        self.addCleanup(keyboard.close)
        midi = MidiInput(lib)
        self.addCleanup(midi.shutdown)
        midi.scan()
        until(lambda: midi.scan_job.done(), "discovery did not connect the input")
        keyboard.send(0x90, 61, 90)
        pump(.04)
        midi.collect_scan()
        self.assertIn("Startup keys:keys", midi.sources)
        self.assertFalse(midi.read()[0])
        self.assertFalse(midi.read()[0], "startup backlog replayed after admission")
        keyboard.send(0x90, 62, 90)
        seen = []
        def received():
            seen.extend(e.source[3] for _, e in midi.read()[0])
            return bool(seen)
        until(received, "admitted port did not deliver a note")
        self.assertEqual(seen, [62])

    def test_learn_play_hotplug_and_restart_with_audio(self):
        with patch("desk.catalog", return_value={}), patch.object(DeskAudio, "resources"):
            self.exercise()

    def test_tal_pad_drags_change_the_recorded_voice_on_one_mic(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("desk.STATE", root / "session.json"))
        guide = Path(__file__).resolve().parents[1] / "linux-four/homer-preview.flac"
        song = dict(id="pad", title="Pad", label="Pad", track="pad", start=0, end=2,
                    loop=True, bpm=120, rows={}, score=dict(events=[[0, [60]]], duration=2))
        with patch("desk.catalog", return_value={"pad": song}), patch.object(DeskAudio, "resources"):
            desk = Desk()
        self.addCleanup(desk.window.destroy)
        desk.open_audio = lambda: True  # Render the desk return synchronously.
        desk.strips[0].update(anchor="pad", vocal_mode="off")
        desk.voice(0, TAL_VOCODER)
        window = desk.window
        pump(.15)
        pad, = shown(desk.chains_view.mic_chains[0], lambda w: isinstance(w, TalPad))
        self.assertTrue(pad.get_mapped())
        x, y = pad.translate_coordinates(window, 0, 0)
        _, wx, wy = window.get_window().get_origin()
        left, top, width, height = pad.bounds()

        def point(edge, singer):
            return [str(round(wx+x+left+width*edge)), str(round(wy+y+top+height*(1-singer)))]

        def mouse(*args):
            subprocess.run(["xdotool", *args], check=True)
            pump(.05)

        voice = decode_audio(guide, 1, start=.4, seconds=1.8, floating=True)
        desk.audio.call("sample", 0, voice.ctypes.data_as(FP), len(voice))

        def listen():
            desk.audio.call("hear", 0, 0)
            self.assertTrue(desk.audio.call("hearing", 0))
            left, right = np.zeros((2, 96000), "f4")
            desk.audio.call("render", None, left.ctypes.data_as(FP), right.ctypes.data_as(FP), len(left))
            self.assertFalse(desk.audio.call("hearing", 0))
            self.assertGreater(left.std(), .001)
            return left

        mouse("mousemove", *point(0, 0), "mousedown", "1")
        saw = listen()
        mouse("mousemove", *point(1, 0))
        edge = listen()
        self.assertGreater(np.std(edge-saw), .15*saw.std())
        mouse("mousemove", *point(1, 1), "mouseup", "1")
        panel = desk.tal_panels[0]
        values = {p.name: panel.value(i) for i, p in enumerate(panel.params)}
        self.assertAlmostEqual(values[b"pulsevolume"], .60)
        self.assertAlmostEqual(values[b"noisevolume"], .38)
        self.assertAlmostEqual(values[b"harmonics"], .35)
        self.assertEqual(desk.strips[0]["tal_source_level"], 70)
        self.assertEqual(desk.strips[0]["vocoder"][0], 22)
        self.assertGreater(np.std(listen()-edge), .01)
        mouse("key", "Left")
        self.assertAlmostEqual(pad.position()[0], .95, delta=.002)
        self.assertEqual(desk.strips[0]["tal_source_level"], 70)
        self.assertEqual(desk.strips[1]["tal_params"], {})
        self.assertEqual(desk.strips[1]["tal_source_level"], 0)
        desk.voice(0, 1)
        self.assertFalse(shown(desk.chains_view.mic_chains[0], lambda w: isinstance(w, TalPad)))

    def test_mics_open_with_the_desk_and_return_after_the_interface_is_replugged(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("desk.STATE", Path(directory) / "session.json"))
        with patch("desk.catalog", return_value={}), patch.object(DeskAudio, "resources"):
            desk = Desk()
        self.addCleanup(desk.window.destroy)
        lib = C.CDLL(desk.audio.lib._name)
        desk.keep_mics_connected()
        self.assertTrue(desk.audio.opened, desk.info)
        self.assertFalse(desk.mic_connected(0))

        def plugged():
            desk.keep_mics_connected()
            pump(.05)
            return desk.mic_connected(0) and desk.audio.call("peak", 0) > .01

        # The interface name is what the desk recognizes as an M-series MOTU.
        interface = Controller(lib, "MOTU M4 In", sound=True)
        until(lambda: (desk.keep_mics_connected(), pump(.05), desk.mic_connected(0))[2],
              "a late interface did not reach the mic")
        # While stopped, connected mics remain silent and unmetered.
        pump(.08)
        self.assertEqual(desk.audio.call("peak", 0), 0)
        desk.play_pause()
        until(plugged, "a playing desk did not pick up the mic")
        interface.close()
        until(lambda: desk.audio.call("peak", 0) < .001, "an unplugged mic kept its level")
        desk.keep_mics_connected()
        interface = Controller(lib, "MOTU M4 In", sound=True)
        self.addCleanup(interface.close)
        until(plugged, "a replugged interface stayed silent")
        desk.mic_mix.mutes[0].set_active(True)
        self.assertGreater(desk.audio.call("peak", 0), .01, "mute hid the input level")

    def test_session_log_explains_dropouts_and_records_the_scene(self):
        import session_log
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("desk.STATE", directory / "session.json"))
        with patch("desk.catalog", return_value={}), patch.object(DeskAudio, "resources"):
            desk = Desk()
        self.addCleanup(desk.window.destroy)
        for n in range(session_log.KEEP + 3):
            (directory / f"session-20200101-0000{n:02}-1.jsonl").touch()
        (directory / "notes.jsonl").touch()
        log = session_log.SessionLog(desk, directory)
        self.assertEqual(len(list(directory.glob("session-*.jsonl"))), session_log.KEEP)
        self.assertTrue((directory / "notes.jsonl").exists())
        rows = lambda event: [r for r in map(json.loads, log.path.read_text().splitlines()) if r["event"] == event]
        desk.keep_mics_connected()
        pump(.3)
        log.poll()
        pump(.3)
        started = len([r for r in rows("problem") if r["kind"] == "dropout"])

        # Hold up the real audio thread, as an overloaded machine does.
        holder = subprocess.Popen([sys.executable, "-c",
            "import os,signal,sys,time; p=int(sys.argv[1]); os.kill(p,signal.SIGSTOP); time.sleep(.15); os.kill(p,signal.SIGCONT)",
            str(os.getpid())])
        holder.wait()
        pump(.2)
        desk.mic_mix.mutes[1].set_active(True)
        desk.tempo.set_value(101)
        log.poll()
        dropouts = [r for r in rows("problem") if r["kind"] == "dropout"][started:]
        self.assertEqual(len(dropouts), 1)
        row = dropouts[0]
        self.assertEqual(row["cause"], "audio held up")
        self.assertGreater(row["longest_gap_ms"], 100)
        self.assertLess(row["slowest_ms"], 100)
        self.assertEqual(row["scene"]["muted"], ["Gold"])
        self.assertEqual(row["scene"]["bpm"], 101)
        self.assertGreater(row["cores"], 0)
        self.assertEqual(set(row["memory_pages_scanned"]), {"reclaim", "compaction"})
        # The singers' screen reports once a second. One slow spell is one problem, however long it lasts.
        report = dict(fps=60, worst=18.2, gpu=3.1, level=0, theme="toms")
        desk.stage_show.reports.extend([report, dict(report, fps=22), dict(report, fps=30), report, dict(report, worst=240.)])
        log.poll()
        slow = [r for r in rows("problem") if r["kind"] == "screen slow"]
        self.assertEqual([(r["fps"], r["longest_frame_ms"], r["theme"]) for r in slow], [(22, 18.2, "toms"), (60, 240., "toms")])
        log.stats()
        self.assertEqual(rows("stats")[-1]["screen"], dict(seconds=5, average_fps=46.4, lowest_fps=22, slow_seconds=3,
                                                           longest_frame_ms=240., theme="toms"))
        log.stats()
        self.assertEqual(rows("stats")[-1]["screen"], {})
        # rtkit hands out real-time priority with an extra flag beside the policy.
        for policy, expected in ((os.SCHED_RR | os.SCHED_RESET_ON_FORK, True), (os.SCHED_OTHER, False)):
            with patch("session_log.os.sched_getscheduler", return_value=policy):
                self.assertIs(session_log.realtime(), expected)
        self.assertEqual(rows("change")[-1]["muted"], ["Gold"])

        # A lasting condition is one problem until it clears.
        real = desk.audio.call
        with patch.object(desk.audio, "call", lambda name, *a: 1. if name == "peak" and a[0] == 2 else real(name, *a)):
            log.poll()
            log.poll()
        log.poll()
        self.assertEqual(sum(r["kind"] == "Green mic clipping" for r in rows("problem")), 1)
        self.assertEqual(sum(r["kind"] == "Green mic clipping" for r in rows("resolved")), 1)
        log.close()
        self.assertTrue(rows("busiest")[0]["processes"])
        end = rows("end")[0]
        self.assertGreaterEqual(end["problems"]["dropout"], 1)
        self.assertEqual(end["mic_peaks"][2], 1)

    def exercise(self):
        desk = Desk()
        self.addCleanup(desk.window.destroy)
        ui = desk.midi_map
        lib = C.CDLL(desk.audio.lib._name)
        keyboard = Controller(lib, "Virtual keyboard", sound=True)
        self.addCleanup(keyboard.close)
        desk.voice(0, TAL_VOCODER)
        # The sample-by-sample gain check uses the keyboard tone as its phase reference.
        desk.mic_mix.studio.set_active(True)  # Exact levels in, exact levels out.
        desk.vocal_modes[0].set_active_id("off")
        desk.ceiling.set_value(-1)
        ui.maps.controls["mic.1.compressor.enabled"].w.set_active(False)
        pump(.15)
        ceiling, = shown(desk.chains_view.backing_chain, lambda w: w.get_name() == "master.ceiling")
        gain, = shown(desk.chains_view.mic_chains[0], lambda w: w.get_name() == "mic.1.tal_source_level")
        mute = desk.mic_mix.mutes[0]

        def click(w):
            window = w.get_toplevel()
            self.assertTrue(w.get_mapped(), w.get_name())
            point = w.translate_coordinates(window, w.get_allocated_width()//2, w.get_allocated_height()//2)
            _, left, top = window.get_window().get_origin()
            subprocess.run(["xdotool", "mousemove", str(left+point[0]), str(top+point[1]), "click", "1"], check=True)
            pump(.03)

        def shortcut():
            subprocess.run(["xdotool", "key", "ctrl+m"], check=True)
            pump(.04)

        def bind(w, controller, *msg):
            click(w)
            until(lambda: ui.maps.armed == w.get_name(), "Could not arm " + w.get_name())
            controller.send(*msg)
            until(lambda: ui.maps.armed is None, "MIDI learn timed out")
            entry = ui.maps.entries[w.get_name()]
            self.assertEqual(entry["source"][0], controller.name + ":keys")
            self.assertIn(controller.name, ui.source.get_text())

        shortcut()
        self.assertTrue(ui.maps.learning)
        until(lambda: len(ui.input.sources) == 1, "keyboard was not discovered")
        # The first mapped route must work before the I/O dialog has ever opened.
        ui.targets.set_active_id("audio.route.1")
        keyboard.send(0xb0, 11, 127)
        until(lambda: ui.maps.armed is None, "route learn timed out")
        shortcut()
        keyboard.send(0xb0, 11, 127)
        until(lambda: desk.routes[0] == "Virtual keyboard:tone", "first MIDI route never opened audio")
        desk.route(4, "Virtual keyboard:capture")
        self.assertTrue(desk.mic_connected(0), desk.info)

        def face():
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, gain.get_allocated_width(), gain.get_allocated_height())
            gain.draw(cairo.Context(surface))
            return bytes(surface.get_data())

        plain = face()
        shortcut()
        self.assertNotEqual(face(), plain, "rotary dial is missing its learn-mode highlight")
        desk.tab_compose.clicked()
        imports = ui.maps.controls["library.import"].w
        imports.set_active(True)
        desk.jobs.options.set_expanded(True)
        pump(.25)
        click(desk.jobs.custom)
        self.assertEqual(ui.maps.armed, "library.custom_import")
        self.assertFalse(desk.jobs.custom.get_active())
        desk.jobs.options.set_expanded(False)
        imports.set_active(False)
        pump(.2)
        bind(mute, keyboard, 0x90, 60, 100)
        self.assertFalse(mute.get_active(), "learning a mute must leave the sound alone")
        ui.mode.set_active_id("momentary")
        desk.tab_audio.clicked()
        pump(.15)
        bind(gain, keyboard, 0xb0, 1, 127)
        self.assertEqual(gain.get_value(), 0)
        eq = Controller(lib, "Virtual EQ", sound=True)
        self.addCleanup(eq.close)
        until(lambda: len(ui.input.sources) == 2, "second MIDI device was not discovered")
        # The same audio-route binding also sees new audio ports while its dialog is closed.
        route_widget = ui.maps.controls["audio.route.1"]
        self.assertTrue(route_widget.available())
        self.assertIn("Virtual EQ:tone", [row[1] for row in route_widget.w.get_model()])
        # Reproduce a real JACK connection failure between enumeration and selection.
        transient = Controller(lib, "Transient input", sound=True)
        self.addCleanup(transient.close)
        until(lambda: "Transient input:tone" in desk.audio.ports(True), "test input was not published")
        desk.session["routes"][0] = "Transient input:tone"
        desk.refresh_route(0)
        self.assertEqual(route_widget.w.get_active_id(), "Virtual keyboard:tone")
        transient.close()
        until(lambda: "Transient input:tone" not in desk.audio.ports(True), "test input did not disappear")
        self.assertTrue(route_widget.w.set_active_id("Transient input:tone"))
        self.assertIn("Could not connect Transient input:tone", desk.info)
        self.assertEqual(route_widget.w.get_active_id(), "Virtual keyboard:tone")
        self.assertTrue(lib.jack_port_connected_to(keyboard.tone, b"Karaoke Playground 4:mic_1"))
        transient = Controller(lib, "Transient input", sound=True)
        self.addCleanup(transient.close)
        until(lambda: "Transient input:tone" in desk.audio.ports(True), "test input was not published")
        desk.refresh_route(0)
        self.assertEqual(route_widget.w.get_active_id(), "Virtual keyboard:tone")
        route_widget.w.set_active_id("Transient input:tone")
        until(lambda: lib.jack_port_connected_to(transient.tone, b"Karaoke Playground 4:mic_1"), "returning input did not connect")
        route_widget.w.set_active_id("Virtual keyboard:tone")
        transient.close()
        bind(ceiling, eq, 0xe0, 0, 0)
        shortcut()
        self.assertFalse(ui.maps.learning)
        desk.play_pause()
        samples = lambda: np.concatenate([block for _, block in keyboard.blocks[-8:]])
        rms = lambda: float(np.mean(samples()**2)**.5)
        self.assertLess(rms(), 1e-6)
        eq.send(0xb0, 1, 127)
        pump(.08)
        self.assertEqual(gain.get_value(), 0, "devices with the same CC must stay independent")
        changed = []
        gain.connect("value-changed", lambda w: changed.append((lib.jack_get_time(), w.get_value())))
        emitted = keyboard.send(0xb0, 1, 127)
        until(lambda: gain.get_value() >= 99.99, "mod wheel did not reach the wet/dry mixer")
        pump(.12)
        full = rms()
        self.assertTrue(.26 < full < .30, full)
        self.assertTrue(any(0 < value < 100 for _, value in changed), changed)
        dispatch_ms = (changed[0][0]-emitted)/1000
        swept = [block for t, block in keyboard.blocks if t >= emitted]
        capture = np.concatenate(swept)
        with wave.open("build/evidence/midi-mod-wheel.wav", "wb") as wav:
            wav.setparams((1, 2, 48000, 0, "NONE", ""))
            wav.writeframes(np.rint(capture*32767).astype("<i2").tobytes())
        # At the crests, divide out the known 375 Hz carrier and measure gain
        # jumps between adjacent samples, including audio period boundaries.
        phase = .4*np.sin(np.arange(len(capture))*2*np.pi/128)
        crests = (abs(phase[:-1]) > .30) & (abs(phase[1:]) > .30)
        gain_step = float(np.max(abs(capture[1:][crests]/phase[1:][crests] -
                                     capture[:-1][crests]/phase[:-1][crests])))
        self.assertLess(gain_step, .008, "audible gain step in the MIDI sweep")
        response = next(t for t, block in keyboard.blocks if t >= emitted and np.max(abs(block)) > .01)
        audio_ms = (response-emitted)/1000

        eq.send(0xe0, 0, 0)
        until(lambda: desk.ceiling.get_value() == -24, "pitch bend did not lower the limiter")
        pump(.16)
        limited = rms()
        self.assertTrue(.04 < limited < .05, limited)
        eq.send(0xe0, 127, 127)
        until(lambda: desk.ceiling.get_value() == -1, "pitch bend did not reach full range")
        pump(.85)
        keyboard.send(0x90, 60, 99)
        until(mute.get_active, "note on did not mute")
        pump(.08)
        muted = rms()
        self.assertLess(muted, 1e-7)
        keyboard.send(0x90, 60, 0)
        until(lambda: not mute.get_active(), "zero velocity did not release")
        pump(.08)
        self.assertGreater(rms(), .26)

        keyboard.send(0x90, 60, 99)
        until(mute.get_active, "second note press did not mute")
        keyboard.send(0xb1, 123, 0)
        pump(.03)
        self.assertTrue(mute.get_active(), "another channel released this key")
        keyboard.send(0xb0, 123, 0)
        until(lambda: not mute.get_active(), "All Notes Off left a gate held")

        # Repeat one recorded vocal through the real Hear path at two wheel positions.
        desk.route(0, "")
        recording = Path(__file__).resolve().parents[1]/"linux-four/homer-preview.flac"
        voice = .6*decode_audio(recording, 1, start=.4, seconds=1.8, floating=True)
        desk.audio.call("sample", 0, voice.ctypes.data_as(FP), len(voice))
        def phrase(value):
            keyboard.send(0xb0, 1, value)
            until(lambda: abs(gain.get_value()-100*value/127) < .01, "wheel did not settle")
            pump(.08)
            first = len(keyboard.blocks)
            desk.audio.call("hear", 0, 0)
            self.assertTrue(desk.audio.call("hearing", 0))
            until(lambda: not desk.audio.call("hearing", 0), "recording did not finish")
            pump(.06)
            return np.concatenate([block for _, block in keyboard.blocks[first:]])
        loud, soft = phrase(127), phrase(32)
        self.assertGreater(np.std(loud), .01)
        voice_ratio = float(np.linalg.norm(soft)/np.linalg.norm(loud))
        self.assertAlmostEqual(voice_ratio, .25, delta=.02)
        with wave.open("build/evidence/midi-vocal.wav", "wb") as wav:
            wav.setparams((1, 2, 48000, 0, "NONE", ""))
            wav.writeframes(np.rint(np.concatenate((loud, np.zeros(9600), soft))*32767).astype("<i2").tobytes())
        keyboard.send(0xb0, 1, 127)
        until(lambda: gain.get_value() >= 99.99, "wheel did not restore full vocal level")

        shortcut()
        click(mute)
        ui.mode.set_active_id("toggle")
        bind(ceiling, eq, 0xb0, 1, 1)
        ui.mode.set_active_id("twos")
        ui.low.set_value(20)
        ui.high.set_value(80)
        shortcut()
        desk.ceiling.set_value(-14)
        eq.send(0xb0, 1, 3)
        until(lambda: desk.ceiling.get_value() >= -11.01, "relative CC did not move from current value")
        self.assertEqual(gain.get_value(), 100)
        keyboard.send(0x90, 60, 70)
        until(mute.get_active, "toggle note didn't mute")
        keyboard.send(0x80, 60, 64)
        pump(.03)
        self.assertTrue(mute.get_active(), "toggle must stay on after note off")
        keyboard.send(0x90, 60, 70)
        until(lambda: not mute.get_active(), "second note didn't toggle off")
        eq.close()
        until(lambda: len(ui.input.sources) == 1, "unplugged source remained attached")
        eq = Controller(lib, "Virtual EQ")
        self.addCleanup(eq.close)
        until(lambda: len(ui.input.sources) == 2, "reconnected controller did not bind again")
        eq.send(0xb0, 1, 125)
        until(lambda: desk.ceiling.get_value() <= -13.99, "reconnected encoder lost its assignment")

        report = dict(unlimited_rms=full, limited_rms=limited, muted_rms=muted, recorded_vocal_ratio=voice_ratio,
                      midi_to_widget_ms=dispatch_ms, midi_to_rendered_return_ms=audio_ms,
                      callback_to_dispatch_ms=ui.latency, maximum_gain_step=gain_step)
        print(json.dumps(report), flush=True)
        Path("build/evidence/midi-measurements.json").write_text(json.dumps(report, indent=2))
        desk.window.destroy()
        desk = Desk()
        self.addCleanup(desk.window.destroy)
        ui = desk.midi_map
        mute = desk.mic_mix.mutes[0]
        until(lambda: len(ui.input.sources) == 2, "saved mappings did not reopen MIDI")
        self.assertFalse(ui.maps.learning)
        entry = ui.maps.entries["master.ceiling"]
        self.assertEqual((entry["mode"], entry["min"], entry["max"]), ("twos", .2, .8))
        eq.send(0xb0, 1, 2)
        until(lambda: desk.ceiling.get_value() >= -12.01, "restarted desk did not receive encoder")
        shortcut()
        click(mute)
        ui.clear.clicked()
        self.assertNotIn("mic.1.mute", ui.maps.entries)
        shortcut()
        keyboard.send(0x90, 60, 100)
        pump(.08)
        self.assertFalse(mute.get_active())
