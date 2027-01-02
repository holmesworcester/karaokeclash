"""Bidirectional Cross-Cutting Sonic Style Swap & Fade on top of Synth-Match v2.

Given two fitted Synth-Match songs A and B:
  1. Reconstructs each song's v2 DifferentiableSuperSynth tracks + exact original drum stem.
  2. Wraps the frozen source synths + drums in a compact, zero-centered ~49-parameter
     CrossCuttingStyleOperator (relative synth-world shifts + tape wow/flutter + shared
     master/drum Era Bus). At alpha=0, it is the exact identity; at alpha in [0, 1], it
     smoothly fades the entire sonic world in perceptual units (octaves, log-s, dB, cents).
  3. Optimizes ONLY those compact style parameters against a melody-blind, orderless
     SonicStyleLoss (LTAS mean/std, per-band Mid/Side stereo width, 24-band texture Gram
     matrix, 6-band amplitude modulation/pumping spectrum, sustain/gap ratio, drum timbre/
     transient/room stats, and mix balance) computed on pure vocal-less groove windows.
  4. Renders both swap directions (A -> B and B -> A) across fade levels 0/25/50/75/100%
     and builds an interactive Tailscale A/B/fade review page.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import time
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.func import functional_call

from fit_song import save_mp3
from hit_snap import load_audio_stereo, read_midi_tracks, verify_and_snap_track
from render_remixes import synth_from_patch_dict
from run_experiments import EXPERIMENTS, OUT_ROOT as SYNTH_MATCH_OUT
from super_synth import (
    DifferentiableSuperSynth,
    VoicePack,
    extract_kick_envelope,
    pack_notes_to_voices,
    slice_voice_pack,
)

SWAP_OUT_ROOT = Path("/mnt/storage/holmes-karaoke/tracks/synth-match-swap")


def _build_log_eq_basis(freqs_hz: np.ndarray, knots_hz: np.ndarray) -> torch.Tensor:
    """Piecewise-linear log-frequency interpolation basis [K, F]."""
    log_knots = np.log(knots_hz)
    f_clamped = np.clip(freqs_hz, knots_hz[0], knots_hz[-1])
    log_f = np.log(f_clamped)
    K = len(knots_hz)
    basis = np.zeros((K, len(freqs_hz)), dtype=np.float32)
    for j, lf in enumerate(log_f):
        idx = int(np.searchsorted(log_knots, lf))
        if idx <= 0:
            basis[0, j] = 1.0
        elif idx >= K:
            basis[-1, j] = 1.0
        else:
            a = (lf - log_knots[idx - 1]) / max(1e-6, log_knots[idx] - log_knots[idx - 1])
            basis[idx - 1, j] = float(1.0 - a)
            basis[idx, j] = float(a)
    return torch.from_numpy(basis)


def _build_mel_filterbank(n_fft: int, sr: int, n_mels: int, fmin: float = 40.0, fmax: float = 11000.0) -> torch.Tensor:
    """Triangular Mel filterbank [n_mels, n_fft//2 + 1], row-normalized to unit sum."""
    def hz_to_mel(hz: np.ndarray | float) -> np.ndarray | float:
        return 2595.0 * np.log10(1.0 + np.asarray(hz) / 700.0)

    def mel_to_hz(mel: np.ndarray) -> np.ndarray:
        return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)

    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sr)
    mels = np.linspace(float(hz_to_mel(fmin)), float(hz_to_mel(min(fmax, 0.48 * sr))), n_mels + 2)
    pts = mel_to_hz(mels)
    fb = np.zeros((n_mels, len(freqs)), dtype=np.float32)
    for m in range(n_mels):
        left, center, right = pts[m], pts[m + 1], pts[m + 2]
        up = (freqs - left) / max(1e-6, center - left)
        dn = (right - freqs) / max(1e-6, right - center)
        w = np.maximum(0.0, np.minimum(up, dn))
        s = float(w.sum())
        if s > 1e-8:
            w /= s
        else:
            # Ensure narrow low bands still pick up nearest FFT bin
            fb[m, int(np.argmin(np.abs(freqs - center)))] = 1.0
            continue
        fb[m] = w
    return torch.from_numpy(fb)


