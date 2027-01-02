"""Option A Fitting Pipeline: Joint Per-Track 2D Song Wavetable + Stereo Transient Bank Optimizer.

Imports classical DSP helpers (hit snapping, vocal-bleed rejection, drum-stem BPM estimation,
voice packing, kick-envelope extraction) read-only from ../synth-match-v3/.
"""
from __future__ import annotations

from dataclasses import asdict
import json
import math
import os
from pathlib import Path
import sys
import time
import numpy as np
import torch

_V3_DIR = str(Path(__file__).resolve().parent.parent / "synth-match-v3")
if _V3_DIR not in sys.path:
    sys.path.append(_V3_DIR)

from hit_snap import (  # noqa: E402
    TrackSnapStats,
    VerifiedNote,
    estimate_bpm_from_drums,
    load_audio_stereo,
    read_midi_tracks,
    verify_and_snap_track,
)
from super_synth import (  # noqa: E402
    VoicePack,
    extract_kick_envelope,
    slice_voice_pack,
)
from fit_song import (  # noqa: E402
    build_vocalless_mask,
    compute_vocal_weight_map,
    concat_1d_ranges,
    concat_audio_ranges,
    spectral_centroid_series,
)
from loss import WeightedMultiResSTFTLoss  # noqa: E402

from perceptual_loss import (  # noqa: E402
    LegacyV1STFTLoss,
    PerceptualWavetableLoss,
    build_attack_window_mask,
    compute_clean_note_weights,
    compute_residual_diagnostics,
)
from wavetable_synth import (  # noqa: E402
    TrackWavetableSynth,
    pack_notes_to_voices_f64 as pack_notes_to_voices,
    synth_from_patch_dict,
)
from render_remixes import REMIX_SPECS, apply_remix_preset, save_mp3, save_wav16  # noqa: E402


def _rms_active(sig_2t: torch.Tensor, active_1d: torch.Tensor) -> float:
    mask = active_1d > 0.5
    if int(mask.sum().item()) < 64:
        return float(torch.sqrt(torch.mean(sig_2t * sig_2t)).item())
    sel = sig_2t[:, mask]
    return float(torch.sqrt(torch.mean(sel * sel)).item())


