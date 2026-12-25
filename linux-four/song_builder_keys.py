"""Prepare musical keys on the built recording's millisecond clock."""
from bisect import bisect_right
import re


def source_keys(observation, fallback, start, seconds):
    offset = round(start * 1000)
    duration = round(seconds * 1000)
    fallback = fallback or "Unknown"
    global_key = observation.get("key") or "Unknown"
    def span(a, b, key, confidence=None):
        detected = key != "Unknown"
        row = dict(startMs=a, endMs=b, key=key if detected else fallback,
                   source="detected" if detected else ("provided" if fallback != "Unknown" else "unknown"))
        if detected and confidence is not None:
            row["confidence"] = confidence
        return row
    result = []
    cursor = 0
    for section in observation.get("sections", []):
        a = max(cursor, section["startMs"] - offset)
        b = min(duration, section["endMs"] - offset)
        if b <= a:
            continue
        if cursor < a:
            result.append(span(cursor, a, global_key, observation.get("confidence")))
        result.append(span(a, b, section["key"], section.get("confidence")))
        cursor = b
    if cursor < duration:
        result.append(span(cursor, duration, global_key, observation.get("confidence")))
    return result


def valid_key(key):
    return isinstance(key, str) and re.fullmatch(r"Unknown|[A-G][b#♭♯]? (major|minor|Dorian|Mixolydian)", key)


def built_keys(lead, changes, events=None):
    duration = round(lead["seconds"] * 1000)
    base = lead.get("detectedKeys") or source_keys({}, None, 0, lead["seconds"])
    baseline = overlay_keys(base, changes, duration)
    if events is None or events == []:
        return baseline
    if not isinstance(events, list) or len(events) > len(lead["bars"]) - 1:
        raise ValueError("Invalid number of bar key changes")
    # Confidence can vary without a modulation. Only a musical change ends a bar event.
    boundaries = [b["startMs"] for a,b in zip(baseline, baseline[1:]) if a["key"] != b["key"]]
    boundaries.append(duration)
    spans = []
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("Invalid bar key change")
        bar = event.get("bar")
        if type(bar) is not int or not 0 <= bar < len(lead["bars"]) - 1 or not valid_key(event.get("key")):
            raise ValueError("Choose a recording bar and a valid key")
        start = max(0, round(lead["bars"][bar] * 1000))
        if start >= duration or lead["bars"][bar+1] <= 0 or (spans and start <= spans[-1]["startMs"]):
            raise ValueError("Bar key changes must be ordered and inside the recording")
        if spans:
            spans[-1]["endMs"] = min(spans[-1]["endMs"],start)
        end = boundaries[bisect_right(boundaries,start)]
        spans.append(dict(startMs=start, endMs=end, key=event["key"]))
    return overlay_keys(baseline, spans, duration)


def overlay_keys(base, changes, duration):
    if not isinstance(changes, list) or len(changes) > 4096:
        raise ValueError("Invalid number of key corrections")
    last_end = 0
    for row in changes:
        if not isinstance(row, dict):
            raise ValueError("Invalid key correction")
        a, b, key = (row.get(field) for field in ("startMs", "endMs", "key"))
        if type(a) is not int or type(b) is not int or not last_end <= a < b <= duration:
            raise ValueError("Key corrections must be ordered, non-overlapping and inside the recording")
        if not valid_key(key):
            raise ValueError("Choose a valid musical key")
        last_end = b
    result = []
    edges = sorted({0, duration, *(r[field] for r in [*base, *changes] for field in ("startMs", "endMs"))})
    starts = [r["startMs"] for r in base]
    edited = [r["startMs"] for r in changes]
    for a,b in zip(edges, edges[1:]):
        i = bisect_right(edited, a)-1
        if i >= 0 and a < changes[i]["endMs"]:
            value = dict(key=changes[i]["key"], source="edited")
        else:
            row = base[bisect_right(starts,a)-1]
            value = {field: row[field] for field in ("key","source","confidence") if field in row}
        if result and all(result[-1].get(f) == value.get(f) for f in ("key","source","confidence")):
            result[-1]["endMs"] = b
        else:
            result.append(dict(startMs=a, endMs=b, **value))
    return result
