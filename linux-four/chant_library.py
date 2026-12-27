"""Curated first-chorus chant library and downbeat-aligned bar/speed-multiple projection."""
from functools import lru_cache
from itertools import pairwise
import json
import math
from pathlib import Path
from statistics import median

import numpy as np

import karaoke_files
import song_builder_audio as sba

BAR_MULTIPLES = (0.25, 0.5, 1, 2, 3, 4, 6, 8, 12, 16, 32, "full")
SPEED_MULTIPLES = (
    (0.25, "1/4×", "Quarter speed"),
    (0.5, "1/2×", "Half-time"),
    (0.75, "3/4×", ""),
    (1.0, "1×", "Bar-for-bar"),
    (1.5, "1.5×", ""),
    (2.0, "2×", "Double-time"),
    (4.0, "4×", "Quadruple-time"),
)
SPEED_LABELS = {val: lbl for val, lbl, _ in SPEED_MULTIPLES if val is not None}
DEFAULT_BARS = 4
CATALOG_PATH = Path(__file__).with_name("chant_library.json")


def format_bars(bars):
    if bars is None:
        return "Auto"
    if bars == "full":
        return "Full"
    val = float(bars)
    if abs(val - 0.25) < 1e-4:
        return "1/4"
    if abs(val - 0.5) < 1e-4:
        return "1/2"
    if abs(val - round(val)) < 1e-4:
        return str(int(round(val)))
    return f"{val:g}"


def format_speed(speed):
    if speed is None:
        return "Auto"
    for val, lbl, _ in SPEED_MULTIPLES:
        if val is not None and abs(val - float(speed)) < 1e-4:
            return lbl
    return f"{float(speed):g}×"


def _catalog_paths():
    paths = []
    lib = karaoke_files.root()
    if lib is not None:
        paths.append(lib / "Chants" / "chant_library.json")
    paths.append(CATALOG_PATH)
    return tuple(paths)


@lru_cache(maxsize=4)
def _load_json_entries(path_str, mtime_ns):
    data = json.loads(Path(path_str).read_text(encoding="utf-8"))
    return tuple(data) if isinstance(data, list) else ()


def _bundled_entries():
    for path in _catalog_paths():
        try:
            st = path.stat()
        except OSError:
            continue
        return _load_json_entries(str(path), st.st_mtime_ns)
    return ()


def catalog_entries(available_recordings=None):
    """Return curated chant entries, optionally filtered to installed recordings."""
    entries = list(_bundled_entries())
    if available_recordings is not None:
        filtered = [e for e in entries if e.get("recording") in available_recordings]
        if filtered:
            return filtered
    return entries


def entry_by_id(chant_id):
    for item in _bundled_entries():
        if item["id"] == chant_id:
            return item
    return None


def entry_parts(entry):
    """Return ordered singer part dicts for multi-singer chants, or () for solo chants."""
    parts = entry.get("parts") if isinstance(entry, dict) else None
    return tuple(parts) if isinstance(parts, list) and len(parts) > 1 else ()


def select_entry_part(entry, part_id=None):
    """Return an entry view scoped to one singer part while keeping the shared bar grid."""
    parts = entry_parts(entry)
    if not parts:
        return entry
    chosen = next((p for p in parts if p.get("id") == part_id), parts[0])
    lines = entry.get("fillLines") or ()
    anchor = float(lines[0]) if lines else float(chosen.get("start") or entry.get("start") or 0.0)
    part_start = float(chosen.get("start") if chosen.get("start") is not None else anchor)
    # Keep fillLines[0] as the shared downbeat anchor so Call & Response stay locked in phase.
    start_t = min(anchor, part_start)
    return dict(
        entry,
        words=chosen.get("words") or (),
        lineStarts=chosen.get("lineStarts") or [0],
        start=start_t,
        end=float(chosen.get("end") if chosen.get("end") is not None else entry.get("end", start_t)),
        _activePart=chosen.get("id"),
        _activePartLabel=chosen.get("label") or chosen.get("id"),
        _isSecondaryPart=(chosen is not parts[0]),
    )


@lru_cache(maxsize=4)
def _cached_song_folders(disk_root):
    from library_songs import SongFolders
    disk = SongFolders(Path(disk_root))
    disk.refresh()
    return disk


def _song_disk(desk=None):
    disk = None
    if desk is not None:
        audio = getattr(desk, "audio", None)
        zone = getattr(audio, "zone", None)
        finished = getattr(zone, "finished", None)
        disk = getattr(finished, "disk", None)
    if disk is None and (lib := karaoke_files.root()) and (lib / "Songs").is_dir():
        disk = _cached_song_folders(str(lib))
    return disk


