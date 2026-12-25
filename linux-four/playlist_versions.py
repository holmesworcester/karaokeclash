"""The selected recording's takes, independent of the playing occurrence."""
from pathlib import Path
import sqlite3
from gi.repository import Gtk, Pango
from song_builder_store import VersionStore, database_path
from song_builder_audio import saved_lead_words
from song_builder_desk import version_bpm


class VersionPane(Gtk.Box):
    def __init__(self, desk):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.desk = desk
        self.recordings = {}
        self.installed = set()
        self.extra = {}
        self.browsed = {}
        self.song = self.entry = None
        self.block = False
        self.store = Gtk.ListStore(str, str)
        self.title = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, height_request=30)
        self.title.set_name("pane-heading")
        self.pack_start(self.title, False, False, 0)
        self.rows = Gtk.TreeView(model=self.store, headers_visible=False, enable_search=False)
        self.rows.set_name("playlist.version")
        self.rows.set_tooltip_column(1)
        self.rows.get_accessible().set_name("Song versions")
        text = Gtk.CellRendererText(wrap_mode=Pango.WrapMode.WORD_CHAR, wrap_width=145, ypad=4)
        column = Gtk.TreeViewColumn("Version", text, text=1)
        column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        column.set_expand(True)
        self.rows.append_column(column)

        def wrap_names(_, allocation):
            width = max(80, allocation.width - 12)
            if text.get_property("wrap-width") != width:
                text.set_property("wrap-width", width)
                column.queue_resize()

        self.rows.connect("size-allocate", wrap_names)
        self.rows.get_selection().connect("changed", self.choose)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self.rows)
        self.pack_start(scroll, True, True, 0)
        self.revision = None
        self.by_song = {}
        self.details = {}

    def catalog(self, recordings, songs):
        self.recordings = recordings
        self.installed = {self.recordings.get(key, key) for key in songs}
        self.update()

    def update(self):
        path = database_path()
        # WAL saves can commit without touching the main file. Check cheap stat data
        # while idle, then read the index and lead snapshots in one SQLite transaction.
        def stamp(file):
            try:
                st = file.stat()
            except FileNotFoundError:
                return None
            return st.st_ino, st.st_size, st.st_mtime_ns

        revision = (path, stamp(path), stamp(Path(str(path) + "-wal")), self.installed)
        if revision == self.revision:
            return False
        versions, missing, details = {}, {}, {}
        if revision[1]:
            try:
                versions, missing = VersionStore(path, read_only=True).performance_catalog(self.installed, details=details)
            except sqlite3.Error as exc:
                self.desk.info = f"Song versions unavailable · {exc}"
                return False
        extra = {
            song: dict(title=snap["title"], artist=snap.get("artist", ""),
                       bpm=version_bpm(snap.get("bars", [])),
                       words=" ".join(w["text"] for w in saved_lead_words(snap)),
                       available=("guide" in snap.get("_media", {}), bool(snap.get("voices") or snap.get("parts")),
                                  bool(snap.get("sections"))))
            for song, snap in missing.items()
        }
        changed = versions != self.by_song or extra != self.extra
        self.by_song, self.extra, self.revision = versions, extra, revision
        self.details = details
        return changed

    def options(self, key):
        return self.by_song.get(self.recordings.get(key, key), [])

    def default(self, key):
        if key in self.browsed:
            return self.browsed[key]
        options = self.options(key)
        return options[0][0] if options and (options[0][2] or key in self.extra) else ""

    def show_song(self, key, item=None):
        self.block = True
        try:
            self.song, self.entry = key, item
            song = self.desk.songs.get(key) or self.extra.get(key, {})
            self.title.set_text(song.get("title", item.get("label", "") if item else ""))
            self.store.clear()
            if not key:
                return
            chosen = item.get("version", "") if item else self.default(key)
            options = [(i, ("★ " if final else "") + n) for i,n,final in self.options(key)]
            if key not in self.extra:
                options.insert(0, ("", "Original"))
            if chosen and all(i != chosen for i, _ in options):
                options.append((chosen, "Unavailable version"))
            for ident, name in options:
                it = self.store.append([ident, name])
                if ident == chosen:
                    self.rows.get_selection().select_iter(it)
        finally:
            self.block = False

    def choose(self, selection):
        model, it = selection.get_selected()
        if self.block or not it:
            return
        value = model[it][0]
        if self.entry is None:
            self.browsed[self.song] = value
        else:
            self.entry["version"] = value
            self.desk.playlist.changed(self.entry["id"])
