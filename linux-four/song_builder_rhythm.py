"""Rank borrowed sung phrases by their rhythm against the target carrier.

Use measured beat positions on each edition's own bar map. The scoring grid
has 96 ticks per bar. Compare only like meters. Repeats are phased
from the target chunk's start exactly as in song_builder_audio._project.
"""
from bisect import bisect_left, bisect_right
from collections import Counter
from functools import lru_cache
import math
from statistics import median

import numpy as np

from recording_timing import passage_meter, phase_at
from song_builder_audio import bar_phase, song_phase, song_time, find_section, section_voice
from song_builder_passages import cycle, match_sections, origin as source_origin

BEAT = 24
BAR = BEAT * 4
RATES = (1, 0.5, 2)
WORD_ONSET_GRACE_SECONDS = .080
OFFSETS = (0, 0.25, -0.25, 0.5, -0.5)


def _run(a, b):
    return ((1 << (b - a)) - 1) << a if b > a else 0


def _shift(bits, distance):
    return bits << distance if distance >= 0 else bits >> -distance


def _near(bits, ticks=2):
    mask = bits
    for i in range(1, ticks + 1):
        mask |= (bits << i) | (bits >> i)
    return mask


def is_phrase(words):
    """Require two sung entrances in a continuous phrase on the source bar grid.

    A quarter bar allows one grid tick of alignment slack at either end.
    Identical words are valid when the singer actually sings both.
    """
    first = previous = None
    first_word = ""
    release = 0.
    for start, end, text in sorted(words):
        word = "".join(c for c in text.casefold() if c.isalnum())
        if end <= start or not word:
            continue
        if first is None or start - release > 1:
            first, previous, first_word = start, start, word
        elif start > previous and end - first >= .25 - 2 / BAR:
            # A succession of isolated one-word bars still has no short hook.
            if word != first_word or start - previous < 1 - 1 / BAR:
                return True
        previous = start
        release = max(release, end)
    return False


def _eligible_words(notes, section):
    # Notes and lyric alignments are both in original recording seconds. An
    # unvoiced initial consonant can precede the first pitched vowel. Allow
    # up to 80 ms, and require actual overlap within the word on this voice.
    windows = []
    for a, b in notes:
        if windows and a <= windows[-1][1]:
            windows[-1][1] = max(windows[-1][1], b)
        else:
            windows.append([a, b])
    ends = [b for _, b in windows]
    for text, start, stop in section.get("words", []):
        a, b = max(start, section["start"]), min(stop, section["end"])
        if b <= a:
            continue
        i = bisect_right(ends, a)
        if i < len(windows) and windows[i][0] < b and windows[i][0] <= a + WORD_ONSET_GRACE_SECONDS:
            yield a, b, text



MIN_ATTACK_SECONDS = .125
_CLOCK_EPSILON = 1e-8
_STREAMS = ("word", "voice", "combined")
# Product limits for an unrehearsed singer. Melody identification slows at
# half/double tempo (doi:10.1177/0305735616671408); this is not a clinical cutoff.
MIN_ORIGINAL_SPEED, MAX_ORIGINAL_SPEED = 2/3, 1.5


def _in_tempo_range(speed):
    return MIN_ORIGINAL_SPEED - 1e-8 <= speed <= MAX_ORIGINAL_SPEED + 1e-8


