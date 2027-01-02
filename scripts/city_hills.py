"""A hill overlook for the sideshow, at its true shape: `scripts/city-scene hills SLUG`.

The spec's "hills" block names the spot, the towers and bridges to stand up, and what the cameras look at.
From open elevation tiles and OpenStreetMap this writes
  <slug>.hills.json   the ground (a polar net round the pit), near roads, buildings and the structures;
  <slug>.fog.png      where the fog goes (red) and how high it reaches (green);
  <slug>.lights.png   the whole region from above: red is lit streets, green is water, blue is parkland.
Metres, x east and z south of the pit; heights above the pit.
"""
import io
import json
import math
import urllib.parse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

TILES = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
FLAT, FULL = 22.0, 55.0      # The pit is level to here, and the real ground begins there.
SEGMENTS = 480
PICTURE = 3072
SUN = (-0.9266, 0.3746, 0.0324)  # Late afternoon in spring: west, 22 degrees up. The same in lot.gd.
ROOFS = 1024                 # Pixels across the picture of the roofs, for shadows in a street.
WOODS = 1900                 # Trees stand one by one this close.
FOG, FOG_TOP = 512, 600.0       # Pixels of the fog map, and metres above sea that a full green stands for.
NEAR = 1300                  # Every building and road this close.
STREET = 340                 # Metres round a pit in a street that street.gd builds itself.
TALL = 38                    # Farther off, only what makes the skyline.


def local(lat, lon, origin):
    """Metres east and south of the origin."""
    return ((lon - origin[1]) * 111320 * math.cos(math.radians(origin[0])), (origin[0] - lat) * 110950)


def degrees(x, z, origin):
    return (origin[0] - z / 110950, origin[1] + x / (111320 * math.cos(math.radians(origin[0]))))


