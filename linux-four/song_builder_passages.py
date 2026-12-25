"""Select sung source passages, keeping authored sections intact for editing."""
from collections import Counter
from math import ceil, floor
import re

from song_builder_audio import bar_phase
from recording_timing import phase_at


def origin(section):
    return section.get("originPhase", section["startBar"])


def cycle(section):
    return section.get("cycleBars", max(1, section["endBar"] - section["startBar"]))


def match_sections(song):
    if "matchSections" in song:
        return song["matchSections"]
    grid = song["bars"]
    by_line = {(w["text"], w["start"]): w["line"] for w in song.get("leadWords", ()) if "line" in w}
    # Some automatic transcripts assign each individual word its own line.
    # Only use those line breaks when at least one line contains a phrase.
    if not any(count > 1 for count in Counter(by_line.values()).values()):
        by_line.clear()
    sections = sorted(song["sections"], key=lambda s: s["start"])
    # Generated excerpts and verse/chorus pairs must keep each singer's
    # own words, just like an unedited section on the same recording.
    by_voice = {}
    for section in sections:
        for voice, sheet in section.get("wordsByVoice", {}).items():
            by_voice.setdefault(voice, set()).update(map(tuple, sheet))
    by_voice = {voice: sorted(sheet, key=lambda w: w[1]) for voice, sheet in by_voice.items()}
    results = []
    previous = None
    for section in sections:
        words = sorted((w for w in section["words"] if w[0].strip() and w[2] > w[1]), key=lambda w: w[1])
        kind = section["label"].casefold().split()
        kind = kind[0] if kind else ""
        named = kind in ("verse", "chorus", "refrain", "hook")
        if kind in ("intro", "outro", "bridge", "instrumental", "break", "pre-chorus"):
            previous = None
            continue
        if not section.get("text", "").strip() or not words:
            previous = None
            continue
        def phase(t):
            return phase_at(song["timing"], t) if song.get("timing") else bar_phase(grid, t)

        def passage(group, tag, label):
            first = phase(group[0][1])
            last = phase(max(w[2] for w in group))
            # Remove dead lead-in while retaining an expressive subdivision.
            count = 4
            if song.get("timing"):
                starts = song["timing"]["starts"]
                index = min(max(0, floor(first)), len(starts)-2)
                count = starts[index+1]-starts[index]
            beat = floor(first * count + 1e-8) / count
            anchor = floor(first) if first - floor(first) <= 1/count + 1e-8 else beat
            period = max(1, ceil(last - anchor - 1e-8))
            if tag == "fragment" and last - anchor <= 2/count:
                period = 1/count if last - anchor <= 1/count else 2/count
            if (tag == "full" and anchor == section["startBar"] and period == cycle(section)
                    and first - phase(section["start"]) <= .25 + 1e-8):
                return section
            a, b = group[0][1], max(w[2] for w in group)
            excerpt = dict(id=f"match-{tag}-{section['id']}-{a:.6f}-{b:.6f}", label=label, passageKind=tag,
                        start=a, end=b, startBar=max(0, floor(first)), endBar=min(len(grid)-1, ceil(last)),
                        originPhase=anchor, cycleBars=period, words=group, text=" ".join(w[0] for w in group))
            if by_voice:
                excerpt["wordsByVoice"] = {
                    voice: [[word, max(a, start), min(end, b)] for word, start, end in sheet
                            if start < b and end > a]
                    for voice, sheet in by_voice.items()
                }
            return excerpt

        # A bar of instrumental silence splits a vocal passage. Never loop the
        # intro, breakdown or outro simply because a provider put it in one label.
        runs = []
        for word in words:
            if not runs or phase(word[1]) - phase(runs[-1][-1][2]) > 1:
                runs.append([])
            runs[-1].append(word)
        span = phase(words[-1][2]) - phase(words[0][1])
        full = named and len(runs) == 1 and span <= 32
        if full:
            results.append(passage(words, "full", section["label"]))
            if previous and previous[0] == "verse" and kind in ("chorus", "refrain", "hook"):
                earlier = previous[1]
                gap = phase(words[0][1]) - phase(earlier[-1][2])
                if -.125 <= gap <= 1 and phase(words[-1][2]) - phase(earlier[0][1]) <= 32:
                    combined = sorted({tuple(w) for w in earlier + words}, key=lambda w: (w[1], w[2], w[0]))
                    results.append(passage([list(w) for w in combined], "pair", previous[2] + " + " + section["label"]))
        previous = (kind, words, section["label"]) if full else None
        if full and span <= 2:
            continue
        candidates = []
        for run in runs:
            lines = []
            for word in run:
                line_id = by_line.get((word[0], word[1]))
                if (not lines or (line_id is not None and line_id != prior)
                        or (line_id is None and (phase(word[1])-phase(lines[-1][0][1]) >= 2
                                                 or (len(lines[-1]) >= 2 and phase(word[1])-phase(lines[-1][-1][2]) > .75)))):
                    lines.append([])
                lines[-1].append(word)
                prior = line_id
            for line in lines:
                if len(line) >= 2 and phase(line[-1][2]) - phase(line[0][1]) <= 4:
                    candidates.append(line)
        # Give a long verse a few distinct, recognizable fallbacks. This also
        # bounds the number of comparisons per recording in library searches.
        def lyrics(line):
            return tuple(re.sub(r"[^\w]", "", w[0].casefold()) for w in line)
        counts = Counter(lyrics(line) for line in candidates)
        seen = set()
        for line in sorted(candidates, key=lambda line: -counts[lyrics(line)]):
            key = lyrics(line)
            if key in seen or (full and line == words):
                continue
            seen.add(key)
            results.append(passage(line, "fragment", section["label"] + " · " + " ".join(w[0] for w in line[:5])))
            if len(seen) == 3:
                break
    return results


def section_index(song):
    # Manual and previously saved arrangements continue to address the authored IDs.
    return {s["id"]: s for s in (*song["sections"], *match_sections(song))}
