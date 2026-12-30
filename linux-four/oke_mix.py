"""Beat-matched, stem-aware continuous-mix transition and medley renderer for `.oke` graphs.

Renders real operator-desk stems via `scripts/bounce-oke` (cached by content hash + bar
range on `/mnt/storage`), then performs sample-exact downbeat-aligned tempo-ramp stitching
with pitch-preserving Rubber Band time-stretching, DJ low-end bass-swap crossfading on the
backing bus, lead-vocal non-collision gating, and chant continuity across every cut.

Two primary outputs:
  1. Individual transition preview segments (`--transitions`): 25-45 s clip per edge showing
     Song A's outgoing groove -> beat-matched ramp/cut/reset -> Song B's incoming entrance.
  2. Single unbroken continuous preview mix (`--mix`): condensed 5-act DJ medley chaining
     every song in a graph variation with zero gaps and beat-matched transitions throughout.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from typing import Iterable

import numpy as np
from scipy import signal

_HERE = Path(__file__).resolve().parent
_REPO = _HERE.parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import oke_graph

RATE = 48000
DEFAULT_CACHE = Path(os.environ.get("KARAOKE_MIX_CACHE", "/mnt/storage/holmes-tmp/mix-bounce-cache"))
DEFAULT_BOUNCE = _REPO / "scripts/bounce-oke"
TARGET_RMS_DB = -14.5
MAX_GAIN_DB = 4.0
LIMITER_CEILING_DB = -1.0


# ---------------------------------------------------------------------------
# Curated musical seam windows for the Continuous Mix performance graph
# (1-indexed inclusive bar ranges matching `bounce-oke --bars A..B`).
# Any node not listed here automatically derives valid ranges from its measured
# downbeats and `hold bars` metadata so arbitrary `.oke` graphs work out of the box.
# ---------------------------------------------------------------------------
# Each entry defines:
#   intro:    (first_bar, last_bar) used when ENTERING this song on a transition
#   outro:    (first_bar, last_bar) used when EXITING this song on a transition
#   medley:   (first_bar, last_bar) used inside a single continuous condensed mix
CURATED_SEAMS: dict[str, dict[str, tuple[int, int]]] = {
    "sweet_dreams":     {"intro": (2, 19),   "outro": (22, 33),  "medley": (2, 23)},
    "blue_monday":      {"intro": (19, 32),  "outro": (72, 83),  "medley": (19, 34)},
    "around_the_world": {"intro": (10, 23),  "outro": (20, 31),  "medley": (10, 25)},
    "pesenka":          {"intro": (2, 17),   "outro": (13, 24),  "medley": (2, 19)},
    "kylie":            {"intro": (17, 30),  "outro": (25, 36),  "medley": (17, 32)},
    "just_dance":       {"intro": (9, 22),   "outro": (25, 36),  "medley": (9, 24)},
    "rakata":           {"intro": (8, 21),   "outro": (24, 35),  "medley": (8, 23)},
    "bodak_yellow":     {"intro": (9, 22),   "outro": (24, 35),  "medley": (9, 24)},
    "nine_to_five":     {"intro": (9, 22),   "outro": (24, 35),  "medley": (9, 24)},
    "stronger":         {"intro": (1, 14),   "outro": (108, 119),"medley": (1, 18)},
    "doin_it_right":    {"intro": (3, 16),   "outro": (15, 26),  "medley": (3, 18)},
    "country_grammar":  {"intro": (2, 15),   "outro": (17, 28),  "medley": (2, 17)},
    "bitter_sweet":     {"intro": (18, 31),  "outro": (28, 39),  "medley": (18, 33)},
    "wonderwall":       {"intro": (10, 23),  "outro": (21, 32),  "medley": (10, 25)},
    "we_found_love":    {"intro": (17, 30),  "outro": (45, 56),  "medley": (17, 32)},
    "gotye_splice":     {"intro": (84, 97),  "outro": (96, 107), "medley": (84, 101)},
    "teardrop":         {"intro": (9, 22),   "outro": (21, 32),  "medley": (9, 24)},
    "all_of_the_lights":{"intro": (9, 22),   "outro": (21, 32),  "medley": (9, 24)},
    "two_weeks":        {"intro": (2, 15),   "outro": (17, 28),  "medley": (2, 17)},
    "midnight_sun":     {"intro": (17, 30),  "outro": (33, 44),  "medley": (17, 32)},
    "dreams_closer":    {"intro": (5, 20),   "outro": (21, 32),  "medley": (5, 22)},
    "baby_encore":      {"intro": (9, 22),   "outro": (21, 32),  "medley": (9, 24)},
}


@dataclass
class BouncedSegment:
    """Real-desk bounced stems and exact bar-grid timestamps for one song slice."""
    node_id: str
    title: str
    bpm: float
    key: str
    bars: tuple[int, int]
    bar_times: list[float]  # Length = num_bars + 1, seconds from start of WAV
    backing: np.ndarray     # shape (N, 2) float32
    lead: np.ndarray        # shape (N, 2) float32
    chants: np.ndarray      # shape (N, 2) float32
    full: np.ndarray        # shape (N, 2) float32
    sample_rate: int = RATE

    @property
    def num_bars(self) -> int:
        return max(0, len(self.bar_times) - 1)

    @property
    def seconds(self) -> float:
        return len(self.full) / self.sample_rate


@dataclass
class TransitionResult:
    """Rendered audio and audit metrics for a single A -> B transition."""
    source_id: str
    target_id: str
    source_title: str
    target_title: str
    feel: str
    tempo_relation: str
    bpm_a: float
    bpm_b: float
    bpm_b_eff: float
    key_a: str
    key_b: str
    overlap_bars: int
    audio: np.ndarray  # shape (N, 2) float32
    overlap_start_sec: float
    overlap_end_sec: float
    total_sec: float
    peak_dbfs: float
    rms_dbfs: float
    sample_rate: int = RATE


# ---------------------------------------------------------------------------
# WAV I/O (IEEE float32 & PCM16 stereo) + MP3 encoding
# ---------------------------------------------------------------------------

def read_wav_stereo(path: Path) -> tuple[np.ndarray, int]:
    """Read a 32-bit float or 16-bit PCM WAV file into float32 array of shape (N, 2)."""
    raw = path.read_bytes()
    if len(raw) < 44 or raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError(f"Unsupported WAV header: {path}")
    pos = 12
    fmt_tag = channels = rate = bits = 0
    data_bytes = b""
    while pos + 8 <= len(raw):
        chunk_id = raw[pos:pos + 4]
        chunk_size = struct.unpack_from("<I", raw, pos + 4)[0]
        pos += 8
        chunk = raw[pos:pos + chunk_size]
        pos += chunk_size + (chunk_size & 1)
        if chunk_id == b"fmt ":
            fmt_tag, channels, rate, _, _, bits = struct.unpack_from("<HHIIHH", chunk, 0)
        elif chunk_id == b"data":
            data_bytes = chunk
            break
    if fmt_tag == 3 and bits == 32:
        arr = np.frombuffer(data_bytes, dtype="<f4")
    elif fmt_tag == 1 and bits == 16:
        arr = np.frombuffer(data_bytes, dtype="<i2").astype(np.float32) / 32768.0
    elif fmt_tag == 1 and bits == 32:
        arr = np.frombuffer(data_bytes, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"Unsupported WAV format tag={fmt_tag} bits={bits}: {path}")
    if channels == 1:
        arr = np.column_stack((arr, arr))
    else:
        frames = len(arr) // channels
        arr = arr[:frames * channels].reshape(frames, channels)[:, :2]
    return np.ascontiguousarray(arr, dtype=np.float32), rate


def write_wav_float32(path: Path, audio: np.ndarray, sample_rate: int = RATE) -> None:
    """Write stereo float32 WAV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    stereo = np.ascontiguousarray(audio, dtype="<f4")
    if stereo.ndim == 1:
        stereo = np.column_stack((stereo, stereo))
    frames = stereo.shape[0]
    size = frames * 8
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF", 36 + size, b"WAVE", b"fmt ", 16, 3, 2,
        sample_rate, 8 * sample_rate, 8, 32, b"data", size,
    )
    with path.open("wb") as f:
        f.write(header)
        f.write(stereo.tobytes())


