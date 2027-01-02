"""v3.5 Perceptual Mel-Band + Multi-Res Stereo STFT + Clean-Note Confidence + Cauchy Robust Loss,
plus 4-Bucket Residual & Stereo-Width Diagnostics and v1-Comparable Evaluator.

Key perceptual upgrades solving the v3 "L1 Blurry Average" & "Dirty-Frame Mud" traps:
  1. Dominant 64-band differentiable Mel-spectrogram loss (averages narrowband frequency-beating
     variance so wide detuned supersaws, BBD chorus, and lush reverb tails are REWARDED, not crushed!).
  2. Explicit Mid/Side stereo width supervision + raised Side gate floor (0.35) so stereo patches
     preserve authentic commercial-record stereo width instead of collapsing to mono.
  3. Concave Cauchy-like robust log penalty `sigma * log(1 + |e| / sigma)`: steep gradient near
     zero error (strongly rewarding exact matches on clean, well-timed notes) and flat gradient
     on large unexplainable outliers (vocal/drum bleed, risers, missing MIDI notes).
  4. Per-frame Clean-Note Harmonic-Purity & Attack-Window Confidence map `compute_clean_note_weights`:
     boosts clean MIDI-aligned frames and `0-42 ms` note attacks while downweighting dirty/bleed frames.
  5. Preserves `LegacyV1STFTLoss` untouched for exact apples-to-apples v1/v2/v3 comparison.
"""
from __future__ import annotations

import math
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F


def _hz_to_mel(hz: np.ndarray) -> np.ndarray:
    return 2595.0 * np.log10(1.0 + hz / 700.0)


def _mel_to_hz(mel: np.ndarray) -> np.ndarray:
    return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)


def build_mel_filterbank(
    n_fft: int,
    sr: int,
    n_mels: int = 64,
    fmin: float = 40.0,
    fmax: float | None = None,
) -> torch.Tensor:
    """Triangular Mel filterbank [n_mels, n_fft//2 + 1] normalized per band."""
    if fmax is None:
        fmax = min(11500.0, 0.48 * sr)
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / float(sr))
    m_pts = np.linspace(_hz_to_mel(np.array([fmin]))[0], _hz_to_mel(np.array([fmax]))[0], n_mels + 2)
    hz_pts = _mel_to_hz(m_pts)

    fb = np.zeros((n_mels, len(freqs)), dtype=np.float32)
    for m in range(n_mels):
        f_l, f_c, f_r = hz_pts[m], hz_pts[m + 1], hz_pts[m + 2]
        up = (freqs - f_l) / max(1e-6, f_c - f_l)
        dn = (f_r - freqs) / max(1e-6, f_r - f_c)
        tri = np.maximum(0.0, np.minimum(up, dn))
        # Ensure narrow low-freq bands always catch at least their nearest FFT bin
        if tri.sum() < 1e-6:
            nearest = int(np.argmin(np.abs(freqs - f_c)))
            tri[nearest] = 1.0
        fb[m] = tri / (tri.sum() + 1e-8)
    return torch.from_numpy(fb)


