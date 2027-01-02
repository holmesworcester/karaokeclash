"""Realistic tests for cross-song Causal 808 sample carry and shipped Long Drive × Wonderwall 808."""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
import wave

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "linux-four"))

TMP_BASE = Path("/mnt/storage/holmes-tmp")
if TMP_BASE.is_dir():
    tempfile.tempdir = str(TMP_BASE)

import causal_808_carry as carry  # noqa: E402
import oke  # noqa: E402
import oke_graph  # noqa: E402


def _write_pcm24_mono(path: Path, samples: np.ndarray, sr: int = carry.SR) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    i32 = np.rint(np.clip(samples, -0.999, 0.999) * float(2**31 - 1)).astype("<i4")
    raw24 = i32.view(np.uint8).reshape(-1, 4)[:, 1:].tobytes()
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(3)
        wf.setframerate(sr)
        wf.writeframes(raw24)


def _write_pcm16_mono(path: Path, samples: np.ndarray, sr: int = carry.SR) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    i16 = np.rint(np.clip(samples, -0.999, 0.999) * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(i16.tobytes())


class TestCausal808Carry(unittest.TestCase):
    def test_harvest_live_take_and_guide_fallback(self):
        windows = {"youremy": (0.20, 0.55), "wall": (0.70, 1.05)}
        n = int(1.6 * carry.SR)
        t = np.arange(n, dtype=np.float32) / carry.SR

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_song = root / "Oasis — Wonderwall"
            takes = root / "Takes"
            live_dir = takes / "Oasis — Wonderwall" / "2026-06-01_21-00-00"

            # Guide signal uses 330 Hz; live singer take uses 660 Hz so we can prove which source was harvested
            guide_sig = (0.35 * np.sin(2 * np.pi * 330.0 * t)).astype(np.float32)
            live_sig = (0.40 * np.sin(2 * np.pi * 660.0 * t)).astype(np.float32)
            _write_pcm16_mono(src_song / "guide.wav", guide_sig)
            _write_pcm24_mono(live_dir / "Blue.wav", live_sig)
            (live_dir / "take.json").write_text(json.dumps({"position": 0.0}), encoding="utf-8")

            # 1. Live take present and audible -> harvests live take
            clips, src_label = carry.harvest_live_or_guide_slices(
                src_song, takes_root=takes, mic_name="Blue", slice_windows=windows,
            )
            self.assertTrue(src_label.startswith("live:"), f"Expected live source, got {src_label}")
            self.assertEqual(set(clips.keys()), set(windows.keys()))
            # Verify FFT peak of harvested clip is 660 Hz (from live take, not 330 Hz guide)
            spec = np.abs(np.fft.rfft(clips["youremy"]))
            freqs = np.fft.rfftfreq(len(clips["youremy"]), 1.0 / carry.SR)
            peak_hz = float(freqs[int(np.argmax(spec))])
            self.assertAlmostEqual(peak_hz, 660.0, delta=15.0)

            # 2. Silent live take -> automatically falls back to guide.wav (330 Hz)
            _write_pcm24_mono(live_dir / "Blue.wav", np.zeros(n, dtype=np.float32))
            clips_fb, src_fb = carry.harvest_live_or_guide_slices(
                src_song, takes_root=takes, mic_name="Blue", slice_windows=windows,
            )
            self.assertEqual(src_fb, "guide:guide.wav")
            spec_fb = np.abs(np.fft.rfft(clips_fb["youremy"]))
            freqs_fb = np.fft.rfftfreq(len(clips_fb["youremy"]), 1.0 / carry.SR)
            self.assertAlmostEqual(float(freqs_fb[int(np.argmax(spec_fb))]), 330.0, delta=15.0)

    def test_exact_gate_masks_and_hall_silence_breaks(self):
        dur_sec = 26.0  # covers Bars 1..13 (bar idx 0..12)
        n = int(dur_sec * carry.SR)
        t = np.arange(n, dtype=np.float32) / carry.SR
        # Mix 440 Hz + 3600 Hz tone so we can verify both gate silence AND beat-3 dark LPF
        tone = (0.35 * np.sin(2 * np.pi * 440.0 * t) + 0.35 * np.sin(2 * np.pi * 3600.0 * t)).astype(np.float32)

        gate, pan, dark = carry.build_exact_gate_masks(n)
        dry_gated = carry.apply_exact_gate_and_hall(tone, gate, pan, dark, wet_hall=0.0)
        self.assertEqual(dry_gated.shape, (n, 2))
        self.assertTrue(bool(np.all(np.isfinite(dry_gated))))

        def sl(bar_idx: int, dt0: float, dt1: float) -> np.ndarray:
            tb = carry.BAR0 + bar_idx * carry.BAR_SEC
            return dry_gated[int((tb + dt0) * carry.SR) : int((tb + dt1) * carry.SR)]

        # Bar 1 (idx 0): exact breaks must be dead silent (< -100 dB)
        for brk0, brk1 in ((0.350, 0.480), (0.660, 0.730), (0.910, 0.980), (1.300, 1.950)):
            pk = float(np.max(np.abs(sl(0, brk0, brk1))))
            self.assertLess(pk, 1e-5, f"Bar 1 break +{brk0:.3f}..+{brk1:.3f}s leaked peak={pk}")

        # Bar 1 (idx 0): open windows pass strong signal
        for op0, op1 in ((0.020, 0.300), (0.520, 0.610), (0.770, 0.860), (1.020, 1.230)):
            rms = float(np.sqrt(np.mean(sl(0, op0, op1) ** 2)))
            self.assertGreater(rms, 0.20, f"Bar 1 open window +{op0:.3f}..+{op1:.3f}s too quiet rms={rms}")

        # Beat-3 hollow dark LPF attenuates 3600 Hz on "wall" (+1.02..+1.23s) vs "you're my" (+0.02..+0.30s)
        def band_energy(sig_mono: np.ndarray, f_lo: float, f_hi: float) -> float:
            sp = np.abs(np.fft.rfft(sig_mono)) ** 2
            fr = np.fft.rfftfreq(len(sig_mono), 1.0 / carry.SR)
            return float(np.sum(sp[(fr >= f_lo) & (fr <= f_hi)])) / (float(np.sum(sp)) + 1e-12)

        hi_b1 = band_energy(sl(0, 0.020, 0.300)[:, 0], 3000.0, 4200.0)
        hi_wall = band_energy(sl(0, 1.020, 1.230)[:, 0], 3000.0, 4200.0)
        self.assertGreater(hi_b1, hi_wall * 3.0, f"Beat-3 hollow filter did not darken 3.6kHz ({hi_b1:.3f} vs {hi_wall:.3f})")

        # Bar 2 (idx 1): razor stabs panned R (+1.27..+1.34s) then L (+1.77..+1.84s)
        stab_r = sl(1, 1.270, 1.340)
        stab_l = sl(1, 1.770, 1.840)
        self.assertGreater(float(np.sqrt(np.mean(stab_r[:, 1] ** 2))), float(np.sqrt(np.mean(stab_r[:, 0] ** 2))) * 2.0)
        self.assertGreater(float(np.sqrt(np.mean(stab_l[:, 0] ** 2))), float(np.sqrt(np.mean(stab_l[:, 1] ** 2))) * 2.0)

        # Bar 4 (idx 3) has triple-16th pickup; Bar 12 (idx 11) does NOT
        for p0, p1 in ((1.520, 1.560), (1.645, 1.685), (1.770, 1.810)):
            self.assertGreater(float(np.sqrt(np.mean(sl(3, p0, p1) ** 2))), 0.20)
            self.assertLess(float(np.max(np.abs(sl(11, p0, p1)))), 1e-5)

        # Post-gate 3.2 s hall adds finite audible atmosphere into breaks without NaNs
        wet_hall = carry.apply_exact_gate_and_hall(tone, gate, pan, dark, wet_hall=0.25)
        self.assertTrue(bool(np.all(np.isfinite(wet_hall))))
        tail_brk = wet_hall[int((carry.BAR0 + 1.35) * carry.SR) : int((carry.BAR0 + 1.85) * carry.SR)]
        self.assertGreater(float(np.sqrt(np.mean(tail_brk ** 2))), 0.005)

    def test_strip_intro_vocal_bleed_reduces_correlation_and_preserves_tail(self):
        dur_sec = 36.0
        n = int(dur_sec * carry.SR)
        rng = np.random.default_rng(7)
        t = np.arange(n, dtype=np.float32) / carry.SR

        # Pad = warm low/high chord (147 Hz + 220 Hz); bleed = mid-range vocal chop (880 Hz + 1400 Hz bursts)
        pad_m = 0.22 * np.sin(2 * np.pi * 147.0 * t) + 0.14 * np.sin(2 * np.pi * 220.0 * t)
        env = ((np.sin(2 * np.pi * 1.0 * t) > 0.2).astype(np.float32))
        bleed_m = env * (0.25 * np.sin(2 * np.pi * 880.0 * t) + 0.18 * np.sin(2 * np.pi * 1400.0 * t))
        pad = np.stack([pad_m, pad_m * 0.95], axis=1).astype(np.float32)
        orig_guide = np.stack([bleed_m, bleed_m], axis=1).astype(np.float32)
        backing = (pad + 0.45 * orig_guide + 0.005 * rng.standard_normal((n, 2)).astype(np.float32)).astype(np.float32)

        n30 = int(30.0 * carry.SR)
        r_before = float(np.corrcoef(backing[:n30, 0], orig_guide[:n30, 0])[0, 1])
        cleaned = carry.strip_intro_vocal_bleed(backing, orig_guide, stop_sec=32.16)
        r_after = float(np.corrcoef(cleaned[:n30, 0], orig_guide[:n30, 0])[0, 1])

        self.assertGreater(r_before, 0.30)
        self.assertLess(abs(r_after), 0.05, f"Expected bleed correlation near 0, got r_before={r_before:.3f} -> r_after={r_after:.3f}")
        # Tail after stop_sec (Bars 17+) must be bit-identical to original backing!
        i_tail = int(32.20 * carry.SR)
        np.testing.assert_array_equal(cleaned[i_tail:], backing[i_tail:])

    def test_filter_intro_rows_removes_only_intro_rap_placeholders(self):
        script_p = ROOT / "scripts" / "build-long-drive-wonderwall-808"
        loader = importlib.machinery.SourceFileLoader("bldww808_test", str(script_p))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)

        rows = [
            [["Beat", "the", "pussy", "up"], [[200, 400], [400, 600], [600, 900], [900, 1200]]],
            [["Catch", "me", "ridin'", "dirty"], [[4200, 4500], [4500, 4700], [4700, 5000], [5000, 5400]]],
            [["You're", "my", "mom"], [[11800, 12200], [12200, 12500], [12500, 13400]]],
            [["Everybody", "walk", "the", "dinosaur"], [[24100, 24500], [24500, 24800], [24800, 25000], [25000, 25500]]],
            [["You're", "my", "mom"], [[32500, 32900], [32900, 33300], [33300, 34200]]],
            [["Catch", "me", "ridin'", "dirty"], [[40000, 40400], [40400, 40700], [40700, 41000], [41000, 41500]]],
        ]
        filtered = mod.filter_intro_rows(rows)
        texts = [" ".join(r[0]) for r in filtered]
        self.assertEqual(texts, ["You're my mom", "You're my mom", "Catch me ridin' dirty"])

    def test_render_long_drive_carry_stem_headless_fallback(self):
        t = np.arange(int(0.6 * carry.SR), dtype=np.float32) / carry.SR
        vox = (0.3 * np.sin(2 * np.pi * 440.0 * t)).astype(np.float32)
        clips = {k: vox.copy() for k in carry.WONDERWALL_SLICE_WINDOWS}
        with tempfile.TemporaryDirectory() as td:
            stem, meta = carry.render_long_drive_carry_stem(
                clips,
                ld4_song_dir=Path(td),
                repo_root=ROOT,
                work_dir=Path(td) / "work",
                n_samples=int(10.0 * carry.SR),
                use_antares=False,
            )
        self.assertEqual(stem.shape, (int(10.0 * carry.SR), 2))
        self.assertFalse(meta["use_antares"])
        self.assertTrue(bool(np.all(np.isfinite(stem))))
        self.assertGreater(float(np.sqrt(np.mean(stem[: int(8.0 * carry.SR)] ** 2))), 0.03)


