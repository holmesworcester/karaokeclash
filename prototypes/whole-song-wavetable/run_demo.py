"""Batch runner for Option B: Whole-Song Wavetable / Harmonic+Residual Resynthesis.

Supports split GPU + CPU phases so the Radeon 8060S GPU lock is held ONLY during
fast GPU analysis/synthesis (~4-8s per clip), while ffmpeg MP3 encoding and HTML
generation run cleanly on CPU outside the GPU lock.

Usage:
  # Phase 1 (wrap in gpu_run.sh): analyze & render PCM WAVs + result.json
  python run_demo.py --clip we-found-love-intro --gpu-only
  # Phase 2 (CPU only, no GPU lock): encode MP3s & refresh Tailscale review page
  python run_demo.py --clip we-found-love-intro --encode-only
  # Or both in one step:
  python run_demo.py --clip we-found-love-intro
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import math
from pathlib import Path
import subprocess
import sys
import time
import wave
import numpy as np
import torch

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analyzer import analyze_whole_song, load_audio_stereo, save_wavetable
from synth_engine import SynthKnobs, get_showcase_presets, render_whole_song

SONGS_DIR = Path("/mnt/storage/holmes-karaoke/Karaoke/Songs")
OUT_ROOT = Path("/mnt/storage/holmes-karaoke/tracks/whole-song-wavetable")


@dataclass(frozen=True)
class ClipSpec:
    clip_id: str
    title: str
    artist: str
    song_dir: str
    backing: str
    drums: str
    vocals: str
    t0: float
    dur: float
    vocal_gain: float = 1.0
    fallback_bpm: float = 120.0
    note: str = ""


CLIPS: list[ClipSpec] = [
    ClipSpec(
        clip_id="we-found-love-intro",
        title="We Found Love (Intro)",
        artist="Rihanna & Calvin Harris",
        song_dir="Rihanna & Calvin Harris — We Found Love",
        backing="backing.wv",
        drums="drums.wv",
        vocals="mdx-karaoke2-c5c67e3fc34f11dd185c81746f4bf1a49c245de00e4d144b2beeb3c020b353c6/lead.flac",
        t0=0.0,
        dur=28.0,
        vocal_gain=1.0,
        fallback_bpm=128.0,
        note="Iconic electro-pop synth chords + vocal lead intro",
    ),
    ClipSpec(
        clip_id="we-found-love-build-drop",
        title="We Found Love (Build & Drop)",
        artist="Rihanna & Calvin Harris",
        song_dir="Rihanna & Calvin Harris — We Found Love",
        backing="backing.wv",
        drums="drums.wv",
        vocals="mdx-karaoke2-c5c67e3fc34f11dd185c81746f4bf1a49c245de00e4d144b2beeb3c020b353c6/lead.flac",
        t0=48.0,
        dur=36.0,
        vocal_gain=1.0,
        fallback_bpm=128.0,
        note="Dense EDM riser, sidechained supersaw drop & four-on-the-floor kick",
    ),
    ClipSpec(
        clip_id="sweet-dreams-intro",
        title="Sweet Dreams (Intro)",
        artist="Eurythmics",
        song_dir="Eurythmics — Sweet Dreams",
        backing="backing.wav",
        drums="drums.wav",
        vocals="cuts/1/Sweet Dreams - Guide.m4a",
        t0=0.0,
        dur=32.0,
        vocal_gain=2.2,
        fallback_bpm=126.0,
        note="Classic Oberheim/Juno analog sequenced arpeggio & synth bass",
    ),
    ClipSpec(
        clip_id="let-us-dance-dx7",
        title="Let Us Dance (DX7)",
        artist="Beverly Glenn-Copeland",
        song_dir="Beverly Glenn-Copeland — Let Us Dance",
        backing="backing.wv",
        drums="drums.wv",
        vocals="guide.wv",
        t0=6.0,
        dur=36.0,
        vocal_gain=1.0,
        fallback_bpm=122.0,
        note="1986 Keyboard Fantasies Yamaha DX7 FM synth pads & arps",
    ),
    ClipSpec(
        clip_id="no-scrubs-pluck",
        title="No Scrubs (Pluck Stress Test)",
        artist="TLC",
        song_dir="TLC — No Scrubs",
        backing="backing.wv",
        drums="drums.wv",
        vocals="guide.wv",
        t0=0.0,
        dur=32.0,
        vocal_gain=1.0,
        fallback_bpm=93.0,
        note="Non-synth stress test: organic harpsichord / acoustic guitar plucks + R&B groove",
    ),
]

CLIP_MAP = {c.clip_id: c for c in CLIPS}

# Multi-resolution 3-pass config:
# Pass 1 (4096 low-mid <= 1200 Hz) resolves tight bass/chord intervals cleanly,
# Passes 2 & 3 (2048 full-band) capture remaining harmonies, stereo unison & crisp attacks.
DEFAULT_PASS_CONFIGS = [
    {"k_peaks": 32, "n_fft": 4096, "min_hz": 35.0, "max_hz": 1200.0, "rel_db": -58.0},
    {"k_peaks": 56, "n_fft": 2048, "min_hz": 35.0, "max_hz": 14500.0, "rel_db": -58.0},
    {"k_peaks": 40, "n_fft": 2048, "min_hz": 35.0, "max_hz": 14500.0, "rel_db": -54.0},
]


def soft_limit(x: np.ndarray, ceil: float = 0.96) -> np.ndarray:
    peak = float(np.max(np.abs(x)))
    if peak <= ceil:
        return x.astype(np.float32, copy=False)
    return (ceil * np.tanh(x / ceil)).astype(np.float32)


def write_wav_pcm16(path: Path, stereo: np.ndarray, sr: int = 44100) -> None:
    """Write stereo float32 [2, T] as zero-delay 16-bit PCM WAV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    x = np.clip(stereo, -1.0, 1.0)
    interleaved = np.empty(x.shape[1] * 2, dtype=np.int16)
    interleaved[0::2] = np.round(x[0] * 32767.0).astype(np.int16)
    interleaved[1::2] = np.round(x[1] * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(interleaved.tobytes())


def encode_wav_to_mp3(wav_path: Path, mp3_path: Path, bitrate: str = "192k") -> None:
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-i", str(wav_path),
        "-codec:a", "libmp3lame", "-b:a", bitrate,
        str(mp3_path),
    ]
    subprocess.check_call(cmd)


