#!/usr/bin/env python3
"""Draws the cathedral's pictures with compass and straightedge: glass.py [FOLDER]

Red, green and blue say how much light comes through glass of the mic's own color, of its accent and of
pale glass. Alpha is stone, lit from the upper left. The stage mixes the colors, so one window serves all mics."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent
FINE = 3   # Points a side for each pixel.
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


def light(x, y, cx, a, spring, low):
    """One light of a window. Its head has three lobes."""
    body = np.maximum(abs(x - cx) - a, np.maximum(y - spring, low - y))
    side = np.minimum(ball(x, y, cx - .42 * a, spring + .10 * a, .60 * a), ball(x, y, cx + .42 * a, spring + .10 * a, .60 * a))
    return np.minimum(np.minimum(body, side), arch(x, y, cx, .60 * a, spring + .62 * a, spring, 2.))


def traceried(x, y, cx, a, spring, low, deep, bar):
    """The openings of a window, by the masons' own rule: two arches as wide as half of this one share its
    springing, and the circle that touches all of them has a quarter of its width as its radius."""
    if deep == 0:
        return light(x, y, cx, a - bar, spring, low)
    r, up = a / 2, a * np.sqrt(1.25)
    d = foils(x, y, cx, spring + up, r - bar * 1.15, 8 if deep == 2 else 4, np.pi / 8 if deep == 2 else np.pi / 4)
    for s in (-1, 1):
        d = np.minimum(d, traceried(x, y, cx + s * a / 2, a / 2, spring, low, deep - 1, bar * .74))
        # The spandrels beside the circle are open too.
        d = np.minimum(d, ball(x, y, cx + s * a * .60, spring + a * 1.02, a * .085))
    return np.minimum(d, ball(x, y, cx, spring + a * .47, a * .075))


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


def glaze(u, v, seed):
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
    d = np.where(k % 2 == 0, np.hypot(u, w) - .72, np.minimum(np.minimum(np.hypot(u - .33, w), np.hypot(u + .33, w)), np.minimum(np.hypot(u, w - .40), np.hypot(u, w + .40))) - .40)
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
    Image.fromarray((np.clip(small, 0, 1) * 255 + .5).astype("u1"), "RGBA").save(OUT / f"{name}.webp", lossless=True, exact=True, quality=100, method=6)
    print(name, w, h, (OUT / f"{name}.webp").stat().st_size // 1000, "kB")


def through(d, px):
    return np.clip(d / px + .5, 0, 1)


def wall():
    """One bay above the arches, 7 by 17 metres: a glazed triforium and a window of four lights."""
    x, y = grid(448, 1088, 7., 17.)
    x = x - 3.5
    px = 7. / (448 * FINE)
    a, spring, low = 2.62, 10.4, 4.9
    d = traceried(x, y, 0, a, spring, low, 2, .15)
    for k in range(4):
        d = np.minimum(d, light(x, y, (k - 1.5) * 1.34, .52, 2.35, .75))
    frame = arch(x, y, 0, a + .16, spring, low - .2)
    shade = carve(d, .11)
    # Rolls around the window, a string course over and under the triforium, and coursed stone between.
    for edge in (frame - .16, frame - .42):
        shade = np.where(abs(edge) < .13, .55 + .40 * np.cos(edge / .13 * np.pi / 2) * np.where(x * 1. < 0, .7, 1.1), shade)
    for at in (.30, 3.95, 4.55):
        e = (y - at) / .16
        shade = np.where(abs(e) < 1, np.clip(.60 + .42 * e, .15, 1), shade)
    row = np.floor(y / .42)
    seam = np.minimum(abs(y / .42 - np.round(y / .42)) * .42, abs((x / .9 + .5 * (row % 2)) - np.round(x / .9 + .5 * (row % 2))) * .9)
    plain = (frame > .58) & (d > .13) & ~((y > .1) & (y < 4.75))
    shade = np.where(plain, .56 + .09 * chance(row, np.floor(x / .9 + .5 * (row % 2))) - .13 * (seam < .022), shade)
    glass = np.zeros(x.shape + (3,))
    n = 0
    for k in range(4):
        cx, half = (k - 1.5) * a / 2, a / 4 - .05
        mine = (abs(x - cx) < a / 4) & (y < spring + 1.2) & (y > low - .1)
        glass[mine] = glaze((x[mine] - cx) / half, (y[mine] - low) / half, 100 * k + 3)
    head = (y >= spring + .25) & (np.hypot(x, y - spring - a * 1.118) < a * .52)
    ang, rad = np.arctan2(y - spring - a * 1.118, x), np.hypot(x, y - spring - a * 1.118)
    glass[head] = glaze((rad[head] / (a * .5) * 2 - 1.05), ang[head] * 8 / np.pi * .93, 77)
    rest = ~head & (y > spring + .55)
    glass[rest] = glaze(x[rest] / .42, y[rest] / .42, 55)
    tri = y < 4
    glass[tri] = glaze(((x[tri] / 1.34) % 1 - .5) * 2.4, y[tri] / .55, 9) * .42
    save("wall", glass, through(d, px), shade)


def aisle():
    """The wall of an aisle, 7 by 13 metres: a window of two lights over a blind arcade."""
    x, y = grid(384, 720, 7., 13.)
    x = x - 3.5
    px = 7. / (384 * FINE)
    a, spring, low = 1.95, 7.0, 3.1
    d = traceried(x, y, 0, a, spring, low, 1, .14)
    frame = arch(x, y, 0, a + .14, spring, low - .2)
    shade = carve(d, .10)
    for edge in (frame - .16, frame - .40):
        shade = np.where(abs(edge) < .13, .55 + .42 * np.cos(edge / .13 * np.pi / 2), shade)
    row = np.floor(y / .42)
    plain = (frame > .55) & (d > .1)
    shade = np.where(plain, .50 + .08 * chance(row, np.floor(x / .9 + .5 * (row % 2))), shade)
    blind = np.full(x.shape, 9.)
    for k in range(5):
        blind = np.minimum(blind, light(x, y, (k - 2) * 1.4, .52, 1.75, .45))
    under = y < 2.75
    shade = np.where(under, np.where(blind < 0, .26, carve(blind, .12)), shade)
    e = (y - 2.8) / .14
    shade = np.where(abs(e) < 1, np.clip(.60 + .4 * e, .15, 1), shade)
    glass = np.zeros(x.shape + (3,))
    for s in (-1, 1):
        mine = (np.sign(x) == s) & (y < spring + 1.1)
        glass[mine] = glaze((x[mine] - s * a / 2) / (a / 2 - .10), (y[mine] - low) / (a / 2 - .1), 300 + s)
    head = y >= spring + 1.1
    ang, rad = np.arctan2(y - spring - a * 1.118, x), np.hypot(x, y - spring - a * 1.118)
    glass[head] = glaze(rad[head] / (a * .5) * 2 - 1.05, ang[head] * 6 / np.pi * .93, 71)
    save("aisle", glass, through(d, px), shade)


# Between these rings the rose may turn: each part has twelve members, so it falls back into place.
RINGS = (.165, .555, .775)


def rose():
    """The great window at the end, twelvefold, 2 by 2 units."""
    x, y = grid(1024, 1024, 2., 2., -1., -1.)
    px = 2. / (1024 * FINE)
    r, t = np.hypot(x, y), np.arctan2(y, x)
    part = 2 * np.pi / 12
    t1 = (t + part / 2) % part - part / 2
    u, v = r * np.cos(t1), r * np.sin(t1)            # One petal, lying along u.
    t2 = t % part - part / 2
    p, q = r * np.cos(t2), r * np.sin(t2)            # The gap between two petals.
    d = foils(x, y, 0, 0, .142, 6, 0)
    widen = .018 + .115 * (u - .19) / .30
    petal = np.maximum(abs(v) - widen, np.maximum(.20 - u, u - .43))
    d = np.minimum(d, petal)
    d = np.minimum(d, np.minimum(np.minimum(ball(u, v, .445, .048, .062), ball(u, v, .445, -.048, .062)), ball(u, v, .478, 0, .058)))
    d = np.minimum(d, foils(p, q, .492, 0, .040, 3, np.pi))
    d = np.minimum(d, foils(u, v, .665, 0, .092, 4, np.pi / 4))
    d = np.minimum(d, foils(p, q, .715, 0, .042, 3, 0))
    d = np.minimum(d, foils(p, q, .612, 0, .036, 3, np.pi))
    half = part / 2
    t3 = t % half - half / 2
    m, n = r * np.cos(t3), r * np.sin(t3)
    d = np.minimum(d, np.maximum(abs(n) - .088, np.maximum(.795 - m, m - .86)))
    d = np.minimum(d, np.minimum(np.minimum(ball(m, n, .865, .045, .046), ball(m, n, .865, -.045, .046)), ball(m, n, .898, 0, .043)))
    shade = carve(d, .016)
    for ring in RINGS:
        e = (r - ring) / .017
        shade = np.where(abs(e) < 1, .50 + .48 * np.sqrt(np.clip(1 - e * e, 0, 1)) * (.8 + .2 * (y - x) / np.maximum(r, .01)), shade)
        d = np.where(abs(e) < 1, .1, d)
    e = (r - .968) / .028
    shade = np.where(abs(e) < 1, .45 + .5 * np.sqrt(np.clip(1 - e * e, 0, 1)) * (.8 + .2 * (y - x) / np.maximum(r, .01)), shade)
    glass = np.zeros(x.shape + (3,))
    for lo, hi, across, along, seed in ((0, RINGS[0], .075, 6, 500), (RINGS[0], RINGS[1], 0, 0, 510), (RINGS[1], RINGS[2], .10, 12, 520), (RINGS[2], 1.1, .06, 24, 530)):
        mine = (r >= lo) & (r < hi)
        if across == 0:
            glass[mine] = glaze(v[mine] / (.022 + np.clip(widen[mine], .02, .2)), (u[mine] - .2) / .10, seed)
        else:
            glass[mine] = glaze(((r - lo) / (hi - lo) * 2 - 1)[mine], (t[mine] * along / np.pi) * .93, seed)
    centre = r < .05
    glass[centre] = (.1, .1, 1.)
    # The square around it is carved as well.
    corner = np.full(x.shape, 9.)
    cx, cy = abs(x), abs(y)
    corner = np.minimum(corner, foils(cx, cy, .855, .855, .105, 3, -3 * np.pi / 4))
    corner = np.minimum(corner, np.minimum(foils(cx, cy, .925, .62, .048, 3, 0), foils(cx, cy, .62, .925, .048, 3, np.pi / 2)))
    corner = np.minimum(corner, np.minimum(ball(cx, cy, .955, .50, .022), ball(cx, cy, .50, .955, .022)))
    shade = np.where(r > .996, carve(corner, .03) * np.where(corner < 0, .12, 1), shade)
    stone = np.where(r > .996, 1, through(d, px))
    save("rose", glass * (r < .99)[..., None], stone, shade)


def door():
    """The outside of an altar wing, 2 by 2 units: gilded tracery over enamel in the mic's color."""
    x, y = grid(512, 512, 2., 2., -1., -1.)
    px = 2. / (512 * FINE)
    d = np.maximum(traceried(x, y, 0, .72, -.34, -.82, 2, .034), -.82 - y)
    for s in (-1, 1):
        d = np.minimum(d, foils(x, y, s * .66, .68, .145, 3, np.pi / 2 - s * np.pi / 6))
        d = np.minimum(d, ball(x, y, s * .44, .80, .035))
    edge = 1 - np.maximum(abs(x), abs(y))
    d = np.where(edge < .10, .05, d)
    shade = carve(d, .028)
    for at, wide in ((.085, .022), (.035, .030)):
        e = (edge - at) / wide
        shade = np.where(abs(e) < 1, .40 + .6 * np.sqrt(np.clip(1 - e * e, 0, 1)), shade)
    bead = np.hypot((x + y) % .08 - .04, (x - y) % .08 - .04)
    shade = np.where((abs(edge - .058) < .012) & (bead < .03), 1., shade)
    # The enamel: a lattice with a gold star in each lozenge.
    u, v = (x + y) / .11, (x - y) / .11
    star = np.hypot(u - np.floor(u) - .5, v - np.floor(v) - .5)
    lattice = np.minimum(abs(u - np.round(u)), abs(v - np.round(v)))
    enamel = np.zeros(x.shape + (3,))
    enamel[..., 0] = .62 + .25 * (chance(np.floor(u), np.floor(v), 900 + 0 * x) - .5)
    stone_ = through(d, px)
    stone_ = np.maximum(stone_, np.maximum(star < .15, lattice < .045) * .75)
    save("door", enamel, stone_, np.where(d > 0, shade, .75))


