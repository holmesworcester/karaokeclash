"""Voice plug-ins in the desk: names, dials, scored settings, the carrier, and one that crashes."""
from functools import partial
import json
import os
from pathlib import Path
import subprocess
import time
import unittest
from unittest.mock import patch

import numpy as np

import song_builder_desk_native_test as native
import device_chain
import test_oke_bounce
import test_song_parts as fixture
from audio import FP
from desk import Desk
from desk_audio import DeskAudio
from plugin_controls import slug
from side_by_side import alone
from test_word_effects import DRY, RATE, WordRecording, amplitude, hz, level, sung

REPO = Path(__file__).parents[1]
CALLBACK = 256
NAME = "Test Voice"
SOUND = f"""sound Robot
  voice = plugin
  plugin = "{NAME}"
"""
LEAD = DRY + '  sound = Robot\n'
CHAIN_OFF = "  compressor = off\n  limiter = off\n  gate = off\n"


def build(folder):
    """Compile the test effect, once for each change to it."""
    source = REPO / "tests/voice_plugin.cpp"
    made = REPO / "build/voice-plugin.so"
    if not made.exists() or made.stat().st_mtime < source.stat().st_mtime:
        sdk = subprocess.run([REPO / "scripts/install-tal-vst3", "--headers"], check=True, text=True,
                             capture_output=True).stdout.strip()
        new = made.with_suffix(f".{os.getpid()}")
        subprocess.run(["g++", "-std=c++17", "-O2", "-fPIC", "-shared", "-fvisibility=hidden", f"-I{sdk}", source,
                        "-o", new], check=True)
        new.replace(made)
    module = folder / f"{NAME}.vst3/Contents/x86_64-linux/{NAME}.so"
    module.parent.mkdir(parents=True)
    module.symlink_to(made)


class PluginDesk(WordRecording):
    offline = True

    def setUp(self):
        super().setUp()
        build(self.root / "vst3")
        self.enterContext(patch.dict(os.environ, VST3_PATH=str(self.root / "vst3")))
        self.enterContext(patch.object(Desk, "offline", self.offline))

    def room(self):
        """The desk with no song playing."""
        self.enterContext(patch("desk.STATE", self.root / "state.json"))
        with patch("desk.catalog", return_value={}), patch.object(DeskAudio, "resources"):
            self.desk = Desk()
        self.desk.mic_mix.studio.set_active(True)  # Exact levels in, exact levels out.
        self.addCleanup(self.desk.close)

    def panel(self, lane=3):
        return self.desk.plugin_panels[lane]

    def wait(self, ready):
        def turn():
            self.desk.tick()
            return ready()
        native.BuiltDesk.wait_for(self, turn)

    def heard(self, text, lane=3, mic=None, start=1.9, seconds=1.7):
        self.open(SOUND + text)
        return self.play(sung() if mic is None else mic, start, seconds, lane=lane)


