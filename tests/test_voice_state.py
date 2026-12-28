"""Exercise voice plugin state, persistence, MIDI targets, TAL, and scored voices on the v7 desk."""
import sys
import json
import tempfile
import unittest
import wave
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from desk import (RUBBER_CHORD, PITCH_SHIFT, CHORD_TUNE, TUNELET, TAL_VOCODER,
                  VOCODER_HOLD, VOICE_OPTIONS, Desk, Gtk, strip)
from dial import Dial
from desk_audio import DeskAudio
from desk_midi import decode
from performance_controls import MIC_EFFECTS, octaves
from tal_pad import TalPad
from vocoder_controls import VOCODER_PRESETS


def pump():
    while Gtk.events_pending():
        Gtk.main_iteration()


def walk(root):
    yield root
    if isinstance(root, Gtk.Container):
        for child in root.get_children():
            yield from walk(child)


class VoiceState(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for name in ("bed", "drums"):
            with wave.open(str(root / (name + ".wav")), "wb") as wav:
                wav.setparams((2, 2, 48000, 0, "NONE", ""))
                wav.writeframes(bytes(48000 * 4))
        song = dict(id="notes", title="Notes", label="Notes", track="notes", start=0,
                    end=1, loop=True, bpm=120, rows={}, score=dict(events=[[0, [69]]], duration=1))
        songs = {"notes": song, "words": dict(song, id="words", track="words", score=None,
                                              title="Words", label="Words")}
        self.songs = songs
        for context in (patch("desk.catalog", return_value=songs), patch("desk.STATE", root / "state"),
                        patch("desk.playback_files", return_value=(root / "bed.wav", root / "drums.wav")),
                        patch.object(DeskAudio, "resources")):
            context.start()
            self.addCleanup(context.stop)
        self.desk = self.open_desk()

    def open_desk(self):
        desk = Desk()
        self.addCleanup(desk.window.destroy)
        self.assertFalse(hasattr(desk, "mic_setups"))
        self.assertFalse(hasattr(desk, "all_mics"))
        return desk

    def assign(self, desk, lane, field, key):
        desk.set_song_assignment(lane, field, key)
        desk.configure()
        desk.assignment_changed(lane + 1)

    def assert_voices(self, desk, voices):
        self.assertEqual([s["voice"] for s in desk.strips], voices)

    def test_pitch_shift_is_local_to_the_mic_and_survives_relaunch(self):
        desk = self.desk
        routes = list(desk.session["routes"])
        desk.voice(1, PITCH_SHIFT)
        controls = desk.midi_map.maps.controls
        controls["mic.2.semitones"].w.set_value(-4)
        controls["mic.2.pitch_wet"].w.set_value(70)
        controls["mic.2.preserve_formants"].w.set_active(False)
        self.assertIn("mic.2.semitones", desk.chains_view.mic_chains[1].dials)
        desk.flush()
        restored = self.open_desk()
        self.assertEqual(restored.session["routes"], routes)
        self.assertEqual([s["semitones"] for s in restored.strips], [3, -4, 3, 3])
        self.assertEqual(restored.strips[1]["pitch_wet"], 70)
        self.assertFalse(restored.strips[1]["preserve_formants"])
        self.assertIn("mic.2.semitones", restored.chains_view.mic_chains[1].dials)
        restored.voice(1, 0)
        self.assertNotIn("mic.2.semitones", restored.chains_view.mic_chains[1].dials)

    def test_each_mic_remembers_its_own_harmony_mix(self):
        desk = self.desk
        controls = desk.midi_map.maps.controls
        self.assertNotIn("desk.lead_vocal_mode", controls)
        self.assertNotIn("desk.harmony_mix", controls)
        keys = ("harmony_level_db", "harmony_pan", "harmony_width")
        values_by_mic = {2: (4, -25, 65), 4: (-3, 50, 20)}
        # The knobs are there when the song has written harmonies.
        self.assertNotIn("mic.2.harmony_level_db", desk.chains_view.mic_chains[1].dials)
        for song in self.songs.values():
            song["backingHarmonyMs"] = [[0, 1000, [4]]]
        desk = self.open_desk()
        for mic in values_by_mic:
            self.assign(desk, mic - 1, "lyrics", "words")
        pump()
        for mic, values in values_by_mic.items():
            for key, value in zip(keys, values):
                dial = desk.chains_view.mic_chains[mic - 1].dials[f"mic.{mic}.{key}"]
                self.assertTrue(dial.get_mapped())
                dial.set_value(value)
        desk.flush()
        restored = self.open_desk()
        for mic, values in values_by_mic.items():
            self.assertEqual(tuple(restored.strips[mic - 1][key] for key in keys), values)

    def test_each_mic_keeps_its_own_effects_and_the_panel_switches_them(self):
        desk = self.desk
        chain = desk.chains_view.mic_chains[1]
        rest = {key: value for key, *_, value, _ in MIC_EFFECTS}
        self.assertEqual({key: desk.strips[1][key] for key in rest}, rest)
        for kind, key, start in (("filter", "filter_presence", 6), ("drive", "drive", 6), ("double", "double", 45),
                                 ("flange", "flange", 50)):
            chain._add_device(kind)
            dial = chain.dials["mic.2." + key]
            self.assertTrue(dial.get_mapped())
            self.assertEqual(desk.strips[1][key], start)
            dial.set_value(start + 2)
            power = next(w for w in walk(chain.strip) if w.get_name() == f"chain.mic.2.{kind}.enabled")
            power.set_active(False)
            pump()
            self.assertEqual(desk.strips[1][key], 0)
            self.assertEqual(chain.dials["mic.2." + key].value_text(0), "Off")
            next(w for w in walk(chain.strip) if w.get_name() == f"chain.mic.2.{kind}.enabled").set_active(True)
            pump()
            self.assertEqual(desk.strips[1][key], start + 2)
        chain._add_device("delay")
        chain.dials["mic.2.delay_tone"].set_value(octaves(2000))
        self.assertEqual(chain.dials["mic.2.delay_tone"].value_text(octaves(2000)), "2.0 kHz")
        saved = dict(desk.strips[1])
        desk.flush()
        restored = self.open_desk()
        for key in rest:
            self.assertEqual(restored.strips[1][key], saved[key], key)
            self.assertEqual(restored.strips[0][key], rest[key], key)

    def test_rubber_band_engines_follow_the_selected_mic(self):
        desk = self.desk
        controls = desk.midi_map.maps.controls
        engine = controls["mic.2.vocal_engine"].w
        self.assertEqual(engine.get_active_id(), "tunelet")
        engine.set_active_id("rubberband")
        self.assertEqual(desk.get_lane_control(1, "vocal_engine"), "rubberband")
        desk.set_lane_control(1, "vocal_engine", "tunelet")
        self.assertEqual(engine.get_active_id(), "tunelet")
        desk.set_lane_control(1, "vocal_engine", "rubberband")
        desk.voice(0, RUBBER_CHORD)
        self.assertFalse(desk.vocal_engines[0].get_sensitive())
        desk.flush()
        restored = self.open_desk()
        self.assertEqual(restored.strips[0]["voice"], RUBBER_CHORD)
        self.assertEqual([s["vocal_engine"] for s in restored.strips],
                         ["tunelet", "rubberband", "tunelet", "tunelet"])
        restored.voice(0, 0)
        self.assertTrue(restored.vocal_engines[0].get_sensitive())

    def test_rubber_chord_sounds_are_inline_in_chain(self):
        from chord_controls import SOUNDS

        desk = self.desk
        panel = desk.vocoder_panels[0]
        chord = panel.chord
        other = desk.vocoder_panels[1].chord
        controls = desk.midi_map.maps.controls
        desk.voice(0, RUBBER_CHORD)
        for key in ("wet", "voices", "tone", "detune", "drive"):
            self.assertIn("mic.1.chord." + key, desk.chains_view.mic_chains[0].dials)
            self.assertTrue(desk.chains_view.mic_chains[0].dials["mic.1.chord." + key].get_mapped(), key)
        self.assertIn("mic.1.vocoder.7", desk.chains_view.mic_chains[0].dials)
        self.assertIn("mic.1.stereo_width", desk.chains_view.mic_chains[0].dials)
        self.assertEqual(chord.sound.get_active_id(), "Original")
        original = deepcopy(desk.strips[0]["vocoder"])
        with patch.object(desk.audio, "call", wraps=desk.audio.call) as call:
            for name, values in SOUNDS.items():
                if name == "Original":
                    continue
                chord.sound.set_active_id(name)
                call.assert_any_call("rubber_chord", 0, *values)
            controls["mic.1.chord.wet"].w.set_value(42)
            self.assertEqual(chord.sound.get_active_id(), "Custom")
        self.assertEqual(other.sound.get_active_id(), "Original")
        self.assertEqual(desk.strips[0]["vocoder"], original)
        chord.sound.set_active_id("Soft backing")
        desk.flush()
        restored = self.open_desk()
        recalled = restored.vocoder_panels[0].chord
        self.assertEqual(recalled.sound.get_active_id(), "Soft backing")
        recalled.dials[0].set_value(80)
        self.assertEqual(recalled.sound.get_active_id(), "Custom")

    def test_live_vocal_defaults_and_per_mic_choices_survive_relaunch(self):
        controls = self.desk.midi_map.maps.controls
        for i in range(1, 5):
            self.assertEqual(controls[f"mic.{i}.vocal_mode"].w.get_active_id(), "autoharmony")
            self.assertEqual(controls[f"mic.{i}.retune_ms"].w.get_value(), 40)
        controls["mic.2.vocal_mode"].w.set_active_id("autotune")
        controls["mic.3.retune_ms"].w.set_value(0)
        controls["mic.4.vocal_mode"].w.set_active_id("off")
        self.desk.flush()
        restored = self.open_desk()
        self.assertEqual([s["vocal_mode"] for s in restored.strips], ["autoharmony", "autotune", "autoharmony", "off"])
        self.assertEqual([s["retune_ms"] for s in restored.strips], [40, 40, 0, 40])
        self.assertEqual(restored.pitch_mask(3), 0)

    def test_default_and_switched_mic_controls_change_the_rendered_sound(self):
        import numpy as np
        from audio import FP
        from clip_clock import ClipClock
        from test_backing_harmonies import RATE, hz, pitch, vowel

        audio = self.desk.audio
        clip = dict(
            start=0.0, end=6.0, track="notes", bpm=120, key="C major", backingHarmonyMs=[[0, 6000, [4]]]
        )
        audio.prepare_track(np.zeros(12 * RATE, "i2"), None, clip)
        audio.call("stage_clock", *audio.clock_args(ClipClock(clip)))
        audio.call("launch_at", -1, 0)
        audio.call("transport", 0, 1)
        audio.call("live", 0, 1)
        mic = vowel(np.full(RATE, 60.29))
        inputs = (FP * 4)(mic.ctypes.data_as(FP))
        controls = self.desk.midi_map.maps.controls

        def render():
            stereo = np.zeros((2, RATE), "f4")
            audio.call("render", inputs, *(x.ctypes.data_as(FP) for x in stereo), RATE)
            return stereo.mean(axis=0)[RATE // 2 :]

        defaults = render()
        controls["mic.1.vocal_engine"].w.set_active_id("rubberband")
        rubber_harmony = render()
        controls["mic.1.vocal_mode"].w.set_active_id("autotune")
        rubber_lead = render()
        controls["mic.1.vocal_engine"].w.set_active_id("tunelet")
        tuned = render()
        controls["mic.1.vocal_mode"].w.set_active_id("off")
        dry = render()
        band = np.abs(np.fft.rfftfreq(len(tuned), 1 / RATE) - hz(64)) < 4

        def harmony_energy(pcm):
            return np.max(np.abs(np.fft.rfft(pcm * np.hanning(len(pcm))))[band])

        self.assertGreater(harmony_energy(rubber_harmony), 20 * harmony_energy(rubber_lead))
        self.assertAlmostEqual(pitch(rubber_lead), 60.0, delta=.06)
        self.assertGreater(np.std(rubber_lead - tuned), .005)
        self.assertGreater(harmony_energy(defaults), 20 * harmony_energy(tuned))
        self.assertAlmostEqual(pitch(tuned), 60.0, delta=0.06)
        self.assertAlmostEqual(pitch(dry), 60.29, delta=0.06)

    def test_release_reaches_zero_and_is_restored_independently_on_four_mics(self):
        from performance_controls import CONTROLS
        expected = [0, 1, 5, 300]
        for lane, ms in enumerate(expected):
            self.desk.voice(lane, 1 if lane % 2 else VOCODER_HOLD)
            dial = self.desk.chains_view.mic_chains[lane].dials[f"mic.{lane+1}.vocoder.3"]
            self.assertTrue(dial.get_mapped())
            self.assertEqual(dial.get_adjustment().get_lower(), 0)
            self.assertEqual(CONTROLS[f"mic.{lane+1}.vocoder.3"][1:3], (0, 300))
            dial.set_value(ms)
        self.desk.window.destroy()
        restored = self.open_desk()
        self.assertEqual([p.controls[3].get_value() for p in restored.vocoder_panels], expected)
        self.assertEqual([s["vocoder"][3] for s in restored.strips], expected)

    def test_clear_and_tal_expose_live_controls_in_chain(self):
        d = self.desk
        d.voice(1, 1)
        panel = d.vocoder_panels[1]
        chain = d.chains_view.mic_chains[1]
        for idx in (0, 1, 2, 3, 4, 5, 7):
            self.assertIn(f"mic.2.vocoder.{idx}", chain.dials)
            self.assertIsInstance(chain.dials[f"mic.2.vocoder.{idx}"], Dial)
        self.assertIn("mic.2.stereo_width", chain.dials)
        self.assertNotIn("mic.2.tal_source_level", chain.dials)
        panel.preset.set_active_id("Tight speech")
        self.assertEqual(d.strips[1]["vocoder"], VOCODER_PRESETS["Tight speech"])
        panel.controls[7].set_value(0)
        panel.controls[0].set_value(82)
        panel.width.set_value(34)
        self.assertEqual(panel.preset.get_active_id(), "Custom")
        self.assertEqual(d.strips[0]["vocoder"], strip(None)["vocoder"])

        d.voice(1, TAL_VOCODER)
        self.assertIn("mic.2.tal_source_level", chain.dials)
        self.assertEqual(panel.source.get_value(), 0)
        panel.source.set_value(63)
        self.assertEqual(d.strips[0]["tal_source_level"], 0)
        d.voice(1, VOCODER_HOLD)
        self.assertNotIn("mic.2.tal_source_level", chain.dials)
        self.assertEqual(panel.controls[0].get_value(), 82)
        d.voice(0, CHORD_TUNE)
        d.voice(2, TAL_VOCODER)
        d.voice(3, TUNELET)
        d.window.destroy()

        restored = self.open_desk()
        self.assert_voices(restored, [CHORD_TUNE, VOCODER_HOLD, TAL_VOCODER, TUNELET])
        panel = restored.vocoder_panels[1]
        self.assertEqual(panel.preset.get_active_id(), "Custom")
        self.assertEqual(panel.controls[0].get_value(), 82)
        self.assertEqual(panel.controls[7].get_value(), 0)
        self.assertEqual(panel.width.get_value(), 34)
        panel.preset.set_active_id("Smooth vowels")
        self.assertEqual(restored.strips[1]["vocoder"], VOCODER_PRESETS["Smooth vowels"])
        restored.voice(1, TAL_VOCODER)
        self.assertEqual(panel.source.get_value(), 63)

    def test_all_tal_parameters_are_reachable_inline_and_restore_per_mic(self):
        d = self.desk
        d.voice(0, TAL_VOCODER)
        menu = d.tal_panels[0]
        by_name = {p.name.decode(): i for i, p in enumerate(menu.params)}
        fixed = {by_name["inputmode"], by_name["sidechain"]}
        midi_cc = {i for i, p in enumerate(menu.params) if p.name.startswith(b"MIDI CC ")}
        self.assertEqual(set(menu.sliders), set(range(len(menu.params))) - fixed - midi_cc)
        self.assertEqual(len(menu.sliders), 36)
        for index in fixed:
            param = menu.params[index]
            self.assertTrue(param.flags & 2)
            self.assertEqual(param.initial, 0)
            self.assertNotIn(index, menu.sliders)
        for band in range(11):
            i = by_name[f"vocoderband{band:02}"]
            self.assertEqual(menu.sliders[i].get_accessible().get_name(), f"Band {band+1}")
        volume = by_name["volume"]
        self.assertIsInstance(menu.sliders[volume], Dial)
        chain = d.chains_view.mic_chains[0]
        self.assertIn(menu.sliders[volume].get_name(), chain.dials)
        self.assertTrue(chain.dials[menu.sliders[volume].get_name()].get_mapped())
        saw = by_name["sawvolume"]
        transpose = menu.sliders[by_name["osctranspose"]]
        self.assertEqual(transpose.value_text(transpose.get_value()), "Score")
        self.assertEqual(transpose.value_text(2/3), "+1 oct")
        voices = menu.sliders[by_name["polymode"]]
        self.assertEqual(voices.value_text(voices.get_value()), "Poly")
        self.assertEqual(voices.value_text(0), "Mono")
        menu.sliders[volume].set_value(.23)
        menu.sliders[saw].set_value(.55)
        self.assertEqual(d.strips[1]["tal_params"], {})
        legacy = {str(menu.params[by_name["inputmode"]].id): 2/3,
                  str(menu.params[by_name["sidechain"]].id): 1}
        d.strips[0]["tal_params"].update(legacy)
        d.save()
        d.window.destroy()
        restored = self.open_desk()
        menu = restored.tal_panels[0]
        self.assertAlmostEqual(menu.sliders[volume].get_value(), .23, places=3)
        self.assertAlmostEqual(menu.sliders[saw].get_value(), .55, places=3)
        self.assertFalse(legacy.keys() & menu.saved.keys())
        menu.restore({**legacy, str(menu.params[saw].id): .4})
        self.assertAlmostEqual(menu.sliders[saw].get_value(), .4)
        self.assertFalse(legacy.keys() & menu.saved.keys())
        menu.reset()
        self.assertEqual(restored.strips[0]["tal_params"], {})
        self.assertAlmostEqual(menu.sliders[saw].get_value(), .9)

    def test_two_midi_axes_shape_five_tal_controls_and_inline_pad(self):
        d = self.desk
        d.voice(0, TAL_VOCODER)
        panel, voice = d.tal_panels[0], d.vocoder_panels[0]
        pad = next(w for w in walk(d.chains_view.mic_chains[0].strip) if isinstance(w, TalPad))
        maps = d.midi_map.maps
        dials = panel.by_name
        targets = ((dials[b"pulsevolume"], 11, 0, 60), (dials[b"noisevolume"], 11, 0, 38),
                   (dials[b"harmonics"], 11, 0, 35), (voice.source, 12, 0, 70),
                   (voice.controls[0], 12, 100, 22))
        maps.mode(True)
        for dial, cc, low, high in targets:
            key = dial.get_name()
            self.assertIn(key, maps.controls)
            d.midi_map.select(key)
            self.assertEqual(maps.event(decode("Pad", 0xb0, cc, 127), 0), key)
            d.midi_map.show_options()
            d.midi_map.low.set_value(low)
            d.midi_map.high.set_value(high)
        maps.mode(False)
        for now, (x, y) in enumerate(((127, 0), (64, 64), (0, 127))):
            maps.event(decode("Pad", 0xb0, 11, x), now)
            maps.event(decode("Pad", 0xb0, 12, y), now)
            maps.advance(now + .03)
            for dial, cc, low, high in targets:
                expected = low + (high-low)*(x if cc == 11 else y)/127
                self.assertAlmostEqual(dial.get_value()/dial.get_adjustment().get_upper(),
                                       expected/100, delta=.005)
            self.assertAlmostEqual(dials[b"sawvolume"].get_value(), .9)
            self.assertEqual(d.strips[1]["tal_params"], {})
            edge, singer, custom = pad.position()
            self.assertAlmostEqual(edge, x/127, delta=.002)
            self.assertAlmostEqual(singer, y/127, delta=.008)
            self.assertFalse(custom)
        dials[b"pulsevolume"].set_value(.9)
        self.assertTrue(pad.position()[2])
        d.voice(0, VOCODER_HOLD)
        self.assertFalse(any(isinstance(w, TalPad) for w in walk(d.chains_view.mic_chains[0].strip)))
        d.voice(0, TAL_VOCODER)
        self.assertTrue(any(isinstance(w, TalPad) for w in walk(d.chains_view.mic_chains[0].strip)))
        self.assertAlmostEqual(dials[b"pulsevolume"].get_value(), .9)

    def test_existing_vocoder_tweaks_survive_the_new_controls(self):
        from desk import STATE, settings
        state = self.desk.session
        state["strips"][0]["vocoder"] = [55, 50, 2, 16]
        state["strips"][1]["vocoder"] = [100, 100, 15, 300]
        state["strips"][2]["vocoder"] = [86, 60, 8, 45, 2, 65, -1]
        STATE.write_text(json.dumps(state))
        restored = settings()["strips"]
        self.assertEqual(restored[0]["vocoder"], strip(None)["vocoder"])
        self.assertEqual(restored[1]["vocoder"], [100, 100, 15, 300, 0, 55, 0, 100])
        self.assertEqual(restored[2]["vocoder"], [86, 60, 8, 45, 2, 65, 0, 100])

    def test_scored_playlist_uses_tal_and_remembers_choices_without_changing_the_room(self):
        d = self.desk
        def play(d, key):
            d.load_playlist_item(dict(song=key, targets={}), False)
            d.install()
        play(d, "notes")
        self.assert_voices(d, [TAL_VOCODER]*3 + [0])
        self.assertEqual([(s["vocoder"][0], s["tal_source_level"]) for s in d.strips],
                         [(73, 24), (71, 26), (74, 23), (100, 0)])
        d.vocoder_panels[0].source.set_value(9)
        d.voice(1, 0)
        green = d.tal_panels[2]
        chorus = next(i for i, p in enumerate(green.params) if p.name == b"chorus")
        green.apply_parameter(chorus, .36)
        d.configure()
        self.assert_voices(d, [TAL_VOCODER, 0, TAL_VOCODER, 0])
        play(d, "words")
        self.assert_voices(d, [0]*4)
        self.assertEqual(d.strips[0]["tal_source_level"], 0)
        self.assertEqual(green.saved, {})
        play(d, "notes")
        self.assert_voices(d, [TAL_VOCODER, 0, TAL_VOCODER, 0])
        self.assertEqual(d.strips[0]["tal_source_level"], 9)
        self.assertAlmostEqual(green.value(chorus), .36)
        d.window.destroy()
        fresh = self.open_desk()
        self.assert_voices(fresh, [0]*4)
        play(fresh, "notes")
        self.assert_voices(fresh, [TAL_VOCODER, 0, TAL_VOCODER, 0])
        self.assertEqual(fresh.strips[0]["tal_source_level"], 9)
        self.assertAlmostEqual(fresh.tal_panels[2].value(chorus), .36)

    def test_explicit_save_cancels_pending_tal_capture_before_relaunch(self):
        from gi.repository import GLib
        d = self.desk
        d.load_playlist_item(dict(song="notes", targets={}), False)
        d.install()
        self.assertIn(1, d.scored_mics)
        d.mic_mix.volumes[1].set_value(125)
        context = GLib.MainContext.default()
        pending = d.dirty
        self.assertIsNotNone(context.find_source_by_id(pending))
        d.flush()
        self.assertIsNone(context.find_source_by_id(pending))
        d.vocoder_panels[1].source.set_value(12)
        pending = d.dirty
        self.assertIsNotNone(context.find_source_by_id(pending))
        d.window.destroy()
        self.assertIsNone(context.find_source_by_id(pending))
        fresh = self.open_desk()
        self.assertEqual(fresh.mic_mix.volumes[1].get_value(), 125)
        fresh.load_playlist_item(dict(song="notes", targets={}), False)
        self.assertEqual(fresh.strips[1]["tal_source_level"], 12)

    def test_direct_voice_pick_does_not_overwrite_the_playlist_sound(self):
        d = self.desk
        item = dict(song="notes", targets={})
        d.load_playlist_item(item, False)
        d.vocoder_panels[0].source.set_value(13)
        d.load_playlist_item(None, False)
        self.assign(d, 0, "anchor", "notes")
        d.voice(0, 0)
        d.flush()
        self.assertEqual(d.strips[0]["voice"], 0)
        d.load_playlist_item(item, False)
        self.assertEqual(d.strips[0]["voice"], TAL_VOCODER)
        self.assertEqual(d.strips[0]["tal_source_level"], 13)
        d.load_playlist_item(None, False)
        self.assertEqual(d.strips[0]["voice"], 0)

    def test_ordinary_mic_requires_tal_and_playable_notes(self):
        d = self.desk
        self.assign(d, 0, "anchor", "words")
        self.assert_voices(d, [0]*4)
        call = d.audio.call
        for missing in ("tal_ready", "export_notes"):
            with patch.object(d.audio, "call", side_effect=lambda k, *a: 0 if k == missing else call(k, *a)):
                self.assign(d, 0, "anchor", "notes")
                self.assert_voices(d, [0]*4)
                self.assertEqual(d.strips[0]["tal_params"], {})
        d.configure()
        self.assert_voices(d, [TAL_VOCODER, 0, 0, 0])
        self.assign(d, 0, "anchor", "words")
        self.assert_voices(d, [0]*4)

    def test_borrowed_score_keeps_its_own_mix_and_native_voice_during_tal_outage(self):
        d = self.desk
        plain = dict(song="words", targets={})
        d.load_playlist_item(plain, False)
        self.assign(d, 0, "anchor", "notes")
        d.vocoder_panels[0].source.set_value(9)
        d.voice(0, 1)
        patch_values = dict(d.tal_panels[0].saved)
        d.window.destroy()
        fresh = self.open_desk()
        fresh.load_playlist_item(plain, False)
        self.assertEqual(fresh.strips[0]["tal_source_level"], 0)
        call = fresh.audio.call
        with patch.object(fresh.audio, "call", side_effect=lambda k, *a: 0 if k == "tal_ready" else call(k, *a)):
            self.assign(fresh, 0, "anchor", "notes")
            self.assertEqual(fresh.strips[0]["voice"], 1)
            self.assign(fresh, 0, "anchor", "words")
        self.assertEqual(fresh.strips[0]["tal_source_level"], 0)
        self.assign(fresh, 0, "anchor", "notes")
        self.assertEqual(fresh.strips[0]["tal_source_level"], 9)
        self.assertEqual(fresh.tal_panels[0].saved, patch_values)

    def test_picker_changes_only_one_voice_with_a_score_and_linked_mics(self):
        d = self.desk
        self.assign(d, 0, "anchor", "notes")
        self.assign(d, 0, "lyrics", "words")
        d.set_song_assignment(1, "anchor", "mic:0")
        d.set_song_assignment(2, "anchor", "mic:1")
        d.configure()
        controls = deepcopy(d.strips)
        expected = [TAL_VOCODER]*3 + [0]
        self.assert_voices(d, expected)
        for lane, voice in [(1, 1), (1, 3), (0, 1), (2, 2), (1, 3), (1, 1), (0, 0), (1, 0)]:
            with self.subTest(lane=lane, voice=VOICE_OPTIONS[voice]):
                d.voice(lane, voice)
                expected[lane] = voice
                self.assert_voices(d, expected)
                self.assertEqual(d.strips, [dict(s, voice=v) for s, v in zip(controls, expected)])

    def test_assignment_follow_backing_and_relaunch_preserve_explicit_voices(self):
        d = self.desk
        voices = [3, 0, 1, 2]
        for i, v in enumerate(voices):
            d.voice(i, v)
        d.set_song_assignment(1, "anchor", "mic:0")
        d.set_song_assignment(2, "anchor", "mic:1")
        for key in ("notes", "words", "notes"):
            self.assign(d, 0, "anchor", key)
            self.assign(d, 1, "lyrics", key)
            d.active_source_slot = 2
            d.strips[1]["playback_mode"] = "stripped"
            d.select_source()
            d.install()
            d.tick()
            self.assertEqual(d.playing_slot, 2)
            self.assertEqual(d.selected_mix[2], "stripped")
            self.assert_voices(d, voices)
            self.assertEqual(d.strips[1]["anchor"], "mic:0")
            self.assertEqual(d.strips[2]["anchor"], "mic:1")
        d.window.destroy()
        restored = self.open_desk()
        self.assert_voices(restored, voices)
        self.assertTrue(all(s["lyrics"] is None for s in restored.strips))
        self.assign(restored, 1, "anchor", "notes")
        self.assert_voices(restored, voices)
