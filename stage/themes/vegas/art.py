#!/usr/bin/env python3
"""Draws the pictures of this theme: python3 art.py. Carpets, street and glass are masks that the shader colors:
red, green and blue say how much of the first, second and third paint there is."""
import math
from pathlib import Path

import cairo
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

HERE = Path(__file__).parent
TAU = math.tau


class Mask:
    """One channel. Whatever leaves it on one side comes back on the other."""

    def __init__(self, w, h, wrap_y=True):
        self.w, self.h, self.wrap_y = w, h, wrap_y
        self.face = cairo.ImageSurface(cairo.FORMAT_A8, w, h)
        self.pen = cairo.Context(self.face)

    def ink(self, shape, much=1., line=None, over=cairo.OPERATOR_OVER):
        for dx in (-self.w, 0, self.w):
            for dy in ((-self.h, 0, self.h) if self.wrap_y else (0,)):
                self.pen.save()
                self.pen.translate(dx, dy)
                shape(self.pen)
                self.pen.restore()
                self.pen.set_operator(over)
                self.pen.set_source_rgba(1, 1, 1, much)
                if line:
                    self.pen.set_line_width(line)
                    self.pen.set_line_cap(cairo.LINE_CAP_ROUND)
                    self.pen.stroke()
                else:
                    self.pen.fill()
        self.pen.set_operator(cairo.OPERATOR_OVER)

    def cut(self, shape, line=None):
        self.ink(shape, 1., line, cairo.OPERATOR_DEST_OUT)

    def tone(self, shape, much):
        """Paint over what is there."""
        self.cut(shape)
        self.ink(shape, much)

    def pixels(self):
        self.face.flush()
        return np.ndarray((self.h, self.face.get_stride()), np.uint8, self.face.get_data())[:, :self.w].copy()


def save(name, *channels):
    Image.fromarray(np.dstack([c if isinstance(c, np.ndarray) else c.pixels() for c in channels])).save(HERE / f"{name}.webp", lossless=True, method=6)


def dot(x, y, r):
    return lambda p: p.arc(x, y, r, 0, TAU)


def path(points, close=True):
    def shape(p):
        p.move_to(*points[0])
        for q in points[1:]:
            p.line_to(*q)
        if close:
            p.close_path()
    return shape


def leaf(x, y, turn, long, wide, bend=.5):
    """A teardrop with a curled tip."""
    def shape(p):
        p.translate(x, y)
        p.rotate(turn)
        p.move_to(0, 0)
        p.curve_to(long * .25, -wide, long * .8, -wide * .9, long, bend * long * .5)
        p.curve_to(long * .7, wide * .1, long * .3, wide * .7, 0, 0)
    return shape


def scroll(x, y, turn, r, side):
    """An acanthus scroll: its stem as (x, y, direction, width), rolling up into an eye."""
    stem = []
    for k in range(140):
        u = k / 139
        a = turn + side * u * TAU * 1.35
        far = r * (1 - u) ** .85 + r * .07
        stem.append((x + far * math.cos(a), y + far * math.sin(a), a + side * math.pi / 2, r * (.035 + .16 * (1 - u) * min(1, u * 6))))
    return stem


def ribbon(stem, much=1.):
    left = [(x - w * math.sin(d), y + w * math.cos(d)) for x, y, d, w in ((x, y, d, w * much) for x, y, d, w in stem)]
    right = [(x + w * math.sin(d), y - w * math.cos(d)) for x, y, d, w in ((x, y, d, w * much) for x, y, d, w in stem)]
    return path(left + right[::-1])


def flower(one, two, three, x, y, r, petals, turn=0.):
    for k in range(petals):
        a = turn + TAU * k / petals
        two.ink(leaf(x, y, a, r, r * .42, .25))
        one.cut(leaf(x, y, a, r * 1.1, r * .5, .25))
        three.ink(leaf(x + r * .2 * math.cos(a), y + r * .2 * math.sin(a), a, r * .62, r * .12, .25))
    three.ink(dot(x, y, r * .2))
    two.cut(dot(x, y, r * .2))
    one.ink(dot(x, y, r * .1))


