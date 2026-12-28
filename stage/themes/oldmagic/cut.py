#!/usr/bin/env python3
"""Cuts the wood engravings of this theme. Run it to make them again, or name one: cut.py ship.

Everything is black, and white lines wrap around each form and grow thick toward the light.
The gallop is traced from Eadweard Muybridge's plate of Annie G. (1887). The numbers in HIND and FORE are the
joints of one leg in eight of its sixteen pictures, in hundredths of a picture's width, up from the ground."""
import sys
from math import cos, pi, sin
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = Path(__file__).parent
GAP = 8           # Between pictures, so that small copies do not bleed. The scripts have the same.
FINE = 3          # Drawn this much larger, then made smaller for clean edges.
LIGHT = np.array([.5, -.866])   # The moon stands high on the right.
# Stifle, hock, fetlock, hoof; then elbow, knee, fetlock, hoof.
HIND = [[(41, -25), (34, -18.5), (43, -13.5), (44, -8.5)], [(45, -25), (42.5, -18), (52, -11), (57, -6)],
        [(44, -24), (40.5, -13.5), (48, -3), (50.5, 0)], [(38, -23), (25, -14), (25, -2.5), (28, 0)],
        [(34, -23), (19, -16), (12, -6), (7.5, -4)], [(32, -23), (19, -19.5), (10, -13.5), (4.5, -13)],
        [(35, -23), (22, -23), (23, -12), (18, -9)], [(38, -23), (28, -20), (35, -12), (34, -7)]]
FORE = [[(64, -23.5), (63.5, -10), (56, -11), (51, -14.5)], [(68, -23), (74, -16), (70, -9), (64, -7)],
        [(71, -22.5), (81, -18.5), (82.5, -10.5), (83, -5.5)], [(73, -22), (82, -14), (90, -7.5), (94, -5.5)],
        [(72, -23), (78, -13), (83, -4), (85.5, 0)], [(67, -22.5), (61.5, -12.5), (59, -2.5), (61.5, 0)],
        [(63, -22), (56, -12), (48, -7), (41, -5)], [(61, -21), (57.5, -9), (52, -10.5), (46, -14)]]


def between(keys, at):
    """A smooth pass through keys that come round again."""
    keys = np.array(keys, float)
    n, t = int(at // 1), at % 1
    a, b, c, d = (keys[(n + k) % len(keys)] for k in (-1, 0, 1, 2))
    return .5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3)


def bent(points, steps=9):
    """The same points with a smooth curve through them."""
    p = np.array([points[0], *points, points[-1]], float)
    line = [.5 * (2 * p[k] + (p[k + 1] - p[k - 1]) * t + (2 * p[k - 1] - 5 * p[k] + 4 * p[k + 1] - p[k + 2]) * t * t
                  + (3 * p[k] - p[k - 1] - 3 * p[k + 1] + p[k + 2]) * t ** 3) for k in range(1, len(p) - 2) for t in np.arange(steps) / steps]
    return np.array([*line, p[-1]])


class Block:
    """One picture to cut, in its own units from a point on the ground. `pitch` is from line to line."""
    def __init__(self, wide, high, scale=1., ground=0., left=0., pitch=6.5):
        self.size, self.scale, self.pitch = (wide, high), scale * FINE, pitch / scale
        self.y, self.x = np.mgrid[0:high * FINE, 0:wide * FINE] / self.scale
        self.x, self.y = self.x - left, self.y - (ground or high / scale)
        self.left, self.up = left, ground or high / scale
        self.tone, self.solid = np.zeros(self.x.shape), np.zeros(self.x.shape, bool)

    def put(self, where, mask, tone):
        self.tone[where] = np.where(mask, tone, self.tone[where])
        self.solid[where] |= mask

    def window(self, points, more):
        low = (np.min(points, 0)[:2] - more + (self.left, self.up)) * self.scale
        high = (np.max(points, 0)[:2] + more + (self.left, self.up)) * self.scale
        x0, y0 = np.maximum(low.astype(int), 0)
        x1, y1 = np.maximum(high.astype(int) + 2, 0)
        return slice(y0, y1), slice(x0, x1)

    def limb(self, joints, light=.8, base=.0, bow=.35, vee=0., strands=0, rim=.12, ink=0., smooth=True, pitch=1., melt=0.):
        """Skin over joints (x, y, radius). Lines go round it like hoops, bent by `bow` or folded by `vee`, or run along it
        as `strands`. `light` is how much the moon gives, `base` what is there anyway, `rim` the black around it.
        It comes out of the dark over the first part, `melt`, so that a haunch grows out of a flank."""
        p = bent(joints) if smooth and len(joints) > 2 else np.array(joints, float)
        edge = rim * self.pitch * 2
        where = self.window(p, p[:, 2].max() + edge)
        x, y = self.x[where], self.y[where]
        near = np.full(x.shape, 1e9)
        along, across, face, wide = (np.zeros(x.shape) for _ in range(4))
        gone = 0.
        for a, b in zip(p, p[1:]):
            d = b[:2] - a[:2]
            far = max(np.hypot(*d), 1e-6)
            way = d / far
            u = (x - a[0]) * way[0] + (y - a[1]) * way[1]
            v = -(x - a[0]) * way[1] + (y - a[1]) * way[0]
            t = np.clip(u / far, 0, 1)
            r = np.maximum(a[2] + (b[2] - a[2]) * t, .02)
            sd = np.hypot(u - t * far, v) - r
            hit = sd < near
            near = np.where(hit, sd, near)
            along, across, wide = np.where(hit, gone + np.clip(u, -r, far + r), along), np.where(hit, v / r, across), np.where(hit, r, wide)
            face = np.where(hit, (-way[1] * LIGHT[0] + way[0] * LIGHT[1]) * v / r + .35 * (way @ LIGHT) * (u / far - .5), face)
            gone += far
        lit = np.clip(base + light * face, 0, .82)
        if melt:
            lit *= np.clip(along / gone / melt, 0, 1) ** 1.5
        if strands:
            lines = np.abs((across * strands / 2 + .25) % 1 - .5) * 2 < lit * np.clip(6 * np.minimum(along, gone - along) / gone, 0, 1)
        else:
            lines = np.abs((along / (self.pitch * pitch) + bow * across ** 2 - vee * np.abs(across)) % 1 - .5) * 2 < lit
        tone = np.where(lines & (near < -edge * .5), 1 - ink, ink)
        self.put(where, near < edge, np.where(near < 0, tone, 0.))

    def line(self, joints, tone=1., smooth=True):
        """A plain cut, or with tone 0 a plain dark stroke."""
        p = bent(joints) if smooth and len(joints) > 2 else np.array(joints, float)
        where = self.window(p, p[:, 2].max())
        x, y = self.x[where], self.y[where]
        mask = np.zeros(x.shape, bool)
        for a, b in zip(p, p[1:]):
            d = b[:2] - a[:2]
            t = np.clip(((x - a[0]) * d[0] + (y - a[1]) * d[1]) / max(d @ d, 1e-9), 0, 1)
            mask |= np.hypot(x - a[0] - t * d[0], y - a[1] - t * d[1]) < a[2] + (b[2] - a[2]) * t
        self.put(where, mask, tone)

    def shape(self, points, lines=None, rim=1.):
        """A flat piece. `lines(x, y)` answers where along the lines a place is, and how wide they are there."""
        image = Image.new("1", self.x.shape[::-1])
        ImageDraw.Draw(image).polygon([((x + self.left) * self.scale, (y + self.up) * self.scale) for x, y in points], fill=1)
        mask = np.asarray(image)
        tone = 0.
        if lines:
            at, wide = lines(self.x, self.y)
            tone = np.abs(at % 1 - .5) * 2 < np.clip(wide, 0, .95)
            tone &= ndimage.binary_erosion(mask, iterations=max(1, int(rim * FINE)))
        self.put(np.s_[:, :], mask, tone)

    def done(self):
        w, h = self.size
        a = self.solid.astype(float).reshape(h, FINE, w, FINE).mean((1, 3))
        c = (self.tone * self.solid).reshape(h, FINE, w, FINE).mean((1, 3)) / np.maximum(a, 1e-4)
        return Image.fromarray((np.dstack([c, c, c, a]) * 255 + .5).astype("u1"))


