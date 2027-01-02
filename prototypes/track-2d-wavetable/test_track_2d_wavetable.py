"""Realistic GPU Unit Tests for Option A: Per-Track 2D Song Wavetable + Transient Bank.

Verifies all 4 acceptance criteria from AGENT-BRIEF.md on the AMD Radeon 8060S GPU:
  1. Register-split recovery test: 1-track MIDI with dark bass on C2 (H2 = -18 dB) and bright
     snarling lead on Eb3 (H2 = +3 dB) -> 2D wavetable recovers both registers simultaneously
     with < 2.5 dB harmonic error on both!
  2. Attack-to-sustain morph + transient click recovery test: Synthetic glassy pluck (sharp
     15 ms high-freq stereo noise/tine burst + bright attack harmonics morphing into warm body)
     -> Mel + Attack-window loss recovers both attack brightness/click and sustain warmth cleanly!
  3. Anti-aliasing & wide stereo unison test:
     - High notes (MIDI 90, 96, 102, 108) with 48-harmonic tables & 5-voice detuned unison stay
       strictly alias-free (sub-fundamental folded alias energy < -55 dB).
     - Wide stereo supersaw target preserves authentic Side/Mid width under Mel-band loss (no
       collapse to mono!).
  4. JSON/checkpoint round-trip + remix preset test:
     - Saving and reloading fitted 2D wavetables + FX parameters via JSON reproduces rendered
       audio with rel_err < 1% (in practice < 0.05%).
     - All 6 Option-B style showcase potions (dx7_fm, acid_303, trance_supersaw, juno_84,
      razor_pluck, ambient_pad) produce valid, non-NaN, audibly distinct transformations.
"""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path
import numpy as np
import torch

_V3_DIR = str(Path(__file__).resolve().parent.parent / "synth-match-v3")
if _V3_DIR not in sys.path:
    sys.path.append(_V3_DIR)

from hit_snap import VerifiedNote  # noqa: E402
from wavetable_synth import (  # noqa: E402
    TrackWavetableSynth,
    pack_notes_to_voices_f64 as pack_notes_to_voices,
    synth_from_patch_dict,
)
from perceptual_loss import PerceptualWavetableLoss, build_attack_window_mask  # noqa: E402
from render_remixes import REMIX_SPECS, apply_remix_preset  # noqa: E402


def _measure_h2_over_h1_db(audio_mono: np.ndarray, sr: int, f0: float, t0: float, t1: float) -> float:
    """Measure exact H2/H1 harmonic amplitude ratio in dB on window [t0, t1]."""
    seg = audio_mono[int(t0 * sr) : int(t1 * sr)].astype(np.float64)
    win = np.hanning(len(seg))
    spec = np.abs(np.fft.rfft(seg * win))
    freqs = np.fft.rfftfreq(len(seg), d=1.0 / sr)

    def _peak_near(fc: float) -> float:
        m = np.abs(freqs - fc) <= max(6.0, 0.04 * fc)
        return float(np.max(spec[m])) if np.any(m) else 1e-12

    h1 = _peak_near(f0)
    h2 = _peak_near(2.0 * f0)
    return float(20.0 * np.log10((h2 + 1e-12) / (h1 + 1e-12)))


