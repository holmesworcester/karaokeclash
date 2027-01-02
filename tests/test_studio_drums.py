"""End-to-end native DSP and GTK Backing-chain tests for live Studio Merge drums."""
from __future__ import annotations

import ctypes as C
import math
import os
from pathlib import Path
import unittest

import numpy as np

from desk_audio import DeskAudio, F, FP, L, SP


def _render_backing(audio: DeskAudio, frames: int) -> tuple[np.ndarray, np.ndarray]:
    """Render `frames` of stereo output from the native engine with silent mic inputs."""
    left = np.zeros(frames, dtype=np.float32)
    right = np.zeros(frames, dtype=np.float32)
    zeros = [np.zeros(frames, dtype=np.float32) for _ in range(4)]
    ptrs = (FP * 4)(*(z.ctypes.data_as(FP) for z in zeros))
    block = 256
    for at in range(0, frames, block):
        n = min(block, frames - at)
        lp = (left[at:]).ctypes.data_as(FP)
        rp = (right[at:]).ctypes.data_as(FP)
        audio.call("render", ptrs, lp, rp, n)
    return left, right


class StudioDrumsNativeTests(unittest.TestCase):
    """Verify real native C++ StudioDrums DSP compiled into transport.so."""

    def setUp(self):
        self.audio = DeskAudio()
        self.audio.call("master", -1.0, 0)
        self.audio.call("backing_volume", 1.0)
        self.audio.call("backing_enabled", 1)

    def tearDown(self):
        self.audio.close()

    def _load_bed(self, bed_stereo_f32: np.ndarray, bpm: float = 120.0):
        pcm = np.ascontiguousarray(np.clip(bed_stereo_f32, -1.0, 1.0) * 32767.0, dtype=np.int16).reshape(-1)
        dur = len(bed_stereo_f32) / 48000.0
        region = dict(
            start=0.0, end=dur, bpm=bpm, loop=False,
            track="test", beat_zero=0.0, downbeats=(),
        )
        ok = self.audio.prepare_track(pcm, None, region)
        self.assertTrue(ok)
        self.audio.call("stage_lane", -1)
        self.audio.call("stage_backing_enabled", 1)
        self.audio.call("stage_backing_mix", 1, 0)
        self.audio.call("launch_at", -1, 0)
        self.audio.call("transport", 0, 1)

    def test_bypass_is_bit_exact_and_studio_merge_reinforces_exact_hits(self):
        sr = 48000
        dur = 1.6
        n = int(dur * sr)
        t = np.arange(n, dtype=np.float64) / sr
        # Synthetic backing bed: 6 kHz hi-hat shimmer (above 150 Hz) + weak 60 Hz hum (below 150 Hz)
        bed_mono = (0.14 * np.sin(2.0 * np.pi * 6000.0 * t) + 0.08 * np.sin(2.0 * np.pi * 60.0 * t)).astype(np.float32)
        bed = np.column_stack((bed_mono, bed_mono))

        # 1) Disabled (default): must be 100% bit-exact pass-through even with triggers loaded!
        self._load_bed(bed)
        self.audio.set_drum_hits([(int(0.4 * sr), 0, 1.0), (int(0.9 * sr), 1, 1.0)])
        self.audio.call("drum_param", 0, 0.0)
        l_off, r_off = _render_backing(self.audio, n)

        self._load_bed(bed)
        self.audio.set_drum_hits([])
        l_ref, r_ref = _render_backing(self.audio, n)
        np.testing.assert_allclose(l_off, l_ref, atol=1e-6)
        np.testing.assert_allclose(r_off, r_ref, atol=1e-6)

        # 2) Enabled (Studio Merge): kick @ 0.40s and snare @ 0.90s must punch cleanly while keeping >150 Hz shimmer!
        self._load_bed(bed)
        self.audio.set_drum_hits([(int(0.4 * sr), 0, 1.0), (int(0.9 * sr), 1, 1.0)])
        self.audio.call("drum_param", 0, 1.0)   # enabled = ON
        self.audio.call("drum_param", 1, 1.0)   # kit = 909
        self.audio.call("drum_param", 2, 1.0)   # kick = 100%
        self.audio.call("drum_param", 3, 0.9)   # snare = 90%
        self.audio.call("drum_param", 4, 0.9)   # orig >150Hz = 90%
        self.audio.call("drum_param", 5, 0.6)   # snare gate = 60%
        self.audio.call("drum_param", 6, 0.3)   # bus glue = 30%
        l_on, r_on = _render_backing(self.audio, n)

        self.assertTrue(np.all(np.isfinite(l_on)))
        self.assertLessEqual(float(np.max(np.abs(l_on))), 1.0)

        # Kick window (0.40..0.48s) must be dramatically louder than quiet pre-kick window (0.20..0.35s)
        pre_rms = float(np.sqrt(np.mean(l_on[int(0.20 * sr):int(0.35 * sr)] ** 2)))
        kick_rms = float(np.sqrt(np.mean(l_on[int(0.40 * sr):int(0.48 * sr)] ** 2)))
        snare_rms = float(np.sqrt(np.mean(l_on[int(0.90 * sr):int(0.98 * sr)] ** 2)))
        gate_tail_rms = float(np.sqrt(np.mean(l_on[int(0.96 * sr):int(1.01 * sr)] ** 2)))
        self.assertGreater(kick_rms, pre_rms * 2.2)
        self.assertGreater(snare_rms, pre_rms * 1.8)
        self.assertGreater(gate_tail_rms, pre_rms * 1.2)

        # 3) Switching kit (707 vs 808) & dropping orig to 0% must produce audibly distinct output
        self._load_bed(bed)
        self.audio.call("drum_param", 1, 2.0)   # kit = 808
        self.audio.call("drum_param", 4, 0.0)   # orig = 0% (pure drum machine!)
        l_808, _ = _render_backing(self.audio, n)
        # Pre-kick silence window must drop near zero when orig=0%!
        pre_dry_rms = float(np.sqrt(np.mean(l_808[int(0.20 * sr):int(0.35 * sr)] ** 2)))
        self.assertLess(pre_dry_rms, 0.01)
        # 808 kick tail (0.50..0.62s) is longer & heavier than 909/707
        tail_808 = float(np.sqrt(np.mean(l_808[int(0.50 * sr):int(0.62 * sr)] ** 2)))
        self.assertGreater(tail_808, 0.04)

    def test_parametric_kick_snare_and_hat_choke_dsp(self):
        sr = 48000
        dur = 1.0
        n = int(dur * sr)
        silent = np.zeros((n, 2), dtype=np.float32)

        def run_case(hits, params):
            self._load_bed(silent)
            self.audio.set_drum_hits(hits)
            # Reset to clean dry machine defaults
            self.audio.call("drum_param", 0, 1.0)   # enabled
            self.audio.call("drum_param", 1, 1.0)   # 909
            self.audio.call("drum_param", 2, 1.0)   # kick lvl
            self.audio.call("drum_param", 3, 1.0)   # snare lvl
            self.audio.call("drum_param", 4, 0.0)   # orig = 0%
            self.audio.call("drum_param", 5, 0.0)   # gate = 0%
            self.audio.call("drum_param", 6, 0.0)   # glue = 0%
            self.audio.call("drum_param", 7, 0.0)   # kick.tune
            self.audio.call("drum_param", 8, 0.5)   # kick.decay
            self.audio.call("drum_param", 9, 0.5)   # kick.attack
            self.audio.call("drum_param", 10, 0.0)  # snare.tune
            self.audio.call("drum_param", 11, 0.65) # snare.snappy
            self.audio.call("drum_param", 12, 0.45) # snare.decay
            self.audio.call("drum_param", 13, 1.0)  # hat lvl
            self.audio.call("drum_param", 14, 0.5)  # hat.tone
            self.audio.call("drum_param", 15, 0.5)  # hat.decay
            self.audio.call("drum_param", 16, 0.55) # hat.metal
            for pid, val in params.items():
                self.audio.call("drum_param", pid, float(val))
            return _render_backing(self.audio, n)

        # 1) Kick Decay & Tune
        k_hit = [(int(0.10 * sr), 0, 1.0)]
        k_short, _ = run_case(k_hit, {8: 0.0})
        k_long, _ = run_case(k_hit, {8: 1.0})
        rms_short_tail = float(np.sqrt(np.mean(k_short[int(0.24 * sr):int(0.36 * sr)] ** 2)))
        rms_long_tail = float(np.sqrt(np.mean(k_long[int(0.24 * sr):int(0.36 * sr)] ** 2)))
        self.assertGreater(rms_long_tail, rms_short_tail * 4.0)

        k_low, _ = run_case(k_hit, {7: -6.0, 8: 0.8, 9: 0.1})
        k_high, _ = run_case(k_hit, {7: +6.0, 8: 0.8, 9: 0.1})
        seg_lo = k_low[int(0.14 * sr):int(0.30 * sr)]
        seg_hi = k_high[int(0.14 * sr):int(0.30 * sr)]
        freqs = np.fft.rfftfreq(len(seg_lo), 1.0 / sr)
        f_lo = freqs[int(np.argmax(np.abs(np.fft.rfft(seg_lo))))]
        f_hi = freqs[int(np.argmax(np.abs(np.fft.rfft(seg_hi))))]
        self.assertGreater(f_hi, f_lo * 1.45)

        # 2) Snare Snappy (wire energy vs shell) & Decay
        s_hit = [(int(0.10 * sr), 1, 1.0)]
        s_woody, _ = run_case(s_hit, {11: 0.0, 12: 0.4})
        s_wire, _ = run_case(s_hit, {11: 1.0, 12: 0.4})
        # High-frequency energy (> 2.5 kHz) must be much stronger when snappy=100%
        hf_mask = np.fft.rfftfreq(int(0.12 * sr), 1.0 / sr) > 2500.0
        hf_woody = float(np.mean(np.abs(np.fft.rfft(s_woody[int(0.10 * sr):int(0.22 * sr)]))[hf_mask]))
        hf_wire = float(np.mean(np.abs(np.fft.rfft(s_wire[int(0.10 * sr):int(0.22 * sr)]))[hf_mask]))
        self.assertGreater(hf_wire, hf_woody * 3.0)

        s_short, _ = run_case(s_hit, {12: 0.0})
        s_long, _ = run_case(s_hit, {12: 1.0})
        self.assertGreater(
            float(np.sqrt(np.mean(s_long[int(0.22 * sr):int(0.34 * sr)] ** 2))),
            float(np.sqrt(np.mean(s_short[int(0.22 * sr):int(0.34 * sr)] ** 2))) * 4.0,
        )

        # 3) Open Hat + Authentic Closed-Hat Choke
        oh_only_l, oh_only_r = run_case([(int(0.10 * sr), 3, 1.0)], {13: 1.0, 15: 0.85})
        choked_l, choked_r = run_case([(int(0.10 * sr), 3, 1.0), (int(0.18 * sr), 2, 1.0)], {13: 1.0, 15: 0.85})
        # Slight right stereo placement on hats
        self.assertGreater(float(np.sqrt(np.mean(oh_only_r ** 2))), float(np.sqrt(np.mean(oh_only_l ** 2))))
        # After the closed hat hits at 0.18s and decays, the open hat tail (0.30..0.44s) must be choked!
        tail_ring = float(np.sqrt(np.mean(oh_only_r[int(0.30 * sr):int(0.44 * sr)] ** 2)))
        tail_choked = float(np.sqrt(np.mean(choked_r[int(0.30 * sr):int(0.44 * sr)] ** 2)))
        self.assertGreater(tail_ring, 0.02)
        self.assertLess(tail_choked, tail_ring * 0.25)


