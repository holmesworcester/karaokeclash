"""Draws the horse and rider twice from the same joints: cut in wood, and laid on with a knife."""
import numpy as np
from PIL import Image, ImageChops, ImageDraw
from scipy.ndimage import gaussian_filter

import pose
from knife import Canvas

CELL = (448, 344)
ORIGIN = np.array([-8., 58.])     # What the top left corner of a cell shows, in the units of the pose.
SCALE = CELL[0] / 500
SHARP = 3                         # Ink is drawn this much larger and then reduced.


def curve(points, closed=True, steps=8):
    p = np.asarray(points, float)
    n = len(p)
    out = []
    for i in range(n if closed else n - 1):
        a, b, c, d = (p[(i + k) % n] if closed else p[min(max(i + k, 0), n - 1)] for k in (-1, 0, 1, 2))
        t = np.linspace(0, 1, steps, endpoint=False)[:, None]
        out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    if not closed:
        out.append(p[-1:])
    return np.vstack(out)


def limb(points, widths):
    """A bone with flesh on it: the outline of a line that is thick in some places."""
    mid = curve(points, False, 6)
    wide = np.interp(np.linspace(0, len(points) - 1, len(mid)), range(len(points)), widths)
    along = np.gradient(mid, axis=0)
    along /= np.maximum(np.hypot(along[:, 0], along[:, 1]), 1e-6)[:, None]
    side = np.stack([-along[:, 1], along[:, 0]], 1) * wide[:, None]
    return np.vstack([mid + side, (mid - side)[::-1]])


def frame_of(a, b):
    """(along, across) of the line from a to b, as a function to points."""
    x = b - a
    y = np.array([-x[1], x[0]]) / max(np.hypot(*x), 1e-6)
    return lambda u, v: a + x * u + y * v


class Block:
    """One frame cut in wood: ink, coat, silks, and all that is not see-through."""

    def __init__(self):
        size = (CELL[0] * SHARP, CELL[1] * SHARP)
        self.ink, self.coat, self.silk, self.all = (Image.new("L", size) for _ in range(4))
        self.mask = None

    def _at(self, points):
        return [tuple(q) for q in (np.asarray(points, float) - ORIGIN) * SCALE * SHARP]

    def _shape(self, points, grow=0.):
        it = Image.new("L", self.ink.size)
        d = ImageDraw.Draw(it)
        p = self._at(points)
        d.polygon(p, fill=255)
        if grow > 0:
            w = grow * SCALE * SHARP
            d.line(p + p[:2], fill=255, width=max(1, int(2 * w)))
            for x, y in p[::2]:
                d.ellipse([x - w, y - w, x + w, y + w], fill=255)
        return it

    def part(self, points, kind="coat", line=2.6, drop=(.8, 1.3), seed=1):
        """A shape with an ink line, heavier below and to the right, as if lit from the upper left."""
        rough = np.random.default_rng(seed).normal(0, .45, (len(points), 2))
        points = np.asarray(points) + rough
        outer = self._shape(points + np.array(drop), line)
        inner = self._shape(points)
        self.all = ImageChops.lighter(self.all, outer)
        clear = ImageChops.invert(outer)
        self.coat, self.silk = ImageChops.multiply(self.coat, clear), ImageChops.multiply(self.silk, clear)
        self.ink = ImageChops.lighter(self.ink, outer)
        if kind != "ink":
            self.ink = ImageChops.multiply(self.ink, ImageChops.invert(inner))
        if kind == "coat":
            self.coat = ImageChops.lighter(self.coat, inner)
        if kind == "silk":
            self.silk = ImageChops.lighter(self.silk, inner)
        self.mask = inner

    def cut(self, points, ink=True):
        """A mark of the knife inside the last part: more black, or white cut out of the black."""
        it = ImageChops.multiply(self._shape(points), self.mask)
        self.ink = ImageChops.lighter(self.ink, it) if ink else ImageChops.multiply(self.ink, ImageChops.invert(it))

    def gouge(self, a, b, wide, ink=True, belly=0.):
        at = frame_of(np.asarray(a, float), np.asarray(b, float))
        t = np.linspace(0, 1, 9)
        w = wide * np.sin(np.pi * np.clip(t * .82 + .18, 0, 1)) ** .8
        arc = belly * np.sin(np.pi * t)
        self.cut([at(u, c + v) for u, c, v in zip(t, arc, w)] + [at(u, c - v) for u, c, v in zip(t[::-1], arc[::-1], w[::-1])], ink)

    def done(self):
        return Image.merge("RGBA", [it.resize(CELL, Image.LANCZOS) for it in (self.ink, self.coat, self.silk, self.all)])


