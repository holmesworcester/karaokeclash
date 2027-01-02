"""Cue-point resolution exclusively from `.oke` directives (lyric-anchored or bar-anchored).

Cue points live solely in the `.oke` file (`cue in ...` / `cue out ...`).
Lyric-anchored cues snap to exact bar boundaries around the matched words:
  - `cue in [N bars before] "<phrase>" [#occ]` -> downbeat of the bar where `<phrase>` begins (minus N bars)
  - `cue out after "<phrase>" [#occ]`          -> end of the bar where `<phrase>` finishes (never interrupts a singer!)

Also provides `suggest_chorus_cues_oke(analysis)` for auto-assigning safe chorus-end
cue points during song ingestion.
"""
from __future__ import annotations

import bisect
from collections import Counter
import math
import re
from typing import Any

from clip_clock import grid_position
import oke

_WORD_RE = re.compile(r"[a-z0-9']+")


def _tokens(text: str) -> list[str]:
    return [t.strip("'") for t in _WORD_RE.findall(str(text or "").lower()) if t.strip("'")]


def _recording_words(rec: dict[str, Any] | None) -> list[tuple[str, float, float, str]]:
    """Extract flat ordered list of `(token, start_sec, end_sec, raw_text)` from a song's lyric rows."""
    if not rec:
        return []
    rows = rec.get("rows")
    if isinstance(rows, dict):
        lines = rows.get("lead") or next(iter(rows.values()), ())
    elif isinstance(rows, (list, tuple)):
        lines = rows
    else:
        return []

    out: list[tuple[str, float, float, str]] = []
    for row in lines or ():
        if not isinstance(row, (list, tuple)) or len(row) < 2:
            continue
        words, spans = row[0], row[1]
        if not isinstance(words, (list, tuple)) or not isinstance(spans, (list, tuple)):
            continue
        for w_txt, sp in zip(words, spans):
            if not isinstance(sp, (list, tuple)) or len(sp) < 2:
                continue
            t0 = float(sp[0]) / 1000.0
            t1 = float(sp[1]) / 1000.0
            toks = _tokens(str(w_txt))
            if not toks:
                continue
            for tok in toks:
                out.append((tok, t0, t1, str(w_txt)))
    return out


def _find_phrase_indices(
    words: list[tuple[str, float, float, str]],
    phrase: str,
    occurrence: int = 1,
) -> tuple[int, int] | None:
    """Locate the N-th (1-indexed) occurrence of `phrase` in aligned song words.
    Returns `(first_word_index, last_word_index)` (inclusive) or None.
    """
    needle = _tokens(phrase)
    if not needle or len(words) < len(needle):
        return None
    n = len(needle)
    found = 0
    for i in range(len(words) - n + 1):
        if all(words[i + k][0] == needle[k] for k in range(n)):
            found += 1
            if found == occurrence:
                return i, i + n - 1
    # Fallback: if requested occurrence > count, snap to the last occurrence
    if found > 0:
        for i in range(len(words) - n, -1, -1):
            if all(words[i + k][0] == needle[k] for k in range(n)):
                return i, i + n - 1
    return None


def _find_phrase_span(
    words: list[tuple[str, float, float, str]],
    phrase: str,
    occurrence: int = 1,
) -> tuple[float, float] | None:
    """Locate the N-th (1-indexed) occurrence of `phrase` in aligned song words.
    Returns `(first_word_start_sec, last_word_end_sec)` or None.
    """
    idx_span = _find_phrase_indices(words, phrase, occurrence)
    if idx_span is None:
        return None
    i0, i1 = idx_span
    return words[i0][1], words[i1][2]