def _attack_pattern(grid, section, note_spans, timing=None):
    # Match the dry singer gate. Pitches sounding at the same time are one
    # entrance; touching notes can re-attack. Carrier changes never enter here.
    gates = []
    for a, b in sorted(note_spans):
        if gates and (a == gates[-1][0] or a < gates[-1][1] - 1e-7):
            gates[-1] = (gates[-1][0], max(b, gates[-1][1]))
        else:
            gates.append((a, b))
    words = [(max(a, section["start"]), min(b, section["end"])) for text, a, b in section["words"]
             if text.strip() and a < section["end"] and b > section["start"] and b > a]
    starts = [a for a, _ in gates]
    matched = set()
    for a, b in sorted(words):
        lo, hi = bisect_left(starts, a - WORD_ONSET_GRACE_SECONDS), bisect_right(starts, a + WORD_ONSET_GRACE_SECONDS)
        # A word alignment and its pitched vowel may start a few ms apart.
        # Coalesce at most one corresponding gate, preserving every other attack.
        possible = (i for i in range(lo, hi) if i not in matched and gates[i][0] < b and gates[i][1] > a)
        i = min(possible, key=lambda j: abs(starts[j] - a), default=None)
        if i is not None:
            matched.add(i)
    combined = words + [span for i, span in enumerate(gates) if i not in matched]
    stride = cycle(section)
    streams = []
    smallest = (float("inf"), 0., 0.)
    periodic = float("inf")
    edge_a, edge_b = float("inf"), -float("inf")
    def position(t):
        return phase_at(timing, t) if timing else bar_phase(grid, t)
    for spans in (words, gates, combined):
        unique = {}
        for a, b in spans:
            unique[a] = max(b, unique.get(a, b))
        phases = [(position(a) - source_origin(section), position(b) - source_origin(section))
                  for a, b in sorted(unique.items())]
        streams.append(phases)
        if phases:
            edge_a, edge_b = min(edge_a, phases[0][0]), max(edge_b, phases[-1][0])
            # Include the wrap even if the section has only one attack.
            cyclic = sorted({a % stride for a, _ in phases})
            periodic = min(periodic, cyclic[0] + stride - cyclic[-1],
                           min((b - a for a, b in zip(cyclic, cyclic[1:])), default=stride))
        for (a, _), (b, _) in zip(phases, phases[1:]):
            if b - a < smallest[0]:
                smallest = (b - a, a, b)
    # Use adjacent entries within a source phrase. A rest between two lines
    # is not a syllable the singer has to stretch across that silence.
    anchors = streams[0] or streams[1]
    intervals = {(a, b) for a, b in (*anchors, *streams[1]) if b > a}
    intervals.update((a, b) for (a, release), (b, _) in zip(anchors, anchors[1:])
                     if b > a and b - release <= .5)
    sounding = []
    for a, b in sorted(intervals):
        if sounding and a <= sounding[-1][1]:
            sounding[-1][1] = max(sounding[-1][1], b)
        else:
            sounding.append([a, b])
    segments = []
    anchor = source_origin(section)
    for a, b in sounding:
        for i in range(math.floor(anchor+a), math.ceil(anchor+b)):
            j = min(len(grid)-2, max(0, i))
            lo, hi, seconds = max(i-anchor,a), min(i+1-anchor,b), grid[j+1]-grid[j]
            if segments and segments[-1][2] == seconds and lo <= segments[-1][1]:
                segments[-1][1] = max(hi, segments[-1][1])
            else:
                segments.append([lo, hi, seconds])
    lengths = [seconds for _, _, seconds in segments] or [grid[1]-grid[0]]
    return dict(sourceBars=stride, streams=streams, tempoSegments=segments,
                nativeBar=[min(lengths), median(lengths), max(lengths)],
                witness=list(smallest[1:]) if math.isfinite(smallest[0]) else None,
                periodic=periodic if math.isfinite(periodic) else None,
                bounds=[edge_a, edge_b] if math.isfinite(edge_a) else None)


def vocal_attack_pattern(source, section, voice):
    section = section_voice(section, voice["id"])
    notes = ((max(a, section["start"]), min(b, section["end"])) for a,b,_,v in voice["notes"]
             if v > 0 and a < section["end"] and b > section["start"] and b > a)
    return _attack_pattern(source["bars"], section, notes, source.get("timing"))


def _distinct(times):
    ordered = np.unique(times)
    if len(ordered) < 2:
        return ordered
    return ordered[np.r_[True, np.diff(ordered) > _CLOCK_EPSILON]]


def _project_attacks(target, pattern, start_bar, end_bar, rate, offset_beats, repeat, passes=None):
    # Use the renderer's native bar positions, clip bounds and repetition period.
    # Quantizing to grid ticks here would misclassify a 124 ms entrance as 125 ms.
    bars = np.asarray(target["bars"], dtype=float)
    origin = start_bar + offset_beats / 4
    step = pattern["sourceBars"] / rate
    cycles = max(0, math.ceil((end_bar - origin) / step - 1e-12)) if repeat else int(origin < end_bar)
    if passes is not None:
        cycles = min(cycles, passes)
    shifts = origin + np.arange(cycles)[:, None] * step
    low, high = max(0., bars[start_bar]), min(target["seconds"], bars[end_bar])
    result = []
    lo, hi = song_phase(target, low), song_phase(target, high)
    for stream in pattern["streams"]:
        if not stream or not cycles:
            result.append(np.empty(0))
            continue
        native = np.asarray(stream) / rate
        starts = (shifts + native[:, 0]).ravel()
        ends = (shifts + native[:, 1]).ravel()
        # Clipping in bar phase prevents edge clamping by np.interp from
        # resurrecting an entrance outside this part or the recording.
        inside = (starts < hi) & (ends > lo)
        phase = np.maximum(starts[inside], lo)
        i = np.clip(np.floor(phase).astype(int), 0, len(bars) - 2)
        if clock := target.get("timing"):
            starts_at = np.asarray(clock["starts"])
            local = (phase-i)*(starts_at[i+1]-starts_at[i])
            times = np.interp(starts_at[i]+local, np.arange(len(clock["pulses"])), clock["pulses"])
        else:
            times = bars[i] + (phase - i) * (bars[i+1] - bars[i])
        result.append(_distinct(times))
    return result


def speed_window(target, pattern, start_bar, end_bar, rate=1, offset_beats=0, repeat=False, previous=None):
    """Return (first,last) onsets for words, gate, reconciled streams; None means too fast."""
    streams = _project_attacks(target, pattern, start_bar, end_bar, rate, offset_beats, repeat)
    previous = previous or (None,) * 3
    first, last = [], []
    for times, before in zip(streams, previous):
        if len(times):
            if (before is not None and _CLOCK_EPSILON < times[0] - before < MIN_ATTACK_SECONDS - _CLOCK_EPSILON
                    or np.any(np.diff(times) < MIN_ATTACK_SECONDS - _CLOCK_EPSILON)):
                return None
            first.append(float(times[0]))
            last.append(float(times[-1]))
        else:
            first.append(None)
            last.append(before)
    return tuple(first), tuple(last)


