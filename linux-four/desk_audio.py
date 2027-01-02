"""Bindings for the single-library desk, using the installed runtime's media and workers."""
import ctypes as C
import hashlib
import json
import logging
from functools import lru_cache
import os
from pathlib import Path
import subprocess
import weakref

import numpy as np
from clip_clock import native_grid

from backing_midi import SCORE as BACKING_MIDI
from backing_loops import PRESETS, family_key
from song_voice_presets import LIVE_VOICES, SOUNDS
from desk_catalog import DeskCatalog, model_part, track_part
from midi_catalog import current_song, exempt
from carrier import prepare_score
from midi_versions import VERSIONS, arrangements
from vocoder_bass import PARTS
import lead_pitch
from song_key import key_timeline, vocal_key_source, vocal_scale_mask
from audio import Audio, BUILD, DATA, MEDIA, ROOT, D, F, FP, Hop, I, IDS, L, P, S, SP, U, decode


@lru_cache(maxsize=128)
def midi_digest(path, size, modified):
    return hashlib.sha256(path.read_bytes()).hexdigest()[:24]


class TalParameter(C.Structure):
    _fields_ = [("id", U), ("steps", I), ("flags", I), ("initial", F), ("name", C.c_char * 128)]


def harmony_chart(song):
    """The written harmonies above the singer of the main lyrics."""
    if song.get("lyricPart") and "backingHarmonyByLead" in song:
        return song["backingHarmonyByLead"].get(song["lyricPart"], ())
    return song.get("backingHarmonyMs", ())


class PrebuiltRecording:
    """Thread-safe native Recording handle built off the GTK thread for zero-copy instant staging."""

    def __init__(self, handle, frames: int, stem_metas: list[dict], free_fn):
        self.handle = handle
        self.frames = int(frames)
        self.stem_metas = list(stem_metas)
        self._free_fn = free_fn
        self._finalizer = weakref.finalize(self, free_fn, handle) if handle else None

    @property
    def seconds(self) -> float:
        return self.frames / 48000.0

    def release(self):
        if self._finalizer is not None and self._finalizer.alive:
            self._finalizer()
        self.handle = None


