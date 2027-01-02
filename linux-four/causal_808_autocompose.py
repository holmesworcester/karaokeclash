"""Section-aware, non-dissonant Causal 808 Auto-Composer + Airy Wavetable Ambient Pad & Simple Kick renderer.

Combines:
  1. `auto_compose_arrangement()` — reads any song's `analysis.json` (`lyricRegions`, word-timed `rows`,
     `beats`, `downbeats`, `key`, `leadPitch`) + optional `bass.wv` to generate a full arced-intensity
     Causal 808 lyric-echo arrangement with strict causality and harmonic non-dissonance filtering.
  2. `render_wavetable_ambient_pad()` — feeds the song's real `.kfm` sinusoidal wavetable stems
     (`bass.kfm`, `guitar.kfm`, `piano.kfm`, `other.kfm`) through the native C++ `PartialSynth`
     (`DeskAudio`) in airy Cathedral/Ambient Pad mode with kick-locked breathing.
  3. `render_simple_kick()` — replaces the song's original drums with a clean, punchy beat-locked kick
     respecting intro, drum breaks, and outro fadeout (zero improvised fills).
  4. `render_autocomposed_song()` — combines Lead + Simple Kick + Airy Wavetable Ambient Pad +
     Auto-Composed Causal 808 echoes through the Kanye Distorted Choir FX chain.
"""
from __future__ import annotations

from collections import Counter
import json
import math
from pathlib import Path
import re
import subprocess
from typing import Any

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, fftconvolve, sosfiltfilt

SR = 48000

NOTE_TO_PC = {
    "C": 0, "B#": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3,
    "E": 4, "Fb": 4, "F": 5, "E#": 5, "F#": 6, "Gb": 6, "G": 7,
    "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11, "Cb": 11,
}
PC_NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]

STOP_WORDS = {
    "a", "about", "after", "all", "also", "an", "and", "any", "are", "as", "at",
    "back", "be", "because", "been", "being", "but", "by", "can", "could", "did",
    "do", "does", "down", "even", "for", "from", "get", "got", "had", "has", "have",
    "he", "her", "here", "him", "his", "how", "i", "if", "in", "into", "is", "it",
    "its", "just", "like", "me", "more", "my", "no", "not", "of", "off", "oh", "ooh",
    "on", "one", "only", "or", "our", "out", "over", "really", "right", "said", "say",
    "she", "should", "so", "some", "still", "than", "that", "the", "their", "them",
    "then", "there", "these", "they", "thing", "things", "this", "those", "to", "too",
    "uh", "up", "us", "used", "very", "was", "way", "we", "well", "were", "what",
    "when", "where", "which", "who", "why", "will", "with", "would", "ya", "yeah",
    "you", "your", "you're", "i'm", "it's", "that's", "don't", "can't", "won't",
    "didn't", "doesn't", "they're", "we're", "you've", "i've", "gonna", "wanna",
}

# Imagery, elemental, emotional & sensory lexicon for the ingest-ready Evocative Words & Phrases pass.
# (Designed so song ingest can run fast locally with zero network calls, and optionally merge LLM tags.)
EVOCATIVE_LEXICON = {
    # Elemental / sensory / visual
    "fire": 1.0, "flame": 1.0, "burn": 0.95, "burning": 0.95, "ashes": 0.95, "smoke": 0.85,
    "light": 0.95, "lights": 0.95, "blinding": 1.0, "blind": 0.9, "shine": 0.85, "glow": 0.9,
    "sun": 0.85, "moon": 0.9, "stars": 0.9, "sky": 0.85, "heaven": 0.95, "clouds": 0.85,
    "rain": 1.0, "raining": 1.0, "thunder": 1.0, "storm": 0.95, "lightning": 1.0, "wind": 0.85,
    "ocean": 0.9, "waves": 0.85, "river": 0.85, "water": 0.8, "drown": 0.95, "ice": 0.85, "cold": 0.85,
    "dark": 0.9, "darkness": 0.95, "night": 0.9, "midnight": 0.95, "shadow": 0.95, "shadows": 0.95,
    "ghost": 0.95, "gold": 0.9, "golden": 0.9, "silver": 0.85, "diamond": 0.9, "glass": 0.85,
    "road": 0.8, "roads": 0.85, "winding": 0.95, "street": 0.8, "hill": 0.95, "mountain": 0.9, "wall": 0.85,
    # Body / emotional / mythic
    "heart": 1.0, "heartbeat": 1.0, "soul": 0.95, "blood": 0.95, "skin": 0.85, "eyes": 0.85, "tears": 0.95,
    "cry": 0.85, "crying": 0.9, "scream": 0.95, "whisper": 0.9, "breath": 0.9, "breathe": 0.9,
    "love": 0.9, "lover": 0.9, "lovers": 0.9, "lonely": 0.95, "alone": 0.9, "broken": 0.95, "hurt": 0.9,
    "pain": 0.9, "ache": 0.9, "bleed": 0.95, "scar": 0.9, "scars": 0.9, "die": 0.9, "alive": 0.9,
    "dream": 1.0, "dreams": 1.0, "dreaming": 0.95, "wake": 0.95, "sleep": 0.85, "wiser": 0.9, "older": 0.85,
    "wonder": 1.0, "wonderwall": 1.0, "magic": 0.9, "angel": 0.95, "halo": 1.0, "god": 0.95, "devil": 0.95,
    "pray": 0.9, "save": 0.95, "saves": 0.95, "saved": 0.95, "lost": 0.95, "found": 0.85, "free": 0.9,
    "wild": 0.9, "run": 0.9, "running": 0.95, "fall": 0.9, "falling": 0.95, "fly": 0.9, "flying": 0.9,
    "forever": 0.95, "never": 0.85, "always": 0.85, "tonight": 0.9, "today": 0.78, "now": 0.75,
    "memory": 0.9, "memories": 0.9, "forget": 0.85, "remember": 0.85, "stranger": 0.95, "addiction": 0.95,
    "empty": 0.9, "silence": 0.95, "echo": 0.9, "voice": 0.85, "music": 0.85, "dance": 0.85, "dancing": 0.9,
    "deal": 0.85, "places": 0.8, "swap": 0.8, "cut": 0.88, "off": 0.55, "somebody": 0.82, "used": 0.65,
    "wash": 0.85, "clean": 0.85, "players": 0.85, "playing": 0.8, "happens": 0.75, "maybe": 0.82,
    "weight": 0.85, "world": 0.88, "guided": 0.85, "guided": 0.85, "young": 0.85, "life": 0.85,
}

# Filler phrases to down-rank so evocative hooks win
BLAND_PHRASES = {
    "that they're", "in the", "on the", "to the", "of the", "for the", "and i", "but i",
    "you know", "i don't", "i didn't", "it was", "there are", "there is", "what you",
}


def _approx_syllables(word: str) -> int:
    w = _clean_word(word)
    if not w:
        return 0
    groups = re.findall(r"[aeiouy]+", w)
    cnt = len(groups)
    if w.endswith("e") and cnt > 1 and not w.endswith("le"):
        cnt -= 1
    return max(1, cnt)