def encode_mp3(wav_path: Path, mp3_path: Path, bitrate: str = "256k") -> None:
    mp3_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(wav_path), "-b:a", bitrate, str(mp3_path)],
        check=True,
    )


# ---------------------------------------------------------------------------
# DSP Primitives: RMS normalization, Bass-Swap Crossover, Limiter, Tempo Warp
# ---------------------------------------------------------------------------

def rms_db(audio: np.ndarray) -> float:
    if audio.size == 0:
        return -120.0
    val = float(np.sqrt(np.mean(np.square(audio.astype(np.float64)))))
    return 20.0 * math.log10(max(val, 1e-9))


def peak_db(audio: np.ndarray) -> float:
    if audio.size == 0:
        return -120.0
    val = float(np.max(np.abs(audio)))
    return 20.0 * math.log10(max(val, 1e-9))


def compute_level_gain(full: np.ndarray, target_rms_db: float = TARGET_RMS_DB,
                       max_gain_db: float = MAX_GAIN_DB) -> float:
    """Return a gentle linear gain factor bringing segment RMS toward target_rms_db."""
    cur = rms_db(full)
    if cur < -55.0:
        return 1.0
    delta = max(-max_gain_db, min(max_gain_db, target_rms_db - cur))
    return 10.0 ** (delta / 20.0)


def split_low_high(audio: np.ndarray, cutoff_hz: float = 160.0,
                   sample_rate: int = RATE) -> tuple[np.ndarray, np.ndarray]:
    """Zero-phase 4th-order Butterworth crossover: returns (low, high) summing to audio."""
    if len(audio) < 32:
        return np.zeros_like(audio), audio.copy()
    nyq = 0.5 * sample_rate
    norm = max(0.001, min(0.45, cutoff_hz / nyq))
    sos_lp = signal.butter(4, norm, btype="lowpass", output="sos")
    low = signal.sosfiltfilt(sos_lp, audio.astype(np.float64), axis=0).astype(np.float32)
    high = (audio - low).astype(np.float32)
    return low, high


def soft_limit(audio: np.ndarray, ceiling_db: float = LIMITER_CEILING_DB) -> np.ndarray:
    """Transparent soft-knee peak limiter guaranteeing peak <= ceiling_db with zero hard clips."""
    ceiling = 10.0 ** (ceiling_db / 20.0)
    knee_start = ceiling * 0.80
    out = audio.astype(np.float64, copy=True)
    mag = np.max(np.abs(out), axis=1)
    over = mag > knee_start
    if np.any(over):
        excess = mag[over] - knee_start
        headroom = ceiling - knee_start
        # Smooth tanh compression into [knee_start, ceiling]
        target = knee_start + headroom * np.tanh(excess / headroom)
        scale = target / np.maximum(mag[over], 1e-12)
        out[over] *= scale[:, None]
    np.clip(out, -ceiling, ceiling, out=out)
    return out.astype(np.float32)


def time_stretch_rubberband(audio: np.ndarray, target_samples: int,
                            sample_rate: int = RATE) -> np.ndarray:
    """Pitch-preserving high-quality time-stretch to an exact sample length via ffmpeg rubberband.

    Uses crisp transient preservation and formant preservation so both vocals and drums
    stay punchy and natural across DJ tempo ramps.
    """
    src_samples = len(audio)
    if src_samples == 0 or target_samples <= 0:
        return np.zeros((max(0, target_samples), 2), dtype=np.float32)
    ratio = src_samples / float(target_samples)
    if abs(ratio - 1.0) < 0.0015:
        # Essentially locked tempo: pad or trim cleanly without running an unnecessary stretch.
        if src_samples >= target_samples:
            return audio[:target_samples].copy()
        out = np.zeros((target_samples, 2), dtype=np.float32)
        out[:src_samples] = audio
        return out

    # Rubberband tempo factor: >1.0 speeds up (shorter output), <1.0 slows down (longer output).
    tempo = max(0.5, min(2.0, ratio))
    with tempfile.TemporaryDirectory(prefix="oke-mix-rb-") as td:
        in_wav = Path(td) / "in.wav"
        out_wav = Path(td) / "out.wav"
        write_wav_float32(in_wav, audio, sample_rate)
        flt = (
            f"rubberband=tempo={tempo:.6f}:pitch=1.0"
            f":transients=crisp:detector=compound:phase=laminar:formant=preserved"
        )
        cmd = [
            "ffmpeg", "-y", "-v", "error", "-i", str(in_wav),
            "-af", flt, "-c:a", "pcm_f32le", "-ar", str(sample_rate), str(out_wav),
        ]
        res = subprocess.run(cmd, capture_output=True)
        if res.returncode != 0 or not out_wav.is_file():
            # Fallback to scipy resample only if rubberband fails on an edge-case short clip.
            stretched = signal.resample(audio, target_samples, axis=0).astype(np.float32)
            return stretched
        stretched, _ = read_wav_stereo(out_wav)

    if len(stretched) == target_samples:
        return stretched
    if len(stretched) > target_samples:
        return stretched[:target_samples].copy()
    out = np.zeros((target_samples, 2), dtype=np.float32)
    out[:len(stretched)] = stretched
    return out


