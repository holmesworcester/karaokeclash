"""One whale swims over the wall of pins. It is there in one piece, whatever windows are under it, the words stay in
front of it, and every window still wears its mic's color. And lines have their dark ground from the first frame."""
import json
import struct
import subprocess
import unittest

import numpy as np

import readable
import stage_film
import stage_show
from test_stage import LEAD, fixture
import test_stage_picture as pictures

WIDE, HIGH, FPS = pictures.WIDE, pictures.HIGH, stage_film.FPS
LONG, AREA = .68, .099   # The whale's length in screens, and how much of the screen it fills.
EVERY = 15               # A long film is looked at four times a second.
QUIET = np.zeros(16*fixture.RATE, "f4")


def light(pixels):
    return pixels @ np.array([.3, .59, .11])


def body(picture, start):
    """All that hangs together with the skin at one place: grey, and neither white like paper nor black."""
    high, low = picture.max(axis=2).astype(int), picture.min(axis=2).astype(int)
    skin, found = (high - low < 48) & (high < 215) & (high > 25), np.zeros((HIGH, WIDE), bool)
    found[start[1]-3:start[1]+4, start[0]-3:start[0]+4] = True
    found &= skin
    while True:
        more = found.copy()
        for axis in (0, 1):
            for way in (1, -1):
                more |= np.roll(found, way, axis)
        more &= skin
        if (more == found).all():
            return found
        found = more


def ground(picture, line):
    """How bright it is where a line stands: the middle shade of its place, letters and all."""
    left, right = line["words"][0][1], max(w[1] + w[3] for w in line["words"])
    top = line["words"][0][2]
    return float(np.median(light(picture[int(top):int(top+line["tall"])+1, int(left):int(right)+1])))


