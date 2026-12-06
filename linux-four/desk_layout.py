"""Edge-to-edge operator layout. Only the lists and the expanded rack scroll."""
from gi.repository import Gtk
from audience import MIC_NAMES, mic_panel
from mic_mix import MicMix

VERTICAL = Gtk.Orientation.VERTICAL


def skin(window):
    window.set_name("performance-desk")
    css = Gtk.CssProvider()
    css.load_from_data(b"""
      #performance-desk, #performance-desk box, #performance-desk stack,
      #performance-desk viewport {background-color:#35383a;color:#ebedeb;}
      #performance-desk button, #performance-desk entry, #performance-desk spinbutton,
      #performance-desk combobox, #performance-desk treeview, #performance-desk list,
      #performance-desk list row {background-image:none;background-color:#414547;color:#edeedd;
        border-radius:0;box-shadow:none;text-shadow:none;border-color:#303234;}
      #performance-desk button {min-height:22px;min-width:18px;padding:2px 5px;}
      #performance-desk treeview:selected, #performance-desk row:selected,
      #performance-desk button:checked {background-color:#526b70;color:white;}
      #performance-desk label {color:inherit;}
      #performance-desk notebook header {background-color:#303335;padding:0;}
      #performance-desk notebook tab {padding:2px 5px;min-height:16px;}
      #performance-desk treeview {padding:3px;}
    """)
    Gtk.StyleContext.add_provider_for_screen(window.get_screen(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)


def rack_tabs(desk):
    tabs = Gtk.Notebook()
    tabs.set_scrollable(True)
    tabs.set_name("desk.mic_rack")
    for i, name in enumerate(MIC_NAMES):
        tab = mic_panel(i, Gtk.Box(width_request=42, height_request=11))
        tab.set_tooltip_text(name + " microphone controls")
        tab.get_accessible().set_name(name + " microphone controls")
        tabs.append_page(desk.cell(i), tab)
    tabs.get_accessible().set_name("Microphone effect racks")
    return tabs


def arrange(desk, outer, header, bar):
    search = Gtk.Box(orientation=VERTICAL)
    search.add(desk.library)
    search.set_child_packing(desk.library, True, True, 0, Gtk.PackType.START)
    actions = Gtk.Box(spacing=2)
    for ident, label, fn, icon in (
        ("enqueue", "Enqueue", desk.playlist.enqueue, "list-add-symbolic"),
        ("play_next", "Play next", desk.playlist.play_next, "media-skip-forward-symbolic"),
        ("insert", "Insert before selected row", lambda k: desk.playlist.enqueue(k, desk.playlist.index(desk.playlist.selected())), "go-jump-symbolic"),
    ):
        desk.playlist.add_button(actions, ident, label, lambda action=fn: action(desk.library.selected_key()), icon)
    search.pack_end(actions, False, False, 0)
    top = Gtk.Grid(column_spacing=2)
    top.set_name("performance-browser")
    top.set_vexpand(False)
    for col, pane in enumerate((search, desk.playlist, desk.versions)):
        pane.set_hexpand(True)
        pane.set_vexpand(True)
        top.attach(pane, col, 0, 1, 1)
    desk.effect_tabs = rack_tabs(desk)
    desk.mic_mix = MicMix(desk)
    desk.mic_mix.set_vexpand(True)
    top.attach(desk.mic_mix, 3, 0, 1, 1)
    outer.pack_start(top, False, True, 0)
    desk.window.connect("size-allocate", lambda _, r: top.set_size_request(-1, max(145, min(330, round(r.height*.32)))))
    for toolbar in (header, desk.midi_map.bar, bar):
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        scroll.set_propagate_natural_height(True)
        scroll.add(toolbar)
        if toolbar is desk.midi_map.bar:
            scroll.set_no_show_all(True)
            toolbar.connect("notify::visible", lambda w, _, area=scroll: area.set_visible(w.get_visible()))
        outer.pack_start(scroll, False, True, 0)
    effects = Gtk.Box(orientation=VERTICAL, spacing=2)
    effects.pack_start(desk.version_rack, False, False, 0)
    shared = Gtk.Box(spacing=5)
    shared.pack_start(desk.dj, False, False, 0)
    shared.pack_start(desk.mic_mix.shared, True, True, 0)
    effects.pack_start(shared, False, False, 0)
    effects.pack_start(desk.effect_tabs, True, True, 0)
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    scroll.add(effects)
    outer.pack_start(scroll, True, True, 0)
