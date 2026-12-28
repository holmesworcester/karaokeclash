#!/usr/bin/env python3
"""Finds the two tiles that look most like a hare and a fox, and writes animals.json. Needs numpy.

Tiles of type IH2 have six edges: a, b, b mirrored, a again, c, c mirrored. All closed outlines of that kind form a
linear space, so the closest one to a drawing is a least-squares fit (Koizumi and Sugihara 2011, Imahori and Sakai
2012). The fox has to fit the hare's lattice as well. Then any mixture of the two, and of the plain hexagon, still
fills the plane without a gap."""
import json
from pathlib import Path

import numpy as np

# Two drawings of one hare that looks to the right, sitting and leaping.
SIT = [(.86, .44), (.89, .36), (.82, .27), (.66, .22), (.56, .10), (.56, -.10), (.60, -.32), (.72, -.42), (.70, -.50), (.50, -.50),
       (.40, -.38), (.32, -.18), (.20, -.26), (.16, -.40), (.28, -.46), (.26, -.52), (-.05, -.52), (-.40, -.52), (-.62, -.46), (-.76, -.38),
       (-.84, -.28), (-.76, -.18), (-.66, -.16), (-.60, .04), (-.44, .20), (-.20, .30), (.06, .34), (.22, .44), (.10, .66), (.02, .92),
       (.06, 1.10), (.18, 1.08), (.32, .86), (.42, .68), (.56, .66), (.74, .58)]
LEAP = [(1.00, .33), (1.02, .25), (.95, .18), (.82, .15), (.72, .08), (.70, -.06), (.80, -.20), (.95, -.33), (1.08, -.42), (1.06, -.50),
        (.93, -.48), (.74, -.36), (.56, -.25), (.32, -.24), (.10, -.22), (-.08, -.28), (-.28, -.42), (-.55, -.55), (-.86, -.66), (-1.02, -.66),
        (-1.02, -.58), (-.84, -.52), (-.66, -.40), (-.62, -.24), (-.68, -.08), (-.80, .00), (-.82, .10), (-.72, .14), (-.60, .12), (-.42, .27),
        (-.15, .36), (.12, .34), (.36, .34), (.50, .42), (.36, .60), (.14, .80), (-.02, .96), (.10, .98), (.30, .88), (.50, .72), (.62, .58),
        (.74, .56), (.88, .47)]
FOX_HEAVY = [(1.05, .27, .28, 12), (.25, 1.0, .25, 3)]
COUNT = (10, 18, 18, 10, 12, 12)     # Points on the six edges, for every tile.
SAME = [1, 3, 8, 11, 14, 17, 20, 22, 27, 30, 33], [1, 3, 8, 12, 19, 23, 26, 28, 33, 36, 40]   # Nose, chin, paw and so on, in both.
FOX = [(1.10, .34), (1.06, .24), (.84, .14), (.68, .04), (.60, -.12), (.56, -.40), (.52, -.52), (.36, -.50), (.24, -.44), (.0, -.54),
       (-.30, -.62), (-.60, -.58), (-.92, -.40), (-1.10, -.14), (-1.14, .14), (-1.06, .30), (-.90, .16), (-.72, .10), (-.52, .16), (-.24, .32),
       (.02, .40), (.16, .54), (.18, .74), (.12, 1.00), (.22, 1.04), (.42, .86), (.60, .76), (.72, .62), (.88, .46)]
HEAVY = [(.7, .42, .3, 3), (.12, .95, .25, 2), (.62, -.45, .2, 2)]   # Head, ear and forepaw count for more.
LEAN = .2       # The hare may be tilted this far to fit.
SMOOTH = 1.4    # The price of a kink.


def outline(corners, n):
    """The drawing with its corners rounded, as n points at even distances."""
    p = np.array(corners, float)
    for _ in range(2):
        q = np.roll(p, -1, 0)
        p = np.stack([.8 * p + .2 * q, .2 * p + .8 * q], 1).reshape(-1, 2)
    p = np.vstack([p, p[:1]])
    far = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    at = np.linspace(0, far[-1], n, endpoint=False)
    return np.c_[np.interp(at, far, p[:, 0]), np.interp(at, far, p[:, 1])]


