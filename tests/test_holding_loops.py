"""Tests for holding-pattern loops (`hold bars A..B`), explicit Loop On/Off, MIDI and bounce."""
from types import SimpleNamespace
import unittest

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk
import numpy as np

from desk_midi import decode
import oke
from section_controls import PassageClocks
from song_builder_desk import Passage, holding_passages
import song_builder_desk_native_test as _native
import test_oke_bounce
import test_song_parts as fixture


class HoldParsing(unittest.TestCase):
    def test_valid_single_multiple_labeled_and_adjacent_holds(self):
        text = """A leads Demo.full
  hold bars 9..12 "Bridge vamp"
  hold bars 1..4 "Milkshake warm-up"
  hold bar 5
  hold bars 6..8
"""
        _, _, _, levels = oke.parse(text)
        self.assertEqual(levels["holds"], [
            {"startBar": 0, "endBar": 4, "label": "Milkshake warm-up"},
            {"startBar": 4, "endBar": 5},
            {"startBar": 5, "endBar": 8},
            {"startBar": 8, "endBar": 12, "label": "Bridge vamp"},
        ])

    def test_invalid_hold_syntax_overlap_and_repeat_conflict(self):
        cases = [
            ("  hold\n", "Expected hold bars"),
            ("  hold bars 0..4\n", "Expected hold bars"),
            ("  hold bars 4..2\n", "start bar must not exceed"),
            ('  hold bars 1..4 ""\n', "Expected hold bars"),
            ('  hold bars 1..4 "   "\n', "Expected hold bars"),
            ("  hold bars 1..4\n  hold bars 3..6\n", "must not overlap"),
            ("  hold bars 1..4\n  hold bars 1..4\n", "must not overlap"),
            ("  repeat forever\n  hold bars 1..4\n", "Cannot combine repeat"),
            ("  repeat bars 1..4 forever\n  hold bars 5..8\n", "Cannot combine repeat"),
        ]
        for body, pattern in cases:
            with self.subTest(body=body), self.assertRaisesRegex(ValueError, pattern):
                oke.parse("A leads Demo.full\n" + body)

    def test_holding_passages_preserve_pickup_and_wrap_phase(self):
        bars = [i * 2.0 for i in range(11)]
        lead = dict(seconds=20.0, bars=bars)
        section = dict(id="s1", startBar=0, endBar=2, cycleBars=2)
        sources = {"donor": dict(sections=[section])}
        draft = dict(
            parts=[dict(mic=1, sourceSong="donor", section="s1", startBar=4, endBar=8,
                        repeat=True, pickup=-0.25)],
            okeLevels=dict(holds=[
                dict(startBar=0, endBar=2, label="Opening"),
                dict(startBar=4, endBar=6, label="Pickup vamp"),
            ]),
        )
        holds = holding_passages(lead, sources, draft)
        self.assertEqual(len(holds), 2)
        self.assertEqual((holds[0].label, holds[0].entry, holds[0].end), ("Opening · bars 1–2", 0.0, 4.0))
        self.assertEqual((holds[1].label, holds[1].start, holds[1].entry, holds[1].end),
                         ("Pickup vamp · bars 5–6", 8.0, 7.75, 12.0))
        clocks = PassageClocks("v1", (), holds[1], holds)
        region = dict(builderVersion="v1", downbeats=bars, bpm=120.0, start=0.0, end=20.0, loop=False)
        limited = clocks.limit(region, 20.0)
        self.assertTrue(limited["loop"])
        self.assertAlmostEqual(limited["start"], 7.75, places=4)
        self.assertAlmostEqual(limited["end"], 11.75, places=4)


