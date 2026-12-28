"""A hand that draws: lines with pressure that wander a little, letters that never come out the same twice, brush
strokes with an edge. It draws into four grey layers, which the theme's shader turns into pencil, ink and paint:

  R  how hard the pen presses     G  how much paint there is
  B  when the pen passes          A  when the brush passes          (0 to 1, each piece on its own)
"""
import math

import cairo
import numpy as np
from scipy import ndimage

FINE = 2                                     # Everything is drawn this much larger first.


class Hand:
    def __init__(self, seed):
        self.dice = np.random.default_rng(seed)

    def near(self, much):
        return float(self.dice.normal(0, much))

    def between(self, a, b):
        return float(self.dice.uniform(a, b))

    def wander(self, n, step, reach, much):
        """A smooth random walk around 0 for n points that lie `step` apart."""
        knots = max(4, int(n * step / reach) + 4)
        values = self.dice.normal(0, much, knots)
        at = np.linspace(1, knots - 2, n)
        i = at.astype(int).clip(1, knots - 3)
        f = (at - i)[:, None]
        p = np.stack([values[i - 1], values[i], values[i + 1], values[i + 2]], 1)
        a, b, c, d = p.T
        f = f[:, 0]
        return .5 * (2 * b + (c - a) * f + (2 * a - 5 * b + 4 * c - d) * f**2 + (3 * b - a - 3 * c + d) * f**3)

    def shaky(self, path, much=1., reach=60.):
        """The same path as a hand would draw it: off to the sides in long waves, with a small tremor."""
        path = even(path, 3.)
        if len(path) < 3:
            return path
        side = normals(path)
        off = self.wander(len(path), 3., reach, much) + self.wander(len(path), 3., 11., .16 * much)
        return path + side * off[:, None]


def even(path, step):
    """Points at equal distances along a path."""
    path = np.asarray(path, float)
    gone = np.r_[0, np.cumsum(np.hypot(*np.diff(path, axis=0).T))]
    keep = np.r_[True, np.diff(gone) > 1e-9]
    path, gone = path[keep], gone[keep]
    if len(path) < 2:
        return path
    at = np.linspace(0, gone[-1], max(2, int(gone[-1] / step) + 1))
    return np.stack([np.interp(at, gone, path[:, k]) for k in (0, 1)], 1)


def long(path):
    return float(np.hypot(*np.diff(np.asarray(path, float), axis=0).T).sum())


def normals(path):
    way = np.gradient(path, axis=0)
    way /= np.maximum(np.hypot(*way.T), 1e-9)[:, None]
    return np.stack([-way[:, 1], way[:, 0]], 1)


def smooth(points, closed=False, each=14):
    """A curve through all points."""
    p = np.asarray(points, float)
    p = np.vstack([p[-1], p, p[0], p[1]]) if closed else np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
        for f in np.linspace(0, 1, each, endpoint=False):
            out.append(.5 * (2 * b + (c - a) * f + (2 * a - 5 * b + 4 * c - d) * f**2 + (3 * b - a - 3 * c + d) * f**3))
    out.append(p[-3 if closed else -2] if not closed else out[0])
    return np.array(out)


def rounded(points, r, closed=False, each=9):
    """A path with its corners taken off."""
    p = [np.asarray(q, float) for q in points]
    out = []
    n = len(p)
    for k in range(n):
        if not closed and k in (0, n - 1):
            out.append(p[k])
            continue
        a, b, c = p[k - 1], p[k], p[(k + 1) % n]
        la, lc = np.hypot(*(a - b)), np.hypot(*(c - b))
        cut = min(r, la / 2 if closed or k > 1 else la, lc / 2 if closed or k < n - 2 else lc)
        s, e = b + (a - b) / la * cut, b + (c - b) / lc * cut
        for f in np.linspace(0, 1, each):          # Nearly a quarter of a circle.
            u = .552
            c1, c2 = s + (b - s) * u, e + (b - e) * u
            out.append((1 - f)**3 * s + 3 * (1 - f)**2 * f * c1 + 3 * (1 - f) * f**2 * c2 + f**3 * e)
    if closed:
        out.append(out[0])
    return np.array(out)