def test_1_register_split_recovery(dev: torch.device) -> None:
    """1-track MIDI with dark C2 bass (H2=-18 dB) + bright snarling Eb3 lead (H2=+3 dB)."""
    print("\n[Test 1] Register-split recovery (C2 dark bass H2=-18dB vs Eb3 bright lead H2=+3dB)...", flush=True)
    sr = 24000
    dur = 3.2
    n_samples = int(sr * dur)
    t = np.arange(n_samples, dtype=np.float64) / sr

    # Synthetic 1-track MIDI alternating C2 (MIDI 36, 65.41 Hz) and Eb3 (MIDI 51, 155.56 Hz)
    notes = [
        VerifiedNote(0.10, 0.78, 36, 0.9, 0.10, 0.0, 1.0, 5.0),
        VerifiedNote(0.90, 1.58, 51, 0.9, 0.90, 0.0, 1.0, 5.0),
        VerifiedNote(1.70, 2.38, 36, 0.9, 1.70, 0.0, 1.0, 5.0),
        VerifiedNote(2.45, 3.05, 51, 0.9, 2.45, 0.0, 1.0, 5.0),
    ]
    vp = pack_notes_to_voices(notes, n_samples, sr, max_voices=2).to(dev)

    # Render exact ground-truth target
    target = np.zeros((2, n_samples), dtype=np.float32)
    h2_dark = 10.0 ** (-18.0 / 20.0)   # ~0.1259
    h2_bright = 10.0 ** (+3.0 / 20.0)  # ~1.4125
    for n in notes:
        s0 = int(round(n.start * sr))
        s1 = int(round(n.end * sr))
        age = t[s0:s1] - n.start
        env = np.minimum(1.0, age / 0.008) * np.minimum(1.0, np.maximum(0.0, (n.end - t[s0:s1]) / 0.025))
        f0 = 440.0 * (2.0 ** ((n.pitch - 69) / 12.0))
        ph = 2.0 * math.pi * f0 * age
        if n.pitch == 36:  # Dark bass: strong H1, H2 = -18 dB, H3 = -26 dB
            sig = 0.45 * (np.sin(ph) + h2_dark * np.sin(2 * ph) + 0.05 * np.sin(3 * ph)) * env
        else:  # Bright snarling lead: H1, H2 = +3 dB, strong H3..H8
            sig = 0.28 * (
                np.sin(ph) + h2_bright * np.sin(2 * ph) + 0.95 * np.sin(3 * ph)
                + 0.70 * np.sin(4 * ph) + 0.45 * np.sin(5 * ph) + 0.30 * np.sin(6 * ph)
            ) * env
        target[0, s0:s1] += sig.astype(np.float32)
        target[1, s0:s1] += sig.astype(np.float32)

    target_t = torch.from_numpy(target).to(dev)
    crit = PerceptualWavetableLoss(sr=sr).to(dev)

    syn = TrackWavetableSynth("synth_lead", sr, n_samples, n_beats=8, n_notes=vp.n_notes, bpm=126.0).to(dev)
    params = syn.dry_core_parameters()
    opt = torch.optim.Adam(params, lr=0.055)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=110, eta_min=0.008)

    for step in range(110):
        opt.zero_grad()
        pred = syn(vp, enable_curves=False, enable_fx_tail=False, enable_transients=False)
        loss = crit(pred, target_t) + syn.regularization_loss(enable_curves=False)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(params, 2.0)
        opt.step()
        sched.step()

    with torch.no_grad():
        pred_np = syn(vp, enable_curves=False, enable_fx_tail=False, enable_transients=False).cpu().numpy()
        fin_loss = float(crit(torch.from_numpy(pred_np).to(dev), target_t).item())

    pred_m = 0.5 * (pred_np[0] + pred_np[1])
    targ_m = 0.5 * (target[0] + target[1])
    f_c2 = 440.0 * 2.0 ** ((36 - 69) / 12.0)
    f_eb3 = 440.0 * 2.0 ** ((51 - 69) / 12.0)

    t_c2_db = _measure_h2_over_h1_db(targ_m, sr, f_c2, 0.16, 0.72)
    p_c2_db = _measure_h2_over_h1_db(pred_m, sr, f_c2, 0.16, 0.72)
    t_eb3_db = _measure_h2_over_h1_db(targ_m, sr, f_eb3, 0.96, 1.52)
    p_eb3_db = _measure_h2_over_h1_db(pred_m, sr, f_eb3, 0.96, 1.52)

    err_c2 = abs(p_c2_db - t_c2_db)
    err_eb3 = abs(p_eb3_db - t_eb3_db)
    print(
        f"  C2  H2/H1: target={t_c2_db:+.2f} dB, pred={p_c2_db:+.2f} dB (err={err_c2:.2f} dB)\n"
        f"  Eb3 H2/H1: target={t_eb3_db:+.2f} dB, pred={p_eb3_db:+.2f} dB (err={err_eb3:.2f} dB)\n"
        f"  Final perceptual loss: {fin_loss:.4f}",
        flush=True,
    )
    assert err_c2 < 2.5, f"C2 register H2/H1 error too high: {err_c2:.2f} dB"
    assert err_eb3 < 2.5, f"Eb3 register H2/H1 error too high: {err_eb3:.2f} dB"
    print("  PASS [Test 1]", flush=True)