class StudioDrumsControlsTests(unittest.TestCase):
    """Verify DrumControls persistence, kit switching, reset, and GTK Backing chain wiring."""

    def test_drum_controls_session_persistence_and_params(self):
        import gi
        gi.require_version("Gtk", "3.0")
        from drum_controls import DrumControls

        calls = []

        class FakeAudio:
            def call(self, name, *args):
                calls.append((name, args))

        saved = [0]
        session = {}
        dc = DrumControls(FakeAudio(), session, lambda: saved.__setitem__(0, saved[0] + 1))

        self.assertFalse(dc.enabled)
        self.assertEqual(dc.kit, 0)
        self.assertEqual(dc.status_text(), "No triggers")

        dc.set_enabled(True)
        dc.set_kit(1)
        dc.controls["drums.kick"].set_value(110)
        dc.controls["drums.gate"].set_value(55)
        dc.set_hit_counts(67, 12, 94, song_key="sweet-dreams")

        self.assertTrue(session["drums"]["enabled"])
        self.assertEqual(session["drums"]["kit"], 1)
        self.assertAlmostEqual(session["drums"]["drums.kick"], 110.0)
        self.assertEqual(dc.status_text(), "67K · 12S · 94H")
        self.assertIn(("drum_param", (0, 1.0)), calls)
        self.assertIn(("drum_param", (1, 1.0)), calls)
        self.assertIn(("drum_param", (2, 1.1)), calls)
        self.assertGreater(saved[0], 0)

        # Reloading from session restores exact state!
        calls.clear()
        dc2 = DrumControls(FakeAudio(), session, lambda: None)
        self.assertTrue(dc2.enabled)
        self.assertEqual(dc2.kit, 1)
        self.assertAlmostEqual(dc2.controls["drums.kick"].get_value(), 110.0)
        self.assertAlmostEqual(dc2.controls["drums.gate"].get_value(), 55.0)

    def test_drum_moods_apply_detect_and_custom_fallback(self):
        import gi
        gi.require_version("Gtk", "3.0")
        from drum_controls import DrumControls

        class FakeAudio:
            def call(self, name, *args):
                pass

        dc = DrumControls(FakeAudio(), {}, lambda: None)
        self.assertEqual(dc.active_mood(), "studio")
        self.assertFalse(dc.enabled)

        dc.apply_mood("dark-80s")
        self.assertTrue(dc.enabled)
        self.assertEqual(dc.kit, 0)
        self.assertEqual(dc.active_mood(), "dark-80s")
        self.assertAlmostEqual(dc.controls["drums.gate"].get_value(), 60.0)

        dc.apply_mood("808-boom")  # alias -> hiphop-808
        self.assertEqual(dc.kit, 2)
        self.assertEqual(dc.active_mood(), "hiphop-808")
        self.assertAlmostEqual(dc.controls["drums.kick"].get_value(), 120.0)

        dc.apply_mood("stark")
        self.assertEqual(dc.active_mood(), "stark")
        self.assertAlmostEqual(dc.controls["drums.orig"].get_value(), 0.0)

        # Tweaking a single knob switches active_mood() to None (Custom)
        dc.controls["drums.glue"].set_value(77.0)
        self.assertIsNone(dc.active_mood())

        # Reset returns to calibrated studio defaults
        dc.reset()
        self.assertEqual(dc.active_mood(), "studio")

    def test_backing_chain_drums_controls_are_vertical_with_reset_button(self):
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
        from types import SimpleNamespace
        from drum_controls import DrumControls
        from device_chain import ChannelChain

        class FakeAudio:
            def call(self, name, *args):
                return 0

        class FakeDesk:
            closed = False
            session = {"chains": {"backing": [{"kind": "drums", "folded": False}]}}
            midi_map = SimpleNamespace(register=lambda *_: None)
            def save(self):
                pass
            def mic_defaults(self):
                return {"ceiling_db": -1.0}

        desk = FakeDesk()
        desk.drums = DrumControls(FakeAudio(), desk.session, desk.save)
        chain = ChannelChain(desk, "backing", None)

        def collect(w, out):
            out[w.get_name()] = w
            if isinstance(w, Gtk.Container):
                for c in w.get_children():
                    collect(c, out)

        ws = {}
        collect(chain, ws)

        # Every drum control group (kick, snare, hat, bus) must use a compact 2x2 grid (not a wide horizontal strip)
        for slug in ("kick", "snare", "hat", "bus"):
            grid = ws[f"drums.controls.{slug}"]
            self.assertIsInstance(grid, Gtk.Grid)
            self.assertIsNotNone(grid.get_child_at(0, 0))
            self.assertIsNotNone(grid.get_child_at(0, 1))

        # Explicit Reset button resets kit and all dials back to calibrated defaults
        desk.drums.apply_mood("hiphop-808", enable=True)
        desk.drums.controls["drums.glue"].set_value(88.0)
        self.assertEqual(desk.drums.kit, 2)
        self.assertIsNone(desk.drums.active_mood())

        reset_btn = ws["drums.reset"]
        self.assertEqual(reset_btn.get_label(), "Reset")
        reset_btn.clicked()
        self.assertEqual(desk.drums.kit, 0)
        self.assertEqual(desk.drums.active_mood(), "studio")
        self.assertAlmostEqual(desk.drums.controls["drums.glue"].get_value(), 30.0)

        # Removing Studio Drums via × leaves the + add button present so it can be re-added!
        ws["chain.backing.drums.remove"].clicked()
        while Gtk.events_pending():
            Gtk.main_iteration()
        ws2 = {}
        collect(chain, ws2)
        self.assertNotIn("drums.reset", ws2)
        self.assertIn("chain.backing.add", ws2)
        chain._add_device("drums")
        while Gtk.events_pending():
            Gtk.main_iteration()
        ws3 = {}
        collect(chain, ws3)
        self.assertIn("drums.reset", ws3)


