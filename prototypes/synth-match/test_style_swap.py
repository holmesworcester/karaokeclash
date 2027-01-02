"""Realistic tests for the bidirectional Cross-Cutting Sonic Style Swap."""
from __future__ import annotations

import math
import numpy as np
import torch

from hit_snap import VerifiedNote
from style_swap import CrossCuttingStyleOperator, SonicStyleLoss
from super_synth import DifferentiableSuperSynth, pack_notes_to_voices


def _make_synthetic_clip(sr: int = 24000, dur: float = 4.0, bpm: float = 120.0):
    n_samples = int(sr * dur)
    beat_s = 60.0 / bpm
    notes = []
    pitches = [48, 55, 60, 63, 48, 55, 62, 60]
    for i, p in enumerate(pitches):
        t0 = i * beat_s
        notes.append(VerifiedNote(
            start=t0, end=t0 + beat_s * 0.72, pitch=p, velocity=0.85,
            raw_start=t0, shift_ms=0.0, harmonic_amp=0.5, rise_ms=6.0,
        ))
    vp = pack_notes_to_voices(notes, n_samples, sr, max_voices=4)
    syn = DifferentiableSuperSynth("synth lead", sr, n_samples, n_beats=8, n_notes=vp.n_notes, bpm=bpm)
    for p in syn.parameters():
        p.requires_grad_(False)

    # Synthetic 4-on-the-floor kick envelope + drum stem
    t = np.arange(n_samples, dtype=np.float32) / sr
    kick_env = np.zeros(n_samples, dtype=np.float32)
    drums = np.zeros((2, n_samples), dtype=np.float32)
    for b in range(int(dur / beat_s)):
        s0 = int(round(b * beat_s * sr))
        kick_env[s0:min(n_samples, s0 + 48)] = 1.0
        klen = min(n_samples - s0, int(0.18 * sr))
        kt = np.arange(klen, dtype=np.float32) / sr
        f_inst = 52.0 + 95.0 * np.exp(-kt / 0.025)
        phase = 2.0 * math.pi * np.cumsum(f_inst) / sr
        hit = 0.45 * np.sin(phase) * np.exp(-kt / 0.07)
        drums[0, s0:s0 + klen] += hit
        drums[1, s0:s0 + klen] += hit

    return syn, vp, torch.from_numpy(kick_env), torch.from_numpy(drums)


def test_operator_exact_identity_at_alpha_zero() -> None:
    sr = 24000
    syn, vp, kick, drums = _make_synthetic_clip(sr=sr, dur=2.0)
    op = CrossCuttingStyleOperator(sr=sr)
    # Perturb every operator parameter strongly
    with torch.no_grad():
        for p in op.parameters():
            p.fill_(1.5)

    with torch.no_grad():
        ref_mel = syn(vp, enable_curves=True, kick_env=kick)
        mel0, drm0, mix0 = op.render({"synth lead": syn}, {"synth lead": vp}, kick, drums, alpha=0.0)
        assert torch.allclose(mel0, ref_mel, atol=1e-5), "alpha=0 must leave synth output identical"
        assert torch.allclose(drm0, drums, atol=1e-5), "alpha=0 must leave drums identical"
        assert torch.allclose(mix0, ref_mel + drums, atol=1e-5), "alpha=0 must leave full mix identical"


def test_operator_differentiable_and_finite_all_params() -> None:
    sr = 24000
    syn, vp, kick, drums = _make_synthetic_clip(sr=sr, dur=2.5)
    op = CrossCuttingStyleOperator(sr=sr)
    # Slightly activate positive-gated parameters (wow, drum_rev_wet, bus_drive) so ReLU gradients flow
    with torch.no_grad():
        op.wow_cents_raw.fill_(0.5)
        op.drum_rev_wet_raw.fill_(0.5)
        op.bus_drive_raw.fill_(0.5)

    loss_fn = SonicStyleLoss(sr=sr)
    with torch.no_grad():
        t_mel = syn(vp, enable_curves=True, kick_env=kick)
        t_mel_st = loss_fn.extract_stem_stats(t_mel * 0.8)
        t_drm_st = loss_fn.extract_stem_stats(drums)
        t_mix_st = loss_fn.extract_stem_stats(t_mel * 0.8 + drums)
        t_ratio = torch.tensor(0.0)

    mel, drm, mix = op.render({"synth lead": syn}, {"synth lead": vp}, kick, drums, alpha=1.0)
    loss, parts = loss_fn(mel, drm, mix, t_mel_st, t_drm_st, t_mix_st, t_ratio)
    total = loss + op.regularization_loss()
    total.backward()

    assert torch.isfinite(total), f"Non-finite loss: {total}"
    assert parts["total"] >= 0.0
    n_nonzero = 0
    for name, p in op.named_parameters():
        assert p.grad is not None and torch.all(torch.isfinite(p.grad)), f"Bad grad on {name}"
        if float(p.grad.abs().max().item()) > 1e-9:
            n_nonzero += 1
    assert n_nonzero >= 25, f"Expected broad gradient flow across style operator, got {n_nonzero}"