def warp_bar_sequence(audio: np.ndarray, bar_times: list[float],
                      target_durations: list[float],
                      sample_rate: int = RATE) -> np.ndarray:
    """Warp `len(target_durations)` consecutive bars to exact sample-aligned target durations.

    Every bar k is extracted from its measured `[bar_times[k], bar_times[k+1]]` interval
    (with small 25 ms pre/post padding so Rubber Band has clean context at edges), stretched
    pitch-preservingly to exact `round(target_durations[k] * sample_rate)` samples, and
    assembled with 6 ms micro-overlap smoothing so bar boundaries have zero clicks and
    exact downbeat phase lock.
    """
    n_bars = len(target_durations)
    if n_bars == 0:
        return np.zeros((0, 2), dtype=np.float32)

    pad_s = 0.025
    seam = min(int(0.006 * sample_rate), 288)
    total_src = len(audio)
    chunks: list[np.ndarray] = []

    for k in range(n_bars):
        t0 = bar_times[k]
        t1 = bar_times[k + 1]
        src_dur = max(0.05, t1 - t0)
        tgt_dur = max(0.05, target_durations[k])
        tgt_len = max(1, int(round(tgt_dur * sample_rate)))

        s0 = max(0, int(round((t0 - pad_s) * sample_rate)))
        s1 = min(total_src, int(round((t1 + pad_s) * sample_rate)))
        pre_s = (int(round(t0 * sample_rate)) - s0) / sample_rate
        post_s = (s1 - int(round(t1 * sample_rate))) / sample_rate
        slice_audio = audio[s0:s1]
        if len(slice_audio) == 0:
            chunks.append(np.zeros((tgt_len, 2), dtype=np.float32))
            continue

        scale = tgt_dur / src_dur
        full_tgt_len = max(tgt_len, int(round((src_dur + pre_s + post_s) * scale * sample_rate)))
        warped_padded = time_stretch_rubberband(slice_audio, full_tgt_len, sample_rate)
        offset = int(round(pre_s * scale * sample_rate))
        offset = max(0, min(offset, max(0, len(warped_padded) - tgt_len)))
        bar_chunk = warped_padded[offset:offset + tgt_len]
        if len(bar_chunk) < tgt_len:
            padded = np.zeros((tgt_len, 2), dtype=np.float32)
            padded[:len(bar_chunk)] = bar_chunk
            bar_chunk = padded
        chunks.append(bar_chunk.copy())

    if len(chunks) == 1:
        return chunks[0]

    # Stitch chunks cleanly with tiny 6 ms boundary de-click smoothing without shifting downbeats.
    total_len = sum(len(c) for c in chunks)
    out = np.zeros((total_len, 2), dtype=np.float32)
    cursor = 0
    for idx, ch in enumerate(chunks):
        n = len(ch)
        if idx > 0 and seam > 0 and n > 2 * seam:
            # Smooth 6 ms across the seam using cosine micro-ramp against preceding boundary sample.
            prev_val = out[cursor - 1]
            ramp = 0.5 * (1.0 - np.cos(np.linspace(0.0, math.pi, seam, dtype=np.float32)))[:, None]
            ch = ch.copy()
            ch[:seam] = prev_val * (1.0 - ramp) + ch[:seam] * ramp
        out[cursor:cursor + n] = ch
        cursor += n
    return out


def effective_target_bpm(bpm_a: float, bpm_b: float, tempo_relation: str) -> float:
    """Resolve Song B's beat-matched target BPM according to direct/half/double-time relation."""
    if tempo_relation == "double_time":
        return bpm_b / 2.0
    if tempo_relation == "half_time":
        return bpm_b * 2.0
    return bpm_b


def compute_overlap_bars(feel: str, over_bars: int, tempo_relation: str,
                         bpm_a: float, bpm_b: float,
                         avail_a: int, avail_b: int) -> int:
    """Determine principled overlap length in bars given transition feel, BPM ratio, and headroom."""
    if tempo_relation == "reset":
        return 0
    if feel in ("splice", "arp_cut", "space_cut"):
        return 0

    bpm_b_eff = effective_target_bpm(bpm_a, bpm_b, tempo_relation)
    ratio = max(bpm_a, bpm_b_eff) / max(1e-6, min(bpm_a, bpm_b_eff))

    # If ratio exceeds comfortable Rubber Band range (> 1.24x even after half/double check),
    # treat as a clean downbeat energy-drop reset rather than distorting vocals.
    if ratio > 1.24:
        return 0

    # Keep at least 4 un-overlapped showcase bars on each side when possible.
    max_overlap = max(0, min(avail_a - 4, avail_b - 4))
    if max_overlap < 2:
        max_overlap = max(0, min(avail_a - 2, avail_b - 2))
    if max_overlap < 1:
        return 0

    if over_bars and over_bars > 0:
        desired = over_bars
    elif feel in ("cut", "sharp"):
        desired = 2 if ratio <= 1.05 else 4
    else:
        desired = 4

    # Clamp to even bar counts (2, 4, 6, 8) when >= 2 so phrases stay symmetrical.
    clamped = min(desired, max_overlap, 8)
    if clamped >= 2 and clamped % 2 == 1:
        clamped -= 1
    return clamped


def _fade_curve(length: int, start_u: float, end_u: float, fade_in: bool) -> np.ndarray:
    """Smooth raised-cosine gain envelope over normalized [0, 1] progress."""
    u = np.linspace(0.0, 1.0, length, dtype=np.float32)
    if end_u <= start_u:
        return (u >= start_u).astype(np.float32) if fade_in else (u < start_u).astype(np.float32)
    t = np.clip((u - start_u) / (end_u - start_u), 0.0, 1.0)
    ramp = 0.5 * (1.0 - np.cos(t * math.pi))
    return ramp if fade_in else (1.0 - ramp)


def _equal_power_pair(length: int) -> tuple[np.ndarray, np.ndarray]:
    u = np.linspace(0.0, 1.0, length, dtype=np.float32)
    return np.cos(u * (0.5 * math.pi)), np.sin(u * (0.5 * math.pi))


def _tail_wash(audio: np.ndarray, tail_samples: int, sample_rate: int = RATE) -> np.ndarray:
    """Create a brief, warm low-passed ambient release tail for intentional club resets."""
    if tail_samples <= 0 or len(audio) < 64:
        return np.zeros((max(0, tail_samples), 2), dtype=np.float32)
    grab = min(len(audio), max(int(0.25 * sample_rate), tail_samples))
    snippet = audio[-grab:].copy()
    # Gentle low-pass + multi-tap echo decay so the outgoing downbeat dissolves cleanly.
    nyq = 0.5 * sample_rate
    sos = signal.butter(2, min(0.4, 2400.0 / nyq), btype="lowpass", output="sos")
    warm = signal.sosfilt(sos, snippet.astype(np.float64), axis=0).astype(np.float32)
    out = np.zeros((tail_samples, 2), dtype=np.float32)
    taps = [(0, 0.55), (int(0.14 * sample_rate), 0.30), (int(0.29 * sample_rate), 0.16)]
    for delay, gain in taps:
        if delay >= tail_samples:
            continue
        take = min(len(warm), tail_samples - delay)
        out[delay:delay + take] += warm[-take:] * gain
    env = np.exp(-np.linspace(0.0, 5.5, tail_samples, dtype=np.float32))[:, None]
    return out * env


