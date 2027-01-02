"""Option A Perceptual Loss: Dominant 64-Band Mel-Spectrogram + Explicit Mid/Side Stereo Width
+ Dedicated 0-40 ms Attack-Window Loss + 5 ms Subband RMS Envelope + Cauchy Robust STFT
+ 2D TF Vocal-Bleed Mask + Apples-to-Apples Legacy v1 Evaluator & Residual Diagnostics.
"""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

_V3_DIR = str(Path(__file__).resolve().parent.parent / "synth-match-v3")
if _V3_DIR not in sys.path:
    sys.path.append(_V3_DIR)

# Re-export verified v3 helpers directly (read-only) for exact apples-to-apples comparisons!
from loss import (  # noqa: E402, F401
    LegacyV1STFTLoss,
    build_mel_filterbank,
    compute_clean_note_weights,
    compute_residual_diagnostics,
)


@torch.no_grad()
def build_attack_window_mask(
    notes_by_track: dict[str, list],
    n_samples: int,
    sr: int,
    attack_ms: float = 40.0,
    device: torch.device | str = "cpu",
) -> torch.Tensor:
    """Binary-smooth per-sample mask [T] highlighting 0..40 ms post-onset attack windows."""
    mask = np.zeros(n_samples, dtype=np.float32)
    win_s = max(1, int(round(attack_ms * 1e-3 * sr)))
    fade_s = max(1, int(round(0.008 * sr)))
    for nlist in notes_by_track.values():
        for n in nlist:
            t0 = float(n.start) if hasattr(n, "start") else float(n[0])
            s0 = max(0, int(round(t0 * sr)))
            s1 = min(n_samples, s0 + win_s)
            if s1 <= s0:
                continue
            mask[s0:s1] = 1.0
            f_end = min(n_samples, s1 + fade_s)
            if f_end > s1:
                ramp = np.linspace(1.0, 0.0, f_end - s1, dtype=np.float32)
                mask[s1:f_end] = np.maximum(mask[s1:f_end], ramp)
    return torch.from_numpy(mask).to(device)


