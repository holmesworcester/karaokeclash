"""Cue-point in/out selection engine for vocoded-chant continuous karaoke mixes.

Adapts DJ switch-point research (Alunno & Bientinesi M-DJCUE energy/structural novelty,
Kim et al. ISMIR 2020 phrase-aligned mix analysis, Vande Veire & De Bie structural
segmentation) to a karaoke context where vocoded chants supply continuity across clean
cuts rather than relying on long beat-matched crossfades.

Core priorities:
  1. Vocal continuity: never cut mid-word or mid-lyric-line, respect lead vocal release
     tails, and condition Song A's exit on Song B's Cue-In vocal runway so singers get
     a natural breath and chant pocket rather than vocal collisions or dead air.
  2. Song malleability: expose an ordered ladder of safe Cue-Out gates (Early, Mid,
     Main, Ride) so an operator can rotate out early or let a song ride cleanly at any
     point in the set.
"""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field, asdict
import json
import math
from pathlib import Path
import re
import statistics
import struct
from typing import Any

import numpy as np
from scipy import signal

import lyric_sections
import oke_graph


RATE = 48000

STRATEGIES: dict[str, dict[str, str]] = {
    "chant_bridge": {
        "id": "chant_bridge",
        "name": "Chant-Bridged Runway",
        "short": "Chant Bridge",
        "tagline": "Vocoded chants carry the seam into a 4–8 bar instrumental/chant runway.",
        "cue_in_rule": "First 4/8-bar riff/beat downbeat with active chant and 4–8 bars before B's lead vocal.",
        "cue_out_rule": "Chorus/phrase resolutions aligned to full vocoded chant cycles so the chant bridges cleanly.",
        "default_style": "chant_carry",
    },
    "vocal_breath": {
        "id": "vocal_breath",
        "name": "Vocal-Continuity Breath",
        "short": "Vocal Breath",
        "tagline": "Conditioned on B's Cue-In so singers never collide vocal-to-vocal or wait in dead air.",
        "cue_in_rule": "Phrase downbeat 2–6 bars before B's recognizable lead entrance with clean pickup clearance.",
        "cue_out_rule": "If B enters tight on vocals (≤2 bars), waits for a 2–4 bar turnaround/rest; if B has an open runway, exits tight after A's hook resolves.",
        "default_style": "clean_cut",
    },
    "quick_hit": {
        "id": "quick_hit",
        "name": "High-Malleability Quick-Hit",
        "short": "Quick-Hit",
        "tagline": "Dense, evenly spaced safe exit gates + punchy hook-forward Cue-Ins for agile set pacing.",
        "cue_in_rule": "Punchy entry 2–4 bars before B's main hook/verse so the room locks in immediately.",
        "cue_out_rule": "Frequent safe gates (Early / Mid / Main / Ride every ~12–24 bars) minimizing max wait when hitting Skip Forward.",
        "default_style": "clean_cut",
    },
    "energy_drop": {
        "id": "energy_drop",
        "name": "DJ Switch-Point (Energy Novelty)",
        "short": "Energy Drop",
        "tagline": "Alunno-style structural energy flux: exits on breakdowns/drops, enters on beat/riff launches.",
        "cue_in_rule": "Highest positive backing + low-end novelty boundary (clean beat drop or riff launch).",
        "cue_out_rule": "Exits on structural energy dips, drum drops, or post-chorus breakdowns.",
        "default_style": "space_cut",
    },
    "phrase_snap": {
        "id": "phrase_snap",
        "name": "Peak-to-Peak Phrase Snap",
        "short": "Phrase Snap",
        "tagline": "Sharp zero-crossfade downbeat snap from A's chorus peak straight into B's signature riff.",
        "cue_in_rule": "Full-energy signature riff or hook downbeat (0–4 bar runway) on an 8-bar phrase grid.",
        "cue_out_rule": "High-energy chorus climax resolutions snapped tightly on 4/8-bar phrase downbeats.",
        "default_style": "clean_cut",
    },
    "arp_reentry": {
        "id": "arp_reentry",
        "name": "Arp Re-Entry → Arp Runway → Singers",
        "short": "Arp → Runway",
        "tagline": "Exits right when A's arp returns after a breakdown/fill and gives B's arp/synth a spacious 4–12 bar runway before introducing new lyrics.",
        "cue_in_rule": "Establishes B's arp/synth groove for 4–8 (up to 16) bars BEFORE lead lyrics enter — NEVER drops cold onto lyrics (e.g. Blue Monday b73 forbidden!).",
        "cue_out_rule": "Targets the exact barline where A's primary arp/chant comes back in after a fill (e.g. Sweet Dreams b37 after Window/Wall).",
        "default_style": "drum_fade_arp_cut",
    },
}

TRANSITION_STYLES: dict[str, dict[str, str]] = {
    "clean_cut": {
        "id": "clean_cut",
        "name": "Clean Downbeat Cut",
        "short": "Clean Cut",
        "description": "Exact barline snap (12 ms de-click). Zero muddy overlap; relies on phrase lock and vocoded chant continuity.",
    },
    "drum_fade_arp_cut": {
        "id": "drum_fade_arp_cut",
        "name": "Drum-Fade + Clean Arp Cut",
        "short": "Drum-Fade Arp",
        "description": "Gently fades outgoing drums/backing over the final bars while keeping the vocoded arp rock-steady, then makes a sharp clean cut into B.",
    },
    "next_chant_call_in": {
        "id": "next_chant_call_in",
        "name": "Call In Next Chant",
        "short": "Next Chant In",
        "description": "Calls in Song B's signature chant over Song A's final 4-bar build (without baking it into Song A's .oke), carrying cleanly into B—even naked/gated through B's opening intro.",
    },
    "carry_prev_chant": {
        "id": "carry_prev_chant",
        "name": "Carry Chant Into Intro",
        "short": "Carry Into B",
        "description": "Carries Song A's chant/crowd hook across Song B's open intro runway (with two panned singers) right up to Song B's first fill or vocal entrance (e.g. 'Right here, right now' across Sweet Dreams b2..9 up to Window/Wall b10).",
    },
    "vocal_hold": {
        "id": "vocal_hold",
        "name": "Vocal Note Hold → Next Chant",
        "short": "Vocal Hold",
        "description": "Sustains Song A's final sung vowel/word (e.g. Donny Osmond's 'MOOOOOON') across the silence pocket straight into Song B's opening vocoded chant (e.g. Daft Punk HBFS on Stronger).",
    },
    "pulsed_airhorn": {
        "id": "pulsed_airhorn",
        "name": "Aggressive Pulsed Airhorn",
        "short": "Airhorn",
        "description": "Classic aggressive dancehall/club 3-stab pulsed airhorn (BWA-BWA-BWA-BWAAAA!) firing into beat 1 of Song B—great for slamming into Bitter Sweet Beez or club drops.",
    },
    "dj_bomb": {
        "id": "dj_bomb",
        "name": "DJ Bomb Explosion",
        "short": "DJ Bomb",
        "description": "Funkmaster Flex-style DJ bomb drop right on the downbeat cut—wipes the slate cleanly across tempo/key jumps and launches Song B with maximum hype.",
    },
    "prev_beat_loop": {
        "id": "prev_beat_loop",
        "name": "Carry Prior Song Beat Loop",
        "short": "Prior Beat Loop",
        "description": "Carries a 1-bar isolated drum/beat loop from Song A (tempo-matched to Song B) across Song B's beatless intro, riding cleanly right up until Song B's own drums enter so it never conflicts.",
    },
    "chant_beat_loop": {
        "id": "chant_beat_loop",
        "name": "Carry Chant Song Beat Loop",
        "short": "Chant Beat Loop",
        "description": "Brings in a 1-bar isolated drum/beat loop from the chant source song (e.g. Beez in the Trap's 808 beat over Bitter Sweet's beatless string intro) and lets it ride right up until Song B's own drums drop in.",
    },
    "chant_carry": {
        "id": "chant_carry",
        "name": "Chant-Carry Tail Wash",
        "short": "Chant Carry",
        "description": "Backing resolves cleanly at the barline while A's vocoded chant + warm low-passed release tail (~2 beats) glides into B's bar 1.",
    },
    "space_cut": {
        "id": "space_cut",
        "name": "Space Cut (Breath Pocket)",
        "short": "Space Cut",
        "description": "A resolves with 2 beats of open air + gentle ambient tail before B slams in—ideal for big tempo or key resets.",
    },
    "short_blend": {
        "id": "short_blend",
        "name": "Short 2-Bar Beat-Match",
        "short": "2-Bar Blend",
        "description": "Tight 2-bar tempo-matched low-end swap (when BPMs are within 16%; falls back to Clean Cut otherwise) for A/B comparison.",
    },
    "next_beat_loop": {
        "id": "next_beat_loop",
        "name": "Next Song Beat Drag-In",
        "short": "Next Beat Drag",
        "description": "Drags Song B's isolated 1-bar drum loop into Song A's final 4-bar outro (ducking Song A's low-end drums so Song B's groove takes over seamlessly right before Beat 1, e.g. dragging Be a Man / Pon de Floor's beat onto Around the World's outro!).",
    },
    "chant_ramp_shout_drop": {
        "id": "chant_ramp_shout_drop",
        "name": "Soulja Boy Speedup Loop → Shout Drop",
        "short": "Speedup → Shout",
        "description": "Runs the shared Soulja Boy chant across the seam into a slow All Of The Lights horn-riff intro loop that smoothly accelerates over 4 measures (16 beats) from 77 → 142 BPM, then mutes the chant for a punchy real/loud opening 'ALL OF THE LIGHTS!' shout right before the full-speed drop continues.",
    },
    "work_it_hihat_surprise": {
        "id": "work_it_hihat_surprise",
        "name": "Silence Break → 'Work It' Hi-Hat → Immediate Vocoder into Kanye",
        "short": "Work It Surprise",
        "description": "Clean silence break after All Of The Lights' piano fade, then 6 dry warmup bars (M1–M6) establishing the chant (with optional split-mic full main-loop warmup) so the VERY FIRST robot-coded 'Work it / Make it / Do it / Makes us' IS Stronger b8, continuing UNMUTED through b9 ('Harder, better, faster, stronger') straight into Kanye b10 (zero extra cycle!).",
    },
    "kylie_forever_rio_bridge": {
        "id": "kylie_forever_rio_bridge",
        "name": "Kylie 'And Ever' Loop → Rio Funk + Visuals",
        "short": "Forever → Rio",
        "description": "Exits Blue Monday's Kylie classic mashup on 'forever and ever and ever and ever', looping 'and ever' across 4 exact 4/4 measures as Technologic swaps to ATC Rio Funk arps (M1–2) and the beat switches to the Carrot Green & Trepanado Rio Funk beat + Rio visuals (theme = rio, M3–4), dropping cleanly into ATC's 4-measure Rio Funk intro (b1..4 → 'The kisses' b5 → 'La la la' b14)!",
    },
    "spacious_silence": {
        "id": "spacious_silence",
        "name": "Spacious Fade & Silence Breath",
        "short": "Spacious Silence",
        "description": "Generous spacious transition: lets Song A quiet down smoothly and holds 3.0s of open silence before Song B begins (ideal before We Found Love's meow chant build, between Always Forever quieting down and Cloud Atlas, and before the black closing thank-you card).",
    },
    "booty_dry_to_vocoded": {
        "id": "booty_dry_to_vocoded",
        "name": "Spacious Breath → 4-Bar Unvocoded Booty → Vocoded Always Forever",
        "short": "Dry Booty → Vocode",
        "description": "Spacious 2.0s breath pocket after Global Deejays, then 4 exact 4/4 measures (103.8 BPM) of 100% UNVOCODED dry 'booty booty booty' chant before vocoding it and starting Always Forever on Beat 1!",
    },
}


# ---------------------------------------------------------------------------
# Fast WAV reading & per-bar DSP feature extraction
# ---------------------------------------------------------------------------

def allow_dry_chant_reversion(chant_already_vocoded: bool) -> bool:
    """Chant Progression Monotonicity Rule (2027-01-01):
    Once a borrowed chant (e.g., Nicki's Beez in the Trap) has graduated from its
    original dry vocal to a vocoded/robot chant across tracks, NEVER revert it back
    to the dry/unroboted original vocal in a later transition.
    """
    return not chant_already_vocoded


def allow_pitched_robot_carry(source_key: str, target_key: str) -> bool:
    """Harmonic Key-Clash Carry Ban (2027-01-02):
    NEVER carry pitched vocoded robots/chants from a source song into a target song
    in a clashing key (e.g., Doin' It Right's Gb major robots over Bitter Sweet
    Symphony's E Mixolydian / A major strings). Cut source pitched robots at the
    seam and switch to the target song's own harmonic carrier.
    """
    def _norm(k: str) -> str:
        s = (k or "").strip().lower().replace("♭", "b").replace("♯", "#")
        aliases = {
            "f# major": "gb major", "eb minor": "gb major", "d# minor": "gb major",
            "e mixolydian": "a major", "f# minor": "a major",
            "g minor": "bb major", "a minor": "c major", "e minor": "g major",
            "b minor": "d major", "c minor": "eb major", "d minor": "f major",
            "c# minor": "e major", "bb minor": "db major",
        }
        return aliases.get(s, s)
    sk, tk = _norm(source_key), _norm(target_key)
    return bool(sk and tk and sk == tk)


def min_pitch_cue_runway_bars(target_node_id: str) -> int:
    """Pitch-Reference / Key-Cue Entry Rule (2027-01-01):
    Singers ALWAYS need a harmonic/melodic key reference (>= 2 bars of intro or
    sustained tonic pitch cue) before lead vocals enter — never drop cold onto lyrics.
    """
    if target_node_id in ("die_hard", "cloud_atlas", "last_song_card"):
        return 0
    return 2


def read_wav_mono(path: Path) -> tuple[np.ndarray, int]:
    """Read float32 or PCM16 WAV into mono float32 array."""
    raw = path.read_bytes()
    if len(raw) < 44 or raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError(f"Unsupported WAV header: {path}")
    pos = 12
    fmt_tag = channels = rate = bits = 0
    data_bytes = b""
    while pos + 8 <= len(raw):
        chunk_id = raw[pos:pos + 4]
        chunk_size = struct.unpack_from("<I", raw, pos + 4)[0]
        pos += 8
        chunk = raw[pos:pos + chunk_size]
        pos += chunk_size + (chunk_size & 1)
        if chunk_id == b"fmt ":
            fmt_tag, channels, rate, _, _, bits = struct.unpack_from("<HHIIHH", chunk, 0)
        elif chunk_id == b"data":
            data_bytes = chunk
            break
    if fmt_tag == 3 and bits == 32:
        arr = np.frombuffer(data_bytes, dtype="<f4")
    elif fmt_tag == 1 and bits == 16:
        arr = np.frombuffer(data_bytes, dtype="<i2").astype(np.float32) / 32768.0
    elif fmt_tag == 1 and bits == 32:
        arr = np.frombuffer(data_bytes, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"Unsupported WAV fmt={fmt_tag} bits={bits}: {path}")
    if channels > 1:
        frames = len(arr) // channels
        arr = arr[:frames * channels].reshape(frames, channels).mean(axis=1)
    return np.ascontiguousarray(arr, dtype=np.float32), rate


def _rms_db(x: np.ndarray) -> float:
    if x.size == 0:
        return -90.0
    val = float(np.sqrt(np.mean(np.square(x.astype(np.float64)))))
    return 20.0 * math.log10(max(val, 1e-5))


def _norm_series(dbs: list[float], floor_db: float = -48.0) -> list[float]:
    active = [v for v in dbs if v > floor_db]
    if not active:
        return [0.0] * len(dbs)
    hi = float(np.percentile(active, 92))
    lo = max(floor_db, hi - 26.0)
    span = max(6.0, hi - lo)
    return [round(max(0.0, min(1.0, (v - lo) / span)), 3) for v in dbs]


def parse_chant_period(oke_text: str | None) -> int:
    """Extract primary vocoded chant bar period (2 or 4 bars) from .oke text."""
    if not oke_text:
        return 4
    periods: list[int] = []
    for m in re.finditer(r"\b(?:every|fills)\s+(\d+)\s+bars?\b", oke_text, re.IGNORECASE):
        n = int(m.group(1))
        if n in (1, 2, 4, 8):
            periods.append(n)
    if not periods:
        return 4
    # Most common 2 or 4 bar period; prefer 4 if present alongside 2 since 4 is a multiple of 2
    if 4 in periods:
        return 4
    return max(periods)


def parse_mic_chant_spans(
    oke_text: str | None,
    fallback_chants: list[str] | None = None,
) -> tuple[dict[str, str], dict[str, list[tuple[int, int, str]]]]:
    """Parse per-mic default chant slug AND optional `during = bars A..B` spans from .oke text.

    Returns (default_mic_chants, spans_by_mic) where spans_by_mic[mic] is a list of
    (start_bar, end_bar, slug) tuples for time-bounded mic blocks (e.g. Blue Monday
    switching C+D from `get-low` in bars 55..144 to `technologic` in bars 145..245).
    """
    result: dict[str, str] = {}
    spans: dict[str, list[tuple[int, int, str]]] = {"B": [], "C": [], "D": []}
    if not oke_text:
        if fallback_chants:
            result["B"] = fallback_chants[0]
        return result, spans

    # 1. Parse `list Name` blocks (first non-comment entry is the default selection!)
    lists: dict[str, str] = {}
    cur_list: str | None = None
    for raw_line in oke_text.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("//"):
            continue
        m_list = re.match(r"^list\s+(\w+)\b", stripped)
        if m_list:
            cur_list = m_list.group(1)
            continue
        if cur_list is not None:
            if not raw_line.startswith((" ", "\t")):
                cur_list = None
            else:
                if cur_list not in lists:
                    stripped_no_q = re.sub(r'"[^"]*"', '""', stripped)
                    m_in = re.search(r"\bin\s+([^\s]+)", stripped_no_q)
                    if m_in:
                        lists[cur_list] = oke_graph.normalize_chant_name(m_in.group(1))
                    else:
                        m_q = re.search(r'"([^"]+)"', stripped)
                        if m_q:
                            lists[cur_list] = oke_graph.normalize_chant_name(m_q.group(1))

    # 2. Parse `? Var = ListName` bindings
    vars_map: dict[str, str] = {}
    for raw_line in oke_text.splitlines():
        m_var = re.match(r"^\?\s*(\w+)\s*=\s*(\w+)\b", raw_line.strip())
        if m_var and m_var.group(2) in lists:
            vars_map[m_var.group(1)] = lists[m_var.group(2)]

    # 3. Parse top-level mic blocks + their indented `during = bars A..B` lines
    active_mics: list[str] = []
    active_slug = ""
    active_had_during = False

    def flush_block() -> None:
        if active_mics and active_slug and not active_had_during:
            for m in active_mics:
                result.setdefault(m, active_slug)

    for raw_line in oke_text.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("//"):
            continue
        if raw_line.startswith((" ", "\t")):
            if active_mics and active_slug:
                m_ch = re.match(r'^chant\s*=\s*"([^"]+)"', stripped, re.IGNORECASE)
                if m_ch:
                    new_slug = oke_graph.normalize_chant_name(m_ch.group(1))
                    if new_slug:
                        old_slug = active_slug
                        active_slug = new_slug
                        for m in active_mics:
                            if spans[m]:
                                spans[m] = [
                                    (a_b, b_b, new_slug if s_b == old_slug else s_b)
                                    for (a_b, b_b, s_b) in spans[m]
                                ]
                            if result.get(m) == old_slug:
                                result[m] = new_slug
                m_dur = re.match(r"^during\s*=\s*bars?\s+(\d+)\s*\.\.\s*(\d+)", stripped, re.IGNORECASE)
                if m_dur:
                    a_bar, b_bar = int(m_dur.group(1)), int(m_dur.group(2))
                    for m in active_mics:
                        spans[m].append((a_bar, b_bar, active_slug))
                        result.setdefault(m, active_slug)
                    active_had_during = True
            continue

        flush_block()
        active_mics = []
        active_slug = ""
        active_had_during = False

        m_mic = re.match(r"^([BCD](?:\s*\+\s*[BCD])*)\s+(?:loops?|sings?)\s+(.+)$", stripped)
        if not m_mic:
            continue
        mics = [c.strip() for c in m_mic.group(1).split("+")]
        body = m_mic.group(2).strip()
        slug = ""
        m_ref = re.match(r"^\$(\w+)\b", body)
        # Strip quoted lyric spans before searching for `in <song-slug>` so lyrics like "in the trap" never match!
        body_no_quotes = re.sub(r'"[^"]*"', '""', body)
        if m_ref and m_ref.group(1) in vars_map:
            slug = vars_map[m_ref.group(1)]
        elif m_in := re.search(r"\bin\s+([^\s]+)", body_no_quotes):
            slug = oke_graph.normalize_chant_name(m_in.group(1))
        else:
            low = body.lower()
            if "get-low" in low or "window" in low:
                slug = "get-low"
            elif "booty" in low:
                slug = "booty"
            elif "meow" in low:
                slug = "meow"
            elif "beez" in low or "doinitright" in low:
                slug = "beez"
            elif "stronger" in low and "robot" in low:
                slug = "hbfs"
            elif "allofthelights" in low and "robot" in low:
                slug = "crank-that"
            elif "two-weeks" in low:
                slug = "two-weeks"
            elif fallback_chants:
                slug = fallback_chants[0]
        if slug:
            active_mics = mics
            active_slug = slug

    flush_block()
    if "B" not in result and fallback_chants:
        result["B"] = fallback_chants[0]
    return result, spans


def parse_dry_lead_mics(oke_text: str | None) -> set[str]:
    """Return chant-slot mics ('B', 'C', 'D') that actually sing dry/lead rap vocals
    rather than vocoded chants (e.g. `D sings DoinItRightXBeezInTheTrap.nicki + two-chainz`
    with `autotune = off` and no `loops`/vocoder/robot carrier).
    """
    dry: set[str] = set()
    if not oke_text:
        return dry
    cur_mics: list[str] = []
    cur_is_sings = False
    cur_header_low = ""
    cur_body_low: list[str] = []

    def flush() -> None:
        if not cur_mics or not cur_is_sings:
            return
        joined = cur_header_low + " " + " ".join(cur_body_low)
        is_vocoded = any(tok in joined for tok in ("robot", "tal", "vocoder", "chant", "carrier", "booty", "get-low", "meow", "hbfs"))
        if not is_vocoded and ("autotune = off" in joined or ".nicki" in cur_header_low or ".lead" in cur_header_low or ".kanye" in cur_header_low or ".shouts" in cur_header_low or ".choir" in cur_header_low):
            for m in cur_mics:
                if m in ("B", "C", "D"):
                    dry.add(m)

    for raw_line in oke_text.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("//"):
            continue
        if not raw_line.startswith((" ", "\t")):
            flush()
            cur_mics = []
            cur_is_sings = False
            cur_header_low = ""
            cur_body_low = []
            m_mic = re.match(r"^([BCD](?:\s*\+\s*[BCD])*)\s+(sings?)\s+(.+)$", stripped)
            if m_mic:
                cur_mics = [c.strip() for c in m_mic.group(1).split("+")]
                cur_is_sings = True
                cur_header_low = m_mic.group(3).lower()
        elif cur_is_sings:
            cur_body_low.append(stripped.lower())
    flush()
    return dry


def parse_mic_chants(oke_text: str | None, fallback_chants: list[str] | None = None) -> dict[str, str]:
    """Map each chant mic ('B', 'C', 'D') to its default audible chant slug from .oke text."""
    return parse_mic_chant_spans(oke_text, fallback_chants)[0]


@dataclass
class BarFeature:
    bar: int                     # 1-indexed bar number
    wav_start: float             # seconds in bounced full WAV
    wav_end: float               # seconds in bounced full WAV
    rec_start: float             # seconds in source recording
    rec_end: float               # seconds in source recording
    backing_db: float
    backing_norm: float
    low_norm: float              # 20..160 Hz kick/sub-bass energy (0..1)
    perc_norm: float             # onset/transient flux in backing (0..1)
    lead_db: float
    lead_norm: float
    lead_tail_db: float          # last 250 ms of bar on lead mic
    lead_head_db: float          # first 250 ms of bar on lead mic
    chant_db: float
    chant_norm: float
    chant_tail_db: float
    primary_chant_norm: float    # Mic B (featured synth/riff chant) energy (0..1)
    secondary_chant_norm: float  # Mics C+D (fill/harmony chant) energy (0..1)
    active_chants: list[str]     # Exact chant slugs audible in this bar
    lead_active: bool
    chant_active: bool
    mid_word_cut: bool           # True if a lyric word crosses rec_end
    mid_line_cut: bool           # True if a lyric line continues tightly into next bar
    vocal_clear_sec: float       # silence before bar end on lead (seconds)
    section_kind: str            # intro | verse | pre-chorus | chorus | bridge | instrumental | outro
    section_label: str           # e.g. "Chorus 1", "Verse 2", "Intro"
    section_starts: bool         # True if a new section starts at this bar
    section_ends: bool           # True if a section ends at this bar
    lyric_snippet: str           # concise sung words in this bar
    phrase_aligned_4: bool       # aligned to 4-bar hypermeter phrase
    phrase_aligned_8: bool       # aligned to 8-bar hypermeter phrase
    chant_cycle_end: bool        # bar ends on a clean vocoded chant cycle
    novelty_in: float            # positive structural energy jump entering this bar (-1..1)
    novelty_out: float           # structural energy drop/resolution exiting this bar (-1..1)
    head_full_db: float = -18.0  # RMS dB of first 0.40s of bar across full mix (catches dead leading silence)
    head_chant_db: float = -24.0 # RMS dB of first 0.40s of bar across vocoded chants B+C+D
    tail_full_db: float = -18.0  # RMS dB of last 0.40s of bar across full mix (catches fade-to-silence endings)
    pickup_cut_sec: float = 0.0  # wav timestamp where a 1-word pickup for bar+1 starts (0.0 = none; muted on cut!)
    pickup_word: str = ""        # exact 1-word pickup owned by bar+1 (displayed on preceding bar if entering bar+1)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TrackAnalysis:
    node_id: str
    title: str
    recording_id: str
    bpm: float
    key: str
    camelot: str
    duration: float
    chants: list[str]
    chant_period: int
    phrase_phase: int            # 0..3 bar index offset of 4-bar hypermeter
    bars: list[BarFeature]
    sections: list[dict[str, Any]]
    notes: str = ""
    mic_chants: dict[str, str] = field(default_factory=dict)
    harmonic_loop_lock: bool = False  # True when backing has a strong 2/4-bar repeating chord loop (e.g. Bitter Sweet)

    def bar_index(self, bar_num: int) -> int:
        for i, b in enumerate(self.bars):
            if b.bar == bar_num:
                return i
        return max(0, min(len(self.bars) - 1, bar_num - 1))

    def bar_by_num(self, bar_num: int) -> BarFeature | None:
        for b in self.bars:
            if b.bar == bar_num:
                return b
        return None


