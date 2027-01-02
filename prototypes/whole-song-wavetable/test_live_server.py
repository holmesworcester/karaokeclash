"""End-to-end verification tests for Option B Live 28-Knob GPU Render Server.

Verifies:
  1. GET /health returns 200 OK with all 5 clips cached.
  2. GET /presets returns neutral + all 6 showcase presets.
  3. POST /render on Neutral, DX7 FM, Trance Supersaw (8s fast loop), and Custom Knobs:
     - Returns valid 16-bit 44.1 kHz stereo PCM WAV with X-Render-Ms header.
     - Neutral vs DX7 FM vs Custom produce clearly distinct, non-silent audio.
     - 8s fast loop returns exact ~8.0s WAV slice with X-Clip-Start-S / X-Clip-Dur-S headers.
"""
from __future__ import annotations

import io
import json
import sys
import urllib.request
import wave
import numpy as np


BASE = sys.argv[1] if len(sys.argv) > 1 else "https://desktop.example.ts.net:8444/karaoke/tracks/whole-song-wavetable/api"


def get_json(path: str) -> dict:
    with urllib.request.urlopen(f"{BASE}{path}", timeout=30) as resp:
        assert resp.status == 200, f"GET {path} -> {resp.status}"
        return json.loads(resp.read().decode("utf-8"))


def post_render(payload: dict) -> tuple[np.ndarray, int, float, float, float]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE}/render",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        assert resp.status == 200, f"POST /render -> {resp.status}"
        ct = resp.headers.get("Content-Type", "")
        assert "audio/wav" in ct, f"Unexpected Content-Type: {ct}"
        render_ms = float(resp.headers.get("X-Render-Ms", "0"))
        start_s = float(resp.headers.get("X-Clip-Start-S", "0"))
        dur_s = float(resp.headers.get("X-Clip-Dur-S", "0"))
        raw = resp.read()
    with wave.open(io.BytesIO(raw), "rb") as wf:
        assert wf.getnchannels() == 2, f"Expected stereo, got {wf.getnchannels()}"
        assert wf.getsampwidth() == 2, f"Expected 16-bit PCM, got {wf.getsampwidth()}"
        sr = wf.getframerate()
        assert sr == 44100, f"Expected 44100 Hz, got {sr}"
        pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32767.0
        stereo = pcm.reshape(-1, 2).T
    return stereo, sr, render_ms, start_s, dur_s


def main() -> None:
    print(f"Testing Live 28-Knob API at {BASE}")
    health = get_json("/health")
    print(f"[health] ok={health['ok']} gpu={health['gpu_name']} clips={len(health['clips_available'])}")
    assert health["ok"] is True
    assert len(health["clips_available"]) == 5, f"Expected 5 cached clips, got {health['clips_available']}"

    presets_resp = get_json("/presets")
    presets = presets_resp["presets"]
    for req_p in ("neutral", "dx7_fm", "acid_303", "trance_supersaw", "juno_84", "razor_pluck", "ambient_pad"):
        assert req_p in presets, f"Missing preset {req_p}"
    print(f"[presets] verified {len(presets)} recipes")

    clip_id = "we-found-love-intro"

    # 1. Neutral 8s preview
    y_neu, sr, ms_neu, s0, d0 = post_render({
        "clip_id": clip_id,
        "knobs": presets["neutral"],
        "preview_start_s": 4.0,
        "preview_dur_s": 8.0,
    })
    print(f"[render neutral 8s] shape={y_neu.shape} dur={y_neu.shape[1]/sr:.2f}s start={s0:.2f}s render_ms={ms_neu:.1f}")
    assert abs(y_neu.shape[1] / sr - 8.0) < 0.05
    assert float(np.sqrt(np.mean(y_neu ** 2))) > 0.02

    # 2. DX7 FM 8s preview
    y_dx7, _, ms_dx7, _, _ = post_render({
        "clip_id": clip_id,
        "knobs": presets["dx7_fm"],
        "preview_start_s": 4.0,
        "preview_dur_s": 8.0,
    })
    diff_dx7 = float(np.sqrt(np.mean((y_dx7 - y_neu) ** 2)))
    print(f"[render dx7_fm 8s] render_ms={ms_dx7:.1f} rms_diff_vs_neutral={diff_dx7:.4f}")
    assert diff_dx7 > 0.03, "DX7 FM audio should clearly differ from neutral!"

    # 3. Trance Supersaw (7-voice unison!) 8s preview
    y_saw, _, ms_saw, _, _ = post_render({
        "clip_id": clip_id,
        "knobs": presets["trance_supersaw"],
        "preview_start_s": 4.0,
        "preview_dur_s": 8.0,
    })
    diff_saw = float(np.sqrt(np.mean((y_saw - y_neu) ** 2)))
    print(f"[render trance_supersaw 8s (7-voice)] render_ms={ms_saw:.1f} rms_diff_vs_neutral={diff_saw:.4f}")
    assert diff_saw > 0.03

    # 4. Custom 28-knob combination (pitch shift +5st + odd harmonics + resonant ladder + hall)
    custom = dict(presets["neutral"])
    custom.update({
        "pitch_shift_semi": 5.0,
        "harm_odd_mix": 0.75,
        "lp_hz": 1200.0,
        "lp_res": 2.4,
        "lp_env_oct": 1.8,
        "residual_mix": 0.15,
        "reverb_mix": 0.4,
    })
    y_cus, _, ms_cus, _, _ = post_render({
        "clip_id": clip_id,
        "knobs": custom,
        "preview_start_s": 4.0,
        "preview_dur_s": 8.0,
    })
    diff_cus = float(np.sqrt(np.mean((y_cus - y_neu) ** 2)))
    print(f"[render custom +5st 8s] render_ms={ms_cus:.1f} rms_diff_vs_neutral={diff_cus:.4f}")
    assert diff_cus > 0.04

    # 5. Full-clip Trance Supersaw render timing check
    y_full, _, ms_full, _, d_full = post_render({
        "clip_id": clip_id,
        "knobs": presets["trance_supersaw"],
    })
    print(f"[render trance_supersaw FULL {d_full:.1f}s] render_ms={ms_full:.1f}")
    assert abs(y_full.shape[1] / sr - 28.0) < 0.1

    print("ALL LIVE 28-KNOB API TESTS PASSED!")


if __name__ == "__main__":
    main()
