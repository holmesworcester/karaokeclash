"""Immutable song-builder versions shared by the browser and the operator desk."""
from song_builder_keys import built_keys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import threading
from uuid import uuid4
import zlib

import karaoke_files as files


VOCAL_MODES = {"autoharmony": "Autoharmony", "autotune": "Autotune", "off": "Off"}
DEFAULT_VOCAL_MODE = "autoharmony"
VOCAL_ENGINES = {"tunelet": "Tunelet", "rubberband": "Rubber Band"}
_ARCHIVE_DIGEST_LOCK = threading.Lock()
_ARCHIVE_DIGEST_CACHE = {}


def vocal_mode(draft):
    mode = draft.get("vocalMode", DEFAULT_VOCAL_MODE)
    if not isinstance(mode, str) or mode not in VOCAL_MODES:
        raise ValueError("Choose Autoharmony, Autotune or Off for the lead vocal")
    return mode


def database_path():
    data = Path(os.environ.get("KARAOKE_DATA", "/mnt/storage/holmes-karaoke"))
    return Path(os.environ.get("KARAOKE_SONG_BUILDER_DB", data / "private/song-builder/versions.sqlite3"))


class VersionStore:
    def __init__(self, path, *, read_only=False):
        self.read_only = read_only
        self.path = Path(path)
        self._restore_lock = threading.Lock()
        self.library = files.root() if self.path == database_path() else None
        rebuild = self.library and (not self.path.exists() or not self.path.stat().st_size)
        if read_only and not rebuild:
            return
        self.read_only = False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        schema = """
                CREATE TABLE IF NOT EXISTS versions (
                    id TEXT PRIMARY KEY, song TEXT NOT NULL, name TEXT NOT NULL,
                    final INTEGER NOT NULL, created TEXT NOT NULL, draft TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS versions_by_song ON versions(song, created);
                CREATE TABLE IF NOT EXISTS snapshots (hash TEXT PRIMARY KEY, data BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS sources (
                    version TEXT REFERENCES versions(id), song TEXT, hash TEXT REFERENCES snapshots(hash),
                    PRIMARY KEY(version, song)
                );
                CREATE TABLE IF NOT EXISTS media (
                    id INTEGER PRIMARY KEY, digest TEXT NOT NULL UNIQUE, contents BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS favorites (song TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS fun_ratings (
                    song TEXT PRIMARY KEY, rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5)
                );
                CREATE TABLE IF NOT EXISTS lyric_reviews (
                    song TEXT, section TEXT, lyric TEXT NOT NULL, review TEXT NOT NULL, PRIMARY KEY(song,section)
                );
            """
        if rebuild:
            with tempfile.NamedTemporaryFile(dir=self.path.parent, suffix=".sqlite3", delete=False) as handle:
                temp_db = Path(handle.name)
            try:
                with closing(sqlite3.connect(temp_db, timeout=15)) as db:
                    db.execute("PRAGMA foreign_keys=ON")
                    db.execute("PRAGMA journal_mode=WAL")
                    db.executescript(schema)
                    files.index_versions(self.library, db)
                    db.commit()
                    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                temp_db.replace(self.path)
            finally:
                for suffix in ("", "-wal", "-shm"):
                    Path(str(temp_db) + suffix).unlink(missing_ok=True)
        else:
            with closing(self.connect()) as db:
                # Library navigation, lyrics and previews must remain readable while a
                # performance is archiving its audio blobs in a write transaction.
                db.execute("PRAGMA journal_mode=WAL")
                db.executescript(schema)
        self.read_only = read_only

    def connect(self):
        if self.read_only:
            db = sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1.0)
        else:
            db = sqlite3.connect(self.path, timeout=15)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.row_factory = sqlite3.Row
        except Exception:
            db.close()
            raise
        return db

    @property
    def media_cache(self):
        return self.path.with_suffix(self.path.suffix + ".media")

    def archive(self, db, filename):
        path = Path(filename)
        if self.library and path.parent == self.library / "History" / "Media" and path.is_file():
            return path.name
        if db is not None and path.parent == self.media_cache and db.execute(
                "SELECT 1 FROM media WHERE digest=?", (path.name,)).fetchone():
            return path.name
        try:
            st = path.stat()
            cache_key = (str(path.resolve()), st.st_ino, st.st_mtime_ns, st.st_size)
        except OSError:
            cache_key = None
        if cache_key is not None:
            with _ARCHIVE_DIGEST_LOCK:
                cached = _ARCHIVE_DIGEST_CACHE.get(cache_key)
            if cached:
                if self.library and (self.library / "History" / "Media" / cached).is_file():
                    return cached
                if not self.library and db.execute("SELECT 1 FROM media WHERE digest=?", (cached,)).fetchone():
                    return cached
        with path.open("rb") as source:
            stamp = os.fstat(source.fileno())
            digest = file_digest(source, "sha256").hexdigest()
            source.seek(0)
            if self.library:
                dest = self.library / "History" / "Media" / digest
                if not dest.is_file():
                    with files.atomic(dest) as out:
                        shutil.copyfileobj(source, out, length=1024 * 1024)
                        if os.fstat(source.fileno()).st_mtime_ns != stamp.st_mtime_ns:
                            raise ValueError("The recording changed during the save. Reload it and try again.")
            elif not db.execute("SELECT 1 FROM media WHERE digest=?", (digest,)).fetchone():
                row = db.execute("INSERT INTO media(digest, contents) VALUES (?,zeroblob(?))",
                                 (digest, stamp.st_size))
                with db.blobopen("media", "contents", row.lastrowid) as blob:
                    shutil.copyfileobj(source, blob, length=1024 * 1024)
            if os.fstat(source.fileno()).st_mtime_ns != stamp.st_mtime_ns:
                raise ValueError("The recording changed during the save. Reload it and try again.")
        if cache_key is not None and stamp.st_mtime_ns == cache_key[2] and stamp.st_size == cache_key[3]:
            with _ARCHIVE_DIGEST_LOCK:
                if len(_ARCHIVE_DIGEST_CACHE) >= 2048:
                    _ARCHIVE_DIGEST_CACHE.clear()
                _ARCHIVE_DIGEST_CACHE[cache_key] = digest
        return digest

    def materialize(self, db, digest):
        # Two browser requests can reopen the same backed-up asset concurrently.
        with self._restore_lock:
            return self._restore(db, digest)

    def _restore(self, db, digest):
        if self.library:
            asset = files.local(self.library / "History" / "Media", digest)
            if asset.is_file():
                return str(asset)
        folder = self.media_cache
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        target = folder / digest
        if target.is_file():
            return str(target)
        row = db.execute("SELECT id FROM media WHERE digest=?", (digest,)).fetchone()
        if not row:
            raise ValueError("The saved version is missing an audio asset")
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as out:
            temp = Path(out.name)
            try:
                with db.blobopen("media", "contents", row[0], readonly=True) as blob:
                    shutil.copyfileobj(blob, out, length=1024 * 1024)
                out.flush()
                temp.replace(target)
            finally:
                temp.unlink(missing_ok=True)
        return str(target)

    def save(self, draft, sources):
        created = datetime.now(timezone.utc).isoformat()
        engine = draft.get("vocalEngine")
        if engine is not None and (not isinstance(engine, str) or engine not in VOCAL_ENGINES):
            raise ValueError("Choose a supported lead vocal engine")
        saved = {**draft, "vocalMode": vocal_mode(draft), "id": uuid4().hex, "created": created, "final": bool(draft.get("final"))}
        if saved["song"] in sources:
            saved["keyTimeline"] = built_keys(sources[saved["song"]], saved.get("keyChanges", []), saved.get("keyEvents"))
        elif saved.get("keyChanges") or saved.get("keyEvents"):
            raise ValueError("Timed key corrections require a recording")
        else:
            saved["keyTimeline"] = []
        pre_archived = {}
        if self.library:
            unique_paths = list(dict.fromkeys(
                path
                for song in sources.values()
                for path in (*song.get("_stems", {}).values(), *(
                    (song["_soundfont"],) if song.get("_soundfont") else ()
                ))
            ))
            if len(unique_paths) > 1:
                with ThreadPoolExecutor(max_workers=min(8, len(unique_paths))) as pool:
                    futs = [(p, pool.submit(self.archive, None, p)) for p in unique_paths]
                    for p, fut in futs:
                        pre_archived[p] = fut.result()
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO versions VALUES (?,?,?,?,?,?)",
                       (saved["id"], saved["song"], saved["name"], saved["final"], created,
                        json.dumps(saved, ensure_ascii=False, allow_nan=False)))
            for key, song in sources.items():
                snap = {k: v for k, v in song.items() if k not in ("_stems", "_soundfont")}
                if "matchSections" not in snap and any(p.get("sourceSong") == key and
                        p.get("section", "").startswith("match-") for p in saved["parts"]):
                    from song_builder_passages import match_sections
                    snap["matchSections"] = match_sections(song)
                snap["_media"] = {
                    role: pre_archived[path] if path in pre_archived else self.archive(db, path)
                    for role, path in song.get("_stems", {}).items()
                }
                if song.get("_soundfont"):
                    sf = song["_soundfont"]
                    snap["_fontDigest"] = pre_archived[sf] if sf in pre_archived else self.archive(db, sf)
                score = json.dumps(snap, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
                digest = sha256(score).hexdigest()
                db.execute("INSERT OR IGNORE INTO snapshots VALUES (?,?)", (digest, zlib.compress(score, 3)))
                db.execute("INSERT INTO sources VALUES (?,?,?)", (saved["id"], key, digest))
            if self.library:
                files.archive_version(self.library, self, db, saved)
                if not saved.get("deskRender") and saved["song"] in sources:
                    text = draft.get("oke")
                    lead = sources[saved["song"]]
                    if not text:
                        from song_builder_desk import _synthesize_oke
                        text = _synthesize_oke(saved, lead, sources)
                    files.publish(self.library, text, saved["name"], saved["id"], lead["title"])
        return saved

    def list_versions(self, song=None):
        query = """SELECT id,song,name,created,final,
                   CASE WHEN json_type(draft,'$.example')='object' THEN json_extract(draft,'$.example') END AS example
                   FROM versions WHERE json_extract(draft,'$.deskRender') IS NULL"""
        if song is not None:
            query += " AND song=?"
        with closing(self.connect()) as db:
            rows = db.execute(query + " ORDER BY created DESC,id", (song,) if song is not None else ())
            result = []
            for row in rows:
                item = dict(row)
                item["final"] = bool(item["final"])
                raw = item.pop("example")
                if raw is not None:
                    item["example"] = json.loads(raw)
                result.append(item)
            return result

    def performance_catalog(self, installed, *, details=None):
        """Read one committed library view without extracting any archived audio."""
        by_song, missing = {}, {}
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            if details is not None:
                for vid, lead, text in db.execute("SELECT id,song,json_extract(draft,'$.oke') FROM versions"):
                    details[vid] = dict(lead=lead, text=text, sources=[])
                for vid, song in db.execute("SELECT version,song FROM sources"):
                    if vid in details:
                        details[vid]["sources"].append(song)
            rows = db.execute("""SELECT song,id,name,final FROM versions
                                 WHERE json_extract(draft,'$.deskRender') IS NULL
                                 ORDER BY final DESC,created DESC,id""")
            for song, version, name, final in rows:
                by_song.setdefault(song, []).append((version, name, bool(final)))
            for song in by_song.keys() - installed:
                # Use the preferred playable take's own lead snapshot, never another take's donor.
                version = by_song[song][0][0]
                row = db.execute("""SELECT data FROM sources JOIN snapshots USING(hash)
                                    WHERE version=? AND song=?""", (version, song)).fetchone()
                if row:
                    missing[song] = json.loads(zlib.decompress(row[0]))
        return by_song, missing

    def read(self, version):
        with closing(self.connect()) as db:
            row = db.execute("SELECT draft FROM versions WHERE id=?", (version,)).fetchone()
            if row is None:
                raise KeyError("Unknown version")
            return json.loads(row[0])

    def sources(self, version, *, audio=True):
        with closing(self.connect()) as db:
            rows = db.execute("""SELECT song,data FROM sources JOIN snapshots USING(hash)
                                 WHERE version=?""", (version,))
            result = {}
            for song, data in rows:
                snap = json.loads(zlib.decompress(data))
                media, font = snap.pop("_media", {}), snap.pop("_fontDigest", None)
                if audio:
                    if media:
                        snap["_stems"] = {r: self.materialize(db, digest) for r, digest in media.items()}
                    if font:
                        snap["_soundfont"] = self.materialize(db, font)
                result[song] = snap
        if not result:
            raise KeyError("Unknown version")
        return result

    def review(self, song, section, tags):
        with closing(self.connect()) as db, db:
            if tags is None:
                db.execute("DELETE FROM lyric_reviews WHERE song=? AND section=?", (song, section["id"]))
            else:
                db.execute("INSERT OR REPLACE INTO lyric_reviews VALUES (?,?,?,?)",
                           (song, section["id"], section["text"], json.dumps(tags, ensure_ascii=False)))

            files.archive_reviews(self.library, db)

    def reviews(self, song):
        with closing(self.connect()) as db:
            return {section: (text, json.loads(tags)) for section, text, tags in db.execute(
                "SELECT section,lyric,review FROM lyric_reviews WHERE song=?", (song,))}

    def favorite(self, song, enabled):
        with closing(self.connect()) as db, db:
            if enabled:
                db.execute("INSERT OR IGNORE INTO favorites VALUES (?)", (song,))
            else:
                db.execute("DELETE FROM favorites WHERE song=?", (song,))

            files.archive_reviews(self.library, db)

    def favorites(self):
        with closing(self.connect()) as db:
            return {row[0] for row in db.execute("SELECT song FROM favorites")}

    def set_fun_rating(self, song, rating):
        with closing(self.connect()) as db, db:
            if rating is None:
                db.execute("DELETE FROM fun_ratings WHERE song=?", (song,))
            else:
                db.execute("INSERT OR REPLACE INTO fun_ratings VALUES (?, ?)", (song, rating))

            files.archive_reviews(self.library, db)

    def fun_ratings(self):
        with closing(self.connect()) as db:
            return dict(db.execute("SELECT song,rating FROM fun_ratings"))
