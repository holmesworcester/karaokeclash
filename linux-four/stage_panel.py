"""The operator's side of the singers' screen: its theme, windows, callouts, pointer and effects, and the crowd."""
from gi.repository import Gdk, GObject, Gtk, Pango

from crowd import Crowd
from qr_matrix import encode_qr
from singer_photos import DEFAULT_PORT, PhotoStore, public_url
from stage_effects import CALLOUTS, PANES, POINTER
from stage_show import AUTO, PLAIN


class PhotosQrPopover(Gtk.Popover):
    """Popover showing a crisp scannable QR code for the Singers Cam PWA."""

    def __init__(self, relative_to, show_):
        super().__init__(relative_to=relative_to)
        self.show_ = show_
        self.url = ""
        self.matrix = []
        self.set_name("stage.photos_qr.popover")

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=14)
        heading = Gtk.Label(label="Singers Cam — Scan to add photos")
        heading.get_style_context().add_class("screen-label")
        box.pack_start(heading, False, False, 0)

        self.canvas = Gtk.DrawingArea()
        self.canvas.set_size_request(220, 220)
        self.canvas.connect("draw", self._draw_qr)
        box.pack_start(self.canvas, False, False, 0)

        self.url_label = Gtk.Label(selectable=True)
        self.url_label.set_max_width_chars(42)
        self.url_label.set_line_wrap(True)
        box.pack_start(self.url_label, False, False, 0)

        self.count_label = Gtk.Label()
        self.count_label.get_style_context().add_class("dim-label")
        box.pack_start(self.count_label, False, False, 0)

        self.copy_btn = Gtk.Button(label="Copy URL", can_focus=False)
        self.copy_btn.set_name("stage.photos_qr.copy")
        self.copy_btn.connect("clicked", self._copy_url)
        box.pack_start(self.copy_btn, False, False, 0)

        box.show_all()
        self.add(box)

    def refresh(self):
        server = getattr(self.show_, "photos_server", None)
        port = server.bound_port if server is not None else DEFAULT_PORT
        url = public_url(port)
        if url != self.url or not self.matrix:
            self.url = url
            self.matrix = encode_qr(url)
            self.url_label.set_text(url)
            self.canvas.queue_draw()
        store = server.store if server is not None else PhotoStore()
        selected, total = store.counts()
        self.count_label.set_text(f"{selected} showing · {total} total (last 24h)")
        self.copy_btn.set_label("Copy URL")

    def open(self):
        self.refresh()
        self.popup()

    def _copy_url(self, _button):
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clip.set_text(self.url, -1)
        clip.store()
        self.copy_btn.set_label("Copied")

    def _draw_qr(self, widget, cr):
        width = widget.get_allocated_width()
        height = widget.get_allocated_height()
        cr.set_source_rgb(1.0, 1.0, 1.0)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if not self.matrix:
            return False
        quiet = 4
        modules = len(self.matrix) + quiet * 2
        cell = min(width, height) / float(modules)
        ox = (width - cell * modules) / 2.0
        oy = (height - cell * modules) / 2.0
        cr.set_source_rgb(0.0, 0.0, 0.0)
        for r, row in enumerate(self.matrix):
            for c, dark in enumerate(row):
                if dark:
                    cr.rectangle(ox + (c + quiet) * cell, oy + (r + quiet) * cell, cell + 0.35, cell + 0.35)
        cr.fill()
        return False


def face(origin, name, tip=None):
    """A button that shows and works a switch that lives somewhere else, MIDI mapping included."""
    button = Gtk.ToggleButton(label=name)
    button.set_name(origin.get_name())
    button.midi_origin = origin
    button.set_can_focus(False)
    button.get_accessible().set_name(origin.get_accessible().get_name())
    button.set_tooltip_text(tip or origin.get_tooltip_text())
    button.set_active(origin.get_active())
    button.get_style_context().add_class("screen-pill")
    handlers = [origin.connect("toggled", lambda w: button.set_active(w.get_active()))]
    button.connect("toggled", lambda w: origin.set_active(w.get_active()))
    button.connect("destroy", lambda _: [origin.disconnect(handlers.pop()) for _ in list(handlers)])
    return button


def title(text):
    label = Gtk.Label(label=text)
    label.set_angle(90)
    label.get_style_context().add_class("screen-title")
    return label


