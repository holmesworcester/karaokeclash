"""End-to-end Xvfb tests for the two-screen Ableton-style device chains and .oke compose desk."""
import ctypes as C
import json
from contextlib import ExitStack
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import cairo
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from audio import FP
import stage_effects
from audience import BACKING_BACKGROUND, BackingPane, MIC_NAMES
from desk import Desk, Gdk, Gtk, PITCH_SHIFT, RUBBER_CHORD, TALK_BOX, TAL_VOCODER, settings
from desk_audio import DeskAudio
from device_chain import _active_voice_spec, _select_voice_plugin
from dial import Dial
from oke_compose import song_to_oke_blocks
from tal_pad import TalPad

RATE = 48000


def pump(seconds=0.04):
    until = time.monotonic() + seconds
    while True:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if time.monotonic() >= until:
            return
        time.sleep(0.004)


def walk(widget):
    yield widget
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            yield from walk(child)


def point(widget, x, y):
    top = widget.get_toplevel()
    tx, ty = widget.translate_coordinates(top, x, y)
    _, ox, oy = top.get_window().get_origin()
    return tx + ox, ty + oy


def pointer(*args):
    with subprocess.Popen(["xdotool", *map(str, args)]) as proc:
        while proc.poll() is None:
            pump(0.005)
        if proc.returncode:
            raise subprocess.CalledProcessError(proc.returncode, proc.args)
    pump(0.04)


def render(desk, frames, mic0=None):
    inputs = (FP * 4)()
    if mic0 is not None:
        inputs[0] = mic0.ctypes.data_as(FP)
    left, right = np.zeros((2, frames), dtype="f4")
    desk.audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), frames)
    return np.stack((left, right))