@unittest.skipUnless(
    oke_graph.DEFAULT_LIBRARY.is_dir() and (oke_graph.DEFAULT_LIBRARY / "Songs").is_dir(),
    "Local Karaoke library not installed",
)
class TestShippedLongDriveWonderwall808(unittest.TestCase):
    def test_packaged_song_and_arrangement_are_installed_and_valid(self):
        song_dir = oke_graph.DEFAULT_LIBRARY / "Songs" / "Skrillex — With You, Friends (Long Drive) · Wonderwall 808"
        self.assertTrue(song_dir.is_dir(), f"Missing packaged song dir: {song_dir}")
        for fname in ("song.json", "analysis.json", "backing.wv", "other.wv", "guide.wv", "guide.guide", "score.mid"):
            fpath = song_dir / fname
            self.assertTrue(fpath.is_file(), f"Missing {fpath}")
            self.assertGreater(fpath.stat().st_size, 0, f"Empty {fpath}")

        sjson = json.loads((song_dir / "song.json").read_text(encoding="utf-8"))
        self.assertEqual(sjson["id"], "playlist-skrillex-long-drive-wonderwall-808")

        ana = json.loads((song_dir / "analysis.json").read_text(encoding="utf-8"))
        self.assertEqual(ana["carrySamples"]["preset"], "eg3-skrillex-A4")
        # Intro percussive rap placeholders must be gone from Bars 1-16 (<32.15s)
        for row in ana.get("rows", []):
            t0 = row[1][0][0] / 1000.0 if row[1] else 0.0
            txt = " ".join(row[0]).lower()
            if t0 < 32.15:
                for bad in ("pussy", "ridin' dirty", "walk the dinosaur"):
                    self.assertNotIn(bad, txt, f"Unexpected intro rap placeholder at {t0:.2f}s: {txt!r}")

        # Backing & other stems decode cleanly and contain audible finite audio
        for stem in ("backing.wv", "other.wv"):
            arr = carry.load_audio_f32(song_dir / stem, dur=36.0, channels=2)
            self.assertTrue(bool(np.all(np.isfinite(arr))))
            self.assertGreater(float(np.sqrt(np.mean(arr ** 2))), 0.02)

        # Arrangements parse cleanly with oke.parse() and point to the new song ID
        repo_arr = ROOT / "examples" / "library" / "long-drive-wonderwall-808.oke"
        live_arr = oke_graph.DEFAULT_LIBRARY / "Arrangements" / "Long Drive — Wonderwall 808.oke"
        cm_repo_arr = ROOT / "examples" / "continuous-mix" / "09b-long-drive-wonderwall-808.oke"
        cm_live_arr = oke_graph.DEFAULT_LIBRARY / "Arrangements" / "Continuous Mix" / "09b-long-drive-wonderwall-808.oke"
        for p in (repo_arr, live_arr, cm_repo_arr, cm_live_arr):
            self.assertTrue(p.is_file(), f"Missing arrangement: {p}")
            text = p.read_text(encoding="utf-8")
            oke.parse(text)
            self.assertIn("playlist-skrillex-long-drive-wonderwall-808.full", text)

        # Continuous Mix wires wonderwall -> long_drive -> two_weeks cleanly on mainline_classic
        for gpath in (
            ROOT / "examples" / "continuous-mix" / "continuous-mix.graph.oke",
            oke_graph.DEFAULT_LIBRARY / "Arrangements" / "Continuous Mix" / "continuous-mix.graph.oke",
        ):
            graph = oke_graph.load_graph(gpath)
            report = oke_graph.audit_graph(graph, oke_graph.LibraryIndex(oke_graph.DEFAULT_LIBRARY))
            self.assertTrue(report.ok, [d.to_dict() for d in report.errors])
            self.assertIn("long_drive", report.nodes)
            self.assertTrue(report.nodes["long_drive"].library_matched)
            path = oke_graph.resolve_path(report, variation="mainline_classic")
            ids = [s.node_id for s in path.steps]
            idx_ww = ids.index("wonderwall")
            self.assertEqual(ids[idx_ww : idx_ww + 3], ["wonderwall", "long_drive", "two_weeks"])


if __name__ == "__main__":
    unittest.main()