@unittest.skipUnless(stage_show.godot(), "scripts/install-godot has not run")
class Pins(pictures.Films):
    locals().update({name: None for name in dir(pictures.Films) if name.startswith("test_")})   # Those ran already.

    def perform(self, stem):
        film = self.film(stem, "pinterest")
        return film, readable.notes(self.root / f"{stem.name}-pinterest.log")

    def held(self, stem, seconds):
        """The first moment of a performance, for as long as we like. Only the whale moves."""
        block = bytearray(stem.with_suffix(".feed").read_bytes()[:stage_film.FRAME])
        struct.pack_into("<I", block, 12, 0)   # It doesn't play.
        still = self.root / f"{stem.name}-held"
        still.with_suffix(".feed").write_bytes(bytes(block) * (seconds * FPS))
        still.with_suffix(".jsonl").write_text(stem.with_suffix(".jsonl").read_text())
        out, log = still.with_suffix(".avi"), still.with_suffix(".log")
        stage_film.draw(still, out, (WIDE, HIGH), "pinterest", seconds, log)
        raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(out), "-vf", f"select=not(mod(n\\,{EVERY}))", "-fps_mode", "passthrough",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        return np.frombuffer(raw, "u1").reshape(-1, HIGH, WIDE, 3), [note.get("whale") for note in readable.notes(log)]

    def test_one_whole_whale_crosses_every_window_and_leaves_them_their_colors(self):
        def rest(m):
            return (dict(m, lines=[]) if m["t"] == "page" else dict(m, show=[0, 1, 2, 3]) if m["t"] == "panes"
                    else dict(m, title="") if m["t"] == "song" else m)
        self.open(fixture.DRY)
        film, whales = self.held(self.record("rest", QUIET, rest)[0], 27)
        trips = []
        for n, whale in enumerate(whales):
            if whale and whale["here"]:
                if not trips or trips[-1][-1][0] != n - 1:
                    trips.append([])
                trips[-1].append((n, whale))
        self.assertEqual(len(trips), 2)
        (first, second), whole = trips, 0
        self.assertTrue(10 <= len(second) / FPS <= 14, len(second) / FPS)
        self.assertTrue(2 <= (second[0][0] - first[-1][0]) / FPS <= 5, "The pause")
        self.assertEqual([trip[0][1]["to"] for trip in trips], [1, -1])
        self.assertLess(max(w["at"][1] for _, w in first), .4)
        self.assertGreater(min(w["at"][1] for _, w in second), .6)
        colors = [tuple(int(color[k:k+2], 16) for k in (0, 2, 4)) for color in stage_show.COLORS]
        least = [1.] * 4
        for n, whale in first + second:
            if n % EVERY:
                continue
            picture, (x, y) = film[n // EVERY], whale["at"]
            for lane in range(4):
                top, left = lane // 2 * HIGH // 2, lane % 2 * WIDE // 2
                pane = picture[top:top+HIGH//2, left:left+WIDE//2].reshape(-1, 3)
                share = [float(np.mean(pictures.hue_apart(pane, color) < 20)) for color in colors]
                self.assertEqual(int(np.argmax(share)), lane, f"{n / FPS:.1f} s: {share}")
                least[lane] = min(least[lane], share[lane])
            if LONG / 2 < x < 1 - LONG / 2:   # All of it is on the screen.
                found = body(picture, (round(x * WIDE), round((y + .02) * HIGH)))
                across = np.flatnonzero(found.any(axis=0))
                with self.subTest(second=n / FPS):
                    self.assertGreater(np.ptp(across) / WIDE, .9 * LONG, "It is cut off somewhere")
                    self.assertGreater(found.mean(), .85 * AREA, "It has holes")
                    self.assertLess(found.mean(), 1.4 * AREA, "It is not alone")
                whole += 1
                self.keep(f"pinterest-whale-{whale['to']:.0f}", picture)
        self.assertGreater(whole, 10)
        self.assertGreater(min(least), .3, f"Too little of a window wears its color: {least}")

    def test_the_words_stay_in_front_of_the_whale_and_clear(self):
        self.open(fixture.DRY)
        self.record("first", QUIET, self.crowded([LEAD]))   # Every mic gets the leader's page from here on.
        crowd = self.crowded([0, 1, 2, 3])
        stem, _ = self.record("sea", QUIET, lambda m: dict(m, calls=[]) if m["t"] == "crowd" else crowd(m))
        film, notes = self.perform(stem)
        alone, under = {}, {}
        for n, note in enumerate(notes):
            whale = note.get("whale")
            if not whale or note["rate"] <= 0 or n >= len(film):
                continue
            self.assertLess(whale["layer"], whale["words"])
            for line in note["lines"]:
                if line["alpha"] < .8:
                    continue
                for start, left, top, wide, _ in line["words"]:
                    if start < note["bar"] + .1:
                        continue
                    place = film[n][int(top):int(top+line["tall"])+1, int(left):int(left+wide)+1]
                    white = float((place.min(axis=2) > 190).mean()) / line["alpha"]
                    off = abs((left + wide / 2) / WIDE - whale["at"][0]), abs((top + line["tall"] / 2) / HIGH - whale["at"][1])
                    if not whale["here"] or off[0] > LONG / 2 + .1 or off[1] > .3:
                        alone.setdefault((line["lane"], start), []).append(white)
                    elif off[0] < .15 and off[1] < .11:
                        under.setdefault((line["lane"], start), []).append(white)
                        self.assertLess(ground(film[n], line), 125, f"{n / FPS:.1f} s: a bright ground")
        both = sorted(set(alone) & set(under))
        self.assertGreater(len(both), 3)
        for key in both:
            self.assertGreater(min(under[key]), .8 * np.median(alone[key]), f"The whale covers {key}")

    def test_lines_have_their_dark_ground_from_the_first_frame_of_new_windows(self):
        self.open(fixture.DRY)
        self.record("first", QUIET, self.crowded([LEAD]))
        crowd = self.crowded([0, 1, 2, 3])   # All have lines, and at first only one of them has a window.
        stem, _ = self.record("cut", QUIET, lambda m: dict(m, calls=[]) if m["t"] == "crowd" else dict(m, show=[LEAD]) if m["t"] == "panes" else crowd(m))
        script = [json.loads(line) for line in stem.with_suffix(".jsonl").read_text().splitlines()]
        script.append(dict(t="panes", show=[0, 1, 2, 3], frame=2 * FPS))   # They open on the next bar line.
        stem.with_suffix(".jsonl").write_text("".join(json.dumps(m) + "\n" for m in sorted(script, key=lambda m: m["frame"])))
        film, notes = self.perform(stem)
        cut = next(n for n, note in enumerate(notes) if len({line["lane"] for line in note["lines"]}) == 4)
        self.keep("pinterest-cut", film[cut], film[cut+20])
        self.assertGreaterEqual(cut, 2 * FPS)
        seen = 0
        for n in range(cut, cut + 40):
            for line in notes[n]["lines"]:
                if line["alpha"] > .6:
                    self.assertLess(ground(film[n], line), 110, f"{n - cut} frames after the cut, on mic {line['lane']}")
                    seen += 1
        self.assertGreater(seen, 100)


if __name__ == "__main__":
    unittest.main()