class StudioDrumsOkeGrammarAndCueTests(unittest.TestCase):
    """Verify `.oke` parsing of `drums.*` (kits, moods, knobs, bar cues) and live MicCues."""

    def test_oke_parse_drums_moods_and_overrides(self):
        import oke
        import oke_sounds

        _lead, _charts, _loops, levels = oke.parse(
            """A leads SweetDreams.full
  drums 0 dB
  drums.mood = dark-80s
  drums.gate = 75%
  drums.kick.tune = -3 st
  drums.kick.decay = 80%
  drums.snare.tune = +2 st
  drums.snare.snappy = 90%
  drums.hat = 60%
  drums.hat.tone = 70%
  drums.hat.metal = 85%
  at bar 9
    drums.mood = stark
  at bar 17
    drums.kit = 909
    drums.orig = 80%
  at bar 25
    drums.studio = off
"""
        )
        settings = levels["micSettings"]
        self.assertEqual(len(settings), 4)

        start = settings[0]["targets"]["0"]
        self.assertTrue(start["drums.enabled"])
        self.assertEqual(start["drums.kit"], 0)
        self.assertAlmostEqual(start["drums.kick"], 100.0)
        self.assertAlmostEqual(start["drums.gate"], 75.0)  # Override on top of dark-80s!
        self.assertAlmostEqual(start["drums.kick.tune"], -3.0)
        self.assertAlmostEqual(start["drums.kick.decay"], 80.0)
        self.assertAlmostEqual(start["drums.snare.tune"], 2.0)
        self.assertAlmostEqual(start["drums.snare.snappy"], 90.0)
        self.assertAlmostEqual(start["drums.hat"], 60.0)
        self.assertAlmostEqual(start["drums.hat.tone"], 70.0)
        self.assertAlmostEqual(start["drums.hat.metal"], 85.0)

        bar9 = settings[1]["targets"]["0"]
        self.assertEqual(settings[1]["cue"], "at bar 9")
        self.assertAlmostEqual(bar9["drums.orig"], 0.0)  # stark mood drops original drum bed
        self.assertAlmostEqual(bar9["drums.hat"], 70.0)  # stark mood brings in synthetic 707 hats!

        bar17 = settings[2]["targets"]["0"]
        self.assertEqual(bar17["drums.kit"], 1)
        self.assertTrue(bar17["drums.enabled"])
        self.assertAlmostEqual(bar17["drums.orig"], 80.0)

        bar25 = settings[3]["targets"]["0"]
        self.assertFalse(bar25["drums.enabled"])

        # Validation: invalid mood, invalid kit, out-of-range %, out-of-range tune, and word-cue rejection
        with self.assertRaises(ValueError):
            oke_sounds.read_value("drums.mood", "jazz-improvised", 1)
        with self.assertRaises(ValueError):
            oke_sounds.read_value("drums.kit", "606", 1)
        with self.assertRaises(ValueError):
            oke_sounds.read_value("drums.orig", "140%", 1)
        with self.assertRaises(ValueError):
            oke_sounds.read_value("drums.kick.tune", "+12 st", 1)
        with self.assertRaises(ValueError):
            oke.parse(
                """A leads SweetDreams.full
  on every "dreams"
    drums.mood = arena
"""
            )

    def test_mic_cues_apply_and_restore_backing_drums(self):
        import gi
        gi.require_version("Gtk", "3.0")
        from drum_controls import DrumControls
        from oke_playback import MicCues

        class FakeAudio:
            def call(self, name, *args):
                return 0

        class FakeChain:
            def __init__(self):
                self.rebuilds = 0

            def rebuild(self):
                self.rebuilds += 1

        class FakeChainsView:
            def __init__(self):
                self.backing_chain = FakeChain()
                self.mic_chains = [FakeChain() for _ in range(4)]

        class FakePlugin:
            dials = ()
            name = ""
            cue = ""

        class FakeDesk:
            def __init__(self):
                self.audio = FakeAudio()
                self.drums = DrumControls(self.audio, {}, lambda: None)
                self.tal_panels = [None] * 4
                self.plugin_panels = [FakePlugin() for _ in range(4)]
                self.chains_view = FakeChainsView()

            def get_lane_control(self, lane, key):
                if key == "drums.enabled":
                    return self.drums.enabled
                if key == "drums.kit":
                    return self.drums.kit
                return self.drums.controls[key].get_value()

            def set_lane_control(self, lane, key, value):
                if key == "drums.enabled":
                    self.drums.set_enabled(bool(value))
                elif key == "drums.kit":
                    self.drums.set_kit(int(value))
                elif key in self.drums.controls:
                    self.drums.controls[key].set_value(float(value))

        class FakeRack:
            def __init__(self):
                self.suspended = set()
                self.active = set()
                self.cues = None

        desk = FakeDesk()
        rack = FakeRack()
        lanes = [{} for _ in range(4)]
        events = [
            {"mic": 0, "time": 0.0, "values": {"drums.enabled": True, "drums.kit": 0, "drums.gate": 60.0}},
            {"mic": 0, "time": 2.0, "values": {"drums.kit": 1, "drums.orig": 0.0}},
        ]
        cues = MicCues(desk, events)
        rack.cues = cues
        cues.start(rack, lanes, 0.0)

        self.assertTrue(desk.drums.enabled)
        self.assertEqual(desk.drums.kit, 0)
        self.assertAlmostEqual(desk.drums.controls["drums.gate"].get_value(), 60.0)
        self.assertGreaterEqual(desk.chains_view.backing_chain.rebuilds, 1)
        # Room snapshot recorded original values for clean unload restoration
        self.assertFalse(lanes[3]["drums.enabled"])
        self.assertAlmostEqual(lanes[3]["drums.gate"], 25.0)

        # Advance to 2.1 s -> bar cue flips kit to 909 and orig to 0%
        cues.apply(2.1)
        self.assertEqual(desk.drums.kit, 1)
        self.assertAlmostEqual(desk.drums.controls["drums.orig"].get_value(), 0.0)

        # Live edit removing automation restores original room values & rebuilds backing chain
        empty = MicCues(desk, [])
        empty.replace(rack, lanes, 2.1)
        self.assertFalse(desk.drums.enabled)
        self.assertEqual(desk.drums.kit, 0)
        self.assertAlmostEqual(desk.drums.controls["drums.orig"].get_value(), 90.0)
        self.assertAlmostEqual(desk.drums.controls["drums.gate"].get_value(), 25.0)


