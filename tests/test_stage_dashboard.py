"""The page of the realtumblr theme: what a singer looks for is inside the window, whatever its shape."""
import json
import subprocess
import unittest

import stage_show


@unittest.skipUnless(stage_show.godot(), "scripts/install-godot has not run")
class Dashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        done = subprocess.run([str(stage_show.godot()), "--headless", "--path", str(stage_show.PROJECT), "-s", "tests/dashboard.gd"],
                              capture_output=True, text=True, timeout=60)
        heard = [line for line in done.stdout.splitlines() if line.startswith("DASHBOARD ")]
        if not heard or "SCRIPT ERROR" in done.stderr:
            raise AssertionError(done.stdout[-500:] + done.stderr[-2000:])
        cls.pages = json.loads(heard[0].split(" ", 1)[1])
        cls.photos = json.loads(next(line for line in done.stdout.splitlines() if line.startswith("PHOTOS ")).split(" ", 1)[1])

    def inside(self, page, key):
        left, top, right, foot = page[key]
        wide, high = page["size"]
        with self.subTest(window=page["window"], mic=page["index"], rows=page["rows"], what=key):
            self.assertGreaterEqual(left, 0)
            self.assertGreaterEqual(top, 0)
            self.assertLessEqual(right, wide)
            self.assertLessEqual(foot, high)

    def test_all_shapes_of_window_are_here(self):
        self.assertEqual({(p["window"], p["index"], p["rows"]) for p in self.pages},
                         {(w, n, r) for w in ("one", "two", "four") for n in range(4) for r in (2, 3, 4)})

    def test_notes_and_heart_are_in_the_window_while_somebody_sings(self):
        for page in self.pages:
            for key in ("notes", "signs"):
                self.inside(page, key)

    def test_every_line_and_the_portrait_that_counts_are_in_the_window(self):
        for page in self.pages:
            for key in ("portrait", *(f"line {r}" for r in range(page["rows"]))):
                self.inside(page, key)
            left, top, right, foot = page["portrait"]
            x, y = page["face"]   # Where the badge flies to.
            self.assertAlmostEqual(x, (left + right) / 2, delta=2)
            self.assertAlmostEqual(y, (top + foot) / 2, delta=2)

    def test_the_notes_never_run_into_the_gifs(self):
        for page in self.pages:
            self.assertGreater(page["notes"][1], page[f"line {page['rows'] - 1}"][3])

    def test_added_tags_show_only_where_there_is_room(self):
        for page in self.pages:
            self.assertEqual(page["tags"] > 0, page["window"] != "two", page["window"])

    def test_at_rest_the_portrait_stands_at_the_top_of_its_post(self):
        for page in self.pages:
            scale = (page["far"]["line 0"][2] - page["far"]["line 0"][0]) / 500
            self.assertAlmostEqual((page["far"]["line 0"][1] - page["far"]["portrait"][1]) / scale, 46, delta=.5)

    def test_every_photograph_is_there_used_and_credited(self):
        theme = stage_show.PROJECT / "themes/realtumblr"
        used = [name for kind in self.photos for name in kind]
        self.assertEqual({len(kind) for kind in self.photos}, {7})
        self.assertEqual(sorted(used), sorted(path.stem for path in (theme / "photos").iterdir()))
        credits = (theme / "CREDITS.md").read_text().splitlines()
        for name in used:
            row, = [line for line in credits if line.startswith(f"| `photos/{name}.webp` |")]
            self.assertTrue("commons.wikimedia.org/wiki/File:" in row and row.endswith("| CC0 |"), row)

    def test_a_cut_brings_a_new_photograph_that_no_other_line_has(self):
        for page in self.pages:
            where = (page["window"], page["index"], page["rows"])
            for before, after in zip(page["cuts"], page["cuts"][1:]):
                self.assertNotEqual(before, after, where)
            for shows in page["cuts"]:
                shown = [n for pair in shows for n in pair]
                twice = max(0, len(shown) - 7)   # Four strips have eight places, and a kind has seven photographs.
                self.assertEqual(len(shown) - len(set(shown)), twice, where)


if __name__ == "__main__":
    unittest.main()