def trunk(j):
    r, c, w, x = j["rump"], j["croup"], j["wither"], j["chest"]
    return curve([(r + 4, c + 16), (r + 32, c + 2), (r + 66, c - 1), ((r + 66 + x - 112) / 2, (c + w + 12) / 2 + 5), (x - 108, w + 13), (x - 60, w - 1),
                  (x - 22, w + 26), (x - 1, w + 66), (x - 12, w + 98), (x - 48, w + 112), ((x - 48 + r + 88) / 2, (w + c) / 2 + 101), (r + 88, c + 82), (r + 50, c + 88), (r + 10, c + 74), (r - 1, c + 42)])


def head(j):
    at = frame_of(j["poll"], j["muzzle"])
    long = np.hypot(*(j["muzzle"] - j["poll"])) / 90
    return curve([at(u / 90, v * long) for u, v in [(-3, -5), (20, -10), (50, -7), (78, -5), (92, 1), (94, 10), (86, 17), (74, 17), (56, 17), (42, 25), (24, 30), (6, 24)]]), at


def neck(j):
    x, w = j["chest"], j["wither"]
    top = frame_of(j["poll"], j["muzzle"])
    crest = (np.array([x - 62, w + 2]) + j["poll"]) / 2 + np.array([-6, -9])
    under = (np.array([x + 2, w + 62]) + top(.12, 26)) / 2 + np.array([-5, -5])
    return curve([(x - 74, w + 2), crest, j["poll"] + np.array([-4, -4]), top(.16, 10), top(.12, 28), under, (x + 1, w + 64), (x - 30, w + 70), (x - 60, w + 40)])


def tail(j, phase, go):
    root = np.array([j["rump"] + 8, j["croup"] + 14])
    back = np.array([-62 - 26 * go, 10 + 92 * (1 - go)])
    if go < .05:
        back = np.array([-16., 122.])
    locks = []
    for k in range(5):
        spread = (k - 2) * (5 + 3 * go)
        mid = []
        for n in range(6):
            u = n / 5
            sway = np.sin(2 * np.pi * (phase - .55 * u - .05 * k)) * (3 + 11 * go) * u
            mid.append(root + back * (u - (0. if go > .05 else .35 * u * (1 - u))) + np.array([spread * u * (1 - go) * .9, spread * u * (.35 + go * .8) + sway - 14 * go * np.sin(np.pi * u)]) + (np.array([-15 * np.sin(np.pi * min(1, u * 1.3)), 0]) if go < .05 else 0))
        locks.append(np.array(mid))
    return locks


def mane(j, phase, go):
    low, high = np.array([j["chest"] - 66, j["wither"] + 1]), j["poll"] + np.array([-2, -5])
    bow = np.array([-7, -10])
    locks = []
    for k in range(8):
        u = (k + .3) / 8
        root = low + (high - low) * u + bow * np.sin(np.pi * u)
        flow = np.sin(2 * np.pi * (phase - k * .09))
        long = 30 - 6 * abs(u - .5)
        blown = np.array([-long * (.55 + .5 * go), long * (.62 - 1.0 * go) + flow * (1.5 + 6 * go)])
        locks.append((root, root + blown * .55 + np.array([0, -4 * go]), root + blown))
    return locks