def resolve_guide(entry, desk=None):
    """Locate the extracted vocal guide stem for a library chant if installed locally."""
    if entry.get("guide"):
        p = Path(entry["guide"])
        if p.is_file():
            return p
    recording = entry.get("recording")
    if not recording:
        return None
    disk = _song_disk(desk)
    if disk is not None:
        try:
            folder, info = disk.get(recording)
            if "editions" in info:
                sc = disk.score(recording)
                guide = sc.get("_stems", {}).get("guide")
                if guide and Path(guide).is_file():
                    return Path(guide)
            elif info.get("guide"):
                p = folder / info["guide"]
                if p.is_file():
                    return p
        except (KeyError, ValueError, OSError):
            pass
    return None


def _regularize_bars(raw_bars, anchor, bar_dur, seconds):
    """Build a steady bar grid anchored at `anchor`, tracking subtle drift without meter jumps."""
    bars = [round(float(anchor), 6)]
    t = float(anchor)
    while t + bar_dur <= seconds + bar_dur * 0.25:
        expected = t + bar_dur
        if raw_bars:
            nearest = min(raw_bars, key=lambda x: abs(x - expected))
            t = nearest if abs(nearest - expected) <= 0.06 * bar_dur else expected
        else:
            t = expected
        bars.append(round(float(t), 6))
    return bars


@lru_cache(maxsize=32)
def _load_full_recording_chant(recording, anchor, start_t, source_bpm, disk_root):
    """Load full-song regularized bars and timed words from the installed song folder."""
    from oke_recordings import four_beat_bars

    disk = _cached_song_folders(disk_root)
    folder, info = disk.get(recording)
    if "editions" in info:
        score = disk.score(recording)
        seconds = float(score.get("seconds") or 0.0)
        raw_bars = [float(b) for b in (score.get("bars") or ()) if float(b) >= anchor - 0.5]
        bar_dur = median(b - a for a, b in pairwise(raw_bars)) if len(raw_bars) >= 2 else (240.0 / max(1.0, source_bpm))
        fill_lines = _regularize_bars(raw_bars, anchor, bar_dur, seconds)
        end_limit = fill_lines[-1]
        words = []
        line_starts = []
        last_line = None
        for w in score.get("leadWords") or ():
            a, b = round(float(w["start"]), 3), round(float(w["end"]), 3)
            if b <= start_t or a >= end_limit:
                continue
            ln = w.get("line")
            if not words or ln != last_line:
                line_starts.append(len(words))
                last_line = ln
            words.append([w["text"], max(a, round(start_t, 3)), min(b, round(end_limit, 3))])
        return fill_lines, words, line_starts or [0]

    an = json.loads((folder / info.get("analysis", "analysis.json")).read_text(encoding="utf-8"))
    seconds = float(info.get("seconds") or 0.0)
    grid = an.get("extraction", {}).get("detectedGrid") or {}
    if grid.get("beats") and grid.get("downbeats"):
        fb = four_beat_bars(grid, seconds)
        bar_dur = median(b - a for a, b in pairwise(fb))
        if 240.0 / bar_dur > 190.0 and source_bpm < 140.0:
            bar_dur *= 2.0
    else:
        fb = [float(b) for b in (an.get("downbeats") or ())]
        bar_dur = 240.0 / max(1.0, source_bpm)
    fill_lines = _regularize_bars(fb, anchor, bar_dur, seconds)
    end_limit = fill_lines[-1]
    words = []
    line_starts = []
    for row_words, row_times in an.get("rows") or ():
        row_added = False
        for text, (a_ms, b_ms) in zip(row_words, row_times):
            a, b = round(a_ms / 1000.0, 3), round(b_ms / 1000.0, 3)
            if b <= start_t or a >= end_limit:
                continue
            if not row_added:
                line_starts.append(len(words))
                row_added = True
            words.append([text, max(a, round(start_t, 3)), min(b, round(end_limit, 3))])
    return fill_lines, words, line_starts or [0]


