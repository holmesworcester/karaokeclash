"""Packs the baked land, the statue and the meshes into the theme's folder."""
import sys
import numpy as np
from PIL import Image
from compression import zstd
import mesh
from world import OUT, TO
W, H, N = 8192, 1536, 2048

def raw(name, *shape): return np.fromfile(OUT + name + ".f4", "f4").reshape(*shape)
def bytes_(a): return (255 * np.clip(a, 0, 1) + .5).astype("u1")
def write(name, a, quality, **more):
    Image.fromarray(a).save(TO + name + ".webp", quality=quality, method=6, exact=True, **more)

def textures():
    color, sun, water, glow = raw("far_color", H, W, 3), raw("far_sun", H, W), raw("far_water", H, W), raw("far_glow", H, W, 3)
    rows = np.fromfile(OUT + "rows.f4", "f4"); r = np.interp((np.arange(H) + .5) / H, np.arange(len(rows)) / (len(rows) - 1), rows)
    # Lights lie on the water in long streaks toward the eye.
    carry = np.zeros((W, 3), "f4")
    for j in range(H - 2, -1, -1):
        fade = np.exp(-(r[j + 1] - r[j]) / r[j] / .085)
        land_ = (1 - water[j])[:, None]
        carry = carry * fade * (1 - .55 * land_) + glow[j] * land_ * .16
        glow[j] += carry * water[j][:, None] * .34
    # What each picture's fourth channel holds: water, sun and sun again.
    write("far_color", np.dstack([bytes_((color / .8) ** (1 / 2.2)), bytes_(water)]), 62, alpha_quality=30)
    write("far_glow", np.dstack([bytes_((1 - np.exp(-glow * .6)) ** (1 / 2.2)), bytes_(np.sqrt(np.where(water > .5, 1, sun)))]), 66, alpha_quality=36)
    c, s = raw("near_color", N, N, 3), raw("near_sun", N, N)
    # The ground between the solid trees lies in their shade.
    ax = (np.arange(N) + .5) / N * 920 - 460; far = np.hypot(ax[None], ax[:, None]); path = raw("near_masks", N, N, 2)[..., 0]
    grey = c.min(2) / np.maximum(c.max(2), 1e-4); shade = np.clip((162 - far) / 14, 0, 1) * np.clip((.80 - grey) / .2, 0, 1) * np.clip(1 - path * 2, 0, 1); shade = shade[..., None]
    c = c * (1 - shade * np.array([.72, .62, .78]))
    write("near_color", np.dstack([bytes_((c / .8) ** (1 / 2.2)), bytes_(np.sqrt(s))]), 66, alpha_quality=40)