class Scored(PluginDesk):
    def test_the_plugins_own_list_makes_the_dials_and_their_names(self):
        self.open(SOUND + LEAD)
        panel = self.panel()
        self.assertEqual(panel.phase, "live", panel.message)
        # Two controls are called Level, and plugin.source is the desk's own. The continuous meter has no dial,
        # while a discrete kIsReadOnly mode switch (like Auto-Tune's Algorithm) does, and MIDI CC 1 isn't a control.
        self.assertEqual(panel.by_slug, dict(amount=0, mode=1, level=2, level_2=3, fault=4, source_2=6,
                                             space=7, allow_c_sharp=8, algorithm=9))
        self.assertEqual([d and d.get_accessible().get_name() for d in panel.dials],
                         ["Amount", "Mode", "Level", "Level", "Fault", None, "Source", "Space", "Allow C#", "Algorithm"])
        amount, mode = panel.dials[:2]
        self.assertEqual((amount.get_value(), amount.formatter(.25), mode.formatter(.5)), (.5, "25 %", "Side Chain"))
        controls = self.desk.midi_map.maps.controls
        self.assertIs(controls["mic.4.plugin.test_voice.level_2"].w, panel.dials[3])
        self.assertEqual(slug("LPC Order (Hz)"), "lpc_order_hz")

    def test_a_control_that_only_describes_its_present_setting_still_shows_and_takes_every_one(self):
        self.open(SOUND + LEAD + '  plugin.space = "great plate"\n')
        space, allow = self.panel().dials[7:9]
        self.assertAlmostEqual(space.get_value(), .5, delta=.01)
        self.assertEqual([space.formatter(v) for v in (0, .2, .3, .7, .8, 1)],
                         ["Hall", "Hall", "Great Plate", "Great Plate", "Hydra", "Hydra"])
        # Learning the words leaves each control where the plug-in had it.
        self.assertEqual((allow.get_value(), allow.formatter(1), allow.formatter(0)), (1, "On", "Off"))

    def test_an_arrangement_sets_controls_by_name_for_parts_and_for_words(self):
        # Amount starts at its default of 50%.
        for lines, expected in (
                ("", [.5, .5, .5]),
                ("  plugin.amount = 100%\n", [1, 1, 1]),
                ('  plugin.amount = "80 %"\n', [.8, .8, .8]),
                ('  at "my"\n    plugin.amount = 100%\n', [.5, 1, 1]),
                ('  on "my"\n    plugin.amount = 100%\n', [.5, 1, .5]),
                ("  plugin.source = 50%\n", [1, 1, 1]),
                ('  on "my"\n    voice = dry\n', [.5, 1, .5])):
            with self.subTest(lines):
                gains = self.gains(self.heard(LEAD + lines), 1.9, 3)
                for gain, want in zip(gains, expected):
                    self.assertAlmostEqual(gain, want, delta=.03)
        left, right = self.heard(LEAD + "  plugin.level_2 = 0%\n")
        self.assertGreater(level(left, .2, .4), .05)
        self.assertLess(level(right, .2, .4), .001)

    def test_a_word_can_borrow_the_plugin(self):
        out = self.heard(DRY + f'  plugin = "{NAME}"\n  on "my"\n    voice = plugin\n')
        for gain, want in zip(self.gains(out, 1.9, 3), [1, .5, 1]):
            self.assertAlmostEqual(gain, want, delta=.03)

    def test_the_songs_carrier_is_the_sidechain_and_its_keys_arrive_as_notes(self):
        part = "B sings DuetFixture.robot\n" + CHAIN_OFF + "  sound = Robot\n  plugin.amount = 100%\n  plugin.mode = "
        singer = fixture.tone(71, 8, 10).astype("f4")
        for mode in ("Side Chain", "keys"):
            with self.subTest(mode):
                out = np.concatenate((np.zeros(7*RATE, "f4"),
                                      self.heard(part + f'"{mode}"\n' + DRY, 0, singer, 7, 4)[0]))
                # D2 then F2, as scored. The singer only reaches the main input, which this mode leaves out.
                for start, end, on, off in ((8.3, 8.8, 50, 53), (9.3, 9.8, 53, 50)):
                    self.assertGreater(amplitude(out, on, start, end), .01)
                    self.assertGreater(amplitude(out, on, start, end), 5*amplitude(out, off, start, end))
                    self.assertLess(amplitude(out, 71, start, end), .1*amplitude(out, on, start, end))

    def test_a_part_without_notes_can_still_have_a_plugin(self):
        self.open(SOUND + "B sings DuetFixture.nate\n" + CHAIN_OFF + "  sound = Robot\n" + DRY)
        out = self.play(fixture.tone(55, 4, 8).astype("f4"), 4, 3, lane=0)[0]
        self.assertAlmostEqual(amplitude(out, 55, 1, 2.5), .5*fixture.tone(55, 4, 8).max(), delta=.01)

    def test_discrete_readonly_switch_works_and_continuous_readonly_default_is_preserved(self):
        # Continuous kIsReadOnly Meter starts at 0.5; the desk must never overwrite it to 0 (which would mute output).
        modern = self.gains(self.heard(LEAD), 1.9, 3)
        classic = self.gains(self.heard(LEAD + '  plugin.algorithm = "Classic"\n'), 1.9, 3)
        for g_m, g_c in zip(modern, classic):
            self.assertAlmostEqual(g_m, .5, delta=.03)
            self.assertAlmostEqual(g_c, .25, delta=.03)

    def test_hold_notes_off_enforces_written_rests_on_a_scored_plugin(self):
        # DuetFixture.robot has scored notes at 8..10 s and silence (rest) at 7..8 s and 10..11 s.
        # With hold_notes = off, a continuous voice must be gated silent in the rests and open on the notes.
        part = "B sings DuetFixture.robot\n" + CHAIN_OFF + "  sound = Robot\n  plugin.amount = 100%\n"
        singer = fixture.tone(60, 7, 11).astype("f4")
        held = np.concatenate((np.zeros(7 * RATE, "f4"), self.heard(part + "  hold_notes = on\n" + DRY, 0, singer, 7, 4)[0]))
        gated = np.concatenate((np.zeros(7 * RATE, "f4"), self.heard(part + "  hold_notes = off\n" + DRY, 0, singer, 7, 4)[0]))
        self.assertGreater(level(held, 7.2, 7.8), .1)
        self.assertLess(level(gated, 7.2, 7.8), .002)
        self.assertGreater(level(gated, 8.2, 9.8), .1)
        self.assertLess(level(gated, 10.2, 10.8), .002)

    def test_score_guide_drives_plugin_pitch_and_continuous_gating(self):
        # A 2 ms audio-derived guide (time, pitch, gate, formant) drives MIDI note + exact gating
        # on a scored plug-in when hold_notes = off, overriding static rests with the guide's own envelope.
        part = 'B sings DuetFixture.robot\n' + CHAIN_OFF + '  sound = Robot\n  plugin.amount = 100%\n  plugin.mode = "keys"\n  hold_notes = off\n'
        self.open(SOUND + part + DRY)
        song_key = next(k for k, s in self.desk.builder_songs.items() if s.get("builderMic") == 1)
        # Guide plays MIDI 64 (E4) at 7.5..8.0 s, cuts silent at 8.0..8.5 s, then MIDI 67 (G4) at 8.5..9.5 s.
        t = np.arange(7.0, 10.5, 0.002, dtype=np.float32)
        pitch = np.where(t < 8.25, 64.0, 67.0).astype(np.float32)
        gate = np.where(((t >= 7.5) & (t <= 8.0)) | ((t >= 8.5) & (t <= 9.5)), 1.0, 0.0).astype(np.float32)
        formant = np.zeros_like(t)
        frames = np.ascontiguousarray(np.column_stack([t, pitch, gate, formant]), dtype=np.float32)
        import ctypes as C
        self.desk.audio.call("score_guide", song_key.encode(),
                             frames.ctypes.data_as(C.POINTER(C.c_float)), len(frames))
        singer = fixture.tone(60, 7, 11).astype("f4")
        out = np.concatenate((np.zeros(7 * RATE, "f4"), self.play(singer, 7, 3.5, lane=0)[0]))
        self.assertLess(level(out, 7.1, 7.4), .002)
        self.assertGreater(amplitude(out, 64, 7.6, 7.9), .01)
        self.assertLess(level(out, 8.1, 8.4), .002)
        self.assertGreater(amplitude(out, 67, 8.6, 9.4), .01)
        self.assertLess(level(out, 9.6, 10.0), .002)

    def test_part_guide_file_survives_version_store_archive_and_drives_plugin(self):
        # A .guide file placed beside a part's audio stem must be archived through VersionStore
        # (content-addressed media) and auto-loaded into score_guide by install_scores without manual calls.
        parts_dir = self.recordings.with_name("parts") / fixture.KEY
        t = np.arange(7.0, 10.5, 0.002, dtype=np.float32)
        pitch = np.where(t < 8.25, 64.0, 67.0).astype(np.float32)
        gate = np.where(((t >= 7.5) & (t <= 8.0)) | ((t >= 8.5) & (t <= 9.5)), 1.0, 0.0).astype(np.float32)
        frames = np.ascontiguousarray(np.column_stack([t, pitch, gate, np.zeros_like(t)]), dtype=np.float32)
        frames.tofile(parts_dir / "robot.guide")
        part = 'B sings DuetFixture.robot\n' + CHAIN_OFF + '  sound = Robot\n  plugin.amount = 100%\n  plugin.mode = "keys"\n  hold_notes = off\n'
        self.open(SOUND + part + DRY)
        song = next(s for s in self.desk.builder_songs.values() if s.get("builderMic") == 1)
        self.assertTrue(song.get("scoreGuide") and Path(song["scoreGuide"]).is_file())
        singer = fixture.tone(60, 7, 11).astype("f4")
        out = np.concatenate((np.zeros(7 * RATE, "f4"), self.play(singer, 7, 3.5, lane=0)[0]))
        self.assertLess(level(out, 7.1, 7.4), .002)
        self.assertGreater(amplitude(out, 64, 7.6, 7.9), .01)
        self.assertLess(level(out, 8.1, 8.4), .002)
        self.assertGreater(amplitude(out, 67, 8.6, 9.4), .01)
        self.assertLess(level(out, 9.6, 10.0), .002)

    def test_lead_guide_file_survives_version_store_archive_and_drives_lead_plugin(self):
        # A .guide file beside the lead vocal guide must also archive through VersionStore
        # and drive a scored voice plug-in on A leads (lane 3) when hold_notes = off.
        parts_dir = self.recordings.with_name("parts") / fixture.KEY
        t = np.arange(7.0, 10.5, 0.002, dtype=np.float32)
        pitch = np.where(t < 8.25, 64.0, 67.0).astype(np.float32)
        gate = np.where(((t >= 7.5) & (t <= 8.0)) | ((t >= 8.5) & (t <= 9.5)), 1.0, 0.0).astype(np.float32)
        frames = np.ascontiguousarray(np.column_stack([t, pitch, gate, np.zeros_like(t)]), dtype=np.float32)
        pink_guide = parts_dir / "pink.guide"
        frames.tofile(pink_guide)
        try:
            lead = (LEAD + '  plugin.amount = 100%\n  plugin.mode = "keys"\n  hold_notes = off\n')
            self.open(SOUND + lead)
            song = next(s for s in self.desk.builder_songs.values() if s.get("builderLead"))
            self.assertTrue(song.get("scoreGuide") and Path(song["scoreGuide"]).is_file())
            singer = fixture.tone(60, 7, 11).astype("f4")
            out = np.concatenate((np.zeros(7 * RATE, "f4"), self.play(singer, 7, 3.5, lane=3)[0]))
            self.assertLess(level(out, 7.1, 7.4), .002)
            self.assertGreater(amplitude(out, 64, 7.6, 7.9), .01)
            self.assertLess(level(out, 8.1, 8.4), .002)
            self.assertGreater(amplitude(out, 67, 8.6, 9.4), .01)
            self.assertLess(level(out, 9.6, 10.0), .002)
        finally:
            pink_guide.unlink(missing_ok=True)

    def test_a_mistake_names_what_the_plugin_has(self):
        self.room()
        for lines, message in (
                ("  plugin.amuont = 5%\n", "no amuont. It has amount, mode, level, level_2, fault, source_2, space, allow_c_sharp, algorithm"),
                ('  plugin.mode = "Choir"\n', 'no "Choir" for mode')):
            with self.subTest(lines):
                self.desk.load_built_version(self.save(SOUND + LEAD + lines)[0]["id"], playlist=True)
                self.wait(lambda: message in self.desk.info)
                self.assertIsNone(self.desk.preparing_version)
                self.assertFalse(self.desk.ready)
        for text, message in (
                (DRY + "  voice = plugin\n", "needs plugin ="),
                (SOUND + LEAD + '  at "my"\n    plugin = "Another"\n', "Use one plug-in for each mic"),
                (DRY + "  plugin = /tmp/evil.vst3\n", "in quotes"),
                (SOUND + LEAD + "  plugin.amount = 120%\n", "")):
            with self.subTest(text), self.assertRaisesRegex(ValueError, message):
                self.compile(text)

    def test_a_missing_plugin_leaves_the_singer_dry_and_says_so(self):
        self.open(SOUND.replace(NAME, "Not Here") + LEAD + "  plugin.shift = 5%\n")
        out = self.play(sung(), 1.9, 1.7)
        self.assertEqual(self.gains(out, 1.9, 3), [1, 1, 1])
        self.assertIn("Not Here is not installed", self.desk.status.get_text())

    def test_the_rooms_own_settings_return_after_the_song(self):
        self.room()
        device_chain._select_voice_plugin(self.desk, 3, f"plugin:{NAME}")
        self.wait(lambda: self.panel().phase == "live")
        self.panel().dials[0].set_value(.7)
        room = json.loads(json.dumps(self.desk.strips[3]["plugin_params"]))
        self.open(SOUND + LEAD + "  plugin.amount = 100%\n  plugin.level = 20%\n")
        self.desk.tick()
        self.assertEqual([round(d.get_value(), 2) for d in self.panel().dials[:3]], [1, 0, .2])
        self.desk.version_rack.select()
        self.desk.restore_builder_mix()
        self.assertEqual([round(d.get_value(), 2) for d in self.panel().dials[:3]], [.7, 0, 1])
        self.assertEqual(self.desk.strips[3]["plugin_params"], room)


