"""Full-window performance desk, with detailed routing and effects in setup."""
from gi.repository import GObject, Gtk, Pango
from mic_mix import MicMix

VERTICAL = Gtk.Orientation.VERTICAL


def skin(window):
    window.set_name("performance-desk")
    css = Gtk.CssProvider()
    css.load_from_data(b"""
      #performance-desk, #performance-desk box, #performance-desk stack,
      #performance-desk viewport {background-color:#333637;color:#f0eeea;}
      #performance-desk button, #performance-desk entry, #performance-desk spinbutton,
      #performance-desk combobox, #performance-desk treeview, #performance-desk list,
      #performance-desk list row {background-image:none;background-color:#292c2d;color:#f0eeea;
        border-radius:0;box-shadow:none;text-shadow:none;border-color:#343738;}
      #performance-desk button {min-height:26px;min-width:20px;padding:2px 6px;}
      #performance-desk button:hover {background-color:#414646;}
      #performance-desk treeview:selected, #performance-desk row:selected,
      #performance-desk button:checked {background-color:#475153;color:white;}
      #performance-desk label {color:inherit;}
      #performance-desk treeview {padding:4px;}
      #performance-desk #desk-transport, #performance-desk #desk-transport button {
        background-color:#252829;border:0;}
      #performance-desk #desk-transport button:hover {background-color:#464a4b;}
      #performance-desk #desk-transport button:checked {background-color:#596567;}
      #performance-desk #pane-heading {background-color:#3b3f40;padding:3px 8px;}
      #performance-desk separator {background:#555a59;min-width:1px;}
    """)
    Gtk.StyleContext.add_provider_for_screen(window.get_screen(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)


def mic_setup(desk):
    """Keep canonical DSP and MIDI targets available while the rack is closed."""
    window = Gtk.Window(title="Mic setup", transient_for=desk.window, destroy_with_parent=True)
    window.set_default_size(900, 630)
    window.connect("delete-event", lambda w, _: w.hide_on_delete())
    window.connect("key-press-event", desk.transport_key)
    box = Gtk.Box(orientation=VERTICAL, spacing=8, margin=8)
    window.add(box)
    stack = Gtk.Stack()
    choose = Gtk.ComboBoxText()
    choose.set_name("desk.mic_rack")
    choose.get_accessible().set_name("Microphone to configure")
    for i, label in enumerate(("Mic 1", "Mic 2", "Mic 3", "Mic 4")):
        choose.append(str(i), label)
        stack.add_named(desk.cell(i), str(i))
    choose.connect("changed", lambda w: stack.set_visible_child_name(w.get_active_id()))
    choose.set_active(0)
    desk.mic_mix = MicMix(desk)
    box.pack_start(choose, False, False, 0)
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    contents = Gtk.Box(orientation=VERTICAL, spacing=12)
    contents.pack_start(stack, False, False, 0)
    contents.pack_start(desk.mic_mix.shared, False, False, 0)
    scroll.add(contents)
    box.pack_start(scroll, True, True, 0)
    box.show_all()
    # DJ controls render in the version bank. Their original widgets remain the
    # hardware and audio targets, including when a take exposes only one of them.
    desk.midi_map.discover(desk.dj)
    desk.midi_map.discover(box)
    desk.rack_picker = choose
    return window


def settings_menu(desk, import_button):
    menu = Gtk.MenuButton()
    menu.set_name("desk.settings")
    menu.set_image(Gtk.Image.new_from_icon_name("open-menu-symbolic", Gtk.IconSize.BUTTON))
    menu.set_tooltip_text("Desk settings")
    menu.get_accessible().set_name("Desk settings")
    pop = Gtk.Popover.new(menu)
    settings = Gtk.Box(orientation=VERTICAL, spacing=4, margin=7)
    for label, ident, action in (
        ("Audio I/O…", "desk.audio_io", desk.devices),
        ("Audience window", "desk.audience", desk.show_stage),
        ("Mic setup…", "desk.mic_setup", desk.mic_setup.present),
    ):
        item = Gtk.Button(label=label)
        item.set_name(ident)
        def activate(_, fn=action):
            pop.popdown()
            fn()
        item.connect("clicked", activate)
        settings.add(item)
    desk.key_editor_button.connect("clicked", lambda _: pop.popdown())
    settings.add(desk.key_editor_button)
    settings.add(import_button)
    launch = Gtk.Box(spacing=4)
    for widget in (desk.room_back, Gtk.Label(label="Launch on"), desk.quant, desk.room_forward):
        launch.add(widget)
    settings.add(launch)
    desk.status.set_max_width_chars(50)
    desk.status.set_line_wrap(True)
    settings.add(desk.status)
    pop.add(settings)
    menu.set_popover(pop)
    settings.show_all()
    return menu


def arrange(desk, outer, header, import_button):
    desk.mic_setup = mic_setup(desk)
    desk.playlist.bind_library(desk.library)
    desk.settings_menu = settings_menu(desk, import_button)
    header.set_name("desk-transport")
    header.set_border_width(3)
    desk.now = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=28)
    lead = Gtk.ComboBoxText()
    lead.set_name("desk.lead_vocal_mode")
    lead.get_accessible().set_name("Lead vocal mode")
    lead.set_model(desk.vocal_modes[3].get_model())
    lead.set_id_column(1)
    desk.vocal_modes[3].bind_property("active", lead, "active",
                                      GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE)
    for widget in (desk.now, desk.time, desk.seek, Gtk.Label(label="Lead vocal"), lead,
                   desk.harmony_mixes[3].button("desk.harmony_mix"),
                   desk.midi_map.toggle, desk.settings_menu):
        header.pack_start(widget, widget is desk.seek, True, 2)
    outer.pack_start(header, False, False, 0)
    desk.midi_map.bar.pack_end(desk.midi_map.status, False, False, 4)
    desk.midi_map.status.show()
    learn = Gtk.ScrolledWindow()
    learn.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
    learn.set_propagate_natural_height(True)
    learn.set_no_show_all(True)
    learn.add(desk.midi_map.bar)
    desk.midi_map.bar.connect("notify::visible", lambda w, _: learn.set_visible(w.get_visible()))
    outer.pack_start(learn, False, False, 0)

    # Give the queue the largest share without turning today's window width
    # into a minimum width. The operator can also resize either list boundary.
    def split(left, right, fraction):
        panes = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        panes.pack1(left, True, True)
        panes.pack2(right, True, True)
        last_width = 0
        def resize(widget, rect):
            nonlocal last_width
            if rect.width != last_width:
                last_width = rect.width
                widget.set_position(round(rect.width * fraction))
        panes.connect("size-allocate", resize)
        return panes

    top = Gtk.Box(spacing=1)
    top.set_name("performance-browser")
    top.set_vexpand(False)
    lists = split(desk.library, split(desk.playlist, desk.versions, .635), .29)
    top.pack_start(lists, True, True, 0)
    top.pack_end(desk.mic_mix, False, False, 0)
    def fit_browser(height):
        top.set_size_request(-1, max(150, min(340, round(height * .31))))
    fit_browser(desk.window.get_default_size()[1])
    desk.window.connect("configure-event", lambda _, event: fit_browser(event.height))
    outer.pack_start(top, False, True, 0)

    bank = Gtk.Box(spacing=12, margin_top=12, margin_bottom=10)
    global_knobs = Gtk.Box(orientation=VERTICAL, spacing=8, margin_start=7, margin_end=4)
    for label, control in (("Ceiling", desk.ceiling), ("Tempo", desk.tempo)):
        column = Gtk.Box(orientation=VERTICAL)
        column.add(Gtk.Label(label=label))
        column.add(control)
        global_knobs.pack_start(column, False, False, 0)
    global_knobs.pack_start(desk.mute, False, False, 0)
    bank.pack_start(global_knobs, False, True, 0)
    bank.pack_start(Gtk.Separator(orientation=VERTICAL), False, True, 0)
    bank.pack_start(desk.version_rack, True, True, 0)
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    scroll.add(bank)
    outer.pack_start(scroll, True, True, 0)