def _tempo_ok(target, pattern, first, end, rate, offset, repeat, bar_lengths):
    low, typical, high = pattern["nativeBar"]
    shortest, usual, longest = bar_lengths
    if not _in_tempo_range(rate * typical / usual):
        return False
    if _in_tempo_range(rate * low / longest) and _in_tempo_range(rate * high / shortest):
        return True
    # At a tempo change only intervals that are actually sung count. Test the
    # physical seconds between corresponding words in every audible repetition.
    grid = target["bars"]
    start = first + offset / 4
    while start < end:
        for a, b, seconds in pattern["tempoSegments"]:
            left, right = max(first, start + a/rate), min(end, start + b/rate)
            if left >= right:
                continue
            for i in range(math.floor(left + 1e-9), math.ceil(right - 1e-9)):
                if not _in_tempo_range(rate * seconds / (grid[i+1]-grid[i])):
                    return False
        if not repeat:
            break
        start += pattern["sourceBars"] / rate
    return True


def _bar_lengths(grid, first, end):
    lengths = [b-a for a,b in zip(grid[first:end], grid[first+1:end+1])]
    return min(lengths), median(lengths), max(lengths)


def singer_window(target, pattern, first, end, rate=1, offset_beats=0, repeat=False, previous=None):
    if _tempo_ok(target, pattern, first, end, rate, offset_beats, repeat, _bar_lengths(target["bars"], first, end)):
        return speed_window(target, pattern, first, end, rate, offset_beats, repeat, previous)
    return None


def singable_preview_parts(target, sources, parts):
    """Check explicit choices first, then fill unused bars only where the singer can keep up."""
    patterns = {}
    accepted = []
    lanes = {}
    for part in sorted(parts, key=lambda p: (bool(p.get("continuation")), p["startBar"])):
        key = part["sourceSong"], part["section"], part["voice"]
        if key not in patterns:
            src = sources[key[0]]
            voice = next(v for v in src["voices"] if v["id"] == key[2])
            patterns[key] = vocal_attack_pattern(src, find_section(src, key[1]), voice)
        first, end = part["startBar"], part["endBar"]
        offset = 4 * (part.get("phraseStartBar", first) - first) + part.get("offsetBeats", 0)
        bounds = singer_window(target, patterns[key], first, end, part.get("rate", 1),
                               offset, part.get("repeat", False))
        lane = lanes.setdefault(part["mic"], [])
        if bounds:
            for i, (start, stop) in enumerate(zip(*bounds)):
                if start is None:
                    continue
                earlier = [last[i] for a, b, _, last in lane if b <= first and last[i] is not None]
                later = [on[i] for a, b, on, _ in lane if a >= end and on[i] is not None]
                if ((earlier and start - max(earlier) < MIN_ATTACK_SECONDS - _CLOCK_EPSILON) or
                        (later and min(later) - stop < MIN_ATTACK_SECONDS - _CLOCK_EPSILON)):
                    bounds = None
                    break
        if bounds is None:
            if part.get("continuation"):
                continue
            raise ValueError("This placement exceeds the singer’s pace or attack-spacing limits.")
        accepted.append(part)
        lane.append((first, end, *bounds))
    return sorted(accepted, key=lambda p: (p["startBar"], p["mic"]))


def draft_speed_violations(target, sources, parts):
    """Report every sub-125 ms interval per singer, including across source/part boundaries."""
    patterns, lanes = {}, {}
    for part in parts:
        key = part["sourceSong"], part["section"], part["voice"]
        if key not in patterns:
            source = sources[key[0]]
            section = find_section(source, key[1])
            voice = next(v for v in source["voices"] if v["id"] == key[2])
            patterns[key] = vocal_attack_pattern(source, section, voice)
        lane = lanes.setdefault(part["mic"], [[], [], []])
        projected = _project_attacks(target, patterns[key], part["startBar"], part["endBar"],
                                     part.get("rate", 1), part.get("offsetBeats", 0), part.get("repeat", False),
                                     part.get("sourcePasses"))
        for stream, times in zip(lane, projected):
            stream.extend(times)
    violations = []
    for mic, streams in lanes.items():
        for kind, stream in zip(_STREAMS, streams):
            times = _distinct(stream)
            for i in np.flatnonzero(np.diff(times) < MIN_ATTACK_SECONDS - _CLOCK_EPSILON):
                a, b = float(times[i]), float(times[i+1])
                violations.append(dict(mic=mic, kind=kind, start=a, end=b, gap=b-a))
    return violations

def _motions(notes):
    """Pitch movement between consecutive voiced notes, ignoring a new line after a rest."""
    last = None
    for a, b, pitch in sorted(notes):
        if last and a > last[0] + .01 and a - last[1] <= .5 and abs(pitch-last[2]) >= 2:
            yield a, pitch > last[2]
        if not last or a > last[0] + .01:
            last = a, b, pitch


def _words_only(words):
    return tuple("".join(c for c in w.casefold() if c.isalnum()) for w in words)


