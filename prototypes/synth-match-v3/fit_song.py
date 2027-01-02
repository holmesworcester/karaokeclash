"""Joint multi-synth optimizer v3 — Hybrid Basin Search + Stage-Locked Vocal-Clean Pipeline.

v3 upgrades over v1/v2:
  - Drum-stem BPM estimation (`estimate_bpm_from_drums`) — never trusts MIDI dummy 120 BPM
  - GM-label-blind Phase 0 tournament:
      * 16 archetypes across 4 explicit families (subtractive, supersaw, dx7_fm, formant_plucked)
      * Closed-form gain + 3-point coarse LP calibration per archetype (eliminates step-0 LP/gain masking)
      * 2-pass coordinate multi-track screening + enforced family diversity
      * Hyperband successive halving (Top-3 distinct families x 22 dry-core Adam steps on vocal-less slice)
  - Stage-locked Phase 1 (eliminates EQ/filter & reverb/release cannibalization):
      * Stage 1a: Dry core only (EQ flat, wavetable off, delay/reverb off) + osc_temp & formant Q annealing
      * Mid-run targeted basin-escape probes (FM Bessel-zero jump, saw<->pulse/unison flip, formant jump)
      * Stage 1b: Unlock tempo-synced delay & bright/dark reverb -> unlock zero-mean/zero-tilt Body EQ & wavetable
  - Phase 2: Full-clip beat-synced curves + 2D TF vocal mask + soft clean-patch anchor + aux_weight -> 0.0
  - Phase 3: Low-LR fine polish on pure v3 mix loss
  - Logs v3 loss, apples-to-apples v1-comparable loss, cross-start basin spread, and 4-bucket residual diagnostics.
"""
from __future__ import annotations

from dataclasses import asdict
import json
import math
import os
from pathlib import Path
import subprocess
import time
import numpy as np
import torch

from hit_snap import (
    TrackSnapStats,
    VerifiedNote,
    estimate_bpm_from_drums,
    find_vocalless_spans,
    load_audio_stereo,
    read_midi_tracks,
    verify_and_snap_track,
)
from loss import (
    LegacyV1STFTLoss,
    WeightedMultiResSTFTLoss,
    compute_clean_note_weights,
    compute_residual_diagnostics,
)
from super_synth import (
    ARCHETYPE_FAMILIES,
    ARCHETYPE_NAMES_V3,
    ARCHETYPE_TO_FAMILY,
    DifferentiableSuperSynth,
    VoicePack,
    extract_kick_envelope,
    pack_notes_to_voices,
    slice_voice_pack,
)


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


def compute_vocal_weight_map(
    vocal_stereo: np.ndarray | None,
    n_samples: int,
    sr: int,
    quiet_thresh: float = 0.018,
    vocal_floor_weight: float = 0.45,
) -> tuple[torch.Tensor, list[list[float]]]:
    """Per-sample weight [T]: 1.0 in vocal-less spans, `vocal_floor_weight` during vocals."""
    spans, rms_blk = find_vocalless_spans(vocal_stereo, n_samples, sr, quiet_thresh=quiet_thresh)
    if vocal_stereo is None or len(vocal_stereo) == 0:
        return torch.ones(n_samples, dtype=torch.float32), spans

    hop = max(1, int(0.10 * sr))
    ratio = np.clip((rms_blk - quiet_thresh) / (quiet_thresh * 3.0), 0.0, 1.0)
    w_blk = 1.0 - (1.0 - vocal_floor_weight) * ratio
    w_samp = np.repeat(w_blk, hop)[:n_samples].astype(np.float32)
    return torch.from_numpy(w_samp), spans


def build_vocalless_mask(spans: list[list[float]], n_samples: int, sr: int) -> tuple[torch.Tensor, list[tuple[int, int]]]:
    """Return binary sample weight [T] and sample index ranges inside contiguous vocal-less spans."""
    mask = np.zeros(n_samples, dtype=np.float32)
    ranges: list[tuple[int, int]] = []
    for a, b in spans:
        s0 = max(0, min(n_samples, int(round(a * sr))))
        s1 = max(0, min(n_samples, int(round(b * sr))))
        if s1 - s0 >= int(0.4 * sr):
            mask[s0:s1] = 1.0
            ranges.append((s0, s1))
    return torch.from_numpy(mask), ranges


def cap_sample_ranges(
    ranges: list[tuple[int, int]],
    max_samples: int,
    active_1d: torch.Tensor | None = None,
) -> list[tuple[int, int]]:
    """Select up to `max_samples` from `ranges`, choosing the sub-window with highest note activity."""
    total = sum(s1 - s0 for s0, s1 in ranges)
    if total <= max_samples or active_1d is None:
        out: list[tuple[int, int]] = []
        rem = max_samples
        for s0, s1 in ranges:
            if rem <= 0:
                break
            take = min(rem, s1 - s0)
            if take >= 1024:
                out.append((s0, s0 + take))
                rem -= take
        return out

    # Pick the contiguous max_samples window inside the vocal-less ranges with highest track activity!
    best_range: list[tuple[int, int]] = []
    best_score = -1.0
    step = max(1024, max_samples // 6)
    for s0, s1 in ranges:
        if s1 - s0 <= max_samples:
            sc = float(active_1d[s0:s1].sum().item())
            if sc > best_score:
                best_score = sc
                best_range = [(s0, s1)]
        else:
            pos = s0
            while pos + max_samples <= s1:
                sc = float(active_1d[pos : pos + max_samples].sum().item())
                if sc > best_score:
                    best_score = sc
                    best_range = [(pos, pos + max_samples)]
                pos += step
            sc_end = float(active_1d[s1 - max_samples : s1].sum().item())
            if sc_end > best_score:
                best_score = sc_end
                best_range = [(s1 - max_samples, s1)]
    return best_range if best_range else cap_sample_ranges(ranges, max_samples, active_1d=None)


def concat_audio_ranges(audio_2t: torch.Tensor, ranges: list[tuple[int, int]]) -> torch.Tensor:
    return torch.cat([audio_2t[:, s0:s1] for s0, s1 in ranges], dim=1)


def concat_1d_ranges(x_1d: torch.Tensor, ranges: list[tuple[int, int]]) -> torch.Tensor:
    return torch.cat([x_1d[s0:s1] for s0, s1 in ranges], dim=0)


def spectral_centroid_series(stereo: np.ndarray, sr: int, n_bins: int = 48) -> np.ndarray:
    mono = np.mean(stereo, axis=0) if stereo.shape[0] == 2 else np.mean(stereo, axis=1)
    n_fft, hop = 1024, 256
    spec = torch.stft(
        torch.from_numpy(mono.astype(np.float32)), n_fft=n_fft, hop_length=hop,
        window=torch.hann_window(n_fft), return_complex=True,
    ).abs().numpy()
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sr)[:, None]
    cent = np.sum(spec * freqs, axis=0) / (np.sum(spec, axis=0) + 1e-8)
    edges = np.linspace(0, len(cent), n_bins + 1).astype(int)
    return np.array([float(np.mean(cent[edges[i] : max(edges[i] + 1, edges[i + 1])])) for i in range(n_bins)])


