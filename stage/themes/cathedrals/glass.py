#!/usr/bin/env python3
"""Draws the windows and walls of the cathedrals with compass and straightedge: glass.py HOUSE-PICTURE...

Red, green and blue say how much light comes through glass of the mic's own color, of its accent and of
pale glass. Alpha is stone, lit from the upper left. The stage mixes the colors, so one window serves all mics."""
import os
import sys
from pathlib import Path
import numpy as np
from PIL import Image

HERE = Path(__file__).parent
TAU = 2 * np.pi
FINE = int(os.environ.get("FINE", 2))   # Points a side for each pixel. 1 makes a quick draft.
dice = np.random.default_rng(12)
ROLL = dice.random(1 << 16)


def chance(*ids):
    """A number from 0 to 1 that belongs to a cell."""
    n = np.zeros(np.broadcast(*ids).shape, "i8")
    for k, one in enumerate(ids):
        n = (n * 7919 + np.asarray(one).astype("i8") * (104729 + 2 * k) + 31) & 0xFFFFFFF
    return ROLL[(n ^ n >> 11) & 0xFFFF]


def ball(x, y, cx, cy, r):
    return np.hypot(x - cx, y - cy) - r


def arch(x, y, cx, a, spring, low, sharp=2.):
    """Inside a pointed arch: half as wide as `a`, its arcs struck with a radius of `sharp` times that."""
    r = sharp * a
    up = np.hypot(abs(x - cx) + r - a, np.maximum(y - spring, 0)) - r
    return np.maximum(up, low - y)


def foils(x, y, cx, cy, r, n, turn=0.):
    """A circle's worth of `n` lobes that touch the circle and each other."""
    s = np.sin(np.pi / n)
    lobe = r * s / (1 + s)
    d = ball(x, y, cx, cy, (r - lobe) * .82)
    for k in range(n):
        a = turn + 2 * np.pi * k / n
        d = np.minimum(d, ball(x, y, cx + (r - lobe) * np.cos(a), cy + (r - lobe) * np.sin(a), lobe * .97))
    return d


def carve(d, wide):
    """Stone around openings: a chamfer that falls to the glass, lit from the upper left."""
    h = np.clip(d / wide, 0, 1)
    h = np.sqrt(np.clip(1 - (1 - h) ** 2, 0, 1)) + .16 * np.sin(np.clip(d / wide, 0, 2) * np.pi * 1.5) ** 2
    gy, gx = np.gradient(h)
    flat = np.hypot(gx, gy) + 1e-9
    steep = flat / (flat + np.percentile(flat, 98) * .8 + 1e-9)
    return np.clip(.55 + .50 * steep * (gx * .55 - gy * .83) / flat, .12, 1.)


def cells(u, v, size, seed):
    """Broken panes: the nearest of a jittered lattice of points, and how far its edge is."""
    p, q = np.floor(u / size), np.floor(v / size)
    best, second, who = np.full(u.shape, 9.), np.full(u.shape, 9.), np.zeros(u.shape)
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            a, b = p + i, q + j
            d = np.hypot(u / size - a - .15 - .7 * chance(a, b, seed + 0 * a), v / size - b - .15 - .7 * chance(a, b, seed + 9 + 0 * a))
            near = d < best
            second = np.where(near, best, np.minimum(second, d))
            who = np.where(near, chance(a, b, seed + 5 + 0 * a), who)
            best = np.where(near, d, best)
    return who, second - best


def glaze(u, v, seed, medals=True):
    """A light's glass: medallions on a lattice, in a border. `u` runs from -1 to 1 across, `v` up in the same
    units. Gives own, accent and pale light."""
    own, other, pale = (np.zeros(u.shape) for _ in range(3))
    lead = np.ones(u.shape)
    # The ground is a lattice of lozenges with a bead on each crossing.
    s = .34
    a, b = (u + v) / s, (u - v) / s
    fa, fb = a - np.floor(a), b - np.floor(b)
    tone = .42 + .40 * chance(np.floor(a), np.floor(b), seed + 0 * u)
    own += tone
    edge = np.minimum(np.minimum(fa, 1 - fa), np.minimum(fb, 1 - fb))
    lead *= np.clip(edge / .07, .10, 1)
    bead = np.hypot(np.minimum(fa, 1 - fa), np.minimum(fb, 1 - fb)) < .27
    own, other, lead = np.where(bead, 0, own), np.where(bead, .95, other), np.where(bead, 1, lead)
    # Medallions, one over the other.
    period = 1.86
    k = np.floor(v / period)
    w = v - (k + .5) * period
    d = np.where(not medals, 9., np.where(k % 2 == 0, np.hypot(u, w) - .72, np.minimum(np.minimum(np.hypot(u - .33, w), np.hypot(u + .33, w)), np.minimum(np.hypot(u, w - .40), np.hypot(u, w + .40))) - .40))
    who, gap = cells(u, w + k * 7, .27, seed + 40)
    inside = d < -.10
    own = np.where(inside, np.where(who < .38, .45 + who, 0), own)
    other = np.where(inside, np.where((who >= .38) & (who < .76), .35 + .8 * (who - .1), 0), other)
    pale = np.where(inside, np.where(who >= .76, .55 + .4 * who, 0), pale)
    lead = np.where(inside, np.clip(gap / .10, .08, 1), lead)
    ring = (d >= -.10) & (d < .035)
    turn = np.arctan2(w, u) * 9 / np.pi
    pearl = abs(turn - np.round(turn)) < .30
    own, other = np.where(ring, 0, own), np.where(ring, np.where(pearl, 0, .7), other)
    pale = np.where(ring, np.where(pearl, .95, 0), pale)
    lead = np.where(ring, 1, lead) * np.clip(abs(d - .035) / .03, .1, 1) * np.clip(abs(d + .10) / .03, .1, 1)
    # The border: blocks of color between two thin leads.
    e = abs(u) - .80
    block = np.floor(v / .26)
    col = chance(block, np.sign(u), seed + 80 + 0 * u)
    rim = e > 0
    own = np.where(rim, np.where(col < .5, .85, 0), own)
    other = np.where(rim, np.where((col >= .5) & (col < .8), .8, 0), other)
    pale = np.where(rim, np.where(col >= .8, .9, 0), pale)
    f = v / .26 - block
    lead = np.where(rim, np.clip(np.minimum(f, 1 - f) / .12, .1, 1), lead) * np.clip(abs(e) / .035, .1, 1)
    # Iron bars, and light that is never quite even.
    lead *= np.clip(abs((v + .02) / .93 - np.round((v + .02) / .93)) / .022, .12, 1)
    even = .86 + .14 * np.sin(v * .9 + seed) * np.cos(u * 1.7 + v * .4)
    return np.stack([own, other, pale], -1) * (lead * even)[..., None]


