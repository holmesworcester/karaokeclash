"""Performance faders and linked controls for the four independent compressors."""
from gi.repository import Gdk, GObject, Gtk

from audio import PARAMS
from audience import BACKING_BACKGROUND, BackingPane, MIC_COLORS, MIC_NAMES, PANE_BACKGROUNDS, Pane
from dial import Dial
from mic_fader import LevelFader, MicFader, MuteButton, SoloButton
from performance_controls import COMP, CONTROLS, DYNAMICS


COMPRESSOR_FIELDS = (
    ("threshold", " dB"), ("ratio", ":1"), ("attack", " ms"),
    ("release", " ms"), ("max_lift", " dB"), ("room_floor", " dB"),
)


BACKING_COLOR = 0x808080


def test_vocal_button(lane, control):
    """A persistent shortcut for the same test input as the mic setup window."""
    button = Gtk.ToggleButton(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    button.set_name(control.get_name())
    button.midi_origin = control
    title = f"{MIC_NAMES[lane]} mic · Test vocal"
    button.get_accessible().set_name(title)
    button.set_tooltip_text(title)
    icon = Gtk.DrawingArea()
    icon.set_size_request(15, 13)

    def draw(widget, cr):
        color = button.get_style_context().get_color(button.get_state_flags())
        cr.set_source_rgba(color.red, color.green, color.blue, color.alpha)
        cr.set_line_width(1.25)
        cr.move_to(4.5, 10)
        cr.line_to(4.5, 12)
        cr.move_to(2.5, 12)
        cr.line_to(6.5, 12)
        cr.move_to(1, 5.5)
        cr.curve_to(1, 11.5, 8, 11.5, 8, 5.5)
        cr.stroke()
        cr.set_line_width(3.6)
        cr.set_line_cap(1)
        cr.move_to(4.5, 2.5)
        cr.line_to(4.5, 5.7)
        cr.stroke()
        cr.move_to(10, 3)
        cr.line_to(15, 6.5)
        cr.line_to(10, 10)
        cr.close_path()
        cr.fill()

    icon.connect("draw", draw)
    button.add(icon)
    style = Gtk.CssProvider()
    style.load_from_data(b"""
        button {min-width:17px; min-height:17px; padding:0; border-radius:2px; background:#141617;
                color:#c5cccb; border:1px solid #323738;}
        button:hover {background:#303739; color:white;}
        button:checked {background:#f4b46d; color:#17191a; border-color:#815926;}
        button:disabled {color:#646967;}
    """)
    button.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)
    control.bind_property("sensitive", button, "sensitive", GObject.BindingFlags.SYNC_CREATE)
    button.set_active(control.get_active())
    control.connect("toggled", lambda w: button.set_active(w.get_active()))

    def toggle(w):
        if w.get_active() != control.get_active():
            control.set_active(w.get_active())
            w.set_active(control.get_active())

    button.connect("toggled", toggle)
    return button


def fader_strip(name, color, volume, mute, solo, bg=None, test=None):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    box.set_size_request(67, -1)
    bg_hex = color if bg is None else bg
    style = Gtk.CssProvider()
    style.load_from_data(f"box {{ background-color: #{bg_hex:06x}; padding-bottom: 4px; }}".encode())
    box.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)
    box.pack_start(volume, True, True, 0)
    btns = Gtk.Box(spacing=3, halign=Gtk.Align.CENTER)
    btns.pack_start(test if test is not None else Gtk.Box(width_request=19), False, False, 0)
    btns.pack_start(mute, False, False, 0)
    btns.pack_start(solo, False, False, 0)
    box.pack_start(btns, False, False, 0)
    return box


def dock_row(name, preview, strip):
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    row.get_accessible().set_name(name)
    preview.set_size_request(143, 102)
    row.pack_start(preview, True, True, 0)
    row.pack_start(strip, False, False, 0)
    return row