class DeskAudio(Audio):
    def tal_parameters(self, lane):
        count = self.call("tal_count", lane)
        params = []
        for i in range(count):
            ptr = self.call("tal_info", lane, i)
            if ptr:
                params.append(ptr.contents)
        return params

    def __init__(self, *, archive_export=False):
        self.archive_export = archive_export
        self.zone = DeskCatalog(os.environ.get("KARAOKE_MIDI_ZONE", DATA / "tracks/midi-zone"))
        self.model_scores = {}
        engine = os.environ.get("KARAOKE_DESK_ENGINE")
        if not engine:
            build = Path(__file__).resolve().parents[1] / "scripts/build-engine.sh"
            engine = subprocess.check_output([build, BUILD], text=True).strip()
        self.lib = C.CDLL(engine)
        # Bind the extended clock API. The library also exports the original
        # nine-field ABI for previously installed native clients.
        self.lib.desk_stage_clock = self.lib.desk_stage_clock_with_vocals
        self.lib.desk_pane_clock = self.lib.desk_pane_clock_with_vocals
        strings = C.POINTER(S)
        hop = C.POINTER(Hop)
        specs = {
            "new": (P, ()),
            "free": (None, (P,)),
            "open": (S, (P,)),
            "ports": (strings, (P, I)),
            "ports_free": (None, (strings,)),
            "route": (I, (P, I, I, S)),
            "status": (I, (P, I)),
            "note": (None, (P, S, D, D, I)),
            "score": (None, (P, S, D, SP, I)),
            "backing_score_with_melody": (None, (P, S, S, S, C.POINTER(I), I, D, D, D, C.POINTER(D), I, D, I, I, FP, C.POINTER(I), I)),
            "builder_plugin": (I, (P, I, I)),
            "register_voice_preset": (None, (P, I, C.POINTER(D))),
            "builder_score_voiced": (None, (P, S, C.POINTER(D), I, C.POINTER(D), I, C.POINTER(D), D, C.POINTER(D), I)),
            "builder_score": (None, (P, S, C.POINTER(D), I, C.POINTER(D), I, D, C.POINTER(D), I)),
            "score_voice": (None, (P, S, I, S, C.POINTER(I), I)),
            "score_variant": (None, (P, S, I, S)),
            "midi_version": (None, (P, I, I)),
            "bass_note": (None, (P, S, D, D, I)),
            "lead_note": (None, (P, S, D, D, I)),
            "score_unison": (None, (P, S, F)),
            "stereo_width": (None, (P, I, F)),
            "rubber_chord": (None, (P, I, I, I, I, I, I, I)),
            "tal_source_level": (None, (P, I, F)),
            "voice_meter": (None, (P, I, FP, FP)),
            "glide": (None, (P, I, F)),
            "lead_level": (None, (P, I, F)),
            "score_gains": (None, (P, S, FP)),
            "score_dips": (None, (P, S, C.POINTER(D), I)),
            "score_guide": (None, (P, S, FP, I)),
            "sample": (None, (P, I, FP, I)),
            "tal_count": (I, (P, I)),
            "tal_info": (C.POINTER(TalParameter), (P, I, I)),
            "tal_display": (S, (P, I, I, F)),
            "tal_set": (None, (P, I, I, F)),
            "tal_tail": (None, (P, I, F)),
            "mic_envelope": (I, (P, I, S, C.POINTER(D), I)),
            "instrument": (I, (P, I, S)),
            "instrument_count": (I, (P, I)),
            "instrument_info": (C.POINTER(TalParameter), (P, I, I)),
            "instrument_set": (None, (P, I, I, F)),
            "plugin": (I, (P, I, S, I)),
            "plugin_state": (I, (P, I)),
            "plugin_play": (None, (P, I)),
            "plugin_message": (S, (P, I)),
            "plugin_missed": (I, (P, I)),
            "plugin_realtime": (I, (P, I)),
            "plugin_count": (I, (P, I)),
            "plugin_info": (C.POINTER(TalParameter), (P, I, I)),
            "plugin_display": (S, (P, I, I, F)),
            "plugin_value": (F, (P, I, I, S)),
            "plugin_set": (None, (P, I, I, F)),
            "chorale_ready": (I, (P, I)),
            "tal_ready": (I, (P, I)),
            "has_carrier": (I, (P, S)),
            "mic_dynamics": (None, (P, I, F, F)),
            "song_gate": (None, (P, I, F)),
            "pitch_shift": (None, (P, I, I, I, I)),
            "harmony_mix": (None, (P, I, F, F, F)),
            "mic_setting": (I, (P, I, S, F)),
            "mic_tone": (None, (P, I, F, F, F, F, I, U, I)),
            "live_vocals": (None, (P, I, F, I, U)),
            "config": (None, (P, I, I, S, I, I, FP)),
            "live": (None, (P, I, I)),
            "harmony_register": (None, (P, I, I)),
            "vocoder_shape": (None, (P, I, F, F, I)),
            "vocoder": (None, (P, I, F, F, F, F)),
            "real_vocoder": (None, (P, I, F, F, F, F, F, F, I)),
            "reverb": (None, (P, I, F)),
            "hear": (I, (P, I, I)),
            "hearing": (I, (P, I)),
            "peak": (F, (P, I)),
            "backing_volume": (None, (P, F)),
            "master_volume": (None, (P, F)),
            "output_peak": (F, (P,)),
            "backing_stem_mutes": (None, (P, U)),
            "stage_backing_stem": (I, (P, SP, I, I)),
            "stage_stem_partials": (I, (P, I, S)),
            "stage_stem_midi": (I, (P, I, C.POINTER(D), C.POINTER(D), C.POINTER(I), FP, I)),
            "stem_mode": (None, (P, I, I, I)),
            "stem_params": (None, (P, I, FP, I)),
            "stem_xy": (None, (P, I, F, F, F)),
            "stem_gain": (None, (P, I, F)),
            "stem_reset_all": (None, (P,)),
            "studio_mics": (None, (P, I)),
            "backing_peak": (F, (P,)),
            "mic_volume": (None, (P, I, F)),
            "mic_mute": (None, (P, I, I)),
            "mic_gain": (None, (P, I, F)),
            "mic_base_gain": (None, (P, I, F)),
            "mic_auto_level": (None, (P, I, I)),
            "mic_gain_now": (F, (P, I)),
            "mic_follow": (None, (P, I, I)),
            "words": (I, (P, I, C.POINTER(D), C.POINTER(I), I, C.POINTER(S), FP, FP)),
            "dj": (None, (P, I, F)),
            "drum_param": (None, (P, I, F)),
            "drum_hits": (None, (P, C.POINTER(L), C.POINTER(C.c_uint8), FP, I)),
            "master": (None, (P, F, I)),
            "buffer": (None, (P, I)),
            "collect": (None, (P,)),
            "character": (None, (P, I, U)),
            "take": (I, (P, I, hop)),
            "put": (I, (P, I, hop)),
            "wet": (I, (P, I)),
            "misses": (I, (P, I)),
            "render": (None, (P, C.POINTER(FP), FP, FP, U)),
            "render_stems": (None, (P, C.POINTER(FP), FP, FP, FP, U)),
            "tune_recording_at": (None, (SP, I, U, F)),
            "test_lanes": (None, (P, U)),
            "test_level": (None, (P, I, F)),
            "mute_lanes": (None, (P, U)),
            "stage_backing_enabled": (None, (P, I)),
            "export_notes": (I, (P, S, I, C.POINTER(I), I)),
            "stage_backing_mix": (None, (P, I, I)),
            "stage_carrier_backing": (None, (P, I)),
            "backing_enabled": (None, (P, I)),
            "active_lane": (None, (P, I)),
            "stage_lane": (None, (P, I)),
            "test_source": (
                None,
                (P, I, SP, I, I, C.POINTER(D), C.POINTER(D), I, C.POINTER(D), I),
            ),
            "tempo": (None, (P, D)),
            "carrier_clock": (None, (P, I, I, D)),
            "score_grid": (None, (P, S, D, D, C.POINTER(D), I)),
            "transport": (None, (P, I, L)),
            "record": (None, (P, I)),
            "recording": (U, (P,)),
            "record_lost": (U, (P,)),
            "overdub": (None, (P, I, SP, I, D, F)),
            "overdub_lanes": (None, (P, U, U, I)),
            "record_read": (U, (P, FP, U, C.POINTER(U), C.POINTER(D))),
            "playing": (I, (P,)),
            "prepare": (L, (P, SP, I, SP, I, I, I, I, D, I, I)),
            "prepare_recording": (L, (P, P, I, I, I, D, I, I)),
            "stage_clock": (None, (P, C.POINTER(D), C.POINTER(D), I, S, C.POINTER(I), I, C.POINTER(I), I, FP, I)),
            "pane_clock": (None, (P, I, D, *2 * (C.POINTER(D), C.POINTER(D), I, S, C.POINTER(I), I, C.POINTER(I), I, FP, I))),
            "launch_at": (I, (P, L, L)),
            "launch": (I, (P, L)),
            "cancel": (None, (P,)),
            "active": (I, (P,)),
            "clock": (L, (P,)),
            "stage_open": (I, (P, S)),
            "stage_close": (None, (P,)),
            "stage_pump": (None, (P,)),
            "stage_frame": (None, (P, P)),
            "stage_marks": (I, (P, P, I)),
            "stage_restart": (None, (P, I)),
            "stage_page": (None, (P, I, C.POINTER(D), I, C.POINTER(D), I)),
            "stage_study": (I, (SP, L, C.POINTER(D), I, C.POINTER(D), C.POINTER(D), I)),
            "track": (L, (P, SP, I, SP, I, I, I, I, D)),
        }
        carrier = (*specs["builder_score_voiced"][1], C.POINTER(D), I)
        specs["builder_score_carrier"] = (None, carrier)
        specs["builder_score_shaped"] = (None, (*carrier, C.POINTER(D), I))
        for name, (result, args) in specs.items():
            if name in ("builder_score_carrier", "builder_score_shaped") and not hasattr(self.lib, "desk_" + name):
                continue
            f = getattr(self.lib, "desk_" + name)
            f.restype, f.argtypes = result, args
        self._build_recording_fn = self.lib.desk_build_recording
        self._build_recording_fn.restype = P
        self._build_recording_fn.argtypes = (SP, I, SP, I)
        self._recording_add_stem_fn = self.lib.desk_recording_add_stem
        self._recording_add_stem_fn.restype = I
        self._recording_add_stem_fn.argtypes = (P, SP, I, I, S)
        self._free_recording_fn = self.lib.desk_free_recording
        self._free_recording_fn.restype = None
        self._free_recording_fn.argtypes = (P,)
        self.ptr = self.lib.desk_new()
        self._free_engine = weakref.finalize(self, self.lib.desk_free, self.ptr)
        for voice, key in LIVE_VOICES.items():
            self.call("register_voice_preset", voice, (D * 16)(*SOUNDS[key].parameters()))
        self.opened = False
        self.imported = set()
        self.backing_ids = {}
        self.version_labels = {}
        self.voice_slots = {}
        self.voice_bindings = {}
        self.version_ids = {}
        self.catalog_loops = {}
        self.written = set()
        self.duets = set()

    def close(self):
        self._free_engine()
        self.ptr = None

    def resources(self):
        self.load_catalog_scores(BUILD / "sounds", MEDIA / "sounds")
        dry_preview = ROOT / "assets/voice-check.flac"
        if dry_preview.is_file():
            self.add_sample(0, dry_preview)
        for slot, ident in enumerate(IDS, 1):
            if ident == "homer":
                preview = Path(__file__).with_name("homer-preview.flac")
                if preview.is_file():
                    self.add_sample(slot, preview)
                    continue
            stem = "cookie-monster" if ident == "cookie" else ident
            path = DATA / "tracks/voice-transform/characters" / (stem + "-freestyle.wav")
            if path.is_file():
                self.add_sample(slot, path)

    def load_catalog_scores(self, prepared, bundled):
        def catalog(directory):
            path = directory / "scores.json"
            return json.loads(path.read_text()) if path.is_file() else {}

        local, shipped = catalog(prepared), catalog(bundled)
        loops = Path(__file__).with_name("carrier-loops.json")
        authored = json.loads(loops.read_text()) if loops.is_file() else {}
        self.written.update(authored)
        for name, loop in authored.items():
            self.load_carrier_loop(name, loop)
        for path in Path(__file__).with_name("vocoder-scores").glob("*.json"):
            name = path.stem
            self.written.add(name)
            part = json.loads(path.read_text())
            key = name.encode()
            for field, method in (("notes", "note"), ("bass", "bass_note")):
                for start, end, pitch in part[field]:
                    self.call(method, key, start / 1000, end / 1000, pitch)
            self.call("score", key, part["loop"], None, 0)
            bars = PRESETS.get(name.removesuffix(" - Ah"), {}).get("downbeats", [])
            self.call("score_grid", key, part["bpm"], part["beatZero"], (D * len(bars))(*bars), len(bars))
        for name in shipped.keys() | local.keys():
            # Retain a short catalog loop superseded by a full written arrangement.
            alias = name + " / original loop" if name in self.written else name
            key = alias.encode()
            if alias != name:
                self.catalog_loops[name] = alias
            if " / " in name:
                self.duets.add(name)
            entries = (local.get(name, {}), shipped.get(name, {}))
            score = next((entry for entry in entries if entry.get("events")), None)
            if score:
                events = score["events"]
                for i, (start, notes) in enumerate(events):
                    end = events[i + 1][0] if i + 1 < len(events) else score["duration"]
                    for note in notes:
                        self.call("note", key, start, end, note)
                self.call("score", key, score["duration"], None, 0)
                if alias == name:
                    self.load_bass_part(name, score["duration"])
                continue

            # Older libraries sometimes keep only an eight-second audio reference.
            # The engine transcribes it here and retains just its note changes.
            for directory, entry in zip((prepared, bundled), entries):
                clip = entry.get("audio")
                if not clip:
                    continue
                reference = directory / clip
                if not reference.is_file():
                    reference = bundled / clip
                if reference.is_file():
                    pcm = decode(reference, 2, seconds=8)
                    self.call("score", key, len(pcm) / 96000, pcm.ctypes.data_as(SP), len(pcm))
                    if alias == name:
                        self.load_bass_part(name, len(pcm) / 96000)
                    break

    def load_bass_part(self, name, duration, *, recording=False):
        pattern = PARTS.get(name)
        if not pattern:
            return
        key = name.encode()
        for start, end, pitch in pattern.excerpt(duration):
            self.call("bass_note", key, start, end, pitch)
        if not recording:
            # Some lyric editions run at a different tempo from the carrier excerpt.
            self.call("score_grid", key, pattern.bpm, 0, None, 0)

    def load_carrier_loop(self, name, loop):
        key = name.encode()
        if not loop.get("bpm") or loop["bpm"] <= 0 or not loop.get("ticksPerBeat") or loop["ticksPerBeat"] <= 0:
            raise ValueError(f"Invalid carrier loop tempo in {name}")
        length = loop["lengthTicks"]
        if length <= 0:
            raise ValueError(f"Invalid carrier loop length in {name}")
        tick = 60 / (loop["bpm"] * loop["ticksPerBeat"])
        bar = 4 * loop["ticksPerBeat"]
        sections = [(0, length, 0)]
        if "sections" in loop:
            sections = [(first * bar, stop * bar, transpose) for first, stop, transpose in loop["sections"]]
        gains = (F * 128)(*([1.] * 128))
        for first, stop, transpose in sections:
            for base in range(first, stop, length):
                for start, end, pitch in loop["notes"]:
                    if base + start < stop:
                        self.call("note", key, (base + start) * tick, min(base + end, stop) * tick,
                                  pitch + transpose)
            for pitch, gain in loop["gains"].items():
                slot = int(pitch) + transpose
                if 0 <= slot < 128:
                    gains[slot] = gain
        if "leadFile" in loop:
            for start, end, pitch in json.loads(Path(__file__).with_name(loop["leadFile"]).read_text()):
                self.call("lead_note", key, start * tick, end * tick, pitch)
        self.call("score_unison", key, loop.get("unison", 0))
        self.call("score_gains", key, gains)
        self.call("score", key, 0 if "sections" in loop else length * tick, None, 0)
        # The riff starts on album bar zero, including in cuts starting on an odd bar.
        self.call("score_grid", key, loop["bpm"], 0, None, 0)

    def import_scores(self, songs):
        # A full recording score may coexist with a legacy four-bar audition.
        scores = {}
        for key, song in songs.items():
            if song.get("score"):
                score_id = song.get("scoreId", key)
                # Practice cuts can carry local test-singing notes but share
                # their full recording's vocoder score and measured tempo map.
                if key == score_id or score_id not in scores:
                    scores[score_id] = song
        previous = self.imported.copy()
        for key in scores.keys() - previous:
            score = scores[key]["score"]
            if "bassNotesMs" in score:
                for start, end, pitch in score["bassNotesMs"]:
                    self.call("bass_note", key.encode(), start / 1000, end / 1000, pitch)
            else:
                self.load_bass_part(key, score["duration"], recording=True)
        super().import_scores(scores)
        for key in self.imported - previous:
            song = scores[key]
            bars, grid_size = native_grid(song)
            self.call("score_grid", key.encode(), song["bpm"], song.get("beat_zero", 0),
                      (D * len(bars))(*bars), grid_size)

        # Each recorded cut can have a different backing, including cuts whose
        # written vocal line lives on an album MIDI clock.
        for key, song in songs.items():
            backing = song.get("carrierBacking")
            if not backing or not backing.is_file():
                continue
            if not self.archive_export and self.zone.entries and not current_song(song) and not exempt(song):
                # Until a matching model is bound, this source has no pitched carrier.
                self.backing_ids[key] = song["backingScoreId"] = ""
                self.version_labels[key] = {"all": "No matching MIDI"}
                continue
            part = prepare_score(backing)
            original = song.get("scoreId", key)
            local = song.get("score", {})
            keep_written = (key in self.written or "scoreId" in song or "scoreFile" in song
                            or (not local.get("transcription")
                                and any(len(pitches) > 1 for _, pitches in local.get("events", ()))))
            layers = arrangements(backing, part)
            song["backingScoreId"] = self.load_arrangements(key, song, original, part, layers,
                                                            keep_written, family_key(song))
            for duet in self.duets:
                if duet.startswith(key + " / "):
                    self.load_arrangements(duet, song, duet, part, layers, True, "")

        for key, song in songs.items():
            if song.get("vocalLeads"):
                base = self.bind_vocal_leads(song, self.backing_ids.get(key))
                self.backing_ids[key] = song["backingScoreId"] = base

    def bind_vocal_leads(self, song, base):
        leads = song.get("vocalLeads")
        if not leads:
            return base
        if not base:
            empty = dict(notes=[], source="vocal parts", duration=song["end"])
            base = self.load_backing_score(
                song["id"] + " / vocal parts", song, "", empty, False, family_key(song), corrections=False
            )
        if self.voice_bindings.get(base) is leads:
            return base
        for ident, part in leads.items():
            slot = self.voice_slots.setdefault(ident, -len(self.voice_slots) - 1)
            notes = [note[:3] for note in part["notes"]]
            source = dict(notes=notes, source=ident, duration=song["end"])
            key = self.load_backing_score(
                song["id"] + " / voice " + ident,
                song,
                "",
                source,
                False,
                family_key(song),
                corrections=False,
            )
            chart = song.get("backingHarmonyByLead", {}).get(ident, [])
            if ident == next(iter(leads)) and not chart:
                chart = song.get("backingHarmonyMs", [])
            rows = [
                n for a, b, chord in chart for n in [a, b, *chord[:4], *([128] * max(0, 4 - len(chord)))]
            ]
            self.call(
                "score_voice", base.encode(), slot, key.encode(), (I * len(rows))(*rows), len(rows) // 6
            )
        self.voice_bindings[base] = leads
        return base

    def model_score(self, song, reference):
        source, offset, duration, versions = reference
        backing = song.get("carrierBacking")
        local = {}
        if song.get("playlist"):
            backing = song["bed"]
            local["all"] = song.get("midi", backing.with_name("all-parts.mid"))
            if song.get("guide"):
                local["melody"] = backing.with_name("vocals.mid")
        if backing and backing.name in ("backing.wav", "backing.wv"):
            local["backing-only"] = backing.with_name(BACKING_MIDI)
        for mode, path in local.items():
            try:
                st = path.stat()
                digest = midi_digest(path, st.st_size, st.st_mtime_ns)
            except FileNotFoundError:
                if mode == "all":
                    raise
                continue
            versions = [*versions, dict(id=mode, asset=digest, label=VERSIONS[mode])]
        assets = tuple((v["id"], v["asset"]) for v in versions)
        signature = (source, offset, duration, assets, song["bpm"], song.get("beat_zero", 0), tuple(song.get("downbeats", ())), tuple(song.get("eighths", ())))
        if signature in self.model_scores:
            main, key = self.model_scores[signature]
            return self.bind_vocal_leads(song, main), key
        if not versions:
            raise ValueError(f"No playable score versions for {source}")
        set_id = hashlib.sha256(json.dumps(assets).encode()).hexdigest()[:24]
        key = f"{source} / {set_id} at {offset}"
        labels = {}
        main = None
        for i, version in enumerate(versions):
            asset = version["asset"]
            if version["id"] in local:
                # Local scores already start at sample zero of this exact backing.
                try:
                    part = model_part(local[version["id"]], asset, 0, duration)
                    # A valid drum-only transcription has no pitched vocoder notes.
                    if i and not part["notes"]:
                        continue
                except (OSError, EOFError, ValueError, KeyError, IndexError) as exc:
                    logging.warning("Cannot load %s: %s", local[version["id"]], exc)
                    if i:
                        continue
                    raise
            else:
                site = self.zone.finished.disk.library / "Scores" if self.zone.finished.disk else self.zone.site
                part = model_part(site / "assets" / (asset + ".mid"), asset, offset, duration)
            mode = version["id"] if i else "all"
            ident = self.load_backing_score(key, song, "", part, False, family_key(song),
                                            version=mode, corrections=False)
            if i:
                self.call("score_variant", main.encode(), list(VERSIONS).index(mode), ident.encode())
            else:
                main = ident
            labels[mode] = version["label"]
        main = self.bind_vocal_leads(song, main)
        self.version_labels[key] = labels
        self.model_scores[signature] = (main, key)
        return main, key

    def default_model(self, song):
        key = song["id"]
        if song.get("playlist"):
            try:
                main, label_key = self.model_score(song, (key, 0, song["end"], []))
            except (OSError, EOFError, ValueError, KeyError, IndexError) as exc:
                logging.warning("No playable score for %s: %s", key, exc)
                self.backing_ids[key] = song["backingScoreId"] = ""
                self.version_labels[key] = {"all": "MIDI unavailable"}
                return
        elif key in self.zone.defaults and not current_song(song):
            try:
                main, label_key = self.model_score(song, self.zone.defaults[key][1])
            except (OSError, EOFError, ValueError, KeyError, IndexError) as exc:
                logging.warning("No playable score for %s: %s", key, exc)
                self.backing_ids[key] = song["backingScoreId"] = ""
                self.version_labels[key] = {"all": "MIDI unavailable"}
                return
        else:
            return
        self.backing_ids[key] = song["backingScoreId"] = main
        self.version_labels[key] = self.version_labels[label_key]

    def load_arrangements(self, key, song, original, part, layers, authored, family):
        keep = authored and not part.get("rendered")
        focus = part
        if part.get("arrangement"):
            keep = key in ("Around the World", "Doin' It Right - Vocoder") or key in self.duets
            if keep:
                focus = dict(part, notes=[])
        extra = layers.get("extra", [])
        full = dict(focus, notes=focus["notes"] + extra,
                    pan={**layers.get("pan", {}), **focus.get("pan", {})})
        if part.get("completeReview"):
            # The reviewed score already contains the selected instruments on this
            # cut's clock. Loading the old written layer doubles the violin, and
            # loading default extras can reintroduce notes removed in review.
            full = part
            keep = False
        melody = part.get("leadMelody", [])
        combined = dict(full, notes=full["notes"] + melody) if melody else full
        main = self.load_backing_score(key, song, original, combined, keep, family)
        versions = {"all": VERSIONS["all"]}

        def add(mode, score, source, written, label, corrections=False):
            ident = self.load_backing_score(key, song, source, score, written, family,
                                            version=mode, corrections=corrections)
            if self.call("has_carrier", ident.encode()):
                self.call("score_variant", main.encode(), list(VERSIONS).index(mode), ident.encode())
                versions[mode] = label

        loop = self.catalog_loops.get(key, original)
        written = bool(self.call("has_carrier", loop.encode()))
        label = song.get("carrierNotesLabel") if song.get("carrierNotesMs") else None
        if label:
            # The default already includes these cut-relative notes. Give the singer
            # independent access to both the complete accompaniment and the vocal line.
            add("focus", full, original, keep, "Instruments")
            add("extra", dict(part, notes=song["carrierNotesMs"], pan=part.get("backingVocalPan", {})),
                "", False, label)
        elif extra:
            add("focus", focus, original, keep, "Focused part", True)
            add("extra", dict(part, notes=extra, pan=layers.get("pan", {})), "", False,
                layers.get("label", VERSIONS["extra"]))
        solo = melody or part.get("soloMelody", [])
        if solo:
            add("melody", dict(part, notes=solo, pan=part.get("leadPan", {})), "", False, VERSIONS["melody"])
            add("backing", full, original, keep, VERSIONS["backing"], corrections=True)
        archive = self.archive_export or exempt(song) or not current_song(song)
        if archive and part.get("previousAllParts"):
            add("previous", dict(part, **part["previousAllParts"]), original, keep, VERSIONS["previous"])
        if archive and written and (loop != original or full["notes"] or song.get("carrierNotesMs")):
            add("original", dict(part, notes=[]), loop, True, VERSIONS["original"])
        if archive and "earlier" in layers and (layers["earlier"] != full["notes"] or authored != keep):
            add("earlier", dict(part, notes=layers["earlier"], pan={}), original,
                authored and not part.get("rendered"), VERSIONS["earlier"], not label)
        for slot, mode in enumerate(VERSIONS):
            if slot and mode not in versions:
                self.call("score_variant", main.encode(), slot, b"")
        self.version_labels[key] = versions
        return main

    def load_backing_score(self, key, song, original, part, keep_written, family, *,
                           version="all", corrections=True):
        # The clip and every version use their own recording's tempo and splice map.
        extra = song.get("carrierNotesMs", []) if corrections else []
        bars, grid_size = native_grid(song)
        settings = [part["source"], bool(part.get("rendered")), extra, original, family, keep_written,
                    song["bpm"], song.get("beat_zero", 0), bars, song.get("album_bar_offset", 0)]
        glide_line = part.get("leadMelody", []) if version == "all" else []
        settings.extend([version, part["notes"], part.get("pan", {}), glide_line])
        stamp = hashlib.sha256(json.dumps(settings, separators=(",", ":")).encode()).hexdigest()
        ident = f"{key} / backing {stamp}"
        ids = self.backing_ids if version == "all" else self.version_ids
        entry = key if version == "all" else (key, version)
        if ids.get(entry) != ident:
            notes = part["notes"] + extra
            notes = np.ascontiguousarray(notes, dtype=np.int32).reshape(-1, 3)
            glide_notes = np.ascontiguousarray(glide_line, dtype=np.int32).reshape(-1, 3)
            pan = (F * 128)()
            for pitch, position in part.get("pan", {}).items():
                slot = int(pitch)
                if 0 <= slot < 128:
                    pan[slot] = max(-1, min(1, position))
            self.call("backing_score_with_melody", ident.encode(), original.encode(), family.encode(),
                      notes.ctypes.data_as(C.POINTER(I)), len(notes), part["duration"], song["bpm"],
                      song.get("beat_zero", 0), (D * len(bars))(*bars), grid_size,
                      song.get("album_bar_offset", 0), keep_written, original not in self.imported, pan,
                      glide_notes.ctypes.data_as(C.POINTER(I)), len(glide_notes))
            ids[entry] = ident
        return ident

    def tune_recording(self, pcm, mask, ms=40):
        tuned = np.array(pcm, dtype=np.int16, copy=True)
        self.lib.desk_tune_recording_at(tuned.ctypes.data_as(SP), len(tuned), mask, ms)
        return tuned

    def test_source(self, lane, pcm=None, song=None, backing=None):
        if pcm is None or not len(pcm):
            self.call("test_source", lane, None, 0, 0, None, None, 0, None, 0)
            return
        pcm = np.ascontiguousarray(pcm, dtype=np.int16)
        spec = []
        grids = []
        for item in (song, backing):
            spec.extend([item[k] for k in ("start", "end", "bpm")])
            spec.extend([item.get("beat_zero", 0), item.get("cycle", 0), item["loop"]])
            grid, size = native_grid(item)
            grids.append(((D * len(grid))(*grid), size))
        (a, na), (b, nb) = grids
        self.call(
            "test_source",
            lane,
            pcm.ctypes.data_as(SP),
            min(0x7fffffff, len(pcm)),
            song["track"] == backing["track"],
            (D * 12)(*spec),
            a,
            na,
            b,
            nb,
        )

    def prepare_track(self, bed, guide, region):
        start, end = region["start"], region["end"]
        a, b = region.get("vocal_window", (start, end))
        if bed is not None:
            bed = np.ascontiguousarray(bed, dtype=np.int16)
        if guide is not None:
            guide = np.ascontiguousarray(guide, dtype=np.int16)
        cap = 0x7fffffff
        return self.call(
            "prepare",
            bed.ctypes.data_as(SP) if bed is not None else None,
            min(cap, len(bed) // 2) if bed is not None else min(cap, max(0, round(end * 48000))),
            guide.ctypes.data_as(SP) if guide is not None else None,
            min(cap, len(guide) // 2) if guide is not None else 0,
            max(-cap, min(cap, round(start * 48000))),
            max(-cap, min(cap, round(end * 48000))),
            region.get("loop", True),
            region["bpm"],
            max(-cap, min(cap, round(a * 48000))),
            max(-cap, min(cap, round(b * 48000))),
        )

    def build_recording(self, bed, loaded_stems):
        """Construct a native Recording (bed + stems + .kfm partials) safely off the GTK thread."""
        if bed is None or not len(bed):
            return None
        bed_arr = np.ascontiguousarray(bed, dtype=np.int16)
        cap = 0x7fffffff
        frames = min(cap, len(bed_arr) // 2)
        handle = self._build_recording_fn(bed_arr.ctypes.data_as(SP), frames, None, 0)
        if not handle:
            return None
        metas = []
        try:
            for meta, pcm in loaded_stems or ():
                if pcm is None or not len(pcm):
                    continue
                arr = np.ascontiguousarray(pcm, dtype=np.int16)
                obp = meta.get("obp")
                obp_bytes = str(obp).encode("utf-8") if obp and Path(obp).is_file() else None
                self._recording_add_stem_fn(
                    handle,
                    arr.ctypes.data_as(SP),
                    min(cap, len(arr) // 2),
                    int(bool(meta.get("isDrums", False))),
                    obp_bytes,
                )
                metas.append(meta)
        except Exception:
            self._free_recording_fn(handle)
            raise
        return PrebuiltRecording(handle, frames, metas, self._free_recording_fn)

    def prepare_prebuilt(self, rec: PrebuiltRecording, region):
        """Attach a pre-built native Recording in O(1) without copying stems or reading .kfm on GTK."""
        if rec is None or not rec.handle:
            return 0
        start, end = region["start"], region["end"]
        a, b = region.get("vocal_window", (start, end))
        return self.call(
            "prepare_recording",
            rec.handle,
            round(start * 48000),
            round(end * 48000),
            True,
            region["bpm"],
            round(a * 48000),
            round(b * 48000),
        )

    def stage_backing_stems(self, stems):
        """Attach stereo 48 kHz int16 instrument stems `(pcm, is_drums)` to the staged track."""
        count = 0
        cap = 0x7fffffff
        for pcm, is_drums in stems or ():
            if pcm is None or not len(pcm):
                continue
            arr = np.ascontiguousarray(pcm, dtype=np.int16)
            count = self.call(
                "stage_backing_stem",
                arr.ctypes.data_as(SP),
                min(cap, len(arr) // 2),
                int(bool(is_drums)),
            )
        return count

    def set_backing_stem_mutes(self, mask: int):
        """Atomically update which backing instrument stems are muted (bit k = stem k)."""
        self.call("backing_stem_mutes", int(mask) & 0xffffffff)

    def stage_stem_partials(self, stem_index: int, obp_path: str | Path | None) -> bool:
        """Attach an offline Option-B `.kfm` (or legacy `.obp`) Sines+STN partial file to a staged backing stem."""
        if not obp_path:
            return False
        p = Path(obp_path)
        if not p.is_file():
            return False
        return bool(self.call("stage_stem_partials", int(stem_index), str(p).encode("utf-8")))

    def stage_stem_midi(self, stem_index: int, notes: list[tuple[float, float, int, float]] | None) -> int:
        """Attach a list of `(start_sec, end_sec, pitch, velocity)` MIDI notes to a staged backing stem."""
        if not notes:
            return 0
        n = len(notes)
        starts = (D * n)(*(float(x[0]) for x in notes))
        ends = (D * n)(*(float(x[1]) for x in notes))
        pitches = (I * n)(*(int(x[2]) for x in notes))
        vels = (F * n)(*(float(x[3]) for x in notes))
        return int(self.call("stage_stem_midi", int(stem_index), starts, ends, pitches, vels, n))

    def set_stem_mode(self, stem_index: int, mode_code: int, timbre_target: int = 0):
        """Lock-free update of a backing stem's synth mode (0=Worlds8, 1=ToneXY, 2=TimbreAB, 3=MidiSynth, 4=Direct, 5=Seams)."""
        self.call("stem_mode", int(stem_index), int(mode_code), int(timbre_target))

    def set_stem_params(self, stem_index: int, params: list[float] | tuple[float, ...]):
        """Lock-free update of all 24 direct real-time synth parameters [0..1] (pads 16-param legacy inputs)."""
        from stem_wavetable import NUM_DIRECT_PARAMS, normalize_direct_params
        norm = normalize_direct_params(params)
        arr = (F * NUM_DIRECT_PARAMS)(*norm)
        self.call("stem_params", int(stem_index), arr, NUM_DIRECT_PARAMS)

    def set_stem_xy(self, stem_index: int, x: float, y: float, intensity: float):
        """Lock-free update of a backing stem's 2D XY Transform Pad `(x, y, intensity)`."""
        self.call("stem_xy", int(stem_index), float(x), float(y), float(intensity))

    def set_stem_gain(self, stem_index: int, gain: float):
        """Lock-free update of a backing stem's linear gain (0.0..2.0)."""
        self.call("stem_gain", int(stem_index), float(gain))

    def reset_stem_synths(self):
        """Reset all per-stem Option-B XY synths to Neutral pass-through."""
        self.call("stem_reset_all")

    def set_drum_hits(self, hits):
        """Upload exact 48 kHz (frame, voice_0k_1s, velocity) triggers to native StudioDrums."""
        if not hits:
            self.call("drum_hits", None, None, None, 0)
            return
        n = len(hits)
        frames = (L * n)(*(int(f) for f, _, _ in hits))
        voices = (C.c_uint8 * n)(*(int(v) for _, v, _ in hits))
        vels = (F * n)(*(float(vel) for _, _, vel in hits))
        self.call("drum_hits", frames, voices, vels, n)

    @staticmethod
    def clock_args(clock, lyric_track=None):
        if clock is None:
            return None, None, 0, None, None, 0, None, 0, None, 0
        r = clock.region
        a, b = r.get("vocal_window", (r["start"], r["end"]))
        tuning = vocal_key_source(r)
        root = vocal_scale_mask(tuning["key"]) if tuning.get("key") else 0
        # The grid can be a straight line through the song, so the measured bar lines go along.
        lines = r.get("downbeats", ())
        spec = (D * (11 + len(lines)))(r["start"], r["end"], r["bpm"], r.get("beat_zero", 0), clock.origin, a, b,
                                      lyric_track == r["track"], r.get("album_bar_offset", 0), root, len(lines), *lines)
        bars, grid_size = native_grid(r)
        events = harmony_chart(r)
        sung = lead_pitch.curve(r.get("leadPitch"))
        rows = []
        for start, end, intervals in events:
            lo, hi = max(round(a*1000), start), min(round(b*1000), end)
            if lo < hi:
                rows.extend((lo, hi, *intervals[:4], *([128] * max(0,4-len(intervals)))))
        sections = []
        if "keyTimeline" in tuning or tuning.get("keyChanges") or tuning.get("keySource") == "detected":
            for section in key_timeline(tuning, round(b * 1000)):
                sections.extend((section["startMs"], section["endMs"], vocal_scale_mask(section["key"])))
        return (spec, (D * len(bars))(*bars), grid_size, r.get("backingScoreId", "").encode(),
                (I * len(rows))(*rows), len(rows)//6, (I * len(sections))(*sections), len(sections)//3,
                sung.ctypes.data_as(FP), len(sung))