class MainScreen(Gtk.Box):
    """What the whole picture looks like, in the row of the singers' screen: one of everything for all the mics."""

    def __init__(self, desk):
        super().__init__(spacing=4)
        self.desk, self.show_ = desk, desk.stage_show
        self.syncing = False
        self.names = {theme["name"]: theme["title"] for theme in self.show_.themes} | {AUTO: "Surprise us", PLAIN: "Plain lyrics"}
        self.set_name("chain.screen")
        for name in ("screen-chain", "screen-main"):
            self.get_style_context().add_class(name)
        self.pack_start(title("SCREEN"), False, False, 0)
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        self.theme = Gtk.Button(can_focus=False)
        self.theme.set_name("stage.theme-menu")
        self.theme.get_style_context().add_class("screen-pill")
        inner = Gtk.Box(spacing=4)
        self.label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=1)
        inner.pack_start(self.label, True, True, 0)
        inner.pack_end(Gtk.Label(label="\u25be"), False, False, 0)
        self.theme.add(inner)
        self.theme.connect("clicked", lambda w: desk.screen_menu.open(w))
        self.top = Gtk.Box(spacing=2)
        self.top.pack_start(self.theme, True, True, 0)
        self.extra = Gtk.ToggleButton(can_focus=False, no_show_all=True)
        self.extra.set_name("stage.extra")
        self.extra.set_tooltip_text("Theme-specific toggle for the singers' screen")
        self.extra.get_style_context().add_class("screen-pill")
        self.extra.connect("toggled", lambda w: None if self.syncing else self.show_.set_extra(w.get_active()))
        desk.midi_map.register(self.extra)
        self.top.pack_end(self.extra, False, False, 0)
        self.photos_qr = Gtk.Button(label="Photos QR", can_focus=False)
        self.photos_qr.set_name("stage.photos_qr")
        self.photos_qr.get_accessible().set_name("Singers Cam QR code")
        self.photos_qr.set_tooltip_text("Show QR code for guests to take & select singer photos")
        self.photos_qr.get_style_context().add_class("screen-pill")
        self.photos_qr_popover = PhotosQrPopover(self.photos_qr, self.show_)
        self.photos_qr.connect("clicked", lambda _: self.photos_qr_popover.open())
        self.top.pack_end(self.photos_qr, False, False, 0)
        self.theme_fx_toggle = Gtk.ToggleButton(can_focus=False)
        self.theme_fx_toggle.set_name("stage.theme_fx.toggle")
        self.theme_fx_toggle.get_style_context().add_class("screen-pill")
        self.theme_fx_toggle.connect("toggled", self._on_single_theme_fx)
        desk.midi_map.register(self.theme_fx_toggle)
        self._single_fx_key = None
        self.theme_fx = Gtk.Button(label="FX \u25be", can_focus=False)
        self.theme_fx.set_name("stage.theme_fx")
        self.theme_fx.get_accessible().set_name("Theme effects")
        self.theme_fx.set_tooltip_text("Optional visual effects for this theme")
        self.theme_fx.get_style_context().add_class("screen-pill")
        self.theme_fx_menu = ThemeEffectsMenu(desk, self.theme_fx)
        self.theme_fx.connect("clicked", lambda _: self.theme_fx_menu.popup())
        column.pack_start(self.top, False, False, 0)
        for key, text, names in (("panes", "Windows", PANES), ("callouts", "Callouts", CALLOUTS), ("pointer", "Pointer", POINTER)):
            row = Gtk.Box(spacing=2)
            label = Gtk.Label(label=text, xalign=0)
            label.set_size_request(50, -1)
            label.get_style_context().add_class("screen-label")
            row.pack_start(label, False, False, 0)
            for name in names:
                origin = desk.screen_menu.choices[key, name]
                button = face(origin, origin.get_label())
                origin.bind_property("sensitive", button, "sensitive", GObject.BindingFlags.SYNC_CREATE)
                desk.midi_map.register(button)
                row.pack_start(button, True, True, 0)
            column.pack_start(row, False, False, 0)
        self.pack_start(column, False, False, 0)
        effects = Gtk.Grid(column_spacing=2, row_spacing=2, valign=Gtk.Align.CENTER, column_homogeneous=True)
        for n, button in enumerate(desk.stage_effects.switches.values()):
            effects.attach(button, n // 4, n % 4, 1, 1)
        self.pack_start(effects, False, False, 4)
        self.show_.listeners.append(self.sync)
        self.sync()

    def _on_single_theme_fx(self, button):
        if not self.syncing and self._single_fx_key:
            self.show_.set_theme_effect(self._single_fx_key, button.get_active())

    def sync(self):
        """Name the theme that is on, also when the song has chosen it, and show the switch that only this theme has."""
        written = self.show_.written.get("theme") if self.show_.follows else None
        name = self.names.get(written) or self.names.get(self.show_.theme, "")
        self.label.set_text(name)
        self.theme.get_accessible().set_name(f"Theme: {name}")
        self.theme.set_tooltip_text(f"{name}. The song chose it" if written in self.names else "One theme for the whole screen")
        switch = self.show_.switch
        effects = self.show_.theme_effects
        active_fx = self.show_.active_theme_effects
        self.syncing = True
        try:
            if switch:
                self.extra.set_label(switch["title"])
                self.extra.get_accessible().set_name(switch["title"])
                self.extra.set_tooltip_text(switch["about"])
            self.extra.set_active(bool(switch) and self.show_.extra)
            self.extra.set_visible(bool(switch))
            if len(effects) == 1:
                if self.theme_fx_menu.get_visible():
                    self.theme_fx_menu.popdown()
                if self.theme_fx.get_parent() is not None:
                    self.top.remove(self.theme_fx)
                item = effects[0]
                self._single_fx_key = item["key"]
                title_ = item.get("title") or item["key"].title()
                self.theme_fx_toggle.set_label(title_)
                self.theme_fx_toggle.get_accessible().set_name(title_)
                self.theme_fx_toggle.set_tooltip_text(item.get("about") or f"Toggle {title_}")
                self.theme_fx_toggle.set_active(item["key"] in active_fx)
                if self.theme_fx_toggle.get_parent() is None:
                    self.top.pack_end(self.theme_fx_toggle, False, False, 0)
                    self.theme_fx_toggle.show_all()
            elif len(effects) > 1:
                self._single_fx_key = None
                if self.theme_fx_toggle.get_parent() is not None:
                    self.top.remove(self.theme_fx_toggle)
                if self.theme_fx.get_parent() is None:
                    self.top.pack_end(self.theme_fx, False, False, 0)
                    self.theme_fx.show_all()
                self.theme_fx.set_label(f"FX·{len(active_fx)} \u25be" if active_fx else "FX \u25be")
                style = self.theme_fx.get_style_context()
                (style.add_class if active_fx else style.remove_class)("current")
                self.theme_fx_menu.sync()
            else:
                self._single_fx_key = None
                if self.theme_fx_menu.get_visible():
                    self.theme_fx_menu.popdown()
                if self.theme_fx.get_parent() is not None:
                    self.top.remove(self.theme_fx)
                if self.theme_fx_toggle.get_parent() is not None:
                    self.top.remove(self.theme_fx_toggle)
        finally:
            self.syncing = False


class ThemeEffectsMenu(Gtk.Popover):
    """Popover listing optional effects declared in the active theme's theme.json."""

    def __init__(self, desk, anchor):
        super().__init__(relative_to=anchor, position=Gtk.PositionType.BOTTOM)
        self.desk, self.show_ = desk, desk.stage_show
        self.syncing = False
        self.theme_name = None
        self.buttons = {}
        self.get_style_context().add_class("chain-pop")
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin=8)
        self.add(self.box)
        self.connect("show", lambda _: self.sync())

    def _rebuild(self, theme_name, effects):
        for child in list(self.box.get_children()):
            self.box.remove(child)
        self.buttons.clear()
        self.theme_name = theme_name
        header = Gtk.Label(label="Theme effects", xalign=0)
        header.get_style_context().add_class("screen-label")
        self.box.pack_start(header, False, False, 0)
        for item in effects:
            key = item["key"]
            title_ = item.get("title") or key.title()
            about = item.get("about") or f"Toggle {title_}"
            btn = Gtk.ToggleButton(can_focus=False, tooltip_text=about)
            btn.set_name(f"stage.theme_fx.{theme_name}.{key}")
            btn.get_accessible().set_name(title_)
            btn.add(Gtk.Label(label=title_, xalign=0))
            btn.get_style_context().add_class("chain-menu-item")
            btn.midi_state = lambda k=key: k in self.show_.active_theme_effects
            btn.connect("toggled", lambda w, k=key: None if self.syncing else self.show_.set_theme_effect(k, w.get_active()))
            self.desk.midi_map.register(btn)
            self.box.pack_start(btn, False, False, 0)
            self.buttons[key] = btn
        clear = Gtk.Button(label="All off", can_focus=False)
        clear.set_name(f"stage.theme_fx.{theme_name}.off")
        clear.get_accessible().set_name("Turn off all theme effects")
        clear.get_style_context().add_class("screen-pill")
        clear.connect("clicked", lambda _: self.show_.clear_theme_effects())
        self.box.pack_start(Gtk.Separator(), False, False, 2)
        self.box.pack_start(clear, False, False, 0)
        self.box.show_all()

    def sync(self):
        effects = self.show_.theme_effects
        now = self.show_.scene()
        if now != self.theme_name or list(self.buttons) != [item["key"] for item in effects]:
            self._rebuild(now, effects)
        active = set(self.show_.active_theme_effects)
        self.syncing = True
        try:
            for key, btn in self.buttons.items():
                btn.set_active(key in active)
        finally:
            self.syncing = False


