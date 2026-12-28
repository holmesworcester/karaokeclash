"""The four sheets of the case: who booked the room, why the second microphone is warm, where the tambourine went and
what the bartender knows. Everything on them, people included, is invented. Each sheet is 1920 x 1080. It is a list of
pieces, and each piece is drawn on its own while somebody sings, or rests."""
import math

import numpy as np
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

from alphabet import measure, title, write
from hand import Hand, Sheet, oval, smooth

GROUND = 34, 134, 1886, 704       # Painted over in the middle, for the words.
FINE = .75                        # Points of the picture to one of the sheet.
STEPS = [(1236 + 168 * k, 24) for k in range(4)]


class Case:
    def __init__(self, seed):
        self.seed, self.pieces = seed, []

    def piece(self, name, kind, x, y, w, h, **more):
        x0, y0 = max(0, x), max(0, y)
        it = Pen(min(1920, x + w) - x0, min(1080, y + h) - y0, Hand(self.seed * 997 + len(self.pieces)), FINE, (x0, y0))
        self.pieces.append(dict(more, name=name, kind=kind, x=x0, y=y0, sheet=it))
        return it


class Pen(Sheet):
    """A sheet with the things on it that this case needs."""

    def poly(self, points, wide=3., press=.85, over=7., shake=1.2, closed=True):
        """Ruled edge by edge, a little too far at each corner."""
        p = [np.array(q, float) for q in points]
        for a, b in zip(p, p[1:] + p[:1] if closed else p[1:]):
            way = (b - a) / max(1e-6, np.hypot(*(b - a)))
            self.line([a - way * self.hand.between(0, over), b + way * self.hand.between(0, over)], wide * self.hand.between(.85, 1.15), press, shake)

    def curve(self, points, wide=3., press=.85, closed=False, shake=1.):
        self.line(smooth(points, closed), wide, press, shake)

    def ring(self, mid, a, b=None, wide=3., press=.85, turns=1.08, lean=0., shake=1.4):
        self.line(oval(mid, a, b or a, self.hand.between(-2.4, -1.2), turns, lean), wide, press, shake, 80)

    def dashes(self, points, wide=3., press=.8, on=16, off=11, curved=True):
        p = smooth(points) if curved else np.array(points, float)
        line = LineString(p)
        at = 0.
        while at < line.length - 4:
            stop = min(line.length, at + on * self.hand.between(.8, 1.2))
            self.line([line.interpolate(d).coords[0] for d in np.linspace(at, stop, 5)], wide, press, .4)
            at = stop + off * self.hand.between(.8, 1.3)

    def arrow(self, points, wide=3.6, press=.95, head=20, curved=True):
        p = self.line(smooth(points) if curved and len(points) > 2 else points, wide, press, 1.6)
        end, back = p[-1], p[max(0, len(p) - 6)]
        way = math.atan2(*(end - back)[::-1])
        for turn in (2.62, -2.55):
            self.line([end, end + head * np.array([math.cos(way + turn), math.sin(way + turn)])], wide, press, .6)

    def text(self, rows, x, y, size=30, lead=1.62, press=.88, wide=None):
        for n, row in enumerate(rows):
            write(self, row, x + self.hand.near(2.5), y + n * lead * size, size, wide, press)

    def label(self, text, x, y, size=20, press=.8, middle=False):
        write(self, text, x - (measure(text, size) / 2 if middle else 0), y, size, press=press)

    def flat(self, points, wide=46, angle=0., ragged=4., **how):
        self.brush(points if hasattr(points, "bounds") else Polygon(points), wide, angle, ragged, **how)


def note(case, name, rows, x, y, size=26, kind="hit", wide=None):
    """A few rows in pencil."""
    w = max(measure(r, size) for r in rows)
    it = case.piece(name, kind, int(x - 160), int(y - 60), int(w * 1.06 + 270), int(len(rows) * 1.62 * size + 130))
    it.text(rows, x, y, size, wide=wide)
    return it


def aside(case, name, rows, x, y, size=20, kind="hit", third=False):
    """Somebody else has read this and does not agree. The second hand leans over, the third is small and stiff."""
    w = max(measure(r, size) for r in rows) * 1.2
    it = case.piece(name, kind, int(x - 20), int(y - 20), int(w + 60), int(len(rows) * 1.5 * size + 44))
    for k, row in enumerate(rows):
        if third:
            write(it, row, x, y + k * 1.5 * size, size, size * .15, 1., .86, 2.2, -.02)
        else:
            write(it, row, x, y + k * 1.5 * size, size, size * .09, .8, 1.08, 2.6, .36)


def slip(case, name, rows, x, y, size=26, turn=0.):
    """A piece of other paper with something on it, to be taped on."""
    w = max(measure(r, size) for r in rows) * 1.04 + 2.2 * size
    h = len(rows) * 1.55 * size + 1.3 * size
    it = case.piece(name, "slip", int(x - 14), int(y - 14), int(w + 28), int(h + 30), turn=turn)
    jag = [(x + w * f + it.hand.near(2), y + h + (7 if k % 2 else -2) * it.hand.between(.5, 1.2)) for k, f in enumerate(np.linspace(1, 0, 17))]
    it.brush(Polygon([(x, y), (x + w, y + it.hand.near(3)), *jag]), 400, 0, 0)
    it.text(rows, x + 1.1 * size, y + .85 * size, size, 1.55)
    return it


def heading(case, text):
    """What the sheet is about, and the four steps that somebody ticks before every entry."""
    it = case.piece("head", "base", 30, 8, 1870, 122)
    title(it, text, 56, 30, 60, 2.9, .95, lambda s: it.flat(s.buffer(.6), 18, -1.1, 1.), .9)
    for k, word in enumerate(["STAND", "ACT NORMAL", "BREATHE", "NOW"]):
        x, y = STEPS[k]
        it.poly([(x, y), (x + 46, y), (x + 46, y + 46), (x, y + 46)], 3.2, .95, 6)
        write(it, str(k + 1), x - 34, y + 8, 32, 4, .95)
        it.label(word, x + 12, y + 62, 17, .85, middle=True)