def extend_entry(entry, needed_bars=None, desk=None):
    """Extend a continuous library entry past its 16-bar catalog preview using the full song on disk."""
    if not entry.get("continuous", True) or entry.get("hasFullParts"):
        return entry
    lines = entry.get("fillLines") or ()
    cached_bars = max(0, len(lines) - 1)
    if needed_bars != "full" and (needed_bars is None or float(needed_bars) <= cached_bars):
        return entry
    recording = entry.get("recording")
    disk = _song_disk(desk)
    if not recording or disk is None or not lines:
        return entry
    try:
        full_lines, full_words, full_line_starts = _load_full_recording_chant(
            recording, float(lines[0]), float(entry["start"]),
            float(entry.get("sourceBpm") or 120.0), str(disk.library),
        )
    except (KeyError, ValueError, OSError):
        return entry
    if len(full_lines) <= len(lines) or not full_words:
        return entry
    return dict(
        entry,
        fillLines=full_lines,
        words=full_words,
        lineStarts=full_line_starts,
        end=full_words[-1][2],
        maxBars=len(full_lines) - 1,
    )


def song_bar_grid(song):
    """Return a monotonic list of bar downbeat times in seconds covering [0, end]."""
    end = float(song.get("end") or song.get("seconds") or 0.0)
    if end <= 0:
        raise ValueError("Target song has no playable duration")
    raw = song.get("downbeats")
    if not isinstance(raw, (list, tuple)):
        cand = song.get("bars")
        raw = cand if isinstance(cand, (list, tuple)) else None
    if raw and len(raw) >= 2:
        try:
            grid = [float(t) for t in raw]
        except (TypeError, ValueError):
            grid = None
        if grid and all(math.isfinite(t) for t in grid) and all(a < b for a, b in pairwise(grid)):
            step0 = grid[1] - grid[0]
            if grid[0] > 1e-6 and step0 > 0:
                lead = min(64, math.ceil(grid[0] / step0))
                grid = [grid[0] - i * step0 for i in range(lead, 0, -1)] + grid
            step_end = grid[-1] - grid[-2]
            if grid[-1] < end - 1e-6 and step_end > 0:
                tail = min(256, math.ceil((end - grid[-1]) / step_end))
                grid.extend(grid[-1] + i * step_end for i in range(1, tail + 1))
            return grid, end
    bpm = float(song.get("bpm") or 120.0)
    if not (math.isfinite(bpm) and bpm > 0):
        bpm = 120.0
    bar = 240.0 / bpm
    zero = float(song.get("beat_zero") or song.get("start") or 0.0)
    while zero > 0:
        zero -= bar
    count = max(2, math.ceil((end - zero) / bar) + 2)
    return [zero + i * bar for i in range(count)], end


def choose_bar_mapping(entry, backing_bar_sec, requested_bars=None, speed_mult=None):
    """Choose (period_bars, source_bars_float, effective_speed, speed_ratio).

    - `period_bars`: loop repeat period in backing bars (supports fractional
      `0.25`, `0.5`, integer multiples, or `"full"` for the full remaining song).
    - `effective_speed`: source bars per backing bar (`0.25 .. 4.0`). When `speed_mult`
      is None (Auto), selects 1/2x for very fast backings (>1.60x source BPM), 2x for
      very slow backings (<0.60x source BPM), and 1x otherwise.
    - `source_bars_float`: how many source bars from the first chorus downbeat are sung
      per pass (`min(max_source_bars, period_bars * effective_speed)`).
    """
    if backing_bar_sec <= 0 or not math.isfinite(backing_bar_sec):
        raise ValueError("Target song has invalid bar duration")
    lines = entry.get("fillLines") or ()
    max_source_bars = max(1, len(lines) - 1) if len(lines) >= 2 else max(1, int(entry.get("naturalBars") or DEFAULT_BARS))
    source_bpm = float(entry.get("sourceBpm") or 0.0)
    if not (math.isfinite(source_bpm) and source_bpm > 0):
        if len(lines) >= 2 and lines[-1] > lines[0]:
            source_bpm = 240.0 * (len(lines) - 1) / (lines[-1] - lines[0])
        else:
            source_bpm = 120.0
    backing_bpm = 240.0 / backing_bar_sec

    if speed_mult is not None:
        eff_speed = max(0.25, min(4.0, float(speed_mult)))
    elif max_source_bars > 1:
        tempo_ratio = backing_bpm / source_bpm
        if tempo_ratio > 1.60:
            eff_speed = 0.5
        elif tempo_ratio < 0.60 and max_source_bars >= 4:
            eff_speed = 2.0
        else:
            eff_speed = 1.0
    else:
        eff_speed = 1.0

    if requested_bars == "full":
        period = max(0.25, float(max_source_bars) / eff_speed)
    elif requested_bars is None:
        period = float(max(1, min(int(entry.get("defaultBars") or DEFAULT_BARS), max_source_bars)))
    else:
        period = max(0.25, float(requested_bars))

    if speed_mult is None and requested_bars not in (None, "full"):
        # Don't halve below 1 bar on fractional/1-bar requests unless user explicitly picks 1/2x.
        if period < 2.0 and eff_speed == 0.5:
            eff_speed = 1.0
        elif max_source_bars < period * eff_speed and eff_speed == 2.0:
            eff_speed = 1.0

    source_bars = min(float(max_source_bars), period * eff_speed)

    src_dur = (
        float(sba.bar_time(lines, source_bars) - lines[0])
        if len(lines) >= 2
        else max(0.1, float(entry["end"] - entry["start"]))
    )
    active_backing_bars = min(float(period), source_bars / eff_speed)
    speed_ratio = src_dur / max(1e-6, active_backing_bars * backing_bar_sec)
    return period, source_bars, eff_speed, speed_ratio


