"""Saved Song Builder versions indexed for the operator desk."""
from pathlib import Path
import karaoke_files as files
import sqlite3
import zlib

from song_builder_desk import version_bpm
from song_builder_store import VersionStore, database_path


class VersionPane:
    """Non-widget catalog of saved Song Builder / .oke versions."""

    def __init__(self, desk):
        self.desk = desk
        self.recordings = {}
        self.installed = set()
        self.extra = {}
        self.revision = None
        self.by_song = {}
        self.details = {}
        self.library = files.root()
        self.files = None

    def catalog(self, recordings, songs):
        self.recordings = recordings
        self.installed = {self.recordings.get(key, key) for key in songs}
        self.update()

    def _read_snapshot(self, installed, prev_revision, prev_files):
        path = database_path()
        # WAL saves can commit without touching the main file. Check cheap stat data
        # while idle, then read the index and lead snapshots in one SQLite transaction.
        def stamp(file):
            try:
                st = file.stat()
            except OSError:
                return None
            return st.st_ino, st.st_size, st.st_mtime_ns

        revision = (path, stamp(path), stamp(Path(str(path) + "-wal")), installed)
        listing = files.arrangement_stamp(self.library) if self.library else None
        if revision == prev_revision and prev_files == listing:
            return None
        versions, missing, details = {}, {}, {}
        if revision[1] or self.library:
            versions, missing = VersionStore(path, read_only=True).performance_catalog(installed, details=details)
        extra = {
            song: dict(title=snap.get("title", song), artist=snap.get("artist", ""),
                       bpm=version_bpm(snap.get("bars", [])),
                       available=("guide" in snap.get("_media", {}), bool(snap.get("voices") or snap.get("parts")),
                                  bool(snap.get("sections"))))
            for song, snap in missing.items() if isinstance(snap, dict)
        }
        return (versions, extra, revision, details, listing)

    def _apply_snapshot(self, snap):
        if snap is None:
            return False
        versions, extra, revision, details, listing = snap
        changed = versions != self.by_song or extra != self.extra or self.files != listing
        self.files = listing
        if self.library:
            changed = changed or details != self.details
        self.by_song, self.extra, self.revision = versions, extra, revision
        self.details = details
        return changed

    def update(self):
        try:
            snap = self._read_snapshot(frozenset(self.installed), self.revision, self.files)
        except (sqlite3.Error, OSError, ValueError, KeyError, TypeError, zlib.error) as exc:
            self.desk.info = f"Song versions unavailable · {exc}"
            return False
        return self._apply_snapshot(snap)

    def options(self, key):
        return self.by_song.get(self.recordings.get(key, key), [])

    def default(self, key):
        options = self.options(key)
        return options[0][0] if options and (options[0][2] or key in self.extra) else ""
