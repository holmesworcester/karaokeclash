"""The operator's ordered set. Each occurrence owns its own song assignments."""
from copy import deepcopy
from uuid import uuid4

from gi.repository import Gdk, GLib, Gtk, Pango

from routing import SONG, context_key, touch_context

ENTRY = Gtk.TargetEntry.new("application/x-karaoke-playlist-entry", Gtk.TargetFlags.SAME_APP, 1)


class PerformancePlaylist(Gtk.Box):
    def __init__(self, desk):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        self.desk = desk
        self.state = desk.session.setdefault("playlist", {"entries": [], "current": None})
        self.named = desk.session.setdefault("named_playlists", {})
        self.ended = False
        self.controls = {}
        self.store = Gtk.ListStore(str, str, str, int, str, str, str)
        self.rows = Gtk.TreeView(model=self.store, headers_visible=False, enable_search=False)
        self.rows.set_name("playlist.rows")
        self.rows.get_accessible().set_name("Playlist")
        mark = Gtk.CellRendererText()
        self.rows.append_column(Gtk.TreeViewColumn("", mark, text=1))
        name = Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.END)
        column = Gtk.TreeViewColumn("Song", name, text=2, weight=3)
        column.set_expand(True)
        self.rows.append_column(column)
        detail = Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.END, scale=.9)
        column = Gtk.TreeViewColumn("Artist or version", detail, text=4)
        column.set_expand(True)
        self.rows.append_column(column)
        self.rows.append_column(Gtk.TreeViewColumn("Duration", Gtk.CellRendererText(scale=.9), text=5))
        self.rows.set_tooltip_column(6)
        self.rows.connect("row-activated", lambda view, path, col: self.activate(self.store[path][0], True))
        self.rows.connect("key-press-event", self.key_press)
        self.rows.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, [ENTRY], Gdk.DragAction.MOVE)
        self.rows.connect("drag-data-get", self.drag_data)
        self.rows.drag_dest_set(Gtk.DestDefaults.DROP, [SONG, ENTRY], Gdk.DragAction.COPY | Gdk.DragAction.MOVE)
        self.rows.connect("drag-motion", self.drag_motion)
        self.rows.connect("drag-leave", lambda *_: self.rows.set_drag_dest_row(None, Gtk.TreeViewDropPosition.BEFORE))
        self.rows.connect("drag-data-received", self.receive_drop)
        self.scroll = Gtk.ScrolledWindow(min_content_height=100)
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.add(self.rows)

        self.set_name("performance-playlist")
        self.menu = Gtk.MenuButton()
        self.menu.set_name("playlist.menu")
        self.menu.get_accessible().set_name("Playlist menu")
        title = Gtk.Box(spacing=4)
        self.title = Gtk.Label(label=desk.session.get("playlist_name") or "Untitled", xalign=0,
                               ellipsize=Pango.EllipsizeMode.END)
        title.pack_start(self.title, True, True, 0)
        title.pack_end(Gtk.Label(label="⋯"), False, False, 2)
        self.menu.add(title)
        self.popover = Gtk.Popover.new(self.menu)
        self.menu.set_popover(self.popover)
        self.pages = Gtk.Stack(homogeneous=False)
        self.popover.add(self.pages)
        self.actions = {}
        for scope in ("playlist", "row", "result"):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin=3)
            self.pages.add_named(box, scope)
            self.actions[scope] = box
        for scope, ident, label, func in (
            ("playlist", "save", "Save playlist…", lambda: self.name_dialog(True)),
            ("playlist", "load", "Open playlist…", lambda: self.name_dialog(False)),
            ("playlist", "clear", "Clear playlist", self.clear),
            ("row", "play_selected", "Play", lambda: self.activate(self.selected(), True)),
            ("row", "up", "Move up", lambda: self.move(-1)),
            ("row", "down", "Move down", lambda: self.move(1)),
            ("row", "remove", "Remove", self.remove),
        ):
            self.add_action(scope, ident, label, func)
        self.after = Gtk.ComboBoxText()
        self.after.set_name("playlist.after_song")
        self.after.get_accessible().set_name("At end of song")
        self.after.append("continue", "Continue to next")
        self.after.append("stop", "Stop after song")
        self.after.set_active_id("continue" if desk.session.get("playlist_continue", True) else "stop")
        self.after.connect("changed", self.after_changed)
        self.actions["playlist"].pack_end(self.after, False, False, 0)
        self.pages.show_all()
        self.popover.connect("closed", self.reset_menu)
        self.pack_start(self.menu, False, False, 0)
        self.pack_start(self.scroll, True, True, 0)
        self.rows.connect("button-press-event", self.row_press)
        self.rows.connect("popup-menu", lambda *_: self.selected_menu())
        self.hold = touch_context(self.rows, self.row_menu)
        self.rows.get_selection().connect("changed", lambda *_: self.select_row())
        self.rows.connect("button-release-event", lambda *_: self.select_row() or False)

    def add_action(self, scope, ident, label, action):
        def invoke():
            self.menu.set_active(False)
            action()
        control = self.add_button(self.actions[scope], ident, label, invoke)
        control.get_child().set_xalign(0)

    def bind_library(self, library):
        for ident, label, action in (
            ("enqueue", "Add to playlist", self.enqueue),
            ("play_next", "Play next", self.play_next),
            ("insert", "Insert before selected row", lambda key: self.enqueue(key, self.index(self.selected()))),
        ):
            self.add_action("result", ident, label, lambda fn=action: fn(library.selected_key()))
        library.open_actions = lambda widget, x, y: self.open_menu("result", widget, x, y)
        self.actions["result"].show_all()

    def reset_menu(self, *_):
        self.pages.set_visible_child_name("playlist")
        rect = Gdk.Rectangle()
        rect.width = self.menu.get_allocated_width()
        rect.height = self.menu.get_allocated_height()
        self.popover.set_pointing_to(rect)

    def open_menu(self, scope, widget, x, y):
        # Anchor the same MIDI-mappable actions at the invocation point. The
        # popover belongs to the header even if a catalog refresh replaces a row.
        point = widget.translate_coordinates(self.menu, int(x), int(y))
        if point is None:
            return False
        rect = Gdk.Rectangle()
        rect.x, rect.y = point
        rect.width = rect.height = 1
        self.popover.set_pointing_to(rect)
        self.pages.set_visible_child_name(scope)
        self.menu.set_active(True)
        return True

    def row_menu(self, x, y):
        bx, by = self.rows.convert_widget_to_bin_window_coords(int(x), int(y))
        hit = self.rows.get_path_at_pos(bx, by)
        if not hit:
            return False
        self.rows.set_cursor(hit[0])
        return self.open_menu("row", self.rows, x, y)

    def row_press(self, widget, event):
        if event.button != Gdk.BUTTON_SECONDARY:
            return False
        return self.row_menu(*widget.convert_bin_window_to_widget_coords(int(event.x), int(event.y)))

    def selected_menu(self):
        model, it = self.rows.get_selection().get_selected()
        if not it:
            return False
        rect = self.rows.get_background_area(model.get_path(it), self.rows.get_column(0))
        return self.open_menu("row", self.rows, *self.rows.convert_bin_window_to_widget_coords(
            rect.x, rect.y + rect.height // 2))

    def select_row(self):
        self.sensitivity()
        i = self.index(self.selected())
        if i is not None:
            item = self.entries[i]
            self.desk.versions.show_song(item["song"], item)

    def add_button(self, box, ident, label, action, icon=None):
        control = (Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
                   if icon else Gtk.Button(label=label))
        control.set_name("playlist." + ident)
        control.set_tooltip_text(label)
        control.get_accessible().set_name(label)
        control.connect("clicked", lambda *_: action())
        self.controls[ident] = control
        box.pack_start(control, False, False, 0)
        return control

    def after_changed(self, control):
        self.desk.session["playlist_continue"] = control.get_active_id() == "continue"
        self.desk.save()

    @property
    def entries(self):
        return self.state["entries"]

    def index(self, ident):
        return next((i for i, row in enumerate(self.entries) if row["id"] == ident), None)

    @property
    def current(self):
        i = self.index(self.state["current"])
        return self.entries[i] if i is not None else None

    def selected(self):
        model, it = self.rows.get_selection().get_selected()
        return model[it][0] if it else None

    def refresh(self, select=None):
        select = select or self.selected() or self.state["current"]
        self.store.clear()
        for item in self.entries:
            current = item["id"] == self.state["current"]
            song = self.desk.songs.get(item["song"]) or self.desk.versions.extra.get(item["song"])
            title = song["title"] if song else item.get("label", item["song"]) + " (unavailable)"
            artist = song.get("artist", "") if song else ""
            detail = artist
            seconds = max(0, round((song.get("end") or 0) - (song.get("start") or 0))) if song else 0
            duration = f"{seconds // 60}:{seconds % 60:02}" if seconds else ""
            version = item.get("version")
            if version:
                detail = next((name for ident, name, _ in self.desk.versions.options(item["song"]) if ident == version), "Unavailable version")
            tooltip = " · ".join(dict.fromkeys(filter(None, (title, artist, detail, duration))))
            it = self.store.append([item["id"], "▶" if current else "", title, 700 if current else 400,
                                    detail, duration, GLib.markup_escape_text(tooltip)])
            if item["id"] == select:
                self.rows.get_selection().select_iter(it)
        self.sensitivity()

    def sensitivity(self):
        i = self.index(self.selected())
        for name, enabled in (("up", i is not None and i > 0),
                              ("down", i is not None and i + 1 < len(self.entries)),
                              ("remove", i is not None), ("clear", bool(self.entries)),
                              ("load", bool(self.named))):
            self.controls[name].set_sensitive(enabled)
        if "insert" in self.controls:
            self.controls["insert"].set_sensitive(i is not None)

    def changed(self, select=None):
        self.refresh(select)
        self.desk.save()

    def enqueue(self, key, position=None):
        song = self.desk.songs.get(key) or self.desk.versions.extra.get(key)
        if not song:
            return False
        item = dict(id=uuid4().hex, song=key, label=song["title"], targets={}, version=self.desk.versions.default(key))
        self.entries.insert(len(self.entries) if position is None else position, item)
        self.changed(self.selected() or item["id"])
        return True

    def play_next(self, key):
        current = self.index(self.state["current"])
        return self.enqueue(key, current + 1 if current is not None else 0)

    def reorder(self, ident, position):
        i = self.index(ident)
        if i is None:
            return False
        self.entries.insert(position - int(position > i), self.entries.pop(i))
        self.changed(ident)
        return True

    def move(self, step):
        ident = self.selected()
        i = self.index(ident)
        if i is not None and 0 <= i + step < len(self.entries):
            self.reorder(ident, i + step + int(step > 0))
            self.rows.scroll_to_cell(Gtk.TreePath.new_from_indices([i + step]))

    def key_press(self, _, event):
        if context_key(event):
            return self.selected_menu()
        if event.keyval == Gdk.KEY_Delete:
            self.remove()
        elif event.state & Gdk.ModifierType.MOD1_MASK and event.keyval in (Gdk.KEY_Up, Gdk.KEY_Down):
            self.move(-1 if event.keyval == Gdk.KEY_Up else 1)
        else:
            return False
        return True

    def drag_data(self, _, context, data, info, time):
        ident = self.selected()
        if ident:
            data.set(data.get_target(), 8, ident.encode())

    def insertion(self, x, y):
        dest = self.rows.get_dest_row_at_pos(x, y)
        if not dest:
            return len(self.entries), None, Gtk.TreeViewDropPosition.AFTER
        path, _ = dest
        col = self.rows.get_column(0)
        rect = self.rows.get_background_area(path, col)
        _, by = self.rows.convert_widget_to_bin_window_coords(x, y)
        after = by >= rect.y + rect.height / 2
        pos = Gtk.TreeViewDropPosition.AFTER if after else Gtk.TreeViewDropPosition.BEFORE
        return path.get_indices()[0] + int(after), path, pos

    def drag_motion(self, _, context, x, y, time):
        _, path, pos = self.insertion(x, y)
        if path is None and self.entries:
            path = Gtk.TreePath.new_from_indices([len(self.entries) - 1])
        self.rows.set_drag_dest_row(path, pos)
        action = Gdk.DragAction.MOVE if Gtk.drag_get_source_widget(context) == self.rows else Gdk.DragAction.COPY
        Gdk.drag_status(context, action, time)
        return True

    def receive_drop(self, _, context, x, y, data, info, time):
        value = bytes(data.get_data() or b"").decode()
        position, _, _ = self.insertion(x, y)
        ok = self.reorder(value, position) if info == ENTRY.info else self.enqueue(value, position)
        Gtk.drag_finish(context, ok, False, time)

    def remove(self):
        i = self.index(self.selected())
        if i is None:
            return
        removed = self.entries.pop(i)
        successor = self.entries[min(i, len(self.entries)-1)]["id"] if self.entries else None
        if removed["id"] == self.state["current"]:
            self.state["current"] = None
            self.desk.load_playlist_item(None, False)
            if successor:
                self.activate(successor, False)
        self.changed(successor)

    def clear(self):
        if self.current:
            self.desk.load_playlist_item(None, False)
        self.state.update(entries=[], current=None)
        self.desk.versions.show_song(self.desk.library.selected_key())
        self.changed()

    def activate(self, ident, play):
        i = self.index(ident)
        if i is None:
            return
        item = self.entries[i]
        self.ended = False
        self.state["current"] = ident
        self.desk.load_playlist_item(item, play)
        self.changed(ident)
        self.rows.scroll_to_cell(Gtk.TreePath.new_from_indices([i]))

    def step(self, direction, play=None):
        i = self.index(self.state["current"])
        # Read the audio clock directly so a second press works before the UI ticks.
        if direction < 0 and self.desk.ready and (i in (None, 0) or self.desk.playhead_position() >= 3):
            self.desk.seek_to(0)
            return
        i = (0 if direction > 0 else len(self.entries)-1) if i is None else i + direction
        if 0 <= i < len(self.entries):
            if play is None:
                desk = self.desk
                play = (desk.version_autoplay if desk.preparing_version == desk.builder_request
                        else desk.resume_playing or bool(desk.audio.call("playing")))
            self.activate(self.entries[i]["id"], play)

    def remember_assignment(self, lane, field, value):
        item = self.current
        modes = self.desk.session.setdefault("playlist_hear_modes", {})
        follow = field == "anchor" and value.startswith("mic:")
        if field == "anchor":
            if follow or value == "autotune":
                modes[str(lane)] = value
            elif not item or value == "natural":
                modes.pop(str(lane), None)
        if item:
            targets = item["targets"]
            lane_targets = targets.setdefault(str(lane), {})
            if follow:
                lane_targets.pop(field, None)
            else:
                lane_targets[field] = value
            pair = self.desk.bar_pairs.get(lane)
            if field == "lyrics" and pair:
                targets[f"pair:{pair['first']}:{pair['second']}"] = value

    def check_end(self):
        d = self.desk
        if (self.state["current"] and not self.ended and d.ready and d.backing and not d.backing["loop"]
                and not d.loading and not d.pending and not d.audio.call("playing")
                and round(d.elapsed()*48000) >= round(d.duration*48000)):
            self.ended = True
            if self.after.get_active_id() == "continue":
                self.step(1, True)

    def save_named(self, name):
        name = name.strip()
        if name:
            self.title.set_text(name)
            self.desk.session["playlist_name"] = name
            self.named[name] = deepcopy(self.state)
            self.changed()

    def load_named(self, name):
        if self.current:
            self.desk.load_playlist_item(None, False)
        self.title.set_text(name)
        self.desk.session["playlist_name"] = name
        self.state = self.desk.session["playlist"] = deepcopy(self.named[name])
        self.ended = False
        if self.current:
            self.activate(self.state["current"], False)
        else:
            self.changed()

    def name_dialog(self, save):
        title = "Save playlist" if save else "Load playlist"
        dlg = Gtk.Dialog(title=title, transient_for=self.desk.window, modal=True)
        dlg.add_button("Cancel", Gtk.ResponseType.CANCEL).set_name("playlist.dialog.cancel")
        accept = dlg.add_button("Save" if save else "Load", Gtk.ResponseType.OK)
        accept.set_name("playlist.dialog.save" if save else "playlist.dialog.load")
        dlg.set_default_response(Gtk.ResponseType.OK)
        names = Gtk.ComboBoxText.new_with_entry() if save else Gtk.ComboBoxText()
        names.set_name("playlist.dialog.name")
        names.get_accessible().set_name("Playlist name")
        for name in sorted(self.named, key=str.casefold):
            names.append_text(name)
        if save:
            entry = names.get_child()
            entry.set_name("playlist.dialog.edit_name")
            entry.set_placeholder_text("Playlist name")
            entry.set_activates_default(True)
            def check_name(*_):
                name = entry.get_text().strip()
                accept.set_sensitive(bool(name))
                accept.set_label("Replace" if name in self.named else "Save")
            entry.connect("changed", check_name)
            check_name()
        else:
            names.set_active(0)
        area = dlg.get_content_area()
        area.set_border_width(10)
        area.add(names)
        dlg.show_all()
        if dlg.run() == Gtk.ResponseType.OK:
            name = names.get_active_text()
            if save:
                self.save_named(name)
            else:
                self.load_named(name)
        dlg.destroy()
