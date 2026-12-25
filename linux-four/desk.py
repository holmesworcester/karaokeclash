#!/usr/bin/python3
import concurrent.futures
import ctypes as C
import json
import os
from pathlib import Path
import re
import subprocess
import wave
from functools import lru_cache

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk
import numpy as np

from clip_clock import ClipClock, launch_origin
from desk_audio import DeskAudio as Audio
from backing_loops import backing_loops, calibrated_catalog, family_key
from desk_catalog import SectionLoop
from character_monitor import LiveHomer, character_worker
from audio import IDS, PARAMS, VOICES, decode
from audience import Audience, MIC_NAMES, grid_position, mic_panel, transport_bar
from playback import catalog, playback_files
from routing import SongLibrary, SongTarget
from desk_layout import arrange, skin
from playlist_versions import VersionPane
from version_rack import VersionRack
from performance_playlist import PerformancePlaylist
from song_import import SongImport
from song_builder_store import DEFAULT_VOCAL_MODE, VOCAL_ENGINES, VOCAL_MODES
import song_builder_desk
from test_mode import TestMode, VOCAL_SOURCES
from mic_check import MicCheck
from section_controls import SectionControls
from dial import Dial
from harmony_mix import HarmonyMix, mix_values
from dj_controls import DjControls
from number_field import NumberField
from mic_mix import COMPRESSOR_FIELDS
from performance_controls import COMP
from tal_controls import TalControls, TITLES, ROBOT_LEVELS
from tal_pad import TalPad
from vocoder_controls import VocoderControls, VOCODER_PARAMS, VOCODER_HINTS, VOCODER_PRESETS
from midi_map_ui import MidiMap
from midi_versions import VERSIONS
from vocal_leads import colour
from midi_catalog import current_song
from pane_presets import PanePresets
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


def button(text, action, ident=None):
    b = Gtk.Button(label=text)
    if ident:
        b.set_name(ident)
    b.connect("clicked", lambda _: action())
    return b


def picker(label, items, select, current, disabled=lambda _: False):
    b = Gtk.MenuButton(label=label)
    b.midi_choices = lambda: ([k for k, _ in items() if not disabled(k)], current(), select)
    pop = Gtk.Popover.new(b)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin=7)
    search = Gtk.SearchEntry(placeholder_text="Filter choices")
    box.pack_start(search, False, False, 0)
    scroll = Gtk.ScrolledWindow(min_content_width=260, min_content_height=235)
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
    scroll.add(rows)
    box.add(scroll)
    pop.add(box)
    b.set_popover(pop)

    def build(*_):
        for row in rows.get_children():
            rows.remove(row)
        for key, title in items():
            row = Gtk.ListBoxRow()
            row.key = key
            row.title = title.casefold()
            row.add(Gtk.Label(label=title, xalign=0, margin=5))
            row.set_sensitive(not disabled(key))
            rows.add(row)
        rows.show_all()
        search.set_text("")
        search.grab_focus()

    rows.set_filter_func(lambda row: search.get_text().casefold() in row.title)
    search.connect("search-changed", lambda _: rows.invalidate_filter())

    def choose(_, row):
        pop.popdown()
        select(row.key)

    rows.connect("row-activated", choose)
    pop.connect("show", build)
    box.show_all()
    return b


DESK_PARAMS = [
    *PARAMS[:8],
    *((PARAMS[8 + idx][0], lo, hi, default) for idx, (_, _, lo, hi, default) in enumerate(COMP)),
]

MIC_DYNAMICS = (
    ("gate_db", "Gate", -80, -12, -68, -80, "Noise gate before effects. Raise until the room goes quiet between phrases."),
    ("limiter_db", "Limiter", -36, 0, -1, 0, "Peak ceiling after mic volume and effects. Lower to cap loud peaks."),
)


def strip(lyrics):
    return dict(
        lyrics=lyrics,
        anchor="autotune",
        vocal_mode=DEFAULT_VOCAL_MODE,
        vocal_engine="tunelet",
        retune_ms=40,
        **mix_values({}),
        playback_mode="full",
        midi_version="all",
        vocal_parts={},
        midi_hold=False,
        test_source="auto",
        test_level=100,
        muted=False,
        mic_muted=False,
        mic_solo=False,
        voice=0,
        semitones=3,
        pitch_wet=100,
        preserve_formants=True,
        pulse=False,
        delay=False,
        compressor=True,
        **{key: default for key, _, _, _, default, _, _ in MIC_DYNAMICS},
        volume=100,
        reverb=0,
        lead=70,
        stereo_width=100,
        harmony_register=2,
        tal_source_level=0,
        tal_params={},
        vocoder=[default for _, _, _, _, default in VOCODER_PARAMS],
        values=[p[3] for p in DESK_PARAMS],
    )


# Negative IDs leave saved character IDs and rehearsal sample slots intact.
VOCODER_HOLD = -1
TUNELET = -2  # Keep saved Tunelet selections on their original engine.
CHORD_TUNE = -4
PITCH_SHIFT = -5
RUBBER_CHORD = -6
CHORD_ENGINES = {CHORD_TUNE: "Chorale VST3", TUNELET: "Tunelet", RUBBER_CHORD: "Rubber Band"}
TAL_VOCODER = -3
VOICE_OPTIONS = dict(enumerate(VOICES))
VOICE_OPTIONS[PITCH_SHIFT] = "Pitch Shift (Rubber Band)"
VOICE_OPTIONS.update({VOCODER_HOLD: "Vocoder Hold", TAL_VOCODER: "TAL Vocoder"})
VOICE_OPTIONS.update({key: f"Chord Tune ({label})" for key, label in CHORD_ENGINES.items()})
SCORE_VOICES = (1, VOCODER_HOLD, TAL_VOCODER, *CHORD_ENGINES)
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


def settings():
    result = dict(
        strips=[strip(None) for _ in range(4)],
        presets={},
        ceiling=-1,
        routes=[""] * 6,
    )
    try:
        saved = json.loads(STATE.read_text())
        if len(saved["strips"]) != 4:
            raise ValueError()
        for i, s in enumerate(saved["strips"]):
            if s["voice"] not in VOICE_OPTIONS:
                raise ValueError()
            s["lyrics"] = None
            if not isinstance(s.get("vocal_engine"), str) or s["vocal_engine"] not in VOCAL_ENGINES:
                s["vocal_engine"] = "tunelet"
            if s.get("vocal_mode") not in VOCAL_MODES:
                s["vocal_mode"] = ("off" if s.get("autotune") is False else
                                   "autotune" if s.get("harmonize") is False else DEFAULT_VOCAL_MODE)
            s.pop("autotune", None)
            s.pop("harmonize", None)
            s.update(mix_values(s))
            for name, low, high in (("semitones", -12, 12), ("pitch_wet", 0, 100), ("test_level", 0, 100)):
                value = s.get(name)
                if isinstance(value, (int, float)) and np.isfinite(value):
                    s[name] = max(low, min(high, round(value)))
                else:
                    s.pop(name, None)
            s["preserve_formants"] = s.get("preserve_formants") is not False
            ms = s.get("retune_ms", 40)
            s["retune_ms"] = max(0, min(400, ms)) if isinstance(ms, (float, int)) else 40
            s["anchor"] = "autotune" if s["vocal_mode"] != "off" else "natural"
            if len(s["values"]) != len(DESK_PARAMS):
                raise ValueError()
            s["values"] = [
                max(lo, min(hi, float(v)))
                for (_, lo, hi, _), v in zip(DESK_PARAMS, s["values"])
            ]
            if s.get("playback_mode") not in BACKING_MIXES:
                s["playback_mode"] = "stripped" if saved.get("playback_mode") == "stripped" else "full"
            if s.get("test_source") not in tuple(VOCAL_SOURCES):
                s.pop("test_source", None)
            if s.get("midi_version") not in VERSIONS:
                s["midi_version"] = "all"
            if not isinstance(s.get("vocal_parts"), dict):
                s["vocal_parts"] = {}
            s["midi_hold"] = s.get("midi_hold") is True
            s["mic_solo"] = s.get("mic_solo") is True
            knobs = s.get("vocoder")
            defaults = [spec[-1] for spec in VOCODER_PARAMS]
            if isinstance(knobs, list) and len(knobs) == 4:
                knobs = defaults if knobs == [55, 50, 2, 16] else knobs + defaults[4:]
            if isinstance(knobs, list) and len(knobs) == 7:
                knobs = knobs + defaults[7:]
            if isinstance(knobs, list) and len(knobs) == len(VOCODER_PARAMS):
                s["vocoder"] = [max(lo, min(hi, val)) if isinstance(val, (int, float)) else default
                                for val, (_, _, lo, hi, default) in zip(knobs, VOCODER_PARAMS)]
            else:
                s.pop("vocoder", None)
            params = s.get("tal_params")
            s["tal_params"] = {k: v for k, v in params.items() if isinstance(v, (int, float))
                               and 0 <= v <= 1} if isinstance(params, dict) else {}
            if s.get("harmony_register") not in (-2, -1, 0, 1, 2, 3):
                s.pop("harmony_register", None)
            volume = s.get("volume", 100)
            s["volume"] = max(0, min(200, volume)) if isinstance(volume, (int, float)) and np.isfinite(volume) else 100
            width = s.get("stereo_width", 100)
            s["stereo_width"] = max(0, min(100, width)) if isinstance(width, (int, float)) else 100
            dry = s.get("tal_source_level", 0)
            s["tal_source_level"] = max(0, min(100, dry)) if isinstance(dry, (int, float)) else 0
            for key, _, lo, hi, default, _, _ in MIC_DYNAMICS:
                value = s.get(key, default)
                s[key] = value if isinstance(value, (int, float)) and lo <= value <= hi else default
            lead = s.get("lead", 70)
            s["lead"] = max(0, min(100, lead)) if isinstance(lead, (int, float)) else 70
            saved["strips"][i] = {**strip(s["lyrics"]), **s}
        saved.pop("backing", None)
        saved.pop("playback_mode", None)
        if len(saved["routes"]) != 6:
            raise ValueError()
        if not isinstance(saved.get("presets"), dict):
            saved["presets"] = {}
        if not isinstance(saved.get("splitVocalViews"), dict):
            saved["splitVocalViews"] = {}
        result.update(saved)
    except (OSError, ValueError, KeyError, TypeError):
        pass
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
    if widget.get_label() != text:
        widget.set_label(text)