def _rms_active(sig_2t: torch.Tensor, active_1d: torch.Tensor) -> float:
    mask = active_1d > 0.5
    if int(mask.sum().item()) < 64:
        return float(torch.sqrt(torch.mean(sig_2t * sig_2t)).item())
    sel = sig_2t[:, mask]
    return float(torch.sqrt(torch.mean(sel * sel)).item())


def _clone_state(syn: DifferentiableSuperSynth) -> dict[str, torch.Tensor]:
    return {k: v.detach().clone() for k, v in syn.state_dict().items()}


def run_hybrid_basin_tournament(
    synths: dict[str, DifferentiableSuperSynth],
    snap_stats: dict[str, TrackSnapStats],
    track_to_group: dict[str, str],
    vocalless_names: list[str],
    short_vl_vps: dict[str, VoicePack],
    full_vps: dict[str, VoicePack],
    short_vl_melodic: torch.Tensor | None,
    short_vl_aux: dict[str, torch.Tensor],
    short_vl_kick: torch.Tensor | None,
    target_melodic: torch.Tensor,
    aux_stems_t: dict[str, torch.Tensor],
    kick_env_t: torch.Tensor,
    vocal_t: torch.Tensor | None,
    criterion: WeightedMultiResSTFTLoss,
    song_id: str,
    hyperband_steps: int = 20,
    lr: float = 0.048,
) -> dict[str, dict]:
    """GM-label-blind hybrid basin tournament (§6 C2):
      1. Gain + 3-point coarse LP calibration across all 16 archetypes (dry core only)
      2. Enforced 4-family diversity (best from subtractive, supersaw, dx7_fm, formant_plucked)
      3. 2-pass coordinate multi-track screening -> Top-3 distinct families per track
      4. Hyperband successive halving (20 dry-core Adam steps per promoted family) -> winner + basin spread
    """
    t0 = time.time()
    winners: dict[str, dict] = {}
    group_counts: dict[str, int] = {}
    for g in track_to_group.values():
        group_counts[g] = group_counts.get(g, 0) + 1

    # Helper: select the compact screening slice & target for a track
    def _screen_context(name: str):
        is_vl = (name in vocalless_names) and (short_vl_melodic is not None)
        vp = short_vl_vps[name] if is_vl else full_vps[name]
        kick = short_vl_kick if is_vl else kick_env_t
        grp = track_to_group.get(name, "all")
        if is_vl and grp in short_vl_aux and group_counts.get(grp, 0) == 1:
            targ = short_vl_aux[grp]
            vox_m = None
            is_solo_stem = True
        elif (not is_vl) and grp in aux_stems_t and group_counts.get(grp, 0) == 1:
            targ = aux_stems_t[grp]
            vox_m = vocal_t
            is_solo_stem = True
        elif is_vl:
            targ = short_vl_melodic
            vox_m = None
            is_solo_stem = False
        else:
            # Cap full-clip screening for vocal-only tracks to first 10s of active audio
            max_s = min(target_melodic.shape[1], int(10.0 * vp.sr))
            vp = slice_voice_pack(vp, [(0, max_s)])
            targ = target_melodic[:, :max_s]
            kick = kick_env_t[:max_s]
            vox_m = vocal_t[:, :max_s] if vocal_t is not None else None
            is_solo_stem = False
        return is_vl, vp, kick, targ, vox_m, is_solo_stem

    # Pass 1: Calibrated (Gain + 3 LP Octaves) Solo Screening across all 16 archetypes
    family_champs: dict[str, dict[str, tuple[float, str, float, float]]] = {}
    with torch.no_grad():
        for name, syn in synths.items():
            is_vl, vp, kick, targ, vox_m, is_solo_stem = _screen_context(name)
            active_1d = (vp.active.sum(dim=0) > 0.5).float()
            if float(active_1d.sum().item()) < 128:
                active_1d = torch.ones(vp.n_samples, dtype=torch.float32, device=vp.freq.device)
            targ_rms = _rms_active(targ, active_1d)
            n_share = 1 if is_solo_stem else max(1, len(vocalless_names) if is_vl else len(synths))
            gain_target = targ_rms / math.sqrt(n_share)

            st = snap_stats[name]
            fam_best: dict[str, tuple[float, str, float, float]] = {}
            all_scores: list[tuple[float, str, float, float]] = []

            for arch in ARCHETYPE_NAMES_V3:
                best_lp_sc = float("inf")
                best_lp_shift = 0.0
                best_g = 1.0
                for lp_shift_oct in (-1.0, 0.0, 1.0):
                    syn.apply_archetype_init(arch, attack_init=st.suggested_attack_s, decay_init=st.suggested_decay_s)
                    syn.base_lp_log.add_(lp_shift_oct * math.log(2.0))
                    y = syn(
                        vp, enable_curves=False, enable_fx_tail=False,
                        enable_body_eq=False, enable_wavetable=False,
                        kick_env=kick, formant_max_q=1.8, osc_temp=1.4,
                    )
                    y_rms = _rms_active(y, active_1d) + 1e-6
                    g_scale = max(0.08, min(6.0, gain_target / y_rms))
                    sc = float(criterion(
                        y * g_scale, targ, time_weights=active_1d,
                        vocal_audio=vox_m, vocal_mask_alpha=2.0, include_env=False,
                    ).item())
                    if sc < best_lp_sc:
                        best_lp_sc = sc
                        best_lp_shift = lp_shift_oct
                        best_g = g_scale
                entry = (best_lp_sc, arch, best_lp_shift, best_g)
                all_scores.append(entry)
                fam = ARCHETYPE_TO_FAMILY[arch]
                if fam not in fam_best or best_lp_sc < fam_best[fam][0]:
                    fam_best[fam] = entry

            family_champs[name] = fam_best
            all_scores.sort(key=lambda x: x[0])
            top_sc, top_arch, top_lp, top_g = all_scores[0]
            syn.apply_archetype_init(top_arch, attack_init=st.suggested_attack_s, decay_init=st.suggested_decay_s)
            syn.base_lp_log.add_(top_lp * math.log(2.0))
            syn.base_gain_log.add_(math.log(top_g))
            winners[name] = {
                "archetype": top_arch,
                "family": ARCHETYPE_TO_FAMILY[top_arch],
                "solo_calibrated_loss": round(top_sc, 4),
            }

    # Pass 2: 2-Pass Coordinate Joint-Mix Screening for vocal-less tracks (preserves family diversity!)
    promoted_by_track: dict[str, list[tuple[str, float, float]]] = {}
    if short_vl_melodic is not None and len(vocalless_names) >= 2:
        with torch.no_grad():
            cur_renders = {
                n: synths[n](
                    short_vl_vps[n], enable_curves=False, enable_fx_tail=False,
                    enable_body_eq=False, enable_wavetable=False,
                    kick_env=short_vl_kick, formant_max_q=1.8, osc_temp=1.4,
                )
                for n in vocalless_names
            }
            for coord_pass in range(2):
                for name in vocalless_names:
                    syn = synths[name]
                    st = snap_stats[name]
                    vp = short_vl_vps[name]
                    others = sum(cur_renders[k] for k in vocalless_names if k != name)
                    residual = short_vl_melodic - others
                    active_1d = (vp.active.sum(dim=0) > 0.5).float()
                    res_rms = max(0.02, _rms_active(residual, active_1d))

                    fam_ranked: list[tuple[float, str, float, float, torch.Tensor]] = []
                    for fam, (_, arch, lp_shift, _) in family_champs[name].items():
                        syn.apply_archetype_init(arch, attack_init=st.suggested_attack_s, decay_init=st.suggested_decay_s)
                        syn.base_lp_log.add_(lp_shift * math.log(2.0))
                        y = syn(
                            vp, enable_curves=False, enable_fx_tail=False,
                            enable_body_eq=False, enable_wavetable=False,
                            kick_env=short_vl_kick, formant_max_q=1.8, osc_temp=1.4,
                        )
                        y_rms = _rms_active(y, active_1d) + 1e-6
                        g_scale = max(0.08, min(6.0, res_rms / y_rms))
                        y_sc = y * g_scale
                        jsc = float(criterion(others + y_sc, short_vl_melodic, include_env=False).item())
                        fam_ranked.append((jsc, arch, lp_shift, g_scale, y_sc))

                    fam_ranked.sort(key=lambda x: x[0])
                    best_j, best_a, best_lp, best_g, best_y = fam_ranked[0]
                    syn.apply_archetype_init(best_a, attack_init=st.suggested_attack_s, decay_init=st.suggested_decay_s)
                    syn.base_lp_log.add_(best_lp * math.log(2.0))
                    syn.base_gain_log.add_(math.log(best_g))
                    cur_renders[name] = best_y
                    if coord_pass == 1:
                        promoted_by_track[name] = [(a, lp, g) for _, a, lp, g, _ in fam_ranked[:3]]
    else:
        for name in synths:
            fam_list = sorted(family_champs[name].values(), key=lambda x: x[0])
            promoted_by_track[name] = [(a, lp, g) for _, a, lp, g in fam_list[:3]]

    # Fill promoted list for any vocal-only tracks
    for name in synths:
        if name not in promoted_by_track:
            fam_list = sorted(family_champs[name].values(), key=lambda x: x[0])
            promoted_by_track[name] = [(a, lp, g) for _, a, lp, g in fam_list[:3]]

    # Pass 3: Hyperband Successive Halving (Top-3 diverse families x `hyperband_steps` dry-core Adam!)
    if hyperband_steps > 0:
        with torch.no_grad():
            vl_renders = (
                {
                    n: synths[n](
                        short_vl_vps[n], enable_curves=False, enable_fx_tail=False,
                        enable_body_eq=False, enable_wavetable=False,
                        kick_env=short_vl_kick, formant_max_q=1.8, osc_temp=1.4,
                    )
                    for n in vocalless_names
                }
                if short_vl_melodic is not None
                else {}
            )

        for name, syn in synths.items():
            is_vl, vp, kick, targ, vox_m, _ = _screen_context(name)
            st = snap_stats[name]
            use_joint_vl = is_vl and (short_vl_melodic is not None) and (len(vocalless_names) >= 2)
            others = sum(vl_renders[k] for k in vocalless_names if k != name) if use_joint_vl else None
            hb_target = short_vl_melodic if use_joint_vl else targ
            active_1d = (vp.active.sum(dim=0) > 0.5).float()

            trial_results: list[tuple[float, str, dict[str, torch.Tensor]]] = []
            for arch, lp_shift, g_scale in promoted_by_track[name]:
                syn.apply_archetype_init(arch, attack_init=st.suggested_attack_s, decay_init=st.suggested_decay_s)
                with torch.no_grad():
                    syn.base_lp_log.add_(lp_shift * math.log(2.0))
                    syn.base_gain_log.add_(math.log(g_scale))

                params = syn.dry_core_parameters()
                opt = torch.optim.Adam(params, lr=lr)
                for h_step in range(hyperband_steps):
                    opt.zero_grad()
                    temp = 1.8 - 0.6 * (h_step / max(1, hyperband_steps - 1))
                    y = syn(
                        vp, enable_curves=False, enable_fx_tail=False,
                        enable_body_eq=False, enable_wavetable=False,
                        kick_env=kick, formant_max_q=2.0, osc_temp=temp,
                    )
                    mix_y = (others + y) if use_joint_vl else y
                    l_val = criterion(
                        mix_y, hb_target,
                        time_weights=None if use_joint_vl else active_1d,
                        vocal_audio=None if use_joint_vl else vox_m,
                        vocal_mask_alpha=2.0, include_env=True,
                    )
                    l_reg = syn.regularization_loss(enable_curves=False, enable_body_eq=False, enable_wavetable=False)
                    (l_val + l_reg).backward()
                    torch.nn.utils.clip_grad_norm_(params, 2.0)
                    opt.step()

                with torch.no_grad():
                    y_fin = syn(
                        vp, enable_curves=False, enable_fx_tail=False,
                        enable_body_eq=False, enable_wavetable=False,
                        kick_env=kick, formant_max_q=2.0, osc_temp=1.2,
                    )
                    mix_fin = (others + y_fin) if use_joint_vl else y_fin
                    fin_loss = float(criterion(
                        mix_fin, hb_target,
                        time_weights=None if use_joint_vl else active_1d,
                        vocal_audio=None if use_joint_vl else vox_m,
                        vocal_mask_alpha=2.0, include_env=True,
                    ).item())
                trial_results.append((fin_loss, arch, _clone_state(syn)))

            trial_results.sort(key=lambda x: x[0])
            best_loss, best_arch, best_state = trial_results[0]
            syn.load_state_dict(best_state)
            syn.archetype_name = best_arch
            if use_joint_vl:
                with torch.no_grad():
                    vl_renders[name] = syn(
                        short_vl_vps[name], enable_curves=False, enable_fx_tail=False,
                        enable_body_eq=False, enable_wavetable=False,
                        kick_env=short_vl_kick, formant_max_q=2.0, osc_temp=1.2,
                    )
            losses = [r[0] for r in trial_results]
            winners[name].update({
                "archetype": best_arch,
                "family": ARCHETYPE_TO_FAMILY[best_arch],
                "hyperband_loss": round(best_loss, 4),
                "hyperband_candidates": {r[1]: round(r[0], 4) for r in trial_results},
                "basin_spread": round(max(losses) - min(losses), 4) if len(losses) > 1 else 0.0,
            })

    summary_str = ", ".join(
        f"{k}->{v['archetype']}(spread={v.get('basin_spread', 0.0):.3f})" for k, v in winners.items()
    )
    print(f"  [{song_id}] Hybrid Tournament ({time.time() - t0:.1f}s): {summary_str}", flush=True)
    return winners


