"""Independent words and sung MIDI on the recording clock (milliseconds)."""

from bisect import bisect_left
from collections import defaultdict

from backing_harmonies import partition_rows, shared_words, split_notes
from transcript_audit import tokens


# The darker shade is the unsung text. The lighter one fills it on the word clock.
PALETTE = (
    ("Cyan", 0x53B8CD, 0xBCF7FF),
    ("Amber", 0xDBA34B, 0xFFE8AD),
    ("Lilac", 0xBA94D7, 0xF0D6FF),
    ("Mint", 0x68BA92, 0xC1FFDB),
    ("Rose", 0xD494AE, 0xFFDAE7),
)


def colour(index):
    if index < len(PALETTE):
        return PALETTE[index]
    import colorsys

    hue = (index * 0.61803398875) % 1

    def shade(saturation, value):
        r, g, b = colorsys.hsv_to_rgb(hue, saturation, value)
        return (round(r * 255) << 16) | (round(g * 255) << 8) | round(b * 255)

    ready, swept = shade(0.35, 0.83), shade(0.17, 1)
    return f"#{ready:06X}", ready, swept


def stem_levels(path):
    """Mean-square vocal energy in 20 ms windows on the sample-zero clock."""
    import subprocess
    import numpy as np

    pcm = subprocess.check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-threads",
            "1",
            "-i",
            path,
            "-ac",
            "1",
            "-ar",
            "8000",
            "-f",
            "f32le",
            "-",
        ]
    )
    x = np.frombuffer(pcm, "<f4")
    if len(x) % 160:
        x = np.pad(x, (0, 160 - len(x) % 160))
    return np.mean(x.reshape(-1, 160) ** 2, axis=1)


