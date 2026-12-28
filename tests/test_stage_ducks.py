"""The ducks have to travel. Godot draws them in all four places while everybody sings one line, the theme tells the
test's notebook where its large birds are, and they must cover a third of their window in a second. At rest they sleep."""
import json
import unittest

import numpy as np

import stage_show
from test_stage import LEAD, fixture
import test_stage_picture as pictures

REST, SING = 0, 3
FAR, NEAR = 1 / 3, .05   # Window widths: covered in a second, and what still counts as the same spot.
YOUNG = 4                # The last four are the little ones.


@unittest.skipUnless(stage_show.godot(), "scripts/install-godot has not run")
class Ducks(pictures.Films):
    locals().update({name: None for name in dir(pictures.Films) if name.startswith("test_")})   # Those ran already.
    lines = []

    def quietly(self, name, sings):
        """Nobody sings into a mic. Four windows have the leader's line to show, or nothing at all."""
        def change(m):
            if m["t"] == "page":
                self.lines = self.lines or m["lane"] == LEAD and m["lines"] or []
                return dict(m, lines=self.lines if sings else [])
            return dict(m, show=[0, 1, 2, 3]) if m["t"] == "panes" else m
        return self.record(name, np.zeros(16*fixture.RATE, "f4"), change)[0]

    def perform(self, name, sings):
        """Film them and give back, for each window, the frames in which the song plays."""
        stem = self.quietly(name, sings)
        self.pictures = self.film(stem, "ducks")
        frames = [json.loads(line) for line in open(self.root / f"{name}-ducks.log")]
        frames = [f for f in frames if f["rate"] > 0 and "birds" in f]
        self.assertGreater(len(frames), 60)
        return {window: [(f["bar"], f["bar"] / f["rate"], f["birds"][window]) for f in frames] for window in "0123"}

    def test_the_large_birds_and_the_flock_cross_a_window_that_sings(self):
        self.open(fixture.DRY)
        self.quietly("first", True)   # From here on every mic has the leader's page.
        for window, frames in self.perform("line", True).items():
            with self.subTest(window=window):
                line = [f for f in frames if f[2]["state"] == SING]
                bars, times = np.array([f[0] for f in line]), np.array([f[1] for f in line])
                self.assertGreater(times[-1] - times[0], 1)
                at = np.array([f[2]["at"][:-YOUNG] for f in line])
                step, seen = np.abs(np.diff(at, axis=0)), np.abs(at[1:]) < .5
                step = np.where(step < .5, step, 0)   # Who has left comes in again on the other side.
                self.assertTrue(seen.any(axis=1).all(), "At times there is no large bird in the window")
                self.assertGreater((step * seen).sum() / (np.diff(times)[:, None] * seen).sum(), FAR)
                for n, bird in enumerate(at.T):
                    for start, bar in enumerate(bars):
                        beats = bird[start:np.searchsorted(bars, bar + .5) + 1]
                        if bar + .5 <= bars[-1]:
                            self.assertGreater(np.ptp(beats), NEAR, f"Large bird {n} stays where it is in bar {bar:.1f}")
                self.assertGreater(np.mean([f[2]["flock"] for f in line]), FAR)

    def test_a_silent_window_sleeps(self):
        self.open(fixture.DRY)
        for window, frames in self.perform("silent", False).items():
            with self.subTest(window=window):
                self.assertEqual({f[2]["state"] for f in frames}, {REST})
                at = np.array([f[2]["at"] for f in frames[len(frames)//2:]])
                self.assertLess(np.ptp(at, axis=0).max(), .01)
                self.assertLess(frames[-1][2]["flock"], .02)
        # In the pond, the window at the lower left, only feet reach down here. They hang still.
        under = self.pictures[90:, round(.88*pictures.HIGH):round(.96*pictures.HIGH), :pictures.WIDE//2].astype("i2")
        self.assertLess((np.abs(under[6:] - under[:-6]).max(axis=3) > 12).mean(), .004, "Sleeping ducks paddle")
