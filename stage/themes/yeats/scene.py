"""Draws the strand twice: cut in wood, and laid on with a knife. A window is 864 high here, so a strip of 3072
is as wide as one singer's half of the screen. The sky stands still. Sea, people and sand are strips whose ends meet."""
import numpy as np
from PIL import Image, ImageChops, ImageDraw

from horse import curve, limb
from knife import Canvas, noise

HIGH, WIDE = 864, 3072
SKY, SEA, FOLK, SAND = 520, 112, 160, 268
SHARP = 2
rnd = np.random.default_rng(1871)


class Print:
    """Red: ink. Green: the dark tint. Blue: the light tint. Alpha: whatever is not see-through."""

    def __init__(self, wide, high, wrap=False):
        self.size, self.wrap = (wide, high), wrap
        self.plates = [Image.new("L", (wide * SHARP, high * SHARP)) for _ in range(4)]
        self.pens = [ImageDraw.Draw(it) for it in self.plates]

    def shape(self, points, plate, value=255, line=0., rule=0):
        """Plates: 0 ink, 1 dark, 2 light, 3 only solid. `rule` is the plate of the line around it."""
        p = np.asarray(points, float) * SHARP
        for off in ((0, -self.size[0] * SHARP, self.size[0] * SHARP) if self.wrap else (0,)):
            q = [(x + off, y) for x, y in p]
            for n, pen in enumerate(self.pens):
                fill = value if n in (plate, 3) else 0
                if line:
                    # The ink line around it is heavier below.
                    pen.line([(x + 1, y + 2) for x, y in q + q[:2]], fill=255 if n in (rule, 3) else 0, width=int(line * SHARP), joint="curve")
            for n, pen in enumerate(self.pens):
                pen.polygon(q, fill=value if n in (plate, 3) else 0)

    def wedge(self, a, b, wide, plate=0, belly=0., value=255):
        a, b = np.asarray(a, float), np.asarray(b, float)
        d = b - a
        n = np.array([-d[1], d[0]]) / max(np.hypot(*d), 1e-6)
        t = np.linspace(0, 1, 11)[:, None]
        w = wide / 2 * np.sin(np.pi * np.clip(t * .88 + .12, 0, 1)) ** .7
        mid = a + d * t + n * belly * np.sin(np.pi * t)
        self.shape(np.vstack([mid + n * w, (mid - n * w)[::-1]]), plate, value)

    def done(self):
        return Image.merge("RGBA", [it.resize(self.size, Image.LANCZOS) for it in self.plates])


X = lambda x: WIDE / 2 + x * HIGH      # From window heights off the middle to pixels.
Y = lambda y: y * HIGH
RIDGE = [(-1.02, .60), (-.86, .565), (-.74, .515), (-.655, .455), (-.62, .408), (-.585, .396), (-.45, .398), (-.30, .391), (-.12, .396),
         (.08, .390), (.24, .396), (.33, .404), (.37, .428), (.46, .452), (.60, .470), (.74, .505), (.92, .53), (1.1, .56), (1.3, .60)]
CLIFF = curve([(X(x), Y(y)) for x, y in RIDGE], False)