def paint(case, name, shape, wide=44, angle=0., hatch=12, lean=-1.):
    """An area that singing fills: with a brush if it is loud, with a pencil if it is soft."""
    x0, y0, x1, y1 = shape.bounds
    it = case.piece(name, "paint", int(x0 - 14), int(y0 - 14), int(x1 - x0 + 28), int(y1 - y0 + 28))
    it.flat(shape, wide, angle)
    it.shade(shape, hatch, lean, 2.3, .55)
    return it


def plan(case):
    """Sheet 1. A floor plan from above and a little from the side, which does not quite add up."""
    x0, y0 = 66, 1046

    def at(u, v, h=0.):
        return np.array([x0 + u + .42 * v, y0 - .60 * v - h])
    base = case.piece("plan", "base", 0, 0, 1920, 1080)
    hand = base.hand
    # Lines that somebody ruled first, and left.
    for u in (0, 180, 640, 770, 1000):
        base.line([at(u, -30), at(u + hand.near(6), 1560)], 1.4, .34, 1.5)
    for v in (0, 430, 960, 1440):
        base.line([at(-50, v), at(1560, v + hand.near(8))], 1.4, .34, 1.5)

    def floor(*r):
        u0, v0, u1, v1 = r
        return [at(u0, v0), at(u1, v0), at(u1, v1), at(u0, v1)]
    base.flat(floor(180, 0, 640, 430), 50, -.02)
    base.flat(floor(1010, 640, 1500, 960), 60)

    def wall(a, b, tall=48, thick=15, paint=False):
        a, b = np.array(a, float), np.array(b, float)
        way = (b - a) / np.hypot(*(b - a))
        side = np.array([-way[1], way[0]]) * thick / 2
        low = [at(*(a - side)), at(*(b - side)), at(*(b + side)), at(*(a + side))]
        high = [p - (0, tall) for p in low]
        whole = Polygon(low).union(Polygon(high)).convex_hull
        base.clear(whole)
        front = [low[0], low[1], high[1], high[0]] if abs(way[1]) < .5 else [low[1], low[2], high[2], high[1]]
        base.poly(high, 2.8, .9, 5)
        base.poly([low[0], low[1]], 2.8, .9, 5, closed=False) if abs(way[1]) < .5 else base.poly([low[0], low[1], low[2]], 2.8, .9, 4, closed=False)
        for q, r in ((low[0], high[0]), (low[1], high[1]), (low[2], high[2])):
            base.line([q, r], 2.6, .85, .6)
        if abs(way[1]) < .5:
            base.shade(Polygon(front).buffer(-2), 7, 1.45, 1.7, .55)
    # From the back to the front.
    for a, b in [((0, 1440), (1300, 1440)), ((0, 960), (0, 1440)), ((700, 960), (700, 1440)), ((0, 960), (420, 960)), ((560, 960), (1500, 960)),
                 ((0, 430), (0, 960)), ((1500, 640), (1500, 960)), ((1010, 640), (1010, 800)),
                 ((0, 430), (330, 430)), ((450, 430), (650, 430)), ((760, 430), (1000, 430))]:
        wall(a, b)
    wall((180, 0), (180, 430))
    # Room 4: a table, two chairs, a bench that is too long.
    table = [at(330, 150, 34), at(520, 150, 34), at(520, 290, 34), at(330, 290, 34)]
    base.clear(Polygon(table))
    base.poly(table, 3, .95, 5)
    for u, v in ((330, 150), (520, 150), (520, 290)):
        base.line([at(u, v, 34), at(u, v)], 2.6, .9, .5)
    for u, v in ((262, 90), (570, 60)):
        seat = [at(u, v, 24), at(u + 54, v, 24), at(u + 54, v + 54, 24), at(u, v + 54, 24)]
        base.clear(Polygon(seat))
        base.poly(seat, 2.6, .9, 4)
        for q in ((u, v), (u + 54, v), (u + 54, v + 54)):
            base.line([at(*q, 24), at(*q)], 2.4, .85, .4)
        base.poly([at(u, v + 54, 24), at(u, v + 54, 74), at(u + 54, v + 54, 74), at(u + 54, v + 54, 24)], 2.6, .9, 4, closed=False)
    for a, b in [((640, 0), (640, 120)), ((640, 250), (640, 430)), ((770, 0), (770, 60)), ((770, 180), (770, 430)), ((1000, 0), (1000, 430)), ((0, 0), (0, 430))]:
        wall(a, b)
    for a, b in [((0, 0), (180, 0)), ((180, 0), (640, 0)), ((770, 0), (1000, 0))]:
        wall(a, b, 30)
    # The door, open, and the way it swings.
    hinge = at(640, 120)
    base.poly([hinge, at(560, 175), at(560, 175, 80), at(640, 120, 80)], 2.8, .92, 3)
    base.line([at(640 - 98 * math.sin(t), 120 + 130 * (1 - math.cos(t)) + 0) for t in np.linspace(0, 1.5, 12)], 1.6, .5, .5)
    base.label("COATS", *at(30, 318), 21)
    base.label("ICE", *at(852, 200), 21)
    # Under the ground, for whoever looks closely.
    base.label("STAGE", *at(230, 1180), 34)
    base.label("THE BAR (SEE SHEET 4)", *at(130, 660), 30)
    base.label("A DOOR THAT SAYS IT IS A WALL", 1436, at(1050, 1180)[1], 26)

    heading(case, "1. WHO BOOKED THE ROOM")
    for n, r in enumerate([(770, 0, 1000, 430), (0, 0, 180, 430), (640, 0, 770, 430)]):
        paint(case, f"floor {n}", Polygon(floor(*r)).buffer(-9), 44, -.03 + .5 * (n == 2))
    glasses = case.piece("glasses", "hit", 360, 740, 400, 220)
    for u, v in ((352, 172), (385, 225), (425, 168), (470, 190), (498, 232), (440, 262), (378, 274)):
        x, y = at(u, v, 34)
        glasses.poly([(x - 9, y - 32), (x + 9, y - 32), (x + 6, y), (x - 6, y)], 2.3, .95, 2, .4)
        glasses.line([(x - 8, y - 16), (x + 8, y - 16)], 1.8, .7, .3)
    it = note(case, "two", ["ROOM 4 WAS BOOKED FOR TWO.", "THERE ARE SEVEN GLASSES."], 1306, 740, 28)
    it.line([(1306, 826), (1700, 822)], 3.4, .9, 1.4)
    way = case.piece("way", "hit", 480, 740, 560, 340)
    way.dashes([at(712, -40), at(712, 90), at(705, 176), at(640, 186), at(585, 110)], 4.6, .95, 17, 12)
    way.arrow([at(590, 118), at(580, 104)], 4.2, 1, 20, curved=False)
    it = note(case, "lund", ["THE NAME IN THE BOOK IS LUND.", "NOBODY IS CALLED LUND", "ON A THURSDAY."], 1306, 850, 25)
    it.arrow([(1294, 866), (1262, 860), (1240, 888)], 3.4, .92, 18)
    shoes = case.piece("shoes", "hit", 820, 1030, 460, 50)
    a, b = at(770, -26), at(1000, -26)
    shoes.line([a, b], 2.4, .85, 1)
    for q in (a, b):
        shoes.line([q - (0, 9), q + (0, 9)], 2.4, .85, .3)
    shoes.label("9 SHOES", b[0] + 18, a[1] - 14, 21)
    slip(case, "cousin", ["A SOURCE, WHO IS MY COUSIN,", "SAYS IT WAS A TUESDAY."], 1296, 972, 25, .02)
    aside(case, "cousin speaks", ["I NEVER", "SAID", "THIS."], 1800, 990, 17)
    it = note(case, "umbrella", ["HIS", "UMBRELLA", "WAS DRY."], 44, 742, 22)
    it.arrow([(150, 830), (178, 852), (176, 890)], 2.8, .88, 15)
    slip(case, "words", ["YOU KNOW", "ALL THE WORDS.", "WHO TOLD YOU?"], 20, 934, 22, -.03)
    ring = case.piece("ring", "stamp", 850, 870, 330, 200)
    ring.ring((1004, 966), 108, 56, 4.8, .95, 2.05, -.06, 2.5)
    ring.text(["LOCKED", "(SAYS WHO)"], 938, 942, 23, 1.4)
    statement(case, 1, ["THE MAN WHO BOOKED IT", "WORE A FALSE MOUSTACHE."], "FALSE", "REAL", "* THIS IS WORSE.", "I LIKED IT.")
    statement(case, 2, ["THE HANDWRITING IN THE BOOK", "IS NOT MINE."], "NOT MINE.", "MINE.", "* I AM LOOKING INTO THIS.", "SO AM I.", "WHO ARE YOU TWO", 330, 270)
    case.rings = [(*at(440, 222, 40), 104, 50), (*at(596, 140, 40), 62, 56), (*at(290, 112, 34), 50, 58), (*(at(30, 318) + (44, 10)), 66, 30), (1770, 862, 58, 26), (*(at(852, 200) + (24, 10)), 48, 30), (1776, 757, 94, 27), (1418, 754, 28, 27)]
    case.arrows = [[at(480, 300, 40), at(640, 420, 70), at(840, 300, 10)], [at(110, 330), at(200, 420, 110), at(330, 330, 60)], [(1292, 760), (1240, 740), (1180, 790)], [(1560, 940), (1620, 950), (1640, 976)]]
    case.lines = [[at(705, -60), at(700, 300), at(860, 520), at(400, 620), at(160, 520), at(120, 900), at(490, 1000), at(620, 1300), at(900, 1380), at(760, 1010), at(1200, 700), at(1440, 900), at(1490, 1500)],
                  [at(90, 40), at(60, 300), at(120, 520), at(560, 560), at(380, 1200), at(180, 1080), at(240, 1380), at(640, 1100), at(1100, 1300), at(1300, 760), at(880, 560), at(720, 420), at(700, 100), at(580, 130)],
                  [at(880, 80), at(900, 350), at(720, 470), at(860, 800), at(1100, 880), at(1240, 1200), at(900, 1180), at(520, 1120), at(300, 800), at(180, 640), at(90, 200)]]


