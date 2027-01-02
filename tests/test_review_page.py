"""Unit tests for linux-four/review_page.py and per-version comment persistence."""
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
import review_page
import track_reviews

ORIGIN = "https://desktop.example.ts.net:8444"


class ReviewPageTests(unittest.TestCase):
    def test_render_includes_per_version_comment_inputs_and_valid_slugs(self):
        sections = [
            {
                "id": "s01",
                "title": "Sample Comparison",
                "bars": "Bars 1–16",
                "theme": "theme = rio",
                "desc": "Compare version A vs B.",
                "sync": True,
                "options": [
                    {"key": "opt_a", "label": "A · Version One", "src": "a.mp3", "length": 12.5, "note": "Note A"},
                    {"key": "opt_b", "label": "B · Version Two", "src": "b.mp3", "length": 12.5, "note": "Note B"},
                ],
            }
        ]
        peaks = {"s01__opt_a": [10, 50, 90], "s01__opt_b": [20, 60, 80]}
        out = review_page.render_review_html(
            page_slug="sample-review",
            eyebrow="KARAOKE PLAYGROUND 4 / TEST",
            title="Sample Review",
            intro_html="Compare options and leave comments per version.",
            footer_html="Test footer.",
            sections=sections,
            peaks=peaks,
            cache_bust="123",
        )
        self.assertIn("const REVIEW_PAGE = 'sample-review';", out)
        self.assertIn("data-vc-input", out)
        self.assertIn("versionControllers", out)
        self.assertIn("per-version comments", out.lower())
        self.assertIn("ver-badge", out)
        self.assertIn("/karaoke/tracks/approval-queue/", out)
        self.assertIn("opt_a", out)
        self.assertIn("opt_b", out)
        self.assertEqual(review_page.version_review_id("s01", "opt_a"), "s01__opt_a")
        self.assertTrue(track_reviews.is_valid_slug("s01__opt_a"))

    def test_invalid_option_slug_rejected(self):
        with self.assertRaises(ValueError):
            review_page.version_review_id("s01", "Bad Key!")

    def test_per_version_comments_roundtrip_with_track_reviews_server(self):
        with tempfile.TemporaryDirectory() as td:
            handler = track_reviews.make_handler(Path(td) / "reviews", ORIGIN)
            handler.log_message = lambda *args, **kwargs: None
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            port = server.server_port
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                base = f"http://127.0.0.1:{port}/continuous-mix-review"
                for item_id, pick, note, done in (
                    ("s06__forever_rio", "forever_rio", "Loop hits cleanly on M3!", True),
                    ("s06__early_b116", "early_b116", "Good backup if crowd wants faster jump", True),
                    ("s06", "forever_rio", "Winner: full Kylie Forever into Rio", True),
                ):
                    req = Request(
                        base,
                        data=json.dumps({"id": item_id, "done": done, "pick": pick, "note": note}).encode("utf-8"),
                        headers={"Origin": ORIGIN, "Content-Type": "application/json"},
                        method="POST",
                    )
                    with urlopen(req) as resp:
                        self.assertEqual(resp.status, 200)
                with urlopen(Request(base, method="GET")) as resp:
                    saved = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(saved["items"]["s06__forever_rio"]["note"], "Loop hits cleanly on M3!")
                self.assertEqual(saved["items"]["s06__early_b116"]["note"], "Good backup if crowd wants faster jump")
                self.assertTrue(saved["items"]["s06"]["done"])
                self.assertEqual(saved["items"]["s06"]["pick"], "forever_rio")
            finally:
                server.shutdown()
                server.server_close()
                t.join(timeout=5)

    def test_deployed_continuous_mix_review_page_if_present(self):
        idx = Path("/mnt/storage/holmes-karaoke/tracks/continuous-mix-review/index.html")
        if not idx.is_file():
            self.skipTest("continuous-mix-review not built yet")
        text = idx.read_text(encoding="utf-8")
        self.assertIn("const REVIEW_PAGE = 'continuous-mix-review';", text)
        self.assertIn("per-version comments", text.lower())
        self.assertIn("kylie", text.lower())
        self.assertIn("booty", text.lower())
        self.assertIn("global", text.lower())
        mf = Path("/mnt/storage/holmes-karaoke/tracks/continuous-mix-review/review-manifest.json")
        self.assertTrue(mf.is_file(), "Missing review-manifest.json for approval queue")
        mdata = json.loads(mf.read_text(encoding="utf-8"))
        self.assertEqual(mdata["page"], "continuous-mix-review")
        self.assertGreaterEqual(len(mdata["items"]), 20)
        self.assertTrue(all(len(it.get("options", [])) >= 1 for it in mdata["items"]))
        self.assertTrue(all(it.get("latestPublishedAt", "").endswith("Z") for it in mdata["items"]))

    def test_a_page_with_a_dead_player_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            mix, staging = Path(root) / "mix", Path(root) / "staging"
            (mix / "clips").mkdir(parents=True)
            staging.mkdir()
            (mix / "clips/a.mp3").write_bytes(b"sound")
            page = lambda src: dict(page_slug="staging", title="Staging", sections=[
                {"id": "s01", "title": "One", "options": [{"key": "v1", "label": "v1", "src": src}]}])
            # The link that works on the mix page is dead from the folder beside it.
            with self.assertRaisesRegex(ValueError, "s01__v1: clips/a.mp3"):
                review_page.write_review_manifest(staging, **page("clips/a.mp3"))
            self.assertFalse((staging / "review-manifest.json").exists())
            review_page.write_review_manifest(staging, **page("../mix/clips/a.mp3"))
            self.assertIn("/karaoke/tracks/mix/clips/a.mp3", (staging / "review-manifest.json").read_text())

    def test_a_version_can_carry_synth_singers_and_the_record(self):
        with tempfile.TemporaryDirectory() as root:
            out = Path(root)
            for name in ("synth", "record", "plain"):
                (out / f"{name}.mp3").write_bytes(b"sound")
            page = lambda *options: dict(page_slug="p", title="P", sections=[{"id": "s", "title": "S", "options": list(options)}])
            path = review_page.write_review_manifest(out, **page(
                dict(key="a", label="A", src="synth.mp3", recordSrc="record.mp3"),
                dict(key="b", label="B", src="record.mp3", synthSrc="synth.mp3"),
                dict(key="c", label="C", src="plain.mp3")))
            a, b, c = json.loads(path.read_text())["items"][0]["options"]
            for option in (a, b):
                self.assertEqual((option["synth"], option["record"]),
                                 ("/karaoke/tracks/p/synth.mp3", "/karaoke/tracks/p/record.mp3"))
            self.assertFalse({"synth", "record"} & set(c))
            with self.assertRaisesRegex(ValueError, "s__a: gone.mp3"):
                review_page.write_review_manifest(out, **page(dict(key="a", label="A", src="synth.mp3", recordSrc="gone.mp3")))

    def test_write_review_manifest_stamps_latest_published_at(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            (out / "clips").mkdir()
            (out / "clips" / "v1.mp3").write_bytes(b"v1")
            (out / "clips" / "v2.mp3").write_bytes(b"v2")
            mf = review_page.write_review_manifest(
                out,
                page_slug="demo-page",
                title="Demo",
                sections=[{
                    "id": "t01",
                    "title": "Demo Tx",
                    "options": [
                        {"key": "v2", "label": "V2", "src": "clips/v2.mp3", "latest": True},
                        {"key": "v1", "label": "V1", "src": "clips/v1.mp3"},
                    ],
                }],
            )
            data = json.loads(mf.read_text(encoding="utf-8"))
            pub = data["items"][0]["latestPublishedAt"]
            self.assertRegex(pub, r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


if __name__ == "__main__":
    unittest.main()
