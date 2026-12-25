"""Build full performances from rhythm-ranked vocal donors on the lead recording's bar clock."""

from collections import Counter
from bisect import bisect_left, bisect_right
from math import ceil, floor

from song_builder_passages import section_index
from recording_timing import passage_meter

from song_builder_match import _groups, coverage, musical_regions
from song_builder_rhythm import rank_donors, rank_phrases, singer_window


class NoPlayableMatch(ValueError):
    pass


def carrier_groups(target):
    groups = _groups(target["parts"])
    if not groups:
        raise NoPlayableMatch("The target has no playable pitched carriers")
    return [groups[i % len(groups)] for i in range(3)]


def mic_reference(target, mic):
    groups = carrier_groups(target)
    ids = tuple(t["id"] for t in groups[mic-1])
    shared = sum(tuple(t["id"] for t in g) == ids for g in groups[:mic-1])
    # Two singers on the same instrument can articulate different subdivisions.
    return ids, 1 / (2 ** shared)


def choose_for_lanes(target, groups, profiles, fixed_ids=None, chants=()):
    """Choose one donor per carrier group, or use the specified donor for each mic."""
    used = set()
    used_voices = {}
    selected = []
    lookup = {profile["id"]: profile for profile in profiles}
    for index, tracks in enumerate(groups):
        ids = [t["id"] for t in tracks]
        if fixed_ids and fixed_ids[index] not in lookup:
            raise ValueError(f"No eligible vocal sections for {fixed_ids[index]}")
        pool = [lookup[fixed_ids[index]]] if fixed_ids else profiles
        options = rank_donors(target, pool, limit=None, instrument_ids=ids)
        if not fixed_ids and chants:
            options.sort(key=lambda row: row["id"] not in chants)
        for row in options:
            identity = (row["artist"].strip().casefold(), row["title"].strip().casefold())
            if not fixed_ids and (identity in used or row["title"].casefold() == target["title"].casefold()):
                continue
            used.add(identity)
            profile = lookup[row["id"]]
            shared = (row["id"], *ids)
            if shared in used_voices:
                phrases = rank_phrases(target, profile, limit=None, instrument_ids=ids)
                row = next((r for r in phrases if r["voice"] not in used_voices[shared]), row)
            used_voices.setdefault(shared, set()).add(row["voice"])
            selected.append((profile, row))
            break
        else:
            raise NoPlayableMatch(f"No vocal donor stays within eight sung attacks per second on {ids} for {target['title']}.")
    return selected


def regions(song, instruments):
    """Prefer bar boundaries supported by target lyrics and returning instrumental phrases."""
    for first, end in musical_regions(song, set(instruments), preferred=8):
        if passage_meter(song, first, end):
            yield first, end


