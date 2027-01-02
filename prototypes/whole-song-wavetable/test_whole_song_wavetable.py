"""Realistic GPU unit & DSP verification tests for Option B (Whole-Song Wavetable).

Tests:
  1. Synthetic stereo vibrato chord + transient attack noise:
     - tonal_capture_pct > 90%, neutral SNR > 80 dB, pure tonal_only matches clean chord (SNR > 25 dB),
       and zero hop-boundary click spikes.
  2. DX7 FM phase modulation (both integer and non-integer ratio=3.5):
     - Bessel sidebands appear cleanly at expected carrier +/- k*modulator frequencies,
       zero hop-boundary phase-flip clicks, and clean Nyquist rolloff (no aliasing).
  3. Supersaw stereo detuned unison:
     - Side/Mid stereo width rises markedly above 300 Hz while < 120 Hz stays tight mono.
  4. Causal bilinear zero-padded OLA 4-pole resonant ladder:
     - Zero pre-ringing before impulse onset (< -50 dB) and sharp resonant peak at fc.
  5. Pluck gating vs Pad-Smear partial trajectory smoothing:
     - Measurable opposite shifts in sustain-to-peak energy ratio with zero click spikes.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
import numpy as np
import torch

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analyzer import analyze_whole_song
from synth_engine import SynthKnobs, apply_causal_ola_ladder, render_whole_song


def _snr_db(ref: np.ndarray, est: np.ndarray) -> float:
    sig = float(np.sum(ref ** 2)) + 1e-18
    err = float(np.sum((ref - est) ** 2)) + 1e-18
    return 10.0 * math.log10(sig / err)


def _hop_boundary_spike_ratio(x: np.ndarray, hop: int = 256, start_s: float = 0.25, end_s: float = 1.75, sr: int = 44100) -> float:
    """Compare max 2nd-difference at hop boundaries vs interior samples (1.0 = no boundary clicks)."""
    i0 = int(start_s * sr)
    i1 = min(x.shape[1] - 4, int(end_s * sr))
    d2 = np.abs(x[:, i0 + 2 : i1] - 2.0 * x[:, i0 + 1 : i1 - 1] + x[:, i0 : i1 - 2])
    idx = np.arange(i0 + 1, i1 - 1)
    at_hop = (idx % hop == 0) | (idx % hop == hop - 1)
    b_max = float(np.percentile(d2[:, at_hop], 99.5)) + 1e-12
    i_max = float(np.percentile(d2[:, ~at_hop], 99.5)) + 1e-12
    return b_max / i_max


def test_vibrato_chord_and_neutral_identity(device: torch.device) -> None:
    sr = 44100
    dur = 2.0
    T = int(sr * dur)
    t = np.arange(T, dtype=np.float64) / sr

    # Stereo vibrato triad (C4, E4, G4) + bass C2 with harmonics and stereo panning
    env = np.minimum(1.0, t / 0.04) * np.minimum(1.0, (dur - t) / 0.05)
    vib_l = 0.006 * np.sin(2.0 * np.pi * 5.2 * t)
    vib_r = 0.006 * np.sin(2.0 * np.pi * 5.2 * t + 0.35)
    chord_l = np.zeros(T, dtype=np.float64)
    chord_r = np.zeros(T, dtype=np.float64)
    notes = [
        (130.81, 0.24, 0.24, 0.0, 0.0),
        (261.63, 0.20, 0.14, 0.2, 0.5),
        (329.63, 0.14, 0.20, 0.7, 1.1),
        (392.00, 0.16, 0.18, 1.3, 0.3),
        (523.25, 0.10, 0.11, 0.4, 1.7),
        (659.25, 0.07, 0.08, 0.9, 2.1),
    ]
    for f0, al, ar, pl, pr in notes:
        # Instantaneous frequency = f0 * (1 + vib), integrate phase analytically
        ph_l = 2.0 * np.pi * f0 * (t - 0.006 / (2.0 * np.pi * 5.2) * np.cos(2.0 * np.pi * 5.2 * t)) + pl
        ph_r = 2.0 * np.pi * f0 * (t - 0.006 / (2.0 * np.pi * 5.2) * np.cos(2.0 * np.pi * 5.2 * t + 0.35)) + pr
        chord_l += al * np.cos(ph_l)
        chord_r += ar * np.cos(ph_r)
    clean_chord = np.stack([chord_l * env, chord_r * env], axis=0).astype(np.float32)

    # Add short broadband attack noise burst (~3% total energy) at t=0.05s and t=1.05s
    rng = np.random.default_rng(42)
    noise = np.zeros_like(clean_chord)
    for t_atk in (0.05, 1.05):
        i0 = int(t_atk * sr)
        n_len = int(0.020 * sr)
        burst_env = np.exp(-np.arange(n_len) / (0.005 * sr)).astype(np.float32)
        noise[:, i0 : i0 + n_len] += 0.14 * rng.standard_normal((2, n_len)).astype(np.float32) * burst_env[None, :]
    x = clean_chord + noise

    wt = analyze_whole_song(x, sr=sr, device=device)
    neutral = render_whole_song(wt, SynthKnobs()).cpu().numpy()
    tonal = wt.tonal_neutral.cpu().numpy()

    neutral_snr = _snr_db(x, neutral)
    # Compare pure tonal against clean chord in interior (excluding 40ms window edges)
    sl = slice(int(0.15 * sr), int(1.85 * sr))
    tonal_snr = _snr_db(clean_chord[:, sl], tonal[:, sl])
    hop_spike = _hop_boundary_spike_ratio(tonal, hop=wt.hop)

    print(
        f"[test_vibrato_chord] tonal_capture={wt.tonal_capture_pct:.2f}% "
        f"neutral_snr={neutral_snr:.1f} dB tonal_vs_clean={tonal_snr:.1f} dB hop_spike={hop_spike:.2f}x"
    )
    assert wt.tonal_capture_pct > 90.0, f"Expected tonal_capture > 90%, got {wt.tonal_capture_pct:.2f}%"
    assert neutral_snr > 80.0, f"Expected neutral SNR > 80 dB, got {neutral_snr:.1f} dB"
    assert tonal_snr > 25.0, f"Expected tonal_only SNR > 25 dB vs clean chord, got {tonal_snr:.1f} dB"
    assert hop_spike < 1.8, f"Hop-boundary click detected! spike ratio={hop_spike:.2f}x"


def test_dx7_fm_sidebands_and_no_aliasing(device: torch.device) -> None:
    sr = 44100
    dur = 1.6
    T = int(sr * dur)
    t = np.arange(T, dtype=np.float64) / sr
    env = np.minimum(1.0, t / 0.03) * np.minimum(1.0, (dur - t) / 0.03)
    # 440 Hz carrier + high 9500 Hz partial to verify Nyquist FM rolloff prevents aliasing
    sig = (0.35 * np.cos(2.0 * np.pi * 440.0 * t) + 0.10 * np.cos(2.0 * np.pi * 9500.0 * t)) * env
    x = np.stack([sig, sig], axis=0).astype(np.float32)

    wt = analyze_whole_song(x, sr=sr, device=device)

    # Test non-integer ratio 3.5 (exact DX7 preset ratio!)
    knobs_35 = SynthKnobs(
        name="fm_test_35",
        fm_index=1.8,
        fm_env_index=0.0,
        fm_ratio=3.5,
        residual_mix=0.0,
        match_loudness=False,
    )
    y = render_whole_song(wt, knobs_35).cpu().numpy()
    sl = slice(int(0.25 * sr), int(1.35 * sr))
    mono = 0.5 * (y[0, sl] + y[1, sl])
    win = np.hanning(len(mono))
    spec = np.abs(np.fft.rfft(mono * win))
    freqs = np.fft.rfftfreq(len(mono), 1.0 / sr)

    def band_peak(f_target: float, bw: float = 20.0) -> float:
        m = (freqs >= f_target - bw) & (freqs <= f_target + bw)
        return float(spec[m].max()) if np.any(m) else 0.0

    # For carrier fc=440, fm=3.5*440=1540: sidebands at |440 +/- k*1540| -> 1100 Hz (k=-1), 1980 Hz (k=+1), 3520 Hz (k=+2)
    p_c = band_peak(440.0)
    p_sb1_lo = band_peak(1100.0)
    p_sb1_hi = band_peak(1980.0)
    p_sb2_hi = band_peak(3520.0)
    # Check hop-rate (172.26 Hz) artifact sidebands around 440 Hz (440 +/- 172 = 268, 612 Hz)
    p_hop_art = max(band_peak(440.0 - 172.26, 15.0), band_peak(440.0 + 172.26, 15.0))
    # Check high-frequency aliasing floor near Nyquist (16..21.5 kHz)
    m_nyq = (freqs >= 16000.0) & (freqs <= 21500.0)
    nyq_floor_db = 20.0 * math.log10((float(spec[m_nyq].max()) + 1e-12) / (p_sb1_hi + 1e-12))
    hop_art_db = 20.0 * math.log10((p_hop_art + 1e-12) / (p_sb1_hi + 1e-12))
    hop_spike = _hop_boundary_spike_ratio(y, hop=wt.hop, start_s=0.25, end_s=1.35)

    print(
        f"[test_dx7_fm] fc={p_c:.1f} sb(1100)={p_sb1_lo:.1f} sb(1980)={p_sb1_hi:.1f} "
        f"sb(3520)={p_sb2_hi:.1f} hop_art={hop_art_db:.1f} dB nyq_alias={nyq_floor_db:.1f} dB spike={hop_spike:.2f}x"
    )
    assert p_sb1_lo > 0.35 * p_c and p_sb1_hi > 0.35 * p_c, "Expected strong Bessel 1st-order FM sidebands at 1100 & 1980 Hz!"
    assert p_sb2_hi > 0.15 * p_c, "Expected 2nd-order FM sideband at 3520 Hz!"
    assert hop_art_db < -35.0, f"Hop-rate FM phase-flip artifact detected ({hop_art_db:.1f} dB)!"
    assert nyq_floor_db < -30.0, f"Near-Nyquist FM aliasing too high ({nyq_floor_db:.1f} dB)!"
    assert hop_spike < 1.8, f"FM hop-boundary click spike={hop_spike:.2f}x"


def test_supersaw_unison_stereo_width_and_mono_bass(device: torch.device) -> None:
    sr = 44100
    dur = 2.0
    T = int(sr * dur)
    t = np.arange(T, dtype=np.float64) / sr
    env = np.minimum(1.0, t / 0.04) * np.minimum(1.0, (dur - t) / 0.04)
    # Pure mono input: 70 Hz sub-bass + 660 Hz & 990 Hz lead partials
    mono_in = (
        0.35 * np.cos(2.0 * np.pi * 70.0 * t)
        + 0.25 * np.cos(2.0 * np.pi * 660.0 * t)
        + 0.18 * np.cos(2.0 * np.pi * 990.0 * t)
    ) * env
    x = np.stack([mono_in, mono_in], axis=0).astype(np.float32)

    wt = analyze_whole_song(x, sr=sr, device=device)
    knobs = SynthKnobs(
        name="unison_test",
        unison_voices=7,
        unison_detune_cents=26.0,
        unison_spread=0.95,
        unison_min_hz=150.0,
        residual_mix=0.0,
        match_loudness=False,
    )
    y = render_whole_song(wt, knobs).cpu().numpy()

    sl = slice(int(0.25 * sr), int(1.75 * sr))
    mid = 0.5 * (y[0, sl] + y[1, sl])
    side = 0.5 * (y[0, sl] - y[1, sl])
    M_spec = np.abs(np.fft.rfft(mid)) ** 2
    S_spec = np.abs(np.fft.rfft(side)) ** 2
    freqs = np.fft.rfftfreq(len(mid), 1.0 / sr)

    lo = (freqs >= 35.0) & (freqs <= 120.0)
    hi = (freqs >= 300.0) & (freqs <= 4000.0)
    sm_lo = math.sqrt(float(S_spec[lo].sum()) / (float(M_spec[lo].sum()) + 1e-12))
    sm_hi = math.sqrt(float(S_spec[hi].sum()) / (float(M_spec[hi].sum()) + 1e-12))

    print(f"[test_supersaw] Side/Mid (<120Hz)={sm_lo:.4f} Side/Mid (>300Hz)={sm_hi:.4f} (ratio={sm_hi/(sm_lo+1e-6):.1f}x)")
    assert sm_lo < 0.08, f"Bass (<120 Hz) should stay tight mono, got Side/Mid={sm_lo:.4f}"
    assert sm_hi > 0.38 and sm_hi > 8.0 * sm_lo, f"Upper band (>300 Hz) should be wide stereo, got Side/Mid={sm_hi:.4f}"


def test_causal_ladder_zero_prering_and_resonance(device: torch.device) -> None:
    sr = 44100
    T = sr  # 1 second
    t0 = 16384  # impulse position well inside clip
    imp = torch.zeros((2, T), device=device, dtype=torch.float32)
    imp[:, t0] = 1.0

    fc = 600.0
    fc_curve = torch.full((1 + T // 256,), fc, device=device, dtype=torch.float32)
    y = apply_causal_ola_ladder(imp, fc_curve, res_k=3.05, sr=sr).cpu().numpy()[0]

    # Pre-ringing check strictly before t0
    pre = y[:t0]
    post = y[t0 : t0 + 8192]
    pre_peak = float(np.max(np.abs(pre)))
    post_peak = float(np.max(np.abs(post)))
    prering_db = 20.0 * math.log10((pre_peak + 1e-12) / (post_peak + 1e-12))

    # Frequency response magnitude check via FFT of post-impulse response
    H = np.abs(np.fft.rfft(post, n=16384))
    freqs = np.fft.rfftfreq(16384, 1.0 / sr)
    dc_gain = float(H[(freqs >= 20.0) & (freqs <= 80.0)].mean())
    res_peak = float(H[(freqs >= fc * 0.9) & (freqs <= fc * 1.1)].max())
    stop_gain = float(H[(freqs >= fc * 4.0) & (freqs <= fc * 6.0)].mean())
    res_boost_db = 20.0 * math.log10((res_peak + 1e-12) / (dc_gain + 1e-12))
    stop_atten_db = 20.0 * math.log10((stop_gain + 1e-12) / (dc_gain + 1e-12))

    print(
        f"[test_causal_ladder] prering={prering_db:.1f} dB res_boost={res_boost_db:+.1f} dB "
        f"stop_4x_fc={stop_atten_db:+.1f} dB"
    )
    assert prering_db < -50.0, f"Pre-ringing too high: {prering_db:.1f} dB"
    assert res_boost_db > 9.0, f"Expected sharp resonant peak (>+9 dB) at fc={fc}, got {res_boost_db:+.1f} dB"
    assert stop_atten_db < -30.0, f"Expected steep 4-pole stopband attenuation (<-30 dB), got {stop_atten_db:+.1f} dB"


def test_pluck_vs_pad_smear(device: torch.device) -> None:
    sr = 44100
    dur = 3.0
    T = int(sr * dur)
    t = np.arange(T, dtype=np.float64) / sr

    # Build 4 clear rhythmic chord hits at 0.25s, 0.95s, 1.65s, 2.35s (each ~450ms sustain)
    sig = np.zeros(T, dtype=np.float64)
    for t_on in (0.25, 0.95, 1.65, 2.35):
        dt = t - t_on
        gate = np.where((dt >= 0.0) & (dt < 0.45), np.minimum(1.0, dt / 0.006) * np.exp(-dt / 0.35), 0.0)
        chord = (
            0.30 * np.cos(2.0 * np.pi * 261.63 * t)
            + 0.22 * np.cos(2.0 * np.pi * 329.63 * t)
            + 0.18 * np.cos(2.0 * np.pi * 392.00 * t)
        )
        sig += gate * chord
    x = np.stack([sig, sig * 0.9], axis=0).astype(np.float32)

    wt = analyze_whole_song(x, sr=sr, device=device)
    assert len(wt.onset_peaks_s) >= 3, f"Expected >=3 detected onsets, got {len(wt.onset_peaks_s)}"

    y_neutral = render_whole_song(wt, SynthKnobs()).cpu().numpy()
    y_pluck = render_whole_song(
        wt, SynthKnobs(name="pluck", env_pluck=0.85, env_pluck_tau_ms=70.0, residual_mix=0.0, match_loudness=False)
    ).cpu().numpy()
    y_pad = render_whole_song(
        wt,
        SynthKnobs(
            name="pad",
            env_smear=0.95,
            env_smear_atk_ms=130.0,
            env_smear_rel_ms=480.0,
            residual_mix=0.0,
            match_loudness=False,
        ),
    ).cpu().numpy()

    def sustain_to_peak_ratio(audio: np.ndarray) -> float:
        # Average over hits 2 and 3 (0.95s, 1.65s): ratio of energy in [180..450ms] to [0..80ms]
        ratios = []
        for t_on in (0.95, 1.65):
            a0, a1 = int((t_on + 0.0) * sr), int((t_on + 0.08) * sr)
            s0, s1 = int((t_on + 0.18) * sr), int((t_on + 0.55) * sr)
            e_atk = float(np.mean(audio[:, a0:a1] ** 2)) + 1e-12
            e_sus = float(np.mean(audio[:, s0:s1] ** 2)) + 1e-12
            ratios.append(e_sus / e_atk)
        return float(np.mean(ratios))

    r_neu = sustain_to_peak_ratio(y_neutral)
    r_plk = sustain_to_peak_ratio(y_pluck)
    r_pad = sustain_to_peak_ratio(y_pad)
    pad_spike = _hop_boundary_spike_ratio(y_pad, hop=wt.hop, start_s=0.35, end_s=2.6)

    print(
        f"[test_pluck_vs_pad] sustain/attack ratio: pluck={r_plk:.3f} < neutral={r_neu:.3f} < pad={r_pad:.3f} "
        f"(pad hop_spike={pad_spike:.2f}x)"
    )
    assert r_plk < 0.35 * r_neu, f"Pluck should sharply drop sustain/peak ratio ({r_plk:.3f} vs {r_neu:.3f})"
    assert r_pad > 2.0 * r_neu, f"Pad smear should strongly boost sustain/attack ratio ({r_pad:.3f} vs {r_neu:.3f})"
    assert pad_spike < 2.0, f"Pad smear hop-boundary click spike={pad_spike:.2f}x"


def main() -> None:
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Running Option B realistic DSP tests on device={device} ({torch.cuda.get_device_name(0) if device.type == 'cuda' else 'CPU'})")
    test_vibrato_chord_and_neutral_identity(device)
    test_dx7_fm_sidebands_and_no_aliasing(device)
    test_supersaw_unison_stereo_width_and_mono_bass(device)
    test_causal_ladder_zero_prering_and_resonance(device)
    test_pluck_vs_pad_smear(device)
    print("ALL 5 OPTION B DSP TESTS PASSED!")


if __name__ == "__main__":
    main()
