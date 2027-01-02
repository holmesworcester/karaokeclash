"""Cross-song Causal 808 sample carry & exact-gate percussive vocal chop engine.

Harvests real vocal slices from either:
  1. A live singer's beat-aligned TakeRing recording from an earlier song in the set
     (e.g. `Takes/Oasis — Wonderwall/.../Blue.wav` + `take.json`), OR
  2. Automatic fallback to the previous song's `guide.wv` + `analysis.json`.

Implements the exact-gate Skrillex A4 percussive chop renderer (`eg3-skrillex-A4`):
  - 100% DRY Antares AutoTune Advanced bounce (reverb=0%, double=0%) with +2.4 st bright
    throat on `"you're my · won · der"` dropping to -1.5 st hollow throat on beat-3 `"wall"`,
    F#4 on `"lights"`, and -3.5 st baritone D4 on low `"maybe / maybe"`.
  - Auto micro-latency alignment against the exact 5 ms open/break gate table measured
    from `Skrillex — With You, Friends (Long Drive)/guide.wav`.
  - 3 ms razor-edge hard gate BEFORE wide 3.2 s dark-mid vocal-ducked hall reverb.
  - Complex projection + vocal-band Wiener bleed stripping of `backing.wv` in Bars 1-16
    so zero residual original Skrillex chops bleed underneath.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, fftconvolve, istft, sosfilt, stft

SR = 48000
BAR0 = 0.124
BAR_SEC = 2.0

# Exact measured 5 ms open/close windows from original Long Drive guide.wav (seconds relative to bar start)
STEP_WINDOWS = (
    (0.005, 0.315, 1.00, 0.00, False),   # Block 1: "you're my" (310 ms)
    (0.505, 0.630, 1.22, 0.00, False),   # Block 2: "won-"      (125 ms)
    (0.755, 0.880, 1.22, 0.00, False),   # Block 3: "-der"      (125 ms)
    (1.005, 1.255, 1.08, 0.00, True),    # Block 4: "wall"      (250 ms, hollow dark beat-3)
)
BAR2_WINDOWS = (
    (1.255, 1.350, 1.18, +0.72, False),  # 95 ms razor stab R ("lights")
    (1.750, 1.850, 1.15, -0.72, False),  # 100 ms razor stab L ("lights")
)
LOW_WINDOWS = (
    (0.005, 0.505, 1.06, -0.04, False),  # Low hit 1 ("maybe", 500 ms)
    (0.755, 1.350, 1.12, +0.04, False),  # Low hit 2 ("maybe", 595 ms)
)
LOW_TRIPLE_PICKUP = (
    (1.505, 1.570, 1.16, +0.45, False),  # 65 ms stab s12
    (1.630, 1.695, 1.08, -0.45, False),  # 65 ms stab s13
    (1.755, 1.820, 1.02, +0.25, False),  # 65 ms stab s14
)

# Default ear-verified slice windows in `Oasis — Wonderwall/guide.wv` (seconds)
WONDERWALL_SLICE_WINDOWS = {
    "youremy": (102.790, 103.460),
    "won":     (103.470, 103.840),
    "der":     (103.840, 104.310),
    "wall":    (104.310, 105.250),
    "lights":  (72.260,  72.760),
    "maybe":   (88.350,  89.650),
}


def load_audio_f32(path: Path, dur: float | None = None, channels: int = 2) -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error"]
    if dur is not None:
        cmd += ["-t", f"{dur:.4f}"]
    cmd += ["-i", str(path), "-f", "f32le", "-acodec", "pcm_f32le", "-ar", str(SR), "-ac", str(channels), "pipe:1"]
    raw = subprocess.check_output(cmd)
    arr = np.frombuffer(raw, np.float32).copy()
    return arr.reshape(-1, channels) if channels > 1 else arr


def _read_pcm24_mono(wav_path: Path) -> np.ndarray:
    with wave.open(str(wav_path), "rb") as wf:
        sw = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())
    if sw == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3)
        w = np.zeros((len(b), 4), np.uint8)
        w[:, 1:] = b
        return (w.view("<i4").ravel() / float(2**31)).astype(np.float32)
    if sw == 2:
        return (np.frombuffer(raw, "<i2") / 32768.0).astype(np.float32)
    return load_audio_f32(wav_path, channels=1)


def harvest_live_or_guide_slices(
    source_song_dir: Path,
    takes_root: Path | None = None,
    mic_name: str = "Blue",
    slice_windows: dict[str, tuple[float, float]] | None = None,
) -> tuple[dict[str, np.ndarray], str]:
    """Harvest Wonderwall vocal slices from a live TakeRing recording if present and loud,
    otherwise fall back cleanly to `source_song_dir / 'guide.wv'`.

    Returns `(clips_dict, source_label)`.
    """
    windows = slice_windows or WONDERWALL_SLICE_WINDOWS
    max_t = max(t1 for _, t1 in windows.values()) + 2.0

    # 1. Check live Takes folder for a recent vocal take of the source song
    if takes_root and takes_root.is_dir():
        candidates = sorted(
            [p for p in takes_root.glob("*Wonderwall*/*") if (p / f"{mic_name}.wav").is_file() and (p / "take.json").is_file()],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for take_dir in candidates:
            try:
                info = json.loads((take_dir / "take.json").read_text())
                pos0 = float(info.get("position", 0.0))
                audio = _read_pcm24_mono(take_dir / f"{mic_name}.wav")
                dur_take = len(audio) / SR
                if pos0 <= min(t0 for t0, _ in windows.values()) and pos0 + dur_take >= max(t1 for _, t1 in windows.values()):
                    clips = {}
                    ok = True
                    for k, (t0, t1) in windows.items():
                        a = max(0, int((t0 - pos0) * SR))
                        b = min(len(audio), int((t1 - pos0) * SR))
                        seg = audio[a:b].copy()
                        if len(seg) < int(0.08 * SR) or float(np.sqrt(np.mean(seg**2))) < 0.008:
                            ok = False
                            break
                        clips[k] = seg
                    if ok:
                        return clips, f"live:{take_dir.name}/{mic_name}.wav"
            except (OSError, ValueError, KeyError, wave.Error):
                continue

    # 2. Clean fallback to source song's guide.wv
    guide_path = source_song_dir / "guide.wv"
    if not guide_path.is_file():
        guide_path = source_song_dir / "guide.wav"
    full = load_audio_f32(guide_path, dur=max_t, channels=1)
    clips = {
        k: full[int(t0 * SR) : int(t1 * SR)].copy()
        for k, (t0, t1) in windows.items()
    }
    return clips, f"guide:{guide_path.name}"


def rb_time_only(mono: np.ndarray, target_sec: float) -> np.ndarray:
    """Time-stretch ONLY (pitch=1.0 untouched) with slight tail pad for clean hard gating."""
    want = target_sec + 0.04
    tempo = float(np.clip((len(mono) / SR) / max(want, 0.08), 0.50, 4.4))
    inp = np.concatenate([np.zeros(int(0.015 * SR), np.float32), mono.astype(np.float32), np.zeros(int(0.08 * SR), np.float32)])
    af = f"rubberband=tempo={tempo:.4f}:pitch=1.0:formant=preserved:transients=crisp:detector=percussive:window=short:pitchq=consistency"
    p = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "pipe:0",
         "-af", af, "-f", "f32le", "-ar", str(SR), "-ac", "1", "pipe:1"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    )
    out = np.frombuffer(p.communicate(inp.tobytes())[0], np.float32).copy()
    assert p.returncode == 0
    lead = min(len(out) // 4, int((0.015 / max(tempo, 0.25)) * SR))
    out = out[lead:]
    pk = float(np.max(np.abs(out))) + 1e-9
    idx = np.where(np.abs(out) > pk * 0.04)[0]
    if len(idx):
        out = out[max(0, int(idx[0]) - int(0.002 * SR)) : min(len(out), int(idx[-1]) + int(0.012 * SR))]
    n = max(128, int(round(want * SR)))
    y = out[:n].copy() if len(out) >= n else np.pad(out, (0, n - len(out)))
    rms = float(np.sqrt(np.mean(y[: max(64, int(target_sec * SR))] ** 2))) + 1e-9
    return (y * (0.20 / rms)).astype(np.float32)


def build_exact_gate_masks(
    n_samples: int,
    step_bars: tuple[int, ...] = (0, 2, 4, 6, 8, 10, 12, 14),
    low_bars: tuple[int, ...] = (3, 7, 11, 15),
    triple_pickup_bars: tuple[int, ...] = (3, 7),
    bar2_idx: int = 1,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Build exact 3 ms razor-edge gate, stereo pan, and hollow beat-3 masks for Bars 1-16."""
    gate = np.zeros(n_samples, np.float32)
    pan = np.zeros(n_samples, np.float32)
    dark = np.zeros(n_samples, np.float32)
    edge = int(0.003 * SR)

    def open_win(t0: float, t1: float, gain: float, p: float, is_dark: bool) -> None:
        a = max(0, int(round(t0 * SR)))
        b = min(n_samples, int(round(t1 * SR)))
        if b <= a + 2 * edge:
            return
        w = np.full(b - a, gain, np.float32)
        w[:edge] *= np.linspace(0.0, 1.0, edge, dtype=np.float32)
        w[-edge:] *= np.linspace(1.0, 0.0, edge, dtype=np.float32)
        gate[a:b] = np.maximum(gate[a:b], w)
        pan[a:b] = p
        if is_dark:
            dark[a:b] = 1.0

    for bar in step_bars:
        tb = BAR0 + bar * BAR_SEC
        # Bars 7 & 15 sit slightly tucked (-2.5 dB) under the live singer's "You're my mom" hook!
        bar_scale = 0.75 if bar in (6, 14) else 1.0
        for dt0, dt1, g, p, dk in STEP_WINDOWS:
            open_win(tb + dt0, tb + dt1, g * bar_scale, p, dk)

    t2 = BAR0 + bar2_idx * BAR_SEC
    for dt0, dt1, g, p, dk in BAR2_WINDOWS:
        open_win(t2 + dt0, t2 + dt1, g, p, dk)

    for bar in low_bars:
        tb = BAR0 + bar * BAR_SEC
        for dt0, dt1, g, p, dk in LOW_WINDOWS:
            open_win(tb + dt0, tb + dt1, g, p, dk)
        if bar in triple_pickup_bars:
            for dt0, dt1, g, p, dk in LOW_TRIPLE_PICKUP:
                open_win(tb + dt0, tb + dt1, g, p, dk)

    return gate, pan, dark