def audio_metrics(stereo: np.ndarray, sr: int = 44100) -> dict:
    rms = float(np.sqrt(np.mean(stereo ** 2) + 1e-12))
    rms_db = 20.0 * math.log10(rms + 1e-12)
    peak = float(np.max(np.abs(stereo)))
    mid = 0.5 * (stereo[0] + stereo[1])
    side = 0.5 * (stereo[0] - stereo[1])
    sm_ratio = float(np.sqrt(np.mean(side ** 2) + 1e-12) / (np.sqrt(np.mean(mid ** 2) + 1e-12)))
    # Spectral centroid over whole clip (using FFT on mono)
    n_fft = min(len(mid), 1 << 18)
    win = np.hanning(n_fft).astype(np.float32)
    # Average 4 evenly spaced windows for stable centroid
    starts = np.linspace(0, max(0, len(mid) - n_fft), num=4, dtype=int)
    mag_acc = np.zeros(n_fft // 2 + 1, dtype=np.float64)
    for s in starts:
        seg = mid[s : s + n_fft]
        if len(seg) < n_fft:
            seg = np.pad(seg, (0, n_fft - len(seg)))
        mag_acc += np.abs(np.fft.rfft(seg * win))
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sr)
    centroid_hz = float(np.sum(freqs * mag_acc) / (np.sum(mag_acc) + 1e-12))
    return {
        "rms_db": round(rms_db, 2),
        "peak": round(peak, 4),
        "stereo_width_sm": round(sm_ratio, 3),
        "centroid_hz": round(centroid_hz, 1),
    }


def snr_db(ref: np.ndarray, est: np.ndarray) -> float:
    sig = float(np.sum(ref.astype(np.float64) ** 2)) + 1e-18
    err = float(np.sum((ref.astype(np.float64) - est.astype(np.float64)) ** 2)) + 1e-18
    return 10.0 * math.log10(sig / err)


