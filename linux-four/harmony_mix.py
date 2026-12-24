"""Operator controls for the generated backing on one microphone."""
import math
from gi.repository import Gtk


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


class HarmonyMix(Gtk.Popover):
    def __init__(self, desk, lane, presets):
        super().__init__()
        strip = desk.strips[lane]
        grid = Gtk.Grid(margin=12, row_spacing=8, column_spacing=10)
        self.add(grid)
        self.select_mic = lambda: desk.rack_picker.set_active(lane)

        def apply():
            desk.audio.call("harmony_mix", lane, strip["harmony_level_db"],
                            strip["harmony_pan"] / 100, strip["harmony_width"] / 100)

        def change(control, key):
            strip[key] = control.get_value()
            apply()
            desk.save()

        for row, (key, label, low, high) in enumerate(CONTROLS):
            slider = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, 1)
            slider.set_size_request(210, -1)
            slider.set_value_pos(Gtk.PositionType.RIGHT)
            slider.set_value(strip[key])
            slider.set_name(f"mic.{lane + 1}.{key}")
            slider.get_accessible().set_name("Autoharmony " + label.lower())
            slider.connect("format-value", display, key)
            slider.connect("value-changed", change, key)
            if low < 0:
                slider.add_mark(0, Gtk.PositionType.BOTTOM, None)
            presets.bind(key, label, "autoharmony", slider.get_value, slider.set_value, group_label="Autoharmony")
            presets.attach_control(key, slider)
            grid.attach(Gtk.Label(label=label, xalign=0), 0, row, 1, 1)
            grid.attach(slider, 1, row, 1, 1)
        grid.show_all()
        desk.midi_map.discover(grid)
        apply()

    def button(self, ident):
        button = Gtk.Button(label="Harmony mix")
        button.set_name(ident)
        button.set_tooltip_text("Adjust the level, pan and stereo width of the generated backing vocals")

        def open_mix(anchor):
            if not anchor.get_mapped():
                self.select_mic()
                anchor.get_toplevel().present()
            self.set_relative_to(anchor)
            self.popup()

        button.connect("clicked", open_mix)
        return button
