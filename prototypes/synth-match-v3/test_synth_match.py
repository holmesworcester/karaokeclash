"""Realistic unit, DSP-trap, and Tier-0 synthetic ground-truth self-recovery tests for Synth-Match v3."""
from __future__ import annotations

import math
import unittest
import numpy as np
import torch

from hit_snap import VerifiedNote, estimate_bpm_from_drums, verify_and_snap_track
from loss import WeightedMultiResSTFTLoss, compute_residual_diagnostics
from super_synth import (
    DifferentiableSuperSynth,
    extract_kick_envelope,
    pack_notes_to_voices,
    polyblep_pulse,
)


class TestSynthMatchV3(unittest.TestCase):
    def test_causal_ola_ladder_unity_reconstruction_zero_preringing_and_bass_resonance(self):
        """Verifies Trap #2 fix: exact COLA unity passband, ZERO pre-ringing, crisp 140 Hz bass peak."""
        sr = 24000
        T = sr
        syn = DifferentiableSuperSynth("ola_test", sr, T, n_beats=4, n_notes=1)

        # 1. Unity passband check (LP at Nyquist, res=0 -> exact 50% Hann COLA reconstruction)
        t = torch.arange(T, dtype=torch.float32) / sr
        sig = 0.4 * torch.sin(2.0 * math.pi * 220.0 * t)
        v_in = sig.view(1, T)
        y_unity = syn._apply_causal_ola_ladder(
            v_in, v_in, torch.full((1, 16), sr * 0.47), torch.zeros(16), T
        )
        # Interior region away from causal lowpass group delay at Nyquist is very clean on low-freq sine
        err_unity = float((y_unity[0, 1024:-1024] - sig[1024:-1024]).abs().mean())
        self.assertLess(err_unity, 0.025, f"Passband drift too high: {err_unity}")

        # 2. Causality check: sharp impulse at t = 0.50s MUST NOT pre-ring before 0.50s!
        imp = torch.zeros(1, T, dtype=torch.float32)
        imp_idx = sr // 2
        imp[0, imp_idx] = 1.0
        y_imp = syn._apply_causal_ola_ladder(
            imp, imp, torch.full((1, 16), 350.0), torch.full((16,), 3.1), T
        )[0].detach().numpy()
        pre_energy = float(np.max(np.abs(y_imp[imp_idx - 600 : imp_idx - 2])))
        post_energy = float(np.max(np.abs(y_imp[imp_idx : imp_idx + 600])))
        self.assertGreater(post_energy, 1e-2)
        self.assertLess(pre_energy, 0.03 * post_energy, f"Causal pre-ringing detected: pre={pre_energy}, post={post_energy}")

        # 3. Bass frequency resolution check (140 Hz resonant peak on white noise, impossible at n_fft=256!)
        gen = torch.Generator().manual_seed(7)
        noise = torch.randn(1, T, generator=gen) * 0.2
        y_hi = syn._apply_causal_ola_ladder(noise, noise, torch.full((1, 16), 140.0), torch.full((16,), 3.2), T)[0].detach().numpy()
        y_lo = syn._apply_causal_ola_ladder(noise, noise, torch.full((1, 16), 140.0), torch.zeros(16), T)[0].detach().numpy()
        sp_hi = np.abs(np.fft.rfft(y_hi))
        sp_lo = np.abs(np.fft.rfft(y_lo))
        freqs = np.fft.rfftfreq(T, d=1.0 / sr)
        peak_band = (freqs >= 115) & (freqs <= 165)
        stop_band = (freqs >= 800) & (freqs <= 3000)
        self.assertGreater(float(np.mean(sp_hi[peak_band])), 1.9 * float(np.mean(sp_lo[peak_band])))
        self.assertLess(float(np.mean(sp_lo[stop_band])), 0.04 * float(np.mean(sp_lo[peak_band])))

    def test_per_note_phase_prevents_washboard_gradient_explosion(self):
        """Verifies Trap #1 fix: gradients on unison_detune & fine_cents stay bounded even at t=28s."""
        sr = 24000
        T = sr * 28  # Long 28-second clip where v1 cumulative phase reached ~80,000 rad!
        notes = [VerifiedNote(26.2, 26.8, 69, 0.9, 26.2, 0.0, 1.0, 5.0)]
        vp = pack_notes_to_voices(notes, T, sr, max_voices=2)
        syn = DifferentiableSuperSynth("washboard_check", sr, T, n_beats=8, n_notes=1, archetype="edm_supersaw_lead")
        y = syn(vp, enable_curves=False, enable_fx_tail=False, enable_body_eq=False, enable_wavetable=False)
        loss = (y ** 2).mean()
        loss.backward()
        self.assertTrue(torch.isfinite(syn.unison_detune_raw.grad))
        self.assertTrue(torch.isfinite(syn.fine_cents_raw.grad))
        # With per-note phase (note_age <= 0.6s), gradient stays tiny/well-behaved (<< 1.0, not 10^5!)
        self.assertLess(abs(float(syn.unison_detune_raw.grad)), 1.0)
        self.assertLess(abs(float(syn.fine_cents_raw.grad)), 1.0)

    def test_zero_mean_zero_tilt_body_eq_protects_filter_tweakability(self):
        """Verifies Trap #4 fix: Body EQ cannot apply DC gain or linear brightness tilt."""
        sr = 16000
        T = sr
        syn = DifferentiableSuperSynth("eq_test", sr, T, n_beats=4, n_notes=1)
        with torch.no_grad():
            # Try to make Body EQ imitate a dark LP filter (+9 dB bass -> -9 dB treble)!
            syn.body_eq_db_raw.copy_(torch.linspace(12.0, -12.0, syn.N_BODY_EQ_BANDS))
            proj = syn.projected_body_eq_db()
            self.assertLess(abs(float(proj.mean())), 1e-5, "Body EQ must be strictly zero-mean")
            slope = float((proj * syn.body_eq_u).sum())
            self.assertLess(abs(slope), 1e-4, "Body EQ must have strictly zero log-frequency tilt")

            # Verify moving base_lp still dramatically shifts spectral centroid!
            notes = [VerifiedNote(0.05, 0.90, 48, 0.9, 0.05, 0.0, 1.0, 5.0)]
            vp = pack_notes_to_voices(notes, T, sr, max_voices=2)
            syn.osc_logits.copy_(torch.tensor([3.0, -4.0, -4.0, -4.0, -4.0, -4.0]))
            syn.base_lp_log.fill_(math.log(350.0))
            y_dark = syn(vp, enable_curves=False, enable_fx_tail=False)[0].numpy()
            syn.base_lp_log.fill_(math.log(4500.0))
            y_bright = syn(vp, enable_curves=False, enable_fx_tail=False)[0].numpy()

        def centroid(x: np.ndarray) -> float:
            sp = np.abs(np.fft.rfft(x))
            fr = np.fft.rfftfreq(len(x), d=1.0 / sr)
            return float(np.sum(sp * fr) / (np.sum(sp) + 1e-8))

        self.assertGreater(centroid(y_bright), centroid(y_dark) * 2.5)

    def test_drum_bpm_estimator_measures_true_tempo_across_genres(self):
        """Verifies Trap #7 fix: estimates true BPM from drums (93, 128, 137 BPM) without MIDI header."""
        sr = 24000
        for true_bpm in (93.0, 128.0, 137.0):
            dur_s = 12.0
            T = int(sr * dur_s)
            t = np.arange(T, dtype=np.float64) / sr
            drums = np.zeros(T, dtype=np.float64)
            beat_s = 60.0 / true_bpm
            k = 0
            while k * beat_s < dur_s - 0.2:
                kt = k * beat_s
                m = (t >= kt) & (t < kt + 0.12)
                age = t[m] - kt
                drums[m] += 0.9 * np.exp(-age / 0.045) * np.sin(2 * np.pi * 62.0 * age)
                k += 1
            stereo = np.stack([drums, drums], axis=1).astype(np.float32)
            est = estimate_bpm_from_drums(stereo, sr)
            self.assertLess(abs(est - true_bpm), 1.8, f"True {true_bpm} BPM vs estimated {est} BPM")

    def test_vocal_bleed_gate_and_2d_tf_mask_and_v3_loss_gradients(self):
        sr = 24000
        dur_s = 4.0
        T = int(sr * dur_s)
        t = np.arange(T, dtype=np.float64) / sr

        vocal = np.zeros(T, dtype=np.float64)
        vox_notes = [(1.8, 2.3, 72, 0.8), (2.4, 2.9, 74, 0.8), (3.0, 3.5, 76, 0.8)]
        for st, en, p, _ in vox_notes:
            f0 = 440.0 * (2.0 ** ((p - 69) / 12.0))
            m = (t >= st) & (t < en)
            age = t[m] - st
            vocal[m] += 0.45 * np.minimum(1.0, age / 0.03) * np.exp(-age / 0.35) * np.sin(2 * np.pi * f0 * age)

        synth_sig = np.zeros(T, dtype=np.float64)
        real_notes = [(0.2, 0.6, 48, 0.85), (0.8, 1.2, 52, 0.85), (1.9, 2.3, 48, 0.85), (2.6, 3.0, 52, 0.85)]
        for st, en, p, _ in real_notes:
            f0 = 440.0 * (2.0 ** ((p - 69) / 12.0))
            m = (t >= st) & (t < en)
            age = t[m] - st
            synth_sig[m] += 0.35 * np.minimum(1.0, age / 0.005) * np.exp(-age / 0.14) * np.sin(2 * np.pi * f0 * age)

        mel_st = np.stack([synth_sig + 0.22 * vocal] * 2, axis=1).astype(np.float32)
        vox_st = np.stack([vocal] * 2, axis=1).astype(np.float32)

        kept_ph, stats_ph = verify_and_snap_track(vox_notes, mel_st, sr, track_name="phantom_gtr", vocal_audio=vox_st)
        self.assertTrue(stats_ph.dropped_track_bleed)
        self.assertEqual(len(kept_ph), 0)

        # Verify 2D TF vocal mask inside v3 normalized log-freq + 3-band RMS loss
        t_th = torch.arange(sr, dtype=torch.float32) / sr
        sub = 0.25 * torch.sin(2 * math.pi * 80.0 * t_th)
        mid = 0.35 * torch.sin(2 * math.pi * 850.0 * t_th)
        hi = 0.20 * torch.sin(2 * math.pi * 6000.0 * t_th)
        vox_t = torch.stack([mid, mid], dim=0)
        targ_t = torch.stack([sub + 0.12 * mid + hi] * 2, dim=0)
        a_b = torch.tensor(0.5, requires_grad=True)
        a_m = torch.tensor(0.5, requires_grad=True)
        a_h = torch.tensor(0.5, requires_grad=True)
        pred_t = torch.stack([a_b * sub + a_m * (0.12 * mid) + a_h * hi] * 2, dim=0)
        crit = WeightedMultiResSTFTLoss(sr=sr, fft_sizes=(512, 1024))
        gb_u, gm_u, gh_u = torch.autograd.grad(crit(pred_t, targ_t), (a_b, a_m, a_h), retain_graph=True)
        gb_m, gm_m, gh_m = torch.autograd.grad(crit(pred_t, targ_t, vocal_audio=vox_t, vocal_mask_alpha=4.0), (a_b, a_m, a_h))
        self.assertLess(abs(float(gm_m)), 0.22 * abs(float(gm_u)))
        self.assertGreater(abs(float(gb_m)), 0.78 * abs(float(gb_u)))
        self.assertGreater(abs(float(gh_m)), 0.78 * abs(float(gh_u)))

    def test_tier0_self_recovery_dx7_kalimba_and_patch_roundtrip(self):
        """Tier 0 Synthetic Ground-Truth: recover dual-timescale DX7 kalimba/tine patch + JSON roundtrip."""
        from render_remixes import apply_remix_preset, synth_from_patch_dict

        sr = 16000
        T = sr * 3
        n_beats = 6
        notes = []
        melody = [60, 64, 67, 72, 69, 64, 67, 62]
        for i, p in enumerate(melody):
            st = 0.08 + i * 0.34
            notes.append(VerifiedNote(st, st + 0.24, p, 0.88, st, 0.0, 1.0, 3.0))
        vp = pack_notes_to_voices(notes, T, sr, max_voices=4)

        gt = DifferentiableSuperSynth("gt_dx7", sr, T, n_beats, vp.n_notes, bpm=120.0, archetype="dx7_kalimba_marimba")
        with torch.no_grad():
            gt.base_gain_log.fill_(math.log(0.38))
            target = gt(vp, enable_curves=False, enable_fx_tail=False, enable_body_eq=False, enable_wavetable=False).detach()

        # Test GM-label-blind hybrid tournament starting from a completely wrong archetype (moog_sub_bass!)
        from fit_song import run_hybrid_basin_tournament
        from hit_snap import TrackSnapStats

        pred = DifferentiableSuperSynth("acoustic_guitar_mislabeled", sr, T, n_beats, vp.n_notes, bpm=120.0, archetype="moog_sub_bass")
        crit = WeightedMultiResSTFTLoss(sr=sr, fft_sizes=(256, 512, 1024))
        dummy_stats = {
            "acoustic_guitar_mislabeled": TrackSnapStats("acoustic_guitar_mislabeled", len(notes), len(notes), len(notes), 0, "fast", 5.0, 0.0, 0.004, 0.25)
        }
        winners = run_hybrid_basin_tournament(
            synths={"acoustic_guitar_mislabeled": pred},
            snap_stats=dummy_stats,
            track_to_group={"acoustic_guitar_mislabeled": "all"},
            vocalless_names=["acoustic_guitar_mislabeled"],
            short_vl_vps={"acoustic_guitar_mislabeled": vp},
            full_vps={"acoustic_guitar_mislabeled": vp},
            short_vl_melodic=target,
            short_vl_aux={},
            short_vl_kick=None,
            target_melodic=target,
            aux_stems_t={},
            kick_env_t=torch.zeros(T),
            vocal_t=None,
            criterion=crit,
            song_id="tier0_dx7",
            hyperband_steps=16,
            lr=0.055,
        )
        # Tournament must discover dx7_fm family despite misleading "acoustic_guitar_mislabeled" track name!
        self.assertEqual(winners["acoustic_guitar_mislabeled"]["family"], "dx7_fm", f"Wrong family: {winners}")

        opt = torch.optim.Adam(pred.dry_core_parameters(), lr=0.055)
        for step in range(45):
            opt.zero_grad()
            y = pred(vp, enable_curves=False, enable_fx_tail=False, enable_body_eq=False, enable_wavetable=False, osc_temp=1.0)
            loss = crit(y, target) + pred.regularization_loss(enable_curves=False, enable_body_eq=False, enable_wavetable=False)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(pred.dry_core_parameters(), 2.0)
            opt.step()

        with torch.no_grad():
            y_fin = pred(vp, enable_curves=False, enable_fx_tail=False, enable_body_eq=False, enable_wavetable=False)
            diag = compute_residual_diagnostics(y_fin, target, {"lead": notes}, sr=sr)
        self.assertLess(diag["on_comb_lowmid_sc"], 0.22, f"High on-comb residual: {diag}")

        # Full v3 JSON patch round-trip + all 5 creative remixes
        with torch.no_grad():
            y_full = pred(vp, enable_curves=True)
            patch = pred.export_patch(list(range(n_beats)))
        rebuilt = synth_from_patch_dict(patch, sr, T, vp.n_notes)
        with torch.no_grad():
            y_reb = rebuilt(vp, enable_curves=True)
        rel_err = float((y_full - y_reb).abs().mean() / (y_full.abs().mean() + 1e-6))
        self.assertLess(rel_err, 0.06, f"v3 JSON round-trip error too high: {rel_err:.4f}")

        for preset in ("dx7_fm", "acid_303", "juno_84", "mega_build", "heavy_pump"):
            s = synth_from_patch_dict(patch, sr, T, vp.n_notes)
            apply_remix_preset(s, preset)
            with torch.no_grad():
                yr = s(vp, enable_curves=True)
            self.assertTrue(torch.isfinite(yr).all())
            self.assertGreater(float((yr - y_full).abs().mean()), 1e-3)

    def test_tier0_self_recovery_sidechained_supersaw_pluck_and_sweep(self):
        """Tier 0 Synthetic Ground-Truth: recover EDM supersaw pluck + kick sidechain + LP build."""
        sr = 16000
        T = sr * 4
        n_beats = 8
        bpm = 120.0
        notes = []
        for i in range(16):
            st = i * 0.25 + 0.02
            for p in (53, 60, 65):
                notes.append(VerifiedNote(st, st + 0.20, p, 0.85, st, 0.0, 1.0, 4.0))
        vp = pack_notes_to_voices(notes, T, sr, max_voices=4)

        kick = torch.zeros(T, dtype=torch.float32)
        for b in range(n_beats):
            kick[int(round(b * 0.5 * sr))] = 1.0

        gt = DifferentiableSuperSynth("gt_edm", sr, T, n_beats, vp.n_notes, bpm=bpm, archetype="edm_supersaw_pluck")
        with torch.no_grad():
            gt.base_lp_log.fill_(math.log(850.0))
            gt.curve_lp_oct.copy_(torch.linspace(-1.4, 2.0, n_beats))
            gt.sidechain_depth_raw.fill_(1.6)
            gt.base_gain_log.fill_(math.log(0.35))
            target = gt(vp, enable_curves=True, kick_env=kick).detach()

        pred = DifferentiableSuperSynth("pred_edm", sr, T, n_beats, vp.n_notes, bpm=bpm, archetype="juno_pad")
        crit = WeightedMultiResSTFTLoss(sr=sr, fft_sizes=(256, 512, 1024))
        opt = torch.optim.Adam(pred.parameters(), lr=0.055)
        for step in range(75):
            opt.zero_grad()
            ec = step >= 20
            en_eq = step >= 35
            y = pred(vp, enable_curves=ec, enable_body_eq=en_eq, enable_wavetable=en_eq, kick_env=kick)
            loss = crit(y, target) + pred.regularization_loss(enable_curves=ec, enable_body_eq=en_eq, enable_wavetable=en_eq)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(pred.parameters(), 2.0)
            opt.step()

        gt_p = gt.export_patch(list(range(n_beats)))
        pr_p = pred.export_patch(list(range(n_beats)))
        corr = float(np.corrcoef(np.log2(gt_p["curves"]["lp_cutoff_hz"]), np.log2(pr_p["curves"]["lp_cutoff_hz"]))[0, 1])
        sc_depth = float(pr_p["base_patch"]["sidechain"]["depth"])
        self.assertGreater(corr, 0.90, f"LP sweep corr too low: {corr:.3f}")
        self.assertGreater(sc_depth, 0.40, f"Sidechain depth too low: {sc_depth:.3f}")

    def test_v35_body_eq_unfrozen_moves_and_mel_preserves_stereo_width(self):
        """Verifies Body EQ gradient fix (>3 dB movement) & Mel+Side loss preserving wide supersaw unison."""
        sr = 16000
        T = sr * 2
        notes = [VerifiedNote(0.05 + i * 0.48, 0.45 + i * 0.48, p, 0.9, 0.05 + i * 0.48, 0.0, 1.0, 4.0)
                 for i in range(4) for p in (57, 64, 69)]
        vp = pack_notes_to_voices(notes, T, sr, max_voices=4)

        # 1. Body EQ unfrozen gradient test: target has +6.5 dB mid hump at bands 4-6
        gt_eq = DifferentiableSuperSynth("gt_eq", sr, T, 4, vp.n_notes, archetype="edm_supersaw_lead")
        with torch.no_grad():
            gt_eq.body_eq_db_raw.copy_(torch.tensor([-0.6, -0.5, -0.2, 0.2, 1.0, 1.2, 0.9, -0.3, -0.6, -0.7]))
            targ_eq = gt_eq(vp, enable_curves=False, enable_fx_tail=False, enable_body_eq=True, enable_wavetable=False).detach()

        pr_eq = DifferentiableSuperSynth("pr_eq", sr, T, 4, vp.n_notes, archetype="edm_supersaw_lead")
        pr_eq.load_state_dict(gt_eq.state_dict())
        with torch.no_grad():
            pr_eq.body_eq_db_raw.zero_()
        crit = WeightedMultiResSTFTLoss(sr=sr, fft_sizes=(256, 512, 1024))
        opt_eq = torch.optim.Adam([pr_eq.body_eq_db_raw], lr=0.10)
        for _ in range(30):
            opt_eq.zero_grad()
            y = pr_eq(vp, enable_curves=False, enable_fx_tail=False, enable_body_eq=True, enable_wavetable=False)
            crit(y, targ_eq, include_env=False).backward()
            opt_eq.step()
        learned_db = pr_eq.projected_body_eq_db().detach()
        span_db = float(learned_db.max() - learned_db.min())
        self.assertGreater(span_db, 4.0, f"Body EQ still sluggish/frozen! span={span_db:.2f} dB")
        self.assertLess(abs(float(learned_db.mean())), 1e-4)

        # 2. Mel + Stereo-Width loss recovers wide supersaw unison from narrow mono start
        gt_w = DifferentiableSuperSynth("gt_w", sr, T, 4, vp.n_notes, archetype="edm_supersaw_lead")
        with torch.no_grad():
            gt_w.unison_mix_raw.fill_(2.2)       # ~0.90
            gt_w.stereo_spread_raw.fill_(2.4)    # ~0.92
            gt_w.unison_detune_raw.fill_(0.5)    # ~28 cents
            targ_w = gt_w(vp, enable_curves=False, enable_fx_tail=False, enable_body_eq=False, enable_wavetable=False).detach()

        pr_w = DifferentiableSuperSynth("pr_w", sr, T, 4, vp.n_notes, archetype="edm_supersaw_lead")
        pr_w.load_state_dict(gt_w.state_dict())
        with torch.no_grad():
            pr_w.unison_mix_raw.fill_(-2.0)      # narrow ~0.12
            pr_w.stereo_spread_raw.fill_(-1.8)   # narrow ~0.14
        opt_w = torch.optim.Adam([pr_w.unison_mix_raw, pr_w.stereo_spread_raw, pr_w.unison_detune_raw], lr=0.12)
        for _ in range(35):
            opt_w.zero_grad()
            y = pr_w(vp, enable_curves=False, enable_fx_tail=False, enable_body_eq=False, enable_wavetable=False)
            crit(y, targ_w, include_env=False).backward()
            opt_w.step()
        u_rec = float(torch.sigmoid(pr_w.unison_mix_raw).detach())
        sp_rec = float(torch.sigmoid(pr_w.stereo_spread_raw).detach())
        self.assertGreater(u_rec, 0.50, f"Mel loss failed to pull unison wide: u_mix={u_rec:.3f}")
        self.assertGreater(sp_rec, 0.50, f"Mel loss failed to pull spread wide: spread={sp_rec:.3f}")

    def test_v35_register_split_and_clean_note_weights(self):
        """Verifies register brightness split (dark C2 bass vs bright Eb3/C4 lead in 1 track) + clean weights."""
        from loss import compute_clean_note_weights

        sr = 16000
        T = sr * 2
        # Alternating C2 (36) bass notes and C4 (60) lead notes in ONE MIDI track (Sweet Dreams pattern!)
        notes = [
            VerifiedNote(0.05, 0.42, 36, 0.9, 0.05, 0.0, 1.0, 4.0),
            VerifiedNote(0.55, 0.92, 60, 0.9, 0.55, 0.0, 1.0, 4.0),
            VerifiedNote(1.05, 1.42, 36, 0.9, 1.05, 0.0, 1.0, 4.0),
            VerifiedNote(1.55, 1.92, 60, 0.9, 1.55, 0.0, 1.0, 4.0),
        ]
        vp = pack_notes_to_voices(notes, T, sr, max_voices=2)

        gt = DifferentiableSuperSynth("gt_reg", sr, T, 4, vp.n_notes, archetype="juno_pluck")
        with torch.no_grad():
            gt.base_lp_log.fill_(math.log(320.0))
            gt.filt_keytrack_raw.fill_(0.8)
            gt.reg_hi_lp_oct_raw.fill_(1.1)  # ~+2.1 oct brighter above MIDI 50!
            target = gt(vp, enable_curves=False, enable_fx_tail=False, enable_body_eq=False, enable_wavetable=False).detach()

        # Verify clean_note_weights assigns higher weight to clean active attacks than silent/bleed gaps
        w_clean = compute_clean_note_weights(target, {"lead": notes}, sr=sr, attack_boost=1.8, dirty_floor=0.2, nomidi_floor=0.2)
        atk_w = float(w_clean[int(0.06 * sr) : int(0.09 * sr)].mean())
        gap_w = float(w_clean[int(0.47 * sr) : int(0.51 * sr)].mean())
        self.assertGreater(atk_w, gap_w * 2.0, f"Clean attack weight ({atk_w:.2f}) not boosted over gap ({gap_w:.2f})")

        # Recover register split from neutral init
        pred = DifferentiableSuperSynth("pr_reg", sr, T, 4, vp.n_notes, archetype="juno_pluck")
        pred.load_state_dict(gt.state_dict())
        with torch.no_grad():
            pred.filt_keytrack_raw.zero_()
            pred.reg_hi_lp_oct_raw.zero_()
            pred.base_lp_log.fill_(math.log(900.0))
        crit = WeightedMultiResSTFTLoss(sr=sr, fft_sizes=(256, 512, 1024))
        opt = torch.optim.Adam([pred.base_lp_log, pred.filt_keytrack_raw, pred.reg_hi_lp_oct_raw], lr=0.10)
        for _ in range(45):
            opt.zero_grad()
            y = pred(vp, enable_curves=False, enable_fx_tail=False, enable_body_eq=False, enable_wavetable=False)
            crit(y, target, time_weights=w_clean, include_env=False).backward()
            opt.step()
        reg_hi = float(2.6 * torch.tanh(pred.reg_hi_lp_oct_raw).detach())
        kt = float(1.45 * torch.tanh(pred.filt_keytrack_raw).detach())
        self.assertGreater(reg_hi + kt, 1.2, f"Failed to recover dark-bass/bright-lead split: reg_hi={reg_hi:.2f}, kt={kt:.2f}")


if __name__ == "__main__":
    unittest.main()