def space(a, b, c):
    """A basis of all closed outlines with these numbers of points on their edges, and where each edge starts."""
    n, free = 2 * (a + b + c), 2 * (a + b + c)
    step = np.zeros((n, 2, free))
    row, starts = 0, []
    for first, size, kind in ((0, a, 1), (a, b, 1), (a, b, 0), (0, a, -1), (a + b, c, 1), (a + b, c, 0)):
        starts.append(row)
        for j in range(size):
            k = 2 * (first + (size - 1 - j if kind < 0 else j))
            step[row, 0, k], step[row, 1, k + 1] = {1: (1, 1), 0: (-1, 1), -1: (-1, -1)}[kind]
            row += 1
    _, s, v = np.linalg.svd(step.sum(0))
    points = np.cumsum(step, 0) - step
    basis = (points @ v[(s > 1e-9).sum():].T).reshape(2 * n, -1)
    keep = np.abs(np.diag(np.linalg.qr(basis)[1])) > 1e-8
    shift = np.tile(np.eye(2), (n, 1))
    return np.c_[basis[:, keep], shift], starts


def turned(p, angle):
    return p @ np.array([[np.cos(angle), np.sin(angle)], [-np.sin(angle), np.cos(angle)]])


def best_turn(basis, goal, weight):
    """How much of the goal lies in the space at the best small turn, and that turn."""
    r = np.repeat(np.sqrt(weight), 2)
    q = np.linalg.qr(basis * r[:, None])[0]
    side = np.stack([-goal[:, 1], goal[:, 0]], 1)
    u, v = q.T @ (goal.reshape(-1) * r), q.T @ (side.reshape(-1) * r)
    angle = np.clip(.5 * np.arctan2(2 * u @ v, u @ u - v @ v), -LEAN, LEAN)
    return np.sum((np.cos(angle) * u + np.sin(angle) * v) ** 2) / np.sum((goal.reshape(-1) * r) ** 2), angle


def fit(n, tries):
    raw = outline(SIT, n)
    goal = raw - raw.mean(0)
    goal /= np.sqrt((goal ** 2).sum() / n)
    weight = np.ones(n)
    for x, y, r, much in HEAVY:
        weight[np.hypot(raw[:, 0] - x, raw[:, 1] - y) < r] = much
    found = []
    for edges in tries:
        basis, _ = space(*edges)
        found += [(*best_turn(basis, np.roll(goal, -s, 0), np.roll(weight, -s)), s, edges) for s in range(n)]
    return max(found), goal, weight


def smooth_fit(basis, want, weight, much, rest=None):
    """The tile of this space, or of the part of it around `rest`, that is close to the points and has few kinks."""
    n = len(want)
    rest = np.zeros((n, 2)) if rest is None else rest
    bend = lambda p: (np.roll(p, 1, 0) - 2 * p + np.roll(p, -1, 0)).reshape(2 * n, -1) * much
    r = np.repeat(np.sqrt(weight), 2)
    left = np.r_[basis * r[:, None], bend(basis.reshape(n, 2, -1))]
    right = np.r_[(want - rest).reshape(-1) * r, bend(want)[:, 0] * .6 - bend(rest)[:, 0]]
    return rest + (basis @ np.linalg.lstsq(left, right, rcond=None)[0]).reshape(n, 2)


def area(p):
    return abs(np.dot(p[:, 0], np.roll(p[:, 1], -1)) - np.dot(p[:, 1], np.roll(p[:, 0], -1))) / 2


def lattice(tile, starts):
    """How the neighbors lie: over edge b, over edge c, and over edge a."""
    corner = lambda k: tile[starts[k] % len(tile)]
    mirror = np.array([-1, 1]).reshape(2, *[1] * (tile.ndim - 2))
    return np.concatenate([corner(2) - corner(1) * mirror, corner(5) - corner(4) * mirror, corner(4) - corner(0)])


