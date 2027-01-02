"""Backing-channel Studio Merge drum controls & cached Hybrid trigger loader.

Widget names (`drums.kick`, `drums.snare`, `drums.orig`, `drums.gate`, `drums.glue`,
`drums.kit.707`, `drums.kit.909`, `drums.kit.808`) are stable hardware MIDI mapping IDs.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import subprocess

import numpy as np
from gi.repository import Gtk

from dial import Dial
from drum_moods import (
    DRUM_DEFAULTS,
    DRUM_GROUPS,
    DRUM_KITS,
    DRUM_KNOBS,
    DRUM_MOODS,
    DRUM_MOOD_ALIASES,
    DRUM_MOOD_BY_SLUG,
    drum_mood_values,
)

CACHE_DIR = Path(os.environ.get("KARAOKE_DRUMS_CACHE", "/mnt/storage/holmes-tmp/studio-drums-cache"))


def _song_drums_and_midi(song: dict) -> tuple[Path | None, Path | None]:
    """Locate the isolated drum stem and Dettato percussion MIDI for a library song."""
    if not isinstance(song, dict):
        return None, None
    drums = song.get("drums") or song.get("stripped")
    if isinstance(drums, str):
        drums = Path(drums)
    if not isinstance(drums, Path) or not drums.is_file():
        bed = song.get("bed") or song.get("backing")
        if isinstance(bed, str):
            bed = Path(bed)
        if isinstance(bed, Path):
            for cand in (bed.with_name("drums.wv"), bed.with_name("drums.wav")):
                if cand.is_file():
                    drums = cand
                    break
    if not isinstance(drums, Path) or not drums.is_file():
        return None, None

    midi = None
    for cand in (
        drums.with_name("backing-only.mid"),
        drums.with_name("dettato-percussion.mid"),
        drums.with_name("all-parts.mid"),
        song.get("midi") if isinstance(song.get("midi"), Path) else None,
    ):
        if isinstance(cand, Path) and cand.is_file():
            midi = cand
            break
    return drums, midi


def load_song_drum_hits(song: dict) -> list[tuple[int, int, float]]:
    """Return cached exact Hybrid (frame_48k, voice_0k_1s, velocity) triggers for `song`.

    Supports both library songs (with `backing-only.mid` / `dettato-percussion.mid` on disk)
    and compiled `.oke` / Song Builder takes (which carry aligned `percussion` lanes beside `drums.wav`).

    Never improvises beats (see DRUM-PATTERNS.md): strictly reproduces the song's real
    kick/snare hits via de-flammed Dettato + <1 ms non-AI waveform snap + fresh-attack gate.
    """
    drums_path, midi_path = _song_drums_and_midi(song)
    percussion_lanes = song.get("percussion") if isinstance(song, dict) else None
    if not drums_path or (not midi_path and not percussion_lanes):
        return []

    st_d = drums_path.stat()
    if midi_path:
        st_m = midi_path.stat()
        sig = f"v4|{drums_path}|{st_d.st_mtime_ns}|{st_d.st_size}|{midi_path}|{st_m.st_mtime_ns}|{st_m.st_size}"
    else:
        p_digest = hashlib.sha256(json.dumps(percussion_lanes, separators=(",", ":")).encode()).hexdigest()[:16]
        sig = f"v4-lanes|{drums_path}|{st_d.st_mtime_ns}|{st_d.st_size}|{p_digest}"
    digest = hashlib.sha256(sig.encode()).hexdigest()[:16]
    cache_file = CACHE_DIR / f"{digest}.json"
    if cache_file.is_file():
        try:
            raw = json.loads(cache_file.read_text())
            if isinstance(raw, list):
                return [(int(f), int(v), float(vel)) for f, v, vel in raw]
        except Exception:
            pass

    import drum_killer_kits as dk

    raw_pcm = subprocess.check_output([
        "ffmpeg", "-nostdin", "-v", "error", "-i", str(drums_path),
        "-map", "0:a:0", "-vn", "-ac", "2", "-ar", str(dk.RATE), "-f", "f32le", "pipe:1",
    ])
    drums_st = np.frombuffer(raw_pcm, dtype=np.float32).reshape(-1, 2)
    hits = dk.detect_drum_hits_hybrid(
        drums_st, midi_path=midi_path, start_sec=0.0, rate=dk.RATE,
        percussion_lanes=None if midi_path else percussion_lanes,
    )
    voice_id = {"kick": 0, "snare": 1, "ch": 2, "oh": 3}
    packed = [
        (int(round(h.time * dk.RATE)), voice_id[h.voice], round(float(h.velocity), 3))
        for h in hits
        if h.voice in voice_id
    ]
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = cache_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(packed))
        tmp.replace(cache_file)
    except Exception:
        pass
    return packed


class DrumControls(Gtk.Box):
    """Persistent state + native engine sync for the Backing Studio Drums device."""

    def __init__(self, audio, session, save):
        super().__init__(spacing=6)
        self.audio = audio
        self.session = session
        self.save = save
        self.controls: dict[str, Dial] = {}
        self._listeners: list = []
        self.hit_counts: tuple[int, int, int] = (0, 0, 0)
        self.loaded_song_key: str | None = None

        values = session.get("drums")
        if not isinstance(values, dict):
            values = {}
        session["drums"] = values
        self.values = values

        self.enabled = bool(values.get("enabled", DRUM_DEFAULTS["enabled"]))
        values["enabled"] = self.enabled
        raw_kit = values.get("kit", DRUM_DEFAULTS["kit"])
        self.kit = int(raw_kit) if isinstance(raw_kit, (int, float)) and 0 <= int(raw_kit) < len(DRUM_KITS) else 0
        values["kit"] = self.kit

        self.audio.call("drum_param", 0, 1.0 if self.enabled else 0.0)
        self.audio.call("drum_param", 1, float(self.kit))

        for param_id, key, group, label, lo, hi, neutral, unit, scale, formatter in DRUM_KNOBS:
            saved = values.get(key)
            val = max(lo, min(hi, float(saved))) if isinstance(saved, (int, float)) and math.isfinite(saved) else float(neutral)
            step = 1
            dial = Dial(f"Backing Drums {group.title()} {label}", lo, hi, val, neutral, unit,
                        step=step, formatter=formatter)
            dial.set_name(key)
            dial.set_size_request(56, 38)
            self.add(dial)
            self.controls[key] = dial
            values[key] = val
            self.audio.call("drum_param", param_id, val * scale)

            def on_change(widget, pid=param_id, ident=key, sc=scale):
                v = float(widget.get_value())
                values[ident] = v
                self.audio.call("drum_param", pid, v * sc)
                self.save()
                self._notify()

            dial.connect("value-changed", on_change)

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

    def set_enabled(self, on: bool):
        on = bool(on)
        self.enabled = on
        self.values["enabled"] = on
        self.audio.call("drum_param", 0, 1.0 if on else 0.0)
        self.save()
        self._notify()

    def set_kit(self, kit_index: int):
        kit_index = max(0, min(len(DRUM_KITS) - 1, int(kit_index)))
        self.kit = kit_index
        self.values["kit"] = kit_index
        self.audio.call("drum_param", 1, float(kit_index))
        self.save()
        self._notify()

    def active_mood(self) -> str | None:
        """Return matching mood slug if current kit + all 15 dials match a preset, else None (Custom)."""
        for slug, _, _, kit, vals in DRUM_MOODS:
            if self.kit != kit:
                continue
            if all(abs(self.controls[k].get_value() - v) < 0.6 for k, v in vals.items()):
                return slug
        return None

    def apply_mood(self, name: str, *, enable: bool = True):
        """Apply a named drum mood to kit + all 15 dials (and enable Studio Drums by default)."""
        vals = drum_mood_values(name)
        if enable and not self.enabled:
            self.set_enabled(True)
        self.set_kit(int(vals["drums.kit"]))
        for _, key, *_ in DRUM_KNOBS:
            self.controls[key].set_value(float(vals[key]))
        self._notify()

    def reset(self):
        self.set_kit(int(DRUM_DEFAULTS["kit"]))
        for _, key, *_ in DRUM_KNOBS:
            self.controls[key].set_value(DRUM_DEFAULTS[key])
        self._notify()

    def set_hit_counts(self, kicks: int, snares: int, hats: int = 0, song_key: str | None = None):
        self.hit_counts = (int(kicks), int(snares), int(hats))
        if song_key is not None:
            self.loaded_song_key = song_key
        self._notify()

    def status_text(self) -> str:
        k, s, h = self.hit_counts
        if k == 0 and s == 0 and h == 0:
            return "No triggers"
        if h > 0:
            return f"{k}K · {s}S · {h}H"
        return f"{k}K · {s}S"