def sky_in_wood():
    p = Print(WIDE, SKY)
    # Light on the horizon, cut in long wedges that thin out upward. They stay below the ridge, where the words are.
    for n in range(130):
        u = rnd.random() ** 1.5
        y = Y(.587 - .12 * u)
        x = X(rnd.uniform(-1.85, 1.85))
        long = rnd.uniform(90, 330) * (1 - .4 * u)
        p.wedge((x, y), (x + long * rnd.choice([-1, 1]), y + rnd.normal(0, 1.5)), 6.5 * (1 - u) + 1.5, 2, 0, int(235 - 120 * u))
    # Banks of cloud, engraved: long lens shapes that lie close, in the dark tint only.
    for cx, cy, w, rows in [(-.50, .10, .95, 5), (.66, .19, .80, 4), (-1.46, .20, .75, 5), (1.5, .08, .7, 4), (.02, .30, .6, 3)]:
        for n in range(rows):
            u = (n - rows / 2) / rows
            x, long = X(cx + .22 * u + rnd.uniform(-.05, .05)), HIGH * w * (1 - 1.1 * abs(u)) * rnd.uniform(.85, 1.1)
            y = Y(cy) + 19 * (n - rows / 2)
            p.wedge((x - long / 2, y), (x + long / 2, y + rnd.uniform(-3, 3)), rnd.uniform(10, 17), 1, rnd.uniform(-4, 1))
            p.wedge((x + long * .1, y + 11), (x + long * .62, y + 12), 4, 1)
    # Ben Bulben's kind of mountain: a table with a steep prow, and gullies down its side.
    far = curve([(X(x), Y(y)) for x, y in [(.75, .60), (.98, .535), (1.12, .50), (1.24, .478), (1.35, .50), (1.52, .54), (1.8, .57), (1.85, .60)]], False)
    p.shape(np.vstack([far, [(X(1.85), SKY + 9), (X(.75), SKY + 9)]]), 1, 170, 3)
    p.shape(np.vstack([CLIFF, [(X(1.3), SKY + 9), (X(-1.02), SKY + 9)]]), 1, 135, 3, 1)
    for n in range(54):
        x = X(-.60 + .98 * (n + rnd.uniform(-.3, .3)) / 54)
        y = np.interp(x, CLIFF[:, 0], CLIFF[:, 1])
        long = rnd.uniform(26, 62) * (1.25 if n % 5 == 0 else 1)
        p.wedge((x, y + 3), (x + rnd.uniform(-10, 16), y + long), rnd.uniform(5, 11), 1, rnd.normal(0, 3), 235)
    for n in range(60):       # Its foot slopes out to both sides.
        x = X(rnd.uniform(-.85, 1.05))
        y = np.interp(x, CLIFF[:, 0], CLIFF[:, 1])
        y = y + (Y(.597) - y) * rnd.uniform(.45, .95)
        away = np.sign(x - X(-.12))
        p.wedge((x, y), (x + away * rnd.uniform(40, 120), y + rnd.uniform(5, 17)), rnd.uniform(2, 4.5), 1)
    # A round tower and a gable on a headland, for the wide windows.
    p.shape(curve([(X(x), Y(y)) for x, y in [(-1.9, .555), (-1.62, .535), (-1.4, .54), (-1.2, .565), (-1.02, .60), (-1.9, .62)]]), 1, 255, 4)
    a, y = X(-1.47), Y(.541)
    p.shape([(a - 14, y), (a - 10, y - 116), (a + 10, y - 116), (a + 14, y)], 2, 255, 4)
    p.shape([(a - 13, y - 115), (a, y - 142), (a + 13, y - 115)], 0)
    for n in range(8):
        p.wedge((a + 12, y - 8 - 13 * n), (a - 2, y - 11 - 13 * n), 4)
    p.shape([(a - 3, y - 98), (a + 3, y - 98), (a + 3, y - 84), (a - 3, y - 84)], 0)
    g = a + 62
    p.shape([(g - 24, y + 4), (g - 24, y - 34), (g, y - 60), (g + 24, y - 32), (g + 24, y + 4)], 2, 255, 4)
    p.shape(curve([(g - 7, y - 10), (g - 7, y - 28), (g, y - 38), (g + 7, y - 28), (g + 7, y - 10)]), 0)
    for n in range(4):
        p.wedge((g + 23, y - 2 - 9 * n), (g + 10, y - 5 - 9 * n), 4)
    # A hooker under sail.
    s, y = X(1.38), Y(.594)
    p.shape([(s - 44, y - 13), (s + 48, y - 17), (s + 34, y + 9), (s - 34, y + 9)], 0)
    p.shape([(s - 4, y - 20), (s - 1, y - 108), (s - 52, y - 88), (s - 60, y - 20)], 2, 255, 4)
    p.shape([(s + 5, y - 20), (s + 3, y - 102), (s + 62, y - 22)], 2, 255, 4)
    for n in range(4):
        p.wedge((s - 10, y - 26 - 17 * n), (s - 42, y - 24 - 17 * n), 3.5)
    return p.done().convert("RGB")