def microphone(case):
    """Sheet 2. A cut through the second microphone. Somebody seems to live in it."""
    base = case.piece("cut", "base", 0, 0, 1920, 1080)
    hand = base.hand
    mid, r = (246, 902), 154
    top = lambda x: 806 + (x - 384) * .036  # noqa: E731
    foot = lambda x: 1000 - (x - 384) * .034  # noqa: E731
    ends = 384, 1296
    for y in (902, 740, 1052):
        base.line([(20, y), (1900, y + hand.near(5))], 1.4, .32, 1.5)
    base.line([(246, 712), (246, 1076)], 1.4, .32, 1)
    outer = Polygon([(ends[0], top(ends[0])), (ends[1], top(ends[1])), (ends[1], foot(ends[1])), (ends[0], foot(ends[0]))])
    inner = Polygon([(ends[0] - 6, top(ends[0]) + 19), (ends[1] - 22, top(ends[1]) + 18), (ends[1] - 22, foot(ends[1]) - 18), (ends[0] - 6, foot(ends[0]) - 19)])
    ball = Polygon(oval(mid, r, r))
    hole = Polygon(oval(mid, r - 21, r - 21))
    shell = unary_union([outer, ball]).difference(unary_union([inner, hole]))
    base.flat(shell, 40, .02, 2.5)
    base.ring(mid, r, r, 3.6, .95, 1.1)
    base.ring(mid, r - 21, r - 20, 2.6, .85, 1.04)
    for k in range(34):                       # The basket, or what is left of it.
        t = k / 34 * 2 * math.pi
        if abs((t + math.pi) % (2 * math.pi) - math.pi) > .45:
            q = np.array([math.cos(t), math.sin(t)])
            base.line([mid + q * (r - 19), mid + q * (r - 2)], 1.8, .7, .3)
    for f in (top, foot):
        base.line([(x, f(x)) for x in np.linspace(ends[0] - 6, ends[1] + 8, 8)], 3.6, .95, 1.4)
        s = 19 if f is top else -19
        base.line([(x, f(x) + s) for x in np.linspace(ends[0] - 10, ends[1] - 20, 8)], 2.6, .88, 1.2)
    base.line([(ends[1], top(ends[1]) - 6), (ends[1], foot(ends[1]) + 6)], 3.6, .95, 1)
    base.line([(ends[1] - 22, top(ends[1]) + 14), (ends[1] - 22, foot(ends[1]) - 14)], 2.6, .85, 1)
    plug = [(ends[1], 872), (ends[1] + 50, 876), (ends[1] + 50, 932), (ends[1], 938)]
    base.flat(plug, 40)
    base.poly(plug, 3.2, .92, 5)
    for d in (-7, 7):
        base.curve([(1346, 904 + d), (1420, 910 + d), (1480, 985 + d), (1580, 1046 + d), (1690, 1012 + d), (1780, 1030 + d), (1930, 1002 + d)], 3, .9)
    doors = 612, 838, 1066
    for n, x in enumerate(doors):
        a, b = top(x) + 19, foot(x) - 19
        base.line([(x, a), (x, b - 78)], 3, .92, .8)
        base.line([(x + 9, a), (x + 9, b - 78)], 2.4, .8, .8)
        base.line([(x - 2, b - 78), (x + 11, b - 78)], 2.6, .9, .3)
    # The bed, in the head.
    f = 975
    base.poly([(150, f - 34), (330, f - 34), (330, f - 6), (150, f - 6)], 2.8, .92, 4)
    base.curve([(212, f - 34), (222, f - 60), (268, f - 66), (316, f - 58), (330, f - 34)], 2.8, .9)
    base.poly([(152, f - 36), (156, f - 56), (204, f - 58), (208, f - 36)], 2.6, .9, 3)
    base.line([(140, f - 88), (140, f)], 3, .92, .6)
    base.line([(150, f - 6), (150, f + 10)], 2.6, .9, .3)
    base.line([(328, f - 6), (328, f + 10)], 2.6, .9, .3)
    base.line([(246, 772), (246, 806)], 2.4, .85, .4)
    base.poly([(228, 826), (236, 806), (256, 806), (264, 826)], 2.6, .9, 2)
    # Tea.
    f = foot(500) - 19
    base.line([(430, f - 62), (580, f - 62)], 3, .92, .8)
    for x in (442, 568):
        base.line([(x, f - 62), (x, f)], 2.8, .9, .5)
    base.curve([(476, f - 64), (470, f - 90), (486, f - 106), (520, f - 106), (534, f - 90), (528, f - 64)], 2.8, .92)
    base.curve([(534, f - 92), (552, f - 96), (556, f - 104)], 2.6, .9)
    base.line([(494, f - 107), (512, f - 107)], 3, .9, .3)
    # An armchair.
    f = foot(720) - 19
    base.poly([(668, f - 12), (668, f - 62), (690, f - 62), (690, f - 44), (766, f - 44), (766, f - 62), (788, f - 62), (788, f - 12)], 2.8, .92, 4)
    base.curve([(692, f - 62), (690, f - 112), (728, f - 124), (766, f - 112), (764, f - 62)], 2.8, .92)
    base.line([(674, f - 12), (674, f)], 2.8, .9, .3)
    base.line([(782, f - 12), (782, f)], 2.8, .9, .3)
    # Stairs that lead to the ceiling.
    x, f = 866, foot(950) - 19
    steps = [(x, f)]
    for k in range(6):
        steps += [(x + 27 * k, f - 22 * (k + 1)), (x + 27 * (k + 1), f - 22 * (k + 1))]
    base.poly(steps, 2.8, .92, 3, closed=False)
    # The battery.
    f = foot(1160) - 19
    base.poly([(1108, f), (1108, f - 84), (1236, f - 84), (1236, f)], 3, .92, 5)
    base.poly([(1150, f - 84), (1150, f - 98), (1194, f - 98), (1194, f - 84)], 2.6, .9, 3)
    base.label("RENTED", 1172, f - 52, 21, middle=True)
    # Under the ground: how warm it was, and for how long.
    base.line([(170, 690), (170, 160)], 3.2, .9, 2)
    base.line([(150, 650), (1840, 642)], 3.2, .9, 2)
    base.curve([(172, 640), (420, 600), (560, 380), (760, 300), (980, 330), (1160, 210), (1500, 250), (1800, 190)], 4, .95)
    for y, word in ((610, "COLD"), (430, "WARM"), (300, "VERY WARM"), (180, "TEA")):
        base.line([(156, y), (184, y)], 3, .9, .4)
        base.label(word, 200, y - 14, 30)
    for k in range(7):
        base.line([(420 + 210 * k, 632), (420 + 210 * k, 660)], 3, .9, .4)

    heading(case, "2. WHY IS IT WARM")
    room = lambda a, b: Polygon([(a, top(a) + 24), (b, top(b) + 24), (b, foot(b) - 23), (a, foot(a) - 23)])  # noqa: E731
    paint(case, "stairs", Polygon([*[q for q in steps], (steps[-1][0], steps[0][1])]).buffer(-3), 40, .1, 9)
    paint(case, "tea", room(400, 606), 42, .03)
    paint(case, "bed", hole.buffer(-5).difference(box(142, 916, 332, 1060)), 46, -.4)
    it = note(case, "warm", ["THE SECOND MICROPHONE WAS WARM", "AT 19:40. THE DOORS OPEN AT 20:00."], 1330, 738, 24)
    it.arrow([(1318, 754), (1270, 752), (1250, 800)], 3.4, .92, 18)
    steam = case.piece("steam", "hit", 460, 700, 260, 200)
    for x in (560, 578, 596):
        steam.curve([(x, 866), (x + 10, 846), (x - 6, 828), (x + 6, 806)], 2.6, .85)
    it = note(case, "whose", ["TEA (WHOSE)"], 420, 744, 23)
    it.arrow([(500, 776), (505, 812), (500, 858)], 3, .92, 16)
    paint(case, "chair", room(626, 832), 42, -.03)
    note(case, "hand", ["MEASURED BY HAND.", "THE HAND HAS BEEN CHECKED."], 1392, 830, 24)
    it = note(case, "sleeps", ["SOMEBODY SLEEPS HERE."], 40, 730, 20)
    it.arrow([(346, 744), (372, 766), (348, 806)], 3, .9, 15)
    slip(case, "one", ["MICROPHONE 1 IS COLD", "AND SAYS NOTHING."], 1500, 898, 25, .025)
    paint(case, "battery", room(1080, 1268), 42, .02)
    it = note(case, "up", ["GOES UP TO SHEET 1. I THINK."], 872, 1036, 20)
    it.arrow([(1238, 1040), (1262, 1010), (1010, 1000), (984, 940)], 3, .9, 15)
    aside(case, "down", ["IT DOES NOT."], 1334, 1036, 21)
    slip(case, "time", ["YOU ARRIVED EXACTLY ON TIME.", "NOBODY HERE IS EVER ON TIME."], 648, 722, 20, -.012)
    ring = case.piece("ring", "stamp", 580, 780, 320, 260)
    ring.ring((728, 902), 122, 84, 4.8, .95, 2.05, .05, 2.5)
    ring.label("STILL WARM", 728, 1002, 24, .95, middle=True)
    statement(case, 1, ["SOMEBODY HELD IT", "FOR AN HOUR."], "SOMEBODY", "SOMETHING", "* THE RADIATOR. (THERE IS NO RADIATOR.)", "THERE WAS.", None, 300, 250)
    statement(case, 2, ["INSIDE IT I FOUND", "A CUP OF SOUP."], "SOUP.", "TEA.", "* I DRANK IT. IT WAS NOT TEA.", "THAT WAS MINE.", "WASH THE CUP.", 560, 270)
    case.rings = [(246, 814, 38, 36), (508, 890, 62, 44), (1172, 912, 76, 34), (1322, 905, 56, 56), (946, 900, 104, 76), (1392, 788, 52, 26), (178, 930, 46, 30), (1640, 1034, 60, 40)]
    case.arrows = [[(560, 850), (620, 816), (690, 846)], [(330, 890), (376, 850), (448, 884)], [(1240, 896), (1276, 852), (1318, 874)], [(1010, 846), (1006, 780), (1050, 736)]]
    case.lines = [[(1920, 1000), (1700, 1010), (1560, 1040), (1420, 930), (1250, 960), (1060, 940), (900, 960), (700, 900), (500, 880), (300, 850), (140, 700), (260, 480), (620, 560), (900, 240), (1300, 420), (1760, 200)],
                  [(200, 960), (360, 800), (560, 640), (420, 380), (760, 220), (1040, 480), (1380, 600), (1700, 380), (1560, 180), (1240, 260), (1080, 620), (1120, 880), (960, 980), (720, 940)],
                  [(1170, 900), (1000, 760), (1240, 560), (1500, 460), (1180, 300), (820, 420), (500, 240), (240, 340), (330, 600), (640, 700), (500, 900)]]


