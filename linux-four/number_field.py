"""A compact number box, as in Ableton Live: drag it, type into it or step it with its arrows."""
import math

from gi.repository import Gdk, GLib, GObject, Gtk

PIXELS = 2  # Vertical travel for one step. The box sits near the top of the screen.


class NumberField(Gtk.Entry):
    """Dragging, arrow keys and arrow buttons move by 1, or by 0.1 with Shift."""
    __gsignals__ = {"value-changed": (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(self, name, lo, hi, value):
        super().__init__(width_chars=5, max_width_chars=5, xalign=.5, has_frame=False)
        self.adjustment = Gtk.Adjustment(value=value, lower=lo, upper=hi, step_increment=.1, page_increment=1)
        self.get_accessible().set_name(name)
        self.set_input_purpose(Gtk.InputPurpose.NUMBER)
        self.origin = self.moved = None
        # Entry handles clicks and the caret. Take the pointer only once it has
        # dragged, so MIDI learning can still claim the press.
        self.drag = Gtk.GestureDrag.new(self)
        self.drag.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        self.drag.connect("drag-begin", self.drag_begin)
        self.drag.connect("drag-update", self.drag_update)
        self.drag.connect("drag-end", self.drag_end)
        self.drag.connect("cancel", lambda *_: self.drag_begin(None))
        self.adjustment.connect("value-changed", self.changed)
        self.connect("activate", lambda _: self.leave())
        self.connect("focus-out-event", lambda *_: self.commit())
        self.show_value()

    def get_adjustment(self):
        return self.adjustment

    def get_value(self):
        return self.adjustment.get_value()

    def set_value(self, value):
        self.adjustment.set_value(value)

    def changed(self, _):
        self.show_value()
        self.emit("value-changed")

    def show_value(self):
        self.set_text(f"{self.get_value():.1f}")

    def commit(self):
        try:
            value = float(self.get_text().replace(",", "."))
        except ValueError:
            value = math.nan
        # Showing a value rounds it. Leaving the box untouched keeps the exact tempo.
        if math.isfinite(value) and self.get_text() != f"{self.get_value():.1f}":
            self.set_value(value)
        self.show_value()
        self.select_region(0, 0)
        return False

    def leave(self):
        """Commit through focus-out and return the keyboard to the transport."""
        top = self.get_toplevel()
        if isinstance(top, Gtk.Window):
            top.set_focus(None)

    def step(self, count, fine=False):
        self.commit()
        self.set_value(round(self.get_value() + count * (.1 if fine else 1), 1))

    def drag_begin(self, gesture, *_):
        # A press inside a box being edited selects text as usual.
        self.origin = None if gesture is None or self.has_focus() else self.get_value()
        self.moved = False

    def drag_update(self, gesture, _, dy):
        if self.origin is None or not self.moved and abs(dy) < 3:
            return
        if not self.moved:
            self.moved = True
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self.leave()
        last_event = gesture.get_last_event(gesture.get_last_updated_sequence())
        state = last_event.get_state()[1] if last_event is not None else 0
        scale = .1 if state & Gdk.ModifierType.SHIFT_MASK else 1
        self.set_value(round(self.origin + round(-dy / PIXELS) * scale, 1))

    def drag_end(self, gesture, dx, dy):
        self.drag_update(gesture, dx, dy)  # The last movement can arrive with the release.
        if self.origin is not None and not self.moved:
            # The entry places its caret on release. Select afterwards so typing replaces the number.
            GLib.idle_add(lambda: self.has_focus() and self.select_region(0, -1) and False)
        self.origin = None

    def do_key_press_event(self, event):
        if event.keyval in (Gdk.KEY_Up, Gdk.KEY_Down):
            self.step(1 if event.keyval == Gdk.KEY_Up else -1, event.state & Gdk.ModifierType.SHIFT_MASK)
            self.select_region(0, -1)
            return True
        if event.keyval == Gdk.KEY_Escape:
            self.show_value()
            self.leave()
            return True
        return Gtk.Entry.do_key_press_event(self, event)


def with_arrows(field, unit=""):
    """The field, its up and down arrows and an optional unit label, in one box."""
    box = Gtk.Box(valign=Gtk.Align.CENTER, margin_start=4, margin_end=4)
    arrows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, homogeneous=True)
    style = Gtk.CssProvider()
    style.load_from_data(b"""
        box {background: none;}
        entry {min-height: 24px; padding: 0 4px; background: #191b1c; color: #f0eeea; border: 0;
            border-radius: 0; box-shadow: none; font-feature-settings: "tnum";}
        entry:focus {box-shadow: inset 0 0 0 1px #8cc7c4;}
        button {min-height: 12px; min-width: 14px; padding: 0 2px;}
    """)
    field.arrows = []
    for count, icon, hint in ((1, "pan-up-symbolic", "Raise "), (-1, "pan-down-symbolic", "Lower ")):
        arrow = Gtk.Button(can_focus=False)
        arrow.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU))
        field_name = field.get_accessible().get_name()
        arrow.get_accessible().set_name(hint + field_name)
        arrow.set_tooltip_text(f"{hint}{field_name} by 1 (hold Shift for 0.1)")
        repeat(arrow, lambda fine, count=count: field.step(count, fine))
        arrows.pack_start(arrow, True, True, 0)
        field.arrows.append(arrow)
    for widget in (box, arrows, field, *field.arrows):
        widget.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)
    box.pack_start(field, False, False, 0)
    box.pack_start(arrows, False, False, 0)
    if unit:
        box.pack_start(Gtk.Label(label=unit), False, False, 6)
    return box


def repeat(button, action):
    """Step on press, then keep stepping while the button is held."""
    timer = 0
    active = False

    def stop(*_):
        nonlocal timer, active
        active = False
        if timer:
            GLib.source_remove(timer)
            timer = 0

    def again(fine, delay):
        nonlocal timer
        timer = 0
        if not active:
            return False
        action(fine)
        if active:
            timer = GLib.timeout_add(delay, lambda: again(fine, 60))
        return False

    def press(_, event):
        nonlocal active
        if event.type == Gdk.EventType.BUTTON_PRESS and event.button == 1:
            stop()
            active = True
            again(bool(event.state & Gdk.ModifierType.SHIFT_MASK), 400)
        return False

    button.connect("button-press-event", press)
    for signal in ("button-release-event", "unmap", "destroy"):
        button.connect(signal, lambda *_: stop() or False)
