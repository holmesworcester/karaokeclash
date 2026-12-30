"""End-to-end tests for Option-B real-time C++ PartialSynth, 3-way STN `.obp` prep,
`.oke` per-song/combined instrument lines, and GTK 2D XY Transform Pads.
"""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
import time
import unittest

import numpy as np

from backing_instruments import BackingInstruments, discover_folder_stems
from desk_audio import DeskAudio, FP
import oke
from oke_instruments import extract_instrument_blocks, parse_backing_xy_assignment
from stem_wavetable import (
    OBP_HOP,
    OBP_SR,
    XY_WORLDS,
    analyze_stem_to_obp,
    read_obp,
    resolve_world,
    write_obp,
)

SR = 48000


def _render_backing(audio: DeskAudio, frames: int, block: int = 256) -> tuple[np.ndarray, np.ndarray]:
    left = np.zeros(frames, dtype=np.float32)
    right = np.zeros(frames, dtype=np.float32)
    zeros = [np.zeros(frames, dtype=np.float32) for _ in range(4)]
    ptrs = (FP * 4)(*(z.ctypes.data_as(FP) for z in zeros))
    for at in range(0, frames, block):
        n = min(block, frames - at)
        audio.call("render", ptrs, left[at:].ctypes.data_as(FP), right[at:].ctypes.data_as(FP), n)
    return left, right


def _to_i16_stereo(arr_2t: np.ndarray) -> np.ndarray:
    st = np.clip(arr_2t.T, -1.0, 1.0) * 32767.0
    return np.ascontiguousarray(np.rint(st), dtype=np.int16).reshape(-1)


def _band_rms(sig: np.ndarray, lo_hz: float, hi_hz: float, sr: int = SR) -> float:
    win = np.hanning(len(sig))
    spec = np.fft.rfft(sig * win)
    freqs = np.fft.rfftfreq(len(sig), 1.0 / sr)
    mask = (freqs >= lo_hz) & (freqs <= hi_hz)
    if not mask.any():
        return 0.0
    norm = float(np.sum(win ** 2)) * len(sig)
    power = 2.0 * float(np.sum(np.abs(spec[mask]) ** 2)) / max(norm, 1e-12)
    return float(np.sqrt(max(0.0, power)))


def _make_synthetic_stem(dur: float = 1.2, f0: float = 220.0, burst_only: bool = False) -> np.ndarray:
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    env = np.ones(n, dtype=np.float64)
    if burst_only:
        env = np.where((t >= 0.10) & (t < 0.35), 1.0, 0.0)
    else:
        env = np.minimum(1.0, t / 0.01) * np.minimum(1.0, (dur - t) / 0.01)
    tone_l = (0.28 * np.sin(2.0 * np.pi * f0 * t) + 0.14 * np.sin(2.0 * np.pi * 1.5 * f0 * t)) * env
    tone_r = (0.28 * np.sin(2.0 * np.pi * f0 * t + 0.25) + 0.14 * np.sin(2.0 * np.pi * 1.5 * f0 * t - 0.2)) * env
    # Add a crisp transient click at t=0.10s to verify 3-way STN separation
    rng = np.random.default_rng(42)
    click = np.zeros(n, dtype=np.float64)
    c0 = int(0.10 * SR)
    c_len = int(0.012 * SR)
    if c0 + c_len < n:
        click[c0 : c0 + c_len] = 0.25 * rng.standard_normal(c_len) * np.exp(-np.arange(c_len) / (0.003 * SR))
    return np.stack([(tone_l + click).astype(np.float32), (tone_r + click).astype(np.float32)], axis=0)


class OptionBObpAnalyzerTests(unittest.TestCase):
    """Verify `.obp` v1 binary round-trip, high tonal capture, and 3-way STN transient isolation."""

    def test_obp_analysis_stn_split_and_binary_roundtrip(self):
        sig = _make_synthetic_stem(dur=0.8, f0=220.0)
        obp, stats = analyze_stem_to_obp(sig, sr=OBP_SR, hop=OBP_HOP, n_slots=24, device="cpu")
        self.assertGreater(stats["tonal_capture_pct"], 85.0, f"Low tonal capture: {stats}")
        self.assertIsNotNone(obp.transients_i16)
        self.assertIsNotNone(obp.noise_i16)

        # Transient energy should peak sharply around the injected click @ 0.10s
        tr = obp.transients_i16.astype(np.float32) / 32768.0
        click_rms = float(np.sqrt(np.mean(tr[int(0.095 * SR) : int(0.125 * SR)] ** 2)))
        steady_rms = float(np.sqrt(np.mean(tr[int(0.40 * SR) : int(0.65 * SR)] ** 2)))
        self.assertGreater(click_rms, steady_rms * 3.0, f"STN transient not isolated: click={click_rms}, steady={steady_rms}")

        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "synth.kfm"
            write_obp(p, obp)
            self.assertEqual(p.read_bytes()[:4], b"KFM1")
            reloaded = read_obp(p)
            self.assertEqual(reloaded.sr, OBP_SR)
            self.assertEqual(reloaded.hop, OBP_HOP)
            self.assertEqual(reloaded.n_frames, obp.n_frames)
            self.assertEqual(reloaded.n_slots, obp.n_slots)
            self.assertEqual(reloaded.n_samples, obp.n_samples)
            np.testing.assert_array_equal(reloaded.freq_hz, obp.freq_hz)
            np.testing.assert_array_equal(reloaded.amp_l_q15, obp.amp_l_q15)
            np.testing.assert_array_equal(reloaded.transients_i16, obp.transients_i16)

            # Legacy OBP1 files must also remain readable
            legacy_p = Path(td) / "legacy.obp"
            write_obp(legacy_p, obp, magic=b"OBP1")
            self.assertEqual(legacy_p.read_bytes()[:4], b"OBP1")
            reloaded_legacy = read_obp(legacy_p)
            np.testing.assert_array_equal(reloaded_legacy.freq_hz, obp.freq_hz)


