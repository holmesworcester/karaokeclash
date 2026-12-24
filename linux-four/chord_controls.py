"""Per-mic sound controls for the live Rubber Band chord reader."""
from gi.repository import Gtk

from dial import Dial


# Field order matches desk_rubber_chord. Sound changes leave MIDI voicing,
# output level, mic protection, and the shared room effects alone.
DIALS = (
    ("wet", "Dry / Wet", "%", 0, 100, "0% is the original mic. 100% is the chord alone."),
    ("voices", "Voices", "", 1, 4, "Maximum voices. Fewer voices keep the notes nearest your voice."),
    ("tone", "Chord tone", " dB", -12, 9, "Cut or boost the top end of the chord above 1.6 kHz."),
    ("detune", "Detune", " ct", 0, 25, "Spread two or more voices in cents and across the stereo field."),
    ("drive", "Drive", " dB", 0, 24, "Soft saturation on the chord before adding your original mic."),
)
SOUNDS = {
    #              wet   voices  tone   cents   drive  keep formants
    "Original":      (100,  4,     0,      0,      0,    True),
    "Clear stack":   ( 90,  3,     3,      4,      6,    True),
    "Close duet":    ( 85,  2,     1,      3,      0,    True),
    "Soft backing":  ( 35,  3,    -5,      8,      0,    True),
    "Warm choir":    ( 95,  4,    -4,      7,     12,    True),
    "Wide shimmer":  (100,  4,     4,     16,      0,    True),
    "Robot solo":    (100,  1,     2,      0,     16,    False),
    "Bright robot":  (100,  3,     6,      0,     12,    False),
    "Dark robot":    (100,  2,    -9,      5,     18,    False),
    "Overdrive":     (100,  4,    -2,     22,     24,    False),
}


class ChordControls:
    def __init__(self, panel, header, rows, presets):
        self.panel = panel
        self.loading = False
        self.settings = panel.strip.setdefault("chord_sound", {})
        if not isinstance(self.settings, dict):
            self.settings = panel.strip["chord_sound"] = {}
        prefix = f"mic.{panel.lane+1}.chord."
        self.bar = Gtk.Box(spacing=5)
        header.add(self.bar)
        self.bar.add(Gtk.Label(label="Sound"))
        self.sound = Gtk.ComboBoxText()
        self.sound.set_name(prefix + "sound")
        self.sound.get_accessible().set_name(panel.mic + " Chord Tune sound")
        for name in (*SOUNDS, "Custom"):
            self.sound.append(name, name)
        self.bar.add(self.sound)
        self.formants = Gtk.CheckButton(label="Keep formants")
        self.formants.set_active(self.settings.get("formants") is not False)
        self.formants.set_tooltip_text("Keep the original vowel resonances as the notes change. Switch off for a more synthetic sound.")
        self.bar.add(self.formants)
        self.compare = Gtk.ToggleButton(label="Compare dry")
        self.compare.set_name(prefix + "compare")
        self.compare.set_tooltip_text("Bypass Chord Tune only. Click again to hear your settings. The mic gate and limiter stay on.")
        self.bar.add(self.compare)
        self.widgets = [self.bar]
        self.dials = []
        for j, (key, label, unit, low, high, hint) in enumerate(DIALS):
            default = SOUNDS["Original"][j]
            value = self.settings.get(key)
            if not isinstance(value, (float, int)) or not low <= value <= high:
                value = default
            dial = Dial(f"{panel.mic} Chord Tune {label.lower()}", low, high, round(value), default, unit)
            dial.set_tooltip_text(hint)
            self.widgets.append(panel.add_dial(rows[j // 3], Gtk.Label(label=label), dial))
            self.dials.append(dial)
            self.bind(presets, key, label, dial, dial.get_value, dial.set_value)
            dial.connect("value-changed", self.changed)
        self.bind(presets, "formants", "Keep formants", self.formants,
                  self.formants.get_active, self.formants.set_active)
        self.formants.connect("toggled", self.changed)
        self.compare.connect("toggled", self.apply)
        self.sound.connect("changed", self.select)
        self.apply()
        for widget in self.widgets:
            widget.show_all()
            widget.set_no_show_all(True)
            widget.hide()

    @staticmethod
    def bind(presets, key, label, widget, read, write):
        name = "chord." + key
        presets.bind(name, label, "chord", read, write, group_label="Rubber Band chord")
        presets.attach_control(name, widget)

    def show(self, active):
        for widget in self.widgets:
            widget.set_visible(active)
        if not active:
            self.compare.set_active(False)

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
            self.compare.set_active(False)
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
        dry = self.compare.get_active()
        self.compare.set_label("Dry only" if dry else "Compare dry")
        self.panel.audio.call("rubber_chord", self.panel.lane, 0 if dry else values[0], *values[1:])