def tambourine(case):
    """Sheet 3. Where it hung, how it left, and the thing itself, drawn from memory."""
    base = case.piece("drum", "base", 0, 0, 1920, 1080)
    hand = base.hand
    mid = np.array([1432., 946.])
    big, small = (424, 372), (350, 298)
    frame = Polygon(oval(mid, *big)).difference(Polygon(oval(mid, *small)))
    base.line([mid - (500, 0), mid + (480, 0)], 1.4, .32, 1.5)
    base.line([mid - (0, 460), mid + (0, 130)], 1.4, .32, 1.5)
    base.flat(frame, 44, -.3, 3.)
    # Jingles, in pairs. One place is empty.
    slots = []
    for k in range(16):
        t = -math.pi / 2 + (k + .5) / 16 * 2 * math.pi
        q = mid + np.array([math.cos(t) * 387, math.sin(t) * 335])
        way = math.atan2(math.cos(t) * 335, -math.sin(t) * 387)
        slots.append((q, way, t))
    for k, (q, way, t) in enumerate(slots):
        hole = Polygon(oval(q, 47, 21, lean=way))
        base.clear(hole)
        base.ring(q, 47, 21, 2.6, .9, 1.06, way)
        if k != 12:
            out = np.array([math.cos(t), math.sin(t)])
            for d in (-9, 9):
                disc = Polygon(oval(q + out * d, 32, 10, lean=way))
                base.clear(disc)
                base.ring(q + out * d, 32, 10, 2.4, .92, 1.05, way, .6)
    base.ring(mid, *big, 3.8, .96, 1.06)
    base.ring(mid + (0, 3), *small, 3.2, .92, 1.05)
    # The nail.
    base.line([(116, 812), (150, 770)], 11, .5, .5)
    base.line([(116, 812), (152, 768)], 3.2, .95, .4)
    base.line([(128, 818), (163, 776)], 3.2, .95, .4)
    base.ring((160, 768), 24, 15, 3.2, .95, 1.1, -.85)
    base.shade(Polygon(oval((104, 832), 40, 8, lean=.2)), 7, -.8, 2, .5)
    base.label("A. THE NAIL", 44, 866, 22)
    # Stairs, down.
    x, y = 300, 880
    steps = [(x, y)]
    for k in range(6):
        steps += [(x + 30 * (k + 1), y + 26 * k), (x + 30 * (k + 1), y + 26 * (k + 1))]
    base.poly(steps, 3, .94, 4, closed=False)
    base.poly([(q[0] + 58, q[1] - 34) for q in steps], 2.4, .8, 4, closed=False)
    for q in steps[1::2]:
        base.line([q, (q[0] + 58, q[1] - 34)], 2.4, .85, .5)
    base.text(["B. THE", "STAIRS"], 214, 984, 22)
    # A van.
    vx, vy = 640, 768
    side = [(vx, vy), (vx + 210, vy - 6), (vx + 214, vy + 122), (vx + 4, vy + 130)]
    cab = [(vx + 210, vy + 16), (vx + 262, vy + 20), (vx + 300, vy + 66), (vx + 302, vy + 116), (vx + 214, vy + 122)]
    base.poly(side, 3.2, .95, 6)
    base.poly(cab, 3.2, .95, 5)
    base.poly([(vx + 224, vy + 30), (vx + 256, vy + 32), (vx + 280, vy + 64), (vx + 226, vy + 66)], 2.6, .9, 3)
    for x in (vx + 52, vx + 238):
        base.clear(Polygon(oval((x, vy + 128), 30, 30)))
        base.ring((x, vy + 128), 29, 29, 3.4, .95, 1.1)
        base.ring((x, vy + 128), 11, 11, 2.6, .9, 1.1)
    base.label("C. A TAXI (IT WAS A VAN)", 604, 940, 19)
    # Under the ground: a chart that asks and does not help.
    boxes = [((150, 190), "IS IT A TAMBOURINE"), ((760, 190), "ARE YOU SURE"), ((760, 420), "THEN WHERE IS IT"), ((150, 420), "THEN IT IS A PLATE"), ((150, 590), "ASK THE NAIL")]
    for (x, y), word in boxes:
        w = measure(word, 30) + 60
        base.poly([(x, y), (x + w, y), (x + w, y + 78), (x, y + 78)], 3.2, .92, 8)
        base.label(word, x + 30, y + 25, 30)
    for q in ([(590, 230), (744, 228)], [(900, 274), (890, 412)], [(330, 274), (322, 412)], [(330, 504), (322, 582)], [(745, 465), (640, 468)]):
        base.arrow(q, 3.4, .95, 22, curved=False)

    heading(case, "3. WHERE IT WENT")
    paint(case, "van", Polygon(side).buffer(-7).difference(Polygon(oval((vx + 52, vy + 128), 34, 34))), 42, -.03)
    paint(case, "steps", Polygon([*steps[1:], *[(q[0] + 58, q[1] - 34) for q in steps[1:]][::-1]]).buffer(-1), 38, .7, 10, .2)
    route = case.piece("route", "hit", 160, 690, 520, 330)
    route.dashes([(196, 806), (250, 846), (300, 838), (330, 800), (366, 806), (400, 862)], 4.6, .95, 17, 12)
    route.arrow([(396, 850), (408, 878)], 4.2, 1, 20, curved=False)
    route.dashes([(520, 960), (560, 930), (566, 850), (616, 822)], 4.6, .95, 17, 12)
    route.arrow([(606, 828), (632, 814)], 4.2, 1, 20, curved=False)
    it = note(case, "seen", ["LAST SEEN AT 21:10.", "LAST HEARD AT 21:15."], 1196, 756, 29)
    it.line([(1196, 841), (1570, 837)], 3.4, .9, 1.4)
    note(case, "sound", ["FOR FIVE MINUTES", "IT WAS ONLY A SOUND."], 1236, 880, 29)
    it = note(case, "still", ["THE NAIL IS", "STILL HERE."], 44, 906, 22)
    it.arrow([(120, 960), (160, 1010), (110, 1040), (60, 1000)], 2.8, .85, 14)
    paint(case, "cab", Polygon(cab).buffer(-6).difference(box(vx + 218, vy + 24, vx + 290, vy + 72)).difference(Polygon(oval((vx + 238, vy + 128), 34, 34))), 40, .05)
    sea = case.piece("sea", "hit", 870, 850, 190, 230)
    sea.arrow([(950, 872), (972, 900), (958, 944)], 3.4, .95, 17)
    sea.text(["D. THE", "SEA?"], 898, 962, 21)
    for y in (1040, 1058):
        sea.curve([(884 + 22 * k, y + (8 if k % 2 else -6)) for k in range(6)], 3, .92)
    slip(case, "driver", ["THE DRIVER REMEMBERS", "NOTHING, IN GREAT", "DETAIL."], 502, 966, 19, .015)
    it = note(case, "fifteen", ["16 PLACES. 15 JINGLES."], 1250, 1000, 24)
    it.arrow([(1238, 1012), (1160, 1006), (1112, 944)], 3.2, .92, 18)
    aside(case, "fourteen", ["I COUNT 14."], 1276, 1040, 21)
    slip(case, "price", ["YOU WILL ASK THE PRICE.", "IT CAME WITH THE ROOM."], 716, 14, 21, .02)
    ring = case.piece("ring", "stamp", 940, 720, 280, 280)
    ring.ring(slots[12][0], 78, 66, 4.8, .95, 2.05, .3, 2.5)
    statement(case, 1, ["THE TAMBOURINE WAS STOLEN", "BY A PROFESSIONAL."], "STOLEN", "BORROWED", "* THE NAIL WAS LEFT VERY TIDY.", "YOU CANNOT TIDY A NAIL.", None, 200, 250)
    statement(case, 2, ["IT IS IN A VAN,", "DRIVING NORTH."], "NORTH.", "HOME.", "* OR IT WAS A PLATE.", "IT WAS A PLATE.", "HAS ANYBODY ASKED THE NAIL", 520, 270)
    case.rings = [(138, 790, 64, 54), (692, 896, 50, 48), (890, 842, 82, 66), (*slots[2][0], 72, 58), (1510, 820, 62, 28), (934, 984, 58, 46), (396, 930, 118, 84), (*slots[13][0], 70, 60)]
    case.arrows = [[(1040, 790), (984, 730), (908, 780)], [(176, 756), (240, 730), (312, 852)], [(1588, 772), (1640, 796), (1590, 826)], [(1560, 930), (1690, 900), (1778, 826)]]
    case.lines = [[(120, 800), (260, 900), (420, 960), (560, 860), (760, 700), (900, 820), (1060, 1010), (1240, 1040), (1420, 900), (1300, 700), (1040, 560), (700, 610), (420, 480), (300, 260), (700, 180), (1200, 300), (1700, 180)],
                  [(1010, 960), (900, 800), (640, 660), (260, 700), (120, 480), (340, 300), (620, 420), (900, 300), (1200, 200), (1520, 340), (1800, 520), (1700, 760), (1500, 900), (1300, 860)],
                  [(1840, 1060), (1780, 800), (1600, 620), (1300, 540), (1020, 640), (860, 480), (560, 340), (240, 220), (120, 420), (260, 640), (520, 700), (740, 860), (940, 1000)]]