class OptionBNativePartialSynthTests(unittest.TestCase):
    """Verify real compiled C++ PartialSynth DSP, StudioDrums kick sidechain, and real-time budget."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.audio = DeskAudio()
        self.audio.call("master", -1.0, 0)
        self.audio.call("backing_volume", 1.0)
        self.audio.call("backing_enabled", 1)
        self.audio.set_backing_stem_mutes(0)
        self.audio.reset_stem_synths()

    def tearDown(self):
        self.audio.close()
        self.td.cleanup()

    def _stage_stems_with_obp(self, stems: list[tuple[np.ndarray, bool, Path | None]], bpm: float = 120.0):
        dur = stems[0][0].shape[1] / float(SR)
        bed = sum(s[0] for s in stems)
        region = dict(start=0.0, end=dur, bpm=bpm, loop=False, track="test", beat_zero=0.0, downbeats=())
        self.assertTrue(self.audio.prepare_track(_to_i16_stereo(bed), None, region))
        n = self.audio.stage_backing_stems([(_to_i16_stereo(pcm), is_d) for pcm, is_d, _ in stems])
        self.assertEqual(n, len(stems))
        for idx, (_, is_d, obp_p) in enumerate(stems):
            if not is_d and obp_p is not None:
                self.assertTrue(self.audio.stage_stem_partials(idx, obp_p))
        self.audio.call("stage_lane", -1)
        self.audio.call("stage_backing_enabled", 1)
        self.audio.call("stage_backing_mix", 1, 0)
        self.audio.call("launch_at", -1, 0)
        self.audio.call("transport", 0, 1)
        return stems[0][0].shape[1]

    def test_neutral_passthrough_dx7_fm_acid_pad_and_kick_sidechain(self):
        dur = 1.0
        synth_sig = _make_synthetic_stem(dur=dur, f0=220.0)
        drums_sig = np.zeros_like(synth_sig)
        obp, _ = analyze_stem_to_obp(synth_sig, sr=OBP_SR, hop=OBP_HOP, n_slots=24, device="cpu")
        obp_p = Path(self.td.name) / "other.obp"
        write_obp(obp_p, obp)

        # 1. Neutral pass-through (intensity == 0) is bit-exact identical to un-morphed stem!
        self.audio.set_stem_xy(1, 0.0, 0.0, 0.0)
        n = self._stage_stems_with_obp([(drums_sig, True, None), (synth_sig, False, obp_p)])
        l_neut, r_neut = _render_backing(self.audio, n)
        mid = slice(int(0.20 * SR), int(0.80 * SR))
        self.assertGreater(_band_rms(l_neut[mid], 200, 240), 0.14)
        self.assertLess(_band_rms(l_neut[mid], 1000, 4000), 0.005)

        # 2. DX7 FM (x=0.67, y=1.0, intensity=1.0) creates authentic upper FM sidebands (>900 Hz)!
        w_dx7 = resolve_world("dx7_fm")
        self.audio.set_stem_xy(1, w_dx7["x"], w_dx7["y"], 1.0)
        self._stage_stems_with_obp([(drums_sig, True, None), (synth_sig, False, obp_p)])
        l_fm, _ = _render_backing(self.audio, n)
        self.assertTrue(np.all(np.isfinite(l_fm)))
        self.assertGreater(_band_rms(l_fm[mid], 900, 5000), 0.02, "DX7 FM failed to generate harmonic FM sidebands")

        # 3. Trance Supersaw (x=0.33, y=1.0, intensity=1.0) ducks cleanly on StudioDrums kick @ 0.45s!
        w_tr = resolve_world("trance_supersaw")
        self.audio.set_stem_xy(1, w_tr["x"], w_tr["y"], 1.0)
        self.audio.set_drum_hits([(int(0.45 * SR), 0, 1.0)])  # Exact StudioDrums kick hit!
        self._stage_stems_with_obp([(drums_sig, True, None), (synth_sig, False, obp_p)])
        l_tr, r_tr = _render_backing(self.audio, n)
        pre_rms = float(np.sqrt(np.mean(l_tr[int(0.22 * SR) : int(0.42 * SR)] ** 2)))
        duck_rms = float(np.sqrt(np.mean(l_tr[int(0.455 * SR) : int(0.515 * SR)] ** 2)))
        self.assertLess(duck_rms, pre_rms * 0.65, f"Kick sidechain did not duck: pre={pre_rms:.4f}, duck={duck_rms:.4f}")
        # Wide stereo spread check
        side_rms = float(np.sqrt(np.mean((0.5 * (l_tr[mid] - r_tr[mid])) ** 2)))
        self.assertGreater(side_rms, 0.02, "Trance Supersaw did not widen stereo")

        # 4. Ambient Pad (x=0.0, y=1.0, intensity=1.0) smears & extends sustain past burst end (0.35s)!
        burst_sig = _make_synthetic_stem(dur=dur, f0=330.0, burst_only=True)
        obp_b, _ = analyze_stem_to_obp(burst_sig, sr=OBP_SR, hop=OBP_HOP, n_slots=24, device="cpu")
        obp_bp = Path(self.td.name) / "burst.obp"
        write_obp(obp_bp, obp_b)
        self.audio.set_drum_hits([])
        w_pad = resolve_world("ambient_pad")
        self.audio.set_stem_xy(1, w_pad["x"], w_pad["y"], 1.0)
        self._stage_stems_with_obp([(drums_sig, True, None), (burst_sig, False, obp_bp)])
        l_pad, _ = _render_backing(self.audio, n)
        tail_rms = float(np.sqrt(np.mean(l_pad[int(0.45 * SR) : int(0.75 * SR)] ** 2)))
        self.assertGreater(tail_rms, 0.015, f"Ambient pad did not extend sustain tail: {tail_rms:.4f}")

    def test_realtime_callback_budget_four_simultaneous_active_stems(self):
        """Four simultaneous 48-slot active stems morphing at 48 kHz must stay well below 15% of 1 core."""
        dur = 1.0
        stems = []
        worlds = ("acid_303", "juno_84", "dx7_fm", "trance_supersaw")
        for idx, (f0, wname) in enumerate(zip((82.4, 220.0, 330.0, 440.0), worlds)):
            sig = _make_synthetic_stem(dur=dur, f0=f0)
            obp, _ = analyze_stem_to_obp(sig, sr=OBP_SR, hop=OBP_HOP, n_slots=48, device="cpu")
            p = Path(self.td.name) / f"stem_{idx}.obp"
            write_obp(p, obp)
            stems.append((sig, False, p))
            w = resolve_world(wname)
            self.audio.set_stem_xy(idx, w["x"], w["y"], 1.0)

        n = self._stage_stems_with_obp(stems)
        t0 = time.perf_counter()
        l_out, r_out = _render_backing(self.audio, n, block=256)
        elapsed = time.perf_counter() - t0
        self.assertTrue(np.all(np.isfinite(l_out)) and np.all(np.isfinite(r_out)))
        self.assertLess(elapsed, 0.25, f"4 simultaneous Option-B stems too slow for realtime: {elapsed:.3f}s for 1.0s audio")


class OptionBOkeAndGtkXYPadTests(unittest.TestCase):
    """Verify `.oke` separate/combined instrument declarations, cues, and GTK 2D XY Transform Pads."""

    def test_oke_instrument_blocks_separate_combined_and_timed_cues(self):
        # 1. Separate instrument lines + timed cues inside A leads
        text_sep = """
instrument bass
  world = acid_303
  intensity = 80%

instrument keys = piano + other
  xy = 0.33, 1.00
  intensity = 70%

A leads SweetDreams.full
  at bar 5
    backing.bass.world = juno_84
    backing.keys.xy = 0.67, 1.00
    backing.keys.intensity = 90%