def _ground(c, tone_at, when, wide):
    """Slabs side by side, so that no canvas is left bare."""
    for y in np.arange(0, c.high + wide, wide * .55):
        for x in np.arange(0, c.wide + 120, 120):
            c.slab((x - 130, y + rnd.uniform(-4, 4)), (x + 130, y + rnd.uniform(-4, 4)), wide, tone_at(x, y), 0, 0, 1.2, int(rnd.integers(1 << 30)), when(x, y), .05)


def sky_in_paint():
    c = Canvas(WIDE, SKY, .42, 21)
    sun = np.array([X(.78), Y(.565)])

    def tone_at(x, y):
        far = np.hypot((x - sun[0]) / 800, (y - sun[1]) / 190)
        side = .5 + .5 * np.sin(x / 330. + 1.2)
        return np.clip(.78 * np.exp(-far * 2.1) + .22 + .09 * side, .16, .93)

    def when(x, y):       # First by the light on the horizon, then outward.
        return np.clip(.10 + .66 * np.hypot((x - sun[0]) / 1500, (y - sun[1]) / 620) + rnd.uniform(0, .17), 0, .93)

    _ground(c, tone_at, when, 62)
    for big, count in ((1., 330), (.62, 420), (.36, 330)):
        for n in range(count):
            x, y = rnd.uniform(-60, WIDE + 60), rnd.uniform(-20, SKY)
            if big < .5:
                y = SKY - (SKY - 250) * rnd.random() ** 1.3    # The small ones stay below the words.
            turn = -.42 + .75 * np.sin(x / 520 + .8) * (1 - y / SKY) + rnd.normal(0, .16)
            if y > 400:
                turn *= .25
            long = rnd.uniform(200, 400) * big
            d = np.array([np.cos(turn), np.sin(turn)]) * long / 2 * rnd.choice([-1, 1])
            # Behind the words there is only the mic's own color, in slabs that hardly differ.
            accent = rnd.choice([-.7, -.5, .5, .8]) if rnd.random() < .34 * np.clip((y - 440) / 50, 0, 1) else rnd.choice([0, 0, -.16, .14])
            c.slab((x, y) - d, (x, y) + d, rnd.uniform(56, 96) * big, tone_at(x, y) + rnd.normal(0, .022 + .05 * np.clip((y - 440) / 50, 0, 1)), accent, rnd.normal(0, .06), rnd.uniform(.72, 1.),
                   int(rnd.integers(1 << 30)), when(x, y), .05)
    # The mountain goes in over the sky, dark and cool, hardly darker than the sky: the words lie across its ridge.
    for n in range(150):
        x = X(-.98 + 2.2 * n / 150)
        top = np.interp(x, CLIFF[:, 0], CLIFF[:, 1])
        for y in np.arange(top + 15, SKY + 20, 22):
            c.slab((x - 60, y + 2), (x + 60, y), 34, .17 + .02 * rnd.random(), -.1, 0, 1., int(rnd.integers(1 << 30)), .05 + .08 * rnd.random(), .05)
    for n in range(260):
        x = X(rnd.uniform(-1.0, 1.28))
        top = np.interp(x, CLIFF[:, 0], CLIFF[:, 1])
        y = top + (SKY + 6 - top) * rnd.random() ** .9
        steep = np.clip(1 - (y - top) / 60, 0, 1) * (X(-.66) < x < X(.4))
        turn = (np.pi / 2 - .25) * steep + rnd.normal(0, .14) + (.35 if x > X(.3) else (-.45 if x < X(-.6) else 0)) * (1 - steep)
        long = rnd.uniform(44, 90) if steep > .4 else rnd.uniform(80, 170)
        d = np.array([np.cos(turn), np.sin(turn)]) * long / 2
        y = max(y, top + abs(d[1]) + 5)
        c.slab((x, y) - d, (x, y) + d, rnd.uniform(16, 36), .145 + .075 * rnd.random() + .03 * (x > X(.3)), rnd.choice([0, 0, 0, -.16, -.22]), rnd.normal(0, .08), rnd.uniform(.7, 1.),
               int(rnd.integers(1 << 30)), .06 + .34 * rnd.random(), .05)
    # Tower, gable and sail in a few strokes.
    a, y = X(-1.47), Y(.545)
    c.slab((a - 200, y + 24), (a + 330, y + 26), 60, .2, -.5, 0, 1., 5, .1, .05)
    c.slab((a, y), (a, y - 128), 26, .74, .3, 0, 1., 6, .3, .05)
    c.slab((a + 8, y), (a + 7, y - 120), 9, .2, -.6, 0, 1., 7, .33, .05)
    c.slab((a + 62, y), (a + 62, y - 50), 44, .6, 0, 0, .9, 8, .34, .05)
    c.slab((a + 40, y - 40), (a + 92, y - 28), 12, .16, 1, 0, .9, 9, .36, .05)
    s, y = X(1.38), Y(.594)
    c.slab((s - 50, y), (s + 50, y - 4), 22, .08, 0, .1, 1., 11, .2, .05)
    c.slab((s - 26, y - 18), (s - 22, y - 104), 46, .5, .9, .1, 1., 12, .3, .05)
    c.slab((s + 8, y - 96), (s + 48, y - 22), 26, .85, .4, .1, 1., 13, .34, .05)
    return c.picture(2.4, c.order)