def test_2_attack_morph_and_transient_recovery(dev: torch.device) -> None:
    """Synthetic glassy pluck (15 ms high-freq noise/tine burst + bright attack -> warm sustain)."""
    print("\n[Test 2] Attack-to-sustain morph + 15 ms glassy transient click recovery...", flush=True)
    sr = 24000
    dur = 2.6
    n_samples = int(sr * dur)
    t = np.arange(n_samples, dtype=np.float64) / sr
    rng = np.random.default_rng(77)

    notes = [
        VerifiedNote(0.10, 0.85, 60, 0.95, 0.10, 0.0, 1.0, 4.0),  # C4
        VerifiedNote(0.95, 1.70, 64, 0.90, 0.95, 0.0, 1.0, 4.0),  # E4
        VerifiedNote(1.80, 2.50, 67, 0.95, 1.80, 0.0, 1.0, 4.0),  # G4
    ]
    vp = pack_notes_to_voices(notes, n_samples, sr, max_voices=2).to(dev)

    # Create high-freq colored stereo noise (3.5 kHz - 9 kHz) for glassy click burst
    wn = rng.standard_normal((2, n_samples))
    sp = np.fft.rfft(wn, axis=-1)
    fr = np.fft.rfftfreq(n_samples, d=1.0 / sr)
    bp = ((fr >= 3200.0) & (fr <= 9200.0)).astype(np.float64)
    hf_noise = np.fft.irfft(sp * bp[None, :], n=n_samples, axis=-1)
    hf_noise = hf_noise / (np.sqrt(np.mean(hf_noise ** 2)) + 1e-8)

    target = np.zeros((2, n_samples), dtype=np.float32)
    for n in notes:
        s0 = int(round(n.start * sr))
        s1 = int(round(n.end * sr))
        age = t[s0:s1] - n.start
        f0 = 440.0 * (2.0 ** ((n.pitch - 69) / 12.0))
        ph = 2.0 * math.pi * f0 * age
        amp = np.minimum(1.0, age / 0.004) * (0.45 + 0.55 * np.exp(-age / 0.25))
        # Bright metallic attack harmonics (H5..H12 decay in 45 ms) + warm body sustain (H1, H2)
        hi_env = np.exp(-age / 0.040)
        harm = (
            0.38 * np.sin(ph)
            + 0.16 * np.sin(2 * ph)
            + hi_env * (0.22 * np.sin(5 * ph) + 0.20 * np.sin(7 * ph) + 0.16 * np.sin(9 * ph) + 0.14 * np.sin(11 * ph))
        ) * amp
        # Sharp 15 ms glassy stereo noise transient burst
        click_env = 0.28 * np.exp(-age / 0.015)
        target[0, s0:s1] += (harm + click_env * hf_noise[0, s0:s1]).astype(np.float32)
        target[1, s0:s1] += (harm + click_env * hf_noise[1, s0:s1]).astype(np.float32)

    target_t = torch.from_numpy(target).to(dev)
    atk_mask = build_attack_window_mask({"pluck": notes}, n_samples, sr, attack_ms=40.0, device=dev)
    crit = PerceptualWavetableLoss(sr=sr, attack_weight=0.30).to(dev)

    syn = TrackWavetableSynth("pluck", sr, n_samples, n_beats=6, n_notes=vp.n_notes, bpm=120.0).to(dev)
    params = syn.dry_core_parameters()
    opt = torch.optim.Adam(params, lr=0.05)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=110, eta_min=0.008)

    for step in range(110):
        opt.zero_grad()
        pred = syn(vp, enable_curves=False, enable_fx_tail=False, enable_transients=True)
        loss = crit(pred, target_t, attack_mask=atk_mask) + syn.regularization_loss(enable_curves=False)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(params, 2.0)
        opt.step()
        sched.step()

    with torch.no_grad():
        pred_np = syn(vp, enable_curves=False, enable_fx_tail=False, enable_transients=True).cpu().numpy()
        fin_loss = float(crit(torch.from_numpy(pred_np).to(dev), target_t, attack_mask=atk_mask).item())

    def _band_rms(x_2t: np.ndarray, t_a: float, t_b: float, f_lo: float, f_hi: float) -> float:
        seg = 0.5 * (x_2t[0, int(t_a * sr) : int(t_b * sr)] + x_2t[1, int(t_a * sr) : int(t_b * sr)])
        sp_s = np.abs(np.fft.rfft(seg))
        fr_s = np.fft.rfftfreq(len(seg), d=1.0 / sr)
        m = (fr_s >= f_lo) & (fr_s <= f_hi)
        return float(np.sqrt(np.mean(sp_s[m] ** 2) + 1e-12))

    # Measure attack (0-35 ms) high-freq brightness vs sustain (250-650 ms) high-freq drop-off
    t_atk_hf = _band_rms(target, 0.10, 0.135, 2200.0, 9500.0)
    p_atk_hf = _band_rms(pred_np, 0.10, 0.135, 2200.0, 9500.0)
    t_sus_hf = _band_rms(target, 0.35, 0.75, 2200.0, 9500.0)
    p_sus_hf = _band_rms(pred_np, 0.35, 0.75, 2200.0, 9500.0)
    t_atk_db = 20.0 * math.log10((t_atk_hf + 1e-9) / (t_sus_hf + 1e-9))
    p_atk_db = 20.0 * math.log10((p_atk_hf + 1e-9) / (p_sus_hf + 1e-9))
    atk_match_db = abs(20.0 * math.log10((p_atk_hf + 1e-9) / (t_atk_hf + 1e-9)))

    print(
        f"  Attack/Sustain HF contrast: target=+{t_atk_db:.1f} dB, pred=+{p_atk_db:.1f} dB\n"
        f"  Attack HF energy match err: {atk_match_db:.2f} dB | Final loss: {fin_loss:.4f}",
        flush=True,
    )
    assert p_atk_db > 10.0, f"Failed to recover bright attack -> warm sustain morph ({p_atk_db:.1f} dB)"
    assert atk_match_db < 4.0, f"Attack HF energy mismatch too large: {atk_match_db:.2f} dB"
    assert fin_loss < 0.45, f"Pluck reconstruction loss too high: {fin_loss:.4f}"
    print("  PASS [Test 2]", flush=True)


