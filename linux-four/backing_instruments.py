"""Per-instrument backing stem discovery, decoding, and live mute state.

Discovers separated stems (`drums`, `bass`, `guitar`, `piano`, `other`, or custom
`instruments` / `stemLabels` in `song.json`) for both direct library songs and
compiled `.oke` takes, and drives the native engine's clickless stem mute mask.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import threading
import wave

import numpy as np

from audio import decode
_AUDIO_DECODE = decode
from stem_wavetable import (
    CURATED_PRESET_BY_ID,
    DIRECT_PARAM_DEFAULTS,
    DIRECT_PRESET_BY_ID,
    NUM_DIRECT_PARAMS,
    SYNTH_MODE_BY_ID,
    TIMBRE_TARGET_BY_ID,
    fast_obp_profile,
    find_kfm_for_stem,
    kfm_path_for_stem,
    normalize_direct_params,
    obp_path_for_stem,
    resolve_direct_preset,
    resolve_world,
)

_SONG_FOLDER_INDEX: dict[str, Path] | None = None
_SONG_FOLDER_LOCK = threading.Lock()


def _library_song_folder(song_id: str | None) -> Path | None:
    """Resolve a song `id` (e.g. `playlist-...`) to its on-disk library song folder."""
    global _SONG_FOLDER_INDEX
    if not song_id:
        return None
    index = _SONG_FOLDER_INDEX
    if index is None:
        with _SONG_FOLDER_LOCK:
            index = _SONG_FOLDER_INDEX
            if index is None:
                index = {}
                data = Path(os.environ.get("KARAOKE_DATA", "/mnt/storage/holmes-karaoke"))
                roots = (
                    Path(os.environ.get("KARAOKE_LIBRARY") or data / "Karaoke") / "Songs",
                    data / "private" / "linux-four" / "songs",
                )
                for root in roots:
                    if not root.is_dir():
                        continue
                    for d in sorted(root.iterdir()):
                        if not d.is_dir():
                            continue
                        sj = d / "song.json"
                        if sj.is_file():
                            try:
                                meta = json.loads(sj.read_text(encoding="utf-8"))
                                sid = meta.get("id")
                                if sid:
                                    index.setdefault(str(sid), d)
                            except (OSError, ValueError):
                                pass
                        index.setdefault(d.name, d)
                _SONG_FOLDER_INDEX = index
    return index.get(str(song_id))


def resolve_obp_for_song_stem(
    song_id: str | None,
    stem_id: str,
    stem_path: str | Path | None = None,
    *,
    is_drums: bool = False,
) -> str | None:
    """Locate a `.kfm` (or legacy `.obp`) sidecar for either a direct stem or an archived version stem."""
    if is_drums:
        return None
    if stem_path:
        direct = find_kfm_for_stem(Path(stem_path))
        if direct is not None:
            return str(direct)
    folder = _library_song_folder(song_id)
    if folder is not None and stem_id:
        for parent in (folder, folder / "extraction"):
            for ext in (".kfm", ".obp"):
                cand = parent / f"{stem_id}{ext}"
                if cand.is_file():
                    return str(cand)
    return None


resolve_kfm_for_song_stem = resolve_obp_for_song_stem


def resolve_midi_for_song(song_id: str | None, stem_path: str | Path | None = None) -> Path | None:
    """Find `all-parts.mid` or `backing-only.mid` for a library song or archived version."""
    candidates: list[Path] = []
    if stem_path:
        p = Path(stem_path).parent
        candidates.extend((p / "all-parts.mid", p / "backing-only.mid", p / "extraction" / "all-parts.mid"))
    folder = _library_song_folder(song_id)
    if folder is not None:
        candidates.extend((folder / "all-parts.mid", folder / "backing-only.mid", folder / "extraction" / "all-parts.mid"))
    for c in candidates:
        if c.is_file() and c.stat().st_size > 0:
            return c
    return None


def load_stem_midi_notes(midi_path: Path | None, stem_id: str, stem_label: str = "") -> list[tuple[float, float, int, float]]:
    """Extract `(start_sec, end_sec, pitch, vel)` notes from a multi-track song MIDI matching a stem role."""
    if midi_path is None or not midi_path.is_file():
        return []
    try:
        import mido
        mid = mido.MidiFile(midi_path)
    except Exception:
        return []

    tpb = max(1, int(mid.ticks_per_beat))
    # Build global tempo map from track 0 (and any other tracks)
    tempo_events: list[tuple[int, int]] = [(0, 500000)]
    for tr in mid.tracks:
        tick = 0
        for msg in tr:
            tick += msg.time
            if msg.type == "set_tempo":
                tempo_events.append((tick, msg.tempo))
    tempo_events.sort(key=lambda x: x[0])

    def _tick_to_sec(target_tick: int) -> float:
        sec = 0.0
        prev_t = 0
        cur_tempo = 500000
        for t, tmp in tempo_events:
            if t >= target_tick:
                break
            sec += mido.tick2second(t - prev_t, tpb, cur_tempo)
            prev_t = t
            cur_tempo = tmp
        return sec + mido.tick2second(target_tick - prev_t, tpb, cur_tempo)

    role = normalize_name(stem_id)
    lbl = normalize_name(stem_label)
    parsed_tracks: list[tuple[str, list[tuple[float, float, int, float]]]] = []

    for tr in mid.tracks:
        tname = normalize_name(getattr(tr, "name", "") or "")
        if any(skip in tname for skip in ("drum", "perc", "vocal", "voice", "lead", "backing-vocal")) and "synth lead" not in tname:
            continue
        tick = 0
        active: dict[tuple[int, int], tuple[float, float]] = {}
        notes: list[tuple[float, float, int, float]] = []
        for msg in tr:
            tick += msg.time
            if msg.type == "note_on" and msg.channel != 9 and msg.velocity > 0:
                t_sec = _tick_to_sec(tick)
                active[(msg.channel, msg.note)] = (t_sec, msg.velocity / 127.0)
            elif (msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0)) and msg.channel != 9:
                key = (msg.channel, msg.note)
                if key in active:
                    s_sec, vel = active.pop(key)
                    e_sec = _tick_to_sec(tick)
                    if e_sec > s_sec + 0.015:
                        notes.append((s_sec, e_sec, int(msg.note), float(vel)))
        if notes:
            parsed_tracks.append((tname, notes))

    if not parsed_tracks:
        return []

    def _match(tname: str) -> bool:
        if role == "melodic":
            return True
        if role == "bass":
            return "bass" in tname
        if role == "piano":
            return "piano" in tname or "keys" in tname or "epiano" in tname
        if role == "guitar":
            if "fast" in lbl or "synth" in lbl:
                return "synth lead" in tname or "guitar" in tname or "arp" in tname
            return "guitar" in tname or "pluck" in tname or "synth lead" in tname
        if role == "other":
            if "held" in lbl or "pad" in lbl:
                return "pad" in tname or "string" in tname or "organ" in tname
            return ("pad" in tname or "synth" in tname or "string" in tname or "brass" in tname) and "bass" not in tname
        return role in tname or (bool(lbl) and lbl in tname)

    matched: list[tuple[float, float, int, float]] = []
    for tname, notes in parsed_tracks:
        if _match(tname):
            matched.extend(notes)
    if not matched and role in ("other", "guitar", "melodic"):
        # Fallback: non-bass melodic tracks
        for tname, notes in parsed_tracks:
            if "bass" not in tname:
                matched.extend(notes)
    matched.sort(key=lambda x: x[0])
    return matched

STANDARD_ROLES = ("drums", "bass", "guitar", "piano", "other")
DEFAULT_LABELS = {
    "drums": "Drums",
    "bass": "Bass",
    "guitar": "Guitar",
    "piano": "Piano",
    "other": "Other",
}
AUDIO_EXTS = (".wv", ".flac", ".wav", ".opus")


def normalize_name(name: str) -> str:
    return " ".join(str(name).strip().casefold().split())


def _find_stem_file(folder: Path, role: str) -> Path | None:
    for parent in (folder, folder / "extraction"):
        for ext in AUDIO_EXTS:
            cand = parent / f"{role}{ext}"
            if cand.is_file() and cand.stat().st_size > 0:
                return cand
    return None


def discover_folder_stems(folder: Path, info: dict | None = None) -> list[dict]:
    """Return ordered stem specs `[{id, label, path, isDrums, gain}]` for a song folder."""
    if not isinstance(folder, Path) or not folder.is_dir():
        return []
    if info is None:
        manifest = folder / "song.json"
        if manifest.is_file():
            try:
                info = json.loads(manifest.read_text(encoding="utf-8"))
            except Exception:
                info = {}
        else:
            info = {}

    raw_labels = info.get("stemLabels") if isinstance(info, dict) else None
    labels = {k.casefold(): str(v).strip() for k, v in raw_labels.items()} if isinstance(raw_labels, dict) else {}

    song_midi = resolve_midi_for_song(info.get("id") if isinstance(info, dict) else None, folder / "backing.wv")
    midi_str = str(song_midi) if song_midi is not None else None

    custom = info.get("instruments") if isinstance(info, dict) else None
    specs: list[dict] = []
    if isinstance(custom, list) and custom:
        for item in custom:
            if not isinstance(item, dict):
                continue
            sid = str(item.get("id") or "").strip()
            rel = str(item.get("file") or "").strip()
            if not sid or not rel:
                continue
            path = folder / rel
            if not path.is_file() or not path.stat().st_size:
                continue
            label = str(item.get("label") or labels.get(sid.casefold()) or DEFAULT_LABELS.get(sid.casefold(), sid.title()))
            is_drums = bool(item.get("isDrums", sid.casefold() == "drums"))
            obp = find_kfm_for_stem(path) if not is_drums else None
            specs.append(dict(
                id=sid, label=label, path=str(path), isDrums=is_drums, gain=1.0,
                obp=str(obp) if obp is not None else None,
                midi=midi_str if not is_drums else None,
            ))
    else:
        for role in STANDARD_ROLES:
            path = _find_stem_file(folder, role)
            if path is None:
                continue
            label = labels.get(role) or DEFAULT_LABELS[role]
            is_drums = (role == "drums")
            obp = find_kfm_for_stem(path) if not is_drums else None
            specs.append(dict(
                id=role, label=label, path=str(path), isDrums=is_drums, gain=1.0,
                obp=str(obp) if obp is not None else None,
                midi=midi_str if not is_drums else None,
            ))

        if not any(spec["id"] in ("guitar", "piano", "other") for spec in specs) and _find_stem_file(folder, "backing"):
            specs = []  # Drums and bass alone would leave the rest of the band out.

    # Fallback for 2-stem songs (backing + drums) that have an Option-B `melodic.kfm` (or legacy `.obp`) or MIDI!
    if len(specs) < 2:
        drums_p = _find_stem_file(folder, "drums")
        backing_p = _find_stem_file(folder, "backing")
        melodic_kfm = next((folder / f"melodic{ext}" for ext in (".kfm", ".obp") if (folder / f"melodic{ext}").is_file()), None)
        if drums_p is not None and backing_p is not None and (melodic_kfm is not None or midi_str is not None):
            return [
                dict(id="drums", label="Drums", path=str(drums_p), isDrums=True, gain=1.0, obp=None, midi=None),
                dict(
                    id="melodic", label="Melodic", path=str(backing_p), subtractDrums=str(drums_p),
                    isDrums=False, gain=1.0,
                    obp=str(melodic_kfm) if melodic_kfm is not None else None,
                    midi=midi_str,
                ),
            ]

    # Expose multi-instrument muting only when there are at least 2 distinct stems.
    return specs if len(specs) >= 2 else []


def song_stem_specs(song: dict | None) -> list[dict]:
    """Resolve instrument stem specs for a library song or compiled `.oke` take."""
    if not isinstance(song, dict):
        return []
    song_id = song.get("id") or song.get("builderSong")
    explicit = song.get("instrumentStems")
    if isinstance(explicit, list):
        valid = []
        for item in explicit:
            if not (isinstance(item, dict) and item.get("path") and Path(item["path"]).is_file()):
                continue
            entry = dict(item)
            if not entry.get("obp") and not entry.get("isDrums"):
                obp = resolve_obp_for_song_stem(song_id, str(entry.get("id") or ""), entry["path"])
                if obp:
                    entry["obp"] = obp
            if not entry.get("midi") and not entry.get("isDrums"):
                mp = resolve_midi_for_song(song_id, entry["path"])
                if mp is not None:
                    entry["midi"] = str(mp)
            valid.append(entry)
        return valid if len(valid) >= 2 else []
    bed = song.get("bed") or song.get("drums")
    if isinstance(bed, str):
        bed = Path(bed)
    if isinstance(bed, Path):
        return discover_folder_stems(bed.parent)
    return []


def scale_pcm_int16(pcm: np.ndarray, gain: float) -> np.ndarray:
    """Scale interleaved stereo int16 PCM by linear `gain` with soft clipping guard."""
    if not math.isfinite(gain) or abs(gain - 1.0) < 1e-4:
        return np.ascontiguousarray(pcm, dtype=np.int16)
    scaled = np.clip(np.rint(pcm.astype(np.float32) * float(gain)), -32768.0, 32767.0)
    return np.ascontiguousarray(scaled, dtype=np.int16)


def returned_stems(song, bed, loaded):
    """Put omitted parts on the backing bus, with short ramps at the recorded handoffs."""
    if not song.get("duoReturns"):
        return loaded
    frames = len(bed) // 2
    if not loaded:
        loaded.append((dict(id="drums", label="Drums", isDrums=True), bed))
    for i, item in enumerate(song["duoReturns"]):
        pcm = decode(Path(item["path"]), 2).reshape(-1, 2)
        offset = round(item.get("offset", 0) * 48000)
        pcm = pcm[offset:offset+frames].astype(np.float32)
        pcm *= item["gain"]
        if item.get("subtract"):
            # A stereo instrumental contains the drums already playing on this clock.
            pcm -= bed.reshape(-1, 2)[:len(pcm)]
        gate = np.zeros(len(pcm), np.float32)
        for start, end in item["spans"]:
            lo, hi = max(0, round(start*48000)), min(len(pcm), round(end*48000))
            if hi <= lo:
                continue
            n = min(480, (hi-lo)//2)
            ramp = np.linspace(0., 1., n, dtype=np.float32)
            gate[lo:lo+n] = np.maximum(gate[lo:lo+n], ramp)
            gate[lo+n:hi-n] = 1.
            gate[hi-n:hi] = np.maximum(gate[hi-n:hi], ramp[::-1])
        pcm *= gate[:, None]
        label = {"voice": "Backing vocals", "music": "Instruments"}.get(item["role"], item["role"].title())
        meta = dict(id=f"duo-{item['role']}-{i}", label=label, isDrums=False)
        loaded.append((meta, np.clip(np.rint(pcm), -32768, 32767).astype(np.int16).ravel()))
    return loaded


def _decode_stereo_fast(path: Path) -> np.ndarray:
    """Read 48 kHz stereo PCM16 .wav directly without spawning ffmpeg; fall back to decode() otherwise."""
    if decode is _AUDIO_DECODE and path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path), "rb") as w:
                if w.getnchannels() == 2 and w.getsampwidth() == 2 and w.getframerate() == 48000 and w.getcomptype() == "NONE":
                    raw = w.readframes(w.getnframes())
                    return np.frombuffer(raw, dtype="<i2")
        except (OSError, wave.Error):
            pass
    return decode(path, 2)


def load_backing_with_stems(song: dict, path: Path, *, stripped: bool = False):
    """Decode backing `bed` plus any separated instrument stems in parallel (off the GTK thread)."""
    if stripped:
        return _decode_stereo_fast(path), []
    specs = song_stem_specs(song)
    if any(not Path(spec["path"]).is_file() for spec in specs):
        return _decode_stereo_fast(path), []

    def _decode_stem(spec):
        stem_path = Path(spec["path"])
        pcm = _decode_stereo_fast(stem_path)
        if spec.get("subtractDrums"):
            d_pcm = _decode_stereo_fast(Path(spec["subtractDrums"]))
            n = min(len(pcm), len(d_pcm))
            diff = pcm[:n].astype(np.int32) - d_pcm[:n].astype(np.int32)
            pcm = np.ascontiguousarray(np.clip(diff, -32768, 32767), dtype=np.int16)
        gain = float(spec.get("gain", 1.0))
        pcm = scale_pcm_int16(pcm, gain)
        obp = spec.get("obp")
        if not obp and not spec.get("isDrums"):
            cand = find_kfm_for_stem(stem_path)
            if cand is not None:
                obp = str(cand)
        if obp:
            fast_obp_profile(obp)
        meta = dict(
            id=spec["id"], label=spec["label"],
            isDrums=bool(spec.get("isDrums", False)),
            obp=obp,
        )
        return meta, pcm

    workers = min(6, 1 + len(specs))
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="stem-decode") as ex:
        bed_fut = ex.submit(_decode_stereo_fast, path)
        stem_futs = [ex.submit(_decode_stem, spec) for spec in specs]
        bed = bed_fut.result()
        loaded = [fut.result() for fut in stem_futs]
    return bed, returned_stems(song, bed, loaded)


class BackingInstruments:
    """Live per-instrument mute state synced with the native engine and Backing chain UI."""

    def __init__(self, audio, session, save):
        self.audio = audio
        self.session = session
        self.save = save
        self.stems: list[dict] = []
        self.song_key: str | None = None
        self.bypass: bool = False
        self._listeners: list = []

        saved = session.get("backing_muted_instruments")
        if isinstance(saved, list):
            self.muted: set[str] = {normalize_name(x) for x in saved if isinstance(x, str) and x.strip()}
        else:
            self.muted = set()

        # Option-B per-instrument XY Transform Pad groups (declared by `.oke` or default per-stem/combined)
        self.oke_groups: list[dict] | None = None
        self.combine_all: bool = bool(session.get("backing_combine_instruments", False))
        # Per-group live XY state: group_id -> {"x": float, "y": float, "intensity": float, "gain": float}
        self.xy_state: dict[str, dict[str, float]] = {}

    def add_listener(self, cb):
        if cb not in self._listeners:
            self._listeners.append(cb)

    def remove_listener(self, cb):
        if cb in self._listeners:
            self._listeners.remove(cb)

    def _notify(self):
        for cb in list(self._listeners):
            try:
                cb()
            except Exception:
                pass

    def _stem_keys(self, stem: dict) -> tuple[str, str]:
        return normalize_name(stem.get("id", "")), normalize_name(stem.get("label", ""))

    def is_muted(self, stem: dict) -> bool:
        sid, label = self._stem_keys(stem)
        return sid in self.muted or (bool(label) and label in self.muted)

    def mute_mask(self) -> int:
        if self.bypass or not self.stems:
            return 0
        mask = 0
        for i, st in enumerate(self.stems):
            if self.is_muted(st):
                mask |= 1 << i
        return mask

    def _sync_engine(self):
        self.audio.set_backing_stem_mutes(self.mute_mask())
        self._sync_xy_engine()

    def _sync_xy_engine(self):
        """Push active XY/intensity/gain for every instrument group to the native PartialSynth."""
        if not hasattr(self.audio, "set_stem_xy"):
            return
        if self.bypass or not self.stems:
            for i, st in enumerate(self.stems):
                if not st.get("isDrums"):
                    self.audio.set_stem_xy(i, 0.0, 0.0, 0.0)
                    if hasattr(self.audio, "set_stem_gain"):
                        self.audio.set_stem_gain(i, 1.0)
            return

        # Default every non-drum stem to neutral before applying active groups
        stem_xy = {
            i: (0.0, 0.0, 0.0, 1.0, "direct", 0, DIRECT_PARAM_DEFAULTS)
            for i, st in enumerate(self.stems) if not st.get("isDrums")
        }
        for grp in self.active_groups():
            st_state = self.get_group_state(grp["id"])
            gx = float(st_state.get("x", 0.5))
            gy = float(st_state.get("y", 0.5))
            gi = float(st_state.get("intensity", 0.0))
            gg = float(st_state.get("gain", 1.0))
            gmode = str(st_state.get("mode", "direct"))
            gtgt = int(st_state.get("timbre", 0))
            gparams = tuple(st_state.get("params") or DIRECT_PARAM_DEFAULTS)
            for idx in grp["stem_indices"]:
                if idx in stem_xy:
                    stem_xy[idx] = (gx, gy, gi, gg, gmode, gtgt, gparams)
        for idx, (gx, gy, gi, gg, gmode, gtgt, gparams) in stem_xy.items():
            if hasattr(self.audio, "set_stem_mode"):
                mcode = SYNTH_MODE_BY_ID.get(gmode, SYNTH_MODE_BY_ID["direct"])["code"]
                self.audio.set_stem_mode(idx, mcode, gtgt)
            if hasattr(self.audio, "set_stem_params"):
                self.audio.set_stem_params(idx, gparams)
            self.audio.set_stem_xy(idx, gx, gy, gi)
            if hasattr(self.audio, "set_stem_gain"):
                self.audio.set_stem_gain(idx, gg)

    def active_groups(self) -> list[dict]:
        """Return resolved instrument lines (each with `id`, `label`, `stem_indices`, `has_obp`).

        Follows `.oke` `instrument` declarations when present; otherwise exposes either one
        combined `all` line or one line per non-drum stem depending on `combine_all`.
        """
        non_drum = [
            (i, st) for i, st in enumerate(self.stems)
            if not st.get("isDrums") and not str(st.get("id") or "").startswith("duo-")
        ]
        if not non_drum:
            return []

        if self.oke_groups:
            resolved = []
            for spec in self.oke_groups:
                want = [normalize_name(s) for s in spec.get("stems", ())]
                if not want or "all" in want or "melodic" in want:
                    idxs = [i for i, _ in non_drum]
                else:
                    idxs = [
                        i for i, st in non_drum
                        if any(k in want for k in self._stem_keys(st) if k)
                    ]
                if not idxs:
                    continue
                resolved.append(dict(
                    id=spec["id"],
                    label=spec["label"],
                    stem_indices=tuple(idxs),
                    has_obp=any(bool(self.stems[i].get("obp")) for i in idxs),
                    has_midi=any(bool(self.stems[i].get("midi")) for i in idxs),
                    x=float(spec.get("x", 0.0)),
                    y=float(spec.get("y", 0.0)),
                    intensity=float(spec.get("intensity", 0.0)),
                    gain=float(spec.get("gain", 1.0)),
                    mode=str(spec.get("mode", "worlds")),
                    timbre=int(spec.get("timbre", 0)),
                ))
            if resolved:
                return resolved

        if self.combine_all and len(non_drum) > 1:
            idxs = tuple(i for i, _ in non_drum)
            return [dict(
                id="all",
                label="All Instruments",
                stem_indices=idxs,
                has_obp=any(bool(self.stems[i].get("obp")) for i in idxs),
                has_midi=any(bool(self.stems[i].get("midi")) for i in idxs),
                x=0.5, y=0.5, intensity=0.0, gain=1.0, mode="tone", timbre=0,
            )]

        return [
            dict(
                id=normalize_name(st["id"]),
                label=st["label"],
                stem_indices=(i,),
                has_obp=bool(st.get("obp")),
                has_midi=bool(st.get("midi")),
                obp_profile=fast_obp_profile(st.get("obp")),
                x=0.5, y=0.5, intensity=0.0, gain=1.0, mode="tone", timbre=0,
            )
            for i, st in non_drum
        ]

    def set_oke_groups(self, specs: list[dict] | None):
        """Apply `.oke`-declared instrument lines (or None to revert to desk default)."""
        self.oke_groups = [dict(s) for s in specs] if specs else None
        if self.oke_groups:
            for spec in self.oke_groups:
                gid = spec["id"]
                self.xy_state[gid] = {
                    "x": float(spec.get("x", 0.0)),
                    "y": float(spec.get("y", 0.0)),
                    "intensity": float(spec.get("intensity", 0.0)),
                    "gain": float(spec.get("gain", 1.0)),
                }
                if spec.get("muted"):
                    for sname in spec.get("stems", ()):
                        if sname not in ("all", "melodic"):
                            self.muted.add(normalize_name(sname))
        self._sync_engine()
        self._notify()

    def set_combine_all(self, combined: bool):
        self.combine_all = bool(combined)
        self.session["backing_combine_instruments"] = self.combine_all
        self._sync_xy_engine()
        self.save()
        self._notify()

    def get_group_state(self, group_id: str) -> dict:
        gid = normalize_name(group_id)
        if gid in self.xy_state:
            st = dict(self.xy_state[gid])
            st.setdefault("mode", "tone")
            st.setdefault("timbre", 0)
            st["params"] = normalize_direct_params(st.get("params"))
            return st
        for grp in self.active_groups():
            if grp["id"] == gid:
                return {
                    "x": grp["x"], "y": grp["y"],
                    "intensity": grp["intensity"], "gain": grp["gain"],
                    "mode": grp.get("mode", "tone"), "timbre": grp.get("timbre", 0),
                    "params": list(DIRECT_PARAM_DEFAULTS),
                }
        return {
            "x": 0.5, "y": 0.5, "intensity": 0.0, "gain": 1.0,
            "mode": "tone", "timbre": 0, "params": list(DIRECT_PARAM_DEFAULTS),
        }

    def set_group_param(self, group_id: str, param_idx: int, value: float):
        if not (0 <= param_idx < NUM_DIRECT_PARAMS):
            return
        v = max(0.0, min(1.0, float(value)))
        for gid in self._resolve_target_group_ids(group_id):
            cur = self.get_group_state(gid)
            cur["mode"] = "direct"
            params = normalize_direct_params(cur.get("params"))
            params[param_idx] = v
            cur["params"] = params
            if cur["intensity"] < 0.05:
                cur["intensity"] = 0.92
            self.xy_state[gid] = cur
        self._sync_xy_engine()
        self._notify()

    def set_group_freeze(self, group_id: str, frozen: bool):
        """Toggle Codex SeamEcho Tail-Only Freeze (param 22) in either Synth Params or Seams Pad mode!"""
        val = 1.0 if frozen else 0.0
        for gid in self._resolve_target_group_ids(group_id):
            cur = self.get_group_state(gid)
            params = normalize_direct_params(cur.get("params"))
            params[22] = val
            if frozen and params[12] < 0.35:
                params[12] = 0.65
            if frozen and params[21] < 0.78:
                params[21] = 0.80
            cur["params"] = params
            if frozen and cur["intensity"] < 0.05:
                cur["intensity"] = 0.92
            self.xy_state[gid] = cur
        self._sync_xy_engine()
        self._notify()

    def set_group_corridor(self, group_id: str, corridor_idx: int):
        """Select a Codex Seams Pad extreme style corridor (0..4) and activate Seams Pad mode."""
        idx = max(0, min(4, int(corridor_idx)))
        for gid in self._resolve_target_group_ids(group_id):
            cur = self.get_group_state(gid)
            cur["mode"] = "seams"
            cur["timbre"] = idx
            if cur["intensity"] < 0.05:
                cur["intensity"] = 0.92
            self.xy_state[gid] = cur
        self._sync_xy_engine()
        self._notify()

    def apply_direct_preset(self, group_id: str, preset_id: str):
        try:
            preset = resolve_direct_preset(preset_id)
        except ValueError:
            return
        for gid in self._resolve_target_group_ids(group_id):
            cur = self.get_group_state(gid)
            cur["mode"] = "direct"
            cur["params"] = normalize_direct_params(preset["params"])
            cur["intensity"] = float(preset["intensity"])
            cur["preset_id"] = preset["id"]
            cur["preset_label"] = preset["label"]
            cur["x"] = float(cur["params"][0])
            cur["y"] = float(max(cur["params"][1], cur["params"][4], cur["params"][6], cur["params"][16], cur["params"][17]))
            self.xy_state[gid] = cur
        self._sync_xy_engine()
        self._notify()

    def set_group_mode(self, group_id: str, mode_id: str):
        if mode_id not in SYNTH_MODE_BY_ID:
            return
        for gid in self._resolve_target_group_ids(group_id):
            cur = self.get_group_state(gid)
            prev = cur.get("mode", "tone")
            cur["mode"] = mode_id
            if mode_id != prev:
                if mode_id == "tone":
                    cur["x"], cur["y"] = 0.5, 0.5
                    cur["intensity"] = 0.0
                elif mode_id == "seams":
                    cur["timbre"] = max(0, min(4, int(cur.get("timbre", 0))))
                    cur["x"], cur["y"] = 0.35, 0.52
                    if cur["intensity"] < 0.05:
                        cur["intensity"] = 0.92
                elif mode_id == "timbre":
                    cur["x"], cur["y"] = 0.5, 0.5
                    if cur["intensity"] < 0.05:
                        cur["intensity"] = 0.85
                elif mode_id == "midi":
                    cur["x"], cur["y"] = 0.65, 0.45
                    if cur["intensity"] < 0.05:
                        cur["intensity"] = 1.0
                elif mode_id == "worlds":
                    cur["x"], cur["y"] = 0.0, 0.0
                    cur["intensity"] = 0.0
            self.xy_state[gid] = cur
        self._sync_xy_engine()
        self._notify()

    def set_group_timbre(self, group_id: str, target_idx: int):
        idx = max(0, min(10, int(target_idx)))
        for gid in self._resolve_target_group_ids(group_id):
            cur = self.get_group_state(gid)
            cur["mode"] = "timbre"
            cur["timbre"] = idx
            if cur["intensity"] < 0.05:
                cur["intensity"] = 0.85
            self.xy_state[gid] = cur
        self._sync_xy_engine()
        self._notify()

    def apply_group_preset(self, group_id: str, preset_id: str):
        preset = CURATED_PRESET_BY_ID.get(preset_id)
        if preset is None:
            return
        for gid in self._resolve_target_group_ids(group_id):
            cur = self.get_group_state(gid)
            cur["mode"] = preset["mode"]
            cur["x"] = float(preset["x"])
            cur["y"] = float(preset["y"])
            cur["intensity"] = float(preset["intensity"])
            cur["timbre"] = int(preset.get("timbre", 0))
            self.xy_state[gid] = cur
        self._sync_xy_engine()
        self._notify()

    def apply_bulk_states(self, mapping: dict[str, dict]):
        """Atomically update multiple instrument groups at once (used by Linked pads & Scene A<->B morph)."""
        for gid, vals in mapping.items():
            cur = self.get_group_state(gid)
            for k in ("x", "y", "intensity", "gain"):
                if k in vals:
                    lo, hi = (0.0, 2.0) if k == "gain" else (0.0, 1.0)
                    cur[k] = max(lo, min(hi, float(vals[k])))
            if "mode" in vals and vals["mode"] in SYNTH_MODE_BY_ID:
                cur["mode"] = str(vals["mode"])
            if "timbre" in vals:
                cur["timbre"] = max(0, min(10, int(vals["timbre"])))
            if "params" in vals and isinstance(vals["params"], (list, tuple)) and len(vals["params"]) in (16, NUM_DIRECT_PARAMS):
                cur["params"] = normalize_direct_params(vals["params"])
            if "preset_label" in vals:
                cur["preset_label"] = vals["preset_label"]
            self.xy_state[normalize_name(gid)] = cur
        self._sync_xy_engine()
        self._notify()

    def _resolve_target_group_ids(self, group_id: str) -> list[str]:
        gid = normalize_name(group_id)
        groups = self.active_groups()
        if gid in ("all", "melodic") and groups and not any(g["id"] == gid for g in groups):
            return [g["id"] for g in groups]
        return [gid]

    def set_group_xy(self, group_id: str, x: float, y: float, intensity: float | None = None):
        for gid in self._resolve_target_group_ids(group_id):
            cur = self.get_group_state(gid)
            cur["x"] = max(0.0, min(1.0, float(x)))
            cur["y"] = max(0.0, min(1.0, float(y)))
            if intensity is not None:
                cur["intensity"] = max(0.0, min(1.0, float(intensity)))
            self.xy_state[gid] = cur
        self._sync_xy_engine()
        self._notify()

    def set_group_intensity(self, group_id: str, intensity: float):
        for gid in self._resolve_target_group_ids(group_id):
            cur = self.get_group_state(gid)
            cur["intensity"] = max(0.0, min(1.0, float(intensity)))
            self.xy_state[gid] = cur
        self._sync_xy_engine()
        self._notify()

    def set_group_world(self, group_id: str, world_name: str, intensity: float | None = None):
        w = resolve_world(world_name)
        eff_int = intensity if intensity is not None else (0.0 if w["id"] == "neutral" else 0.85)
        for gid in self._resolve_target_group_ids(group_id):
            cur = self.get_group_state(gid)
            cur["mode"] = "worlds"
            cur["x"] = float(w["x"])
            cur["y"] = float(w["y"])
            cur["intensity"] = max(0.0, min(1.0, float(eff_int)))
            self.xy_state[gid] = cur
        self._sync_xy_engine()
        self._notify()

    def set_group_gain(self, group_id: str, gain: float):
        for gid in self._resolve_target_group_ids(group_id):
            cur = self.get_group_state(gid)
            cur["gain"] = max(0.0, min(2.0, float(gain)))
            self.xy_state[gid] = cur
        self._sync_xy_engine()
        self._notify()

    def set_group_muted(self, group_id: str, muted: bool):
        gid = normalize_name(group_id)
        matched = next((g for g in self.active_groups() if g["id"] == gid), None)
        if matched:
            for idx in matched["stem_indices"]:
                self.set_muted(self.stems[idx], muted)
        else:
            self.set_muted(gid, muted)

    def _persist(self):
        self.session["backing_muted_instruments"] = sorted(self.muted)
        self.save()

    def set_stems(self, stems: list[dict], *, song_key: str | None = None):
        self.stems = [dict(st) for st in (stems or ())]
        if song_key is not None:
            self.song_key = song_key
        self._sync_engine()
        self._notify()

    def set_bypass(self, bypassed: bool):
        self.bypass = bool(bypassed)
        self._sync_engine()
        self._notify()

    def set_muted(self, stem_or_id, muted: bool):
        if isinstance(stem_or_id, dict):
            keys = [k for k in self._stem_keys(stem_or_id) if k]
            canonical = keys[0]
        else:
            norm = normalize_name(str(stem_or_id))
            matched = next((st for st in self.stems if norm in self._stem_keys(st)), None)
            keys = [k for k in self._stem_keys(matched) if k] if matched else [norm]
            canonical = keys[0]
        if muted:
            self.muted.add(canonical)
        else:
            for k in keys:
                self.muted.discard(k)
        self._sync_engine()
        self._persist()
        self._notify()

    def toggle(self, stem_or_id):
        if isinstance(stem_or_id, dict):
            cur = self.is_muted(stem_or_id)
        else:
            norm = normalize_name(str(stem_or_id))
            matched = next((st for st in self.stems if norm in self._stem_keys(st)), None)
            cur = self.is_muted(matched) if matched else (norm in self.muted)
        self.set_muted(stem_or_id, not cur)

    def muted_names(self) -> tuple[str, ...]:
        return tuple(sorted(self.muted))

    def set_muted_names(self, names):
        """Replace muted instrument set (used by `.oke` cues and room restore)."""
        self.muted = {normalize_name(n) for n in (names or ()) if str(n).strip()}
        self.bypass = False
        self._sync_engine()
        self._persist()
        self._notify()

    def unmute_all(self):
        self.muted.clear()
        self.bypass = False
        self._sync_engine()
        self._persist()
        self._notify()
