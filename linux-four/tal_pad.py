"""Flat neutral Ableton-style XY pad for one TAL strip, backed by its existing dials."""
import math

from gi.repository import Gdk, Gtk


def unit(value):
    return min(1., max(0., value))


class TalPad(Gtk.DrawingArea):
    def __init__(self, mic):
        super().__init__()
        self.set_no_show_all(True)
        self.set_can_focus(True)
        self.set_size_request(90, 58)
        self.set_valign(Gtk.Align.FILL)
        self.set_vexpand(True)
        self.get_accessible().set_name(f"{mic} TAL XY pad")
        self.set_tooltip_text("Drag right for synth edge and up for singer level. Arrow keys adjust one axis.")
        self.axes = ()
        self.origin = None
        self._handlers = []
        self.drag = Gtk.GestureDrag.new(self)
        self.drag.connect("drag-begin", self.begin)
        self.drag.connect("drag-update", self.move)
        self.connect("destroy", self._unbind)

    def _unbind(self, *_):
        for dial, hid in self._handlers:
            if dial.handler_is_connected(hid):
                dial.disconnect(hid)
        self._handlers.clear()

    def bind(self, dials, voice):
        self._unbind()
        self.axes = (
            (("Pulse", dials[b"pulsevolume"], 0, .60),
             ("Noise", dials[b"noisevolume"], 0, .38),
             ("Harmonics", dials[b"harmonics"], 0, .35)),
            (("Source vocal", voice.source, 0, 70),
             ("Wet level", voice.controls[0], 100, 22)),
        )
        for group in self.axes:
            for _, dial, _, _ in group:
                self._handlers.append((dial, dial.connect("value-changed", lambda _: self.queue_draw())))

    def position(self):
        # Read back the dials so MIDI changes, resets and preset recall agree
        # with the pad. A hand-edited blend can fall outside either axis.
        point = []
        custom = False
        for group in self.axes:
            fractions = [(dial.get_value()-a)/(b-a) for _, dial, a, b in group]
            value = unit(sum(fractions)/len(fractions))
            custom |= any(abs(v-value) > .01 for v in fractions)
            point.append(value)
        return (*point, custom)

    def set_axis(self, axis, value):
        for _, dial, a, b in self.axes[axis]:
            target = a + unit(value)*(b-a)
            dial.set_value(round(target) if axis else round(target, 3))

    def bounds(self):
        w = max(4, self.get_allocated_width())
        h = max(4, self.get_allocated_height())
        return 1, 1, w - 2, h - 2

    def begin(self, gesture, x, y):
        if not self.axes:
            gesture.set_state(Gtk.EventSequenceState.DENIED)
            return
        left, top, width, height = self.bounds()
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        self.grab_focus()
        self.origin = (x-left)/width, 1-(y-top)/height
        self.move(gesture, 0, 0)

    def move(self, gesture, dx, dy):
        if not self.axes or self.origin is None:
            return
        _, _, width, height = self.bounds()
        x, y = self.origin
        self.set_axis(0, x+dx/width)
        self.set_axis(1, y-dy/height)

    def do_key_press_event(self, event):
        if not self.axes:
            return False
        directions = {Gdk.KEY_Left: (0, -1), Gdk.KEY_Right: (0, 1),
                      Gdk.KEY_Down: (1, -1), Gdk.KEY_Up: (1, 1)}
        if event.keyval not in directions:
            return False
        axis, sign = directions[event.keyval]
        step = .01 if event.state & Gdk.ModifierType.SHIFT_MASK else .05
        self.set_axis(axis, self.position()[axis] + sign*step)
        return True

    def do_draw(self, ctx):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        left, top, bw, bh = self.bounds()
        # Flat neutral Ableton dark pad.
        ctx.set_source_rgb(0x22 / 255, 0x25 / 255, 0x26 / 255)
        ctx.rectangle(0, 0, w, h)
        ctx.fill()
        ctx.set_line_width(1)
        ctx.set_source_rgba(1, 1, 1, .06)
        for i in range(1, 4):
            gx = left + round(bw * i / 4) + .5
            gy = top + round(bh * i / 4) + .5
            ctx.move_to(gx, top)
            ctx.line_to(gx, top + bh)
            ctx.move_to(left, gy)
            ctx.line_to(left + bw, gy)
        ctx.stroke()
        ctx.set_source_rgb(0x43 / 255, 0x47 / 255, 0x48 / 255)
        ctx.rectangle(.5, .5, w - 1, h - 1)
        ctx.stroke()
        if not self.axes:
            return False
        x, y, custom = self.position()
        px, py = left + bw * x, top + bh * (1 - y)
        ctx.set_source_rgba(1, 1, 1, .22)
        ctx.move_to(round(px) + .5, top)
        ctx.line_to(round(px) + .5, top + bh)
        ctx.move_to(left, round(py) + .5)
        ctx.line_to(left + bw, round(py) + .5)
        ctx.stroke()
        ctx.arc(px, py, 3.5, 0, 2 * math.pi)
        if custom:
            ctx.set_source_rgb(0xf4 / 255, 0xb4 / 255, 0x6d / 255)
        else:
            ctx.set_source_rgb(0xeb / 255, 0xee / 255, 0xea / 255)
        ctx.fill()
        if self.has_visible_focus():
            ctx.set_source_rgb(0xf4 / 255, 0xb4 / 255, 0x6d / 255)
            ctx.rectangle(.5, .5, w - 1, h - 1)
            ctx.stroke()
        return False