def rider(j, lean, phase):
    seat = j["seat"] + np.array([0., -2.5 * np.sin(2 * np.pi * phase) * lean])
    shoulder = seat + np.array([14 + 28 * lean, -58 + 12 * lean])
    face = shoulder + np.array([9 + 10 * lean, -24 + 4 * lean])
    hand = np.array([j["chest"] - 48, j["wither"] - 8]) + np.array([5 * lean, -2])
    elbow = (shoulder + hand) / 2 + np.array([-9, 13])
    knee = seat + np.array([36, 32])
    return dict(seat=seat, shoulder=shoulder, face=face, hand=hand, elbow=elbow, knee=knee, foot=seat + np.array([13, 72]))


HIND, FORE = (30, 21, 9.5, 7.2, 5.2), (22, 13, 8.2, 6.2, 5.)


def leg(b, points, widths, far, seed):
    b.part(limb(points, widths), "ink" if far else "coat", 2.2, seed=seed)
    knee, ankle, toe = points[2:]
    if far:
        for n in range(3):
            at = frame_of(points[1], knee)
            b.gouge(at(.25 + .22 * n, -5), at(.5 + .22 * n, 1), 1.5, False)
        at = frame_of(knee, ankle)
        b.gouge(at(.1, -1.5), at(.95, -1), 1.4, False)
    else:
        at = frame_of(points[1], knee)
        for n in range(4):
            b.gouge(at(.12 + .2 * n, 10), at(.34 + .2 * n, 2), 2.0)
        at = frame_of(knee, ankle)
        b.gouge(at(.0, 5), at(1., 2.5), 2.2)
        b.gouge(at(.2, .5), at(.9, 0), .9)
    # The hoof.
    at = frame_of(ankle, toe)
    b.part([at(.42, -5.4), at(1.02, -7), at(1.18, 5.5), at(.62, 6)], "ink", 1.4, seed=seed + 1)


