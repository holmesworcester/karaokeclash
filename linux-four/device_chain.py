"""Ableton-style horizontal scrollable, drag-reorderable audio device chains."""
import math
from pathlib import Path
from gi.repository import Gdk, GLib, GObject, Gtk, Pango

from audio import VOICES
from audience import MIC_NAMES
from chant_library import BAR_MULTIPLES, SPEED_MULTIPLES, format_bars
from chord_controls import SOUNDS as CHORD_SOUNDS
from dial import Dial
from dj_controls import DJ_CONTROLS
from drum_controls import DRUM_GROUPS, DRUM_KITS, DRUM_KNOBS, DRUM_MOODS, DRUM_MOOD_BY_SLUG
from mic_mix import COMPRESSOR_FIELDS
from performance_controls import MIC_EFFECTS, REAL_VOCODER as REAL_VOCODER_DIALS, REVERB_PRESETS, TALK_BOX as TALK_BOX_DIALS, octaves, reverb_preset
from song_voice_presets import LIVE_VOICES, SOUNDS as SONG_VOICE_SOUNDS
from stem_wavetable import (
    CURATED_PRESETS,
    DIRECT_PRESETS,
    SEAMS_CORRIDORS,
    SYNTH_MODES,
    TIMBRE_TARGETS,
    TIMBRE_TARGET_BY_IDX,
    all_direct_presets,
    nearest_world,
)
from xy_pad import SynthLabWindow, XYTransformPad, mode_status_label
from tal_controls import TITLES as TAL_TITLES, installed_instruments
from note_controls import SETTINGS as NOTE_SETTINGS
from plugin_controls import PLUGIN_VOICE, installed, is_windows
from stage_panel import CrowdChain, MainScreen
from tal_pad import TalPad
from vocoder_controls import VOCODER_PRESETS

CHAIN_TARGET = Gtk.TargetEntry.new(
    "application/x-karaoke-chain-device", Gtk.TargetFlags.SAME_APP, 7
)

VOCODER_HOLD = -1
TUNELET = -2
TAL_VOCODER = -3
TALK_BOX = -8
REAL_VOCODER = -9
CHORD_TUNE = -4
PITCH_SHIFT = -5
RUBBER_CHORD = -6

CHORD_ENGINE_CHOICES = (
    (RUBBER_CHORD, "Rubber Band"),
    (CHORD_TUNE, "Chorale"),
    (TUNELET, "Tunelet"),
)

DEFAULT_BACKING_CHAIN = [
    {"kind": "instruments", "folded": False},
    {"kind": "filter", "folded": False},
    {"kind": "eq3", "folded": False},
    {"kind": "drums", "folded": False},
    {"kind": "ceiling", "folded": False},
]

DEFAULT_MIC_CHAIN = [
    {"kind": "chant", "folded": False},
    {"kind": "gate", "folded": True},
    {"kind": "comp", "folded": True},
    {"kind": "voice", "folded": False},
    {"kind": "reverb", "folded": True},
    {"kind": "limiter", "folded": True},
]

DEVICE_LABELS = {
    "instruments": "Instruments",
    "filter": "Filter",
    "eq3": "EQ Three",
    "drums": "Studio Drums",
    "ceiling": "Ceiling",
    "chant": "Chant",
    "gate": "Gate",
    "comp": "Comp",
    "voice": "Voice",
    "pulse": "Pulse",
    "delay": "Delay",
    "reverb": "Reverb",
    "limiter": "Limiter",
    "drive": "Drive",
    "throat": "Throat",
    "double": "Double",
    "flange": "Flange",
    "pan": "Pan",
}

# Each knob's caption, and where it starts when an operator adds the device.
MIC_EFFECT_KNOBS = {
    "filter": {"filter_low": ("Low cut", octaves(300)), "filter_high": ("High cut", octaves(4000)),
               "filter_resonance": ("Reson.", 0), "filter_presence": ("Presence", 6)},
    "drive": {"drive": ("Drive", 6)},
    "throat": {"throat": ("Length", 4)},
    "double": {"double": ("Level", 45)},
    "flange": {"flange": ("Depth", 50), "flange_time": ("Hold", 0)},
    "pan": {"pan": ("Pan", 30)},
}
MIC_EFFECTS_OFF = {key: rest for key, _, _, _, _, rest, _ in MIC_EFFECTS}

TAL_TRANSPOSES = (
    ("0.0", "−1 oct"),
    ("0.3333333333", "Score"),
    ("0.6666666667", "+1 oct"),
    ("1.0", "+2 oct"),
)

# Ordered TAL parameter layout: Vocoder (2x6 with host Wet/Source/Glide/Width) + Oscillators (2 rows).
TAL_VOCODER_ROW1 = (
    ("host", "wet", "Wet"),
    ("host", "source", "Source"),
    ("tal", b"volume", "Out"),
    ("tal", b"mod volume", "Mod"),
    ("tal", b"carrier volume", "Carrier"),
    ("host", "glide", "Glide"),
)
TAL_VOCODER_ROW2 = (
    ("tal", b"esserintensity", "Ess"),
    ("tal", b"enveloperelease", "Rel"),
    ("tal", b"harmonics", "Harm"),
    ("tal", b"compand", "Compand"),
    ("tal", b"chorus", "Chorus"),
    ("host", "width", "Width"),
)
TAL_OSC_ROW1 = (
    (b"sawvolume", "Saw"),
    (b"pulsevolume", "Pulse"),
    (b"noisevolume", "Noise"),
    (b"suboscvolume", "Sub"),
    (b"suboscoctave", "Sub Oct"),
    (b"_portamento", "Portam"),
)
TAL_OSC_ROW2 = (
    (b"sawtune", "Saw Tune"),
    (b"sawfinetune", "Saw Fine"),
    (b"pulsetune", "Pulse Tune"),
    (b"pulsefinetune", "Pulse Fine"),
    (b"tune", "Tune"),
)
TAL_PILL_PARAMS = {b"polymode", b"oscsync", b"osctranspose", b"panic"}
TAL_PLACED_PARAMS = (
    {name for kind, name, _ in (*TAL_VOCODER_ROW1, *TAL_VOCODER_ROW2) if kind == "tal"}
    | {name for name, _ in (*TAL_OSC_ROW1, *TAL_OSC_ROW2)}
    | TAL_PILL_PARAMS
    | {b"Bypass", b"unknown"}
    | {f"vocoderband{n:02d}".encode() for n in range(11)}
)


class TalEqStrip(Gtk.DrawingArea):
    """Interactive 11-band TAL Vocoder EQ strip: click/sweep-drag bars, double-click flattens."""

    def __init__(self, mic, band_dials):
        super().__init__()
        self.mic = mic
        self.bands = list(band_dials)  # [(band_num, Dial), ...]
        self._dragging = False
        self._hover = -1
        self._handlers = []
        self.set_size_request(114, 58)
        self.set_valign(Gtk.Align.FILL)
        self.set_vexpand(True)
        self.get_accessible().set_name(f"{mic} TAL 11-band EQ")
        self.set_tooltip_text("Drag across bars to shape the 11 vocoder EQ bands. Double-click to flatten.")
        self.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.LEAVE_NOTIFY_MASK
        )
        for _, dial in self.bands:
            self._handlers.append((dial, dial.connect("value-changed", lambda _: self.queue_draw())))
        self.connect("destroy", self._unbind)

    def _unbind(self, *_):
        for dial, hid in self._handlers:
            if dial.handler_is_connected(hid):
                dial.disconnect(hid)
        self._handlers.clear()

    def _bar_at(self, x, y):
        n = len(self.bands)
        if not n:
            return -1, 0.0
        w = max(4, self.get_allocated_width())
        h = max(4, self.get_allocated_height())
        pad = 3.0
        bw = (w - 2 * pad) / n
        idx = max(0, min(n - 1, int((x - pad) / max(1e-6, bw))))
        val = max(0.0, min(1.0, 1.0 - (y - pad) / max(1.0, h - 2 * pad)))
        return idx, round(val, 3)

    def _apply_xy(self, x, y):
        idx, val = self._bar_at(x, y)
        if 0 <= idx < len(self.bands):
            self._hover = idx
            band_no, dial = self.bands[idx]
            dial.set_value(val)
            self.set_tooltip_text(f"Band {band_no + 1}: {round(val * 100)}% · Double-click to flatten")
            self.queue_draw()

    def flatten(self):
        for _, dial in self.bands:
            dial.set_value(dial.default)
        self.queue_draw()

    def do_button_press_event(self, event):
        if event.button != 1:
            return False
        if event.type == Gdk.EventType.DOUBLE_BUTTON_PRESS:
            self._dragging = False
            self.flatten()
            return True
        self._dragging = True
        self._apply_xy(event.x, event.y)
        return True

    def do_button_release_event(self, event):
        if event.button == 1:
            self._dragging = False
            return True
        return False

    def do_motion_notify_event(self, event):
        if self._dragging:
            self._apply_xy(event.x, event.y)
            return True
        idx, _ = self._bar_at(event.x, event.y)
        if idx != self._hover:
            self._hover = idx
            if 0 <= idx < len(self.bands):
                band_no, dial = self.bands[idx]
                self.set_tooltip_text(
                    f"Band {band_no + 1}: {round(dial.get_value() * 100)}% · Drag across bars · Double-click to flatten"
                )
            self.queue_draw()
        return False

    def do_leave_notify_event(self, _event):
        if not self._dragging and self._hover != -1:
            self._hover = -1
            self.queue_draw()
        return False

    def do_draw(self, ctx):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        ctx.set_source_rgb(0x21 / 255, 0x24 / 255, 0x25 / 255)
        ctx.rectangle(0, 0, w, h)
        ctx.fill()
        # Midline reference (50%)
        mid_y = round(h / 2) + 0.5
        ctx.set_line_width(1)
        ctx.set_source_rgba(1, 1, 1, 0.11)
        ctx.move_to(2, mid_y)
        ctx.line_to(w - 2, mid_y)
        ctx.stroke()

        n = len(self.bands)
        if n:
            pad = 3.0
            inner_w = max(2.0, w - 2 * pad)
            inner_h = max(2.0, h - 2 * pad)
            slot = inner_w / n
            bar_w = max(2.0, slot - 2.0)
            for idx, (_, dial) in enumerate(self.bands):
                val = max(0.0, min(1.0, dial.get_value()))
                bh = max(1.5, val * inner_h)
                x = pad + idx * slot + (slot - bar_w) / 2
                y = pad + inner_h - bh
                if idx == self._hover:
                    ctx.set_source_rgb(0xf4 / 255, 0xb4 / 255, 0x6d / 255)
                else:
                    ctx.set_source_rgb(0xb8 / 255, 0xc0 / 255, 0xbe / 255)
                ctx.rectangle(x, y, bar_w, bh)
                ctx.fill()

        ctx.set_source_rgb(0x43 / 255, 0x47 / 255, 0x48 / 255)
        ctx.rectangle(0.5, 0.5, w - 1, h - 1)
        ctx.stroke()
        return False


def mirror_dial(desk, origin, caption, *, unit=None, formatter=None, default=None, mini=False, horizontal=False):
    """Create a compact Ableton dial sharing the canonical widget's Adjustment and MIDI ID."""
    adj = origin.get_adjustment()
    lo, hi = adj.get_lower(), adj.get_upper()
    step = adj.get_step_increment() or 1
    d_unit = getattr(origin, "unit", "") if unit is None else unit
    d_fmt = getattr(origin, "formatter", None) if formatter is None else formatter
    d_def = getattr(origin, "default", origin.get_value()) if default is None else default
    dial = Dial(
        origin.get_accessible().get_name() or caption,
        lo, hi, origin.get_value(), d_def, d_unit,
        step=step, formatter=d_fmt, mini=mini,
    )
    dial.set_adjustment(adj)
    dial.midi_origin = origin
    key = origin.get_name()
    if key:
        dial.set_name(key)
        desk.midi_map.register(dial)
    if hasattr(origin, "mixed"):
        origin.bind_property("mixed", dial, "mixed", GObject.BindingFlags.SYNC_CREATE)
    if getattr(origin, "linked_write", None) is not None:
        dial.linked_write = origin.linked_write

    if horizontal:
        cell = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2, valign=Gtk.Align.CENTER)
        lbl = Gtk.Label(label=caption, xalign=0.0)
        lbl.get_style_context().add_class("knob-cap-mini" if mini else "knob-cap")
        cell.pack_start(lbl, True, True, 0)
        cell.pack_end(dial, False, False, 0)
    else:
        cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0, valign=Gtk.Align.CENTER)
        lbl = Gtk.Label(label=caption)
        lbl.get_style_context().add_class("knob-cap-mini" if mini else "knob-cap")
        cell.pack_start(lbl, False, False, 0)
        cell.pack_start(dial, False, False, 0)
    return cell, dial


def _active_voice_spec(desk, lane):
    """Return (kind_key, label) for the mutually exclusive voice plugin on a mic lane."""
    s = desk.strips[lane]
    v = s["voice"]
    if getattr(desk, "force_midi", False) and desk.plugin_panels[lane].score:
        v = PLUGIN_VOICE
    if v == 0:
        mode = s.get("vocal_mode", "off")
        if mode == "autoharmony":
            return "autoharmony", "Autotune"
        if mode == "autotune":
            return "autotune", "Autotune"
        return "dry", "Dry"
    if v in (1, VOCODER_HOLD):
        return "clear", "Classic Vocoder"
    if v == TAL_VOCODER:
        return "tal", "TAL Vocoder"
    if v == TALK_BOX:
        return "talkbox", "Talk Box"
    if v == REAL_VOCODER:
        return "real_vocoder", "Vocoder (Real Instrument)"
    if v == PLUGIN_VOICE:
        name = desk.plugin_panels[lane].name or s["plugin"]
        return f"plugin:{name}", name or "Plug-in"
    if v in (RUBBER_CHORD, CHORD_TUNE, TUNELET):
        return "chord", "Chord Tune"
    if v == PITCH_SHIFT:
        return "pitch", "Pitch Shift"
    if v in LIVE_VOICES:
        return f"song:{v}", SONG_VOICE_SOUNDS[LIVE_VOICES[v]].label
    if 3 <= v < len(VOICES):
        return "changer", "Voice Changer"
    if v == 2 and len(VOICES) > 2:
        return "char:2", VOICES[2]
    return "dry", "Dry"


