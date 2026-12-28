"""The bar of the Heckler News page through a whole song. Four people sing four minutes with more words than any song in
the library has, and miss none. The number beside the links grows with every hit, and "new" and "submit" stay to the end."""
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

import stage_show
from stage_film import FRAME

FPS, SECONDS, TEMPO = 10, 240, .5   # Bars in a second.
WORDS = 11                          # In each bar, which is a line.
SANG, TUNED, FINISHED = 0, 1, 3
PERFECT = 3
MAGIC, RING = 0x4754534b, 64
FIRST = 4                           # The bar in which they begin.
LAST = int(SECONDS * TEMPO)


def word(line, n):
    return line + n / (WORDS + 1), line + (n + .9) / (WORDS + 1), line * 100 + n


def page(lane):
    """Every line of the song, each one on the screen from two bars before it is sung. The first mic has the shortest
    lines, so its page is zoomed in the most, and the last one the longest."""
    lines = [[0, [["la" * (lane + 1), *word(line, n), []] for n in range(WORDS)], line % 3, line - 2, line + .98] for line in range(FIRST, LAST)]
    return {"t": "page", "lane": lane, "singers": [["", None, None]], "rows": 3, "lines": lines}


def hits():
    """What the engine says about somebody who lands every word on time and in tune: [bar, word, kind, streak]."""
    streak, said = 0, []
    for line in range(FIRST, LAST):
        for n in range(WORDS):
            start, stop, name = word(line, n)
            streak += 1
            said += [(start, name, SANG, streak), ((start + stop) / 2, name, TUNED, streak)]
        said.append((stop, name, FINISHED, streak))
    return said


def write(stem):
    """The desk's messages and the engine's blocks of memory, as in a film."""
    song = {"t": "song", "id": "long", "title": "La", "artist": "", "names": list("ABCD"), "colors": ["ff3a44", "ffb80f", "22c94f", "2f86ff"]}
    said = [song, *map(page, range(4)), {"t": "panes", "show": [0, 1, 2, 3]}]
    stem.with_suffix(".jsonl").write_text("".join(json.dumps(dict(m, frame=0)) + "\n" for m in said))
    todo = [(bar, name, lane, kind, streak) for bar, name, kind, streak in hits() for lane in range(4)]
    ring, told = bytearray(40 * RING), 0
    with stem.with_suffix(".feed").open("wb") as feed:
        for frame in range(FPS * SECONDS):
            bar = frame / FPS * TEMPO
            while told < len(todo) and todo[told][0] <= bar:
                at, name, lane, kind, streak = todo[told]
                struct.pack_into("<qdiiiffI", ring, told % RING * 40, name, at, lane, kind, PERFECT, 0, 1, streak)
                told += 1
            block = struct.pack("<4I2d2q2I4f2I", MAGIC, 1, frame, 1, bar, TEMPO, 0, 0, 0, told, 0, 0, 0, 0, 0, 0)
            block += struct.pack("<6f2I2i2f", .5, 60, 1, 60, 1, 1, 0, 0, 1, 0, 0, 0) * 4 + ring + struct.pack("<2I", frame, 0)
            assert len(block) == FRAME
            feed.write(block)


@unittest.skipUnless(stage_show.godot(), "scripts/install-godot has not run")
class Bar(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory(prefix="heckler-") as work:
            write(Path(work) / "song")
            done = subprocess.run([str(stage_show.godot()), "--headless", "--fixed-fps", str(FPS), "--path", str(stage_show.PROJECT),
                                   "-s", "tests/heckler.gd", "--", f"--film={work}/song", "--theme=hackernews"],
                                  capture_output=True, text=True, timeout=300)
        frames = [json.loads(line[5:]) for line in done.stdout.splitlines() if line.startswith("BARS ")]
        cls.sung = [f for f in frames if f["bar"] > FIRST]
        cls.said = done.stdout[-500:] + done.stderr[-2000:]

    def windows(self):
        self.assertGreater(len(self.sung), .9 * FPS * (SECONDS - FIRST / TEMPO), self.said)
        self.assertGreater(self.sung[-1]["bar"], LAST - .2)
        for frame in self.sung:
            for n, window in enumerate(frame["windows"]):
                yield frame["bar"], n, window

    def test_new_and_submit_stand_in_every_bar_from_the_first_line_to_the_last(self):
        for bar, n, window in self.windows():
            where = f"window {n} in bar {bar:.1f}: {window['words']}"
            self.assertEqual((window["wide"], window["titles"]), (960, 1), where)   # A quarter, zoomed in as while somebody sings.
            words = {text: (start, stop) for text, start, stop in window["words"]}
            self.assertLessEqual({"Heckler News", "new", "submit"}, set(words), where)
            number = words.get("you (") or words["("]
            order = [words["Heckler News"], words["new"], words["submit"], number, words[")"]]
            for (_, stop), (start, _) in zip(order, order[1:]):
                self.assertLess(stop, start, where)
            self.assertLessEqual(order[-1][1], 960, where)
            self.assertGreater(order[0][1] - order[0][0], 960 / 3, where)   # Large enough to read from the couch.

    def test_the_mark_is_two_letters_in_the_middle_of_a_square(self):
        for bar, n, window in self.windows():
            where = f"window {n} in bar {bar:.1f}"
            words = {text: (start, stop) for text, start, stop in window["words"]}
            left, top, right, foot = window["mark"]
            self.assertAlmostEqual(right - left, foot - top, delta=.01, msg=where)
            start, stop = words["HN"]
            self.assertAlmostEqual(start - left, right - stop, delta=.5, msg=where)
            self.assertGreater(stop - start, .6 * (right - left), where)
            self.assertLess(stop, right, where)
            self.assertLess(right, words["Heckler News"][0], where)

    def test_the_number_goes_up_with_every_hit_and_has_five_digits_at_most(self):
        before = {}
        for bar, n, window in self.windows():
            if bar < LAST - .1:   # There is a word in every tenth of a second or two.
                self.assertGreater(window["karma"], before.get((n, round(bar - 2 * TEMPO / FPS, 4)), 0), (n, bar))
            before[n, round(bar, 4)] = window["karma"]
        self.assertTrue(all(10_000 < window["karma"] < 100_000 for window in self.sung[-1]["windows"]))


if __name__ == "__main__":
    unittest.main()
