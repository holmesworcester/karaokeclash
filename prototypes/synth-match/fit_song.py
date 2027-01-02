"""Joint multi-synth optimizer v2 for karaoke stems + Dettato MIDI.

v2 upgrades:
  - Vocal-bleed rejection gate (per-note & phantom track dropping) + `vocal_gain` fix
  - Kick-driven sidechain envelope extraction from real drums stem (40–110 Hz)
  - Fast forward-only 14-archetype multi-start tournament
  - 3-Phase optimization:
      Phase 1: Clean base-patch fit on cropped vocal-less slices (+ formant Q annealing 1.2 -> 6.0)
      Phase 2: Full-clip beat-synced automation curves + 2D TF vocal mask + soft base-patch anchor
               + aux stem weight annealed completely to 0.0
      Phase 3: Low-LR fine polish on pure mix loss
  - Logs both v1-comparable `final_mix_loss` and strict `vocalless_loss`.
"""
from __future__ import annotations

from dataclasses import asdict
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

_EXTRA_SP = "/mnt/storage/holmes-karaoke/private/voice-transform/env/lib/python3.12/site-packages"
if os.path.isdir(_EXTRA_SP) and _EXTRA_SP not in sys.path:
    sys.path.append(_EXTRA_SP)

import numpy as np
import torch


def select_device() -> torch.device:
    req = os.environ.get("SYNTH_DEVICE", "auto").strip().lower()
    if req == "cpu":
        return torch.device("cpu")
    if req in ("cuda", "rocm", "gpu") or (req == "auto" and torch.cuda.is_available()):
        if torch.cuda.is_available():
            return torch.device("cuda")
    return torch.device("cpu")

from hit_snap import (
    TrackSnapStats,
    VerifiedNote,
    find_vocalless_spans,
    load_audio_stereo,
    read_midi_tracks,
    verify_and_snap_track,
)
from loss import WeightedMultiResSTFTLoss
from super_synth import (
    ARCHETYPE_NAMES_V2,
    DifferentiableSuperSynth,
    VoicePack,
    extract_kick_envelope,
    pack_notes_to_voices,
    slice_voice_pack,
)


def save_mp3(path: Path, stereo: np.ndarray, sr: int) -> None:
    """Encode float32 [2, T] or [T, 2] stereo audio to 192 kbps MP3 via ffmpeg."""
    if stereo.ndim == 2 and stereo.shape[0] == 2 and stereo.shape[1] != 2:
        data = stereo.T
    else:
        data = stereo
    data = np.clip(data.astype(np.float32), -0.99, 0.99)
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", "pipe:0",
        "-c:a", "libmp3lame", "-b:a", "192k", str(path),
    ]
    subprocess.run(cmd, input=data.tobytes(), check=True)


def compute_vocal_weight_map(
    vocal_stereo: np.ndarray | None,
    n_samples: int,
    sr: int,
    quiet_thresh: float = 0.018,
    vocal_floor_weight: float = 0.45,
) -> tuple[torch.Tensor, list[list[float]]]:
    """Build per-sample weight [T] giving 1.0 to vocal-less spans and `vocal_floor_weight` during vocals."""
    spans, rms_blk = find_vocalless_spans(vocal_stereo, n_samples, sr, quiet_thresh=quiet_thresh)
    if vocal_stereo is None or len(vocal_stereo) == 0:
        return torch.ones(n_samples, dtype=torch.float32), spans

    hop = max(1, int(0.10 * sr))
    ratio = np.clip((rms_blk - quiet_thresh) / (quiet_thresh * 3.0), 0.0, 1.0)
    w_blk = 1.0 - (1.0 - vocal_floor_weight) * ratio
    w_samp = np.repeat(w_blk, hop)[:n_samples].astype(np.float32)
    return torch.from_numpy(w_samp), spans


def build_vocalless_mask(spans: list[list[float]], n_samples: int, sr: int) -> tuple[torch.Tensor, list[tuple[int, int]]]:
    """Return binary sample weight [T] (1.0 inside contiguous vocal-less spans) and sample index ranges."""
    mask = np.zeros(n_samples, dtype=np.float32)
    ranges: list[tuple[int, int]] = []
    for a, b in spans:
        s0 = max(0, min(n_samples, int(round(a * sr))))
        s1 = max(0, min(n_samples, int(round(b * sr))))
        if s1 - s0 >= int(0.4 * sr):
            mask[s0:s1] = 1.0
            ranges.append((s0, s1))
    return torch.from_numpy(mask), ranges


def concat_audio_ranges(audio_2t: torch.Tensor, ranges: list[tuple[int, int]]) -> torch.Tensor:
    return torch.cat([audio_2t[:, s0:s1] for s0, s1 in ranges], dim=1)


def concat_1d_ranges(x_1d: torch.Tensor, ranges: list[tuple[int, int]]) -> torch.Tensor:
    return torch.cat([x_1d[s0:s1] for s0, s1 in ranges], dim=0)


