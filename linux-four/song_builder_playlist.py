"""Read finished recordings directly from the extraction queue without publishing or modifying jobs."""
from collections import defaultdict
from functools import lru_cache
import json
import math
import re
import unicodedata
from pathlib import Path

from song_builder_keys import source_keys
from lyric_sections import karaoke_data
from midi_reference import read_parts
from song_builder_audio import lead_words, sections_from_cut

PREFIX = "playlist-"


def read(path):
    return json.loads(path.read_bytes())


def phrase_rows(rows, bpm):
    """An ASR token per row carries timing, but no authored lyric-line boundaries."""
    if len(rows) < 4 or not all(len(words) == len(spans) == 1 for words, spans in rows):
        return rows
    result = []
    bar_ms = 240000 / max(1, bpm)
    for words, spans in rows:
        start, end = spans[0]
        if result:
            line, times = result[-1]
            elapsed = start - times[0][0]
            if (len(line) < 8 and start-times[-1][1] < 650 and not line[-1].endswith((".", "!", "?"))
                    and (elapsed < bar_ms * 1.8 or len(line) < 3) and times[-1][1]-times[-1][0] < bar_ms):
                line.append(words[0]); times.append([start,end])
                continue
        result.append(([words[0]],[[start,end]]))
    return result


def whisper_regions(rows, bpm):
    """Find returning passages on the word clock before guessing display lines."""
    if not all(len(words) == len(spans) == 1 for words, spans in rows):
        return []
    bar_ms = 240000 / max(1, bpm)
    width = 8
    tokens = [re.sub(r"[^\w]", "", unicodedata.normalize("NFKC", words[0]).casefold())
              for words, _ in rows]
    times = [spans[0] for _, spans in rows]
    windows = defaultdict(list)
    for i in range(len(rows) - width + 1):
        key = tuple(tokens[i:i+width])
        # Skip low-information chants and windows crossing instrumental breaks.
        if all(key) and len(set(key)) >= 3 and all(
            times[j][0] - times[j-1][1] <= 2 * bar_ms for j in range(i+1, i+width)
        ):
            windows[key].append(i)

    starts = []
    for hits in windows.values():
        for i in hits:
            if hits[0] + width <= i or i + width <= hits[-1]:
                starts.append(i)
    runs = []
    for i in sorted(starts):
        if runs and i < runs[-1][1]:
            runs[-1][1] = i + width
        else:
            runs.append([i, i + width])
    if not runs:
        return []

    regions = []
    def append(kind, first, stop):
        if first < stop:
            regions.append(dict(kind=kind, startMs=times[first][0], endMs=times[stop-1][1],
                                estimated=True))

    def verse(first, stop):
        for j in range(first+1, stop):
            if times[j][0] - times[j-1][1] > 2 * bar_ms:
                append("verse", first, j)
                first = j
        append("verse", first, stop)

    cursor = 0
    for first, stop in runs:
        verse(cursor, first)
        append("chorus", first, stop)
        cursor = stop
    verse(cursor, len(rows))
    return regions


def midi_lane(identifier, label, tracks):
    # Keep the saved carrier ID and its original sorted notes. Compound source
    # files can change patch while an earlier note is still sounding.
    tracks = [track for track in tracks if track["notes"]]
    patches = {(t["channel"], t["bank"], t["program"]) for t in tracks}
    if len(patches) == 1:
        channel, bank, program = patches.pop()
        return dict(id=identifier, label=label, channel=channel, bank=bank, program=program,
                    notes=sorted(n for t in tracks for n in t["notes"]))
    assigned = sorted((n, (t["channel"], t["bank"], t["program"])) for t in tracks for n in t["notes"])
    indices = {}
    for index, (_, patch) in enumerate(assigned):
        indices.setdefault(patch, []).append(index)
    return dict(id=identifier, label=label, notes=[n for n,_ in assigned],
                presets=[dict(channel=ch, bank=bank, program=pg, indices=ix)
                         for (ch,bank,pg),ix in indices.items()])