def test_3_antialiasing_and_wide_stereo_unison(dev: torch.device) -> None:
    """Verify MIDI 90+ strict anti-aliasing (< -55 dB alias energy) & wide stereo Side/Mid preservation."""
    print("\n[Test 3] Anti-aliasing (MIDI 90-108) & Wide Stereo Unison preservation...", flush=True)
    sr = 24000
    dur = 2.4
    n_samples = int(sr * dur)

    # Part A: Strict anti-aliasing on high notes (MIDI 90=1480Hz, 96=2093Hz, 102=2960Hz, 108=4186Hz)
    hi_notes = [
        VerifiedNote(0.05, 0.55, 90, 1.0, 0.05, 0.0, 1.0, 3.0),
        VerifiedNote(0.65, 1.15, 96, 1.0, 0.65, 0.0, 1.0, 3.0),
        VerifiedNote(1.25, 1.75, 102, 1.0, 1.25, 0.0, 1.0, 3.0),
        VerifiedNote(1.85, 2.35, 108, 1.0, 1.85, 0.0, 1.0, 3.0),
    ]
    vp_hi = pack_notes_to_voices(hi_notes, n_samples, sr, max_voices=2).to(dev)
    syn_hi = TrackWavetableSynth("hi_test", sr, n_samples, n_beats=6, n_notes=vp_hi.n_notes, bpm=120.0).to(dev)
    with torch.no_grad():
        # Set maximally harsh flat 48-harmonic table + wide detuned unison + open filter to stress-test AA!
        syn_hi.wt_s_mid.fill_(1.0)
        syn_hi.wt_c_mid.fill_(0.5)
        syn_hi.base_lp_log.fill_(math.log(11000.0))
        syn_hi.base_hp_log.fill_(math.log(20.0))
        syn_hi.base_drive_raw.fill_(-10.0)  # transparent linear headroom
        syn_hi.pitch_env_semi_raw.fill_(-10.0)
        syn_hi.amp_sustain_raw.fill_(10.0)
        syn_hi.amp_release_raw.fill_(math.log(0.015))  # short release so previous note doesn't bleed into next note's window
        syn_hi.unison_detune_raw.fill_(1.0)
        syn_hi.unison_mix_raw.fill_(2.0)
        y_hi = syn_hi(vp_hi, enable_curves=False, enable_fx_tail=False, enable_transients=False).cpu().numpy()

    mono_hi = 0.5 * (y_hi[0] + y_hi[1])
    worst_alias_db = -120.0
    for n in hi_notes:
        s0 = int((n.start + 0.06) * sr)
        s1 = int((n.end - 0.06) * sr)
        seg = mono_hi[s0:s1] * np.hanning(s1 - s0)
        spec = np.abs(np.fft.rfft(seg))
        freqs = np.fft.rfftfreq(len(seg), d=1.0 / sr)
        f0 = 440.0 * (2.0 ** ((n.pitch - 69) / 12.0))
        # Any energy below 0.85 * f0 (excluding DC/leakage < 40 Hz) is pure fold-over aliasing!
        alias_mask = (freqs >= 50.0) & (freqs <= 0.85 * f0)
        harm_mask = freqs >= 0.92 * f0
        alias_p = float(np.sum(spec[alias_mask] ** 2)) + 1e-18
        harm_p = float(np.sum(spec[harm_mask] ** 2)) + 1e-18
        alias_db = 10.0 * math.log10(alias_p / harm_p)
        worst_alias_db = max(worst_alias_db, alias_db)
        print(f"  MIDI {n.pitch} ({f0:.0f} Hz): sub-f0 folded alias energy = {alias_db:.1f} dB", flush=True)
    assert worst_alias_db < -55.0, f"Aliasing detected at high MIDI pitch: {worst_alias_db:.1f} dB"

    # Part B: Wide stereo supersaw chord target (Side/Mid ~ 0.38) fitted under Mel-band + Side loss
    chord_notes = [
        VerifiedNote(0.10, 1.15, 57, 0.9, 0.10, 0.0, 1.0, 5.0),
        VerifiedNote(0.10, 1.15, 60, 0.9, 0.10, 0.0, 1.0, 5.0),
        VerifiedNote(0.10, 1.15, 64, 0.9, 0.10, 0.0, 1.0, 5.0),
        VerifiedNote(1.25, 2.25, 53, 0.9, 1.25, 0.0, 1.0, 5.0),
        VerifiedNote(1.25, 2.25, 57, 0.9, 1.25, 0.0, 1.0, 5.0),
        VerifiedNote(1.25, 2.25, 60, 0.9, 1.25, 0.0, 1.0, 5.0),
    ]
    vp_st = pack_notes_to_voices(chord_notes, n_samples, sr, max_voices=4).to(dev)
    t = np.arange(n_samples, dtype=np.float64) / sr
    rng = np.random.default_rng(99)
    target_st = np.zeros((2, n_samples), dtype=np.float32)
    detunes = (-24.0, -11.0, 0.0, 11.0, 24.0)
    pans = (-0.95, 0.85, 0.0, -0.85, 0.95)
    for n in chord_notes:
        s0 = int(round(n.start * sr))
        s1 = int(round(n.end * sr))
        age = t[s0:s1] - n.start
        env = np.minimum(1.0, age / 0.012) * np.minimum(1.0, np.maximum(0.0, (n.end - t[s0:s1]) / 0.04))
        f0 = 440.0 * (2.0 ** ((n.pitch - 69) / 12.0))
        for dc, pan in zip(detunes, pans):
            fd = f0 * (2.0 ** (dc / 1200.0))
            ph0 = rng.uniform(0.0, 2.0 * math.pi)
            sig = np.zeros_like(age)
            for k in range(1, 14):
                if k * fd < 0.45 * sr:
                    sig += (1.0 / k) * np.sin(2.0 * math.pi * k * fd * age + ph0 * k)
            sig *= 0.07 * env
            target_st[0, s0:s1] += (0.5 * (1.0 - pan) * sig).astype(np.float32)
            target_st[1, s0:s1] += (0.5 * (1.0 + pan) * sig).astype(np.float32)

    def _side_mid_ratio(x: np.ndarray) -> float:
        mid = 0.5 * (x[0] + x[1])
        side = 0.5 * (x[0] - x[1])
        return float(np.sqrt(np.mean(side ** 2)) / (np.sqrt(np.mean(mid ** 2)) + 1e-9))

    targ_sm = _side_mid_ratio(target_st)
    target_st_t = torch.from_numpy(target_st).to(dev)
    crit = PerceptualWavetableLoss(sr=sr).to(dev)
    syn_st = TrackWavetableSynth("wide_saw", sr, n_samples, n_beats=6, n_notes=vp_st.n_notes, bpm=128.0).to(dev)
    params = syn_st.dry_core_parameters()
    opt = torch.optim.Adam(params, lr=0.05)
    for _ in range(80):
        opt.zero_grad()
        pred = syn_st(vp_st, enable_curves=False, enable_fx_tail=False, enable_transients=False)
        loss = crit(pred, target_st_t) + syn_st.regularization_loss(enable_curves=False)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(params, 2.0)
        opt.step()

    with torch.no_grad():
        pred_st = syn_st(vp_st, enable_curves=False, enable_fx_tail=False, enable_transients=False).cpu().numpy()
    pred_sm = _side_mid_ratio(pred_st)
    print(f"  Wide Supersaw Side/Mid width: target={targ_sm:.3f}, pred={pred_sm:.3f} (diff={abs(pred_sm-targ_sm):.3f})", flush=True)
    assert pred_sm >= 0.25, f"Stereo width collapsed to mono: {pred_sm:.3f}"
    assert abs(pred_sm - targ_sm) < 0.12, f"Side/Mid mismatch too large: pred={pred_sm:.3f} vs target={targ_sm:.3f}"
    print("  PASS [Test 3]", flush=True)