def make_hall_ir(rt60: float = 3.2, predelay_ms: float = 34.0, seed: int = 19) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int((rt60 + 0.5) * SR)
    t = np.arange(n, dtype=np.float32) / SR
    dec = np.minimum(1.0, (t / 0.040) ** 1.4) * np.exp(-6.91 * t / rt60)
    c = rng.standard_normal(n).astype(np.float32)
    ir = np.stack([(0.42 * c + 0.91 * rng.standard_normal(n)) * dec,
                   (0.42 * c + 0.91 * rng.standard_normal(n)) * dec], axis=1).astype(np.float32)
    hp = butter(3, 520.0, btype="highpass", fs=SR, output="sos")
    lp = butter(3, 2500.0, btype="lowpass", fs=SR, output="sos")
    for ch in range(2):
        ir[:, ch] = sosfilt(lp, sosfilt(hp, ir[:, ch]))
    ir = np.vstack([np.zeros((int(predelay_ms * 0.001 * SR), 2), np.float32), ir])
    ir /= float(np.sqrt(np.sum(ir ** 2) / 2.0)) + 1e-9
    return ir


def apply_exact_gate_and_hall(
    dry_mono: np.ndarray,
    gate: np.ndarray,
    pan: np.ndarray,
    dark: np.ndarray,
    wet_hall: float = 0.25,
) -> np.ndarray:
    """Apply hard 3 ms gate + beat-3 hollow LPF BEFORE sending into post-gate 3.2 s wide hall."""
    n = len(dry_mono)
    dark_sig = sosfilt(butter(3, 1900.0, btype="lowpass", fs=SR, output="sos"), dry_mono).astype(np.float32)
    shaped = dry_mono * (1.0 - dark) + dark_sig * dark
    gated_mono = shaped * gate

    ang = (pan + 1.0) * 0.25 * math.pi
    dry_st = np.stack([
        gated_mono * np.cos(ang) * 1.414,
        gated_mono * np.sin(ang) * 1.414,
    ], axis=1).astype(np.float32)

    if wet_hall <= 0.0:
        return dry_st

    ir = make_hall_ir()
    hall = np.stack([
        fftconvolve(dry_st[:, 0], ir[:, 0], mode="full")[:n],
        fftconvolve(dry_st[:, 1], ir[:, 1], mode="full")[:n],
    ], axis=1).astype(np.float32)
    env_raw = np.abs(gated_mono)
    wn = int(0.045 * SR)
    env = fftconvolve(env_raw, np.ones(wn, np.float32) / wn, mode="same")[:n]
    norm = np.clip(env / (float(np.percentile(env, 98)) + 1e-9), 0.0, 1.0)
    duck = 1.0 - 0.50 * (norm ** 0.75)
    return (dry_st + wet_hall * hall * duck[:, None]).astype(np.float32)


