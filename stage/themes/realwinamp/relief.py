"""Shapes as a relief under one lamp at the upper left, painted four times too large and then made small."""
import math
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import distance_transform_edt, gaussian_filter, gaussian_filter1d, shift

HERE = Path(__file__).resolve().parent
S = 4
LAMP = np.array((-.45, -.75, .62)) / np.linalg.norm((-.45, -.75, .62))
HALF = (LAMP + (0, 0, 1)) / np.linalg.norm(LAMP + (0, 0, 1))
rng = np.random.default_rng(2001)


def face(name, px):
    return ImageFont.truetype(str(HERE.parents[1] / "fonts" / f"{name}.ttf"), px)


def noise(h, w, soft, along=None):
    a = rng.normal(0, 1, (h, w))
    a = gaussian_filter(a, soft) if along is None else gaussian_filter1d(gaussian_filter1d(a, along, axis=1), soft, axis=0)
    return a / a.std()


def curve(pts, steps=12):
    """A smooth closed line through some points."""
    out = []
    for k in range(len(pts)):
        a, b, c, d = (np.array(pts[(k + j) % len(pts)], float) for j in (-1, 0, 1, 2))
        for t in np.linspace(0, 1, steps, endpoint=False):
            out.append(tuple(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3)))
    return out


class Plate:
    """A picture four times too large, with a relief on it."""
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.a, self.alpha = np.zeros((h * S, w * S, 3)), np.zeros((h * S, w * S))
        self.yy, self.xx = np.mgrid[0:h * S, 0:w * S] / S

    def mask(self, paint):
        im = Image.new("L", (self.w * S, self.h * S), 0)
        paint(ImageDraw.Draw(im))
        return np.asarray(im) / 255.

    def box(self, x, y, w, h, r=0):
        return self.mask(lambda d: d.rounded_rectangle([x * S, y * S, (x + w) * S - 1, (y + h) * S - 1], r * S, fill=255))

    def oval(self, x, y, rx, ry=None):
        return self.mask(lambda d: d.ellipse([(x - rx) * S, (y - (ry or rx)) * S, (x + rx) * S, (y + (ry or rx)) * S], fill=255))

    def poly(self, *pts):
        return self.mask(lambda d: d.polygon([(x * S, y * S) for x, y in pts], fill=255))

    def blob(self, *pts):
        return self.poly(*curve(pts))

    def lay(self, mask, tone):
        self.a = self.a * (1 - mask[..., None]) + np.clip(tone, 0, 255) * mask[..., None]

    def raised(self, mask, tone, round_=4., steep=1., gloss=.4, tight=40, bump=0., shadow=2., solid=False):
        """A body with a round edge. `bump` is a relief of its own on top."""
        if solid:
            self.alpha = np.maximum(self.alpha, mask)
        elif shadow:
            self.a *= 1 - .62 * np.clip(gaussian_filter(shift(mask, (shadow * S, shadow * .5 * S), order=0), shadow * S * .7), 0, 1)[..., None]
        t = np.clip(distance_transform_edt(mask > .5) / S / round_, 0, 1)
        up = gaussian_filter(np.sqrt(1 - (1 - t) ** 2) * round_ * steep, S * .35) + bump
        gy, gx = np.gradient(up)
        n = np.stack([-gx * S, -gy * S, np.ones_like(gx)], -1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        lit = np.clip(n @ LAMP / LAMP[2], 0, 2.2)[..., None]
        spark = np.clip(n @ HALF, 0, 1) ** tight - HALF[2] ** tight
        self.lay(mask, np.asarray(tone, float) * (.18 + .82 * lit) + 255 * gloss * np.clip(spark, 0, 1)[..., None])

    def sunk(self, mask, tone, deep=2.):
        """A hollow: shade falls in from the upper left, and the lower lip catches light."""
        wide = gaussian_filter(mask, S * .5)
        for off, much in ((1, 1.7), (-1, .35)):
            lip = np.clip(shift(wide, (off * S * .7, off * S * .45), order=0) - mask, 0, 1)[..., None]
            self.a = self.a * (1 - lip * .5) + (255 if off > 0 else 0) * lip * .5 * min(1, much)
        shade = gaussian_filter(shift(1 - mask, (deep * S * .8, deep * S * .5), order=0, cval=1), deep * S * .6)
        self.lay(mask, np.asarray(tone, float) * (1 - .8 * np.clip(shade, 0, 1))[..., None])

    def glow(self, mask, tone, much, soft):
        self.a = np.minimum(255, self.a + gaussian_filter(mask, soft * S)[..., None] * np.array(tone) * much)

    def knob(self, x, y, r, tone, cap=.72, shine=.55, teeth=0):
        """Turned metal: the light runs over it in two fans."""
        turn, far = np.arctan2(self.yy - y, self.xx - x), np.hypot(self.xx - x, self.yy - y)
        rim = np.clip((r + (.6 * np.sin(turn * teeth) if teeth else 0) - far) * S + .5, 0, 1)
        self.raised(rim, np.array(tone) * .62, r * .22, 1.2, .5, shadow=3)
        fans = .5 + .5 * np.cos(2 * (turn + .95)) ** 3 + .10 * np.sin(far * 9) * (far < r * cap)
        self.raised(self.oval(x, y, r * cap), np.array(tone) * (1 - shine + 1.5 * shine * fans)[..., None], 1.6, 1, .35, shadow=1)

    def words(self, text, x, y, name, px, tone, anchor="ls", cut=None):
        """Lettering. `cut` is the light under engraved letters."""
        ink = lambda dx, dy: self.mask(lambda d: d.text(((x + dx) * S, (y + dy) * S), text, font=face(name, int(px * S)), fill=255, anchor=anchor))  # noqa: E731
        if cut is not None:
            self.lay(ink(.6, .8) * .8, cut)
        self.lay(ink(0, 0), tone)

    def sign(self, kind, x, y, r, tone, cut=None):
        """The marks on the keys."""
        tri = lambda u, k=1: [(u - k * r * .5, y - r), (u + k * r * .8, y), (u - k * r * .5, y + r)]  # noqa: E731
        bar = lambda u, w: [(u, y - r), (u + w, y - r), (u + w, y + r), (u, y + r)]  # noqa: E731
        shapes = {"play": [tri(x)], "stop": [bar(x - r * .9, r * 1.8)], "pause": [bar(x - r * .9, r * .65), bar(x + r * .25, r * .65)], "next": [tri(x - r * .5), bar(x + r * .5, r * .4)],
                  "back": [tri(x + r * .5, -1), bar(x - r * .9, r * .4)], "out": [[(x - r, y + r * .2), (x, y - r), (x + r, y + r * .2)], [(x - r, y + r * .5), (x + r, y + r * .5), (x + r, y + r), (x - r, y + r)]],
                  "up": [[(x - r, y + r * .6), (x, y - r * .7), (x + r, y + r * .6)]], "down": [[(x - r, y - r * .6), (x, y + r * .7), (x + r, y - r * .6)]]}[kind]
        for pts in shapes:
            if cut is not None:
                self.lay(self.poly(*[(u + .6, v + .8) for u, v in pts]) * .8, cut)
            self.lay(self.poly(*pts), tone)

    def hole(self, mask, glare=.10):
        """Glass over the visualizer: open, with a faint reflection across the corner."""
        inner = gaussian_filter(shift(1 - mask, (2 * S, 1.4 * S), order=0, cval=1), 1.6 * S)
        band = ((self.xx - 6) * .8 + self.yy * 1.5 < self.h * .8) * glare * np.clip(1 - self.yy / self.h * 1.3, 0, 1)
        dark = np.clip(inner, 0, 1) * .75
        self.a = np.where(mask[..., None] > .5, np.where((band > dark)[..., None], 255., 0.), self.a)
        self.alpha = self.alpha * (1 - mask) + np.maximum(band, dark) * mask

    def done(self):
        a = np.dstack([self.a, self.alpha * 255])
        a[..., :3] *= self.alpha[..., None]   # So that nothing dark creeps in at the edge.
        small = a.reshape(self.h, S, self.w, S, 4).mean((1, 3))
        small[..., :3] /= np.maximum(small[..., 3:], 1) / 255
        return Image.fromarray(np.clip(small, 0, 255).astype("u1"), "RGBA")


def single(w, h, paint):
    im = Plate(w, h)
    paint(im)
    return im.done()


def pack(parts, wide):
    """All pictures on one sheet, and where each one is."""
    sheet, places, x, y, tall = Image.new("RGBA", (wide, 1200), 0), {}, 0, 0, 0
    for key, im in sorted(parts.items(), key=lambda it: -it[1].height):
        if x + im.width > wide:
            x, y, tall = 0, y + tall, 0
        sheet.paste(im, (x, y))
        places[key] = [x, y, im.width, im.height]
        x, tall = x + im.width, max(tall, im.height)
    return sheet.crop((0, 0, wide, y + tall)), places
