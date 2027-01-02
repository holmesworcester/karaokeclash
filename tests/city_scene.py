"""The city generator's map reading and its checks, without the network."""
import importlib.machinery
import importlib.util
import json
import math
from pathlib import Path
import re
import tempfile
import unittest
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "scripts/city-scene"
loader = importlib.machinery.SourceFileLoader("city_scene", str(SCRIPT))
city = importlib.util.module_from_spec(importlib.util.spec_from_loader("city_scene", loader))
loader.exec_module(city)
hills = city.city_hills


def node(lat, lon):
    return {"lat": lat, "lon": lon}


def square(lat, lon, size=0.0002):
    return [node(lat, lon), node(lat, lon + size), node(lat + size, lon + size), node(lat + size, lon), node(lat, lon)]


class MapTest(unittest.TestCase):
    def test_the_first_landmark_is_straight_ahead(self):
        # 100 m east of the square, and the square faces east.
        x, z = city.project(0.0, 100 / 111_320, (0.0, 0.0), 90)
        self.assertAlmostEqual(x, 0, delta=0.2)
        self.assertAlmostEqual(z, -100, delta=0.2)
        x, z = city.project(-100 / 111_320, 0.0, (0.0, 0.0), 90)   # South is then on the right.
        self.assertAlmostEqual(x, 100, delta=0.2)

    def test_buildings_heights_colours_water_and_omissions(self):
        spec = {"at": [0.0, 0.0], "face": 0, "omit": [[0.003, 0.003, 40]]}
        out = city.read_map([
            {"type": "way", "id": 1, "tags": {"building": "yes", "building:levels": "4", "building:colour": "#aa8866"}, "geometry": square(0.001, 0.001)},
            {"type": "way", "id": 2, "tags": {"building:part": "yes", "height": "60 m", "min_height": "20"}, "geometry": square(0.002, 0.001)},
            {"type": "way", "id": 3, "tags": {"building": "yes"}, "geometry": square(0.0029, 0.0029)},
            {"type": "relation", "id": 4, "tags": {"natural": "water"}, "members": [
                {"role": "outer", "geometry": square(-0.001, 0)[:3]}, {"role": "outer", "geometry": square(-0.001, 0)[2:]}]},
        ], spec)
        self.assertEqual(sorted((row[0], row[1], row[2]) for row in out["buildings"]), [(0, 14.2, "#aa8866"), (20.0, 60.0, "")])
        self.assertEqual(len(out["water"]), 1)
        self.assertEqual(len(out["water"][0]), 8)


class StreetTest(unittest.TestCase):
    def test_parts_replace_their_outline_and_roofs_colours_and_roads_are_kept(self):
        spec = {"at": [0.0, 0.0], "face": 0, "street": {}}
        out = city.read_street([
            {"type": "way", "id": 1, "tags": {"building": "yes", "height": "30"}, "geometry": square(0.001, 0.001)},
            {"type": "way", "id": 2, "tags": {"building:part": "yes", "height": "96", "roof:shape": "pyramidal", "roof:height": "20",
                                              "building:colour": "sandstone", "roof:colour": "#334455"}, "geometry": square(0.00105, 0.00105, 0.00005)},
            {"type": "way", "id": 3, "tags": {"building": "yes"}, "geometry": square(-0.002, 0.001)},
            {"type": "way", "id": 4, "tags": {"highway": "primary"}, "geometry": [node(0.0005, -0.001), node(0.0005, 0.001)]},
            {"type": "way", "id": 5, "tags": {"highway": "primary", "tunnel": "yes"}, "geometry": [node(0.0007, -0.001), node(0.0007, 0.001)]},
            {"type": "node", "id": 6, "tags": {"highway": "crossing"}, "lat": 0.0005, "lon": 0.0},
        ], spec)
        self.assertEqual(len(out["buildings"]), 2)   # The tower's part and the other house, not the outline over the tower.
        self.assertIn([0, 96.0, "#c8a878", "#334455", "pyramidal", 20.0], [row[:6] for row in out["buildings"]])
        self.assertEqual([road[0] for road in out["roads"]], [12])
        self.assertEqual(len(out["crossings"]), 2)


