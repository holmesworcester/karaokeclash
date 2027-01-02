"""Whole-Song Partial-Level Synthesizer & Studio FX Rack (GPU PyTorch).

Takes a WholeSongWavetable (continuous tracked sinusoidal partials + exact residual +
real melodic onset envelopes + kick envelope + measured BPM) and applies real synth-level
transformations DIRECTLY inside the partial oscillator bank before a causal 4-pole resonant
ladder filter and tempo-synced stereo FX bus.

Neutral guarantee: with default SynthKnobs(), output == orig_melodic bit-for-bit!
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math
import torch
import torch.nn.functional as F

from analyzer import TrackPass, WholeSongWavetable


@dataclass
class SynthKnobs:
    """Meaningful musical synthesizer controls over the whole-song wavetable."""
    name: str = "neutral"
    description: str = "Neutral resynthesis (exact transparent match to original)"

    # 1. Partial-level DX7 FM phase modulation
    fm_index: float = 0.0           # base FM depth (0..3.5)
    fm_env_index: float = 0.0       # onset-enveloped FM attack bite (0..4.0)
    fm_ratio: float = 2.0           # modulator/carrier ratio (1, 2, 3, 3.5, 7)

    # 2. Partial-level multi-voice supersaw detuned unison
    unison_voices: int = 1          # 1, 3, 5, or 7 voices
    unison_detune_cents: float = 0.0  # total spread in cents (0..35)
    unison_spread: float = 0.0      # stereo pan spread (0..1)
    unison_min_hz: float = 145.0    # keep sub-bass tight mono below this freq

    # 3. Partial-level harmonic & octave morph
    harm_odd_mix: float = 0.0       # add bandlimited 3rd + 5th harmonics (hollow/square/acid) (0..1)
    harm_even_mix: float = 0.0      # add bandlimited 2nd harmonic warmth (0..1)
    sub_octave_mix: float = 0.0     # add phase-locked 0.5x sub-octave on f < 230 Hz (0..0.9)
    shimmer_octave_mix: float = 0.0 # add 2x shimmer octave on f in [220, 4500] Hz (0..0.8)
    spectral_tilt_db: float = 0.0   # per-partial brightness tilt (-12..+12 dB around 1 kHz)
    pitch_shift_semi: float = 0.0   # transpose all partials (-12..+12 semitones)

    # 4. Partial-trajectory envelope sculpting (pluck vs ambient pad smear!)
    env_pluck: float = 0.0          # staccato onset gating (0..1)
    env_pluck_tau_ms: float = 95.0  # decay time for pluck gate
    env_smear: float = 0.0          # pad attack/release smoothing on partial trajectories (0..1)
    env_smear_atk_ms: float = 95.0
    env_smear_rel_ms: float = 420.0

    # 5. Residual blend
    residual_mix: float = 1.0       # 1.0 = full original residual; 0.0 = pure partial synth
    residual_attack_only: bool = False  # if True, keep only sharp 0..30ms transient clicks of residual

    # 6. Causal 4-pole resonant ladder LP + HP + saturation drive
    lp_hz: float = 22000.0          # base cutoff Hz (>= 20000 disables LP)
    lp_res: float = 0.0             # ladder resonance k in [0.0, 3.25]
    lp_env_oct: float = 0.0         # onset envelope -> cutoff modulation in octaves (-3..+4)
    lp_lfo_oct: float = 0.0         # tempo-synced LFO -> cutoff modulation in octaves (0..3)
    lp_lfo_beats: float = 4.0       # LFO period in beats (e.g. 0.5, 2.0, 4.0, 8.0)
    hp_hz: float = 0.0              # high-pass cutoff Hz (0 disables)
    drive: float = 0.0              # warm analog soft-clip drive (0..4.0)

    # 7. Master groove & stereo space bus
    sidechain_depth: float = 0.0    # kick-locked ducking depth (0..0.9)
    sidechain_rel_ms: float = 135.0
    delay_mix: float = 0.0          # tempo-synced ping-pong delay wet mix (0..0.6)
    delay_beats: float = 0.75       # 0.75 = dotted 8th, 0.5 = 8th
    delay_feedback: float = 0.38
    delay_lp_hz: float = 4200.0
    reverb_mix: float = 0.0         # lush stereo hall/plate reverb wet mix (0..0.65)
    reverb_decay_s: float = 2.0     # decay time up to 3.4s
    reverb_bright: float = 0.55     # 0=dark warm, 1=bright glossy hall
    reverb_predelay_ms: float = 22.0
    stereo_width: float = 1.0       # 1.0 = neutral, >1 widens Side, <1 narrows
    match_loudness: bool = True     # match RMS gently to original melodic stem for fair A/B

    def is_neutral(self) -> bool:
        return (
            self.fm_index == 0.0
            and self.fm_env_index == 0.0
            and self.unison_voices <= 1
            and self.unison_detune_cents == 0.0
            and self.harm_odd_mix == 0.0
            and self.harm_even_mix == 0.0
            and self.sub_octave_mix == 0.0
            and self.shimmer_octave_mix == 0.0
            and self.spectral_tilt_db == 0.0
            and self.pitch_shift_semi == 0.0
            and self.env_pluck == 0.0
            and self.env_smear == 0.0
            and self.residual_mix == 1.0
            and not self.residual_attack_only
            and self.lp_hz >= 20000.0
            and self.lp_res == 0.0
            and self.lp_env_oct == 0.0
            and self.lp_lfo_oct == 0.0
            and self.hp_hz <= 0.0
            and self.drive == 0.0
            and self.sidechain_depth == 0.0
            and self.delay_mix == 0.0
            and self.reverb_mix == 0.0
            and abs(self.stereo_width - 1.0) < 1e-6
        )

    def to_dict(self) -> dict:
        return asdict(self)


def _smear_trajectories(
    amp: torch.Tensor,
    freq: torch.Tensor,
    active: torch.Tensor,
    hop_s: float,
    atk_ms: float,
    rel_ms: float,
    amount: float,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Smooth partial amplitude envelopes directly on tracked trajectories for click-free pad swells."""
    if amount <= 1e-4:
        return amp, freq, active
    S, M = amp.shape
    a_atk = math.exp(-hop_s / max(0.005, atk_ms * 1e-3))
    a_rel = math.exp(-hop_s / max(0.015, rel_ms * 1e-3))

    # Vectorized over S slots along M frames (fast on CPU or GPU; ~5000 frames -> ~15 ms)
    amp_cpu = amp.detach().cpu()
    freq_cpu = freq.detach().cpu()
    act_cpu = active.detach().cpu()

    sm_amp = torch.zeros_like(amp_cpu)
    sm_freq = freq_cpu.clone()
    cur = torch.zeros(S, dtype=torch.float32)
    last_f = torch.zeros(S, dtype=torch.float32)

    for m in range(M):
        x = amp_cpu[:, m]
        f = freq_cpu[:, m]
        on = act_cpu[:, m]
        # If a reused slot jumps sharply to a new partial frequency while decaying, avoid chirping
        big_jump = on & (last_f > 25.0) & (torch.abs(f - last_f) > torch.maximum(torch.full_like(last_f, 45.0), 0.12 * last_f))
        cur = torch.where(big_jump, torch.zeros_like(cur), cur)
        last_f = torch.where(on, f, last_f)
        rising = x > cur
        cur = torch.where(rising, a_atk * cur + (1.0 - a_atk) * x, a_rel * cur + (1.0 - a_rel) * x)
        sm_amp[:, m] = cur
        sm_freq[:, m] = torch.where(on, f, last_f)

    out_amp = (1.0 - amount) * amp_cpu + amount * sm_amp
    out_act = (out_amp > 1e-5) & (sm_freq > 25.0)
    dev = amp.device
    return out_amp.to(dev), sm_freq.to(dev), out_act.to(dev)


