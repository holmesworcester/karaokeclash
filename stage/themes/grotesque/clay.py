"""Clay: soft solids to carve in, and the way from there to a mesh with its shadows baked in."""
import numpy as np
from scipy.ndimage import map_coordinates

LOW, HIGH = np.array([-.92, -.98, -.42]), np.array([.92, .92, .98])
# Where a candle may stand, seen from a carving: six places around the wall and two in front of it.
LIGHTS = [(np.cos(a), np.sin(a), .42) for a in np.radians([0, 60, 120, 180, 240, 300])] + [(0, .35, 1), (0, -.55, .8)]
LIGHTS = np.array([np.array(v) / np.linalg.norm(v) for v in LIGHTS], "f4")


def smin(a, b, k):
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.minimum(a, b) - h * h * k * .25


def smax(a, b, k):
    return -smin(-a, -b, k)


def smooth(lo, hi, x):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def turned(v, turn):
    """v seen from a solid that has been turned by these degrees around x, then y, then z."""
    for axis, a in reversed(list(enumerate(np.radians(turn)))):
        i, j = [(1, 2), (2, 0), (0, 1)][axis]
        c, s = np.cos(a), np.sin(a)
        v = list(v)
        v[i], v[j] = c * v[i] + s * v[j], -s * v[i] + c * v[j]
    return v