def carpet_scrolls(n=1024):
    one, two, three = Mask(n, n), Mask(n, n), Mask(n, n)
    for x, y, turn, r, side in ((.27, .28, 2.2, .235, 1), (.76, .33, .4, .2, -1), (.24, .77, 4.4, .2, -1), (.73, .79, 5.4, .235, 1), (.5, .54, 1.2, .1, 1), (.0, .03, 3.4, .12, -1)):
        stem = scroll(x * n, y * n, turn, r * n, side)
        for k in range(4, 118, 9):
            px, py, d, w = stem[k]
            long = r * n * (.86 - .0052 * k)
            for out, size, mask in ((1, 1., one), (-1, .72, two)):
                a = d - side * out * .75
                mask.ink(leaf(px, py, a, long * size, long * .36 * size, .9 * side * out))
                three.ink(leaf(px, py, a, long * size * .7, long * .07 * size, .9 * side * out))
        one.ink(ribbon(stem))
        three.ink(ribbon(stem, .28))
        two.ink(dot(*stem[-1][:2], r * n * .13))
    for x, y, r, petals in ((.5, .16, .10, 7), (.03, .52, .115, 8), (.5, .93, .085, 6), (.99, .8, .05, 5), (.52, .4, .045, 5)):
        flower(one, two, three, x * n, y * n, r * n, petals, x * 9)
    save("scrolls", one, two, three)


def carpet_rounds(n=1024):
    """Beaded medallions like exploding stars, on a lattice."""
    one, two, three = Mask(n, n), Mask(n, n), Mask(n, n)
    for k in range(8):
        for way in (1, -1):
            one.ink(path([(k * n / 8, 0), (k * n / 8 + way * n, n)], False), .45, n * .008)
    for x, y, big in ((.5, .5, 1), (0, 0, .82)):
        x, y, r = x * n, y * n, .37 * n * big
        for mask in (one, two, three):
            mask.cut(dot(x, y, r * 1.12))
        for k in range(24):
            a = TAU * k / 24
            two.ink(dot(x + r * 1.02 * math.cos(a), y + r * 1.02 * math.sin(a), r * .115))
        one.ink(dot(x, y, r))
        two.cut(dot(x, y, r))
        three.ink(dot(x, y, r * .97), 1, r * .035)
        one.cut(dot(x, y, r * .56))
        two.ink(dot(x, y, r * .5))
        for k in range(16):
            a = TAU * k / 16
            c, s = math.cos(a), math.sin(a)
            three.ink(path([(x, y), (x + r * .93 * c, y + r * .93 * s)], False), 1, r * .022)
            for far, size in ((.34, .024), (.52, .036), (.74, .062 if k % 2 else .044)):
                three.ink(dot(x + r * far * c, y + r * far * s, r * size))
            one.cut(dot(x + r * .74 * c, y + r * .74 * s, r * .03))
            two.ink(dot(x + r * .74 * c, y + r * .74 * s, r * .03))
            two.ink(leaf(x + r * .6 * math.cos(a + .2), y + r * .6 * math.sin(a + .2), a + .2, r * .32, r * .07, 0))
        three.ink(dot(x, y, r * .13))
    save("rounds", one, two, three)


def glass(n=1024):
    """A ceiling of blown glass flowers, seen from below, lit from behind."""
    dice = np.random.default_rng(4)
    light, hue, rim = Mask(n, n), Mask(n, n), Mask(n, n)
    spots = []
    while len(spots) < 58:
        x, y = dice.random(2)
        r = .075 + .06 * dice.random() if len(spots) < 24 else .035 + .03 * dice.random()
        if all(math.hypot(min(abs(x - a), 1 - abs(x - a)), min(abs(y - b), 1 - abs(y - b))) > (r + c) * .74 for a, b, c in spots):
            spots.append((x, y, r))
        else:
            r = 0
            spots.append((x, y, .03)) if dice.random() < .02 else None
    for x, y, r in spots[::-1]:
        x, y, r = x * n, y * n, r * n
        waves, turn = int(dice.integers(5, 9)), dice.random() * TAU
        edge = [(x + r * (1 + .11 * math.sin(waves * a + turn)) * math.cos(a), y + r * (1 + .11 * math.sin(waves * a + turn)) * math.sin(a)) for a in np.linspace(0, TAU, 90)]
        rim.cut(path(edge))
        light.tone(path(edge), .45)
        hue.tone(path(edge), float(dice.random()) * .98 + .02)
        for k in range(6):
            light.ink(dot(x, y, r * (.85 - .14 * k)), .16)
        for k in range(waves * 3):
            a = TAU * k / (waves * 3) + turn
            rim.ink(path([(x + r * .16 * math.cos(a), y + r * .16 * math.sin(a)), (x + r * .93 * math.cos(a + .2), y + r * .93 * math.sin(a + .2))], False), .3, r * .03)
        rim.ink(path(edge), .85, r * .05)
        rim.ink(dot(x, y, r * .12), .8)
    save("glass", light, hue, rim)


