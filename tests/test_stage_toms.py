"""Single toms: every swipe goes right, on the beat or on a sung "no". The theme tells the test's notebook
which tom is in each window and where the cards on their way out are."""
import json
import subprocess
import unittest

import numpy as np

import stage_film
import stage_show
from test_stage import LEAD, fixture
import test_stage_picture as pictures

SLACK = 2 / stage_film.FPS     # Seconds.


@unittest.skipUnless(stage_show.godot(), "scripts/install-godot has not run")
class Toms(pictures.Films):
    locals().update({name: None for name in dir(pictures.Films) if name.startswith("test_")})   # Those ran already.

    def perform(self, name, change, seconds=pictures.SECONDS):
        """Film it. Gives the pictures and, for each frame in which the song plays, the bar, the tempo and the windows."""
        stem, _ = self.record(name, np.zeros(16*fixture.RATE, "f4"), change, seconds)
        film = self.film(stem, "toms", seconds=seconds)
        notes = [json.loads(line) for line in open(self.root / f"{name}-toms.log")]
        return film, [dict(f, n=n) for n, f in enumerate(notes) if f["rate"] > 0 and "toms" in f]

    def swipes(self, notes, window):
        """(The bar in which it starts, its number, where the card is in each frame, stamped, a big stamp.)"""
        found = {}
        for f in notes:
            for number, x, stamped, big in f["toms"][str(window)]["out"]:
                found.setdefault(number, [f["toms"][str(window)]["bar"], number, [], stamped, big])[2].append(x)
        return list(found.values())

    def told(self, no, extra):
        """The leader's page, in which the third word of each line may be a "no"."""
        self.noes = set()

        def change(m):
            if m["t"] == "theme":
                return dict(m, extra=extra)
            if m["t"] == "page" and no:
                for _, words, *_ in m["lines"]:
                    for k, word in enumerate(words):
                        if k == 2:
                            word[0] = "No,"
                            self.noes.add(word[1])
            return m
        return change

    def test_every_swipe_goes_right_on_the_beat_and_gets_a_no(self):
        self.open(fixture.DRY)
        _, notes = self.perform("beats", self.told(False, True))
        swipes = self.swipes(notes, LEAD)
        self.assertGreaterEqual(len(swipes), 2)
        for bar, number, way, stamped, big in swipes:
            with self.subTest(swipe=number):
                late = (bar * 4 - round(bar * 4)) / 4 / notes[0]["rate"]
                self.assertTrue(-.001 <= late <= SLACK, f"{late:.3f} s after the beat")
                self.assertTrue(stamped)
                self.assertFalse(big)
                self.assertGreater(min(np.diff(way), default=0), -.001, "It went back to the left")
        self.assertGreater(max(max(way) for _, _, way, *_ in swipes), .8, "No card left the window")

    def test_a_sung_no_is_stamped_on_its_word_whatever_the_switch_says(self):
        self.open(fixture.DRY)
        for name, extra in (("all", True), ("sung", False)):
            film, notes = self.perform(name, self.told(True, extra))
            swipes, bars = self.swipes(notes, LEAD), [f["bar"] for f in notes]
            due = []    # A new page of the same line may have moved its words by a hair.
            for at in sorted(at for at in self.noes if bars[0] < at < bars[-1] - .1):
                if due and at - due[-1][-1] < .05:
                    due[-1].append(at)
                else:
                    due.append([at])
            self.assertTrue(due)
            for when in due:
                with self.subTest(switch=extra, no=when):
                    bar, _, _, stamped, big = min(swipes, key=lambda it: abs(it[0] - when[0]))
                    self.assertTrue(-.001 <= (bar - when[0]) / notes[0]["rate"] <= (when[-1] - when[0]) / notes[0]["rate"] + SLACK, (bar, when))
                    self.assertTrue(stamped and big)
            for bar, _, _, stamped, _ in swipes:
                if min(abs(bar - at) for at in self.noes) > .05:
                    self.assertEqual(stamped, extra)
            # The stamp is red, and it is in the picture.
            n = next(f["n"] for f in notes if f["bar"] >= due[0][0]) + 6
            r, g, b = film[n].astype("i2").transpose(2, 0, 1)
            red = ((r > 170) & (g < 90) & (b < 100)).mean()
            self.keep(f"toms-no-{name}", film[n])
            self.assertGreater(red, .02)

    def test_idle_mics_look_through_one_toms_photos_and_leave_all_the_others_to_the_singer(self):
        self.open(fixture.DRY)

        def idle(m):
            if m["t"] == "page":
                return dict(m, lines=m["lines"] if m["lane"] == LEAD else [])
            return dict(m, show=[0, 1, 2, 3]) if m["t"] == "panes" else dict(m, title="") if m["t"] == "song" else m
        _, notes = self.perform("idle", idle, 8)
        for window in "0123":
            if int(window) == LEAD:
                continue
            with self.subTest(window=window):
                mine = [f["toms"][window] for f in notes]
                self.assertEqual(len({it["tom"] for it in mine}), 1, "He left without being swiped")
                self.assertGreater(len({it["photo"] for it in mine}), 1, "It is the same photo all the time")
                self.assertEqual({it["swipes"] for it in mine}, {0})
        for f in notes:
            seen = [f["toms"][w]["tom"] for w in "0123"]
            self.assertEqual(len(set(seen)), 4, (f["bar"], seen))
        mine = [f["toms"][str(LEAD)] for f in notes]
        dealt = [a["tom"] for a, b in zip(mine, mine[1:]) if b["swipes"] != a["swipes"]] + [mine[-1]["tom"]]
        self.assertGreaterEqual(len(dealt), 4)
        self.assertGreaterEqual(len(set(dealt[:5])), 4, f"The singer gets the same toms again and again: {dealt}")

    def test_a_singer_gets_a_fish_on_every_fourth_card_and_each_time_it_is_another_cat(self):
        self.open(fixture.DRY)
        names = [it["name"] for it in json.loads((stage_show.PROJECT / "themes/toms/art/photos.json").read_text())["photos"]]
        _, notes = self.perform("menu", self.told(False, True), 12)
        mine = [f["toms"][str(LEAD)] for f in notes]
        dealt = [mine[0]] + [b for a, b in zip(mine, mine[1:]) if b["swipes"] != a["swipes"]]
        self.assertGreaterEqual(len(dealt), 8)
        fish = [k for k, it in enumerate(dealt) if names[it["photo"]].startswith("fish")]
        self.assertGreaterEqual(len(fish), 2)
        self.assertEqual(set(np.diff(fish)), {4}, [names[it["photo"]] for it in dealt])
        self.assertEqual(len({dealt[k]["tom"] for k in fish}), len(fish))
        self.assertTrue(any(names[it["photo"]].startswith("tuna") for it in dealt))


@unittest.skipUnless(stage_show.godot(), "scripts/install-godot has not run")
class Parts(unittest.TestCase):
    def test_the_swipes_the_photos_and_the_springs(self):
        done = subprocess.run([str(stage_show.godot()), "--headless", "--path", str(stage_show.PROJECT), "-s", "tests/toms.gd"],
                              capture_output=True, text=True, timeout=60)
        self.assertIn("Toms passed", done.stdout, done.stdout + done.stderr)
        self.assertNotIn("SCRIPT ERROR", done.stdout + done.stderr)   # A failed assert ends only its own function.


if __name__ == "__main__":
    unittest.main()
