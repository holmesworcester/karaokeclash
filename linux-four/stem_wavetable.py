"""Option B Per-Stem Sinusoidal Wavetable + 3-Way STN (.kfm v1) Analyzer & XY World Presets.

Offline song preparation (GPU-accelerated when PyTorch ROCm/CUDA is available, fast NumPy CPU fallback):
  1. Decomposes each non-drum backing stem (`bass`, `guitar`, `piano`, `other`, or `melodic` =
     `backing - drums`) at native 48 kHz into continuous McAulay-Quatieri stereo sinusoidal
     partial tracks (`<= 48..64` slots at `hop=256`, 5.333 ms).
  2. Splits the exact sample-domain residual `r = x - s_neutral` via soft median-filtered
     Fierro-Valimaki STN masking into `transients` (crisp picks/attacks) + `noise` (reverb/air),
     preserving exact sample-domain conservation: `s_neutral + transients + noise == x`.
  3. Writes a compact frame-major binary `.kfm` v1 file beside the stem for zero-allocation,
     L1-cache-sequential streaming inside `native/PartialSynth.h` (also reads legacy `.obp` / `OBP1`).
  4. Defines the canonical 8-world 2D XY Transform Pad layout shared by C++ (`PartialSynth.h`),
     `.oke` instrument declarations, and the GTK operator desk (`xy_pad.py`).
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import time

import numpy as np

KFM_MAGIC = b"KFM1"
OBP_MAGIC = b"OBP1"
KFM_MAGICS = (KFM_MAGIC, OBP_MAGIC)
KFM_EXT = ".kfm"
OBP_VERSION = 1
OBP_SR = 48000
OBP_HOP = 256
OBP_HEADER_FMT = "<4s7I"
OBP_HEADER_SIZE = struct.calcsize(OBP_HEADER_FMT)
OBP_FLAG_STN = 1

# Canonical 8 Alchemy-style synth worlds arranged on the 2D XY Transform Pad (x in [0,1], y in [0,1]).
# Order and coordinates MUST match native/PartialSynth.h!
XY_WORLDS: tuple[dict, ...] = (
    dict(id="neutral",         label="Neutral",        x=0.00, y=0.00, color="#94a3b8", desc="Studio original pass-through"),
    dict(id="juno_84",         label="Juno-84",        x=0.33, y=0.00, color="#60a5fa", desc="Warm hollow analog + sub + delay"),
    dict(id="acid_303",        label="Acid 303",       x=0.67, y=0.00, color="#facc15", desc="Squelchy 4-pole ladder + drive"),
    dict(id="razor_pluck",     label="Razor Pluck",    x=1.00, y=0.00, color="#fb7185", desc="Freq-dependent staccato pluck + ping-pong"),
    dict(id="ambient_pad",     label="Ambient Pad",    x=0.00, y=1.00, color="#a78bfa", desc="Partial blur/smear + shimmer cathedral"),
    dict(id="trance_supersaw", label="Trance Saw",     x=0.33, y=1.00, color="#22d3ee", desc="Wide detuned unison + shimmer + kick pump"),
    dict(id="dx7_fm",          label="DX7 FM",         x=0.67, y=1.00, color="#34d399", desc="1986 metallic 3.5:1 attack-enveloped FM"),
    dict(id="bell_prism",      label="Bell Prism",     x=1.00, y=1.00, color="#f472b6", desc="Harmor inharmonic bell stretch + shimmer"),
)

WORLD_BY_ID: dict[str, dict] = {w["id"]: w for w in XY_WORLDS}
WORLD_ALIASES: dict[str, str] = {
    "neutral": "neutral", "original": "neutral", "clean": "neutral", "dry": "neutral",
    "juno": "juno_84", "juno84": "juno_84", "juno_84": "juno_84", "juno-84": "juno_84", "analog": "juno_84",
    "acid": "acid_303", "303": "acid_303", "acid303": "acid_303", "acid_303": "acid_303", "acid-303": "acid_303",
    "pluck": "razor_pluck", "razor": "razor_pluck", "razor_pluck": "razor_pluck", "razor-pluck": "razor_pluck", "staccato": "razor_pluck",
    "pad": "ambient_pad", "ambient": "ambient_pad", "ambient_pad": "ambient_pad", "ambient-pad": "ambient_pad", "cathedral": "ambient_pad",
    "trance": "trance_supersaw", "supersaw": "trance_supersaw", "trance_supersaw": "trance_supersaw", "trance-supersaw": "trance_supersaw", "saw": "trance_supersaw",
    "dx7": "dx7_fm", "fm": "dx7_fm", "dx7_fm": "dx7_fm", "dx7-fm": "dx7_fm",
    "prism": "bell_prism", "bell": "bell_prism", "bell_prism": "bell_prism", "bell-prism": "bell_prism", "bells": "bell_prism",
}


def resolve_world(name: str) -> dict:
    """Resolve a world name or alias (e.g. 'acid', 'DX7 FM', 'trance-supersaw') to its XY world dict."""
    key = "_".join(str(name).strip().casefold().replace("-", "_").split())
    wid = WORLD_ALIASES.get(key)
    if wid is None:
        valid = ", ".join(w["id"] for w in XY_WORLDS)
        raise ValueError(f"Unknown synth world {name!r}; expected one of: {valid}")
    return WORLD_BY_ID[wid]


def nearest_world(x: float, y: float) -> dict:
    """Return the closest named XY world to `(x, y)`."""
    return min(XY_WORLDS, key=lambda w: (w["x"] - x) ** 2 + (w["y"] - y) ** 2)


# Per-stem synth mode metadata (integer `code` MUST match `StemSynthMode` in native/PartialSynth.h!)
SYNTH_MODES: tuple[dict, ...] = (
    dict(id="direct", code=4, label="Synth Params", desc="Direct 24-parameter real-time synth rack + anti-garbage extreme presets"),
    dict(id="seams",  code=5, label="Seams Pad",    desc="Codex-style seam-centered extreme corridors (X=style, Y=lean across seam)"),
    dict(id="tone",   code=1, label="Tone XY",      desc="Zero-quaver phase-coherent Dark↔Bright / Smooth↔FM Bite"),
    dict(id="timbre", code=2, label="Timbre A→B",   desc="16-band Bark spectral-envelope transfer to a target synth or song stem"),
    dict(id="midi",   code=3, label="MIDI Synth",   desc="Pure 24-voice polyphonic Juno Saw ↔ Clean DX7 FM from song MIDI"),
    dict(id="worlds", code=0, label="8-World XY",   desc="Creative 8-world partial morph pad (smooth per-sample ramps)"),
)
SYNTH_MODE_BY_ID: dict[str, dict] = {m["id"]: m for m in SYNTH_MODES}
SYNTH_MODE_BY_CODE: dict[int, dict] = {m["code"]: m for m in SYNTH_MODES}

# 5 Universal Anti-Garbage Seams Corridors for `kModeSeams = 5` (indices MUST match C++ `buildSeamsParams`!)
SEAMS_CORRIDORS: tuple[dict, ...] = (
    dict(idx=0, id="synth_body",   label="Synth Body",     poles=("Original", "Liquid Acid"),   stations=("Juno", "Moog Sub", "Acid 303", "Singing Acid"),
         cue="Zero delay loops, zero detuning: morph cleanly from warm Juno body → Moog sub → liquid onset-driven Acid 303."),
    dict(idx=1, id="pluck_keys",   label="Pluck & Keys",   poles=("Original", "Keys / Bell"),   stations=("Pluck", "DX7 EP", "Harpsichord", "Bell"),
         cue="Zero detuned unison, strict integer 2:1/3:1 FM below clang cliff: tight pluck → DX7 EP → clean harpsichord → bell."),
    dict(idx=2, id="wide_pad",     label="Wide & Pad",     poles=("Original", "Cathedral/Saw"), stations=("Hall", "Cathedral Pad", "Supersaw", "Trance"),
         cue="8-line FDN Studio Hall + chirp-free pad smear + pitch-locked 5v supersaw + clean beat pumping (zero curly echo!)."),
    dict(idx=3, id="voice_edge",   label="Voice & Edge",   poles=("Original", "Talk / Fold"),   stations=("Warm Vowel", "Talking", "Drive", "Wavefold"),
         cue="Expressive talking O-A-E-I formants, warm analog drive, and creamy pitch-locked harmonic wavefolding (zero clang)."),
    dict(idx=4, id="rhythm_space", label="Rhythm & Space", poles=("Dry", "Gate / Freeze"),      stations=("16th Gate", "Rave Gate", "Dub Echo", "Freeze"),
         cue="Pure separate rhythmic & space tools (zero phaser/detune): clean 16th/rave gate, warm 3.5 kHz dub echo, and Freeze."),
)
SEAMS_CORRIDOR_BY_IDX: dict[int, dict] = {c["idx"]: c for c in SEAMS_CORRIDORS}


def seam_curve_at(corridor: int, x: float, profile: dict | None = None) -> float:
    """Exact Python mirror of C++ `seamCurveAt()` in `native/PartialSynth.h` so UI matches DSP 1-to-1."""
    u = max(0.0, min(1.0, float(x)))
    prof = profile or {}
    c_hz = float(prof.get("centroid_hz", 800.0))
    tr = float(prof.get("transient_ratio", 0.25))
    bw = float(prof.get("bass_weight", 0.20))
    bright_bias = max(-0.08, min(0.08, math.log2(max(120.0, c_hz) / 700.0) * 0.04))
    pluck_bias = (tr - 0.25) * 0.10
    bass_bias = (bw - 0.20) * 0.09
    c = max(0, min(4, int(corridor)))
    if c == 0:
        base = 0.52 - 0.05 * u - 0.5 * bass_bias + 0.3 * bright_bias
    elif c == 1:
        base = 0.48 - 0.05 * math.sin(math.pi * u) - bright_bias - 0.5 * pluck_bias
    elif c == 2:
        base = 0.54 + 0.05 * u + 0.4 * bass_bias - 0.3 * pluck_bias
    elif c == 3:
        base = 0.50 - 0.04 * u + 0.3 * bright_bias
    else:
        base = 0.52 + 0.04 * math.cos(math.pi * u)
    return max(0.28, min(0.72, base))


import threading

_OBP_PROFILE_LOCK = threading.Lock()
_OBP_PROFILE_CACHE: dict[str, dict] = {}


def fast_obp_profile(obp_path: str | Path | None) -> dict:
    """Fast (<1 ms) per-stem acoustic signature matching C++ `loadObpPartials()` for Seams Pad auto-calibration."""
    default = dict(centroid_hz=800.0, transient_ratio=0.25, bass_weight=0.20)
    if not obp_path:
        return default
    key = str(obp_path)
    with _OBP_PROFILE_LOCK:
        cached = _OBP_PROFILE_CACHE.get(key)
    if cached is not None:
        return cached
    p = Path(key)
    if not p.is_file():
        return default
    try:
        with p.open("rb") as fh:
            hdr_raw = fh.read(OBP_HEADER_SIZE)
            if len(hdr_raw) < OBP_HEADER_SIZE:
                return default
            magic, ver, _sr, _hop, n_frames, n_slots, n_samples, flags = struct.unpack(OBP_HEADER_FMT, hdr_raw)
            if magic not in KFM_MAGICS or ver != OBP_VERSION or n_frames < 2 or n_slots == 0:
                return default
            ms = n_frames * n_slots
            freq = np.frombuffer(fh.read(ms * 4), dtype="<f4").reshape(n_frames, n_slots)
            al = np.frombuffer(fh.read(ms * 2), dtype="<i2").reshape(n_frames, n_slots)
            ar = np.frombuffer(fh.read(ms * 2), dtype="<i2").reshape(n_frames, n_slots)
            step = max(1, n_frames // 240)
            f_s = freq[::step]
            e_s = (al[::step].astype(np.float64) / 32767.0) ** 2 + (ar[::step].astype(np.float64) / 32767.0) ** 2
            valid = (f_s >= 25.0) & (f_s <= 18000.0) & (e_s > 1e-10)
            w_sum = float(e_s[valid].sum())
            c_hz = float(np.clip((e_s[valid] * f_s[valid]).sum() / w_sum, 100.0, 6000.0)) if w_sum > 1e-8 else 800.0
            b_wt = float(np.clip(e_s[valid & (f_s < 220.0)].sum() / w_sum, 0.0, 1.0)) if w_sum > 1e-8 else 0.20
            tr_ratio = 0.25
            if flags & OBP_FLAG_STN and n_samples > 0:
                # Skip phase_diff array
                fh.seek(ms * 2, 1)
                tr_arr = np.frombuffer(fh.read(n_samples * 4), dtype="<i2")
                no_arr = np.frombuffer(fh.read(n_samples * 4), dtype="<i2")
                sstep = max(2, (len(tr_arr) // 4096) & ~1)
                te = float(np.sqrt(np.mean((tr_arr[::sstep].astype(np.float64) / 32768.0) ** 2)))
                ne = float(np.sqrt(np.mean((no_arr[::sstep].astype(np.float64) / 32768.0) ** 2)))
                if te + ne > 1e-6:
                    tr_ratio = float(np.clip(te / (te + ne), 0.0, 1.0))
        prof = dict(centroid_hz=c_hz, transient_ratio=tr_ratio, bass_weight=b_wt)
        with _OBP_PROFILE_LOCK:
            _OBP_PROFILE_CACHE[key] = prof
        return prof
    except Exception:
        return default


# Direct 24-parameter rack specs (order MUST match `buildDirectParams()` in native/PartialSynth.h!)
DIRECT_PARAM_SPECS: tuple[dict, ...] = (
    dict(idx=0,  id="cutoff",      label="Cutoff",      group="Filter",   default=1.00,  tip="4-pole diode-saturated resonant LP cutoff (120 Hz .. 20 kHz)"),
    dict(idx=1,  id="res",         label="Resonance",   group="Filter",   default=0.00,  tip="Diode-saturated TB-303 ladder resonance (sings at 100%, never howls)"),
    dict(idx=2,  id="sweep",       label="Env Squelch", group="Filter",   default=0.00,  tip="Attack-locked transient envelope filter sweep (decoupled from LFO!)"),
    dict(idx=3,  id="drive",       label="Drive",       group="Filter",   default=0.00,  tip="Warm analog saturation & overdrive"),
    dict(idx=4,  id="fm_index",    label="FM Seam",     group="Synth",    default=0.00,  tip="Seam-warped DX7 FM: 0-70% clean EP→bell seam, 70-100% attack-only punch (zero sustained clang!)"),
    dict(idx=5,  id="fm_ratio",    label="FM Ratio",    group="Synth",    default=0.25,  tip="FM modulator ratio (0%=1x, 25%=2x, 50%=3x, 75%=3.5x, 100%=4x)"),
    dict(idx=6,  id="unison",      label="Supersaw 5v", group="Synth",    default=0.00,  tip="5-voice asymmetric supersaw (>180 Hz bass-protected, zero comb twirl!)"),
    dict(idx=7,  id="odd_303",     label="303 Odd",     group="Synth",    default=0.00,  tip="Hollow square / TB-303 odd harmonics"),
    dict(idx=8,  id="sub",         label="Sub Oct",     group="Synth",    default=0.00,  tip="Phase-locked -1 octave sub bass (<240 Hz)"),
    dict(idx=9,  id="pluck",       label="Pluck",       group="Envelope", default=0.00,  tip="Frequency-dependent staccato pluck decay"),
    dict(idx=10, id="pad_blur",    label="Pad Blur",    group="Envelope", default=0.00,  tip="Partial-trajectory smear into lush sustained pads"),
    dict(idx=11, id="breathe",     label="Breathing",   group="Groove",   default=0.00,  tip="Kick-locked / tempo-locked sidechain pumping"),
    dict(idx=12, id="delay",       label="SeamEcho",    group="Space",    default=0.00,  tip="Codex stereo-swapping ping-pong SeamEcho send/mix"),
    dict(idx=13, id="reverb",      label="Reverb",      group="Space",    default=0.00,  tip="Lush cathedral stereo hall reverb"),
    dict(idx=14, id="attack",      label="Attack",      group="Envelope", default=0.625, tip="STN pick/attack transient punch"),
    dict(idx=15, id="width",       label="Width",       group="Space",    default=0.455, tip="Mid/Side stereo width"),
    dict(idx=16, id="vowel",       label="Vowel / Meow",group="Extreme",  default=0.00,  tip="3-band resonant formant talker: 0-83% O→A→E→I→U vowels, 84-100% Cat Meow (M→EE→AAH→OWW)!"),
    dict(idx=17, id="fold",        label="Wavefold",    group="Extreme",  default=0.00,  tip="Frequency-split (>140 Hz) harmonic West-Coast / Hyperpop wavefolder"),
    dict(idx=18, id="shimmer",     label="Oct Shimmer", group="Extreme",  default=0.00,  tip="Pure phase-locked +12 st octave shimmer (100% consonant on every chord!)"),
    dict(idx=19, id="gate",        label="Trance Gate", group="Extreme",  default=0.00,  tip="Separate rhythmic tool: clean tempo-locked 16th pulse (0-50%) → uplifting rave gate (50-100%)"),
    dict(idx=20, id="lofi",        label="Tape / 8-Bit",group="Extreme",  default=0.00,  tip="Warm analog tape saturation (0-45%, zero detuning) → musical 8-bit decimator (45-100%)"),
    dict(idx=21, id="echo_fb",     label="Echo Seam",   group="Space",    default=0.30,  tip="Seam-warped SeamEcho feedback: 50%=dub, 78%=unity 1.0x hold, 100%=bounded tanh bloom!"),
    dict(idx=22, id="echo_freeze", label="Freeze Echo", group="Space",    default=0.00,  tip="Codex Tail-Only Freeze: >=50% stops feeding input and circulates caught phrase indefinitely"),
    dict(idx=23, id="lfo",         label="Filter LFO",  group="Filter",   default=0.00,  tip="Opt-in 4-beat tempo-synced filter LFO (0% = zero involuntary swirl!)"),
)
DIRECT_PARAM_DEFAULTS: tuple[float, ...] = tuple(s["default"] for s in DIRECT_PARAM_SPECS)
NUM_DIRECT_PARAMS: int = len(DIRECT_PARAM_SPECS)


def normalize_direct_params(vals: list[float] | tuple[float, ...] | None) -> list[float]:
    """Normalize any 16-param (legacy) or 24-param sequence to 24 clamped floats."""
    out = list(DIRECT_PARAM_DEFAULTS)
    if vals:
        for i in range(min(len(vals), NUM_DIRECT_PARAMS)):
            out[i] = max(0.0, min(1.0, float(vals[i])))
    return out


def _dp(**kw) -> tuple[float, ...]:
    vals = list(DIRECT_PARAM_DEFAULTS)
    by_id = {s["id"]: s["idx"] for s in DIRECT_PARAM_SPECS}
    for k, v in kw.items():
        vals[by_id[k]] = float(v)
    return tuple(vals)


# Clean, focused, universal synth presets (zero involuntary delay loops, zero detuned phasers, zero sustained clang!)
DIRECT_PRESETS: tuple[dict, ...] = (
    dict(id="original",         label="Original",          intensity=0.00, params=_dp(), desc="Exact studio original pass-through"),
    dict(id="vocoder_supersaw", label="Vocoder Supersaw",  intensity=0.90, params=_dp(cutoff=0.45, res=0.37, sweep=0.34, drive=0.31, fm_index=0.00, fm_ratio=0.25, unison=1.00, odd_303=0.45, sub=0.55, pluck=0.04, pad_blur=0.00, breathe=0.00, delay=0.16, reverb=0.35, attack=0.63, width=0.69), desc="Warm Juno body + 100% 5-voice supersaw + sub + light hall (dialed for general vocoder carrier use)"),
    dict(id="juno_84",          label="Juno-84",           intensity=0.92, params=_dp(cutoff=0.50, res=0.36, sweep=0.38, drive=0.34, unison=0.42, odd_303=0.55, sub=0.55, reverb=0.28, attack=0.35, width=0.68), desc="Warm hollow analog Juno + sub + studio hall (clean, zero curly delay)"),
    dict(id="acid_sweet",       label="Acid 303 Sweet",    intensity=0.94, params=_dp(cutoff=0.26, res=0.74, sweep=0.76, drive=0.58, odd_303=0.88, sub=0.38, pluck=0.45, reverb=0.14, attack=0.25), desc="Clean liquid onset-driven TB-303 squelch (zero LFO swirl, zero curly delay)"),
    dict(id="acid_scream",      label="Acid 303 Scream",   intensity=1.00, params=_dp(cutoff=0.18, res=0.94, sweep=0.96, drive=0.82, odd_303=0.96, sub=0.40, pluck=0.55, reverb=0.14, attack=0.22), desc="Singing liquid 303 acid filter driven sharply by every note onset"),
    dict(id="daft_talk",        label="Daft Vowel Talk",   intensity=0.95, params=_dp(cutoff=0.82, res=0.24, sweep=0.40, drive=0.46, odd_303=0.62, sub=0.48, vowel=0.42, reverb=0.16, attack=0.32, width=0.64), desc="Talking O→A→E vowel formants driven by note attacks (clean, zero curly delay)"),
    dict(id="cat_meow",         label="Cat Meow",          intensity=0.98, params=_dp(cutoff=0.94, res=0.14, drive=0.48, odd_303=0.85, vowel=0.98, reverb=0.20, attack=0.14, width=0.62), desc="Onset-triggered Cat Meow formant talker (M→EE→AAH→OWW feline vocal tract + cat register + scoop!)"),
    dict(id="hyperpop_fold",    label="Hyperpop Fold",     intensity=0.95, params=_dp(cutoff=0.88, res=0.18, sweep=0.32, drive=0.40, unison=0.68, fold=0.78, shimmer=0.42, reverb=0.22, attack=0.42, width=0.80), desc="Creamy pitch-locked West-Coast harmonic wavefolder + supersaw + octave shimmer"),
    dict(id="rave_5th_gate",    label="Trance Gate 16th",  intensity=0.95, params=_dp(cutoff=0.92, gate=0.46, reverb=0.22, attack=0.62, width=0.55), desc="Pure separate rhythmic tool: crisp tempo-locked 16th-note trance gate (zero phaser, zero detuning!)"),
    dict(id="trance_saw",       label="Trance Saw",        intensity=0.96, params=_dp(cutoff=0.82, res=0.22, sweep=0.25, drive=0.26, unison=0.96, odd_303=0.36, shimmer=0.52, breathe=0.78, reverb=0.46, attack=0.32, width=0.88), desc="Massive pitch-locked 5-voice supersaw + octave shimmer + breathing + 8-line FDN Hall"),
    dict(id="razor_pluck",      label="Razor Pluck",       intensity=0.95, params=_dp(cutoff=0.48, res=0.38, sweep=0.78, fm_index=0.34, fm_ratio=0.25, pluck=0.86, reverb=0.22, attack=0.52, width=0.62), desc="Crisp onset-gated staccato pluck + subtle 2:1 attack sheen"),
    dict(id="harp_quill",       label="Harpsichord Quill", intensity=0.94, params=_dp(cutoff=0.94, fm_index=0.64, fm_ratio=0.25, shimmer=0.24, pluck=0.54, reverb=0.24, attack=0.22, width=0.62), desc="100% in-tune 2:1 harpsichord quill (zero detuned unison, zero clang!)"),
    dict(id="dx7_warm",         label="DX7 Warm EP",       intensity=0.92, params=_dp(cutoff=0.90, fm_index=0.42, fm_ratio=0.25, pluck=0.22, reverb=0.30, attack=0.28, width=0.62), desc="Silky musical 1986 2:1 DX7 electric piano + studio hall"),
    dict(id="dx7_edge",         label="DX7 Glass Bell",    intensity=0.94, params=_dp(cutoff=0.94, fm_index=0.76, fm_ratio=0.50, shimmer=0.35, pluck=0.32, reverb=0.38, attack=0.22, width=0.68), desc="Crystalline 3:1 DX7 bell chime (flux-enveloped attack, zero sustained clang)"),
    dict(id="dx7_clang",        label="DX7 Brass Punch",   intensity=0.95, params=_dp(cutoff=0.94, fm_index=0.92, fm_ratio=0.25, odd_303=0.32, pluck=0.26, reverb=0.30, attack=0.26, width=0.68), desc="Punchy attack-enveloped 2:1 DX7 brass/clavinet (bounded cleanly below clang!)"),
    dict(id="cath_breath",      label="Cathedral Pad",     intensity=0.96, params=_dp(cutoff=0.56, res=0.14, unison=0.58, shimmer=0.62, pad_blur=0.96, breathe=0.42, reverb=0.72, attack=0.06, width=0.90), desc="Chirp-free smeared cathedral string pad + octave shimmer + 8-line FDN Studio Hall"),
    dict(id="dub_delay",        label="Dub Space Echo",    intensity=0.95, params=_dp(cutoff=0.46, res=0.42, sweep=0.38, drive=0.28, sub=0.55, delay=0.68, echo_fb=0.72, reverb=0.42, attack=0.40, width=0.78), desc="Separate space tool: warm 3.5 kHz low-passed dotted-8th SeamEcho (toggle Freeze to hold!)"),
    dict(id="vhs_melted",       label="Warm Analog Tape",  intensity=0.94, params=_dp(cutoff=0.64, drive=0.38, sub=0.34, lofi=0.40, reverb=0.42, attack=0.40, width=0.72), desc="Warm analog tape saturation & subtle stereo chorus shimmer (zero pitch detuning!)"),
    dict(id="chiptune_8bit",    label="8-Bit Chiptune",    intensity=0.95, params=_dp(cutoff=0.88, drive=0.28, odd_303=0.88, pluck=0.46, lofi=0.86, attack=0.35, width=0.60), desc="Crispy harmonic 8-bit square chiptune without phaser or curly loops"),
)
DIRECT_PRESET_BY_ID: dict[str, dict] = {p["id"]: p for p in DIRECT_PRESETS}


def user_presets_path() -> Path:
    import os
    base = Path(os.environ.get("KARAOKE_SYNTH_PRESETS", Path.home() / ".config/karaoke-playground-four/synth_presets.json"))
    return base


def load_user_presets() -> list[dict]:
    p = user_presets_path()
    if not p.is_file():
        return []
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        out = []
        for item in raw if isinstance(raw, list) else ():
            if isinstance(item, dict) and item.get("id") and item.get("label") and isinstance(item.get("params"), list) and len(item["params"]) in (16, NUM_DIRECT_PARAMS):
                out.append(dict(
                    id=str(item["id"]),
                    label=str(item["label"]),
                    intensity=float(item.get("intensity", 0.90)),
                    params=tuple(normalize_direct_params(item["params"])),
                    desc=str(item.get("desc") or "User saved synth preset"),
                    user=True,
                ))
        return out
    except Exception:
        return []


def all_direct_presets() -> list[dict]:
    by_id = {p["id"]: p for p in DIRECT_PRESETS}
    ordered = list(DIRECT_PRESETS)
    for up in load_user_presets():
        if up["id"] in by_id:
            ordered = [up if x["id"] == up["id"] else x for x in ordered]
        else:
            ordered.append(up)
    return ordered


def save_user_preset(label: str, params: list[float] | tuple[float, ...], intensity: float = 0.90, desc: str = "") -> dict:
    clean_label = " ".join(str(label).strip().split())
    if not clean_label:
        raise ValueError("Preset name cannot be empty")
    pid = "user_" + "_".join(clean_label.casefold().replace("-", "_").split())
    norm = normalize_direct_params(params)
    entry = dict(
        id=pid,
        label=clean_label,
        intensity=max(0.0, min(1.0, float(intensity))),
        params=[round(v, 4) for v in norm],
        desc=desc or f"Saved synth preset ({clean_label})",
    )
    existing = [x for x in load_user_presets() if x["id"] != pid]
    existing.append(entry)
    path = user_presets_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    serializable = [
        dict(id=x["id"], label=x["label"], intensity=float(x["intensity"]), params=[float(v) for v in x["params"]], desc=x.get("desc", ""))
        for x in existing
    ]
    path.write_text(json.dumps(serializable, indent=2), encoding="utf-8")
    return dict(entry, params=tuple(entry["params"]), user=True)


def resolve_direct_preset(name: str) -> dict:
    raw = str(name).strip()
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        raw = raw[1:-1].strip()
    norm = "_".join(raw.casefold().replace("-", "_").split())
    for p in all_direct_presets():
        if norm == p["id"] or norm == "_".join(p["label"].casefold().replace("-", "_").split()):
            return p
    valid = ", ".join(p["id"] for p in all_direct_presets())
    raise ValueError(f"Unknown synth preset {name!r}; expected one of: {valid}")

# 11 Target Timbre presets for Mode 2 (`Timbre A→B`) — order MUST match `timbreTargetSpec` in native/PartialSynth.h!
TIMBRE_TARGETS: tuple[dict, ...] = (
    dict(idx=0,  id="juno_pad",      label="Warm Juno Pad",        group="Synths"),
    dict(idx=1,  id="dx7_epiano",    label="DX7 Electric Piano",   group="Synths"),
    dict(idx=2,  id="acid_303",      label="Acid 303",             group="Synths"),
    dict(idx=3,  id="supersaw",      label="Bright Supersaw",      group="Synths"),
    dict(idx=4,  id="tight_pluck",   label="Tight Pluck",          group="Synths"),
    dict(idx=5,  id="m1_organ",      label="Hollow M1 Organ",      group="Synths"),
    dict(idx=6,  id="sweet_dreams",  label="Sweet Dreams Synth",   group="Songs"),
    dict(idx=7,  id="blue_monday",   label="Blue Monday Synth",    group="Songs"),
    dict(idx=8,  id="we_found_love", label="We Found Love Saw",    group="Songs"),
    dict(idx=9,  id="always_fast",   label="Always Forever Fast",  group="Songs"),
    dict(idx=10, id="wonderwall",    label="Wonderwall Guitar",    group="Songs"),
)
TIMBRE_TARGET_BY_IDX: dict[int, dict] = {t["idx"]: t for t in TIMBRE_TARGETS}
TIMBRE_TARGET_BY_ID: dict[str, dict] = {t["id"]: t for t in TIMBRE_TARGETS}

# Curated, non-clangy musical one-click presets spanning Tone XY, Timbre A->B, and MIDI Synth!
CURATED_PRESETS: tuple[dict, ...] = (
    dict(id="original",     label="Original",       mode="tone",   x=0.50, y=0.50, intensity=0.00, timbre=0, desc="Exact studio original stem"),
    dict(id="velvet_pad",   label="Velvet Pad",     mode="tone",   x=0.22, y=0.12, intensity=0.85, timbre=0, desc="Warm dark low-pass + lush smooth hall"),
    dict(id="warm_analog",  label="Warm Analog",    mode="tone",   x=0.35, y=0.68, intensity=0.80, timbre=0, desc="Warm body + gentle analog tape drive"),
    dict(id="crisp_air",    label="Crisp Air",      mode="tone",   x=0.88, y=0.62, intensity=0.80, timbre=0, desc="Clean airy top-end presence + subtle sheen"),
    dict(id="rhodes_fm",    label="Rhodes FM",      mode="timbre", x=0.52, y=0.58, intensity=0.85, timbre=1, desc="Clean musical 2:1 DX7 electric piano timbre (zero clangor)"),
    dict(id="juno_pad",     label="Juno Pad",       mode="timbre", x=0.45, y=0.35, intensity=0.85, timbre=0, desc="Warm Juno-106 pad spectral envelope"),
    dict(id="m1_organ",     label="M1 Organ",       mode="timbre", x=0.48, y=0.45, intensity=0.85, timbre=5, desc="Classic 90s hollow woody house organ"),
    dict(id="tight_pluck",  label="Tight Pluck",    mode="timbre", x=0.58, y=0.65, intensity=0.85, timbre=4, desc="Lean, snappy mid-high pluck articulation"),
    dict(id="trance_saw",   label="Trance Saw",     mode="worlds", x=0.33, y=1.00, intensity=0.92, timbre=0, desc="Massive wide detuned supersaw + octave shimmer + kick-locked pump + hall"),
    dict(id="acid_303",     label="Acid 303",       mode="worlds", x=0.67, y=0.00, intensity=0.95, timbre=2, desc="Full TB-303 screaming resonant 4-pole ladder squelch + drive + 4-beat LFO"),
    dict(id="to_sweet",     label="→ Sweet Dreams", mode="timbre", x=0.50, y=0.55, intensity=0.88, timbre=6, desc="Morph spectral timbre toward Sweet Dreams synth"),
    dict(id="to_blue_mon",  label="→ Blue Monday",  mode="timbre", x=0.50, y=0.52, intensity=0.88, timbre=7, desc="Morph spectral timbre toward New Order Blue Monday synth"),
    dict(id="to_wfl_saw",   label="→ WFL Saw",      mode="timbre", x=0.55, y=0.60, intensity=0.88, timbre=8, desc="Morph spectral timbre toward We Found Love supersaw"),
    dict(id="midi_juno",    label="MIDI Juno Saw",  mode="midi",   x=0.58, y=0.12, intensity=1.00, timbre=0, desc="Pure polyphonic Juno sawtooth/pulse driven by song MIDI"),
    dict(id="midi_dx7",     label="MIDI Silky FM",  mode="midi",   x=0.66, y=0.82, intensity=1.00, timbre=0, desc="Pure polyphonic 2:1 DX7 E.Piano driven by song MIDI"),
)
CURATED_PRESET_BY_ID: dict[str, dict] = {p["id"]: p for p in CURATED_PRESETS}

# Whole-band simultaneous presets (keyed by stem role id, with `_default` fallback for any stem)
WHOLE_BAND_PRESETS: tuple[dict, ...] = (
    dict(id="all_original", label="All Original", roles={"_default": "original"}),
    dict(id="analog_80s",   label="80s Analog Band", roles={"bass": "warm_analog", "guitar": "to_sweet", "piano": "juno_pad", "other": "velvet_pad", "_default": "juno_pad"}),
    dict(id="clean_fm",     label="Clean FM Lounge", roles={"bass": "warm_analog", "guitar": "rhodes_fm", "piano": "rhodes_fm", "other": "m1_organ", "_default": "rhodes_fm"}),
    dict(id="club_drop",    label="Club Drop", roles={"bass": "acid_303", "guitar": "trance_saw", "piano": "tight_pluck", "other": "trance_saw", "_default": "trance_saw"}),
    dict(id="trance_rave",  label="Trance + 303", roles={"bass": "acid_303", "guitar": "acid_303", "piano": "trance_saw", "other": "trance_saw", "_default": "trance_saw"}),
    dict(id="cathedral",    label="Cathedral Pad", roles={"bass": "velvet_pad", "guitar": "juno_pad", "piano": "velvet_pad", "other": "velvet_pad", "_default": "velvet_pad"}),
    dict(id="midi_band",    label="Pure MIDI Band", roles={"bass": "midi_juno", "guitar": "midi_dx7", "piano": "midi_dx7", "other": "midi_juno", "_default": "midi_juno"}),
)


def kfm_path_for_stem(stem_path: str | Path) -> Path:
    """Canonical `.kfm` sidecar path beside a stem file (e.g. `bass.wv` -> `bass.kfm`)."""
    p = Path(stem_path)
    return p.with_suffix(KFM_EXT)


obp_path_for_stem = kfm_path_for_stem


def find_kfm_for_stem(stem_path: str | Path) -> Path | None:
    """Return existing `.kfm` sidecar beside `stem_path`, falling back to legacy `.obp`."""
    p = Path(stem_path)
    for ext in (KFM_EXT, ".obp"):
        cand = p.with_suffix(ext)
        if cand.is_file():
            return cand
    return None


@dataclass
class ObpData:
    sr: int
    hop: int
    n_frames: int
    n_slots: int
    n_samples: int
    flags: int
    freq_hz: np.ndarray        # float32 [n_frames, n_slots]
    amp_l_q15: np.ndarray      # int16 [n_frames, n_slots]
    amp_r_q15: np.ndarray      # int16 [n_frames, n_slots]
    phase_diff_q15: np.ndarray # int16 [n_frames, n_slots]
    transients_i16: np.ndarray | None  # int16 [n_samples, 2]
    noise_i16: np.ndarray | None       # int16 [n_samples, 2]


def write_obp(path: str | Path, data: ObpData, *, magic: bytes = KFM_MAGIC) -> Path:
    """Write a frame-major binary `.kfm` v1 file atomically."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix((out.suffix or KFM_EXT) + ".tmp")
    flags = OBP_FLAG_STN if (data.transients_i16 is not None and data.noise_i16 is not None) else 0
    header = struct.pack(
        OBP_HEADER_FMT,
        magic,
        OBP_VERSION,
        int(data.sr),
        int(data.hop),
        int(data.n_frames),
        int(data.n_slots),
        int(data.n_samples),
        int(flags),
    )
    with tmp.open("wb") as fh:
        fh.write(header)
        fh.write(np.ascontiguousarray(data.freq_hz, dtype="<f4").tobytes())
        fh.write(np.ascontiguousarray(data.amp_l_q15, dtype="<i2").tobytes())
        fh.write(np.ascontiguousarray(data.amp_r_q15, dtype="<i2").tobytes())
        fh.write(np.ascontiguousarray(data.phase_diff_q15, dtype="<i2").tobytes())
        if flags & OBP_FLAG_STN:
            fh.write(np.ascontiguousarray(data.transients_i16, dtype="<i2").tobytes())
            fh.write(np.ascontiguousarray(data.noise_i16, dtype="<i2").tobytes())
    tmp.replace(out)
    return out


