"""Multi-layer chorus detector for Karaoke Playground 4 ingestion and `.oke` cue auto-assignment.

Combines three layers in priority order:
  1. Published Genius / LRC `lyricRegions` (`chorus`, or `refrain` when no chorus exists).
  2. Fuzzy word-stream repeated-section clustering + chorus scoring (title-word match,
     4/8/16-bar structure, recurrence spread, pre-chorus demotion, and optional stem RMS energy).
     Works uniformly on both line-grouped LRC rows and 1-word-per-row Whisper transcripts.
  3. Structural vocal-section break fallback when a song has no repeating lyric blocks.
"""
from __future__ import annotations

import bisect
from collections import Counter, defaultdict
import math
import re
from typing import Any

_WORD_RE = re.compile(r"[a-z0-9']+")

_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "been", "but", "by", "can", "could",
    "did", "do", "does", "for", "from", "get", "got", "had", "has", "have", "he",
    "her", "him", "his", "i", "if", "in", "into", "is", "it", "its", "just", "let",
    "me", "my", "no", "not", "now", "of", "on", "one", "or", "our", "out", "she",
    "so", "some", "that", "the", "their", "them", "then", "there", "these", "they",
    "this", "to", "too", "up", "us", "was", "we", "were", "what", "when", "where",
    "who", "will", "with", "would", "you", "your", "im", "i'm", "you're", "don't",
    "dont", "can't", "cant", "it's", "that's", "i'll", "we're", "ain't", "aint",
})

_FILLER = frozenset({
    "oh", "ooh", "oooh", "ah", "aah", "aaah", "la", "na", "uh", "huh", "yeah", "yea",
    "ya", "hey", "ay", "ayy", "woah", "whoa", "da", "do", "ha", "heh", "mm", "mmm",
    "hm", "hmm", "yo", "yuh", "eh", "ow", "aw",
})


def tokens(text: str) -> list[str]:
    return [t.strip("'") for t in _WORD_RE.findall(str(text or "").lower()) if t.strip("'")]


def extract_words(analysis: dict[str, Any]) -> list[tuple[str, float, float, str]]:
    """Return flat ordered `[(norm_token, start_sec, end_sec, raw_word), ...]`."""
    rows = analysis.get("rows")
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
            if not (math.isfinite(t0) and math.isfinite(t1)):
                continue
            raw = str(w_txt)
            toks = tokens(raw)
            for tok in toks:
                out.append((tok, t0, max(t0, t1), raw))
    return out