def sea_in_wood():
    p = Print(WIDE, SEA, True)
    p.shape([(-9, 0), (WIDE + 9, 0), (WIDE + 9, SEA), (-9, SEA)], 1, 255)
    for row, y in enumerate((12, 25, 41, 60, 82, 103)):
        size = 1 + row * .42
        count = int(34 / size)
        for n in range(count):
            x = WIDE * (n + .5 * (row % 2) + rnd.uniform(-.12, .12)) / count
            w = WIDE / count * rnd.uniform(.7, .95)
            crest = [(x - w / 2, y + 2), (x - w * .2, y - 3 * size), (x + w * .14, y - 6.5 * size), (x + w * .30, y - 3 * size), (x + w * .5, y + 2)]
            low = [(x + w * .24, y + 1.0 * size), (x, y + 1.5 * size), (x - w * .28, y + 1.6 * size)]
            p.shape(curve(crest + low), 2, 255, 1.6 + .3 * row)
            p.wedge((x - w * .3, y + 4 * size), (x + w * .42, y + 4.4 * size), 2.2 * size)
    return p.done().convert("RGB")


def sea_in_paint():
    c = Canvas(WIDE, SEA, .3, 31, True)
    _ground(c, lambda x, y: .28, lambda x, y: .05 + .3 * rnd.random(), 20)
    for n in range(620):
        y = rnd.uniform(-2, SEA + 4)
        near = .4 + y / SEA
        x = rnd.uniform(0, WIDE)
        long = rnd.uniform(50, 130) * near
        white = rnd.random() < .26
        c.slab((x, y), (x + long, y + rnd.normal(0, 3)), rnd.uniform(8, 17) * near, rnd.uniform(.78, .95) if white else rnd.uniform(.16, .5), rnd.choice([0, .3]) if white else rnd.choice([0, 0, -.8, -.5, .4]),
               rnd.normal(.06, .05), rnd.uniform(.6, 1.), int(rnd.integers(1 << 30)), .05 + .4 * rnd.random(), .05)
    return c.picture(2.4, c.order)


def sand_in_wood():
    """Wet sand: the light tint is water that shines, and ink ripples run along it."""
    p = Print(WIDE, SAND, True)
    for n in range(70):
        y = SAND * rnd.random() ** .8
        near = .35 + .9 * y / SAND
        x, w, h = rnd.uniform(0, WIDE), rnd.uniform(120, 330) * near, rnd.uniform(5, 13) * near
        t = np.linspace(0, 2 * np.pi, 14, endpoint=False)
        ring = 1 + .22 * np.sin(3 * t + rnd.random() * 6)
        p.shape(curve(np.stack([x + np.cos(t) * w / 2 * ring, y + np.sin(t) * h / 2 * ring], 1)), 2 if n % 3 else 1, 255)
    for n in range(330):
        y = SAND * (.02 + .98 * rnd.random() ** .8)
        near = .35 + .9 * y / SAND
        x, long = rnd.uniform(0, WIDE), rnd.uniform(40, 190) * near
        p.wedge((x, y), (x + long * rnd.choice([-1, 1]), y + rnd.normal(0, 2)), rnd.uniform(2, 5.2) * near, 0, rnd.normal(0, 2.5))
    for n in range(26):       # Shells and stones.
        y = SAND * rnd.uniform(.3, 1)
        x, r = rnd.uniform(0, WIDE), 4 + 6 * y / SAND
        p.shape(curve([(x - r, y), (x, y - r * .7), (x + r, y), (x, y + r * .4)]), 2, 255, 2)
        p.wedge((x + r * 1.3, y + 3), (x + r * 4, y + 3), 3)
    return p.done().convert("RGB")