def stitch_transition(seg_a: BouncedSegment, seg_b: BouncedSegment,
                      *, feel: str = "ramp", over_bars: int = 4,
                      tempo_relation: str = "direct",
                      normalize: bool = True) -> TransitionResult:
    """Stitch `seg_a` into `seg_b` with beat-matched tempo ramping and stem-aware DJ crossfading."""
    gain_a = compute_level_gain(seg_a.full) if normalize else 1.0
    gain_b = compute_level_gain(seg_b.full) if normalize else 1.0

    bpm_a = seg_a.bpm
    bpm_b = seg_b.bpm
    bpm_b_eff = effective_target_bpm(bpm_a, bpm_b, tempo_relation)

    n_bars_a = seg_a.num_bars
    n_bars_b = seg_b.num_bars
    overlap = compute_overlap_bars(feel, over_bars, tempo_relation, bpm_a, bpm_b, n_bars_a, n_bars_b)

    # Slice exact bar-aligned regions from A and B.
    t_a_start = seg_a.bar_times[0]
    t_a_split = seg_a.bar_times[n_bars_a - overlap]
    t_a_end = seg_a.bar_times[n_bars_a]

    t_b_start = seg_b.bar_times[0]
    t_b_split = seg_b.bar_times[overlap]
    t_b_end = seg_b.bar_times[n_bars_b]

    def sl(arr: np.ndarray, t0: float, t1: float) -> np.ndarray:
        i0 = max(0, int(round(t0 * RATE)))
        i1 = min(len(arr), int(round(t1 * RATE)))
        return arr[i0:i1]

    # Pre-overlap body of A and post-overlap body of B (full native fidelity, untouched!).
    pre_a = (sl(seg_a.full, t_a_start, t_a_split) * gain_a).astype(np.float32)
    post_b = (sl(seg_b.full, t_b_split, t_b_end) * gain_b).astype(np.float32)

    if overlap == 0:
        # Zero-overlap barline modes:
        # - `splice` / `arp_cut`: sudden crisp downbeat melody/arp switch (no muddy crossfade!)
        # - `space_cut`: outgoing resolves cleanly on barline with 2 beats of stark open air before incoming enters
        # - `reset`: outgoing dissolves with brief warm ambient tail under incoming bar 1
        if feel in ("splice", "arp_cut"):
            xfade = min(int(0.012 * RATE), len(pre_a), len(post_b))
            if xfade > 2:
                fa, fb = _equal_power_pair(xfade)
                mid = pre_a[-xfade:] * fa[:, None] + post_b[:xfade] * fb[:, None]
                combined = np.vstack((pre_a[:-xfade], mid, post_b[xfade:]))
            else:
                combined = np.vstack((pre_a, post_b))
            ov_start = len(pre_a) / RATE
            ov_end = ov_start
        elif feel == "space_cut":
            beat_sec = 60.0 / max(40.0, bpm_a)
            gap_samples = int(round(2.0 * beat_sec * RATE))
            tail_samples = min(gap_samples, int(round(1.5 * beat_sec * RATE)))
            pre_clean = pre_a.copy()
            declick = min(int(0.018 * RATE), len(pre_clean))
            if declick > 2:
                pre_clean[-declick:] *= np.linspace(1.0, 0.0, declick, dtype=np.float32)[:, None]
            space = np.zeros((gap_samples, 2), dtype=np.float32)
            wash = _tail_wash(pre_a, tail_samples, RATE) * 0.42
            space[:len(wash)] = wash
            combined = np.vstack((pre_clean, space, post_b))
            ov_start = len(pre_clean) / RATE
            ov_end = (len(pre_clean) + gap_samples) / RATE
        else:
            # Clean downbeat energy reset: outgoing resolves on barline with brief warm wash
            # decaying gently underneath incoming bar 1 (zero dead air!).
            beat_sec = 60.0 / max(40.0, bpm_a)
            tail_samples = min(int(round(2.0 * beat_sec * RATE)), len(post_b))
            wash = _tail_wash(pre_a, tail_samples, RATE)
            # Tiny 10 ms de-click at the cut barline on pre_a end and post_b start.
            declick = min(int(0.010 * RATE), len(pre_a), len(post_b))
            pre_clean = pre_a.copy()
            post_clean = post_b.copy()
            if declick > 2:
                ramp_out = np.linspace(1.0, 0.0, declick, dtype=np.float32)[:, None]
                ramp_in = np.linspace(0.0, 1.0, declick, dtype=np.float32)[:, None]
                pre_clean[-declick:] *= ramp_out
                post_clean[:declick] *= ramp_in
            post_clean[:tail_samples] += wash
            combined = np.vstack((pre_clean, post_clean))
            ov_start = len(pre_clean) / RATE
            ov_end = (len(pre_clean) + tail_samples) / RATE
    else:
        # Beat-matched, tempo-ramped, stem-aware DJ overlap!
        # Smooth cosine tempo curve across the `overlap` bars from bpm_a -> bpm_b_eff.
        fracs = np.linspace(0.0, 1.0, overlap, dtype=np.float64)
        smooth = 0.5 * (1.0 - np.cos(fracs * math.pi))
        target_bpms = bpm_a + (bpm_b_eff - bpm_a) * smooth
        target_durs = [240.0 / float(b) for b in target_bpms]

        bars_a_ov = seg_a.bar_times[n_bars_a - overlap:n_bars_a + 1]
        bars_b_ov = seg_b.bar_times[0:overlap + 1]

        # Warp all 3 musical buses of A and B onto the EXACT same sample-locked bar grid!
        back_a = warp_bar_sequence(seg_a.backing * gain_a, bars_a_ov, target_durs, RATE)
        lead_a = warp_bar_sequence(seg_a.lead * gain_a, bars_a_ov, target_durs, RATE)
        chant_a = warp_bar_sequence(seg_a.chants * gain_a, bars_a_ov, target_durs, RATE)

        back_b = warp_bar_sequence(seg_b.backing * gain_b, bars_b_ov, target_durs, RATE)
        lead_b = warp_bar_sequence(seg_b.lead * gain_b, bars_b_ov, target_durs, RATE)
        chant_b = warp_bar_sequence(seg_b.chants * gain_b, bars_b_ov, target_durs, RATE)

        ov_len = min(len(back_a), len(back_b))
        back_a, lead_a, chant_a = back_a[:ov_len], lead_a[:ov_len], chant_a[:ov_len]
        back_b, lead_b, chant_b = back_b[:ov_len], lead_b[:ov_len], chant_b[:ov_len]

        # 1. Backing bus: DJ bass-swap! Split <160 Hz (kick/sub) vs >=160 Hz (hats/snare/body).
        #    Highs crossfade smoothly across the full overlap; lows swap cleanly at the midpoint
        #    downbeat (+/- 12% of overlap = ~1-2 beats) so kicks NEVER double-thump!
        low_a, high_a = split_low_high(back_a, cutoff_hz=160.0, sample_rate=RATE)
        low_b, high_b = split_low_high(back_b, cutoff_hz=160.0, sample_rate=RATE)
        eq_a, eq_b = _equal_power_pair(ov_len)
        low_out = _fade_curve(ov_len, 0.38, 0.52, fade_in=False)
        low_in = _fade_curve(ov_len, 0.48, 0.62, fade_in=True)
        backing_mix = (
            low_a * low_out[:, None]
            + low_b * low_in[:, None]
            + high_a * eq_a[:, None]
            + high_b * eq_b[:, None]
        )

        # 2. Lead vocal bus: NEVER collide two lead singers!
        #    Outgoing lead finishes in the first quarter; incoming lead opens in the back half.
        lead_out = _fade_curve(ov_len, 0.0, 0.28, fade_in=False)
        lead_in = _fade_curve(ov_len, 0.55, 0.80, fade_in=True)
        lead_mix = lead_a * lead_out[:, None] + lead_b * lead_in[:, None]

        # 3. Robot chant bus: carries continuously across the entire seam!
        chant_mix = chant_a * eq_a[:, None] + chant_b * eq_b[:, None]

        overlap_mix = (backing_mix + lead_mix + chant_mix).astype(np.float32)

        # Smooth 8 ms micro-seams entering and leaving the warped overlap so there are zero clicks.
        seam = min(int(0.008 * RATE), len(pre_a), len(overlap_mix), len(post_b))
        if seam > 2:
            ramp = 0.5 * (1.0 - np.cos(np.linspace(0.0, math.pi, seam, dtype=np.float32)))[:, None]
            overlap_mix[:seam] = pre_a[-seam:] * (1.0 - ramp) + overlap_mix[:seam] * ramp
            post_b = post_b.copy()
            post_b[:seam] = overlap_mix[-seam:] * (1.0 - ramp) + post_b[:seam] * ramp

        combined = np.vstack((pre_a, overlap_mix, post_b))
        ov_start = len(pre_a) / RATE
        ov_end = (len(pre_a) + len(overlap_mix)) / RATE

    # Apply subtle 15 ms edge fades on outer clip ends & transparent true-peak limiter.
    edge = min(int(0.015 * RATE), len(combined) // 4)
    if edge > 2:
        combined = combined.copy()
        combined[:edge] *= np.linspace(0.0, 1.0, edge, dtype=np.float32)[:, None]
        combined[-edge:] *= np.linspace(1.0, 0.0, edge, dtype=np.float32)[:, None]
    limited = soft_limit(combined, ceiling_db=LIMITER_CEILING_DB)

    return TransitionResult(
        source_id=seg_a.node_id,
        target_id=seg_b.node_id,
        source_title=seg_a.title,
        target_title=seg_b.title,
        feel=feel,
        tempo_relation=tempo_relation,
        bpm_a=round(bpm_a, 2),
        bpm_b=round(bpm_b, 2),
        bpm_b_eff=round(bpm_b_eff, 2),
        key_a=seg_a.key,
        key_b=seg_b.key,
        overlap_bars=overlap,
        audio=limited,
        overlap_start_sec=round(ov_start, 3),
        overlap_end_sec=round(ov_end, 3),
        total_sec=round(len(limited) / RATE, 3),
        peak_dbfs=round(peak_db(limited), 2),
        rms_dbfs=round(rms_db(limited), 2),
        sample_rate=RATE,
    )


def stitch_chain(segments: list[BouncedSegment],
                 edges: list[tuple[str, int, str]],
                 *, normalize: bool = True) -> tuple[np.ndarray, list[dict]]:
    """Chain a sequence of N segments with N-1 transitions into one unbroken continuous mix.

    `edges[i]` is `(feel, over_bars, tempo_relation)` between `segments[i]` and `segments[i+1]`.
    Returns `(mix_audio, chapter_markers)` where each marker records exact timestamps.
    """
    if not segments:
        return np.zeros((0, 2), dtype=np.float32), []
    if len(segments) == 1:
        g = compute_level_gain(segments[0].full) if normalize else 1.0
        audio = soft_limit(segments[0].full * g)
        return audio, [dict(
            index=1, node_id=segments[0].node_id, title=segments[0].title,
            bpm=round(segments[0].bpm, 2), key=segments[0].key,
            start_sec=0.0, end_sec=round(len(audio) / RATE, 3),
        )]

    assert len(edges) == len(segments) - 1
    gains = [compute_level_gain(s.full) if normalize else 1.0 for s in segments]

    # Precompute overlap bar count for every edge, ensuring sum of incoming + outgoing overlaps
    # on any middle node never exceeds that node's available bars (keep >= 4 solo bars!).
    overlaps: list[int] = []
    for i, (feel, over_bars, rel) in enumerate(edges):
        a, b = segments[i], segments[i + 1]
        ov = compute_overlap_bars(feel, over_bars, rel, a.bpm, b.bpm, a.num_bars, b.num_bars)
        overlaps.append(ov)
    for i in range(1, len(segments) - 1):
        in_ov = overlaps[i - 1]
        out_ov = overlaps[i]
        budget = max(0, segments[i].num_bars - 4)
        while in_ov + out_ov > budget and (in_ov > 0 or out_ov > 0):
            if out_ov >= in_ov and out_ov > 0:
                out_ov = max(0, out_ov - 2)
            elif in_ov > 0:
                in_ov = max(0, in_ov - 2)
        overlaps[i - 1] = in_ov
        overlaps[i] = out_ov

    def sl(arr: np.ndarray, t0: float, t1: float) -> np.ndarray:
        i0 = max(0, int(round(t0 * RATE)))
        i1 = min(len(arr), int(round(t1 * RATE)))
        return arr[i0:i1]

    pieces: list[np.ndarray] = []
    markers: list[dict] = []
    cursor_samples = 0

    for i, seg in enumerate(segments):
        in_ov = overlaps[i - 1] if i > 0 else 0
        out_ov = overlaps[i] if i < len(segments) - 1 else 0
        body_start_bar = in_ov
        body_end_bar = seg.num_bars - out_ov
        t0 = seg.bar_times[body_start_bar]
        t1 = seg.bar_times[body_end_bar]
        body = (sl(seg.full, t0, t1) * gains[i]).astype(np.float32)

        # Track start of this song's solo body (or overlap start if entered via overlap).
        song_start_sec = cursor_samples / RATE
        if i > 0 and overlaps[i - 1] > 0:
            # Back-date chapter start to the midpoint of the overlap where incoming kick landed.
            prev_ov_len = len(pieces[-1])
            song_start_sec = max(0.0, (cursor_samples - prev_ov_len // 2) / RATE)

        if pieces and body.size > 0:
            seam = min(int(0.008 * RATE), len(pieces[-1]), len(body))
            if seam > 2:
                ramp = 0.5 * (1.0 - np.cos(np.linspace(0.0, math.pi, seam, dtype=np.float32)))[:, None]
                body = body.copy()
                body[:seam] = pieces[-1][-seam:] * (1.0 - ramp) + body[:seam] * ramp
        pieces.append(body)
        cursor_samples += len(body)

        marker = dict(
            index=i + 1,
            node_id=seg.node_id,
            title=seg.title,
            bpm=round(seg.bpm, 2),
            key=seg.key,
            camelot=oke_graph.camelot_code(seg.key),
            bars=list(seg.bars),
            start_sec=round(song_start_sec, 3),
        )
        markers.append(marker)

        if i < len(segments) - 1:
            feel, _, rel = edges[i]
            ov = overlaps[i]
            nxt = segments[i + 1]
            bpm_a = seg.bpm
            bpm_b_eff = effective_target_bpm(bpm_a, nxt.bpm, rel)
            if ov == 0:
                if feel != "splice":
                    # Add warm ambient tail onto the start of the NEXT piece via pending wash.
                    beat_sec = 60.0 / max(40.0, bpm_a)
                    tail_samples = int(round(1.5 * beat_sec * RATE))
                    wash = _tail_wash(body, tail_samples, RATE)
                    # Blend wash directly into next body start (handled right after loop via tiny bridge
                    # OR overlap wash onto next song's opening without gap!).
                    declick = min(int(0.010 * RATE), len(body))
                    if declick > 2:
                        pieces[-1] = pieces[-1].copy()
                        pieces[-1][-declick:] *= np.linspace(1.0, 0.0, declick, dtype=np.float32)[:, None]
                    # Store wash on next segment's intro transparently by mutating nxt_full? No, keep pure:
                    # We'll apply pending_wash to the next piece cleanly below!
                    marker["_pending_wash"] = wash
                marker["transition_to"] = dict(
                    target_id=nxt.node_id, feel=feel, tempo_relation=rel,
                    overlap_bars=0, at_sec=round(cursor_samples / RATE, 3),
                )
            else:
                fracs = np.linspace(0.0, 1.0, ov, dtype=np.float64)
                smooth = 0.5 * (1.0 - np.cos(fracs * math.pi))
                target_bpms = bpm_a + (bpm_b_eff - bpm_a) * smooth
                target_durs = [240.0 / float(b) for b in target_bpms]

                bars_a_ov = seg.bar_times[seg.num_bars - ov:seg.num_bars + 1]
                bars_b_ov = nxt.bar_times[0:ov + 1]

                back_a = warp_bar_sequence(seg.backing * gains[i], bars_a_ov, target_durs, RATE)
                lead_a = warp_bar_sequence(seg.lead * gains[i], bars_a_ov, target_durs, RATE)
                chant_a = warp_bar_sequence(seg.chants * gains[i], bars_a_ov, target_durs, RATE)

                back_b = warp_bar_sequence(nxt.backing * gains[i + 1], bars_b_ov, target_durs, RATE)
                lead_b = warp_bar_sequence(nxt.lead * gains[i + 1], bars_b_ov, target_durs, RATE)
                chant_b = warp_bar_sequence(nxt.chants * gains[i + 1], bars_b_ov, target_durs, RATE)

                ov_len = min(len(back_a), len(back_b))
                back_a, lead_a, chant_a = back_a[:ov_len], lead_a[:ov_len], chant_a[:ov_len]
                back_b, lead_b, chant_b = back_b[:ov_len], lead_b[:ov_len], chant_b[:ov_len]

                low_a, high_a = split_low_high(back_a, cutoff_hz=160.0, sample_rate=RATE)
                low_b, high_b = split_low_high(back_b, cutoff_hz=160.0, sample_rate=RATE)
                eq_a, eq_b = _equal_power_pair(ov_len)
                low_out = _fade_curve(ov_len, 0.38, 0.52, fade_in=False)
                low_in = _fade_curve(ov_len, 0.48, 0.62, fade_in=True)
                backing_mix = (
                    low_a * low_out[:, None] + low_b * low_in[:, None]
                    + high_a * eq_a[:, None] + high_b * eq_b[:, None]
                )
                lead_out = _fade_curve(ov_len, 0.0, 0.28, fade_in=False)
                lead_in = _fade_curve(ov_len, 0.55, 0.80, fade_in=True)
                lead_mix = lead_a * lead_out[:, None] + lead_b * lead_in[:, None]
                chant_mix = chant_a * eq_a[:, None] + chant_b * eq_b[:, None]
                ov_mix = (backing_mix + lead_mix + chant_mix).astype(np.float32)

                seam = min(int(0.008 * RATE), len(pieces[-1]), len(ov_mix))
                if seam > 2:
                    ramp = 0.5 * (1.0 - np.cos(np.linspace(0.0, math.pi, seam, dtype=np.float32)))[:, None]
                    ov_mix[:seam] = pieces[-1][-seam:] * (1.0 - ramp) + ov_mix[:seam] * ramp

                ov_start_sec = cursor_samples / RATE
                pieces.append(ov_mix)
                cursor_samples += len(ov_mix)
                marker["transition_to"] = dict(
                    target_id=nxt.node_id, feel=feel, tempo_relation=rel,
                    overlap_bars=ov, start_sec=round(ov_start_sec, 3),
                    end_sec=round(cursor_samples / RATE, 3),
                )

    # Apply any pending reset washes cleanly onto the opening of the following piece.
    piece_idx = 0
    for i, m in enumerate(markers):
        wash = m.pop("_pending_wash", None)
        has_ov = bool(m.get("transition_to", {}).get("overlap_bars", 0))
        next_piece_idx = piece_idx + (2 if has_ov else 1)
        if wash is not None and next_piece_idx < len(pieces):
            nxt_p = pieces[next_piece_idx].copy()
            take = min(len(wash), len(nxt_p))
            nxt_p[:take] += wash[:take]
            pieces[next_piece_idx] = nxt_p
        piece_idx = next_piece_idx

    full_mix = np.vstack(pieces) if pieces else np.zeros((0, 2), dtype=np.float32)
    edge = min(int(0.020 * RATE), len(full_mix) // 4)
    if edge > 2:
        full_mix[:edge] *= np.linspace(0.0, 1.0, edge, dtype=np.float32)[:, None]
        full_mix[-edge:] *= np.linspace(1.0, 0.0, edge, dtype=np.float32)[:, None]
    limited = soft_limit(full_mix, ceiling_db=LIMITER_CEILING_DB)
    return limited, markers


# ---------------------------------------------------------------------------
# Real-Desk Bounce Wrapper with Content-Addressed Caching
# ---------------------------------------------------------------------------

def _bar_grid_from_report(report: dict, total_seconds: float) -> list[float]:
    """Build exact `[t_0, t_1, ..., t_N]` bar timestamps in seconds from `bounce.json`."""
    first, last = report["bars"]
    n_bars = last - first + 1
    marks = {int(m["bar"]): float(m["wav"]) for m in report.get("barTimes", [])}
    bar_times: list[float] = []
    # Infer median bar duration for any missing boundary mark (usually bar `last+1` = end of WAV).
    diffs = []
    sorted_bars = sorted(marks.items())
    for (b1, t1), (b2, t2) in zip(sorted_bars, sorted_bars[1:]):
        if b2 > b1:
            diffs.append((t2 - t1) / (b2 - b1))
    est_bar = float(np.median(diffs)) if diffs else (240.0 / max(40.0, float(report.get("bpm", 120.0))))

    for b in range(first, last + 2):
        if b in marks:
            bar_times.append(marks[b])
        elif b == first:
            bar_times.append(0.0)
        elif b == last + 1:
            bar_times.append(total_seconds)
        else:
            bar_times.append(min(total_seconds, bar_times[-1] + est_bar))
    return bar_times


def bounce_segment(oke_path: Path, node_id: str, title: str, key: str,
                   bars: tuple[int, int], *,
                   cache_dir: Path = DEFAULT_CACHE,
                   bounce_script: Path = DEFAULT_BOUNCE, two_player: bool = False) -> BouncedSegment:
    """Bounce `[bars[0]..bars[1]]` of `oke_path` through the real desk (with disk caching)."""
    oke_path = oke_path.resolve()
    text = oke_path.read_text(encoding="utf-8")
    mode = "duo:" if two_player else ""
    digest = hashlib.sha256(f"{mode}{oke_path}:{text}:{bars[0]}..{bars[1]}".encode()).hexdigest()[:16]
    out_dir = cache_dir / f"{node_id}_{bars[0]}-{bars[1]}_{digest}"
    report_path = out_dir / "bounce.json"

    if not report_path.is_file() or not (out_dir / "full.wav").is_file():
        out_dir.mkdir(parents=True, exist_ok=True)
        cmd = [str(bounce_script), str(oke_path), str(out_dir), "--bars", f"{bars[0]}..{bars[1]}"]
        if two_player:
            cmd.append("--two-player")
        env = dict(os.environ)
        env.setdefault("TMPDIR", "/mnt/storage/holmes-tmp")
        res = subprocess.run(cmd, env=env, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"bounce-oke failed for {oke_path.name} bars {bars[0]}..{bars[1]}:\n{res.stdout}\n{res.stderr}")

    report = json.loads(report_path.read_text(encoding="utf-8"))
    full, rate = read_wav_stereo(Path(report["files"]["full"]))
    n = len(full)
    backing = read_wav_stereo(Path(report["files"]["backing"]))[0][:n] if "backing" in report["files"] else np.zeros((n, 2), np.float32)
    lead = read_wav_stereo(Path(report["files"]["mic-A"]))[0][:n] if "mic-A" in report["files"] else np.zeros((n, 2), np.float32)
    chants = np.zeros((n, 2), dtype=np.float32)
    for mic in ("mic-B", "mic-C", "mic-D"):
        if mic in report["files"]:
            st = read_wav_stereo(Path(report["files"][mic]))[0]
            take = min(n, len(st))
            chants[:take] += st[:take]

    bar_times = _bar_grid_from_report(report, n / rate)
    return BouncedSegment(
        node_id=node_id,
        title=title,
        bpm=float(report["bpm"]),
        key=key,
        bars=(int(report["bars"][0]), int(report["bars"][1])),
        bar_times=bar_times,
        backing=backing,
        lead=lead,
        chants=chants,
        full=full,
        sample_rate=rate,
    )


def seam_bars_for_node(node_id: str, node_info: oke_graph.ResolvedNodeInfo,
                       role: str) -> tuple[int, int]:
    """Pick `(first_bar, last_bar)` for a node's `intro`, `outro`, or `medley` window."""
    if node_id in CURATED_SEAMS and role in CURATED_SEAMS[node_id]:
        return CURATED_SEAMS[node_id][role]
    # Principled fallback derived from hold bars / default phrase lengths.
    start = 2
    if node_info.hold_raw:
        import re
        if m := re.search(r"(\d+)\s*\.\.\s*(\d+)", node_info.hold_raw):
            start = max(1, int(m[1]))
    if role == "intro":
        return (start, start + 13)
    if role == "outro":
        return (start + 8, start + 19)
    return (start, start + 15)


# ---------------------------------------------------------------------------
# High-level Graph Runners (`--transitions` and `--mix`)
# ---------------------------------------------------------------------------

def render_variation_transitions(
    graph_path: Path,
    out_dir: Path,
    *,
    variation: str | None = None,
    extra_edges: list[tuple[str, str]] | None = None,
    library_root: Path = oke_graph.DEFAULT_LIBRARY,
    cache_dir: Path = DEFAULT_CACHE,
    bounce_script: Path = DEFAULT_BOUNCE,
    encode_mp3_files: bool = True,
    two_player: bool = False,
) -> list[dict]:
    """Render one standalone beat-matched preview segment per transition edge."""
    graph = oke_graph.load_graph(graph_path)
    lib = oke_graph.LibraryIndex(library_root)
    report = oke_graph.audit_graph(graph, lib)
    resolved = oke_graph.resolve_path(report, variation=variation)

    edge_pairs: list[tuple[str, str, oke_graph.EdgeSpec, str]] = []
    seen: set[tuple[str, str]] = set()
    for i in range(len(resolved.steps) - 1):
        a_id = resolved.steps[i].node_id
        b_id = resolved.steps[i + 1].node_id
        edge = resolved.steps[i + 1].edge_from_prev
        if edge is not None and (a_id, b_id) not in seen:
            seen.add((a_id, b_id))
            edge_pairs.append((a_id, b_id, edge, "main"))

    if extra_edges:
        for a_id, b_id in extra_edges:
            if (a_id, b_id) in seen or a_id not in graph.nodes:
                continue
            edge = next((e for e in graph.edges if e.source == a_id and e.target == b_id), None)
            if edge is not None:
                seen.add((a_id, b_id))
                edge_pairs.append((a_id, b_id, edge, "fork"))

    out_dir.mkdir(parents=True, exist_ok=True)
    manifest: list[dict] = []
    base_dir = graph_path.resolve().parent

    main_idx = 0
    fork_idx = 0
    for a_id, b_id, edge, group in edge_pairs:
        info_a = report.nodes[a_id]
        info_b = report.nodes[b_id]
        path_a = (base_dir / graph.nodes[a_id].use).resolve()
        path_b = (base_dir / graph.nodes[b_id].use).resolve()

        bars_a = seam_bars_for_node(a_id, info_a, "outro")
        bars_b = seam_bars_for_node(b_id, info_b, "intro")

        title_a = info_a.song_title or info_a.label or a_id
        title_b = info_b.song_title or info_b.label or b_id
        seg_a = bounce_segment(path_a, a_id, title_a, info_a.key or "", bars_a,
                               cache_dir=cache_dir, bounce_script=bounce_script, two_player=two_player)
        seg_b = bounce_segment(path_b, b_id, title_b, info_b.key or "", bars_b,
                               cache_dir=cache_dir, bounce_script=bounce_script, two_player=two_player)

        rel = edge.tempo_relation or oke_graph.tempo_comparison(seg_a.bpm, seg_b.bpm)[2]
        result = stitch_transition(
            seg_a, seg_b,
            feel=edge.feel,
            over_bars=edge.over_bars,
            tempo_relation=rel,
        )

        if group == "main":
            main_idx += 1
            slug = f"T{main_idx:02d}_{a_id}_to_{b_id}"
        else:
            fork_idx += 1
            slug = f"F{fork_idx:02d}_{a_id}_to_{b_id}"

        wav_path = out_dir / f"{slug}.wav"
        write_wav_float32(wav_path, result.audio, result.sample_rate)
        audio_file = wav_path.name
        if encode_mp3_files:
            mp3_path = out_dir / f"{slug}.mp3"
            encode_mp3(wav_path, mp3_path)
            wav_path.unlink()
            audio_file = mp3_path.name

        steps_cam, rel_cam = oke_graph.harmonic_distance(info_a.key, info_b.key)
        entry = dict(
            slug=slug,
            group=group,
            file=audio_file,
            source_id=a_id,
            target_id=b_id,
            source_title=title_a,
            target_title=title_b,
            source_bars=list(bars_a),
            target_bars=list(bars_b),
            feel=result.feel,
            tempo_relation=result.tempo_relation,
            bpm_a=result.bpm_a,
            bpm_b=result.bpm_b,
            bpm_b_eff=result.bpm_b_eff,
            key_a=info_a.key or "",
            key_b=info_b.key or "",
            camelot_a=oke_graph.camelot_code(info_a.key),
            camelot_b=oke_graph.camelot_code(info_b.key),
            camelot_steps=steps_cam,
            harmonic_relation=rel_cam,
            overlap_bars=result.overlap_bars,
            overlap_start_sec=result.overlap_start_sec,
            overlap_end_sec=result.overlap_end_sec,
            total_sec=result.total_sec,
            peak_dbfs=result.peak_dbfs,
            rms_dbfs=result.rms_dbfs,
            label=edge.label,
        )
        manifest.append(entry)
        print(
            f"[{slug}] {title_a} ({result.bpm_a}) -> {title_b} ({result.bpm_b}) | "
            f"{result.feel}/{result.tempo_relation} ov={result.overlap_bars}b | "
            f"{result.total_sec:.1f}s peak={result.peak_dbfs:.1f}dB rms={result.rms_dbfs:.1f}dB",
            flush=True,
        )

    (out_dir / "transitions.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    return manifest


def render_continuous_mix(
    graph_path: Path,
    out_dir: Path,
    *,
    variation: str | None = None,
    library_root: Path = oke_graph.DEFAULT_LIBRARY,
    cache_dir: Path = DEFAULT_CACHE,
    bounce_script: Path = DEFAULT_BOUNCE,
    encode_mp3_files: bool = True,
    two_player: bool = False,
) -> dict:
    """Render one unbroken continuous preview mix chaining every chapter in `variation`."""
    graph = oke_graph.load_graph(graph_path)
    lib = oke_graph.LibraryIndex(library_root)
    report = oke_graph.audit_graph(graph, lib)
    resolved = oke_graph.resolve_path(report, variation=variation)

    out_dir.mkdir(parents=True, exist_ok=True)
    base_dir = graph_path.resolve().parent

    segments: list[BouncedSegment] = []
    edges: list[tuple[str, int, str]] = []
    for i, st in enumerate(resolved.steps):
        nid = st.node_id
        info = report.nodes[nid]
        oke_path = (base_dir / graph.nodes[nid].use).resolve()
        bars = seam_bars_for_node(nid, info, "medley")
        title = info.song_title or info.label or nid
        seg = bounce_segment(oke_path, nid, title, info.key or "", bars,
                             cache_dir=cache_dir, bounce_script=bounce_script, two_player=two_player)
        segments.append(seg)
        if i > 0:
            e = st.edge_from_prev
            rel = (e.tempo_relation if e and e.tempo_relation
                   else oke_graph.tempo_comparison(segments[-2].bpm, seg.bpm)[2])
            edges.append((e.feel if e else "ramp", e.over_bars if e else 4, rel))

    audio, markers = stitch_chain(segments, edges)
    name = f"{variation or 'default'}_continuous_mix"
    wav_path = out_dir / f"{name}.wav"
    write_wav_float32(wav_path, audio, RATE)
    audio_file = wav_path.name
    if encode_mp3_files:
        mp3_path = out_dir / f"{name}.mp3"
        encode_mp3(wav_path, mp3_path)
        wav_path.unlink()
        audio_file = mp3_path.name

    summary = dict(
        variation=variation or "default",
        file=audio_file,
        total_sec=round(len(audio) / RATE, 3),
        peak_dbfs=round(peak_db(audio), 2),
        rms_dbfs=round(rms_db(audio), 2),
        chapters=markers,
    )
    (out_dir / f"{name}.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    print(
        f"[MIX {name}] {len(markers)} chapters | {summary['total_sec']:.1f}s | "
        f"peak={summary['peak_dbfs']:.1f}dB rms={summary['rms_dbfs']:.1f}dB -> {out_dir / audio_file}",
        flush=True,
    )
    return summary


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Render beat-matched continuous mixes and transition previews from an .oke graph.")
    ap.add_argument("graph", type=Path, help="Path to .graph.oke file")
    ap.add_argument("output", type=Path, help="Output directory")
    ap.add_argument("--variation", default="mainline_classic", help="Named variation to resolve (default: mainline_classic)")
    ap.add_argument("--transitions", action="store_true", help="Render standalone short preview segment per transition")
    ap.add_argument("--two-player", action="store_true", help="Use the desk’s Red and Blue arrangement for every segment")
    ap.add_argument("--mix", action="store_true", help="Render single unbroken continuous preview mix")
    ap.add_argument("--extra-edge", action="append", default=[], help="Additional fork edge as SOURCE:TARGET")
    ap.add_argument("--cache", type=Path, default=DEFAULT_CACHE, help="Bounce cache directory")
    ap.add_argument("--wav-only", action="store_true", help="Keep float32 WAV instead of encoding MP3")
    args = ap.parse_args(argv)

    if not args.transitions and not args.mix:
        args.transitions = True
        args.mix = True

    extra_edges: list[tuple[str, str]] = []
    for spec in args.extra_edge:
        if ":" not in spec:
            ap.error(f"--extra-edge expects SOURCE:TARGET, got {spec!r}")
        a, b = spec.split(":", 1)
        extra_edges.append((a.strip(), b.strip()))

    if args.transitions:
        render_variation_transitions(
            args.graph, args.output, variation=args.variation,
            extra_edges=extra_edges, cache_dir=args.cache,
            encode_mp3_files=not args.wav_only, two_player=args.two_player,
        )
    if args.mix:
        render_continuous_mix(
            args.graph, args.output, variation=args.variation,
            cache_dir=args.cache, encode_mp3_files=not args.wav_only, two_player=args.two_player,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