def _synthesize_pass_tweaked(
    tp: TrackPass,
    knobs: SynthKnobs,
    onset_fast: torch.Tensor,
    sr: int,
    hop: int,
    n_samples: int,
) -> torch.Tensor:
    """Synthesize one TrackPass with partial-level FM, unison supersaw, harmonic morph & pad smear."""
    device = tp.freq.device
    S, M = tp.freq.shape
    H = hop
    T_hop = H / float(sr)
    two_pi = 2.0 * math.pi
    nyq = 0.47 * sr

    # Optional pad-smear directly on partial amplitude trajectories!
    al = tp.amp_l
    ar = tp.amp_r
    freq = tp.freq
    act = tp.active
    if knobs.env_smear > 1e-4:
        al, f_l, act_l = _smear_trajectories(al, freq, act, T_hop, knobs.env_smear_atk_ms, knobs.env_smear_rel_ms, knobs.env_smear)
        ar, f_r, act_r = _smear_trajectories(ar, freq, act, T_hop, knobs.env_smear_atk_ms, knobs.env_smear_rel_ms, knobs.env_smear)
        freq = torch.where(act_l, f_l, f_r)
        act = act_l | act_r

    # Optional pitch shift & spectral tilt per partial
    pitch_ratio = 2.0 ** (knobs.pitch_shift_semi / 12.0)
    f_eff = freq * pitch_ratio
    if abs(knobs.spectral_tilt_db) > 1e-3:
        # Tilt in dB per octave around 700 Hz (clamped to +/-16 dB)
        oct_rel = torch.log2(torch.clamp(f_eff, 35.0, nyq) / 700.0)
        gain_db = torch.clamp(oct_rel * (knobs.spectral_tilt_db * 0.45), -16.0, 16.0)
        tilt_g = torch.pow(10.0, gain_db / 20.0)
        al = al * tilt_g
        ar = ar * tilt_g

    # Suppress shifted partials above Nyquist cleanly
    in_band = f_eff < nyq
    act = act & in_band
    al = torch.where(act, al, torch.zeros_like(al))
    ar = torch.where(act, ar, torch.zeros_like(ar))

    # Precompute continuous base phase trajectory (or MQ phase if pitch_shift == 0 and smear == 0)
    use_mq_phase = (abs(knobs.pitch_shift_semi) < 1e-4) and (knobs.env_smear < 1e-4)

    act0 = act[:, :-1]
    act1 = act[:, 1:]
    both = act0 & act1
    any_seg = act0 | act1

    w0 = two_pi * torch.where(act0, f_eff[:, :-1], f_eff[:, 1:])
    w1 = two_pi * torch.where(act1, f_eff[:, 1:], f_eff[:, :-1])
    al0 = torch.where(act0, al[:, :-1], torch.zeros_like(al[:, :-1]))
    al1 = torch.where(act1, al[:, 1:], torch.zeros_like(al[:, 1:]))
    ar0 = torch.where(act0, ar[:, :-1], torch.zeros_like(ar[:, :-1]))
    ar1 = torch.where(act1, ar[:, 1:], torch.zeros_like(ar[:, 1:]))
    f_mid = 0.5 * (w0 + w1) / two_pi  # [S, M-1]

    if use_mq_phase:
        pl0 = torch.where(act0, tp.phase_l[:, :-1], tp.phase_l[:, 1:] - w1 * T_hop)
        pl1 = torch.where(act1, tp.phase_l[:, 1:], tp.phase_l[:, :-1] + w0 * T_hop)
        pr0 = torch.where(act0, tp.phase_r[:, :-1], tp.phase_r[:, 1:] - w1 * T_hop)
        pr1 = torch.where(act1, tp.phase_r[:, 1:], tp.phase_r[:, :-1] + w0 * T_hop)

        def _cubic(p0: torch.Tensor, p1: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
            m_star = torch.round(((p0 + w0 * T_hop - p1) + 0.5 * (w1 - w0) * T_hop) / two_pi)
            d_err = torch.where(both, (p1 - p0 - w0 * T_hop) + two_pi * m_star, torch.zeros_like(p0))
            dw = torch.where(both, w1 - w0, torch.zeros_like(w0))
            a = (3.0 / (T_hop * T_hop)) * d_err - (1.0 / T_hop) * dw
            b = (-2.0 / (T_hop ** 3)) * d_err + (1.0 / (T_hop * T_hop)) * dw
            tot_dphi = torch.where(both, (p1 - p0) + two_pi * m_star, torch.where(any_seg, w0 * T_hop, torch.zeros_like(p0)))
            return a, b, tot_dphi

        alpha_l, beta_l, tot_dphi_l = _cubic(pl0, pl1)
        alpha_r, beta_r, tot_dphi_r = _cubic(pr0, pr1)
    else:
        # Prevent slot-reuse chirps when frequency jumps sharply between adjacent frames
        f_jump = both & (torch.abs(w1 - w0) > two_pi * torch.maximum(torch.full_like(f_mid, 50.0), 0.14 * f_mid))
        w1 = torch.where(f_jump, w0, w1)
        al1 = torch.where(f_jump, torch.zeros_like(al1), al1)
        ar1 = torch.where(f_jump, torch.zeros_like(ar1), ar1)
        both_c = both & (~f_jump)
        # Cumulative phase integration from continuous frequency trajectory (click-free for pitch-shift & pad smear!)
        seg_dphi = torch.where(both_c, 0.5 * (w0 + w1) * T_hop, torch.where(any_seg, w0 * T_hop, torch.zeros_like(w0)))
        cum_p = torch.zeros((S, M), device=device, dtype=torch.float32)
        cum_p[:, 1:] = torch.cumsum(seg_dphi, dim=1) % two_pi
        # Keep L & R phase continuous (no per-hop lr_offset jumps!); stereo image preserved via env_l/env_r
        pl0 = cum_p[:, :-1]
        pr0 = pl0
        dw = torch.where(both_c, w1 - w0, torch.zeros_like(w0))
        alpha_l = 0.5 * dw / T_hop
        beta_l = torch.zeros_like(alpha_l)
        alpha_r = alpha_l
        beta_r = beta_l
        tot_dphi_l = seg_dphi
        tot_dphi_r = seg_dphi

    # Setup unison detune voices
    V = max(1, int(knobs.unison_voices))
    if V > 1 and knobs.unison_detune_cents > 1e-3:
        offsets_cents = torch.linspace(-0.5, 0.5, V, device=device) * knobs.unison_detune_cents
        # Slight uneven supersaw spacing for lush non-periodic beating
        if V >= 5:
            offsets_cents = offsets_cents * torch.tensor(
                [1.0, 0.62, 0.25, 0.0, 0.25, 0.62, 1.0][:V] if V == 7 else [1.0, 0.55, 0.0, 0.55, 1.0],
                device=device,
            ) * (1.0 / 0.72)
            # Re-apply sign
            signs = torch.linspace(-1.0, 1.0, V, device=device)
            offsets_cents = torch.sign(signs) * offsets_cents.abs()
        pan = torch.linspace(-1.0, 1.0, V, device=device) * knobs.unison_spread
        v_ratios = torch.pow(2.0, offsets_cents / 1200.0)  # [V]
        # Energy-preserving voice weights (center voice slightly stronger)
        v_w = torch.exp(-0.4 * (torch.linspace(-1.0, 1.0, V, device=device) ** 2))
        v_w = v_w / torch.sqrt((v_w ** 2).sum())
        # Deterministic per-slot-per-voice phase jitter so unison voices don't phase-lock at t=0
        slot_ids = torch.arange(S, device=device, dtype=torch.float32).unsqueeze(1)
        v_ids = torch.arange(V, device=device, dtype=torch.float32).unsqueeze(0)
        v_phase_jit = ((slot_ids * 1.6180339 + v_ids * 2.7182818) * two_pi) % two_pi  # [S, V]
        # Center voice keeps 0 jitter
        v_phase_jit[:, V // 2] = 0.0
    else:
        V = 1
        v_ratios = torch.ones(1, device=device)
        pan = torch.zeros(1, device=device)
        v_w = torch.ones(1, device=device)
        v_phase_jit = torch.zeros((S, 1), device=device)

    # Precompute cumulative phase offset for each detuned unison voice v across frames:
    # delta_w_v = (v_ratio - 1) * w_mid * bass_taper(f)
    bass_taper = torch.sigmoid((f_mid - knobs.unison_min_hz) / 35.0)  # 0 below min_hz, 1 above!
    if V > 1:
        # [V, S, M-1]
        dw_u = (v_ratios.view(V, 1, 1) - 1.0) * (0.5 * (w0 + w1)).unsqueeze(0) * bass_taper.unsqueeze(0)
        u_phi0 = torch.zeros((V, S, M - 1), device=device, dtype=torch.float32)
        if M > 2:
            u_phi0[:, :, 1:] = torch.cumsum(dw_u[:, :, :-1] * T_hop, dim=2) % two_pi
        u_phi0 = u_phi0 + v_phase_jit.T.unsqueeze(-1)  # [V, S, M-1]
    else:
        dw_u = None
        u_phi0 = None

    # Precompute cumulative half-phase for true phase-locked sub-octave (0.5x)!
    has_sub = knobs.sub_octave_mix > 1e-4
    if has_sub:
        sub_mask = torch.sigmoid((230.0 - f_mid) / 30.0)  # smooth 1 below 230 Hz, 0 above
        sub_dw = torch.where(both, w1 - w0, torch.zeros_like(w0))
        sub_dphi = 0.5 * (w0 * T_hop + 0.5 * sub_dw * T_hop)
        sub_phi0 = torch.zeros((S, M - 1), device=device, dtype=torch.float32)
        if M > 2:
            sub_phi0[:, 1:] = torch.cumsum(sub_dphi[:, :-1], dim=1) % two_pi

    has_fm = (knobs.fm_index > 1e-4) or (knobs.fm_env_index > 1e-4)
    has_odd = knobs.harm_odd_mix > 1e-4
    has_even = knobs.harm_even_mix > 1e-4
    has_shim = knobs.shimmer_octave_mix > 1e-4

    # Dedicated continuous modulator phase for FM (click-free even for non-integer fm_ratio like 3.5!)
    if has_fm:
        mod_pl0 = torch.zeros((S, M - 1), device=device, dtype=torch.float32)
        mod_pr0 = torch.zeros((S, M - 1), device=device, dtype=torch.float32)
        if M > 2:
            mod_pl0[:, 1:] = torch.cumsum(knobs.fm_ratio * tot_dphi_l[:, :-1], dim=1) % two_pi
            mod_pr0[:, 1:] = torch.cumsum(knobs.fm_ratio * tot_dphi_r[:, :-1], dim=1) % two_pi
        if V > 1:
            u_mod_phi0 = torch.zeros((V, S, M - 1), device=device, dtype=torch.float32)
            if M > 2:
                u_mod_phi0[:, :, 1:] = torch.cumsum(knobs.fm_ratio * dw_u[:, :, :-1] * T_hop, dim=2) % two_pi
            u_mod_phi0 = (u_mod_phi0 + knobs.fm_ratio * v_phase_jit.T.unsqueeze(-1)) % two_pi
        else:
            u_mod_phi0 = None
        # Roll off FM depth smoothly so carrier + sidebands stay below Nyquist
        fm_max_f = nyq / max(2.2, knobs.fm_ratio + 2.5)
        fm_taper = torch.sigmoid((fm_max_f - f_mid) / (0.18 * fm_max_f + 100.0))
        # Also slightly tame ultra-low sub FM (<75 Hz) so bass stays punchy rather than muddy
        fm_taper = fm_taper * (0.35 + 0.65 * torch.sigmoid((f_mid - 85.0) / 25.0))
    if has_odd:
        odd3_taper = torch.sigmoid((nyq / 3.2 - f_mid) / 400.0)
        odd5_taper = torch.sigmoid((nyq / 5.2 - f_mid) / 350.0)
    if has_even or has_shim:
        h2_taper = torch.sigmoid((nyq / 2.2 - f_mid) / 500.0)
    if has_shim:
        shim_band = torch.sigmoid((f_mid - 220.0) / 45.0) * torch.sigmoid((4800.0 - f_mid) / 600.0) * h2_taper

    # Pad onset_fast to segment length
    n_seg = M - 1
    seg_len = n_seg * H
    if len(onset_fast) < seg_len:
        of_pad = F.pad(onset_fast, (0, seg_len - len(onset_fast)))
    else:
        of_pad = onset_fast[:seg_len]
    of_seg = of_pad.view(n_seg, H)  # [M-1, H]

    u = torch.arange(H, device=device, dtype=torch.float32) / float(H)
    t = u * T_hop
    t2 = t * t
    t3 = t2 * t

    # Precompute constant-power stereo pan & weights on CPU once (avoids GPU->CPU .item() stalls inside chunk loop!)
    if V > 1:
        pan_cpu = pan.detach().cpu().tolist()
        vw_cpu = v_w.detach().cpu().tolist()
        v_gl_list = [math.cos(0.25 * math.pi * (p + 1.0)) * math.sqrt(2.0) for p in pan_cpu]
        v_gr_list = [math.sin(0.25 * math.pi * (p + 1.0)) * math.sqrt(2.0) for p in pan_cpu]
    else:
        vw_cpu = [1.0]
        v_gl_list = [1.0]
        v_gr_list = [1.0]

    out = torch.zeros((2, seg_len), device=device, dtype=torch.float32)
    seg_chunk = 512

    for s0 in range(0, n_seg, seg_chunk):
        s1 = min(n_seg, s0 + seg_chunk)
        B = s1 - s0

        # env_l / env_r are identically 0 where ~any_seg (al0=al1=0), so no masked torch.where needed!
        env_l = al0[:, s0:s1].unsqueeze(-1) + (al1[:, s0:s1] - al0[:, s0:s1]).unsqueeze(-1) * u.view(1, 1, H)
        env_r = ar0[:, s0:s1].unsqueeze(-1) + (ar1[:, s0:s1] - ar0[:, s0:s1]).unsqueeze(-1) * u.view(1, 1, H)

        dth_l = (
            w0[:, s0:s1].unsqueeze(-1) * t.view(1, 1, H)
            + alpha_l[:, s0:s1].unsqueeze(-1) * t2.view(1, 1, H)
            + beta_l[:, s0:s1].unsqueeze(-1) * t3.view(1, 1, H)
        )
        dth_r = (
            w0[:, s0:s1].unsqueeze(-1) * t.view(1, 1, H)
            + alpha_r[:, s0:s1].unsqueeze(-1) * t2.view(1, 1, H)
            + beta_r[:, s0:s1].unsqueeze(-1) * t3.view(1, 1, H)
        )
        th_l = pl0[:, s0:s1].unsqueeze(-1) + dth_l
        th_r = pr0[:, s0:s1].unsqueeze(-1) + dth_r

        # Time-varying FM index [S, B, H] & continuous modulator base phase
        if has_fm:
            fm_i = (knobs.fm_index + knobs.fm_env_index * of_seg[s0:s1]).unsqueeze(0) * fm_taper[:, s0:s1].unsqueeze(-1)
            mth_l = mod_pl0[:, s0:s1].unsqueeze(-1) + knobs.fm_ratio * dth_l
            mth_r = mod_pr0[:, s0:s1].unsqueeze(-1) + knobs.fm_ratio * dth_r

        if has_odd:
            k3_ch = (0.38 * knobs.harm_odd_mix) * odd3_taper[:, s0:s1].unsqueeze(-1)
            k5_ch = (0.18 * knobs.harm_odd_mix) * odd5_taper[:, s0:s1].unsqueeze(-1)
        if has_even:
            k2_ch = (0.42 * knobs.harm_even_mix) * h2_taper[:, s0:s1].unsqueeze(-1)
        if has_shim:
            ks_ch = (0.55 * knobs.shimmer_octave_mix) * shim_band[:, s0:s1].unsqueeze(-1)

        def _eval_osc(
            ph_l: torch.Tensor,
            ph_r: torch.Tensor,
            mph_l: torch.Tensor | None = None,
            mph_r: torch.Tensor | None = None,
        ) -> tuple[torch.Tensor, torch.Tensor]:
            if has_fm:
                ol = torch.cos(ph_l + fm_i * torch.sin(mph_l))
                or_ = torch.cos(ph_r + fm_i * torch.sin(mph_r))
            else:
                ol = torch.cos(ph_l)
                or_ = torch.cos(ph_r)

            if has_odd:
                ol = ol + k3_ch * torch.cos(3.0 * ph_l) + k5_ch * torch.cos(5.0 * ph_l)
                or_ = or_ + k3_ch * torch.cos(3.0 * ph_r) + k5_ch * torch.cos(5.0 * ph_r)
            if has_even:
                ol = ol + k2_ch * torch.cos(2.0 * ph_l)
                or_ = or_ + k2_ch * torch.cos(2.0 * ph_r)
            if has_shim:
                ol = ol + ks_ch * torch.cos(2.0 * ph_l + 0.7)
                or_ = or_ + ks_ch * torch.cos(2.0 * ph_r - 0.7)
            return ol, or_

        if V == 1:
            ol, or_ = _eval_osc(th_l, th_r, mth_l if has_fm else None, mth_r if has_fm else None)
            yl = (env_l * ol).sum(dim=0)
            yr = (env_r * or_).sum(dim=0)
        else:
            yl = torch.zeros((B, H), device=device, dtype=torch.float32)
            yr = torch.zeros((B, H), device=device, dtype=torch.float32)
            env_m = 0.5 * (env_l + env_r)
            bt = bass_taper[:, s0:s1].unsqueeze(-1)
            one_m_bt_l = (1.0 - bt) * env_l
            one_m_bt_r = (1.0 - bt) * env_r
            bt_em = bt * env_m
            for vi in range(V):
                dph = u_phi0[vi, :, s0:s1].unsqueeze(-1) + dw_u[vi, :, s0:s1].unsqueeze(-1) * t.view(1, 1, H)
                if has_fm:
                    dmph = u_mod_phi0[vi, :, s0:s1].unsqueeze(-1) + (knobs.fm_ratio * dw_u[vi, :, s0:s1]).unsqueeze(-1) * t.view(1, 1, H)
                    ol, or_ = _eval_osc(th_l + dph, th_r + dph, mth_l + dmph, mth_r + dmph)
                else:
                    ol, or_ = _eval_osc(th_l + dph, th_r + dph)
                w_vi = vw_cpu[vi]
                gl = v_gl_list[vi]
                gr = v_gr_list[vi]
                yl = yl + (w_vi * (one_m_bt_l + gl * bt_em) * ol).sum(dim=0)
                yr = yr + (w_vi * (one_m_bt_r + gr * bt_em) * or_).sum(dim=0)

        # Optional tight mono sub-octave on bass partials (< 230 Hz)
        if has_sub:
            sm = sub_mask[:, s0:s1].unsqueeze(-1)
            sub_ph = (
                sub_phi0[:, s0:s1].unsqueeze(-1)
                + (0.5 * w0[:, s0:s1]).unsqueeze(-1) * t.view(1, 1, H)
                + (0.25 * sub_dw[:, s0:s1] / T_hop).unsqueeze(-1) * t2.view(1, 1, H)
            )
            sub_sum = (knobs.sub_octave_mix * sm * 0.5 * (env_l + env_r) * torch.cos(sub_ph)).sum(dim=0)
            yl = yl + sub_sum
            yr = yr + sub_sum

        out[0, s0 * H : s1 * H] = yl.reshape(-1)
        out[1, s0 * H : s1 * H] = yr.reshape(-1)

    if out.shape[1] >= n_samples:
        return out[:, :n_samples]
    return F.pad(out, (0, n_samples - out.shape[1]))


def apply_causal_ola_ladder(
    x: torch.Tensor,
    fc_curve: torch.Tensor,
    res_k: float,
    sr: int = 44100,
    hp_hz: float = 0.0,
) -> torch.Tensor:
    """Exact bilinear-transformed causal zero-padded OLA 4-pole resonant ladder LP (+ optional 2-pole HP).

    Zero pre-ringing, exact 50% Hann COLA=1.0 unity passband, crisp resonance up to k=3.25!
    x: [2, T], fc_curve: [M_frames] Hz (at hop=256).
    """
    device = x.device
    T = x.shape[1]
    win_n = 512
    hop = 256
    n_fft = 4096  # 8x zero-padded (81 ms headroom) -> causal tail of resonant 4-pole LP decays with zero pre-ringing!

    n_frames = 1 + max(0, (T + hop - 1) // hop)
    # Resample fc_curve to n_frames
    fc_f = F.interpolate(fc_curve.view(1, 1, -1), size=n_frames, mode="linear", align_corners=False).view(n_frames)
    fc_f = torch.clamp(fc_f, 45.0, 0.46 * sr)

    pad_l = hop
    need = (n_frames - 1) * hop + win_n
    pad_r = max(hop, need - T - pad_l)
    x_pad = F.pad(x, (pad_l, pad_r))
    frames = x_pad.unfold(1, win_n, hop)[:, :n_frames, :]  # [2, M, win_n]

    # Exact 50%-overlap Hann COLA window (periodic Hann sums to exact 1.0!)
    win = torch.hann_window(win_n, periodic=True, device=device, dtype=torch.float32)
    w_frames = frames * win.view(1, 1, win_n)  # [2, M, win_n]

    # Bilinear-transformed discrete-time 4-pole ladder transfer function:
    # s_norm = j * tan(pi*f/sr) / tan(pi*fc/sr)  -> strictly causal IIR!
    freqs = torch.fft.rfftfreq(n_fft, d=1.0 / sr, device=device)  # [F]
    f_clamp = torch.clamp(freqs, 0.0, 0.495 * sr)
    tan_f = torch.tan(math.pi * f_clamp / sr).view(1, -1)           # [1, F]
    tan_fc = torch.tan(math.pi * fc_f / sr).view(n_frames, 1)       # [M, 1]
    r = tan_f / (tan_fc + 1e-8)                                     # [M, F]

    k = float(max(0.0, min(3.25, res_k)))
    # (1 + j*r)^4 = (1 - 6r^2 + r^4) + j*(4r - 4r^3)
    r2 = r * r
    re = 1.0 - 6.0 * r2 + r2 * r2 + k
    im = 4.0 * r * (1.0 - r2)
    denom = torch.complex(re, im)
    # Unity DC gain = (1 + k) / denom; mild headroom compensation at high Q
    H_lp = (1.0 + k) / denom  # [M, F]

    if hp_hz > 15.0:
        tan_hp = math.tan(math.pi * min(hp_hz, 0.45 * sr) / sr)
        rh = tan_f / (tan_hp + 1e-8)
        # Causal 2-pole Butterworth HP: (j*rh)^2 / (1 + sqrt(2)*j*rh - rh^2)
        num_hp = torch.complex(-rh * rh, torch.zeros_like(rh))
        den_hp = torch.complex(1.0 - rh * rh, math.sqrt(2.0) * rh)
        H_lp = H_lp * (num_hp / den_hp)

    # Zero-pad frames to n_fft -> multiply in freq domain -> IFFT -> causal overlap-add!
    X = torch.fft.rfft(w_frames, n=n_fft, dim=-1)  # [2, M, F]
    Y = X * H_lp.unsqueeze(0)
    y_frames = torch.fft.irfft(Y, n=n_fft, dim=-1)  # [2, M, n_fft]

    out_len = (n_frames - 1) * hop + n_fft
    out = torch.zeros((2, out_len), device=device, dtype=torch.float32)
    # Vectorized scatter_add via fold
    for ch in range(2):
        # F.fold expects [1, n_fft, M]
        col = y_frames[ch].transpose(0, 1).unsqueeze(0)  # [1, n_fft, M]
        folded = F.fold(col, output_size=(1, out_len), kernel_size=(1, n_fft), stride=(1, hop))
        out[ch] = folded.view(-1)

    return out[:, pad_l : pad_l + T]


def _apply_pluck_gate(x: torch.Tensor, onset_peaks_s: torch.Tensor | list, sr: int, amount: float, tau_ms: float) -> torch.Tensor:
    """Shape audio into razor-sharp staccato plucks locked to the song's real detected onsets."""
    if amount <= 1e-4 or len(onset_peaks_s) == 0:
        return x
    T = x.shape[1]
    device = x.device
    # Build sample-level time-since-last-onset
    t_idx = torch.arange(T, device=device, dtype=torch.float32) / float(sr)
    peaks = torch.tensor(onset_peaks_s, device=device, dtype=torch.float32)
    # For each sample, find index of last onset <= t
    pos = torch.searchsorted(peaks, t_idx, right=True) - 1
    has_prev = pos >= 0
    last_t = torch.where(has_prev, peaks[torch.clamp(pos, min=0)], torch.full_like(t_idx, -10.0))
    age = torch.clamp(t_idx - last_t, min=0.0)
    tau = max(0.025, tau_ms * 1e-3)
    # Crisp 2.5ms click-free attack + fast exponential decay
    gate = torch.exp(-age / tau) * (1.0 + 0.45 * torch.exp(-age / 0.014))
    gate = torch.where(has_prev, gate, torch.ones_like(gate) * 0.25)
    # Smooth step transitions over 2.5 ms centered window to prevent onset click artifacts
    sm_n = max(5, int(round(0.0025 * sr)) | 1)
    sm_ker = torch.hann_window(sm_n, periodic=False, device=device, dtype=torch.float32)
    sm_ker = sm_ker / (sm_ker.sum() + 1e-8)
    pad_s = sm_n // 2
    gate = F.conv1d(F.pad(gate.view(1, 1, -1), (pad_s, pad_s), mode="replicate"), sm_ker.view(1, 1, -1)).view(-1)
    env = (1.0 - amount) + amount * gate
    return x * env.unsqueeze(0)


def _apply_pingpong_delay(x: torch.Tensor, bpm: float, beats: float, mix: float, feedback: float, lp_hz: float, sr: int) -> torch.Tensor:
    """Tempo-synced stereo ping-pong delay (exact multi-tap convolution on GPU)."""
    if mix <= 1e-4:
        return x
    device = x.device
    T = x.shape[1]
    delay_s = max(0.04, beats * (60.0 / max(40.0, bpm)))
    d_samp = max(1, int(round(delay_s * sr)))
    fb = float(max(0.0, min(0.75, feedback)))

    # Accumulate 10 ping-pong taps cleanly
    wet = torch.zeros_like(x)
    # Seed delay with mid-focused signal slightly panned
    cur_l = x[0].clone()
    cur_r = x[1].clone()
    gain = 1.0
    for tap in range(1, 11):
        gain *= fb
        if gain < 0.008:
            break
        shift = tap * d_samp
        if shift >= T:
            break
        if tap % 2 == 1:
            # Swap L <-> R on odd taps for wide ping-pong bounce
            wet[0, shift:] += gain * cur_r[: T - shift]
            wet[1, shift:] += gain * cur_l[: T - shift]
        else:
            wet[0, shift:] += gain * cur_l[: T - shift]
            wet[1, shift:] += gain * cur_r[: T - shift]

    # Warm lowpass on delay returns via FFT
    if lp_hz < 18000.0:
        n_fft = 1 << (T - 1).bit_length()
        freqs = torch.fft.rfftfreq(n_fft, d=1.0 / sr, device=device)
        H = 1.0 / torch.sqrt(1.0 + (freqs / lp_hz) ** 4)
        W = torch.fft.rfft(wet, n=n_fft, dim=-1) * H.unsqueeze(0)
        wet = torch.fft.irfft(W, n=n_fft, dim=-1)[:, :T]

    return x + mix * wet


def _apply_stereo_reverb(x: torch.Tensor, mix: float, decay_s: float, bright: float, predelay_ms: float, sr: int) -> torch.Tensor:
    """Lush decorrelated stereo hall/plate convolution reverb with pre-delay and dual-band decay."""
    if mix <= 1e-4:
        return x
    device = x.device
    T = x.shape[1]
    ir_s = min(3.8, max(0.4, decay_s * 1.15))
    ir_len = int(round(ir_s * sr))
    pre_n = max(0, int(round(predelay_ms * 1e-3 * sr)))

    # Deterministic decorrelated Gaussian noise bursts for L and R
    g = torch.Generator(device="cpu")
    g.manual_seed(198604)
    noise = torch.randn((2, ir_len), generator=g, dtype=torch.float32).to(device)

    t = torch.arange(ir_len, device=device, dtype=torch.float32) / float(sr)
    # Smooth early diffusion ramp (18 ms) + dual-band decay (highs decay faster when bright is lower)
    ramp = torch.clamp((t - predelay_ms * 1e-3) / 0.018, 0.0, 1.0)
    t_eff = torch.clamp(t - predelay_ms * 1e-3, min=0.0)
    tau_lo = max(0.12, decay_s / 6.91)  # RT60 = 6.91 * tau
    tau_hi = tau_lo * (0.28 + 0.72 * float(max(0.0, min(1.0, bright))))

    ir_lo = noise * (ramp * torch.exp(-t_eff / tau_lo)).unsqueeze(0)
    ir_hi = noise * (ramp * torch.exp(-t_eff / tau_hi)).unsqueeze(0)
    if pre_n > 0:
        ir_lo[:, :pre_n] = 0.0
        ir_hi[:, :pre_n] = 0.0

    # Crossover IR at 2.2 kHz
    n_ir_fft = 1 << (ir_len - 1).bit_length()
    fr = torch.fft.rfftfreq(n_ir_fft, d=1.0 / sr, device=device)
    hi_mask = torch.sigmoid((fr - 2200.0) / 550.0).unsqueeze(0)
    lo_mask = 1.0 - hi_mask
    IR = torch.fft.rfft(ir_lo, n=n_ir_fft, dim=-1) * lo_mask + torch.fft.rfft(ir_hi, n=n_ir_fft, dim=-1) * hi_mask
    # Highpass reverb tail at 110 Hz so bass never gets muddy!
    hp_rev = torch.sigmoid((fr - 110.0) / 30.0).unsqueeze(0)
    ir = torch.fft.irfft(IR * hp_rev, n=n_ir_fft, dim=-1)[:, :ir_len]
    # Normalize IR energy to unity
    ir_rms = torch.sqrt((ir ** 2).sum(dim=-1, keepdim=True) + 1e-12)
    ir = ir / ir_rms

    # Fast FFT convolution
    n_conv = 1 << (T + ir_len - 2).bit_length()
    Y = torch.fft.rfft(x, n=n_conv, dim=-1) * torch.fft.rfft(ir, n=n_conv, dim=-1)
    wet = torch.fft.irfft(Y, n=n_conv, dim=-1)[:, :T]
    return (1.0 - 0.35 * mix) * x + mix * wet


def render_whole_song(wt: WholeSongWavetable, knobs: SynthKnobs) -> torch.Tensor:
    """Render stereo [2, T] audio from a WholeSongWavetable using meaningful SynthKnobs."""
    # Exact fast-path identity at neutral!
    if knobs.is_neutral():
        return (wt.tonal_neutral + wt.residual).clone()

    device = wt.tonal_neutral.device
    sr = wt.sr
    T = wt.n_samples

    # 1. Partial-level synthesis (fast-path reuse of tonal_neutral if only post-FX/filter/residual changed!)
    partial_untouched = (
        knobs.fm_index == 0.0
        and knobs.fm_env_index == 0.0
        and knobs.unison_voices <= 1
        and knobs.unison_detune_cents == 0.0
        and knobs.harm_odd_mix == 0.0
        and knobs.harm_even_mix == 0.0
        and knobs.sub_octave_mix == 0.0
        and knobs.shimmer_octave_mix == 0.0
        and knobs.spectral_tilt_db == 0.0
        and knobs.pitch_shift_semi == 0.0
        and knobs.env_smear == 0.0
    )
    if partial_untouched:
        y_tonal = wt.tonal_neutral.clone()
    else:
        y_tonal = torch.zeros((2, T), device=device, dtype=torch.float32)
        for tp in wt.passes:
            y_tonal = y_tonal + _synthesize_pass_tweaked(tp, knobs, wt.onset_fast, sr=sr, hop=wt.hop, n_samples=T)

    # 2. Residual blend (optionally transient-only so transformed sound is crisp yet 100% synthetic!)
    if knobs.residual_mix > 1e-4:
        res = wt.residual
        if knobs.residual_attack_only:
            res = res * torch.clamp(wt.onset_fast * 1.4, 0.0, 1.0).unsqueeze(0)
        y = y_tonal + knobs.residual_mix * res
    else:
        y = y_tonal

    # 3. Pluck onset gating (before filter/reverb so delay & reverb ring out cleanly from sharp plucks!)
    if knobs.env_pluck > 1e-4:
        y = _apply_pluck_gate(y, wt.onset_peaks_s, sr=sr, amount=knobs.env_pluck, tau_ms=knobs.env_pluck_tau_ms)

    # 4. Warm analog drive before ladder filter (like a real Minimoog/303!)
    if knobs.drive > 1e-4:
        g = 1.0 + knobs.drive
        y = torch.tanh(g * y) / math.tanh(g)

    # 5. Causal 4-pole resonant ladder LP + HP with onset-envelope & tempo-synced LFO!
    need_filter = (
        knobs.lp_hz < 19500.0
        or knobs.lp_res > 1e-3
        or abs(knobs.lp_env_oct) > 1e-3
        or abs(knobs.lp_lfo_oct) > 1e-3
        or knobs.hp_hz > 15.0
    )
    if need_filter:
        n_ctrl = 1 + T // 256
        # Downsample onset_med to control rate
        env_ctrl = F.interpolate(wt.onset_med.view(1, 1, -1), size=n_ctrl, mode="linear", align_corners=False).view(n_ctrl)
        t_ctrl = torch.arange(n_ctrl, device=device, dtype=torch.float32) * (256.0 / sr)
        beat_s = 60.0 / max(40.0, wt.bpm)
        lfo = 0.5 * (1.0 - torch.cos(2.0 * math.pi * t_ctrl / max(0.08, knobs.lp_lfo_beats * beat_s)))  # 0..1 smooth sweep
        oct_shift = knobs.lp_env_oct * env_ctrl + knobs.lp_lfo_oct * lfo
        fc_curve = knobs.lp_hz * torch.pow(2.0, oct_shift)
        y = apply_causal_ola_ladder(y, fc_curve, res_k=knobs.lp_res, sr=sr, hp_hz=knobs.hp_hz)

    # 6. Tempo-synced ping-pong delay & lush stereo reverb
    y = _apply_pingpong_delay(
        y, bpm=wt.bpm, beats=knobs.delay_beats, mix=knobs.delay_mix,
        feedback=knobs.delay_feedback, lp_hz=knobs.delay_lp_hz, sr=sr,
    )
    y = _apply_stereo_reverb(
        y, mix=knobs.reverb_mix, decay_s=knobs.reverb_decay_s,
        bright=knobs.reverb_bright, predelay_ms=knobs.reverb_predelay_ms, sr=sr,
    )

    # 7. Kick-locked sidechain pumping (applied AFTER reverb/delay so the whole synth space pumps!)
    if knobs.sidechain_depth > 1e-4:
        # True fast-attack, exponential-release envelope follower at ~1 kHz (fast view-max, avoids slow MIOpen area interp!)
        ke = wt.kick_env
        if knobs.sidechain_rel_ms > 20.0:
            step = max(1, sr // 1000)
            ds_n = max(2, T // step)
            ke_ds = ke[: ds_n * step].view(ds_n, step).max(dim=1).values.detach().cpu().numpy()
            dt_ds = step / float(sr)
            a_rel = math.exp(-dt_ds / max(0.02, knobs.sidechain_rel_ms * 1e-3))
            env_ds = ke_ds.copy()
            v = 0.0
            for i in range(len(env_ds)):
                x_i = float(env_ds[i])
                v = x_i if x_i > v else v * a_rel
                env_ds[i] = v
            ke = F.interpolate(
                torch.from_numpy(env_ds).to(device).view(1, 1, -1),
                size=T, mode="linear", align_corners=False,
            ).view(-1)
            ke = torch.clamp(ke, 0.0, 1.0)
        duck = 1.0 - knobs.sidechain_depth * ke
        y = y * duck.unsqueeze(0)

    # 8. Stereo width control (Mid/Side)
    if abs(knobs.stereo_width - 1.0) > 1e-3:
        mid = 0.5 * (y[0] + y[1])
        side = 0.5 * (y[0] - y[1]) * knobs.stereo_width
        y = torch.stack([mid + side, mid - side], dim=0)

    # 9. Gentle RMS loudness matching to original melodic stem + soft peak safety limiter
    if knobs.match_loudness:
        orig_rms = float(torch.sqrt(((wt.tonal_neutral + wt.residual) ** 2).mean() + 1e-12).item())
        cur_rms = float(torch.sqrt((y ** 2).mean() + 1e-12).item())
        if cur_rms > 1e-5:
            ratio = max(0.35, min(2.6, orig_rms / cur_rms))
            y = y * ratio

    peak = float(y.abs().max().item())
    if peak > 0.94:
        y = 0.94 * torch.tanh(y / 0.94)
    return y


def get_showcase_presets() -> list[SynthKnobs]:
    """Six genuinely distinct, musical whole-song synth worlds built on the wavetable."""
    return [
        SynthKnobs(
            name="dx7_fm",
            description="1986 Yamaha DX7 FM — metallic 3.5:1 attack-enveloped phase modulation directly on tracked partials + bright hall",
            fm_index=0.65,
            fm_env_index=2.35,
            fm_ratio=3.5,
            harm_even_mix=0.18,
            spectral_tilt_db=3.5,
            env_pluck=0.35,
            env_pluck_tau_ms=175.0,
            residual_mix=0.22,
            residual_attack_only=True,
            lp_hz=12500.0,
            hp_hz=45.0,
            reverb_mix=0.30,
            reverb_decay_s=1.8,
            reverb_bright=0.80,
            stereo_width=1.25,
        ),
        SynthKnobs(
            name="acid_303",
            description="Acid TB-303 — odd-harmonic squelch + causal 4-pole resonant ladder (Q=3.1) with onset env & 2-beat sweep + drive",
            harm_odd_mix=0.85,
            sub_octave_mix=0.35,
            env_pluck=0.58,
            env_pluck_tau_ms=115.0,
            residual_mix=0.12,
            residual_attack_only=True,
            drive=2.2,
            lp_hz=440.0,
            lp_res=3.05,
            lp_env_oct=2.6,
            lp_lfo_oct=1.7,
            lp_lfo_beats=4.0,
            hp_hz=55.0,
            delay_mix=0.26,
            delay_beats=0.75,
            delay_feedback=0.42,
            reverb_mix=0.16,
            reverb_decay_s=1.2,
        ),
        SynthKnobs(
            name="trance_supersaw",
            description="Massive 7-Voice Trance Supersaw — stereo-detuned unison on every partial + shimmer octave + kick sidechain + huge hall",
            unison_voices=7,
            unison_detune_cents=26.0,
            unison_spread=0.95,
            unison_min_hz=150.0,
            harm_even_mix=0.25,
            shimmer_octave_mix=0.48,
            spectral_tilt_db=3.0,
            residual_mix=0.28,
            residual_attack_only=True,
            drive=0.65,
            lp_hz=8500.0,
            lp_res=0.8,
            lp_env_oct=0.9,
            sidechain_depth=0.68,
            sidechain_rel_ms=145.0,
            delay_mix=0.22,
            delay_beats=0.75,
            reverb_mix=0.38,
            reverb_decay_s=2.7,
            reverb_bright=0.78,
            stereo_width=1.35,
        ),
        SynthKnobs(
            name="juno_84",
            description="Juno-84 Warm Analog — hollow square morph + sub-octave bass + lush 3-voice chorus detune + warm ladder + dotted-8th delay",
            unison_voices=3,
            unison_detune_cents=14.0,
            unison_spread=0.80,
            harm_odd_mix=0.65,
            sub_octave_mix=0.55,
            spectral_tilt_db=-2.5,
            residual_mix=0.24,
            drive=0.9,
            lp_hz=1650.0,
            lp_res=1.55,
            lp_env_oct=1.35,
            lp_lfo_oct=0.65,
            lp_lfo_beats=8.0,
            delay_mix=0.28,
            delay_beats=0.75,
            delay_feedback=0.40,
            delay_lp_hz=3200.0,
            reverb_mix=0.28,
            reverb_decay_s=2.1,
            reverb_bright=0.42,
            stereo_width=1.25,
        ),
        SynthKnobs(
            name="razor_pluck",
            description="Razor Staccato Pluck — aggressive onset gating (85ms) + crisp FM attack transient + ping-pong delay + punchy sidechain",
            fm_index=0.15,
            fm_env_index=1.35,
            fm_ratio=2.0,
            unison_voices=3,
            unison_detune_cents=10.0,
            unison_spread=0.65,
            spectral_tilt_db=2.5,
            env_pluck=0.82,
            env_pluck_tau_ms=85.0,
            residual_mix=0.40,
            residual_attack_only=True,
            lp_hz=1200.0,
            lp_res=1.35,
            lp_env_oct=2.8,
            sidechain_depth=0.45,
            delay_mix=0.35,
            delay_beats=0.75,
            delay_feedback=0.44,
            reverb_mix=0.22,
            reverb_decay_s=1.4,
        ),
        SynthKnobs(
            name="ambient_pad",
            description="Dreamy Cathedral Pad — partial-trajectory attack/release smear (115ms/460ms) + 5-voice unison + octave shimmer + 3.2s hall",
            unison_voices=5,
            unison_detune_cents=18.0,
            unison_spread=0.92,
            shimmer_octave_mix=0.58,
            spectral_tilt_db=-1.5,
            env_smear=0.92,
            env_smear_atk_ms=115.0,
            env_smear_rel_ms=460.0,
            residual_mix=0.10,
            lp_hz=2600.0,
            lp_res=0.6,
            lp_lfo_oct=1.1,
            lp_lfo_beats=8.0,
            hp_hz=70.0,
            reverb_mix=0.55,
            reverb_decay_s=3.2,
            reverb_bright=0.60,
            reverb_predelay_ms=35.0,
            stereo_width=1.40,
        ),
    ]
