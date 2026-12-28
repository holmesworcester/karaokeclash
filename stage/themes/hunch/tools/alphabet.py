"""Our own capitals. BIG is a tall, narrow, top-heavy alphabet that is built from thick strokes, outlined and then
filled in. SMALL is what the same hand writes in one stroke. Every letter is made anew each time it is asked for."""
import math

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from hand import even, normals, rounded, smooth

S = .205      # How thick a stroke of BIG is, where a capital is 1 high.


def strokes(c, w, s=S):
    """The strokes of a big letter in the order in which they are painted: ("bar", a, b) or ("bend", points, radius)."""
    L, R, T, B = s / 2, w - s / 2, s * .44, 1 - s * .44
    M, r = .53, min(.23, (w - s) * .48)
    stem = ("bar", (L, 0), (L, 1))
    left, right = ("bar", (s * .46, 1.02), (w * .5 - s * .20, -.02)), ("bar", (w * .5 + s * .20, -.02), (w - s * .46, 1.02))
    flat = lambda y, a=0., b=w: ("bar", (a, y), (b, y))  # noqa: E731
    return {
        "A": [left, right, flat(.715, w * .2, w * .8)],
        "B": [stem, ("bend", [(L, T), (R - .035, T), (R - .035, M - .03), (L, M - .03)], r), ("bend", [(L, M - .03), (R, M - .03), (R, B), (L, B)], r)],
        "C": [("bend", [(R, .32), (R, T), (L, T), (L, B), (R, B), (R, .68)], r)],
        "D": [stem, ("bend", [(L, T), (R, T), (R, B), (L, B)], r * 1.1)],
        "E": [stem, flat(T), flat(M, 0, w * .9), flat(B)],
        "F": [stem, flat(T), flat(M, 0, w * .88)],
        "G": [("bend", [(R, .30), (R, T), (L, T), (L, B), (R, B), (R, .55)], r), flat(.60, w * .52, w)],
        "H": [stem, ("bar", (R, 0), (R, 1)), flat(.56)],
        "I": [stem],
        "J": [("bend", [(R, 0), (R, B), (L, B), (L, .66)], r)],
        "K": [stem, ("bar", (w - s * .42, -.03), (L + .01, .62)), ("bar", (w * .40, .40), (w - s * .40, 1.03))],
        "L": [stem, flat(B)],
        "M": [stem, ("bar", (s * .55, -.02), (w / 2, .76)), ("bar", (w - s * .55, -.02), (w / 2, .76)), ("bar", (R, 0), (R, 1))],
        "N": [stem, ("bar", (s * .50, -.02), (w - s * .50, 1.02)), ("bar", (R, 0), (R, 1))],
        "O": [("loop", [(L, T), (L, B), (R, B), (R, T)], r * 1.05)],
        "P": [stem, ("bend", [(L, T), (R, T), (R, .60), (L, .60)], r)],
        "Q": [("loop", [(L, T), (L, B), (R, B), (R, T)], r * 1.05), ("bar", (w * .50, .70), (w * .98, 1.10))],
        "R": [stem, ("bend", [(L, T), (R, T), (R, .57), (L, .57)], r), ("bar", (w * .46, .54), (w - s * .42, 1.03))],
        "S": [("bend", [(R, .29), (R, T), (L, T), (L, M - .02), (R, M - .02), (R, B), (L, B), (L, .71)], r * .98)],
        "T": [flat(T), ("bar", (w / 2, 0), (w / 2, 1))],
        "U": [("bend", [(L, 0), (L, B), (R, B), (R, 0)], r)],
        "V": [("bar", (s * .46, -.02), (w * .5 - s * .16, 1.02)), ("bar", (w - s * .46, -.02), (w * .5 + s * .16, 1.02))],
        "W": [("bar", (s * .46, -.02), (w * .29, 1.02)), ("bar", (w * .5, .12), (w * .29, 1.02)), ("bar", (w * .5, .12), (w * .71, 1.02)), ("bar", (w - s * .46, -.02), (w * .71, 1.02))],
        "X": [("bar", (s * .5, -.02), (w - s * .46, 1.02)), ("bar", (w - s * .5, -.02), (s * .46, 1.02))],
        "Y": [("bar", (s * .46, -.02), (w / 2, .60)), ("bar", (w - s * .46, -.02), (w / 2, .60)), ("bar", (w / 2, .52), (w / 2, 1))],
        "Z": [flat(T), ("bar", (w - s * .5, .06), (s * .5, .94)), flat(B)],
        "0": [("loop", [(L, T), (L, B), (R, B), (R, T)], r * 1.05), ("bar", (w * .5, .42), (w * .5, .58))],
        "1": [("bar", (w - s * .5, 0), (w - s * .5, 1)), ("bar", (w - s * .4, .02), (0, .26))],
        "2": [("bend", [(L, .30), (L, T), (R, T), (R, .44), (L, .80), (L, B), (w, B)], r * .85)],
        "3": [("bend", [(L, .24), (L, T), (R - .02, T), (R - .02, M - .03), (w * .36, M - .03)], r * .9), ("bend", [(w * .36, M - .03), (R, M - .03), (R, B), (L, B), (L, .76)], r * .9)],
        "4": [("bar", (w * .62, -.02), (s * .40, .72)), flat(.72), ("bar", (w * .72, .34), (w * .72, 1))],
        "5": [flat(T, s * .2, w * .96), ("bar", (L, 0), (L, .5)), ("bend", [(L, .43), (R, .43), (R, B), (L, B), (L, .74)], r)],
        "6": [("bend", [(R, .25), (R, T), (L, T), (L, .6)], r), ("loop", [(L, .46), (L, B), (R, B), (R, .46)], r)],
        "7": [flat(T), ("bar", (w - s * .55, .04), (w * .36, 1.02))],
        "8": [("loop", [(R - .02, T), (L + .02, T), (L + .02, M - .03), (R - .02, M - .03)], r * .9), ("loop", [(L, M - .03), (L, B), (R, B), (R, M - .03)], r)],
        "9": [("loop", [(R, .54), (R, T), (L, T), (L, .54)], r), ("bend", [(R, .4), (R, B), (L, B), (L, .75)], r)],
        ".": [("bar", (w / 2, 1 - s * 1.05), (w / 2, 1))],
        ",": [("bar", (w * .56, 1 - s * 1.05), (w * .34, 1.17))],
        "'": [("bar", (w * .56, 0), (w * .40, .30))],
        '"': [("bar", (w * .24, 0), (w * .20, .30)), ("bar", (w * .76, 0), (w * .72, .30))],
        "!": [("bar", (w / 2, 0), (w / 2, .66)), ("bar", (w / 2, 1 - s * 1.05), (w / 2, 1))],
        "?": [("bend", [(L, .30), (L, T), (R, T), (R, .46), (w / 2, .52), (w / 2, .70)], r * .8), ("bar", (w / 2, 1 - s * 1.05), (w / 2, 1))],
        "-": [flat(.55)],
        "–": [flat(.55)],
        ":": [("bar", (w / 2, .30), (w / 2, .30 + s)), ("bar", (w / 2, 1 - s), (w / 2, 1))],
        ";": [("bar", (w / 2, .30), (w / 2, .30 + s)), ("bar", (w * .56, 1 - s), (w * .34, 1.15))],
        "(": [("bend", [(w, -.02), (L, .1), (L, .9), (w, 1.06)], .3)],
        ")": [("bend", [(0, -.02), (R, .1), (R, .9), (0, 1.06)], .3)],
        "/": [("bar", (w - s * .4, -.05), (s * .4, 1.05))],
        "&": [("bend", [(w, 1.0), (L + .06, .30), (L + .06, T), (R - .10, T), (R - .10, .34), (L, .62), (L, B), (R - .06, B), (R, .60)], .11)],
        "+": [("bar", (w / 2, .28), (w / 2, .82)), flat(.55)],
        "=": [flat(.40), flat(.70)],
        "%": [("loop", [(s * .4, s * .4), (s * .4, .36), (w * .34, .36), (w * .34, s * .4)], .08), ("bar", (w - s, 0), (s, 1)), ("loop", [(w * .66, .64), (w * .66, 1 - s * .4), (w - s * .4, 1 - s * .4), (w - s * .4, .64)], .08)],
        "*": [("bar", (w / 2, 0), (w / 2, .44)), ("bar", (0, .10), (w, .34)), ("bar", (w, .10), (0, .34))],
        "#": [("bar", (w * .36, 0), (w * .28, 1)), ("bar", (w * .72, 0), (w * .64, 1)), flat(.34), flat(.68)],
        "$": [("bend", [(R, .29), (R, T), (L, T), (L, M - .02), (R, M - .02), (R, B), (L, B), (L, .71)], r * .98), ("bar", (w / 2, -.08), (w / 2, 1.08))],
    }[c]


