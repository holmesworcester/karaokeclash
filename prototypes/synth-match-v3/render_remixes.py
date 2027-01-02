"""Reconstruct matched v3 synths from result.json, render creative parameter-tweak remixes,
and export compact verified notes + zero-delay PCM WAV stems for the live WebAudio playground.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import sys
import numpy as np
import soundfile as sf
import torch

from fit_song import compute_vocal_weight_map, save_mp3
from hit_snap import load_audio_stereo, read_midi_tracks, verify_and_snap_track
from super_synth import (
    DifferentiableSuperSynth,
    extract_kick_envelope,
    pack_notes_to_voices,
)


def save_wav16(path: Path, stereo: np.ndarray, sr: int) -> None:
    """Write zero-delay 16-bit PCM WAV (no MP3 priming padding for exact WebAudio sync)."""
    data = stereo.T if (stereo.ndim == 2 and stereo.shape[0] == 2 and stereo.shape[1] != 2) else stereo
    data = np.clip(data.astype(np.float32), -0.99, 0.99)
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), data, sr, subtype="PCM_16")


def _logit(p: float, eps: float = 1e-4) -> float:
    p = max(eps, min(1.0 - eps, p))
    return math.log(p / (1.0 - p))


def _atanh_safe(x: float, eps: float = 1e-4) -> float:
    x = max(-1.0 + eps, min(1.0 - eps, x))
    return math.atanh(x)


def synth_from_patch_dict(
    syn_dict: dict,
    sr: int,
    n_samples: int,
    n_notes: int,
) -> DifferentiableSuperSynth:
    """Reconstruct a v3 DifferentiableSuperSynth directly from its exported JSON patch & curves."""
    bp = syn_dict["base_patch"]
    cv = syn_dict["curves"]
    n_beats = len(cv["beat_times"])
    bpm = float(syn_dict.get("bpm", 120.0))
    syn = DifferentiableSuperSynth(syn_dict["name"], sr, n_samples, n_beats, n_notes, bpm=bpm)

    with torch.no_grad():
        om = bp["osc_mix"]
        osc_probs = [max(1e-4, float(om.get(k, 1e-4))) for k in ("saw", "pulse", "sub", "fm", "noise", "wt")]
        syn.osc_logits.copy_(torch.tensor([math.log(p) for p in osc_probs], dtype=torch.float32))
        syn.pulse_width_raw.fill_(_logit((bp["pulse_width"] - 0.10) / 0.40))
        syn.unison_detune_raw.fill_(_logit(bp["unison_detune_cents"] / 45.0))
        syn.unison_mix_raw.fill_(_logit(bp["unison_mix"]))
        syn.stereo_spread_raw.fill_(_logit(bp["stereo_spread"]))
        syn.fine_cents_raw.fill_(_atanh_safe(bp["fine_cents"] / 12.0) / 0.2)

        if "wavetable_sin" in bp:
            ws = [_atanh_safe(float(v)) for v in bp["wavetable_sin"][: syn.N_WT_HARMONICS]]
            syn.wt_sin_raw.copy_(torch.tensor(ws, dtype=torch.float32))
        if "wavetable_cos" in bp:
            wc = [_atanh_safe(float(v)) for v in bp["wavetable_cos"][: syn.N_WT_HARMONICS]]
            syn.wt_cos_raw.copy_(torch.tensor(wc, dtype=torch.float32))

        fm_b = bp.get("fm_body_ratios", bp.get("fm_ratios", {}))
        fm_t = bp.get("fm_tine_ratios", bp.get("fm_ratios", {}))
        syn.fm_body_depths_raw.copy_(torch.tensor(
            [_logit(float(fm_b.get(f"{r:g}:1", 0.15)) / 2.8) for r in syn.FM_BODY_RATIOS], dtype=torch.float32
        ))
        syn.fm_tine_depths_raw.copy_(torch.tensor(
            [_logit(float(fm_t.get(f"{r:g}:1", 0.10)) / 2.2) for r in syn.FM_TINE_RATIOS], dtype=torch.float32
        ))
        syn.fm_feedback_raw.fill_(_logit(bp["fm_feedback"] / 1.2))
        if "fm_env_amt" in bp:
            syn.fm_env_amt_raw.fill_(_logit(bp["fm_env_amt"] / 2.5))
        if "fm_body_decay_s" in bp:
            syn.fm_body_decay_raw.fill_(math.log(max(0.025, bp["fm_body_decay_s"])))
        if "fm_tine_decay_s" in bp:
            syn.fm_tine_decay_raw.fill_(math.log(max(0.010, bp["fm_tine_decay_s"])))

        adsr = bp["amp_adsr_s"]
        syn.amp_attack_raw.fill_(math.log(max(0.002, adsr["attack"])))
        syn.amp_decay_raw.fill_(math.log(max(0.025, adsr["decay"])))
        syn.amp_sustain_raw.fill_(_logit(adsr["sustain"]))
        syn.amp_release_raw.fill_(math.log(max(0.015, adsr["release"])))
        syn.filt_env_oct_raw.fill_(_logit((bp["filter_env_oct"] + 1.5) / 5.5))
        if "filter_decay_s" in bp:
            syn.filt_decay_raw.fill_(math.log(max(0.015, bp["filter_decay_s"])))
        if "vel_to_filt_oct" in bp:
            syn.vel_to_filt_raw.fill_(_logit(bp["vel_to_filt_oct"] / 1.8))
        if "filter_keytrack" in bp:
            syn.filt_keytrack_raw.fill_(_atanh_safe(bp["filter_keytrack"] / 1.45))
        if "reg_hi_lp_oct" in bp:
            syn.reg_hi_lp_oct_raw.fill_(_atanh_safe(bp["reg_hi_lp_oct"] / 2.6))
        if "transient" in bp:
            tr = bp["transient"]
            syn.transient_mix_raw.fill_(_logit(tr["mix"] / 0.65))
            syn.transient_decay_raw.fill_(math.log(max(0.004, tr["decay_s"])))
            syn.transient_freq_raw.fill_(_logit((tr["freq_hz"] - 900.0) / 7600.0))
            syn.pitch_env_semi_raw.fill_(_logit(tr["pitch_env_semi"] / 5.0))
        if "air_shelf_db" in bp:
            syn.air_shelf_db_raw.fill_(_atanh_safe(bp["air_shelf_db"] / 6.5))

        base_lp = max(35.0, bp["base_lp_hz"])
        base_hp = max(20.0, bp["base_hp_hz"])
        syn.base_lp_log.fill_(math.log(base_lp))
        syn.base_hp_log.fill_(math.log(base_hp))
        syn.base_res_raw.fill_(_logit(bp["base_resonance"]))

        if "formant" in bp:
            fmnt = bp["formant"]
            syn.formant_mix_raw.fill_(_logit(fmnt["mix"]))
            syn.formant_f1_raw.fill_(_logit((fmnt["f1_hz"] - 250.0) / 950.0))
            syn.formant_f2_raw.fill_(_logit((fmnt["f2_hz"] - 900.0) / 2300.0))
            syn.formant_q1_raw.fill_(_logit((fmnt["q1"] - 0.7) / 5.3))
            syn.formant_q2_raw.fill_(_logit((fmnt["q2"] - 0.7) / 5.3))
            syn.formant_g1_raw.fill_(_logit((fmnt["g1"] - 0.35) / 1.65))
            syn.formant_g2_raw.fill_(_logit((fmnt["g2"] - 0.35) / 1.65))

        if "body_eq_db" in bp:
            eq_raw = [_atanh_safe(float(db) / 9.0) for db in bp["body_eq_db"][: syn.N_BODY_EQ_BANDS]]
            syn.body_eq_db_raw.copy_(torch.tensor(eq_raw, dtype=torch.float32))

        syn.chorus_wet_raw.fill_(_logit(bp["chorus_wet"] / 0.75))
        syn.chorus_rate_raw.fill_(_logit((bp["chorus_rate_hz"] - 0.18) / 3.02))
        if "chorus_depth" in bp:
            syn.chorus_depth_raw.fill_(_logit(bp["chorus_depth"]))

        if "delay" in bp:
            dl = bp["delay"]
            syn.base_delay_wet_raw.fill_(_logit(dl["wet"] / 0.65))
            syn.delay_feedback_raw.fill_(_logit(dl["feedback"] / 0.65))
            syn.delay_damp_raw.fill_(_logit((dl["damp_hz"] - 800.0) / 8200.0))
            tw = dl.get("tap_weights", {})
            t_probs = [max(1e-4, float(tw.get(k, 0.25))) for k in ("1/16", "1/8", "3/16", "1/4")]
            syn.delay_tap_logits.copy_(torch.tensor([math.log(p) for p in t_probs], dtype=torch.float32))
        else:
            syn.base_delay_wet_raw.fill_(-8.0)

        syn.reverb_decay_raw.fill_(math.log(max(0.08, bp["reverb_decay_s"])))
        if "reverb_damp" in bp:
            syn.reverb_damp_raw.fill_(_logit(bp["reverb_damp"]))
        if "reverb_predelay_ms" in bp:
            syn.reverb_predelay_raw.fill_(_logit(bp["reverb_predelay_ms"] / 50.0))
        syn.base_reverb_wet_raw.fill_(_logit(bp["base_reverb_wet"] / 0.72))

        if "sidechain" in bp:
            sc = bp["sidechain"]
            syn.sidechain_depth_raw.fill_(_logit(sc["depth"] / 0.92))
            syn.sidechain_release_raw.fill_(_logit((sc["release_ms"] - 45.0) / 295.0))
            syn.sidechain_lp_duck_raw.fill_(_logit(sc.get("lp_duck_oct", 0.05) / 1.5))

        lp_c = torch.tensor(cv["lp_cutoff_hz"], dtype=torch.float32)
        hp_c = torch.tensor(cv["hp_cutoff_hz"], dtype=torch.float32)
        res_c = torch.tensor(cv["resonance"], dtype=torch.float32)
        fm_c = torch.tensor(cv["fm_scale"], dtype=torch.float32)
        drv_c = torch.tensor(cv["drive"], dtype=torch.float32)
        rev_c = torch.tensor(cv["reverb_wet"], dtype=torch.float32)
        gain_c = torch.tensor(cv["gain"], dtype=torch.float32)

        syn.curve_lp_oct.copy_(torch.log2(torch.clamp(lp_c, min=35.0) / base_lp))
        syn.curve_hp_oct.copy_(torch.log2(torch.clamp(hp_c, min=20.0) / base_hp))
        syn.curve_res.copy_(torch.tensor([_logit(float(v) * 3.6 / 3.55) for v in res_c]) - syn.base_res_raw)
        syn.curve_fm_scale.copy_(torch.log(torch.clamp(fm_c, min=0.05)))

        med_drv = float(torch.median(drv_c))
        syn.base_drive_raw.fill_(_logit((med_drv - 1.0) / 6.5))
        syn.curve_drive.copy_(torch.tensor([_logit((float(v) - 1.0) / 6.5) for v in drv_c]) - syn.base_drive_raw)

        if "delay_wet" in cv:
            dl_c = torch.tensor(cv["delay_wet"], dtype=torch.float32)
            syn.curve_delay.copy_(torch.tensor([_logit(float(v) / 0.65) for v in dl_c]) - syn.base_delay_wet_raw)

        syn.curve_reverb.copy_(torch.tensor([_logit(float(v) / 0.72) for v in rev_c]) - syn.base_reverb_wet_raw)

        med_g = max(1e-4, float(torch.median(gain_c)))
        syn.base_gain_log.fill_(math.log(med_g))
        syn.curve_gain.copy_(torch.log(torch.clamp(gain_c, min=1e-4) / med_g))

    return syn


def apply_remix_preset(syn: DifferentiableSuperSynth, preset: str) -> None:
    """Mutate a reconstructed v3 synth in-place to create dramatic musical remixes."""
    low = syn.name.lower()
    is_bass = "bass" in low
    with torch.no_grad():
        if preset == "dx7_fm":
            syn.osc_logits.copy_(torch.tensor([-2.6, -2.6, -1.8 if not is_bass else -0.4, 2.6, -3.5, -2.8]))
            syn.fm_body_depths_raw.copy_(torch.tensor([0.5, 1.0, 0.3, 0.8 if not is_bass else 0.2]))
            syn.fm_tine_depths_raw.copy_(torch.tensor([1.0, 0.9, 1.2, 1.1] if not is_bass else [0.2, -0.5, -1.2, -1.5]))
            syn.fm_feedback_raw.fill_(0.5)
            syn.fm_env_amt_raw.fill_(1.5)
            syn.fm_body_decay_raw.fill_(math.log(0.22 if not is_bass else 0.12))
            syn.fm_tine_decay_raw.fill_(math.log(0.042))
            syn.base_lp_log.add_(math.log(1.8))
            syn.formant_mix_raw.fill_(-3.5)
            syn.chorus_wet_raw.fill_(_logit(0.45 / 0.75))
            syn.base_reverb_wet_raw.add_(0.4)
            syn.base_gain_log.add_(math.log(1.25))

        elif preset == "acid_303":
            syn.osc_logits.copy_(torch.tensor([1.9, 0.6, -0.5 if not is_bass else 0.4, -2.2, -3.5, -2.8]))
            syn.base_lp_log.add_(math.log(0.42))
            syn.base_res_raw.fill_(2.0)
            syn.filt_env_oct_raw.fill_(1.8)
            syn.filt_decay_raw.fill_(math.log(0.09))
            syn.base_drive_raw.fill_(1.3)
            syn.amp_decay_raw.fill_(math.log(0.14))
            syn.amp_sustain_raw.fill_(-0.7)
            syn.formant_mix_raw.fill_(-3.5)
            syn.base_reverb_wet_raw.fill_(-2.4)
            syn.base_gain_log.add_(math.log(1.15))

        elif preset == "juno_84":
            syn.osc_logits.copy_(torch.tensor([0.5, 1.8, 0.2 if is_bass else -0.5, -2.5, -3.0, -2.4]))
            syn.pulse_width_raw.fill_(_logit(0.24))
            syn.unison_detune_raw.fill_(_logit(24.0 / 45.0))
            syn.unison_mix_raw.fill_(_logit(0.90))
            syn.stereo_spread_raw.fill_(_logit(0.96))
            syn.base_lp_log.copy_(torch.tensor(math.log(1200.0 if not is_bass else 420.0)))
            syn.base_res_raw.fill_(-0.2)
            syn.chorus_wet_raw.fill_(_logit(0.65 / 0.75))
            syn.chorus_depth_raw.fill_(0.8)
            syn.base_delay_wet_raw.fill_(_logit(0.28 / 0.65))
            syn.reverb_decay_raw.fill_(math.log(1.40))
            syn.reverb_damp_raw.fill_(_logit(0.65))
            syn.base_reverb_wet_raw.fill_(_logit(0.40 / 0.72))
            syn.amp_release_raw.fill_(math.log(0.42 if not is_bass else 0.16))
            syn.base_gain_log.add_(math.log(1.20))

        elif preset == "mega_build":
            lp_mean = syn.curve_lp_oct.mean()
            syn.curve_lp_oct.copy_(lp_mean + 2.3 * (syn.curve_lp_oct - lp_mean))
            hp_mean = syn.curve_hp_oct.mean()
            syn.curve_hp_oct.copy_(hp_mean + 2.2 * (syn.curve_hp_oct - hp_mean))
            rev_mean = syn.curve_reverb.mean()
            syn.curve_reverb.copy_(rev_mean + 2.0 * (syn.curve_reverb - rev_mean))
            syn.base_res_raw.add_(0.9)
            syn.base_drive_raw.add_(0.7)

        elif preset == "heavy_pump":
            syn.osc_logits.copy_(torch.tensor([2.2, -0.4, 0.6 if is_bass else -0.8, -2.0, -3.0, -2.5]))
            syn.unison_detune_raw.fill_(_logit(36.0 / 45.0))
            syn.unison_mix_raw.fill_(_logit(0.95))
            syn.stereo_spread_raw.fill_(_logit(0.98))
            syn.base_lp_log.add_(math.log(1.6))
            syn.base_delay_wet_raw.fill_(_logit(0.36 / 0.65))
            syn.delay_feedback_raw.fill_(_logit(0.45 / 0.65))
            syn.reverb_damp_raw.fill_(_logit(0.10))
            syn.reverb_predelay_raw.fill_(_logit(24.0 / 50.0))
            syn.base_reverb_wet_raw.fill_(_logit(0.36 / 0.72))
            syn.sidechain_depth_raw.fill_(_logit(0.84 / 0.92))
            syn.sidechain_release_raw.fill_(_logit((185.0 - 45.0) / 295.0))
            syn.sidechain_lp_duck_raw.fill_(_logit(0.85 / 1.5))
            syn.base_gain_log.add_(math.log(1.30))


REMIX_SPECS = [
    ("dx7_fm", "1986 DX7 FM Flip"),
    ("acid_303", "Acid 303 Squelch"),
    ("juno_84", "1984 Juno Synthwave"),
    ("mega_build", "2.3× Exaggerated Curves"),
    ("heavy_pump", "Festival Sidechain Pump"),
]


def process_clip(cfg: dict, out_root: Path) -> dict | None:
    song_id = cfg["song_id"]
    out_dir = out_root / song_id
    res_path = out_dir / "result.json"
    if not res_path.exists():
        print(f"Skipping {song_id}: no result.json")
        return None
    res = json.loads(res_path.read_text())
    res["subtitle"] = cfg["subtitle"]
    sr = res["sr"]
    t0 = cfg["t0"]
    dur = cfg["dur"]
    bpm = float(res["bpm"])
    bar_sec = 4.0 * 60.0 / bpm

    backing_np = load_audio_stereo(cfg["backing_path"], sr=sr, start=t0, dur=dur)
    drums_np = load_audio_stereo(cfg["drums_path"], sr=sr, start=t0, dur=dur)
    n_samples = min(len(backing_np), len(drums_np))
    backing_np = backing_np[:n_samples]
    drums_np = drums_np[:n_samples]
    melodic_np = backing_np - drums_np
    kick_env_t = extract_kick_envelope(drums_np, sr=sr, bpm=bpm, n_samples=n_samples)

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
        _, vocalless_spans = compute_vocal_weight_map(vocal_np, n_samples, sr)
        res["vocalless_spans"] = vocalless_spans
        save_mp3(out_dir / "orig_full.mp3", backing_np.T + vocal_np.T, sr)
        res["audio_files"]["orig_full"] = "orig_full.mp3"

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

    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    kick_env_dev = kick_env_t.to(dev)
    vp_dev = {k: v.to(dev) for k, v in voice_packs.items()}
    remix_files = {}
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
        target_rms = max(0.05, res["metrics"]["rebuilt_melodic_rms"])
        cur_rms = float(np.sqrt(np.mean(mix_mel ** 2))) + 1e-6
        mix_mel = mix_mel * min(2.5, target_rms / cur_rms)

        with_drums = mix_mel + drums_np.T
        fname = f"remix_{preset_key}.mp3"
        save_mp3(out_dir / fname, with_drums, sr)
        remix_files[preset_key] = {"label": preset_label, "file": fname}

        if vocal_np is not None:
            fname_v = f"remix_{preset_key}_full.mp3"
            save_mp3(out_dir / fname_v, with_drums + vocal_np.T, sr)
            remix_files[preset_key]["full_file"] = fname_v

    res["remixes"] = remix_files
    res_path.write_text(json.dumps(res, indent=2))
    print(
        f"  [{song_id}] Rendered {len(REMIX_SPECS)} PyTorch v3 remixes + exported "
        f"{sum(len(v) for v in playground_notes.values())} notes",
        flush=True,
    )
    return res


def main() -> None:
    from run_experiments import ALL_EXPERIMENTS, OUT_ROOT

    torch.set_num_threads(8)
    selected = set(sys.argv[1:]) if len(sys.argv) > 1 else None
    results = []
    for cfg in ALL_EXPERIMENTS:
        if selected and cfg["song_id"] not in selected:
            res_p = OUT_ROOT / cfg["song_id"] / "result.json"
            if res_p.exists():
                results.append(json.loads(res_p.read_text()))
            continue
        r = process_clip(cfg, OUT_ROOT)
        if r is not None:
            results.append(r)
    (OUT_ROOT / "summary.json").write_text(json.dumps(results, indent=2))
    print(f"Updated summary.json with v3 remixes for {len(results)} clips.")


if __name__ == "__main__":
    main()
