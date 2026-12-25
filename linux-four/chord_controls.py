"""Per-mic sound controls for the live Rubber Band chord reader."""
from gi.repository import Gtk

from dial import Dial
from performance_controls import CHORD_DIALS as DIALS, CHORD_SOUNDS as SOUNDS


class ChordControls:
    """Headless canonical Rubber Band chord dials and options for one mic."""

    def __init__(self, panel, midi_map=None):
        self.panel = panel
        self.loading = False
        self.settings = panel.strip.setdefault("chord_sound", {})
        if not isinstance(self.settings, dict):
            self.settings = panel.strip["chord_sound"] = {}
        prefix = f"mic.{panel.lane+1}.chord."
        self.sound = Gtk.ComboBoxText()
        self.sound.set_name(prefix + "sound")
        self.sound.get_accessible().set_name(panel.mic + " Chord Tune sound")
        for name in (*SOUNDS, "Custom"):
            self.sound.append(name, name)
        self.formants = Gtk.CheckButton(label="Keep formants")
        self.formants.set_name(prefix + "formants")
        self.formants.set_active(self.settings.get("formants") is not False)
        self.formants.set_tooltip_text(
            "Keep the original vowel resonances as the notes change. Switch off for a more synthetic sound."
        )
        self.dials = []
        self.by_key = {}
        for j, (key, label, unit, low, high, hint) in enumerate(DIALS):
            default = SOUNDS["Original"][j]
            value = self.settings.get(key)
            if not isinstance(value, (float, int)) or not low <= value <= high:
                value = default
            dial = Dial(f"{panel.mic} Chord Tune {label.lower()}", low, high, round(value), default, unit)
            dial.set_name(prefix + key)
            dial.set_tooltip_text(hint)
            dial.connect("value-changed", self.changed)
            self.dials.append(dial)
            self.by_key[key] = dial
            if midi_map is not None:
                midi_map.register(dial)
        if midi_map is not None:
            midi_map.register(self.sound)
            midi_map.register(self.formants)
        self.formants.connect("toggled", self.changed)
        self.sound.connect("changed", self.select)
        self.apply()

    def select(self, selector):
        if self.loading:
            return
        values = SOUNDS.get(selector.get_active_id())
        if values is None:
            self.apply()
            return
        self.loading = True
        try:
            for dial, value in zip(self.dials, values):
                dial.set_value(value)
            self.formants.set_active(values[-1])
        finally:
            self.loading = False
        self.changed()

    def changed(self, *_):
        if not self.loading:
            self.apply()
            self.panel.save()

    def apply(self, *_):
        if self.loading:
            return
        values = tuple(round(dial.get_value()) for dial in self.dials) + (self.formants.get_active(),)
        for (key, *_), value in zip(DIALS, values):
            self.settings[key] = value
        self.settings["formants"] = values[-1]
        name = next((name for name, sound in SOUNDS.items() if sound == values), "Custom")
        self.loading = True
        try:
            self.sound.set_active_id(name)
        finally:
            self.loading = False
        self.panel.audio.call("rubber_chord", self.panel.lane, *values)