WIDE = dict({c: .60 for c in "ABCDEFGHJKLNOPQRSTUVXYZ023456789&"}, A=.66, E=.52, F=.51, L=.50, J=.52, M=.84, W=.94, T=.58, V=.64, X=.64, Y=.63, K=.63, N=.64, I=S,
            **{"1": .40, ".": .24, ",": .26, "'": .22, '"': .40, "!": .24, "?": .56, "-": .36, "–": .56, ":": .24, ";": .26, "(": .32, ")": .32, "/": .50, "&": .68, "+": .52, "=": .5, "%": .9, "*": .46, "#": .70, "$": .60})
THIN = "&%#$*+=-–"
SPACE = .150     # Between two letters.


def big(c, hand, loose=1.):
    """A letter as [its shape, the paths of its paint strokes, their widths], in capital heights, with its foot at y = 1."""
    w = WIDE[c]
    parts, paths, wides = [], [], []
    turn, lean, tall = hand.near(.9 * loose), hand.near(.9 * loose), 1 + hand.near(.010 * loose)
    jog = lambda p, much=.011: (p[0] + hand.near(much * loose), p[1] + hand.near(much * loose))  # noqa: E731
    for kind, *how in strokes(c, w):
        s = S * (.62 if c in "%#*" else .78 if c in THIN else 1) * (1 + hand.near(.055 * loose))
        if kind == "bar":
            a, b = (np.array(jog(p)) for p in how)
            if abs(a[1] - b[1]) < .06:
                s *= .86                          # Lying strokes look thicker than they are.
            way = (b - a) / max(1e-6, np.hypot(*(b - a)))
            side = np.array([-way[1], way[0]]) * s / 2
            top, foot = (1.07, .95) if a[1] < b[1] else (.95, 1.07)
            parts.append(Polygon([a + side * top, b + side * foot, b - side * foot, a - side * top]))
            paths.append(np.array([a, b]))
        else:
            r = how[1] * (1 + hand.near(.06 * loose))
            path = rounded([jog(p) for p in how[0]], r, closed=kind == "loop")
            line = LineString(path)
            parts.append(line.buffer(s * .47, cap_style="flat", join_style="round"))
            paths.append(path)
        wides.append(s)
    shape = unary_union([p.buffer(.004) for p in parts])
    if c not in ",;Q()/$":
        shape = shape.intersection(box(-.2, 0, w + .2, 1))
    move = lambda g: affinity.skew(affinity.scale(affinity.rotate(g, turn, origin=(w / 2, 1)), 1, tall, origin=(0, 1)), lean, origin=(0, 1))  # noqa: E731
    return move(shape), [np.array(move(LineString(even(p, .02))).coords) for p in paths], wides


