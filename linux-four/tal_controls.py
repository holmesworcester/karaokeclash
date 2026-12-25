"""Edit TAL's VST3 parameters by their stable plug-in IDs."""
import re

from gi.repository import Gtk
from dial import Dial


# Desk starting points measured on the Red arp and Blue/Green response mics.
# These are independent return and source levels, not a crossfade.
ROBOT_LEVELS = {1: (73, 24), 2: (71, 26), 3: (74, 23)}
ARP_PATCH = {
    "volume": .471, "carrier volume": .743, "mod volume": .486,
    "pulsevolume": .361, "noisevolume": .229, "harmonics": .211,
    "sawvolume": .578, "sawtune": .457, "sawfinetune": 1., "oscsync": 1.,
    "chorus": 1., "enveloperelease": .35, "esserintensity": .859,
    "vocoderband00": .593, "vocoderband01": .307, "vocoderband02": .55,
    "vocoderband05": .636, "vocoderband07": 1., "vocoderband08": 1.,
    "vocoderband09": 1., "vocoderband10": 1.,
}
RESPONSE_PATCH = {"pulsevolume": .487, "noisevolume": .308, "harmonics": .284, "chorus": .686}


TITLES = {
    "volume": "Output volume", "mod volume": "Modulator input", "carrier volume": "Carrier input",
    "harmonics": "Harmonics", "esserintensity": "Ess intensity",
    "enveloperelease": "Envelope release", "compand": "Compand", "chorus": "Chorus",
    "Bypass": "Bypass (mute return)", "unknown": "Unknown (TAL)",
    "noisevolume": "Noise level", "pulsevolume": "Pulse level", "sawvolume": "Saw level",
    "suboscvolume": "Sub oscillator level", "osctranspose": "Transpose", "suboscoctave": "Sub octave",
    "oscsync": "Oscillator sync", "pulsetune": "Pulse tuning", "sawtune": "Saw tuning",
    "pulsefinetune": "Pulse fine tuning", "sawfinetune": "Saw fine tuning", "polymode": "Voices",
    "_portamento": "Portamento", "tune": "Master tuning", "panic": "Panic",
}
OSCILLATORS = {"noisevolume", "pulsevolume", "sawvolume", "suboscvolume", "osctranspose",
               "suboscoctave", "oscsync", "pulsetune", "sawtune", "pulsefinetune", "sawfinetune",
               "polymode", "_portamento", "tune", "panic"}