def street(w=4096, h=832):
    """Four house fronts, 32 by 6.5 metres. Red: how light the paint is. Green: lamplight behind panes. Blue: which paint."""
    shade, lamp, paint = Mask(w, h, False), Mask(w, h, False), Mask(w, h, False)
    m = w / 32
    box = lambda x, y, a, b: (lambda p: p.rectangle(x * m, h - (y + b) * m, a * m, b * m))

    def arch(x, y, a, b, point=0.):
        """An opening with a round head, or a pointed one."""
        def shape(p):
            left, right, foot, top = (x - a / 2) * m, (x + a / 2) * m, h - y * m, h - (y + b - a / 2) * m
            p.move_to(left, foot)
            p.line_to(left, top)
            p.curve_to(left, top - a * m * .36, x * m - a * m * .12, top - a * m * (.5 + point * .5), x * m, top - a * m * (.5 + point))
            p.curve_to(x * m + a * m * .12, top - a * m * (.5 + point * .5), right, top - a * m * .36, right, top)
            p.line_to(right, foot)
            p.close_path()
        return shape

    def window(x, y, a, b, point=0., bars=2):
        shade.tone(arch(x, y - .06, a + .3, b + .2, point), .92)
        shade.tone(arch(x, y, a, b, point), .16)
        lamp.ink(arch(x, y, a, b, point), .9)
        for k in range(1, bars):
            for mask in (lamp,):
                mask.cut(box(x - a / 2 + a * k / bars - .025, y, .05, b + 1))
        lamp.cut(box(x - a / 2, y + b * .55, a, .05))
        shade.tone(box(x - a / 2 - .22, y - .16, a + .44, .13), 1)
        shade.tone(box(x - a / 2 - .22, y - .24, a + .44, .07), .3)

    for n, (tone, point, row) in enumerate(((.05, .35, 4), (.35, 0, 3), (.65, .5, 5), (.95, 0, 4))):
        x0 = n * 8
        shade.ink(box(x0, 0, 8, 6.5), .7)
        paint.ink(box(x0, 0, 8, 6.5), tone)
        for y in np.arange(.2, 2.5, .3):                 # Courses of stone below.
            shade.tone(box(x0, y, 8, .03), .5)
        for k in range(3):                              # Shops and one door.
            x = x0 + 1.45 + 2.55 * k
            shade.tone(arch(x, 0, 2.05, 2.55), .95)
            shade.tone(arch(x, 0, 1.75, 2.38), .12)
            lamp.ink(arch(x, .35, 1.6, 1.95), 1)
            for bar in (-.27, .27):
                lamp.cut(box(x + bar * 1.6 - .03, 0, .06, 3))
            lamp.cut(box(x - 1, 1.55, 2, .06))
            for shelf in range(6):                       # Something to buy, never anything you could name.
                lamp.cut(dot((x - .62 + .25 * shelf) * m, h - (.55 + .14 * ((shelf * 5 + n) % 3)) * m, .1 * m))
                lamp.cut(box(x - .69 + .25 * shelf, .3, .14, .25))
        for y, tall in ((2.95, 1.35), (4.9, .95)):
            for k in range(row):
                window(x0 + 8 * (k + .5) / row, y, min(.95, 5.4 / row * .62), tall, point)
        for y, thick in ((2.62, .2), (4.62, .13), (6.18, .32)):   # Cornices with teeth.
            shade.tone(box(x0, y, 8, thick), 1)
            shade.tone(box(x0, y - .07, 8, .07), .28)
            for k in range(26):
                shade.tone(box(x0 + 8 * (k + .25) / 26, y - .13, .15, .09), .9)
        shade.tone(box(x0, 0, .16, 6.5), .95)
        shade.tone(box(x0 + 7.9, 0, .1, 6.5), .25)
    grime = gaussian_filter(np.random.default_rng(1).normal(size=(h, w)), (30, 9), mode="wrap")
    red = shade.pixels() * (1 + .05 * grime / grime.std())
    save("street", np.clip(red, 0, 255).astype(np.uint8), lamp, paint)


