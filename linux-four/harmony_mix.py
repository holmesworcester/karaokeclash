"""Operator controls for the generated backing harmony on one microphone."""
import math

from dial import Dial


CONTROLS = (
    ("harmony_level_db", "Harmony level", -60, 12),
    ("harmony_pan", "Pan", -100, 100),
    ("harmony_width", "Stereo width", 0, 100),
)


def mix_values(strip):
    values = {}
    for key, _, low, high in CONTROLS:
        value = strip.get(key, 0)
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            value = 0
        values[key] = max(low, min(high, value))
    return values


def _formatter(key):
    if key == "harmony_level_db":
        return lambda v: "Mute" if v <= -60 else (f"{v:+.0f} dB" if round(v) else "0 dB")
    if key == "harmony_pan":
        return lambda v: "C" if not round(v) else f"{abs(v):.0f}{'L' if v < 0 else 'R'}"
    return lambda v: f"{v:.0f}%"


def display(scale, value, key):
    if key == "harmony_level_db":
        if value <= -60:
            return "Mute"
        return f"{value:+.0f} dB" if round(value) else "0 dB"
    if key == "harmony_pan":
        if not round(value):
            return "Center"
        return f"{abs(value):.0f}% {'L' if value < 0 else 'R'}"
    return f"{value:.0f}%"


class HarmonyMix:
    """Headless canonical harmony dials for one mic, mirrored by AudioChainsView."""

    def __init__(self, desk, lane):
        strip = desk.strips[lane]

        def apply():
            desk.audio.call(
                "harmony_mix", lane, strip["harmony_level_db"],
                strip["harmony_pan"] / 100, strip["harmony_width"] / 100,
            )

        def change(control, key):
            strip[key] = control.get_value()
            apply()
            desk.save()

        self.dials = {}
        for key, label, low, high in CONTROLS:
            unit = "%" if key == "harmony_width" else ""
            dial = Dial(
                "Autoharmony " + label.lower(), low, high, strip[key], 0, unit,
                formatter=_formatter(key),
            )
            dial.set_name(f"mic.{lane + 1}.{key}")
            dial.connect("value-changed", change, key)
            if hasattr(desk, "midi_map"):
                desk.midi_map.register(dial)
            self.dials[key] = dial
        apply()