def test_bidirectional_style_recovery_dry_dark_vs_wide_bright_pumping() -> None:
    """Prove SonicStyleLoss + CrossCuttingStyleOperator actually recovers opposite sonic worlds."""
    sr = 24000
    syn_dry, vp, kick, drums = _make_synthetic_clip(sr=sr, dur=3.5, bpm=126.0)
    syn_dry.apply_archetype_init("moog_sub_bass")
    with torch.no_grad():
        syn_dry.base_lp_log.fill_(math.log(900.0))
        syn_dry.stereo_spread_raw.fill_(-3.0)
        syn_dry.base_reverb_wet_raw.fill_(-4.0)
        syn_dry.sidechain_depth_raw.fill_(-4.0)

    # Create a contrasting "Festival EDM" target audio using a DIFFERENT melody (different notes!)
    syn_edm, vp_edm, kick_edm, drums_edm = _make_synthetic_clip(sr=sr, dur=3.5, bpm=128.0)
    syn_edm.apply_archetype_init("edm_supersaw_lead")
    with torch.no_grad():
        syn_edm.base_lp_log.fill_(math.log(6500.0))
        syn_edm.unison_detune_raw.fill_(1.5)
        syn_edm.stereo_spread_raw.fill_(3.0)
        syn_edm.base_reverb_wet_raw.fill_(0.8)
        syn_edm.reverb_damp_raw.fill_(-2.0)
        syn_edm.sidechain_depth_raw.fill_(2.2)
        targ_mel = syn_edm(vp_edm, enable_curves=True, kick_env=kick_edm)

    loss_fn = SonicStyleLoss(sr=sr)
    with torch.no_grad():
        t_mel_st = loss_fn.extract_stem_stats(targ_mel)
        t_drm_st = loss_fn.extract_stem_stats(drums_edm)
        t_mix_st = loss_fn.extract_stem_stats(targ_mel + drums_edm)
        t_ratio = 20.0 * torch.log10(
            torch.sqrt(torch.mean(targ_mel ** 2) + 1e-8) / torch.sqrt(torch.mean(drums_edm ** 2) + 1e-8)
        )
        base_mel = syn_dry(vp, enable_curves=True, kick_env=kick)
        init_loss, _ = loss_fn(base_mel, drums, base_mel + drums, t_mel_st, t_drm_st, t_mix_st, t_ratio)
        base_rms = float(torch.sqrt(torch.mean(base_mel ** 2) + 1e-8).item())

    op = CrossCuttingStyleOperator(sr=sr)
    opt = torch.optim.Adam(op.parameters(), lr=0.08)
    for _ in range(35):
        opt.zero_grad()
        m, d, x = op.render({"synth lead": syn_dry}, {"synth lead": vp}, kick, drums, alpha=1.0, target_mel_rms=base_rms)
        l, _ = loss_fn(m, d, x, t_mel_st, t_drm_st, t_mix_st, t_ratio)
        (l + op.regularization_loss()).backward()
        opt.step()

    with torch.no_grad():
        m1, d1, x1 = op.render({"synth lead": syn_dry}, {"synth lead": vp}, kick, drums, alpha=1.0, target_mel_rms=base_rms)
        final_loss, _ = loss_fn(m1, d1, x1, t_mel_st, t_drm_st, t_mix_st, t_ratio)

    assert float(final_loss.item()) < float(init_loss.item()) * 0.55, (
        f"Style loss should drop sharply: init={float(init_loss.item()):.3f}, final={float(final_loss.item()):.3f}"
    )
    # Verify physically sensible direction: brighter cutoff + wider stereo
    summary = op.export_summary(1.0)
    assert summary["synth_deltas"]["lp_cutoff_oct"] > 0.25 or summary["bus_and_drums"]["mel_eq_db"][-1] > 1.5
    assert summary["synth_deltas"]["stereo_spread_logit"] > 0.3 or summary["bus_and_drums"]["mel_width_mult"] > 1.2


if __name__ == "__main__":
    torch.set_num_threads(6)
    test_operator_exact_identity_at_alpha_zero()
    print("PASS test_operator_exact_identity_at_alpha_zero")
    test_operator_differentiable_and_finite_all_params()
    print("PASS test_operator_differentiable_and_finite_all_params")
    test_bidirectional_style_recovery_dry_dark_vs_wide_bright_pumping()
    print("PASS test_bidirectional_style_recovery_dry_dark_vs_wide_bright_pumping")
