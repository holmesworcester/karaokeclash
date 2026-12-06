"""Project lyrical form and word timing onto a MIDI Zone cut's recording clock."""

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from statistics import median
import re
import unicodedata


def repeated_phrases(rows, bar_ms):
    """Find whole repeated lines and maximal consecutive runs on one singer's source clock."""
    keys = [tuple(re.findall(r"\w+", unicodedata.normalize("NFKC", " ".join(words)).casefold()))
            for words, _ in rows]
    starts = defaultdict(list)
    for i, line in enumerate(keys):
        if line:
            starts[line].append(i)
    linked = [b[1][0][0] - a[1][-1][1] <= 2 * bar_ms for a, b in zip(rows, rows[1:])]
    phrases = {(line,) for line, positions in starts.items() if len(positions) > 1}
    for distance in range(1, len(keys)):
        run = 0
        for i in range(len(keys) - distance):
            j = i + distance
            if not keys[i] or keys[i] != keys[j]:
                run = 0
                continue
            run += 1
            continues = (j + 1 < len(keys) and linked[i] and linked[j] and keys[i+1] == keys[j+1])
            if continues:
                continue
            length = min(run, distance)
            if length > 1:
                first = i + 1 - run
                phrases.add(tuple(keys[first:first+length]))
            run = 0

    found = []
    for phrase in phrases:
        length = len(phrase)
        hits = []
        for i in starts[phrase[0]]:
            if hits and i < hits[-1] + length:
                continue
            if tuple(keys[i:i+length]) == phrase and all(linked[i:i+length-1]):
                hits.append(i)
        if len(hits) >= 2:
            found.append((length, hits))
    return sorted(found, key=lambda p: (-p[0], p[1][0]))


def lyric_patterns(lanes, bar_ms):
    results = []
    for lane, rows in lanes.items():
        for length, hits in repeated_phrases(rows, bar_ms):
            first = hits[0]
            results.append(dict(lane=lane, lines=[" ".join(words) for words, _ in rows[first:first+length]],
                                occurrences=[dict(startMs=rows[i][1][0][0],
                                                  endMs=rows[i+length-1][1][-1][1]) for i in hits]))
    return results


def inferred_regions(rows, bar_ms, label, matches=None):
    if matches is None:
        matches = repeated_phrases(rows, bar_ms)
    repeated = {i for length, hits in matches if length > 1
                for first in hits for i in range(first, first + length)}
    refrain = {i for length,hits in matches if length == 1 and len(rows[hits[0]][0]) >= 4
               and hits[-1]-hits[0] >= 3 for i in hits}
    named = re.search(r"\b(pre[- ]chorus|chorus|bridge|verse|refrain)(?:s|es)?\b", label, re.I)
    regions = []
    for i, (_, spans) in enumerate(rows):
        start, end = spans[0][0], spans[-1][1]
        if i in repeated:
            kind = "chorus"
        elif not repeated and i in refrain and not named:
            kind = "refrain"
        else:
            kind = "verse" if repeated or refrain else "lyric section"
        if named and not repeated:
            kind = named[1].lower()
        if not regions or regions[-1]["kind"] != kind or start - regions[-1]["endMs"] > 2 * bar_ms:
            regions.append(dict(kind=kind, startMs=start, endMs=end))
        else:
            regions[-1]["endMs"] = max(regions[-1]["endMs"], end)
    return regions


def labeled_regions(regions):
    counts = Counter()
    for region in regions:
        kind = region["kind"]
        counts[kind] += 1
        label = region.get("label", kind.capitalize())
        if label.casefold() == kind.casefold():
            label += f" {counts[kind]}"
        yield dict(region, label=label)


def karaoke_data(song, cut):
    from vocal_leads import cut_voices, lead_lanes
    leads = song.get("vocalLeads", {})
    lanes = lead_lanes(leads) if leads else song.get("rows") or {}
    grid = cut["bars"]
    bar_ms = 240000/cut["bpm"] if cut.get("bpm") else 1000*median(b-a for a,b in zip(grid,grid[1:]))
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

    regions = (song.get("extraction") or {}).get("regions", song.get("lyricRegions"))
    estimated = regions is None
    if estimated:
        lead = sorted((r for r in lanes.get("lead", rows) if r[1]), key=lambda r: r[1][0][0])
        regions = inferred_regions(lead, bar_ms, song.get("label", "").split(" · ", 1)[-1])
    sections = []
    for region in labeled_regions(regions):
        a = max(0, (region["startMs"] - offset) / 1000)
        b = min(cut["seconds"], (region["endMs"] - offset) / 1000)
        if b <= a:
            continue
        first = max(0, min(len(grid) - 2, bisect_right(grid, a) - 1))
        end = min(len(grid) - 1, max(first + 1, bisect_left(grid, b)))
        sections.append(dict(label=region["label"], first=first, end=end,
                             estimated=region.get("estimated", estimated or region.get("source") == "repeated lyric lines"),
                             lyricStart=round(a * 1000), lyricEnd=round(b * 1000)))
    patterns = []
    source_patterns = song.get("lyricPatterns")
    if source_patterns is None:
        source_patterns = lyric_patterns({k:[r for r in v if r[1]] for k,v in lanes.items()}, bar_ms)
    for pattern in source_patterns:
        hits = [dict(h, startMs=h["startMs"]-offset, endMs=h["endMs"]-offset)
                for h in pattern["occurrences"] if offset <= h["startMs"] < h["endMs"] <= stop]
        if hits:
            patterns.append(dict(pattern, occurrences=hits))
    result = dict(lyricLines=lines, lyricSections=sections, lyricPatterns=patterns)
    if leads:
        result["vocalLeads"] = cut_voices(leads, cut["start"], cut["seconds"])
    return result


