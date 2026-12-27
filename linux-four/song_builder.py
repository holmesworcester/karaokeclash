"""Private MIDI Zone song builder. Serve this loopback listener behind the same-origin web proxy."""
import argparse
from collections import Counter, OrderedDict
from contextlib import contextmanager
from functools import lru_cache, partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
import re
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
import traceback
import unicodedata
from urllib.parse import parse_qs, urlsplit

import song_builder_audio as audio
from lyric_censor import censor_text
from recording_timing import timing_stamp
from song_voice_presets import SOUNDS, validate_sounds
from song_voice_audition import render_mic_preview
from song_builder_passages import match_sections, section_index
from song_builder_prepare import PATTERN_REVISION, Prepared, digest, note_patterns
from song_builder_match import donor_draft, suggest
from song_builder_rhythm import donor_profile, rank_donors, singable_preview_parts
from song_builder_lyrics import annotate_sections
from song_builder_playlist import FinishedRecordings, PREFIX
from performance_controls import CONTROLS, validate_controls
from song_builder_store import VersionStore, database_path


def normalized(text):
    return "".join(ch for ch in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(ch))


def _censor_word_dicts(words):
    return [dict(w, text=censor_text(w["text"])) if "text" in w else w for w in words]


def _censor_section(section):
    out = dict(section)
    for field in ("label", "text"):
        if isinstance(out.get(field), str):
            out[field] = censor_text(out[field])
    if "words" in out:
        out["words"] = [[censor_text(w[0]), *w[1:]] if w else w for w in out["words"]]
    return out


def _censor_public_song(public):
    out = dict(public)
    if "leadWords" in out:
        out["leadWords"] = _censor_word_dicts(out["leadWords"])
    if "otherLeads" in out:
        out["otherLeads"] = [dict(lead, words=_censor_word_dicts(lead.get("words", ())))
                             for lead in out["otherLeads"]]
    if "sections" in out:
        out["sections"] = [_censor_section(s) for s in out["sections"]]
    if "matchSections" in out:
        out["matchSections"] = [_censor_section(s) for s in out["matchSections"]]
    return out


def number(value, low, high, name, *, integer=False):
    types = (int,) if integer else (int, float)
    if type(value) not in types or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}")
    return value


def singalong_estimate(lines):
    """Returning lyric lines provide a starting order before a listener rates a recording."""
    phrases = []
    for line in lines:
        words = tuple(re.findall(r"[^\W_]+", normalized(line)))
        if words and not line.strip().startswith("["):
            phrases.append(words)
    counts = Counter(phrases)
    total = len(phrases)
    repeats = sum(n for n in counts.values() if n >= 2)
    phrase_lines = sum(n for line, n in counts.items() if len(line) > 1)
    if phrase_lines >= 2 and phrase_lines * 2 >= total:
        # A short excerpt provides less evidence than a full lyric sheet.
        score = round(1 + 3 * repeats / max(total, 8), 1)
        return dict(estimate=score, evidence=f"{repeats} of {total} lyric lines return")
    # Word-timed transcripts often put one word on every row. Look for a whole
    # phrase returning at least four words later so a repeated article cannot score.
    words = [w for phrase in phrases for w in phrase]
    if len(words) < 12 or len(set(words)) < 4:
        return dict(estimate=None, evidence="Insufficient lyric timing")
    windows = [tuple(words[i:i+4]) for i in range(len(words)-3)]
    first, returns = {}, set()
    for i, window in enumerate(windows):
        if len(set(window)) >= 3 and i - first.setdefault(window, i) >= 4:
            returns.add(window)
    covered = set()
    for i, window in enumerate(windows):
        if window in returns:
            covered.update(range(i, i+4))
    return dict(estimate=round(1 + 3 * len(covered) / len(words), 1),
                evidence=f"{len(covered)} of {len(words)} words occur in returning phrases")


class StaleSource(ValueError):
    pass