class FinishedRecordings:
    def __init__(self, root, zone):
        self.root = Path(root)
        self.zone = Path(zone)
        self.metadata = lru_cache(maxsize=1024)(self._metadata)
        self.list_identity = lru_cache(maxsize=1024)(self._list_identity)
        self.sections = lru_cache(maxsize=128)(self._sections)

    def folder(self, song):
        name = song.removeprefix(PREFIX)
        if not song.startswith(PREFIX) or not name or name in (".", "..") or Path(name).name != name:
            raise KeyError("Unknown playlist recording")
        return self.root / name

    def stamp(self, song):
        folder = self.folder(song)
        # The batch and lyric recovery workers publish their completion/analysis files atomically.
        return max((folder / f).stat().st_mtime_ns for f in ("complete.json", "analysis.json"))

    @staticmethod
    def _infer_word_form(data):
        return ("whisper" in str(data.get("lyricTiming", {}).get("method", "")).lower()
                and not (data.get("lyricRegions") or data.get("extraction", {}).get("regions")))

    def _metadata(self, song, stamp):
        analysis = read(self.folder(song) / "analysis.json")
        return dict(id=song, title=analysis["title"], artist=analysis.get("artist", ""),
                    revision=(f"{stamp}-word-form-v1" if self._infer_word_form(analysis) else str(stamp)), playlist=True)

    @staticmethod
    def _list_identity(path, stamp):
        source = read(path)
        return source.get("track"), "chants" in source.get("manifest", {}).get("lists", [])

    def catalog(self):
        chant_list = self.zone.parent / "chord-progressions" / "chants.md"
        try:
            chants = {line[2:].strip() for line in chant_list.read_text().splitlines() if line.startswith("- ")}
        except FileNotFoundError:
            chants = None
        rows = []
        for marker in self.root.glob("*/complete.json"):
            song = PREFIX + marker.parent.name
            try:
                entry = self.metadata(song, self.stamp(song))
                source = marker.with_name("source.json")
                track, tagged = self.list_identity(source, source.stat().st_mtime_ns) if source.is_file() else (None, False)
                rows.append(dict(entry, chant=track in chants if chants is not None and track else tagged))
            except (FileNotFoundError, KeyError, ValueError):
                continue
        return rows

    def _sections(self, song, stamp):
        folder = self.folder(song)
        data = read(folder / "analysis.json")
        seconds = float(read(folder / "source.json")["seconds"])
        grid = list(data["downbeats"])
        if len(grid) < 2 or not all(math.isfinite(t) for t in grid) or any(a >= b for a, b in zip(grid, grid[1:])):
            raise ValueError("Recording needs a usable bar grid before it can be arranged")
        # Preserve its detected downbeats. Extend only the partial bars at either end.
        step = grid[1] - grid[0]
        leading = max(0, math.ceil(grid[0] / step))
        grid = [grid[0]-i*step for i in range(leading, 0, -1)] + grid
        tail_step = grid[-1] - grid[-2]
        trailing = max(0, math.ceil((seconds-grid[-1])/tail_step))
        grid.extend([grid[-1]+i*tail_step for i in range(1, trailing+1)])
        cut = dict(start=0, seconds=seconds, bars=grid, bpm=data["bpm"])
        words = data["rows"]
        aligned = {"rows": words if isinstance(words, dict) else {"lead": words}, "lyricPatterns": []}
        regions = data.get("lyricRegions") or data.get("extraction", {}).get("regions")
        if self._infer_word_form(data):
            lane = data.get("extraction", {}).get("lyricPart")
            lead = aligned["rows"].get(lane, aligned["rows"].get("lead", []))
            regions = whisper_regions(lead, data["bpm"])
        if "whisper" in str(data.get("lyricTiming", {}).get("method","")).lower():
            aligned["rows"] = {name: phrase_rows(rows, data["bpm"]) for name, rows in aligned["rows"].items()}
        if regions:
            aligned["lyricRegions"] = regions
        cut.update(karaoke_data(aligned, cut))
        # Preserve the actual lead lane when a multivoice edition has one.
        lanes = aligned["rows"]
        lead = lanes.get(data.get("extraction", {}).get("lyricPart"), lanes.get("lead"))
        lead_lines = cut["lyricLines"] if lead is None else [
            [[word, a, b] for word, (a, b) in zip(tokens, spans)] for tokens, spans in lead
        ]
        extra = []
        for name, rows in lanes.items():
            role = data.get("extraction", {}).get("parts", {}).get(name, {})
            if rows is lead or (not name.lower().startswith("lead") and role.get("role") != "lead-vocal"):
                continue
            lines = [[[w, a, b] for w, (a,b) in zip(words, times)] for words, times in rows]
            if lines and lines != lead_lines:
                extra.append(dict(label=role.get("label", name), words=lead_words(lines, seconds)))
        detector = data.get("extraction", {}).get("detectedGrid", {})
        counts = detector.get("beatsPerBar", []) if isinstance(detector, dict) else []
        observed = {}
        if isinstance(detector, dict) and detector.get("downbeats") == data["downbeats"]:
            observed = {str(leading+i): n for i, n in enumerate(counts) if isinstance(n, int) and n > 0}
        return dict(bars=grid, firstBar=1-leading, seconds=seconds, sections=sections_from_cut(cut),
                    leadWords=lead_words(lead_lines, seconds), otherLeads=extra, observedBeatsByBar=observed)

    def lyric_lines(self, song):
        rows = read(self.folder(song) / "analysis.json").get("rows", [])
        if isinstance(rows, dict):
            rows = rows.get("lead", next(iter(rows.values()), []))
        return [" ".join(words) for words, _ in rows]

    def load(self, song, arrangement, *, vocals_only=False):
        if arrangement and arrangement != "playlist-vocals":
            raise ValueError("Unknown playlist arrangement")
        folder = self.folder(song)
        stamp = self.stamp(song)
        data = read(folder / "analysis.json")
        ext = data["extraction"]
        parts, voices, percussion = [], [], []
        for ident, source in ext["parts"].items():
            if not source.get("midi") or source.get("role") == "accompaniment":
                continue
            is_voice = ident == ext.get("lyricPart") or "vocal" in source.get("role", "")
            if vocals_only and not is_voice:
                continue
            tracks = read_parts(folder / source["midi"], with_banks=True)
            drum_tracks = [t for t in tracks if t["channel"] == 9 or source.get("role") == "percussion"]
            pitched = [t for t in tracks if t["channel"] != 9 and source.get("role") != "percussion"]
            if drum_tracks and not vocals_only:
                percussion.append(midi_lane(ident, source["label"], drum_tracks))
            if pitched:
                (voices if is_voice else parts).append(midi_lane(ident, source["label"], pitched))
        voices.sort(key=lambda lane: lane["id"] != ext.get("lyricPart"))
        stems = {k: str(folder / (k + ".wv")) for k in ("guide", "drums") if (folder / (k + ".wv")).is_file()}
        for voice in voices:
            if "guide" in stems:
                voice["sourceAudioLabel"] = "Recorded vocal guide"
        clock = self.sections(song, stamp)
        keys = source_keys(data.get("keyDetection", {}), data.get("key") if data.get("keySource") != "detected" else None,
                           0, clock["seconds"])
        return dict(**self.metadata(song, stamp), **clock, detectedKeys=keys,
                    arrangement="playlist-vocals", arrangements=[dict(id="playlist-vocals", label="Instruments and vocals")],
                    key=song, cutStart=0, parts=parts, voices=voices, percussion=percussion, patterns=[],
                    stemStatus={k: k in stems for k in ("guide", "drums")},
                    _stems=stems, _soundfont=str(self.zone / "soundfont.sf2"))
