"""Performance faders and linked controls for the four independent compressors."""
from gi.repository import Gtk

from audio import PARAMS
from audience import MIC_NAMES, mic_panel
from dial import Dial
from mic_fader import LevelFader, MicFader
from performance_controls import CONTROLS


COMPRESSOR_FIELDS = (
    ("threshold", " dB"), ("ratio", ":1"), ("attack", " ms"),
    ("release", " ms"), ("max_lift", " dB"), ("room_floor", " dB"),
)


def backing_strip(desk):
    """One instrumental return for all backing sources and song changes."""
    color = 0x24716F
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_end=3)
    style = Gtk.CssProvider()
    style.load_from_data(f"""
        box {{ background-color: #{color:06x}; border-top: 7px solid #{color:06x}; }}
        button {{ background: #164947; color: white; padding: 0 3px; border: 0; }}
        button:hover {{ background: #113e3d; }}
        button:checked {{ background: #a73131; color: white; }}
    """.encode())
    volume = desk.backing_volume = LevelFader(color, "backing.volume", "Backing volume")
    value = desk.session.get("backing_volume", 100)
    volume.set_value(value if isinstance(value, (int, float)) and 0 <= value <= 200 else 100)
    volume.set_tooltip_text("Instrumental volume for all songs. 100% plays at the original level.")
    mute = desk.backing_mute = Gtk.ToggleButton(margin_top=2, margin_bottom=2, margin_start=3, margin_end=3)
    mute.set_name("backing.mute")
    mute.get_accessible().set_name("Mute backing")
    mute.set_tooltip_text("Mute just the instrumental. The song and singers keep going.")
    mute.set_active(desk.session.get("backing_muted") is True)
    for widget in (box, mute):
        widget.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)

    def update(widget=None):
        muted = mute.get_active()
        level = volume.get_value()
        volume.show_muted(muted)
        mute.set_label("Muted" if muted else "Mute")
        desk.audio.call("backing_volume", 0 if muted else level / 100)
        if widget is not None:
            desk.session.update(backing_volume=level, backing_muted=muted)
            desk.save()

    update()
    volume.connect("value-changed", update)
    mute.connect("toggled", update)
    box.pack_start(volume, True, True, 0)
    box.pack_start(mute, False, False, 0)
    box.pack_start(Gtk.Label(label="Backing", height_request=30, margin_start=5, margin_end=5), False, False, 0)
    return box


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