@dataclass
class CueCandidate:
    kind: str                    # "in" | "out"
    slot: str                    # "primary" | "alt" | "early" | "mid" | "main" | "ride"
    bar: int                     # 1-indexed: for "in", start bar; for "out", bar AT WHOSE END we exit (next bar downbeat)
    time_sec: float              # exact wav timestamp of the cut/entry point
    score: float                 # 0..100 overall strategy score
    vocal_continuity: float      # 0..100 vocal continuity rating
    chant_bridge: bool           # True if vocoded chant actively cushions this point
    section_label: str
    lyric_context: str
    runway_bars: int = 0         # for Cue-In: bars until B's first lead vocal
    breath_bars: float = 0.0     # for Cue-Out: total non-lead bars across seam into B's Cue-In
    active_chants: list[str] = field(default_factory=list)
    reason: str = ""
    backing_fade_bars: int = 0   # for Cue-Out: bars before exit to fade backing while keeping arp 100%

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PairCuePlan:
    strategy_id: str
    source_id: str
    target_id: str
    cue_in: CueCandidate
    cue_in_alts: list[CueCandidate]
    cue_outs: list[CueCandidate]       # ordered ascending by bar: Early -> Mid -> Main -> Ride
    default_out_slot: str              # e.g. "main" or "early"
    recommended_style: str             # clean_cut | chant_carry | space_cut | short_blend
    bpm_ratio: float | None
    bpm_pct: float | None
    tempo_relation: str
    camelot_steps: int | None
    key_relation: str
    shared_chants: list[str]
    vocal_continuity_score: float      # 0..100 for default out -> cue_in
    malleability_score: float          # 0..100 for source song under this strategy
    max_wait_bars: int                 # worst-case bars to wait for a safe exit after Skip Forward
    chant_switches: list[dict[str, Any]] = field(default_factory=list)  # Dedicated arp/chant in/out swap moments
    silence_out: CueCandidate | None = None  # Optional non-default "ride until silence" exit (e.g. Two Weeks)
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d


# ---------------------------------------------------------------------------
# Library lyrics & structural region loading
# ---------------------------------------------------------------------------

def _load_library_lyrics_and_sections(
    recording_id: str,
    bpm: float,
    total_rec_sec: float,
    library_root: Path = oke_graph.DEFAULT_LIBRARY,
) -> tuple[list[tuple[list[str], list[list[float]]]], list[dict[str, Any]], str]:
    """Load word-level lyric rows (in seconds), labeled regions, and musical key from library."""
    rows_sec: list[tuple[list[str], list[list[float]]]] = []
    regions: list[dict[str, Any]] = []
    key_str = ""
    if not recording_id or not library_root.is_dir():
        return rows_sec, regions, key_str

    try:
        import library_songs
        sf = library_songs.SongFolders(library_root)
        folder = sf.folder(recording_id)
    except Exception:
        return rows_sec, regions, key_str

    analysis_path = folder / "analysis.json"
    score_path = folder / "score.json"
    song_path = folder / "song.json"

    ad: dict[str, Any] = {}
    if analysis_path.is_file():
        try:
            ad = json.loads(analysis_path.read_text(encoding="utf-8"))
        except Exception:
            ad = {}
    if ad.get("key") and oke_graph.parse_musical_key(str(ad["key"])):
        key_str = str(ad["key"])

    sc: dict[str, Any] = {}
    if score_path.is_file():
        try:
            sc = json.loads(score_path.read_text(encoding="utf-8"))
        except Exception:
            sc = {}
    if not key_str and sc:
        dkeys = sc.get("detectedKeys") or []
        if dkeys and isinstance(dkeys[0], dict) and dkeys[0].get("key"):
            cand_k = str(dkeys[0]["key"])
            if oke_graph.parse_musical_key(cand_k):
                key_str = cand_k
    if not key_str and song_path.is_file():
        try:
            sd = json.loads(song_path.read_text(encoding="utf-8"))
            if sd.get("key") and oke_graph.parse_musical_key(str(sd["key"])):
                key_str = str(sd["key"])
        except Exception:
            pass

    # Prefer clean human-aligned karaoke lyrics in `editions/<recording_id>.json` when present
    # (fixes raw Whisper hallucinations & 5-second stretched word timestamps, e.g. Two Weeks "high"!).
    raw_rows = []
    ed_dir = folder / "editions"
    if ed_dir.is_dir():
        ed_cand = ed_dir / f"{recording_id}.json"
        if not ed_cand.is_file():
            ed_files = sorted(ed_dir.glob("*.json"))
            ed_cand = ed_files[0] if ed_files else ed_cand
        if ed_cand.is_file():
            try:
                ed_data = json.loads(ed_cand.read_text(encoding="utf-8"))
                if ed_data.get("rows"):
                    raw_rows = ed_data["rows"]
            except Exception:
                pass
    if not raw_rows:
        raw_rows = ad.get("rows") or []
    # Normalize rows: [(words, [[start_ms, end_ms], ...]), ...] -> seconds
    rows_ms: list[tuple[list[str], list[list[float]]]] = []
    for row in raw_rows:
        if not isinstance(row, (list, tuple)) or len(row) != 2:
            continue
        words, spans = row
        if not words or not spans or len(words) != len(spans):
            continue
        clean_w: list[str] = []
        clean_s_ms: list[list[float]] = []
        clean_s_sec: list[list[float]] = []
        for w, sp in zip(words, spans):
            if not isinstance(sp, (list, tuple)) or len(sp) < 2:
                continue
            a, b = float(sp[0]), float(sp[1])
            if b <= a:
                b = a + 50.0
            clean_w.append(str(w))
            clean_s_ms.append([a, b])
            clean_s_sec.append([a / 1000.0, b / 1000.0])
        if clean_w:
            rows_ms.append((clean_w, clean_s_ms))
            rows_sec.append((clean_w, clean_s_sec))

    # Score-based songs (e.g. Sweet Dreams, Bitter Sweet Symphony) store lyrics in `leadWords`
    if not rows_sec and sc.get("leadWords"):
        by_line: dict[int, tuple[list[str], list[list[float]]]] = {}
        for item in sc["leadWords"]:
            if not isinstance(item, dict) or not item.get("text"):
                continue
            ln = int(item.get("line", 0))
            a = float(item.get("start", 0.0))
            b = float(item.get("end", a + 0.08))
            if b <= a:
                b = a + 0.05
            entry = by_line.setdefault(ln, ([], []))
            entry[0].append(str(item["text"]))
            entry[1].append([a, b])
        for ln in sorted(by_line):
            ws, sps = by_line[ln]
            rows_sec.append((ws, sps))
            rows_ms.append((ws, [[a * 1000.0, b * 1000.0] for a, b in sps]))

    # Extract explicit or inferred structural regions
    raw_regions = (ad.get("extraction") or {}).get("regions") or ad.get("lyricRegions") or []
    bar_ms = 240000.0 / max(40.0, bpm or 120.0)
    if not raw_regions and sc.get("sections"):
        for sec in sc["sections"]:
            if not isinstance(sec, dict):
                continue
            lbl = str(sec.get("label") or "Section").strip()
            low = lbl.lower()
            kind = "verse"
            for cand_k in ("pre-chorus", "chorus", "bridge", "intro", "outro", "instrumental", "refrain", "verse"):
                if cand_k in low:
                    kind = cand_k
                    break
            regions.append({
                "kind": kind,
                "label": lbl,
                "start": float(sec.get("start", 0.0)),
                "end": float(sec.get("end", 0.0)),
            })
    elif not raw_regions and rows_ms:
        try:
            raw_regions = lyric_sections.inferred_regions(rows_ms, bar_ms, recording_id)
        except Exception:
            raw_regions = []

    if raw_regions and not regions:
        for r in lyric_sections.labeled_regions(raw_regions):
            regions.append({
                "kind": str(r.get("kind", "verse")).lower(),
                "label": str(r.get("label", r.get("kind", "Section"))).strip(),
                "start": float(r.get("startMs", 0.0)) / 1000.0,
                "end": float(r.get("endMs", 0.0)) / 1000.0,
            })
    regions.sort(key=lambda r: r["start"])
    return rows_sec, regions, key_str


# Tracks whose Demucs vocal stem contains a prominent non-lyric instrument (e.g. Blue Monday's
# Emulator II synth choir) that should be cleanly gated out everywhere outside actual sung lyrics.
LYRIC_GATE_LEAD_TRACKS: set[str] = {"blue_monday"}