def legs(block, at, near, thin=1., ink=0.):
    """One hind and one fore leg. The hind pair is an eighth of a stride apart, the fore pair nearly a quarter."""
    for keys, late, top in ((HIND, 1., (35, -29.5, 7.2)), (FORE, 1.8, (67.5, -29.5, 6.6))):
        a, b, c, d = between(keys, at - (0 if near else late))
        way = (d - c) / np.hypot(*(d - c))
        joints = [top, (*a, 5. if keys is HIND else 4.2), (*(a * .45 + b * .55), 3.), (*b, 2.4), (*(b * .5 + c * .5), 1.5), (*c, 1.8), (*(c * .4 + d * .6), 1.4)]
        block.limb([(x, y, r * thin) for x, y, r in joints], light=1. if near else .5, base=.02 if near else -.04, ink=ink, melt=.3 if near else 0.)
        long = np.hypot(*(d - c))
        block.limb([(*(c + way * long * .62), 1.5 * thin), (*(c + way * long), 2.2 * thin)], base=.1, light=.5, rim=.25)


def horse(block, at, stag=False):
    swing = sin(2 * pi * (at - 3) / 8)
    nod = 1.6 * swing
    thin = .78 if stag else 1.
    legs(block, at, False, thin)
    if stag:
        block.limb([(29, -35, 2.), (24, -39 + swing, 1.8), (21, -42 + swing, .3)], base=.6)
    else:
        block.limb([(31, -35, 2.4), (22, -38.5 + swing, 4.), (11, -37 - 2 * swing, 4.4), (-1, -30 - 3 * swing, .3)], strands=5, base=.42, light=.4)
    block.limb([(32, -33, 7. * thin), (40, -32, 7.6 * thin), (50, -31.5, 7.6 * thin), (61, -30.5, 9. * thin), (70, -32.5, 8.2 * thin), (75, -34, 5. * thin)], light=.85, base=.05)
    lift = 5 if stag else 0
    block.limb([(68, -35, 7.6 * thin), (76, -41 - lift * .5 + nod * .5, 6. * thin), (84, -47 - lift + nod, 4.4 * thin)], light=.85, base=.05)
    block.limb([(84.6, -48 - lift + nod, 4.5 * thin), (87.6, -45 - lift + nod, 4.3 * thin), (91.6, -39.6 - lift + nod, 2.7 * thin), (94.6, -35.6 - lift + nod, 2.6 * thin), (95.6, -34.2 - lift + nod, 2.2 * thin)], light=.8, base=.1, pitch=.8)
    if not stag:
        for k in range(7):  # The mane.
            x, y = 85.5 - 2.7 * k, -51.4 + 1.75 * k + nod * (1 - k / 7)
            block.limb([(x, y + 2, 1.7), (x - 5, y - 2.4 - swing * .7, 1.5), (x - 12, y - 1.6 + swing, .1)], strands=2, base=.5, light=.2)
    legs(block, at, True, thin)
    for far in (1, 0):
        block.limb([(83 + 1.6 * far, -51 - lift + nod, 1.3), (83.4 + 1.6 * far, -54 - lift + nod, 1.1), (85.4 + 1.6 * far, -57.5 - lift + nod, .1)], base=.4)
    block.line([(88.4, -46.4 - lift + nod, .75), (89.6, -46 - lift + nod, .5)])
    return swing


def antlers(block, x, y, grow):
    for far in (1, 0):
        d = 3.4 * far
        for part in ([(x + d, y, 1.3), (x - 5 + d, y - 6 * grow, 1.25), (x - 7 + 1.3 * d, y - 13 * grow, 1.1), (x - 2 + 1.6 * d, y - 21 * grow, .4)],
                     [(x - 2 + d, y - 3 * grow, 1.), (x + 4 + d, y - 6 * grow, .8), (x + 7 + d, y - 11 * grow, .2)],
                     [(x - 6.4 + d, y - 9 * grow, 1.), (x + d, y - 13 * grow, .8), (x + 3 + d, y - 18 * grow, .2)],
                     [(x - 7 + 1.2 * d, y - 13 * grow, 1.), (x - 11 + d, y - 18 * grow, .7), (x - 11 + d, y - 22 * grow, .2)],
                     [(x - 5.4 + 1.4 * d, y - 17 * grow, .8), (x - 7 + 1.4 * d, y - 22 * grow, .5), (x - 6 + 1.4 * d, y - 25 * grow, .2)]):
            block.limb(part, base=.5 - .3 * far, light=.5, pitch=.5, rim=.2)


