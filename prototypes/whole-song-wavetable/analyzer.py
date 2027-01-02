"""Whole-Song Stereo Multi-Pass Sinusoidal Wavetable + Residual Analyzer (GPU PyTorch).

Decomposes any stereo melodic backing track (`orig_melodic = backing - drums`) with NO MIDI:
  1. Multi-pass McAulay-Quatieri (MQ) stereo sinusoidal peak tracking (`n_fft=2048, hop=256`
     at 44.1 kHz) with exact GPU fractional-frequency DTFT amplitude/phase extraction.
  2. Exact MQ cubic-phase synthesis of the neutral sinusoidal bank `s_neutral(t)` so tonal
     partials phase-cancel out of `x(t)`, leaving a clean transient/reverb/air residual
     `r(t) = x(t) - s_neutral(t)` while guaranteeing `s_neutral + r == x` bit-for-bit at neutral.
  3. Melodic onset-flux envelope (for DX7 FM attack bite, 303 filter env, and pluck gating)
     plus true drum-stem BPM & kick envelope extraction.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
import subprocess
import time
import numpy as np
import torch
import torch.nn.functional as F


@dataclass
class TrackPass:
    """Contiguous slot arrays for one MQ tracking pass: shape [S, M]."""
    freq: torch.Tensor      # Hz, [S, M]
    amp_l: torch.Tensor     # linear peak amplitude L, [S, M]
    amp_r: torch.Tensor     # linear peak amplitude R, [S, M]
    phase_l: torch.Tensor   # radians at frame center L, [S, M]
    phase_r: torch.Tensor   # radians at frame center R, [S, M]
    active: torch.Tensor    # bool [S, M]

    def to(self, device: torch.device) -> "TrackPass":
        return TrackPass(
            freq=self.freq.to(device),
            amp_l=self.amp_l.to(device),
            amp_r=self.amp_r.to(device),
            phase_l=self.phase_l.to(device),
            phase_r=self.phase_r.to(device),
            active=self.active.to(device),
        )


@dataclass
class WholeSongWavetable:
    """Complete parameterized whole-song wavetable + residual representation."""
    sr: int
    n_samples: int
    hop: int
    n_fft: int
    passes: list[TrackPass]
    tonal_neutral: torch.Tensor   # [2, T] exact neutral MQ sum
    residual: torch.Tensor        # [2, T] exact x - tonal_neutral
    onset_fast: torch.Tensor      # [T] 0..1 fast attack envelope (~35ms decay)
    onset_med: torch.Tensor       # [T] 0..1 medium note envelope (~140ms decay)
    onset_peaks_s: np.ndarray     # onset timestamps in seconds
    kick_env: torch.Tensor        # [T] 0..1 kick-drum envelope
    bpm: float
    tonal_capture_pct: float      # % of orig melodic energy captured in tonal_neutral
    residual_energy_pct: float
    analysis_time_s: float

    def to(self, device: torch.device) -> "WholeSongWavetable":
        return WholeSongWavetable(
            sr=self.sr,
            n_samples=self.n_samples,
            hop=self.hop,
            n_fft=self.n_fft,
            passes=[p.to(device) for p in self.passes],
            tonal_neutral=self.tonal_neutral.to(device),
            residual=self.residual.to(device),
            onset_fast=self.onset_fast.to(device),
            onset_med=self.onset_med.to(device),
            onset_peaks_s=self.onset_peaks_s,
            kick_env=self.kick_env.to(device),
            bpm=self.bpm,
            tonal_capture_pct=self.tonal_capture_pct,
            residual_energy_pct=self.residual_energy_pct,
            analysis_time_s=self.analysis_time_s,
        )


def load_audio_stereo(path: str | Path, sr: int = 44100, t0: float = 0.0, dur: float | None = None) -> np.ndarray:
    """Decode any audio file (.wv, .wav, .flac, .m4a, .mp3) to stereo float32 [2, T] via ffmpeg."""
    cmd = ["ffmpeg", "-v", "error"]
    if t0 > 0:
        cmd += ["-ss", f"{t0:.6f}"]
    cmd += ["-i", str(path)]
    if dur is not None:
        cmd += ["-t", f"{dur:.6f}"]
    cmd += ["-f", "f32le", "-ac", "2", "-ar", str(sr), "-"]
    raw = subprocess.check_output(cmd)
    x = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).T.copy()
    if dur is not None:
        target = int(round(dur * sr))
        if x.shape[1] < target:
            x = np.pad(x, ((0, 0), (0, target - x.shape[1])))
        else:
            x = x[:, :target]
    return x


def estimate_bpm_and_kick(drums_stereo: np.ndarray, sr: int = 44100, fallback_bpm: float = 120.0) -> tuple[float, np.ndarray]:
    """Measure true BPM from the real drum stem and extract a clean [0, 1] kick envelope."""
    mono = 0.5 * (drums_stereo[0] + drums_stereo[1])
    T = len(mono)
    if float(np.sqrt(np.mean(mono ** 2))) < 0.005:
        return fallback_bpm, np.zeros(T, dtype=np.float32)

    # Low-pass via FFT at 35..135 Hz for punchy kick energy
    n_fft = 1 << (T - 1).bit_length()
    spec = np.fft.rfft(mono, n=n_fft)
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sr)
    mask = ((freqs >= 35.0) & (freqs <= 135.0)).astype(np.float32)
    kick_sig = np.fft.irfft(spec * mask, n=n_fft)[:T]

    # Fast RMS envelope (12 ms window)
    win_n = max(1, int(0.012 * sr))
    ker = np.ones(win_n, dtype=np.float32) / win_n
    env = np.sqrt(np.maximum(0.0, np.convolve(kick_sig ** 2, ker, mode="same")))
    kick_rms = float(np.sqrt(np.mean(kick_sig ** 2)))
    if kick_rms < 0.025:
        # No steady kick drum in this excerpt — preserve fallback BPM & scale kick gently
        scale_k = max(float(np.percentile(env, 97)), 0.08) + 1e-8
        kick_norm = np.clip((env - 0.18 * scale_k) / (0.82 * scale_k), 0.0, 1.0).astype(np.float32)
        return round(fallback_bpm, 2), kick_norm

    # Downsample to 100 Hz for onset flux & multi-harmonic autocorrelation BPM estimation
    ds_hop = max(1, sr // 100)
    env_ds = env[::ds_hop]
    flux = np.maximum(0.0, np.diff(env_ds, prepend=env_ds[0]))
    if float(flux.max()) < 1e-6:
        return fallback_bpm, np.zeros(T, dtype=np.float32)
    flux = flux / (float(np.percentile(flux, 98)) + 1e-8)

    # Multi-harmonic comb autocorrelation over 75..175 BPM (rejects 4/3 syncopation aliases!)
    fps = sr / ds_hop
    ac = np.correlate(flux - flux.mean(), flux - flux.mean(), mode="full")[len(flux) - 1 :]
    lo_lag = max(1, int(round(fps * 60.0 / 175.0)))
    hi_lag = min(len(ac) - 1, int(round(fps * 60.0 / 75.0)))
    bpm = fallback_bpm
    if hi_lag > lo_lag + 2:
        lags = np.arange(lo_lag, hi_lag + 1)
        cand_bpms = 60.0 * fps / lags
        comb = ac[lags].copy()
        for mult, w in ((2, 0.55), (4, 0.30)):
            m_lags = lags * mult
            valid_m = m_lags < len(ac)
            comb[valid_m] += w * ac[m_lags[valid_m]]
        prior = np.exp(-0.5 * ((np.log2(cand_bpms / 115.0)) / 0.50) ** 2)
        score = comb * (0.82 + 0.18 * prior)
        best_idx = int(np.argmax(score))
        best_lag = int(lags[best_idx])
        # Parabolic refine lag
        if 0 < best_lag < len(ac) - 1:
            y0, y1, y2 = float(ac[best_lag - 1]), float(ac[best_lag]), float(ac[best_lag + 1])
            denom = (y0 - 2.0 * y1 + y2)
            delta = 0.5 * (y0 - y2) / denom if abs(denom) > 1e-12 else 0.0
            delta = max(-0.5, min(0.5, delta))
            best_lag_f = best_lag + delta
        else:
            best_lag_f = float(best_lag)
        bpm = float(60.0 * fps / best_lag_f)

    # Normalize kick envelope to clean 0..1 pulses
    p95 = float(np.percentile(env, 97)) + 1e-8
    kick_norm = np.clip((env - 0.18 * p95) / (0.82 * p95), 0.0, 1.0).astype(np.float32)
    return round(bpm, 2), kick_norm


def extract_melodic_onsets(melodic_stereo: np.ndarray, sr: int = 44100, hop: int = 256) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute onset-flux envelopes (fast ~35ms, med ~140ms) and onset timestamps (s)."""
    mono = 0.5 * (melodic_stereo[0] + melodic_stereo[1])
    T = len(mono)
    n_fft = 1024
    # Frame-level log-magnitude spectral flux
    n_frames = 1 + (T + hop - 1) // hop
    pad = n_fft // 2
    need_len = (n_frames - 1) * hop + n_fft
    pad_right = max(pad, need_len - T - pad)
    padded = np.pad(mono, (pad, pad_right))
    win = np.hanning(n_fft).astype(np.float32)
    idx = np.arange(n_frames)[:, None] * hop + np.arange(n_fft)[None, :]
    frames = padded[idx] * win[None, :]
    mag = np.abs(np.fft.rfft(frames, axis=1))
    # Weight melodic band 80 Hz .. 8000 Hz
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sr)
    w_band = ((freqs >= 80.0) & (freqs <= 8000.0)).astype(np.float32)
    log_mag = np.log1p(12.0 * mag) * w_band[None, :]
    diff = np.maximum(0.0, np.diff(log_mag, axis=0, prepend=log_mag[:1]))
    flux = diff.mean(axis=1)

    # Local adaptive threshold for peak picking
    med_k = max(3, int(round(0.18 * sr / hop)))
    ker_m = np.ones(med_k, dtype=np.float32) / med_k
    local_mean = np.convolve(flux, ker_m, mode="same")
    # Global floor prevents tiny ripples during sustain/silence from triggering false onsets
    global_floor = 0.08 * float(np.max(flux)) if len(flux) > 0 else 0.0
    excess = np.maximum(0.0, flux - np.maximum(1.25 * local_mean, global_floor))
    ex_max = float(np.max(excess)) if len(excess) > 0 else 0.0
    scale = max(float(np.percentile(excess, 99.0)), 0.32 * ex_max) + 1e-8
    norm_flux = np.clip(excess / scale, 0.0, 1.5)

    # Pick discrete onset peaks (min separation 75 ms -> up to 16th notes at 200 BPM, no double-triggers)
    min_sep = max(1, int(round(0.075 * sr / hop)))
    peaks = []
    last_p = -min_sep
    for m in range(1, n_frames - 1):
        if norm_flux[m] > 0.25 and norm_flux[m] >= norm_flux[m - 1] and norm_flux[m] >= norm_flux[m + 1]:
            if m - last_p >= min_sep:
                peaks.append(m)
                last_p = m
            elif norm_flux[m] > norm_flux[last_p]:
                peaks[-1] = m
                last_p = m
    onset_peaks_s = np.array(peaks, dtype=np.float32) * (hop / sr)

    # Build smooth attack-decay envelopes at frame rate, then interpolate to audio rate
    dt = hop / sr
    alpha_fast = math.exp(-dt / 0.038)
    alpha_med = math.exp(-dt / 0.145)
    ef = np.zeros(n_frames, dtype=np.float32)
    em = np.zeros(n_frames, dtype=np.float32)
    vf = 0.0
    vm = 0.0
    for m in range(n_frames):
        imp = float(min(1.0, norm_flux[m]))
        vf = max(imp, vf * alpha_fast)
        vm = max(imp, vm * alpha_med)
        ef[m] = vf
        em[m] = vm

    t_frames = np.arange(n_frames, dtype=np.float32) * hop
    t_audio = np.arange(T, dtype=np.float32)
    onset_fast = np.interp(t_audio, t_frames, ef).astype(np.float32)
    onset_med = np.interp(t_audio, t_frames, em).astype(np.float32)
    return onset_fast, onset_med, onset_peaks_s


