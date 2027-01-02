"""Reconstruct fitted TrackWavetableSynth models from result.json and render all 6 Option-B
style musical "potions" (dx7_fm, acid_303, trance_supersaw, juno_84, razor_pluck, ambient_pad)
across every benchmark clip — BOTH Synths-Only (`remix_<name>.mp3`), +Drums (`remix_<name>_drums.mp3`),
and Full Mix with Original Drums + Vocals (`remix_<name>_full.mp3`)!
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import subprocess
import sys
import numpy as np
import soundfile as sf
import torch

_V3_DIR = str(Path(__file__).resolve().parent.parent / "synth-match-v3")
if _V3_DIR not in sys.path:
    sys.path.append(_V3_DIR)

from hit_snap import load_audio_stereo, read_midi_tracks, verify_and_snap_track  # noqa: E402
from super_synth import extract_kick_envelope  # noqa: E402
from wavetable_synth import (  # noqa: E402
    TrackWavetableSynth,
    _logit,
    pack_notes_to_voices_f64 as pack_notes_to_voices,
    synth_from_patch_dict,
)


REMIX_SPECS = [
    ("dx7_fm", "1986 DX7 Metallic Bell/Tine FM"),
    ("acid_303", "Acid TB-303 Squelch"),
    ("trance_supersaw", "Massive 7-Voice Trance Supersaw"),
    ("juno_84", "Juno-84 Warm Analog"),
    ("razor_pluck", "Razor Staccato Pluck"),
    ("ambient_pad", "Dreamy Cathedral Pad"),
]


def save_mp3(path: Path, stereo: np.ndarray, sr: int) -> None:
    """Encode float32 [2, T] or [T, 2] stereo audio to 192 kbps MP3 via ffmpeg."""
    data = stereo.T if (stereo.ndim == 2 and stereo.shape[0] == 2 and stereo.shape[1] != 2) else stereo
    data = np.clip(data.astype(np.float32), -0.99, 0.99)
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", "pipe:0",
        "-c:a", "libmp3lame", "-b:a", "192k", str(path),
    ]
    subprocess.run(cmd, input=data.tobytes(), check=True)


def save_wav16(path: Path, stereo: np.ndarray, sr: int) -> None:
    """Write zero-delay 16-bit PCM WAV (no MP3 priming padding for exact WebAudio sync)."""
    data = stereo.T if (stereo.ndim == 2 and stereo.shape[0] == 2 and stereo.shape[1] != 2) else stereo
    data = np.clip(data.astype(np.float32), -0.99, 0.99)
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), data, sr, subtype="PCM_16")


def apply_remix_preset(syn: TrackWavetableSynth, preset: str) -> None:
    """Mutate a reconstructed TrackWavetableSynth in-place with one of the 6 showcase potions."""
    low = syn.name.lower()
    is_bass = "bass" in low
    with torch.no_grad():
        if preset == "dx7_fm":
            # 1986 DX7 Metallic Bell/Tine FM: metallic 3.5:1 attack-enveloped FM + crisp hall
            syn.tweak_post_fm_base = 0.65 if not is_bass else 0.35
            syn.post_fm_depth_raw.fill_(_logit((2.45 if not is_bass else 1.35) / 4.5))
            syn.post_fm_ratio_raw.fill_(math.log(3.5 if not is_bass else 2.0))
            syn.post_fm_decay_raw.fill_(math.log(0.175 if not is_bass else 0.095))
            syn.tweak_pluck_tau_s = 0.24 if not is_bass else 0.0
            syn.base_lp_log.fill_(math.log(10500.0 if not is_bass else 2200.0))
            syn.base_hp_log.fill_(math.log(55.0 if not is_bass else 32.0))
            syn.base_res_raw.fill_(_logit(0.08))
            syn.air_shelf_db_raw.fill_(0.75)
            syn.tr_click_mix_raw.fill_(_logit(0.22 / 0.55))
            syn.tr_click_decay_raw.fill_(math.log(0.011))
            syn.chorus_wet_raw.fill_(_logit(0.32 / 0.75))
            syn.reverb_decay_raw.fill_(math.log(1.8))
            syn.reverb_damp_raw.fill_(_logit(0.18))
            syn.base_reverb_wet_raw.fill_(_logit(0.30 / 0.72))
            syn.tweak_stereo_width = 1.25 if not is_bass else 1.0

        elif preset == "acid_303":
            # Acid TB-303 Squelch: hollow odd-harmonic/square drive + causal 4-pole resonant ladder
            # Q~3.05 + punchy filter envelope + beat-synced 4-beat LFO sweep + dotted-8th delay!
            syn.tweak_odd_morph = 0.85
            syn.tweak_sub_mix = 0.35 if is_bass else 0.20
            syn.tweak_pluck_tau_s = 0.135 if not is_bass else 0.16
            syn.unison_mix_raw.fill_(_logit(0.15))
            syn.base_lp_log.fill_(math.log(410.0 if not is_bass else 260.0))
            syn.base_hp_log.fill_(math.log(55.0 if not is_bass else 35.0))
            syn.base_res_raw.fill_(_logit(3.05 / 3.25))  # screaming causal 4-pole Q~3.05!
            syn.filt_env_oct_raw.fill_(_logit((2.7 + 1.5) / 5.5))
            syn.filt_decay_raw.fill_(math.log(0.095))
            syn.tweak_lp_lfo_oct = 1.75
            syn.tweak_lp_lfo_beats = 4.0
            syn.base_drive_raw.fill_(_logit(0.68))
            syn.amp_decay_raw.fill_(math.log(0.14))
            syn.amp_sustain_raw.fill_(_logit(0.22))
            syn.amp_release_raw.fill_(math.log(0.08))
            syn.delay_tap_logits.copy_(torch.tensor([-3.0, -3.0, 4.0, -3.0], device=syn.delay_tap_logits.device))  # dotted 8th (3/16)
            syn.base_delay_wet_raw.fill_(_logit(0.26 / 0.65))
            syn.delay_feedback_raw.fill_(_logit(0.42 / 0.65))
            syn.reverb_decay_raw.fill_(math.log(1.2))
            syn.base_reverb_wet_raw.fill_(_logit(0.15 / 0.72))

        elif preset == "trance_supersaw":
            # Massive 7-Voice Trance Supersaw: wide stereo-detuned 7v unison + shimmer octave boost
            # + heavy kick-locked sidechain pump + huge 2.7s bright hall reverb!
            syn.tweak_unison_mode = "7voice" if not is_bass else "default"
            syn.unison_detune_raw.fill_(_logit((28.0 if not is_bass else 6.0) / 48.0))
            syn.unison_mix_raw.fill_(_logit(0.96 if not is_bass else 0.25))
            syn.stereo_spread_raw.fill_(_logit(0.96 if not is_bass else 0.18))
            syn.tweak_shimmer_mix = 0.45 if not is_bass else 0.0
            syn.tweak_sub_mix = 0.40 if is_bass else 0.0
            syn.base_lp_log.fill_(math.log(8500.0 if not is_bass else 950.0))
            syn.base_res_raw.fill_(_logit(0.24))
            syn.filt_env_oct_raw.fill_(_logit((1.0 + 1.5) / 5.5))
            syn.air_shelf_db_raw.fill_(0.72)
            syn.base_drive_raw.fill_(_logit(0.22))
            syn.chorus_wet_raw.fill_(_logit(0.30 / 0.75))
            syn.delay_tap_logits.copy_(torch.tensor([-3.0, -2.0, 4.0, -2.0], device=syn.delay_tap_logits.device))
            syn.base_delay_wet_raw.fill_(_logit(0.24 / 0.65))
            syn.delay_feedback_raw.fill_(_logit(0.40 / 0.65))
            syn.reverb_decay_raw.fill_(math.log(2.7))
            syn.reverb_damp_raw.fill_(_logit(0.20))
            syn.reverb_predelay_raw.fill_(_logit(24.0 / 50.0))
            syn.base_reverb_wet_raw.fill_(_logit((0.38 if not is_bass else 0.08) / 0.72))
            syn.sidechain_depth_raw.fill_(_logit(0.76 / 0.92))
            syn.sidechain_release_raw.fill_(_logit((155.0 - 45.0) / 295.0))
            syn.sidechain_lp_duck_raw.fill_(_logit(0.70 / 1.5))
            syn.tweak_stereo_width = 1.35 if not is_bass else 0.95

        elif preset == "juno_84":
            # Juno-84 Warm Analog: hollow odd-harmonic/square morph + warm bass sub + chorus detune
            # + warm resonant ladder + dotted-8th delay + lush warm hall!
            syn.tweak_odd_morph = 0.65
            syn.tweak_sub_mix = 0.55 if is_bass else 0.32
            syn.unison_detune_raw.fill_(_logit((16.0 if not is_bass else 6.0) / 48.0))
            syn.unison_mix_raw.fill_(_logit(0.84 if not is_bass else 0.25))
            syn.stereo_spread_raw.fill_(_logit(0.88 if not is_bass else 0.20))
            syn.base_lp_log.fill_(math.log(1600.0 if not is_bass else 460.0))
            syn.base_res_raw.fill_(_logit(1.50 / 3.25))
            syn.filt_env_oct_raw.fill_(_logit((1.4 + 1.5) / 5.5))
            syn.tweak_lp_lfo_oct = 0.70
            syn.tweak_lp_lfo_beats = 8.0
            syn.air_shelf_db_raw.fill_(-0.45)
            syn.base_drive_raw.fill_(_logit(0.32))
            syn.chorus_wet_raw.fill_(_logit(0.68 / 0.75))
            syn.chorus_depth_raw.fill_(0.95)
            syn.delay_tap_logits.copy_(torch.tensor([-3.0, -2.0, 4.0, -2.0], device=syn.delay_tap_logits.device))
            syn.base_delay_wet_raw.fill_(_logit(0.28 / 0.65))
            syn.delay_feedback_raw.fill_(_logit(0.40 / 0.65))
            syn.delay_damp_raw.fill_(_logit((3000.0 - 800.0) / 8200.0))
            syn.reverb_decay_raw.fill_(math.log(2.1))
            syn.reverb_damp_raw.fill_(_logit(0.60))
            syn.base_reverb_wet_raw.fill_(_logit((0.30 if not is_bass else 0.08) / 0.72))
            syn.amp_release_raw.fill_(math.log(0.38 if not is_bass else 0.16))
            syn.tweak_stereo_width = 1.25 if not is_bass else 1.0

        elif preset == "razor_pluck":
            # Razor Staccato Pluck: aggressive fast decay/shortened release + crisp attack transient
            # & FM attack snap + high filter env snap + dotted-8th ping-pong delay + punchy sidechain!
            syn.tweak_pluck_tau_s = 0.085 if not is_bass else 0.11
            syn.tweak_post_fm_base = 0.15
            syn.post_fm_depth_raw.fill_(_logit((1.45 if not is_bass else 0.85) / 4.5))
            syn.post_fm_ratio_raw.fill_(math.log(2.0))
            syn.post_fm_decay_raw.fill_(math.log(0.032))
            syn.amp_attack_raw.fill_(math.log(0.002))
            syn.amp_decay_raw.fill_(math.log(0.075))
            syn.amp_sustain_raw.fill_(_logit(0.06))
            syn.amp_release_raw.fill_(math.log(0.045))
            syn.tr_click_mix_raw.fill_(_logit(0.32 / 0.55))
            syn.tr_click_decay_raw.fill_(math.log(0.009))
            syn.base_lp_log.fill_(math.log(1100.0 if not is_bass else 420.0))
            syn.base_res_raw.fill_(_logit(1.35 / 3.25))
            syn.filt_env_oct_raw.fill_(_logit((2.9 + 1.5) / 5.5))
            syn.filt_decay_raw.fill_(math.log(0.065))
            syn.air_shelf_db_raw.fill_(0.55)
            syn.unison_detune_raw.fill_(_logit(11.0 / 48.0))
            syn.unison_mix_raw.fill_(_logit(0.55 if not is_bass else 0.15))
            syn.delay_tap_logits.copy_(torch.tensor([-3.0, -2.0, 4.0, -2.0], device=syn.delay_tap_logits.device))
            syn.base_delay_wet_raw.fill_(_logit(0.36 / 0.65))
            syn.delay_feedback_raw.fill_(_logit(0.45 / 0.65))
            syn.reverb_decay_raw.fill_(math.log(1.4))
            syn.base_reverb_wet_raw.fill_(_logit(0.22 / 0.72))
            syn.sidechain_depth_raw.fill_(_logit(0.52 / 0.92))
            syn.sidechain_release_raw.fill_(_logit((125.0 - 45.0) / 295.0))

        elif preset == "ambient_pad":
            # Dreamy Cathedral Pad: slow attack 115ms + long release 550ms + 5-voice wide unison
            # + octave shimmer + slow filter LFO + lush 3.2s cathedral reverb!
            syn.tweak_unison_mode = "5voice" if not is_bass else "default"
            syn.unison_detune_raw.fill_(_logit((19.0 if not is_bass else 7.0) / 48.0))
            syn.unison_mix_raw.fill_(_logit(0.92 if not is_bass else 0.35))
            syn.stereo_spread_raw.fill_(_logit(0.95 if not is_bass else 0.30))
            syn.tweak_shimmer_mix = 0.55 if not is_bass else 0.0
            syn.amp_attack_raw.fill_(math.log(0.115 if not is_bass else 0.065))
            syn.amp_decay_raw.fill_(math.log(0.85))
            syn.amp_sustain_raw.fill_(_logit(0.88))
            syn.amp_release_raw.fill_(math.log(0.55 if not is_bass else 0.30))
            syn.tr_click_mix_raw.fill_(-8.0)
            syn.tr_body_mix_raw.fill_(-8.0)
            syn.base_lp_log.fill_(math.log(2400.0 if not is_bass else 520.0))
            syn.base_hp_log.fill_(math.log(70.0 if not is_bass else 32.0))
            syn.base_res_raw.fill_(_logit(0.60 / 3.25))
            syn.filt_env_oct_raw.fill_(_logit((0.3 + 1.5) / 5.5))
            syn.tweak_lp_lfo_oct = 1.10
            syn.tweak_lp_lfo_beats = 8.0
            syn.chorus_wet_raw.fill_(_logit(0.55 / 0.75))
            syn.reverb_decay_raw.fill_(math.log(3.2))
            syn.reverb_damp_raw.fill_(_logit(0.38))
            syn.reverb_predelay_raw.fill_(_logit(35.0 / 50.0))
            syn.base_reverb_wet_raw.fill_(_logit((0.58 if not is_bass else 0.25) / 0.72))
            syn.sidechain_depth_raw.fill_(-6.0)
            syn.tweak_stereo_width = 1.40 if not is_bass else 1.0


def render_remixes_for_clip(
    cfg: dict,
    out_root: Path,
    *,
    device: str | torch.device | None = None,
) -> dict | None:
    """Reconstruct fitted 2D wavetable synths from result.json and render all 6 potions
    (Synths-Only `remix_<name>.mp3`, +Drums `remix_<name>_drums.mp3`, Full Mix `remix_<name>_full.mp3`).
    """
    song_id = cfg["song_id"]
    out_dir = out_root / song_id
    res_path = out_dir / "result.json"
    if not res_path.exists():
        print(f"Skipping remixes for {song_id}: no result.json", flush=True)
        return None

    res = json.loads(res_path.read_text())
    sr = int(res["sr"])
    t0 = float(cfg["t0"])
    dur = float(cfg["dur"])
    bpm = float(res["bpm"])
    bar_sec = 4.0 * 60.0 / bpm

    backing_np = load_audio_stereo(cfg["backing_path"], sr=sr, start=t0, dur=dur)
    drums_np = load_audio_stereo(cfg["drums_path"], sr=sr, start=t0, dur=dur)
    n_samples = min(len(backing_np), len(drums_np))
    backing_np = backing_np[:n_samples]
    drums_np = drums_np[:n_samples]
    melodic_np = backing_np - drums_np
    kick_env_t = extract_kick_envelope(drums_np, sr=sr, bpm=bpm, n_samples=n_samples, allow_beat_fallback=True)

    vocal_np = None
    vocal_gain = float(cfg.get("vocal_gain", 1.0))
    if cfg.get("vocal_path") and Path(cfg["vocal_path"]).is_file():
        v_raw = load_audio_stereo(cfg["vocal_path"], sr=sr, start=t0, dur=dur)
        if len(v_raw) >= n_samples // 2:
            if len(v_raw) < n_samples:
                v_raw = np.pad(v_raw, ((0, n_samples - len(v_raw)), (0, 0)))
            vocal_np = v_raw[:n_samples] * vocal_gain

    save_wav16(out_dir / "drums_only.wav", drums_np.T, sr)
    res["audio_files"]["drums_only"] = "drums_only.wav"
    if vocal_np is not None:
        save_wav16(out_dir / "vocal_only.wav", vocal_np.T, sr)
        res["audio_files"]["vocal_only"] = "vocal_only.wav"

    aux_np = {}
    if cfg.get("aux_stem_paths"):
        for g, p in cfg["aux_stem_paths"].items():
            if p and Path(p).is_file():
                aux_np[g] = load_audio_stereo(p, sr=sr, start=t0, dur=dur)[:n_samples]

    raw_tracks = read_midi_tracks(cfg["midi_path"], t0=t0, t1=t0 + n_samples / sr)
    voice_packs = {}
    playground_notes = {}
    for syn_dict in res["synths"]:
        tr_name = syn_dict["name"]
        raw_notes = raw_tracks.get(tr_name, [])
        low = tr_name.lower()
        if "bass" in low and "bass" in aux_np:
            ref = aux_np["bass"]
        elif "piano" in low and "piano" in aux_np:
            ref = aux_np["piano"]
        elif "guitar" in low and "guitar" in aux_np:
            ref = aux_np["guitar"]
        else:
            ref = aux_np.get("other", melodic_np)
        verified, _ = verify_and_snap_track(
            raw_notes, ref, sr, track_name=tr_name, bar_sec=bar_sec, vocal_audio=vocal_np
        )
        voice_packs[tr_name] = pack_notes_to_voices(verified, n_samples, sr, max_voices=6)
        playground_notes[tr_name] = [
            [round(n.start, 4), round(max(0.04, n.end - n.start), 4), int(n.pitch), round(n.velocity, 3)]
            for n in verified
        ]

    (out_dir / "notes.json").write_text(json.dumps(playground_notes))
    res["notes_file"] = "notes.json"

    dev = torch.device(device) if device is not None else torch.device("cuda" if torch.cuda.is_available() else "cpu")
    kick_env_dev = kick_env_t.to(dev)
    vp_dev = {k: v.to(dev) for k, v in voice_packs.items()}
    remix_files = {}

    # Remove stale legacy remix files if present
    for stale in ("mega_build", "heavy_pump"):
        for suf in ("", "_drums", "_full"):
            p = out_dir / f"remix_{stale}{suf}.mp3"
            if p.exists():
                p.unlink()

    target_rms = max(0.05, float(res["metrics"]["rebuilt_melodic_rms"]))
    for preset_key, preset_label in REMIX_SPECS:
        renders = []
        for syn_dict in res["synths"]:
            tr_name = syn_dict["name"]
            vp = vp_dev[tr_name]
            syn = synth_from_patch_dict(syn_dict, sr, n_samples, vp.n_notes).to(dev)
            apply_remix_preset(syn, preset_key)
            with torch.no_grad():
                renders.append(syn(vp, enable_curves=True, kick_env=kick_env_dev).cpu().numpy())
        mix_mel = sum(renders)
        cur_rms = float(np.sqrt(np.mean(mix_mel ** 2))) + 1e-6
        mix_mel = mix_mel * max(0.4, min(2.6, target_rms / cur_rms))
        # Soft peak limiter so loud resonant Acid / Trance peaks stay crisp without digital clipping
        pk = float(np.max(np.abs(mix_mel)))
        if pk > 0.94:
            mix_mel = 0.94 * np.tanh(mix_mel / 0.94)

        # 1. Synths-Only (`remix_<name>.mp3`)
        fname_syn = f"remix_{preset_key}.mp3"
        save_mp3(out_dir / fname_syn, mix_mel, sr)

        # 2. Synths + Original Drums (`remix_<name>_drums.mp3`)
        with_drums = mix_mel + drums_np.T
        fname_dr = f"remix_{preset_key}_drums.mp3"
        save_mp3(out_dir / fname_dr, with_drums, sr)

        # 3. Full Mix with Original Drums + Vocals (`remix_<name>_full.mp3`)
        full_mix = (with_drums + vocal_np.T) if vocal_np is not None else with_drums
        fname_full = f"remix_{preset_key}_full.mp3"
        save_mp3(out_dir / fname_full, full_mix, sr)

        remix_files[preset_key] = {
            "label": preset_label,
            "synths_file": fname_syn,
            "drums_file": fname_dr,
            "full_file": fname_full,
        }

    res["remixes"] = remix_files
    res_path.write_text(json.dumps(res, indent=2))
    print(
        f"  [{song_id}] Rendered all {len(REMIX_SPECS)} Option-B potions "
        f"(Synths-Only, +Drums, Full Mix)",
        flush=True,
    )
    return res


def main() -> None:
    from run_experiments import BENCHMARK_CLIPS, OUT_ROOT, refresh_summary

    selected = set(sys.argv[1:]) if len(sys.argv) > 1 else None
    for cfg in BENCHMARK_CLIPS:
        if selected and cfg["song_id"] not in selected:
            continue
        render_remixes_for_clip(cfg, OUT_ROOT)
    refresh_summary()
    print(f"Updated {OUT_ROOT / 'summary.json'}", flush=True)


if __name__ == "__main__":
    main()