def bar(case):
    """Sheet 4. A cut through the bar. Under the counter there is another counter."""
    base = case.piece("counter", "base", 0, 0, 1920, 1080)
    hand = base.hand

    def bottle(x, y, s, how):
        neck, body, tall, high = [(9, 27, 150, 62), (8, 34, 104, 46), (12, 22, 186, 60), (10, 30, 126, 70), (7, 40, 78, 30)][how]
        neck, body, tall, high = neck * s, body * s, tall * s, high * s
        shape = [(x - body, y), (x - body, y - tall + 18 * s), (x - neck, y - tall - 6 * s), (x - neck, y - tall - high), (x + neck, y - tall - high), (x + neck, y - tall - 6 * s), (x + body, y - tall + 18 * s), (x + body, y)]
        return Polygon(shape), (x, y, s, neck, body, tall, high)

    def draw(sheet, it, label=True, wide=3.):
        shape, (x, y, s, neck, body, tall, high) = it
        base.clear(shape)
        sheet.poly(np.array(shape.exterior.coords)[:-1], wide * min(1, s + .25), .95, 5 * s)
        sheet.line([(x - neck * 1.3, y - tall - high * .84), (x + neck * 1.3, y - tall - high * .84)], 2.4 * min(1, s + .2), .9, .3)
        if label:
            sheet.poly([(x - body * .72, y - tall * .62), (x + body * .72, y - tall * .62), (x + body * .72, y - tall * .22), (x - body * .72, y - tall * .22)], 2.2 * min(1, s + .2), .85, 3 * s)

    def counter(x0, x1, y, s):
        """A counter from x0 to x1 with its top at y, and its front down to the floor."""
        tall = 226 * s
        lid = [(x0 - 16 * s, y), (x1 + 16 * s, y), (x1 + 16 * s, y + 24 * s), (x0 - 16 * s, y + 24 * s)]
        front = [(x0, y + 24 * s), (x1, y + 24 * s), (x1, y + tall), (x0, y + tall)]
        base.clear(unary_union([Polygon(lid), Polygon(front)]))
        return lid, front
    for y in (850, 712):
        base.line([(10, y), (1300, y + hand.near(4))], 1.4, .32, 1.5)
    lid, front = counter(56, 1130, 850, 1.)
    opening = box(420, 892, 930, 1066)
    base.flat(Polygon(front).difference(opening), 50, .01)
    base.poly(lid, 3.6, .96, 9)
    base.shade(Polygon(lid).buffer(-3), 9, .5, 1.8, .5)
    base.poly(front, 3.4, .94, 7)
    base.poly([(420, 892), (930, 892), (930, 1066), (420, 1066)], 3, .92, 7)
    on_top = [bottle(x, 848, s, how) for x, s, how in ((110, .92, 0), (196, .95, 1), (270, .86, 2), (356, 1., 3), (452, .95, 4), (1010, .90, 2), (1088, .92, 1))]
    for it in on_top:
        draw(base, it)
    # The same again, smaller, and again.
    lid2, front2 = counter(470, 880, 974, .40)
    base.poly(lid2, 2.8, .94, 5)
    base.poly(front2, 2.8, .92, 4)
    inside = [bottle(x, 973, s, how) for x, s, how in ((500, .34, 0), (536, .35, 1), (566, .32, 2), (600, .36, 3), (638, .34, 4), (836, .33, 2), (864, .34, 1))]
    for it in inside:
        draw(base, it, False)
    base.clear(box(600, 992, 760, 1062))
    base.poly([(600, 992), (760, 992), (760, 1062), (600, 1062)], 2.4, .9, 4)
    base.poly([(620, 1024), (740, 1024), (740, 1032), (620, 1032)], 2, .9, 2)
    base.poly([(626, 1032), (734, 1032), (734, 1058), (626, 1058)], 2, .9, 2)
    for x in (634, 646, 656, 668, 726):
        base.line([(x, 1023), (x, 1010)], 3, .9, .2)
    # The glass, and the cloth.
    base.poly([(814, 772), (876, 772), (866, 848), (824, 848)], 3.2, .95, 5)
    base.ring((845, 772), 31, 7, 2.6, .9, 1.1)
    base.curve([(760, 848), (764, 812), (790, 796), (816, 806), (842, 792), (900, 812), (926, 826), (938, 848)], 3, .92)
    base.curve([(790, 800), (800, 822), (794, 846)], 2.4, .8)
    base.curve([(890, 812), (882, 832), (890, 846)], 2.4, .8)
    # What the bartender knows.
    mid = np.array([1700., 900.])
    base.ring(mid, 152, 150, 3.6, .96, 1.08)
    cuts = [-1.9, -.9, -.25]
    for t in cuts:
        base.line([mid, mid + 152 * np.array([math.cos(t), math.sin(t)])], 3, .92, .8)

    def slice_(a, b):
        t = np.linspace(a, b, 30)
        return Polygon([mid, *(mid + 148 * np.stack([np.cos(t), np.sin(t)], 1))])
    base.flat(slice_(-1.9, -.9), 40, .4, 3.)
    # Under the ground: shelves.
    for y in (400, 640):
        base.line([(80, y), (1840, y + 8)], 4, .95, 3)
        base.line([(80, y + 14), (1840, y + 22)], 3, .9, 3)
    for n, x in enumerate(range(140, 1800, 118)):
        for y, k in ((398, n), (638, n + 2)):
            if (n, y) not in ((5, 638), (9, 398)):
                it = bottle(x + hand.near(12), y + (x - 80) * .0045, hand.between(.82, .98), k * 3 % 5)
                draw(base, it, k % 2 == 0)
    base.label("GONE", 730, 560, 30, middle=True)

    heading(case, "4. WHAT THE BAR KNOWS")
    order = [2, 0, 4, 6, 3, 1, 5]
    for n, k in enumerate(order[:4]):
        paint(case, f"bottle {n}", on_top[k][0].buffer(-3).intersection(box(0, 708, 1920, 1080)), 30, 1.5, 9, -.7)
    it = note(case, "glass", ["ONE GLASS WAS", "DRIED FOR 11 MINUTES.", "IT WAS DRY AFTER TWO."], 522, 732, 17)
    it.arrow([(780, 768), (802, 762), (822, 774)], 3, .92, 13)
    pie = case.piece("pie", "hit", 1500, 690, 420, 390)
    for word, x, y in (("PEANUTS", 1727, 776), ("WEATHER", 1842, 716), ("THE REST", 1650, 950)):
        pie.label(word, x, y, 19 if word != "THE REST" else 30, .98, middle=True)
    pie.line([(1840, 744), (1828, 800), (1796, 846)], 3, .9, 1)
    note(case, "pieces", ["WHAT THE", "BARTENDER", "KNOWS"], 1370, 738, 24)
    paint(case, "small front", Polygon(front2).difference(box(596, 988, 764, 1066)).buffer(-3), 30, .02, 9)
    note(case, "lamp", ["3 IS FOR SHOW. SO IS 4.", "5 IS A LAMP."], 1172, 864, 21)
    aside(case, "gin", ["IT IS GIN."], 1356, 897, 19)
    num = case.piece("numbers", "hit", 60, 860, 460, 60)
    for k in range(5):
        num.label(str(k + 1), on_top[k][1][0], 884, 24, 1., middle=True)
    slip(case, "just", ["YOU CLAIM", "TO BE", "JUST SINGING."], 1200, 938, 23, -.02)
    paint(case, "rest", slice_(-.25, 4.38).buffer(-3), 44, .5, 13)
    paint(case, "bottle 4", on_top[1][0].buffer(-3).intersection(box(0, 708, 1920, 1080)), 30, 1.5, 9, -.7)
    slip(case, "nod", ["NODDED AT SOMEBODY", "BEHIND ME. THERE WAS", "NOBODY BEHIND ME."], 66, 938, 20, .015)
    ring = case.piece("ring", "stamp", 560, 960, 260, 120)
    ring.ring((680, 1036), 100, 42, 4.6, .95, 2.05, 0, 2)
    statement(case, 1, ["THE BARTENDER KNOWS", "EVERYTHING."], "EVERYTHING.", "MY NAME.", "* I NEVER GAVE IT. (IT IS ON MY COAT.)", "YOU GAVE IT TWICE.", None, 200, 250)
    statement(case, 2, ["THERE IS A DOOR", "BEHIND THE PEANUTS."], "DOOR", "WALL", "* IT IS A VERY QUIET WALL.", "DO NOT LEAN ON IT.", "I LEANED ON IT.", 520, 270)
    case.rings = [(452, 812, 62, 54), (852, 808, 58, 56), (270, 782, 48, 88), (1728, 787, 76, 28), (270, 896, 30, 26), (1088, 792, 56, 80), (1690, 962, 92, 34), (676, 928, 260, 50)]
    case.arrows = [[(590, 1016), (640, 936), (736, 958)], [(1560, 870), (1500, 850), (1480, 834)], [(690, 906), (724, 944), (694, 984)], [(160, 756), (200, 726), (246, 752)]]
    case.lines = [[(745, 780), (900, 660), (1100, 600), (1000, 400), (640, 460), (300, 640), (90, 520), (200, 260), (560, 180), (980, 240), (1400, 160), (1780, 320), (1640, 620), (1500, 840), (1240, 1040), (980, 1040), (700, 1000)],
                  [(60, 1040), (300, 1010), (400, 860), (560, 640), (820, 560), (1160, 500), (1440, 620), (1700, 480), (1800, 240), (1500, 190), (1180, 300), (760, 200), (420, 360), (160, 420)],
                  [(1700, 900), (1560, 700), (1240, 640), (1040, 470), (1200, 220), (1620, 260), (1760, 500), (1380, 520), (980, 640), (620, 420), (260, 200), (120, 600), (420, 700), (700, 860)]]


