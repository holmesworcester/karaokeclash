"""Resolve the MIDI Zone arrangement for the actual recording and cut played by the desk."""
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import wave

from backing_loops import Loop
from clip_clock import grid_position
from lyric_sections import karaoke_data
from midi_catalog import MODELS, exempt
from midi_reference import read_parts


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
        index = self.site / "desk-library.json"
        self.entries = json.loads(index.read_bytes()) if index.is_file() else {}
        self.cuts = {}
        self.defaults = {}

    def bind(self, songs, families):
        index = self.site / "desk-library.json"
        if index.is_file():
            self.entries = json.loads(index.read_bytes())
        self.cuts.clear()
        self.defaults.clear()
        for family, options in families.items():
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
        if "lead vocal" in track["name"].casefold():
            lead.extend(spans)
        pan.update({k: (track["pan"]-64)/64 for _,_,k in spans})
    return dict(source=asset, duration=duration, notes=sorted(notes), leadMelody=sorted(lead), pan=pan)
