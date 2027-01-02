"""On-demand GPU render server for Option B: Whole-Song Wavetable 28-Knob Studio Console.

Listens on 127.0.0.1:8771 (mounted via Tailscale serve at
https://desktop.example.ts.net:8444/karaoke/tracks/whole-song-wavetable/api).

Endpoints:
  GET  /health  -> JSON status, GPU info, cached wavetable list
  GET  /presets -> JSON default neutral knobs + all 6 showcase presets
  POST /render  -> JSON {clip_id, knobs, preview_start_s?, preview_dur_s?}
                   Returns zero-delay 16-bit PCM stereo WAV with X-Render-Ms header.
"""
from __future__ import annotations

import argparse
from collections import OrderedDict
from dataclasses import fields
import fcntl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import sys
import threading
import time
import wave
import numpy as np
import torch

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analyzer import WholeSongWavetable, load_wavetable, slice_wavetable
from synth_engine import SynthKnobs, get_showcase_presets, render_whole_song

OUT_ROOT = Path("/mnt/storage/holmes-karaoke/tracks/whole-song-wavetable")
GPU_LOCK_PATH = Path("/mnt/storage/holmes-tmp/rocm-gpu.lock")

ALLOWED_CLIPS = {
    "we-found-love-intro",
    "we-found-love-build-drop",
    "sweet-dreams-intro",
    "let-us-dance-dx7",
    "no-scrubs-pluck",
}

# Safe numeric bounds for incoming knobs JSON
KNOB_BOUNDS: dict[str, tuple[float, float]] = {
    "fm_index": (0.0, 4.0),
    "fm_env_index": (0.0, 4.5),
    "fm_ratio": (0.5, 10.0),
    "unison_voices": (1, 7),
    "unison_detune_cents": (0.0, 50.0),
    "unison_spread": (0.0, 1.0),
    "unison_min_hz": (40.0, 600.0),
    "harm_odd_mix": (0.0, 1.2),
    "harm_even_mix": (0.0, 1.2),
    "sub_octave_mix": (0.0, 1.0),
    "shimmer_octave_mix": (0.0, 1.0),
    "spectral_tilt_db": (-12.0, 12.0),
    "pitch_shift_semi": (-12.0, 12.0),
    "env_pluck": (0.0, 1.0),
    "env_pluck_tau_ms": (25.0, 400.0),
    "env_smear": (0.0, 1.0),
    "env_smear_atk_ms": (10.0, 400.0),
    "env_smear_rel_ms": (40.0, 1200.0),
    "residual_mix": (0.0, 1.5),
    "lp_hz": (120.0, 22000.0),
    "lp_res": (0.0, 3.25),
    "lp_env_oct": (-3.0, 4.0),
    "lp_lfo_oct": (0.0, 3.0),
    "lp_lfo_beats": (0.25, 16.0),
    "hp_hz": (0.0, 2000.0),
    "drive": (0.0, 4.5),
    "sidechain_depth": (0.0, 0.95),
    "sidechain_rel_ms": (30.0, 350.0),
    "delay_mix": (0.0, 0.75),
    "delay_beats": (0.125, 2.0),
    "delay_feedback": (0.0, 0.75),
    "delay_lp_hz": (600.0, 18000.0),
    "reverb_mix": (0.0, 0.75),
    "reverb_decay_s": (0.4, 3.6),
    "reverb_bright": (0.0, 1.0),
    "reverb_predelay_ms": (0.0, 80.0),
    "stereo_width": (0.0, 2.0),
}


class WavetableCache:
    """Thread-safe RAM LRU cache of CPU WholeSongWavetable objects."""

    def __init__(self, max_items: int = 5):
        self._max = max_items
        self._lock = threading.Lock()
        self._items: OrderedDict[str, WholeSongWavetable] = OrderedDict()

    def get(self, clip_id: str) -> WholeSongWavetable:
        if clip_id not in ALLOWED_CLIPS:
            raise KeyError(f"Unknown clip_id: {clip_id}")
        with self._lock:
            if clip_id in self._items:
                self._items.move_to_end(clip_id)
                return self._items[clip_id]
        wt_path = OUT_ROOT / clip_id / "wavetable.pt"
        if not wt_path.exists():
            raise FileNotFoundError(f"Missing cached wavetable: {wt_path}")
        wt = load_wavetable(wt_path, device=None)
        with self._lock:
            self._items[clip_id] = wt
            self._items.move_to_end(clip_id)
            while len(self._items) > self._max:
                self._items.popitem(last=False)
        return wt

    def loaded_keys(self) -> list[str]:
        with self._lock:
            return list(self._items.keys())


