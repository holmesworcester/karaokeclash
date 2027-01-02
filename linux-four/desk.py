#!/usr/bin/python3
import concurrent.futures
from contextlib import contextmanager
import ctypes as C
import json
import math
import karaoke_files as library_files
import os
from pathlib import Path
import re
import subprocess
import time
import wave
from functools import lru_cache

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk
import numpy as np

from clip_clock import ClipClock, entry_downbeat, exit_downbeat, launch_origin
from desk_audio import DeskAudio as Audio, PrebuiltRecording, harmony_chart
from backing_loops import backing_loops, calibrated_catalog, family_key
from desk_catalog import SectionLoop
from character_monitor import LiveHomer, character_worker
from audio import IDS, PARAMS, VOICES, decode
from audience import Audience, MIC_NAMES, grid_position, mic_panel, transport_bar
from playback import catalog, playback_files
from routing import SongLibrary
from desk_layout import TEXT_SCALE_STEP, apply_text_scale, arrange, clamp_text_scale, skin
from playlist_versions import VersionPane
from version_rack import VersionRack
from oke_playback import DIAL_KEYS, SWITCH_KEYS, MicCues
from oke_sounds import DELAY_TIMES, TONE
from performance_playlist import PerformancePlaylist
from song_import import SongImport
from stage_effects import StageEffects, owns as on_screen, strip_values
from stage_show import StageShow
from overdub import Overdub
from takes import TakeRecorder
from song_builder_store import DEFAULT_VOCAL_MODE, VOCAL_ENGINES, VOCAL_MODES
import song_builder_desk
import word_effects
from test_mode import TestMode
from section_controls import SectionControls
from dial import Dial
from harmony_mix import HarmonyMix, mix_values
from mic_effects import MicEffects, effect_values
from dj_controls import DjControls
from drum_controls import DrumControls, load_song_drum_hits
from backing_instruments import BackingInstruments, load_backing_with_stems
from number_field import NumberField
from mic_defaults import load_mic_defaults
from mic_mix import COMPRESSOR_FIELDS
from performance_controls import COMP, GAIN, without_lift
from tal_controls import TalControls, ROBOT_LEVELS
import plugin_controls
from plugin_controls import PLUGIN_VOICE, PluginControls
from vocoder_controls import VocoderControls, VOCODER_PARAMS
from note_controls import NoteControls
from midi_map_ui import MidiMap
from vocal_leads import colour
from midi_catalog import current_song
from song_voice_presets import LIVE_VOICES, SOUNDS, VOICE_IDS
from library import lyric_position, position, resolve
from song_key import playback_key, vocal_key_source, vocal_scale_mask

BACKING_MIXES = {"full": "Full", "stripped": "Stripped", "carrier": "MIDI carrier",
                 "stripped_midi": "Stripped + MIDI"}
DRUM_MIXES = {"stripped", "stripped_midi"}
MIDI_MIXES = {"carrier", "stripped_midi"}

STATE = Path(
    os.environ.get(
        "KARAOKE_STATE", Path.home() / ".config/karaoke-playground-four/session.json"
    )
)


DESK_PARAMS = [
    *PARAMS[:4], ("Time", 0, len(DELAY_TIMES)-1, 2), *PARAMS[5:8],
    *((label.removesuffix(" dB").removesuffix(" ms"), lo, hi, default) for _, label, lo, hi, default in COMP),
]

MIC_DYNAMICS = (
    ("gate_db", "Gate", -80, -12, -68, -80, "Noise gate before effects. Raise until the room goes quiet between phrases."),
    ("limiter_db", "Limiter", -36, 0, -1, 0, "Peak ceiling for the voice, before its fader, delay and reverb. Lower to cap loud peaks."),
)


def strip(lyrics, defaults=None, lane=0):
    defs = load_mic_defaults(STATE) if defaults is None else defaults
    comp = defs["compressor"]
    values = [p[3] for p in DESK_PARAMS[:8]] + [comp[key] for key, _ in COMPRESSOR_FIELDS]
    return dict(
        lyrics=lyrics,
        anchor="autotune",
        vocal_mode=DEFAULT_VOCAL_MODE,
        vocal_engine="tunelet",
        retune_ms=40,
        force_tune=False,
        **mix_values({}),
        **effect_values({}),
        **strip_values({}),
        playback_mode="full",
        vocal_parts={},
        midi_hold=False,
        muted=False,
        mic_muted=False,
        mic_solo=False,
        voice=0,
        semitones=3,
        pitch_wet=100,
        preserve_formants=True,
        pulse=False,
        delay=False,
        compressor=bool(comp["enabled"]),
        gate_db=defs["gate_db"][lane],
        limiter_db=defs["limiter_db"],
        volume=100,
        gain=defs["gain_db"][lane],
        auto_level=True,
        reverb=0,
        lead=70,
        stereo_width=100,
        harmony_register=2,
        tal_source_level=0,
        tal_params={},
        plugin="",
        plugin_params={},
        vocoder=[default for _, _, _, _, default in VOCODER_PARAMS],
        values=values,
    )


# Negative IDs leave saved character IDs and rehearsal sample slots intact.
VOCODER_HOLD = -1
TUNELET = -2  # Keep saved Tunelet selections on their original engine.
CHORD_TUNE = -4
PITCH_SHIFT = -5
RUBBER_CHORD = -6
CHORD_ENGINES = {CHORD_TUNE: "Chorale VST3", TUNELET: "Tunelet", RUBBER_CHORD: "Rubber Band"}
TAL_VOCODER = -3
TALK_BOX = -8
REAL_VOCODER = -9
VOICE_OPTIONS = dict(enumerate(VOICES))
VOICE_OPTIONS[PITCH_SHIFT] = "Pitch Shift (Rubber Band)"
VOICE_OPTIONS.update({VOCODER_HOLD: "Vocoder Hold", TAL_VOCODER: "TAL Vocoder", TALK_BOX: "Talk Box", REAL_VOCODER: "Vocoder (Real Instrument)", PLUGIN_VOICE: "Plug-in"})
VOICE_OPTIONS.update({key: f"Chord Tune ({label})" for key, label in CHORD_ENGINES.items()})
SCORE_VOICES = (1, VOCODER_HOLD, TAL_VOCODER, TALK_BOX, *CHORD_ENGINES)
VOICE_OPTIONS.update({voice: SOUNDS[key].label for voice, key in LIVE_VOICES.items()})


def carrier_id(source, audio):
    anchor = source["anchor"]
    if anchor in ("natural", "autotune"):
        return source["lyrics"] or ""
    if anchor in ("Lights Burn Dimmer", "My Heart Will Go On") and source["lyrics"] and not audio.zone.entries:
        duet = anchor + " / " + source["lyrics"]
        if audio.call("has_carrier", duet.encode()):
            return duet
    return anchor


def plugin_values(params):
    """Saved plug-in settings are shares of each control's range."""
    return {k: float(v) for k, v in params.items() if isinstance(k, str) and not isinstance(v, bool)
            and isinstance(v, (int, float)) and math.isfinite(v) and 0 <= v <= 1} if isinstance(params, dict) else {}


def _finite_number(value, low, high, default):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    value = float(value)
    if not math.isfinite(value):
        return default
    return max(low, min(high, value))


def settings():
    defaults = load_mic_defaults(STATE)
    result = dict(
        strips=[strip(None, defaults, lane) for lane in range(4)],
        ceiling=defaults["ceiling_db"],
        routes=[""] * 6,
    )
    try:
        saved = json.loads(STATE.read_text(encoding="utf-8"))
        if not isinstance(saved, dict):
            raise ValueError()
        if not isinstance(saved.get("strips"), list) or len(saved["strips"]) != 4:
            raise ValueError()
        for i, s in enumerate(saved["strips"]):
            if not isinstance(s, dict) or s.get("voice") not in VOICE_OPTIONS:
                raise ValueError()
            s["lyrics"] = None
            if not isinstance(s.get("vocal_engine"), str) or s["vocal_engine"] not in VOCAL_ENGINES:
                s["vocal_engine"] = "tunelet"
            if s.get("vocal_mode") not in VOCAL_MODES:
                s["vocal_mode"] = ("off" if s.get("autotune") is False else
                                   "autotune" if s.get("harmonize") is False else DEFAULT_VOCAL_MODE)
            s.pop("autotune", None)
            s.pop("harmonize", None)
            s.pop("test_source", None)
            s.pop("test_level", None)
            s.pop("midi_version", None)
            s.update(mix_values(s))
            s.update(effect_values(s))
            s.update(strip_values(s))
            for name, low, high in (("semitones", -12, 12), ("pitch_wet", 0, 100)):
                value = s.get(name)
                if not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value):
                    s[name] = max(low, min(high, round(value)))
                else:
                    s.pop(name, None)
            s["preserve_formants"] = s.get("preserve_formants") is not False
            s["force_tune"] = s.get("force_tune") is True
            s["retune_ms"] = _finite_number(s.get("retune_ms", 40), 0, 400, 40)
            s["anchor"] = "autotune" if s["vocal_mode"] != "off" else "natural"
            if not isinstance(s.get("values"), list) or len(s["values"]) != len(DESK_PARAMS):
                raise ValueError()
            s["values"] = [
                _finite_number(v, lo, hi, default)
                for (_, lo, hi, default), v in zip(DESK_PARAMS, s["values"])
            ]
            fresh = strip(None, defaults, i)
            if "gain" in s:
                s["gain"] = _finite_number(s["gain"], *GAIN, fresh["gain"])
            else:
                # Saved when the compressor's lift evened singers out.
                s["values"][8:13] = fresh["values"][8:13]
            if s.get("playback_mode") not in BACKING_MIXES:
                s["playback_mode"] = "stripped" if saved.get("playback_mode") == "stripped" else "full"
            if not isinstance(s.get("vocal_parts"), dict):
                s["vocal_parts"] = {}
            s["midi_hold"] = s.get("midi_hold") is True
            s["mic_solo"] = s.get("mic_solo") is True
            s["auto_level"] = s.get("auto_level") is not False
            knobs = s.get("vocoder")
            voc_defaults = [spec[-1] for spec in VOCODER_PARAMS]
            if isinstance(knobs, list) and len(knobs) == 4:
                knobs = voc_defaults if knobs == [55, 50, 2, 16] else knobs + voc_defaults[4:]
            if isinstance(knobs, list) and len(knobs) == 7:
                knobs = knobs + voc_defaults[7:]
            if isinstance(knobs, list) and len(knobs) == len(VOCODER_PARAMS):
                s["vocoder"] = [_finite_number(val, lo, hi, default)
                                for val, (_, _, lo, hi, default) in zip(knobs, VOCODER_PARAMS)]
                s["vocoder"][6] = 0
            else:
                s.pop("vocoder", None)
            s["tal_params"] = plugin_values(s.get("tal_params"))
            s["plugin"] = s["plugin"] if isinstance(s.get("plugin"), str) else ""
            chosen = s.get("plugin_params")
            s["plugin_params"] = {k: plugin_values(v) for k, v in chosen.items()} if isinstance(chosen, dict) else {}
            if s.get("harmony_register") not in (-2, -1, 0, 1, 2, 3):
                s.pop("harmony_register", None)
            s["volume"] = _finite_number(s.get("volume", 100), 0, 200, 100)
            s["stereo_width"] = _finite_number(s.get("stereo_width", 100), 0, 100, 100)
            s["tal_source_level"] = _finite_number(s.get("tal_source_level", 0), 0, 100, 0)
            for key, _, lo, hi, _, _, _ in MIC_DYNAMICS:
                default = defaults[key]
                value = s.get(key, default)
                s[key] = (float(value) if not isinstance(value, bool) and isinstance(value, (int, float))
                          and math.isfinite(value) and lo <= value <= hi else default)
            s["lead"] = _finite_number(s.get("lead", 70), 0, 100, 70)
            saved["strips"][i] = {**fresh, **s}
        saved.pop("backing", None)
        saved.pop("playback_mode", None)
        routes = saved.get("routes")
        if not isinstance(routes, list) or len(routes) != 6 or not all(r is None or isinstance(r, str) for r in routes):  # None: nothing, on purpose.
            raise ValueError()
        saved["ceiling"] = _finite_number(saved.get("ceiling", defaults["ceiling_db"]), -24, -1, defaults["ceiling_db"])
        if "bpm" in saved:
            saved["bpm"] = _finite_number(saved["bpm"], 20, 999, 126)
        for dict_key in ("splitVocalViews", "chains", "chain_folds", "scored_voices", "version_sounds",
                         "version_robots", "version_midi", "room_voice_choices", "named_playlists"):
            if dict_key in saved and not isinstance(saved[dict_key], dict):
                saved.pop(dict_key, None)
        saved.setdefault("splitVocalViews", {})
        if "playlist" in saved and not isinstance(saved["playlist"], dict):
            saved.pop("playlist", None)
        if "builder_previous_mix" in saved and not isinstance(saved["builder_previous_mix"], dict):
            saved.pop("builder_previous_mix", None)
        result.update(saved)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    library = library_files.root()
    if library and (library / "Mixes.json").is_file():
        try:
            mixes = library_files.read_json(library / "Mixes.json")
            if isinstance(mixes, dict):
                for key in library_files.MIX_KEYS:
                    if key in mixes and isinstance(mixes[key], dict):
                        result[key] = mixes[key]
        except (OSError, ValueError, TypeError):
            pass
    sounds = result.setdefault("version_sounds", {})
    sounds.update({key: without_lift(mix) for key, mix in sounds.items() if isinstance(mix, dict)})
    if isinstance(result.get("version_room_values"), dict):
        result["version_room_values"] = without_lift(result["version_room_values"])
    return result