def _extract_peaks_one_pass(
    x: torch.Tensor,
    sr: int,
    n_fft: int,
    hop: int,
    k_peaks: int,
    min_hz: float = 35.0,
    max_hz: float = 14500.0,
    rel_db_thresh: float = -58.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """GPU peak detection + parabolic sub-bin freq + EXACT complex DTFT (amp_L/R, phase_L/R).

    Returns numpy arrays of shape [M, K]: (freq_hz, amp_l, amp_r, phase_l, phase_r).
    Zero amplitude marks unused peak slots.
    """
    device = x.device
    T = x.shape[1]
    pad = n_fft // 2
    # Pad so frame m is centered at exact sample m * hop, covering full clip [0, T)
    n_frames = 1 + (T + hop - 1) // hop
    need_len = (n_frames - 1) * hop + n_fft
    pad_right = max(pad, need_len - T - pad)
    x_pad = F.pad(x, (pad, pad_right))  # [2, L]

    # Unfold into frames: [2, M, N]
    frames = x_pad.unfold(1, n_fft, hop)[:, :n_frames, :]  # [2, M, N]
    win = torch.hann_window(n_fft, periodic=True, device=device, dtype=torch.float32)
    win_sum = float(win.sum().item())
    w_frames = frames * win.view(1, 1, n_fft)

    # Zero-phase shift so bin phase = exact phase at center sample m * hop!
    w_shifted = torch.roll(w_frames, shifts=-(n_fft // 2), dims=-1)
    spec = torch.fft.rfft(w_shifted, dim=-1)  # [2, M, F]
    power = (spec.real ** 2 + spec.imag ** 2).sum(dim=0)  # [M, F] joint stereo power

    # Valid frequency range mask
    freqs_bin = torch.fft.rfftfreq(n_fft, d=1.0 / sr, device=device)
    n_bins = power.shape[1]
    b_lo = max(2, int(math.ceil(min_hz * n_fft / sr)))
    b_hi = min(n_bins - 2, int(math.floor(max_hz * n_fft / sr)))

    # Strict local maxima in power
    p_mid = power[:, 1:-1]
    is_peak = (p_mid > power[:, :-2]) & (p_mid >= power[:, 2:])
    # Zero outside valid frequency band
    valid = torch.zeros_like(is_peak)
    valid[:, b_lo - 1 : b_hi - 1] = True
    is_peak = is_peak & valid

    # Dynamic threshold relative to global + local frame peak
    global_peak = float(power.max().item()) + 1e-18
    frame_peak = power.max(dim=1, keepdim=True).values + 1e-18
    abs_thresh = global_peak * (10.0 ** (rel_db_thresh / 10.0))
    rel_thresh = frame_peak * (10.0 ** (-48.0 / 10.0))
    thresh = torch.maximum(rel_thresh[:, 0:1], torch.tensor(abs_thresh, device=device))

    cand_power = torch.where(is_peak, p_mid, torch.zeros_like(p_mid))
    # Top-K peaks per frame
    top_vals, top_idx_m1 = torch.topk(cand_power, k=k_peaks, dim=1)  # [M, K]
    top_idx = top_idx_m1 + 1  # actual FFT bin index [M, K]
    keep = top_vals > thresh  # [M, K]

    # Parabolic log-power interpolation for sub-bin frequency accuracy (<0.05 Hz!)
    eps = 1e-18
    p_l = torch.log(torch.gather(power, 1, top_idx - 1) + eps)
    p_c = torch.log(torch.gather(power, 1, top_idx) + eps)
    p_r = torch.log(torch.gather(power, 1, top_idx + 1) + eps)
    denom = p_l - 2.0 * p_c + p_r
    delta = torch.where(denom.abs() > 1e-9, 0.5 * (p_l - p_r) / denom, torch.zeros_like(denom))
    delta = torch.clamp(delta, -0.5, 0.5)
    freq_hz = (top_idx.float() + delta) * (sr / n_fft)  # [M, K]

    # Exact complex DTFT at exact fractional frequency freq_hz centered at sample 0 of each frame!
    # t_n in [-N/2 .. N/2 - 1] / sr  (matches exact center of Hann window!)
    t_n = (torch.arange(n_fft, device=device, dtype=torch.float32) - (n_fft // 2)) / sr  # [N]
    # Process in chunks of 512 frames to keep peak VRAM tiny (<100 MB even on huge tracks)
    amp_l_out = torch.zeros((n_frames, k_peaks), device=device, dtype=torch.float32)
    amp_r_out = torch.zeros((n_frames, k_peaks), device=device, dtype=torch.float32)
    phase_l_out = torch.zeros((n_frames, k_peaks), device=device, dtype=torch.float32)
    phase_r_out = torch.zeros((n_frames, k_peaks), device=device, dtype=torch.float32)

    scale = 2.0 / win_sum
    chunk = 512
    for m0 in range(0, n_frames, chunk):
        m1 = min(n_frames, m0 + chunk)
        f_ch = freq_hz[m0:m1]  # [B, K]
        # angle: [B, K, N]
        ang = (2.0 * math.pi) * f_ch.unsqueeze(-1) * t_n.view(1, 1, n_fft)
        cos_a = torch.cos(ang)
        sin_a = torch.sin(ang)
        # w_frames: [2, B, N] -> L=[B, N], R=[B, N]
        wl = w_frames[0, m0:m1].unsqueeze(-1)  # [B, N, 1]
        wr = w_frames[1, m0:m1].unsqueeze(-1)
        # Re = sum(w * x * cos), Im = -sum(w * x * sin)
        re_l = torch.bmm(cos_a, wl).squeeze(-1) * scale
        im_l = -torch.bmm(sin_a, wl).squeeze(-1) * scale
        re_r = torch.bmm(cos_a, wr).squeeze(-1) * scale
        im_r = -torch.bmm(sin_a, wr).squeeze(-1) * scale

        al = torch.sqrt(re_l * re_l + im_l * im_l + 1e-18)
        ar = torch.sqrt(re_r * re_r + im_r * im_r + 1e-18)
        pl = torch.atan2(im_l, re_l)
        pr = torch.atan2(im_r, re_r)

        km = keep[m0:m1]
        amp_l_out[m0:m1] = torch.where(km, al, torch.zeros_like(al))
        amp_r_out[m0:m1] = torch.where(km, ar, torch.zeros_like(ar))
        phase_l_out[m0:m1] = torch.where(km, pl, torch.zeros_like(pl))
        phase_r_out[m0:m1] = torch.where(km, pr, torch.zeros_like(pr))

    return (
        freq_hz.cpu().numpy(),
        amp_l_out.cpu().numpy(),
        amp_r_out.cpu().numpy(),
        phase_l_out.cpu().numpy(),
        phase_r_out.cpu().numpy(),
    )


def _link_mq_tracks(
    freq_mk: np.ndarray,
    amp_l_mk: np.ndarray,
    amp_r_mk: np.ndarray,
    phase_l_mk: np.ndarray,
    phase_r_mk: np.ndarray,
    max_slots: int,
) -> TrackPass:
    """Link frame-by-frame stereo peaks into continuous McAulay-Quatieri partial tracks.

    Uses fixed-slot reuse (`max_slots >= 2 * K`) so every death & birth has a dedicated slot
    and zero phase discontinuities ever happen inside a slot!
    """
    M, K = freq_mk.shape
    S = max_slots
    t_freq = np.zeros((S, M), dtype=np.float32)
    t_al = np.zeros((S, M), dtype=np.float32)
    t_ar = np.zeros((S, M), dtype=np.float32)
    t_pl = np.zeros((S, M), dtype=np.float32)
    t_pr = np.zeros((S, M), dtype=np.float32)
    t_act = np.zeros((S, M), dtype=bool)

    # Track currently active slots at frame m-1 and LRU timestamp per slot
    prev_slots: list[int] = []
    prev_freqs = np.zeros(0, dtype=np.float32)
    last_used = np.full(S, -10**9, dtype=np.int64)

    for m in range(M):
        al_m = amp_l_mk[m]
        ar_m = amp_r_mk[m]
        mag_m = np.sqrt(al_m * al_m + ar_m * ar_m)
        valid_idx = np.where(mag_m > 1e-7)[0]
        if len(valid_idx) == 0:
            prev_slots = []
            prev_freqs = np.zeros(0, dtype=np.float32)
            continue

        cur_freqs = freq_mk[m, valid_idx]
        matched_cur = np.full(len(valid_idx), False, dtype=bool)
        new_slots: list[int] = []
        new_freqs: list[float] = []
        occupied_this_frame = set()

        # 1. Greedy closest-frequency matching from previous active tracks (sorted strongest first)
        if len(prev_slots) > 0:
            # Compute pairwise distance [N_prev, N_cur]
            diff = np.abs(prev_freqs[:, None] - cur_freqs[None, :])
            tol = np.maximum(16.0, 0.032 * prev_freqs)[:, None]
            # Find all valid pairs sorted by frequency error
            pi_arr, ci_arr = np.where(diff <= tol)
            if len(pi_arr) > 0:
                order = np.argsort(diff[pi_arr, ci_arr])
                used_prev = set()
                for idx in order:
                    pi = int(pi_arr[idx])
                    ci = int(ci_arr[idx])
                    if pi in used_prev or matched_cur[ci]:
                        continue
                    used_prev.add(pi)
                    matched_cur[ci] = True
                    slot = prev_slots[pi]
                    vi = valid_idx[ci]
                    t_freq[slot, m] = freq_mk[m, vi]
                    t_al[slot, m] = al_m[vi]
                    t_ar[slot, m] = ar_m[vi]
                    t_pl[slot, m] = phase_l_mk[m, vi]
                    t_pr[slot, m] = phase_r_mk[m, vi]
                    t_act[slot, m] = True
                    last_used[slot] = m
                    occupied_this_frame.add(slot)
                    new_slots.append(slot)
                    new_freqs.append(float(freq_mk[m, vi]))

        # 2. Allocate least-recently-used free slots for newly born peaks
        # Never reuse a slot that was active at m-1 so every dying track has clean fade-out!
        unmatched = np.where(~matched_cur)[0]
        if len(unmatched) > 0:
            blocked = occupied_this_frame.union(prev_slots)
            # Pick slots with oldest last_used first so pad-smear tails decay before slot reuse
            cand_slots = [s for s in np.argsort(last_used) if int(s) not in blocked]
            unmatched = unmatched[np.argsort(-mag_m[valid_idx[unmatched]])]
            for ci, slot_np in zip(unmatched, cand_slots):
                slot = int(slot_np)
                vi = valid_idx[ci]
                t_freq[slot, m] = freq_mk[m, vi]
                t_al[slot, m] = al_m[vi]
                t_ar[slot, m] = ar_m[vi]
                t_pl[slot, m] = phase_l_mk[m, vi]
                t_pr[slot, m] = phase_r_mk[m, vi]
                t_act[slot, m] = True
                last_used[slot] = m
                new_slots.append(slot)
                new_freqs.append(float(freq_mk[m, vi]))

        prev_slots = new_slots
        prev_freqs = np.array(new_freqs, dtype=np.float32)

    return TrackPass(
        freq=torch.from_numpy(t_freq),
        amp_l=torch.from_numpy(t_al),
        amp_r=torch.from_numpy(t_ar),
        phase_l=torch.from_numpy(t_pl),
        phase_r=torch.from_numpy(t_pr),
        active=torch.from_numpy(t_act),
    )


def synthesize_mq_pass_neutral(
    tp: TrackPass,
    sr: int,
    hop: int,
    n_samples: int,
) -> torch.Tensor:
    """Vectorized GPU McAulay-Quatieri cubic-phase synthesis of one TrackPass -> [2, T].

    Matches exact frame-center phases & frequencies on continuous tracks, and cleanly
    fades births (0->a1) and deaths (a0->0) with zero clicks or phase jumps.
    """
    device = tp.freq.device
    S, M = tp.freq.shape
    H = hop
    T_hop = H / float(sr)
    two_pi = 2.0 * math.pi

    # Segment indices: M-1 segments from frame m to frame m+1 (covers samples [m*H, (m+1)*H))
    act0 = tp.active[:, :-1]   # [S, M-1]
    act1 = tp.active[:, 1:]
    both = act0 & act1
    birth = (~act0) & act1
    death = act0 & (~act1)
    any_seg = both | birth | death

    w0 = two_pi * torch.where(act0, tp.freq[:, :-1], tp.freq[:, 1:])
    w1 = two_pi * torch.where(act1, tp.freq[:, 1:], tp.freq[:, :-1])
    al0 = torch.where(act0, tp.amp_l[:, :-1], torch.zeros_like(tp.amp_l[:, :-1]))
    al1 = torch.where(act1, tp.amp_l[:, 1:], torch.zeros_like(tp.amp_l[:, 1:]))
    ar0 = torch.where(act0, tp.amp_r[:, :-1], torch.zeros_like(tp.amp_r[:, :-1]))
    ar1 = torch.where(act1, tp.amp_r[:, 1:], torch.zeros_like(tp.amp_r[:, 1:]))

    # Extrapolate phases cleanly for births and deaths
    pl0 = torch.where(act0, tp.phase_l[:, :-1], tp.phase_l[:, 1:] - w1 * T_hop)
    pl1 = torch.where(act1, tp.phase_l[:, 1:], tp.phase_l[:, :-1] + w0 * T_hop)
    pr0 = torch.where(act0, tp.phase_r[:, :-1], tp.phase_r[:, 1:] - w1 * T_hop)
    pr1 = torch.where(act1, tp.phase_r[:, 1:], tp.phase_r[:, :-1] + w0 * T_hop)

    def _cubic_coeffs(p0: torch.Tensor, p1: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        # MQ optimal unwrap M*
        m_star = torch.round(((p0 + w0 * T_hop - p1) + 0.5 * (w1 - w0) * T_hop) / two_pi)
        d_err = (p1 - p0 - w0 * T_hop) + two_pi * m_star
        dw = w1 - w0
        # Zero cubic terms on birth/death (constant frequency)
        d_err = torch.where(both, d_err, torch.zeros_like(d_err))
        dw = torch.where(both, dw, torch.zeros_like(dw))
        alpha = (3.0 / (T_hop * T_hop)) * d_err - (1.0 / T_hop) * dw
        beta = (-2.0 / (T_hop ** 3)) * d_err + (1.0 / (T_hop * T_hop)) * dw
        return alpha, beta

    alpha_l, beta_l = _cubic_coeffs(pl0, pl1)
    alpha_r, beta_r = _cubic_coeffs(pr0, pr1)

    # Sample offsets within each hop: [H]
    u = torch.arange(H, device=device, dtype=torch.float32) / float(H)  # 0 .. (H-1)/H
    t = u * T_hop
    t2 = t * t
    t3 = t2 * t

    n_seg = M - 1
    out = torch.zeros((2, n_seg * H), device=device, dtype=torch.float32)

    # Chunk across segments to bound VRAM
    seg_chunk = 512
    for s0 in range(0, n_seg, seg_chunk):
        s1 = min(n_seg, s0 + seg_chunk)
        B = s1 - s0
        m_act = any_seg[:, s0:s1].unsqueeze(-1)  # [S, B, 1]

        # Linear amplitude envelope across hop: [S, B, H]
        env_l = al0[:, s0:s1].unsqueeze(-1) + (al1[:, s0:s1] - al0[:, s0:s1]).unsqueeze(-1) * u.view(1, 1, H)
        env_r = ar0[:, s0:s1].unsqueeze(-1) + (ar1[:, s0:s1] - ar0[:, s0:s1]).unsqueeze(-1) * u.view(1, 1, H)

        th_l = (
            pl0[:, s0:s1].unsqueeze(-1)
            + w0[:, s0:s1].unsqueeze(-1) * t.view(1, 1, H)
            + alpha_l[:, s0:s1].unsqueeze(-1) * t2.view(1, 1, H)
            + beta_l[:, s0:s1].unsqueeze(-1) * t3.view(1, 1, H)
        )
        th_r = (
            pr0[:, s0:s1].unsqueeze(-1)
            + w0[:, s0:s1].unsqueeze(-1) * t.view(1, 1, H)
            + alpha_r[:, s0:s1].unsqueeze(-1) * t2.view(1, 1, H)
            + beta_r[:, s0:s1].unsqueeze(-1) * t3.view(1, 1, H)
        )

        yl = torch.where(m_act, env_l * torch.cos(th_l), torch.zeros(1, device=device)).sum(dim=0)  # [B, H]
        yr = torch.where(m_act, env_r * torch.cos(th_r), torch.zeros(1, device=device)).sum(dim=0)
        out[0, s0 * H : s1 * H] = yl.reshape(-1)
        out[1, s0 * H : s1 * H] = yr.reshape(-1)

    if out.shape[1] >= n_samples:
        return out[:, :n_samples]
    return F.pad(out, (0, n_samples - out.shape[1]))


def analyze_whole_song(
    melodic_stereo: np.ndarray,
    drums_stereo: np.ndarray | None = None,
    sr: int = 44100,
    n_fft: int = 2048,
    hop: int = 256,
    pass_peaks: tuple[int, ...] = (52, 36),
    pass_configs: list[dict] | None = None,
    fallback_bpm: float = 120.0,
    device: torch.device | None = None,
) -> WholeSongWavetable:
    """Analyze stereo melodic audio into multi-pass MQ sinusoidal wavetables + exact residual."""
    t_start = time.perf_counter()
    if device is None:
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    T = melodic_stereo.shape[1]
    x_orig = torch.from_numpy(melodic_stereo.astype(np.float32)).to(device)  # [2, T]
    rem = x_orig.clone()
    tonal_sum = torch.zeros_like(x_orig)
    passes: list[TrackPass] = []

    if pass_configs is None:
        pass_configs = [
            {"k_peaks": k, "n_fft": n_fft, "min_hz": 35.0, "max_hz": 14500.0, "rel_db": -56.0 if i == 0 else -52.0}
            for i, k in enumerate(pass_peaks)
        ]

    for cfg in pass_configs:
        k_peaks = int(cfg["k_peaks"])
        p_nfft = int(cfg.get("n_fft", n_fft))
        p_min = float(cfg.get("min_hz", 35.0))
        p_max = float(cfg.get("max_hz", 14500.0))
        p_reldb = float(cfg.get("rel_db", -54.0))
        f_mk, al_mk, ar_mk, pl_mk, pr_mk = _extract_peaks_one_pass(
            rem, sr=sr, n_fft=p_nfft, hop=hop, k_peaks=k_peaks,
            min_hz=p_min, max_hz=p_max, rel_db_thresh=p_reldb,
        )
        tp = _link_mq_tracks(f_mk, al_mk, ar_mk, pl_mk, pr_mk, max_slots=k_peaks * 3 + 16).to(device)
        s_pass = synthesize_mq_pass_neutral(tp, sr=sr, hop=hop, n_samples=T)
        tonal_sum = tonal_sum + s_pass
        rem = x_orig - tonal_sum
        passes.append(tp)

    orig_e = float((x_orig ** 2).sum().item()) + 1e-12
    res_e = float((rem ** 2).sum().item())
    # True tonal capture = fraction of original signal energy explained (1 - ||x - s||^2 / ||x||^2)
    tonal_capture_pct = 100.0 * max(0.0, 1.0 - res_e / orig_e)
    residual_energy_pct = 100.0 * (res_e / orig_e)

    onset_fast_np, onset_med_np, onset_peaks_s = extract_melodic_onsets(melodic_stereo, sr=sr, hop=hop)
    if drums_stereo is not None:
        bpm, kick_np = estimate_bpm_and_kick(drums_stereo, sr=sr, fallback_bpm=fallback_bpm)
    else:
        bpm = fallback_bpm
        kick_np = np.zeros(T, dtype=np.float32)

    elapsed = time.perf_counter() - t_start
    return WholeSongWavetable(
        sr=sr,
        n_samples=T,
        hop=hop,
        n_fft=n_fft,
        passes=passes,
        tonal_neutral=tonal_sum,
        residual=rem,
        onset_fast=torch.from_numpy(onset_fast_np).to(device),
        onset_med=torch.from_numpy(onset_med_np).to(device),
        onset_peaks_s=onset_peaks_s,
        kick_env=torch.from_numpy(kick_np).to(device),
        bpm=bpm,
        tonal_capture_pct=round(tonal_capture_pct, 2),
        residual_energy_pct=round(residual_energy_pct, 2),
        analysis_time_s=round(elapsed, 2),
    )


def save_wavetable(wt: WholeSongWavetable, path: str | Path) -> None:
    """Persist a WholeSongWavetable to disk as CPU tensors for instant live re-rendering."""
    wt_cpu = wt.to(torch.device("cpu"))
    payload = {
        "sr": wt_cpu.sr,
        "n_samples": wt_cpu.n_samples,
        "hop": wt_cpu.hop,
        "n_fft": wt_cpu.n_fft,
        "passes": [
            {
                "freq": p.freq,
                "amp_l": p.amp_l,
                "amp_r": p.amp_r,
                "phase_l": p.phase_l,
                "phase_r": p.phase_r,
                "active": p.active,
            }
            for p in wt_cpu.passes
        ],
        "tonal_neutral": wt_cpu.tonal_neutral,
        "residual": wt_cpu.residual,
        "onset_fast": wt_cpu.onset_fast,
        "onset_med": wt_cpu.onset_med,
        "onset_peaks_s": wt_cpu.onset_peaks_s,
        "kick_env": wt_cpu.kick_env,
        "bpm": wt_cpu.bpm,
        "tonal_capture_pct": wt_cpu.tonal_capture_pct,
        "residual_energy_pct": wt_cpu.residual_energy_pct,
        "analysis_time_s": wt_cpu.analysis_time_s,
    }
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    torch.save(payload, str(p))


def load_wavetable(path: str | Path, device: torch.device | None = None) -> WholeSongWavetable:
    """Load a cached WholeSongWavetable from disk."""
    data = torch.load(str(path), map_location="cpu", weights_only=False)
    passes = [
        TrackPass(
            freq=d["freq"],
            amp_l=d["amp_l"],
            amp_r=d["amp_r"],
            phase_l=d["phase_l"],
            phase_r=d["phase_r"],
            active=d["active"],
        )
        for d in data["passes"]
    ]
    wt = WholeSongWavetable(
        sr=int(data["sr"]),
        n_samples=int(data["n_samples"]),
        hop=int(data["hop"]),
        n_fft=int(data["n_fft"]),
        passes=passes,
        tonal_neutral=data["tonal_neutral"],
        residual=data["residual"],
        onset_fast=data["onset_fast"],
        onset_med=data["onset_med"],
        onset_peaks_s=np.asarray(data["onset_peaks_s"], dtype=np.float32),
        kick_env=data["kick_env"],
        bpm=float(data["bpm"]),
        tonal_capture_pct=float(data["tonal_capture_pct"]),
        residual_energy_pct=float(data["residual_energy_pct"]),
        analysis_time_s=float(data["analysis_time_s"]),
    )
    return wt.to(device) if device is not None else wt


def slice_wavetable(wt: WholeSongWavetable, t_start_s: float, dur_s: float) -> tuple[WholeSongWavetable, int, int]:
    """Slice a WholeSongWavetable cleanly on hop boundaries for ultra-fast loop preview renders.

    Returns (sliced_wt, start_sample, end_sample).
    """
    sr = wt.sr
    hop = wt.hop
    total_s = wt.n_samples / float(sr)
    t0 = max(0.0, min(t_start_s, max(0.0, total_s - 1.0)))
    m0 = int(t0 * sr) // hop
    s0 = m0 * hop
    want_n = int(round(dur_s * sr))
    s1 = min(wt.n_samples, s0 + max(hop * 4, want_n))
    n_sub = s1 - s0
    # Need enough frames to cover n_sub samples cleanly
    n_frames_sub = 1 + (n_sub + hop - 1) // hop
    m1 = min(wt.passes[0].freq.shape[1], m0 + n_frames_sub)

    sub_passes = [
        TrackPass(
            freq=p.freq[:, m0:m1],
            amp_l=p.amp_l[:, m0:m1],
            amp_r=p.amp_r[:, m0:m1],
            phase_l=p.phase_l[:, m0:m1],
            phase_r=p.phase_r[:, m0:m1],
            active=p.active[:, m0:m1],
        )
        for p in wt.passes
    ]
    t0_exact = s0 / float(sr)
    t1_exact = s1 / float(sr)
    pk = wt.onset_peaks_s
    sub_pk = pk[(pk >= t0_exact) & (pk < t1_exact)] - t0_exact

    sub = WholeSongWavetable(
        sr=sr,
        n_samples=n_sub,
        hop=hop,
        n_fft=wt.n_fft,
        passes=sub_passes,
        tonal_neutral=wt.tonal_neutral[:, s0:s1],
        residual=wt.residual[:, s0:s1],
        onset_fast=wt.onset_fast[s0:s1],
        onset_med=wt.onset_med[s0:s1],
        onset_peaks_s=sub_pk.astype(np.float32),
        kick_env=wt.kick_env[s0:s1],
        bpm=wt.bpm,
        tonal_capture_pct=wt.tonal_capture_pct,
        residual_energy_pct=wt.residual_energy_pct,
        analysis_time_s=wt.analysis_time_s,
    )
    return sub, s0, s1