write_kfm = write_obp


def read_obp(path: str | Path) -> ObpData:
    """Read a binary `.kfm` (or legacy `.obp`) v1 file back into numpy arrays."""
    raw = Path(path).read_bytes()
    if len(raw) < OBP_HEADER_SIZE:
        raise ValueError(f"Truncated .kfm file: {path}")
    magic, ver, sr, hop, n_frames, n_slots, n_samples, flags = struct.unpack_from(OBP_HEADER_FMT, raw, 0)
    if magic not in KFM_MAGICS or ver != OBP_VERSION:
        raise ValueError(f"Unsupported .kfm header ({magic!r}, v{ver}) in {path}")
    off = OBP_HEADER_SIZE
    ms = n_frames * n_slots

    def _take(dtype, count, shape):
        nonlocal off
        dt = np.dtype(dtype)
        nbytes = count * dt.itemsize
        arr = np.frombuffer(raw, dtype=dt, count=count, offset=off).reshape(shape).copy()
        off += nbytes
        return arr

    freq_hz = _take("<f4", ms, (n_frames, n_slots))
    amp_l_q15 = _take("<i2", ms, (n_frames, n_slots))
    amp_r_q15 = _take("<i2", ms, (n_frames, n_slots))
    phase_diff_q15 = _take("<i2", ms, (n_frames, n_slots))
    transients_i16 = None
    noise_i16 = None
    if flags & OBP_FLAG_STN:
        transients_i16 = _take("<i2", n_samples * 2, (n_samples, 2))
        noise_i16 = _take("<i2", n_samples * 2, (n_samples, 2))
    return ObpData(
        sr=sr, hop=hop, n_frames=n_frames, n_slots=n_slots, n_samples=n_samples, flags=flags,
        freq_hz=freq_hz, amp_l_q15=amp_l_q15, amp_r_q15=amp_r_q15, phase_diff_q15=phase_diff_q15,
        transients_i16=transients_i16, noise_i16=noise_i16,
    )


