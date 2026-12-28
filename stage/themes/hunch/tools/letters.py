"""Draws the letters of the lyrics: four of each, in letters.webp with a table in letters.json, and the plain font
Hunch.ttf, which gives the words their measure and the crowd its type. Run it as  python3 letters.py FOLDER FONTS"""
import json
import sys
import unicodedata

import numpy as np
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from PIL import Image
from scipy.spatial import cKDTree
from shapely import affinity
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from alphabet import SPACE, WIDE, big, outline
from hand import FINE, Hand, Sheet, even, oval

EM = 140.                # Points of the picture to one em of type.
CAP = .74                # A capital, in em.
TALL = CAP * EM
EACH = 4
PAD = 13
ACROSS = 2048
LICENSE = "This Font Software is licensed under the SIL Open Font License, Version 1.1."


def ruled(points, wide=.10):
    return [LineString(p).buffer(wide / 2, cap_style="flat", join_style="mitre") for p in points]


# Marks above and below a letter, from its middle, in capital heights.
MARKS = {
    "\u0301": [[(-.06, -.09), (.10, -.26)]], "\u0300": [[(.06, -.09), (-.10, -.26)]], "\u0302": [[(-.15, -.09), (0, -.24), (.15, -.09)]],
    "\u030c": [[(-.15, -.24), (0, -.09), (.15, -.24)]], "\u0308": [[(-.13, -.10), (-.13, -.21)], [(.13, -.10), (.13, -.21)]],
    "\u0303": [[(-.17, -.10), (-.07, -.20), (.05, -.12), (.16, -.22)]], "\u030a": [oval((0, -.17), .08, .08)], "\u0327": [[(.02, 1), (.05, 1.10), (-.08, 1.20)]],
    "\u0304": [[(-.15, -.16), (.15, -.16)]], "\u0307": [[(0, -.10), (0, -.21)]],
}


def mark(c, hand):
    jog = lambda p: [(x + hand.near(.008), y + hand.near(.008)) for x, y in p]  # noqa: E731
    lines = [np.array(jog(p)) for p in MARKS[c]]
    return unary_union(ruled(lines, .115)), lines, [.115] * len(lines)


def one(c, hand):
    """A letter as its four layers, and where its foot is in them."""
    shape, paths, wides = mark(c, hand) if c in MARKS else big(c, hand)
    x0, y0, x1, y1 = shape.bounds
    left, top = np.floor(x0 * TALL) - PAD, np.floor(y0 * TALL) - PAD
    wide, tall = int(np.ceil(x1 * TALL) + PAD - left), int(np.ceil(y1 * TALL) + PAD - top)
    sheet = Sheet(wide, tall, hand)
    at = np.array([-left, -top])
    outline(sheet, shape, at, TALL, 4.6 if c not in MARKS else 3.6, 1.0, .040)
    # The paint does not quite keep to the line.
    slip = hand.dice.normal(0, .8, 2)
    filled = affinity.affine_transform(shape, [TALL, 0, 0, TALL, *(at + slip)]).buffer(.9)
    sheet.paint = sheet._area(filled, 1.4)
    h, w = sheet.paint.shape
    y, x = np.mgrid[0:h, 0:w]
    spots = (np.stack([x.ravel(), y.ravel()], 1) / sheet.z - at) / TALL
    total = sum(max(.2, LineString(p).length) for p in paths)
    best, gone = np.full(len(spots), 9.), 0.
    nearest, spare = np.full(len(spots), 9.), np.zeros(len(spots))
    bristle = np.convolve(hand.dice.normal(0, 1, 400), np.ones(3) / 3, "same") * .05
    for path, s in zip(paths, wides):
        p = even(path, .012)
        far, n = cKDTree(p).query(spots)
        n0 = np.clip(n, 1, len(p) - 1)
        way = p[n0] - p[n0 - 1]
        side = (spots - p[n0]) @ np.array([[0, -1], [1, 0]]).T
        side = (side * way).sum(1) / np.maximum(np.hypot(*way.T), 1e-9)
        share = max(.2, LineString(path).length) / total
        t = gone + share * np.clip(n / (len(p) - 1) + bristle[(side * 90).astype(int) % 400], 0, 1)
        best = np.where((far < s * .58) & (t < best), t, best)
        spare = np.where(far < nearest, t, spare)
        nearest = np.minimum(nearest, far)
        gone += share
    t = np.where(best < 5, best, spare).reshape(h, w)
    sheet.when_paint = np.where(sheet.paint > .02, .01 + .97 * t, -1).astype("f4")
    return sheet.layers(), (-left, -top + TALL)


