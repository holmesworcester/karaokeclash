"""Compose three accompaniment mic lanes from the lead recording's vocal MIDI.

Times are compared on the measured bar map at 32 positions per bar. Playback
still uses the original unquantized MIDI and lyric times. The lyric comparison
is a small, local English word/theme index; scores are audition suggestions.
"""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
import math
import re
from statistics import median
import unicodedata

from song_builder_audio import bar_phase, bar_time, compile_draft

GRID = 32
FULL_BAR = (1 << GRID) - 1
TOKEN = re.compile(r"[^\W_]+(?:['’][^\W_]+)*", re.UNICODE)
STOP = set("a an the my your their his her our i me we you he she it they them to of at in and or as is am are was be been this that oh yeah la doo ah".split())
NEGATE = {"no", "not", "never", "without", "won't", "don't", "can't"}
# Contrasts have two poles. Both sets also supply the *same* theme.
MOODS = {
    "closeness": ("together stay stays hold holds hug kiss love close embrace welcome", "alone lonely gone goodbye leave leaves left apart distant abandoned"),
    "joy": ("happy joy glad smile smiles laugh laughing delight celebrate pleasure", "sad sorrow cry crying tears misery hurt hurts pain grief miserable"),
    "hope": ("hope dream dreams dawn bright believe faith tomorrow courage", "despair hopeless doubt surrender defeated"),
    "calm": ("calm quiet safe peace rest still gentle relief ease", "afraid fear dread panic frantic rage angry chaos scream terrified"),
}
THEMES = {
    "contact": "call called calling calls phone telephone ring answer answered letter message text dial",
    "home": "home house room door window family bed street hometown",
    "time": "yesterday tomorrow forever clock minute hour memory remember again tonight night",
    "travel": "road leave drive train car ride away miles run wander walk",
    "music": "sing song beat drum dance dancing rhythm play hear sound",
    "water": "water rain ocean river sea wave flood tears",
    "light": "sun moon light dark stars night day dawn shadow",
    "love": "love lover heart romance kiss darling sweetheart",
}
POLES = {word: (theme, sign) for theme, poles in MOODS.items()
         for sign, words in zip((1, -1), poles) for word in words.split()}
TOPICS = {key: set(values.split()) for key, values in THEMES.items()}


@dataclass(frozen=True)
class Lyrics:
    words: frozenset
    themes: frozenset
    mood: tuple


@lru_cache(maxsize=4096)
def _lyrics(text):
    tokens = TOKEN.findall(unicodedata.normalize("NFKC", text).lower().replace("’", "'"))
    words = frozenset(word for word in tokens if word not in STOP)
    themes = {theme for theme, items in TOPICS.items() if words & items}
    mood = Counter()
    for i, word in enumerate(tokens):
        if word not in POLES:
            continue
        theme, sign = POLES[word]
        negated = any(w in NEGATE or w.endswith("n't") for w in tokens[max(0, i - 2):i])
        mood[theme] += -sign if negated else sign
        themes.add(theme)
    return Lyrics(words, frozenset(themes), tuple(sorted(mood.items())))


@lru_cache(maxsize=8192)
def _relationship(a, b, mode):
    if mode == "words":
        overlap = a.words & b.words
        score = len(overlap) / math.sqrt(max(1, len(a.words) * len(b.words)))
        return score, ("shared words “" + ", ".join(sorted(overlap)[:3]) + "”") if overlap else ""
    if mode == "themes":
        overlap = a.themes & b.themes
        score = len(overlap) / math.sqrt(max(1, len(a.themes) * len(b.themes)))
        return score, ("shared theme: " + ", ".join(sorted(overlap)[:2])) if overlap else ""
    if mode == "opposite":
        left, right = dict(a.mood), dict(b.mood)
        conflicts = {k for k in left.keys() & right.keys() if left[k] * right[k] < 0}
        same = {k for k in left.keys() & right.keys() if left[k] * right[k] > 0}
        if conflicts:
            return min(1.0, 0.8 + 0.2 * len(a.themes & b.themes)), "contrasting " + ", ".join(sorted(conflicts)) + " cues"
        return (-0.25 if same else 0.0), ""
    return 0.0, ""


def _run(first, end):
    return ((1 << (end - first)) - 1) << first if end > first else 0


def _steps(first, end):
    return max(0, int(first * GRID)), max(0, math.ceil(end * GRID - 1e-8))


@dataclass
class Rhythm:
    onsets: int = 0
    accents: int = 0
    up: int = 0
    down: int = 0
    sounding: int = 0


@dataclass
class Clip:
    section: dict
    voice: str
    rate: float
    length: int
    rhythm: Rhythm
    lyrics: Lyrics


def _note_features(notes, word_starts=()):
    """One salient pitch per attack; skip within-chord ordering in rise/fall."""
    rows = sorted(notes)
    if not rows:
        return
    lengths = sorted(b - a for a, b, _, _ in rows)
    velocities = sorted(v for _, _, _, v in rows)
    duration_cut = max(0.15, lengths[2 * len(rows) // 3])
    velocity_cut = velocities[3 * len(rows) // 4]
    last_time, last_pitch, direction = -10, None, 0
    for a, b, pitch, velocity in rows:
        if last_pitch is None or a - last_time > 0.035:
            direction = 0 if last_pitch is None else pitch - last_pitch
            last_time, last_pitch = a, pitch
        i = bisect_left(word_starts, a - 0.03)
        word_attack = i < len(word_starts) and word_starts[i] <= a + 0.03
        strong_beat = abs(a * 2 - round(a * 2)) <= 0.07
        prominent = word_attack or b - a >= duration_cut or abs(direction) >= 4 or (strong_beat and velocity >= velocity_cut)
        yield a, b, direction, prominent


def _clips(song):
    bars = song["bars"]
    voices = []
    for voice in song["voices"]:
        rows = sorted(voice["notes"])
        voices.append((voice["id"], rows, [n[0] for n in rows], max((n[1] - n[0] for n in rows), default=0)))
    clips = []
    for sec in song["sections"]:
        if not sec["text"].strip() or sec["end"] <= sec["start"]:
            continue
        origin = sec["startBar"]
        words = sorted(bar_phase(bars, w[1]) - origin for w in sec.get("words", [])
                       if w[1] < sec["end"] and w[2] > sec["start"] and _lyrics(w[0]).words)
        end_phase = bar_phase(bars, sec["end"]) - origin
        for voice_id, rows, starts, max_len in voices:
            first = bisect_left(starts, sec["start"] - max_len)
            end = bisect_left(starts, sec["end"])
            phrase = [(bar_phase(bars, max(a, sec["start"])) - origin,
                       bar_phase(bars, min(b, sec["end"])) - origin, pitch, vel)
                      for a, b, pitch, vel in rows[first:end] if b > sec["start"]]
            features = list(_note_features(phrase, words))
            for rate in (1.0, 0.5, 2.0):
                rhythm = Rhythm()
                for a, b, direction, prominent in features:
                    lo, hi = _steps(a / rate, b / rate)
                    if hi <= lo:
                        continue
                    attack = 1 << lo
                    rhythm.sounding |= _run(lo, hi)
                    rhythm.onsets |= attack
                    if prominent:
                        rhythm.accents |= attack
                    if direction > 1:
                        rhythm.up |= attack
                    if direction < -1:
                        rhythm.down |= attack
                if rhythm.sounding:
                    clips.append(Clip(sec, voice_id, rate, max(1, math.ceil(end_phase / rate - 1e-8)),
                                      rhythm, _lyrics(sec["text"])))
    return clips


def _groups(parts, layout=0):
    tracks = [p for p in parts if p["notes"]]
    if layout == 1:
        tracks.sort(key=lambda p: (len(p["notes"]), p["id"]))
    elif layout == 2:
        tracks.sort(key=lambda p: (median(n[1] - n[0] for n in p["notes"]), p["id"]))
    else:
        tracks.sort(key=lambda p: (median(n[2] for n in p["notes"]), p["id"]))
    count = min(3, len(tracks))
    return [[t for i, t in enumerate(tracks) if i * count // len(tracks) == group]
            for group in range(count)]


def _target(song, tracks):
    bars = song["bars"]
    rhythm = Rhythm()
    events = []
    for track in tracks:
        notes = [(bar_phase(bars, max(0, a)), bar_phase(bars, min(song["seconds"], b)), pitch, vel)
                 for a, b, pitch, vel in track["notes"] if b > 0 and a < song["seconds"] and b > a]
        for a, b, direction, prominent in _note_features(notes):
            lo, hi = _steps(a, b)
            if lo >= (len(bars) - 1) * GRID or hi <= lo:
                continue
            events.append(lo)
            attack = 1 << lo
            rhythm.onsets |= attack
            rhythm.sounding |= _run(lo, hi)
            if prominent:
                rhythm.accents |= attack
            if direction > 1:
                rhythm.up |= attack
            if direction < -1:
                rhythm.down |= attack
    return rhythm, sorted(events)


def _close(bits):
    # Permit expressive timing within 1/8 beat of an accent.
    return bits | (bits >> 1) | (bits << 1)


def _recall(got, want):
    return (got & want).bit_count() / max(1, want.bit_count())


def _section_kind(sec):
    return re.sub(r"[\s\d]+$", "", sec["label"].lower())


def _lead_at(song, first, end):
    # Prefer words actually sung over these bars. During a lead rest, answer
    # the preceding line, avoiding accidental comparisons to the next chorus.
    secs = song["sections"]
    lo, hi = song["bars"][first], song["bars"][end]
    current = max(secs, key=lambda s: max(0, min(hi, s["end"]) - max(lo, s["start"])))
    words = [w[0] for w in current.get("words", []) if w[1] < hi and w[2] > lo]
    if words:
        return current, _lyrics(" ".join(words))
    previous = [s for s in secs if s["start"] <= lo]
    if previous:
        current = max(previous, key=lambda s: s["start"])
        preceding = [w[0] for w in current.get("words", []) if w[1] <= lo]
        if preceding:
            return current, _lyrics(" ".join(preceding[-10:]))
    if previous or current["start"] < hi:
        return current, _lyrics(current["text"])
    return None, _lyrics("")


def _local(rhythm, start, length):
    mask = (1 << (length * GRID)) - 1
    return Rhythm(*[(v >> (start * GRID)) & mask for v in vars(rhythm).values()])


@dataclass
class Fit:
    score: float
    clip: Clip
    end: int
    direct: float
    accent: float
    relation: str


def _fits(song, rhythm, clips, start, limit, pref, seen, remembered):
    target_cache, lead_cache, best = {}, {}, []
    first = song["bars"][start]
    duration = max(song["seconds"], 1)
    for clip in clips:
        length = min(clip.length, limit - start)
        if length not in target_cache:
            target_cache[length] = _local(rhythm, start, length)
            lead_cache[length] = _lead_at(song, start, start + length)
        target = target_cache[length]
        if not target.onsets:
            continue
        vocal = clip.rhythm
        accents = _recall(_close(vocal.accents), target.accents)
        entrances = _recall(_close(vocal.onsets), target.onsets)
        coverage = _recall(vocal.sounding, target.onsets)
        contour = (_recall(_close(vocal.up), target.up) + _recall(_close(vocal.down), target.down)) / 2
        sound_time = _recall(vocal.sounding, target.sounding)
        lead, lyrics = lead_cache[length]
        heard = clip.lyrics
        if length < clip.length and clip.section.get("words"):
            cutoff = bar_time(song["bars"], clip.section["startBar"] + length * clip.rate)
            heard = _lyrics(" ".join(w for w, a, _ in clip.section["words"] if a < cutoff))
        relation, explanation = _relationship(lyrics, heard, pref["relationship"])
        structure = bool(lead and _section_kind(lead) == _section_kind(clip.section))
        progression = max(0, 1 - abs(clip.section["start"] - first) / duration)
        # Score a placement as a whole so chopping phrases at a boundary is
        # possible, but not a reward for matching only their strongest attack.
        score = 2.8 * accents + 1.4 * entrances + 1.2 * contour + 2.2 * coverage + sound_time
        score += 0.4 * structure + 0.3 * progression + 2.3 * relation
        score -= 0.38 * (1 - length / clip.length)
        if clip.rate != 1:
            score -= 0.12 if pref["musicalVariation"] == "varied" else 0.3
        count = seen[clip.lyrics.words]
        if pref["lyricVariety"] == "varied":
            score -= min(2.5, 0.9 * count)
        else:
            score += 0.55 * (remembered == clip.lyrics.words)
        best.append(Fit(score, clip, start + length, coverage, accents, explanation))
    return sorted(best, key=lambda f: -f.score)


def _fx(fit, varied):
    # A held return assists a sparse voice; a short rhythmic echo assists
    # repeated attacks; sustain bridges smaller holes between syllables.
    clip = fit.clip
    mode, sustain, beats, decay = "gated", 0, 0.0, 0.0
    if fit.direct < 0.42:
        mode = "hold"
    elif fit.direct < 0.82:
        if varied and clip.rate >= 1 and clip.rhythm.onsets.bit_count() >= 2:
            beats, decay = 0.5, 0.4
        else:
            sustain = 110
    return mode, sustain, {"beats": beats, "decay": decay, "resetBar": fit.end}


def _group_parts(song, tracks, target, clips, prefs, option, group, group_count):
    rhythm, events = target
    bars = song["bars"]
    first, last = 0, len(bars) - 1
    seen, pattern_memory = Counter(), {}
    rotation = list(range(group + 1, 4, group_count))
    active_bars = sorted({e // GRID for e in events})
    parts = []
    # Same position in a known repeated instrument pattern. Longer, more
    # specific patterns take precedence over one-bar rhythmic coincidence.
    track_ids = {t["id"] for t in tracks}
    pattern_at = {}
    for index, pattern in sorted(enumerate(song.get("patterns", [])), key=lambda p: p[1]["length"]):
        if track_ids.intersection(pattern["instruments"]):
            for hit in pattern["hits"]:
                for offset in range(pattern["length"]):
                    pattern_at[hit + offset] = (index, offset)

    while first < last:
        next_event = bisect_left(events, first * GRID)
        if next_event == len(events):
            break
        first = max(first, events[next_event] // GRID)
        # When few instruments exist, trade phrases between singers instead
        # of duplicating the same target on multiple microphones.
        limit = min(last, first + 8) if len(rotation) > 1 else last
        singers_waiting = len(rotation) - len(parts) - 1
        if 0 < singers_waiting < len(active_bars) and active_bars[-singers_waiting] > first:
            limit = min(limit, active_bars[-singers_waiting])
        signature = pattern_at.get(first, ((rhythm.onsets >> (first * GRID)) & FULL_BAR,))
        ranked = _fits(song, rhythm, clips, first, limit, prefs, seen, pattern_memory.get(signature))
        if not ranked:
            first += 1
            continue
        # Several alternatives can share the same musical timbre.
        similar = [r for r in ranked if r.score >= ranked[0].score - 0.75]
        # At least one alternative is exposed when the source genuinely
        # permits it. With three choices, vary which lane takes second pick.
        if len(similar) == 1 and option and ranked[1:] and (len(parts) + group) % 3 == (option - 1) % 3:
            similar.append(ranked[1])
            fit = similar[1]
        else:
            rank = (option + group) % len(similar) if option else 0
            fit = similar[rank]
        clip = fit.clip
        section = clip.section
        varied = prefs["musicalVariation"] == "varied"
        mode, sustain, delay = _fx(fit, varied)
        reasons = [section["label"], f"{clip.rate:g}×", f"{round(fit.accent * 100)}% of backing accents align"]
        if fit.relation:
            reasons.append(fit.relation)
        parts.append({"mic": rotation[len(parts) % len(rotation)], "startBar": first, "endBar": fit.end,
                      "sourceSong": song["id"], "section": section["id"], "voice": clip.voice,
                      "instruments": [t["id"] for t in tracks], "rate": clip.rate, "mode": mode,
                      "glideMs": 40 if varied else 0, "sustainMs": sustain, "offsetBeats": 0,
                      "delay": delay, "reason": " · ".join(reasons)})
        seen[clip.lyrics.words] += 1
        pattern_memory[signature] = clip.lyrics.words
        first = fit.end
    return parts


def _audible_windows(events):
    # Compile already sorted the exact events the preview will render. Merge
    # overlapping intervals on each pitch before testing sounding note onsets.
    intervals = defaultdict(list)
    for e in events:
        windows = intervals[e["instrument"], e["pitch"]]
        if windows and e["start"] <= windows[-1][1] + 1e-7:
            windows[-1][1] = max(windows[-1][1], e["end"])
        else:
            windows.append([e["start"], e["end"]])
    return {k: ([a for a, _ in v], [b for _, b in v]) for k, v in intervals.items()}


def _sounding(windows, key, t):
    starts, ends = windows.get(key, ((), ()))
    i = bisect_right(starts, t + 1e-7) - 1
    return i >= 0 and t < ends[i] - 1e-7


def _coverage(song, parts):
    sources = {song["id"]: song}
    # Compare the actual preview schedule with the same singer placements in
    # pure gated mode. An echo on the wrong pitch cannot credit a backing note.
    wet = _audible_windows(compile_draft(song, sources, {"parts": parts})["events"])
    uses_fx = any(p["sustainMs"] or p["delay"]["beats"] or p["mode"] == "hold" for p in parts)
    dry_parts = [dict(p, mode="gated", sustainMs=0, delay={}) for p in parts]
    dry = _audible_windows(compile_draft(song, sources, {"parts": dry_parts})["events"]) if uses_fx else wet
    direct = assisted = total = 0
    missing = set()
    for track in song["parts"]:
        for start, end, pitch, _ in track["notes"]:
            t = max(0, song["bars"][0], start)
            if t >= min(song["seconds"], song["bars"][-1], end):
                continue
            key = (track["id"], pitch)
            total += 1
            if _sounding(dry, key, t):
                direct += 1
            elif _sounding(wet, key, t):
                assisted += 1
            else:
                missing.add(max(0, bisect_right(song["bars"], t) - 1))
    covered = direct + assisted
    return {"noteCount": total, "directNotes": direct, "assistedNotes": assisted, "coveredNotes": covered,
            "uncoveredNotes": total - covered, "coverage": covered / max(1, total), "uncoveredBars": sorted(missing),
            "description": f"Of {total} backing notes, {direct} sound at their onset under a sung note, "
                           f"{assisted} more with effects, and {total - covered} are uncovered."}


def suggest(song, preferences=None):
    """Return ranked editable same-recording arrangements, or [] without evidence."""
    preferences = preferences or {}
    prefs = {k: preferences.get(k, default) for k, default in
             (("relationship", "fit"), ("lyricVariety", "refrain"), ("musicalVariation", "fixed"))}
    allowed = {"musicalVariation": ("fixed", "varied"), "lyricVariety": ("refrain", "varied"),
               "relationship": ("fit", "opposite", "words", "themes", "favorites")}
    if any(prefs[key] not in values for key, values in allowed.items()):
        raise ValueError("Unknown same-song match preference")
    count = preferences.get("optionCount", 3)
    if type(count) is not int or not 1 <= count <= 6:
        raise ValueError("Choose between one and six match options")
    if len(song["bars"]) < 2:
        return []
    clips = _clips(song)
    if not clips:
        return []
    target_layouts = {}
    drafts = []
    for option in range(count):
        layout = option % 3 if prefs["musicalVariation"] == "varied" else 0
        if layout not in target_layouts:
            groups = _groups(song["parts"], layout)
            target_layouts[layout] = [(g, _target(song, g)) for g in groups]
        targets = target_layouts[layout]
        if not any(t[1] for _, t in targets):
            return []
        parts = []
        for i, (tracks, target) in enumerate(targets):
            parts.extend(_group_parts(song, tracks, target, clips, prefs, option, (i + layout) % len(targets), len(targets)))
        parts.sort(key=lambda p: (p["startBar"], p["mic"]))
        drafts.append({"name": f"Same song {option + 1}", "song": song["id"], "arrangement": song["arrangement"],
                       "parts": parts, "preferences": prefs.copy(), "summary": _coverage(song, parts)})
    return drafts
