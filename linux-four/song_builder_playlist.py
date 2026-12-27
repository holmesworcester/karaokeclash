"""Read finished recordings directly from the extraction queue without publishing or modifying jobs."""
from collections import defaultdict
from functools import lru_cache
import json
import math
import re
import numpy as np
import unicodedata
from pathlib import Path

import backing_midi as bed
from recording_timing import timing_path, timing_stamp, read_timing, clock_bpm
from lyric_sections import karaoke_data
from midi_reference import read_parts
import song_parts
import karaoke_files
from library_songs import SongFolders
from song_builder_audio import catalog as original_catalog, lead_words, sections_from_cut, vocal_score

PREFIX = "playlist-"


def read(path):
    return json.loads(path.read_bytes())


def phrase_rows(rows, bpm):
    """An ASR token per row carries timing, but no authored lyric-line boundaries.

    The importer joins tokens heard on one identical span, so a row can hold several.
    """
    if len(rows) < 4 or not all(words and len(words) == len(spans) and all(s == spans[0] for s in spans)
                                for words, spans in rows):
        return rows
    result = []
    bar_ms = 240000 / max(1, bpm)
    for words, spans in rows:
        start, end = spans[0]
        if result:
            line, times = result[-1]
            elapsed = start - times[0][0]
            if (len(line) + len(words) <= 8 and start-times[-1][1] < 650 and not line[-1].endswith((".", "!", "?"))
                    and (elapsed < bar_ms * 1.8 or len(line) < 3) and times[-1][1]-times[-1][0] < bar_ms):
                line.extend(words); times.extend([start,end] for _ in words)
                continue
        result.append((list(words),[[start,end] for _ in words]))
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
        self.disk = None
        self.zone = Path(zone)
        self.metadata = lru_cache(maxsize=1024)(self._metadata)
        self.list_identity = lru_cache(maxsize=1024)(self._list_identity)
        self.sections = lru_cache(maxsize=128)(self._sections)

    @classmethod
    def for_zone(cls, zone, root=None):
        zone = Path(zone)
        obj = cls(root or zone.parent.parent / "private/playlist-extraction/recordings", zone)
        if root is None and (library := karaoke_files.root()) and (library / "Songs").is_dir():
            obj.disk = SongFolders(library)
        return obj

    def library(self):
        """Shared recording identities for Song Builder and the performance desk."""
        rows = []
        if self.disk:
            return self.disk.recordings()
        if (self.zone / "library.json").is_file():
            for row in original_catalog(self.zone):
                manifest = self.zone / "songs" / (row["id"] + ".json")
                try:
                    revision = max(manifest.stat().st_mtime_ns, timing_stamp(self.zone, row["id"]))
                except FileNotFoundError:
                    continue
                rows.append({**row, "revision": str(revision), "chant": "chants" in row.get("lists", [])})
        rows.extend(self.catalog())
        return rows

    def folder(self, song):
        if self.disk:
            return self.disk.folder(song)
        name = song.removeprefix(PREFIX)
        if not song.startswith(PREFIX) or not name or name in (".", "..") or Path(name).name != name:
            raise KeyError("Unknown playlist recording")
        return self.root / name

    def stamp(self, song):
        # The batch and lyric recovery workers publish their completion/analysis files atomically.
        if self.disk:
            return self.disk.revision(song)
        return max(self.media_stamp(song), timing_stamp(self.zone, song), self.parts_stamp(song))

    def parts_stamp(self, song):
        try:
            return song_parts.reviewed_path(self.root, self.folder(song).name).stat().st_mtime_ns
        except FileNotFoundError:
            return 0

    def analysis(self, song):
        """The extractor's estimates with this recording's reviewed parts over them."""
        folder = self.folder(song)
        if self.disk:
            return song_parts.overlay(self.disk.analysis(song), folder/"parts/parts.json",
                                      lambda: self.disk.source(song).get("sha256"))
        return song_parts.overlay(read(folder / "analysis.json"), song_parts.reviewed_path(self.root, folder.name),
                                  lambda: read(folder / "source.json").get("sha256"))

    def part(self, song, name):
        folder = self.folder(song)
        stems = {"guide": str(folder / (self.disk.get(song)[1]["guide"] if self.disk else "guide.wv"))}
        return song_parts.resolve(self.analysis(song), self.sections(song, self.stamp(song)), stems, folder, name)

    def find(self, title):
        """The one finished recording with this ID or title."""
        if title.startswith(PREFIX):
            return title
        def plain(text):
            return "".join(re.findall(r"\w+", text.casefold()))
        ids = [row["id"] for row in self.catalog() if plain(row["title"]) == plain(title)]
        if len(ids) != 1:
            raise ValueError(f"Use the full recording ID for {title}. Found {', '.join(sorted(ids)) or 'none'}")
        return ids[0]

    def media_stamp(self, song):
        folder = self.folder(song)
        if self.disk:
            return self.disk.revision(song)
        return max((folder / f).stat().st_mtime_ns for f in ("complete.json", "analysis.json", "source.json"))

    @staticmethod
    def _infer_word_form(data):
        return ("whisper" in str(data.get("lyricTiming", {}).get("method", "")).lower()
                and not (data.get("lyricRegions") or data.get("extraction", {}).get("regions")))

    def _metadata(self, song, stamp):
        folder = self.folder(song)
        if self.disk:
            item = self.disk.get(song)[1]
            return dict(id=song, title=item["title"], artist=item.get("artist",""), revision=str(stamp), playlist=True)
        if not isinstance(read(folder / "complete.json"), dict):
            raise ValueError("Invalid recording completion marker")
        analysis = read(folder / "analysis.json")
        if not isinstance(analysis["title"], str) or not isinstance(analysis.get("artist", ""), str):
            raise ValueError("Recording title and artist must be text")
        return dict(id=song, title=analysis["title"], artist=analysis.get("artist", ""),
                    revision=(f"{stamp}-word-form-v1" if self._infer_word_form(analysis) else str(stamp)), playlist=True)

    @staticmethod
    def _list_identity(path, stamp):
        source = read(path)
        return source.get("track"), "chants" in source.get("manifest", {}).get("lists", [])

    def catalog(self):
        if self.disk:
            return [row for row in self.disk.recordings() if row.get("playlist")]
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
            except (OSError, KeyError, TypeError, ValueError):
                continue
        return rows

    def recording_cut(self, song):
        folder = self.folder(song)
        data = self.analysis(song)
        source = self.disk.source(song) if self.disk else read(folder / "source.json")
        seconds = float(source["seconds"])
        bpm = data.get("bpm")
        if not (isinstance(seconds, (int, float)) and not isinstance(seconds, bool) and math.isfinite(seconds) and seconds > 0
                and isinstance(bpm, (int, float)) and not isinstance(bpm, bool) and math.isfinite(bpm) and bpm > 0):
            raise ValueError("Recording needs positive duration and tempo")
        grid = list(data["downbeats"])
        if len(grid) < 2 or not all(math.isfinite(t) for t in grid) or any(a >= b for a, b in zip(grid, grid[1:])):
            raise ValueError("Recording needs a usable bar grid before it can be arranged")
        timing = read_timing(folder / "timing.json" if self.disk else timing_path(self.zone, song),
                             seconds, grid, source.get("sha256"))
        if timing:
            grid = list(timing["accepted"])
            if len(grid) < 2 or not all(math.isfinite(t) for t in grid) or any(a >= b for a, b in zip(grid, grid[1:])):
                raise ValueError("Timing has an unusable bar grid")
        # Extend only the partial bars at either end.
        step = grid[1] - grid[0]
        leading = min(1000, max(0, math.ceil(grid[0] / step)))
        grid = [grid[0]-i*step for i in range(leading, 0, -1)] + grid
        tail_step = grid[-1] - grid[-2]
        trailing = min(1000, max(0, math.ceil((seconds-grid[-1])/tail_step)))
        grid.extend([grid[-1]+i*tail_step for i in range(1, trailing+1)])
        cut = dict(start=0, seconds=seconds, bars=grid, bpm=data["bpm"])
        if timing:
            if not np.allclose(timing["bars"], grid, atol=1e-7, rtol=0):
                raise ValueError("Timing and recording boundaries disagree")
            cut.update(timing=timing, bpm=clock_bpm(timing))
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
        return data, cut, aligned["rows"], leading

    def _sections(self, song, stamp):
        data, cut, lanes, leading = self.recording_cut(song)
        seconds, grid = cut["seconds"], cut["bars"]
        # Preserve the actual lead lane when a multivoice edition has one.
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
        if cut.get("timing"):
            observed = {}
            if isinstance(detector, dict):
                beats = detector.get("beats", [])
                observed = {str(i): int(n) for i,n in enumerate(np.diff(np.searchsorted(beats,grid))) if n}
        return dict(bars=grid, timing=cut.get("timing"), firstBar=1-leading, seconds=seconds, sections=sections_from_cut(cut),
                    leadWords=lead_words(lead_lines, seconds), otherLeads=extra, observedBeatsByBar=observed)

    def lyric_lines(self, song):
        rows = self.analysis(song).get("rows", [])
        if isinstance(rows, dict):
            rows = rows.get("lead", next(iter(rows.values()), []))
        return [" ".join(words) for words, _ in rows]

    def load(self, song, arrangement, *, vocals_only=False):
        folder = self.folder(song)
        choices = [dict(id="playlist-vocals", label="Instruments and vocals")]
        path = folder / bed.SCORE
        if path.is_file():
            choices.append(dict(id=bed.OPTION, label=bed.LABEL))
        arrangement = arrangement or choices[0]["id"]
        if arrangement not in {v["id"] for v in choices}:
            raise ValueError("Unknown playlist arrangement")
        stamp = self.stamp(song)
        data = self.analysis(song)
        ext = data["extraction"]
        parts, voices, percussion = [], [], []
        for ident, source in ext["parts"].items():
            if not source.get("midi") or source.get("role") == "accompaniment":
                continue
            is_voice = ident == ext.get("lyricPart") or "vocal" in source.get("role", "")
            if arrangement == bed.OPTION and ident != ext.get("lyricPart"):
                continue
            if vocals_only and not is_voice:
                continue
            path_midi = folder / source["midi"]
            if self.disk and not path_midi.resolve().is_relative_to(folder.resolve()):
                raise ValueError("MIDI file outside recording folder")
            tracks = read_parts(path_midi, with_banks=True)
            drum_tracks = [t for t in tracks if t["channel"] == 9 or source.get("role") == "percussion"]
            pitched = [t for t in tracks if t["channel"] != 9 and source.get("role") != "percussion"]
            if drum_tracks and not vocals_only:
                percussion.append(midi_lane(ident, source["label"], drum_tracks))
            if pitched:
                (voices if is_voice else parts).append(midi_lane(ident, source["label"], pitched))
        voices.sort(key=lambda lane: lane["id"] != ext.get("lyricPart"))
        stems = {k: str(folder / (k + ".wv")) for k in ("guide", "drums") if (folder / (k + ".wv")).is_file()}
        if self.disk:
            info = self.disk.get(song)[1]
            stems = {k: str(karaoke_files.local(folder,info[k])) for k in ("guide","drums")}
        for voice in voices:
            if "guide" in stems:
                voice["sourceAudioLabel"] = "Recorded vocal guide"
        clock = self.sections(song, stamp)
        if arrangement == bed.OPTION and not vocals_only:
            parts, percussion = bed.lanes(path, 0, clock["seconds"])
        media = self.media_stamp(song) if clock.get('timing') or self.parts_stamp(song) else stamp
        media_revision = f"{media}-word-form-v1" if self._infer_word_form(data) else str(media)
        if self.disk:
            media_revision = info.get("mediaRevision",media_revision)
        return dict(**self.metadata(song, stamp), mediaRevision=media_revision, **clock, **vocal_score(data, 0, clock["seconds"]),
                    arrangement=arrangement, arrangements=choices,
                    key=song, cutStart=0, parts=parts, voices=voices, percussion=percussion, patterns=[],
                    stemStatus={k: k in stems for k in ("guide", "drums")},
                    _stems=stems, _soundfont=str((self.disk.library / "Scores" if self.disk else self.zone) / "soundfont.sf2"))