class Edited(PluginDesk):
    def test_a_live_edit_starts_and_turns_the_plugin_and_removes_it_again(self):
        desk = self.open(DRY)
        desk.open_audio = lambda: True
        view = desk.compose_view
        desk.tab_compose.clicked()
        view.new_btn.clicked()
        buffer = view.editor.get_buffer()
        wait = partial(native.BuiltDesk.wait_for, self)
        buffer.set_text(DRY)
        view.save_btn.clicked()
        desk.play.clicked()
        wait(lambda: view._pending is None and desk.preparing_version is None and desk.ready)
        desk.audio.call("backing_enabled", False)
        for text, gain in ((SOUND + LEAD, .5), (SOUND + LEAD + "  plugin.amount = 80%\n", .8), (DRY, 1)):
            desk.audio.call("transport", 0, 0)
            buffer.set_text(text)
            wait(lambda: view._loaded_text == text or view.live.status.get_text().startswith("⚠"))
            self.assertEqual(view._loaded_text, text, view.live.status.get_text())
            for heard in self.gains(self.play(sung(), 1.9, 1.7), 1.9, 3):
                self.assertAlmostEqual(heard, gain, delta=.03)


class Room(PluginDesk):
    def test_any_mic_can_pick_it_and_the_choice_survives_a_restart(self):
        self.room()
        chain = self.desk.chains_view.mic_chains[1]
        choices = [key for section in device_chain._plugin_menu_groups(self.desk) for key, *_ in section]
        self.assertIn(f"plugin:{NAME}", choices)
        device_chain._select_voice_plugin(self.desk, 1, f"plugin:{NAME}")
        self.wait(lambda: self.panel(1).phase == "live")
        self.assertEqual(device_chain._active_voice_spec(self.desk, 1), (f"plugin:{NAME}", NAME))
        # The dial on the chain is the plug-in's own.
        self.assertEqual(self.panel(1).notice, "")
        self.panel(1).dials[0].set_value(.3)
        self.assertAlmostEqual(chain.dials["mic.2.plugin.test_voice.amount"].get_value(), .3)
        self.desk.flush()
        self.desk.close()
        self.room()
        self.wait(lambda: self.panel(1).phase == "live")
        self.assertAlmostEqual(self.panel(1).dials[0].get_value(), .3)