def lyric_gate_audio(
    audio: np.ndarray,
    sr: int,
    bar_times: list[dict[str, Any]],
    rows_sec: list[tuple[list[str], list[list[float]]]],
    *,
    pre_pad_sec: float = 0.14,
    post_pad_sec: float = 0.42,
    merge_gap_sec: float = 1.4,
    fade_in_sec: float = 0.10,
    fade_out_sec: float = 0.32,
) -> np.ndarray:
    """Gate a mono or stereo lead-vocal stem to ONLY actual sung lyric phrases.

    Uses piecewise-linear recording->wav mapping from `bar_times` and smooth raised-cosine
    fades so non-lyric instrument bleed (like Blue Monday's synth choir) is completely removed
    while real vocals and natural phrase tails remain untouched.
    """
    if audio.size == 0 or not rows_sec or len(bar_times) < 2:
        return audio

    rec_pts = np.array([float(bt["recording"]) for bt in bar_times], dtype=np.float64)
    wav_pts = np.array([float(bt["wav"]) for bt in bar_times], dtype=np.float64)

    def rec_to_wav(t_rec: float) -> float:
        if t_rec <= rec_pts[0]:
            return float(wav_pts[0] + (t_rec - rec_pts[0]))
        if t_rec >= rec_pts[-1]:
            return float(wav_pts[-1] + (t_rec - rec_pts[-1]))
        return float(np.interp(t_rec, rec_pts, wav_pts))

    raw_spans: list[tuple[float, float]] = []
    for _, spans in rows_sec:
        if not spans:
            continue
        w0 = max(0.0, rec_to_wav(spans[0][0]) - pre_pad_sec)
        w1 = rec_to_wav(spans[-1][1]) + post_pad_sec
        if w1 > w0:
            raw_spans.append((w0, w1))
    if not raw_spans:
        return audio

    raw_spans.sort()
    merged: list[list[float]] = [[raw_spans[0][0], raw_spans[0][1]]]
    for a, b in raw_spans[1:]:
        if a <= merged[-1][1] + merge_gap_sec:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])

    n_frames = audio.shape[0]
    mask = np.zeros(n_frames, dtype=np.float32)
    fi = max(1, int(round(fade_in_sec * sr)))
    fo = max(1, int(round(fade_out_sec * sr)))
    for w0, w1 in merged:
        i0 = max(0, min(n_frames, int(round(w0 * sr))))
        i1 = max(i0, min(n_frames, int(round(w1 * sr))))
        if i1 <= i0:
            continue
        mask[i0:i1] = 1.0
        # Smooth raised-cosine attack right before i0..i0+fi
        a0 = max(0, i0 - fi // 2)
        a1 = min(i1, a0 + fi)
        if a1 > a0:
            u = np.linspace(0.0, 1.0, a1 - a0, dtype=np.float32)
            ramp = 0.5 * (1.0 - np.cos(u * math.pi))
            mask[a0:a1] = np.maximum(mask[a0:a1], ramp)
            if a0 < i0:
                mask[a0:i0] = ramp[:i0 - a0]
            mask[i0:a1] = np.minimum(mask[i0:a1], ramp[i0 - a0:])
        # Smooth raised-cosine release across i1-fo..i1
        r0 = max(i0, i1 - fo)
        if i1 > r0:
            u = np.linspace(0.0, 1.0, i1 - r0, dtype=np.float32)
            ramp = 0.5 * (1.0 + np.cos(u * math.pi))
            mask[r0:i1] = np.minimum(mask[r0:i1], ramp)

    if audio.ndim == 2:
        return (audio * mask[:, None]).astype(np.float32)
    return (audio * mask).astype(np.float32)


# ---------------------------------------------------------------------------
# Per-bar feature analyzer from bounced desk stems + library metadata
# ---------------------------------------------------------------------------

def analyze_bounced_track(
    node_id: str,
    title: str,
    bounce_dir: Path,
    *,
    oke_text: str | None = None,
    chants: list[str] | None = None,
    key_hint: str = "",
    notes: str = "",
    library_root: Path = oke_graph.DEFAULT_LIBRARY,
    gate_non_lyric_lead: bool | None = None,
) -> TrackAnalysis:
    """Extract per-bar vocal, chant, backing, novelty, and section features from a desk bounce."""
    bj = json.loads((bounce_dir / "bounce.json").read_text(encoding="utf-8"))
    recording_id = str(bj.get("song", ""))
    bpm = float(bj.get("bpm") or 120.0)
    total_wav_sec = float(bj.get("seconds") or 0.0)
    bar_times = bj.get("barTimes") or []
    if len(bar_times) < 2:
        raise ValueError(f"{node_id}: bounce.json has fewer than 2 barTimes")

    backing, sr = read_wav_mono(bounce_dir / "backing.wav")
    lead = np.zeros_like(backing)
    if (bounce_dir / "mic-A.wav").is_file():
        lead, _ = read_wav_mono(bounce_dir / "mic-A.wav")

    # Separate per-mic chant stems (B = featured primary chant, C/D = secondary/fill chants)
    # Route dry rap/lead mics (e.g. D singing Nicki/2 Chainz in Doin' It Right) into `lead`, NOT `chant`!
    dry_lead_mics = parse_dry_lead_mics(oke_text)
    mic_stems: dict[str, np.ndarray] = {}
    chant = np.zeros_like(backing)
    primary_chant = np.zeros_like(backing)
    secondary_chant = np.zeros_like(backing)
    for m in ("B", "C", "D"):
        p = bounce_dir / f"mic-{m}.wav"
        if p.is_file():
            arr, _ = read_wav_mono(p)
            n = min(len(chant), len(arr))
            if m in dry_lead_mics:
                lead[:n] += arr[:n]
                continue
            mic_stems[m] = arr
            chant[:n] += arr[:n]
            if m == "B":
                primary_chant[:n] += arr[:n]
            else:
                secondary_chant[:n] += arr[:n]
    mic_chants, mic_chant_spans = parse_mic_chant_spans(oke_text, chants)
    for m in dry_lead_mics:
        mic_chants.pop(m, None)
        mic_chant_spans.pop(m, None)

    # Low-end (kick/sub 20..160 Hz) & percussive onset envelope from backing
    nyq = 0.5 * sr
    sos_low = signal.butter(4, min(0.45, 160.0 / nyq), btype="lowpass", output="sos")
    backing_low = signal.sosfilt(sos_low, backing.astype(np.float64)).astype(np.float32)

    # Fast percussive transient flux via short-frame envelope positive differences (10 ms hop)
    hop = max(1, int(0.010 * sr))
    n_frames = len(backing) // hop
    if n_frames > 2:
        env = np.sqrt(np.mean(backing[:n_frames * hop].reshape(n_frames, hop) ** 2, axis=1))
        flux = np.maximum(0.0, np.diff(env, prepend=env[0]))
    else:
        flux = np.zeros(1, dtype=np.float32)

    total_rec_sec = float((bj.get("recording") or [0.0, total_wav_sec])[-1])
    rows_sec, raw_regions, lib_key = _load_library_lyrics_and_sections(
        recording_id, bpm, total_rec_sec, library_root=library_root
    )
    key = key_hint or lib_key or ""
    cam = oke_graph.camelot_code(key) if key else "?"

    # Strip non-lyric choir/instrument bleed from mic-A on tracks like Blue Monday
    should_gate_lead = (node_id in LYRIC_GATE_LEAD_TRACKS) if gate_non_lyric_lead is None else bool(gate_non_lyric_lead)
    if should_gate_lead and rows_sec:
        lead_raw = lead
        lead = lyric_gate_audio(lead_raw, sr, bar_times, rows_sec)
        k_sec = bj.get("kylie_section")
        if isinstance(k_sec, list) and len(k_sec) == 2:
            b_k0 = next((b for b in bar_times if int(b["bar"]) == int(k_sec[0])), None)
            if b_k0 is not None:
                k_idx = max(0, min(len(lead), int(round(float(b_k0["wav"]) * sr))))
                lead[k_idx:] = lead_raw[k_idx:]

    # Combined full-mix mono envelope for bar-head silence checks
    full_mix_est = backing + lead + chant

    # Build bar intervals
    n_bars = len(bar_times)
    bar_bounds: list[tuple[int, float, float, float, float]] = []
    nom_bar = 240.0 / max(40.0, bpm)
    for i, bt in enumerate(bar_times):
        bnum = int(bt["bar"])
        w0 = float(bt["wav"])
        r0 = float(bt["recording"])
        if i + 1 < n_bars:
            w1 = float(bar_times[i + 1]["wav"])
            r1 = float(bar_times[i + 1]["recording"])
        else:
            w1 = min(total_wav_sec, w0 + nom_bar)
            r1 = min(total_rec_sec, r0 + nom_bar)
        if w1 <= w0 + 0.05:
            w1 = min(total_wav_sec, w0 + nom_bar)
        if r1 <= r0 + 0.05:
            r1 = r0 + (w1 - w0)
        bar_bounds.append((bnum, w0, w1, r0, r1))

    # Measure per-bar raw energies
    backing_dbs: list[float] = []
    low_dbs: list[float] = []
    perc_vals: list[float] = []
    lead_dbs: list[float] = []
    lead_tail_dbs: list[float] = []
    lead_head_dbs: list[float] = []
    chant_dbs: list[float] = []
    chant_tail_dbs: list[float] = []
    prim_chant_dbs: list[float] = []
    sec_chant_dbs: list[float] = []
    head_full_dbs: list[float] = []
    head_chant_dbs: list[float] = []
    tail_full_dbs: list[float] = []
    per_mic_dbs: dict[str, list[float]] = {m: [] for m in ("B", "C", "D")}

    tail_samples = int(0.25 * sr)
    head_check_samples = int(0.40 * sr)
    for _, w0, w1, _, _ in bar_bounds:
        i0 = max(0, min(len(backing), int(round(w0 * sr))))
        i1 = max(i0 + 1, min(len(backing), int(round(w1 * sr))))
        backing_dbs.append(_rms_db(backing[i0:i1]))
        low_dbs.append(_rms_db(backing_low[i0:i1]))
        lead_dbs.append(_rms_db(lead[i0:i1]))
        t_start = max(i0, i1 - tail_samples)
        tc_start = max(i0, i1 - head_check_samples)
        h_end = min(i1, i0 + tail_samples)
        hc_end = min(i1, i0 + head_check_samples)
        lead_tail_dbs.append(_rms_db(lead[t_start:i1]))
        lead_head_dbs.append(_rms_db(lead[i0:h_end]))
        chant_dbs.append(_rms_db(chant[i0:i1]))
        chant_tail_dbs.append(_rms_db(chant[t_start:i1]))
        prim_chant_dbs.append(_rms_db(primary_chant[i0:i1]))
        sec_chant_dbs.append(_rms_db(secondary_chant[i0:i1]))
        head_full_dbs.append(_rms_db(full_mix_est[i0:hc_end]))
        head_chant_dbs.append(_rms_db(chant[i0:hc_end]))
        tail_full_dbs.append(_rms_db(full_mix_est[tc_start:i1]))
        for m in ("B", "C", "D"):
            arr = mic_stems.get(m)
            per_mic_dbs[m].append(_rms_db(arr[i0:i1]) if arr is not None else -90.0)

        f0 = max(0, min(len(flux) - 1, int(round(w0 * sr / hop))))
        f1 = max(f0 + 1, min(len(flux), int(round(w1 * sr / hop))))
        perc_vals.append(float(np.mean(flux[f0:f1])))

    backing_norms = _norm_series(backing_dbs, floor_db=-48.0)
    low_norms = _norm_series(low_dbs, floor_db=-50.0)
    lead_norms = _norm_series(lead_dbs, floor_db=-44.0)
    chant_norms = _norm_series(chant_dbs, floor_db=-44.0)
    prim_chant_norms = _norm_series(prim_chant_dbs, floor_db=-44.0)
    sec_chant_norms = _norm_series(sec_chant_dbs, floor_db=-44.0)
    per_mic_norms = {m: _norm_series(per_mic_dbs[m], floor_db=-44.0) for m in ("B", "C", "D")}

    perc_hi = float(np.percentile(perc_vals, 92)) if perc_vals else 1.0
    perc_norms = [round(min(1.0, v / max(1e-6, perc_hi)), 3) for v in perc_vals]

    # Flatten words & lines for fast lookup
    all_words: list[tuple[str, float, float, int, bool]] = []
    line_bounds: list[tuple[float, float]] = []
    for li, (words, spans) in enumerate(rows_sec):
        line_bounds.append((spans[0][0], spans[-1][1]))
        for wi, (w, (sa, sb)) in enumerate(zip(words, spans)):
            all_words.append((w, sa, sb, li, wi == 0))

    # Map regions to bar indices & fill gaps with intro / instrumental / outro
    first_vocal_bar = next(
        (i for i in range(n_bars) if lead_norms[i] >= 0.14 or lead_dbs[i] > -34.0),
        n_bars,
    )
    last_vocal_bar = next(
        (i for i in range(n_bars - 1, -1, -1) if lead_norms[i] >= 0.14 or lead_dbs[i] > -34.0),
        -1,
    )

    bar_sec_kind: list[str] = [""] * n_bars
    bar_sec_label: list[str] = [""] * n_bars

    for r in raw_regions:
        for i, (_, _, _, r0, r1) in enumerate(bar_bounds):
            ov = min(r1, r["end"]) - max(r0, r["start"])
            if ov > 0.25 * max(0.2, r1 - r0):
                bar_sec_kind[i] = r["kind"]
                bar_sec_label[i] = r["label"]

    # Fill unlabeled bars cleanly
    for i in range(n_bars):
        if bar_sec_kind[i]:
            continue
        if i < first_vocal_bar:
            bar_sec_kind[i] = "intro"
            bar_sec_label[i] = "Intro"
        elif last_vocal_bar >= 0 and i > last_vocal_bar:
            bar_sec_kind[i] = "outro"
            bar_sec_label[i] = "Outro"
        elif lead_norms[i] < 0.10 and lead_dbs[i] <= -36.0:
            bar_sec_kind[i] = "instrumental"
            bar_sec_label[i] = "Instrumental"
        else:
            # Propagate nearest section label or fallback to Vocal
            prev_k = bar_sec_kind[i - 1] if i > 0 else ""
            if prev_k in ("verse", "chorus", "pre-chorus", "bridge", "refrain"):
                bar_sec_kind[i] = prev_k
                bar_sec_label[i] = bar_sec_label[i - 1]
            else:
                bar_sec_kind[i] = "verse"
                bar_sec_label[i] = "Vocal"

    # Smooth 1-bar instrumental blips inside an active chorus/verse
    for i in range(1, n_bars - 1):
        if (bar_sec_kind[i] == "instrumental"
                and bar_sec_label[i - 1] == bar_sec_label[i + 1]
                and bar_sec_kind[i - 1] in ("verse", "chorus", "pre-chorus", "bridge")):
            bar_sec_kind[i] = bar_sec_kind[i - 1]
            bar_sec_label[i] = bar_sec_label[i - 1]

    # Build contiguous section summary list
    sections: list[dict[str, Any]] = []
    for i in range(n_bars):
        bnum = bar_bounds[i][0]
        if not sections or sections[-1]["label"] != bar_sec_label[i]:
            sections.append({
                "kind": bar_sec_kind[i],
                "label": bar_sec_label[i],
                "start_bar": bnum,
                "end_bar": bnum,
                "start_sec": round(bar_bounds[i][1], 3),
                "end_sec": round(bar_bounds[i][2], 3),
            })
        else:
            sections[-1]["end_bar"] = bnum
            sections[-1]["end_sec"] = round(bar_bounds[i][2], 3)

    # Detect strong 2-bar/4-bar repeating harmonic chord loops (e.g. Bitter Sweet Symphony's
    # iconic E->Bm7 | D->A loop) using low/mid backing pitch-class chroma so 1-beat vocal pickups
    # NEVER shift the 4/8/16-bar hypermeter phase off the true harmonic downbeat!
    bar_chromas: list[np.ndarray] = []
    for _, w0, w1, _, _ in bar_bounds:
        i0 = max(0, min(len(backing), int(round(w0 * sr))))
        i1 = max(i0 + 1, min(len(backing), int(round(w1 * sr))))
        seg = backing[i0:min(i1, i0 + int(3.0 * sr))]
        if len(seg) < 1024:
            bar_chromas.append(np.zeros(12, dtype=np.float64))
            continue
        spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
        freqs = np.fft.rfftfreq(len(seg), 1.0 / sr)
        mask_f = (freqs >= 75.0) & (freqs <= 520.0)
        f_sel = freqs[mask_f]
        m_sel = spec[mask_f]
        bins = np.round(69.0 + 12.0 * np.log2(f_sel / 440.0)).astype(int) % 12
        c = np.bincount(bins, weights=m_sel, minlength=12).astype(np.float64)
        nrm = float(np.linalg.norm(c))
        bar_chromas.append(c / nrm if nrm > 1e-9 else c)

    sim1_vals: list[float] = []
    sim2_vals: list[float] = []
    for i in range(n_bars - 2):
        if backing_norms[i] >= 0.35 and backing_norms[i + 2] >= 0.35:
            sim1_vals.append(float(np.dot(bar_chromas[i], bar_chromas[i + 1])))
            sim2_vals.append(float(np.dot(bar_chromas[i], bar_chromas[i + 2])))
    mean_s1 = float(np.mean(sim1_vals)) if sim1_vals else 0.0
    mean_s2 = float(np.mean(sim2_vals)) if sim2_vals else 0.0
    harmonic_loop_lock = bool(
        sim2_vals and (
            (mean_s2 >= 0.972 and (mean_s2 - mean_s1) >= 0.055)
            or (mean_s2 - mean_s1) >= 0.12
        )
    )

    # Determine dominant 4-bar hypermeter phase from audio entrances + harmonic loop + sections
    phase_votes = [0.0, 0.0, 0.0, 0.0]
    if harmonic_loop_lock:
        # When backing has a locked 2/4-bar harmonic chord loop, trust the opening active bar,
        # major drum/backing entrances, and chord-reset transitions over lyric-pickup labels!
        first_active_bar = next(
            (bar_bounds[i][0] for i in range(n_bars) if backing_norms[i] >= 0.35),
            bar_bounds[0][0],
        )
        phase_votes[(first_active_bar - 1) % 4] += 10.0
        for i in range(1, n_bars):
            jump = (backing_norms[i] - backing_norms[i - 1]) + 1.2 * (low_norms[i] - low_norms[i - 1])
            if jump > 0.25:
                phase_votes[(bar_bounds[i][0] - 1) % 4] += 8.0 * jump
            if backing_norms[i] >= 0.35 and backing_norms[i - 1] >= 0.35:
                c_jump = 1.0 - float(np.dot(bar_chromas[i], bar_chromas[i - 1]))
                phase_votes[(bar_bounds[i][0] - 1) % 4] += 0.15 * c_jump
    else:
        first_active_bar = next(
            (bar_bounds[i][0] for i in range(n_bars) if head_full_dbs[i] >= -38.0 and (backing_norms[i] >= 0.35 or chant_norms[i] >= 0.35)),
            bar_bounds[0][0],
        )
        phase_votes[(first_active_bar - 1) % 4] += 8.0
        for sec in sections:
            if sec["label"] == "Vocal" and sec["end_bar"] == sec["start_bar"]:
                continue
            w = 3.0 if sec["kind"] in ("chorus", "verse") else 1.5
            phase_votes[(sec["start_bar"] - 1) % 4] += w
        for i in range(1, n_bars):
            jump = (backing_norms[i] - backing_norms[i - 1]) + 0.8 * (low_norms[i] - low_norms[i - 1])
            if jump > 0.35:
                phase_votes[(bar_bounds[i][0] - 1) % 4] += 2.0 * jump
    phrase_phase = int(max(range(4), key=lambda p: phase_votes[p]))

    # Chant cycle origin & period: require at least 3 consecutive active chant bars so a stray
    # 1-bar intro blip (e.g. Blue Monday b34 before b35..36 silence and real loop at b37!)
    # never shifts the 4-bar chant cycle off by 2 bars!
    chant_period = parse_chant_period(oke_text)
    chant_origin_bar = next(
        (
            bar_bounds[i][0]
            for i in range(n_bars)
            if all(
                (chant_norms[k] >= 0.14 or chant_dbs[k] > -34.0)
                for k in range(i, min(n_bars, i + min(3, chant_period)))
            )
        ),
        next(
            (bar_bounds[i][0] for i in range(n_bars) if chant_norms[i] >= 0.14 or chant_dbs[i] > -34.0),
            1 + phrase_phase,
        ),
    )

    # Structural novelty (Alunno-style 4-bar before vs 4-bar after energy contrast)
    energy_vec = np.array([
        0.45 * backing_norms[i] + 0.35 * low_norms[i] + 0.20 * perc_norms[i]
        for i in range(n_bars)
    ], dtype=np.float64)

    novelty_in = [0.0] * n_bars
    novelty_out = [0.0] * n_bars
    win = 4
    for i in range(n_bars):
        before = float(np.mean(energy_vec[max(0, i - win):i])) if i > 0 else 0.0
        after = float(np.mean(energy_vec[i:min(n_bars, i + win)]))
        novelty_in[i] = round(max(-1.0, min(1.0, after - before)), 3)

        before_out = float(np.mean(energy_vec[max(0, i - win + 1):i + 1]))
        after_out = float(np.mean(energy_vec[i + 1:min(n_bars, i + 1 + win)])) if i + 1 < n_bars else 0.0
        novelty_out[i] = round(max(-1.0, min(1.0, before_out - after_out)), 3)

    # Track local primary-chant loop position so breaks/silences (e.g. Blue Monday b35..36
    # silence or b113..118 drum break, Sweet Dreams 6-bar Window/Wall fills) reset the chant
    # cycle cleanly instead of drifting out of phase across breaks!
    # Skip dead-silent opening pickup bars (e.g. Around the World b1 head=-91 dB, bk=0.04)
    # so the 4-bar loop locks onto the real beat-1 entrance (b2)!
    chant_run_pos = [0] * n_bars
    _c_run = 0
    for k in range(n_bars):
        dead_open = (_c_run == 0 and head_full_dbs[k] < -38.0 and backing_norms[k] < 0.25)
        if dead_open:
            _c_run = 0
        elif prim_chant_norms[k] >= 0.30:
            _c_run = 1 if (_c_run == 0 or (k > 0 and prim_chant_norms[k - 1] < 0.14)) else (_c_run + 1)
        elif prim_chant_norms[k] < 0.14:
            _c_run = 0
        elif _c_run > 0:
            _c_run += 1
        chant_run_pos[k] = _c_run

    # Assemble BarFeatures
    features: list[BarFeature] = []
    for i, (bnum, w0, w1, r0, r1) in enumerate(bar_bounds):
        bar_words = [w for w, sa, sb, _, _ in all_words if sb > r0 + 0.03 and sa < r1 - 0.03]
        snippet = " ".join(bar_words[:8])
        if len(bar_words) > 8:
            snippet += "…"

        # 1-TO-2 WORD VERSE/LINE PICKUP OWNERSHIP RULE:
        # A short 1-word (or quick 2-word, <= 0.55s, e.g. Nicki "Man, I'm" / "Man, I" / "Okay now")
        # pickup at the end of bar `i` leading into a new lyric line on bar `i+1` belongs strictly
        # to bar `i+1` — it disappears cleanly if we cut bar `i+1` (muted on lead stem at transition
        # while the vocoded chant keeps playing!), so it NEVER counts as a mid-word/mid-line cut!
        pickup_line_ids: set[int] = set()
        pickup_rec_start: float | None = None
        pickup_word = ""
        bar_rec_dur = max(0.2, r1 - r0)
        for li, (l_words, l_spans) in enumerate(rows_sec):
            if not l_spans:
                continue
            la, lb = l_spans[0][0], l_spans[-1][1]
            if la < r1 and lb > r1 + 0.12:
                before_idxs = [k for k, (sa, _) in enumerate(l_spans) if sa < r1 - 0.02]
                # Must be a REAL multi-word line continuing into `bar + 1` (at least 2 remaining words
                # in bar `i+1`!) — NEVER misclassify a 1-word held note crossing a barline (e.g. Two Weeks
                # ASR chunks like ["thoughts"] / ["breathe"]) as a pickup!
                after_count = len(l_words) - len(before_idxs)
                is_1w_pickup = (
                    len(before_idxs) == 1
                    and before_idxs[0] == 0
                    and after_count >= 2
                    and la >= r0 + 0.35 * bar_rec_dur
                )
                is_2w_pickup = (
                    len(before_idxs) == 2
                    and before_idxs == [0, 1]
                    and after_count >= 2
                    and (r1 - la) <= 0.55
                    and la >= r0 + 0.65 * bar_rec_dur
                )
                if is_1w_pickup or is_2w_pickup:
                    pickup_line_ids.add(li)
                    if pickup_rec_start is None or la < pickup_rec_start:
                        pickup_rec_start = la
                        pickup_word = " ".join(l_words[k] for k in before_idxs)

        # Universal Final-Syllable Protection Rule (rule violation recorded 2027-01-01):
        # `pickup_cut_sec` mutes `lead_a` at the end of `bar` ONLY when the incoming pickup
        # actually continues onto `lead_a` in `bar + 1` (e.g. Girls b65 "It's" -> b66 "hot up in here").
        # If `lead_a` is silent at the start of `bar + 1` (`lead_head_dbs[i + 1] <= -32.0`),
        # any lyric crossing the barline belongs to a chant/other mic (e.g. Stronger b97
        # Daft Punk "Work it harder" overlapping Kanye's final syllable "ya'" on `lead_a`) —
        # NEVER mute `lead_a` there or we chop off "ya'"!
        next_lead_active = (i + 1 < n_bars) and (lead_head_dbs[i + 1] > -32.0)
        pickup_cut_sec = 0.0
        if pickup_rec_start is not None:
            if not next_lead_active:
                pickup_cut_sec = 0.0
                pickup_word = ""
            else:
                frac = max(0.0, min(1.0, (pickup_rec_start - r0) / max(0.05, r1 - r0)))
                pickup_cut_sec = round(max(w0, w0 + frac * (w1 - w0) - 0.03), 4)

        # Hard vocal cut checks at bar end (r1), ignoring:
        #   - 1-2 word pickups owned by bar `i+1`
        #   - ASR word-end timestamp overshoots across silent vocal seams (<= -32 dB)
        #   - Downbeat-landing final syllables (e.g. Two Weeks "Mouth open, you're HIGH" 82.67..83.21s
        #     landing right on the 83.10s barline before a >= 1.5s vocal gap — >= 70% of the word
        #     already landed before r1 and overshoot <= 0.22s!)
        vocal_seam_silent = (
            lead_tail_dbs[i] <= -32.0
            and (i + 1 >= n_bars or lead_head_dbs[i + 1] <= -32.0)
        )
        next_word_after_r1 = min(
            (sa for _, sa, sb, li, _ in all_words if li not in pickup_line_ids and sa > r1 - 0.05),
            default=r1 + 99.0,
        )
        mid_word = (not vocal_seam_silent) and any(
            li not in pickup_line_ids
            and sa < r1 - 0.12
            and sb > r1 + 0.08
            and not (is_first_w and (r1 - sa) < 0.35 * max(0.08, sb - sa))
            and not (
                (sb - r1) <= 0.22
                and (r1 - sa) >= 0.65 * max(0.08, sb - sa)
                and (next_word_after_r1 - sb) >= 1.4
            )
            for _, sa, sb, li, is_first_w in all_words
        )
        mid_line = any(
            li not in pickup_line_ids
            and la < r1 - 0.12
            and lb > r1 + 0.25
            for li, (la, lb) in enumerate(line_bounds)
        )

        # Compute exact silence clearance before bar end (ignoring bar `i+1`'s pickup word!)
        words_before_end = [
            sb for _, sa, sb, li, _ in all_words
            if li not in pickup_line_ids and sa < r1 - 0.12 and sb <= r1 + 0.08
        ]
        if mid_word:
            clear_sec = 0.0
        elif words_before_end:
            clear_sec = max(0.0, r1 - max(words_before_end))
        elif lead_tail_dbs[i] > -26.0 and pickup_rec_start is None:
            clear_sec = 0.05
        else:
            clear_sec = w1 - w0

        sec_starts = (i == 0) or (bar_sec_label[i] != bar_sec_label[i - 1])
        sec_ends = (i == n_bars - 1) or (bar_sec_label[i] != bar_sec_label[i + 1])
        p4 = ((bnum - 1 - phrase_phase) % 4) == 0
        p8 = ((bnum - 1 - phrase_phase) % 8) == 0
        # Exit occurs at the END of `bnum` (which is the downbeat of `bnum + 1`).
        # When primary chant is active, lock cycle completion to the local restart counter
        # so odd-length breaks/fills never leave `chant_cycle_end` permanently out of phase!
        if chant_run_pos[i] > 0:
            chant_end = (chant_run_pos[i] % chant_period) == 0
        else:
            chant_end = ((bnum - chant_origin_bar + 1) % chant_period) == 0

        lead_act = bool(bar_words) or lead_norms[i] >= 0.16 or lead_dbs[i] > -32.0
        chant_act = chant_norms[i] >= 0.14 or chant_dbs[i] > -34.0
        bar_active_chants: list[str] = []
        for m in ("B", "C", "D"):
            if per_mic_norms[m][i] >= 0.14 or per_mic_dbs[m][i] > -34.0:
                # Resolve time-bounded `during = bars A..B` span first, else default mic chant
                span_slugs = [sl for a_b, b_b, sl in mic_chant_spans.get(m, ()) if a_b <= bnum <= b_b]
                slugs_here = span_slugs if span_slugs else ([mic_chants[m]] if m in mic_chants else [])
                for slug in slugs_here:
                    if slug not in bar_active_chants:
                        bar_active_chants.append(slug)

        features.append(BarFeature(
            bar=bnum,
            wav_start=round(w0, 4),
            wav_end=round(w1, 4),
            rec_start=round(r0, 4),
            rec_end=round(r1, 4),
            backing_db=round(backing_dbs[i], 2),
            backing_norm=backing_norms[i],
            low_norm=low_norms[i],
            perc_norm=perc_norms[i],
            lead_db=round(lead_dbs[i], 2),
            lead_norm=lead_norms[i],
            lead_tail_db=round(lead_tail_dbs[i], 2),
            lead_head_db=round(lead_head_dbs[i], 2),
            chant_db=round(chant_dbs[i], 2),
            chant_norm=chant_norms[i],
            chant_tail_db=round(chant_tail_dbs[i], 2),
            primary_chant_norm=prim_chant_norms[i],
            secondary_chant_norm=sec_chant_norms[i],
            active_chants=bar_active_chants,
            lead_active=lead_act,
            chant_active=chant_act,
            mid_word_cut=mid_word,
            mid_line_cut=mid_line,
            vocal_clear_sec=round(clear_sec, 3),
            section_kind=bar_sec_kind[i],
            section_label=bar_sec_label[i],
            section_starts=sec_starts,
            section_ends=sec_ends,
            lyric_snippet=snippet,
            phrase_aligned_4=p4,
            phrase_aligned_8=p8,
            chant_cycle_end=chant_end,
            novelty_in=novelty_in[i],
            novelty_out=novelty_out[i],
            head_full_db=round(head_full_dbs[i], 2),
            head_chant_db=round(head_chant_dbs[i], 2),
            tail_full_db=round(tail_full_dbs[i], 2),
            pickup_cut_sec=pickup_cut_sec,
            pickup_word=pickup_word,
        ))

    # If this bounce includes an appended Kylie "Can't Get You Out Of My Head" classic mashup
    # section (bars 109..140 in Blue Monday), label its exact 4-bar sections & lyrics cleanly!
    kylie_sec = bj.get("kylie_section")
    if isinstance(kylie_sec, list) and len(kylie_sec) == 2:
        k_lo, k_hi = int(kylie_sec[0]), int(kylie_sec[1])
        kylie_specs = [
            (k_lo, k_lo + 7, "chorus", "Kylie · La La La", "la la la, la la la la la"),
            (k_lo + 8, k_lo + 19, "verse", "Kylie · Can't Get You Out Of My Head", "I just can't get you out of my head"),
            (k_lo + 20, k_lo + 27, "bridge", "Kylie · Won't You Stay", "won't you stay..."),
            (k_lo + 28, k_hi, "chorus", "Kylie · Forever & Ever", "forever and ever and ever and ever"),
        ]
        for bf in features:
            if k_lo <= bf.bar <= k_hi:
                for s0, s1, sk, sl, lyr in kylie_specs:
                    if s0 <= bf.bar <= s1:
                        bf.section_kind = sk
                        bf.section_label = sl
                        bf.section_starts = (bf.bar == s0)
                        bf.section_ends = (bf.bar == s1)
                        bf.lyric_snippet = lyr
                        bf.lead_active = True
                        bf.mid_word_cut = False
                        bf.mid_line_cut = False
                        break
        sections = [s for s in sections if int(s.get("end_bar", 0)) < k_lo]
        for s0, s1, sk, sl, _ in kylie_specs:
            b_a = next((bf for bf in features if bf.bar == s0), None)
            b_b = next((bf for bf in features if bf.bar == s1), None)
            if b_a and b_b:
                sections.append({
                    "kind": sk,
                    "label": sl,
                    "start_bar": s0,
                    "end_bar": s1,
                    "start_sec": b_a.wav_start,
                    "end_sec": b_b.wav_end,
                })

    return TrackAnalysis(
        node_id=node_id,
        title=title,
        recording_id=recording_id,
        bpm=round(bpm, 2),
        key=key,
        camelot=cam,
        duration=round(total_wav_sec, 3),
        chants=list(chants or []),
        chant_period=chant_period,
        phrase_phase=phrase_phase,
        bars=features,
        sections=sections,
        notes=notes,
        mic_chants=mic_chants,
        harmonic_loop_lock=harmonic_loop_lock,
    )


# ---------------------------------------------------------------------------
# Cue-In & Cue-Out Candidate Selection per Strategy
# ---------------------------------------------------------------------------

def _bars_until_lead(track: TrackAnalysis, start_idx: int, max_look: int = 24) -> int:
    for offset in range(max_look):
        idx = start_idx + offset
        if idx >= len(track.bars):
            return offset
        b = track.bars[idx]
        if b.lead_active:
            return offset
    return max_look


def _trailing_vocal_rest_bars(track: TrackAnalysis, end_idx: int, max_look: int = 8) -> float:
    """How many bars of lead silence precede the exit at the end of `end_idx`."""
    rest = 0.0
    for back in range(max_look):
        idx = end_idx - back
        if idx < 0:
            break
        b = track.bars[idx]
        if not b.lead_active:
            rest += 1.0
        else:
            bar_dur = max(0.2, b.wav_end - b.wav_start)
            rest += min(0.9, b.vocal_clear_sec / bar_dur)
            break
    return round(rest, 2)


def _lyric_context_near(track: TrackAnalysis, idx: int, direction: int = -1) -> str:
    """Return a concise lyric / section context string near bar index `idx`."""
    rng = range(idx, max(-1, idx - 5), -1) if direction < 0 else range(idx, min(len(track.bars), idx + 6))
    for k in rng:
        s = track.bars[k].lyric_snippet
        if s:
            if k == idx:
                return f'"{s}"'
            delta = abs(k - idx)
            rel = f"{delta}b before" if direction < 0 else f"in {delta}b"
            return f'"{s}" ({rel})'
    return f"({track.bars[idx].section_label})"


def _window_chants(bars: list[BarFeature], start_idx: int, count: int = 4) -> list[str]:
    """Return ordered unique chant slugs actually audible in `bars[start_idx : start_idx + count]`."""
    seen: list[str] = []
    for b in bars[start_idx:min(len(bars), start_idx + count)]:
        for c in b.active_chants:
            if c not in seen:
                seen.append(c)
    return seen


def vocal_span_bounds(track: TrackAnalysis) -> tuple[int, int, int, int]:
    """Compute core karaoke composition bounds (as 0-based bar indices):
      (first_lyric_idx, singer_downbeat_idx, min_out_idx, max_out_idx)

    Universal karaoke composition rules:
      1. Never skip main vocals on Cue-In (Cue-In <= singer_downbeat_idx).
      2. Never exit before at least a full first Verse / Chorus has been sung (min_out_idx).
      3. No long instrumental outros: always exit within 0..4 bars after final lyrics end (max_out_idx).
    """
    bars = track.bars
    n = len(bars)
    # Exclude silent/spoken album skits at the very end (e.g. Right Here, Right Now b184..214 bk=0.00)
    # when identifying the song's true sung lyric span.
    lyr_idxs = [
        i for i, b in enumerate(bars)
        if b.lyric_snippet and (b.backing_norm >= 0.25 or b.chant_norm >= 0.25)
    ]
    if not lyr_idxs:
        lyr_idxs = [i for i, b in enumerate(bars) if b.lyric_snippet]
    if not lyr_idxs:
        # Pure chant / instrumental opener (e.g. Right Here, Right Now)
        min_out = min(n - 2, max(8, int(n * 0.28)))
        return 0, 0, min_out, n - 1

    # Ignore isolated 1-character ASR noise blips at the very opening if followed by a long non-lyric gap
    first_lyric_idx = lyr_idxs[0]
    for k, idx in enumerate(lyr_idxs[:-1]):
        if len(bars[idx].lyric_snippet.strip()) <= 2 and (lyr_idxs[k + 1] - idx) >= 6:
            first_lyric_idx = lyr_idxs[k + 1]
        else:
            break
    # If ASR missed an early repetitive vocal hook (e.g. full Right Here, Right Now b20..42
    # "Right here, right now" with ld=-11.8 dB while Whisper only caught text at b58), anchor
    # `first_lyric_idx` to the earliest real active vocal section!
    if first_lyric_idx >= 36:
        early_vox = next(
            (i for i, b in enumerate(bars)
             if i + 12 <= first_lyric_idx and b.lead_active and b.lead_db > -18.0 and b.backing_norm >= 0.45),
            None,
        )
        if early_vox is not None:
            first_lyric_idx = early_vox
    # Skip pure chant-only intro bars where lyrics come from the vocoded/backing chant (`section_kind == "intro"`,
    # `lead_norm < 0.15`, `primary_chant_norm >= 0.45`, e.g. Stronger's 4x Daft Punk HBFS intro b2..9 before Kanye b10!)
    while (first_lyric_idx < lyr_idxs[-1]
           and bars[first_lyric_idx].section_kind == "intro"
           and bars[first_lyric_idx].lead_norm < 0.15
           and bars[first_lyric_idx].primary_chant_norm >= 0.45):
        next_l = next((idx for idx in lyr_idxs if idx > first_lyric_idx), None)
        if next_l is None:
            break
        first_lyric_idx = next_l
    last_lyric_idx = lyr_idxs[-1]

    # Single-word quiet pickup bar (e.g. Blue Monday b72 "How" 30 ms before b73 "How does it feel")
    singer_downbeat_idx = (
        first_lyric_idx + 1
        if (
            first_lyric_idx + 1 < n
            and len(bars[first_lyric_idx].lyric_snippet.split()) == 1
            and bars[first_lyric_idx].lead_norm < 0.50
            and bars[first_lyric_idx + 1].lyric_snippet
        )
        else first_lyric_idx
    )

    # Universal Verse+Chorus completion rule:
    #   - Only count genuine labeled Verse sections (>= 4 bars, not 1-bar unlabeled "Vocal" blips).
    #   - If track has BOTH real `verse` and `chorus`, wait until BOTH have completed at least once
    #     (so Chorus-First songs like Girls / Stronger never exit before Verse 1/2 finishes!).
    #   - If track has only verses (Blue Monday) or only choruses (Sweet Dreams), finish the first complete one.
    verse_bars = sum(
        1 for i in range(first_lyric_idx, last_lyric_idx + 1)
        if bars[i].section_kind == "verse" and bars[i].section_label != "Vocal"
    )
    first_verse_idx = next(
        (i for i in range(first_lyric_idx, last_lyric_idx + 1)
         if bars[i].section_kind == "verse" and bars[i].section_label != "Vocal"),
        None,
    )
    chorus_bars = sum(
        1 for i in range(first_lyric_idx, last_lyric_idx + 1)
        if bars[i].section_kind == "chorus"
    )
    vocal_span_est = max(1, last_lyric_idx - first_lyric_idx + 1)
    # Require a genuine early/mid Verse (>= 8 bars, or >= 4 bars starting in the first half of the song)
    # so hook-driven electronic tracks whose only labeled "Verse 1" is a tiny late spoken sample
    # (e.g. full Right Here, Right Now b120..123) aren't forced to skip the first 4 minutes!
    has_verse = (
        (verse_bars >= 8 and first_verse_idx is not None and (first_verse_idx - first_lyric_idx) <= int(0.55 * vocal_span_est))
        or (verse_bars >= 4 and first_verse_idx is not None and (first_verse_idx - first_lyric_idx) <= int(0.42 * vocal_span_est))
    )
    has_chorus = chorus_bars >= 4

    end_vc = first_lyric_idx
    if has_verse and has_chorus:
        seen_v = False
        seen_c = False
        completing_kind: str | None = None
        for i in range(first_lyric_idx, last_lyric_idx + 1):
            sk = bars[i].section_kind
            sl = bars[i].section_label
            if sk == "verse" and sl != "Vocal":
                seen_v = True
            elif sk == "chorus":
                seen_c = True
            if seen_v and seen_c:
                if completing_kind is None:
                    completing_kind = sk
                    end_vc = i
                elif sk == completing_kind:
                    end_vc = i
                else:
                    break
    elif has_chorus:
        seen_c = False
        for i in range(first_lyric_idx, last_lyric_idx + 1):
            sk = bars[i].section_kind
            if sk == "chorus":
                seen_c = True
                end_vc = i
            elif seen_c and sk != "chorus":
                break
    else:
        first_lbl = bars[first_lyric_idx].section_label
        if first_lbl == "Vocal" and first_lyric_idx + 1 < n and bars[first_lyric_idx + 1].section_label != "Vocal":
            first_lbl = bars[first_lyric_idx + 1].section_label
        for i in range(first_lyric_idx, last_lyric_idx + 1):
            if bars[i].section_label == first_lbl or i == first_lyric_idx:
                end_vc = i
            elif i > first_lyric_idx + 4:
                break

    # Check if a Hook/Chorus-First song opens with a full substantial Hook/Chorus (>= 20s)
    # before Verse 1 (e.g. Doin' It Right Hook 1 b7..14 = 21.6s -> Nicki verse 1 b15, or
    # We Found Love Chorus 1 b35..51 = 31.9s -> Instrumental -> Verse 1 b59).
    first_hook_before_verse_end: int | None = None
    first_sec_idx = next(
        (k for k in range(first_lyric_idx, last_lyric_idx + 1)
         if bars[k].section_kind in ("chorus", "verse") and bars[k].section_label != "Vocal"),
        None,
    )
    if first_sec_idx is not None and bars[first_sec_idx].section_kind == "chorus":
        k = first_sec_idx
        while k + 1 <= last_lyric_idx and bars[k + 1].section_label == bars[first_sec_idx].section_label:
            k += 1
        hook_dur = bars[k].wav_end - bars[first_sec_idx].wav_start
        next_non_inst = next((j for j in range(k + 1, last_lyric_idx + 1) if bars[j].section_kind != "instrumental"), None)
        if hook_dur >= 20.0 and next_non_inst is not None and bars[next_non_inst].section_kind == "verse":
            # Allow exiting right at the post-build climax inside this opening chorus or at its end!
            first_hook_before_verse_end = max(first_sec_idx, k - 2)

    # If the track has NO early verse (hook/build-driven electronic track like Right Here, Right Now),
    # allow exiting right after its opening >= 30s Vocal/hook build (e.g. b40..42) as an early out!
    opening_build_end: int | None = None
    if not has_verse and first_lyric_idx < last_lyric_idx:
        k = first_lyric_idx
        first_lbl = bars[first_lyric_idx].section_label
        while k + 1 <= last_lyric_idx and bars[k + 1].section_label == first_lbl:
            k += 1
        if (bars[k].wav_end - bars[0].wav_start) >= 45.0 and k + 1 <= last_lyric_idx and bars[k + 1].section_kind == "instrumental":
            opening_build_end = max(first_lyric_idx, k - 2)

    # If `end_vc` itself is a dying empty post-phrase tail bar (e.g. Two Weeks b40 decaying after b39 "high"),
    # step back 1 bar so the downbeat-landing final syllable (`b39`) is eligible as Early Out!
    if end_vc > first_lyric_idx + 4:
        ev_b = bars[end_vc]
        ev_prev = bars[end_vc - 1]
        ev_only_echo = (
            not ev_b.lyric_snippet
            or (bool(ev_prev.lyric_snippet) and ev_b.lyric_snippet.strip().lower() == ev_prev.lyric_snippet.strip().split()[-1].lower())
        )
        if ev_only_echo and (ev_b.head_full_db - ev_b.tail_full_db) >= 6.0:
            end_vc -= 1

    vocal_span = max(1, last_lyric_idx - first_lyric_idx + 1)
    min_floor = first_lyric_idx + min(18, max(8, int(vocal_span * 0.24)))
    max_floor = first_lyric_idx + max(16, int(vocal_span * 0.58))
    if first_hook_before_verse_end is not None:
        min_out_idx = first_hook_before_verse_end
    elif opening_build_end is not None:
        min_out_idx = opening_build_end
    else:
        min_out_idx = min(last_lyric_idx, max(min_floor, min(end_vc, max_floor)))

    # Extend last vocal bar if a sung outro follows lyric rows (e.g. Panda Bear alone b87..90)
    # without extending into silent/non-vocal outros (Blue Monday choir was lyric-gated so ld == 0).
    effective_last_vocal = last_lyric_idx
    for k in range(last_lyric_idx + 1, min(n, last_lyric_idx + 8)):
        if bars[k].lead_norm >= 0.45 and bars[k].backing_norm >= 0.40 and bars[k].tail_full_db >= -30.0:
            effective_last_vocal = k
        else:
            break

    # Check if final lyrics are followed by a bounded (5..14 bar) iconic full-energy outro riff
    # that ends cleanly before fading (e.g. Wonderwall piano outro b83..93 before b94 fade),
    # as opposed to a sprawling 95-bar club outro (Blue Monday b152..246).
    outro_riff_end: int | None = None
    riff_k = effective_last_vocal + 1
    while riff_k < n and bars[riff_k].backing_norm >= 0.72 and bars[riff_k].tail_full_db >= -34.0 and not bars[riff_k].lyric_snippet:
        riff_k += 1
    riff_len = riff_k - (effective_last_vocal + 1)
    if 5 <= riff_len <= 14 and riff_k < n and bars[riff_k].backing_norm < 0.35:
        outro_riff_end = riff_k - 1

    # No long instrumental outros: exit within 0..4 bars after final sung vocals end
    # (or at the complete end of a bounded iconic outro riff, NEVER cutting it in half!).
    max_out_idx = outro_riff_end if outro_riff_end is not None else min(n - 1, effective_last_vocal + 4)
    if min_out_idx >= max_out_idx:
        min_out_idx = max(first_lyric_idx + 4, max_out_idx - 8)
    return first_lyric_idx, singer_downbeat_idx, min_out_idx, max_out_idx


def select_cue_ins(
    track: TrackAnalysis,
    strategy_id: str,
    *,
    shared_chants: list[str] | None = None,
    outgoing_chants: list[str] | None = None,
) -> list[CueCandidate]:
    """Score and rank Cue-In bar candidates for `track` under `strategy_id`.

    Enforces universal karaoke composition rules:
      - Never skip the song's opening Verse/Chorus (Cue-In <= singer_downbeat_idx).
      - No long dead intros: cap runway at <= 16 bars before the first real lyric
        so singers acclimatize to the riff/beat in 4..8 bars without waiting a minute.
      - Hard singability gate: never drop a singer mid-sentence or mid-chorus.
      - Per-bar chant continuity: prefer Mic B featured synth/chant matching outgoing chants.
    """
    bars = track.bars
    n = len(bars)
    if n < 4:
        b = bars[0]
        return [CueCandidate("in", "primary", b.bar, b.wav_start, 70.0, 75.0, b.chant_active, b.section_label, _lyric_context_near(track, 0, 1), 0, 0.0, list(b.active_chants), "Start of track")]

    out_set = set(outgoing_chants or shared_chants or [])
    first_lyric_idx, singer_downbeat_idx, _, _ = vocal_span_bounds(track)
    has_lyrics = any(b.lyric_snippet for b in bars)

    if has_lyrics:
        # Rule 1 & 2: No big intros (> 16 bars before vocals) and NEVER skip the first verse/chorus!
        max_runway_bars = 16
        search_start = max(0, first_lyric_idx - max_runway_bars)
        search_limit = min(n - 4, singer_downbeat_idx + 1)
    else:
        search_start = 0
        search_limit = min(n - 4, 16)
    search_limit = max(search_start + 1, search_limit)

    def _is_singable_entry(idx: int) -> bool:
        """Hard singability gate: NEVER drop a singer mid-sentence or mid-chorus."""
        if idx == 0:
            return True
        prev = bars[idx - 1]
        cur = bars[idx]
        # Track's very first lyric entrance after an instrumental intro (e.g. Blue Monday b72/73)
        if idx in (first_lyric_idx, singer_downbeat_idx) and not any(bars[k].lyric_snippet for k in range(max(0, first_lyric_idx - 4), first_lyric_idx)):
            return True
        # Clean entry before first lyric (acclimatization runway over intro riff/pad)
        if has_lyrics and idx < first_lyric_idx:
            return True
        # Clean entry after a non-vocal bar
        if not prev.lead_active and not prev.lyric_snippet and not prev.mid_word_cut:
            return True
        if cur.section_starts and not prev.mid_word_cut and not prev.mid_line_cut and prev.vocal_clear_sec >= 0.55 and prev.lead_tail_db < -28.0:
            return True
        return False

    # Check if the track has ANY singable bar in [search_start, search_limit) that matches `out_set`
    track_has_out_match = bool(out_set) and any(
        _is_singable_entry(k) and bool(set(bars[k].active_chants) & out_set)
        for k in range(search_start, search_limit)
    )
    track_has_primary = any(
        _is_singable_entry(k) and bars[k].primary_chant_norm >= 0.16
        for k in range(search_start, search_limit)
    )

    scored: list[tuple[float, int, CueCandidate]] = []
    for i in range(search_start, search_limit):
        b = bars[i]
        # HARD NO-SILENT-HEAD GUARD: never drop into a bar whose first 0.40s is dead silence
        # (e.g. Around the World b1 = -91 dB silence before Milkshake starts at 1.25s!)
        if b.head_full_db < -38.0 and i < search_limit - 1:
            continue
        # Skip near-silent dead ambient entry bars themselves
        if b.backing_norm < 0.12 and b.chant_norm < 0.12 and i < search_limit - 1:
            continue

        if not _is_singable_entry(i):
            continue

        win = bars[i:min(n, i + 4)]
        win2 = bars[i:min(n, i + 2)]
        win_back = float(np.mean([x.backing_norm for x in win]))
        win_low = float(np.mean([x.low_norm for x in win]))
        win_chant = float(np.mean([x.chant_norm for x in win]))
        win_prim = float(np.mean([x.primary_chant_norm for x in win2]))
        win_sec = float(np.mean([x.secondary_chant_norm for x in win2]))
        entry_chants = _window_chants(bars, i, count=2)
        entry_match = sorted(set(entry_chants) & out_set) if out_set else []
        prev_chants = set(bars[i - 1].active_chants) if i > 0 else set()
        chant_launch = bool(entry_match) and any(c not in prev_chants or (i > 0 and b.secondary_chant_norm - bars[i - 1].secondary_chant_norm >= 0.35) for c in entry_match)

        primary_active = win_prim >= 0.16
        secondary_only = (not primary_active) and (win_sec >= 0.16)
        chant_present = win_chant >= 0.14 or any(x.chant_active for x in win2)
        # Measure TRUE lyric runway (bars until actual sung words, not choir pad bleed!)
        runway = max(0, singer_downbeat_idx - i) if has_lyrics else _bars_until_lead(track, i, max_look=16)

        score = 45.0
        reasons: list[str] = []

        # PER-BAR CHANT CONTINUITY & FEATURED SYNTH/PRIMARY PART PREFERENCE
        if entry_match:
            score += 30.0
            if chant_launch:
                score += 8.0
                reasons.append(f"{', '.join(entry_match)} chant drop-in")
            else:
                reasons.append(f"continues {', '.join(entry_match)} chant")
        elif track_has_out_match:
            score -= 22.0

        if primary_active:
            score += 12.0
            if not entry_match and track.mic_chants.get("B"):
                reasons.append(f"featured {track.mic_chants['B']} part")
        elif secondary_only and track_has_primary and not entry_match:
            score -= 18.0
            reasons.append("secondary fill (primary synth resting)")

        # CONTINUOUS-ARP DOWNBEAT BONUS: strongly prefer Cue-Ins where the vocoded arp/chant
        # is ALREADY sounding on beat 1 (zero silence, seamless song-to-song arp continuity!)
        if b.head_chant_db >= -36.0:
            score += 14.0
            if not entry_match:
                reasons.append("instant beat-1 arp continuity")

        # Phrase alignment bonus (Kim et al. ISMIR 2020)
        if b.phrase_aligned_8:
            score += 12.0
        elif b.phrase_aligned_4:
            score += 8.0
        elif i == 0:
            score += 6.0

        if b.section_starts:
            score += 7.0

        # Strategy-specific acclimatization runway scoring (all within <= 16b!)
        if strategy_id == "chant_bridge":
            if 4 <= runway <= 8:
                score += 24.0
                reasons.append(f"{runway}-bar acclimatization & chant runway")
            elif 9 <= runway <= 14 and (entry_match or primary_active):
                score += 20.0
                reasons.append(f"{runway}-bar full synth/chant intro")
            elif 2 <= runway <= 3:
                score += 14.0
                reasons.append(f"{runway}-bar tight runway")
            elif runway == 0:
                score -= 8.0
            else:
                score += 4.0
            if chant_present:
                score += 10.0
            if b.novelty_in > 0.18:
                score += 8.0

        elif strategy_id == "vocal_breath":
            if 4 <= runway <= 8:
                score += 24.0
                reasons.append(f"{runway}-bar riff acclimatization")
            elif 2 <= runway <= 3:
                score += 18.0
                reasons.append(f"{runway}-bar vocal breath runway")
            elif 9 <= runway <= 14:
                score += 12.0
                reasons.append(f"{runway}-bar open runway")
            elif runway == 0:
                score -= 14.0
            if b.lead_head_db < -34.0 or not b.lyric_snippet:
                score += 8.0
                reasons.append("clean non-colliding downbeat")

        elif strategy_id == "quick_hit":
            if 2 <= runway <= 4:
                score += 26.0
                reasons.append(f"quick {runway}-bar acclimatization")
            elif 5 <= runway <= 8:
                score += 18.0
                reasons.append(f"{runway}-bar riff runway")
            elif runway in (0, 1):
                score += 10.0
                reasons.append("instant verse/hook drop")
            elif 9 <= runway <= 14 and entry_match:
                score += 14.0
                reasons.append(f"{runway}-bar carried synth entry")
            if win_back >= 0.35 or win_low >= 0.35:
                score += 8.0

        elif strategy_id == "energy_drop":
            score += 30.0 * max(0.0, b.novelty_in)
            if b.novelty_in >= 0.20:
                reasons.append(f"beat/riff launch (novelty +{b.novelty_in:.2f})")
            if win_low >= 0.35:
                score += 10.0
                reasons.append("full kick/bass pocket")
            if 4 <= runway <= 8:
                score += 16.0
                reasons.append(f"{runway}-bar acclimatization")
            elif 2 <= runway <= 14:
                score += 10.0

        elif strategy_id == "phrase_snap":
            if win_back >= 0.42:
                score += 14.0
                reasons.append("full signature riff energy")
            if 2 <= runway <= 4:
                score += 20.0
                reasons.append(f"sharp {runway}-bar snap into vocals")
            elif 5 <= runway <= 8:
                score += 16.0
                reasons.append(f"{runway}-bar riff snap")
            elif 9 <= runway <= 14 and (entry_match or b.novelty_in > 0.25):
                score += 16.0
                reasons.append(f"signature riff launch ({runway}b)")
            elif runway == 0:
                score += 12.0
            if b.phrase_aligned_8:
                score += 10.0

        elif strategy_id == "arp_reentry":
            # RULE VIOLATION RECORDED (2027-01-01): NEVER drop straight onto B's new lyrics with 0-bar
            # arp runway (e.g. Blue Monday b73 'How does it feel' is FORBIDDEN!). Always enter in B's
            # instrumental arp/synth groove with 4..12 bars of space BEFORE introducing the lyrics!
            gap_to_singers = singer_downbeat_idx - i
            if 6 <= gap_to_singers <= 12:
                score += 65.0
                reasons.append(f"{gap_to_singers}-bar spacious arp runway before lyrics")
            elif 4 <= gap_to_singers < 6:
                score += 50.0
                reasons.append(f"{gap_to_singers}-bar arp runway before lyrics")
            elif 12 < gap_to_singers <= 16:
                score += 42.0
                reasons.append(f"{gap_to_singers}-bar extended arp runway before lyrics")
            elif gap_to_singers <= 1:
                score -= 55.0
                reasons.append("forbidden cold drop onto lyrics without arp runway")
            elif gap_to_singers < 4:
                score -= 10.0
                reasons.append("too little arp space before lyrics")
            else:
                score -= 20.0
            if primary_active:
                score += 16.0
                reasons.append("arp/synth groove established before singers")

        # Vocal continuity score for the entry point itself
        vc = 74.0
        if 2 <= runway <= 8:
            vc += 14.0
        elif 9 <= runway <= 14 and (entry_match or primary_active):
            vc += 10.0
        elif runway == 0 and strategy_id != "arp_reentry":
            vc -= 12.0
        elif runway > 14:
            vc -= 10.0
        if entry_match:
            vc += 12.0
        elif track_has_out_match:
            vc -= 12.0
        elif chant_present:
            vc += 6.0
        vc = round(max(10.0, min(100.0, vc)), 1)

        if not reasons:
            reasons.append(f"{b.section_label}, {runway}-bar acclimatization before vocals")

        cand = CueCandidate(
            kind="in",
            slot="primary",
            bar=b.bar,
            time_sec=round(b.wav_start, 3),
            score=round(max(1.0, min(100.0, score)), 1),
            vocal_continuity=vc,
            chant_bridge=bool(entry_match or primary_active or chant_present),
            section_label=b.section_label,
            lyric_context=_lyric_context_near(track, i, direction=1),
            runway_bars=runway,
            active_chants=entry_chants,
            reason=" · ".join(reasons[:3]),
        )
        scored.append((score, i, cand))

    if not scored:
        b = bars[search_start]
        return [CueCandidate("in", "primary", b.bar, b.wav_start, 60.0, 70.0, b.chant_active, b.section_label, _lyric_context_near(track, search_start, 1), max(0, singer_downbeat_idx - search_start), 0.0, list(b.active_chants), "Opening entry")]

    scored.sort(key=lambda t: (-t[0], t[1]))
    picked: list[CueCandidate] = []
    for _, idx, cand in scored:
        if all(abs(cand.bar - p.bar) >= 4 for p in picked):
            cand.slot = "primary" if not picked else f"alt{len(picked)}"
            picked.append(cand)
        if len(picked) >= 4:
            break
    first_scored = min(scored, key=lambda t: t[1])[2]
    if all(abs(first_scored.bar - p.bar) >= 4 for p in picked):
        first_scored.slot = f"alt{len(picked)}"
        picked.append(first_scored)
    return picked


def select_cue_outs(
    source: TrackAnalysis,
    target: TrackAnalysis | None,
    target_cue_in: CueCandidate | None,
    strategy_id: str,
    *,
    shared_chants: list[str] | None = None,
) -> tuple[list[CueCandidate], str, float, int]:
    """Build an ordered Cue-Out ladder (Early / Mid / Main / Ride) on `source`
    conditioned on `target_cue_in`, plus (default_slot, malleability_score, max_wait_bars).
    """
    bars = source.bars
    n = len(bars)
    if n < 8:
        b = bars[-1]
        c = CueCandidate("out", "ride", b.bar, b.wav_end, 75.0, 80.0, b.chant_active, b.section_label, _lyric_context_near(source, n - 1, -1), 0, 2.0, "End of track")
        return [c], "ride", 50.0, n

    target_runway = target_cue_in.runway_bars if target_cue_in else 4
    target_chant_in = target_cue_in.chant_bridge if target_cue_in else False
    target_in_chants = set(target_cue_in.active_chants) if target_cue_in and target_cue_in.active_chants else set(shared_chants or [])
    target_tight_vocal = target_runway <= 2

    # Universal karaoke composition bounds:
    #   - NEVER exit before at least a Verse+Chorus (or substantial opening Hook) has been sung
    #   - NEVER let a song drag through a 2-minute dead outro (max_out_idx <= last_vocal + 4)
    first_lyric_idx, _, min_out_idx, max_out_idx = vocal_span_bounds(source)
    last_lyric_idx = next((k for k in range(n - 1, -1, -1) if bars[k].lyric_snippet), n - 1)
    last_vocal_idx = last_lyric_idx
    for k in range(last_lyric_idx + 1, min(n, last_lyric_idx + 8)):
        if bars[k].lead_norm >= 0.45 and bars[k].backing_norm >= 0.40 and bars[k].tail_full_db >= -30.0:
            last_vocal_idx = k
        else:
            break
    last_full_vocal_idx = next(
        (k for k in range(last_vocal_idx, first_lyric_idx - 1, -1)
         if bars[k].lyric_snippet and bars[k].backing_norm >= 0.65 and bars[k].tail_full_db >= -34.0),
        last_vocal_idx,
    )
    vocal_span = max(1, last_vocal_idx - first_lyric_idx + 1)

    # Identify the start of the song's FINAL vocal section (so we NEVER cut right before the last verse!)
    last_vocal_sec_start = last_lyric_idx
    last_sec_lbl = bars[last_lyric_idx].section_label
    while last_vocal_sec_start > first_lyric_idx and bars[last_vocal_sec_start - 1].section_label == last_sec_lbl:
        last_vocal_sec_start -= 1

    # Does this track have real primary chant-loop exit bars? (Used to avoid exiting outside a chant loop!)
    track_has_chant_exits = any(
        bars[k].primary_chant_norm >= 0.45
        for k in range(min_out_idx, max_out_idx + 1)
    )

    def _is_repeatable_chant(idx: int) -> bool:
        """True if bar `idx` contains a repeatable vocal/chant hook (e.g. 'told ya, told ya',
        'beez in the trap, be-beez in the trap', 'never over') that can easily carry across a cut.
        NEVER fires mid-Chorus while the chorus continues singing (e.g. Around the World Chorus 3 b87)!"""
        b_loc = bars[idx]
        nxt_loc = bars[idx + 1] if idx + 1 < n else None
        if b_loc.section_kind == "chorus" and not b_loc.section_ends and nxt_loc is not None and nxt_loc.lead_active:
            return False
        lyr = b_loc.lyric_snippet.lower()
        toks = [t.strip(".,!?'\"()") for t in lyr.split() if len(t.strip(".,!?'\"()")) >= 2]
        if len(toks) >= 4 and len(set(toks)) <= max(2, int(len(toks) * 0.55)):
            return True
        if idx > 0 and len(toks) >= 2:
            prev_toks = [t.strip(".,!?'\"()") for t in bars[idx - 1].lyric_snippet.lower().split() if len(t.strip(".,!?'\"()")) >= 2]
            if len(prev_toks) >= 2:
                ov = len(set(toks) & set(prev_toks)) / max(1, len(set(toks) | set(prev_toks)))
                if ov >= 0.55:
                    return True
        return False

    # Precompute local phrase length (bars since last major section start or primary-arp re-entry)
    # so odd-length 6-bar fills (e.g. Sweet Dreams Window/Wall b10..15, b32..37) reset the 4-bar
    # count cleanly instead of letting a stale global phase bless mid-cycle cuts like b65!
    local_phrase_len = [1] * n
    for k in range(n):
        bk = bars[k]
        prev_k = bars[k - 1] if k > 0 else None
        arp_restarted = (prev_k is not None and prev_k.primary_chant_norm < 0.14 and bk.primary_chant_norm >= 0.40)
        if k == 0 or bk.section_starts or arp_restarted:
            local_phrase_len[k] = 1
        else:
            local_phrase_len[k] = local_phrase_len[k - 1] + 1

    # Detect sustained instrumental/solo runs (>= 8 bars of non-lead full backing, e.g. Sweet Dreams
    # 16-bar synth solo b94..109) so we NEVER cut mid-solo — exit PRE-SOLO (bar before it starts)
    # or AFTER the solo finishes!
    mid_solo_idxs: set[int] = set()
    pre_solo_idxs: set[int] = set()
    k = 0
    while k < n:
        if (not bars[k].lead_active and not bars[k].lyric_snippet
                and bars[k].backing_norm >= 0.70 and bars[k].section_kind == "instrumental"):
            j = k
            while (j < n and not bars[j].lead_active and not bars[j].lyric_snippet
                   and bars[j].backing_norm >= 0.70 and bars[j].section_kind == "instrumental"
                   and (j == k or not (bars[j - 1].primary_chant_norm >= 0.40 and bars[j].primary_chant_norm < 0.14)
                        and not (bars[j - 1].primary_chant_norm < 0.14 and bars[j].primary_chant_norm >= 0.40))):
                j += 1
            run_len = j - k
            if run_len >= 8:
                if k > 0:
                    pre_solo_idxs.add(k - 1)
                for m in range(k, j - 1):
                    mid_solo_idxs.add(m)
            k = max(k + 1, j)
        else:
            k += 1

    # Precompute next non-instrumental section kind after each bar's current section
    # so we can enforce Singer-Momentum Protection (never cut inside a verse that launches
    # straight into a pre-chorus, e.g. Wonderwall Verse 3 -> Pre-chorus 2 -> Chorus 2!).
    next_non_inst_kind: list[str] = [""] * n
    for k in range(n):
        cur_lbl = bars[k].section_label
        j = k + 1
        while j < n and bars[j].section_label == cur_lbl:
            j += 1
        while j < n and bars[j].section_kind == "instrumental":
            j += 1
        if j < n:
            next_non_inst_kind[k] = bars[j].section_kind

    # Check if a bounded iconic outro riff follows `last_vocal_idx` (e.g. Wonderwall b83..93):
    # NEVER cut in the middle of an iconic outro riff — exit BEFORE it starts (b72/b82) or AFTER it completes (b93)!
    outro_riff_start: int | None = None
    outro_riff_end: int | None = None
    rk = last_vocal_idx + 1
    while rk < n and bars[rk].backing_norm >= 0.72 and bars[rk].tail_full_db >= -34.0 and not bars[rk].lyric_snippet:
        rk += 1
    if 5 <= (rk - (last_vocal_idx + 1)) <= 14 and rk < n and bars[rk].backing_norm < 0.35:
        outro_riff_start = last_vocal_idx + 1
        outro_riff_end = rk - 1

    # Score every eligible exit bar within [min_out_idx .. max_out_idx]
    candidates: list[tuple[float, int, CueCandidate]] = []
    for i in range(min_out_idx, max_out_idx + 1):
        b = bars[i]
        nxt = bars[i + 1] if i + 1 < n else None
        is_last = (i == max_out_idx) or (i == n - 1) or (nxt is not None and nxt.tail_full_db < -38.0)
        is_vocal_end = (
            (outro_riff_end is not None and i == outro_riff_end)
            or (outro_riff_end is None and last_vocal_idx <= i <= min(n - 1, last_vocal_idx + 3))
            or (outro_riff_end is None and source.harmonic_loop_lock and max(first_lyric_idx, last_full_vocal_idx - 4) <= i <= last_full_vocal_idx)
            or (nxt is not None and nxt.tail_full_db < -38.0 and i >= last_vocal_idx - 2)
        )

        # NEVER interrupt a bounded iconic emotional outro riff OR a sustained instrumental synth solo halfway!
        if outro_riff_start is not None and outro_riff_end is not None and outro_riff_start <= i < outro_riff_end:
            continue
        if i in mid_solo_idxs and not is_vocal_end:
            continue

        # Final orchestral/vocal button resolution bar (e.g. Be a Man b90: holds final "MOOOOON"
        # + final brass/timpani chord for beats 1..3 and stops cleanly on beat 4 — NEVER chop mid-note at b89!)
        is_final_button_bar = (
            i == last_vocal_idx + 1
            and b.backing_norm >= 0.45
            and b.head_full_db >= -26.0
            and i > 0
            and bars[i - 1].lead_tail_db > -20.0
        )

        # HARD NO-FADE-TO-SILENCE GUARD: every exit (including Maximal Out!) must be tight
        # with active energy — NEVER fading out into silence (except an explicit final button hit)!
        if not is_final_button_bar and (b.tail_full_db < -38.0 or (b.backing_norm < 0.30 and b.chant_norm < 0.30)):
            continue

        # Phrase grid alignment for this exit bar (next bar downbeat):
        # Require BOTH local phrase/chant-cycle completion (respecting odd-length 6-bar fills)
        # for mid-section instrumental exits so we NEVER cut 2 bars into a 4-bar arp loop (e.g. Sweet Dreams b65)!
        next_bar_num = b.bar + 1
        loc_len = local_phrase_len[i]
        loc_p4 = (loc_len % 4) == 0
        # Also treat a 3-bar Instrumental immediately following a Chorus-tail bar with a resolving lyric
        # (e.g. ATC b70 "la" + b71..73, NOT a lyricless Chorus bar like Sweet Dreams b64!) as a 4-bar turnaround!
        post_chorus_4b = (
            b.section_kind == "instrumental"
            and loc_len == 3
            and i >= 3
            and bars[i - 3].section_kind == "chorus"
            and bool(bars[i - 3].lyric_snippet)
            and bars[i - 3].vocal_clear_sec >= 1.2
        )
        next_p16 = ((next_bar_num - 1 - source.phrase_phase) % 16) == 0 and (b.section_ends or loc_p4 or b.chant_cycle_end or post_chorus_4b)
        next_p8 = ((next_bar_num - 1 - source.phrase_phase) % 8) == 0 and (b.section_ends or loc_p4 or b.chant_cycle_end or post_chorus_4b)
        next_p4 = (((next_bar_num - 1 - source.phrase_phase) % 4) == 0 and (b.section_ends or loc_p4 or b.chant_cycle_end or post_chorus_4b)) or post_chorus_4b or (
            not source.harmonic_loop_lock and loc_p4 and b.section_kind == "instrumental"
        )
        is_pre_solo = i in pre_solo_idxs

        # Never cut mid-section inside an instrumental turnaround off a 4-bar local chant/arp cycle
        # (unless it's an explicit arp re-entry, post-build drop, section end, pre-solo, post-chorus 4b, or true chant cycle end!)
        if (not b.section_ends and b.section_kind == "instrumental" and not loc_p4 and not b.chant_cycle_end
                and not post_chorus_4b and not is_vocal_end and not is_pre_solo):
            arp_check = (nxt is not None and b.primary_chant_norm < 0.14 and nxt.primary_chant_norm >= 0.40)
            drop_check = (nxt is not None and nxt.low_norm >= 0.88 and (nxt.low_norm - b.low_norm) >= 0.28)
            if not arp_check and not drop_check:
                continue

        # A REAL arp re-entry after a break/fill (e.g. Sweet Dreams 6b Window/Wall b32..37 & b110..115,
        # Blue Monday 6b drum break b113..118, Stronger Chorus 4 "on ya'" break b91) requires either
        # >= 2 consecutive bars with primary chant off, OR non-lead / section-end break — NEVER a
        # 1-bar pulsed chant rest while the lead singer is belting across the barline (e.g. Two Weeks b35/b71/b87,
        # Girls b52 "me Who" -> Chorus 3, Wonderwall b43 Bar 1 of Verse 3)!
        prev_chant_off = (i > 0 and bars[i - 1].primary_chant_norm < 0.14)
        loud_vocal_seam = (
            b.lead_active
            and nxt is not None
            and nxt.lead_active
            and b.lead_tail_db > -20.5
            and nxt.lead_head_db > -20.5
            and not b.section_ends
        )
        arp_returns_next = (
            nxt is not None
            and b.primary_chant_norm < 0.14
            and nxt.primary_chant_norm >= 0.40
            and not loud_vocal_seam
            and (b.section_kind != "verse" or not b.lead_active or b.section_ends)
            and (
                prev_chant_off
                or not b.lead_active
                or b.section_ends
                or b.lead_tail_db <= -21.0
                or nxt.lead_head_db <= -30.0
            )
        )
        # POST-BUILD DROP: catches EVERY snare/riser build turning into a full bass drop
        # (e.g. We Found Love Chorus 1 build b50->b51, Chorus 3 last build b110->b111, Girls b57->b58,
        # Stronger b119->b120) — NEVER a quiet post-chorus bar before a 1-bar instrumental drum fill
        # (e.g. Wonderwall b41 -> b42 Instrumental)!
        bass_drop_next = (
            nxt is not None
            and nxt.section_kind != "instrumental"
            and nxt.low_norm >= 0.88
            and nxt.backing_norm >= 0.86
            and (
                ((nxt.low_norm - b.low_norm) >= 0.28 and b.low_norm <= 0.72 and b.backing_norm >= 0.45)
                or ((nxt.low_norm - b.low_norm) >= 0.45 and b.low_norm <= 0.40 and b.backing_norm >= 0.30 and b.vocal_clear_sec >= 0.50)
            )
            and (b.section_kind != "verse" or not b.lead_active)
        )
        # Real pre-outro exit: ONLY when followed by a bounded iconic outro riff (Wonderwall b82->b83..93)
        # OR a substantial outro section (>= 12 bars before `last_vocal_idx`, e.g. Stronger b107->b135),
        # NOT a 3-bar instrumental tail before `max` (Blue Monday b151->b154)!
        outro_start = (
            b.section_ends
            and nxt is not None
            and (
                (outro_riff_start is not None and i + 1 == outro_riff_start)
                or (nxt.section_kind == "outro" and (last_vocal_idx - i) >= 12)
            )
        )

        # UNIVERSAL SINGER-MOMENTUM PROTECTION GUARD:
        # Once singer momentum restarts into a Pre-Chorus or Chorus ramp, NEVER yank the rug out!
        #   1. Never exit inside or at the end of a `pre-chorus` (steals the chorus payoff!).
        #   2. Never exit right before a `pre-chorus` (e.g. Wonderwall Verse 3 b50 -> Pre-chorus 2!).
        #   3. Never exit inside a `verse` whose next vocal section is a `pre-chorus` (once Verse 3
        #      starts on Wonderwall b43, momentum is committed through Pre-chorus 2 + Chorus 2!).
        #   4. Never exit at the end of a `verse` straight into a `chorus` while singers are in active
        #      momentum (< 2.5s breath on non-harmonic-loop songs, e.g. Gotye b99 -> "BUT YOU DIDN'T...").
        if not is_vocal_end:
            if b.section_kind == "pre-chorus":
                continue
            if nxt is not None and nxt.section_kind == "pre-chorus":
                continue
            if b.section_kind == "verse" and next_non_inst_kind[i] == "pre-chorus":
                continue
            if (b.section_kind == "verse" and nxt is not None and nxt.section_kind == "chorus"
                    and b.vocal_clear_sec < 2.5 and not source.harmonic_loop_lock):
                continue

        # HARD HARMONIC-LOOP GUARD: on songs with a locked repeating chord loop (like Bitter Sweet Symphony's
        # E->Bm7 | D->A), NEVER break a 2-bar chord cycle mid-loop (e.g. b52/b96/b108)!
        if source.harmonic_loop_lock and not next_p4 and not is_vocal_end and not arp_returns_next and not bass_drop_next and not outro_start:
            if ((next_bar_num - 1 - source.phrase_phase) % 2) != 0:
                continue

        # Audio-confirmed downbeat drop (handles 1-second edition timestamp typos, e.g. Two Weeks Chorus 2
        # b71 "Mouth open, you're HIGH" -> b72 monotonic 13 dB vocal decay + real backing drop -> b73 silent head!):
        # Requires BOTH backing AND vocals to drop across `nxt` (never firing mid-verse/mid-chorus
        # where backing stays flat or rises, like Two Weeks b59 or Always Forever b53!).
        nxt2 = bars[i + 2] if i + 2 < n else None
        audio_downbeat_drop = (
            nxt is not None
            and nxt2 is not None
            and b.lead_active
            and b.lead_tail_db > -20.0
            and b.backing_norm >= 0.80
            and (nxt.lead_head_db - nxt.lead_tail_db) >= 10.0
            and nxt.lead_tail_db <= -22.0
            and nxt2.lead_head_db <= -25.0
            and (nxt.head_full_db - nxt.tail_full_db) >= 3.5
            and nxt.backing_norm <= b.backing_norm - 0.08
        )

        # HARD VOCAL-CONTINUITY GUARD: never decapitate a sung word!
        # (Allow ASR word-end overshoot ONLY when the actual vocal stem is truly silent <= -32 dB
        # across the barline, <= -25 dB at an explicit section end, OR an audio-confirmed downbeat drop
        # where `nxt` is pure decaying vocal tail!)
        audio_silent_seam = (
            (b.lead_tail_db <= -32.0 and (nxt is None or nxt.lead_head_db <= -32.0))
            or (b.section_ends and b.lead_tail_db <= -25.0 and (nxt is None or nxt.lead_head_db <= -25.0))
        )
        if i < n - 1 and b.mid_word_cut and not audio_silent_seam and not audio_downbeat_drop:
            continue

        # PRE-FADE OUTRO END (e.g. Always Forever b97 "Christina Yolanda" at bk=0.87 right before
        # backing fades out across b98..100 into bare outro chant!):
        # Always allow exiting right after the final full-energy outro roll-call before the fade!
        pre_fade_outro_end = (
            b.section_kind == "outro"
            and b.backing_norm >= 0.75
            and nxt is not None
            and nxt.backing_norm <= b.backing_norm - 0.18
            and any(bars[k].backing_norm < 0.25 for k in range(i + 1, min(n, i + 4)))
            and not b.mid_word_cut
        )

        # PROPORTIONAL TIME-SAVING / NEVER-CUT-BEFORE-LAST-VERSE RULE:
        # Exits should save meaningful proportional time (velocity). If we aren't saving much
        # before the lyrics finish (e.g. Blue Monday b138/b141 right before final verse b142..151,
        # Around the World b87 right inside Chorus 3, Sweet Dreams b129/b137), don't interrupt
        # singers — let the vocals finish to `max`!
        # Exempt: actual vocal-end (`max`), explicit `outro_start` (all verses done, e.g. Wonderwall b82
        # / Stronger b107), pre-fade outro end (Always Forever b97 after "Yolanda"), outro repeatable chant
        # (Stronger b111), and final post-build drop with no new verse ahead (We Found Love b110).
        bars_saved = last_vocal_idx - i
        has_future_verse = any(
            bars[k].section_kind == "verse" and bars[k].lyric_snippet
            for k in range(i + 1, last_lyric_idx + 1)
        )
        is_final_post_build = bass_drop_next and not has_future_verse
        is_outro_repeatable = (b.section_kind == "outro" and _is_repeatable_chant(i))
        min_velocity_save = max(16, int(round(0.22 * vocal_span)))
        if (not is_vocal_end and not outro_start and not pre_fade_outro_end and not is_final_post_build and not is_outro_repeatable
                and vocal_span >= 45):
            if bars_saved < min_velocity_save:
                continue
            if (i < last_vocal_sec_start
                    and bars[last_vocal_sec_start].section_kind in ("verse", "vocal", "refrain")
                    and bars_saved < max(24, int(round(0.28 * vocal_span)))):
                continue

        # Don't cut halfway through an isolated short vocal/bridge bar that's neither the end of the
        # previous section nor a real breathing turnaround (e.g. a 1-bar vocal transition bar).
        pickup_only_bar = bool(b.pickup_word and b.lyric_snippet.strip() == b.pickup_word.strip())
        # A bar whose tail audio is ONLY a muted pickup for `bar + 1` is vocally CLEAR at the cut:
        #   - At a section end (`b.section_ends`, e.g. Girls b65 "It's", Beez b14/b30/b50/b62 "Man, I'm",
        #     Bitter Sweet b69 "No" / b121 "Ever"): 1-2 word pickup with >= 0.15s clearance.
        #   - Mid-section (e.g. Bitter Sweet b41 "No" 4.45s, b51 2.43s): require >= 1.5s lyric-free tail
        #     (NEVER exempting mid-verse pickups like Blue Monday b126 "And I" or mid-chorus Girls b64!).
        clean_pickup_bar = bool(
            (b.section_ends and b.pickup_word and b.vocal_clear_sec >= 0.15)
            or (b.pickup_word and len(b.pickup_word.split()) == 1 and b.vocal_clear_sec >= 1.50)
            or (not b.pickup_word and b.vocal_clear_sec >= 1.50 and not b.mid_word_cut and not b.mid_line_cut)
        )
        before_verse = (
            b.section_ends
            and nxt is not None
            and nxt.section_kind == "verse"
        )
        chorus_before_verse = before_verse and b.section_kind == "chorus"
        # On harmonic-loop songs where the lyric section started 1 bar early on a pickup (e.g. Bitter Sweet b69/b121),
        # reward resolved 4/8/16-bar downbeats ONLY when vocals are genuinely clear (NEVER bypassing vocal guards!).
        harmonic_phrase_resolve = (
            source.harmonic_loop_lock
            and next_p4
            and not b.mid_line_cut
            and (b.vocal_clear_sec >= 0.35 or clean_pickup_bar or not b.lead_active)
            and (b.section_ends or (i > 0 and bars[i - 1].section_ends) or next_p8 or next_p16)
        )
        repeatable_chant = _is_repeatable_chant(i) and (b.chant_norm >= 0.35 or not b.lead_active)

        # ABSOLUTE HARD VOCAL-CONTINUITY GUARDS (NEVER bypassed by harmonic_loop_lock!):
        # 1. Never cut mid-sentence with < 250ms silence (unless audio is truly silent across the seam
        #    or audio-confirmed downbeat drop where `nxt` is pure decaying tail).
        if not is_last and b.mid_line_cut and b.vocal_clear_sec < 0.25 and not audio_silent_seam and not (before_verse or bass_drop_next or arp_returns_next or outro_start or audio_downbeat_drop):
            continue

        # DOWNBEAT DROP BEFORE NEXT VERSE ("high" syllable drop-out principle):
        # When bar `b` ends cleanly on a final vocal syllable AND `nxt` (b+1) has NO new lyrics starting
        # while the backing/drums collapse across `nxt` (e.g. Two Weeks b39 & b71 "Mouth open, you're HIGH"
        # -> b40/b72 dying tail -> b41/b73 beatless/quiet head before next verse!),
        # EXIT RIGHT ON THE DOWNBEAT SYLLABLE (`b`), NOT AFTER THE DYING EMPTY BAR `b+1`!
        nxt_only_echo = (
            nxt is not None
            and (
                not nxt.lyric_snippet
                or (
                    bool(b.lyric_snippet)
                    and nxt.lyric_snippet.strip().lower() == b.lyric_snippet.strip().split()[-1].lower()
                )
            )
        )
        nxt_drops_energy = (
            nxt is not None
            and (
                (nxt.head_full_db - nxt.tail_full_db) >= 6.0
                or (nxt2 is not None and nxt2.low_norm <= b.low_norm - 0.25 and nxt2.backing_norm <= b.backing_norm - 0.20)
            )
        )
        downbeat_drop_exit = audio_downbeat_drop or (
            bool(b.lyric_snippet)
            and not b.mid_word_cut
            and not b.mid_line_cut
            and nxt_only_echo
            and nxt_drops_energy
            and b.backing_norm >= 0.60
        )

        # 2. Never cut straight through loud continuous singing across a barline (e.g. Bitter Sweet b73/b81,
        # Two Weeks b27/b51/b83)! Exempt only bars whose tail audio is an erased 1-2 word pickup,
        # explicit post-build drops, arp re-entries, outro starts, downbeat-drop exits, or final vocal ends.
        if (not is_last and not is_vocal_end and not clean_pickup_bar
                and b.lead_active and nxt is not None and nxt.lead_active
                and b.lead_tail_db > -20.5 and nxt.lead_head_db > -20.5
                and not bass_drop_next and not arp_returns_next and not outro_start and not downbeat_drop_exit):
            continue

        rest_a = _trailing_vocal_rest_bars(source, i)
        breath = round(rest_a + target_runway, 2)

        # Check chant activity in the last 2 bars before exit
        out_chants = _window_chants(bars, max(0, i - 1), count=2)
        direct_chant_match = sorted(set(out_chants) & target_in_chants) if target_in_chants else []
        recent_chant = any(bars[k].chant_active for k in range(max(0, i - 1), i + 1))
        chant_bridge = bool(direct_chant_match or (recent_chant and (b.chant_cycle_end or target_chant_in or bool(shared_chants))))

        # Compute Vocal Continuity score (0..100) for this specific (Out_A -> In_B) seam
        vc = 62.0
        if b.vocal_clear_sec >= 0.45:
            vc += 14.0
        elif b.vocal_clear_sec >= 0.20:
            vc += 8.0
        elif b.lead_tail_db > -24.0 and not is_last and not clean_pickup_bar:
            vc -= 16.0

        # Breath window conditioning on B's Cue-In
        if 2.0 <= breath <= 8.5:
            vc += 16.0
        elif 8.5 < breath <= 16.0 and direct_chant_match:
            vc += 12.0
        elif 1.0 <= breath < 2.0:
            vc += 4.0
        elif breath < 1.0 and not bass_drop_next:
            vc -= 22.0
        elif bass_drop_next and not b.lyric_snippet:
            vc += 18.0
        elif breath > 14.0:
            vc -= 8.0

        if direct_chant_match:
            vc += 12.0
        elif recent_chant:
            vc += 6.0
        if b.chant_cycle_end and recent_chant:
            vc += 6.0
        if b.section_ends:
            vc += 6.0
        vc = round(max(5.0, min(100.0, vc)), 1)

        # Base structural musicality score
        score = 40.0 + 0.35 * vc
        reasons: list[str] = []

        # Section resolution, pre-verse substitution, post-build drop, repeatable chant, outro start, & vocal-ending bonuses
        if is_vocal_end and not b.mid_word_cut:
            score += 48.0
            reasons.append("tight full-song end" + (" after complete outro riff" if outro_riff_end == i else " right after final vocals"))
        elif bass_drop_next:
            score += 88.0
            reasons.append(f"post-build drop splice right before bar {nxt.bar}")
        elif pre_fade_outro_end:
            score += 86.0
            reasons.append(f"after final full-energy {b.section_label} hook (before bare-chant fade)")
        elif downbeat_drop_exit:
            score += 82.0
            reasons.append(f"downbeat drop right on final syllable before bar {nxt.bar} breakdown")
        elif outro_start:
            score += 42.0
            reasons.append(f"beginning of {nxt.section_label} (before outro riff)")
        elif is_pre_solo:
            score += 46.0
            reasons.append("pre-solo exit (right before instrumental solo)")
        elif arp_returns_next:
            # Crisp vocal-drop break right before a mushy post-hook/instrumental tail
            # (e.g. Stronger Chorus 2 b39 "on ya'" before b40..43 & Chorus 4 b91 "on ya'" before b92..95):
            # exit right on the crisp break instead of riding through the mushy transition bars!
            crisp_break_before_tail = (
                nxt is not None
                and nxt.lead_head_db <= -35.0
                and b.backing_norm <= 0.80
                and b.lead_active
            )
            score += 84.0 if crisp_break_before_tail else 32.0
            reasons.append(
                f"crisp vocal-drop break before bar {nxt.bar} (avoids mushy tail)"
                if crisp_break_before_tail
                else f"break right before arp returns at bar {nxt.bar}"
            )
        elif chorus_before_verse and target_runway <= 4:
            score += 38.0
            reasons.append(f"after {b.section_label} · substitute B where {nxt.section_label} starts")
        elif before_verse and target_runway <= 4:
            score += 32.0
            reasons.append(f"right before {nxt.section_label}")
        elif chorus_before_verse:
            score += 30.0
            reasons.append(f"end of {b.section_label} right before {nxt.section_label}")
        elif before_verse:
            score += 24.0
            reasons.append(f"end of {b.section_label} right before {nxt.section_label}")
        elif b.section_ends and b.section_kind == "chorus":
            score += 24.0
            reasons.append(f"after {b.section_label}")
        elif b.section_ends and b.section_kind in ("verse", "bridge", "refrain"):
            score += 12.0
            reasons.append(f"end of {b.section_label}")
        elif b.section_ends and b.section_kind == "instrumental":
            score += 13.0
            reasons.append("end of instrumental turnaround")
        elif harmonic_phrase_resolve:
            score += 28.0 if (next_p16 or next_p8) else 20.0
            reasons.append(f"{'16-bar' if next_p16 else '8-bar' if next_p8 else '4-bar'} harmonic phrase resolution")
        elif b.section_kind == "outro" and (b.phrase_aligned_4 or is_last):
            score += 12.0
            reasons.append("outro resolution")
        elif is_last:
            score += 14.0
            reasons.append("end of vocal section")

        # REPEATABLE CHANT CARRY BONUS (e.g. Stronger "told ya', told ya'" b108..111, Beez hook, La La La!)
        if repeatable_chant and not is_vocal_end:
            nxt_same = (nxt is not None and _is_repeatable_chant(i + 1))
            if not nxt_same:
                score += 34.0
                reasons.append("repeatable chant loop carries into next song")
            elif b.phrase_aligned_4:
                score += 18.0
                reasons.append("repeatable chant cycle carries into next song")
            else:
                score += 8.0

        # STAY INSIDE ACTIVE CHANT LOOP & FINISH THE CHANT CYCLE RULE:
        if track_has_chant_exits and not is_vocal_end and not arp_returns_next and not outro_start and not bass_drop_next:
            if b.primary_chant_norm >= 0.45 and b.chant_tail_db > -36.0:
                score += 16.0
                if source.chant_period >= 4 and not b.chant_cycle_end and not is_pre_solo and not chorus_before_verse:
                    # Don't cut halfway through an active 4-bar chant loop (e.g. Blue Monday b106 pos 2/4; wait for b108 pos 4/4!)
                    score -= 34.0
                elif source.chant_period >= 4 and b.chant_cycle_end:
                    score += 18.0
            elif b.primary_chant_norm < 0.25 and not repeatable_chant:
                score -= 32.0

        # Phrase grid lock (exit lands on next bar's 4/8/16-bar structural downbeat!)
        if next_p16:
            score += 20.0
            if not any("16-bar" in r for r in reasons):
                reasons.append("16-bar phrase boundary")
        elif next_p8:
            score += 14.0
        elif next_p4:
            score += 10.0
        elif source.harmonic_loop_lock and not is_vocal_end and not bass_drop_next and not outro_start and not arp_returns_next:
            score -= 38.0

        # Strategy-specific emphasis
        if strategy_id == "chant_bridge":
            if direct_chant_match:
                score += 28.0
                reasons.append(f"carries {', '.join(direct_chant_match[:2])} into B")
            elif target_in_chants:
                score -= 12.0
            if recent_chant and b.chant_cycle_end:
                score += 14.0
                reasons.append(f"clean {source.chant_period}-bar chant cycle exit")
            elif recent_chant:
                score += 6.0
                reasons.append("chant active into cut")
            if 2.0 <= breath <= 14.0:
                score += 6.0

        elif strategy_id == "vocal_breath":
            if target_tight_vocal:
                if rest_a >= 1.8:
                    score += 28.0
                    reasons.append(f"{rest_a:.1f}b turnaround cushions B's tight vocal in")
                else:
                    score -= 55.0
            else:
                if 0.35 <= b.vocal_clear_sec and b.section_ends:
                    score += 18.0
                    reasons.append(f"tight hook exit into B's {target_runway}b open runway")
            if 2.5 <= breath <= 8.0:
                score += 10.0

        elif strategy_id == "quick_hit":
            if next_p4:
                score += 10.0
            if b.section_ends or (not b.lead_active and rest_a >= 1.0):
                score += 12.0
                if not reasons:
                    reasons.append(f"clean {b.section_label} turnaround")
            if recent_chant:
                score += 8.0

        elif strategy_id == "energy_drop":
            score += 28.0 * max(0.0, b.novelty_out)
            if bass_drop_next:
                score += 24.0
                reasons.append(f"snare build -> bass drop splice at b{nxt.bar}")
            if b.novelty_out >= 0.16:
                reasons.append(f"energy drop (-{b.novelty_out:.2f})")
            if nxt and nxt.low_norm < 0.25 and b.low_norm >= 0.35:
                score += 12.0
                reasons.append("drum/bass breakdown ahead")
            elif is_last or b.section_kind == "outro":
                score += 10.0

        elif strategy_id == "phrase_snap":
            if b.backing_norm >= 0.45 and b.section_kind == "chorus" and b.section_ends:
                score += 22.0
                reasons.append(f"peak {b.section_label} snap")
            elif b.backing_norm >= 0.45 and next_p8:
                score += 14.0
                reasons.append("8-bar high-energy phrase snap")
            if next_p8:
                score += 8.0

        elif strategy_id == "arp_reentry":
            # Detect exact compositional splice downbeats (using the guarded `arp_returns_next` above!):
            #   - primary arp/chant re-entry after fill/break (Sweet Dreams b37/b115, Blue Monday b118)
            #   - verse-substitution cut right before A's next verse when B starts promptly (Girls b65 -> Stronger)
            #   - snare-build -> bass-drop splice (Girls Chorus 3 b57 -> b58)
            if arp_returns_next:
                score += 68.0
                reasons.append(f"arp returns at bar {nxt.bar} after {b.section_label}/fill")
            elif chorus_before_verse and target_runway <= 4:
                score += 54.0
                reasons.append(f"B enters where {nxt.section_label} would start")
            elif bass_drop_next:
                score += 46.0
                reasons.append(f"build -> bass drop splice at bar {nxt.bar}")
            elif chorus_before_verse:
                score += 42.0
                reasons.append(f"end of {b.section_label} right before {nxt.section_label}")
            elif b.primary_chant_norm >= 0.40 and nxt is not None and nxt.lead_active and not b.lead_active:
                score += 22.0
                reasons.append("end of returning arp phrase before next chorus")
            elif b.section_ends and not b.lead_active:
                score += 12.0
                reasons.append(f"clean post-{b.section_label} downbeat")
            if direct_chant_match or (nxt is not None and bool(set(nxt.active_chants) & target_in_chants)):
                score += 12.0
                reasons.append("arp/chant handoff into B")

        # Post-chorus backing fade detection: if exiting at the end of a non-lead instrumental
        # turnaround (2..8 bars) right after a Chorus while the vocoded arp/chant stays strong
        # (e.g. Around the World b31..37 after Chorus 1 or b70..73 after Chorus 2!), fade backing
        # right after the chorus ends and carry pure vocoded arp continuously into the transition!
        # Prefer the first completed 4-bar structural turnaround (e.g. ATC b73, NOT off-grid no-man's-land b76!).
        backing_fade_bars = 0
        eff_no_lead = (not b.lead_active) or pickup_only_bar
        if eff_no_lead and b.chant_norm >= 0.35:
            k = i
            while k > 0 and (i - k) < 8 and (not bars[k].lead_active or (k == i and pickup_only_bar)) and bars[k].chant_norm >= 0.35:
                k -= 1
            run_len = i - k
            # Include a chorus-ending tail bar (e.g. ATC b70 "la" with clr >= 1.2s) in the 4-bar turnaround length
            if run_len >= 2 and bars[k].section_kind == "chorus":
                eff_run = run_len + (1 if bars[k].vocal_clear_sec >= 1.2 else 0)
                backing_fade_bars = eff_run
                if next_p4 and eff_run == 4:
                    # Exact 4-bar structural post-chorus turnaround (e.g. ATC b70..73) — best before no-man's-land!
                    score += 68.0
                    reasons.append(f"4-bar structural fade after {bars[k].section_label} (pure arp into cut)")
                elif next_p4 or b.section_ends:
                    score += 18.0 if eff_run <= 6 else 8.0
                    reasons.append(f"fade backing after {bars[k].section_label} ({eff_run}b pure arp into cut)")
                elif not arp_returns_next:
                    # Off-grid mid-turnaround bar (e.g. ATC b76 bar 7 of 8) — penalize so structural b73/b77 wins!
                    score -= 22.0
        if backing_fade_bars == 0 and (strategy_id == "arp_reentry" or (b.chant_norm >= 0.35 and eff_no_lead)):
            backing_fade_bars = 2

        # Continuous-arp exit bonus: reward exits where the arp is active right into the cut
        # so song-to-song arps stay continuous without silent gaps!
        if b.chant_norm >= 0.35 and b.chant_tail_db > -36.0:
            score += 10.0

        if not reasons:
            reasons.append(f"bar {b.bar} ({b.section_label}) · {breath:.1f}b vocal breath")

        cand = CueCandidate(
            kind="out",
            slot="main",
            bar=b.bar,
            time_sec=round(b.wav_end, 3),
            score=round(max(1.0, min(100.0, score)), 1),
            vocal_continuity=vc,
            chant_bridge=chant_bridge,
            section_label=b.section_label,
            lyric_context=_lyric_context_near(source, i, direction=-1),
            runway_bars=target_runway,
            breath_bars=breath,
            active_chants=out_chants,
            reason=" · ".join(reasons[:3]),
            backing_fade_bars=backing_fade_bars,
        )
        # Sort by UNCLAMPED raw score so arp re-entries beat generic 100-capped bars!
        candidates.append((score, i, cand))

    if not candidates:
        b = bars[-1]
        c = CueCandidate("out", "ride", b.bar, b.wav_end, 70.0, 80.0, b.chant_active, b.section_label, _lyric_context_near(source, n - 1, -1), target_runway, float(target_runway), "End of track")
        return [c], "ride", 35.0, n

    # FRONT-LOADED VELOCITY BUCKETS within [min_out_idx .. max_out_idx]:
    # More short outs near the start (where cutting saves real proportional time / velocity),
    # fewer as we approach the end, until the lyrics are really over (`max`).
    # Any late slot past ~78% is ONLY populated if an explicit `outro_start` (Wonderwall b82,
    # Stronger b107) or final post-build drop (We Found Love b110) qualified there!
    win_len = max(1, max_out_idx - min_out_idx + 1)
    if win_len <= 44:
        buckets = [
            ("early", 0.00, 0.45),
            ("max",   0.45, 1.01),
        ]
    elif win_len <= 80:
        buckets = [
            ("early", 0.00, 0.24),
            ("mid",   0.24, 0.56),
            ("main",  0.56, 0.92),  # Only populated if proportional-save or outro_start survived!
            ("max",   0.80, 1.01),
        ]
    else:
        buckets = [
            ("early", 0.00, 0.28),
            ("mid",   0.28, 0.55),
            ("main",  0.55, 0.78),
            ("outro", 0.78, 0.95),  # Strictly explicit outro_start or final post-build drop!
            ("max",   0.82, 1.01),
        ]

    ladder: list[CueCandidate] = []
    min_sep = 6 if strategy_id == "quick_hit" else 8
    for slot, lo_f, hi_f in buckets:
        lo_i = min_out_idx + int(win_len * lo_f)
        hi_i = min(max_out_idx + 1, max(lo_i + 1, min_out_idx + int(math.ceil(win_len * hi_f))))
        in_bucket = [t for t in candidates if lo_i <= t[1] < hi_i]
        if slot == "max":
            # Maximal Out: pick the LATEST tight, non-fading bar right at/after final vocals,
            # preferring a completed 4-bar chant cycle right after final lyrics (e.g. Blue Monday b154
            # pos 4/4 instead of b155 pos 1/4 of a new loop) when no bounded outro riff dictates the end!
            near_end = [t for t in candidates if t[1] >= max(lo_i, last_vocal_idx - 2)]
            pool = near_end if near_end else in_bucket
            if (track_has_chant_exits and source.chant_period >= 4 and outro_riff_end is None
                    and any(t[1] >= last_vocal_idx and bars[t[1]].chant_cycle_end for t in pool)):
                pool.sort(key=lambda t: (not (t[1] >= last_vocal_idx and bars[t[1]].chant_cycle_end), -t[1], -t[0]))
            else:
                pool.sort(key=lambda t: (-t[1], -t[0]))
            in_bucket = pool
        elif slot == "outro":
            # Only populate this late slot for genuine outro-starts (all verses finished),
            # pre-fade full-energy outro ends (Always Forever b97 after "Yolanda"), or final post-build drops!
            in_bucket = [
                t for t in in_bucket
                if (t[1] < last_vocal_idx - 1)
                and (
                    "post-build drop" in t[2].reason
                    or "beginning of " in t[2].reason
                    or "before bare-chant fade" in t[2].reason
                    or (bars[t[1]].section_ends and t[1] + 1 < n and bars[t[1] + 1].section_kind == "outro")
                    or (outro_riff_start is not None and t[1] + 1 == outro_riff_start)
                )
            ]
            in_bucket.sort(key=lambda t: (-t[0], t[1]))
        else:
            # Non-max buckets must NEVER steal the vocal-end bar AND must NEVER force a low-scoring
            # mid-chorus/mid-verse cut (score < 62, e.g. Around the World b87 at score=47!) into a slot!
            # Allow clean Chorus-end exits down to 54 (e.g. Be a Man Chorus 1 end b54 at score=55).
            in_bucket = [
                t for t in in_bucket
                if (t[2].score >= 62.0 or (bars[t[1]].section_ends and bars[t[1]].section_kind == "chorus" and t[2].score >= 54.0))
                and (
                    t[1] < last_vocal_idx - 1
                    or "before bare-chant fade" in t[2].reason
                    or (outro_riff_start is not None and t[1] + 1 == outro_riff_start)
                    or (bars[t[1]].section_ends and t[1] + 1 < n and bars[t[1] + 1].section_kind == "outro" and (last_vocal_idx - t[1]) >= 12)
                )
            ]
            in_bucket.sort(key=lambda t: (-t[0], t[1]))
        chosen = None
        for _, idx, c in in_bucket:
            req_sep = 3 if (slot == "max" and ladder and "before bare-chant fade" in ladder[-1].reason) else min_sep
            if all(abs(c.bar - prev.bar) >= req_sep for prev in ladder):
                chosen = c
                break
        if chosen is not None:
            chosen.slot = slot if slot != "outro" else ("main" if not any(x.slot == "main" for x in ladder) else "late")
            ladder.append(chosen)

    # GUARANTEE a tight Maximal Out (`max`) at the end of EVERY song!
    if not any(c.slot == "max" for c in ladder):
        end_pool = sorted(
            [t for t in candidates if t[1] >= max(min_out_idx, last_vocal_idx - 2)],
            key=lambda t: (t[1] < last_vocal_idx, -t[1], -t[0]),
        )
        if not end_pool:
            end_pool = sorted(candidates, key=lambda t: (-t[1], -t[0]))
        if end_pool:
            max_c = end_pool[0][2]
            if all(abs(max_c.bar - p.bar) >= 4 for p in ladder):
                max_c.slot = "max"
                ladder.append(max_c)
            elif ladder:
                ladder[-1].slot = "max"

    if not ladder:
        candidates.sort(key=lambda t: (-t[0], t[1]))
        top = candidates[0][2]
        top.slot = "max"
        ladder.append(top)

    ladder.sort(key=lambda c: c.bar)

    # When a crisp vocal-drop break (e.g. Stronger Chorus 2 b39 "on ya'", Chorus 3 b67 "on ya'")
    # beats a clean post-chorus section-end 4 bars later (b43, b71), keep BOTH selectable on the
    # ladder so the operator can either exit crisply on the vocal drop or ride the 4-bar chorus tail!
    if strategy_id in ("chant_bridge", "arp_reentry", "quick_hit"):
        cand_by_bar = {c.bar: (sc, idx, c) for sc, idx, c in candidates}
        extras: list[CueCandidate] = []
        for chosen_c in list(ladder):
            if "crisp vocal-drop break" in chosen_c.reason and chosen_c.slot in ("early", "mid"):
                pair_bar = chosen_c.bar + 4
                if pair_bar in cand_by_bar and all(abs(pair_bar - p.bar) >= 4 for p in ladder) and all(p.bar != pair_bar for p in extras):
                    _, p_idx, p_cand = cand_by_bar[pair_bar]
                    pb = bars[p_idx]
                    if pb.section_ends and pb.section_kind in ("chorus", "instrumental") and p_cand.score >= 70.0:
                        p_cand.slot = f"{chosen_c.slot}+"
                        extras.append(p_cand)
        if extras:
            ladder.extend(extras)
            ladder.sort(key=lambda c: c.bar)

    # For quick_hit, add extra high-scoring EARLY/MID short outs (in the first 60% where exits save
    # real velocity!) — never cluttering the final quarter right before the end!
    if strategy_id == "quick_hit" and len(ladder) < 5:
        front_cutoff = min_out_idx + int(win_len * 0.62)
        candidates_sorted = sorted(
            [t for t in candidates if t[1] <= front_cutoff],
            key=lambda t: (-t[0], t[1]),
        )
        for _, idx, c in candidates_sorted:
            if c.score >= 70.0 and all(abs(c.bar - p.bar) >= 10 for p in ladder):
                c.slot = "alt"
                ladder.append(c)
                if len(ladder) >= 5:
                    break
        ladder.sort(key=lambda c: c.bar)
        # Relabel cleanly in order, ALWAYS preserving final slot as "max"!
        mid_names = ["early", "mid", "main", "late"]
        for k, c in enumerate(ladder[:-1]):
            c.slot = mid_names[min(k, len(mid_names) - 1)]
        ladder[-1].slot = "max"

    # Default slot per strategy
    slots = [c.slot for c in ladder]
    if strategy_id in ("quick_hit", "arp_reentry"):
        default_slot = "early" if "early" in slots else slots[0]
    elif strategy_id == "vocal_breath" and target_tight_vocal:
        breath_ok = [c for c in ladder if c.breath_bars >= 2.0 and c.slot != "max"]
        if breath_ok:
            default_slot = breath_ok[-1].slot
        elif "main" in slots:
            default_slot = "main"
        elif "mid" in slots:
            default_slot = "mid"
        else:
            default_slot = slots[0]
    elif "main" in slots:
        default_slot = "main"
    elif "mid" in slots:
        default_slot = "mid"
    elif len(slots) >= 2:
        default_slot = slots[-1] if n <= 48 else slots[0]
    else:
        default_slot = slots[0]

    # Compute Song Malleability Score (0..100) and worst-case wait in bars
    all_safe_bars = sorted({c[2].bar for c in candidates if c[0] >= 65.0} | {c.bar for c in ladder})
    prev_bar = 1
    gaps: list[int] = []
    for gb in all_safe_bars:
        gaps.append(gb - prev_bar)
        prev_bar = gb
    if prev_bar < bars[-1].bar:
        gaps.append(bars[-1].bar - prev_bar)
    max_wait = max(gaps) if gaps else n

    ladder_coverage = min(1.0, len(ladder) / (4.0 if n > 48 else 2.0))
    chant_cov = sum(1 for c in ladder if c.chant_bridge) / max(1, len(ladder))
    avg_vc = sum(c.vocal_continuity for c in ladder) / max(1, len(ladder))
    wait_score = max(0.0, min(1.0, 1.0 - max(0, max_wait - 16) / 48.0))
    malleability = round(
        100.0 * (0.35 * ladder_coverage + 0.30 * wait_score + 0.20 * (avg_vc / 100.0) + 0.15 * chant_cov),
        1,
    )

    return ladder, default_slot, malleability, max_wait


def recommend_transition_style(
    source: TrackAnalysis,
    target: TrackAnalysis,
    strategy_id: str,
    bpm_pct: float | None,
    tempo_rel: str,
    shared_chants: list[str],
    default_out: CueCandidate,
    cue_in: CueCandidate,
) -> str:
    """Choose the most musical non-muddy transition execution style for (A -> B).

    Prioritizes continuous song-to-song vocoded arps (drum_fade_arp_cut / chant_carry / clean_cut)
    and reserves space_cut (2-beat silence pocket) strictly for dramatic energy_drop resets
    without continuous arp handoff.
    """
    if source.node_id == "blue_monday" and target.node_id == "around_the_world":
        return "kylie_forever_rio_bridge"
    if source.node_id == "stronger" and target.node_id == "doin_it_right":
        # Start the dry, untuned "Doin' It Right" chant 4 measures before Stronger ends so singers
        # lock in — tuning / Daft Punk vocoder stays OFF until Doin' It Right starts on Beat 1!
        return "next_chant_call_in"
    if source.node_id == "die_hard" and target.node_id == "strange_days_rhrn":
        return "clean_cut"
    if source.node_id == "strange_days_rhrn" and target.node_id == "sweet_dreams":
        return "clean_cut"
    if source.node_id == "wonderwall" and target.node_id == "long_drive":
        return "clean_cut"
    if source.node_id == "global_deejays" and target.node_id == "always_forever_freek":
        # Spacious breath -> 4 exact measures of UNVOCODED 'booty booty booty' -> vocode & start Always Forever!
        return "booty_dry_to_vocoded"
    if (source.node_id, target.node_id) in (
        ("long_drive", "two_weeks"),
        ("two_weeks", "all_of_the_lights"),
        ("no_scrubs", "we_found_love"),
        ("always_forever_freek", "cloud_atlas"),
        ("cloud_atlas", "last_song_card"),
    ):
        return "spacious_silence"
    if source.node_id == "all_of_the_lights" and target.node_id == "no_scrubs":
        # RULE RECORDED (2027-01-01): NEVER leave > 1 beat of silence between AOTL piano outro and No Scrubs!
        return "clean_cut"
    if source.node_id == "we_found_love" and target.node_id == "global_deejays":
        # Exact BPM-locked meow dance handoff (128 -> 130.4 BPM) — NO dead silence gap!
        return "short_blend"
    if source.node_id == "be_a_man" and target.node_id == "teardrop":
        # Let Be a Man breathe out before Teardrop's epic Massive Attack heartbeat intro (bar 2):
        # never rush fast dry Soulja Boy over Mulan — let the harpsichord/Soulja Boy fade in naturally!
        return "space_cut"
    if source.node_id == "teardrop" and target.node_id == "all_of_the_lights":
        return "chant_ramp_shout_drop"
    if source.node_id == "all_of_the_lights" and target.node_id == "stronger":
        return "work_it_hihat_surprise"
    if default_out.backing_fade_bars >= 3:
        return "drum_fade_arp_cut"
    # Carry unvocoded/crowd closing chant forward across Song B's open intro runway
    # (e.g. Right Here, Right Now bars 34..41 "Right here, right now" -> Sweet Dreams b2..9 up to Window/Wall b10!)
    out_bf = source.bar_by_num(default_out.bar)
    if (out_bf is not None and out_bf.lead_active and out_bf.primary_chant_norm < 0.14
            and cue_in.runway_bars >= 6 and (bpm_pct is None or bpm_pct <= 6.0)):
        return "carry_prev_chant"
    if target.chants and ("post-build" in default_out.reason.lower() or "bass drop" in default_out.reason.lower()):
        return "next_chant_call_in"
    # Songs that open directly on a signature chant (e.g. Kanye Stronger's 4x Daft Punk HBFS intro)
    # should project that chant into the outgoing bars of the previous song when the chant isn't already shared!
    in_bf = target.bar_by_num(cue_in.bar)
    if (in_bf is not None and in_bf.primary_chant_norm >= 0.45 and cue_in.runway_bars >= 4
            and not shared_chants and not (out_bf is not None and out_bf.primary_chant_norm >= 0.45)):
        return "next_chant_call_in"
    if strategy_id == "arp_reentry":
        return "drum_fade_arp_cut"
    if strategy_id == "energy_drop":
        return "space_cut" if (bpm_pct or 0) > 15.0 else "drum_fade_arp_cut"
    if strategy_id == "phrase_snap":
        return "clean_cut"
    if strategy_id == "chant_bridge":
        if default_out.chant_bridge or shared_chants:
            return "chant_carry"
        return "clean_cut"
    # Only use space_cut on extreme tempo jumps when there is NO continuous arp to bridge across
    if bpm_pct is not None and bpm_pct > 24.0 and not default_out.chant_bridge and not cue_in.chant_bridge:
        return "space_cut"
    if default_out.chant_bridge and (bpm_pct is None or bpm_pct <= 14.0):
        return "chant_carry"
    return "clean_cut"


def find_chant_switch_moments(
    source: TrackAnalysis,
    target: TrackAnalysis,
    out_cue: CueCandidate,
    in_cue: CueCandidate,
) -> list[dict[str, Any]]:
    """Find dedicated in/out moments for switching vocoded arp-chants (separate from song cuts!).

    Rules for arp-chant switches:
      1. 4 bars before Song A's Cue-Out (pre-out tease so the new chant carries across the cut).
      2. 4 bars after Song B's Cue-In (post-in swap once the room locks onto Song B's groove).
      3. Nearest clean instrumental break or mood shift (where switching gets the audience's
         attention without competing with active lead vocals!).
    """
    out_chants = out_cue.active_chants or ([source.mic_chants["B"]] if "B" in source.mic_chants else source.chants[:1])
    in_chants = in_cue.active_chants or ([target.mic_chants["B"]] if "B" in target.mic_chants else target.chants[:1])
    new_chant = next((c for c in in_chants if c not in out_chants), (in_chants[0] if in_chants else ""))
    moments: list[dict[str, Any]] = []

    def _window_clear(track: TrackAnalysis, start_idx: int, width: int = 4) -> tuple[bool, bool, str]:
        sl = track.bars[start_idx:min(len(track.bars), start_idx + width)]
        if not sl:
            return False, False, ""
        lead_bars = sum(1 for x in sl if x.lead_active or x.lyric_snippet)
        clear = lead_bars == 0
        mostly_clear = lead_bars <= 1
        mood_shift = any(x.section_starts or abs(x.novelty_in) >= 0.22 or abs(x.novelty_out) >= 0.22 for x in sl[:2])
        reason = "instrumental break (zero vocal competition)" if clear else ("low vocal competition" if mostly_clear else "active lead vocal (competes)")
        if mood_shift:
            reason += " · mood shift"
        return clear, mostly_clear, reason

    # 0. Early Chant Tease on Song A: when Song A and Song B use different signature chants
    #    (e.g. Wonderwall -> Two Weeks), bring in Song B's chant EARLY on Song A's first Chorus /
    #    groove lift (e.g. "Because maybe" bar 33!) so singers lock into the rhythm before the cut!
    out_idx = source.bar_index(out_cue.bar)
    shared_out_in = set(out_chants) & set(in_chants)
    if new_chant and not shared_out_in:
        first_ch_idx = next(
            (k for k in range(4, max(4, out_idx - 7))
             if source.bars[k].section_kind == "chorus" and source.bars[k].section_starts),
            None,
        )
        if first_ch_idx is not None:
            cb = source.bars[first_ch_idx]
            lyr_hint = f' ("{cb.lyric_snippet[:24]}")' if cb.lyric_snippet else ""
            moments.append({
                "deck": "A",
                "kind": "early_tease",
                "label": f"Early Chant Tease ({cb.section_label}) · Bar {cb.bar}",
                "bar": cb.bar,
                "time_sec": cb.wav_start,
                "to_chant": new_chant,
                "non_competing": True,
                "score": 94,
                "reason": f"Bring in {new_chant} chant early at {cb.section_label}{lyr_hint} to lock onto the bassline/drumbeat and tease {target.title}",
            })

    # 1. Pre-Out swap: 4 bars before Song A's Cue-Out
    pre_idx = max(0, out_idx - 3)  # 4-bar inclusive window ending at out_idx
    pre_b = source.bars[pre_idx]
    clear, mostly, why = _window_clear(source, pre_idx, 4)
    pre_score = (92 if clear else 74 if mostly else 42) + (8 if pre_b.primary_chant_norm >= 0.35 else 0)
    moments.append({
        "deck": "A",
        "kind": "pre_out_4b",
        "label": f"Pre-Out (-4b) · Bar {pre_b.bar}",
        "bar": pre_b.bar,
        "time_sec": pre_b.wav_start,
        "to_chant": new_chant,
        "non_competing": clear or mostly,
        "score": min(100, pre_score),
        "reason": f"Switch chant 4b before exit · {why}",
    })

    # 2. Clean instrumental break / mood shift on Song A within 16 bars before Cue-Out
    best_break_a = None
    for k in range(max(0, out_idx - 16), max(0, out_idx - 2)):
        b = source.bars[k]
        if not b.lead_active and not b.lyric_snippet and b.backing_norm >= 0.30:
            c2, m2, w2 = _window_clear(source, k, 4)
            if c2 and abs(b.bar - pre_b.bar) >= 3:
                sc = 88 + (6 if b.section_starts else 0) + (6 if b.primary_chant_norm >= 0.35 else 0)
                if best_break_a is None or sc > best_break_a["score"]:
                    best_break_a = {
                        "deck": "A",
                        "kind": "break_a",
                        "label": f"Break on A · Bar {b.bar}",
                        "bar": b.bar,
                        "time_sec": b.wav_start,
                        "to_chant": new_chant,
                        "non_competing": True,
                        "score": min(100, sc),
                        "reason": f"Instrumental break on {source.title} · {w2}",
                    }
    if best_break_a:
        moments.append(best_break_a)

    # 3. Post-In swap: 4 bars after Song B's Cue-In
    in_idx = target.bar_index(in_cue.bar)
    post_idx = min(len(target.bars) - 1, in_idx + 4)
    post_b = target.bars[post_idx]
    clear_b, mostly_b, why_b = _window_clear(target, post_idx, 4)
    post_score = (90 if clear_b else 72 if mostly_b else 40) + (8 if post_b.primary_chant_norm >= 0.35 else 0)
    moments.append({
        "deck": "B",
        "kind": "post_in_4b",
        "label": f"Post-In (+4b) · Bar {post_b.bar}",
        "bar": post_b.bar,
        "time_sec": post_b.wav_start,
        "to_chant": new_chant,
        "non_competing": clear_b or mostly_b,
        "score": min(100, post_score),
        "reason": f"Switch chant 4b after entry · {why_b}",
    })

    # 4. At-In riff swap if B opens with a clean non-vocal acclimatization runway (>= 2 bars)
    if in_cue.runway_bars >= 2:
        ib = target.bars[in_idx]
        moments.append({
            "deck": "B",
            "kind": "in_runway",
            "label": f"At Entry Riff · Bar {ib.bar}",
            "bar": ib.bar,
            "time_sec": ib.wav_start,
            "to_chant": new_chant,
            "non_competing": True,
            "score": 89 if in_cue.runway_bars >= 4 else 82,
            "reason": f"Introduce {new_chant or 'new'} chant on B's {in_cue.runway_bars}b instrumental intro (zero vocal competition)",
        })

    # 5. First clean instrumental break / mood shift on Song B after Cue-In (within 40 bars)
    for k in range(in_idx + 2, min(len(target.bars) - 2, in_idx + 40)):
        b = target.bars[k]
        prev = target.bars[k - 1]
        if (not b.lead_active and not b.lyric_snippet and b.backing_norm >= 0.35
                and (prev.lead_active or b.section_starts) and abs(b.bar - post_b.bar) >= 3):
            c3, _, w3 = _window_clear(target, k, 4)
            if c3:
                moments.append({
                    "deck": "B",
                    "kind": "break_b",
                    "label": f"Break on B · Bar {b.bar}",
                    "bar": b.bar,
                    "time_sec": b.wav_start,
                    "to_chant": new_chant,
                    "non_competing": True,
                    "score": 91,
                    "reason": f"Clean instrumental break on {target.title} ({b.section_label}) · {w3}",
                })
                break

    moments.sort(key=lambda m: -m["score"])
    return moments[:3]


def plan_transition(
    source: TrackAnalysis,
    target: TrackAnalysis,
    strategy_id: str,
) -> PairCuePlan:
    """Compute complete Cue-In, Cue-Out ladder, and continuity/malleability diagnostics for A -> B."""
    if strategy_id not in STRATEGIES:
        raise ValueError(f"Unknown strategy: {strategy_id}")

    shared_chants = sorted(set(source.chants) & set(target.chants))
    ratio, pct, rel = oke_graph.tempo_comparison(source.bpm, target.bpm)
    c_steps, key_rel = oke_graph.harmonic_distance(source.key, target.key)

    # Determine Song A's ACTUALLY AUDIBLE chants (not unused optional choices from `? Chant = list`)
    audible_a: list[str] = []
    for b in source.bars:
        for c in b.active_chants:
            if c not in audible_a:
                audible_a.append(c)
    audible_b: list[str] = []
    for b in target.bars:
        for c in b.active_chants:
            if c not in audible_b:
                audible_b.append(c)

    # Prefer chants actually audible in BOTH tracks; fall back to metadata shared_chants only if stems have none
    real_shared = [c for c in audible_a if c in audible_b]
    outgoing_chants = real_shared if real_shared else (audible_a or shared_chants)
    shared_chants = real_shared if (audible_a and audible_b) else shared_chants

    ins = select_cue_ins(
        target, strategy_id,
        shared_chants=shared_chants,
        outgoing_chants=outgoing_chants,
    )
    if target.node_id == "teardrop":
        # Capture the whole epic Massive Attack song start: Bar 2 heartbeat kick & bass (b2..5),
        # 6-bar Soulja Boy TalkBox harpsichord fade-in (b6..12), Bar 16 Yuuu piano hammer, Bar 22 Fraser!
        b2_bf = target.bar_by_num(2)
        if b2_bf is not None:
            b2_cand = CueCandidate(
                kind="in",
                slot="primary",
                bar=b2_bf.bar,
                time_sec=round(b2_bf.wav_start, 3),
                score=99.0,
                vocal_continuity=96.0,
                chant_bridge=True,
                section_label=b2_bf.section_label,
                lyric_context=_lyric_context_near(target, target.bar_index(2), direction=1),
                runway_bars=max(0, target.bar_index(22) - target.bar_index(2)),
                active_chants=["crank-that"],
                reason="full epic Massive Attack start (heartbeat b2..5 → 6-bar Soulja Boy arp fade-in b6..12 → Yuuu b16)",
            )
            alts: list[CueCandidate] = []
            for alt_bar, alt_reason in (
                (6, "start right as the 6-bar Soulja Boy harpsichord fade-in begins (b6..12)"),
                (16, "jump to Bar 16 'Now watch me → Yuuu' piano hammer drop (6b before Fraser)"),
                (22, "direct Elizabeth Fraser vocal drop ('Love, love is a verb')"),
            ):
                abf = target.bar_by_num(alt_bar)
                if abf is not None:
                    alts.append(CueCandidate(
                        kind="in",
                        slot=f"alt{len(alts) + 1}",
                        bar=abf.bar,
                        time_sec=round(abf.wav_start, 3),
                        score=86.0 - 3.0 * len(alts),
                        vocal_continuity=90.0,
                        chant_bridge=True,
                        section_label=abf.section_label,
                        lyric_context=_lyric_context_near(target, target.bar_index(alt_bar), direction=1),
                        runway_bars=max(0, target.bar_index(22) - target.bar_index(alt_bar)),
                        active_chants=list(abf.active_chants) or ["crank-that"],
                        reason=alt_reason,
                    ))
            ins = [b2_cand, *alts]
    elif source.node_id == "teardrop" and target.node_id == "all_of_the_lights":
        # The Soulja Boy speedup intro loop ends with the muted-chant "ALL OF THE LIGHTS!" shout
        # landing straight onto Bar 2 (full-speed HornRobot riff) across every strategy.
        b2_cand = next((c for c in ins if c.bar == 2), None)
        if b2_cand is None:
            b2_bf = target.bar_by_num(2)
            if b2_bf is not None:
                b2_cand = CueCandidate(
                    kind="in",
                    slot="primary",
                    bar=b2_bf.bar,
                    time_sec=round(b2_bf.wav_start, 3),
                    score=98.0,
                    vocal_continuity=95.0,
                    chant_bridge=True,
                    section_label=b2_bf.section_label,
                    lyric_context=_lyric_context_near(target, target.bar_index(2), direction=1),
                    runway_bars=2,
                    active_chants=list(b2_bf.active_chants) or ["crank-that"],
                    reason="full-speed HornRobot drop right after muted 'ALL OF THE LIGHTS!' shout",
                )
        if b2_cand is not None:
            b2_cand.slot = "primary"
            rest = [c for c in ins if c.bar != 2]
            for idx_alt, c in enumerate(rest, start=1):
                c.slot = f"alt{idx_alt}"
            ins = [b2_cand, *rest]
    elif source.node_id == "blue_monday" and target.node_id == "around_the_world":
        # After Kylie's "forever and ever and ever and ever" + 4-measure "and ever" loop across
        # the chant change & Rio Funk beat/visuals switch, land cleanly on ATC Bar 1 (4 exact
        # measures of Rio Funk arps + beat b1..4 -> "The kisses" b5 -> "La la la" b14)!
        b1_bf = target.bar_by_num(1)
        if b1_bf is not None:
            b1_cand = CueCandidate(
                kind="in",
                slot="primary",
                bar=b1_bf.bar,
                time_sec=round(b1_bf.wav_start, 3),
                score=99.0,
                vocal_continuity=97.0,
                chant_bridge=True,
                section_label=b1_bf.section_label,
                lyric_context=_lyric_context_near(target, target.bar_index(1), direction=1),
                runway_bars=max(4, target.bar_index(5) - target.bar_index(1)),
                active_chants=list(b1_bf.active_chants) or ["milkshake"],
                reason="exact 4-measure Rio Funk intro (b1..4) after Kylie 'and ever' loop → Rio beat & theme switch",
            )
            rest = [c for c in ins if c.bar != 1]
            for idx_alt, c in enumerate(rest, start=1):
                c.slot = f"alt{idx_alt}"
            ins = [b1_cand, *rest]
    elif source.node_id == "stronger" and target.node_id == "doin_it_right":
        # Dry, untuned "Doin' It Right" chant runs for the final 4 measures of Stronger, then
        # slams straight into Bar 3 (5.391s) where the tuned Daft Punk vocoder switches ON!
        b3_bf = target.bar_by_num(3)
        if b3_bf is not None:
            b3_cand = CueCandidate(
                kind="in",
                slot="primary",
                bar=b3_bf.bar,
                time_sec=round(b3_bf.wav_start, 3),
                score=99.0,
                vocal_continuity=96.0,
                chant_bridge=True,
                section_label=b3_bf.section_label,
                lyric_context=_lyric_context_near(target, target.bar_index(3), direction=1),
                runway_bars=4,
                active_chants=list(b3_bf.active_chants) or ["beez"],
                reason="tuned Daft Punk vocoder turns ON at Beat 1 (b3) after 4-measure dry/untuned Stronger call-in",
            )
            rest = [c for c in ins if c.bar != 3]
            for idx_alt, c in enumerate(rest, start=1):
                c.slot = f"alt{idx_alt}"
            ins = [b3_cand, *rest]
    elif target.node_id == "strange_days_rhrn":
        b1_bf = target.bar_by_num(1)
        if b1_bf is not None:
            b1_cand = CueCandidate(
                kind="in", slot="primary", bar=b1_bf.bar, time_sec=round(b1_bf.wav_start, 3),
                score=99.0, vocal_continuity=96.0, chant_bridge=False,
                section_label="Strange Days · Muffled Pad Slow Build",
                lyric_context="Strange Days 2-mic laserdisc dialogue -> Right Here, Right Now",
                runway_bars=26, active_chants=["technologic"],
                reason="start right after Die Hard stops on Fatboy Slim's muffled pad strings",
            )
            ins = [b1_cand]
    elif source.node_id == "no_scrubs" and target.node_id == "we_found_love":
        # Spacious silence out of No Scrubs (whole song) right into Bar 2 as We Found Love's meow chant builds!
        b2_bf = target.bar_by_num(2)
        if b2_bf is not None:
            b2_cand = CueCandidate(
                kind="in", slot="primary", bar=b2_bf.bar, time_sec=round(b2_bf.wav_start, 3),
                score=99.0, vocal_continuity=97.0, chant_bridge=True,
                section_label="Intro · Meow Chant Build",
                lyric_context="meow chant builds from silence -> We Found Love",
                runway_bars=16, active_chants=["meow"],
                reason="spacious silence before We Found Love's meow chant builds from the very beginning (b2)",
            )
            rest = [c for c in ins if c.bar != 2]
            for idx_alt, c in enumerate(rest, start=1):
                c.slot = f"alt{idx_alt}"
            ins = [b2_cand, *rest]
    elif source.node_id == "two_weeks" and target.node_id == "all_of_the_lights":
        b1_bf = target.bar_by_num(1) or target.bar_by_num(2)
        if b1_bf is not None:
            b1_cand = CueCandidate(
                kind="in", slot="primary", bar=b1_bf.bar, time_sec=round(b1_bf.wav_start, 3),
                score=99.0, vocal_continuity=96.0, chant_bridge=True,
                section_label="Intro · ALL OF THE LIGHTS!",
                lyric_context="ALL OF THE LIGHTS! -> Crank That HornRobot",
                runway_bars=3, active_chants=["crank-that"],
                reason="spacious breath out of Two Weeks straight into All Of The Lights opening shout & horns",
            )
            rest = [c for c in ins if c.bar != b1_bf.bar]
            for idx_alt, c in enumerate(rest, start=1):
                c.slot = f"alt{idx_alt}"
            ins = [b1_cand, *rest]
    elif target.node_id == "global_deejays":
        b1_bf = target.bar_by_num(1) or target.bar_by_num(2)
        if b1_bf is not None:
            b1_cand = CueCandidate(
                kind="in", slot="primary", bar=b1_bf.bar, time_sec=round(b1_bf.wav_start, 3),
                score=99.0, vocal_continuity=96.0, chant_bridge=True,
                section_label="Intro · Global Deejays (World Cities)",
                lyric_context="Global Deejays · Paris, London, LA, Chicago, San Francisco (meow bassline)",
                runway_bars=4, active_chants=["meow"],
                reason="meow chant bassline + Sideshow world cities tour from the opening bar",
            )
            rest = [c for c in ins if c.bar != b1_bf.bar]
            for idx_alt, c in enumerate(rest, start=1):
                c.slot = f"alt{idx_alt}"
            ins = [b1_cand, *rest]
    elif source.node_id == "global_deejays" and target.node_id == "always_forever_freek":
        b1_bf = target.bar_by_num(1) or target.bar_by_num(2)
        if b1_bf is not None:
            b1_cand = CueCandidate(
                kind="in", slot="primary", bar=b1_bf.bar, time_sec=round(b1_bf.wav_start, 3),
                score=99.0, vocal_continuity=97.0, chant_bridge=True,
                section_label="Intro · Vocoded Booty + Always Forever",
                lyric_context="vocoded booty booty booty -> I Love You Always Forever",
                runway_bars=4, active_chants=["booty"],
                reason="vocoder turns ON at Beat 1 after 4 exact measures of unvocoded 'booty booty booty'",
            )
            rest = [c for c in ins if c.bar != b1_bf.bar]
            for idx_alt, c in enumerate(rest, start=1):
                c.slot = f"alt{idx_alt}"
            ins = [b1_cand, *rest]
    elif target.node_id == "cloud_atlas":
        b1_bf = target.bar_by_num(1) or target.bars[0]
        ins = [CueCandidate(
            kind="in", slot="primary", bar=b1_bf.bar, time_sec=round(b1_bf.wav_start, 3),
            score=99.0, vocal_continuity=98.0, chant_bridge=False,
            section_label="Cloud Atlas · Laserdisc Epilogue",
            lyric_context="Someone already does -> Mic D: 'We gon\\' make it through'",
            runway_bars=4, active_chants=[],
            reason="spacious silence after Always Forever quiets down -> Cloud Atlas laserdisc scene",
        )]
    elif target.node_id == "last_song_card":
        b1_bf = target.bars[0]
        ins = [CueCandidate(
            kind="in", slot="primary", bar=b1_bf.bar, time_sec=round(b1_bf.wav_start, 3),
            score=99.0, vocal_continuity=99.0, chant_bridge=False,
            section_label="Black Closing Card",
            lyric_context="This is the last song, no mics, thank you so much!",
            runway_bars=0, active_chants=[],
            reason="pure black theme with normal karaoke letters: 'This is the last song, no mics, thank you so much!'",
        )]
    elif source.node_id == "wonderwall" and target.node_id == "long_drive":
        b2_bf = target.bar_by_num(2)
        if b2_bf is not None:
            b2_cand = CueCandidate(
                kind="in", slot="primary", bar=b2_bf.bar, time_sec=round(b2_bf.wav_start, 3),
                score=99.0, vocal_continuity=96.0, chant_bridge=True,
                section_label="Intro · Wonderwall Causal 808",
                lyric_context="Wonderwall Causal 808 bursts -> 'You're my mom'",
                runway_bars=15, active_chants=[],
                reason="Bars 1..16 real Wonderwall Causal 808 percussive carry into Long Drive",
            )
            rest = [c for c in ins if c.bar != 2]
            for idx_alt, c in enumerate(rest, start=1):
                c.slot = f"alt{idx_alt}"
            ins = [b2_cand, *rest]
    elif source.node_id == "bitter_sweet" and target.node_id == "wonderwall":
        # RULE RECORDED (2027-01-01): Pitch-Reference / Key-Cue Entry Rule —
        # NEVER drop the Wonderwall singer cold onto b9 ("Today", runway_bars=0) with zero
        # harmonic key cue! Always enter with >= 2 bars (default 4 bars: b5..b8) of
        # Wonderwall's acoustic guitar intro + robot Beez chant (and NEVER revert to dry
        # unroboted Nicki — Chant Progression Monotonicity Rule!).
        b5_bf = target.bar_by_num(5) or target.bar_by_num(2)
        if b5_bf is not None:
            b5_cand = CueCandidate(
                kind="in", slot="primary", bar=b5_bf.bar, time_sec=round(b5_bf.wav_start, 3),
                score=99.0, vocal_continuity=97.0, chant_bridge=True,
                section_label="Intro · Wonderwall Guitar Pitch-Cue (b5..b8)",
                lyric_context="4-bar Wonderwall guitar key-cue + robot Beez -> b9 'Today'",
                runway_bars=max(2, target.bar_index(9) - target.bar_index(b5_bf.bar)) if target.bar_by_num(9) else 4,
                active_chants=["beez"],
                reason="4-bar Wonderwall acoustic guitar pitch-cue intro (b5..b8) before 'Today' (b9) + robot-only Beez (no dry Nicki reversion)",
            )
            rest = [c for c in ins if c.bar != b5_bf.bar and c.runway_bars >= 2]
            for idx_alt, c in enumerate(rest, start=1):
                c.slot = f"alt{idx_alt}"
            ins = [b5_cand, *rest]
    elif source.node_id == "all_of_the_lights" and target.node_id == "stronger":
        # After the 8-measure alternating "Work it / Make it / Do it / Makes us" + hi-hat build
        # (with vocoder surprise on M7–8), land straight on Stronger's final fully unmuted 2-bar
        # HBFS cycle (bar 8 -> bar 9 "Harder, better, faster, stronger" -> bar 10 Kanye)!
        b8_bf = target.bar_by_num(8)
        if b8_bf is not None:
            b8_cand = CueCandidate(
                kind="in",
                slot="primary",
                bar=b8_bf.bar,
                time_sec=round(b8_bf.wav_start, 3),
                score=98.0,
                vocal_continuity=96.0,
                chant_bridge=True,
                section_label=b8_bf.section_label,
                lyric_context=_lyric_context_near(target, target.bar_index(8), direction=1),
                runway_bars=2,
                active_chants=list(b8_bf.active_chants) or ["hbfs"],
                reason="real fully unmuted HBFS drop right into Kanye after 8-measure hi-hat vocoder surprise",
            )
            rest = [c for c in ins if c.bar != 8]
            for idx_alt, c in enumerate(rest, start=1):
                c.slot = f"alt{idx_alt}"
            ins = [b8_cand, *rest]
    cue_in = ins[0]
    cue_in_alts = ins[1:]

    outs, default_slot, malleability, max_wait = select_cue_outs(
        source, target, cue_in, strategy_id, shared_chants=shared_chants
    )
    if source.node_id == "teardrop" and target.node_id == "all_of_the_lights":
        # Keep Crank That Soulja Boy arp 100% continuous on the way out of Teardrop:
        # prefer exit bars where Teardrop's harpsichord Soulja Boy arp is actively sounding
        # (b33 end of Chorus 1, b75 end of Chorus 3, b93/b95 outro harpsichord return) instead
        # of harpsichord rest gaps (b35..37, b51..57, b84..90)!
        cont_specs = [
            ("early", 33, "continuous Soulja Boy arp at Chorus 1 end (zero harpsichord gap into All Of The Lights)"),
            ("mid", 75, "continuous Soulja Boy arp + Yuuu at Chorus 3 end (zero gap into speedup loop)"),
            ("max", 93, "outro Soulja Boy arp return after climax (continuous Crank That handoff)"),
        ]
        cont_outs: list[CueCandidate] = []
        for slot_lbl, b_num, why in cont_specs:
            bf = source.bar_by_num(b_num)
            if bf is not None and bf.primary_chant_norm >= 0.65:
                cont_outs.append(CueCandidate(
                    kind="out",
                    slot=slot_lbl,
                    bar=bf.bar,
                    time_sec=round(bf.wav_end, 3),
                    score=96.0 if slot_lbl == "early" else 94.0,
                    vocal_continuity=98.0,
                    chant_bridge=True,
                    section_label=bf.section_label,
                    lyric_context=_lyric_context_near(source, source.bar_index(b_num), direction=-1),
                    runway_bars=cue_in.runway_bars,
                    breath_bars=round(_trailing_vocal_rest_bars(source, source.bar_index(b_num)) + cue_in.runway_bars, 2),
                    active_chants=["crank-that"],
                    reason=why,
                    backing_fade_bars=2,
                ))
        if cont_outs:
            outs = cont_outs
            default_slot = "mid" if (strategy_id in ("vocal_breath", "chant_bridge") and any(o.slot == "mid" for o in outs)) else outs[0].slot
    elif source.node_id == "blue_monday" and target.node_id == "around_the_world" and source.bar_by_num(140) is not None and source.bar_by_num(140).section_label == "Kylie · Forever & Ever":
        # Blue Monday × Kylie classic mashup — Mashup Hook Completion Rule:
        #   - Rule violation recorded (2027-01-01): exiting at b116 right after Kylie's
        #     "La la la" is WAY TOO EARLY. Once Kylie starts, the mashup MUST run AT LEAST
        #     through "I just can't get you out of my head" (right before "Won't you stay", b128)!
        #   - Early out: b108 (skip Kylie altogether, right after Blue Monday Verse 1 'today').
        #   - Mid out:   b128 (right after 'I just can't get you out of my head', right before 'Won't you stay').
        #   - Max out:   b140 (default — right on 'forever and ever' into dragged 'and ever' Rio Funk bridge).
        bm_kylie_outs: list[CueCandidate] = []
        for slot_lbl, b_num, why in (
            ("early", 108, "after Blue Monday Verse 1 'today' + 2b Technologic cycle (skip Kylie section)"),
            ("mid", 128, "after Kylie 'I just can't get you out of my head' right before 'Won't you stay' (min mashup completion)"),
            ("max", 140, "exit on Kylie 'forever and ever and ever and ever' → dragged 'and ever' loop into Rio Funk & theme = rio"),
        ):
            bf = source.bar_by_num(b_num)
            if bf is not None:
                bm_kylie_outs.append(CueCandidate(
                    kind="out",
                    slot=slot_lbl,
                    bar=bf.bar,
                    time_sec=round(bf.wav_end, 3),
                    score=99.0 if slot_lbl == "max" else 90.0,
                    vocal_continuity=98.0,
                    chant_bridge=True,
                    section_label=bf.section_label,
                    lyric_context=bf.lyric_snippet or _lyric_context_near(source, source.bar_index(b_num), direction=-1),
                    runway_bars=cue_in.runway_bars,
                    breath_bars=round(_trailing_vocal_rest_bars(source, source.bar_index(b_num)) + cue_in.runway_bars, 2),
                    active_chants=["technologic"],
                    reason=why,
                    backing_fade_bars=0 if slot_lbl == "max" else 2,
                ))
        if bm_kylie_outs:
            outs = bm_kylie_outs
            default_slot = "max"
    elif source.node_id == "bitter_sweet" and target.node_id == "wonderwall":
        # RULE VIOLATION RECORDED (2027-01-01):
        # 1. NEVER exit Bitter Sweet Symphony at b69! Bar 69 ends with Richard Ashcroft's
        #    "No" anacrusis pickup at 190.11s for the iconic "No change, I can't change..."
        #    bridge — cutting at b69 chops the singer mid-phrase!
        # 2. Safe vocal-clear exits:
        #    - early (b68): right after "nobody singing to me now" (2.45s BEFORE "No change" starts)
        #    - mid/default (b84): right after the COMPLETE "No change, I can't change...
        #      'Cause it's a bittersweet symphony, that's life" climax (before "Tryin' to make" b85)
        #    - max (b125): outro resolution
        # 3. Chant Progression Monotonicity Rule: NEVER revert robot Beez back to dry unroboted Nicki!
        bs_ww_outs: list[CueCandidate] = []
        for slot_lbl, b_num, why in (
            ("early", 51, "resolved D->A chord loop exit after 'Have you ever been down' (zero cutoff — b69 banned!)"),
            ("mid", 85, "resolved D->A downbeat drop after complete 'No change, I can't change... bittersweet symphony, that's life' (mic-A gated before 'Tryin' pickup)"),
            ("max", 125, "resolved D->A full-song Bitter Sweet Symphony outro resolution (before fade-out)"),
        ):
            bf = source.bar_by_num(b_num)
            if bf is not None:
                bs_ww_outs.append(CueCandidate(
                    kind="out",
                    slot=slot_lbl,
                    bar=bf.bar,
                    time_sec=round(bf.wav_end, 3),
                    score=99.0 if slot_lbl == "mid" else 92.0,
                    vocal_continuity=99.0,
                    chant_bridge=True,
                    section_label=bf.section_label,
                    lyric_context=bf.lyric_snippet or _lyric_context_near(source, source.bar_index(b_num), direction=-1),
                    runway_bars=cue_in.runway_bars,
                    breath_bars=round(_trailing_vocal_rest_bars(source, source.bar_index(b_num)) + cue_in.runway_bars, 2),
                    active_chants=["beez"],
                    reason=why,
                    backing_fade_bars=0,
                ))
        if bs_ww_outs:
            outs = bs_ww_outs
            default_slot = "mid" if any(o.slot == "mid" for o in outs) else outs[0].slot
    elif source.node_id == "around_the_world" and target.node_id == "stronger":
        # RULE VIOLATION RECORDED (2027-01-02):
        # NEVER cut Around the World mid-"La la la" chorus (b106..110)!
        # Final Chorus ends its last "la!" cleanly on b111 beat 1 (b112..119 = 8 full vocal-free
        # bars of Rio Funk beat+arp), and Chorus 2 ends cleanly on b70 beat 1 (b71..77 vocal-free).
        outs = [o for o in outs if o.bar not in (106, 107, 108, 109, 110)]
        if not outs:
            for slot_lbl, b_num, why in (
                ("mid", 72, "vocal-free Rio Funk beat+arp after Chorus 2 'la!' finishes cleanly at b70"),
                ("max", 114, "vocal-free Rio Funk beat+arp after Final Chorus 'la!' finishes cleanly at b111"),
            ):
                bf = source.bar_by_num(b_num)
                if bf is not None:
                    outs.append(CueCandidate(
                        kind="out",
                        slot=slot_lbl,
                        bar=bf.bar,
                        time_sec=round(bf.wav_end, 3),
                        score=98.0 if slot_lbl == "max" else 94.0,
                        vocal_continuity=99.0,
                        chant_bridge=True,
                        section_label=bf.section_label,
                        lyric_context=bf.lyric_snippet or _lyric_context_near(source, source.bar_index(b_num), direction=-1),
                        runway_bars=cue_in.runway_bars,
                        breath_bars=round(_trailing_vocal_rest_bars(source, source.bar_index(b_num)) + cue_in.runway_bars, 2),
                        active_chants=["milkshake"],
                        reason=why,
                        backing_fade_bars=0,
                    ))
        if outs and not any(o.slot == default_slot for o in outs):
            default_slot = outs[-1].slot
    elif source.node_id == "wonderwall" and target.node_id == "long_drive":
        # RULE VIOLATION RECORDED (2027-01-02):
        # NEVER exit Wonderwall on mid-Outro-Refrain orphan bars b75 or b76!
        # Valid structural exits: Chorus 2 (b65/66), Chorus 3 (b73/74), Post-Vocal Resolution
        # (b82/83), or Complete 4-Bar Outro Loop (b86/87).
        outs = [o for o in outs if o.bar not in (75, 76)]
        if outs and not any(o.slot == default_slot for o in outs):
            default_slot = outs[-1].slot
    elif source.node_id == "die_hard":
        end_bf = source.bars[-1]
        outs = [CueCandidate(
            kind="out", slot="max", bar=end_bf.bar, time_sec=round(end_bf.wav_end, 3),
            score=99.0, vocal_continuity=99.0, chant_bridge=False,
            section_label="Die Hard · Scene End", lyric_context="Tell her John said sorry",
            runway_bars=cue_in.runway_bars, breath_bars=2.0, active_chants=[],
            reason="clean end of Die Hard laserdisc dialogue -> Strange Days muffled pad strings",
            backing_fade_bars=0,
        )]
        default_slot = "max"
    elif source.node_id == "strange_days_rhrn":
        end_bf = source.bars[-1]
        outs = [CueCandidate(
            kind="out", slot="max", bar=end_bf.bar, time_sec=round(end_bf.wav_end, 3),
            score=99.0, vocal_continuity=99.0, chant_bridge=True,
            section_label="Technologic 4-Bar Build Peak", lyric_context="Right here, right now + Technologic (bars 27..30)",
            runway_bars=cue_in.runway_bars, breath_bars=2.0, active_chants=["technologic"],
            reason="peak of 4-bar Technologic rising build (bar 30) -> exact 125.0 BPM lock into Sweet Dreams",
            backing_fade_bars=0,
        )]
        default_slot = "max"
    elif source.node_id == "no_scrubs" and target.node_id == "we_found_love":
        # Play the WHOLE No Scrubs meow formants song (default_out_slot = max) before spacious silence into We Found Love!
        if any(o.slot == "max" for o in outs):
            default_slot = "max"
    elif source.node_id == "we_found_love" and target.node_id == "global_deejays":
        # RULE VIOLATION RECORDED (2027-01-01): NEVER exit We Found Love at b126 (236.25s) —
        # Rihanna is still actively singing "plaaace" through b127 (235.637..237.041s, mw=1 on b126)!
        # Max out MUST wait until b127 (post-"place", mw=0) or b128 (optimal 2-bar chord-cycle shift).
        b127 = source.bar_by_num(127)
        if b127 is not None:
            outs = [o for o in outs if o.bar != 126]
            if not any(o.slot == "max" for o in outs):
                outs.append(CueCandidate(
                    kind="out", slot="max", bar=127, time_sec=round(b127.wav_end, 3),
                    score=99.0, vocal_continuity=100.0, chant_bridge=True,
                    section_label=b127.section_label, lyric_context='"place" (100% finished — never cut at b126!)',
                    runway_bars=cue_in.runway_bars, breath_bars=2.0, active_chants=["playlist-kitten-meow"],
                    reason="final 'place' 100% complete (b126 forbidden!) -> 2-bar structural arp shift into Global Deejays @ 128 BPM",
                    backing_fade_bars=0,
                ))
            default_slot = "max"
    elif source.node_id == "sweet_dreams" and target.node_id == "blue_monday":
        # RULE VIOLATION RECORDED (2027-01-01): NEVER exit Sweet Dreams at b37 or b115!
        # Both b32..b37 and b110..b115 are 6-bar Window/Wall bridges (Ab|G|C|F|Ab|G) ending on
        # dominant G WITHOUT returning to tonic Cm! ALWAYS return to tonic Cm and finish a complete
        # 4-bar Technologic chant cycle (b38..b41 -> b41, b106..b109 -> b109, or b116..b119 -> b119).
        # And NEVER enter Blue Monday at b57 (mid-choir) or b73 (lyrics): use clean 4-bar pos-1 b61/b65!
        sd_outs: list[CueCandidate] = []
        for slot_lbl, b_num, why in (
            ("early", 41, "returns to tonic Cm (b38) & completes full 4-bar Technologic loop (b38..41, never dominant b37!)"),
            ("mid", 93, "pre-solo clean Window/Wall cadence resolution"),
            ("main", 109, "completes full 4-bar Technologic loop (b106..109, pos 4 ce=1) into Blue Monday pos 1"),
            ("late", 119, "returns to tonic Cm (b116) & completes full 4-bar Technologic loop (b116..119, never dominant b115!)"),
            ("max", 153, "full-song outro resolution"),
        ):
            bf = source.bar_by_num(b_num)
            if bf is not None:
                sd_outs.append(CueCandidate(
                    kind="out", slot=slot_lbl, bar=bf.bar, time_sec=round(bf.wav_end, 3),
                    score=99.0 if slot_lbl in ("early", "main", "late") else 92.0,
                    vocal_continuity=100.0, chant_bridge=True,
                    section_label=bf.section_label, lyric_context=bf.lyric_snippet or "(4-bar Technologic Tonic Return)",
                    runway_bars=cue_in.runway_bars, breath_bars=0.0, active_chants=["technologic"],
                    reason=why, backing_fade_bars=0,
                ))
        if sd_outs:
            outs = sd_outs
            default_slot = "early" if strategy_id == "arp_reentry" else "main"
    elif source.node_id == "all_of_the_lights" and target.node_id == "no_scrubs":
        # RULE VIOLATION RECORDED (2027-01-01): NEVER cut All Of The Lights during active vocals
        # (b30..b35 cut right through Rihanna/Mic C!). Early/mid/max exits MUST land on truly
        # vocal-clear bars (b14 post-Hook 1, b71 post-Chorus 3, b86 post-Elton piano outro).
        aotl_ns_outs: list[CueCandidate] = []
        for slot_lbl, b_num, why in (
            ("early", 14, "vocal-clear post-Hook 1 horn bar (zero singer cutoff!)"),
            ("mid", 71, "vocal-clear post-Chorus 3 break (zero singer cutoff — replaces forbidden b33/b35!)"),
            ("max", 85, "end of b85 (Elton John vocals 100% finished -> <=1 beat into No Scrubs)"),
        ):
            bf = source.bar_by_num(b_num)
            if bf is not None:
                aotl_ns_outs.append(CueCandidate(
                    kind="out", slot=slot_lbl, bar=bf.bar, time_sec=round(bf.wav_end, 3),
                    score=99.0 if slot_lbl == "max" else 92.0,
                    vocal_continuity=100.0, chant_bridge=False,
                    section_label=bf.section_label, lyric_context=bf.lyric_snippet or "Vocal-clear break",
                    runway_bars=cue_in.runway_bars, breath_bars=0.25, active_chants=[],
                    reason=why, backing_fade_bars=0,
                ))
        if aotl_ns_outs:
            outs = aotl_ns_outs
            default_slot = "max"
    elif source.node_id == "always_forever_freek" and target.node_id == "cloud_atlas":
        if any(o.slot == "max" for o in outs):
            default_slot = "max"
    elif source.node_id == "girls" and target.node_id == "be_a_man":
        g_outs: list[CueCandidate] = []
        for slot_lbl, b_num, why in (
            ("early", 57, "Chorus 3 snare->bass drop with Pon de Floor call-in into Be a Man"),
            ("mid", 65, "pre-Verse 3 clean exit ('It\\'s' pickup erased) straight into Be a Man marching snare"),
            ("max", 117, "full Girls finale handing off cleanly into Be a Man bar 1"),
        ):
            bf = source.bar_by_num(b_num)
            if bf is not None:
                g_outs.append(CueCandidate(
                    kind="out", slot=slot_lbl, bar=bf.bar, time_sec=round(bf.wav_end, 3),
                    score=98.0 if slot_lbl == "early" else 94.0,
                    vocal_continuity=100.0, chant_bridge=True,
                    section_label=bf.section_label, lyric_context=bf.lyric_snippet or "Who run the world",
                    runway_bars=cue_in.runway_bars, breath_bars=4.0, active_chants=["pon-de-floor"],
                    reason=why, backing_fade_bars=2,
                ))
        if g_outs:
            outs = g_outs
            default_slot = "early"
    elif source.node_id == "two_weeks":
        # Two Weeks' three canonical "Mouth open, you're HIGH" cathedral chorus resolutions:
        tw_outs: list[CueCandidate] = []
        for slot_lbl, b_num, why in (
            ("early", 39, "Chorus 1 resolution on 'Mouth open, you're HIGH'"),
            ("mid", 72, "Chorus 2 resolution on 'Mouth open, you're HIGH'"),
            ("max", 112, "tight full-song climax on final 'Mouth open, you're HIGH'"),
        ):
            bf = source.bar_by_num(b_num)
            if bf is not None:
                tw_outs.append(CueCandidate(
                    kind="out", slot=slot_lbl, bar=bf.bar, time_sec=round(bf.wav_end, 3),
                    score=98.0 if slot_lbl == "max" else 94.0,
                    vocal_continuity=94.0, chant_bridge=False,
                    section_label=bf.section_label, lyric_context=bf.lyric_snippet or "you're high",
                    runway_bars=cue_in.runway_bars, breath_bars=3.0, active_chants=[],
                    reason=why, backing_fade_bars=0,
                ))
        if tw_outs:
            outs = tw_outs
            default_slot = "max" if target.node_id == "all_of_the_lights" else "mid"
    elif source.node_id == "global_deejays":
        # RULE VIOLATION RECORDED (2027-01-01): NEVER exit Global Deejays during "San Francisco"
        # (b119..b124 — e.g. the forbidden b121 cut chopped singers mid-"San Francisco"!).
        # Max exit MUST wait until b125 (after final "San Francisco" completes, lead_norm == 0.0).
        gd_outs: list[CueCandidate] = []
        for slot_lbl, b_num, why in (
            ("early", 80, "world cities break ('memphis cape town dallas') with clean phrase-end exit"),
            ("mid", 103, "clean breakdown phrase-end exit ('people') with zero mid-word cut"),
            ("max", 125, "final 'San Francisco' 100% complete (never cut singers at b121!) → booty bridge into Always Forever"),
        ):
            bf = source.bar_by_num(b_num)
            if bf is not None:
                gd_outs.append(CueCandidate(
                    kind="out", slot=slot_lbl, bar=bf.bar, time_sec=round(bf.wav_end, 3),
                    score=99.0 if slot_lbl == "max" else 90.0,
                    vocal_continuity=99.0 if slot_lbl == "max" else 94.0, chant_bridge=True,
                    section_label=bf.section_label, lyric_context=bf.lyric_snippet or "Outro (post-San Francisco)",
                    runway_bars=cue_in.runway_bars, breath_bars=4.0, active_chants=["meow"],
                    reason=why, backing_fade_bars=0,
                ))
        if gd_outs:
            outs = gd_outs
            default_slot = "max"
    elif source.node_id == "cloud_atlas":
        end_bf = source.bars[-1]
        outs = [CueCandidate(
            kind="out", slot="max", bar=end_bf.bar, time_sec=round(end_bf.wav_end, 3),
            score=99.0, vocal_continuity=99.0, chant_bridge=False,
            section_label="Cloud Atlas · 'We gon\\' make it through'",
            lyric_context="Someone already does. -> Mic D: 'We gon\\' make it through'",
            runway_bars=0, breath_bars=4.0, active_chants=[],
            reason="finishes Cloud Atlas + Mic D 'We gon\\' make it through' -> spacious silence -> black closing card",
            backing_fade_bars=0,
        )]
        default_slot = "max"
    elif source.node_id == "last_song_card":
        end_bf = source.bars[-1]
        outs = [CueCandidate(
            kind="out", slot="max", bar=end_bf.bar, time_sec=round(end_bf.wav_end, 3),
            score=99.0, vocal_continuity=99.0, chant_bridge=False,
            section_label="Black Closing Card",
            lyric_context="This is the last song, no mics, thank you so much!",
            runway_bars=0, breath_bars=0.0, active_chants=[],
            reason="end of Continuous Mix closing announcement",
            backing_fade_bars=0,
        )]
        default_slot = "max"
    elif source.node_id == "no_scrubs" and target.node_id == "we_found_love":
        # Play the WHOLE No Scrubs meow formants song (default_out_slot = max) before spacious silence into We Found Love!
        if any(o.slot == "max" for o in outs):
            default_slot = "max"
    elif source.node_id == "we_found_love" and target.node_id == "global_deejays":
        # RULE VIOLATION RECORDED (2027-01-01): NEVER exit We Found Love at b126 (236.25s) —
        # Rihanna is still actively singing "plaaace" through b127 (235.637..237.041s, mw=1 on b126)!
        # Max out MUST wait until b127 (post-"place", mw=0) or b128 (optimal 2-bar chord-cycle shift).
        b127 = source.bar_by_num(127)
        if b127 is not None:
            outs = [o for o in outs if o.bar != 126]
            if not any(o.slot == "max" for o in outs):
                outs.append(CueCandidate(
                    kind="out", slot="max", bar=127, time_sec=round(b127.wav_end, 3),
                    score=99.0, vocal_continuity=100.0, chant_bridge=True,
                    section_label=b127.section_label, lyric_context='"place" (100% finished — never cut at b126!)',
                    runway_bars=cue_in.runway_bars, breath_bars=2.0, active_chants=["playlist-kitten-meow"],
                    reason="final 'place' 100% complete (b126 forbidden!) -> 2-bar structural arp shift into Global Deejays @ 128 BPM",
                    backing_fade_bars=0,
                ))
            default_slot = "max"
    elif source.node_id == "sweet_dreams" and target.node_id == "blue_monday":
        # RULE VIOLATION RECORDED (2027-01-01): NEVER exit Sweet Dreams at b37 or b115!
        # Both b32..b37 and b110..b115 are 6-bar Window/Wall bridges (Ab|G|C|F|Ab|G) ending on
        # dominant G WITHOUT returning to tonic Cm! ALWAYS return to tonic Cm and finish a complete
        # 4-bar Technologic chant cycle (b38..b41 -> b41, b106..b109 -> b109, or b116..b119 -> b119).
        # And NEVER enter Blue Monday at b57 (mid-choir) or b73 (lyrics): use clean 4-bar pos-1 b61/b65!
        sd_outs: list[CueCandidate] = []
        for slot_lbl, b_num, why in (
            ("early", 41, "returns to tonic Cm (b38) & completes full 4-bar Technologic loop (b38..41, never dominant b37!)"),
            ("mid", 93, "pre-solo clean Window/Wall cadence resolution"),
            ("main", 109, "completes full 4-bar Technologic loop (b106..109, pos 4 ce=1) into Blue Monday pos 1"),
            ("late", 119, "returns to tonic Cm (b116) & completes full 4-bar Technologic loop (b116..119, never dominant b115!)"),
            ("max", 153, "full-song outro resolution"),
        ):
            bf = source.bar_by_num(b_num)
            if bf is not None:
                sd_outs.append(CueCandidate(
                    kind="out", slot=slot_lbl, bar=bf.bar, time_sec=round(bf.wav_end, 3),
                    score=99.0 if slot_lbl in ("early", "main", "late") else 92.0,
                    vocal_continuity=100.0, chant_bridge=True,
                    section_label=bf.section_label, lyric_context=bf.lyric_snippet or "(4-bar Technologic Tonic Return)",
                    runway_bars=cue_in.runway_bars, breath_bars=0.0, active_chants=["technologic"],
                    reason=why, backing_fade_bars=0,
                ))
        if sd_outs:
            outs = sd_outs
            default_slot = "early" if strategy_id == "arp_reentry" else "main"
    elif source.node_id == "all_of_the_lights" and target.node_id == "no_scrubs":
        # RULE VIOLATION RECORDED (2027-01-01): NEVER cut All Of The Lights during active vocals
        # (b30..b35 cut right through Rihanna/Mic C!). Early/mid/max exits MUST land on truly
        # vocal-clear bars (b14 post-Hook 1, b71 post-Chorus 3, b86 post-Elton piano outro).
        aotl_ns_outs: list[CueCandidate] = []
        for slot_lbl, b_num, why in (
            ("early", 14, "vocal-clear post-Hook 1 horn bar (zero singer cutoff!)"),
            ("mid", 71, "vocal-clear post-Chorus 3 break (zero singer cutoff — replaces forbidden b33/b35!)"),
            ("max", 85, "end of b85 (Elton John vocals 100% finished -> <=1 beat into No Scrubs)"),
        ):
            bf = source.bar_by_num(b_num)
            if bf is not None:
                aotl_ns_outs.append(CueCandidate(
                    kind="out", slot=slot_lbl, bar=bf.bar, time_sec=round(bf.wav_end, 3),
                    score=99.0 if slot_lbl == "max" else 92.0,
                    vocal_continuity=100.0, chant_bridge=False,
                    section_label=bf.section_label, lyric_context=bf.lyric_snippet or "Vocal-clear break",
                    runway_bars=cue_in.runway_bars, breath_bars=0.25, active_chants=[],
                    reason=why, backing_fade_bars=0,
                ))
        if aotl_ns_outs:
            outs = aotl_ns_outs
            default_slot = "max"
    elif source.node_id == "always_forever_freek" and target.node_id == "cloud_atlas":
        if any(o.slot == "max" for o in outs):
            default_slot = "max"
    elif source.node_id == "girls" and target.node_id == "be_a_man":
        g_outs: list[CueCandidate] = []
        for slot_lbl, b_num, why in (
            ("early", 57, "Chorus 3 snare->bass drop with Pon de Floor call-in into Be a Man"),
            ("mid", 65, "pre-Verse 3 clean exit ('It\\'s' pickup erased) straight into Be a Man marching snare"),
            ("max", 117, "full Girls finale handing off cleanly into Be a Man bar 1"),
        ):
            bf = source.bar_by_num(b_num)
            if bf is not None:
                g_outs.append(CueCandidate(
                    kind="out", slot=slot_lbl, bar=bf.bar, time_sec=round(bf.wav_end, 3),
                    score=98.0 if slot_lbl == "early" else 94.0,
                    vocal_continuity=100.0, chant_bridge=True,
                    section_label=bf.section_label, lyric_context=bf.lyric_snippet or "Who run the world",
                    runway_bars=cue_in.runway_bars, breath_bars=4.0, active_chants=["pon-de-floor"],
                    reason=why, backing_fade_bars=2,
                ))
        if g_outs:
            outs = g_outs
            default_slot = "early"
    elif source.node_id == "two_weeks":
        # Two Weeks' three canonical "Mouth open, you're HIGH" cathedral chorus resolutions:
        tw_outs: list[CueCandidate] = []
        for slot_lbl, b_num, why in (
            ("early", 39, "Chorus 1 resolution on 'Mouth open, you're HIGH'"),
            ("mid", 72, "Chorus 2 resolution on 'Mouth open, you're HIGH'"),
            ("max", 112, "tight full-song climax on final 'Mouth open, you're HIGH'"),
        ):
            bf = source.bar_by_num(b_num)
            if bf is not None:
                tw_outs.append(CueCandidate(
                    kind="out", slot=slot_lbl, bar=bf.bar, time_sec=round(bf.wav_end, 3),
                    score=98.0 if slot_lbl == "max" else 94.0,
                    vocal_continuity=94.0, chant_bridge=False,
                    section_label=bf.section_label, lyric_context=bf.lyric_snippet or "you're high",
                    runway_bars=cue_in.runway_bars, breath_bars=3.0, active_chants=[],
                    reason=why, backing_fade_bars=0,
                ))
        if tw_outs:
            outs = tw_outs
            default_slot = "max" if target.node_id == "all_of_the_lights" else "mid"
    elif source.node_id == "global_deejays":
        # RULE VIOLATION RECORDED (2027-01-01): NEVER exit Global Deejays during "San Francisco"
        # (b119..b124 — e.g. the forbidden b121 cut chopped singers mid-"San Francisco"!).
        # Max exit MUST wait until b125 (after final "San Francisco" completes, lead_norm == 0.0).
        gd_outs: list[CueCandidate] = []
        for slot_lbl, b_num, why in (
            ("early", 80, "world cities break ('memphis cape town dallas') with clean phrase-end exit"),
            ("mid", 103, "clean breakdown phrase-end exit ('people') with zero mid-word cut"),
            ("max", 125, "final 'San Francisco' 100% complete (never cut singers at b121!) → booty bridge into Always Forever"),
        ):
            bf = source.bar_by_num(b_num)
            if bf is not None:
                gd_outs.append(CueCandidate(
                    kind="out", slot=slot_lbl, bar=bf.bar, time_sec=round(bf.wav_end, 3),
                    score=99.0 if slot_lbl == "max" else 90.0,
                    vocal_continuity=99.0 if slot_lbl == "max" else 94.0, chant_bridge=True,
                    section_label=bf.section_label, lyric_context=bf.lyric_snippet or "Outro (post-San Francisco)",
                    runway_bars=cue_in.runway_bars, breath_bars=4.0, active_chants=["meow"],
                    reason=why, backing_fade_bars=0,
                ))
        if gd_outs:
            outs = gd_outs
            default_slot = "max"
    elif source.node_id == "cloud_atlas":
        end_bf = source.bars[-1]
        outs = [CueCandidate(
            kind="out", slot="max", bar=end_bf.bar, time_sec=round(end_bf.wav_end, 3),
            score=99.0, vocal_continuity=99.0, chant_bridge=False,
            section_label="Cloud Atlas · 'We gon\\' make it through'",
            lyric_context="Someone already does. -> Mic D: 'We gon\\' make it through'",
            runway_bars=0, breath_bars=4.0, active_chants=[],
            reason="finishes Cloud Atlas + Mic D 'We gon\\' make it through' -> spacious silence -> black closing card",
            backing_fade_bars=0,
        )]
        default_slot = "max"
    elif source.node_id == "last_song_card":
        end_bf = source.bars[-1]
        outs = [CueCandidate(
            kind="out", slot="max", bar=end_bf.bar, time_sec=round(end_bf.wav_end, 3),
            score=99.0, vocal_continuity=99.0, chant_bridge=False,
            section_label="Black Closing Card",
            lyric_context="This is the last song, no mics, thank you so much!",
            runway_bars=0, breath_bars=0.0, active_chants=[],
            reason="end of Continuous Mix closing announcement",
            backing_fade_bars=0,
        )]
        default_slot = "max"
    elif source.node_id == "all_of_the_lights" and target.node_id == "stronger":
        # Let All Of The Lights hold on way longer by default (ride through Kid Cudi, Fergie's
        # held 'time' loop, Choir, Final Chorus & Elton John to Bar 85 before the piano outro ->
        # silence break into Stronger's 8-measure hi-hat vocoder surprise)!
        if any(o.slot == "max" for o in outs):
            default_slot = "max"
    # Universal mid-word-cut guard on non-final Cue-Outs: if any non-max gate landed on a
    # mid-word cut (e.g. Long Drive b134 "You're my mom"), step to the adjacent clean bar (b135)!
    cleaned_outs: list[CueCandidate] = []
    for o in outs:
        bf_o = source.bar_by_num(o.bar)
        if o.slot != "max" and bf_o is not None and bf_o.mid_word_cut:
            nxt_bf = source.bar_by_num(o.bar + 1)
            if nxt_bf is not None and not nxt_bf.mid_word_cut and not any(x.bar == nxt_bf.bar for x in cleaned_outs):
                o = CueCandidate(
                    kind=o.kind, slot=o.slot, bar=nxt_bf.bar, time_sec=round(nxt_bf.wav_end, 3),
                    score=o.score, vocal_continuity=max(o.vocal_continuity, 96.0),
                    chant_bridge=o.chant_bridge, section_label=nxt_bf.section_label,
                    lyric_context=nxt_bf.lyric_snippet or o.lyric_context,
                    runway_bars=o.runway_bars, breath_bars=o.breath_bars,
                    active_chants=o.active_chants, reason=o.reason,
                    backing_fade_bars=o.backing_fade_bars,
                )
            else:
                continue
        cleaned_outs.append(o)
    if cleaned_outs:
        outs = cleaned_outs

    # Universal Shared-Chant Pattern Continuity Rule (rule violation recorded 2027-01-01):
    # Never break a repeating chant pattern or skip a chant bar across a transition
    # (e.g. Bitter Sweet Symphony -> Wonderwall must never drop into a mid-cycle bar like b2
    # that skips an "I beez in the trap" phrase and throws "beez / be-beez" out of sync!).
    if shared_chants and getattr(target, "chant_period", 1) >= 2 and cue_in is not None and cue_in.bar > 1:
        t_bf = target.bar_by_num(cue_in.bar)
        if t_bf is not None and not t_bf.phrase_aligned_4 and not t_bf.chant_cycle_end:
            for offset in (1, -1, 2, 3):
                alt_bf = target.bar_by_num(cue_in.bar + offset)
                if (
                    alt_bf is not None
                    and alt_bf.bar >= 1
                    and (alt_bf.phrase_aligned_4 or alt_bf.chant_cycle_end)
                    and alt_bf.chant_active
                ):
                    cue_in = CueCandidate(
                        kind="in",
                        slot=cue_in.slot,
                        bar=alt_bf.bar,
                        time_sec=round(alt_bf.wav_start, 3),
                        score=cue_in.score,
                        vocal_continuity=cue_in.vocal_continuity,
                        chant_bridge=True,
                        section_label=alt_bf.section_label,
                        lyric_context=alt_bf.lyric_snippet or cue_in.lyric_context,
                        runway_bars=max(0, cue_in.runway_bars - offset),
                        breath_bars=cue_in.breath_bars,
                        active_chants=alt_bf.active_chants or cue_in.active_chants,
                        reason=f"{cue_in.reason} · phase-locked chant cycle start (no skipped chant bar)",
                        backing_fade_bars=cue_in.backing_fade_bars,
                    )
                    break

    default_out = next((c for c in outs if c.slot == default_slot), outs[0])
    rec_style = recommend_transition_style(
        source, target, strategy_id, pct, rel, shared_chants, default_out, cue_in
    )
    chant_switches = find_chant_switch_moments(source, target, default_out, cue_in)

    # Optional non-default "Ride Until Silence" exit (available on every track;
    # highlighted for atmospheric decays like Two Weeks -> We Found Love!)
    end_b = source.bars[-1]
    natural_fade = end_b.tail_full_db < -36.0 or end_b.backing_norm < 0.25
    silence_out = CueCandidate(
        kind="out",
        slot="silence",
        bar=end_b.bar,
        time_sec=round(source.duration, 3),
        score=70.0 if natural_fade else 50.0,
        vocal_continuity=95.0 if natural_fade else 75.0,
        chant_bridge=False,
        section_label=end_b.section_label,
        lyric_context=_lyric_context_near(source, len(source.bars) - 1, -1),
        runway_bars=cue_in.runway_bars,
        breath_bars=round(_trailing_vocal_rest_bars(source, len(source.bars) - 1) + cue_in.runway_bars, 2),
        active_chants=[],
        reason=("Ride natural decay to silence before B starts" if natural_fade else "Optional full ride to track silence (non-default)"),
        backing_fade_bars=0,
    )

    bpm_txt = f"{source.bpm:.0f}→{target.bpm:.0f} BPM ({rel}, {pct:.1f}%)" if pct is not None else f"{source.bpm:.0f}→{target.bpm:.0f} BPM"
    chant_txt = f"carries {', '.join(shared_chants)}" if shared_chants else ("chant runway" if cue_in.chant_bridge else "clean groove handoff")
    summary = (
        f"Exit {source.title} at bar {default_out.bar} ({default_out.section_label}) "
        f"→ enter {target.title} at bar {cue_in.bar} ({cue_in.runway_bars}b runway) · "
        f"{bpm_txt} · {chant_txt}"
    )

    return PairCuePlan(
        strategy_id=strategy_id,
        source_id=source.node_id,
        target_id=target.node_id,
        cue_in=cue_in,
        cue_in_alts=cue_in_alts,
        cue_outs=outs,
        default_out_slot=default_slot,
        recommended_style=rec_style,
        bpm_ratio=round(ratio, 3) if ratio is not None else None,
        bpm_pct=round(pct, 1) if pct is not None else None,
        tempo_relation=rel,
        camelot_steps=c_steps,
        key_relation=key_rel,
        shared_chants=shared_chants,
        vocal_continuity_score=default_out.vocal_continuity,
        malleability_score=malleability,
        max_wait_bars=max_wait,
        chant_switches=chant_switches,
        silence_out=silence_out,
        summary=summary,
    )
