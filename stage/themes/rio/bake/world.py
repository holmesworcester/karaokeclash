"""Rasters of the land round Corcovado from open data: ground, cover, buildings, roads. Raw files for bake.cpp."""
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import map_coordinates, gaussian_filter, maximum_filter, zoom
from geo import *
from geotiff import Tiff
Image.MAX_IMAGE_PIXELS = None
OUT = ROOT + "bake/"
HALF, CELL = 17000, 10.0                 # The inner grid of ground and cover.
BX0, BY0, BW, BH, BC = -13600, -7800, 15000, 10200, 2.0   # Buildings and roads.

def mosaic():
    rows = [np.hstack([Tiff(ROOT + f"dem/{s}_00_{w}_00.tif").read(0, 0, 3600, 3600) for w in ("W044", "W043")]) for s in ("S23", "S24")]
    return np.vstack(rows).astype("f4")            # From -22 down to -24, from -44 to -42.

def ridge(x, y):
    """The summit, which radar maps smooth away: a narrow ridge with a cliff to the south and forest to the north."""
    line_ = np.array([[60, 8, 676], [38, 5, 690], [12, 1, 699], [0, 0, 699], [-10, 0, 698], [-26, -6, 686], [-48, -6, 667], [-75, -4, 659], [-105, -5, 654], [-135, 4, 646], [-170, 18, 634]], float)
    best = np.full(x.shape, -1e9)
    for a, b in zip(line_[:-1], line_[1:]):
        d = b - a
        t = np.clip(((x - a[0]) * d[0] + (y - a[1]) * d[1]) / (d[0] ** 2 + d[1] ** 2), 0, 1)
        px, py = x - a[0] - t * d[0], y - a[1] - t * d[1]
        far = np.hypot(px, py)
        south = np.clip(-py / (far + 1e-3) * .8 + px / (far + 1e-3) * .55, 0, 1)
        south = south * south * (3 - 2 * south)
        flat = 11.0
        e = np.maximum(0, far - flat)
        north_drop = 1.05 * e + 9 * (1 - np.exp(-e / 9))
        south_drop = 2.3 * e + 5 * (1 - np.exp(-e / 5)) - 0.0042 * np.minimum(e, 160) ** 2
        best = np.maximum(best, a[2] + t * d[2] - (north_drop * (1 - south) + south_drop * south))
    return best