class TalControls(Gtk.Box):
    def __init__(self, audio, lane, saved, save, mappings=()):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.set_tooltip_text("Edit TAL-Vocoder-2 plug-in parameters")
        self.audio, self.lane, self.saved, self.save = audio, lane, saved, save
        self.params = audio.tal_parameters(lane)
        # The host owns the routing. Discard legacy session and preset values
        # while keeping every editable parameter on its original VST ID.
        self.fixed = {i for i, p in enumerate(self.params) if p.flags & 2}
        self.mappings = mappings
        self.bind_control = None
        self.sliders = {}
        self.midi = {}
        for index, param in enumerate(self.params):
            key = str(param.id)
            if index in self.fixed:
                saved.pop(key, None)
            elif key in saved:
                audio.call("tal_set", lane, index, saved[key])
        self.set_no_show_all(True)
        self.connect("show", self.build)

    def store(self, index, value):
        param = self.params[index]
        key = str(param.id)
        if abs(value - param.initial) < 1e-6:
            self.saved.pop(key, None)
        else:
            self.saved[key] = value
        self.audio.call("tal_set", self.lane, index, value)
        self.save()

    def value(self, i):
        return self.saved.get(str(self.params[i].id), self.params[i].initial)

    def scale(self, index, title):
        param = self.params[index]

        def display(value):
            if param.name == b"polymode":
                return "Poly" if value >= .5 else "Mono"
            if param.name == b"osctranspose":
                return ("−1 oct", "Score", "+1 oct", "+2 oct")[int(value*3 + .5)]
            label = self.audio.call("tal_display", self.lane, index, value).decode()
            if param.steps:
                return label
            if re.fullmatch(r"-?\d+\.\d{7}", label):
                return f"{100*value:.1f}%"
            return label or f"{100*value:.1f}%"

        dial = Dial(title, 0, 1, self.value(index), param.initial, "",
                    step=1/param.steps if param.steps else .001, formatter=display)
        dial.midi_discrete = bool(param.steps)
        if param.name == b"_portamento":
            dial.set_tooltip_text("Choose Mono under Voices to slide smoothly between notes.")
        dial.connect("value-changed", lambda w: self.store(index, w.get_value()))
        self.sliders[index] = dial
        return dial

    def build(self, *_):
        if self.get_children():
            return
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.add(box)
        if not self.params:
            box.add(Gtk.Label(label="TAL-Vocoder-2 unavailable"))
            box.show_all()
            return
        header = Gtk.Box(spacing=6)
        header.add(Gtk.Label(label="TAL Vocoder", xalign=0))
        self.stack = Gtk.Stack()
        self.stack.set_vhomogeneous(False)
        tabs = Gtk.StackSwitcher(stack=self.stack)
        tabs.set_name(f"mic.{self.lane+1}.tal.tab")
        tabs.get_accessible().set_name("TAL parameter group")
        header.add(tabs)
        reset = Gtk.Button(label="Reset")
        reset.set_name(f"mic.{self.lane+1}.tal.reset")
        reset.set_tooltip_text("Reset TAL settings on this pane")
        reset.connect("clicked", self.reset)
        header.pack_end(reset, False, False, 0)
        box.add(header)
        box.add(self.stack)
        groups = {}
        for group in ("Vocoder", "Oscillators", "11-band EQ", "MIDI controllers"):
            grid = Gtk.Grid(column_spacing=5, row_spacing=2)
            self.stack.add_titled(grid, group, {"11-band EQ":"EQ", "MIDI controllers":"MIDI"}.get(group, group))
            groups[group] = grid
        rows = dict.fromkeys(groups, 0)
        groups["Vocoder"].attach(Gtk.Label(label="MIDI plays the synth · Edit its sound in Oscillators", xalign=0),
                                 0, 0, 6, 1)
        first = ("mod volume", "carrier volume", "volume", "esserintensity",
                 "enveloperelease", "harmonics", "compand", "chorus")
        order = {name: i for i, name in enumerate(first)}
        ordered = sorted(enumerate(self.params), key=lambda item:
                         order.get(item[1].name.decode(), len(first) + (item[1].name == b"unknown")))
        for i, param in ordered:
            if i in self.fixed:
                continue
            name = param.name.decode()
            midi = re.fullmatch(r"MIDI CC (\d+)\|(\d+)", name)
            if midi:
                self.midi[tuple(map(int, midi.groups()))] = i
                continue
            group = "Oscillators" if name in OSCILLATORS else "Vocoder"
            title = TITLES.get(name, name)
            if name.startswith("vocoderband") and name[11:].isdigit():
                group, title = "11-band EQ", f"Band {int(name[11:])+1}"
            control = self.scale(i, title)
            if self.bind_control:
                self.bind_control(i, control)
            row, column = divmod(rows[group], 6)
            top = 1 if group == "Vocoder" else 0
            caption = Gtk.Label(label=title, justify=Gtk.Justification.CENTER)
            caption.set_line_wrap(True)
            caption.set_max_width_chars(11)
            groups[group].attach(caption, column, top+row*2, 1, 1)
            groups[group].attach(control, column, top+row*2+1, 1, 1)
            rows[group] += 1
        if self.midi:
            self.midi_controls(groups["MIDI controllers"])
        box.show_all()

    def midi_controls(self, grid):
        channel = Gtk.SpinButton.new_with_range(1, 16, 1)
        number = Gtk.SpinButton.new_with_range(0, 129, 1)
        for row, (name, widget) in enumerate((("Channel", channel), ("Controller", number))):
            widget.set_name(f"mic.{self.lane+1}.tal.{name.lower()}")
            widget.midi_discrete = True
            widget.get_accessible().set_name("MIDI " + name.lower())
            grid.attach(Gtk.Label(label=name, xalign=0), 0, row, 1, 1)
            grid.attach(widget, 1, row, 1, 1)
        grid.attach(Gtk.Label(label="Value", xalign=0), 0, 2, 1, 1)
        values = Gtk.Stack()
        grid.attach(values, 1, 2, 1, 1)
        blank = Gtk.Label()
        values.add_named(blank, "empty")

        def mapped(i):
            return f"mic.{self.lane+1}.tal.{self.params[i].id}" in self.mappings

        def slider_for(i):
            if i not in self.sliders:
                slider = self.scale(i, "MIDI controller value")
                if self.bind_control:
                    self.bind_control(i, slider)
                values.add_named(slider, str(i))
                slider.show()
            return self.sliders[i]

        # A hardware binding still owns its parameter when the user edits another CC.
        for i in self.midi.values():
            if mapped(i):
                slider_for(i)
        self.midi_index = None

        def select(*_):
            index = self.midi.get((channel.get_value_as_int()-1, number.get_value_as_int()))
            previous = self.midi_index
            values.set_visible_child(slider_for(index) if index is not None else blank)
            self.midi_index = index
            if previous is not None and previous != index and not mapped(previous):
                self.sliders.pop(previous).destroy()
        channel.connect("value-changed", select)
        number.connect("value-changed", select)
        select()

    def robot_patch(self):
        patch = ARP_PATCH if self.lane == 0 else RESPONSE_PATCH
        return {str(p.id): patch[p.name.decode()] for p in self.params if p.name.decode() in patch}

    def restore(self, values):
        for i, param in enumerate(self.params):
            key = str(param.id)
            if key in self.saved or key in values:
                self.apply_parameter(i, values.get(key, param.initial))

    def apply_parameter(self, index, value):
        if index in self.fixed:
            return
        widget = self.sliders.get(index)
        if widget:
            widget.set_value(value)
        if abs(self.value(index)-value) > 1e-6:
            self.store(index, value)

    def reset(self, *_):
        self.restore({})
        self.save()