def draw_all(folder):
    cells, table = [], {}
    for n, c in enumerate([*WIDE, *MARKS]):
        table[c] = []
        for k in range(EACH if c.isalpha() or c in "'" else 2):
            picture, foot = one(c, Hand(1000 * n + k))
            cells.append((c, picture, foot))
    order = sorted(range(len(cells)), key=lambda k: -cells[k][1].shape[0])
    x = y = row = 0
    places = {}
    for k in order:
        h, w = cells[k][1].shape[:2]
        if x + w > ACROSS:
            x, y, row = 0, y + row, 0
        places[k] = x, y
        x, row = x + w, max(row, h)
    whole = np.zeros((y + row, ACROSS, 4), "f4")
    for k, (c, picture, foot) in enumerate(cells):
        h, w = picture.shape[:2]
        x, y = places[k]
        whole[y:y+h, x:x+w] = picture
        table[c].append([x, y, w, h, round(foot[0], 1), round(foot[1], 1)])
    save(whole, folder / "letters.webp")
    joined = {}
    for n in range(0xC0, 0x180):
        parts = unicodedata.normalize("NFD", chr(n))
        if len(parts) == 2 and parts[0] in WIDE and parts[1] in MARKS:
            joined[chr(n)] = [parts[0], parts[1], round(WIDE[parts[0]] / 2 * CAP, 4)]
    (folder / "letters.json").write_text(json.dumps({"em": EM, "cells": table, "joined": joined}, ensure_ascii=False, separators=(",", ":")))
    return joined


def save(layers, path):
    """Few enough shades that the file stays small, and as many as one can see."""
    steps = np.array([24, 24, 85, 85])
    seen = np.round(np.clip(layers, 0, 1) * steps) / steps
    Image.fromarray((seen * 255).round().astype("u1"), "RGBA").save(path, lossless=True, quality=100, method=6, exact=True)
    print(path.name, layers.shape, path.stat().st_size)


def font(path, joined):
    unit = 1000 * CAP
    glyphs, widths, names, codes = {}, {}, [".notdef", "space"], {32: "space", 160: "space"}

    def glyph(shape):
        pen = TTGlyphPen(None)
        for part in getattr(shape, "geoms", [shape]):
            for ring, way in [(part.exterior, True), *((r, False) for r in part.interiors)]:
                p = np.array(ring.simplify(.002).coords)[:-1]
                p = np.stack([p[:, 0], 1 - p[:, 1]], 1) * unit
                if (Polygon(p).exterior.is_ccw) == way:
                    p = p[::-1]
                pen.moveTo(tuple(p[0].round().astype(int)))
                for q in p[1:]:
                    pen.lineTo(tuple(q.round().astype(int)))
                pen.closePath()
        return pen.glyph()
    glyphs[".notdef"], glyphs["space"] = TTGlyphPen(None).glyph(), TTGlyphPen(None).glyph()
    widths[".notdef"], widths["space"] = (500, 0), (round(.40 * unit), 0)
    shapes = {c: big(c, Hand(77 + n), .5)[0] for n, c in enumerate(WIDE)}
    side = SPACE / 2 * unit
    for c, parts in [*((c, None) for c in WIDE), *joined.items()]:
        base = parts[0] if parts else c
        shape = shapes[base]
        if parts:
            shape = unary_union([shape, affinity.translate(mark(parts[1], Hand(5))[0], WIDE[base] / 2, 0)])
        name = f"uni{ord(c):04X}"
        names.append(name)
        codes[ord(c)] = name
        if len(c.lower()) == 1:
            codes[ord(c.lower())] = name
        glyphs[name] = glyph(affinity.translate(shape, SPACE / 2, 0))
        widths[name] = (round(WIDE[base] * unit + 2 * side), 0)
    for like, real in {"’": "'", "‘": "'", "“": '"', "”": '"', "—": "–"}.items():
        codes[ord(like)] = f"uni{ord(real):04X}"
    build = FontBuilder(1000, isTTF=True)
    build.setupGlyphOrder(names)
    build.setupCharacterMap(codes)
    build.setupGlyf(glyphs)
    build.setupHorizontalMetrics({n: (w, build.font["glyf"][n].xMin if hasattr(build.font["glyf"][n], "xMin") else 0) for n, (w, _) in widths.items()})
    build.setupHorizontalHeader(ascent=870, descent=-130)
    build.setupNameTable({"familyName": "Hunch", "styleName": "Regular", "copyright": "Copyright 2026 The Hunch Project Authors", "licenseDescription": LICENSE, "licenseInfoURL": "https://openfontlicense.org"})
    build.setupOS2(sTypoAscender=870, sTypoDescender=-130, usWinAscent=1000, usWinDescent=200, sCapHeight=740)
    build.setupPost()
    build.save(path)
    print(path.name, len(names), "glyphs", path.stat().st_size)


if __name__ == "__main__":
    from pathlib import Path
    font(Path(sys.argv[2]) / "Hunch.ttf", draw_all(Path(sys.argv[1])))