class DeskChainsAndCompose(unittest.TestCase):
    def _make_desk(self, songs=None):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        state = directory / "session.json"
        if songs is None:
            songs = {
                "doin": dict(
                    id="doin", title="Doin’ It Right", label="Doin’ It Right", track="doin",
                    artist="Daft Punk", bpm=90, start=0, end=20, loop=False,
                    rows={"lead": [
                        (["If", "you", "do", "it", "right"], [(100, 300), (300, 500), (500, 700), (700, 900), (900, 1200)]),
                        (["let", "it", "go", "all", "night"], [(2000, 2200), (2200, 2400), (2400, 2600), (2600, 2800), (2800, 3200)]),
                    ]},
                ),
                "blue": dict(
                    id="blue", title="Blue Monday", label="Blue Monday", track="blue",
                    artist="New Order", bpm=130, start=0, end=20, loop=False,
                    rows={"lead": [
                        (["How", "does", "it", "feel"], [(100, 400), (400, 700), (700, 1000), (1000, 1400)]),
                    ]},
                ),
            }
        imports_dir = directory / "imports"
        imports_dir.mkdir()
        self.enterContext(patch.dict(os.environ, KARAOKE_MIDI_ZONE=str(directory / "zone"),
                                     KARAOKE_SONG_BUILDER_DB=str(directory / "takes.sqlite3")))
        self.enterContext(patch("desk.STATE", state))
        self.enterContext(patch("desk.catalog", return_value=songs))
        self.enterContext(patch("song_import.IMPORTS", imports_dir))
        self.enterContext(patch.object(DeskAudio, "resources"))
        desk = Desk()
        self.addCleanup(desk.window.destroy)
        desk.open_audio = lambda: True
        desk.window.unmaximize()
        desk.window.resize(1260, 680)
        desk.window.present()
        pump(0.15)
        return desk, state

    def test_everything_about_the_picture_is_on_the_row_of_the_singers_screen(self):
        desk, state = self._make_desk()
        show, block = desk.stage_show, desk.chains_view.main_screen

        def place(widget):
            x, y = widget.translate_coordinates(desk.window, 0, 0)
            return x, y, x + widget.get_allocated_width(), y + widget.get_allocated_height()

        def click(widget):
            # As a hand does it: the pointer arrives first, which takes away the tooltip of the button before.
            x, y = point(widget, widget.get_allocated_width() // 2, widget.get_allocated_height() // 2)
            pointer("mousemove", x, y - 2)
            pointer("mousemove", x, y)
            pointer("mousedown", 1)
            pointer("mouseup", 1)
            pump(.3)

        # It stands beside the picture of the whole screen, under the music and the mics.
        left, top, right, bottom = place(block)
        rows = desk.mic_mix.get_children()
        self.assertGreaterEqual(top, place(rows[-1])[1])
        self.assertLessEqual(bottom, place(rows[-1])[3])
        self.assertLessEqual(right, place(desk.chains_view.crowd_chain)[0])
        for button in (w for w in walk(block) if isinstance(w, Gtk.Button) and (w.get_visible() or w.get_name() != "stage.extra")):
            self.assertTrue(button.get_mapped() and top <= place(button)[1] and place(button)[3] <= bottom, button.get_name())
        # It needs no more room than a row has on the smallest window, and that one is 1024 wide.
        self.assertLessEqual(block.get_preferred_height()[0], rows[0].get_preferred_height()[0])
        self.assertLessEqual(desk.window.get_preferred_width()[0], 1024)
        # The rows of the music and of the mics have none of it.
        elsewhere = [w.get_name() or "" for chain in desk.chains_view.chains for w in walk(chain)]
        self.assertTrue(elsewhere)
        self.assertFalse([name for name in elsewhere if name.startswith(("stage.", "screen.", "crowd.")) or ".fx." in name or name.endswith(".screen")])

        titles = {theme["name"]: theme["title"] for theme in show.themes}
        self.assertEqual(block.label.get_text(), titles[show.theme])
        with patch.object(show, "start") as start:
            click(block.theme)
            self.assertTrue(desk.screen_menu.get_visible())
            self.assertEqual(desk.screen_menu.get_relative_to(), block.theme)
            click(desk.screen_menu.themes["fighter"])
            self.assertEqual((show.theme, block.label.get_text()), ("fighter", titles["fighter"]))
            start.assert_called_once()
            desk.screen_menu.popdown()
            pump(.3)
            # The spark opens the same menu from its own place.
            click(desk.look_button)
            self.assertEqual(desk.screen_menu.get_relative_to(), desk.look_button)
            click(desk.screen_menu.themes["robots"])
            desk.screen_menu.popdown()
            pump(.3)
        self.assertEqual(block.label.get_text(), titles["robots"])

        # Windows, callouts and pointer are the menu's own switches, seen from here.
        faces = {w.get_name(): w for w in walk(block) if isinstance(w, Gtk.ToggleButton)}
        self.assertEqual({n for n in faces if n.startswith("screen.")}, {f"screen.fx.{k}" for k in ("hits", *stage_effects.NAMES)})
        click(faces["screen.fx.glitch"])
        self.assertEqual([strip["fx.glitch"] for strip in desk.strips], [100] * 4)
        click(faces["screen.fx.glitch"])
        self.assertEqual([strip["fx.glitch"] for strip in desk.strips], [0] * 4)
        for name, key, value in (("stage.panes.2", "panes", "2"), ("stage.callouts.off", "callouts", "off"), ("stage.pointer.on", "pointer", "on")):
            for _ in range(2):  # A second click on the choice that is on leaves it on.
                click(faces[name])
                self.assertEqual(getattr(show, key), value)
                lit = [n for n, w in faces.items() if n.startswith(f"stage.{key}.") and w.get_active()]
                self.assertEqual(lit, [name])
            self.assertTrue(desk.screen_menu.choices[key, value].get_active())
        desk.screen_menu.choices["panes", "4"].clicked()
        self.assertTrue(faces["stage.panes.4"].get_active())
        self.assertFalse(faces["stage.panes.2"].get_active())

        # A theme written in a song is the one named, for as long as songs may choose.
        show.write_choice("theme", "casino")
        self.assertEqual(block.label.get_text(), titles["casino"])
        self.assertIn("The song chose it", block.theme.get_tooltip_text())
        show.set_follow(False)
        self.assertEqual(block.label.get_text(), titles["robots"])
        # A theme with a switch of its own brings a button for it, which is gone with the theme. There is room for it.
        extra = desk.midi_map.maps.controls["stage.extra"].w
        self.assertFalse(extra.get_visible())
        next(theme for theme in show.themes if theme["name"] == "robots")["switch"] = dict(title="Petals", about="Loose petals")
        show.changed()
        pump(.3)
        self.assertEqual((extra.get_label(), extra.get_mapped(), extra.get_active()), ("Petals", True, True))
        self.assertLessEqual(place(extra)[2], place(block)[2])
        self.assertGreater(block.label.get_allocated_width(), 80)
        self.assertLessEqual(desk.window.get_preferred_width()[0], 1024)
        click(extra)
        self.assertFalse(show.extra)
        with patch.object(show, "start"):
            show.choose("casino")
            pump(.2)
            self.assertEqual((extra.get_visible(), show.extra), (False, True))
            show.choose("robots")
            pump(.2)
        self.assertEqual((extra.get_mapped(), extra.get_active()), (True, False))
        # Another theme is one click away in both views, in a strip no wider than a mic's.
        strips = [row.get_children()[1].get_allocated_width() for row in rows]
        self.assertLessEqual(strips[-1], min(strips[:-1]))
        with patch.object(show, "start"):
            for tab in (desk.tab_compose, desk.tab_audio):
                click(tab)
                after, other = (next(w for w in walk(rows[-1]) if w.get_name() == f"stage.{key}") for key in ("next", "random"))
                before = show.scene()
                click(after)
                self.assertNotEqual(show.scene(), before)
                before = show.scene()
                click(other)
                self.assertNotEqual(show.scene(), before)
            show.choose("robots")
        desk.flush()
        saved = json.loads(state.read_text())
        self.assertEqual([saved[k] for k in ("stage_theme", "stage_panes", "stage_callouts", "stage_pointer", "stage_off")], ["robots", "4", "off", "on", ["robots"]])

    def test_theme_optional_effects_toggle_and_persistence(self):
        desk, state = self._make_desk()
        show, block = desk.stage_show, desk.chains_view.main_screen
        self.assertIsNone(block.theme_fx.get_parent())
        self.assertIsNone(block.theme_fx_toggle.get_parent())
        with patch.object(show, "start"):
            show.choose("robots")
        pump(.2)
        # Single optional effect (like laserdisc's Gravity Blast alongside Petals) renders as a direct 1-click toggle pill.
        robots = next(theme for theme in show.themes if theme["name"] == "robots")
        robots["switch"] = dict(title="Petals", about="Loose petals")
        robots["effects"] = [dict(key="blast", title="Gravity Blast", about="Cloud Atlas spherical shockwaves")]
        show.changed()
        pump(.2)
        self.assertIsNotNone(block.theme_fx_toggle.get_parent())
        self.assertIsNone(block.theme_fx.get_parent())
        self.assertTrue(block.theme_fx_toggle.get_mapped())
        self.assertEqual((block.theme_fx_toggle.get_label(), block.theme_fx_toggle.get_active()), ("Gravity Blast", False))
        self.assertLessEqual(desk.window.get_preferred_width()[0], 1024)
        block.theme_fx_toggle.set_active(True)
        pump(.1)
        self.assertEqual(show.active_theme_effects, ["blast"])
        with patch.object(show, "start"):
            show.choose("casino")
            pump(.1)
            self.assertIsNone(block.theme_fx_toggle.get_parent())
            show.choose("robots")
            pump(.1)
        self.assertIsNotNone(block.theme_fx_toggle.get_parent())
        self.assertTrue(block.theme_fx_toggle.get_active())
        self.assertEqual(show.active_theme_effects, ["blast"])
        desk.flush()
        saved = json.loads(state.read_text())
        self.assertEqual(saved["stage_theme_fx"], {"robots": ["blast"]})
        show.clear_theme_effects()
        pump(.1)
        self.assertEqual(show.active_theme_effects, [])
        self.assertFalse(block.theme_fx_toggle.get_active())

    def test_top_bar_icons_tooltips_no_hamburger_no_bpm_and_tab_switching(self):
        desk, _ = self._make_desk()
        # No hamburger menu; controls & BPM live in the pinned top-right corner bar (zero global top bar).
        self.assertFalse(hasattr(desk, "settings_menu"))
        self.assertEqual(desk.mic_mix.translate_coordinates(desk.window, 0, 0)[1], 0)
        self.assertTrue(desk.audio_io_button.get_mapped())
        self.assertTrue(desk.audience_button.get_mapped())
        self.assertTrue(desk.audio_io_button.get_tooltip_text().startswith("Audio I/O — "))
        self.assertTrue(desk.audience_button.get_tooltip_text().startswith("Audience window — "))
        self.assertTrue(desk.tab_compose.get_tooltip_text().startswith("Playlist — "))
        self.assertTrue(desk.tab_audio.get_tooltip_text().startswith("Audio chains — "))
        self.assertTrue(desk.midi_map.toggle.get_tooltip_text().startswith("MIDI map — "))
        # MIDI map toggle, New, and Save are icon-only (no text labels); Save as is keyboard-only.
        self.assertIsNone(desk.midi_map.toggle.get_label())
        self.assertIsNone(desk.compose_view.new_btn.get_label())
        self.assertIsNone(desk.compose_view.save_btn.get_label())
        self.assertFalse(hasattr(desk.compose_view, "save_as_btn"))
        self.assertTrue(desk.compose_view.new_btn.get_tooltip_text().startswith("New — "))
        self.assertEqual(desk.compose_view.save_btn.get_tooltip_text(), "Save (Ctrl+S) · Save as (Ctrl+Shift+S)")
        # Playlist/Chains toggle sits at the far top-right, to the right of tempo and other icons.
        win_w = desk.window.get_allocated_width()
        tempo_x = desk.tempo.translate_coordinates(desk.window, 0, 0)[0]
        toggle_x = desk.tab_audio.translate_coordinates(desk.window, 0, 0)[0]
        self.assertGreater(tempo_x, win_w * 0.5)
        self.assertGreater(toggle_x, tempo_x)
        # No "BPM" text label, no "Mute all", no "All mics", no legacy mic_setups windows, no hidden widgets.
        labels = [w.get_text() for w in walk(desk.corner_tools) if isinstance(w, Gtk.Label)]
        self.assertNotIn("BPM", labels)
        # The mode toggles are icons that light up when selected, and Fill repeats is gone.
        self.assertFalse(hasattr(desk, "repeat_button"))
        for button, name in ((desk.duo_button, "2 players"), (desk.force_midi_button, "Force MIDI")):
            self.assertIsNone(button.get_label())
            self.assertIsInstance(button.get_child(), Gtk.DrawingArea)
            self.assertEqual(button.get_accessible().get_name(), name)
            self.assertTrue(button.get_style_context().has_class("mode-btn"))
        for removed in (
            "_aux_window", "take_controls", "quant", "room_back", "room_forward",
            "all_mics", "all_mics_button", "mic_setups", "mute", "check",
            "preset_controls", "audition", "source_buttons", "mix_controls",
            "loop_controls", "hear_modes", "pair_controls", "midi_controls",
        ):
            self.assertFalse(hasattr(desk, removed), removed)
        self.assertFalse(hasattr(desk.mic_mix, "setup_buttons"))
        self.assertFalse(hasattr(desk.mic_mix, "shared"))
        self.assertFalse(hasattr(desk.library, "open_actions"))
        self.assertNotIsInstance(desk.playlist, Gtk.Widget)
        self.assertNotIsInstance(desk.versions, Gtk.Widget)
        self.assertNotIsInstance(desk.version_rack, Gtk.Widget)

        # Audience window icon toggles the real stage window.
        self.assertFalse(desk.audience_button.get_active())
        desk.audience_button.clicked()
        pump(0.08)
        self.assertTrue(desk.stage.get_visible())
        self.assertTrue(desk.audience_button.get_active())
        desk.audience_button.clicked()
        pump(0.08)
        self.assertFalse(desk.stage.get_visible())
        self.assertFalse(desk.audience_button.get_active())

        # View switcher clearly tracks active state and Tab switches screens everywhere.
        self.assertEqual(desk.current_screen, "audio")
        self.assertTrue(desk.tab_audio.get_active())
        self.assertFalse(desk.tab_compose.get_active())
        self.assertTrue(desk.chains_view.get_mapped())
        self.assertFalse(desk.compose_view.get_mapped())

        desk.window.set_focus(None)
        ev = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
        ev.keyval = Gdk.KEY_Tab
        ev.state = 0
        self.assertTrue(desk.transport_key(desk.window, ev))
        pump(0.08)
        self.assertEqual(desk.current_screen, "compose")
        self.assertTrue(desk.tab_compose.get_active())
        self.assertFalse(desk.tab_audio.get_active())
        self.assertTrue(desk.compose_view.get_mapped())

        # Transport & scrubber live directly above the .oke editor in Compose.
        self.assertTrue(desk.seek.get_mapped())
        self.assertIs(desk.seek.get_parent(), desk.compose_view.transport_bar)
        self.assertLess(
            desk.seek.translate_coordinates(desk.window, 0, 0)[1],
            desk.compose_view.editor.translate_coordinates(desk.window, 0, 0)[1],
        )

        # Tab switches screens even when focused inside the .oke editor (spaces are used for indenting).
        desk.compose_view.editor.grab_focus()
        pump(0.04)
        before_text = desk.compose_view.editor_text()
        self.assertTrue(desk.compose_view._intercept_tab(desk.compose_view.editor, ev))
        pump(0.08)
        self.assertEqual(desk.current_screen, "audio")
        self.assertEqual(desk.compose_view.editor_text(), before_text)
        self.assertTrue(desk.tab_audio.get_active())
        self.assertFalse(desk.tab_compose.get_active())

        # Clicking the Playlist icon switches to compose, and Audio chains switches back.
        desk.tab_compose.clicked()
        pump(0.06)
        self.assertEqual(desk.current_screen, "compose")
        desk.tab_audio.clicked()
        pump(0.08)
        self.assertEqual(desk.current_screen, "audio")
        self.assertTrue(desk.tab_audio.get_active())
        self.assertFalse(desk.tab_compose.get_active())

    def test_equal_height_dock_rows_with_monochrome_backing_and_live_meters(self):
        desk, _ = self._make_desk()
        rows = desk.mic_mix.get_children()
        self.assertEqual([r.get_accessible().get_name() for r in rows], ["Backing", *MIC_NAMES, "Screen"])
        heights = [r.get_allocated_height() for r in rows]
        self.assertLessEqual(max(heights) - min(heights), 2, heights)

        # Backing preview is monochrome (#1b1d1e background) and faders match their dark preview backgrounds.
        from audience import PANE_BACKGROUNDS
        backing_pane = desk.mic_mix.previews[0]
        self.assertIsInstance(backing_pane, BackingPane)
        self.assertTrue(backing_pane.monochrome)
        w, h = max(40, backing_pane.get_allocated_width()), max(40, backing_pane.get_allocated_height())
        surf = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
        backing_pane.draw(cairo.Context(surf))
        surf.flush()
        px = np.frombuffer(surf.get_data(), dtype=np.uint8).reshape(h, w, 4)[..., 2::-1]
        expected_bg = [(BACKING_BACKGROUND >> 16) & 255, (BACKING_BACKGROUND >> 8) & 255, BACKING_BACKGROUND & 255]
        np.testing.assert_allclose(px[1, 1], expected_bg, atol=2)
        np.testing.assert_allclose(desk.backing_volume.color, [c / 255 for c in expected_bg], atol=0.01)
        for lane, fader in enumerate(desk.mic_mix.volumes):
            bg = PANE_BACKGROUNDS[lane]
            np.testing.assert_allclose(
                fader.color,
                [((bg >> 16) & 255) / 255, ((bg >> 8) & 255) / 255, (bg & 255) / 255],
                atol=0.01,
            )

        # Backing preview shows the backing song's lead lyrics (not mic 1's loop chant) in .oke arrangements.
        desk.songs["built-v1-mic-1"] = dict(
            id="built-v1-mic-1", label="Technologic", track="built-v1", builderVersion="v1",
            builderMic=1, builderLead=False, rows={"lead": [(["Buy", "it"], [(0, 400), (400, 800)])]},
        )
        desk.songs["built-v1-mic-0"] = dict(
            id="built-v1-mic-0", label="Sweet Dreams", track="built-v1", builderVersion="v1",
            builderMic=4, builderLead=True, rows={"lead": [(["Sweet", "dreams"], [(0, 500), (500, 1000)])]},
        )
        self.assertIs(
            backing_pane.song_for(desk.songs["built-v1-mic-1"], None),
            desk.songs["built-v1-mic-0"],
        )

        # Persistent dock stays mapped across both screens and volume faders ignore scroll events.
        for screen in ("audio", "compose"):
            desk.set_screen(screen)
            pump(0.05)
            self.assertTrue(desk.mic_mix.get_mapped())
            for fader in (desk.backing_volume, *desk.mic_mix.volumes):
                self.assertTrue(fader.get_mapped())
        for fader in (desk.backing_volume, desk.mic_mix.volumes[0]):
            before = fader.get_value()
            x, y = point(fader, fader.get_allocated_width() // 2, fader.get_allocated_height() // 2)
            pointer("mousemove", x, y, "click", 4, "click", 5)
            self.assertEqual(fader.get_value(), before)

    def test_device_chain_fold_reorder_add_power_bypass_and_persistence(self):
        desk, state = self._make_desk()
        chain = desk.chains_view.mic_chains[0]
        self.assertEqual([d["kind"] for d in chain.devices], ["chant", "gate", "comp", "voice", "reverb", "limiter"])
        # Chant is expanded first; Comp is before Voice and folded by default; Voice is expanded by default.
        self.assertFalse(chain.devices[0]["folded"])
        self.assertTrue(chain.devices[2]["folded"])
        self.assertFalse(chain.devices[3]["folded"])

        # Double-click Comp folded strip expands it; double-click title bar folds it again.
        comp_frame = next(w for w in chain.strip.get_children() if w.get_name() == "chain.mic.1.comp")
        self.assertIn("folded", comp_frame.get_style_context().list_classes())
        chain._toggle_fold(2)
        pump(0.05)
        self.assertFalse(chain.devices[2]["folded"])
        self.assertIn("mic.1.compressor.threshold", chain.dials)

        # Power dot toggles real compressor enable state.
        self.assertTrue(desk.compressor_controls[0]["enabled"].get_active())
        pwr = next(w for w in walk(chain.strip) if w.get_name() == "chain.mic.1.comp.enabled")
        pwr.set_active(False)
        pump(0.05)
        self.assertFalse(desk.compressor_controls[0]["enabled"].get_active())

        # Reordering moves Reverb before Comp, and adding Delay appends Delay.
        chain._reorder(4, 2, after=False)
        chain._add_device("delay")
        pump(0.05)
        self.assertEqual([d["kind"] for d in chain.devices], ["chant", "gate", "reverb", "comp", "voice", "limiter", "delay"])
        self.assertTrue(desk.lane_controls[0]["delay_enabled"].get_active())

        # Chain order and fold state persist across restart.
        desk.flush()
        desk2 = Desk()
        self.addCleanup(desk2.window.destroy)
        desk2.open_audio = lambda: True
        pump(0.08)
        chain2 = desk2.chains_view.mic_chains[0]
        self.assertEqual([d["kind"] for d in chain2.devices], ["chant", "gate", "reverb", "comp", "voice", "limiter", "delay"])
        self.assertFalse(chain2.devices[3]["folded"])

    def test_per_mic_chant_selector_bar_multiples_and_no_top_bar_switch(self):
        import chant_library
        desk, _ = self._make_desk()

        # Chant selector is NOT in the top-right corner bar; it lives in every mic's Audio chain
        # with an inline searchable scrollable list and exposed Bars & Speed buttons.
        self.assertFalse(any("chant" in (w.get_name() or "") for w in walk(desk.corner_tools)))
        for lane in range(4):
            chain = desk.chains_view.mic_chains[lane]
            by_name = {w.get_name(): w for w in walk(chain.strip) if w.get_name()}
            for suffix in (
                "chant", "chant.search", "chant.list", "chant.bars", "chant.speed",
                "chant.bars.0.25", "chant.bars.0.5", "chant.bars.4", "chant.bars.6",
                "chant.bars.32", "chant.bars.full",
                "chant.speed.0.25", "chant.speed.1", "chant.speed.4", "chant.enabled",
            ):
                self.assertIn(f"chain.mic.{lane + 1}.{suffix}", by_name)
                self.assertTrue(by_name[f"chain.mic.{lane + 1}.{suffix}"].get_mapped(), suffix)
            self.assertNotIn(f"chain.mic.{lane + 1}.chant.bars.auto", by_name)
            self.assertNotIn(f"chain.mic.{lane + 1}.chant.speed.auto", by_name)
            self.assertNotIn(f"chain.mic.{lane + 1}.chant.remove", by_name)
            chant_x = by_name[f"chain.mic.{lane + 1}.chant"].translate_coordinates(chain.strip, 0, 0)[0]
            self.assertLessEqual(chant_x, 12, f"mic {lane + 1} chant should sit flush-left, got x={chant_x}")

        # Curated library is populated with continuous first-chorus chants (or synthetic fallback on source-only CI).
        entries = desk.chant_choice.library_entries()
        if not entries:
            synth_words = [
                "My", "milkshake", "brings", "all", "the", "boys", "to", "the",
                "yard", "and", "they're", "like", "it's", "better", "than", "yours",
                "damn", "right", "it's", "better", "than", "yours", "i", "could",
                "teach", "you", "but", "i", "have", "to", "charge", "now",
            ] * 2
            synth = [
                dict(
                    id="kelis-milkshake", label="Milkshake", songTitle="Milkshake", artist="Kelis",
                    recording="milkshake-e60cc3", opening="My milkshake brings", firstBar=3,
                    maxBars=16, defaultBars=4, naturalBars=4, continuous=True, sourceBpm=113.0,
                    offset=-0.12, hasPickup=True, preview="My milkshake brings all the boys to the yard",
                    start=3.75, end=35.9, cutStart=0.0,
                    fillLines=[4.0 + i * 2.0 for i in range(17)],
                    words=[[w, 4.0 + i * 0.5, 4.45 + i * 0.5] for i, w in enumerate(synth_words)],
                    lineStarts=[0, 8, 16, 24, 32, 40, 48, 56],
                ),
                dict(
                    id="other-chant", label="Jump Around", songTitle="Jump Around", artist="House Of Pain",
                    recording="jump-around", opening="Jump around", firstBar=1,
                    maxBars=8, defaultBars=4, naturalBars=4, continuous=True, sourceBpm=107.0,
                    offset=0.0, hasPickup=False, preview="Jump around jump around jump up and get down",
                    start=0.0, end=16.0, cutStart=0.0,
                    fillLines=[i * 2.0 for i in range(9)],
                    words=[[w, i * 0.5, 0.45 + i * 0.5] for i, w in enumerate(["Jump", "around"] * 16)],
                    lineStarts=[0, 8, 16, 24],
                ),
                dict(
                    id="get-low-duet", label="Get Low", songTitle="Get Low", artist="Lil Jon",
                    recording="get-low-970afa", opening="To the window", firstBar=14,
                    maxBars=8, defaultBars=4, naturalBars=4, continuous=True, hasFullParts=True,
                    sourceBpm=101.0, offset=-0.14, hasPickup=True,
                    preview="To the window · To the wall",
                    start=29.18, end=48.13, cutStart=0.0,
                    fillLines=[29.489 + i * 2.376 for i in range(9)],
                    words=[
                        ["To", 29.18, 29.37], ["the", 29.38, 29.50], ["window", 29.51, 31.56],
                        ["To", 31.56, 31.75], ["the", 31.78, 31.91], ["wall", 31.94, 32.55],
                        ["Till", 33.91, 34.13], ["the", 34.13, 34.21], ["sweat", 34.21, 34.57],
                        ["drop", 34.57, 34.87], ["down", 34.87, 35.15], ["my", 35.15, 35.35], ["balls", 35.45, 35.99],
                    ],
                    lineStarts=[0, 3, 6],
                    parts=[
                        dict(
                            id="call", label="Call", start=29.18, end=35.99, lineStarts=[0, 3, 6],
                            words=[
                                ["To", 29.18, 29.37], ["the", 29.38, 29.50], ["window", 29.51, 31.56],
                                ["To", 31.56, 31.75], ["the", 31.78, 31.91], ["wall", 31.94, 32.55],
                                ["Till", 33.91, 34.13], ["the", 34.13, 34.21], ["sweat", 34.21, 34.57],
                                ["drop", 34.57, 34.87], ["down", 34.87, 35.15], ["my", 35.15, 35.35], ["balls", 35.45, 35.99],
                            ],
                        ),
                        dict(
                            id="response", label="Response", start=30.38, end=36.43, lineStarts=[0, 3, 6],
                            words=[
                                ["To", 30.38, 30.56], ["the", 30.59, 30.72], ["window", 30.75, 31.55],
                                ["To", 32.76, 32.90], ["the", 32.91, 33.03], ["wall", 33.05, 33.82],
                                ["My", 35.45, 35.89], ["balls", 36.05, 36.43],
                            ],
                        ),
                    ],
                ),
            ]
            self.enterContext(patch.object(chant_library, "_bundled_entries", return_value=tuple(synth)))
            for ch in desk.chains_view.mic_chains:
                ch.rebuild()
            entries = desk.chant_choice.library_entries()
        else:
            self.assertGreaterEqual(len(entries), 80)
        milkshake = next(e for e in entries if "milkshake" in e["label"].casefold())
        self.assertTrue(milkshake.get("continuous"))
        self.assertGreaterEqual(milkshake.get("maxBars", 0), 8)

        # Load a plain song shared across all four mics.
        desk.load_playlist_item({"id": "p1", "song": "blue", "label": "Blue Monday"}, False)
        pump(0.08)
        self.assertEqual(desk.strips[0]["lyrics"], "blue")
        self.assertEqual(desk.strips[1]["lyrics"], "blue")

        # Inline search filters the scrollable list; Enter selects ONLY when a single item matches.
        chain0 = desk.chains_view.mic_chains[0]
        by_name0 = {w.get_name(): w for w in walk(chain0.strip) if w.get_name()}
        search0 = by_name0["chain.mic.1.chant.search"]
        list0 = by_name0["chain.mic.1.chant.list"]
        # Empty query (multiple rows visible): Enter does nothing.
        search0.set_text("")
        search0.emit("activate")
        pump(0.04)
        self.assertFalse(desk.chant_choice.is_enabled(0))

        # Narrow to 1 match ("milkshake"): visible list has 1 row, and Enter selects it immediately.
        search0.set_text("milkshake")
        pump(0.04)
        visible_items = [
            w for w in list0.get_children()
            if isinstance(w, Gtk.Button) and w.get_visible()
        ]
        self.assertEqual(len(visible_items), 1)
        search0.emit("activate")
        pump(0.06)
        self.assertEqual(search0.get_text(), "")
        self.assertTrue(desk.chant_choice.is_enabled(0))
        self.assertFalse(desk.chant_choice.is_enabled(1))
        self.assertEqual(desk.chant_choice.lanes[0].chant_id, milkshake["id"])
        # Auto-picked concrete bar & speed settings are directly selected (no hidden Auto state).
        self.assertTrue(by_name0["chain.mic.1.chant.bars.4"].get_active())
        self.assertTrue(by_name0["chain.mic.1.chant.speed.1"].get_active())
        self.assertEqual(desk.chant_choice.bars_label(0), "4b")
        self.assertEqual(desk.chant_choice.speed_label(0), "1×")

        # Click exposed 4-bar button on Mic 1; only Mic 1 uses the chant.
        by_name0["chain.mic.1.chant.bars.4"].clicked()
        pump(0.06)
        pane0_song = desk.stage.panes[0].song_for(desk.songs["blue"], None)
        pane1_song = desk.stage.panes[1].song_for(desk.songs["blue"], None)
        backing_song = desk.mic_mix.previews[0].song_for(desk.songs["blue"], None)
        self.assertIsNot(pane0_song, desk.songs["blue"])
        self.assertIs(pane1_song, desk.songs["blue"])
        self.assertIs(backing_song, desk.songs["blue"])
        words_4b = [w for row_words, _ in pane0_song["rows"]["lead"] for w in row_words]
        self.assertIn("milkshake", " ".join(words_4b).casefold())
        pass0_end_4b = pane0_song["checkBars"][1] - pane0_song["checkBars"][0]
        self.assertEqual(pass0_end_4b, 4)

        # Clicking exposed bar buttons (2 bars vs 8 bars) loops shorter/longer from the first chorus.
        by_name0["chain.mic.1.chant.bars.2"].clicked()
        pump(0.05)
        pane0_2b = desk.stage.panes[0].song_for(desk.songs["blue"], None)
        self.assertEqual(pane0_2b["checkBars"][1] - pane0_2b["checkBars"][0], 2)
        by_name0["chain.mic.1.chant.bars.8"].clicked()
        pump(0.05)
        pane0_8b = desk.stage.panes[0].song_for(desk.songs["blue"], None)
        self.assertEqual(pane0_8b["checkBars"][1] - pane0_8b["checkBars"][0], 8)
        # First pass of 8-bar loop contains more words than first pass of 2-bar loop.
        bar_ms = 240000 / desk.songs["blue"]["bpm"]
        pass1_2b = [w for ws, sp in pane0_2b["rows"]["lead"] for w, (a, _) in zip(ws, sp) if a < bar_ms * 2]
        pass1_8b = [w for ws, sp in pane0_8b["rows"]["lead"] for w, (a, _) in zip(ws, sp) if a < bar_ms * 8]
        self.assertGreater(len(pass1_8b), len(pass1_2b))

        # Exposed speed buttons (1/4x .. 4x) stretch or compress source bars per backing bar.
        by_name0["chain.mic.1.chant.bars.4"].clicked()
        pass1_counts = []
        for speed, btn_key, expected_label in [
            (0.25, "0.25", "1/4×"),
            (0.5, "0.5", "1/2×"),
            (1.0, "1", "1×"),
            (2.0, "2", "2×"),
            (4.0, "4", "4×"),
        ]:
            by_name0[f"chain.mic.1.chant.speed.{btn_key}"].clicked()
            pump(0.04)
            self.assertTrue(by_name0[f"chain.mic.1.chant.speed.{btn_key}"].get_active())
            self.assertEqual(desk.chant_choice.speed_label(0), expected_label)
            song_sp = desk.stage.panes[0].song_for(desk.songs["blue"], None)
            self.assertAlmostEqual(song_sp["speedMult"], speed, places=3)
            spans = [s for _, sp in song_sp["rows"]["lead"] for s in sp]
            self.assertTrue(spans)
            self.assertTrue(all(a < b for a, b in spans))
            self.assertTrue(all(spans[i][0] <= spans[i + 1][0] for i in range(len(spans) - 1)))
            pass1 = [w for ws, sp in song_sp["rows"]["lead"] for w, (a, _) in zip(ws, sp) if a < bar_ms * 4]
            pass1_counts.append(len(pass1))
        # Faster speeds fit progressively more chant words into the same 4 backing bars.
        self.assertLess(pass1_counts[0], pass1_counts[2])
        self.assertLess(pass1_counts[2], pass1_counts[4])
        # Changing to another chant resets Bars and Speed back to default and selects the picked buttons.
        other = next(e for e in entries if e["id"] != milkshake["id"])
        by_name0["chain.mic.1.chant.bars.8"].clicked()
        by_name0["chain.mic.1.chant.speed.4"].clicked()
        pump(0.04)
        self.assertTrue(by_name0["chain.mic.1.chant.bars.8"].get_active())
        self.assertTrue(by_name0["chain.mic.1.chant.speed.4"].get_active())
        desk.chant_choice.select(0, "library", other["id"])
        pump(0.05)
        self.assertIsNone(desk.chant_choice.lanes[0].bars)
        self.assertIsNone(desk.chant_choice.lanes[0].speed)
        self.assertTrue(by_name0["chain.mic.1.chant.bars.4"].get_active())
        self.assertTrue(by_name0["chain.mic.1.chant.speed.1"].get_active())
        # Auto-selected speed on a very fast backing selects the concrete 1/2x button directly.
        desk.songs["blue"]["bpm"] = round(float(other.get("sourceBpm") or 120.0) * 1.75)
        desk.chant_choice.on_song_loaded()
        pump(0.05)
        self.assertTrue(by_name0["chain.mic.1.chant.speed.0.5"].get_active())
        self.assertEqual(desk.chant_choice.speed_label(0), "1/2×")
        desk.songs["blue"]["bpm"] = 130
        desk.chant_choice.on_song_loaded()
        pump(0.05)
        self.assertTrue(by_name0["chain.mic.1.chant.speed.1"].get_active())
        self.assertEqual(desk.chant_choice.speed_label(0), "1×")
        # Restore Milkshake on Mic 1 and select a different chant on Mic 2 independently.
        desk.chant_choice.select(0, "library", milkshake["id"])
        desk.chant_choice.select(1, "library", other["id"], bars=2)
        pump(0.05)
        self.assertTrue(desk.chant_choice.is_enabled(1))
        self.assertNotEqual(
            desk.stage.panes[0].song_for(desk.songs["blue"], None)["rows"],
            desk.stage.panes[1].song_for(desk.songs["blue"], None)["rows"],
        )

        # Switching to another song automatically re-projects active mic chants onto the new song's tempo.
        desk.load_playlist_item({"id": "p2", "song": "doin", "label": "Doin’ It Right"}, False)
        pump(0.08)
        self.assertTrue(desk.chant_choice.is_enabled(0))
        self.assertIn("milkshake", " ".join(
            w for ws, _ in desk.stage.panes[0].song_for(desk.songs["doin"], None)["rows"]["lead"] for w in ws
        ).casefold())

        # Power dot OFF restores original song lyrics on Mic 1 while keeping Mic 2 untouched.
        pwr0 = next(w for w in walk(desk.chains_view.mic_chains[0].strip)
                    if w.get_name() == "chain.mic.1.chant.enabled")
        pwr0.set_active(False)
        pump(0.05)
        self.assertFalse(desk.chant_choice.is_enabled(0))
        self.assertIs(desk.stage.panes[0].song_for(desk.songs["doin"], None), desk.songs["doin"])
        self.assertTrue(desk.chant_choice.is_enabled(1))

        # Per-mic chant selections are live-only and never saved into session strips or song files.
        desk.flush()
        self.assertNotIn("chant", desk.strips[0])

    def test_two_singer_chant_defaults_second_mic_to_response_and_exposes_part_selector(self):
        import chant_library
        desk, _ = self._make_desk()
        entries = desk.chant_choice.library_entries()
        duet = next((e for e in entries if "get low" in e["label"].casefold() and chant_library.entry_parts(e)), None)
        if duet is None:
            synth = [
                dict(
                    id="solo-chant", label="Milkshake", songTitle="Milkshake", artist="Kelis",
                    recording="milkshake-e60cc3", opening="My milkshake", firstBar=3,
                    maxBars=8, defaultBars=4, naturalBars=4, continuous=True, sourceBpm=113.0,
                    offset=0.0, hasPickup=False, preview="My milkshake",
                    start=4.0, end=20.0, cutStart=0.0,
                    fillLines=[4.0 + i * 2.0 for i in range(9)],
                    words=[[w, 4.0 + i * 0.5, 4.45 + i * 0.5] for i, w in enumerate(["My", "milkshake"] * 16)],
                    lineStarts=[0, 8, 16, 24],
                ),
                dict(
                    id="get-low-duet", label="Get Low", songTitle="Get Low", artist="Lil Jon",
                    recording="get-low-970afa", opening="To the window", firstBar=14,
                    maxBars=8, defaultBars=4, naturalBars=4, continuous=True, hasFullParts=True,
                    sourceBpm=101.0, offset=-0.14, hasPickup=True,
                    preview="To the window · To the wall",
                    start=29.18, end=36.43, cutStart=0.0,
                    fillLines=[29.489 + i * 2.376 for i in range(9)],
                    words=[
                        ["To", 29.18, 29.37], ["the", 29.38, 29.50], ["window", 29.51, 31.56],
                        ["To", 31.56, 31.75], ["the", 31.78, 31.91], ["wall", 31.94, 32.55],
                        ["Till", 33.91, 34.13], ["the", 34.13, 34.21], ["sweat", 34.21, 34.57],
                        ["drop", 34.57, 34.87], ["down", 34.87, 35.15], ["my", 35.15, 35.35], ["balls", 35.45, 35.99],
                    ],
                    lineStarts=[0, 3, 6],
                    parts=[
                        dict(
                            id="call", label="Call", start=29.18, end=35.99, lineStarts=[0, 3, 6],
                            words=[
                                ["To", 29.18, 29.37], ["the", 29.38, 29.50], ["window", 29.51, 31.56],
                                ["To", 31.56, 31.75], ["the", 31.78, 31.91], ["wall", 31.94, 32.55],
                                ["Till", 33.91, 34.13], ["the", 34.13, 34.21], ["sweat", 34.21, 34.57],
                                ["drop", 34.57, 34.87], ["down", 34.87, 35.15], ["my", 35.15, 35.35], ["balls", 35.45, 35.99],
                            ],
                        ),
                        dict(
                            id="response", label="Response", start=30.38, end=36.43, lineStarts=[0, 3, 6],
                            words=[
                                ["To", 30.38, 30.56], ["the", 30.59, 30.72], ["window", 30.75, 31.55],
                                ["To", 32.76, 32.90], ["the", 32.91, 33.03], ["wall", 33.05, 33.82],
                                ["My", 35.45, 35.89], ["balls", 36.05, 36.43],
                            ],
                        ),
                    ],
                ),
            ]
            self.enterContext(patch.object(chant_library, "_bundled_entries", return_value=tuple(synth)))
            for ch in desk.chains_view.mic_chains:
                ch.rebuild()
            entries = desk.chant_choice.library_entries()
            duet = synth[1]
        solo = next(e for e in entries if not chant_library.entry_parts(e))

        desk.load_playlist_item({"id": "p1", "song": "blue", "label": "Blue Monday"}, False)
        pump(0.06)

        # Solo chant keeps the Part selector hidden.
        desk.chant_choice.select(0, "library", solo["id"])
        pump(0.05)
        self.assertFalse(desk.chains_view.mic_chains[0]._chant_ui["part_col"].get_visible())

        # First mic picking Get Low defaults to Call, exposes Part buttons, and has non-overlapping rows.
        desk.chant_choice.select(0, "library", duet["id"])
        pump(0.05)
        ui0 = desk.chains_view.mic_chains[0]._chant_ui
        self.assertTrue(ui0["part_col"].get_visible())
        self.assertEqual(desk.chant_choice.effective_part(0), "call")
        self.assertTrue(ui0["part_btns"]["call"].get_active())
        self.assertFalse(ui0["part_btns"]["response"].get_active())
        self.assertIn("Call", desk.chant_choice.active_label(0))

        # Customize Mic 1 to 8 bars and 1/2x speed before Mic 2 joins the same chant.
        ui0["bar_btns"][8].clicked()
        ui0["spd_btns"][0.5].clicked()
        pump(0.05)

        # Second mic picking the SAME chant defaults to Response and inherits Mic 1's 8 bars & 1/2x speed.
        desk.chant_choice.select(1, "library", duet["id"])
        pump(0.05)
        ui1 = desk.chains_view.mic_chains[1]._chant_ui
        self.assertTrue(ui1["part_col"].get_visible())
        self.assertEqual(desk.chant_choice.effective_part(1), "response")
        self.assertTrue(ui1["part_btns"]["response"].get_active())
        self.assertFalse(ui1["part_btns"]["call"].get_active())
        self.assertTrue(ui1["bar_btns"][8].get_active())
        self.assertTrue(ui1["spd_btns"][0.5].get_active())

        # Mic 1 (Call) and Mic 2 (Response) alternate cleanly without overlapping words inside either pane.
        song0 = desk.stage.panes[0].song_for(desk.songs["blue"], None)
        song1 = desk.stage.panes[1].song_for(desk.songs["blue"], None)
        for s in (song0, song1):
            spans = [sp for _, sps in s["rows"]["lead"] for sp in sps]
            self.assertTrue(spans)
            self.assertTrue(all(spans[i][1] <= spans[i + 1][0] + 60 for i in range(len(spans) - 1)))
        # Response enters AFTER Call's opening phrase.
        first_call_ms = song0["rows"]["lead"][0][1][0][0]
        first_resp_ms = song1["rows"]["lead"][0][1][0][0]
        self.assertGreater(first_resp_ms, first_call_ms + 400)
        call_text = " ".join(w for ws, _ in song0["rows"]["lead"] for w in ws).casefold()
        resp_text = " ".join(w for ws, _ in song1["rows"]["lead"] for w in ws).casefold()
        self.assertIn("sweat", call_text)
        self.assertNotIn("sweat", resp_text)

        # Clicking the Call pill on Mic 2 switches parts while keeping its Bars & Speed.
        ui1["part_btns"]["call"].clicked()
        pump(0.05)
        self.assertEqual(desk.chant_choice.effective_part(1), "call")
        self.assertTrue(ui1["bar_btns"][8].get_active())
        self.assertTrue(ui1["spd_btns"][0.5].get_active())

        # Switching Mic 2 to a solo chant hides its Part selector and resets Bars & Speed to default.
        desk.chant_choice.select(1, "library", solo["id"])
        pump(0.05)
        self.assertFalse(ui1["part_col"].get_visible())
        self.assertTrue(ui1["bar_btns"][4].get_active())
        self.assertTrue(ui1["spd_btns"][1.0].get_active())

    def test_chant_library_steady_bars_fractional_multiples_and_full_extension(self):
        import json
        from statistics import median
        import tempfile
        import chant_library

        # Every bundled chant (when provisioned) must have a steady bar grid
        # (no mid-chant double/half-time jumps).
        gg = None
        if chant_library.CATALOG_PATH.is_file():
            bundled = json.loads(chant_library.CATALOG_PATH.read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(bundled), 80)
            for item in bundled:
                fl = item.get("fillLines") or ()
                if len(fl) >= 3:
                    durs = [b - a for a, b in zip(fl, fl[1:])]
                    med = median(durs)
                    dev = max(abs(d / med - 1.0) for d in durs)
                    self.assertLessEqual(dev, 0.06, f"{item['id']} has uneven bars: {durs}")

            # Gucci Gucci ends cleanly at "bother" in 2 steady bars.
            gg = next(e for e in bundled if e["id"] == "kreayshawn-gucci-gucci")
            self.assertEqual(gg["maxBars"], 2)
            self.assertEqual(gg["defaultBars"], 2)
            self.assertEqual(gg["words"][-1][0].lower(), "bother")

            # Fergalicious starts with the "to the" pickup into D from the full recording
            # and loops cleanly without duplicating "to the" across pass boundaries.
            ferg = next(e for e in bundled if e["id"] == "fergie-fergalicious")
            self.assertTrue(ferg["hasPickup"])
            self.assertLess(ferg["start"], ferg["fillLines"][0])
            self.assertEqual([w[0].lower() for w in ferg["words"][:3]], ["to", "the", "d"])
            ferg_2b = chant_library.project_chant(
                ferg, dict(id="t", title="T", seconds=20.0, bpm=120.0, downbeats=[1.0 + i * 2.0 for i in range(10)]),
                requested_bars=2,
            )
            ferg_words = [w.lower() for ws, _ in ferg_2b["rows"]["lead"] for w in ws]
            self.assertEqual(ferg_words[:18], [
                "to", "the", "d", "to", "the", "e", "to", "the", "l", "i", "c", "i", "o", "u", "s",
                "to", "the", "d",
            ])

        if gg is None:
            gg = dict(
                id="synth-2bar", label="Two Bar", songTitle="Two Bar", artist="Test",
                recording="synth-2bar", opening="one two", firstBar=1,
                maxBars=2, defaultBars=2, naturalBars=2, continuous=False, sourceBpm=120.0,
                start=0.0, end=3.9, cutStart=0.0,
                fillLines=[0.0, 2.0, 4.0],
                words=[["one", 0.0, 0.4], ["two", 0.5, 0.9], ["three", 1.0, 1.4], ["four", 2.0, 2.4]],
                lineStarts=[0, 3],
            )

        target = dict(id="t", title="T", seconds=120.0, bpm=120.0,
                      downbeats=[i * 2.0 for i in range(61)])
        # Fractional 1/4 bar and 1/2 bar multiples repeat cleanly without overlap.
        for req, expected_label in ((0.25, "1/4"), (0.5, "1/2")):
            self.assertEqual(chant_library.format_bars(req), expected_label)
            take = chant_library.project_chant(gg, target, requested_bars=req)
            self.assertAlmostEqual(take["period"], req)
            clips = take["splicePhrases"]
            self.assertGreater(len(clips), 20)
            self.assertTrue(all(a[6] <= b[5] + 1e-6 for a, b in zip(clips, clips[1:])))
            self.assertAlmostEqual(clips[1][5] - clips[0][5], req * 2.0, places=3)

        # Continuous chants extend past 16 bars to 32 / Full from the installed song on disk.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            song_dir = root / "Songs" / "Artist — Long Song"
            song_dir.mkdir(parents=True)
            beats = [i * 0.5 for i in range(256)]
            downbeats = [i * 2.0 for i in range(64)]
            rows = [[["bar", str(i)], [[i * 2000, i * 2000 + 400], [i * 2000 + 400, i * 2000 + 900]]]
                    for i in range(60)]
            (song_dir / "analysis.json").write_text(json.dumps(dict(
                rows=rows, downbeats=downbeats,
                extraction=dict(detectedGrid=dict(beats=beats, downbeats=downbeats)),
            )))
            (song_dir / "song.json").write_text(json.dumps(dict(
                id="playlist-long-song", title="Long Song", artist="Artist",
                seconds=120.0, analysis="analysis.json",
                backing="b.wv", drums="d.wv", guide="g.wv", midi="m.mid",
            )))
            for fn in ("b.wv", "d.wv", "g.wv", "m.mid"):
                (song_dir / fn).write_bytes(b"x")
            entry = dict(
                id="long-song", label="Long Song", songTitle="Long Song", artist="Artist",
                recording="playlist-long-song", opening="bar 4", firstBar=4,
                maxBars=16, defaultBars=4, naturalBars=4, continuous=True, sourceBpm=120.0,
                start=8.0, end=40.0, cutStart=0.0,
                fillLines=[8.0 + i * 2.0 for i in range(17)],
                words=[["bar", 8.0 + i * 2.0, 8.4 + i * 2.0] for i in range(16)],
                lineStarts=list(range(16)),
            )
            with patch("karaoke_files.root", return_value=root):
                chant_library._cached_song_folders.cache_clear()
                chant_library._load_full_recording_chant.cache_clear()
                take32 = chant_library.project_chant(entry, target, requested_bars=32)
                self.assertEqual(take32["period"], 32.0)
                self.assertEqual(take32["sourceBars"], 32.0)
                take_full = chant_library.project_chant(entry, target, requested_bars="full")
                self.assertGreaterEqual(take_full["period"], 50.0)
                self.assertGreaterEqual(take_full["sourceBars"], 50.0)

    def test_shared_chants_start_at_their_songs_first_marked_chorus(self):
        import json
        import re
        from karaoke_files import root
        import chant_library
        from library_songs import SongFolders

        library = root()
        if library is None or not chant_library.CATALOG_PATH.is_file() or not (library / "Songs").is_dir():
            self.skipTest("Needs KARAOKE_LIBRARY: shared chants and their songs are private files")
        # Chosen by hand: a spelled hook, the window/wall duet, a run picked by ear,
        # a hook whose title line comes before the marked chorus, the build-up to Royals, and
        # three whose marked chorus opens on a gap or leaves the title out of the first four bars.
        chosen = {"Fergalicious", "Get Low", "Stronger · Daft Punk", "Hotel Room Service", "Royals",
                  "Black and Yellow", "Go", "Jook Gal (Wine Wine)"}
        plain = lambda text: re.sub(r"\W", "", text.casefold())
        songs = SongFolders(library)
        songs.refresh()
        entries = json.loads(chant_library.CATALOG_PATH.read_text(encoding="utf-8"))
        self.assertEqual(len({e["id"] for e in entries}), len(entries))
        royals = next(e for e in entries if e["label"] == "Royals")
        self.assertEqual(" ".join(w[0] for w in royals["words"][:6]), "But every song's like gold teeth,")
        checked = 0
        for entry in entries:
            with self.subTest(chant=entry["label"]):
                # The first words shown are the ones the chant is listed by.
                shown = " ".join(w[0] for w in entry["words"][:3])
                self.assertTrue(plain(shown).startswith(plain(entry["opening"])[:4]), shown)
                try:
                    folder, info = songs.get(entry["recording"])
                except (KeyError, ValueError):
                    continue
                if entry["label"] in chosen or entry.get("section") or "editions" in info:
                    continue
                analysis = json.loads((folder / info.get("analysis", "analysis.json")).read_text(encoding="utf-8"))
                chorus = [r["startMs"] / 1000 for r in analysis.get("lyricRegions") or () if r["kind"] == "chorus"]
                if not chorus:
                    continue
                checked += 1
                bar = 240 / entry["sourceBpm"]
                self.assertLess(abs(entry["start"] - chorus[0]), max(1.0, 1.25 * bar),
                                f"starts at {entry['start']:.1f} s; the first chorus is marked at {chorus[0]:.1f} s")
        self.assertGreater(checked, 40)

    def test_mutually_exclusive_voice_plugins_flat_tal_pad_and_drag_only_knobs(self):
        desk, _ = self._make_desk()
        chain = desk.chains_view.mic_chains[1]

        # Switching to Dry and clicking the voice picker opens a visible populated menu (never an empty bubble).
        _select_voice_plugin(desk, 1, "dry")
        pump(0.05)
        self.assertEqual(_active_voice_spec(desk, 1)[0], "dry")
        picker_btn = next(w for w in walk(chain.strip) if w.get_name() == "chain.mic.2.voice_picker")
        picker_btn.clicked()
        pump(0.05)
        pops = [w for w in Gtk.Window.list_toplevels() if isinstance(w, Gtk.Window)]
        # Also verify _popover_menu shows its ScrolledWindow child directly.
        from device_chain import _popover_menu, _plugin_menu_groups
        pop = _popover_menu(picker_btn, _plugin_menu_groups(desk), "dry", lambda _: None)
        pump(0.05)
        self.assertTrue(pop.get_child().get_visible())
        items = [w for w in walk(pop) if isinstance(w, Gtk.Button)]
        self.assertGreaterEqual(len(items), 6)
        pop.popdown()

        # Switching to Classic Vocoder disables autoharmony/autotune vocal_mode.
        _select_voice_plugin(desk, 1, "clear")
        pump(0.05)
        self.assertEqual(_active_voice_spec(desk, 1)[0], "clear")
        self.assertEqual(desk.strips[1]["vocal_mode"], "off")
        self.assertEqual(desk.strips[1]["voice"], 1)

        # Switching to Autoharmony resets voice to 0 and enables autoharmony.
        desk.songs["blue"]["backingHarmonyMs"] = [[0, 1400, [4]]]
        desk.strips[1]["lyrics"] = "blue"
        _select_voice_plugin(desk, 1, "autoharmony")
        pump(0.05)
        self.assertEqual(_active_voice_spec(desk, 1)[0], "autoharmony")
        self.assertEqual(desk.strips[1]["voice"], 0)
        self.assertEqual(desk.strips[1]["vocal_mode"], "autoharmony")
        self.assertIn("mic.2.retune_ms", chain.dials)
        self.assertIn("mic.2.harmony_level_db", chain.dials)

        # Switching to Chord Tune and Pitch Shift exposes their live knobs.
        _select_voice_plugin(desk, 1, "chord")
        pump(0.05)
        self.assertEqual(desk.strips[1]["voice"], RUBBER_CHORD)
        self.assertEqual(desk.strips[1]["vocal_mode"], "off")

        _select_voice_plugin(desk, 1, "pitch")
        pump(0.05)
        self.assertEqual(desk.strips[1]["voice"], PITCH_SHIFT)
        self.assertIn("mic.2.semitones", chain.dials)
        chain.dials["mic.2.semitones"].set_value(7)
        self.assertEqual(desk.strips[1]["semitones"], 7)

        # The talk box shows its six dials, and starts where it sounds like the record.
        _select_voice_plugin(desk, 1, "talkbox")
        pump(0.05)
        self.assertEqual(desk.strips[1]["voice"], TALK_BOX)
        self.assertEqual({name.removeprefix("mic.2.talkbox_"): dial.get_value()
                          for name, dial in chain.dials.items() if "talkbox" in name},
                         dict(consonants=0, treble=0, smooth=100, double=100, dips=100, scoop=0))
        chain.dials["mic.2.talkbox_double"].set_value(40)
        self.assertEqual(desk.strips[1]["talkbox_double"], 40)

        # The Reverb panel names the room the mic is in. Choosing one turns its three dials.
        reverb = next(k for k, device in enumerate(chain.devices) if device["kind"] == "reverb")
        chain._toggle_fold(reverb)
        pump(0.05)
        room = next(w for w in walk(chain.strip) if w.get_name() == "chain.mic.2.reverb_preset")
        self.assertEqual(room.get_label(), "Short room ▾")
        with patch("device_chain._popover_menu") as menu:
            room.clicked()
        _, sections, current, choose = menu.call_args.args
        self.assertEqual(([name for name, *_ in sections[0]], current), (["Short room", "Stronger robot"], "Short room"))
        choose("Stronger robot")
        self.assertEqual(room.get_label(), "Stronger robot ▾")
        self.assertEqual([round(desk.strips[1][key], 1) for key in ("reverb", "reverb_time", "reverb_low_cut")], [15, 2.5, 91.7])
        # Turning the amount keeps the room. Turning the time makes it your own.
        chain.dials["mic.2.reverb"].set_value(30)
        self.assertEqual(room.get_label(), "Stronger robot ▾")
        chain.dials["mic.2.reverb_time"].set_value(3)
        self.assertEqual(room.get_label(), "Custom ▾")
        chain._toggle_fold(reverb)
        pump(0.05)
        desk.mic_effects[1].dials["reverb_time"].set_value(0)  # The panel is gone, so nothing listens any more.

        # TAL Vocoder renders the compact flat TalPad & 11-band EQ at full body height when TAL VST3 is installed.
        _select_voice_plugin(desk, 1, "tal")
        pump(0.05)
        self.assertEqual(desk.strips[1]["voice"], TAL_VOCODER)
        if desk.tal_panels[1].params:
            from device_chain import TalEqStrip
            pads = [w for w in walk(chain.strip) if isinstance(w, TalPad)]
            eqs = [w for w in walk(chain.strip) if isinstance(w, TalEqStrip)]
            self.assertEqual(len(pads), 1)
            self.assertEqual(len(eqs), 1)
            self.assertLessEqual(pads[0].get_allocated_width(), 120)
            self.assertGreaterEqual(pads[0].get_allocated_height(), 64)
            self.assertLessEqual(abs(pads[0].get_allocated_height() - eqs[0].get_allocated_height()), 2)

        # Dry voice renders as a slim vertical trigger (no empty box).
        _select_voice_plugin(desk, 1, "dry")
        pump(0.05)
        dry_frame = next(w for w in chain.strip.get_children() if w.get_name() == "chain.mic.2.voice")
        self.assertIn("dry-slot", dry_frame.get_style_context().list_classes())
        self.assertLessEqual(dry_frame.get_allocated_width(), 38)

        # Chain dials are drag-only (scroll does not turn them) and share MIDI targets.
        backing_chain = desk.chains_view.backing_chain
        flt = backing_chain.dials["dj.filter"]
        before = flt.get_value()
        scroll_ev = Gdk.Event.new(Gdk.EventType.SCROLL)
        scroll_ev.direction = Gdk.ScrollDirection.UP
        self.assertFalse(flt.do_scroll_event(scroll_ev))
        self.assertEqual(flt.get_value(), before)
        flt.set_value(-40)
        self.assertEqual(desk.dj.controls["dj.filter"].get_value(), -40)
        self.assertIs(desk.midi_map.maps.controls["dj.filter"].face, flt)

        # Studio Drums lives on the Backing chain with power dot, 707/909/808 kit pills, mood selector, and 15 dials.
        self.assertIn("drums.kick", backing_chain.dials)
        self.assertIn("drums.snare", backing_chain.dials)
        self.assertIn("drums.orig", backing_chain.dials)
        self.assertIn("drums.gate", backing_chain.dials)
        self.assertIn("drums.glue", backing_chain.dials)
        drums_dot = next(w for w in walk(backing_chain.strip) if w.get_name() == "chain.backing.drums.enabled")
        self.assertFalse(drums_dot.get_active())
        drums_dot.set_active(True)
        pump(0.04)
        self.assertTrue(desk.drums.enabled)
        kit_909 = next(w for w in walk(backing_chain.strip) if w.get_name() == "drums.kit.909")
        kit_909.set_active(True)
        pump(0.04)
        self.assertEqual(desk.drums.kit, 1)
        backing_chain.dials["drums.kick"].set_value(115)
        self.assertAlmostEqual(desk.drums.controls["drums.kick"].get_value(), 115)
        self.assertIs(desk.midi_map.maps.controls["drums.kick"].face, backing_chain.dials["drums.kick"])

    def test_one_autotune_box_forces_the_tune_and_adds_harmonies_when_the_song_has_them(self):
        def song(ident, **extra):
            return dict(id=ident, title=ident, label=ident, track=ident, artist="Test", bpm=120, start=0, end=20,
                        loop=False, key="C major", rows={"lead": [(["la"], [(0, 9000)])]}, **extra)
        desk, state = self._make_desk({
            "plain": song("plain"),
            "measured": song("measured", leadPitch=dict(stepMs=10, cents=[6000] * 2000)),
            "charted": song("charted", backingHarmonyMs=[[0, 20000, [4]]]),
        })
        lane, chain = 1, desk.chains_view.mic_chains[1]
        sent = []
        call = desk.audio.call
        self.enterContext(patch.object(desk.audio, "call", side_effect=lambda name, *a: (
            sent.append((name, *a)) if name in ("mic_tone", "live_vocals") else None, call(name, *a))[1]))

        def load(key):
            for i in range(4):
                desk.strips[i].update(lyrics=key, anchor=key)
            desk.configure()
            pump(.05)

        def button(label):
            return next(w for w in walk(chain.strip) if isinstance(w, Gtk.ToggleButton) and w.get_label() == label)

        def shown():
            return {label: (button(label).get_active(), button(label).get_sensitive())
                    for label in ("Force to tune", "Harmony")}

        # There is one Autotune in the menu. Picking it leaves the lead alone in tune.
        from device_chain import _plugin_menu_groups
        labels = [label for group in _plugin_menu_groups(desk) for _, label, _ in group]
        self.assertEqual((labels.count("Autotune"), labels.count("Autoharmony")), (1, 0))
        _select_voice_plugin(desk, lane, "autotune")
        load("plain")
        self.assertEqual(shown(), {"Force to tune": (False, False), "Harmony": (False, False)})

        # One click forces the mic to the measured recording. Its Retune knob has nothing left to do.
        load("measured")
        self.assertEqual(shown(), {"Force to tune": (False, True), "Harmony": (False, False)})
        sent.clear()
        button("Force to tune").clicked()
        pump(.05)
        self.assertEqual(shown()["Force to tune"], (True, True))
        self.assertEqual([(s[1], s[-1]) for s in sent if s[0] == "mic_tone"], [(lane, 1)])
        self.assertFalse(chain.dials["mic.2.retune_ms"].is_sensitive())
        self.assertEqual([s["force_tune"] for s in desk.strips], [False, True, False, False])

        # The choice waits through a song that has no measurement and survives a restart.
        load("charted")
        self.assertEqual(shown(), {"Force to tune": (False, False), "Harmony": (False, True)})
        self.assertTrue(chain.dials["mic.2.retune_ms"].is_sensitive())
        desk.flush()
        self.assertIs(json.loads(state.read_text())["strips"][lane]["force_tune"], True)
        self.assertIs(settings()["strips"][lane]["force_tune"], True)

        # Harmonies are a button too, with their knobs only while they sound.
        self.assertNotIn("mic.2.harmony_level_db", chain.dials)
        sent.clear()
        button("Harmony").clicked()
        pump(.05)
        self.assertEqual(shown()["Harmony"], (True, True))
        self.assertEqual(desk.strips[lane]["vocal_mode"], "autoharmony")
        self.assertIn(1, [s[3] for s in sent if s[:2] == ("live_vocals", lane)])
        self.assertIn("mic.2.harmony_level_db", chain.dials)
        self.assertEqual(_active_voice_spec(desk, lane)[1], "Autotune")

        # The power dot puts the same tuning back.
        chain._set_device_enabled("voice", False)
        self.assertEqual(desk.strips[lane]["vocal_mode"], "off")
        chain._set_device_enabled("voice", True)
        self.assertEqual(desk.strips[lane]["vocal_mode"], "autoharmony")
        button("Harmony").clicked()
        pump(.05)
        self.assertEqual(desk.strips[lane]["vocal_mode"], "autotune")

        # A MIDI button and an arrangement move the same switch.
        load("measured")
        control = desk.midi_map.maps.controls["mic.2.force_tune"]
        self.assertIs(control.face, button("Force to tune"))
        desk.set_lane_control(lane, "tone.tune.follow", 0)
        pump(.05)
        self.assertEqual((shown()["Force to tune"], desk.get_lane_control(lane, "tone.tune.follow")), ((False, True), 0))
        control.write(1)
        pump(.05)
        self.assertEqual((shown()["Force to tune"], desk.get_lane_control(lane, "tone.tune.follow")), ((True, True), 1))

    def test_compose_search_sort_preview_drag_and_save(self):
        desk, state = self._make_desk()
        desk.set_screen("compose")
        pump(0.1)
        comp = desk.compose_view

        # Search entry has icon only and empty placeholder text, with sortable Song | Artist | BPM columns
        # and auto-hiding overlay scrolling (no permanent white scrollbar).
        self.assertEqual(comp.search.get_placeholder_text() or "", "")
        self.assertEqual([c.get_title() for c in desk.library.header.get_columns() if c.get_visible()],
                         ["Song", "Artist", "BPM"])
        self.assertFalse(any(isinstance(w, Gtk.Image) for w in walk(desk.library.items["doin"])))
        self.assertTrue(desk.library.scroll.get_overlay_scrolling())
        self.assertEqual(desk.library.scroll.get_policy()[1], Gtk.PolicyType.AUTOMATIC)

        # "It" occurs in both lyric sheets but only one title.
        comp.search.set_text("it")
        self.assertEqual([r.key for r in comp.song_list.get_children() if r.get_child_visible()], ["doin"])
        comp.search.set_text("mOn blu")
        pump(0.04)
        visible = [r.key for r in comp.song_list.get_children() if hasattr(r, "key") and r.get_child_visible()]
        self.assertEqual(visible, ["blue"])
        comp.search.set_text("")
        pump(0.04)
        visible_all = {r.key for r in comp.song_list.get_children() if hasattr(r, "key") and r.get_child_visible()}
        self.assertEqual(visible_all, {"doin", "blue"})

        # Sorting by BPM reorders the visible song rows.
        desk.library.bpm_column.clicked()
        pump(0.04)
        order_asc = [r.key for r in comp.song_list.get_children() if hasattr(r, "key") and r.get_child_visible()]
        self.assertEqual(order_asc, ["doin", "blue"])
        desk.library.bpm_column.clicked()
        pump(0.04)
        order_desc = [r.key for r in comp.song_list.get_children() if hasattr(r, "key") and r.get_child_visible()]
        self.assertEqual(order_desc, ["blue", "doin"])

        # Selecting a recording tracks selected_key without a separate middle .oke inspector column,
        # and dragging a song from the library inserts its lead reference directly into the editor.
        comp.show_song("doin")
        self.assertEqual(comp.selected_key, "doin")
        self.assertFalse(hasattr(comp, "oke_view_box"))
        blocks = song_to_oke_blocks(desk, "doin")
        self.assertEqual(blocks, ["A leads DoinItRight.full"])
        from test_desk_playlist import drag
        comp.piece_name.set_text("Friday mix")
        desk.window.get_window().raise_()
        pump(0.08)
        drag(point(desk.library.items["doin"].get_child(), 26, 8), point(comp.editor, 45, 50))
        pump(0.08)
        self.assertEqual(comp.editor_text(), "A leads DoinItRight.full\n")
        comp.editor.get_buffer().set_text(blocks[0] + "\n")
        comp.sync_playhead()
        self.assertTrue(comp.gutter.get_mapped())
        self.assertIsNotNone(comp._active_line)
        comp.save_btn.clicked()
        pump(0.05)
        saved_file = state.parent / "pieces" / "friday-mix.oke"
        self.assertEqual(saved_file.read_text(), "A leads DoinItRight.full\n")
        self.assertTrue(comp.arrangements_btn.get_active())
        self.assertTrue(desk.library.items["oke:friday-mix"].get_child_visible())
        self.assertFalse(desk.library.items["doin"].get_child_visible())
        self.assertEqual(comp.selected_key, "oke:friday-mix")
        comp.piece_name.set_text("Same work")
        comp.editor.get_buffer().set_text("// hello\nA leads BlueMonday.full\n")
        comp.save_btn.clicked()
        self.assertEqual(len(comp.catalog.works), 1)
        self.assertEqual(saved_file.read_text(), comp.editor_text())
        comp._save_piece(copy_name="Friday mix")
        self.assertEqual(len(comp.catalog.works), 2)
        self.assertEqual((saved_file.parent / "friday-mix-2.oke").read_text(), comp.editor_text())
        self.assertEqual(desk.songs["blue"]["title"], "Blue Monday")
        self.assertFalse(desk.playlist.entries)

    def test_a_song_pasted_over_a_recording_does_not_keep_the_old_title(self):
        import oke
        desk, state = self._make_desk()
        desk.set_screen("compose")
        comp = desk.compose_view
        pasted = "A leads BlueMonday.full\n  drums = -10 dB\n"

        def paste(typed=None, text=pasted):
            """Open the original of Doin' It Right, then replace its text."""
            desk.playlist.clear()
            comp.open_entry("doin")
            pump(0.05)
            self.assertEqual(comp.piece_name.get_text(), "Doin’ It Right")
            if typed:
                comp.piece_name.set_text(typed)
            comp.editor.get_buffer().set_text(text)

        def play():
            with patch.object(oke, "save_text", return_value=dict(song="blue", id="take")) as render, \
                    patch.object(desk.playlist, "perform") as perform:
                comp._loaded_text = None
                comp.play_edits()
                end = time.monotonic() + 5
                while not perform.called and time.monotonic() < end:
                    pump(0.01)
            self.assertTrue(render.called)
            return perform.call_args.args[2:4]

        paste()
        self.assertEqual(play(), (None, "Blue Monday"))
        paste(typed="Friday mix")
        self.assertEqual(play(), (None, "Friday mix"))

        # Saving first must not file one song under the other's name either.
        paste()
        comp._save_piece()
        self.assertEqual(comp.piece_name.get_text(), "Blue Monday")
        self.assertEqual((state.parent / "pieces/blue-monday.oke").read_text(), pasted)
        # A mix of the same recording keeps the recording's title.
        mix = "A leads DoinItRight.full\n  drums = -10 dB\n"
        paste(text=mix)
        comp._save_piece()
        self.assertEqual(comp.piece_name.get_text(), "Doin’ It Right")
        self.assertEqual(len(comp.catalog.works), 2)

    def test_originals_and_arrangements_preview_independently_and_play_exact_selection(self):
        from song_builder_desk_native_test import database
        from oke import parse
        desk, state = self._make_desk()
        desk.set_screen("compose")
        comp = desk.compose_view
        store, base = database()
        sources = store.sources(base["id"])
        original = sources["fixture"]
        recording = dict(original, id="blue", title="Blue Monday")
        works = {}
        for title in ("Midnight", "Day"):
            # Two choices for the same lead. The archived source also credits a donor.
            text = f"// {title} mix\n\nA leads BlueMonday.full\n"
            draft = store.save(dict(base, song="blue", name=title, oke=text,
                                    parts=[dict(p, sourceSong="blue") for p in base["parts"]]),
                               {"blue": recording, "doin": dict(original, id="doin")})
            works[title] = draft
        desk.refresh_versions()
        pump(.08)

        def visible():
            return {r.key for r in comp.song_list.get_children() if hasattr(r, "key") and r.get_child_visible()}

        for button, label in [(comp.originals_btn, "Originals"), (comp.arrangements_btn, "Arrangements")]:
            self.assertIsNone(button.get_label())
            self.assertTrue(button.get_tooltip_text().startswith(label + " — "))
            self.assertEqual(button.get_accessible().get_name(), label)
        self.assertEqual(visible(), {"blue", "doin"})
        comp.search.set_text("monday")
        desk.library.rows.select_row(desk.library.items["blue"])
        self.assertEqual(comp.related.get_label(), "2 ↗")
        comp.related.clicked()
        self.assertEqual(visible(), {"arr:" + w["id"] for w in works.values()})
        # A typed search matches only the lead title, even for multi-source arrangements.
        for query in ("midnight", "mix", "how does it feel", "all night", "New Order", "it right"):
            comp.search.set_text(query)
            self.assertEqual(visible(), set(), query)
        comp.search.set_text("blue monday")
        chosen = "arr:" + works["Midnight"]["id"]
        self.assertEqual(visible(), {"arr:" + w["id"] for w in works.values()})
        desk.library.rows.select_row(desk.library.items[chosen])
        expected = works["Midnight"]["oke"]
        self.assertEqual(comp.catalog.text(chosen), expected)
        self.assertNotIn("Midnight mix", comp.editor_text())
        # Switching between Originals and Arrangements preserves the search query.
        comp.originals_btn.clicked()
        self.assertEqual(comp.search.get_text(), "blue monday")
        self.assertEqual(visible(), {"blue"})
        desk.library.rows.select_row(desk.library.items["blue"])
        self.assertEqual(desk.library.selected_key(), "blue")
        self.assertEqual(parse(comp.catalog.text("blue")), ("BlueMonday", {}, [], {}))
        # Original activation ignores the preferred built arrangement.
        comp.search.emit("activate")
        self.assertEqual(desk.playlist.current["version"], "")
        self.assertEqual(comp.editor_text(), "A leads BlueMonday.full\n")
        comp.arrangements_btn.clicked()
        self.assertEqual([c.get_title() for c in desk.library.header.get_columns() if c.get_visible()],
                         ["★", "Source", "Arrangement", "Tags", "BPM"])
        self.assertEqual(comp.search.get_text(), "blue monday")
        self.assertEqual(visible(), {"arr:" + w["id"] for w in works.values()})
        desk.library.rows.select_row(desk.library.items[chosen])
        self.assertEqual(desk.library.selected_key(), chosen)
        self.assertEqual(comp.editor_text(), "A leads BlueMonday.full\n")
        comp.search.emit("activate")
        # Activating a second entry from the library queues it NEXT without interrupting the playing song.
        self.assertEqual(len(desk.playlist.entries), 2)
        self.assertEqual(desk.playlist.current["version"], "")
        self.assertEqual(desk.playlist.entries[1]["version"], works["Midnight"]["id"])
        # Activating that playlist row plays the exact arrangement.
        comp.activate_entry(desk.playlist.entries[1]["id"])
        until = time.monotonic() + 8
        while desk.preparing_version and time.monotonic() < until:
            pump()
        self.assertEqual(desk.playlist.current["version"], works["Midnight"]["id"])
        self.assertEqual(comp.editor_text(), expected, desk.info)
        self.assertEqual(comp.piece_name.get_text(), "Midnight")
        comp.search.set_text("it right")
        self.assertEqual(visible(), set())
        comp.originals_btn.clicked()
        self.assertEqual(visible(), {"doin"})
        # The related button still includes arrangements that use the song as a donor.
        comp.related.clicked()
        self.assertEqual(visible(), {"arr:" + w["id"] for w in works.values()})
        comp.originals_btn.clicked()
        self.assertEqual(comp.editor_text(), expected)
        comp.editor.get_buffer().set_text("Not a cue")
        desk.audio.call("transport", 0, False)
        desk.play_pause()
        self.assertIn("Unsupported instruction", desk.info)
        self.assertEqual(desk.playlist.current["version"], works["Midnight"]["id"])
        self.assertEqual(store.read(works["Midnight"]["id"])["oke"], expected)
        # An unsaved piece belongs to its song when a singer leads a named part,
        # showing the Source song in column 1 and the Arrangement name in column 2.
        desk.session.setdefault("oke_pieces", {})["duet"] = dict(
            title="Two singers", version=None, text="A leads BlueMonday.pink + BlueMonday.nate\n")
        refreshed = comp.catalog.refresh()["duet"]
        self.assertEqual(refreshed["title"], "Blue Monday")
        self.assertEqual(refreshed["artist"], "Two singers")
        self.assertEqual(comp.catalog.works["duet"]["song"], "blue")

    def test_import_rows_are_compact_gray_single_line_with_inline_progress_and_context_menu(self):
        from routing import _InlineProgress, _request_display
        import import_queue

        self.assertEqual(
            _request_display("/mnt/storage/holmes-karaoke/ingest-test/Baauer - Harlem Shake.flac"),
            ("Harlem Shake", "Baauer"),
        )
        self.assertEqual(_request_display("Peter Gabriel - i/o"), ("i/o", "Peter Gabriel"))
        self.assertEqual(_request_display("miss new booty"), ("miss new booty", ""))

        desk, state = self._make_desk()
        desk.set_screen("compose")
        pump(0.08)

        # Compact '+' button in the search bar opens the SongImport popover.
        self.assertTrue(desk.compose_view.add_song_btn.get_mapped())
        self.assertTrue(desk.compose_view.add_song_btn.get_tooltip_text().startswith("Add song — "))

        actions = []
        desk.jobs.close()  # Keep the real import timer from replacing these fixture rows.
        j_run = state.parent / "song-run"
        j_fail = state.parent / "song-fail"
        j_run.mkdir()
        j_fail.mkdir()
        desk.library.show_requests(
            {
                j_run: dict(
                    source="/mnt/storage/holmes-karaoke/ingest-test/Baauer - Harlem Shake.flac",
                    notes="",
                    state="running",
                    progress=0.55,
                    stage="Separating lead and backing voices",
                ),
                j_fail: dict(
                    source="Peter Gabriel - i/o",
                    notes="Album title track",
                    state="failed",
                    message="Worker exited 1",
                ),
            },
            lambda job, st, cmd=None: actions.append((job, st, cmd)),
        )
        pump(0.08)

        normal_row = desk.library.items["doin"]
        run_row = desk.library.request_rows[j_run]
        fail_row = desk.library.request_rows[j_fail]
        # Import rows are compact single-line gray rows (same height range as normal songs, not tall).
        self.assertIn("import-row", run_row.get_style_context().list_classes())
        self.assertIn("import-row", fail_row.get_style_context().list_classes())
        self.assertLessEqual(run_row.get_allocated_height(), normal_row.get_allocated_height() + 4)
        self.assertLessEqual(fail_row.get_allocated_height(), normal_row.get_allocated_height() + 4)
        # Clean title/artist displayed — no raw directory path or .flac extension.
        self.assertEqual(run_row.title_label.get_text(), "Harlem Shake")
        self.assertNotIn("/mnt/storage", run_row.title_label.get_text())
        self.assertTrue(any(isinstance(w, _InlineProgress) for w in walk(run_row)))
        desk.library.search.set_text("harlem")
        self.assertTrue(run_row.get_child_visible())
        self.assertFalse(fail_row.get_child_visible())
        desk.library.search.set_text("album")
        self.assertFalse(fail_row.get_child_visible())
        desk.library.search.set_text("")
        pump()

        # Right-click menu exposes Restart / Delete (and Cancel on active jobs).
        self.assertTrue(fail_row.open_context_menu(10, 10))
        pump(0.05)
        fail_btns = {
            w.get_label(): w
            for w in walk(fail_row._context_popover)
            if isinstance(w, Gtk.Button)
        }
        self.assertIn("Restart", fail_btns)
        self.assertIn("Delete", fail_btns)
        fail_btns["Restart"].clicked()
        self.assertEqual(actions[-1], (j_fail, "failed", "retry"))

        # import_queue.delete removes an idle job directory cleanly.
        self.assertTrue(import_queue.delete(j_fail))
        self.assertFalse(j_fail.exists())

    def test_playing_oke_markup_and_consolidated_compact_loop_controls(self):
        from song_builder_desk import Passage

        desk, _ = self._make_desk()
        desk.set_screen("compose")
        pump(0.08)

        # Section controls are consolidated into the lower top bar (editor_transport), never a global top bar.
        # No "Sec" unit dropdown, no "All loops" button, and no redundant bottom mic-check bar.
        self.assertIs(desk.sections.get_parent(), desk.compose_view.transport_bar)
        self.assertEqual(desk.mic_mix.translate_coordinates(desk.window, 0, 0)[1], 0)
        self.assertFalse(hasattr(desk.sections, "unit"))
        self.assertFalse(hasattr(desk, "check"))
        # Loop toggle is icon-only (no "Loop" text label).
        self.assertIsNone(desk.sections.loop.get_label())
        self.assertEqual(desk.sections.loop.get_accessible().get_name(), "Loop passage")
        # It sits with the corner icons, next to record, in both views. It is dim until a song has passages.
        tools = desk.corner_tools.get_children()
        self.assertEqual(tools.index(desk.sections.loop), tools.index(desk.record_button) + 1)
        for view in ("audio", "compose"):
            desk.set_screen(view)
            pump(0.05)
            self.assertTrue(desk.sections.loop.get_mapped())
        self.assertFalse(desk.sections.loop.get_sensitive())
        self.assertIs(desk.midi_map.maps.controls["transport.loop_section"].w, desk.sections.loop)

        sample_oke = (
            "// Stronger — Kanye West\n"
            "B loops \"work it harder\" ... \"makes us stronger\" in stronger every 2 bars\n"
            "  carrier = \"synth lead\"\n"
            "  align downbeat\n"
            "\n"
            "C + D loop \"to the window\" ... \"to the wall\" in get-low every 2 bars\n"
            "  carrier = \"synth bass\"\n"
            "  during = bars 17..22\n"
            "\n"
            "A leads stronger.full\n"
            "  drums = -10 dB\n"
        )
        stops = tuple(
            Passage(i * 2.0, (i + 1) * 2.0, f"synth {i + 1}", (1,) if i % 2 == 0 else (2, 3), i * 2 + 1, i * 2 + 2)
            for i in range(13)
        )
        take = {
            "builderVersion": "v-stronger-1",
            "builderVersionName": "Stronger · Arp mix",
            "okeText": sample_oke,
            "okeSections": stops,
            "okeRepeats": stops,
        }
        desk.sections.reset(take)
        desk.compose_view.show_now_playing_version(take)
        pump(0.08)

        # Column 3 displays the exact .oke markup currently playing, with the version name.
        self.assertEqual(desk.compose_view.piece_name.get_text(), "Stronger · Arp mix")
        self.assertEqual(desk.compose_view.editor_text().strip(), sample_oke.strip())

        # Section controls become visible inline on the lower top bar with compact "1/13" (no long name).
        self.assertTrue(desk.sections.get_mapped())
        self.assertEqual(desk.sections.choice.get_active_text(), "1/13")
        self.assertNotIn("synth", desk.sections.choice.get_active_text())
        self.assertIn("synth 1", desk.sections.choice.get_tooltip_text())
        # Still zero global top bar above the workspace.
        self.assertEqual(desk.mic_mix.translate_coordinates(desk.window, 0, 0)[1], 0)

        # Playhead sync highlights the exact .oke block matching the active section's mics.
        desk.ready = True
        desk.duration = 26.0
        desk.backing = {"start": 0.0, "end": 26.0, "builderVersion": "v-stronger-1"}
        desk.playhead_position = lambda: 0.5  # stop 0 -> mics (1,) -> B loops
        desk.compose_view.sync_playhead()
        self.assertEqual(desk.compose_view._active_line, 1)

        desk.playhead_position = lambda: 2.5  # stop 1 -> mics (2, 3) -> C + D loop
        desk.compose_view.sync_playhead()
        self.assertEqual(desk.compose_view._active_line, 5)

    def test_v7_mic_defaults_json_inline_tal_voice_changer_spinner_and_audio_io_popover(self):
        import json
        from device_chain import TalEqStrip
        from test_singing import prepare_vocal

        # 1. System-configured mic-defaults.json override + per-mic reset.
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        state = directory / "session.json"
        defaults_file = directory / "mic-defaults.json"
        defaults_file.write_text(json.dumps({
            "ceiling_db": -3,
            "gate_db": -62,
            "limiter_db": -2,
            "compressor": {"enabled": True, "threshold": -12, "ratio": 6, "attack": 10,
                           "release": 120, "makeup": 6, "room_floor": -60},
        }))
        imports_dir = directory / "imports"
        imports_dir.mkdir()
        self.enterContext(patch.dict(os.environ, KARAOKE_MIDI_ZONE=str(directory / "zone"),
                                     KARAOKE_SONG_BUILDER_DB=str(directory / "takes.sqlite3")))
        self.enterContext(patch("desk.STATE", state))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch("song_import.IMPORTS", imports_dir))
        self.enterContext(patch.object(DeskAudio, "resources"))
        desk = Desk()
        self.addCleanup(desk.window.destroy)
        desk.open_audio = lambda: True
        desk.window.unmaximize()
        desk.window.resize(1260, 680)
        desk.window.present()
        pump(0.12)

        self.assertEqual(desk.ceiling.get_value(), -3)
        self.assertEqual(desk.dynamics_controls[0]["gate_db"].get_value(), -62)
        self.assertEqual(desk.dynamics_controls[0]["limiter_db"].get_value(), -2)
        self.assertEqual(desk.compressor_controls[0]["threshold"].get_value(), -12)

        # Modify mic 1 & mic 2 gate, update mic-defaults.json on disk, reset ONLY mic 1 gate via header ↺.
        desk.dynamics_controls[0]["gate_db"].set_value(-40)
        desk.dynamics_controls[1]["gate_db"].set_value(-45)
        defaults_file.write_text(json.dumps({"gate_db": -55, "limiter_db": -4, "ceiling_db": -2}))
        chain0 = desk.chains_view.mic_chains[0]
        gate_idx = next(idx for idx, dev in enumerate(chain0.devices) if dev["kind"] == "gate")
        chain0._toggle_fold(gate_idx)  # Expand Gate on mic 1
        pump(0.05)
        gate_reset = next(w for w in walk(chain0.strip) if w.get_name() == "chain.mic.1.gate.reset")
        gate_reset.clicked()
        pump(0.05)
        self.assertEqual(desk.dynamics_controls[0]["gate_db"].get_value(), -55)
        self.assertEqual(desk.dynamics_controls[1]["gate_db"].get_value(), -45)  # Mic 2 untouched!

        # Classic Vocoder has NO reset button.
        _select_voice_plugin(desk, 0, "clear")
        pump(0.05)
        self.assertFalse(any(w.get_name() == "chain.mic.1.clear.reset" for w in walk(chain0.strip)))
        self.assertFalse(any(
            isinstance(w, Gtk.Button) and w.get_label() == "↺"
            and w.get_ancestor(Gtk.Box) and "voice" in (w.get_name() or "")
            for w in walk(chain0.strip)
        ))

        # 2. TAL Vocoder surfaces ALL editable params + interactive 11-band EQ inline (zero VST button!).
        _select_voice_plugin(desk, 0, "tal")
        pump(0.08)
        self.assertFalse(any(isinstance(w, Gtk.Button) and w.get_label() == "VST" for w in walk(chain0.strip)))
        self.assertTrue(any(w.get_name() == "chain.mic.1.tal.reset" for w in walk(chain0.strip)))
        if desk.tal_panels[0].params:
            eqs = [w for w in walk(chain0.strip) if isinstance(w, TalEqStrip)]
            self.assertEqual(len(eqs), 1)
            self.assertEqual(len(eqs[0].bands), 11)
            # Every editable non-band, non-pill TAL knob is present in chain0.dials!
            tal = desk.tal_panels[0]
            for name in (b"volume", b"mod volume", b"carrier volume", b"esserintensity",
                         b"enveloperelease", b"harmonics", b"compand", b"chorus",
                         b"sawvolume", b"pulsevolume", b"noisevolume", b"suboscvolume",
                         b"sawtune", b"pulsetune", b"tune"):
                if name in tal.by_name:
                    self.assertIn(tal.by_name[name].get_name(), chain0.dials)
            # Interactive EQ drag updates band dial; flatten restores default.
            eqs[0]._apply_xy(10, 8)
            self.assertGreater(tal.by_name[b"vocoderband00"].get_value(), 0.7)
            eqs[0].flatten()
            self.assertAlmostEqual(
                tal.by_name[b"vocoderband00"].get_value(),
                tal.by_name[b"vocoderband00"].default,
                places=3,
            )

        # 3. GPU Voice Changer collapses characters into one plugin with spinner & red error dot (no Hear).
        _select_voice_plugin(desk, 0, "changer")
        pump(0.06)
        self.assertEqual(_active_voice_spec(desk, 0), ("changer", "Voice Changer"))
        self.assertFalse(any(isinstance(w, Gtk.Button) and w.get_label() == "Hear" for w in walk(chain0.strip)))
        char_btn = next(w for w in walk(chain0.strip) if w.get_name() == "chain.mic.1.voice_character")
        self.assertIn("Homer Simpson", char_btn.get_label())
        spinner = next(w for w in walk(chain0.strip) if w.get_name() == "chain.mic.1.gpu_spinner")
        err_dot = next(w for w in walk(chain0.strip) if w.get_name() == "chain.mic.1.gpu_error")
        self.assertFalse(spinner.get_visible())
        self.assertFalse(err_dot.get_visible())
        desk.worker_status[0] = "Warming GPU · direct vocal"
        desk.chains_view.sync_gpu_status()
        self.assertTrue(spinner.get_visible())
        self.assertFalse(err_dot.get_visible())
        desk.worker_status[0] = "GPU in use · direct vocal"
        desk.chains_view.sync_gpu_status()
        self.assertFalse(spinner.get_visible())
        self.assertTrue(err_dot.get_visible())
        self.assertIn("GPU in use", err_dot.get_tooltip_text())
        desk.worker_status[0] = "GPU live"
        desk.chains_view.sync_gpu_status()
        self.assertFalse(spinner.get_visible())
        self.assertFalse(err_dot.get_visible())

        # 4. Audio I/O is a flat dark Gtk.Popover with 6 routes and 40 ms / 80 ms segmented buffer.
        self.assertIsInstance(desk.audio_io_popover, Gtk.Popover)
        self.assertEqual(len(desk.device_choices), 6)
        desk.buffer_buttons[2].set_active(True)
        self.assertEqual(desk.session["gpu_hops"], 2)
        desk.buffer_buttons[4].set_active(True)
        self.assertEqual(desk.session["gpu_hops"], 4)

        # 5. Hover × removes removable expanded devices, while Voice has no remove button.
        self.assertFalse(any(w.get_name() == "chain.mic.1.voice.remove" for w in walk(chain0.strip)))
        rm_gate = next(w for w in walk(chain0.strip) if w.get_name() == "chain.mic.1.gate.remove")
        rm_gate.clicked()
        pump(0.05)
        self.assertNotIn("gate", [d["kind"] for d in chain0.devices])

        # 6. Extracted-only test vocals (computer TTS removed).
        self.assertFalse(hasattr(desk.test, "sources"))
        self.assertFalse(hasattr(desk.test, "levels"))
        with self.assertRaises(ValueError):
            prepare_vocal({"rows": {"lead": [(["Hi"], [(0, 200)])]}}, source="computer")

    def test_arrangement_tags_and_star_status_directives_search_and_sorting(self):
        import oke
        from oke_compose import _cue_lines

        # 1. Parser & metadata extraction for star, status, and tags directives.
        self.assertEqual(
            oke.metadata("status = star\ntags = party, duet, Party\nA leads BlueMonday.full\n"),
            {"status": "star", "starred": True, "tags": ["party", "duet"]},
        )
        self.assertEqual(
            oke.metadata('status = approved\ntag "crowd favorite"\ntag 80s, synth-pop\nA leads BlueMonday.full\n'),
            {"status": "approved", "starred": True, "tags": ["crowd favorite", "80s", "synth-pop"]},
        )
        self.assertEqual(
            oke.metadata("star\nA leads BlueMonday.full\n"),
            {"status": "star", "starred": True, "tags": []},
        )
        self.assertEqual(
            oke.metadata("status = draft\nA leads BlueMonday.full\n"),
            {"status": "draft", "starred": False, "tags": []},
        )
        # Metadata directives validate in oke.parse() without polluting audio levels.
        self.assertEqual(
            oke.parse("status = star\ntags = party, duet\n\nA leads BlueMonday.full\n"),
            ("BlueMonday", {}, [], {}),
        )
        # Playhead gutter ignores metadata lines when locating playable cues.
        self.assertEqual(_cue_lines("status = star\ntags = party\n\nA leads BlueMonday.full\n"), [3])

        for bad in (
            "star\nstatus = draft\nA leads BlueMonday.full\n",
            "status =\nA leads BlueMonday.full\n",
            "tags =\nA leads BlueMonday.full\n",
            "tags = party, \nA leads BlueMonday.full\n",
        ):
            with self.assertRaises(ValueError, msg=bad):
                oke.parse(bad)

        # 2. Live Compose Arrangements view: display, search, sorting, and saving edits.
        desk, _ = self._make_desk()
        desk.session["oke_pieces"] = {
            "oke:alpha": dict(title="Alpha", version=None, text="tags = zebra\nA leads BlueMonday.full\n"),
            "oke:beta": dict(title="Beta", version=None, text="status = approved\ntags = opener, party\nA leads BlueMonday.full\n"),
            "oke:gamma": dict(title="Gamma", version=None, text="status = draft\nA leads DoinItRight.full\n"),
            "oke:delta": dict(title="Delta", version=None, text="star\ntags = duet\nA leads DoinItRight.full\n"),
        }
        desk.refresh_song_browser()
        desk.set_screen("compose")
        comp = desk.compose_view
        comp.switch(True)
        pump(0.1)

        self.assertEqual(
            [c.get_title() for c in desk.library.header.get_columns() if c.get_visible()],
            ["★", "Source", "Arrangement", "Tags", "BPM"],
        )
        self.assertEqual(desk.library.items["oke:beta"].star_label.get_text(), "★")
        self.assertEqual(desk.library.items["oke:delta"].star_label.get_text(), "★")
        self.assertEqual(desk.library.items["oke:gamma"].star_label.get_text(), "·")
        self.assertEqual(desk.library.items["oke:alpha"].star_label.get_text(), "")
        self.assertEqual(desk.library.items["oke:beta"].tags_label.get_text(), "opener, party")

        def visible_order():
            return [r.key for r in comp.song_list.get_children() if hasattr(r, "key") and r.get_child_visible()]

        # First click on ★ puts starred (approved) arrangements at the top, followed by other statuses, then unstarred.
        desk.library.star_column.clicked()
        pump(0.05)
        order_star_first = visible_order()
        self.assertEqual(set(order_star_first[:2]), {"oke:beta", "oke:delta"})
        self.assertEqual(order_star_first[2], "oke:gamma")
        self.assertEqual(order_star_first[3], "oke:alpha")

        # Second click on ★ reverses order.
        desk.library.star_column.clicked()
        pump(0.05)
        order_star_last = visible_order()
        self.assertEqual(order_star_last[0], "oke:alpha")
        self.assertEqual(set(order_star_last[-2:]), {"oke:beta", "oke:delta"})

        # Clicking Tags sorts alphabetically by tags with untagged arrangements last in both directions.
        desk.library.tags_column.clicked()
        pump(0.05)
        self.assertEqual(visible_order(), ["oke:delta", "oke:beta", "oke:alpha", "oke:gamma"])
        desk.library.tags_column.clicked()
        pump(0.05)
        self.assertEqual(visible_order(), ["oke:alpha", "oke:beta", "oke:delta", "oke:gamma"])

        # Star and tag columns remain sortable without adding search matches.
        for query in ("approved", "#party", "party", "draft", "alpha"):
            comp.search.set_text(query)
            self.assertEqual(visible_order(), [], query)
        comp.search.set_text("monday")
        self.assertEqual(visible_order(), ["oke:alpha", "oke:beta"])
        comp.search.set_text("")
        pump(0.04)

        # Editing an arrangement in Compose to add `status = star` and `tags = ...` updates ★ and Tags on Save.
        comp.open_entry("oke:alpha")
        pump(0.06)
        comp.editor.get_buffer().set_text("status = star\ntags = encore, synth\nA leads BlueMonday.full\n")
        comp.save_btn.clicked()
        pump(0.08)
        self.assertEqual(desk.library.items["oke:alpha"].star_label.get_text(), "★")
        self.assertEqual(desk.library.items["oke:alpha"].tags_label.get_text(), "encore, synth")

        # Switching to Originals hides ★ and Tags and clears Arrangements-only sort.
        desk.library.star_column.clicked()
        pump(0.04)
        comp.switch(False)
        pump(0.08)
        self.assertEqual(
            [c.get_title() for c in desk.library.header.get_columns()],
            ["Song", "Artist", "BPM"],
        )
        self.assertIsNone(desk.library.sort_column)
        # BPM labels stay fully inside the visible library column in both Originals and Arrangements.
        lib_w = desk.library.scroll.get_allocated_width()
        doin_bpm = desk.library.items["doin"].bpm_label
        bx = doin_bpm.translate_coordinates(desk.library.scroll, 0, 0)[0]
        self.assertLessEqual(bx + doin_bpm.get_allocated_width(), lib_w + 2)
        comp.switch(True)
        pump(0.08)
        beta_bpm = desk.library.items["oke:beta"].bpm_label
        bx2 = beta_bpm.translate_coordinates(desk.library.scroll, 0, 0)[0]
        self.assertLessEqual(bx2 + beta_bpm.get_allocated_width(), desk.library.scroll.get_allocated_width() + 2)

        # 3. Folder-library caching: starring or tagging an existing arrangement preserves its cached take link.
        import karaoke_files as files
        lib = Path(self.enterContext(tempfile.TemporaryDirectory()))
        arr_dir = lib / "Arrangements"
        arr_dir.mkdir(parents=True)
        base_text = "// Example\nA leads BlueMonday.full\n"
        arr_file = arr_dir / "Blue Monday — Mix.oke"
        arr_file.write_text(base_text, encoding="utf-8")
        files.remember(lib, arr_file, "ver-123", base_text)
        base_sig = files.fingerprint(base_text, arr_dir)
        tagged_text = "status = star\ntags = party, duet\n\n" + base_text
        self.assertEqual(files.fingerprint(tagged_text, arr_dir), base_sig)
        arr_file.write_text(tagged_text, encoding="utf-8")
        scanned = files.scan(lib, {"ver-123": {"lead": "blue", "sources": ["blue"], "text": base_text}})
        entry = scanned["oke:Blue Monday — Mix.oke"]
        self.assertEqual(entry["version"], "ver-123")
        self.assertNotIn("error", entry)

    def test_playlist_separate_arrangements_add_next_inline_edit_and_merge(self):
        import oke
        from oke_merge import merge_oke_texts

        # 1. Pure .oke merging produces valid, parseable .oke without losing colliding layers.
        orig_text = "A leads BlueMonday.full\n  drums = -9 dB\n"
        arr_a = (
            "status = star\n"
            "tags = arp, 80s\n"
            'B loops "buy it" in Technologic every 4 bars\n'
            '  carrier = "synth lead"\n'
            "  align downbeat\n\n"
            "A leads SweetDreams.full\n"
            "  drums = -10 dB\n"
        )
        arr_b = (
            "status = star\n"
            "tags = duet, 80s\n"
            'B loops "my milkshake" in Milkshake every 4 bars\n'
            '  carrier = "synth bass"\n\n'
            'C + D sing "to the window" ... in GetLow\n'
            '  carrier = "piano"\n\n'
            "A leads DoinItRight.full\n"
        )
        # Original + Arrangement: puts arrangement's B loop onto BlueMonday's lead cleanly.
        merged_mash = merge_oke_texts([("Blue Monday", orig_text), ("Sweet Dreams", arr_a)])
        lead, charts, loops, _ = oke.parse(merged_mash)
        self.assertEqual(lead, "BlueMonday")
        self.assertEqual(len(loops), 1)
        self.assertEqual(loops[0].mic, 1)
        self.assertIn("// A leads SweetDreams.full", merged_mash)

        # Two arrangements: deduplicates tags, combines non-colliding C+D with B, comments colliding B & A leads.
        merged_two = merge_oke_texts([("Sweet Dreams", arr_a), ("Doin' It Right", arr_b)])
        meta = oke.metadata(merged_two)
        self.assertEqual(meta["tags"], ["arp", "80s", "duet"])
        self.assertIsNone(meta["status"])
        lead2, _, loops2, _ = oke.parse(merged_two)
        self.assertEqual(lead2, "SweetDreams")
        self.assertEqual([(lp.mic, lp.partner) for lp in loops2], [(1, 0), (2, 3)])
        self.assertIn('// B loops "my milkshake" in Milkshake every 4 bars', merged_two)
        self.assertIn("// A leads DoinItRight.full", merged_two)

        # 2. Live GTK desk: double-click adds NEXT, arrangements stay separate, inline edit is scoped, merge is non-destructive.
        desk, state = self._make_desk()
        desk.session["oke_pieces"] = {
            "oke:arp": dict(title="Arp mix", version=None, text=arr_a),
            "oke:duet": dict(title="Duet mix", version=None, text=arr_b),
        }
        desk.refresh_song_browser()
        desk.set_screen("compose")
        comp = desk.compose_view
        pump(0.08)

        # First double-click/add on empty playlist starts playing Blue Monday immediately.
        self.assertTrue(comp.add_next_entry("blue"))
        pump(0.06)
        self.assertEqual(len(desk.playlist.entries), 1)
        first_id = desk.playlist.entries[0]["id"]
        self.assertEqual(desk.playlist.current["id"], first_id)

        # Playlist rows are collapsed by default (clean playlist view, no per-row play buttons or color dots).
        self.assertTrue(comp.playlist_scroll.get_visible())
        self.assertIsNone(comp._expanded_id)
        self.assertFalse(comp.sel_bar.get_visible())

        # Double-clicking two more entries from the library adds them NEXT in exact click order without interrupting song 1.
        self.assertTrue(comp.add_next_entry("oke:arp"))
        self.assertTrue(comp.add_next_entry("oke:duet"))
        pump(0.06)
        self.assertEqual(len(desk.playlist.entries), 3)
        self.assertEqual(desk.playlist.current["id"], first_id)
        self.assertEqual([e.get("piece") or e["song"] for e in desk.playlist.entries],
                         ["blue", "oke:arp", "oke:duet"])

        # Each playlist card has no per-track play button (only checkbox, disclosure chevron, and hover remove ×).
        row0 = comp._row_widgets[first_id]["card"]
        btn_names = [w.get_name() for w in walk(row0) if isinstance(w, Gtk.Button)]
        self.assertEqual(btn_names, ["compose.playlist.check.0", "compose.playlist.expand.0", "compose.playlist.remove.0"])

        # Expanding row 2 edits ONLY row 2 without mingling with row 1's .oke text.
        arp_id = desk.playlist.entries[1]["id"]
        duet_id = desk.playlist.entries[2]["id"]
        comp.toggle_expand(arp_id)
        pump(0.06)
        self.assertEqual(comp._expanded_id, arp_id)
        self.assertTrue(comp.editor.get_mapped())
        self.assertIn("SweetDreams.full", comp.editor_text())
        self.assertNotIn("BlueMonday.full", comp.editor_text())
        comp.editor.get_buffer().set_text(arr_a + "// local tweak\n")
        pump(0.04)
        self.assertIn("// local tweak", desk.playlist.item_by_id(arp_id)["pieceText"])
        self.assertEqual(desk.playlist.item_by_id(first_id)["pieceText"], "A leads BlueMonday.full\n")

        # Expanding row 1 switches cleanly to row 1 while keeping row 2's edit intact.
        comp.toggle_expand(first_id)
        pump(0.05)
        self.assertEqual(comp._expanded_id, first_id)
        self.assertEqual(comp.editor_text(), "A leads BlueMonday.full\n")
        comp.toggle_expand(first_id)  # Collapse back to pure playlist view
        pump(0.05)
        self.assertIsNone(comp._expanded_id)

        # Checking 1 row shows selection bar with Merge disabled; checking a 2nd enables Merge .oke.
        comp.toggle_checked(first_id)
        pump(0.04)
        self.assertTrue(comp.sel_bar.get_visible())
        self.assertEqual(comp.sel_count_label.get_text(), "1 selected")
        self.assertFalse(comp.merge_btn.get_sensitive())

        comp.toggle_checked(arp_id)
        pump(0.04)
        self.assertEqual(comp.sel_count_label.get_text(), "2 selected")
        self.assertTrue(comp.merge_btn.get_sensitive())

        # Clicking Merge .oke creates a new separate merged arrangement expanded inline, leaving originals untouched.
        comp.merge_btn.clicked()
        pump(0.08)
        self.assertFalse(comp.sel_bar.get_visible())
        self.assertEqual(len(desk.playlist.entries), 4)
        self.assertEqual([e["id"] for e in desk.playlist.entries[:2]], [first_id, arp_id])
        merged_entry = desk.playlist.entries[2]
        self.assertEqual(comp._expanded_id, merged_entry["id"])
        self.assertTrue(merged_entry.get("merged"))
        self.assertEqual(comp.piece_name.get_text(), "Blue Monday + Arp mix")
        self.assertIn("BlueMonday.full", comp.editor_text())
        self.assertIn("Technologic", comp.editor_text())
        self.assertEqual(oke.parse(comp.editor_text())[0], "BlueMonday")
        # Original rows remain completely separate and unmodified.
        self.assertEqual(desk.playlist.item_by_id(first_id)["pieceText"], "A leads BlueMonday.full\n")
        self.assertIn("// local tweak", desk.playlist.item_by_id(arp_id)["pieceText"])

        # Saving the merged item creates a new arrangement in the library without replacing originals.
        comp.piece_name.set_text("Blue Dreams Mash")
        comp.save_btn.clicked()
        pump(0.06)
        self.assertIn("oke:blue-dreams-mash", comp.catalog.works)
        self.assertIn("oke:arp", comp.catalog.works)
        self.assertEqual(merged_entry["piece"], "oke:blue-dreams-mash")

        # Reordering moves an entry cleanly and Remove deletes checked entries without losing others.
        self.assertTrue(desk.playlist.move(duet_id, 0))
        self.assertEqual(desk.playlist.entries[0]["id"], duet_id)
        comp.toggle_checked(duet_id)
        comp.remove_sel_btn.clicked()
        pump(0.05)
        self.assertNotIn(duet_id, [e["id"] for e in desk.playlist.entries])
        self.assertEqual(len(desk.playlist.entries), 3)

    def test_hovering_each_top_button_shows_what_it_does_in_plain_words(self):
        """Point at every button along the top, in both views, and read the tip that GTK really puts up."""
        desk, _ = self._make_desk()
        desk.set_screen("compose")
        pump(0.2)

        def shown():
            return [label.get_text() for top in Gtk.Window.list_toplevels()
                    if top.get_type_hint() == Gdk.WindowTypeHint.TOOLTIP and top.get_visible()
                    for label in walk(top) if isinstance(label, Gtk.Label) and label.get_visible()]

        comp = desk.compose_view
        corner = [w for w in walk(desk.corner_tools) if isinstance(w, Gtk.Button)]
        library = [comp.originals_btn, comp.arrangements_btn, comp.add_song_btn]
        transport = [desk.playlist.controls["previous"], desk.play, desk.playlist.controls["next"]]
        self.assertGreaterEqual(len(corner), 14)
        jargon = ("gpu", "vst", "sequencer", "binding", "cue out", "buffer", "stereo", "passage", "panes")
        seen = {}
        for button in (*corner, *library, *transport, comp.new_btn, comp.save_btn):
            if button is comp.new_btn:  # The tests' small screen has room for these two only without the library.
                desk.library.hide()
                pump(0.2)
            name, tip = button.get_name(), button.get_tooltip_text()
            self.assertTrue(button.get_mapped(), name)
            pointer("mousemove", *point(desk.window, 700, 560))
            pump(0.05)
            pointer("mousemove", *point(button, button.get_allocated_width() // 2, button.get_allocated_height() // 2))
            until = time.monotonic() + 3
            while tip not in shown() and time.monotonic() < until:
                pump(0.05)
            self.assertIn(tip, shown(), name)
            self.assertFalse([word for word in jargon if word in tip.lower()], tip)
            seen.setdefault(tip, []).append(name)
        # No two buttons share an explanation.
        self.assertEqual({tip: names for tip, names in seen.items() if len(names) > 1}, {})
        for button in (b for b in corner if b not in desk.tempo.arrows):
            title, _, what = button.get_tooltip_text().partition(" — ")
            self.assertTrue(title and len(what.split()) >= 5, button.get_tooltip_text())

    def test_every_button_has_explanatory_hover_tooltip_across_views_and_voice_modes(self):
        from device_chain import (
            CHORD_TUNE,
            RUBBER_CHORD,
            TUNELET,
            _plugin_menu_groups,
            _popover_menu,
            _select_voice_plugin,
        )

        desk, _ = self._make_desk()

        def missing_tooltips():
            seen = set()
            missing = []

            def visit(w, ctx=""):
                if w is None or w in seen:
                    return
                seen.add(w)
                if isinstance(w, Gtk.Button) and not isinstance(w.get_parent(), Gtk.ComboBox):
                    tip = (w.get_tooltip_text() or "").strip()
                    if not tip:
                        missing.append((ctx, type(w).__name__, w.get_name(), w.get_label()))
                if isinstance(w, Gtk.MenuButton) and w.get_popover():
                    visit(w.get_popover(), ctx + "/pop")
                if isinstance(w, Gtk.TreeView):
                    for col in w.get_columns():
                        btn = col.get_button()
                        if btn is not None:
                            visit(btn, ctx + "/hdr:" + (col.get_title() or ""))
                if isinstance(w, Gtk.Container):
                    for child in w.get_children():
                        visit(child, ctx)

            visit(desk.window, "win")
            visit(desk.screen_menu, "screen_menu")
            visit(desk.audio_io_popover, "audio_io")
            return missing

        # Audio chains view + popovers + dock + MIDI map bar
        self.assertEqual(missing_tooltips(), [])

        # Spot-check previously missing or terse buttons now explain what they do
        for lane in range(4):
            self.assertIn("Mute", desk.mic_mix.mutes[lane].get_tooltip_text())
        for arrow in desk.tempo.arrows:
            self.assertIn("Global BPM", arrow.get_tooltip_text())
        self.assertIn("MIDI binding", desk.midi_map.clear.get_tooltip_text())
        for btn in desk.buffer_buttons.values():
            self.assertIn("GPU character buffer", btn.get_tooltip_text())

        # Compose / Playlist view with Arrangements column headers & expanded playlist row
        desk.set_screen("compose")
        desk.compose_view.switch(True)
        desk.playlist.insert_item(
            {"song": None, "label": "Track A", "pieceTitle": "Track A", "pieceText": "// A\n", "sourceTitle": "Track A"}
        )
        second = desk.playlist.insert_item(
            {"song": None, "label": "Track B", "pieceTitle": "Track B", "pieceText": "// B\n", "sourceTitle": "Track B"}
        )
        desk.compose_view.toggle_expand(second["id"])
        pump(0.06)
        self.assertEqual(missing_tooltips(), [])

        # Every voice plugin mode & Chord Tune sub-engine on mic 1
        desk.set_screen("audio")
        chain = desk.chains_view.mic_chains[0]
        for dev in chain.devices:
            dev["folded"] = False
        for mode in ("autotune", "clear", "tal", "talkbox", "chord", "pitch", "changer", "dry"):
            _select_voice_plugin(desk, 0, mode)
            chain.rebuild()
            pump(0.03)
            self.assertEqual(missing_tooltips(), [], f"voice={mode}")
        for eng in (RUBBER_CHORD, CHORD_TUNE, TUNELET):
            desk.voice(0, eng)
            chain.rebuild()
            pump(0.03)
            self.assertEqual(missing_tooltips(), [], f"chord_eng={eng}")

        # Popover menu items also carry hover tooltips
        pop = _popover_menu(desk.audio_io_button, _plugin_menu_groups(desk), "autotune", lambda _: None)
        pump(0.03)
        pop_buttons = [w for w in walk(pop) if isinstance(w, Gtk.Button)]
        self.assertGreater(len(pop_buttons), 5)
        for btn in pop_buttons:
            self.assertTrue((btn.get_tooltip_text() or "").strip())
        pop.popdown()
        pump(0.02)

        # Compact small hover tooltip CSS is defined and loaded cleanly
        import desk_layout
        self.assertIn("tooltip label", desk_layout.DESK_CSS)
        self.assertIn("font-size:9.5px", desk_layout.DESK_CSS)

    def test_ctrl_plus_minus_and_zero_scale_desk_text_size_and_persist(self):
        from gi.repository import Gdk
        import desk_layout

        desk, _ = self._make_desk()
        self.assertAlmostEqual(desk.text_scale, 1.0)

        def widget_font_size(widget):
            return widget.get_style_context().get_property("font", Gtk.StateFlags.NORMAL).get_size()

        def send_key(target, keyval, mods):
            event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
            event.keyval = keyval
            event.state = mods
            return target.emit("key-press-event", event)

        ctrl = Gdk.ModifierType.CONTROL_MASK
        ctrl_shift = ctrl | Gdk.ModifierType.SHIFT_MASK

        base_editor_size = widget_font_size(desk.compose_view.editor)
        self.assertGreater(base_editor_size, 0)

        # Ctrl+= increases text size on the desk window and updates rendered CSS font size
        self.assertTrue(send_key(desk.window, Gdk.KEY_equal, ctrl))
        pump(0.03)
        self.assertAlmostEqual(desk.text_scale, 1.1)
        self.assertGreater(widget_font_size(desk.compose_view.editor), base_editor_size)

        # Ctrl+Shift++ also increases text size (works when Compose editor is focused)
        desk.set_screen("compose")
        pump(0.03)
        self.assertTrue(send_key(desk.compose_view.editor, Gdk.KEY_plus, ctrl_shift))
        pump(0.03)
        self.assertAlmostEqual(desk.text_scale, 1.2)
        size_120 = widget_font_size(desk.compose_view.editor)
        self.assertGreater(size_120, base_editor_size)

        # Ctrl+KP_Add works from search entry too
        self.assertTrue(send_key(desk.compose_view.search, Gdk.KEY_KP_Add, ctrl))
        pump(0.03)
        self.assertAlmostEqual(desk.text_scale, 1.3)

        # Ctrl+- and Ctrl+KP_Subtract decrease text size
        self.assertTrue(send_key(desk.window, Gdk.KEY_minus, ctrl))
        pump(0.03)
        self.assertAlmostEqual(desk.text_scale, 1.2)
        self.assertTrue(send_key(desk.compose_view.editor, Gdk.KEY_KP_Subtract, ctrl))
        pump(0.03)
        self.assertAlmostEqual(desk.text_scale, 1.1)

        # Clamps cleanly at min and max bounds
        for _ in range(15):
            send_key(desk.window, Gdk.KEY_minus, ctrl)
        pump(0.02)
        self.assertAlmostEqual(desk.text_scale, desk_layout.TEXT_SCALE_MIN)
        self.assertLess(widget_font_size(desk.compose_view.editor), base_editor_size)

        for _ in range(25):
            send_key(desk.window, Gdk.KEY_equal, ctrl)
        pump(0.02)
        self.assertAlmostEqual(desk.text_scale, desk_layout.TEXT_SCALE_MAX)

        # Ctrl+0 resets back to 100%
        self.assertTrue(send_key(desk.window, Gdk.KEY_0, ctrl))
        pump(0.03)
        self.assertAlmostEqual(desk.text_scale, 1.0)
        self.assertEqual(widget_font_size(desk.compose_view.editor), base_editor_size)

        # Persists chosen text_scale across restarts
        self.assertTrue(send_key(desk.window, Gdk.KEY_equal, ctrl))
        self.assertTrue(send_key(desk.window, Gdk.KEY_equal, ctrl))
        desk.flush()
        self.assertAlmostEqual(desk.session["text_scale"], 1.2)
        restarted = Desk()
        self.addCleanup(restarted.window.destroy)
        pump(0.06)
        self.assertAlmostEqual(restarted.text_scale, 1.2)
        self.assertGreater(widget_font_size(restarted.compose_view.editor), base_editor_size)
        # Restore default 1.0 scale for subsequent tests sharing the screen
        restarted.set_text_scale(1.0, save=False)

    def test_window_shrinks_and_scrolls_to_bottom_panel_even_with_tall_row(self):
        desk, _ = self._make_desk()
        # Even when a tall card pushes the 6 equal rows past the screen height, the window
        # stays freely resizable and scrolls vertically to expose the bottom panel.
        tall = Gtk.Box()
        tall.set_size_request(160, 220)
        desk.chains_view.backing_chain.strip.pack_start(tall, False, False, 0)
        tall.show()
        pump(0.08)

        min_w = desk.window.get_preferred_width()[0]
        min_h = desk.window.get_preferred_height()[0]
        self.assertLessEqual(min_w, 640)
        self.assertLessEqual(min_h, 420)

        # Left dock rows stay equal-height and vertically aligned with right chain rows.
        left_rows = desk.mic_mix.get_children()
        right_rows = desk.chains_view.get_children()
        for left_row, right_row in zip(left_rows, right_rows):
            self.assertEqual(left_row.get_allocated_height(), right_row.get_allocated_height())

        # The window can shrink freely below the workspace height and scroll vertically to the bottom panel.
        desk.window.resize(900, 500)
        pump(0.12)
        self.assertLessEqual(desk.window.get_allocated_width(), 920)
        self.assertLessEqual(desk.window.get_allocated_height(), 520)

        vadj = desk.workspace_scroll.get_vadjustment()
        self.assertGreater(vadj.get_upper(), vadj.get_page_size() + 100)
        self.assertEqual(vadj.get_value(), 0.0)

        # Vertical scroll over a horizontal ChannelChain bubbles up and scrolls the desk down.
        ev = Gdk.Event.new(Gdk.EventType.SCROLL)
        ev.direction = Gdk.ScrollDirection.DOWN
        ev.window = desk.chains_view.backing_chain.get_window()
        ev.set_device(desk.window.get_display().get_default_seat().get_pointer())
        Gtk.propagate_event(desk.chains_view.backing_chain, ev)
        pump(0.05)
        self.assertGreater(vadj.get_value(), 0.0)

        # Scrolling to the bottom brings the bottom MainScreen panel fully inside the visible window.
        vadj.set_value(vadj.get_upper() - vadj.get_page_size())
        pump(0.08)
        block = desk.chains_view.main_screen
        _, top = block.translate_coordinates(desk.window, 0, 0)
        bottom = top + block.get_allocated_height()
        win_h = desk.window.get_allocated_height()
        self.assertGreaterEqual(top, 0)
        self.assertLessEqual(bottom, win_h + 2)


if __name__ == "__main__":
    unittest.main()