def _bar_bounds_for_time(rec: dict[str, Any] | None, t_sec: float, *, tol: float = 0.0) -> tuple[int, float, float]:
    """Return `(1-indexed bar_num, bar_start_sec, bar_end_sec)` containing `t_sec`."""
    if not rec:
        bar_num = max(1, int((t_sec + tol) // 2.0) + 1)
        return bar_num, (bar_num - 1) * 2.0, bar_num * 2.0
    bars = [float(b) for b in (rec.get("downbeats") or ()) if math.isfinite(b)]
    if len(bars) >= 2:
        idx = bisect.bisect_right(bars, t_sec + tol) - 1
        idx = max(0, min(len(bars) - 2, idx))
        return idx + 1, bars[idx], bars[idx + 1]
    bpm = float(rec.get("bpm") or 120.0)
    bar_len = 240.0 / max(40.0, bpm)
    origin = float(rec.get("beat_zero") or 0.0)
    idx = max(0, int(math.floor((t_sec - origin + tol) / bar_len)))
    return idx + 1, origin + idx * bar_len, origin + (idx + 1) * bar_len


def _bar_beat_for_time(rec: dict[str, Any] | None, t_sec: float) -> tuple[int, float]:
    """Return `(1-indexed bar_num, 1-indexed beat_in_bar in [1.0, 5.0))`."""
    b_num, b0, b1 = _bar_bounds_for_time(rec, t_sec, tol=0.0)
    frac = (t_sec - b0) / max(1e-6, b1 - b0)
    return b_num, 1.0 + 4.0 * max(0.0, min(0.999, frac))


def _phrase_landing_bar(
    rec: dict[str, Any] | None,
    words: list[tuple[str, float, float, str]],
    first_idx: int,
) -> tuple[int, float]:
    """Return `(bar_num, beat)` where the vocal phrase at `first_idx` actually lands.

    A 1-word pickup starting on beat >= 4.15 whose following word lands on bar+1
    belongs to `bar + 1` (so cutting before `bar + 1` cleanly drops the pickup).
    """
    b_num, bt = _bar_beat_for_time(rec, words[first_idx][1])
    if bt >= 4.15 and first_idx + 1 < len(words):
        b_next, bt_next = _bar_beat_for_time(rec, words[first_idx + 1][1])
        if b_next == b_num + 1:
            return b_next, bt_next
    return b_num, bt


def _bar_start_end(rec: dict[str, Any] | None, bar_num: int) -> tuple[float, float]:
    """Return `(bar_start_sec, bar_end_sec)` for a 1-indexed `bar_num`."""
    idx = max(0, int(bar_num) - 1)
    if rec:
        bars = [float(b) for b in (rec.get("downbeats") or ()) if math.isfinite(b)]
        if len(bars) >= 2:
            if idx + 1 < len(bars):
                return bars[idx], bars[idx + 1]
            step = bars[-1] - bars[-2]
            extra = idx - (len(bars) - 2)
            return bars[-2] + extra * step, bars[-1] + extra * step
        bpm = float(rec.get("bpm") or 120.0)
        bar_len = 240.0 / max(40.0, bpm)
        origin = float(rec.get("beat_zero") or 0.0)
        return origin + idx * bar_len, origin + (idx + 1) * bar_len
    return idx * 2.0, (idx + 1) * 2.0


def short_cue_label(cue: dict[str, Any], kind: str) -> str:
    """Compact scannable button label (e.g. 'b2 Intro', 'b50 C2 (A)', 'b153 Max')."""
    bar = cue.get("bar")
    prefix = f"b{int(bar)}" if bar is not None else ""
    label = str(cue.get("label") or "").strip()
    if label:
        base = f"{prefix} {label}" if (prefix and not label.lower().startswith(f"b{int(bar)}")) else label
    else:
        phrase = str(cue.get("phrase") or "").strip()
        if phrase:
            words = phrase.split()
            short = " ".join(words[-2:]) if kind == "out" and len(words) > 2 else " ".join(words[:2])
            if len(short) > 12:
                short = short[:11].rstrip() + "…"
            base = f"{prefix} {short}".strip()
        else:
            base = prefix or ("In" if kind == "in" else "Out")
    if cue.get("auto") and "(A)" not in base:
        return f"{base} (A)"
    return base


def format_mmss(seconds: float) -> str:
    s = max(0, int(round(float(seconds or 0.0))))
    return f"{s // 60}:{s % 60:02d}"


def cue_tooltip(cue: dict[str, Any], kind: str) -> str:
    """Rich multi-line hover tooltip describing a cue point from `.oke`."""
    bar = cue.get("bar")
    label = str(cue.get("label") or "").strip()
    t_sec = cue.get("time_sec")
    phrase = str(cue.get("phrase") or "").strip()
    occ = int(cue.get("match") or 1)
    before = cue.get("beforeBars")
    entry_anchor = str(cue.get("anchor") or "").strip().lower()
    desc = str(cue.get("description") or "").strip()

    head_parts = [f"Cue {'In' if kind == 'in' else 'Out'}"]
    if label:
        head_parts.append(label)
    if bar is not None:
        head_parts.append(f"Bar {int(bar)}")
    if cue.get("auto"):
        head_parts.append("Auto (A)")
    head = " · ".join(head_parts)
    if t_sec is not None:
        head += f" ({format_mmss(t_sec)})"

    lines = [head]
    if phrase:
        occ_tag = f" #{occ}" if occ > 1 else ""
        if kind == "in":
            if before:
                lines.append(f"{before} bars before “{phrase}”{occ_tag}")
            else:
                lines.append(f"At “{phrase}”{occ_tag}")
        else:
            if entry_anchor == "before":
                lines.append(f"Barline before “{phrase}”{occ_tag}")
            else:
                lines.append(f"End of bar after “{phrase}”{occ_tag}")
    if desc:
        lines.append(desc)
    return "\n".join(lines)


def resolve_oke_cues(text: str, rec: dict[str, Any] | None = None) -> dict[str, Any]:
    """Parse `cue in` / `cue out` lines exclusively from `.oke` text and resolve bar + seconds."""
    raw_ins, raw_outs = oke.parse_cues(text)
    words = _recording_words(rec) if (raw_ins or raw_outs) else []
    start_off = float(rec.get("start", 0.0) or 0.0) if rec else 0.0

    def _resolve(entry: dict[str, Any], kind: str) -> dict[str, Any]:
        out = dict(entry)
        if "phrase" in entry:
            idx_span = _find_phrase_indices(words, entry["phrase"], int(entry.get("match") or 1))
            if idx_span is not None:
                i0, i1 = idx_span
                w_start, w_end = words[i0][1], words[i1][2]
                if kind == "in":
                    b_num, _ = _phrase_landing_bar(rec, words, i0)
                    before = int(entry.get("beforeBars") or 0)
                    target_bar = max(1, b_num - before)
                    t0, _ = _bar_start_end(rec, target_bar)
                    out["bar"] = target_bar
                    out["time_sec"] = round(max(0.0, t0 - start_off), 3)
                elif str(entry.get("anchor") or "").lower() == "before":
                    # Cut at the barline immediately BEFORE the next vocal phrase resumes
                    # (ignoring late beat-4 pickups that belong to the incoming bar).
                    b_next, _ = _phrase_landing_bar(rec, words, i0)
                    target_bar = max(1, b_next - 1)
                    _, b1 = _bar_start_end(rec, target_bar)
                    out["bar"] = target_bar
                    out["time_sec"] = round(max(0.0, b1 - start_off), 3)
                else:
                    # Anchor to the core of the closing word (65% point) so a barline-ending
                    # word or 50ms tail never jumps into an empty next bar.
                    anchor_t = words[i1][1] + 0.65 * max(0.0, w_end - words[i1][1])
                    b_num, _, b1 = _bar_bounds_for_time(rec, anchor_t, tol=0.0)
                    out["bar"] = b_num
                    out["time_sec"] = round(max(0.0, b1 - start_off), 3)
                return out
        if "bar" in entry:
            t0, t1 = _bar_start_end(rec, int(entry["bar"]))
            t = t0 if kind == "in" else t1
            out["time_sec"] = round(max(0.0, t - start_off), 3)
        return out

    cue_ins = [_resolve(c, "in") for c in raw_ins]
    cue_outs = [_resolve(c, "out") for c in raw_outs]
    return {
        "cue_ins": cue_ins,
        "cue_outs": cue_outs,
        "default_in_bar": cue_ins[0].get("bar") if cue_ins else None,
        "default_out_bar": cue_outs[0].get("bar") if cue_outs else None,
    }


def _recording_for_song(desk, song_key: str | None) -> dict[str, Any] | None:
    """Return recording dict with `rows` and `downbeats` for lyric-anchored `.oke` cue resolution."""
    if not song_key:
        return None
    rec = desk.songs.get(song_key) or (desk.versions.extra.get(song_key) if hasattr(desk, "versions") else None)
    if isinstance(rec, dict) and rec.get("rows") and rec.get("downbeats"):
        return rec
    rec_id = (getattr(desk, "recordings", None) or {}).get(song_key, song_key)
    pl = getattr(desk, "playlist_songs", None)
    if pl is not None and isinstance(rec_id, str) and rec_id.startswith("playlist-"):
        try:
            analysis = pl.analysis(rec_id)
            if isinstance(analysis, dict) and analysis.get("rows"):
                return analysis
        except Exception:
            pass
    return rec if isinstance(rec, dict) else None


def resolve_item_cues(desk, item: dict[str, Any] | None) -> dict[str, Any]:
    """Resolve Cue-In and Cue-Out points EXCLUSIVELY from a playlist item's `.oke` text."""
    if not item:
        return {"cue_ins": [], "cue_outs": [], "default_in_bar": None, "default_out_bar": None}
    text = item.get("pieceText")
    if text is None and hasattr(desk, "compose_view"):
        text = desk.compose_view._entry_text(item)
    if not text:
        return {"cue_ins": [], "cue_outs": [], "default_in_bar": None, "default_out_bar": None}
    rec = _recording_for_song(desk, item.get("song"))
    return resolve_oke_cues(text, rec)


def current_song_bar(desk) -> float:
    """Return the current 1-indexed fractional bar of the active track (0.0 if not ready)."""
    if not getattr(desk, "ready", False) or not getattr(desk, "backing", None):
        return 0.0
    region = desk.backing
    pos = float(desk.playhead_position())
    rec_t = float(region.get("start", 0.0) or 0.0) + pos
    return float(grid_position(region, rec_t)) + 1.0


def cue_target_seconds(desk, region: dict[str, Any] | None, cue: dict[str, Any]) -> float:
    """Convert a resolved cue point into playback seconds offset from `region['start']`."""
    if region:
        start = float(region.get("start", 0.0) or 0.0)
        end = float(region.get("end", 0.0) or 0.0)
        dur = max(0.0, end - start)
        t_sec = cue.get("time_sec")
        if t_sec is not None and math.isfinite(float(t_sec)) and 0.0 <= float(t_sec) <= max(dur + 0.5, 1.0):
            return max(0.0, min(dur, float(t_sec)))
        bar = cue.get("bar")
        if bar is not None:
            abs_t = float(grid_position(region, max(0.0, float(bar) - 1.0), inverse=True))
            return max(0.0, min(dur, abs_t - start))
    return max(0.0, float(cue.get("time_sec") or 0.0))


def cue_is_past(cue: dict[str, Any], cur_bar: float, cur_sec: float, *, kind: str) -> bool:
    """True when the active song's playhead has moved past this cue point."""
    t_sec = cue.get("time_sec")
    if t_sec is not None and math.isfinite(float(t_sec)) and float(t_sec) > 0.0:
        if cur_sec > float(t_sec) + 0.15:
            return True
    bar = cue.get("bar")
    if bar is not None and cur_bar > 0.0:
        threshold = float(bar) + (0.85 if kind == "out" else 0.15)
        if cur_bar > threshold:
            return True
    return False


def next_upcoming_cue_out(
    cue_outs: list[dict[str, Any]],
    cur_bar: float,
    cur_sec: float,
    selected_bar: int | None = None,
) -> dict[str, Any] | None:
    """Pick the next upcoming Cue-Out ahead of the playhead (preferring an explicit future selection)."""
    if not cue_outs:
        return None
    upcoming = [c for c in cue_outs if not cue_is_past(c, cur_bar, cur_sec, kind="out")]
    if not upcoming:
        return None
    if selected_bar is not None:
        picked = next((c for c in upcoming if c.get("bar") is not None and int(c["bar"]) == int(selected_bar)), None)
        if picked is not None:
            return picked
    return upcoming[0]


def suggest_chorus_cues_oke(analysis: dict[str, Any]) -> list[str]:
    """Generate singer-safe lyric-anchored `.oke` `cue in` / `cue out` lines for ingestion.

    Uses `chorus_detect.detect_choruses(analysis)` (published Genius/LRC choruses ->
    fuzzy word-stream repeated-section clustering with title/structure scoring ->
    structural vocal-section breaks). For each chorus exit:
      - If the next vocal section resumes within 0..4 bars (including same-bar beat-1
        resolutions), emits `cue out before "<next vocal phrase>"` so the exit snaps to
        the exact barline before the next verse begins (never interrupting the next singer
        and cleanly dropping beat-4 pickups).
      - If there is a long instrumental break/drop/solo (> 4 bars) or no further vocals,
        emits `cue out after "<closing chorus phrase>"` so we exit tightly pre-break.
    """
    import chorus_detect

    words = _recording_words(analysis)
    if not words:
        return []
    lines_out: list[str] = []

    bars = [float(b) for b in (analysis.get("downbeats") or ()) if math.isfinite(b)]
    total_bars = max(1, len(bars) - 1) if len(bars) >= 2 else _bar_bounds_for_time(analysis, words[-1][2])[0]

    # Cue-In: 4 bars before the first lyric phrase (snapped to bar >= 1)
    first_phrase = " ".join(w[3] for w in words[:4]).replace('"', "").strip()
    if first_phrase:
        b_first, _ = _phrase_landing_bar(analysis, words, 0)
        if b_first > 4:
            lines_out.append(f'  cue in auto 4 bars before "{first_phrase}" "Intro" // 4-bar runway before opening vocal')
        else:
            lines_out.append('  cue in auto bar 1 "Intro" // Song opening')

    detected = chorus_detect.detect_choruses(analysis)
    choruses = list(detected.get("choruses") or ())
    src = detected.get("source") or "none"

    # Compute final vocal bar (tight full-song exit right after final sung words)
    last_w = words[-1]
    final_anchor = last_w[1] + 0.65 * max(0.0, last_w[2] - last_w[1])
    final_bar, _, _ = _bar_bounds_for_time(analysis, final_anchor, tol=0.0)

    def _occ_index(phrase: str, target_first_idx: int) -> int:
        needle = _tokens(phrase)
        if not needle:
            return 1
        occ = 0
        for p_i in range(0, target_first_idx + 1):
            if p_i + len(needle) <= len(words) and all(words[p_i + k][0] == needle[k] for k in range(len(needle))):
                occ += 1
        return max(1, occ)

    def _emit_after(last_i: int, short: str, desc: str) -> tuple[int, str] | None:
        lo_i = max(0, last_i - 3)
        phrase = " ".join(words[k][3] for k in range(lo_i, last_i + 1)).replace('"', "").strip()
        if not phrase:
            return None
        w_anchor = words[last_i][1] + 0.65 * max(0.0, words[last_i][2] - words[last_i][1])
        b_num, _, _ = _bar_bounds_for_time(analysis, w_anchor, tol=0.0)
        occ = _occ_index(phrase, lo_i)
        occ_str = f" #{occ}" if occ > 1 else ""
        return b_num, f'  cue out auto after "{phrase}"{occ_str} "{short}" // {desc} (bar {b_num})'

    def _emit_before(next_first_i: int, short: str, desc: str) -> tuple[int, str] | None:
        hi_i = min(len(words), next_first_i + 4)
        phrase = " ".join(words[k][3] for k in range(next_first_i, hi_i)).replace('"', "").strip()
        if not phrase:
            return None
        b_next, _ = _phrase_landing_bar(analysis, words, next_first_i)
        b_num = max(1, b_next - 1)
        occ = _occ_index(phrase, next_first_i)
        occ_str = f" #{occ}" if occ > 1 else ""
        return b_num, f'  cue out auto before "{phrase}"{occ_str} "{short}" // {desc} (bar {b_num})'

    # Filter candidate choruses with singer-momentum & proportional-velocity rules:
    # - Skip tiny intro-only hooks before bar 16 on full-length songs when >=3 choruses exist
    # - Enforce >= 8 bars spacing between consecutive cue-outs
    # - Don't place an early cut within <= 5 bars of the final vocal end (let vocals finish!)
    # Each candidate: (target_bar, mode, word_idx, short_hint, desc)
    candidates: list[tuple[int, str, int, str, str]] = []
    for idx, ch in enumerate(choruses, 1):
        end_s = float(ch.get("endMs", 0.0)) / 1000.0
        if end_s <= 0.0:
            continue
        last_i = chorus_detect._closing_word_index(words, end_s)
        if last_i is None:
            continue
        w_anchor = words[last_i][1] + 0.65 * max(0.0, words[last_i][2] - words[last_i][1])
        b_chorus, _, _ = _bar_bounds_for_time(analysis, w_anchor, tol=0.0)
        span_bars = max(1, b_chorus - int(ch.get("startBar") or b_chorus) + 1)
        if total_bars >= 64 and b_chorus <= 16 and span_bars < 10 and len(choruses) >= 3:
            continue
        sec_lbl = str(ch.get("label") or f"Chorus {idx}")
        short_prefix = "Sec" if src == "structure-breaks" else "C"

        # Prefer `before <next vocal>` when the next vocal resumes within 0..4 bars (or collides
        # inside the same bar), and `after <closing phrase>` before long breaks (>4 bars) or EOF.
        mode = "after"
        word_idx = last_i
        b_target = b_chorus
        desc = f"End of {sec_lbl}"
        if last_i + 1 < len(words):
            nxt_i = last_i + 1
            b_next, _ = _phrase_landing_bar(analysis, words, nxt_i)
            gap_bars = b_next - b_chorus - 1
            if b_next == b_chorus or (0 <= gap_bars <= 4):
                mode = "before"
                word_idx = nxt_i
                b_target = max(1, b_next - 1)
                desc = f"Before next vocal after {sec_lbl}"
        candidates.append((b_target, mode, word_idx, f"{short_prefix}{len(candidates) + 1}", desc))

    # Deduplicate / space out candidates (>= 8 bars apart) and avoid cutting right before final vocals
    selected: list[tuple[int, str, int, str, str]] = []
    for b_num, mode, word_idx, short, desc in candidates:
        if selected and (b_num - selected[-1][0]) < 8:
            if (b_num - selected[-1][0]) <= 4:
                selected[-1] = (b_num, mode, word_idx, selected[-1][3], desc)
            continue
        if 0 < (final_bar - b_num) <= 5:
            continue
        selected.append((b_num, mode, word_idx, short, desc))

    # Renumber cleanly as C1..Cn (or Sec1..Secn)
    short_prefix = "Sec" if src == "structure-breaks" else "C"
    for i, (b_num, mode, word_idx, _, desc) in enumerate(selected, 1):
        short = f"{short_prefix}{i}" if len(selected) > 1 else ("Chorus" if short_prefix == "C" else "End")
        emitted = _emit_before(word_idx, short, desc) if mode == "before" else _emit_after(word_idx, short, desc)
        if emitted is not None:
            lines_out.append(emitted[1])

    # Always append a tight final vocal-end cue-out if vocals continue >= 6 bars past the last chorus
    # (or if no choruses were detected at all)
    if not selected or (final_bar - selected[-1][0]) >= 6:
        emitted = _emit_after(len(words) - 1, "End", "Tight exit after final vocals")
        if emitted is not None:
            lines_out.append(emitted[1])

    return lines_out