class CrowdChain(Gtk.Box):
    """The crowd, in the row of the singers' screen: what to shout, how often, and a button for right now."""

    def __init__(self, desk):
        super().__init__(spacing=4)
        self.desk, self.crowd = desk, desk.stage_show.crowd
        self.syncing = False
        self.get_accessible().set_name("Crowd")
        box = Gtk.Box(spacing=6)
        box.get_style_context().add_class("screen-chain")
        box.pack_start(title("CROWD"), False, False, 0)
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.search = Gtk.SearchEntry(placeholder_text="Search crowd chants…")
        self.search.set_name("crowd.search")
        self.search.get_accessible().set_name("Search crowd chants")
        self.search.get_style_context().add_class("chant-search-inline")
        self.search.connect("search-changed", lambda _: self.filter())
        self.search.connect("activate", lambda _: self.first())
        column.pack_start(self.search, False, False, 0)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.set_min_content_width(300)
        scroll.set_min_content_height(52)
        scroll.get_style_context().add_class("chant-list-scroll")
        rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        rows.set_name("crowd.list")
        rows.get_style_context().add_class("chant-list-box")
        scroll.add(rows)
        column.pack_start(scroll, True, True, 0)
        box.pack_start(column, False, False, 0)
        self.rows = {}
        options = [(Crowd.SONG, "From the song", "", "Chants written in this song's .oke"), (Crowd.OFF, "Off", "", "No crowd chants")]
        for key, label, artist, words in options + self.crowd.options():
            button = Gtk.Button(can_focus=False, tooltip_text=words)
            button.get_style_context().add_class("chant-list-item")
            row = Gtk.Box(spacing=6)
            row.pack_start(Gtk.Label(label=label, xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=24), True, True, 0)
            if artist:
                sub = Gtk.Label(label=artist, xalign=1, ellipsize=Pango.EllipsizeMode.END, max_width_chars=14)
                sub.get_style_context().add_class("chant-list-sub")
                row.pack_end(sub, False, False, 0)
            button.add(row)
            button.connect("clicked", lambda _, k=key: self.crowd.pick(k))
            rows.pack_start(button, False, False, 0)
            self.rows[key] = button, f"{label} {artist} {words}".casefold()
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER)
        every = Gtk.Box(spacing=2)
        label = Gtk.Label(label="Every")
        label.get_style_context().add_class("screen-label")
        every.pack_start(label, False, False, 2)
        self.periods = {}
        for bars in (None, 1, 2, 4, 8):
            button = Gtk.ToggleButton(label=str(bars) if bars else "Auto", can_focus=False)
            button.set_name(f"crowd.every.{bars or 'auto'}")
            button.set_tooltip_text(
                "Repeat every bar" if bars == 1 else (f"Repeat every {bars} bars" if bars else "Repeat at the chant's natural length")
            )
            button.get_style_context().add_class("screen-pill")
            button.connect("clicked", lambda _, n=bars: None if self.syncing else self.crowd.set_bars(n))
            every.pack_start(button, False, False, 0)
            self.periods[bars] = button
        side.pack_start(every, False, False, 0)
        self.now = Gtk.Button(label="Shout once", can_focus=False)
        self.now.set_name("crowd.shout")
        self.now.set_tooltip_text("Show the last chant one time, from the next bar")
        self.now.get_style_context().add_class("screen-pill")
        self.now.connect("clicked", lambda _: self.crowd.shout())
        desk.midi_map.register(self.now)
        side.pack_start(self.now, False, False, 0)
        self.words = Gtk.Label(xalign=0, wrap=True, max_width_chars=30, lines=2, ellipsize=Pango.EllipsizeMode.END)
        self.words.get_style_context().add_class("chant-list-sub")
        side.pack_start(self.words, False, False, 0)
        box.pack_start(side, False, False, 4)
        self.pack_start(box, False, False, 0)
        self.crowd.listeners.append(self.sync)
        self.sync()

    def filter(self):
        terms = self.search.get_text().casefold().split()
        for button, text in self.rows.values():
            button.set_visible(all(term in text for term in terms))

    def first(self):
        key = next((key for key, (button, _) in self.rows.items() if button.get_visible()), None)
        if key and self.search.get_text().strip():
            self.search.set_text("")
            self.crowd.pick(key)

    def sync(self):
        self.syncing = True
        try:
            for key, (button, _) in self.rows.items():
                style = button.get_style_context()
                (style.add_class if key == self.crowd.choice else style.remove_class)("current")
            for bars, button in self.periods.items():
                button.set_active(bars == self.crowd.bars)
            chosen = self.crowd.choice if self.crowd.choice in self.rows else self.crowd.last
            self.words.set_text(self.rows[chosen][0].get_tooltip_text() or "")
        finally:
            self.syncing = False