class StudioDrumsBounceOkeTests(unittest.TestCase):
    """End-to-end bounce-oke verification with real song percussion lanes and Studio Drums cues."""

    def test_bounce_oke_applies_drum_moods_and_bar_switch(self):
        import json
        import tempfile
        from scipy.io import wavfile
        import karaoke_files

        library = karaoke_files.root()
        if not library or not (library / "Songs").is_dir():
            self.skipTest("KARAOKE_LIBRARY not configured with Songs")
        try:
            import audio  # noqa: F401
        except ImportError:
            self.skipTest("KARAOKE_RUNTIME linux-four not on PYTHONPATH")

        import oke_bounce

        tmp_root = Path("/mnt/storage/holmes-tmp")
        tmp_dir = str(tmp_root) if tmp_root.is_dir() else None
        with tempfile.TemporaryDirectory(dir=tmp_dir, prefix="test-sd-bounce-") as td:
            td_path = Path(td)
            (td_path / "off.oke").write_text(
                "A leads SweetDreams.full\n  drums 0 dB\n  drums.studio = off\n",
                encoding="utf-8",
            )
            (td_path / "moods.oke").write_text(
                "A leads SweetDreams.full\n"
                "  drums 0 dB\n"
                "  drums.mood = dark-80s\n"
                "  at bar 9\n"
                "    drums.mood = stark\n"
                "    drums.kit = 909\n",
                encoding="utf-8",
            )
            rep_off = oke_bounce.bounce(td_path / "off.oke", td_path / "out_off", bars=(5, 12))
            rep_on = oke_bounce.bounce(td_path / "moods.oke", td_path / "out_on", bars=(5, 12))

            self.assertTrue(rep_on["opening"])
            self.assertEqual(rep_on["opening"][0]["values"]["drums.gate"], 60.0)
            self.assertTrue(rep_on["cues"])
            self.assertEqual(rep_on["cues"][0]["values"]["drums.kit"], 1)
            self.assertEqual(rep_on["cues"][0]["values"]["drums.orig"], 0.0)

            _, b_off = wavfile.read(td_path / "out_off/backing.wav")
            _, b_on = wavfile.read(td_path / "out_on/backing.wav")
            n = min(len(b_off), len(b_on))
            mid = n // 2
            diff_first = float(np.sqrt(np.mean((b_on[:mid] - b_off[:mid]) ** 2)))
            diff_second = float(np.sqrt(np.mean((b_on[mid:n] - b_off[mid:n]) ** 2)))
            # Both the dark-80s opening and the stark+909 bar-9 switch must audibly transform the bed
            self.assertGreater(diff_first, 0.05)
            self.assertGreater(diff_second, 0.05)

    def test_hybrid_kick_snap_locks_to_beater_attack_not_body_zero_crossing(self):
        """DMX-style kicks (sharp beater click followed 15 ms later by a louder 60 Hz body)
        must snap within < 2 ms of the beater attack so Studio Drums never flams/echoes."""
        import drum_killer_kits as dk

        sr = dk.RATE
        dur = 2.0
        n = int(dur * sr)
        mono = np.zeros(n, dtype=np.float64)
        hit_times = [0.40, 0.85, 1.30]
        for t0 in hit_times:
            i0 = int(round(t0 * sr))
            # 1) Crisp 2.5 ms beater click at t0 (amp 0.19)
            click_n = int(0.0025 * sr)
            tc = np.arange(click_n) / sr
            mono[i0:i0 + click_n] += 0.19 * np.sin(2.0 * np.pi * 1200.0 * tc) * np.exp(-tc / 0.0012)
            # 2) Louder 60 Hz body peaking ~16 ms after t0 (amp 0.25) with zero-crossings every ~8 ms
            body_n = int(0.090 * sr)
            tb = np.arange(body_n) / sr
            env = (1.0 - np.exp(-tb / 0.006)) * np.exp(-tb / 0.040)
            mono[i0:i0 + body_n] += 0.25 * env * np.sin(2.0 * np.pi * 62.0 * tb)
        stereo = np.column_stack((mono, mono)).astype(np.float32)
        lanes = [dict(notes=[[t0 - 0.006, t0 + 0.09, 36, 110] for t0 in hit_times])]

        hits = dk.detect_drum_hits_hybrid(stereo, midi_path=None, rate=sr, percussion_lanes=lanes)
        kicks = [h for h in hits if h.voice == "kick"]
        self.assertEqual(len(kicks), len(hit_times))
        for actual, expected in zip(kicks, hit_times):
            self.assertLess(abs(actual.time - expected), 0.002,
                            f"kick snapped to {actual.time:.4f}s vs true attack {expected:.4f}s")


if __name__ == "__main__":
    unittest.main()