def strip_intro_vocal_bleed(backing: np.ndarray, orig_guide: np.ndarray, stop_sec: float = 32.16) -> np.ndarray:
    """Remove residual Demucs vocal-chop bleed from Long Drive backing.wv during Bars 1-16 only."""
    n_cut = min(len(backing), len(orig_guide), int(stop_sec * SR))
    out = backing.copy()
    for ch in range(2):
        b = backing[:n_cut, ch].astype(np.float64)
        g = orig_guide[:n_cut, ch].astype(np.float64)
        f, _, B = stft(b, fs=SR, nperseg=2048, noverlap=1536)
        _, _, G = stft(g, fs=SR, nperseg=2048, noverlap=1536)
        band = ((f >= 260.0) & (f <= 5200.0)).astype(np.float64)[:, None]
        proj = np.sum(B * np.conj(G), axis=1, keepdims=True) / (np.sum(np.abs(G) ** 2, axis=1, keepdims=True) + 1e-9)
        Bs = B - band * proj * G
        g_pow = np.abs(G) ** 2
        b_pow = np.abs(Bs) ** 2 + 1e-12
        mask = 1.0 - band * np.clip(0.84 * g_pow / (g_pow + 0.32 * b_pow + 1e-9), 0.0, 0.90)
        _, cl = istft(Bs * mask, fs=SR, nperseg=2048, noverlap=1536)
        out[:n_cut, ch] = cl[:n_cut].astype(np.float32)
    xf = int(0.08 * SR)
    if n_cut > xf and n_cut < len(out):
        w = np.linspace(0.0, 1.0, xf, dtype=np.float32)[:, None]
        out[n_cut - xf : n_cut] = out[n_cut - xf : n_cut] * (1.0 - w) + backing[n_cut - xf : n_cut] * w
    return out


