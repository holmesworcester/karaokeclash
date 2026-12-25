"""Exercise the voice picker across linked mic strips, song changes and relaunch."""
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
                  VOCODER_HOLD, VOCODER_PRESETS, VOICE_OPTIONS, Desk, Gtk, strip)
from dial import Dial
from desk_audio import DeskAudio
from desk_midi import decode


def choose(menu, key):
    popover = menu.get_popover()
    popover.popup()
    scroll = next(w for w in popover.get_child() if isinstance(w, Gtk.ScrolledWindow))
    rows = scroll.get_child().get_child()
    row = next(row for row in rows if row.key == key)
    if not row.get_sensitive():
        raise ValueError(f"Unavailable menu choice: {key}")
    rows.emit("row-activated", row)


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
        for context in (patch("desk.catalog", return_value=songs), patch("desk.STATE", root / "state"),
                        patch("desk.playback_files", return_value=(root / "bed.wav", root / "drums.wav")),
                        patch.object(DeskAudio, "resources")):
            context.start()
            self.addCleanup(context.stop)
        self.desk = self.open_desk()

    def open_desk(self):
        desk = Desk()
        self.addCleanup(desk.window.destroy)
        windows = desk.mic_setups
        self.assertFalse(any(w.get_visible() for w in windows))
        for lane, name in enumerate(("Red", "Gold", "Green", "Blue")):
            desk.midi_map.maps.controls[f"mic.{lane + 1}.setup"].w.clicked()
            self.assertEqual([w.get_mapped() for w in windows], [i <= lane for i in range(4)])
            self.assertEqual(windows[lane].get_title(), name + " mic")
            self.assertIs(desk.cells[lane][2].get_toplevel(), windows[lane])
        return desk

    def assert_voices(self, desk, voices):
        self.assertEqual([strip["voice"] for strip in desk.strips], voices)
        self.assertEqual([cell[2].get_label() for cell in desk.cells], [VOICE_OPTIONS[v] for v in voices])

    def vocal_widgets(self):
        def controls(root):
            yield root
            if isinstance(root, Gtk.Container):
                for child in root.get_children():
                    yield from controls(child)

        return {w.get_name(): w for window in self.desk.mic_setups for w in controls(window)}

    def test_pitch_shift_is_local_to_the_mic_and_survives_relaunch(self):
        desk = self.desk
        routes = list(desk.session["routes"])
        choose(desk.cells[1][2], PITCH_SHIFT)
        self.assertEqual([panel.get_visible() for panel in desk.pitch_panels], [False, True, False, False])
        controls = desk.midi_map.maps.controls
        controls["mic.2.semitones"].w.set_value(-4)
        controls["mic.2.pitch_wet"].w.set_value(70)
        controls["mic.2.preserve_formants"].w.set_active(False)
        desk.flush()
        restored = self.open_desk()
        self.assertEqual(restored.session["routes"], routes)
        self.assertEqual([s["semitones"] for s in restored.strips], [3, -4, 3, 3])
        self.assertEqual(restored.strips[1]["pitch_wet"], 70)
        self.assertFalse(restored.strips[1]["preserve_formants"])
        self.assertTrue(restored.pitch_panels[1].get_visible())
        choose(restored.cells[1][2], 0)
        self.assertFalse(restored.pitch_panels[1].get_visible())

    def test_each_mic_opens_and_remembers_its_own_harmony_mix(self):
        desk = self.desk
        controls = desk.midi_map.maps.controls
        self.assertNotIn("desk.lead_vocal_mode", controls)
        self.assertNotIn("desk.harmony_mix", controls)
        keys = ("harmony_level_db", "harmony_pan", "harmony_width")
        settings = {2: (4, -25, 65), 4: (-3, 50, 20)}
        for mic, values in settings.items():
            button = controls[f"mic.{mic}.harmony_mix"].w
            # A mapped hardware button also works while its mic window is closed.
            button.get_toplevel().hide()
            button.clicked()
            self.assertTrue(button.get_mapped())
            for key, value in zip(keys, values):
                slider = controls[f"mic.{mic}.{key}"].w
                self.assertTrue(slider.get_mapped())
                slider.set_value(value)
            desk.harmony_mixes[mic - 1].popdown()
        desk.flush()
        restored = self.open_desk()
        for mic, values in settings.items():
            self.assertEqual(tuple(restored.strips[mic - 1][key] for key in keys), values)

    def test_rubber_band_engines_follow_the_selected_mic_and_preset(self):
        desk = self.desk
        controls = desk.midi_map.maps.controls
        engine = controls["mic.2.vocal_engine"].w
        self.assertEqual(engine.get_active_id(), "tunelet")
        self.assertTrue(engine.get_mapped())
        engine.set_active_id("rubberband")
        self.assertEqual(desk.preset_controls[1].bindings["vocal_engine"][2](), "rubberband")
        desk.preset_controls[1].set_control("vocal_engine", "tunelet")
        self.assertEqual(engine.get_active_id(), "tunelet")
        desk.preset_controls[1].set_control("vocal_engine", "rubberband")
        choose(desk.cells[0][2], RUBBER_CHORD)
        self.assertEqual(desk.cells[0][2].get_label(), "Chord Tune (Rubber Band)")
        self.assertFalse(desk.vocal_engines[0].get_sensitive())
        self.assertFalse(desk.vocoder_panels[0].menu.get_visible())
        self.assertTrue(desk.vocoder_panels[0].inline.get_mapped())
        self.assertFalse(desk.vocal_modes[0].get_mapped())
        self.assertFalse(desk.pitch_panels[0].get_visible())
        desk.flush()
        restored = self.open_desk()
        self.assertEqual(restored.strips[0]["voice"], RUBBER_CHORD)
        self.assertEqual([s["vocal_engine"] for s in restored.strips],
                         ["tunelet", "rubberband", "tunelet", "tunelet"])
        choose(restored.cells[0][2], 0)
        self.assertTrue(restored.vocal_engines[0].get_sensitive())

    def test_rubber_chord_sounds_are_inline_and_compare_is_temporary(self):
        from chord_controls import SOUNDS

        desk = self.desk
        panel = desk.vocoder_panels[0]
        chord = panel.chord
        other = desk.vocoder_panels[1].chord
        controls = desk.midi_map.maps.controls
        self.assertFalse(chord.sound.get_mapped())
        choose(desk.cells[0][2], RUBBER_CHORD)
        for key in ("wet", "voices", "tone", "detune", "drive", "sound", "formants", "compare"):
            self.assertTrue(controls["mic.1.chord." + key].w.get_mapped(), key)
        self.assertTrue(panel.controls[7].get_mapped())
        self.assertTrue(panel.width.get_mapped())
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
            chord.compare.clicked()
            call.assert_any_call("rubber_chord", 0, 0, *SOUNDS["Overdrive"][1:])
            chord.compare.clicked()
            call.assert_any_call("rubber_chord", 0, 42, *SOUNDS["Overdrive"][1:])
        self.assertEqual(other.sound.get_active_id(), "Original")
        self.assertEqual(desk.strips[0]["vocoder"], original)
        chord.compare.clicked()
        choose(desk.cells[0][2], 0)
        self.assertFalse(chord.compare.get_active())
        self.assertFalse(chord.sound.get_mapped())
        self.assertTrue(desk.vocal_modes[0].get_mapped())
        choose(desk.cells[0][2], RUBBER_CHORD)
        chord.sound.set_active_id("Soft backing")
        chord.compare.clicked()
        desk.flush()
        restored = self.open_desk()
        recalled = restored.vocoder_panels[0].chord
        self.assertEqual(recalled.sound.get_active_id(), "Soft backing")
        self.assertFalse(recalled.compare.get_active())
        restored.preset_controls[0].set_control("chord.wet", 80)
        self.assertEqual(recalled.dials[0].get_value(), 80)
        self.assertEqual(recalled.sound.get_active_id(), "Custom")

    def test_live_vocal_defaults_and_per_mic_choices_survive_relaunch(self):
        widgets = self.vocal_widgets()
        for i in range(1, 5):
            self.assertEqual(widgets[f"mic.{i}.vocal_mode"].get_active_id(), "autoharmony")
            self.assertEqual(widgets[f"mic.{i}.retune_ms"].get_value(), 40)
        widgets["mic.2.vocal_mode"].set_active_id("autotune")
        widgets["mic.3.retune_ms"].set_value(0)
        widgets["mic.4.vocal_mode"].set_active_id("off")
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
        widgets = self.vocal_widgets()

        def render():
            stereo = np.zeros((2, RATE), "f4")
            audio.call("render", inputs, *(x.ctypes.data_as(FP) for x in stereo), RATE)
            return stereo.mean(axis=0)[RATE // 2 :]

        defaults = render()
        widgets["mic.1.vocal_engine"].set_active_id("rubberband")
        rubber_harmony = render()
        widgets["mic.1.vocal_mode"].set_active_id("autotune")
        rubber_lead = render()
        widgets["mic.1.vocal_engine"].set_active_id("tunelet")
        tuned = render()
        widgets["mic.1.vocal_mode"].set_active_id("off")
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

    def test_hear_button_shows_follow_target_and_resolved_song(self):
        d = self.desk
        mode = d.hear_modes[1]
        self.assertEqual(mode.get_label(), "Autotune")
        d.cells[0][1].assign("notes")
        d.cells[1][0].assign("words")
        choose(mode, "mic:0")
        choose(d.cells[1][2], 3)
        self.assertEqual(mode.get_label(), "Follow Red")
        self.assertIn("Notes", mode.get_accessible().get_name())
        self.assertEqual(d.test.song_key(1), "words")
        choose(d.cells[1][2], 1)
        self.assertIn("notes", d.cells[1][2].get_tooltip_text())
        self.assertEqual(mode.get_label(), "Follow Red")
        d.cells[0][1].assign("words")
        self.assertIn("Words", mode.get_tooltip_text())
        self.assertIn("No vocoder score", d.cells[1][2].get_tooltip_text())
        choose(mode, "autotune")
        self.assertEqual(mode.get_label(), "Autotune")
        d.cells[1][1].assign("notes")
        self.assertEqual(mode.get_label(), "Song")
        self.assertIn("Notes", mode.get_tooltip_text())

    def test_release_reaches_zero_and_is_restored_independently_on_four_mics(self):
        from performance_controls import CONTROLS
        expected = [0, 1, 5, 300]
        for lane, ms in enumerate(expected):
            choose(self.desk.cells[lane][2], 1 if lane % 2 else VOCODER_HOLD)
            dial = self.desk.vocoder_panels[lane].controls[3]
            self.assertTrue(dial.get_mapped())
            self.assertEqual(dial.get_adjustment().get_lower(), 0)
            self.assertEqual(CONTROLS[f"mic.{lane+1}.vocoder.3"][1:3], (0,300))
            dial.set_value(ms)
        self.desk.window.destroy()
        restored = self.open_desk()
        self.assertEqual([p.controls[3].get_value() for p in restored.vocoder_panels], expected)
        self.assertEqual([s["vocoder"][3] for s in restored.strips], expected)

    def test_clear_and_hold_expose_the_live_controls_on_the_selected_pane(self):
        d = self.desk
        choose(d.cells[1][2], 1)
        panel = d.vocoder_panels[1]
        self.assertIs(panel.get_toplevel(), d.mic_setups[1])
        self.assertTrue(panel.preset.get_mapped())
        self.assertTrue(panel.reset.get_mapped())
        self.assertTrue(panel.width.get_mapped())
        self.assertFalse(panel.source.get_mapped())
        self.assertFalse(panel.menu.get_mapped())
        self.assertFalse(d.vocoder_panels[0].inline.get_mapped())
        for i, control in panel.controls.items():
            self.assertTrue(control.get_mapped())
            if i != 6:
                self.assertIsInstance(control, Dial)
        panel.preset.set_active_id("Tight speech")
        self.assertEqual(d.strips[1]["vocoder"], VOCODER_PRESETS["Tight speech"])
        panel.controls[7].set_value(0)
        panel.controls[0].set_value(82)
        panel.controls[6].set_active_id("-1")
        panel.width.set_value(34)
        d.preset_controls[1].bindings["lead"][3](42)
        self.assertEqual(panel.preset.get_active_id(), "Custom")
        self.assertEqual(d.strips[0]["vocoder"], strip(None)["vocoder"])

        # The right-click preset belongs to the dial on this pane.
        panel.controls[0].emit("popup-menu")
        self.assertEqual(d.preset_controls[1].scope.get_active_id(), "vocoder.0")
        d.preset_controls[1].get_popover().popdown()
        choose(d.cells[1][2], TAL_VOCODER)
        self.assertIn("silent", d.cells[1][2].get_tooltip_text())
        self.assertTrue(panel.inline.get_mapped())
        self.assertTrue(d.tal_panels[1].get_mapped())
        self.assertEqual(panel.labels[0].get_text(), "Wet level")
        self.assertTrue(panel.source.get_mapped())
        self.assertFalse(panel.voicing.get_mapped())
        self.assertEqual(panel.source.get_value(), 0)
        panel.source.set_value(63)
        self.assertEqual(d.strips[0]["tal_source_level"], 0)
        panel.source.emit("popup-menu")
        self.assertEqual(d.preset_controls[1].scope.get_active_id(), "tal_source_level")
        d.preset_controls[1].get_popover().popdown()
        self.assertFalse(panel.controls[1].get_mapped())
        self.assertFalse(panel.controls[5].get_mapped())
        choose(d.cells[1][2], VOCODER_HOLD)
        self.assertFalse(panel.source.get_mapped())
        self.assertTrue(panel.controls[1].get_mapped())
        self.assertEqual(panel.labels[0].get_text(), "Dry / Wet")
        self.assertFalse(d.tal_panels[1].get_mapped())
        self.assertEqual(panel.controls[0].get_value(), 82)
        choose(d.cells[0][2], CHORD_TUNE)
        harmony = d.vocoder_panels[0]
        harmony.menu.get_popover().popup()
        self.assertEqual(harmony.labels[0].get_text(), "Harmony level")
        self.assertTrue(harmony.voicing.get_mapped())
        self.assertFalse(harmony.controls[6].get_mapped())
        self.assertEqual(harmony.voicing.get_active_text(), "Score harmony")
        harmony.voicing.set_active_id("1")
        self.assertEqual(harmony.controls[6].get_active_id(), "0")
        self.assertFalse(harmony.controls[1].get_mapped())
        self.assertFalse(harmony.controls[7].get_mapped())
        harmony.menu.get_popover().popdown()
        choose(d.cells[2][2], TAL_VOCODER)
        choose(d.cells[3][2], TUNELET)
        d.vocoder_panels[3].voicing.set_active_id("3")
        d.window.destroy()

        restored = self.open_desk()
        self.assertEqual([cell[2].get_label() for cell in restored.cells],
                         ["Chord Tune (Chorale VST3)", "Vocoder Hold", "TAL Vocoder", "Chord Tune (Tunelet)"])
        panel = restored.vocoder_panels[1]
        self.assertTrue(panel.controls[0].get_mapped())
        self.assertEqual(panel.preset.get_active_id(), "Custom")
        self.assertEqual(panel.controls[0].get_value(), 82)
        self.assertEqual(panel.controls[7].get_value(), 0)
        self.assertEqual(panel.controls[6].get_active_id(), "-1")
        self.assertEqual(panel.width.get_value(), 34)
        self.assertEqual(restored.vocoder_panels[0].voicing.get_active_text(), "Speech range")
        self.assertEqual(restored.vocoder_panels[3].voicing.get_active_text(), "Near singer")
        self.assertEqual(restored.strips[0]["lead"], 70)
        self.assertEqual(restored.strips[1]["lead"], 42)
        panel.preset.set_active_id("Smooth vowels")
        self.assertEqual(restored.strips[1]["vocoder"], VOCODER_PRESETS["Smooth vowels"])
        panel.reset.clicked()
        self.assertEqual(panel.preset.get_active_id(), "Balanced")
        self.assertEqual(restored.strips[1]["vocoder"], strip(None)["vocoder"])
        self.assertEqual(panel.width.get_value(), 100)
        choose(restored.cells[1][2], TAL_VOCODER)
        self.assertTrue(panel.source.get_mapped())
        self.assertEqual(panel.source.get_value(), 63)
        choose(restored.cells[1][2], 0)
        self.assertFalse(panel.inline.get_mapped())
        self.assertTrue(panel.menu.get_mapped())

    def test_all_tal_parameters_are_reachable_and_restore_per_mic(self):
        d = self.desk
        choose(d.cells[0][2], TAL_VOCODER)
        menu = d.tal_panels[0]
        self.assertTrue(menu.get_visible())
        self.assertTrue(menu.get_mapped())
        by_name = {p.name.decode(): i for i, p in enumerate(menu.params)}
        self.assertEqual(len(menu.midi), 16*130)
        fixed = {by_name["inputmode"], by_name["sidechain"]}
        self.assertEqual(set(menu.sliders) | set(menu.midi.values()), set(range(len(menu.params))) - fixed)
        self.assertEqual(len(menu.params)-len(menu.midi)-len(fixed), 36)
        for index in fixed:
            param = menu.params[index]
            self.assertTrue(param.flags & 2)
            self.assertEqual(param.initial, 0)
            self.assertNotIn(f"tal.{param.id}", d.preset_controls[0].bindings)
        for band in range(11):
            i = by_name[f"vocoderband{band:02}"]
            self.assertEqual(menu.sliders[i].get_accessible().get_name(), f"Band {band+1}")
        volume = by_name["volume"]
        self.assertIsInstance(menu.sliders[volume], Dial)
        self.assertTrue(menu.sliders[volume].get_mapped())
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
        self.assertTrue(menu.get_mapped())
        self.assertAlmostEqual(menu.sliders[volume].get_value(), .23, places=3)
        self.assertAlmostEqual(menu.sliders[saw].get_value(), .55, places=3)
        self.assertFalse(legacy.keys() & menu.saved.keys())
        menu.restore({**legacy, str(menu.params[saw].id): .4})
        self.assertAlmostEqual(menu.sliders[saw].get_value(), .4)
        self.assertFalse(legacy.keys() & menu.saved.keys())
        menu.reset()
        self.assertEqual(restored.strips[0]["tal_params"], {})
        self.assertAlmostEqual(menu.sliders[saw].get_value(), .9)
        choose(restored.cells[0][2], CHORD_TUNE)
        self.assertFalse(menu.get_visible())

    def test_two_midi_axes_shape_five_tal_controls_across_tabs(self):
        d = self.desk
        choose(d.cells[0][2], TAL_VOCODER)
        panel, voice = d.tal_panels[0], d.vocoder_panels[0]
        maps = d.midi_map.maps
        dials = {p.name: panel.sliders[i] for i, p in enumerate(panel.params) if i in panel.sliders}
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
            edge, singer, custom = panel.pad.position()
            self.assertAlmostEqual(edge, x/127, delta=.002)
            self.assertAlmostEqual(singer, y/127, delta=.008)
            self.assertFalse(custom)
        dials[b"pulsevolume"].set_value(.9)
        self.assertTrue(panel.pad.position()[2])
        choose(d.cells[0][2], VOCODER_HOLD)
        self.assertFalse(panel.pad.get_mapped())
        choose(d.cells[0][2], TAL_VOCODER)
        self.assertTrue(panel.pad.get_mapped())
        self.assertAlmostEqual(dials[b"pulsevolume"].get_value(), .9)

    def test_pane_and_local_presets_recall_across_mics_and_relaunch(self):
        d = self.desk
        source, dest = d.preset_controls[:2]
        d.cells[1][0].assign("words")
        d.cells[0][0].assign("notes")
        d.audio.version_labels["notes"] = {"all": "All parts", "focus": "Focused part"}
        d.configure()
        midi = d.midi_controls[0]
        self.assertTrue(midi.get_mapped())
        self.assertEqual(midi.get_active_id(), "all")
        midi.set_active_id("focus")
        source.bindings["midi_hold"][3](True)
        choose(d.cells[0][2], TAL_VOCODER)
        tal = d.tal_panels[0]
        volume = next(i for i, p in enumerate(tal.params) if p.name == b"volume")
        dial = tal.sliders[volume]
        dial.set_value(.357)
        dial.emit("popup-menu")
        self.assertEqual(source.scope.get_active_id(), f"tal.{tal.params[volume].id}")
        source.name.set_text("Quiet output")
        source.write.clicked()
        source.scope.set_active_id("pane")
        source.name.set_text("Wide robot")
        source.write.clicked()
        source.get_popover().popdown()
        dest.get_popover().popup()
        dest.scope.set_active_id("pane")
        dest.names.set_active_id("Wide robot")
        dest.recall.clicked()
        self.assertEqual(d.strips[1]["lyrics"], "words")
        self.assertEqual(d.strips[1]["voice"], TAL_VOCODER)
        self.assertEqual(d.strips[1]["midi_version"], "focus")
        self.assertTrue(dest.bindings["midi_hold"][2]())
        self.assertEqual(d.midi_controls[1].get_active_id(), "all")
        target = d.tal_panels[1]
        self.assertAlmostEqual(target.sliders[volume].get_value(), .357)
        target.sliders[volume].set_value(.95)
        d.strips[1]["lead"] = 23
        target.sliders[volume].emit("popup-menu")
        dest.names.set_active_id("Quiet output")
        dest.recall.clicked()
        self.assertAlmostEqual(target.sliders[volume].get_value(), .357)
        self.assertEqual(d.strips[1]["lead"], 23)
        self.assertEqual(d.strips[2]["tal_params"], {})
        d.window.destroy()
        fresh = self.open_desk()
        self.assertIn("Wide robot", fresh.session["presets"]["pane"])
        self.assertEqual(fresh.strips[0]["midi_version"], "focus")
        self.assertTrue(fresh.preset_controls[0].bindings["midi_hold"][2]())
        choose(fresh.cells[0][2], VOCODER_HOLD)
        self.assertFalse(fresh.tal_panels[0].get_visible())
        self.assertTrue(fresh.midi_controls[0].get_visible())

    def test_existing_vocoder_tweaks_survive_the_new_controls(self):
        from desk import STATE, settings
        state = self.desk.session
        state["strips"][0]["vocoder"] = [55, 50, 2, 16]
        state["strips"][1]["vocoder"] = [100, 100, 15, 300]
        state["strips"][2]["vocoder"] = [86, 60, 8, 45, 2, 65, -1]
        STATE.write_text(json.dumps(state))
        restored = settings()["strips"]
        self.assertEqual(restored[0]["vocoder"], strip(None)["vocoder"])
        self.assertEqual(restored[1]["vocoder"], [100,100,15,300,0,55,0,100])
        self.assertEqual(restored[2]["vocoder"], [86,60,8,45,2,65,-1,100])

    def test_scored_playlist_uses_tal_and_remembers_choices_without_changing_the_room(self):
        d = self.desk
        def play(d, key):
            d.load_playlist_item(dict(song=key, targets={}), False)
            d.install()
        play(d, "notes")
        self.assert_voices(d, [TAL_VOCODER]*3 + [0])
        self.assertEqual([(s["vocoder"][0], s["tal_source_level"]) for s in d.strips],
                         [(73,24), (71,26), (74,23), (100,0)])
        d.vocoder_panels[0].source.set_value(9)
        choose(d.cells[1][2], 0)
        green = d.tal_panels[2]
        chorus = next(i for i,p in enumerate(green.params) if p.name == b"chorus")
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
        d.test.levels[1].set_value(40)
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
        self.assertEqual(fresh.test.levels[1].get_value(), 40)
        fresh.load_playlist_item(dict(song="notes", targets={}), False)
        self.assertEqual(fresh.strips[1]["tal_source_level"], 12)

    def test_direct_voice_pick_does_not_overwrite_the_playlist_sound(self):
        d = self.desk
        item = dict(song="notes", targets={})
        d.load_playlist_item(item, False)
        d.vocoder_panels[0].source.set_value(13)
        d.load_playlist_item(None, False)
        d.cells[0][1].assign("notes")
        choose(d.cells[0][2], 0)
        d.flush()
        self.assertEqual(d.strips[0]["voice"], 0)
        d.load_playlist_item(item, False)
        self.assertEqual(d.strips[0]["voice"], TAL_VOCODER)
        self.assertEqual(d.strips[0]["tal_source_level"], 13)
        d.load_playlist_item(None, False)
        self.assertEqual(d.strips[0]["voice"], 0)

    def test_ordinary_mic_requires_tal_and_playable_notes(self):
        d = self.desk
        d.cells[0][1].assign("words")
        self.assert_voices(d, [0]*4)
        call = d.audio.call
        for missing in ("tal_ready", "export_notes"):
            with patch.object(d.audio, "call", side_effect=lambda k,*a: 0 if k==missing else call(k,*a)):
                d.cells[0][1].assign("notes")
                self.assert_voices(d, [0]*4)
                self.assertEqual(d.strips[0]["tal_params"], {})
        d.configure()
        self.assert_voices(d, [TAL_VOCODER, 0, 0, 0])
        d.cells[0][1].assign("words")
        self.assert_voices(d, [0]*4)

    def test_borrowed_score_keeps_its_own_mix_and_native_voice_during_tal_outage(self):
        d = self.desk
        plain = dict(song="words", targets={})
        d.load_playlist_item(plain, False)
        d.cells[0][1].assign("notes")
        d.vocoder_panels[0].source.set_value(9)
        choose(d.cells[0][2], 1)
        patch_values = dict(d.tal_panels[0].saved)
        d.window.destroy()
        fresh = self.open_desk()
        fresh.load_playlist_item(plain, False)
        self.assertEqual(fresh.strips[0]["tal_source_level"], 0)
        call = fresh.audio.call
        with patch.object(fresh.audio, "call", side_effect=lambda k,*a: 0 if k=="tal_ready" else call(k,*a)):
            fresh.cells[0][1].assign("notes")
            self.assertEqual(fresh.strips[0]["voice"], 1)
            fresh.cells[0][1].assign("words")
        self.assertEqual(fresh.strips[0]["tal_source_level"], 0)
        fresh.cells[0][1].assign("notes")
        self.assertEqual(fresh.strips[0]["tal_source_level"], 9)
        self.assertEqual(fresh.tal_panels[0].saved, patch_values)

    def test_picker_changes_only_one_voice_with_a_score_and_linked_mics(self):
        d = self.desk
        d.cells[0][1].assign("notes")
        d.cells[0][0].assign("words")
        d.set_song_assignment(1, "anchor", "mic:0")
        d.set_song_assignment(2, "anchor", "mic:1")
        d.configure()
        controls = deepcopy(d.strips)
        expected = [TAL_VOCODER]*3 + [0]
        self.assert_voices(d, expected)
        # Include repeated selections and both directions of the reported transition.
        for lane, voice in [(1, 1), (1, 3), (0, 1), (2, 2), (1, 3), (1, 1), (0, 0), (1, 0)]:
            with self.subTest(lane=lane, voice=VOICE_OPTIONS[voice]):
                choose(d.cells[lane][2], voice)
                expected[lane] = voice
                self.assert_voices(d, expected)
                self.assertEqual(d.strips, [dict(strip, voice=v) for strip, v in zip(controls, expected)])

    def test_assignment_follow_backing_and_relaunch_preserve_explicit_voices(self):
        d = self.desk
        voices = [3, 0, 1, 2]
        for i, v in enumerate(voices):
            choose(d.cells[i][2], v)
        d.set_song_assignment(1, "anchor", "mic:0")
        d.set_song_assignment(2, "anchor", "mic:1")
        for key in ("notes", "words", "notes"):
            d.cells[0][1].assign(key)
            d.cells[1][0].assign(key)
            d.source_buttons[2].clicked()
            d.mix_controls[2].set_active_id("mute")
            d.mix_controls[2].set_active_id("stripped")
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
        restored.cells[1][1].assign("notes")
        self.assert_voices(restored, voices)
