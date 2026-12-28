"""Turns the land into as few triangles as the eye allows: right triangles, split only where the error would show."""
import numpy as np
from scipy.ndimage import map_coordinates, gaussian_filter
from world import OUT, HALF, CELL
EYE = np.array([0, 0, 742.0])

def triangles(level, n):
    """Corners a, b, c of every triangle of a level. The long side is a-b."""
    m = n - 1
    tri = [np.array([[0, 0], [m, 0]]), np.array([[m, m], [0, m]]), np.array([[m, 0], [0, 0]])]
    a, b, c = np.array([[0, 0], [m, m]]), np.array([[m, m], [0, 0]]), np.array([[m, 0], [0, m]])
    for _ in range(level):
        mid = (a + b) // 2
        a, b, c = np.concatenate([c, b]), np.concatenate([a, c]), np.concatenate([mid, mid])
    return a, b, c

def simplify(P, view, limit, wrap):
    """P: n x n x 3 places. Gives the grid corners of the triangles that are needed."""
    n = P.shape[0]; k = int(np.log2(n - 1)); err = np.zeros((n, n), "f4")
    for level in range(2 * k - 1, -1, -1):
        a, b, c = triangles(level, n)
        m = (a + b) // 2
        at = lambda q: P[q[:, 1], q[:, 0]]
        e = view(at(m), (at(a) + at(b)) / 2)
        if level < 2 * k - 1:
            for other in (a, b):
                l = (other + c) // 2
                e = np.maximum(e, err[l[:, 1], l[:, 0]])
        np.maximum.at(err, (m[:, 1], m[:, 0]), e)
        if wrap:
            side = np.maximum(err[:, 0], err[:, -1]); err[:, 0] = err[:, -1] = side
    done = []
    a, b, c = triangles(0, n)
    while len(a):
        m = (a + b) // 2
        whole = np.abs(a - c).sum(1) > 1
        split = whole & (err[m[:, 1], m[:, 0]] > limit)
        done.append(np.stack([a[~split], b[~split], c[~split]], 1))
        a, b, c, m = a[split], b[split], c[split], m[split]
        a, b, c = np.concatenate([c, b]), np.concatenate([a, c]), np.concatenate([m, m])
    return np.concatenate(done)

def ground_at(x, y):
    n = int(2 * HALF / CELL); near = np.fromfile(OUT + "near_ground.f4", "f4").reshape(2048, 2048)
    g = np.fromfile(OUT + "ground.f4", "f4").reshape(n, n); w = np.fromfile(OUT + "wide.f4", "f4").reshape(1500, 1500)
    inner = map_coordinates(g, [(y + HALF) / CELL - .5, (x + HALF) / CELL - .5], order=1, mode="nearest")
    wide = np.maximum(0, map_coordinates(w, [(y + 90000) / 120 - .5, (x + 90000) / 120 - .5], order=1, mode="nearest"))
    far = np.maximum(abs(x), abs(y)); t = np.clip((far - 15500) / 1400, 0, 1)
    z = inner * (1 - t) + wide * t
    fine = map_coordinates(near, [(y + 460) / 920 * 2048 - .5, (x + 460) / 920 * 2048 - .5], order=1, mode="nearest")
    t = np.clip((far - 400) / 57, 0, 1)
    return np.where(far < 457, fine * (1 - t) + z * t, z)

def far(n=2049):
    rows = np.fromfile(OUT + "rows.f4", "f4")
    v = np.arange(n) / (n - 1); r = np.interp(v, np.arange(len(rows)) / (len(rows) - 1), rows)
    az = np.arange(n) / (n - 1) * 2 * np.pi
    R, A = np.meshgrid(r, az, indexing="ij")
    x, y = np.sin(A) * R, np.cos(A) * R
    z = ground_at(x, y) - R * R / (2 * 6371000 * 1.16)
    P = np.stack([x, y, z], -1)
    def view(p, q):
        d = p - EYE; l = np.linalg.norm(d, axis=1); d /= l[:, None]
        e = q - p; e = e - d * (e * d).sum(1)[:, None]
        return np.linalg.norm(e, axis=1) / l
    return P, view

def near(n=1025):
    h = np.fromfile(OUT + "near_height.f4", "f4").reshape(2048, 2048)
    ax = -460 + 920 * np.arange(n) / (n - 1)
    x, y = np.meshgrid(ax, ax)
    f = lambda t: (t + 460) / 920 * 2048 - .5
    z = map_coordinates(h, [f(y), f(x)], order=1, mode="nearest")
    P = np.stack([x, y, z], -1)
    def view(p, q):
        ring = np.hypot(np.hypot(p[:, 0], p[:, 1]) - 135, 742 - p[:, 2]); e = np.abs(q[:, 2] - p[:, 2])
        e = np.where(np.hypot(p[:, 0], p[:, 1]) > 440, 0, e)
        return e / np.maximum(70, ring) * np.where(np.hypot(p[:, 0], p[:, 1]) < 60, 3, 1)
    return P, view

if __name__ == "__main__":
    P, view = far()
    for limit in (.0008, .0012, .002, .003): print("far", limit, len(simplify(P, view, limit, True)))
    P, view = near()
    for limit in (.003, .005, .008, .012): print("near", limit, len(simplify(P, view, limit, False)))