def run_clip_gpu(spec: ClipSpec, sr: int = 44100) -> dict:
    """Phase 1 (GPU): analyze melodic stem, synthesize all presets, save staging WAVs + result.json."""
    clip_dir = OUT_ROOT / spec.clip_id
    stage_dir = clip_dir / "_stage"
    clip_dir.mkdir(parents=True, exist_ok=True)
    stage_dir.mkdir(parents=True, exist_ok=True)

    song_path = SONGS_DIR / spec.song_dir
    backing = load_audio_stereo(song_path / spec.backing, sr=sr, t0=spec.t0, dur=spec.dur)
    drums = load_audio_stereo(song_path / spec.drums, sr=sr, t0=spec.t0, dur=spec.dur)
    vocals_raw = load_audio_stereo(song_path / spec.vocals, sr=sr, t0=spec.t0, dur=spec.dur)
    vocals = (vocals_raw * spec.vocal_gain).astype(np.float32)
    orig_melodic = (backing - drums).astype(np.float32)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    wt = analyze_whole_song(
        orig_melodic,
        drums_stereo=drums,
        sr=sr,
        hop=256,
        pass_configs=DEFAULT_PASS_CONFIGS,
        fallback_bpm=spec.fallback_bpm,
        device=device,
    )
    save_wavetable(wt, clip_dir / "wavetable.pt")

    # Neutral synthesis check (exact bit-for-bit identity!)
    neutral_melodic = render_whole_song(wt, SynthKnobs()).cpu().numpy()
    neutral_snr = snr_db(orig_melodic, neutral_melodic)
    tonal_only = wt.tonal_neutral.cpu().numpy()
    residual_only = wt.residual.cpu().numpy()

    # Permanent zero-delay PCM WAVs for live WebAudio playground
    write_wav_pcm16(clip_dir / "tonal_only.wav", soft_limit(tonal_only, 0.98), sr=sr)
    write_wav_pcm16(clip_dir / "residual_only.wav", soft_limit(residual_only, 0.98), sr=sr)
    write_wav_pcm16(clip_dir / "drums_only.wav", soft_limit(drums, 0.98), sr=sr)
    write_wav_pcm16(clip_dir / "vocal_only.wav", soft_limit(vocals, 0.98), sr=sr)

    # Staging WAVs for MP3 encoding (cleaned up in CPU phase)
    def save_pair(tag: str, mel: np.ndarray) -> None:
        write_wav_pcm16(stage_dir / f"{tag}_melodic.wav", soft_limit(mel, 0.96), sr=sr)
        full = soft_limit(mel + drums + vocals, 0.96)
        write_wav_pcm16(stage_dir / f"{tag}_full.wav", full, sr=sr)

    save_pair("orig", orig_melodic)
    save_pair("neutral", neutral_melodic)
    write_wav_pcm16(stage_dir / "tonal_only_full.wav", soft_limit(tonal_only + drums + vocals, 0.96), sr=sr)

    # Render all 6 showcase synth worlds on GPU
    t_r0 = time.perf_counter()
    presets_meta: dict[str, dict] = {}
    for knobs in get_showcase_presets():
        tp0 = time.perf_counter()
        y = render_whole_song(wt, knobs).cpu().numpy()
        render_ms = (time.perf_counter() - tp0) * 1000.0
        save_pair(knobs.name, y)
        m = audio_metrics(y, sr=sr)
        m["render_ms"] = round(render_ms, 1)
        m["description"] = knobs.description
        m["knobs"] = knobs.to_dict()
        presets_meta[knobs.name] = m
    total_render_s = time.perf_counter() - t_r0

    # Measure average active partial track length across passes
    run_lens = []
    pass_summary = []
    for i, tp in enumerate(wt.passes):
        act = tp.active.cpu().numpy()
        active_per_frame = float(act.sum(axis=0).mean())
        # Count contiguous runs per slot
        padded = np.pad(act.astype(np.int8), ((0, 0), (1, 1)), mode="constant")
        diff = np.diff(padded, axis=1)
        starts = np.where(diff == 1)
        ends = np.where(diff == -1)
        lens = ends[1] - starts[1]
        if len(lens) > 0:
            run_lens.append(float(np.mean(lens)))
        pass_summary.append({
            "pass_idx": i,
            "n_fft": DEFAULT_PASS_CONFIGS[i]["n_fft"],
            "k_peaks": DEFAULT_PASS_CONFIGS[i]["k_peaks"],
            "avg_active_partials": round(active_per_frame, 1),
            "avg_track_frames": round(float(np.mean(lens)) if len(lens) > 0 else 0.0, 1),
        })

    result = {
        "clip_id": spec.clip_id,
        "title": spec.title,
        "artist": spec.artist,
        "note": spec.note,
        "t0": spec.t0,
        "dur": spec.dur,
        "sr": sr,
        "vocal_gain": spec.vocal_gain,
        "bpm": wt.bpm,
        "tonal_capture_pct": wt.tonal_capture_pct,
        "residual_energy_pct": wt.residual_energy_pct,
        "neutral_snr_db": round(min(neutral_snr, 200.0), 2),
        "num_onsets": int(len(wt.onset_peaks_s)),
        "onsets_per_sec": round(len(wt.onset_peaks_s) / max(1e-3, spec.dur), 2),
        "analysis_time_s": wt.analysis_time_s,
        "render_time_s": round(total_render_s, 2),
        "avg_track_frames": round(float(np.mean(run_lens)) if run_lens else 0.0, 1),
        "pass_summary": pass_summary,
        "orig_melodic_stats": audio_metrics(orig_melodic, sr=sr),
        "tonal_only_stats": audio_metrics(tonal_only, sr=sr),
        "residual_only_stats": audio_metrics(residual_only, sr=sr),
        "presets": presets_meta,
    }
    (clip_dir / "result.json").write_text(json.dumps(result, indent=2))
    print(
        f"[GPU DONE] {spec.clip_id}: tonal_capture={wt.tonal_capture_pct:.2f}% "
        f"neutral_snr={result['neutral_snr_db']:.1f} dB bpm={wt.bpm:.2f} "
        f"onsets={len(wt.onset_peaks_s)} ({result['onsets_per_sec']}/s) "
        f"analysis={wt.analysis_time_s:.2f}s render6={total_render_s:.2f}s"
    )
    return result