def oval(mid, a, b, start=-1.9, turns=1., lean=0., n=90):
    t = np.linspace(start, start + turns * 2 * math.pi, max(8, int(n * abs(turns))))
    p = np.stack([a * np.cos(t), b * np.sin(t)], 1)
    c, s = math.cos(lean), math.sin(lean)
    return p @ np.array([[c, s], [-s, c]]) + np.asarray(mid, float)


class Sheet:
    """One piece of drawing. All sizes are in the piece's own points."""

    def __init__(self, wide, tall, hand, scale=1., corner=(0., 0.)):
        self.wide, self.tall, self.hand, self.scale = wide, tall, hand, scale
        self.corner = np.array(corner, float)        # Where on the big sheet of paper this piece begins.
        self.z = z = scale * FINE
        shape = int(round(tall * z)), int(round(wide * z))
        self.pen, self.paint = np.zeros(shape, "f4"), np.zeros(shape, "f4")
        self.when_pen, self.when_paint = np.full(shape, -1., "f4"), np.full(shape, -1., "f4")
        self.clock = 0.                              # How far the pen has gone. Its unit is points of line.
        self.tips = []                               # [clock, x, y, 0 while it is lifted]

    def _card(self, path, room):
        z = self.z
        lo = np.maximum(np.floor(path.min(0) * z - room), 0).astype(int)
        hi = np.minimum(np.ceil(path.max(0) * z + room), [self.pen.shape[1], self.pen.shape[0]]).astype(int)
        return (None, None) if (hi - lo < 1).any() else (lo, hi - lo)

    def _trace(self, path, wide, value, soft):
        """The path as a band on a small card: `value` along it. Where it overlaps itself, the strongest counts."""
        room = float(np.max(wide)) * self.z + 3
        lo, size = self._card(path, room)
        if lo is None:
            return None
        surface = cairo.ImageSurface(cairo.FORMAT_RGB24, int(size[0]), int(size[1]))
        c = cairo.Context(surface)
        c.set_operator(cairo.OPERATOR_LIGHTEN)
        c.set_antialias(cairo.ANTIALIAS_DEFAULT if soft else cairo.ANTIALIAS_NONE)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        q = path * self.z - lo
        for k in range(len(q) - 1):
            v = float(value[k])
            c.set_source_rgb(v, v, v)
            c.set_line_width(max(.7, float(wide[k]) * self.z))
            c.move_to(*q[k])
            c.line_to(*q[k + 1])
            c.stroke()
        got = np.ndarray((int(size[1]), int(size[0]), 4), "u1", surface.get_data(), strides=(surface.get_stride(), 4, 1))[..., 1] / 255.
        return np.s_[lo[1]:lo[1]+size[1], lo[0]:lo[0]+size[0]], got.astype("f4")

    def line(self, path, wide=3., press=.8, shake=1., reach=60., taper=.35, rush=1.):
        """One stroke of the pen, from its first point to its last."""
        path = self.hand.shaky(path, shake, reach) if shake else even(path, 3.)
        path = path - self.corner
        n = len(path)
        if n < 2:
            return path
        ends = np.minimum(1, np.minimum(np.arange(n) + 1.5, n - np.arange(n) + .5) * 3 / max(6., 3 * wide))
        force = (1 - taper * (1 - ends)) * (1 + self.hand.wander(n, 3., 45., .10))
        gone = np.arange(n) * 3 / rush
        start = self.clock
        self._ink(path, wide * force, np.clip(press * force, .04, 1), start + gone)
        self.tips += [[start + gone[k], *path[k], 1] for k in range(0, n, 4)] + [[start + gone[-1], *path[-1], 0]]
        self.clock = start + gone[-1] + 10
        return path + self.corner

    def _ink(self, path, wide, press, when):
        got = self._trace(path, wide, press, True)
        if got:
            at, ink = got
            self.pen[at] = np.maximum(self.pen[at], ink) + .35 * np.minimum(self.pen[at], ink) * (1 - np.maximum(self.pen[at], ink))
        # Its time, on a wider band, so that nothing blends with the time of what lies beside it.
        lo, hi = when[0], max(when[-1], when[0] + 1e-6)
        got = self._trace(path, wide + 3.2 / self.scale, .02 + .98 * (when - lo) / (hi - lo), False)
        if got:
            at, seen = got
            new = (seen > .01) & (self.when_pen[at] < 0)
            self.when_pen[at] = np.where(new, lo + (seen - .02) / .98 * (hi - lo), self.when_pen[at])

    def shade(self, shape, gap=9., angle=-.9, wide=2., press=.4, shake=1.):
        """Pencil strokes side by side over a shape, as somebody does who is thinking of something else."""
        from shapely.geometry import LineString
        c, s = math.cos(angle), math.sin(angle)
        mid = np.array(shape.centroid.coords[0])
        r = max(shape.bounds[2] - shape.bounds[0], shape.bounds[3] - shape.bounds[1])
        way = 1
        for k in np.arange(-r, r, gap):
            k += self.hand.near(.12 * gap)
            a = mid + np.array([-s * k - c * r, c * k - s * r])
            b = mid + np.array([-s * k + c * r, c * k + s * r])
            cut = shape.intersection(LineString([a, b]))
            for part in getattr(cut, "geoms", [cut]):
                if part.geom_type == "LineString" and part.length > 3:
                    p = np.array(part.coords)[::way]
                    slip = self.hand.dice.normal(0, .25 * gap, 2)
                    self.line([p[0] + slip[0], p[-1] + slip[1]], wide, press * self.hand.between(.7, 1.1), .5 * shake, rush=3.)
                    way = -way

    def brush(self, shape, wide=60., angle=0., ragged=5., start=0., stop=1., dense=1.):
        """A flat area of paint, laid down in strokes side by side. They overlap, and their ends show."""
        c, s = math.cos(angle), math.sin(angle)
        z = self.z
        h, w = self.paint.shape
        y, x = np.mgrid[0:h, 0:w].astype("f4") / z
        x, y = x + self.corner[0], y + self.corner[1]
        edge = self._area(shape, ragged)
        along, across = x * c + y * s, -x * s + y * c
        inside = edge > .02
        if not inside.any():
            return
        lo, hi = across[inside].min(), across[inside].max()
        n = max(1, round((hi - lo) / (wide * .86)))
        pitch = (hi - lo) / n
        noise = ndimage.gaussian_filter1d(self.hand.dice.normal(0, 1, 4096), 1.6) * 1.8
        when = np.full((h, w), 9., "f4")
        for k in range(n):
            band = np.abs(across - (lo + (k + .5) * pitch) - 3 * np.sin(along / 90 + k * 2.1)) < pitch * .60
            band &= inside
            if not band.any():
                continue
            a, b = along[band].min(), along[band].max()
            u = (along - a) / max(1., b - a)
            u = u if k % 2 == 0 else 1 - u
            bristle = noise[(across * 1.7).astype(int) % 4096] * 14 / max(60., b - a)
            t = (k + np.clip(u + bristle, 0, .999)) / n
            when = np.where(band, np.minimum(when, t), when)
        t = np.where(inside & (when < 8), start + (stop - start) * when, -1)
        self.paint = np.maximum(self.paint, edge * dense)
        self.when_paint = np.where(t >= 0, np.where(self.when_paint < 0, t, np.minimum(t, self.when_paint)), self.when_paint)

    def _area(self, shape, ragged):
        """A filled shape with the edge that a wide brush leaves."""
        h, w = self.paint.shape
        surface = cairo.ImageSurface(cairo.FORMAT_A8, w, h)
        c = cairo.Context(surface)
        c.scale(self.z, self.z)
        c.translate(*-self.corner)
        c.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        for one in getattr(shape, "geoms", [shape]):
            for ring in [one.exterior, *one.interiors]:
                p = self.hand.shaky(np.array(ring.coords), ragged * .5, 70.) if ragged else np.array(ring.coords)
                if ragged:
                    p = p + normals(p) * (self.hand.wander(len(p), 3., 6., ragged * .16))[:, None]
                c.move_to(*p[0])
                for q in p[1:]:
                    c.line_to(*q)
                c.close_path()
        c.fill()
        return np.ndarray((h, w), "u1", surface.get_data(), strides=(surface.get_stride(), 1)).astype("f4") / 255

    def sweep(self, path, wide, ragged=.16):
        """One stroke of a brush along a path, that runs dry towards its end."""
        path = even(self.hand.shaky(path, .02 * wide, 3 * wide), 2.) - self.corner
        n = len(path)
        h, w = self.paint.shape
        y, x = np.mgrid[0:h, 0:w]
        spots = np.stack([x.ravel(), y.ravel()], 1) / self.z
        from scipy.spatial import cKDTree
        far, k = cKDTree(path).query(spots)
        side = ((spots - path[k]) * normals(path)[k]).sum(1)
        hair = ndimage.gaussian_filter1d(self.hand.dice.normal(0, 1, 512), 1.2)
        hair = hair[(side / wide * 60).astype(int) % 512] / hair.std()
        t = k / (n - 1) + .035 * hair * (k > 0)
        ends = (k > 0) & (k < n - 1)
        edge = wide / 2 * (1 + .5 * ragged * self.hand.wander(n, 2., wide, .5))[k]
        there = (far < edge) & ends & ((t < .80 + .10 * hair) | (t < .72))
        self.paint = np.maximum(self.paint, there.reshape(h, w).astype("f4"))
        self.when_paint = np.where((far < edge * 1.1).reshape(h, w), np.clip(t, .01, .99).reshape(h, w), self.when_paint).astype("f4")

    def clear(self, shape):
        """Something stands in front: nothing behind it shows."""
        there = self._area(shape, 0) > .5
        self.pen[there] = self.paint[there] = 0
        self.when_pen[there] = self.when_paint[there] = -1

    def layers(self):
        """The four layers at their final size."""
        def small(a):
            h, w = a.shape[0] // FINE * FINE, a.shape[1] // FINE * FINE
            return a[:h, :w].reshape(h // FINE, FINE, w // FINE, FINE)

        def spread(when, reach):
            """Time reaches a little beyond what was drawn, for the soft edge of it."""
            known = when >= 0
            if not known.any():
                return np.zeros_like(when)
            far, (y, x) = ndimage.distance_transform_edt(~known, return_indices=True)
            return np.where(far < reach, when[y, x], 0)
        last = max(self.clock, 1.)
        pen, paint = small(self.pen).mean((1, 3)), small(self.paint).mean((1, 3))
        b = spread(self.when_pen / last, 6)[::FINE, ::FINE][:pen.shape[0], :pen.shape[1]]
        a = spread(self.when_paint, 8)[::FINE, ::FINE][:pen.shape[0], :pen.shape[1]]
        return np.stack([pen, paint, np.clip(b, 0, 1), np.clip(a, 0, 1)], 2)

    def path_of_pen(self, most):
        """Where the pen is at each moment, in thousandths of the piece's time."""
        if not self.tips:
            return []
        t = np.array(self.tips)
        t[:, 0] /= max(self.clock, 1.)
        pick = np.unique(np.linspace(0, len(t) - 1, most).astype(int))
        return [[round(float(a), 4), round(float(x), 1), round(float(y), 1), int(down)] for a, x, y, down in t[pick]]


def look(layers, tone=(47, 134, 255), pen=1., brush=1., ground=(243, 241, 236), white=False, seed=1):
    """A quick picture of the layers, close to what the theme's shader makes of them."""
    h, w = layers.shape[:2]
    dice = np.random.default_rng(seed)
    tooth = ndimage.gaussian_filter(dice.normal(0, 1, (h, w)), .8)
    tooth = .5 + .5 * tooth / tooth.std() * .45
    r, g, b, a = np.moveaxis(layers, 2, 0)
    c = np.ones((h, w, 3)) * np.array(ground) * (.985 + .03 * tooth[..., None])
    paint = (g * (a <= brush))[..., None]
    streak = ndimage.gaussian_filter(dice.normal(0, 1, (h, w)), (1, 25))
    streak = 1 + .05 * streak / streak.std()
    c = c * (1 - paint) + paint * (np.array((250, 248, 243)) if white else np.array(tone) * .93 * streak[..., None])
    lead = np.clip((r * (b <= pen) * 1.5 - tooth * .55) * 1.6, 0, 1)[..., None] * .93
    c = c * (1 - lead) + lead * np.array((43, 42, 47))
    return np.clip(c, 0, 255).astype("u1")