def _select_voice_plugin(desk, lane, choice_key, *, last_character=3):
    """Apply a mutually exclusive voice plugin choice to the live desk strip."""
    if choice_key == "autoharmony":
        desk.voice(lane, 0)
        desk.vocal_modes[lane].set_active_id("autoharmony")
    elif choice_key == "autotune":
        desk.voice(lane, 0)
        desk.vocal_modes[lane].set_active_id("autotune")
    elif choice_key == "dry":
        desk.voice(lane, 0)
        desk.vocal_modes[lane].set_active_id("off")
    elif choice_key == "clear":
        desk.voice(lane, 1)
        if desk.strips[lane]["voice"] == 1:
            desk.vocal_modes[lane].set_active_id("off")
    elif choice_key == "tal":
        desk.voice(lane, TAL_VOCODER)
        if desk.strips[lane]["voice"] == TAL_VOCODER:
            desk.vocal_modes[lane].set_active_id("off")
    elif choice_key == "talkbox":
        desk.voice(lane, TALK_BOX)
        if desk.strips[lane]["voice"] == TALK_BOX:
            desk.vocal_modes[lane].set_active_id("off")
    elif choice_key == "real_vocoder":
        desk.voice(lane, REAL_VOCODER)
        if desk.strips[lane]["voice"] == REAL_VOCODER:
            desk.vocal_modes[lane].set_active_id("off")
    elif choice_key == "chord":
        cur = desk.strips[lane]["voice"]
        target = cur if cur in (RUBBER_CHORD, CHORD_TUNE, TUNELET) else RUBBER_CHORD
        desk.voice(lane, target)
        if desk.strips[lane]["voice"] == target:
            desk.vocal_modes[lane].set_active_id("off")
    elif choice_key == "pitch":
        desk.voice(lane, PITCH_SHIFT)
        if desk.strips[lane]["voice"] == PITCH_SHIFT:
            desk.vocal_modes[lane].set_active_id("off")
    elif choice_key == "changer":
        cur = desk.strips[lane]["voice"]
        target = cur if 3 <= cur < len(VOICES) else last_character
        if not (3 <= target < len(VOICES)):
            target = 3
        desk.voice(lane, target)
        if desk.strips[lane]["voice"] == target:
            desk.vocal_modes[lane].set_active_id("off")
    elif choice_key.startswith("plugin:"):
        desk.strips[lane]["plugin"] = choice_key.split(":", 1)[1]
        desk.plugin_panels[lane].cue = ""
        desk.voice(lane, PLUGIN_VOICE)
        if desk.strips[lane]["voice"] == PLUGIN_VOICE:
            desk.vocal_modes[lane].set_active_id("off")
            desk.plugin_panels[lane].poll()
    elif choice_key.startswith("song:"):
        target = int(choice_key.split(":", 1)[1])
        desk.voice(lane, target)
        if desk.strips[lane]["voice"] == target:
            desk.vocal_modes[lane].set_active_id("off")
    elif choice_key.startswith("char:"):
        target = int(choice_key.split(":", 1)[1])
        desk.voice(lane, target)
        if desk.strips[lane]["voice"] == target:
            desk.vocal_modes[lane].set_active_id("off")


_PLUGIN_MENU_TIPS = {
    "autotune": "Correct pitch to the song's melody and add optional written harmonies",
    "clear": "Shape the singer's voice with the built-in synth vocoder",
    "tal": "Vintage 11-band TAL-Vocoder-2 driven by the song's chords",
    "talkbox": "Filter a live synth carrier through the singer's mouth formants",
    "real_vocoder": "Vocode the singer using the song's actual backing instrument stems",
    "chord": "Harmonize the singer directly onto the song's chord notes",
    "pitch": "Shift the singer's pitch up or down in semitones",
    "changer": "Transform the live voice into a GPU character voice",
    "dry": "Pass the microphone through without a voice effect",
}


def _plugin_menu_groups(desk):
    primary = [
        ("autotune", "Autotune", "Tunelet / Rubber Band"),
        ("clear", "Classic Vocoder", "ClearVoice"),
        ("real_vocoder", "Vocoder (Real Instrument)", "Backing Stems"),
        ("tal", "TAL Vocoder", "VST3"),
        ("talkbox", "Talk Box", "Native"),
        ("chord", "Chord Tune", "Rubber Band / Chorale / Tunelet"),
        ("pitch", "Pitch Shift", "Rubber Band"),
    ]
    if len(VOICES) > 3:
        primary.append(("changer", "Voice Changer", "GPU"))
    curated = [
        (f"song:{vid}", SONG_VOICE_SOUNDS[key].label, SONG_VOICE_SOUNDS[key].engine)
        for vid, key in LIVE_VOICES.items()
    ]
    if len(VOICES) > 2:
        curated.append(("char:2", VOICES[2], "Native"))
    others = [("dry", "Dry", "")]
    plugins = [(f"plugin:{name}", name, "Windows VST3" if is_windows(path) else "VST3")
               for name, path in installed().items()]
    return primary, plugins, curated, others


def _popover_menu(anchor, sections, active_key, on_choose, *, tips=None):
    pop = Gtk.Popover.new(anchor)
    pop.get_style_context().add_class("chain-pop")
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.set_propagate_natural_height(True)
    scroll.set_max_content_height(360)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, margin=3)
    scroll.add(box)
    pop.add(scroll)

    tip_map = tips or {}
    for s_idx, items in enumerate(sections):
        if s_idx > 0 and items:
            box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
        for item in items:
            key, label, sub = item[:3]
            tip = (
                item[3]
                if len(item) > 3
                else tip_map.get(key)
                or _PLUGIN_MENU_TIPS.get(key)
                or (f"Use the curated {label} vocal sound" if key.startswith("song:") else "")
                or (f"Process this mic through the {label} {sub} plug-in" if key.startswith("plugin:") else "")
                or (f"{label} ({sub})" if sub else f"Select {label}")
            )
            btn = Gtk.Button()
            btn.set_tooltip_text(tip)
            btn.get_style_context().add_class("chain-menu-item")
            if key == active_key:
                btn.get_style_context().add_class("current")
            row = Gtk.Box(spacing=10)
            row.pack_start(Gtk.Label(label=label, xalign=0), True, True, 0)
            if sub:
                sl = Gtk.Label(label=sub, xalign=1)
                sl.get_style_context().add_class("menu-sub")
                row.pack_end(sl, False, False, 0)
            btn.add(row)
            def choose(_, k=key):
                pop.popdown()
                on_choose(k)
            btn.connect("clicked", choose)
            box.pack_start(btn, False, False, 0)

    scroll.show_all()
    pop.connect("closed", lambda p: GLib.idle_add(lambda: (p.destroy(), False)[1]))
    pop.popup()
    return pop


def _scroll_row_into_view(scroll, container, widget):
    if not widget.get_visible() or not widget.get_mapped():
        return False
    coords = widget.translate_coordinates(container, 0, 0)
    if coords is None:
        return False
    _, y = coords
    h = widget.get_allocated_height()
    adj = scroll.get_vadjustment()
    page = adj.get_page_size()
    val = adj.get_value()
    if page <= 0:
        return False
    if y < val:
        adj.set_value(max(adj.get_lower(), y - 4))
    elif y + h > val + page:
        adj.set_value(min(max(adj.get_lower(), adj.get_upper() - page), y + h - page + 4))
    return False


def _format_db_off(off_val):
    return lambda v: "Off" if round(v) <= off_val else f"{v:.0f} dB"


def _format_pan(v):
    if not round(v):
        return "C"
    return f"{abs(v):.0f}{'L' if v < 0 else 'R'}"


def _format_harmony_db(v):
    if v <= -60:
        return "Mute"
    return f"{v:+.0f} dB" if round(v) else "0 dB"