def corners(ring, sharp=33.):
    """The edges of an outline, cut at its corners."""
    p = np.array(ring.simplify(.004).coords)[:-1]
    a, b = p - np.roll(p, 1, 0), np.roll(p, -1, 0) - p
    turn = np.degrees(np.abs((np.arctan2(b[:, 1], b[:, 0]) - np.arctan2(a[:, 1], a[:, 0]) + np.pi) % (2 * np.pi) - np.pi))
    cut = np.flatnonzero(turn > sharp)
    if len(cut) == 0:
        return [np.vstack([p, p[:3]])], True
    return [p[np.arange(i, j + 1 if j > i else j + len(p) + 1) % len(p)] for i, j in zip(cut, np.roll(cut, -1))], False


def outline(sheet, shape, at, size, wide=3., press=.95, over=.045):
    """An outline as somebody rules it who learned to draw plans: edge by edge, and a little past each corner."""
    hand = sheet.hand
    for one in getattr(shape, "geoms", [shape]):
        for ring in [one.exterior, *one.interiors]:
            edges, whole = corners(ring)
            for e in edges:
                e = even(e, .012) if len(e) > 2 or True else e
                if len(e) > 3 and not whole:
                    a, b = hand.between(.1, 1.2) * over, hand.between(.1, 1.2) * over
                    e = np.vstack([e[0] - (e[2] - e[0]) / np.hypot(*(e[2] - e[0])) * a, e, e[-1] + (e[-1] - e[-3]) / np.hypot(*(e[-1] - e[-3])) * b])
                path = e * size + at
                sheet.line(path, wide * hand.between(.88, 1.12), press, .0075 * size, .45 * size, .30)
                if hand.dice.random() < .30:
                    sheet.line(path + hand.dice.normal(0, .010 * size, 2), wide * .45, press * .45, .009 * size, .5 * size, .5)