class Clay:
    def __init__(self, step=.0125, low=LOW, high=HIGH):
        self.step, self.low, self.high = step, np.array(low, "f4"), np.array(high, "f4") - 2 * step
        self.endless = False    # A piece one unit long that goes on and on.
        axes = [np.arange(a, b, step, "f4") for a, b in zip(low, high)]
        self.at = np.meshgrid(*axes, indexing="ij")
        self.d = np.full(self.at[0].shape, 9, "f4")

    # Solids. `both` puts one on each side.
    def _from(self, c, both, turn=(0, 0, 0)):
        x, y, z = self.at
        v = [(np.abs(x) if both else x) - c[0], y - c[1], z - c[2]]
        return turned(v, turn) if any(turn) else v

    def egg(self, c, r, turn=(0, 0, 0), both=False):
        x, y, z = self._from(c, both, turn)
        a = np.sqrt((x / r[0]) ** 2 + (y / r[1]) ** 2 + (z / r[2]) ** 2) + 1e-6
        b = np.sqrt((x / r[0] ** 2) ** 2 + (y / r[1] ** 2) ** 2 + (z / r[2] ** 2) ** 2) + 1e-6
        return a * (a - 1) / b

    def limb(self, points, radii, both=False):
        """A bent limb through points, thick or thin at each of them."""
        x, y, z = self._from((0, 0, 0), both)
        best = np.full(x.shape, 9, "f4")
        for p, q, a, b in zip(points, points[1:], radii, radii[1:]):
            p, u = np.array(p), np.array(q) - np.array(p)
            t = np.clip(((x - p[0]) * u[0] + (y - p[1]) * u[1] + (z - p[2]) * u[2]) / max(1e-6, u @ u), 0, 1)
            best = np.minimum(best, np.sqrt((x - p[0] - t * u[0]) ** 2 + (y - p[1] - t * u[1]) ** 2 + (z - p[2] - t * u[2]) ** 2) - (a + (b - a) * t))
        return best

    def block(self, c, half, turn=(0, 0, 0), both=False, soft=.02):
        q = [np.abs(v) - h + soft for v, h in zip(self._from(c, both, turn), half)]
        out = np.sqrt(sum(np.maximum(v, 0) ** 2 for v in q))
        return out + np.minimum(np.maximum(q[0], np.maximum(q[1], q[2])), 0) - soft

    def leaf(self, c, long, wide, turn, both=False, thick=.022, lobes=3.5, curl=.25):
        """An oak leaf: lobes, a rib and a tip that curls. It grows along its own y."""
        x, y, z = self._from(c, both, turn)
        t = np.clip(y / long, 0, 1)
        edge = wide * np.sin(np.pi * np.clip(t * .90 + .06, 0, 1)) ** .6 * (.60 + .48 * np.abs(np.sin(np.pi * lobes * t ** .85)) ** .6)
        lift = curl * long * t * t - .35 * np.abs(x) ** 1.4 * 2
        rib = .55 * thick * np.exp(-(x / (.10 * wide)) ** 2) - .3 * thick * np.exp(-((np.abs(x) - .42 * wide) / (.12 * wide)) ** 2)
        side = np.maximum(np.abs(x) - edge, np.maximum(-y, y - long))
        return smax(np.abs(z - lift) - thick - rib, side * .75, .02) * .7

    # Work on the piece.
    def add(self, d, k=.04):
        self.d = smin(self.d, d, k)

    def cut(self, d, k=.02):
        self.d = smax(self.d, -d, k)

    def raise_(self, pattern, high, k=.012):
        """Leave a flat band standing where the pattern is below zero."""
        self.d = smin(self.d, smax(self.d - high, pattern, k), k)

    def engrave(self, pattern, deep, k=.01):
        self.d = smax(self.d, smin(self.d + deep, -pattern, k), k)

    def ripple(self, height):
        self.d = self.d + height

    # What the mesh needs.
    def sample(self, field, p):
        return map_coordinates(field, ((p - self.low) / self.step).T, order=1, mode="nearest")

    def mesh(self):
        """Surface nets: one corner in each cell that the surface crosses."""
        d, n = self.d, self.d.shape
        inside = d < 0
        corners = [(i, j, k) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
        cut = lambda a, o: a[tuple(slice(v, m - 1 + v) for v, m in zip(o, n))]
        some = sum(cut(inside, o).astype("i1") for o in corners)
        cell = np.argwhere((some > 0) & (some < 8))
        total, count = np.zeros((len(cell), 3), "f4"), np.zeros(len(cell), "f4")
        value = {o: d[tuple((cell + o).T)] for o in corners}
        for a in corners:
            for axis in range(3):
                if a[axis]:
                    continue
                b = tuple(1 if k == axis else v for k, v in enumerate(a))
                hit = (value[a] < 0) != (value[b] < 0)
                t = value[a][hit] / (value[a][hit] - value[b][hit])
                spot = np.tile(np.array(a, "f4"), (hit.sum(), 1))
                spot[:, axis] = t
                total[hit] += spot
                count[hit] += 1
        points = self.low + (cell + total / count[:, None]) * self.step
        index = np.full(tuple(v - 1 for v in n), -1, "i4")
        index[tuple(cell.T)] = np.arange(len(cell))
        faces = []
        for axis in range(3):
            i, j = (axis + 1) % 3, (axis + 2) % 3
            one = np.zeros(3, int); one[axis] = 1
            a = d[tuple(slice(0, m - 1) for m in n)] < 0
            b = cut(inside, one)
            for flip, where in ((False, a & ~b), (True, ~a & b)):
                p = np.argwhere(where)
                p = p[(p[:, i] > 0) & (p[:, j] > 0)]
                di, dj = np.zeros(3, int), np.zeros(3, int)
                di[i], dj[j] = 1, 1
                q = [index[tuple((p - s).T)] for s in (di + dj, dj, 0 * di, di)]
                quad = np.stack(q if flip else q[::-1], 1)
                faces += [quad[:, [0, 1, 2]], quad[:, [0, 2, 3]]]
        faces = np.concatenate(faces)
        return points.astype("f4"), faces[(faces >= 0).all(1)]

    def normals(self, p):
        g = np.stack([self.sample(v, p) for v in np.gradient(self.d, self.step)], 1)
        return g / np.maximum(1e-6, np.linalg.norm(g, axis=1, keepdims=True))

    def seen_from(self, p, way, far=1.3, sharp=7.):
        """How much of a light in that direction reaches each point, with soft edges."""
        best, t = np.ones(len(p), "f4"), np.full(len(p), self.step * 1.5, "f4")
        way = np.broadcast_to(way, p.shape)
        for _ in range(34):
            at = p + way * t[:, None]
            if self.endless:
                at[:, 0] = (at[:, 0] + .5) % 1 - .5
            free = ((at < self.low) | (at > self.high)).any(1)
            d = np.where(free, 1, self.sample(self.d, at))
            best = np.minimum(best, sharp * d / t + .12)
            t += np.clip(d, self.step, .12)
        return np.clip(best, 0, 1)

    def bake(self, p, n):
        """Shadows for eight lights, the light that hollows get, and how worn an edge is."""
        start = p + n * self.step
        shade = np.stack([self.seen_from(start, w) for w in LIGHTS], 1)
        rng, open_ = np.random.default_rng(4), np.zeros(len(p), "f4")
        for v in rng.normal(size=(22, 3)):
            way = n + .95 * v / np.linalg.norm(v)
            way /= np.maximum(1e-3, np.linalg.norm(way, axis=1, keepdims=True))
            open_ += self.seen_from(start, way.astype("f4"), sharp=4.)
        e = self.step * 2.2
        bulge = sum(self.sample(self.d, p + e * np.array(w, "f4")) for w in [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]) / (6 * e)
        return shade, open_ / 22, np.clip(.5 + bulge * 1.6, 0, 1)