class Elevation:
    def __init__(self, fetch, work):
        self.fetch, self.work, self.tiles = fetch, Path(work), {}

    def tile(self, z, x, y):
        key = (z, x, y)
        if key not in self.tiles:
            file = self.work / f"dem-{z}-{x}-{y}.png"
            if not file.exists():
                file.write_bytes(self.fetch(TILES.format(z=z, x=x, y=y)))
            self.tiles[key] = Image.open(io.BytesIO(file.read_bytes())).convert("RGB").load()
        return self.tiles[key]

    def at(self, lat, lon, z):
        """Metres above the sea, bilinear between the pixels of the tiles at zoom `z`."""
        n = 256 * 2 ** z
        px = (lon + 180) / 360 * n - 0.5
        py = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n - 0.5
        ix, iy = int(px), int(py)
        fx, fy = px - ix, py - iy
        total = 0.0
        for dx, wx in ((0, 1 - fx), (1, fx)):
            for dy, wy in ((0, 1 - fy), (1, fy)):
                r, g, b = self.tile(z, (ix + dx) // 256, (iy + dy) // 256)[(ix + dx) % 256, (iy + dy) % 256]
                total += wx * wy * (r * 256 + g + b / 256 - 32768)
        return total


class Ground:
    """The real ground seen from the pit: level underneath it, itself farther out."""

    def __init__(self, elevation, origin, flat=FLAT, full=FULL):
        self.elevation, self.origin = elevation, origin
        self.flat, self.full = flat, full
        self.base = elevation.at(*origin, 15)

    def height(self, x, z):
        r = math.hypot(x, z)
        if r <= self.flat:
            return 0.0
        t = min(1.0, (r - self.flat) / (self.full - self.flat))
        sea = self.elevation.at(*degrees(x, z, self.origin), 15 if r < 1500 else 13)
        return (max(sea, 0.0) - self.base) * t * t * (3 - 2 * t)


def radii(far):
    """Rings of the net: close together near the pit, and each a little farther than the last."""
    out = [FLAT]
    while out[-1] < far:
        step = max(4.0, out[-1] * (0.022 if out[-1] < 2500 else 0.04))
        out.append(out[-1] + step)
    return out


def _ways(elements):
    for element in elements:
        if element["type"] == "way" and "geometry" in element:
            yield element.get("tags", {}), element["geometry"]
        for member in element.get("members", []):
            if member.get("role") == "outer" and "geometry" in member:
                yield element.get("tags", {}), member["geometry"]


def bbox(origin, metres):
    south, west = degrees(-metres, metres, origin)
    north, east = degrees(metres, -metres, origin)
    return f"{south:.5f},{west:.5f},{north:.5f},{east:.5f}"


def queries(spec):
    hills = spec["hills"]
    origin, far = hills["at"], hills["far"]
    lat, lon = origin
    wide, city, near = bbox(origin, far), bbox(origin, hills.get("streets", 7000)), f"around:{NEAR},{lat},{lon}"
    return {
        "streets": f'[out:json][timeout:180];way["highway"~"^(motorway|trunk|primary|secondary|tertiary|residential|unclassified)$"]({city});out tags geom;',
        "arteries": f'[out:json][timeout:180];way["highway"~"^(motorway|trunk|primary|secondary|tertiary)$"]({wide});out tags geom;',
        "parks": f'[out:json][timeout:180];(way["leisure"="park"]({city});rel["leisure"="park"]({city});way["natural"~"^(wood|scrub|grassland)$"]({city}););out tags geom;',
        "near": f'[out:json][timeout:180];(way["building"]({near});way["highway"]({near}););out tags geom;',
        "tall": f'[out:json][timeout:180];way["building"]["height"]({city})(if: number(t["height"]) > {TALL});out tags geom;',
    }


def picture(data, origin, far, ground):
    """The region from above, north up."""
    def pixel(x, z):
        return ((x + far) / (2 * far) * PICTURE, (z + far) / (2 * far) * PICTURE)

    lights, water, parks = (Image.new("L", (PICTURE, PICTURE), 0) for _ in range(3))
    draw = ImageDraw.Draw(lights)
    for name in ("streets", "arteries"):
        for tags, line in _ways(data[name]):
            big = tags.get("highway") in ("motorway", "trunk", "primary")
            draw.line([pixel(*local(p["lat"], p["lon"], origin)) for p in line],
                      fill=255 if big else 150, width=2 if big else 1)
    draw = ImageDraw.Draw(parks)
    for _, line in _ways(data["parks"]):
        if len(line) > 2:
            draw.polygon([pixel(*local(p["lat"], p["lon"], origin)) for p in line], fill=255)
    # The sea is where the elevation model says nothing stands above it.
    half = PICTURE // 2
    wet = Image.new("L", (half, half), 0)
    cells = wet.load()
    for j in range(half):
        z = (j + 0.5) / half * 2 * far - far
        for i in range(half):
            x = (i + 0.5) / half * 2 * far - far
            if ground.elevation.at(*degrees(x, z, origin), 13) <= 0.4:
                cells[i, j] = 255
    water = wet.resize((PICTURE, PICTURE), Image.BILINEAR)
    return Image.merge("RGB", (lights.filter(ImageFilter.GaussianBlur(0.45)), water, parks))


def fog_map(spec, origin, far):
    """Where the fog goes. Each path is a list of [lat, lon, half width, top above sea, how thick], from the
    ocean inland. Red is how much fog, green how high it reaches. North up, like the picture of the region."""
    step = 2 * far / FOG
    line = (np.arange(FOG) + 0.5) * step - far
    x, z = np.meshgrid(line, line)
    cover, top, weight = np.zeros_like(x), np.zeros_like(x), np.zeros_like(x)
    for path in spec["hills"].get("fog", []):
        points = [(*local(p[0], p[1], origin), *p[2:]) for p in path]
        for a, b in zip(points, points[1:]):
            way = (b[0] - a[0], b[1] - a[1])
            u = np.clip(((x - a[0]) * way[0] + (z - a[1]) * way[1]) / max(way[0] ** 2 + way[1] ** 2, 1.0), 0, 1)
            off = np.hypot(x - a[0] - u * way[0], z - a[1] - u * way[1])
            width, high, much = (a[k] + (b[k] - a[k]) * u for k in (2, 3, 4))
            # Full along the middle, gone at one and a half half-widths.
            here = much * np.clip((1.5 - off / width) / 0.9, 0, 1)
            cover = np.maximum(cover, here)
            top += high * here ** 4
            weight += here ** 4
    top = np.where(weight > 1e-6, top / np.maximum(weight, 1e-6), 150.0)
    rgb = np.stack([cover * 255, np.clip(top / FOG_TOP, 0, 1) * 255, np.zeros_like(x)], axis=2)
    return Image.fromarray(rgb.astype(np.uint8), "RGB")


def levelled(hills):
    """How far the ground is level round the pit, and where the real ground begins. On a street the level
    part is everything that street.gd builds."""
    return (STREET, STREET * 1.4) if hills.get("street") else (FLAT, FULL)


def near_things(data, origin, ground, street=False):
    """Buildings as [foot, top, [x, z, ...]], nearest first, and roads near by as [width, [x, y, z, ...]].
    With `street` the ground close by is drawn by street.gd, and what is here starts where that ends. Plans
    are then kept as they are: a box round a slanted block would stand in the street and hide the view."""
    clear = STREET if street else FULL
    road_from = STREET if street else FLAT + 4
    buildings, roads, seen = [], [], set()
    widths = {"motorway": 14, "trunk": 13, "primary": 12, "secondary": 10, "tertiary": 9, "residential": 7,
              "unclassified": 7, "service": 4, "footway": 2, "path": 2, "steps": 2}
    for tags, line in list(_ways(data["near"])) + list(_ways(data["tall"])):
        points = [local(p["lat"], p["lon"], origin) for p in line]
        if "building" in tags:
            if len(points) < 4:
                continue
            plan = points[:-1]
            key = (round(plan[0][0]), round(plan[0][1]))
            if key in seen or min(math.hypot(*p) for p in plan) < clear:
                continue
            seen.add(key)
            try:
                tall = float(str(tags.get("height", "")).split()[0].rstrip("m"))
            except (ValueError, IndexError):
                try:
                    tall = 3.2 * float(tags.get("building:levels", ""))
                except ValueError:
                    tall = 7.5
            foot = min(ground.height(*p) for p in plan)
            if len(plan) > 8 and not street:        # A box says enough from here.
                xs, zs = [p[0] for p in plan], [p[1] for p in plan]
                plan = [(min(xs), min(zs)), (max(xs), min(zs)), (max(xs), max(zs)), (min(xs), max(zs))]
            buildings.append([round(foot, 1), round(foot + tall, 1), [round(v, 1) for p in plan for v in p]])
        elif "highway" in tags and tags["highway"] in widths:
            strip = []
            for a, b in zip(points, points[1:]):
                steps = max(1, int(math.dist(a, b) / 8))
                for k in range(steps):
                    x, z = a[0] + (b[0] - a[0]) * k / steps, a[1] + (b[1] - a[1]) * k / steps
                    if math.hypot(x, z) > road_from:
                        strip += [round(x, 1), round(ground.height(x, z) + 0.6, 1), round(z, 1)]
                    elif strip:
                        roads.append([widths[tags["highway"]], strip])
                        strip = []
            x, z = points[-1]
            if math.hypot(x, z) > road_from:
                strip += [round(x, 1), round(ground.height(x, z) + 0.6, 1), round(z, 1)]
            if len(strip) >= 6:
                roads.append([widths[tags["highway"]], strip])
    buildings.sort(key=lambda b: math.hypot(b[2][0], b[2][1]))
    return buildings, roads


def light(rings, heights):
    """How much of the sun and of the open sky each point of the net gets, 0 to 99: what stands in the shadow of
    a ridge is darker, and so is the bottom of a valley."""
    r = np.array(rings)
    h = np.array(heights).reshape(len(rings), SEGMENTS)
    a = 2 * np.pi * np.arange(SEGMENTS) / SEGMENTS
    x, z = r[:, None] * np.sin(a), -r[:, None] * np.cos(a)

    def at(px, pz):
        far = np.hypot(px, pz)
        i = np.clip(np.searchsorted(r, far) - 1, 0, len(r) - 2)
        u = np.clip((far - r[i]) / (r[i + 1] - r[i]), 0, 1)
        b = (np.arctan2(px, -pz) % (2 * np.pi)) / (2 * np.pi) * SEGMENTS
        k = b.astype(int) % SEGMENTS
        v = b - np.floor(b)
        k2 = (k + 1) % SEGMENTS
        return (h[i, k] * (1 - v) + h[i, k2] * v) * (1 - u) + (h[i + 1, k] * (1 - v) + h[i + 1, k2] * v) * u

    flat = np.hypot(SUN[0], SUN[2])
    sun = np.ones_like(h)
    for d in np.geomspace(8, 2500, 40):
        over = (at(x + SUN[0] / flat * d, z + SUN[2] / flat * d) - h) / d - SUN[1] / flat
        sun = np.minimum(sun, np.clip(0.5 - over / 0.05, 0, 1))
    shut = np.zeros_like(h)
    for way in np.arange(0, 2 * np.pi, np.pi / 4):
        high = np.zeros_like(h)
        for d in np.geomspace(10, 400, 8):
            high = np.maximum(high, (at(x + np.sin(way) * d, z - np.cos(way) * d) - h) / d)
        shut += np.sin(np.arctan(high)) / 8
    return [int(v) for v in np.round(sun * 99).ravel()], [int(v) for v in np.round((1 - shut) * 99).ravel()]


def woods(data, origin, ground, buildings, street=False, groves=()):
    """Trees as a flat list of [x, foot, z, height]: thick where the map has a wood, and some in gardens."""
    dice = np.random.default_rng(94131)
    out = []
    if street:
        return out
    for tags, line in _ways(data["parks"]):
        if tags.get("natural") != "wood" or len(line) < 4:
            continue
        plan = np.array([local(p["lat"], p["lon"], origin) for p in line])
        low, high = plan.min(axis=0), plan.max(axis=0)
        low, high = np.maximum(low, -WOODS), np.minimum(high, WOODS)
        if (low >= high).any():
            continue
        count = int(min(np.prod(high - low) / 62, 26000))
        spots = dice.uniform(low, high, (count, 2))
        a, b = plan, np.roll(plan, 1, axis=0)
        inside = np.zeros(count, bool)
        for (ax, az), (bx, bz) in zip(a, b):
            if az != bz:
                inside ^= ((az > spots[:, 1]) != (bz > spots[:, 1])) & (spots[:, 0] < ax + (spots[:, 1] - az) / (bz - az) * (bx - ax))
        for x, z in spots[inside]:
            r = math.hypot(x, z)
            # Thinner with distance: farther off one tree stands for several.
            if 60 < r < WOODS and dice.random() < min(1.0, (700 / r) ** 1.3):
                out.append((x, z, dice.uniform(15, 31)))
    for lat, lon, wide in groves:          # And where it has none though everybody can see it.
        x0, z0 = local(lat, lon, origin)
        for _ in range(int(wide * wide * math.pi / 70)):
            a, r = dice.uniform(0, 2 * math.pi), wide * math.sqrt(dice.random())
            out.append((x0 + r * math.cos(a), z0 + r * math.sin(a), dice.uniform(14, 29)))
    for foot, top, plan in buildings:      # A tree in every other garden.
        r = math.hypot(plan[0], plan[1])
        if 60 < r < 1000 and dice.random() < 0.55:
            out.append((plan[0] + dice.uniform(-6, 6), plan[1] + dice.uniform(-6, 6), dice.uniform(5, 11)))
    return [v for x, z, tall in out for v in (round(x, 1), round(ground.height(x, z) - 0.5, 1), round(z, 1), round(tall, 1))]


def roofs(street, far):
    """How high the roofs are round a pit in a street, from above, so that they can throw shadows: one grey
    level to a metre."""
    out = Image.new("L", (ROOFS, ROOFS), 0)
    draw = ImageDraw.Draw(out)
    rows = [(row[1], row[6]) for row in street["buildings"]] + [(top - max(foot, 0), plan) for foot, top, plan in far]
    for high, plan in sorted(rows, key=lambda it: it[0]):
        draw.polygon([(v / (2 * STREET + 80) + 0.5) * ROOFS for v in plan], fill=int(min(high, 255)))
    return out


def structures(spec, ground):
    hills = spec["hills"]
    origin, sea = hills["at"], -ground.base

    def spot(place):
        return [round(v, 1) for v in local(place[0], place[1], origin)]

    out = {"towers": [], "bridges": [], "views": []}
    for tower in hills.get("towers", []):
        x, z = spot(tower["at"])
        out["towers"].append({"at": [x, round(ground.height(x, z), 1), z], "height": tower["height"], "turn": tower.get("turn", 0)})
    for bridge in hills.get("bridges", []):
        ends = [spot(p) for p in bridge["ends"]]
        towers = [[round(ends[0][k] + (ends[1][k] - ends[0][k]) * f, 1) for k in (0, 1)] for f in bridge["towers"]]
        out["bridges"].append({"ends": ends, "towers": towers, "sea": round(sea, 1), "height": bridge["height"],
                               "deck": bridge["deck"], "color": bridge["color"], "name": bridge["name"]})
    for view in hills["views"]:
        x, z = spot(view["at"])
        shot = {k: v for k, v in view.items() if k not in ("at", "up")}
        out["views"].append({**shot, "at": [x, round(view["up"] + sea, 1), z]})
    return out


def make(spec, cities, slug, fetch, overpass, work):
    """Fetches and writes both files. `overpass(query)` gives a list of elements."""
    hills = spec["hills"]
    origin, far = hills["at"], hills["far"]
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    data = {}
    for name, text in queries(spec).items():
        file = work / f"{slug}-{name}.json"
        if not file.exists() or json.loads(file.read_text())["query"] != text:
            print(f"{slug}: map: {name}", flush=True)
            file.write_text(json.dumps({"query": text, "elements": overpass(text)}))
        data[name] = json.loads(file.read_text())["elements"]
    print(f"{slug}: ground", flush=True)
    ground = Ground(Elevation(fetch, work), origin, *levelled(hills))
    rings = radii(far)
    heights = []
    for r in rings:
        for k in range(SEGMENTS):
            a = 2 * math.pi * k / SEGMENTS
            heights.append(round(ground.height(r * math.sin(a), -r * math.cos(a)), 1))
    buildings, roads = near_things(data, origin, ground, bool(hills.get("street")))
    sun, sky = light(rings, heights)
    out = {"far": far, "base": round(ground.base, 1), "segments": SEGMENTS, "rings": [round(r, 1) for r in rings],
           "heights": heights, "buildings": buildings, "roads": roads,
           "sun": sun, "sky": sky, "trees": woods(data, origin, ground, buildings, bool(hills.get("street")), hills.get("groves", ())),
           **structures(spec, ground)}
    (cities / f"{slug}.hills.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")
    picture(data, origin, far, ground).save(cities / f"{slug}.lights.png", optimize=True)
    if hills.get("street"):
        roofs(json.loads((cities / f"{slug}.street.json").read_text()), buildings).save(cities / f"{slug}.roofs.png", optimize=True)
    fog_map(spec, origin, far).save(cities / f"{slug}.fog.png", optimize=True)
    print(f"{slug}: {len(buildings)} buildings, {len(roads)} roads, {len(out['trees']) // 4} trees, pit {ground.base:.0f} m above the sea")


def overpass_query(text):
    return urllib.parse.urlencode({"data": text}).encode()