class ScreenPreview(Gtk.DrawingArea):
    """The whole singers' screen, as the room sees it now."""

    def __init__(self, desk):
        super().__init__()
        self.desk = desk
        self.get_accessible().set_name("Singers' screen")
        self.set_tooltip_text("The singers' screen")
        self.connect("draw", self.paint)

    def paint(self, _, ctx):
        width, height = self.get_allocated_width(), self.get_allocated_height()
        if self.desk.stage_show.draw(ctx, width, height):
            return False
        ctx.set_source_rgb(.09, .1, .1)
        ctx.paint()
        text = self.desk.stage_show.status or ("Plain lyrics" if self.desk.stage_show.theme == PLAIN else "")
        if text:
            ctx.set_source_rgb(.62, .65, .64)
            ctx.set_font_size(10)
            for n, line in enumerate(text[i:i+26] for i in range(0, len(text), 26)):
                ctx.move_to(8, height/2 + 13*n - 6)
                ctx.show_text(line)
        return False


def crowd_strip(desk):
    """The singers' screen in the dock, beside its picture: another theme, and a switch for the crowd's chants."""
    crowd = desk.stage_show.crowd
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, valign=Gtk.Align.CENTER, margin=4)
    label = Gtk.Label(label="Screen")
    label.get_style_context().add_class("screen-title")
    box.pack_start(label, False, False, 0)
    show = desk.stage_show
    for key, text, change, tip in (("next", "Next", show.step, "The next theme in the menu"), ("random", "Random", show.surprise, "Any other theme. Each has its turn before one comes again")):
        button = Gtk.Button(label=text, can_focus=False)
        button.set_name(f"stage.{key}")
        button.get_accessible().set_name(f"{text} screen")
        button.set_tooltip_text(tip)
        button.get_style_context().add_class("screen-pill")
        button.connect("clicked", lambda _, change=change: change())
        desk.midi_map.register(button)
        box.pack_start(button, False, False, 0)
    switch = desk.crowd_switch = Gtk.ToggleButton(label="Chants", can_focus=False)
    switch.set_name("crowd.enabled")
    switch.get_accessible().set_name("Crowd chants")
    switch.set_tooltip_text("Show crowd chants over everything")
    switch.get_style_context().add_class("screen-pill")
    switch.connect("toggled", lambda w: crowd.pick(Crowd.SONG if w.get_active() else Crowd.OFF)
                   if w.get_active() != crowd.on else None)
    crowd.listeners.append(lambda: switch.set_active(crowd.on))
    switch.set_active(crowd.on)
    desk.midi_map.register(switch)
    box.pack_start(switch, False, False, 0)
    return box