def _bar_len_sec(analysis: dict[str, Any]) -> float:
    bars = [float(b) for b in (analysis.get("downbeats") or ()) if math.isfinite(b)]
    if len(bars) >= 3:
        diffs = sorted(b - a for a, b in zip(bars, bars[1:]) if b > a)
        if diffs:
            return max(0.8, min(6.0, diffs[len(diffs) // 2]))
    bpm = float(analysis.get("bpm") or 120.0)
    return 240.0 / max(40.0, bpm)


def bar_for_time(analysis: dict[str, Any], t_sec: float) -> int:
    """Return 1-indexed bar number containing `t_sec`."""
    bars = [float(b) for b in (analysis.get("downbeats") or ()) if math.isfinite(b)]
    if len(bars) >= 2:
        idx = bisect.bisect_right(bars, t_sec + 0.04) - 1
        idx = max(0, min(len(bars) - 2, idx))
        return idx + 1
    bar_s = _bar_len_sec(analysis)
    origin = float(analysis.get("beat_zero") or 0.0)
    return max(1, int(math.floor((t_sec - origin + 0.04) / bar_s)) + 1)


def _song_duration(analysis: dict[str, Any], words: list[tuple[str, float, float, str]]) -> float:
    bars = [float(b) for b in (analysis.get("downbeats") or ()) if math.isfinite(b)]
    dur = bars[-1] if bars else 0.0
    if words:
        dur = max(dur, words[-1][2])
    if analysis.get("seconds"):
        dur = max(dur, float(analysis["seconds"]))
    return max(dur, 1.0)


def _closing_word_index(words: list[tuple[str, float, float, str]], end_s: float) -> int | None:
    """Return index of the final word genuinely belonging to a region ending at `end_s`.

    Never swallows the opening word of the next verse/line that starts at or after `end_s`.
    """
    best: int | None = None
    for k, (_, t0, t1, _) in enumerate(words):
        mid = 0.5 * (t0 + t1)
        if t1 <= end_s + 0.04 or (t0 < end_s - 0.03 and mid <= end_s + 0.02):
            best = k
        elif t0 > end_s + 0.05:
            break
    return best


def _closing_phrase(words: list[tuple[str, float, float, str]], end_s: float, n_words: int = 4) -> str:
    last_i = _closing_word_index(words, end_s)
    if last_i is None:
        return ""
    lo_i = max(0, last_i - (n_words - 1))
    return " ".join(words[k][3] for k in range(lo_i, last_i + 1)).replace('"', "").strip()


def _closing_bar(analysis: dict[str, Any], words: list[tuple[str, float, float, str]], end_s: float) -> int:
    """Return 1-indexed bar containing the final sung word of the region.

    Uses the word's 65% point so a vowel tail spilling 50ms past a barline doesn't
    bump the cue-out into an empty extra bar.
    """
    last_i = _closing_word_index(words, end_s)
    if last_i is not None:
        _, t0, t1, _ = words[last_i]
        anchor = t0 + 0.65 * max(0.0, t1 - t0)
        return bar_for_time(analysis, anchor)
    return bar_for_time(analysis, max(0.0, end_s - 0.05))


def _segment_phrases(
    analysis: dict[str, Any],
    words: list[tuple[str, float, float, str]],
) -> list[dict[str, Any]]:
    """Segment timed words into phrase units (~1 line / 1-2 bars each).

    Works cleanly for both line-grouped LRC rows and 1-word-per-row Whisper rows.
    """
    bar_s = _bar_len_sec(analysis)
    raw_rows = analysis.get("rows")
    rows = (raw_rows.get("lead") or next(iter(raw_rows.values()), ())) if isinstance(raw_rows, dict) else (raw_rows or ())
    non_empty = [r for r in (rows or ()) if isinstance(r, (list, tuple)) and len(r) >= 2 and r[0] and r[1]]
    avg_len = (sum(len(r[0]) for r in non_empty) / len(non_empty)) if non_empty else 0.0

    phrases: list[dict[str, Any]] = []
    if non_empty and avg_len >= 2.2:
        # Respect existing lyric line boundaries, splitting only on big internal pauses.
        split_gap = max(1.4, 0.75 * bar_s)
        for r_words, r_spans in non_empty:
            cur_toks: list[str] = []
            cur_t0: float | None = None
            cur_t1: float = 0.0
            for w_txt, sp in zip(r_words, r_spans):
                if not isinstance(sp, (list, tuple)) or len(sp) < 2:
                    continue
                t0, t1 = float(sp[0]) / 1000.0, float(sp[1]) / 1000.0
                toks = tokens(str(w_txt))
                if not toks:
                    continue
                if cur_toks and (t0 - cur_t1) >= split_gap:
                    phrases.append({
                        "tokens": tuple(cur_toks),
                        "bag": Counter(cur_toks),
                        "start": cur_t0,
                        "end": cur_t1,
                    })
                    cur_toks = []
                    cur_t0 = None
                if cur_t0 is None:
                    cur_t0 = t0
                cur_t1 = max(cur_t1, t1)
                cur_toks.extend(toks)
            if cur_toks and cur_t0 is not None:
                phrases.append({
                    "tokens": tuple(cur_toks),
                    "bag": Counter(cur_toks),
                    "start": cur_t0,
                    "end": cur_t1,
                })
        return phrases

    # 1-word-per-row Whisper stream: group into natural sung phrases by pause + bar duration.
    pause_cut = min(0.65, max(0.32, 0.30 * bar_s))
    cur_toks = []
    cur_t0 = None
    cur_t1 = 0.0
    for tok, t0, t1, _ in words:
        if cur_toks and cur_t0 is not None:
            gap = t0 - cur_t1
            span = t1 - cur_t0
            if (gap >= pause_cut
                    or (span >= 1.8 * bar_s and len(cur_toks) >= 4)
                    or len(cur_toks) >= 10):
                phrases.append({
                    "tokens": tuple(cur_toks),
                    "bag": Counter(cur_toks),
                    "start": cur_t0,
                    "end": cur_t1,
                })
                cur_toks = []
                cur_t0 = None
        if cur_t0 is None:
            cur_t0 = t0
        cur_t1 = max(cur_t1, t1)
        cur_toks.append(tok)
    if cur_toks and cur_t0 is not None:
        phrases.append({
            "tokens": tuple(cur_toks),
            "bag": Counter(cur_toks),
            "start": cur_t0,
            "end": cur_t1,
        })
    return phrases


def _close_token(a: str, b: str) -> bool:
    if a == b:
        return True
    la, lb = len(a), len(b)
    if la < 4 or lb < 4 or abs(la - lb) > 1:
        return False
    # Fast edit-distance <= 1 check (catches Whisper plurals & single-letter mishearings)
    if la == lb:
        return sum(c1 != c2 for c1, c2 in zip(a, b)) <= 1
    short, long = (a, b) if la < lb else (b, a)
    i = j = diffs = 0
    while i < len(short) and j < len(long):
        if short[i] == long[j]:
            i += 1
            j += 1
        else:
            diffs += 1
            if diffs > 1:
                return False
            j += 1
    return True


def _phrase_sim(p1: dict[str, Any], p2: dict[str, Any]) -> float:
    t1, t2 = p1["tokens"], p2["tokens"]
    n1, n2 = len(t1), len(t2)
    if n1 == 0 or n2 == 0:
        return 0.0
    if max(n1, n2) > 2.2 * min(n1, n2) + 2:
        return 0.0
    b1, b2 = p1["bag"], p2["bag"]
    exact = sum((b1 & b2).values())
    if exact == 0 and min(n1, n2) >= 3:
        return 0.0
    matched = exact
    if matched < min(n1, n2):
        rem1 = list((b1 - b2).elements())
        rem2 = list((b2 - b1).elements())
        used2 = [False] * len(rem2)
        for w1 in rem1:
            for k, w2 in enumerate(rem2):
                if not used2[k] and _close_token(w1, w2):
                    used2[k] = True
                    matched += 1
                    break
    return (2.0 * matched) / (n1 + n2)


def _title_keywords(title: str) -> set[str]:
    clean = re.sub(r"\s*[\[(][^()\[\]]+[\])]", "", str(title or ""))
    return {t for t in tokens(clean) if len(t) >= 3 and t not in _STOPWORDS and t not in _FILLER}


def _substantive_tokens(toks: list[str] | tuple[str, ...]) -> list[str]:
    return [t for t in toks if t not in _FILLER and len(t) >= 2]


def _published_choruses(
    analysis: dict[str, Any],
    words: list[tuple[str, float, float, str]],
) -> tuple[str, list[dict[str, Any]]] | None:
    """Layer 1: extract chorus (or refrain) spans from `analysis['lyricRegions']`."""
    raw = analysis.get("lyricRegions") or (analysis.get("extraction") or {}).get("regions") or ()
    if not raw:
        return None
    bar_s = _bar_len_sec(analysis)

    def _collect(target: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for reg in raw:
            kind = str(reg.get("kind") or "").strip().lower()
            lbl = str(reg.get("label") or kind).strip()
            lbl_l = lbl.lower()
            if target == "chorus":
                is_hit = (kind == "chorus") or ("chorus" in lbl_l and "pre" not in lbl_l and "post" not in lbl_l)
            else:
                is_hit = (kind == "refrain") or ("refrain" in lbl_l)
            if not is_hit:
                continue
            s_ms = int(reg.get("startMs") or 0)
            e_ms = int(reg.get("endMs") or 0)
            if e_ms <= s_ms:
                continue
            # Merge adjacent split chorus halves only when there's no non-chorus region between them
            if out and (s_ms - out[-1]["endMs"]) <= int(1.2 * bar_s * 1000):
                has_intervening = any(
                    str(r.get("kind") or "").lower() not in (target, "chorus")
                    and int(r.get("startMs") or 0) >= out[-1]["endMs"] - 200
                    and int(r.get("endMs") or 0) <= s_ms + 200
                    for r in raw
                )
                if not has_intervening:
                    out[-1]["endMs"] = max(out[-1]["endMs"], e_ms)
                    continue
            out.append({
                "kind": "chorus",
                "label": lbl or "Chorus",
                "startMs": s_ms,
                "endMs": e_ms,
                "confidence": 0.95 if target == "chorus" else 0.88,
                "source": str(reg.get("source") or f"published-{target}"),
            })
        return out

    choruses = _collect("chorus")
    src = "published-chorus"
    if not choruses:
        refrains = _collect("refrain")
        if len(refrains) >= 2:
            choruses = refrains
            src = "published-refrain"
    if not choruses:
        return None
    for idx, ch in enumerate(choruses, 1):
        ch["label"] = f"Chorus {idx}"
        ch["startBar"] = bar_for_time(analysis, ch["startMs"] / 1000.0)
        ch["endBar"] = _closing_bar(analysis, words, ch["endMs"] / 1000.0)
        ch["closingPhrase"] = _closing_phrase(words, ch["endMs"] / 1000.0)
    return src, choruses


def _fuzzy_repeated_choruses(
    analysis: dict[str, Any],
    words: list[tuple[str, float, float, str]],
    bar_energy: list[float] | None = None,
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]] | None:
    """Layer 2: fuzzy word-stream repeated-section clustering + chorus scoring."""
    phrases = _segment_phrases(analysis, words)
    m = len(phrases)
    if m < 4:
        return None
    bar_s = _bar_len_sec(analysis)
    dur = _song_duration(analysis, words)
    title_kw = _title_keywords(analysis.get("title", ""))

    # Build sparse similarity lookup between phrase pairs separated by >= 2 phrases.
    # For speed on long songs (>250 phrases), index inverted map by token first.
    inv: dict[str, list[int]] = defaultdict(list)
    for idx, p in enumerate(phrases):
        for tok in set(p["tokens"]):
            inv[tok].append(idx)

    sim_map: dict[tuple[int, int], float] = {}
    cand_pairs: set[tuple[int, int]] = set()
    for idxs in inv.values():
        if len(idxs) > 90:
            # Super-common stopword; skip for candidate generation (sim still uses full bag)
            continue
        for a_pos in range(len(idxs)):
            i = idxs[a_pos]
            for b_pos in range(a_pos + 1, len(idxs)):
                j = idxs[b_pos]
                if j - i >= 2:
                    cand_pairs.add((i, j))

    # Also allow nearby exact-size pairs for fuzzy 1-char edit matches on short songs
    for i, j in cand_pairs:
        s = _phrase_sim(phrases[i], phrases[j])
        if s >= 0.52:
            sim_map[(i, j)] = s

    # Extract maximal fuzzy diagonal runs (allowing a 1-phrase skip when the next resumes).
    max_internal_gap = max(6.5, 3.5 * bar_s)
    visited: set[tuple[int, int]] = set()
    runs: list[tuple[int, int, int, int, float]] = []  # (i0, i1, j0, j1, avg_sim)

    for (i, j) in sorted(sim_map):
        if (i, j) in visited:
            continue
        if (i - 1, j - 1) in sim_map:
            continue
        ci, cj = i, j
        i0, j0 = i, j
        sims = [sim_map[(i, j)]]
        visited.add((i, j))
        while True:
            # Don't cross into overlapping self-spans
            if ci + 1 >= j0:
                break
            gap_i = phrases[ci + 1]["start"] - phrases[ci]["end"] if ci + 1 < m else 999.0
            gap_j = phrases[cj + 1]["start"] - phrases[cj]["end"] if cj + 1 < m else 999.0
            if gap_i > max_internal_gap or gap_j > max_internal_gap:
                break
            if (ci + 1, cj + 1) in sim_map:
                ci += 1
                cj += 1
                sims.append(sim_map[(ci, cj)])
                visited.add((ci, cj))
            elif (
                ci + 2 < j0
                and cj + 2 < m
                and (ci + 2, cj + 2) in sim_map
                and (phrases[ci + 2]["start"] - phrases[ci]["end"]) <= max_internal_gap
                and (phrases[cj + 2]["start"] - phrases[cj]["end"]) <= max_internal_gap
            ):
                ci += 2
                cj += 2
                sims.append(sim_map[(ci, cj)])
                visited.add((ci, cj))
            else:
                break
        length = ci - i0 + 1
        if length >= 2:
            runs.append((i0, ci + 1, j0, cj + 1, sum(sims) / len(sims)))

    # Build candidate section families from multi-phrase runs + single-phrase hook clusters.
    families: list[dict[str, Any]] = []

    def _span_bag(a: int, b: int) -> Counter[str]:
        c: Counter[str] = Counter()
        for k in range(a, b):
            c.update(phrases[k]["bag"])
        return c

    def _bag_jaccard(c1: Counter[str], c2: Counter[str]) -> float:
        inter = sum((c1 & c2).values())
        union = sum((c1 | c2).values())
        return (inter / union) if union else 0.0

    # Collect unique spans from runs and merge into families by bag similarity.
    span_list: list[tuple[int, int]] = []
    for i0, i1, j0, j1, _ in sorted(runs, key=lambda r: -(r[1] - r[0])):
        span_list.append((i0, i1))
        span_list.append((j0, j1))

    for a, b in span_list:
        bag = _span_bag(a, b)
        subst = [w for w in bag.elements() if w not in _FILLER and len(w) >= 2]
        if len(subst) < 4:
            continue
        t0, t1 = phrases[a]["start"], phrases[b - 1]["end"]
        if t1 - t0 < 2.0:
            continue
        placed = False
        for fam in families:
            if _bag_jaccard(bag, fam["bag"]) >= 0.42:
                # Merge if overlapping an existing occurrence, otherwise add as a new occurrence
                merged = False
                for idx, (oa, ob) in enumerate(fam["spans"]):
                    if not (b <= oa or a >= ob):
                        na, nb = min(oa, a), max(ob, b)
                        # Avoid runaway merging across huge silence breaks or multi-section glue
                        if phrases[nb - 1]["end"] - phrases[na]["start"] <= max(42.0, 22.0 * bar_s):
                            fam["spans"][idx] = (na, nb)
                        merged = True
                        break
                if not merged:
                    fam["spans"].append((a, b))
                # Use elementwise max (Counter union) rather than sum so family bag
                # stays normalized to 1 occurrence regardless of how many passes merge!
                fam["bag"] = fam["bag"] | bag
                placed = True
                break
        if not placed:
            families.append({"spans": [(a, b)], "bag": Counter(bag), "kind": "multi"})

    # Also capture 1-phrase repeating hook passes (e.g. "We found love in a hopeless place",
    # "Who run the world? Girls!", "Around the world") that might not form 2-distinct-line runs.
    phrase_groups: list[list[int]] = []
    used_single: set[int] = set()
    for i in range(m):
        if i in used_single:
            continue
        sub = _substantive_tokens(phrases[i]["tokens"])
        if len(sub) < 2:
            continue
        grp = [i]
        for j in range(i + 1, m):
            if (i, j) in sim_map or (j - i == 1 and _phrase_sim(phrases[i], phrases[j]) >= 0.65):
                grp.append(j)
        if len(grp) >= 2:
            for k in grp:
                used_single.add(k)
            phrase_groups.append(grp)

    for grp in phrase_groups:
        # Cluster nearby repeats of the hook into passes separated by >= max(10s, 4 bars)
        pass_gap = max(10.0, 4.0 * bar_s)
        passes: list[tuple[int, int]] = []
        for idx in grp:
            if not passes or (phrases[idx]["start"] - phrases[passes[-1][1] - 1]["end"]) >= pass_gap:
                passes.append((idx, idx + 1))
            else:
                passes[-1] = (passes[-1][0], idx + 1)
        if len(passes) >= 2:
            bag = Counter()
            for a, b in passes:
                bag = bag | _span_bag(a, b)
            if len([w for w in bag.elements() if w not in _FILLER and len(w) >= 2]) >= 4:
                families.append({"spans": passes, "bag": bag, "kind": "hook"})

    # Clean each family: sort spans, merge close passes (<= 1.8 bars), keep >= 2 distinct passes
    cleaned_fams: list[dict[str, Any]] = []
    for fam in families:
        spans = sorted(set(fam["spans"]))
        merged: list[tuple[int, int]] = []
        for a, b in spans:
            if not merged:
                merged.append((a, b))
                continue
            pa, pb = merged[-1]
            gap = phrases[a]["start"] - phrases[pb - 1]["end"]
            if a <= pb or gap <= 1.8 * bar_s:
                if phrases[max(b, pb) - 1]["end"] - phrases[pa]["start"] <= max(48.0, 28.0 * bar_s):
                    merged[-1] = (pa, max(b, pb))
                else:
                    merged.append((a, b))
            else:
                merged.append((a, b))
        if len(merged) < 2:
            continue
        # Ensure passes are genuinely separated across the song (not just a single local echo)
        first_t = phrases[merged[0][0]]["start"]
        last_t = phrases[merged[-1][1] - 1]["end"]
        if last_t - first_t < max(16.0, 8.0 * bar_s):
            continue
        fam["spans"] = merged
        fam["times"] = [(phrases[a]["start"], phrases[b - 1]["end"]) for a, b in merged]
        cleaned_fams.append(fam)

    if not cleaned_fams:
        return None

    # Pre-chorus adjacency detection: if fam X immediately precedes fam Y on >= 2 passes,
    # demote X as a pre-chorus and boost Y as the chorus!
    pre_chorus_idx: set[int] = set()
    chorus_boost: Counter[int] = Counter()
    for ix, fx in enumerate(cleaned_fams):
        for iy, fy in enumerate(cleaned_fams):
            if ix == iy:
                continue
            lead_hits = 0
            for _, x_end in fx["times"]:
                for y_start, _ in fy["times"]:
                    if -0.5 <= (y_start - x_end) <= max(6.0, 2.5 * bar_s):
                        lead_hits += 1
                        break
            if lead_hits >= 2:
                x_med = sorted(e - s for s, e in fx["times"])[len(fx["times"]) // 2]
                y_med = sorted(e - s for s, e in fy["times"])[len(fy["times"]) // 2]
                x_title = len(title_kw & set(fx["bag"])) if title_kw else 0
                y_title = len(title_kw & set(fy["bag"])) if title_kw else 0
                if y_med >= 0.8 * x_med or y_title > x_title:
                    pre_chorus_idx.add(ix)
                    chorus_boost[iy] += 1

    # Score each candidate family
    mean_energy = (sum(bar_energy) / len(bar_energy)) if bar_energy else 0.0
    std_energy = (
        math.sqrt(sum((e - mean_energy) ** 2 for e in bar_energy) / len(bar_energy))
        if bar_energy and len(bar_energy) > 1
        else 0.0
    )

    scored: list[tuple[float, int, dict[str, Any]]] = []
    for idx, fam in enumerate(cleaned_fams):
        times = fam["times"]
        n_occ = len(times)
        durs = sorted(e - s for s, e in times)
        med_dur = durs[len(durs) // 2]
        med_bars = med_dur / max(0.8, bar_s)
        spread = (times[-1][1] - times[0][0]) / dur
        in_final_third = any(e >= 0.60 * dur for _, e in times)

        # Title match
        fam_words = set(fam["bag"])
        title_hit = (len(title_kw & fam_words) / len(title_kw)) if title_kw else 0.0

        # Average words per occurrence
        avg_words = sum(sum(len(phrases[k]["tokens"]) for k in range(a, b)) for a, b in fam["spans"]) / n_occ

        score = 0.0
        score += 3.2 * title_hit
        score += 2.0 if 2 <= n_occ <= 5 else (1.2 if n_occ <= 8 else 0.4)
        score += 1.6 * min(1.0, spread)
        if in_final_third:
            score += 0.8
        if 3.5 <= med_bars <= 18.0:
            score += 1.6
        elif 1.8 <= med_bars < 3.5 or 18.0 < med_bars <= 26.0:
            score += 0.7
        else:
            score -= 0.4
        if avg_words >= 12:
            score += 1.0
        elif avg_words >= 6:
            score += 0.5
        if fam["kind"] == "multi":
            score += 1.8
        if idx in pre_chorus_idx:
            score -= 2.5
        if chorus_boost[idx]:
            score += 1.5
        if bar_energy and std_energy > 1e-6:
            e_vals = []
            for s, e in times:
                b0 = max(0, bar_for_time(analysis, s) - 1)
                b1 = min(len(bar_energy), bar_for_time(analysis, e))
                if b1 > b0:
                    e_vals.extend(bar_energy[b0:b1])
            if e_vals:
                z = ((sum(e_vals) / len(e_vals)) - mean_energy) / std_energy
                score += max(-1.0, min(1.8, 1.2 * z))
        scored.append((score, idx, fam))

    scored.sort(key=lambda item: -item[0])
    best_score, best_idx, best_fam = scored[0]
    if best_score < 1.8:
        return None

    conf = round(max(0.55, min(0.88, 0.45 + 0.06 * best_score)), 2)
    src = "fuzzy-lyric-repeat" if best_fam["kind"] == "multi" else "vocal-hook-repeat"
    choruses = []
    for k, (s, e) in enumerate(best_fam["times"], 1):
        choruses.append({
            "kind": "chorus",
            "label": f"Chorus {k}",
            "startMs": int(round(s * 1000)),
            "endMs": int(round(e * 1000)),
            "startBar": bar_for_time(analysis, s),
            "endBar": _closing_bar(analysis, words, e),
            "confidence": conf,
            "source": src,
            "closingPhrase": _closing_phrase(words, e),
        })

    pre_choruses = []
    for px in sorted(pre_chorus_idx):
        if px == best_idx:
            continue
        for k, (s, e) in enumerate(cleaned_fams[px]["times"], 1):
            pre_choruses.append({
                "kind": "pre-chorus",
                "label": f"Pre-Chorus {k}",
                "startMs": int(round(s * 1000)),
                "endMs": int(round(e * 1000)),
                "startBar": bar_for_time(analysis, s),
                "endBar": bar_for_time(analysis, e),
            })

    return src, choruses, pre_choruses


def _structural_break_fallback(
    analysis: dict[str, Any],
    words: list[tuple[str, float, float, str]],
) -> tuple[str, list[dict[str, Any]]] | None:
    """Layer 3: when no repeating lyric blocks exist, find major vocal-section endings before breaks."""
    if len(words) < 6:
        return None
    bar_s = _bar_len_sec(analysis)
    break_gap = max(3.5, 1.8 * bar_s)
    sections: list[tuple[float, float, int]] = []  # (start_s, end_s, word_count)
    s0 = words[0][1]
    e0 = words[0][2]
    cnt = 1
    for _, t0, t1, _ in words[1:]:
        if (t0 - e0) >= break_gap:
            sections.append((s0, e0, cnt))
            s0, e0, cnt = t0, t1, 1
        else:
            e0 = max(e0, t1)
            cnt += 1
    sections.append((s0, e0, cnt))

    # Keep substantive vocal sections (>= 4 bars or >= 12 words), well spaced
    out = []
    for s, e, cnt in sections:
        if (e - s) < max(4.0, 2.5 * bar_s) and cnt < 12:
            continue
        b_end = _closing_bar(analysis, words, e)
        if out and (b_end - out[-1]["endBar"]) < 10:
            out[-1]["endMs"] = int(round(e * 1000))
            out[-1]["endBar"] = b_end
            out[-1]["closingPhrase"] = _closing_phrase(words, e)
            continue
        out.append({
            "kind": "section",
            "label": f"Section {len(out) + 1}",
            "startMs": int(round(s * 1000)),
            "endMs": int(round(e * 1000)),
            "startBar": bar_for_time(analysis, s),
            "endBar": b_end,
            "confidence": 0.45,
            "source": "structure-breaks",
            "closingPhrase": _closing_phrase(words, e),
        })
    if not out:
        return None
    return "structure-breaks", out


def detect_choruses(
    analysis: dict[str, Any],
    *,
    include_published: bool = True,
    bar_energy: list[float] | None = None,
) -> dict[str, Any]:
    """Detect chorus spans (or safe structural vocal endings) for a recording `analysis.json` dict."""
    words = extract_words(analysis)
    if include_published:
        pub = _published_choruses(analysis, words)
        if pub is not None:
            src, choruses = pub
            return {"source": src, "choruses": choruses, "pre_choruses": []}

    fuzzy = _fuzzy_repeated_choruses(analysis, words, bar_energy=bar_energy)
    if fuzzy is not None:
        src, choruses, pre_choruses = fuzzy
        return {"source": src, "choruses": choruses, "pre_choruses": pre_choruses}

    brk = _structural_break_fallback(analysis, words)
    if brk is not None:
        src, sections = brk
        return {"source": src, "choruses": sections, "pre_choruses": []}

    return {"source": "none", "choruses": [], "pre_choruses": []}


def inferred_chorus_regions(analysis: dict[str, Any], *, bar_energy: list[float] | None = None) -> list[dict[str, Any]]:
    """Return `lyricRegions`-compatible estimated regions from the fuzzy chorus detector.

    Intended for ingestion fallback when Genius/LRC published headers produce no choruses.
    """
    res = detect_choruses(analysis, include_published=False, bar_energy=bar_energy)
    if res["source"] not in ("fuzzy-lyric-repeat", "vocal-hook-repeat"):
        return []
    out: list[dict[str, Any]] = []
    for item in res["pre_choruses"]:
        out.append({
            "kind": "pre-chorus",
            "startMs": item["startMs"],
            "endMs": item["endMs"],
            "source": "chorus-detect",
            "estimated": True,
        })
    for item in res["choruses"]:
        out.append({
            "kind": "chorus",
            "startMs": item["startMs"],
            "endMs": item["endMs"],
            "source": "chorus-detect",
            "confidence": item["confidence"],
            "estimated": True,
        })
    out.sort(key=lambda r: (r["startMs"], r["endMs"]))
    return out
