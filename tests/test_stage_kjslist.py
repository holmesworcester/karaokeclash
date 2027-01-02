"""The kjslist theme. Every page of its site is measured at the widths that windows have. Then four people sing a whole song
and miss nothing, and a second time nobody sings at all: the price of a line goes up with every word that lands and never
down, and in a rest a reader gets to every kind of page."""
import json
import re
from pathlib import Path
import subprocess
import tempfile
import unittest

import stage_show
from test_stage_heckler import FIRST, FPS, LAST, SECONDS, WORDS, write

FRONT, LIST, POST = range(3)
SONG = "A Song With Quite a Long Name (Remix)"   # The title that kjslist.gd gives the front page.
SAN_FRANCISCO = {
    "bayview", "bernal heights", "castro", "chinatown", "cole valley", "cow hollow", "dogpatch", "excelsior", "financial district", "glen park", "haight ashbury",
    "hayes valley", "inner richmond", "inner sunset", "japantown", "lower haight", "marina", "mission district", "nob hill", "noe valley", "north beach",
    "outer richmond", "outer sunset", "pacific heights", "portola", "potrero hill", "russian hill", "SOMA", "south beach", "telegraph hill", "tenderloin",
    "twin peaks", "upper market", "visitacion valley", "west portal", "western addition"}


def play(stem):
    """What the stage printed for a feed: {kind of line: [what it said]}."""
    done = subprocess.run([str(stage_show.godot()), "--headless", "--fixed-fps", str(FPS), "--path", str(stage_show.PROJECT),
                           "-s", "tests/kjslist.gd", "--", f"--film={stem}", "--theme=kjslist"], capture_output=True, text=True, timeout=300)
    said = {"PAGE": [], "FRAME": []}
    for line in done.stdout.splitlines():
        kind, _, rest = line.partition(" ")
        if kind in said:
            said[kind].append(json.loads(rest))
    return said, done.stdout[-500:] + done.stderr[-2000:]


@unittest.skipUnless(stage_show.godot(), "scripts/install-godot has not run")
class Site(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory(prefix="kjslist-") as work:
            song, rest = Path(work) / "song", Path(work) / "rest"
            write(song)
            # The same song with no lines in it.
            said = [json.loads(line) for line in song.with_suffix(".jsonl").read_text().splitlines()]
            rest.with_suffix(".jsonl").write_text("".join(json.dumps(dict(m, lines=[]) if m["t"] == "page" else dict(m, title="") if m["t"] == "song" else m) + "\n" for m in said))
            rest.with_suffix(".feed").write_bytes(song.with_suffix(".feed").read_bytes())
            (sung, cls.sung_log), (idle, cls.idle_log) = play(song), play(rest)
        cls.pages, cls.sung, cls.idle = sung["PAGE"], sung["FRAME"], idle["FRAME"]

    def test_nothing_on_any_page_runs_out_of_its_window_or_its_cell(self):
        self.assertGreater(len(self.pages), 60, self.sung_log)
        for page in self.pages:
            for text, start, y, stop in page["texts"]:
                with self.subTest(page["name"], wide=page["wide"], text=text):
                    self.assertGreaterEqual(start, 0)
                    self.assertLessEqual(stop, page["wide"])
                    self.assertLess(y, page["tall"] + 1)
                    # The smallest box that it starts in is its cell, its button or its bar.
                    around = [box for box in page["boxes"] if box[0] <= start <= box[0] + box[2] and box[1] <= y - 4 <= box[1] + box[3] and box[3] > 8]
                    if around:
                        x, _, wide, _ = min(around, key=lambda box: box[2] * box[3])
                        self.assertLessEqual(stop, x + wide + .5)

    def test_every_section_and_every_posting_has_a_link_to_it(self):
        for wide in {page["wide"] for page in self.pages}:
            here = {page["name"]: page for page in self.pages if page["wide"] == wide}
            sections = [name.removeprefix("list ") for name in here if name.startswith("list ")]
            self.assertLessEqual(set(sections), set(here["front"]["links"]))
            posts = 0
            for name in sections:
                links = [link for link in here[f"list {name}"]["links"] if link.isdigit()]
                self.assertEqual(links, [str(n) for n in range(len(links))], name)
                posts += len(links)
            self.assertEqual(posts, sum(name.startswith("post ") for name in here))

    def test_whatever_stands_in_brackets_is_a_neighborhood_of_san_francisco(self):
        places = [place for page in self.pages for text, *_ in page["texts"] if text != SONG for place in re.findall(r"\((.*?)\)", text)]
        self.assertGreater(len(places), 100)
        places += [text.removeprefix("Location: ") for page in self.pages for text, *_ in page["texts"] if text.startswith("Location: ")]
        sung = {offer[3] for frame in self.sung for window in frame["windows"] for offer in window["offers"]}
        self.assertGreater(len(sung), 9)
        for place in {*places, *sung}:
            self.assertLessEqual(set(place.split(" / ")), SAN_FRANCISCO, place)

    def test_a_price_goes_up_with_every_word_that_lands_and_never_down(self):
        self.assertGreater(len(self.sung), .9 * FPS * SECONDS, self.sung_log)
        seen = [{} for _ in range(4)]
        for frame in self.sung:
            for window, known in zip(frame["windows"], seen):
                for line, price, shown, _ in window["offers"]:
                    known.setdefault(line, []).append((price, shown))
        for known in seen:
            self.assertGreater(len(known), LAST - FIRST - 3)
            for line, prices in known.items():
                asked = [price for price, _ in prices]
                self.assertEqual(asked, sorted(asked), line)
                self.assertEqual(asked[0], 5)
                self.assertGreater(asked[-1], 1000, line)
                self.assertGreater(len(set(asked)), WORDS / 2, line)
                for price, shown in prices:   # What is shown rolls up to it from below.
                    self.assertLessEqual(shown, price + .01)
                    self.assertLessEqual(price, 9_900_000)
        last = self.sung[-1]["windows"]
        self.assertTrue(all(window["best"] >= LAST - FIRST - 1 and window["mails"] > window["best"] for window in last), last)

    def test_a_window_shows_the_titles_as_long_as_somebody_sings(self):
        for frame in self.sung:
            if frame["bar"] > FIRST:
                self.assertEqual([window["front"] for window in frame["windows"]], [1] * 4, frame["bar"])

    def test_in_a_rest_a_reader_gets_to_every_kind_of_page_and_to_other_sections(self):
        self.assertGreater(len(self.idle), .9 * FPS * SECONDS, self.idle_log)
        for lane in range(4):
            windows = [frame["windows"][lane] for frame in self.idle]
            self.assertEqual({window["front"] for window in windows[5:]}, {0})
            self.assertEqual({window["kind"] for window in windows}, {FRONT, LIST, POST})
            self.assertGreater(len({window["section"] for window in windows}), 3)
        # The four do not turn their pages together.
        turns = [[n for n in range(1, len(self.idle)) if self.idle[n]["windows"][lane]["kind"] != self.idle[n - 1]["windows"][lane]["kind"]] for lane in range(4)]
        self.assertNotEqual(turns[0], turns[1])


if __name__ == "__main__":
    unittest.main()
