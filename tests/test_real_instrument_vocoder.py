"""Realistic native DSP, real-time budget, .oke grammar, and GTK desk tests for RealInstrumentVocoder."""
from __future__ import annotations

import time
import unittest

import numpy as np

from backing_instruments import BackingInstruments
from desk_audio import DeskAudio, F, FP
from performance_controls import REAL_VOCODER
import oke_sounds


SR = 48000
REAL_VOCODER_ID = -9


def _to_i16_stereo(left: np.ndarray, right: np.ndarray | None = None) -> np.ndarray:
    r = left if right is None else right
    st = np.column_stack((left, r))
    return np.ascontiguousarray(np.clip(st, -1.0, 1.0) * 32767.0, dtype=np.int16).reshape(-1)


def _band_rms(sig: np.ndarray, lo_hz: float, hi_hz: float, sr: int = SR) -> float:
    if len(sig) < 16:
        return 0.0
    win = np.hanning(len(sig))
    spec = np.fft.rfft(sig * win)
    freqs = np.fft.rfftfreq(len(sig), 1.0 / sr)
    mask = (freqs >= lo_hz) & (freqs <= hi_hz)
    if not mask.any():
        return 0.0
    norm = float(np.sum(win ** 2)) * len(sig)
    power = 2.0 * float(np.sum(np.abs(spec[mask]) ** 2)) / max(norm, 1e-12)
    return float(np.sqrt(max(0.0, power)))


def _rms(sig: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(sig, dtype=np.float64)))) if len(sig) else 0.0


def _render_with_mic(audio: DeskAudio, mic_inputs: list[np.ndarray], frames: int, block: int = 256):
    left = np.zeros(frames, dtype=np.float32)
    right = np.zeros(frames, dtype=np.float32)
    mics = [np.ascontiguousarray(m[:frames], dtype=np.float32) for m in mic_inputs]
    while len(mics) < 4:
        mics.append(np.zeros(frames, dtype=np.float32))
    for at in range(0, frames, block):
        n = min(block, frames - at)
        ptrs = (FP * 4)(*(m[at:].ctypes.data_as(FP) for m in mics))
        audio.call("render", ptrs, left[at:].ctypes.data_as(FP), right[at:].ctypes.data_as(FP), n)
    return left, right


def _synthetic_vowel_speech(n: int, sr: int = SR) -> np.ndarray:
    """Realistic harmonic vocal tract signal with F1=520 Hz, F2=1850 Hz, F3=2850 Hz."""
    t = np.arange(n, dtype=np.float64) / sr
    f0 = 165.0
    sig = np.zeros(n, dtype=np.float64)
    # Sum harmonics weighted by three Gaussian formant peaks
    for h in range(1, 28):
        freq = h * f0
        if freq > 4500.0:
            break
        w = (
            1.00 * np.exp(-0.5 * ((freq - 520.0) / 110.0) ** 2)
            + 0.75 * np.exp(-0.5 * ((freq - 1850.0) / 180.0) ** 2)
            + 0.50 * np.exp(-0.5 * ((freq - 2850.0) / 220.0) ** 2)
        )
        sig += w * np.sin(2.0 * np.pi * freq * t + 0.3 * h)
    sig /= max(np.max(np.abs(sig)), 1e-6)
    return (0.25 * sig).astype(np.float32)