def validate(draft, lead, sources):
    for key, expected in draft.get("sourceRevisions", {}).items():
        if key in sources and str(sources[key].get("revision")) != str(expected):
            raise StaleSource("The source recording or bar grid was updated. Reopen the recording before saving or previewing.")
    if draft.get("leadLayout", "shared") not in ("shared","duet","trio"):
        raise ValueError("Unknown lead layout")
    mics = draft.get("leadMics", [0])
    if (not isinstance(mics, list) or not mics or mics[0] != 0 or len(set(mics)) != len(mics)
            or not set(mics) <= {0, 1, 2, 3}):
        raise ValueError("Choose a different mic for each lead singer")
    bars = len(lead["bars"]) - 1
    chunks = draft.get("parts")
    if not isinstance(chunks, list) or len(chunks) > bars * 3:
        raise ValueError("Expected at most one chunk per mic per bar")
    validate_sounds(draft)
    occupied = [set() for _ in range(3)]
    carrier_ids = {t["id"] for t in audio.carrier_tracks(lead)}
    section_ids = {k: set(section_index(source)) for k,source in sources.items()}
    for part in chunks:
        mic = number(part["mic"], 1, 3, "Mic", integer=True)
        first = number(part["startBar"], 0, bars - 1, "First bar", integer=True)
        end = number(part["endBar"], first + 1, bars, "End bar", integer=True)
        if "sourcePasses" in part:
            number(part["sourcePasses"], 1, bars*16+64, "Source repetitions", integer=True)
        if "phraseStartBar" in part:
            number(part["phraseStartBar"], 0, bars - 1, "Phrase origin", integer=True)
        if mic in mics:
            raise ValueError(f"Mic {mic} already sings a lead part")
        if occupied[mic - 1].intersection(range(first, end)):
            raise ValueError(f"Overlapping chunks on Mic {mic}")
        occupied[mic - 1].update(range(first, end))
        instruments = part.get("instruments")
        if not isinstance(instruments, list) or set(instruments) - carrier_ids:
            raise ValueError("Unknown backing carrier")
        source = sources[part["sourceSong"]]
        if part["section"] not in section_ids[part["sourceSong"]]:
            raise ValueError("Unknown lyric section")
        if part["voice"] not in {v["id"] for v in source["voices"]}:
            raise ValueError("Unknown source vocal")
        if part.get("mode", "gated") not in ("gated", "hold", "singer"):
            raise ValueError("Unknown gate setting")
        if type(part.get("repeat", False)) is not bool:
            raise ValueError("Choose whether the lyric section repeats")
        if part.get("rate", 1) not in (.5, 1, 2):
            raise ValueError("Choose half, normal or double speed")
        number(part.get("glideMs", 0), 0, 5000, "Glide")
        number(part.get("sustainMs", 0), 0, 5000, "Sustain")
        number(part.get("fadeBars", 0), 0, end-first, "Fade bars", integer=True)
        if "strikeDb" in part or "strikeMs" in part:
            number(part.get("strikeDb"), 0, 12, "Strike level")
            number(part.get("strikeMs"), 10, 5000, "Strike decay")
        if "decayDb" in part or "decayMs" in part:
            number(part.get("decayDb"), -60, 0, "Decay level")
            number(part.get("decayMs"), 10, 30000, "Decay time")
        number(part.get("offsetBeats", 0), -32, 32, "Beat offset")
        delay = part.get("delay") or {}
        beats = number(delay.get("beats", 0), 0, 16, "Delay fraction")
        if 0 < beats < 1/16:
            raise ValueError("Delay interval must be at least 1/16 of a beat")
        number(delay.get("decay", 0), 0, 1, "Delay decay")
        if delay.get("resetBar") is not None:
            number(delay["resetBar"], 0, bars, "Delay reset bar", integer=True)
    for mic, changes in draft.get("glideByBar", {}).items():
        if mic not in ("1", "2", "3") or not isinstance(changes, dict):
            raise ValueError("Invalid glide lane")
        for bar, ms in changes.items():
            number(int(bar), 0, bars - 1, "Glide bar", integer=True)
            number(ms, 0, 5000, "Glide")
    validate_controls(draft.get("performanceControls", []))
    choices = draft.get("chantOptions")
    if choices:
        mics = {p["mic"] for p in chunks if p.get("chantChoice")}
        if len(mics) != 1 or not isinstance(choices, list) or len(choices) < 2:
            raise ValueError("A chant choice needs one singer and at least two options")
        mic, = mics
        labels = set()
        for option in choices:
            if option.get("mic") != mic or not option.get("label") or option["label"] in labels:
                raise ValueError("Each chant must have the same performer and a distinct title")
            labels.add(option["label"])
            alt = audio.choose_chant(draft, option)
            alt.pop("chantOptions")
            alt["parts"] = [p for p in alt["parts"] if p.get("chantChoice")]
            validate(alt, lead, sources)
            if not audio.compile_draft(lead, sources, alt, words_only=True)["words"]:
                raise ValueError(f"No complete pass of {option['label']} fits the carrier")
    if not isinstance(draft.get("final", False), bool):
        raise ValueError("Final must be true or false")