def statement(case, n, rows, wrong, right, foot, reply, third=None, x=150, y=250, size=54):
    """What the narrator writes when nobody sings: a sentence, a word painted over, a better word, a footnote,
    and what others have to say about it."""
    wide = max(measure(r, size) for r in rows) * 1.05
    it = case.piece(f"say {n}", "say", x - 20, y - 24, int(wide + 90), int(len(rows) * 1.7 * size + 40))
    spot = None
    for k, row in enumerate(rows):
        write(it, row, x + it.hand.near(3), y + k * 1.7 * size, size, size * .115, .95, rush=1.7)
        if wrong in row:
            lead = row[:row.index(wrong)]
            spot = x + measure(lead + "I", size) - measure("I", size), y + k * 1.7 * size, measure(wrong, size)
    sx, sy, sw = spot
    blot = case.piece(f"blot {n}", "blot", int(sx - 30), int(sy - 26), int(max(sw, measure(right, size)) + 62), int(size + 52))
    blot.flat(box(sx - 12, sy - 11, sx + max(sw, measure(right, size)) + 14, sy + size + 12), 24, .03, 5)
    word = case.piece(f"word {n}", "word", int(sx - 26), int(sy - 24), int(measure(right, size) + 60), int(size + 50))
    write(word, right, sx + 2, sy + 2, size, size * .125, 1., rush=1.4)
    f = case.piece(f"foot {n}", "foot", x - 10, y + int(len(rows) * 1.7 * size) + 26, int(measure(foot, 30) + 60), 62)
    write(f, foot, x + 8, y + len(rows) * 1.7 * size + 42, 30, 3.2, .85)
    aside(case, f"reply {n}", [reply], x + 150, y + len(rows) * 1.7 * size + 102, 34, "foot")
    if third:
        aside(case, f"third {n}", [third], x + 480, y + len(rows) * 1.7 * size + 158, 24, "foot", True)
