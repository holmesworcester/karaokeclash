"""Ableton-style horizontal scrollable, drag-reorderable audio device chains."""
import math

from gi.repository import Gdk, GLib, GObject, Gtk

from audio import VOICES
from audience import MIC_NAMES
from chord_controls import SOUNDS as CHORD_SOUNDS
from dial import Dial
from dj_controls import DJ_CONTROLS
from mic_mix import COMPRESSOR_FIELDS
from performance_controls import COMP
from song_voice_presets import LIVE_VOICES, SOUNDS as SONG_VOICE_SOUNDS
from tal_pad import TalPad
from vocoder_controls import VOCODER_PARAMS, VOCODER_PRESETS

CHAIN_TARGET = Gtk.TargetEntry.new(
    "application/x-karaoke-chain-device", Gtk.TargetFlags.SAME_APP, 7
)

VOCODER_HOLD = -1
TUNELET = -2
TAL_VOCODER = -3
CHORD_TUNE = -4
PITCH_SHIFT = -5
RUBBER_CHORD = -6

CHORD_ENGINE_CHOICES = (
    (RUBBER_CHORD, "Rubber Band"),
    (CHORD_TUNE, "Chorale"),
    (TUNELET, "Tunelet"),
)

DEFAULT_BACKING_CHAIN = [
    {"kind": "filter", "folded": False},
    {"kind": "eq3", "folded": False},
    {"kind": "ceiling", "folded": False},
]

DEFAULT_MIC_CHAIN = [
    {"kind": "gate", "folded": True},
    {"kind": "comp", "folded": True},
    {"kind": "voice", "folded": False},
    {"kind": "reverb", "folded": True},
    {"kind": "limiter", "folded": True},
]

DEVICE_LABELS = {
    "filter": "Filter",
    "eq3": "EQ Three",
    "ceiling": "Ceiling",
    "gate": "Gate",
    "comp": "Comp",
    "voice": "Voice",
    "pulse": "Pulse",
    "delay": "Delay",
    "reverb": "Reverb",
    "limiter": "Limiter",
}


def mirror_dial(desk, origin, caption, *, unit=None, formatter=None, default=None):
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
        step=step, formatter=d_fmt,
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

    cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0, valign=Gtk.Align.CENTER)
    lbl = Gtk.Label(label=caption)
    lbl.get_style_context().add_class("knob-cap")
    cell.pack_start(lbl, False, False, 0)
    cell.pack_start(dial, False, False, 0)
    return cell, dial


def _active_voice_spec(desk, lane):
    """Return (kind_key, label) for the mutually exclusive voice plugin on a mic lane."""
    s = desk.strips[lane]
    v = s["voice"]
    if v == 0:
        mode = s.get("vocal_mode", "off")
        if mode == "autoharmony":
            return "autoharmony", "Autoharmony"
        if mode == "autotune":
            return "autotune", "Autotune"
        return "dry", "Dry"
    if v in (1, VOCODER_HOLD):
        return "clear", "Classic Vocoder"
    if v == TAL_VOCODER:
        return "tal", "TAL Vocoder"
    if v in (RUBBER_CHORD, CHORD_TUNE, TUNELET):
        return "chord", "Chord Tune"
    if v == PITCH_SHIFT:
        return "pitch", "Pitch Shift"
    if v in LIVE_VOICES:
        return f"song:{v}", SONG_VOICE_SOUNDS[LIVE_VOICES[v]].label
    if 0 <= v < len(VOICES):
        return f"char:{v}", VOICES[v]
    return "dry", "Dry"


def _select_voice_plugin(desk, lane, choice_key):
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
        desk.vocal_modes[lane].set_active_id("off")
        desk.voice(lane, 1)
    elif choice_key == "tal":
        desk.vocal_modes[lane].set_active_id("off")
        desk.voice(lane, TAL_VOCODER)
    elif choice_key == "chord":
        desk.vocal_modes[lane].set_active_id("off")
        cur = desk.strips[lane]["voice"]
        target = cur if cur in (RUBBER_CHORD, CHORD_TUNE, TUNELET) else RUBBER_CHORD
        desk.voice(lane, target)
    elif choice_key == "pitch":
        desk.vocal_modes[lane].set_active_id("off")
        desk.voice(lane, PITCH_SHIFT)
    elif choice_key.startswith("song:"):
        desk.vocal_modes[lane].set_active_id("off")
        desk.voice(lane, int(choice_key.split(":", 1)[1]))
    elif choice_key.startswith("char:"):
        desk.vocal_modes[lane].set_active_id("off")
        desk.voice(lane, int(choice_key.split(":", 1)[1]))