def crown(block, at, turn, r):
    c, s = cos(turn), sin(turn)
    points = [(-1.05, .1), (-1.25, -1.1), (-.6, -.5), (0, -1.4), (.6, -.5), (1.25, -1.1), (1.05, .1)]
    block.shape([(at[0] + r * (x * c - y * s), at[1] + r * (x * s + y * c)) for x, y in points], lambda x, y: (x * 0 + .5, x * 0 + .9), rim=1.6)


def rider(at, who):
    block = Block(450, 396, 4.05, 96)
    swing = horse(block, at)
    y = 1.3 * swing
    wave = [sin(2 * pi * (at / 8 - k * .22)) for k in range(4)]
    block.limb([(59, -58 + y, 3.4), (50, -57 + y + wave[0], 6.4), (39, -54 + y + 2.4 * wave[1], 7.4), (27, -55 + y + 3.4 * wave[2], 5.6), (14, -59 + y + 4.5 * wave[3], .3)], strands=6, base=.34, light=.35)
    block.limb([(56, -42 + y * .5, 4.6), (57, -49 + y, 5.2), (60, -57 + y, 4.8)], base=.1)
    block.limb([(56, -42 + y * .5, 4.), (65, -35.5 + y * .3, 3.1), (61.5, -26 + y * .2, 2.), (66, -23.8 + y * .2, 1.4)], base=.12)
    block.line([(66, -48 + y, .35), (90, -41 + 1.6 * swing, .35)])
    if who == "lord":
        block.limb([(60, -56 + y, 2.6), (67, -53 + y, 2.2), (70.5, -61 + y, 1.8)], base=.15)
        block.limb([(66, -64 + y, .8), (72, -62.5 + y, 1.3), (77, -66 + y, 2.), (79, -73 + y, 3.4)], base=.3, pitch=.7)
        antlers(block, 60.5, -67 + y, 1.)
        block.limb([(60, -61 + y, 3.6), (61.5, -64.6 + y, 4.), (66, -63 + y, 2.2)], base=.1)
        block.limb([(63, -60.6 + y, 2.6), (64, -56 + y, 1.8), (62, -51 + y, .2)], strands=3, base=.6)
        return block.done()
    # A knight, in mail and a helm with a guard for the nose. The king has a crown on it and holds up a sword.
    block.limb([(59.6, -60 + y, 3.8), (61, -64 + y, 4.2)], base=.2, pitch=.5)
    if who == "king":
        block.limb([(60, -56 + y, 2.7), (67, -57 + y, 2.2), (71, -65 + y, 1.8)], base=.2)
        block.limb([(70.4, -67 + y, 1.1), (75, -92 + y, .9), (75.8, -96 + y, .1)], base=.9, light=0, smooth=False, strands=1)
        block.line([(67.2, -67 + y, .8), (75, -65.6 + y, .8)], .9)
        block.limb([(62.6, -61 + y, 2.4), (64, -57 + y, 1.6), (62.6, -53 + y, .2)], strands=3, base=.6)
        crown(block, (61, -66 + y), .1, 3.7)
        return block.done()
    block.limb([(58, -65 + y, 3.8), (61.4, -66.4 + y, 3.8), (62, -72 + y, .4)], base=.35, pitch=.6)
    block.line([(65, -66 + y, .5), (65.4, -61.6 + y, .4)], 1.)
    block.shape([(86, -76 + y), (74, -85 + y + wave[1]), (62, -81 + y + 2 * wave[2]), (72, -77 + y + wave[1]), (60, -72 + y + 2 * wave[3]), (80, -69.6 + y)],
                lambda u, v: (v / 2.2 + .12 * u, u * 0 + .55), rim=1.4)
    block.limb([(38, -35 + y, .7), (93, -80 + y, .7)], base=.5, light=0, strands=1)
    block.limb([(91, -78.4 + y, .4), (94, -81 + y, 2.), (101, -86.6 + y, .1)], base=.6, strands=1)
    block.limb([(60, -56 + y, 2.6), (66, -51 + y, 2.1), (69.4, -59 + y, 1.7)], base=.15)
    block.limb([(50, -50 + y, 1.), (52, -44 + y, 6.4), (54, -36 + y, 3.4), (55, -31 + y, .3)], base=.2, light=.7)   # His shield.
    return block.done()


def stag(at):
    block = Block(450, 396, 4.05, 96)
    swing = horse(block, at, True)
    antlers(block, 84, -56 + 1.6 * swing, 1.25)
    return block.done()


def hound(at):
    """A white hound of the old Welsh stories. Its back bends and stretches like a bow."""
    block = Block(432, 224, 4., 50, pitch=7.)
    bend = sin(2 * pi * (at - 2.6) / 8)
    long = 1 + .1 * bend
    def go(p):
        return [(52 + (x - 52) * long, y + (2.4 - 3.6 * abs(x - 50) / 25) * -bend * .9, r) for x, y, r in p]
    look = dict(ink=1., base=.0, light=-.55, rim=.22)
    for near in (False, True):
        if near:
            block.limb(go([(30, -30, 1.7), (20, -33, 1.3), (12, -38 - 2 * bend, 1.), (6, -44 - 2 * bend, .2)]), **look)
            block.limb(go([(29, -30, 3.), (36, -29.5, 5.), (46, -30, 4.4), (58, -27.5, 6.6), (70, -28.5, 6.2)]), **look)
            block.limb(go([(70, -31, 5.), (79, -37, 3.6), (84, -40, 3.6)]), **look)
            block.limb(go([(85, -40, 3.5), (89, -38.5, 2.8), (97, -36, 1.4)]), **look)
        legs(block, at, near, .62, 1.)
    block.limb(go([(84, -41.5, 2.), (77, -44 - bend, 1.9), (71, -42 - 2 * bend, .3)]), strands=2, base=.5, light=0)
    block.line(go([(87.6, -40, .9), (88.4, -40, .9)]), 0.)
    return block.done()


# Each slab: foot x, foot half width, head x, head y, head half width. Uprights first, then what lies on them.
STONES = [[(160, 47, 150, 34, 27)], [(104, 30, 108, 62, 24), (222, 31, 216, 60, 23), "lintel"], [(160, 36, 186, 26, 22)],
          [(150, 62, 158, 70, 40)], [(118, 34, 112, 58, 24), (214, 40, 224, 112, 26)], [(160, 52, 162, 48, 52)]]


