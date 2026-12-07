"""Reusable calculations and seekable audio for the Song Builder library."""

from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import weakref
import zlib

from song_builder_audio import render_preview

# A ranking change should not re-encode an identical mix or re-index its MIDI.
MATCH_REVISION = "per-mic-singer-fit-2"
MIX_REVISION = PATTERN_REVISION = "musical-phrases-3"


def digest(value, revision=MATCH_REVISION):
    return sha256(
        json.dumps([revision, value], sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


class Prepared:
    def __init__(self, store):
        self.store = store
        self.folder = store.path.with_suffix(store.path.suffix + ".previews")
        self.rank_path = store.path.with_suffix(store.path.suffix + ".ranks")
        schema = """CREATE TABLE IF NOT EXISTS prepared_matches (
                kind TEXT, song TEXT, scope TEXT, stamp TEXT, payload BLOB,
                PRIMARY KEY(kind,song,scope))"""
        with closing(store.connect()) as db:
            self.legacy_patterns = bool(db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='prepared_matches'").fetchone())
        # Keep the WAL open between writes by the idle preparation worker.
        self.rank_reader = sqlite3.connect(self.rank_path, timeout=15, check_same_thread=False)
        weakref.finalize(self, self.rank_reader.close)
        self.rank_reader.execute("PRAGMA journal_mode=WAL")
        self.rank_reader.execute(schema)

    def connection(self):
        db = sqlite3.connect(self.rank_path, timeout=15)
        db.execute("PRAGMA synchronous=NORMAL")
        return db

    def read(self, kind, song, scope, stamp):
        query = "SELECT payload FROM prepared_matches WHERE kind=? AND song=? AND scope=? AND stamp=?"
        args = kind, song, scope, stamp
        with closing(self.connection()) as db:
            row = db.execute(query, args).fetchone()
        if row is None and kind == "patterns" and self.legacy_patterns:
            # Existing installations already have their MIDI analyses in the versions file.
            with closing(self.store.connect()) as db:
                row = db.execute(query, args).fetchone()
        return json.loads(zlib.decompress(row[0])) if row else None

    def write(self, kind, song, scope, stamp, value):
        payload = zlib.compress(json.dumps(value, ensure_ascii=False, allow_nan=False).encode(), 1)
        try:
            with closing(self.connection()) as db, db:
                # This result is already available to the caller. Another worker
                # can persist it on the next visit if the cache writer is busy.
                db.execute("PRAGMA busy_timeout=250")
                db.execute(
                    "INSERT OR REPLACE INTO prepared_matches VALUES (?,?,?,?,?)",
                    (kind, song, scope, stamp, payload),
                )
        except sqlite3.OperationalError as exc:
            if (getattr(exc, "sqlite_errorcode", 0) & 255) not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise

    def mix_path(self, song, draft):
        token = digest(
            [
                song["id"],
                song["revision"],
                song["arrangement"],
                draft.get("parts", []),
                draft.get("glideByBar", {}),
                draft.get("leadLayout", "shared"),
                *sorted((k, v) for k, v in draft.get("sourceRevisions", {}).items() if k != song["id"]),
            ],
            revision=MIX_REVISION,
        )
        return self.folder / (token + ".mp3")

    def audio_url(self, song, draft):
        path = self.mix_path(song, draft)
        return "api/prepared-audio/" + path.name if path.is_file() else None

    def render(self, song, draft, sources=None):
        dest = self.mix_path(song, draft)
        if dest.is_file():
            return
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.folder) as tmp:
            wav, mp3 = Path(tmp) / "mix.wav", Path(tmp) / "mix.mp3"
            render_preview(song, sources or {song["id"]: song}, draft, 0, len(song["bars"]) - 1, None, wav)
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-i",
                    str(wav),
                    "-codec:a",
                    "libmp3lame",
                    "-b:a",
                    "128k",
                    "-write_xing",
                    "1",
                    str(mp3),
                ],
                check=True,
            )
            mp3.replace(dest)


def note_patterns(song):
    tracks = [
        dict(
            name=p["id"],
            channel=0,
            notes=[[round(a * 1000), round(b * 1000), pitch, v] for a, b, pitch, v in p["notes"]],
        )
        for p in song["parts"]
    ]
    if not tracks:
        return []
    driver = Path(__file__).resolve().parents[1] / "midi-zone/import-patterns.mjs"
    args = dict(bars=song["bars"], seconds=song["seconds"], arrangements=[dict(id="parts", tracks=tracks)])
    result = subprocess.run(
        ["node", str(driver)], input=json.dumps(args), text=True, capture_output=True, check=True
    )
    version = json.loads(result.stdout)["arrangements"][0]
    return [
        dict(
            length=p["length"],
            hits=p["hits"],
            instruments=[tracks[i]["name"] for i in (p["tracks"] if "tracks" in p else [p["track"]])],
        )
        for p in [*version["groupPatterns"], *version["patterns"]]
    ]
