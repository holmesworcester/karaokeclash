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

from song_builder_audio import bar_phase, section_voice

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
        for section in song["sections"]:
            sec = section_voice(section, voice["id"])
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
            stride = max(1, sec["endBar"] - sec["startBar"])
            result["phrases"].append(dict(section=sec["id"], voice=voice["id"], sectionLabel=sec["label"],
                                          voiceLabel=voice["label"], sourceBars=stride,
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
    return dict(first=first, end=end, ticks=(end - first) * BAR, hits=hits, close=_near(hits),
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


def _best(target, phrase):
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
            if best is None or value > best["score"]:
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


def rank_phrases(target, profile, limit=10, instrument_ids=None, first_bar=0, end_bar=None):
    """Rank all eligible sections/voices of one donor against a target bar range."""
    reference = _target(target, instrument_ids, first_bar, end_bar)
    if reference is None:
        return []
    ranked = [(p, _best(reference, p)) for p in profile["phrases"]]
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
            if best is None or fit["score"] > best[1]["score"]:
                best = phrase, fit
        if best is not None:
            ranked.append((profile, *best))
    ranked.sort(key=lambda item: -item[2]["score"])
    return [_summary(reference, profile, phrase, score) for profile, phrase, score in ranked[:limit]]