@torch.no_grad()
def compute_clean_note_weights(
    target_2t: torch.Tensor,
    notes_by_track: dict[str, list],
    sr: int = 24000,
    attack_boost: float = 1.75,
    dirty_floor: float = 0.25,
    nomidi_floor: float = 0.22,
) -> torch.Tensor:
    """Compute per-sample apples-to-apples Clean-Note Confidence weight [T].

    For each STFT frame:
      - Computes `harm_frac`: fraction of target power sitting within +/-3.5% of H1..H12 of active MIDI notes.
      - Clean MIDI-aligned frames (`harm_frac >= 0.58`) get weight 1.0; dirty/bleed frames ramp down to `dirty_floor`.
      - Gaps with no active MIDI note ramp down to `nomidi_floor` (low in Stage 1a dry core, relaxed in Stage 1b/P2).
      - Clean note attacks (`0..42 ms` post-onset) receive a smooth boost up to `attack_boost`.
    """
    T = target_2t.shape[-1]
    mono = (0.5 * (target_2t[0] + target_2t[1])).detach().cpu().numpy()
    n_fft, hop = 1024, 256
    n_frames = max(1, (T - 1) // hop + 1)
    pad = n_fft // 2
    padded = np.pad(mono, (pad, pad + n_fft))
    win = np.hanning(n_fft).astype(np.float32)
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / float(sr))
    df = sr / float(n_fft)
    F_bins = len(freqs)

    # Active MIDI harmonic comb & onset attack mask at frame rate
    midi_active = np.zeros(n_frames, dtype=bool)
    attack_mask = np.zeros(n_frames, dtype=np.float32)
    comb_mask = np.zeros((F_bins, n_frames), dtype=bool)

    for nlist in notes_by_track.values():
        for n in nlist:
            if hasattr(n, "start"):
                t0, dur, pitch = float(n.start), max(0.03, float(n.end - n.start)), int(n.pitch)
            else:
                t0, dur, pitch = float(n[0]), float(n[1]), int(n[2])
            f0_i = max(0, int(round((t0 - 0.01) * sr / hop)))
            f1_i = min(n_frames, int(round((t0 + dur + 0.04) * sr / hop)) + 1)
            fa_i = min(n_frames, int(round((t0 + 0.042) * sr / hop)) + 1)
            if f1_i <= f0_i:
                continue
            midi_active[f0_i:f1_i] = True
            if fa_i > f0_i:
                attack_mask[f0_i:fa_i] = 1.0
            f0 = 440.0 * (2.0 ** ((pitch - 69) / 12.0))
            for k in range(1, 14):
                fk = k * f0
                if fk > sr * 0.46:
                    break
                bw = max(1.6 * df, 0.036 * fk)
                b0 = max(0, int((fk - bw) / df))
                b1 = min(F_bins, int((fk + bw) / df) + 1)
                comb_mask[b0:b1, f0_i:f1_i] = True

    idx = np.arange(n_frames)[:, None] * hop + np.arange(n_fft)[None, :]
    frames = padded[idx] * win[None, :]
    P = (np.abs(np.fft.rfft(frames, axis=1)) ** 2).T  # [F, M]
    tot_p = P.sum(axis=0) + 1e-12
    harm_p = (P * comb_mask).sum(axis=0)
    harm_frac = harm_p / tot_p  # [M]

    # Smooth map harm_frac in [0.22..0.60] -> [dirty_floor..1.0]
    clean_ramp = np.clip((harm_frac - 0.22) / 0.38, 0.0, 1.0)
    w_frame = np.where(
        midi_active,
        dirty_floor + (1.0 - dirty_floor) * clean_ramp,
        nomidi_floor,
    ).astype(np.float32)

    # Boost attack windows ONLY where the frame is reasonably MIDI-aligned (clean_ramp > 0.4)
    w_frame = w_frame * (1.0 + (attack_boost - 1.0) * attack_mask * np.clip((clean_ramp - 0.35) / 0.45, 0.0, 1.0))

    # Normalize mean to 1.0 so loss scale stays directly comparable
    w_frame = w_frame / (float(w_frame.mean()) + 1e-6)
    w_t = F.interpolate(
        torch.from_numpy(w_frame).view(1, 1, -1), size=T, mode="linear", align_corners=False
    ).view(T)
    return w_t.to(target_2t.device)


class LegacyV1STFTLoss(nn.Module):
    """Exact v1/v2 unnormalized STFT loss kept strictly for apples-to-apples metric reporting."""

    def __init__(self, fft_sizes: tuple[int, ...] = (256, 512, 1024, 2048), eps: float = 1e-5, mid_side_weight: float = 0.35):
        super().__init__()
        self.fft_sizes = fft_sizes
        self.eps = eps
        self.mid_side_weight = mid_side_weight
        for n_fft in fft_sizes:
            self.register_buffer(f"win_{n_fft}", torch.hann_window(n_fft))

    def _stft_mag(self, x: torch.Tensor, n_fft: int) -> torch.Tensor:
        spec = torch.stft(
            x, n_fft=n_fft, hop_length=n_fft // 4, win_length=n_fft,
            window=getattr(self, f"win_{n_fft}"), center=True, return_complex=True,
        )
        return torch.sqrt(spec.real * spec.real + spec.imag * spec.imag + self.eps * self.eps)

    @torch.no_grad()
    def forward(
        self,
        pred: torch.Tensor,
        target: torch.Tensor,
        time_weights: torch.Tensor | None = None,
    ) -> torch.Tensor:
        p_ch = torch.stack([pred[0], pred[1], 0.5 * (pred[0] + pred[1]), 0.5 * (pred[0] - pred[1])], dim=0)
        t_ch = torch.stack([target[0], target[1], 0.5 * (target[0] + target[1]), 0.5 * (target[0] - target[1])], dim=0)
        ch_w = pred.new_tensor([0.5, 0.5, self.mid_side_weight, self.mid_side_weight]).view(4, 1, 1)
        total = pred.new_tensor(0.0)
        for n_fft in self.fft_sizes:
            mp = self._stft_mag(p_ch, n_fft)
            mt = self._stft_mag(t_ch, n_fft)
            if time_weights is not None:
                w_f = F.interpolate(time_weights.view(1, 1, -1), size=mp.shape[-1], mode="linear", align_corners=False).view(1, 1, -1)
                w = ch_w * w_f
            else:
                w = ch_w
            w_full = w.expand_as(mp)
            lin = (w_full * (mp - mt).abs()).sum() / ((w_full * mt).sum() + 1e-6)
            log = (w_full * (torch.log(mp + 1e-3) - torch.log(mt + 1e-3)).abs()).sum() / (w_full.sum() + 1e-8)
            total = total + (lin + 0.65 * log)
        return total / len(self.fft_sizes)


