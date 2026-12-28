"""What lies on the paper and what draws on it: a pencil, a brush, tape, a coffee ring, ticks, and a few words that
belong to no sheet."""
import math

import numpy as np
from scipy import ndimage
from shapely import affinity
from shapely.geometry import Polygon, box

from alphabet import SPACE, WIDE, big, measure, write
from figures import Case
from hand import oval


STAMPS = "HEARD", "NOTED", "AGAIN", "ON FILE", "HM."


def props(case):
    def new(name, w, h):
        return case.piece(name, "prop", 0, 0, w, h)
    # The pencil and the brush point at (20, 40). What is painted in the mic's color, and what is not, are two pieces.
    it = new("pencil", 470, 80)
    it.flat(Polygon([(96, 14), (452, 14), (460, 40), (452, 66), (96, 66), (104, 53), (92, 40), (104, 27)]), 26, 0, 1.)
    for y in (14, 31, 50, 66):
        it.line([(98, y), (452, y + it.hand.near(1))], 3.2 if y in (14, 66) else 2, .95 if y in (14, 66) else .6, .8)
    it.curve([(98, 14), (105, 27), (93, 40), (105, 53), (98, 66)], 2.6, .9)
    it.line([(452, 13), (460, 40), (452, 67)], 3.2, .95, .5)
    for x in (430, 418):
        it.line([(x, 15), (x + 4, 40), (x, 65)], 2.2, .8, .4)
    it = new("pencil wood", 470, 80)
    it.flat(Polygon([(98, 14), (108, 27), (96, 40), (108, 53), (98, 66), (24, 42), (24, 38)]), 60, 0, 0.)
    it.line([(98, 14), (22, 39)], 3.2, .95, .6)
    it.line([(98, 66), (22, 41)], 3.2, .95, .6)
    for y in (37, 39, 41, 43):
        it.line([(21, 40), (45, y - 40 + y)], 3.4, 1, .2)
    it = new("brush", 520, 90)
    it.flat(Polygon([(20, 42), (60, 18), (112, 20), (112, 66), (60, 66), (24, 50)]), 26, .1, 3.)
    it.curve([(20, 44), (58, 18), (112, 19)], 3, .95)
    it.curve([(20, 44), (58, 66), (112, 66)], 3, .95)
    for y in (32, 42, 52):
        it.line([(48, 43 + (y - 42) * .5), (110, y)], 1.8, .6, .8)
    it = new("brush wood", 520, 90)
    it.flat(Polygon([(112, 17), (176, 22), (300, 26), (500, 36), (508, 43), (500, 50), (300, 58), (176, 62), (112, 68)]), 90, 0, 0.)
    it.poly([(112, 17), (176, 22), (176, 62), (112, 68)], 3, .95, 4)
    for x in (128, 160):
        it.line([(x, 19), (x + 2, 66)], 2.4, .85, .3)
    it.curve([(176, 22), (300, 26), (500, 36), (508, 43), (500, 50), (300, 58), (176, 62)], 3, .95)
    it = new("tape", 170, 60)
    rough = lambda x: [(x + it.hand.near(2.4), y) for y in np.linspace(8, 52, 9)]  # noqa: E731
    it.flat(Polygon([*rough(12), *rough(158)[::-1]]), 80, 0, 0.)
    for k in range(3):
        name = f"tick {k}"
        it = new(name, 130, 120)
        it.sweep(np.array([(16, 62 + 4 * k), (44, 98 - 3 * k), (70, 60), (118, 14 + 5 * k)]), 17)
    it = new("stroke", 1360, 100)   # The voice. It is pulled out to the width of a line.
    it.sweep(np.array([(20, 50), (420, 47), (900, 53), (1340, 50)]), 62, .34)
    # A rubber stamp for every line that has been heard. Its ink is uneven.
    for name in STAMPS:
        size = 40
        wide = int(sum((WIDE[c] + SPACE) if c != " " else .38 for c in name) * size + 70)
        it = new(name, wide, 100)
        x = 36
        for c in name:
            if c != " ":
                it.paint = np.maximum(it.paint, it._area(affinity.affine_transform(big(c, it.hand, .6)[0], [size, 0, 0, size, x, 30]), .6))
            x += (WIDE[c] + SPACE) * size if c != " " else .38 * size
        for off, thick in ((8, 5), (17, 2)):
            frame = box(off, off, wide - off, 100 - off).buffer(-3, join_style="mitre").buffer(3)
            it.paint = np.maximum(it.paint, it._area(frame.difference(frame.buffer(-thick)), .8))
        grain = ndimage.gaussian_filter(it.hand.dice.normal(0, 1, it.paint.shape), 3) * 10 + ndimage.gaussian_filter(it.hand.dice.normal(0, 1, it.paint.shape), 26) * 60
        it.paint *= np.clip(.74 + .22 * grain, .12, 1).astype("f4")
        it.when_paint[:] = .01
    # Where a cup stood, twice.
    it = new("cup", 260, 250)
    h, w = it.paint.shape
    y, x = np.mgrid[0:h, 0:w] / it.z
    for (cx, cy), r, much in (((122, 126), 96, 1.), ((136, 118), 95, .35)):
        a, far = np.arctan2(y - cy, x - cx), np.hypot(x - cx, y - cy)
        wave = ndimage.gaussian_filter1d(it.hand.dice.normal(0, 1, 720), 14, mode="wrap")
        wave = wave / wave.std()
        k = ((a + math.pi) / (2 * math.pi) * 719).astype(int)
        line = np.exp(-((far - r) / (3.2 + .8 * wave[k])) ** 2) * np.clip(.62 + .34 * wave[(k + 200) % 720], .05, 1)
        inside = .13 * (far < r) * np.clip((far - r + 40) / 40, 0, 1)
        it.paint = np.maximum(it.paint, (much * (line + inside)).astype("f4"))
    it.when_paint[:] = .01
    # A thumb went over the pencil before it was dry. Pencil does not dry.
    it = new("smudge", 420, 190)
    h, w = it.pen.shape
    noise = ndimage.gaussian_filter(it.hand.dice.normal(0, 1, (h, w)), (5, 60))
    y, x = np.mgrid[-1:1:h * 1j, -1:1:w * 1j]
    it.pen = (np.clip(1 - np.hypot(x, y * 1.05), 0, 1) ** .8 * np.clip(.24 + .10 * noise / noise.std(), 0, .5)).astype("f4")
    it.when_pen[:] = .01
    for k in range(4):
        text = f"SEE SHEET {k + 1}"
        it = new(f"see {k}", int(measure(text, 27) + 110), 70)
        write(it, text, 14, 22, 27, 3.3, .95)
        x = measure(text, 27) + 26
        it.arrow([(x, 40), (x + 62, 34)], 3.4, .95, 18, curved=False)
    for k in range(4):
        text = str(k + 1)
        it = new(f"step {k + 1}", 80, 90)
        write(it, text, 40 - measure(text, 46) / 2, 22, 46, 8., 1.)
    text = "THE SONG IN QUESTION:"
    it = new("question", int(measure(text, 40) + 70), 80)
    write(it, text, 16, 20, 40, 4.4, .95)
    text = "ACCORDING TO"
    it = new("according", int(measure(text, 30) + 60), 60)
    write(it, text, 14, 16, 30, 3.4, .9)


def all_props():
    case = Case(9)
    props(case)
    return case