class CrossCuttingStyleOperator(nn.Module):
    """Compact (~49-param) zero-centered sonic-world transformation operator.

    At alpha=0.0 (or when all raw parameters are 0), this operator is the exact identity:
      - Source synths play their fitted base patches + learned beat-synced curves unchanged.
      - Source drums pass through untouched (preserving the song's exact drum pattern).

    At alpha in (0, 1], every shift scales linearly in perceptual units (octaves, log-seconds,
    dB, cents, logits) for smooth, artifact-free live fading between two sonic worlds.
    """

    N_EQ_BANDS = 6

    def __init__(self, sr: int = 24000):
        super().__init__()
        self.sr = sr

        # --- Stage 1: Cross-Cutting Per-Synth Relative Shifts (26 params) ---
        # Oscillator blend bias [saw, pulse, sub, fm, noise, wt]
        self.d_osc_logits = nn.Parameter(torch.zeros(6))
        # Unison & stereo width
        self.d_unison_detune = nn.Parameter(torch.tensor(0.0))
        self.d_unison_mix = nn.Parameter(torch.tensor(0.0))
        self.d_stereo_spread = nn.Parameter(torch.tensor(0.0))
        # Envelope & articulation geometry
        self.d_log_attack = nn.Parameter(torch.tensor(0.0))
        self.d_log_decay = nn.Parameter(torch.tensor(0.0))
        self.d_sustain_logit = nn.Parameter(torch.tensor(0.0))
        self.d_log_release = nn.Parameter(torch.tensor(0.0))
        self.d_filt_env_oct = nn.Parameter(torch.tensor(0.0))
        # Filter, formant, & saturation color
        self.d_lp_log = nn.Parameter(torch.tensor(0.0))
        self.d_hp_log = nn.Parameter(torch.tensor(0.0))
        self.d_res_logit = nn.Parameter(torch.tensor(0.0))
        self.d_drive_logit = nn.Parameter(torch.tensor(0.0))
        self.d_formant_mix_logit = nn.Parameter(torch.tensor(0.0))
        # Space & modulation
        self.d_chorus_wet_logit = nn.Parameter(torch.tensor(0.0))
        self.d_delay_wet_logit = nn.Parameter(torch.tensor(0.0))
        self.d_reverb_wet_logit = nn.Parameter(torch.tensor(0.0))
        self.d_log_rev_decay = nn.Parameter(torch.tensor(0.0))
        self.d_rev_damp_logit = nn.Parameter(torch.tensor(0.0))
        # Rhythmic pumping (kick-driven sidechain)
        self.d_sidechain_depth_logit = nn.Parameter(torch.tensor(0.0))
        self.d_sidechain_lp_duck_logit = nn.Parameter(torch.tensor(0.0))

        # --- Stage 2: Shared Master & Drum Era Bus (23 params) ---
        # Tape Wow/Flutter (micro-pitch nostalgia axis; 0 at raw=0!)
        self.wow_cents_raw = nn.Parameter(torch.tensor(0.0))       # signed/softplus -> [0, 22] cents
        self.wow_rate_raw = nn.Parameter(torch.tensor(0.0))        # -> [0.35, 1.8] Hz
        # Melodic smooth 6-band spectral tilt/distance EQ & stereo width
        self.mel_eq_db_raw = nn.Parameter(torch.zeros(self.N_EQ_BANDS))
        self.mel_width_log = nn.Parameter(torch.tensor(0.0))
        # Drum smooth 6-band EQ, transient shaper, room reverb, & stereo width
        self.drum_eq_db_raw = nn.Parameter(torch.zeros(self.N_EQ_BANDS))
        self.drum_trans_db_raw = nn.Parameter(torch.tensor(0.0))
        self.drum_rev_wet_raw = nn.Parameter(torch.tensor(0.0))    # 0 at raw=0!
        self.drum_rev_decay_raw = nn.Parameter(torch.tensor(0.0))  # -> [0.15, 1.6] s
        self.drum_rev_damp_raw = nn.Parameter(torch.tensor(0.0))   # -> [0, 1]
        self.drum_width_log = nn.Parameter(torch.tensor(0.0))
        # Master bus tape/tube nonlinear glue & synth-to-drum balance
        self.bus_drive_raw = nn.Parameter(torch.tensor(0.0))       # 0 at raw=0!
        self.bus_asym_raw = nn.Parameter(torch.tensor(0.0))
        self.mel_gain_log = nn.Parameter(torch.tensor(0.0))

        # Deterministic DSP buffers
        self.n_fft_eq = 1024
        self.hop_eq = 256
        self.register_buffer("eq_win", torch.hann_window(self.n_fft_eq))
        eq_freqs = np.fft.rfftfreq(self.n_fft_eq, d=1.0 / sr)
        self.register_buffer("eq_freqs", torch.from_numpy(eq_freqs.astype(np.float32)))
        knots_hz = np.geomspace(65.0, 10000.0, self.N_EQ_BANDS)
        self.register_buffer("eq_basis", _build_log_eq_basis(eq_freqs, knots_hz))
        self.register_buffer("eq_knots_hz", torch.from_numpy(knots_hz.astype(np.float32)))

        gen = torch.Generator().manual_seed(4242)
        ir_len = int(sr * 1.2)
        self.register_buffer("drum_rev_noise", torch.randn(2, ir_len, generator=gen))
        self.register_buffer("drum_rev_t", torch.arange(ir_len, dtype=torch.float32) / float(sr))

        # Smooth fast/slow envelope kernels for differentiable drum transient shaping
        k_fast = int(sr * 0.006)
        k_slow = int(sr * 0.055)
        t_f = torch.arange(k_fast, dtype=torch.float32) / float(sr)
        t_s = torch.arange(k_slow, dtype=torch.float32) / float(sr)
        kf = torch.exp(-t_f / 0.0025)
        kf = kf / kf.sum()
        ks = torch.exp(-t_s / 0.020)
        ks = ks / ks.sum()
        self.register_buffer("trans_kf", kf.view(1, 1, -1))
        self.register_buffer("trans_ks", ks.view(1, 1, -1))

    def _bound(self, x: torch.Tensor, lim: float) -> torch.Tensor:
        return lim * torch.tanh(x / max(0.5, lim * 0.55))

    def build_shifted_synth_params(
        self,
        syn: DifferentiableSuperSynth,
        alpha: float = 1.0,
    ) -> dict[str, torch.Tensor]:
        """Compute differentiable parameter override dict for `torch.func.functional_call`."""
        a = float(alpha)
        params = {k: v for k, v in syn.named_parameters()}
        if a == 0.0:
            return params

        low = syn.name.lower()
        is_bass = "bass" in low
        bass_damp = 0.45 if is_bass else 1.0

        # Oscillator blend shift (gentler on bass so sub stays anchored)
        d_osc = self._bound(self.d_osc_logits, 2.6)
        if is_bass:
            d_osc = d_osc * d_osc.new_tensor([0.65, 0.65, 0.50, 0.35, 0.25, 0.50])
        params["osc_logits"] = params["osc_logits"] + a * d_osc

        # Unison & stereo spread
        params["unison_detune_raw"] = params["unison_detune_raw"] + a * bass_damp * self._bound(self.d_unison_detune, 5.5)
        params["unison_mix_raw"] = params["unison_mix_raw"] + a * bass_damp * self._bound(self.d_unison_mix, 5.5)
        params["stereo_spread_raw"] = params["stereo_spread_raw"] + a * bass_damp * self._bound(self.d_stereo_spread, 6.0)

        # Envelopes
        params["amp_attack_raw"] = params["amp_attack_raw"] + a * self._bound(self.d_log_attack, 1.8)
        params["amp_decay_raw"] = params["amp_decay_raw"] + a * self._bound(self.d_log_decay, 1.3)
        params["amp_sustain_raw"] = params["amp_sustain_raw"] + a * self._bound(self.d_sustain_logit, 3.0)
        params["amp_release_raw"] = params["amp_release_raw"] + a * self._bound(self.d_log_release, 1.5)
        params["filt_env_oct_raw"] = params["filt_env_oct_raw"] + a * self._bound(self.d_filt_env_oct, 3.0)

        # Filter, formant, & drive
        params["base_lp_log"] = params["base_lp_log"] + a * bass_damp * self._bound(self.d_lp_log, 2.0)
        params["base_hp_log"] = params["base_hp_log"] + a * (0.25 if is_bass else 1.0) * self._bound(self.d_hp_log, 1.4)
        params["base_res_raw"] = params["base_res_raw"] + a * self._bound(self.d_res_logit, 3.0)
        params["base_drive_raw"] = params["base_drive_raw"] + a * self._bound(self.d_drive_logit, 3.2)
        params["formant_mix_raw"] = params["formant_mix_raw"] + a * bass_damp * self._bound(self.d_formant_mix_logit, 5.0)

        # Chorus, delay, & reverb (wide logit range so v1 patches with delay_raw=-8 can awaken!)
        params["chorus_wet_raw"] = params["chorus_wet_raw"] + a * bass_damp * self._bound(self.d_chorus_wet_logit, 5.5)
        base_dl = torch.clamp(params["base_delay_wet_raw"], min=-3.6) if a > 0.0 else params["base_delay_wet_raw"]
        params["base_delay_wet_raw"] = (1.0 - a) * params["base_delay_wet_raw"] + a * (
            base_dl + bass_damp * self._bound(self.d_delay_wet_logit, 6.5)
        )
        params["base_reverb_wet_raw"] = params["base_reverb_wet_raw"] + a * bass_damp * self._bound(self.d_reverb_wet_logit, 5.5)
        params["reverb_decay_raw"] = params["reverb_decay_raw"] + a * self._bound(self.d_log_rev_decay, 1.4)
        params["reverb_damp_raw"] = params["reverb_damp_raw"] + a * self._bound(self.d_rev_damp_logit, 5.5)

        # Kick-driven sidechain pumping
        base_sc = torch.clamp(params["sidechain_depth_raw"], min=-3.2)
        params["sidechain_depth_raw"] = (1.0 - a) * params["sidechain_depth_raw"] + a * (
            base_sc + self._bound(self.d_sidechain_depth_logit, 7.0)
        )
        params["sidechain_lp_duck_raw"] = params["sidechain_lp_duck_raw"] + a * self._bound(self.d_sidechain_lp_duck_logit, 5.0)

        return params

    def _apply_eq_and_width(
        self,
        stereo: torch.Tensor,
        eq_db_raw: torch.Tensor,
        width_log: torch.Tensor,
        alpha: float,
    ) -> torch.Tensor:
        if alpha == 0.0:
            return stereo
        T = stereo.shape[-1]
        eq_db = alpha * self._bound(eq_db_raw, 9.0)
        eq_curve_db = torch.matmul(eq_db, self.eq_basis)  # [F]
        h_eq = torch.pow(10.0, eq_curve_db / 20.0).view(1, -1, 1)

        spec = torch.stft(
            stereo, n_fft=self.n_fft_eq, hop_length=self.hop_eq, win_length=self.n_fft_eq,
            window=self.eq_win, center=True, return_complex=True,
        )
        out = torch.istft(
            spec * h_eq, n_fft=self.n_fft_eq, hop_length=self.hop_eq, win_length=self.n_fft_eq,
            window=self.eq_win, center=True, length=T,
        )
        # Mid/Side stereo width adjustment (width=1 at alpha=0)
        w = torch.exp(alpha * self._bound(width_log, 1.15))
        mid = 0.5 * (out[0] + out[1])
        side = 0.5 * (out[0] - out[1]) * w
        return torch.stack([mid + side, mid - side], dim=0)

    def _apply_wow_flutter(self, stereo: torch.Tensor, alpha: float) -> torch.Tensor:
        """Differentiable tape wow/flutter micro-pitch drift (exact 0 delay modulation at alpha=0)."""
        if alpha == 0.0:
            return stereo
        # Strictly zero when wow_cents_raw == 0 -> exact identity!
        wow_cents = alpha * 22.0 * torch.tanh(F.relu(self.wow_cents_raw) / 2.5)
        if float(wow_cents.detach().item()) < 1e-4 and not wow_cents.requires_grad:
            return stereo
        rate_hz = 0.35 + 1.45 * torch.sigmoid(self.wow_rate_raw)
        # Peak delay excursion in samples for sinusoidal pitch dev `wow_cents`
        amp_s = (wow_cents / 1731.23) / (2.0 * math.pi * rate_hz)
        amp_samp = torch.clamp(amp_s * self.sr, max=0.008 * self.sr)
        base_d = amp_samp * 1.15  # causal offset scales smoothly to 0 as wow_cents -> 0

        T = stereo.shape[-1]
        idx = torch.arange(T, device=stereo.device, dtype=torch.float32)
        t_sec = idx / float(self.sr)
        # Slow wow + subtle 2.7x flutter ripple
        lfo = 0.80 * torch.sin(2.0 * math.pi * rate_hz * t_sec) + 0.20 * torch.sin(2.0 * math.pi * (2.73 * rate_hz) * t_sec + 1.1)
        pos = torch.clamp(idx - (base_d + amp_samp * lfo), 0.0, float(T - 2))
        i0 = pos.long()
        frac = pos - i0.float()
        out_l = (1.0 - frac) * stereo[0, i0] + frac * stereo[0, i0 + 1]
        out_r = (1.0 - frac) * stereo[1, i0] + frac * stereo[1, i0 + 1]
        return torch.stack([out_l, out_r], dim=0)

    def _apply_drum_transient_shaper(self, drums: torch.Tensor, alpha: float) -> torch.Tensor:
        """Boost or soften drum hit attack transients without moving any beat timings."""
        if alpha == 0.0:
            return drums
        trans_db = alpha * self._bound(self.drum_trans_db_raw, 8.0)
        mono_abs = drums.abs().mean(dim=0, keepdim=True).unsqueeze(0)  # [1, 1, T]
        kf_len = self.trans_kf.shape[-1]
        ks_len = self.trans_ks.shape[-1]
        env_fast = F.conv1d(F.pad(mono_abs, (kf_len - 1, 0)), self.trans_kf).squeeze(0).squeeze(0)
        env_slow = F.conv1d(F.pad(mono_abs, (ks_len - 1, 0)), self.trans_ks).squeeze(0).squeeze(0)
        # Transient mask in [0, 1] active only on sharp hit attacks
        t_mask = F.relu(env_fast - env_slow) / (env_fast + 1e-4)
        gain = torch.pow(10.0, (trans_db * t_mask) / 20.0).unsqueeze(0)
        return drums * gain

    def _apply_drum_reverb(self, drums: torch.Tensor, alpha: float) -> torch.Tensor:
        """Shared stereo room/hall send for drums (0 wet at alpha=0 or raw<=0)."""
        if alpha == 0.0:
            return drums
        wet = alpha * 0.45 * torch.tanh(F.relu(self.drum_rev_wet_raw) / 2.0)
        if float(wet.detach().item()) < 1e-5 and not wet.requires_grad:
            return drums
        decay_s = 0.15 + 1.45 * torch.sigmoid(self.drum_rev_decay_raw)
        damp = torch.sigmoid(self.drum_rev_damp_raw)
        hf_ratio = 1.0 - 0.80 * damp

        env_lo = torch.exp(-self.drum_rev_t / decay_s).unsqueeze(0)
        env_hi = torch.exp(-self.drum_rev_t / (decay_s * hf_ratio)).unsqueeze(0)
        ir_lo = self.drum_rev_noise * env_lo
        ir_hi = self.drum_rev_noise * env_hi
        norm = torch.sqrt(torch.mean(ir_lo * ir_lo) * ir_lo.shape[-1]) + 1e-6
        ir_lo = ir_lo / norm * 0.75
        ir_hi = ir_hi / norm * 0.75

        T = drums.shape[-1]
        ir_len = ir_lo.shape[-1]
        n_fft = 1 << (T + ir_len - 1).bit_length()
        S = torch.fft.rfft(drums, n=n_fft)
        H_lo = torch.fft.rfft(ir_lo, n=n_fft)
        H_hi = torch.fft.rfft(ir_hi, n=n_fft)
        freqs = torch.fft.rfftfreq(n_fft, d=1.0 / self.sr, device=drums.device).unsqueeze(0)
        # Keep kick sub (< 140 Hz) clean out of the reverb return!
        h_hp = (freqs / (freqs + 140.0)) ** 2
        w_hi = (freqs / (freqs + 2400.0)) ** 2
        H = h_hp * ((1.0 - w_hi) * H_lo + w_hi * H_hi)
        wet_sig = torch.fft.irfft(S * H, n=n_fft)[..., :T]
        return (1.0 - 0.25 * wet) * drums + wet * wet_sig

    def _apply_bus_glue(self, stereo: torch.Tensor, alpha: float) -> torch.Tensor:
        """Gentle odd+even tape/console harmonic glue (exact identity at alpha=0)."""
        if alpha == 0.0:
            return stereo
        drive = alpha * 1.8 * torch.tanh(F.relu(self.bus_drive_raw) / 2.0)
        asym = alpha * 0.28 * torch.tanh(self.bus_asym_raw)
        g = 1.0 + drive
        y = torch.tanh(g * stereo + asym * (stereo * stereo))
        # Remove tiny DC offset introduced by even-harmonic x^2 term & preserve RMS
        y = y - y.mean(dim=-1, keepdim=True)
        in_rms = torch.sqrt(torch.mean(stereo * stereo) + 1e-7)
        out_rms = torch.sqrt(torch.mean(y * y) + 1e-7)
        return y * (in_rms / out_rms)

    def render(
        self,
        synths: dict[str, DifferentiableSuperSynth],
        voice_packs: dict[str, VoicePack],
        kick_env: torch.Tensor,
        drums_2t: torch.Tensor,
        *,
        alpha: float = 1.0,
        target_mel_rms: float | None = None,
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """Render `(morphed_mel, morphed_drums, morphed_mix)` at fade level `alpha in [0, 1]`."""
        mel_renders = []
        for name, syn in synths.items():
            vp = voice_packs[name]
            p_dict = self.build_shifted_synth_params(syn, alpha=alpha)
            y = functional_call(
                syn, p_dict, (vp,),
                {"enable_curves": True, "kick_env": kick_env, "formant_max_q": 6.0},
            )
            mel_renders.append(y)
        mel = sum(mel_renders)

        # Keep morphed melodic energy anchored near baseline RMS before explicit balance trim
        if target_mel_rms is not None and alpha > 0.0:
            cur_rms = torch.sqrt(torch.mean(mel * mel) + 1e-7)
            mel = mel * torch.clamp(target_mel_rms / cur_rms, 0.25, 4.0)

        # Stage 2A: Melodic world bus (wow/flutter + tilt EQ + width + synth/drum balance)
        mel = self._apply_wow_flutter(mel, alpha=alpha)
        mel = self._apply_eq_and_width(mel, self.mel_eq_db_raw, self.mel_width_log, alpha=alpha)
        if alpha > 0.0:
            mel = mel * torch.exp(alpha * self._bound(self.mel_gain_log, 0.55))

        # Stage 2B: Drum Era Bus (exact original drum pattern + matched tone/snap/room/width)
        drums_out = self._apply_drum_transient_shaper(drums_2t, alpha=alpha)
        drums_out = self._apply_eq_and_width(drums_out, self.drum_eq_db_raw, self.drum_width_log, alpha=alpha)
        drums_out = self._apply_drum_reverb(drums_out, alpha=alpha)
        # Preserve drum loudness so style EQ doesn't silently mute the beat
        if alpha > 0.0:
            d_in_rms = torch.sqrt(torch.mean(drums_2t * drums_2t) + 1e-7)
            d_out_rms = torch.sqrt(torch.mean(drums_out * drums_out) + 1e-7)
            drums_out = drums_out * torch.clamp(d_in_rms / d_out_rms, 0.5, 2.0)

        mix = self._apply_bus_glue(mel + drums_out, alpha=alpha)
        return mel, drums_out, mix

    def regularization_loss(self) -> torch.Tensor:
        """Gentle L2 + EQ smoothness penalty so learned deltas stay clean and interpretable."""
        l2 = sum((p * p).mean() for p in self.parameters()) / max(1, sum(1 for _ in self.parameters()))
        mel_eq_sm = ((self.mel_eq_db_raw[1:] - self.mel_eq_db_raw[:-1]) ** 2).mean()
        drm_eq_sm = ((self.drum_eq_db_raw[1:] - self.drum_eq_db_raw[:-1]) ** 2).mean()
        return 0.004 * l2 + 0.006 * (mel_eq_sm + drm_eq_sm)

    @torch.no_grad()
    def export_summary(self, alpha: float = 1.0) -> dict:
        a = float(alpha)
        osc_names = ("saw", "pulse", "sub", "fm", "noise", "wt")
        d_osc = (a * self._bound(self.d_osc_logits, 2.6)).cpu().tolist()
        return {
            "alpha": a,
            "synth_deltas": {
                "osc_bias": {k: round(v, 2) for k, v in zip(osc_names, d_osc)},
                "unison_detune_logit": round(float(a * self._bound(self.d_unison_detune, 5.5)), 2),
                "unison_mix_logit": round(float(a * self._bound(self.d_unison_mix, 5.5)), 2),
                "stereo_spread_logit": round(float(a * self._bound(self.d_stereo_spread, 6.0)), 2),
                "attack_mult": round(float(math.exp(a * self._bound(self.d_log_attack, 1.8))), 2),
                "decay_mult": round(float(math.exp(a * self._bound(self.d_log_decay, 1.3))), 2),
                "release_mult": round(float(math.exp(a * self._bound(self.d_log_release, 1.5))), 2),
                "lp_cutoff_oct": round(float(a * self._bound(self.d_lp_log, 2.0) / math.log(2.0)), 2),
                "hp_cutoff_oct": round(float(a * self._bound(self.d_hp_log, 1.4) / math.log(2.0)), 2),
                "resonance_logit": round(float(a * self._bound(self.d_res_logit, 3.0)), 2),
                "drive_logit": round(float(a * self._bound(self.d_drive_logit, 3.2)), 2),
                "formant_mix_logit": round(float(a * self._bound(self.d_formant_mix_logit, 5.0)), 2),
                "chorus_wet_logit": round(float(a * self._bound(self.d_chorus_wet_logit, 5.5)), 2),
                "delay_wet_logit": round(float(a * self._bound(self.d_delay_wet_logit, 6.5)), 2),
                "reverb_wet_logit": round(float(a * self._bound(self.d_reverb_wet_logit, 5.5)), 2),
                "reverb_decay_mult": round(float(math.exp(a * self._bound(self.d_log_rev_decay, 1.4))), 2),
                "reverb_damp_logit": round(float(a * self._bound(self.d_rev_damp_logit, 5.5)), 2),
                "sidechain_depth_logit": round(float(a * self._bound(self.d_sidechain_depth_logit, 7.0)), 2),
                "sidechain_lp_duck_logit": round(float(a * self._bound(self.d_sidechain_lp_duck_logit, 5.0)), 2),
            },
            "bus_and_drums": {
                "wow_cents": round(float(a * 22.0 * torch.tanh(F.relu(self.wow_cents_raw) / 2.5)), 2),
                "wow_rate_hz": round(float(0.35 + 1.45 * torch.sigmoid(self.wow_rate_raw)), 2),
                "mel_eq_db": [round(float(x), 2) for x in (a * self._bound(self.mel_eq_db_raw, 9.0)).cpu().tolist()],
                "mel_width_mult": round(float(math.exp(a * self._bound(self.mel_width_log, 1.15))), 2),
                "drum_eq_db": [round(float(x), 2) for x in (a * self._bound(self.drum_eq_db_raw, 9.0)).cpu().tolist()],
                "drum_transient_db": round(float(a * self._bound(self.drum_trans_db_raw, 8.0)), 2),
                "drum_reverb_wet": round(float(a * 0.45 * torch.tanh(F.relu(self.drum_rev_wet_raw) / 2.0)), 3),
                "drum_reverb_decay_s": round(float(0.15 + 1.45 * torch.sigmoid(self.drum_rev_decay_raw)), 2),
                "drum_width_mult": round(float(math.exp(a * self._bound(self.drum_width_log, 1.15))), 2),
                "bus_drive": round(float(a * 1.8 * torch.tanh(F.relu(self.bus_drive_raw) / 2.0)), 2),
                "mel_to_drum_db": round(float(20.0 * math.log10(math.exp(a * self._bound(self.mel_gain_log, 0.55)))), 2),
            },
            "eq_knots_hz": [round(float(x), 1) for x in self.eq_knots_hz.cpu().tolist()],
        }


class SonicStyleLoss(nn.Module):
    """Melody-blind, orderless acoustic & perceptual style loss.

    Compares two songs' sonic worlds strictly through time-order-invariant statistics:
      1. 32-band Mel LTAS mean + temporal std (spectral tilt, sub, warmth, presence, air)
      2. 16-band Mid/Side stereo width profile (tight mono-ish 80s vs ultra-wide EDM)
      3. 24-band normalized Mel Gram matrix (harmonic texture, formant peaks, saturation)
      4. 6-band amplitude modulation spectrum (quarter-note sidechain pumping at 1.5-3.5 Hz
         + attack sharpness / reverb fill at 6-24 Hz) + gap/sustain percentile contrast
      5. Drum timbre LTAS + stereo width + transient punch ratio
      6. Combined mix LTAS + synth-to-drum loudness balance.
    """

    def __init__(self, sr: int = 24000, n_fft: int = 1024, hop: int = 256):
        super().__init__()
        self.sr = sr
        self.n_fft = n_fft
        self.hop = hop
        self.frame_rate = sr / float(hop)  # 93.75 Hz at 24 kHz
        self.register_buffer("win", torch.hann_window(n_fft))
        self.register_buffer("mel32", _build_mel_filterbank(n_fft, sr, 32, fmin=45.0, fmax=11000.0))
        self.register_buffer("mel24", _build_mel_filterbank(n_fft, sr, 24, fmin=55.0, fmax=10500.0))
        self.register_buffer("mel16", _build_mel_filterbank(n_fft, sr, 16, fmin=60.0, fmax=10000.0))
        self.register_buffer("mel6", _build_mel_filterbank(n_fft, sr, 6, fmin=60.0, fmax=10000.0))

    def _normalize_rms(self, x: torch.Tensor) -> torch.Tensor:
        rms = torch.sqrt(torch.mean(x * x) + 1e-8)
        return x / rms

    def _stft_power(self, x: torch.Tensor) -> torch.Tensor:
        spec = torch.stft(
            x, n_fft=self.n_fft, hop_length=self.hop, win_length=self.n_fft,
            window=self.win, center=True, return_complex=True,
        )
        return spec.real * spec.real + spec.imag * spec.imag + 1e-10

    def extract_stem_stats(self, stereo: torch.Tensor) -> dict[str, torch.Tensor]:
        """Compute differentiable, orderless style fingerprint of a stereo [2, T] stem."""
        x = self._normalize_rms(stereo)
        mid = 0.5 * (x[0] + x[1])
        side = 0.5 * (x[0] - x[1])

        pow_lr = self._stft_power(x)        # [2, F, N]
        pow_avg = 0.5 * (pow_lr[0] + pow_lr[1])  # [F, N]
        pow_mid = self._stft_power(mid.unsqueeze(0))[0]
        pow_side = self._stft_power(side.unsqueeze(0))[0]

        # 1. 32-band Log-Mel LTAS (dB) mean & std
        m32 = torch.matmul(self.mel32, pow_avg)
        m32_db = 10.0 * torch.log10(m32 + 1e-7)
        ltas_mean = m32_db.mean(dim=-1)
        ltas_std = torch.sqrt(m32_db.var(dim=-1, unbiased=False) + 1e-4)

        # 2. 16-band Stereo Width Profile: log10(E_side / E_mid) per frequency band
        mid16 = torch.matmul(self.mel16, pow_mid).mean(dim=-1)
        side16 = torch.matmul(self.mel16, pow_side).mean(dim=-1)
        stereo_ratio_db = 10.0 * torch.log10((side16 + 1e-6) / (mid16 + 1e-6))

        # 3. 24-band Normalized Mel Gram Matrix (inter-band harmonic/formant texture)
        m24_db = 10.0 * torch.log10(torch.matmul(self.mel24, pow_avg) + 1e-7)
        m24_norm = (m24_db - m24_db.mean(dim=-1, keepdim=True)) / (
            torch.sqrt(m24_db.var(dim=-1, keepdim=True, unbiased=False) + 1e-3)
        )
        gram = torch.matmul(m24_norm, m24_norm.T) / float(m24_norm.shape[-1])

        # 4. 6-band Amplitude Modulation Spectrum (pumping at 1.2-4.5 Hz, snap/reverb at 6-24 Hz)
        env6 = torch.sqrt(torch.matmul(self.mel6, pow_avg) + 1e-8)  # [6, N]
        env6_rel = (env6 - env6.mean(dim=-1, keepdim=True)) / (env6.mean(dim=-1, keepdim=True) + 1e-5)
        N = env6_rel.shape[-1]
        n_mod_fft = 1 << max(8, (N - 1).bit_length())
        mod_mag = torch.fft.rfft(env6_rel, n=n_mod_fft, dim=-1).abs() / math.sqrt(float(N))
        mod_freqs = torch.fft.rfftfreq(n_mod_fft, d=1.0 / self.frame_rate, device=stereo.device)

        # Summarize modulation energy in 5 musically meaningful rate bands
        mod_bands = [(0.7, 1.5), (1.5, 2.8), (2.8, 5.2), (5.2, 11.0), (11.0, 24.0)]
        mod_summary = []
        for f0, f1 in mod_bands:
            mask = (mod_freqs >= f0) & (mod_freqs < f1)
            if int(mask.sum().item()) > 0:
                val = torch.log1p(mod_mag[:, mask].mean(dim=-1))
            else:
                val = torch.zeros(6, device=stereo.device)
            mod_summary.append(val)
        mod_feat = torch.stack(mod_summary, dim=-1)  # [6, 5]

        # 5. Dynamic Contrast / Reverb Tail Fill (p85 - p20 in dB on 6 bands + crest ratio)
        env6_db = 20.0 * torch.log10(env6 + 1e-5)
        q20 = torch.quantile(env6_db, 0.20, dim=-1)
        q85 = torch.quantile(env6_db, 0.85, dim=-1)
        q95 = torch.quantile(env6_db, 0.95, dim=-1)
        q50 = torch.quantile(env6_db, 0.50, dim=-1)
        gap_depth_db = q85 - q20       # Large = dry staccato / heavy pump; small = continuous reverb wash
        punch_crest_db = q95 - q50     # Large = sharp transient snap; small = smooth compressed/soft

        # 6. Spectral flatness (geometric/arithmetic mean ratio in upper bands)
        hi_pow = pow_avg[16:, :]
        flatness = torch.exp(torch.log(hi_pow + 1e-9).mean(dim=0)) / (hi_pow.mean(dim=0) + 1e-9)
        flatness_mean = flatness.mean()

        return {
            "ltas_mean": ltas_mean,
            "ltas_std": ltas_std,
            "stereo_ratio_db": stereo_ratio_db,
            "gram": gram,
            "mod_feat": mod_feat,
            "gap_depth_db": gap_depth_db,
            "punch_crest_db": punch_crest_db,
            "flatness": flatness_mean,
        }

    def forward(
        self,
        pred_mel: torch.Tensor,
        pred_drums: torch.Tensor,
        pred_mix: torch.Tensor,
        targ_mel_stats: dict[str, torch.Tensor],
        targ_drum_stats: dict[str, torch.Tensor],
        targ_mix_stats: dict[str, torch.Tensor],
        targ_mel_drum_ratio_db: torch.Tensor,
    ) -> tuple[torch.Tensor, dict[str, float]]:
        pm = self.extract_stem_stats(pred_mel)
        pd = self.extract_stem_stats(pred_drums)
        px = self.extract_stem_stats(pred_mix)

        # Melodic world style matching (all normalized to O(1) scale)
        l_mel_ltas = F.l1_loss(pm["ltas_mean"], targ_mel_stats["ltas_mean"]) / 6.0
        l_mel_std = F.l1_loss(pm["ltas_std"], targ_mel_stats["ltas_std"]) / 3.0
        l_mel_stereo = F.l1_loss(pm["stereo_ratio_db"], targ_mel_stats["stereo_ratio_db"]) / 6.0
        l_mel_gram = F.l1_loss(pm["gram"], targ_mel_stats["gram"]) * 4.0
        l_mel_mod = F.l1_loss(pm["mod_feat"], targ_mel_stats["mod_feat"]) * 3.5
        l_mel_gap = (
            F.l1_loss(pm["gap_depth_db"], targ_mel_stats["gap_depth_db"]) / 6.0
            + F.l1_loss(pm["punch_crest_db"], targ_mel_stats["punch_crest_db"]) / 4.0
        )
        l_mel_flat = (pm["flatness"] - targ_mel_stats["flatness"]).abs() * 4.0

        # Drum era/room matching
        l_drm_ltas = F.l1_loss(pd["ltas_mean"], targ_drum_stats["ltas_mean"]) / 6.0
        l_drm_stereo = F.l1_loss(pd["stereo_ratio_db"], targ_drum_stats["stereo_ratio_db"]) / 6.0
        l_drm_punch = F.l1_loss(pd["punch_crest_db"], targ_drum_stats["punch_crest_db"]) / 4.0
        l_drm_gap = F.l1_loss(pd["gap_depth_db"], targ_drum_stats["gap_depth_db"]) / 6.0

        # Full mix balance + synth-to-drum loudness ratio
        l_mix_ltas = F.l1_loss(px["ltas_mean"], targ_mix_stats["ltas_mean"]) / 6.0
        p_ratio_db = 20.0 * torch.log10(
            (torch.sqrt(torch.mean(pred_mel * pred_mel) + 1e-8))
            / (torch.sqrt(torch.mean(pred_drums * pred_drums) + 1e-8))
        )
        l_balance = (p_ratio_db - targ_mel_drum_ratio_db).abs() / 6.0

        total = (
            1.60 * l_mel_ltas
            + 0.65 * l_mel_std
            + 1.35 * l_mel_stereo
            + 0.90 * l_mel_gram
            + 1.85 * l_mel_mod
            + 0.95 * l_mel_gap
            + 0.50 * l_mel_flat
            + 1.15 * l_drm_ltas
            + 0.70 * l_drm_stereo
            + 0.85 * l_drm_punch
            + 0.45 * l_drm_gap
            + 0.70 * l_mix_ltas
            + 0.55 * l_balance
        )
        parts = {
            "total": round(float(total.item()), 4),
            "mel_ltas": round(float(l_mel_ltas.item()), 4),
            "mel_stereo": round(float(l_mel_stereo.item()), 4),
            "mel_mod": round(float(l_mel_mod.item()), 4),
            "mel_gap": round(float(l_mel_gap.item()), 4),
            "mel_gram": round(float(l_mel_gram.item()), 4),
            "drum_style": round(float((l_drm_ltas + l_drm_stereo + l_drm_punch).item()), 4),
            "balance_db_err": round(float((p_ratio_db - targ_mel_drum_ratio_db).abs().item()), 2),
        }
        return total, parts


def load_song_bundle(song_id: str, style_window: tuple[float, float]) -> dict:
    """Load audio stems, verified voice packs, and frozen fitted synths for a clip."""
    cfg = next(c for c in EXPERIMENTS if c["song_id"] == song_id)
    res_path = SYNTH_MATCH_OUT / song_id / "result.json"
    if not res_path.is_file():
        res_path = SYNTH_MATCH_OUT / "v1" / song_id / "result.json"
    res = json.loads(res_path.read_text())

    sr = int(res["sr"])
    t0 = float(cfg["t0"])
    dur = float(cfg["dur"])
    bpm = float(cfg["bpm"])
    bar_sec = 4.0 * 60.0 / bpm

    backing_np = load_audio_stereo(cfg["backing_path"], sr=sr, start=t0, dur=dur)
    drums_np = load_audio_stereo(cfg["drums_path"], sr=sr, start=t0, dur=dur)
    n_samples = min(len(backing_np), len(drums_np))
    backing_np = backing_np[:n_samples]
    drums_np = drums_np[:n_samples]
    melodic_np = backing_np - drums_np

    vocal_np = None
    vocal_gain = float(cfg.get("vocal_gain", 1.0))
    if cfg.get("vocal_path") and Path(cfg["vocal_path"]).is_file():
        v_raw = load_audio_stereo(cfg["vocal_path"], sr=sr, start=t0, dur=dur)
        if len(v_raw) >= n_samples // 2:
            if len(v_raw) < n_samples:
                v_raw = np.pad(v_raw, ((0, n_samples - len(v_raw)), (0, 0)))
            vocal_np = v_raw[:n_samples] * vocal_gain

    aux_np = {}
    if cfg.get("aux_stem_paths"):
        for g, p in cfg["aux_stem_paths"].items():
            if p and Path(p).is_file():
                aux_np[g] = load_audio_stereo(p, sr=sr, start=t0, dur=dur)[:n_samples]

    raw_tracks = read_midi_tracks(cfg["midi_path"], t0=t0, t1=t0 + n_samples / sr)
    synths: dict[str, DifferentiableSuperSynth] = {}
    voice_packs: dict[str, VoicePack] = {}
    for syn_dict in res["synths"]:
        tr_name = syn_dict["name"]
        raw_notes = raw_tracks.get(tr_name, [])
        low = tr_name.lower()
        ref = aux_np["bass"] if ("bass" in low and "bass" in aux_np) else aux_np.get("other", melodic_np)
        verified, stats = verify_and_snap_track(
            raw_notes, ref, sr, track_name=tr_name, bar_sec=bar_sec, vocal_audio=vocal_np
        )
        if stats.dropped_track_bleed or len(verified) < 2:
            continue
        vp = pack_notes_to_voices(verified, n_samples, sr, max_voices=7)
        syn = synth_from_patch_dict(syn_dict, sr, n_samples, vp.n_notes)
        for p in syn.parameters():
            p.requires_grad_(False)
        synths[tr_name] = syn
        voice_packs[tr_name] = vp

    kick_env_t = extract_kick_envelope(drums_np, sr=sr, bpm=bpm, n_samples=n_samples)
    drums_2t = torch.from_numpy(drums_np.T.copy())
    melodic_2t = torch.from_numpy(melodic_np.T.copy())
    backing_2t = torch.from_numpy(backing_np.T.copy())
    vocal_2t = torch.from_numpy(vocal_np.T.copy()) if vocal_np is not None else None

    # Slice the pure vocal-less style window for clean style statistics & fast optimization
    ws0 = max(0, int(round(style_window[0] * sr)))
    ws1 = min(n_samples, int(round(style_window[1] * sr)))
    win_vps = {k: slice_voice_pack(vp, [(ws0, ws1)]) for k, vp in voice_packs.items()}
    # Need slice-matched synths? No! DifferentiableSuperSynth takes any vp.n_samples <= syn.n_samples
    # using curve interpolation! Verify noise_buf length is >= slice length (always true).
    win_kick = kick_env_t[ws0:ws1]
    win_drums = drums_2t[:, ws0:ws1]
    win_mel = melodic_2t[:, ws0:ws1]
    win_backing = backing_2t[:, ws0:ws1]

    # Measure rebuilt baseline melodic RMS on full clip and window
    with torch.no_grad():
        base_mel_win = sum(syn(win_vps[k], enable_curves=True, kick_env=win_kick) for k, syn in synths.items())
        base_mel_full = sum(syn(voice_packs[k], enable_curves=True, kick_env=kick_env_t) for k, syn in synths.items())
        base_rms_win = float(torch.sqrt(torch.mean(base_mel_win * base_mel_win) + 1e-8).item())
        base_rms_full = float(torch.sqrt(torch.mean(base_mel_full * base_mel_full) + 1e-8).item())

    return {
        "song_id": song_id,
        "title": cfg["title"],
        "subtitle": cfg["subtitle"],
        "sr": sr,
        "bpm": bpm,
        "dur": n_samples / float(sr),
        "style_window": [style_window[0], style_window[1]],
        "fit_version": res["synths"][0].get("version", 1) if res.get("synths") else 1,
        "synths": synths,
        "voice_packs": voice_packs,
        "kick_env": kick_env_t,
        "drums_2t": drums_2t,
        "melodic_2t": melodic_2t,
        "backing_2t": backing_2t,
        "vocal_2t": vocal_2t,
        "win_vps": win_vps,
        "win_kick": win_kick,
        "win_drums": win_drums,
        "win_mel": win_mel,
        "win_backing": win_backing,
        "base_rms_win": base_rms_win,
        "base_rms_full": base_rms_full,
        "base_mel_win": base_mel_win,
        "base_mel_full": base_mel_full,
    }


def optimize_style_direction(
    src: dict,
    tgt: dict,
    *,
    steps: int = 110,
    lr: float = 0.06,
    out_dir: Path,
    fade_levels: tuple[float, ...] = (0.0, 0.25, 0.50, 0.75, 1.0),
) -> dict:
    """Optimize compact cross-cutting style transfer src -> tgt and render fade ladder."""
    t0 = time.time()
    out_dir.mkdir(parents=True, exist_ok=True)
    sr = src["sr"]
    loss_fn = SonicStyleLoss(sr=sr)
    op = CrossCuttingStyleOperator(sr=sr)

    with torch.no_grad():
        targ_mel_stats = loss_fn.extract_stem_stats(tgt["win_mel"])
        targ_drum_stats = loss_fn.extract_stem_stats(tgt["win_drums"])
        targ_mix_stats = loss_fn.extract_stem_stats(tgt["win_backing"])
        targ_ratio_db = 20.0 * torch.log10(
            torch.sqrt(torch.mean(tgt["win_mel"] ** 2) + 1e-8)
            / torch.sqrt(torch.mean(tgt["win_drums"] ** 2) + 1e-8)
        )
        # Baseline (alpha=0) style distance from source rebuilt to target original
        base_loss, base_parts = loss_fn(
            src["base_mel_win"], src["win_drums"], src["base_mel_win"] + src["win_drums"],
            targ_mel_stats, targ_drum_stats, targ_mix_stats, targ_ratio_db,
        )
        src_orig_stats = loss_fn.extract_stem_stats(src["win_mel"])
        src_orig_drm_stats = loss_fn.extract_stem_stats(src["win_drums"])

    print(
        f"\n=== Style Swap: {src['song_id']} -> {tgt['song_id']} "
        f"(init style_loss={base_parts['total']:.4f}, mel_ltas={base_parts['mel_ltas']:.3f}, "
        f"stereo={base_parts['mel_stereo']:.3f}, mod={base_parts['mel_mod']:.3f}) ===",
        flush=True,
    )

    opt = torch.optim.Adam(op.parameters(), lr=lr)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=steps, eta_min=lr * 0.12)
    history = [{"step": 0, **base_parts}]

    for step in range(steps):
        opt.zero_grad()
        pred_mel, pred_drm, pred_mix = op.render(
            src["synths"], src["win_vps"], src["win_kick"], src["win_drums"],
            alpha=1.0, target_mel_rms=src["base_rms_win"],
        )
        loss_style, parts = loss_fn(
            pred_mel, pred_drm, pred_mix,
            targ_mel_stats, targ_drum_stats, targ_mix_stats, targ_ratio_db,
        )
        loss_reg = op.regularization_loss()
        loss_tot = loss_style + loss_reg
        loss_tot.backward()
        torch.nn.utils.clip_grad_norm_(op.parameters(), 3.0)
        opt.step()
        sched.step()

        if step == 0 or (step + 1) % 20 == 0 or step == steps - 1:
            history.append({"step": step + 1, **parts})
            print(
                f"  step {step+1:3d}/{steps} total={parts['total']:.4f} "
                f"ltas={parts['mel_ltas']:.3f} stereo={parts['mel_stereo']:.3f} "
                f"mod={parts['mel_mod']:.3f} gap={parts['mel_gap']:.3f} "
                f"drums={parts['drum_style']:.3f} ({time.time()-t0:.1f}s)",
                flush=True,
            )

    # Save reference audio (source original backing/full/melodic + target style reference snippet)
    audio_files: dict[str, str] = {}
    save_mp3(out_dir / "orig_backing.mp3", src["backing_2t"].numpy(), sr)
    save_mp3(out_dir / "orig_melodic.mp3", src["melodic_2t"].numpy(), sr)
    audio_files["orig_backing"] = "orig_backing.mp3"
    audio_files["orig_melodic"] = "orig_melodic.mp3"
    if src["vocal_2t"] is not None:
        save_mp3(out_dir / "orig_full.mp3", (src["backing_2t"] + src["vocal_2t"]).numpy(), sr)
        audio_files["orig_full"] = "orig_full.mp3"
    save_mp3(out_dir / "target_ref_backing.mp3", tgt["win_backing"].numpy(), sr)
    save_mp3(out_dir / "target_ref_melodic.mp3", tgt["win_mel"].numpy(), sr)
    audio_files["target_ref_backing"] = "target_ref_backing.mp3"
    audio_files["target_ref_melodic"] = "target_ref_melodic.mp3"

    # Render full-clip fade ladder (0%, 25%, 50%, 75%, 100%) + collect style trajectory metrics
    fade_records = []
    final_win_stats = None
    final_win_drm_stats = None
    with torch.no_grad():
        for alpha in fade_levels:
            pct = int(round(alpha * 100))
            mel_f, drm_f, mix_f = op.render(
                src["synths"], src["voice_packs"], src["kick_env"], src["drums_2t"],
                alpha=alpha, target_mel_rms=src["base_rms_full"],
            )
            # Evaluate style loss cleanly on the style window at this fade level
            mel_w, drm_w, mix_w = op.render(
                src["synths"], src["win_vps"], src["win_kick"], src["win_drums"],
                alpha=alpha, target_mel_rms=src["base_rms_win"],
            )
            _, w_parts = loss_fn(
                mel_w, drm_w, mix_w,
                targ_mel_stats, targ_drum_stats, targ_mix_stats, targ_ratio_db,
            )
            if pct == 100:
                final_win_stats = loss_fn.extract_stem_stats(mel_w)
                final_win_drm_stats = loss_fn.extract_stem_stats(drm_w)

            f_mix = f"fade_{pct:03d}_backing.mp3"
            f_mel = f"fade_{pct:03d}_melodic.mp3"
            save_mp3(out_dir / f_mix, mix_f.cpu().numpy(), sr)
            save_mp3(out_dir / f_mel, mel_f.cpu().numpy(), sr)
            rec = {
                "alpha": alpha,
                "pct": pct,
                "backing_file": f_mix,
                "melodic_file": f_mel,
                "style_loss": w_parts,
            }
            if src["vocal_2t"] is not None:
                f_full = f"fade_{pct:03d}_full.mp3"
                save_mp3(out_dir / f_full, (mix_f + src["vocal_2t"]).cpu().numpy(), sr)
                rec["full_file"] = f_full
            fade_records.append(rec)

    # Export diagnostic curves (LTAS, Stereo Width, Modulation/Pumping) for Source vs Swapped vs Target
    def _to_list(t: torch.Tensor) -> list[float]:
        return [round(float(x), 3) for x in t.cpu().tolist()]

    with torch.no_grad():
        src_reb_stats = loss_fn.extract_stem_stats(src["base_mel_win"])

    charts = {
        "mel32_ltas": {
            "source_rebuilt": _to_list(src_reb_stats["ltas_mean"]),
            "swapped_100": _to_list(final_win_stats["ltas_mean"]),
            "target_orig": _to_list(targ_mel_stats["ltas_mean"]),
        },
        "stereo16_db": {
            "source_rebuilt": _to_list(src_reb_stats["stereo_ratio_db"]),
            "swapped_100": _to_list(final_win_stats["stereo_ratio_db"]),
            "target_orig": _to_list(targ_mel_stats["stereo_ratio_db"]),
        },
        "mod_rates_mean": {
            "labels": ["0.7-1.5 Hz (Sway)", "1.5-2.8 Hz (1/4 Pump)", "2.8-5.2 Hz (1/8 Bounce)", "5.2-11 Hz (Riff)", "11-24 Hz (Snap/Dry)"],
            "source_rebuilt": _to_list(src_reb_stats["mod_feat"].mean(dim=0)),
            "swapped_100": _to_list(final_win_stats["mod_feat"].mean(dim=0)),
            "target_orig": _to_list(targ_mel_stats["mod_feat"].mean(dim=0)),
        },
        "drum_ltas": {
            "source_orig": _to_list(src_orig_drm_stats["ltas_mean"]),
            "swapped_100": _to_list(final_win_drm_stats["ltas_mean"]),
            "target_orig": _to_list(targ_drum_stats["ltas_mean"]),
        },
    }

    init_tot = base_parts["total"]
    final_tot = fade_records[-1]["style_loss"]["total"]
    reduction_pct = round(100.0 * (init_tot - final_tot) / max(1e-6, init_tot), 1)

    result = {
        "direction_id": out_dir.name,
        "source_id": src["song_id"],
        "source_title": src["title"],
        "source_bpm": src["bpm"],
        "source_fit_version": src["fit_version"],
        "target_id": tgt["song_id"],
        "target_title": tgt["title"],
        "target_bpm": tgt["bpm"],
        "duration": round(src["dur"], 2),
        "style_window_src": src["style_window"],
        "style_window_tgt": tgt["style_window"],
        "elapsed_s": round(time.time() - t0, 1),
        "metrics": {
            "initial_style_loss": init_tot,
            "final_style_loss": final_tot,
            "style_loss_reduction_pct": reduction_pct,
            "init_parts": base_parts,
            "final_parts": fade_records[-1]["style_loss"],
        },
        "learned_operator": op.export_summary(alpha=1.0),
        "audio_files": audio_files,
        "fades": fade_records,
        "charts": charts,
        "history": history,
    }
    (out_dir / "result.json").write_text(json.dumps(result, indent=2))
    print(
        f"  DONE {out_dir.name}: style_loss {init_tot:.4f} -> {final_tot:.4f} "
        f"(-{reduction_pct:.1f}%) in {result['elapsed_s']}s",
        flush=True,
    )
    return result


HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Sonic Style Swap — Sweet Dreams ↔ We Found Love</title>
<style>
  :root {
    --bg: #0e1118;
    --panel: #161b26;
    --panel2: #1e2534;
    --border: #2c3549;
    --text: #e8edf7;
    --muted: #94a3b8;
    --blue: #60a5fa;
    --green: #4ade80;
    --amber: #fbbf24;
    --pink: #f472b6;
    --purple: #c084fc;
    --cyan: #22d3ee;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; padding: 24px; background: var(--bg); color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    line-height: 1.45;
  }
  .wrap { max-width: 1220px; margin: 0 auto; }
  h1 { margin: 0 0 6px; font-size: 26px; font-weight: 700; }
  .lead { color: var(--muted); margin: 0 0 22px; font-size: 14px; max-width: 960px; }
  .card {
    background: var(--panel); border: 1px solid var(--border);
    border-radius: 14px; padding: 20px; margin-bottom: 28px;
  }
  .card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; flex-wrap: wrap; }
  .card h2 { margin: 0 0 4px; font-size: 20px; }
  .sub { color: var(--muted); font-size: 13px; margin: 0; }
  .metrics { display: flex; gap: 8px; flex-wrap: wrap; }
  .pill {
    background: var(--panel2); border: 1px solid var(--border);
    border-radius: 8px; padding: 5px 10px; font-size: 12px;
  }
  .pill b { color: var(--green); }
  .transport {
    display: flex; flex-direction: column; gap: 12px;
    margin: 16px 0 14px; padding: 14px; background: var(--panel2);
    border-radius: 10px; border: 1px solid var(--border);
  }
  .fade-hero {
    display: flex; align-items: center; gap: 14px; flex-wrap: wrap;
    padding: 12px 14px; border-radius: 10px;
    background: linear-gradient(135deg, #17233a 0%, #261838 100%);
    border: 1px solid #3c4d73;
  }
  .fade-hero label { font-size: 13px; font-weight: 600; min-width: 155px; color: #dbeafe; }
  .fade-slider { flex: 1; min-width: 220px; accent-color: var(--purple); cursor: pointer; height: 8px; }
  .fade-badge {
    font-family: ui-monospace, monospace; font-size: 14px; font-weight: 700;
    color: var(--purple); min-width: 78px; text-align: right;
  }
  .btn-group { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
  .btn-label { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .05em; min-width: 96px; }
  button {
    background: #252e42; color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 6px 11px; font-size: 12.5px; cursor: pointer;
    transition: background .12s, border-color .12s;
  }
  button:hover { background: #313d57; }
  button.play-btn { background: #2563eb; border-color: #3b82f6; font-weight: 600; min-width: 82px; }
  button.play-btn:hover { background: #1d4ed8; }
  button.active { background: #7c3aed; border-color: var(--purple); color: #fff; font-weight: 600; }
  button.mode-active { background: #0f766e; border-color: #14b8a6; color: #fff; font-weight: 600; }
  button.ref-btn { background: #2d2316; border-color: #78551b; color: #fde68a; }
  button.ref-btn.active { background: #b45309; border-color: var(--amber); color: #fff; }
  .seek-row { display: flex; align-items: center; gap: 10px; width: 100%; }
  .seek-row input[type=range] { flex: 1; accent-color: var(--blue); cursor: pointer; }
  .timecode { font-variant-numeric: tabular-nums; font-size: 12px; color: var(--muted); min-width: 92px; text-align: right; }

  .charts-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 12px; margin-top: 14px; }
  .chart-box { background: #11151e; border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px; }
  .chart-title { display: flex; justify-content: space-between; align-items: center; font-size: 12px; color: var(--muted); margin-bottom: 6px; flex-wrap: wrap; gap: 6px; }
  .legend { display: flex; gap: 10px; font-size: 11px; }
  .legend span { display: inline-flex; align-items: center; gap: 4px; }
  .dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
  canvas { width: 100%; height: 155px; display: block; }

  .knob-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 12px; margin-top: 14px; }
  .knob-card { background: var(--panel2); border: 1px solid var(--border); border-radius: 10px; padding: 12px; font-size: 12px; }
  .knob-card h3 { margin: 0 0 8px; font-size: 13.5px; color: var(--blue); }
  .kv { display: flex; justify-content: space-between; padding: 2px 0; border-bottom: 1px solid rgba(255,255,255,0.05); }
  .kv span { color: var(--muted); }
  .kv b { font-family: ui-monospace, monospace; font-weight: 600; }
</style>
</head>
<body>
<div class="wrap">
  <h1>Bidirectional Sonic Style Swap: Sweet Dreams ↔ We Found Love</h1>
  <p class="lead">
    Each direction freezes the source song's verified MIDI notes, fitted Synth-Match patches, and exact drum pattern,
    then optimizes a single compact <b>~49-parameter Cross-Cutting Style Operator</b> (relative synth shifts + tape wow/flutter
    + shared Master &amp; Drum Era Bus) against a melody-blind <b>Sonic Style Loss</b> (32-band LTAS, 16-band stereo width,
    24-band texture Gram matrix, 6-band pumping/modulation spectrum, and drum timbre/punch).
    Use the <b>Fade Slider</b> or step buttons to morph seamlessly from <b>0% → 100%</b> on the exact same playhead.
  </p>
  <div id="cards"></div>
</div>
<script>
const DATA = __DATA_JSON__;

function fmt(sec) {
  if (!isFinite(sec)) return "0:00.0";
  const m = Math.floor(sec / 60);
  const s = (sec % 60).toFixed(1).padStart(4, "0");
  return `${m}:${s}`;
}

function drawMultiLine(canvas, seriesList, yMin, yMax, xLabels) {
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth || 340;
  const h = canvas.clientHeight || 155;
  canvas.width = w * dpr;
  canvas.height = h * dpr;
  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);
  const pad = { l: 34, r: 10, t: 10, b: 22 };
  const pw = w - pad.l - pad.r;
  const ph = h - pad.t - pad.b;

  ctx.clearRect(0, 0, w, h);
  ctx.strokeStyle = "#242c3d";
  ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const y = pad.t + (ph * i) / 4;
    ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(pad.l + pw, y); ctx.stroke();
    const val = yMax - ((yMax - yMin) * i) / 4;
    ctx.fillStyle = "#7c8aa3";
    ctx.font = "10px ui-monospace, monospace";
    ctx.fillText(val.toFixed(1), 2, y + 3);
  }

  for (const s of seriesList) {
    const arr = s.values;
    if (!arr || !arr.length) continue;
    ctx.strokeStyle = s.color;
    ctx.lineWidth = s.width || 2;
    ctx.setLineDash(s.dash || []);
    ctx.beginPath();
    arr.forEach((v, idx) => {
      const x = pad.l + (arr.length === 1 ? pw / 2 : (pw * idx) / (arr.length - 1));
      const cl = Math.max(yMin, Math.min(yMax, v));
      const y = pad.t + ph * (1 - (cl - yMin) / Math.max(1e-6, yMax - yMin));
      if (idx === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.stroke();
  }
  ctx.setLineDash([]);
  if (xLabels) {
    ctx.fillStyle = "#8a99b3";
    ctx.font = "10px sans-serif";
    xLabels.forEach(([frac, txt]) => {
      ctx.fillText(txt, pad.l + frac * (pw - 36), h - 6);
    });
  }
}

const allPlayers = [];

function buildCard(d) {
  const dir = d.direction_id;
  const card = document.createElement("div");
  card.className = "card";

  const op = d.learned_operator;
  const sd = op.synth_deltas;
  const bd = op.bus_and_drums;

  card.innerHTML = `
    <div class="card-head">
      <div>
        <h2>${d.source_title} &nbsp;→&nbsp; <span style="color:var(--purple)">${d.target_title}</span></h2>
        <p class="sub">
          Source BPM: ${d.source_bpm} (style window ${d.style_window_src[0]}–${d.style_window_src[1]}s) ·
          Target style window: ${d.style_window_tgt[0]}–${d.style_window_tgt[1]}s (${d.target_bpm} BPM) ·
          Optimized in ${d.elapsed_s}s
        </p>
      </div>
      <div class="metrics">
        <div class="pill">Style Loss: <b>${d.metrics.initial_style_loss.toFixed(3)} → ${d.metrics.final_style_loss.toFixed(3)}</b> (-${d.metrics.style_loss_reduction_pct}%)</div>
        <div class="pill">LTAS: <b>${d.metrics.init_parts.mel_ltas} → ${d.metrics.final_parts.mel_ltas}</b></div>
        <div class="pill">Stereo: <b>${d.metrics.init_parts.mel_stereo} → ${d.metrics.final_parts.mel_stereo}</b></div>
        <div class="pill">Mod/Pump: <b>${d.metrics.init_parts.mel_mod} → ${d.metrics.final_parts.mel_mod}</b></div>
        <div class="pill">Drums: <b>${d.metrics.init_parts.drum_style} → ${d.metrics.final_parts.drum_style}</b></div>
      </div>
    </div>

    <div class="transport">
      <div class="fade-hero">
        <label>Sonic World Fade</label>
        <input type="range" class="fade-slider" min="0" max="4" step="1" value="4" />
        <div class="fade-badge">100%</div>
      </div>

      <div class="btn-group">
        <span class="btn-label">Playback</span>
        <button class="play-btn">▶ Play</button>
        <span style="width:12px"></span>
        <span class="btn-label" style="min-width:64px">Stem Mix</span>
        <button class="mode-btn mode-active" data-mode="backing">Backing + Drums</button>
        ${d.audio_files.orig_full ? '<button class="mode-btn" data-mode="full">Full + Vocals</button>' : ''}
        <button class="mode-btn" data-mode="melodic">Synths Only</button>
      </div>

      <div class="btn-group">
        <span class="btn-label">Same-Playhead</span>
        <button class="src-btn" data-key="orig">Original Source</button>
        ${d.fades.map(f => `<button class="src-btn ${f.pct === 100 ? 'active' : ''}" data-key="fade_${f.pct}">${f.pct === 0 ? '0% (Rebuilt)' : f.pct + '% → Target'}</button>`).join('')}
        <button class="ref-btn" data-key="target_ref">Target Style Ref (Loop)</button>
      </div>

      <div class="seek-row">
        <input type="range" class="seek" min="0" max="${d.duration}" step="0.05" value="0" />
        <div class="timecode">0:00.0 / ${fmt(d.duration)}</div>
      </div>
    </div>

    <div class="charts-grid">
      <div class="chart-box">
        <div class="chart-title">
          <span>Melodic 32-Band LTAS Spectrum (dB)</span>
          <div class="legend">
            <span><i class="dot" style="background:var(--blue)"></i>Source 0%</span>
            <span><i class="dot" style="background:var(--purple)"></i>Swapped 100%</span>
            <span><i class="dot" style="background:var(--amber)"></i>Target Song</span>
          </div>
        </div>
        <canvas class="c-ltas"></canvas>
      </div>
      <div class="chart-box">
        <div class="chart-title">
          <span>Melodic Stereo Width by Band (Side/Mid dB)</span>
          <div class="legend">
            <span><i class="dot" style="background:var(--blue)"></i>Source 0%</span>
            <span><i class="dot" style="background:var(--purple)"></i>Swapped 100%</span>
            <span><i class="dot" style="background:var(--amber)"></i>Target Song</span>
          </div>
        </div>
        <canvas class="c-stereo"></canvas>
      </div>
      <div class="chart-box">
        <div class="chart-title">
          <span>Modulation / Pumping Spectrum (0.7–24 Hz)</span>
          <div class="legend">
            <span><i class="dot" style="background:var(--blue)"></i>Source 0%</span>
            <span><i class="dot" style="background:var(--purple)"></i>Swapped 100%</span>
            <span><i class="dot" style="background:var(--amber)"></i>Target Song</span>
          </div>
        </div>
        <canvas class="c-mod"></canvas>
      </div>
    </div>

    <div class="knob-grid">
      <div class="knob-card">
        <h3>Learned Cross-Cutting Synth Shifts (100%)</h3>
        <div class="kv"><span>LP Cutoff Shift</span><b>${sd.lp_cutoff_oct >= 0 ? '+' : ''}${sd.lp_cutoff_oct} oct</b></div>
        <div class="kv"><span>Unison Detune / Mix / Spread</span><b>${sd.unison_detune_logit} / ${sd.unison_mix_logit} / ${sd.stereo_spread_logit}</b></div>
        <div class="kv"><span>Sidechain Depth / LP Duck</span><b>${sd.sidechain_depth_logit} / ${sd.sidechain_lp_duck_logit}</b></div>
        <div class="kv"><span>Attack / Decay / Release</span><b>${sd.attack_mult}× / ${sd.decay_mult}× / ${sd.release_mult}×</b></div>
        <div class="kv"><span>Formant / Chorus / Delay</span><b>${sd.formant_mix_logit} / ${sd.chorus_wet_logit} / ${sd.delay_wet_logit}</b></div>
        <div class="kv"><span>Reverb Wet / Decay / Damp</span><b>${sd.reverb_wet_logit} / ${sd.reverb_decay_mult}× / ${sd.reverb_damp_logit}</b></div>
        <div class="kv"><span>Osc Bias (saw/pls/sub/fm/wt)</span><b>${sd.osc_bias.saw}/${sd.osc_bias.pulse}/${sd.osc_bias.sub}/${sd.osc_bias.fm}/${sd.osc_bias.wt}</b></div>
      </div>
      <div class="knob-card">
        <h3>Learned Master &amp; Drum Era Bus (100%)</h3>
        <div class="kv"><span>Melodic 6-Band EQ (dB)</span><b>${bd.mel_eq_db.join(', ')}</b></div>
        <div class="kv"><span>Melodic Stereo Width</span><b>${bd.mel_width_mult}×</b></div>
        <div class="kv"><span>Drum 6-Band EQ (dB)</span><b>${bd.drum_eq_db.join(', ')}</b></div>
        <div class="kv"><span>Drum Transient Snap</span><b>${bd.drum_transient_db >= 0 ? '+' : ''}${bd.drum_transient_db} dB</b></div>
        <div class="kv"><span>Drum Room Reverb / Width</span><b>wet ${bd.drum_reverb_wet} (${bd.drum_reverb_decay_s}s) · ${bd.drum_width_mult}×</b></div>
        <div class="kv"><span>Tape Wow / Bus Drive</span><b>${bd.wow_cents}¢ @ ${bd.wow_rate_hz}Hz · drv ${bd.bus_drive}</b></div>
        <div class="kv"><span>Synth-to-Drum Balance</span><b>${bd.mel_to_drum_db >= 0 ? '+' : ''}${bd.mel_to_drum_db} dB</b></div>
      </div>
    </div>
  `;

  // Audio playback with exact same-playhead switching
  const audio = new Audio();
  audio.preload = "auto";
  let mode = "backing";
  let currentKey = "fade_100";
  const pctList = d.fades.map(f => f.pct);

  function resolveUrl(key, m) {
    if (key === "orig") {
      if (m === "full" && d.audio_files.orig_full) return `${dir}/${d.audio_files.orig_full}`;
      if (m === "melodic") return `${dir}/${d.audio_files.orig_melodic}`;
      return `${dir}/${d.audio_files.orig_backing}`;
    }
    if (key === "target_ref") {
      return m === "melodic" ? `${dir}/${d.audio_files.target_ref_melodic}` : `${dir}/${d.audio_files.target_ref_backing}`;
    }
    const pct = parseInt(key.split("_")[1], 10);
    const rec = d.fades.find(f => f.pct === pct) || d.fades[d.fades.length - 1];
    if (m === "full" && rec.full_file) return `${dir}/${rec.full_file}`;
    if (m === "melodic") return `${dir}/${rec.melodic_file}`;
    return `${dir}/${rec.backing_file}`;
  }

  const playBtn = card.querySelector(".play-btn");
  const seek = card.querySelector(".seek");
  const tc = card.querySelector(".timecode");
  const fadeSlider = card.querySelector(".fade-slider");
  const fadeBadge = card.querySelector(".fade-badge");
  const srcBtns = [...card.querySelectorAll(".src-btn, .ref-btn")];
  const modeBtns = [...card.querySelectorAll(".mode-btn")];

  function stopOthers() {
    for (const p of allPlayers) {
      if (p.audio !== audio && !p.audio.paused) {
        p.audio.pause();
        p.playBtn.textContent = "▶ Play";
      }
    }
  }

  function loadTrack(preserveTime) {
    const wasPlaying = !audio.paused;
    const t = preserveTime ? audio.currentTime : 0;
    const nextUrl = resolveUrl(currentKey, mode);
    audio.loop = (currentKey === "target_ref");
    audio.src = nextUrl;
    audio.onloadedmetadata = () => {
      seek.max = audio.duration || d.duration;
      if (preserveTime && t < (audio.duration || d.duration) - 0.1) {
        audio.currentTime = t;
      }
      if (wasPlaying) audio.play().catch(() => {});
    };
    audio.load();
  }

  function setKey(k) {
    const sameSpace = (currentKey !== "target_ref") && (k !== "target_ref");
    currentKey = k;
    srcBtns.forEach(b => b.classList.toggle("active", b.dataset.key === k));
    if (k.startsWith("fade_")) {
      const pct = parseInt(k.split("_")[1], 10);
      const idx = pctList.indexOf(pct);
      if (idx >= 0) fadeSlider.value = String(idx);
      fadeBadge.textContent = pct + "%";
    } else if (k === "orig") {
      fadeBadge.textContent = "ORIG";
    } else {
      fadeBadge.textContent = "TARGET";
    }
    loadTrack(sameSpace);
  }

  playBtn.onclick = () => {
    if (audio.paused) {
      stopOthers();
      if (!audio.src) loadTrack(false);
      audio.play().catch(() => {});
      playBtn.textContent = "⏸ Pause";
    } else {
      audio.pause();
      playBtn.textContent = "▶ Play";
    }
  };
  audio.onended = () => { playBtn.textContent = "▶ Play"; };
  audio.ontimeupdate = () => {
    seek.value = audio.currentTime;
    tc.textContent = `${fmt(audio.currentTime)} / ${fmt(audio.duration || d.duration)}`;
  };
  seek.oninput = () => { audio.currentTime = parseFloat(seek.value); };

  srcBtns.forEach(b => { b.onclick = () => setKey(b.dataset.key); });
  modeBtns.forEach(b => {
    b.onclick = () => {
      mode = b.dataset.mode;
      modeBtns.forEach(x => x.classList.toggle("mode-active", x === b));
      loadTrack(true);
    };
  });
  fadeSlider.oninput = () => {
    const pct = pctList[parseInt(fadeSlider.value, 10)];
    setKey(`fade_${pct}`);
  };

  allPlayers.push({ audio, playBtn });
  loadTrack(false);

  // Render acoustic comparison charts once mounted
  requestAnimationFrame(() => {
    const cLtas = card.querySelector(".c-ltas");
    const lAll = [...d.charts.mel32_ltas.source_rebuilt, ...d.charts.mel32_ltas.swapped_100, ...d.charts.mel32_ltas.target_orig];
    drawMultiLine(cLtas, [
      { values: d.charts.mel32_ltas.source_rebuilt, color: "#60a5fa", width: 2 },
      { values: d.charts.mel32_ltas.swapped_100, color: "#c084fc", width: 2.5 },
      { values: d.charts.mel32_ltas.target_orig, color: "#fbbf24", width: 2, dash: [5, 4] },
    ], Math.min(...lAll) - 2, Math.max(...lAll) + 2, [[0, "45 Hz"], [0.45, "1 kHz"], [0.92, "11 kHz"]]);

    const cSt = card.querySelector(".c-stereo");
    const sAll = [...d.charts.stereo16_db.source_rebuilt, ...d.charts.stereo16_db.swapped_100, ...d.charts.stereo16_db.target_orig];
    drawMultiLine(cSt, [
      { values: d.charts.stereo16_db.source_rebuilt, color: "#60a5fa", width: 2 },
      { values: d.charts.stereo16_db.swapped_100, color: "#c084fc", width: 2.5 },
      { values: d.charts.stereo16_db.target_orig, color: "#fbbf24", width: 2, dash: [5, 4] },
    ], Math.min(...sAll) - 2, Math.max(...sAll) + 2, [[0, "60 Hz"], [0.45, "1 kHz"], [0.92, "10 kHz"]]);

    const cMod = card.querySelector(".c-mod");
    const mAll = [...d.charts.mod_rates_mean.source_rebuilt, ...d.charts.mod_rates_mean.swapped_100, ...d.charts.mod_rates_mean.target_orig];
    drawMultiLine(cMod, [
      { values: d.charts.mod_rates_mean.source_rebuilt, color: "#60a5fa", width: 2 },
      { values: d.charts.mod_rates_mean.swapped_100, color: "#c084fc", width: 2.5 },
      { values: d.charts.mod_rates_mean.target_orig, color: "#fbbf24", width: 2, dash: [5, 4] },
    ], Math.max(0, Math.min(...mAll) - 0.05), Math.max(...mAll) + 0.08, [[0, "Sway"], [0.25, "1/4 Pump"], [0.55, "1/8"], [0.88, "Snap/Dry"]]);
  });

  return card;
}

const root = document.getElementById("cards");
DATA.forEach(d => root.appendChild(buildCard(d)));
</script>
</body>
</html>
"""


def build_review_page(results: list[dict], out_root: Path = SWAP_OUT_ROOT) -> Path:
    out_root.mkdir(parents=True, exist_ok=True)
    html = HTML_TEMPLATE.replace("__DATA_JSON__", json.dumps(results))
    idx = out_root / "index.html"
    idx.write_text(html)
    (out_root / "summary.json").write_text(json.dumps(results, indent=2))
    return idx


def main() -> None:
    n_threads = int(os.environ.get("SYNTH_THREADS", "8"))
    torch.set_num_threads(n_threads)
    SWAP_OUT_ROOT.mkdir(parents=True, exist_ok=True)

    # Pure vocal-less iconic groove windows for each song:
    # - Sweet Dreams intro (0-32s): 8.0-27.5s = full iconic 1983 synth riff + choir pad + dry drums
    # - We Found Love build-drop (48-84s): 18.0-34.5s = pure vocal-less Calvin Harris festival drop!
    sd = load_song_bundle("sweet-dreams-intro", style_window=(8.0, 27.5))
    wfl = load_song_bundle("we-found-love-build-drop", style_window=(18.0, 34.5))

    steps = int(os.environ.get("SWAP_STEPS", "110"))
    results = [
        optimize_style_direction(
            sd, wfl, steps=steps, lr=0.06,
            out_dir=SWAP_OUT_ROOT / "sweet-dreams-to-we-found-love",
        ),
        optimize_style_direction(
            wfl, sd, steps=steps, lr=0.06,
            out_dir=SWAP_OUT_ROOT / "we-found-love-to-sweet-dreams",
        ),
    ]
    idx = build_review_page(results, SWAP_OUT_ROOT)
    print(f"\nBuilt bidirectional style-swap review page -> {idx}", flush=True)


if __name__ == "__main__":
    main()