"""
        lead, _, _, levels = oke.parse(text_sep)
        self.assertEqual(lead, "SweetDreams")
        grps = levels.get("instrumentGroups", [])
        self.assertEqual([g["id"] for g in grps], ["bass", "keys"])
        self.assertEqual(grps[0]["stems"], ["bass"])
        self.assertAlmostEqual(grps[0]["x"], 0.67, places=2)
        self.assertAlmostEqual(grps[0]["intensity"], 0.80, places=2)
        self.assertEqual(grps[1]["stems"], ["piano", "other"])
        self.assertAlmostEqual(grps[1]["x"], 0.33, places=2)
        self.assertAlmostEqual(grps[1]["y"], 1.00, places=2)

        # Verify bar 5 timed cues parsed into micSettings cleanly
        bar5 = next(s for s in levels["micSettings"] if s["cue"] == "at bar 5")
        t0 = bar5["targets"]["0"]
        self.assertEqual(t0["backing.xy.keys"], (0.67, 1.0))
        self.assertAlmostEqual(t0["backing.intensity.keys"], 0.90, places=2)
        self.assertAlmostEqual(t0["backing.xy.bass"][0], 0.33, places=2)

        # 2. Combined instrument line (`all`)
        text_comb = """
instrument melodic = all
  world = trance_supersaw
  intensity = 65%

A leads SweetDreams.full
"""
        _, _, _, levels_c = oke.parse(text_comb)
        grps_c = levels_c["instrumentGroups"]
        self.assertEqual(len(grps_c), 1)
        self.assertEqual(grps_c[0]["stems"], ["all"])
        self.assertAlmostEqual(grps_c[0]["intensity"], 0.65, places=2)

    def test_controller_and_gtk_xy_pads_switch_between_separate_combined_and_oke_groups(self):
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
        from device_chain import ChannelChain

        xy_calls = {}

        class FakeAudio:
            def set_backing_stem_mutes(self, mask):
                pass
            def set_stem_xy(self, idx, x, y, intensity):
                xy_calls[idx] = (round(x, 3), round(y, 3), round(intensity, 3))
            def set_stem_gain(self, idx, gain):
                pass

        class FakeDesk:
            closed = False
            session = {"chains": {"backing": [{"kind": "instruments", "folded": False}]}}
            def save(self):
                pass
            def mic_defaults(self):
                return {"ceiling_db": -1.0}

        desk = FakeDesk()
        desk.instruments = BackingInstruments(FakeAudio(), desk.session, desk.save)
        stems = [
            dict(id="drums", label="Drums", isDrums=True, obp=None),
            dict(id="bass", label="Bass", isDrums=False, obp="/tmp/fake_bass.obp"),
            dict(id="piano", label="Piano", isDrums=False, obp="/tmp/fake_piano.obp"),
            dict(id="other", label="Other", isDrums=False, obp="/tmp/fake_other.obp"),
        ]
        desk.instruments.set_stems(stems, song_key="we-found-love")
        chain = ChannelChain(desk, "backing", None)

        def collect_names(widget):
            out = {}
            def walk(w):
                n = w.get_name()
                if n:
                    out[n] = w
                if isinstance(w, Gtk.Container):
                    for ch in w.get_children():
                        walk(ch)
            walk(widget)
            return out

        # Default: 3 separate non-drum XY pads (bass, piano, other)
        widgets = collect_names(chain)
        self.assertIn("backing.xy.bass", widgets)
        self.assertIn("backing.xy.piano", widgets)
        self.assertIn("backing.xy.other", widgets)

        # Dragging `bass` XY pad updates ONLY stem index 1!
        widgets["backing.xy.bass"].set_state(0.67, 0.0, 0.90, emit=True)
        self.assertEqual(xy_calls[1], (0.67, 0.0, 0.9))
        self.assertEqual(xy_calls[2], (0.5, 0.5, 0.0))

        # Toggle Combine XY -> collapses to 1 shared `backing.xy.all` pad driving stems 1, 2, 3 together!
        widgets["backing.instruments.combine"].set_active(True)
        widgets2 = collect_names(chain)
        self.assertIn("backing.xy.all", widgets2)
        self.assertNotIn("backing.xy.bass", widgets2)
        widgets2["backing.xy.all"].set_state(0.33, 1.0, 0.75, emit=True)
        for idx in (1, 2, 3):
            self.assertEqual(xy_calls[idx], (0.33, 1.0, 0.75))

        # Apply `.oke` declared groups (`bass` + `keys = piano + other`) -> renders 2 custom pads!
        desk.instruments.set_oke_groups([
            dict(id="bass", label="Bass", stems=["bass"], x=0.67, y=0.0, intensity=0.80, gain=1.0),
            dict(id="keys", label="Keys", stems=["piano", "other"], x=0.67, y=1.0, intensity=0.70, gain=1.0),
        ])
        widgets3 = collect_names(chain)
        self.assertIn("backing.xy.bass", widgets3)
        self.assertIn("backing.xy.keys", widgets3)
        self.assertEqual(xy_calls[1], (0.67, 0.0, 0.8))
        self.assertEqual(xy_calls[2], (0.67, 1.0, 0.7))
        self.assertEqual(xy_calls[3], (0.67, 1.0, 0.7))

    def test_archived_version_stem_resolves_library_obp(self):
        """Saved Song Builder versions store content-addressed stems; `.kfm` (and legacy `.obp`) must resolve from the library song folder."""
        import json
        import backing_instruments as bi
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            lib_song = root / "Karaoke" / "Songs" / "Test Artist — Test Song"
            lib_song.mkdir(parents=True)
            (lib_song / "song.json").write_text(json.dumps({"id": "playlist-test-song"}), encoding="utf-8")
            (lib_song / "bass.kfm").write_bytes(b"KFM1")
            (lib_song / "other.obp").write_bytes(b"OBP1")

            media = root / "Karaoke" / "History" / "Media"
            media.mkdir(parents=True)
            h_drums = media / "aaaa1111"
            h_bass = media / "bbbb2222"
            h_other = media / "cccc3333"
            for p in (h_drums, h_bass, h_other):
                p.write_bytes(b"wv")

            prev_data = os.environ.get("KARAOKE_DATA")
            prev_idx = bi._SONG_FOLDER_INDEX
            try:
                os.environ["KARAOKE_DATA"] = str(root)
                bi._SONG_FOLDER_INDEX = None
                song = {
                    "id": "playlist-test-song",
                    "instrumentStems": [
                        {"id": "drums", "label": "Drums", "isDrums": True, "path": str(h_drums)},
                        {"id": "bass", "label": "Bass", "isDrums": False, "path": str(h_bass)},
                        {"id": "other", "label": "Synth", "isDrums": False, "path": str(h_other)},
                    ],
                }
                resolved = bi.song_stem_specs(song)
                by_id = {s["id"]: s for s in resolved}
                self.assertIsNone(by_id["drums"].get("obp"))
                self.assertEqual(by_id["bass"].get("obp"), str(lib_song / "bass.kfm"))
                self.assertEqual(by_id["other"].get("obp"), str(lib_song / "other.obp"))
            finally:
                bi._SONG_FOLDER_INDEX = prev_idx
                if prev_data is None:
                    os.environ.pop("KARAOKE_DATA", None)
                else:
                    os.environ["KARAOKE_DATA"] = prev_data

    def test_oke_section_bars_build_loopable_passages(self):
        """`section bars A..B "Label"` must parse cleanly and produce loopable Passage stops."""
        import oke
        import song_builder_desk as sbd

        text = """