def encode_clip_cpu(spec: ClipSpec) -> None:
    """Phase 2 (CPU): encode staging & stem WAVs to MP3s and remove staging WAVs."""
    clip_dir = OUT_ROOT / spec.clip_id
    stage_dir = clip_dir / "_stage"
    t0 = time.perf_counter()

    # Encode permanent stem WAVs to MP3 for the A/B player
    encode_wav_to_mp3(clip_dir / "tonal_only.wav", clip_dir / "tonal_only.mp3")
    encode_wav_to_mp3(clip_dir / "residual_only.wav", clip_dir / "residual_only.mp3")

    # Encode all staged melodic + full WAVs to MP3 and delete staging WAVs
    if stage_dir.exists():
        for wav_file in sorted(stage_dir.glob("*.wav")):
            mp3_file = clip_dir / f"{wav_file.stem}.mp3"
            encode_wav_to_mp3(wav_file, mp3_file)
            wav_file.unlink()
        try:
            stage_dir.rmdir()
        except OSError:
            pass
    print(f"[CPU MP3 DONE] {spec.clip_id}: encoded all MP3s in {time.perf_counter() - t0:.1f}s")


def cache_wavetable_gpu(spec: ClipSpec, sr: int = 44100) -> None:
    """Fast GPU pass: analyze melodic stem and save cached wavetable.pt only (~4s)."""
    clip_dir = OUT_ROOT / spec.clip_id
    clip_dir.mkdir(parents=True, exist_ok=True)
    song_path = SONGS_DIR / spec.song_dir
    backing = load_audio_stereo(song_path / spec.backing, sr=sr, t0=spec.t0, dur=spec.dur)
    drums = load_audio_stereo(song_path / spec.drums, sr=sr, t0=spec.t0, dur=spec.dur)
    orig_melodic = (backing - drums).astype(np.float32)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    wt = analyze_whole_song(
        orig_melodic,
        drums_stereo=drums,
        sr=sr,
        hop=256,
        pass_configs=DEFAULT_PASS_CONFIGS,
        fallback_bpm=spec.fallback_bpm,
        device=device,
    )
    wt_path = clip_dir / "wavetable.pt"
    save_wavetable(wt, wt_path)
    sz_mb = wt_path.stat().st_size / (1024 * 1024)
    print(
        f"[WT CACHE] {spec.clip_id}: saved {wt_path.name} ({sz_mb:.1f} MB) "
        f"tonal={wt.tonal_capture_pct:.2f}% bpm={wt.bpm:.2f} t={wt.analysis_time_s:.2f}s"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="Option B Whole-Song Wavetable benchmark runner")
    ap.add_argument("--clip", nargs="+", choices=list(CLIP_MAP.keys()), help="Clip ID(s) to process")
    ap.add_argument("--all", action="store_true", help="Process all 5 benchmark clips")
    ap.add_argument("--gpu-only", action="store_true", help="Run only GPU analysis/synthesis (write WAVs + result.json)")
    ap.add_argument("--encode-only", action="store_true", help="Run only CPU MP3 encoding (and refresh index.html)")
    ap.add_argument("--cache-wt-only", action="store_true", help="Analyze and save wavetable.pt cache only")
    args = ap.parse_args()

    selected = CLIPS if args.all else [CLIP_MAP[cid] for cid in (args.clip or [])]
    if not selected:
        ap.error("Specify --clip <id> ... or --all")

    if args.cache_wt_only:
        for spec in selected:
            cache_wavetable_gpu(spec)
        return

    for spec in selected:
        if not args.encode_only:
            run_clip_gpu(spec)
        if not args.gpu_only:
            encode_clip_cpu(spec)

    if not args.gpu_only:
        from build_review_page import build_page
        build_page()


if __name__ == "__main__":
    main()