def sand_in_paint():
    c = Canvas(WIDE, SAND, .6, 41, True)
    _ground(c, lambda x, y: .42, lambda x, y: .05 + .4 * rnd.random(), 34)
    pools = noise((SAND, WIDE), (11, 120), 8, True)       # Where water stands it is pale, and the rest is wet sand.
    for size, count in ((1., 520), (.5, 420), (.27, 260)):
        for n in range(count):
            y = SAND * rnd.random() ** .85
            near = .4 + .9 * y / SAND
            x, long = rnd.uniform(0, WIDE), rnd.uniform(130, 330) * near * (.35 + .65 * size)
            wet = pools[min(SAND - 1, int(y)), int(x)]
            tone = .30 + .62 * np.clip((wet - .3) * 1.7, 0, 1) + rnd.normal(0, .05)
            accent = rnd.choice([.55, .9, -.6, -.9]) if rnd.random() < (.10 if size > .4 else .5) else 0.
            c.slab((x, y), (x + long, y + rnd.normal(0, 7) * near), rnd.uniform(26, 52) * near * size, tone, accent, rnd.normal(0, .06), rnd.uniform(.6, 1.), int(rnd.integers(1 << 30)), .04 + .5 * rnd.random(), .05)
    return c.picture(2.6, c.order)


# --- The people. Every one is a few shapes on a bank, seen from the course.

# Points around the feet at 0,0, about 74 high.
KINDS = {
    "cap": [("dark", [(-12, 0), (-13, -34), (-15, -52), (-6, -58), (7, -58), (14, -50), (12, -30), (13, 0)]), ("face", [(-6, -58), (-7, -68), (0, -73), (7, -68), (6, -59)]), ("ink", [(-9, -67), (-6, -75), (5, -76), (9, -70), (15, -67), (0, -68)]), ("ink", [(-2, 0), (0, -28), (3, 0)])],
    "shawl": [("dark", [(-15, 0), (-11, -30), (11, -30), (16, 0)]), ("light", [(-14, -24), (-14, -48), (-8, -66), (0, -72), (8, -66), (13, -46), (13, -24), (0, -18)]), ("face", [(-4, -57), (-4, -65), (1, -67), (5, -63), (4, -56)])],
    "wave": [("ink", [(-11, 0), (-12, -34), (-13, -52), (-6, -58), (6, -58), (12, -52), (11, -30), (11, 0)]), ("ink", [(7, -55), (20, -80), (26, -78), (13, -48)]), ("face", [(-6, -58), (-7, -69), (0, -73), (7, -69), (6, -58)]), ("dark", [(12, -84), (34, -88), (34, -83), (27, -81), (26, -92), (18, -91), (17, -81)])],
    "hat": [("light", [(-13, 0), (-14, -34), (-15, -52), (-6, -58), (7, -58), (15, -50), (13, -30), (13, 0)]), ("face", [(-6, -58), (-7, -68), (0, -71), (7, -68), (6, -59)]), ("ink", [(-13, -67), (-7, -69), (-6, -79), (6, -79), (7, -69), (13, -67), (0, -65)]), ("ink", [(-2, 0), (0, -26), (3, 0)])],
}


def crowd():
    """Who stands where: [x, kind, size]. They come in knots, with room for the sea between."""
    out = []
    for knot, many in ((150, 5), (520, 3), (905, 6), (1330, 4), (1700, 6), (2120, 3), (2490, 6), (2860, 4)):
        for n in range(many):
            out.append((knot + (n - many / 2) * 31 + rnd.uniform(-5, 5), ["cap", "shawl", "hat", "wave", "cap", "shawl"][int(rnd.integers(6))], rnd.uniform(.86, 1.06)))
    return out