def clouds(n=512):
    """Red: heaps of cloud. Green: wisps. Blue: small waves. All of them repeat."""
    dice = np.random.default_rng(11)
    grid = np.hypot(*np.meshgrid(np.fft.fftfreq(n) * n, np.fft.fftfreq(n) * n))
    out = []
    for low, fall in ((2, 2.3), (3, 1.9), (9, 2.2)):
        power = np.where(grid < low, 0, 1 / np.maximum(grid, 1) ** fall)
        field = np.real(np.fft.ifft2(np.fft.fft2(dice.normal(size=(n, n))) * power))
        rank = field.ravel().argsort().argsort().reshape(n, n) / n ** 2
        out.append((rank * 255).astype(np.uint8))
    save("clouds", *out)


def symbols(n=128):
    """Eight things a reel can stop on, on cream."""
    face = cairo.ImageSurface(cairo.FORMAT_RGB24, n * 8, n)
    p = cairo.Context(face)
    p.set_source_rgb(1, .96, .86)
    p.paint()

    def fill(r, g, b):
        p.set_source_rgb(r, g, b)
        p.fill_preserve()
        p.set_source_rgb(.2, .05, .12)
        p.set_line_width(5)
        p.stroke()

    def star(points, big, small):
        for k in range(points * 2):
            a, r = math.pi * k / points - math.pi / 2, small if k % 2 else big
            p.line_to(r * math.cos(a), r * math.sin(a))
        p.close_path()

    def cherry():
        p.move_to(-18, 14); p.curve_to(-10, -20, 10, -36, 22, -40); p.curve_to(18, -20, 20, 0, 20, 18)
        p.set_source_rgb(.1, .5, .2); p.set_line_width(7); p.stroke()
        for x, y in ((-20, 22), (20, 26)):
            p.arc(x, y, 19, 0, TAU); fill(.92, .1, .2)

    def bell():
        p.move_to(-38, 28); p.curve_to(-22, 14, -30, -38, 0, -42); p.curve_to(30, -38, 22, 14, 38, 28); p.close_path(); fill(1, .74, .15)
        p.arc(0, 34, 10, 0, TAU); fill(.85, .45, .1)

    def gem():
        for x, y in ((-26, -28), (26, -28), (44, -4), (0, 42), (-44, -4)):
            p.line_to(x, y)
        p.close_path(); fill(.2, .75, .95)
        p.move_to(-44, -4); p.line_to(44, -4); p.move_to(-14, -4); p.line_to(0, 42); p.line_to(14, -4)
        p.set_line_width(3); p.stroke()

    def crown():
        for x, y in ((-40, 30), (-44, -24), (-20, 2), (0, -38), (20, 2), (44, -24), (40, 30)):
            p.line_to(x, y)
        p.close_path(); fill(1, .72, .1)

    def lemon():
        p.save(); p.rotate(-.5); p.scale(1.35, 1); p.arc(0, 0, 30, 0, TAU); p.restore(); fill(1, .86, .12)

    def horseshoe():
        for r, g, b, wide in ((.2, .05, .12, 26), (.35, .5, .9, 16)):
            p.arc(0, 4, 29, -math.pi * .3, math.pi * 1.3); p.set_source_rgb(r, g, b); p.set_line_width(wide); p.stroke()

    def moon():
        p.arc(0, 0, 40, .9, TAU - .9); p.arc_negative(18, 0, 32, TAU - 1.35, 1.35); p.close_path(); fill(.62, .35, .95)

    for k, draw in enumerate((cherry, lambda: (star(5, 46, 20), fill(1, .3, .55)), bell, gem, crown, lemon, horseshoe, moon)):
        p.save()
        p.rectangle(n * k, 0, n, n)
        p.clip()
        p.translate(n * (k + .5), n / 2)
        draw()
        p.restore()
    face.flush()
    pixels = np.ndarray((n, n * 8, 4), np.uint8, face.get_data())[:, :, 2::-1]
    Image.fromarray(pixels.copy()).save(HERE / "symbols.webp", quality=92, method=6)


