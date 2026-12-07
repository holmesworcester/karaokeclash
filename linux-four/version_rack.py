"""Show the playing take's knobs with the original desk and MIDI adjustments."""
from copy import deepcopy

from gi.repository import GLib, GObject, Gtk, Pango

from dial import Dial
from performance_controls import COMP, CONTROLS


VOICE_KNOBS = ("reverb", *("compressor." + k for k, *_ in COMP))
DEFAULT_ROWS = (
    ("Backing track", ("dj.filter", "dj.eq.low", "dj.eq.mid", "dj.eq.high")),
    ("Lead mic", tuple("mic.4." + k for k in VOICE_KNOBS)),
    ("Backing mics", tuple("mic.backing." + k for k in VOICE_KNOBS)),
)


def independent(key):
    # Linked values are derived from the individual dials, which may differ.
    return not key.startswith(("mic.all.", "mic.backing."))


class VersionRack(Gtk.Grid):
    def __init__(self, desk):
        super().__init__(column_homogeneous=True, column_spacing=5, row_spacing=12)
        self.desk = desk
        self.scope = None
        self.active = {}
        self.visible_dials = {}
        self.groups = []
        self.columns = 7
        self.reflow_source = 0
        self.set_hexpand(True)
        self.set_valign(Gtk.Align.START)
        desk.window.connect("size-allocate", self.resize_columns)

    def resize_columns(self, _, size):
        # The master dials and the narrow role column occupy the start of the
        # bank. Keep the six or seven most-used dials together on a laptop.
        columns = max(1, min(7, (size.width - 120) // 84 - 1))
        if columns != self.columns:
            self.columns = columns
            if not self.reflow_source:
                self.reflow_source = GLib.idle_add(self.reflow_after_allocation)

    def reflow_after_allocation(self):
        self.reflow_source = 0
        if self.get_parent() is not None:
            self.arrange_cells()
        return False

    def arrange_cells(self):
        def place(child, x, y, span=1):
            if child.get_parent() is None:
                self.attach(child, x, y, span, 1)
            else:
                self.child_set_property(child, "left-attach", x)
                self.child_set_property(child, "top-attach", y)
                self.child_set_property(child, "width", span)
        row = 0
        for label, cells in self.groups:
            place(label, 0, row)
            for index, cell in enumerate(cells):
                dy, dx = divmod(index, self.columns)
                place(cell, dx + 1, row + dy)
            row += max(1, (len(cells) + self.columns - 1) // self.columns)
        if self.groups:
            # Preserve the ordinary knob width when a take only authors one
            # or two controls. This zero-height row spans the entire bank.
            place(self.spacer, 0, row, self.columns + 1)

    def capture(self):
        if self.scope is not None:
            self.desk.session["version_sounds"][self.scope] = {
                key: w.get_value() for key, w in self.active.items() if independent(key)
            }

    def select(self, scope=None, rows=(), *, title="", backing_mics=(1, 2, 3)):
        d = self.desk
        maps = d.midi_map.maps
        maps.use_version()  # Release any held MIDI notes against their old bank.
        self.capture()
        targets = {key: maps.controls[key].w for key in CONTROLS if key in maps.controls}
        originals = d.session.pop("version_room_values", {})
        for key, value in originals.items():
            if key in targets and independent(key):
                targets[key].set_value(value)

        d.mic_mix.set_backing_mics(backing_mics)
        self.scope = scope
        self.active = targets
        authored = {row["id"]: row for row in rows if row["id"] in targets}
        if scope is not None:
            baseline = {k: w.get_value() for k, w in targets.items() if independent(k)}
            d.session["version_room_values"] = baseline
            saved = d.session.setdefault("version_sounds", {}).get(scope, {})
            for key, value in saved.items():
                if key in baseline and key not in authored:
                    targets[key].set_value(value)
            for key, row in authored.items():
                targets[key].set_value(row["value"])
            banks = d.session.setdefault("version_midi", {})
            if scope not in banks:
                eligible = authored or targets
                banks[scope] = {k: deepcopy(v) for k, v in maps.room.items() if k in eligible}
                for key, row in authored.items():
                    if row.get("mapping"):
                        banks[scope][key] = deepcopy(row["mapping"])
            maps.use_version(banks[scope], targets)

        d.midi_map.select(None)
        d.midi_map.start()
        groups = [(title, tuple(authored))] if authored else DEFAULT_ROWS
        self.show_controls(groups, bool(authored))

    def show_controls(self, groups, authored):
        for child in self.get_children():
            child.destroy()
        self.groups.clear()
        self.visible_dials.clear()
        self.spacer = Gtk.Box()
        for group, keys in groups:
            label = Gtk.Label(label=group, xalign=0, max_width_chars=12, ellipsize=Pango.EllipsizeMode.END)
            label.set_tooltip_text(group)
            cells = [self.make_dial(key, authored) for key in keys if key in self.active]
            self.groups.append((label, cells))
        self.arrange_cells()
        self.show_all()

    def make_dial(self, key, authored):
        origin = self.active[key]
        caption, lo, hi, neutral = CONTROLS[key]
        if not authored:
            caption = caption.split(" · ")[-1].removesuffix(" dB").removesuffix(" ms")
        elif caption.startswith("Mic 4 · "):
            caption = caption.replace("Mic 4 · ", "Lead · ", 1)
        cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        label = Gtk.Label(label=caption, ellipsize=Pango.EllipsizeMode.END)
        label.set_tooltip_text(caption)
        cell.add(label)
        dial = Dial(caption, lo, hi, origin.get_value(), neutral, origin.unit,
                    formatter=origin.formatter, performance=True)
        dial.midi_origin = origin
        dial.set_name(key)
        dial.set_adjustment(origin.get_adjustment())
        dial.linked_write = origin.linked_write
        origin.bind_property("mixed", dial, "mixed", GObject.BindingFlags.SYNC_CREATE)
        dial.get_accessible().set_name(CONTROLS[key][0])
        dial.set_tooltip_text(CONTROLS[key][0])
        self.desk.midi_map.register(dial)
        cell.add(dial)
        self.visible_dials[key] = dial
        return cell
