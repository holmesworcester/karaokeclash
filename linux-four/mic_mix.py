"""Performance faders and linked controls for the four independent compressors."""
from gi.repository import Gtk

from audio import PARAMS
from audience import MIC_NAMES, mic_panel
from dial import Dial
from mic_fader import MicFader
from performance_controls import CONTROLS


COMPRESSOR_FIELDS = (
    ("threshold", " dB"), ("ratio", ":1"), ("attack", " ms"),
    ("release", " ms"), ("max_lift", " dB"), ("room_floor", " dB"),
)


class MicMix(Gtk.Box):
    def __init__(self, desk):
        super().__init__(spacing=1)
        self.volumes = []
        for lane, name in enumerate(MIC_NAMES):
            strip = desk.strips[lane]
            fader = MicFader(lane)
            fader.set_value(strip["volume"])
            desk.audio.call("mic_volume", lane, strip["volume"] / 100)

            def change(widget, i=lane):
                value = widget.get_value()
                desk.strips[i]["volume"] = value
                desk.audio.call("mic_volume", i, value / 100)
                desk.save()

            fader.connect("value-changed", change)
            strip_box = Gtk.Box()
            strip_box.pack_start(fader, True, True, 0)
            panel = mic_panel(lane, strip_box)
            panel.get_accessible().set_description(name + " microphone volume")
            panel.set_tooltip_text(name + " mic volume · 100% is unity\nThe track shows the input level before the fader. It needs Live or Hear.")
            self.pack_start(panel, False, True, 0)
            self.volumes.append(fader)

        self.shared = grid = Gtk.Grid(column_spacing=5, row_spacing=1, column_homogeneous=True)
        self.compression = {}
        enable = Gtk.CheckButton(label="Compress all mics")
        grid.attach(enable, 0, 0, 6, 1)
        enable.set_name("mic.all.compressor.enabled")
        self.compression["enabled"] = enable
        link_mics(enable, [strip["enabled"] for strip in desk.compressor_controls])

        # These dials are the persistent MIDI targets. The performance bank displays
        # a face on the same adjustment for each control the version calls for.
        reverb = [rack.bindings["reverb"][2].__self__ for rack in desk.preset_controls[:3]]
        self.backing = {}
        self.backing_mics = (1, 2, 3)
        self.backing_refresh = []
        for pos, (key, unit) in enumerate(COMPRESSOR_FIELDS):
            label, lo, hi, neutral = PARAMS[8 + pos]
            dial = Dial("All mics compressor " + label, lo, hi, neutral, neutral, unit)
            dial.set_name("mic.all.compressor." + key)
            grid.attach(Gtk.Label(label=label), pos, 1, 1, 1)
            grid.attach(dial, pos, 2, 1, 1)
            widgets = [strip[key] for strip in desk.compressor_controls]
            self.compression[key] = dial
            link_mics(dial, widgets)
            self.add_backing("compressor." + key, widgets[:3], unit, pos + 1)
        self.add_backing("reverb", reverb, "%", 0)
        grid.show_all()

    def add_backing(self, key, widgets, unit, column):
        ident = "mic.backing." + key
        title, lo, hi, neutral = CONTROLS[ident]
        dial = Dial(title, lo, hi, neutral, neutral, unit)
        dial.set_name(ident)
        dial.set_no_show_all(True)
        self.shared.attach(dial, column, 3, 1, 1)
        self.backing[key] = dial
        def members():
            return [widgets[mic-1] for mic in self.backing_mics]
        self.backing_refresh.append(link_mics(dial, widgets, members))

    def set_backing_mics(self, mics):
        if mics == self.backing_mics:
            return
        self.backing_mics = mics
        for refresh in self.backing_refresh:
            refresh()


def link_mics(shared, widgets, members=None):
    toggle = isinstance(shared, Gtk.ToggleButton)
    read = Gtk.ToggleButton.get_active if toggle else Gtk.Range.get_value
    write = Gtk.ToggleButton.set_active if toggle else Gtk.Range.set_value
    signal = "toggled" if toggle else "value-changed"
    updating = False

    def refresh(*_):
        if updating:
            return
        targets = members() if members else widgets
        shared.set_sensitive(bool(targets))
        if not targets:
            return
        first, *others = [read(w) for w in targets]
        with shared.handler_block(handler):
            write(shared, first)
        mixed = any(v != first for v in others)
        if toggle:
            shared.set_inconsistent(mixed)
        else:
            shared.mixed = mixed

    def apply(value):
        nonlocal updating
        updating = True
        try:
            for target in (members() if members else widgets):
                write(target, value)
        finally:
            updating = False
        refresh()

    handler = shared.connect(signal, lambda w: apply(read(w)))
    if not toggle:
        shared.linked_write = apply
    for target in widgets:
        target.connect(signal, refresh)
    refresh()
    return refresh