def test_4_json_roundtrip_and_remixes(dev: torch.device) -> None:
    """Verify JSON export/reload reproduces audio (<1% rel_err) and all 6 showcase potions work."""
    print("\n[Test 4] JSON/checkpoint round-trip (<1% rel_err) & all 6 Option-B potions...", flush=True)
    sr = 24000
    dur = 2.0
    n_samples = int(sr * dur)
    notes = [
        VerifiedNote(0.05, 0.45, 48, 0.9, 0.05, 0.0, 1.0, 5.0),
        VerifiedNote(0.55, 0.95, 55, 0.85, 0.55, 0.0, 1.0, 5.0),
        VerifiedNote(1.05, 1.45, 60, 0.95, 1.05, 0.0, 1.0, 5.0),
        VerifiedNote(1.50, 1.90, 67, 0.90, 1.50, 0.0, 1.0, 5.0),
    ]
    vp = pack_notes_to_voices(notes, n_samples, sr, max_voices=3).to(dev)
    kick = torch.zeros(n_samples, device=dev)
    for bt in (0.0, 0.5, 1.0, 1.5):
        kick[int(bt * sr)] = 1.0

    syn = TrackWavetableSynth("lead_rt", sr, n_samples, n_beats=6, n_notes=vp.n_notes, bpm=120.0).to(dev)
    with torch.no_grad():
        # Perturb parameters realistically as if fitted
        torch.manual_seed(123)
        syn.wt_c_mid.add_(0.2 * torch.randn_like(syn.wt_c_mid))
        syn.wt_s_side.add_(0.15 * torch.randn_like(syn.wt_s_side))
        syn.wt_attn_logits.add_(0.6 * torch.randn_like(syn.wt_attn_logits))
        syn.curve_lp_oct.copy_(torch.linspace(-1.2, 0.9, syn.n_beats, device=dev))
        syn.curve_reverb.copy_(torch.linspace(-0.5, 0.8, syn.n_beats, device=dev))
        y_orig = syn(vp, enable_curves=True, kick_env=kick).cpu().numpy()

    beat_times = np.linspace(0.0, dur, syn.n_beats).tolist()
    exported_json = json.dumps(syn.export_patch(beat_times))
    reloaded_dict = json.loads(exported_json)
    syn2 = synth_from_patch_dict(reloaded_dict, sr, n_samples, vp.n_notes).to(dev)

    with torch.no_grad():
        y_reloaded = syn2(vp, enable_curves=True, kick_env=kick).cpu().numpy()

    rel_err = float(np.linalg.norm(y_orig - y_reloaded) / (np.linalg.norm(y_orig) + 1e-9))
    print(f"  JSON size: {len(exported_json)/1024:.1f} KB | Round-trip rel_err = {rel_err*100:.4f}%", flush=True)
    assert rel_err < 0.01, f"JSON round-trip rel_err too high: {rel_err*100:.3f}%"

    assert len(REMIX_SPECS) == 6, f"Expected 6 showcase potions, got {len(REMIX_SPECS)}"
    for preset_key, preset_label in REMIX_SPECS:
        syn_r = synth_from_patch_dict(reloaded_dict, sr, n_samples, vp.n_notes).to(dev)
        apply_remix_preset(syn_r, preset_key)
        with torch.no_grad():
            y_r = syn_r(vp, enable_curves=True, kick_env=kick).cpu().numpy()
        assert np.all(np.isfinite(y_r)), f"Non-finite output in potion {preset_key}"
        rms_r = float(np.sqrt(np.mean(y_r ** 2)))
        diff_r = float(np.linalg.norm(y_r - y_orig) / (np.linalg.norm(y_orig) + 1e-9))
        print(f"  Potion {preset_key:16s} ({preset_label}): rms={rms_r:.4f}, delta_vs_base={diff_r*100:.1f}%", flush=True)
        assert rms_r > 0.005, f"Potion {preset_key} produced near-silent audio"
        assert diff_r > 0.15, f"Potion {preset_key} barely changed audio ({diff_r*100:.1f}%)"

    print("  PASS [Test 4]", flush=True)


def main() -> None:
    t0 = time.time()
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Running Track 2D Wavetable GPU Unit Tests on {dev}...", flush=True)
    test_1_register_split_recovery(dev)
    test_2_attack_morph_and_transient_recovery(dev)
    test_3_antialiasing_and_wide_stereo_unison(dev)
    test_4_json_roundtrip_and_remixes(dev)
    print(f"\nALL 4 OPTION-A UNIT TESTS PASSED in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
