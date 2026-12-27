"""Exercise the HTTP-to-SQLite contract and compare reopened versions after a library update."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.server import ThreadingHTTPServer
from http.client import HTTPConnection
import io
import json
import os
from pathlib import Path
import sqlite3
import shutil
import subprocess
import tempfile
import threading
import unittest
from urllib.parse import urlsplit
import wave

from song_builder_store import VersionStore


class ServiceTest(unittest.TestCase):
    song = "firework-test"

    def test_song_page_can_open_and_prepare_matches_during_a_version_write(self):
        from song_builder import Builder
        with tempfile.TemporaryDirectory() as folder:
            app = Builder(os.environ["BUILDER_TEST_ZONE"], Path(folder)/"versions.db")
            with closing(app.store.connect()) as writer:
                writer.execute("BEGIN EXCLUSIVE")
                writer.execute("INSERT INTO favorites VALUES (?)", (self.song,))
                lead = app.source(self.song)
                self.assertFalse(next(r["favorite"] for r in app.catalog() if r["id"] == self.song))
                self.assertTrue(app.chant_match(lead)["parts"])
                writer.commit()
                self.assertTrue(next(r["favorite"] for r in app.catalog() if r["id"] == self.song))
            # A contended optimization must not turn a successful ranking into HTTP 500.
            with closing(app.prepared.connection()) as cache_writer:
                cache_writer.execute("BEGIN IMMEDIATE")
                rows = app.rhythm_candidates(lead, instrument=lead["parts"][0]["id"])
                self.assertTrue(rows)
                cache_writer.rollback()

    def req(self, path, data=None, *, base=None, **headers):
        host = urlsplit(base or os.environ["BUILDER_TEST_URL"])
        with closing(HTTPConnection(host.hostname, host.port, timeout=60)) as conn:
            if data is None:
                conn.request("GET", "/" + path)
            else:
                conn.request("POST", "/" + path, json.dumps(data),
                             headers={"Content-Type": "application/json", **headers})
            res = conn.getresponse()
            body = res.read()
            return res.status, json.loads(body) if res.getheader("Content-Type").startswith("application/json") else body

    def test_cold_navigation_can_never_reserve_the_audio_workers(self):
        from song_builder import Builder, Handler
        class QuietHandler(Handler):
            def log_message(self, *args):
                pass

        with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler) as http:
            app = Builder(os.environ["BUILDER_TEST_ZONE"], Path(tmp) / "versions.db")
            http.app, http.origins = app, set()
            serving = threading.Thread(target=http.serve_forever, daemon=True)
            serving.start()
            base = f"http://127.0.0.1:{http.server_port}/"
            params = {"song": self.song}
            def fetch(path, body=None):
                return self.req(path, body, base=base)

            entered, both, release = threading.Event(), threading.Barrier(2), threading.Event()
            computations = []
            try:
                lead = app.source(self.song)
                warm = dict(params, instrument=lead["parts"][0]["id"], firstBar=2, endBar=6)
                warm_rows = fetch("api/rhythm-candidates", warm)[1]
                self.assertTrue(warm_rows)
                code, saved = fetch("api/versions", dict(params, parts=[], name="Concurrency rehearsal"))
                self.assertEqual(code, 201)
                real_rank, candidates = app._rank_library, app.rhythm_candidates

                def blocked_rank(*args):
                    computations.append(args[0])
                    entered.set()
                    if not release.wait(timeout=12):
                        raise AssertionError("Ranking did not release")
                    return real_rank(*args)

                def track(target, **kwargs):
                    if not kwargs.get("instrument"):
                        both.wait(timeout=6)
                    return candidates(target, **kwargs)

                app._rank_library, app.rhythm_candidates = blocked_rank, track
                with ThreadPoolExecutor(max_workers=5) as pool:
                    slow = [pool.submit(fetch, "api/rhythm-candidates", params) for _ in range(2)]
                    try:
                        self.assertTrue(entered.wait(timeout=6))
                        hit = pool.submit(fetch, "api/rhythm-candidates", warm)
                        audition = pool.submit(fetch, "api/rhythm-draft", dict(params, donor="rhythm-donor", sequence="matched"))
                        mix = pool.submit(fetch, "api/versions/" + saved["id"] + "/mix.mp3")
                        self.assertEqual(hit.result(timeout=6), (200, warm_rows))
                        status, draft = audition.result(timeout=6)
                        self.assertEqual(status, 200, draft)
                        self.assertTrue(draft["parts"])
                        status, body = mix.result(timeout=6)
                        self.assertEqual(status, 200)
                        self.assertGreater(len(body), 1000)
                    finally:
                        release.set()
                    self.assertEqual(slow[0].result(), slow[1].result())
                self.assertEqual(computations, [self.song], "concurrent navigation must share one ranking")
            finally:
                release.set()
                http.shutdown()
                serving.join()

    def test_audition_score_is_separate_from_audio_render_workers(self):
        from song_builder import Builder
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder:
            app = Builder(os.environ["BUILDER_TEST_ZONE"], Path(folder) / "score.db")
            song = app.source(self.song, "2")
            sec = next(s for s in song["sections"] if s["words"])
            voice = next(v for v in song["voices"] if v["label"] == "Backing vocals")
            part = dict(sourceSong=self.song, section=sec["id"], voice=voice["id"], mic=1,
                        startBar=sec["startBar"], endBar=sec["endBar"], mode="singer",
                        instruments=[song["parts"][0]["id"]])
            draft = dict(song=self.song, arrangement="2", parts=[part])
            with patch.object(app, "work", side_effect=AssertionError("audio worker requested")):
                sheet = app.audition_score(draft, part["startBar"], part["endBar"])
            expected = app.chart_lyrics(draft)
            self.assertEqual(sheet["words"], expected["words"])
            self.assertEqual(sheet["rests"], expected["rests"])
            self.assertTrue(sheet["notes"])
            self.assertTrue(all(start < end and mic == 1 for start, end, pitch, velocity, mic in sheet["notes"]))

    def test_saved_mix_is_seekable_and_lead_sheet_survives_unmarked_bars(self):
        manifest = Path(os.environ["BUILDER_TEST_ZONE"]) / "songs/firework-test.json"
        before = manifest.read_bytes()
        book = json.loads(before)
        full = next(c for c in book["cuts"] if c["id"] == "full")
        # The final word has reliable timing, but occurs outside every donor
        # lyric section. It must still be visible to the lead singer.
        full["lyricLines"].append([["Goodnight", 7600, 7870]])
        try:
            manifest.write_text(json.dumps(book))
            lead = self.req("api/songs/" + self.song)[1]
            self.assertFalse(any(w[0] == "Goodnight" for s in lead["sections"] for w in s["words"]))
            coda = [w for w in lead["leadWords"] if w["text"] == "Goodnight"]
            self.assertEqual([(w["start"], w["end"], w["mic"]) for w in coda], [(7.6, 7.87, 0)])
            draft = dict(song=self.song, arrangement="dettato", parts=[], name="Full song",
                         example={"collection": "Examples", "style": "matched"})
            code, saved = self.req("api/versions", draft)
            self.assertEqual(code, 201, saved)
        finally:
            manifest.write_bytes(before)
        version = saved["id"]
        listed = self.req("api/versions?song=" + self.song)[1]
        self.assertEqual(next(row for row in listed if row["id"] == version)["example"], draft["example"])
        lyrics = self.req("api/versions/" + version + "/lyrics")[1]
        self.assertEqual(lyrics["words"], [])
        self.assertEqual([w for w in lyrics["leadWords"] if w["text"] == "Goodnight"], coda)
        path = "/api/versions/" + version + "/mix.mp3"
        host = urlsplit(os.environ["BUILDER_TEST_URL"])

        def fetch(method="GET", span=None):
            with closing(HTTPConnection(host.hostname, host.port, timeout=60)) as conn:
                conn.request(method, path, headers={"Range": span} if span else {})
                response = conn.getresponse()
                return response.status, dict(response.getheaders()), response.read()

        with ThreadPoolExecutor(max_workers=2) as pool:
            initial, tail = pool.map(lambda span: fetch(span=span), ("bytes=0-63", "bytes=-64"))
        status, headers, complete = fetch()
        self.assertEqual((status, headers["Content-Type"], headers["Accept-Ranges"]), (200, "audio/mpeg", "bytes"))
        size = len(complete)
        self.assertGreater(size, 1000)
        self.assertEqual(initial[0], 206)
        self.assertEqual(initial[1]["Content-Range"], f"bytes 0-63/{size}")
        self.assertEqual(initial[2], complete[:64])
        self.assertEqual(tail[2], complete[-64:])
        self.assertEqual(fetch(span=f"bytes={size}-")[0], 416)
        self.assertEqual(fetch("HEAD")[1]["Content-Length"], str(size))
        self.assertEqual(fetch("HEAD")[2], b"")
        # Decode all the way through the saved file and verify the lead still
        # has audible material in the final second, where a user can seek.
        pcm = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-f", "mp3", "-i", "pipe:0",
                                       "-f", "s16le", "-ar", "24000", "-ac", "1", "pipe:1"], input=complete)
        self.assertGreaterEqual(len(pcm), round(7.87 * 24000) * 2)
        self.assertTrue(any(pcm[-48000:]))

    def test_keys_are_frozen_per_version_and_correctable_by_passage(self):
        source = self.req("api/songs/" + self.song)[1]
        self.assertEqual([r["key"] for r in source["detectedKeys"]], ["E major", "Ab major"])
        draft = dict(song=self.song, parts=[], name="Detected keys")
        status, first = self.req("api/versions", draft)
        self.assertEqual(status, 201)
        boundary = source["detectedKeys"][1]["startMs"]
        correction = dict(startMs=boundary, endMs=boundary+623, key="E major")
        status, second = self.req("api/versions", dict(first, name="Bar-line correction", keyChanges=[correction],
                                                       keyTimeline=[{"key":"invalid client score"}]))
        self.assertEqual(status, 201)
        self.assertEqual(second["keyTimeline"][1], dict(correction, source="edited"))
        self.assertEqual(second["keyTimeline"][2]["key"], "Ab major")
        self.assertEqual(first["keyTimeline"], self.req("api/versions/"+first["id"])[1]["keyTimeline"])
        self.assertEqual(first["keyTimeline"], self.req("api/versions", dict(second,keyChanges=[]))[1]["keyTimeline"])
        for changes in [[dict(correction,endMs=boundary-1)], [correction,correction], [dict(correction,key="junk")]]:
            self.assertEqual(self.req("api/versions",dict(first,keyChanges=changes))[0], 400)

    def test_bar_events_preserve_existing_changes_and_start_on_the_recording_grid(self):
        source = self.req("api/songs/"+self.song)[1]
        original = dict(song=self.song, arrangement=source["arrangement"],parts=[],name="Bar keys")
        bars=source["bars"]
        events=[{"bar":2,"key":"G minor"},{"bar":3,"key":"F major"}]
        status,v=self.req("api/versions",dict(original,keyEvents=events))
        self.assertEqual(status,201)
        edits=[(r["startMs"],r["endMs"],r["key"]) for r in v["keyTimeline"] if r["source"]=="edited"]
        self.assertEqual(edits,[(round(1000*bars[2]),round(1000*bars[3]),"G minor"),
                                (round(1000*bars[3]),4000,"F major")])
        self.assertEqual(v["keyTimeline"][-1]["key"],"Ab major")
        self.assertEqual(self.req("api/versions",dict(original,keyEvents=events[::-1]))[0],400)

    def test_reopen_snapshot_and_duplicate(self):
        code, matches = self.req("api/matches", {"song": self.song})
        self.assertEqual(code, 200)
        self.assertTrue(matches)
        draft = dict(matches[0], name="Room rehearsal")
        self.assertTrue(draft["parts"])
        code, version = self.req("api/versions", draft)
        self.assertEqual(code, 201, version)
        self.assertNotIn("example", next(row for row in self.req("api/versions?song=" + self.song)[1]
                                         if row["id"] == version["id"]))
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
                metadata = copy.sources(version["id"], audio=False)[self.song]
                self.assertTrue(metadata["sections"])
                self.assertFalse(copy.media_cache.exists(), "Reading a backed-up chart must not copy media BLOBs")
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
        status, focused_draft = self.req("api/rhythm-draft", dict(window, donor=best["id"]))
        self.assertEqual(status, 200, focused_draft)
        self.assertEqual(focused_draft["rhythmMatch"]["score"], focused["score"])
        self.assertEqual({p["startBar"] for p in focused_draft["parts"]}, {0, 2})
        at_reference = [p for p in focused_draft["parts"] if p["startBar"] == 2]
        self.assertTrue(all((p["rate"], p["offsetBeats"]) == (focused["rate"], focused["phaseBeats"])
                            for p in at_reference))
        from song_builder_rhythm import draft_speed_violations
        donor_score = self.req("api/songs/rhythm-donor")[1]
        self.assertEqual(draft_speed_violations(target, {"rhythm-donor": donor_score}, focused_draft["parts"]), [])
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
            import mido
            # An actual one-line singer, aligned to the test's word rows.
            # Published MIDI assets can contain dense polyphonic backing notes.
            score = mido.MidiFile(ticks_per_beat=500)
            singer = score.add_track("Sung words")
            previous = 0
            for start, stop in ((200, 500), (800, 1100), (7600, 7800)):
                singer.append(mido.Message("note_on", note=60, velocity=95, time=start-previous))
                singer.append(mido.Message("note_off", note=60, time=stop-start))
                previous = stop
            score.save(folder / "singer.mid")
            shutil.copyfile(sorted((zone / "assets").glob("*.mid"))[0], folder / "keys.mid")
            data = dict(title="The new demo", artist="Test", downbeats=[.1, 2.1, 4.0, 6, 7.9], bpm=120,
                        rows={"voice": [[["new"], [[200,750]]], [["verse"], [[800,1500]]], [["outro"], [[7600,7800]]]],
                              "response": [[["echo"], [[2200,2600]]]]},
                        lyricRegions=[{"kind":"verse", "startMs":200, "endMs":1500}], extraction=dict(lyricPart="voice",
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
            request = {"song": self.song}
            raw = self.req("api/rhythm-candidates", dict(request, preferChants=False))[1]
            # Simulate a playlist edit without changing either recording or its cached MIDI score.
            source_file = folder / "source.json"
            source_file.write_text(json.dumps({"seconds": 8, "track": "Test - The new demo", "manifest": {"lists": ["songs", "chants"]}}))
            both = self.req("api/rhythm-candidates", request)[1]
            self.assertTrue(next(r["chant"] for r in both if r["song"] == source_id))
            self.assertEqual([(r["song"], r["score"]) for r in raw], [(r["song"], r["score"]) for r in both])
            from song_builder_playlist import FinishedRecordings
            with tempfile.TemporaryDirectory() as root:
                records = FinishedRecordings(folder.parent, Path(root) / "midi-zone")
                playlist = Path(root) / "chord-progressions" / "chants.md"
                playlist.parent.mkdir()
                playlist.write_text("# Chants\n- Test - The new demo (Remix)\n")
                self.assertFalse(next(r["chant"] for r in records.catalog() if r["id"] == source_id))
                playlist.write_text("# Chants\n- Test - The new demo\n")
                self.assertTrue(next(r["chant"] for r in records.catalog() if r["id"] == source_id))
            # Give just the lower-ranked recording membership. The default selection
            # must change even when the process reuses a stored whole-song ranking.
            from song_builder import Builder
            from unittest.mock import patch
            app = Builder(zone, Path(os.environ["KARAOKE_SONG_BUILDER_DB"]))
            lead = app.source(self.song)
            low = raw[-1]["song"]
            edited = [dict(r, chant=r["id"] == low) for r in app.catalog()]
            with patch.object(app, "catalog", return_value=edited):
                self.assertEqual(app.rhythm_candidates(lead, limit=1)[0]["song"], low)
                self.assertEqual(app.rhythm_candidates(lead, limit=1, prefer_chants=False)[0]["song"], raw[0]["song"])
            with patch.object(app, "catalog", return_value=[dict(r, chant=False) for r in edited]):
                self.assertIsNone(app.chant_match(lead))
            score = self.req("api/songs/" + source_id)[1]
            self.assertLessEqual(score["bars"][0], 0)
            self.assertGreaterEqual(score["bars"][-1], score["seconds"])
            self.assertEqual(score["observedBeatsByBar"]["2"], 3)
            self.assertEqual([(w["text"], w["line"]) for w in score["leadWords"]],
                             [("new", 0), ("verse", 1), ("outro", 2)])
            self.assertEqual(score["leadWords"][-1]["end"], 7.8)
            self.assertFalse(any("outro" in s["text"] for s in score["sections"]))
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

    def test_persistent_matches_and_first_play_audio(self):
        from song_builder import Builder
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"builder.db"
            app = Builder(os.environ["BUILDER_TEST_ZONE"], path)
            lead = app.source(self.song)
            options = app.same_song_matches(lead,{})
            self.assertTrue(options)
            app.prepared.render(lead,options[0])
            ranked = app.rhythm_candidates(lead)
            self.assertTrue(ranked)
            reopened = Builder(app.zone,path)
            with patch("song_builder.suggest",side_effect=AssertionError("Recalculated saved matches")), \
                 patch.object(reopened,"_rank_library",side_effect=AssertionError("Re-ranked unchanged catalog")):
                self.assertEqual(reopened.same_song_matches(lead,{}),options)
                self.assertEqual(reopened.rhythm_candidates(lead),ranked)
            chant = app.chant_match(lead)
            self.assertEqual({p["sourceSong"] for p in chant["parts"]}, {"rhythm-donor"})
            with patch.object(reopened, "match_lane", side_effect=AssertionError("Rebuilt stored mic matches")):
                self.assertEqual(reopened.chant_match(lead), chant)
            _, sources = app.resolve(chant)
            app.prepared.render(lead, chant, sources)
            self.assertTrue(reopened.prepared.audio_url(lead, chant))
            self.assertFalse(reopened.prepared.audio_url(lead, dict(chant, sourceRevisions={"rhythm-donor": "updated"})))
            stream = reopened.prepared.mix_path(lead,options[0])
            self.assertGreater(stream.stat().st_size,10000)
            pcm = subprocess.check_output(["ffmpeg","-v","error","-i",str(stream),"-f","s16le","-ac","1","pipe:1"])
            self.assertTrue(any(pcm), "prepared whole-song audio is audible")
            changed = next(r["song"] for r in ranked)
            entries = [(r["id"],r["revision"] + ("x" if r["id"]==changed else ""))
                       for r in reopened.catalog() if r["id"]!=lead["id"]]
            with patch.object(reopened,"profile_cached", wraps=reopened.profile_cached) as profiles:
                updated = reopened._rank_library(lead["id"],lead["arrangement"],lead["revision"],entries,None,0,None)
            self.assertEqual([call.args[0] for call in profiles.call_args_list],[changed])
            self.assertEqual(len({r["id"] for r in updated}),len(updated))

    def test_worker_finishes_before_a_verified_transcript_repair(self):
        import fcntl
        import runpy
        audit = runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts"/"audit-lyric-markers"))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source_hash = "568e9a626ec75c5b81abc02fe67b5a3792bdb7710fbc23eb4e57772cbe8f47e9"
            rows = [[["audio"],[[100,400]]],[["no","audio"],[[177000,179430],[179430,181000]]]]
            for name, data in (("rows",rows),("analysis",{"rows":rows,"lyricTiming":{"method":"Whisper"}}),
                               ("source",{"sha256":source_hash})):
                (folder/(name+".json")).write_text(json.dumps(data))
            repair = audit["repair"]
            repair(folder)
            self.assertEqual(json.loads((folder/"rows.json").read_bytes()),rows)
            (folder/"complete.json").write_text('{"wordCount":3}')
            with (folder/".lease").open("a") as lock:
                fcntl.flock(lock,fcntl.LOCK_EX)
                repair(folder)
                self.assertEqual(json.loads((folder/"rows.json").read_bytes()),rows)
            repair(folder)
            repair(folder)
            self.assertEqual(json.loads((folder/"rows.json").read_bytes()),rows[:1])
            self.assertEqual(json.loads((folder/"analysis.json").read_bytes())["rows"],rows[:1])
            self.assertEqual(json.loads((folder/"complete.json").read_bytes())["wordCount"],1)

    def test_playlist_word_form_survives_different_whisper_line_breaks(self):
        from song_builder_playlist import FinishedRecordings
        hook = "every night the street lights point my way home to you"
        passages = ["watch the empty road", hook, "the first train passes", hook,
                    hook, "rain runs down the window", hook]
        rows = []
        expected = []
        t = 1000
        for i, passage in enumerate(passages):
            if i == 4:
                t += 9000   # Instrumental break before the returning chorus.
            start = t
            for j, word in enumerate(passage.split()):
                duration = 350 if j % 3 else 600
                rows.append([[word], [[t, t + duration]]])
                t += duration
                if i == 6 and word == "to":
                    t += 800   # Final word appears on its own display line.
            expected.append((passage, start / 1000, t / 1000))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "test"
            folder.mkdir()
            analysis = dict(title="Return", bpm=120, downbeats=list(range(0, t//1000+2, 2)),
                            rows=rows, lyricTiming={"method": "Whisper word-timing estimates"})
            (folder / "source.json").write_text(json.dumps(dict(seconds=t/1000)))
            (folder / "analysis.json").write_text(json.dumps(analysis))
            recordings = FinishedRecordings(root, root)
            sections = recordings.sections("playlist-test", 1)["sections"]
            self.assertEqual([s["label"] for s in sections],
                             ["Verse 1", "Chorus 1", "Verse 2", "Chorus 2", "Chorus 3", "Verse 3", "Chorus 4"])
            self.assertEqual([(s["text"], s["start"], s["end"]) for s in sections], expected)

            analysis["lyricRegions"] = [dict(kind="bridge", startMs=1000, endMs=t)]
            (folder / "analysis.json").write_text(json.dumps(analysis))
            reviewed = recordings.sections("playlist-test", 2)["sections"]
            self.assertEqual([s["label"] for s in reviewed], ["Bridge 1"])

    def test_complete_section_search_and_word_line_grouping(self):
        from song_builder import Builder
        from song_builder_playlist import phrase_rows
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder:
            app=Builder(os.environ["BUILDER_TEST_ZONE"],Path(folder)/"builder.db")
            entry=next(r for r in app.catalog() if r["id"]==self.song)
            numerous=[dict(entry,id=str(i)) for i in range(145)]
            with patch.object(app,"catalog",return_value=numerous), \
                 patch("song_builder.audio.section_index",return_value=[dict(id="section",label="Chorus",
                       text="Come home", startBar=0,endBar=4)]):
                self.assertEqual(len(app.search("come")),145)
        words=[[[w],[[t,t+200]]] for w,t in zip("come back to me now".split(),[0,220,440,680,2000])]
        grouped=phrase_rows(words,120)
        self.assertEqual([row[0] for row in grouped],[["come","back","to","me"],["now"]])
        self.assertEqual([t for _,ts in grouped for t in ts],[ts[0] for _,ts in words])
        self.assertEqual(phrase_rows(grouped,120),grouped)
        # Two words heard on one span share a row. The rest of the song still needs its lines.
        joined=[(["to","the"],[words[0][1][0]]*2),*words[1:]]
        lines=phrase_rows(joined,120)
        self.assertEqual(len(lines),len(grouped))
        self.assertEqual(lines[0][0][:2],["to","the"])
        self.assertEqual([w for line,_ in lines for w in line],[w for line,_ in joined for w in line])
        self.assertTrue(all(len(line)==len(times)<=8 for line,times in lines))
        self.assertEqual(phrase_rows(lines,120),lines)

    def test_blank_favorites_search_and_validation(self):
        draft = {"song": self.song, "arrangement": "2", "parts": [], "name": "Start empty"}
        code, version = self.req("api/versions", draft)
        self.assertEqual(code, 201)
        self.assertEqual(version["parts"], [])
        self.assertEqual(version["vocalMode"], "autoharmony")
        for mode in ("autotune", "off"):
            code, take = self.req("api/versions", dict(draft, vocalMode=mode))
            self.assertEqual(code, 201)
            self.assertEqual(self.req("api/versions/" + take["id"])[1]["vocalMode"], mode)
        self.assertEqual(self.req("api/versions", dict(draft, vocalMode="invalid"))[0], 400)
        self.assertEqual(self.req("api/versions", dict(draft, vocalEngine="invalid"))[0], 400)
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
