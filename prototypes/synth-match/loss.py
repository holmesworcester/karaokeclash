"""Multi-resolution stereo STFT perceptual loss with vocal-less frame weighting."""
from __future__ import annotations

import torch
import torch.nn as nn
import torch.nn.functional as F


class WeightedMultiResSTFTLoss(nn.Module):
    """Stereo (L, R + Mid/Side) multi-scale STFT magnitude + log-magnitude loss.

    Accepts an optional sample-rate time weight curve `frame_weights` [T] so vocal-less
    sections (weight 1.0) dominate timbre learning while vocal-occupied regions still
    guide filter sweeps and builds cleanly.
    """

    def __init__(
        self,
        fft_sizes: tuple[int, ...] = (256, 512, 1024, 2048),
        eps: float = 1e-5,
        mid_side_weight: float = 0.35,
    ):
        super().__init__()
        self.fft_sizes = fft_sizes
        self.eps = eps
        self.mid_side_weight = mid_side_weight
        for n_fft in fft_sizes:
            self.register_buffer(f"win_{n_fft}", torch.hann_window(n_fft))

    def _stft_mag(self, x: torch.Tensor, n_fft: int) -> torch.Tensor:
        # x: [C, T]
        hop = n_fft // 4
        win = getattr(self, f"win_{n_fft}")
        spec = torch.stft(
            x, n_fft=n_fft, hop_length=hop, win_length=n_fft,
            window=win, center=True, return_complex=True,
        )
        return torch.sqrt(spec.real * spec.real + spec.imag * spec.imag + self.eps * self.eps)

    def forward(
        self,
        pred: torch.Tensor,
        target: torch.Tensor,
        time_weights: torch.Tensor | None = None,
        vocal_audio: torch.Tensor | None = None,
        vocal_mask_alpha: float = 2.0,
    ) -> torch.Tensor:
        """pred, target: [2, T]; time_weights: [T] in [0, 1]; vocal_audio: optional [2, T]."""
        # Combine L/R and Mid/Side channels for accurate stereo width & chorus matching
        pred_mid = 0.5 * (pred[0] + pred[1])
        pred_side = 0.5 * (pred[0] - pred[1])
        targ_mid = 0.5 * (target[0] + target[1])
        targ_side = 0.5 * (target[0] - target[1])

        p_ch = torch.stack([pred[0], pred[1], pred_mid, pred_side], dim=0)
        t_ch = torch.stack([target[0], target[1], targ_mid, targ_side], dim=0)
        ch_w = pred.new_tensor([0.5, 0.5, self.mid_side_weight, self.mid_side_weight]).view(4, 1, 1)

        v_ch = None
        if vocal_audio is not None and vocal_mask_alpha > 0.0:
            v_mid = 0.5 * (vocal_audio[0] + vocal_audio[1])
            v_side = 0.5 * (vocal_audio[0] - vocal_audio[1])
            v_ch = torch.stack([vocal_audio[0], vocal_audio[1], v_mid, v_side], dim=0)

        total = pred.new_tensor(0.0)
        for n_fft in self.fft_sizes:
            mp = self._stft_mag(p_ch, n_fft)
            mt = self._stft_mag(t_ch, n_fft)

            if time_weights is not None:
                n_frames = mp.shape[-1]
                w_f = F.interpolate(
                    time_weights.view(1, 1, -1), size=n_frames, mode="linear", align_corners=False
                ).view(1, 1, n_frames)
                w = ch_w * w_f
            else:
                w = ch_w

            if v_ch is not None:
                with torch.no_grad():
                    mv = self._stft_mag(v_ch, n_fft)
                    # Soft 2D TF reliability mask: ignore vocal-dominated bins, preserve sub-bass & highs
                    tf_mask = 1.0 / (1.0 + vocal_mask_alpha * (mv * mv) / (mt * mt + 1e-6))
                w_full = w * tf_mask
            else:
                w_full = w.expand_as(mp)

            # Spectral convergence (normalized L1 on linear mag) + log-magnitude L1
            w_sum = w_full.sum() + 1e-8
            lin_diff = (w_full * (mp - mt).abs()).sum() / ((w_full * mt).sum() + 1e-6)
            log_diff = (w_full * (torch.log(mp + 1e-3) - torch.log(mt + 1e-3)).abs()).sum() / w_sum
            total = total + (lin_diff + 0.65 * log_diff)

        return total / len(self.fft_sizes)