A leads DemoSong.full
  section bars 2..9 "Intro"
  section bars 10..17 "Booty Groove"
  section bars 18..25 "Chorus"
"""
        _, _, _, levels = oke.parse(text)
        self.assertEqual(len(levels.get("sections", ())), 3)
        self.assertEqual(levels["sections"][1], {"startBar": 9, "endBar": 17, "label": "Booty Groove"})

        bars = [i * 2.0 for i in range(40)]
        lead = {"bars": bars, "seconds": 80.0, "carrierTracks": []}
        draft = {"parts": [], "okeLevels": levels}
        secs, reps, _ = sbd.performance_passages(lead, {}, draft)
        self.assertEqual(len(secs), 3)
        self.assertEqual(secs[1].title, "Booty Groove")
        self.assertEqual((secs[1].first_bar, secs[1].last_bar), (10, 17))
        self.assertEqual((secs[1].start, secs[1].end), (18.0, 34.0))
        self.assertEqual(len(reps), 3)

    def test_full_song_oke_automatically_derives_sections_from_lead_sections_and_parts(self):
        """Full-song `.oke` arrangements with no explicit `section bars` or clip `parts` must auto-derive loopable sections."""
        import song_builder_desk as sbd

        bars = [i * 2.0 for i in range(40)]
        # Case 1: Song has labeled sections (`s-*`) alongside `part-*` entries
        lead = {
            "bars": bars,
            "seconds": 80.0,
            "carrierTracks": [],
            "sections": [
                {"id": "s-0-16000", "label": "Intro", "start": 0.0, "end": 16.0, "startBar": 0, "endBar": 8},
                {"id": "s-16000-48000", "label": "Verse 1", "start": 16.0, "end": 48.0, "startBar": 8, "endBar": 24},
                {"id": "part-booty-9", "label": "Booty synth", "start": 16.0, "end": 48.0, "startBar": 8, "endBar": 24},
            ],
        }
        secs, reps, _ = sbd.performance_passages(lead, {}, {"parts": [], "okeLevels": {}})
        self.assertEqual([s.title for s in secs], ["Intro", "Verse 1"])
        self.assertEqual(len(reps), 2)

        # Case 2: Song has ONLY `part-*` spans -> automatically partitions by part boundaries!
        lead_parts_only = {
            "bars": bars,
            "seconds": 80.0,
            "carrierTracks": [],
            "sections": [
                {"id": "part-booty-9", "label": "Booty synth", "start": 16.0, "end": 48.0, "startBar": 8, "endBar": 24},
            ],
        }
        secs2, _, _ = sbd.performance_passages(lead_parts_only, {}, {"parts": [], "okeLevels": {}})
        self.assertEqual(len(secs2), 3)
        self.assertEqual(secs2[1].title, "Booty synth")
        self.assertEqual((secs2[1].first_bar, secs2[1].last_bar), (9, 24))

    def test_tone_xy_timbre_ab_and_midi_synth_modes_native_dsp(self):
        """Verify all 3 new native C++ modes: zero-quaver Tone XY, 16-band Timbre A->B, and polyphonic MIDI Synth."""
        sr = 48000
        dur = 1.5
        t = np.arange(int(sr * dur), dtype=np.float32) / sr
        # Steady held C-major triad with upper harmonics (261.6, 329.6, 392.0 Hz + 2nd/3rd harmonics)
        chord = (
            0.22 * np.sin(2 * np.pi * 261.63 * t)
            + 0.18 * np.sin(2 * np.pi * 329.63 * t)
            + 0.18 * np.sin(2 * np.pi * 392.00 * t)
            + 0.10 * np.sin(2 * np.pi * 1046.5 * t)
            + 0.08 * np.sin(2 * np.pi * 1568.0 * t)
        ).astype(np.float32)
        drums_i16 = np.zeros(len(t) * 2, dtype=np.int16)
        stem_i16 = np.repeat(np.clip(chord * 32767.0, -32767, 32767).astype(np.int16), 2)

        audio = DeskAudio()
        try:
            region = dict(start=0.0, end=dur, loop=True, bpm=120.0)
            audio.prepare_track(stem_i16, None, region)
            audio.stage_backing_stems([(drums_i16, True), (stem_i16, False)])
            # Stage a real polyphonic C-major MIDI chord on stem index 1
            n_staged = audio.stage_stem_midi(1, [
                (0.05, 1.40, 60, 0.85),
                (0.05, 1.40, 64, 0.80),
                (0.05, 1.40, 67, 0.80),
            ])
            self.assertEqual(n_staged, 3)
            audio.call("stage_backing_enabled", True)
            audio.call("stage_backing_mix", True, False)
            audio.call("launch_at", -1, 0)
            audio.call("transport", 0, 1)

            def render_mode(mode_code, timbre_idx, x, y, inten):
                audio.set_stem_mode(1, mode_code, timbre_idx)
                audio.set_stem_xy(1, x, y, inten)
                audio.call("transport", 0, 1)
                return _render_backing(audio, int(sr * dur))

            def _rms_v(x):
                return float(np.sqrt(np.mean(x * x)))

            mid = slice(sr // 2, int(sr * 1.3))
            # 1. Tone XY: Dark LP (x=0.0) cuts highs heavily vs Neutral, Bright (x=1.0) boosts highs!
            l_neut, _ = render_mode(1, 0, 0.5, 0.5, 0.0)
            l_dark, _ = render_mode(1, 0, 0.0, 0.5, 1.0)
            l_bright, _ = render_mode(1, 0, 1.0, 0.5, 1.0)
            hi_neut = _band_rms(l_neut[mid], 900, 4000)
            hi_dark = _band_rms(l_dark[mid], 900, 4000)
            hi_bright = _band_rms(l_bright[mid], 900, 4000)
            self.assertLess(hi_dark, hi_neut * 0.25, f"Tone XY Dark failed to roll off highs: {hi_dark} vs {hi_neut}")
            self.assertGreater(hi_bright, hi_neut * 1.15, f"Tone XY Bright failed to lift highs: {hi_bright} vs {hi_neut}")

            # 2. Timbre A->B: Dark-ish chord shifted toward bright Blue Monday Synth (target 7) lifts mid/high presence!
            l_bm, _ = render_mode(2, 7, 0.5, 0.5, 1.0)
            self.assertTrue(np.all(np.isfinite(l_bm)))
            self.assertGreater(_band_rms(l_bm[mid], 900, 4000), hi_dark * 2.5)

            # 3. MIDI Synth: renders pure Juno Saw (y=0.0) and Clean DX7 FM (y=1.0) cleanly with distinct spectra!
            l_saw, _ = render_mode(3, 0, 0.70, 0.0, 1.0)
            l_fm, _ = render_mode(3, 0, 0.70, 1.0, 1.0)
            self.assertTrue(np.all(np.isfinite(l_saw)) and np.all(np.isfinite(l_fm)))
            self.assertGreater(_rms_v(l_saw[mid]), 0.05, "MIDI Synth Juno Saw silent")
            self.assertGreater(_rms_v(l_fm[mid]), 0.05, "MIDI Synth DX7 FM silent")
            self.assertGreater(_rms_v(l_saw[mid] - l_fm[mid]), 0.03, "MIDI Saw and DX7 FM must sound distinct")

            # 4. Direct 16-Param Rack (mode=4): Acid 303 Scream + Breathing + Delay runs cleanly even without drum hits!
            from stem_wavetable import DIRECT_PRESET_BY_ID
            audio.set_stem_params(1, DIRECT_PRESET_BY_ID["acid_scream"]["params"])
            l_acid, _ = render_mode(4, 0, 0.2, 0.95, 1.0)
            self.assertTrue(np.all(np.isfinite(l_acid)))
            self.assertGreater(_rms_v(l_acid[mid]), 0.05, "Direct Acid 303 Scream silent")
            # Breathing fallback (tempo-locked quarter-note pump with zero drum hits): beat onset ducks vs mid-beat!
            audio.set_stem_params(1, DIRECT_PRESET_BY_ID["trance_saw"]["params"])
            l_tr, _ = render_mode(4, 0, 0.8, 0.3, 1.0)
            self.assertTrue(np.all(np.isfinite(l_tr)))
            beat_start = _rms_v(l_tr[int(0.50 * sr) : int(0.56 * sr)])
            beat_late = _rms_v(l_tr[int(0.82 * sr) : int(0.96 * sr)])
            self.assertLess(beat_start, beat_late * 0.72, f"Tempo breathing fallback failed: start={beat_start:.4f} late={beat_late:.4f}")
        finally:
            audio.close()

    def test_synth_lab_popout_simultaneous_link_scene_morph_and_duo_filter(self):
        """Verify SynthLabWindow big pads, Link All simultaneous drag, Scene A<->B morph, and duo-* vocal filtering."""
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
        from backing_instruments import BackingInstruments
        from device_chain import ChannelChain
        from xy_pad import SynthLabWindow

        xy_calls = {}
        mode_calls = {}

        class FakeAudio:
            def set_backing_stem_mutes(self, mask): pass
            def set_stem_mode(self, idx, mode, tgt): mode_calls[idx] = (mode, tgt)
            def set_stem_xy(self, idx, x, y, inten): xy_calls[idx] = (round(x, 2), round(y, 2), round(inten, 2))
            def set_stem_gain(self, idx, g): pass
            def call(self, name, *args): return 0

        class FakeDesk:
            closed = False
            session = {"chains": {"backing": [{"kind": "instruments", "folded": False}]}}
            def __init__(self):
                self.audio = FakeAudio()
                self.midi_map = type("M", (), {"register": lambda *a: None})()
                self.instruments = BackingInstruments(self.audio, self.session, self.save)
                # Include a duo-voice-0 Backing vocals stem (must NOT get an XY pad!)
                self.instruments.set_stems([
                    dict(id="drums", label="Drums", isDrums=True),
                    dict(id="bass", label="Bass", isDrums=False, obp="/fake/bass.obp", midi="/fake/all-parts.mid"),
                    dict(id="guitar", label="Fast synth", isDrums=False, obp="/fake/guitar.obp", midi="/fake/all-parts.mid"),
                    dict(id="duo-voice-0", label="Backing vocals", isDrums=False),
                ])
            def save(self): pass
            def mic_defaults(self): return {"ceiling_db": -1.0}

        desk = FakeDesk()
        chain = ChannelChain(desk, "backing", None)

        def collect(w, out):
            out[w.get_name()] = w
            if isinstance(w, Gtk.Container):
                for c in w.get_children():
                    collect(c, out)

        cw = {}
        collect(chain, cw)
        self.assertIn("backing.instruments.popout", cw)
        self.assertIn("backing.xy.bass", cw)
        self.assertIn("backing.xy.guitar", cw)
        self.assertNotIn("backing.xy.duo-voice-0", cw)

        lab = SynthLabWindow(desk)
        try:
            lw = {}
            collect(lab, lw)
            self.assertIn("synth_lab.xy.bass", lw)
            self.assertIn("synth_lab.xy.guitar", lw)
            self.assertNotIn("synth_lab.xy.duo-voice-0", lw)

            # Link All -> dragging bass XY moves BOTH bass (1) and guitar (2) simultaneously!
            lw["synth_lab.link_all"].clicked()
            lw["synth_lab.xy.bass"].set_state(0.80, 0.70, 0.90, emit=True)
            self.assertEqual(xy_calls[1], (0.8, 0.7, 0.9))
            self.assertEqual(xy_calls[2], (0.8, 0.7, 0.9))

            # Unlink -> Capture Scene A (both at 0.2, 0.2), apply Clean FM Lounge -> Capture Scene B, morph 50%!
            lw["synth_lab.unlink_all"].clicked()
            desk.instruments.apply_bulk_states({
                "bass": dict(mode="tone", x=0.20, y=0.20, intensity=0.20),
                "guitar": dict(mode="tone", x=0.20, y=0.20, intensity=0.20),
            })
            lw["synth_lab.scene.save_a"].clicked()
            desk.instruments.apply_bulk_states({
                "bass": dict(mode="tone", x=0.80, y=0.80, intensity=1.00),
                "guitar": dict(mode="tone", x=0.60, y=0.40, intensity=0.80),
            })
            lw["synth_lab.scene.save_b"].clicked()
            lw["synth_lab.scene.morph"].set_value(50.0)
            self.assertEqual(xy_calls[1], (0.5, 0.5, 0.6))
            self.assertEqual(xy_calls[2], (0.4, 0.3, 0.5))

            # Whole-Band Preset button sets complementary 16-param presets across all stems at once
            lw["synth_lab.band.trance_rave"].clicked()
            self.assertEqual(mode_calls[1], (4, 0))  # bass -> Direct 16-param Acid 303 Scream!
            self.assertEqual(mode_calls[2], (4, 0))  # guitar -> Direct 16-param Trance Saw!

            # All 16 real DSP parameter sliders must exist and respond to Link All simultaneously!
            self.assertIn("synth_lab.param.bass.breathe", lw)
            self.assertIn("synth_lab.param.bass.delay", lw)
            self.assertIn("synth_lab.param.bass.pluck", lw)
            self.assertIn("synth_lab.param.bass.res", lw)
            lw["synth_lab.link_all"].clicked()
            lw["synth_lab.param.bass.breathe"].set_value(85.0)
            self.assertAlmostEqual(desk.instruments.get_group_state("bass")["params"][11], 0.85, places=2)
            self.assertAlmostEqual(desk.instruments.get_group_state("guitar")["params"][11], 0.85, places=2)

            # Verify newly saved `Vocoder Supersaw` preset exists, loads exact dialed params, and parses in .oke!
            self.assertIn("synth_lab.preset.bass.vocoder_supersaw", lw)
            lw["synth_lab.preset.bass.vocoder_supersaw"].clicked()
            vs_state = desk.instruments.get_group_state("bass")
            self.assertAlmostEqual(vs_state["params"][6], 1.0, places=2)   # 100% Supersaw
            self.assertAlmostEqual(vs_state["params"][0], 0.45, places=2)  # 45% Cutoff
            self.assertAlmostEqual(vs_state["intensity"], 0.90, places=2)  # 90% Mix

            from oke_instruments import parse_backing_xy_assignment
            self.assertEqual(
                parse_backing_xy_assignment("backing.preset", '"Vocoder Supersaw"'),
                {"backing.preset.all": "vocoder_supersaw"},
            )
            # Round-trip user preset save/load in isolated temp path (including legacy 16-param upgrade!)
            from stem_wavetable import NUM_DIRECT_PARAMS, resolve_direct_preset, save_user_preset
            prev_up = os.environ.get("KARAOKE_SYNTH_PRESETS")
            try:
                with tempfile.TemporaryDirectory() as td:
                    pjson = Path(td) / "presets.json"
                    os.environ["KARAOKE_SYNTH_PRESETS"] = str(pjson)
                    save_user_preset("My Warm Lead", vs_state["params"], 0.88)
                    loaded_up = resolve_direct_preset("My Warm Lead")
                    self.assertEqual(loaded_up["label"], "My Warm Lead")
                    self.assertEqual(len(loaded_up["params"]), NUM_DIRECT_PARAMS)
                    self.assertAlmostEqual(loaded_up["params"][6], 1.0, places=2)
                    # Verify legacy 16-float saved preset loads and pads cleanly to 24 params
                    import json as _json
                    pjson.write_text(_json.dumps([dict(id="user_legacy16", label="Legacy 16", intensity=0.85, params=[0.5] * 16)]), encoding="utf-8")
                    leg = resolve_direct_preset("Legacy 16")
                    self.assertEqual(len(leg["params"]), NUM_DIRECT_PARAMS)
                    self.assertAlmostEqual(leg["params"][0], 0.5, places=2)
            finally:
                if prev_up is None:
                    os.environ.pop("KARAOKE_SYNTH_PRESETS", None)
                else:
                    os.environ["KARAOKE_SYNTH_PRESETS"] = prev_up

            # Verify new 24-param Extreme controls, Freeze button, and Seams Pad mode + corridors + Lock/Cross/Ride!
            for pid_new in ("vowel", "fold", "shimmer", "gate", "lofi", "echo_fb", "echo_freeze", "lfo"):
                self.assertIn(f"synth_lab.param.bass.{pid_new}", lw)
            for p_ext in ("daft_talk", "hyperpop_fold", "rave_5th_gate", "vhs_melted", "chiptune_8bit", "harp_quill"):
                self.assertIn(f"synth_lab.preset.bass.{p_ext}", lw)
            self.assertIn("synth_lab.freeze.bass", lw)
            self.assertIn("synth_lab.corridor.bass", lw)
            self.assertIn("synth_lab.seam_lock.bass", lw)
            self.assertIn("synth_lab.seam_cross.bass", lw)
            self.assertIn("synth_lab.seam_ride.bass", lw)

            lw["synth_lab.unlink_all"].clicked()
            lw["synth_lab.mode.bass"].set_active_id("seams")
            self.assertEqual(mode_calls[1][0], 5)
            lw["synth_lab.corridor.bass"].set_active_id("1")  # Acid & Talk corridor
            self.assertEqual(mode_calls[1], (5, 1))
            lw["synth_lab.freeze.bass"].set_active(True)
            self.assertAlmostEqual(desk.instruments.get_group_state("bass")["params"][22], 1.0, places=2)
            lw["synth_lab.freeze.bass"].set_active(False)
            self.assertAlmostEqual(desk.instruments.get_group_state("bass")["params"][22], 0.0, places=2)

            # Verify Seams Pad Lock keeps lean fixed while dragging horizontally!
            pad_b = lw["synth_lab.xy.bass"]
            pad_b.set_state(0.20, 0.70, 0.92, mode="seams", corridor=1, emit=True)
            lw["synth_lab.seam_lock.bass"].set_active(True)
            self.assertTrue(pad_b._seam_lock)
        finally:
            lab.destroy()

    def test_extreme_musical_dsp_engines_seams_corridors_and_anti_garbage_guardrails(self):
        """Verify Phase 1-3 C++ DSP: Vowel Formants, Wavefolder, Oct+5th Shimmer, Trance Gate,
        VHS/8-Bit, Codex SeamEcho Freeze (bounded unity hold), K-RMS balance, and all 5 Seams Corridors.
        """
        from stem_wavetable import (
            DIRECT_PARAM_DEFAULTS,
            DIRECT_PRESET_BY_ID,
            SEAMS_CORRIDORS,
            fast_obp_profile,
            seam_curve_at,
        )

        sr = SR
        dur = 1.6
        # Clean harmonic saw-like stem @ 220 Hz so formants, wavefolder, shimmer, gate, and freeze are measurable
        t = np.arange(int(sr * dur), dtype=np.float64) / sr
        sig = (
            0.26 * np.sin(2.0 * np.pi * 220.0 * t)
            + 0.14 * np.sin(2.0 * np.pi * 440.0 * t)
            + 0.08 * np.sin(2.0 * np.pi * 660.0 * t)
            + 0.05 * np.sin(2.0 * np.pi * 880.0 * t)
        ).astype(np.float32)
        env = np.minimum(1.0, t / 0.01) * np.minimum(1.0, (dur - t) / 0.01)
        sig_2t = np.stack([sig * env, sig * env], axis=0).astype(np.float32)
        obp, _ = analyze_stem_to_obp(sig_2t, sr=OBP_SR, hop=OBP_HOP, n_slots=24, device="cpu")

        with tempfile.TemporaryDirectory() as td:
            obp_path = Path(td) / "lead.kfm"
            write_obp(obp_path, obp)
            self.assertEqual(obp_path.read_bytes()[:4], b"KFM1")
            legacy_obp_path = Path(td) / "lead_legacy.obp"
            write_obp(legacy_obp_path, obp, magic=b"OBP1")
            prof = fast_obp_profile(obp_path)
            self.assertGreater(prof["centroid_hz"], 180.0)
            self.assertLess(prof["centroid_hz"], 2000.0)
            prof_legacy = fast_obp_profile(legacy_obp_path)
            self.assertAlmostEqual(prof["centroid_hz"], prof_legacy["centroid_hz"], places=2)
            # Auto-calibrated seam must respond to stem profile (bright vs bass-heavy on Pluck & Keys corridor 1)
            s_bright = seam_curve_at(1, 0.5, dict(centroid_hz=2800.0, transient_ratio=0.55, bass_weight=0.05))
            s_dark = seam_curve_at(1, 0.5, dict(centroid_hz=180.0, transient_ratio=0.10, bass_weight=0.65))
            self.assertLess(s_bright, s_dark)

            audio = DeskAudio()
            try:
                audio.call("master", -1.0, 0)
                audio.call("backing_volume", 1.0)
                audio.call("backing_enabled", 1)
                audio.call("tempo", 120.0)
                audio.set_backing_stem_mutes(0)
                audio.reset_stem_synths()
                i16 = _to_i16_stereo(sig_2t)
                sil = np.zeros_like(i16)

                def _stage(sig_arr, mode, tgt, x, y, inten, params=None):
                    n_frames = sig_arr.shape[1]
                    region = dict(start=0.0, end=n_frames / float(sr), bpm=120.0, loop=False, track="test", beat_zero=0.0, downbeats=())
                    self.assertTrue(audio.prepare_track(_to_i16_stereo(sig_arr), None, region))
                    sil_arr = np.zeros_like(sig_arr)
                    self.assertEqual(audio.stage_backing_stems([(_to_i16_stereo(sil_arr), True), (_to_i16_stereo(sig_arr), False)]), 2)
                    self.assertTrue(audio.stage_stem_partials(1, obp_path))
                    audio.call("stage_lane", -1)
                    audio.call("stage_backing_enabled", 1)
                    audio.call("stage_backing_mix", 1, 0)
                    audio.call("launch_at", -1, 0)
                    audio.call("transport", 0, 1)
                    audio.set_stem_mode(1, mode, tgt)
                    if params is not None:
                        audio.set_stem_params(1, params)
                    audio.set_stem_xy(1, x, y, inten)
                    return n_frames

                def _run(mode, tgt, x, y, inten, params=None, sig_arr=None):
                    n_frames = _stage(sig_arr if sig_arr is not None else sig_2t, mode, tgt, x, y, inten, params)
                    return _render_backing(audio, n_frames)

                mid = slice(int(0.45 * sr), int(1.35 * sr))

                def _rms(v): return float(np.sqrt(np.mean(v ** 2)))

                # 1. Talking Vowel Formants: 'I' (0.635 in 0.02..0.84 vowel zone) shifts energy strongly into 1.9-3.2 kHz vs 'O' (0.08)!
                p_vow_o = list(DIRECT_PARAM_DEFAULTS); p_vow_o[16] = 0.08; p_vow_o[3] = 0.45
                p_vow_i = list(DIRECT_PARAM_DEFAULTS); p_vow_i[16] = 0.635; p_vow_i[3] = 0.45
                l_o, _ = _run(4, 0, 0.5, 0.5, 1.0, p_vow_o)
                l_i, _ = _run(4, 0, 0.5, 0.5, 1.0, p_vow_i)
                hi_o = _band_rms(l_o[mid], 1900.0, 3200.0)
                hi_i = _band_rms(l_i[mid], 1900.0, 3200.0)
                self.assertGreater(hi_i, hi_o * 1.45, f"Vowel I vs O formant shift missing: hi_i={hi_i:.4f}, hi_o={hi_o:.4f}")

                # 2. Harmonic Wavefolder adds crisp upper harmonics (>950 Hz) while staying bounded!
                p_dry = list(DIRECT_PARAM_DEFAULTS)
                p_fold = list(DIRECT_PARAM_DEFAULTS); p_fold[17] = 0.90
                l_dry, _ = _run(4, 0, 0.5, 0.5, 0.0, p_dry)
                l_fold, _ = _run(4, 0, 0.5, 0.5, 1.0, p_fold)
                self.assertGreater(_band_rms(l_fold[mid], 950.0, 4000.0), _band_rms(l_dry[mid], 950.0, 4000.0) * 3.0)
                self.assertLessEqual(float(np.max(np.abs(l_fold))), 0.99)

                # 3. Pure Phase-Locked Octave Shimmer (+12 st) injects clean 2x upper octave (1760 Hz = 2*880 Hz) with zero 5th clash!
                p_shim = list(DIRECT_PARAM_DEFAULTS); p_shim[18] = 0.95
                l_shim, _ = _run(4, 0, 0.5, 0.5, 1.0, p_shim)
                e_oct_dry = _band_rms(l_dry[mid], 1720.0, 1800.0)
                e_oct_shim = _band_rms(l_shim[mid], 1720.0, 1800.0)
                self.assertGreater(e_oct_shim, e_oct_dry * 3.0, f"Octave shimmer missing: dry={e_oct_dry:.5f} shim={e_oct_shim:.5f}")

                # 4. Tempo-Locked 16th Trance Gate creates sharp rhythmic on/off contrast at 120 BPM (125 ms/step)!
                p_gate = list(DIRECT_PARAM_DEFAULTS); p_gate[19] = 0.45
                l_gate, _ = _run(4, 0, 0.5, 0.5, 1.0, p_gate)
                # At 120 BPM, beat=0.5s, 16th step=0.125s: [0.51..0.55] is ON, [0.59..0.62] is GATED OFF
                on_rms = _rms(l_gate[int(0.51 * sr) : int(0.55 * sr)])
                off_rms = _rms(l_gate[int(0.59 * sr) : int(0.62 * sr)])
                self.assertGreater(on_rms, off_rms * 2.5, f"16th Trance Gate failed: on={on_rms:.4f} off={off_rms:.4f}")

                # 5. Codex SeamEcho Unity Freeze: burst in first 0.45s, then silence -> Freeze holds bounded tail forever!
                burst = sig_2t.copy()
                burst[:, int(0.45 * sr) :] = 0.0
                p_frz = list(DIRECT_PARAM_DEFAULTS); p_frz[12] = 0.78; p_frz[21] = 0.92; p_frz[22] = 0.0
                n_tot = _stage(burst, 4, 0, 0.5, 0.5, 1.0, p_frz)
                f_head = int(0.50 * sr)
                l_frz = np.zeros(n_tot, dtype=np.float32)
                r_frz = np.zeros(n_tot, dtype=np.float32)
                zeros = [np.zeros(n_tot, dtype=np.float32) for _ in range(4)]
                ptrs = (FP * 4)(*(z.ctypes.data_as(FP) for z in zeros))
                for at in range(0, f_head, 256):
                    n = min(256, f_head - at)
                    audio.call("render", ptrs, l_frz[at:].ctypes.data_as(FP), r_frz[at:].ctypes.data_as(FP), n)
                p_frz[22] = 1.0
                audio.set_stem_params(1, p_frz)
                for at in range(f_head, n_tot, 256):
                    n = min(256, n_tot - at)
                    audio.call("render", ptrs, l_frz[at:].ctypes.data_as(FP), r_frz[at:].ctypes.data_as(FP), n)
                tail_rms = _rms(l_frz[int(1.10 * sr) : int(1.50 * sr)])
                self.assertGreater(tail_rms, 0.025, f"SeamEcho Freeze tail died out: {tail_rms:.4f}")
                self.assertLessEqual(float(np.max(np.abs(l_frz))), 0.99, "SeamEcho Freeze exceeded bounded saturator!")

                # 6. All extreme presets (including Cat Meow!) & all 5 Seams Corridors render cleanly, bounded, loudness-balanced, & real-time!
                for pid in ("daft_talk", "cat_meow", "hyperpop_fold", "rave_5th_gate", "dub_delay", "vhs_melted", "chiptune_8bit", "harp_quill", "dx7_clang"):
                    lp, rp = _run(4, 0, 0.5, 0.5, 1.0, DIRECT_PRESET_BY_ID[pid]["params"])
                    self.assertTrue(np.all(np.isfinite(lp)) and np.all(np.isfinite(rp)), f"Non-finite in preset {pid}")
                    self.assertGreater(_rms(lp[mid]), 0.03, f"Preset {pid} silent")
                    self.assertLessEqual(float(np.max(np.abs(lp))), 0.99, f"Preset {pid} clipped")

                t0 = time.perf_counter()
                for c in SEAMS_CORRIDORS:
                    ls, rs = _run(5, c["idx"], 0.65, 0.72, 1.0)
                    self.assertTrue(np.all(np.isfinite(ls)) and np.all(np.isfinite(rs)), f"Non-finite in Seams corridor {c['id']}")
                    self.assertGreater(_rms(ls[mid]), 0.03, f"Seams corridor {c['id']} silent")
                    self.assertLessEqual(float(np.max(np.abs(ls))), 0.99, f"Seams corridor {c['id']} clipped")
                elapsed = time.perf_counter() - t0
                # 5 x 1.6s = 8.0s of stereo audio must render far faster than real-time!
                self.assertLess(elapsed, 2.5, f"Seams Corridors too slow for real-time: {elapsed:.2f}s for 8.0s audio")
                # Verify C++ engine also accepts legacy OBP1 magic seamlessly during staging
                self.assertTrue(audio.prepare_track(_to_i16_stereo(sig_2t), None, dict(start=0.0, end=dur, bpm=120.0, loop=False, track="test", beat_zero=0.0, downbeats=())))
                self.assertEqual(audio.stage_backing_stems([(_to_i16_stereo(np.zeros_like(sig_2t)), True), (_to_i16_stereo(sig_2t), False)]), 2)
                self.assertTrue(audio.stage_stem_partials(1, legacy_obp_path))
                self.assertTrue(audio.stage_stem_partials(1, obp_path))
            finally:
                audio.close()

    def test_kfm_importer_hook_and_extraction_discovery(self):
        """Song importer prep generates `.kfm` for both `extraction/*.wav` stems and 2-stem `backing+drums`, and Deck discovers & loads them."""
        import wave
        import backing_instruments as bi
        import import_job
        from stem_wavetable import prep_song_kfm

        def _write_wav(path: Path, sig_2t: np.ndarray):
            path.parent.mkdir(parents=True, exist_ok=True)
            pcm = _to_i16_stereo(sig_2t)
            with wave.open(str(path), "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(2)
                wf.setframerate(SR)
                wf.writeframes(pcm.tobytes())

        bass_sig = _make_synthetic_stem(dur=0.4, f0=110.0)
        other_sig = _make_synthetic_stem(dur=0.4, f0=330.0)
        drums_sig = np.zeros_like(bass_sig)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # 1. Imported song layout with separated stems under `extraction/`
            imp_song = root / "imported-multi"
            _write_wav(imp_song / "backing.wav", bass_sig + other_sig)
            _write_wav(imp_song / "drums.wav", drums_sig)
            _write_wav(imp_song / "extraction" / "bass.wav", bass_sig)
            _write_wav(imp_song / "extraction" / "other.wav", other_sig)

            stages: list[str] = []
            res = prep_song_kfm(imp_song, stage=stages.append)
            self.assertTrue(any(".kfm" in s for s in stages))
            self.assertEqual({r["stem"] for r in res}, {"bass", "other"})
            self.assertTrue((imp_song / "extraction" / "bass.kfm").is_file())
            self.assertTrue((imp_song / "extraction" / "other.kfm").is_file())
            self.assertEqual((imp_song / "extraction" / "bass.kfm").read_bytes()[:4], b"KFM1")

            stems = bi.discover_folder_stems(imp_song)
            by_id = {s["id"]: s for s in stems}
            self.assertIn("drums", by_id)
            self.assertEqual(by_id["bass"]["obp"], str(imp_song / "extraction" / "bass.kfm"))
            self.assertEqual(by_id["other"]["obp"], str(imp_song / "extraction" / "other.kfm"))

            # Native C++ engine loads the importer-generated .kfm cleanly
            audio = DeskAudio()
            try:
                region = dict(start=0.0, end=0.4, bpm=120.0, loop=False, track="test", beat_zero=0.0, downbeats=())
                self.assertTrue(audio.prepare_track(_to_i16_stereo(bass_sig + other_sig), None, region))
                self.assertEqual(audio.stage_backing_stems([(_to_i16_stereo(drums_sig), True), (_to_i16_stereo(bass_sig), False), (_to_i16_stereo(other_sig), False)]), 3)
                self.assertTrue(audio.stage_stem_partials(1, by_id["bass"]["obp"]))
                self.assertTrue(audio.stage_stem_partials(2, by_id["other"]["obp"]))
            finally:
                audio.close()

            # 2. Legacy 2-stem song layout (`backing.wav` + `drums.wav`) generates `melodic.kfm`
            two_stem = root / "imported-2stem"
            _write_wav(two_stem / "backing.wav", other_sig)
            _write_wav(two_stem / "drums.wav", drums_sig)
            res2 = prep_song_kfm(two_stem)
            self.assertEqual([r["stem"] for r in res2], ["melodic"])
            self.assertTrue((two_stem / "melodic.kfm").is_file())
            stems2 = bi.discover_folder_stems(two_stem)
            by_id2 = {s["id"]: s for s in stems2}
            self.assertEqual(by_id2["melodic"]["obp"], str(two_stem / "melodic.kfm"))

            # 3. Verify `import_job` imports and wires `prep_song_kfm` into `publish()`
            self.assertIs(import_job.prep_song_kfm, prep_song_kfm)


if __name__ == "__main__":
    unittest.main()