def smooth(n, power, seed):
    """Noise that repeats, soft or sharp."""
    rng = np.random.default_rng(seed)
    f = np.hypot(*np.meshgrid(np.fft.fftfreq(n), np.fft.fftfreq(n)))
    f[0, 0] = 1
    it = np.fft.ifft2(np.fft.fft2(rng.standard_normal((n, n))) / f ** power).real
    return (it - it.mean()) / it.std()


def stone():
    """Red: a dressed wall, 3.36 metres of it. Green: a floor of lozenges. Blue: drifting dust."""
    n = 512
    fine, wide = smooth(n, .7, 1), smooth(n, 1.5, 2)
    j, i = np.mgrid[0:n, 0:n] / n
    row = np.floor(j * 8)
    col = i * 4 + .5 * (row % 2)
    seam = np.minimum(abs(j * 8 - np.round(j * 8)) / 8, abs(col - np.round(col)) / 4)
    wall_ = .70 + .05 * fine + .05 * wide + .12 * (chance(row, np.floor(col) % 4) - .5) - .22 * np.exp(-(seam / .0035) ** 2)
    a, b = (i + j) * 4, (i - j) * 4
    dark = (np.floor(a) + np.floor(b)) % 2
    fa, fb = abs(a - np.round(a)), abs(b - np.round(b))
    tile = np.where(dark > 0, .80, .42) + .05 * fine + .06 * wide + .10 * (chance(np.floor(a) % 8, np.floor(b) % 8) - .5) - .16 * np.exp(-(np.minimum(fa, fb) / .03) ** 2)
    inner = np.maximum(abs(a - np.floor(a) - .5), abs(b - np.floor(b) - .5))
    tile = np.where((inner < .27) & (dark < 1), .62 + .05 * fine, tile)
    dust = .5 + .20 * smooth(n, 1.7, 3)
    Image.fromarray((np.clip(np.stack([wall_, tile, dust], -1), 0, 1) * 255).astype("u1")).save(OUT / "stone.webp", quality=92, method=6)
    print("stone", (OUT / "stone.webp").stat().st_size // 1000, "kB")


if __name__ == "__main__":
    for draw in (wall, aisle, rose, door, stone):
        draw()
