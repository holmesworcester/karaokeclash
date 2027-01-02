"""Differentiable Hybrid Super-Synth v2 (Subtractive + 7-Voice Supersaw + FM + Wavetable
-> Per-Voice Fast Ladder LP -> HP + Dual-Peak Formant + 10-Band Body EQ -> Drive -> Chorus
-> Tempo-Synced Ping-Pong Delay -> Pre-Delayed Bright/Dark Reverb -> Kick Sidechain Ducker).

Designed for high-fidelity tweakable karaoke synthesis:
  - Per-voice fast 4-pole resonant ladder LP (n_fft=256, hop=64 = 2.67 ms at 24 kHz)
  - 7-voice JP-8000 stereo supersaw + PWM pulse + sub + 5-ratio FM + noise + 16-harmonic wavetable
  - Bounded per-note duration/gate trim ([-120ms, +60ms]) & velocity refinement
  - Fixed-Hz dual-peak formant filter (with coarse-to-fine Q annealing) + smooth 10-band body EQ
  - Tempo-synced musical ping-pong delay tap bank [1/16, 1/8, dotted-1/8, 1/4]
  - Pre-delayed stereo reverb with frequency-dependent HF damping
  - Kick-driven differentiable sidechain ducker (gain + optional LP duck)
  - 14 diverse preset archetypes for multi-start tournament initialization
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np
from scipy import signal
import torch
import torch.nn as nn
import torch.nn.functional as F

from hit_snap import VerifiedNote


@dataclass
class VoicePack:
    freq: torch.Tensor         # [V, T] Hz
    midi: torch.Tensor         # [V, T] float32 MIDI pitch (60 when silent)
    base_phase: torch.Tensor   # [V, T] radians (integrated freq)
    note_age: torch.Tensor     # [V, T] seconds since note_on
    rel_age: torch.Tensor      # [V, T] seconds since note_off (0 while held)
    note_dur: torch.Tensor     # [V, T] seconds duration of active note
    gate: torch.Tensor         # [V, T] 1 while held, 0 in release/silent
    active: torch.Tensor       # [V, T] 1 while held or in release tail
    vel: torch.Tensor          # [V, T] measured note velocity
    note_idx: torch.Tensor     # [V, T] int64 note index (0 = silent)
    n_notes: int
    n_voices: int
    sr: int
    n_samples: int

    def to(self, device: torch.device | str) -> "VoicePack":
        return VoicePack(
            freq=self.freq.to(device),
            midi=self.midi.to(device),
            base_phase=self.base_phase.to(device),
            note_age=self.note_age.to(device),
            rel_age=self.rel_age.to(device),
            note_dur=self.note_dur.to(device),
            gate=self.gate.to(device),
            active=self.active.to(device),
            vel=self.vel.to(device),
            note_idx=self.note_idx.to(device),
            n_notes=self.n_notes,
            n_voices=self.n_voices,
            sr=self.sr,
            n_samples=self.n_samples,
        )


def pack_notes_to_voices(
    notes: list[VerifiedNote],
    n_samples: int,
    sr: int,
    max_voices: int = 8,
    max_release_s: float = 0.85,
) -> VoicePack:
    """Greedily pack polyphonic notes into V non-overlapping monophonic voice lanes."""
    sorted_notes = sorted(notes, key=lambda n: (n.start, n.pitch))
    lanes: list[list[tuple[int, VerifiedNote]]] = []
    lane_free_at: list[float] = []

    for idx, n in enumerate(sorted_notes, start=1):
        placed = False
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
            placed = True
        elif len(lanes) < max_voices:
            lanes.append([(idx, n)])
            lane_free_at.append(n.end + 0.08)
            placed = True
        if not placed:
            v = int(np.argmin(lane_free_at))
            lanes[v].append((idx, n))
            lane_free_at[v] = n.end + 0.08

    V = max(1, len(lanes))
    freq = np.full((V, n_samples), 110.0, dtype=np.float32)
    midi = np.full((V, n_samples), 60.0, dtype=np.float32)
    note_age = np.zeros((V, n_samples), dtype=np.float32)
    rel_age = np.zeros((V, n_samples), dtype=np.float32)
    note_dur = np.full((V, n_samples), 0.25, dtype=np.float32)
    gate = np.zeros((V, n_samples), dtype=np.float32)
    active = np.zeros((V, n_samples), dtype=np.float32)
    vel = np.zeros((V, n_samples), dtype=np.float32)
    note_idx = np.zeros((V, n_samples), dtype=np.int64)

    t_grid = np.arange(n_samples, dtype=np.float32) / float(sr)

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
            note_age[v, s0:s_end] = np.maximum(0.0, t_grid[s0:s_end] - n.start)
            note_dur[v, s0:s_end] = max(0.025, n.end - n.start)
            gate[v, s0:s_off] = 1.0
            if s_end > s_off:
                rel_age[v, s_off:s_end] = np.maximum(0.0, t_grid[s_off:s_end] - n.end)
            active[v, s0:s_end] = 1.0
            vel[v, s0:s_end] = n.velocity
            note_idx[v, s0:s_end] = idx

    dt_phase = (2.0 * math.pi / sr) * freq.astype(np.float64)
    base_phase = np.cumsum(dt_phase, axis=1).astype(np.float32)

    return VoicePack(
        freq=torch.from_numpy(freq),
        midi=torch.from_numpy(midi),
        base_phase=torch.from_numpy(base_phase),
        note_age=torch.from_numpy(note_age),
        rel_age=torch.from_numpy(rel_age),
        note_dur=torch.from_numpy(note_dur),
        gate=torch.from_numpy(gate),
        active=torch.from_numpy(active),
        vel=torch.from_numpy(vel),
        note_idx=torch.from_numpy(note_idx),
        n_notes=len(sorted_notes),
        n_voices=V,
        sr=sr,
        n_samples=n_samples,
    )


def slice_voice_pack(vp: VoicePack, sample_ranges: list[tuple[int, int]]) -> VoicePack:
    """Concatenate one or more [s0, s1) sample slices of a VoicePack into a compact VoicePack."""
    valid = [(max(0, s0), min(vp.n_samples, s1)) for s0, s1 in sample_ranges if s1 > s0]
    if not valid:
        return vp
    cat = lambda t: torch.cat([t[:, s0:s1] for s0, s1 in valid], dim=1)
    freq = cat(vp.freq)
    n_samples = int(freq.shape[1])
    return VoicePack(
        freq=freq,
        midi=cat(vp.midi),
        base_phase=cat(vp.base_phase),
        note_age=cat(vp.note_age),
        rel_age=cat(vp.rel_age),
        note_dur=cat(vp.note_dur),
        gate=cat(vp.gate),
        active=cat(vp.active),
        vel=cat(vp.vel),
        note_idx=cat(vp.note_idx),
        n_notes=vp.n_notes,
        n_voices=vp.n_voices,
        sr=vp.sr,
        n_samples=n_samples,
    )


def extract_kick_envelope(
    drums_stereo: np.ndarray | None,
    sr: int,
    bpm: float = 120.0,
    n_samples: int | None = None,
    allow_beat_fallback: bool = False,
) -> torch.Tensor:
    """Extract normalized kick-onset pulse envelope in [0, 1] from drums audio (40–110 Hz).

    Produces clean 5ms raised-cosine onset impulses at real kick drum hits (strictly 0.0 during
    drum-less intros/breakdowns) so the synth can convolve them with a differentiable
    sidechain release curve.
    """
    if drums_stereo is None or len(drums_stereo) < 256:
        T = int(n_samples or sr)
        return torch.zeros(T, dtype=torch.float32)

    T = int(n_samples) if n_samples is not None else len(drums_stereo)
    d = drums_stereo[:T]
    mono = np.mean(d.astype(np.float64), axis=1) if d.ndim == 2 else d.astype(np.float64)
    if len(mono) < T:
        mono = np.pad(mono, (0, T - len(mono)))

    nyq = 0.5 * sr
    sos = signal.butter(3, [40.0 / nyq, 110.0 / nyq], btype="bandpass", output="sos")
    padlen = min(len(mono) - 1, 3 * (2 * len(sos) + 1))
    if padlen < 12:
        return torch.zeros(T, dtype=torch.float32)
    kb = signal.sosfiltfilt(sos, mono, padlen=padlen)
    rect = np.abs(kb)

    # Fast 3ms-attack / 22ms-decay peak envelope
    atk_a = math.exp(-1.0 / max(1.0, 0.003 * sr))
    rel_a = math.exp(-1.0 / max(1.0, 0.022 * sr))
    # Vectorized approximation via short smooth + peak detection (fast in C/scipy)
    win_len = max(7, int(round(0.012 * sr)) | 1)
    kern = np.hanning(win_len)
    kern /= np.sum(kern)
    env = np.convolve(rect, kern, mode="same")

    peak_global = float(np.max(env))
    if peak_global < 0.018:
        if allow_beat_fallback and bpm > 30.0:
            imp = np.zeros(T, dtype=np.float32)
            step = int(round((60.0 / bpm) * sr))
            for idx in range(0, T, max(1, step)):
                imp[idx] = 1.0
            return torch.from_numpy(imp)
        return torch.zeros(T, dtype=torch.float32)

    p99 = float(np.percentile(env, 99))
    norm_ref = max(p99, peak_global * 0.75, 1e-6)
    env_norm = np.clip(env / norm_ref, 0.0, 1.0)

    # Detect kick peaks spaced by at least 160 ms above floor threshold
    min_dist = max(1, int(round(0.16 * sr)))
    height_thresh = max(0.22, 0.04 / norm_ref)
    peaks, props = signal.find_peaks(env_norm, distance=min_dist, height=height_thresh, prominence=0.10)

    impulses = np.zeros(T, dtype=np.float32)
    # Place a crisp 4ms leading-edge pulse slightly before the 40-110Hz peak (kick transient)
    lead_shift = int(round(0.006 * sr))
    for p_idx in peaks:
        onset = max(0, int(p_idx) - lead_shift)
        amp = float(np.clip(env_norm[p_idx], 0.0, 1.0))
        impulses[onset] = max(impulses[onset], amp)

    return torch.from_numpy(impulses)


def polyblep_saw(phase: torch.Tensor, dt: torch.Tensor) -> torch.Tensor:
    """Differentiable anti-aliased PolyBLEP sawtooth from phase (rad) and dt = freq/sr."""
    u = torch.remainder(phase / (2.0 * math.pi), 1.0)
    saw = 2.0 * u - 1.0
    dt_safe = torch.clamp(dt, min=1e-5, max=0.45)
    t1 = u / dt_safe
    corr1 = torch.where(u < dt_safe, t1 + t1 - t1 * t1 - 1.0, torch.zeros_like(u))
    t2 = (u - 1.0) / dt_safe
    corr2 = torch.where(u > 1.0 - dt_safe, t2 * t2 + t2 + t2 + 1.0, torch.zeros_like(u))
    return saw - corr1 - corr2


def polyblep_pulse(phase: torch.Tensor, dt: torch.Tensor, width: torch.Tensor) -> torch.Tensor:
    """Differentiable anti-aliased PolyBLEP pulse wave with pulse width in (0.08, 0.5)."""
    s1 = polyblep_saw(phase, dt)
    s2 = polyblep_saw(phase + 2.0 * math.pi * width, dt)
    return 0.5 * (s1 - s2)


# 14 diverse preset archetypes for multi-start tournament initialization (§C1)
ARCHETYPE_NAMES_V2: tuple[str, ...] = (
    "juno_pluck",
    "juno_pad",
    "edm_supersaw_pluck",
    "edm_supersaw_lead",
    "dx7_epiano",
    "dx7_fm_bell",
    "dx7_fm_bass",
    "moog_sub_bass",
    "acid_303_bass",
    "hollow_choir_formant",
    "string_machine",
    "percussive_piano",
    "bright_brass_stab",
    "clean_guitar_pluck",
)

LEGACY_ARCHETYPE_MAP = {
    "supersaw": "edm_supersaw_lead",
    "sub_bass": "moog_sub_bass",
    "fm_pluck": "dx7_fm_bell",
    "piano_keys": "percussive_piano",
}


def _logit(p: float, eps: float = 1e-4) -> float:
    p = max(eps, min(1.0 - eps, p))
    return math.log(p / (1.0 - p))


# Spec per archetype: osc_logits[6] (saw, pulse, sub, fm, noise, wt) + key timbral priors
ARCHETYPE_CONFIGS: dict[str, dict] = {
    "juno_pluck": dict(
        osc=[0.8, 1.1, -0.4, -1.4, -2.8, -0.8], pw=0.28, detune=12.0, umix=0.55, spread=0.65,
        lp=950.0, hp=60.0, res=0.35, f_env=2.4, f_dec=0.14, atk=0.005, dec=0.22, sus=0.25, rel=0.14,
        chorus=0.40, delay=0.14, rev=0.18, rev_dec=0.65, rev_hf=0.45, formant=0.05, sc=0.08,
    ),
    "juno_pad": dict(
        osc=[0.6, 1.2, -0.5, -1.2, -2.5, -0.5], pw=0.24, detune=18.0, umix=0.75, spread=0.85,
        lp=1400.0, hp=80.0, res=0.22, f_env=0.6, f_dec=0.45, atk=0.08, dec=0.75, sus=0.75, rel=0.48,
        chorus=0.55, delay=0.12, rev=0.34, rev_dec=1.25, rev_hf=0.50, formant=0.10, sc=0.08,
    ),
    "edm_supersaw_pluck": dict(
        osc=[1.8, -0.3, -0.8, -1.0, -2.4, -0.8], pw=0.35, detune=26.0, umix=0.90, spread=0.92,
        lp=1100.0, hp=120.0, res=0.28, f_env=3.0, f_dec=0.11, atk=0.004, dec=0.18, sus=0.18, rel=0.16,
        chorus=0.25, delay=0.28, rev=0.28, rev_dec=0.95, rev_hf=0.88, formant=0.05, sc=0.35,
    ),
    "edm_supersaw_lead": dict(
        osc=[1.9, 0.1, -0.7, -0.8, -2.2, -0.7], pw=0.38, detune=30.0, umix=0.92, spread=0.94,
        lp=4200.0, hp=140.0, res=0.22, f_env=1.4, f_dec=0.18, atk=0.006, dec=0.32, sus=0.65, rel=0.22,
        chorus=0.30, delay=0.30, rev=0.32, rev_dec=1.10, rev_hf=0.90, formant=0.05, sc=0.40,
    ),
    "dx7_epiano": dict(
        osc=[-1.4, -1.6, -1.2, 1.8, -3.2, -0.4], pw=0.45, detune=6.0, umix=0.15, spread=0.45,
        lp=3200.0, hp=70.0, res=0.12, f_env=0.8, f_dec=0.25, atk=0.005, dec=0.55, sus=0.35, rel=0.25,
        fm=[0.5, 1.1, 0.2, 0.8, 0.9], fm_env=1.6, fm_dec=0.22,
        chorus=0.38, delay=0.12, rev=0.22, rev_dec=0.85, rev_hf=0.65, formant=0.05, sc=0.04,
    ),
    "dx7_fm_bell": dict(
        osc=[-1.8, -2.0, -2.0, 2.1, -2.8, -0.6], pw=0.45, detune=8.0, umix=0.20, spread=0.55,
        lp=5500.0, hp=140.0, res=0.12, f_env=1.2, f_dec=0.18, atk=0.003, dec=0.38, sus=0.15, rel=0.32,
        fm=[0.2, 0.8, 1.2, 1.4, 1.8], fm_env=2.1, fm_dec=0.18,
        chorus=0.25, delay=0.25, rev=0.30, rev_dec=1.15, rev_hf=0.85, formant=0.05, sc=0.05,
    ),
    "dx7_fm_bass": dict(
        osc=[0.2, -0.4, 0.6, 1.5, -3.6, -1.2], pw=0.45, detune=4.0, umix=0.10, spread=0.15,
        lp=900.0, hp=30.0, res=0.22, f_env=1.8, f_dec=0.10, atk=0.004, dec=0.20, sus=0.45, rel=0.09,
        fm=[0.8, 1.3, 0.5, 0.2, 0.1], fm_env=1.7, fm_dec=0.09,
        chorus=0.08, delay=0.03, rev=0.05, rev_dec=0.25, rev_hf=0.35, formant=0.04, sc=0.25,
    ),
    "moog_sub_bass": dict(
        osc=[0.9, 0.3, 1.6, -0.8, -3.8, -1.0], pw=0.42, detune=5.0, umix=0.18, spread=0.12,
        lp=360.0, hp=26.0, res=0.28, f_env=1.6, f_dec=0.14, atk=0.005, dec=0.24, sus=0.62, rel=0.10,
        chorus=0.06, delay=0.02, rev=0.04, rev_dec=0.25, rev_hf=0.30, formant=0.04, sc=0.30,
    ),
    "acid_303_bass": dict(
        osc=[1.5, 0.6, 0.2, -1.4, -3.5, -1.2], pw=0.25, detune=4.0, umix=0.12, spread=0.15,
        lp=480.0, hp=35.0, res=0.68, f_env=2.8, f_dec=0.12, atk=0.004, dec=0.18, sus=0.35, rel=0.09,
        drive=0.48, chorus=0.08, delay=0.08, rev=0.08, rev_dec=0.35, rev_hf=0.45, formant=0.04, sc=0.20,
    ),
    "hollow_choir_formant": dict(
        osc=[0.4, 1.1, -0.8, -0.4, -1.8, 0.3], pw=0.46, detune=16.0, umix=0.65, spread=0.78,
        lp=2600.0, hp=140.0, res=0.18, f_env=0.3, f_dec=0.45, atk=0.07, dec=0.80, sus=0.82, rel=0.45,
        chorus=0.45, delay=0.12, rev=0.35, rev_dec=1.15, rev_hf=0.55,
        formant=0.72, f1=520.0, f2=1280.0, sc=0.04,
    ),
    "string_machine": dict(
        osc=[1.2, 0.7, -0.9, -0.9, -2.2, 0.1], pw=0.22, detune=22.0, umix=0.85, spread=0.90,
        lp=3400.0, hp=180.0, res=0.20, f_env=0.4, f_dec=0.50, atk=0.09, dec=0.85, sus=0.85, rel=0.52,
        chorus=0.62, delay=0.10, rev=0.36, rev_dec=1.30, rev_hf=0.60,
        formant=0.35, f1=480.0, f2=1950.0, sc=0.05,
    ),
    "percussive_piano": dict(
        osc=[0.3, 0.1, -0.6, 1.1, -2.6, 0.4], pw=0.35, detune=7.0, umix=0.25, spread=0.48,
        lp=2600.0, hp=75.0, res=0.16, f_env=1.9, f_dec=0.20, atk=0.004, dec=0.42, sus=0.22, rel=0.22,
        fm=[0.7, 0.9, 0.4, 0.3, 0.2], fm_env=1.2, fm_dec=0.16,
        chorus=0.18, delay=0.10, rev=0.20, rev_dec=0.75, rev_hf=0.60, formant=0.12, sc=0.05,
    ),
    "bright_brass_stab": dict(
        osc=[1.6, 0.5, -0.6, -0.6, -2.4, -0.4], pw=0.30, detune=15.0, umix=0.70, spread=0.72,
        lp=1800.0, hp=100.0, res=0.32, f_env=2.4, f_dec=0.18, atk=0.014, dec=0.32, sus=0.58, rel=0.18,
        drive=0.32, chorus=0.28, delay=0.14, rev=0.22, rev_dec=0.85, rev_hf=0.75,
        formant=0.20, f1=620.0, f2=1850.0, sc=0.12,
    ),
    "clean_guitar_pluck": dict(
        osc=[0.2, 0.6, -1.2, 0.7, -2.8, 0.5], pw=0.20, detune=6.0, umix=0.20, spread=0.42,
        lp=2400.0, hp=110.0, res=0.20, f_env=2.1, f_dec=0.15, atk=0.004, dec=0.26, sus=0.15, rel=0.16,
        chorus=0.22, delay=0.20, rev=0.20, rev_dec=0.70, rev_hf=0.65, formant=0.18, f1=540.0, f2=1700.0, sc=0.06,
    ),
}


class DifferentiableSuperSynth(nn.Module):
    """Differentiable Hybrid Super-Synth v2 + Beat-Synced Automation Curves."""

    FM_RATIOS = (1.0, 2.0, 3.0, 4.0, 7.0)
    SUPERSAW_RATIOS = (-1.0, -0.62, -0.28, 0.28, 0.62, 1.0)
    SUPERSAW_WEIGHTS = (0.65, 0.80, 0.92, 0.92, 0.80, 0.65)
    SUPERSAW_PHASES = (0.71, 1.93, 3.17, 4.31, 5.23, 6.07)
    SUPERSAW_PANS = (-1.0, 1.0, -1.0, 1.0, -1.0, 1.0)
    DELAY_TAP_BEATS = (0.25, 0.50, 0.75, 1.00)  # 1/16, 1/8, dotted-1/8, 1/4
    N_WT_HARMONICS = 16
    N_BODY_EQ_BANDS = 10

    def __init__(
        self,
        name: str,
        sr: int,
        n_samples: int,
        n_beats: int,
        n_notes: int,
        *,
        bpm: float = 120.0,
        attack_init: float = 0.01,
        decay_init: float = 0.25,
        archetype: str = "edm_supersaw_lead",
    ):
        super().__init__()
        self.name = name
        self.sr = sr
        self.n_samples = n_samples
        self.n_beats = max(2, n_beats)
        self.n_notes = n_notes
        self.bpm = float(bpm)

        # --- Oscillator Bank (6-way mix: saw, pulse, sub, fm, noise, wt) ---
        self.osc_logits = nn.Parameter(torch.zeros(6, dtype=torch.float32))
        self.pulse_width_raw = nn.Parameter(torch.tensor(0.0))
        self.unison_detune_raw = nn.Parameter(torch.tensor(-0.5))
        self.unison_mix_raw = nn.Parameter(torch.tensor(0.4))
        self.stereo_spread_raw = nn.Parameter(torch.tensor(0.3))
        self.fine_cents_raw = nn.Parameter(torch.tensor(0.0))

        # Regularized 16-harmonic learnable wavetable
        init_wt = torch.tensor([1.0 / (k ** 0.85) for k in range(1, self.N_WT_HARMONICS + 1)], dtype=torch.float32)
        self.wt_amps_raw = nn.Parameter(init_wt)
        self.wt_phases = nn.Parameter(torch.zeros(self.N_WT_HARMONICS, dtype=torch.float32))

        # Fixed-ratio FM operator bank
        self.fm_depths_raw = nn.Parameter(torch.tensor([-0.6, -1.2, -1.6, -1.8, -2.2], dtype=torch.float32))
        self.fm_feedback_raw = nn.Parameter(torch.tensor(-2.0))
        self.fm_env_amt_raw = nn.Parameter(torch.tensor(0.3))
        self.fm_decay_raw = nn.Parameter(torch.tensor(math.log(max(0.04, decay_init))))

        # Amp ADSR
        self.amp_attack_raw = nn.Parameter(torch.tensor(math.log(max(0.003, attack_init))))
        self.amp_decay_raw = nn.Parameter(torch.tensor(math.log(max(0.05, decay_init))))
        self.amp_sustain_raw = nn.Parameter(torch.tensor(0.5))
        self.amp_release_raw = nn.Parameter(torch.tensor(math.log(0.18)))

        # Per-voice fast 4-pole ladder LP envelope, velocity, and keytracking
        self.filt_env_oct_raw = nn.Parameter(torch.tensor(0.0))      # -> [-1.5, +4.0] oct
        self.filt_decay_raw = nn.Parameter(torch.tensor(math.log(max(0.04, decay_init * 0.75))))
        self.vel_to_filt_raw = nn.Parameter(torch.tensor(-0.5))      # -> [0, 2.0] oct
        self.filt_keytrack_raw = nn.Parameter(torch.tensor(0.25))    # -> [-0.85, +0.85] oct/oct

        # Base Filter & Drive
        self.base_lp_log = nn.Parameter(torch.tensor(math.log(2200.0)))
        self.base_hp_log = nn.Parameter(torch.tensor(math.log(45.0)))
        self.base_res_raw = nn.Parameter(torch.tensor(-1.2))
        self.base_drive_raw = nn.Parameter(torch.tensor(-1.4))
        self.base_gain_log = nn.Parameter(torch.tensor(math.log(0.22)))

        # Dual-Peak Formant Filter (fixed-Hz parallel resonant peaks in n_fft=1024 stage)
        self.formant_f1_raw = nn.Parameter(torch.tensor(_logit((550.0 - 250.0) / 950.0)))   # [250, 1200] Hz
        self.formant_f2_raw = nn.Parameter(torch.tensor(_logit((1550.0 - 900.0) / 2300.0))) # [900, 3200] Hz
        self.formant_q1_raw = nn.Parameter(torch.tensor(-0.3))
        self.formant_q2_raw = nn.Parameter(torch.tensor(-0.3))
        self.formant_g1_raw = nn.Parameter(torch.tensor(0.0))        # -> [0.35, 2.0]
        self.formant_g2_raw = nn.Parameter(torch.tensor(-0.2))       # -> [0.35, 2.0]
        self.formant_mix_raw = nn.Parameter(torch.tensor(-2.4))      # -> [0, 1]

        # Smooth 10-Band Log-Spaced Body EQ (80 Hz -> 10 kHz, clamped +-9 dB)
        self.body_eq_db_raw = nn.Parameter(torch.zeros(self.N_BODY_EQ_BANDS, dtype=torch.float32))

        # Juno Stereo Chorus
        self.chorus_rate_raw = nn.Parameter(torch.tensor(math.log(0.65)))
        self.chorus_depth_raw = nn.Parameter(torch.tensor(-1.0))
        self.chorus_wet_raw = nn.Parameter(torch.tensor(-1.2))

        # Tempo-Synced Stereo Ping-Pong Delay
        self.delay_tap_logits = nn.Parameter(torch.tensor([-0.6, 0.2, 0.4, 0.0], dtype=torch.float32))
        self.base_delay_wet_raw = nn.Parameter(torch.tensor(-2.2))   # -> [0, 0.65]
        self.delay_feedback_raw = nn.Parameter(torch.tensor(-0.5))   # -> [0, 0.65]
        self.delay_damp_raw = nn.Parameter(torch.tensor(0.3))        # -> [800, 9000] Hz

        # Stereo Reverb (with learnable pre-delay 0-50ms + frequency-dependent HF damping)
        self.reverb_decay_raw = nn.Parameter(torch.tensor(math.log(0.65)))
        self.reverb_damp_raw = nn.Parameter(torch.tensor(0.0))       # HF decay speed & rolloff
        self.reverb_predelay_raw = nn.Parameter(torch.tensor(-1.4))  # -> [0, 50] ms
        self.base_reverb_wet_raw = nn.Parameter(torch.tensor(-1.8))

        # Kick-Driven Sidechain Ducker
        self.sidechain_depth_raw = nn.Parameter(torch.tensor(-2.8))  # -> [0, 0.92] (~0.05 init)
        self.sidechain_release_raw = nn.Parameter(torch.tensor(-0.4))  # -> [45, 340] ms
        self.sidechain_lp_duck_raw = nn.Parameter(torch.tensor(-3.2))  # -> [0, 1.5] oct

        # Per-note micro-refinement (velocity + bounded gate/duration trim [-120ms, +60ms])
        self.note_gain_delta = nn.Parameter(torch.zeros(n_notes + 1, dtype=torch.float32))
        self.note_dur_delta = nn.Parameter(torch.zeros(n_notes + 1, dtype=torch.float32))

        # Beat-Synced Song-Level Automation Curves [n_beats]
        B = self.n_beats
        self.curve_lp_oct = nn.Parameter(torch.zeros(B))
        self.curve_hp_oct = nn.Parameter(torch.zeros(B))
        self.curve_res = nn.Parameter(torch.zeros(B))
        self.curve_fm_scale = nn.Parameter(torch.zeros(B))
        self.curve_drive = nn.Parameter(torch.zeros(B))
        self.curve_delay = nn.Parameter(torch.zeros(B))
        self.curve_reverb = nn.Parameter(torch.zeros(B))
        self.curve_gain = nn.Parameter(torch.zeros(B))

        # Fixed deterministic buffers
        gen = torch.Generator().manual_seed(abs(hash(name)) % (2**31 - 1) + 17)
        self.register_buffer("noise_buf", torch.randn(n_samples, generator=gen) * 0.5)
        ir_len = int(sr * 1.4)
        self.register_buffer("rev_noise", torch.randn(2, ir_len, generator=gen))
        self.register_buffer("rev_t", torch.arange(ir_len, dtype=torch.float32) / float(sr))

        # Per-voice fast LP STFT buffers (n_fft=256, hop=64 -> 2.67 ms at 24 kHz!)
        self.n_fft_pv = 256
        self.hop_pv = 64
        self.register_buffer("pv_win", torch.hann_window(self.n_fft_pv))
        self.register_buffer("pv_freqs", torch.fft.rfftfreq(self.n_fft_pv, d=1.0 / sr))

        # Post-mix HP + Formant + Body EQ STFT buffers (n_fft=1024, hop=256)
        self.n_fft_filt = 1024
        self.hop_filt = 256
        self.register_buffer("filt_win", torch.hann_window(self.n_fft_filt))
        filt_freqs = torch.fft.rfftfreq(self.n_fft_filt, d=1.0 / sr)
        self.register_buffer("filt_freqs", filt_freqs)

        # Precompute 10-band log-spaced Body EQ interpolation basis [10, F_post]
        knots_hz = np.geomspace(80.0, 10000.0, self.N_BODY_EQ_BANDS)
        log_knots = np.log(knots_hz)
        f_clamped = np.clip(filt_freqs.numpy(), 80.0, 10000.0)
        log_f = np.log(f_clamped)
        basis = np.zeros((self.N_BODY_EQ_BANDS, len(filt_freqs)), dtype=np.float32)
        for j, lf in enumerate(log_f):
            idx = int(np.searchsorted(log_knots, lf))
            if idx <= 0:
                basis[0, j] = 1.0
            elif idx >= self.N_BODY_EQ_BANDS:
                basis[-1, j] = 1.0
            else:
                alpha = (lf - log_knots[idx - 1]) / max(1e-6, log_knots[idx] - log_knots[idx - 1])
                basis[idx - 1, j] = float(1.0 - alpha)
                basis[idx, j] = float(alpha)
        self.register_buffer("body_eq_basis", torch.from_numpy(basis))
        self.register_buffer("body_eq_knots_hz", torch.from_numpy(knots_hz.astype(np.float32)))

        # Sidechain release kernel time grid (0.45s)
        sc_klen = int(sr * 0.45)
        self.register_buffer("sc_t", torch.arange(sc_klen, dtype=torch.float32) / float(sr))

        self.apply_archetype_init(archetype, attack_init=attack_init, decay_init=decay_init)

    @torch.no_grad()
    def apply_archetype_init(
        self,
        archetype: str,
        *,
        attack_init: float | None = None,
        decay_init: float | None = None,
    ) -> None:
        """Initialize base-patch parameters from one of the 14 named preset archetypes."""
        arch_key = LEGACY_ARCHETYPE_MAP.get(archetype, archetype)
        cfg = ARCHETYPE_CONFIGS.get(arch_key, ARCHETYPE_CONFIGS["edm_supersaw_lead"])
        self.archetype_name = arch_key
        dev = self.osc_logits.device

        self.osc_logits.copy_(torch.tensor(cfg["osc"], dtype=torch.float32, device=dev))
        self.pulse_width_raw.fill_(_logit((cfg["pw"] - 0.10) / 0.40))
        self.unison_detune_raw.fill_(_logit(cfg["detune"] / 45.0))
        self.unison_mix_raw.fill_(_logit(cfg["umix"]))
        self.stereo_spread_raw.fill_(_logit(cfg["spread"]))
        self.fine_cents_raw.zero_()

        init_wt = torch.tensor([1.0 / (k ** 0.85) for k in range(1, self.N_WT_HARMONICS + 1)], dtype=torch.float32, device=dev)
        self.wt_amps_raw.copy_(init_wt)
        self.wt_phases.zero_()

        fm_vals = cfg.get("fm", [0.45, 0.30, 0.20, 0.15, 0.10])
        self.fm_depths_raw.copy_(torch.tensor([_logit(v / 2.8) for v in fm_vals], dtype=torch.float32, device=dev))
        self.fm_feedback_raw.fill_(_logit(cfg.get("fm_fb", 0.14) / 1.2))
        self.fm_env_amt_raw.fill_(_logit(cfg.get("fm_env", 1.2) / 2.5))
        self.fm_decay_raw.fill_(math.log(max(0.02, cfg.get("fm_dec", decay_init or cfg["dec"]))))

        atk = cfg["atk"] if attack_init is None else 0.5 * (cfg["atk"] + max(0.003, attack_init))
        dec = cfg["dec"] if decay_init is None else 0.5 * (cfg["dec"] + max(0.04, decay_init))
        self.amp_attack_raw.fill_(math.log(max(0.002, atk)))
        self.amp_decay_raw.fill_(math.log(max(0.025, dec)))
        self.amp_sustain_raw.fill_(_logit(cfg["sus"]))
        self.amp_release_raw.fill_(math.log(max(0.015, cfg["rel"])))

        self.filt_env_oct_raw.fill_(_logit((cfg["f_env"] + 1.5) / 5.5))
        self.filt_decay_raw.fill_(math.log(max(0.015, cfg["f_dec"])))
        self.vel_to_filt_raw.fill_(-0.5)
        self.filt_keytrack_raw.fill_(0.25)

        self.base_lp_log.fill_(math.log(cfg["lp"]))
        self.base_hp_log.fill_(math.log(cfg["hp"]))
        self.base_res_raw.fill_(_logit(cfg["res"]))
        self.base_drive_raw.fill_(_logit(cfg.get("drive", 0.18)))
        self.base_gain_log.fill_(math.log(0.22))

        self.formant_f1_raw.fill_(_logit((cfg.get("f1", 550.0) - 250.0) / 950.0))
        self.formant_f2_raw.fill_(_logit((cfg.get("f2", 1550.0) - 900.0) / 2300.0))
        self.formant_q1_raw.fill_(-0.2)
        self.formant_q2_raw.fill_(-0.2)
        self.formant_g1_raw.fill_(0.0)
        self.formant_g2_raw.fill_(-0.15)
        self.formant_mix_raw.fill_(_logit(cfg.get("formant", 0.06)))
        self.body_eq_db_raw.zero_()

        self.chorus_rate_raw.fill_(math.log(0.65))
        self.chorus_depth_raw.fill_(-0.8)
        self.chorus_wet_raw.fill_(_logit(cfg["chorus"] / 0.75))

        self.delay_tap_logits.copy_(torch.tensor([-0.6, 0.2, 0.4, 0.0], dtype=torch.float32, device=dev))
        self.base_delay_wet_raw.fill_(_logit(cfg["delay"] / 0.65))
        self.delay_feedback_raw.fill_(_logit(0.28 / 0.65))
        self.delay_damp_raw.fill_(_logit((3800.0 - 800.0) / 8200.0))

        self.reverb_decay_raw.fill_(math.log(cfg["rev_dec"]))
        self.reverb_damp_raw.fill_(_logit(1.0 - cfg.get("rev_hf", 0.65)))
        self.reverb_predelay_raw.fill_(_logit(12.0 / 50.0))
        self.base_reverb_wet_raw.fill_(_logit(cfg["rev"] / 0.72))

        self.sidechain_depth_raw.fill_(_logit(cfg.get("sc", 0.06) / 0.92))
        self.sidechain_release_raw.fill_(_logit((135.0 - 45.0) / 295.0))
        self.sidechain_lp_duck_raw.fill_(-3.2)

    def curve_parameter_names(self) -> set[str]:
        return {
            "curve_lp_oct", "curve_hp_oct", "curve_res", "curve_fm_scale",
            "curve_drive", "curve_delay", "curve_reverb", "curve_gain",
            "note_gain_delta", "note_dur_delta",
        }

    def base_patch_named_parameters(self) -> list[tuple[str, nn.Parameter]]:
        cnames = self.curve_parameter_names()
        return [(n, p) for n, p in self.named_parameters() if n not in cnames]

    def _interp_curve(self, curve: torch.Tensor, size: int) -> torch.Tensor:
        return F.interpolate(curve.view(1, 1, -1), size=size, mode="linear", align_corners=True).view(-1)

    def _compute_sidechain_env(self, kick_env: torch.Tensor | None, T: int) -> torch.Tensor | None:
        if kick_env is None:
            return None
        k_in = kick_env[:T].to(device=self.sc_t.device, dtype=torch.float32)
        if float(k_in.max().detach().item()) < 1e-4:
            return None
        rel_s = (45.0 + 295.0 * torch.sigmoid(self.sidechain_release_raw)) * 1e-3
        # Smooth fast-attack exponential decay kernel
        kern = (1.0 - torch.exp(-self.sc_t / 0.004)) * torch.exp(-self.sc_t / rel_s)
        kern = kern / (torch.max(kern.detach()) + 1e-6)
        klen = kern.shape[0]
        n_fft = 1 << (T + klen - 1).bit_length()
        duck = torch.fft.irfft(torch.fft.rfft(k_in, n=n_fft) * torch.fft.rfft(kern, n=n_fft), n=n_fft)[:T]
        return torch.clamp(duck, 0.0, 1.0)

    def _apply_per_voice_lp(
        self,
        voice_l: torch.Tensor,
        voice_r: torch.Tensor,
        pv_lp_hz: torch.Tensor,
        res_frames: torch.Tensor,
        T: int,
    ) -> torch.Tensor:
        """Per-voice fast 4-pole resonant ladder LP (n_fft=256, hop=64) summed in STFT domain!"""
        V = voice_l.shape[0]
        n_fft = self.n_fft_pv
        hop = self.hop_pv
        # Batch [V*2, T] in one vectorized STFT call
        v_stereo = torch.stack([voice_l, voice_r], dim=1).reshape(V * 2, T)
        spec_flat = torch.stft(
            v_stereo, n_fft=n_fft, hop_length=hop, win_length=n_fft,
            window=self.pv_win, center=True, return_complex=True,
        )
        n_frames = spec_flat.shape[-1]
        spec = spec_flat.view(V, 2, self.pv_freqs.shape[0], n_frames)

        lp = F.interpolate(pv_lp_hz.unsqueeze(1), size=n_frames, mode="linear", align_corners=True)
        lp = lp.view(V, 1, 1, n_frames)
        k = self._interp_curve(res_frames, n_frames).view(1, 1, 1, n_frames)
        f = self.pv_freqs.view(1, 1, -1, 1)

        r = f / torch.clamp(lp, min=45.0, max=self.sr * 0.47)
        r2 = r * r
        re_p = 1.0 - 6.0 * r2 + r2 * r2 + k
        im_p = 4.0 * r * (1.0 - r2)
        h_lp = torch.clamp((1.0 + k) / torch.sqrt(re_p * re_p + im_p * im_p + 1e-6), max=4.5)

        # Linearity of STFT: sum across V lanes in spectral domain -> single istft!
        summed_spec = (spec * h_lp).sum(dim=0)  # [2, F_pv, n_frames]
        return torch.istft(
            summed_spec, n_fft=n_fft, hop_length=hop, win_length=n_fft,
            window=self.pv_win, center=True, length=T,
        )

    def _apply_post_spectral_stage(
        self,
        stereo: torch.Tensor,
        hp_hz_frames: torch.Tensor,
        T: int,
        formant_max_q: float = 6.0,
    ) -> torch.Tensor:
        """Post-mix n_fft=1024 stage: 2-pole HP + Dual-Peak Formant + Smooth 10-Band Body EQ."""
        n_fft = self.n_fft_filt
        hop = self.hop_filt
        spec = torch.stft(
            stereo, n_fft=n_fft, hop_length=hop, win_length=n_fft,
            window=self.filt_win, center=True, return_complex=True,
        )  # [2, F, n_frames]
        n_frames = spec.shape[-1]
        f = self.filt_freqs.view(1, -1, 1)

        # 2-pole Butterworth Highpass
        hp = self._interp_curve(hp_hz_frames, n_frames).view(1, 1, n_frames)
        rh = f / torch.clamp(hp, min=18.0, max=6000.0)
        rh2 = rh * rh
        h_hp = rh2 / torch.sqrt((1.0 - rh2) ** 2 + 2.0 * rh2 + 1e-6)

        # Parallel Dual-Peak Resonant Formant Filter (fixed-Hz for vowel/choir/body realism)
        f1 = 250.0 + 950.0 * torch.sigmoid(self.formant_f1_raw)
        f2 = 900.0 + 2300.0 * torch.sigmoid(self.formant_f2_raw)
        q_span = max(0.1, float(formant_max_q) - 0.7)
        q1 = 0.7 + q_span * torch.sigmoid(self.formant_q1_raw)
        q2 = 0.7 + q_span * torch.sigmoid(self.formant_q2_raw)
        g1 = 0.35 + 1.65 * torch.sigmoid(self.formant_g1_raw)
        g2 = 0.35 + 1.65 * torch.sigmoid(self.formant_g2_raw)
        f_mix = torch.sigmoid(self.formant_mix_raw)

        f_1d = self.filt_freqs
        r1 = f_1d / f1
        bp1 = (r1 / q1) / torch.sqrt((1.0 - r1 * r1) ** 2 + (r1 / q1) ** 2 + 1e-6)
        r2 = f_1d / f2
        bp2 = (r2 / q2) / torch.sqrt((1.0 - r2 * r2) ** 2 + (r2 / q2) ** 2 + 1e-6)
        h_formant = (1.0 - f_mix) + f_mix * torch.clamp(g1 * bp1 + g2 * bp2, max=2.8)

        # Smooth 10-Band Log-Spaced Body EQ (+-9 dB)
        eq_db = 9.0 * torch.tanh(self.body_eq_db_raw / 9.0)
        eq_curve_db = torch.matmul(eq_db, self.body_eq_basis)  # [F]
        h_eq = torch.pow(10.0, eq_curve_db / 20.0)

        h_static = (h_formant * h_eq).view(1, -1, 1)
        out = torch.istft(
            spec * (h_hp * h_static), n_fft=n_fft, hop_length=hop, win_length=n_fft,
            window=self.filt_win, center=True, length=T,
        )
        return out

    def _apply_filter_bank(
        self,
        stereo: torch.Tensor,
        lp_hz_frames: torch.Tensor,
        hp_hz_frames: torch.Tensor,
        res_frames: torch.Tensor,
    ) -> torch.Tensor:
        """Backwards-compatible standalone 4-pole LP + 2-pole HP helper (used by unit tests)."""
        T = stereo.shape[-1]
        n_fft = self.n_fft_filt
        hop = self.hop_filt
        spec = torch.stft(
            stereo, n_fft=n_fft, hop_length=hop, win_length=n_fft,
            window=self.filt_win, center=True, return_complex=True,
        )
        n_frames = spec.shape[-1]
        lp = self._interp_curve(lp_hz_frames, n_frames).view(1, 1, n_frames)
        hp = self._interp_curve(hp_hz_frames, n_frames).view(1, 1, n_frames)
        k = self._interp_curve(res_frames, n_frames).view(1, 1, n_frames)
        f = self.filt_freqs.view(1, -1, 1)

        r = f / torch.clamp(lp, min=35.0, max=self.sr * 0.48)
        r2 = r * r
        re_p = 1.0 - 6.0 * r2 + r2 * r2 + k
        im_p = 4.0 * r * (1.0 - r2)
        h_lp = torch.clamp((1.0 + k) / torch.sqrt(re_p * re_p + im_p * im_p + 1e-6), max=4.5)

        rh = f / torch.clamp(hp, min=18.0, max=6000.0)
        rh2 = rh * rh
        h_hp = rh2 / torch.sqrt((1.0 - rh2) ** 2 + 2.0 * rh2 + 1e-6)

        return torch.istft(
            spec * (h_lp * h_hp), n_fft=n_fft, hop_length=hop, win_length=n_fft,
            window=self.filt_win, center=True, length=T,
        )

    def _apply_chorus(self, stereo: torch.Tensor) -> torch.Tensor:
        wet = torch.sigmoid(self.chorus_wet_raw) * 0.75
        rate = torch.clamp(torch.exp(self.chorus_rate_raw), 0.12, 4.5)
        depth_samp = torch.sigmoid(self.chorus_depth_raw) * (0.0045 * self.sr)
        base_delay = 0.0075 * self.sr

        T = stereo.shape[-1]
        idx = torch.arange(T, device=stereo.device, dtype=torch.float32)
        t_sec = idx / float(self.sr)
        lfo_l = torch.sin(2.0 * math.pi * rate * t_sec)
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
        """Tempo-synced stereo ping-pong delay over fixed musical tap bank [1/16, 1/8, .1/8, 1/4]."""
        T = stereo.shape[-1]
        tap_w = F.softmax(self.delay_tap_logits, dim=0)  # [4]
        fb = 0.65 * torch.sigmoid(self.delay_feedback_raw)
        damp_hz = 800.0 + 8200.0 * torch.sigmoid(self.delay_damp_raw)
        beat_s = 60.0 / max(40.0, self.bpm)

        # Ping-pong swapped channel view (85% cross-pan, 15% same)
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
            # 3 decaying ping-pong echoes (L->R->L)
            for echo_idx, (src, g_pow) in enumerate(((swapped, 0), (stereo, 1), (swapped, 2)), start=1):
                d = d_base * echo_idx
                if d >= T:
                    break
                gain = w_j * (fb ** g_pow) if g_pow > 0 else w_j
                shifted = F.pad(src[..., :T - d], (d, 0))
                wet_acc = wet_acc + gain * shifted

        # Apply LP damping to wet delay return in FFT domain
        n_fft = 1 << (T - 1).bit_length()
        W_spec = torch.fft.rfft(wet_acc, n=n_fft)
        freqs = torch.fft.rfftfreq(n_fft, d=1.0 / self.sr, device=stereo.device).unsqueeze(0)
        h_damp = 1.0 / torch.sqrt(1.0 + (freqs / damp_hz) ** 4)
        wet_damped = torch.fft.irfft(W_spec * h_damp, n=n_fft)[..., :T]

        wet_t = self._interp_curve(wet_curve_beats, T).unsqueeze(0)
        return (1.0 - 0.25 * wet_t) * stereo + wet_t * wet_damped

    def _apply_reverb(self, stereo: torch.Tensor, wet_curve_beats: torch.Tensor) -> torch.Tensor:
        """DDSP shaped-noise stereo reverb with learnable pre-delay (0–50ms) and HF damping."""
        decay_s = torch.clamp(torch.exp(self.reverb_decay_raw), 0.08, 2.2)
        damp = torch.sigmoid(self.reverb_damp_raw)  # 0 = bright glossy hall, 1 = dark vintage room
        predelay_s = 0.050 * torch.sigmoid(self.reverb_predelay_raw)

        # Dual-band decay IR: high frequencies decay faster when damp is high
        hf_ratio = 1.0 - 0.85 * damp  # [0.15, 1.0]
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
        # Additional gentle HF shelf rolloff when damp is high
        H = H / (1.0 + (2.5 * damp * (freqs_hz / (0.5 * self.sr))) ** 2)
        # Exact differentiable pre-delay via linear phase shift in FFT domain
        phase_shift = -2.0 * math.pi * freqs_hz * predelay_s
        H = H * torch.complex(torch.cos(phase_shift), torch.sin(phase_shift))

        wet_sig = torch.fft.irfft(S * H, n=n_fft)[..., :T]
        wet_t = self._interp_curve(wet_curve_beats, T).unsqueeze(0)
        return (1.0 - 0.35 * wet_t) * stereo + wet_t * wet_sig

    def forward(
        self,
        vp: VoicePack,
        enable_curves: bool = True,
        kick_env: torch.Tensor | None = None,
        formant_max_q: float = 6.0,
    ) -> torch.Tensor:
        """Render stereo [2, T] waveform for this synth (works on any slice length T <= n_samples)."""
        T = vp.n_samples
        c_mult = 1.0 if enable_curves else 0.0

        # 1. Pitch & Phase
        fine_cents = 15.0 * torch.tanh(0.2 * self.fine_cents_raw)
        pitch_mult = 2.0 ** (fine_cents / 1200.0)
        phase = vp.base_phase * pitch_mult
        dt = (vp.freq * pitch_mult) / float(self.sr)

        # 2. Per-Voice Amp ADSR with bounded per-note gate/duration trim [-120ms, +60ms]
        atk = torch.clamp(torch.exp(self.amp_attack_raw), 0.002, 0.55)
        dec = torch.clamp(torch.exp(self.amp_decay_raw), 0.025, 2.5)
        sus = torch.sigmoid(self.amp_sustain_raw)
        rel = torch.clamp(torch.exp(self.amp_release_raw), 0.015, 0.80)

        dur_trim = torch.where(
            self.note_dur_delta >= 0.0,
            0.06 * torch.tanh(self.note_dur_delta),
            0.12 * torch.tanh(self.note_dur_delta),
        )
        eff_dur = torch.clamp(vp.note_dur + c_mult * dur_trim[vp.note_idx], min=0.025)
        eff_rel_age = F.relu(vp.note_age - eff_dur) if enable_curves else vp.rel_age

        a_env = torch.clamp(vp.note_age / atk, 0.0, 1.0)
        d_env = sus + (1.0 - sus) * torch.exp(-torch.clamp(vp.note_age - atk, min=0.0) / dec)
        r_env = torch.exp(-eff_rel_age / rel)
        amp_env = a_env * d_env * r_env * vp.active

        note_scale = torch.exp(torch.clamp(c_mult * self.note_gain_delta, -1.4, 0.7))[vp.note_idx]
        amp_env = amp_env * vp.vel * note_scale

        # 3. Beat-synced FM scale curve
        fm_scale_t = torch.exp(torch.clamp(c_mult * self._interp_curve(self.curve_fm_scale, T), -2.5, 2.5))

        # 4. Oscillators: 7-Voice Supersaw + PWM Pulse + Sub + 5-Ratio FM + Noise + 16-Harmonic Wavetable
        osc_w = F.softmax(self.osc_logits, dim=0)
        w_saw, w_pul, w_sub, w_fm, w_noise, w_wt = (
            osc_w[0], osc_w[1], osc_w[2], osc_w[3], osc_w[4], osc_w[5]
        )

        pw = 0.10 + 0.40 * torch.sigmoid(self.pulse_width_raw)
        detune_cents = 45.0 * torch.sigmoid(self.unison_detune_raw)
        u_mix = torch.sigmoid(self.unison_mix_raw)
        spread = torch.sigmoid(self.stereo_spread_raw)

        # Center saw + 6 detuned JP-8000 stereo supersaw voices
        saw_c = polyblep_saw(phase, dt)
        side_l = torch.zeros_like(saw_c)
        side_r = torch.zeros_like(saw_c)
        for ratio, w_voice, ph_off, pan in zip(
            self.SUPERSAW_RATIOS, self.SUPERSAW_WEIGHTS, self.SUPERSAW_PHASES, self.SUPERSAW_PANS
        ):
            det_m = 2.0 ** ((ratio * detune_cents) / 1200.0)
            sv = polyblep_saw(phase * det_m + ph_off, dt * det_m) * w_voice
            pan_l = 0.5 * (1.0 - pan * spread)
            pan_r = 0.5 * (1.0 + pan * spread)
            side_l = side_l + pan_l * sv
            side_r = side_r + pan_r * sv
        # Normalize 6 side voices so u_mix=1 blends smoothly with center
        side_scale = (w_saw * u_mix) / 2.45
        side_l = side_l * side_scale
        side_r = side_r * side_scale

        pul_c = polyblep_pulse(phase, dt, pw)
        sub_c = polyblep_pulse(0.5 * phase, 0.5 * dt, phase.new_tensor(0.5))

        # Fixed-Ratio 5-Op FM Bank
        fm_dec = torch.clamp(torch.exp(self.fm_decay_raw), 0.02, 2.0)
        fm_env = 0.25 + 0.75 * torch.exp(-vp.note_age / fm_dec)
        fm_env_amt = 2.5 * torch.sigmoid(self.fm_env_amt_raw)
        fm_depths = 2.8 * torch.sigmoid(self.fm_depths_raw)
        mod_sum = torch.zeros_like(phase)
        for i, ratio in enumerate(self.FM_RATIOS):
            mod_sum = mod_sum + fm_depths[i] * torch.sin(ratio * phase)
        fb = 1.2 * torch.sigmoid(self.fm_feedback_raw)
        mod_total = (mod_sum + fb * torch.sin(phase)) * (0.35 + fm_env_amt * fm_env) * fm_scale_t.unsqueeze(0)
        fm_sig = torch.sin(phase + mod_total)

        # Band-limited 16-Harmonic Learnable Wavetable (anti-aliased near Nyquist)
        wt_amps = torch.tanh(self.wt_amps_raw)
        wt_norm = torch.sqrt(torch.sum(wt_amps * wt_amps) + 1e-4)
        wt_c = wt_amps / wt_norm
        wt_sig = torch.zeros_like(phase)
        for k_idx in range(self.N_WT_HARMONICS):
            k = k_idx + 1
            nyq_mask = torch.sigmoid((0.45 - k * dt) * 40.0)
            wt_sig = wt_sig + (wt_c[k_idx] * nyq_mask) * torch.sin(k * phase + self.wt_phases[k_idx])

        noise_sig = self.noise_buf[:T].unsqueeze(0)

        mono_core = (
            w_saw * saw_c
            + w_pul * pul_c
            + w_sub * sub_c
            + w_fm * fm_sig
            + w_noise * noise_sig
            + w_wt * wt_sig
        )
        norm_u = 1.0 / (1.0 + 0.65 * w_saw * u_mix)
        voice_l = (mono_core + side_l) * norm_u * amp_env
        voice_r = (mono_core + side_r) * norm_u * amp_env

        # Precompute kick sidechain ducking envelope (used for optional LP duck + post-reverb gain duck)
        duck_env = self._compute_sidechain_env(kick_env, T)

        # 5. Per-Voice Fast 4-Pole Resonant Ladder LP (n_fft=256, hop=64 -> 2.67ms!)
        filt_dec = torch.clamp(torch.exp(self.filt_decay_raw), 0.015, 1.8)
        filt_env_oct = -1.5 + 5.5 * torch.sigmoid(self.filt_env_oct_raw)
        vel_oct = 1.8 * torch.sigmoid(self.vel_to_filt_raw)
        keytrack = 0.85 * torch.tanh(self.filt_keytrack_raw)

        pv_oct = (
            filt_env_oct * torch.exp(-vp.note_age / filt_dec)
            + vel_oct * (vp.vel - 0.5)
            + keytrack * ((vp.midi - 60.0) / 12.0)
        ) * vp.active  # [V, T]

        pv_oct_ds = F.avg_pool1d(
            pv_oct.unsqueeze(0), kernel_size=self.hop_pv, stride=self.hop_pv, ceil_mode=True
        ).squeeze(0)  # [V, n_f]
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

        pv_lp_hz = torch.clamp(2.0 ** (base_lp_oct + curve_lp_f + pv_oct_ds - lp_duck_f), 45.0, self.sr * 0.47)
        res_frames = 3.55 * torch.sigmoid(self.base_res_raw + self._interp_curve(c_mult * self.curve_res, n_f))

        stereo = self._apply_per_voice_lp(voice_l, voice_r, pv_lp_hz, res_frames, T)

        # 6. Post-Mix Track 2-Pole HP + Dual-Peak Formant + Smooth 10-Band Body EQ (n_fft=1024)
        n_f_post = max(self.n_beats, (T // self.hop_filt) + 1)
        base_hp_oct = self.base_hp_log / math.log(2.0)
        hp_hz_frames = torch.clamp(
            2.0 ** (base_hp_oct + self._interp_curve(c_mult * self.curve_hp_oct, n_f_post)),
            20.0, 5000.0,
        )
        stereo = self._apply_post_spectral_stage(stereo, hp_hz_frames, T, formant_max_q=formant_max_q)

        # 7. Soft-Clip Drive
        drive_t = 1.0 + 6.5 * torch.sigmoid(self.base_drive_raw + c_mult * self._interp_curve(self.curve_drive, T))
        stereo = torch.tanh(drive_t.unsqueeze(0) * stereo) / torch.tanh(drive_t.unsqueeze(0))

        # 8. Juno Stereo BBD Chorus
        stereo = self._apply_chorus(stereo)

        # 9. Tempo-Synced Stereo Ping-Pong Delay
        delay_wet_beats = 0.65 * torch.sigmoid(self.base_delay_wet_raw + c_mult * self.curve_delay)
        stereo = self._apply_tempo_delay(stereo, delay_wet_beats)

        # 10. Pre-Delayed Bright/Dark Stereo Reverb
        rev_wet_beats = 0.72 * torch.sigmoid(self.base_reverb_wet_raw + c_mult * self.curve_reverb)
        stereo = self._apply_reverb(stereo, rev_wet_beats)

        # 11. Kick-Driven Sidechain Ducker
        if duck_env is not None:
            sc_depth = 0.92 * torch.sigmoid(self.sidechain_depth_raw)
            stereo = stereo * (1.0 - sc_depth * duck_env.unsqueeze(0))

        # 12. Post-FX Macro Curve Gain
        gain_t = torch.exp(torch.clamp(self.base_gain_log + c_mult * self._interp_curve(self.curve_gain, T), -6.0, 2.0))
        return stereo * gain_t.unsqueeze(0)

    def regularization_loss(
        self,
        enable_curves: bool = True,
        curve_weight: float = 1.0,
    ) -> torch.Tensor:
        """Regularization keeping wavetable/body-EQ subservient to core tweakable synth knobs,
        and enforcing TV + curvature smoothness on beat-synced automation curves."""
        fm_sparse = 0.003 * torch.sigmoid(self.fm_depths_raw).sum()
        note_gain_reg = 0.03 * (self.note_gain_delta ** 2).mean()
        note_dur_reg = 0.04 * (self.note_dur_delta ** 2).mean()

        # Hierarchy protection: keep wavetable and body EQ smooth & bounded so core knobs stay lively
        osc_w = F.softmax(self.osc_logits, dim=0)
        w_wt = osc_w[5]
        wt_reg = 0.06 * (F.relu(w_wt - 0.45) ** 2) + 0.004 * (w_wt ** 2) + 0.0015 * (self.wt_amps_raw ** 2).mean()

        eq_db = 9.0 * torch.tanh(self.body_eq_db_raw / 9.0)
        eq_d1 = eq_db[1:] - eq_db[:-1]
        eq_reg = 0.0018 * (eq_db ** 2).mean() + 0.0035 * (eq_d1 ** 2).mean()

        reg = fm_sparse + note_gain_reg + note_dur_reg + wt_reg + eq_reg

        if enable_curves and self.n_beats >= 3 and curve_weight > 0.0:
            curves = [
                (self.curve_lp_oct,   0.012, 0.025, 0.002),
                (self.curve_hp_oct,   0.018, 0.035, 0.005),
                (self.curve_res,      0.015, 0.030, 0.004),
                (self.curve_fm_scale, 0.015, 0.030, 0.004),
                (self.curve_drive,    0.015, 0.030, 0.004),
                (self.curve_delay,    0.015, 0.030, 0.004),
                (self.curve_reverb,   0.015, 0.030, 0.004),
                (self.curve_gain,     0.015, 0.030, 0.003),
            ]
            for c, w_tv, w_curv, w_anchor in curves:
                d1 = c[1:] - c[:-1]
                d2 = d1[1:] - d1[:-1]
                reg = reg + curve_weight * (
                    w_tv * d1.abs().mean() + w_curv * (d2 ** 2).mean() + w_anchor * (c ** 2).mean()
                )
        return reg

    @torch.no_grad()
    def export_patch(self, beat_times: list[float]) -> dict:
        """Export human-readable v2 static base patch + beat-synced automation curves."""
        osc_w = F.softmax(self.osc_logits, dim=0).cpu().tolist()
        fm_d = (2.8 * torch.sigmoid(self.fm_depths_raw)).cpu().tolist()
        base_lp = float(torch.clamp(torch.exp(self.base_lp_log), 45.0, self.sr * 0.47))
        base_hp = float(torch.clamp(torch.exp(self.base_hp_log), 20.0, 5000.0))
        lp_curve = torch.clamp(base_lp * (2.0 ** self.curve_lp_oct), 45.0, self.sr * 0.47).cpu().tolist()
        hp_curve = torch.clamp(base_hp * (2.0 ** self.curve_hp_oct), 20.0, 5000.0).cpu().tolist()
        res_curve = (3.55 / 3.6 * torch.sigmoid(self.base_res_raw + self.curve_res)).cpu().tolist()
        fm_curve = torch.exp(torch.clamp(self.curve_fm_scale, -2.5, 2.5)).cpu().tolist()
        drive_curve = (1.0 + 6.5 * torch.sigmoid(self.base_drive_raw + self.curve_drive)).cpu().tolist()
        delay_curve = (0.65 * torch.sigmoid(self.base_delay_wet_raw + self.curve_delay)).cpu().tolist()
        rev_curve = (0.72 * torch.sigmoid(self.base_reverb_wet_raw + self.curve_reverb)).cpu().tolist()
        gain_curve = torch.exp(torch.clamp(self.base_gain_log + self.curve_gain, -6.0, 2.0)).cpu().tolist()

        tap_w = F.softmax(self.delay_tap_logits, dim=0).cpu().tolist()
        eq_db = (9.0 * torch.tanh(self.body_eq_db_raw / 9.0)).cpu().tolist()
        wt_amps = torch.tanh(self.wt_amps_raw).cpu().tolist()
        wt_ph = self.wt_phases.cpu().tolist()

        return {
            "name": self.name,
            "version": 2,
            "archetype": getattr(self, "archetype_name", "custom"),
            "bpm": round(self.bpm, 2),
            "base_patch": {
                "osc_mix": {
                    "saw": round(osc_w[0], 3),
                    "pulse": round(osc_w[1], 3),
                    "sub": round(osc_w[2], 3),
                    "fm": round(osc_w[3], 3),
                    "noise": round(osc_w[4], 3),
                    "wt": round(osc_w[5], 3),
                },
                "pulse_width": round(float(0.10 + 0.40 * torch.sigmoid(self.pulse_width_raw)), 3),
                "unison_detune_cents": round(float(45.0 * torch.sigmoid(self.unison_detune_raw)), 2),
                "unison_mix": round(float(torch.sigmoid(self.unison_mix_raw)), 3),
                "stereo_spread": round(float(torch.sigmoid(self.stereo_spread_raw)), 3),
                "fine_cents": round(float(15.0 * torch.tanh(0.2 * self.fine_cents_raw)), 2),
                "wavetable_amps": [round(v, 4) for v in wt_amps],
                "wavetable_phases": [round(v, 4) for v in wt_ph],
                "fm_ratios": {f"{r:g}:1": round(d, 3) for r, d in zip(self.FM_RATIOS, fm_d)},
                "fm_feedback": round(float(1.2 * torch.sigmoid(self.fm_feedback_raw)), 3),
                "fm_env_amt": round(float(2.5 * torch.sigmoid(self.fm_env_amt_raw)), 3),
                "fm_decay_s": round(float(torch.clamp(torch.exp(self.fm_decay_raw), 0.02, 2.0)), 3),
                "amp_adsr_s": {
                    "attack": round(float(torch.clamp(torch.exp(self.amp_attack_raw), 0.002, 0.55)), 4),
                    "decay": round(float(torch.clamp(torch.exp(self.amp_decay_raw), 0.025, 2.5)), 3),
                    "sustain": round(float(torch.sigmoid(self.amp_sustain_raw)), 3),
                    "release": round(float(torch.clamp(torch.exp(self.amp_release_raw), 0.015, 0.80)), 3),
                },
                "filter_env_oct": round(float(-1.5 + 5.5 * torch.sigmoid(self.filt_env_oct_raw)), 2),
                "filter_decay_s": round(float(torch.clamp(torch.exp(self.filt_decay_raw), 0.015, 1.8)), 3),
                "vel_to_filt_oct": round(float(1.8 * torch.sigmoid(self.vel_to_filt_raw)), 3),
                "filter_keytrack": round(float(0.85 * torch.tanh(self.filt_keytrack_raw)), 3),
                "base_lp_hz": round(base_lp, 1),
                "base_hp_hz": round(base_hp, 1),
                "base_resonance": round(float(torch.sigmoid(self.base_res_raw)), 3),
                "formant": {
                    "mix": round(float(torch.sigmoid(self.formant_mix_raw)), 3),
                    "f1_hz": round(float(250.0 + 950.0 * torch.sigmoid(self.formant_f1_raw)), 1),
                    "f2_hz": round(float(900.0 + 2300.0 * torch.sigmoid(self.formant_f2_raw)), 1),
                    "q1": round(float(0.7 + 5.3 * torch.sigmoid(self.formant_q1_raw)), 2),
                    "q2": round(float(0.7 + 5.3 * torch.sigmoid(self.formant_q2_raw)), 2),
                    "g1": round(float(0.35 + 1.65 * torch.sigmoid(self.formant_g1_raw)), 3),
                    "g2": round(float(0.35 + 1.65 * torch.sigmoid(self.formant_g2_raw)), 3),
                },
                "body_eq_db": [round(v, 2) for v in eq_db],
                "body_eq_hz": [round(float(v), 1) for v in self.body_eq_knots_hz.cpu().tolist()],
                "chorus_wet": round(float(0.75 * torch.sigmoid(self.chorus_wet_raw)), 3),
                "chorus_rate_hz": round(float(torch.clamp(torch.exp(self.chorus_rate_raw), 0.12, 4.5)), 2),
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
                "reverb_decay_s": round(float(torch.clamp(torch.exp(self.reverb_decay_raw), 0.08, 2.2)), 2),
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
                "fm_scale": [round(v, 3) for v in fm_curve],
                "drive": [round(v, 3) for v in drive_curve],
                "delay_wet": [round(v, 3) for v in delay_curve],
                "reverb_wet": [round(v, 3) for v in rev_curve],
                "gain": [round(v, 4) for v in gain_curve],
            },
        }
