"""The singers' screen: its themes and a short chain of visual effects.

The desk has one switch for each effect, for the whole picture. In .oke a mic can have its own.
Any theme can carry any effect.
"""
import json
import math
from pathlib import Path
import re

import stage_films

THEMES = Path(__file__).resolve().parents[1] / "stage/themes"
# Key, switch, hint.
EFFECTS = (
    ("big", "Big", "The word being sung, huge, under the lines"),
    ("burst", "Burst", "Confetti on every word"),
    ("shake", "Shake", "The window kicks on the beat and with the voice"),
    ("glitch", "Glitch", "Torn, split colors that follow the voice"),
    ("echo", "Echo", "Copies of the picture fly outward"),
    ("pixel", "Pixel", "Large, chunky pixels"),
    ("mirror", "Mirror", "A kaleidoscope around the words"),
)
NAMES = tuple(key for key, *_ in EFFECTS)
HITS, WINDOW = "fx.hits", "fx.window"
LOOKS = ("auto", "homer", "theme")  # Auto is Homer's own commercial while the mic has Homer's voice.
AUTO_PANES = "auto"
PANES = (AUTO_PANES, "1", "2", "3", "4")
CALLOUTS = POINTER = ("auto", "on", "off")  # Praise and cue words, and the hand. Auto leaves it to the theme.
REST = {**{f"fx.{key}": 0 for key in NAMES}, HITS: 100, WINDOW: 100, "look": "auto"}
SCREEN = ("theme", "panes", "callouts", "pointer", "theme_extra", "theme_fx")  # One for everybody, whichever part it is written under.
KEYS = {"fx", "look", "hits", "window", *SCREEN, *(f"fx.{key}" for key in NAMES)}


def owns(key):
    return key in REST or key in SCREEN


def theme_names():
    return [path.parent.name for path in sorted(THEMES.glob("*/theme.json"))]


def theme_effect_keys():
    found = set()
    for path in sorted(THEMES.glob("*/theme.json")):
        try:
            info = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for item in info.get("effects") or ():
            if isinstance(item, dict) and isinstance(item.get("key"), str) and item["key"]:
                found.add(item["key"])
    return sorted(found)


def amount(text):
    if text in ("on", "off"):
        return 100 if text == "on" else 0
    match = re.fullmatch(r"(\d+(?:\.\d+)?)%", text)
    if match and float(match[1]) <= 100:
        return float(match[1])
    raise ValueError("expected on, off or 0% to 100%")


def assignment(key, value):
    """Read one .oke setting. `fx` replaces the whole chain, and `fx.shake` turns one knob of it."""
    if key == "fx":
        chain = {f"fx.{name}": 0 for name in NAMES}
        for item in [] if value == "off" else value.split("+"):
            match = re.fullmatch(r"\s*(\w+)(?:\s+(\S+))?\s*", item)
            if not match or match[1] not in NAMES:
                raise ValueError("choose off or one or more of " + " + ".join(NAMES))
            chain["fx." + match[1]] = amount(match[2] or "on")
        return chain
    if key == "theme_fx":
        valid = theme_effect_keys()
        picked = []
        for item in [] if value.strip() == "off" else value.split("+"):
            name = item.strip()
            if name not in valid:
                raise ValueError("choose off or one or more of " + " + ".join(valid))
            if name not in picked:
                picked.append(name)
        return {"theme_fx": picked}
    if key in ("hits", "window"):
        if value not in ("on", "off"):
            raise ValueError("choose on or off")
        return {"fx." + key: amount(value)}
    if key.startswith("fx."):
        return {key: amount(value)}
    value = value.strip('"')
    options = {"look": LOOKS, "panes": PANES, "callouts": CALLOUTS, "pointer": POINTER, "theme_extra": ("on", "off")}.get(key) or [*theme_names(), "auto"]
    if value not in options:
        raise ValueError("choose " + ", ".join(options))
    return {key: value}


def strip_values(strip):
    """The saved chain of one mic, with anything unreadable at rest. So is what only a song can set: no button would undo it."""
    result = {}
    for key, rest in REST.items():
        value = strip.get(key, rest)
        if key in ("look", WINDOW):
            result[key] = rest
        else:
            good = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
            result[key] = max(0, min(100, value)) if good else rest
    return result


def split(values):
    """Separate what the ear gets from what the eye gets."""
    seen = {key: value for key, value in values.items() if owns(key)}
    return {key: value for key, value in values.items() if key not in seen}, seen


class StageEffects:
    """The effects on the singers' screen: one switch each, for the whole picture. A song may still
    give one mic its own, and then the switch is on for as long as any mic has it."""

    def __init__(self, desk):
        from gi.repository import Gtk
        self.desk = desk
        self.amounts = {}   # What each switch goes back to.
        self.switches = {}
        self.syncing = False
        for key, label, hint in (("hits", "Hits", "Sparks and praise when a word lands. Nothing is ever taken away"), *EFFECTS):
            button = Gtk.ToggleButton(label=label, can_focus=False)
            button.set_name(f"screen.fx.{key}")
            button.get_accessible().set_name(f"{label} on the singers' screen")
            button.set_tooltip_text(hint)
            button.get_style_context().add_class("screen-pill")
            button.connect("toggled", self.toggled, "fx." + key)
            desk.midi_map.register(button)
            self.switches[key] = button
        self.sync()

    def toggled(self, button, key):
        if self.syncing:
            return
        now = max(strip[key] for strip in self.desk.strips)
        if now:
            self.amounts[key] = now
        value = self.amounts.get(key, 100) if button.get_active() else 0
        for strip in self.desk.strips:
            strip[key] = value
        self.desk.save()
        self.sync()

    def set(self, lane, key, value):
        """What a song wants for one mic."""
        strip = self.desk.strips[lane]
        if strip[key] != value:
            strip[key] = value
            self.desk.save()
        self.sync()

    def sync(self):
        self.syncing = True
        try:
            for key, button in self.switches.items():
                button.set_active(any(strip["fx." + key] > 0 for strip in self.desk.strips))
        finally:
            self.syncing = False


def theme_info():
    """Each folder in stage/themes with a theme.json is a theme. Nothing else needs to know about it.
    One that shows a film is left out where the film is missing."""
    found = []
    for path in sorted(THEMES.glob("*/theme.json")):
        try:
            info = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if stage_films.ready(path.parent.name):
            found.append(dict(info, name=path.parent.name))
    return sorted(found, key=lambda info: (info.get("order", 100), info["name"]))
