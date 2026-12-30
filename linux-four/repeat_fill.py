"""Pool recurring instrument attacks on one recording's bar clock, before mic routing."""
from bisect import bisect_right
from collections import Counter, defaultdict
from itertools import accumulate, groupby
from math import ceil, isfinite
import re
from statistics import median

# A bit per pitch and onset position. Two guard bits keep adjacent pitches
# separate when we widen an attack by a bin to allow for performance jitter.
BINS = 32
VOICE = re.compile(r"\b(voices?|vocals?|singers?|choir|oohs?|aahs?)\b", re.I)


def _neighbors(bars):
    """Match the pitched ensemble, including a dropout between two matching bars."""
    signatures = []
    for notes in bars:
        bits = 0
        for pitch, phase, *_ in notes:
            slot = max(0, round(phase * BINS))
            bits |= 1 << (int(pitch) * (BINS + 3) + slot + 1)
        signatures.append(bits)
    wide = [bits | (bits << 1) | (bits >> 1) for bits in signatures]
    sizes = [bits.bit_count() for bits in signatures]
    matches = [set() for _ in bars]
    # Compare diagonals so context never jumps between different returns.
    for gap in range(1, len(bars)):
        hits = [min((signatures[i] & wide[i+gap]).bit_count(),
                    (signatures[i+gap] & wide[i]).bit_count())
                for i in range(len(bars)-gap)]
        # Dice similarity on pitched attacks. Whole-subset matches can
        # still identify a pass where one instrument disappeared completely.
        similarity = [2*n / max(1, sizes[i]+sizes[i+gap]) for i, n in enumerate(hits)]
        strong = [n >= 2 and similarity[i] >= .6 for i, n in enumerate(hits)]
        for i, n in enumerate(hits):
            j = i + gap
            before = i > 0 and strong[i-1]
            after = i+1 < len(hits) and strong[i+1]
            smaller = min(sizes[i], sizes[j])
            subset = n >= 2 and n == smaller
            partial = (before or after) and similarity[i] >= 1/3
            dropout = before and after and (n > 0 or smaller == 0)
            if strong[i] or subset or partial or dropout:
                matches[i].add(j)
                matches[j].add(i)
    return matches


def _votes(bars, neighbors):
    # Only original detections can vote. A unison or a retrigger in the
    # same bar cannot turn one observation into two.
    # Include the target in the denominator. Two hits out of three count,
    # but two out of twenty would spread a rare variation through the song.
    minimum = max(2, ceil((len(neighbors)+1) / 3))
    notes = sorted((pitch, phase, i, lane, index, length, velocity)
                   for i in neighbors for pitch, phase, lane, index, length, velocity in bars[i])
    for pitch, rows in groupby(notes, key=lambda row: row[0]):
        group = {}
        for _, phase, bar, lane, index, length, velocity in rows:
            if group and phase - first > .045:
                if len(group) >= minimum:
                    yield pitch, list(group.values())
                group = {}
            if not group:
                first = phase
            group.setdefault(bar, (phase, lane, index, length, velocity))
        if len(group) >= minimum:
            yield pitch, list(group.values())


def _merge(track, additions):
    # Compound lanes refer to notes by index. Copy each new note's patch
    # from the occurrence that supplied it, and reindex after sorting.
    rows = [(list(note), i) for i, note in enumerate(track["notes"])] + additions
    rows.sort()
    result = dict(track, notes=[note for note, _ in rows])
    if "presets" in track:
        result["presets"] = []
        for preset in track["presets"]:
            indices = set(preset["indices"])
            result["presets"].append(dict(preset, indices=[i for i, (_, old) in enumerate(rows) if old in indices]))
    return result


def fill_repeats(tracks, grid, seconds):
    """Return a playback copy and number of additions. Notes use recording seconds."""
    if (len(grid) < 4 or not all(map(isfinite, grid)) or
            any(a >= b for a, b in zip(grid, grid[1:]))):
        return tracks, 0
    widths = [b-a for a, b in zip(grid, grid[1:])]
    bars = [[] for _ in widths]
    sounding = defaultdict(list)
    for lane, track in enumerate(tracks):
        if track.get("channel") == 9 or VOICE.search(track.get("label") or track.get("name") or ""):
            continue
        for index, (a, b, pitch, velocity) in enumerate(track["notes"]):
            if b <= a or velocity <= 0 or a >= seconds:
                continue
            sounding[pitch].append((a, b))
            # Give slightly early downbeats to the bar they introduce.
            i = bisect_right(grid, a + .055) - 1
            if 0 <= i < len(bars):
                phase = (a-grid[i])/widths[i]
                bars[i].append((pitch, phase, lane, index, (b-a)/widths[i], velocity))
    if not sounding:
        return tracks, 0

    proposals = defaultdict(list)
    for i, neighbors in enumerate(_neighbors(bars)):
        if len(neighbors) < 2:
            continue
        for pitch, votes in _votes(bars, neighbors):
            phase = median(v[0] for v in votes)
            lane = Counter(v[1] for v in votes).most_common(1)[0][0]
            _, _, index, length, velocity = min((v for v in votes if v[1] == lane),
                                                  key=lambda v: abs(v[0]-phase))
            start = max(0., grid[i] + phase*widths[i])
            end = min(seconds, start + length*widths[i])
            proposals[pitch].append((start, end, lane, index, velocity))

    added = defaultdict(list)
    for pitch, candidates in proposals.items():
        original = sorted(sounding[pitch])
        starts = [a for a, _ in original]
        ends = list(accumulate((b for _, b in original), max))
        last = -1.
        for a, b, lane, index, velocity in sorted(candidates):
            j = bisect_right(starts, a)
            if a < last or (j and (ends[j-1] > a or a-starts[j-1] < .09)):
                continue
            if j < len(starts):
                if starts[j]-a < .09:
                    continue
                b = min(b, starts[j])
            if b-a >= .025:
                added[lane].append(([a, b, pitch, velocity], index))
                last = max(b, a+.09)
    return ([_merge(t, added[i]) if i in added else t for i, t in enumerate(tracks)],
            sum(map(len, added.values())))
