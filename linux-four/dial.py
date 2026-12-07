"""Keyboard-accessible GTK range with a vertically draggable rotary face."""

import math
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, Atk, GObject, PangoCairo


class Dial(Gtk.Scale):
    mixed = GObject.Property(type=bool, default=False)

    def __init__(self, name, lo, hi, value, default, unit, *, step=1, formatter=None, performance=False):
        adjustment = Gtk.Adjustment(
            value=value, lower=lo, upper=hi, step_increment=step, page_increment=min(hi-lo, 5*step)
        )
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adjustment)
        self.set_draw_value(False)
        self.performance = performance
        self.set_size_request(*((66, 74) if performance else (49, 46)))
        self.linked_write = None
        self.set_can_focus(True)
        self.default, self.unit, self.origin = default, unit, None
        self.formatter = formatter
        self.midi_discrete = unit == "beat"
        self.set_digits(max(0, math.ceil(-math.log10(step))))
        self.get_accessible().set_name(name)
        self.get_accessible().set_role(Atk.Role.SLIDER)
        self.set_tooltip_text(
            name + " · Drag up or down. Shift for fine control. Double-click to reset."
        )
        self.add_events(
            Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
        )
        self.connect("value-changed", lambda _: self.queue_draw())
        self.connect("notify::mixed", lambda *_: self.queue_draw())

    def set_value(self, value):
        # A group can be mixed even if its first member already has this value.
        if self.mixed and self.linked_write is not None and self.get_value() == value:
            self.linked_write(value)
        else:
            Gtk.Range.set_value(self, value)

    def value_text(self, value):
        if self.mixed:
            return "Mixed"
        if self.formatter:
            return self.formatter(value)
        if self.unit == "beat":
            return ["1/32", "1/16", "1/8", "1/8.", "1/4", "1/2"][round(value)]
        return f"{value:.{self.get_digits()}f}{self.unit}"


    def do_button_press_event(self, event):
        if event.button != 1:
            return False
        self.grab_focus()
        if event.type == Gdk.EventType.DOUBLE_BUTTON_PRESS:
            self.set_value(self.default)
            self.origin = None
        else:
            self.origin = (event.y_root, self.get_value())
            self.grab_add()
        return True

    def do_motion_notify_event(self, event):
        if self.origin is None:
            return False
        y, v = self.origin
        bounds = self.get_adjustment()
        amount = (y - event.y_root) / 140 * (bounds.get_upper() - bounds.get_lower())
        step = bounds.get_step_increment()
        moved = v + amount * (0.12 if event.state & Gdk.ModifierType.SHIFT_MASK else 1)
        self.set_value(bounds.get_lower() + round((moved - bounds.get_lower()) / step) * step)
        return True

    def do_button_release_event(self, event):
        if self.has_grab():
            self.grab_remove()
        self.origin = None
        return True

    def do_draw(self, ctx):
        w = self.get_allocated_width()
        radius = min(24, max(12, (w - 8) / 2)) if self.performance else 12
        x, y = w / 2, radius + 5
        value = self.get_value()
        bounds = self.get_adjustment()
        ratio = (value - bounds.get_lower()) / (bounds.get_upper() - bounds.get_lower())
        start, extent = 0.75 * math.pi, 1.5 * math.pi
        ctx.set_line_width(3)
        ctx.set_line_cap(1)
        color = self.get_style_context().get_color(Gtk.StateFlags.NORMAL)
        if self.performance and color.red > .6:
            ctx.set_source_rgb(.15, .16, .16)
            ctx.arc(x, y, radius - 3, 0, 2 * math.pi)
            ctx.fill()
            ctx.set_source_rgb(.13, .14, .14)
        else:
            ctx.set_source_rgb(.76, .77, .75)
        ctx.arc(x, y, radius, start, start + extent)
        ctx.stroke()
        if color.red > .6:
            ctx.set_source_rgb(.55, .78, .77)
        else:
            ctx.set_source_rgb(.19, .36, .36)
        ctx.arc(x, y, radius, start, start + extent * ratio)
        ctx.stroke()
        a = start + extent * ratio
        if self.performance:
            ctx.set_source_rgb(color.red, color.green, color.blue)
            ctx.set_line_width(2)
        ctx.move_to(x + radius * .35 * math.cos(a), y + radius * .35 * math.sin(a))
        ctx.line_to(x + radius * .76 * math.cos(a), y + radius * .76 * math.sin(a))
        ctx.stroke()
        layout = self.create_pango_layout(self.value_text(value))
        text_width, _ = layout.get_pixel_size()
        ctx.move_to((w - text_width) / 2, y + radius + 1)
        ctx.set_source_rgb(color.red, color.green, color.blue)
        PangoCairo.show_layout(ctx, layout)
        if self.has_visible_focus():
            Gtk.render_focus(
                self.get_style_context(),
                ctx,
                1,
                0,
                w - 2,
                self.get_allocated_height() - 1,
            )
        # Let overlays paint after the rotary face.
        return False