def cut_in_wood(p, phase, lean, go):
    j = pose.joints(p)
    b = Block()
    who = rider(j, lean, phase)
    leg(b, j["hind_b"], HIND, True, 11)
    leg(b, j["fore_b"], FORE, True, 13)
    for k, lock in enumerate(tail(j, phase, go)):
        b.part(limb(lock, [4, 6.5, 7, 6, 4, .8]), "ink", 1.2, seed=20 + k)
        b.gouge(lock[1], lock[4], 1.3, False)
    leg(b, j["hind_a"], HIND, False, 15)
    leg(b, j["fore_a"], FORE, False, 17)
    b.part(trunk(j), "coat", 2.8, seed=30)
    r, c, w, x = j["rump"], j["croup"], j["wither"], j["chest"]
    # The shadow under the belly, with a ragged upper edge.
    for n in range(17):
        u = n / 16
        low = np.array([r + 76 + (x - r - 118) * u, (c + w) / 2 + 113 - 4 * u])
        b.gouge(low + np.array([-13, 4]), low + np.array([10, -25 - 11 * np.sin(n * 2.3)]), 5.2)
    for n in range(7):      # Haunch and shoulder.
        a = .5 + n * .27
        q = np.array([r + 42, c + 40])
        b.gouge(q + 37 * np.array([np.cos(a), np.sin(a)]), q + (22 - n) * np.array([np.cos(a - .42), np.sin(a - .42)]), 1.9)
    for n in range(6):
        q = np.array([x - 66 + 4 * n, w + 34 + 13 * n])
        b.gouge(q, q + np.array([17, 12 - n]), 1.8)
    for n in range(4):      # Ribs.
        q = np.array([x - 104 - 17 * n, w + 48 + n])
        b.gouge(q, q + np.array([-7, 27]), 1.3, belly=3)
    n_ = neck(j)
    b.part(n_, "coat", 2.6, seed=31)
    top, low = j["poll"], np.array([x - 4, w + 62])
    at = frame_of(low, frame_of(top, j["muzzle"])(.12, 24))
    for n in range(8):
        b.gouge(at(.02 + .12 * n, -1), at(.13 + .12 * n, -15 - 5 * np.sin(n * 1.9)), 3.4)
    # No line where the neck grows out of the trunk.
    b.mask = b._shape(n_)
    b.cut([(x - 72, w + 10), (x - 34, w + 12), (x - 12, w + 54), (x - 34, w + 74), (x - 66, w + 46)], False)
    for n in range(3):
        q = np.array([x - 58 + 9 * n, w + 24 + 11 * n])
        b.gouge(q, q + np.array([15, 7]), 1.5)
    shape, at = head(j)
    b.part(shape, "coat", 2.5, seed=33)
    b.gouge(at(.98, 19), at(.36, 17), 3.4)      # Jaw.
    b.gouge(at(.34, 26), at(.1, 13), 3.2, belly=-3)
    b.gouge(at(.48, 6), at(.84, 5), 1.3)
    b.cut(curve([at(.25, -3.5), at(.33, -6), at(.41, -2.5), at(.33, .5)]))   # Eye.
    b.cut(curve([at(.93, 1), at(.99, 2), at(.97, 7), at(.92, 5)]))           # Nostril.
    for away in (4, 0):
        b.part([at(-.04, 5 - away), at(-.26 + .1 * go, -5 - away), at(.1, -8 - away)], "coat" if away == 0 else "ink", 1.8, seed=35)
    for k, (a, m, e) in enumerate(mane(j, phase, go)):
        b.part(limb([a, m, e], [6.4, 4.8, .7]), "ink", 1.1, seed=40 + k)
        b.gouge(a, e, 1.0, False)
    # Bridle and reins.
    d = [at(.62, -7), at(.66, 17)]
    b.mask = Image.new("L", b.ink.size, 255)
    b.gouge(*d, 1.5)
    b.gouge(at(.06, -8), at(.72, 14), 1.4)
    b.part(limb([at(.72, 15), (at(.72, 15) + who["hand"]) / 2 + np.array([0, 9]), who["hand"]], [.9, .9, .9]), "ink", .5, seed=50)
    # Saddle, then whoever sits on it.
    s = who["seat"]
    b.part(curve([s + np.array(q) for q in [(-24, 2), (-10, -1), (12, 2), (26, 5), (24, 22), (10, 26), (-12, 20)]]), "ink", 1.2, seed=51)
    b.part(limb([s + np.array([-2, 0]), who["knee"], who["foot"]], [13, 10, 6]), "paper", 2.2, seed=52)
    at = frame_of(who["knee"], who["foot"])
    b.part([at(.28, -8), at(1.02, -7), at(1.2, -16), at(1.32, -14), at(1.22, 7), at(.28, 9)], "ink", 1.4, seed=53)      # Boot.
    b.gouge(at(.4, 3), at(1., 2), 1.4, False)
    at = frame_of(s + np.array([-4, 4]), who["shoulder"])
    flap = 5 * np.sin(2 * np.pi * phase) * go
    back = curve([at(-.06, 11), at(.0, -16), np.array(at(.12, -24 - 20 * go)) + np.array([0, flap]), at(.35, -17), at(.75, -17), at(1.08, -9), at(1.12, 7), at(.8, 16), at(.4, 13)])
    b.part(back, "silk", 2.6, seed=54)
    for n in range(5):
        b.gouge(at(.05 + .19 * n, 15), at(.2 + .19 * n, 1), 2.9)
    for n in range(3):
        b.gouge(at(.16 + .2 * n, -17), at(.3 + .2 * n, -8), 1.5)
    scarf = [who["shoulder"] + np.array([0, -6])]
    for n in range(1, 5):
        u = n / 4
        scarf.append(scarf[0] + np.array([-(18 + 40 * go) * u, (30 * (1 - go) + 2) * u - 9 * go * u + np.sin(2 * np.pi * (phase - .5 * u)) * (1 + 9 * go) * u]))
    b.part(limb(scarf, [4.5, 5, 6, 6.5, 4]), "paper", 2., seed=55)
    b.gouge(scarf[1], scarf[4], 1.2)
    b.part(limb([who["shoulder"] + np.array([1, 3]), who["elbow"], who["hand"]], [9, 7.5, 5]), "silk", 2.3, seed=56)
    b.gouge(who["elbow"] + np.array([-3, 7]), who["hand"] + np.array([-4, 5]), 2.2)
    b.part(curve([who["hand"] + np.array(q) for q in [(-3, -5), (6, -4), (8, 3), (-1, 5)]]), "paper", 1.6, seed=57)
    f = who["face"]
    b.part(curve([f + np.array(q) for q in [(-11, -8), (-4, -14), (7, -12), (10, -4), (16, 2), (10.5, 4), (11, 9), (5, 14), (-5, 12), (-11, 4)]]), "paper", 2.2, seed=58)
    b.gouge(f + np.array([-9, 9]), f + np.array([3, 13]), 3.)
    b.cut(curve([f + np.array(q) for q in [(4, -4), (8, -4.4), (8, -1.8), (4, -1.6)]]))
    b.part(curve([f + np.array(q) for q in [(-14, -3), (-13, -14), (-2, -20), (9, -16), (12, -8), (24, -4), (22, -1), (8, -5), (-4, -5)]]), "silk", 2.2, seed=59)
    b.gouge(f + np.array([-12, -5]), f + np.array([-3, -17]), 2.6)
    return b.done()