WT_CACHE = WavetableCache(max_items=5)
PROCESS_GPU_LOCK = threading.Lock()
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


def parse_knobs(raw: dict | None) -> SynthKnobs:
    base = SynthKnobs()
    if not isinstance(raw, dict):
        return base
    kwargs = {}
    for f in fields(SynthKnobs):
        name = f.name
        if name not in raw:
            continue
        val = raw[name]
        if name in ("name", "description"):
            kwargs[name] = str(val)[:200]
        elif name in ("residual_attack_only", "match_loudness"):
            kwargs[name] = bool(val)
        elif name == "unison_voices":
            iv = int(round(float(val)))
            # Snap to valid odd voice counts 1, 3, 5, 7
            if iv <= 1:
                iv = 1
            elif iv <= 3:
                iv = 3
            elif iv <= 5:
                iv = 5
            else:
                iv = 7
            kwargs[name] = iv
        elif name in KNOB_BOUNDS:
            lo, hi = KNOB_BOUNDS[name]
            fv = float(val)
            if not np.isfinite(fv):
                continue
            kwargs[name] = max(lo, min(hi, fv))
    return SynthKnobs(**kwargs)


def encode_wav_bytes(stereo: np.ndarray, sr: int = 44100) -> bytes:
    peak = float(np.max(np.abs(stereo)))
    if peak > 0.96:
        stereo = (0.96 * np.tanh(stereo / 0.96)).astype(np.float32)
    x = np.clip(stereo, -1.0, 1.0)
    interleaved = np.empty(x.shape[1] * 2, dtype=np.int16)
    interleaved[0::2] = np.round(x[0] * 32767.0).astype(np.int16)
    interleaved[1::2] = np.round(x[1] * 32767.0).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(interleaved.tobytes())
    return buf.getvalue()


