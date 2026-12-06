"""Expose the version's controls through their actual GTK adjustments and MIDI targets."""
from copy import deepcopy
from gi.repository import Gtk
from dial import Dial
from performance_controls import CONTROLS


class VersionRack(Gtk.FlowBox):
    def __init__(self, desk):
        super().__init__(selection_mode=Gtk.SelectionMode.NONE, homogeneous=False,
                         max_children_per_line=16, min_children_per_line=1)
        self.desk = desk
        self.set_no_show_all(True)
        self.scope = None
        self.active = {}
        self.proxies = []

    def capture(self):
        if self.scope is not None:
            self.desk.session["version_sounds"][self.scope] = {
                key: w.get_value() for key, w in self.active.items()
            }

    def select(self, scope=None, rows=()):
        d = self.desk
        self.capture()
        maps = d.midi_map.maps
        maps.use_version()
        originals = d.session.pop("version_room_values", {})
        for key in sorted(originals, key=lambda k: not k.startswith("mic.all.")):
            value = originals[key]
            if key in maps.controls:
                maps.controls[key].w.set_value(value)
        for child in self.get_children():
            child.destroy()
        self.proxies.clear()
        self.scope = scope
        self.active = {}
        if scope is None:
            self.hide()
            d.midi_map.select(None)
            return
        # Keep individual compressor settings intact when the linked control was mixed.
        targets = {k: maps.controls[k].w for k in CONTROLS if k in maps.controls
                   and not k.startswith("mic.all.")}
        for row in rows:
            key = row["id"]
            if key in maps.controls:
                targets[key] = maps.controls[key].w
        baseline = {k: w.get_value() for k,w in targets.items()}
        d.session["version_room_values"] = baseline
        saved = d.session.setdefault("version_sounds", {}).get(scope, {})
        authored = {row["id"]:row for row in rows}
        for key, w in targets.items():
            if key not in authored and key in saved:
                w.set_value(saved[key])
        for key, row in authored.items():
            if key in targets:
                targets[key].set_value(row["value"])
        self.active = targets
        banks = d.session.setdefault("version_midi", {})
        if scope not in banks:
            banks[scope] = {k:deepcopy(v) for k,v in maps.room.items() if k in targets}
            for key, row in authored.items():
                if row.get("mapping"):
                    banks[scope][key] = deepcopy(row["mapping"])
        maps.use_version(banks[scope], targets)
        d.midi_map.select(None)
        d.midi_map.start()
        for key, row in authored.items():
            w = targets.get(key)
            if w is None:
                continue
            title, lo, hi, neutral = CONTROLS[key]
            column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            column.add(Gtk.Label(label=title))
            proxy = Dial(title, lo, hi, row["value"], neutral, w.unit, formatter=w.formatter)
            proxy.set_adjustment(w.get_adjustment())
            proxy.connect("value-changed", lambda _, origin=w: origin.queue_draw())
            proxy.set_tooltip_text(title + " · Song version")
            gesture = Gtk.GestureMultiPress.new(proxy)
            gesture.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            def select(g, n, x, y, target=key):
                if maps.learning:
                    g.set_state(Gtk.EventSequenceState.CLAIMED)
                    d.midi_map.select(target)
            gesture.connect("pressed", select)
            proxy.connect_after("draw", lambda widget, cr, k=key: d.midi_map.draw(widget, cr, k))
            self.proxies.append(gesture)
            column.add(proxy)
            self.add(column)
            column.get_parent().show_all()
        self.set_visible(bool(rows))
