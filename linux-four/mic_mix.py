"""Five-channel performance dock: Backing + 4 mics with previews, faders, mutes, solos and test vocals."""
from gi.repository import Gdk, GObject, Gtk

from audience import BACKING_BACKGROUND, BackingPane, MIC_COLORS, MIC_NAMES, PANE_BACKGROUNDS, Pane
from mic_fader import LevelFader, MicFader, MuteButton, SoloButton


COMPRESSOR_FIELDS = (
    ("threshold", " dB"), ("ratio", ":1"), ("attack", " ms"),
    ("release", " ms"), ("makeup", " dB"), ("room_floor", " dB"),
)


BACKING_COLOR = 0x808080


def test_vocal_button(lane, control):
    """Compact 5-bar waveform toggle for extracted test vocals on a mic or all mics."""
    button = Gtk.ToggleButton(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    button.set_name(control.get_name())
    button.midi_origin = control
    title = "All test vocals" if lane is None else f"{MIC_NAMES[lane]} mic · Test vocal"
    button.get_accessible().set_name(title)
    button.set_tooltip_text(title)
    icon = Gtk.DrawingArea()
    icon.set_size_request(14, 13)

    def draw(widget, cr):
        color = button.get_style_context().get_color(button.get_state_flags())
        cr.set_source_rgba(color.red, color.green, color.blue, color.alpha)
        cr.set_line_width(1.5)
        cr.set_line_cap(1)
        for x, y0, y1 in ((2.0, 5.1, 7.9), (4.6, 2.7, 10.3), (7.1, 4.2, 8.8), (9.6, 2.0, 11.0), (12.1, 4.9, 8.1)):
            cr.move_to(x, y0)
            cr.line_to(x, y1)
        cr.stroke()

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
    test_all = desk.backing_test_all = test_vocal_button(None, desk.test.all_button)
    return fader_strip("Backing", BACKING_COLOR, volume, mute, solo, bg=BACKING_BACKGROUND, test=test_all)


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
            others = self.solo not in (None, i) or (any_solo and not soloed)
            fader.show_muted(muted or others)
            desk.strips[i].update(volume=level, mic_muted=muted, mic_solo=soloed)
            desk.audio.call("mic_volume", i, 0 if others else level / 100)
            desk.audio.call("mic_mute", i, muted)

        if save:
            desk.save()
