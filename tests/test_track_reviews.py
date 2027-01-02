"""Unit tests for linux-four/track_reviews.py."""
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
import track_reviews


ORIGIN = "https://desktop.example.ts.net:8444"


class TrackReviewsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store_dir = Path(self.tmp.name) / "reviews"
        handler = track_reviews.make_handler(self.store_dir, ORIGIN)
        handler.log_message = lambda *args, **kwargs: None
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.tmp.cleanup()

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def get(self, path):
        req = Request(self.url(path), method="GET")
        try:
            with urlopen(req) as resp:
                return resp.status, dict(resp.headers), json.loads(resp.read().decode("utf-8"))
        except HTTPError as err:
            with err:
                return err.code, dict(err.headers), json.loads(err.read().decode("utf-8"))

    def post(self, path, body, origin=ORIGIN, content_type="application/json"):
        raw = json.dumps(body).encode("utf-8") if not isinstance(body, (bytes, bytearray)) else body
        headers = {}
        if origin is not None:
            headers["Origin"] = origin
        if content_type is not None:
            headers["Content-Type"] = content_type
        req = Request(self.url(path), data=raw, headers=headers, method="POST")
        try:
            with urlopen(req) as resp:
                return resp.status, dict(resp.headers), json.loads(resp.read().decode("utf-8"))
        except HTTPError as err:
            with err:
                return err.code, dict(err.headers), json.loads(err.read().decode("utf-8"))

    def test_get_empty_page(self):
        status, headers, data = self.get("/long-drive-sections-gallery")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Cache-Control"), "no-store")
        self.assertEqual(data, {"page": "long-drive-sections-gallery", "items": {}})
        self.assertFalse((self.store_dir / "long-drive-sections-gallery.json").exists())

    def test_post_checkoff_persists_and_toggles(self):
        status, headers, data = self.post(
            "/long-drive-sections-gallery",
            {
                "id": "s1",
                "done": True,
                "pick": "ww808",
                "pickLabel": "A · Wonderwall 808 + Clean Lead",
                "note": "this is good",
            },
            content_type="application/json; charset=utf-8",
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Cache-Control"), "no-store")
        self.assertEqual(data["page"], "long-drive-sections-gallery")
        self.assertTrue(data["updatedAt"].endswith("Z"))
        item = data["items"]["s1"]
        self.assertTrue(item["done"])
        self.assertEqual(item["pick"], "ww808")
        self.assertEqual(item["pickLabel"], "A · Wonderwall 808 + Clean Lead")
        self.assertEqual(item["note"], "this is good")
        self.assertTrue(item["updatedAt"].endswith("Z"))

        disk_file = self.store_dir / "long-drive-sections-gallery.json"
        self.assertTrue(disk_file.is_file())
        disk_data = json.loads(disk_file.read_text(encoding="utf-8"))
        self.assertEqual(disk_data, data)

        # GET returns persisted state
        g_status, _, g_data = self.get("/long-drive-sections-gallery")
        self.assertEqual(g_status, 200)
        self.assertEqual(g_data, data)

        # Toggle done back to false (preserving pick/note when omitted)
        t_status, _, t_data = self.post(
            "/long-drive-sections-gallery",
            {"id": "s1", "done": False},
        )
        self.assertEqual(t_status, 200)
        self.assertFalse(t_data["items"]["s1"]["done"])
        self.assertEqual(t_data["items"]["s1"]["pick"], "ww808")
        self.assertEqual(t_data["items"]["s1"]["note"], "this is good")

        # Update note and pick explicitly
        u_status, _, u_data = self.post(
            "/long-drive-sections-gallery",
            {"id": "s1", "done": True, "pick": "orig", "pickLabel": "Original Skrillex", "note": ""},
        )
        self.assertEqual(u_status, 200)
        self.assertTrue(u_data["items"]["s1"]["done"])
        self.assertEqual(u_data["items"]["s1"]["pick"], "orig")
        self.assertEqual(u_data["items"]["s1"]["note"], "")

    def test_invalid_slugs_and_path_traversal_rejected(self):
        bad_paths = [
            "/",
            "/../secret",
            "/foo/bar",
            "/UPPER",
            "/-leading-dash",
            "/_leading_under",
            "/%2e%2e",
            "/page.json",
            "/" + ("a" * 65),
        ]
        for path in bad_paths:
            with self.subTest(method="GET", path=path):
                status, _, _ = self.get(path)
                self.assertEqual(status, 400)
            with self.subTest(method="POST", path=path):
                status, _, _ = self.post(path, {"id": "s1", "done": True})
                self.assertEqual(status, 400)

        for bad_id in ("", "../x", "a/b", "S1", "-s1", "a" * 65, 123):
            with self.subTest(bad_id=bad_id):
                status, _, _ = self.post("/valid-page", {"id": bad_id, "done": True})
                self.assertEqual(status, 400)

        for bad_payload in (
            {"id": "s1", "done": "true"},
            {"id": "s1", "done": 1},
            {"id": "s1"},
            {"id": "s1", "done": True, "note": 42},
            b"not-json",
            b"[]",
        ):
            with self.subTest(bad_payload=bad_payload):
                status, _, _ = self.post("/valid-page", bad_payload)
                self.assertEqual(status, 400)

    def test_bad_origin_and_content_type_rejected(self):
        cases = [
            (None, "application/json"),
            ("https://evil.example", "application/json"),
            (ORIGIN, None),
            (ORIGIN, "text/plain"),
            (ORIGIN, "application/x-www-form-urlencoded"),
        ]
        for origin, content_type in cases:
            with self.subTest(origin=origin, content_type=content_type):
                status, _, _ = self.post(
                    "/long-drive-sections-gallery",
                    {"id": "s1", "done": True},
                    origin=origin,
                    content_type=content_type,
                )
                self.assertEqual(status, 403)

    def test_concurrent_and_sequential_updates(self):
        def worker(i):
            status, _, data = self.post(
                "/concurrent-page",
                {"id": f"s{i}", "done": (i % 2 == 0), "pick": f"opt-{i}", "note": f"note {i}"},
            )
            self.assertEqual(status, 200)
            return data

        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(worker, range(1, 17)))

        status, _, final = self.get("/concurrent-page")
        self.assertEqual(status, 200)
        self.assertEqual(len(final["items"]), 16)
        for i in range(1, 17):
            item = final["items"][f"s{i}"]
            self.assertEqual(item["done"], i % 2 == 0)
            self.assertEqual(item["pick"], f"opt-{i}")
            self.assertEqual(item["note"], f"note {i}")

        # Sequential update on top of concurrent state
        s2, _, updated = self.post(
            "/concurrent-page",
            {"id": "s1", "done": True, "note": "updated sequentially"},
        )
        self.assertEqual(s2, 200)
        self.assertTrue(updated["items"]["s1"]["done"])
        self.assertEqual(updated["items"]["s1"]["note"], "updated sequentially")

        # Verify no leftover temp files
        files = sorted(p.name for p in self.store_dir.iterdir())
        self.assertEqual(files, ["concurrent-page.json"])

    def test_approval_queue_all_lists_saved_pages_and_manifests(self):
        tracks_dir = Path(self.tmp.name) / "tracks"
        (tracks_dir / "demo-review").mkdir(parents=True)
        manifest = {
            "page": "demo-review",
            "title": "Demo Song Review",
            "url": "/karaoke/tracks/demo-review/",
            "items": [{"id": "s1", "title": "Intro"}],
        }
        (tracks_dir / "demo-review" / "review-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        # Rebind handler with isolated tracks_dir
        self.server.RequestHandlerClass.tracks_dir = tracks_dir

        st_post, _, _ = self.post("/demo-review", {"id": "s1", "done": False, "note": "make horns louder"})
        self.assertEqual(st_post, 200)

        status, headers, data = self.get("/approval-queue?all=1")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Cache-Control"), "no-store")
        self.assertIn("demo-review", data["pages"])
        self.assertEqual(data["pages"]["demo-review"]["items"]["s1"]["note"], "make horns louder")
        self.assertEqual(len(data["manifests"]), 1)
        self.assertEqual(data["manifests"][0]["page"], "demo-review")

    def test_good_enough_status_persists_and_preserves_on_note_update(self):
        # Set explicit good_enough status (omitting done derives done=True)
        st, _, data = self.post("/demo-review", {"id": "t01", "status": "good_enough", "note": "good enough for now"})
        self.assertEqual(st, 200)
        item = data["items"]["t01"]
        self.assertEqual(item["status"], "good_enough")
        self.assertTrue(item["done"])
        self.assertEqual(item["note"], "good enough for now")

        # Updating a note with legacy {done: true} preserves good_enough instead of clobbering to approved
        st2, _, data2 = self.post("/demo-review", {"id": "t01", "done": True, "note": "revisit bass later"})
        self.assertEqual(st2, 200)
        self.assertEqual(data2["items"]["t01"]["status"], "good_enough")
        self.assertTrue(data2["items"]["t01"]["done"])

        # Promote to approved, then reset to pending
        st3, _, data3 = self.post("/demo-review", {"id": "t01", "status": "approved"})
        self.assertEqual(st3, 200)
        self.assertEqual(data3["items"]["t01"]["status"], "approved")
        self.assertTrue(data3["items"]["t01"]["done"])

        st4, _, data4 = self.post("/demo-review", {"id": "t01", "status": "pending"})
        self.assertEqual(st4, 200)
        self.assertEqual(data4["items"]["t01"]["status"], "pending")
        self.assertFalse(data4["items"]["t01"]["done"])

        # Reject invalid status
        st_bad, _, _ = self.post("/demo-review", {"id": "t01", "status": "maybe"})
        self.assertEqual(st_bad, 400)


if __name__ == "__main__":
    unittest.main()
