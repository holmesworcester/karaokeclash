"""Build full performances from rhythm-ranked vocal donors on the lead recording's bar clock."""

from collections import Counter

from song_builder_match import _groups, coverage
from song_builder_rhythm import rank_donors, rank_phrases, speed_window


def carrier_groups(target):
    groups = _groups(target["parts"])
    if not groups:
        raise ValueError("The target has no playable pitched carriers")
    return [groups[i % len(groups)] for i in range(3)]


def choose_for_lanes(target, groups, profiles, fixed_ids=None):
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
            raise ValueError(f"No vocal donor stays within eight sung attacks per second on {ids} for {target['title']}.")
    return selected


def regions(song, instruments):
    """Prefer bar boundaries supported by target lyrics and returning instrumental phrases."""
    total = len(song["bars"]) - 1
    lyric_edges = {s[b] for s in song["sections"] for b in ("startBar", "endBar")}
    returns = Counter()
    for pattern in song.get("patterns", []):
        if not set(instruments).intersection(pattern["instruments"]) or len(pattern["hits"]) < 2:
            continue
        for start in pattern["hits"]:
            returns[start] += 1
            returns[start + pattern["length"]] += 1
    start = 0
    while start < total:
        if total - start <= 18:
            end = total
        else:
            candidates = range(start + 7, min(start + 19, total - 3))
            end = max(
                candidates,
                key=lambda bar: (
                    4 * (bar in lyric_edges) + min(3, returns[bar]) - 0.4 * abs(bar - start - 12),
                    -bar,
                ),
            )
        yield start, end
        start = end


def matched_lane(target, donor, profile, default, mic, tracks, focus=None):
    ids = [t["id"] for t in tracks]
    sections = {s["id"]: s for s in donor["sections"]}
    count = Counter()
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
        return speed_window(target, pattern, first, end, row["rate"], row["phaseBeats"], True, previous)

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
            source_position = sec["start"] / max(0.01, donor["seconds"])
            score = row["score"]
            if section_type and sec["label"].casefold().startswith(section_type):
                score += 0.065
            if family is not None and remembered.get(family) == key:
                score += 0.055
            if key == previous:
                score -= 0.085
            return score - 0.016 * count[key] - 0.055 * abs(source_position - first / total)

        best = focus["match"] if (first, end) == forced else None
        if best is None or timing(best, first, end, last_attacks) is None:
            options = rank_phrases(target, profile, limit=None, instrument_ids=scored_ids,
                                   first_bar=first, end_bar=end, previous=last_attacks)
            best = max(options, key=merit, default=default)
        checked = timing(best, first, end, last_attacks)
        if checked is None:
            # A carrier may be silent here, or the previous syllable may reach
            # the boundary. Keep the preceding arrangement and choose a playable
            # new section, allowing a short rest before its first word.
            choices = [dict(section=p["section"], voice=p["voice"], score=0.) for p in profile["phrases"]]
            for choice in sorted(choices, key=merit, reverse=True):
                for rate in dict.fromkeys([default["rate"], .5, 1, 2]):
                    for offset in (default["phaseBeats"], 0., .25, .5, 1., 2., 4.):
                        candidate = dict(choice, rate=rate, phaseBeats=offset)
                        check = timing(candidate, first, end, last_attacks)
                        if check is not None and check[0][1] is not None:
                            best, checked = candidate, check
                            break
                    if checked is not None:
                        break
                if checked is not None:
                    break
        if checked is None:
            raise ValueError("No playable arrangement stays within eight sung attacks per second.")
        last_attacks = checked[1]
        key = best["section"]
        previous = key
        if family is not None:
            remembered[family] = key
        count[key] += 1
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
                glideMs=0,
                sustainMs=0,
                delay={"beats": 0, "decay": 0},
            )
        )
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
        parts.extend(matched_lane(lead, donor, profile, whole, index + 1, tracks, focus=lane_focus))
    parts.sort(key=lambda p: (p["startBar"], p["mic"]))
    donor_ids = {part["sourceSong"] for part in parts}
    title = sources[next(iter(donor_ids))]["title"] if len(donor_ids) == 1 else "Three vocal donors"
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