def grid(w, h, wide, tall, x0=0., y0=0.):
    """Where each fine point of a picture is, in metres. `y` runs up."""
    x = x0 + (np.arange(w * FINE) + .5) / (w * FINE) * wide
    y = y0 + tall - (np.arange(h * FINE) + .5) / (h * FINE) * tall
    return np.meshgrid(x, y)


def save(name, glass, stone, shade):
    """Shrink and write. `stone` is 1 where there is stone."""
    whole = np.concatenate([glass * (1 - stone)[..., None], (stone * shade)[..., None]], -1)
    h, w = whole.shape[0] // FINE, whole.shape[1] // FINE
    small = whole.reshape(h, FINE, w, FINE, 4).mean((1, 3))
    to = HERE / f"{name.replace('-', '/')}.webp"
    Image.fromarray((np.clip(small, 0, 1) * 255 + .5).astype("u1"), "RGBA").save(to, quality=88, alpha_quality=88, exact=True, method=6)
    print(name, w, h, to.stat().st_size // 1000, "kB")


def through(d, px):
    return np.clip(d / px + .5, 0, 1)


def photo(name, u, v):
    """A straightened photograph, read at `u` from 0 to 1 across and `v` from 0 to 1 up."""
    it = Image.open(HERE / "photos" / f"{name}.webp")
    step = np.median(abs(np.diff(u.ravel()[:4000]))) * it.width   # Shrunk first, or its fine leads turn to noise.
    if step > 1.2:
        it = it.resize((max(8, round(it.width / step)), max(8, round(it.height / step))), Image.LANCZOS)
    it = np.asarray(it, float) / 255
    h, w = it.shape[:2]
    return it[np.clip(((1 - v) * h).astype(int), 0, h - 1), np.clip((u * w).astype(int), 0, w - 1)]


def real(name, u, v):
    return dyed(photo(name, u, v))


def dyed(c, warm=False, deep=.75):
    """Real glass: what is blue in it takes the mic's own color, red and green the accent, and white stays pale. In a
    `warm` window it is the other way around, because there red leads."""
    c = np.clip(c * 1.15, 0, 1) ** deep
    red, green, blue = (c[..., k] for k in range(3))
    most, low = c.max(-1), c.min(-1)
    rich = np.clip((most - low) / np.maximum(most, .05) * 1.6 - .25, 0, 1)   # 0 for white glass and 1 for colored.
    cool = np.clip((blue - np.maximum(red, green)) * 5 + .5, 0, 1)
    if warm:
        cool = 1 - cool
    return np.clip(np.stack([rich * cool * most * 1.25 + rich * (1 - cool) * most * .22, rich * (1 - cool) * most * 1.1, (1 - rich) * low * 1.25], -1), 0, 1)


known = {}
TOP = {"amiens-gallery": 0.}   # Where a photograph begins. The others start just over the rose.


def window(name, u, v, warm=False):
    """A whole window from a straightened photograph: its light, where its stone is, and how the stone is shaded. One
    unit is the radius of its rose, whose middle is at 0, 0, and `v` runs down."""
    if name not in known:
        from scipy import ndimage as nd
        c = np.asarray(Image.open(HERE / "photos" / f"{name}.webp").convert("RGB"), float) / 255
        soft = nd.gaussian_filter(c, (1, 1, 0))
        most, low = soft.max(-1), soft.min(-1)
        lit = (most > .27) | (most - low > .13)
        lit = nd.binary_opening(nd.binary_closing(lit, iterations=4), iterations=2)
        which, n = nd.label(~lit)                              # Dark glass is no hole in the glass.
        size = nd.sum_labels(np.ones(lit.shape), which, np.arange(n + 1))
        lit |= (size < 260)[which] & (which > 0)
        deep = np.minimum(nd.distance_transform_edt(~lit), 11.)
        down, along = np.gradient(nd.gaussian_filter(deep, 1.6))
        shade = np.clip(.40 + .022 * deep + .30 * down + .20 * along, .12, 1)
        grey = nd.gaussian_filter(c.mean(-1), .8)
        if np.median(grey[~lit]) > .04:                        # Where the photograph shows the stone, it is that stone.
            shade = np.clip(.35 * shade + 1.05 * (grey / np.percentile(grey[~lit], 97)) ** .8 * .62, .08, 1)
        known[name] = np.dstack([dyed(c, warm, 1.05) * (1.15, 1.1, .72), nd.gaussian_filter((~lit).astype(float), .8), shade])
    it = known[name]
    step = np.median(abs(np.diff(u[0]))) * 512
    if step > 1.2:
        key = (name, round(step, 3))
        if key not in known:
            to = (round(it.shape[1] / step), round(it.shape[0] / step))
            known[key] = np.dstack([np.asarray(Image.fromarray(it[..., k].astype("f4")).resize(to, Image.LANCZOS)) for k in range(5)])
        it = known[key]
    h, w = it.shape[:2]
    j, i = (u + 1.1) / 2.2 * w, (v - TOP.get(name, -1.04)) * w / 2.2
    got = it[np.clip(i.astype(int), 0, h - 1), np.clip(j.astype(int), 0, w - 1)]
    inside = (j >= 0) & (j < w) & (i >= 0) & (i < h)
    return np.clip(got[..., :3], 0, 1), np.where(inside, np.clip(got[..., 3], 0, 1), 1.), np.where(inside, got[..., 4], .5)


def roundel(x, y, cx, cy, r, seed):
    """A round picture in a foiled opening: a figure on the accent, a ring of pearls, and the mic's color around it."""
    a, b = (x - cx) / r, (y - cy) / r
    far, turn = np.hypot(a, b), np.arctan2(b, a)
    who, gap = cells(a, b, .30, seed)
    it = np.stack([np.where(who < .3, .5 + who, 0), np.where((who >= .3) & (who < .72), .55 + .5 * who, 0), np.where(who >= .72, .9, 0)], -1)
    it *= np.clip(gap / .10, .10, 1)[..., None]
    ring = (far > .52) & (far < .64)
    pearl = abs(turn * 9 / np.pi - np.round(turn * 9 / np.pi)) < .3
    it[ring] = np.where(pearl[ring][:, None], (0, .1, .95), (.1, .75, 0))
    out = far >= .64
    who, gap = cells(a, b, .26, seed + 7)
    it[out] = (np.stack([.55 + .45 * who, .5 * (who > .8), 0 * who], -1) * np.clip(gap / .10, .10, 1)[..., None])[out]
    return it * np.clip(np.minimum(abs(far - .52), abs(far - .64)) / .03, .15, 1)[..., None]


def mosaic(x, y, size, seed):
    """Small broken panes, mostly in the mic's own color, for what is left between the pictures."""
    who, gap = cells(x, y, size, seed)
    it = np.stack([np.where(who < .66, .45 + .7 * who, 0), np.where((who >= .66) & (who < .88), .8, 0), np.where(who >= .88, .85, 0)], -1)
    return it * np.clip(gap / .10, .10, 1)[..., None]


def roll(shade, d, wide, bright=1.):
    """A round moulding that runs along the line where `d` is 0."""
    e = d / wide
    return np.where(abs(e) < 1, np.clip((.42 + .50 * np.sqrt(np.clip(1 - e * e, 0, 1)) - .10 * e) * bright, .1, 1), shade)


def ashlar(x, y, tone=.56):
    """Coursed stone."""
    row = np.floor(y / .42)
    seam = np.minimum(abs(y / .42 - np.round(y / .42)) * .42, abs((x / .9 + .5 * (row % 2)) - np.round(x / .9 + .5 * (row % 2))) * .9)
    return tone + .09 * chance(row, np.floor(x / .9 + .5 * (row % 2))) - .11 * (seam < .022)


def leaves(x, y, size, seed):
    """Carved foliage: round leaves that overlap, each with a vein."""
    who, gap = cells(x, y, size, seed)
    return np.clip(.30 + .62 * np.clip(gap / .5, 0, 1) + .14 * (who - .5), .15, 1)


def statue(shade, x, y, cx, foot, tall, seed):
    """Somebody in a long robe, carved in the round."""
    a, t = x - cx - .03 * tall * np.sin((y - foot) / tall * 5 + seed), (y - foot) / tall
    wide = tall * np.where(t < .70, .125 + .035 * (1 - t / .7), .125 * np.sqrt(np.clip(1 - ((t - .70) / .13) ** 2, 0, 1)))
    body = (abs(a) < wide) & (t > 0) & (t < .83)
    n = a / np.maximum(wide, 1e-6)
    shade = np.where(body, np.clip(.62 - .30 * n - .20 * n * n + .17 * np.sin(n * 7 + 3 * np.sin(t * 6 + seed * 2.1)), .15, 1), shade)
    q, p = (x - cx - .02 * tall * np.sin(seed)) / (.062 * tall), (t - .90) / .075
    head = q * q + p * p < 1
    return np.where(head, np.clip(.68 - .28 * q + .22 * p, .2, 1), shade)


# Reims, 1211 to about 1300. Measures in metres: the nave is 38 m high, and Villard de Honnecourt drew its wall while
# it was being built. The west wall follows Jacques Cellier's drawing from the 1580s and photographs.

def reims_wall():
    """One bay above the arches, from 18.3 to 37.3 m: a dark passage behind four arches, and the first window of bar
    tracery there was: two lights under a rose of six foils."""
    x, y = grid(384, 1008, 7.2, 19., -3.6, 18.3)
    px = 7.2 / (384 * FINE)
    arches = np.full(x.shape, 9.)
    for k in range(4):
        arches = np.minimum(arches, arch(x, y, (k - 1.5) * 1.56, .62, 21.5, 18.75, 1.7))
    lights = np.minimum(arch(x, y, -1.45, 1.28, 30.3, 24.4, 2.), arch(x, y, 1.45, 1.28, 30.3, 24.4, 2.))
    hub, far = ball(x, y, 0, 33.75, .56), np.full(x.shape, 9.)
    for k in range(6):
        far = np.minimum(far, ball(x, y, 1.03 * np.cos(np.pi * k / 3 + np.pi / 6), 33.75 + 1.03 * np.sin(np.pi * k / 3 + np.pi / 6), .43))
    d = np.minimum(np.minimum(lights, hub), far)
    d = np.minimum(d, np.minimum(ball(x, y, 0, 31.75, .20), ball(abs(x), y, 1.75, 33.1, .16)))
    frame = arch(x, y, 0, 2.95, 30.5, 24.2, 2.3)
    shade = np.where(frame > 0, ashlar(x, y), .62)
    shade = np.where(d < .5, carve(d, .13), shade)
    shade = roll(roll(shade, frame - .10, .13), frame - .36, .11, .9)
    shade = roll(shade, ball(x, y, 0, 33.75, 1.55), .10)
    shade = np.where((abs(x) < .14) & (y < 31.3) & (y > 24.3), np.clip(.75 - 2.2 * x, .2, 1), shade)
    shade = np.where((arches < .22) & (arches > -.03), np.clip(.46 + .5 * np.cos((arches - .10) / .12 * np.pi / 2), .2, 1), shade)
    shade = np.where(arches <= -.03, .10 + .05 * np.clip((y - 18.7) / 3, 0, 1), shade)
    for k in range(5):
        e = (x - (k - 2) * 1.56) / .13
        shade = np.where((abs(e) < 1) & (y > 18.75) & (y < 21.3), np.clip(.62 - .35 * e, .15, 1), shade)
        shade = np.where((abs(e) < 1.5) & (y > 21.3) & (y < 21.62), leaves(x, y, .11, k), shade)
    for at in (18.55, 23.85):
        shade = roll(shade, y - at, .15, 1.1)
    glass = np.zeros(x.shape + (3,))
    for s in (-1, 1):   # John over his bishop, and James the Less over a church: both lights of window 104, about 1225 to 1230.
        mine = (np.sign(x) == s) & (lights < .05)
        glass[mine] = real(f"reims-light-{1 if s < 0 else 2}", (x[mine] - s * 1.45) / 2.56 + .5, (y[mine] - 24.35) / 8.2)
    head = (y > 31.3) & (np.hypot(x, y - 33.75) < 1.62)
    middle = np.hypot(x, y - 33.75) < .60
    ang = np.arctan2(y - 33.75, x)
    k = np.floor((ang - 0) / (np.pi / 3)) * np.pi / 3 + np.pi / 6
    glass[head] = roundel(x, y, 1.03 * np.cos(k), 33.75 + 1.03 * np.sin(k), .50, 60)[head]
    glass[middle] = roundel(x, y, 0, 33.75, .56, 61)[middle]
    rest = (glass.sum(-1) == 0) & (y > 31)
    glass[rest] = mosaic(x[rest], y[rest], .14, 55)
    save("reims-wall", glass, through(d, px), shade)


def reims_aisle():
    """The wall of an aisle, 7.2 by 14 m: the same window, on a high sill."""
    x, y = grid(320, 624, 7.2, 14., -3.6)
    px = 7.2 / (320 * FINE)
    d = np.minimum(arch(x, y, -1.2, 1.05, 9.0, 4.9, 2.), arch(x, y, 1.2, 1.05, 9.0, 4.9, 2.))
    for k in range(6):
        d = np.minimum(d, ball(x, y, .86 * np.cos(np.pi * k / 3 + np.pi / 6), 11.75 + .86 * np.sin(np.pi * k / 3 + np.pi / 6), .36))
    d = np.minimum(d, ball(x, y, 0, 11.75, .46))
    frame = arch(x, y, 0, 2.45, 9.1, 4.7, 2.2)
    shade = np.where(frame > 0, ashlar(x, y, .52), .58)
    shade = np.where(d < .4, carve(d, .11), shade)
    shade = roll(roll(shade, frame - .10, .12), frame - .34, .10, .9)
    shade = roll(shade, y - 4.35, .13, 1.1)
    glass = np.zeros(x.shape + (3,))
    for s in (-1, 1):
        mine = (np.sign(x) == s) & (y < 10.95)
        glass[mine] = glaze((x[mine] - s * 1.2) / 1.05, (y[mine] - 4.9) / 1.05, 300 + s)
    head = np.hypot(x, y - 11.75) < 1.3
    k = np.floor(np.arctan2(y - 11.75, x) / (np.pi / 3)) * np.pi / 3 + np.pi / 6
    glass[head] = roundel(x, y, .86 * np.cos(k), 11.75 + .86 * np.sin(k), .42, 70)[head]
    save("reims-aisle", glass, through(d, px), shade)


def reims_great():
    """The great rose, about 1270: twelve petals, two lights beyond each, a quatrefoil over every pair and a
    trefoil between them. A spoke stands upright."""
    x, y = grid(768, 768, 2., 2., -1., -1.)
    px = 2. / (768 * FINE)
    x, y, px = x / .90, y / .90, px / .90
    r, t = np.hypot(x, y), np.arctan2(y, x)
    part = np.pi / 6
    t1, t2, t3 = t % part - part / 2, (t + part / 2) % part - part / 2, t % (part / 2) - part / 4
    (u, v), (p, q), (m, n) = ((r * np.cos(a), r * np.sin(a)) for a in (t1, t2, t3))
    d = foils(x, y, 0, 0, .128, 8)
    petal = np.maximum(abs(v) - (u * np.tan(part / 2) - .017), np.maximum(.185 - u, u - .425))
    petal = np.minimum(petal, np.minimum(ball(u, abs(v), .425, .049, .048), ball(u, v, .462, 0, .038)))
    d = np.minimum(d, petal)
    half = np.minimum(m * np.tan(part / 4) - .0135, (.842 - m) * .62)
    d = np.minimum(d, np.maximum(abs(n) - half, .505 + 14 * n * n - m))
    d = np.minimum(d, foils(u, v, .868, 0, .118, 4, 0))
    d = np.minimum(d, foils(p, q, .925, 0, .072, 3, np.pi))
    d = np.minimum(d, ball(p, abs(q), .815, .040, .017))
    d = np.where(r > 1.0, .2, d)
    shade = np.where(d < .06, carve(d, .017), .60)
    shade = roll(shade, r - .150, .018)
    vine = np.where(np.sin(t * 48) * (r - 1.045) > 0, .35, 0) + .62 * leaves(t * 7, r * 7, .22, 5)
    shade = np.where((r > 1.015) & (r < 1.078), vine, shade)
    shade = roll(roll(shade, r - 1.008, .012), r - 1.092, .018)
    glass = np.zeros(x.shape + (3,))
    axis = np.floor(t / part) * part + part / 2
    a = (r > .15) & (r < .485)
    glass[a] = glaze(v[a] / (u[a] * np.tan(part / 2) - .012), (u[a] - .20) / .080 + .35, 510)
    b = (r >= .485) & (u < .80)
    glass[b] = glaze(n[b] / .068, (m[b] - .50) / .068 + .1, 520)
    c = np.hypot(u - .868, v) < .118
    glass[c] = roundel(x, y, .868 * np.cos(axis), .868 * np.sin(axis), .118, 530)[c]
    e = (np.hypot(p - .925, q) < .080)
    green = mosaic(x, y, .030, 540)[..., [1, 0, 2]]
    glass[e] = green[e]
    small = (glass.sum(-1) == 0) & (r > .3)
    glass[small] = (.1, .2, .9)
    f = r < .15
    glass[f] = roundel(x, y, 0, 0, .130, 550)[f]
    save("reims-great", glass, np.where(r > 1, 1, through(d, px)), shade)


def reims_small():
    """The rose in the great doorway: a circle of eight foils, eight roundels around it, and sixteen panels."""
    x, y = grid(640, 640, 2., 2., -1., -1.)
    px = 2. / (640 * FINE)
    x, y, px = x / .94, y / .94, px / .94
    r, t = np.hypot(x, y), np.arctan2(y, x)
    eight, part = np.pi / 4, np.pi / 8
    axis = np.round(t / eight) * eight
    p, q = r * np.cos(t - axis), r * np.sin(t - axis)
    odd = np.round(t / eight) % 2 == 1
    d = foils(x, y, 0, 0, .205, 8, np.pi / 8)
    near = np.hypot(p - .375, q)
    d = np.minimum(d, np.where(odd, foils(p, q, .375, 0, .128, 4, np.pi / 4), foils(p, q, .375, 0, .128, 4, 0)))
    t1 = t % part - part / 2
    u, v = r * np.cos(t1), r * np.sin(t1)
    panel = np.maximum(abs(v) - (u * np.tan(part / 2) - .016), np.maximum(.44 - u + .9 * abs(v), r - .985))
    d = np.minimum(d, np.maximum(panel, .158 - near))
    shade = np.where(d < .06, carve(d, .020), .60)
    shade = roll(roll(shade, r - .228, .016), near - .143, .014)
    shade = roll(shade, r - 1.018, .034)
    glass = np.zeros(x.shape + (3,))
    a = r >= .42
    mid = np.floor(t / part) * part + part / 2
    glass[a] = glaze(v[a] / .10, (u[a] - .5) / .10, 610, False)
    c = np.hypot(u - .765, v) < .125
    glass[c] = roundel(x, y, .765 * np.cos(mid), .765 * np.sin(mid), .125, 620)[c]
    b = near < .15
    ring = roundel(x, y, .375 * np.cos(axis), .375 * np.sin(axis), .135, 630)
    glass[b] = np.where(odd[..., None], ring[..., [1, 0, 2]], ring)[b]
    e = r < .22
    glass[e] = roundel(x, y, 0, 0, .21, 640)[e]
    save("reims-small", glass, np.where(r > .99, 1, through(d, px)), shade)


def reims_west():
    """The inside of the west wall, 13.6 by 38.6 m, without its two roses: a gallery of nine lights, and rows of
    figures in niches around the doorway, which no other cathedral has."""
    x, y = grid(640, 1816, 13.6, 38.6, -6.8)
    px = 13.6 / (640 * FINE)
    shade = ashlar(x, y, .50)
    d = np.full(x.shape, 9.)
    glass = np.zeros(x.shape + (3,))
    # Niches, with a panel of leaves under each row and a carved curtain at the foot.
    side = (abs(x) > 4.30) & (y > 1.4) & (y < 17.75)
    shade = np.where(side, .60, shade)
    curtain = side & (y < 4.0)
    shade = np.where(curtain, np.clip(.55 + .30 * np.sin(x * 13 + 1.6 * np.cos((x * 4.36) % (2 * np.pi)) * (4 - y) * .4), .15, 1), shade)
    for s in (-1, 1):   # Three rows of them are photographed. The rows above repeat them in another order.
        mine = (s * x > 4.42) & (s * x < 6.66) & (y > 4.10) & (y < 17.30)
        u, v = (s * x[mine] - 4.42) / 2.24, (y[mine] - 4.10) / 1.886
        row = np.floor(v)
        of = np.array([[0, 1, 2, 1, 0, 2, 1], [0, 2, 1, 0, 2, 1, 0]][s > 0])[np.clip(row, 0, 6).astype(int)]
        turned = (row % 2 == 1) ^ (s < 0)
        carved = photo("reims-carvings", np.where(turned, 1 - u, u), (of + v - row) / 3)[..., 0]
        # The niches are in shadow, deepest under their arches.
        a, b = (u * 3) % 1 - .5, v - row
        inside = np.clip(-arch(a * .72, b * 1.886, 0, .31, 1.02, .02, 1.5) / .05, 0, 1)
        shade[mine] = np.clip((.50 + 2.1 * (carved - .50)) * (1 - inside * (.22 + .30 * np.clip(b * 1.886 - .9, 0, .6))) + .10, .05, 1)
    # The doorway: a deep pointed arch over a lintel of figures and two doors.
    door = arch(x, y, 0, 3.72, 11.0, 0., 1.87)
    shade = np.where((door > 0) & (door < .75), .30 + .40 * door, shade)
    shade = roll(roll(roll(shade, door - .08, .10), door - .40, .10, .9), door - .75, .12)
    shade = np.where(door < 0, .5, shade)
    boards = (door < 0) & (y < 7.0)
    shade = np.where(boards, .20 + .10 * (np.abs((x / .42) % 1 - .5) < .43) - .06 * (abs((y / 1.5) % 1 - .5) > .44), shade)
    lintel = (door < 0) & (y >= 7.0) & (y < 8.1)
    shade = np.where(lintel, .34, shade)
    for k in range(18):
        cx = (k - 8.5) * .41
        if abs(cx) > .4:
            i = np.ix_((y[:, 0] > 7.0) & (y[:, 0] < 8.1), abs(x[0] - cx) < .4)
            shade[i] = statue(shade[i], x[i], y[i], cx, 7.06, .98, k * 2.3)
    shade = np.where((abs(x) < .17) & (y < 7.0), np.clip(.65 - 1.6 * x, .2, 1), shade)
    shade = np.where((door < 0) & (abs(y - 8.13) < .07), .8, shade)
    # Glass around the lower rose: a trefoil in the point, one in each corner, and what is left between.
    out = np.hypot(x, y - 11.75) - 3.62
    free = (door < -.05) & (y > 8.25) & (out > 0)
    top, foot = foils(x, y, 0, 16.05, .58, 3, np.pi / 2), foils(abs(x), y, 3.05, 8.92, .52, 3, np.pi / 2)
    near = np.minimum(np.hypot(x, y - 16.05) - .66, np.hypot(abs(x) - 3.05, y - 8.92) - .60)
    d = np.where(free, np.minimum(np.minimum(top, foot), np.maximum(np.maximum(door + .14, .10 - out), np.maximum(.08 - near, 8.35 - y))), d)
    glass[free] = mosaic(x[free], y[free], .17, 700)
    for cx, cy, r in ((0, 16.05, .58), (3.05, 8.92, .52), (-3.05, 8.92, .52)):
        c = np.hypot(x - cx, y - cy) < r
        glass[c] = roundel(x, y, cx, cy, r, 710)[c]
    # The gallery: nine kings and bishops of glass behind nine arches, and a parapet over them.
    band = (y > 17.75) & (y < 25.55)
    shade = np.where(band, ashlar(x, y, .54), shade)
    for k in range(9):
        cx = (k - 4) * 1.45
        hole = arch(x, y, cx, .55, 21.9, 18.75, 1.7)
        d = np.minimum(d, np.where(band, hole, 9.))
        shade = np.where(band & (hole > 0) & (hole < .30), np.clip(.45 + .5 * np.cos((hole - .14) / .16 * np.pi / 2), .2, 1), shade)
        mine = hole < .02
        u, v = (x[mine] - cx) / 1.1 + .5, (y[mine] - 18.75) / 3.1
        king = real(f"reims-king-{(k * 2) % 3 + 1}", 1 - u if k % 2 else u, np.clip(v, 0, 1))
        glass[mine] = np.where((v < 1)[:, None], king, mosaic(x[mine], y[mine], .11, 800 + k))
    for k in range(10):
        e = (x - (k - 4.5) * 1.45) / .15
        shade = np.where((abs(e) < 1) & (y > 18.75) & (y < 21.65), np.clip(.64 - .35 * e, .15, 1), shade)
        shade = np.where((abs(e) < 1.6) & (y >= 21.65) & (y < 22.0), leaves(x, y, .12, 40 + k), shade)
    rail = (y > 24.45) & (y < 25.35)
    e = ((x / .34) % 1 - .5) / .30
    shade = np.where(rail, np.where(abs(e) < 1, np.clip(.62 - .3 * e, .2, 1), .14), shade)
    for at in (17.95, 18.6, 24.3, 25.45):
        shade = roll(shade, y - at, .13, 1.1)
    # Around the great rose: a roundel in each lower corner, and glass in the point.
    high = (y > 25.6)
    great = np.hypot(x, y - 31.6) - 5.95
    corner = foils(abs(x), y, 5.55, 26.75, .72, 4, np.pi / 4)
    point = foils(x, y, 0, 38.0, .42, 4, 0)
    d = np.where(high & (great > .05), np.minimum(np.minimum(corner, point), np.maximum(np.maximum(abs(x) - 6.6, .12 - great), np.maximum(.86 - np.hypot(abs(x) - 5.55, y - 26.75), y - 29.))), d)
    c = high & (great > 0)
    glass[c] = mosaic(x[c], y[c], .20, 720)
    for s in (-1, 1):
        c = np.hypot(x - s * 5.55, y - 26.75) < .74
        glass[c] = roundel(x, y, s * 5.55, 26.75, .72, 730)[c]
    shade = np.where((d < .3) & (d > 0) & ((y > 25.6) | free), carve(np.clip(d, -1, 1), .10), shade)
    save("reims-west", glass, through(d, px), shade)


# Wells, begun about 1180 and dedicated in 1239, with a window of about 1340 to 1345. A low nave, 20.4 m high.

def wells_wall():
    """One bay from 9.2 to 19.8 m: three narrow arches of a gallery that never breaks off, and a window of two lights."""
    x, y = grid(288, 624, 4.9, 10.6, -2.45, 9.2)
    px = 4.9 / (288 * FINE)
    shade = ashlar(x, y, .58)
    one = 4.9 / 3
    k = np.clip(np.round(x / one), -1, 1) * one
    outer, inner = arch(x, y, k, .66, 11.45, 9.4, 1.75), arch(x, y, k, .27, 10.55, 9.4, 1.5)
    shade = np.where(outer < 0, .34, shade)
    for at, wide in ((-.02, .07), (-.16, .06), (-.29, .05)):
        shade = roll(shade, outer - at, wide, 1.05)
    crest = (outer < -.36) & (y > 10.95)
    shade = np.where(crest, leaves(x, y, .11, 5) * .9, shade)
    shade = roll(np.where(inner < 0, .05, shade), inner - .035, .04)
    flower = np.hypot(abs(abs(x) - one / 2 - (abs(x) > one) * one), y - 12.72)
    turn = np.arctan2(y - 12.72, abs(abs(x) - one / 2 - (abs(x) > one) * one))
    shade = np.where(flower < .17, .40 + .45 * np.cos(turn * 5) ** 2 * np.clip(flower / .1, 0, 1), shade)
    splay = arch(x, y, 0, 1.45, 16.9, 13.7, 1.5)
    d = np.minimum(arch(x, y, -.50, .43, 16.7, 15.0, 1.5), arch(x, y, .50, .43, 16.7, 15.0, 1.5))
    d = np.minimum(d, foils(x, y, 0, 17.72, .36, 4, np.pi / 4))
    shade = np.where(splay < 0, np.clip(.50 + .16 * x, .3, .75), shade)
    shade = np.where(d < .3, carve(np.where(splay < 0, d, .5), .09), shade)
    shade = roll(shade, splay - .05, .07)
    for at in (9.3, 13.35):
        shade = roll(shade, y - at, .10, 1.1)
    glass = np.zeros(x.shape + (3,))
    light = (d < .03) & (y < 17.45)
    glass[light] = glaze((x[light] - np.sign(x[light]) * .5) / .43, (y[light] - 15.) / .43, 900)
    head = (d < .03) & (y >= 17.35)
    glass[head] = roundel(x, y, 0, 17.72, .36, 910)[head]
    save("wells-wall", glass, through(d, px), shade)


def wells_aisle():
    """The wall of an aisle, 4.9 by 9 m."""
    x, y = grid(256, 480, 4.9, 9., -2.45)
    px = 4.9 / (256 * FINE)
    d = np.minimum(arch(x, y, -.60, .52, 5.9, 2.9, 1.6), arch(x, y, .60, .52, 5.9, 2.9, 1.6))
    d = np.minimum(d, foils(x, y, 0, 7.1, .44, 4, np.pi / 4))
    frame = arch(x, y, 0, 1.30, 6.0, 2.7, 1.6)
    shade = np.where(d < .3, carve(d, .10), np.where(frame > 0, ashlar(x, y, .54), .60))
    shade = roll(roll(roll(shade, frame - .08, .09), frame - .26, .08), y - 2.45, .10, 1.1)
    glass = np.zeros(x.shape + (3,))
    light = (d < .03) & (y < 6.75)
    glass[light] = glaze((x[light] - np.sign(x[light]) * .6) / .52, (y[light] - 2.9) / .52, 920)
    head = (d < .03) & (y >= 6.62)
    glass[head] = roundel(x, y, 0, 7.1, .44, 930)[head]
    save("wells-aisle", glass, through(d, px), shade)


def jesse(u, v, seed, tiers):
    """A light of the tree of Jesse: in each tier somebody in green and gold, under a tall canopy, in the loops of the
    vine. `u` runs from -1 to 1 across, `v` up in the same units. Drawn after the window, not copied from a photograph."""
    tall = 4.1
    tier = np.floor(v / tall)
    t = v - tier * tall
    odd = (tier + seed) % 2
    sway = .10 * np.sin(t * 1.9 + seed * 2.3 + tier)
    a = u - sway * (t < 2.4)
    kind = np.zeros(u.shape, int)                                       # 0 is the ground, in the mic's own color.
    vine = abs(np.hypot(u / .74, (t - 1.45) / 1.42) - 1) < .055
    kind[vine] = 5
    kind[(np.hypot(abs(u) - .60, (t - .55 - 1.75 * (t > 1.4))) < .13)] = 4
    robe = (t > .34) & (t < 1.95) & (abs(a) < np.where(t < 1.45, .44 - .07 * (t - .34), .37 * np.sqrt(np.clip(1 - ((t - 1.45) / .50) ** 2, 0, 1))))
    kind[robe] = 1
    kind[robe & (a * (1 - 2 * odd) > .06 + .16 * np.sin(t * 2.6 + seed))] = 2
    kind[np.hypot(a, t - 2.13) < .37] = 3
    kind[np.hypot(a / .85, t - 2.11) < .22] = 6
    kind[(abs(a) < .20) & (t > 2.28) & (t < 2.46 + .07 * np.cos(a * 47))] = 5
    kind[(abs(abs(a) - .30) < .10) & (abs(t - 1.25 - .5 * abs(a)) < .075)] = 6
    gable = 3.62 - 1.55 * abs(u)                                       # The canopy: a gable, and pinnacles beside it.
    kind[(t > 2.62) & (t < gable) & (t > 2.62 + .42 * np.sqrt(np.clip(1 - (u / .62) ** 2, 0, 1)))] = 6
    kind[(t > 2.80) & (abs(abs(u) - .62) < .085) & (t < 3.86 - 3 * abs(abs(u) - .62))] = 5
    kind[np.hypot(u, t - 3.26) < .13] = 0
    kind[t < .27] = 6                                                  # The name.
    rim = abs(u) > .83
    block = np.floor(v / .30)
    kind[rim] = np.where((block + (u > 0)) % 2 == 0, 3, 0)[rim]
    who, gap = cells(u, v, .24, 70 + seed)
    ink = (t < .27) & (t > .08) & (abs(np.sin(u * 23 + tier * 5 + seed)) < .42) & ~rim
    glass = np.array([(1., 0, 0), (0, 1., 0), (.10, .55, .50), (.22, .85, 0), (0, .9, .1), (0, .35, .75), (0, .05, 1.)])[kind]
    tone = np.where(kind == 0, .50 + .45 * who, .72 + .28 * who)
    tone *= np.where((kind == 1) | (kind == 2), .80 + .20 * np.sin(a * 24 + 2 * np.sin(t * 3)), 1)
    edge = np.zeros(u.shape, bool)                                     # Lead runs wherever the glass changes.
    edge[:, 1:] |= kind[:, 1:] != kind[:, :-1]
    edge[1:] |= kind[1:] != kind[:-1]
    lead = np.where(edge | (abs(v / 1.02 - np.round(v / 1.02)) < .022), .12, 1) * np.where(kind == 0, np.clip(gap / .09, .25, 1), 1)
    glass = np.where((tier < tiers)[..., None], glass * (tone * lead * np.where(ink, .15, 1))[..., None], mosaic(u, v, .22, 80 + seed))
    return glass


def wells_west():
    """The east end, 10 by 20.4 m: the Golden Window, a tree of Jesse in seven lights. The three in the middle rise
    higher, and a net of small openings fills the head."""
    x, y = grid(704, 1436, 10., 20.4, -5.)
    px = 10. / (704 * FINE)
    k = np.clip(np.round(x / 1.10), -3, 3)
    cx, tall = k * 1.10, abs(k) < 1.5
    d = np.where(tall, arch(x, y, cx, .46, 11.5, 4.6, 1.7), arch(x, y, cx, .46, 9.9, 4.6, 1.7))
    pieces = [(2.75, 11.55, .44, 4, np.pi / 4), (2.02, 12.75, .44, 6, 0), (.95, 13.95, .45, 6, np.pi / 6), (0, 13.95, .45, 6, np.pi / 6), (.55, 13.05, .30, 4, 0), (.48, 14.78, .24, 4, 0), (1.84, 11.25, .17, 4, 0), (3.35, 10.95, .16, 3, 0)]
    for a, b, r, n, turn in pieces:
        d = np.minimum(d, foils(abs(x), y, a, b, r, n, turn))
    frame = arch(x, y, 0, 3.88, 10.4, 4.4, 1.12)
    d = np.where(frame > -.05, np.maximum(d, .2), d)
    shade = np.where(frame > 0, ashlar(x, y, .52), .62)
    shade = np.where((d < .3) & (frame < 0), carve(d, .09), shade)
    for at, wide in ((.10, .11), (.34, .10), (.56, .08)):
        shade = roll(shade, frame - at, wide)
    # Under it a row of niches, with somebody in each.
    row = (y > 1.6) & (y < 4.1)
    for n in range(9):
        cx_ = (n - 4) * 1.08
        i = np.ix_(row.any(1), abs(x[0] - cx_) < .54)
        a, b, s = x[i], y[i], shade[i]
        hole = arch(a, b, cx_, .38, 3.1, 1.75, 1.5)
        s = statue(np.where(hole < 0, .14, s), a, b, cx_, 1.8, 1.65, n * 1.9)
        shade[i] = roll(s, hole - .04, .05, 1.1)
    shade = roll(roll(shade, y - 4.25, .10, 1.1), y - 1.5, .10, 1.1)
    glass = np.zeros(x.shape + (3,))
    for n in range(-3, 4):
        i = np.ix_((y[:, 0] > 4.4) & (y[:, 0] < 12.5), abs(x[0] - n * 1.10) < .50)
        a, b = x[i], y[i]
        mine = (d[i] < .03) & (b < (12.35 if abs(n) < 2 else 10.75))
        glass[i] = np.where(mine[..., None], jesse((a - n * 1.10) / .46, (b - 4.6) / .46, n + 3, 4 if abs(n) < 2 else 3), glass[i])
    for m, (a, b, r, n, turn) in enumerate(pieces):
        c = np.hypot(abs(x) - a, y - b) < r
        glass[c] = roundel(abs(x), y, a, b, r, 960 + m)[c]
    save("wells-west", glass, through(d, px), shade)


def wells_small():
    """What a good line throws on the dust here: one of the angels' openings from the head of the window."""
    x, y = grid(320, 320, 2., 2., -1., -1.)
    d = foils(x, y, 0, 0, .92, 6, np.pi / 6)
    save("wells-small", roundel(x, y, 0, 0, .92, 990), through(d, 2. / (320 * FINE)), carve(d, .05))


# The north rose of Amiens, about 1300, with a star of five points in the middle, and that of Notre-Dame, about 1250.
# The stone and the glass both come from photographs.

def rose(name, warm=False):
    x, y = grid(768, 768, 2., 2., -1., -1.)
    glass, stone, shade = window(name + "-window", x, -y, warm)
    if name == "amiens":   # The five thin ribs of the star, which the photograph hardly shows. One point is down.
        r, t = np.hypot(x, y + .005), np.arctan2(y + .005, x)
        for k in range(5):
            a = -np.pi / 2 + k * TAU / 5
            d = abs(x * np.cos(a) + (y + .005) * np.sin(a) + .40 * np.cos(TAU / 5))
            along = abs(-x * np.sin(a) + (y + .005) * np.cos(a)) < .40 * np.sin(TAU / 5) + .01
            stone = np.where(along, np.maximum(stone, np.clip((.013 - d) / .004, 0, 1)), stone)
            shade = np.where(along, roll(shade, d, .014, 1.05), shade)
    save(name + "-great", glass, stone, shade)


def amiens_great():
    rose("amiens", True)


def paris_great():
    rose("paris")


def amiens_wall():
    """One bay from 20.5 to 41.5 m: the band of leaves, a gallery in two groups of three arches, and four lights with
    a rose over each pair and a large one over them all."""
    x, y = grid(320, 908, 7.4, 21., -3.7, 20.5)
    px = 7.4 / (320 * FINE)
    shade = ashlar(x, y, .58)
    side = np.where(x < 0, -1.70, 1.70)
    a = x - side
    k = np.clip(np.round(a / .96), -1, 1) * .96
    over = arch(a, y, 0, 1.44, 23.95, 21.6, 1.9)
    holes = np.minimum(arch(a, y, k, .37, 23.95, 21.6, 1.7), foils(a, y, 0, 25.45, .60, 3, np.pi / 2))
    shade = np.where(over < 0, .50, shade)
    shade = np.where(holes < .3, carve(np.where(over < .1, holes, .5), .07), shade)
    shade = np.where((holes < 0) & (over < 0), .05, shade)
    shade = roll(roll(shade, over - .06, .08), over - .22, .06)
    shade = np.where((y > 20.72) & (y < 21.4), leaves(x, y, .20, 3), shade)
    n = np.where(abs(x) < 1.4, np.sign(x) * .70, np.sign(x) * 2.1)
    d = arch(x, y, n, .60, 34.6, 28.2, 1.7)
    d = np.minimum(d, foils(abs(x), y, 1.40, 36.55, .62, 4, np.pi / 4))
    d = np.minimum(d, foils(x, y, 0, 38.65, 1.12, 8, np.pi / 8))
    frame = arch(x, y, 0, 2.92, 35.0, 27.9, 1.75)
    d = np.where(frame > -.04, np.maximum(d, .3), d)
    shade = np.where(frame < 0, .60, shade)
    shade = np.where((d < .3) & (frame < 0), carve(d, .09), shade)
    shade = roll(roll(shade, frame - .08, .10), frame - .28, .08)
    for at in (21.5, 27.35):
        shade = roll(shade, y - at, .10, 1.1)
    glass = np.zeros(x.shape + (3,))
    light = (d < .03) & (y < 36.0)
    glass[light] = glaze((x[light] - n[light]) / .60, (y[light] - 28.2) / .60, 1100)
    pair = (d < .03) & (np.hypot(abs(x) - 1.40, y - 36.55) < .66)
    glass[pair] = roundel(abs(x), y, 1.40, 36.55, .62, 1110)[pair]
    big = (d < .03) & (np.hypot(x, y - 38.65) < 1.16)
    glass[big] = roundel(x, y, 0, 38.65, 1.12, 1120)[big]
    save("amiens-wall", glass, through(d, px), shade)


def amiens_aisle():
    """The wall of an aisle from 7 to 17.5 m."""
    x, y = grid(256, 363, 7.4, 10.5, -3.7, 7.)
    px = 7.4 / (256 * FINE)
    n = np.where(x < 0, -1.0, 1.0)
    d = np.minimum(arch(x, y, n, .88, 13.0, 6., 1.7), foils(x, y, 0, 15.35, .80, 6, np.pi / 6))
    frame = arch(x, y, 0, 2.10, 13.4, 6., 1.75)
    d = np.where(frame > -.04, np.maximum(d, .3), d)
    shade = np.where(d < .3, carve(d, .10), np.where(frame > 0, ashlar(x, y, .54), .60))
    shade = roll(roll(shade, frame - .08, .10), frame - .30, .08)
    glass = np.zeros(x.shape + (3,))
    light = (d < .03) & (y < 14.6)
    glass[light] = glaze((x[light] - n[light]) / .88, (y[light] - 7.) / .88, 1200)
    head = (d < .03) & (np.hypot(x, y - 15.35) < .85)
    glass[head] = roundel(x, y, 0, 15.35, .80, 1210)[head]
    save("amiens-aisle", glass, through(d, px), shade)


def amiens_west():
    """The north end from 9 to 42.3 m: the rose and the lights below it, and one more gallery of lights."""
    x, y = grid(640, 1665, 12.8, 33.3, -6.4, 9.)
    glass, stone, shade = window("amiens-window", x / 5.2, (32.4 - y) / 5.2, True)
    r = np.hypot(x, y - 32.4) / 5.2
    out = np.where(y > 32.4, r > 1.015, abs(x) > 5.46) | (y > 38.) | (y < 23.55)
    low = window("amiens-gallery", x / 5.75, (23.55 - y) / 5.75, True)
    down = (y < 23.55) & (y > 16.45)
    glass = np.where(down[..., None], low[0], np.where(out[..., None], 0, glass))
    stone = np.where(down, low[1], np.where(out, 1, stone))
    shade = np.where(down, low[2], np.where(out, ashlar(x, y, .55), shade))
    ring = np.where(y > 32.4, np.hypot(x, y - 32.4) - 5.2, abs(x) - 5.46)
    for at, wide in ((.12, .12), (.38, .10), (.62, .09)):
        shade = np.where(y > 23.6, roll(shade, ring - at, wide), shade)
    n = np.clip(np.round(x / 2.1), -2, 2) * 2.1
    blind = arch(x, y, n, .86, 13.4, 9., 1.8)
    shade = np.where(y < 16.2, roll(np.where(blind < 0, .34, shade), blind - .05, .08), shade)
    save("amiens-west", glass, stone, shade)


def paris_wall():
    """One bay from 17.6 to 32 m: two tall lights under a plain round one, as they were made larger about 1230."""
    x, y = grid(288, 728, 5.7, 14.4, -2.85, 17.6)
    px = 5.7 / (288 * FINE)
    shade = ashlar(x, y, .58)
    n = np.where(x < 0, -.92, .92)
    d = np.minimum(arch(x, y, n, .78, 26.0, 19.8, 1.6), ball(x, y, 0, 28.65, 1.0))
    frame = arch(x, y, 0, 1.98, 26.9, 19.4, 1.65)
    shade = np.where(frame < 0, .60, shade)
    shade = np.where((d < .3) & (frame < 0), carve(d, .10), shade)
    shade = roll(roll(shade, frame - .07, .09), frame - .26, .08)
    shade = roll(shade, y - 18.2, .10, 1.1)
    glass = np.zeros(x.shape + (3,))
    light = (d < .03) & (y < 27.5)
    glass[light] = glaze((x[light] - n[light]) / .78, (y[light] - 19.8) / .78, 1300)
    head = (d < .03) & (np.hypot(x, y - 28.65) < 1.04)
    glass[head] = roundel(x, y, 0, 28.65, 1.0, 1310)[head]
    save("paris-wall", glass, through(d, px), shade)


def paris_aisle():
    """The wall behind the gallery, from 10.3 to 17.2 m."""
    x, y = grid(256, 310, 5.7, 6.9, -2.85, 10.3)
    px = 5.7 / (256 * FINE)
    n = np.where(x < 0, -.70, .70)
    d = np.minimum(arch(x, y, n, .58, 13.6, 11.4, 1.6), foils(x, y, 0, 15.35, .62, 6, np.pi / 6))
    frame = arch(x, y, 0, 1.50, 14.2, 11.1, 1.6)
    shade = np.where(d < .3, carve(d, .09), np.where(frame > 0, ashlar(x, y, .54), .60))
    shade = roll(shade, frame - .07, .09)
    glass = np.zeros(x.shape + (3,))
    light = (d < .03) & (y < 14.7)
    glass[light] = glaze((x[light] - n[light]) / .58, (y[light] - 11.4) / .58, 1400)
    head = (d < .03) & (np.hypot(x, y - 15.35) < .66)
    glass[head] = roundel(x, y, 0, 15.35, .62, 1410)[head]
    save("paris-aisle", glass, through(d, px), shade)


def paris_west():
    """The north end from 7 to 33 m: the rose in its square of stone, the eighteen lights, and three blind arches."""
    x, y = grid(640, 1342, 12.4, 26., -6.2, 7.)
    glass, stone, shade = window("paris-window", x / 5.75, (25.4 - y) / 5.75)
    r = np.hypot(x, y - 25.4) / 5.75
    out = np.where(y > 25.4, r > 1.02, False) | (y > 31.3) | (y < 25.4 - 1.82 * 5.75)
    glass, stone, shade = np.where(out[..., None], 0, glass), np.where(out, 1, stone), np.where(out, ashlar(x, y, .55), shade)
    ring = np.where(y > 25.4, np.hypot(x, y - 25.4) - 5.87, abs(x) - 5.95)
    shade = np.where(y > 19.4, roll(roll(shade, ring - .10, .10), ring - .30, .08), shade)
    for at in (19.2, 14.75):
        shade = roll(shade, y - at, .13, 1.1)
    n = np.clip(np.round(x / 3.9), -1, 1) * 3.9
    blind = arch(x, y, n, 1.45, 10.4, 7., 1.7)
    shade = np.where(y < 14.4, roll(roll(np.where(blind < 0, .34, shade), blind - .06, .09), blind - .28, .08), shade)
    save("paris-west", glass, stone, shade)


if __name__ == "__main__":
    for name in sys.argv[1:]:
        globals()[name.replace("-", "_")]()