def _pass_anchor_points(bars, pos, period, active_bars, end_bar, stop, start_t, end_t, all_lines, eff_speed):
    """Build paired (src_times, dst_times, raw_start, raw_end, start, end) for one pass."""
    avail_bars = min(float(period), float(end_bar) - float(pos))
    span_bars = min(active_bars, avail_bars)
    if span_bars <= 1e-6 or pos >= len(bars) - 1:
        return None
    whole = int(math.floor(span_bars + 1e-9))
    bar_offsets = [float(k) for k in range(whole + 1)]
    if span_bars - whole > 1e-4:
        bar_offsets.append(span_bars)

    src = [float(sba.bar_time(all_lines, off * eff_speed)) for off in bar_offsets]
    dst = [float(sba.bar_time(bars, pos + off)) for off in bar_offsets]
    pass_downbeat = dst[0]

    pickup = 0.0
    if start_t < all_lines[0] and len(src) >= 2 and src[1] > all_lines[0]:
        pickup = (start_t - all_lines[0]) / (src[1] - all_lines[0]) * (dst[1] - dst[0])
        limit_dur = float(sba.bar_time(bars, pos + period) - pass_downbeat) if period < 1.0 else (
            bars[int(pos)] - bars[int(pos) - 1] if pos >= 1.0 else (dst[1] - dst[0])
        )
        if limit_dur > 0:
            pickup = max(pickup, -0.45 * limit_dur)
    raw_start = pass_downbeat + pickup
    raw_end = dst[-1]
    if abs(span_bars - active_bars) < 1e-4 and len(src) >= 2 and src[-2] < end_t < src[-1]:
        frac = (end_t - src[-2]) / (src[-1] - src[-2])
        raw_end = dst[-2] + frac * (dst[-1] - dst[-2])
        src[-1] = end_t
        dst[-1] = raw_end
    if start_t < all_lines[0]:
        src[0] = start_t
        dst[0] = raw_start

    start = max(0.0, raw_start)
    end = min(stop, raw_end)
    return src, dst, raw_start, raw_end, start, end


def _format_rows(projected_words):
    """Group projected word entries into readable karaoke lyric rows."""
    rows = []
    cur_pass = None
    cur_line = None
    for pass_id, line_id, text, a, b in projected_words:
        start_ms = round(a * 1000)
        end_ms = max(start_ms + 1, round(b * 1000))
        new_row = (
            not rows
            or pass_id != cur_pass
            or line_id != cur_line
            or len(rows[-1][0]) >= 8
            or start_ms - rows[-1][1][-1][1] > 1400
        )
        if new_row:
            rows.append(([], []))
        rows[-1][0].append(text)
        rows[-1][1].append([start_ms, end_ms])
        cur_pass = pass_id
        cur_line = line_id
    return rows


def _clip_intervals(t_a, t_b, clip_a, clip_b, active_spans):
    """Intersect [clip_a, clip_b] with merged active phrase windows for multi-singer guides."""
    out = []
    for win_a, win_b in active_spans:
        lo = max(clip_a, win_a)
        hi = min(clip_b, win_b)
        if hi > lo + 1e-4:
            out.append((lo, hi))
    return out


