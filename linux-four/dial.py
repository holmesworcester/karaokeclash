"""Keyboard-accessible GTK range with a vertically draggable rotary face."""

import math
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, Gdk, Atk, GObject, Pango, PangoCairo


class Dial(Gtk.Scale):
    mixed = GObject.Property(type=bool, default=False)

    def __init__(self, name, lo, hi, value, default, unit, *, step=1, formatter=None, performance=False, mini=False):
        step = step if isinstance(step, (int, float)) and math.isfinite(step) and step > 0 else 1
        adjustment = Gtk.Adjustment(
            value=value, lower=lo, upper=hi, step_increment=step, page_increment=min(hi-lo, 5*step)
        )
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adjustment)
        self.set_draw_value(False)
        self.performance = performance
        self.mini = mini
        self.set_size_request(*((38, 25) if mini else (46, 38) if performance else (44, 36)))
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
        self.connect("unmap", self._release_grab)
        self.connect("destroy", self._release_grab)

    def _release_grab(self, *_):
        if self.origin is None:
            return
        self.origin = None
        try:
            if self.has_grab():
                self.grab_remove()
            self._set_cursor(None)
        except RuntimeError:
            pass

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
            from oke_sounds import DELAY_TIMES
            return DELAY_TIMES[round(value)]
        return f"{value:.{self.get_digits()}f}{self.unit}"


    def _set_cursor(self, name):
        win = self.get_window()
        if win is not None:
            win.set_cursor(Gdk.Cursor.new_from_name(win.get_display(), name) if name else None)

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
            self._set_cursor("grabbing")
        return True

    def do_motion_notify_event(self, event):
        if self.origin is None:
            return False
        y, v = self.origin
        bounds = self.get_adjustment()
        amount = (y - event.y_root) / 140 * (bounds.get_upper() - bounds.get_lower())
        step = bounds.get_step_increment()
        moved = v + amount * (0.12 if event.state & Gdk.ModifierType.SHIFT_MASK else 1)
        if step > 0:
            moved = bounds.get_lower() + round((moved - bounds.get_lower()) / step) * step
        self.set_value(moved)
        return True

    def do_button_release_event(self, event):
        self._release_grab()
        return True

    def do_scroll_event(self, event):
        # Let enclosing scrolled windows scroll freely without turning the knob.
        return False

    def do_draw(self, ctx):
        # Flat Ableton Live 11/12 hollow-ring knob with value tucked into the 270deg arc gap.
        w = self.get_allocated_width()
        radius = 7.2 if self.mini else 11.0
        x, y = w / 2, radius + (2.0 if self.mini else 3.0)
        value = self.get_value()
        bounds = self.get_adjustment()
        span = max(1e-12, bounds.get_upper() - bounds.get_lower())
        ratio = max(0.0, min(1.0, (value - bounds.get_lower()) / span))
        start, extent = 0.75 * math.pi, 1.5 * math.pi
        color = self.get_style_context().get_color(Gtk.StateFlags.NORMAL)
        dark = color.red > .6
        ctx.set_line_width(1.5 if self.mini else 1.8)
        ctx.set_line_cap(0)
        ctx.set_source_rgb(.33, .35, .36) if dark else ctx.set_source_rgb(.74, .76, .74)
        ctx.arc(x, y, radius, start, start + extent)
        ctx.stroke()
        if ratio > 0.002:
            ctx.set_source_rgb(.91, .92, .91) if dark else ctx.set_source_rgb(.19, .36, .36)
            ctx.arc(x, y, radius, start, start + extent * ratio)
            ctx.stroke()
        a = start + extent * ratio
        ctx.set_source_rgb(.94, .93, .92) if dark else ctx.set_source_rgb(.15, .18, .18)
        ctx.set_line_width(1.4 if self.mini else 1.7)
        ctx.set_line_cap(1)
        ctx.move_to(x + 1.2 * math.cos(a), y + 1.2 * math.sin(a))
        ctx.line_to(x + (radius - 1.1) * math.cos(a), y + (radius - 1.1) * math.sin(a))
        ctx.stroke()
        layout = self.create_pango_layout(self.value_text(value))
        try:
            from desk_layout import current_text_scale
            scale = current_text_scale()
        except Exception:
            scale = 1.0
        size = (6.6 if self.mini else 7.5) * scale
        font = Pango.FontDescription.from_string(f"Inter, sans-serif {size:.2f}")
        layout.set_font_description(font)
        text_width, _ = layout.get_pixel_size()
        ctx.move_to((w - text_width) / 2, y + radius - (2.2 if self.mini else 2.5))
        if dark:
            ctx.set_source_rgb(.68, .70, .69)
        else:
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