PEOPLE = crowd()
TENTS = [(330, 1.), (1120, .86), (1930, 1.08), (2690, .92)]
POLES = [(60, 0), (440, 1), (720, 0), (1010, 1), (1235, 0), (1550, 1), (1830, 0), (2060, 1), (2330, 0), (2590, 1), (2960, 0)]
BANK = FOLK - 20


def folk_in_wood():
    p = Print(WIDE, FOLK, True)
    for x, kind in POLES:
        p.shape([(x - 1.6, BANK + 4), (x - 1.6, BANK - 124), (x + 1.6, BANK - 124), (x + 1.6, BANK + 4)], 0)
        p.shape(curve([(x + 1, BANK - 123), (x + 20, BANK - 128), (x + 46, BANK - 116), (x + 22, BANK - 108), (x + 1, BANK - 104)]), 2 if kind else 1, 255, 3)
    for x, s in TENTS:
        w, h = 78 * s, 66 * s
        p.shape([(x - w, BANK + 4), (x - w * .92, BANK - h), (x + w * .92, BANK - h), (x + w, BANK + 4)], 2, 255, 4)
        for n in range(4):
            a = x - w * .9 + w * 1.8 * (n + .12) / 4
            p.shape([(a, BANK + 3), (a, BANK - h), (a + w * .22, BANK - h), (a + w * .22, BANK + 3)], 1)
        p.shape([(x - w * 1.08, BANK - h + 4), (x - w * .5, BANK - h - 42 * s), (x + w * .5, BANK - h - 42 * s), (x + w * 1.08, BANK - h + 4)], 2, 255, 4)
        for n in range(8):
            a = x - w * .95 + w * 1.9 * n / 7.5
            p.wedge((a, BANK - h + 3), (x + (a - x) * .55, BANK - h - 36 * s), 5, 1)
        p.shape([(x - w * .16, BANK + 4), (x - w * .1, BANK - h * .7), (x + w * .1, BANK - h * .7), (x + w * .16, BANK + 4)], 0)
    for x, kind, s in PEOPLE:
        flip = 1 if int(x) % 2 else -1
        for what, shape in KINDS[kind]:
            at = curve([(x + flip * a * s, BANK + 3 + b * s) for a, b in shape], True, 3)
            p.shape(at, {"dark": 1, "light": 2, "face": 2, "ink": 0}[what], 255, 0 if what == "ink" else 2.6)
        p.wedge((x + 8 * s, BANK - 48 * s), (x + 9 * s, BANK - 6), 4)
    top = [(x, BANK - 1.5 - 3 * np.sin(x / WIDE * 2 * np.pi * 7) - 2 * np.sin(x / WIDE * 2 * np.pi * 19)) for x in np.linspace(0, WIDE, 120)]
    p.shape(top + [(WIDE, FOLK + 9), (0, FOLK + 9)], 1, 255, 3)
    for n in range(190):      # Marram grass.
        x = rnd.uniform(0, WIDE)
        p.wedge((x, BANK + 6), (x + rnd.uniform(-14, 9), BANK - rnd.uniform(6, 17)), 3.4)
    for n in range(80):
        x, y = rnd.uniform(0, WIDE), BANK + rnd.uniform(5, 18)
        p.wedge((x, y), (x + rnd.uniform(30, 90), y + 1), 3, 0 if n % 3 else 2)
    return p.done()


