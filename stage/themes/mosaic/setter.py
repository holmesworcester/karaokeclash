"""Sets the pictures in stone, as a mosaicist does, and writes stones.bin for stones.gd.

A figure is a pile of flat shapes. Every shape is filled with rows of stones that follow its outline from
the edge inward, a row of ground-colored stones runs round the outside, and a few rounds of nudging close
the gaps. Each stone knows its place, its turn, its size, its kind of stone and which part of the body
moves it. Run it with python3 (numpy, scipy, Pillow); figures.py holds the drawings."""
import struct
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

R = 400                    # Pixels to a unit while setting.
WIDE, HIGH = 2.6, 1.7      # Of the canvas, in units. The origin is in its middle.
ROOM = 1664                # The most stones in a figure.
KINDS = ["plate", "black", "white", "cream", "tan", "clay", "brown", "ochre", "gold", "coal", "grey", "ash",
         "own_deep", "own", "own_hot", "own_pale", "ground", "leaf", "leaf_hot", "blush"]
KIND = {name: n for n, name in enumerate(KINDS)}


def curve(points, closed=True, steps=14):
    """A smooth line through all the points."""
    p = np.array(points, float)
    n = len(p)
    out = []
    for i in range(n if closed else n - 1):
        a, b, c, d = (p[(i + k) % n] if closed else p[min(max(i + k, 0), n - 1)] for k in (-1, 0, 1, 2))
        t = np.linspace(0, 1, steps, endpoint=False)[:, None]
        out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
    return np.concatenate(out + ([] if closed else [p[-1:]]))


def oval(x, y, rx, ry, turn=0., sides=48):
    a = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    px, py = rx * np.cos(a), ry * np.sin(a)
    return np.stack([x + px * np.cos(turn) - py * np.sin(turn), y + px * np.sin(turn) + py * np.cos(turn)], 1)


def limb(points, widths):
    """A tapering arm along a line. Its widths are full widths at the points."""
    line = curve(points, closed=False)
    way = np.gradient(line, axis=0)
    way /= np.maximum(np.hypot(*way.T), 1e-9)[:, None]
    half = np.interp(np.linspace(0, 1, len(line)), np.linspace(0, 1, len(widths)), widths)[:, None] / 2
    side = np.stack([-way[:, 1], way[:, 0]], 1) * half
    return np.concatenate([line + side, (line - side)[::-1]])


def along(points):
    """How far along a line the nearest place on it is, from 0 to 1."""
    line = curve(points, closed=False)
    far = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(line, axis=0).T))])

    def at(x, y):
        near = np.argmin((np.asarray(x)[..., None] - line[:, 0]) ** 2 + (np.asarray(y)[..., None] - line[:, 1]) ** 2, axis=-1)
        return far[near] / far[-1]
    return at


def cells(points):
    """The canvas pixels inside a shape."""
    im = Image.new("1", (int(WIDE * R), int(HIGH * R)))
    ImageDraw.Draw(im).polygon([((x + WIDE / 2) * R, (y + HIGH / 2) * R) for x, y in points], fill=1)
    return np.array(im)


