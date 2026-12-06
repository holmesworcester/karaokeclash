"""The operator's ordered set. Each occurrence owns its own song assignments."""
from copy import deepcopy
from uuid import uuid4

from gi.repository import Gdk, Gtk, Pango

from routing import SONG

ENTRY = Gtk.TargetEntry.new("application/x-karaoke-playlist-entry", Gtk.TargetFlags.SAME_APP, 1)


class PerformancePlaylist(Gtk.Box):
    def __init__(self, desk):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.desk = desk
        self.state = desk.session.setdefault("playlist", {"entries": [], "current": None})
        self.named = desk.session.setdefault("named_playlists", {})
        self.ended = False
        self.controls = {}
        self.store = Gtk.ListStore(str, str, str, int)
        self.rows = Gtk.TreeView(model=self.store, headers_visible=False, enable_search=False)
        self.rows.set_name("playlist.rows")
        self.rows.get_accessible().set_name("Playlist")
        mark = Gtk.CellRendererText()
        self.rows.append_column(Gtk.TreeViewColumn("", mark, text=1))
        name = Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.END)
        column = Gtk.TreeViewColumn("Song", name, text=2, weight=3)
        column.set_expand(True)
        self.rows.append_column(column)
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

        title = Gtk.Box(spacing=3)
        self.set_name("performance-playlist")
        self.title = Gtk.Label(label=desk.session.get("playlist_name", ""), xalign=0)
        title.pack_start(self.title, True, True, 0)
        self.add_button(title, "save", "Save playlist by name", lambda: self.name_dialog(True), "document-save-symbolic")
        self.add_button(title, "load", "Load named playlist", lambda: self.name_dialog(False), "document-open-symbolic")
        self.pack_start(title, False, False, 0)
        self.pack_start(self.scroll, True, True, 0)
        edit = Gtk.Box(spacing=2)
        for ident, label, func, icon in (
            ("up", "Move up", lambda: self.move(-1), "go-up-symbolic"),
            ("down", "Move down", lambda: self.move(1), "go-down-symbolic"),
            ("remove", "Remove selected song", self.remove, "list-remove-symbolic"),
            ("clear", "Clear playlist", self.clear, "edit-clear-all-symbolic"),
        ):
            self.add_button(edit, ident, label, func, icon)
        self.pack_start(edit, False, False, 0)
        self.after = Gtk.ComboBoxText()
        self.after.set_name("playlist.after_song")
        self.after.get_accessible().set_name("At end of song")
        self.after.append("continue", "Continue to next")
        self.after.append("stop", "Stop after song")
        self.after.set_active_id("continue" if desk.session.get("playlist_continue", True) else "stop")
        self.after.connect("changed", self.after_changed)
        edit.pack_end(self.after, False, False, 0)
        self.rows.get_selection().connect("changed", lambda *_: self.select_row())
        self.rows.connect("button-release-event", lambda *_: self.select_row() or False)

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
            label = (" · ".join(filter(None, (song["title"], song.get("artist")))) if song
                     else item.get("label", item["song"]) + " (unavailable)")
            version = item.get("version")
            if version:
                take = next((name for ident, name, _ in self.desk.versions.options(item["song"]) if ident == version), "Unavailable version")
                label += "  ·  " + take
            it = self.store.append([item["id"], "▶" if current else "", label, 700 if current else 400])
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
        dlg.add_button("Cancel", Gtk.ResponseType.CANCEL)
        accept = dlg.add_button("Save" if save else "Load", Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.OK)
        names = Gtk.ComboBoxText.new_with_entry() if save else Gtk.ComboBoxText()
        names.get_accessible().set_name("Playlist name")
        for name in sorted(self.named, key=str.casefold):
            names.append_text(name)
        if save:
            entry = names.get_child()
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