class WeightedMultiResSTFTLoss(nn.Module):
    """v3.5 Perceptual Loss: Dominant 64-Band Mel-Spectrogram + Stereo Width + Cauchy Robust
    Multi-Res STFT + 2D TF Vocal Mask + Fast 5 ms 3-Band Time-Domain RMS Envelope L1."""

    def __init__(
        self,
        sr: int = 24000,
        fft_sizes: tuple[int, ...] = (256, 512, 1024, 2048),
        eps: float = 1e-5,
        mid_side_weight: float = 0.42,
        log_freq_f0: float = 350.0,
        env_weight: float = 0.28,
        env_hop_ms: float = 5.0,
        n_mels: int = 64,
        mel_blend: float = 0.68,
        robust_sigma: float = 0.70,
        stereo_ratio_weight: float = 0.50,
    ):
        super().__init__()
        self.sr = int(sr)
        self.fft_sizes = fft_sizes
        self.eps = eps
        self.mid_side_weight = mid_side_weight
        self.env_weight = float(env_weight)
        self.env_hop = max(16, int(round(self.sr * env_hop_ms / 1000.0)))
        self.env_win = self.env_hop * 2
        self.n_mels = int(n_mels)
        self.mel_blend = float(mel_blend)
        self.robust_sigma = float(robust_sigma)
        self.stereo_ratio_weight = float(stereo_ratio_weight)

        for n_fft in fft_sizes:
            self.register_buffer(f"win_{n_fft}", torch.hann_window(n_fft))
            freqs = torch.fft.rfftfreq(n_fft, d=1.0 / float(self.sr))
            fw = 1.0 / (freqs + float(log_freq_f0))
            fw = fw / (fw.mean() + 1e-8)
            self.register_buffer(f"fw_{n_fft}", fw.view(1, -1, 1))
            if n_fft >= 512:
                self.register_buffer(f"mel_{n_fft}", build_mel_filterbank(n_fft, self.sr, n_mels=self.n_mels))

    def _stft_mag(self, x: torch.Tensor, n_fft: int) -> torch.Tensor:
        hop = n_fft // 4
        win = getattr(self, f"win_{n_fft}")
        spec = torch.stft(
            x, n_fft=n_fft, hop_length=hop, win_length=n_fft,
            window=win, center=True, normalized=True, return_complex=True,
        )
        return torch.sqrt(spec.real * spec.real + spec.imag * spec.imag + self.eps * self.eps)

    def _robust_abs(self, diff: torch.Tensor) -> torch.Tensor:
        """Smooth concave Cauchy-like penalty: steep near 0 (rewards exact clean fits!), gentle on outliers."""
        a = diff.abs()
        if self.robust_sigma <= 0.0:
            return a
        s = self.robust_sigma
        return s * torch.log1p(a / s)

    def _subband_rms_loss(
        self,
        pred: torch.Tensor,
        target: torch.Tensor,
        time_weights: torch.Tensor | None = None,
        vocal_audio: torch.Tensor | None = None,
        vocal_mask_alpha: float = 0.0,
    ) -> torch.Tensor:
        """Fast 5ms 3-band (Low 30-250 Hz, Mid 250-2500 Hz, High >2500 Hz) RMS envelope L1 loss."""
        T = pred.shape[-1]
        if T < self.env_win * 2:
            return pred.new_tensor(0.0)
        p_m = 0.5 * (pred[0] + pred[1])
        t_m = 0.5 * (target[0] + target[1])
        n_fft = 1 << (T - 1).bit_length()
        P = torch.fft.rfft(p_m, n=n_fft)
        Q = torch.fft.rfft(t_m, n=n_fft)
        freqs = torch.fft.rfftfreq(n_fft, d=1.0 / float(self.sr), device=pred.device)

        V_spec = None
        if vocal_audio is not None and vocal_mask_alpha > 0.0:
            v_m = 0.5 * (vocal_audio[0] + vocal_audio[1])
            V_spec = torch.fft.rfft(v_m, n=n_fft)

        total_env = pred.new_tensor(0.0)
        bands = (
            (30.0, 250.0, 0.40),
            (250.0, 2500.0, 0.34),
            (2500.0, min(11500.0, 0.48 * self.sr), 0.26),
        )
        for lo, hi, bw in bands:
            m = torch.sigmoid((freqs - lo) / max(15.0, 0.15 * lo)) * torch.sigmoid((hi - freqs) / max(40.0, 0.12 * hi))
            pb = torch.fft.irfft(P * m, n=n_fft)[:T]
            tb = torch.fft.irfft(Q * m, n=n_fft)[:T]
            ep = torch.sqrt(F.avg_pool1d((pb * pb).view(1, 1, -1), self.env_win, stride=self.env_hop) + 1e-8).view(-1)
            et = torch.sqrt(F.avg_pool1d((tb * tb).view(1, 1, -1), self.env_win, stride=self.env_hop) + 1e-8).view(-1)

            w_base = torch.ones_like(et)
            if time_weights is not None:
                wt = F.interpolate(time_weights.view(1, 1, -1), size=et.shape[0], mode="linear", align_corners=False).view(-1)
                w_base = w_base * wt
            w = w_base
            if V_spec is not None:
                with torch.no_grad():
                    vb = torch.fft.irfft(V_spec * m, n=n_fft)[:T]
                    ev = torch.sqrt(F.avg_pool1d((vb * vb).view(1, 1, -1), self.env_win, stride=self.env_hop) + 1e-8).view(-1)
                    w = w_base / (1.0 + vocal_mask_alpha * (ev * ev) / (et * et + 1e-6))

            band_l1 = (w * (ep - et).abs()).sum() / ((w_base * et).sum() + 1e-5)
            total_env = total_env + bw * band_l1
        return total_env

    def forward(
        self,
        pred: torch.Tensor,
        target: torch.Tensor,
        time_weights: torch.Tensor | None = None,
        vocal_audio: torch.Tensor | None = None,
        vocal_mask_alpha: float = 2.0,
        include_env: bool = True,
    ) -> torch.Tensor:
        """pred, target: [2, T]; time_weights: [T] >= 0; vocal_audio: optional [2, T]."""
        pred_mid = 0.5 * (pred[0] + pred[1])
        pred_side = 0.5 * (pred[0] - pred[1])
        targ_mid = 0.5 * (target[0] + target[1])
        targ_side = 0.5 * (target[0] - target[1])

        p_ch = torch.stack([pred[0], pred[1], pred_mid, pred_side], dim=0)
        t_ch = torch.stack([target[0], target[1], targ_mid, targ_side], dim=0)
        # Keep narrowband STFT Side weight gentle (0.15) so random detune/chorus phase beating
        # does NOT collapse stereo width; full Side supervision lives in the 64-band Mel + Width terms!
        ch_w_stft = pred.new_tensor([0.45, 0.45, self.mid_side_weight, 0.15]).view(4, 1, 1)
        ch_w_mel = pred.new_tensor([0.45, 0.45, self.mid_side_weight, self.mid_side_weight * 1.25]).view(4, 1, 1)

        v_ch = None
        if vocal_audio is not None and vocal_mask_alpha > 0.0:
            v_mid = 0.5 * (vocal_audio[0] + vocal_audio[1])
            v_side = 0.5 * (vocal_audio[0] - vocal_audio[1])
            v_ch = torch.stack([vocal_audio[0], vocal_audio[1], v_mid, v_side], dim=0)

        stft_acc = pred.new_tensor(0.0)
        mel_acc = pred.new_tensor(0.0)
        n_mel_scales = 0
        width_acc = pred.new_tensor(0.0)

        for n_fft in self.fft_sizes:
            mp = self._stft_mag(p_ch, n_fft)
            mt = self._stft_mag(t_ch, n_fft)
            fw = getattr(self, f"fw_{n_fft}")  # [1, F, 1]
            n_frames = mp.shape[-1]

            if time_weights is not None:
                w_f = F.interpolate(
                    time_weights.view(1, 1, -1), size=n_frames, mode="linear", align_corners=False
                ).view(1, 1, n_frames)
            else:
                w_f = None

            mv = None
            if v_ch is not None:
                with torch.no_grad():
                    mv = self._stft_mag(v_ch, n_fft)

            # --- Fine narrowband STFT term ---
            w = ch_w_stft * fw * w_f if w_f is not None else ch_w_stft * fw
            with torch.no_grad():
                side_ratio = torch.clamp(mt[3:4] / (mt[2:3] + mt[3:4] + 1e-4), min=0.35, max=1.0)
                side_gate = torch.cat([torch.ones_like(mt[:3]), side_ratio], dim=0)
            w_full = w * side_gate
            if mv is not None:
                with torch.no_grad():
                    tf_mask = 1.0 / (1.0 + vocal_mask_alpha * (mv * mv) / (mt * mt + 1e-6))
                w_full = w_full * tf_mask

            w_sum = w_full.sum() + 1e-8
            lin_diff = (w_full * (mp - mt).abs()).sum() / ((w_full * mt).sum() + 1e-6)
            log_diff = (w_full * self._robust_abs(torch.log(mp + 2e-3) - torch.log(mt + 2e-3))).sum() / w_sum
            stft_acc = stft_acc + (lin_diff + 0.60 * log_diff)

            # --- Dominant 64-band Mel-spectrogram + Stereo Width Ratio term ---
            if hasattr(self, f"mel_{n_fft}"):
                mel_fb = getattr(self, f"mel_{n_fft}")  # [M_mel, F]
                # Power projection into Mel bands -> averages out narrowband unison/reverb beating!
                mel_p = torch.sqrt(torch.einsum("mf,cft->cmt", mel_fb, mp * mp) + 1e-10)
                mel_t = torch.sqrt(torch.einsum("mf,cft->cmt", mel_fb, mt * mt) + 1e-10)

                wm = ch_w_mel * w_f if w_f is not None else ch_w_mel.expand(4, self.n_mels, n_frames)
                if w_f is not None:
                    wm = wm.expand(4, self.n_mels, n_frames)
                with torch.no_grad():
                    m_side_r = torch.clamp(mel_t[3:4] / (mel_t[2:3] + mel_t[3:4] + 1e-4), min=0.35, max=1.0)
                    m_sgate = torch.cat([torch.ones_like(mel_t[:3]), m_side_r], dim=0)
                wm = wm * m_sgate
                if mv is not None:
                    with torch.no_grad():
                        mel_v = torch.sqrt(torch.einsum("mf,cft->cmt", mel_fb, mv * mv) + 1e-10)
                        m_vmask = 1.0 / (1.0 + vocal_mask_alpha * (mel_v * mel_v) / (mel_t * mel_t + 1e-6))
                    wm = wm * m_vmask

                wm_sum = wm.sum() + 1e-8
                m_lin = (wm * (mel_p - mel_t).abs()).sum() / ((wm * mel_t).sum() + 1e-6)
                m_log = (wm * self._robust_abs(torch.log(mel_p + 2e-3) - torch.log(mel_t + 2e-3))).sum() / wm_sum
                mel_acc = mel_acc + (m_lin + 0.65 * m_log)

                # Explicit per-Mel-band Stereo Width (Side / (Mid + Side)) match weighted by target energy
                if self.stereo_ratio_weight > 0.0:
                    wp_ratio = mel_p[3] / (mel_p[2] + mel_p[3] + 2e-3)
                    wt_ratio = mel_t[3] / (mel_t[2] + mel_t[3] + 2e-3)
                    e_w = mel_t[2] * (w_f.view(1, n_frames) if w_f is not None else 1.0)
                    width_acc = width_acc + (e_w * (wp_ratio - wt_ratio).abs()).sum() / (e_w.sum() + 1e-6)

                n_mel_scales += 1

        stft_loss = stft_acc / len(self.fft_sizes)
        if n_mel_scales > 0:
            mel_loss = mel_acc / n_mel_scales
            width_loss = width_acc / n_mel_scales
            # Global Side/Mid RMS width ratio match (directly prevents narrow stereo collapse!)
            if self.stereo_ratio_weight > 0.0:
                tw_g = time_weights if time_weights is not None else torch.ones_like(pred_mid)
                tw_sum = tw_g.sum() + 1e-6
                pm_rms = torch.sqrt((tw_g * pred_mid * pred_mid).sum() / tw_sum + 1e-8)
                ps_rms = torch.sqrt((tw_g * pred_side * pred_side).sum() / tw_sum + 1e-8)
                tm_rms = torch.sqrt((tw_g * targ_mid * targ_mid).sum() / tw_sum + 1e-8)
                ts_rms = torch.sqrt((tw_g * targ_side * targ_side).sum() / tw_sum + 1e-8)
                glob_w_err = (ps_rms / (pm_rms + 1e-4) - ts_rms / (tm_rms + 1e-4)).abs()
                width_loss = width_loss + 0.65 * glob_w_err
            spec_loss = (
                self.mel_blend * mel_loss
                + (1.0 - self.mel_blend) * stft_loss
                + self.stereo_ratio_weight * width_loss
            )
        else:
            spec_loss = stft_loss

        if include_env and self.env_weight > 0.0:
            env_loss = self._subband_rms_loss(
                pred, target, time_weights=time_weights,
                vocal_audio=vocal_audio, vocal_mask_alpha=vocal_mask_alpha if v_ch is not None else 0.0,
            )
            return spec_loss + self.env_weight * env_loss
        return spec_loss


