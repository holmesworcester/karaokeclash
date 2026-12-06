"""The selected recording's takes, independent of the playing occurrence."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import zlib
from gi.repository import Gtk, Pango
from song_builder_store import database_path
from song_builder_audio import saved_lead_words


class VersionPane(Gtk.Box):
    def __init__(self, desk):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.desk = desk
        self.recordings = {}
        self.extra = {}
        self.browsed = {}
        self.song = self.entry = None
        self.block = False
        self.store = Gtk.ListStore(str, str)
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

    def catalog(self, zone, songs):
        path = Path(zone.site) / "library.json"
        catalog = json.loads(path.read_bytes()) if path.is_file() else []
        self.recordings = {r["key"]: r["id"] for r in catalog}
        self.extra = {}
        self.update()
        present = {self.recordings.get(key, key) for key in songs}
        # Saved snapshots can outlive an installed recording or never have had a desk export.
        missing = set(self.by_song) - present
        if missing:
            with closing(self.connect()) as db:
                for song in sorted(missing):
                    row = db.execute("SELECT data FROM sources JOIN snapshots USING(hash) WHERE song=? LIMIT 1", (song,)).fetchone()
                    if row:
                        snap = json.loads(zlib.decompress(row[0]))
                        self.extra[song] = dict(
                            title=snap["title"], artist=snap.get("artist", ""),
                            words=" ".join(w["text"] for w in saved_lead_words(snap)),
                            available=("guide" in snap.get("_media", {}), bool(snap.get("voices") or snap.get("parts")),
                                       bool(snap.get("sections"))))
        return self.extra

    @staticmethod
    def connect():
        return sqlite3.connect(database_path().resolve().as_uri() + "?mode=ro", uri=True, timeout=.15)

    def update(self):
        path = database_path()
        # SQLite WAL writers may publish without changing the main file's timestamp.
        def stamp(p):
            try:
                st = p.stat()
                return st.st_ino, st.st_size, st.st_mtime_ns
            except FileNotFoundError:
                return None
        revision = stamp(path), stamp(Path(str(path) + "-wal"))
        if revision == self.revision:
            return False
        versions = {}
        if revision[0]:
            try:
                with closing(self.connect()) as db:
                    rows = db.execute("SELECT song,id,name,final FROM versions ORDER BY final DESC,created DESC,id")
                    for key, ident, name, final in rows:
                        versions.setdefault(key, []).append((ident, name, final))
            except sqlite3.Error as exc:
                self.desk.info = f"Song versions unavailable · {exc}"
                return False
        self.by_song, self.revision = versions, revision
        return True

    def options(self, key):
        return self.by_song.get(self.recordings.get(key, key), [])

    def default(self, key):
        if key in self.browsed:
            return self.browsed[key]
        options = self.options(key)
        return options[0][0] if options and (options[0][2] or key in self.extra) else ""

    def show_song(self, key, item=None):
        self.update()
        self.block = True
        try:
            self.song, self.entry = key, item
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