def _place_mono(buf: np.ndarray, clip: np.ndarray, t: float, gain: float = 1.0) -> None:
    i0 = int(round(t * SR))
    if i0 < 0 or i0 >= len(buf):
        return
    k = min(len(clip), len(buf) - i0)
    buf[i0 : i0 + k] += clip[:k] * gain


def assemble_dry_intro_and_guide(
    clips: dict[str, np.ndarray],
    n_dry_sec: float = 36.0,
    step_bars: tuple[int, ...] = (0, 2, 4, 6, 8, 10, 12, 14),
    low_bars: tuple[int, ...] = (3, 7, 11, 15),
    triple_pickup_bars: tuple[int, ...] = (3, 7),
) -> tuple[np.ndarray, list[tuple[float, float, float, float]]]:
    """Assemble the raw dry Wonderwall vocal timeline + exact `eg3-skrillex-A4` Antares guide segments."""
    c_youremy = rb_time_only(clips["youremy"], 0.310)
    c_won     = rb_time_only(clips["won"],     0.125)
    c_der     = rb_time_only(clips["der"],     0.125)
    c_wall    = rb_time_only(clips["wall"],    0.250)
    c_lights  = rb_time_only(clips["lights"],  0.105)
    c_maybe1  = rb_time_only(clips["maybe"],   0.500)
    c_maybe2  = rb_time_only(clips["maybe"],   0.595)

    dry = np.zeros(int(n_dry_sec * SR), np.float32)
    segs: list[tuple[float, float, float, float]] = []

    for bar in step_bars:
        tb = BAR0 + bar * BAR_SEC
        _place_mono(dry, c_youremy, tb + 0.005, 1.00)
        _place_mono(dry, c_won,     tb + 0.505, 1.15)
        _place_mono(dry, c_der,     tb + 0.755, 1.15)
        _place_mono(dry, c_wall,    tb + 1.005, 1.12)
        # eg3-skrillex-A4: Skrillex A4 (69.0) + hollow beat-3 throat drop (+2.4 st -> -1.5 st on "wall")!
        segs.append((tb - 0.04, tb + 0.95, 69.0, +2.4))
        segs.append((tb + 0.95, tb + 1.38, 69.0, -1.5))

    t2 = BAR0 + 2.0
    _place_mono(dry, c_lights, t2 + 1.255, 1.15)
    _place_mono(dry, c_lights, t2 + 1.750, 1.15)
    segs.append((t2 + 1.18, t2 + 1.98, 66.0, +1.2))

    for bar in low_bars:
        tb = BAR0 + bar * BAR_SEC
        _place_mono(dry, c_maybe1, tb + 0.005, 1.06)
        _place_mono(dry, c_maybe2, tb + 0.755, 1.10)
        segs.append((tb - 0.04, tb + 1.44, 62.0, -3.5))
        if bar in triple_pickup_bars:
            _place_mono(dry, c_lights, tb + 1.505, 1.12)
            _place_mono(dry, c_lights, tb + 1.630, 1.06)
            _place_mono(dry, c_lights, tb + 1.755, 1.00)
            segs.append((tb + 1.44, tb + 1.96, 66.0, +1.2))

    return dry, segs