class Builder:
    def __init__(self, zone, db, recordings=None):
        self.zone = Path(zone)
        self.store = VersionStore(db)
        self.prepared = Prepared(self.store)
        self.finished = FinishedRecordings.for_zone(self.zone, recordings)
        self.workers = threading.BoundedSemaphore(2)
        self.song_cached = lru_cache(maxsize=16)(self._read_song)
        self.vocal_cached = lru_cache(maxsize=16)(self._read_vocal_score)
        self.fun_cached = lru_cache(maxsize=2048)(self._fun_evidence)
        self.profile_cached = lru_cache(maxsize=1024)(self._rhythm_profile)
        self.rank_cache = OrderedDict()
        self.rank_cache_lock = threading.Lock()
        self.rhythm_lock = threading.Lock()
        self.saved_sources = lru_cache(maxsize=24)(self.store.sources)
        self.saved_lyrics = lru_cache(maxsize=24)(self._saved_lyrics)
        self.mix_locks = [threading.Lock() for _ in range(8)]
        self.mix_cache_lock = threading.Lock()
        self.section_cache = {}
        self.index_lock = threading.Lock()

    @contextmanager
    def work(self):
        if not self.workers.acquire(timeout=15):
            raise TimeoutError("Another preview is processing. Try again in a moment.")
        try:
            yield
        finally:
            self.workers.release()

    def catalog(self):
        favorites = self.store.favorites()
        rows = [{**row, "favorite": row["id"] in favorites} for row in self.finished.library()]
        return sorted(rows, key=lambda s: (not s["favorite"], normalized(s["title"]), s["id"]))

    def _fun_evidence(self, song, revision):
        lines = (self.finished.lyric_lines(song) if song.startswith(PREFIX)
                 else audio.lyric_lines(self.zone, song))
        return singalong_estimate(lines)

    def fun_catalog(self):
        ratings = self.store.fun_ratings()
        rows = []
        for entry in self.catalog():
            song = entry["id"]
            try:
                evidence = self.fun_cached(song, entry["revision"])
            except (FileNotFoundError, ValueError):
                evidence = singalong_estimate([])
            rating = ratings.get(song)
            score = rating if rating is not None else (5 if entry["favorite"] else evidence["estimate"])
            rows.append(dict(id=song, title=entry["title"], artist=entry.get("artist", ""),
                             playlist=entry.get("playlist", False), revision=entry["revision"], favorite=entry["favorite"],
                             rating=rating, score=score, **evidence))
        return sorted(rows, key=lambda r: (-(r["score"] or 0), r["rating"] is None, not r["favorite"],
                                           normalized(r["title"]), normalized(r["artist"]), r["id"]))

    def _read_vocal_score(self, key, revision):
        if key.startswith(PREFIX):
            return self.finished.load(key, None, vocals_only=True)
        return audio.load_song(self.zone, key, vocals_only=True)

    def audition_score(self, draft, first, end):
        song = self.source(draft["song"], draft.get("arrangement"))
        limit = len(song["bars"]) - 1
        number(first, 0, limit - 1, "Start bar", integer=True)
        number(end, first + 1, limit, "End bar", integer=True)
        parts = [p for p in draft["parts"] if first < p["endBar"] and p["startBar"] < end]
        sources = {song["id"]: song}
        for key in {p["sourceSong"] for p in parts} - sources.keys():
            self.check_song(key)
            stamp = (self.finished.stamp(key) if key.startswith(PREFIX) else
                     max((self.zone / "songs" / (key + ".json")).stat().st_mtime_ns, timing_stamp(self.zone, key)))
            sources[key] = self.vocal_cached(key, stamp)
        draft = dict(draft, parts=parts)
        validate(draft, song, sources)
        draft["parts"] = singable_preview_parts(song, sources, parts)
        score = audio.compile_draft(song, sources, draft)
        cues = audio.singer_cues(song, score)
        return dict(**cues, notes=[[e["start"], e["end"], e["pitch"], e["velocity"], e["mic"]]
                                   for e in score["events"]])

    def _rhythm_profile(self, key, revision):
        stamp = digest(revision, revision="sung-passages-4")
        cached = self.prepared.read("singer-profile", key, "", stamp)
        if cached is not None:
            return cached
        if key.startswith(PREFIX):
            song = self.finished.load(key, None, vocals_only=True)
        else:
            song = audio.load_song(self.zone, key, vocals_only=True)
        profile = donor_profile(song)
        self.prepared.write("singer-profile", key, "", stamp, profile)
        return profile

    def _rank_library(self, key, arrangement, revision, entries, instrument, first, end):
        target = self.source(key, arrangement)
        stamp = digest([revision,arrangement])
        scope = self.rank_scope(arrangement, instrument, first, end)
        previous = self.prepared.read("ranks",key,scope,stamp)
        known = previous["revisions"] if previous else {}
        profiles = []
        revisions = dict(entries)
        for donor, version in entries:
            if known.get(donor) == version:
                continue
            try:
                profiles.append(self.profile_cached(donor, version))
            except (KeyError, FileNotFoundError, ValueError):
                # An incomplete recording may still lack a readable vocal score.
                continue
        ids, pace = instrument if isinstance(instrument, tuple) else ([instrument] if instrument else None, 1)
        if isinstance(instrument, tuple):
            from song_builder_arrange import rank_mic_donors
            rows = rank_mic_donors(target, profiles, ids, pace, first, end)
        else:
            rows = rank_donors(target, profiles, limit=None, instrument_ids=ids, pace_scale=pace,
                               first_bar=first, end_bar=end, placement=bool(first or end is not None))
        ranked = [dict(r,song=r["id"],sourceRevision=revisions[r["id"]],leadRevision=revision) for r in rows]
        if previous:
            ranked.extend(r for r in previous["rows"] if revisions.get(r["song"]) == r["sourceRevision"])
        ranked.sort(key=lambda r:(-r["score"],r["id"]))
        if previous is None or known != revisions:
            self.prepared.write("ranks",key,scope,stamp,dict(revisions=revisions,rows=ranked))
        return ranked

    def same_song_matches(self, song, preferences):
        defaults = {"relationship":"fit","lyricVariety":"refrain","musicalVariation":"fixed"}
        prefs = {k:preferences.get(k,v) for k,v in defaults.items()}
        if "optionCount" in preferences:
            prefs["optionCount"] = preferences["optionCount"]
        scope = json.dumps([song["arrangement"], prefs], sort_keys=True, separators=(",", ":"))
        stamp = digest([song["revision"],[s.get("review") for s in song["sections"]]])
        rows = self.prepared.read("same-song",song["id"],scope,stamp)
        if rows is None:
            with self.work():
                rows = suggest(song,prefs)
            for row in rows:
                row["sourceRevisions"] = {song["id"]:song["revision"]}
            self.prepared.write("same-song",song["id"],scope,stamp,rows)
        return rows

    def cached_rank(self, key):
        with self.rank_cache_lock:
            rows = self.rank_cache.get(key)
            if rows is not None:
                self.rank_cache.move_to_end(key)
            return rows

    @staticmethod
    def rank_scope(arrangement, instrument, first=0, end=None):
        if first or end is not None:
            return json.dumps([arrangement, instrument, first, end])
        return json.dumps([arrangement, instrument]) if instrument else arrangement

    def rhythm_candidates(self, target, limit=None, instrument=None, first=0, end=None, prefer_chants=True):
        # The cache key changes when a recording finishes or its timing changes.
        others = [s for s in self.catalog() if s["id"] != target["id"]]
        chants = {s["id"] for s in others if s.get("chant")}
        entries = tuple(sorted((s["id"], s["revision"]) for s in others))
        if not entries:
            return []
        if first == 0 and end == len(target["bars"]) - 1:
            end = None
        key = (target["id"], target["arrangement"], target["revision"], entries, instrument, first, end)
        rows = self.cached_rank(key)
        if rows is None:
            old = self.prepared.read("ranks",target["id"],self.rank_scope(target["arrangement"], instrument, first, end),
                                     digest([target["revision"],target["arrangement"]]))
            if old and old["revisions"] == dict(entries):
                rows = old["rows"]
        if rows is None:
            with self.rhythm_lock:
                # Requests for the same cold recording share a computation;
                # cached recordings need not wait behind the library scan.
                rows = self.cached_rank(key)
                if rows is None:
                    rows = self._rank_library(*key)
                    with self.rank_cache_lock:
                        self.rank_cache[key] = rows
                        if len(self.rank_cache) > 32:
                            self.rank_cache.popitem(last=False)
        # The stored scores are independent of playlist membership and display preferences.
        if prefer_chants:
            rows = sorted(rows, key=lambda row: row["song"] not in chants)
        return [dict(row, chant=row["song"] in chants) for row in rows[:limit]]

    def chant_match(self, target):
        from song_builder_arrange import NoPlayableMatch, arrangement_from_parts, mic_reference

        entries = sorted((s["id"], s["revision"]) for s in self.catalog() if s.get("chant") and s["id"] != target["id"])
        if not entries or not any(p["notes"] for p in target["parts"]):
            return None
        stamp = digest([target["revision"], entries])
        stored = self.prepared.read("mic-chants", target["id"], target["arrangement"], stamp)
        if stored is not None:
            return stored or None
        parts, matches, sources = [], [], {target["id"]: target}
        used = set()
        for mic in (1, 2, 3):
            ref = mic_reference(target, mic)
            options = [r for r in self.rhythm_candidates(target, instrument=ref) if r["chant"]]
            # Within a close score band prefer independent sources. Reuse is
            # better than making a singer take a substantially weaker match.
            def merit(row):
                identity = (normalized(row["artist"]), normalized(row["title"]))
                return row["score"] - .035 * (identity in used)
            for row in sorted(options, key=merit, reverse=True):
                donor = self.source(row["song"])
                if donor["revision"] != row["sourceRevision"]:
                    continue
                try:
                    lane = self.match_lane(target, donor, mic, ref)
                except NoPlayableMatch:
                    continue
                parts.extend(lane)
                sources[donor["id"]] = donor
                matches.append(dict(row, mic=mic))
                used.add((normalized(row["artist"]), normalized(row["title"])))
                break
        draft = dict(arrangement_from_parts(target, parts, sources), micMatches=matches) if parts else {}
        self.prepared.write("mic-chants", target["id"], target["arrangement"], stamp, draft)
        return draft or None

    def match_lane(self, target, donor, mic, reference, first=0, end=None):
        from song_builder_arrange import matched_lane
        ids, pace = reference
        tracks = [p for p in target["parts"] if p["id"] in ids]
        profile = self.profile_cached(donor["id"], donor["revision"])
        return matched_lane(target, donor, profile, mic, tracks, pace_scale=pace, first_bar=first, end_bar=end)

    def rhythm_draft(self, target, donor, sequence="loop", instrument=None, first=0, end=None):
        if target["id"] == donor["id"]:
            raise ValueError("Choose a different recording for a library rhythm match")
        profile = self.profile_cached(donor["id"], donor["revision"])
        matches = rank_donors(target, [profile], limit=1, instrument_ids=[instrument] if instrument else None,
                              first_bar=first, end_bar=end,
                              placement=bool(first or (end is not None and end < len(target["bars"])-1)))
        if not matches:
            raise ValueError("No playable vocal rhythm stays within eight sung attacks per second for this recording.")
        if sequence == "matched":
            from song_builder_arrange import matched_draft
            return matched_draft(target, donor, profile, matches[0], instrument, first, end)
        return donor_draft(target, donor, matches[0], sequence, first)

    def check_song(self, song):
        if not isinstance(song, str) or not song or Path(song).name != song:
            raise ValueError("Invalid song id")
        if song.startswith(PREFIX):
            self.finished.stamp(song)
            return
        if not (self.zone / "songs" / (song + ".json")).is_file():
            raise KeyError("Unknown song")

    def _read_song(self, song, arrangement, stamp, minute):
        if song.startswith(PREFIX):
            result = self.finished.load(song, arrangement)
            token = digest(result["revision"], revision=PATTERN_REVISION)
            patterns = self.prepared.read("patterns",song,result["arrangement"],token)
            if patterns is None:
                patterns = note_patterns(result)
                self.prepared.write("patterns",song,result["arrangement"],token,patterns)
            result["patterns"] = patterns
        else:
            result = dict(audio.load_song(self.zone, song, arrangement), revision=str(stamp))
        return dict(result, matchSections=match_sections(result))

    def source(self, song, arrangement=None, snapshots=None, *, original_parts=False):
        frozen = (snapshots or {}).get(song)
        if frozen is not None and (not arrangement or frozen["arrangement"] == arrangement):
            needs_presets = original_parts and ("percussion" not in frozen or any(
                "program" not in lane and "presets" not in lane
                for group in ("voices", "parts", "percussion") for lane in frozen.get(group, ())))
            if all(field in frozen for field in ("leadWords","detectedKeys","otherLeads")) and not needs_presets:
                return frozen
            # Enrich an old immutable snapshot only from the original edition
            # and recording clock. Its saved notes remain the performance score.
            if frozen.get("revision"):
                try:
                    current = self.source(song, frozen["arrangement"])
                except (KeyError, ValueError, OSError):
                    current = {}
                if (current.get("revision") == frozen["revision"] and current["bars"] == frozen["bars"]
                        and current["seconds"] == frozen["seconds"] and
                        current.get("cutStart", 0) == frozen.get("cutStart", 0)):
                    for field in ("detectedKeys", "otherLeads"):
                        if field not in frozen and field in current:
                            frozen = dict(frozen, **{field: current[field]})
                    if needs_presets:
                        frozen = audio.enrich_original_parts(frozen, current)
                    if "leadWords" not in frozen:
                        frozen = dict(frozen, leadWords=current["leadWords"])
            if "leadWords" not in frozen:
                return dict(frozen, leadWords=audio.saved_lead_words(frozen), leadWordsSource="saved sections")
            return frozen
        self.check_song(song)
        stamp = (self.finished.stamp(song) if song.startswith(PREFIX) else
                 max((self.zone / "songs" / (song + ".json")).stat().st_mtime_ns, timing_stamp(self.zone, song)))
        score = self.song_cached(song, arrangement or None, stamp, int(time.monotonic() // 120))
        reviews = self.store.reviews(song)
        if reviews:
            sections = []
            for section in score["sections"]:
                text, tags = reviews.get(section["id"], (None, None))
                sections.append(dict(section, review=tags) if text == section["text"] else section)
            return dict(score, sections=sections)
        return score

    def resolve(self, draft, *, media=True):
        if not isinstance(draft, dict) or not isinstance(draft.get("parts"), list):
            raise ValueError("Expected a song draft with parts")
        base = draft.get("id") or draft.get("baseVersion")
        snapshots = self.saved_sources(base, audio=media) if base else {}
        lead = self.source(draft["song"], draft.get("arrangement"), snapshots)
        sources = {lead["id"]: lead}
        for chant in draft.get("libraryChants", {}).values():
            key = chant["entry"]["recording"]
            if key not in sources:
                sources[key] = self.source(key, snapshots=snapshots)
        for part in [*draft["parts"], *draft.get("chantOptions", [])]:
            key = part["sourceSong"]
            if key not in sources:
                sources[key] = self.source(key, snapshots=snapshots)
        validate(draft, lead, sources)
        return lead, sources

    def chart_lyrics(self, draft):
        song, sources = self.resolve(draft, media=False)
        dry = dict(draft, parts=[dict(p, delay=None) for p in draft["parts"]])
        cues = audio.singer_cues(song, audio.compile_draft(song, sources, dry))
        if "words" in cues:
            cues = dict(cues, words=_censor_word_dicts(cues["words"]))
        return dict(**cues, leadWords=_censor_word_dicts(audio.saved_lead_words(song)), bars=song["bars"],
                    start=max(0., song["bars"][0]), seconds=song["seconds"])

    def _saved_lyrics(self, version):
        return self.chart_lyrics(self.store.read(version))

    def open_saved_mix(self, version, solo):
        # Version IDs and inputs are immutable. Materialize one compact,
        # seekable file for repeated plays, including concurrent range reads.
        if not re.fullmatch(r"[0-9a-f]{32}", version):
            raise KeyError("Unknown version")
        cache = self.store.path.with_suffix(self.store.path.suffix + ".mixes")
        cache.mkdir(parents=True, exist_ok=True, mode=0o700)
        target = cache / f"v1-{version}-{solo or 0}.mp3"
        lock = self.mix_locks[hash((version, solo)) % len(self.mix_locks)]
        with lock:
            with self.mix_cache_lock:
                try:
                    stream = target.open("rb")
                except FileNotFoundError:
                    pass
                else:
                    os.utime(stream.fileno(), None)
                    return stream
            with self.work(), tempfile.TemporaryDirectory(dir=cache) as work:
                draft = self.store.read(version)
                song, sources = self.resolve(draft)
                wav, encoded = Path(work) / "mix.wav", Path(work) / "mix.mp3"
                audio.render_preview(song, sources, draft, 0, len(song["bars"])-1, solo, wav)
                subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(wav), "-map_metadata", "-1",
                                "-codec:a", "libmp3lame", "-b:a", "128k", "-write_xing", "1", str(encoded)],
                               check=True)
                with self.mix_cache_lock:
                    stream = encoded.open("rb")
                    encoded.replace(target)
                    # Other processes can evict files while we scan the
                    # cache. Already-open readers keep their file on Linux.
                    entries = []
                    for path in cache.glob("v1-*.mp3"):
                        try:
                            stat = path.stat()
                        except FileNotFoundError:
                            continue
                        entries.append((stat.st_mtime_ns, path, stat.st_size))
                    size = sum(length for _, _, length in entries)
                    for _, old, length in sorted(entries):
                        if size <= 256 * 1024 * 1024:
                            break
                        if old != target:
                            old.unlink(missing_ok=True)
                            size -= length
                    return stream

    def search(self, query, song=None, favorites=False):
        terms = normalized(query).split()
        rows = []
        for entry in self.catalog():
            key = entry["id"]
            if (song and key != song) or (favorites and not entry["favorite"]):
                continue
            try:
                stamp = entry["revision"]
                with self.index_lock:
                    cached = self.section_cache.get(key)
                    if not cached or cached[0] != stamp:
                        index = []
                        sections = (self.finished.sections(key, self.finished.stamp(key))["sections"] if entry.get("playlist")
                                    else audio.section_index(self.zone, key))
                        for s in sections:
                            result = dict(song=key, title=entry["title"], artist=entry.get("artist", ""),
                                          id=s["id"], label=s["label"], text=s["text"], startBar=s["startBar"],
                                          endBar=s["endBar"], playlist=entry.get("playlist", False))
                            index.append((normalized(" ".join(result[k] for k in ("title", "artist", "label", "text"))), result))
                        self.section_cache[key] = (stamp, index)
                    index = self.section_cache[key][1]
            except (FileNotFoundError, ValueError):
                continue
            for search_text, result in index:
                if all(term in search_text for term in terms):
                    rows.append(dict(result, label=censor_text(result["label"]), text=censor_text(result["text"])))
        return rows