class PerceptualWavetableLoss(nn.Module):
    """Perceptual Mel + Mid/Side Stereo Width + 0-40ms Attack-Window + 5ms RMS + Cauchy Robust STFT."""

    def __init__(
        self,
        sr: int = 24000,
        fft_sizes: tuple[int, ...] = (256, 512, 1024, 2048),
        eps: float = 1e-5,
        mid_side_weight: float = 0.48,
        log_freq_f0: float = 350.0,
        env_weight: float = 0.28,
        env_hop_ms: float = 5.0,
        n_mels: int = 64,
        mel_blend: float = 0.70,
        robust_sigma: float = 0.75,
        stereo_ratio_weight: float = 0.28,
        attack_weight: float = 0.22,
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
        self.attack_weight = float(attack_weight)

        for n_fft in fft_sizes:
            self.register_buffer(f"win_{n_fft}", torch.hann_window(n_fft))
            freqs = torch.fft.rfftfreq(n_fft, d=1.0 / float(self.sr))
            fw = 1.0 / (freqs + float(log_freq_f0))
            fw = fw / (fw.mean() + 1e-8)
            self.register_buffer(f"fw_{n_fft}", fw.view(1, -1, 1))
            if n_fft >= 256:
                n_m = 40 if n_fft == 256 else self.n_mels
                self.register_buffer(f"mel_{n_fft}", build_mel_filterbank(n_fft, self.sr, n_mels=n_m))

    def _stft_mag(self, x: torch.Tensor, n_fft: int) -> torch.Tensor:
        hop = n_fft // 4
        win = getattr(self, f"win_{n_fft}")
        spec = torch.stft(
            x, n_fft=n_fft, hop_length=hop, win_length=n_fft,
            window=win, center=True, normalized=True, return_complex=True,
        )
        return torch.sqrt(spec.real * spec.real + spec.imag * spec.imag + self.eps * self.eps)

    def _robust_abs(self, diff: torch.Tensor) -> torch.Tensor:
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
            (30.0, 250.0, 0.36),
            (250.0, 2500.0, 0.34),
            (2500.0, min(11500.0, 0.48 * self.sr), 0.30),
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
        attack_mask: torch.Tensor | None = None,
        vocal_audio: torch.Tensor | None = None,
        vocal_mask_alpha: float = 2.0,
        include_env: bool = True,
    ) -> torch.Tensor:
        """pred, target: [2, T]; time_weights: [T]; attack_mask: optional [T] (0-40 ms post-onset)."""
        pred_mid = 0.5 * (pred[0] + pred[1])
        pred_side = 0.5 * (pred[0] - pred[1])
        targ_mid = 0.5 * (target[0] + target[1])
        targ_side = 0.5 * (target[0] - target[1])

        p_ch = torch.stack([pred[0], pred[1], pred_mid, pred_side], dim=0)
        t_ch = torch.stack([target[0], target[1], targ_mid, targ_side], dim=0)
        ch_w = pred.new_tensor([0.42, 0.42, self.mid_side_weight, self.mid_side_weight * 1.25]).view(4, 1, 1)

        v_ch = None
        if vocal_audio is not None and vocal_mask_alpha > 0.0:
            v_mid = 0.5 * (vocal_audio[0] + vocal_audio[1])
            v_side = 0.5 * (vocal_audio[0] - vocal_audio[1])
            v_ch = torch.stack([vocal_audio[0], vocal_audio[1], v_mid, v_side], dim=0)

        stft_acc = pred.new_tensor(0.0)
        mel_acc = pred.new_tensor(0.0)
        width_acc = pred.new_tensor(0.0)
        attack_acc = pred.new_tensor(0.0)
        n_mel_scales = 0
        n_atk_scales = 0

        for n_fft in self.fft_sizes:
            mp = self._stft_mag(p_ch, n_fft)
            mt = self._stft_mag(t_ch, n_fft)
            fw = getattr(self, f"fw_{n_fft}")
            n_frames = mp.shape[-1]

            w_f = (
                F.interpolate(time_weights.view(1, 1, -1), size=n_frames, mode="linear", align_corners=False).view(1, 1, n_frames)
                if time_weights is not None
                else None
            )

            mv = None
            if v_ch is not None:
                with torch.no_grad():
                    mv = self._stft_mag(v_ch, n_fft)

            # Fine narrowband STFT term
            w = ch_w * fw * w_f if w_f is not None else ch_w * fw
            with torch.no_grad():
                side_ratio = torch.clamp(mt[3:4] / (mt[2:3] + mt[3:4] + 1e-4), min=0.40, max=1.0)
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

            # Dominant Mel-band + Mid/Side Stereo Width + Dedicated Attack-Window Mel Loss
            if hasattr(self, f"mel_{n_fft}"):
                mel_fb = getattr(self, f"mel_{n_fft}")
                n_m = mel_fb.shape[0]
                mel_p = torch.sqrt(torch.einsum("mf,cft->cmt", mel_fb, mp * mp) + 1e-10)
                mel_t = torch.sqrt(torch.einsum("mf,cft->cmt", mel_fb, mt * mt) + 1e-10)

                wm = (ch_w * w_f).expand(4, n_m, n_frames) if w_f is not None else ch_w.expand(4, n_m, n_frames)
                with torch.no_grad():
                    m_side_r = torch.clamp(mel_t[3:4] / (mel_t[2:3] + mel_t[3:4] + 1e-4), min=0.40, max=1.0)
                    m_sgate = torch.cat([torch.ones_like(mel_t[:3]), m_side_r], dim=0)
                wm = wm * m_sgate
                m_vmask = None
                if mv is not None:
                    with torch.no_grad():
                        mel_v = torch.sqrt(torch.einsum("mf,cft->cmt", mel_fb, mv * mv) + 1e-10)
                        m_vmask = 1.0 / (1.0 + vocal_mask_alpha * (mel_v * mel_v) / (mel_t * mel_t + 1e-6))
                    wm = wm * m_vmask

                if n_fft >= 512:
                    wm_sum = wm.sum() + 1e-8
                    m_lin = (wm * (mel_p - mel_t).abs()).sum() / ((wm * mel_t).sum() + 1e-6)
                    m_log = (wm * self._robust_abs(torch.log(mel_p + 2e-3) - torch.log(mel_t + 2e-3))).sum() / wm_sum
                    mel_acc = mel_acc + (m_lin + 0.68 * m_log)

                    if self.stereo_ratio_weight > 0.0:
                        wp_ratio = mel_p[3] / (mel_p[2] + mel_p[3] + 2e-3)
                        wt_ratio = mel_t[3] / (mel_t[2] + mel_t[3] + 2e-3)
                        e_w = mel_t[2] * (w_f.view(1, n_frames) if w_f is not None else 1.0)
                        if m_vmask is not None:
                            e_w = e_w * m_vmask[2]
                        width_acc = width_acc + (e_w * (wp_ratio - wt_ratio).abs()).sum() / (e_w.sum() + 1e-6)
                    n_mel_scales += 1

                # Dedicated fast-window (256/512) 0-40 ms Attack-Window Mel Loss for crisp plucks & tines!
                if attack_mask is not None and self.attack_weight > 0.0 and n_fft in (256, 512):
                    af = F.interpolate(
                        attack_mask.view(1, 1, -1), size=n_frames, mode="linear", align_corners=False
                    ).view(1, 1, n_frames)
                    wa = wm * af
                    if float(wa.sum().detach().item()) > 1e-4:
                        a_lin = (wa * (mel_p - mel_t).abs()).sum() / ((wa * mel_t).sum() + 1e-6)
                        a_log = (wa * self._robust_abs(torch.log(mel_p + 2e-3) - torch.log(mel_t + 2e-3))).sum() / (wa.sum() + 1e-8)
                        attack_acc = attack_acc + (a_lin + 0.65 * a_log)
                        n_atk_scales += 1

        stft_loss = stft_acc / len(self.fft_sizes)
        mel_loss = mel_acc / max(1, n_mel_scales)
        width_loss = width_acc / max(1, n_mel_scales)
        spec_loss = (
            self.mel_blend * mel_loss
            + (1.0 - self.mel_blend) * stft_loss
            + self.stereo_ratio_weight * width_loss
        )
        if n_atk_scales > 0:
            spec_loss = spec_loss + self.attack_weight * (attack_acc / n_atk_scales)

        if include_env and self.env_weight > 0.0:
            env_loss = self._subband_rms_loss(
                pred, target, time_weights=time_weights,
                vocal_audio=vocal_audio, vocal_mask_alpha=vocal_mask_alpha if v_ch is not None else 0.0,
            )
            return spec_loss + self.env_weight * env_loss
        return spec_loss
