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
        rate = stream.getframerate()
        if rate <= 0:
            raise wave.Error("Invalid WAV sample rate")
        return stream.getnframes() / rate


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


def add_recording_cues(options, song, cut):
    opening = cut.get("opening", 0)
    sections = cut.get("sections", [])
    if song.get("loopScheme") == "song-sections-v1" and cut["start"] == 0:
        # A pickup can begin before the first recorded downbeat. Launch on
        # the preceding bar line with silence up to sample zero. Clamping
        # that line to zero loses a fraction of a bar on every repetition.
        phase = grid_position(song, 0)
        if abs(phase - round(phase)) > .00005:
            before = grid_position(song, math.floor(phase), inverse=True)
            after = grid_position(song, math.ceil(phase), inverse=True)
            sections = [dict(s, start=before) if s["start"] == 0 else s for s in sections]
            if any(times and times[0][0] < after * 1000
                   for rows in song.get("rows", {}).values() for _, times in rows):
                opening = before
    add_sections(options, cut, sections)
    options["full"] = SectionLoop("Full song", song["id"], begin=cut["start"] + opening,
                                  finish=cut["start"] + cut["seconds"])


class DeskCatalog:
    def __init__(self, site):
        self.site = Path(site)
        self.finished = FinishedRecordings.for_zone(self.site)
        index = (self.finished.disk.library / "Scores" if self.finished.disk else self.site) / "desk-library.json"
        self.entries = {}
        if index.is_file():
            try:
                loaded = json.loads(index.read_bytes())
                if isinstance(loaded, dict):
                    self.entries = loaded
            except (OSError, ValueError, UnicodeDecodeError) as exc:
                logging.warning("Ignoring damaged desk-library.json: %s", exc)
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
                if self.finished.disk:
                    self.finished.disk.errors[self.finished.folder(key) / "song.json"] = str(exc)
                logging.warning("Skipping playlist recording %s: %s", key, exc)
        self.recordings = recordings
        return recordings, songs

    def playlist_song(self, entry):
        key = entry["id"]
        folder = self.finished.folder(key)
        info = self.finished.disk.get(key)[1] if self.finished.disk else {}
        for name in (() if info else ("backing.wv", "drums.wv", "guide.wv", "all-parts.mid")):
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
        fields = (*KEY_FIELDS, "keyChanges", "backingHarmonyMs", "backingHarmonyByLead", "leadPitch")
        return attach(dict(entry, track=key, label=entry["title"], loopFamily=key, loopScheme="song-sections-v1",
                    start=0, end=cut["seconds"], loop=False, bpm=cut["bpm"], downbeats=cut["bars"],
                    beat_zero=cut["bars"][0], rows=rows, cue=["Instrumental"] if instrumental else [],
                    lyricPart=data.get("extraction", {}).get("lyricPart"), playlistSections=sections,
                    bed=folder / info.get("backing","backing.wv"), drums=folder / info.get("drums","drums.wv"),
                    midi=folder / info.get("midi","all-parts.mid"),
                    guide=None if instrumental else folder / info.get("guide","guide.wv"),
                    **{name: data[name] for name in fields if name in data}), cut.get("timing"))

    def bind(self, songs, families):
        index = (self.finished.disk.library / "Scores" if self.finished.disk else self.site) / "desk-library.json"
        if index.is_file():
            try:
                loaded = json.loads(index.read_bytes())
                if isinstance(loaded, dict):
                    self.entries = loaded
            except (OSError, ValueError, UnicodeDecodeError) as exc:
                logging.warning("Ignoring damaged desk-library.json: %s", exc)
        self.cuts.clear()
        self.defaults.clear()
        for family, options in families.items():
            full = songs[options["full"].source]
            if full.get("playlist"):
                add_sections(options, full, full["playlistSections"])
                continue
            key = getattr(self, "recordings", {}).get(family)
            reviewed_cues = None
            if key and timing_path(self.site, key).exists() and (self.site / "songs" / (key + ".json")).exists():
                try:
                    from song_builder_audio import _edition
                    data, cut = _edition(self.site, key)
                    offset = cut.get("start", 0)
                    timing = read_timing(timing_path(self.site, key), cut["seconds"], cut["bars"],
                                         [data.get("key", key), offset])
                    if timing and not timing.get("review") and not full.get("downbeats"):
                        # A legacy fixed-BPM desk edition can be on another phase
                        # than the builder cut. Keep its calibrated start intact.
                        full_bpm = full.get("bpm", 0)
                        if full_bpm > 0:
                            period = 240/full_bpm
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
                except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
                    logging.warning("Skipping timing sidecar for %s: %s", family, exc)
            published = self.entries.get(family, {})
            if isinstance(published, dict):
                for mode, cut in published.items():
                    if mode not in options or not isinstance(cut, dict):
                        continue
                    try:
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
                            add_recording_cues(options, song, cut)
                        models = [v for v in cut.get("versions", ()) if isinstance(v, dict) and v.get("id") in MODELS]
                        if not models or exempt(songs[family]):
                            continue
                        reference = (song["id"], cut["start"], seconds, models)
                        self.cuts[family, mode] = reference
                        prev = self.defaults.get(song["id"])
                        if prev is None or cut["seconds"] > prev[0]:
                            self.defaults[song["id"]] = (cut["seconds"], reference)
                    except (OSError, ValueError, KeyError, TypeError, wave.Error, EOFError, ZeroDivisionError) as exc:
                        logging.warning("Skipping catalog cut %s/%s: %s", family, mode, exc)

            # A newly imported recording can reach the desk before its first web export.
            song = songs[options["full"].source]
            if not any(k != "full" and isinstance(v, SectionLoop) for k,v in options.items()) and "lyricRegions" in song:
                path = song.get("carrierBacking")
                if not path or not path.is_file():
                    continue
                try:
                    region = options["full"].region(song, duration(path))
                    a, b = region["start"], region["end"]
                    grid = [grid_position(song, i, inverse=True) - a for i in range(
                        math.floor(grid_position(song, a)), math.ceil(grid_position(song, b))+1)]
                    if len(grid) >= 2:
                        cut = dict(start=a, seconds=b-a, bars=grid, bpm=song["bpm"])
                        cut["lyricSections"] = karaoke_data(song, cut)["lyricSections"]
                        add_recording_cues(options, song, dict(cut, **desk_cues(cut)))
                except (OSError, ValueError, KeyError, TypeError, wave.Error, EOFError, ZeroDivisionError) as exc:
                    logging.warning("Skipping lyric region cue build for %s: %s", family, exc)

    def reference(self, family, mode):
        if mode.startswith("section/"):
            mode = "full"
        return self.cuts.get((family, mode))


def model_part(path, asset, start, duration):
    if hashlib.sha256(path.read_bytes()).hexdigest()[:24] != asset:
        raise ValueError(f"MIDI checksum mismatch for {asset}")
    tracks = read_parts(path)
    return dict(track_part(tracks, asset, start, duration), tracks=tracks)


def track_part(tracks, asset, start, duration):
    offset = round(start * 1000)
    notes, lead, pan = [], [], {}
    for track in tracks:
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