class Bounced(fixture.DuetRecording):
    def test_a_bounce_waits_for_every_block_of_the_plugin(self):
        self.library = test_oke_bounce.folder_library(self)
        build(self.root / "vst3")
        self.enterContext(patch.dict(os.environ, VST3_PATH=str(self.root / "vst3")))
        plain, robot = (test_oke_bounce.run(self, text, "--studio-mics")[1]["mic-A"] for text in (
            fixture.DUET + CHAIN_OFF, SOUND + fixture.DUET + CHAIN_OFF + "  sound = Robot\n"))
        self.assertAlmostEqual(level(robot[:, 0], 2.1, 3.8) / level(plain[:, 0], 2.1, 3.8), .5, delta=.03)


@alone
class Live(PluginDesk):
    """At the speed of the sound card, with nothing allowed to wait."""
    offline, text = False, SOUND + LEAD

    def live(self, seconds, lane=3):
        """Four mics hear a steady tone. Returns the desk's sound and the longest callback in ms."""
        call = self.desk.audio.call
        for i in range(4):
            call("live", i, int(i == lane))
        t = (self.at + np.arange(round(seconds*RATE))) / RATE
        mic = (.3*np.sin(2*np.pi*hz(60)*t)).astype("f4")
        out, longest = np.zeros((2, len(mic) // CALLBACK * CALLBACK), "f4"), 0.
        start = time.monotonic()
        for n in range(out.shape[1] // CALLBACK):
            if n % 6 == 0:
                self.desk.tick()
            at = n*CALLBACK
            inputs, block = (FP*4)(), np.ascontiguousarray(mic[at:at+CALLBACK])
            inputs[lane] = block.ctypes.data_as(FP)
            before = time.monotonic()
            call("render", inputs, *(np.ascontiguousarray(x[at:]).ctypes.data_as(FP) for x in out), CALLBACK)
            longest = max(longest, time.monotonic() - before)
            time.sleep(max(0, start + (n+1)*CALLBACK/RATE - time.monotonic()))
        self.at += out.shape[1]
        return out[0], 1000*longest

    def start(self):
        self.open(self.text)
        self.at = 0
        self.desk.seek_to(0)
        self.desk.tick()
        self.desk.audio.call("transport", 0, 1)
        self.assertEqual(self.panel().phase, "live", self.panel().message)
        out, _ = self.live(.8)
        self.steady = level(out, .5, .8)
        self.assertGreater(self.steady, .01)


class Faults(Live):
    def test_a_crash_leaves_the_mic_dry_and_the_plugin_comes_back_with_its_settings(self):
        self.start()
        panel = self.panel()
        panel.dials[2].set_value(.5)
        out, _ = self.live(.6)
        turned = level(out, .3, .6)
        self.assertAlmostEqual(turned / self.steady, .5, delta=.03)
        # The room's dial goes back first, or the new one would crash as well.
        self.desk.audio.call("plugin_set", 3, 4, 1.)
        crashed, longest = self.live(.3)
        # Dry is full level and the plug-in was at a quarter of it.
        self.assertAlmostEqual(level(crashed, .2, .3) / turned, 4, delta=.1)
        self.assertLess(longest, 20)
        self.assertEqual(panel.phase, "waiting")
        self.assertIn("Test Voice stopped. Starting it again", self.desk.status.get_text())
        back, longest = self.live(3.5)
        self.assertEqual(panel.phase, "live", panel.message)
        self.assertAlmostEqual(level(back, 3.2, 3.5) / turned, 1, delta=.03)
        self.assertLess(longest, 20)

    def test_a_stall_is_dry_and_clears_by_itself(self):
        self.start()
        self.desk.audio.call("plugin_set", 3, 4, .5)
        out, longest = self.live(2.)
        self.assertLess(longest, 20)
        self.assertAlmostEqual(level(out, .5, .8) / self.steady, 2, delta=.05)
        self.assertAlmostEqual(level(out, 1.7, 2.) / self.steady, 1, delta=.03)
        self.assertEqual(self.panel().phase, "live")
        # Neither join makes a step bigger than the tone's own.
        self.assertLess(abs(np.diff(out)).max(), 3 * self.steady * 2**.5 * 2*np.pi*hz(60)/RATE)

    def test_one_that_keeps_crashing_stays_off(self):
        self.start()
        self.panel().dials[4].set_value(1.)
        self.live(5.)
        self.assertEqual(self.panel().phase, "off")
        out, longest = self.live(.5)
        self.assertAlmostEqual(level(out, .2, .5) / self.steady, 2, delta=.05)
        self.assertLess(longest, 20)


class MidiChoir(PluginDesk):
    def test_playlist_overlay_tracks_the_score_and_preserves_the_original_mic_mix(self):
        module = self.root / "vst3" / f"{NAME}.vst3"
        self.enterContext(patch("plugin_controls.antares_path", return_value=module))
        self.enterContext(patch.dict(os.environ, TEST_MONO_TUNER="MIDI Perform"))
        bed = self.root / "empty.wav"
        fixture.stem(bed, np.zeros(4 * RATE, "f4"))
        self.enterContext(patch("desk.playback_files", return_value=(bed, bed)))
        song = dict(id="voices", title="Voices", label="Voices", track="voices", start=0,
                    end=4, loop=True, bpm=120, rows={}, score=dict(events=[[0, [50, 57]], [2, [53]]], duration=4))
        self.enterContext(patch("desk.STATE", self.root / "state.json"))
        with patch("desk.catalog", return_value={"voices": song}), patch.object(DeskAudio, "resources"):
            d = self.desk = Desk()
        self.addCleanup(d.close)
        d.mic_mix.studio.set_active(True)
        d.load_playlist_item(dict(song="voices", targets={}), False)
        d.install()
        d.voice(1, 0)
        d.vocoder_panels[0].source.set_value(50)
        before = d.mic_sound(0)
        d.force_midi_button.set_active(True)
        self.wait(lambda: self.panel(0).phase == "live")
        self.assertEqual(device_chain._active_voice_spec(d, 0)[1], "Auto-Tune · Force MIDI × 2")
        self.assertEqual(self.panel(1).phase, "off")
        out = self.play(fixture.tone(71, 0, 4).astype("f4"), 0, 3, lane=0)[0]
        for pitch in (50, 57):
            self.assertGreater(amplitude(out, pitch, 1.3, 1.8), .01)
        self.assertLess(amplitude(out, 71, 1.3, 1.8), .005)
        d.force_midi_button.set_active(False)
        d.tick()
        self.assertEqual(self.panel(0).phase, "off")
        self.assertEqual(d.mic_sound(0), before)
        self.assertEqual(device_chain._active_voice_spec(d, 0)[1], "TAL Vocoder")

    def test_one_mono_processor_per_simultaneous_pitch(self):
        self.check_choir("MIDI Target Notes")

    def test_advanced_midi_perform_sings_the_same_score(self):
        self.check_choir("MIDI Perform")

    def check_choir(self, target):
        module = self.root / "vst3" / f"{NAME}.vst3"
        with patch("plugin_controls.antares_path", return_value=module), patch.dict(os.environ, TEST_MONO_TUNER=target):
            self.room()
            self.desk.force_midi_button.set_active(True)
            self.open("B sings DuetFixture.robot\n  voice = vocoder\n" + CHAIN_OFF + DRY)
            self.assertEqual(self.panel(0).phase, "live", self.panel(0).message)
            out = self.play(fixture.tone(71, 7, 11).astype("f4"), 7, 4, lane=0)[0]
            for pitch in (50, 57):
                self.assertGreater(amplitude(out, pitch, 1.3, 1.8), .01)
                self.assertLess(amplitude(out, pitch, 2.3, 2.8), .005)
            self.assertGreater(amplitude(out, 53, 2.3, 2.8), .01)
            self.assertLess(amplitude(out, 71, 2.3, 2.8), .005)
            self.desk.force_midi_button.set_active(False)
            self.wait(lambda: self.desk.preparing_version is None)
            self.assertEqual(self.desk.strips[0]["voice"], 1)


class MidiChoirRouting(unittest.TestCase):
    def test_preserves_other_plugins_and_counts_overlaps_per_mic(self):
        import plugin_controls as controls
        from types import SimpleNamespace
        desk = SimpleNamespace(force_midi=True)
        notes = [[0, 1, pitch] for pitch in range(48, 57)] + [[.5, 2, 48], [1, 2, 60]]
        songs = {i: dict(builderMic=i, builderNotes=notes if i == 1 else [[0, 1, 45]], builderLead=i == 4)
                 for i in range(1, 5)}
        events = [dict(mic=2, time=0, values={"voice": -3, "tal.reset": True, "tal_source_level": 50}),
                  dict(mic=3, time=0, values={"voice": -8}),
                  dict(mic=0, time=0, values={"voice": -7, "plugin": "Other"})]
        result = controls.performance_cues(desk, songs, events)
        self.assertEqual(controls.wanted(result), {0: controls.MIDI_CHOIR + "9", 1: controls.MIDI_CHOIR + "1",
                                                   2: controls.MIDI_CHOIR + "1", 3: "Other"})
        self.assertEqual(result[1]["values"]["tal_source_level"], 0)
        self.assertNotIn("tal.reset", result[1]["values"])
        self.assertEqual(events[0]["values"]["voice"], -3)
        desk.force_midi = False
        self.assertIs(controls.performance_cues(desk, songs, events), events)

    def test_missing_tuner_never_opens_a_dry_bounce(self):
        import plugin_controls as controls
        from types import SimpleNamespace
        desk = SimpleNamespace(offline=True, strips=[dict(voice=0, plugin="")], audio=SimpleNamespace(call=lambda *a: 0))
        desk.plugin_panels = [controls.PluginControls(desk, 0)]
        with patch.object(controls, "installed", return_value={"Auto-Tune EFX+": Path("other.vst3")}):
            with self.assertRaisesRegex(ValueError, "not installed"):
                controls.ready(desk, [dict(mic=1, values=dict(plugin=controls.MIDI_CHOIR + "2"))])


if __name__ == "__main__":
    unittest.main()
