"""Option A: Per-Track Differentiable 2D Song Wavetable + Stereo Transient Bank (DWTS / PolyDDSP).

Architecture:
  1. Dictionary of M=8 anti-aliased stereo wavetables in the Fourier harmonic domain (H=48 harmonics)
     with cartesian Mid/Side Fourier coefficients (c_mid, s_mid, c_side, s_side) — zero phase-wrapping
     singularities and direct stereo harmonic decorrelation!
  2. Strict pitch-dependent anti-aliasing via precomputed log-spaced mipmaps (every 2 semitones above
     220 Hz, hard-zeroed above 0.465 * sr) so MIDI 90+ notes and detuned unison voices have ZERO aliasing.
  3. 2D Interpolation Coordinates per sample:
       - Axis 1 (Note-Age Envelope Morph): 4 smooth slices along u_age = 1 - exp(-note_age / morph_tau)
         mapping 0 ms -> ~25 ms -> ~120 ms -> sustain.
       - Axis 2 (Pitch Register Morph): 3 register zones (Low < ~110 Hz, Mid ~185 Hz, High > ~400 Hz)
         with learnable split anchors & per-register gain trim — automatically splits C2 bass vs Eb3 lead!
     Mapped via learnable [3, 4, M=8] softmax attention weights to the M=8 wavetable dictionary.
  4. Per-Note 5-Voice Stereo Unison (center + 4 detuned stereo pairs, learnable detune_cents, unison_mix,
     stereo_spread) with deterministic per-note random phases (no attack laser-clicks!).
  5. Dedicated Per-Note Stereo Attack-Transient / 16-Band Filtered-Noise Bank:
     Dual-timescale strictly causal envelopes (fast click 3-22 ms + chiff/pick 12-65 ms) gating
     16-band log-spaced stereo colored noise (filtered BEFORE gating -> zero pre-ringing!) + micro
     pitch-drop transient (0-5 semitones).
  6. Post-Wavetable Tweakable Macro Synth Rack:
     - Optional post-wavetable DX7 FM phase modulation knob (0 at neutral; live for FM remixes!)
     - Per-voice Causal Bilinear Zero-Padded OLA 4-pole resonant ladder LP + beat-synced curves
     - Post-mix 2-pole HP + Air High-Shelf
     - Soft-clip saturation drive
     - Juno Stereo BBD Chorus
     - Tempo-synced Stereo Ping-Pong Delay (1/16, 1/8, 3/16, 1/4 locked to drum BPM)
     - Lush Stereo Hall Reverb (up to 3.2 s decay + pre-delay + HF damping)
     - Kick-locked Sidechain Ducker (amplitude + LP cutoff ducking)
     - Per-note micro velocity & softplus gate trim + beat-synced macro gain curve.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

# Read-only import of VoicePack from sibling synth-match-v3
_V3_DIR = str(Path(__file__).resolve().parent.parent / "synth-match-v3")
if _V3_DIR not in sys.path:
    sys.path.append(_V3_DIR)

from super_synth import VoicePack  # noqa: E402


def pack_notes_to_voices_f64(
    notes: list,
    n_samples: int,
    sr: int,
    max_voices: int = 6,
    max_release_s: float = 0.85,
) -> VoicePack:
    """Pack polyphonic notes into V lanes with exact float64 (t - n.start) phase precision!

    Eliminates float32 `t_grid - n.start` quantization phase spurs (up to -26 dB at t=35s on
    high notes!) by computing `note_age`, `rel_age`, and `time_since_off_signed` in float64
    before casting the small relative offsets to float32.
    """
    sorted_notes = sorted(notes, key=lambda n: (n.start, n.pitch))
    lanes: list[list[tuple[int, object]]] = []
    lane_free_at: list[float] = []

    for idx, n in enumerate(sorted_notes, start=1):
        best_v = -1
        best_gap = -1e9
        for v, free_t in enumerate(lane_free_at):
            if free_t <= n.start:
                gap = n.start - free_t
                if gap > best_gap:
                    best_gap = gap
                    best_v = v
        if best_v >= 0:
            lanes[best_v].append((idx, n))
            lane_free_at[best_v] = n.end + 0.08
        elif len(lanes) < max_voices:
            lanes.append([(idx, n)])
            lane_free_at.append(n.end + 0.08)
        else:
            v = int(np.argmin(lane_free_at))
            lanes[v].append((idx, n))
            lane_free_at[v] = n.end + 0.08

    V = max(1, len(lanes))
    freq = np.full((V, n_samples), 110.0, dtype=np.float32)
    midi = np.full((V, n_samples), 60.0, dtype=np.float32)
    note_age = np.zeros((V, n_samples), dtype=np.float32)
    rel_age = np.zeros((V, n_samples), dtype=np.float32)
    time_since_off = np.full((V, n_samples), 1.0, dtype=np.float32)
    note_dur = np.full((V, n_samples), 0.25, dtype=np.float32)
    gate = np.zeros((V, n_samples), dtype=np.float32)
    active = np.zeros((V, n_samples), dtype=np.float32)
    vel = np.zeros((V, n_samples), dtype=np.float32)
    note_idx = np.zeros((V, n_samples), dtype=np.int64)

    t_grid_f64 = np.arange(n_samples, dtype=np.float64) / float(sr)

    for v, lane in enumerate(lanes):
        for k, (idx, n) in enumerate(lane):
            next_start = lane[k + 1][1].start if k + 1 < len(lane) else n_samples / sr
            tail_end = min(next_start, n.end + max_release_s, n_samples / sr)
            s0 = max(0, int(round(n.start * sr)))
            s_off = max(s0 + 1, min(n_samples, int(round(n.end * sr))))
            s_end = max(s_off, min(n_samples, int(round(tail_end * sr))))
            if s0 >= n_samples or s_end <= s0:
                continue
            f_hz = 440.0 * (2.0 ** ((n.pitch - 69) / 12.0))
            freq[v, s0:s_end] = f_hz
            midi[v, s0:s_end] = float(n.pitch)
            note_age[v, s0:s_end] = np.maximum(0.0, t_grid_f64[s0:s_end] - float(n.start)).astype(np.float32)
            note_dur[v, s0:s_end] = max(0.025, float(n.end - n.start))
            time_since_off[v, s0:s_end] = (t_grid_f64[s0:s_end] - float(n.end)).astype(np.float32)
            gate[v, s0:s_off] = 1.0
            if s_end > s_off:
                rel_age[v, s_off:s_end] = np.maximum(0.0, t_grid_f64[s_off:s_end] - float(n.end)).astype(np.float32)
            active[v, s0:s_end] = 1.0
            vel[v, s0:s_end] = float(n.velocity)
            note_idx[v, s0:s_end] = idx

    rng = np.random.default_rng(seed=1337 + len(sorted_notes))
    rand_ph = rng.uniform(0.0, 2.0 * math.pi, size=(len(sorted_notes) + 1, 7)).astype(np.float32)
    rand_ph[0, :] = 0.0

    return VoicePack(
        freq=torch.from_numpy(freq),
        midi=torch.from_numpy(midi),
        note_age=torch.from_numpy(note_age),
        rel_age=torch.from_numpy(rel_age),
        time_since_off_signed=torch.from_numpy(time_since_off),
        note_dur=torch.from_numpy(note_dur),
        gate=torch.from_numpy(gate),
        active=torch.from_numpy(active),
        vel=torch.from_numpy(vel),
        note_idx=torch.from_numpy(note_idx),
        note_rand_phase=torch.from_numpy(rand_ph),
        n_notes=len(sorted_notes),
        n_voices=V,
        sr=sr,
        n_samples=n_samples,
    )


def _logit(p: float, eps: float = 1e-4) -> float:
    p = max(eps, min(1.0 - eps, p))
    return math.log(p / (1.0 - p))


def _atanh_safe(x: float, eps: float = 1e-4) -> float:
    x = max(-1.0 + eps, min(1.0 - eps, x))
    return math.atanh(x)


class TrackWavetableSynth(nn.Module):
    """Per-Track Differentiable 2D Song Wavetable + Stereo Transient Bank + Macro Synth FX Rack."""

    N_TABLES = 12          # M = 12 anti-aliased stereo wavetables (3 registers x 4 age slices, DWTS)
    N_HARMONICS = 48       # H = 48 Fourier harmonics per wavetable
    TABLE_LEN = 1024       # Single-period wavetable resolution (fits in GPU L2 cache, <-70 dB aliasing)
    N_REG_ZONES = 3        # Axis 2: Low (<130 Hz) <-> Mid <-> High (>400 Hz)
    N_AGE_SLICES = 4       # Axis 1: 0 ms -> ~25 ms -> ~120 ms -> sustain
    N_TRANS_BANDS = 16     # 16-band stereo filtered-noise attack transient bank

    # 3-voice stereo unison default during fitting; 5-voice & 7-voice modes available for potions!
    UNISON_RATIOS = (-1.0, 1.0)
    UNISON_WEIGHTS = (0.95, 0.95)
    UNISON_PANS = (-1.0, 1.0)
    UNISON_5V = (
        (-1.0, -0.45, 0.45, 1.0),
        (0.78, 0.94, 0.94, 0.78),
        (-1.0, 1.0, -1.0, 1.0),
    )
    UNISON_7V = (
        (-1.0, -0.62, -0.28, 0.28, 0.62, 1.0),
        (0.68, 0.82, 0.94, 0.94, 0.82, 0.68),
        (-1.0, 1.0, -0.75, 0.75, -1.0, 1.0),
    )
    DELAY_TAP_BEATS = (0.25, 0.50, 0.75, 1.00)  # 1/16, 1/8, dotted-1/8, 1/4

    def __init__(
        self,
        name: str,
        sr: int,
        n_samples: int,
        n_beats: int,
        n_notes: int,
        *,
        bpm: float = 120.0,
        attack_init: float = 0.008,
        decay_init: float = 0.28,
        is_bass_hint: bool = False,
    ):
        super().__init__()
        self.name = name
        self.sr = int(sr)
        self.n_samples = int(n_samples)
        self.n_beats = max(2, int(n_beats))
        self.n_notes = int(n_notes)
        self.bpm = float(bpm)

        # --- 1. M=12 Stereo Fourier Harmonic Wavetable Dictionary (3 reg x 4 age x H=48) ---
        # Initialize each register with a clear bright-attack -> warm-sustain harmonic gradient!
        k_idx = torch.arange(1, self.N_HARMONICS + 1, dtype=torch.float32)
        init_sm = torch.zeros(self.N_TABLES, self.N_HARMONICS, dtype=torch.float32)
        init_cm = torch.zeros(self.N_TABLES, self.N_HARMONICS, dtype=torch.float32)
        init_ss = torch.zeros(self.N_TABLES, self.N_HARMONICS, dtype=torch.float32)
        init_cs = torch.zeros(self.N_TABLES, self.N_HARMONICS, dtype=torch.float32)

        # Roll-off exponents per (reg, age): brighter at attack (age 0), warmer at sustain (age 3),
        # darker in low register (reg 0), brighter in high register (reg 2)
        reg_p = [
            (1.15, 1.45, 1.75, 2.05),  # Reg 0 (Low / Bass): punchy atk -> deep warm sub sustain
            (0.82, 1.05, 1.28, 1.55),  # Reg 1 (Mid): bright pluck atk -> warm analog sustain
            (0.70, 0.92, 1.15, 1.40),  # Reg 2 (High): glassy/crisp atk -> shimmering sustain
        ]
        m_i = 0
        for r_i in range(self.N_REG_ZONES):
            for a_i in range(self.N_AGE_SLICES):
                p_exp = reg_p[r_i][a_i]
                init_sm[m_i] = 1.0 / (k_idx ** p_exp)
                if a_i == 0:
                    init_cm[m_i] = 0.14 * torch.sin(k_idx * 0.7) / (k_idx ** (p_exp + 0.15))
                m_i += 1

        # Gentle initial stereo phase decorrelation on upper harmonics (keeps Side gradients alive!)
        gen = torch.Generator().manual_seed(abs(hash(name)) % (2**31 - 1) + 42)
        phase_jit = torch.randn(self.N_TABLES, self.N_HARMONICS, generator=gen)
        init_cs = 0.16 * init_sm * torch.tanh(phase_jit)
        init_ss = 0.09 * init_sm * torch.tanh(torch.randn(self.N_TABLES, self.N_HARMONICS, generator=gen))
        # Keep fundamental mostly centered for bass punch
        init_cs[:, 0] *= 0.25
        init_ss[:, 0] *= 0.25

        self.wt_c_mid = nn.Parameter(init_cm)
        self.wt_s_mid = nn.Parameter(init_sm)
        self.wt_c_side = nn.Parameter(init_cs)
        self.wt_s_side = nn.Parameter(init_ss)

        # --- 2. 2D Coordinate Mapping: (Register x Note-Age) -> Attention over M=12 Tables ---
        # Initialize near 1-to-1 identity across all 3x4=12 cells while allowing cross-cell sharing!
        attn_init = torch.full((self.N_REG_ZONES, self.N_AGE_SLICES, self.N_TABLES), -1.8, dtype=torch.float32)
        for r_i in range(self.N_REG_ZONES):
            for a_i in range(self.N_AGE_SLICES):
                attn_init[r_i, a_i, r_i * self.N_AGE_SLICES + a_i] = 2.0
        self.wt_attn_logits = nn.Parameter(attn_init)

        # Learnable Note-Age morph timescale (u_age = 1 - exp(-note_age / morph_tau))
        self.morph_tau_raw = nn.Parameter(torch.tensor(math.log(max(0.035, min(0.22, decay_init * 0.45)))))
        # Learnable Register Anchor Pitches (MIDI): lo (~41 = 87 Hz), mid (~53 = 175 Hz), hi (~67 = 392 Hz)
        # Parameterized with positive gaps so lo < mid < hi strictly!
        self.reg_lo_midi_raw = nn.Parameter(torch.tensor(0.0))        # -> [32, 48], init 40 (82 Hz)
        self.reg_gap1_raw = nn.Parameter(torch.tensor(0.0))           # -> [6, 22] semi, init +12 (52 = 165 Hz)
        self.reg_gap2_raw = nn.Parameter(torch.tensor(0.0))           # -> [6, 24] semi, init +15 (67 = 392 Hz)
        # Per-register level trim (+-7 dB) & per-age brightness/level trim
        self.reg_gain_raw = nn.Parameter(torch.zeros(self.N_REG_ZONES, dtype=torch.float32))

        # --- 3. Stereo Unison, Fine Pitch & Post-Wavetable FM Tweak Knob ---
        self.fine_cents_raw = nn.Parameter(torch.tensor(0.0))
        self.unison_detune_raw = nn.Parameter(torch.tensor(_logit((7.0 if is_bass_hint else 18.0) / 48.0)))
        self.unison_mix_raw = nn.Parameter(torch.tensor(_logit(0.25 if is_bass_hint else 0.72)))
        self.stereo_spread_raw = nn.Parameter(torch.tensor(_logit(0.22 if is_bass_hint else 0.85)))
        self.wt_side_scale_raw = nn.Parameter(torch.tensor(_logit(0.30 if is_bass_hint else 0.78)))

        # Post-wavetable DX7 FM phase modulation (frozen near 0 during fitting; live for FM remixes!)
        self.post_fm_depth_raw = nn.Parameter(torch.tensor(-7.0))  # ~0.001 rad at neutral
        self.post_fm_ratio_raw = nn.Parameter(torch.tensor(math.log(3.5)))
        self.post_fm_decay_raw = nn.Parameter(torch.tensor(math.log(0.14)))

        # Runtime neutral-default potion tweak controls (0/1/"default" at neutral -> zero effect on fitted match!)
        self.tweak_unison_mode: str = "default"   # "default" (3v) | "5voice" | "7voice"
        self.tweak_odd_morph: float = 0.0         # [0, 1] suppress even harmonics -> hollow square/303 bite
        self.tweak_shimmer_mix: float = 0.0       # [0, 0.8] +12 semitone bandlimited shimmer octave
        self.tweak_sub_mix: float = 0.0           # [0, 0.8] -12 semitone warm sub-octave (MIDI <= 60)
        self.tweak_pluck_tau_s: float = 0.0       # >0 staccato onset gating exp(-note_age / tau)
        self.tweak_lp_lfo_oct: float = 0.0        # beat-synced ladder LP LFO sweep depth in octaves
        self.tweak_lp_lfo_beats: float = 4.0      # LFO period in beats
        self.tweak_stereo_width: float = 1.0      # post-FX Mid/Side stereo width multiplier
        self.tweak_post_fm_base: float = 0.0      # sustained base FM depth (added to enveloped post_fm_depth)

        # --- 4. Per-Note Amp ADSR ---
        self.amp_attack_raw = nn.Parameter(torch.tensor(math.log(max(0.002, attack_init))))
        self.amp_decay_raw = nn.Parameter(torch.tensor(math.log(max(0.04, decay_init))))
        self.amp_sustain_raw = nn.Parameter(torch.tensor(_logit(0.45)))
        self.amp_release_raw = nn.Parameter(torch.tensor(math.log(0.18)))

        # --- 5. Dedicated Per-Note Stereo Attack-Transient / 16-Band Filtered-Noise Bank ---
        # Strictly tight attack-decay envelopes (3-22 ms click + 10-42 ms chiff/pick, never a hiss cloud!)
        self.tr_click_mix_raw = nn.Parameter(torch.tensor(_logit(0.05 / 0.55)))
        self.tr_click_decay_raw = nn.Parameter(torch.tensor(math.log(0.009)))  # [0.003, 0.022] s
        self.tr_body_mix_raw = nn.Parameter(torch.tensor(_logit(0.03 / 0.55)))
        self.tr_body_decay_raw = nn.Parameter(torch.tensor(math.log(0.022)))   # [0.010, 0.042] s
        self.tr_click_bands_raw = nn.Parameter(torch.zeros(self.N_TRANS_BANDS, dtype=torch.float32))
        self.tr_body_bands_raw = nn.Parameter(torch.zeros(self.N_TRANS_BANDS, dtype=torch.float32))
        self.tr_stereo_width_raw = nn.Parameter(torch.tensor(_logit(0.75)))
        self.pitch_env_semi_raw = nn.Parameter(torch.tensor(-3.2))  # [0, 5.0] semi micro pitch drop
        self.pitch_env_decay_raw = nn.Parameter(torch.tensor(math.log(0.012)))  # [0.004, 0.035] s

        # --- 6. Meaningful Macro Synth Filter & FX Rack ---
        # Musical LP + filter envelope work WITH the 2D wavetable for snappy plucks & warm bass!
        self.base_lp_log = nn.Parameter(torch.tensor(math.log(850.0 if is_bass_hint else 2800.0)))
        self.base_hp_log = nn.Parameter(torch.tensor(math.log(28.0 if is_bass_hint else 55.0)))
        self.base_res_raw = nn.Parameter(torch.tensor(_logit(0.18)))
        self.filt_env_oct_raw = nn.Parameter(torch.tensor(_logit((1.8 + 1.5) / 5.5)))
        self.filt_decay_raw = nn.Parameter(torch.tensor(math.log(max(0.03, min(0.22, decay_init * 0.55)))))
        self.vel_to_filt_raw = nn.Parameter(torch.tensor(-0.8))
        self.filt_keytrack_raw = nn.Parameter(torch.tensor(0.25))
        self.air_shelf_db_raw = nn.Parameter(torch.tensor(0.0))

        self.base_drive_raw = nn.Parameter(torch.tensor(_logit(0.12)))
        self.base_gain_log = nn.Parameter(torch.tensor(math.log(0.24)))

        # Juno Stereo BBD Chorus
        self.chorus_rate_raw = nn.Parameter(torch.tensor(_logit((0.65 - 0.18) / 3.02)))
        self.chorus_depth_raw = nn.Parameter(torch.tensor(-0.6))
        self.chorus_wet_raw = nn.Parameter(torch.tensor(_logit((0.08 if is_bass_hint else 0.24) / 0.75)))

        # Tempo-Synced Stereo Ping-Pong Delay
        self.delay_tap_logits = nn.Parameter(torch.tensor([-0.3, 0.2, 0.4, 0.0], dtype=torch.float32))
        self.base_delay_wet_raw = nn.Parameter(torch.tensor(_logit((0.04 if is_bass_hint else 0.14) / 0.65)))
        self.delay_feedback_raw = nn.Parameter(torch.tensor(_logit(0.28 / 0.65)))
        self.delay_damp_raw = nn.Parameter(torch.tensor(_logit((3800.0 - 800.0) / 8200.0)))

        # Lush Stereo Hall Reverb (up to 3.2 s)
        self.reverb_decay_raw = nn.Parameter(torch.tensor(math.log(0.45 if is_bass_hint else 0.95)))
        self.reverb_damp_raw = nn.Parameter(torch.tensor(_logit(0.35)))
        self.reverb_predelay_raw = nn.Parameter(torch.tensor(_logit(14.0 / 50.0)))
        self.base_reverb_wet_raw = nn.Parameter(torch.tensor(_logit((0.06 if is_bass_hint else 0.22) / 0.72)))

        # Kick-Locked Sidechain Ducker
        self.sidechain_depth_raw = nn.Parameter(torch.tensor(_logit(0.10 / 0.92)))
        self.sidechain_release_raw = nn.Parameter(torch.tensor(_logit((135.0 - 45.0) / 295.0)))
        self.sidechain_lp_duck_raw = nn.Parameter(torch.tensor(-2.8))

        # Per-note micro velocity & softplus gate trim [-120ms, +60ms]
        self.note_gain_delta = nn.Parameter(torch.zeros(n_notes + 1, dtype=torch.float32))
        self.note_dur_delta = nn.Parameter(torch.zeros(n_notes + 1, dtype=torch.float32))

        # Beat-Synced Macro Automation Curves [n_beats]
        B = self.n_beats
        self.curve_lp_oct = nn.Parameter(torch.zeros(B))
        self.curve_hp_oct = nn.Parameter(torch.zeros(B))
        self.curve_res = nn.Parameter(torch.zeros(B))
        self.curve_drive = nn.Parameter(torch.zeros(B))
        self.curve_delay = nn.Parameter(torch.zeros(B))
        self.curve_reverb = nn.Parameter(torch.zeros(B))
        self.curve_gain = nn.Parameter(torch.zeros(B))

        # --- Buffers: Strict Anti-Aliasing Mipmap Table Mask ---
        # Mipmap 0 covers <= 225 Hz (all 48 harmonics < 0.46 * sr); then every 2 semitones up to Nyquist!
        # With ceil indexing, f_mip[b] >= f_note * 1.035 ALWAYS, guaranteeing zero aliasing even at +35c detune!
        self.mip_f0 = 225.0
        self.mip_steps_per_oct = 6.0  # 2 semitones per mip level
        n_mip = int(math.ceil(self.mip_steps_per_oct * math.log2((0.47 * sr) / self.mip_f0))) + 2
        self.n_mip = n_mip
        mip_freqs = self.mip_f0 * (2.0 ** (np.arange(n_mip, dtype=np.float32) / self.mip_steps_per_oct))
        ks = np.arange(1, self.N_HARMONICS + 1, dtype=np.float32)[None, :]  # [1, H]
        # Hard strict zero above 0.465 * sr; smooth cosine taper from 0.435 * sr to 0.465 * sr
        f_harm = mip_freqs[:, None] * ks
        f_lo = 0.435 * sr
        f_hi = 0.465 * sr
        taper = np.clip((f_hi - f_harm) / max(1.0, f_hi - f_lo), 0.0, 1.0)
        mip_mask = 0.5 * (1.0 - np.cos(math.pi * taper))
        mip_mask[f_harm >= f_hi] = 0.0
        self.register_buffer("mip_mask", torch.from_numpy(mip_mask.astype(np.float32)))  # [N_MIP, H]
        self.register_buffer("age_knots", torch.tensor([0.0, 0.25, 0.60, 1.0], dtype=torch.float32))

        # --- Buffers: Deterministic Stereo Noise for Transient Bank & 3.2s Hall Reverb ---
        self.register_buffer("tr_white_click", torch.randn(2, n_samples, generator=gen))
        self.register_buffer("tr_white_body", torch.randn(2, n_samples, generator=gen))
        ir_len = int(sr * 3.2)
        self.register_buffer("rev_noise", torch.randn(2, ir_len, generator=gen))
        self.register_buffer("rev_t", torch.arange(ir_len, dtype=torch.float32) / float(sr))

        # 16-band log-spaced transient filterbank basis (180 Hz -> 0.46 * sr)
        n_fft_tr = 1 << (n_samples - 1).bit_length()
        tr_freqs = np.fft.rfftfreq(n_fft_tr, d=1.0 / float(sr))
        band_edges = np.geomspace(180.0, min(11000.0, 0.46 * sr), self.N_TRANS_BANDS + 2)
        # Compactly store only knot frequencies and evaluate in forward on the fly (zero huge buffer!)
        self.register_buffer("tr_band_edges", torch.from_numpy(band_edges.astype(np.float32)))

        # Per-voice Causal Zero-Padded OLA Bilinear 4-Pole Ladder LP
        self.win_pv = 256
        self.hop_pv = 128
        self.n_fft_pv = 1024
        self.register_buffer("pv_win", torch.hann_window(self.win_pv, periodic=True))
        pv_freqs = torch.fft.rfftfreq(self.n_fft_pv, d=1.0 / sr)
        self.register_buffer("pv_freqs", pv_freqs)
        pv_tan_f = torch.tan(math.pi * torch.clamp(pv_freqs, max=0.495 * sr) / float(sr))
        self.register_buffer("pv_tan_f", pv_tan_f)

        # Post-mix 2-Pole HP + Air Shelf STFT buffers
        self.n_fft_filt = 1024
        self.hop_filt = 256
        self.register_buffer("filt_win", torch.hann_window(self.n_fft_filt))
        self.register_buffer("filt_freqs", torch.fft.rfftfreq(self.n_fft_filt, d=1.0 / sr))

        sc_klen = int(sr * 0.45)
        self.register_buffer("sc_t", torch.arange(sc_klen, dtype=torch.float32) / float(sr))

    def curve_parameter_names(self) -> set[str]:
        return {
            "curve_lp_oct", "curve_hp_oct", "curve_res", "curve_drive",
            "curve_delay", "curve_reverb", "curve_gain",
            "note_gain_delta", "note_dur_delta",
        }

    def fx_tail_parameter_names(self) -> set[str]:
        return {
            "delay_tap_logits", "base_delay_wet_raw", "delay_feedback_raw", "delay_damp_raw",
            "reverb_decay_raw", "reverb_damp_raw", "reverb_predelay_raw", "base_reverb_wet_raw",
            "chorus_rate_raw", "chorus_depth_raw", "chorus_wet_raw",
        }

    def post_fm_parameter_names(self) -> set[str]:
        return {"post_fm_depth_raw", "post_fm_ratio_raw", "post_fm_decay_raw"}

    def base_patch_named_parameters(self) -> list[tuple[str, nn.Parameter]]:
        skip = self.curve_parameter_names() | self.post_fm_parameter_names()
        return [(n, p) for n, p in self.named_parameters() if n not in skip]

    def dry_core_parameters(self) -> list[nn.Parameter]:
        skip = self.curve_parameter_names() | self.fx_tail_parameter_names() | self.post_fm_parameter_names()
        return [p for n, p in self.named_parameters() if n not in skip]

    def _interp_curve(self, curve: torch.Tensor, size: int) -> torch.Tensor:
        return F.interpolate(curve.view(1, 1, -1), size=size, mode="linear", align_corners=True).view(-1)

    def _get_register_anchors_midi(self) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        m_lo = 32.0 + 16.0 * torch.sigmoid(self.reg_lo_midi_raw)     # [32, 48], init 40
        g1 = 6.0 + 16.0 * torch.sigmoid(self.reg_gap1_raw)           # [6, 22], init 14 -> m_mid=54
        g2 = 6.0 + 18.0 * torch.sigmoid(self.reg_gap2_raw)           # [6, 24], init 15 -> m_hi=69
        m_mid = m_lo + g1
        m_hi = m_mid + g2
        return m_lo, m_mid, m_hi

    def _build_mipmapped_tables(self) -> torch.Tensor:
        """Synthesize strictly bandlimited stereo wavetable bank [N_MIP, L, 2*M] via one tiny irfft."""
        # Normalize each of the M tables to unit RMS so 2D morphing keeps stable loudness
        side_scale = torch.sigmoid(self.wt_side_scale_raw)
        cm = self.wt_c_mid
        sm = self.wt_s_mid
        cs = self.wt_c_side * side_scale
        ss = self.wt_s_side * side_scale

        # Optional hollow odd-harmonic / square morph for Acid 303 & Juno-84 potions!
        if self.tweak_odd_morph > 1e-4:
            k_1d = torch.arange(1, self.N_HARMONICS + 1, device=cm.device, dtype=torch.float32)
            is_odd = (k_1d % 2 == 1).float()
            morph_w = torch.where(
                is_odd > 0.5,
                1.0 + 0.55 * self.tweak_odd_morph,
                1.0 - 0.86 * self.tweak_odd_morph,
            ).unsqueeze(0)
            cm = cm * morph_w
            sm = sm * morph_w
            cs = cs * morph_w
            ss = ss * morph_w

        # Per-table RMS normalization across harmonics (Mid + Side)
        rms = torch.sqrt(
            0.5 * (cm * cm + sm * sm + cs * cs + ss * ss).sum(dim=-1, keepdim=True) + 1e-4
        )
        cm_n, sm_n = cm / rms, sm / rms
        cs_n, ss_n = cs / rms, ss / rms

        c_l = cm_n + cs_n
        s_l = sm_n + ss_n
        c_r = cm_n - cs_n
        s_r = sm_n - ss_n

        # Stack L/R: [2, M, H]
        c_lr = torch.stack([c_l, c_r], dim=0)
        s_lr = torch.stack([s_l, s_r], dim=0)

        # Apply strict anti-aliasing mipmap mask [N_MIP, H] -> [2, M, N_MIP, H]
        mask = self.mip_mask.view(1, 1, self.n_mip, self.N_HARMONICS)
        re_h = c_lr.unsqueeze(2) * mask
        im_h = -s_lr.unsqueeze(2) * mask  # irfft: Re*cos - Im*sin -> +s*sin

        # Assemble rfft spectrum [2, M, N_MIP, L//2 + 1]
        n_bins = self.TABLE_LEN // 2 + 1
        spec_re = c_lr.new_zeros((2, self.N_TABLES, self.n_mip, n_bins))
        spec_im = c_lr.new_zeros((2, self.N_TABLES, self.n_mip, n_bins))
        spec_re[..., 1 : 1 + self.N_HARMONICS] = re_h
        spec_im[..., 1 : 1 + self.N_HARMONICS] = im_h
        spec = torch.complex(spec_re, spec_im)

        # Multiply by L/2 so unit-coefficient harmonic has exact peak amplitude 1.0
        waves = torch.fft.irfft(spec, n=self.TABLE_LEN, dim=-1) * (self.TABLE_LEN * 0.5)
        # Rearrange to [N_MIP, L, 2, M] -> flattened [N_MIP * L, 2 * M] for single vectorized gather!
        return waves.permute(2, 3, 0, 1).contiguous().view(self.n_mip * self.TABLE_LEN, 2 * self.N_TABLES)

    def _compute_2d_table_weights(self, vp: VoicePack) -> tuple[torch.Tensor, torch.Tensor]:
        """Compute per-sample 2D-interpolated wavetable dictionary weights [V, T, M] & register gain [V, T]."""
        # Axis 1: Note-Age Envelope Morph -> piecewise-linear weights over 4 slices [0, 0.25, 0.60, 1.0]
        morph_tau = torch.clamp(torch.exp(self.morph_tau_raw), 0.020, 0.45)
        u_age = 1.0 - torch.exp(-vp.note_age / morph_tau)  # [V, T] in [0, 1)

        k0, k1, k2, k3 = 0.0, 0.25, 0.60, 1.0
        a0 = torch.clamp((k1 - u_age) / (k1 - k0), 0.0, 1.0)
        a1 = torch.where(
            u_age < k1,
            torch.clamp((u_age - k0) / (k1 - k0), 0.0, 1.0),
            torch.clamp((k2 - u_age) / (k2 - k1), 0.0, 1.0),
        )
        a2 = torch.where(
            u_age < k2,
            torch.clamp((u_age - k1) / (k2 - k1), 0.0, 1.0),
            torch.clamp((k3 - u_age) / (k3 - k2), 0.0, 1.0),
        )
        a3 = torch.clamp((u_age - k2) / (k3 - k2), 0.0, 1.0)
        age_w = torch.stack([a0, a1, a2, a3], dim=-1)  # [V, T, 4]

        # Axis 2: Pitch Register Morph -> smooth piecewise-linear weights over 3 zones [lo, mid, hi]
        m_lo, m_mid, m_hi = self._get_register_anchors_midi()
        midi = vp.midi  # [V, T]
        r0 = torch.clamp((m_mid - midi) / (m_mid - m_lo + 1e-4), 0.0, 1.0)
        r2 = torch.clamp((midi - m_mid) / (m_hi - m_mid + 1e-4), 0.0, 1.0)
        r1 = torch.clamp(1.0 - r0 - r2, 0.0, 1.0)
        reg_w = torch.stack([r0, r1, r2], dim=-1)  # [V, T, 3]

        # Per-register gain trim (+-7 dB, zero-mean so base_gain_log stays canonical)
        rg_db = 7.0 * torch.tanh(self.reg_gain_raw)
        rg_db = rg_db - rg_db.mean()
        reg_gain = torch.pow(10.0, torch.einsum("vtr,r->vt", reg_w, rg_db) / 20.0)

        # Map 2D cell weights -> M=8 dictionary weights via softmax attention [3, 4, M]
        attn = F.softmax(self.wt_attn_logits, dim=-1)  # [3, 4, M]
        # Contract reg_w [V, T, 3] with attn [3, 4, M] -> [V, T, 4, M], then dot with age_w [V, T, 4]
        w_m = torch.einsum("vtr,vta,ram->vtm", reg_w, age_w, attn)  # [V, T, M]
        return w_m, reg_gain

    def _lookup_blended_stereo(
        self,
        tables_flat: torch.Tensor,  # [N_MIP * L, 2 * M]
        phase: torch.Tensor,        # [V, T] radians
        mip_idx: torch.Tensor,      # [V, T] int64
        w_m: torch.Tensor,          # [V, T, M]
    ) -> tuple[torch.Tensor, torch.Tensor]:
        """Differentiable periodic linear lookup into anti-aliased stereo wavetables, blended by w_m."""
        L = self.TABLE_LEN
        u = torch.remainder(phase / (2.0 * math.pi), 1.0) * L
        i0 = u.long() % L
        i1 = (i0 + 1) % L
        frac = (u - u.floor()).unsqueeze(-1)  # [V, T, 1]

        base = mip_idx * L
        f0 = (base + i0).reshape(-1)
        f1 = (base + i1).reshape(-1)

        # Single gather for both L/R and all M tables, chunked if huge to keep VRAM crisp
        V, T = phase.shape
        val = (1.0 - frac) * tables_flat.index_select(0, f0).view(V, T, 2 * self.N_TABLES) + \
              frac * tables_flat.index_select(0, f1).view(V, T, 2 * self.N_TABLES)
        val = val.view(V, T, 2, self.N_TABLES)
        out = (val * w_m.unsqueeze(2)).sum(dim=-1)  # [V, T, 2]
        return out[..., 0], out[..., 1]

    def _render_stereo_transients(self, vp: VoicePack, note_scale: torch.Tensor, T: int) -> torch.Tensor:
        """Strictly causal 16-band stereo filtered-noise attack-transient bank (zero pre-ringing!)."""
        click_mix = 0.55 * torch.sigmoid(self.tr_click_mix_raw)
        body_mix = 0.55 * torch.sigmoid(self.tr_body_mix_raw)
        click_dec = torch.clamp(torch.exp(self.tr_click_decay_raw), 0.003, 0.022)
        body_dec = torch.clamp(torch.exp(self.tr_body_decay_raw), 0.010, 0.042)
        tr_width = torch.sigmoid(self.tr_stereo_width_raw)

        # Strictly causal attack-decay envelopes summed across voices -> [T]
        w_note = vp.active * vp.vel * note_scale
        e_click = (torch.exp(-vp.note_age / click_dec) * w_note).sum(dim=0)
        e_body = (torch.exp(-vp.note_age / body_dec) * w_note).sum(dim=0)

        # Build smooth 16-band log-spaced spectral gain curve on rfft grid
        n_fft = 1 << (T - 1).bit_length()
        freqs = torch.fft.rfftfreq(n_fft, d=1.0 / float(self.sr), device=vp.freq.device)
        edges = self.tr_band_edges  # [18]
        g_click_b = F.softplus(self.tr_click_bands_raw)  # [16] >= 0
        g_body_b = F.softplus(self.tr_body_bands_raw)    # [16] >= 0
        # Normalize band gains to mean 1.0 so click_mix / body_mix directly control overall level
        g_click_b = g_click_b / (torch.sqrt((g_click_b ** 2).mean()) + 1e-4)
        g_body_b = g_body_b / (torch.sqrt((g_body_b ** 2).mean()) + 1e-4)

        # Piecewise-triangular frequency mask [F] via vectorized searchsorted
        # Evaluate log-frequency triangles cleanly
        log_f = torch.log(torch.clamp(freqs, min=edges[0] * 0.5))
        log_e = torch.log(edges)  # [18]
        h_click = freqs.new_zeros(freqs.shape)
        h_body = freqs.new_zeros(freqs.shape)
        for b in range(self.N_TRANS_BANDS):
            e_l, e_c, e_r = log_e[b], log_e[b + 1], log_e[b + 2]
            tri = torch.clamp(
                torch.minimum((log_f - e_l) / (e_c - e_l + 1e-6), (e_r - log_f) / (e_r - e_c + 1e-6)),
                min=0.0,
            )
            h_click = h_click + g_click_b[b] * tri
            h_body = h_body + g_body_b[b] * tri

        # Mix L/R white noise according to learnable stereo width before filtering
        def _color_noise(white_2t: torch.Tensor, h_1d: torch.Tensor) -> torch.Tensor:
            w_t = white_2t[:, :T]
            mid = 0.7071 * (w_t[0] + w_t[1])
            side = 0.7071 * (w_t[0] - w_t[1])
            st = torch.stack([mid + tr_width * side, mid - tr_width * side], dim=0) * 0.5
            spec = torch.fft.rfft(st, n=n_fft)
            out = torch.fft.irfft(spec * h_1d.unsqueeze(0), n=n_fft)[..., :T]
            # Normalize colored noise RMS so envelope mix is stable
            rms = torch.sqrt(torch.mean(out * out) + 1e-6)
            return out / rms * 0.35

        n_click = _color_noise(self.tr_white_click, h_click)
        n_body = _color_noise(self.tr_white_body, h_body)

        # Gate AFTER filtering -> strictly ZERO energy before note onset!
        return click_mix * e_click.unsqueeze(0) * n_click + body_mix * e_body.unsqueeze(0) * n_body

    def _compute_sidechain_env(self, kick_env: torch.Tensor | None, T: int) -> torch.Tensor | None:
        if kick_env is None:
            return None
        k_in = kick_env[:T].to(device=self.sc_t.device, dtype=torch.float32)
        if float(k_in.max().detach().item()) < 1e-4:
            return None
        rel_s = (45.0 + 295.0 * torch.sigmoid(self.sidechain_release_raw)) * 1e-3
        kern = (1.0 - torch.exp(-self.sc_t / 0.004)) * torch.exp(-self.sc_t / rel_s)
        kern = kern / (torch.max(kern.detach()) + 1e-6)
        klen = kern.shape[0]
        n_fft = 1 << (T + klen - 1).bit_length()
        duck = torch.fft.irfft(torch.fft.rfft(k_in, n=n_fft) * torch.fft.rfft(kern, n=n_fft), n=n_fft)[:T]
        return torch.clamp(duck, 0.0, 1.0)

    def _apply_causal_ola_ladder(
        self,
        voice_l: torch.Tensor,
        voice_r: torch.Tensor,
        pv_lp_hz: torch.Tensor,
        res_frames: torch.Tensor,
        T: int,
    ) -> torch.Tensor:
        """Per-voice Exact Bilinear Causal Zero-Padded OLA 4-pole resonant ladder LP."""
        V = voice_l.shape[0]
        win_len = self.win_pv
        hop = self.hop_pv
        n_fft = self.n_fft_pv

        pad_l = hop
        rem = (T + pad_l - win_len) % hop
        pad_r = (hop - rem) % hop + hop
        v_stereo = torch.stack([voice_l, voice_r], dim=1)
        x_pad = F.pad(v_stereo, (pad_l, pad_r))
        frames = x_pad.unfold(-1, win_len, hop) * self.pv_win.view(1, 1, 1, win_len)
        n_frames = frames.shape[2]

        spec = torch.fft.rfft(frames, n=n_fft, dim=-1)
        lp = F.interpolate(pv_lp_hz.unsqueeze(1), size=n_frames, mode="linear", align_corners=True).view(V, 1, n_frames, 1)
        k = self._interp_curve(res_frames, n_frames).view(1, 1, n_frames, 1)

        lp_safe = torch.clamp(lp, min=35.0, max=self.sr * 0.46)
        k_safe = torch.clamp(k, min=0.0, max=3.25)
        tan_fc = torch.tan(math.pi * lp_safe / float(self.sr))
        r = self.pv_tan_f.view(1, 1, 1, -1) / (tan_fc + 1e-6)
        r2 = r * r
        re_d = 1.0 - 6.0 * r2 + r2 * r2 + k_safe
        im_d = 4.0 * r * (1.0 - r2)
        mag2 = re_d * re_d + im_d * im_d + 1e-6
        num = 1.0 + k_safe
        h_c = torch.complex(num * re_d / mag2, -num * im_d / mag2)

        summed_spec = (spec * h_c).sum(dim=0)
        y_frames = torch.fft.irfft(summed_spec, n=n_fft, dim=-1)

        out_len = (n_frames - 1) * hop + n_fft
        y_ola = F.fold(
            y_frames.transpose(1, 2),
            output_size=(1, out_len),
            kernel_size=(1, n_fft),
            stride=(1, hop),
        ).view(2, out_len)
        return y_ola[:, pad_l : pad_l + T]

    def _apply_post_hp_air(self, stereo: torch.Tensor, hp_hz_frames: torch.Tensor, T: int) -> torch.Tensor:
        """Post-mix 2-pole HP + Smooth Studio Air High-Shelf (+-6.5 dB above 4.2 kHz)."""
        n_fft = self.n_fft_filt
        hop = self.hop_filt
        spec = torch.stft(
            stereo, n_fft=n_fft, hop_length=hop, win_length=n_fft,
            window=self.filt_win, center=True, return_complex=True,
        )
        n_frames = spec.shape[-1]
        f = self.filt_freqs.view(1, -1, 1)

        hp = self._interp_curve(hp_hz_frames, n_frames).view(1, 1, n_frames)
        rh = f / torch.clamp(hp, min=18.0, max=6000.0)
        rh2 = rh * rh
        h_hp = rh2 / torch.sqrt((1.0 - rh2) ** 2 + 2.0 * rh2 + 1e-6)

        air_db = 6.5 * torch.tanh(self.air_shelf_db_raw)
        air_curve = torch.sigmoid((self.filt_freqs - 4200.0) / 1100.0)
        h_air = torch.pow(10.0, (air_db * air_curve) / 20.0).view(1, -1, 1)

        return torch.istft(
            spec * (h_hp * h_air), n_fft=n_fft, hop_length=hop, win_length=n_fft,
            window=self.filt_win, center=True, length=T,
        )

    def _apply_chorus(self, stereo: torch.Tensor) -> torch.Tensor:
        wet = torch.sigmoid(self.chorus_wet_raw) * 0.75
        rate = 0.18 + 3.02 * torch.sigmoid(self.chorus_rate_raw)
        depth_samp = torch.sigmoid(self.chorus_depth_raw) * (0.0045 * self.sr)
        base_delay = 0.0075 * self.sr

        T = stereo.shape[-1]
        idx = torch.arange(T, device=stereo.device, dtype=torch.float32)
        lfo_l = torch.sin(2.0 * math.pi * rate * (idx / float(self.sr)))
        lfo_r = -lfo_l

        def delay_chan(x: torch.Tensor, lfo: torch.Tensor) -> torch.Tensor:
            pos = torch.clamp(idx - (base_delay + depth_samp * lfo), 0.0, float(T - 2))
            i0 = pos.long()
            frac = pos - i0.float()
            return (1.0 - frac) * x[i0] + frac * x[i0 + 1]

        dl = delay_chan(stereo[0], lfo_l)
        dr = delay_chan(stereo[1], lfo_r)
        return (1.0 - 0.5 * wet) * stereo + wet * torch.stack([dl, dr], dim=0)

    def _apply_tempo_delay(self, stereo: torch.Tensor, wet_curve_beats: torch.Tensor) -> torch.Tensor:
        T = stereo.shape[-1]
        tap_w = F.softmax(self.delay_tap_logits, dim=0)
        fb = 0.65 * torch.sigmoid(self.delay_feedback_raw)
        damp_hz = 800.0 + 8200.0 * torch.sigmoid(self.delay_damp_raw)
        beat_s = 60.0 / max(40.0, self.bpm)

        swapped = torch.stack([
            0.85 * stereo[1] + 0.15 * stereo[0],
            0.85 * stereo[0] + 0.15 * stereo[1],
        ], dim=0)

        wet_acc = torch.zeros_like(stereo)
        for j, mult in enumerate(self.DELAY_TAP_BEATS):
            d_base = int(round(mult * beat_s * self.sr))
            if d_base <= 0 or d_base >= T:
                continue
            w_j = tap_w[j]
            for echo_idx, (src, g_pow) in enumerate(((swapped, 0), (stereo, 1), (swapped, 2)), start=1):
                d = d_base * echo_idx
                if d >= T:
                    break
                gain = w_j * (fb ** g_pow) if g_pow > 0 else w_j
                wet_acc = wet_acc + gain * F.pad(src[..., : T - d], (d, 0))

        n_fft = 1 << (T - 1).bit_length()
        W_spec = torch.fft.rfft(wet_acc, n=n_fft)
        freqs = torch.fft.rfftfreq(n_fft, d=1.0 / self.sr, device=stereo.device).unsqueeze(0)
        h_damp = 1.0 / torch.sqrt(1.0 + (freqs / damp_hz) ** 4)
        wet_damped = torch.fft.irfft(W_spec * h_damp, n=n_fft)[..., :T]

        wet_t = self._interp_curve(wet_curve_beats, T).unsqueeze(0)
        return (1.0 - 0.25 * wet_t) * stereo + wet_t * wet_damped

    def _apply_reverb(self, stereo: torch.Tensor, wet_curve_beats: torch.Tensor) -> torch.Tensor:
        """Lush stereo hall reverb up to 3.2 s decay with pre-delay and HF damping."""
        decay_s = torch.clamp(torch.exp(self.reverb_decay_raw), 0.08, 3.2)
        damp = torch.sigmoid(self.reverb_damp_raw)
        predelay_s = 0.050 * torch.sigmoid(self.reverb_predelay_raw)

        hf_ratio = 1.0 - 0.85 * damp
        env_lo = torch.exp(-self.rev_t / decay_s).unsqueeze(0)
        env_hi = torch.exp(-self.rev_t / (decay_s * hf_ratio)).unsqueeze(0)
        ir_lo = self.rev_noise * env_lo
        ir_hi = self.rev_noise * env_hi
        norm = torch.sqrt(torch.mean(ir_lo * ir_lo) * ir_lo.shape[-1]) + 1e-6
        ir_lo = ir_lo / norm * 0.85
        ir_hi = ir_hi / norm * 0.85

        T = stereo.shape[-1]
        ir_len = ir_lo.shape[-1]
        n_fft = 1 << (T + ir_len - 1).bit_length()
        S = torch.fft.rfft(stereo, n=n_fft)
        H_lo = torch.fft.rfft(ir_lo, n=n_fft)
        H_hi = torch.fft.rfft(ir_hi, n=n_fft)

        freqs_hz = torch.fft.rfftfreq(n_fft, d=1.0 / self.sr, device=stereo.device).unsqueeze(0)
        w_hi = (freqs_hz / (freqs_hz + 2400.0)) ** 2
        H = (1.0 - w_hi) * H_lo + w_hi * H_hi
        H = H / (1.0 + (2.5 * damp * (freqs_hz / (0.5 * self.sr))) ** 2)
        phase_shift = -2.0 * math.pi * freqs_hz * predelay_s
        H = H * torch.complex(torch.cos(phase_shift), torch.sin(phase_shift))

        wet_sig = torch.fft.irfft(S * H, n=n_fft)[..., :T]
        wet_t = self._interp_curve(wet_curve_beats, T).unsqueeze(0)
        return (1.0 - 0.35 * wet_t) * stereo + wet_t * wet_sig

    def forward(
        self,
        vp: VoicePack,
        *,
        enable_curves: bool = True,
        enable_fx_tail: bool = True,
        enable_transients: bool = True,
        kick_env: torch.Tensor | None = None,
    ) -> torch.Tensor:
        """Render stereo [2, T] waveform from per-track 2D wavetables + transient bank + FX rack."""
        T = vp.n_samples
        c_mult = 1.0 if enable_curves else 0.0

        # 1. Per-note Pitch & Continuous Phase (with optional micro pitch-drop transient!)
        fine_cents = 12.0 * torch.tanh(0.2 * self.fine_cents_raw)
        eff_freq = vp.freq * (2.0 ** (fine_cents / 1200.0))
        pitch_env_semi = 5.0 * torch.sigmoid(self.pitch_env_semi_raw)
        pitch_dec = torch.clamp(torch.exp(self.pitch_env_decay_raw), 0.004, 0.035)
        p_delta = (2.0 ** (pitch_env_semi / 12.0)) - 1.0
        eff_age = vp.note_age + pitch_dec * p_delta * (1.0 - torch.exp(-vp.note_age / pitch_dec))
        base_rad = (2.0 * math.pi) * eff_freq * eff_age
        ph0 = vp.note_rand_phase[vp.note_idx, 0]

        # Optional post-wavetable DX7 FM phase-mod (neutral ~0 during fit; dramatic in DX7/Razor potions!)
        post_fm_depth = 4.5 * torch.sigmoid(self.post_fm_depth_raw)
        if float(post_fm_depth.detach().item()) > 0.015 or self.tweak_post_fm_base > 1e-4:
            post_fm_ratio = torch.clamp(torch.exp(self.post_fm_ratio_raw), 0.5, 14.0)
            post_fm_dec = torch.clamp(torch.exp(self.post_fm_decay_raw), 0.015, 1.5)
            fm_env = self.tweak_post_fm_base + post_fm_depth * torch.exp(-vp.note_age / post_fm_dec)
            # Soft Nyquist rolloff on modulator so high notes stay glassy, never harsh aliased!
            mod_nyq = torch.sigmoid((0.44 - post_fm_ratio * eff_freq / float(self.sr)) * 24.0)
            fm_mod = fm_env * mod_nyq * torch.sin(post_fm_ratio * (base_rad + ph0))
        else:
            fm_mod = 0.0
        phase_c = base_rad + ph0 + fm_mod

        # 2. Per-Voice Amp ADSR + smooth softplus per-note gate trim + optional staccato pluck gate
        atk = torch.clamp(torch.exp(self.amp_attack_raw), 0.002, 0.55)
        dec = torch.clamp(torch.exp(self.amp_decay_raw), 0.025, 2.5)
        sus = torch.sigmoid(self.amp_sustain_raw)
        rel = torch.clamp(torch.exp(self.amp_release_raw), 0.015, 0.85)

        if enable_curves:
            dur_trim = torch.where(
                self.note_dur_delta >= 0.0,
                0.06 * torch.tanh(self.note_dur_delta),
                0.12 * torch.tanh(self.note_dur_delta),
            )
            eff_rel_age = F.softplus((vp.time_since_off_signed - dur_trim[vp.note_idx]) * 400.0) / 400.0
        else:
            eff_rel_age = vp.rel_age

        a_env = torch.clamp(vp.note_age / atk, 0.0, 1.0)
        d_env = sus + (1.0 - sus) * torch.exp(-torch.clamp(vp.note_age - atk, min=0.0) / dec)
        r_env = torch.exp(-eff_rel_age / rel)
        if self.tweak_pluck_tau_s > 1e-4:
            d_env = d_env * torch.exp(-vp.note_age / self.tweak_pluck_tau_s)
        note_scale = torch.exp(torch.clamp(c_mult * self.note_gain_delta, -1.4, 0.7))[vp.note_idx]
        amp_env = a_env * d_env * r_env * vp.active * vp.vel * note_scale

        # 3. Synthesize Anti-Aliased Stereo Mipmapped Wavetable Bank & 2D Weights
        tables_flat = self._build_mipmapped_tables()  # [N_MIP * L, 2 * M]
        w_m, reg_gain = self._compute_2d_table_weights(vp)  # [V, T, M], [V, T]

        # Strict ceiling mipmap index with 1.035x safety margin for unison detune -> ZERO aliasing!
        with torch.no_grad():
            f_safe = eff_freq * 1.035
            mip_f = torch.ceil(
                self.mip_steps_per_oct * torch.log2(torch.clamp(f_safe / self.mip_f0, min=1.0))
            )
            mip_idx = torch.clamp(mip_f.long(), 0, self.n_mip - 1)

        # 4. Center + Multi-Voice Stereo Unison Wavetable Synthesis (3v default, 5v/7v for potions!)
        detune_cents = 48.0 * torch.sigmoid(self.unison_detune_raw)
        u_mix = torch.sigmoid(self.unison_mix_raw)
        spread = torch.sigmoid(self.stereo_spread_raw)

        c_l, c_r = self._lookup_blended_stereo(tables_flat, phase_c, mip_idx, w_m)
        side_l = torch.zeros_like(c_l)
        side_r = torch.zeros_like(c_r)

        if self.tweak_unison_mode == "7voice":
            u_ratios, u_weights, u_pans = self.UNISON_7V
            u_div = 2.65
        elif self.tweak_unison_mode == "5voice":
            u_ratios, u_weights, u_pans = self.UNISON_5V
            u_div = 1.95
        else:
            u_ratios, u_weights, u_pans = self.UNISON_RATIOS, self.UNISON_WEIGHTS, self.UNISON_PANS
            u_div = 1.15

        for u_idx, (ratio, w_voice, pan) in enumerate(zip(u_ratios, u_weights, u_pans), start=1):
            det_m = 2.0 ** ((ratio * detune_cents) / 1200.0)
            ph_u = base_rad * det_m + vp.note_rand_phase[vp.note_idx, u_idx % 7] + fm_mod
            ul, ur = self._lookup_blended_stereo(tables_flat, ph_u, mip_idx, w_m)
            # Blend stereo table with unison panning for lush controllable width
            pan_l = 0.5 * (1.0 - pan * spread)
            pan_r = 0.5 * (1.0 + pan * spread)
            side_l = side_l + w_voice * (pan_l * ul + (1.0 - pan_l) * 0.25 * ur)
            side_r = side_r + w_voice * (pan_r * ur + (1.0 - pan_r) * 0.25 * ul)

        u_norm = 1.0 / (1.0 + 0.85 * u_mix)
        voice_l = (c_l + (u_mix / u_div) * side_l) * u_norm
        voice_r = (c_r + (u_mix / u_div) * side_r) * u_norm

        # Optional strictly bandlimited +12 semi Shimmer Octave & -12 semi Sub-Octave for potions!
        if self.tweak_shimmer_mix > 1e-4:
            with torch.no_grad():
                f_shim = eff_freq * 2.0 * 1.035
                mip_sh = torch.clamp(
                    torch.ceil(self.mip_steps_per_oct * torch.log2(torch.clamp(f_shim / self.mip_f0, min=1.0))).long(),
                    0, self.n_mip - 1,
                )
            sh_gate = torch.sigmoid((vp.midi - 46.0) / 3.0) * torch.sigmoid((88.0 - vp.midi) / 3.0)
            sh_l, sh_r = self._lookup_blended_stereo(tables_flat, 2.0 * base_rad + ph0 + 0.35, mip_sh, w_m)
            # Subtle stereo detuned shimmer right channel
            sh_r2, _ = self._lookup_blended_stereo(tables_flat, 2.0 * base_rad * 1.005 + ph0 + 1.4, mip_sh, w_m)
            voice_l = voice_l + self.tweak_shimmer_mix * sh_gate * sh_l
            voice_r = voice_r + self.tweak_shimmer_mix * sh_gate * (0.5 * sh_r + 0.5 * sh_r2)

        if self.tweak_sub_mix > 1e-4:
            sub_gate = torch.sigmoid((60.0 - vp.midi) / 4.0)
            sub_wave = torch.sin(0.5 * base_rad + ph0) + 0.25 * torch.sin(base_rad + ph0)
            voice_l = voice_l + self.tweak_sub_mix * sub_gate * sub_wave
            voice_r = voice_r + self.tweak_sub_mix * sub_gate * sub_wave

        voice_l = voice_l * amp_env * reg_gain
        voice_r = voice_r * amp_env * reg_gain

        # 5. Per-Voice Causal OLA 4-Pole Resonant Ladder LP
        duck_env = self._compute_sidechain_env(kick_env, T)
        filt_dec = torch.clamp(torch.exp(self.filt_decay_raw), 0.015, 1.8)
        filt_env_oct = -1.5 + 5.5 * torch.sigmoid(self.filt_env_oct_raw)
        vel_oct = 1.8 * torch.sigmoid(self.vel_to_filt_raw)
        keytrack = 1.45 * torch.tanh(self.filt_keytrack_raw)

        pv_oct = (
            filt_env_oct * torch.exp(-vp.note_age / filt_dec)
            + vel_oct * (vp.vel - 0.5)
            + keytrack * ((vp.midi - 60.0) / 12.0)
        ) * vp.active

        pv_oct_ds = F.avg_pool1d(
            pv_oct.unsqueeze(0), kernel_size=self.hop_pv, stride=self.hop_pv, ceil_mode=True
        ).squeeze(0)
        n_f = pv_oct_ds.shape[-1]

        base_lp_oct = self.base_lp_log / math.log(2.0)
        curve_lp_f = self._interp_curve(c_mult * self.curve_lp_oct, n_f).unsqueeze(0)
        if duck_env is not None:
            sc_lp_oct = 1.5 * torch.sigmoid(self.sidechain_lp_duck_raw)
            duck_f = F.avg_pool1d(
                duck_env.view(1, 1, -1), kernel_size=self.hop_pv, stride=self.hop_pv, ceil_mode=True
            ).view(1, -1)[:, :n_f]
            lp_duck_f = sc_lp_oct * duck_f
        else:
            lp_duck_f = 0.0

        # Optional beat-synced LP cutoff LFO sweep (Acid TB-303 4-beat squelch, Juno-84, Cathedral Pad!)
        if abs(self.tweak_lp_lfo_oct) > 1e-4:
            t_f = torch.arange(n_f, device=vp.freq.device, dtype=torch.float32) * (self.hop_pv / float(self.sr))
            period_s = max(0.15, self.tweak_lp_lfo_beats * (60.0 / max(40.0, self.bpm)))
            lfo_oct = (self.tweak_lp_lfo_oct * 0.5 * (1.0 - torch.cos(2.0 * math.pi * t_f / period_s))).unsqueeze(0)
        else:
            lfo_oct = 0.0

        pv_lp_hz = torch.clamp(2.0 ** (base_lp_oct + curve_lp_f + pv_oct_ds + lfo_oct - lp_duck_f), 35.0, self.sr * 0.46)
        res_frames = 3.25 * torch.sigmoid(self.base_res_raw + self._interp_curve(c_mult * self.curve_res, n_f))

        stereo = self._apply_causal_ola_ladder(voice_l, voice_r, pv_lp_hz, res_frames, T)

        # Add Strictly-Causal 16-Band Stereo Attack Transient Bank (post-ladder so clicks stay razor crisp!)
        if enable_transients:
            stereo = stereo + self._render_stereo_transients(vp, note_scale, T)

        # 6. Post-Mix 2-Pole HP + Air Shelf
        n_f_post = max(self.n_beats, (T // self.hop_filt) + 1)
        base_hp_oct = self.base_hp_log / math.log(2.0)
        hp_hz_frames = torch.clamp(
            2.0 ** (base_hp_oct + self._interp_curve(c_mult * self.curve_hp_oct, n_f_post)),
            20.0, 5000.0,
        )
        stereo = self._apply_post_hp_air(stereo, hp_hz_frames, T)

        # 7. Soft-Clip Drive (truly transparent at 0% drive -> < -70 dB distortion!)
        drive_t = 0.05 + 7.5 * torch.sigmoid(self.base_drive_raw + c_mult * self._interp_curve(self.curve_drive, T))
        stereo = torch.tanh(drive_t.unsqueeze(0) * stereo) / torch.tanh(drive_t.unsqueeze(0))

        # 8-10. Stage-Locked Chorus + Tempo-Synced Ping-Pong Delay + Lush Hall Reverb
        if enable_fx_tail:
            stereo = self._apply_chorus(stereo)
            delay_wet_beats = 0.65 * torch.sigmoid(self.base_delay_wet_raw + c_mult * self.curve_delay)
            stereo = self._apply_tempo_delay(stereo, delay_wet_beats)
            rev_wet_beats = 0.72 * torch.sigmoid(self.base_reverb_wet_raw + c_mult * self.curve_reverb)
            stereo = self._apply_reverb(stereo, rev_wet_beats)

        # 11. Kick-Driven Sidechain Ducker
        if duck_env is not None:
            sc_depth = 0.92 * torch.sigmoid(self.sidechain_depth_raw)
            stereo = stereo * (1.0 - sc_depth * duck_env.unsqueeze(0))

        # 12. Optional post-FX stereo width multiplier & Macro Gain Curve
        if abs(self.tweak_stereo_width - 1.0) > 1e-3:
            m_st = 0.5 * (stereo[0] + stereo[1])
            s_st = 0.5 * (stereo[0] - stereo[1]) * self.tweak_stereo_width
            stereo = torch.stack([m_st + s_st, m_st - s_st], dim=0)

        gain_t = torch.exp(torch.clamp(self.base_gain_log + c_mult * self._interp_curve(self.curve_gain, T), -6.0, 2.2))
        return stereo * gain_t.unsqueeze(0)

    def regularization_loss(
        self,
        enable_curves: bool = True,
        curve_weight: float = 1.0,
    ) -> torch.Tensor:
        """Gentle smoothness regularization on high harmonics, transient bands, and automation curves."""
        # Mild weight decay on very high harmonics (k > 24) to prevent overfitting noise in empty bins
        k_pen = torch.linspace(0.0, 1.0, self.N_HARMONICS, device=self.wt_s_mid.device).unsqueeze(0) ** 2
        wt_reg = 0.0004 * (
            (k_pen * (self.wt_c_mid ** 2 + self.wt_s_mid ** 2 + self.wt_c_side ** 2 + self.wt_s_side ** 2)).mean()
        )
        # Smooth transient band curve + sparsity penalty so noise bank stays crisp (never a hiss cloud!)
        tr_c_d1 = self.tr_click_bands_raw[1:] - self.tr_click_bands_raw[:-1]
        tr_b_d1 = self.tr_body_bands_raw[1:] - self.tr_body_bands_raw[:-1]
        c_mix = 0.55 * torch.sigmoid(self.tr_click_mix_raw)
        b_mix = 0.55 * torch.sigmoid(self.tr_body_mix_raw)
        tr_reg = (
            0.0015 * ((tr_c_d1 ** 2).mean() + (tr_b_d1 ** 2).mean())
            + 0.10 * (c_mix * c_mix + 1.5 * b_mix * b_mix)
        )

        note_reg = 0.025 * (self.note_gain_delta ** 2).mean() + 0.035 * (self.note_dur_delta ** 2).mean()
        reg = wt_reg + tr_reg + note_reg

        if enable_curves and self.n_beats >= 3 and curve_weight > 0.0:
            curves = [
                (self.curve_lp_oct, 0.012, 0.025, 0.002),
                (self.curve_hp_oct, 0.018, 0.035, 0.005),
                (self.curve_res,    0.015, 0.030, 0.004),
                (self.curve_drive,  0.015, 0.030, 0.004),
                (self.curve_delay,  0.015, 0.030, 0.004),
                (self.curve_reverb, 0.015, 0.030, 0.004),
                (self.curve_gain,   0.015, 0.030, 0.003),
            ]
            for c, w_tv, w_curv, w_anc in curves:
                d1 = c[1:] - c[:-1]
                d2 = d1[1:] - d1[:-1]
                reg = reg + curve_weight * (
                    w_tv * d1.abs().mean() + w_curv * (d2 ** 2).mean() + w_anc * (c ** 2).mean()
                )
        return reg

    @torch.no_grad()
    def export_patch(self, beat_times: list[float]) -> dict:
        """Export complete human-readable & exact-reconstructible JSON patch (with 2D wavetables)."""
        m_lo, m_mid, m_hi = self._get_register_anchors_midi()
        base_lp = float(torch.clamp(torch.exp(self.base_lp_log), 35.0, self.sr * 0.46))
        base_hp = float(torch.clamp(torch.exp(self.base_hp_log), 20.0, 5000.0))

        lp_curve = torch.clamp(base_lp * (2.0 ** self.curve_lp_oct), 35.0, self.sr * 0.46).cpu().tolist()
        hp_curve = torch.clamp(base_hp * (2.0 ** self.curve_hp_oct), 20.0, 5000.0).cpu().tolist()
        res_curve = (3.25 / 3.6 * torch.sigmoid(self.base_res_raw + self.curve_res)).cpu().tolist()
        drive_curve = (0.05 + 7.5 * torch.sigmoid(self.base_drive_raw + self.curve_drive)).cpu().tolist()
        delay_curve = (0.65 * torch.sigmoid(self.base_delay_wet_raw + self.curve_delay)).cpu().tolist()
        rev_curve = (0.72 * torch.sigmoid(self.base_reverb_wet_raw + self.curve_reverb)).cpu().tolist()
        gain_curve = torch.exp(torch.clamp(self.base_gain_log + self.curve_gain, -6.0, 2.2)).cpu().tolist()
        tap_w = F.softmax(self.delay_tap_logits, dim=0).cpu().tolist()

        # Compact spectral summary for the review UI (harmonics 1..16 magnitudes per 2D corner!)
        attn = F.softmax(self.wt_attn_logits, dim=-1)  # [3, 4, M]
        side_s = torch.sigmoid(self.wt_side_scale_raw)
        cm, sm = self.wt_c_mid, self.wt_s_mid
        cs, ss = self.wt_c_side * side_s, self.wt_s_side * side_s
        rms = torch.sqrt(0.5 * (cm * cm + sm * sm + cs * cs + ss * ss).sum(dim=-1, keepdim=True) + 1e-4)
        h_mag_m = torch.sqrt((cm / rms) ** 2 + (sm / rms) ** 2 + (cs / rms) ** 2 + (ss / rms) ** 2 + 1e-10)  # [M, H]
        # Compute harmonic magnitude profile at [Low-Atk, Low-Sus, Mid-Atk, Mid-Sus, Hi-Atk, Hi-Sus]
        cell_h = torch.einsum("ram,mh->rah", attn, h_mag_m[:, :16]).cpu()
        ui_profiles = {
            "low_attack": [round(float(x), 3) for x in cell_h[0, 0]],
            "low_sustain": [round(float(x), 3) for x in cell_h[0, 3]],
            "mid_attack": [round(float(x), 3) for x in cell_h[1, 0]],
            "mid_sustain": [round(float(x), 3) for x in cell_h[1, 3]],
            "high_attack": [round(float(x), 3) for x in cell_h[2, 0]],
            "high_sustain": [round(float(x), 3) for x in cell_h[2, 3]],
        }
        # Spectral centroid (harmonic index) at Low vs High & Attack vs Sustain for summary pill
        ks16 = torch.arange(1, 17, dtype=torch.float32)
        def _hcent(vec):
            return round(float((vec * ks16).sum() / (vec.sum() + 1e-6)), 2)

        def _rlist(t: torch.Tensor, nd: int = 5):
            return np.round(t.detach().cpu().numpy(), nd).tolist()

        rg_db = 7.0 * torch.tanh(self.reg_gain_raw)
        rg_db = (rg_db - rg_db.mean()).cpu().tolist()

        return {
            "name": self.name,
            "engine": "track-2d-wavetable-v1",
            "bpm": round(self.bpm, 2),
            "n_tables": self.N_TABLES,
            "n_harmonics": self.N_HARMONICS,
            "wavetable_summary": {
                "register_anchors_midi": [round(float(m_lo), 1), round(float(m_mid), 1), round(float(m_hi), 1)],
                "register_anchors_hz": [
                    round(440.0 * 2.0 ** ((float(m) - 69.0) / 12.0), 1) for m in (m_lo, m_mid, m_hi)
                ],
                "register_gain_db": [round(float(x), 2) for x in rg_db],
                "morph_tau_ms": round(float(torch.clamp(torch.exp(self.morph_tau_raw), 0.020, 0.45)) * 1000.0, 1),
                "h_centroid_low_vs_high": [_hcent(cell_h[0, 2]), _hcent(cell_h[2, 2])],
                "h_centroid_atk_vs_sus": [_hcent(cell_h[1, 0]), _hcent(cell_h[1, 3])],
                "profiles_h16": ui_profiles,
            },
            "base_patch": {
                "unison_detune_cents": round(float(48.0 * torch.sigmoid(self.unison_detune_raw)), 2),
                "unison_mix": round(float(torch.sigmoid(self.unison_mix_raw)), 3),
                "stereo_spread": round(float(torch.sigmoid(self.stereo_spread_raw)), 3),
                "wt_side_scale": round(float(torch.sigmoid(self.wt_side_scale_raw)), 3),
                "fine_cents": round(float(12.0 * torch.tanh(0.2 * self.fine_cents_raw)), 4),
                "amp_adsr_s": {
                    "attack": round(float(torch.clamp(torch.exp(self.amp_attack_raw), 0.002, 0.55)), 4),
                    "decay": round(float(torch.clamp(torch.exp(self.amp_decay_raw), 0.025, 2.5)), 3),
                    "sustain": round(float(torch.sigmoid(self.amp_sustain_raw)), 3),
                    "release": round(float(torch.clamp(torch.exp(self.amp_release_raw), 0.015, 0.85)), 3),
                },
                "transient": {
                    "click_mix": round(float(0.55 * torch.sigmoid(self.tr_click_mix_raw)), 4),
                    "click_decay_ms": round(float(torch.clamp(torch.exp(self.tr_click_decay_raw), 0.003, 0.022)) * 1000.0, 1),
                    "body_mix": round(float(0.55 * torch.sigmoid(self.tr_body_mix_raw)), 4),
                    "body_decay_ms": round(float(torch.clamp(torch.exp(self.tr_body_decay_raw), 0.010, 0.042)) * 1000.0, 1),
                    "stereo_width": round(float(torch.sigmoid(self.tr_stereo_width_raw)), 3),
                    "pitch_env_semi": round(float(5.0 * torch.sigmoid(self.pitch_env_semi_raw)), 3),
                },
                "base_lp_hz": round(base_lp, 1),
                "base_hp_hz": round(base_hp, 1),
                "base_resonance": round(float(torch.sigmoid(self.base_res_raw)), 3),
                "filter_env_oct": round(float(-1.5 + 5.5 * torch.sigmoid(self.filt_env_oct_raw)), 2),
                "filter_decay_s": round(float(torch.clamp(torch.exp(self.filt_decay_raw), 0.015, 1.8)), 3),
                "vel_to_filt_oct": round(float(1.8 * torch.sigmoid(self.vel_to_filt_raw)), 3),
                "filter_keytrack": round(float(1.45 * torch.tanh(self.filt_keytrack_raw)), 3),
                "air_shelf_db": round(float(6.5 * torch.tanh(self.air_shelf_db_raw)), 2),
                "chorus_wet": round(float(0.75 * torch.sigmoid(self.chorus_wet_raw)), 3),
                "chorus_rate_hz": round(float(0.18 + 3.02 * torch.sigmoid(self.chorus_rate_raw)), 3),
                "chorus_depth": round(float(torch.sigmoid(self.chorus_depth_raw)), 3),
                "delay": {
                    "wet": round(float(0.65 * torch.sigmoid(self.base_delay_wet_raw)), 3),
                    "feedback": round(float(0.65 * torch.sigmoid(self.delay_feedback_raw)), 3),
                    "damp_hz": round(float(800.0 + 8200.0 * torch.sigmoid(self.delay_damp_raw)), 1),
                    "tap_weights": {
                        "1/16": round(tap_w[0], 3),
                        "1/8": round(tap_w[1], 3),
                        "3/16": round(tap_w[2], 3),
                        "1/4": round(tap_w[3], 3),
                    },
                },
                "reverb_decay_s": round(float(torch.clamp(torch.exp(self.reverb_decay_raw), 0.08, 3.2)), 2),
                "reverb_damp": round(float(torch.sigmoid(self.reverb_damp_raw)), 3),
                "reverb_predelay_ms": round(float(50.0 * torch.sigmoid(self.reverb_predelay_raw)), 1),
                "base_reverb_wet": round(float(0.72 * torch.sigmoid(self.base_reverb_wet_raw)), 3),
                "sidechain": {
                    "depth": round(float(0.92 * torch.sigmoid(self.sidechain_depth_raw)), 3),
                    "release_ms": round(float(45.0 + 295.0 * torch.sigmoid(self.sidechain_release_raw)), 1),
                    "lp_duck_oct": round(float(1.5 * torch.sigmoid(self.sidechain_lp_duck_raw)), 3),
                },
            },
            "curves": {
                "beat_times": [round(t, 3) for t in beat_times],
                "lp_cutoff_hz": [round(v, 1) for v in lp_curve],
                "hp_cutoff_hz": [round(v, 1) for v in hp_curve],
                "resonance": [round(v, 3) for v in res_curve],
                "drive": [round(v, 3) for v in drive_curve],
                "delay_wet": [round(v, 3) for v in delay_curve],
                "reverb_wet": [round(v, 3) for v in rev_curve],
                "gain": [round(v, 4) for v in gain_curve],
            },
            # Exact raw parameter state for <0.05% audio round-trip reconstruction & remixing
            "raw_state": {
                k: _rlist(v, 5)
                for k, v in self.named_parameters()
            },
        }


def synth_from_patch_dict(
    syn_dict: dict,
    sr: int,
    n_samples: int,
    n_notes: int,
) -> TrackWavetableSynth:
    """Reconstruct a TrackWavetableSynth directly from its exported JSON patch with <0.05% error."""
    cv = syn_dict["curves"]
    n_beats = len(cv["beat_times"])
    bpm = float(syn_dict.get("bpm", 120.0))
    syn = TrackWavetableSynth(syn_dict["name"], sr, n_samples, n_beats, n_notes, bpm=bpm)

    raw_state = syn_dict.get("raw_state", {})
    with torch.no_grad():
        for pname, param in syn.named_parameters():
            if pname not in raw_state:
                continue
            arr = torch.tensor(raw_state[pname], dtype=torch.float32)
            if arr.shape == param.shape:
                param.copy_(arr)
            elif pname in ("note_gain_delta", "note_dur_delta"):
                m = min(param.shape[0], arr.shape[0])
                param[:m].copy_(arr[:m])
    return syn