class RealInstrumentVocoderNativeTests(unittest.TestCase):
    """Prove carrier conditioning, adaptive hold, consonant clarity, stem routing, and CPU budget."""

    def setUp(self):
        self.audio = DeskAudio()
        self.audio.call("master", -1.0, 0)
        self.audio.call("studio_mics", 1)
        # Mute backing bus output so left/right isolate the robot mic return cleanly
        self.audio.call("backing_volume", 0.0)
        self.audio.call("backing_enabled", 1)

    def tearDown(self):
        self.audio.close()

    def _configure_real_vocoder_lane(
        self,
        lane: int = 0,
        *,
        wet: float = 100.0,
        richness: float = 65.0,
        hold: float = 60.0,
        clarity: float = 65.0,
        attack: float = 4.0,
        release: float = 24.0,
        stems: int = 0,
    ):
        # 14 floats: 8 knobs + 6 compressor defaults (compressor off via flags=0)
        vals = (F * 14)(0, 0, 0, 0, 2, 30, 23, 57, -26, 3, 8, 100, 0, -66)
        self.audio.call("config", lane, REAL_VOCODER_ID, b"", 0, 0, vals)
        self.audio.call("live", lane, 1)
        self.audio.call("mic_volume", lane, 1.0)
        self.audio.call("mic_mute", lane, 0)
        self.audio.call("stereo_width", lane, 100.0)
        self.audio.call("real_vocoder", lane, wet, richness, hold, clarity, attack, release, stems)

    def _stage_track(self, bed_stereo: np.ndarray, stems: list[tuple[np.ndarray, bool]] | None = None, dur: float = 1.5):
        region = dict(start=0.0, end=dur, bpm=120.0, loop=False, track="test", beat_zero=0.0, downbeats=())
        self.assertTrue(self.audio.prepare_track(bed_stereo, None, region))
        if stems:
            self.assertEqual(self.audio.stage_backing_stems(stems), len(stems))
        self.audio.call("stage_lane", -1)
        self.audio.call("stage_backing_enabled", 1)
        self.audio.call("stage_backing_mix", 1, 0)
        self.audio.call("launch_at", -1, 0)
        self.audio.call("transport", 0, 1)

    def test_mellow_bass_carrier_gains_strong_f2_f3_formant_intelligibility_with_conditioning(self):
        dur = 1.2
        n = int(dur * SR)
        t = np.arange(n, dtype=np.float64) / SR
        # Pure mellow 150 Hz bass carrier (zero natural energy above 300 Hz!)
        bass = (0.35 * np.sin(2.0 * np.pi * 150.0 * t)).astype(np.float32)
        drums = (0.25 * np.sin(2.0 * np.pi * 5500.0 * t)).astype(np.float32)
        speech = _synthetic_vowel_speech(n)

        # 1. Naive raw-stem vocoding (richness=0, hold=0, clarity=0)
        self._stage_track(_to_i16_stereo(bass + drums), [(_to_i16_stereo(drums), True), (_to_i16_stereo(bass), False)], dur)
        self._configure_real_vocoder_lane(0, wet=100, richness=0, hold=0, clarity=0)
        l_naive, _ = _render_with_mic(self.audio, [speech], n)

        # 2. Conditioned Real-Instrument Vocoder (richness=75, hold=60, clarity=0 -> pure harmonic excitation!)
        self._stage_track(_to_i16_stereo(bass + drums), [(_to_i16_stereo(drums), True), (_to_i16_stereo(bass), False)], dur)
        self._configure_real_vocoder_lane(0, wet=100, richness=75, hold=60, clarity=0)
        l_cond, _ = _render_with_mic(self.audio, [speech], n)

        steady = slice(int(0.30 * SR), int(1.05 * SR))
        self.assertTrue(np.all(np.isfinite(l_cond)))
        f23_naive = _band_rms(l_naive[steady], 1200.0, 3600.0)
        f23_cond = _band_rms(l_cond[steady], 1200.0, 3600.0)
        body_cond = _band_rms(l_cond[steady], 100.0, 650.0)

        # Conditioning must dramatically boost F2/F3 vocal formants on a dark 150 Hz carrier (> +20 dB)
        # while keeping warm F1 vowel body (100–650 Hz) strong!
        self.assertGreater(f23_cond, f23_naive * 10.0)
        self.assertGreater(f23_cond, 0.010)
        self.assertGreater(body_cond, 0.012)

    def test_adaptive_carrier_hold_bridges_150ms_staccato_gaps(self):
        dur = 1.6
        n = int(dur * SR)
        t = np.arange(n, dtype=np.float64) / SR
        # Staccato synth chord: 150 ms ON, 150 ms SILENT, repeating
        chord = (
            0.16 * np.sin(2.0 * np.pi * 220.0 * t)
            + 0.14 * np.sin(2.0 * np.pi * 330.0 * t)
            + 0.12 * np.sin(2.0 * np.pi * 440.0 * t)
            + 0.10 * np.sin(2.0 * np.pi * 660.0 * t)
        ).astype(np.float32)
        gate = ((t % 0.30) < 0.15).astype(np.float32)
        staccato = chord * gate
        speech = _synthetic_vowel_speech(n)

        # Without adaptive hold (hold=0, clarity=0 so we measure pure carrier bridging)
        self._stage_track(_to_i16_stereo(staccato), None, dur)
        self._configure_real_vocoder_lane(0, wet=100, richness=65, hold=0, clarity=0)
        l_no_hold, _ = _render_with_mic(self.audio, [speech], n)

        # With adaptive hold (hold=75, clarity=0)
        self._stage_track(_to_i16_stereo(staccato), None, dur)
        self._configure_real_vocoder_lane(0, wet=100, richness=65, hold=75, clarity=0)
        l_hold, _ = _render_with_mic(self.audio, [speech], n)

        # Measure during the 3rd staccato hit (0.62–0.73s) and the 3rd silent gap (0.78–0.88s)
        hit = slice(int(0.62 * SR), int(0.73 * SR))
        gap = slice(int(0.78 * SR), int(0.88 * SR))
        ratio_no_hold = _rms(l_no_hold[gap]) / max(_rms(l_no_hold[hit]), 1e-6)
        ratio_hold = _rms(l_hold[gap]) / max(_rms(l_hold[hit]), 1e-6)

        self.assertTrue(np.all(np.isfinite(l_hold)))
        # Adaptive hold keeps the voice sustained cleanly inside the 150 ms silent gap!
        self.assertLess(ratio_no_hold, 0.25)
        self.assertGreater(ratio_hold, 0.45)
        self.assertGreater(ratio_hold, ratio_no_hold * 2.5)

    def test_unvoiced_consonant_burst_passes_with_high_snr(self):
        dur = 1.2
        n = int(dur * SR)
        t = np.arange(n, dtype=np.float64) / SR
        # Mellow low-mid real instrument carrier (220 Hz + 330 Hz)
        pad = (0.20 * np.sin(2.0 * np.pi * 220.0 * t) + 0.16 * np.sin(2.0 * np.pi * 330.0 * t)).astype(np.float32)

        # Speech signal: silent room -> crisp 's'/'t' consonant burst (4–8 kHz) at 0.50–0.65s -> silence
        rng = np.random.default_rng(42)
        speech = np.zeros(n, dtype=np.float32)
        b_lo, b_hi = int(0.50 * SR), int(0.65 * SR)
        burst_len = b_hi - b_lo
        white = rng.standard_normal(burst_len)
        # Band-limit burst to 3.8–7.8 kHz (realistic 's' / 'sh' sibilant)
        spec = np.fft.rfft(white)
        freqs = np.fft.rfftfreq(burst_len, 1.0 / SR)
        spec[(freqs < 3800.0) | (freqs > 7800.0)] = 0.0
        sibilant = np.fft.irfft(spec, n=burst_len)
        sibilant /= max(np.max(np.abs(sibilant)), 1e-6)
        speech[b_lo:b_hi] = (0.28 * sibilant * np.hanning(burst_len)).astype(np.float32)

        # Clarity OFF
        self._stage_track(_to_i16_stereo(pad), None, dur)
        self._configure_real_vocoder_lane(0, wet=100, richness=40, hold=50, clarity=0)
        l_off, _ = _render_with_mic(self.audio, [speech], n)

        # Clarity ON (70%)
        self._stage_track(_to_i16_stereo(pad), None, dur)
        self._configure_real_vocoder_lane(0, wet=100, richness=40, hold=50, clarity=70)
        l_on, _ = _render_with_mic(self.audio, [speech], n)

        quiet = slice(int(0.15 * SR), int(0.35 * SR))
        cons = slice(int(0.52 * SR), int(0.63 * SR))
        hf_quiet = _band_rms(l_on[quiet], 3500.0, 8500.0)
        hf_cons_on = _band_rms(l_on[cons], 3500.0, 8500.0)
        hf_cons_off = _band_rms(l_off[cons], 3500.0, 8500.0)

        snr_db = 20.0 * np.log10((hf_cons_on + 1e-9) / (hf_quiet + 1e-9))
        self.assertGreater(snr_db, 20.0)
        self.assertGreater(hf_cons_on, hf_cons_off * 2.5)
        self.assertGreater(hf_cons_on, 0.015)

    def test_per_stem_carrier_selection_works_even_when_backing_stem_is_muted(self):
        dur = 1.0
        n = int(dur * SR)
        t = np.arange(n, dtype=np.float64) / SR
        drums = (0.22 * np.sin(2.0 * np.pi * 4200.0 * t)).astype(np.float32)
        bass = (0.22 * np.sin(2.0 * np.pi * 110.0 * t)).astype(np.float32)
        piano = (0.24 * np.sin(2.0 * np.pi * 523.25 * t)).astype(np.float32)
        other = (0.22 * np.sin(2.0 * np.pi * 880.0 * t)).astype(np.float32)
        speech = _synthetic_vowel_speech(n)

        # Mute piano (bit 2) on the backing bus, yet select piano (bit 2) as the vocoder carrier!
        self.audio.set_backing_stem_mutes(1 << 2)
        self._stage_track(
            _to_i16_stereo(drums + bass + piano + other),
            [
                (_to_i16_stereo(drums), True),
                (_to_i16_stereo(bass), False),
                (_to_i16_stereo(piano), False),
                (_to_i16_stereo(other), False),
            ],
            dur,
        )
        self._configure_real_vocoder_lane(0, wet=100, richness=0, hold=0, clarity=0, stems=(1 << 2))
        l_piano, _ = _render_with_mic(self.audio, [speech], n)

        steady = slice(int(0.25 * SR), int(0.85 * SR))
        # Piano fundamental (523 Hz) is loud in vocoder output, while drums (4200 Hz) & other (880 Hz) are absent!
        self.assertGreater(_band_rms(l_piano[steady], 490.0, 560.0), 0.02)
        self.assertLess(_band_rms(l_piano[steady], 840.0, 920.0), 0.002)
        self.assertLess(_band_rms(l_piano[steady], 4000.0, 4400.0), 0.002)

    def test_four_mics_realtime_callback_budget_and_clickless_stability(self):
        dur = 2.0
        n = int(dur * SR)
        t = np.arange(n, dtype=np.float64) / SR
        drums = (0.18 * np.sin(2.0 * np.pi * 1800.0 * t)).astype(np.float32)
        synth_l = (0.18 * np.sin(2.0 * np.pi * 261.6 * t) + 0.14 * np.sin(2.0 * np.pi * 392.0 * t)).astype(np.float32)
        synth_r = (0.18 * np.sin(2.0 * np.pi * 261.6 * t + 0.7) + 0.14 * np.sin(2.0 * np.pi * 329.6 * t)).astype(np.float32)
        self._stage_track(
            _to_i16_stereo(drums + synth_l, drums + synth_r),
            [(_to_i16_stereo(drums), True), (_to_i16_stereo(synth_l, synth_r), False)],
            dur,
        )
        for lane in range(4):
            self._configure_real_vocoder_lane(lane, wet=100, richness=70, hold=65, clarity=65)

        speech = _synthetic_vowel_speech(n)
        mics = [speech, speech * 0.9, speech * 0.85, speech * 0.8]
        left = np.zeros(n, dtype=np.float32)
        right = np.zeros(n, dtype=np.float32)

        block = 256
        block_times_ms = []
        for at in range(0, n, block):
            sz = min(block, n - at)
            ptrs = (FP * 4)(*(m[at:].ctypes.data_as(FP) for m in mics))
            t0 = time.perf_counter()
            self.audio.call("render", ptrs, left[at:].ctypes.data_as(FP), right[at:].ctypes.data_as(FP), sz)
            block_times_ms.append((time.perf_counter() - t0) * 1000.0)

        budget_ms = (block / SR) * 1000.0  # 5.333 ms
        avg_ms = float(np.mean(block_times_ms))
        p99_ms = float(np.percentile(block_times_ms, 99))

        self.assertTrue(np.all(np.isfinite(left)) and np.all(np.isfinite(right)))
        self.assertLessEqual(float(np.max(np.abs(left))), 1.001)
        self.assertLessEqual(float(np.max(np.abs(right))), 1.001)
        # Preserve stereo spread from stereo real synth carrier
        self.assertGreater(_rms(left - right), 0.005)
        # 4 simultaneous real-instrument vocoders must stay comfortably below the 5.33 ms callback budget!
        self.assertLess(avg_ms, budget_ms * 0.50, f"avg={avg_ms:.3f}ms exceeds 50% of {budget_ms:.2f}ms budget")
        self.assertLess(p99_ms, budget_ms * 0.85, f"p99={p99_ms:.3f}ms too close to {budget_ms:.2f}ms budget")


