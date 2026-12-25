"""Resolve the MIDI Zone arrangement for the actual recording and cut played by the desk."""
from dataclasses import dataclass
import hashlib
import json
import logging
import math
from pathlib import Path
import wave

from backing_loops import Loop
from clip_clock import grid_position
from recording_timing import attach, read_timing, timing_path
from lyric_sections import karaoke_data
from midi_catalog import MODELS, desk_cues, exempt
from midi_reference import read_parts
from song_builder_playlist import FinishedRecordings
from song_key import KEY_FIELDS


def duration(path):
    with wave.open(str(path), "rb") as stream:
        return stream.getnframes() / stream.getframerate()


@dataclass(frozen=True)
class SectionLoop(Loop):
    begin: float = 0
    finish: float = 0

    def region(self, song, duration):
        result = super().region(song, duration)
        result.update(start=self.begin, end=min(duration, self.finish))
        return result


def add_sections(options, full, sections):
    for section in sections:
        a, b = section["start"] + full["start"], section["end"] + full["start"]
        if b <= a:
            continue
        ident = f"section/{round(a*1000)}-{round(b*1000)}"
        options.setdefault(ident, SectionLoop(section["label"], options["full"].source, begin=a, finish=b))


class DeskCatalog:
    def __init__(self, site):
        self.site = Path(site)
        self.finished = FinishedRecordings.for_zone(self.site)
        index = self.site / "desk-library.json"
        self.entries = json.loads(index.read_bytes()) if index.is_file() else {}
        self.cuts = {}
        self.defaults = {}

    def scan_library(self, previous):
        """Read the shared index. Only open the lyric sheets of new or edited recordings."""
        recordings, songs = {}, {}
        for entry in self.finished.library():
            key = entry["id"]
            if not entry.get("playlist"):
                recordings[entry["key"]] = key
                continue
            if key in previous and previous[key]["revision"] == entry["revision"]:
                songs[key] = previous[key]
                continue
            try:
                songs[key] = self.playlist_song(entry)
            except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, ArithmeticError) as exc:
                logging.warning("Skipping playlist recording %s: %s", key, exc)
        self.recordings = recordings
        return recordings, songs

    def playlist_song(self, entry):
        key = entry["id"]
        folder = self.finished.folder(key)
        for name in ("backing.wv", "drums.wv", "guide.wv", "all-parts.mid"):
            if not (folder / name).stat().st_size:
                raise ValueError(f"Empty {name}")
        data, cut, rows, _ = self.finished.recording_cut(key)
        for lane in rows.values():
            for words, spans in lane:
                if len(words) != len(spans) or not all(isinstance(w, str) for w in words):
                    raise ValueError("Invalid timed lyric row")
        instrumental = data.get("lyricTiming", {}).get("method") == "Instrumental edition"
        sections = [dict(label=s["label"], start=s["lyricStart"]/1000, end=s["lyricEnd"]/1000)
                    for s in cut["lyricSections"]]
        fields = (*KEY_FIELDS, "keyChanges", "backingHarmonyMs", "backingHarmonyByLead")
        return attach(dict(entry, track=key, label=entry["title"], loopFamily=key, loopScheme="song-sections-v1",
                    start=0, end=cut["seconds"], loop=False, bpm=cut["bpm"], downbeats=cut["bars"],
                    beat_zero=cut["bars"][0], rows=rows, cue=["Instrumental"] if instrumental else [],
                    lyricPart=data.get("extraction", {}).get("lyricPart"), playlistSections=sections,
                    bed=folder / "backing.wv", guide=None if instrumental else folder / "guide.wv",
                    **{name: data[name] for name in fields if name in data}), cut.get("timing"))

    def bind(self, songs, families):
        index = self.site / "desk-library.json"
        if index.is_file():
            self.entries = json.loads(index.read_bytes())
        self.cuts.clear()
        self.defaults.clear()
        for family, options in families.items():
            full = songs[options["full"].source]
            if full.get("playlist"):
                add_sections(options, full, full["playlistSections"])
                continue
            key = getattr(self, "recordings", {}).get(family)
            reviewed_cues = None
            if key and timing_path(self.site, key).exists():
                from song_builder_audio import _edition
                data, cut = _edition(self.site, key)
                offset = cut.get("start", 0)
                timing = read_timing(timing_path(self.site, key), cut["seconds"], cut["bars"],
                                     [data.get("key", key), offset])
                if timing and not timing.get("review") and not full.get("downbeats"):
                    # A legacy fixed-BPM desk edition can be on another phase
                    # than the builder cut. Keep its calibrated start intact.
                    period = 240/full["bpm"]
                    phase = (timing["bars"][0]+offset-full.get("beat_zero",0))/period
                    if abs(phase-round(phase))*period > .05:
                        timing = None
                if timing:
                    attach(full, timing)
                    full["eighths"] = [t+offset for t in full["eighths"]]
                    if timing.get("review"):
                        full["downbeats"] = [t+offset for t in timing["bars"]]
                        if timing["bars"] != cut["bars"]:
                            reviewed_cues = desk_cues(cut, timing)
            published = self.entries.get(family, {})
            for mode, cut in published.items():
                if mode not in options:
                    continue
                song = songs[options[mode].source]
                path = song.get("carrierBacking")
                if not path or not path.is_file():
                    continue
                st = path.stat()
                if cut.get("backingStamp", [st.st_size, st.st_mtime_ns]) != [st.st_size, st.st_mtime_ns]:
                    continue
                seconds = duration(path)
                region = options[mode].region(song, seconds)
                if (abs(cut["start"] - region["start"]) > .002 or
                        abs(cut["seconds"] - (region["end"] - region["start"])) > .004):
                    continue
                if mode == "full":
                    if reviewed_cues:
                        cut = dict(cut, **reviewed_cues)
                    add_sections(options, cut, cut.get("sections", []))
                    options["full"] = SectionLoop("Full song", song["id"], begin=cut["start"]+cut.get("opening",0),
                                                   finish=cut["start"]+cut["seconds"])
                models = [v for v in cut["versions"] if v["id"] in MODELS]
                if not models or exempt(songs[family]):
                    continue
                reference = (song["id"], cut["start"], seconds, models)
                self.cuts[family, mode] = reference
                prev = self.defaults.get(song["id"])
                if prev is None or cut["seconds"] > prev[0]:
                    self.defaults[song["id"]] = (cut["seconds"], reference)

            # A newly imported recording can reach the desk before its first web export.
            song = songs[options["full"].source]
            if not any(k != "full" and isinstance(v, SectionLoop) for k,v in options.items()) and "lyricRegions" in song:
                path = song.get("carrierBacking")
                if not path or not path.is_file():
                    continue
                region = options["full"].region(song, duration(path))
                a, b = region["start"], region["end"]
                grid = [grid_position(song, i, inverse=True) - a for i in range(
                    math.floor(grid_position(song, a)), math.ceil(grid_position(song, b))+1)]
                if len(grid) >= 2:
                    cut = dict(start=a, seconds=b-a, bars=grid, bpm=song["bpm"])
                    opening = next((t for t in grid if 0 <= t < cut["seconds"]), 0)
                    options["full"] = SectionLoop("Full song",song["id"],begin=a+opening,finish=b)
                    sections = karaoke_data(song, cut)["lyricSections"]
                    add_sections(options, cut, [dict(label=r["label"], start=max(0, grid[r["first"]]),
                                                     end=min(b-a, grid[r["end"]])) for r in sections])

    def reference(self, family, mode):
        if mode.startswith("section/"):
            mode = "full"
        return self.cuts.get((family, mode))


def model_part(path, asset, start, duration):
    if hashlib.sha256(path.read_bytes()).hexdigest()[:24] != asset:
        raise ValueError(f"MIDI checksum mismatch for {asset}")
    offset = round(start * 1000)
    notes, lead, pan = [], [], {}
    for track in read_parts(path):
        if track["channel"] == 9:
            continue
        spans = [[round(a*1000)+offset, min(round(duration*1000), round(b*1000)+offset), k]
                 for a,b,k,_ in track["notes"]]
        spans = [n for n in spans if n[0] < n[1]]
        notes.extend(spans)
        if "lead vocal" in track["name"].casefold() or track["name"].casefold() == "vocals":
            lead.extend(spans)
        pan.update({k: (track["pan"]-64)/64 for _,_,k in spans})
    return dict(source=asset, duration=duration, notes=sorted(notes), leadMelody=sorted(lead), pan=pan)