class ChannelChain(Gtk.ScrolledWindow):
    """One channel's horizontal scrollable, drag-reorderable Ableton device chain."""

    def __init__(self, desk, channel_key, lane=None):
        super().__init__()
        self.desk = desk
        self.channel_key = channel_key
        self.lane = lane  # None for Backing, 0..3 for mics
        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.set_min_content_height(102)
        self.get_style_context().add_class("chain-scroll")

        self.strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
        self.strip.get_style_context().add_class("chain-strip")
        self.add(self.strip)

        # Saved non-bypassed values so power-dot bypass can toggle back cleanly.
        self._saved_values = {}
        self._last_voice = None
        self._last_character = 3
        self.auto_level = None
        self._gpu_spinner = None
        self._gpu_err = None
        self._gpu_state = None
        self._chant_ui = None
        self._syncing_chant = False
        self.devices = self._load_chain_state()
        self.dials = {}
        self.tal_eq = None
        self._drag_index = None
        self._corner_pad = 0
        self._corner_spacer = None
        self.rebuild()

    def reserve_corner_width(self, width):
        """Keep trailing + button clear of the overlaid top-right corner tools."""
        pad = max(0, int(width) + 8)
        if pad == self._corner_pad:
            return
        self._corner_pad = pad
        if self._corner_spacer is not None:
            self._corner_spacer.set_size_request(pad, 1)

    def _load_chain_state(self):
        saved = self.desk.session.setdefault("chains", {})
        default = DEFAULT_BACKING_CHAIN if self.lane is None else DEFAULT_MIC_CHAIN
        raw = saved.get(self.channel_key)
        if isinstance(raw, list) and raw:
            valid = [
                {"kind": d["kind"], "folded": bool(d.get("folded", False))}
                for d in raw
                if isinstance(d, dict) and d.get("kind") in DEVICE_LABELS
            ]
            if valid:
                if self.lane is None and not self.desk.session.get("instruments_chain_seeded"):
                    self.desk.session["instruments_chain_seeded"] = True
                    if not any(d["kind"] == "instruments" for d in valid):
                        valid.insert(0, {"kind": "instruments", "folded": False})
                if self.lane is None and not self.desk.session.get("drums_chain_seeded"):
                    self.desk.session["drums_chain_seeded"] = True
                    if not any(d["kind"] == "drums" for d in valid):
                        ins = next((i for i, d in enumerate(valid) if d["kind"] == "ceiling"), len(valid))
                        valid.insert(ins, {"kind": "drums", "folded": False})
                if self.lane is not None and not any(d["kind"] == "voice" for d in valid):
                    valid.append({"kind": "voice", "folded": False})
                if self.lane is not None and not any(d["kind"] == "chant" for d in valid):
                    valid.insert(0, {"kind": "chant", "folded": False})
                return valid
        return [dict(item) for item in default]

    def _save_chain_state(self):
        self.desk.session.setdefault("chains", {})[self.channel_key] = [
            {"kind": d["kind"], "folded": bool(d.get("folded", False))} for d in self.devices
        ]
        self.desk.save()

    def _device_enabled(self, kind):
        d = self.desk
        if self.lane is None:
            if kind == "instruments":
                return bool(getattr(d, "instruments", None) and not d.instruments.bypass)
            if kind == "filter":
                return self._saved_values.get("filter_on", True)
            if kind == "eq3":
                return self._saved_values.get("eq3_on", True)
            if kind == "drums":
                return bool(getattr(d, "drums", None) and d.drums.enabled)
            if kind == "ceiling":
                return self._saved_values.get("ceiling_on", True)
            return True
        i = self.lane
        if kind == "chant":
            return d.chant_choice.is_enabled(i) if hasattr(d, "chant_choice") else False
        if kind == "gate":
            return d.dynamics_controls[i]["gate_db"].get_value() > -79.5
        if kind == "comp":
            return d.compressor_controls[i]["enabled"].get_active()
        if kind == "voice":
            return _active_voice_spec(d, i)[0] != "dry"
        if kind == "reverb":
            return d.lane_controls[i]["reverb"].get_value() > 0.5
        if kind == "limiter":
            return d.dynamics_controls[i]["limiter_db"].get_value() < -0.5
        if kind == "pulse":
            return d.lane_controls[i]["pulse_enabled"].get_active()
        if kind == "delay":
            return d.lane_controls[i]["delay_enabled"].get_active()
        if kind in MIC_EFFECT_KNOBS:
            return any(d.mic_effects[i].dials[key].get_value() != MIC_EFFECTS_OFF[key] for key in MIC_EFFECT_KNOBS[kind])
        return True

    def _set_device_enabled(self, kind, on):
        d = self.desk
        defs = d.mic_defaults()
        if self.lane is None:
            if kind == "instruments":
                if hasattr(d, "instruments"):
                    d.instruments.set_bypass(not on)
            elif kind == "filter":
                w = d.dj.controls["dj.filter"]
                self._saved_values["filter_on"] = on
                if on:
                    w.set_value(self._saved_values.get("filter", 0))
                else:
                    self._saved_values["filter"] = w.get_value()
                    w.set_value(0)
            elif kind == "eq3":
                keys = ("dj.eq.low", "dj.eq.mid", "dj.eq.high")
                self._saved_values["eq3_on"] = on
                if on:
                    prev = self._saved_values.get("eq3", (100, 100, 100))
                    for k, val in zip(keys, prev):
                        d.dj.controls[k].set_value(val)
                else:
                    self._saved_values["eq3"] = tuple(d.dj.controls[k].get_value() for k in keys)
                    for k in keys:
                        d.dj.controls[k].set_value(100)
            elif kind == "drums":
                if hasattr(d, "drums"):
                    d.drums.set_enabled(on)
            elif kind == "ceiling":
                self._saved_values["ceiling_on"] = on
                if on:
                    d.ceiling.set_value(self._saved_values.get("ceiling", defs["ceiling_db"]))
                else:
                    self._saved_values["ceiling"] = d.ceiling.get_value()
                    d.ceiling.set_value(-1)
            return

        i = self.lane
        if kind == "chant":
            if hasattr(d, "chant_choice"):
                d.chant_choice.set_enabled(i, on)
            return
        if kind == "gate":
            w = d.dynamics_controls[i]["gate_db"]
            if on:
                w.set_value(self._saved_values.get("gate_db", defs["gate_db"][i]))
            else:
                if w.get_value() > -79.5:
                    self._saved_values["gate_db"] = w.get_value()
                w.set_value(-80)
        elif kind == "comp":
            d.compressor_controls[i]["enabled"].set_active(on)
        elif kind == "voice":
            cur_key, _ = _active_voice_spec(d, i)
            if on:
                target = self._last_voice or "autoharmony"
                if target == "dry":
                    target = "autoharmony"
                _select_voice_plugin(d, i, target, last_character=self._last_character)
            else:
                if cur_key != "dry":
                    self._last_voice = cur_key
                _select_voice_plugin(d, i, "dry", last_character=self._last_character)
        elif kind == "reverb":
            w = d.lane_controls[i]["reverb"]
            if on:
                w.set_value(self._saved_values.get("reverb", 18))
            else:
                if w.get_value() > 0.5:
                    self._saved_values["reverb"] = w.get_value()
                w.set_value(0)
        elif kind == "limiter":
            w = d.dynamics_controls[i]["limiter_db"]
            if on:
                w.set_value(self._saved_values.get("limiter_db", defs["limiter_db"]))
            else:
                if w.get_value() < -0.5:
                    self._saved_values["limiter_db"] = w.get_value()
                w.set_value(0)
        elif kind == "pulse":
            d.lane_controls[i]["pulse_enabled"].set_active(on)
        elif kind == "delay":
            d.lane_controls[i]["delay_enabled"].set_active(on)
        elif kind in MIC_EFFECT_KNOBS and on != self._device_enabled(kind):
            dials = {key: d.mic_effects[i].dials[key] for key in MIC_EFFECT_KNOBS[kind]}
            values = self._saved_values.get(kind) or {key: start for key, (_, start) in MIC_EFFECT_KNOBS[kind].items()}
            if not on:
                self._saved_values[kind] = {key: dial.get_value() for key, dial in dials.items()}
                values = MIC_EFFECTS_OFF
            for key, dial in dials.items():
                dial.set_value(values[key])

    def _toggle_fold(self, index):
        if not (0 <= index < len(self.devices)):
            return
        self.devices[index]["folded"] = not self.devices[index]["folded"]
        self._save_chain_state()
        self.rebuild()

    def _reorder(self, src_idx, dst_idx, after=False):
        if src_idx == dst_idx or not (0 <= src_idx < len(self.devices)) or not (0 <= dst_idx < len(self.devices)):
            return
        item = self.devices.pop(src_idx)
        target = dst_idx - (1 if src_idx < dst_idx else 0) + (1 if after else 0)
        target = max(0, min(len(self.devices), target))
        self.devices.insert(target, item)
        self._save_chain_state()
        self.rebuild()

    def _remove_device(self, index):
        if not (0 <= index < len(self.devices)) or self.devices[index]["kind"] in ("voice", "chant"):
            return
        kind = self.devices[index]["kind"]
        self._set_device_enabled(kind, False)
        self.devices.pop(index)
        self._save_chain_state()
        self.rebuild()

    def _add_device(self, kind):
        if any(d["kind"] == kind for d in self.devices):
            for dev in self.devices:
                if dev["kind"] == kind:
                    dev["folded"] = False
            self._set_device_enabled(kind, True)
        else:
            self.devices.append({"kind": kind, "folded": False})
            self._set_device_enabled(kind, True)
        self._save_chain_state()
        self.rebuild()

    def _wire_drag_and_fold(self, handle, frame, index, *, removable=True):
        handle.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)

        def on_press(_, event):
            if event.button == 1 and event.type == Gdk.EventType.DOUBLE_BUTTON_PRESS:
                self._toggle_fold(index)
                return True
            if event.button == 3 and removable and 0 <= index < len(self.devices):
                _popover_menu(
                    handle,
                    [[("fold", "Expand" if self.devices[index]["folded"] else "Fold", "",
                       "Expand this device to show its controls" if self.devices[index]["folded"]
                       else "Fold this device into a compact strip"),
                      ("remove", "Remove device", "", "Remove this device from the channel chain")]],
                    None,
                    lambda act: self._toggle_fold(index) if act == "fold" else self._remove_device(index),
                )
                return True
            return False

        handle.connect("button-press-event", on_press)

        handle.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, [CHAIN_TARGET], Gdk.DragAction.MOVE)
        def on_drag_begin(w, _ctx):
            self._drag_index = index
            frame.get_style_context().add_class("dragging")
        def on_drag_end(w, _ctx):
            self._drag_index = None
            frame.get_style_context().remove_class("dragging")
        def on_drag_data_get(w, _ctx, sel, _info, _time):
            sel.set(sel.get_target(), 8, f"{self.channel_key}:{index}".encode())

        handle.connect("drag-begin", on_drag_begin)
        handle.connect("drag-end", on_drag_end)
        handle.connect("drag-data-get", on_drag_data_get)

        frame.drag_dest_set(Gtk.DestDefaults.ALL, [CHAIN_TARGET], Gdk.DragAction.MOVE)
        def on_motion(w, ctx, x, y, time_):
            if self._drag_index is None or self._drag_index == index:
                Gdk.drag_status(ctx, 0, time_)
                return False
            after = x > w.get_allocated_width() / 2
            sc = w.get_style_context()
            sc.remove_class("drop-before")
            sc.remove_class("drop-after")
            sc.add_class("drop-after" if after else "drop-before")
            Gdk.drag_status(ctx, Gdk.DragAction.MOVE, time_)
            return True
        def on_leave(w, _ctx, _time):
            sc = w.get_style_context()
            sc.remove_class("drop-before")
            sc.remove_class("drop-after")
        def on_drop(w, _ctx, x, _y, sel, _info, _time):
            sc = w.get_style_context()
            sc.remove_class("drop-before")
            sc.remove_class("drop-after")
            raw = sel.get_data().decode(errors="ignore")
            if ":" not in raw:
                return
            ch, idx_s = raw.rsplit(":", 1)
            if ch != self.channel_key:
                return
            try:
                src_idx = int(idx_s)
            except ValueError:
                return
            after = x > w.get_allocated_width() / 2
            self._reorder(src_idx, index, after=after)

        frame.connect("drag-motion", on_motion)
        frame.connect("drag-leave", on_leave)
        frame.connect("drag-data-received", on_drop)

    def _power_dot(self, kind, enabled):
        dot = Gtk.ToggleButton()
        dot.set_active(enabled)
        dot.set_can_focus(False)
        dot.set_valign(Gtk.Align.CENTER)
        dot.set_halign(Gtk.Align.CENTER)
        dot.set_size_request(10, 10)
        dot.get_style_context().add_class("pwr-dot")
        prefix = "backing" if self.lane is None else f"mic.{self.lane + 1}"
        dot.set_name(f"chain.{prefix}.{kind}.enabled")
        label = DEVICE_LABELS.get(kind, kind)
        dot.get_accessible().set_name(f"{label} power")
        dot.set_tooltip_text(f"Enable or bypass {label}")
        def toggled(btn):
            if self._syncing_chant and kind == "chant":
                return
            self._set_device_enabled(kind, btn.get_active())
            if kind == "chant":
                self.sync_chant_state()
            else:
                GLib.idle_add(self._safe_rebuild)
        dot.connect("toggled", toggled)
        return dot

    def _safe_rebuild(self):
        if not self.desk.closed:
            self.rebuild()
        return False

    def _make_knob(self, origin, caption, **kw):
        cell, dial = mirror_dial(self.desk, origin, caption, **kw)
        key = origin.get_name()
        if key:
            self.dials[key] = dial
        return cell, dial

    def _build_device_body(self, kind):
        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, valign=Gtk.Align.FILL)
        body.set_vexpand(True)
        body.get_style_context().add_class("dev-body")
        d = self.desk
        defs = d.mic_defaults()

        def add_knob(origin, caption, **kw):
            cell, dial = self._make_knob(origin, caption, **kw)
            body.pack_start(cell, False, False, 0)
            return dial

        if self.lane is None:
            if kind == "instruments" and hasattr(d, "instruments"):
                self._populate_instruments_body(body)
            elif kind == "filter":
                add_knob(d.dj.controls["dj.filter"], "Cutoff")
            elif kind == "eq3":
                for key, label, *_ in DJ_CONTROLS[1:]:
                    add_knob(d.dj.controls[key], label)
            elif kind == "drums" and hasattr(d, "drums"):
                self._populate_drums_body(body, add_knob)
            elif kind == "ceiling":
                add_knob(d.ceiling, "Ceiling", default=defs["ceiling_db"])
            return body

        i = self.lane
        lc = d.lane_controls[i]
        if kind == "chant":
            self._populate_chant_body(body)
        elif kind == "gate":
            add_knob(
                d.dynamics_controls[i]["gate_db"], "Threshold",
                formatter=_format_db_off(-80), default=defs["gate_db"][i],
            )
        elif kind == "comp":
            comp = d.compressor_controls[i]
            labels = ("Threshold", "Ratio", "Attack", "Release", "Makeup", "Floor")
            for (field, _), lbl in zip(COMPRESSOR_FIELDS, labels):
                add_knob(comp[field], lbl, default=defs["compressor"][field])
            cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
            cell.set_tooltip_text("How far this mic's Auto-level switch (A under the fader) is turning the singer up or down "
                                  "in real time. It tracks mic switches and singing stance while the mic has words, holds still "
                                  "between lines, and works whenever Comp and A are on.")
            self.auto_level = Gtk.Label()
            self.auto_level.set_name(f"mic.{i + 1}.auto_level_db")
            self.auto_level.set_size_request(50, 40)  # As tall as a dial with its value, to line up.
            for label in (Gtk.Label(label="Auto level"), self.auto_level):
                label.get_style_context().add_class("knob-cap")
                cell.pack_start(label, False, False, 0)
            body.pack_start(cell, False, False, 0)
            self.sync_level()
        elif kind == "reverb":
            self._add_reverb_preset(body)
            add_knob(lc["reverb"], "Dry/Wet")
            add_knob(d.mic_effects[i].dials["reverb_time"], "Time")
            add_knob(d.mic_effects[i].dials["reverb_low_cut"], "Low cut")
        elif kind == "limiter":
            add_knob(
                d.dynamics_controls[i]["limiter_db"], "Ceiling",
                formatter=_format_db_off(0), default=defs["limiter_db"],
            )
        elif kind == "pulse":
            for lbl, dial in lc["pulse_dials"]:
                add_knob(dial, lbl)
        elif kind == "delay":
            for lbl, dial in lc["delay_dials"]:
                add_knob(dial, lbl)
            for key, lbl in (("delay_low_cut", "Low cut"), ("delay_tone", "Tone"), ("delay_pan", "Pan")):
                add_knob(d.mic_effects[i].dials[key], lbl)
        elif kind in MIC_EFFECT_KNOBS:
            for key, (lbl, _) in MIC_EFFECT_KNOBS[kind].items():
                add_knob(d.mic_effects[i].dials[key], lbl)
        elif kind == "voice":
            self._populate_voice_body(body, add_knob)
        return body

    def _populate_instruments_body(self, body):
        inst = self.desk.instruments
        grid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, valign=Gtk.Align.CENTER)
        body.pack_start(grid, False, False, 0)
        syncing = [False]
        buttons = []   # [(stem_dict, ToggleButton)]
        pad_cards = [] # [(group_id, XYTransformPad, Gtk.Scale, Gtk.Label)]
        rendered_groups_sig = [None]

        def populate():
            for child in grid.get_children():
                child.destroy()
            buttons.clear()
            pad_cards.clear()
            stems = inst.stems
            if not stems:
                empty = Gtk.Label(label="Full mix", xalign=0.5)
                empty.set_name("backing.instruments.empty")
                empty.get_style_context().add_class("knob-cap")
                empty.set_tooltip_text("This song has a single combined backing track")
                grid.pack_start(empty, False, False, 4)
                rendered_groups_sig[0] = ()
                grid.show_all()
                return

            # Left column: per-stem mute pills + optional Combine/Separate toggle
            left_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER)
            per_row = 3 if len(stems) > 3 else len(stems)
            for start in range(0, len(stems), per_row):
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4, valign=Gtk.Align.CENTER)
                for st in stems[start:start + per_row]:
                    sid = st["id"]
                    label = st["label"]
                    btn = Gtk.ToggleButton(label=label)
                    btn.set_can_focus(False)
                    btn.set_name(f"backing.instrument.{sid}")
                    btn.get_accessible().set_name(f"Backing Instrument {label}")
                    btn.get_style_context().add_class("inst-pill")
                    audible = not inst.is_muted(st)
                    btn.set_active(audible)
                    btn.set_tooltip_text(
                        f"{label} playing — click to mute" if audible else f"{label} muted — click to unmute"
                    )

                    def on_toggled(b, stem=st):
                        if syncing[0]:
                            return
                        inst.set_muted(stem, not b.get_active())

                    btn.connect("toggled", on_toggled)
                    row.pack_start(btn, False, False, 0)
                    buttons.append((st, btn))
                left_col.pack_start(row, False, False, 0)

            non_drum_count = sum(
                1 for st in stems
                if not st.get("isDrums") and not str(st.get("id") or "").startswith("duo-")
            )
            action_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4, valign=Gtk.Align.CENTER)
            if non_drum_count >= 2 and not inst.oke_groups:
                comb_btn = Gtk.ToggleButton(label="Combine XY" if not inst.combine_all else "Combined XY")
                comb_btn.set_can_focus(False)
                comb_btn.set_name("backing.instruments.combine")
                comb_btn.get_style_context().add_class("inst-pill")
                comb_btn.set_active(bool(inst.combine_all))
                comb_btn.set_tooltip_text("Toggle between one shared XY pad for all instruments or one per stem")

                def on_comb(b):
                    if syncing[0]:
                        return
                    inst.set_combine_all(b.get_active())

                comb_btn.connect("toggled", on_comb)
                action_row.pack_start(comb_btn, True, True, 0)

            groups = [g for g in inst.active_groups() if g.get("has_obp") or g.get("has_midi")]
            if groups:
                pop_btn = Gtk.Button(label="Synth Lab ⤢")
                pop_btn.set_can_focus(False)
                pop_btn.set_name("backing.instruments.popout")
                pop_btn.get_style_context().add_class("inst-pill")
                pop_btn.set_tooltip_text(
                    "Pop out full-screen Synth Lab with big XY pads, clean presets, Link, and Scene A↔B morphing"
                )

                def on_pop(_b):
                    lab = getattr(self.desk, "_synth_lab_window", None)
                    if lab is None or not lab.get_visible():
                        if lab is None:
                            lab = SynthLabWindow(self.desk)
                            self.desk._synth_lab_window = lab
                        lab.show_all()
                        lab._sync_visibility()
                    lab.present()

                pop_btn.connect("clicked", on_pop)
                action_row.pack_start(pop_btn, True, True, 0)

            if action_row.get_children():
                left_col.pack_start(action_row, False, False, 0)

            grid.pack_start(left_col, False, False, 0)

            def _open_stem_menu(btn, target_gids, has_midi):
                st_cur = inst.get_group_state(target_gids[0])
                cur_mode = st_cur.get("mode", "tone")
                direct_items = [
                    (f"direct:{p['id']}", p["label"], "Saved" if p.get("user") else "24-Param", p["desc"])
                    for p in all_direct_presets()
                ]
                seams_items = [
                    (f"seams:{c['idx']}", f"Seam: {c['label']}", " · ".join(c["stations"][:2]), c["cue"])
                    for c in SEAMS_CORRIDORS
                ]
                mode_items = [
                    (f"mode:{m['id']}", m["label"], "Active" if m["id"] == cur_mode else "", m["desc"])
                    for m in SYNTH_MODES
                    if m["id"] != "midi" or has_midi
                ]
                timbre_items = [
                    (f"timbre:{t['idx']}", f"→ {t['label']}", t["group"], f"Morph spectral timbre toward {t['label']}")
                    for t in TIMBRE_TARGETS
                ]

                def _choose(key):
                    kind_k, val_k = key.split(":", 1)
                    if kind_k == "direct":
                        for g_id in target_gids:
                            inst.apply_direct_preset(g_id, val_k)
                    elif kind_k == "seams":
                        for g_id in target_gids:
                            inst.set_group_corridor(g_id, int(val_k))
                    elif kind_k == "mode":
                        for g_id in target_gids:
                            inst.set_group_mode(g_id, val_k)
                    elif kind_k == "preset":
                        for g_id in target_gids:
                            inst.apply_group_preset(g_id, val_k)
                    elif kind_k == "timbre":
                        for g_id in target_gids:
                            inst.set_group_timbre(g_id, int(val_k))

                _popover_menu(btn, [seams_items, direct_items, mode_items, timbre_items], f"mode:{cur_mode}", _choose)

            # Right side: One mode-aware 2D XY Pad card per stem with .kfm or MIDI (excludes Backing vocals!)
            rendered_groups_sig[0] = tuple(
                (g["id"], g["label"], g["stem_indices"], g["has_obp"], g.get("has_midi")) for g in groups
            )
            if groups:
                pads_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, valign=Gtk.Align.CENTER)
                for grp in groups:
                    gid = grp["id"]
                    st_xy = inst.get_group_state(gid)
                    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
                    card.set_name(f"backing.xy.card.{gid}")

                    hdr_btn = Gtk.Button(label=f"{mode_status_label(grp['label'], st_xy)} ▾")
                    hdr_btn.set_can_focus(False)
                    hdr_btn.set_name(f"backing.xy.menu.{gid}")
                    hdr_btn.get_style_context().add_class("mini-btn")
                    hdr_btn.set_tooltip_text("Switch mode (Tone XY / Timbre A→B / MIDI Synth / 8-World) or pick a preset")
                    hdr_btn.connect(
                        "clicked",
                        lambda b, g_id=gid, hm=bool(grp.get("has_midi")): _open_stem_menu(b, [g_id], hm),
                    )
                    card.pack_start(hdr_btn, False, False, 0)

                    def _make_pad_cb(group_id=gid):
                        def _cb(nx, ny, ni):
                            if syncing[0]:
                                return
                            inst.set_group_xy(group_id, nx, ny, ni)
                        return _cb

                    t_lbl = TIMBRE_TARGET_BY_IDX.get(int(st_xy.get("timbre", 0)), TIMBRE_TARGETS[0])["label"]
                    pad = XYTransformPad(
                        width=152, height=84,
                        x=st_xy["x"], y=st_xy["y"], intensity=st_xy["intensity"],
                        mode=st_xy.get("mode", "tone"), timbre_label=t_lbl,
                        corridor=int(st_xy.get("timbre", 0)),
                        obp_profile=grp.get("obp_profile"),
                        on_change=_make_pad_cb(gid),
                    )
                    pad.set_name(f"backing.xy.{gid}")
                    pad.get_accessible().set_name(f"XY Pad {grp['label']}")
                    pad.set_tooltip_text(
                        f"{grp['label']} 2D Synth Pad — drag to shape, click title for Modes & Presets, double-click to reset"
                    )
                    card.pack_start(pad, False, False, 0)

                    int_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 100.0, 1.0)
                    int_scale.set_draw_value(False)
                    int_scale.set_can_focus(False)
                    int_scale.set_value(st_xy["intensity"] * 100.0)
                    int_scale.set_name(f"backing.intensity.{gid}")
                    int_scale.set_tooltip_text(f"{grp['label']} amount (0% = original, 100% = full)")

                    def _make_int_cb(group_id=gid):
                        def _cb(sc):
                            if syncing[0]:
                                return
                            inst.set_group_intensity(group_id, sc.get_value() / 100.0)
                        return _cb

                    int_scale.connect("value-changed", _make_int_cb(gid))
                    card.pack_start(int_scale, False, False, 0)
                    pads_row.pack_start(card, False, False, 0)
                    pad_cards.append((gid, grp["label"], pad, int_scale, hdr_btn))
                grid.pack_start(pads_row, False, False, 0)

            grid.show_all()

        populate()

        def sync_ui():
            cur_sig = [(s["id"], s["label"]) for s in inst.stems]
            shown_sig = [(s["id"], s["label"]) for s, _ in buttons]
            cur_groups = [g for g in inst.active_groups() if g.get("has_obp") or g.get("has_midi")]
            cur_gsig = tuple(
                (g["id"], g["label"], g["stem_indices"], g["has_obp"], g.get("has_midi")) for g in cur_groups
            )
            syncing[0] = True
            try:
                if cur_sig != shown_sig or cur_gsig != rendered_groups_sig[0]:
                    populate()
                else:
                    for st, btn in buttons:
                        audible = not inst.is_muted(st)
                        if btn.get_active() != audible:
                            btn.set_active(audible)
                        btn.set_tooltip_text(
                            f"{st['label']} playing — click to mute" if audible
                            else f"{st['label']} muted — click to unmute"
                        )
                    for gid, glabel, pad, int_scale, hdr_btn in pad_cards:
                        st_xy = inst.get_group_state(gid)
                        t_lbl = TIMBRE_TARGET_BY_IDX.get(int(st_xy.get("timbre", 0)), TIMBRE_TARGETS[0])["label"]
                        pad.set_state(
                            st_xy["x"], st_xy["y"], st_xy["intensity"],
                            mode=st_xy.get("mode", "tone"), timbre_label=t_lbl,
                            corridor=int(st_xy.get("timbre", 0)), emit=False,
                        )
                        if abs(int_scale.get_value() - st_xy["intensity"] * 100.0) > 0.5:
                            int_scale.set_value(st_xy["intensity"] * 100.0)
                        hdr_btn.set_label(f"{mode_status_label(glabel, st_xy)} ▾")
            finally:
                syncing[0] = False

        inst.add_listener(sync_ui)
        body.connect("destroy", lambda *_: inst.remove_listener(sync_ui))

    def _populate_drums_body(self, body, add_knob):
        drums = self.desk.drums
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, valign=Gtk.Align.CENTER)
        kit_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        kit_row.get_style_context().add_class("linked")
        kit_row.get_style_context().add_class("mode-seg")
        kit_btns = {}
        syncing = [False]
        for kit_idx, slug, title in DRUM_KITS:
            btn = Gtk.ToggleButton(label=slug)
            btn.set_can_focus(False)
            btn.set_name(f"drums.kit.{slug}")
            btn.get_accessible().set_name(f"Backing Drums Kit {title}")
            btn.set_tooltip_text(f"Use the {title} drum kit for Studio Merge triggers")
            btn.get_style_context().add_class("seg-btn")
            btn.set_active(drums.kit == kit_idx)

            def on_kit(b, idx=kit_idx):
                if syncing[0]:
                    return
                if not b.get_active():
                    if drums.kit == idx:
                        syncing[0] = True
                        b.set_active(True)
                        syncing[0] = False
                    return
                drums.set_kit(idx)

            btn.connect("toggled", on_kit)
            kit_row.pack_start(btn, False, False, 0)
            kit_btns[kit_idx] = btn
        col.pack_start(kit_row, False, False, 0)

        mood_combo = Gtk.ComboBoxText()
        mood_combo.set_can_focus(False)
        mood_combo.set_name("drums.mood")
        mood_combo.get_accessible().set_name("Backing Drums Mood")
        mood_combo.get_style_context().add_class("chain-select")
        for slug, label, _desc, *_ in DRUM_MOODS:
            mood_combo.append(slug, label)
        mood_combo.append("custom", "Custom")
        cur_mood = drums.active_mood() or "custom"
        mood_combo.set_active_id(cur_mood)
        if cur_mood in DRUM_MOOD_BY_SLUG:
            mood_combo.set_tooltip_text(DRUM_MOOD_BY_SLUG[cur_mood][2])
        else:
            mood_combo.set_tooltip_text("Choose a Studio Merge drum mood (enables Studio Drums)")

        def on_mood(widget):
            if syncing[0]:
                return
            slug = widget.get_active_id()
            if not slug or slug == "custom":
                return
            was_enabled = drums.enabled
            drums.apply_mood(slug, enable=True)
            if not was_enabled:
                GLib.idle_add(self._safe_rebuild)

        mood_combo.connect("changed", on_mood)
        col.pack_start(mood_combo, False, False, 0)

        bottom_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4, valign=Gtk.Align.CENTER)
        reset_btn = Gtk.Button(label="Reset")
        reset_btn.set_can_focus(False)
        reset_btn.set_name("drums.reset")
        reset_btn.get_accessible().set_name("Reset Studio Drums to defaults")
        reset_btn.set_tooltip_text("Reset kit and all drum controls to calibrated defaults")
        reset_btn.get_style_context().add_class("mini-btn")
        reset_btn.connect("clicked", lambda _: drums.reset())
        bottom_row.pack_start(reset_btn, False, False, 0)

        status = Gtk.Label(label=drums.status_text(), xalign=0.5)
        status.set_name("backing.drums.status")
        status.get_style_context().add_class("knob-cap-mini")
        status.set_tooltip_text("Exact Hybrid Kick/Snare/Hat triggers loaded for current song")
        bottom_row.pack_start(status, True, True, 0)
        col.pack_start(bottom_row, False, False, 0)
        body.pack_start(col, False, False, 0)

        by_group = {slug: [] for slug, _ in DRUM_GROUPS}
        for row in DRUM_KNOBS:
            by_group[row[2]].append(row)

        for g_slug, g_title in DRUM_GROUPS:
            sep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
            sep.set_margin_top(4)
            sep.set_margin_bottom(4)
            body.pack_start(sep, False, False, 2)

            sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, valign=Gtk.Align.CENTER)
            sec.set_name(f"drums.group.{g_slug}")
            hdr = Gtk.Label(label=g_title, xalign=0.5)
            hdr.get_style_context().add_class("knob-cap-mini")
            sec.pack_start(hdr, False, False, 0)

            grid = Gtk.Grid(column_spacing=5, row_spacing=2, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
            grid.set_name(f"drums.controls.{g_slug}")
            for k_idx, (_, key, _grp, label, *_rest) in enumerate(by_group[g_slug]):
                cell, _ = self._make_knob(drums.controls[key], label, mini=True, horizontal=True)
                grid.attach(cell, k_idx % 2, k_idx // 2, 1, 1)
            sec.pack_start(grid, False, False, 0)
            body.pack_start(sec, False, False, 0)

        def sync_ui():
            syncing[0] = True
            try:
                for idx, b in kit_btns.items():
                    b.set_active(drums.kit == idx)
                m_slug = drums.active_mood() or "custom"
                if mood_combo.get_active_id() != m_slug:
                    mood_combo.set_active_id(m_slug)
                if m_slug in DRUM_MOOD_BY_SLUG:
                    mood_combo.set_tooltip_text(DRUM_MOOD_BY_SLUG[m_slug][2])
                else:
                    mood_combo.set_tooltip_text("Custom Studio Merge settings")
                status.set_text(drums.status_text())
            finally:
                syncing[0] = False

        drums.add_listener(sync_ui)
        body.connect("destroy", lambda *_: drums.remove_listener(sync_ui))

    def _populate_chant_body(self, body):
        d = self.desk
        i = self.lane
        cc = d.chant_choice
        st = cc.lanes[i]

        # Left column: inline search entry + scrollable chant list
        list_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.FILL)
        list_col.set_vexpand(True)
        list_col.set_hexpand(False)
        list_col.set_size_request(210, -1)

        search = Gtk.SearchEntry()
        search.set_name(f"chain.mic.{i + 1}.chant.search")
        search.get_accessible().set_name(f"{MIC_NAMES[i]} search chants")
        search.set_placeholder_text("Search chants…")
        search.get_style_context().add_class("chant-search-inline")
        list_col.pack_start(search, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_overlay_scrolling(True)
        scroll.set_vexpand(True)
        scroll.set_hexpand(False)
        scroll.set_min_content_width(210)
        scroll.set_min_content_height(52)
        scroll.get_style_context().add_class("chant-list-scroll")

        list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        list_box.set_name(f"chain.mic.{i + 1}.chant.list")
        list_box.get_style_context().add_class("chant-list-box")
        scroll.add(list_box)
        list_col.pack_start(scroll, True, True, 0)

        rows = []  # [(btn, mode, chant_id, search_text)]

        def add_item(mode, chant_id, label, sub="", tip="", search_text=""):
            btn = Gtk.Button()
            btn.set_can_focus(False)
            btn.get_style_context().add_class("chant-list-item")
            if tip:
                btn.set_tooltip_text(tip)
            row = Gtk.Box(spacing=6)
            lbl = Gtk.Label(label=label, xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=18)
            row.pack_start(lbl, True, True, 0)
            if sub:
                sl = Gtk.Label(label=sub, xalign=1, ellipsize=Pango.EllipsizeMode.END, max_width_chars=12)
                sl.get_style_context().add_class("chant-list-sub")
                row.pack_end(sl, False, False, 0)
            btn.add(row)
            btn.connect("clicked", lambda _, m=mode, cid=chant_id: cc.select(i, m, cid))
            list_box.pack_start(btn, False, False, 0)
            rows.append((btn, mode, chant_id, search_text.casefold()))

        add_item("off", None, "Off", "Song", "Use the song's own lyrics on this mic", "off")

        arr_opts = tuple(cc.arrangement_options(i))
        arr_sep = None
        if arr_opts:
            arr_sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
            list_box.pack_start(arr_sep, False, False, 1)
            for name in arr_opts:
                add_item(
                    "arrangement", name, name, "Song",
                    f"Arrangement chant: {name}", f"{name} song chant",
                )

        lib_entries = cc.library_entries()
        lib_ids = tuple(e["id"] for e in lib_entries)
        lib_sep = None
        if lib_entries:
            lib_sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
            list_box.pack_start(lib_sep, False, False, 1)
            for entry in lib_entries:
                artist = entry.get("artist", "")
                preview = entry.get("preview", "")
                tip = f"{entry['label']} — {artist}\n{preview}" if artist else preview
                haystack = f"{entry['label']} {artist} {preview}"
                add_item("library", entry["id"], entry["label"], artist, tip, haystack)

        def on_filter(entry_w):
            query = entry_w.get_text().strip().casefold()
            terms = query.split()
            for idx, (btn, _m, _cid, hay) in enumerate(rows):
                if idx == 0:
                    btn.set_visible(not terms or "off".startswith(query))
                else:
                    btn.set_visible(all(t in hay for t in terms))
            if arr_sep is not None:
                arr_sep.set_visible(not terms)
            if lib_sep is not None:
                lib_sep.set_visible(not terms)

        def on_activate(entry_w):
            on_filter(entry_w)
            visible = [(m, cid) for btn, m, cid, _ in rows if btn.get_visible()]
            if len(visible) == 1:
                m, cid = visible[0]
                entry_w.set_text("")
                cc.select(i, m, cid)

        def on_key(entry_w, ev):
            if ev.keyval == Gdk.KEY_Escape and entry_w.get_text():
                entry_w.set_text("")
                return True
            return False

        search.connect("changed", on_filter)
        search.connect("activate", on_activate)
        search.connect("key-press-event", on_key)

        body.pack_start(list_col, False, False, 0)

        sep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
        sep.get_style_context().add_class("tal-sep")
        body.pack_start(sep, False, False, 0)

        # Middle column: exposed Bars multiple pill buttons (4x3)
        bars_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        bars_cap = Gtk.Label(label="Bars", xalign=0)
        bars_cap.get_style_context().add_class("knob-cap-mini")
        bars_grid = Gtk.Grid(column_spacing=2, row_spacing=2, column_homogeneous=True)
        bars_grid.set_name(f"chain.mic.{i + 1}.chant.bars")
        bars_grid.get_accessible().set_name(f"{MIC_NAMES[i]} chant bars")
        bar_btns = {}
        for idx, val in enumerate(BAR_MULTIPLES):
            lbl = format_bars(val)
            key = "full" if val == "full" else f"{val:g}"
            btn = Gtk.ToggleButton(label=lbl)
            btn.set_can_focus(False)
            btn.set_name(f"chain.mic.{i + 1}.chant.bars.{key}")
            btn.get_style_context().add_class("chant-pill")
            btn.set_tooltip_text(
                "Continue through the full recording from first chorus" if val == "full" else
                ("Loop 1 bar from first chorus" if val == 1 else f"Loop {lbl} bars from first chorus")
            )

            def on_bar_click(b, v=val):
                if self._syncing_chant:
                    return
                if not b.get_active():
                    self._syncing_chant = True
                    try:
                        b.set_active(True)
                    finally:
                        self._syncing_chant = False
                    return
                cc.set_bars(i, v)

            btn.connect("toggled", on_bar_click)
            bars_grid.attach(btn, idx % 4, idx // 4, 1, 1)
            bar_btns[val] = btn
        bars_col.pack_start(bars_cap, False, False, 0)
        bars_col.pack_start(bars_grid, False, False, 0)
        body.pack_start(bars_col, False, False, 0)

        # Right column: exposed Speed multiple pill buttons (3x3)
        spd_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        spd_cap = Gtk.Label(label="Speed", xalign=0)
        spd_cap.get_style_context().add_class("knob-cap-mini")
        spd_grid = Gtk.Grid(column_spacing=2, row_spacing=2, column_homogeneous=True)
        spd_grid.set_name(f"chain.mic.{i + 1}.chant.speed")
        spd_grid.get_accessible().set_name(f"{MIC_NAMES[i]} chant speed")
        spd_btns = {}
        for idx, (val, lbl, sub) in enumerate(SPEED_MULTIPLES):
            key = f"{val:g}"
            btn = Gtk.ToggleButton(label=lbl)
            btn.set_can_focus(False)
            btn.set_name(f"chain.mic.{i + 1}.chant.speed.{key}")
            btn.get_style_context().add_class("chant-pill")
            btn.set_tooltip_text(f"{lbl} — {sub}" if sub else f"{lbl} speed multiple")

            def on_spd_click(b, v=val):
                if self._syncing_chant:
                    return
                if not b.get_active():
                    self._syncing_chant = True
                    try:
                        b.set_active(True)
                    finally:
                        self._syncing_chant = False
                    return
                cc.set_speed(i, v)

            btn.connect("toggled", on_spd_click)
            spd_grid.attach(btn, idx % 3, idx // 3, 1, 1)
            spd_btns[val] = btn
        spd_col.pack_start(spd_cap, False, False, 0)
        spd_col.pack_start(spd_grid, False, False, 0)
        body.pack_start(spd_col, False, False, 0)

        # Optional Part column: shown only when the selected chant has 2+ singers.
        part_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        part_col.set_no_show_all(True)
        part_cap = Gtk.Label(label="Part", xalign=0)
        part_cap.get_style_context().add_class("knob-cap-mini")
        part_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        part_box.set_name(f"chain.mic.{i + 1}.chant.parts")
        part_box.get_accessible().set_name(f"{MIC_NAMES[i]} chant singer part")
        part_col.pack_start(part_cap, False, False, 0)
        part_col.pack_start(part_box, False, False, 0)
        part_cap.show()
        part_box.show()
        body.pack_start(part_col, False, False, 0)

        if self._chant_ui is not None:
            self._chant_ui.update(
                expanded=True,
                scroll=scroll,
                list_box=list_box,
                search=search,
                rows=rows,
                bar_btns=bar_btns,
                spd_btns=spd_btns,
                part_col=part_col,
                part_box=part_box,
                part_btns={},
                part_sig=(),
                signature=(arr_opts, lib_ids),
                last_active=(st.mode, st.chant_id),
            )

    def _populate_plugin_body(self, body, panel):
        if panel.message or not panel.dials:
            note = Gtk.Label(label=panel.message or (panel.name if panel.phase == "live" else "Choose a plug-in"))
            note.get_style_context().add_class("knob-cap")
            body.pack_start(note, False, False, 4)
        cell, _ = self._make_knob(self.desk.vocoder_panels[self.lane].source, "Dry mic", mini=True)
        body.pack_start(cell, False, False, 0)
        body.pack_start(self._dial_grid([(dial.get_accessible().get_name(), dial) for dial in panel.dials if dial]), True, True, 0)

    def _dial_grid(self, dials):
        """Every control a plug-in lists, in its own order."""
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        scroll.set_min_content_width(300)
        grid = Gtk.Grid(column_spacing=4, row_spacing=1, valign=Gtk.Align.CENTER)
        for idx, (title, origin) in enumerate(dials):
            cell, _ = self._make_knob(origin, title[:12], mini=True)
            grid.attach(cell, idx//2, idx%2, 1, 1)
        scroll.add(grid)
        return scroll

    def _populate_tal_body(self, body, vocoder, tal):
        i = self.lane
        tal.ensure_controls()
        by_name = tal.by_name
        host = {
            "wet": vocoder.controls[0],
            "source": vocoder.source,
            "glide": vocoder.controls[7],
            "width": vocoder.width,
        }

        # Section 1: Flat XY Pad + 2x6 Blend & Vocoder mini knobs
        if not tal.instrument and all(k in by_name for k in (b"pulsevolume", b"noisevolume", b"harmonics")):
            pad = TalPad(MIC_NAMES[i])
            pad.bind(by_name, vocoder)
            pad.set_no_show_all(False)
            pad.show()
            body.pack_start(pad, False, False, 0)

        voc_grid = Gtk.Grid(column_spacing=2, row_spacing=1, valign=Gtk.Align.CENTER)
        for r_idx, row_spec in enumerate((TAL_VOCODER_ROW1, TAL_VOCODER_ROW2)):
            for c_idx, (src, key, lbl) in enumerate(row_spec):
                origin = host[key] if src == "host" else by_name.get(key)
                if origin is not None:
                    cell, _ = self._make_knob(origin, lbl, mini=True)
                    voc_grid.attach(cell, c_idx, r_idx, 1, 1)
        body.pack_start(voc_grid, False, False, 0)

        if not tal.params:
            note = Gtk.Label(label="TAL-Vocoder-2 unavailable")
            note.get_style_context().add_class("knob-cap")
            body.pack_start(note, False, False, 4)
            return

        self._populate_tal_eq(body, by_name)

    def _instrument_picker(self, button):
        tal = self.desk.tal_panels[self.lane]
        installed = [(str(p), p.stem, "VST3") for p in installed_instruments(self.desk.audio.lib._name)]
        if tal.instrument and not any(key == str(tal.instrument) for key, *_ in installed):
            installed.insert(0, (str(tal.instrument), tal.instrument.stem, "VST3"))
        sections = [
            [
                ("", "TAL Synth", "Built in", "Use TAL-Vocoder-2's built-in carrier synthesizer"),
                ("real_vocoder", "Real Instrument (Backing Stems)", "Native", "Drive this vocoder from the song's real backing instrument stems"),
            ],
            installed,
            [
                ("folder", "Open VST3 bundle…", ".vst3", "Load a Linux .vst3 instrument folder as the vocoder carrier"),
                ("file", "Open Linux module…", ".so", "Load a Linux VST3 .so binary as the vocoder carrier"),
            ],
        ]
        _popover_menu(button, sections, str(tal.instrument or ""), self._choose_instrument)

    def _choose_instrument(self, key):
        if key == "real_vocoder":
            _select_voice_plugin(self.desk, self.lane, "real_vocoder")
            self.rebuild()
            return
        if key in ("folder", "file"):
            action = Gtk.FileChooserAction.SELECT_FOLDER if key == "folder" else Gtk.FileChooserAction.OPEN
            dialog = Gtk.FileChooserDialog(title="Choose a trusted Linux VST3 instrument",
                                           transient_for=self.desk.window, action=action)
            dialog.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Open", Gtk.ResponseType.OK)
            for resp, tip in ((Gtk.ResponseType.CANCEL, "Close without changing the carrier synth"),
                              (Gtk.ResponseType.OK, "Load the selected VST3 instrument as the carrier")):
                btn = dialog.get_widget_for_response(resp)
                if btn is not None:
                    btn.set_tooltip_text(tip)
            key = dialog.get_filename() if dialog.run() == Gtk.ResponseType.OK else None
            dialog.destroy()
            if not key:
                return
        try:
            self.desk.tal_panels[self.lane].select_instrument(Path(key) if key else None)
        except ValueError as exc:
            dialog = Gtk.MessageDialog(transient_for=self.desk.window, modal=True,
                                       message_type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.CLOSE,
                                       text=str(exc))
            dialog.run()
            dialog.destroy()
            return
        self.rebuild()

    def _companion(self, kind, title, reset, *, picker=None):
        # The synth feeds the voice, and the envelope shapes its output. Keep
        # them adjacent when the voice is moved, with independent fold states.
        prefix = f"chain.mic.{self.lane+1}.{kind}"
        folded = self.desk.session.setdefault("chain_folds", {})
        frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        frame.set_name(prefix)
        frame.get_style_context().add_class("chain-dev")

        def toggle(_):
            folded[prefix] = not folded.get(prefix, False)
            self.desk.save()
            self.rebuild()

        fold = Gtk.Button()
        fold.set_name(prefix + ".fold")
        fold.get_style_context().add_class("dev-icon-btn")
        if folded.get(prefix):
            frame.get_style_context().add_class("folded")
            label = Gtk.Label(label=title)
            label.set_angle(90)
            label.get_style_context().add_class("fold-name")
            fold.add(label)
            fold.set_tooltip_text(f"Expand {title} controls")
            fold.connect("clicked", toggle)
            frame.pack_start(fold, True, True, 0)
            return frame, None
        head = Gtk.Box(spacing=4)
        head.get_style_context().add_class("dev-head")
        fold.set_label("▾")
        fold.set_tooltip_text(f"Fold {title} to a narrow strip")
        fold.connect("clicked", toggle)
        head.pack_start(fold, False, False, 0)
        if picker:
            pick = Gtk.Button(label=title + " ▾")
            pick.set_name(prefix + ".picker")
            pick.get_style_context().add_class("dev-pick")
            pick.set_tooltip_text("Choose the synth that plays this mic’s notes into TAL Vocoder")
            pick.connect("clicked", picker)
            head.pack_start(pick, False, False, 0)
        else:
            label = Gtk.Label(label=title, xalign=0)
            label.get_style_context().add_class("dev-title")
            head.pack_start(label, False, False, 0)
        button = Gtk.Button(label="↺")
        button.set_name(prefix + ".reset")
        button.get_style_context().add_class("dev-icon-btn")
        button.set_tooltip_text(f"Reset {title} parameters to defaults")
        button.connect("clicked", lambda _: (reset(), self.rebuild()))
        head.pack_end(button, False, False, 0)
        frame.pack_start(head, False, False, 0)
        body = Gtk.Box(spacing=6)
        body.get_style_context().add_class("dev-body")
        frame.pack_start(body, True, True, 0)
        return frame, body

    def _synth_device(self):
        i = self.lane
        tal = self.desk.tal_panels[i]
        by_name = tal.by_name
        def reset():
            if tal.instrument:
                for _, dial in tal.instrument_dials:
                    dial.set_value(dial.default)
            else:
                tal.reset_section(True)
        title = f"Synth · {tal.instrument.stem}" if tal.instrument else "TAL Synth"
        frame, body = self._companion("synth", title, reset, picker=self._instrument_picker)
        if body is None:
            return frame
        if tal.instrument:
            if not tal.instrument_dials:
                body.pack_start(Gtk.Label(label="MIDI → TAL Vocoder"), True, True, 4)
            else:
                body.pack_start(self._dial_grid(tal.instrument_dials), True, True, 0)
            return frame

        # TAL's internal carrier.
        pills = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        if b"polymode" in by_name:
            poly_dial = by_name[b"polymode"]
            is_poly = poly_dial.get_value() >= 0.5
            poly_btn = Gtk.ToggleButton(label="Poly" if is_poly else "Mono")
            poly_btn.set_name(f"chain.mic.{i + 1}.tal.polymode")
            poly_btn.set_active(not is_poly)
            poly_btn.get_style_context().add_class("tal-pill")
            poly_btn.set_tooltip_text("Voices: Poly / Mono (Mono enables Portamento)")
            def on_poly(btn, dial=poly_dial):
                mono = btn.get_active()
                btn.set_label("Mono" if mono else "Poly")
                dial.set_value(0.0 if mono else 1.0)
            poly_btn.connect("toggled", on_poly)
            pills.pack_start(poly_btn, False, False, 0)

        if b"oscsync" in by_name:
            sync_dial = by_name[b"oscsync"]
            sync_btn = Gtk.ToggleButton(label="Sync")
            sync_btn.set_name(f"chain.mic.{i + 1}.tal.oscsync")
            sync_btn.set_active(sync_dial.get_value() >= 0.5)
            sync_btn.get_style_context().add_class("tal-pill")
            sync_btn.set_tooltip_text("Sync oscillator 2 phase to oscillator 1 for sharper harmonics")
            sync_btn.connect("toggled", lambda btn, dial=sync_dial: dial.set_value(1.0 if btn.get_active() else 0.0))
            pills.pack_start(sync_btn, False, False, 0)

        if b"osctranspose" in by_name:
            tr_dial = by_name[b"osctranspose"]
            val = tr_dial.get_value()
            idx = max(0, min(3, int(val * 3 + 0.5))) if math.isfinite(val) else 0
            tr_btn = Gtk.Button(label=f"{TAL_TRANSPOSES[idx][1]} ▾")
            tr_btn.set_name(f"chain.mic.{i + 1}.tal.osctranspose")
            tr_btn.get_style_context().add_class("tal-pill")
            tr_btn.set_tooltip_text("Shift the TAL synth carrier octave relative to the score")
            def open_tr(btn, dial=tr_dial):
                v = dial.get_value()
                cur_idx = max(0, min(3, int(v * 3 + 0.5))) if math.isfinite(v) else 0
                items = [(val_s, lbl, "") for val_s, lbl in TAL_TRANSPOSES]
                _popover_menu(
                    btn, [items], TAL_TRANSPOSES[cur_idx][0],
                    lambda chosen: (
                        dial.set_value(float(chosen)),
                        btn.set_label(dict(TAL_TRANSPOSES)[chosen] + " ▾"),
                    ),
                )
            tr_btn.connect("clicked", open_tr)
            pills.pack_start(tr_btn, False, False, 0)

        if b"panic" in by_name:
            panic_dial = by_name[b"panic"]
            panic_btn = Gtk.Button(label="Panic")
            panic_btn.set_name(f"chain.mic.{i + 1}.tal.panic")
            panic_btn.get_style_context().add_class("tal-pill")
            panic_btn.set_tooltip_text("Clear stuck TAL synth voices")
            def do_panic(_, dial=panic_dial):
                dial.set_value(1.0)
                dial.set_value(0.0)
            panic_btn.connect("clicked", do_panic)
            pills.pack_start(panic_btn, False, False, 0)

        if pills.get_children():
            body.pack_start(pills, False, False, 0)

        osc_grid = Gtk.Grid(column_spacing=2, row_spacing=1, valign=Gtk.Align.CENTER)
        for c_idx, (pname, lbl) in enumerate(TAL_OSC_ROW1):
            if pname in by_name:
                cell, _ = self._make_knob(by_name[pname], lbl, mini=True)
                osc_grid.attach(cell, c_idx, 0, 1, 1)
        row2_col = 0
        for pname, lbl in TAL_OSC_ROW2:
            if pname in by_name:
                cell, _ = self._make_knob(by_name[pname], lbl, mini=True)
                osc_grid.attach(cell, row2_col, 1, 1, 1)
                row2_col += 1
        # Surface any extra editable non-band parameters TAL may expose.
        for idx_p, param in enumerate(tal.params):
            if idx_p in tal.fixed or param.name in TAL_PLACED_PARAMS:
                continue
            dial = tal.sliders.get(idx_p)
            if dial is not None:
                name_str = param.name.decode(errors="replace")
                lbl = TAL_TITLES.get(name_str, name_str)
                cell, _ = self._make_knob(dial, lbl[:9], mini=True)
                osc_grid.attach(cell, row2_col, 1, 1, 1)
                row2_col += 1
        body.pack_start(osc_grid, False, False, 0)
        return frame

    def _envelope_device(self, is_tal):
        panel = self.desk.note_panels[self.lane]
        def reset():
            for dial in panel.dials.values():
                dial.set_value(dial.default)
        frame, body = self._companion("envelope", "Hit & decay", reset)
        if body is not None:
            body.set_orientation(Gtk.Orientation.VERTICAL)
            body.set_spacing(3)
            plot = Gtk.DrawingArea()
            plot.set_size_request(-1, 21)
            plot.set_tooltip_text("Level of a single held chord over one bar, before the mic goes quiet")
            plot.connect("draw", panel.draw)
            body.pack_start(plot, True, True, 0)
            controls = Gtk.Box(spacing=6)
            body.pack_start(controls, False, False, 0)
            for key, caption, *_ in NOTE_SETTINGS:
                if key == "tailMs" and not is_tal:
                    continue
                origin = panel.dials[key]
                cell, dial = self._make_knob(origin, caption)
                dial.set_tooltip_text(origin.get_tooltip_text())
                dial.connect("value-changed", lambda _: plot.queue_draw())
                controls.pack_start(cell, False, False, 0)
        return frame

    def _populate_tal_eq(self, body, by_name):
        i = self.lane
        band_dials = [
            (n, by_name[f"vocoderband{n:02d}".encode()])
            for n in range(11)
            if f"vocoderband{n:02d}".encode() in by_name
        ]
        if band_dials:
            sep2 = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
            sep2.get_style_context().add_class("tal-sep")
            body.pack_start(sep2, False, False, 1)
            eq = TalEqStrip(MIC_NAMES[i], band_dials)
            eq.set_name(f"chain.mic.{i + 1}.tal.eq")
            self.tal_eq = eq
            body.pack_start(eq, False, False, 0)

    def _populate_voice_body(self, body, add_knob):
        d = self.desk
        i = self.lane
        lc = d.lane_controls[i]
        vkey, _ = _active_voice_spec(d, i)
        vocoder = d.vocoder_panels[i]
        tal = d.tal_panels[i]

        def opts_col():
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, valign=Gtk.Align.CENTER)
            col.get_style_context().add_class("dev-opts")
            body.pack_start(col, False, False, 0)
            return col

        if vkey in ("autoharmony", "autotune"):
            col = opts_col()
            eng = d.vocal_engines[i]
            cur_eng = eng.get_active_id() or "tunelet"
            eng_btn = Gtk.Button(label=("Rubber Band" if cur_eng == "rubberband" else "Tunelet") + " ▾")
            eng_btn.set_tooltip_text("Choose the pitch-correction engine (Tunelet or Rubber Band)")
            eng_btn.get_style_context().add_class("mini-btn")
            eng_btn.connect("clicked", lambda b: _popover_menu(
                b, [[("tunelet", "Tunelet", "", "Low-latency formant-preserving pitch correction"),
                     ("rubberband", "Rubber Band", "", "Smooth phase-vocoder pitch correction")]],
                eng.get_active_id(),
                lambda k: (eng.set_active_id(k), self.rebuild()),
            ))
            col.pack_start(eng_btn, False, False, 0)
            charted, measured = d.tuning_extras(i)
            harmony = charted and vkey == "autoharmony"
            forced = measured and d.strips[i]["force_tune"]

            def switch(label, name, on, usable, tip, write):
                btn = Gtk.ToggleButton(label=label)
                btn.set_can_focus(False)
                btn.set_name(name)
                btn.get_style_context().add_class("tune-pill")
                btn.set_active(on)
                btn.set_sensitive(usable)
                btn.set_tooltip_text(tip)
                btn.connect("toggled", lambda b: write(b.get_active()))
                col.pack_start(btn, False, False, 0)
                return btn

            force = switch(
                "Force to tune", lc["force_tune"].get_name(), forced, measured,
                "Sing the recorded singer's exact pitch, with every slide and all of the vibrato."
                if measured else "This song's lead vocal has not been measured.",
                lc["force_tune"].set_active)
            force.midi_origin = lc["force_tune"]
            d.midi_map.register(force)
            switch(
                "Harmony", f"chain.mic.{i + 1}.harmony", harmony, charted,
                "Add this song's written harmonies above the singer."
                if charted else "This song has no written harmonies for this singer.",
                lambda on: d.vocal_modes[i].set_active_id("autoharmony" if on else "autotune"))
            retune = add_knob(lc["retune_ms"], "Retune")
            if forced and not harmony:
                # The forced lead is exact. Only harmonies would still glide.
                retune.get_parent().set_sensitive(False)
                retune.get_parent().set_opacity(.38)
            if harmony:
                hm = d.harmony_mixes[i].dials
                add_knob(hm["harmony_level_db"], "Harmony", formatter=_format_harmony_db, default=0)
                add_knob(hm["harmony_pan"], "Pan", formatter=_format_pan, default=0)
                add_knob(hm["harmony_width"], "Spread", unit="%", default=0)

        elif vkey == "clear":
            col = opts_col()
            cur_preset = vocoder.preset.get_active_id() or "Balanced"
            p_btn = Gtk.Button(label=f"{cur_preset} ▾")
            p_btn.set_tooltip_text("Choose a Classic Vocoder tone preset")
            p_btn.get_style_context().add_class("mini-btn")
            presets_list = [(k, k, "") for k in ("Balanced", *VOCODER_PRESETS)]
            p_btn.connect("clicked", lambda b: _popover_menu(
                b, [presets_list], cur_preset,
                lambda k: (vocoder.preset.set_active_id(k), self.rebuild()),
            ))
            col.pack_start(p_btn, False, False, 0)
            for idx, lbl in ((0, "Dry/Wet"), (1, "Consonants"), (2, "Attack"), (3, "Release"),
                             (4, "Formant"), (5, "Edge"), (7, "Glide")):
                add_knob(vocoder.controls[idx], lbl)
            add_knob(vocoder.width, "Width")

        elif vkey == "tal":
            self._populate_tal_body(body, vocoder, tal)

        elif vkey == "talkbox":
            for key, label, *_ in TALK_BOX_DIALS:
                add_knob(d.mic_effects[i].dials[key], label)

        elif vkey == "real_vocoder":
            col = opts_col()
            inst = getattr(d, "instruments", None)
            stems = getattr(inst, "stems", ()) or ()
            cur_mask = int(d.strips[i].get("realvoc_stems", 0) or 0)
            stems_sig = tuple((s.get("id"), s.get("label"), bool(s.get("obp"))) for s in stems)
            if inst is not None:
                def _on_rv_stems_changed(prev_sig=stems_sig, prev_mask=cur_mask):
                    cur_stems = getattr(inst, "stems", ()) or ()
                    now_sig = tuple((s.get("id"), s.get("label"), bool(s.get("obp"))) for s in cur_stems)
                    now_mask = int(d.strips[i].get("realvoc_stems", 0) or 0)
                    if now_sig != prev_sig or now_mask != prev_mask:
                        GLib.idle_add(lambda: (self.rebuild(), False)[1])
                inst.add_listener(_on_rv_stems_changed)
                body.connect("destroy", lambda *_: inst.remove_listener(_on_rv_stems_changed))
            non_drum_stems = [
                (s_idx, st) for s_idx, st in enumerate(stems)
                if not st.get("isDrums") and not str(st.get("id") or "").startswith("duo-")
            ]
            stem_btns = []
            auto_label = "All Stems" if len(non_drum_stems) > 1 else (
                non_drum_stems[0][1].get("label", "Melodic") if len(non_drum_stems) == 1 else "Melodic"
            )
            auto_btn = Gtk.ToggleButton(label=auto_label)
            auto_btn.set_name(f"mic.{i + 1}.realvoc.stems.auto")
            auto_btn.set_tooltip_text("Use all non-drum melodic backing stems automatically")
            auto_btn.get_style_context().add_class("mini-btn")
            auto_btn.set_active(cur_mask == 0)
            def _on_auto(b):
                if b.get_active() and int(d.strips[i].get("realvoc_stems", 0) or 0) != 0:
                    d.set_real_vocoder_stems(i, 0)
                    self.rebuild()
            auto_btn.connect("toggled", _on_auto)
            stem_btns.append(auto_btn)
            if len(non_drum_stems) > 1:
                for s_idx, st in non_drum_stems:
                    bit = 1 << s_idx
                    btn = Gtk.ToggleButton(label=st.get("label", st.get("id", f"Stem {s_idx}")))
                    btn.set_name(f"mic.{i + 1}.realvoc.stems.{st.get('id', s_idx)}")
                    btn.set_tooltip_text(f"Drive this vocoder with the song's {st.get('label', 'instrument')} stem")
                    btn.get_style_context().add_class("mini-btn")
                    btn.set_active(bool(cur_mask & bit))
                    def _on_stem(b, mask_bit=bit):
                        now = int(d.strips[i].get("realvoc_stems", 0) or 0)
                        nxt = (now | mask_bit) if b.get_active() else (now & ~mask_bit)
                        if nxt != now:
                            d.set_real_vocoder_stems(i, nxt)
                            self.rebuild()
                    btn.connect("toggled", _on_stem)
                    stem_btns.append(btn)
            if len(stem_btns) <= 3:
                for b in stem_btns:
                    col.pack_start(b, False, False, 0)
            else:
                for start in range(0, len(stem_btns), 2):
                    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
                    for b in stem_btns[start:start + 2]:
                        row.pack_start(b, True, True, 0)
                    col.pack_start(row, False, False, 0)
            for key, label, *_ in REAL_VOCODER_DIALS:
                add_knob(d.mic_effects[i].dials[key], label)
            add_knob(vocoder.width, "Width")

            # Inline Mode-Aware Carrier 2D XY Pad synced to the selected Real Vocoder carrier stem(s)
            inst = getattr(d, "instruments", None)
            if inst is not None and stems:
                if cur_mask == 0:
                    carrier_idxs = {
                        s_idx for s_idx, st in enumerate(stems)
                        if not st.get("isDrums") and not str(st.get("id") or "").startswith("duo-")
                    }
                else:
                    carrier_idxs = {
                        s_idx for s_idx, st in enumerate(stems)
                        if not st.get("isDrums") and not str(st.get("id") or "").startswith("duo-") and (cur_mask & (1 << s_idx))
                    }
                groups = [
                    g for g in inst.active_groups()
                    if (g.get("has_obp") or g.get("has_midi")) and carrier_idxs.intersection(g.get("stem_indices", ()))
                ]
                if groups:
                    sep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
                    sep.get_style_context().add_class("tal-sep")
                    body.pack_start(sep, False, False, 2)

                    selected_labels = [
                        st.get("label", st.get("id", ""))
                        for s_idx, st in enumerate(stems)
                        if s_idx in carrier_idxs
                    ]
                    if cur_mask == 0:
                        carrier_title = "Melodic"
                    elif len(selected_labels) == 1:
                        carrier_title = selected_labels[0]
                    else:
                        carrier_title = " + ".join(selected_labels[:2]) + ("…" if len(selected_labels) > 2 else "")

                    primary_gid = groups[0]["id"]
                    st_xy = inst.get_group_state(primary_gid)
                    syncing_rv = [False]
                    t_lbl = TIMBRE_TARGET_BY_IDX.get(int(st_xy.get("timbre", 0)), TIMBRE_TARGETS[0])["label"]

                    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
                    card.set_name(f"mic.{i + 1}.realvoc.xy.card")

                    hdr_btn = Gtk.Button(label=f"{mode_status_label(carrier_title, st_xy)} ▾")
                    hdr_btn.set_can_focus(False)
                    hdr_btn.set_name(f"mic.{i + 1}.realvoc.menu")
                    hdr_btn.get_style_context().add_class("mini-btn")
                    hdr_btn.set_tooltip_text("Switch carrier synth mode (Tone XY / Timbre A→B / MIDI Synth) or pick a preset")

                    def _open_rv_menu(btn, target_groups=groups):
                        st_c = inst.get_group_state(target_groups[0]["id"])
                        cm = st_c.get("mode", "tone")
                        hm = any(g.get("has_midi") for g in target_groups)
                        d_items = [
                            (f"direct:{p['id']}", p["label"], "Saved" if p.get("user") else "24-Param", p["desc"])
                            for p in all_direct_presets()
                        ]
                        s_items = [
                            (f"seams:{c['idx']}", f"Seam: {c['label']}", " · ".join(c["stations"][:2]), c["cue"])
                            for c in SEAMS_CORRIDORS
                        ]
                        m_items = [
                            (f"mode:{m['id']}", m["label"], "Active" if m["id"] == cm else "", m["desc"])
                            for m in SYNTH_MODES
                            if m["id"] != "midi" or hm
                        ]
                        t_items = [
                            (f"timbre:{t['idx']}", f"→ {t['label']}", t["group"], f"Morph spectral timbre toward {t['label']}")
                            for t in TIMBRE_TARGETS
                        ]

                        def _pick(key):
                            kk, vk = key.split(":", 1)
                            for grp in target_groups:
                                if kk == "direct":
                                    inst.apply_direct_preset(grp["id"], vk)
                                elif kk == "seams":
                                    inst.set_group_corridor(grp["id"], int(vk))
                                elif kk == "mode":
                                    inst.set_group_mode(grp["id"], vk)
                                elif kk == "preset":
                                    inst.apply_group_preset(grp["id"], vk)
                                elif kk == "timbre":
                                    inst.set_group_timbre(grp["id"], int(vk))

                        _popover_menu(btn, [s_items, d_items, m_items, t_items], f"mode:{cm}", _pick)

                    hdr_btn.connect("clicked", _open_rv_menu)
                    card.pack_start(hdr_btn, False, False, 0)

                    def _on_rv_xy(nx, ny, ni, target_groups=groups):
                        if syncing_rv[0]:
                            return
                        for grp in target_groups:
                            inst.set_group_xy(grp["id"], nx, ny, ni)

                    pad = XYTransformPad(
                        width=152, height=84,
                        x=st_xy["x"], y=st_xy["y"], intensity=st_xy["intensity"],
                        mode=st_xy.get("mode", "tone"), timbre_label=t_lbl,
                        corridor=int(st_xy.get("timbre", 0)),
                        obp_profile=groups[0].get("obp_profile"),
                        on_change=_on_rv_xy,
                    )
                    pad.set_name(f"mic.{i + 1}.realvoc.xy")
                    pad.get_accessible().set_name(f"Real Vocoder Carrier XY Pad {carrier_title}")
                    pad.set_tooltip_text(
                        f"Shape the {carrier_title} carrier driving this Real Vocoder "
                        "(synced with Backing Instruments & Synth Lab; double-click to reset)"
                    )
                    card.pack_start(pad, False, False, 0)

                    int_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 100.0, 1.0)
                    int_scale.set_draw_value(False)
                    int_scale.set_can_focus(False)
                    int_scale.set_value(st_xy["intensity"] * 100.0)
                    int_scale.set_name(f"mic.{i + 1}.realvoc.intensity")
                    int_scale.set_tooltip_text(f"{carrier_title} carrier amount (0% = original, 100% = full)")

                    def _on_rv_int(sc, target_groups=groups):
                        if syncing_rv[0]:
                            return
                        val = sc.get_value() / 100.0
                        for grp in target_groups:
                            inst.set_group_intensity(grp["id"], val)

                    int_scale.connect("value-changed", _on_rv_int)
                    card.pack_start(int_scale, False, False, 0)
                    body.pack_start(card, False, False, 0)

                    def _sync_rv_xy():
                        syncing_rv[0] = True
                        try:
                            cur = inst.get_group_state(primary_gid)
                            tl = TIMBRE_TARGET_BY_IDX.get(int(cur.get("timbre", 0)), TIMBRE_TARGETS[0])["label"]
                            pad.set_state(
                                cur["x"], cur["y"], cur["intensity"],
                                mode=cur.get("mode", "tone"), timbre_label=tl,
                                corridor=int(cur.get("timbre", 0)), emit=False,
                            )
                            int_scale.set_value(cur["intensity"] * 100.0)
                            hdr_btn.set_label(f"{mode_status_label(carrier_title, cur)} ▾")
                        finally:
                            syncing_rv[0] = False

                    inst.add_listener(_sync_rv_xy)
                    card.connect("destroy", lambda *_: inst.remove_listener(_sync_rv_xy))

        elif vkey.startswith("plugin:"):
            self._populate_plugin_body(body, d.plugin_panels[i])

        elif vkey == "chord":
            col = opts_col()
            cur_v = d.strips[i]["voice"]
            eng_lbl = dict(CHORD_ENGINE_CHOICES).get(cur_v, "Rubber Band")
            eng_btn = Gtk.Button(label=f"{eng_lbl} ▾")
            eng_btn.set_tooltip_text("Choose the chord harmonization engine")
            eng_btn.get_style_context().add_class("mini-btn")
            eng_btn.connect("clicked", lambda b: _popover_menu(
                b, [[(str(vid), lbl, "") for vid, lbl in CHORD_ENGINE_CHOICES]],
                str(cur_v),
                lambda k: (d.voice(i, int(k)), self.rebuild()),
            ))
            col.pack_start(eng_btn, False, False, 0)
            chord = vocoder.chord
            if cur_v == RUBBER_CHORD:
                cur_snd = chord.sound.get_active_id() or "Original"
                snd_btn = Gtk.Button(label=f"{cur_snd} ▾")
                snd_btn.set_tooltip_text("Choose a Chord Tune voice texture preset")
                snd_btn.get_style_context().add_class("mini-btn")
                snd_btn.connect("clicked", lambda b: _popover_menu(
                    b, [[(k, k, "") for k in CHORD_SOUNDS]], cur_snd,
                    lambda k: (chord.sound.set_active_id(k), self.rebuild()),
                ))
                col.pack_start(snd_btn, False, False, 0)
                for dial, lbl in zip(chord.dials, ("Dry/Wet", "Voices", "Tone", "Detune", "Drive")):
                    add_knob(dial, lbl)
                add_knob(vocoder.controls[7], "Glide")
                add_knob(vocoder.width, "Width")
                fbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
                flbl = Gtk.Label(label="Formants")
                flbl.get_style_context().add_class("knob-cap")
                keep = chord.formants.get_active()
                fbtn = Gtk.ToggleButton(label="Keep" if keep else "Shift")
                fbtn.set_tooltip_text("Keep original vowel formants, or let them shift with pitch for a synthetic timbre")
                fbtn.set_active(keep)
                fbtn.get_style_context().add_class("mini-btn")
                fbtn.connect("toggled", lambda b: (
                    chord.formants.set_active(b.get_active()),
                    b.set_label("Keep" if b.get_active() else "Shift"),
                ))
                fbox.pack_start(flbl, False, False, 0)
                fbox.pack_start(fbtn, False, False, 0)
                body.pack_start(fbox, False, False, 0)
            else:
                if cur_v != CHORD_TUNE:
                    add_knob(vocoder.controls[7], "Glide")
                add_knob(vocoder.width, "Width")

        elif vkey == "pitch":
            add_knob(lc["semitones"], "Semitones", unit=" st", default=3)
            add_knob(lc["pitch_wet"], "Dry/Wet", unit="%", default=100)
            fbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
            flbl = Gtk.Label(label="Formants")
            flbl.get_style_context().add_class("knob-cap")
            keep = lc["preserve_formants"].get_active()
            fbtn = Gtk.ToggleButton(label="Keep" if keep else "Shift")
            fbtn.set_tooltip_text("Keep original vowel formants, or let them shift with pitch")
            fbtn.set_active(keep)
            fbtn.get_style_context().add_class("mini-btn")
            fbtn.connect("toggled", lambda b: (
                lc["preserve_formants"].set_active(b.get_active()),
                b.set_label("Keep" if b.get_active() else "Shift"),
            ))
            fbox.pack_start(flbl, False, False, 0)
            fbox.pack_start(fbtn, False, False, 0)
            body.pack_start(fbox, False, False, 0)

        elif vkey == "changer":
            cur_v = d.strips[i]["voice"]
            if 3 <= cur_v < len(VOICES):
                self._last_character = cur_v
            col = opts_col()
            char_btn = Gtk.Button(label=f"{VOICES[cur_v]} ▾")
            char_btn.set_name(f"chain.mic.{i + 1}.voice_character")
            char_btn.set_tooltip_text("Choose the GPU character voice model for this mic")
            char_btn.get_style_context().add_class("mini-btn")
            chars = [(str(vid), VOICES[vid], "") for vid in range(3, len(VOICES))]
            def pick_char(k):
                vid = int(k)
                self._last_character = vid
                d.voice(i, vid)
                self.rebuild()
            char_btn.connect("clicked", lambda b: _popover_menu(b, [chars], str(cur_v), pick_char))
            col.pack_start(char_btn, False, False, 0)
            add_knob(vocoder.width, "Width")

        elif vkey == "dry":
            lbl = Gtk.Label(label="Dry")
            lbl.get_style_context().add_class("dim-label")
            body.pack_start(lbl, False, False, 4)

        else:
            add_knob(vocoder.width, "Width")

    def _add_reverb_preset(self, body):
        """Pick a room. It turns the three dials beside it, and "Custom" means they have been turned since."""
        amount = self.desk.lane_controls[self.lane]["reverb"]
        dials = self.desk.mic_effects[self.lane].dials
        time, low_cut = dials["reverb_time"], dials["reverb_low_cut"]
        button = Gtk.Button()
        button.set_name(f"chain.mic.{self.lane + 1}.reverb_preset")
        button.set_tooltip_text("The room this mic is in. Stronger robot is the haze on the s sounds of the robot that opens the record.")
        button.get_style_context().add_class("mini-btn")

        def chosen():
            return reverb_preset(time.get_value(), low_cut.get_value()) or "Custom"

        def choose(name):
            values = REVERB_PRESETS[name]
            time.set_value(values["reverb_time"])
            low_cut.set_value(values["reverb_low_cut"])
            amount.set_value(values["reverb"])

        def show(*_):
            button.set_label(f"{chosen()} ▾")

        turned = [(dial, dial.connect("value-changed", show)) for dial in (time, low_cut)]
        button.connect("destroy", lambda _: [dial.disconnect(handler) for dial, handler in turned])
        button.connect("clicked", lambda b: _popover_menu(b, [[(name, name, "") for name in REVERB_PRESETS]], chosen(), choose))
        show()
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        col.get_style_context().add_class("dev-opts")
        col.pack_start(button, False, False, 0)
        body.pack_start(col, False, False, 0)

    def sync_level(self):
        if self.auto_level is None:
            return
        strip = self.desk.strips[self.lane]
        on = strip["compressor"] and strip.get("auto_level", True)
        text = f"{self.desk.audio.call('mic_gain_now', self.lane):+.0f} dB" if on else "Off"
        if self.auto_level.get_text() != text:
            self.auto_level.set_text(text)

    def sync_gpu_status(self):
        """Update the Voice Changer header spinner / red error dot without rebuilding."""
        if self.lane is None or self._gpu_spinner is None or self._gpu_err is None:
            return
        state, tip = self.desk.gpu_indicator(self.lane)
        if (state, tip) == self._gpu_state:
            return
        self._gpu_state = (state, tip)
        if state == "warming":
            self._gpu_err.hide()
            self._gpu_spinner.set_tooltip_text(tip)
            self._gpu_spinner.show()
            self._gpu_spinner.start()
        elif state == "error":
            self._gpu_spinner.stop()
            self._gpu_spinner.hide()
            self._gpu_err.set_tooltip_text(tip)
            self._gpu_err.show()
        else:
            self._gpu_spinner.stop()
            self._gpu_spinner.hide()
            self._gpu_err.hide()

    def _build_device_widget(self, index, dev):
        kind = dev["kind"]
        folded = dev["folded"]
        enabled = self._device_enabled(kind)
        title = _active_voice_spec(self.desk, self.lane)[1] if (kind == "voice" and self.lane is not None) else DEVICE_LABELS[kind]

        frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        sc = frame.get_style_context()
        sc.add_class("chain-dev")
        if kind == "chant":
            sc.add_class("chant-dev")
        if folded:
            sc.add_class("folded")
        if not enabled:
            sc.add_class("bypassed")
        prefix = "backing" if self.lane is None else f"mic.{self.lane + 1}"
        frame.set_name(f"chain.{prefix}.{kind}")

        is_dry_voice = (
            kind == "voice"
            and self.lane is not None
            and _active_voice_spec(self.desk, self.lane)[0] == "dry"
        )

        if is_dry_voice:
            sc.add_class("folded")
            sc.add_class("dry-slot")
            frame.set_size_request(28, -1)
            dot = self._power_dot(kind, False)
            dot.set_margin_top(5)
            frame.pack_start(dot, False, False, 0)
            pick = Gtk.Button()
            pick.set_name(f"chain.mic.{self.lane + 1}.voice_picker")
            pick.get_style_context().add_class("dry-pick")
            pick.set_tooltip_text("Choose a voice effect for this mic · Drag to reorder")
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.END)
            lbl = Gtk.Label(label="Dry")
            lbl.set_angle(90)
            lbl.get_style_context().add_class("fold-name")
            caret = Gtk.Label(label="▾")
            caret.get_style_context().add_class("dry-caret")
            inner.pack_start(lbl, True, True, 0)
            inner.pack_end(caret, False, False, 2)
            pick.add(inner)
            def open_dry_plugins(b):
                _popover_menu(
                    b, _plugin_menu_groups(self.desk), "dry",
                    lambda chosen: (
                        _select_voice_plugin(self.desk, self.lane, chosen, last_character=self._last_character),
                        self.rebuild(),
                    ),
                )
            pick.connect("clicked", open_dry_plugins)
            frame.pack_start(pick, True, True, 0)
            self._wire_drag_and_fold(pick, frame, index, removable=False)
            return frame

        if folded:
            frame.set_size_request(24, -1)
            dot = self._power_dot(kind, enabled)
            dot.set_margin_top(5)
            frame.pack_start(dot, False, False, 0)
            if kind == "chant" and self.lane is not None:
                self._chant_ui = dict(frame=frame, dot=dot, expanded=False)
            ev = Gtk.EventBox()
            ev.set_tooltip_text(f"{title} · Double-click to expand · Drag to reorder")
            lbl = Gtk.Label(label=title)
            lbl.set_angle(90)
            lbl.set_valign(Gtk.Align.END)
            lbl.set_margin_bottom(5)
            lbl.get_style_context().add_class("fold-name")
            ev.add(lbl)
            frame.pack_start(ev, True, True, 0)
            self._wire_drag_and_fold(ev, frame, index, removable=(kind not in ("voice", "chant")))
            return frame

        # Expanded Ableton device: title bar (amber dot + title/picker, status/reset/hover-remove)
        head_ev = Gtk.EventBox()
        head_ev.get_style_context().add_class("dev-head-ev")
        head_ev.set_tooltip_text("Double-click to fold · Drag to reorder")
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        head.get_style_context().add_class("dev-head")
        dot = self._power_dot(kind, enabled)
        head.pack_start(dot, False, False, 0)

        vkey = None
        if kind == "voice" and self.lane is not None:
            vkey, vlabel = _active_voice_spec(self.desk, self.lane)
            pick = Gtk.Button(label=f"{vlabel} ▾")
            pick.set_name(f"chain.mic.{self.lane + 1}.voice_picker")
            pick.set_tooltip_text("Switch the active voice effect on this mic")
            pick.get_style_context().add_class("dev-pick")
            def open_plugins(b):
                current = "autotune" if vkey == "autoharmony" else vkey
                def choose(chosen):
                    if chosen != "autotune" or current != "autotune":  # Keep its harmonies.
                        _select_voice_plugin(self.desk, self.lane, chosen, last_character=self._last_character)
                    self.rebuild()
                _popover_menu(b, _plugin_menu_groups(self.desk), current, choose)
            pick.connect("clicked", open_plugins)
            head.pack_start(pick, False, False, 0)
            head.pack_start(Gtk.Box(), True, True, 0)
        elif kind == "chant" and self.lane is not None:
            tl = Gtk.Label(label=title, xalign=0)
            tl.get_style_context().add_class("dev-title")
            head.pack_start(tl, False, False, 0)
            btn_808 = Gtk.Button(label="808")
            btn_808.set_can_focus(False)
            btn_808.set_name(f"chain.mic.{self.lane + 1}.causal_808")
            btn_808.get_accessible().set_name(f"{MIC_NAMES[self.lane]} Causal 808 Lyric Looper")
            btn_808.get_style_context().add_class("mini-btn")
            btn_808.set_tooltip_text(
                f"Causal 808 Lyric Looper ({MIC_NAMES[self.lane]}) — Grab & loop lyrics from this channel "
                "with distortion, decaying delay, and non-dissonant chord auto-tune"
            )
            btn_808.connect(
                "clicked",
                lambda _, l=self.lane: (
                    hasattr(self.desk, "causal_808_popup") and self.desk.causal_808_popup.open_channel(l)
                ),
            )
            head.pack_end(btn_808, False, False, 1)
            badge = Gtk.Label(xalign=1, ellipsize=Pango.EllipsizeMode.END, max_width_chars=20)
            badge.set_name(f"chain.mic.{self.lane + 1}.chant.active")
            badge.get_style_context().add_class("chant-active-badge")
            head.pack_end(badge, True, True, 0)
            self._chant_ui = dict(frame=frame, dot=dot, badge=badge, btn_808=btn_808, expanded=False)
        else:
            tl = Gtk.Label(label=title, xalign=0)
            tl.get_style_context().add_class("dev-title")
            head.pack_start(tl, True, True, 0)

        # GPU spinner / red error dot on Voice Changer header (no text or numbers!)
        if kind == "voice" and vkey == "changer":
            spinner = Gtk.Spinner()
            spinner.set_name(f"chain.mic.{self.lane + 1}.gpu_spinner")
            spinner.set_size_request(11, 11)
            spinner.set_valign(Gtk.Align.CENTER)
            spinner.set_no_show_all(True)
            err = Gtk.EventBox(valign=Gtk.Align.CENTER)
            err.set_name(f"chain.mic.{self.lane + 1}.gpu_error")
            err.set_no_show_all(True)
            err_dot = Gtk.Box()
            err_dot.set_size_request(8, 8)
            err_dot.get_style_context().add_class("gpu-err-dot")
            err.add(err_dot)
            err_dot.show()
            head.pack_end(err, False, False, 1)
            head.pack_end(spinner, False, False, 1)
            self._gpu_spinner = spinner
            self._gpu_err = err
            self._gpu_state = None

        # Subtle hover-only × remove button on removable devices (pack_end first so it's rightmost)
        if kind not in ("voice", "chant"):
            rm = Gtk.Button(label="×")
            rm.set_can_focus(False)
            rm.set_name(f"chain.{prefix}.{kind}.remove")
            rm.get_accessible().set_name(f"Remove {title}")
            rm.set_tooltip_text(f"Remove {title} from this channel chain")
            rm.get_style_context().add_class("dev-close")
            rm.connect("clicked", lambda _, idx=index: GLib.idle_add(lambda i=idx: (self._remove_device(i), False)[1]))
            head.pack_end(rm, False, False, 0)

        # Reset button on calibrated dynamics (Gate/Comp/Limiter/Ceiling) and TAL Vocoder (NOT Classic Vocoder!)
        if kind in ("gate", "comp", "limiter", "ceiling"):
            rst = Gtk.Button(label="↺")
            rst.set_can_focus(False)
            rst.set_name(f"chain.{prefix}.{kind}.reset")
            rst.get_accessible().set_name(f"Reset {title}")
            rst.set_tooltip_text("Reset to calibrated defaults")
            rst.get_style_context().add_class("dev-icon-btn")
            rst.connect("clicked", lambda _, k=kind: (self.desk.reset_mic_dynamics(self.lane, k), self.rebuild()))
            head.pack_end(rst, False, False, 0)
        elif kind == "instruments" and hasattr(self.desk, "instruments"):
            rst = Gtk.Button(label="↺")
            rst.set_can_focus(False)
            rst.set_name(f"chain.{prefix}.instruments.reset")
            rst.get_accessible().set_name("Unmute all instruments")
            rst.set_tooltip_text("Unmute all backing instruments")
            rst.get_style_context().add_class("dev-icon-btn")
            rst.connect("clicked", lambda _: (self.desk.instruments.unmute_all(), GLib.idle_add(self._safe_rebuild)))
            head.pack_end(rst, False, False, 0)
        elif kind == "drums" and hasattr(self.desk, "drums"):
            rst = Gtk.Button(label="↺")
            rst.set_can_focus(False)
            rst.set_name(f"chain.{prefix}.drums.reset")
            rst.get_accessible().set_name("Reset Studio Drums")
            rst.set_tooltip_text("Reset Studio Drums to calibrated defaults")
            rst.get_style_context().add_class("dev-icon-btn")
            rst.connect("clicked", lambda _: (self.desk.drums.reset(), GLib.idle_add(self._safe_rebuild)))
            head.pack_end(rst, False, False, 0)
        elif kind == "voice" and vkey == "tal":
            rst = Gtk.Button(label="↺")
            rst.set_can_focus(False)
            rst.set_name(f"chain.{prefix}.tal.reset")
            rst.get_accessible().set_name("Reset TAL Vocoder")
            rst.set_tooltip_text("Reset TAL Vocoder and EQ")
            rst.get_style_context().add_class("dev-icon-btn")
            rst.connect("clicked", lambda _: (self.desk.tal_panels[self.lane].reset_section(False), self.rebuild()))
            head.pack_end(rst, False, False, 0)

        head_ev.add(head)
        self._wire_drag_and_fold(head_ev, frame, index, removable=(kind not in ("voice", "chant")))
        frame.pack_start(head_ev, False, False, 0)
        frame.pack_start(self._build_device_body(kind), True, True, 0)
        return frame

    def sync_chant_state(self, *, scroll_active=True):
        """Update the Chant device widgets in place without rebuilding the whole chain."""
        if self.lane is None or self._chant_ui is None or not hasattr(self.desk, "chant_choice"):
            return
        ui = self._chant_ui
        cc = self.desk.chant_choice
        i = self.lane
        st = cc.lanes[i]
        if ui.get("expanded"):
            sig = (tuple(cc.arrangement_options(i)), tuple(e["id"] for e in cc.library_entries()))
            if sig != ui.get("signature"):
                self.rebuild()
                return
        enabled = cc.is_enabled(i)
        if "btn_808" in ui:
            from causal_808_popup import channel_has_lyrics
            ui["btn_808"].set_visible(channel_has_lyrics(self.desk, i))
        self._syncing_chant = True
        try:
            ui["dot"].set_active(enabled)
            sc = ui["frame"].get_style_context()
            if enabled:
                sc.remove_class("bypassed")
            else:
                sc.add_class("bypassed")
            if not ui.get("expanded"):
                return
            badge = ui["badge"]
            badge.set_text("" if not enabled else cc.active_label(i))
            badge.set_tooltip_text(cc.active_tooltip(i))

            active_btn = None
            for btn, mode, cid, _ in ui["rows"]:
                is_cur = (st.mode == mode and (mode == "off" or st.chant_id == cid))
                bsc = btn.get_style_context()
                if is_cur:
                    bsc.add_class("current")
                    active_btn = btn
                else:
                    bsc.remove_class("current")

            eff_bars = cc.effective_bars(i)
            for val, btn in ui["bar_btns"].items():
                if val == "full" or eff_bars == "full":
                    active = (val == eff_bars)
                else:
                    active = abs(float(val) - float(eff_bars)) < 1e-4
                btn.set_active(active)

            eff_speed = cc.effective_speed(i)
            for val, btn in ui["spd_btns"].items():
                btn.set_active(abs(float(val) - float(eff_speed)) < 1e-4)

            parts = tuple(cc.available_parts(i))
            part_col = ui["part_col"]
            part_box = ui["part_box"]
            if len(parts) > 1:
                if parts != ui.get("part_sig"):
                    for child in part_box.get_children():
                        child.destroy()
                    p_btns = {}
                    for pid, plbl in parts:
                        btn = Gtk.ToggleButton(label=plbl)
                        btn.set_can_focus(False)
                        btn.set_name(f"chain.mic.{i + 1}.chant.part.{pid}")
                        btn.get_style_context().add_class("chant-pill")
                        btn.set_tooltip_text(f"Sing {plbl} part")

                        def on_part_click(b, p=pid):
                            if self._syncing_chant:
                                return
                            if not b.get_active():
                                self._syncing_chant = True
                                try:
                                    b.set_active(True)
                                finally:
                                    self._syncing_chant = False
                                return
                            cc.set_part(i, p)

                        btn.connect("toggled", on_part_click)
                        part_box.pack_start(btn, False, False, 0)
                        btn.show()
                        p_btns[pid] = btn
                    ui["part_btns"] = p_btns
                    ui["part_sig"] = parts
                eff_part = cc.effective_part(i)
                for pid, btn in ui["part_btns"].items():
                    btn.set_active(pid == eff_part)
                part_col.show()
            else:
                part_col.hide()
        finally:
            self._syncing_chant = False

        cur_key = (st.mode, st.chant_id)
        if scroll_active and active_btn is not None and cur_key != ui.get("last_active"):
            ui["last_active"] = cur_key
            GLib.idle_add(_scroll_row_into_view, ui["scroll"], ui["list_box"], active_btn)

    def rebuild(self, *, force=False):
        if not force and (getattr(self.desk, "current_screen", "audio") != "audio"
                          or getattr(self.desk, "_defer_chain_rebuilds", 0) > 0):
            self._dirty = True
            return
        self._dirty = False
        for child in self.strip.get_children():
            child.destroy()
        self.dials.clear()
        self.tal_eq = None
        self.auto_level = None
        self._gpu_spinner = None
        self._gpu_err = None
        self._gpu_state = None
        self._chant_ui = None

        for idx, dev in enumerate(self.devices):
            voice = self.lane is not None and dev["kind"] == "voice"
            tal = voice and _active_voice_spec(self.desk, self.lane)[0] == "tal"
            if tal and self.desk.tal_panels[self.lane].params:
                self.strip.pack_start(self._synth_device(), False, False, 0)
            self.strip.pack_start(self._build_device_widget(idx, dev), False, False, 0)
            if voice and self.desk.note_panels[self.lane].song:
                self.strip.pack_start(self._envelope_device(tal), False, False, 0)

        add_btn = Gtk.Button(label="+")
        prefix = "backing" if self.lane is None else f"mic.{self.lane + 1}"
        add_btn.set_name(f"chain.{prefix}.add")
        add_btn.set_size_request(24, -1)
        add_btn.set_tooltip_text("Add an effect device to this channel chain")
        add_btn.get_style_context().add_class("chain-add")
        device_tips = {
            "instruments": "Mute or unmute individual backing instrument stems",
            "filter": "Sweep a DJ low-pass or high-pass filter across the backing",
            "eq3": "Boost or cut backing lows, mids, and highs",
            "drums": "Layer Studio Merge 707/808/909 drum triggers over the backing",
            "ceiling": "Limit peak output volume to prevent clipping",
            "gate": "Silence quiet room bleed below the threshold",
            "comp": "Even out loud and quiet singing with auto-leveling",
            "pulse": "Add rhythmic beat-synced volume pulsing",
            "delay": "Add tempo-synced echo repeats",
            "reverb": "Place this singer in a reverberant space",
            "limiter": "Cap peak volume on this mic before the fader",
            "drive": "Add warm vocal overdrive and saturation",
            "throat": "Lengthen or shorten the singer's throat without moving the note",
            "double": "Thicken the voice with a subtle stereo doubler",
            "flange": "Add sweeping metallic flanger modulation",
            "pan": "Position this mic across the stereo field",
        }
        pool = (
            [(k, DEVICE_LABELS[k], "", device_tips[k]) for k in ("instruments", "filter", "eq3", "drums", "ceiling")]
            if self.lane is None else
            [(k, DEVICE_LABELS[k], "", device_tips[k])
             for k in ("gate", "comp", "pulse", "delay", "reverb", "limiter", *MIC_EFFECT_KNOBS)]
        )
        add_btn.connect("clicked", lambda b: _popover_menu(b, [pool], None, lambda k: GLib.idle_add(lambda kind=k: (self._add_device(kind), False)[1])))
        self.strip.pack_start(add_btn, False, False, 0)
        if self.lane is None:
            spacer = Gtk.Box()
            spacer.get_style_context().add_class("chain-strip")
            spacer.set_size_request(self._corner_pad, 1)
            self._corner_spacer = spacer
            self.strip.pack_start(spacer, False, False, 0)
        else:
            self._corner_spacer = None
        self.strip.show_all()
        self.sync_chant_state(scroll_active=False)
        self.sync_gpu_status()


class AudioChainsView(Gtk.Box):
    """Equal rows: a device chain each for Backing and the four mics, and the singers' screen."""

    def __init__(self, desk):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=1, homogeneous=True)
        self.desk = desk
        self.get_style_context().add_class("chains-stack")
        self.backing_chain = ChannelChain(desk, "backing", None)
        self.mic_chains = [ChannelChain(desk, f"mic.{i + 1}", i) for i in range(4)]
        self.chains = [self.backing_chain, *self.mic_chains]
        for chain in self.chains:
            self.pack_start(chain, True, True, 0)
        # The sound is above and the picture is here: what it looks like, and what the crowd shouts over it.
        picture = Gtk.Box(spacing=6)
        picture.get_style_context().add_class("chain-strip")
        self.main_screen, self.crowd_chain = MainScreen(desk), CrowdChain(desk)
        picture.pack_start(self.main_screen, False, False, 0)
        picture.pack_start(self.crowd_chain, False, False, 0)
        self.pack_start(picture, True, True, 0)

    def refresh(self):
        for chain in self.chains:
            chain.rebuild()

    def flush_dirty(self):
        for chain in self.chains:
            if getattr(chain, "_dirty", False):
                chain.rebuild(force=True)

    def sync_gpu_status(self):
        for chain in self.mic_chains:
            chain.sync_gpu_status()

    def sync_levels(self):
        for chain in self.mic_chains:
            chain.sync_level()
