"""Headless canonical vocoder, carrier and chord controls for one microphone."""
from gi.repository import Gtk

from chord_controls import ChordControls
from dial import Dial
from performance_controls import VOCODER_PARAMS, VOCODER_HINTS, VOCODER_PRESETS


class VocoderControls:
    """Headless canonical vocoder dials & presets, mirrored by AudioChainsView."""

    def __init__(self, mic, lane, strip, audio, midi_map, save):
        self.mic, self.lane, self.strip, self.audio, self.save = mic, lane, strip, audio, save
        self.values = strip["vocoder"]
        self.controls = {}
        self.loading = False

        self.preset = Gtk.ComboBoxText()
        self.preset.set_name(f"mic.{lane+1}.vocoder.preset")
        self.preset.get_accessible().set_name(f"{mic} vocoder preset")
        self.presets = {"Balanced": [param[-1] for param in VOCODER_PARAMS], **VOCODER_PRESETS}
        for name in (*self.presets, "Custom"):
            self.preset.append(name, name)

        for i, (name, unit, lo, hi, default) in enumerate(VOCODER_PARAMS):
            if i == 6:
                # Synth register is controlled by the .oke score, not a per-mic dropdown.
                self.values[i] = 0
                continue
            control = Dial(f"{mic} vocoder {name.lower()}", lo, hi, self.values[i], default, unit)
            control.set_name(f"mic.{lane+1}.vocoder.{i}")
            control.get_accessible().set_name(f"{mic} vocoder {name.lower()}")
            control.set_tooltip_text(VOCODER_HINTS[i])
            control.connect("value-changed", lambda w, j=i: self.changed(j, round(w.get_value())))
            self.controls[i] = control
            if midi_map is not None:
                midi_map.register(control)

        # Keep native Chord Tune register at default Score harmony (2); .oke controls arrangements.
        audio.call("harmony_register", lane, strip.get("harmony_register", 2))

        self.width = Dial(f"{mic} vocoder stereo width", 0, 100, strip["stereo_width"], 100, "%")
        self.width.set_name(f"mic.{lane+1}.stereo_width")
        self.width.set_tooltip_text("Scale the recorded stereo placement in the vocoder or voice.")
        self.width.connect("value-changed", self.change_width)
        audio.call("stereo_width", lane, self.width.get_value())

        self.source = Dial(f"{mic} TAL source vocal", 0, 100, strip["tal_source_level"], 0, "%")
        self.source.set_name(f"mic.{lane+1}.tal_source_level")
        self.source.set_tooltip_text("Add the original mic or test vocal to the TAL return.")
        self.source.connect("value-changed", self.change_source_level)
        audio.call("tal_source_level", lane, self.source.get_value())

        if midi_map is not None:
            midi_map.register(self.preset)
            midi_map.register(self.width)
            midi_map.register(self.source)

        self.chord = ChordControls(self, midi_map)
        self.preset.connect("changed", self.use_preset)
        self.apply()

    def changed(self, index, value):
        self.values[index] = value
        if not self.loading:
            self.apply()
            self.save()

    def apply(self):
        self.audio.call("vocoder", self.lane, *self.values[:4])
        self.audio.call("vocoder_shape", self.lane, *self.values[4:7])
        self.audio.call("glide", self.lane, self.values[7])
        name = next(
            (name for name, values in self.presets.items()
             if values[:6] == self.values[:6] and values[7] == self.values[7]),
            "Custom",
        )
        if self.preset.get_active_id() != name:
            self.preset.set_active_id(name)

    def use_preset(self, widget):
        values = self.presets.get(widget.get_active_id())
        if values is None:
            self.apply()
            return
        if values[:6] == self.values[:6] and values[7] == self.values[7]:
            return
        self.loading = True
        try:
            for i, value in enumerate(values):
                if i == 6:
                    self.values[i] = 0
                else:
                    self.controls[i].set_value(value)
        finally:
            self.loading = False
        self.apply()
        self.save()

    def change_width(self, widget):
        value = round(widget.get_value())
        self.strip["stereo_width"] = value
        self.audio.call("stereo_width", self.lane, value)
        self.save()

    def change_source_level(self, widget):
        value = round(widget.get_value())
        self.strip["tal_source_level"] = value
        self.audio.call("tal_source_level", self.lane, value)
        self.save()
