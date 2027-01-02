"""Desk volume faders with a signal meter under each handle."""
import math
import time

from gi.repository import Gdk, Gtk

from audience import MIC_COLORS, MIC_NAMES, PANE_BACKGROUNDS

FLOOR = -60
HOLD = 1.2
TRACK = 14
# Normal, hot and nearly clipping, with the level where each begins.
ZONES = ((FLOOR, (.33, .85, .42)), (-9, (1, .80, .20)), (-3, (1, .27, .22)))


def decibels(peak):
    return max(FLOOR, 20 * math.log10(peak)) if peak > 0 else FLOOR


class LevelFader(Gtk.Scale):
    def __init__(self, rgb, ident, title, bg=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL,
                         adjustment=Gtk.Adjustment(lower=0, upper=200, step_increment=1, page_increment=10))
        self.level = self.held = FLOOR
        self.held_at = 0
        self.muted = False
        bg_rgb = rgb if bg is None else bg
        self.color = [(bg_rgb >> shift & 255) / 255 for shift in (16, 8, 0)]
        self.accent = [(rgb >> shift & 255) / 255 for shift in (16, 8, 0)]
        self.set_name(ident)
        self.get_accessible().set_name(title)
        self.set_digits(0)
        self.connect("format-value", lambda _, value: f"{value:.0f}%")
        self.set_value_pos(Gtk.PositionType.BOTTOM)
        self.set_inverted(True)
        self.set_size_request(46, 62)
        color = f"#{rgb:06x}"
        style = Gtk.CssProvider()
        # GTK draws the handle and value over the track painted in do_draw.
        style.load_from_data(f"""
            scale {{background: none; border-radius: 0; padding: 6px 3px 2px;}}
            scale trough, scale highlight {{background: none; border: 0; box-shadow: none;}}
            scale trough {{min-width: {TRACK}px;}}
            scale slider {{min-width: 26px; min-height: 5px; margin: -1px -7px; border-radius: 1px;
                background: white; border: 1px solid #0d0f10; box-shadow: none;}}
            scale value {{background-color: rgba(0, 0, 0, 0.42); color: #d8dcd9;
                border: 1px solid mix({color}, black, 0.35); padding: 1px 2px; font-size: 9.5px;}}
            scale:focus {{outline: 1px dashed white; outline-offset: -2px;}}
        """.encode())
        self.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)

    def do_scroll_event(self, _event):
        # Click and drag only; ignore wheel/touchpad scrolling on volume faders.
        return False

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

        ctx.set_source_rgb(*(.42 * c for c in self.color))
        ctx.rectangle(x, top, width, height)
        ctx.fill()
        ctx.set_source_rgba(*self.accent, 0.45)
        ctx.set_line_width(1)
        ctx.rectangle(x + .5, top + .5, width - 1, height - 1)
        ctx.stroke()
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
        super().__init__(
            MIC_COLORS[lane],
            f"mic.{lane + 1}.volume",
            MIC_NAMES[lane] + " mic volume",
            bg=PANE_BACKGROUNDS[lane],
        )


# A small dark square in the row under a fader.
MIC_BUTTON = """
    button {min-width: 17px; min-height: 17px; padding: 0; border-radius: 2px; box-shadow: none; transition: none;
        background: #141617; color: #b5bcba; border: 1px solid #323738;}
    button:hover {background: #262a2b; color: white;}
    button:focus {outline: 1px dashed white; outline-offset: 1px;}
    button:disabled {color: #4b5152;}
"""


def adding_to_group():
    """Ctrl or Shift is held, so a click adds to what is on and doesn't replace it."""
    ok, state = Gtk.get_current_event_state()
    return bool(ok and state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK))


class MuteButton(Gtk.ToggleButton):
    """A lit channel-colored square while on and a dark one while muted."""

    def __init__(self, rgb, ident, title):
        super().__init__(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.set_name(ident)
        self.get_accessible().set_name(title)
        color = f"#{rgb:06x}"
        style = Gtk.CssProvider()
        style.load_from_data(f"""
            button {{min-width: 17px; min-height: 17px; padding: 0; border-radius: 2px; box-shadow: none; transition: none;
                background: mix({color}, white, 0.16); border: 1px solid mix({color}, black, 0.55);}}
            button:hover {{background: mix({color}, white, 0.35);}}
            button:checked {{background: #141617; border-color: #2f3435;}}
            button:checked:hover {{background: #232728;}}
            button:focus {{outline: 1px dashed white; outline-offset: 1px;}}
        """.encode())
        self.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)


class SoloButton(Gtk.ToggleButton):
    """An Ableton-style S toggle that lights cyan-blue while the channel is soloed."""

    def __init__(self, rgb, ident, title):
        super().__init__(label="S", halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.set_name(ident)
        self.get_accessible().set_name(title)
        style = Gtk.CssProvider()
        style.load_from_data(b"""
            button {min-width: 17px; min-height: 17px; padding: 0; border-radius: 2px; box-shadow: none; transition: none;
                font-size: 10px; font-weight: bold;
                background: #141617; color: #b5bcba;
                border: 1px solid #323738;}
            button:hover {background: #262a2b; color: white;}
            button:checked {background: #2fa8ff; color: #0b141a; border-color: #0d3a52;}
            button:checked:hover {background: #59bcff; color: #0b141a;}
            button:focus {outline: 1px dashed white; outline-offset: 1px;}
        """)
        self.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)


class AutoLevelButton(Gtk.ToggleButton):
    """A compact A toggle under each mic fader that lights amber while real-time auto-leveling is active."""

    def __init__(self, rgb, ident, title):
        super().__init__(label="A", halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.set_name(ident)
        self.get_accessible().set_name(title)
        style = Gtk.CssProvider()
        style.load_from_data(b"""
            button {min-width: 17px; min-height: 17px; padding: 0; border-radius: 2px; box-shadow: none; transition: none;
                font-size: 10px; font-weight: bold;
                background: #141617; color: #b5bcba;
                border: 1px solid #323738;}
            button:hover {background: #262a2b; color: white;}
            button:checked {background: #f4b46d; color: #17191a; border-color: #815926;}
            button:checked:hover {background: #f8c78d; color: #17191a;}
            button:focus {outline: 1px dashed white; outline-offset: 1px;}
        """)
        self.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)
