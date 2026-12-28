"""The summit in half metres, the lamps along the roads and the boats at their moorings."""
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import map_coordinates, gaussian_filter
from geo import *
from world import OUT, HALF, CELL, ridge
N, SPAN = 2048, 460.0

def main():
    n = int(2 * HALF / CELL)
    ground = np.fromfile(OUT + "ground.f4", "f4").reshape(n, n)
    ax = -SPAN + 2 * SPAN * (np.arange(N) + .5) / N
    x, y = np.meshgrid(ax, ax)
    base = map_coordinates(ground, [(y + HALF) / CELL - .5, (x + HALF) / CELL - .5], order=3)
    # Where the coarse grid blurred the ridge, take it as it was drawn.
    r = np.hypot(x, y)
    hill = ridge(x, y)
    w = np.clip((330 - r) / 120, 0, 1); w = w * w * (3 - 2 * w)
    low = np.logaddexp(np.minimum(base, 640) / 9, hill / 9) * 9
    base = base * (1 - w) + low * w
    paths = Image.new("L", (N, N)); dp = ImageDraw.Draw(paths)
    deck = Image.new("L", (N, N)); dd = ImageDraw.Draw(deck)
    cell = 2 * SPAN / N
    def px(p): return [tuple(q) for q in (p + SPAN) / cell]
    for e in load("top.json"):
        t = e.get("tags", {})
        if e["type"] != "way": continue
        if e["id"] == 141708228: dd.polygon(px(line(e)), fill=255)
        elif t.get("highway") in ("unclassified",): dp.line(px(line(e)), fill=255, width=int(6.5 / cell))
        elif t.get("highway") in ("footway", "steps"): dp.line(px(line(e)), fill=140, width=int(3 / cell))
    paths, deck = np.asarray(paths) / 255, np.asarray(deck) / 255
    flat = gaussian_filter((paths > .9).astype("f4"), 6)
    base = base * (1 - np.clip(flat * 1.6, 0, 1)) + gaussian_filter(base, 9) * np.clip(flat * 1.6, 0, 1)
    top = np.where(x < 17, 698.6, np.where(x < 27, 698.6 - (x - 17) * .68, 691.8))
    apron = gaussian_filter((deck > .5).astype("f4"), 3)
    base = np.where(deck > .5, np.minimum(top - .4, 1e9), base)
    base = np.where((deck < .5) & (apron > .02), np.minimum(base, top - 1.5), base)
    base.astype("f4").tofile(OUT + "near_ground.f4")
    np.stack([gaussian_filter(paths, 1), gaussian_filter((deck > .5).astype("f4"), 3.5)], -1).astype("f4").tofile(OUT + "near_masks.f4")
    print("summit", base[N // 2, N // 2], "north 60", base[N // 2 + int(60 / cell), N // 2], "south 60", base[N // 2 - int(60 / cell), N // 2], "south 150", base[N // 2 - int(150 / cell), N // 2])
    lamps = []
    rng = np.random.default_rng(2)
    space = {"motorway": (36, 2.6, 2), "trunk": (36, 2.4, 2), "primary": (34, 2.0, 2), "secondary": (34, 1.6, 1), "tertiary": (34, 1.3, 1)}
    for name in ("map.json", "res.json"):
        for e in load(name):
            t = e.get("tags", {}); k = t.get("highway", "").replace("_link", "")
            if not k or "geometry" not in e or t.get("tunnel") == "yes": continue
            gap, power, sides = space.get(k, (34, 1.0, 1))
            if k == "service": gap, power = 48, .7
            p = line(e); d = np.hypot(*np.diff(p, axis=0).T); s = np.r_[0, np.cumsum(d)]
            if s[-1] < 5: continue
            at = np.arange(rng.uniform(2, gap), s[-1], gap)
            q = np.stack([np.interp(at, s, p[:, 0]), np.interp(at, s, p[:, 1])], 1)
            i = np.clip(np.searchsorted(s, at) - 1, 0, len(d) - 1)
            side = np.stack([-np.diff(p, axis=0)[i, 1], np.diff(p, axis=0)[i, 0]], 1) / np.maximum(d[i], .1)[:, None]
            off = {2: 7.0, 1: 4.5}[sides]
            for sgn in ((1, -1) if sides == 2 else (1,)):
                for a in q + side * off * sgn: lamps.append((a[0], a[1], power, rng.random()))
    lamps = np.array(lamps, "f4"); lamps.tofile(OUT + "lamps.f4"); print("lamps", len(lamps))
    # Boats: the yacht club in Botafogo cove, Urca's moorings, a few under way in the bay and off the beaches.
    boats = []
    def fleet(lat, lon, spread, count):
        cx, cy = xy(lat, lon)
        for a in rng.normal(0, 1, (count, 2)): boats.append((cx + a[0] * spread, cy + a[1] * spread, rng.uniform(2.2, 5.0), rng.random()))
    fleet(-22.9455, -43.1715, 170, 210); fleet(-22.9420, -43.1665, 130, 70); fleet(-22.9300, -43.1690, 160, 60)
    for k in range(120):
        boats.append((rng.uniform(4200, 14000), rng.uniform(-4500, 7500), rng.uniform(3, 11), rng.random()))
    for lat, lon in ((-22.86, -43.155), (-22.875, -43.16), (-22.885, -43.145), (-22.865, -43.14), (-22.90, -43.14), (-22.855, -43.17), (-22.99, -43.12), (-23.02, -43.10)):
        cx, cy = xy(lat, lon); boats.append((float(cx), float(cy), 34.0, .5))
    np.array(boats, "f4").tofile(OUT + "boats.f4"); print("boats", len(boats))
main()