read_kfm = read_obp


def decode_stereo_f32(path: str | Path, sr: int = OBP_SR) -> np.ndarray:
    """Decode any audio file to float32 [2, T] at `sr` Hz via ffmpeg."""
    cmd = [
        "ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
        "-f", "f32le", "-ac", "2", "-ar", str(sr), "-",
    ]
    raw = subprocess.check_output(cmd)
    if not raw:
        return np.zeros((2, 0), dtype=np.float32)
    return np.frombuffer(raw, dtype="<f4").reshape(-1, 2).T.copy()


def _stn_split_residual(rem_2t: np.ndarray, sr: int = OBP_SR) -> tuple[np.ndarray, np.ndarray]:
    """Fierro & Valimaki-style fuzzy median-filter STFT split: `rem == transients + noise`."""
    from scipy.ndimage import median_filter
    from scipy import signal

    T = rem_2t.shape[1]
    if T < 512 or float(np.sqrt(np.mean(rem_2t ** 2))) < 1e-6:
        return np.zeros_like(rem_2t), rem_2t.copy()

    n_fft = 1024
    hop = 256
    trans = np.zeros_like(rem_2t)
    noise = np.zeros_like(rem_2t)
    for ch in range(2):
        _, _, Z = signal.stft(rem_2t[ch], fs=sr, window="hann", nperseg=n_fft, noverlap=n_fft - hop)
        mag = np.abs(Z)
        # Vertical median across frequency bins -> broadband impulsive transients
        t_est = median_filter(mag, size=(17, 1))
        # Horizontal median across time frames -> steady diffuse noise / reverb wash
        n_est = median_filter(mag, size=(1, 11))
        # Soft Wiener/fuzzy mask preserving exact reconstruction: M_t + M_n == 1
        m_t = (t_est ** 2) / (t_est ** 2 + n_est ** 2 + 1e-12)
        _, x_t = signal.istft(Z * m_t, fs=sr, window="hann", nperseg=n_fft, noverlap=n_fft - hop)
        x_t = x_t[:T].astype(np.float32)
        trans[ch] = x_t
        noise[ch] = rem_2t[ch] - x_t
    return trans, noise