def _plugin_menu_groups(desk):
    primary = [
        ("autoharmony", "Autoharmony", "Tunelet / Rubber Band"),
        ("autotune", "Autotune", "Tunelet / Rubber Band"),
        ("clear", "Classic Vocoder", "ClearVoice"),
        ("tal", "TAL Vocoder", "VST3"),
        ("chord", "Chord Tune", "Rubber Band / Chorale / Tunelet"),
        ("pitch", "Pitch Shift", "Rubber Band"),
    ]
    curated = [
        (f"song:{vid}", SONG_VOICE_SOUNDS[key].label, SONG_VOICE_SOUNDS[key].engine)
        for vid, key in LIVE_VOICES.items()
    ]
    others = [("dry", "Dry", "")] + [
        (f"char:{vid}", VOICES[vid], "GPU") for vid in range(2, len(VOICES))
    ]
    return primary, curated, others


def _popover_menu(anchor, sections, active_key, on_choose):
    pop = Gtk.Popover.new(anchor)
    pop.get_style_context().add_class("chain-pop")
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.set_propagate_natural_height(True)
    scroll.set_max_content_height(360)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, margin=3)
    scroll.add(box)
    pop.add(scroll)

    for s_idx, items in enumerate(sections):
        if s_idx > 0 and items:
            box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
        for key, label, sub in items:
            btn = Gtk.Button()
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
    pop.popup()
    return pop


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
        self.devices = self._load_chain_state()
        self.dials = {}
        self._drag_index = None
        self.rebuild()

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
                if self.lane is not None and not any(d["kind"] == "voice" for d in valid):
                    valid.append({"kind": "voice", "folded": False})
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
            if kind == "filter":
                return self._saved_values.get("filter_on", True)
            if kind == "eq3":
                return self._saved_values.get("eq3_on", True)
            if kind == "ceiling":
                return self._saved_values.get("ceiling_on", True)
            return True
        i = self.lane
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
        return True

    def _set_device_enabled(self, kind, on):
        d = self.desk
        if self.lane is None:
            if kind == "filter":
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
            elif kind == "ceiling":
                self._saved_values["ceiling_on"] = on
                if on:
                    d.ceiling.set_value(self._saved_values.get("ceiling", -6))
                else:
                    self._saved_values["ceiling"] = d.ceiling.get_value()
                    d.ceiling.set_value(-1)
            return

        i = self.lane
        if kind == "gate":
            w = d.dynamics_controls[i]["gate_db"]
            if on:
                w.set_value(self._saved_values.get("gate_db", -68))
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
                _select_voice_plugin(d, i, target)
            else:
                if cur_key != "dry":
                    self._last_voice = cur_key
                _select_voice_plugin(d, i, "dry")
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
                w.set_value(self._saved_values.get("limiter_db", -1))
            else:
                if w.get_value() < -0.5:
                    self._saved_values["limiter_db"] = w.get_value()
                w.set_value(0)
        elif kind == "pulse":
            d.lane_controls[i]["pulse_enabled"].set_active(on)
        elif kind == "delay":
            d.lane_controls[i]["delay_enabled"].set_active(on)

    def _toggle_fold(self, index):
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
        if self.devices[index]["kind"] == "voice":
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
            if event.button == 3 and removable:
                _popover_menu(
                    handle,
                    [[("fold", "Expand" if self.devices[index]["folded"] else "Fold", ""),
                      ("remove", "Remove device", "")]],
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
            after = x > w.get_allocated_width() / 2
            self._reorder(int(idx_s), index, after=after)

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
        dot.get_accessible().set_name(f"{DEVICE_LABELS.get(kind, kind)} power")
        dot.set_tooltip_text("Bypass / enable")
        def toggled(btn):
            self._set_device_enabled(kind, btn.get_active())
            GLib.idle_add(self._safe_rebuild)
        dot.connect("toggled", toggled)
        return dot

    def _safe_rebuild(self):
        if not self.desk.closed:
            self.rebuild()
        return False

    def _build_device_body(self, kind):
        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, valign=Gtk.Align.CENTER)
        body.get_style_context().add_class("dev-body")
        d = self.desk

        def add_knob(origin, caption, **kw):
            cell, dial = mirror_dial(d, origin, caption, **kw)
            key = origin.get_name()
            if key:
                self.dials[key] = dial
            body.pack_start(cell, False, False, 0)
            return dial

        if self.lane is None:
            if kind == "filter":
                add_knob(d.dj.controls["dj.filter"], "Cutoff")
            elif kind == "eq3":
                for key, label, *_ in DJ_CONTROLS[1:]:
                    add_knob(d.dj.controls[key], label)
            elif kind == "ceiling":
                add_knob(d.ceiling, "Ceiling")
            return body

        i = self.lane
        lc = d.lane_controls[i]
        if kind == "gate":
            add_knob(d.dynamics_controls[i]["gate_db"], "Threshold", formatter=_format_db_off(-80))
        elif kind == "comp":
            comp = d.compressor_controls[i]
            labels = ("Threshold", "Ratio", "Attack", "Release", "Max Lift", "Floor")
            for (field, _), lbl in zip(COMPRESSOR_FIELDS, labels):
                add_knob(comp[field], lbl)
        elif kind == "reverb":
            add_knob(lc["reverb"], "Dry/Wet")
        elif kind == "limiter":
            add_knob(d.dynamics_controls[i]["limiter_db"], "Ceiling", formatter=_format_db_off(0))
        elif kind == "pulse":
            for lbl, dial in lc["pulse_dials"]:
                add_knob(dial, lbl)
        elif kind == "delay":
            for lbl, dial in lc["delay_dials"]:
                add_knob(dial, lbl)
        elif kind == "voice":
            self._populate_voice_body(body, add_knob)
        return body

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
            eng_btn.get_style_context().add_class("mini-btn")
            eng_btn.connect("clicked", lambda b: _popover_menu(
                b, [[("tunelet", "Tunelet", ""), ("rubberband", "Rubber Band", "")]],
                eng.get_active_id(),
                lambda k: (eng.set_active_id(k), self.rebuild()),
            ))
            col.pack_start(eng_btn, False, False, 0)
            add_knob(lc["retune_ms"], "Retune")
            if vkey == "autoharmony":
                hm = d.harmony_mixes[i].dials
                add_knob(hm["harmony_level_db"], "Harmony", formatter=_format_harmony_db, default=0)
                add_knob(hm["harmony_pan"], "Pan", formatter=_format_pan, default=0)
                add_knob(hm["harmony_width"], "Spread", unit="%", default=0)

        elif vkey == "clear":
            col = opts_col()
            cur_preset = vocoder.preset.get_active_id() or "Balanced"
            p_btn = Gtk.Button(label=f"{cur_preset} ▾")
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
            if tal.params and not tal.sliders:
                tal.build()
            col = opts_col()
            pair = Gtk.Box(spacing=2)
            by_name = {tal.params[j].name: dial for j, dial in tal.sliders.items()}
            if b"polymode" in by_name:
                poly_dial = by_name[b"polymode"]
                is_poly = poly_dial.get_value() >= 0.5
                poly_btn = Gtk.Button(label="Poly" if is_poly else "Mono")
                poly_btn.get_style_context().add_class("mini-btn")
                poly_btn.connect("clicked", lambda _: (
                    poly_dial.set_value(0.0 if poly_dial.get_value() >= 0.5 else 1.0),
                    self.rebuild(),
                ))
                pair.pack_start(poly_btn, True, True, 0)
            vst_btn = Gtk.Button(label="VST")
            vst_btn.get_style_context().add_class("mini-btn")
            vst_btn.set_tooltip_text("Open full TAL VST3 parameters")
            vst_btn.connect("clicked", lambda _: d.mic_setups[i].present())
            pair.pack_start(vst_btn, True, True, 0)
            col.pack_start(pair, False, False, 0)

            if all(k in by_name for k in (b"pulsevolume", b"noisevolume", b"harmonics")):
                pad = TalPad(MIC_NAMES[i])
                pad.bind(by_name, vocoder)
                pad.set_no_show_all(False)
                pad.show()
                body.pack_start(pad, False, False, 2)
            add_knob(vocoder.controls[0], "Wet")
            add_knob(vocoder.source, "Source")
            for pname, lbl in ((b"esserintensity", "Ess"), (b"enveloperelease", "Release"), (b"chorus", "Chorus")):
                if pname in by_name:
                    add_knob(by_name[pname], lbl)
            add_knob(vocoder.controls[7], "Glide")
            add_knob(vocoder.width, "Width")

        elif vkey == "chord":
            col = opts_col()
            cur_v = d.strips[i]["voice"]
            eng_lbl = dict(CHORD_ENGINE_CHOICES).get(cur_v, "Rubber Band")
            eng_btn = Gtk.Button(label=f"{eng_lbl} ▾")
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
            fbtn.set_active(keep)
            fbtn.get_style_context().add_class("mini-btn")
            fbtn.connect("toggled", lambda b: (
                lc["preserve_formants"].set_active(b.get_active()),
                b.set_label("Keep" if b.get_active() else "Shift"),
            ))
            fbox.pack_start(flbl, False, False, 0)
            fbox.pack_start(fbtn, False, False, 0)
            body.pack_start(fbox, False, False, 0)

        elif vkey == "dry":
            lbl = Gtk.Label(label="Dry")
            lbl.get_style_context().add_class("dim-label")
            body.pack_start(lbl, False, False, 4)

        else:
            hear_btn = Gtk.Button(label="Hear")
            hear_btn.get_style_context().add_class("mini-btn")
            hear_btn.connect("clicked", lambda _: d.audition(i))
            body.pack_start(hear_btn, False, False, 0)
            add_knob(vocoder.width, "Width")

    def _build_device_widget(self, index, dev):
        kind = dev["kind"]
        folded = dev["folded"]
        enabled = self._device_enabled(kind)
        title = _active_voice_spec(self.desk, self.lane)[1] if (kind == "voice" and self.lane is not None) else DEVICE_LABELS[kind]

        frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        sc = frame.get_style_context()
        sc.add_class("chain-dev")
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
            pick.set_tooltip_text("Choose voice plugin · Drag to reorder")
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
                    lambda chosen: (_select_voice_plugin(self.desk, self.lane, chosen), self.rebuild()),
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
            ev = Gtk.EventBox()
            ev.set_tooltip_text(f"{title} · Double-click to expand · Drag to reorder")
            lbl = Gtk.Label(label=title)
            lbl.set_angle(90)
            lbl.set_valign(Gtk.Align.END)
            lbl.set_margin_bottom(5)
            lbl.get_style_context().add_class("fold-name")
            ev.add(lbl)
            frame.pack_start(ev, True, True, 0)
            self._wire_drag_and_fold(ev, frame, index, removable=(kind != "voice"))
            return frame

        # Expanded Ableton device: title bar (amber dot + title/picker, double-click to fold, drag to reorder)
        head_ev = Gtk.EventBox()
        head_ev.get_style_context().add_class("dev-head-ev")
        head_ev.set_tooltip_text("Double-click to fold · Drag to reorder")
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        head.get_style_context().add_class("dev-head")
        head.pack_start(self._power_dot(kind, enabled), False, False, 0)

        if kind == "voice" and self.lane is not None:
            vkey, vlabel = _active_voice_spec(self.desk, self.lane)
            pick = Gtk.Button(label=f"{vlabel} ▾")
            pick.set_name(f"chain.mic.{self.lane + 1}.voice_picker")
            pick.get_style_context().add_class("dev-pick")
            def open_plugins(b):
                _popover_menu(
                    b, _plugin_menu_groups(self.desk), vkey,
                    lambda chosen: (_select_voice_plugin(self.desk, self.lane, chosen), self.rebuild()),
                )
            pick.connect("clicked", open_plugins)
            head.pack_start(pick, False, False, 0)
            spacer = Gtk.Box()
            head.pack_start(spacer, True, True, 0)
        else:
            tl = Gtk.Label(label=title, xalign=0)
            tl.get_style_context().add_class("dev-title")
            head.pack_start(tl, True, True, 0)

        head_ev.add(head)
        self._wire_drag_and_fold(head_ev, frame, index, removable=(kind != "voice"))
        frame.pack_start(head_ev, False, False, 0)
        frame.pack_start(self._build_device_body(kind), True, True, 0)
        return frame

    def rebuild(self):
        for child in self.strip.get_children():
            child.destroy()
        self.dials.clear()

        for idx, dev in enumerate(self.devices):
            self.strip.pack_start(self._build_device_widget(idx, dev), False, False, 0)

        add_btn = Gtk.Button(label="+")
        prefix = "backing" if self.lane is None else f"mic.{self.lane + 1}"
        add_btn.set_name(f"chain.{prefix}.add")
        add_btn.set_size_request(24, -1)
        add_btn.set_tooltip_text("Add device")
        add_btn.get_style_context().add_class("chain-add")
        pool = (
            [("filter", "Filter", ""), ("eq3", "EQ Three", ""), ("ceiling", "Ceiling", "")]
            if self.lane is None else
            [("gate", "Gate", ""), ("comp", "Comp", ""), ("pulse", "Pulse", ""),
             ("delay", "Delay", ""), ("reverb", "Reverb", ""), ("limiter", "Limiter", "")]
        )
        add_btn.connect("clicked", lambda b: _popover_menu(b, [pool], None, self._add_device))
        self.strip.pack_start(add_btn, False, False, 0)
        self.strip.show_all()


class AudioChainsView(Gtk.Box):
    """Five equal-height horizontal device chains (Backing + 4 Mics)."""

    def __init__(self, desk):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=1, homogeneous=True)
        self.desk = desk
        self.get_style_context().add_class("chains-stack")
        self.backing_chain = ChannelChain(desk, "backing", None)
        self.mic_chains = [ChannelChain(desk, f"mic.{i + 1}", i) for i in range(4)]
        self.chains = [self.backing_chain, *self.mic_chains]
        for chain in self.chains:
            self.pack_start(chain, True, True, 0)

    def refresh(self):
        for chain in self.chains:
            chain.rebuild()