def backing_strip(desk):
    """One instrumental return for all backing sources and song changes."""
    volume = desk.backing_volume = LevelFader(
        BACKING_COLOR, "backing.volume", "Backing volume", bg=BACKING_BACKGROUND
    )
    value = desk.session.get("backing_volume", 100)
    volume.set_value(value if isinstance(value, (int, float)) and 0 <= value <= 200 else 100)
    volume.set_tooltip_text("Instrumental volume for all songs. 100% plays at the original level.")
    mute = desk.backing_mute = MuteButton(BACKING_COLOR, "backing.mute", "Mute backing")
    mute.set_tooltip_text("Mute just the instrumental. The song and singers keep going.")
    mute.set_active(desk.session.get("backing_muted") is True)
    solo = desk.backing_solo = SoloButton(BACKING_COLOR, "backing.solo", "Solo backing")
    solo.set_tooltip_text("Solo the instrumental. Hold Ctrl or Shift to solo more than one.")
    solo.set_active(desk.session.get("backing_solo") is True)
    return fader_strip("Backing", BACKING_COLOR, volume, mute, solo, bg=BACKING_BACKGROUND)


class MicMix(Gtk.Box):
    def __init__(self, desk):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=1, homogeneous=True)
        self.desk = desk
        self._updating_solo = False
        self.set_size_request(210, -1)
        style = Gtk.CssProvider()
        style.load_from_data(b"box { background-color: #17191a; }")
        self.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)

        backing_preview = BackingPane(desk)
        self.previews = [backing_preview]
        self.pack_start(dock_row("Backing", backing_preview, backing_strip(desk)), True, True, 0)
        self.volumes = []
        self.mutes = []
        self.solos = []
        self.solo = None
        self.setup_buttons = []
        self.test_buttons = []
        for lane, name in enumerate(MIC_NAMES):
            strip = desk.strips[lane]
            fader = MicFader(lane)
            fader.set_value(strip["volume"])
            mute = MuteButton(MIC_COLORS[lane], f"mic.{lane + 1}.mute", name + " mic mute")
            mute.set_active(strip["mic_muted"])
            solo = SoloButton(MIC_COLORS[lane], f"mic.{lane + 1}.solo", name + " mic solo")
            solo.set_tooltip_text(f"Solo {name} mic. Hold Ctrl or Shift to solo more than one.")
            solo.set_active(strip.get("mic_solo") is True)
            # Keep the mic.<n>.setup MIDI/automation action available cleanly.
            setup = Gtk.Button(label="…")
            setup.set_name(f"mic.{lane + 1}.setup")
            setup.get_accessible().set_name(name + " mic setup")
            setup.connect("clicked", lambda _, i=lane: desk.mic_setups[i].present())
            self.setup_buttons.append(setup)
            preview = Pane(desk, lane)
            self.previews.append(preview)
            test = test_vocal_button(lane, desk.test.buttons[lane])
            self.test_buttons.append(test)
            panel = dock_row(
                name, preview, fader_strip(name, MIC_COLORS[lane], fader, mute, solo, bg=PANE_BACKGROUNDS[lane], test=test)
            )
            panel.get_accessible().set_description(name + " microphone volume")
            self.pack_start(panel, True, True, 0)
            self.volumes.append(fader)
            self.mutes.append(mute)
            self.solos.append(solo)

        self.apply_mix(save=False)
        for fader in (desk.backing_volume, *self.volumes):
            fader.connect("value-changed", lambda _: self.apply_mix(save=True))
        for mute in (desk.backing_mute, *self.mutes):
            mute.connect("toggled", lambda _: self.apply_mix(save=True))
        for solo in (desk.backing_solo, *self.solos):
            solo.connect("toggled", self.on_solo)

        self.shared = grid = Gtk.Grid(column_spacing=5, row_spacing=1, column_homogeneous=True)
        self.compression = {}
        self.dynamics = {}
        enable = Gtk.CheckButton(label="Compress all mics")
        grid.attach(enable, 0, 0, 3, 1)
        grid.attach(desk.test.all_button, 3, 0, 2, 1)
        enable.set_name("mic.all.compressor.enabled")
        self.compression["enabled"] = enable
        link_mics(enable, [strip["enabled"] for strip in desk.compressor_controls])
        reset = Gtk.Button(label="Calibrated defaults")
        reset.set_name("mic.all.reset_dynamics")
        reset.set_tooltip_text("Reset compressor, room floor, gate and limiter on all four mics to calibrated 100% defaults.")
        reset.connect("clicked", lambda _: self.reset_dynamics())
        grid.attach(reset, 5, 0, 3, 1)

        # These dials are the persistent MIDI targets. The performance bank displays
        # a face on the same adjustment for each control the version calls for.
        reverb = [rack.bindings["reverb"][2].__self__ for rack in desk.preset_controls[:3]]
        self.backing = {}
        self.backing_mics = (1, 2, 3)
        self.backing_refresh = []
        for pos, ((key, unit), (_, _, lo, hi, neutral)) in enumerate(zip(COMPRESSOR_FIELDS, COMP)):
            label = PARAMS[8 + pos][0]
            dial = Dial("All mics compressor " + label, lo, hi, neutral, neutral, unit)
            dial.set_name("mic.all.compressor." + key)
            grid.attach(Gtk.Label(label=label), pos, 1, 1, 1)
            grid.attach(dial, pos, 2, 1, 1)
            widgets = [strip[key] for strip in desk.compressor_controls]
            self.compression[key] = dial
            link_mics(dial, widgets)
            self.add_backing("compressor." + key, widgets[:3], unit, pos + 1)
        for offset, (key, title, lo, hi, neutral, off) in enumerate(DYNAMICS):
            col = len(COMPRESSOR_FIELDS) + offset
            short = title.removesuffix(" dB")
            dial = Dial("All mics " + short.lower(), lo, hi, neutral, neutral, " dB",
                        formatter=lambda v, off=off: "Off" if v == off else f"{v:.0f} dB")
            dial.set_name("mic.all." + key)
            grid.attach(Gtk.Label(label=short), col, 1, 1, 1)
            grid.attach(dial, col, 2, 1, 1)
            widgets = [strip[key] for strip in desk.dynamics_controls]
            self.dynamics[key] = dial
            link_mics(dial, widgets)
        self.add_backing("reverb", reverb, "%", 0)
        grid.show_all()

    def reset_dynamics(self):
        self.compression["enabled"].set_active(True)
        for key, _, _, _, default in COMP:
            self.compression[key].set_value(default)
        for key, _, _, _, default, _ in DYNAMICS:
            self.dynamics[key].set_value(default)

    def solo_mic(self, lane):
        """Temporarily isolate one mic with backing, preserving the dock solo group."""
        self.solo = lane
        self.apply_mix()

    def on_solo(self, button):
        if self._updating_solo:
            return
        if button.get_active():
            ok, state = Gtk.get_current_event_state()
            additive = bool(ok and (state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK)))
            if not additive:
                self._updating_solo = True
                try:
                    for other in (self.desk.backing_solo, *self.solos):
                        if other is not button and other.get_active():
                            other.set_active(False)
                finally:
                    self._updating_solo = False
        self.apply_mix(save=True)

    def apply_mix(self, save=False):
        desk = self.desk
        solos = (desk.backing_solo, *self.solos)
        any_solo = self.solo is None and any(button.get_active() for button in solos)

        backing_muted = desk.backing_mute.get_active()
        backing_solo = desk.backing_solo.get_active()
        backing_level = desk.backing_volume.get_value()
        backing_silent = backing_muted or (any_solo and not backing_solo)
        desk.backing_volume.show_muted(backing_silent)
        desk.audio.call("backing_volume", 0 if backing_silent else backing_level / 100)
        if save:
            desk.session.update(
                backing_volume=backing_level,
                backing_muted=backing_muted,
                backing_solo=backing_solo,
            )

        for i, (fader, mute, solo) in enumerate(zip(self.volumes, self.mutes, self.solos)):
            muted = mute.get_active()
            soloed = solo.get_active()
            level = fader.get_value()
            silent = muted or self.solo not in (None, i) or (any_solo and not soloed)
            fader.show_muted(silent)
            desk.strips[i].update(volume=level, mic_muted=muted, mic_solo=soloed)
            desk.audio.call("mic_volume", i, 0 if silent else level / 100)

        if save:
            desk.save()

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
