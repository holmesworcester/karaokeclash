"""Live chord controls. Keep changes with the version and preserve the written .oke."""
import ctypes as C
import math

import numpy as np

from dial import Dial
from song_builder_desk import mic_envelope, part_envelope


# The depth dial increases clockwise and displays the resulting negative gain.
SETTINGS = (
    ("strikeDb", "Hit", 0, 12, 0, .1, "Extra level at the start of each chord"),
    ("strikeMs", "Hit time", 10, 5000, 175, 5, "How long the initial accent lasts"),
    ("decayDb", "Decay", 0, 60, 0, .1, "How far the held chord fades"),
    ("decayMs", "Fade time", 10, 30000, 2800, 10, "How long the chord takes to fade"),
    ("tailMs", "Tail", 2, 2000, 2, 1, "How slowly TAL closes when the singer pauses or the chord ends"),
)


def _time(ms):
    return f"{ms:.0f}ms" if ms < 1000 else f"{ms / 1000:g}s"


def _db(value, sign):
    return f"{sign * value:+g}dB" if value else "Off"


class NoteControls:
    def __init__(self, desk, lane, name):
        self.desk, self.lane = desk, lane
        self.song = None
        self.dials = {}
        self.loading = False
        for key, label, low, high, default, step, hint in SETTINGS:
            sign = -1 if key == "decayDb" else 1
            fmt = _time if key.endswith("Ms") else lambda v, s=sign: _db(v, s)
            dial = Dial(f"{name} {label}", low, high, default, default, "", step=step, formatter=fmt)
            dial.set_name(f"mic.{lane+1}.notes.{key}")
            dial.set_tooltip_text(hint + ". Double-click to restore the arrangement setting.")
            dial.connect("value-changed", self.changed, key)
            self.dials[key] = dial
            desk.midi_map.register(dial)

    def bind(self, song):
        if song is self.song:
            return
        self.song = song
        self.loading = True
        try:
            saved = self.desk.session["version_sounds"].get(song["builderVersion"], {}) if song else {}
            parts = song["builderEnvelopeParts"] if song else []
            for key, _, _, _, default, *_ in SETTINGS:
                dial = self.dials[key]
                values = [abs(part.get(key, default)) for part, _, _ in parts] or [default]
                dial.default = values[0]
                value = saved.get(dial.get_name())
                if not isinstance(value, (float, int)) or not math.isfinite(value):
                    value = None
                dial.mixed = value is None and len(set(values)) > 1
                dial.set_value(dial.default if value is None else value)
        finally:
            self.loading = False
        self.apply()

    def changed(self, dial, key):
        if self.loading or not self.song:
            return
        saved = self.desk.session["version_sounds"].setdefault(self.song["builderVersion"], {})
        if dial.get_value() == dial.default:
            saved.pop(dial.get_name(), None)
            dial.mixed = any(abs(p.get(key, dial.default)) != dial.default
                             for p, _, _ in self.song["builderEnvelopeParts"])
        else:
            dial.mixed = False
            saved[dial.get_name()] = dial.get_value()
        self.apply()
        self.desk.save()

    def draw(self, area, ctx):
        """Show one held chord over a bar, using the same interpolation as playback."""
        if not self.song:
            return
        width, height = area.get_allocated_width(), area.get_allocated_height()
        length = 240 / self.song["bpm"]
        part = {k: d.get_value() * (-1 if k == "decayDb" else 1) for k, d in self.dials.items()}
        points = part_envelope(dict(part, startBar=0), [0, length], [[0]], length, first=True)
        ctx.set_source_rgb(.14, .15, .15)
        ctx.paint()
        ctx.set_line_width(1)
        ctx.set_source_rgb(.26, .28, .28)
        for i in (1, 2, 3):
            x = int(width * i / 4) + .5
            ctx.move_to(x, 0)
            ctx.line_to(x, height)
        def y(gain):
            return height - 2 - (height - 4) * math.sqrt(gain) / 2
        ctx.move_to(0, y(1.))
        ctx.line_to(width, y(1.))
        ctx.stroke()
        ctx.set_source_rgb(.97, .7, .4)
        ctx.set_line_width(1.5)
        ctx.move_to(0, y(1.))
        for at, gain in points:
            if at > length:
                break
            ctx.line_to(at / length * width, y(gain))
        ctx.line_to(width, ctx.get_current_point()[1])
        ctx.stroke()

    def apply(self):
        audio = self.desk.audio
        audio.call("tal_tail", self.lane, self.dials["tailMs"].get_value())
        overrides = {k: d.get_value() * (-1 if k == "decayDb" else 1)
                     for k, d in self.dials.items() if d.get_value() != d.default}
        if not self.song or not overrides:
            audio.call("mic_envelope", self.lane, None, None, 0)
            return
        # Use the time indicated on the panel even when the score had no accent or decay.
        for key in ("strikeMs", "decayMs"):
            if not self.dials[key].mixed:
                overrides[key] = self.dials[key].get_value()
        data = np.ascontiguousarray(mic_envelope(self.song, overrides), dtype=np.float64).reshape(-1, 2)
        if not audio.call("mic_envelope", self.lane, self.song["id"].encode(),
                          data.ctypes.data_as(C.POINTER(C.c_double)), len(data)):
            raise ValueError("Cannot apply the note controls to this score")
