"""The performance dock: Backing and 4 mics with previews, faders, mutes, solos, test vocals and record arms, and the singers' screen."""
from gi.repository import GObject, Gtk

from audience import BACKING_BACKGROUND, BackingPane, MIC_COLORS, MIC_NAMES, PANE_BACKGROUNDS, Pane
from mic_fader import AutoLevelButton, LevelFader, MicFader, MuteButton, SoloButton, adding_to_group
from stage_panel import ScreenPreview, crowd_strip


COMPRESSOR_FIELDS = (
    ("threshold", " dB"), ("ratio", ":1"), ("attack", " ms"),
    ("release", " ms"), ("makeup", " dB"), ("room_floor", " dB"),
)


BACKING_COLOR = 0x808080
MASTER_COLOR = 0xC9CDCA


def test_vocal_button(lane, control):
    """Compact 5-bar waveform toggle for extracted test vocals on a mic or all mics."""
    button = Gtk.ToggleButton(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    button.set_name(control.get_name())
    button.midi_origin = control
    title = "All test vocals" if lane is None else f"{MIC_NAMES[lane]} mic · Test vocal"
    tip = (
        "All test vocals — Play every assigned rehearsal vocal through its live mic chain"
        if lane is None
        else f"{MIC_NAMES[lane]} mic test vocal — Play this mic's extracted rehearsal vocal through its effects"
    )
    button.get_accessible().set_name(title)
    button.set_tooltip_text(tip)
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


def fader_strip(name, color, volume, mute, solo, bg=None, test=None, takes=()):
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
    # Backing has nothing to record. An empty row keeps its fader level with the mics'.
    row = Gtk.Box(spacing=3, halign=Gtk.Align.CENTER, height_request=19)
    for button in takes:
        row.pack_start(button, False, False, 0)
    box.pack_start(row, False, False, 0)
    return box


class StagePreview(Pane):
    """This mic's own part of the singers' screen, exactly as the room sees it."""

    def draw_pane(self, widget, ctx):
        show = getattr(self.desk, "stage_show", None)
        if show and show.draw(ctx, self.get_allocated_width(), self.get_allocated_height(), self.index):
            return False
        return super().draw_pane(widget, ctx)


def dock_row(name, preview, *strips):
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    row.get_accessible().set_name(name)
    preview.set_size_request(212 - 67 * (len(strips) - 1), 126)
    row.pack_start(preview, True, True, 0)
    for strip in strips:
        row.pack_start(strip, False, False, 0)
    return row


def master_strip(desk):
    """The room's volume: everything at once, before the output ceiling. The meter shows what leaves the desk."""
    volume = desk.master_volume = LevelFader(MASTER_COLOR, "master.volume", "Master volume", bg=BACKING_BACKGROUND)
    volume.get_adjustment().set_upper(100)
    default = desk.mic_defaults()["master_volume"]
    value = desk.session.get("master_volume", default)
    volume.set_value(value if isinstance(value, (int, float)) and 0 <= value <= 100 else default)
    volume.set_tooltip_text("Master volume. Sets how loud the room is and leaves the mix as it is. 50% is 6 dB down, 25% is 12 dB.")
    strip = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    strip.set_size_request(67, -1)
    label = Gtk.Label(label="Master", height_request=44)  # As tall as the buttons under the other faders.
    label.get_style_context().add_class("screen-title")
    strip.pack_start(volume, True, True, 0)
    strip.pack_start(label, False, False, 0)
    return strip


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
        self.set_size_request(279, -1)
        style = Gtk.CssProvider()
        style.load_from_data(b"box { background-color: #17191a; }")
        self.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)

        backing_preview = BackingPane(desk)
        self.previews = [backing_preview]
        self.pack_start(dock_row("Backing", backing_preview, master_strip(desk), backing_strip(desk)), True, True, 0)
        self.volumes = []
        self.mutes = []
        self.solos = []
        self.auto_levels = []
        self.solo = None
        self.test_buttons = []
        self.mic_rows = []
        for lane, name in enumerate(MIC_NAMES):
            strip = desk.strips[lane]
            fader = MicFader(lane)
            fader.set_value(strip["volume"])
            mute = MuteButton(MIC_COLORS[lane], f"mic.{lane + 1}.mute", name + " mic mute")
            mute.set_tooltip_text(f"Mute the {name} mic. Click to silence or unmute this singer.")
            mute.set_active(strip["mic_muted"])
            solo = SoloButton(MIC_COLORS[lane], f"mic.{lane + 1}.solo", name + " mic solo")
            solo.set_tooltip_text(f"Solo {name} mic. Hold Ctrl or Shift to solo more than one.")
            solo.set_active(strip.get("mic_solo") is True)
            auto_level = AutoLevelButton(MIC_COLORS[lane], f"mic.{lane + 1}.auto_level", name + " mic auto level")
            auto_level.set_tooltip_text(
                f"Auto-level the {name} mic. Automatically match the singer's volume in real time "
                "as people switch mics or change stance. Off holds the mic's fixed default level."
            )
            auto_level.set_active(strip.get("auto_level", True) is not False)
            preview = StagePreview(desk, lane)
            self.previews.append(preview)
            test = test_vocal_button(lane, desk.test.buttons[lane])
            self.test_buttons.append(test)
            panel = dock_row(
                name, preview, fader_strip(name, MIC_COLORS[lane], fader, mute, solo, bg=PANE_BACKGROUNDS[lane], test=test,
                                           takes=(desk.overdub.arms[lane], desk.overdub.plays[lane], auto_level))
            )
            panel.get_accessible().set_description(name + " microphone volume")
            self.pack_start(panel, True, True, 0)
            self.mic_rows.append(panel)
            self.volumes.append(fader)
            self.mutes.append(mute)
            self.solos.append(solo)
            self.auto_levels.append(auto_level)
        screen = ScreenPreview(desk)
        self.previews.append(screen)
        self.pack_start(dock_row("Screen", screen, crowd_strip(desk)), True, True, 0)

        # Off, whoever sings or raps stands out from the music. On, every song keeps its own balance.
        self.studio = Gtk.ToggleButton()
        self.studio.set_name("desk.studio_mics")
        self.studio.set_active(desk.session.get("studio_mics") is True)
        self.apply_mix(save=False)
        self.studio.connect("toggled", lambda _: self.apply_mix(save=True))
        for fader in (desk.master_volume, desk.backing_volume, *self.volumes):
            fader.connect("value-changed", lambda _: self.apply_mix(save=True))
        for mute in (desk.backing_mute, *self.mutes):
            mute.connect("toggled", lambda _: self.apply_mix(save=True))
        for solo in (desk.backing_solo, *self.solos):
            solo.connect("toggled", self.on_solo)
        for auto_level in self.auto_levels:
            auto_level.connect("toggled", lambda _: self.apply_mix(save=True))

    def solo_mic(self, lane):
        """Temporarily isolate one mic with backing, preserving the dock solo group."""
        self.solo = lane
        self.apply_mix()

    def on_solo(self, button):
        if self._updating_solo:
            return
        if button.get_active():
            if not adding_to_group():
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
        solos = (desk.backing_solo, *(self.solos[i] for i in desk.active_mics))
        any_solo = self.solo is None and any(button.get_active() for button in solos)

        backing_muted = desk.backing_mute.get_active()
        backing_solo = desk.backing_solo.get_active()
        backing_level = desk.backing_volume.get_value()
        backing_silent = backing_muted or (any_solo and not backing_solo)
        desk.backing_volume.show_muted(backing_silent)
        desk.audio.call("backing_volume", 0 if backing_silent else backing_level / 100)
        master = desk.master_volume.get_value()
        desk.audio.call("master_volume", master / 100)
        studio = self.studio.get_active()
        desk.audio.call("studio_mics", studio)
        if save:
            desk.session.update(
                studio_mics=studio,
                master_volume=master,
                backing_volume=backing_level,
                backing_muted=backing_muted,
                backing_solo=backing_solo,
            )

        for i, (fader, mute, solo, auto_level) in enumerate(zip(self.volumes, self.mutes, self.solos, self.auto_levels)):
            muted = mute.get_active()
            soloed = solo.get_active()
            auto_on = auto_level.get_active()
            level = fader.get_value()
            others = i not in desk.active_mics or self.solo not in (None, i) or (any_solo and not soloed)
            fader.show_muted(muted or others or desk.overdub.left_out(i))
            desk.strips[i].update(volume=level, mic_muted=muted, mic_solo=soloed, auto_level=auto_on)
            desk.audio.call("mic_volume", i, 0 if others else level / 100)
            desk.audio.call("mic_mute", i, muted or i not in desk.active_mics)
            desk.audio.call("mic_auto_level", i, auto_on)

        if hasattr(desk, "chains_view"):
            desk.chains_view.sync_levels()

        if save:
            desk.save()
