"""Exercise the test vocals, per-strip FX and source selection on the production mixer."""

from pathlib import Path
import sys
import ctypes as C
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from audio import Hop, PARAMS
from desk import Desk
from desk_audio import DeskAudio, FP
from panes import assign, play_from


class VocalToggle(unittest.TestCase):
    def test_independent_vocal_toggles_and_backing_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def wav(name, data):
                path = root / (name + ".wav")
                with wave.open(str(path), "wb") as file:
                    file.setparams((1, 2, 48000, 0, "NONE", ""))
                    file.writeframes(data.astype("<i2").tobytes())
                return path

            bed = wav("backing", np.zeros(48000))
            songs = {}
            for i, hz in enumerate((300, 700, 1100, 1500)):
                name = str(i)
                guide = wav(name, 1200 * np.sin(2*np.pi*hz*np.arange(48000)/48000))
                songs[name] = dict(id=name, title=name, label=name, track=name, start=0,
                                   end=1, loop=True, bpm=120, guide=guide, rows={})
            with patch("desk.catalog", return_value=songs), patch("desk.STATE", root / "session"), \
                    patch("desk.playback_files", return_value=(bed, bed)), patch.object(DeskAudio, "resources"):
                desk = Desk()
                self.addCleanup(desk.window.destroy)
                self.addCleanup(desk.close)
                desk.tempo.set_value(120)
                desk.open_audio = lambda: True
                assign(desk, 0, "0")
                desk.install()
                desk.test.refresh()
                self.assertFalse(any(button.get_sensitive() for button in desk.test.buttons[1:]))
                desk.test.buttons[0].clicked()
                self.assertEqual(desk.test.active, [True, False, False, False])
                self.assertEqual(desk.test.keys[1:], [None] * 3)
                for lane in range(1, 4):
                    assign(desk, lane, str(lane), ("lyrics", "anchor")[lane % 2])
                    desk.test.refresh()
                    desk.test.buttons[lane].clicked()
                for strip in desk.strips:
                    strip["vocal_mode"] = "off"  # Identify each dry guide by its input frequency.
                    strip["compressor"] = False
                desk.configure()
                desk.install()
                def ready():
                    until = time.monotonic() + 10
                    while time.monotonic() < until:
                        desk.test.refresh()
                        if not any(desk.test.pending):
                            break
                        time.sleep(.005)
                    self.assertEqual(desk.test.messages, ["Test vocal" if a else "" for a in desk.test.active])
                ready()
                self.assertTrue(desk.audio.call("playing"))
                def render():
                    left, right = np.zeros((2, 48000), "f4")
                    desk.audio.call("render", None, left.ctypes.data_as(FP), right.ctypes.data_as(FP), len(left))
                    return left
                # Red supplies Blue's Hear song. Blue rehearses the words on its
                # own screen, including when it has a different explicit Hear song.
                assign(desk, 1, "1")
                for anchor in ("0", "mic:0"):
                    assign(desk, 1, anchor, "anchor")
                    ready()
                    self.assertEqual(desk.test.song_key(1), "1")
                    self.assertEqual(desk.test.keys[1][0], "1")
                baseline = render()
                spectrum = np.abs(np.fft.rfft(baseline))
                for hz in (300, 700, 1100, 1500):
                    self.assertGreater(spectrum[hz], 300)
                # With its backing muted, Green's test vocal still goes through
                # Green's pulse effect. The other three mic signals stay dry.
                desk.backing_mute.set_active(True)
                desk.strips[2].update(pulse=True)
                desk.strips[2]["values"][:3] = [100, 50, 100]
                desk.configure()
                changed = np.abs(np.fft.rfft(render()))
                self.assertLess(changed[1100], .5 * spectrum[1100])
                for hz in (300, 700, 1500):
                    self.assertAlmostEqual(changed[hz]/spectrum[hz], 1, delta=.05)
                # One live GPU peer receives the dry words in native packets.
                # The other requested character retains its direct mic until the GPU frees up.
                from gi.repository import GLib

                peers = {}
                def start(audio, lane, name, epoch, notify, packets):
                    peer = Mock(falling_back=False)
                    peers[lane] = peer
                    notify("ready")
                    return peer

                def wet_spectrum(lane, gain):
                    context = GLib.MainContext.default()
                    while context.pending():
                        context.iteration(False)
                    ready()
                    left, right = np.zeros((2, 48000), "f4")
                    pending = []
                    for pos in range(0, len(left), 960):
                        desk.audio.call("render", None, left[pos:].ctypes.data_as(FP),
                                       right[pos:].ctypes.data_as(FP), 960)
                        hop = Hop()
                        while desk.audio.call("take", lane, C.byref(hop)):
                            np.ctypeslib.as_array(hop.audio)[:] *= gain
                            pending.append(Hop.from_buffer_copy(hop))
                        # Two input hops and one hop of compute, as on the stable mic.
                        if pos % 1920 == 0 and len(pending) >= 3:
                            for item in pending[:2]:
                                self.assertTrue(desk.audio.call("put", lane, C.byref(item)))
                            del pending[:2]
                    self.assertGreater(desk.audio.call("wet", lane), 30)
                    tail = left[9600:]
                    return abs(np.fft.rfft(tail)) * len(left) / len(tail)

                with patch("desk.character_worker", side_effect=start) as worker:
                    desk.voice(0, 3)
                    desk.voice(1, 4)
                    mix = wet_spectrum(0, .25)
                    self.assertEqual(worker.call_count, 1)
                    self.assertIn("direct vocal", desk.worker_status[1])
                    self.assertAlmostEqual(mix[240]/spectrum[300], .25, delta=.03)
                    self.assertAlmostEqual(mix[560]/spectrum[700], 1, delta=.03)
                    desk.voice(0, 0)
                    mix = wet_spectrum(1, .6)
                    peers[0].stop.assert_called_once()
                    self.assertEqual(worker.call_count, 2)
                    self.assertAlmostEqual(mix[560]/spectrum[700], .6, delta=.03)
                    desk.voice(0, 3)
                    self.assertIn("direct vocal", desk.worker_status[0])
                    desk.session["gpu_hops"] = 2
                    desk.audio.call("buffer", 2)
                    desk.test.refresh()
                    self.assertEqual(worker.call_args.args[1], 1)
                    self.assertEqual(worker.call_args.kwargs["packets"], 1)
                    self.assertIn("direct vocal", desk.worker_status[0])
                    desk.voice(0, 0)
                    desk.voice(1, 0)
                desk.test.buttons[0].clicked()
                ready()
                without_first = np.abs(np.fft.rfft(render()))
                self.assertLess(without_first[300], 5)
                self.assertGreater(without_first[700], 300)
                for button in desk.test.buttons[1:]:
                    button.clicked()
                self.assertFalse(any(desk.test.active))
                self.assertTrue(desk.audio.call("playing"))
                self.assertLess(np.abs(render()[-4800:]).max(), .001)
                # A song without its vocal stem says so, and its mic stays quiet.
                songs["bare"] = dict(songs["0"], id="bare", title="bare", label="bare",
                    guide=root/"missing.wav", rows={"lead": [[["Hello"], [[100, 600]]]]})
                desk.songs.update(songs)
                desk.refresh_lists()
                assign(desk, 0, "bare")
                desk.test.buttons[0].clicked()
                until = time.monotonic() + 10
                while any(desk.test.pending) and time.monotonic() < until:
                    desk.test.refresh()
                    time.sleep(.005)
                self.assertEqual(desk.test.messages[0], "Test vocal unavailable · No extracted vocal for this song")
                self.assertLess(np.abs(render()[-4800:]).max(), .001)
                for _ in range(2):  # Asking twice changes nothing.
                    play_from(desk, 3)
                    self.assertEqual(desk.shown_source[0], 3)

    def test_empty_mics_pass_only_their_enabled_physical_input(self):
        audio = DeskAudio()
        self.addCleanup(audio.close)
        values = (C.c_float * 14)(*[p[3] for p in PARAMS])
        for lane in range(4):
            audio.call("config", lane, 0, b"natural", 0, 0, values)
        # Only lane 1 is rehearsing. Lane 2 is live and lanes 3 and 4 are idle.
        audio.call("test_lanes", 1)
        audio.call("live", 1, 1)
        pcm = (np.sin(2*np.pi*300*np.arange(48000)/48000)*1000).astype("i2")
        bed = np.tile(np.int16(150), 2*len(pcm))
        song = dict(track="A", start=0, end=1, loop=True, bpm=120)
        audio.prepare_track(bed, None, song)
        audio.call("stage_lane", 0)
        audio.call("launch_at", -1, 0)
        audio.test_source(0, pcm, song, song)
        audio.call("transport", 0, 1)
        capture = np.array([np.sin(2*np.pi*f*np.arange(48000)/48000)*.03
                            for f in (500, 700, 900, 1100)], dtype="f4")
        inputs = (FP * 4)(*(x.ctypes.data_as(FP) for x in capture))
        def spectrum():
            left, right = np.zeros((2, 48000), "f4")
            audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), len(left))
            return abs(np.fft.rfft(left))
        mix = spectrum()
        self.assertTrue(all(mix[f] > 100 for f in (0, 300, 700)))
        self.assertTrue(all(mix[f] < 1 for f in (500, 900, 1100)))
        audio.call("mute_lanes", 3)
        mix = spectrum()
        self.assertLess(mix[0], 1)  # The selected backing's DC signal is gone.
        self.assertTrue(all(mix[f] > 100 for f in (300, 700)))  # Test and live mic.
        self.assertTrue(all(mix[f] < 1 for f in (500, 900, 1100)))
        audio.call("master", -6, 1)
        self.assertLess(spectrum().max(), .001)
        self.assertTrue(audio.call("playing"))

    def test_backing_waveform_button_is_sticky_across_songs(self):
        """Toggling the Backing audio wave button (all test vocals) stays on across song changes."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def wav(name, data):
                path = root / (name + ".wav")
                with wave.open(str(path), "wb") as file:
                    file.setparams((1, 2, 48000, 0, "NONE", ""))
                    file.writeframes(data.astype("<i2").tobytes())
                return path

            bed = wav("backing", np.zeros(48000))
            rows = {"lead": [(["la"], [(0, 500)])]}
            songs = {}
            for name, hz in (("song_a", 300), ("song_b", 700), ("instrumental", 0)):
                guide = wav(name, 1200 * np.sin(2*np.pi*hz*np.arange(48000)/48000)) if hz else None
                songs[name] = dict(
                    id=name, title=name, label=name, track=name, start=0,
                    end=1, loop=True, bpm=120, guide=guide, rows=rows if hz else {},
                )
            with patch("desk.catalog", return_value=songs), patch("desk.STATE", root / "session"), \
                    patch("desk.playback_files", return_value=(bed, bed)), patch.object(DeskAudio, "resources"):
                desk = Desk()
                self.addCleanup(desk.window.destroy)
                self.addCleanup(desk.close)
                desk.open_audio = lambda: True

                desk.playlist.enqueue("song_a")
                desk.playlist.enqueue("instrumental")
                desk.playlist.enqueue("song_b")
                desk.playlist.activate(desk.playlist.entries[0]["id"], False)
                desk.install()
                desk.test.refresh()
                self.assertFalse(desk.backing_test_all.get_active())
                self.assertEqual(desk.test.active, [False, False, False, False])

                # Turn ON the Backing audio wave button -> sticky across song switches
                desk.backing_test_all.clicked()
                self.assertTrue(desk.test.all_sticky)
                self.assertTrue(desk.backing_test_all.get_active())
                self.assertEqual(desk.test.active, [True, True, True, True])
                self.assertTrue(desk.session.get("test_vocals_sticky"))

                # Switching to an instrumental track keeps the toggle lit and sticky
                desk.playlist.activate(desk.playlist.entries[1]["id"], False)
                desk.install()
                desk.test.refresh()
                self.assertTrue(desk.test.all_sticky)
                self.assertTrue(desk.backing_test_all.get_active())
                self.assertEqual(desk.test.active, [False, False, False, False])

                # Switching to another vocal song automatically re-enables all assigned test vocals
                desk.playlist.activate(desk.playlist.entries[2]["id"], False)
                desk.install()
                desk.test.refresh()
                self.assertTrue(desk.test.all_sticky)
                self.assertTrue(desk.backing_test_all.get_active())
                self.assertEqual(desk.test.active, [True, True, True, True])

                # Turning it OFF clears sticky and stays OFF on the next song
                desk.backing_test_all.clicked()
                self.assertFalse(desk.test.all_sticky)
                self.assertFalse(desk.backing_test_all.get_active())
                self.assertEqual(desk.test.active, [False, False, False, False])
                desk.playlist.activate(desk.playlist.entries[0]["id"], False)
                desk.install()
                desk.test.refresh()
                self.assertFalse(desk.backing_test_all.get_active())
                self.assertEqual(desk.test.active, [False, False, False, False])
