"""The statue, from formulas: a robe, a mantle over the left shoulder, wide sleeves, a bowed head. Metres; y is up, z is ahead, x is its left."""
import numpy as np
from geo import ROOT
OUT = ROOT + "bake/"

def smin(a, b, k):
    h = np.clip(.5 + .5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)
def smax(a, b, k): return -smin(-a, -b, k)
def step(a, b, x):
    x = np.clip((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x)
def pill(x, y, z, a, b, ra, rb, flat=1.0, axis=2):
    a, b = np.array(a, float), np.array(b, float); d = b - a
    p = [x - a[0], y - a[1], z - a[2]]; t = np.clip((p[0] * d[0] + p[1] * d[1] + p[2] * d[2]) / (d @ d), 0, 1)
    q = [p[i] - t * d[i] for i in range(3)]; q[axis] = q[axis] / flat
    return np.sqrt(q[0] ** 2 + q[1] ** 2 + q[2] ** 2) - (ra + (rb - ra) * t)
def egg(x, y, z, c, r):
    q = np.sqrt(((x - c[0]) / r[0]) ** 2 + ((y - c[1]) / r[1]) ** 2 + ((z - c[2]) / r[2]) ** 2)
    return (q - 1) * min(r)
def pleat(p, sharp=.55):
    """Rounded ridges with narrow valleys, from -1 to 1."""
    s = np.abs(np.sin(p / 2)); return 2 * s ** sharp - 1

def cloth(p, wander=.8):
    """Soft folds of uneven width and depth, from 0 to 1."""
    q = p + wander * np.sin(p * .37 + 1.1) + .5 * wander * np.sin(p * .61 + 4.0)
    s = .5 + .5 * np.cos(q); return s ** 1.35 * (.72 + .28 * np.sin(p * .23 + 2.0))

def body(x, y, z):
    ang = np.arctan2(x, z)
    wide = np.interp(y, [0, 1.5, 6, 11, 15, 19, 22, 24, 25.2, 26.3], [3.30, 3.08, 2.92, 2.84, 2.86, 3.02, 3.20, 3.05, 2.25, 1.25])
    deep = np.interp(y, [0, 1.5, 6, 11, 15, 19, 22, 24, 25.2, 26.3], [2.85, 2.62, 2.42, 2.32, 2.28, 2.24, 2.12, 1.85, 1.40, 1.00])
    sx, sz = np.abs(x) / wide, np.abs(z) / deep
    q = (sx ** 2.5 + sz ** 2.5) ** (1 / 2.5)
    f = (q - 1) * np.minimum(wide, deep) * .92
    # The tunic falls in straight flutes.
    flute = (cloth(ang * 19 + .7 * np.sin(ang * 3), .5) * .42 - .22) * step(26, 12, y) * (1 - .25 * step(3, 0, y))
    # The mantle: low on the left, high on the right, and its folds fan out from the left shoulder.
    hem = 10.6 - 1.12 * np.clip(x, -3.3, 3.3) + np.where(z > 0, -.5, 1.0) * np.clip(np.abs(z) / 2, 0, 1) + .25 * np.sin(ang * 5)
    over = step(-.10, .16, y - hem)
    fan = np.arctan2(31.5 - y, 7.5 - x)
    reach = np.hypot(31.5 - y, 7.5 - x)
    folds = cloth(fan * 44 + 1.2 * np.sin(reach * .22 + np.where(z > 0, 0, 1.4))) * (.17 + .014 * reach) * step(26.2, 23.5, y) * (.55 + .45 * step(0, 2.2, y - hem))
    front_band = step(.55, .75, x) * step(3.3, 2.7, x) * (z > 0) * step(25.5, 23.5, y)
    band = cloth((x - .6) * 5.4, .3) * .26 + .10
    drape = np.where(front_band > 0, folds * (1 - front_band) + band * front_band, folds)
    # Round the neck the cloth lies in bows.
    neck = np.hypot(x * .9, y - 26.6); bows = step(5.4, 3.4, neck) * (z > 0) * (1 - front_band)
    drape = drape * (1 - bows) + bows * (cloth(neck * 4.0, .3) * .34 - .04)
    lip = .15 * np.exp(-((y - hem - .22) / .22) ** 2)
    f = f - (flute * (1 - over) + over * (.34 + drape + lip))
    return smax(f, y - 26.35, .5)

def sleeves(x, y, z):
    a = np.abs(x)
    # Folds swing from the shoulder to the hem, and the hem follows them.
    sweep = np.arctan2(28.2 - y, a + 2.4)
    ridge = cloth(sweep * 21 + .30 * a + np.where(x > 0, 0, 1.7), .7)
    top = 25.25 + .045 * np.clip(a - 2, 0, 9) - .006 * np.clip(a - 2, 0, 9) ** 2
    low = 18.9 + .60 * np.clip(a - 2.6, 0, 9) - .030 * np.clip(a - 2.6, 0, 9) ** 2 - .30 * ridge
    u = (top - y) / (top - low); mid, half = (top + low) / 2, (top - low) / 2
    # An arm lies in the top of it, and below the arm the cloth hangs thin and sways.
    thick = np.interp(u, [-.2, 0, .12, .28, .50, .75, 1.0, 1.2], [.40, .66, .98, 1.04, .70, .52, .42, .34]) * np.interp(a, [0, 3, 10.6], [1.3, 1.12, .95])
    hang = step(.18, .75, u) * step(2.0, 5.0, a); Z = z + hang * (.26 * np.sin(a * 1.05 + .8) - .10)
    folds = (ridge - .35) * .46 * step(.02, .5, u) * step(1.5, 4.0, a) + .05 * np.sin(a * 3.1 + y) * hang
    half_z = thick + folds
    d = np.maximum(np.abs(y - mid) - half, 0)
    f = np.sqrt((np.maximum(np.abs(Z) - half_z, -.4) + .4) ** 2 + d ** 2) - .4 + np.minimum(np.maximum(np.abs(y - mid) - half, np.abs(Z) - half_z), 0) * .5
    cuff = 10.75 - .115 * np.clip(25.0 - y, 0, 6) ** 2
    f = smax(f, a - cuff, .20)
    f = smax(f, 1.0 - a, .1)
    hollow = smax(smax(np.abs(Z) - (half_z - .36), np.abs(y - mid) - (half - .50), .3), (cuff - .9) - a, .2)
    return smax(f, -hollow, .10)

def hands(x, y, z):
    a = np.abs(x)
    f = pill(a, y, z, (8.6, 24.35, 0), (11.15, 24.42, .02), .74, .50)
    f = smin(f, pill(a, y, z, (11.1, 24.42, .02), (12.35, 24.45, .10), .52, .62, .52), .25)
    for k, (up, long) in enumerate(((.46, 1.45), (.17, 1.66), (-.12, 1.58), (-.40, 1.30))):
        f = smin(f, pill(a, y, z, (12.3, 24.45 + up * .92, .12), (12.35 + long, 24.52 + up * 1.02 + .05, .30 + .05 * k), .185, .125), .07)
    return smin(f, pill(a, y, z, (11.55, 24.75, .18), (12.65, 25.35, .62), .24, .15), .16)

def head(x, y, z):
    c, s = np.cos(.16), np.sin(.16)                 # Bowed a little.
    Y, Z = (y - 26.4) * c + (z - .1) * s, -(y - 26.4) * s + (z - .1) * c
    f = egg(x, Y, Z, (0, 1.95, .12), (1.02, 1.52, 1.22))
    f = smin(f, egg(x, Y, Z, (0, 1.10, .62), (.70, .92, .72)), .35)                 # Jaw and beard.
    f = smin(f, egg(x, Y, Z, (0, .55, .95), (.42, .62, .42)), .3)
    f = smin(f, pill(x, Y, Z, (0, -.9, -.1), (0, .9, 0), .95, .85), .4)             # Neck.
    f = smin(f, pill(x, Y, Z, (0, 2.12, 1.24), (0, 1.52, 1.52), .10, .20), .13)     # Nose.
    f = smin(f, pill(np.abs(x), Y, Z, (.12, 2.20, 1.18), (.66, 2.14, .96), .10, .08), .14)   # Brow.
    f = smax(f, -egg(np.abs(x), Y, Z, (.40, 1.94, 1.36), (.25, .13, .16)), .12)     # Eyes.
    f = smax(f, -egg(x, Y, Z, (0, 1.20, 1.46), (.30, .055, .16)), .05)              # Mouth.
    hair = egg(x, Y, Z, (0, 2.10, -.22), (1.26, 1.58, 1.28))
    side = pill(np.abs(x), Y, Z, (.98, 2.0, -.1), (1.22, -.35, .02), .46, .52)
    back = pill(x, Y, Z, (0, 1.8, -.75), (0, -.7, -.72), 1.02, 1.12, .75)
    hair = smin(smin(hair, side, .3), back, .35)
    hair = hair - .045 * np.sin(np.abs(x) * 9 + Z * 7 + .8 * np.sin(Y * 2)) * step(3.1, 1.9, Y) 
    face = egg(x, Y, Z, (0, 1.55, 1.35), (.86, 1.30, .95))
    hair = smax(hair, -face, .15)
    return smin(f, hair, .06)

def robe(x, y, z): return smin(smin(body(x, y, z), sleeves(x, y, z), .55), head(x, y, z), .10)
def whole(x, y, z): return np.minimum(robe(x, y, z), hands(x, y, z))

def nets(lo, hi, h, fn):
    """Naive surface nets."""
    ax = [np.arange(lo[i], hi[i] + h, h) for i in range(3)]
    X, Y, Z = np.meshgrid(*ax, indexing="ij"); F = fn(X, Y, Z).astype("f4")
    S = F < 0; n = np.array(F.shape)
    count = np.zeros(n - 1, "i4"); total = np.zeros((*(n - 1), 3), "f4")
    corners = [(i, j, k) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    cut = lambda c: tuple(slice(c[i], n[i] - 1 + c[i]) for i in range(3))
    for a in corners:
        for i in range(3):
            if a[i]: continue
            b = list(a); b[i] = 1
            fa, fb = F[cut(a)], F[cut(b)]; cross = (fa < 0) != (fb < 0)
            t = np.where(cross, fa / np.where(cross, fa - fb, 1), 0)
            for d in range(3): total[..., d] += cross * (a[d] + (t if d == i else 0))
            count += cross
    live = count > 0; ids = np.full(n - 1, -1, "i4"); ids[live] = np.arange(live.sum())
    cell = np.argwhere(live)
    P = (cell + total[live] / count[live][:, None]) * h + np.array(lo)
    tris = []
    for i in range(3):
        j, k = (i + 1) % 3, (i + 2) % 3
        lo_ = [slice(None)] * 3; hi_ = [slice(None)] * 3; lo_[i] = slice(0, n[i] - 1); hi_[i] = slice(1, n[i])
        sa, sb = S[tuple(lo_)], S[tuple(hi_)]; at = np.argwhere(sa != sb)
        at = at[(at[:, j] > 0) & (at[:, k] > 0) & (at[:, j] < n[j] - 1) & (at[:, k] < n[k] - 1)]
        inside = sa[tuple(at.T)]
        def q(dj, dk):
            c = at.copy(); c[:, j] -= dj; c[:, k] -= dk; return ids[tuple(c.T)]
        a, b, c, d = q(1, 1), q(0, 1), q(0, 0), q(1, 0)
        for t in ((a, b, c), (a, c, d)):
            t = np.stack(t, 1); t[~inside] = t[~inside][:, ::-1]; tris.append(t)
    T = np.concatenate(tris); T = T[(T >= 0).all(1)]
    return P, T

def finish(P, fn, sun):
    e = .06
    N = np.stack([fn(P[:, 0] + e, P[:, 1], P[:, 2]) - fn(P[:, 0] - e, P[:, 1], P[:, 2]), fn(P[:, 0], P[:, 1] + e, P[:, 2]) - fn(P[:, 0], P[:, 1] - e, P[:, 2]), fn(P[:, 0], P[:, 1], P[:, 2] + e) - fn(P[:, 0], P[:, 1], P[:, 2] - e)], 1)
    N /= np.linalg.norm(N, axis=1)[:, None] + 1e-9
    ao = np.ones(len(P))
    for d, w in ((.25, .30), (.6, .28), (1.4, .24), (3.0, .22)):
        q = P + N * d; ao -= w * np.clip(1 - fn(q[:, 0], q[:, 1], q[:, 2]) / d, 0, 1)
    lit = np.ones(len(P))
    for t in np.r_[np.arange(.35, 3, .2), np.arange(3, 24, .5)]:
        q = P + N * .12 + sun * t; lit = np.minimum(lit, np.clip(.5 + fn(q[:, 0], q[:, 1], q[:, 2]) / (.05 * t + .05), 0, 1))
    return N, np.clip(ao, .08, 1), lit

FACE = np.radians(81)      # It looks a little north of east, as the plan of its pedestal shows.
def sun_local():
    az, el = np.radians(247), np.radians(13); e, n, u = np.sin(az) * np.cos(el), np.cos(az) * np.cos(el), np.sin(el)
    ahead = np.array([np.sin(FACE), np.cos(FACE)]); left = np.array([-ahead[1], ahead[0]])
    return np.array([e * left[0] + n * left[1], u, e * ahead[0] + n * ahead[1]])

def make(h=.19, fine=.105, finger=.075):
    neck = 26.35
    low = lambda x, y, z: np.maximum(np.maximum(robe(x, y, z), y - neck), -y)
    high = lambda x, y, z: np.maximum(robe(x, y, z), neck - .25 - y)
    nets_ = [nets((-11.2, -.3, -4), (11.2, 26.8, 4), h, low), nets((-2.6, 25.6, -2.6), (2.6, 31, 2.8), fine, high)]
    for side in (-14.4, 9.2): nets_.append(nets((side, 23.2, -1.2), (side + 5.2, 25.9, 1.4), finger, hands))
    s = sun_local(); parts = [finish(P, whole, s) for P, _ in nets_]; at = np.cumsum([0] + [len(P) for P, _ in nets_])
    return np.concatenate([P for P, _ in nets_]), np.concatenate([T + a for (_, T), a in zip(nets_, at)]), *[np.concatenate([a[i] for a in parts]) for i in range(3)]

if __name__ == "__main__":
    P, T, N, ao, lit = make(); print("statue", len(P), "corners", len(T), "triangles", P.min(0), P.max(0))
    np.savez(OUT + "statue.npz", P=P, T=T, N=N, ao=ao, lit=lit)