def slab(block, seed, foot, w0=0, head=0, top=0, w1=0):
    """A rough stone on its foot, or, with only a box to go by, one that lies on others. Lines wrap around it."""
    x, y, high = block.x + 160, block.y + 240, 240
    dice = np.random.default_rng(seed)
    def rough(t, much):
        return sum(m * np.sin(t * f + p) for m, f, p in zip(much * dice.uniform(.5, 1, 4), (.021, .05, .11, .23), dice.uniform(0, 6, 4)))
    if isinstance(foot, tuple):
        left, top, right, low = foot
        top, low = top + .03 * (x - 160) + rough(x, np.array([2, 1.5, 1, .5])), low + .02 * (x - 160) + rough(x, np.array([2, 1.5, 1, .5]))
        mask = (y > top) & (y < low) & (x > left + rough(y, np.array([4, 3, 2, 1]))) & (x < right + rough(y, np.array([4, 3, 2, 1])))
        light, wrap = (y - top) / (low - top) * .55, x * .55 + y * .4
    else:
        up = np.clip((high - y) / (high - top), 0, 1.1)
        half = w0 + (w1 - w0) * up ** 1.3
        left = foot + (head - foot) * up - half + rough(y, np.array([5, 3, 1.6, .8]))
        right = foot + (head - foot) * up + half + rough(y, np.array([5, 3, 1.6, .8]))
        across = np.clip((x - left) / (right - left), 0, 1)
        mask = (x > left) & (x < right) & (y < high) & (y > top + 16 * np.abs(across - .45) ** 1.6 * 2 + rough(x, np.array([3, 3, 2, 1])))
        light = np.abs(across - .42) ** 1.4 * 2.3 + .14 * np.sin(x * .05 + y * .031 + seed // 10) + .1 * np.sin(y * .07 + x * .02)
        wrap = y + 34 * (across - .5) ** 2 + 3 * np.sin(x * .07 + seed // 10) + 2 * np.sin(y * .043)
    cut = np.abs((wrap / 8.) % 1 - .5) * 2 < np.clip(light * .75 - .07, 0, .78)
    block.put(np.s_[:, :], mask, cut & ndimage.binary_erosion(mask, iterations=2 * FINE))


def stone(kind):
    """Standing stones in deep snow."""
    block = Block(320, 240, 1., 240, 160)
    for n, it in enumerate(STONES[kind]):
        slab(block, kind * 10 + n, *(((66, 36, 256, 68),) if it == "lintel" else it))
    x, y = block.x[0] + 160, block.y + 240
    inside, high = block.solid.copy(), len(block.y)
    deep = ((9 + 4 * np.sin(x * .09 + kind) + 3 * np.sin(x * .21)) * FINE).astype(int)    # Snow on every top.
    above = np.array([np.pad(inside[:, c], (int(d), 0))[:high] for c, d in enumerate(deep)]).T
    block.put(np.s_[:, :], inside & ~above, 1.)
    spread = np.exp(-((x - 160) / 92) ** 4)    # And a drift around the feet.
    block.put(np.s_[:, :], y > 240 - (13 + 6 * np.sin(x * .045 + kind * 2) + 3 * np.sin(x * .11)) * spread, 1.)
    return block.done()


def rook(n):
    """Perched, and seven moments of a wing beat."""
    block = Block(120, 88, 1.2, 40, pitch=5.)
    look = dict(base=.05, light=.75)
    if n == 0:
        block.limb([(50, 0, 1.2), (52, 12, 1.2)], rim=0, light=0)
        block.limb([(55, 0, 1.2), (58, 12, 1.2)], rim=0, light=0)
        block.limb([(26, 13, 1.), (38, 5, 5.), (52, -6, 8.6), (60, -15, 5.6)], strands=5, **look)
        block.limb([(61, -18, 5.6), (67, -17, 3.), (77, -13, .4)], **look)
        block.line([(63.6, -19.4, 1.1), (64, -19.4, 1.1)])
        return block.done()
    up, lag = (cos(2 * pi * (n - 1) / 7 - late) for late in (0, .9))
    wings = []
    for side in (1, -1):
        wrist = (50 + 5 * side, -3 - 19 * up)
        tips = [(24 + 7 * k + 5 * side, -4 - 30 * lag + abs(k - 3) * 1.5 + 5 * k * lag) for k in range(5)]
        wings.append((wrist, tips))
    def wing(wrist, tips, light):
        for tip in [(34, 0), *tips]:
            block.limb([(52, -3, 4.), (*wrist, 4.6), (*tip, .8)], strands=2, base=light, light=.3, rim=.1)
    wing(*wings[0], 0.)
    block.limb([(22, 3, 3.4), (36, 0, 3.4), (50, -2, 6.4), (62, -4, 5.4), (68, -6, 4.)], **look)
    block.limb([(68, -6, 4.2), (73, -5, 2.4), (82, -2.5, .4)], **look)
    wing(*wings[1], .22)
    return block.done()


def blossom():
    """Five petals, each with a notch, and a ring of stamens."""
    block = Block(64, 64, .62, 51, 51)
    for k in range(5):
        a = 2 * pi * k / 5 - pi / 2
        block.line([(8 * cos(a), 8 * sin(a), 6.), (25 * cos(a), 25 * sin(a), 18.)])
    for k in range(5):
        a = 2 * pi * (k + .5) / 5 - pi / 2
        block.line([(10 * cos(a), 10 * sin(a), 1.4), (38 * cos(a), 38 * sin(a), .7)], .5)
    for k in range(10):
        a = 2 * pi * k / 10
        block.line([(0, 0, 1.), (16 * cos(a), 16 * sin(a), 1.)], .35)
        block.line([(17 * cos(a), 17 * sin(a), 3.), (17.1 * cos(a), 17 * sin(a), 3.)], .24)
    return block.done()


def ship():
    """A ship in the mist, with three hooded queens and a lamp."""
    block = Block(460, 460, 1., 396, 230, pitch=7.)
    block.limb([(-6, -40, 5), (-2, -200, 4.6), (4, -372, 3)], base=.2, light=.7)
    for x, y in ((-168, -96), (176, -118)):
        block.line([(4, -366, .9), (x, y, .9)], .55)
    top = [(-122 + 27 * k, -330 - 10 * sin(k / 9 * pi)) for k in range(10)]
    low = [(150 - 27 * k, -118 + 20 * sin(k / 9 * pi)) for k in range(10)]
    lee = [(-122 - 16 * sin(k / 9 * pi) + 24 * k / 9, -330 + 212 * k / 9) for k in range(9, 0, -1)]
    luff = [(121 + 46 * sin(k / 9 * pi) + 29 * k / 9, -330 + 212 * k / 9) for k in range(1, 9)]
    def cloth(x, y):  # Full of wind: it swells to the right, and its seams bend with it.
        v = (y + 330) / 212
        u = (x + 122 - 24 * v) / (243 + 46 * np.sin(np.clip(v, 0, 1) * pi))
        return u * 19 + .5 * np.sin(v * 7), .30 + .62 * np.abs(u - .28) ** .8 + .10 * np.sin(v * 5 + 2)
    block.shape(top + luff + low + lee, cloth, 1.2)
    for v in (.34, .67):  # Reefs.
        block.line([(-134 + 22 * v + 28 * k, -330 + 212 * v + 7 * sin(k / 9.5 * pi), 1.6) for k in range(11)], 0.)
    block.limb([(-136, -326, 3), (0, -338, 4.6), (136, -326, 3)], base=.4)
    for x, h in ((-138, 44), (-112, 52), (-86, 46)):  # The queens.
        block.limb([(x - 3, -66, 17), (x, -66 - h, 12), (x + 2, -84 - h, 9), (x + 6, -92 - h, 6)], strands=5, base=.16, light=.75)
        block.shape([(x + 3, -84 - h), (x + 12, -88 - h), (x + 11, -72 - h), (x + 5, -74 - h)])
    sheer = lambda x: -64 - 118 * np.abs(x / 212) ** 3.2
    deck = [(x, float(sheer(x))) for x in range(-206, 207, 6)]
    keel = [(x, 12 - 176 * abs(x / 214) ** 3.4) for x in range(202, -203, -6)]
    def planks(x, y):
        v = (y - sheer(x)) / (12 - 176 * np.abs(x / 214) ** 3.4 - sheer(x) + 1e-3)
        return v * 6.5, .78 - .75 * v + .16 * np.sin(x * .05) - .3 * (np.abs((x + 14 * np.floor(v * 6.5)) % 74 - 37) > 35.6)
    block.shape(deck + keel, planks, 1.4)
    for side in (-1, 1):  # Both ends curl.
        block.limb([(side * 200, -154, 9), (side * 214, -196, 7.5), (side * 206, -226, 6), (side * 186, -228, 5), (side * 184, -210, 4), (side * 196, -206, 2.4)], base=.22, light=.8)
    for k in range(5):  # Mist.
        y = 4 + 11 * k
        block.line([(x, y + 4 * sin(x * .025 + k * 2.1), 3.4 * max(0, 1 - (x / (225 - 16 * abs(k - 1.5))) ** 2) + .1) for x in range(-216, 217, 18)], 1.)
    return block.done()


def lake():
    """Black ice in a ring of snow, with the hole that the arm comes out of. Then the floes in front of it."""
    back, front = Block(700, 130, 1., 66, 350), Block(700, 130, 1., 66, 350)
    turn = np.linspace(0, 2 * pi, 240)
    rough = 1 + .03 * np.sin(turn * 4 + 1) + .012 * np.sin(turn * 9)
    back.shape([(338 * r * cos(a), 58 * r * sin(a)) for a, r in zip(turn, rough)], lambda x, y: (y / 7 + .1 * np.sin(x * .05), .55 + .4 * np.sin(x * .013 + y * .2)))
    back.shape([(316 * r * cos(a), 47 * r * sin(a) + 1) for a, r in zip(turn, rough)],
               lambda x, y: (y / 6.2 + .14 * np.sin(x * .03), np.clip(.95 * np.hypot(x / 316, y / 47) ** 3 + .28 * np.sin(x * .037 + y * .9) * np.sin(x * .011 + y * .3), 0, .7)))
    back.shape([(96 * r * cos(a), 19 * r * sin(a)) for a, r in zip(turn, 1 + .1 * np.sin(turn * 7))])
    dice = np.random.default_rng(4)
    for k in range(17):
        a = 2 * pi * k / 17 + dice.uniform(-.1, .1)
        x, y, w, h = 104 * cos(a), 21 * sin(a), dice.uniform(18, 34), dice.uniform(6, 15)
        tip = dice.uniform(-8, 8)
        (front if sin(a) > .1 else back).shape([(x - w, y + 3), (x - w * .4 + tip, y - h), (x + w * .5 + tip, y - h * .8), (x + w, y + 2), (x + w * .3, y + 7), (x - w * .5, y + 7)],
            lambda u, v, x=x, y=y, h=h: ((u + v * 1.5) / 6.5, .95 - .06 * np.maximum(v - y + h, 0)), 1.2)
    return [back.done(), front.done()]


def arm():
    """An arm in white cloth that holds up a sword."""
    block = Block(210, 560, 1., 552, 105, pitch=7.)
    block.shape([(-9.5, -300), (-7.5, -528), (0, -550), (7.5, -528), (9.5, -300)], lambda x, y: (x * 0 + .5, np.where(x > 1.6, .95, np.where(x < -1.2, .30, 0.))), .8)
    block.limb([(-40, -291, 5.4), (-20, -297, 5), (0, -299, 6), (20, -297, 5), (40, -291, 5.4)], base=.62, light=.5, pitch=.7)
    block.limb([(0, -296, 7), (0, -232, 7)], base=.3, pitch=.7, smooth=False)
    block.limb([(0, -224, 10), (0, -222, 10)], base=.4, light=.6)
    block.limb([(-3, -150, 15), (-2, -205, 14.5), (-3, -236, 18), (-3, -256, 17)], base=.42, light=.5)   # Wrist and palm.
    for k in range(4):
        y = -282 + 13.5 * k
        block.limb([(-13, y + 5, 5.6), (-2, y - 1, 7), (13, y, 7.6), (19, y + 5, 6.6)], base=.5, light=.55, pitch=.8, rim=.22)
    block.limb([(-20, -236, 7), (-20, -260, 6.2), (-13, -277, 5.8), (1, -284, 5.2)], base=.5, light=.55, pitch=.8, rim=.22)
    block.limb([(0, 40, 52), (-3, -30, 45), (0, -90, 36), (-3, -142, 25), (-3, -172, 22)], strands=9, base=.50, light=.42, rim=.2)   # The sleeve, and its folds.
    for x, y, u, v in ((-30, -150, 20, -128), (-34, -112, 24, -84), (-42, -66, 30, -34)):
        block.line([(x, y, .3), ((x + u) / 2, (y + v) / 2 + 13, 3.), (u, v, .3)], 0.)
    block.limb([(-29, -176, 4.4), (-3, -169, 6), (23, -177, 4.4)], base=.8, light=.3, pitch=.8)
    return block.done()


def candle(block, x, y, high):
    block.limb([(x, y, 9), (x, y - 5, 3), (x, y - high + 26, 2.4)], base=.4, smooth=False)
    block.limb([(x, y - high + 24, 7), (x, y - high + 22, 7)], base=.6, smooth=False)
    block.limb([(x, y - high + 20, 4.4), (x, y - high + 3, 4.2)], base=.9, light=.1, strands=1, smooth=False)


def sleeper(block, x, side, wake):
    """A knight who sleeps on his feet, propped on his spear. His head comes up when he wakes."""
    nod = 1 - wake
    block.limb([(x + side * (25 - 7 * wake), 0, 1.7), (x + side * (13 + 5 * wake), -172, 1.7)], base=.8, light=0, strands=1, smooth=False)
    block.limb([(x + side * (13 + 5 * wake), -170, .6), (x + side * (12.4 + 5.6 * wake), -181, 4.4), (x + side * (11.6 + 6.4 * wake), -198, .3)], strands=1, base=.7)
    for foot in (-9, 8):
        block.limb([(x + foot, -2, 5), (x + foot * .8, -46, 6.4)], base=.2, light=.7)
    block.limb([(x, -34, 17), (x, -74, 13.6), (x, -106, 15), (x, -112, 11)], base=.12, light=.7)
    hx, hy = x + side * 7 * nod, -127 + 8 * nod
    block.limb([(hx, hy + 6, 8.2), (hx, hy - 2, 9.4), (hx - side * 1.5 * nod, hy - 17, 1.4)], base=.36, light=.7, pitch=.8)
    block.line([(hx + side * 3, hy - 4, 1.), (hx + side * 4, hy + 7, 1.)])
    block.limb([(x - side * 13, -104, 6), (x - side * 5, -86, 5.4), (x + side * 16, -91, 4.6)], base=.2)
    block.limb([(x - side * 10, -84, 14.5), (x - side * 10, -64, 13.4), (x - side * 10, -30, 1.)], base=.36, light=.6)   # His shield.
    block.limb([(x - side * 10, -72, 4), (x - side * 10, -70, 4)], base=.1)


def hall(wake):
    """The king under the hill, his men beside him. `wake` goes from 0 to 1."""
    block = Block(420, 250, 1., 246, 210, pitch=6.)
    for side in (-1, 1):
        sleeper(block, 158 * side, -side, wake)
        candle(block, 62 * side, -50, 118)
        candle(block, 114 * side, 0, 128)
    def chest(x, y):  # Arches along the side of the tomb.
        u, v = (x + 98) % 28 - 14, y + 38
        arch = np.where(v < 0, np.hypot(u, v * 1.1), np.abs(u))
        return y / 6 + x * 0, np.where(np.abs(arch - 10.5) < 1.3, .95, np.where(arch < 10.5, .0, .34))
    block.shape([(-98, 0), (-98, -54), (98, -54), (98, 0)], chest)
    block.shape([(-106, -52), (-106, -64), (106, -64), (106, -52)], lambda x, y: (y / 6 + .1, .7 + .2 * np.sin(x * .12)))
    turn = 1.36 * wake
    hip = np.array((18., -77.))
    way = np.array((-cos(turn), -sin(turn)))
    out = np.array((way[1], -way[0])) * -1       # From his back to his breast.
    chest_, neck, head = hip + way * 48, hip + way * 66, hip + way * 86
    if wake < .7:
        block.limb([(-92, -66, 7), (-70, -68, 9), (-52, -66, 6)], base=.6, light=.4)   # A pillow.
    if wake > .2:                      # His mantle hangs from his shoulders.
        block.limb([(*(chest_ + way * 8 - out * 4), 9), (*(hip + way * 30 - out * 15), 13), (*(hip + way * 4 - out * 17), 15), (hip[0] - 26 * wake, -68, 8)], strands=6, base=.2, light=.6)
    block.limb([(8, -76, 11), (40, -78, 11), (72, -76, 8.4), (88, -73, 6.4)], base=.16, light=.9)
    block.limb([(86, -72, 5.6), (91, -83, 4.6), (92, -88, 3.2)], base=.3)
    block.limb([(*hip, 11.5), (*(hip + way * 22), 11), (*(hip + way * 42), 15), (*(hip + way * 54), 14.5), (*neck, 7)], base=.12, light=.85)
    block.limb([(*(hip + way * 14 - out * 11), 2.6), (*(hip + way * 13 + out * 11), 2.6)], base=.9, light=0, smooth=False, pitch=.7)   # Belt.
    face = np.array((cos(turn - 1.36), sin(turn - 1.36)))       # Where his nose points when he sits up.
    face = out * (1 - wake) + face * wake
    block.limb([(*neck, 6), (*(head - way * 3), 10.4), (*(head + way * 3), 10.2)], base=.3, light=.6, pitch=.7)
    block.limb([(*(head + face * 8), 3.6), (*(head + face * 9.6 - way * 1.), 1.6)], base=.5, pitch=.6)
    beard = head + face * 6.5 - way * 5
    block.limb([(*(beard + way * 2), 5), (*(beard - way * 10 + face * 2), 6.6), (*(beard - way * 27 + face * 1), .6)], strands=4, base=.7, light=.2)
    block.line([(*(head + face * 5 + way * 2.4), 1.1), (*(head + face * 8.4 + way * 2), .8)], 0. if wake < .4 else 1.)
    crown(block, head + way * 8, np.arctan2(way[1], way[0]) + pi / 2, 10.4)
    grip = (hip + way * 30 + out * 15) * (1 - wake) + (chest_ + np.array((30, -34))) * wake
    aim = -.04 * (1 - wake) - 1.42 * wake
    blade = np.array((cos(aim), sin(aim)))
    side = np.array((-blade[1], blade[0]))
    block.limb([(*(grip + blade * 5), 3.6), (*(grip + blade * 74), 3.), (*(grip + blade * 84), .2)], strands=1, base=.9, light=0, smooth=False)
    block.limb([(*(grip + blade * 6 - side * 14), 2.6), (*(grip + blade * 6 + side * 14), 2.6)], base=.8, light=0, smooth=False, pitch=.6)
    block.limb([(*(grip - blade * 12), 3.6), (*(grip + blade * 3), 2.2)], base=.5, smooth=False, pitch=.6)
    elbow = (chest_ * .4 + grip * .6) + np.array((6, 13)) * wake + out * 3 * (1 - wake)
    block.limb([(*(chest_ + out * 2), 7), (*elbow, 5.6), (*grip, 4.6)], base=.2, light=.8)
    return block.done()


def barrow():
    """The hollow hill, with a doorway of three great stones to look in through."""
    block = Block(1120, 420, 1., 412, 560)
    line = [(-552, 4)] + [(x, -4 - 385 * (1 - (abs(x) / 552) ** 2.1) - 7 * sin(x * .021) - 4 * sin(x * .053 + 1)) for x in range(-546, 547, 8)] + [(552, 4)]
    def turf(x, y):
        far = np.hypot(x / 552, y / 395)
        return far * 32 + .35 * np.sin(np.arctan2(-y, x) * 23 + far * 9) + .12 * np.sin(x * .09), np.clip(2.6 * (far - .64), 0, .5) + .10 * np.sin(x * .031 + 2) * (far > .68) + .10 * (x > 0)
    block.shape(line, turf)
    snow = [(x, y + 3) for x, y in line[1:-1]]
    block.shape([(x, y - 7) for x, y in line[1:-1]] + [(x, y + 6 + 15 * (1 - (x / 552) ** 2) + 9 * sin(x * .05) + 5 * sin(x * .13)) for x, y in snow[::-1]], lambda x, y: (x * 0 + .5, x * 0 + .95), 0)
    x, y = block.x, block.y
    block.solid &= ~((np.abs(x) < 214) & (y > -232) & (y < -1))
    slab(block, 52, -76, 44, -70, 12, 38)
    slab(block, 21, 396, 44, 390, 14, 38)
    slab(block, 7, (-138, -52, 458, 10))
    return block.done()


def beacon():
    """An iron basket on a post, a ladder to climb, and a watcher in a cloak."""
    block = Block(260, 330, 1., 322, 130, pitch=6.5)
    block.limb([(-46, 2, 7), (-2, -92, 5)], base=.2, smooth=False)
    block.limb([(46, 2, 7), (2, -92, 5)], base=.3, smooth=False)
    block.limb([(0, 2, 10), (0, -196, 7.4)], base=.12, light=.9, smooth=False)
    for side in (-1, 1):  # The ladder leans on it.
        block.limb([(66 + 9 * side, 2, 3), (14 + 9 * side, -186, 3)], base=.5, smooth=False)
    for k in range(10):
        y = -12 - 18 * k
        x = 66 + 52 * y / 188
        block.limb([(x - 10, y, 2.2), (x + 10, y - 1, 2.2)], base=.5, smooth=False)
    for k in range(7):  # Hoops and staves of the basket.
        u = k / 3 - 1
        block.limb([(4 * u, -192, 3), (26 * u, -214, 3.2), (32 * u, -258, 3)], base=.34, light=.5)
    for y, w in ((-212, 25), (-236, 31), (-258, 33)):
        block.limb([(-w, y - 3, 3.4), (0, y + 3, 3.8), (w, y - 3, 3.4)], base=.5, light=.4)
    block.limb([(-84, -4, 22), (-85, -50, 17), (-84, -84, 12), (-83, -98, 8)], strands=7, base=.14, light=.85)   # The watcher.
    block.limb([(-84, -101, 10), (-83, -110, 9.6), (-88, -121, 1)], base=.3, light=.8, pitch=.8)
    block.shape([(-79, -114), (-72, -110), (-73, -98), (-79, -97)])
    block.limb([(-80, -84, 6), (-66, -78, 5), (-57, -88, 4)], base=.35)
    block.limb([(-54, 2, 2), (-58, -132, 2)], base=.8, light=0, strands=1, smooth=False)
    return block.done()


def leaf(block, x, y, aim, long, wide, grown=1., bend=.35, lobes=3.5, light=.75, base=.1):
    """A leaf with round lobes, as masons cut them. It uncurls as it grows."""
    if grown <= .02:
        return
    long, wide = long * (.25 + .75 * grown), wide * (.3 + .7 * grown)
    joints, at = [], np.array((x, y), float)
    for k in range(19):
        t = k / 18
        lobe = .74 + .26 * cos(2 * pi * (lobes * t - .5) + .9 * sin(2 * pi * lobes * t))
        joints.append((*at, max(.4, wide * sin(pi * min(1, .06 + .94 * t ** .85)) ** .7 * lobe * (1 - .25 * t))))
        way = aim + bend * (t - .4) * 2 + (1 - grown) * 1.6 * t * np.sign(bend)
        at = at + np.array((cos(way), sin(way))) * long / 18
    block.limb(joints, light=light, base=base, bow=0, vee=1.5, smooth=False, rim=.16)
    spine = [(px, py, 1.7 * (1 - k / 19)) for k, (px, py, _) in enumerate(joints[1:-1])]
    block.line(spine, 1.)


def green(grown, awake=0., mouth=0.):
    """The green man: a face that is all leaves. He opens his eyes, and leaves grow out of his mouth."""
    block = Block(460, 460, 1., 230, 230, pitch=6.5)
    g = lambda late: .2 + .8 * float(np.clip(grown * 1.5 - late, 0, 1))
    dice = np.random.default_rng(12)
    for side in (-1, 1):   # Two thorny boughs, like horns.
        t = .35 + .65 * g(0)
        block.limb([(side * 34, -96, 8), (side * (34 + 40 * t), -96 - 56 * t, 6.4), (side * (34 + 108 * t), -96 - 72 * t, 4.6), (side * (34 + 150 * t), -96 - 112 * t, .5)], base=.2, light=.9)
        block.limb([(side * (34 + 70 * t), -96 - 66 * t, 4), (side * (34 + 84 * t), -96 - 100 * t, 2.6), (side * (34 + 78 * t), -96 - 128 * t, .3)], base=.2, light=.9)
    for k in range(17):    # Outer leaves, from the top down both sides.
        a = -pi / 2 + (k - 8) / 8 * 2.55
        leaf(block, 92 * cos(a), 100 * sin(a) + 2, a, 122 + dice.uniform(-12, 14), 27, g(.35), .34 * (1 if k > 8 else -1 if k < 8 else .2))
    for k in range(5):     # The beard.
        a = pi / 2 + (k - 2) * .36
        leaf(block, 58 * cos(a), 84 + 22 * sin(a), a, 118 - 12 * abs(k - 2), 26, g(.2), .22 * np.sign(2 - k) if k != 2 else .05)
    block.limb([(0, -52, 76), (0, -14, 84), (0, 44, 66), (0, 84, 40)], light=.18, base=.0, bow=.8)
    for k in range(8):     # Between them and the forehead.
        a = -pi / 2 + (k - 3.5) * .38
        leaf(block, 66 * cos(a), -34 + 66 * sin(a), a, 84, 23, max(.5, g(.2)), .3 * np.sign(k - 3.5))
    for k in range(9):     # Inner leaves over the forehead.
        a = -pi / 2 + (k - 4) * .36
        leaf(block, 58 * cos(a), -36 + 52 * sin(a), a, 74, 20, max(.45, g(.1)), .3 * np.sign(k - 4) if k != 4 else .05)
    for side in (-1, 1):
        leaf(block, side * 22, 14, .62 if side > 0 else pi - .62, 104, 28, .55 + .45 * g(.0), .55 * side, base=.2)       # Cheeks.
        block.limb([(side * 60 - 27, -21, 1), (side * 60 - 12, -30, 10), (side * 60 + 12, -30, 10), (side * 60 + 27, -21, 1)], light=0, base=0)
        x = side * 43
        lid = [(x - 24, -18, .6), (x - 9, -26, 1.8), (x + 9, -26, 1.8), (x + 24, -18, .6)]
        low = [(x + 24, -18, .6), (x + 8, -9, 1.8), (x - 8, -9, 1.8), (x - 24, -18, .6)]
        block.shape([p[:2] for p in bent(lid)] + [p[:2] for p in bent(low)])
        if awake:
            block.shape([(px, -18 + (py + 18) * .82 * awake) for px, py, _ in bent(lid)] + [(px, -18 + (py + 18) * .82 * awake) for px, py, _ in bent(low)], lambda u, v: (u * 0 + .5, u * 0 + .95), .4)
            block.line([(x + 2, -18, 5.6), (x + 2.2, -18, 5.6)], 0.)
        else:
            for k in range(3):  # Closed lids.
                block.line([(x - 21 + 3 * k, -19 + 1.5 * k, .3), (x, -14.4 + 3.6 * k - 5, 1.2), (x + 21 - 3 * k, -19 + 1.5 * k, .3)], 1.)
        leaf(block, side * 13, -34, (-.42 if side > 0 else pi + .42) , 92, 17, .6 + .4 * g(0), .42 * side, base=.28)      # Brows.
    block.limb([(0, -40, 8), (-1, -8, 9.5), (0, 16, 14), (0, 25, 11)], light=.7, base=.16, vee=.8, bow=0)
    for side in (-1, 1):
        block.limb([(side * 10, 22, 5), (side * 15, 24, 6.4), (side * 17, 20, 3)], base=.3, light=.5)
    gape = 5 + 17 * mouth
    block.limb([(-30, 52, 2), (-12, 50, gape * .7), (0, 51, gape), (12, 50, gape * .7), (30, 52, 2)], light=0, base=0)
    block.limb([(-31, 50, 2), (-13, 42 - 4 * mouth, 5), (0, 45 - 5 * mouth, 4), (13, 42 - 4 * mouth, 5), (31, 50, 2)], base=.4, light=.5, pitch=.7)
    block.limb([(-25, 56, 2), (0, 58 + 15 * mouth, 6.4), (25, 56, 2)], base=.4, light=.6, pitch=.7)
    for side in (-1, 1):
        leaf(block, side * 5, 36, .22 if side > 0 else pi - .22, 100, 17, .5 + .5 * g(.05), .75 * side, base=.24)     # Moustache.
        t = g(.3)
        if grown > .3:      # What he sings: a shoot from each corner of his mouth.
            leaf(block, side * 26, 54, .75 if side > 0 else pi - .75, 86, 15, t, -.7 * side, base=.3)
    return block.done()


def sheet(pictures, across, name):
    w, h = (side + GAP for side in pictures[0].size)
    whole = Image.new("RGBA", (w * across, h * -(-len(pictures) // across)))
    for n, picture in enumerate(pictures):
        whole.paste(picture, (n % across * w, n // across * h))
    whole.save(HERE / f"{name}.webp", quality=88, method=6, exact=True)


STRIDE = [k / 3 for k in range(24)]
SHEETS = {   # Name: how many side by side, and how to cut them.
    "hunter": (8, lambda: [rider(at, "lord") for at in STRIDE]), "king": (8, lambda: [rider(at, "king") for at in STRIDE]),
    "knight": (8, lambda: [rider(at, "knight") for at in STRIDE]), "stag": (8, lambda: [stag(at) for at in STRIDE]),
    "hound": (8, lambda: [hound(at) for at in STRIDE]), "rooks": (8, lambda: [rook(n) for n in range(8)]),
    "stones": (6, lambda: [stone(kind) for kind in range(6)]), "ship": (1, lambda: [ship()]), "arm": (1, lambda: [arm()]), "lake": (1, lake),
    "hall": (4, lambda: [hall(k / 7) for k in range(8)]), "barrow": (1, lambda: [barrow()]), "beacon": (1, lambda: [beacon()]),
    "green": (4, lambda: [green(k / 4) for k in range(5)] + [green(1, .5), green(1, 1), green(1, 1, 1)]), "blossom": (1, lambda: [blossom()])}

if __name__ == "__main__":
    for name in sys.argv[1:] or SHEETS:
        across, cut = SHEETS[name]
        sheet(cut(), across, name)
