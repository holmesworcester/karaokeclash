"""Rank borrowed sung phrases by their rhythm against the target carrier.

Measure in beats on each edition's own bar map. The scoring grid has 24 ticks
per beat; it represents straight sixteenths and triplets. Repeats are phased
from the target chunk's start exactly as in song_builder_audio._project.
"""
from bisect import bisect_left, bisect_right
from collections import Counter
from functools import lru_cache
import math
from statistics import median

import numpy as np

from song_builder_audio import bar_phase, bar_time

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


def _attack_pattern(grid, section, note_spans):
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
    stride = max(1, section["endBar"] - section["startBar"])
    streams = []
    smallest = (float("inf"), 0., 0.)
    periodic = float("inf")
    edge_a, edge_b = float("inf"), -float("inf")
    for spans in (words, gates, combined):
        unique = {}
        for a, b in spans:
            unique[a] = max(b, unique.get(a, b))
        phases = [(bar_phase(grid, a) - section["startBar"], bar_phase(grid, b) - section["startBar"])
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
    return dict(sourceBars=stride, streams=streams,
                witness=list(smallest[1:]) if math.isfinite(smallest[0]) else None,
                periodic=periodic if math.isfinite(periodic) else None,
                bounds=[edge_a, edge_b] if math.isfinite(edge_a) else None)


def vocal_attack_pattern(source, section, voice):
    notes = ((max(a, section["start"]), min(b, section["end"])) for a,b,_,v in voice["notes"]
             if v > 0 and a < section["end"] and b > section["start"] and b > a)
    return _attack_pattern(source["bars"], section, notes)


def _distinct(times):
    ordered = np.unique(times)
    if len(ordered) < 2:
        return ordered
    return ordered[np.r_[True, np.diff(ordered) > _CLOCK_EPSILON]]


def _project_attacks(target, pattern, start_bar, end_bar, rate, offset_beats, repeat):
    # Use the renderer's native bar positions, clip bounds and repetition period.
    # Quantizing to grid ticks here would misclassify a 124 ms entrance as 125 ms.
    bars = np.asarray(target["bars"], dtype=float)
    origin = start_bar + offset_beats / 4
    step = pattern["sourceBars"] / rate
    cycles = max(0, math.ceil((end_bar - origin) / step - 1e-12)) if repeat else int(origin < end_bar)
    shifts = origin + np.arange(cycles)[:, None] * step
    low, high = max(0., bars[start_bar]), min(target["seconds"], bars[end_bar])
    result = []
    lo, hi = bar_phase(bars, low), bar_phase(bars, high)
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


def draft_speed_violations(target, sources, parts):
    """Report every sub-125 ms interval per singer, including across source/part boundaries."""
    patterns, lanes = {}, {}
    for part in parts:
        key = part["sourceSong"], part["section"], part["voice"]
        if key not in patterns:
            source = sources[key[0]]
            section = next(s for s in source["sections"] if s["id"] == key[1])
            voice = next(v for v in source["voices"] if v["id"] == key[2])
            patterns[key] = vocal_attack_pattern(source, section, voice)
        lane = lanes.setdefault(part["mic"], [[], [], []])
        projected = _project_attacks(target, patterns[key], part["startBar"], part["endBar"],
                                     part.get("rate", 1), part.get("offsetBeats", 0), part.get("repeat", False))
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

def _variants(notes, words, bars):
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
        masks = [format(value, "x") for value in (hits, phrasing, short16, short8, gates)]
        variants.append(dict(rate=rate, period=round(bars * BAR / rate), origin=origin, masks=masks,
                             observedWordHits=observed, distinctWords=vocabulary,
                             activeSourceBars=active_bars))
    return variants


def donor_profile(song):
    """Return a JSON-safe cacheable rhythmic profile; each phrase retains its section/voice IDs."""
    result = {key: song.get(key, "") for key in ("id", "title", "artist", "arrangement")}
    result.update(phrases=[])
    grid = song["bars"]
    if len(grid) < 2:
        return result
    for voice in song["voices"]:
        ordered = sorted(voice["notes"])
        starts = [n[0] for n in ordered]
        longest = max((n[1] - n[0] for n in ordered), default=0.)
        for sec in song["sections"]:
            if not sec.get("text", "").strip() or sec["end"] <= sec["start"]:
                continue
            origin = sec["startBar"]
            lo = bisect_left(starts, sec["start"] - longest)
            hi = bisect_left(starts, sec["end"])
            source_notes = [(max(a, sec["start"]), min(b, sec["end"]))
                            for a, b, _, vel in ordered[lo:hi] if vel > 0 and b > max(a, sec["start"])]
            if not source_notes:
                continue
            notes = [(bar_phase(grid, a) - origin, bar_phase(grid, b) - origin) for a, b in source_notes]
            words = [(bar_phase(grid, a) - origin, bar_phase(grid, b) - origin, text)
                     for a, b, text in _eligible_words(source_notes, sec)]
            if not is_phrase(words):
                continue
            stride = max(1, sec["endBar"] - sec["startBar"])
            result["phrases"].append(dict(section=sec["id"], voice=voice["id"], sectionLabel=sec["label"],
                                          voiceLabel=voice["label"], sourceBars=stride,
                                          attacks=_attack_pattern(grid, sec, source_notes),
                                          variants=_variants(notes, words, stride)))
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
        onset = round((bar_phase(bars, a) - first) * BAR)
        stop = min(ticks, round((bar_phase(bars, b) - first) * BAR))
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


def _target(song, instrument_ids, first, end):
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
    return dict(clock=song, first=first, end=end, minBar=min(b-a for a,b in zip(bars[first:end], bars[first+1:end+1])), ticks=(end - first) * BAR, hits=hits, close=_near(hits),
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
        a, b = (bar_time(song["bars"], origin + phase / rate) for phase in witness)
        if lo <= a < b < hi and _CLOCK_EPSILON < b - a < MIN_ATTACK_SECONDS - _CLOCK_EPSILON:
            return False
    earliest = bar_time(song["bars"], origin + pattern["bounds"][0] / rate)
    has_gate = (pattern["streams"][1] and
                bar_time(song["bars"], origin + pattern["streams"][1][0][0] / rate) < hi)
    clears_seam = all(t is None or earliest - t >= MIN_ATTACK_SECONDS - _CLOCK_EPSILON
                      for t in (previous or ()))
    if (has_gate and lo <= earliest < hi and clears_seam and
            pattern["periodic"] * target["minBar"] / rate >= MIN_ATTACK_SECONDS - _CLOCK_EPSILON):
        return True
    bounds = speed_window(song, pattern, first, end, rate, offset, True, previous)
    return bounds is not None and bounds[0][1] is not None


def _best(target, phrase, previous=None):
    n, target_hits = target["ticks"], target["hits"]
    window = (1 << n) - 1
    best = None
    for variant in phrase["variants"]:
        period, rate = variant["period"], variant["rate"]
        hits, words, sixteenths, eighths, gates = (int(s, 16) for s in variant["masks"])
        short = sixteenths if target["shortField"] == 2 else eighths
        tiled = {}
        for offset in OFFSETS:
            beats = round(offset * BEAT)
            repeats = max(0, (n - beats + period - 1) // period)
            if repeats not in tiled:
                tiled[repeats] = [_tile(m, period, repeats) for m in (hits, words, short, gates)]
            shift = variant["origin"] + beats
            on, word, brief, gate = (_shift(m, shift) & window for m in tiled[repeats])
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
            value *= (1 - .065 * abs(offset)) * (1 if rate == 1 else .975)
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
            if (best is None or value > best["score"]) and _safe_fit(target, phrase, rate, offset, previous):
                best = dict(score=value, rate=rate, phaseBeats=offset, attackCoverage=attack,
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
                voiceLabel=phrase["voiceLabel"], repeat=True, sourceBars=phrase["sourceBars"],
                offsetBeats=best["phaseBeats"], targetInstruments=target["instruments"],
                targetLabels=target["labels"], targetAttacks=target["count"], targetSubdivision=target["subdivision"],
                observedBeatsPerBar=target["beatCounts"], phaseUnit="quarter of a measured bar",
                strongestStartBar=start, strongestEndBar=start+length,
                reason=f"{round(100*best['attackCoverage'])}% of backing attacks align, "
                       f"{round(100*best['wordCoverage'])}% with word entrances, at {best['rate']:g}×. "
                       f"{best['observedWordHits']} timed word entrances in the source.")


def rank_phrases(target, profile, limit=10, instrument_ids=None, first_bar=0, end_bar=None, previous=None):
    """Rank all eligible sections/voices of one donor against a target bar range."""
    reference = _target(target, instrument_ids, first_bar, end_bar)
    if reference is None:
        return []
    ranked = [(p, fit) for p in profile["phrases"] if (fit := _best(reference, p, previous)) is not None]
    ranked.sort(key=lambda item: -item[1]["score"])
    return [_summary(reference, profile, p, score) for p, score in ranked[:limit]]


def rank_donors(target, profiles, limit=10, instrument_ids=None, first_bar=0, end_bar=None):
    """Rank one best repeating section per other recording, on target musical time."""
    reference = _target(target, instrument_ids, first_bar, end_bar)
    if reference is None:
        return []
    ranked = []
    for profile in profiles:
        if profile["id"] == target["id"]:
            continue
        best = None
        for phrase in profile["phrases"]:
            fit = _best(reference, phrase)
            if fit is not None and (best is None or fit["score"] > best[1]["score"]):
                best = phrase, fit
        if best is not None:
            ranked.append((profile, *best))
    ranked.sort(key=lambda item: -item[2]["score"])
    return [_summary(reference, profile, phrase, score) for profile, phrase, score in ranked[:limit]]