def spectral_centroid_series(stereo: np.ndarray, sr: int, n_bins: int = 64) -> np.ndarray:
    """Compute coarse time-series of spectral centroid (Hz) across `n_bins` time slices."""
    mono = np.mean(stereo, axis=0) if stereo.shape[0] == 2 else np.mean(stereo, axis=1)
    n_fft = 1024
    hop = 256
    t_tensor = torch.from_numpy(mono.astype(np.float32))
    spec = torch.stft(t_tensor, n_fft=n_fft, hop_length=hop, window=torch.hann_window(n_fft),
                      return_complex=True).abs().numpy()
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sr)[:, None]
    energy = np.sum(spec, axis=0) + 1e-8
    cent = np.sum(spec * freqs, axis=0) / energy
    edges = np.linspace(0, len(cent), n_bins + 1).astype(int)
    return np.array([float(np.mean(cent[edges[i]:max(edges[i] + 1, edges[i + 1])])) for i in range(n_bins)])


def _rms_active(sig_2t: torch.Tensor, active_1d: torch.Tensor) -> float:
    mask = active_1d > 0.5
    if int(mask.sum().item()) < 64:
        return float(torch.sqrt(torch.mean(sig_2t * sig_2t)).item())
    sel = sig_2t[:, mask]
    return float(torch.sqrt(torch.mean(sel * sel)).item())


@torch.no_grad()
def run_archetype_tournament(
    synths: dict[str, DifferentiableSuperSynth],
    snap_stats: dict[str, TrackSnapStats],
    track_to_group: dict[str, str],
    vocalless_names: list[str],
    vocal_only_names: list[str],
    vl_vps: dict[str, VoicePack],
    full_vps: dict[str, VoicePack],
    vl_melodic: torch.Tensor | None,
    vl_aux: dict[str, torch.Tensor],
    vl_kick: torch.Tensor | None,
    target_melodic: torch.Tensor,
    aux_stems_t: dict[str, torch.Tensor],
    kick_env_t: torch.Tensor,
    vocal_t: torch.Tensor | None,
    criterion: WeightedMultiResSTFTLoss,
    song_id: str,
) -> dict[str, dict]:
    """Fast forward-only 14-archetype multi-start tournament per synth (§C1)."""
    t0 = time.time()
    winners: dict[str, dict] = {}
    group_counts: dict[str, int] = {}
    for g in track_to_group.values():
        group_counts[g] = group_counts.get(g, 0) + 1

    # Pass 1: Solo screening of all 14 archetypes with optimal scalar gain matching
    top_candidates: dict[str, list[tuple[float, str, float]]] = {}
    for name, syn in synths.items():
        is_vl = (name in vocalless_names) and (vl_melodic is not None)
        vp = vl_vps[name] if is_vl else full_vps[name]
        kick = vl_kick if is_vl else kick_env_t
        grp = track_to_group.get(name, "all")

        # Prefer dedicated auxiliary stem if this track is the sole member of that stem group
        if is_vl and grp in vl_aux and group_counts.get(grp, 0) == 1:
            targ = vl_aux[grp]
            vox_mask = None
        elif (not is_vl) and grp in aux_stems_t and group_counts.get(grp, 0) == 1:
            targ = aux_stems_t[grp]
            vox_mask = vocal_t
        elif is_vl:
            targ = vl_melodic
            vox_mask = None
        else:
            targ = target_melodic
            vox_mask = vocal_t

        active_1d = (vp.active.sum(dim=0) > 0.5).float()
        if float(active_1d.sum().item()) < 128:
            active_1d = torch.ones(vp.n_samples, dtype=torch.float32, device=targ.device)
        targ_rms = _rms_active(targ, active_1d)
        # If multiple tracks share the target mix, scale solo candidate slightly below full mix RMS
        n_sharing = max(1, len(vocalless_names) if is_vl else len(synths))
        gain_target_rms = targ_rms / math.sqrt(n_sharing) if (grp not in aux_stems_t or group_counts.get(grp, 0) > 1) else targ_rms

        st = snap_stats[name]
        scores: list[tuple[float, str, float]] = []
        for arch in ARCHETYPE_NAMES_V2:
            syn.apply_archetype_init(arch, attack_init=st.suggested_attack_s, decay_init=st.suggested_decay_s)
            y = syn(vp, enable_curves=False, kick_env=kick, formant_max_q=2.0)
            y_rms = _rms_active(y, active_1d) + 1e-6
            g_scale = max(0.08, min(6.0, gain_target_rms / y_rms))
            sc = float(criterion(y * g_scale, targ, time_weights=active_1d, vocal_audio=vox_mask, vocal_mask_alpha=2.0).item())
            scores.append((sc, arch, g_scale))

        scores.sort(key=lambda x: x[0])
        top_candidates[name] = scores
        best_sc, best_arch, best_g = scores[0]
        syn.apply_archetype_init(best_arch, attack_init=st.suggested_attack_s, decay_init=st.suggested_decay_s)
        syn.base_gain_log.add_(math.log(best_g))
        winners[name] = {
            "archetype": best_arch,
            "solo_loss": round(best_sc, 4),
            "runner_up": scores[1][1] if len(scores) > 1 else best_arch,
        }

    # Pass 2: Greedy joint-mix coordinate screening across vocal-less tracks (when >= 2 tracks)
    if vl_melodic is not None and len(vocalless_names) >= 2:
        cur_renders = {
            n: synths[n](vl_vps[n], enable_curves=False, kick_env=vl_kick, formant_max_q=2.0)
            for n in vocalless_names
        }
        for name in vocalless_names:
            syn = synths[name]
            st = snap_stats[name]
            vp = vl_vps[name]
            others = sum(cur_renders[k] for k in vocalless_names if k != name)
            residual = vl_melodic - others
            active_1d = (vp.active.sum(dim=0) > 0.5).float()
            res_rms = max(0.02, _rms_active(residual, active_1d))

            best_joint = float("inf")
            best_choice = (winners[name]["archetype"], 1.0, None)
            # Screen top-6 solo candidates against the joint vocal-less mix
            for _, arch, _ in top_candidates[name][:6]:
                syn.apply_archetype_init(arch, attack_init=st.suggested_attack_s, decay_init=st.suggested_decay_s)
                y = syn(vp, enable_curves=False, kick_env=vl_kick, formant_max_q=2.0)
                y_rms = _rms_active(y, active_1d) + 1e-6
                g_scale = max(0.08, min(6.0, res_rms / y_rms))
                y_scaled = y * g_scale
                joint_sc = float(criterion(others + y_scaled, vl_melodic).item())
                if joint_sc < best_joint:
                    best_joint = joint_sc
                    best_choice = (arch, g_scale, y_scaled)

            win_arch, win_g, win_render = best_choice
            syn.apply_archetype_init(win_arch, attack_init=st.suggested_attack_s, decay_init=st.suggested_decay_s)
            syn.base_gain_log.add_(math.log(win_g))
            cur_renders[name] = win_render
            winners[name]["archetype"] = win_arch
            winners[name]["joint_vl_loss"] = round(best_joint, 4)

    summary_str = ", ".join(f"{k}->{v['archetype']}" for k, v in winners.items())
    print(f"  [{song_id}] Tournament ({time.time() - t0:.1f}s): {summary_str}", flush=True)
    return winners