def extract_evocative_phrases(
    analysis: dict,
    *,
    lead_mono: np.ndarray | None = None,
    t0_anchor: float = 0.0,
    t1_end: float | None = None,
) -> list[dict[str, Any]]:
    """Ingest-ready Evocative Words & Phrases pass.

    Scores candidate 1-word callbacks and 2-4 word phrases using:
      1. Imagery & emotional resonance lexicon (elemental, sensory, visceral, mythic)
      2. Vocal acoustic salience (sung loudness from `guide.wv` + pitch height from `leadPitch` + vowel sustain)
      3. Structural hook weight (title/chorus overlap, repetition, line-ending vocal gap)
      4. Phonetic 808 loopability (1-4 syllables, crisp onset, clean duration 0.24..1.9s)

    If `analysis["evocativePhrases"]` is already populated (e.g. from song ingest / curated tags),
    those items are preserved and boosted at the top.
    """
    rows = _extract_word_rows(analysis)
    if not rows:
        return []
    title_tokens = {_clean_word(t) for t in str(analysis.get("title") or "").split() if _clean_word(t) and _clean_word(t) not in STOP_WORDS}
    lead_pitch = analysis.get("leadPitch") or {}
    lp_cents = lead_pitch.get("cents") or []
    lp_step_ms = float(lead_pitch.get("stepMs") or 10.0)
    voiced_vals = [float(c) for c in lp_cents if c is not None]
    song_med_pitch = float(np.median(voiced_vals)) if len(voiced_vals) >= 10 else None
    song_rms = float(np.sqrt(np.mean(lead_mono**2))) + 1e-6 if lead_mono is not None and len(lead_mono) > 0 else None

    word_counts = Counter(_clean_word(w["text"]) for r in rows for w in r["words"] if _clean_word(w["text"]))
    raw_regions = analysis.get("lyricRegions") or (analysis.get("publishedLyrics") or {}).get("regions") or []

    def section_at(t_abs: float) -> str:
        t_ms = t_abs * 1000.0
        for reg in raw_regions:
            if float(reg.get("startMs", 0)) - 250 <= t_ms <= float(reg.get("endMs", 0)) + 250:
                return str(reg.get("kind") or "verse").lower()
        return "verse"

    def vocal_salience(t0_a: float, t1_a: float) -> tuple[float, list[str]]:
        s_score = 0.0
        tags = []
        # Pitch peak relative to song median (belted notes!)
        if song_med_pitch is not None and lp_cents:
            i0 = max(0, int((t0_a * 1000.0) / lp_step_ms))
            i1 = min(len(lp_cents), int((t1_a * 1000.0) / lp_step_ms) + 1)
            seg_c = [float(c) for c in lp_cents[i0:i1] if c is not None]
            if seg_c:
                lift_st = (float(np.percentile(seg_c, 80)) - song_med_pitch) / 100.0
                if lift_st >= 2.0:
                    s_score += min(0.85, lift_st * 0.14)
                    tags.append("vocal_peak")
        # Loudness punch relative to song average
        if lead_mono is not None and song_rms is not None:
            a0 = max(0, int((t0_a - t0_anchor) * SR))
            a1 = min(len(lead_mono), int((t1_a - t0_anchor) * SR))
            if a1 > a0 + 256:
                seg_rms = float(np.sqrt(np.mean(lead_mono[a0:a1] ** 2))) + 1e-6
                ratio = seg_rms / song_rms
                if ratio >= 1.15:
                    s_score += min(0.65, (ratio - 1.0) * 0.55)
                    tags.append("dynamic_belt")
        # Sustained singable vowel length
        dur = t1_a - t0_a
        if 0.36 <= dur <= 1.85:
            s_score += min(0.55, dur * 0.38)
            tags.append("sustained")
        return s_score, tags

    candidates: list[dict[str, Any]] = []
    seen_text: dict[str, dict] = {}

    for r_idx, r in enumerate(rows):
        ws = r["words"]
        if not ws:
            continue
        if t1_end is not None and r["t0"] > t1_end:
            continue
        if r["t1"] < t0_anchor:
            continue
        next_t0 = rows[r_idx + 1]["t0"] if r_idx + 1 < len(rows) else r["t1"] + 2.5
        gap_after = max(0.0, next_t0 - r["t1"])
        sec_kind = section_at(r["t0"])

        # Single evocative words ONLY (punchy, musical 808 triggers — never corny sliced multi-word phrases!)
        spans: list[tuple[str, list[dict], bool]] = [
            ("callback_word", [w], idx_w == len(ws) - 1)
            for idx_w, w in enumerate(ws)
        ]

        for kind, wslice, is_line_end in spans:
            raw_phrase = " ".join(x["text"] for x in wslice).strip(" ,.!?;:\"'()")
            # Reject broken parenthetical fragments or phrases starting/ending on dangling glue words
            if "(" in raw_phrase and ")" not in raw_phrase:
                continue
            if ")" in raw_phrase and "(" not in raw_phrase:
                continue
            clean_toks = [_clean_word(x["text"]) for x in wslice if _clean_word(x["text"])]
            if not clean_toks or not raw_phrase:
                continue
            if len(clean_toks) >= 2 and clean_toks[-1] in {"and", "or", "but", "the", "a", "an", "of", "to", "in", "on", "with", "that", "when", "if", "for", "your", "my", "i"}:
                continue
            if len(clean_toks) >= 2 and clean_toks[0] in {"and", "or", "but", "that", "are", "is", "was", "were", "of", "to"}:
                continue
            low = " ".join(clean_toks)
            if low in BLAND_PHRASES:
                continue
            if kind == "callback_word" and (clean_toks[0] in STOP_WORDS or len(clean_toks[0]) < 3):
                continue
            # Require at least one content word (not all stop-words)
            content_toks = [t for t in clean_toks if t not in STOP_WORDS]
            if not content_toks:
                continue
            t0_a, t1_a = wslice[0]["t0"], wslice[-1]["t1"]
            dur = t1_a - t0_a
            if dur < 0.16 or dur > 2.45:
                continue
            syls = sum(_approx_syllables(t) for t in clean_toks)
            if syls > 6:
                continue

            reasons: list[str] = []
            # 1. Imagery / emotional resonance score
            lex_hits = [EVOCATIVE_LEXICON[t] for t in clean_toks if t in EVOCATIVE_LEXICON]
            imagery = max(lex_hits, default=0.0) + 0.35 * max(0, len(lex_hits) - 1)
            if lex_hits:
                reasons.append("imagery")

            # 2. Title & chorus hook weight
            title_hit = any(t in title_tokens for t in content_toks)
            hook_w = 0.0
            if title_hit:
                hook_w += 0.95
                reasons.append("title_hook")
            if "chorus" in sec_kind:
                hook_w += 0.45
                reasons.append("chorus")
            max_rep = max((word_counts[t] for t in content_toks), default=1)
            if max_rep >= 2:
                hook_w += min(0.70, math.log2(max_rep) * 0.32)
                reasons.append("recurring")
            if is_line_end and gap_after >= 0.55:
                hook_w += min(0.85, gap_after * 0.45)
                reasons.append("line_end_gap")

            # 3. Vocal acoustic salience (loudness belt + pitch peak + sustain)
            sal, sal_tags = vocal_salience(t0_a, t1_a)
            reasons.extend(sal_tags)

            # 4. Phonetic 808 loopability (1-4 crisp syllables, content density)
            density = len(content_toks) / max(1.0, float(len(clean_toks)))
            loop_w = (0.45 if 1 <= syls <= 4 else 0.15) + 0.35 * density
            if kind == "callback_word" and 1 <= syls <= 2 and 0.24 <= dur <= 0.95:
                loop_w += 0.35
                reasons.append("punchy_808")

            total = round(imagery * 1.45 + hook_w + sal + loop_w, 3)
            # Prefer earliest clean occurrence (strict causality: unlocks earlier in the song!)
            prev = seen_text.get(low)
            if prev is None or (total > prev["score"] + 0.35) or (abs(total - prev["score"]) <= 0.35 and t0_a < prev["t0Abs"]):
                item = {
                    "phrase": raw_phrase,
                    "norm": low,
                    "kind": "chorus_hook" if ("chorus" in sec_kind and len(clean_toks) >= 2) else kind,
                    "score": total,
                    "reasons": sorted(set(reasons)),
                    "section": sec_kind,
                    "t0Abs": round(t0_a, 3),
                    "t1Abs": round(t1_a, 3),
                    "t0": round(max(0.0, t0_a - t0_anchor), 3),
                    "t1": round(max(0.0, t1_a - t0_anchor), 3),
                    "dur": round(min(2.1, max(0.30, dur + 0.10)), 3),
                    "pitchClass": median_pitch_class(lead_pitch, t0_a, t1_a),
                }
                seen_text[low] = item

    # Merge any pre-existing curated/ingested evocativePhrases from analysis.json at top priority!
    ingested = analysis.get("evocativePhrases") or []
    for item in ingested:
        if isinstance(item, dict) and item.get("phrase") and item.get("t0Abs") is not None:
            norm = " ".join(_clean_word(t) for t in str(item["phrase"]).split() if _clean_word(t))
            if norm:
                merged = dict(item)
                merged["score"] = float(merged.get("score", 3.5)) + 1.5
                merged["reasons"] = sorted(set(list(merged.get("reasons") or []) + ["ingested"]))
                seen_text[norm] = merged

    candidates = sorted(seen_text.values(), key=lambda x: (-x["score"], x["t0Abs"]))
    # Guarantee per-section coverage + deduplicate overlapping n-grams on the same timestamp
    selected: list[dict[str, Any]] = []
    sec_buckets: dict[int, list[dict]] = {}

    def _overlaps_existing(c: dict, pool: list[dict]) -> bool:
        for p in pool:
            if abs(c["t0Abs"] - p["t0Abs"]) < 0.8 and (c["norm"] in p["norm"] or p["norm"] in c["norm"]):
                # Allow 1-word callback alongside a multi-word phrase, but block overlapping multi-word variants
                if (c["kind"] == "callback_word") == (p["kind"] == "callback_word"):
                    return True
        return False

    # Bucket by lyricRegion index so early verses & every section get their own top evocative phrases!
    for c in candidates:
        t_ms = c["t0Abs"] * 1000.0
        b_idx = -1
        for ri, reg in enumerate(raw_regions):
            if float(reg.get("startMs", 0)) - 350 <= t_ms <= float(reg.get("endMs", 0)) + 350:
                b_idx = ri
                break
        bucket = sec_buckets.setdefault(b_idx, [])
        if len(bucket) < 6 and not _overlaps_existing(c, bucket):
            bucket.append(c)

    for b_idx in sorted(sec_buckets.keys()):
        for c in sec_buckets[b_idx]:
            if c not in selected:
                selected.append(c)
    selected.sort(key=lambda x: (-x["score"], x["t0Abs"]))
    return selected[:48]


def write_evocative_phrases_to_analysis(song_dir: Path) -> list[dict[str, Any]]:
    """Ingest helper: run the Evocative Words & Phrases pass and persist `evocativePhrases` in `analysis.json`."""
    aj = song_dir / "analysis.json"
    analysis = json.loads(aj.read_text(encoding="utf-8"))
    lead_mono = None
    if (song_dir / "guide.wv").is_file():
        try:
            lead_mono = read_audio_f32(song_dir / "guide.wv").mean(axis=1)
        except Exception:
            lead_mono = None
    phrases = extract_evocative_phrases(analysis, lead_mono=lead_mono, t0_anchor=0.0)
    analysis["evocativePhrases"] = phrases
    tmp = aj.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(analysis, ensure_ascii=False), encoding="utf-8")
    tmp.replace(aj)
    return phrases

PALETTE = [
    "#5ce1e6", "#6ea8ff", "#7ef0c2", "#a78bfa", "#f472b6", "#fbbf24",
    "#fb7185", "#38bdf8", "#ff6b35", "#34d399", "#c084fc", "#facc15",
]