class HillsTest(unittest.TestCase):
    def test_level_under_the_pit_and_itself_beyond_with_nothing_built_on_the_lookout(self):
        class Slope:          # 300 m up in the middle, falling one metre in ten to the east.
            def at(self, lat, lon, z):
                return 300 - hills.local(lat, lon, (0.0, 0.0))[0] / 10

        ground = hills.Ground(Slope(), (0.0, 0.0))
        self.assertEqual(ground.base, 300)
        self.assertEqual(ground.height(hills.FLAT - 1, 0), 0)
        self.assertAlmostEqual(ground.height(1000, 0), -100, delta=0.5)
        self.assertLess(ground.height(2000, 0), ground.height(1000, 0))
        rings = hills.radii(5000)
        self.assertTrue(rings[0] == hills.FLAT and rings[-1] >= 5000 and rings == sorted(rings))
        far, on_top = square(0, 0.002), square(0, 0.0001)
        buildings, roads = hills.near_things({"near": [
            {"type": "way", "tags": {"building": "yes", "height": "12"}, "geometry": far},
            {"type": "way", "tags": {"building": "yes"}, "geometry": on_top},
            {"type": "way", "tags": {"highway": "residential"}, "geometry": [node(0, -0.002), node(0, 0.002)]}],
            "tall": [{"type": "way", "tags": {"building": "yes", "height": "12"}, "geometry": far}]}, (0.0, 0.0), ground)
        self.assertEqual(len(buildings), 1)      # Not the one on the pit, and the other only once.
        foot, top, _ = buildings[0]
        self.assertAlmostEqual(top - foot, 12, delta=0.1)
        self.assertEqual(len(roads), 2)          # Cut where it would cross the lookout.


    def test_fog_lies_along_its_paths_and_nowhere_else(self):
        spec = {"hills": {"fog": [[[0.0, -0.02, 300, 200, 1.0], [0.0, 0.0, 300, 100, 1.0]]]}}
        out = hills.fog_map(spec, (0.0, 0.0), 4000)
        at = lambda lat, lon: out.getpixel(tuple(int((v / 8000 + 0.5) * hills.FOG) for v in hills.local(lat, lon, (0.0, 0.0))))
        west, east, north = at(0.0, -0.018), at(0.0, -0.001), at(0.015, -0.01)
        self.assertGreater(west[0], 240)
        self.assertEqual(north[0], 0)
        self.assertGreater(west[1], east[1])     # It comes down as it goes inland.


    def test_a_ridge_to_the_west_throws_its_shadow_and_open_ground_has_none(self):
        rings = hills.radii(3000)
        high = []
        for r in rings:
            for k in range(hills.SEGMENTS):
                x = r * math.sin(2 * math.pi * k / hills.SEGMENTS)
                high.append(150.0 if -420 < x < -380 else 0.0)
        sun, sky = hills.light(rings, high)
        at = lambda x: min(range(len(rings)), key=lambda i: abs(rings[i] - abs(x))) * hills.SEGMENTS + hills.SEGMENTS // 4 * (1 if x > 0 else 3)
        self.assertLess(sun[at(-250)], 10)       # 150 m of wall 130 m to the west, with the sun 22 degrees up.
        self.assertGreater(sun[at(400)], 90)
        self.assertLess(sky[at(-370)], sky[at(400)])

    def test_trees_fill_a_wood_and_a_grove_and_keep_out_of_the_pit(self):
        class Level:
            height = staticmethod(lambda x, z: 0.0)
        wood = {"type": "way", "tags": {"natural": "wood"}, "geometry": [node(-0.004, 0.001), node(0.004, 0.001), node(0.004, 0.004), node(-0.004, 0.004), node(-0.004, 0.001)]}
        rows = hills.woods({"parks": [wood]}, (0.0, 0.0), Level(), [], groves=[[0.0, -0.01, 50]])
        trees = [rows[k:k + 4] for k in range(0, len(rows), 4)]
        self.assertGreater(len([t for t in trees if t[0] > 0]), 500)
        self.assertGreater(len([t for t in trees if t[0] < -1000]), 50)
        self.assertTrue(all(math.hypot(t[0], t[2]) > 60 for t in trees))
        self.assertEqual(hills.woods({"parks": [wood]}, (0.0, 0.0), Level(), [], street=True), [])

    def test_a_pit_in_a_street_leaves_the_near_houses_to_the_street_and_keeps_their_shapes(self):
        class Level:
            height = staticmethod(lambda x, z: 0.0)
        near, far = square(0, 0.002), square(0, 0.005)
        row = lambda plan: {"type": "way", "tags": {"building": "yes", "height": "12"}, "geometry": plan}
        buildings, _ = hills.near_things({"near": [row(near), row(far)], "tall": []}, (0.0, 0.0), Level(), street=True)
        self.assertEqual(len(buildings), 1)
        self.assertGreater(buildings[0][2][0], hills.STREET)
        picture = hills.roofs({"buildings": [[0, 60, "", "", "", 0, [-20, -20, 20, -20, 20, 20, -20, 20]]]}, [])
        self.assertEqual((picture.getpixel((512, 512)), picture.getpixel((20, 20))), (60, 0))


class CheckTest(unittest.TestCase):
    def test_a_city_needs_no_landmark(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(city, "CITIES", Path(folder)):
            (Path(folder) / "bare.json").write_text(json.dumps({"name": "Bare", "square": "S", "at": [0, 0], "face": 0, "landmarks": []}))
            self.assertEqual(city.check("bare"), [])

    def test_every_committed_city_is_sound(self):
        names = [p.stem for p in city.CITIES.glob("*.json") if "." not in p.stem]
        self.assertGreaterEqual(len(names), 15)
        for name in names:
            with self.subTest(name):
                self.assertEqual(city.check(name), [])
                kind = "street" if "spot_of" in json.loads((city.CITIES / f"{name}.json").read_text()) else "map"
                self.assertTrue(json.loads((city.CITIES / f"{name}.{kind}.json").read_text())["buildings"])

    def test_every_car_can_be_built_and_is_described(self):
        built = set(re.findall(r"^\t(\w+) = \{half", (city.CITIES.parent / "garage.gd").read_text(), re.M))
        self.assertEqual(built, set(city.CARS))
        kit = (city.CITIES / "KIT.md").read_text()
        for kind in built:
            self.assertIn(f"`{kind}`", kit)
        homes = [home for lands in city.CARS.values() for home in lands]
        self.assertEqual(len(homes), len(set(homes)), "a country has two cars")

    def test_a_city_gets_its_countrys_car_and_a_bad_order_is_refused(self):
        self.assertEqual(city.local_car("ru"), {"kind": "lada"})
        self.assertIsNone(city.local_car("is"))
        self.assertEqual(city.check_car({"kind": "ds", "plate": "510 MIA 75", "paint": "#102030"}), [])
        for bad in ({"kind": "spaceship"}, {}, "ds", {"kind": "ds", "paint": "red"}, {"kind": "ds", "plate": "A MUCH TOO LONG PLATE"}):
            self.assertTrue(city.check_car(bad), bad)

    def test_names_make_file_names(self):
        self.assertEqual(city.slug("São Paulo"), "sao-paulo")


if __name__ == "__main__":
    unittest.main()
