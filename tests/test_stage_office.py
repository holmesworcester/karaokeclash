"""The helper of the office theme talks in the window where he lives, the word processor. Every line has to fit to the left of
him and below his head, and a balloon keeps off everybody's words and dots, waits for the crowd, closes before its singer is
counted in and stays long enough to be read. Godot draws real performances, and the theme tells the test's notebook where
its balloons are."""
from concurrent.futures import ThreadPoolExecutor
import json
import subprocess
import unittest

import numpy as np

import readable
import stage_film
import stage_show
from test_stage import fixture
import test_stage_picture as pictures
from test_stage_picture import HIGH, WIDE

TIPS = json.loads((stage_show.PROJECT / "themes/office/tips.json").read_text(encoding="utf-8"))
BRIEF, LONG = 4, 6        # Seconds that a balloon stays.
SMALL = 16 / 540          # The least size of its type, of the screen's. The menus have 11.


def lines(*starts, ahead=2., long=.85):
    """One line at each of these bars, up from `ahead` bars before it."""
    return [[0, [[word, at + n*long/4, at + (n+.9)*long/4, round(at*100) + n, []] for n, word in enumerate(("Sing", "every", "word", "now"))],
             k % 3, at - ahead, at + long + .1] for k, at in enumerate(starts)]


def apart(a, b, slack=0.):
    return a[2] <= b[0] + slack or b[2] <= a[0] + slack or a[3] <= b[1] + slack or b[3] <= a[1] + slack