def chunks(tri, key, count, corner):
    """Triangles by part of the land, each part with corners of its own."""
    parts = []
    order = np.argsort(key, kind="stable"); tri, key = tri[order], key[order]
    for k in range(count):
        t = tri[key == k].reshape(-1, 2)
        if not len(t): continue
        u, back = np.unique(t[:, 1] * 100000 + t[:, 0], return_inverse=True)
        parts.append((corner(u % 100000, u // 100000).astype("<f4"), back.astype("<i4").reshape(-1, 3)[:, ::-1]))
    return parts

def pack(name, parts, floats=3):
    head = [len(parts)] + [v for p, t in parts for v in (len(p), t.size)]
    blob = np.array(head, "<i4").tobytes() + b"".join(p.tobytes() + t.tobytes() for p, t in parts)
    small = zstd.compress(blob, 19)
    open(TO + name, "wb").write(np.array([len(blob)], "<i4").tobytes() + small)
    print(name, "corners", sum(len(p) for p, _ in parts), "triangles", sum(t.size // 3 for _, t in parts), "bytes", len(small))

def meshes(tail="", fine=1.0):
    if not tail: meshes("_small", 2.4)
    P, view = mesh.far(); n = P.shape[0]
    tri = mesh.simplify(P, view, .0015 * fine, True)
    mid = tri.mean(1)
    pack(f"far{tail}.mesh", chunks(tri, np.minimum(15, (mid[:, 0] / (n - 1) * 16).astype(int)), 16, lambda i, j: np.stack([i, j, np.round(P[j, i, 2] * 4) / 4], 1)))
    P, view = mesh.near(); n = P.shape[0]
    tri = mesh.simplify(P, view, .013 * fine, False)
    mid = P[tri[..., 1], tri[..., 0]].mean(1); r = np.hypot(mid[:, 0], mid[:, 1]); tri, mid = tri[r < 428], mid[r < 428]
    key = np.clip((mid[:, 0] + 460) // 230, 0, 3) + 4 * np.clip((mid[:, 1] + 460) // 230, 0, 3)
    pack(f"near{tail}.mesh", chunks(tri, key.astype(int), 16, lambda i, j: np.stack([P[j, i, 0], P[j, i, 1], np.round(P[j, i, 2] * 16) / 16], 1)))
    rows = np.fromfile(OUT + "rows.f4", "f4"); np.interp(np.arange(2049) / 2048, np.arange(len(rows)) / (len(rows) - 1), rows).astype("<f4").tofile(TO + "far.rows")

def statue():
    d = np.load(OUT + "statue.npz"); P, T, Nn, ao, lit = (d[k] for k in ("P", "T", "N", "ao", "lit"))
    # Neighbours follow each other, so that the card seldom works out a corner twice.
    mid = ((P[T].mean(1) - P.min(0)) * 2).astype(int); way = sum(((mid[:, i] >> b) & 1) << (3 * b + i) for i in range(3) for b in range(7)); T = T[np.argsort(way, kind="stable")]
    ids, first = np.unique(T, return_index=True); order = ids[np.argsort(first)]; new = np.empty(len(P), int); new[order] = np.arange(len(order)); T = new[T]; P, Nn, ao, lit = (a[order] for a in (P, Nn, ao, lit))
    pos = np.round(P * 128) / 128
    # Where it faces and how it is lit, in one color: the way out in two numbers, open sky, sun.
    q = np.nan_to_num(Nn / (np.abs(Nn).sum(1)[:, None] + 1e-9), nan=0.3); o = np.where(q[:, 1:2] < 0, (1 - np.abs(q[:, [2, 0]])) * np.where(q[:, [0, 2]] < 0, -1, 1), q[:, [0, 2]])
    tone = bytes_(np.stack([o[:, 0] * .5 + .5, o[:, 1] * .5 + .5, ao, lit], 1))
    blob = np.array([len(P), T.size], "<i4").tobytes() + pos.astype("<f4").tobytes() + tone.tobytes() + T.astype("<i4").tobytes()
    small = zstd.compress(blob, 19); open(TO + "statue.mesh", "wb").write(np.array([len(blob)], "<i4").tobytes() + small); print("statue", len(small))

def lists():
    """Lamps by part of the horizon, and the trees near the statue."""
    p = np.fromfile(OUT + "points.f4", "f4").reshape(-1, 6)
    # The cable cars: from the shore to Urca, and from Urca up to the Sugarloaf.
    for (x0, y0, z0), (x1, y1, z1), n in (((4462, -419, 12), (4659, 26, 218), 9), ((4807, 88, 222), (5519, 263, 392), 15)):
        t = np.linspace(0, 1, n); sag = -28 * 4 * t * (1 - t)
        p = np.vstack([p, np.stack([x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, z0 + (z1 - z0) * t + sag + 6, np.where((t == 0) | (t == 1), 3.0, 1.1), 0 * t + .85, 0 * t + .62], 1).astype("f4")])
    part = np.minimum(15, (np.arctan2(p[:, 0], p[:, 1]) % (2 * np.pi) / (2 * np.pi) * 16).astype(int))
    order = np.lexsort((p[:, 0], part)); p, part = p[order], part[order]
    counts = np.bincount(part, minlength=16).astype("<i4")
    place = np.round(p[:, :3] * 2).astype("<f4") / 2
    tone = bytes_(np.stack([p[:, 3] / 3, p[:, 4], p[:, 5]], 1)); tone = np.concatenate([tone, np.random.default_rng(1).integers(0, 256, (len(p), 1), "u1")], 1)
    blob = counts.tobytes() + np.stack([place[:, 0], place[:, 2], -place[:, 1]], 1).astype("<f4").tobytes() + tone.tobytes()
    small = zstd.compress(blob, 19); open(TO + "lamps.mesh", "wb").write(np.array([len(blob)], "<i4").tobytes() + small); print("lamps", len(p), len(small))
    roads = np.fromfile(OUT + "cars.f4", "f4").reshape(-1, 6); long = np.hypot(roads[:, 3] - roads[:, 0], roads[:, 4] - roads[:, 1])
    rng = np.random.default_rng(6); pick = rng.choice(len(roads), 1400, p=long / long.sum())
    a, b = roads[pick, :3], roads[pick, 3:]; flip = lambda q: np.stack([q[:, 0], q[:, 2], -q[:, 1]], 1)
    np.concatenate([flip(a), flip(b), np.stack([rng.random(1400), 26 / long[pick]], 1)], 1).round(4).astype("<f4").tofile(TO + "cars.list")
    # Every tree becomes a handful of smaller crowns: place, how high its middle stands, how wide, shade and sun.
    w = np.repeat(np.fromfile(OUT + "wood.f4", "f4").reshape(-1, 8), 4, 0); n = len(w); turn, off = rng.random(n) * 2 * np.pi, np.sqrt(rng.random(n)) * .85; big = w[:, 4] * rng.uniform(.38, .62, n)
    up = w[:, 2] + w[:, 3] - big * .75 - w[:, 4] * off ** 2 * .8 - rng.random(n) * 1.2
    list_ = np.stack([w[:, 0] + np.sin(turn) * off * w[:, 4], up, -(w[:, 1] + np.cos(turn) * off * w[:, 4]), big, w[:, 5] / 255, rng.random(n), rng.random(n), w[:, 7]], 1).astype("<f4")
    deck = np.hypot(list_[:, 0], list_[:, 2]) - big < 14.5; list_[deck, 1] = np.minimum(list_[deck, 1], 696.5 - big[deck] * .6); list_.round(2).tofile(TO + "wood.list"); print("crowns", n)

if __name__ == "__main__":
    for what in sys.argv[1:] or ("textures", "meshes", "statue", "lists"): globals()[what]()