class Handler(BaseHTTPRequestHandler):
    def send_body(self, status, body, kind, **headers):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in headers.items():
            self.send_header(k, str(v))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, value, status=200):
        self.send_body(status, json.dumps(value, ensure_ascii=False, allow_nan=False,
                                         separators=(",", ":")).encode(), "application/json; charset=utf-8")

    def wav(self, render, *args, **headers):
        with tempfile.TemporaryDirectory(prefix="builder-preview-") as work:
            path = Path(work) / "preview.wav"
            with self.server.app.work():
                render(*args, path)
            with path.open("rb") as stream:
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(path.stat().st_size))
                self.send_header("Cache-Control", "no-store")
                for key, val in headers.items():
                    self.send_header(key, str(val))
                self.end_headers()
                if self.command != "HEAD":
                    shutil.copyfileobj(stream, self.wfile)

    def mp3(self, source):
        with source as stream:
            size = os.fstat(stream.fileno()).st_size
            start, stop = 0, size
            requested = self.headers.get("Range")
            if requested:
                match = re.fullmatch(r"bytes=(\d*)-(\d*)", requested.strip())
                valid = bool(match and any(match.groups()))
                if valid:
                    lo, hi = match.groups()
                    if lo:
                        start = int(lo)
                        stop = min(size, int(hi) + 1) if hi else size
                    else:
                        start = max(0, size - int(hi))
                    valid = 0 <= start < stop <= size
                if not valid:
                    return self.send_body(416, b"", "audio/mpeg",
                                          **{"Content-Range": f"bytes */{size}", "Accept-Ranges": "bytes"})
            self.send_response(206 if requested else 200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(stop - start))
            self.send_header("Cache-Control", "private, max-age=31536000, immutable")
            if requested:
                self.send_header("Content-Range", f"bytes {start}-{stop-1}/{size}")
            self.end_headers()
            if self.command == "HEAD":
                return
            stream.seek(start)
            remaining = stop - start
            while remaining:
                data = stream.read(min(128 * 1024, remaining))
                if not data:
                    break
                self.wfile.write(data)
                remaining -= len(data)

    def get(self, route, args):
        app = self.server.app
        if route == "api/performance-controls":
            return self.json(CONTROLS)
        if route == "api/voice-presets":
            return self.json([dict(id=key, label=v.label, source=v.source, engine=v.engine)
                              for key, v in SOUNDS.items()])
        if route == "api/songs":
            return self.json(app.fun_catalog() if args.get("sort") == "fun" else app.catalog())
        if route.startswith("api/songs/"):
            version = args.get("version")
            song = app.source(route.removeprefix("api/songs/"), args.get("arrangement"),
                              app.saved_sources(version, audio=False) if version else None, original_parts=True)
            public = {k: v for k, v in song.items() if not k.startswith("_")}
            if not version:
                public["blankPreview"] = app.prepared.audio_url(song,{})
            public["matchSections"] = [s for s in match_sections(song) if "passageKind" in s]
            analysis = annotate_sections(song)
            public["sections"] = [dict(s, lyricAnalysis=analysis[s["id"]]) for s in song["sections"]]
            return self.json(_censor_public_song(public))
        if route.startswith("api/prepared-audio/"):
            filename = route.removeprefix("api/prepared-audio/")
            if not re.fullmatch(r"[a-f0-9]{64}\.mp3",filename):
                raise KeyError("Unknown preview")
            return self.mp3((app.prepared.folder / filename).open("rb"))
        if route == "api/sections":
            return self.json(app.search(args.get("q", ""), args.get("song"), args.get("favorites") == "1"))
        if route == "api/versions":
            return self.json(app.store.list_versions(args.get("song")))
        if route.startswith("api/versions/"):
            version, _, view = route.removeprefix("api/versions/").partition("/")
            if view == "mix.mp3":
                solo = number(int(args["solo"]), 1, 3, "Solo mic", integer=True) if "solo" in args else None
                return self.mp3(app.open_saved_mix(version,solo))
            if view == "lyrics":
                return self.json(app.saved_lyrics(version))
            if view:
                raise KeyError("Unknown version view")
            return self.json(app.store.read(version))
        if route == "api/original-part":
            version = args.get("version")
            song = app.source(args["song"], args.get("arrangement"), app.saved_sources(version) if version else None,
                              original_parts=True)
            first = number(int(args["first"]), 0, len(song["bars"]) - 2, "First bar", integer=True)
            release = number(int(args.get("releaseMs", "0")), 0, 500, "MIDI release", integer=True)
            return self.wav(partial(audio.render_original_part, release_ms=release),
                            song, args["kind"], args["part"], first)
        if route == "api/phrase":
            snapshots = app.saved_sources(args["version"], audio=True) if args.get("version") else {}
            song = app.source(args["song"], args.get("arrangement"), snapshots)
            section = section_index(song).get(args["section"])
            if not section:
                raise ValueError("Unknown lyric section")
            renderer = audio.render_source_phrase if args.get("monitor") == "guide" else audio.render_phrase
            return self.wav(renderer, song, args["section"], args["voice"],
                            **{"X-Phrase-Start": section["start"]})
        filename = route or "index.html"
        if "/" in filename or filename.startswith(".") or filename.endswith((".py", ".db")):
            raise KeyError("Unknown route")
        static = self.server.static / filename
        mime = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript",
                ".svg": "image/svg+xml"}.get(static.suffix)
        if not mime or not static.is_file():
            raise KeyError("Unknown page")
        self.send_body(200, static.read_bytes(), mime)

    def post(self, route, data):
        app = self.server.app
        if route == "api/section-reviews":
            song = app.source(data["song"])
            section = next((s for s in song["sections"] if s["id"] == data["section"]), None)
            if not section:
                raise ValueError("Unknown lyric section")
            if data.get("reset") is True:
                tags = None
            else:
                tags = {}
                for key in ("mood", "themes"):
                    if key not in data:
                        continue
                    value = data[key]
                    if not isinstance(value, list) or len(value) > 24 or not all(
                            isinstance(v, str) and 0 < len(v.strip()) <= 64 for v in value):
                        raise ValueError("Use short mood and theme labels")
                    tags[key] = list(dict.fromkeys(v.strip().casefold() for v in value))
                if not tags:
                    raise ValueError("Choose moods or themes to review")
            app.store.review(song["id"], section, tags)
            reviewed = app.source(song["id"], song["arrangement"])
            return self.json({**(tags or {}), "lyricAnalysis": annotate_sections(reviewed)[section["id"]]})
        if route == "api/fun-rating":
            app.check_song(data["song"])
            rating = data["rating"]
            if rating is not None:
                number(rating, 1, 5, "Fun rating", integer=True)
            app.store.set_fun_rating(data["song"], rating)
            return self.json({"song": data["song"], "rating": rating})
        if route == "api/favorites":
            app.check_song(data["song"])
            if type(data["favorite"]) is not bool:
                raise ValueError("Choose whether this is a top song")
            app.store.favorite(data["song"], data["favorite"])
            return self.json({"favorite": data["favorite"]})
        if route == "api/chant-match":
            target = app.source(data["song"], data.get("arrangement"))
            if data.get("leadRevision", target["revision"]) != target["revision"]:
                raise StaleSource("The lead recording was updated. Reopen it to find chant matches.")
            draft = app.chant_match(target)
            return self.json(dict(draft, previewAudio=app.prepared.audio_url(target, draft)) if draft else None)
        if route in ("api/rhythm-candidates", "api/rhythm-draft"):
            target = app.source(data["song"], data.get("arrangement"))
            if data.get("leadRevision") is not None and data["leadRevision"] != target["revision"]:
                raise StaleSource("The lead recording was updated. Reopen it to find rhythm matches.")
            instrument = data.get("instrument") or None
            if instrument is not None and instrument not in [p["id"] for p in target["parts"]]:
                raise ValueError("Choose a pitched instrument from this arrangement")
            bars = len(target["bars"]) - 1
            first = number(data.get("firstBar", 0), 0, bars - 1, "First bar", integer=True)
            end = number(data.get("endBar", bars), first + 1, bars, "End bar", integer=True)
            mic = data.get("mic")
            if mic is not None:
                from song_builder_arrange import mic_reference
                number(mic, 1, 3, "Mic", integer=True)
                if not any(p["notes"] for p in target["parts"]):
                    if route == "api/rhythm-candidates":
                        return self.json([])
                    raise ValueError("No pitched parts for this mic.")
                ids, pace = mic_reference(target, mic)
                selected = data.get("instruments", list(ids))
                allowed = {p["id"] for p in target["parts"]}
                if not isinstance(selected, list) or not selected or any(type(i) is not str or i not in allowed for i in selected):
                    raise ValueError("Select instruments assigned to this mic")
                # Instrument order on the timeline can differ from the carrier
                # group's order. The same audible group shares its prepared rank.
                instrument = (ids if set(selected) == set(ids) else tuple(sorted(set(selected))), pace)
            if route == "api/rhythm-candidates":
                prefer = data.get("preferChants", True)
                if type(prefer) is not bool:
                    raise ValueError("Expected a boolean chant preference")
                return self.json(app.rhythm_candidates(target, instrument=instrument, first=first, end=end,
                                                       prefer_chants=prefer))
            with app.work():
                donor = app.source(data["donor"])
                if data.get("donorRevision") is not None and data["donorRevision"] != donor["revision"]:
                    raise StaleSource("The source recording was updated. Find rhythm matches again.")
                if mic is not None:
                    if donor["id"] == target["id"]:
                        raise ValueError("Choose a different vocal recording.")
                    parts = app.match_lane(target, donor, mic, instrument, first, end)
                    return self.json(dict(song=target["id"], arrangement=target["arrangement"], parts=parts,
                                          sourceRevisions={target["id"]:target["revision"], donor["id"]:donor["revision"]},
                                          name=donor["title"] + " · Mic " + str(mic)))
                return self.json(app.rhythm_draft(target, donor, data.get("sequence", "loop"), instrument, first, end))
        if route == "api/matches":
            song = app.source(data["song"], data.get("arrangement"))
            preferences = data.get("preferences", {})
            if not isinstance(preferences, dict):
                raise ValueError("Invalid match preferences")
            options = app.same_song_matches(song,preferences)
            return self.json([dict(o,previewAudio=app.prepared.audio_url(song,o)) for o in options])
        if route == "api/versions":
            lead, sources = app.resolve(data)
            name = data.get("name", "").strip()
            if not 1 <= len(name) <= 200:
                raise ValueError("Give the version a name of up to 200 characters")
            return self.json(app.store.save({**data, "song": lead["id"], "arrangement": lead["arrangement"],
                                             "name": name}, sources), 201)
        if route == "api/audition-score":
            return self.json(app.audition_score(data["draft"], data["first"], data["end"]))
        if route in ("api/preview", "api/lyrics", "api/mic-preview"):
            draft = data["draft"]
            if route == "api/lyrics":
                return self.json(app.chart_lyrics(draft))
            song, sources = app.resolve(draft)
            if route == "api/mic-preview":
                mic = number(data.get("mic"), 1, 3, "Mic", integer=True)
                bar = number(data.get("bar"), 0, len(song["bars"])-2, "Bar", integer=True)
                return self.wav(render_mic_preview, song, sources, draft, mic, bar)
            limit = len(song["bars"]) - 1
            first = number(data.get("first", 0), 0, limit - 1, "Start bar", integer=True)
            end = number(data.get("end", limit), first + 1, limit, "End bar", integer=True)
            solo = data.get("solo")
            if solo is not None:
                number(solo, 1, 3, "Solo mic", integer=True)
            return self.wav(audio.render_preview, song, sources, draft, first, end, solo)
        raise KeyError("Unknown route")

    def dispatch(self, method):
        url = urlsplit(self.path)
        route = url.path.lstrip("/")
        try:
            if method in ("GET", "HEAD"):
                return self.get(route, {k: v[-1] for k, v in parse_qs(url.query).items()})
            origin = self.headers.get("Origin")
            if (origin is not None and origin not in self.server.origins) or self.headers.get_content_type() != "application/json":
                return self.json({"error": "Send JSON from this builder's origin"}, 403)
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 4 * 1024 * 1024:
                raise ValueError("Invalid draft size")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("Expected an object")
            self.post(route, data)
        except (BrokenPipeError, ConnectionResetError):
            return
        except KeyError as exc:
            self.json({"error": str(exc.args[0])}, 404)
        except StaleSource as exc:
            self.json({"error": str(exc)}, 409)
        except (ValueError, TypeError, AttributeError, FileNotFoundError) as exc:
            self.json({"error": str(exc)}, 400)
        except TimeoutError as exc:
            self.json({"error": str(exc)}, 503)
        except sqlite3.OperationalError as exc:
            if (getattr(exc, "sqlite_errorcode", 0) & 255) in (sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_BUSY):
                self.json({"error": "The library is finishing a write. Try again in a moment."}, 503)
            else:
                traceback.print_exc()
                self.json({"error": "Could not read the builder database."}, 500)
        except Exception:
            traceback.print_exc()
            self.json({"error": "Could not process this song. See the builder service log."}, 500)

    def do_HEAD(self):
        self.dispatch("HEAD")

    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zone", type=Path, required=True)
    parser.add_argument("--db", type=Path, default=database_path())
    parser.add_argument("--port", type=int, default=8769)
    parser.add_argument("--origin", action="append", default=[])
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.app = Builder(args.zone, args.db)
        server.static = Path(__file__).resolve().parents[1] / "midi-zone/builder"
        server.origins = set(args.origin) | {f"http://127.0.0.1:{server.server_port}", f"http://localhost:{server.server_port}"}
        print(server.server_port, flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
