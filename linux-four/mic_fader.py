"""Desk volume faders with a signal meter under each handle."""
import math
import time

from gi.repository import Gtk

from audience import MIC_COLORS, MIC_NAMES

FLOOR = -60
HOLD = 1.2
TRACK = 14
# Normal, hot and nearly clipping, with the level where each begins.
ZONES = ((FLOOR, (.33, .85, .42)), (-9, (1, .80, .20)), (-3, (1, .27, .22)))


def decibels(peak):
    return max(FLOOR, 20 * math.log10(peak)) if peak > 0 else FLOOR


class LevelFader(Gtk.Scale):
    def __init__(self, rgb, ident, title):
        super().__init__(orientation=Gtk.Orientation.VERTICAL,
                         adjustment=Gtk.Adjustment(lower=0, upper=200, step_increment=1, page_increment=10))
        self.level = self.held = FLOOR
        self.held_at = 0
        self.muted = False
        self.color = [(rgb >> shift & 255) / 255 for shift in (16, 8, 0)]
        self.set_name(ident)
        self.get_accessible().set_name(title)
        self.set_digits(0)
        self.connect("format-value", lambda _, value: f"{value:.0f}%")
        self.set_value_pos(Gtk.PositionType.BOTTOM)
        self.set_inverted(True)
        self.set_size_request(38, 74)
        color = f"#{rgb:06x}"
        style = Gtk.CssProvider()
        # GTK draws the handle and value over the track painted in do_draw.
        style.load_from_data(f"""
            scale {{background: none; border-radius: 0; padding: 8px 3px 2px;}}
            scale trough, scale highlight {{background: none; border: 0; box-shadow: none;}}
            scale trough {{min-width: {TRACK}px;}}
            scale slider {{min-width: 26px; min-height: 5px; margin: -1px -7px; border-radius: 1px;
                background: white; border: 1px solid mix({color}, black, 0.80); box-shadow: none;}}
            scale value {{background-color: mix({color}, black, 0.50); color: white; padding: 1px 2px;}}
            scale:focus {{outline: 1px dashed white; outline-offset: -2px;}}
        """.encode())
        self.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)

    def show_level(self, peak, now=None):
        now = time.monotonic() if now is None else now
        level, held = decibels(peak), self.held
        if level >= held or now - self.held_at > HOLD:
            held, self.held_at = level, now
        if (level, held) != (self.level, self.held):
            self.level, self.held = level, held
            self.queue_draw()

    def show_muted(self, muted):
        self.muted = muted
        self.queue_draw()

    def track(self):
        """Left, top, width and height of the slot behind the handle."""
        area = self.get_range_rect()
        return area.x + (area.width - TRACK) // 2, area.y, TRACK, area.height

    def do_draw(self, ctx):
        ctx.set_source_rgb(*self.color)
        ctx.paint()
        x, top, width, height = self.track()

        def y(level):
            return top + height * min(0, level) / FLOOR

        ctx.set_source_rgb(*(.22 * c for c in self.color))
        ctx.rectangle(x, top, width, height)
        ctx.fill()
        ends = [start for start, _ in ZONES[1:]] + [math.inf]
        for (start, color), end in zip(ZONES, ends):
            ctx.set_source_rgb(*((.45,) * 3 if self.muted else color))
            if self.level > start:
                ctx.rectangle(x, y(min(self.level, end)), width, y(start) - y(min(self.level, end)))
                ctx.fill()
            if FLOOR < self.held and start <= self.held < end:
                ctx.rectangle(x, y(self.held), width, 2)
                ctx.fill()
        return Gtk.Scale.do_draw(self, ctx)


class MicFader(LevelFader):
    def __init__(self, lane):
        super().__init__(MIC_COLORS[lane], f"mic.{lane + 1}.volume", MIC_NAMES[lane] + " mic volume")


class MuteButton(Gtk.ToggleButton):
    """A lit square while the channel is on and a dark one while muted."""

    def __init__(self, rgb, ident, title):
        super().__init__(halign=Gtk.Align.CENTER, margin_top=4, margin_bottom=5)
        self.set_name(ident)
        self.get_accessible().set_name(title)
        color = f"#{rgb:06x}"
        style = Gtk.CssProvider()
        style.load_from_data(f"""
            button {{min-width: 18px; min-height: 18px; padding: 0; border-radius: 2px; box-shadow: none; transition: none;
                background: mix({color}, white, 0.85); border: 1px solid mix({color}, black, 0.80);}}
            button:hover {{background: white;}}
            button:checked {{background: mix({color}, black, 0.75);}}
            button:checked:hover {{background: mix({color}, black, 0.60);}}
            button:focus {{outline: 1px dashed white; outline-offset: 1px;}}
        """.encode())
        self.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)
