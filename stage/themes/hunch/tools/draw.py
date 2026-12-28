"""Draws everything in this theme that is not drawn live. Run it as  python3 draw.py FOLDER [sheets] [letters FONTS]"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

import figures
from letters import save
from props import all_props

PAD = 9


def crop(piece):
    """A piece without the empty paper around it."""
    picture = piece["sheet"].layers()
    there = picture[..., :2].max(2) > .01
    rows, columns = np.flatnonzero(there.any(1)), np.flatnonzero(there.any(0))
    y0, y1, x0, x1 = rows[0], rows[-1] + 1, columns[0], columns[-1] + 1
    return picture[y0:y1, x0:x1], x0 / figures.FINE + piece["x"], y0 / figures.FINE + piece["y"]


def tips(piece, picture, x, y):
    """Where the pencil, or the brush, is at each moment, on the sheet: [moment, x, y, whether it touches]."""
    if piece["kind"] in ("paint", "blot"):
        rows, columns = np.nonzero(picture[..., 1] > .3)
        when = picture[rows, columns, 3]
        found = [[round((k + .5) / 32, 3), round(float(x + columns[now].mean() / figures.FINE), 1), round(float(y + rows[now].mean() / figures.FINE), 1), 1]
                 for k in range(32) for now in [(when >= k / 32) & (when < (k + 1) / 32)] if now.any()]
        return found
    if piece["kind"] in ("base", "slip", "prop"):
        return []
    return [[t, round(a + piece["x"], 1), round(b + piece["y"], 1), down] for t, a, b, down in piece["sheet"].path_of_pen(72)]


def pack(pieces, across, path):
    """All pieces of a sheet on one picture, and where each is there and on its sheet."""
    cut = [crop(p) for p in pieces]
    across = max(across, max(c[0].shape[1] for c in cut) + 2 * PAD)
    order = sorted(range(len(cut)), key=lambda k: -cut[k][0].shape[0])
    shelves, places, bottom = [], {}, 0     # Each shelf is [y, height, x].
    for k in order:
        h, w = (n + 2 * PAD for n in cut[k][0].shape[:2])
        fits = [s for s in shelves if s[1] >= h and across - s[2] >= w]
        if fits:
            shelf = min(fits, key=lambda s: s[1])
        else:
            shelf = [bottom, h, 0]
            shelves.append(shelf)
            bottom += h
        places[k] = shelf[2] + PAD, shelf[0] + PAD
        shelf[2] += w
    whole = np.zeros((bottom, across, 4), "f4")
    out = []
    for k, (piece, (picture, x, y)) in enumerate(zip(pieces, cut)):
        h, w = picture.shape[:2]
        px, py = places[k]
        whole[py:py+h, px:px+w] = picture
        out.append(dict(name=piece["name"], kind=piece["kind"], cell=[px, py, w, h], at=[round(x, 1), round(y, 1)],
                        long=round(piece["sheet"].clock), turn=piece.get("turn", 0), tips=tips(piece, picture, x, y)))
    save(whole, path)
    return out


def tile(path, high, wide, soft):
    """Noise without a seam."""
    dice = np.random.default_rng(4)
    noise = sum(ndimage.gaussian_filter(dice.normal(0, 1, (high, wide)), s, mode="wrap") * m for s, m in soft)
    noise = (noise - noise.mean()) / noise.std()
    shade = np.clip(128 + 46 * noise, 0, 255).astype("u1")
    Image.fromarray(shade).convert("RGB").save(path, quality=88, method=6)
    print(path.name, path.stat().st_size)


def main():
    folder, what = Path(sys.argv[1]), sys.argv[2:] or ["sheets"]
    if "letters" in what:
        import letters
        letters.font(Path(what[what.index("letters") + 1]) / "Hunch.ttf", letters.draw_all(folder))
    if "sheets" in what:
        table = {"fine": figures.FINE, "ground": figures.GROUND, "steps": figures.STEPS, "sheets": []}
        for n, draw in enumerate((figures.plan, figures.microphone, figures.tambourine, figures.bar)):
            case = figures.Case(n + 1)
            draw(case)
            table["sheets"].append(dict(pieces=pack(case.pieces, 1460, folder / f"sheet{n + 1}.webp"), **{what: [[[round(float(v), 1) for v in q] for q in line] for line in getattr(case, what)] for what in ("lines", "arrows")},
                                        rings=[[round(float(v), 1) for v in ring] for ring in case.rings]))
        table["props"] = pack(all_props().pieces, 1024, folder / "props.webp")
        (folder / "sheets.json").write_text(json.dumps(table, separators=(",", ":")))
        tile(folder / "tooth.webp", 512, 512, [(.7, 3.), (2.2, 3.4), (9, 4.), (40, 9.)])
        tile(folder / "streaks.webp", 512, 512, [((1.1, 40), 8.), ((4, 90), 10.)])


main()