class HoldingLoopsDesk(unittest.TestCase):
    setUp = _native.BuiltDesk.setUp
    choose = _native.BuiltDesk.choose
    wait_for = _native.BuiltDesk.wait_for
    oke_fixture = _native.BuiltDesk.oke_fixture
    open_oke = _native.BuiltDesk.open_oke
    play_frames = _native.BuiltDesk.play_frames

    def step_play(self, seconds, step=0.035):
        """Advance audio frames while running desk.tick() every 35 ms like live playback."""
        remaining = seconds
        while remaining > 1e-6:
            chunk = min(step, remaining)
            self.play_frames(chunk)
            self.desk.tick()
            remaining -= chunk

    def test_bar_one_hold_latches_on_load_and_explicit_on_off_are_idempotent(self):
        # Fixture has 8 bars at 0.5 s/bar (total 4.0 s).
        self.open_oke('  hold bars 1..2 "Warm-up"\n')
        d = self.desk
        sec = d.sections
        self.assertEqual(len(sec.holds), 1)
        self.assertEqual(sec.holds[0].label, "Warm-up · bars 1–2")
        self.assertEqual(sec.active_hold, 0)
        self.assertTrue(sec.loop.get_active())
        self.assertEqual((d.backing["start"], d.backing["end"]), (0.0, 1.0))
        self.assertTrue(sec.loop_off_button.get_style_context().has_class("hold-active"))
        self.assertIn("Warm-up · bars 1–2", sec.loop_off_button.get_tooltip_text())

        # Playing past bar 2 stays trapped inside bars 1..2.
        d.audio.call("transport", 0, 1)
        self.step_play(2.3)
        self.assertTrue(d.audio.call("playing"))
        self.assertEqual(sec.active_hold, 0)
        self.assertAlmostEqual(sec.position(), 0.3, places=3)

        # Pressing explicit Loop On / Hold repeatedly is idempotent (never turns looping off).
        sec.loop_on_button.clicked()
        sec.loop_on_button.clicked()
        self.assertTrue(sec.loop.get_active())
        self.assertEqual(sec.active_hold, 0)
        self.assertAlmostEqual(sec.position(), 0.3, places=3)

        # Pressing explicit Loop Off / Release exits smoothly WITHOUT jumping backward.
        before = sec.position()
        sec.loop_off_button.clicked()
        self.assertFalse(sec.loop.get_active())
        self.assertIsNone(sec.active_hold)
        self.assertIn(0, sec.released_holds)
        self.assertFalse(sec.loop_off_button.get_style_context().has_class("hold-active"))
        self.assertAlmostEqual(sec.position(), before, places=4)
        self.assertEqual((d.backing["start"], d.backing["end"]), (0.0, 4.0))

        # Pressing Release a second time is a safe no-op (never re-engages loop).
        sec.loop_off_button.clicked()
        self.assertFalse(sec.loop.get_active())
        self.assertIsNone(sec.window_span)

        # Subsequent ticks inside bars 1..2 do NOT re-latch; playback flows smoothly past bar 2.
        self.step_play(1.0)
        self.assertFalse(sec.loop.get_active())
        self.assertGreater(sec.position(), 1.2)
        self.assertAlmostEqual(sec.position(), before + 1.0, places=3)

        # Seeking back to bar 1 re-arms the hold so it latches again immediately.
        d.seek_to(0.0)
        self.assertEqual(sec.active_hold, 0)
        self.assertTrue(sec.loop.get_active())
        self.assertEqual((d.backing["start"], d.backing["end"]), (0.0, 1.0))

        # Releasing and then tapping Hold while still inside bars 1..2 re-catches the hold.
        sec.loop_off_button.clicked()
        self.step_play(0.25)
        self.assertFalse(sec.loop.get_active())
        sec.loop_on_button.clicked()
        self.assertTrue(sec.loop.get_active())
        self.assertEqual(sec.active_hold, 0)
        self.assertAlmostEqual(sec.position(), 0.25, places=3)

    def test_mid_song_and_adjacent_holds_auto_latch_and_rearm_on_seek(self):
        # Bar 4..5 = [1.5, 2.5), Bar 6..7 = [2.5, 3.5).
        self.open_oke('  hold bars 4..5 "Chorus vamp"\n  hold bars 6..7 "Build"\n')
        d = self.desk
        sec = d.sections
        # Bar 1 is NOT a hold, so transport starts unlooped.
        self.assertFalse(sec.loop.get_active())
        self.assertIsNone(sec.active_hold)
        self.assertEqual((d.backing["start"], d.backing["end"]), (0.0, 4.0))

        # Play through bars 1..3 cleanly; auto-latch upon crossing bar 4 (1.5 s) without jumping backward.
        d.audio.call("transport", 0, 1)
        self.step_play(1.6)
        self.assertTrue(sec.loop.get_active())
        self.assertEqual(sec.active_hold, 0)
        self.assertEqual((d.backing["start"], d.backing["end"]), (1.5, 2.5))
        self.assertAlmostEqual(sec.position(), 1.6, places=3)

        # Stay locked in bars 4..5 across multiple wraps.
        self.step_play(2.1)
        self.assertEqual(sec.active_hold, 0)
        self.assertAlmostEqual(sec.position(), 1.7, places=3)

        # Release via existing Loop toggle (Ctrl+L path) -> flows seamlessly into adjacent hold 6..7.
        sec.loop.clicked()
        self.assertFalse(sec.loop.get_active())
        self.assertIsNone(sec.active_hold)
        self.assertAlmostEqual(sec.position(), 1.7, places=3)

        # Advance 0.9 s -> crosses 2.5 s into hold 6..7 (at ~2.6 s) and auto-latches!
        self.step_play(0.9)
        self.assertTrue(sec.loop.get_active())
        self.assertEqual(sec.active_hold, 1)
        self.assertEqual((d.backing["start"], d.backing["end"]), (2.5, 3.5))
        self.assertAlmostEqual(sec.position(), 2.6, places=3)

        # Release second hold and finish the song cleanly.
        sec.loop_off_button.clicked()
        self.assertFalse(sec.loop.get_active())
        self.step_play(1.6)
        self.assertFalse(d.audio.call("playing"))

        # Seeking back before bar 4 (to 1.0 s) re-arms BOTH holds.
        d.seek_to(1.0)
        self.assertEqual(sec.released_holds, set())
        d.audio.call("transport", 0, 1)
        self.step_play(0.6)
        self.assertEqual(sec.active_hold, 0)
        self.assertTrue(sec.loop.get_active())

    def test_keyboard_shortcuts_and_midi_controls_drive_hold_and_release(self):
        self.open_oke('  hold bars 1..2 "Pad vamp"\n')
        d = self.desk
        sec = d.sections
        maps = d.midi_map.maps

        # All three transport loop controls are registered for MIDI mapping.
        for key in ("transport.loop_section", "transport.loop_on", "transport.loop_off"):
            self.assertIn(key, maps.controls)

        # Bind MIDI notes: Note 60 -> loop_on (Hold), Note 61 -> loop_off (Release).
        maps.mode(True)
        maps.armed = "transport.loop_on"
        maps.event(decode("Pads", 0x90, 60, 100), 0.0)
        maps.armed = "transport.loop_off"
        maps.event(decode("Pads", 0x90, 61, 100), 0.0)
        maps.mode(False)

        # Pressing Note 60 while already holding stays locked in hold (idempotent).
        maps.event(decode("Pads", 0x90, 60, 100), 1.0)
        maps.event(decode("Pads", 0x80, 60, 0), 1.05)
        self.assertTrue(sec.loop.get_active())
        self.assertEqual(sec.active_hold, 0)

        # Pressing Note 61 releases smoothly; pressing it twice never re-engages!
        maps.event(decode("Pads", 0x90, 61, 100), 2.0)
        maps.event(decode("Pads", 0x80, 61, 0), 2.05)
        self.assertFalse(sec.loop.get_active())
        self.assertIsNone(sec.active_hold)
        maps.event(decode("Pads", 0x90, 61, 100), 2.1)
        maps.event(decode("Pads", 0x80, 61, 0), 2.15)
        self.assertFalse(sec.loop.get_active())

        # Pressing Note 60 inside the released hold re-catches it!
        maps.event(decode("Pads", 0x90, 60, 100), 3.0)
        maps.event(decode("Pads", 0x80, 60, 0), 3.05)
        self.assertTrue(sec.loop.get_active())
        self.assertEqual(sec.active_hold, 0)

        # Keyboard shortcuts: Ctrl+Shift+L releases, Ctrl+H holds, Ctrl+Return releases.
        ctrl = Gdk.ModifierType.CONTROL_MASK
        ctrl_shift = ctrl | Gdk.ModifierType.SHIFT_MASK
        self.assertTrue(d.transport_key(d.window, SimpleNamespace(keyval=Gdk.KEY_L, state=ctrl_shift)))
        self.assertFalse(sec.loop.get_active())
        self.assertTrue(d.transport_key(d.window, SimpleNamespace(keyval=Gdk.KEY_h, state=ctrl)))
        self.assertTrue(sec.loop.get_active())
        self.assertEqual(sec.active_hold, 0)
        self.assertTrue(d.transport_key(d.window, SimpleNamespace(keyval=Gdk.KEY_Return, state=ctrl)))
        self.assertFalse(sec.loop.get_active())

    def test_out_of_range_hold_rejected_by_arrange(self):
        with self.assertRaisesRegex(ValueError, "complete recorded bars for hold"):
            self.open_oke("  hold bars 1..99\n")

    def test_hold_state_exposed_and_audience_draws_spinning_loop_icon(self):
        import cairo
        self.open_oke('  hold bars 1..2 "Warm-up"\n')
        d = self.desk
        state = d.hold_state()
        self.assertTrue(state["active"])
        self.assertEqual(state["kind"], "hold")
        self.assertEqual(state["label"], "Warm-up · bars 1–2")
        self.assertEqual((state["start_bar"], state["end_bar"]), (1, 2))

        pane = d.stage.panes[3]
        pane.set_size_request(480, 270)
        pane.get_allocated_width = lambda: 480
        pane.get_allocated_height = lambda: 270

        def render_pane():
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 480, 270)
            ctx = cairo.Context(surf)
            pane.draw_pane(pane, ctx)
            return np.frombuffer(surf.get_data(), dtype=np.uint8).reshape(270, 480, 4).copy()

        # Frame 0 while holding: accessible name marks Holding, top-right spinner is drawn transparently.
        frame0 = render_pane()
        self.assertIn("Holding", pane.get_accessible().get_name())
        self.assertNotIn("Vocals in", pane.get_accessible().get_name())
        # Advance 0.125 s (quarter bar = 90 deg rotation) and verify spinner actually rotates!
        d.audio.call("transport", 0, 1)
        self.step_play(0.125)
        frame1 = render_pane()
        # Top-right header crop where spinner sits: pixels must change as the loop chases.
        crop0 = frame0[:45, 420:480]
        crop1 = frame1[:45, 420:480]
        self.assertGreater(int(np.abs(crop1.astype(int) - crop0.astype(int)).sum()), 500)

        # Release hold -> hold_state clears, spinner disappears from top-right corner!
        d.sections.loop_off_button.clicked()
        self.assertFalse(d.hold_state()["active"])
        frame2 = render_pane()
        self.assertNotIn("Holding", pane.get_accessible().get_name())
        # In Cairo ARGB32 on little-endian x86, channel order is B, G, R, A.
        # Blue pane (index 3) background is #0D1924 -> BGR (0x24, 0x19, 0x0D).
        crop2 = frame2[:45, 420:480]
        bg_bgr = np.array([0x24, 0x19, 0x0D], dtype=np.uint8)
        self.assertTrue(np.all(crop2[:, :, :3] == bg_bgr))
        # Drawn spinner pixels must be translucent (no opaque dark badge, no bright amber, no solid white)
        # so the Blue pane background (B > G > R) comes through.
        drawn_mask = np.any(crop0[:, :, :3] != bg_bgr, axis=2)
        self.assertGreater(int(drawn_mask.sum()), 80)
        drawn = crop0[:, :, :3][drawn_mask]
        self.assertTrue(np.all(crop0[:, :, :3] >= bg_bgr))
        self.assertTrue(np.all(drawn[:, 0] > drawn[:, 1]))
        self.assertTrue(np.all(drawn[:, 1] > drawn[:, 2]))
        self.assertLess(int(drawn.max()), 180)
        # Center of the spinner between the two pause bars remains pure pane background.
        self.assertTrue(np.array_equal(frame0[20, 448, :3], bg_bgr))


class HoldingLoopsBounce(fixture.DuetRecording):
    def setUp(self):
        super().setUp()
        self.library = test_oke_bounce.folder_library(self)

    def test_bounce_plays_through_holds_without_hanging_and_supports_hold_passes(self):
        # Duet fixture is 5 bars of 2.0 s each (10.0 s total).
        text = fixture.DUET + '  hold bars 1..1 "Intro vamp"\n  hold bars 3..3 "Mid vamp"\n'
        report, audio = test_oke_bounce.run(self, text)
        self.assertEqual(len(audio["full"]), fixture.SECONDS * test_oke_bounce.RATE)
        self.assertAlmostEqual(report["seconds"], fixture.SECONDS, places=3)

        # With --hold-passes 2, each 2-second hold plays one extra pass (+4.0 s total = 14.0 s).
        report2, audio2 = test_oke_bounce.run(self, text, "--hold-passes", "2")
        self.assertAlmostEqual(report2["seconds"], fixture.SECONDS + 4.0, delta=0.05)
        self.assertAlmostEqual(len(audio2["full"]) / test_oke_bounce.RATE, fixture.SECONDS + 4.0, delta=0.05)


if __name__ == "__main__":
    unittest.main()