def _repetition(words):
    """Fraction of consecutive words that return with the same spacing a short cycle later."""
    labels = _words_only(text for _, _, text in words)
    gaps = [b[0]-a[0] for a,b in zip(words, words[1:])]
    best = 0.
    for period in range(1, min(8, len(words)//2) + 1):
        same = sum(labels[i] == labels[i-period] and labels[i+1] == labels[i+1-period]
                   and abs(gaps[i] - gaps[i-period]) < 1/24 for i in range(period, len(gaps)))
        best = max(best, same / max(1, len(gaps)-period))
    return best


def _variants(notes, words, bars, motion):
    # Count physical source entrances once at native resolution. Double time
    # can combine separate entrances on the destination grid; it cannot change
    # the number of observations supporting a source phrase.
    observed = len({round(a * BAR) for a, _, _ in words})
    vocabulary = len({text.casefold().strip(".,!?— ") for _, _, text in words})
    active_bars = len({math.floor(a) for a, _, _ in words})
    variants = []
    for rate in RATES:
        # Intervals can include a pickup before the source bar boundary.
        # Preserve its position through repetition and at both chunk edges.
        intervals = [(round(a * BAR / rate), max(round(a * BAR / rate) + 1, round(b * BAR / rate)))
                     for a, b in notes]
        starts = [a for a, _ in intervals]
        word_times = [(round(a * BAR / rate), round(b * BAR / rate)) for a, b, _ in words]
        origin = min(0, min(starts), min((a for a, _ in word_times), default=0))
        hits = gates = short16 = short8 = phrasing = 0
        for a, b in intervals:
            tick = 1 << (a - origin)
            hits |= tick
            gates |= _run(a - origin, b - origin)
            if b - a <= BEAT * .37:
                short16 |= tick
            if b - a <= BEAT * .68:
                short8 |= tick
        for a, b in word_times:
            tick = 1 << (a - origin)
            phrasing |= tick
            if b - a <= BEAT * .37:
                short16 |= tick
            if b - a <= BEAT * .68:
                short8 |= tick
        # Keep word and note attacks within the tolerance from being counted
        # twice when the lyric alignment leads the MIDI by a few milliseconds.
        hits |= phrasing & ~_near(hits, 2)
        if phrasing:
            # A short pitch-tracker fragment inside a continuous syllable
            # is weaker evidence than a word onset or a note following a rest.
            articulated = _near(phrasing) | (hits & ~(gates << 1))
            short8 &= articulated
            short16 &= articulated
        # Hex encodes long sections without JSON's decimal integer limits.
        up, down = (sum(1 << t for t in {round(a*BAR/rate)-origin for a, rises in motion if rises == direction})
                    for direction in (True, False))
        masks = [format(value, "x") for value in (hits, phrasing, short16, short8, gates, up, down)]
        # Preserve an original pickup as a pickup and a downbeat as a downbeat.
        # A compressed odd-bar loop can alternate its metrical position on successive passes.
        phases = [a for a, _, _ in words]
        def meter(offset):
            errors, weights = 0., 0.
            cycles = 2 if bars/rate % 1 else 1
            for cycle in range(cycles):
                for a in phases:
                    placed = (cycle*bars+a)/rate + offset/4
                    downbeat = abs(a-round(a)) <= 1/32
                    unit = 1 if downbeat else .25
                    diff = abs((placed-a+unit/2) % unit-unit/2)
                    weight = 2 if downbeat else 1
                    errors += weight * min(1., diff/(1/8))
                    weights += weight
            return 1-errors/max(1, weights)
        meter_scores = [meter(offset) for offset in OFFSETS]
        variants.append(dict(rate=rate, period=round(bars * BAR / rate), origin=origin, masks=masks,
                             observedWordHits=observed, distinctWords=vocabulary,
                             activeSourceBars=active_bars, meter=meter_scores))
    return variants


def donor_profile(song):
    """Return a JSON-safe cacheable rhythmic profile; each phrase retains its section/voice IDs."""
    result = {key: song.get(key, "") for key in ("id", "title", "artist", "arrangement")}
    result.update(phrases=[])
    grid = song["bars"]
    if len(grid) < 2:
        return result
    # Count distinct performances of adjacent lyric pairs, not duplicate annotations.
    occurrences = {}
    for sec in song["sections"]:
        sheet = sec.get("words", [])
        labels = _words_only(w for w, _, _ in sheet)
        for i, pair in enumerate(zip(labels, labels[1:])):
            occurrences.setdefault(pair, set()).add(sheet[i][1])
    passages = match_sections(song)
    for voice in song["voices"]:
        ordered = sorted(voice["notes"])
        starts = [n[0] for n in ordered]
        longest = max((n[1] - n[0] for n in ordered), default=0.)
        for section in passages:
            sec = section_voice(section, voice["id"])
            if not sec.get("text", "").strip() or sec["end"] <= sec["start"]:
                continue
            meter = passage_meter(song, sec["startBar"], sec["endBar"])
            if not meter:
                continue
            origin = source_origin(sec)
            lo = bisect_left(starts, sec["start"] - longest)
            hi = bisect_left(starts, sec["end"])
            source_notes = [(max(a, sec["start"]), min(b, sec["end"]))
                            for a, b, _, vel in ordered[lo:hi] if vel > 0 and b > max(a, sec["start"])]
            if not source_notes:
                continue
            notes = [(song_phase(song, a) - origin, song_phase(song, b) - origin) for a, b in source_notes]
            words = [(song_phase(song, a) - origin, song_phase(song, b) - origin, text)
                     for a, b, text in _eligible_words(source_notes, sec)]
            if not is_phrase(words):
                continue
            if words[0][0] - (song_phase(song, sec["words"][0][1]) - origin) > .5:
                continue
            labels = _words_only(text for _, _, text in words)
            returning = sum(len(occurrences.get(pair, ())) > 1 for pair in zip(labels, labels[1:])) / (len(labels)-1)
            motion = list(_motions((song_phase(song, max(a, sec["start"]))-origin,
                                    song_phase(song, min(b, sec["end"]))-origin, pitch)
                                   for a,b,pitch,vel in ordered[lo:hi] if vel > 0 and b > sec["start"]))
            stride = cycle(sec)
            result["phrases"].append(dict(recordingMeter=meter, section=sec["id"], voice=voice["id"], sectionLabel=sec["label"],
                                          voiceLabel=voice["label"], sourceBars=stride, kind=sec.get("passageKind","full"),
                                          sungBounds=[min(song_phase(song,w[1]) for w in sec["words"])-origin,
                                                     max(song_phase(song,w[2]) for w in sec["words"])-origin],
                                          attacks=_attack_pattern(grid, sec, source_notes, song.get("timing")),
                                          repetition=_repetition(words), returning=returning,
                                          variants=_variants(notes, words, stride, motion)))
    return result


def _track(song, track, first, end):
    bars = song["bars"]
    start_time, end_time = max(0, bars[first]), min(song["seconds"], bars[end])
    ticks = (end - first) * BAR
    hit_lengths = {}
    gates = 0
    for a, b, _, vel in track["notes"]:
        if a >= end_time or b <= start_time or b <= a or vel <= 0:
            continue
        onset = round((song_phase(song, a) - first) * BAR)
        stop = min(ticks, round((song_phase(song, b) - first) * BAR))
        lo = max(0, onset)
        gates |= _run(lo, max(lo, stop))
        if 0 <= onset < ticks and a >= start_time - 1e-6:
            hit_lengths[onset] = max(hit_lengths.get(onset, 0), max(1, stop - onset))
    return hit_lengths, gates


def _attacks(hit_lengths):
    # Treat notes of a strummed chord within 1/12 beat as one rhythmic attack.
    hits, lengths = [], []
    for tick, length in sorted(hit_lengths.items()):
        if hits and tick - hits[-1] <= 2:
            lengths[-1] = max(lengths[-1], length)
        else:
            hits.append(tick)
            lengths.append(length)
    return hits, lengths


def _rhythmic_weight(hit_lengths, bars):
    hits, _ = _attacks(hit_lengths)
    if not hits:
        return 0.
    counts = Counter(t // BAR for t in hits)
    intervals = [b - a for a, b in zip(hits, hits[1:]) if b - a <= 2 * BEAT]
    regular = 0.
    if intervals:
        regular = max(sum(abs(t - stride) <= max(1, stride * .2) for t in intervals)
                      for stride in (6, 8, 12, 16, 24, 48)) / len(intervals)
    # Distinct recurring entrances dominate irrespective of pitch, timbre, or
    # instrument name. A two-bar fill cannot outweigh a full-song ostinato.
    return median(counts.values()) * (.5 + .5 * regular) * math.sqrt(len(counts) / bars)


def _subdivision(hits):
    intervals = [b - a for a, b in zip(hits, hits[1:]) if b - a <= 2 * BAR]
    if len(intervals) < 2:
        return "sparse", 0
    groups = [(6, "sixteenth notes"), (8, "eighth-note triplets"), (12, "eighth notes"),
              (16, "quarter-note triplets"), (24, "quarter notes"), (48, "half notes")]
    counts = [(sum(abs(t - stride) <= max(1, stride * .2) for t in intervals), label, stride)
              for stride, label in groups]
    support, label, stride = max(counts, key=lambda x: x[0])
    if support / len(intervals) < .45:
        return "mixed attacks", median(intervals)
    return label, stride


def _target(song, instrument_ids, first, end, pace_scale=1):
    bars = song["bars"]
    end = len(song["bars"]) - 1 if end is None else end
    if not 0 <= first < end < len(song["bars"]):
        raise ValueError("Choose a valid range on the target recording")
    allowed = set(instrument_ids) if instrument_ids is not None else None
    tracks = []
    for part in song["parts"]:
        if allowed is not None and part["id"] not in allowed:
            continue
        lengths, gates = _track(song, part, first, end)
        if lengths:
            tracks.append((part, lengths, gates))
    if not tracks:
        return None
    if allowed is None:
        tracks = [max(tracks, key=lambda row: _rhythmic_weight(row[1], end - first))]
    combined, gates = {}, 0
    for _, lengths, sounds in tracks:
        gates |= sounds
        for tick, length in lengths.items():
            combined[tick] = max(combined.get(tick, 0), length)
    ticks, durations = _attacks(combined)
    # A second singer assigned the same instrument can carry every other pulse.
    # Keep the underlying carrier sounding and score the singer on that subdivision.
    step = max(1, round(1 / pace_scale))
    ticks, durations = ticks[::step], durations[::step]
    hits = sum(1 << t for t in ticks)
    active = sum(_run(i * BAR, (i + 1) * BAR) for i in {t // BAR for t in ticks})
    label, stride = _subdivision(ticks)
    measured = song.get("observedBeatsByBar", {})
    beat_counts = sorted({measured.get(str(i), measured.get(i)) for i in range(first, end)} - {None})
    if any(n != 4 for n in beat_counts):
        # The renderer still maps phrases in fractions of a measured bar.
        # Detected beat counts do not establish a time signature.
        if label not in ("sparse", "mixed attacks"):
            label = f"1/{round(BAR / stride)} of a measured bar"
    def phase(t):
        return song_phase(song, t) - first
    def mask(phases):
        return sum(1 << t for t in {round(a*BAR) for a in phases if 0 <= a < end-first})
    start_time, stop_time = bars[first], bars[end]
    lead_notes = song["voices"][0]["notes"] if song.get("voices") else []
    lead = [(phase(a), phase(b), k) for a,b,k,v in lead_notes if v and a < stop_time and b > start_time]
    lead_gate = 0
    for a,b,_ in lead:
        lead_gate |= _run(max(0, round(a*BAR)), min((end-first)*BAR, round(b*BAR)))
    lyric_attacks = set()
    for w in song.get("leadWords", []):
        if w["start"] < stop_time and w["end"] > start_time:
            a, b = phase(w["start"]), phase(w["end"])
            lyric_attacks.add(a)
            lead_gate |= _run(max(0, round(a*BAR)), min((end-first)*BAR, round(b*BAR)))
    lead_hits = mask(lyric_attacks or (a for a,_,_ in lead))
    motion = list(_motions(lead))
    durations_by_bar = _bar_lengths(bars, first, end)
    shortest = durations_by_bar[0]
    if clock := song.get("timing"):
        # The fast safety bound must include the fastest beat within a bar.
        for i in range(first, end):
            a,b = clock["starts"][i:i+2]
            pulses = clock["pulses"]
            shortest = min(shortest, (b-a)*min(pulses[j+1]-pulses[j] for j in range(a,b)))
    return dict(clock=song, first=first, end=end, recordingMeter=passage_meter(song, first, end), minBar=shortest, barLengths=durations_by_bar,
                leadGate=lead_gate, leadHits=_near(lead_hits), leadUp=_near(mask(a for a,up in motion if up)),
                leadDown=_near(mask(a for a,up in motion if not up)),
                activeBars=sorted({t // BAR for t in ticks}), ticks=(end - first) * BAR, hits=hits, close=_near(hits),
                tight=_near(hits, 1), count=len(ticks), gates=gates, voiced=gates.bit_count(), active=active,
                shortField=2 if stride and stride <= BEAT * .4 else 3,
                held=median(durations) >= BEAT * .85 and (not stride or stride >= BEAT),
                instruments=[p["id"] for p, _, _ in tracks], labels=[p["label"] for p, _, _ in tracks],
                subdivision=label, beatCounts=beat_counts)


@lru_cache(maxsize=512)
def _repeats(period, count):
    return ((1 << (period * count)) - 1) // ((1 << period) - 1)


def _tile(bits, period, count):
    if count <= 0:
        return 0
    if count == 1 or not bits:
        return bits
    if bits.bit_length() <= period:
        return bits * _repeats(period, count)
    # Overhanging pickups/decays may overlap the next repeat. OR handles
    # collisions without introducing the carries of integer multiplication.
    result, step = 0, period
    while count:
        if count & 1:
            result = (result << step) | bits
        count >>= 1
        if count:
            bits |= bits << step
            step *= 2
    return result


def _safe_fit(target, phrase, rate, offset, previous):
    pattern = phrase["attacks"]
    song = target["clock"]
    first, end = target["first"], target["end"]
    origin = first + offset / 4
    lo = max(0., song["bars"][first])
    hi = min(song["seconds"], song["bars"][end])
    if not pattern["bounds"]:
        return False
    # Cheap exact bounds handle the common cases without expanding hundreds
    # of repeats per candidate. Only ambiguous tempo changes need full projection.
    witness = pattern["witness"]
    if witness:
        a, b = (song_time(song, origin + phase / rate) for phase in witness)
        if lo <= a < b < hi and _CLOCK_EPSILON < b - a < MIN_ATTACK_SECONDS - _CLOCK_EPSILON:
            return False
    earliest = song_time(song, origin + pattern["bounds"][0] / rate)
    has_gate = (pattern["streams"][1] and
                song_time(song, origin + pattern["streams"][1][0][0] / rate) < hi)
    clears_seam = all(t is None or earliest - t >= MIN_ATTACK_SECONDS - _CLOCK_EPSILON
                      for t in (previous or ()))
    if (has_gate and lo <= earliest < hi and clears_seam and
            pattern["periodic"] * target["minBar"] / rate >= MIN_ATTACK_SECONDS - _CLOCK_EPSILON):
        return True
    bounds = speed_window(song, pattern, first, end, rate, offset, True, previous)
    return bounds is not None and bounds[0][1] is not None


def _best(target, phrase, previous=None, placement=False):
    if not target.get("recordingMeter", "4/4") or target.get("recordingMeter", "4/4") != phrase.get("recordingMeter", "4/4"):
        return None
    n, target_hits = target["ticks"], target["hits"]
    window = (1 << n) - 1
    best = None
    for variant in phrase["variants"]:
        period, rate = variant["period"], variant["rate"]
        original_speed = rate * phrase["attacks"]["nativeBar"][1] / target["barLengths"][1]
        if not _in_tempo_range(original_speed):
            continue
        hits, words, sixteenths, eighths, gates, up, down = (int(s, 16) for s in variant["masks"])
        short = sixteenths if target["shortField"] == 2 else eighths
        tiled = {}
        offsets = list(OFFSETS)
        if placement:
            carrier = (target_hits & -target_hits).bit_length() - 1
            aligned = round(8 * (carrier / BEAT - 4*phrase["sungBounds"][0]/rate)) / 8
            if all(abs(aligned-v) > 1e-6 for v in offsets):
                offsets.append(aligned)
        for i, offset in enumerate(offsets):
            beats = round(offset * BEAT)
            if placement:
                # Place the first sung word at the carrier entrance (within one beat).
                entry = phrase["sungBounds"][0] / rate + offset/4
                if entry < -1e-6 or abs(entry - carrier/BAR) > .25:
                    continue
                release = phrase["sungBounds"][1] / rate + offset/4
                length = n / BAR
                if release > length + 1e-7:
                    continue
                if phrase["kind"] == "fragment" and (length < 4 or release + period/BAR > length + 1e-7):
                    continue
            repeats = max(0, (n - beats + period - 1) // period)
            if repeats not in tiled:
                tiled[repeats] = [_tile(m, period, repeats) for m in (hits, words, short, gates, up, down)]
            shift = variant["origin"] + beats
            on, word, brief, gate, rise, fall = (_shift(m, shift) & window for m in tiled[repeats])
            # Hearing one word from a longer source before the passage cuts off
            # cannot establish the original phrase, even if the carrier fits.
            if (_shift(words, shift) & window).bit_count() < 2 or not (gate & target["gates"]):
                continue
            if placement:
                # A source that leaves a full active carrier bar without a sung
                # gate introduces the very gaps that borrowing a passage should fill.
                audible = gate & target["gates"]
                if not audible or (audible & -audible).bit_length()-1 > carrier+BEAT:
                    continue
                if any(not (audible >> (bar * BAR)) & ((1 << BAR)-1) for bar in target["activeBars"]):
                    continue
            covered = target_hits & _near(on)
            attack = covered.bit_count() / target["count"]
            available = on & target["active"]
            precision = (available & target["close"]).bit_count() / max(1, available.bit_count())
            direct = (gate & target_hits).bit_count() / target["count"]
            duration = (gate & target["gates"]).bit_count() / max(1, target["voiced"])
            word_hits = (_near(word) & target_hits).bit_count() / target["count"]
            articulation = (_near(brief) & target_hits).bit_count() / target["count"]
            tight = (_near(on, 1) & target_hits).bit_count() / target["count"]
            rhythmic_attack = .6 * tight + .4 * attack
            rhythmic_precision = .6 * (available & target["tight"]).bit_count() / max(1, available.bit_count()) + .4 * precision
            if target["held"]:
                value = .21*rhythmic_attack + .18*rhythmic_precision + .43*duration + .12*direct + .06*word_hits
            else:
                value = .30*rhythmic_attack + .18*rhythmic_precision + .20*articulation + .24*word_hits + .08*direct
            value *= (1 - .065 * min(4, abs(offset))) * (1 if rate == 1 else .975)
            # The tiled phrase may be tested thousands of times, but it is
            # still only one observation of the singer. Give little weight to
            # this uncertainty for a local excerpt within one source pass.
            extrapolated = max(0., 1 - period / n)
            uncertainty = (.15 * 4 / (4 + variant["observedWordHits"])
                           + .06 * 2 / (2 + variant["distinctWords"])
                           + .06 * 2 / (2 + variant["activeSourceBars"]))
            confidence = 1 - extrapolated * uncertainty
            raw_score = value
            value *= confidence
            meter = variant["meter"][i] if i < len(OFFSETS) else max(0., 1 - abs(offset-round(offset/4)*4)/2)
            tempo_cost = max(0., abs(math.log2(original_speed)) - math.log2(1.15))
            words_per_bar = word.bit_count() * BAR/n
            carrier_density = target["count"] * BAR/n
            pace_fit = min(words_per_bar, carrier_density) / max(.01, words_per_bar, carrier_density)
            # Busy independent entrances during a lead line compete for attention.
            # Opposing simultaneous melodic motion adds evidence. Listening to a
            # flat chant or a response in a lead rest incurs no contour penalty.
            competing = (word & target["leadGate"] & ~target["leadHits"]).bit_count() / max(1, word.bit_count())
            contrary = ((rise & target["leadDown"]) | (fall & target["leadUp"])).bit_count() / max(1, word.bit_count())
            lead_conflict = min(1., .55*competing + .45*contrary)
            repetition = max(phrase["repetition"], min(1., 1/phrase["sourceBars"]) * extrapolated)
            familiarity = .6*phrase["returning"] + .4*repetition
            value *= (1 - .4*tempo_cost) * (.75 + .25*meter) * (.89 + .11*pace_fit)
            value *= (1 - .20*lead_conflict) * (.94 + .06*familiarity)
            if placement:
                value *= 1 - .15 * min(1, 4*abs(entry-carrier/BAR))
            if ((best is None or value > best["score"])
                    and _safe_fit(target, phrase, rate, offset, previous)
                    and _tempo_ok(target["clock"], phrase["attacks"], target["first"], target["end"],
                                  rate, offset, True, target["barLengths"])):
                best = dict(score=value, rate=rate, phaseBeats=offset, attackCoverage=attack,
                            originalSpeed=original_speed, meterFit=meter, wordsPerBar=words_per_bar,
                            repetition=repetition, returningWords=phrase["returning"], leadConflict=lead_conflict,
                            directCoverage=direct, hitPrecision=precision, durationCoverage=duration, tightCoverage=tight, rawScore=raw_score,
                            sourceConfidence=confidence, observedWordHits=variant["observedWordHits"],
                            distinctWords=variant["distinctWords"], activeSourceBars=variant["activeSourceBars"],
                            wordCoverage=word_hits, shortCoverage=articulation, _covered=covered)
    return best


def _summary(target, profile, phrase, best):
    covered = best.pop("_covered")
    # Locate a representative target excerpt within the ongoing phrase loop.
    # Prefer passages with many covered strikes over a near-empty perfect bar.
    bars = target["end"] - target["first"]
    length = min(4, bars)
    mask = (1 << (length * BAR)) - 1
    best_window, weight = 0, -1
    for i in range(bars - length + 1):
        hits = (target["hits"] >> (i * BAR)) & mask
        matches = ((covered >> (i * BAR)) & mask).bit_count()
        merit = matches / math.sqrt(max(1, hits.bit_count()))
        if merit > weight:
            best_window, weight = i, merit
    start = target["first"] + best_window
    return dict(**best, id=profile["id"], sourceSong=profile["id"], title=profile.get("title", ""),
                artist=profile.get("artist", ""), arrangement=profile.get("arrangement", ""),
                section=phrase["section"], voice=phrase["voice"], sectionLabel=phrase["sectionLabel"],
                passageKind=phrase["kind"],
                voiceLabel=phrase["voiceLabel"], repeat=True, sourceBars=phrase["sourceBars"],
                offsetBeats=best["phaseBeats"], targetInstruments=target["instruments"],
                targetLabels=target["labels"], targetAttacks=target["count"], targetSubdivision=target["subdivision"],
                observedBeatsPerBar=target["beatCounts"], phaseUnit="quarter of a measured bar",
                strongestStartBar=start, strongestEndBar=start+length,
                measuredStartBar=target["first"], measuredEndBar=target["end"],
                reason=f"{round(100*best['attackCoverage'])}% of backing attacks align, "
                       f"{round(100*best['wordCoverage'])}% with word entrances, at {best['rate']:g}×. "
                       f"{best['observedWordHits']} timed word entrances in the source.")


def rank_phrases(target, profile, limit=10, instrument_ids=None, first_bar=0, end_bar=None, previous=None, pace_scale=1, placement=False):
    """Rank all eligible sections/voices of one donor against a target bar range."""
    reference = _target(target, instrument_ids, first_bar, end_bar, pace_scale)
    if reference is None:
        return []
    ranked = [(p, fit) for p in profile["phrases"] if (fit := _best(reference, p, previous, placement)) is not None]
    ranked.sort(key=lambda item: -item[1]["score"])
    return [_summary(reference, profile, p, score) for p, score in ranked[:limit]]


def rank_donors(target, profiles, limit=10, instrument_ids=None, first_bar=0, end_bar=None, pace_scale=1, placement=False):
    """Rank one best repeating section per other recording, on target musical time."""
    reference = _target(target, instrument_ids, first_bar, end_bar, pace_scale)
    if reference is None:
        return []
    if not reference["recordingMeter"]:
        if first_bar or (end_bar is not None and end_bar != len(target["bars"])-1):
            return []  # Never silently change an explicitly selected range.
        # Whole-recording search can still audition a stable passage. Choose
        # the one with the most active bars and recheck each actual placement.
        ranges = []
        i = 0
        while i < reference["end"]:
            meter = passage_meter(target, i, i+1)
            j = i+1
            while j < reference["end"] and passage_meter(target, j, j+1) == meter:
                j += 1
            if meter:
                ranges.append((sum(i<=n<j for n in reference["activeBars"]), j-i, i, j))
            i = j
        if not ranges or not max(ranges)[0]:
            return []
        _,_,start,stop = max(ranges)
        reference = _target(target, instrument_ids, start, stop, pace_scale)
        if reference is None:
            return []
    ranked = []
    for profile in profiles:
        if profile["id"] == target["id"]:
            continue
        best = None
        for phrase in profile["phrases"]:
            fit = _best(reference, phrase, placement=placement)
            if fit is None:
                continue
            priority = (placement and phrase["kind"] != "fragment", fit["score"])
            if best is None or priority > (placement and best[0]["kind"] != "fragment", best[1]["score"]):
                best = phrase, fit
        if best is not None:
            ranked.append((profile, *best))
    ranked.sort(key=lambda item: -item[2]["score"])
    return [_summary(reference, profile, phrase, score) for profile, phrase, score in ranked[:limit]]
