"""Exercise the HTTP-to-SQLite contract and compare reopened versions after a library update."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
import io
import json
import os
from pathlib import Path
import sqlite3
import shutil
import tempfile
import unittest
from urllib.parse import urlsplit
import wave

from song_builder_store import VersionStore


class ServiceTest(unittest.TestCase):
    song = "firework-test"

    def req(self, path, data=None, **headers):
        host = urlsplit(os.environ["BUILDER_TEST_URL"])
        with closing(HTTPConnection(host.hostname, host.port, timeout=60)) as conn:
            if data is None:
                conn.request("GET", "/" + path)
            else:
                conn.request("POST", "/" + path, json.dumps(data),
                             headers={"Content-Type": "application/json", **headers})
            res = conn.getresponse()
            body = res.read()
            return res.status, json.loads(body) if res.getheader("Content-Type").startswith("application/json") else body

    def test_reopen_snapshot_and_duplicate(self):
        code, matches = self.req("api/matches", {"song": self.song})
        self.assertEqual(code, 200)
        self.assertTrue(matches)
        draft = dict(matches[0], name="Room rehearsal")
        self.assertTrue(draft["parts"])
        code, version = self.req("api/versions", draft)
        self.assertEqual(code, 201, version)
        code, first = self.req("api/preview", {"draft": version, "first": 2, "end": 4})
        self.assertEqual(code, 200, first[:160])
        with wave.open(io.BytesIO(first)) as stream:
            self.assertGreater(stream.getnframes(), 10000)
        # Replace a published grid while the review is in progress. The saved version stays reproducible.
        manifest = Path(os.environ["BUILDER_TEST_ZONE"]) / "songs/firework-test.json"
        prior = manifest.read_bytes()
        guide = Path(os.environ["KARAOKE_IMPORTS"]) / "studio-firework/recording/guide.wav"
        prior_guide = guide.read_bytes()
        try:
            changed = json.loads(prior)
            full = next(c for c in changed["cuts"] if c["id"] == "full")
            full["bars"][3] += .15
            manifest.write_text(json.dumps(changed))
            guide.write_bytes(b"replacement recording")
            self.assertEqual(self.req("api/versions", draft)[0], 409)
            restored = self.req("api/versions/" + version["id"])[1]
            self.assertEqual(restored, version)
            self.assertEqual(self.req("api/preview", {"draft": restored, "first": 2, "end": 4})[1], first)
            original = self.req(f"api/songs/{self.song}?version={version['id']}")[1]
            latest = self.req(f"api/songs/{self.song}")[1]
            self.assertNotEqual(original["bars"], latest["bars"])
            with ThreadPoolExecutor(3) as pool:
                copies = list(pool.map(lambda n: self.req("api/versions", dict(restored, name=f"Take {n}")), range(3)))
            self.assertEqual(len({v["id"] for code, v in copies if code == 201}), 3)
            store = VersionStore(os.environ["KARAOKE_SONG_BUILDER_DB"])
            self.assertEqual(store.read(version["id"]), restored)
            # A one-file SQLite backup restores the exact recording and voice sample on a new path.
            with tempfile.TemporaryDirectory() as folder:
                copy = VersionStore(Path(folder) / "backup.sqlite3")
                with closing(store.connect()) as src, closing(copy.connect()) as dest:
                    src.backup(dest)
                frozen = copy.sources(version["id"])[self.song]
                self.assertEqual(Path(frozen["_stems"]["guide"]).read_bytes(), prior_guide)
                self.assertTrue(Path(frozen["_soundfont"]).is_file())
            with closing(sqlite3.connect(store.path)) as conn:
                self.assertEqual(conn.execute(
                    "SELECT COUNT(DISTINCT hash) FROM sources WHERE version IN (?,?,?,?)",
                    (version["id"], *(v["id"] for _, v in copies))).fetchone()[0], 1)
        finally:
            manifest.write_bytes(prior)
            guide.write_bytes(prior_guide)

    def test_one_donor_across_the_lead_and_reload(self):
        request = {"song": self.song, "arrangement": "dettato"}
        code, options = self.req("api/rhythm-candidates", request)
        self.assertEqual(code, 200, options)
        self.assertEqual([item["song"] for item in options], ["rhythm-donor"])
        best = options[0]
        self.assertGreater(best["score"], 0)
        params = dict(request, donor=best["song"], leadRevision=best["leadRevision"],
                      donorRevision=best["sourceRevision"])
        code, draft = self.req("api/rhythm-draft", params)
        self.assertEqual(code, 200, draft)
        self.assertTrue(draft["parts"])
        self.assertEqual({part["sourceSong"] for part in draft["parts"]}, {"rhythm-donor"})
        self.assertEqual({part["section"] for part in draft["parts"]}, {best["section"]})
        self.assertEqual({part["rate"] for part in draft["parts"]}, {best["rate"]})
        self.assertTrue(all(part["repeat"] for part in draft["parts"]))
        invalid = dict(draft, parts=[dict(draft["parts"][0], repeat="false")])
        self.assertEqual(self.req("api/lyrics", {"draft": invalid})[0], 400)
        target = self.req("api/songs/" + self.song)[1]
        self.assertTrue(all(part["endBar"] == len(target["bars"])-1 for part in draft["parts"]))
        window = dict(request, firstBar=2, endBar=6, instrument=target["parts"][0]["id"])
        focused = self.req("api/rhythm-candidates", window)[1][0]
        self.assertEqual(focused["targetInstruments"], [window["instrument"]])
        self.assertGreaterEqual(focused["strongestStartBar"], 2)
        focused_draft = self.req("api/rhythm-draft", dict(window, donor=best["id"]))[1]
        self.assertEqual(focused_draft["rhythmMatch"]["score"], focused["score"])
        self.assertEqual({p["startBar"] for p in focused_draft["parts"]}, {0, 2})
        self.assertEqual(self.req("api/rhythm-candidates", dict(window, firstBar=7))[0], 400)
        self.assertEqual(self.req("api/rhythm-candidates", dict(window, instrument="missing"))[0], 400)
        code, ordered = self.req("api/rhythm-draft", dict(params, sequence="ordered"))
        self.assertEqual(code, 200, ordered)
        lane = [p for p in ordered["parts"] if p["mic"] == 1]
        source = self.req("api/songs/rhythm-donor")[1]
        self.assertEqual([p["section"] for p in lane[:2]], [s["id"] for s in source["sections"][:2]])
        self.assertTrue(all(a["endBar"] == b["startBar"] for a,b in zip(lane,lane[1:])))
        self.assertEqual(lane[-1]["endBar"], len(target["bars"])-1)
        self.assertGreater(ordered["summary"]["directNotes"], 0)
        code, saved = self.req("api/versions", dict(ordered, name="Pulse across the lead"))
        self.assertEqual(code, 201, saved)
        def listen(d):
            code, body = self.req("api/preview", {"draft": d, "first": 2, "end": 5, "solo": 1})
            self.assertEqual(code, 200)
            with wave.open(io.BytesIO(body)) as stream:
                self.assertGreater(len(set(stream.readframes(stream.getnframes()))), 4)
            return body
        self.assertEqual(listen(ordered), listen(saved))
        self.assertEqual(self.req("api/rhythm-draft", dict(params, donorRevision="outdated"))[0], 409)
        self.assertEqual(self.req("api/rhythm-draft", dict(params, sequence="invalid"))[0], 400)
        self.assertEqual(self.req("api/rhythm-draft", dict(request, donor=self.song))[0], 400)
        self.assertEqual(self.req("api/rhythm-draft", dict(request, donor="other"))[0], 400)

    def test_review_is_shared_and_resettable(self):
        initial = self.req("api/songs/" + self.song)[1]["sections"][0]
        request = {"song": self.song, "section": initial["id"]}
        code, update = self.req("api/section-reviews", dict(request, mood=["Hopeful"], themes=["Reunion"]))
        self.assertEqual(code, 200, update)
        self.assertEqual(update["lyricAnalysis"]["confidence"], "reviewed")
        sections = self.req("api/songs/" + self.song)[1]["sections"]
        current = next(s for s in sections if s["id"] == initial["id"])
        self.assertEqual(current["review"], {"mood": ["hopeful"], "themes": ["reunion"]})
        self.assertTrue(current["lyricAnalysis"]["themesReviewed"])
        self.req("api/section-reviews", dict(request, reset=True))
        reverted = self.req("api/songs/" + self.song)[1]["sections"][0]
        self.assertNotIn("review", reverted)
        self.assertEqual(reverted["lyricAnalysis"], initial["lyricAnalysis"])

    def test_finished_playlist_joins_running_service(self):
        folder = Path(os.environ["KARAOKE_DATA"]) / "private/playlist-extraction/recordings/demo--123abc"
        folder.mkdir(parents=True)
        try:
            source_id = "playlist-demo--123abc"
            zone = Path(os.environ["BUILDER_TEST_ZONE"])
            assets = list((zone / "assets").glob("*.mid"))
            shutil.copyfile(assets[0], folder / "keys.mid")
            shutil.copyfile(assets[1], folder / "singer.mid")
            data = dict(title="The new demo", artist="Test", downbeats=[.1, 2.1, 4.0, 6, 7.9], bpm=120,
                        rows=[[["new", "verse"], [[200, 750], [800, 1500]]]], extraction=dict(lyricPart="voice",
                        detectedGrid=dict(downbeats=[.1, 2.1, 4., 6., 7.9], beatsPerBar=[4, 3, 4, 4]),
                        parts={"voice":dict(role="mixed-vocals", midi="singer.mid", label="Recorded vocal"),
                               "keys":dict(role="instrument", midi="keys.mid", label="Keys")}))
            (folder / "analysis.json").write_text(json.dumps(data))
            (folder / "source.json").write_text('{"seconds":8}')
            self.assertNotIn(source_id, [r["id"] for r in self.req("api/songs")[1]])
            self.assertNotIn(source_id, [r["song"] for r in self.req("api/rhythm-candidates", {"song": self.song})[1]])
            (folder / "complete.json").write_text('{}')
            self.assertIn(source_id, [r["id"] for r in self.req("api/songs")[1]])
            self.assertIn(source_id, [r["song"] for r in self.req("api/rhythm-candidates", {"song": self.song})[1]])
            score = self.req("api/songs/" + source_id)[1]
            self.assertLessEqual(score["bars"][0], 0)
            self.assertGreaterEqual(score["bars"][-1], score["seconds"])
            self.assertEqual(score["observedBeatsByBar"]["2"], 3)
            matches = self.req("api/matches", {"song": source_id})[1]
            self.assertTrue(matches)
            self.assertTrue(all(p["sourceSong"] == source_id for d in matches for p in d["parts"]))
            found = self.req("api/sections?q=new%20verse")[1]
            self.assertTrue(any(r["song"] == source_id for r in found))
        finally:
            shutil.rmtree(folder)

    def test_most_fun_stars_overrides_and_clear(self):
        route = "api/songs?sort=fun"
        def pick(song):
            return next(s for s in self.req(route)[1] if s["id"] == song)
        self.req("api/favorites", {"song": self.song, "favorite": True})
        try:
            self.assertEqual(pick(self.song)["score"], 5)
            self.assertIsNone(pick(self.song)["rating"])
            self.assertEqual(self.req("api/fun-rating", {"song": self.song, "rating": 2})[0], 200)
            self.assertEqual(pick(self.song)["score"], 2)
            self.assertTrue(pick(self.song)["favorite"])
            self.req("api/fun-rating", {"song": "other", "rating": 5})
            self.assertEqual(self.req(route)[1][0]["id"], "other")
            self.assertEqual(VersionStore(os.environ["KARAOKE_SONG_BUILDER_DB"]).fun_ratings()["other"], 5)
            for invalid in (True, 0, 6, 2.5):
                self.assertEqual(self.req("api/fun-rating", {"song": "other", "rating": invalid})[0], 400)
            self.assertEqual(pick("other")["rating"], 5)
            self.req("api/fun-rating", {"song": self.song, "rating": None})
            self.assertEqual(pick(self.song)["score"], 5)
        finally:
            self.req("api/fun-rating", {"song": "other", "rating": None})
            self.req("api/fun-rating", {"song": self.song, "rating": None})
            self.req("api/favorites", {"song": self.song, "favorite": False})

    def test_singalong_estimate_uses_returning_phrases(self):
        from song_builder import singalong_estimate
        chorus = ["Sing again!", "Turn around", "SING AGAIN", "Turn around."] * 2
        unique = ["First line", "Second line", "Third line", "Last line"]
        self.assertEqual(singalong_estimate(chorus)["estimate"], 4)
        self.assertEqual(singalong_estimate(unique)["estimate"], 1)
        timed_words = ["bring", "it", "back", "again"] * 4
        self.assertEqual(singalong_estimate(timed_words)["estimate"], 4)
        self.assertIsNone(singalong_estimate(["the", "a", "the", "the"] * 30)["estimate"])
        self.assertIsNone(singalong_estimate(["[Instrumental]"] * 8)["estimate"])

    def test_blank_favorites_search_and_validation(self):
        draft = {"song": self.song, "arrangement": "2", "parts": [], "name": "Start empty"}
        code, version = self.req("api/versions", draft)
        self.assertEqual(code, 201)
        self.assertEqual(version["parts"], [])
        self.assertEqual(self.req("api/favorites", {"song": self.song, "favorite": True})[0], 200)
        catalog = self.req("api/songs")[1]
        self.assertEqual(catalog[0]["id"], self.song)
        self.assertTrue(catalog[0]["favorite"])
        self.assertEqual({s["song"] for s in self.req("api/sections?favorites=1")[1]}, {self.song})
        self.assertTrue(self.req("api/sections?q=come%20back")[1])
        self.req("api/favorites", {"song": self.song, "favorite": False})
        self.assertEqual(self.req("api/versions", draft, Origin="https://elsewhere.example")[0], 403)
        self.assertEqual(self.req("api/preview", {"draft": draft, "first": 4, "end": 2})[0], 400)


if __name__ == "__main__":
    unittest.main()