def run_basin_escape_probes(
    synths: dict[str, DifferentiableSuperSynth],
    vocalless_names: list[str],
    short_vl_vps: dict[str, VoicePack],
    short_vl_melodic: torch.Tensor,
    short_vl_kick: torch.Tensor | None,
    criterion: WeightedMultiResSTFTLoss,
    song_id: str,
    probe_steps: int = 16,
    lr: float = 0.045,
) -> list[dict]:
    """Mid-run targeted basin-escape probes after Stage 1a (§6 C3):
      Tests 3 structured jumps (FM Bessel-zero lobe, saw<->pulse/unison flip, formant vowel)
      per track on the compact vocal-less slice; accepts only strict improvements (> 0.015).
    """
    accepted: list[dict] = []
    if not vocalless_names:
        return accepted

    with torch.no_grad():
        cur_renders = {
            n: synths[n](
                short_vl_vps[n], enable_curves=False, enable_fx_tail=False,
                enable_body_eq=False, enable_wavetable=False,
                kick_env=short_vl_kick, formant_max_q=4.0, osc_temp=1.0,
            )
            for n in vocalless_names
        }
        base_loss = float(criterion(sum(cur_renders.values()), short_vl_melodic).item())

    if base_loss < 0.42:
        return accepted  # Already in an excellent basin

    # Probe up to 3 loudest vocal-less tracks
    ranked = sorted(
        vocalless_names,
        key=lambda n: float(torch.sqrt(torch.mean(cur_renders[n] ** 2)).item()),
        reverse=True,
    )[:3]

    for name in ranked:
        syn = synths[name]
        vp = short_vl_vps[name]
        others = sum(cur_renders[k] for k in vocalless_names if k != name) if len(vocalless_names) > 1 else None
        saved_state = _clone_state(syn)
        best_loss = base_loss
        best_state = None
        best_probe = None

        probes = ("fm_bessel_jump", "saw_pulse_flip", "supersaw_wide_jump", "formant_vowel_jump")
        for probe in probes:
            syn.load_state_dict(saved_state)
            with torch.no_grad():
                if probe == "fm_bessel_jump":
                    syn.osc_logits[3].add_(2.2)
                    # Jump FM body + tine depths across first Bessel zero (beta ~2.4-2.7)
                    syn.fm_body_depths_raw.copy_(torch.tensor([1.1, 1.3, 0.7, 0.5]))
                    syn.fm_tine_depths_raw.copy_(torch.tensor([1.0, 0.8, 0.6, 0.5]))
                    syn.fm_env_amt_raw.fill_(1.2)
                    syn.base_lp_log.clamp_(min=math.log(2200.0))
                elif probe == "saw_pulse_flip":
                    s0, p0 = float(syn.osc_logits[0]), float(syn.osc_logits[1])
                    syn.osc_logits[0].fill_(p0 + 0.5)
                    syn.osc_logits[1].fill_(s0 + 0.5)
                    syn.unison_detune_raw.mul_(-1.0)
                elif probe == "supersaw_wide_jump":
                    syn.osc_logits[0].add_(2.2)
                    syn.osc_logits[2].sub_(1.6)
                    syn.unison_mix_raw.fill_(1.7)
                    syn.stereo_spread_raw.fill_(1.9)
                    syn.unison_detune_raw.fill_(0.25)
                    syn.base_lp_log.clamp_(min=math.log(1600.0))
                elif probe == "formant_vowel_jump":
                    syn.formant_mix_raw.fill_(0.8)
                    syn.formant_f1_raw.fill_(-1.1)  # ~480 Hz
                    syn.formant_f2_raw.fill_(-1.5)  # ~1320 Hz
                    syn.formant_q1_raw.fill_(0.2)
                    syn.formant_q2_raw.fill_(0.2)

            params = syn.dry_core_parameters()
            opt = torch.optim.Adam(params, lr=lr)
            for _ in range(probe_steps):
                opt.zero_grad()
                y = syn(
                    vp, enable_curves=False, enable_fx_tail=False,
                    enable_body_eq=False, enable_wavetable=False,
                    kick_env=short_vl_kick, formant_max_q=4.0, osc_temp=1.0,
                )
                mix_y = (others + y) if others is not None else y
                loss_p = criterion(mix_y, short_vl_melodic) + syn.regularization_loss(
                    enable_curves=False, enable_body_eq=False, enable_wavetable=False
                )
                loss_p.backward()
                torch.nn.utils.clip_grad_norm_(params, 2.0)
                opt.step()

            with torch.no_grad():
                y_fin = syn(
                    vp, enable_curves=False, enable_fx_tail=False,
                    enable_body_eq=False, enable_wavetable=False,
                    kick_env=short_vl_kick, formant_max_q=4.0, osc_temp=1.0,
                )
                mix_fin = (others + y_fin) if others is not None else y_fin
                cand_loss = float(criterion(mix_fin, short_vl_melodic).item())
                if cand_loss < best_loss - 0.015:
                    best_loss = cand_loss
                    best_state = _clone_state(syn)
                    best_probe = probe

        if best_state is not None:
            syn.load_state_dict(best_state)
            with torch.no_grad():
                cur_renders[name] = syn(
                    vp, enable_curves=False, enable_fx_tail=False,
                    enable_body_eq=False, enable_wavetable=False,
                    kick_env=short_vl_kick, formant_max_q=4.0, osc_temp=1.0,
                )
            accepted.append({
                "track": name,
                "probe": best_probe,
                "loss_before": round(base_loss, 4),
                "loss_after": round(best_loss, 4),
            })
            print(
                f"  [{song_id}] Basin-escape ACCEPTED on {name!r}: {best_probe} "
                f"({base_loss:.4f} -> {best_loss:.4f})",
                flush=True,
            )
            base_loss = best_loss
        else:
            syn.load_state_dict(saved_state)

    return accepted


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
    bpm: float | None = None,
    vocal_path: Path | None = None,
    vocal_gain: float = 1.0,
    aux_stem_paths: dict[str, Path] | None = None,
    sr: int = 24000,
    phase1_steps: int = 80,
    phase2_steps: int = 65,
    phase3_steps: int = 25,
    hyperband_steps: int = 12,
    steps: int | None = None,
    max_voices: int = 6,
    beats_per_point: float = 2.0,
    lr: float = 0.042,
    device: str | torch.device | None = None,
) -> dict:
    """Fit all pitched MIDI tracks jointly using the v3 trap-fixed hybrid pipeline."""
    t_wall0 = time.time()
    n_threads = int(os.environ.get("SYNTH_THREADS", "8"))
    torch.set_num_threads(n_threads)
    if device is not None:
        dev = torch.device(device)
    else:
        env_dev = os.environ.get("SYNTH_DEVICE")
        if env_dev:
            dev = torch.device(env_dev)
        else:
            dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    out_dir.mkdir(parents=True, exist_ok=True)

    if steps is not None:
        phase1_steps = max(35, int(round(steps * 0.45)))
        phase2_steps = max(30, int(round(steps * 0.40)))
        phase3_steps = max(15, steps - phase1_steps - phase2_steps)

    # 1. Load stereo audio targets + measure true BPM from drums stem!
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
        f"  [{song_id}] Device={dev_label} | BPM={eff_bpm:.1f} (drum_est={measured_bpm:.1f}) | "
        f"Vocal-less={vl_total_s:.1f}s/{n_samples/sr:.1f}s ({len(vl_ranges)} spans) | kicks={n_kicks}",
        flush=True,
    )

    # 2. Classical Harmonic Hit Verification + Vocal-Bleed Rejection Gate
    raw_tracks = read_midi_tracks(midi_path, t0=t0, t1=t0 + n_samples / sr)
    bar_sec = 4.0 * 60.0 / eff_bpm
    beat_step_s = beats_per_point * 60.0 / eff_bpm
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
                f"{stats.dropped_vocal_bleed}/{stats.deflammed_count} notes matched vocals)",
                flush=True,
            )
            continue
        if len(verified) < 2:
            continue

        vp = pack_notes_to_voices(verified, n_samples, sr, max_voices=max_voices)
        synth = DifferentiableSuperSynth(
            name=tr_name, sr=sr, n_samples=n_samples, n_beats=n_beats,
            n_notes=vp.n_notes, bpm=eff_bpm,
            attack_init=stats.suggested_attack_s, decay_init=stats.suggested_decay_s,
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

    # 3. Partition vocal-less vs vocal-only tracks + compact <=10s slice for Phase 0 & Probes
    vocalless_names: list[str] = []
    vocal_only_names: list[str] = []
    vl_vps: dict[str, VoicePack] = {}
    short_vl_vps: dict[str, VoicePack] = {}

    vl_melodic = concat_audio_ranges(target_melodic, vl_ranges) if vl_ranges else None
    vl_kick = concat_1d_ranges(kick_env_t, vl_ranges) if vl_ranges else None
    vl_aux = {g: concat_audio_ranges(t, vl_ranges) for g, t in aux_stems_t.items()} if vl_ranges else {}

    # Pick the 6s vocal-less window that maximizes multi-track overlap (so late-entering pads like synth voice are active!)
    if vl_ranges and voice_packs:
        # Weight rarer tracks higher so pads entering later pull the window onto them
        joint_act = torch.zeros(n_samples, dtype=torch.float32)
        for vp in voice_packs.values():
            a = (vp.active.sum(dim=0) > 0.5).float()
            joint_act = joint_act + a / (float(a.mean().item()) + 0.08)
        short_vl_ranges = cap_sample_ranges(vl_ranges, int(7.5 * sr), active_1d=joint_act)
    else:
        short_vl_ranges = []
    short_vl_melodic = concat_audio_ranges(target_melodic, short_vl_ranges) if short_vl_ranges else None
    short_vl_kick = concat_1d_ranges(kick_env_t, short_vl_ranges) if short_vl_ranges else None
    short_vl_aux = {g: concat_audio_ranges(t, short_vl_ranges) for g, t in aux_stems_t.items()} if short_vl_ranges else {}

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
                short_vl_vps[name] = slice_voice_pack(vp, short_vl_ranges)
            else:
                vocal_only_names.append(name)
        else:
            vocal_only_names.append(name)

    print(f"  [{song_id}] Phase 1 partition: vocal-less={vocalless_names} | vocal-only={vocal_only_names}", flush=True)

    criterion = WeightedMultiResSTFTLoss(sr=sr, fft_sizes=(256, 512, 1024, 2048)).to(dev)
    legacy_crit = LegacyV1STFTLoss(fft_sizes=(256, 512, 1024, 2048)).to(dev)

    # Compute per-sample Apples-to-Apples Clean-Note & Attack-Window Confidence maps
    clean_w_dry = compute_clean_note_weights(
        target_melodic, verified_by_track, sr=sr,
        attack_boost=1.80, dirty_floor=0.20, nomidi_floor=0.18,
    )
    clean_w_full = compute_clean_note_weights(
        target_melodic, verified_by_track, sr=sr,
        attack_boost=1.45, dirty_floor=0.40, nomidi_floor=0.45,
    )
    vl_clean_dry = concat_1d_ranges(clean_w_dry, vl_ranges).to(dev) if vl_ranges else None
    vl_clean_full = concat_1d_ranges(clean_w_full, vl_ranges).to(dev) if vl_ranges else None
    p2_clean_weights = (phase2_time_weights * clean_w_full)
    p2_clean_weights = (p2_clean_weights / (p2_clean_weights.mean() + 1e-6)).to(dev)

    # Move audio targets, masks, voice packs, and synths onto target device (GPU/CPU)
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
    short_vl_melodic = short_vl_melodic.to(dev) if short_vl_melodic is not None else None
    short_vl_kick = short_vl_kick.to(dev) if short_vl_kick is not None else None
    short_vl_aux = {g: t.to(dev) for g, t in short_vl_aux.items()}
    for name in list(synths.keys()):
        synths[name] = synths[name].to(dev)
        voice_packs[name] = voice_packs[name].to(dev)
        if name in vl_vps:
            vl_vps[name] = vl_vps[name].to(dev)
            short_vl_vps[name] = short_vl_vps[name].to(dev)

    # 4. Phase 0 — GM-Label-Blind Hybrid Basin Tournament + Hyperband
    tournament_winners = run_hybrid_basin_tournament(
        synths=synths, snap_stats=snap_stats, track_to_group=track_to_group,
        vocalless_names=vocalless_names, short_vl_vps=short_vl_vps, full_vps=voice_packs,
        short_vl_melodic=short_vl_melodic, short_vl_aux=short_vl_aux, short_vl_kick=short_vl_kick,
        target_melodic=target_melodic, aux_stems_t=aux_stems_t, kick_env_t=kick_env_t,
        vocal_t=vocal_t, criterion=criterion, song_id=song_id,
        hyperband_steps=hyperband_steps, lr=lr * 1.1,
    )

    with torch.no_grad():
        init_mix = sum(
            syn(voice_packs[n], enable_curves=False, enable_fx_tail=True,
                enable_body_eq=False, enable_wavetable=False, kick_env=kick_env_t, formant_max_q=2.0)
            for n, syn in synths.items()
        )
        initial_v3_loss = float(criterion(init_mix, target_melodic, time_weights=v1_time_weights).item())
        initial_v1_loss = float(legacy_crit(init_mix, target_melodic, time_weights=v1_time_weights).item())
        initial_vl_v3 = (
            float(criterion(init_mix, target_melodic, time_weights=vocalless_mask).item())
            if float(vocalless_mask.sum().item()) > 1024
            else initial_v3_loss
        )

    loss_history: list[dict] = [{
        "step": 0, "phase": 0,
        "v3_mix_loss": round(initial_v3_loss, 4),
        "v1_comparable_loss": round(initial_v1_loss, 4),
        "vocalless_loss": round(initial_vl_v3, 4),
    }]

    # =========================================================================
    # PHASE 1: Stage-Locked Clean Base-Patch Fit on Vocal-Less Slices
    #   Stage 1a (0 .. s1a-1): Dry core only -> prevents EQ/filter & reverb/release cannibalization!
    #   Mid-run basin-escape probes at s1a
    #   Stage 1b (s1a .. p1-1): Unlock delay+reverb, then zero-mean/zero-tilt Body EQ + wavetable
    # =========================================================================
    basin_jumps: list[dict] = []
    if vocalless_names and vl_melodic is not None:
        s1a_end = max(20, int(round(phase1_steps * 0.36)))
        s1_eq_start = max(s1a_end + 15, int(round(phase1_steps * 0.58)))

        p1_params = [p for n in vocalless_names for _, p in synths[n].base_patch_named_parameters()]
        opt_p1 = torch.optim.Adam(p1_params, lr=lr)
        sched_p1 = torch.optim.lr_scheduler.CosineAnnealingLR(opt_p1, T_max=phase1_steps, eta_min=lr * 0.18)

        for step in range(phase1_steps):
            if step == s1a_end and short_vl_melodic is not None:
                basin_jumps = run_basin_escape_probes(
                    synths, vocalless_names, short_vl_vps, short_vl_melodic,
                    short_vl_kick, criterion, song_id, probe_steps=16, lr=lr,
                )

            if step == s1_eq_start:
                # Smooth wavetable unlock: start wt logit gently low (-2.2) so unlocking doesn't shock the mix
                with torch.no_grad():
                    for n in vocalless_names:
                        synths[n].osc_logits[5].clamp_(max=-2.0)

            opt_p1.zero_grad()
            progress = step / max(1, phase1_steps - 1)
            q_anneal = min(1.0, step / max(1.0, float(s1_eq_start)))
            formant_max_q = 1.2 + 4.8 * q_anneal
            osc_temp = 1.7 - 0.7 * min(1.0, step / max(1.0, float(s1a_end)))
            en_fx = step >= s1a_end
            en_eq_wt = step >= s1_eq_start
            aux_w = (0.35 - 0.25 * progress) if vl_aux else 0.0

            renders = {
                n: synths[n](
                    vl_vps[n], enable_curves=False, enable_fx_tail=en_fx,
                    enable_body_eq=en_eq_wt, enable_wavetable=en_eq_wt,
                    kick_env=vl_kick, formant_max_q=formant_max_q, osc_temp=osc_temp,
                )
                for n in vocalless_names
            }
            mix_vl = sum(renders.values())
            vl_tw = vl_clean_dry if not en_fx else vl_clean_full
            loss_vl = criterion(mix_vl, vl_melodic, time_weights=vl_tw)

            loss_aux = mix_vl.new_tensor(0.0)
            if aux_w > 0.0:
                for grp_name, grp_targ in vl_aux.items():
                    grp_mems = [renders[n] for n in vocalless_names if track_to_group.get(n) == grp_name]
                    if grp_mems:
                        loss_aux = loss_aux + criterion(sum(grp_mems), grp_targ, time_weights=vl_tw)
                loss_aux = aux_w * loss_aux

            loss_reg = sum(
                synths[n].regularization_loss(
                    enable_curves=False, enable_body_eq=en_eq_wt,
                    enable_wavetable=en_eq_wt, enable_osc_commit=en_fx,
                )
                for n in vocalless_names
            )
            loss_tot = loss_vl + loss_aux + loss_reg
            loss_tot.backward()
            torch.nn.utils.clip_grad_norm_(p1_params, 2.0)
            opt_p1.step()
            sched_p1.step()

            if step in (0, s1a_end - 1, s1_eq_start, phase1_steps - 1) or (step + 1) % 35 == 0:
                stage_tag = "1a-dry" if not en_fx else ("1b-fx" if not en_eq_wt else "1b-full")
                rec = {
                    "step": step + 1, "phase": 1, "stage": stage_tag,
                    "vocalless_loss": round(float(loss_vl.item()), 4),
                    "aux_loss": round(float(loss_aux.item()), 4),
                    "total_loss": round(float(loss_tot.item()), 4),
                }
                loss_history.append(rec)
                print(
                    f"  [{song_id}] P1[{stage_tag:7s}] {step+1:3d}/{phase1_steps} "
                    f"vl_loss={rec['vocalless_loss']:.4f} aux={rec['aux_loss']:.4f} "
                    f"maxQ={formant_max_q:.1f} T={osc_temp:.2f} ({time.time()-t_wall0:.1f}s)",
                    flush=True,
                )

    # =========================================================================
    # PHASE 1-VO: Vocal-Only Track Base-Patch Fit (2D TF Vocal Mask)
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
        p1vo_steps = max(40, phase1_steps // 2)
        p1vo_params = [p for n in vocal_only_names for _, p in synths[n].base_patch_named_parameters()]
        opt_p1vo = torch.optim.Adam(p1vo_params, lr=lr * 0.9)
        sched_p1vo = torch.optim.lr_scheduler.CosineAnnealingLR(opt_p1vo, T_max=p1vo_steps, eta_min=lr * 0.18)

        for step in range(p1vo_steps):
            opt_p1vo.zero_grad()
            en_fx = step >= (p1vo_steps // 3)
            en_eq_wt = step >= (2 * p1vo_steps // 3)
            formant_max_q = 1.2 + 4.8 * min(1.0, step / max(1.0, p1vo_steps * 0.5))
            renders_vo = {
                n: synths[n](
                    voice_packs[n], enable_curves=False, enable_fx_tail=en_fx,
                    enable_body_eq=en_eq_wt, enable_wavetable=en_eq_wt,
                    kick_env=kick_env_t, formant_max_q=formant_max_q,
                )
                for n in vocal_only_names
            }
            mix_full = frozen_vl_sum + sum(renders_vo.values())
            loss_mix = criterion(
                mix_full, target_melodic,
                time_weights=phase2_time_weights, vocal_audio=vocal_t, vocal_mask_alpha=2.5,
            )
            loss_reg = sum(
                synths[n].regularization_loss(enable_curves=False, enable_body_eq=en_eq_wt, enable_wavetable=en_eq_wt)
                for n in vocal_only_names
            )
            (loss_mix + loss_reg).backward()
            torch.nn.utils.clip_grad_norm_(p1vo_params, 2.0)
            opt_p1vo.step()
            sched_p1vo.step()
        print(
            f"  [{song_id}] P1-VO ({vocal_only_names}) {p1vo_steps} steps -> "
            f"masked={float(loss_mix.item()):.4f} ({time.time()-t_wall0:.1f}s)",
            flush=True,
        )

    # Snapshot clean vocal-less base-patch parameters for soft anchoring in Phase 2/3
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
    # PHASE 2: Full-Clip Macro Automation Curves + 2D TF Vocal Mask
    # =========================================================================
    base_params_all = [p for s in synths.values() for _, p in s.base_patch_named_parameters()]
    curve_params_all = [
        p for s in synths.values()
        for pn, p in s.named_parameters() if pn in s.curve_parameter_names()
    ]
    all_params = base_params_all + curve_params_all

    opt_p2 = torch.optim.Adam([
        {"params": base_params_all, "lr": lr * 0.28},
        {"params": curve_params_all, "lr": lr * 0.85},
    ])
    sched_p2 = torch.optim.lr_scheduler.CosineAnnealingLR(opt_p2, T_max=phase2_steps, eta_min=lr * 0.14)
    aux_zero_step = max(1, int(round(phase2_steps * 0.65)))

    for step in range(phase2_steps):
        opt_p2.zero_grad()
        aux_w = 0.20 * (1.0 - step / float(aux_zero_step)) if (aux_stems_t and step < aux_zero_step) else 0.0

        renders = {
            n: syn(voice_packs[n], enable_curves=True, kick_env=kick_env_t, formant_max_q=6.0)
            for n, syn in synths.items()
        }
        mix_sum = sum(renders.values())
        loss_mix = criterion(
            mix_sum, target_melodic,
            time_weights=p2_clean_weights, vocal_audio=vocal_t, vocal_mask_alpha=2.0,
        )
        loss_aux = mix_sum.new_tensor(0.0)
        if aux_w > 0.0:
            for grp_name, grp_targ in aux_stems_t.items():
                grp_mems = [renders[n] for n, g in track_to_group.items() if g == grp_name]
                if grp_mems:
                    loss_aux = loss_aux + criterion(
                        sum(grp_mems), grp_targ,
                        time_weights=p2_clean_weights, vocal_audio=vocal_t, vocal_mask_alpha=2.0,
                    )
            loss_aux = aux_w * loss_aux

        loss_reg = sum(
            s.regularization_loss(enable_curves=True, curve_weight=1.0, enable_osc_commit=True)
            for s in synths.values()
        )
        loss_anc = anchor_penalty(0.08)
        loss_tot = loss_mix + loss_aux + loss_reg + loss_anc
        loss_tot.backward()
        torch.nn.utils.clip_grad_norm_(all_params, 2.0)
        opt_p2.step()
        sched_p2.step()

        if step == 0 or (step + 1) % 30 == 0 or step == phase2_steps - 1:
            with torch.no_grad():
                v1_l = float(legacy_crit(mix_sum, target_melodic, time_weights=v1_time_weights).item())
                vl_l = (
                    float(criterion(mix_sum, target_melodic, time_weights=vocalless_mask).item())
                    if float(vocalless_mask.sum().item()) > 1024
                    else float(loss_mix.item())
                )
            rec = {
                "step": phase1_steps + step + 1, "phase": 2,
                "v1_comparable_loss": round(v1_l, 4),
                "v3_masked_loss": round(float(loss_mix.item()), 4),
                "vocalless_loss": round(vl_l, 4),
                "aux_loss": round(float(loss_aux.item()), 4),
            }
            loss_history.append(rec)
            print(
                f"  [{song_id}] P2 step {step+1:3d}/{phase2_steps} "
                f"v3={rec['v3_masked_loss']:.4f} v1_eq={rec['v1_comparable_loss']:.4f} "
                f"vl={rec['vocalless_loss']:.4f} aux={rec['aux_loss']:.4f} ({time.time()-t_wall0:.1f}s)",
                flush=True,
            )

    # =========================================================================
    # PHASE 3: Low-LR Fine Polish on Pure v3 Mix Loss (aux_weight = 0.0)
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
            time_weights=p2_clean_weights, vocal_audio=vocal_t, vocal_mask_alpha=2.0,
        )
        loss_reg = sum(
            s.regularization_loss(enable_curves=True, curve_weight=0.65, enable_osc_commit=True)
            for s in synths.values()
        )
        loss_anc = anchor_penalty(0.05)
        (loss_mix + loss_reg + loss_anc).backward()
        torch.nn.utils.clip_grad_norm_(all_params, 2.0)
        opt_p3.step()
        sched_p3.step()

        if step == phase3_steps - 1 or (step + 1) % 20 == 0:
            with torch.no_grad():
                v1_l = float(legacy_crit(mix_sum, target_melodic, time_weights=v1_time_weights).item())
                vl_l = (
                    float(criterion(mix_sum, target_melodic, time_weights=vocalless_mask).item())
                    if float(vocalless_mask.sum().item()) > 1024
                    else float(loss_mix.item())
                )
            rec = {
                "step": phase1_steps + phase2_steps + step + 1, "phase": 3,
                "v1_comparable_loss": round(v1_l, 4),
                "v3_masked_loss": round(float(loss_mix.item()), 4),
                "vocalless_loss": round(vl_l, 4),
                "aux_loss": 0.0,
            }
            loss_history.append(rec)
            print(
                f"  [{song_id}] P3 step {step+1:3d}/{phase3_steps} "
                f"v3={rec['v3_masked_loss']:.4f} v1_eq={rec['v1_comparable_loss']:.4f} "
                f"vl={rec['vocalless_loss']:.4f} ({time.time()-t_wall0:.1f}s)",
                flush=True,
            )

    # 5. Final renders, v3 + v1-comparable metrics, 4-bucket residual diagnostics, and exports
    with torch.no_grad():
        final_renders_t = {
            name: syn(voice_packs[name], enable_curves=True, kick_env=kick_env_t, formant_max_q=6.0)
            for name, syn in synths.items()
        }
        rebuilt_melodic_t = sum(final_renders_t.values())
        final_v3_loss = float(criterion(rebuilt_melodic_t, target_melodic, time_weights=v1_time_weights).item())
        final_v3_masked = float(criterion(
            rebuilt_melodic_t, target_melodic,
            time_weights=phase2_time_weights, vocal_audio=vocal_t, vocal_mask_alpha=2.0,
        ).item())
        final_v3_vl = (
            float(criterion(rebuilt_melodic_t, target_melodic, time_weights=vocalless_mask).item())
            if float(vocalless_mask.sum().item()) > 1024
            else final_v3_loss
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

    # Compare against archived v1 (and v2 if completed) in sibling ../synth-match/
    baseline_metrics: dict = {}
    baseline_audio: dict = {}
    sibling_root = out_dir.parent.parent / "synth-match"
    for label, sub_dir, web_prefix in (
        ("v1", sibling_root / "v1" / song_id, f"../synth-match/v1/{song_id}"),
        ("v2", sibling_root / song_id, f"../synth-match/{song_id}"),
    ):
        res_p = sub_dir / "result.json"
        mp3_p = sub_dir / "rebuilt_melodic.mp3"
        if res_p.is_file() and mp3_p.is_file():
            try:
                b_res = json.loads(res_p.read_text())
                if label == "v2" and b_res.get("version", 1) < 2:
                    continue  # v2 hasn't overwritten v1 yet
                b_wav = load_audio_stereo(mp3_p, sr=sr, start=0.0, dur=n_samples / sr)
                if len(b_wav) < n_samples:
                    b_wav = np.pad(b_wav, ((0, n_samples - len(b_wav)), (0, 0)))
                b_t = torch.from_numpy(b_wav[:n_samples].T.copy()).to(dev)
                with torch.no_grad():
                    b_v3 = float(criterion(b_t, target_melodic, time_weights=v1_time_weights).item())
                    b_v1 = float(legacy_crit(b_t, target_melodic, time_weights=v1_time_weights).item())
                    b_vl = (
                        float(criterion(b_t, target_melodic, time_weights=vocalless_mask).item())
                        if float(vocalless_mask.sum().item()) > 1024
                        else b_v3
                    )
                baseline_metrics[label] = {
                    "v1_comparable_loss": round(b_v1, 4),
                    "v3_mix_loss": round(b_v3, 4),
                    "v3_vocalless_loss": round(b_vl, 4),
                    "centroid_corr": b_res.get("metrics", {}).get("spectral_centroid_corr"),
                }
                for key, fname in (
                    (f"{label}_rebuilt_with_drums", "rebuilt_with_drums.mp3"),
                    (f"{label}_rebuilt_melodic", "rebuilt_melodic.mp3"),
                    (f"{label}_rebuilt_full", "rebuilt_full.mp3"),
                ):
                    if (sub_dir / fname).is_file():
                        baseline_audio[key] = f"{web_prefix}/{fname}"
            except Exception as exc:
                print(f"  [{song_id}] Warning reading {label} baseline: {exc}", flush=True)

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

    if vocal_np is not None:
        v_2t = vocal_np.T
        save_mp3(out_dir / "orig_full.mp3", backing_2t + v_2t, sr)
        save_mp3(out_dir / "rebuilt_full.mp3", rebuilt_with_drums + v_2t, sr)
        audio_files["orig_full"] = "orig_full.mp3"
        audio_files["rebuilt_full"] = "rebuilt_full.mp3"

    audio_files.update(baseline_audio)

    synth_exports = []
    for name, syn in synths.items():
        safe = "".join(c if c.isalnum() else "_" for c in name.lower()).strip("_")
        fname = f"synth_{safe}.mp3"
        save_mp3(out_dir / fname, final_renders[name], sr)
        patch = syn.export_patch(beat_times)
        patch["audio_file"] = fname
        patch["snap_stats"] = asdict(snap_stats[name])
        patch["tournament"] = tournament_winners.get(name, {})
        patch["phase1_mode"] = "vocalless" if name in vocalless_names else "vocal_masked"
        synth_exports.append(patch)

    dropped_tracks = [
        asdict(st) for nm, st in snap_stats.items() if st.dropped_track_bleed
    ]

    result = {
        "version": 3,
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
        "metrics": {
            "initial_v3_loss": round(initial_v3_loss, 4),
            "final_v3_mix_loss": round(final_v3_loss, 4),
            "final_v3_masked_loss": round(final_v3_masked, 4),
            "final_v3_vocalless_loss": round(final_v3_vl, 4),
            "initial_v1_comparable_loss": round(initial_v1_loss, 4),
            "final_mix_loss": round(final_v1_eq, 4),
            "final_v1_vocalless_loss": round(final_v1_vl_eq, 4),
            "spectral_centroid_corr": round(cent_corr, 4),
            "orig_melodic_rms": round(float(np.sqrt(np.mean(orig_melodic_2t ** 2))), 4),
            "rebuilt_melodic_rms": round(float(np.sqrt(np.mean(rebuilt_melodic ** 2))), 4),
            "baselines": baseline_metrics,
        },
        "residual_diagnostics": diagnostics,
        "basin_jumps": basin_jumps,
        "dropped_tracks": dropped_tracks,
        "centroid_series": {
            "orig_hz": [round(float(x), 1) for x in c_orig],
            "rebuilt_hz": [round(float(x), 1) for x in c_reb],
        },
        "loss_history": loss_history,
        "audio_files": audio_files,
        "synths": synth_exports,
    }
    (out_dir / "result.json").write_text(json.dumps(result, indent=2))
    print(
        f"  [{song_id}] DONE in {result['wall_time_s']}s | "
        f"v3_loss={final_v3_loss:.4f} (vl={final_v3_vl:.4f}) | "
        f"v1_eq={final_v1_eq:.4f} | cent_r={cent_corr:.3f} | "
        f"env5ms={diagnostics['env_5ms_l1']}",
        flush=True,
    )
    return result