KANYE_CHOIR_FX = {
    "echoMix": 90,
    "dist": 92,
    "distTone": 2750,
    "delayDiv": 1,
    "delayDecay": 52,
    "delayMix": 46,
    "stepDecay": 86,
    "tuneAmt": 74,
    "humanize": 28,
    "harmonyMode": "low_oct_5th",
    "harmonyMix": 56,
    "polish": 78,
}


def parse_key(key_str: str | None) -> tuple[int, str, list[int]]:
    raw = (key_str or "C major").strip()
    m = re.match(r"^([A-Ga-g][#b]?)\s*(.*)$", raw)
    if not m:
        return 0, "major", [0, 2, 4, 5, 7, 9, 11]
    root_s = m.group(1)[0].upper() + m.group(1)[1:]
    rest = m.group(2).strip().lower()
    root = NOTE_TO_PC.get(root_s, 0)
    if "min" in rest and "maj" not in rest:
        ivs, mode = [0, 2, 3, 5, 7, 8, 10], "minor"
    elif "mixo" in rest:
        ivs, mode = [0, 2, 4, 5, 7, 9, 10], "mixolydian"
    elif "dor" in rest:
        ivs, mode = [0, 2, 3, 5, 7, 9, 10], "dorian"
    else:
        ivs, mode = [0, 2, 4, 5, 7, 9, 11], "major"
    return root, mode, [(root + iv) % 12 for iv in ivs]


def read_audio_f32(path: Path) -> np.ndarray:
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
        capture_output=True,
        check=True,
    ).stdout
    return np.frombuffer(raw, dtype="<f4").reshape(-1, 2).astype(np.float32, copy=True)


def bp(x: np.ndarray, lo: float, hi: float, order: int = 2) -> np.ndarray:
    return sosfiltfilt(butter(order, [lo, hi], btype="bandpass", fs=SR, output="sos"), x, axis=0).astype(np.float32)


def hp(x: np.ndarray, freq: float, order: int = 2) -> np.ndarray:
    return sosfiltfilt(butter(order, freq, btype="highpass", fs=SR, output="sos"), x, axis=0).astype(np.float32)


def lp(x: np.ndarray, freq: float, order: int = 2) -> np.ndarray:
    return sosfiltfilt(butter(order, freq, btype="lowpass", fs=SR, output="sos"), x, axis=0).astype(np.float32)


def soft_limit(x: np.ndarray, ceiling: float = 0.93) -> np.ndarray:
    thresh = ceiling * 0.84
    mag = np.max(np.abs(x), axis=1, keepdims=True)
    over = mag > thresh
    if not np.any(over):
        return x.astype(np.float32)
    y = x.astype(np.float64, copy=True)
    excess = (mag[over] - thresh) / (ceiling - thresh)
    scaled = thresh + (ceiling - thresh) * np.tanh(excess)
    gain = np.ones_like(mag, dtype=np.float64)
    gain[over] = scaled / (mag[over] + 1e-12)
    return (y * gain).astype(np.float32)


def rms_db(x: np.ndarray) -> float:
    return float(10.0 * np.log10(np.mean(x.astype(np.float64) ** 2) + 1e-12))


def measure_bass_pcs_per_beat(bass_path: Path, beats_abs: list[float], scale_pcs: list[int]) -> list[int | None]:
    """Measure the dominant low-frequency pitch class (38..190 Hz) on each beat from real `bass.wv`."""
    if not bass_path.is_file() or not beats_abs:
        return [None] * len(beats_abs)
    try:
        mono = read_audio_f32(bass_path).mean(axis=1)
    except Exception:
        return [None] * len(beats_abs)
    mono = bp(mono, 36.0, 210.0, 2)
    n_tot = len(mono)
    out: list[int | None] = []
    # Precompute MIDI bin table for 28..56 (E1=41Hz .. G#3=208Hz)
    scale_set = set(scale_pcs)
    for idx, bt in enumerate(beats_abs):
        bt_next = beats_abs[idx + 1] if idx + 1 < len(beats_abs) else bt + 0.6
        i0 = max(0, int(bt * SR))
        i1 = min(n_tot, int(min(bt_next, bt + 0.85) * SR))
        seg = mono[i0:i1]
        if len(seg) < 1024:
            out.append(None)
            continue
        if float(np.sqrt(np.mean(seg**2))) < 0.012:
            out.append(None)
            continue
        win = np.hanning(len(seg))
        nfft = 1 << int(math.ceil(math.log2(max(4096, len(seg)))))
        mag = np.abs(np.fft.rfft(seg * win, n=nfft))
        freqs = np.fft.rfftfreq(nfft, 1.0 / SR)
        mask = (freqs >= 38.0) & (freqs <= 195.0)
        if not np.any(mask):
            out.append(None)
            continue
        sub_f = freqs[mask]
        sub_m = mag[mask]
        # Score each pitch class by fundamental + octave energy, with slight diatonic tie-break
        pc_scores = np.zeros(12, dtype=np.float64)
        for m_note in range(28, 56):
            f0 = 440.0 * (2.0 ** ((m_note - 69) / 12.0))
            j = int(np.argmin(np.abs(sub_f - f0)))
            e = float(sub_m[j])
            if (m_note % 12) in scale_set:
                e *= 1.15
            pc_scores[m_note % 12] += e
        best_pc = int(np.argmax(pc_scores))
        out.append(best_pc if pc_scores[best_pc] > 0 else None)
    return out


def median_pitch_class(lead_pitch: dict | None, t0_abs: float, t1_abs: float) -> int | None:
    """Extract median sung pitch class (0..11) from `analysis.json['leadPitch']` over [t0_abs, t1_abs]."""
    if not isinstance(lead_pitch, dict):
        return None
    cents = lead_pitch.get("cents")
    step_ms = float(lead_pitch.get("stepMs", 10.0))
    if not isinstance(cents, list) or not cents or step_ms <= 0:
        return None
    i0 = max(0, int((t0_abs * 1000.0) / step_ms))
    i1 = min(len(cents), int((t1_abs * 1000.0) / step_ms) + 1)
    vals = [float(c) for c in cents[i0:i1] if c is not None]
    if len(vals) < 3:
        return None
    med_midi = float(np.median(vals)) / 100.0
    return int(round(med_midi)) % 12


def harmonic_check(clip_pc: int | None, bass_pc: int | None, scale_pcs: list[int]) -> tuple[str, int]:
    """Evaluate non-dissonance of placing `clip_pc` over a beat with `bass_pc` in `scale_pcs`.

    Returns `(status, shift_st)` where:
      - status == 'consonant' (shift_st=0): chord tone or safe diatonic tone
      - status == 'snap'      (shift_st=±1 or ±2): semitone rub resolved by subtle rubberband pitch snap
      - status == 'veto'      (shift_st=0): harsh unresolved clash (skip beat)
    """
    if clip_pc is None:
        return "consonant", 0
    scale_set = set(scale_pcs)
    if bass_pc is not None:
        iv = (clip_pc - bass_pc) % 12
        # Unison, minor/major 3rd, 4th/sus4, 5th, major 6th, minor 7th -> musical & consonant
        if iv in (0, 3, 4, 5, 7, 9, 10):
            return "consonant", 0
        # Semitone rub against the bass root (minor 2nd or major 7th) -> snap smoothly by ±1 st into unison!
        if iv == 1:
            return "snap", -1
        if iv == 11:
            return "snap", +1
        # Tritone (6 st) -> snap +1 to 5th (7 st) if in scale, else veto
        if iv == 6:
            return ("snap", +1) if ((bass_pc + 7) % 12) in scale_set else ("veto", 0)
        # Major 2nd (2) or minor 6th (8): allowed if diatonic, else snap toward unison/5th
        if clip_pc in scale_set:
            return "consonant", 0
        return "snap", (-1 if iv == 2 else -1)
    # Fallback when bass is silent: check against the song's key scale
    if clip_pc in scale_set:
        return "consonant", 0
    if (clip_pc + 1) % 12 in scale_set:
        return "snap", +1
    if (clip_pc - 1) % 12 in scale_set:
        return "snap", -1
    return "veto", 0


def _extract_word_rows(analysis: dict) -> list[dict]:
    raw_rows = analysis.get("rows")
    if isinstance(raw_rows, dict):
        raw_rows = raw_rows.get("lead") or next((v for v in raw_rows.values() if isinstance(v, list)), [])
    if not isinstance(raw_rows, list):
        return []
    out = []
    for r in raw_rows:
        if not (isinstance(r, (list, tuple)) and len(r) >= 2):
            continue
        words_txt, spans = r[0], r[1]
        if not isinstance(words_txt, list) or not isinstance(spans, list):
            continue
        wlist = []
        for wt, sp in zip(words_txt, spans):
            if not isinstance(sp, (list, tuple)) or len(sp) < 2:
                continue
            t0, t1 = float(sp[0]) / 1000.0, float(sp[1]) / 1000.0
            if t1 > t0:
                wlist.append({"text": str(wt), "t0": t0, "t1": t1})
        if wlist:
            out.append({"t0": wlist[0]["t0"], "t1": wlist[-1]["t1"], "words": wlist})
    return out


def _clean_word(w: str) -> str:
    return re.sub(r"[^a-zA-Z0-9']+", "", w).lower()


def _nearest_idx(arr: list[float], val: float) -> int:
    if not arr:
        return 0
    best = 0
    bd = abs(arr[0] - val)
    for i, x in enumerate(arr):
        d = abs(x - val)
        if d < bd:
            bd = d
            best = i
    return best