def _link_mq_compact(
    freq_mk: np.ndarray,
    al_mk: np.ndarray,
    ar_mk: np.ndarray,
    pl_mk: np.ndarray,
    pr_mk: np.ndarray,
    n_slots: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Link frame peaks into `n_slots` continuous LRU-allocated MQ slots (shape [M, S])."""
    M, _ = freq_mk.shape
    S = n_slots
    f_out = np.zeros((M, S), dtype=np.float32)
    al_out = np.zeros((M, S), dtype=np.float32)
    ar_out = np.zeros((M, S), dtype=np.float32)
    pl_out = np.zeros((M, S), dtype=np.float32)
    pr_out = np.zeros((M, S), dtype=np.float32)
    act_out = np.zeros((M, S), dtype=bool)

    last_used = np.full(S, -100, dtype=np.int32)
    prev_slots: list[int] = []
    prev_freqs = np.zeros(0, dtype=np.float32)

    for m in range(M):
        al_m = al_mk[m]
        ar_m = ar_mk[m]
        mag_m = np.sqrt(al_m * al_m + ar_m * ar_m)
        valid_idx = np.where(mag_m > 1e-6)[0]
        if len(valid_idx) == 0:
            prev_slots = []
            prev_freqs = np.zeros(0, dtype=np.float32)
            continue

        cur_freqs = freq_mk[m, valid_idx]
        matched_cur = np.zeros(len(valid_idx), dtype=bool)
        new_slots: list[int] = []
        new_freqs: list[float] = []
        occupied = set()

        if prev_slots:
            diff = np.abs(prev_freqs[:, None] - cur_freqs[None, :])
            tol = np.maximum(18.0, 0.032 * prev_freqs)[:, None]
            pi_arr, ci_arr = np.where(diff <= tol)
            if len(pi_arr) > 0:
                order = np.argsort(diff[pi_arr, ci_arr])
                used_prev = set()
                for idx in order:
                    pi = int(pi_arr[idx])
                    ci = int(ci_arr[idx])
                    if pi in used_prev or matched_cur[ci]:
                        continue
                    used_prev.add(pi)
                    matched_cur[ci] = True
                    slot = prev_slots[pi]
                    vi = valid_idx[ci]
                    f_out[m, slot] = freq_mk[m, vi]
                    al_out[m, slot] = al_m[vi]
                    ar_out[m, slot] = ar_m[vi]
                    pl_out[m, slot] = pl_mk[m, vi]
                    pr_out[m, slot] = pr_mk[m, vi]
                    act_out[m, slot] = True
                    last_used[slot] = m
                    occupied.add(slot)
                    new_slots.append(slot)
                    new_freqs.append(float(freq_mk[m, vi]))

        unmatched = np.where(~matched_cur)[0]
        if len(unmatched) > 0:
            # Prefer slots untouched at m-1 (clean death ramp), ordered least-recently-used
            blocked = occupied.union(prev_slots)
            free_slots = [s for s in range(S) if s not in blocked]
            free_slots.sort(key=lambda s: int(last_used[s]))
            unmatched = unmatched[np.argsort(-mag_m[valid_idx[unmatched]])]
            fi = 0
            for ci in unmatched:
                if fi >= len(free_slots):
                    break
                slot = free_slots[fi]
                fi += 1
                vi = valid_idx[ci]
                f_out[m, slot] = freq_mk[m, vi]
                al_out[m, slot] = al_m[vi]
                ar_out[m, slot] = ar_m[vi]
                pl_out[m, slot] = pl_mk[m, vi]
                pr_out[m, slot] = pr_mk[m, vi]
                act_out[m, slot] = True
                last_used[slot] = m
                new_slots.append(slot)
                new_freqs.append(float(freq_mk[m, vi]))

        prev_slots = new_slots
        prev_freqs = np.array(new_freqs, dtype=np.float32)

    return f_out, al_out, ar_out, pl_out, pr_out, act_out


def _analyze_numpy_fallback(
    audio_2t: np.ndarray,
    sr: int,
    hop: int,
    n_slots: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Pure-NumPy/SciPy 2-pass stereo MQ sinusoidal tracker (used when PyTorch is absent)."""
    from scipy import signal

    T = int(audio_2t.shape[1])
    n_frames = 1 + max(0, (T + hop - 1) // hop)
    rem = audio_2t.astype(np.float32, copy=True)
    tonal = np.zeros_like(rem)
    k1 = max(12, int(round(n_slots * 0.42)))
    k2 = max(12, n_slots - k1)
    all_f, all_al, all_ar, all_pl, all_pr = [], [], [], [], []

    def _extract_np(x: np.ndarray, n_fft: int, k_peaks: int, min_hz: float, max_hz: float, rel_db: float):
        pad = n_fft // 2
        need = (n_frames - 1) * hop + n_fft
        pad_r = max(pad, need - T - pad)
        xp = np.pad(x, ((0, 0), (pad, pad_r)))
        win = np.hanning(n_fft + 1)[:-1].astype(np.float32)  # periodic Hann
        win_sum = float(win.sum())
        idx = np.arange(n_frames)[:, None] * hop + np.arange(n_fft)[None, :]
        fl = xp[0][idx] * win[None, :]
        fr = xp[1][idx] * win[None, :]
        sl = np.fft.rfft(np.roll(fl, -(n_fft // 2), axis=-1), axis=-1)
        sr_ = np.fft.rfft(np.roll(fr, -(n_fft // 2), axis=-1), axis=-1)
        power = (sl.real ** 2 + sl.imag ** 2) + (sr_.real ** 2 + sr_.imag ** 2)

        b_lo = max(2, int(math.ceil(min_hz * n_fft / sr)))
        b_hi = min(power.shape[1] - 2, int(math.floor(max_hz * n_fft / sr)))
        p_mid = power[:, 1:-1]
        is_peak = (p_mid > power[:, :-2]) & (p_mid >= power[:, 2:])
        valid = np.zeros_like(is_peak)
        valid[:, b_lo - 1 : b_hi - 1] = True
        is_peak &= valid

        g_peak = float(power.max()) + 1e-18
        f_peak = power.max(axis=1, keepdims=True) + 1e-18
        thr = np.maximum(f_peak * (10.0 ** (-48.0 / 10.0)), g_peak * (10.0 ** (rel_db / 10.0)))
        cand = np.where(is_peak, p_mid, 0.0)
        k_eff = min(k_peaks, cand.shape[1])
        top_i = np.argpartition(-cand, kth=k_eff - 1, axis=1)[:, :k_eff]
        rows = np.arange(n_frames)[:, None]
        top_v = cand[rows, top_i]
        top_idx = top_i + 1
        keep = top_v > thr

        eps = 1e-18
        pl = np.log(power[rows, top_idx - 1] + eps)
        pc = np.log(power[rows, top_idx] + eps)
        pr = np.log(power[rows, top_idx + 1] + eps)
        den = pl - 2.0 * pc + pr
        safe_den = np.where(np.abs(den) > 1e-9, den, 1.0)
        delta = np.where(np.abs(den) > 1e-9, 0.5 * (pl - pr) / safe_den, 0.0)
        delta = np.clip(delta, -0.5, 0.5)
        freq_hz = ((top_idx + delta) * (sr / n_fft)).astype(np.float32)

        # Zero-phase Hann mainlobe compensation W(delta) = sinc(delta)/(1 - delta^2)
        d = delta.astype(np.float32)
        sinc_d = np.sinc(d)
        w_comp = np.where(np.abs(d) > 1e-4, sinc_d / np.maximum(1e-4, 1.0 - d * d), 1.0)
        scale = (2.0 / win_sum) / np.maximum(0.25, w_comp)
        cl = sl[rows, top_idx] * scale
        cr = sr_[rows, top_idx] * scale
        al = np.where(keep, np.abs(cl), 0.0).astype(np.float32)
        ar = np.where(keep, np.abs(cr), 0.0).astype(np.float32)
        phl = np.where(keep, np.angle(cl), 0.0).astype(np.float32)
        phr = np.where(keep, np.angle(cr), 0.0).astype(np.float32)
        return freq_hz, al, ar, phl, phr

    def _synth_np(f_ms, al_ms, ar_ms, pl_ms, pr_ms, act_ms):
        two_pi = 2.0 * math.pi
        T_hop = hop / float(sr)
        u = np.arange(hop, dtype=np.float32) / float(hop)
        t = u * T_hop
        t2, t3 = t * t, t * t * t
        n_seg = n_frames - 1
        out = np.zeros((2, n_seg * hop), dtype=np.float32)
        for m in range(n_seg):
            a0, a1 = act_ms[m], act_ms[m + 1]
            any_s = a0 | a1
            if not any_s.any():
                continue
            both = a0 & a1
            f0 = np.where(a0, f_ms[m], f_ms[m + 1])[any_s]
            f1 = np.where(a1, f_ms[m + 1], f_ms[m])[any_s]
            w0, w1 = two_pi * f0, two_pi * f1
            b_m = both[any_s]
            l0 = np.where(a0, al_ms[m], 0.0)[any_s]
            l1 = np.where(a1, al_ms[m + 1], 0.0)[any_s]
            r0 = np.where(a0, ar_ms[m], 0.0)[any_s]
            r1 = np.where(a1, ar_ms[m + 1], 0.0)[any_s]
            pl0 = np.where(a0, pl_ms[m], pl_ms[m + 1] - two_pi * f_ms[m + 1] * T_hop)[any_s]
            pl1 = np.where(a1, pl_ms[m + 1], pl_ms[m] + two_pi * f_ms[m] * T_hop)[any_s]
            pr0 = np.where(a0, pr_ms[m], pr_ms[m + 1] - two_pi * f_ms[m + 1] * T_hop)[any_s]
            pr1 = np.where(a1, pr_ms[m + 1], pr_ms[m] + two_pi * f_ms[m] * T_hop)[any_s]

            def _ab(p0, p1):
                ms = np.round(((p0 + w0 * T_hop - p1) + 0.5 * (w1 - w0) * T_hop) / two_pi)
                de = np.where(b_m, (p1 - p0 - w0 * T_hop) + two_pi * ms, 0.0)
                dw = np.where(b_m, w1 - w0, 0.0)
                return (3.0 / (T_hop ** 2)) * de - (1.0 / T_hop) * dw, (-2.0 / (T_hop ** 3)) * de + (1.0 / (T_hop ** 2)) * dw

            al_c, bl_c = _ab(pl0, pl1)
            ar_c, br_c = _ab(pr0, pr1)
            el = l0[:, None] + (l1 - l0)[:, None] * u[None, :]
            er = r0[:, None] + (r1 - r0)[:, None] * u[None, :]
            thl = pl0[:, None] + w0[:, None] * t[None, :] + al_c[:, None] * t2[None, :] + bl_c[:, None] * t3[None, :]
            thr = pr0[:, None] + w0[:, None] * t[None, :] + ar_c[:, None] * t2[None, :] + br_c[:, None] * t3[None, :]
            out[0, m * hop : (m + 1) * hop] = (el * np.cos(thl)).sum(axis=0)
            out[1, m * hop : (m + 1) * hop] = (er * np.cos(thr)).sum(axis=0)
        return out[:, :T] if out.shape[1] >= T else np.pad(out, ((0, 0), (0, T - out.shape[1])))

    for n_fft, k_peaks, min_hz, max_hz, rel_db in ((4096, k1, 32.0, 1400.0, -56.0), (2048, k2, 35.0, 15500.0, -52.0)):
        f_mk, al_mk, ar_mk, pl_mk, pr_mk = _extract_np(rem, n_fft, k_peaks, min_hz, max_hz, rel_db)
        pass_slots = min(n_slots, k_peaks * 2 + 8)
        f_ms, al_ms, ar_ms, pl_ms, pr_ms, act_ms = _link_mq_compact(f_mk, al_mk, ar_mk, pl_mk, pr_mk, pass_slots)
        s_pass = _synth_np(f_ms, al_ms, ar_ms, pl_ms, pr_ms, act_ms)
        tonal = tonal + s_pass
        rem = audio_2t - tonal
        all_f.append(f_mk); all_al.append(al_mk); all_ar.append(ar_mk); all_pl.append(pl_mk); all_pr.append(pr_mk)

    f_ms, al_ms, ar_ms, pl_ms, pr_ms, act_ms = _link_mq_compact(
        np.concatenate(all_f, axis=1), np.concatenate(all_al, axis=1), np.concatenate(all_ar, axis=1),
        np.concatenate(all_pl, axis=1), np.concatenate(all_pr, axis=1), n_slots,
    )
    tonal_final = _synth_np(f_ms, al_ms, ar_ms, pl_ms, pr_ms, act_ms)
    return f_ms, al_ms, ar_ms, pl_ms, pr_ms, act_ms, audio_2t - tonal_final


def analyze_stem_to_obp(
    audio_2t: np.ndarray,
    *,
    sr: int = OBP_SR,
    hop: int = OBP_HOP,
    n_slots: int = 48,
    device: str | None = None,
) -> tuple[ObpData, dict]:
    """Analyze a stereo stem [2, T] at 48 kHz into compact `.kfm` v1 + 3-way STN metrics.

    Uses PyTorch GPU (ROCm/CUDA) when available; on CPU, automatically uses the fast
    pure-NumPy/SciPy path (nearly 2x faster than PyTorch CPU with identical tonal capture).
    """
    t0 = time.perf_counter()
    T = int(audio_2t.shape[1])
    n_frames = 1 + max(0, (T + hop - 1) // hop)
    use_torch = (device not in ("numpy", "numpy-cpu"))
    if use_torch:
        try:
            import torch
            import torch.nn.functional as F
            if device is None and not torch.cuda.is_available():
                use_torch = False
        except ImportError:
            use_torch = False

    if not use_torch:
        f_ms, al_ms, ar_ms, pl_ms, pr_ms, act_ms, rem_final = _analyze_numpy_fallback(audio_2t, sr, hop, n_slots)
        dev_label = "numpy-cpu"
    else:
        if device is None:
            dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        else:
            dev = torch.device(device)
        dev_label = str(dev)
        x_orig = torch.from_numpy(np.ascontiguousarray(audio_2t, dtype=np.float32)).to(dev)
        rem = x_orig.clone()
        tonal_sum = torch.zeros_like(x_orig)

        k1 = max(12, int(round(n_slots * 0.42)))
        k2 = max(12, n_slots - k1)
        pass_cfgs = (
            (4096, k1, 32.0, 1400.0, -56.0),
            (2048, k2, 35.0, 15500.0, -52.0),
        )
        all_f, all_al, all_ar, all_pl, all_pr = [], [], [], [], []

        def _extract_peaks(x: torch.Tensor, n_fft: int, k_peaks: int, min_hz: float, max_hz: float, rel_db: float):
            pad = n_fft // 2
            need = (n_frames - 1) * hop + n_fft
            pad_r = max(pad, need - T - pad)
            x_pad = F.pad(x, (pad, pad_r))
            frames = x_pad.unfold(1, n_fft, hop)[:, :n_frames, :]
            win = torch.hann_window(n_fft, periodic=True, device=dev, dtype=torch.float32)
            win_sum = float(win.sum().item())
            w_frames = frames * win.view(1, 1, n_fft)
            w_shift = torch.roll(w_frames, shifts=-(n_fft // 2), dims=-1)
            spec = torch.fft.rfft(w_shift, dim=-1)
            power = (spec.real ** 2 + spec.imag ** 2).sum(dim=0)

            n_bins = power.shape[1]
            b_lo = max(2, int(math.ceil(min_hz * n_fft / sr)))
            b_hi = min(n_bins - 2, int(math.floor(max_hz * n_fft / sr)))
            p_mid = power[:, 1:-1]
            is_peak = (p_mid > power[:, :-2]) & (p_mid >= power[:, 2:])
            valid = torch.zeros_like(is_peak)
            valid[:, b_lo - 1 : b_hi - 1] = True
            is_peak = is_peak & valid

            g_peak = float(power.max().item()) + 1e-18
            f_peak = power.max(dim=1, keepdim=True).values + 1e-18
            abs_thr = g_peak * (10.0 ** (rel_db / 10.0))
            rel_thr = f_peak * (10.0 ** (-48.0 / 10.0))
            thr = torch.maximum(rel_thr[:, 0:1], torch.tensor(abs_thr, device=dev))

            cand = torch.where(is_peak, p_mid, torch.zeros_like(p_mid))
            k_eff = min(k_peaks, cand.shape[1])
            top_v, top_i = torch.topk(cand, k=k_eff, dim=1)
            top_idx = top_i + 1
            keep = top_v > thr

            eps = 1e-18
            pl = torch.log(torch.gather(power, 1, top_idx - 1) + eps)
            pc = torch.log(torch.gather(power, 1, top_idx) + eps)
            pr = torch.log(torch.gather(power, 1, top_idx + 1) + eps)
            den = pl - 2.0 * pc + pr
            delta = torch.where(den.abs() > 1e-9, 0.5 * (pl - pr) / den, torch.zeros_like(den))
            delta = torch.clamp(delta, -0.5, 0.5)
            freq_hz = (top_idx.float() + delta) * (sr / n_fft)

            t_n = (torch.arange(n_fft, device=dev, dtype=torch.float32) - (n_fft // 2)) / sr
            al_out = torch.zeros((n_frames, k_eff), device=dev, dtype=torch.float32)
            ar_out = torch.zeros((n_frames, k_eff), device=dev, dtype=torch.float32)
            pl_out = torch.zeros((n_frames, k_eff), device=dev, dtype=torch.float32)
            pr_out = torch.zeros((n_frames, k_eff), device=dev, dtype=torch.float32)
            scale = 2.0 / win_sum
            chunk = 256 if n_fft >= 4096 else 512
            for m0 in range(0, n_frames, chunk):
                m1 = min(n_frames, m0 + chunk)
                ang = (2.0 * math.pi) * freq_hz[m0:m1].unsqueeze(-1) * t_n.view(1, 1, n_fft)
                ca, sa = torch.cos(ang), torch.sin(ang)
                wl = w_frames[0, m0:m1].unsqueeze(-1)
                wr = w_frames[1, m0:m1].unsqueeze(-1)
                rel_l = torch.bmm(ca, wl).squeeze(-1) * scale
                iml_l = -torch.bmm(sa, wl).squeeze(-1) * scale
                rel_r = torch.bmm(ca, wr).squeeze(-1) * scale
                iml_r = -torch.bmm(sa, wr).squeeze(-1) * scale
                km = keep[m0:m1]
                al_out[m0:m1] = torch.where(km, torch.sqrt(rel_l ** 2 + iml_l ** 2 + 1e-18), torch.zeros_like(rel_l))
                ar_out[m0:m1] = torch.where(km, torch.sqrt(rel_r ** 2 + iml_r ** 2 + 1e-18), torch.zeros_like(rel_r))
                pl_out[m0:m1] = torch.where(km, torch.atan2(iml_l, rel_l), torch.zeros_like(rel_l))
                pr_out[m0:m1] = torch.where(km, torch.atan2(iml_r, rel_r), torch.zeros_like(rel_r))

            return (
                freq_hz.cpu().numpy(),
                al_out.cpu().numpy(),
                ar_out.cpu().numpy(),
                pl_out.cpu().numpy(),
                pr_out.cpu().numpy(),
            )

        def _synth_mq_cubic(f_ms_, al_ms_, ar_ms_, pl_ms_, pr_ms_, act_ms_) -> torch.Tensor:
            freq = torch.from_numpy(f_ms_.T.copy()).to(dev)
            al = torch.from_numpy(al_ms_.T.copy()).to(dev)
            ar = torch.from_numpy(ar_ms_.T.copy()).to(dev)
            pl = torch.from_numpy(pl_ms_.T.copy()).to(dev)
            pr = torch.from_numpy(pr_ms_.T.copy()).to(dev)
            act = torch.from_numpy(act_ms_.T.copy()).to(dev)

            two_pi = 2.0 * math.pi
            T_hop = hop / float(sr)
            act0, act1 = act[:, :-1], act[:, 1:]
            both = act0 & act1
            any_s = act0 | act1
            w0 = two_pi * torch.where(act0, freq[:, :-1], freq[:, 1:])
            w1 = two_pi * torch.where(act1, freq[:, 1:], freq[:, :-1])
            al0 = torch.where(act0, al[:, :-1], torch.zeros_like(al[:, :-1]))
            al1 = torch.where(act1, al[:, 1:], torch.zeros_like(al[:, 1:]))
            ar0 = torch.where(act0, ar[:, :-1], torch.zeros_like(ar[:, :-1]))
            ar1 = torch.where(act1, ar[:, 1:], torch.zeros_like(ar[:, 1:]))
            pl0 = torch.where(act0, pl[:, :-1], pl[:, 1:] - w1 * T_hop)
            pl1 = torch.where(act1, pl[:, 1:], pl[:, :-1] + w0 * T_hop)
            pr0 = torch.where(act0, pr[:, :-1], pr[:, 1:] - w1 * T_hop)
            pr1 = torch.where(act1, pr[:, 1:], pr[:, :-1] + w0 * T_hop)

            def _ab(p0, p1):
                ms = torch.round(((p0 + w0 * T_hop - p1) + 0.5 * (w1 - w0) * T_hop) / two_pi)
                de = torch.where(both, (p1 - p0 - w0 * T_hop) + two_pi * ms, torch.zeros_like(p0))
                dw = torch.where(both, w1 - w0, torch.zeros_like(w0))
                return (3.0 / (T_hop ** 2)) * de - (1.0 / T_hop) * dw, (-2.0 / (T_hop ** 3)) * de + (1.0 / (T_hop ** 2)) * dw

            a_l, b_l = _ab(pl0, pl1)
            a_r, b_r = _ab(pr0, pr1)
            u = torch.arange(hop, device=dev, dtype=torch.float32) / float(hop)
            t = u * T_hop
            t2, t3 = t * t, t * t * t
            n_seg = n_frames - 1
            out = torch.zeros((2, n_seg * hop), device=dev, dtype=torch.float32)
            for s0 in range(0, n_seg, 512):
                s1 = min(n_seg, s0 + 512)
                ma = any_s[:, s0:s1].unsqueeze(-1)
                el = al0[:, s0:s1].unsqueeze(-1) + (al1[:, s0:s1] - al0[:, s0:s1]).unsqueeze(-1) * u.view(1, 1, hop)
                er = ar0[:, s0:s1].unsqueeze(-1) + (ar1[:, s0:s1] - ar0[:, s0:s1]).unsqueeze(-1) * u.view(1, 1, hop)
                thl = pl0[:, s0:s1].unsqueeze(-1) + w0[:, s0:s1].unsqueeze(-1) * t.view(1, 1, hop) + a_l[:, s0:s1].unsqueeze(-1) * t2.view(1, 1, hop) + b_l[:, s0:s1].unsqueeze(-1) * t3.view(1, 1, hop)
                thr = pr0[:, s0:s1].unsqueeze(-1) + w0[:, s0:s1].unsqueeze(-1) * t.view(1, 1, hop) + a_r[:, s0:s1].unsqueeze(-1) * t2.view(1, 1, hop) + b_r[:, s0:s1].unsqueeze(-1) * t3.view(1, 1, hop)
                out[0, s0 * hop : s1 * hop] = (ma.float() * el * torch.cos(thl)).sum(dim=0).reshape(-1)
                out[1, s0 * hop : s1 * hop] = (ma.float() * er * torch.cos(thr)).sum(dim=0).reshape(-1)
            return out[:, :T] if out.shape[1] >= T else F.pad(out, (0, T - out.shape[1]))

        for n_fft, k_peaks, min_hz, max_hz, rel_db in pass_cfgs:
            f_mk, al_mk, ar_mk, pl_mk, pr_mk = _extract_peaks(rem, n_fft, k_peaks, min_hz, max_hz, rel_db)
            pass_slots = min(n_slots, k_peaks * 2 + 8)
            f_ms, al_ms, ar_ms, pl_ms, pr_ms, act_ms = _link_mq_compact(f_mk, al_mk, ar_mk, pl_mk, pr_mk, pass_slots)
            s_pass = _synth_mq_cubic(f_ms, al_ms, ar_ms, pl_ms, pr_ms, act_ms)
            tonal_sum = tonal_sum + s_pass
            rem = x_orig - tonal_sum
            all_f.append(f_mk)
            all_al.append(al_mk)
            all_ar.append(ar_mk)
            all_pl.append(pl_mk)
            all_pr.append(pr_mk)

        comb_f = np.concatenate(all_f, axis=1)
        comb_al = np.concatenate(all_al, axis=1)
        comb_ar = np.concatenate(all_ar, axis=1)
        comb_pl = np.concatenate(all_pl, axis=1)
        comb_pr = np.concatenate(all_pr, axis=1)
        f_ms, al_ms, ar_ms, pl_ms, pr_ms, act_ms = _link_mq_compact(comb_f, comb_al, comb_ar, comb_pl, comb_pr, n_slots)
        tonal_final = _synth_mq_cubic(f_ms, al_ms, ar_ms, pl_ms, pr_ms, act_ms)
        rem_final = (x_orig - tonal_final).cpu().numpy()

    orig_e = float(np.sum(audio_2t.astype(np.float64) ** 2)) + 1e-12
    rem_e = float(np.sum(rem_final.astype(np.float64) ** 2))
    tonal_pct = 100.0 * max(0.0, 1.0 - rem_e / orig_e)

    trans_2t, noise_2t = _stn_split_residual(rem_final, sr=sr)
    trans_pct = 100.0 * float(np.sum(trans_2t.astype(np.float64) ** 2)) / orig_e
    noise_pct = 100.0 * float(np.sum(noise_2t.astype(np.float64) ** 2)) / orig_e

    f_pack = np.where(act_ms, f_ms, 0.0).astype(np.float32)
    al_q15 = np.clip(np.rint(np.where(act_ms, al_ms, 0.0) * 32767.0), 0, 32767).astype(np.int16)
    ar_q15 = np.clip(np.rint(np.where(act_ms, ar_ms, 0.0) * 32767.0), 0, 32767).astype(np.int16)
    dph = np.arctan2(np.sin(pr_ms - pl_ms), np.cos(pr_ms - pl_ms))
    ph_q15 = np.clip(np.rint(np.where(act_ms, dph / math.pi, 0.0) * 32767.0), -32767, 32767).astype(np.int16)
    tr_i16 = np.clip(np.rint(trans_2t.T * 32767.0), -32768, 32767).astype(np.int16)
    no_i16 = np.clip(np.rint(noise_2t.T * 32767.0), -32768, 32767).astype(np.int16)

    obp = ObpData(
        sr=sr, hop=hop, n_frames=n_frames, n_slots=n_slots, n_samples=T, flags=OBP_FLAG_STN,
        freq_hz=f_pack, amp_l_q15=al_q15, amp_r_q15=ar_q15, phase_diff_q15=ph_q15,
        transients_i16=tr_i16, noise_i16=no_i16,
    )
    stats = {
        "sr": sr,
        "dur_s": round(T / float(sr), 2),
        "n_slots": n_slots,
        "tonal_capture_pct": round(tonal_pct, 2),
        "transient_pct": round(trans_pct, 2),
        "noise_pct": round(noise_pct, 2),
        "device": dev_label,
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    return obp, stats


def _discover_non_drum_stems(sdir: Path) -> list[dict]:
    """Self-contained non-drum stem discovery (no runtime `audio` import required)."""
    info = {}
    sj = sdir / "song.json"
    if sj.is_file():
        try:
            info = json.loads(sj.read_text(encoding="utf-8"))
        except Exception:
            info = {}
    stems: list[dict] = []
    custom = info.get("instruments") if isinstance(info, dict) else None
    if isinstance(custom, list) and custom:
        for item in custom:
            if not isinstance(item, dict):
                continue
            sid = str(item.get("id") or "").strip()
            rel = str(item.get("file") or "").strip()
            if not sid or not rel:
                continue
            p = sdir / rel
            if not p.is_file() or not p.stat().st_size:
                continue
            if not bool(item.get("isDrums", sid.casefold() == "drums")):
                stems.append({"id": sid, "path": str(p)})
        return stems
    for role in ("bass", "guitar", "piano", "other"):
        found = None
        for parent in (sdir, sdir / "extraction"):
            for ext in (".wv", ".flac", ".wav"):
                p = parent / f"{role}{ext}"
                if p.is_file() and p.stat().st_size > 0:
                    found = p
                    break
            if found is not None:
                break
        if found is not None:
            stems.append({"id": role, "path": str(found)})
    return stems


def prep_song_folder(
    folder: str | Path,
    *,
    overwrite: bool = False,
    device: str | None = None,
) -> list[dict]:
    """Analyze every non-drum instrument stem in a song folder into `.kfm` sidecars.

    If a song has separated Demucs stems (`bass`, `guitar`, `piano`, `other`) either in the
    song root or in `extraction/`, analyzes each independently (`bass.kfm`, `guitar.kfm`,
    `piano.kfm`, `other.kfm`).
    If a song only has `backing` + `drums`, computes `melodic = backing - drums` and writes
    `melodic.kfm` (so even 2-stem songs get full Option B XY Pad & Synth Lab control!).
    """
    sdir = Path(folder)
    results: list[dict] = []

    non_drum = _discover_non_drum_stems(sdir)
    if non_drum:
        for st in non_drum:
            spath = Path(st["path"])
            out_p = kfm_path_for_stem(spath)
            legacy_p = spath.with_suffix(".obp")
            if not overwrite:
                if out_p.is_file():
                    results.append({"stem": st["id"], "path": str(out_p), "skipped": True})
                    continue
                if legacy_p.is_file():
                    legacy_p.replace(out_p)
                    results.append({"stem": st["id"], "path": str(out_p), "skipped": True, "renamed": True})
                    continue
            pcm = decode_stereo_f32(spath, sr=OBP_SR)
            if pcm.shape[1] < OBP_HOP * 4:
                continue
            slots = 56 if st["id"] in ("other", "melodic") else 44
            obp, stats = analyze_stem_to_obp(pcm, sr=OBP_SR, hop=OBP_HOP, n_slots=slots, device=device)
            write_kfm(out_p, obp)
            results.append({"stem": st["id"], "path": str(out_p), "mb": round(out_p.stat().st_size / 1e6, 2), **stats})
        return results

    # Fallback for 2-stem songs (backing + drums): create `melodic.kfm` from `backing - drums`
    backing_p = next(
        (sdir / f"backing{ext}" for ext in (".wv", ".flac", ".wav")
         if (sdir / f"backing{ext}").is_file() and (sdir / f"backing{ext}").stat().st_size > 0),
        None,
    )
    drums_p = next(
        (sdir / f"drums{ext}" for ext in (".wv", ".flac", ".wav")
         if (sdir / f"drums{ext}").is_file() and (sdir / f"drums{ext}").stat().st_size > 0),
        None,
    )
    if backing_p is None:
        return results
    out_p = sdir / "melodic.kfm"
    legacy_p = sdir / "melodic.obp"
    if not overwrite:
        if out_p.is_file():
            return [{"stem": "melodic", "path": str(out_p), "skipped": True}]
        if legacy_p.is_file():
            legacy_p.replace(out_p)
            return [{"stem": "melodic", "path": str(out_p), "skipped": True, "renamed": True}]
    b_pcm = decode_stereo_f32(backing_p, sr=OBP_SR)
    if drums_p is not None:
        d_pcm = decode_stereo_f32(drums_p, sr=OBP_SR)
        n = min(b_pcm.shape[1], d_pcm.shape[1])
        m_pcm = b_pcm[:, :n] - d_pcm[:, :n]
    else:
        m_pcm = b_pcm
    if m_pcm.shape[1] < OBP_HOP * 4:
        return results
    obp, stats = analyze_stem_to_obp(m_pcm, sr=OBP_SR, hop=OBP_HOP, n_slots=64, device=device)
    write_kfm(out_p, obp)
    return [{"stem": "melodic", "path": str(out_p), "mb": round(out_p.stat().st_size / 1e6, 2), **stats}]


def prep_song_kfm(
    folder: str | Path,
    *,
    overwrite: bool = False,
    device: str | None = None,
    stage=None,
) -> list[dict]:
    """Song-importer entry point for preparing `.kfm` partial wavetables.

    Defaults to CPU (`numpy`) so background imports keep the Radeon GPU free for live
    karaoke performance (matching `song_models.py`), unless `KARAOKE_KFM_DEVICE` is set.
    Set `KARAOKE_SKIP_KFM=1` to bypass.
    """
    if str(os.environ.get("KARAOKE_SKIP_KFM", "")).strip().lower() in ("1", "true", "yes"):
        return []
    dev = device or os.environ.get("KARAOKE_KFM_DEVICE") or "numpy"
    if stage is not None:
        stage("Building per-stem .kfm synth wavetables (CPU)")
    return prep_song_folder(folder, overwrite=overwrite, device=dev)