class RealInstrumentVocoderOkeAndUITests(unittest.TestCase):
    """Verify .oke parsing and GTK Device Chain UI for Vocoder (Real Instrument)."""

    def test_oke_grammar_parses_real_vocoder_voice_and_settings(self):
        self.assertEqual(oke_sounds.assignment("voice", "real_vocoder"), {"voice": REAL_VOCODER_ID, "vocal_mode": "off"})
        self.assertEqual(oke_sounds.assignment("real_vocoder.wet", "85%"), {"realvoc_wet": 85.0})
        self.assertEqual(oke_sounds.assignment("real_vocoder.richness", "75%"), {"realvoc_richness": 75.0})
        self.assertEqual(oke_sounds.assignment("real_vocoder.hold", "60%"), {"realvoc_hold": 60.0})
        self.assertEqual(oke_sounds.assignment("real_vocoder.clarity", "70%"), {"realvoc_clarity": 70.0})
        self.assertEqual(oke_sounds.assignment("real_vocoder.attack", "4ms"), {"realvoc_attack": 4.0})
        self.assertEqual(oke_sounds.assignment("real_vocoder.release", "25ms"), {"realvoc_release": 25.0})
        self.assertEqual(oke_sounds.assignment("real_vocoder.stems", "melodic"), {"realvoc_stems": 0})
        self.assertEqual(oke_sounds.assignment("real_vocoder.stems", '"Piano", Other'), {"realvoc_stems": ("piano", "other")})
        self.assertEqual(oke_sounds.assignment("real_vocoder.stems", "6"), {"realvoc_stems": 6})

    def test_gtk_device_chain_renders_real_vocoder_knobs_and_stem_toggles(self):
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
        from dial import Dial
        from device_chain import ChannelChain

        applied = []
        xy_calls = {}

        class FakeAudio:
            def call(self, name, *args):
                applied.append((name, args))
                return 0

            def set_backing_stem_mutes(self, mask):
                pass

            def set_stem_xy(self, idx, x, y, intensity):
                xy_calls[idx] = (round(x, 2), round(y, 2), round(intensity, 2))

            def set_stem_gain(self, idx, gain):
                pass

        class FakeMidiMap:
            def register(self, widget):
                pass

        class FakeVocoder:
            def __init__(self):
                self.width = Dial("Width", 0, 100, 100, 100, "%")
                self.width.set_name("mic.1.stereo_width")

        class FakeMicEffects:
            def __init__(self):
                self.dials = {}
                for key, label, unit, lo, hi, rest, _ in REAL_VOCODER:
                    d = Dial(label, lo, hi, rest, rest, unit)
                    d.set_name(f"mic.1.{key}")
                    self.dials[key] = d

        class FakeDesk:
            closed = False
            force_midi = False
            session = {"chains": {"mic.1": [{"kind": "chant", "folded": True}, {"kind": "voice", "folded": False}]}}

            def __init__(self):
                self.audio = FakeAudio()
                self.midi_map = FakeMidiMap()
                self.strips = [{"voice": REAL_VOCODER_ID, "vocal_mode": "off", "realvoc_stems": 0}]
                self.mic_effects = [FakeMicEffects()]
                self.vocoder_panels = [FakeVocoder()]
                self.tal_panels = [None]
                self.note_panels = [type("N", (), {"song": None})()]
                self.plugin_panels = [type("P", (), {"name": "", "score": ""})()]
                self.lane_controls = [{}]
                self.instruments = BackingInstruments(self.audio, self.session, self.save)
                self.instruments.set_stems([
                    dict(id="drums", label="Drums", isDrums=True),
                    dict(id="bass", label="Bass", isDrums=False, obp="/fake/bass.obp"),
                    dict(id="piano", label="Piano", isDrums=False, obp="/fake/piano.obp"),
                    dict(id="other", label="Other", isDrums=False, obp="/fake/other.obp"),
                ])

            def save(self):
                pass

            def mic_defaults(self):
                return {"ceiling_db": -1.0}

            def set_real_vocoder_stems(self, lane, value):
                self.strips[lane]["realvoc_stems"] = int(value)
                self.audio.call("mic_setting", lane, b"realvoc_stems", float(value))

        desk = FakeDesk()
        chain = ChannelChain(desk, "mic.1", 0)

        def collect(w, out):
            out[w.get_name()] = w
            if isinstance(w, Gtk.Container):
                for c in w.get_children():
                    collect(c, out)

        widgets = {}
        collect(chain, widgets)
        # Stem toggles exist for melodic stems (Bass, Piano, Other) + Auto Melodic, excluding Drums
        self.assertIn("mic.1.realvoc.stems.auto", widgets)
        self.assertIn("mic.1.realvoc.stems.bass", widgets)
        self.assertIn("mic.1.realvoc.stems.piano", widgets)
        self.assertIn("mic.1.realvoc.stems.other", widgets)
        self.assertNotIn("mic.1.realvoc.stems.drums", widgets)

        # Toggle Piano stem ON -> sets bit 2 (mask = 4) and sends mic_setting!
        widgets["mic.1.realvoc.stems.piano"].set_active(True)
        self.assertEqual(desk.strips[0]["realvoc_stems"], 1 << 2)
        self.assertIn(("mic_setting", (0, b"realvoc_stems", 4.0)), applied)

        # Inline carrier XY pad must be present and dragging it must morph ONLY the selected Piano stem (index 2)!
        widgets2 = {}
        collect(chain, widgets2)
        self.assertIn("mic.1.realvoc.xy", widgets2)
        widgets2["mic.1.realvoc.xy"].set_state(0.67, 1.0, 0.85, emit=True)
        self.assertEqual(xy_calls[2], (0.67, 1.0, 0.85))
        self.assertEqual(xy_calls[1], (0.5, 0.5, 0.0))


if __name__ == "__main__":
    unittest.main()