def solo_words(rows, lead_power, backing_power, notes):
    """Transfer a written word when the second pitched stem dominates it throughout."""
    import numpy as np

    owned = set()
    ordered = sorted((a, b) for a, b, *_ in notes)
    ends = np.maximum.accumulate([b for a, b in ordered])
    for i, (words, spans) in enumerate(rows):
        for j, (a, b) in enumerate(spans):
            n = bisect_left(ends, a + 1)
            if n == len(ends) or ordered[n][0] >= b:
                continue
            lo, hi = max(0, a // 20), min((b + 19) // 20, len(lead_power), len(backing_power))
            front, back = lead_power[lo:hi], backing_power[lo:hi]
            active = back > 10 ** (-45 / 10)
            if (
                active.sum() >= 2
                and np.mean((back[active] > 16 * front[active]) & (front[active] < 1e-4)) >= 0.8
            ):
                owned.add((i, j))
    return owned


def matching_words(rows, observations):
    """Map each independently heard token to at most one nearby written word."""
    by_text = defaultdict(list)
    for ri, (labels, spans) in enumerate(rows):
        for wi, (label, (a, b)) in enumerate(zip(labels, spans)):
            for token in tokens(label):
                by_text[token].append((a, b, ri, wi))
    matches = set()
    for labels, spans in observations:
        for label, (lo, hi) in zip(labels, spans):
            for token in tokens(label):
                near = [
                    (abs(a - lo), ri, wi)
                    for a, b, ri, wi in by_text[token]
                    if abs(a - lo) <= 450 and a < hi + 90 and lo < b + 90 and (ri, wi) not in matches
                ]
                if near:
                    _, ri, wi = min(near)
                    matches.add((ri, wi))
    return matches


def select_words(rows, matches, keep=True):
    result = []
    for ri, (words, spans) in enumerate(rows):
        current = None
        for wi, (word, span) in enumerate(zip(words, spans)):
            if ((ri, wi) in matches) != keep:
                current = None
                continue
            if current is None:
                current = [[], []]
                result.append(current)
            current[0].append(word)
            current[1].append(span)
    return result


def independently_heard(sheet, backing, lead, combined, doubled, notes):
    """Keep residual words with a second text observation and voiced evidence."""
    _, residual = partition_rows(backing, doubled)
    supported = matching_words(residual, sheet) | matching_words(residual, combined)
    on_lead = matching_words(residual, lead)
    pitched = sorted((a, b) for a, b, *_ in notes)
    ends, last = [], 0
    for _, b in pitched:
        last = max(last, b)
        ends.append(last)
    for i, j in list(supported):
        a, b = residual[i][1][j]
        k = bisect_left(ends, a - 100)
        if k == len(pitched) or pitched[k][0] > b + 100:
            supported.discard((i, j))
    return select_words(residual, supported - on_lead)


def lyric_intervals(rows):
    intervals = []
    for _, spans in rows:
        for start, end in spans:
            intervals.append([start, end])
    merged = []
    for a, b in sorted(intervals):
        if merged and a <= merged[-1][1] + 120:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged


def make_leads(primary, primary_rows, parts, *, known_duet=False):
    """parts is ordered by stable singer ID; each value contains rows and performed notes."""
    if primary not in parts:
        return {}
    leads = {}
    for ident in [primary, *(k for k in parts if k != primary)]:
        item = parts[ident]
        rows = primary_rows if ident == primary else item["rows"]
        notes = item["notes"]
        if ident != primary:
            shared = shared_words(primary_rows, rows)
            _, rows = partition_rows(rows, shared)
            _, notes = split_notes(notes, shared)
        if (rows and notes) or known_duet:
            leads[ident] = dict(rows=rows, notes=notes)
    return leads if primary in leads and len(leads) >= 2 else {}


def extraction_leads(ext, folder, main_rows):
    from midi_reference import read_parts

    primary = ext.get("lyricPart")
    parts = {}
    candidates = {
        k: v
        for k, v in ext["parts"].items()
        if v.get("role") in ("lead-vocal", "backing-vocal", "backing-vocal-loop")
        and v.get("midi")
        and (v.get("rows") or k == primary)
    }
    if len(candidates) < 2:
        return {}
    for ident, part in candidates.items():
        if not (folder / part["midi"]).is_file():
            continue
        rows = part.get("rows", main_rows if ident == primary else [])
        if rows:
            notes = sorted(
                [round(a * 1000), round(b * 1000), k, v]
                for track in read_parts(folder / part["midi"])
                if track["channel"] != 9
                for a, b, k, v in track["notes"]
                if round(b * 1000) > round(a * 1000)
            )
            parts[ident] = dict(rows=rows, notes=notes)
    return make_leads(primary, parts.get(primary, {}).get("rows", main_rows), parts)


def lead_lanes(leads):
    return {
        "lead" if i == 0 else "part:" + ident: part["rows"] for i, (ident, part) in enumerate(leads.items())
    }


def apply_leads(song, leads):
    if leads:
        song["vocalLeads"] = leads
        song["rows"] = {**song.get("rows", {}), **lead_lanes(leads)}


def project_leads(leads, grid, bars, gate):
    from import_job import projection_cycles, warped_rows
    from backing_harmonies import project_lines

    projected = {}
    for ident, part in leads.items():
        notes = [[a, b, [k, v]] for a, b, k, v in part["notes"]]
        out = project_lines(notes, projection_cycles(grid, bars, gate))
        projected[ident] = dict(
            rows=warped_rows(part["rows"], grid, bars, gate),
            notes=[[a, b, *kv] for a, b, kv in out if a < b],
        )
    return projected


def cut_voices(leads, start, seconds):
    """Export singer-specific notes and words in seconds relative to a builder cut."""
    result = []
    lo, hi = round(start * 1000), round((start + seconds) * 1000)
    for i, (ident, part) in enumerate(leads.items()):
        words = [
            [w, (max(a, lo) - lo) / 1000, (min(b, hi) - lo) / 1000]
            for labels, times in part["rows"]
            for w, (a, b) in zip(labels, times)
            if a < hi and lo < b
        ]
        notes = [
            [(max(a, lo) - lo) / 1000, (min(b, hi) - lo) / 1000, k, v]
            for a, b, k, v in part["notes"]
            if a < hi and lo < b
        ]
        result.append(dict(id="part:" + ident, label=colour(i)[0], notes=notes, words=words))
    return result
