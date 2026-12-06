"""Performance faders and linked controls for the four independent compressors."""
from gi.repository import Gtk

from audio import PARAMS
from audience import MIC_NAMES, mic_panel
from dial import Dial


COMPRESSOR_FIELDS = (
    ("threshold", " dB"), ("ratio", ":1"), ("attack", " ms"),
    ("release", " ms"), ("max_lift", " dB"), ("room_floor", " dB"),
)


class MicMix(Gtk.Box):
    def __init__(self, desk):
        super().__init__(spacing=8)
        self.volumes = []
        self.add(Gtk.Label(label="Mic volumes"))
        for lane, name in enumerate(MIC_NAMES):
            strip = desk.strips[lane]
            fader = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 200, 1)
            fader.set_name(f"mic.{lane + 1}.volume")
            fader.get_accessible().set_name(name + " mic volume")
            fader.connect("format-value", lambda _, value: f"{value:.0f}%")
            fader.set_value_pos(Gtk.PositionType.RIGHT)
            fader.set_size_request(95, -1)
            fader.set_value(strip["volume"])
            desk.audio.call("mic_volume", lane, strip["volume"] / 100)

            def change(widget, i=lane):
                value = widget.get_value()
                desk.strips[i]["volume"] = value
                desk.audio.call("mic_volume", i, value / 100)
                desk.save()

            fader.connect("value-changed", change)
            strip_box = Gtk.Box(spacing=4)
            strip_box.add(Gtk.Label(label=str(lane + 1)))
            strip_box.pack_start(fader, True, True, 0)
            panel = mic_panel(lane, strip_box)
            panel.get_accessible().set_name(name + " fader strip")
            panel.set_tooltip_text(name + " mic volume · 100% is unity")
            self.pack_start(panel, True, True, 0)
            self.volumes.append(fader)

        button = Gtk.MenuButton(label="All mic compression…")
        button.set_name("mic.all.compressor.open")
        pop = Gtk.Popover.new(button)
        button.set_popover(pop)
        self.pack_end(button, False, False, 0)
        grid = Gtk.Grid(margin=8, column_spacing=6, row_spacing=4)
        pop.add(grid)
        self.compression = {}
        self.syncing = False
        enable = Gtk.CheckButton(label="Compress all mics")
        grid.attach(enable, 0, 0, 4, 1)
        self.link("enabled", enable, desk.compressor_controls, "toggled")
        for pos, (key, unit) in enumerate(COMPRESSOR_FIELDS):
            label, lo, hi, neutral = PARAMS[8 + pos]
            dial = Dial("All mics compressor " + label, lo, hi, neutral, neutral, unit)
            grid.attach(Gtk.Label(label=label), pos, 1, 1, 1)
            grid.attach(dial, pos, 2, 1, 1)
            self.link(key, dial, desk.compressor_controls, "value-changed")
        grid.show_all()

    def link(self, key, shared, strips, signal):
        widgets = [strip[key] for strip in strips]
        enabled = key == "enabled"
        read = (lambda w: w.get_active()) if enabled else (lambda w: w.get_value())
        write = (lambda w, v: w.set_active(v)) if enabled else (lambda w, v: w.set_value(v))

        def refresh(*_):
            if self.syncing:
                return
            values = [read(w) for w in widgets]
            mixed = any(v != values[0] for v in values)
            with shared.handler_block(handler):
                write(shared, values[0])
            if enabled:
                shared.set_inconsistent(mixed)
            else:
                shared.formatter = (lambda _: "Mixed") if mixed else None
                shared.queue_draw()

        def apply(widget):
            self.syncing = True
            try:
                for target in widgets:
                    write(target, read(widget))
            finally:
                self.syncing = False
            refresh()

        shared.set_name("mic.all.compressor." + key)
        self.compression[key] = shared
        handler = shared.connect(signal, apply)
        for w in widgets:
            w.connect(signal, refresh)
        refresh()
