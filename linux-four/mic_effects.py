"""Filter, drive, double, flange, echo tone, talk box, and real-instrument vocoder for one microphone."""
import math

from dial import Dial
from performance_controls import MIC_EFFECTS, REAL_VOCODER, TALK_BOX


def effect_values(strip):
    """The saved settings of one mic, with everything else at rest."""
    values = {}
    for key, _, _, low, high, rest, _ in (*MIC_EFFECTS, *TALK_BOX, *REAL_VOCODER):
        value = strip.get(key, rest)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            value = rest
        values[key] = max(low, min(high, value))
    stems = strip.get("realvoc_stems", 0)
    if isinstance(stems, bool) or not isinstance(stems, (int, float)) or not math.isfinite(stems):
        stems = 0
    values["realvoc_stems"] = max(0, min(255, int(round(stems))))
    return values


def _text(unit, off):
    def text(value):
        if value == off:
            return "Off"
        if unit != "Hz":
            return f"{value:.1f} {unit}" if unit in ("ms", "s") else f"{value:.0f}{unit if unit == '%' else ' ' + unit}"
        hz = 20 * 2**(value/12)
        return f"{hz:.0f} Hz" if hz < 1000 else f"{hz/1000:.1f} kHz"
    return text


class MicEffects:
    """Headless canonical dials for one mic, mirrored by AudioChainsView."""

    def __init__(self, desk, lane, name):
        strip = desk.strips[lane]

        def change(dial, key):
            strip[key] = dial.get_value()
            desk.audio.call("mic_setting", lane, key.encode(), strip[key])
            desk.save()

        self.dials = {}
        for key, label, unit, low, high, rest, hint in (*MIC_EFFECTS, *TALK_BOX, *REAL_VOCODER):
            keep_default = key.startswith(("talkbox", "realvoc"))
            dial = Dial(f"{name} {label.lower()}", low, high, strip[key], rest, "", formatter=_text(unit, None if keep_default else rest))
            dial.set_name(f"mic.{lane + 1}.{key}")
            suffix = " Double-click for the default setting." if keep_default else " Double-click to turn it off."
            dial.set_tooltip_text(hint + suffix)
            dial.connect("value-changed", change, key)
            desk.midi_map.register(dial)
            self.dials[key] = dial
            desk.audio.call("mic_setting", lane, key.encode(), strip[key])
        desk.audio.call("mic_setting", lane, b"realvoc_stems", float(strip.get("realvoc_stems", 0)))