def folk_in_paint(wood):
    c = Canvas(WIDE, FOLK, .3, 51, True)
    ink, dark, light, whole = np.moveaxis(np.asarray(wood).astype("f4") / 255, 2, 0)
    c.ground(whole, .3 + .5 * dark + 1.6 * light - .2 * ink, -.5 * dark)
    c.warp(2.4, 13, 14)
    put = lambda a, b, wide, tone, accent=0., bow=0., load=.95: c.slab(a, b, wide, tone, accent, bow, load, int(rnd.integers(1 << 30)))
    for x, kind in POLES:
        put((x, BANK + 4), (x + 1, BANK - 126), 4.5, .1)
        put((x, BANK - 116), (x + 50, BANK - 114 + rnd.uniform(-6, 6)), 17, .55, 1 if kind else -.9, .1)
    for x, s in TENTS:
        w, h = 78 * s, 66 * s
        for n in range(6):
            a = x + w * (n - 2.5) / 2.9
            put((a, BANK - h), (a + 2, BANK + 6), w * .36, [.6, .5, .66, .5, .58, .3][n], [.3, .9, 0, .9, 0, -.8][n])
        for n in range(5):
            a = (n - 2) / 2
            put((x + a * w * .5, BANK - h - 40 * s), (x + a * w * 1.05, BANK - h + 5), w * .42, [.72, .5, .74, .5, .34][n], [.3, .9, 0, .8, -.7][n], .06)
        put((x, BANK - h * .7), (x + 1, BANK + 4), w * .24, .06)
    for x, kind, s in PEOPLE:      # Their shape is there already. This is their Sunday best, and light on their faces.
        flip = 1 if int(x) % 2 else -1
        tone, accent = {"cap": (.3, -.7), "shawl": (.55, .9), "wave": (.12, 0.), "hat": (.8, .2)}[kind]
        put((x - 3 * s, BANK - 54 * s), (x + rnd.uniform(-6, 2), BANK - rnd.uniform(0, 22)), rnd.uniform(11, 21) * s, tone, accent)
        put((x + 8 * s, BANK - 44 * s), (x + 9 * s, BANK), 6 * s, .07, 0, 0, .7)
        put((x - 4, BANK - 62 * s), (x + 5, BANK - 63 * s), 9 * s, .88, .35)
        if kind == "wave":
            put((x + flip * 16, BANK - 87), (x + flip * 34, BANK - 87), 9, .4, -.9)
    for n in range(230):
        x, y = rnd.uniform(0, WIDE), BANK + rnd.uniform(4, 18)
        put((x, y), (x + rnd.uniform(40, 100), y + rnd.normal(0, 2)), rnd.uniform(9, 16), rnd.uniform(.2, .75), rnd.choice([0, 0, .5, -.6]))
    for n in range(120):
        x = rnd.uniform(0, WIDE)
        put((x, BANK + 6), (x + rnd.uniform(-10, 6), BANK - rnd.uniform(5, 15)), 4, rnd.uniform(.1, .6), rnd.choice([0, .5]), 0, .8)
    return c.picture(2.4)


DABS, DAB = 8, (512, 128)


def dabs():
    """Eight loads of paint, slapped on, and one drop. Blue is how far along the stroke, so that it can be drawn from end to end."""
    out = Image.new("RGBA", (DAB[0], DAB[1] * (DABS + 1)))
    for n in range(DABS):
        c = Canvas(*DAB, .5, 60 + n)
        mid = DAB[1] / 2
        bow = rnd.uniform(.05, .13) * rnd.choice([-1, 1])
        for k in range(4):
            y = mid + (k - 1.5) * 14 + bow * 105 + rnd.uniform(-4, 4)
            c.slab((22 + rnd.uniform(0, 70), y), (DAB[0] - 22 - rnd.uniform(0, 110), y + rnd.uniform(-9, 9)), rnd.uniform(24, 40), .5 + .15 * (1.5 - k), 0, bow + rnd.uniform(-.02, .02), rnd.uniform(.75, 1.), int(rnd.integers(1 << 30)))
        c.accent[:] = np.linspace(-1, 1, DAB[0])[None, :]
        out.paste(c.picture(3.2), (0, n * DAB[1]))
    y, x = np.mgrid[:DAB[1], :DAB[0]]
    u, v = (x - 40) / (DAB[0] - 80), (y - DAB[1] / 2) / (DAB[1] / 2 - 8)
    fat = np.sqrt(np.clip(u, 0, 1)) * np.sqrt(np.clip(1 - u ** 4, 0, 1))      # Thin behind, round in front.
    drop = Canvas(*DAB, .75, 60)
    drop.tone -= .45 * np.clip(v / np.maximum(fat, .05), 0, 1) ** 2
    drop.accent[:] = -1
    drop.cover = np.clip((fat - np.abs(v)) * 20, 0, 1)
    out.paste(drop.picture(0), (0, DABS * DAB[1]))
    return out