def rank_mic_donors(target, profiles, ids, pace_scale, first_bar=0, end_bar=None):
    # A recording that suits the chorus can still be unusable in the intro.
    # Audition typical, sparse and busy passages. The chosen donor is then
    # tested again in every actual region, with singer timing across seams.
    starts = sorted({n[0] for t in target["parts"] if t["id"] in ids for n in t["notes"] if n[3] > 0})
    grid = target["bars"]
    passages = []
    stop = len(grid)-1 if end_bar is None else end_bar
    for first, end in regions(target, ids):
        first, end = max(first_bar, first), min(stop, end)
        if first >= end:
            continue
        lo, hi = bisect_left(starts, grid[first]), bisect_left(starts, grid[end])
        if lo < hi:
            first = max(first, bisect_right(grid, starts[lo]) - 1)
            end = min(end, bisect_right(grid, starts[hi-1]))
            passages.append(((hi-lo)/(end-first), first, end))
    if not passages:
        return []
    passages.sort()
    samples = {passages[i][1:] for i in (len(passages)//4, len(passages)//2, 3*len(passages)//4)}
    best, totals = {}, Counter()
    for first, end in sorted(samples):
        rows = rank_donors(target, profiles, None, ids, first, end, pace_scale, placement=True)
        # Try the complete verse or chorus across the next pattern marker
        # before scoring a recording solely on its short fallback.
        extended = min(stop, first+32)
        if extended > end:
            whole = {row["id"] for row in rows if row["passageKind"] != "fragment"}
            longer = rank_donors(target, [p for p in profiles if p["id"] not in whole], None,
                                 ids, first, extended, pace_scale, placement=True)
            by_id = {r["id"]: r for r in rows}
            for row in longer:
                if row["id"] not in by_id or row["passageKind"] != "fragment":
                    by_id[row["id"]] = row
            rows = by_id.values()
        for row in rows:
            key = row["id"]
            totals[key] += row["score"]
            if key not in best or row["score"] > best[key]["score"]:
                best[key] = row
    return sorted((dict(row, score=.55*row["score"] + .45*totals[key]/len(samples))
                   for key,row in best.items()), key=lambda row: -row["score"])


def matched_lane(target, donor, profile, mic, tracks, focus=None, pace_scale=1, first_bar=0, end_bar=None):
    ids = [t["id"] for t in tracks]
    sections = section_index(donor)
    remembered = {}
    previous = None
    last_attacks = None
    phrases = {(p["section"], p["voice"]): p for p in profile["phrases"]}
    parts = []
    total = len(target["bars"]) - 1
    windows = list(regions(target, ids))
    scored_ids = ids
    forced = None
    if focus and set(focus["match"]["targetInstruments"]).intersection(ids):
        scored_ids = focus["match"]["targetInstruments"]
        if focus["first"] or focus["end"] is not None:
            lo, hi = focus["first"], focus["end"] or total
            edges = {b for pair in windows for b in pair if not lo < b < hi} | {lo, hi}
            ordered = sorted(edges)
            windows = list(zip(ordered, ordered[1:]))
            forced = (lo, hi)
    def timing(row, first, end, previous):
        phrase = phrases.get((row["section"], row["voice"]))
        if phrase is None or phrase.get("recordingMeter", "4/4") != passage_meter(target, first, end):
            return None
        return singer_window(target, phrase["attacks"], first, end, row["rate"], row["phaseBeats"], True, previous)

    grid = target["bars"]
    active = set()
    for track in tracks:
        for a,b,_,velocity in track["notes"]:
            if velocity and b > a:
                active.update(range(max(0, bisect_right(grid,a)-1), min(total,bisect_left(grid,b))))
    edges = sorted({end for _,end in windows} | {total})
    active = {i for i in active if passage_meter(target, i, i+1)}
    first = first_bar
    limit = total if end_bar is None else end_bar
    while first < limit:
        if first not in active:
            first += 1
            continue
        stop = first+1
        meter = passage_meter(target, first, first+1)
        while stop < limit and stop in active and passage_meter(target, stop, stop+1) == meter:
            stop += 1
        # A source can end between target markers. Keep the next singer on the
        # same pattern through at least four bars if the carrier continues.
        pivot = first if forced and first < forced[1] else min(stop-1, first+3)
        end = min(stop, edges[bisect_right(edges, pivot)])
        target_section = max(
            target["sections"],
            key=lambda s: min(s["endBar"], end) - max(s["startBar"], first),
            default={"label": ""},
        )
        section_type = target_section["label"].split()[0].casefold() if target_section["label"] else ""
        # The same published pattern can return under a later verse or chorus.
        family = next(
            (
                i
                for i, p in enumerate(target.get("patterns", []))
                if first in p["hits"] and set(ids).intersection(p["instruments"])
            ),
            None,
        )

        def merit(row):
            key = row["section"]
            sec = sections[key]
            pattern = (key, row["voice"], row["rate"], row["phaseBeats"])
            source_position = sec["start"] / max(0.01, donor["seconds"])
            score = row["score"]
            if section_type and sec["label"].casefold().startswith(section_type):
                score += 0.14
            if family is not None and remembered.get(family) == pattern:
                score += 0.10
            if pattern == previous:
                score += 0.065
            return (row["passageKind"] != "fragment", score - 0.055 * abs(source_position - first / total))

        best = focus["match"] if (first, end) == forced else None
        if best is not None:
            source_phrase = phrases.get((best["section"], best["voice"]))
            if source_phrase is None or (source_phrase["sungBounds"][1]/best["rate"] + best["phaseBeats"]/4 > end-first+1e-7
                    or (best["passageKind"] == "fragment" and end-first < max(4,2*best["sourceBars"]/best["rate"]))):
                best = None
        if best is None or timing(best, first, end, last_attacks) is None:
            def options(limit):
                return rank_phrases(target, profile, limit=None, instrument_ids=scored_ids,
                                    first_bar=first, end_bar=limit, previous=last_attacks,
                                    pace_scale=pace_scale, placement=True)
            best = max(options(end), key=merit, default=None)
            # A complete verse may cross an eight-bar pattern marker. Allow the
            # source to finish before falling back to a shorter loop.
            if (best is None or best["passageKind"] == "fragment") and end < stop:
                extended = min(first + 32, stop)
                if forced and first < forced[0]:
                    extended = min(extended, forced[0])
                if extended > end:
                    longer = max(options(extended), key=merit, default=None)
                    if longer and (best is None or longer["passageKind"] != "fragment"):
                        best, end = longer, extended
        if best is None:
            first = end
            continue
        # End after complete passes. The next choice can begin on the next bar
        # even when a source verse is shorter than the target pattern.
        phrase = phrases[best["section"], best["voice"]]
        period = best["sourceBars"]/best["rate"]
        release = phrase["sungBounds"][1]/best["rate"] + best["phaseBeats"]/4
        passes = max(1, 1 + floor((end-first-release+1e-7)/period))
        if (first, end) != forced:
            sung_bars = ceil(release + (passes-1)*period - 1e-7)
            end = min(end, first + max(4 if best["passageKind"] == "fragment" else 1, sung_bars))
        checked = timing(best, first, end, last_attacks)
        if checked is None or checked[0][1] is None:
            first = end
            continue
        last_attacks = checked[1]
        key = best["section"]
        previous = (key, best["voice"], best["rate"], best["phaseBeats"])
        if family is not None:
            remembered[family] = previous
        parts.append(
            dict(
                mic=mic,
                startBar=first,
                endBar=end,
                sourceSong=donor["id"],
                section=key,
                voice=best["voice"],
                instruments=ids,
                mode="gated",
                repeat=passes > 1,
                sourcePasses=passes,
                rate=best["rate"],
                offsetBeats=best["phaseBeats"],
                singerFit={k: best[k] for k in ("originalSpeed", "meterFit", "wordsPerBar", "repetition", "leadConflict")},
                reason=f"{best['originalSpeed']:.2f}× original pace · {best['wordsPerBar']:.1f} words/bar",
                glideMs=0,
                sustainMs=0,
                delay={"beats": 0, "decay": 0},
            )
        )
        first = end
    if not parts:
        raise NoPlayableMatch(f"No singable passage for mic {mic}.")
    return parts


def matched_arrangement(lead, groups, choices, sources, focus=None):
    parts = []
    carrier_ids = [tuple(track["id"] for track in tracks) for tracks in groups]
    uses = Counter(carrier_ids)
    focused_lane = None
    if focus:
        match = focus["match"]
        candidates = [
            index
            for index, ids in enumerate(carrier_ids)
            if set(ids).intersection(match["targetInstruments"])
        ]
        # Only one singer takes the exact auditioned placement. When two mics
        # share a carrier, prefer the singer already using that vocal line.
        if candidates:
            focused_lane = max(candidates, key=lambda i: choices[i][1]["voice"] == match["voice"])
    for index, (tracks, (profile, whole)) in enumerate(zip(groups, choices)):
        donor = sources[profile["id"]]
        if uses[carrier_ids[index]] > 1:
            profile = dict(profile, phrases=[p for p in profile["phrases"] if p["voice"] == whole["voice"]])
        lane_focus = focus if index == focused_lane else None
        parts.extend(matched_lane(lead, donor, profile, index + 1, tracks, focus=lane_focus))
    return arrangement_from_parts(lead, parts, sources)


def arrangement_from_parts(lead, parts, sources):
    parts.sort(key=lambda p: (p["startBar"], p["mic"]))
    donor_ids = {part["sourceSong"] for part in parts}
    title = sources[next(iter(donor_ids))]["title"] if len(donor_ids) == 1 else "Per-mic vocals"
    return dict(
        name=title + " · Matched phrases",
        song=lead["id"],
        arrangement=lead["arrangement"],
        parts=parts,
        sourceRevisions={key: song["revision"] for key, song in sources.items()},
        summary=coverage(lead, parts, sources),
        sequence="matched",
    )


def matched_draft(lead, donor, profile, match, instrument=None, first=0, end=None):
    groups = carrier_groups(lead)
    choices = choose_for_lanes(lead, groups, [profile], [donor["id"]] * 3)
    focus = dict(match=match, first=first, end=end) if instrument or first or end is not None else None
    sources = {lead["id"]: lead, donor["id"]: donor}
    draft = matched_arrangement(lead, groups, choices, sources, focus)
    return dict(draft, rhythmMatch=match)