_SECTION = re.compile(r"\[(intro|verse|pre[- ]?chorus|chorus|bridge|instrumental|outro|refrain)(?:\s+\d+)?(?:\s*:[^\]]*)?\]", re.I)
_TIME = re.compile(r"^\[(\d+):(\d+(?:\.\d+)?)\]")


def section_sheet(text):
    """Keep edition headings out of forced alignment and attach them to their source time."""
    cleaned, markers = [], []
    pending = None
    for line in text.splitlines():
        text_line = line.strip()
        stamp = _TIME.match(text_line)
        body = text_line[stamp.end():].strip() if stamp else text_line
        heading = _SECTION.match(body)
        if heading:
            pending = heading[1].lower().replace(" ", "-").replace("prechorus", "pre-chorus")
            body = body[heading.end():].strip()
        if stamp and pending:
            markers.append((pending, round((int(stamp[1])*60 + float(stamp[2]))*1000)))
            pending = None
        if not heading:
            cleaned.append(line)
        elif stamp and body:
            cleaned.append(stamp[0] + body)
    return "\n".join(cleaned), markers


def bridge_candidates(regions, midi, bar_ms):
    """Check late contrasting verses between choruses against earlier verse instrumentation."""
    from math import sqrt
    from midi_reference import read_parts
    candidates = []
    choruses = 0
    for i, r in enumerate(regions[:-1]):
        if r["kind"] == "chorus":
            choruses += 1
        if (i and choruses >= 2 and r["kind"] == "verse" and regions[i-1]["kind"] == "chorus"
                and regions[i+1]["kind"] == "chorus" and r["endMs"]-r["startMs"] >= 2*bar_ms):
            candidates.append(i)
    if not candidates:
        return
    tracks = read_parts(midi)

    def instrumentation(r):
        a, b = r["startMs"]/1000, r["endMs"]/1000
        weights = [sum(max(0, min(b, hi)-max(a, lo)) for lo,hi,*_ in t["notes"]) for t in tracks]
        norm = sqrt(sum(w*w for w in weights))
        return [w/norm for w in weights] if norm else []

    for i in candidates:
        vector = instrumentation(regions[i])
        verses = [instrumentation(r) for r in regions[:i] if r["kind"] == "verse"]
        if vector and verses and all(v and sum(x*y for x,y in zip(vector,v)) < .8 for v in verses):
            regions[i].update(kind="bridge", source="contrasting instrumentation between returning choruses")


def recording_regions(rows, seconds, bpm, markers, midi, label=""):
    end = round(seconds*1000)
    if not rows and not markers:
        return []
    if markers:
        if any(t < 0 or t >= end or (i and t <= markers[i-1][1]) for i, (_,t) in enumerate(markers)):
            raise ValueError("Edition section headings must advance on the recording clock")
        if markers[0][1] > 0 and markers[0][0] != "intro":
            markers = [("intro",0), *markers]
        return [dict(kind=kind, startMs=t, endMs=markers[i+1][1] if i+1<len(markers) else end,
                     source="edition lyric sheet", estimated=False) for i,(kind,t) in enumerate(markers)]
    bar_ms = 240000/bpm
    regions = [dict(r, estimated=True, source="repeated lyric lines") for r in inferred_regions(rows, bar_ms, label)]
    if midi:
        bridge_candidates(regions, midi, bar_ms)
    if rows[0][1][0][0] >= bar_ms:
        regions.insert(0,dict(kind="intro",startMs=0,endMs=rows[0][1][0][0],source="first sung line",estimated=True))
    last = rows[-1][1][-1][1]
    if end-last >= bar_ms:
        regions.append(dict(kind="outro",startMs=last,endMs=end,source="last sung line",estimated=True))
    return regions

def fill_section_form(song, cut, midi=None):
    """Keep reviewed form; recover missing section labels from the exact edition's timed lyrics."""
    data = karaoke_data(song, cut)
    existing = cut.get("lyricSections") or data["lyricSections"]
    if any(not s["label"].casefold().startswith("lyric section") for s in existing):
        data["lyricSections"] = existing
        return data
    from vocal_leads import cut_voices, lead_lanes
    leads = song.get("vocalLeads", {})
    lanes = lead_lanes(leads) if leads else song.get("rows") or {}
    sung = sorted((r for r in lanes.get("lead", []) if r[1]), key=lambda r:r[1][0][0])
    if not sung:
        return data
    seconds = max(cut["start"]+cut["seconds"], song.get("end") or 0, sung[-1][1][-1][1]/1000)
    # MIDI here is cut-relative. It can support an instrumentation comparison on the source
    # timeline only when this cut starts at zero and contains all of its sung words.
    source_midi = midi if cut["start"] == 0 and sung[-1][1][-1][1] <= cut["seconds"]*1000 else None
    passage = song.get("part")
    regions = recording_regions(sung, seconds, cut["bpm"], [], source_midi, passage or "")
    if not passage and song.get("loopRole") == "main":
        passage = next((c.get("label") for c in song.get("cuts", [])
                        if c["id"] == "main" and c.get("rows",{}).get("lead") == sung), None)
    for region in regions:
        if region["kind"] == "lyric section" and passage:
            region.update(label=passage,source="edition passage label")
    projected = karaoke_data(dict(song, lyricRegions=regions),cut)
    data["lyricSections"] = projected["lyricSections"]
    return data