@torch.no_grad()
def compute_residual_diagnostics(
    pred_2t: torch.Tensor,
    target_2t: torch.Tensor,
    notes_by_track: dict[str, list],
    sr: int = 24000,
    vocal_2t: torch.Tensor | None = None,
) -> dict:
    """4-bucket residual breakdown (§6 C1) + Stereo Side/Mid Width comparison."""
    T = min(pred_2t.shape[-1], target_2t.shape[-1])
    p = pred_2t[:, :T].cpu()
    t = target_2t[:, :T].cpu()
    n_fft, hop = 1024, 256
    win = torch.hann_window(n_fft)

    def _mag(x: torch.Tensor) -> np.ndarray:
        sp = torch.stft(x, n_fft=n_fft, hop_length=hop, win_length=n_fft, window=win,
                        center=True, normalized=True, return_complex=True)
        return torch.sqrt(sp.real * sp.real + sp.imag * sp.imag + 1e-10).mean(dim=0).numpy()

    mt = _mag(t)
    mp = _mag(p)
    F_bins, n_frames = mt.shape
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sr)
    df = sr / float(n_fft)

    if vocal_2t is not None:
        mv = _mag(vocal_2t[:, :T].cpu())
        v_rms = np.sqrt((mv * mv).mean(axis=0))
        v_thr = max(0.015 * float(np.max(v_rms)), 1e-4)
        vl_mask = v_rms < v_thr
    else:
        vl_mask = np.ones(n_frames, dtype=bool)
    vx_mask = ~vl_mask

    midi_active_f = np.zeros(n_frames, dtype=bool)
    comb_mask = np.zeros((F_bins, n_frames), dtype=bool)
    for nlist in notes_by_track.values():
        for n in nlist:
            if hasattr(n, "start"):
                t0, dur, pitch = float(n.start), max(0.03, float(n.end - n.start)), int(n.pitch)
            else:
                t0, dur, pitch = float(n[0]), float(n[1]), int(n[2])
            f0_f = max(0, int((t0 - 0.02) * sr / hop))
            f1_f = min(n_frames, int((t0 + dur + 0.45) * sr / hop))
            if f1_f <= f0_f:
                continue
            midi_active_f[f0_f:f1_f] = True
            f0 = 440.0 * (2.0 ** ((pitch - 69) / 12.0))
            for k in range(1, 25):
                fk = k * f0
                if fk > sr * 0.48:
                    break
                bw = max(1.5 * df, 0.03 * fk)
                b_lo = max(0, int((fk - bw) / df))
                b_hi = min(F_bins, int((fk + bw) / df) + 1)
                comb_mask[b_lo:b_hi, f0_f:f1_f] = True

    err = np.abs(mt - mp)
    tot_err = float(err.sum()) + 1e-9

    m_nonmidi = np.broadcast_to((~midi_active_f)[None, :], mt.shape)
    m_oncomb = midi_active_f[None, :] & comb_mask
    m_offcomb = midi_active_f[None, :] & (~comb_mask)

    f_low = freqs < 250.0
    f_mid = (freqs >= 250.0) & (freqs < 2500.0)
    f_hi = freqs >= 2500.0
    m_oncomb_lm = m_oncomb & (f_low | f_mid)[:, None]

    # Stereo Side/Mid width ratio
    t_mid = (0.5 * (t[0] + t[1])).numpy()
    t_side = (0.5 * (t[0] - t[1])).numpy()
    p_mid = (0.5 * (p[0] + p[1])).numpy()
    p_side = (0.5 * (p[0] - p[1])).numpy()
    orig_sm = float(np.sqrt(np.mean(t_side ** 2)) / (np.sqrt(np.mean(t_mid ** 2)) + 1e-9))
    reb_sm = float(np.sqrt(np.mean(p_side ** 2)) / (np.sqrt(np.mean(p_mid ** 2)) + 1e-9))

    # Fast 5 ms 3-band RMS envelope L1
    n_fft_env = 1 << (T - 1).bit_length()
    P_env = np.fft.rfft(p_mid, n=n_fft_env)
    T_env = np.fft.rfft(t_mid, n=n_fft_env)
    f_env = np.fft.rfftfreq(n_fft_env, d=1.0 / sr)
    hop_e = max(1, int(round(sr * 0.005)))
    win_e = hop_e * 2
    env_l1 = {}
    for bname, lo, hi in (("low", 30.0, 250.0), ("mid", 250.0, 2500.0), ("high", 2500.0, 11500.0)):
        bm = (f_env >= lo) & (f_env < hi)
        xb_p = np.fft.irfft(P_env * bm, n=n_fft_env)[:T]
        xb_t = np.fft.irfft(T_env * bm, n=n_fft_env)[:T]
        n_fe = max(1, (T - win_e) // hop_e + 1)
        cs_p = np.concatenate([[0.0], np.cumsum(xb_p * xb_p)])
        cs_t = np.concatenate([[0.0], np.cumsum(xb_t * xb_t)])
        rp = np.sqrt(np.maximum(0.0, (cs_p[win_e::hop_e][:n_fe] - cs_p[:-win_e:hop_e][:n_fe]) / win_e))
        rt = np.sqrt(np.maximum(0.0, (cs_t[win_e::hop_e][:n_fe] - cs_t[:-win_e:hop_e][:n_fe]) / win_e))
        env_l1[bname] = round(float(np.abs(rp - rt).sum() / (rt.sum() + 1e-9)), 4)

    return {
        "vocalless_frame_pct": round(float(vl_mask.mean() * 100.0), 1),
        "non_midi_err_share_pct": round(float(err[m_nonmidi].sum() / tot_err * 100.0), 1),
        "off_comb_err_share_pct": round(float(err[m_offcomb].sum() / tot_err * 100.0), 1),
        "on_comb_err_share_pct": round(float(err[m_oncomb].sum() / tot_err * 100.0), 1),
        "on_comb_sc": round(float(err[m_oncomb].sum() / (mt[m_oncomb].sum() + 1e-9)), 4),
        "on_comb_lowmid_sc": round(float(err[m_oncomb_lm].sum() / (mt[m_oncomb_lm].sum() + 1e-9)), 4),
        "off_comb_sc": round(float(err[m_offcomb].sum() / (mt[m_offcomb].sum() + 1e-9)), 4),
        "vocalless_sc": round(float(err[:, vl_mask].sum() / (mt[:, vl_mask].sum() + 1e-9)), 4) if vl_mask.any() else None,
        "vocal_sc": round(float(err[:, vx_mask].sum() / (mt[:, vx_mask].sum() + 1e-9)), 4) if vx_mask.any() else None,
        "stereo_side_mid_orig": round(orig_sm, 3),
        "stereo_side_mid_rebuilt": round(reb_sm, 3),
        "band_sc": {
            "low": round(float(err[f_low].sum() / (mt[f_low].sum() + 1e-9)), 4),
            "mid": round(float(err[f_mid].sum() / (mt[f_mid].sum() + 1e-9)), 4),
            "high": round(float(err[f_hi].sum() / (mt[f_hi].sum() + 1e-9)), 4),
        },
        "env_5ms_l1": env_l1,
    }
