"""Build full performances from rhythm-ranked vocal donors on the lead recording's bar clock."""

from collections import Counter
from bisect import bisect_left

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
    yield from musical_regions(song, set(instruments), preferred=8)


def rank_mic_donors(target, profiles, ids, pace_scale):
    # A recording that suits the chorus can still be unusable in the intro.
    # Audition typical, sparse and busy passages. The chosen donor is then
    # tested again in every actual region, with singer timing across seams.
    starts = sorted({n[0] for t in target["parts"] if t["id"] in ids for n in t["notes"] if n[3] > 0})
    grid = target["bars"]
    passages = []
    for first, end in regions(target, ids):
        n = bisect_left(starts, grid[end]) - bisect_left(starts, grid[first])
        if n:
            passages.append((n/(end-first), first, end))
    if not passages:
        return []
    passages.sort()
    samples = {passages[i][1:] for i in (len(passages)//4, len(passages)//2, 3*len(passages)//4)}
    best, totals = {}, Counter()
    for first, end in sorted(samples):
        for row in rank_donors(target, profiles, None, ids, first, end, pace_scale):
            key = row["id"]
            totals[key] += row["score"]
            if key not in best or row["score"] > best[key]["score"]:
                best[key] = row
    return sorted((dict(row, score=.55*row["score"] + .45*totals[key]/len(samples))
                   for key,row in best.items()), key=lambda row: -row["score"])


def matched_lane(target, donor, profile, mic, tracks, focus=None, pace_scale=1):
    ids = [t["id"] for t in tracks]
    sections = {s["id"]: s for s in donor["sections"]}
    remembered = {}
    previous = None
    last_attacks = None
    attacks = {(p["section"], p["voice"]): p["attacks"] for p in profile["phrases"]}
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
        pattern = attacks.get((row["section"], row["voice"]))
        if pattern is None:
            return None
        return singer_window(target, pattern, first, end, row["rate"], row["phaseBeats"], True, previous)

    for first, end in windows:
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
            return score - 0.055 * abs(source_position - first / total)

        best = focus["match"] if (first, end) == forced else None
        if best is None or timing(best, first, end, last_attacks) is None:
            options = rank_phrases(target, profile, limit=None, instrument_ids=scored_ids,
                                   first_bar=first, end_bar=end, previous=last_attacks, pace_scale=pace_scale)
            best = max(options, key=merit, default=None)
        if best is None:
            continue
        checked = timing(best, first, end, last_attacks)
        if checked is None or checked[0][1] is None:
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
                repeat=True,
                rate=best["rate"],
                offsetBeats=best["phaseBeats"],
                singerFit={k: best[k] for k in ("originalSpeed", "meterFit", "wordsPerBar", "repetition", "leadConflict")},
                reason=f"{best['originalSpeed']:.2f}× original pace · {best['wordsPerBar']:.1f} words/bar",
                glideMs=0,
                sustainMs=0,
                delay={"beats": 0, "decay": 0},
            )
        )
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