def _merge_phrase_windows(pass_words, pass_start, pass_limit, pad=0.05):
    """Build merged [start, end] windows covering each sung line in a pass."""
    by_line = {}
    for _, ln_id, _, x, y in pass_words:
        if ln_id not in by_line:
            by_line[ln_id] = [x, y]
        else:
            by_line[ln_id][0] = min(by_line[ln_id][0], x)
            by_line[ln_id][1] = max(by_line[ln_id][1], y)
    raw = sorted((max(pass_start, a - pad), min(pass_limit, b + pad)) for a, b in by_line.values())
    merged = []
    for a, b in raw:
        if b <= a:
            continue
        if merged and a <= merged[-1][1] + 0.04:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def project_chant(entry, target_song, *, requested_bars=None, speed_mult=None, part_id=None, spans=None, guide_path=None, desk=None):
    """Project a downbeat-aligned chant onto a target song's bar grid.

    Starts at bar 0 of the song's first chorus (preserving any natural pickup into
    that downbeat) and continues forward for the selected bar & speed multiples.
    """
    # Extend continuous chants past their 16-bar catalog preview when the user
    # selects 32, Full, or a speed multiple requiring more source bars.
    needed = "full" if requested_bars == "full" else (
        float(requested_bars) * float(speed_mult or 2.0) if requested_bars is not None else None
    )
    entry = extend_entry(entry, needed, desk=desk)
    entry = select_entry_part(entry, part_id)
    active_part = entry.get("_activePart")
    active_part_label = entry.get("_activePartLabel")
    is_secondary_part = bool(entry.get("_isSecondaryPart"))

    bars, seconds = song_bar_grid(target_song)
    if spans:
        active_spans = [(max(0, a), min(len(bars) - 1, b)) for a, b in spans if b > a]
        active_spans = [(a, b) for a, b in active_spans if b > a]
    else:
        first_bar = next((i for i in range(len(bars) - 1) if bars[i] >= -1e-6), 0)
        last_bar = next((i for i in range(len(bars) - 1, first_bar, -1) if bars[i - 1] < seconds - 1e-6), len(bars) - 1)
        active_spans = [(first_bar, last_bar)] if last_bar > first_bar else []

    if not active_spans:
        raise ValueError("Target song has no playable bars for this chant")

    bar_durs = [bars[i + 1] - bars[i] for a, b in active_spans for i in range(a, b) if bars[i + 1] > bars[i]]
    if not bar_durs:
        raise ValueError("Target song has zero-length bars")
    bar_sec = median(bar_durs)

    period, source_bars, eff_speed, speed_ratio = choose_bar_mapping(
        entry, bar_sec, requested_bars, speed_mult
    )
    active_bars = min(float(period), source_bars / eff_speed)
    all_lines = entry["fillLines"]
    start_t = float(entry["start"])
    slice_limit = float(sba.bar_time(all_lines, source_bars))
    pickup_dur = max(0.0, float(all_lines[0]) - start_t)
    if source_bars < 1.0:
        word_cutoff = slice_limit - min(0.03, 0.2 * max(0.0, slice_limit - float(all_lines[0])))
    else:
        word_cutoff = slice_limit - max(0.04, min(0.45, pickup_dur + 0.04))

    words = entry["words"]
    line_starts = set(entry.get("lineStarts") or (0,))
    cut_start = float(entry.get("cutStart") or 0.0)
    guide = str(guide_path) if guide_path else None

    word_lines = []
    ln = 0
    for idx, (text, a, b) in enumerate(words):
        if idx > 0 and idx in line_starts:
            ln += 1
        fa, fb = float(a), float(b)
        if fa >= slice_limit - 0.02:
            break
        if idx in line_starts and idx > 0 and fa >= word_cutoff:
            break
        if fb > fa:
            word_lines.append((ln, text, fa, min(fb, slice_limit)))

    if not word_lines:
        for idx, (text, a, b) in enumerate(words):
            fa, fb = float(a), float(b)
            if fa < slice_limit and fb > fa:
                word_lines.append((0, text, fa, min(fb, slice_limit)))
    if not word_lines:
        if is_secondary_part or not words:
            # Secondary singer rests cleanly during short slices before their entrance.
            s0, s1 = active_spans[0]
            rest_check = (s0, min(s1, s0 + max(1, math.ceil(period))), 0.0)
            result = dict(
                rows={"lead": []},
                recordedPhrases=[],
                splicePhrases=[],
                checkBars=rest_check,
                chantWindows={},
                naturalTakes=True,
                period=period,
                isFull=(requested_bars == "full"),
                sourceBars=round(source_bars, 2),
                speedMult=eff_speed,
                speedRatio=round(speed_ratio, 2),
            )
            if active_part is not None:
                result["partId"] = active_part
                result["partLabel"] = active_part_label
            return result
        # Extreme slow 1/4x on 1 bar may fall inside an opening rest; take the first word(s).
        fa, fb = float(words[0][1]), float(words[0][2])
        word_lines.append((0, words[0][0], fa, max(fa + 0.05, min(fb, slice_limit))))

    end_t = min(slice_limit, max(float(entry["end"]), max(w[3] for w in word_lines)))
    if not entry.get("continuous", True):
        end_t = min(slice_limit, float(entry["end"]))

    projected_words = []
    recorded_phrases = []
    chant_windows = {}
    checks = []
    short_checks = []
    pass_id = 0

    for span_start, span_end in active_spans:
        first = span_start
        if bars[first] < 0 and first + 1 < span_end:
            first += 1
        stop = min(seconds, bars[span_end])
        if stop <= 0:
            continue

        positions = []
        k = 0
        while first + k * period < span_end - 1e-6:
            positions.append(first + k * period)
            k += 1

        for pos_i, pos in enumerate(positions):
            pass_data = _pass_anchor_points(
                bars, pos, period, active_bars, span_end, stop, start_t, end_t, all_lines, eff_speed
            )
            if pass_data is None:
                continue
            src, dst, raw_start, raw_end, start, end = pass_data
            if pos_i + 1 < len(positions):
                nxt_pos = positions[pos_i + 1]
                nxt_data = _pass_anchor_points(
                    bars, nxt_pos, period, active_bars, span_end, stop, start_t, end_t, all_lines, eff_speed
                )
                if nxt_data is not None:
                    end = min(end, nxt_data[4])
            if end <= start:
                continue

            pass_limit = min(stop, end)
            pass_words = []
            for ln_id, text, a, b in word_lines:
                a_c = max(a, start_t)
                b_c = min(b, end_t)
                if a_c >= src[-1] or b_c <= a_c:
                    continue
                x, y = (float(v) for v in np.interp((a_c, b_c), src, dst))
                x = max(0.0, x)
                y = min(pass_limit, y)
                if y > x:
                    pass_words.append((pass_id, ln_id, text, x, y))
            if not pass_words:
                continue

            projected_words.extend(pass_words)
            start_bar_i = int(math.floor(pos + 1e-9))
            last_bar = min(span_end, max(start_bar_i + 1, int(math.ceil(pos + period - 1e-9))))
            window = (start_bar_i, last_bar, min(0.0, start - bars[start_bar_i]))
            is_full_pass = (span_end - pos) >= period - 1e-6
            (checks if is_full_pass else short_checks).append(window)
            chant_windows[start] = window
            for bi in range(start_bar_i + 1, min(int(math.ceil(pos + active_bars - 1e-9)), span_end, len(bars))):
                chant_windows[bars[bi]] = window

            part_windows = (
                _merge_phrase_windows(pass_words, start, pass_limit)
                if active_part is not None else None
            )
            for (lo_s, hi_s), (t_a, t_b) in zip(pairwise(src), pairwise(dst)):
                clip_a, clip_b = max(0.0, t_a), min(t_b, pass_limit)
                if clip_b > clip_a and hi_s > lo_s:
                    if part_windows is not None:
                        for sub_a, sub_b in _clip_intervals(t_a, t_b, clip_a, clip_b, part_windows):
                            recorded_phrases.append((
                                guide or "",
                                lo_s + cut_start,
                                hi_s - lo_s,
                                t_a,
                                t_b,
                                sub_a,
                                sub_b,
                            ))
                    else:
                        recorded_phrases.append((
                            guide or "",
                            lo_s + cut_start,
                            hi_s - lo_s,
                            t_a,
                            t_b,
                            clip_a,
                            clip_b,
                        ))
            pass_id += 1

    if not projected_words:
        raise ValueError(f"No complete pass of {entry.get('label', 'chant')} fits this song")

    rows = _format_rows(projected_words)
    has_guide = bool(guide)
    chosen_check = next(
        (w for w in (checks or short_checks) if bars[w[0]] + w[2] >= 0 and bars[w[1]] <= seconds),
        (checks or short_checks)[0],
    )
    result = dict(
        rows={"lead": rows},
        recordedPhrases=recorded_phrases if has_guide else [],
        splicePhrases=recorded_phrases,
        checkBars=chosen_check,
        chantWindows=chant_windows,
        naturalTakes=True,
        period=period,
        isFull=(requested_bars == "full"),
        sourceBars=round(source_bars, 2),
        speedMult=eff_speed,
        speedRatio=round(speed_ratio, 2),
    )
    if active_part is not None:
        result["partId"] = active_part
        result["partLabel"] = active_part_label
    return result