def default_output_ports(ports):
    try:
        sink = subprocess.run(
            ["wpctl", "inspect", "@DEFAULT_AUDIO_SINK@"], capture_output=True,
            text=True, timeout=2, check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        sink = ""
    names = set(re.findall(r'(?:node\.(?:name|description|nick)) = "([^"]+)"', sink))
    devices = {}
    playback = {}
    for port in ports:
        device, _, channel = port.rpartition(":")
        if channel.lower().startswith("playback"):
            playback.setdefault(device, []).append(port)
        match = re.fullmatch(r"playback_(FL|FR|1|2)", channel, re.I)
        if match:
            side = 0 if match[1].upper() in ("FL", "1") else 1
            devices.setdefault(device, ["", ""])[side] = port
    for device, channels in playback.items():
        devices.setdefault(device, channels[:2])
    if not devices:
        return []

    def priority(device):
        return (device in names, len(devices[device]) == 2 and all(devices[device]), "dummy" not in device.lower())

    return devices[max(devices, key=priority)]


def update_label(widget, text):
    text = "" if text is None else str(text)
    if widget.get_label() != text:
        widget.set_label(text)


class Desk:
    offline = False  # A bounce waits for its plug-ins. The room never does.

    def __init__(self):
        self.builder_songs = {}
        self.broken_songs = {}
        self.builder_request = 0
        self.preparing_version = None
        self.session = settings()
        self.two_player = self.session.get("two_player") is True
        self.bpm_follow = self.session.get("bpm_follow", True) is not False
        self._tempo_ramp = None
        self._ramping_tempo = False
        self._pending_handoff = None
        self._continuous_load = False
        self.strips = self.session["strips"]
        self.scored_mics = {}
        self.audio = Audio()
        disk = self.audio.zone.finished.disk
        self.songs = disk.editions() if disk else calibrated_catalog(catalog())
        self.disk_keys = set(self.songs) if disk else set()
        self.audio.resources()
        self.audio.import_scores(self.songs)
        self.recordings, self.playlist_songs = self.audio.zone.scan_library({})
        self.songs.update(self.playlist_songs)
        if disk:
            self._library_stamp = disk.signature()
        self.library_scan = None
        self.audio.call("buffer", self.session.get("gpu_hops", 4))
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=4, thread_name_prefix="desk-play")
        self.prestage_pool = concurrent.futures.ThreadPoolExecutor(max_workers=2, thread_name_prefix="desk-prestage")
        self.bg_pool = concurrent.futures.ThreadPoolExecutor(max_workers=2, thread_name_prefix="desk-bg")
        self._prestaged_versions = {}
        self._prestaged_audio = {}
        self._configure_depth = 0
        self._configure_dirty = False
        self._defer_chain_rebuilds = 0
        self._chain_flush_id = 0
        self._last_skip_at = 0.0
        self._version_poll_task = None
        self.known_ports = None
        self.workers = [None] * 4
        self.worker_requests = [None] * 4
        self.epochs = [0] * 4
        self.worker_status = [""] * 4
        self.worker_start = [(0, 0)] * 4
        self.routes = [""] * 6
        self.ports_known = False
        self.loading = None
        self.ready = False
        self.backing = None
        self.selected_mix = None
        self.request = None
        self.pending = None
        self.source_seconds = 0
        self.loop_choices = {}
        self.slot_clocks = {}
        self.native_panes = {}
        self.tuning = {}
        self.mic_tones = [dict.fromkeys(TONE, 0) for _ in range(4)]
        self.actions = {}
        self.nudges = {}
        self.master_clock = None
        self.playing_slot = None
        self.active_source_slot = 1
        self.shown_source = (0, None)
        self.backing_slot = None
        self.seek_on_load = None
        self.resume_playing = False
        self.vocal_modes = []
        self.vocal_engines = []
        self.harmony_mixes = []
        self.mic_effects = []
        self.vocal_controls = []
        self.compressor_controls = []
        self.dynamics_controls = []
        self.lane_controls = []
        self.closed = False
        self.dirty = 0
        self.muted = False
        self.duration = 0
        self.updating = False
        self.vocoder_panels = []
        self.note_panels = []
        self.tal_panels = []
        self.plugin_panels = []
        self.window = Gtk.Window(title="Karaoke Playground 4")
        display = self.window.get_display()
        monitor = (display.get_primary_monitor() or display.get_monitor(0)) if display else None
        if monitor is not None:
            work = monitor.get_workarea()
            self.window.set_default_size(work.width, work.height)
        else:
            self.window.set_default_size(1280, 720)
        self.window.maximize()
        self.text_scale = clamp_text_scale(self.session.get("text_scale", 1.0))
        skin(self.window, self.text_scale)
        self.window.connect("destroy", self.close)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        self.window.add(outer)
        self.stage = Audience(self)
        header = Gtk.Box(spacing=6)
        self.midi_map = MidiMap(self.window, self.session, self.save, self.audio.lib)
        self.play = Gtk.Button()
        self.play_icon = Gtk.Image.new_from_icon_name("media-playback-start-symbolic", Gtk.IconSize.BUTTON)
        self.play.set_image(self.play_icon)
        self.play.get_accessible().set_name("Play")
        self.play.connect("clicked", lambda _: self.play_pause())
        self.play.midi_state = lambda: self.resume_playing if self.loading and not self.ready else self.audio.call("playing")
        self.play.set_tooltip_text("Play or pause (Space)")
        self.play.set_name("transport.play")
        self.playlist = PerformancePlaylist(self)
        self.library = SongLibrary()
        self.versions = VersionPane(self)
        self.song_gates = [-80.] * 4
        self.version_rack = VersionRack(self)
        self.test = TestMode(self)
        self.overdub = Overdub(self)
        self.sections = SectionControls(self)
        self.window.connect("key-press-event", self.transport_key)
        self.stage.connect("key-press-event", self.transport_key)
        default_ceiling = self.mic_defaults()["ceiling_db"]
        self.ceiling = Dial("Output ceiling", -24, -1, default_ceiling, default_ceiling, " dBFS", performance=True)
        self.ceiling.set_name("master.ceiling")
        self.ceiling.set_value(self.session["ceiling"])
        self.ceiling.connect("value-changed", self.master)
        self.playlist.add_button(header, "previous", "Back — Start this song again. In its first 3 seconds, go to the song before (Ctrl+Shift+←)",
                                 lambda: self.playlist.step(-1),
                                 "media-skip-backward-symbolic")
        header.pack_start(self.play, False, False, 0)
        self.playlist.add_button(header, "next", "Next song — Wait for a good place to leave this song, then change. Press again to change now (Ctrl+Shift+→)", lambda: self.playlist.step(1),
                                 "media-skip-forward-symbolic")
        self.dj = DjControls(self.audio, self.session, self.save)
        self.drums = DrumControls(self.audio, self.session, self.save)
        self.instruments = BackingInstruments(self.audio, self.session, self.save)
        self._pending_realvoc_stems = {}
        self.instruments.add_listener(self._resolve_pending_realvoc_stems)
        self._drum_trigger_epoch = 0
        self._drum_triggers_pending = False
        self.time = Gtk.Label(label="0:00")
        self.seek = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 0.01)
        self.seek.set_name("transport.seek")
        self.seek.midi_discrete = True
        self.seek.set_draw_value(False)
        self.seek.set_hexpand(True)
        self.seek.connect("value-changed", self.seek_change)
        self.quantization = "cycle"
        self.tempo = NumberField("Global BPM", 20, 999, 126)
        self.tempo.set_name("transport.bpm")
        self.tempo.set_tooltip_text("Global BPM — The speed everything plays at now. Drag up or down, or click and type. "
                                    "Hold Shift for steps of 0.1")
        saved_bpm = self.session.get("bpm", 126)
        self.tempo.set_value(_finite_number(saved_bpm, 20, 999, 126))
        self.audio.call("tempo", self.tempo.get_value())
        self.tempo.connect("value-changed", self.tempo_changed)
        self.jobs = SongImport(self)
        self.stage_show = StageShow(self)
        self.takes = TakeRecorder(self, (self.versions.library or STATE.parent) / "Takes")
        self.status = Gtk.Label(xalign=0)
        arrange(self, outer, header)
        self.library.rows.connect(
            "row-selected",
            lambda _, row: self.compose_view.show_song(row.key)
            if row and hasattr(row, "key") and hasattr(self, "compose_view") else None,
        )
        self.notice = Gtk.Label(xalign=0, ellipsize=3)
        self.notice.set_no_show_all(True)
        outer.pack_start(self.notice, False, False, 0)
        self.info = ""
        self.refresh_lists()
        self.update_pane_audio()
        self.audio_io_popover = self.build_devices()
        self.midi_map.discover(self.audio_io_popover)
        self.midi_map.discover(outer)
        GLib.timeout_add_seconds(5, self._poll_versions_async)
        GLib.timeout_add_seconds(10 if self.audio.zone.finished.disk else 15, self.refresh_recordings)
        self.window.show_all()
        if self.two_player:
            self.show_mic_tracks()
        self.configure()
        self.version_rack.select()
        self.restore_builder_mix()
        self.master()
        self.apply_mutes()
        self.seek.set_sensitive(False)
        if self.playlist.current:
            self.load_playlist_item(self.playlist.current, False)
        self._warm_song_folder_index()
        GLib.timeout_add(35, self.tick)

    def _warm_song_folder_index(self):
        from backing_instruments import _library_song_folder
        self.bg_pool.submit(_library_song_folder, "__warmup__")

    @property
    def active_mics(self):
        return (0, 3) if getattr(self, "two_player", False) else (0, 1, 2, 3)

    def show_mic_tracks(self):
        for lane in (1, 2):
            for widget in (self.mic_mix.mic_rows[lane], self.chains_view.mic_chains[lane],
                           self.route_labels[lane], self.device_choices[lane]):
                widget.set_no_show_all(self.two_player)
                widget.set_visible(not self.two_player)
            if self.two_player:
                self.overdub.arms[lane].set_active(False)
        if self.two_player:
            self.test.set_inputs([self.test.active[i] and i in self.active_mics for i in range(4)], start=False)
        self.mic_mix.solo_mic(None)
        self.stage_show.changed()
        self.stage_show.show_windows(self.conductor_bar() if self.master_clock else 0.)

    def toggle_two_player(self, button):
        self.two_player = self.session["two_player"] = button.get_active()
        self.show_mic_tracks()
        if self.audio.opened:
            if self.session["routes"][3] is not None and self.routes[3]:
                self.route(3, "", remember=False)
            self.autoroute()
            self.refresh_devices()
        self.apply_mutes()
        self.test.refresh()
        self.save()
        self.reload_performance()

    def reload_performance(self):
        # Reopen the same immutable version, retaining the position even in a hold.
        current = self.playlist.current
        source = self.songs.get(self.shown_source[1]) if self.loading and self.shown_source else self.backing
        version = self.pending_version if self.preparing_version else (source or {}).get("builderVersion")
        if version:
            self.compose_view.live.stop()
            play = self.version_autoplay if self.preparing_version else self.resume_playing or self.audio.call("playing")
            self.load_built_version(version, playlist=bool(current and current.get("version") == version),
                                    play=play, retain_position=True)
        else:
            self.configure()
        self.playlist.prestage_next()

    def mic_defaults(self):
        return load_mic_defaults(STATE)

    def reset_mic_dynamics(self, lane, kind=None):
        """Reset per-mic Gate/Comp/Limiter or Backing Ceiling to mic-defaults.json."""
        defs = self.mic_defaults()
        if lane is None or kind == "ceiling":
            self.ceiling.default = defs["ceiling_db"]
            self.ceiling.set_value(defs["ceiling_db"])
            return
        if kind in (None, "gate"):
            w = self.dynamics_controls[lane]["gate_db"]
            w.default = defs["gate_db"][lane]
            w.set_value(defs["gate_db"][lane])
        if kind in (None, "limiter"):
            w = self.dynamics_controls[lane]["limiter_db"]
            w.default = defs["limiter_db"]
            w.set_value(defs["limiter_db"])
        if kind in (None, "comp"):
            comp = self.compressor_controls[lane]
            cdefs = defs["compressor"]
            comp["enabled"].set_active(bool(cdefs["enabled"]))
            for field, _ in COMPRESSOR_FIELDS:
                w = comp[field]
                w.default = cdefs[field]
                w.set_value(cdefs[field])

    def save(self):
        if self.closed:
            return
        if self.dirty:
            GLib.source_remove(self.dirty)
        self.dirty = GLib.timeout_add(250, self.flush_pending)

    def flush_pending(self):
        self.dirty = 0
        if not self.closed:
            self.flush()
        return False

    def flush(self):
        # An explicit save supersedes the timer. A stale callback could
        # otherwise ask TAL for a scored mic after the engine was freed.
        if self.dirty:
            GLib.source_remove(self.dirty)
            self.dirty = 0
        if hasattr(self, "version_rack"):
            self.version_rack.capture()
        STATE.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE.with_name(STATE.name + f".{os.getpid()}.tmp")
        # Song assignments can be cleared on relaunch. Keep the original
        # unscored strip in the room and its active sound with its song.
        for lane, s in enumerate(self.strips):
            if s.get("auto_level", True):
                s["gain"] = round(self.audio.call("mic_gain_now", lane), 1)
        strips = list(self.strips)
        for lane, (key, room) in self.scored_mics.items():
            self.capture_scored_mic(lane, key)
            strips[lane] = dict(strips[lane], voice=room["voice"], tal_params=room["params"],
                                tal_source_level=room["source"],
                                vocoder=[room["wet"], *strips[lane]["vocoder"][1:]])
        tmp.write_text(json.dumps(dict(self.session, strips=strips), ensure_ascii=False))
        tmp.replace(STATE)
        if self.versions.library:
            mixes = {k:self.session[k] for k in library_files.MIX_KEYS if k in self.session}
            if mixes != getattr(self, "_saved_mixes", None):
                from copy import deepcopy
                library_files.write_json(self.versions.library / "Mixes.json", mixes)
                self._saved_mixes = deepcopy(mixes)
        return False

    def refresh_builder_lists(self, songs):
        """Update only built mic loops/families without rescanning the full library on every skip."""
        if not hasattr(self, "loops") or not hasattr(self, "song_families"):
            self.refresh_lists()
            return
        for key in list(self.loops):
            if key not in self.songs:
                self.loops.pop(key, None)
                self.song_families.pop(key, None)
                self.section_menus.pop(key, None)
        self.loops.update(backing_loops(songs))
        self.song_families.update({key: key for key in songs})

    def refresh_lists(self):
        self.loops = backing_loops(self.songs)
        self.audio.zone.bind(self.songs, self.loops)
        self.section_menus = {}
        self.browser_songs = {k:v for k,v in self.loops.items() if not self.songs[k].get("builderVersion")}
        self.versions.catalog(self.recordings, self.browser_songs)
        self.refresh_song_browser()
        groups = {family_key(self.songs[group]): group for group in self.loops}
        self.song_families = {
            key: groups[family_key(song)] for key, song in self.songs.items()
        }

    def refresh_song_browser(self):
        extra = dict(self.versions.extra)
        disk = self.audio.zone.finished.disk
        if disk:
            self.broken_songs = {"error:"+str(path): dict(title=path.parent.name,
                artist="⚠ " + error, available=(False,False,False))
                for path,error in disk.errors.items()}
            extra.update(self.broken_songs)
        extra.update(self.compose_view.catalog.refresh())
        self.library.show_catalog(self.songs, self.browser_songs, self.has_midi, extra)
        for key, item in self.compose_view.catalog.works.items():
            tips = []
            if path := item.get("path"):
                tips.append(str(path))
            if item.get("starred"):
                tips.append("★ Approved" if item.get("status") == "approved" else "★ Starred")
            elif item.get("status"):
                tips.append(f"Status: {item['status']}")
            if item.get("tags"):
                tips.append("Tags: " + ", ".join(item["tags"]))
            if item.get("error"):
                tips.append(item["error"])
            if tips and key in self.library.items:
                self.library.items[key].set_tooltip_text("\n".join(tips))
        if hasattr(self, "compose_view"):
            self.compose_view.refresh()

    def refresh_versions(self):
        if self.closed:
            return False
        if self.versions.update():
            self.refresh_song_browser()
        return True

    def _poll_versions_async(self):
        """Poll library files and version SQLite on bg_pool so GTK never stalls on os.walk."""
        if self.closed:
            return False
        if (self._version_poll_task is not None
                or self.preparing_version is not None
                or self.loading is not None
                or time.monotonic() - self._last_skip_at < 2.0):
            return True
        installed = frozenset(self.versions.installed)
        prev_rev = self.versions.revision
        prev_files = self.versions.files

        def worker():
            try:
                return self.versions._read_snapshot(installed, prev_rev, prev_files)
            except Exception:
                return None

        task = self._version_poll_task = self.bg_pool.submit(worker)

        def done(_):
            def apply():
                if self._version_poll_task is task:
                    self._version_poll_task = None
                if self.closed or task.cancelled():
                    return False
                snap = task.result()
                if snap is not None and self.versions._apply_snapshot(snap):
                    self.refresh_song_browser()
                return False
            GLib.idle_add(apply)

        task.add_done_callback(done)
        return True

    def refresh_recordings(self):
        if self.closed:
            return False
        if delayed := getattr(self, "_defer_song_reload", None):
            assigned = {strip[field] for strip in self.strips for field in ("anchor", "lyrics")}
            if delayed - assigned:
                self._library_stamp = None
                self._defer_song_reload = None
        if (self.library_scan is None
                and self.preparing_version is None
                and self.loading is None
                and time.monotonic() - self._last_skip_at >= 2.0):
            self.library_scan = self.bg_pool.submit(self._scan_recordings, self.playlist_songs)
            self.library_scan.add_done_callback(lambda task: GLib.idle_add(self.recordings_ready, task))
        return True

    def _scan_recordings(self, previous):
        zone = self.audio.zone
        disk = zone.finished.disk
        if disk:
            from migrate_library import receive_new
            receive_new(disk.library, zone.site)
            signature = disk.signature()
            if signature == getattr(self, "_library_stamp", None):
                return None
        recordings, songs = zone.scan_library(previous)
        editions = disk.editions(rescan=False) if disk else None
        return recordings, songs, editions, signature if disk else None

    def recordings_ready(self, task):
        self.library_scan = None
        if self.closed:
            return False
        try:
            result = task.result()
            if result is None:
                return False
            recordings, songs, editions, signature = result
        except (OSError, ValueError, KeyError, TypeError, concurrent.futures.CancelledError) as exc:
            self.info = f"Recording scan failed · {exc}"
            return False
        # Never replace clocks or remove a section under a live mic or pending launch.
        busy = {strip[field] for strip in self.strips for field in ("anchor", "lyrics")}
        for target in (self.request, self.selected_mix, self.pending and self.pending["target"]):
            if target:
                busy.add(target[0])
                loop = self.loops.get(target[0], {}).get(target[1])
                if loop is not None:
                    busy.add(loop.source)
        for key in busy & self.playlist_songs.keys():
            songs[key] = self.playlist_songs[key]
        disk = self.audio.zone.finished.disk
        if disk:
            self._library_stamp = signature
            self._defer_song_reload = busy & (self.disk_keys | self.playlist_songs.keys())
            # Leave the current cut playing even if the file is being replaced.
            for key in busy & self.disk_keys:
                editions[key] = self.songs[key]
            for key in self.disk_keys - editions.keys():
                self.songs.pop(key, None)
            self.disk_keys = set(editions)
            self.songs.update(editions)
            self.audio.import_scores(editions)
        if disk or recordings != self.recordings or songs != self.playlist_songs:
            for key in self.playlist_songs.keys() - songs.keys():
                self.songs.pop(key, None)
            self.recordings, self.playlist_songs = recordings, songs
            self.songs.update(songs)
            self.refresh_lists()
        return False

    def has_midi(self, key):
        if self.songs[key].get("playlist"):
            return True
        score = self.audio.backing_ids.get(key, self.songs[key].get("scoreId", key))
        return self.audio.zone.reference(key, "full") or (score and self.audio.call("has_carrier", score.encode()))

    def source_key(self, slot):
        mic = self.strips[slot - 1]
        anchor = mic["anchor"]
        if anchor in self.songs:
            return anchor
        lyrics = mic["lyrics"]
        return lyrics if lyrics in self.songs else None

    def assignment_changed(self, slot):
        key = self.source_key(slot)
        current = self.slot_clocks.get(slot)
        if current and current[0] != key:
            self.slot_clocks.pop(slot)
            self.actions.pop(slot, None)
            self.nudges.pop(slot, None)
        if not self.source_key(self.active_source_slot) and key:
            self.active_source_slot = slot
        self.select_source()
        if key and slot != self.shown_source[0]:
            try:
                self.slot_clock(slot, key)
            except (OSError, wave.Error) as error:
                self.info = str(error)
        self.update_pane_audio()

    def apply_mutes(self):
        self.audio.call("mute_lanes", sum(1 << i for i, s in enumerate(self.strips)
                                          if s["muted"] or i not in self.active_mics))

    def toggle_bpm_follow(self, button):
        enabled = bool(button.get_active())
        self.bpm_follow = self.session["bpm_follow"] = enabled
        if not enabled:
            self._tempo_ramp = None
        elif self.ready and self.backing and self.backing.get("bpm"):
            playing = bool(self.audio.call("playing"))
            self.apply_song_bpm(self.backing["bpm"], continuous=playing, bars=2.0)
        self.save()

    def _set_tempo_programmatic(self, bpm):
        if not math.isfinite(bpm) or bpm <= 0:
            return
        self._ramping_tempo = True
        try:
            self.tempo.set_value(bpm)
        finally:
            self._ramping_tempo = False

    def apply_song_bpm(self, target_bpm, *, continuous=False, bars=4.0):
        """Follow each song's tempo when BPM auto-adjust is on, or hold Global BPM steady when off."""
        if not target_bpm or not math.isfinite(target_bpm) or target_bpm <= 0:
            return
        if not self.bpm_follow:
            self._tempo_ramp = None
            return
        current_bpm = self.tempo.get_value()
        if not continuous or abs(target_bpm - current_bpm) < 0.05:
            self._tempo_ramp = None
            self._set_tempo_programmatic(target_bpm)
            self.save()
            return
        start_bar = self.conductor_bar() if (self.ready and self.master_clock) else None
        ramp_bars = max(0.5, float(bars))
        if self.ready and self.backing:
            song_bars = grid_position(self.backing, self.backing["end"]) - grid_position(self.backing, self.backing["start"])
            if math.isfinite(song_bars) and song_bars > 0.5:
                ramp_bars = min(ramp_bars, max(0.5, song_bars * 0.5))
        self._tempo_ramp = (start_bar, ramp_bars, float(current_bpm), float(target_bpm))

    def _step_tempo_ramp(self):
        if not self._tempo_ramp:
            return
        if not self.bpm_follow:
            self._tempo_ramp = None
            return
        if not (self.ready and self.master_clock and self.audio.call("playing")):
            return
        start_bar, ramp_bars, start_bpm, target_bpm = self._tempo_ramp
        now_bar = self.conductor_bar()
        if start_bar is None:
            if self.backing:
                song_bars = grid_position(self.backing, self.backing["end"]) - grid_position(self.backing, self.backing["start"])
                if math.isfinite(song_bars) and song_bars > 0.5:
                    ramp_bars = min(ramp_bars, max(0.5, song_bars * 0.5))
            self._tempo_ramp = (now_bar, ramp_bars, start_bpm, target_bpm)
            return
        if now_bar <= start_bar:
            return
        span = max(1e-6, ramp_bars)
        u = min(1.0, (now_bar - start_bar) / span)
        smooth = 0.5 * (1.0 - math.cos(math.pi * u))
        bpm = start_bpm + (target_bpm - start_bpm) * smooth
        self._set_tempo_programmatic(bpm)
        if u >= 1.0:
            self._tempo_ramp = None
            self.save()

    def tempo_changed(self, widget):
        bpm = widget.get_value()
        if not self._ramping_tempo:
            self._tempo_ramp = None
        self.audio.call("tempo", bpm)
        self.session["bpm"] = bpm
        if not self._ramping_tempo:
            self.save()

    def scheduling_time(self):
        period = max(1, self.audio.call("status", 0)) / 48000
        bar = self.conductor_bar() + period * self.tempo.get_value() / 240
        return self.master_clock.seconds(bar)

    def section_menu(self, family):
        if family not in self.section_menus:
            loops = self.loops[family]
            sections = [(round((loop.finish-loop.begin)*1000), loop.begin, key, loop.label)
                        for key, loop in loops.items() if isinstance(loop, SectionLoop)]
            if not isinstance(loops["full"], SectionLoop):
                sections.append((float("inf"), 0, "full", "Full song"))
            self.section_menus[family] = [(key,label) for _,_,key,label in sorted(
                sections, key=lambda r: (-r[0], r[2] != "full", r[1], r[3]))]
        return self.section_menus[family]

    def loop_choice(self, slot, key):
        saved_key, choice = self.loop_choices.get(slot, (None, None))
        family = self.song_families[key]
        if saved_key == key and choice in self.loops[family]:
            return choice
        return key if key != family and any(k == key for k, _ in self.section_menu(family)) else "full"

    @staticmethod
    @lru_cache(maxsize=100)
    def wave_duration(path):
        with wave.open(str(path), "rb") as wav:
            rate = wav.getframerate()
            if rate <= 0:
                raise wave.Error("Invalid WAV sample rate")
            return wav.getnframes() / rate

    def slot_region(self, slot, choice):
        key = self.source_key(slot)
        loop = self.loops[self.song_families[key]][choice]
        song = self.songs[loop.source]
        files = playback_files(song)
        path = files[self.strips[slot - 1]["playback_mode"] in DRUM_MIXES]
        if self.ready and path == self.active_path:
            seconds = self.source_seconds
        else:
            seconds = song["end"] if song.get("playlist") else self.wave_duration(path)
        return self.scored_region(self.song_families[key], choice, song, seconds)

    def scored_region(self, family, choice, song, seconds):
        if song.get("playlist"):
            self.audio.default_model(song)
        region = self.loops[family][choice].region(song, seconds)
        if choice == "full":
            region = self.sections.limit(region, seconds)
        reference = self.audio.zone.reference(family, choice)
        if not reference and song["id"] in self.audio.zone.defaults:
            span, default = self.audio.zone.defaults[song["id"]]
            if default[1] <= region["start"] + .002 and region["end"] <= default[1] + span + .004:
                reference = default
        if reference and not current_song(song):
            region["backingScoreId"], region["midiOptions"] = self.audio.model_score(song, reference)
        return region

    def conductor_bar(self):
        return self.master_clock.bar(self.elapsed()) if self.ready else 0.0

    def apply_slot_actions(self):
        now = self.conductor_bar()
        for slot, (key, choice, clock, edge) in list(self.actions.items()):
            if key != self.source_key(slot):
                del self.actions[slot]
            elif edge <= now + 1e-8 and slot != self.shown_source[0]:
                self.slot_clocks[slot] = (key, choice, clock)
                del self.actions[slot]

    def choose_loop(self, slot, choice):
        self.queue_moves((slot,), 0, choice)

    def partner_full_clock(self, slot, region, edge, *, include_same_part=False):
        """Find another singer's Full pass on the same recording."""
        for other, current in self.slot_clocks.items():
            if other == slot:
                continue
            move = self.actions.get(other)
            if move and move[3] <= edge + 1e-8:
                current = move[:3]
            key, choice, clock = current
            if (choice == "full" and key == self.source_key(other)
                    and (include_same_part or clock.region["id"] != region["id"])
                    and clock.region["track"] == region["track"]
                    and clock.region["start"] == region["start"] and clock.region["end"] == region["end"]):
                return clock
        return None

    def slot_clock(self, slot, key):
        """Give a newly assigned pane its own position on the room's bar grid."""
        current = self.slot_clocks.get(slot)
        if current and current[0] == key:
            return current
        choice = self.loop_choice(slot, key)
        region = self.slot_region(slot, choice)
        origin = grid_position(region, region["start"])
        if choice == "full":
            partner = self.partner_full_clock(slot, region, self.conductor_bar(), include_same_part=True)
            if partner:
                origin = partner.origin
        current = (key, choice, ClipClock(region, origin))
        self.slot_clocks[slot] = current
        return current

    def skip_bar(self, slot, bars):
        self.queue_moves((slot,), bars)

    def queue_moves(self, slots, bars, loop=None):
        self.builder_request += 1
        self.sync_launch()
        self.apply_slot_actions()
        moves = {}
        for slot in slots:
            key = self.source_key(slot)
            if not key:
                continue
            choice = loop or self.loop_choice(slot, key)
            try:
                current = self.slot_clock(slot, key)
                region = current[2].region if current[1] == choice else self.slot_region(slot, choice)
                moves[slot] = (choice, region)
            except (OSError, wave.Error) as error:
                self.info = str(error)
                return
        selected = self.shown_source[0]
        if selected in moves:
            self.cancel_launch()
        running = self.ready and self.audio.call("playing")
        now = self.conductor_bar()
        edge = now
        if running:
            elapsed = self.scheduling_time()
            edge = self.master_clock.bar(self.master_clock.next_edge(elapsed, self.quantization))
            # Further taps can edit a move already queued for the upcoming edge.
            for slot in moves:
                queued = self.actions.get(slot)
                if queued and now < queued[3] < edge:
                    edge = queued[3]
        for slot, (choice, region) in moves.items():
            self.plan_slot_move(slot, choice, region, bars, edge, running)
        if selected in moves:
            self.select_source()
        self.update_pane_audio()

    def plan_slot_move(self, slot, choice, region, bars, edge, running):
        current = self.slot_clocks[slot]
        key = current[0]
        selected = slot == self.shown_source[0]
        old = self.actions.get(slot)
        if selected and not bars and self.selected_mix and self.selected_mix[:2] == (self.song_families[key], choice):
            current = (key, choice, self.master_clock)
            self.slot_clocks[slot] = current
        base = old if old and old[:2] == (key, choice) else current
        origin = base[2].origin if base[:2] == (key, choice) else launch_origin(choice, edge)
        if choice == "full" and not bars and (partner := self.partner_full_clock(slot, region, edge)):
            origin = partner.origin
        clock = ClipClock(region, origin - bars)
        self.loop_choices[slot] = (key, choice)
        if bars and running:
            self.nudges[slot] = (self.nudges.get(slot, 0) if old else 0) + bars
        else:
            self.nudges.pop(slot, None)
        if current[:2] == (key, choice) and abs(current[2].origin - clock.origin) < 1e-8:
            self.actions.pop(slot, None)
        else:
            self.actions[slot] = (key, choice, clock, edge)
        if not selected and not running:
            self.slot_clocks[slot] = (key, choice, clock)
            self.actions.pop(slot, None)

    def pane_transport(self, index):
        """Use the pane's own loop while another source supplies the audio."""
        slot = index + 1
        current = self.slot_clocks.get(slot)
        if not self.ready or (slot == self.playing_slot and
                              not (current and current[2].after_pickup) and
                              (not self.pending or self.pending["slot"] == slot)):
            return self.backing, self.elapsed(), self.pending
        key = self.source_key(slot)
        move = self.actions.get(slot)
        if not current or current[0] != key:
            return self.backing, self.elapsed(), self.pending
        clock = current[2]
        now = self.conductor_bar()
        if clock.after_pickup and now >= clock.after_pickup.origin:
            clock = clock.after_pickup
        pending = None
        if move and move[0] == key:
            pending = dict(region=move[2].region, boundary=clock.seconds(move[3]),
                           offset=move[2].seconds(move[3]))
        return clock.region, clock.seconds(now), pending

    def update_pane_audio(self):
        rack = self.version_rack
        playing = self.ready and self.backing and self.backing.get("builderVersion") == rack.scope
        if rack.cues and playing:
            rack.cues.apply(self.backing["start"] + self.playhead_position())
        word_effects.publish(self, rack.cues if playing else None)
        moved = False
        for lane in range(4):
            slot = lane + 1
            current = self.slot_clocks.get(slot)
            move = self.actions.get(slot)
            key = self.source_key(slot)
            part = self.songs.get(self.test.song_key(lane), {})
            now = current[2] if current and current[0] == key else None
            then = move[2] if move and move[0] == key else None
            edge = move[3] if then else float("inf")
            if now and now.after_pickup and not then:
                then = now.after_pickup
                edge = then.origin
            signature = (now, then, edge, part.get("track"))
            if self.native_panes.get(slot) != signature:
                self.audio.call("pane_clock", lane, edge, *self.audio.clock_args(now, part.get("track")),
                                *self.audio.clock_args(then, part.get("track")))
                self.native_panes[slot] = signature
                moved = True
        if moved:
            self.refresh_voice_boxes()

    def _cancel_handoff(self):
        if self._pending_handoff is not None:
            self._pending_handoff = None
            self.audio.call("cancel")

    def cancel_launch(self):
        self.compose_view.live.transport_changed()
        self._cancel_handoff()
        if self.loading:
            self.loading.cancel()
            self.loading = None
        if self.pending:
            self.audio.call("cancel")
            self.sync_launch()
        self.pending = None
        self.request = None
        self.seek_on_load = None
        self.info = ""

    def select_source(self):
        slot = self.active_source_slot
        key = self.source_key(slot)
        if not key:
            candidates = [self.playing_slot, 1, 2, 3, 4]
            slot = next((i for i in candidates if i and self.source_key(i)), slot)
            key = self.source_key(slot)
        backing_slot = slot if key else None
        route_changed = backing_slot != self.backing_slot
        self.backing_slot = backing_slot
        if not key:
            self.audio.call("backing_enabled", False)
        family = self.song_families.get(key)
        same_selection = not route_changed and self.shown_source == (slot, key)
        self.shown_source = (slot, key)
        if not key:
            self.cancel_launch()
            self.info = "No backing selected"
            return
        choice = self.loop_choice(slot, key)
        target = (family, choice, self.strips[slot - 1]["playback_mode"])
        if same_selection and (self.request == target or (self.pending and self.pending["target"] == target)):
            return
        self.cancel_launch()
        self.info = ""
        previous = self.slot_clocks.get(slot)
        aligned = (not previous or previous[:2] != (key, choice) or not self.master_clock
                   or abs(previous[2].origin - self.master_clock.origin) < 1e-8)
        if target == self.selected_mix and aligned and slot not in self.actions:
            self.audio.call("active_lane", slot - 1)
            self.audio.call("backing_enabled", self.backing_slot is not None)
            self.playing_slot = slot
            self.slot_clocks[slot] = (key, choice, self.master_clock)
            return
        source = self.songs[self.loops[family][choice].source]
        full, stripped = playback_files(source)
        path = stripped if target[2] in DRUM_MIXES else full
        if not path.is_file():
            self.backing_unavailable(f"Missing {target[2]} backing for {source['label']} · {path}")
            return
        self.request = target
        self.info = "Preparing " + source["label"]
        if self.ready and self.active_path == path:
            self.install()
        else:
            stripped_mode = target[2] in DRUM_MIXES
            audio_key = self._audio_cache_key(source, path, stripped_mode)
            task = self._prestaged_audio.get(audio_key)
            if task is not None:
                # Refresh LRU order so rapid Next/Prev cueing stays instant in both directions.
                self._prestaged_audio.pop(audio_key, None)
                failed = task.done() and (task.cancelled() or task.exception() is not None)
                if failed or task.cancel():
                    # Discard failed tasks or still-queued pre-stage jobs; run on foreground pool.
                    task = None
                else:
                    self._prestaged_audio[audio_key] = task
            if task is None:
                task = self.pool.submit(
                    self._load_backing_prebuilt, source, path, stripped_mode
                )
                while len(self._prestaged_audio) >= 8:
                    old_key = next(iter(self._prestaged_audio))
                    self._evict_prestaged_audio(self._prestaged_audio.pop(old_key))
                self._prestaged_audio[audio_key] = task
            self.loading = task
            task.add_done_callback(lambda t: GLib.idle_add(self._install_if_ready, t))

    def _load_backing_prebuilt(self, source, path, stripped_mode):
        bed, loaded_stems = load_backing_with_stems(source, path, stripped=stripped_mode)
        if hasattr(self.audio, "build_recording") and bed is not None and len(bed):
            rec = self.audio.build_recording(bed, loaded_stems)
            if rec is not None:
                return rec
        return bed, loaded_stems

    def _install_if_ready(self, task):
        if not self.closed and self.loading is task and task.done():
            self.install()
        return False

    def _audio_cache_key(self, source, path, stripped):
        try:
            st = os.stat(path)
            stamp = (st.st_mtime_ns, st.st_size)
        except OSError:
            stamp = None
        return (source.get("track") or source.get("id"), str(path), stamp, bool(stripped), bool(self.two_player))

    def _evict_prestaged_audio(self, old_task):
        if not old_task.cancel() and old_task.done() and not old_task.cancelled():
            try:
                res = old_task.result()
                if isinstance(res, PrebuiltRecording):
                    res.release()
            except Exception:
                pass

    def _prestage_backing_audio(self, source, path, *, stripped=False):
        if self.closed or not path or not path.is_file():
            return
        audio_key = self._audio_cache_key(source, path, stripped)
        if audio_key in self._prestaged_audio:
            self._prestaged_audio[audio_key] = self._prestaged_audio.pop(audio_key)
            return
        while len(self._prestaged_audio) >= 8:
            old_key = next(iter(self._prestaged_audio))
            self._evict_prestaged_audio(self._prestaged_audio.pop(old_key))
        self._prestaged_audio[audio_key] = self.prestage_pool.submit(
            self._load_backing_prebuilt, source, path, stripped
        )

    def prestage_song_audio(self, key):
        """Pre-decode an upcoming original playlist song's backing and stems off the foreground pool."""
        if not key or self.closed or key not in self.songs:
            return
        family = self.song_families.get(key)
        loops = self.loops.get(family) if family else None
        if not loops:
            return
        choice = "full" if "full" in loops else next(iter(loops))
        source = self.songs.get(loops[choice].source)
        if not source:
            return
        stripped_mode = self.strips[0]["playback_mode"] in DRUM_MIXES
        full, stripped = playback_files(source)
        path = stripped if stripped_mode else full
        self._prestage_backing_audio(source, path, stripped=stripped_mode)

    def mic_sound(self, lane):
        s = self.strips[lane]
        return dict(voice=s["voice"], params=dict(s["tal_params"]),
                    wet=s["vocoder"][0], source=s["tal_source_level"])

    def apply_mic_sound(self, lane, sound):
        if not isinstance(sound, dict):
            return
        voice = sound.get("voice")
        if voice in VOICE_OPTIONS:
            self.strips[lane]["voice"] = voice
        params = sound.get("params")
        if isinstance(params, dict):
            self.tal_panels[lane].restore(params)
        panel = self.vocoder_panels[lane]
        if "wet" in sound and isinstance(sound["wet"], (int, float)) and math.isfinite(sound["wet"]):
            panel.controls[0].set_value(sound["wet"])
        if "source" in sound and isinstance(sound["source"], (int, float)) and math.isfinite(sound["source"]):
            panel.source.set_value(sound["source"])

    def capture_scored_mic(self, lane, key):
        bank = self.session.setdefault("scored_voices", {}).setdefault(key, {})
        sound = self.mic_sound(lane)
        if not self.audio.call("tal_ready", lane):
            sound["params"] = bank.get(str(lane), {}).get("params", {})
        bank[str(lane)] = sound

    def scored_mic(self, lane, key=None):
        """Follow the actual assigned score, leaving explicit room voices alone."""
        current = self.scored_mics.get(lane)
        if current:
            previous, room = current
            if previous == key:
                return
            self.capture_scored_mic(lane, previous)
            del self.scored_mics[lane]
            self.apply_mic_sound(lane, room)
        if not key or (self.version_rack.scope is None and
                       self.session.get("room_voice_choices", {}).get(str(lane))):
            return
        saved = self.session.get("scored_voices", {}).get(key, {}).get(str(lane))
        if not saved or saved.get("voice") not in VOICE_OPTIONS:
            if self.version_rack.scope is None and self.strips[lane]["voice"] not in (0, TAL_VOCODER):
                return
            wet, source = ROBOT_LEVELS[lane+1]
            # Recall existing per-recording mix edits from earlier desks.
            mix = self.session.get("version_sounds", {}).get("original:" + key, {})
            old = (mix.get(f"mic.{lane+1}.vocoder.0", 100), mix.get(f"mic.{lane+1}.tal_source_level", 0))
            if old != (100, 0):
                wet, source = old
            saved = dict(voice=TAL_VOCODER, params=self.tal_panels[lane].robot_patch(),
                         wet=wet, source=source)
        if saved["voice"] == TAL_VOCODER and not self.audio.call("tal_ready", lane):
            return
        self.scored_mics[lane] = (key, self.mic_sound(lane))
        self.apply_mic_sound(lane, saved)

    def release_scored_mics(self):
        for lane in list(self.scored_mics):
            self.scored_mic(lane)

    def get_lane_control(self, lane, key):
        if key == "gate_db":
            return self.song_gates[lane]
        if key in SWITCH_KEYS or key in DIAL_KEYS:
            widget = self.midi_map.maps.controls[f"mic.{lane+1}.{key}"].w
            return widget.get_active() if key in SWITCH_KEYS else widget.get_value()
        if key.startswith("tal."):
            return self.tal_panels[lane].by_name[key[4:].encode()].get_value()
        if key == "plugin_params":
            return self.plugin_panels[lane].snapshot()
        if key.startswith("plugin."):
            return self.plugin_panels[lane].dials[int(key[7:])].get_value()
        if key == "lead":
            return self.strips[lane]["lead"]
        if key == "voice":
            return self.strips[lane]["voice"]
        if key == "midi_hold":
            return self.strips[lane]["midi_hold"]
        if key == "vocal_mode":
            return self.vocal_modes[lane].get_active_id()
        if key == "vocal_engine":
            return self.vocal_engines[lane].get_active_id()
        if key == "tal_params":
            return dict(self.tal_panels[lane].saved)
        if key.startswith("tone."):
            return self.mic_tones[lane][key[5:]]
        if key == "backing.muted":
            return self.instruments.muted_names()
        if key == "backing.instrument_groups":
            return list(self.instruments.oke_groups) if self.instruments.oke_groups else None
        if key.startswith("backing.preset."):
            return self.instruments.get_group_state(key[15:]).get("preset_id")
        if key.startswith("backing.xy."):
            st = self.instruments.get_group_state(key[11:])
            return (st["x"], st["y"])
        if key.startswith("backing.intensity."):
            return self.instruments.get_group_state(key[18:])["intensity"]
        if key.startswith("backing.gain."):
            return self.instruments.get_group_state(key[13:])["gain"]
        if key.startswith("backing.group_mute."):
            gid = key[19:]
            grp = next((g for g in self.instruments.active_groups() if g["id"] == gid), None)
            return bool(grp and all(self.instruments.is_muted(self.instruments.stems[i]) for i in grp["stem_indices"]))
        if key == "realvoc_stems":
            return self.strips[lane].get("realvoc_stems", 0)
        if key.startswith("drums."):
            if key == "drums.enabled":
                return self.drums.enabled
            if key == "drums.kit":
                return self.drums.kit
            if key in self.drums.controls:
                return self.drums.controls[key].get_value()
        if on_screen(key):
            return self.strips[lane][key] if key in self.strips[lane] else self.stage_show.written.get(key)
        return None

    def set_mic_tone(self, lane, key, value):
        tone = self.mic_tones[lane]
        tone[key] = value
        self.audio.call("mic_tone", lane, *(tone[name] for name in TONE))

    def _resolve_pending_realvoc_stems(self):
        if not getattr(self.instruments, "stems", None) or not self._pending_realvoc_stems:
            return
        for lane, names in list(self._pending_realvoc_stems.items()):
            self.set_real_vocoder_stems(lane, names)

    def set_real_vocoder_stems(self, lane, value):
        if isinstance(value, (tuple, list, set)):
            stems = getattr(self.instruments, "stems", ()) or ()
            if not stems:
                self._pending_realvoc_stems[lane] = tuple(value)
                return
            self._pending_realvoc_stems.pop(lane, None)
            names = {" ".join(str(x).strip().casefold().split()) for x in value if str(x).strip()}
            mask = 0
            for idx, st in enumerate(stems):
                sid = " ".join(str(st.get("id", "")).strip().casefold().split())
                lbl = " ".join(str(st.get("label", "")).strip().casefold().split())
                if sid in names or (lbl and lbl in names):
                    mask |= 1 << idx
        else:
            self._pending_realvoc_stems.pop(lane, None)
            mask = max(0, min(255, int(value or 0)))
        self.strips[lane]["realvoc_stems"] = mask
        self.audio.call("mic_setting", lane, b"realvoc_stems", float(mask))
        chain = getattr(self, "mic_chains", None)
        if chain and 0 <= lane < len(chain) and chain[lane] is not None:
            if self.strips[lane].get("voice") == REAL_VOCODER:
                chain[lane].rebuild()
        self.save()

    def set_song_gate(self, lane, value):
        """The gate a song asks for, -80 for none. The Gate dial belongs to the mic and the room, so it stays put."""
        self.song_gates[lane] = value
        self.audio.call("song_gate", lane, value)

    def set_lane_control(self, lane, key, value):
        if key == "gate_db":
            self.set_song_gate(lane, value)
        elif key in SWITCH_KEYS or key in DIAL_KEYS:
            widget = self.midi_map.maps.controls[f"mic.{lane+1}.{key}"].w
            if key in SWITCH_KEYS:
                widget.set_active(bool(value))
            else:
                widget.set_value(value)
        elif key.startswith("tal."):
            self.tal_panels[lane].by_name[key[4:].encode()].set_value(value)
        elif key == "plugin_params":
            self.plugin_panels[lane].restore(value)
        elif key.startswith("plugin."):
            self.plugin_panels[lane].dials[int(key[7:])].set_value(value)
        elif key == "lead":
            self.strips[lane]["lead"] = value
            self.audio.call("lead_level", lane, value)
        elif key == "voice":
            if value != self.strips[lane]["voice"]:
                self.voice(lane, value)
        elif key == "midi_hold":
            self.strips[lane]["midi_hold"] = bool(value)
            self.configure()
        elif key == "vocal_mode":
            self.vocal_modes[lane].set_active_id(value)
        elif key == "vocal_engine":
            self.vocal_engines[lane].set_active_id(value)
        elif key == "tal_params":
            self.tal_panels[lane].restore(value)
        elif key == "tone.tune.follow":
            self.lane_controls[lane]["force_tune"].set_active(bool(value))
        elif key.startswith("tone."):
            self.set_mic_tone(lane, key[5:], value)
        elif key == "backing.muted":
            self.instruments.set_muted_names(value)
        elif key == "backing.instrument_groups":
            self.instruments.set_oke_groups(value)
        elif key.startswith("backing.preset."):
            self.instruments.apply_direct_preset(key[15:], str(value))
        elif key.startswith("backing.xy."):
            gid = key[11:]
            x, y = value
            self.instruments.set_group_xy(gid, float(x), float(y))
        elif key.startswith("backing.intensity."):
            self.instruments.set_group_intensity(key[18:], float(value))
        elif key.startswith("backing.gain."):
            self.instruments.set_group_gain(key[13:], float(value))
        elif key.startswith("backing.group_mute."):
            self.instruments.set_group_muted(key[19:], bool(value))
        elif key == "realvoc_stems":
            self.set_real_vocoder_stems(lane, value)
        elif key.startswith("drums."):
            if key == "drums.enabled":
                self.drums.set_enabled(bool(value))
            elif key == "drums.kit":
                self.drums.set_kit(int(value))
            elif key in self.drums.controls:
                self.drums.controls[key].set_value(float(value))
        elif on_screen(key):
            if key in self.strips[lane]:
                self.stage_effects.set(lane, key, value)
            else:
                self.stage_show.write_choice(key, value)

    def restore_builder_mix(self, *, keep_tempo=False):
        baseline = self.session.get("builder_previous_mix")
        if baseline:
            with self.batch_configure():
                if "leadVocalMode" in baseline:
                    self.vocal_modes[3].set_active_id(baseline["leadVocalMode"])
                backing_changed = False
                for lane, values in enumerate(baseline["lanes"]):
                    for name, value in values.items():
                        self.set_lane_control(lane, name, value)
                        if name.startswith(("drums.", "backing.")):
                            backing_changed = True
                if not keep_tempo:
                    self.tempo.set_value(baseline["tempo"])
                self.active_source_slot = baseline.get("slot", 1)
                del self.session["builder_previous_mix"]
                if backing_changed and hasattr(self, "chains_view"):
                    self.chains_view.backing_chain.rebuild()

    def prepare_robot_mixes(self, version, songs, lanes):
        """Pick the voice before activating the score, keeping room settings separate."""
        saved = self.session.get("version_robots", {}).get(version, {})
        mixes = {}
        for song in songs.values():
            if not song.get("builderBlends"):
                continue
            mic = song["builderMic"]
            i = mic - 1
            direct = next((v for v in song["builderBlends"] if v is not None), None)
            if direct is None:
                continue
            mixes[mic] = (round(100 * (1 - direct)), 0)
            if not song.get("builderRobotDefault"):
                continue
            previous = saved.get(str(mic), {})
            if song.get("builderDuetHold"):
                lanes[i]["midi_hold"] = self.strips[i]["midi_hold"]
                self.set_lane_control(i, "midi_hold", previous.get("midi_hold", True))
            voice = previous.get("voice", TAL_VOCODER)
            if voice not in VOICE_OPTIONS:
                voice = TAL_VOCODER
            if not self.audio.call("tal_ready", i):
                if voice == TAL_VOCODER:
                    song["robotFallback"] = True
                else:
                    song["robotVoice"] = voice
                continue
            song["robotVoice"] = voice
            panel = self.tal_panels[i]
            lanes[i]["tal_params"] = dict(panel.saved)
            panel.restore(previous.get("params", panel.robot_patch()))
            if voice == TAL_VOCODER:
                mixes[mic] = ROBOT_LEVELS[mic]
        return mixes

    def begin_builder_mix(self, version, songs, *, keep_tempo=False):
        take = next(iter(songs.values()))
        saved_room_tempo = (self.session.get("builder_previous_mix") or {}).get("tempo")
        self.release_scored_mics()
        self.version_rack.select()
        self.restore_builder_mix(keep_tempo=keep_tempo)
        controls = ("pulse.enabled", "delay.enabled", "reverb", "voice")
        lead_mics = {song["builderMic"] for song in songs.values() if song["builderLead"]}
        blended = {song["builderMic"] for song in songs.values() if song.get("builderBlends")}
        lanes = [{key: self.get_lane_control(i, key) for key in controls} for i in range(4)]
        for mic in lead_mics | blended:
            lanes[mic - 1]["vocal_mode"] = self.vocal_modes[mic - 1].get_active_id()
            if mic in lead_mics and take.get("leadVocalEngine"):
                lanes[mic - 1]["vocal_engine"] = self.vocal_engines[mic - 1].get_active_id()
        self.session["builder_previous_mix"] = dict(
            lanes=lanes,
            tempo=saved_room_tempo if saved_room_tempo is not None else self.tempo.get_value(),
            slot=self.active_source_slot,
        )
        robot_mixes = self.prepare_robot_mixes(version, songs, lanes)
        return lanes, robot_mixes

    def prestage_version(self, version):
        """Prepare a built version and pre-decode its backing audio on the pre-stage pool."""
        if not version or self.closed:
            return
        cache = getattr(self, "_prestaged_versions", None)
        if cache is None:
            cache = self._prestaged_versions = {}
        key = (version, self.two_player)
        if key in cache:
            cache[key] = cache.pop(key)
            return
        # Keep version metadata cache wide enough for a full continuous mix.
        while len(cache) >= 24:
            old_key = next(iter(cache))
            old_task = cache.pop(old_key)
            old_task.cancel()
        task = cache[key] = self.prestage_pool.submit(
            song_builder_desk.prepare_version, song_builder_desk.database_path(), version,
            two_player=self.two_player
        )

        def chain_audio(done_task):
            if self.closed or done_task.cancelled():
                return
            try:
                songs = done_task.result()
            except Exception:
                return
            first = next((s for s in songs.values() if s.get("builderMic") == 1), next(iter(songs.values()), None))
            if not first:
                return
            path = playback_files(first)[False]
            GLib.idle_add(lambda: (self._prestage_backing_audio(first, path, stripped=False), False)[1])

        task.add_done_callback(chain_audio)

    def load_built_version(self, version, *, playlist=False, play=False, retain_position=False):
        self.pending_version = version
        self.builder_request += 1
        token = self.builder_request
        self.preparing_version = token
        self.version_autoplay = play
        cache = getattr(self, "_prestaged_versions", None)
        item = self.playlist.current if playlist else None
        live_cues = item.get("liveCues") if item and item.get("version") == version else None
        cache_key = (version, self.two_player)
        task = cache.get(cache_key) if cache and live_cues is None else None
        if task is not None:
            cache.pop(cache_key, None)
            if task.cancel():
                # Still queued on prestage_pool; run immediately on foreground pool.
                task = None
            else:
                cache[cache_key] = task
        if task is None:
            self.info = "Preparing built song"
            options = {"two_player": True} if self.two_player else {}
            if live_cues is not None:
                options["live_cues"] = live_cues
            task = self.pool.submit(song_builder_desk.prepare_version, song_builder_desk.database_path(), version,
                                    **options)
            if cache is not None and live_cues is None:
                while len(cache) >= 24:
                    old_key = next(iter(cache))
                    old_task = cache.pop(old_key)
                    old_task.cancel()
                cache[cache_key] = task
        else:
            self.info = "Switching to pre-staged song"
        def finished():
            if self.closed or token != self.builder_request:
                if self.preparing_version == token:
                    self.preparing_version = None
                return False
            started_mix = False
            try:
                songs = {k: dict(v) for k, v in task.result().items()}
                take = next(iter(songs.values()))
                item = self.playlist.current if playlist else None
                if item and item.get("version") == version and "liveCues" in item:
                    take.update(okeText=item["pieceText"])
                events = plugin_controls.performance_cues(self, songs, take.get("micCues", ()))
                if not plugin_controls.ready(self, events):
                    GLib.timeout_add(30, finished)
                    return False
                cues = MicCues(self, events)
                resume = retain_position and self.ready and self.backing.get("builderVersion") == version
                chant = self.chant_choice.selected if resume else None
                if resume:
                    for song in songs.values():
                        if chant in song.get("chants", {}):
                            selected = song["chants"][chant]
                            song.update(selected)
                            take["okeRepeats"] = selected["okeRepeats"]
                    position = self.sections.position()
                    window, active = self.sections.window_span, self.sections.active_hold
                    released, enabled = self.sections.released_holds, self.sections.holds_enabled
                    testing = list(self.test.active)
                    tempo = self.tempo.get_value()
                self._defer_chain_rebuilds += 1
                try:
                    with self.batch_configure():
                        lanes, robot_mixes = self.begin_builder_mix(version, songs, keep_tempo=True)
                        started_mix = True
                        song_builder_desk.activate(self, songs, playlist=playlist, play=self.version_autoplay,
                                                   continuous=self._continuous_load)
                        self.chant_choice.reset(songs, selected=chant)
                        if resume:
                            self.tempo.set_value(tempo)
                            if window:
                                window = next((s for s in (*self.sections.holds, *self.sections.stops)
                                               if (s.start, s.end) == (window.start, window.end)), window)
                            self.sections.window_span, self.sections.active_hold = window, active
                            self.sections.released_holds, self.sections.holds_enabled = released, enabled
                            self.sections.syncing = True
                            self.sections.loop.set_active(bool(window))
                            self.sections.syncing = False
                            self.sections._sync_hold_ui()
                            self.seek_on_load = max(0., position - (window.entry if window else 0.))
                            if any(testing) and not self.test.all_sticky:
                                self.test.set_inputs(testing, start=False)
                        if not resume and item and (item.get("cueInBar") is not None or item.get("cueInSec") is not None):
                            import desk_cues
                            first_song = next((s for s in songs.values() if s.get("builderMic") == 1), take)
                            cue_pos = desk_cues.cue_target_seconds(
                                self, first_song, {"bar": item.get("cueInBar"), "time_sec": item.get("cueInSec")}
                            )
                            if cue_pos > 0.05:
                                self.seek_on_load = cue_pos
                        backing_mics = tuple(s["builderMic"] for s in songs.values() if not s["builderLead"])
                        self.version_rack.select(version, take["performanceControls"], title=take["builderVersionName"],
                                                 backing_mics=backing_mics, robot_mixes=robot_mixes)
                        if cues:
                            self.version_rack.cues = cues
                            span = self.sections.window_span or take.get("repeatForever")
                            cues.start(self.version_rack, lanes, position if resume else span.entry if span else 0.)
                    # Launch pre-built audio immediately before any Audio-screen chain UI rebuilds.
                    self.preparing_version = None
                    if self.loading is not None and self.loading.done():
                        self.install()
                finally:
                    self._defer_chain_rebuilds -= 1
                if (self._defer_chain_rebuilds == 0
                        and getattr(self, "current_screen", "audio") == "audio"
                        and hasattr(self, "chains_view")):
                    self._schedule_chain_flush()
                if hasattr(self, "compose_view"):
                    self.compose_view.show_now_playing_version(take)
            except Exception as exc:
                if started_mix:
                    self.version_rack.select()
                    self.restore_builder_mix()
                self.info = "Built song unavailable · " + str(exc)
            if self.preparing_version == token:
                self.preparing_version = None
            return False
        if task.done():
            finished()
        else:
            task.add_done_callback(lambda _: GLib.idle_add(finished))

    def reload_songs(self):
        disk = self.audio.zone.finished.disk
        self.songs = disk.editions() if disk else calibrated_catalog(catalog())
        self.disk_keys = set(self.songs) if disk else set()
        self.songs.update(self.builder_songs)
        self.audio.import_scores(self.songs)
        self.songs.update(self.playlist_songs)
        self.refresh_lists()
        self.configure()

    def init_mic_controls(self, i):
        """Create headless canonical DSP & MIDI controls for mic i (displayed via AudioChainsView)."""
        s = self.strips[i]
        defs = self.mic_defaults()
        comp_defs = defs["compressor"]
        mm = self.midi_map

        def change(key, v):
            if key in ("lyrics", "anchor"):
                self.set_song_assignment(i, key, v)
            else:
                s[key] = v
            self.configure()
            if key in ("lyrics", "anchor"):
                self.assignment_changed(i + 1)
            self.save()

        # Duet vocal part / split lyrics controls (preserved for duet workflow).
        vocal = Gtk.ComboBoxText()
        vocal.set_name(f"mic.{i+1}.vocal_part")
        vocal.get_accessible().set_name("Vocal part")
        vocal.set_tooltip_text("Choose the sung MIDI for this microphone by lyric colour")
        split = Gtk.ToggleButton(label="Split lyrics")
        split.set_name(f"mic.{i+1}.split_vocals")
        split.set_tooltip_text("Show each lyric colour in its own area for this song")
        vocal.family = split.family = None
        vocal.ids = ()
        def choose_part(widget):
            if widget.family and widget.get_active_id() is not None:
                s["vocal_parts"][widget.family] = widget.get_active_id()
                self.configure()
                self.save()
        def choose_layout(widget):
            if widget.family:
                self.session.setdefault("splitVocalViews", {})[widget.family] = widget.get_active()
                self.configure()
                self.save()
        vocal.handler = vocal.connect("changed", choose_part)
        split.handler = split.connect("toggled", choose_layout)
        self.vocal_controls.append((vocal, split))

        mode_select = Gtk.ComboBoxText()
        mode_select.set_name(f"mic.{i+1}.vocal_mode")
        mode_select.get_accessible().set_name(MIC_NAMES[i] + " vocal mode")
        for value, label in VOCAL_MODES.items():
            mode_select.append(value, label)
        mode_select.set_active_id(s["vocal_mode"])
        def select_vocal_mode(widget):
            value = widget.get_active_id()
            if value and value != s["vocal_mode"]:
                if s["anchor"] in ("natural", "autotune"):
                    s["anchor"] = "natural" if value == "off" else "autotune"
                change("vocal_mode", value)
        mode_select.connect("changed", select_vocal_mode)
        self.vocal_modes.append(mode_select)
        mm.register(mode_select)

        engine = Gtk.ComboBoxText()
        engine.set_name(f"mic.{i+1}.vocal_engine")
        engine.get_accessible().set_name(MIC_NAMES[i] + " tuning engine")
        for value, label in VOCAL_ENGINES.items():
            engine.append(value, label)
        engine.set_active_id(s["vocal_engine"])
        engine.connect("changed", lambda w: change("vocal_engine", w.get_active_id()))
        self.vocal_engines.append(engine)
        mm.register(engine)

        retune = Dial(MIC_NAMES[i] + " retune time", 0, 400, s["retune_ms"], 40, " ms")
        retune.set_name(f"mic.{i+1}.retune_ms")
        retune.connect("value-changed", lambda w: change("retune_ms", round(w.get_value())))
        mm.register(retune)

        force = Gtk.ToggleButton()
        force.set_name(f"mic.{i+1}.force_tune")
        force.get_accessible().set_name(MIC_NAMES[i] + " force to tune")
        force.set_tooltip_text("Force this mic to the recorded lead's exact pitch, slides, and vibrato")
        def force_tune(widget):
            self.set_mic_tone(i, "tune.follow", int(widget.get_active()))
            change("force_tune", widget.get_active())
        force.set_active(s["force_tune"])
        self.set_mic_tone(i, "tune.follow", int(s["force_tune"]))
        force.connect("toggled", force_tune)
        mm.register(force)

        lane_ctl = {"retune_ms": retune, "force_tune": force, "pulse_dials": [], "delay_dials": []}
        self.lane_controls.append(lane_ctl)

        self.harmony_mixes.append(HarmonyMix(self, i))
        self.mic_effects.append(MicEffects(self, i, MIC_NAMES[i]))
        self.vocoder_panels.append(VocoderControls(MIC_NAMES[i], i, s, self.audio, mm, self.save))
        self.note_panels.append(NoteControls(self, i, MIC_NAMES[i]))

        for key, label, low, high, default, unit in (
            ("semitones", "Semitones", -12, 12, 3, " st"),
            ("pitch_wet", "Wet %", 0, 100, 100, "%"),
        ):
            control = Dial(f"{MIC_NAMES[i]} pitch shift {label}", low, high, s[key], default, unit)
            control.set_name(f"mic.{i+1}.{key}")
            control.connect("value-changed", lambda w, k=key: change(k, round(w.get_value())))
            mm.register(control)
            lane_ctl[key] = control
        preserve = Gtk.CheckButton(label="Preserve formants")
        preserve.set_name(f"mic.{i+1}.preserve_formants")
        preserve.set_tooltip_text("Keep the singer's natural vocal timbre when shifting pitch")
        preserve.set_active(s["preserve_formants"])
        preserve.connect("toggled", lambda w: change("preserve_formants", w.get_active()))
        mm.register(preserve)
        lane_ctl["preserve_formants"] = preserve

        names = (
            ("pulse", "Pulse", (0, 1, 2, 3, 7)),
            ("delay", "Delay", (4, 5, 6)),
            ("compressor", "Comp", (8, 9, 10, 11, 12, 13)),
        )
        units = (
            "%", "%", "%", "%", "beat", "%", "%", "%",
            " dB", ":1", " ms", " ms", " dB", " dB",
        )
        compression = {}
        self.compressor_controls.append(compression)
        effect_tips = {
            "pulse": "Enable or bypass rhythmic volume pulsing on this mic",
            "delay": "Enable or bypass tempo-synced echo on this mic",
            "compressor": "Enable or bypass compression and auto-leveling on this mic",
        }
        for effect, tab, parameters in names:
            toggle = Gtk.CheckButton(label=tab)
            toggle.set_name(f"mic.{i + 1}.{effect}.enabled")
            toggle.set_tooltip_text(effect_tips[effect])
            if effect == "compressor":
                compression["enabled"] = toggle
            elif effect == "pulse":
                lane_ctl["pulse_enabled"] = toggle
            elif effect == "delay":
                lane_ctl["delay_enabled"] = toggle
            toggle.set_active(s[effect])
            toggle.connect("toggled", lambda b, k=effect: change(k, b.get_active()))
            mm.register(toggle)
            for j in parameters:
                name, lo, hi, default = DESK_PARAMS[j]
                if effect == "compressor":
                    key = COMPRESSOR_FIELDS[j - 8][0]
                    default = comp_defs[key]
                value = Dial(f"{MIC_NAMES[i]} {name}", lo, hi, s["values"][j], default, units[j])
                if effect == "compressor":
                    key = COMPRESSOR_FIELDS[j - 8][0]
                    compression[key] = value
                    value.set_name(f"mic.{i + 1}.compressor.{key}")
                elif effect == "pulse":
                    value.set_name(f"mic.{i + 1}.values.{j}")
                    lane_ctl["pulse_dials"].append((name, value))
                elif effect == "delay":
                    value.set_name(f"mic.{i + 1}.values.{j}")
                    lane_ctl["delay_dials"].append((name, value))
                def adjusted(w, n=j):
                    s["values"][n] = w.get_value()
                    self.configure()
                    self.save()
                value.connect("value-changed", adjusted)
                mm.register(value)

        dynamics = {}
        self.dynamics_controls.append(dynamics)
        for key, label, lo, hi, _, off, hint in MIC_DYNAMICS:
            default = defs[key][i] if isinstance(defs[key], list) else defs[key]
            dial = Dial(
                f"{MIC_NAMES[i]} {label}", lo, hi, s[key], default, " dB",
                formatter=lambda v, off=off: "Off" if v == off else f"{v:.0f} dB",
            )
            dial.set_name(f"mic.{i + 1}.{key}")
            dial.set_tooltip_text(hint + " Double-click to reset to calibrated default.")
            dial.connect("value-changed", lambda w, k=key: change(k, w.get_value()))
            dynamics[key] = dial
            mm.register(dial)

        self.audio.call("mic_base_gain", i, defs["gain_db"][i])
        self.audio.call("mic_gain", i, s["gain"])
        self.audio.call("mic_auto_level", i, s.get("auto_level", True))

        room = Dial(f"{MIC_NAMES[i]} room reverb", 0, 65, s["reverb"], 0, "%")
        room.set_name(f"mic.{i + 1}.reverb")
        room.connect("value-changed", lambda w: change("reverb", round(w.get_value())))
        lane_ctl["reverb"] = room
        mm.register(room)

        tal = TalControls(self.audio, i, self.strips[i]["tal_params"], self.save, mm)
        self.tal_panels.append(tal)
        self.plugin_panels.append(PluginControls(self, i))

    def set_song_assignment(self, lane, field, value):
        self.builder_request += 1
        self.strips[lane][field] = value
        if field == "anchor" and value in ("natural", "autotune"):
            self.vocal_modes[lane].set_active_id("off" if value == "natural" else "autotune")
        if hasattr(self, "playlist"):
            self.playlist.remember_assignment(lane, field, value)

    def _schedule_chain_flush(self):
        """Rebuild dirty Audio-screen chains incrementally on idle ticks so rapid skips stay instant."""
        if self.closed or self._chain_flush_id:
            return

        def step():
            self._chain_flush_id = 0
            if (self.closed or self._defer_chain_rebuilds > 0
                    or getattr(self, "current_screen", "audio") != "audio"
                    or not hasattr(self, "chains_view")):
                return False
            for chain in self.chains_view.chains:
                if getattr(chain, "_dirty", False):
                    chain.rebuild(force=True)
                    if any(getattr(c, "_dirty", False) for c in self.chains_view.chains):
                        self._chain_flush_id = GLib.idle_add(step)
                    return False
            return False

        self._chain_flush_id = GLib.idle_add(step)

    def load_playlist_item(self, item, play):
        self._last_skip_at = time.monotonic()
        self._continuous_load = bool(self.ready and self.audio.call("playing") and play)
        self._tempo_ramp = None
        self._cancel_handoff()
        self.compose_view.live.stop()
        # A playlist change starts a new performance from its downbeat. Discard
        # outstanding section launches and decodes on the outgoing song clock.
        self.builder_request += 1
        self.preparing_version = None
        self.audio.call("transport", 0, False)
        replacing_with_built = bool(
            item and (item.get("version") or self.playlist.needs_arrange(item))
        )
        with self.batch_configure(flush=not replacing_with_built):
            self.sections.reset()
            self.chant_choice.reset()
            self.release_scored_mics()
            self.version_rack.select()
            self.restore_builder_mix(keep_tempo=item is not None)
            self.cancel_launch()
            self.ready = self.resume_playing = self.test.start_when_ready = False
            self.playing_slot = self.selected_mix = self.backing = self.master_clock = None
            self.active_path = self.active_assignment = self.backing_slot = None
            self.duration = 0
            self.shown_source = (0, None)
            self.slot_clocks.clear()
            self.loop_choices.clear()
            self.actions.clear()
            self.nudges.clear()
        if item and item.get("version"):
            self.load_built_version(item["version"], playlist=True, play=play)
            return
        if item and self.playlist.needs_arrange(item):
            self.pending_version = None
            self.preparing_version = self.builder_request
            self.version_autoplay = play
            self.info = "Preparing " + item["label"]
            self.playlist.prepare_node(item, background=False)
            return
        key = item["song"] if item and item["song"] in self.songs else None
        targets = item.get("targets", {}) if key else {}
        if key:
            self.version_rack.select("original:" + key)
        modes = self.session.get("playlist_hear_modes", {})
        for i, mic in enumerate(self.strips):
            saved = targets.get(str(i), {})
            lyrics = saved.get("lyrics")
            mic["lyrics"] = lyrics if lyrics in self.songs else key
            anchor = saved.get("anchor")
            default = modes.get(str(i), key or "natural")
            mic["anchor"] = anchor if anchor in self.songs or anchor in ("natural", "autotune") else default
        for i, mic in enumerate(self.strips):
            if resolve(self.strips, i) is None:
                mic["anchor"] = key or "natural"
        self.configure()
        if key:
            if self._continuous_load and self.songs[key].get("bpm"):
                self.apply_song_bpm(self.songs[key]["bpm"], continuous=True)
            self.resume_playing = play and self.open_audio()
            self.active_source_slot = 1
            for slot in (1, 2, 3, 4):
                self.assignment_changed(slot)
            if item and (item.get("cueInBar") is not None or item.get("cueInSec") is not None):
                import desk_cues
                cue_pos = desk_cues.cue_target_seconds(
                    self, self.songs.get(key), {"bar": item.get("cueInBar"), "time_sec": item.get("cueInSec")}
                )
                if cue_pos > 0.05:
                    self.seek_on_load = cue_pos
            if hasattr(self, "compose_view"):
                self.compose_view.show_now_playing(key)
            self.chant_choice.on_song_loaded()
        elif item:
            self.info = "Unavailable · " + item["label"]
        self.update_pane_audio()
        self.test.apply_sticky()

    def tuning_key(self, lane):
        source = resolve(self.strips, lane)
        song = self.songs.get(source["anchor"]) or self.songs.get(source["lyrics"], {})
        if self.ready:
            leader = next(i for i, strip in enumerate(self.strips) if strip is source)
            clip, elapsed, _ = self.pane_transport(leader)
            if clip and clip.get("id") and (not song or family_key(clip) == family_key(song)):
                return playback_key(vocal_key_source(self.songs.get(clip["id"], clip)), clip["start"] + position(clip, elapsed))
            if clip and clip.get("id") and song:
                return playback_key(vocal_key_source(song), lyric_position(song, clip, elapsed))
        return playback_key(vocal_key_source(song))

    def pitch_mask(self, lane):
        return vocal_scale_mask(self.tuning_key(lane)) if self.strips[lane]["vocal_mode"] != "off" else 0

    def configure_pitch(self, lane, carrier, key):
        strip = self.strips[lane]
        force = self.plugin_panels[lane].score is not None
        scale = vocal_scale_mask(key)
        mask = scale if not force and strip["vocal_mode"] != "off" else 0
        if strip["voice"] == PITCH_SHIFT:
            self.audio.call("pitch_shift", lane, strip["semitones"], strip["pitch_wet"], strip["preserve_formants"])
        chart_source = self.songs.get(resolve(self.strips, lane)["lyrics"], {})
        use_chart = not force and (chart_source.get("builderLead", True) or strip["voice"] == 0)
        self.audio.call("live_vocals", lane, strip["retune_ms"], strip["vocal_mode"] == "autoharmony" and use_chart, scale)
        flags = (int(strip["pulse"]) | int(strip["delay"]) << 1 |
                 int(strip["compressor"]) << 2 | int(strip["midi_hold"]) << 3 |
                 int(strip["vocal_engine"] == "rubberband") << 4)
        self.audio.call("mic_dynamics", lane, strip["gate_db"], strip["limiter_db"])
        song = self.songs.get(strip["lyrics"], {})
        voice = PLUGIN_VOICE if force else strip["voice"]
        if song.get("builderGlobalVoice"):
            voice = VOICE_IDS[song["builderGlobalVoice"]]
        audio_carrier = carrier
        if voice in LIVE_VOICES and song.get("builderLead") and carrier == song.get("scoreId"):
            audio_carrier = ""
        self.audio.call("config", lane, voice, audio_carrier.encode(), mask, flags,
                        (C.c_float * 14)(*strip["values"]))
        self.tuning[lane] = (carrier, key)

    def vocal_choice(self, i, carrier_song, lyric_song):
        vocal, split = self.vocal_controls[i]
        ids = tuple(carrier_song.get("vocalLeads", {}))
        vocal.family = family_key(carrier_song) if ids else None
        preferred = self.strips[i].get("vocal_parts", {}).get(vocal.family)
        with vocal.handler_block(vocal.handler):
            if ids != vocal.ids:
                vocal.remove_all()
                vocal.append("", "Arrangement")
                for n, ident in enumerate(ids):
                    vocal.append(ident, colour(n)[0])
                vocal.ids = ids
            vocal.set_active_id(preferred if preferred in ids else "")
        vocal.set_visible(bool(ids))
        split.family = family_key(lyric_song) if lyric_song and lyric_song.get("vocalLeads") else None
        with split.handler_block(split.handler):
            split.set_active(bool(self.session.get("splitVocalViews", {}).get(split.family)))
        split.set_visible(bool(split.family))
        return self.audio.voice_slots.get(preferred) if preferred in ids else None

    @contextmanager
    def batch_configure(self, *, flush=True):
        """Coalesce bursts of configure() and chain rebuild calls during song switches."""
        self._configure_depth += 1
        self._defer_chain_rebuilds += 1
        try:
            yield
        finally:
            self._configure_depth -= 1
            if self._configure_depth == 0 and self._configure_dirty:
                self._configure_dirty = False
                if flush:
                    self.configure()
            self._defer_chain_rebuilds -= 1
            if (flush and self._defer_chain_rebuilds == 0
                    and getattr(self, "current_screen", "audio") == "audio"
                    and hasattr(self, "chains_view")
                    and hasattr(self.chains_view, "flush_dirty")):
                self.chains_view.flush_dirty()

    def configure(self):
        if self._configure_depth > 0:
            self._configure_dirty = True
            return
        self.carrier_names = []
        for i, s in enumerate(self.strips):
            source = resolve(self.strips, i)
            carrier = carrier_id(source, self.audio)
            carrier_song = self.songs.get(carrier) or self.songs.get(source["anchor"]) or self.songs.get(source["lyrics"], {})
            if carrier in self.songs:
                self.audio.default_model(self.songs[carrier])
            score_id = self.songs.get(carrier, {}).get("scoreId", carrier)
            loaded_id = self.audio.backing_ids.get(carrier, score_id)
            part_slot = self.vocal_choice(i, carrier_song, self.songs.get(s["lyrics"]))
            midi_slot = part_slot or 0
            self.audio.call("midi_version", i, midi_slot)
            has_carrier = self.audio.call("has_carrier", loaded_id.encode())
            self.note_panels[i].bind(carrier_song if has_carrier and carrier_song.get("builderEnvelopeParts") else None)
            scored = 0
            if (i < 3 or self.force_midi) and not self.session.get("builder_previous_mix"):
                # A carrier can be registered with an empty arrangement. TAL
                # needs pitched notes on the selected MIDI track to sing.
                scored = (has_carrier and not carrier_song.get("builderVersion") and
                          self.audio.call("export_notes", loaded_id.encode(), midi_slot, None, 0))
                if i < 3:
                    self.scored_mic(i, carrier if scored else None)
            force = self.force_midi and s["voice"] in (1, VOCODER_HOLD, TAL_VOCODER, TALK_BOX)
            self.plugin_panels[i].follow_score(loaded_id, midi_slot, scored if force else 0)
            display_key = carrier if carrier in self.audio.backing_ids else score_id
            self.carrier_names.append(display_key if has_carrier else None)
            leader = next(index for index, strip in enumerate(self.strips) if strip is source)
            self.audio.call("carrier_clock", i, leader, carrier_song.get("bpm", 0))
            key = self.tuning_key(i)
            self.audio.call("lead_level", i, s.get("lead", 70))
            self.audio.call("reverb", i, s["reverb"] / 100)
            self.configure_pitch(i, loaded_id, key)
            self.vocal_engines[i].set_sensitive(s["vocal_mode"] != "off" and s["voice"] != RUBBER_CHORD)
        self.version_rack.refresh_robots()
        self.refresh_voice_boxes()

    def tuning_extras(self, lane):
        """Whether what this mic sings to has written harmonies, and a measured pitch to force it to."""
        clip = self.pane_transport(lane)[0] or self.songs.get(self.strips[lane]["lyrics"]) or {}
        part = self.vocal_controls[lane][0].get_active_id()
        chart = clip.get("backingHarmonyByLead", {}).get(part) if part else harmony_chart(clip)
        return bool(chart), bool(clip.get("leadPitch"))

    def refresh_voice_boxes(self):
        if not hasattr(self, "chains_view"):
            return
        sigs = tuple((s["voice"], s["vocal_mode"], s["vocal_engine"], p.song and p.song["id"],
                      s["force_tune"], self.tuning_extras(i))
                     for i, (s, p) in enumerate(zip(self.strips, self.note_panels)))
        prev = getattr(self, "_chain_voice_sig", None)
        if sigs != prev:
            self._chain_voice_sig = sigs
            for i, chain in enumerate(self.chains_view.mic_chains):
                if prev is None or sigs[i] != prev[i]:
                    chain.rebuild()

    def master(self, *_):
        self.muted = False
        self.session["muted"] = False
        self.session["ceiling"] = self.ceiling.get_value()
        self.audio.call("master", self.session["ceiling"], False)
        self.save()

    def elapsed(self):
        return self.audio.call("clock") / 48000 if self.ready else 0.0

    def hold_state(self):
        """Current holding-pattern / loop state exposed to the Audience window and stage bridge."""
        sections = getattr(self, "sections", None)
        if sections is not None and hasattr(sections, "hold_state"):
            return sections.hold_state()
        return dict(active=False, kind=None, label="", start_bar=None, end_bar=None)

    def install(self):
        if self.request is None:
            return
        target, self.request = self.request, None
        task, self.loading = self.loading, None
        seek, self.seek_on_load = self.seek_on_load, None
        family, choice, mode = target
        item = self.loops[family][choice]
        song = self.songs[item.source]
        try:
            loaded = task.result() if task else (None, None)
            if isinstance(loaded, PrebuiltRecording):
                seconds = loaded.seconds
                region = self.scored_region(family, choice, song, seconds)
                if self.playlist.current and choice == "full" and not (
                        self.sections.window_span and self.sections.version == region.get("builderVersion")):
                    region["loop"] = False
                if not self.audio.prepare_prebuilt(loaded, region):
                    raise ValueError("Backing contains no audio in this cut")
                self.instruments.set_stems(loaded.stem_metas, song_key=item.source)
            else:
                if isinstance(loaded, tuple):
                    bed, loaded_stems = loaded
                else:
                    bed, loaded_stems = loaded, []
                seconds = len(bed) / 96000 if task else self.source_seconds
                region = self.scored_region(family, choice, song, seconds)
                if self.playlist.current and choice == "full" and not (
                        self.sections.window_span and self.sections.version == region.get("builderVersion")):
                    region["loop"] = False
                if not self.audio.prepare_track(bed, None, region):
                    raise ValueError("Backing contains no audio in this cut")
                if task is not None:
                    if loaded_stems:
                        self.audio.stage_backing_stems([(pcm, meta["isDrums"]) for meta, pcm in loaded_stems])
                        for s_idx, (meta, _pcm) in enumerate(loaded_stems):
                            if meta.get("obp"):
                                self.audio.stage_stem_partials(s_idx, meta["obp"])
                            if meta.get("midi") and not meta.get("isDrums"):
                                from backing_instruments import load_stem_midi_notes
                                notes = load_stem_midi_notes(Path(meta["midi"]), meta.get("id", ""), meta.get("label", ""))
                                if notes:
                                    self.audio.stage_stem_midi(s_idx, notes)
                        self.instruments.set_stems([meta for meta, _ in loaded_stems], song_key=item.source)
                    else:
                        self.instruments.set_stems([], song_key=item.source)
            playing = bool(self.audio.call("playing")) if self.ready else self.resume_playing
            pos = self.elapsed()
            boundary = -1
            same_loop = self.selected_mix and target[:2] == self.selected_mix[:2]
            slot, key = self.shown_source
            move = self.actions.get(slot)
            now = self.conductor_bar()
            edge = now if self.ready else grid_position(region, region["start"])
            if playing and self.ready and seek is None and (not same_loop or move or slot != self.playing_slot):
                future = self.scheduling_time()
                at = self.master_clock.next_edge(future, self.quantization)
                # All panes already have this musical boundary. The period
                # guard is needed when choosing a new edge, only once per tap.
                if move and self.master_clock.seconds(move[3]) > pos:
                    at = self.master_clock.seconds(move[3])
                boundary = round(at * 48000)
                edge = self.master_clock.bar(at)
            previous = self.slot_clocks.get(slot)
            if move:
                pos = move[2].seconds(edge)
            elif previous and previous[:2] == (key, choice):
                pos = previous[2].seconds(edge)
            elif choice == "full" and (partner := self.partner_full_clock(slot, region, edge)):
                pos = partner.seconds(edge)
            elif choice in ("teaser", "main"):
                pos = ClipClock(region, launch_origin(choice, edge)).seconds(edge)
            elif boundary >= 0:
                pos = 0
            elif self.ready and self.active_assignment != key:
                pos = max(0, lyric_position(song, self.backing, pos) - region["start"])
            elif not same_loop:
                pos = 0
            length = region["end"] - region["start"]
            length_frames = round(length * 48000)
            if length_frames <= 0:
                raise ValueError("Selected region has zero length")
            pos = (round(pos * 48000) % length_frames) / 48000
            if self.ready:
                outgoing = boundary / 48000 if boundary >= 0 else self.elapsed()
                region["turn_offset"] = transport_bar(self.backing, outgoing) - transport_bar(region, pos)
            clock = self.sections.clock(region, edge - ClipClock(region).bar(pos))
            if seek is not None:
                pos = min(seek, length)
            elif self._continuous_load and boundary < 0 and choice == "full" and pos == 0:
                pos = min(entry_downbeat(song, region), max(0.0, length - 0.01))
            self.audio.call("stage_lane", slot - 1)
            self.audio.call("stage_backing_enabled", self.backing_slot is not None)
            self.audio.call("stage_backing_mix", mode != "carrier", mode in MIDI_MIXES)
            self.audio.call("stage_clock", *self.audio.clock_args(clock))
            token = self.audio.call("launch_at", boundary, round(pos * 48000))
            if not token:
                self.select_source()
                return
            if boundary < 0:
                self.audio.call("transport", 0, playing)
            self.pending = dict(target=target, region=region, token=token, clock=clock,
                                seconds=seconds, assignment=key, slot=slot,
                                boundary=boundary / 48000, offset=pos)
            self.sync_launch()
        except Exception as exc:
            if task is not None:
                for k, v in list(self._prestaged_audio.items()):
                    if v is task:
                        self._prestaged_audio.pop(k, None)
            self.backing_unavailable("Backing unavailable · " + str(exc))

    def _refresh_drum_triggers(self, song):
        """Load cached Hybrid drum triggers for the active backing song off the GTK thread."""
        if not isinstance(song, dict):
            return
        key = str(song.get("id") or song.get("track") or song.get("bed") or "")
        if key and key == self.drums.loaded_song_key:
            return
        self._drum_trigger_epoch += 1
        self._drum_triggers_pending = True
        epoch = self._drum_trigger_epoch
        song_snap = dict(song)

        def worker():
            try:
                hits = load_song_drum_hits(song_snap)
            except Exception:
                hits = []

            def apply():
                if self.closed or epoch != self._drum_trigger_epoch:
                    return False
                self._drum_triggers_pending = False
                self.audio.set_drum_hits(hits)
                kicks = sum(1 for _, v, _ in hits if v == 0)
                snares = sum(1 for _, v, _ in hits if v == 1)
                hats = sum(1 for _, v, _ in hits if v in (2, 3))
                self.drums.set_hit_counts(kicks, snares, hats, song_key=key)
                return False

            GLib.idle_add(apply)

        self.bg_pool.submit(worker)

    def backing_unavailable(self, message):
        self.resume_playing = False
        self.audio.call("backing_enabled", False)
        self.backing_slot = None
        self.info = message

    def stage_clocks(self, clock, panes, position):
        self.compose_view.live.transport_changed()
        self._cancel_handoff()
        if not self.audio.prepare_track(None, None, clock.region):
            raise ValueError("This backing has no playable bars")
        self.slot_clocks = panes
        self.master_clock, self.backing = clock, clock.region
        self.duration = self.backing["end"] - self.backing["start"]
        self.updating = True
        self.seek.set_range(0, self.duration)
        self.updating = False
        self.audio.call("stage_lane", (self.playing_slot - 1) if self.playing_slot is not None else -1)
        self.audio.call("stage_backing_enabled", self.backing_slot is not None)
        mode = self.selected_mix[2] if self.selected_mix else "full"
        self.audio.call("stage_backing_mix", mode != "carrier", mode in MIDI_MIXES)
        self.audio.call("stage_clock", *self.audio.clock_args(clock))
        self.audio.call("launch_at", -1, round(position*48000))
        self.update_pane_audio()

    def sync_launch(self):
        p = self.pending
        if not p or self.audio.call("active") != p["token"]:
            return
        self.pending = None
        self.master_clock = p["clock"]
        self.playing_slot = p["slot"]
        self.slot_clocks[p["slot"]] = (p["assignment"], p["target"][1], self.master_clock)
        self.actions.pop(p["slot"], None)
        self.backing = p["region"]
        self.selected_mix = p["target"]
        self.active_path = playback_files(self.backing)[self.selected_mix[2] in DRUM_MIXES]
        self.source_seconds = p["seconds"]
        self.active_assignment = p["assignment"]
        self.duration = self.backing["end"] - self.backing["start"]
        self.updating = True
        self.seek.set_range(0, self.duration)
        self.updating = False
        self.ready = True
        self.resume_playing = False
        self._continuous_load = False
        self._refresh_drum_triggers(self.backing)
        self.playlist.warm_ahead()
        self.info = ""

    def arm_seamless_transition(self, target_item=None, *, boundary_bar=None):
        """Schedule a sample-exact downbeat-locked handoff into the next song while the current one plays."""
        if (self.closed or not self.ready or not self.backing or self.backing.get("loop")
                or not self.audio.call("playing")
                or self.loading is not None or self.pending is not None
                or self._pending_handoff is not None or self.preparing_version is not None):
            return False
        if boundary_bar is None and (self.sections.active_hold is not None or self.sections.window_span is not None):
            return False
        nxt = target_item or (self.playlist.next_item if self.playlist.auto_advance else None)
        if not nxt:
            return False
        sched = self.scheduling_time()
        if boundary_bar is not None:
            exit_elapsed = self.master_clock.seconds(boundary_bar)
        else:
            exit_elapsed = exit_downbeat(self.backing, self.backing, min_elapsed=sched)
        remaining = exit_elapsed - self.elapsed()
        if remaining <= 0.04 or exit_elapsed <= sched:
            return False
        if boundary_bar is None:
            bar_len = 240.0 / max(20.0, self.tempo.get_value())
            if remaining > max(2.5, 2.0 * bar_len):
                return False

        boundary_bar_val = self.master_clock.bar(exit_elapsed)
        ver = nxt.get("version")
        if ver:
            if nxt.get("liveCues") is not None:
                return False
            ver_task = self._prestaged_versions.get((ver, self.two_player))
            if ver_task is None or not ver_task.done() or ver_task.cancelled():
                self.playlist.prestage_next()
                return False
            try:
                songs = {k: dict(v) for k, v in ver_task.result().items()}
            except Exception:
                return False
            take = next(iter(songs.values()))
            first = next((s for s in songs.values() if s.get("builderMic") == 1), take)
            events = plugin_controls.performance_cues(self, songs, take.get("micCues", ()))
            if not plugin_controls.ready(self, events):
                return False
            path = playback_files(first)[False]
            audio_key = self._audio_cache_key(first, path, False)
            audio_task = self._prestaged_audio.get(audio_key)
            if audio_task is None or not audio_task.done() or audio_task.cancelled():
                self._prestage_backing_audio(first, path, stripped=False)
                return False
            try:
                loaded = audio_task.result()
            except Exception:
                return False
            if isinstance(loaded, PrebuiltRecording):
                seconds = loaded.seconds
            elif isinstance(loaded, tuple) and loaded[0] is not None:
                seconds = len(loaded[0]) / 96000
            else:
                return False
            loops_b = backing_loops(songs)
            region_b = loops_b[first["id"]]["full"].region(first, seconds)
            span = take.get("repeatForever")
            if span:
                region_b["start"] = span.start
                region_b["end"] = min(seconds, span.end)
                region_b["loop"] = True
                entry_offset = max(0.0, span.entry - region_b["start"])
            else:
                region_b["loop"] = False
                if nxt.get("cueInBar") is not None or nxt.get("cueInSec") is not None:
                    import desk_cues
                    entry_offset = desk_cues.cue_target_seconds(
                        self, region_b, {"bar": nxt.get("cueInBar"), "time_sec": nxt.get("cueInSec")}
                    )
                else:
                    entry_offset = entry_downbeat(first, region_b)
            length_b = region_b["end"] - region_b["start"]
            if length_b <= 0.05:
                return False
            entry_offset = min(entry_offset, max(0.0, length_b - 0.01))
            origin_b = boundary_bar_val - ClipClock(region_b).bar(entry_offset)
            clock_b = ClipClock(region_b, origin_b)
            panes = {}
            for k, s in songs.items():
                r_m = loops_b[k]["full"].region(s, seconds)
                r_m["loop"] = region_b["loop"]
                r_m["start"], r_m["end"] = region_b["start"], region_b["end"]
                panes[s["builderMic"]] = (k, "full", ClipClock(r_m, origin_b))
            song_builder_desk.install_scores(self.audio, songs)
            if isinstance(loaded, PrebuiltRecording):
                ok = self.audio.prepare_prebuilt(loaded, region_b)
            else:
                bed, loaded_stems = loaded
                ok = self.audio.prepare_track(bed, None, region_b)
                if ok and loaded_stems:
                    self.audio.stage_backing_stems([(pcm, meta["isDrums"]) for meta, pcm in loaded_stems])
                    for s_idx, (meta, _pcm) in enumerate(loaded_stems):
                        if meta.get("obp"):
                            self.audio.stage_stem_partials(s_idx, meta["obp"])
            if not ok:
                return False
            slot = first.get("builderMic", 1)
            self.audio.call("stage_lane", slot - 1)
            self.audio.call("stage_backing_enabled", True)
            self.audio.call("stage_backing_mix", True, False)
            self.audio.call("stage_clock", *self.audio.clock_args(clock_b))
            token = self.audio.call("launch_at", round(exit_elapsed * 48000), round(entry_offset * 48000))
            if not token:
                return False
            self._pending_handoff = dict(
                kind="built", token=token, item=nxt, version=ver, songs=songs, take=take,
                first=first, loaded=loaded, path=path, seconds=seconds, region=region_b,
                clock=clock_b, panes=panes, loops=loops_b, slot=slot, key=first["id"],
                target=(first["id"], "full", "full"), entry_offset=entry_offset,
                boundary=exit_elapsed, events=events, span=span,
            )
            return True

        key = nxt.get("song")
        if not key or key not in self.songs:
            return False
        family = self.song_families.get(key)
        loops_f = self.loops.get(family) if family else None
        if not loops_f or "full" not in loops_f:
            return False
        source = self.songs[loops_f["full"].source]
        mode = self.strips[0]["playback_mode"]
        stripped_mode = mode in DRUM_MIXES
        path = playback_files(source)[stripped_mode]
        audio_key = self._audio_cache_key(source, path, stripped_mode)
        audio_task = self._prestaged_audio.get(audio_key)
        if audio_task is None or not audio_task.done() or audio_task.cancelled():
            self._prestage_backing_audio(source, path, stripped=stripped_mode)
            return False
        try:
            loaded = audio_task.result()
        except Exception:
            return False
        if isinstance(loaded, PrebuiltRecording):
            seconds = loaded.seconds
        elif isinstance(loaded, tuple) and loaded[0] is not None:
            seconds = len(loaded[0]) / 96000
        else:
            return False
        region_b = loops_f["full"].region(source, seconds)
        region_b["loop"] = False
        if nxt.get("cueInBar") is not None or nxt.get("cueInSec") is not None:
            import desk_cues
            entry_offset = desk_cues.cue_target_seconds(
                self, region_b, {"bar": nxt.get("cueInBar"), "time_sec": nxt.get("cueInSec")}
            )
        else:
            entry_offset = entry_downbeat(source, region_b)
        length_b = region_b["end"] - region_b["start"]
        if length_b <= 0.05:
            return False
        entry_offset = min(entry_offset, max(0.0, length_b - 0.01))
        origin_b = boundary_bar_val - ClipClock(region_b).bar(entry_offset)
        clock_b = ClipClock(region_b, origin_b)
        if isinstance(loaded, PrebuiltRecording):
            ok = self.audio.prepare_prebuilt(loaded, region_b)
        else:
            bed, loaded_stems = loaded
            ok = self.audio.prepare_track(bed, None, region_b)
            if ok and loaded_stems:
                self.audio.stage_backing_stems([(pcm, meta["isDrums"]) for meta, pcm in loaded_stems])
        if not ok:
            return False
        self.audio.call("stage_lane", 0)
        self.audio.call("stage_backing_enabled", True)
        self.audio.call("stage_backing_mix", mode != "carrier", mode in MIDI_MIXES)
        self.audio.call("stage_clock", *self.audio.clock_args(clock_b))
        token = self.audio.call("launch_at", round(exit_elapsed * 48000), round(entry_offset * 48000))
        if not token:
            return False
        self._pending_handoff = dict(
            kind="original", token=token, item=nxt, key=key, source=source, loaded=loaded,
            path=path, seconds=seconds, region=region_b, clock=clock_b, slot=1,
            target=(family, "full", mode), entry_offset=entry_offset, boundary=exit_elapsed,
        )
        return True

    def _sync_seamless_handoff(self):
        """Commit metadata, lyrics, cues, and BPM glide the instant a native barline handoff fires."""
        h = self._pending_handoff
        if not h or self.audio.call("active") != h["token"]:
            return False
        self._pending_handoff = None
        self._last_skip_at = time.monotonic()
        item = h["item"]
        self.playlist.ended = False
        self.playlist.queued_advance = None
        self.playlist.armed_cue_out = None
        self.playlist.state["current"] = item["id"]
        self.compose_view.live.stop()
        self.actions.clear()
        self.nudges.clear()
        self.loop_choices.clear()
        self.pending = None
        self.request = None
        self.seek_on_load = None

        if h["kind"] == "built":
            songs, take = h["songs"], h["take"]
            cues = MicCues(self, h["events"])
            self._defer_chain_rebuilds += 1
            try:
                with self.batch_configure():
                    lanes, robot_mixes = self.begin_builder_mix(h["version"], songs, keep_tempo=True)
                    self.test.set_inputs([False] * 4, start=False)
                    for i in range(3):
                        for name, value in (("pulse.enabled", False), ("delay.enabled", False), ("reverb", 0)):
                            self.set_lane_control(i, name, value)
                    song_builder_desk.assign_singers(self, songs)
                    self.refresh_builder_lists(songs)
                    self.master_clock, self.backing = h["clock"], h["region"]
                    self.playing_slot = self.backing_slot = self.active_source_slot = h["slot"]
                    self.slot_clocks = h["panes"]
                    self.active_path = h["path"]
                    self.source_seconds = h["seconds"]
                    self.active_assignment = h["key"]
                    self.shown_source = (h["slot"], h["key"])
                    self.selected_mix = h["target"]
                    self.duration = h["region"]["end"] - h["region"]["start"]
                    self.ready = True
                    self.resume_playing = False
                    self.updating = True
                    self.seek.set_range(0, self.duration)
                    self.updating = False
                    loaded = h["loaded"]
                    stem_metas = loaded.stem_metas if isinstance(loaded, PrebuiltRecording) else [m for m, _ in loaded[1]]
                    self.instruments.set_stems(stem_metas, song_key=h["key"])
                    self.chant_choice.reset(songs)
                    self.apply_song_bpm(take["bpm"], continuous=True)
                    self.apply_mutes()
                    backing_mics = tuple(s["builderMic"] for s in songs.values() if not s["builderLead"])
                    self.version_rack.select(h["version"], take["performanceControls"], title=take["builderVersionName"],
                                             backing_mics=backing_mics, robot_mixes=robot_mixes)
                    if cues:
                        self.version_rack.cues = cues
                        cues.start(self.version_rack, lanes, h["region"]["start"] + h["entry_offset"])
                    self.update_pane_audio()
                    self.test.apply_sticky()
            finally:
                self._defer_chain_rebuilds -= 1
            if (self._defer_chain_rebuilds == 0
                    and getattr(self, "current_screen", "audio") == "audio"
                    and hasattr(self, "chains_view")):
                self._schedule_chain_flush()
            if hasattr(self, "compose_view"):
                self.compose_view.show_now_playing_version(take)
        else:
            key, source = h["key"], h["source"]
            targets = item.get("targets", {})
            modes = self.session.get("playlist_hear_modes", {})
            self._defer_chain_rebuilds += 1
            try:
                with self.batch_configure():
                    self.sections.reset()
                    self.chant_choice.reset()
                    self.release_scored_mics()
                    self.version_rack.select("original:" + key)
                    self.restore_builder_mix(keep_tempo=True)
                    for i, mic in enumerate(self.strips):
                        saved = targets.get(str(i), {})
                        lyrics = saved.get("lyrics")
                        mic["lyrics"] = lyrics if lyrics in self.songs else key
                        anchor = saved.get("anchor")
                        default = modes.get(str(i), key or "natural")
                        mic["anchor"] = anchor if anchor in self.songs or anchor in ("natural", "autotune") else default
                    for i, mic in enumerate(self.strips):
                        if resolve(self.strips, i) is None:
                            mic["anchor"] = key or "natural"
                    self.master_clock, self.backing = h["clock"], h["region"]
                    self.playing_slot = self.backing_slot = self.active_source_slot = 1
                    self.slot_clocks = {1: (key, "full", h["clock"])}
                    self.active_path = h["path"]
                    self.source_seconds = h["seconds"]
                    self.active_assignment = key
                    self.shown_source = (1, key)
                    self.selected_mix = h["target"]
                    self.duration = h["region"]["end"] - h["region"]["start"]
                    self.ready = True
                    self.resume_playing = False
                    self.updating = True
                    self.seek.set_range(0, self.duration)
                    self.updating = False
                    loaded = h["loaded"]
                    stem_metas = loaded.stem_metas if isinstance(loaded, PrebuiltRecording) else [m for m, _ in loaded[1]]
                    self.instruments.set_stems(stem_metas, song_key=source["id"])
                    if source.get("bpm"):
                        self.apply_song_bpm(source["bpm"], continuous=True)
                    self.update_pane_audio()
                    self.test.apply_sticky()
            finally:
                self._defer_chain_rebuilds -= 1
            if (self._defer_chain_rebuilds == 0
                    and getattr(self, "current_screen", "audio") == "audio"
                    and hasattr(self, "chains_view")):
                self._schedule_chain_flush()
            if hasattr(self, "compose_view"):
                self.compose_view.show_now_playing(key)
            self.chant_choice.on_song_loaded()

        self._refresh_drum_triggers(self.backing)
        self.playlist.prestage_next()
        self.playlist.warm_ahead()
        self.playlist._notify()
        self.info = ""
        self.save()
        return True

    def open_audio(self):
        try:
            self.audio.open()
            if not self.ports_known:
                for lane in range(4):
                    self.audio.call("live", lane, 1)
                self.autoroute()
                self.refresh_devices()
            return True
        except RuntimeError as error:
            self.info = str(error)
            return False

    def keep_mics_connected(self):
        """Open the audio with the desk, and again whenever an interface appears."""
        if self.closed:
            return False
        if not self.audio.opened and self.open_audio():
            self.info = ""
        if self.audio.opened and not self.audio.call("status", 2):
            ports = self.audio.ports(True), self.audio.ports(False)
            if ports != self.known_ports:
                self.autoroute()
                self.refresh_devices()
            self.known_ports = ports
        return True

    mono_routes = ("", "")  # Where the mono pair plays now.

    def mic_connected(self, lane):
        return lane in self.active_mics and self.audio.opened and bool(self.routes[lane])

    def autoroute(self):
        self.ports_known = True
        for cap in (True, False):
            ports = self.audio.ports(cap)
            motu = [
                p
                for p in ports
                if re.search(r"motu|\bM4\b", p, re.I)
                and "monitor" not in p.lower().split(":")[-1]
            ]
            if motu and all(re.search(r"\d+$", p.rpartition(":")[2]) for p in motu):
                motu.sort(key=lambda p: (p.rpartition(":")[0], int(re.search(r"\d+$", p.rpartition(":")[2])[0])))
            choices = motu if cap else (default_output_ports(ports) or motu)
            if cap:
                for lane in set(range(4)) - set(self.active_mics):
                    if self.routes[lane]:
                        self.route(lane, "", remember=False)
            for i, idx in enumerate(self.active_mics if cap else (4, 5)):
                preferred = self.session["routes"][idx]
                port = idx if cap and idx < len(choices) else i
                fallback = choices[port] if port < len(choices) else ""
                # A device that comes back takes its place again. Others appearing
                # during a song leave a working or briefly missing route alone.
                name = preferred if preferred in ports else self.routes[idx] or fallback
                if name not in ports:
                    continue
                if preferred is not None and name:
                    self.route(idx, name, remember=False)
        self.route_mono()

    def route_mono(self):
        """Play the two outputs in mono on the interface's third and fourth, for a single speaker."""
        device = self.routes[4].rpartition(":")[0] if self.routes[4] else ""
        numbered = [(int(m[1]), p) for p in self.audio.ports(False)
                    if device and p.rpartition(":")[0] == device and (m := re.fullmatch(r".*playback_\D*(\d+)", p))]
        pair = [p for _, p in sorted(numbered)[2:4] if p not in self.routes[4:]] if self.session.get("mono", True) else []
        pair += [""] * (2 - len(pair))
        for i, (name, was) in enumerate(zip(pair, self.mono_routes)):
            if name or was:
                self.audio.call("route", False, 2 + i, name.encode())
        self.mono_routes = tuple(pair)

    def set_mono(self, button):
        self.session["mono"] = button.get_active()
        self.route_mono()
        self.save()

    def route(self, idx, name, remember=True):
        if (
            self.audio.call(
                "route", idx < 4, idx if idx < 4 else idx - 4, name.encode()
            )
            == 0
        ):
            self.routes[idx] = name
            if idx >= 4:
                self.route_mono()
            if remember:
                self.session["routes"][idx] = name or None
                self.save()
        else:
            self.info = "Could not connect " + name

    def choose_route(self, idx, choice):
        if choice == "auto":
            self.session["routes"][idx] = ""
            self.route(idx, "", remember=False)
            self.autoroute()
            self.save()
        elif choice is not None and choice != "missing":
            self.route(idx, choice)

    def devices(self):
        if self.audio_io_popover.get_visible():
            self.audio_io_popover.popdown()
            return
        if not self.open_audio():
            return
        self.refresh_devices()
        self.audio_io_popover.popup()

    def refresh_devices(self):
        for i in range(len(self.device_choices)):
            self.refresh_route(i)

    def refresh_route(self, i):
        if not self.ports_known:
            return self.open_audio()
        choices = self.device_choices[i]
        ports = self.audio.ports(i < 4)
        preferred = self.session["routes"][i]
        missing = preferred if preferred and preferred not in ports else None
        signature = (ports, missing)
        with choices.handler_block(choices.route_handler):
            if choices.route_signature != signature:
                choices.remove_all()
                choices.append("auto", "Automatic")
                choices.append("", "Disconnected")
                for name in ports:
                    choices.append(name, name)
                if missing:
                    choices.append("missing", f"{missing} (unavailable)")
                choices.route_signature = signature
            active = self.routes[i]
            selected = "auto" if preferred == "" else active if active in ports else "missing" if missing else ""
            if choices.get_active_id() != selected:
                choices.set_active_id(selected)
        return True

    def route_changed(self, choices, i):
        self.choose_route(i, choices.get_active_id())
        self.refresh_route(i)

    def build_devices(self):
        pop = Gtk.Popover.new(self.audio_io_button)
        pop.set_name("audio.io_popover")
        pop.set_position(Gtk.PositionType.BOTTOM)
        pop.get_style_context().add_class("chain-pop")
        pop.get_style_context().add_class("audio-io-pop")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=8)
        grid = Gtk.Grid(column_spacing=8, row_spacing=4)
        self.device_choices = []
        self.route_labels = []
        for i in range(6):
            lbl = Gtk.Label(
                label=MIC_NAMES[i] if i < 4 else ["Left out", "Right out"][i - 4],
                xalign=0,
            )
            choices = Gtk.ComboBoxText()
            choices.set_name(f"audio.route.{i+1}")
            choices.set_hexpand(True)
            choices.route_signature = None
            choices.midi_prepare = lambda j=i: self.refresh_route(j)
            choices.midi_choices = lambda w=choices: (
                [row[1] for row in w.get_model() if row[1] != "missing"],
                w.get_active_id(),
                w.set_active_id,
            )
            choices.route_handler = choices.connect("changed", self.route_changed, i)
            self.route_labels.append(lbl)
            self.device_choices.append(choices)
            grid.attach(lbl, 0, i, 1, 1)
            grid.attach(choices, 1, i, 1, 1)
        box.pack_start(grid, False, False, 0)
        mono = self.mono_button = Gtk.CheckButton(label="Mono on outputs 3 and 4")
        mono.set_name("audio.mono")
        mono.set_tooltip_text("Play left and right together on the interface's outputs 3 and 4, for a single speaker")
        mono.set_active(self.session.get("mono", True) is not False)
        mono.connect("toggled", self.set_mono)
        box.pack_start(mono, False, False, 0)
        box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)

        buf_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        buf_lbl = Gtk.Label(label="Character buffer", xalign=0)
        buf_lbl.set_tooltip_text("GPU character monitor buffer: 40 ms fast / 80 ms stable")
        buf_row.pack_start(buf_lbl, True, True, 0)
        seg = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        seg.get_style_context().add_class("buf-seg")
        self.buffer_buttons = {}
        syncing_buf = False
        current_hops = 2 if self.session.get("gpu_hops", 4) == 2 else 4

        def set_hops(hops):
            nonlocal syncing_buf
            if syncing_buf:
                return
            syncing_buf = True
            try:
                for h, btn in self.buffer_buttons.items():
                    btn.set_active(h == hops)
            finally:
                syncing_buf = False
            self.session["gpu_hops"] = hops
            self.audio.call("buffer", hops)
            self.save()
            self.test.refresh()

        for hops, label, tip in (
            (2, "40 ms", "40 ms GPU character buffer — Lower latency, needs more headroom"),
            (4, "80 ms", "80 ms GPU character buffer — Higher stability with extra latency"),
        ):
            btn = Gtk.ToggleButton(label=label)
            btn.set_name(f"audio.character_buffer.{label.split()[0]}")
            btn.set_tooltip_text(tip)
            btn.set_active(current_hops == hops)
            btn.connect("toggled", lambda b, h=hops: set_hops(h) if b.get_active() else (
                b.set_active(True) if not syncing_buf and self.session.get("gpu_hops", 4) == h else None
            ))
            self.buffer_buttons[hops] = btn
            seg.pack_start(btn, False, False, 0)
        buf_row.pack_end(seg, False, False, 0)
        box.pack_start(buf_row, False, False, 0)
        box.show_all()
        pop.add(box)
        return pop

    def set_text_scale(self, scale, *, save=True):
        self.text_scale = apply_text_scale(self.window, scale)
        if save:
            self.session["text_scale"] = self.text_scale
            self.save()
        return self.text_scale

    def step_text_scale(self, delta):
        return self.set_text_scale(self.text_scale + delta)

    def handle_text_scale_key(self, event):
        mods = event.state & Gtk.accelerator_get_default_mod_mask()
        ctrl_only = mods == Gdk.ModifierType.CONTROL_MASK
        ctrl_shift = mods == (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK)
        if event.keyval in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add) and (ctrl_only or ctrl_shift):
            self.step_text_scale(TEXT_SCALE_STEP)
            return True
        if event.keyval in (Gdk.KEY_minus, Gdk.KEY_underscore, Gdk.KEY_KP_Subtract) and (ctrl_only or ctrl_shift):
            self.step_text_scale(-TEXT_SCALE_STEP)
            return True
        if event.keyval in (Gdk.KEY_0, Gdk.KEY_KP_0) and ctrl_only:
            self.set_text_scale(1.0)
            return True
        return False

    def transport_key(self, window, event):
        if window is self.window and self.handle_text_scale_key(event):
            return True
        mods = event.state & Gtk.accelerator_get_default_mod_mask()
        if not isinstance(window.get_focus(), (Gtk.Editable, Gtk.TextView)):
            if mods == (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK):
                if event.keyval == Gdk.KEY_Right:
                    self.playlist.step(1)
                    return True
                if event.keyval == Gdk.KEY_Left:
                    self.playlist.step(-1)
                    return True
            if self.sections.get_visible() and self.sections.available():
                control = None
                if mods == Gdk.ModifierType.CONTROL_MASK:
                    control = {Gdk.KEY_Left: self.sections.previous, Gdk.KEY_Right: self.sections.next,
                               Gdk.KEY_l: self.sections.loop, Gdk.KEY_L: self.sections.loop,
                               Gdk.KEY_h: self.sections.loop_on_button, Gdk.KEY_H: self.sections.loop_on_button,
                               Gdk.KEY_Return: self.sections.loop_off_button,
                               Gdk.KEY_KP_Enter: self.sections.loop_off_button}.get(event.keyval)
                elif mods == (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK):
                    control = {Gdk.KEY_l: self.sections.loop_off_button,
                               Gdk.KEY_L: self.sections.loop_off_button}.get(event.keyval)
                if control is not None:
                    control.clicked()
                    return True
        if window is self.window and event.keyval == Gdk.KEY_F11:
            gdk_win = window.get_window()
            if gdk_win is not None and (gdk_win.get_state() & Gdk.WindowState.FULLSCREEN):
                window.unfullscreen()
            else:
                window.fullscreen()
            return True
        if (window is self.window and event.keyval in (Gdk.KEY_s, Gdk.KEY_S)
                and event.state & Gdk.ModifierType.CONTROL_MASK
                and getattr(self, "current_screen", "audio") == "compose"
                and hasattr(self, "compose_view")):
            if event.state & Gdk.ModifierType.SHIFT_MASK:
                self.compose_view._save_as()
            else:
                self.compose_view._save_piece()
            return True
        if (event.keyval in (Gdk.KEY_m, Gdk.KEY_M) and
                event.state & Gtk.accelerator_get_default_mod_mask() == Gdk.ModifierType.CONTROL_MASK):
            toggle = self.midi_map.toggle
            toggle.set_active(not toggle.get_active())
            return True
        if (window is self.window and event.keyval in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab)
                and not (event.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK))
                and hasattr(self, "set_screen")):
            self.set_screen("compose" if getattr(self, "current_screen", "audio") == "audio" else "audio")
            return True
        if (event.keyval != Gdk.KEY_space or isinstance(window.get_focus(), (Gtk.Editable, Gtk.TextView))
                or event.state & Gtk.accelerator_get_default_mod_mask()):
            return False
        self.play_pause()
        return True

    def play_pause(self):
        if self.preparing_version is not None and self.preparing_version == self.builder_request:
            self.version_autoplay = not self.version_autoplay
            return
        if (self.current_screen == "compose" and not self.audio.call("playing")
                and self.compose_view.play_edits()):
            return
        self.builder_request += 1
        self.test.start_when_ready = False
        if self.playlist.entries and not self.playlist.current and not self.audio.call("playing"):
            self.playlist.activate(self.playlist.entries[0]["id"], True)
            return
        if self.playlist.current and (self.playlist.ended or (not self.ready and not self.loading)):
            self.playlist.activate(self.playlist.state["current"], True)
            return
        if self.loading and not self.ready:
            if self.open_audio():
                self.resume_playing = not self.resume_playing
            return
        if not self.open_audio():
            return
        if not self.ready:
            # With no songs, an eight-beat silent bed supplies the native clock.
            self.backing = dict(track="", start=0, end=4, loop=True, bpm=120, label="")
            self.master_clock = ClipClock(self.backing)
            self.audio.prepare_track(np.zeros(4 * 96000, dtype="i2"), None, self.backing)
            self.audio.call("stage_clock", *self.audio.clock_args(self.master_clock))
            self.audio.call("launch_at", -1, 0)
            self.duration = 4
            self.active_path = self.active_assignment = None
            self.updating = True
            self.seek.set_range(0, self.duration)
            self.updating = False
            self.ready = True
        on = not self.audio.call("playing")
        self.audio.call("transport", 0, on)
        if not on:
            self.compose_view.live.transport_changed()

    def playhead_position(self):
        pos = self.elapsed()
        if self.duration and self.backing["loop"]:
            pos %= self.duration
        if self.seek_on_load is not None:
            pos = self.seek_on_load
        return pos

    def seek_change(self, w):
        if self.ready and not self.updating:
            self.seek_to(w.get_value())

    def seek_to(self, pos):
        previous = (self.sections.position() if self.ready and self.backing
                    and self.backing.get("builderVersion") == self.sections.version else None)
        self.compose_view.live.transport_changed()
        self.builder_request += 1
        self.sync_launch()
        self.actions.clear()
        self.playlist.ended = False
        if hasattr(self, "chant_choice"):
            self.chant_choice.apply_full()
        if self.shown_source == (self.playing_slot, self.active_assignment) and (self.pending or self.loading):
            # Scrubbing the current pane supersedes its queued loop or bar move.
            self.cancel_launch()
        if self.loading:
            # Keep decoding the selected pane. Silence the outgoing backing
            # until the new recording can start at the last requested sample.
            self.seek_on_load = pos
            self.audio.call("backing_enabled", False)
        else:
            if self.pending:
                region = self.pending["region"]
                pos = min(pos, region["end"] - region["start"])
            self.audio.call("transport", 1, round(pos * 48000))
            self.sync_launch()
            if self.ready and self.backing and self.backing.get("builderVersion") == self.sections.version:
                self.sections.rearm_holds(self.backing["start"] + pos, previous=previous)
                self.sections.refresh()
        self.update_pane_audio()

    def sync_character_workers(self, requests):
        waiting = "GPU in use · direct vocal"
        owner = next((i for i, worker in enumerate(self.workers) if worker), None)
        for lane, request in enumerate(requests):
            if self.worker_requests[lane] != request:
                self.stop_worker(lane)
        self.worker_requests = requests
        # Keep the active singer when changing the buffer or switching mic inputs.
        if owner is not None and requests[owner] and not self.workers[owner]:
            self.start_worker(owner)
        for lane, request in enumerate(requests):
            if not request or self.workers[lane] or self.worker_status[lane] not in ("", waiting):
                continue
            if any(self.workers):
                self.worker_status[lane] = waiting
            else:
                self.start_worker(lane)

    def stop_worker(self, i):
        self.audio.call("character", i, 0)
        if self.workers[i]:
            self.workers[i].stop()
            self.workers[i] = None
        self.worker_status[i] = ""
        self.epochs[i] += 1

    def start_worker(self, i):
        voice = self.strips[i]["voice"]
        if voice < 3:
            return
        epoch = self.epochs[i] + 1
        self.epochs[i] = epoch

        def report(msg):
            def display():
                if self.closed or self.epochs[i] != epoch:
                    return False
                if msg == "ready":
                    self.worker_start[i] = self.audio.call("wet", i), self.audio.call("misses", i)
                    self.worker_status[i] = "GPU live"
                    self.audio.call("character", i, epoch)
                else:
                    self.stop_worker(i)
                    self.worker_status[i] = msg
                return False

            GLib.idle_add(display)

        try:
            self.worker_status[i] = "Warming GPU · direct vocal"
            self.workers[i] = character_worker(
                self.audio,
                i,
                IDS[voice - 3],
                epoch,
                report,
                packets=1 if self.session.get("gpu_hops", 4) == 2 else 2,
            )
        except OSError as e:
            self.worker_status[i] = str(e)

    def gpu_indicator(self, lane):
        """Return ('warming'|'error'|'live', tooltip) for a mic's GPU Voice Changer."""
        status = self.worker_status[lane]
        if status == "GPU live" and getattr(self.workers[lane], "falling_back", False):
            return "error", self.workers[lane].status()
        if not status or status == "GPU live":
            return "live", ""
        if status.startswith("Warming GPU"):
            return "warming", status
        return "error", status

    def voice(self, i, voice):
        if self.songs.get(self.strips[i]["lyrics"], {}).get("builderGlobalVoice"):
            return
        sound = SOUNDS.get(LIVE_VOICES.get(voice))
        if sound and sound.engine in ("Chorale", "TAL"):
            if not self.audio.call("builder_plugin", i, int(sound.engine == "Chorale")):
                self.info = f"{sound.engine} is unavailable on {MIC_NAMES[i]}."
                return
        if i < 3 and self.version_rack.scope is None and not self.session.get("builder_previous_mix"):
            # With no playlist item, a manual voice belongs to the mic and
            # should stay selected even when the followed score changes.
            if i in self.scored_mics:
                key, _ = self.scored_mics.pop(i)
                self.capture_scored_mic(i, key)
            self.session.setdefault("room_voice_choices", {})[str(i)] = True
        self.strips[i]["voice"] = voice
        self.configure()
        self.test.refresh()
        self.save()

    def show_stage(self):
        self.stage.show_all()
        if getattr(self.stage, "external_display", None) is not None:
            self.stage.fill_external_display()
        self.stage.present()

    def tick(self):
        if self.closed:
            return False
        self.compose_view.live.sync()
        self.sync_launch()
        self._sync_seamless_handoff()
        self._step_tempo_ramp()
        self.apply_slot_actions()
        for lane, (carrier, previous) in self.tuning.items():
            key = self.tuning_key(lane)
            if key != previous:
                self.configure_pitch(lane, carrier, key)
        if self.loading and self.loading.done():
            self.install()
        self.arm_seamless_transition()
        self.playlist.check_queued_advance()
        self.playlist.check_end()
        if self.pending:
            p = self.pending
            beats = max(0, 4 * (self.master_clock.bar(p["boundary"]) - self.conductor_bar()))
            family, choice, _ = p["target"]
            n = self.nudges.get(p["slot"], 0) if p["slot"] in self.actions else 0
            move = f" · {n:+d} bar" if n else ""
            title = self.songs.get(family, {}).get("title", family)
            loop = self.loops.get(family, {}).get(choice)
            loop_label = loop.label if loop is not None else choice
            self.info = f"Queued · {title} · {loop_label}{move} · {beats:.1f} beats"
        self.update_pane_audio()
        self.test.refresh()
        self.sections.refresh()
        for panel in self.plugin_panels:
            panel.poll()
        self.audio.call("collect")
        self.updating = True
        pos = self.playhead_position()
        self.seek.set_value(pos)
        self.updating = False
        duration = max(0, int(self.duration))
        update_label(self.time, f"{int(pos) // 60}:{int(pos) % 60:02} / {duration // 60}:{duration % 60:02}")
        self.seek.set_sensitive(self.ready)
        song = self.songs.get((self.backing or {}).get("id"), {})
        playing = self.resume_playing if self.loading and not self.ready else self.audio.call("playing")
        action = "Pause" if playing else "Play"
        if self.play.get_accessible().get_name() != action:
            self.play.get_accessible().set_name(action)
            self.play.set_tooltip_text(action + " (Space)")
            self.play_icon.set_from_icon_name("media-playback-pause-symbolic" if playing else
                                             "media-playback-start-symbolic", Gtk.IconSize.BUTTON)
        self.master_volume.show_level(self.audio.call("output_peak"))
        self.backing_volume.show_level(self.audio.call("backing_peak"))
        for i in range(4):
            self.mic_mix.volumes[i].show_level(self.audio.call("peak", i))
            self.audio.call("mic_follow", i, self.ready and playing and self.stage.panes[i].has_words())
        if hasattr(self, "chains_view"):
            self.chains_view.sync_gpu_status()
            self.chains_view.sync_levels()
        route = ""
        if self.audio.opened:
            route = f"48 kHz · {self.audio.call('status', 0)} frames · {self.audio.call('status', 1)} xruns"
            if self.audio.call("status", 2):
                route = "Audio server disconnected"
            elif not any(self.routes[4:]):
                route += " · Choose an output in Audio I/O"
        current = ""
        if playing and self.backing_slot is None:
            current = "Playing without backing"
        elif self.selected_mix and self.backing_slot is not None:
            family, choice, mode = self.selected_mix
            state = "Playing" if playing else "Paused"
            title = self.songs.get(family, {}).get("title", family)
            loop = self.loops.get(family, {}).get(choice)
            loop_label = loop.label if loop is not None else choice
            current = f"{state} · {title} · {loop_label}"
            if self.sections.active_hold is not None and self.sections.active_hold < len(self.sections.holds):
                current += f" · HOLD: {self.sections.holds[self.sections.active_hold].label}"
        update_label(self.status, "    ".join(v for v in [current, self.info, *(p.notice for p in self.plugin_panels), route] if v))
        scene = self.playing_scene()
        update_label(self.now, scene["song"] or scene["arrangement"] or "")
        self.overdub.refresh()
        self.takes.sync(lambda: dict(
            scene, track=self.track(),
            recorded_parts=[name for i, name in enumerate(MIC_NAMES) if self.overdub.playing(i)],
            bpm=round(self.tempo.get_value(), 2), voices=dict(zip(MIC_NAMES, (
                VOICE_OPTIONS.get(s["voice"], str(s["voice"])) for s in self.strips)))))
        if self.record_button.get_active() != self.takes.active:
            self.record_button.set_active(self.takes.active)  # Only a full or missing disk turns it off.
            self.info = self.takes.error
        notice = self.info or (route if "disconnected" in route or "Choose an output" in route else "")
        update_label(self.notice, notice)
        self.notice.set_visible(bool(notice))
        self.stage_show.tick()
        if self.stage.get_visible() and self.stage.plain:
            for pane in self.stage.panes:
                pane.queue_draw()
        if hasattr(self, "mic_mix") and hasattr(self.mic_mix, "previews"):
            for pane in self.mic_mix.previews:
                pane.queue_draw()
        if hasattr(self, "compose_view"):
            self.compose_view.sync_playhead()
        return True

    def playing_scene(self):
        """What takes are filed under."""
        item = self.playlist.current
        key = item["song"] if item else (self.backing or {}).get("id")
        song = self.songs.get(key) or (self.versions.extra.get(key) if item else None) or {}
        return dict(song=song.get("title"), arrangement=item.get("label") if item else None)

    def track(self):
        """The engine's number for the song that is on, or 0 until the desk has caught up with a new one."""
        active = self.audio.call("active")
        return 0 if self.pending and self.pending["token"] == active else active

    def close(self, *_):
        if self.closed:
            return
        self.closed = True
        if self._chain_flush_id:
            GLib.source_remove(self._chain_flush_id)
            self._chain_flush_id = 0
        try:
            if hasattr(self, "causal_808_popup"):
                self.causal_808_popup.close()
            self.stage_show.close()
            self.compose_view.live.close()
            self.midi_map.close()
            self.test.close()
            self.jobs.close()
            for i in range(4):
                self.stop_worker(i)
            try:
                self.flush()
            except OSError:
                pass
        finally:
            self.prestage_pool.shutdown(wait=True, cancel_futures=True)
            self.bg_pool.shutdown(wait=True, cancel_futures=True)
            self.pool.shutdown(wait=True, cancel_futures=True)
            for old_task in list(self._prestaged_audio.values()):
                self._evict_prestaged_audio(old_task)
            self._prestaged_audio.clear()
            self.takes.close()
            self.overdub.close()
            # Programmatic shutdown can leave the operator window mapped. Destroy
            # its UI while native labels and transport reads are still valid.
            if not self.window.in_destruction():
                self.window.destroy()
            self.audio.close()
            self.stage.destroy()
            if Gtk.main_level():
                Gtk.main_quit()


if __name__ == "__main__":
    app = Desk()
    Gtk.main()