@unittest.skipUnless(stage_show.godot(), "scripts/install-godot has not run")
class Office(pictures.Films):
    locals().update({name: None for name in dir(pictures.Films) if name.startswith("test_")})   # Those ran already.

    def perform(self, name, show, words, calls=(), seconds=15.5, again=False):
        """The desk plays, `words` are the lines of each mic, and nobody sings into one. What the notebook says of each frame."""
        def change(m):
            return (dict(m, lines=words.get(m["lane"], []), rows=3) if m["t"] == "page" else dict(m, show=show) if m["t"] == "panes"
                    else dict(m, calls=[[list(call)] for call in calls]) if m["t"] == "crowd" else m)
        stem = self.root / name
        desk = self.rehearse_for(stem, change)
        self.sing(np.zeros(16*fixture.RATE, "f4"), seconds=seconds)
        desk.stage_show.sink = None
        self.tap.close()

        def film(take):
            out = self.root / f"{name}{take}.avi"
            stage_film.draw(stem, out, (WIDE, HIGH), "office", seconds, out.with_suffix(".log"))
            return out, readable.notes(out.with_suffix(".log"))
        with ThreadPoolExecutor(2) as pool:
            takes = list(pool.map(film, range(1 + again)))
        said = [[text for n, text in enumerate(all_) if n == 0 or text != all_[n-1]]
                for all_ in ([f["tip"]["text"] for f in notes if "tip" in f] for _, notes in takes)]
        self.assertEqual(said[0], said[-1], "The same song, but other lines")
        self.film_, self.said = takes[0][0], said[0]
        return takes[0][1]

    def balloons(self, notes):
        """Each balloon as its frames, after a look at what no balloon may do."""
        found = []
        for n, frame in enumerate(notes):
            tip = frame.get("tip")
            if not tip:
                continue
            if "tip" not in notes[n-1]:
                found.append([])
            found[-1].append(frame)
            where = f"bar {frame['bar']:.2f}, {tip['text']}"
            self.assertEqual(frame["shout"], {}, f"He talks while the crowd shouts: {where}")
            for line in frame["lines"]:
                size = line["px"]
                boxes = [[left, top, left + wide, top + line["tall"]] for _, left, top, wide, _ in line["words"]]
                boxes += [[at - .2*size, line["words"][0][2], at + .2*size, line["words"][0][2] + line["tall"]] for _, at, _ in line["dots"]]
                self.assertTrue(all(apart(box, tip["box"]) for box in boxes), f"A balloon lies on words: {where}")
        for one in found:
            stays = len(one) / stage_film.FPS
            if one[-1] is not notes[-1]:
                self.assertTrue(BRIEF - .1 <= stays <= LONG + .1, f"{one[0]['tip']['text']} stayed {stays:.1f} s, until bar {one[-1]['bar']:.2f}")
        for one, other in zip(found, found[1:]):
            self.assertGreater(notes.index(other[0]) - notes.index(one[-1]), 2 * stage_film.FPS, "He never stops talking")
        return found

    def test_every_line_fits_to_the_left_of_him_and_below_his_head(self):
        self.open(fixture.DRY)
        for show in ([0], [0, 3], [0, 1, 2, 3]):
            notes = self.perform(f"fits{len(show)}", show, {}, seconds=1)
            plans = [tip for frame in notes if sorted(frame.get("cast", ())) == show for tip in frame["tips"]]
            self.assertEqual({(tip["text"], tip["up"]) for tip in plans}, {(end, up) for end in TIPS["ends"] for up in (False, True)})
            for tip in plans:
                with self.subTest(tip["text"], windows=len(show), sings=tip["up"]):
                    if len(show) == 2 and tip["up"]:   # The lyrics fill that window down to its edge.
                        self.assertNotIn("box", tip)
                        continue
                    self.assertIn("box", tip, "It doesn't fit")
                    box, (left, top, right, low), (x, y) = tip["box"], tip["pane"], tip["mouth"]
                    self.assertTrue(left <= box[0] and top <= box[1] and box[2] <= right and box[3] <= low, "It leaves the window's place")
                    self.assertLess(box[2], x, "It is not to the left of him")
                    self.assertGreater((box[1] + box[3]) / 2, y, "It is not below his head")
                    self.assertEqual(tip["said"], f"{TIPS['begins']} {tip['text']}.")
                    self.assertGreaterEqual(tip["px"], SMALL * HIGH, "Nobody can read that from the couch")

    def test_he_talks_in_a_rest_and_is_quiet_before_the_words_come_up(self):
        """The first mic comes in at bar 7 with its words up from 5.5. The last one sings all the time."""
        self.open(fixture.DRY)
        notes = self.perform("rest", [0, 1, 2, 3], {3: lines(*np.arange(.05, 8)), 0: lines(7., ahead=1.5)}, again=True)
        found = self.balloons(notes)
        self.assertTrue(found)
        self.assertEqual(len(set(self.said)), len(self.said), "He repeats himself")
        self.assertFalse(any(5.1 < f["bar"] < 5.9 for one in found for f in one))
        # It is really there: pale yellow, with black letters.
        frame = found[0][len(found[0]) // 2]
        x0, y0, x1, y1 = (round(v) for v in frame["tip"]["box"])
        picture = pictures.frames(self.film_)[notes.index(frame)]
        self.keep("office-tip", picture)
        paper = np.median(picture[y0+4:y1-4, x0+4:x1-4].reshape(-1, 3), axis=0)
        self.assertGreater(paper[:2].min(), 235)
        self.assertTrue(180 < paper[2] < 225, paper)
        self.assertGreater((picture[y0+8:y1-8, x0+8:x1-8].mean(axis=2) < 90).mean(), .03, "There are no letters in it")

    def test_he_talks_under_the_lyrics_and_not_into_the_count(self):
        """His singer has lines until bar 5 and is counted in again for 6.5."""
        self.open(fixture.DRY)
        words = {0: lines(*np.arange(.05, 5)) + lines(6.5), **{mic: lines(*np.arange(.05, 8)) for mic in (1, 2, 3)}}
        for show in ([0], [0, 1, 2, 3]):
            found = self.balloons(self.perform(f"sings{len(show)}", show, words))
            self.assertTrue(found)
            self.assertTrue(any(f["lines"] for f in found[0]))
            self.assertFalse(any(4.95 < f["bar"] < 6.5 for one in found for f in one), "He talks into the count")

    def test_without_his_window_there_is_nobody_to_talk(self):
        self.open(fixture.DRY)
        notes = self.perform("without", [1, 2, 3], {3: lines(*np.arange(.05, 8))}, seconds=7)
        self.assertEqual([f["bar"] for f in notes if "tip" in f], [])

    def test_he_waits_until_the_crowd_is_quiet(self):
        self.open(fixture.DRY)
        found = self.balloons(self.perform("crowd", [0, 1, 2, 3], {3: lines(*np.arange(.05, 8))}, [("Hey!", .75, .95), ("Hey!", 4.5, 4.7), ("Hey!", 5, 5.2)]))
        self.assertTrue(found)
        self.assertTrue(all(.95 < f["bar"] < 4.5 or f["bar"] > 5.2 for one in found for f in one))

    def test_all_lines_come_up_before_one_comes_again(self):
        def order(song):
            done = subprocess.run([str(stage_show.godot()), "--headless", "--path", str(stage_show.PROJECT), "-s", "tests/office_tips.gd", "--", song],
                                  capture_output=True, text=True, timeout=120)
            self.assertIn("SHOWN ", done.stdout, done.stderr)
            return json.loads(done.stdout.split("SHOWN ")[1].splitlines()[0])
        shown, many = order("One song"), len(TIPS["ends"])
        self.assertGreaterEqual(len(shown), 3 * many)
        for start in range(0, len(shown) - many + 1, many):
            self.assertEqual(sorted(shown[start:start+many]), list(range(many)))
        self.assertTrue(all(a != b for a, b in zip(shown, shown[1:])))
        self.assertNotEqual(shown[:many], shown[many:2*many])
        self.assertEqual(shown, order("One song"))
        self.assertNotEqual(shown, order("Another song"))


if __name__ == "__main__":
    unittest.main()