class Figure:
    def __init__(self, stone=.036, seed=1):
        self.stone = stone
        self.shapes = []
        self.rng = np.random.default_rng(seed)

    def add(self, points, paint, part=0, weight=0., size=1., halo=0, whole=False, flow=None, plate=True):
        """`paint` is a kind of stone or a function of x, y and the row from the shape's own edge. `whole` shapes go on under what covers them."""
        self.shapes.append(dict(mask=cells(points) if not isinstance(points, np.ndarray) or points.dtype != bool else points,
                                paint=paint, part=part, weight=weight, size=size, halo=halo, whole=whole, flow=flow, plate=plate))

    def line(self, points, paint, width=.8, **more):
        """One row of stones along a line."""
        self.add(limb(points, [width * self.stone] * 2), paint, plate=False, **more)

    def set(self):
        every = np.zeros_like(self.shapes[0]["mask"])
        for it in self.shapes:
            every |= it["mask"]
        out = []
        for it in self.shapes:
            if it["halo"]:
                ring = (ndimage.distance_transform_edt(~it["mask"]) < it["halo"] * self.stone * R) & ~every
                out += self.fill(dict(it, mask=ring, paint="ground", size=1., flow=None))
        above = np.zeros_like(every)
        shown = []
        for it in reversed(self.shapes):
            shown.append(it["mask"] if it["whole"] else it["mask"] & ~above)
            above |= it["mask"]
        for it, mask in zip(self.shapes, reversed(shown)):
            out += (self.plates(it, it["mask"]) if it["plate"] else []) + self.fill(dict(it, mask=mask, rim=it["mask"]))
        return np.array(out, "f4")

    def rig(self, it, x, y):
        weight = it["weight"](x, y) if callable(it["weight"]) else np.full(len(x), it["weight"], float)
        return it["part"] + np.clip(weight * .49 + .5, .005, .995)     # A part, and a weight from -1 to 1.

    def plates(self, it, mask):
        """Dark mortar under the stones, so that nothing below shows between them."""
        step = 1.7 * self.stone * R
        deep = ndimage.distance_transform_edt(mask)
        ys, xs = np.meshgrid(np.arange(step / 2, mask.shape[0], step), np.arange(step / 2, mask.shape[1], step), indexing="ij")
        ys, xs = ys.ravel(), xs.ravel()
        keep = deep[ys.astype(int), xs.astype(int)] > step * .62
        x, y = xs[keep] / R - WIDE / 2, ys[keep] / R - HIGH / 2
        side = 1.12 * step / R
        return [[a, b, 0, side, side, 0, .5, r] for a, b, r in zip(x, y, self.rig(it, x, y))]

    def fill(self, it):
        mask, s = it["mask"], self.stone * it["size"] * R
        if mask.sum() < .3 * s * s:
            return []
        deep = ndimage.distance_transform_edt(np.pad(mask, 1))[1:-1, 1:-1]
        soft = ndimage.gaussian_filter(deep, .45 * s)
        gy, gx = np.gradient(soft)
        # A stone looks the same after a quarter turn, so angles are averaged four at a time.
        four = np.exp(4j * np.arctan2(gy, gx)) * np.hypot(gx, gy)
        turn = np.angle(ndimage.gaussian_filter(four.real, .5 * s) + 1j * ndimage.gaussian_filter(four.imag, .5 * s)) / 4
        if it["flow"] is not None:
            turn = np.full_like(turn, it["flow"])
        sites = self.rows(mask, deep, s)
        for step in range(7):
            sites, sizes, areas = self.nudge(mask, turn, sites, s, last=step == 6)
            if step in (2, 4):
                sites = sites[areas > .3 * s * s]
        sites, sizes = sites[areas > .16 * s * s], sizes[areas > .16 * s * s]
        x, y = sites[:, 0] / R - WIDE / 2, sites[:, 1] / R - HIGH / 2
        iy, ix = np.clip(sites[:, 1].astype(int), 0, mask.shape[0] - 1), np.clip(sites[:, 0].astype(int), 0, mask.shape[1] - 1)
        row = ndimage.distance_transform_edt(it["rim"])[iy, ix] / s if "rim" in it else np.zeros(len(x))
        kind = it["paint"](x, y, row) if callable(it["paint"]) else np.full(len(x), KIND[it["paint"]])
        return [list(r) for r in zip(x, y, turn[iy, ix], sizes[:, 0] / R, sizes[:, 1] / R, kind, self.rng.random(len(x)), self.rig(it, x, y))]

    def rows(self, mask, deep, s):
        """Stones a step apart on the lines half a stone, one and a half, two and a half from the edge."""
        sites = []
        for k in range(200):
            level = (k + .5) * s
            ys, xs = np.nonzero(np.abs(deep - level) < .75)
            if not len(xs):
                if level > deep.max():
                    break
                continue
            left = np.stack([xs, ys], 1).astype(float)
            now = left[0]
            while len(left):
                sites.append(now)
                far = np.hypot(*(left - now).T)
                left, far = left[far > .93 * s], far[far > .93 * s]
                if len(left):
                    now = left[np.argmin(far)]
        if not sites:
            ys, xs = np.nonzero(mask)
            pick = self.rng.choice(len(xs), max(1, int(mask.sum() / s / s)), replace=False)
            sites = np.stack([xs[pick], ys[pick]], 1).astype(float)
        return np.array(sites)

    def nudge(self, mask, turn, sites, s, last):
        """Give each pixel to its nearest stone, as a turned square, and move the stones to the middle of what they have."""
        best = np.full(mask.shape, np.inf)
        owner = np.full(mask.shape, -1)
        n = int(1.35 * s) + 1
        iy, ix = np.clip(sites[:, 1].astype(int), 0, mask.shape[0] - 1), np.clip(sites[:, 0].astype(int), 0, mask.shape[1] - 1)
        angle = turn[iy, ix]
        cos, sin = np.cos(angle), np.sin(angle)
        for k in range(len(sites)):
            y0, y1, x0, x1 = max(iy[k] - n, 0), iy[k] + n + 1, max(ix[k] - n, 0), ix[k] + n + 1
            dy, dx = np.ogrid[y0 - sites[k, 1]:min(y1, mask.shape[0]) - sites[k, 1], x0 - sites[k, 0]:min(x1, mask.shape[1]) - sites[k, 0]]
            dy, dx = dy[:min(y1, mask.shape[0]) - y0], dx[:, :min(x1, mask.shape[1]) - x0]
            far = np.maximum(np.abs(dx * cos[k] + dy * sin[k]), np.abs(dy * cos[k] - dx * sin[k])) + .05 * np.hypot(dx, dy)
            near = far < best[y0:y1, x0:x1]
            best[y0:y1, x0:x1][near] = far[near]
            owner[y0:y1, x0:x1][near] = k
        ys, xs = np.nonzero(mask & (owner >= 0))
        own = owner[ys, xs]
        count = np.bincount(own, minlength=len(sites))
        safe = np.maximum(count, 1)
        mid = np.stack([np.bincount(own, xs, len(sites)), np.bincount(own, ys, len(sites))], 1) / safe[:, None]
        mid[count == 0] = sites[count == 0]
        dx, dy = xs - mid[own, 0], ys - mid[own, 1]
        u, v = dx * cos[own] + dy * sin[own], dy * cos[own] - dx * sin[own]
        sizes = np.sqrt(12 * np.stack([np.bincount(own, u * u, len(sites)), np.bincount(own, v * v, len(sites))], 1) / safe[:, None] + .5)
        if last:
            mid = sites * .3 + mid * .7
        return mid, np.clip(sizes, .3 * s, 1.45 * s), count


def write(figures, path):
    """Two rows of a floating-point picture for each figure: where each stone lies, and what it is."""
    rows = np.zeros((2 * len(figures), ROOM, 4), "f4")
    for n, stones in enumerate(figures.values()):
        if len(stones) > ROOM:
            raise SystemExit(f"{list(figures)[n]} has {len(stones)} stones, and there is room for {ROOM}")
        x, y, turn, w, h, kind, shade, rig = stones.T
        rows[2 * n, :len(stones)] = np.stack([x, y, turn, w], 1)
        rows[2 * n + 1, :len(stones)] = np.stack([h, kind + shade * .98, rig, np.ones(len(stones))], 1)
    counts = [len(s) for s in figures.values()]
    Path(path).write_bytes(struct.pack(f"<{1 + len(counts)}i", len(counts), *counts) + rows.astype("<f4").tobytes())