def main():
    dem = mosaic()
    def deg(x, y):
        return LAT + y / KY, LON + x / KX
    def cop(x, y, order=1):
        la, lo = deg(x, y)
        return map_coordinates(dem, [(-22 - la) * 3600, (lo + 44) * 3600], order=order, mode="nearest", prefilter=False)
    n = int(2 * HALF / CELL)
    ax = -HALF + CELL * (np.arange(n) + .5)
    x, y = np.meshgrid(ax, ax)                      # Row 0 is the south.
    la, lo = deg(x, y)
    ground = map_coordinates(dem, [(-22 - la) * 3600, (lo + 44) * 3600], order=3, mode="nearest").astype("f4")
    # Cover, ten metres a cell.
    wc = Tiff(ROOT + "cover/wc.tif")
    lon0, lat1 = deg(-HALF - 100, HALF + 100)[1], deg(0, HALF + 100)[0]
    lon1, lat0 = deg(HALF + 100, 0)[1], deg(0, -HALF - 100)[0]
    w = wc.window(lon0, lat0, lon1, lat1)
    col, row = np.round((lon0 + 45) * 12000), np.round((-21 - lat1) * 12000)
    iy, ix = np.clip(((-21 - la) * 12000 - row), 0, w.shape[0] - 1).astype(int), np.clip(((lo + 45) * 12000 - col), 0, w.shape[1] - 1).astype(int)
    kind = w[iy, ix]
    # Surveyed heights at the feet of buildings take the roofs out of the radar's ground.
    pts = []
    for k in range(16):
        for e in load(f"b{k}.json"):
            try: el = float(e["tags"]["ele"])
            except (KeyError, ValueError): continue
            p = line(e).mean(0)
            pts.append((p[0], p[1], el))
    pts = np.array(pts)
    r = np.clip(pts[:, 2] - cop(pts[:, 0], pts[:, 1]), -30, 12)
    gx, gy = ((pts[:, 0] + HALF) / CELL).astype(int), ((pts[:, 1] + HALF) / CELL).astype(int)
    ok = (gx >= 0) & (gx < n) & (gy >= 0) & (gy < n)
    s, m = np.zeros((n, n)), np.zeros((n, n))
    np.add.at(s, (gy[ok], gx[ok]), r[ok]); np.add.at(m, (gy[ok], gx[ok]), 1)
    s, m = gaussian_filter(s, 6), gaussian_filter(m, 6)
    ground += (s / (m + .004)).astype("f4")
    built = gaussian_filter((kind == 50).astype("f4"), 3)
    smooth = gaussian_filter(ground, 4)
    ground = ground * (1 - .8 * built) + smooth * .8 * built      # No ghosts of tower blocks in the streets.
    # Peaks that the radar cut off.
    for e in load("map.json"):
        t = e.get("tags", {})
        if t.get("natural") != "peak" or "ele" not in t: continue
        try: el = float(t["ele"].replace(",", "."))
        except ValueError: continue
        px, py = (float(v) for v in xy(e["lat"], e["lon"]))
        if max(abs(px), abs(py)) > HALF - 400 or np.hypot(px, py) < 300: continue
        cx, cy, k = int((px + HALF) / CELL), int((py + HALF) / CELL), 40
        box = ground[cy - k:cy + k, cx - k:cx + k]
        yy, xx = np.mgrid[-k:k, -k:k] * CELL
        d = np.hypot(xx, yy)
        top = box[d < 90].max()
        if 3 < el - top < 110:
            keep = np.clip((box - (top - 170)) / 170, 0, 1)
            box += ((el - top) * keep * np.exp(-(d / 150) ** 4)).astype("f4")
            print("peak", t.get("name"), el, round(float(top)))
    # The Sugarloaf is far steeper than radar shows: a loaf of bare granite.
    a, b = (x - 5522) * .94 + (y - 367) * .34, -(x - 5522) * .34 + (y - 367) * .94
    loaf = np.hypot(a / 215, b / 165)
    dome = 392 * np.clip(1 - np.clip(loaf, 0, 1.2) ** 3.0, 0, 1) ** .62
    ground = np.maximum(ground, dome).astype("f4")
    near = np.hypot(x, y) < 420
    hill = ridge(x[near], y[near])
    ground[near] = np.logaddexp(ground[near] / 12, hill / 12) * 12
    water = gaussian_filter((kind == 80).astype("f4"), 1.0)
    ground = np.where(water > .5, np.minimum(ground, 3.0), np.maximum(ground, 1.0))
    lagoon = (np.hypot(x - 0, y + 2200) < 1700)
    sea = water > .5
    ground[sea & (ground < 8)] = 0
    ground.astype("f4").tofile(OUT + "ground.f4")
    # Fractions: tree, built, grass, bare, water.
    cover = np.stack([gaussian_filter((kind == c).astype("f4"), .8) for c in (10, 50, 30, 60, 80)], -1)
    # Outcrops, sand and grass from the map.
    def paint(rule, width=0):
        im = Image.new("L", (n, n)); dr = ImageDraw.Draw(im)
        for e in load("map.json"):
            t = e.get("tags", {})
            if not rule(t): continue
            shapes = [e] if "geometry" in e else [m for m in e.get("members", []) if m.get("role") != "inner" and "geometry" in m]
            for g in shapes:
                p = (line(g) + HALF) / CELL
                if len(p) > 2: dr.polygon([tuple(q) for q in p], fill=255)
        return gaussian_filter(np.asarray(im).astype("f4") / 255, .7)
    rock = paint(lambda t: t.get("natural") == "bare_rock")
    rock = np.maximum(rock, 2.0 * np.clip((1.02 - loaf) / .1, 0, 1) * np.clip((loaf - .22) / .08, 0, 1))
    sand = paint(lambda t: t.get("natural") in ("beach", "sand"))
    lawn = paint(lambda t: t.get("leisure") in ("pitch", "golf_course", "stadium", "track"))
    graves = paint(lambda t: t.get("landuse") == "cemetery")
    np.concatenate([cover, np.stack([rock, sand, lawn, graves], -1)], -1).astype("f4").tofile(OUT + "cover.f4")
    # The wide land beyond, coarser.
    m = 1500
    ax2 = -90000 + 120.0 * (np.arange(m) + .5)
    X, Y = np.meshgrid(ax2, ax2)
    la2, lo2 = deg(X, Y)
    wide = map_coordinates(gaussian_filter(dem, 1.5), [(-22 - la2) * 3600, (lo2 + 44) * 3600], order=1, mode="constant", cval=0).astype("f4")
    wide[(la2 > -22.001)] = 0
    wide.tofile(OUT + "wide.f4")
    big = np.zeros((m, m, 3), "f4")
    # One line in eight of the whole tile is enough out there.
    rows = np.clip((-21 - la2) * 12000, 0, 35999).astype(int); cols = np.clip((lo2 + 45) * 12000, 0, 35999).astype(int)
    full = np.zeros((4500, 4500), "u1")
    for ty in range(0, 36000, 1024):
        part = wc.read(0, ty, 36000, min(36000, ty + 1024))
        ys = [y for y in range(0, 36000, 8) if ty <= y < ty + 1024]
        full[[y // 8 for y in ys]] = part[[y - ty for y in ys]][:, ::8]
    k2 = full[rows // 8, cols // 8]
    for c, code in enumerate((10, 50, 80)):
        big[..., c] = (k2 == code) | ((la2 > -24) & (code == 80) & (k2 == 0))
    big.tofile(OUT + "widecover.f4")
    # Buildings.
    ids = Image.new("I", (BW, BH)); dr = ImageDraw.Draw(ids)
    table = [(0, 0, 0, 0)]
    rng = np.random.default_rng(4)
    for k in range(16):
        for e in load(f"b{k}.json"):
            t = e.get("tags", {})
            p = (line(e) - (BX0, BY0)) / BC
            if len(p) < 4 or p.min() < 0 or p[:, 0].max() >= BW or p[:, 1].max() >= BH: continue
            area = .5 * abs(np.sum(p[:-1, 0] * p[1:, 1] - p[1:, 0] * p[:-1, 1])) * BC * BC
            try: h = float(t.get("height", "").split()[0])
            except (ValueError, IndexError):
                try: h = 3.1 * float(t["building:levels"]) + 1
                except (KeyError, ValueError): h = 0
            if h <= 0: h = -1.0                    # Not known: take it from the neighbours.
            table.append((h, area, *line(e).mean(0)))
            dr.polygon([tuple(q) for q in p], fill=len(table) - 1)
    table = np.array(table, "f4")
    known = table[:, 0] > 0
    from scipy.spatial import cKDTree
    tree = cKDTree(table[known][:, 2:])
    un = np.where(table[:, 0] < 0)[0]
    d, i = tree.query(table[un][:, 2:], k=6)
    pick = i[np.arange(len(un)), rng.integers(0, 6, len(un))]
    table[un, 0] = np.where(d[:, 0] < 400, table[known][pick, 0], np.where(table[un, 1] > 180, rng.choice([8, 12, 24, 36, 45], len(un)), rng.uniform(3, 8, len(un))))
    table.tofile(OUT + "houses.f4")
    np.asarray(ids, "i4").tofile(OUT + "ids.i4")
    print("houses", len(table), "unknown height", len(un))
    # Roads by width, and what they light.
    road = Image.new("L", (BW, BH)); dr = ImageDraw.Draw(road)
    wide_ = {"motorway": 22, "trunk": 20, "primary": 16, "secondary": 13, "tertiary": 10}
    todo = []
    for name in ("res.json", "map.json"):
        for e in load(name):
            t = e.get("tags", {}); kind_ = t.get("highway", "").replace("_link", "")
            if not kind_ or "geometry" not in e or t.get("tunnel") == "yes": continue
            todo.append((wide_.get(kind_, 7), t.get("bridge") == "yes", e))
    for width, bridge, e in sorted(todo, key=lambda it: it[0]):
        p = (line(e) - (BX0, BY0)) / BC
        dr.line([tuple(q) for q in p], fill=int(60 + width * 8), width=max(2, round(width / BC)))
    np.asarray(road, "u1").tofile(OUT + "roads.u1")
    # The long bridge to Niteroi and the runways out over the water.
    extra = Image.new("L", (BW, BH)); dr = ImageDraw.Draw(extra)
    for e in load("map.json"):
        t = e.get("tags", {})
        if t.get("aeroway") in ("runway", "taxiway") or t.get("man_made") in ("pier", "breakwater"):
            dr.line([tuple(q) for q in (line(e) - (BX0, BY0)) / BC], fill=255, width={"runway": 21, "taxiway": 11}.get(t.get("aeroway"), 3))
    np.asarray(extra, "u1").tofile(OUT + "extra.u1")

if __name__ == "__main__":
    main()