def recount(p, starts):
    """The same outline with COUNT points on its edges."""
    n = len(p)
    ends = [*starts, n]
    at = np.concatenate([a + (b - a) * np.arange(m) / m for a, b, m in zip(ends, ends[1:], COUNT)])
    low = at.astype(int)
    return p[low] + (p[(low + 1) % n] - p[low]) * (at - low)[:, None]


def hare():
    half = 36
    tries = [(a, b, half - a - b) for a in range(2, half - 3, 2) for b in range(2, half - a - 1, 2) if b >= half - a - b]
    (_, _, _, edges), *_ = fit(2 * half, tries)
    edges = tuple(e * 3 // 2 for e in edges)
    n = 2 * sum(edges)
    (score, angle, start, _), goal, weight = fit(n, [edges])
    print("hare: edges", edges, "likeness", round(score, 4))
    basis, starts = space(*edges)
    tile = smooth_fit(basis, turned(np.roll(goal, -start, 0), angle), np.roll(weight, -start), SMOOTH)
    size = 1 / np.sqrt(area(tile))
    tile *= size
    # Both poses, point by point, on one floor.
    raw = outline(SIT, n)
    middle, scale = raw.mean(0), size / np.sqrt(((raw - raw.mean(0)) ** 2).sum() / n)
    fine = [outline(p, 4000) for p in (SIT, LEAP)]
    marks = [np.array([np.argmin(np.hypot(*(f - np.array(p[k])).T)) for k in ids]) for f, p, ids in zip(fine, (SIT, LEAP), SAME)]
    along = (np.arange(n) + start) % n * 4000 / n
    along = np.where(along < marks[0][0], along + 4000, along)
    leap_at = np.interp(along, *(np.r_[m, m[0] + 4000] for m in marks)) % 4000
    place = lambda q: (np.array(q, float) - middle) * scale
    sit, leap = place(fine[0][(along % 4000).astype(int)]), place(fine[1][leap_at.astype(int)])
    shift = np.array([leap[:, 0].mean() - sit[:, 0].mean(), leap[:, 1].min() - sit[:, 1].min()])
    there = lambda q: place(q) - shift
    strokes = [(.026, line((.245, .60), (.13, .98), 4), line((.44, .64), (.10, .93), 4)),
               (.020, arc(-.36, -.20, .31, -28, 128), arc(-.40, -.06, .27, -35, 118)),
               (.016, line((.80, .315), (.70, .33), 3), line((.94, .235), (.84, .255), 3))]
    ear = [int(np.argmin(np.hypot(*(recount(sit, starts) - place(q)).T))) for q in ((.24, .46), (.40, .70))]
    return tile, starts, dict(
        tile=recount(tile, starts), sit=recount(sit, starts), leap=recount(leap - shift, starts), tilt=-angle, floor=sit[:, 1].min(),
        eye=[.05 * scale, place((.655, .455)), there((.80, .375))], strokes=[[w * scale, place(a), there(b)] for w, a, b in strokes],
        ears=[place((.32, .56)), there((.56, .52))], earmarks=ear)


def fox(tile, starts):
    """The fox on the hare's lattice, turned not at all."""
    n, edges = 108, (2, 30, 22)
    want = lattice(tile, starts)
    basis, begins = space(*edges)
    rule = lattice(basis.reshape(n, 2, -1), begins)
    fixed = np.linalg.lstsq(rule, want, rcond=None)[0]
    free = basis @ np.linalg.svd(rule)[2][np.linalg.matrix_rank(rule):].T
    fixed = (basis @ fixed).reshape(n, 2)
    raw = outline(FOX, n)
    goal = (raw - raw.mean(0)) / np.sqrt(area(raw))
    weight = np.ones(n)
    for x, y, r, much in FOX_HEAVY:
        weight[np.hypot(raw[:, 0] - x, raw[:, 1] - y) < r] = much
    best = None
    for start in range(n):
        near, w = np.roll(goal, -start, 0), np.roll(weight, -start)
        got = smooth_fit(free, near, w, 0, fixed)
        off = np.sum((got - near) ** 2 * w[:, None])
        if best is None or off < best[0]:
            best = off, start
    print("fox: edges", edges, "off by", round(best[0] / n, 4))
    near = np.roll(goal, -best[1], 0)
    got = smooth_fit(free, near, np.roll(weight, -best[1]), 1.2, fixed)
    place = lambda q: (np.array(q, float) - raw.mean(0)) / np.sqrt(area(raw)) + (got - near).mean(0)
    strokes = [(.030, line((.34, .72), (.20, .95), 4)), (.024, arc(-.30, -.22, .30, -35, 120)),
               (.020, np.array([(-.86, .10), (-.92, -.02), (-.84, -.10), (-.92, -.20), (-.82, -.30), (-.86, -.40)])),
               (.020, np.array([(.98, .22), (.80, .21), (.66, .14), (.52, .02), (.44, -.12)]))]
    return dict(fox=recount(got, begins), fox_eye=[.05, place((.62, .50))], fox_strokes=[[w, place(a)] for w, a in strokes])


def hexagon(starts, tile):
    """The six-sided tile of the same lattice that looks most like a cube."""
    low, second, up = np.split(lattice(tile, starts), 3)
    across = second[0] - low[0]
    wide, high = across / 3, up[1] / 2
    corners = np.array([(wide / 2, -high), (-wide / 2, -high), (-wide, 0), (-wide / 2, high), (wide / 2, high), (wide, 0)]) + [low[0] / 2 + across / 4, 0]
    flat = np.concatenate([a + (b - a) * np.arange(m)[:, None] / m for a, b, m in zip(corners, np.roll(corners, -1, 0), COUNT)])
    return dict(flat=flat, across=across, down=up[1], glide=low)


def skin(shapes):
    """One set of triangles that covers all these outlines, and all between them, without a fold."""
    x, y = np.moveaxis(np.array(shapes), 2, 0)
    n = x.shape[1]
    cost, cut = np.zeros((n, n)), np.zeros((n, n), int)
    for gap in range(2, n):
        for i in range(n - gap):
            j, k = i + gap, np.arange(i + 1, i + gap)
            turn = (x[:, k] - x[:, [i]]) * (y[:, [j]] - y[:, [i]]) - (x[:, [j]] - x[:, [i]]) * (y[:, k] - y[:, [i]])
            long = ((x[:, j] - x[:, i]) ** 2 + (y[:, j] - y[:, i]) ** 2).mean()
            all_ = cost[i, k] + cost[k, j] + np.abs(turn).sum(0) * 500 + long * .05
            cut[i, j] = k[np.argmin(all_)]
            cost[i, j] = all_.min()
    result, todo = [], [(0, n - 1)]
    while todo:
        i, j = todo.pop()
        if j - i > 1:
            k = int(cut[i, j])
            result += [i, k, j]
            todo += [(i, k), (k, j)]
    return result


def arc(x, y, r, a, b):
    return np.array([(x + r * np.cos(t), y + r * np.sin(t)) for t in np.radians(np.linspace(a, b, 14))])


def line(a, b, m):
    return np.array([np.array(a) + (np.array(b) - a) * t for t in np.linspace(0, 1, m)])


def plain(it):
    """Numbers and lists, as JSON wants them."""
    if isinstance(it, dict):
        return {k: plain(v) for k, v in it.items()}
    if isinstance(it, np.ndarray):
        return np.round(it, 4).ravel().tolist()
    if isinstance(it, (list, tuple)):
        return [plain(v) for v in it]
    return it if isinstance(it, int) else round(float(it), 4)


def main():
    tile, starts, all_ = hare()
    all_ |= fox(tile, starts) | hexagon(starts, tile)
    a, b, c = all_["tile"], all_["fox"], all_["flat"]
    all_["skin"] = skin([a, b, c, (a + b) / 2, (b + c) / 2, (a + c) / 2])
    a, b, c = all_["sit"], all_["leap"], all_["fox"]
    all_["body_skin"] = skin([a, b, c, (a + b) / 2, (b + c) / 2, (a + c) / 2])
    Path(__file__).with_name("animals.json").write_text(json.dumps(plain(all_), separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
