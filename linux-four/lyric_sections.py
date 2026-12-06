"""Project lyrical form and word timing onto a MIDI Zone cut's recording clock."""

from bisect import bisect_left, bisect_right
from collections import Counter
import re


def inferred_regions(rows, bar_ms, label):
    keys = [tuple(re.findall(r"\w+", " ".join(words).casefold())) for words, _ in rows]
    pairs = Counter(zip(keys, keys[1:]))
    repeated = set()
    for i, pair in enumerate(zip(keys, keys[1:])):
        if pairs[pair] > 1 and all(pair):
            repeated.update((i, i + 1))
    named = re.search(r"\b(pre[- ]chorus|chorus|bridge|verse|refrain)\b", label, re.I)
    regions = []
    for i, (_, spans) in enumerate(rows):
        start, end = spans[0][0], spans[-1][1]
        kind = "chorus" if i in repeated else "verse" if repeated else "lyric section"
        if named and not repeated:
            kind = named[1].lower()
        if not regions or regions[-1]["kind"] != kind or start - regions[-1]["endMs"] > 2 * bar_ms:
            regions.append(dict(kind=kind, startMs=start, endMs=end))
        else:
            regions[-1]["endMs"] = max(regions[-1]["endMs"], end)
    return regions


def karaoke_data(song, cut):
    lanes = song.get("rows") or {}
    rows = sorted((row for lane in lanes.values() for row in lane if row[1]),
                  key=lambda row: row[1][0][0])
    offset = round(cut["start"] * 1000)
    stop = offset + round(cut["seconds"] * 1000)
    lines = []
    for words, spans in rows:
        line = [[word, max(a, offset) - offset, min(b, stop) - offset]
                for word, (a, b) in zip(words, spans) if max(a, offset) < min(b, stop)]
        if line:
            lines.append(line)

    regions = (song.get("extraction") or {}).get("regions") or song.get("lyricRegions") or []
    estimated = not regions
    if estimated:
        lead = sorted((r for r in lanes.get("lead", rows) if r[1]), key=lambda r: r[1][0][0])
        regions = inferred_regions(lead, 240000 / cut["bpm"], song.get("label", "").split(" · ", 1)[-1])
    counts = Counter()
    sections = []
    grid = cut["bars"]
    for region in regions:
        kind = region["kind"]
        counts[kind] += 1
        a = max(0, (region["startMs"] - offset) / 1000)
        b = min(cut["seconds"], (region["endMs"] - offset) / 1000)
        if b <= a:
            continue
        first = max(0, min(len(grid) - 2, bisect_right(grid, a) - 1))
        end = min(len(grid) - 1, max(first + 1, bisect_left(grid, b)))
        label = region.get("label", kind.capitalize())
        if label.casefold() == kind.casefold():
            label += f" {counts[kind]}"
        sections.append(dict(label=label, first=first, end=end, estimated=estimated,
                             lyricStart=round(a * 1000), lyricEnd=round(b * 1000)))
    return dict(lyricLines=lines, lyricSections=sections)