# --- And in paint.

def laid_on(p, phase, lean, go, wood):
    """The same horse with a knife: a loose ground in the shape of the woodcut, then slabs that follow the bones."""
    j = pose.joints(p)
    who = rider(j, lean, phase)
    up = 2
    c = Canvas(CELL[0] * up, CELL[1] * up, 0., 5)
    ink, _, silk, whole = np.moveaxis(np.asarray(wood.resize((c.wide, c.high), Image.BICUBIC)).astype("f4") / 255, 2, 0)
    c.ground(whole, 1 - .72 * gaussian_filter(ink, 1.5), gaussian_filter(silk, 1.2))
    fix = lambda q: (np.asarray(q, float) - ORIGIN) * SCALE * up
    pick = np.random.default_rng(77)

    def slab(a, b, wide, tone, accent=0., bow=0., load=.9):
        c.slab(fix(a), fix(b), wide * SCALE * up, tone, accent, bow, load, int(pick.integers(1 << 30)))

    def limb_(points, widths, tones, accent=0.):
        for n in range(len(points) - 1):
            a, b = np.asarray(points[n], float), np.asarray(points[n + 1], float)
            reach = (b - a) * .16
            slab(a - reach, b + reach, (widths[n] + widths[n + 1]) * 1.05, tones[n], accent, pick.normal(0, .05))

    for name, wide in (("hind_b", HIND), ("fore_b", FORE)):
        limb_(j[name], wide, [.16, .14, .10, .08], -.35)
    for k, lock in enumerate(tail(j, phase, go)):
        for n in (0, 2):
            slab(lock[n], lock[n + 3], 9 - n, [.12, .3, .18, .55, .2][k], [-.6, 0, 0, .3, 0][k], pick.normal(0, .1))
    r, cy, w, x = j["rump"], j["croup"], j["wither"], j["chest"]
    box = lambda u, v: np.array([r + 6 + (x - r - 14) * u, (cy + (w - cy) * u) + 6 + (92 + 14 * u) * v])
    for v in (.2, .5, .8):
        slab(box(.04, v), box(.96, v), 30, .5 - .3 * v, -.3 * v, .05, .6)
    for name, wide in (("hind_a", HIND), ("fore_a", FORE)):
        limb_(j[name], wide, [.42, .4, .3, .24])
        for n in range(3):
            a, b = j[name][n + 1:n + 3]
            slab(a + np.array([-4, -2]), b + np.array([-3, 0]), wide[n + 1] * .9, .74, 0, .06, .55)
    for n in range(34):                 # The barrel, lit from the upper left.
        u, v = pick.random(), pick.random() ** 1.1
        lit = .74 - .62 * v + pick.normal(0, .09)
        long = pick.uniform(30, 64)
        a = box(u, v)
        turn = pick.normal(-.12 + .5 * (v - .5), .35)
        d = np.array([np.cos(turn), np.sin(turn)]) * long / 2
        slab(a - d, a + d, pick.uniform(12, 24), lit, pick.choice([0, 0, 0, -.7, .5]) * (v > .45 or n % 5 == 0), pick.normal(0, .12), pick.uniform(.6, 1))
    q = np.array([r + 42, cy + 38])     # Haunch.
    for n in range(6):
        a = 2.5 + n * .5
        slab(q + 33 * np.array([np.cos(a), np.sin(a)]), q + 33 * np.array([np.cos(a + .8), np.sin(a + .8)]), 19, [.5, .72, .88, .8, .55, .34][n], 0, -.16, .85)
    base, top = np.array([x - 34, w + 44]), j["poll"]
    for n in range(9):                  # The neck.
        s = (n / 8 - .5) * 2
        side = np.array([.8, .55]) * s * 22
        slab(base + side * 1.25, top + side * .55 + np.array([2, 10]), 16, .72 - .27 * s - .1 * (n % 2), [-.5, 0, 0][n % 3] if s > .2 else 0, .1, .9)
    at = frame_of(j["poll"], j["muzzle"])
    slab(at(-.02, 10), at(.92, 7), 24, .4, 0, 0, 1.)
    slab(at(.05, 20), at(.5, 18), 13, .26, -.5)
    slab(at(.0, -2), at(.98, 0), 9, .86, .15, 0, .8)
    slab(at(.45, 9), at(.98, 8), 9, .6)
    slab(at(.8, 13), at(1.02, 9), 8, .2, 0)
    slab(at(.27, -1), at(.4, -1), 5, .03, 0, 0, 1.)
    slab(at(.1, 2), at(-.24, -8), 7, .3)
    slab(at(.94, 3), at(1.0, 4), 4, .02, 0, 0, 1.)
    for k, (a, m, e) in enumerate(mane(j, phase, go)):
        slab(a, e + (e - a) * .25, 8, [.14, .3, .1, .82, .2, .12, .6, .16][k], [-.7, 0, 0, .6, 0, -.7, .3, 0][k], .12)
    s = who["seat"]
    slab(s + np.array([-20, 8]), s + np.array([24, 14]), 20, .1, 0, 0, 1.)
    limb_([s, who["knee"]], [12, 9], [.9])
    limb_([who["knee"], who["foot"] + np.array([3, 5])], [7, 6], [.07], 0)
    sh = who["shoulder"]
    flap = np.array([-22 - 30 * go, 2 + 7 * np.sin(2 * np.pi * phase) * go])
    slab(s + np.array([4, 0]), s + flap, 13, .45, 1, .12)
    slab(s + np.array([-2, 4]), sh + np.array([-2, -2]), 30, .46, 1, 0, 1.)
    slab(s + np.array([-10, -4]), sh + np.array([-10, -2]), 12, .72, 1, -.1)
    slab(s + np.array([10, 0]), sh + np.array([9, 4]), 11, .24, 1, .1)
    wave = np.sin(2 * np.pi * phase) * go
    slab(sh + np.array([2, -7]), sh + np.array([-28 - 34 * go, 14 - 20 * go + 9 * wave]), 11, .95, .2, .16 * wave)
    limb_([sh + np.array([0, 4]), who["elbow"], who["hand"]], [9, 7, 5], [.6, .5], 1)
    slab(who["hand"] - 4, who["hand"] + 4, 9, .85, .3)
    f = who["face"]
    slab(f + np.array([-7, 3]), f + np.array([11, 3]), 22, .78, .35, 0, 1.)
    slab(f + np.array([-9, 8]), f + np.array([2, 12]), 9, .3, .2)
    slab(f + np.array([8, 1]), f + np.array([17, 3]), 6, .85, .4)
    slab(f + np.array([3, -3]), f + np.array([8, -3]), 3.5, .05, 0, 0, 1.)
    slab(f + np.array([-14, -7]), f + np.array([10, -12]), 15, .5, 1, -.1, 1.)
    slab(f + np.array([4, -9]), f + np.array([24, -4]), 6, .3, 1, 0, 1.)
    slab(f + np.array([-8, -15]), f + np.array([5, -16]), 6, .85, 1)
    c.warp(3.2, 26, 9)
    return c.picture(2.2).resize(CELL, Image.LANCZOS)