def render_clip_wav(
    clip_id: str,
    knobs: SynthKnobs,
    preview_start_s: float | None = None,
    preview_dur_s: float | None = None,
) -> tuple[bytes, float, float, float, str]:
    """Render melodic stereo PCM WAV on GPU (coordinated via non-blocking flock with CPU fallback).

    Returns (wav_bytes, render_ms, start_s, dur_s, device_label).
    """
    wt_cpu = WT_CACHE.get(clip_id)
    if preview_start_s is not None and preview_dur_s is not None and preview_dur_s > 0.5:
        wt_sub, s0, s1 = slice_wavetable(wt_cpu, float(preview_start_s), float(preview_dur_s))
        start_s = s0 / float(wt_cpu.sr)
        dur_s = (s1 - s0) / float(wt_cpu.sr)
    else:
        wt_sub = wt_cpu
        start_s = 0.0
        dur_s = wt_cpu.n_samples / float(wt_cpu.sr)

    t0 = time.perf_counter()
    used_device = "cpu"
    # Neutral fast-path is pure addition — instant on CPU, zero GPU lock needed!
    if knobs.is_neutral() or DEVICE.type != "cuda":
        with torch.no_grad():
            y_np = render_whole_song(wt_sub, knobs).detach().cpu().numpy()
        used_device = "cpu-fast" if knobs.is_neutral() else "cpu"
    else:
        # Try acquiring inter-process GPU lock for up to 1.2s; if a batch GPU job holds it,
        # seamlessly fall back to multi-core Zen-5 CPU so the interactive UI never hangs!
        GPU_LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
        got_gpu = False
        with PROCESS_GPU_LOCK:
            lock_f = open(GPU_LOCK_PATH, "a+")
            try:
                deadline = time.perf_counter() + 1.2
                while True:
                    try:
                        fcntl.flock(lock_f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                        got_gpu = True
                        break
                    except BlockingIOError:
                        if time.perf_counter() >= deadline:
                            break
                        time.sleep(0.05)
                if got_gpu:
                    wt_dev = wt_sub.to(DEVICE)
                    with torch.no_grad():
                        y = render_whole_song(wt_dev, knobs)
                        torch.cuda.synchronize()
                        y_np = y.detach().cpu().numpy()
                    del wt_dev, y
                    used_device = "gpu"
            finally:
                if got_gpu:
                    fcntl.flock(lock_f.fileno(), fcntl.LOCK_UN)
                lock_f.close()
        if not got_gpu:
            with torch.no_grad():
                y_np = render_whole_song(wt_sub, knobs).detach().cpu().numpy()
            used_device = "cpu-fallback"

    render_ms = (time.perf_counter() - t0) * 1000.0
    wav_bytes = encode_wav_bytes(y_np, sr=wt_cpu.sr)
    return wav_bytes, render_ms, start_s, dur_s, used_device


class LiveSynthHandler(BaseHTTPRequestHandler):
    server_version = "OptionBLiveSynth/1.0"

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write(f"[{time.strftime('%H:%M:%S')}] {fmt % args}\n")
        sys.stderr.flush()

    def _cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Expose-Headers", "X-Render-Ms, X-Clip-Start-S, X-Clip-Dur-S, X-Device")

    def _send_json(self, code: int, obj: dict) -> None:
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self._cors_headers()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _norm_path(self) -> str:
        p = self.path.split("?", 1)[0].rstrip("/")
        if p.endswith("/health"):
            return "/health"
        if p.endswith("/presets"):
            return "/presets"
        if p.endswith("/render"):
            return "/render"
        return p or "/"

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._cors_headers()
        self.end_headers()

    def do_HEAD(self) -> None:
        path = self._norm_path()
        if path in ("/health", "/"):
            self.send_response(200)
            self._cors_headers()
            self.send_header("Content-Type", "application/json")
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def do_GET(self) -> None:
        path = self._norm_path()
        if path in ("/health", "/"):
            cached = sorted([c for c in ALLOWED_CLIPS if (OUT_ROOT / c / "wavetable.pt").exists()])
            self._send_json(200, {
                "ok": True,
                "device": str(DEVICE),
                "gpu_name": torch.cuda.get_device_name(0) if DEVICE.type == "cuda" else "CPU",
                "clips_available": cached,
                "clips_in_ram": WT_CACHE.loaded_keys(),
            })
            return

        if path == "/presets":
            presets = {"neutral": SynthKnobs().to_dict()}
            for p in get_showcase_presets():
                presets[p.name] = p.to_dict()
            self._send_json(200, {"default": SynthKnobs().to_dict(), "presets": presets})
            return

        self._send_json(404, {"error": f"Unknown route: {self.path}"})

    def do_POST(self) -> None:
        path = self._norm_path()
        if path != "/render":
            self._send_json(404, {"error": f"Unknown POST route: {self.path}"})
            return
        try:
            clen = int(self.headers.get("Content-Length", "0"))
            if clen <= 0 or clen > 256_000:
                self._send_json(400, {"error": "Invalid Content-Length"})
                return
            body = json.loads(self.rfile.read(clen).decode("utf-8"))
            clip_id = str(body.get("clip_id", ""))
            if clip_id not in ALLOWED_CLIPS:
                self._send_json(400, {"error": f"Unsupported clip_id: {clip_id}"})
                return
            knobs = parse_knobs(body.get("knobs"))
            p_start = body.get("preview_start_s", None)
            p_dur = body.get("preview_dur_s", None)
            wav_bytes, render_ms, start_s, dur_s, used_dev = render_clip_wav(
                clip_id,
                knobs,
                preview_start_s=float(p_start) if p_start is not None else None,
                preview_dur_s=float(p_dur) if p_dur is not None else None,
            )
            self.send_response(200)
            self._cors_headers()
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(wav_bytes)))
            self.send_header("X-Render-Ms", f"{render_ms:.1f}")
            self.send_header("X-Clip-Start-S", f"{start_s:.4f}")
            self.send_header("X-Clip-Dur-S", f"{dur_s:.4f}")
            self.send_header("X-Device", used_dev)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(wav_bytes)
        except FileNotFoundError as e:
            self._send_json(404, {"error": str(e)})
        except Exception as e:
            self._send_json(500, {"error": f"{type(e).__name__}: {e}"})


def main() -> None:
    ap = argparse.ArgumentParser(description="Option B Live 28-Knob GPU Render Server")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8771)
    ap.add_argument("--preload", action="store_true", help="Preload all available wavetable.pt into RAM at startup")
    args = ap.parse_args()

    if args.preload:
        for cid in sorted(ALLOWED_CLIPS):
            if (OUT_ROOT / cid / "wavetable.pt").exists():
                WT_CACHE.get(cid)
                print(f"[PRELOAD] Cached {cid} in RAM", flush=True)

    srv = ThreadingHTTPServer((args.host, args.port), LiveSynthHandler)
    print(f"[OptionB LiveSynth] Listening on http://{args.host}:{args.port} (device={DEVICE})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