def _write_guide(path: Path, dur: float, segments: list[tuple[float, float, float, float]]) -> None:
    step = 0.002
    n_frames = int(math.ceil(dur / step)) + 1
    times = np.arange(n_frames, dtype=np.float64) * step
    pitch = np.full(n_frames, np.nan, dtype=np.float32)
    gate = np.ones(n_frames, dtype=np.float32)
    formant = np.zeros(n_frames, dtype=np.float32)
    for t0, t1, midi, fmt in segments:
        a = max(0, int(round(t0 / step)))
        b = min(n_frames, int(round(t1 / step)))
        if b > a:
            pitch[a:b] = float(midi)
            formant[a:b] = float(fmt)
    kernel = np.ones(7, dtype=np.float32) / 7.0
    formant = np.convolve(formant, kernel, mode="same").astype(np.float32)
    out = np.column_stack([times.astype(np.float32), pitch, gate, formant]).astype("<f4")
    path.write_bytes(out.tobytes())


def render_long_drive_carry_stem(
    clips: dict[str, np.ndarray],
    ld4_song_dir: Path,
    repo_root: Path,
    work_dir: Path,
    n_samples: int,
    use_antares: bool = True,
) -> tuple[np.ndarray, dict]:
    """Render the complete Bars 1-16 `eg3-skrillex-A4` Wonderwall 808 chop stem (stereo f32).

    When `use_antares=True`, runs DRY Antares AutoTune Advanced via `scripts/bounce-oke`,
    auto-aligns micro-latency against the exact 5 ms gate mask, applies the 3 ms hard gate,
    and wraps in the wide 3.2 s post-gate hall.
    """
    dry, segs = assemble_dry_intro_and_guide(clips, n_dry_sec=36.0)
    gate, pan, dark = build_exact_gate_masks(n_samples)
    meta: dict = {"use_antares": use_antares, "lag_ms": 0.0}

    if use_antares:
        work_dir.mkdir(parents=True, exist_ok=True)
        song_dir = work_dir / "Karaoke/Songs/Long Drive Carry Tmp"
        if song_dir.exists():
            shutil.rmtree(song_dir)
        song_dir.mkdir(parents=True, exist_ok=True)
        for item in ("backing.wv", "drums.wv", "guide.wv", "analysis.json", "score.mid", "source.json"):
            src = ld4_song_dir / item
            if src.exists():
                os.link(src, song_dir / item)
        parts_dst = song_dir / "parts"
        parts_dst.mkdir(exist_ok=True)
        for p in (ld4_song_dir / "parts").iterdir():
            os.link(p, parts_dst / p.name)
        scores_dst = work_dir / "Karaoke/Scores"
        if not scores_dst.exists():
            scores_dst.symlink_to("/mnt/storage/holmes-karaoke/Karaoke/Scores")
        sjson = json.loads((ld4_song_dir / "song.json").read_text())
        sjson["id"] = "playlist-tmp-ld-carry-a4"
        sjson["title"] = "Long Drive Carry A4"
        (song_dir / "song.json").write_text(json.dumps(sjson))
        _write_guide(song_dir / "guide.guide", float(sjson.get("seconds", 389.082)), segs)

        oke_path = work_dir / "dry-antares.oke"
        oke_path.write_text("""sound dryAntares
  voice = plugin
  plugin = "AutoTune Advanced"
  hold_notes = off
  plugin.midi_perform = on
  plugin.octave_sync = off
  plugin.algorithm = "Modern"
  plugin.vocal_range = "Alto/Tenor"
  plugin.retune_speed = 100%
  plugin.humanize = 0%
  plugin.flex_tune = 0%
  filter.low = 250Hz
  filter.high = 4.6kHz
  filter.presence = 6dB
  drive = 15dB
  double = 0%
  compressor.ratio = 4:1
  volume = -3dB
  reverb = 0%

A leads playlist-tmp-ld-carry-a4.full
  tempo = original
  backing = full -3 dB
  sound = dryAntares
""")
        dry_wav = work_dir / "carry_dry.wav"
        wavfile.write(dry_wav, SR, np.rint(np.clip(dry, -0.98, 0.98) * 32767).astype(np.int16))
        out_dir = work_dir / "out-antares"
        if out_dir.exists():
            shutil.rmtree(out_dir)
        env = dict(os.environ)
        env["KARAOKE_DATA"] = str(work_dir)
        env["KARAOKE_LIBRARY"] = str(work_dir / "Karaoke")
        env["KARAOKE_BOUNCE_CACHE"] = str(work_dir / "bounce-cache")
        res = subprocess.run(
            [str(repo_root / "scripts/bounce-oke"), str(oke_path), str(out_dir),
             "--bars", "1..16", "--mic", "A", "--input", f"A={dry_wav}"],
            env=env, capture_output=True, text=True, check=True,
        )
        mic_a = load_audio_f32(out_dir / "mic-A.wav", channels=1)
        binfo = json.loads((out_dir / "bounce.json").read_text())
        b1_wav = float(binfo["barTimes"][0]["wav"]) if binfo.get("barTimes") else 0.0
        shift = int(round((BAR0 - b1_wav) * SR))
        aligned = np.zeros(n_samples, np.float32)
        if shift >= 0:
            k = min(len(mic_a), n_samples - shift)
            aligned[shift : shift + k] = mic_a[:k]
        else:
            k = min(len(mic_a) + shift, n_samples)
            aligned[:k] = mic_a[-shift : -shift + k]

        # Auto-align Antares micro-latency against Bar 1 gate mask!
        best_lag, best_sc = 0, -1.0
        g_b1 = gate[int(BAR0 * SR) : int((BAR0 + 1.4) * SR)]
        for lag_ms in range(-30, 35, 2):
            lag = int(lag_ms * 0.001 * SR)
            a0 = int(BAR0 * SR) + lag
            seg = aligned[a0 : a0 + len(g_b1)]
            if len(seg) == len(g_b1):
                sc = float(np.mean(np.abs(seg) * g_b1)) - 0.5 * float(np.mean(np.abs(seg) * (1.0 - g_b1)))
                if sc > best_sc:
                    best_sc, best_lag = sc, lag
        if best_lag != 0:
            tmp = np.zeros_like(aligned)
            if best_lag > 0:
                tmp[:-best_lag] = aligned[best_lag:]
            else:
                tmp[-best_lag:] = aligned[:best_lag]
            aligned = tmp
        meta["lag_ms"] = round(best_lag / SR * 1000.0, 1)
        meta["bounce_stdout"] = res.stdout.strip()
        dry_proc = aligned
    else:
        # Lightweight deterministic fallback for fast headless tests (no Xvfb/Antares required)
        dry_proc = np.zeros(n_samples, np.float32)
        k = min(len(dry), n_samples)
        dry_proc[:k] = dry[:k]

    wet = apply_exact_gate_and_hall(dry_proc, gate, pan, dark, wet_hall=0.25)
    return wet, meta