# What the pen writes in one stroke. Points in a box 1 high, "~" in front of those that a curve runs through.
def _arc(cx, cy, a, b, start, stop, n=9):
    t = np.radians(np.linspace(start, stop, n))
    return np.stack([cx + a * np.cos(t), cy + b * np.sin(t)], 1)


J = np.vstack
SMALL = {
    "A": (.68, [[(.0, 1), (.34, 0)], [(.34, 0), (.68, 1)], [(.10, .68), (.58, .66)]]),
    "B": (.56, [[(0, 0), (0, 1)], J([[(0, 0)], _arc(.24, .23, .25, .23, -90, 90), [(0, .46)]]), J([[(0, .46)], _arc(.27, .73, .29, .27, -90, 90), [(0, 1)]])]),
    "C": (.62, [_arc(.36, .5, .36, .5, -48, -312, 16)]),
    "D": (.62, [[(0, 0), (0, 1)], J([[(0, 0)], _arc(.18, .5, .44, .5, -90, 90, 13), [(0, 1)]])]),
    "E": (.50, [[(0, 0), (0, 1)], [(0, .01), (.48, 0)], [(0, .50), (.40, .49)], [(0, 1), (.50, .99)]]),
    "F": (.48, [[(0, 0), (0, 1)], [(0, .01), (.48, 0)], [(0, .50), (.38, .49)]]),
    "G": (.66, [J([_arc(.36, .5, .36, .5, -48, -330, 17), [(.66, .56)]]), [(.40, .57), (.68, .56)]]),
    "H": (.60, [[(0, 0), (0, 1)], [(.60, 0), (.60, 1)], [(0, .56), (.60, .54)]]),
    "I": (.04, [[(.02, 0), (.02, 1)]]),
    "J": (.44, [J([[(.42, 0), (.42, .7)], _arc(.21, .74, .21, .26, 0, 165, 9)])]),
    "K": (.56, [[(0, 0), (0, 1)], [(.52, 0), (.02, .60)], [(.18, .42), (.56, 1)]]),
    "L": (.48, [[(0, 0), (0, 1)], [(0, 1), (.48, .99)]]),
    "M": (.78, [[(.02, 1), (.04, 0)], [(.04, 0), (.39, .72)], [(.39, .72), (.74, 0)], [(.74, 0), (.77, 1)]]),
    "N": (.62, [[(0, 1), (0, 0)], [(0, 0), (.60, 1)], [(.61, 1), (.61, 0)]]),
    "O": (.72, [_arc(.36, .5, .36, .5, -100, -468, 22)]),
    "P": (.54, [[(0, 0), (0, 1)], J([[(0, 0)], _arc(.25, .28, .28, .28, -90, 90), [(0, .56)]])]),
    "Q": (.74, [_arc(.36, .5, .36, .5, -100, -468, 22), [(.42, .70), (.78, 1.08)]]),
    "R": (.56, [[(0, 0), (0, 1)], J([[(0, 0)], _arc(.25, .27, .28, .27, -90, 90), [(0, .54)]]), [(.24, .54), (.56, 1)]]),
    "S": (.52, [smooth([(.48, .14), (.26, 0), (.04, .20), (.24, .46), (.50, .74), (.26, 1), (.0, .85)], each=5)]),
    "T": (.58, [[(0, .01), (.58, 0)], [(.29, 0), (.29, 1)]]),
    "U": (.60, [J([[(0, 0), (0, .64)], _arc(.30, .68, .30, .32, 180, 0, 11), [(.60, 0)]])]),
    "V": (.62, [[(0, 0), (.31, 1)], [(.31, 1), (.62, 0)]]),
    "W": (.92, [[(0, 0), (.22, 1)], [(.22, 1), (.46, .16)], [(.46, .16), (.70, 1)], [(.70, 1), (.92, 0)]]),
    "X": (.60, [[(0, 0), (.60, 1)], [(.58, 0), (0, 1)]]),
    "Y": (.60, [[(0, 0), (.30, .50)], [(.60, 0), (.30, .50)], [(.30, .50), (.29, 1)]]),
    "Z": (.56, [[(.02, .01), (.55, 0)], [(.55, 0), (0, 1)], [(0, 1), (.56, .99)]]),
    "0": (.56, [_arc(.28, .5, .28, .5, -100, -468, 20)]),
    "1": (.22, [[(0, .20), (.16, 0)], [(.16, 0), (.16, 1)]]),
    "2": (.54, [J([_arc(.27, .27, .26, .27, -170, 30, 10), [(.02, .99)]]), [(.02, .99), (.55, .98)]]),
    "3": (.52, [_arc(.24, .25, .25, .25, -150, 90, 10), _arc(.24, .73, .28, .27, -90, 150, 11)]),
    "4": (.60, [[(.40, 0), (.0, .68)], [(.0, .68), (.60, .67)], [(.44, .36), (.44, 1)]]),
    "5": (.52, [[(.06, .01), (.48, 0)], J([[(.06, .01), (.04, .44)], _arc(.23, .69, .29, .31, -110, 140, 12)])]),
    "6": (.54, [smooth([(.44, .02), (.12, .34), (.02, .70), (.27, 1), (.53, .72), (.28, .46), (.03, .66)], each=5)]),
    "7": (.52, [[(0, .01), (.52, 0)], [(.52, 0), (.16, 1)]]),
    "8": (.54, [_arc(.27, .24, .22, .24, -80, -440, 16), _arc(.27, .74, .27, .26, -90, 270, 16)]),
    "9": (.52, [_arc(.25, .29, .25, .29, 0, -360, 16), [(.50, .29), (.44, 1)]]),
    ".": (.04, [[(.02, .97), (.03, 1.0)]]),
    ",": (.06, [[(.05, .94), (.0, 1.16)]]),
    "'": (.05, [[(.04, 0), (.01, .24)]]),
    '"': (.20, [[(.02, 0), (.0, .24)], [(.20, 0), (.18, .24)]]),
    ":": (.04, [[(.02, .34), (.03, .38)], [(.02, .94), (.03, .98)]]),
    ";": (.06, [[(.04, .34), (.05, .38)], [(.05, .94), (.0, 1.16)]]),
    "!": (.04, [[(.02, 0), (.02, .68)], [(.02, .96), (.03, 1)]]),
    "?": (.46, [J([_arc(.23, .24, .22, .24, -170, 60, 10), [(.22, .54), (.21, .70)]]), [(.21, .96), (.22, 1)]]),
    "-": (.32, [[(0, .54), (.32, .53)]]),
    "–": (.60, [[(0, .54), (.60, .52)]]),
    "(": (.18, [_arc(.36, .5, .36, .62, -120, -240, 9)]),
    ")": (.18, [_arc(-.18, .5, .36, .62, -60, 60, 9)]),
    "/": (.40, [[(.40, -.05), (0, 1.06)]]),
    "+": (.44, [[(0, .55), (.44, .54)], [(.22, .32), (.22, .78)]]),
    "=": (.44, [[(0, .42), (.44, .41)], [(0, .68), (.44, .67)]]),
    "*": (.34, [[(.17, 0), (.17, .40)], [(0, .10), (.34, .30)], [(.34, .10), (0, .30)]]),
    "%": (.70, [_arc(.14, .18, .14, .18, 0, -360, 10), [(.62, 0), (.08, 1)], _arc(.56, .82, .14, .18, 0, -360, 10)]),
    "&": (.64, [smooth([(.62, 1), (.12, .28), (.24, 0), (.40, .18), (.04, .70), (.20, 1), (.44, .88), (.60, .56)], each=5)]),
    "°": (.18, [_arc(.09, .10, .09, .10, 0, -360, 9)]),
    "#": (.56, [[(.20, .06), (.12, .96)], [(.46, .04), (.38, .94)], [(.02, .36), (.56, .34)], [(0, .68), (.54, .66)]]),
}
GAP, WORD = .20, .50