def light(w=96, h=192):
    """The floors of the five halls from above, side by side, 20 by 32 metres each. Red is what the lamps throw on them,
    green is neon, blue is how little stands in the way. The places are those in halls.gd. Dark tones get more steps."""
    x, z = np.meshgrid((np.arange(w) + .5) / w * 20 - 10, (np.arange(h) + .5) / h * 32)
    side, arch = abs(x), np.exp(-z / 1.6) + np.exp((z - 32) / 1.6)
    arch = arch * np.clip(5.5 - side, 0, 1)

    def pools(at, places, r):
        return sum(np.exp(-((side - at) ** 2 + (z - place) ** 2) / r ** 2) for place in places)

    def strip(at, wide):
        return np.exp(-((side - at) / wide) ** 2)

    def under(near, far, soft=.35):
        return gaussian_filter(((side > near) & (side < far)).astype(float), (0, soft / 20 * w))

    def machines(every, gap):
        cell = np.floor(z / .82)
        return gaussian_filter(((cell > 0) & (cell < 38) & (cell % every < gap)).astype(float), (3, 0))

    row, few = machines(13, 10), machines(9, 7)
    wall = 1 - .8 * np.clip(side - 7.6, 0, 1.6) / 1.6
    round_ = np.hypot(x, z - 16)
    left = np.where(x > 0, z, z + 1.6)
    halls = [
        (.7 * arch + pools(5.55, (9.84, 20.5), 1.7) + .8 * pools(0, (6.4, 12.8, 19.2, 25.6), 1.5),
         row * (strip(2.7, .8) + .8 * strip(6.5, .7)), wall * (1 - .85 * row * (under(3.4, 4.3) + under(7, 7.9)))),
        (.7 * arch + sum(np.exp(-((side - 3.4) ** 2 + (left - 4 - 8 * k) ** 2) / 2.6) for k in range(5)) + .4 * strip(5.6, .9),
         .5 * strip(2.6, .5), 1 - .5 * strip(5.7, .5)),
        (.7 * arch + 1.1 * pools(3.95, [2.9 + 5.2 * k for k in range(6)], 1.6) + .6 * pools(6.1, [5.5 + 5.2 * k for k in range(5)], 1.2),
         few * strip(7.1, .7), wall * (1 - .8 * pools(3.95, [2.9 + 5.2 * k for k in range(6)], .8))),
        (.6 * arch + .8 * pools(6.6, [2 + 4 * k for k in range(8)], 1.) + .6 * pools(9.4, [4 + 4 * k for k in range(7)], 1.3),
         1.1 * np.exp(-(np.maximum(0, round_ - 5) / 4.2) ** 2), wall * (1 - .7 * np.exp(-((round_ - 6.1) / .4) ** 2))),
        (.7 * arch + pools(4.7, [2.4 + 6.4 * k for k in range(5)], 1.3) + 1.2 * np.exp(-((x - 6.3) ** 2 + (z - 9) ** 2) / 9)
         + 1.2 * np.exp(-((x - 6.3) ** 2 + (z - 21.8) ** 2) / 9) + 1.2 * np.exp(-((x + 6.3) ** 2 + (z - 15.4) ** 2) / 9),
         .8 * strip(9.6, 1.6), wall)]
    save("light", *(np.hstack([np.sqrt(np.clip(hall[k], 0, 1)) * 255 for hall in halls]).round().astype(np.uint8) for k in range(3)))


for draw in (carpet_scrolls, carpet_rounds, glass, street, clouds, symbols, light):
    draw()