class ScreenMenu(Gtk.Popover):
    """Theme, windows, callouts and pointer. Everything here has a MIDI name."""
    TALL = 16  # Themes in a column at most, so that the menu fits a small screen. More themes make more columns.

    def __init__(self, desk, anchor):
        super().__init__(relative_to=anchor, position=Gtk.PositionType.BOTTOM)
        self.desk, self.show_ = desk, desk.stage_show
        self.syncing = False
        self.get_style_context().add_class("chain-pop")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin=8)
        self.themes = {}
        rows = [(theme["name"], theme["title"], theme.get("about", "")) for theme in self.show_.themes]
        rows += [(AUTO, "Surprise us", "A theme for each song. The same song always gets the same one"),
                 (PLAIN, "Plain lyrics", "No game engine at all")]
        grid = Gtk.Grid(column_spacing=2, column_homogeneous=True)
        columns = -(-len(rows) // self.TALL)
        tall = -(-len(rows) // columns)
        for n, (name, label, about) in enumerate(rows):
            button = Gtk.ToggleButton(can_focus=False, tooltip_text=about or f"Use the {label} theme on the singers' screen")
            button.set_name(f"stage.theme.{name}")
            button.get_accessible().set_name(label)
            button.add(Gtk.Label(label=label, xalign=0))
            button.get_style_context().add_class("chain-menu-item")
            button.midi_state = lambda n=name: self.show_.theme == n
            button.connect("clicked", self.pick, name)
            desk.midi_map.register(button)
            grid.attach(button, n // tall, n % tall, 1, 1)
            self.themes[name] = button
        box.pack_start(grid, False, False, 0)
        box.pack_start(Gtk.Separator(), False, False, 2)
        self.choices = {}
        for key, label, names, tip in (
                ("panes", "Windows", PANES, {name: f"Always {name}, with whoever sings now or next" for name in PANES}
                 | {"auto": "Only the mics that sing about now"}),
                ("callouts", "Callouts", CALLOUTS, dict(auto="As the theme likes", on='Write praise and cue words, like "PERFECT!!" and "READY?"',
                                                        off="Only the song's own words")),
                ("pointer", "Pointer", POINTER, dict(auto="As the theme likes", on="An old white mouse hand points at the lead singer's words and clicks them",
                                                     off="No hand"))):
            if key != "pointer":   # That one shares a row, for small screens.
                row = Gtk.Box(spacing=2)
                box.pack_start(row, False, False, 0)
            row.pack_start(Gtk.Label(label=label), False, False, 4)
            for name in names:
                button = Gtk.ToggleButton(label=name.title(), can_focus=False)
                button.set_name(f"stage.{key}.{name}")
                button.get_accessible().set_name(f"{name.title()} {label.lower()}")
                button.set_tooltip_text(tip[name])
                button.get_style_context().add_class("screen-pill")
                button.midi_state = lambda k=key, n=name: getattr(self.show_, k) == n
                button.connect("clicked", lambda _, k=key, n=name: None if self.syncing else self.show_.set_choice(k, n))
                desk.midi_map.register(button)
                row.pack_start(button, False, False, 0)
                self.choices[key, name] = button
        self.follow = Gtk.CheckButton(label="Songs may choose their theme", can_focus=False)
        self.follow.set_name("stage.follow")
        self.follow.set_tooltip_text("Use the theme, windows, callouts and pointer written in the song's .oke")
        self.follow.connect("toggled", lambda w: None if self.syncing else self.show_.set_follow(w.get_active()))
        desk.midi_map.register(self.follow)
        box.pack_start(self.follow, False, False, 0)
        self.note = Gtk.Label(xalign=0, wrap=True, max_width_chars=34)
        box.pack_start(self.note, False, False, 0)
        box.show_all()
        self.add(box)
        self.show_.listeners.append(self.sync)
        self.connect("show", lambda _: self.sync())
        self.sync()

    def open(self, anchor):
        """Drop down from the button that was pressed: the desk has two."""
        self.set_relative_to(anchor)
        self.popup()

    def pick(self, _, name):
        if not self.syncing:
            self.show_.choose(name)
            self.sync()

    def sync(self):
        self.syncing = True
        try:
            for name, button in self.themes.items():
                button.set_active(name == self.show_.theme)
            for (key, name), button in self.choices.items():
                if key == "panes":
                    button.set_sensitive(not getattr(self.show_.desk, "two_player", False))
                button.set_active(name == getattr(self.show_, key))
            self.follow.set_active(self.show_.follows)
            written = self.show_.written.get("theme")
            self.note.set_text(self.show_.status or (f"This song asked for {written}" if written and self.show_.follows else ""))
        finally:
            self.syncing = False