def measure(text, size, tight=1.):
    x = 0.
    for c in text:
        x += WORD * size if c == " " else (SMALL[c][0] + GAP) * size * tight
    return max(0., x - GAP * size * tight)


def write(sheet, text, x, y, size, wide=None, press=.85, tight=1., rush=2.2, lean=None):
    """One row of small capitals. Returns where it ends."""
    hand = sheet.hand
    wide = wide or size * .105
    rise = hand.wander(len(text) + 4, 1., 5., .022 * size)
    lean = hand.near(.02) if lean is None else lean
    for n, c in enumerate(text):
        if c == " ":
            x += WORD * size * hand.between(.92, 1.1)
            continue
        w, lines = SMALL[c]
        tall = size * (1 + hand.near(.028))
        broad = tight * (1 + hand.near(.05))
        tip = lean + hand.near(.018)
        for one in lines:
            p = np.array(one, float)
            q = np.stack([x + p[:, 0] * tall * broad + (1 - p[:, 1]) * tall * tip, y + p[:, 1] * tall + rise[n]], 1)
            q[0] += hand.dice.normal(0, .022 * size, 2)
            q[-1] += hand.dice.normal(0, .022 * size, 2)
            sheet.line(q, wide * hand.between(.9, 1.1), press, .012 * size, .7 * size, .22, rush)
        x += (w + GAP) * tall * tight
    return x - GAP * size * tight


def title(sheet, text, x, y, size, wide=2.6, press=.9, fill=None, loose=1.3):
    """A row of big capitals in outline. `fill` paints them, by a function of the shape."""
    shapes = []
    for c in text:
        if c == " ":
            x += .38 * size
            continue
        shape, _, _ = big(c, sheet.hand, loose)
        at = np.array([x, y + sheet.hand.near(.012 * size)])
        outline(sheet, shape, at, size, wide, press)
        shapes.append(affinity.affine_transform(shape, [size, 0, 0, size, *at]))
        x += (WIDE[c] + SPACE) * size
    if fill:
        for shape in shapes:
            fill(shape)
    return x - SPACE * size