def fit_song_clip(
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
    bpm: float,
    vocal_path: Path | None = None,
    vocal_gain: float = 1.0,
    aux_stem_paths: dict[str, Path] | None = None,
    sr: int = 24000,
    phase1_steps: int = 140,
    phase2_steps: int = 120,
    phase3_steps: int = 40,
    steps: int | None = None,
    max_voices: int = 7,
    beats_per_point: float = 2.0,
    lr: float = 0.042,
) -> dict:
    """Fit all pitched MIDI tracks jointly using the v2 3-phase vocal-clean pipeline."""
    t_wall0 = time.time()
    n_threads = int(os.environ.get("SYNTH_THREADS", "10"))
    torch.set_num_threads(n_threads)
    device = select_device()
    dev_desc = f"{device} ({torch.cuda.get_device_name(0)})" if device.type == "cuda" else "cpu"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Allow legacy `steps` argument to scale phases proportionally if provided
    if steps is not None:
        phase1_steps = max(30, int(round(steps * 0.45)))
        phase2_steps = max(30, int(round(steps * 0.40)))
        phase3_steps = max(15, steps - phase1_steps - phase2_steps)

    # 1. Load stereo audio targets (+ v2 bugfix: apply vocal_gain here!)
    backing_np = load_audio_stereo(backing_path, sr=sr, start=t0, dur=dur)
    drums_np = load_audio_stereo(drums_path, sr=sr, start=t0, dur=dur)
    n_samples = min(len(backing_np), len(drums_np))
    backing_np = backing_np[:n_samples]
    drums_np = drums_np[:n_samples]
    melodic_np = backing_np - drums_np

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

    target_melodic = torch.from_numpy(melodic_np.T.copy())  # [2, T]
    vocal_t = torch.from_numpy(vocal_np.T.copy()) if vocal_np is not None else None
    kick_env_t = extract_kick_envelope(drums_np, sr=sr, bpm=bpm, n_samples=n_samples)
    n_kicks = int((kick_env_t > 0.05).sum().item())

    # v1-comparable time weights (0.45 floor) + Phase 2 weights (0.75 floor + 2D TF mask) + strict vocal-less mask
    v1_time_weights, vocalless_spans = compute_vocal_weight_map(
        vocal_np, n_samples, sr, vocal_floor_weight=0.45
    )
    phase2_time_weights, _ = compute_vocal_weight_map(
        vocal_np, n_samples, sr, vocal_floor_weight=0.75
    )
    vocalless_mask, vl_ranges = build_vocalless_mask(vocalless_spans, n_samples, sr)
    vl_total_s = sum(s1 - s0 for s0, s1 in vl_ranges) / float(sr)

    print(
        f"  [{song_id}] Device={dev_desc} | Vocal-less={vl_total_s:.1f}s/{n_samples/sr:.1f}s ({len(vl_ranges)} spans) "
        f"| detected {n_kicks} kick hits",
        flush=True,
    )

    # 2. Read MIDI tracks and run Classical Harmonic Hit Verification + Vocal-Bleed Gate
    raw_tracks = read_midi_tracks(midi_path, t0=t0, t1=t0 + n_samples / sr)
    bar_sec = 4.0 * 60.0 / bpm
    beat_step_s = beats_per_point * 60.0 / bpm
    n_beats = max(4, int(round((n_samples / sr) / beat_step_s)) + 1)
    beat_times = np.linspace(0.0, n_samples / sr, n_beats).tolist()

    synths: dict[str, DifferentiableSuperSynth] = {}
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
        elif "other" in aux_stems_np:
            ref_audio = aux_stems_np["other"]
            grp = "other"
        else:
            ref_audio = melodic_np
            grp = "all"

        verified, stats = verify_and_snap_track(
            raw_notes,
            ref_audio,
            sr,
            track_name=tr_name,
            bar_sec=bar_sec,
            vocal_audio=vocal_np,
        )
        snap_stats[tr_name] = stats
        if stats.dropped_track_bleed:
            print(
                f"  [{song_id}] Track {tr_name!r:16s}: DROPPED (phantom vocal-bleed track: "
                f"{stats.dropped_vocal_bleed}/{stats.deflammed_count} notes matched vocals)",
                flush=True,
            )
            continue
        if len(verified) < 2:
            continue

        vp = pack_notes_to_voices(verified, n_samples, sr, max_voices=max_voices)
        synth = DifferentiableSuperSynth(
            name=tr_name,
            sr=sr,
            n_samples=n_samples,
            n_beats=n_beats,
            n_notes=vp.n_notes,
            bpm=bpm,
            attack_init=stats.suggested_attack_s,
            decay_init=stats.suggested_decay_s,
        )
        synths[tr_name] = synth
        voice_packs[tr_name] = vp
        track_to_group[tr_name] = grp
        verified_by_track[tr_name] = verified
        print(
            f"  [{song_id}] Track {tr_name!r:16s}: raw={stats.raw_count:3d} -> kept={stats.kept_count:3d} "
            f"(ghosts={stats.dropped_ghosts:2d}, vox_bleed={stats.dropped_vocal_bleed:2d}) "
            f"class={stats.attack_class} rise={stats.median_rise_ms:.1f}ms "
            f"med_snap={stats.median_abs_shift_ms:.1f}ms voices={vp.n_voices}",
            flush=True,
        )

    if not synths:
        raise RuntimeError(f"No usable MIDI tracks found for {song_id}")

    # 3. Partition synths into vocal-less-eligible vs vocal-only fallback (§A2)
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
            if n_vl_notes >= 8 or vl_active_s >= 2.0:
                vocalless_names.append(name)
                vl_vps[name] = vl_vp
            else:
                vocal_only_names.append(name)
        else:
            vocal_only_names.append(name)

    print(
        f"  [{song_id}] Phase 1 partition: vocal-less={vocalless_names} | vocal-only={vocal_only_names}",
        flush=True,
    )

    criterion = WeightedMultiResSTFTLoss(fft_sizes=(256, 512, 1024, 2048)).to(device)

    # Move models and tensors to selected device (ROCm GPU when available, else CPU)
    if device.type != "cpu":
        target_melodic = target_melodic.to(device)
        if vocal_t is not None:
            vocal_t = vocal_t.to(device)
        kick_env_t = kick_env_t.to(device)
        v1_time_weights = v1_time_weights.to(device)
        phase2_time_weights = phase2_time_weights.to(device)
        vocalless_mask = vocalless_mask.to(device)
        aux_stems_t = {g: t.to(device) for g, t in aux_stems_t.items()}
        if vl_melodic is not None:
            vl_melodic = vl_melodic.to(device)
        if vl_kick is not None:
            vl_kick = vl_kick.to(device)
        vl_aux = {g: t.to(device) for g, t in vl_aux.items()}
        synths = {n: s.to(device) for n, s in synths.items()}
        voice_packs = {n: vp.to(device) for n, vp in voice_packs.items()}
        vl_vps = {n: vp.to(device) for n, vp in vl_vps.items()}

    # 4. Fast Forward-Only 14-Archetype Multi-Start Tournament (§C1)
    tournament_winners = run_archetype_tournament(
        synths=synths,
        snap_stats=snap_stats,
        track_to_group=track_to_group,
        vocalless_names=vocalless_names,
        vocal_only_names=vocal_only_names,
        vl_vps=vl_vps,
        full_vps=voice_packs,
        vl_melodic=vl_melodic,
        vl_aux=vl_aux,
        vl_kick=vl_kick,
        target_melodic=target_melodic,
        aux_stems_t=aux_stems_t,
        kick_env_t=kick_env_t,
        vocal_t=vocal_t,
        criterion=criterion,
        song_id=song_id,
    )

    # Measure initial v1-comparable full-clip loss and strict vocal-less loss right after tournament
    with torch.no_grad():
        init_mix = sum(
            syn(voice_packs[n], enable_curves=False, kick_env=kick_env_t, formant_max_q=2.0)
            for n, syn in synths.items()
        )
        initial_mix_loss = float(criterion(init_mix, target_melodic, time_weights=v1_time_weights).item())
        initial_vl_loss = (
            float(criterion(init_mix, target_melodic, time_weights=vocalless_mask).item())
            if float(vocalless_mask.sum().item()) > 1024
            else initial_mix_loss
        )

    loss_history: list[dict] = [{
        "step": 0,
        "phase": 0,
        "mix_loss": round(initial_mix_loss, 4),
        "vocalless_loss": round(initial_vl_loss, 4),
        "aux_loss": 0.0,
        "total_loss": round(initial_mix_loss, 4),
    }]

    # =========================================================================
    # PHASE 1A: Clean Base-Patch Fit strictly on Vocal-Less Slices (§A2, §C2)
    # =========================================================================
    if vocalless_names and vl_melodic is not None:
        p1_params = [p for n in vocalless_names for _, p in synths[n].base_patch_named_parameters()]
        opt_p1 = torch.optim.Adam(p1_params, lr=lr)
        sched_p1 = torch.optim.lr_scheduler.CosineAnnealingLR(opt_p1, T_max=phase1_steps, eta_min=lr * 0.18)

        for step in range(phase1_steps):
            opt_p1.zero_grad()
            progress = step / max(1, phase1_steps - 1)
            # Coarse-to-fine formant Q annealing (1.2 -> 6.0 over first 60 steps)
            q_anneal = min(1.0, step / max(1.0, min(60.0, phase1_steps * 0.45)))
            formant_max_q = 1.2 + 4.8 * q_anneal
            aux_w = (0.40 - 0.30 * progress) if vl_aux else 0.0

            renders = {
                n: synths[n](vl_vps[n], enable_curves=False, kick_env=vl_kick, formant_max_q=formant_max_q)
                for n in vocalless_names
            }
            mix_vl = sum(renders.values())
            loss_vl = criterion(mix_vl, vl_melodic)

            loss_aux = mix_vl.new_tensor(0.0)
            if aux_w > 0.0:
                for grp_name, grp_targ in vl_aux.items():
                    grp_mems = [renders[n] for n in vocalless_names if track_to_group.get(n) == grp_name]
                    if grp_mems:
                        loss_aux = loss_aux + criterion(sum(grp_mems), grp_targ)
                loss_aux = aux_w * loss_aux

            loss_reg = sum(synths[n].regularization_loss(enable_curves=False) for n in vocalless_names)
            loss_tot = loss_vl + loss_aux + loss_reg
            loss_tot.backward()
            torch.nn.utils.clip_grad_norm_(p1_params, 2.5)
            opt_p1.step()
            sched_p1.step()

            if step == 0 or (step + 1) % 35 == 0 or step == phase1_steps - 1:
                rec = {
                    "step": step + 1,
                    "phase": 1,
                    "mix_loss": round(float(loss_vl.item()), 4),
                    "vocalless_loss": round(float(loss_vl.item()), 4),
                    "aux_loss": round(float(loss_aux.item()), 4),
                    "total_loss": round(float(loss_tot.item()), 4),
                }
                loss_history.append(rec)
                print(
                    f"  [{song_id}] P1 step {step+1:3d}/{phase1_steps} "
                    f"vl_loss={rec['vocalless_loss']:.4f} aux={rec['aux_loss']:.4f} "
                    f"maxQ={formant_max_q:.1f} ({time.time()-t_wall0:.1f}s)",
                    flush=True,
                )

    # =========================================================================
    # PHASE 1B: Vocal-Only Track Base-Patch Fit (2D TF Vocal Mask, frozen P1A)
    # =========================================================================
    if vocal_only_names:
        with torch.no_grad():
            frozen_vl_sum = (
                sum(
                    synths[n](voice_packs[n], enable_curves=False, kick_env=kick_env_t, formant_max_q=6.0)
                    for n in vocalless_names
                )
                if vocalless_names
                else torch.zeros_like(target_melodic)
            )
        p1b_steps = max(45, phase1_steps // 2)
        p1b_params = [p for n in vocal_only_names for _, p in synths[n].base_patch_named_parameters()]
        opt_p1b = torch.optim.Adam(p1b_params, lr=lr * 0.9)
        sched_p1b = torch.optim.lr_scheduler.CosineAnnealingLR(opt_p1b, T_max=p1b_steps, eta_min=lr * 0.18)

        for step in range(p1b_steps):
            opt_p1b.zero_grad()
            q_anneal = min(1.0, step / max(1.0, p1b_steps * 0.5))
            formant_max_q = 1.2 + 4.8 * q_anneal
            renders_vo = {
                n: synths[n](voice_packs[n], enable_curves=False, kick_env=kick_env_t, formant_max_q=formant_max_q)
                for n in vocal_only_names
            }
            mix_full = frozen_vl_sum + sum(renders_vo.values())
            loss_mix = criterion(
                mix_full, target_melodic,
                time_weights=phase2_time_weights, vocal_audio=vocal_t, vocal_mask_alpha=2.5,
            )
            loss_reg = sum(synths[n].regularization_loss(enable_curves=False) for n in vocal_only_names)
            loss_tot = loss_mix + loss_reg
            loss_tot.backward()
            torch.nn.utils.clip_grad_norm_(p1b_params, 2.5)
            opt_p1b.step()
            sched_p1b.step()
        print(
            f"  [{song_id}] P1B vocal-only ({vocal_only_names}) {p1b_steps} steps -> "
            f"masked_loss={float(loss_mix.item()):.4f} ({time.time()-t_wall0:.1f}s)",
            flush=True,
        )

    # Snapshot clean vocal-less base-patch parameters for soft anchoring in Phase 2/3
    clean_anchors: list[tuple[torch.nn.Parameter, torch.Tensor]] = []
    for n in vocalless_names:
        for pname, p in synths[n].base_patch_named_parameters():
            # Allow base_gain_log to balance freely against curves; anchor timbral params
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
    # PHASE 2: Full-Clip Macro Automation Curves + 2D TF Vocal Mask (§A3, §C2)
    # =========================================================================
    base_params_all = [p for s in synths.values() for _, p in s.base_patch_named_parameters()]
    curve_params_all = [
        p for s in synths.values()
        for pn, p in s.named_parameters() if pn in s.curve_parameter_names()
    ]
    all_params = base_params_all + curve_params_all

    opt_p2 = torch.optim.Adam([
        {"params": base_params_all, "lr": lr * 0.30},
        {"params": curve_params_all, "lr": lr * 0.85},
    ])
    sched_p2 = torch.optim.lr_scheduler.CosineAnnealingLR(opt_p2, T_max=phase2_steps, eta_min=lr * 0.14)
    aux_zero_step = max(1, int(round(phase2_steps * 0.67)))

    for step in range(phase2_steps):
        opt_p2.zero_grad()
        # Anneal aux_stem_weight completely to 0.0 by step ~80 of Phase 2!
        if aux_stems_t and step < aux_zero_step:
            aux_w = 0.22 * (1.0 - step / float(aux_zero_step))
        else:
            aux_w = 0.0

        renders = {
            n: syn(voice_packs[n], enable_curves=True, kick_env=kick_env_t, formant_max_q=6.0)
            for n, syn in synths.items()
        }
        mix_sum = sum(renders.values())
        loss_mix = criterion(
            mix_sum, target_melodic,
            time_weights=phase2_time_weights, vocal_audio=vocal_t, vocal_mask_alpha=2.0,
        )
        loss_aux = mix_sum.new_tensor(0.0)
        if aux_w > 0.0:
            for grp_name, grp_targ in aux_stems_t.items():
                grp_mems = [renders[n] for n, g in track_to_group.items() if g == grp_name]
                if grp_mems:
                    loss_aux = loss_aux + criterion(
                        sum(grp_mems), grp_targ,
                        time_weights=phase2_time_weights, vocal_audio=vocal_t, vocal_mask_alpha=2.0,
                    )
            loss_aux = aux_w * loss_aux

        loss_reg = sum(s.regularization_loss(enable_curves=True, curve_weight=1.0) for s in synths.values())
        loss_anc = anchor_penalty(0.08)
        loss_tot = loss_mix + loss_aux + loss_reg + loss_anc
        loss_tot.backward()
        torch.nn.utils.clip_grad_norm_(all_params, 2.5)
        opt_p2.step()
        sched_p2.step()

        if step == 0 or (step + 1) % 30 == 0 or step == phase2_steps - 1:
            with torch.no_grad():
                v1_l = float(criterion(mix_sum, target_melodic, time_weights=v1_time_weights).item())
                vl_l = (
                    float(criterion(mix_sum, target_melodic, time_weights=vocalless_mask).item())
                    if float(vocalless_mask.sum().item()) > 1024
                    else v1_l
                )
            rec = {
                "step": phase1_steps + step + 1,
                "phase": 2,
                "mix_loss": round(v1_l, 4),
                "masked_loss": round(float(loss_mix.item()), 4),
                "vocalless_loss": round(vl_l, 4),
                "aux_loss": round(float(loss_aux.item()), 4),
                "total_loss": round(float(loss_tot.item()), 4),
            }
            loss_history.append(rec)
            print(
                f"  [{song_id}] P2 step {step+1:3d}/{phase2_steps} "
                f"mix={rec['mix_loss']:.4f} masked={rec['masked_loss']:.4f} "
                f"vl={rec['vocalless_loss']:.4f} aux={rec['aux_loss']:.4f} ({time.time()-t_wall0:.1f}s)",
                flush=True,
            )

    # =========================================================================
    # PHASE 3: Low-LR Fine Polish on Pure Mix Loss (aux_weight = 0.0) (§C2)
    # =========================================================================
    opt_p3 = torch.optim.Adam(all_params, lr=0.006)
    sched_p3 = torch.optim.lr_scheduler.CosineAnnealingLR(opt_p3, T_max=phase3_steps, eta_min=0.0015)

    for step in range(phase3_steps):
        opt_p3.zero_grad()
        renders = {
            n: syn(voice_packs[n], enable_curves=True, kick_env=kick_env_t, formant_max_q=6.0)
            for n, syn in synths.items()
        }
        mix_sum = sum(renders.values())
        loss_mix = criterion(
            mix_sum, target_melodic,
            time_weights=phase2_time_weights, vocal_audio=vocal_t, vocal_mask_alpha=2.0,
        )
        loss_reg = sum(s.regularization_loss(enable_curves=True, curve_weight=0.65) for s in synths.values())
        loss_anc = anchor_penalty(0.05)
        loss_tot = loss_mix + loss_reg + loss_anc
        loss_tot.backward()
        torch.nn.utils.clip_grad_norm_(all_params, 2.0)
        opt_p3.step()
        sched_p3.step()

        if step == phase3_steps - 1 or (step + 1) % 20 == 0:
            with torch.no_grad():
                v1_l = float(criterion(mix_sum, target_melodic, time_weights=v1_time_weights).item())
                vl_l = (
                    float(criterion(mix_sum, target_melodic, time_weights=vocalless_mask).item())
                    if float(vocalless_mask.sum().item()) > 1024
                    else v1_l
                )
            rec = {
                "step": phase1_steps + phase2_steps + step + 1,
                "phase": 3,
                "mix_loss": round(v1_l, 4),
                "masked_loss": round(float(loss_mix.item()), 4),
                "vocalless_loss": round(vl_l, 4),
                "aux_loss": 0.0,
                "total_loss": round(float(loss_tot.item()), 4),
            }
            loss_history.append(rec)
            print(
                f"  [{song_id}] P3 step {step+1:3d}/{phase3_steps} "
                f"mix={rec['mix_loss']:.4f} masked={rec['masked_loss']:.4f} "
                f"vl={rec['vocalless_loss']:.4f} ({time.time()-t_wall0:.1f}s)",
                flush=True,
            )

    # 5. Final renders, metrics, v1 comparison, and exports
    with torch.no_grad():
        final_renders_t = {
            name: syn(voice_packs[name], enable_curves=True, kick_env=kick_env_t, formant_max_q=6.0)
            for name, syn in synths.items()
        }
        rebuilt_melodic_t = sum(final_renders_t.values())
        final_mix_loss = float(criterion(rebuilt_melodic_t, target_melodic, time_weights=v1_time_weights).item())
        final_masked_loss = float(criterion(
            rebuilt_melodic_t, target_melodic,
            time_weights=phase2_time_weights, vocal_audio=vocal_t, vocal_mask_alpha=2.0,
        ).item())
        final_vl_loss = (
            float(criterion(rebuilt_melodic_t, target_melodic, time_weights=vocalless_mask).item())
            if float(vocalless_mask.sum().item()) > 1024
            else final_mix_loss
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

    # Load archived v1 baseline metrics if available for clean v1 vs v2 delta tracking
    v1_metrics = {}
    v1_dir = out_dir.parent / "v1" / song_id
    v1_res_path = v1_dir / "result.json"
    if v1_res_path.is_file():
        try:
            v1_res = json.loads(v1_res_path.read_text())
            v1_metrics["v1_final_mix_loss"] = v1_res["metrics"]["final_mix_loss"]
            v1_metrics["v1_centroid_corr"] = v1_res["metrics"]["spectral_centroid_corr"]
            v1_mp3 = v1_dir / "rebuilt_melodic.mp3"
            if v1_mp3.is_file():
                v1_wav = load_audio_stereo(v1_mp3, sr=sr, start=0.0, dur=n_samples / sr)
                if len(v1_wav) < n_samples:
                    v1_wav = np.pad(v1_wav, ((0, n_samples - len(v1_wav)), (0, 0)))
                v1_t = torch.from_numpy(v1_wav[:n_samples].T.copy()).to(device)
                with torch.no_grad():
                    v1_vl = (
                        float(criterion(v1_t, target_melodic, time_weights=vocalless_mask).item())
                        if float(vocalless_mask.sum().item()) > 1024
                        else float(criterion(v1_t, target_melodic, time_weights=v1_time_weights).item())
                    )
                v1_metrics["v1_vocalless_loss"] = round(v1_vl, 4)
        except Exception as exc:
            print(f"  [{song_id}] Warning reading v1 baseline: {exc}", flush=True)

    # Save audio tracks
    audio_files = {}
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

    if vocal_np is not None:
        v_2t = vocal_np.T
        save_mp3(out_dir / "orig_full.mp3", backing_2t + v_2t, sr)
        save_mp3(out_dir / "rebuilt_full.mp3", rebuilt_with_drums + v_2t, sr)
        audio_files["orig_full"] = "orig_full.mp3"
        audio_files["rebuilt_full"] = "rebuilt_full.mp3"

    # Link archived v1 audio for same-playhead Original vs v1 vs v2 A/B/C comparison
    v1_audio_files = {}
    if v1_dir.is_dir():
        for k, fname in (
            ("v1_rebuilt_with_drums", "rebuilt_with_drums.mp3"),
            ("v1_rebuilt_melodic", "rebuilt_melodic.mp3"),
            ("v1_rebuilt_full", "rebuilt_full.mp3"),
        ):
            if (v1_dir / fname).is_file():
                v1_audio_files[k] = f"../v1/{song_id}/{fname}"

    # Remove stale solo files from dropped phantom tracks before writing current solos
    for old_solo in out_dir.glob("synth_*.mp3"):
        old_solo.unlink(missing_ok=True)
    solo_files = {}
    for name, wav in final_renders.items():
        slug = "".join(c if c.isalnum() else "_" for c in name.lower()).strip("_")
        fname = f"synth_{slug}.mp3"
        save_mp3(out_dir / fname, wav, sr)
        solo_files[name] = fname

    metrics = {
        "initial_mix_loss": round(initial_mix_loss, 4),
        "final_mix_loss": round(final_mix_loss, 4),
        "final_masked_mix_loss": round(final_masked_loss, 4),
        "initial_vocalless_loss": round(initial_vl_loss, 4),
        "final_vocalless_loss": round(final_vl_loss, 4),
        "loss_reduction_pct": round(
            100.0 * (initial_mix_loss - final_mix_loss) / max(1e-6, initial_mix_loss), 1
        ),
        "spectral_centroid_corr": round(cent_corr, 3),
        "orig_melodic_rms": round(float(np.sqrt(np.mean(orig_melodic_2t ** 2))), 4),
        "rebuilt_melodic_rms": round(float(np.sqrt(np.mean(rebuilt_melodic ** 2))), 4),
        **v1_metrics,
    }

    result = {
        "version": 2,
        "song_id": song_id,
        "title": title,
        "subtitle": subtitle,
        "sr": sr,
        "t0": t0,
        "duration": round(n_samples / sr, 3),
        "bpm": bpm,
        "n_kicks_detected": n_kicks,
        "elapsed_s": round(time.time() - t_wall0, 1),
        "vocalless_spans": vocalless_spans,
        "tournament_winners": tournament_winners,
        "metrics": metrics,
        "centroid_series": {
            "times": [round(t, 2) for t in np.linspace(0.0, n_samples / sr, len(c_orig)).tolist()],
            "orig_hz": [round(float(v), 1) for v in c_orig],
            "rebuilt_hz": [round(float(v), 1) for v in c_reb],
        },
        "loss_history": loss_history,
        "snap_stats": {name: asdict(st) for name, st in snap_stats.items()},
        "synths": [syn.export_patch(beat_times) for syn in synths.values()],
        "audio_files": audio_files,
        "v1_audio_files": v1_audio_files,
        "solo_files": solo_files,
    }
    (out_dir / "result.json").write_text(json.dumps(result, indent=2))
    v1_delta_str = ""
    if "v1_final_mix_loss" in v1_metrics:
        v1_delta_str = (
            f" | vs v1: {v1_metrics['v1_final_mix_loss']:.4f} -> {final_mix_loss:.4f} "
            f"(vl: {v1_metrics.get('v1_vocalless_loss', 0):.4f} -> {final_vl_loss:.4f})"
        )
    print(
        f"==> [{song_id}] DONE in {result['elapsed_s']}s | "
        f"mix_loss {initial_mix_loss:.4f} -> {final_mix_loss:.4f} | "
        f"vl_loss={final_vl_loss:.4f} | centroid_corr={cent_corr:.3f}{v1_delta_str}",
        flush=True,
    )
    return result
