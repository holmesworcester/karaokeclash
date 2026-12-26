"""Run the real backup script on a small library, then recover from its mirror."""

import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/backup-handmade"


class BackupHandmade(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name)
        self.arrangement = root / "data/Karaoke/Arrangements/a.oke"
        for path, text in [(self.arrangement, "first"),
                           (root / "data/Karaoke/Songs/s/timing.json", "{}"),
                           (root / "data/Karaoke/Songs/s/guide.wv", "audio"),
                           (root / "data/tracks/t/video.mp4", "video"),
                           (root / "checkout/linux-four/private.json", "[1]"),
                           (root / "config/session.json", "{}")]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        database = root / "data/private/song-builder/versions.sqlite3"
        database.parent.mkdir(parents=True)
        with sqlite3.connect(database) as db:
            db.execute("create table versions (id text, song text)")
            db.execute("create table snapshots (hash text, data blob)")
            db.execute("create table media (digest text, contents blob)")
            db.execute("create table favorites (song text primary key)")
            db.execute("insert into versions values ('v1', 'song')")
            db.execute("insert into snapshots values ('abc', x'0102')")
            db.execute("insert into media values ('m', x'ff')")
        db.close()
        self.env = dict(os.environ, KARAOKE_DATA=str(root / "data"),
                        KARAOKE_CHECKOUT=str(root / "checkout"), KARAOKE_CONFIG=str(root / "config"),
                        KARAOKE_BACKUP=str(root / "repo"), KARAOKE_BACKUP_MIRROR=str(root / "mirror.git"))

    def run_backup(self):
        return subprocess.run([sys.executable, str(SCRIPT)], env=self.env,
                              capture_output=True, text=True)

    def recover(self, revision, path):
        return subprocess.run(["git", "-C", str(self.root / "mirror.git"), "show", f"{revision}:{path}"],
                              capture_output=True, check=True).stdout

    def test_mirror_keeps_work_and_history_without_media(self):
        result = self.run_backup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.arrangement.write_text("second")
        self.assertEqual(self.run_backup().returncode, 0)
        self.assertEqual(self.recover("main", "data/Karaoke/Arrangements/a.oke"), b"second")
        self.assertEqual(self.recover("main~1", "data/Karaoke/Arrangements/a.oke"), b"first")
        self.assertEqual(self.recover("main", "versions/snapshots/abc"), b"\x01\x02")
        self.assertIn(b'"v1"', self.recover("main", "versions/versions.jsonl"))
        self.assertEqual(self.recover("main", "checkout/linux-four/private.json"), b"[1]")
        files = subprocess.run(["git", "-C", str(self.root / "mirror.git"), "ls-tree", "-r",
                                "--name-only", "main"], capture_output=True, text=True).stdout
        self.assertNotIn(".wv", files)
        self.assertNotIn(".mp4", files)
        self.assertNotIn("media", files)

    def test_an_empty_source_is_not_recorded_as_deleted(self):
        self.assertEqual(self.run_backup().returncode, 0)
        self.arrangement.unlink()
        result = self.run_backup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing or empty", result.stderr)
        self.assertEqual(self.recover("main", "data/Karaoke/Arrangements/a.oke"), b"first")


if __name__ == "__main__":
    unittest.main()