def fit_song_wavetable(
    *,
    song_id: str,
    title: str,
    subtitle: str,
    backing_path: Path,
    drums_path: Path,
    midi_path: Path,
    out_dir: Path,
    t0: float,
    dur: float,
    bpm: float | None = None,
    vocal_path: Path | None = None,
    vocal_gain: float = 1.0,
    aux_stem_paths: dict[str, Path] | None = None,
    sr: int = 24000,
    phase1_steps: int = 100,
    phase2_steps: int = 70,
    phase3_steps: int = 30,
    max_voices: int = 6,
    beats_per_point: float = 2.0,
    lr: float = 0.045,
    device: str | torch.device | None = None,
    render_remixes: bool = True,
) -> dict:
    """Fit all verified MIDI tracks jointly using per-track 2D wavetables + transient banks."""
    t_wall0 = time.time()
    n_threads = int(os.environ.get("SYNTH_THREADS", "8"))
    torch.set_num_threads(n_threads)
    if device is not None:
        dev = torch.device(device)
    else:
        dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load stereo audio targets + measure true BPM from drum stem
    backing_np = load_audio_stereo(backing_path, sr=sr, start=t0, dur=dur)
    drums_np = load_audio_stereo(drums_path, sr=sr, start=t0, dur=dur)
    n_samples = min(len(backing_np), len(drums_np))
    backing_np = backing_np[:n_samples]
    drums_np = drums_np[:n_samples]
    melodic_np = backing_np - drums_np

    measured_bpm = estimate_bpm_from_drums(drums_np, sr=sr, fallback_bpm=float(bpm or 120.0))
    eff_bpm = float(bpm) if bpm is not None else measured_bpm

    vocal_np = None
    if vocal_path and vocal_path.is_file():
        v_raw = load_audio_stereo(vocal_path, sr=sr, start=t0, dur=dur)
        if len(v_raw) >= n_samples // 2:
            if len(v_raw) < n_samples:
                v_raw = np.pad(v_raw, ((0, n_samples - len(v_raw)), (0, 0)))
            vocal_np = v_raw[:n_samples] * float(vocal_gain)

    aux_stems_t: dict[str, torch.Tensor] = {}
    aux_stems_np: dict[str, np.ndarray] = {}
    if aux_stem_paths:
        for group, spath in aux_stem_paths.items():
            if spath and spath.is_file():
                s_np = load_audio_stereo(spath, sr=sr, start=t0, dur=dur)[:n_samples]
                if len(s_np) < n_samples:
                    s_np = np.pad(s_np, ((0, n_samples - len(s_np)), (0, 0)))
                aux_stems_np[group] = s_np
                aux_stems_t[group] = torch.from_numpy(s_np.T.copy())

    target_melodic = torch.from_numpy(melodic_np.T.copy())
    vocal_t = torch.from_numpy(vocal_np.T.copy()) if vocal_np is not None else None
    kick_env_t = extract_kick_envelope(drums_np, sr=sr, bpm=eff_bpm, n_samples=n_samples)
    n_kicks = int((kick_env_t > 0.05).sum().item())

    v1_time_weights, vocalless_spans = compute_vocal_weight_map(
        vocal_np, n_samples, sr, vocal_floor_weight=0.45
    )
    phase2_time_weights, _ = compute_vocal_weight_map(
        vocal_np, n_samples, sr, vocal_floor_weight=0.75
    )
    vocalless_mask, vl_ranges = build_vocalless_mask(vocalless_spans, n_samples, sr)
    vl_total_s = sum(s1 - s0 for s0, s1 in vl_ranges) / float(sr)

    dev_label = (
        f"GPU:{torch.cuda.get_device_name(0)}"
        if dev.type == "cuda" and torch.cuda.is_available()
        else f"CPU({n_threads}t)"
    )
    print(
        f"  [{song_id}] Option-A 2D Wavetable | Device={dev_label} | BPM={eff_bpm:.1f} (drum={measured_bpm:.1f}) | "
        f"Vocal-less={vl_total_s:.1f}s/{n_samples/sr:.1f}s | kicks={n_kicks}",
        flush=True,
    )

    # 2. Classical Harmonic Hit Verification + Vocal-Bleed Rejection Gate
    raw_tracks = read_midi_tracks(midi_path, t0=t0, t1=t0 + n_samples / sr)
    bar_sec = 4.0 * 60.0 / eff_bpm
    beat_step_s = beats_per_point * 60.0 / eff_bpm
    n_beats = max(4, int(round((n_samples / sr) / beat_step_s)) + 1)
    beat_times = np.linspace(0.0, n_samples / sr, n_beats).tolist()

    synths: dict[str, TrackWavetableSynth] = {}
    voice_packs: dict[str, VoicePack] = {}
    snap_stats: dict[str, TrackSnapStats] = {}
    track_to_group: dict[str, str] = {}
    verified_by_track: dict[str, list[VerifiedNote]] = {}

    for tr_name, raw_notes in raw_tracks.items():
        if len(raw_notes) < 3:
            continue
        low = tr_name.lower()
        if "bass" in low and "bass" in aux_stems_np:
            ref_audio = aux_stems_np["bass"]
            grp = "bass"
        elif "piano" in low and "piano" in aux_stems_np:
            ref_audio = aux_stems_np["piano"]
            grp = "piano"
        elif "guitar" in low and "guitar" in aux_stems_np:
            ref_audio = aux_stems_np["guitar"]
            grp = "guitar"
        elif "other" in aux_stems_np:
            ref_audio = aux_stems_np["other"]
            grp = "other"
        else:
            ref_audio = melodic_np
            grp = "all"

        verified, stats = verify_and_snap_track(
            raw_notes, ref_audio, sr, track_name=tr_name, bar_sec=bar_sec, vocal_audio=vocal_np,
        )
        snap_stats[tr_name] = stats
        if stats.dropped_track_bleed:
            print(
                f"  [{song_id}] Track {tr_name!r:16s}: DROPPED (phantom vocal-bleed: "
                f"{stats.dropped_vocal_bleed}/{stats.deflammed_count})",
                flush=True,
            )
            continue
        if len(verified) < 2:
            continue

        med_pitch = float(np.median([n.pitch for n in verified]))
        is_bass_hint = ("bass" in low) or (med_pitch < 45.0)
        vp = pack_notes_to_voices(verified, n_samples, sr, max_voices=max_voices)
        synth = TrackWavetableSynth(
            name=tr_name, sr=sr, n_samples=n_samples, n_beats=n_beats,
            n_notes=vp.n_notes, bpm=eff_bpm,
            attack_init=stats.suggested_attack_s, decay_init=stats.suggested_decay_s,
            is_bass_hint=is_bass_hint,
        )
        synths[tr_name] = synth
        voice_packs[tr_name] = vp
        track_to_group[tr_name] = grp
        verified_by_track[tr_name] = verified
        p_min = min(n.pitch for n in verified)
        p_max = max(n.pitch for n in verified)
        print(
            f"  [{song_id}] Track {tr_name!r:16s}: raw={stats.raw_count:3d} -> kept={stats.kept_count:3d} "
            f"(MIDI {p_min}..{p_max}, med={med_pitch:.0f}) class={stats.attack_class} "
            f"rise={stats.median_rise_ms:.1f}ms voices={vp.n_voices}",
            flush=True,
        )

    if not synths:
        raise RuntimeError(f"No usable MIDI tracks found for {song_id}")

    # 3. Partition vocal-less vs vocal-only tracks
    vocalless_names: list[str] = []
    vocal_only_names: list[str] = []
    vl_vps: dict[str, VoicePack] = {}

    vl_melodic = concat_audio_ranges(target_melodic, vl_ranges) if vl_ranges else None
    vl_kick = concat_1d_ranges(kick_env_t, vl_ranges) if vl_ranges else None
    vl_aux = {g: concat_audio_ranges(t, vl_ranges) for g, t in aux_stems_t.items()} if vl_ranges else {}

    for name, vp in voice_packs.items():
        if vl_ranges:
            vl_vp = slice_voice_pack(vp, vl_ranges)
            n_vl_notes = sum(
                1 for n in verified_by_track[name]
                if any(a <= n.start <= b for a, b in vocalless_spans)
            )
            vl_active_s = float((vl_vp.active.sum(dim=0) > 0.5).float().sum().item()) / float(sr)
            if n_vl_notes >= 6 or vl_active_s >= 1.8:
                vocalless_names.append(name)
                vl_vps[name] = vl_vp
            else:
                vocal_only_names.append(name)
        else:
            vocal_only_names.append(name)

    print(f"  [{song_id}] Phase 1 partition: vocal-less={vocalless_names} | vocal-only={vocal_only_names}", flush=True)

    # Loss modules: Option A perceptual loss, exact v3 loss (for comparison), and legacy v1 loss
    criterion = PerceptualWavetableLoss(sr=sr, fft_sizes=(256, 512, 1024, 2048)).to(dev)
    v3_crit = WeightedMultiResSTFTLoss(sr=sr, fft_sizes=(256, 512, 1024, 2048)).to(dev)
    legacy_crit = LegacyV1STFTLoss(fft_sizes=(256, 512, 1024, 2048)).to(dev)

    # Per-sample Clean-Note Confidence & 0-40 ms Attack-Window masks
    clean_w_dry = compute_clean_note_weights(
        target_melodic, verified_by_track, sr=sr,
        attack_boost=1.80, dirty_floor=0.22, nomidi_floor=0.18,
    )
    clean_w_full = compute_clean_note_weights(
        target_melodic, verified_by_track, sr=sr,
        attack_boost=1.45, dirty_floor=0.40, nomidi_floor=0.45,
    )
    attack_mask_full = build_attack_window_mask(verified_by_track, n_samples, sr, attack_ms=40.0, device=dev)
    vl_clean_dry = concat_1d_ranges(clean_w_dry, vl_ranges).to(dev) if vl_ranges else None
    vl_clean_full = concat_1d_ranges(clean_w_full, vl_ranges).to(dev) if vl_ranges else None
    vl_attack_mask = concat_1d_ranges(attack_mask_full.cpu(), vl_ranges).to(dev) if vl_ranges else None

    p2_clean_weights = phase2_time_weights * clean_w_full
    p2_clean_weights = (p2_clean_weights / (p2_clean_weights.mean() + 1e-6)).to(dev)

    # Move tensors & synths to GPU
    target_melodic = target_melodic.to(dev)
    vocal_t = vocal_t.to(dev) if vocal_t is not None else None
    kick_env_t = kick_env_t.to(dev)
    v1_time_weights = v1_time_weights.to(dev)
    phase2_time_weights = phase2_time_weights.to(dev)
    vocalless_mask = vocalless_mask.to(dev)
    aux_stems_t = {g: t.to(dev) for g, t in aux_stems_t.items()}
    vl_melodic = vl_melodic.to(dev) if vl_melodic is not None else None
    vl_kick = vl_kick.to(dev) if vl_kick is not None else None
    vl_aux = {g: t.to(dev) for g, t in vl_aux.items()}
    for name in list(synths.keys()):
        synths[name] = synths[name].to(dev)
        voice_packs[name] = voice_packs[name].to(dev)
        if name in vl_vps:
            vl_vps[name] = vl_vps[name].to(dev)

    # 4. 1-Shot RMS Gain Calibration (fast, smooth warm start — no discrete basin search needed!)
    group_counts: dict[str, int] = {}
    for g in track_to_group.values():
        group_counts[g] = group_counts.get(g, 0) + 1

    with torch.no_grad():
        for name, syn in synths.items():
            is_vl = name in vocalless_names and vl_melodic is not None
            vp = vl_vps[name] if is_vl else voice_packs[name]
            kick = vl_kick if is_vl else kick_env_t
            grp = track_to_group.get(name, "all")
            if is_vl and grp in vl_aux and group_counts.get(grp, 0) == 1:
                ref_t = vl_aux[grp]
                n_share = 1
            elif (not is_vl) and grp in aux_stems_t and group_counts.get(grp, 0) == 1:
                ref_t = aux_stems_t[grp]
                n_share = 1
            else:
                ref_t = vl_melodic if is_vl else target_melodic
                n_share = max(1, len(vocalless_names) if is_vl else len(synths))

            active_1d = (vp.active.sum(dim=0) > 0.5).float()
            y0 = syn(vp, enable_curves=False, enable_fx_tail=False, kick_env=kick)
            t_rms = _rms_active(ref_t, active_1d)
            y_rms = _rms_active(y0, active_1d) + 1e-6
            g_scale = max(0.08, min(6.0, (t_rms / math.sqrt(n_share)) / y_rms))
            syn.base_gain_log.add_(math.log(g_scale))

        init_mix = sum(
            syn(voice_packs[n], enable_curves=False, enable_fx_tail=True, kick_env=kick_env_t)
            for n, syn in synths.items()
        )
        initial_optA_loss = float(criterion(init_mix, target_melodic, time_weights=v1_time_weights, attack_mask=attack_mask_full).item())
        initial_v3_loss = float(v3_crit(init_mix, target_melodic, time_weights=v1_time_weights).item())
        initial_v1_loss = float(legacy_crit(init_mix, target_melodic, time_weights=v1_time_weights).item())

    loss_history: list[dict] = [{
        "step": 0, "phase": 0,
        "optA_loss": round(initial_optA_loss, 4),
        "v3_loss": round(initial_v3_loss, 4),
        "v1_comparable_loss": round(initial_v1_loss, 4),
    }]

    # =========================================================================
    # PHASE 1: Stage-Locked Base 2D Wavetable + Transient + FX Fit (Vocal-Less)
    # =========================================================================
    if vocalless_names and vl_melodic is not None:
        s1a_end = max(25, int(round(phase1_steps * 0.36)))
        p1_params = [p for n in vocalless_names for _, p in synths[n].base_patch_named_parameters()]
        opt_p1 = torch.optim.Adam(p1_params, lr=lr)
        sched_p1 = torch.optim.lr_scheduler.CosineAnnealingLR(opt_p1, T_max=phase1_steps, eta_min=lr * 0.16)

        for step in range(phase1_steps):
            opt_p1.zero_grad()
            progress = step / max(1, phase1_steps - 1)
            en_fx = step >= s1a_end
            aux_w = (0.32 - 0.24 * progress) if vl_aux else 0.0

            renders = {
                n: synths[n](
                    vl_vps[n], enable_curves=False, enable_fx_tail=en_fx,
                    enable_transients=True, kick_env=vl_kick,
                )
                for n in vocalless_names
            }
            mix_vl = sum(renders.values())
            vl_tw = vl_clean_dry if not en_fx else vl_clean_full
            loss_vl = criterion(mix_vl, vl_melodic, time_weights=vl_tw, attack_mask=vl_attack_mask)

            loss_aux = mix_vl.new_tensor(0.0)
            if aux_w > 0.0:
                for grp_name, grp_targ in vl_aux.items():
                    grp_mems = [renders[n] for n in vocalless_names if track_to_group.get(n) == grp_name]
                    if grp_mems:
                        loss_aux = loss_aux + criterion(
                            sum(grp_mems), grp_targ, time_weights=vl_tw, attack_mask=vl_attack_mask
                        )
                loss_aux = aux_w * loss_aux

            loss_reg = sum(synths[n].regularization_loss(enable_curves=False) for n in vocalless_names)
            loss_tot = loss_vl + loss_aux + loss_reg
            loss_tot.backward()
            torch.nn.utils.clip_grad_norm_(p1_params, 2.0)
            opt_p1.step()
            sched_p1.step()

            if step in (0, s1a_end - 1, s1a_end, phase1_steps - 1) or (step + 1) % 35 == 0:
                stage_tag = "1a-dry" if not en_fx else "1b-fx"
                rec = {
                    "step": step + 1, "phase": 1, "stage": stage_tag,
                    "vocalless_loss": round(float(loss_vl.item()), 4),
                    "aux_loss": round(float(loss_aux.item()), 4),
                }
                loss_history.append(rec)
                print(
                    f"  [{song_id}] P1[{stage_tag:6s}] {step+1:3d}/{phase1_steps} "
                    f"vl_loss={rec['vocalless_loss']:.4f} aux={rec['aux_loss']:.4f} ({time.time()-t_wall0:.1f}s)",
                    flush=True,
                )

    # =========================================================================
    # PHASE 1-VO: Vocal-Only Tracks (2D TF Vocal Bleed Mask)
    # =========================================================================
    if vocal_only_names:
        with torch.no_grad():
            frozen_vl_sum = (
                sum(synths[n](voice_packs[n], enable_curves=False, kick_env=kick_env_t) for n in vocalless_names)
                if vocalless_names
                else torch.zeros_like(target_melodic)
            )
        p1vo_steps = max(60, int(round(phase1_steps * 0.65)))
        p1vo_params = [p for n in vocal_only_names for _, p in synths[n].base_patch_named_parameters()]
        opt_p1vo = torch.optim.Adam(p1vo_params, lr=lr * 0.95)
        sched_p1vo = torch.optim.lr_scheduler.CosineAnnealingLR(opt_p1vo, T_max=p1vo_steps, eta_min=lr * 0.16)

        for step in range(p1vo_steps):
            opt_p1vo.zero_grad()
            en_fx = step >= (p1vo_steps // 3)
            renders_vo = {
                n: synths[n](voice_packs[n], enable_curves=False, enable_fx_tail=en_fx, kick_env=kick_env_t)
                for n in vocal_only_names
            }
            mix_full = frozen_vl_sum + sum(renders_vo.values())
            loss_mix = criterion(
                mix_full, target_melodic,
                time_weights=phase2_time_weights, attack_mask=attack_mask_full,
                vocal_audio=vocal_t, vocal_mask_alpha=2.5,
            )
            # Guide vocal-only tracks (like electric bass!) directly with their clean aux stem if available
            loss_aux_vo = mix_full.new_tensor(0.0)
            if aux_stems_t:
                for grp_name, grp_targ in aux_stems_t.items():
                    grp_mems = [renders_vo[n] for n in vocal_only_names if track_to_group.get(n) == grp_name]
                    if grp_mems:
                        loss_aux_vo = loss_aux_vo + 0.45 * criterion(
                            sum(grp_mems), grp_targ,
                            time_weights=phase2_time_weights, attack_mask=attack_mask_full,
                            vocal_audio=vocal_t, vocal_mask_alpha=2.5,
                        )
            loss_reg = sum(synths[n].regularization_loss(enable_curves=False) for n in vocal_only_names)
            (loss_mix + loss_aux_vo + loss_reg).backward()
            torch.nn.utils.clip_grad_norm_(p1vo_params, 2.0)
            opt_p1vo.step()
            sched_p1vo.step()
        print(
            f"  [{song_id}] P1-VO ({vocal_only_names}) {p1vo_steps} steps -> "
            f"masked={float(loss_mix.item()):.4f} ({time.time()-t_wall0:.1f}s)",
            flush=True,
        )

    # Snapshot clean vocal-less base parameters for gentle soft anchor in Phase 2/3
    clean_anchors: list[tuple[torch.nn.Parameter, torch.Tensor]] = []
    for n in vocalless_names:
        for pname, p in synths[n].base_patch_named_parameters():
            if pname != "base_gain_log":
                clean_anchors.append((p, p.detach().clone()))

    def anchor_penalty(weight: float) -> torch.Tensor:
        if not clean_anchors or weight <= 0.0:
            return target_melodic.new_tensor(0.0)
        acc = target_melodic.new_tensor(0.0)
        for p, ref in clean_anchors:
            acc = acc + ((p - ref) ** 2).mean()
        return weight * (acc / len(clean_anchors))

    # =========================================================================
    # PHASE 2: Full-Clip Macro Automation Curves + Joint 2D Wavetable Polish
    # =========================================================================
    base_params_all = [p for s in synths.values() for _, p in s.base_patch_named_parameters()]
    curve_params_all = [
        p for s in synths.values()
        for pn, p in s.named_parameters() if pn in s.curve_parameter_names()
    ]
    all_params = base_params_all + curve_params_all

    opt_p2 = torch.optim.Adam([
        {"params": base_params_all, "lr": lr * 0.35},
        {"params": curve_params_all, "lr": lr * 0.85},
    ])
    sched_p2 = torch.optim.lr_scheduler.CosineAnnealingLR(opt_p2, T_max=phase2_steps, eta_min=lr * 0.14)
    aux_zero_step = max(1, int(round(phase2_steps * 0.60)))

    for step in range(phase2_steps):
        opt_p2.zero_grad()
        aux_w = 0.18 * (1.0 - step / float(aux_zero_step)) if (aux_stems_t and step < aux_zero_step) else 0.0

        renders = {
            n: syn(voice_packs[n], enable_curves=True, kick_env=kick_env_t)
            for n, syn in synths.items()
        }
        mix_sum = sum(renders.values())
        loss_mix = criterion(
            mix_sum, target_melodic,
            time_weights=p2_clean_weights, attack_mask=attack_mask_full,
            vocal_audio=vocal_t, vocal_mask_alpha=2.0,
        )
        loss_aux = mix_sum.new_tensor(0.0)
        if aux_w > 0.0:
            for grp_name, grp_targ in aux_stems_t.items():
                grp_mems = [renders[n] for n, g in track_to_group.items() if g == grp_name]
                if grp_mems:
                    loss_aux = loss_aux + criterion(
                        sum(grp_mems), grp_targ,
                        time_weights=p2_clean_weights, attack_mask=attack_mask_full,
                        vocal_audio=vocal_t, vocal_mask_alpha=2.0,
                    )
            loss_aux = aux_w * loss_aux

        loss_reg = sum(s.regularization_loss(enable_curves=True, curve_weight=1.0) for s in synths.values())
        loss_anc = anchor_penalty(0.05)
        (loss_mix + loss_aux + loss_reg + loss_anc).backward()
        torch.nn.utils.clip_grad_norm_(all_params, 2.0)
        opt_p2.step()
        sched_p2.step()

        if step == 0 or (step + 1) % 30 == 0 or step == phase2_steps - 1:
            with torch.no_grad():
                v1_l = float(legacy_crit(mix_sum, target_melodic, time_weights=v1_time_weights).item())
                v3_l = float(v3_crit(mix_sum, target_melodic, time_weights=v1_time_weights).item())
            rec = {
                "step": phase1_steps + step + 1, "phase": 2,
                "optA_masked_loss": round(float(loss_mix.item()), 4),
                "v3_loss": round(v3_l, 4),
                "v1_comparable_loss": round(v1_l, 4),
            }
            loss_history.append(rec)
            print(
                f"  [{song_id}] P2 step {step+1:3d}/{phase2_steps} "
                f"optA={rec['optA_masked_loss']:.4f} v3_eq={rec['v3_loss']:.4f} "
                f"v1_eq={rec['v1_comparable_loss']:.4f} ({time.time()-t_wall0:.1f}s)",
                flush=True,
            )

    # =========================================================================
    # PHASE 3: Low-LR Pure Mix Polish (aux_weight = 0.0)
    # =========================================================================
    opt_p3 = torch.optim.Adam(all_params, lr=0.007)
    sched_p3 = torch.optim.lr_scheduler.CosineAnnealingLR(opt_p3, T_max=phase3_steps, eta_min=0.0015)

    for step in range(phase3_steps):
        opt_p3.zero_grad()
        renders = {
            n: syn(voice_packs[n], enable_curves=True, kick_env=kick_env_t)
            for n, syn in synths.items()
        }
        mix_sum = sum(renders.values())
        loss_mix = criterion(
            mix_sum, target_melodic,
            time_weights=p2_clean_weights, attack_mask=attack_mask_full,
            vocal_audio=vocal_t, vocal_mask_alpha=2.0,
        )
        loss_reg = sum(s.regularization_loss(enable_curves=True, curve_weight=0.65) for s in synths.values())
        loss_anc = anchor_penalty(0.03)
        (loss_mix + loss_reg + loss_anc).backward()
        torch.nn.utils.clip_grad_norm_(all_params, 2.0)
        opt_p3.step()
        sched_p3.step()

    # 5. Final Evaluation & Exact Apples-to-Apples v3 Comparison!
    with torch.no_grad():
        final_renders_t = {
            name: syn(voice_packs[name], enable_curves=True, kick_env=kick_env_t)
            for name, syn in synths.items()
        }
        rebuilt_melodic_t = sum(final_renders_t.values())
        final_optA_loss = float(criterion(
            rebuilt_melodic_t, target_melodic, time_weights=v1_time_weights, attack_mask=attack_mask_full
        ).item())
        final_v3_eq = float(v3_crit(rebuilt_melodic_t, target_melodic, time_weights=v1_time_weights).item())
        final_v3_vl_eq = (
            float(v3_crit(rebuilt_melodic_t, target_melodic, time_weights=vocalless_mask).item())
            if float(vocalless_mask.sum().item()) > 1024
            else final_v3_eq
        )
        final_v1_eq = float(legacy_crit(rebuilt_melodic_t, target_melodic, time_weights=v1_time_weights).item())
        final_v1_vl_eq = (
            float(legacy_crit(rebuilt_melodic_t, target_melodic, time_weights=vocalless_mask).item())
            if float(vocalless_mask.sum().item()) > 1024
            else final_v1_eq
        )

    diagnostics = compute_residual_diagnostics(
        rebuilt_melodic_t, target_melodic, verified_by_track, sr=sr, vocal_2t=vocal_t
    )

    final_renders = {k: v.cpu().numpy() for k, v in final_renders_t.items()}
    rebuilt_melodic = rebuilt_melodic_t.cpu().numpy()
    orig_melodic_2t = melodic_np.T
    drums_2t = drums_np.T
    backing_2t = backing_np.T
    rebuilt_with_drums = rebuilt_melodic + drums_2t
    residual_melodic = orig_melodic_2t - rebuilt_melodic

    c_orig = spectral_centroid_series(orig_melodic_2t, sr, n_bins=48)
    c_reb = spectral_centroid_series(rebuilt_melodic, sr, n_bins=48)
    cent_corr = (
        float(np.corrcoef(c_orig, c_reb)[0, 1])
        if np.std(c_orig) > 1e-6 and np.std(c_reb) > 1e-6
        else 0.0
    )

    # Pull sibling Synth-Match v3 renders for apples-to-apples A/B and exact metric comparison!
    baseline_metrics: dict = {}
    baseline_audio: dict = {}
    v3_sub = out_dir.parent.parent / "synth-match-v3" / song_id
    v3_mp3 = v3_sub / "rebuilt_melodic.mp3"
    if v3_mp3.is_file():
        try:
            v3_wav = load_audio_stereo(v3_mp3, sr=sr, start=0.0, dur=n_samples / sr)
            if len(v3_wav) < n_samples:
                v3_wav = np.pad(v3_wav, ((0, n_samples - len(v3_wav)), (0, 0)))
            v3_t = torch.from_numpy(v3_wav[:n_samples].T.copy()).to(dev)
            with torch.no_grad():
                b_optA = float(criterion(v3_t, target_melodic, time_weights=v1_time_weights, attack_mask=attack_mask_full).item())
                b_v3 = float(v3_crit(v3_t, target_melodic, time_weights=v1_time_weights).item())
                b_v3_vl = (
                    float(v3_crit(v3_t, target_melodic, time_weights=vocalless_mask).item())
                    if float(vocalless_mask.sum().item()) > 1024
                    else b_v3
                )
                b_v1 = float(legacy_crit(v3_t, target_melodic, time_weights=v1_time_weights).item())
            b_diag = compute_residual_diagnostics(v3_t, target_melodic, verified_by_track, sr=sr, vocal_2t=vocal_t)
            baseline_metrics["v3"] = {
                "optA_perceptual_loss": round(b_optA, 4),
                "v3_mix_loss": round(b_v3, 4),
                "v3_vocalless_loss": round(b_v3_vl, 4),
                "v1_comparable_loss": round(b_v1, 4),
                "stereo_side_mid_rebuilt": b_diag["stereo_side_mid_rebuilt"],
                "on_comb_sc": b_diag["on_comb_sc"],
                "on_comb_lowmid_sc": b_diag["on_comb_lowmid_sc"],
                "env_5ms_l1": b_diag["env_5ms_l1"],
            }
            web_prefix = f"../synth-match-v3/{song_id}"
            for key, fname in (
                ("v3_rebuilt_with_drums", "rebuilt_with_drums.mp3"),
                ("v3_rebuilt_melodic", "rebuilt_melodic.mp3"),
                ("v3_rebuilt_full", "rebuilt_full.mp3"),
            ):
                if (v3_sub / fname).is_file():
                    baseline_audio[key] = f"{web_prefix}/{fname}"
        except Exception as exc:
            print(f"  [{song_id}] Warning reading v3 baseline: {exc}", flush=True)

    # 6. Export audio stems, zero-delay WAVs for WebAudio playground, and verified notes.json
    audio_files: dict[str, str] = {}
    save_mp3(out_dir / "orig_backing.mp3", backing_2t, sr)
    audio_files["orig_backing"] = "orig_backing.mp3"
    save_mp3(out_dir / "orig_melodic.mp3", orig_melodic_2t, sr)
    audio_files["orig_melodic"] = "orig_melodic.mp3"
    save_mp3(out_dir / "rebuilt_with_drums.mp3", rebuilt_with_drums, sr)
    audio_files["rebuilt_with_drums"] = "rebuilt_with_drums.mp3"
    save_mp3(out_dir / "rebuilt_melodic.mp3", rebuilt_melodic, sr)
    audio_files["rebuilt_melodic"] = "rebuilt_melodic.mp3"
    save_mp3(out_dir / "residual_melodic.mp3", residual_melodic, sr)
    audio_files["residual_melodic"] = "residual_melodic.mp3"
    save_wav16(out_dir / "drums_only.wav", drums_2t, sr)
    audio_files["drums_only"] = "drums_only.wav"

    if vocal_np is not None:
        v_2t = vocal_np.T
        save_mp3(out_dir / "orig_full.mp3", backing_2t + v_2t, sr)
        save_mp3(out_dir / "rebuilt_full.mp3", rebuilt_with_drums + v_2t, sr)
        save_wav16(out_dir / "vocal_only.wav", v_2t, sr)
        audio_files["orig_full"] = "orig_full.mp3"
        audio_files["rebuilt_full"] = "rebuilt_full.mp3"
        audio_files["vocal_only"] = "vocal_only.wav"

    audio_files.update(baseline_audio)

    synth_exports = []
    playground_notes = {}
    for name, syn in synths.items():
        safe = "".join(c if c.isalnum() else "_" for c in name.lower()).strip("_")
        fname = f"synth_{safe}.mp3"
        save_mp3(out_dir / fname, final_renders[name], sr)
        patch = syn.export_patch(beat_times)
        patch["audio_file"] = fname
        patch["snap_stats"] = asdict(snap_stats[name])
        patch["phase1_mode"] = "vocalless" if name in vocalless_names else "vocal_masked"
        synth_exports.append(patch)
        playground_notes[name] = [
            [round(n.start, 4), round(max(0.04, n.end - n.start), 4), int(n.pitch), round(n.velocity, 3)]
            for n in verified_by_track[name]
        ]
    (out_dir / "notes.json").write_text(json.dumps(playground_notes))

    # 7. Render 5 creative remix presets right away using reconstructed JSON patches!
    remix_files = {}
    if render_remixes:
        kick_remix = extract_kick_envelope(drums_np, sr=sr, bpm=eff_bpm, n_samples=n_samples, allow_beat_fallback=True).to(dev)
        target_rms_mix = max(0.05, float(np.sqrt(np.mean(rebuilt_melodic ** 2))))
        for preset_key, preset_label in REMIX_SPECS:
            r_list = []
            for syn_dict in synth_exports:
                tr_name = syn_dict["name"]
                vp = voice_packs[tr_name]
                syn_r = synth_from_patch_dict(syn_dict, sr, n_samples, vp.n_notes).to(dev)
                apply_remix_preset(syn_r, preset_key)
                with torch.no_grad():
                    r_list.append(syn_r(vp, enable_curves=True, kick_env=kick_remix).cpu().numpy())
            mix_r = sum(r_list)
            cur_rms = float(np.sqrt(np.mean(mix_r ** 2))) + 1e-6
            mix_r = mix_r * max(0.4, min(2.6, target_rms_mix / cur_rms))
            pk = float(np.max(np.abs(mix_r)))
            if pk > 0.94:
                mix_r = 0.94 * np.tanh(mix_r / 0.94)
            fname_syn = f"remix_{preset_key}.mp3"
            save_mp3(out_dir / fname_syn, mix_r, sr)
            with_d = mix_r + drums_2t
            fname_dr = f"remix_{preset_key}_drums.mp3"
            save_mp3(out_dir / fname_dr, with_d, sr)
            full_m = (with_d + vocal_np.T) if vocal_np is not None else with_d
            fname_full = f"remix_{preset_key}_full.mp3"
            save_mp3(out_dir / fname_full, full_m, sr)
            remix_files[preset_key] = {
                "label": preset_label,
                "synths_file": fname_syn,
                "drums_file": fname_dr,
                "full_file": fname_full,
            }

    dropped_tracks = [asdict(st) for st in snap_stats.values() if st.dropped_track_bleed]

    result = {
        "engine": "option-a-track-2d-wavetable",
        "song_id": song_id,
        "title": title,
        "subtitle": subtitle,
        "t0": t0,
        "dur": round(n_samples / sr, 3),
        "sr": sr,
        "bpm": round(eff_bpm, 2),
        "measured_drum_bpm": round(measured_bpm, 2),
        "vocalless_spans": vocalless_spans,
        "kick_hits_detected": n_kicks,
        "wall_time_s": round(time.time() - t_wall0, 1),
        "notes_file": "notes.json",
        "metrics": {
            "initial_optA_loss": round(initial_optA_loss, 4),
            "final_optA_loss": round(final_optA_loss, 4),
            "final_v3_eq_loss": round(final_v3_eq, 4),
            "final_v3_vocalless_loss": round(final_v3_vl_eq, 4),
            "initial_v1_comparable_loss": round(initial_v1_loss, 4),
            "final_v1_comparable_loss": round(final_v1_eq, 4),
            "final_v1_vocalless_loss": round(final_v1_vl_eq, 4),
            "spectral_centroid_corr": round(cent_corr, 4),
            "orig_melodic_rms": round(float(np.sqrt(np.mean(orig_melodic_2t ** 2))), 4),
            "rebuilt_melodic_rms": round(float(np.sqrt(np.mean(rebuilt_melodic ** 2))), 4),
            "baselines": baseline_metrics,
        },
        "residual_diagnostics": diagnostics,
        "dropped_tracks": dropped_tracks,
        "centroid_series": {
            "orig_hz": [round(float(x), 1) for x in c_orig],
            "rebuilt_hz": [round(float(x), 1) for x in c_reb],
        },
        "loss_history": loss_history,
        "audio_files": audio_files,
        "remixes": remix_files,
        "synths": synth_exports,
    }
    (out_dir / "result.json").write_text(json.dumps(result, indent=2))

    v3_cmp = ""
    if "v3" in baseline_metrics:
        b = baseline_metrics["v3"]
        v3_cmp = (
            f" | vs v3: optA {b['optA_perceptual_loss']}->{final_optA_loss:.4f}, "
            f"v1_eq {b['v1_comparable_loss']}->{final_v1_eq:.4f}, "
            f"Side/Mid orig={diagnostics['stereo_side_mid_orig']} v3={b['stereo_side_mid_rebuilt']} optA={diagnostics['stereo_side_mid_rebuilt']}"
        )
    print(
        f"  [{song_id}] DONE in {result['wall_time_s']}s | "
        f"optA={final_optA_loss:.4f} v3_eq={final_v3_eq:.4f} (vl={final_v3_vl_eq:.4f}) "
        f"v1_eq={final_v1_eq:.4f} cent_r={cent_corr:.3f}{v3_cmp}",
        flush=True,
    )
    return result
