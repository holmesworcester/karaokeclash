"""Classical DSP harmonic hit-verification, vocal-bleed gate, leading-edge snapping,
and drum-onset BPM estimation (v3).

Never trusts `backing-only.mid`'s dummy 120 BPM header: measures true tempo from the
actual drum stem's onset-strength autocorrelation.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess
import numpy as np
from scipy import signal
import mido


@dataclass
class VerifiedNote:
    start: float       # Verified / snapped onset time in seconds (clip-relative)
    end: float         # Note-off time in seconds (clip-relative)
    pitch: int         # MIDI pitch 0..127
    velocity: float    # Locally groove-normalized velocity in [0.15, 1.0]
    raw_start: float   # Original MIDI onset (clip-relative)
    shift_ms: float    # Snapped shift in ms
    harmonic_amp: float
    rise_ms: float


@dataclass
class TrackSnapStats:
    track_name: str
    raw_count: int
    deflammed_count: int
    kept_count: int
    dropped_ghosts: int
    attack_class: str          # "fast" | "slow"
    median_rise_ms: float
    median_abs_shift_ms: float
    suggested_attack_s: float
    suggested_decay_s: float
    dropped_vocal_bleed: int = 0
    dropped_track_bleed: bool = False


def load_audio_stereo(
    path: Path,
    sr: int = 24000,
    start: float = 0.0,
    dur: float | None = None,
) -> np.ndarray:
    """Decode any audio file (.wav, .wv, .flac, .mp3, .m4a) to float32 [N, 2] at `sr`."""
    cmd = ["ffmpeg", "-v", "error"]
    if start > 0.0:
        cmd += ["-ss", f"{start:.6f}"]
    cmd += ["-i", str(path)]
    if dur is not None:
        cmd += ["-t", f"{dur:.6f}"]
    cmd += ["-ac", "2", "-ar", str(sr), "-f", "f32le", "-"]
    raw = subprocess.check_output(cmd)
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()


def estimate_bpm_from_drums(
    drums_stereo: np.ndarray | None,
    sr: int,
    *,
    min_bpm: float = 75.0,
    max_bpm: float = 165.0,
    fallback_bpm: float = 120.0,
) -> float:
    """Estimate true song BPM from drum stem onset-strength autocorrelation.

    Uses multi-band positive spectral/energy flux (kick 40-140 Hz + snare/hat 180-5000 Hz)
    at 10 ms frame resolution with a gentle log-Gaussian prior around 120 BPM to resolve
    half-time / double-time octave ambiguity cleanly.
    """
    if drums_stereo is None or len(drums_stereo) < sr * 3:
        return float(fallback_bpm)

    mono = (
        np.mean(drums_stereo.astype(np.float64), axis=1)
        if drums_stereo.ndim == 2
        else drums_stereo.astype(np.float64)
    )
    if float(np.sqrt(np.mean(mono * mono))) < 1e-3:
        return float(fallback_bpm)

    nyq = 0.5 * sr
    hop = max(1, int(round(0.010 * sr)))  # 100 Hz onset-envelope frame rate
    fps = sr / float(hop)

    def band_flux(lo_hz: float, hi_hz: float) -> np.ndarray:
        sos = signal.butter(2, [lo_hz / nyq, min(0.95, hi_hz / nyq)], btype="bandpass", output="sos")
        y = signal.sosfiltfilt(sos, mono)
        n_f = len(y) // hop
        if n_f < 100:
            return np.zeros(0, dtype=np.float64)
        rms = np.sqrt(np.mean(y[: n_f * hop].reshape(n_f, hop) ** 2, axis=1) + 1e-12)
        log_e = np.log1p(25.0 * rms)
        flux = np.maximum(0.0, np.diff(log_e, prepend=log_e[0]))
        std = float(np.std(flux))
        return (flux - float(np.mean(flux))) / (std + 1e-8)

    f_lo = band_flux(40.0, 140.0)
    f_hi = band_flux(180.0, 5000.0)
    if len(f_lo) < 120:
        return float(fallback_bpm)
    odf = 0.65 * f_lo + 0.35 * f_hi

    # Unbiased autocorrelation via FFT
    n_fft = 1 << (2 * len(odf) - 1).bit_length()
    spec = np.fft.rfft(odf, n=n_fft)
    ac = np.fft.irfft(spec * np.conj(spec), n=n_fft)[: len(odf)]
    ac = ac / (np.arange(len(odf), 0, -1) + 1e-6)
    ac = np.maximum(0.0, ac)

    lag_min = max(1, int(round(fps * 60.0 / max_bpm)))
    lag_max = min(len(ac) - 2, int(round(fps * 60.0 / min_bpm)))
    if lag_max <= lag_min + 2:
        return float(fallback_bpm)

    # Harmonic-reinforced comb score: evaluate lag + 2*lag + 0.5*lag with gentle tempo prior
    lags = np.arange(lag_min, lag_max + 1)
    scores = np.zeros(len(lags), dtype=np.float64)
    for i, lag in enumerate(lags):
        bpm_cand = 60.0 * fps / lag
        # Gentle prior centered at 120 BPM (sigma ~0.42 oct) to break exact 2x/0.5x ties
        prior = np.exp(-0.5 * ((np.log2(bpm_cand / 120.0)) / 0.42) ** 2)
        s = ac[lag]
        if 2 * lag < len(ac):
            s += 0.55 * ac[2 * lag]
        if 3 * lag < len(ac):
            s += 0.25 * ac[3 * lag]
        if lag // 2 >= 4:
            s += 0.20 * ac[lag // 2]
        scores[i] = s * prior

    best_i = int(np.argmax(scores))
    best_lag = float(lags[best_i])
    # Parabolic sub-frame refinement around raw autocorrelation peak
    li = int(lags[best_i])
    if 1 <= li < len(ac) - 1:
        y0, y1, y2 = ac[li - 1], ac[li], ac[li + 1]
        denom = y0 - 2.0 * y1 + y2
        if abs(denom) > 1e-12:
            delta = np.clip(0.5 * (y0 - y2) / denom, -0.5, 0.5)
            best_lag = li + float(delta)

    bpm = 60.0 * fps / max(1.0, best_lag)
    return float(np.clip(round(bpm, 2), min_bpm, max_bpm))


def read_midi_tracks(
    midi_path: Path,
    t0: float = 0.0,
    t1: float | None = None,
) -> dict[str, list[tuple[float, float, int, float]]]:
    """Read non-drum pitched tracks from a MIDI file into clip-relative (start, end, pitch, vel)."""
    mid = mido.MidiFile(midi_path)
    tpb = mid.ticks_per_beat
    tempo = 500000
    for msg in mid.tracks[0]:
        if msg.type == "set_tempo":
            tempo = msg.tempo
            break

    tracks: dict[str, list[tuple[float, float, int, float]]] = {}
    for idx, tr in enumerate(mid.tracks):
        name = (tr.name or f"track_{idx}").strip()
        low = name.lower()
        if "drum" in low or "perc" in low:
            continue
        t = 0.0
        cur_tempo = tempo
        active: dict[tuple[int, int], tuple[float, int]] = {}
        notes: list[tuple[float, float, int, float]] = []
        for msg in tr:
            if msg.type == "set_tempo":
                cur_tempo = msg.tempo
            t += mido.tick2second(msg.time, tpb, cur_tempo)
            if hasattr(msg, "channel") and msg.channel == 9:
                continue
            if msg.type == "note_on" and msg.velocity > 0:
                key = (msg.channel, msg.note)
                if key in active:
                    st, sv = active.pop(key)
                    if (t1 is None or st < t1) and t > t0:
                        notes.append((
                            max(0.0, st - t0),
                            max(0.02, (min(t, t1) if t1 else t) - t0),
                            msg.note,
                            sv / 127.0,
                        ))
                active[key] = (t, msg.velocity)
            elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
                key = (msg.channel, msg.note)
                st_v = active.pop(key, None)
                if st_v is not None:
                    st, sv = st_v
                    if (t1 is None or st < t1) and t > t0:
                        end_t = min(t, t1) if t1 is not None else t
                        start_rel = max(0.0, st - t0)
                        end_rel = max(start_rel + 0.03, end_t - t0)
                        notes.append((start_rel, end_rel, msg.note, sv / 127.0))
        if t1 is not None:
            for (ch, pitch), (st, sv) in active.items():
                if st < t1:
                    start_rel = max(0.0, st - t0)
                    notes.append((start_rel, max(start_rel + 0.05, t1 - t0), pitch, sv / 127.0))
        if notes:
            notes.sort(key=lambda x: (x[0], x[2]))
            key_name = name
            suffix = 2
            while key_name in tracks:
                key_name = f"{name}_{suffix}"
                suffix += 1
            tracks[key_name] = notes
    return tracks


def _harmonic_envelope_slice(
    mono: np.ndarray,
    sr: int,
    pitch: int,
    s0: int,
    s1: int,
) -> np.ndarray:
    """Zero-phase harmonic-band amplitude envelope around f0, 2*f0, 3*f0 on slice [s0:s1]."""
    seg = mono[s0:s1].astype(np.float64)
    if len(seg) < 64:
        return np.zeros(len(seg), dtype=np.float64)
    f0 = 440.0 * (2.0 ** ((pitch - 69) / 12.0))
    nyq = 0.5 * sr
    env_sq = np.zeros(len(seg), dtype=np.float64)
    w_sum = 0.0
    smooth_len = int(round(min(0.008, max(0.0015, 0.35 / max(f0, 50.0))) * sr))
    smooth_len = max(5, smooth_len | 1)
    kern = np.ones(smooth_len, dtype=np.float64) / smooth_len

    for h_idx, h_weight in ((1, 1.0), (2, 0.80), (3, 0.55)):
        fc = f0 * h_idx
        if fc < 28.0 or fc > nyq * 0.90:
            continue
        bw = max(24.0, 0.14 * fc)
        lo = max(20.0, fc - bw) / nyq
        hi = min(nyq * 0.96, fc + bw) / nyq
        if hi <= lo + 1e-4:
            continue
        sos = signal.butter(2, [lo, hi], btype="bandpass", output="sos")
        padlen = min(len(seg) - 1, 3 * (2 * len(sos) + 1))
        if padlen < 12:
            continue
        bp = signal.sosfiltfilt(sos, seg, padlen=padlen)
        env_sq += h_weight * np.convolve(bp * bp, kern, mode="same")
        w_sum += h_weight

    if w_sum <= 0.0:
        return np.abs(seg)
    return np.sqrt(np.maximum(0.0, env_sq / w_sum))


def find_vocalless_spans(
    vocal_stereo: np.ndarray | None,
    n_samples: int,
    sr: int,
    quiet_thresh: float = 0.018,
    min_span_s: float = 0.8,
) -> tuple[list[list[float]], np.ndarray]:
    """Return contiguous vocal-less spans [[start, end], ...] and 100ms block RMS array."""
    hop = max(1, int(0.10 * sr))
    n_blk = max(1, (n_samples + hop - 1) // hop)
    if vocal_stereo is None or len(vocal_stereo) == 0:
        return [[0.0, round(n_samples / sr, 2)]], np.zeros(n_blk, dtype=np.float64)

    v = vocal_stereo[:n_samples]
    mono = np.mean(v.astype(np.float64), axis=1) if v.ndim == 2 else v.astype(np.float64)
    if len(mono) < n_samples:
        mono = np.pad(mono, (0, n_samples - len(mono)))

    rms_blk = np.zeros(n_blk, dtype=np.float64)
    for i in range(n_blk):
        seg = mono[i * hop : min(n_samples, (i + 1) * hop)]
        rms_blk[i] = float(np.sqrt(np.mean(seg * seg))) if len(seg) else 0.0

    # Adaptive threshold floor for loud/quiet vocal stems while respecting quiet_thresh
    p95 = float(np.percentile(rms_blk, 95)) if len(rms_blk) else 0.0
    eff_thresh = min(quiet_thresh, max(0.005, 0.08 * p95)) if p95 > 0.02 else quiet_thresh

    spans: list[list[float]] = []
    in_span = False
    sp_start = 0.0
    for i, r in enumerate(rms_blk):
        t = i * hop / sr
        if r < eff_thresh and not in_span:
            in_span = True
            sp_start = t
        elif r >= eff_thresh and in_span:
            if t - sp_start >= min_span_s:
                spans.append([round(sp_start, 2), round(t, 2)])
            in_span = False
    if in_span:
        t_end = n_samples / sr
        if t_end - sp_start >= min_span_s:
            spans.append([round(sp_start, 2), round(t_end, 2)])
    return spans, rms_blk


def _in_any_span(t: float, spans: list[list[float]]) -> bool:
    for a, b in spans:
        if a <= t < (b - 0.04):
            return True
    return False


def verify_and_snap_track(
    notes: list[tuple[float, float, int, float]],
    audio_stereo: np.ndarray,
    sr: int,
    track_name: str = "synth",
    *,
    deflam_ms: float = 55.0,
    snap_window_ms: float = 35.0,
    ghost_ratio: float = 0.09,
    bar_sec: float = 1.9,
    vocal_audio: np.ndarray | None = None,
    vox_reject_ratio: float = 1.8,
    quiet_vocal_thresh: float = 0.018,
) -> tuple[list[VerifiedNote], TrackSnapStats]:
    """Verify, de-flam, reject vocal-bleed, classify attack sharpness, and snap a pitched MIDI track."""
    raw_count = len(notes)
    if raw_count == 0 or len(audio_stereo) < 512:
        return [], TrackSnapStats(track_name, raw_count, 0, 0, 0, "fast", 10.0, 0.0, 0.008, 0.25)

    mono = np.mean(audio_stereo.astype(np.float64), axis=1)
    n_samples = len(mono)
    dur_s = n_samples / sr

    vocal_mono: np.ndarray | None = None
    vocalless_spans: list[list[float]] = []
    if vocal_audio is not None and len(vocal_audio) >= 512:
        v_arr = vocal_audio[:n_samples]
        v_m = np.mean(v_arr.astype(np.float64), axis=1) if v_arr.ndim == 2 else v_arr.astype(np.float64)
        if len(v_m) < n_samples:
            v_m = np.pad(v_m, (0, n_samples - len(v_m)))
        vocal_mono = v_m
        vocalless_spans, _ = find_vocalless_spans(
            vocal_mono, n_samples, sr, quiet_thresh=quiet_vocal_thresh
        )

    # 1. De-flam duplicate same-pitch triggers within `deflam_ms`
    by_pitch: dict[int, list[tuple[float, float, int, float]]] = {}
    for n in sorted(notes, key=lambda x: x[0]):
        lst = by_pitch.setdefault(n[2], [])
        if lst and (n[0] - lst[-1][0]) * 1000.0 < deflam_ms:
            prev = lst[-1]
            lst[-1] = (prev[0], max(prev[1], n[1]), prev[2], max(prev[3], n[3]))
        else:
            lst.append(n)
    deflammed = sorted((n for lst in by_pitch.values() for n in lst), key=lambda x: (x[0], x[2]))
    deflammed_count = len(deflammed)

    # 2. Measure harmonic amplitude, peak position, rise time, and vocal-bleed ratio per note
    pre_s = max(0.055, snap_window_ms * 1e-3 + 0.025)
    post_s = 0.22
    measured = []
    for st, en, pitch, vel in deflammed:
        if st >= dur_s - 0.01:
            continue
        s0 = max(0, int(round((st - pre_s) * sr)))
        s1 = min(n_samples, int(round((min(en + 0.08, st + post_s)) * sr)))
        in_vl = True if vocal_mono is None else _in_any_span(st, vocalless_spans)
        if s1 - s0 < 128:
            measured.append((st, en, pitch, vel, 0.0, st, 15.0, in_vl, False, 0.0, 0.0, 1.0))
            continue
        env = _harmonic_envelope_slice(mono, sr, pitch, s0, s1)
        c_rel = int(round(st * sr)) - s0
        srch_lo = max(0, c_rel - int(round(snap_window_ms * 1e-3 * sr)))
        srch_hi = min(len(env), c_rel + int(round(min(0.11, max(0.045, en - st)) * sr)))
        if srch_hi <= srch_lo + 4:
            measured.append((st, en, pitch, vel, 0.0, st, 15.0, in_vl, False, 0.0, 0.0, 1.0))
            continue
        seg_env = env[srch_lo:srch_hi]
        pk_local = int(np.argmax(seg_env))
        pk_idx = srch_lo + pk_local
        pk_val = float(env[pk_idx])

        pre_floor = float(np.min(env[max(0, pk_idx - int(0.045 * sr)) : pk_idx + 1]))
        thresh = pre_floor + 0.30 * max(0.0, pk_val - pre_floor)
        edge = pk_idx
        min_edge = max(0, c_rel - int(round(snap_window_ms * 1e-3 * sr)))
        while edge > min_edge and env[edge] > thresh:
            edge -= 1
        t_edge = (s0 + edge) / sr
        rise_ms = max(1.0, (pk_idx - edge) / sr * 1000.0)

        bleed_flag = False
        vox_ratio = 0.0
        r_vox = 0.0
        mel_trans = 1.0
        if vocal_mono is not None:
            env_vox = _harmonic_envelope_slice(vocal_mono, sr, pitch, s0, s1)
            w_end = min(len(env), c_rel + max(int(0.04 * sr), int(round(min(en - st, 0.15) * sr))))
            w_start = max(0, min(c_rel, w_end - 32))
            em_win = env[w_start:w_end]
            ev_win = env_vox[w_start:w_end]
            e_mel = float(np.mean(em_win * em_win)) if len(em_win) else 0.0
            e_vox = float(np.mean(ev_win * ev_win)) if len(ev_win) else 0.0
            vox_ratio = e_vox / (e_mel + 1e-8)
            if len(em_win) >= 16 and np.std(em_win) > 1e-7 and np.std(ev_win) > 1e-7:
                r_vox = float(np.corrcoef(em_win, ev_win)[0, 1])

            pre_lo = max(0, c_rel - int(0.025 * sr))
            post_hi = min(len(env), c_rel + int(0.060 * sr))
            pre_m = float(np.mean(env[pre_lo : max(pre_lo + 1, c_rel)]))
            post_m = float(np.max(env[c_rel : max(c_rel + 1, post_hi)]))
            mel_trans = post_m / (pre_m + 1e-5)

            pre_v = float(np.mean(env_vox[pre_lo : max(pre_lo + 1, c_rel)]))
            post_v = float(np.max(env_vox[c_rel : max(c_rel + 1, post_hi)]))
            vox_trans = post_v / (pre_v + 1e-5)

            strong_clean_mel_transient = (
                mel_trans > 3.2
                and mel_trans > 1.8 * vox_trans
                and r_vox < 0.45
                and vox_ratio < 6.0
            )
            if (e_vox > 1e-5) and (vox_ratio > vox_reject_ratio) and (not strong_clean_mel_transient):
                bleed_flag = True

        measured.append((st, en, pitch, vel, pk_val, t_edge, rise_ms, in_vl, bleed_flag, vox_ratio, r_vox, mel_trans))

    if not measured:
        return [], TrackSnapStats(
            track_name, raw_count, deflammed_count, 0, deflammed_count, "fast", 10.0, 0.0, 0.008, 0.25
        )

    # Track-level vocal-bleed guard
    if vocal_mono is not None:
        vl_notes = sum(1 for m in measured if m[7])
        vox_span_notes = [m for m in measured if not m[7]]
        vl_frac = vl_notes / max(1, len(measured))
        if vox_span_notes:
            bleed_frac = sum(1 for m in vox_span_notes if m[8]) / len(vox_span_notes)
            if vl_frac < 0.05 and bleed_frac > 0.60:
                return [], TrackSnapStats(
                    track_name=track_name,
                    raw_count=raw_count,
                    deflammed_count=deflammed_count,
                    kept_count=0,
                    dropped_ghosts=0,
                    attack_class="fast",
                    median_rise_ms=float(np.median([m[6] for m in measured])),
                    median_abs_shift_ms=0.0,
                    suggested_attack_s=0.01,
                    suggested_decay_s=0.2,
                    dropped_vocal_bleed=len(measured),
                    dropped_track_bleed=True,
                )

    amps = np.array([m[4] for m in measured], dtype=np.float64)
    ref_amp = float(np.percentile(amps, 90)) + 1e-9
    floor_amp = ref_amp * ghost_ratio

    conf_rises = [m[6] for m in measured if m[4] >= ref_amp * 0.25]
    med_rise_ms = float(np.median(conf_rises)) if conf_rises else 15.0
    med_dur_s = float(np.median([m[1] - m[0] for m in measured]))
    attack_class = "slow" if (med_rise_ms > 42.0 and med_dur_s > 0.55) else "fast"

    kept_raw = []
    dropped_ghosts = 0
    dropped_vocal_bleed = 0
    for st, en, pitch, vel_mid, pk_val, t_edge, rise_ms, in_vl, bleed_flag, vox_ratio, r_vox, mel_trans in measured:
        if pk_val < floor_amp:
            dropped_ghosts += 1
            continue
        if bleed_flag and (r_vox > 0.35 or (vox_ratio > 5.0 and mel_trans < 2.8)):
            dropped_vocal_bleed += 1
            continue
        if attack_class == "fast":
            shift_s = t_edge - st
            new_st = max(0.0, t_edge) if abs(shift_s) <= snap_window_ms * 1e-3 else st
        else:
            new_st = st
        new_en = max(new_st + 0.035, en + (new_st - st))
        kept_raw.append((new_st, new_en, pitch, vel_mid, st, (new_st - st) * 1000.0, pk_val, rise_ms))

    bar_refs: dict[int, float] = {}
    for item in kept_raw:
        b = int(item[0] // max(0.5, bar_sec))
        bar_refs[b] = max(bar_refs.get(b, 0.0), item[6])
    global_p80 = float(np.percentile([x[6] for x in kept_raw], 80)) if kept_raw else 1.0

    verified: list[VerifiedNote] = []
    for new_st, new_en, pitch, vel_mid, raw_st, shift_ms, pk_val, rise_ms in kept_raw:
        b = int(new_st // max(0.5, bar_sec))
        local_ref = max(bar_refs.get(b, global_p80), 0.35 * global_p80) + 1e-9
        rel_amp = float(np.clip((pk_val / local_ref) ** 0.55, 0.25, 1.0))
        vel = float(np.clip(0.65 * rel_amp + 0.35 * max(0.25, vel_mid), 0.20, 1.0))
        verified.append(VerifiedNote(
            start=new_st,
            end=min(dur_s, new_en),
            pitch=pitch,
            velocity=vel,
            raw_start=raw_st,
            shift_ms=shift_ms,
            harmonic_amp=pk_val,
            rise_ms=rise_ms,
        ))

    abs_shifts = [abs(v.shift_ms) for v in verified]
    med_shift = float(np.median(abs_shifts)) if abs_shifts else 0.0
    sug_atk = float(np.clip(med_rise_ms * 1e-3 * 0.65, 0.003, 0.35))
    sug_dec = float(np.clip(med_dur_s * 0.9, 0.08, 1.2))
    stats = TrackSnapStats(
        track_name=track_name,
        raw_count=raw_count,
        deflammed_count=deflammed_count,
        kept_count=len(verified),
        dropped_ghosts=dropped_ghosts,
        attack_class=attack_class,
        median_rise_ms=med_rise_ms,
        median_abs_shift_ms=med_shift,
        suggested_attack_s=sug_atk,
        suggested_decay_s=sug_dec,
        dropped_vocal_bleed=dropped_vocal_bleed,
        dropped_track_bleed=False,
    )
    return verified, stats