def _section_intensity(kind: str, occ: int, frac_in_sec: float, song_frac: float) -> float:
    k = kind.lower()
    if "intro" in k:
        return 0.15
    if "outro" in k:
        return max(0.18, 0.62 * (1.0 - 0.72 * frac_in_sec))
    if "pre" in k:
        base = 0.70 if occ == 1 else 0.86
        return min(0.94, base + 0.10 * frac_in_sec)
    if "chorus" in k:
        if occ == 1:
            return 0.84
        if occ == 2:
            return 0.96
        return 0.98 if song_frac < 0.85 else 0.82
    if "bridge" in k:
        return 0.54 + 0.22 * frac_in_sec
    # Verse
    if occ == 1:
        return 0.28 if frac_in_sec < 0.5 else 0.46
    if occ == 2:
        return 0.58 + 0.08 * frac_in_sec
    return 0.52 + 0.20 * frac_in_sec


def auto_compose_arrangement(
    song_dir: Path,
    *,
    song_id: str | None = None,
    lane: int = 0,
    fx_preset: dict | None = None,
    measure_bass: bool = True,
) -> dict[str, Any]:
    """Programmatically compose an arced, non-dissonant Causal 808 arrangement for any song folder."""
    analysis = json.loads((song_dir / "analysis.json").read_text(encoding="utf-8"))
    song_meta = json.loads((song_dir / "song.json").read_text(encoding="utf-8")) if (song_dir / "song.json").is_file() else {}
    sid = song_id or str(song_meta.get("id") or song_dir.name)
    title = str(analysis.get("title") or song_meta.get("title") or song_dir.name)
    artist = str(analysis.get("artist") or song_meta.get("artist") or "")
    bpm = float(analysis.get("bpm") or 100.0)
    key_str = str(analysis.get("key") or "C major")
    root_pc, mode, scale_pcs = parse_key(key_str)

    ext = analysis.get("extraction") or {}
    raw_beats = [float(x) for x in (ext.get("beats") or [])]
    raw_downbeats = [float(x) for x in (analysis.get("downbeats") or ext.get("downbeats") or [])]
    if not raw_beats and raw_downbeats:
        for a, b in zip(raw_downbeats, raw_downbeats[1:]):
            for k in range(4):
                raw_beats.append(a + (b - a) * k / 4.0)
    if not raw_beats:
        step = 60.0 / max(50.0, bpm)
        raw_beats = [i * step for i in range(320)]
    if not raw_downbeats:
        raw_downbeats = raw_beats[::4]

    rows = _extract_word_rows(analysis)
    if not rows:
        raise ValueError(f"Song {song_dir.name} has no word-timed lyrics in analysis.json")

    first_vox = rows[0]["t0"]
    last_vox = rows[-1]["t1"]
    t0_anchor = 0.0
    for db in raw_downbeats:
        if db <= first_vox + 0.12:
            t0_anchor = db
        else:
            break
    t1_end = min(raw_beats[-1] + 2.0, last_vox + 10.0)

    beats_abs = [b for b in raw_beats if t0_anchor - 0.02 <= b <= t1_end]
    beats_rel = [round(b - t0_anchor, 4) for b in beats_abs]
    n_beats = len(beats_rel)
    if n_beats < 16:
        raise ValueError(f"Song {song_dir.name} has too few beats ({n_beats})")

    # Build normalized section timeline from lyricRegions (or 8-bar fallback)
    raw_regions = analysis.get("lyricRegions") or (analysis.get("publishedLyrics") or {}).get("regions") or []
    sections = []
    occ_counts: dict[str, int] = {}
    for reg in raw_regions:
        rt0 = float(reg.get("startMs", 0)) / 1000.0
        rt1 = float(reg.get("endMs", 0)) / 1000.0
        if rt1 <= t0_anchor or rt0 >= t1_end:
            continue
        kind = str(reg.get("kind") or "verse").lower()
        occ_counts[kind] = occ_counts.get(kind, 0) + 1
        s0 = _nearest_idx(beats_abs, max(t0_anchor, rt0))
        s1 = max(s0 + 4, _nearest_idx(beats_abs, min(t1_end, rt1)))
        sections.append({
            "kind": kind,
            "occ": occ_counts[kind],
            "label": f"{kind.replace('-', ' ').title()} {occ_counts[kind]}",
            "t0": max(0.0, rt0 - t0_anchor),
            "t1": min(t1_end - t0_anchor, rt1 - t0_anchor),
            "s0": s0,
            "s1": min(n_beats - 1, s1),
        })
    if not sections:
        # Synthesize a classic 5-part arc if lyricRegions are missing
        kinds = [("verse", 1), ("chorus", 1), ("verse", 2), ("chorus", 2), ("outro", 1)]
        chunk = max(8, n_beats // len(kinds))
        for idx, (kind, occ) in enumerate(kinds):
            s0 = idx * chunk
            s1 = n_beats - 1 if idx == len(kinds) - 1 else min(n_beats - 1, (idx + 1) * chunk - 1)
            sections.append({
                "kind": kind,
                "occ": occ,
                "label": f"{kind.title()} {occ}",
                "t0": beats_rel[s0],
                "t1": beats_rel[s1],
                "s0": s0,
                "s1": s1,
            })

    # Measure bass pitch class per beat (real bass.wv!) for strict harmonic non-dissonance
    bass_pcs = measure_bass_pcs_per_beat(song_dir / "bass.wv", beats_abs, scale_pcs) if measure_bass else [None] * n_beats
    lead_pitch = analysis.get("leadPitch")

    # Identify vocal-active beats (to prioritize vocal gaps during sparse verses!)
    vox_active = [False] * n_beats
    for r in rows:
        for w in r["words"]:
            if w["t1"] < t0_anchor or w["t0"] > t1_end:
                continue
            s_a = _nearest_idx(beats_abs, w["t0"])
            s_b = _nearest_idx(beats_abs, w["t1"])
            for s in range(max(0, s_a), min(n_beats, s_b + 1)):
                vox_active[s] = True

    # Run the Evocative Words & Phrases Pass (imagery + vocal belt/pitch peaks + hook weight + loopability!)
    lead_mono_evoc = None
    if measure_bass and (song_dir / "guide.wv").is_file():
        try:
            g_arr = read_audio_f32(song_dir / "guide.wv")
            g0 = int(round(t0_anchor * SR))
            g1 = min(len(g_arr), int(round(t1_end * SR)))
            lead_mono_evoc = g_arr[g0:g1].mean(axis=1)
        except Exception:
            lead_mono_evoc = None
    evocative = extract_evocative_phrases(analysis, lead_mono=lead_mono_evoc, t0_anchor=t0_anchor, t1_end=t1_end)

    # Harvest candidate phrases per section — driven by the Evocative Words & Phrases pass!
    lanes: list[dict] = []
    lane_by_id: dict[str, dict] = {}
    section_lanes: dict[int, list[dict]] = {}
    callback_pool: list[dict] = []

    def add_evoc_lane(ev: dict, sec_idx: int, tone: str, origin_echo: bool) -> dict | None:
        t0_a, t1_a = float(ev["t0Abs"]), float(ev["t1Abs"])
        if t0_a < t0_anchor - 0.1 or t1_a > t1_end:
            return None
        lbl = str(ev["phrase"]).strip()
        if len(lbl) < 2:
            return None
        for ex in section_lanes.get(sec_idx, []):
            if ex["label"].lower() == lbl.lower():
                return ex
        t0_r = round(max(0.0, t0_a - t0_anchor), 3)
        t1_r = round(max(t0_r + 0.15, t1_a - t0_anchor), 3)
        dur = round(min(2.1, max(0.30, (t1_r - t0_r) + 0.10)), 3)
        st_start = _nearest_idx(beats_abs, t0_a)
        st_unlock = min(n_beats - 1, max(st_start + 1, _nearest_idx(beats_abs, t1_a)))
        lid = f"ac-{sec_idx}-{st_start}-{len(lanes)}"
        lane_obj = {
            "id": lid,
            "label": lbl,
            "color": PALETTE[len(lanes) % len(PALETTE)],
            "t0": t0_r,
            "t1": t1_r,
            "dur": dur,
            "step_start": st_start,
            "step_unlock": st_unlock,
            "tone": tone,
            "originEcho": origin_echo,
            "muted": False,
            "solo": False,
            "gain": 1.0,
            "custom": False,
            "pitchClass": ev.get("pitchClass"),
            "sectionIdx": sec_idx,
            "evocativeScore": ev.get("score", 0.0),
            "evocativeReasons": ev.get("reasons", []),
        }
        lanes.append(lane_obj)
        lane_by_id[lid] = lane_obj
        section_lanes.setdefault(sec_idx, []).append(lane_obj)
        return lane_obj

    # Pre-seed top evocative single words per section (clean, hypnotic 808 triggers — zero corny phrase chops!)
    for sec_idx, sec in enumerate(sections):
        kind = sec["kind"]
        occ = sec["occ"]
        sec_words = [
            e for e in evocative
            if (e["t0Abs"] - t0_anchor) >= sec["t0"] - 0.35 and (e["t0Abs"] - t0_anchor) <= sec["t1"] + 0.25
        ]
        # Pick up to 3 distinct evocative single words for this section
        picked: list[dict] = []
        for e in sec_words:
            if all(e["norm"] != p["norm"] for p in picked):
                picked.append(e)
            if len(picked) >= 3:
                break

        default_tone = "clean" if (kind == "verse" and occ == 1) else ("kanye" if ("chorus" in kind or "pre" in kind) else "wide")
        for idx_h, ev in enumerate(picked):
            t_pick = "wide" if (idx_h == 0 and kind == "verse") else ("kanye" if idx_h == len(picked) - 1 else default_tone)
            pl = add_evoc_lane(ev, sec_idx, tone=t_pick, origin_echo=(idx_h == 0 or "chorus" in kind))
            if idx_h == 0 and pl is not None and all(pl["label"].lower() != c["label"].lower() for c in callback_pool):
                callback_pool.append(pl)

    # Sort callback pool by evocative score so the most haunting words lead Pre-Ch 2 & Peak Chorus!
    callback_pool.sort(key=lambda x: (-float(x.get("evocativeScore", 0.0)), x["step_unlock"]))
    callback_pool = callback_pool[:5]

    # Now place hits section-by-section using the Arced Intensity + Non-Dissonance Algorithm!
    hits: list[dict] = []
    seen_keys: set[tuple[str, float]] = set()
    nd_stats = {"consonant": 0, "snapped": 0, "vetoed": 0}
    section_summary = []

    def try_place(lane_obj: dict, step_f: float, vel: float, force_snap: bool = True) -> bool:
        sf = round(step_f * 2.0) / 2.0
        if sf < lane_obj["step_unlock"] or sf >= n_beats:
            return False
        key = (lane_obj["id"], sf)
        if key in seen_keys:
            return False
        bi = max(0, min(n_beats - 1, int(round(sf))))
        status, shift_st = harmonic_check(lane_obj.get("pitchClass"), bass_pcs[bi], scale_pcs)
        if status == "veto":
            nd_stats["vetoed"] += 1
            return False
        if status == "snap":
            if not force_snap:
                nd_stats["vetoed"] += 1
                return False
            nd_stats["snapped"] += 1
        else:
            nd_stats["consonant"] += 1
        seen_keys.add(key)
        hit = {"laneId": lane_obj["id"], "step": sf, "vel": round(max(0.28, min(0.98, vel)), 3)}
        if shift_st != 0:
            hit["shiftSt"] = shift_st
        hits.append(hit)
        return True

    def place_run(lane_obj: dict, s_start: float, s_end: float, stride: float, decay: float = 0.87, vel0: float = 0.94, gaps_only: bool = False) -> int:
        placed = 0
        s = max(float(lane_obj["step_unlock"]), float(s_start))
        vel = vel0
        while s <= s_end + 1e-4:
            bi = max(0, min(n_beats - 1, int(round(s))))
            if (not gaps_only) or (not vox_active[bi]):
                if try_place(lane_obj, s, vel):
                    placed += 1
                    vel = max(0.32, vel * decay)
            s = round((s + stride) * 2.0) / 2.0
        return placed

    for sec_idx, sec in enumerate(sections):
        kind = sec["kind"]
        occ = sec["occ"]
        s0, s1 = sec["s0"], sec["s1"]
        sec_len = max(1, s1 - s0 + 1)
        mid_s = s0 + sec_len // 2
        song_frac = s0 / max(1.0, float(n_beats))
        intensity = _section_intensity(kind, occ, 0.5, song_frac)
        local = section_lanes.get(sec_idx, [])
        earlier_cb = [l for l in callback_pool if l["step_unlock"] <= s0]
        sec_hits_before = len(hits)

        if "intro" in kind:
            pass  # Strictly causal: zero echoes before vocals start
        elif "verse" in kind and occ == 1:
            # Verse 1A: sparse 2x gap-fill; Verse 1B: first 1x/2x hook chant + turnaround overlap
            if local:
                place_run(local[0], local[0]["step_unlock"], min(mid_s + 2, s1), stride=2.0, decay=0.84, vel0=0.90, gaps_only=True)
            if len(local) >= 2:
                place_run(local[1], max(mid_s, local[1]["step_unlock"]), s1, stride=1.0, decay=0.86, vel0=0.92, gaps_only=False)
            if len(local) >= 3:
                place_run(local[2], max(s1 - 6, local[2]["step_unlock"]), min(n_beats - 1, s1 + 1), stride=2.0, decay=0.86, vel0=0.94)
        elif "verse" in kind and occ == 2:
            # Verse 2: held 1x verse-local chants (4-8 kicks) + Verse 1 callback at turnaround
            for idx_l, ln in enumerate(local[:2]):
                span_a = max(s0, ln["step_unlock"])
                span_b = min(s1, span_a + 7)
                place_run(ln, span_a, span_b, stride=1.0, decay=0.87, vel0=0.94)
            if earlier_cb:
                place_run(earlier_cb[0], max(s1 - 8, earlier_cb[0]["step_unlock"]), s1, stride=1.0, decay=0.87, vel0=0.90)
        elif "verse" in kind or "bridge" in kind:
            # Verse 3 / Bridge: 2-bar breath reset, then 1/2x (2x/kick) stutter build + earlier callback!
            breath_s = min(s1, s0 + 6)
            target_l = local[0] if local else (earlier_cb[0] if earlier_cb else None)
            if target_l:
                place_run(target_l, max(breath_s, target_l["step_unlock"]), min(s1, breath_s + 8), stride=0.5, decay=0.91, vel0=0.92)
            if earlier_cb:
                cb = earlier_cb[0]
                place_run(cb, max(breath_s + 1, cb["step_unlock"]), min(s1, breath_s + 9), stride=0.5, decay=0.90, vel0=0.84)
        elif "pre" in kind:
            # Pre-Chorus 1: 2x -> held 1x ramp; Pre-Chorus 2+: held 1x / 1/2x callback plateau into peak!
            if occ == 1:
                if local:
                    place_run(local[0], local[0]["step_unlock"], mid_s, stride=2.0, decay=0.87, vel0=0.92)
                if len(local) >= 2:
                    place_run(local[1], max(mid_s, local[1]["step_unlock"]), s1, stride=1.0, decay=0.89, vel0=0.94)
            else:
                # Peak Build Pre-Chorus 2: lock earlier vivid callback words on steady 1x -> 1/2x coil!
                cb_list = earlier_cb[:2] if earlier_cb else local[:2]
                if cb_list:
                    place_run(cb_list[0], max(s0, cb_list[0]["step_unlock"]), s1, stride=1.0, decay=0.90, vel0=0.90)
                if len(cb_list) >= 2:
                    place_run(cb_list[1], max(mid_s, cb_list[1]["step_unlock"]), s1, stride=0.5, decay=0.91, vel0=0.82)
        elif "chorus" in kind:
            # Chorus 1: interleaved call-and-response (2 hooks, NEVER flat single-word spam!)
            # Peak Chorus 2+: full plateau combining interleaved chorus hooks + held callback bed!
            hooks = [l for l in local if l["step_unlock"] <= s1]
            if len(hooks) >= 2:
                h1, h2 = hooks[0], hooks[1]
                stride = 2.0 if occ == 1 else 1.0
                place_run(h1, max(s0, h1["step_unlock"]), s1, stride=stride, decay=0.90, vel0=0.94)
                place_run(h2, max(s0 + (1.0 if stride == 2.0 else 0.5), h2["step_unlock"]), s1, stride=stride, decay=0.90, vel0=0.88)
            elif hooks:
                place_run(hooks[0], max(s0, hooks[0]["step_unlock"]), s1, stride=1.0, decay=0.90, vel0=0.94)
            # Peak chorus sustained callback bed from earlier sections
            if occ >= 2 and earlier_cb:
                for idx_c, cb in enumerate(earlier_cb[:2]):
                    place_run(cb, max(s0 + idx_c * 2, cb["step_unlock"]), s1, stride=1.0, decay=0.92, vel0=0.76)
        elif "outro" in kind:
            # Outro wind-down: step down to 2x -> 4x spaced callbacks with smooth fadeout
            cb_out = earlier_cb[:2] if earlier_cb else local[:1]
            if cb_out:
                place_run(cb_out[0], max(s0, cb_out[0]["step_unlock"]), mid_s, stride=2.0, decay=0.84, vel0=0.78)
                place_run(cb_out[0], max(mid_s + 2, cb_out[0]["step_unlock"]), s1, stride=4.0, decay=0.80, vel0=0.58)

        section_summary.append({
            "label": sec["label"],
            "kind": kind,
            "intensity": round(intensity, 2),
            "steps": [s0, s1],
            "hits": len(hits) - sec_hits_before,
        })

    # Build clean fixed-loop tabs matching sections
    loops = []
    for idx, sec in enumerate(sections):
        s0 = (sec["s0"] // 4) * 4
        span = max(16, min(32, (((sec["s1"] - s0 + 1) + 3) // 4) * 4))
        loops.append({
            "id": f"sec_{idx}",
            "name": sec["label"],
            "sub": f"{min(span, max(8, n_beats - s0))} kicks · intensity {int(round(section_summary[idx]['intensity'] * 100))}%",
            "startStep": s0,
            "len": min(span, max(8, n_beats - s0)),
        })

    fx = dict(KANYE_CHOIR_FX)
    if fx_preset:
        fx.update(fx_preset)

    return {
        "v": 4,
        "songId": sid,
        "title": title,
        "artist": artist,
        "bpm": round(bpm, 2),
        "key": key_str,
        "lane": lane,
        "t0Anchor": round(t0_anchor, 4),
        "t1End": round(t1_end, 4),
        "activeLoopId": loops[0]["id"] if loops else "sec_0",
        "fxPreset": "kanye_choir",
        "fx": fx,
        "knobs": {
            "preRollMs": -2,
            "lead": 82,
            "kick": 44,
            "tamb": 0,
            "echo": 46,
            "fmPad": 64,
            "fmSub": 80,
            "hvBass": 0,
            "acc": 0,
            "space": 28,
        },
        "beatsAbs": beats_abs,
        "beatsRel": beats_rel,
        "loops": loops,
        "lanes": lanes,
        "hits": hits,
        "sectionsSummary": section_summary,
        "nonDissonanceStats": nd_stats,
        "callbacks": [l["label"] for l in callback_pool],
        "evocativePhrases": evocative[:16],
    }


def render_simple_kick(
    n_samples: int,
    beats_abs: list[float],
    t0_anchor: float,
    drums_path: Path | None = None,
    sections_summary: list[dict] | None = None,
) -> tuple[np.ndarray, list[tuple[int, int, float]]]:
    """Synthesize a clean, punchy simple steady kick locked to the song's beat grid.

    Respects real drum breaks (if `drums.wv` is silent on a beat, the simple kick breathes too!)
    and returns both the stereo audio buffer and exact `(frame, 0, vel)` trigger tuples for
    native `PartialSynth` sidechain breathing.
    """
    # Clean tight analog sub-punch kick (122 Hz -> 47 Hz pitch drop + tiny 2.2 ms click, zero boom mud!)
    k_len = int(0.24 * SR)
    kt = np.arange(k_len, dtype=np.float64) / SR
    f_env = 47.0 + 95.0 * np.exp(-kt / 0.022)
    phase = 2.0 * np.pi * np.cumsum(f_env) / SR
    body = np.sin(phase) * np.exp(-kt / 0.078) * (1.0 - np.exp(-kt / 0.0018))
    click = np.sin(2.0 * np.pi * 1650.0 * kt) * np.exp(-kt / 0.0028) * 0.24
    kick_one = (body * 0.92 + click).astype(np.float32)
    kick_one /= float(np.max(np.abs(kick_one))) + 1e-6

    # Optionally check original drums.wv energy so we respect genuine drum-drop breaks
    drums_env = None
    if drums_path and drums_path.is_file():
        try:
            dm = read_audio_f32(drums_path).mean(axis=1)
            drums_env = dm
        except Exception:
            drums_env = None

    buf = np.zeros((n_samples, 2), dtype=np.float32)
    triggers: list[tuple[int, int, float]] = []
    outro_start = None
    if sections_summary:
        for sec in sections_summary:
            if "outro" in sec.get("kind", ""):
                outro_start = sec["steps"][0]

    for bi, bt_abs in enumerate(beats_abs):
        t_rel = bt_abs - t0_anchor
        if t_rel < -0.005:
            continue
        frame = int(round(max(0.0, t_rel) * SR))
        if frame >= n_samples:
            break

        # Respect genuine drum-less breaks only if drums.wv is almost completely silent across the whole bar
        vel = 0.88 if (bi % 4 == 0) else 0.78
        if outro_start is not None and bi >= outro_start:
            frac = (bi - outro_start) / max(1.0, float(len(beats_abs) - outro_start))
            vel *= max(0.0, 1.0 - frac * 1.15)
            if vel < 0.15:
                continue
        if drums_env is not None and bi >= 8:
            d0 = max(0, int((bt_abs - 0.15) * SR))
            d1 = min(len(drums_env), int((bt_abs + 0.35) * SR))
            if d1 > d0 + 100 and float(np.sqrt(np.mean(drums_env[d0:d1] ** 2))) < 0.006:
                # Genuine break in song drums -> drop kick cleanly for contrast!
                continue

        cnt = min(k_len, n_samples - frame)
        if cnt > 0:
            buf[frame : frame + cnt, 0] += kick_one[:cnt] * vel
            buf[frame : frame + cnt, 1] += kick_one[:cnt] * vel
            triggers.append((frame, 0, vel))

    return buf, triggers


def render_wavetable_ambient_pad(
    song_dir: Path,
    t0_anchor: float,
    n_samples: int,
    bpm: float,
    kick_triggers: list[tuple[int, int, float]] | None = None,
) -> np.ndarray:
    """Render an airier, ambient cathedral pad version of the song via real C++ `PartialSynth` + `.kfm` stems!"""
    from desk_audio import DeskAudio, FP
    from stem_wavetable import DIRECT_PARAM_SPECS, DIRECT_PARAM_DEFAULTS, SYNTH_MODE_BY_ID

    by_id = {s["id"]: s["idx"] for s in DIRECT_PARAM_SPECS}

    def mk_params(**kw) -> list[float]:
        vals = list(DIRECT_PARAM_DEFAULTS)
        for k, v in kw.items():
            vals[by_id[k]] = float(v)
        return vals

    # Harder warm analog distortion with STRICTLY ZERO DETUNE (unison=0.00):
    #   - unison=0.00 -> 100% pitch-locked for the singer (zero wobble/ambiguity)
    #   - drive=0.42 -> rich warm tube/tape saturation across melodic ambient pad stems
    #   - shimmer=0.56 -> pure phase-locked +12 st octave air + smooth blur (0.84) + cathedral hall (0.76)
    airy_pad_params = mk_params(
        cutoff=0.62, res=0.10, sweep=0.0, drive=0.42,
        unison=0.00, shimmer=0.56, pad_blur=0.84, breathe=0.28,
        reverb=0.76, attack=0.04, width=0.88,
    )
    # Warm saturated bass-pad for bass.kfm (100% in-tune root, thick analog harmonic drive!)
    warm_bass_params = mk_params(
        cutoff=0.38, res=0.08, sweep=0.0, drive=0.52,
        unison=0.00, sub=0.54, pad_blur=0.64, breathe=0.26,
        reverb=0.18, attack=0.08, width=0.30,
    )

    stem_specs = []
    i0 = int(round(t0_anchor * SR))
    i1 = i0 + n_samples

    # Slot 0: silent drum slot (drums replaced by our simple kick!)
    silent_drums = np.zeros((2, n_samples), dtype=np.float32)
    stem_specs.append(("drums", silent_drums, True, None, None, 0.0, 0.0))

    for sname in ("bass", "guitar", "piano", "other"):
        wv_p = song_dir / f"{sname}.wv"
        kfm_p = song_dir / f"{sname}.kfm"
        if not (wv_p.is_file() and kfm_p.is_file()):
            continue
        arr = read_audio_f32(wv_p)
        seg = np.zeros((n_samples, 2), dtype=np.float32)
        if i0 < len(arr):
            avail = min(n_samples, len(arr) - i0)
            seg[:avail] = arr[i0 : i0 + avail]
        is_bass = (sname == "bass")
        params = warm_bass_params if is_bass else airy_pad_params
        gain = 0.88 if is_bass else 0.78
        intensity = 0.88 if is_bass else 0.96
        stem_specs.append((sname, seg.T.copy(), False, kfm_p, params, intensity, gain))

    if len(stem_specs) <= 1:
        # Fallback if a song doesn't have .kfm files yet
        return np.zeros((n_samples, 2), dtype=np.float32)

    def to_i16_interleaved(arr_2t: np.ndarray) -> np.ndarray:
        st = np.clip(arr_2t.T, -1.0, 1.0) * 32767.0
        return np.ascontiguousarray(np.rint(st), dtype=np.int16).reshape(-1)

    audio = DeskAudio()
    try:
        audio.call("master", -1.0, 0)
        audio.call("backing_volume", 1.0)
        audio.call("backing_enabled", 1)
        # Mute slot 0 (original drums) so ONLY our airy wavetable pad stems render!
        audio.set_backing_stem_mutes(1)
        audio.reset_stem_synths()

        bed = sum(s[1] for s in stem_specs[1:])
        dur_s = n_samples / float(SR)
        region = dict(start=0.0, end=dur_s, bpm=bpm, loop=False, track="pad", beat_zero=0.0, downbeats=())
        audio.prepare_track(to_i16_interleaved(bed), None, region)
        audio.stage_backing_stems([(to_i16_interleaved(s[1]), s[2]) for s in stem_specs])

        direct_code = SYNTH_MODE_BY_ID["direct"]["code"]
        for idx, (sname, _pcm, is_d, kfm_p, params, intensity, gain) in enumerate(stem_specs):
            if is_d or kfm_p is None:
                continue
            # PartialSynth streams from frame 0 of the `.kfm` — offset our trimmed slice if t0_anchor > 0!
            # Since `stage_stem_partials` reads from frame 0, slice the `.kfm` in memory or stage full-length
            # starting at t0_anchor via seek! Let's use `read_obp` + sliced `.kfm` temp file for exact alignment!
            audio.set_stem_mode(idx, direct_code, 0)
            audio.set_stem_params(idx, params)
            audio.set_stem_xy(idx, 0.0, 1.0, intensity)
            audio.set_stem_gain(idx, gain)

        # Stage `.kfm` files trimmed cleanly to [t0_anchor, t0_anchor + dur_s] so sample alignment is 0.0 ms!
        from stem_wavetable import OBP_HOP, ObpData, read_obp, write_obp
        import tempfile

        with tempfile.TemporaryDirectory(dir="/mnt/storage/holmes-tmp" if Path("/mnt/storage/holmes-tmp").is_dir() else None) as td:
            td_p = Path(td)
            f0 = int(round(t0_anchor * SR / OBP_HOP))
            f_len = max(2, int(math.ceil(n_samples / float(OBP_HOP))) + 2)
            for idx, (sname, _pcm, is_d, kfm_p, _params, _intensity, _gain) in enumerate(stem_specs):
                if is_d or kfm_p is None:
                    continue
                obp = read_obp(kfm_p)
                fa = min(f0, max(0, obp.n_frames - 2))
                fb = min(obp.n_frames, fa + f_len)
                sa = min(i0, max(0, obp.n_samples - 1))
                sb = min(obp.n_samples, sa + n_samples)
                tr_slice = None
                no_slice = None
                if obp.transients_i16 is not None:
                    tr_slice = np.zeros((n_samples, 2), dtype=np.int16)
                    avail = min(n_samples, sb - sa)
                    if avail > 0:
                        tr_slice[:avail] = obp.transients_i16[sa : sa + avail]
                if obp.noise_i16 is not None:
                    no_slice = np.zeros((n_samples, 2), dtype=np.int16)
                    avail = min(n_samples, sb - sa)
                    if avail > 0:
                        no_slice[:avail] = obp.noise_i16[sa : sa + avail]
                trimmed = ObpData(
                    sr=obp.sr,
                    hop=obp.hop,
                    n_frames=fb - fa,
                    n_slots=obp.n_slots,
                    n_samples=n_samples,
                    flags=obp.flags,
                    freq_hz=np.ascontiguousarray(obp.freq_hz[fa:fb]),
                    amp_l_q15=np.ascontiguousarray(obp.amp_l_q15[fa:fb]),
                    amp_r_q15=np.ascontiguousarray(obp.amp_r_q15[fa:fb]),
                    phase_diff_q15=np.ascontiguousarray(obp.phase_diff_q15[fa:fb]),
                    transients_i16=tr_slice,
                    noise_i16=no_slice,
                )
                tmp_kfm = td_p / f"{sname}.kfm"
                write_obp(tmp_kfm, trimmed)
                audio.stage_stem_partials(idx, tmp_kfm)

            if kick_triggers:
                audio.set_drum_hits(kick_triggers)

            audio.call("stage_lane", -1)
            audio.call("stage_backing_enabled", 1)
            audio.call("stage_backing_mix", 1, 0)
            audio.call("launch_at", -1, 0)
            audio.call("transport", 0, 1)

            left = np.zeros(n_samples, dtype=np.float32)
            right = np.zeros(n_samples, dtype=np.float32)
            # Native desk_render requires <=256-sample blocks to avoid internal scratch wrap crackles!
            block = 256
            zeros = [np.zeros(block, dtype=np.float32) for _ in range(4)]
            ptrs = (FP * 4)(*(z.ctypes.data_as(FP) for z in zeros))
            for at in range(0, n_samples, block):
                n = min(block, n_samples - at)
                audio.call("render", ptrs, left[at:].ctypes.data_as(FP), right[at:].ctypes.data_as(FP), n)

        out = np.column_stack((left, right)).astype(np.float32)
        # Clean sub-rumble cut + silky 8.5 kHz damping filter keeps the heavier analog drive warm & crackle-free
        out = lp(hp(out, 36.0, 2), 8500.0, 2)
        return out
    finally:
        audio.close()


def _rubberband_shift(mono: np.ndarray, semitones: float) -> np.ndarray:
    if abs(semitones) < 0.01 or len(mono) < 256:
        return mono.astype(np.float32, copy=True)
    ratio = float(2.0 ** (semitones / 12.0))
    raw = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
            "-af", f"rubberband=pitch={ratio:.6f}:formant=preserved:pitchq=quality:window=short",
            "-f", "f32le", "-",
        ],
        input=mono.astype("<f4").tobytes(),
        capture_output=True,
        check=True,
    ).stdout
    y = np.frombuffer(raw, dtype="<f4").astype(np.float32, copy=True)
    if len(y) > len(mono):
        return y[: len(mono)]
    if len(y) < len(mono):
        return np.pad(y, (0, len(mono) - len(y)))
    return y


def _add_stereo(buf: np.ndarray, seg: np.ndarray, t_sec: float, gain: float = 1.0, pan: float = 0.0, haas_ms: float = 0.0) -> None:
    i0 = int(round(t_sec * SR))
    if i0 >= len(buf) or i0 + len(seg) <= 0:
        return
    ang = (pan + 1.0) * 0.25 * np.pi
    gL, gR = float(np.cos(ang) * gain), float(np.sin(ang) * gain)
    hs = int(round(abs(haas_ms) * SR / 1000.0))
    for ch, (gg, sh) in enumerate([(gL, 0 if haas_ms >= 0 else hs), (gR, hs if haas_ms >= 0 else 0)]):
        s0 = i0 + sh
        src0 = max(0, -s0)
        dst0 = max(0, s0)
        cnt = min(len(seg) - src0, len(buf) - dst0)
        if cnt > 0:
            buf[dst0 : dst0 + cnt, ch] += seg[src0 : src0 + cnt] * gg


def _fade_clip(x: np.ndarray, fi_ms: float = 12.0, fo_ms: float = 75.0) -> np.ndarray:
    y = x.copy()
    fi = min(int(fi_ms * SR / 1000.0), len(y) // 4)
    fo = min(int(fo_ms * SR / 1000.0), len(y) // 3)
    if fi > 1:
        y[:fi] *= np.sin(np.linspace(0, np.pi / 2, fi, dtype=np.float32))
    if fo > 1:
        y[-fo:] *= np.maximum(0.0, np.cos(np.linspace(0, np.pi / 2, fo, dtype=np.float32)))
    return y


def _kanye_grit(mono: np.ndarray, drive: float = 4.6) -> np.ndarray:
    x = bp(mono, 320.0, 3600.0, 2)
    rms = float(np.sqrt(np.mean(x**2))) + 1e-6
    x = x / (rms * 3.8)
    y = np.tanh(x * drive + 0.14 * x * x)
    y = lp(y, 2850.0, 2)
    y_rms = float(np.sqrt(np.mean(y**2))) + 1e-6
    return (y * (rms / y_rms) * 0.80).astype(np.float32)


def render_autocomposed_808_echoes(arr: dict, lead_mono: np.ndarray, n_samples: int) -> np.ndarray:
    """Render Auto-Composed Causal 808 hits with Kanye Distorted Choir FX & non-dissonant pitch snaps."""
    beats_rel = arr["beatsRel"]
    fx = arr.get("fx") or KANYE_CHOIR_FX
    kn = arr.get("knobs") or {}
    bpm = float(arr.get("bpm") or 100.0)
    pre_s = float(kn.get("preRollMs", -2)) / 1000.0
    lanes_by_id = {l["id"]: l for l in arr["lanes"]}

    def step_time(sf: float) -> float:
        if sf <= 0:
            return beats_rel[0]
        i0 = int(math.floor(sf))
        frac = sf - i0
        if i0 >= len(beats_rel) - 1:
            return beats_rel[-1] + (sf - (len(beats_rel) - 1)) * (60.0 / max(50.0, bpm))
        return beats_rel[i0] + frac * (beats_rel[i0 + 1] - beats_rel[i0])

    clip_cache: dict[str, np.ndarray] = {}
    for l in arr["lanes"]:
        off = max(0, int((float(l["t0"]) - 0.014) * SR))
        sd = max(int(0.08 * SR), int(float(l["dur"]) * SR))
        seg = lead_mono[off : min(n_samples, off + sd)].copy()
        if len(seg) < 128:
            clip_cache[l["id"]] = np.zeros(128, dtype=np.float32)
            continue
        seg = _fade_clip(seg, 12.0, min(75.0, float(l["dur"]) * 350.0))
        rms = float(np.sqrt(np.mean(seg**2))) + 1e-6
        seg *= min(2.4, max(0.65, 0.21 / rms))
        clip_cache[l["id"]] = hp(seg, 135.0, 2)

    kanye_cache: dict[str, np.ndarray] = {}
    shift_cache: dict[tuple[str, float], np.ndarray] = {}

    def get_shifted(lid: str, seg: np.ndarray, st: float, hp_hz: float = 110.0, lp_hz: float = 12000.0) -> np.ndarray:
        k = (lid, round(st, 2), int(hp_hz), int(lp_hz))
        if k not in shift_cache:
            y = _rubberband_shift(seg, st)
            if hp_hz > 90.0:
                y = hp(y, hp_hz, 2)
            if lp_hz < 11000.0:
                y = lp(y, lp_hz, 2)
            shift_cache[k] = y
        return shift_cache[k]

    buf = np.zeros((n_samples, 2), dtype=np.float32)
    hmix = float(fx.get("harmonyMix", 50)) / 100.0
    tune = float(fx.get("tuneAmt", 70)) / 100.0
    h_scale = hmix * (0.45 + 0.55 * tune)

    # 1. Origin echoes
    for l in arr["lanes"]:
        if l.get("muted") or not l.get("originEcho"):
            continue
        seg = clip_cache[l["id"]]
        if l.get("tone") == "kanye":
            if l["id"] not in kanye_cache:
                kanye_cache[l["id"]] = _kanye_grit(seg)
            _add_stereo(buf, kanye_cache[l["id"]], float(l["t0"]) + 0.012, gain=0.86 * 0.86)
        else:
            _add_stereo(buf, seg, float(l["t0"]) + 0.012, gain=0.86 * 0.74 * 0.86, haas_ms=13.0)

    # 2. Placed Causal 808 hits (+ non-dissonant pitch snap + Kanye Distorted Choir -Oct/+5th!)
    for h in arr["hits"]:
        l = lanes_by_id.get(h["laneId"])
        if not l or l.get("muted"):
            continue
        seg = clip_cache[l["id"]]
        shift_st = float(h.get("shiftSt", 0))
        if abs(shift_st) >= 0.5:
            seg = get_shifted(l["id"], seg, shift_st, hp_hz=135.0, lp_hz=12000.0)
        t = step_time(float(h["step"])) + pre_s
        vel = float(h.get("vel", 0.90))
        tone = l.get("tone", "clean")
        if tone == "kanye":
            if l["id"] not in kanye_cache and abs(shift_st) < 0.5:
                kanye_cache[l["id"]] = _kanye_grit(seg)
            s_use = kanye_cache[l["id"]] if (abs(shift_st) < 0.5 and l["id"] in kanye_cache) else _kanye_grit(seg)
            _add_stereo(buf, s_use, t, gain=vel * 0.86)
        elif tone == "wide":
            _add_stereo(buf, seg, t, gain=vel * 0.74 * 0.86, haas_ms=13.0)
        else:
            _add_stereo(buf, seg, t, gain=vel * 0.86)

        if h_scale > 0.02:
            # Kanye Distorted Choir: -12 st warm chest sub-octave + +7 st consonant fifth
            low_seg = get_shifted(l["id"], seg, -12.0 + shift_st, hp_hz=110.0, lp_hz=1650.0)
            fth_seg = get_shifted(l["id"], seg, +7.0 + shift_st, hp_hz=280.0, lp_hz=5400.0)
            _add_stereo(buf, low_seg, t + 0.008, gain=vel * 0.86 * 0.46 * h_scale, pan=-0.30, haas_ms=-8.0)
            _add_stereo(buf, fth_seg, t + 0.008, gain=vel * 0.86 * 0.36 * h_scale, pan=+0.55, haas_ms=+9.0)

    # 3. Backing Vocals FX Chain (Distortion + Polish + Analog Decaying Stereo Delay)
    mix = max(0.0, min(1.0, float(fx.get("echoMix", 86)) / 100.0))
    dist = max(0.0, min(100.0, float(fx.get("dist", 76))))
    dist_tone = max(900.0, min(8500.0, float(fx.get("distTone", 2500))))
    polish = max(0.0, min(1.0, float(fx.get("polish", 74)) / 100.0))
    delay_div = float(fx.get("delayDiv", 1.0))
    delay_decay = max(0.0, min(0.82, float(fx.get("delayDecay", 50)) / 100.0))
    delay_mix = max(0.0, min(1.0, float(fx.get("delayMix", 44)) / 100.0))

    wet = buf.copy()
    if dist > 1.0:
        rms = float(np.sqrt(np.mean(wet**2))) + 1e-6
        k = 1.0 + (dist / 100.0) * 8.5
        norm = wet / (rms * 3.5)
        shaped = lp(np.tanh(norm * k + 0.14 * (dist / 100.0) * norm * norm), dist_tone, 2)
        s_rms = float(np.sqrt(np.mean(shaped**2))) + 1e-6
        wet = (shaped * (rms / s_rms)).astype(np.float32)

    if polish > 0.02:
        wet = wet + bp(wet, 2100.0, 3900.0, 2) * (0.28 * polish) + hp(wet, 6500.0, 2) * (0.55 * polish)
        rms_g = float(np.sqrt(np.mean(wet**2))) + 1e-6
        ck = 1.0 + 1.8 * polish
        wet = np.tanh(wet / (rms_g * 4.5) * ck) * (rms_g * 4.5 / np.tanh(ck))

    if delay_div > 0 and delay_mix > 0.01:
        beat_s = 60.0 / max(50.0, bpm)
        dL = int(round(min(1.85, max(0.06, beat_s * delay_div)) * SR))
        dR = int(round(min(1.92, max(0.065, beat_s * delay_div * 1.032)) * SR))
        d_acc = np.zeros_like(wet)
        tap = wet.copy()
        fb = max(0.05, delay_decay)
        gt = 1.0
        for step_k in range(1, 7):
            gt *= fb if step_k > 1 else 1.0
            if gt < 0.025:
                break
            tap = lp(tap, max(1600.0, 3200.0 - step_k * 260.0), 2)
            oL, oR = dL * step_k, dR * step_k
            if oL < n_samples:
                d_acc[oL:, 0] += tap[: n_samples - oL, 0 if step_k % 2 == 1 else 1] * (gt * 0.85)
            if oR < n_samples:
                d_acc[oR:, 1] += tap[: n_samples - oR, 1 if step_k % 2 == 1 else 0] * (gt * 0.85)
        wet = wet + d_acc * (delay_mix * 0.78)

    fx_out = (buf * (1.0 - mix * 0.72) + wet * (mix * 1.08)).astype(np.float32)

    # 4. 1.9s stereo hall reverb
    ir_len = int(1.9 * SR)
    rt = np.arange(ir_len, dtype=np.float32) / SR
    rng = np.random.default_rng(77)
    ir = bp(
        np.column_stack((
            rng.standard_normal(ir_len) * np.exp(-3.3 * rt) * (1.0 - np.exp(-rt / 0.014)),
            rng.standard_normal(ir_len) * np.exp(-3.1 * rt) * (1.0 - np.exp(-rt / 0.016)),
        )).astype(np.float32),
        180.0,
        4200.0,
        2,
    )
    ir /= np.sqrt(np.sum(ir**2, axis=0)) + 1e-9

    echo_g = float(kn.get("echo", 46)) / 100.0
    space_g = float(kn.get("space", 28)) / 100.0
    e_scaled = fx_out * echo_g
    rev = np.column_stack((
        fftconvolve(e_scaled[:, 0], ir[:, 0], mode="full")[:n_samples],
        fftconvolve(e_scaled[:, 1], ir[:, 1], mode="full")[:n_samples],
    )).astype(np.float32) * space_g
    return e_scaled + rev


def render_autocomposed_song(
    song_dir: Path,
    out_dir: Path,
    slug: str,
    *,
    arrangement: dict | None = None,
) -> dict[str, Any]:
    """Render full-song Auto-Composed Causal 808 + Airy Wavetable Ambient Pad + Simple Kick MP3s."""
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path("/mnt/storage/holmes-tmp/autocompose-render")
    tmp_dir.mkdir(parents=True, exist_ok=True)

    arr = arrangement or auto_compose_arrangement(song_dir)
    t0_anchor = float(arr["t0Anchor"])
    t1_end = float(arr["t1End"])
    n_samples = int(round((t1_end - t0_anchor) * SR))
    i0 = int(round(t0_anchor * SR))

    guide_full = read_audio_f32(song_dir / "guide.wv")
    lead_st = np.zeros((n_samples, 2), dtype=np.float32)
    if i0 < len(guide_full):
        avail = min(n_samples, len(guide_full) - i0)
        lead_st[:avail] = guide_full[i0 : i0 + avail]
    # Normalize lead vocal cleanly to -18 dBFS target so every song sits at a consistent studio level
    l_rms = float(np.sqrt(np.mean(lead_st**2))) + 1e-6
    lead_st *= min(2.2, max(0.55, 0.135 / l_rms))
    lead_mono = lead_st.mean(axis=1)

    # 1. Replace song drums with simple steady beat-locked kick
    kick_st, kick_triggers = render_simple_kick(
        n_samples, arr["beatsAbs"], t0_anchor, drums_path=song_dir / "drums.wv", sections_summary=arr["sectionsSummary"]
    )
    kick_st *= 0.42

    # 2. Render Airy Wavetable Ambient Pad via real C++ PartialSynth on the song's .kfm stems!
    pad_st = render_wavetable_ambient_pad(song_dir, t0_anchor, n_samples, bpm=float(arr["bpm"]), kick_triggers=kick_triggers)
    p_rms = float(np.sqrt(np.mean(pad_st**2))) + 1e-6
    if p_rms > 1e-4:
        pad_st *= min(2.5, max(0.35, 0.13 / p_rms))

    # 3. Render Auto-Composed Causal 808 Vocal Echoes with Kanye Distorted Choir FX
    echo_st = render_autocomposed_808_echoes(arr, lead_mono, n_samples)
    e_rms = float(np.sqrt(np.mean(echo_st**2))) + 1e-6
    if e_rms > 1e-4:
        echo_st *= min(2.4, max(0.45, 0.105 / e_rms))

    # Smooth 2.0s fadeout at end
    f_out = min(int(2.0 * SR), n_samples // 4)
    if f_out > 1:
        ramp = np.linspace(1.0, 0.0, f_out, dtype=np.float32)[:, None]
        for buf in (lead_st, kick_st, pad_st, echo_st):
            buf[-f_out:] *= ramp

    full_mix = soft_limit(lead_st * 0.90 + pad_st * 0.85 + kick_st + echo_st * 1.10, ceiling=0.94)
    bed_mix = soft_limit(pad_st * 0.95 + kick_st, ceiling=0.94)

    def _save_mp3(fname: str, stereo: np.ndarray) -> str:
        wp = tmp_dir / f"{slug}-{fname}.wav"
        wavfile.write(wp, SR, stereo.astype(np.float32))
        mp3_p = out_dir / f"{slug}-{fname}.mp3"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(wp), "-c:a", "libmp3lame", "-b:a", "192k", str(mp3_p)],
            check=True,
        )
        wp.unlink(missing_ok=True)
        return mp3_p.name

    full_mp3 = _save_mp3("full", full_mix)
    bed_mp3 = _save_mp3("ambient-pad-kick", bed_mix)

    meta = {
        "slug": slug,
        "songId": arr["songId"],
        "title": arr["title"],
        "artist": arr["artist"],
        "bpm": arr["bpm"],
        "key": arr["key"],
        "durationSec": round(n_samples / float(SR), 1),
        "fullMp3": full_mp3,
        "bedMp3": bed_mp3,
        "fullRmsDb": round(rms_db(full_mix), 1),
        "padRmsDb": round(rms_db(pad_st), 1),
        "echoRmsDb": round(rms_db(echo_st), 1),
        "laneCount": len(arr["lanes"]),
        "hitCount": len(arr["hits"]),
        "callbacks": arr["callbacks"],
        "evocativePhrases": arr.get("evocativePhrases", [])[:12],
        "sections": arr["sectionsSummary"],
        "nonDissonance": arr["nonDissonanceStats"],
    }
    (out_dir / f"{slug}-arrangement.json").write_text(json.dumps(arr, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta
