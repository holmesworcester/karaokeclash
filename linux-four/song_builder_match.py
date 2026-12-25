"""Compose three accompaniment mic lanes from the lead recording's vocal MIDI.

Times are compared on the measured bar map at 32 positions per bar. Playback
still uses the original unquantized MIDI and lyric times. Lyric relationships
use section reviews and an offline recording-local TF-IDF context model.
"""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
import math
import re
from statistics import median

from recording_timing import passage_meter
from song_builder_audio import song_phase, compile_draft, find_section, section_voice
from song_builder_passages import cycle, match_sections, origin as source_origin, section_index
from song_builder_rhythm import _eligible_words, _repetition, is_phrase
from song_builder_lyrics import LyricModel, annotate_sections, tokens

GRID = 32
FULL_BAR = (1 << GRID) - 1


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
    rhythm: Rhythm
    words: frozenset
    sung: tuple
    repetition: float
    release: float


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
    for section in match_sections(song):
        if not passage_meter(song, section["startBar"], section["endBar"]):
            continue
        if section["end"] <= section["start"]:
            continue
        origin = source_origin(section)
        for voice_id, rows, starts, max_len in voices:
            sec = section_voice(section, voice_id)
            if len(re.findall(r"[^\W_]+", sec["text"])) < 2:
                continue
            words = sorted(song_phase(song, w[1]) - origin for w in sec.get("words", [])
                           if w[1] < sec["end"] and w[2] > sec["start"] and tokens(w[0]))
            if not words:
                continue
            end_phase = max(song_phase(song, w[2]) - origin for w in sec["words"])
            first = bisect_left(starts, sec["start"] - max_len)
            end = bisect_left(starts, sec["end"])
            phrase = [(song_phase(song, max(a, sec["start"])) - origin,
                       song_phase(song, min(b, sec["end"])) - origin, pitch, vel)
                      for a, b, pitch, vel in rows[first:end] if b > sec["start"]]
            spans = [(max(sec["start"], a), min(sec["end"], b)) for a, b, _, vel in rows[first:end]
                     if vel > 0 and b > sec["start"]]
            sung = tuple((song_phase(song, a) - origin, song_phase(song, b) - origin, text)
                         for a, b, text in _eligible_words(spans, sec))
            if not is_phrase(sung):
                continue
            if sung[0][0] - words[0] > .5:
                continue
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
                    clips.append(Clip(sec, voice_id, rate, rhythm, frozenset(tokens(sec["text"])), sung, _repetition(sung), end_phase / rate))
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
        notes = [(song_phase(song, max(0, a)), song_phase(song, min(song["seconds"], b)), pitch, vel)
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
        return current, " ".join(words)
    previous = [s for s in secs if s["start"] <= lo]
    if previous:
        current = max(previous, key=lambda s: s["start"])
        preceding = [w[0] for w in current.get("words", []) if w[1] <= lo]
        if preceding:
            return current, " ".join(preceding[-10:])
    if previous or current["start"] < hi:
        return current, current["text"]
    return None, ""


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
    repeat: bool
    passes: int
    offset: float


def musical_regions(song, instruments, preferred=4):
    """Split only affected regions at a bad clock or a meter change."""
    for first, end in _regions(song, instruments, preferred):
        start = first
        for i in range(first+1, end):
            if passage_meter(song, i-1, i) != passage_meter(song, i, i+1):
                yield start, i
                start = i
        yield start, end


def _regions(song, instruments, preferred):
    last = len(song["bars"]) - 1
    edges = {s["startBar"] for s in song["sections"]}
    returns = Counter()
    for pattern in song.get("patterns", []):
        if pattern["length"] >= 2 and len(pattern["hits"]) >= 2 and instruments.intersection(pattern["instruments"]):
            for hit in pattern["hits"]:
                returns[hit] += min(4, pattern["length"] / 2)
    first = 0
    while first < last:
        # Keep short endings with the preceding passage. A short song plays as one passage.
        if last - first < 8:
            yield first, last
            break
        choices = range(first + 4, min(last - 4, first + preferred + 4) + 1)
        def boundary(bar):
            length = bar - first
            return (4 * (bar in edges) + min(4, returns[bar]) + (length % 4 == 0)
                    - .65 * abs(length - preferred), -bar)
        end = max(choices, key=boundary)
        yield first, end
        first = end


def _fits(song, rhythm, clips, start, limit, pref, seen, remembered, model, lead_rhythm):
    target_cache, lead_cache, best = {}, {}, []
    first = song["bars"][start]
    duration = max(song["seconds"], 1)
    attacks = (rhythm.onsets >> (start*GRID)) & ((1 << ((limit-start)*GRID))-1)
    if not attacks:
        return []
    entrance = ((attacks & -attacks).bit_length()-1)/GRID
    meter = passage_meter(song, start, limit)
    if not meter:
        return []
    for clip in clips:
        if passage_meter(song, clip.section["startBar"], clip.section["endBar"]) != meter:
            continue
        window = limit - start
        offset = 0.
        if abs(clip.sung[0][0]/clip.rate - entrance) > .25:
            offset = round(32 * (entrance - clip.sung[0][0]/clip.rate)) / 32
        release = clip.release + offset
        length = min(max(1, math.ceil(release - 1e-8)), window)
        stride = cycle(clip.section) / clip.rate
        fragment = clip.section.get("passageKind") == "fragment"
        if release > window + 1e-7 or (fragment and (window < 4 or release+stride > window+1e-7)):
            continue
        passes = 1 + math.floor((window - release + 1e-8)/stride)
        repeat = passes > 1
        if length not in target_cache:
            target_cache[length] = _local(rhythm, start, length)
            lead_cache[length] = (*_lead_at(song, start, start + length), _local(lead_rhythm, start, length))
        target = target_cache[length]
        if not target.onsets:
            continue
        vocal = clip.rhythm
        shift = round(offset * GRID)
        if shift:
            vocal = Rhythm(*[(v << shift if shift > 0 else v >> -shift) for v in vars(vocal).values()])
        audible = vocal.sounding & target.sounding
        gate = ((audible & -audible).bit_length()-1)/GRID
        if not audible or gate > entrance + .25:
            continue
        accents = _recall(_close(vocal.accents), target.accents)
        entrances = _recall(_close(vocal.onsets), target.onsets)
        coverage = _recall(vocal.sounding, target.onsets)
        contour = (_recall(_close(vocal.up), target.up) + _recall(_close(vocal.down), target.down)) / 2
        sound_time = _recall(vocal.sounding, target.sounding)
        lead, lyrics, singing = lead_cache[length]
        heard = clip.section["text"]
        relation, explanation = (model.compare(lead["id"], lyrics, clip.section["id"], heard, pref["relationship"])
                                 if model and lead else (0., ""))
        structure = bool(lead and _section_kind(lead) == _section_kind(clip.section))
        progression = max(0, 1 - abs(clip.section["start"] - first) / duration)
        # Assess the whole first pass on the backing and lead rhythms.
        score = 2.8 * accents + 1.4 * entrances + 1.2 * contour + 2.2 * coverage + sound_time
        score += 0.4 * structure + 0.3 * progression + 2.3 * relation
        opposing = (vocal.up & _close(singing.down)) | (vocal.down & _close(singing.up))
        independent = vocal.accents & singing.sounding & ~_close(singing.accents)
        score -= (opposing.bit_count() + independent.bit_count()) / max(1, vocal.onsets.bit_count())
        if clip.rate != 1:
            score -= 0.12 if pref["musicalVariation"] == "varied" else 0.3
        count = seen[clip.words]
        if pref["lyricVariety"] == "varied":
            score -= min(2.5, 0.9 * count)
        else:
            score += .6 * clip.repetition
            score += 1.5 * (remembered == (clip.section["id"], clip.voice, clip.rate))
        span = math.ceil(release+(passes-1)*stride-1e-8)
        end = min(limit, start + max(4 if fragment else 1, span))
        best.append(Fit(score, clip, end, coverage, accents, explanation, repeat, passes, offset*4))
    return sorted(best, key=lambda f: (f.clip.section.get("passageKind") == "fragment", -f.score))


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


def _group_parts(song, tracks, target, clips, prefs, option, group, group_count, model, check_speed, lead_rhythm):
    rhythm, events = target
    seen, pattern_memory = Counter(), {}
    rotation = list(range(group + 1, 4, group_count))
    last_attacks = {}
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

    edges = [end for _,end in musical_regions(song, track_ids, preferred=8 if len(song["bars"]) > 32 else 4)]
    first = 0
    while first < edges[-1]:
        next_event = bisect_left(events, first * GRID)
        if next_event >= len(events):
            break
        first = max(first, events[next_event] // GRID)
        limit = edges[bisect_right(edges, min(edges[-1]-1, first+3))]
        for bar in range(first+1, limit):
            if not (rhythm.sounding >> (bar*GRID)) & FULL_BAR:
                limit = bar
                break
        lead, _ = _lead_at(song, first, limit)
        family = _section_kind(lead) if lead else ""
        signature = pattern_at.get(first, (family,))
        mic = rotation[len(parts) % len(rotation)]
        previous = last_attacks.get(mic)
        def choices(end):
            candidates = []
            ranked = _fits(song, rhythm, clips, first, end, prefs, seen, pattern_memory.get(signature), model, lead_rhythm)
            for fit in ranked:
                clip = fit.clip
                bounds = check_speed(clip.section["id"], clip.voice, clip.rate, first, fit.end, fit.repeat, previous, fit.offset)
                if bounds is None:
                    continue
                if candidates and clip.section.get("passageKind") == "fragment" and candidates[0][0].clip.section.get("passageKind") != "fragment":
                    break
                candidates.append((fit, bounds[1]))
                # Only the top alternatives within the score band can be selected.
                if len(candidates) > option + group + 1 or fit.score < candidates[0][0].score - 0.75:
                    break
            return candidates

        candidates = choices(limit)
        if not candidates or candidates[0][0].clip.section.get("passageKind") == "fragment":
            extended = limit
            while extended < min(edges[-1],first+32) and (rhythm.sounding >> (extended*GRID)) & FULL_BAR:
                extended += 1
            if extended > limit:
                longer = choices(extended)
                if longer and (not candidates or longer[0][0].clip.section.get("passageKind") != "fragment"):
                    candidates = longer
        if not candidates:
            first = limit
            continue
        # Several alternatives can share the same musical timbre.
        similar = [entry for entry in candidates if entry[0].score >= candidates[0][0].score - 0.75]
        # At least one alternative is exposed when the source genuinely
        # permits it. With three choices, vary which lane takes second pick.
        if len(similar) == 1 and option and len(candidates) > 1 and (len(parts) + group) % 3 == (option - 1) % 3:
            fit, last_onsets = candidates[1]
        else:
            rank = (option + group) % len(similar) if option else 0
            fit, last_onsets = similar[rank]
        last_attacks[mic] = last_onsets
        clip = fit.clip
        section = clip.section
        varied = prefs["musicalVariation"] == "varied"
        mode, sustain, delay = _fx(fit, varied)
        reasons = [section["label"], f"{clip.rate:g}×", f"{round(fit.accent * 100)}% of backing accents align"]
        if fit.relation:
            reasons.append(fit.relation)
        parts.append({"mic": mic, "startBar": first, "endBar": fit.end,
                      "sourceSong": song["id"], "section": section["id"], "voice": clip.voice,
                      "instruments": [t["id"] for t in tracks], "rate": clip.rate, "mode": mode, "repeat": fit.repeat, "sourcePasses": fit.passes,
                      "glideMs": 40 if varied else 0, "sustainMs": sustain, "offsetBeats": fit.offset,
                      "delay": delay, "reason": " · ".join(reasons)})
        first = fit.end
        seen[clip.words] += 1
        pattern_memory[signature] = (clip.section["id"], clip.voice, clip.rate)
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


def coverage(song, parts, sources):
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
    from song_builder_rhythm import singer_window, vocal_attack_pattern
    sections = section_index(song)
    voices = {v["id"]: v for v in song["voices"]}

    @lru_cache(maxsize=None)
    def pattern(section, voice):
        return vocal_attack_pattern(song, sections[section], voices[voice])

    @lru_cache(maxsize=4096)
    def check_speed(section, voice, rate, first, end, repeat, previous, offset):
        return singer_window(song, pattern(section, voice), first, end, rate=rate, offset_beats=offset, repeat=repeat, previous=previous)

    model = LyricModel(song["sections"]) if prefs["relationship"] in ("words", "themes", "opposite") else None
    target_layouts = {}
    lead_rhythm, _ = _target(song, song["voices"][:1])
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
            parts.extend(_group_parts(song, tracks, target, clips, prefs, option, (i + layout) % len(targets),
                                      len(targets), model, check_speed, lead_rhythm))
        parts.sort(key=lambda p: (p["startBar"], p["mic"]))
        if not parts:
            continue
        drafts.append({"name": f"Same song {option + 1}", "song": song["id"], "arrangement": song["arrangement"],
                       "parts": parts, "preferences": prefs.copy(), "summary": coverage(song, parts, {song["id"]: song})})
    return drafts


def donor_draft(song, donor, match, sequence="loop", reference_bar=0):
    """Play one donor on the lead bar clock, preserving its vocal line and speed."""
    if sequence not in ("loop", "ordered"):
        raise ValueError("Choose loop or ordered for the source sections")
    groups = _groups(song["parts"])
    voice = next(v for v in donor["voices"] if v["id"] == match["voice"])
    def eligible(section):
        section = section_voice(section, voice["id"])
        notes = sorted((a,b) for a,b,_,vel in voice["notes"] if vel > 0 and a < section["end"] and b > section["start"])
        return is_phrase((song_phase(donor,a),song_phase(donor,b),text)
                         for a,b,text in _eligible_words(notes,section))

    if sequence == "loop":
        sections = [find_section(donor, match["section"])]
    else:
        sections = [s for s in sorted(donor["sections"], key=lambda s: s["start"]) if eligible(s)]
    if not sections or not groups or (sequence == "loop" and not eligible(sections[0])):
        raise ValueError("This source needs sung sections and the lead needs a pitched instrument")
    from song_builder_rhythm import singer_window, vocal_attack_pattern
    total = len(song["bars"]) - 1
    parts = []
    first = index = 0
    last_attacks = None
    patterns = {s["id"]: vocal_attack_pattern(donor, s, voice) for s in sections}
    rates = [r for r in (2, 1, .5) if r <= match["rate"]]
    loop = sequence == "loop"
    source_meters = {passage_meter(donor, s["startBar"], s["endBar"]) for s in sections}
    while first < total:
        meter = passage_meter(song, first, first+1)
        limit = first+1
        while limit < total and passage_meter(song, limit, limit+1) == meter:
            limit += 1
        if not meter or meter not in source_meters:
            first = limit
            continue
        selected = quiet_tail = None
        for _ in sections:
            s = sections[index % len(sections)]
            index += 1
            for rate in rates:
                origin = source_origin(s)
                base = match["phaseBeats"]
                entry = (song_phase(donor, s["start"]) - origin) / rate
                if not loop and entry + base / 4 < -1e-8:
                    base += 4 * math.ceil(-entry - base / 4)
                release = (song_phase(donor, s["end"]) - origin) / rate
                # A focused loop must restart on its auditioned phase. Its
                # lead-in and ordered transitions can delay their entrance.
                keep_phase = loop and first >= reference_bar
                for pause in ((0,) if keep_phase else (0, .25, .5, 1., 2., 4.)):
                    offset = base + pause
                    if loop:
                        end = min(limit, reference_bar) if first < reference_bar else limit
                    else:
                        end = min(total, first + max(1, math.ceil(release + offset / 4 - 1e-8)))
                    if end > limit or meter != passage_meter(donor, s["startBar"], s["endBar"]):
                        continue
                    checked = singer_window(song, patterns[s["id"]], first, end, rate, offset, loop, last_attacks)
                    if checked is not None:
                        candidate = (s, rate, offset, end, checked)
                        if checked[0][1] is not None:
                            selected = candidate
                            break
                        if not quiet_tail and end == limit:
                            quiet_tail = candidate
                if selected:
                    break
            if selected:
                break
        selected = selected or quiet_tail
        if selected is None:
            if limit < total or (first and not passage_meter(song, 0, total)):
                first = limit
                continue
            raise ValueError("No playable arrangement stays within eight sung attacks per second.")
        s, rate, offset, end, checked = selected
        last_attacks = checked[1]
        for mic, tracks in enumerate(groups, 1):
            parts.append(dict(mic=mic, startBar=first, endBar=end, sourceSong=donor["id"],
                              section=s["id"], voice=voice["id"], instruments=[t["id"] for t in tracks],
                              rate=rate, offsetBeats=offset, repeat=loop,
                              mode="gated", sustainMs=0, glideMs=0, delay={"beats": 0, "decay": 0},
                              reason=match["reason"] if sequence == "loop" else s["label"]))
        first = end
    if not parts:
        raise ValueError("No safe matching passage. Review the meter and beat timing first.")
    sources = {song["id"]: song, donor["id"]: donor}
    return dict(name=donor["title"] + (" · loop" if sequence == "loop" else " · in order"),
                song=song["id"], arrangement=song["arrangement"], parts=parts,
                sourceRevisions={k: v["revision"] for k, v in sources.items()},
                summary=coverage(song, parts, sources), rhythmMatch=match, sequence=sequence)
