"""Realistic unit & end-to-end tests for Differentiable Super-Synth + Classical Hit Snapper."""
from __future__ import annotations

import math
import os
import sys
import unittest

_EXTRA_SP = "/mnt/storage/holmes-karaoke/private/voice-transform/env/lib/python3.12/site-packages"
if os.path.isdir(_EXTRA_SP) and _EXTRA_SP not in sys.path:
    sys.path.append(_EXTRA_SP)

import numpy as np
import torch

from hit_snap import VerifiedNote, verify_and_snap_track
from loss import WeightedMultiResSTFTLoss
from super_synth import (
    DifferentiableSuperSynth,
    pack_notes_to_voices,
    polyblep_pulse,
    polyblep_saw,
)


class TestSynthMatch(unittest.TestCase):
    def test_polyblep_pulse_width_gradient_and_bounds(self):
        sr = 24000
        t = torch.arange(sr // 4, dtype=torch.float32) / sr
        freq = torch.full_like(t, 220.0)
        phase = 2.0 * math.pi * freq * t
        dt = freq / sr
        pw = torch.tensor(0.25, requires_grad=True)
        sig = polyblep_pulse(phase, dt, pw)
        self.assertTrue(torch.isfinite(sig).all())
        self.assertLessEqual(float(sig.detach().abs().max()), 1.05)
        loss = (sig ** 2).mean()
        loss.backward()
        self.assertIsNotNone(pw.grad)
        self.assertGreater(abs(float(pw.grad)), 1e-4)

    def test_ladder_filter_creates_resonant_peak_and_attenuates_highs(self):
        sr = 24000
        n_samples = sr  # 1s white noise
        syn = DifferentiableSuperSynth("test", sr, n_samples, n_beats=4, n_notes=1)
        gen = torch.Generator().manual_seed(42)
        noise = torch.randn(2, n_samples, generator=gen) * 0.2
        lp = torch.full((4,), 1000.0)
        hp = torch.full((4,), 30.0)
        res_hi = torch.full((4,), 3.2)   # strong ladder resonance
        res_lo = torch.full((4,), 0.0)   # flat 4-pole LP
        y_hi = syn._apply_filter_bank(noise, lp, hp, res_hi)[0].detach().numpy()
        y_lo = syn._apply_filter_bank(noise, lp, hp, res_lo)[0].detach().numpy()

        spec_hi = np.abs(np.fft.rfft(y_hi))
        spec_lo = np.abs(np.fft.rfft(y_lo))
        freqs = np.fft.rfftfreq(len(y_hi), d=1.0 / sr)
        band_peak = (freqs >= 850) & (freqs <= 1150)
        band_stop = (freqs >= 4000) & (freqs <= 8000)
        # Resonant peak around 1 kHz must be strongly boosted relative to non-resonant
        self.assertGreater(float(np.mean(spec_hi[band_peak])), 2.0 * float(np.mean(spec_lo[band_peak])))
        # 24 dB/oct rolloff above 4 kHz must strongly attenuate noise
        self.assertLess(float(np.mean(spec_lo[band_stop])), 0.05 * float(np.mean(spec_lo[band_peak])))

    def test_classical_harmonic_snap_fixes_shift_and_drops_ghosts(self):
        sr = 24000
        dur_s = 3.0
        n_samples = int(sr * dur_s)
        t = np.arange(n_samples, dtype=np.float64) / sr
        audio = np.zeros(n_samples, dtype=np.float64)

        # Render 4 crisp real plucked notes at exact times [0.30, 0.80, 1.30, 1.80]
        true_times = [0.30, 0.80, 1.30, 1.80]
        pitches = [48, 55, 60, 55]
        for st, p in zip(true_times, pitches):
            f0 = 440.0 * (2.0 ** ((p - 69) / 12.0))
            mask = (t >= st) & (t < st + 0.35)
            age = t[mask] - st
            env = np.minimum(1.0, age / 0.004) * np.exp(-age / 0.12)
            audio[mask] += env * (np.sin(2 * np.pi * f0 * age) + 0.5 * np.sin(4 * np.pi * f0 * age))

        stereo = np.stack([audio, audio], axis=1).astype(np.float32)

        # Feed Dettato-like shifted notes (+18 ms late) + 1 duplicate flam + 1 ghost note at 2.40s
        noisy_midi = [
            (0.318, 0.55, 48, 0.8),
            (0.330, 0.55, 48, 0.5),  # duplicate flam within 55ms
            (0.818, 1.05, 55, 0.8),
            (1.318, 1.55, 60, 0.8),
            (1.818, 2.05, 55, 0.8),
            (2.400, 2.65, 64, 0.7),  # pure ghost note (silence in audio)
        ]
        verified, stats = verify_and_snap_track(noisy_midi, stereo, sr, track_name="bass")
        self.assertEqual(stats.attack_class, "fast")
        self.assertEqual(stats.dropped_ghosts, 1)
        self.assertEqual(len(verified), 4)
        for v, t_true in zip(verified, true_times):
            self.assertLess(abs(v.start - t_true), 0.005, f"Snapped {v.start:.4f} vs true {t_true:.4f}")

    def test_end_to_end_recovers_filter_cutoff_build_sweep(self):
        """Ground-truth recovery test: synth with an 8-beat LP cutoff build sweep (300 Hz -> 4800 Hz)."""
        sr = 16000
        dur_s = 4.0
        n_samples = int(sr * dur_s)
        n_beats = 8

        # 16th/8th-note synth arp across 4 seconds
        notes = []
        arp = [48, 55, 60, 63, 48, 55, 60, 67]
        for i in range(16):
            st = i * 0.24 + 0.05
            notes.append(VerifiedNote(st, st + 0.18, arp[i % len(arp)], 0.85, st, 0.0, 1.0, 5.0))
        vp = pack_notes_to_voices(notes, n_samples, sr, max_voices=4)

        # Create ground-truth synth with a strong upward LP filter cutoff sweep!
        gt = DifferentiableSuperSynth("gt", sr, n_samples, n_beats=n_beats, n_notes=vp.n_notes, archetype="supersaw")
        with torch.no_grad():
            gt.base_lp_log.fill_(math.log(900.0))
            gt.curve_lp_oct.copy_(torch.linspace(-1.6, 2.2, n_beats))  # ~300 Hz -> ~4100 Hz sweep!
            gt.base_res_raw.fill_(0.2)
            gt.base_gain_log.fill_(math.log(0.35))
            target = gt(vp, enable_curves=True).detach()

        # Now fit a fresh synth from flat initialization (0 curve)
        pred = DifferentiableSuperSynth("pred", sr, n_samples, n_beats=n_beats, n_notes=vp.n_notes, archetype="juno_pad")
        criterion = WeightedMultiResSTFTLoss(fft_sizes=(256, 512, 1024))
        opt = torch.optim.Adam(pred.parameters(), lr=0.06)

        init_loss = float(criterion(pred(vp, enable_curves=True), target).item())
        for step in range(70):
            opt.zero_grad()
            y = pred(vp, enable_curves=(step >= 18))
            loss = criterion(y, target) + pred.regularization_loss(enable_curves=(step >= 18))
            loss.backward()
            torch.nn.utils.clip_grad_norm_(pred.parameters(), 2.5)
            opt.step()

        final_loss = float(criterion(pred(vp, enable_curves=True), target).item())
        self.assertLess(final_loss, init_loss * 0.55, f"Loss did not converge enough: {init_loss:.3f} -> {final_loss:.3f}")

        # Verify the optimizer actually discovered the upward LP cutoff build sweep!
        gt_lp = gt.export_patch(list(range(n_beats)))["curves"]["lp_cutoff_hz"]
        pr_lp = pred.export_patch(list(range(n_beats)))["curves"]["lp_cutoff_hz"]
        corr = float(np.corrcoef(np.log2(gt_lp), np.log2(pr_lp))[0, 1])
        self.assertGreater(corr, 0.90, f"Failed to recover LP sweep: corr={corr:.3f}, gt={gt_lp}, pred={pr_lp}")
        self.assertGreater(pr_lp[-1], pr_lp[0] * 3.0, f"Sweep range too small: {pr_lp[0]} -> {pr_lp[-1]}")

    def test_patch_json_roundtrip_and_remix_presets(self):
        from render_remixes import apply_remix_preset, synth_from_patch_dict

        sr = 16000
        n_samples = sr * 2
        n_beats = 4
        notes = [VerifiedNote(0.1 + i * 0.4, 0.35 + i * 0.4, 52 + i * 2, 0.8, 0.1 + i * 0.4, 0, 1.0, 6.0) for i in range(4)]
        vp = pack_notes_to_voices(notes, n_samples, sr, max_voices=2)
        orig = DifferentiableSuperSynth("lead", sr, n_samples, n_beats, vp.n_notes, archetype="supersaw")
        with torch.no_grad():
            orig.curve_lp_oct.copy_(torch.tensor([-1.0, -0.3, 0.5, 1.2]))
            y_orig = orig(vp, enable_curves=True)
            patch = orig.export_patch([0.0, 0.5, 1.0, 1.5])

        rebuilt = synth_from_patch_dict(patch, sr, n_samples, vp.n_notes)
        with torch.no_grad():
            y_reb = rebuilt(vp, enable_curves=True)
        # Round-trip must match original waveform closely
        rel_err = float((y_orig - y_reb).abs().mean() / (y_orig.abs().mean() + 1e-6))
        self.assertLess(rel_err, 0.08, f"Patch JSON round-trip drift too high: {rel_err:.4f}")

        # Every creative remix preset must produce finite, distinct audio
        for preset in ("dx7_fm", "acid_303", "juno_84", "mega_build", "heavy_pump"):
            s = synth_from_patch_dict(patch, sr, n_samples, vp.n_notes)
            apply_remix_preset(s, preset)
            with torch.no_grad():
                y_r = s(vp, enable_curves=True)
            self.assertTrue(torch.isfinite(y_r).all(), f"Non-finite audio for {preset}")
            self.assertGreater(float(y_r.abs().mean()), 1e-4, f"Silent audio for {preset}")
            self.assertGreater(float((y_r - y_orig).abs().mean()), 1e-3, f"Preset {preset} had no effect")

    def test_vocal_bleed_gate_drops_vocal_melody_keeps_real_synth(self):
        sr = 24000
        dur_s = 5.0
        n_samples = int(sr * dur_s)
        t = np.arange(n_samples, dtype=np.float64) / sr

        # Vocal enters at t=2.0s singing pitches [72, 74, 76, 77]
        vocal = np.zeros(n_samples, dtype=np.float64)
        vox_notes = [(2.2, 2.7, 72, 0.8), (2.9, 3.4, 74, 0.8), (3.6, 4.1, 76, 0.8), (4.2, 4.7, 77, 0.8)]
        for st, en, p, _ in vox_notes:
            f0 = 440.0 * (2.0 ** ((p - 69) / 12.0))
            m = (t >= st) & (t < en)
            age = t[m] - st
            env = np.minimum(1.0, age / 0.03) * np.exp(-age / 0.35)
            vocal[m] += 0.45 * env * (np.sin(2 * np.pi * f0 * age) + 0.4 * np.sin(4 * np.pi * f0 * age))

        # Real synth plays low/mid chords across BOTH vocal-less (0-2s) and vocal (2-5s) spans
        synth_sig = np.zeros(n_samples, dtype=np.float64)
        real_notes = [
            (0.2, 0.6, 48, 0.85), (0.8, 1.2, 52, 0.85), (1.4, 1.8, 55, 0.85),
            (2.1, 2.5, 48, 0.85), (2.8, 3.2, 52, 0.85), (3.5, 3.9, 55, 0.85),
        ]
        for st, en, p, _ in real_notes:
            f0 = 440.0 * (2.0 ** ((p - 69) / 12.0))
            m = (t >= st) & (t < en)
            age = t[m] - st
            env = np.minimum(1.0, age / 0.005) * np.exp(-age / 0.14)
            synth_sig[m] += 0.35 * env * (np.sin(2 * np.pi * f0 * age) + 0.5 * np.sin(4 * np.pi * f0 * age))

        # Backing has real synth + 22% attenuated vocal bleed!
        melodic = synth_sig + 0.22 * vocal
        mel_stereo = np.stack([melodic, melodic], axis=1).astype(np.float32)
        vox_stereo = np.stack([vocal, vocal], axis=1).astype(np.float32)

        # Case 1: Mixed MIDI track containing both real synth notes and vocal-bleed notes
        mixed_midi = sorted(real_notes + vox_notes, key=lambda x: x[0])
        kept, stats = verify_and_snap_track(mixed_midi, mel_stereo, sr, track_name="synth_mix", vocal_audio=vox_stereo)
        self.assertFalse(stats.dropped_track_bleed)
        self.assertEqual(stats.dropped_vocal_bleed, len(vox_notes))
        self.assertEqual(len(kept), len(real_notes))
        kept_pitches = {n.pitch for n in kept}
        self.assertEqual(kept_pitches, {48, 52, 55})

        # Case 2: Phantom vocal-bleed-only track (like WFL intro electric guitar) -> whole track dropped!
        kept_ph, stats_ph = verify_and_snap_track(vox_notes, mel_stereo, sr, track_name="phantom_gtr", vocal_audio=vox_stereo)
        self.assertTrue(stats_ph.dropped_track_bleed)
        self.assertEqual(len(kept_ph), 0)

    def test_2d_tf_vocal_mask_ignores_vocal_band_keeps_bass_and_highs(self):
        sr = 24000
        T = sr
        t = torch.arange(T, dtype=torch.float32) / sr
        sub_bass = 0.25 * torch.sin(2 * math.pi * 80.0 * t)
        mid_vox = 0.35 * torch.sin(2 * math.pi * 850.0 * t)
        high_shim = 0.20 * torch.sin(2 * math.pi * 6000.0 * t)

        vocal = torch.stack([mid_vox, mid_vox], dim=0)
        # Target has clean bass + highs + small vocal bleed at 850 Hz
        target = torch.stack([sub_bass + 0.12 * mid_vox + high_shim] * 2, dim=0)

        a_bass = torch.tensor(0.5, requires_grad=True)
        a_mid = torch.tensor(0.5, requires_grad=True)
        a_high = torch.tensor(0.5, requires_grad=True)
        pred_1d = a_bass * sub_bass + a_mid * (0.12 * mid_vox) + a_high * high_shim
        pred = torch.stack([pred_1d, pred_1d], dim=0)

        crit = WeightedMultiResSTFTLoss(fft_sizes=(512, 1024))
        # Unmasked gradient at vocal band
        loss_unmasked = crit(pred, target)
        g_bass_u, g_mid_u, g_high_u = torch.autograd.grad(loss_unmasked, (a_bass, a_mid, a_high), retain_graph=True)

        # Masked gradient with active vocal at 850 Hz
        loss_masked = crit(pred, target, vocal_audio=vocal, vocal_mask_alpha=4.0)
        g_bass_m, g_mid_m, g_high_m = torch.autograd.grad(loss_masked, (a_bass, a_mid, a_high))

        # Vocal band gradient must be strongly suppressed (> 5x smaller) while bass and highs stay > 80% intact!
        self.assertLess(abs(float(g_mid_m)), 0.20 * abs(float(g_mid_u)))
        self.assertGreater(abs(float(g_bass_m)), 0.80 * abs(float(g_bass_u)))
        self.assertGreater(abs(float(g_high_m)), 0.80 * abs(float(g_high_u)))

    def test_per_voice_fast_filter_envelope_produces_sharp_pluck_under_polyphony(self):
        sr = 24000
        T = int(sr * 1.2)
        # Voice 1: long sustained low pad from 0.05s to 1.15s
        # Voice 2: sharp high pluck at 0.40s overlapping the held pad
        notes = [
            VerifiedNote(0.05, 1.15, 45, 0.85, 0.05, 0.0, 1.0, 5.0),
            VerifiedNote(0.40, 0.85, 69, 0.95, 0.40, 0.0, 1.0, 3.0),
        ]
        vp = pack_notes_to_voices(notes, T, sr, max_voices=4)
        self.assertEqual(vp.n_voices, 2)

        syn = DifferentiableSuperSynth("pluck_poly", sr, T, n_beats=4, n_notes=vp.n_notes, archetype="edm_supersaw_pluck")
        with torch.no_grad():
            syn.osc_logits.copy_(torch.tensor([3.0, -4.0, -4.0, -4.0, -4.0, -4.0]))
            syn.amp_attack_raw.fill_(math.log(0.002))
            syn.amp_sustain_raw.fill_(3.0)   # sustain high so ONLY filter envelope creates the pluck!
            syn.base_lp_log.fill_(math.log(320.0))
            syn.filt_env_oct_raw.fill_(3.5)  # strong positive filter env (~+4 oct -> ~5 kHz at attack)
            syn.filt_decay_raw.fill_(math.log(0.022))  # ultra-snappy 22ms decay!
            syn.base_reverb_wet_raw.fill_(-8.0)
            syn.base_delay_wet_raw.fill_(-8.0)
            syn.chorus_wet_raw.fill_(-8.0)
            syn.formant_mix_raw.fill_(-8.0)
            y = syn(vp, enable_curves=False)[0].numpy()

        # Check high-frequency (> 1.8 kHz) energy right at pluck attack (0.40-0.42s) vs 55ms later (0.455-0.495s)
        def hf_rms(s0_sec: float, s1_sec: float) -> float:
            seg = y[int(s0_sec * sr):int(s1_sec * sr)]
            sp = np.abs(np.fft.rfft(seg))
            fr = np.fft.rfftfreq(len(seg), d=1.0 / sr)
            return float(np.sqrt(np.mean(sp[fr >= 1800.0] ** 2)))

        hf_pre = hf_rms(0.30, 0.36)       # held low note alone (filter already decayed to 320 Hz)
        hf_atk = hf_rms(0.40, 0.422)      # first 22ms of overlapping pluck!
        hf_post = hf_rms(0.46, 0.50)      # 60-100ms after pluck onset (must have decayed sharply!)
        self.assertGreater(hf_atk, hf_pre * 4.0, f"Pluck attack not bright enough: {hf_atk} vs {hf_pre}")
        self.assertLess(hf_post, hf_atk * 0.45, f"Pluck filter decay smeared: atk={hf_atk}, post={hf_post}")

    def test_kick_sidechain_ducker_pumps_on_drum_hits_and_is_silent_without_kick(self):
        from super_synth import extract_kick_envelope

        sr = 24000
        dur_s = 4.0
        T = int(sr * dur_s)
        t = np.arange(T, dtype=np.float64) / sr
        drums = np.zeros(T, dtype=np.float64)
        # First 2.0s: completely drum-less! Last 2.0s: 4-on-the-floor 60 Hz kick at 2.0, 2.5, 3.0, 3.5s
        kick_times = [2.0, 2.5, 3.0, 3.5]
        for kt in kick_times:
            m = (t >= kt) & (t < kt + 0.14)
            age = t[m] - kt
            # Pitch-drop 95 Hz -> 52 Hz EDM kick
            phase = 2 * np.pi * (52.0 * age + 43.0 * 0.03 * (1.0 - np.exp(-age / 0.03)))
            drums[m] += 0.85 * np.exp(-age / 0.055) * np.sin(phase)
        drums_stereo = np.stack([drums, drums], axis=1).astype(np.float32)

        kick_env = extract_kick_envelope(drums_stereo, sr, bpm=120.0, n_samples=T)
        # Drum-less first 1.9s must be strictly 0.0!
        self.assertEqual(float(kick_env[:int(1.9 * sr)].max()), 0.0)
        # Must detect all 4 kicks in the second half!
        self.assertGreaterEqual(int((kick_env[int(1.9 * sr):] > 0.3).sum()), 4)

        # Render sustained synth note across all 4 seconds with strong sidechain depth
        notes = [VerifiedNote(0.05, 3.95, 57, 0.9, 0.05, 0.0, 1.0, 5.0)]
        vp = pack_notes_to_voices(notes, T, sr, max_voices=2)
        syn = DifferentiableSuperSynth("sc_test", sr, T, n_beats=8, n_notes=1, bpm=120.0)
        with torch.no_grad():
            syn.amp_sustain_raw.fill_(3.0)
            syn.base_reverb_wet_raw.fill_(-8.0)
            syn.base_delay_wet_raw.fill_(-8.0)
            syn.sidechain_depth_raw.fill_(2.5)  # ~0.85 ducking depth
            syn.sidechain_release_raw.fill_(-0.5)
            y_no_sc = syn(vp, enable_curves=False, kick_env=None)[0].numpy()
            y_sc = syn(vp, enable_curves=False, kick_env=kick_env)[0].numpy()

        # First 1.8s (drum-less) must be completely untouched!
        diff_quiet = float(np.mean(np.abs(y_sc[:int(1.8 * sr)] - y_no_sc[:int(1.8 * sr)])))
        self.assertLess(diff_quiet, 1e-4)

        # Right on kick hit (2.01-2.06s) must be strongly ducked vs offbeat recovery (2.35-2.45s)!
        rms_kick = float(np.sqrt(np.mean(y_sc[int(2.01 * sr):int(2.06 * sr)] ** 2)))
        rms_off = float(np.sqrt(np.mean(y_sc[int(2.35 * sr):int(2.45 * sr)] ** 2)))
        self.assertLess(rms_kick, 0.35 * rms_off, f"Expected strong sidechain duck: on_kick={rms_kick}, offbeat={rms_off}")

    def test_tempo_synced_delay_and_formant_eq_differentiable_and_finite(self):
        from render_remixes import synth_from_patch_dict

        sr = 16000
        T = sr * 2
        n_beats = 4
        notes = [VerifiedNote(0.1 + i * 0.45, 0.32 + i * 0.45, 55 + i * 2, 0.85, 0.1 + i * 0.45, 0, 1.0, 5.0) for i in range(4)]
        vp = pack_notes_to_voices(notes, T, sr, max_voices=2)
        kick = torch.zeros(T)
        kick[int(0.5 * sr)] = 1.0
        kick[int(1.0 * sr)] = 1.0

        syn = DifferentiableSuperSynth("v2_grad", sr, T, n_beats, vp.n_notes, bpm=128.0, archetype="hollow_choir_formant")
        with torch.no_grad():
            syn.body_eq_db_raw.copy_(torch.linspace(-3.0, 4.0, syn.N_BODY_EQ_BANDS))
            syn.base_delay_wet_raw.fill_(0.2)
            syn.sidechain_depth_raw.fill_(0.0)
            syn.curve_delay.copy_(torch.tensor([-0.4, 0.0, 0.3, 0.6]))

        y = syn(vp, enable_curves=True, kick_env=kick, formant_max_q=4.0)
        self.assertTrue(torch.isfinite(y).all())
        loss = (y ** 2).mean() + syn.regularization_loss(enable_curves=True)
        loss.backward()

        # Verify gradients flow cleanly through every v2 module!
        for pname in (
            "unison_detune_raw", "wt_amps_raw", "wt_phases",
            "formant_f1_raw", "formant_f2_raw", "formant_q1_raw", "formant_mix_raw",
            "body_eq_db_raw", "delay_tap_logits", "base_delay_wet_raw", "delay_feedback_raw", "delay_damp_raw",
            "reverb_predelay_raw", "reverb_damp_raw",
            "sidechain_depth_raw", "sidechain_release_raw", "note_dur_delta",
        ):
            p = getattr(syn, pname)
            self.assertIsNotNone(p.grad, f"Missing gradient on {pname}")
            self.assertTrue(torch.isfinite(p.grad).all(), f"Non-finite gradient on {pname}")
            self.assertGreater(float(p.grad.abs().max()), 1e-9, f"Zero gradient on {pname}")

        # Verify full v2 JSON round-trip (< 8% waveform error!)
        with torch.no_grad():
            y_orig = syn(vp, enable_curves=True, kick_env=kick, formant_max_q=6.0)
            patch = syn.export_patch([0.0, 0.5, 1.0, 1.5])
        rebuilt = synth_from_patch_dict(patch, sr, T, vp.n_notes)
        with torch.no_grad():
            y_reb = rebuilt(vp, enable_curves=True, kick_env=kick, formant_max_q=6.0)
        rel_err = float((y_orig - y_reb).abs().mean() / (y_orig.abs().mean() + 1e-6))
        self.assertLess(rel_err, 0.08, f"v2 Patch JSON round-trip drift too high: {rel_err:.4f}")

    def test_v2_recovers_sidechained_pluck_sweep_end_to_end(self):
        """Synthetic 8-beat EDM clip with kick sidechain + filter-pluck chords + macro cutoff build."""
        sr = 16000
        dur_s = 4.0
        T = int(sr * dur_s)
        n_beats = 8
        bpm = 120.0  # 1 beat = 0.5s

        # 8th-note chord plucks across 8 beats
        notes = []
        for i in range(16):
            st = i * 0.25 + 0.02
            for p in (53, 60, 65):
                notes.append(VerifiedNote(st, st + 0.21, p, 0.85, st, 0.0, 1.0, 4.0))
        vp = pack_notes_to_voices(notes, T, sr, max_voices=4)

        # 4-on-the-floor kick impulse envelope on every beat
        kick = torch.zeros(T, dtype=torch.float32)
        for b in range(n_beats):
            kick[int(round(b * 0.5 * sr))] = 1.0

        gt = DifferentiableSuperSynth("gt_edm", sr, T, n_beats=n_beats, n_notes=vp.n_notes, bpm=bpm, archetype="edm_supersaw_pluck")
        with torch.no_grad():
            gt.base_lp_log.fill_(math.log(850.0))
            gt.curve_lp_oct.copy_(torch.linspace(-1.4, 2.0, n_beats))  # strong upward EDM build
            gt.sidechain_depth_raw.fill_(1.6)  # ~0.77 strong kick sidechain pumping!
            gt.sidechain_release_raw.fill_(0.0)
            gt.base_gain_log.fill_(math.log(0.35))
            target = gt(vp, enable_curves=True, kick_env=kick).detach()

        # Fit from a neutral non-pumping start (sidechain_depth ~ 0.06, flat curves)
        pred = DifferentiableSuperSynth("pred_edm", sr, T, n_beats=n_beats, n_notes=vp.n_notes, bpm=bpm, archetype="juno_pad")
        criterion = WeightedMultiResSTFTLoss(fft_sizes=(256, 512, 1024))
        opt = torch.optim.Adam(pred.parameters(), lr=0.055)

        for step in range(85):
            opt.zero_grad()
            ec = step >= 22
            y = pred(vp, enable_curves=ec, kick_env=kick)
            loss = criterion(y, target) + pred.regularization_loss(enable_curves=ec)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(pred.parameters(), 2.5)
            opt.step()

        gt_patch = gt.export_patch(list(range(n_beats)))
        pr_patch = pred.export_patch(list(range(n_beats)))
        gt_lp = gt_patch["curves"]["lp_cutoff_hz"]
        pr_lp = pr_patch["curves"]["lp_cutoff_hz"]
        corr = float(np.corrcoef(np.log2(gt_lp), np.log2(pr_lp))[0, 1])
        sc_depth = float(pr_patch["base_patch"]["sidechain"]["depth"])

        self.assertGreater(corr, 0.90, f"Failed to recover EDM LP sweep: corr={corr:.3f}, pr={pr_lp}")
        self.assertGreater(sc_depth, 0.35, f"Failed to recover kick sidechain pumping: depth={sc_depth:.3f}")


if __name__ == "__main__":
    unittest.main()