class Desk:
    def __init__(self):
        self.songs = calibrated_catalog(catalog())
        self.builder_songs = {}
        self.builder_request = 0
        self.preparing_version = None
        self.session = settings()
        self.strips = self.session["strips"]
        self.scored_mics = {}
        self.audio = Audio()
        self.audio.resources()
        self.audio.import_scores(self.songs)
        self.recordings, self.playlist_songs = self.audio.zone.scan_library({})
        self.songs.update(self.playlist_songs)
        self.library_scan = None
        self.audio.call("buffer", self.session.get("gpu_hops", 4))
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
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
        self.actions = {}
        self.nudges = {}
        self.master_clock = None
        self.playing_slot = None
        self.loop_controls = {}
        self.shown_source = (0, None)
        self.backing_slot = None
        self.seek_on_load = None
        self.resume_playing = False
        self.bar_pairs = {}
        self.hear_modes = []
        self.vocal_modes = []
        self.vocal_engines = []
        self.harmony_mixes = []
        self.pair_controls = []
        self.source_buttons = {}
        self.mix_controls = {}
        self.midi_controls = []
        self.vocal_controls = []
        self.preset_controls = []
        self.compressor_controls = []
        self.dynamics_controls = []
        self.lane_controls = []
        self.closed = False
        self.dirty = 0
        self.muted = False
        self.duration = 0
        self.updating = False
        self.cells = []
        self.vocoder_panels = []
        self.tal_panels = []
        self.pitch_panels = []
        self.window = Gtk.Window(title="Karaoke Playground 4")
        display = self.window.get_display()
        work = (display.get_primary_monitor() or display.get_monitor(0)).get_workarea()
        self.window.set_default_size(work.width, work.height)
        self.window.maximize()
        skin(self.window)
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
        self.library = SongLibrary(self.playlist.enqueue)
        self.versions = VersionPane(self)
        self.library.browse_song = self.versions.show_song
        self.version_rack = VersionRack(self)
        self.test = TestMode(self)
        self.check = MicCheck(self)
        self.sections = SectionControls(self)
        self.window.connect("key-press-event", self.transport_key)
        self.stage.connect("key-press-event", self.transport_key)
        self.mute = Gtk.ToggleButton(label="Mute all")
        self.mute.set_name("master.mute")
        self.mute.set_active(self.session.get("muted", False))
        self.mute.connect("toggled", self.master)
        self.ceiling = Dial("Output ceiling", -24, -1, -1, -1, " dBFS", performance=True)
        self.ceiling.set_name("master.ceiling")
        self.ceiling.set_value(self.session["ceiling"])
        self.ceiling.connect("value-changed", self.master)
        self.loop_style = Gtk.CssProvider()
        self.loop_style.load_from_data(b"""
            button.backing-note:checked {background-image:none;background-color:#294a64;color:white;
                border-color:#172c40;box-shadow:inset 0 3px 3px rgba(0,0,0,0.6);}
            button.clip-control {padding: 2px 5px; min-width: 16px;}
            button.playing {background-image:none;background-color:#c5dfbf;color:#18371d;}
            button.queued {background-image:none;background-color:#ffde98;color:#382808;}
        """)
        self.playlist.add_button(header, "previous", "Restart song or go back within the first 3 seconds",
                                 lambda: self.playlist.step(-1),
                                 "media-skip-backward-symbolic")
        header.pack_start(self.play, False, False, 0)
        self.playlist.add_button(header, "next", "Next song", lambda: self.playlist.step(1),
                                 "media-skip-forward-symbolic")
        self.dj = DjControls(self.audio, self.session, self.save)
        self.time = Gtk.Label(label="0:00")
        self.seek = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 0.01)
        self.seek.set_name("transport.seek")
        self.seek.midi_discrete = True
        self.seek.set_draw_value(False)
        self.seek.set_hexpand(True)
        self.seek.connect("value-changed", self.seek_change)
        self.room_back = button("◀", lambda: self.queue_moves(self.loop_controls, -1), "transport.previous_bar")
        self.room_forward = button("▶", lambda: self.queue_moves(self.loop_controls, 1), "transport.next_bar")
        for arrow, hint in ((self.room_back, "Move all panes back one bar"),
                            (self.room_forward, "Move all panes forward one bar")):
            arrow.get_accessible().set_name(hint)
            arrow.set_tooltip_text(hint + " on the launch grid")
        self.tempo = NumberField("Global BPM", 20, 999, 126)
        self.tempo.set_name("transport.bpm")
        self.tempo.set_tooltip_text("Tempo for all songs and panes. Drag up or down, or click and type. "
                                    "Hold Shift for 0.1 BPM steps.")
        saved_bpm = self.session.get("bpm", 126)
        self.tempo.set_value(saved_bpm if isinstance(saved_bpm, (int, float)) else 126)
        self.audio.call("tempo", self.tempo.get_value())
        self.tempo.connect("value-changed", self.tempo_changed)
        self.quant = Gtk.ComboBoxText()
        self.quant.set_name("transport.quantization")
        self.quant.get_accessible().set_name("Launch quantization")
        for ident, title in [("cycle", "Next loop"), ("8", "8 bars"), ("4", "4 bars"), ("2", "2 bars"),
                             ("1", "1 bar"), (".5", "½ bar"), (".25", "¼ bar"),
                             (".125", "⅛ bar"), (".0625", "¹⁄₁₆ bar")]:
            self.quant.append(ident, title)
        if not self.quant.set_active_id(self.session.get("quantization", "cycle")):
            self.quant.set_active_id("cycle")
        self.quant.connect("changed", self.quant_changed)
        self.jobs = SongImport(self)
        self.status = Gtk.Label(xalign=0)
        arrange(self, outer, header)
        self.library.rows.connect(
            "row-selected",
            lambda _, row: (
                self.versions.show_song(row.key),
                self.compose_view.show_song(row.key) if hasattr(self, "compose_view") else None,
            ) if row and hasattr(row, "key") else None,
        )
        self.notice = Gtk.Label(xalign=0, ellipsize=3)
        self.notice.set_no_show_all(True)
        outer.pack_start(self.notice, False, False, 0)
        self.info = ""
        self.refresh_lists()
        self.refresh_loop_controls()
        self.device_dialog = self.build_devices()
        self.midi_map.discover(self.device_dialog)
        self.midi_map.discover(outer)
        GLib.timeout_add_seconds(1, self.refresh_versions)
        GLib.timeout_add_seconds(15, self.refresh_recordings)
        self.window.show_all()
        self.configure()
        self.version_rack.select()
        self.restore_builder_mix()
        self.master()
        self.apply_mutes()
        self.seek.set_sensitive(False)
        if self.playlist.current:
            self.load_playlist_item(self.playlist.current, False)
        GLib.timeout_add(35, self.tick)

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
        strips = list(self.strips)
        for lane, (key, room) in self.scored_mics.items():
            self.capture_scored_mic(lane, key)
            strips[lane] = dict(strips[lane], voice=room["voice"], tal_params=room["params"],
                                tal_source_level=room["source"],
                                vocoder=[room["wet"], *strips[lane]["vocoder"][1:]])
        tmp.write_text(json.dumps(dict(self.session, strips=strips), ensure_ascii=False))
        tmp.replace(STATE)
        return False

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
        song, item = self.versions.song, self.versions.entry
        extra = dict(self.versions.extra)
        extra.update(self.compose_view.catalog.refresh())
        self.library.show_catalog(self.songs, self.browser_songs, self.has_midi, extra)
        self.compose_view.catalog.add_lyrics(self.library.items)
        self.library.rows.invalidate_filter()
        self.playlist.refresh()
        if hasattr(self, "compose_view"):
            self.compose_view.refresh()
        if song and song in self.library.items:
            self.versions.show_song(song, item)

    def refresh_versions(self):
        if self.closed:
            return False
        if self.versions.update():
            self.refresh_song_browser()
        return True

    def refresh_recordings(self):
        if self.closed:
            return False
        if self.library_scan is None:
            self.library_scan = self.pool.submit(self.audio.zone.scan_library, self.playlist_songs)
            self.library_scan.add_done_callback(lambda task: GLib.idle_add(self.recordings_ready, task))
        return True

    def recordings_ready(self, task):
        self.library_scan = None
        if self.closed:
            return False
        try:
            recordings, songs = task.result()
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self.info = f"Recording scan failed · {exc}"
            return False
        # Never replace clocks or remove a section under a live mic or pending launch.
        busy = {strip[field] for strip in self.strips for field in ("anchor", "lyrics")}
        for target in (self.request, self.selected_mix, self.pending and self.pending["target"]):
            if target:
                busy.add(target[0])
        for key in busy & self.playlist_songs.keys():
            songs[key] = self.playlist_songs[key]
        if recordings != self.recordings or songs != self.playlist_songs:
            for key in self.playlist_songs.keys() - songs.keys():
                del self.songs[key]
            self.recordings, self.playlist_songs = recordings, songs
            self.songs.update(songs)
            self.refresh_lists()
        return False

    def has_midi(self, key):
        if self.songs[key].get("playlist"):
            return True
        score = self.audio.backing_ids.get(key, self.songs[key].get("scoreId", key))
        return self.audio.zone.reference(key, "full") or (score and self.audio.call("has_carrier", score.encode()))

    def source_button(self, slot):
        first = next(iter(self.source_buttons.values()), None)
        control = Gtk.RadioButton.new_with_label_from_widget(first, "♫")
        control.set_name(f"mic.{slot}.backing_source")
        control.set_mode(False)
        control.set_valign(Gtk.Align.START)
        control.set_tooltip_text("Use this slot for the backing track")
        style = control.get_style_context()
        style.add_class("backing-note")
        style.add_provider(self.loop_style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        control.get_accessible().set_name("Audio from " + MIC_NAMES[slot - 1])
        def use_source(widget):
            if widget.get_active():
                self.builder_request += 1
                self.select_source()
        control.connect("toggled", use_source)
        self.source_buttons[slot] = control
        return control

    def source_key(self, slot):
        mic = self.strips[slot - 1]
        # Following another mic borrows its vocal score. Backing ownership
        # stays with this slot's directly assigned song or its lyric edition.
        anchor = mic["anchor"]
        return anchor if anchor in self.songs else mic["lyrics"]

    def assignment_changed(self, slot):
        self.check.finish()
        key = self.source_key(slot)
        current = self.slot_clocks.get(slot)
        if current and current[0] != key:
            self.slot_clocks.pop(slot)
            self.actions.pop(slot, None)
            self.nudges.pop(slot, None)
        active = next(i for i, w in self.source_buttons.items() if w.get_active())
        if not self.source_key(active) and key:
            self.source_buttons[slot].set_active(True)
        self.select_source()
        if key and slot != self.shown_source[0]:
            try:
                self.slot_clock(slot, key)
            except (OSError, wave.Error) as error:
                self.info = str(error)
        self.refresh_loop_controls()

    def change_mix(self, widget, slot):
        mode = widget.get_active_id()
        strip = self.strips[slot - 1]
        strip["muted"] = mode == "mute"
        if not strip["muted"]:
            strip["playback_mode"] = mode
        self.apply_mutes()
        self.show_vocoder_controls(slot - 1)
        if self.source_buttons[slot].get_active():
            self.select_source()
        self.save()

    def apply_mutes(self):
        self.audio.call("mute_lanes", sum(1 << i for i, s in enumerate(self.strips) if s["muted"]))

    def tempo_changed(self, widget):
        bpm = widget.get_value()
        self.audio.call("tempo", bpm)
        self.session["bpm"] = bpm
        self.save()

    def scheduling_time(self):
        period = max(1, self.audio.call("status", 0)) / 48000
        bar = self.conductor_bar() + period * self.tempo.get_value() / 240
        return self.master_clock.seconds(bar)

    def quant_changed(self, widget):
        self.session["quantization"] = widget.get_active_id()
        if self.ready:
            self.sync_launch()
            self.apply_slot_actions()
            future = self.scheduling_time()
            edge = self.master_clock.bar(self.master_clock.next_edge(future, widget.get_active_id()))
            for slot, (key, choice, clock, old_edge) in list(self.actions.items()):
                current = self.slot_clocks.get(slot)
                if current and current[:2] != (key, choice):
                    clock = ClipClock(clock.region, clock.origin + launch_origin(choice, edge) - launch_origin(choice, old_edge))
                self.actions[slot] = (key, choice, clock, edge)
            if self.pending:
                self.cancel_launch()
                self.select_source()
        self.save()

    def loop_control(self, slot):
        box = Gtk.Box(spacing=0)
        box.get_style_context().add_class("linked")
        name = MIC_NAMES[slot - 1]
        back = button("◀", lambda: self.skip_bar(slot, -1), f"mic.{slot}.previous_bar")
        select = Gtk.ComboBoxText()
        select.set_name(f"mic.{slot}.section")
        select.set_id_column(1)
        select.get_cells()[0].set_property("width-chars", 10)
        select.get_cells()[0].set_property("ellipsize", 3)
        select.family = None
        select.handler = select.connect("changed", lambda w: self.choose_loop(slot, w.get_active_id())
                                        if w.get_active_id() else None)
        forward = button("▶", lambda: self.skip_bar(slot, 1), f"mic.{slot}.next_bar")
        for widget, hint in ((back, "Move this pane back one bar on the launch grid"),
                             (select, "Loop section"), (forward, "Move this pane forward one bar on the launch grid")):
            widget.get_accessible().set_name(f"{name} · {hint}")
            widget.set_tooltip_text(hint)
            widget.get_style_context().add_provider(self.loop_style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            box.add(widget)
        self.loop_controls[slot] = (select, back, forward)
        return box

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
            return wav.getnframes() / wav.getframerate()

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
        self.check.finish()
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
            edge = self.master_clock.bar(self.master_clock.next_edge(elapsed, self.quant.get_active_id()))
            # Further taps can edit a move already queued for the upcoming edge.
            for slot in moves:
                queued = self.actions.get(slot)
                if queued and now < queued[3] < edge:
                    edge = queued[3]
        for slot, (choice, region) in moves.items():
            self.plan_slot_move(slot, choice, region, bars, edge, running)
        if selected in moves:
            self.select_source()
        self.refresh_loop_controls()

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
        if not self.ready or (slot == self.playing_slot and not self.check.running and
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

    def refresh_loop_controls(self):
        self.update_pane_audio()
        can_skip = self.ready and any(self.source_key(slot) for slot in self.loop_controls)
        self.room_back.set_sensitive(can_skip)
        self.room_forward.set_sensitive(can_skip)
        queued = self.pending["target"] if self.pending else self.request
        for slot, (select, back, forward) in self.loop_controls.items():
            key = self.source_key(slot)
            family = self.song_families.get(key)
            choice = self.loop_choice(slot, key) if family else None
            active = self.playing_slot == slot
            current = self.slot_clocks.get(slot)
            audible = self.selected_mix[1] if active and self.selected_mix else None
            current_choice = audible if active else current[1] if current and current[0] == key else choice
            waiting = slot in self.actions or (slot == self.shown_source[0] and queued)
            options = self.section_menu(family) if family else ()
            with select.handler_block(select.handler):
                if select.family is not options:
                    select.remove_all()
                    for ident, label in options:
                        select.append(ident, label)
                    select.family = options
                selected = choice if waiting else current_choice
                if selected and select.get_active_id() != selected:
                    select.set_active_id(selected)
            select.set_sensitive(bool(family))
            style = select.get_style_context()
            (style.add_class if waiting else style.remove_class)("queued")
            for arrow, direction in ((back, -1), (forward, 1)):
                queued_arrow = slot in self.actions and self.nudges.get(slot, 0) * direction > 0
                ctx = arrow.get_style_context()
                if queued_arrow:
                    ctx.add_class("queued")
                else:
                    ctx.remove_class("queued")
            back.set_sensitive(bool(key and self.ready))
            forward.set_sensitive(bool(key and self.ready))

    def cancel_launch(self):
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
        self.check.finish()
        slot = next(i for i, w in self.source_buttons.items() if w.get_active())
        key = self.source_key(slot)
        backing_slot = slot if key else None
        route_changed = backing_slot != self.backing_slot
        self.backing_slot = backing_slot
        if not key:
            self.audio.call("backing_enabled", False)
            # An empty backing selector silences accompaniment. Keep an assigned
            # song as the timing reference for the singer panes and live voices.
            candidates = [self.playing_slot, *self.source_buttons]
            slot = next((i for i in candidates if i and self.source_key(i)), slot)
            key = self.source_key(slot)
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
            self.loading = self.pool.submit(decode, path, 2)

    def mic_sound(self, lane):
        s = self.strips[lane]
        return dict(voice=s["voice"], params=dict(s["tal_params"]),
                    wet=s["vocoder"][0], source=s["tal_source_level"])

    def apply_mic_sound(self, lane, sound):
        self.strips[lane]["voice"] = sound["voice"]
        self.tal_panels[lane].restore(sound["params"])
        panel = self.vocoder_panels[lane]
        panel.controls[0].set_value(sound["wet"])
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

    def restore_builder_mix(self):
        baseline = self.session.get("builder_previous_mix")
        if baseline:
            if "leadVocalMode" in baseline:
                self.vocal_modes[3].set_active_id(baseline["leadVocalMode"])
            for rack, values in zip(self.preset_controls, baseline["lanes"]):
                for name, value in values.items():
                    rack.set_control(name, value)
            self.tempo.set_value(baseline["tempo"])
            self.source_buttons[baseline["slot"]].set_active(True)
            del self.session["builder_previous_mix"]

    def prepare_robot_mixes(self, version, songs, lanes):
        """Pick the voice before activating the score, keeping room settings separate."""
        saved = self.session.get("version_robots", {}).get(version, {})
        mixes = {}
        for song in songs.values():
            if not song.get("builderBlends"):
                continue
            mic = song["builderMic"]
            i = mic - 1
            direct = next(v for v in song["builderBlends"] if v is not None)
            mixes[mic] = (round(100 * (1 - direct)), 0)
            if not song.get("builderRobotDefault"):
                continue
            previous = saved.get(str(mic), {})
            if song.get("builderDuetHold"):
                lanes[i]["midi_hold"] = self.strips[i]["midi_hold"]
                self.preset_controls[i].set_control("midi_hold", previous.get("midi_hold", True))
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

    def load_built_version(self, version, *, playlist=False, play=False):
        self.check.finish()
        self.builder_request += 1
        token = self.builder_request
        self.preparing_version = token
        self.version_autoplay = play
        self.info = "Preparing built song"
        task = self.pool.submit(song_builder_desk.prepare_version, song_builder_desk.database_path(), version)
        def finished():
            if self.closed or token != self.builder_request:
                return False
            try:
                songs = task.result()
                self.release_scored_mics()
                self.version_rack.select()
                self.restore_builder_mix()
                controls = ("pulse.enabled", "delay.enabled", "reverb", "voice", "midi_version", "mix")
                take = next(iter(songs.values()))
                lead_mics = {song["builderMic"] for song in songs.values() if song["builderLead"]}
                blended = {song["builderMic"] for song in songs.values() if song.get("builderBlends")}
                lanes = [{key: rack.bindings[key][2]() for key in controls} for rack in self.preset_controls]
                for mic in lead_mics | blended:
                    lanes[mic - 1]["vocal_mode"] = self.vocal_modes[mic - 1].get_active_id()
                    if mic in lead_mics and take.get("leadVocalEngine"):
                        lanes[mic - 1]["vocal_engine"] = self.vocal_engines[mic - 1].get_active_id()
                self.session["builder_previous_mix"] = dict(
                    lanes=lanes,
                    tempo=self.tempo.get_value(), slot=next(i for i,w in self.source_buttons.items() if w.get_active()))
                robot_mixes = self.prepare_robot_mixes(version, songs, lanes)
                song_builder_desk.activate(self, songs, playlist=playlist, play=self.version_autoplay)
                self.chant_choice.reset(songs)
                backing_mics = tuple(s["builderMic"] for s in songs.values() if not s["builderLead"])
                self.version_rack.select(version, take["performanceControls"], title=take["builderVersionName"],
                                         backing_mics=backing_mics, robot_mixes=robot_mixes)
                self.take_controls.set_visible(bool(robot_mixes or take["performanceControls"]))
                if hasattr(self, "compose_view"):
                    self.compose_view.show_now_playing_version(take)
            except Exception as exc:
                self.info = "Built song unavailable · " + str(exc)
            self.preparing_version = None
            return False
        task.add_done_callback(lambda _: GLib.idle_add(finished))

    def reload_songs(self):
        self.songs = calibrated_catalog(catalog())
        self.songs.update(self.builder_songs)
        self.audio.import_scores(self.songs)
        self.songs.update(self.playlist_songs)
        self.refresh_lists()
        self.configure()

    def pair_panes(self, first, second):
        for index in (first, second):
            pair = self.bar_pairs.get(index)
            if pair:
                for member in (pair["first"], pair["second"]):
                    del self.bar_pairs[member]
        if second is not None:
            key = self.strips[first]["lyrics"] or self.strips[second]["lyrics"]
            pair = dict(first=first, second=second, lyrics=key)
            self.bar_pairs[first] = self.bar_pairs[second] = pair
        self.configure()

    def cell(self, i):
        s = self.strips[i]
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7, margin=7)

        def change(key, v):
            if key in ("lyrics", "anchor"):
                self.set_song_assignment(i, key, v)
            else:
                s[key] = v
            self.configure()
            if key in ("lyrics", "anchor"):
                self.assignment_changed(i + 1)
            self.save()

        def assign(field, key):
            if key not in self.songs:
                return False
            if field == "lyrics" and i in self.bar_pairs:
                self.bar_pairs[i]["lyrics"] = key
            change(field, key)
            return True

        presets = PanePresets(self.session["presets"], self.save, MIC_NAMES[i], f"mic.{i+1}")
        self.preset_controls.append(presets)
        presets.bind("voice", "Voice", None, lambda: s["voice"], lambda v: self.voice(i, v) if v != s["voice"] else None)
        midi = Gtk.ComboBoxText()
        midi.set_name(f"mic.{i+1}.midi_version")
        midi.get_accessible().set_name(MIC_NAMES[i] + " MIDI arrangement")
        midi.set_tooltip_text("Choose the arrangement for the MIDI monitor and scored voices on this pane")
        midi.append("all", VERSIONS["all"])
        midi.set_active_id("all")
        midi.options = {"all": VERSIONS["all"]}
        self.midi_controls.append(midi)
        def choose_version(widget):
            value = widget.get_active_id()
            if value:
                change("midi_version", value)
        midi.handler = midi.connect("changed", choose_version)
        presets.bind("midi_version", "MIDI arrangement", None, lambda: s["midi_version"],
                     lambda v: change("midi_version", v))
        hold = Gtk.CheckButton(label="Hold notes")
        hold.get_accessible().set_name(MIC_NAMES[i] + " MIDI hold notes")
        hold.set_tooltip_text("Sustain the MIDI carrier until the next note or chord.")
        hold.set_active(s["midi_hold"])
        hold.connect("toggled", lambda w: change("midi_hold", w.get_active()))
        presets.bind("midi_hold", "MIDI hold notes", None, hold.get_active, hold.set_active)

        targets = Gtk.Box(spacing=4)
        anchor = SongTarget("Hear", self.library, lambda key: assign("anchor", key))
        lyrics = SongTarget("See", self.library, lambda key: assign("lyrics", key))
        anchor.set_name(f"mic.{i+1}.anchor_song")
        lyrics.set_name(f"mic.{i+1}.lyric_song")
        targets.add(self.loop_control(i + 1))
        targets.pack_end(self.source_button(i + 1), False, False, 0)
        box.pack_start(targets, False, False, 0)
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
        row = Gtk.Box(spacing=4)
        for control in (vocal, split):
            control.set_no_show_all(True)
            row.pack_start(control, False, False, 0)
        box.pack_start(row, False, False, 0)
        pairs = [(None, "Unbind panes")] + [
            (j, f"Alternate with {MIC_NAMES[j]}") for j in range(4) if j != i
        ]
        pairing = picker("Alternate bars", lambda: pairs, lambda j: self.pair_panes(i, j),
                         lambda: next((j for j in range(4) if j != i and i in self.bar_pairs
                                       and self.bar_pairs[i] is self.bar_pairs.get(j)), None))
        self.pair_controls.append(pairing)
        modes = [("natural", "Natural voice"), ("autotune", "Autotune")]
        modes.extend((f"mic:{j}", f"Follow {MIC_NAMES[j]}") for j in range(4) if j != i)
        mode = picker("Hear mode", lambda: modes, lambda v: change("anchor", v),
                      lambda: s["anchor"], lambda v: v.startswith("mic:") and resolve(self.strips, int(v[4:]), i) is None)

        self.hear_modes.append(mode)

        controls = Gtk.Box(spacing=5)
        effects = picker(
            "", lambda: [(v, ("Follow song parts" if v == 1 and self.songs.get(s["lyrics"], {}).get("builderVersion")
                               else VOICE_OPTIONS[v])) for v in (0, *SCORE_VOICES, *LIVE_VOICES, *range(2, len(VOICES)), PITCH_SHIFT)],
            lambda v: self.voice(i, v),
            lambda: s["voice"])
        mode.set_name(f"mic.{i+1}.hear_mode")
        pairing.set_name(f"mic.{i+1}.alternate_bars")
        effects.set_name(f"mic.{i+1}.voice")
        hear = button("Hear", lambda: self.audition(i), f"mic.{i+1}.hear")
        hear.midi_state = lambda: self.audio.call("hearing", i)
        meter = Gtk.LevelBar(min_value=0, max_value=1)
        meter.set_mode(Gtk.LevelBarMode.DISCRETE)
        meter.set_max_value(10)
        meter_style = Gtk.CssProvider()
        meter_style.load_from_data(
            b"levelbar trough {padding: 1px; background: #d2d6d1;} "
            b"levelbar block {min-width: 3px; min-height: 5px; margin: 0 1px; border: none;} "
            b"levelbar block.empty {background: #b1b8b0;} "
            b"levelbar block.filled {background: #4f8564;}"
        )
        meter.get_style_context().add_provider(
            meter_style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        meter.set_valign(Gtk.Align.CENTER)
        meter.set_tooltip_text(f"{MIC_NAMES[i]} input level")
        meter.get_accessible().set_name(f"{MIC_NAMES[i]} input level")
        meter.set_hexpand(True)
        rack = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        rack.set_size_request(210, -1)
        rack.set_hexpand(False)
        box.pack_start(rack, False, False, 0)
        mix = Gtk.ComboBoxText()
        for key, label in BACKING_MIXES.items():
            mix.append(key, label)
        mix.append("mute", "Mute backing")
        mix.set_active_id("mute" if s["muted"] else s["playback_mode"])
        mix.get_accessible().set_name(MIC_NAMES[i] + " mix")
        mix.set_tooltip_text("Stripped plays the drum stem. Stripped + MIDI adds this pane’s selected MIDI arrangement.")
        mix.connect("changed", self.change_mix, i + 1)
        self.mix_controls[i + 1] = mix
        presets.bind("mix", "Backing mix", None, mix.get_active_id, mix.set_active_id)
        for w in [mode, effects, hear, meter, pairing]:
            controls.add(w)
        rack.pack_start(controls, False, False, 0)
        vocals = Gtk.Box(spacing=4)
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
        presets.bind("vocal_mode", "Vocal mode", None, mode_select.get_active_id, mode_select.set_active_id)
        vocals.add(mode_select)
        engine = Gtk.ComboBoxText()
        engine.set_name(f"mic.{i+1}.vocal_engine")
        engine.get_accessible().set_name(MIC_NAMES[i] + " tuning engine")
        engine.set_tooltip_text("Tunes the lead and its automatic harmonies before the voice effect. Choose Dry to hear them alone.")
        for value, label in VOCAL_ENGINES.items():
            engine.append(value, label)
        engine.set_active_id(s["vocal_engine"])
        engine.connect("changed", lambda w: change("vocal_engine", w.get_active_id()))
        self.vocal_engines.append(engine)
        presets.bind("vocal_engine", "Tuning engine", None, engine.get_active_id, engine.set_active_id)
        vocals.add(Gtk.Label(label="Engine"))
        vocals.add(engine)
        retune = Dial(MIC_NAMES[i] + " retune time", 0, 400, s["retune_ms"], 40, " ms")
        retune.set_name(f"mic.{i+1}.retune_ms")
        retune.connect("value-changed", lambda w: change("retune_ms", round(w.get_value())))
        presets.bind("retune_ms", "Retune time", None, retune.get_value, retune.set_value)
        presets.attach_control("retune_ms", retune)
        lane_ctl = {"retune_ms": retune, "pulse_dials": [], "delay_dials": []}
        if hasattr(self, "lane_controls"):
            self.lane_controls.append(lane_ctl)
        vocals.add(Gtk.Label(label="Retune"))
        vocals.add(retune)
        harmony_mix = HarmonyMix(self, i, presets)
        self.harmony_mixes.append(harmony_mix)
        vocals.add(harmony_mix.button(f"mic.{i+1}.harmony_mix"))
        vocals.show_all()
        vocals.set_no_show_all(True)
        rack.pack_start(vocals, False, False, 0)
        vocoder = VocoderControls(MIC_NAMES[i], i, s, self.audio, presets, self.save)
        self.vocoder_panels.append(vocoder)
        rack.pack_start(vocoder.inline, False, False, 0)
        pitch = Gtk.Box(spacing=8)
        for key, label, low, high in (("semitones", "Semitones", -12, 12), ("pitch_wet", "Wet %", 0, 100)):
            control = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, 1)
            control.set_value(s[key])
            control.set_digits(0)
            control.set_size_request(165, -1)
            control.set_name(f"mic.{i+1}.{key}")
            control.get_accessible().set_name(f"{MIC_NAMES[i]} pitch shift {label}")
            control.connect("value-changed", lambda w, k=key: change(k, round(w.get_value())))
            presets.bind(key, label, "pitch_shift", control.get_value, control.set_value, group_label="Pitch Shift")
            presets.attach_control(key, control)
            lane_ctl[key] = control
            pitch.add(Gtk.Label(label=label))
            pitch.pack_start(control, True, True, 0)
        preserve = Gtk.CheckButton(label="Preserve formants")
        preserve.set_name(f"mic.{i+1}.preserve_formants")
        preserve.set_active(s["preserve_formants"])
        preserve.connect("toggled", lambda w: change("preserve_formants", w.get_active()))
        presets.bind("preserve_formants", "Preserve formants", "pitch_shift",
                     preserve.get_active, preserve.set_active, group_label="Pitch Shift")
        presets.attach_control("preserve_formants", preserve)
        lane_ctl["preserve_formants"] = preserve
        pitch.add(preserve)
        pitch.show_all()
        pitch.set_no_show_all(True)
        self.pitch_panels.append(pitch)
        rack.pack_start(pitch, False, False, 0)
        knobs = Gtk.Grid(column_homogeneous=True, column_spacing=3, row_spacing=1)
        rack.pack_start(knobs, False, False, 0)
        names = (
            ("pulse", "Pulse", (0, 1, 2, 3, 7)),
            ("delay", "Delay", (4, 5, 6)),
            ("compressor", "Comp", (8, 9, 10, 11, 12, 13)),
        )
        units = (
            "%",
            "%",
            "%",
            "%",
            "beat",
            "%",
            "%",
            "%",
            " dB",
            ":1",
            " ms",
            " ms",
            " dB",
            " dB",
        )
        compression = {}
        self.compressor_controls.append(compression)
        for group, (effect, tab, parameters) in enumerate(names):
            toggle = Gtk.CheckButton(label=tab)
            if effect == "compressor":
                compression["enabled"] = toggle
                toggle.set_name(f"mic.{i + 1}.compressor.enabled")
            elif effect == "pulse":
                lane_ctl["pulse_enabled"] = toggle
            elif effect == "delay":
                lane_ctl["delay_enabled"] = toggle
            toggle.set_active(s[effect])
            toggle.connect("toggled", lambda b, k=effect: change(k, b.get_active()))
            presets.bind(effect + ".enabled", "Enabled", effect, toggle.get_active, toggle.set_active,
                         group_label=tab)
            knobs.attach(toggle, 0, group * 2, 1, 2)
            for pos, j in enumerate(parameters):
                name, lo, hi, default = DESK_PARAMS[j]
                value = Dial(
                    f"{MIC_NAMES[i]} {name}", lo, hi, s["values"][j], default, units[j]
                )

                if effect == "compressor":
                    key = COMPRESSOR_FIELDS[j - 8][0]
                    compression[key] = value
                    value.set_name(f"mic.{i + 1}.compressor.{key}")
                elif effect == "pulse":
                    lane_ctl["pulse_dials"].append((name, value))
                elif effect == "delay":
                    lane_ctl["delay_dials"].append((name, value))

                def adjusted(w, n=j):
                    s["values"][n] = w.get_value()
                    self.configure()
                    self.save()

                value.connect("value-changed", adjusted)
                presets.bind(f"values.{j}", name, effect, value.get_value, value.set_value, group_label=tab)
                presets.attach_control(f"values.{j}", value)
                caption = Gtk.EventBox()
                caption.add(Gtk.Label(label=name))
                caption.connect(
                    "button-press-event",
                    lambda _, e, w=value, d=default: w.set_value(d)
                    if e.type == Gdk.EventType.DOUBLE_BUTTON_PRESS
                    else False,
                )
                knobs.attach(caption, pos + 1, group * 2, 1, 1)
                knobs.attach(value, pos + 1, group * 2 + 1, 1, 1)
        dynamics = {}
        if hasattr(self, "dynamics_controls"):
            self.dynamics_controls.append(dynamics)
        for column, (key, label, lo, hi, default, off, hint) in enumerate(MIC_DYNAMICS, 4):
            dial = Dial(f"{MIC_NAMES[i]} {label}", lo, hi, s[key], default, " dB",
                        formatter=lambda v, off=off: "Off" if v == off else f"{v:.0f} dB")
            dial.set_tooltip_text(hint + " Independent of Comp. Double-click to reset to default.")
            dial.connect("value-changed", lambda w, k=key: change(k, w.get_value()))
            dynamics[key] = dial
            presets.bind(key, label, "dynamics", dial.get_value, dial.set_value)
            presets.attach_control(key, dial)
            knobs.attach(Gtk.Label(label=label), column, 2, 1, 1)
            knobs.attach(dial, column, 3, 1, 1)
        room = Dial(f"{MIC_NAMES[i]} room reverb", 0, 65, s["reverb"], 0, "%")
        room.connect("value-changed", lambda w: change("reverb", round(w.get_value())))
        lane_ctl["reverb"] = room
        knobs.attach(Gtk.Label(label="Reverb"), 6, 0, 1, 1)
        knobs.attach(room, 6, 1, 1, 1)
        lead = Dial(f"{MIC_NAMES[i]} vocal lead", 0, 100, s["lead"], 70, "%")
        lead.set_tooltip_text("Level of the extra scored melody. TAL plays this line at full strength "
                              "above 0%. Set to 0% to remove it.")
        lead.connect("value-changed", lambda w: change("lead", round(w.get_value())))
        knobs.attach(Gtk.Label(label="Lead"), 6, 2, 1, 1)
        knobs.attach(lead, 6, 3, 1, 1)
        presets.bind("reverb", "Reverb", None, room.get_value, room.set_value)
        presets.bind("lead", "Vocal lead", "vocoder", lead.get_value, lead.set_value)
        presets.attach_control("reverb", room)
        presets.attach_control("lead", lead)
        status = Gtk.Label(xalign=0)
        status.set_ellipsize(3)
        playback = Gtk.Box(spacing=5)
        playback.add(self.test.buttons[i])
        playback.add(self.test.sources[i])
        playback.add(Gtk.Label(label="Test level"))
        playback.add(self.test.levels[i])
        playback.add(mix)
        mappings = self.session.get("midi_mappings", {})
        tal = TalControls(self.audio, i, self.strips[i]["tal_params"], self.save, mappings)
        def tal_binding(index, widget=None):
            param = tal.params[index]
            title = param.name.decode()
            key = f"tal.{param.id}"
            presets.bind(key, TITLES.get(title, title), "tal", lambda: tal.value(index),
                         lambda v: tal.apply_parameter(index, v), group_label="TAL Vocoder", in_pane=False)
            if widget:
                presets.attach_control(key, widget)
        tal.bind_control = tal_binding
        tal.pad = TalPad(MIC_NAMES[i])
        rack.pack_start(tal.pad, False, False, 0)
        rack.reorder_child(tal.pad, 1)
        playback_position = len(rack.get_children())
        rack.pack_start(playback, False, False, 0)

        def show_pad(*_):
            if not tal.params:
                return
            if not tal.pad.axes:
                tal.pad.bind({tal.params[j].name: dial for j, dial in tal.sliders.items()}, vocoder)
            tal.pad.show()
            rack.reorder_child(playback, 2)

        def hide_pad(*_):
            tal.pad.hide()
            rack.reorder_child(playback, playback_position)

        tal.connect_after("show", show_pad)
        tal.connect("hide", hide_pad)
        tal.set_no_show_all(True)
        self.tal_panels.append(tal)
        playback.add(vocoder.menu)
        playback.pack_start(status, True, True, 0)
        arrangement = Gtk.Box(spacing=6)
        arrangement.add(Gtk.Label(label="MIDI"))
        arrangement.add(midi)
        arrangement.add(hold)
        arrangement.add(vocoder.monitor_glide)
        arrangement.pack_end(presets, False, False, 0)
        rack.pack_start(arrangement, False, False, 0)
        rack.pack_start(tal, False, False, 0)
        presets.bind("tal_params", "All TAL parameters", "tal", lambda: tal.saved,
                     tal.restore, group_label="TAL Vocoder")
        for index, param in enumerate(tal.params):
            name = param.name.decode()
            if index in tal.fixed or name.startswith("MIDI CC "):
                continue
            tal_binding(index)
        if any(k.startswith(f"mic.{i+1}.tal.") for k in mappings):
            tal.build()
        presets.open()
        self.cells.append((lyrics, anchor, effects, hear, meter, status))
        return box

    def set_song_assignment(self, lane, field, value):
        self.builder_request += 1
        self.strips[lane][field] = value
        if field == "anchor" and value in ("natural", "autotune"):
            self.vocal_modes[lane].set_active_id("off" if value == "natural" else "autotune")
        if hasattr(self, "playlist"):
            self.playlist.remember_assignment(lane, field, value)

    def load_playlist_item(self, item, play):
        self.check.finish(resume=False)
        self.sections.reset()
        self.chant_choice.reset()
        self.take_controls.hide()
        # A playlist change starts a new performance from its downbeat. Discard
        # outstanding section launches and decodes on the outgoing song clock.
        self.builder_request += 1
        self.preparing_version = None
        self.audio.call("transport", 0, False)
        self.release_scored_mics()
        self.version_rack.select()
        self.restore_builder_mix()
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
        for pair in self.bar_pairs.values():
            saved = targets.get(f"pair:{pair['first']}:{pair['second']}")
            pair["lyrics"] = saved if saved in self.songs else self.strips[pair["first"]]["lyrics"]
        self.configure()
        if key:
            self.resume_playing = play and self.open_audio()
            for slot in self.source_buttons:
                self.assignment_changed(slot)
            if hasattr(self, "compose_view"):
                self.compose_view.show_now_playing(key)
        elif item:
            self.info = "Unavailable · " + item["label"]
        self.refresh_loop_controls()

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
        scale = vocal_scale_mask(key)
        mask = scale if strip["vocal_mode"] != "off" else 0
        if strip["voice"] == PITCH_SHIFT:
            self.audio.call("pitch_shift", lane, strip["semitones"], strip["pitch_wet"], strip["preserve_formants"])
        chart_source = self.songs.get(resolve(self.strips, lane)["lyrics"], {})
        use_chart = chart_source.get("builderLead", True) or strip["voice"] == 0
        self.audio.call("live_vocals", lane, strip["retune_ms"], strip["vocal_mode"] == "autoharmony" and use_chart, scale)
        flags = (int(strip["pulse"]) | int(strip["delay"]) << 1 |
                 int(strip["compressor"]) << 2 | int(strip["midi_hold"]) << 3 |
                 int(strip["vocal_engine"] == "rubberband") << 4)
        self.audio.call("mic_dynamics", lane, strip["gate_db"], strip["limiter_db"])
        song = self.songs.get(strip["lyrics"], {})
        voice = strip["voice"]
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

    def show_midi_choices(self, lane, carrier, leader):
        if self.ready and carrier in self.songs:
            clip, _, _ = self.pane_transport(leader)
            if clip and clip.get("id") in self.songs and family_key(clip) == family_key(self.songs[carrier]):
                carrier = clip.get("midiOptions", clip["id"])
        options = self.audio.version_labels.get(carrier) or {"all": VERSIONS["all"]}
        midi = self.midi_controls[lane]
        preferred = self.strips[lane]["midi_version"]
        selected = preferred if preferred in options else "all"
        if midi.options != options or midi.get_active_id() != selected:
            with midi.handler_block(midi.handler):
                if midi.options != options:
                    midi.remove_all()
                    for key, label in options.items():
                        midi.append(key, label)
                    midi.options = options
                midi.set_active_id(selected)
        midi.set_sensitive(len(options) > 1 and not self.vocal_controls[lane][0].get_active_id())

    def show_vocoder_controls(self, lane):
        strip = self.strips[lane]
        voice = strip["voice"]
        self.vocoder_panels[lane].show_for(
            inline=voice in (1, VOCODER_HOLD, TAL_VOCODER, RUBBER_CHORD), rubber=voice == RUBBER_CHORD,
            harmony=voice in CHORD_ENGINES, tal=voice == TAL_VOCODER,
            glide=voice != CHORD_TUNE,
            monitor=not strip["muted"] and strip["playback_mode"] in MIDI_MIXES)

    def configure(self):
        self.carrier_names = []
        for i, s in enumerate(self.strips):
            source = resolve(self.strips, i)
            carrier = carrier_id(source, self.audio)
            carrier_song = self.songs.get(carrier) or self.songs.get(source["anchor"]) or self.songs.get(source["lyrics"], {})
            if carrier in self.songs:
                self.audio.default_model(self.songs[carrier])
            score_id = self.songs.get(carrier, {}).get("scoreId", carrier)
            loaded_id = self.audio.backing_ids.get(carrier, score_id)
            pair = self.bar_pairs.get(i)
            lyrics_key = pair["lyrics"] if pair else s["lyrics"]
            part_slot = self.vocal_choice(i, carrier_song, self.songs.get(lyrics_key))
            midi_slot = part_slot or list(VERSIONS).index(s["midi_version"])
            self.audio.call("midi_version", i, midi_slot)
            has_carrier = self.audio.call("has_carrier", loaded_id.encode())
            if i < 3 and not self.session.get("builder_previous_mix"):
                # A carrier can be registered with an empty arrangement. TAL
                # needs pitched notes on the selected MIDI track to sing.
                scored = (has_carrier and not carrier_song.get("builderVersion") and
                          self.audio.call("export_notes", loaded_id.encode(), midi_slot, None, 0))
                self.scored_mic(i, carrier if scored else None)
            display_key = carrier if carrier in self.audio.backing_ids else score_id
            self.carrier_names.append(display_key if has_carrier else None)
            # Imported full-length scores carry recording timestamps. Repeating
            # chant scores start on beat one and follow the room's beat count.
            leader = next(index for index, strip in enumerate(self.strips) if strip is source)
            self.show_midi_choices(i, carrier, leader)
            self.audio.call("carrier_clock", i, leader, carrier_song.get("bpm", 0))
            key = self.tuning_key(i)
            self.audio.call("lead_level", i, s["lead"])
            self.audio.call("reverb", i, s["reverb"] / 100)
            self.configure_pitch(i, loaded_id, key)
            lyrics, anc, fx, *_ = self.cells[i]
            pair = self.bar_pairs.get(i)
            song = self.songs.get(pair["lyrics"]) if pair else self.songs.get(s["lyrics"])
            lyrics.show_assignment(song["label"] if song else None)
            partner = (pair["second"] if i == pair["first"] else pair["first"]) if pair else None
            self.pair_controls[i].set_label(f"Bars ↔ {MIC_NAMES[partner]}" if pair else "Alternate bars")
            selected = s["anchor"]
            if selected.startswith("mic:"):
                title = f"Follow {MIC_NAMES[int(selected[4:])]}"
            elif selected == "autotune":
                title = "Autotune · " + (key if key and key != "Unknown" else "Chromatic")
            elif selected == "natural":
                title = None
            else:
                title = self.songs[selected]["label"]
            anc.show_assignment(title)
            label = title if selected.startswith("mic:") else {
                "natural": "Natural", "autotune": "Autotune"
            }.get(selected, "Song")
            mode = self.hear_modes[i]
            mode.set_label(label)
            resolved = self.songs.get(source["anchor"], {}).get("label") or {
                "natural": "Natural voice", "autotune": "Autotune"
            }.get(source["anchor"], source["anchor"])
            routing = f"{MIC_NAMES[i]} hear mode · {label} · {resolved}"
            mode.set_tooltip_text(routing)
            mode.get_accessible().set_name(routing)
            fx.set_label(VOICE_OPTIONS[s["voice"]])
            hint = "Select a voice effect"
            if s["voice"] in SCORE_VOICES:
                hint = (f"Vocoder notes from {carrier}" if has_carrier
                        else "No vocoder score for this assignment. Passing the voice through.")
            vst_harmony = s["voice"] == CHORD_TUNE
            harmony = s["voice"] in CHORD_ENGINES
            # The scored Rubber Band voice takes over the complete mic return.
            self.vocal_modes[i].get_parent().set_visible(s["voice"] != RUBBER_CHORD)
            self.vocal_engines[i].set_sensitive(s["vocal_mode"] != "off" and s["voice"] != RUBBER_CHORD)
            tal = s["voice"] == TAL_VOCODER
            self.pitch_panels[i].set_visible(s["voice"] == PITCH_SHIFT)
            if s["voice"] == PITCH_SHIFT:
                hint = "Shift this voice by a fixed interval. Zero semitones bypasses the shift."
            self.tal_panels[i].set_visible(tal)
            self.show_vocoder_controls(i)
            if harmony:
                engine = CHORD_ENGINES[s["voice"]]
                hint = (f"{engine} · singer harmonized to notes from {carrier}" if has_carrier
                        else "Assign a MIDI score to hear the chord.")
                if vst_harmony and not self.audio.call("chorale_ready", i):
                    hint = "Chorale unavailable. Run scripts/install-chorale-vst3 and reopen the desk."
            if tal:
                hint = (f"TAL-Vocoder-2 · notes from {carrier}" if has_carrier
                        else "The TAL wet return is silent until a score is assigned.")
                if not self.audio.call("tal_ready", i):
                    hint = "The TAL wet return is silent. Run scripts/install-tal-vst3 and reopen the desk."
            patch = LIVE_VOICES.get(s["voice"])
            own_song = self.songs.get(s["lyrics"], {})
            global_patch = own_song.get("builderGlobalVoice")
            fx.set_sensitive(not global_patch)
            if global_patch:
                fx.set_label("Song · " + SOUNDS[global_patch].label)
                hint = "This saved version uses one voice for the song."
            elif patch:
                hint = SOUNDS[patch].source + (" · Assigned score" if has_carrier and
                        not own_song.get("builderLead") else " · C3 audition pitch without a score")
            elif s["voice"] == 1 and own_song.get("builderVersion"):
                names = list(dict.fromkeys(own_song.get("builderPresets", [])))
                fx.set_label(SOUNDS[names[0]].label if len(names) == 1 else "Follow song parts")
                hint = "Saved part voices: " + ", ".join(SOUNDS[name].label for name in names)
            fx.set_tooltip_text(hint)
        self.version_rack.refresh_robots()
        if hasattr(self, "chains_view"):
            sig = tuple((s["voice"], s["vocal_mode"], s["vocal_engine"]) for s in self.strips)
            if sig != getattr(self, "_chain_voice_sig", None):
                self._chain_voice_sig = sig
                for i, chain in enumerate(self.chains_view.mic_chains):
                    chain.rebuild()

    def master(self, *_):
        self.muted = self.mute.get_active()
        self.session["muted"] = self.muted
        self.session["ceiling"] = self.ceiling.get_value()
        self.audio.call("master", self.session["ceiling"], self.muted)
        self.save()

    def elapsed(self):
        return self.audio.call("clock") / 48000 if self.ready else 0.0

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
            bed = task.result() if task else None
            seconds = len(bed) / 96000 if task else self.source_seconds
            region = self.scored_region(family, choice, song, seconds)
            if self.playlist.current and choice == "full" and not (
                    self.sections.window_span and self.sections.version == region.get("builderVersion")):
                region["loop"] = False
            if not self.audio.prepare_track(bed, None, region):
                raise ValueError("Backing contains no audio in this cut")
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
                at = self.master_clock.next_edge(future, self.quant.get_active_id())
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
            pos = (round(pos * 48000) % round(length * 48000)) / 48000
            if self.ready:
                outgoing = boundary / 48000 if boundary >= 0 else self.elapsed()
                region["turn_offset"] = transport_bar(self.backing, outgoing) - transport_bar(region, pos)
            clock = self.sections.clock(region, edge - ClipClock(region).bar(pos))
            if seek is not None:
                pos = min(seek, length)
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
            self.backing_unavailable("Backing unavailable · " + str(exc))

    def backing_unavailable(self, message):
        self.resume_playing = False
        self.audio.call("backing_enabled", False)
        self.backing_slot = None
        self.info = message

    def stage_clocks(self, clock, panes, position):
        if not self.audio.prepare_track(None, None, clock.region):
            raise ValueError("This backing has no playable bars")
        self.slot_clocks = panes
        self.master_clock, self.backing = clock, clock.region
        self.duration = self.backing["end"] - self.backing["start"]
        self.updating = True
        self.seek.set_range(0, self.duration)
        self.updating = False
        self.audio.call("stage_lane", self.playing_slot - 1)
        self.audio.call("stage_backing_enabled", self.backing_slot is not None)
        mode = self.selected_mix[2]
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
        self.info = ""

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

    def mic_connected(self, lane):
        return self.audio.opened and bool(self.routes[lane])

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
            for i in range(4 if cap else 2):
                idx = i if cap else i + 4
                preferred = self.session["routes"][idx]
                fallback = choices[i] if i < len(choices) else ""
                # A device that comes back takes its place again. Others appearing
                # during a song leave a working or briefly missing route alone.
                name = preferred if preferred in ports else self.routes[idx] or fallback
                if name not in ports:
                    continue
                if preferred is not None and name:
                    self.route(idx, name, remember=False)

    def route(self, idx, name, remember=True):
        if (
            self.audio.call(
                "route", idx < 4, idx if idx < 4 else idx - 4, name.encode()
            )
            == 0
        ):
            self.routes[idx] = name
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
        if not self.open_audio():
            return
        self.refresh_devices()
        self.device_dialog.show_all()
        self.device_dialog.present()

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
            # Auto is a policy. A manual route displays the actual connected port,
            # including a fallback when a saved interface briefly disappears.
            active = self.routes[i]
            selected = "auto" if preferred == "" else active if active in ports else "missing" if missing else ""
            if choices.get_active_id() != selected:
                choices.set_active_id(selected)
        return True

    def route_changed(self, choices, i):
        self.choose_route(i, choices.get_active_id())
        self.refresh_route(i)

    def build_devices(self):
        d = Gtk.Dialog(title="Audio I/O · 48 kHz", transient_for=self.window, destroy_with_parent=True)
        close = d.add_button("Close", Gtk.ResponseType.CLOSE)
        close.set_name("audio.close")
        d.connect("response", lambda w, *_: w.hide())
        d.connect("delete-event", lambda w, *_: w.hide() or True)
        d.connect("key-press-event", self.transport_key)
        self.device_choices = []
        area = d.get_content_area()
        area.set_border_width(10)
        for i in range(6):
            row = Gtk.Box(spacing=8)
            row.add(
                Gtk.Label(
                    label=MIC_NAMES[i] if i < 4 else ["Left out", "Right out"][i - 4]
                )
            )
            choices = Gtk.ComboBoxText()
            choices.set_name(f"audio.route.{i+1}")
            choices.route_signature = None
            choices.midi_prepare = lambda j=i: self.refresh_route(j)
            choices.midi_choices = lambda w=choices: ([row[1] for row in w.get_model() if row[1] != "missing"],
                                                       w.get_active_id(), w.set_active_id)
            choices.route_handler = choices.connect("changed", self.route_changed, i)
            self.device_choices.append(choices)
            row.add(choices)
            area.add(row)
        buffer = Gtk.ComboBoxText()
        buffer.set_name("audio.character_buffer")
        buffer.append("2", "40 ms · fast")
        buffer.append("4", "80 ms · stable")
        buffer.set_active_id(str(self.session.get("gpu_hops", 4)))

        def latency(w):
            hops = int(w.get_active_id())
            self.session["gpu_hops"] = hops
            self.audio.call("buffer", hops)
            self.save()
            self.test.refresh()

        buffer.connect("changed", latency)
        area.add(Gtk.Label(label="Character monitor buffer · Homer totals 45 ms fast / 90 ms stable", xalign=0))
        area.add(buffer)
        return d

    def transport_key(self, window, event):
        if (event.state & Gtk.accelerator_get_default_mod_mask() == Gdk.ModifierType.CONTROL_MASK
                and not isinstance(window.get_focus(), (Gtk.Editable, Gtk.TextView)) and self.sections.get_visible()
                and not self.check.running and self.sections.available()):
            control = {Gdk.KEY_Left: self.sections.previous, Gdk.KEY_Right: self.sections.next,
                       Gdk.KEY_l: self.sections.loop, Gdk.KEY_L: self.sections.loop}.get(event.keyval)
            if control is not None:
                control.clicked()
                return True
        if window is self.window and event.keyval == Gdk.KEY_F11:
            if window.get_window().get_state() & Gdk.WindowState.FULLSCREEN:
                window.unfullscreen()
            else:
                window.fullscreen()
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
        self.builder_request += 1
        self.sync_launch()
        self.actions.clear()
        self.playlist.ended = False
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
        self.refresh_loop_controls()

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

    def voice(self, i, voice):
        if self.songs.get(self.strips[i]["lyrics"], {}).get("builderGlobalVoice"):
            return
        sound = SOUNDS.get(LIVE_VOICES.get(voice))
        if sound and sound.engine in ("Chorale", "TAL"):
            if not self.audio.call("builder_plugin", i, int(sound.engine == "Chorale")):
                self.info = f"{sound.engine} is unavailable on {MIC_NAMES[i]}."
                return
        self.audio.call("hear", i, -1)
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

    def audition(self, i):
        if not self.open_audio():
            return
        id = (
            -1 if self.audio.call("hearing", i) else max(0, self.strips[i]["voice"] - 2)
        )
        if not self.audio.call("hear", i, id):
            self.info = "Recorded audition unavailable."

    def show_stage(self):
        self.stage.show_all()
        self.stage.present()

    def tick(self):
        if self.closed:
            return False
        self.sync_launch()
        self.apply_slot_actions()
        for lane, (carrier, previous) in self.tuning.items():
            key = self.tuning_key(lane)
            if key != previous:
                self.configure_pitch(lane, carrier, key)
                if self.strips[lane]["anchor"] == "autotune":
                    self.cells[lane][1].show_assignment("Autotune · " + (key if key and key != "Unknown" else "Chromatic"))
        if self.loading and self.loading.done():
            self.install()
        self.playlist.check_end()
        if self.pending:
            p = self.pending
            beats = max(0, 4 * (self.master_clock.bar(p["boundary"]) - self.conductor_bar()))
            family, choice, _ = p["target"]
            n = self.nudges.get(p["slot"], 0) if p["slot"] in self.actions else 0
            move = f" · {n:+d} bar" if n else ""
            self.info = f"Queued · {self.songs[family]['title']} · {self.loops[family][choice].label}{move} · {beats:.1f} beats"
        self.refresh_loop_controls()
        self.test.refresh()
        self.check.refresh()
        self.sections.refresh()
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
        self.backing_volume.show_level(self.audio.call("backing_peak"))
        for i, (_, _, _, hear, meter, label) in enumerate(self.cells):
            if self.ready and self.carrier_names[i] in self.songs:
                source = resolve(self.strips, i)
                leader = next(j for j, strip in enumerate(self.strips) if strip is source)
                self.show_midi_choices(i, self.carrier_names[i], leader)
            hear.set_sensitive(not self.test.active[i])
            update_label(
                hear, "Stop sample" if self.audio.call("hearing", i) else "Hear"
            )
            peak = self.audio.call("peak", i)
            meter.set_value(10 * min(1.0, peak))
            self.mic_mix.volumes[i].show_level(peak)
            status = self.worker_status[i]
            if self.strips[i]["voice"] == CHORD_TUNE and not self.audio.call("chorale_ready", i):
                status = "Chorale VST3 unavailable · muted"
            elif self.strips[i]["voice"] == TAL_VOCODER and not self.audio.call("tal_ready", i):
                status = "TAL-Vocoder-2 unavailable · muted"
            elif status == "GPU live":
                wet, missed = self.worker_start[i]
                if isinstance(self.workers[i], LiveHomer):
                    status = self.workers[i].status()
                else:
                    status += f" · {self.audio.call('wet', i) - wet} converted"
                status += f" · {self.audio.call('misses', i) - missed} late"
            update_label(label, " · ".join(filter(None, (self.test.messages[i], status))))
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
            current = f"{state} · {self.songs[family]['title']} · {self.loops[family][choice].label}"
            if mode in MIDI_MIXES:
                name = self.carrier_names[self.playing_slot - 1]
                if name in self.songs and name in self.audio.backing_ids:
                    source = resolve(self.strips, self.playing_slot - 1)
                    leader = next(i for i, strip in enumerate(self.strips) if strip is source)
                    clip, _, _ = self.pane_transport(leader)
                    assigned = self.songs[name]
                    if clip and clip.get("backingScoreId") and family_key(clip) == family_key(assigned):
                        name = clip["label"]
                    else:
                        name = assigned["label"]
                current += f" · {BACKING_MIXES[mode]} · {name or 'No carrier score for this assignment'}"
        update_label(self.status, "    ".join(v for v in [current, self.info, route] if v))
        item = self.playlist.current
        recording = (self.songs.get(item["song"]) or self.versions.extra.get(item["song"], {})) if item else song
        update_label(self.now, recording.get("title", item.get("label", "") if item else ""))
        # Keep song and route diagnostics in setup. Actionable errors stay visible on stage.
        notice = self.info or (route if "disconnected" in route or "Choose an output" in route else "")
        update_label(self.notice, notice)
        self.notice.set_visible(bool(notice))
        if self.stage.get_visible():
            for pane in self.stage.panes:
                pane.queue_draw()
        if hasattr(self, "mic_mix") and hasattr(self.mic_mix, "previews"):
            for pane in self.mic_mix.previews:
                pane.queue_draw()
        if hasattr(self, "compose_view"):
            self.compose_view.sync_playhead()
        return True

    def close(self, *_):
        if self.closed:
            return
        self.closed = True
        self.midi_map.close()
        self.test.close()
        self.jobs.close()
        for i in range(4):
            self.stop_worker(i)
        self.flush()
        self.pool.shutdown(wait=True, cancel_futures=True)
        # Programmatic shutdown can leave the operator window mapped. Destroy
        # its UI while native labels and transport reads are still valid.
        if not self.window.in_destruction():
            self.window.destroy()
        self.audio.close()
        self.stage.destroy()
        for window in (*self.mic_setups, self.all_mics, getattr(self, "_aux_window", None)):
            if window is not None:
                window.destroy()
        if Gtk.main_level():
            Gtk.main_quit()


if __name__ == "__main__":
    app = Desk()
    Gtk.main()
