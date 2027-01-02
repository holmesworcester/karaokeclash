"""The films behind some themes: how they are cut, that a cut has exactly the frames it promises, and that a
computer without the film never offers the theme or shows a black screen for it."""
from fractions import Fraction
import json
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import stage_effects
import stage_films
import stage_footage
import stage_show

ABOUT = {"rate": 30, "join": .5, "sources": {"a": {}, "b": {}}, "scenes": [["a", 1, 5], ["b", 0, 3, "Second"], ["a", 6, 8.5]]}


class Stopped(Exception):
    """The point where a test has seen enough of a cut."""


class Cutting(unittest.TestCase):
    def test_the_pieces_add_up_to_the_film_and_skip_nothing(self):
        rate, join, scenes, frames = stage_films.plan(ABOUT)
        self.assertEqual((rate, join, frames), (30, 15, 120 + 90 + 75 - 30))
        self.assertEqual([scene["at"] for scene in scenes], [0, 105, 180])
        work = stage_films.pieces(ABOUT)
        self.assertEqual(sum(piece[0][2] for piece in work), frames)
        at = 0
        for piece in work:   # Each piece starts where the one before it ended, in the scene that is on then.
            for source, start, count in piece:
                self.assertTrue(any(s["source"] == source and start == s["start"] + Fraction(at - s["at"]) / rate and at + count <= s["at"] + s["frames"] for s in scenes))
            at += piece[0][2]
        with self.assertRaisesRegex(ValueError, "longer than its two joins"):
            stage_films.plan(dict(ABOUT, scenes=[["a", 1, 1.9], ["b", 0, 3]]))

    def test_every_theme_with_a_film_says_where_it_is_from_and_what_to_show(self):
        names = stage_footage.themes()
        self.assertTrue(names)
        for name in names:
            with self.subTest(name):
                about = json.loads((stage_films.THEMES / name / "film.json").read_text(encoding="utf-8"))
                card = stage_films.card(about)
                self.assertGreater(card["frames"] / Fraction(*card["rate"]), 150)
                self.assertTrue(any(scene["opens"] for scene in card["scenes"]))
                self.assertTrue(all(source["url"].startswith("https://") and source["what"] for source in about["sources"].values()))
                if card["then"]:
                    self.assertIn(card["then"], [scene["name"] for scene in card["scenes"]])
                notes = stage_films.THEMES / name / "watch.json"
                if notes.is_file():   # What the camera knows about the four players covers the film it was made for.
                    windows = json.loads(notes.read_text(encoding="utf-8"))["windows"]
                    self.assertEqual(len(windows), 4)
                    for row in windows:
                        self.assertRegex(row, r"^[0-9]+$")
                        self.assertAlmostEqual(len(row) / 2, float(card["frames"] / Fraction(*card["rate"])), delta=1.5)

    def test_a_source_is_fetched_once_and_as_sharp_as_its_film_asks(self):
        """A stand-in yt-dlp on the path writes down what it was asked for and leaves a file where it was told to."""
        with tempfile.TemporaryDirectory() as work:
            work = Path(work)
            tool = work / "bin/yt-dlp"
            tool.parent.mkdir()
            tool.write_text(f"""#!/bin/sh
printf '%s\\n' "$*" >> {work}/asked
for last; do true; done
while [ "$1" != "-o" ]; do shift; done
echo picture > "$(dirname "$2")/${{last##*=}}.mp4"
""", encoding="utf-8")
            tool.chmod(0o755)
            (work / "themes/x").mkdir(parents=True)
            sources = {"a": {"url": "https://a/watch?v=plain", "what": "a"}, "b": {"url": "https://a/watch?v=sharp", "what": "b", "lines": 2160}}
            (work / "themes/x/film.json").write_text(json.dumps(dict(ABOUT, sources=sources)), encoding="utf-8")
            cut = []
            with patch.object(stage_films, "THEMES", work / "themes"), patch.dict(os.environ, PATH=f"{tool.parent}:{os.environ['PATH']}"), \
                    patch.object(stage_films, "encode", lambda about, files, piece, target: cut.append(files)), patch.object(stage_films.subprocess, "run", self.only_fetch(subprocess.run)):
                for _ in range(2):   # The second cut finds both videos in the folder.
                    with self.assertRaises(Stopped):
                        stage_films.build("x", work / "sources", work)
            asked = (work / "asked").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(asked), 2)
            self.assertIn("height<=1080]", asked[0])
            self.assertIn("height<=2160]", asked[1])
            self.assertEqual({path.name for path in cut[-1].values()}, {"plain.mp4", "sharp.mp4"})

    @staticmethod
    def only_fetch(run):
        def ran(command, **more):
            if command[0] != "yt-dlp":
                raise Stopped
            return run(command, **more)
        return ran

    def test_a_cut_film_has_the_right_pictures_in_the_right_places(self):
        """Two real sources, one of them a split screen with letters that have to go."""
        with tempfile.TemporaryDirectory() as work:
            work = Path(work)
            (work / "sources").mkdir()
            for name, graph in (("a", "color=c=red:s=640x360:r=30:d=9"),
                                ("b", "color=c=blue:s=640x480:r=30:d=4,drawbox=x=0:y=0:w=640:h=40:c=white:t=fill,drawbox=x=0:y=240:w=640:h=40:c=white:t=fill")):
                subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", graph, "-pix_fmt", "yuv420p", str(work / "sources" / f"{name}.mp4")], check=True)
            about = dict(ABOUT, sources={"a": {"url": "https://a", "what": "a"}, "b": {"url": "https://b", "what": "b", "window": [320, 180],
                                                                                          "windows": [[0, 50], [320, 50], [0, 290], [320, 290]]}})
            (work / "themes/x").mkdir(parents=True)
            (work / "themes/x/film.json").write_text(json.dumps(about), encoding="utf-8")
            here = lambda url, sources, _lines: sources / f"{url[-1]}.mp4"  # noqa: E731
            with patch.object(stage_films, "THEMES", work / "themes"), patch.object(stage_films, "fetch", here):
                self.assertFalse(stage_films.ready("x", work))
                stage_films.build("x", work / "sources", work)
                self.assertTrue(stage_films.ready("x", work))
                self.assertTrue(stage_films.ready("another", work))
            card = json.loads((work / "x.json").read_text(encoding="utf-8"))
            self.assertEqual(stage_films.count(work / "x.mp4"), card["frames"])
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(work / "x.mp4"), "-vf", "scale=96:540:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                 capture_output=True, check=True).stdout
            shown = np.frombuffer(raw, "u1").reshape(-1, 540, 96, 3).astype(int)
            self.assertEqual(len(shown), card["frames"])
            red, blue = shown[..., 0].mean(axis=(1, 2)), shown[..., 2].mean(axis=(1, 2))
            for at, first, second in ((50, red, blue), (104, red, blue), (121, blue, red), (179, blue, red), (196, red, blue), (254, red, blue)):
                self.assertGreater(first[at], 200, at)
                self.assertLess(second[at], 40, at)
            self.assertLess(shown[150, 4:264, 5:42, 1].max(), 60, "The letters at the top of each window are still there")
            self.assertLess(shown[150, 269:271, 5:42].max(), 60, "There is no bar between the windows")


    def test_the_camera_knows_who_is_busy_and_who_is_out(self):
        """Four windows: one that moves, one that stands still, one that is black, and one that goes black halfway."""
        with tempfile.TemporaryDirectory() as work:
            work = Path(work)
            still = "testsrc2=s=240x134:r=30:d=1,loop=-1:1,trim=duration=16"
            graph = (f"testsrc2=s=240x134:r=30:d=16,split[a][m];{still},split[b][s];color=c=black:s=240x134:r=30:d=16[c];"
                     "[m]drawbox=c=black:t=fill:enable='gte(t,8)'[d];[a][b][c][d]xstack=grid=2x2,format=yuv420p[p];[s]nullsink")
            subprocess.run(["ffmpeg", "-v", "error", "-filter_complex", graph, "-map", "[p]", "-c:v", "libx264", str(work / "x.mp4")], check=True)
            (work / "x").mkdir()
            (work / "x/film.json").write_text(json.dumps(dict(ABOUT, sources={"a": {}}, scenes=[["a", 0, 16]])), encoding="utf-8")
            with patch.object(stage_films, "THEMES", work):
                stage_films.watch("x", work)
            busy, idle, out, half = ([int(n) for n in row] for row in json.loads((work / "x/watch.json").read_text(encoding="utf-8"))["windows"])
            self.assertEqual([len(row) for row in (busy, idle, out, half)], [32] * 4)
            self.assertGreater(np.mean(busy), np.mean(idle) + 2)
            self.assertGreater(min(idle), 0, "A player who stands still is not out")
            self.assertEqual(set(out), {0})
            self.assertGreater(np.mean(half[:15]), 3)
            self.assertEqual(set(half[17:]), {0})
            sharp, soft = (stage_films.read(work / "x.mp4", 1, 1, 2, (480, 268), soften).astype(int) for soften in (0, 4))
            self.assertEqual(sharp.shape, soft.shape)
            edge = [np.percentile(np.abs(np.diff(picture, axis=2)), 99.5) for picture in (sharp, soft)]
            self.assertLess(edge[1], edge[0] / 3, "The hard edges are still there")


@unittest.skipUnless(stage_show.godot(), "scripts/install-godot has not run")
class Projector(unittest.TestCase):
    """stage/core/film.gd, with a film whose brightness counts its pictures."""

    def play(self, card, pick, seconds, step, rate=30, thrift=False):
        with tempfile.TemporaryDirectory() as work:
            count = "color=c=black:s=64x36:r=30:d=8,format=yuv420p,geq=lum='16+mod(N,200)':cb=128:cr=128"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", count, "-c:v", "libx264", "-qp", "0", "-g", "30", f"{work}/x.mp4"], check=True)
            (Path(work) / "x.json").write_text(json.dumps(dict(card, rate=[rate, 1], size=[64, 36], frames=240)), encoding="utf-8")
            done = subprocess.run([str(stage_show.godot()), "--headless", "--path", str(stage_show.PROJECT), "-s", "tests/projector.gd", "--",
                                   str(pick), str(seconds), str(step), str(int(thrift))], capture_output=True, text=True, timeout=60, env=dict(os.environ, KARAOKE_FILM_FOLDER=work))
        lines = [line for line in done.stdout.splitlines() if line.startswith("{")]
        self.assertTrue(lines, done.stdout + done.stderr)
        return json.loads(lines[-1])

    def scenes(self, **opens):
        return [{"at": at, "frames": frames, "name": name, "opens": opens.get(name, True)} for name, at, frames in (("a", 0, 60), ("b", 60, 60), ("c", 120, 120))]

    def test_every_picture_comes_in_turn_and_the_end_runs_into_the_beginning(self):
        said = self.play({"then": "", "scenes": self.scenes()}, .4, 7, 1 / 60)
        self.assertEqual(said["legs"], [[60, 180], [0, 240]])
        want = [(list(range(60, 240)) + list(range(240)))[int(n / 60 * 30 + .001)] for n in range(len(said["shown"]))]
        self.assertGreater(len(want), 400)
        self.assertEqual([round(at * 30) for at in said["here"]], want)   # Where it says it is,
        self.assertEqual(said["shown"], [n % 200 for n in want])          # and what there is to see.

    def test_the_part_that_nobody_may_miss_comes_second(self):
        scenes = self.scenes(c=False)
        self.assertEqual(self.play({"then": "c", "scenes": scenes}, .9, .2, .1)["legs"], [[60, 60], [120, 120], [0, 60]])
        said = self.play({"then": "c", "scenes": scenes}, 0, 4, 1 / 15)
        self.assertEqual(said["legs"], [[0, 60], [120, 120], [60, 60]])
        self.assertEqual(said["shown"][29:32], [58, 120, 122])

    def test_a_voice_on_the_gpu_gets_half_the_pictures_of_a_fast_film(self):
        card = {"then": "", "scenes": [{"at": 0, "frames": 240, "name": "", "opens": True}]}
        self.assertEqual(self.play(card, 0, 1, 1 / 60, rate=60)["shown"], list(range(60)))
        self.assertEqual(self.play(card, 0, 1, 1 / 60, rate=60, thrift=True)["shown"], [n // 2 * 2 for n in range(60)])
        # A slow film has none to spare.
        self.assertEqual(self.play(card, 0, 1, 1 / 30, rate=30, thrift=True)["shown"], list(range(30)))


class Menu(unittest.TestCase):
    def show(self, **session):
        desk = SimpleNamespace(session=session, audio=SimpleNamespace(lib=None), backing=None, songs={}, save=lambda: None,
                               playlist=SimpleNamespace(current=None), chant_choice=SimpleNamespace(library_entries=lambda: []))
        with patch.object(stage_show, "Page"), patch.object(stage_show, "Studies"):
            return stage_show.StageShow(desk)

    def test_a_theme_is_only_offered_where_its_film_is(self):
        filmed = set(stage_footage.themes())
        with tempfile.TemporaryDirectory() as empty, patch.dict(os.environ, KARAOKE_FILM_FOLDER=empty):
            show = self.show()
            names = {theme["name"] for theme in show.themes}
            self.assertFalse(names & filmed)
            self.assertIn(stage_show.FIRST, names)
            self.assertEqual({path.parent.name for path in stage_films.THEMES.glob("*/theme.json")} - filmed, names)
            for picked in range(300):   # Surprise us, for all kinds of songs.
                show.song = lambda n=picked: {"id": f"song-{n}", "title": f"Song {n}"}
                show.session["stage_theme"] = stage_show.AUTO
                self.assertNotIn(show.scene(), filmed)
            for name in sorted(filmed)[:2]:   # One is here, and then it is on the menu.
                (Path(empty) / f"{name}.mp4").touch()
                self.assertNotIn(name, {theme["name"] for theme in stage_effects.theme_info()})
                (Path(empty) / f"{name}.json").touch()
                self.assertIn(name, {theme["name"] for theme in stage_effects.theme_info()})

    def test_surprise_us_gives_every_theme_a_turn_before_one_comes_again(self):
        show = self.show(stage_theme=stage_show.AUTO)
        everything = {theme["name"] for theme in show.themes} - {stage_show.FIRST}   # The plain one is no surprise.
        def play(n):
            show.song = lambda: {"id": f"song-{n}", "title": f"Song {n}"}
            return show.scene()
        for deck in range(2):
            songs = range(deck * len(everything), (deck + 1) * len(everything))
            first = [play(n) for n in songs]
            self.assertEqual(sorted(first), sorted(everything))
            self.assertEqual([play(n) for n in songs], first, "A song has changed its theme")

    def test_kitten_duet_is_opt_in_and_remembered(self):
        show = self.show(stage_theme="kittens")
        self.assertEqual((show.switch["title"], show.extra), ("Diamonds", False))
        show.write_choice("theme_extra", "on")
        self.assertTrue(show.extra)
        self.assertFalse(self.show(**show.session).extra)
        show.set_follow(False)
        self.assertFalse(show.extra)
        show.set_follow(True)
        show.set_extra(False)
        self.assertFalse(show.extra)
        show.set_extra(True)
        restored = self.show(**json.loads(json.dumps(show.session)))
        self.assertTrue(restored.extra)
        restored.set_extra(False)
        self.assertFalse(self.show(**restored.session).extra)

    def test_a_theme_may_have_a_switch_of_its_own_and_each_remembers_it(self):
        with tempfile.TemporaryDirectory() as films, patch.dict(os.environ, KARAOKE_FILM_FOLDER=films):
            for name in stage_footage.themes():
                for kind in ("mp4", "json"):
                    (Path(films) / f"{name}.{kind}").touch()
            show = self.show(stage_theme="laserdisc")
            self.assertEqual((show.switch["title"], show.extra), ("Petals", True))
            show.set_extra(False)
            self.assertFalse(show.extra)
            saved = json.loads(json.dumps(show.session))
            with patch.object(show, "start"):
                show.choose("ducks")
                self.assertEqual((show.switch, show.extra), (None, True))
                show.write_choice("theme", "laserdisc")   # A song brings it back, and it is as it was left.
                self.assertEqual((show.switch["title"], show.extra), ("Petals", False))
            show = self.show(**saved)
            self.assertFalse(show.extra)
            show.set_extra(True)
            self.assertEqual((show.extra, show.session["stage_off"]), (True, []))
            for broken in (None, 7, "laserdisc", {"laserdisc": 1}, [["laserdisc"], 3]):
                self.assertTrue(self.show(stage_theme="laserdisc", stage_off=broken).extra)

    def test_laserdisc_gravity_blast_option_is_opt_in_remembered_and_overrideable(self):
        with tempfile.TemporaryDirectory() as films, patch.dict(os.environ, KARAOKE_FILM_FOLDER=films):
            for name in stage_footage.themes():
                for kind in ("mp4", "json"):
                    (Path(films) / f"{name}.{kind}").touch()
            show = self.show(stage_theme="laserdisc")
            self.assertEqual([(item["key"], item["title"]) for item in show.theme_effects], [("blast", "Gravity Blast")])
            self.assertEqual(show.active_theme_effects, [])
            show.set_theme_effect("blast", True)
            self.assertEqual(show.active_theme_effects, ["blast"])
            saved = json.loads(json.dumps(show.session))
            restored = self.show(**saved)
            self.assertEqual(restored.active_theme_effects, ["blast"])
            # An .oke override applies while songs may choose, without overwriting saved preferences.
            restored.write_choice("theme_fx", [])
            self.assertEqual(restored.active_theme_effects, [])
            restored.set_follow(False)
            self.assertEqual(restored.active_theme_effects, ["blast"])
            restored.set_follow(True)
            restored.clear_theme_effects()
            self.assertEqual(restored.active_theme_effects, [])
            self.assertEqual(restored.session["stage_theme_fx"], {})
            for broken in (None, 7, "blast", {"laserdisc": "blast"}, {"laserdisc": [1, "bogus"]}):
                self.assertEqual(self.show(stage_theme="laserdisc", stage_theme_fx=broken).active_theme_effects, [])

    def test_a_song_or_a_saved_choice_without_its_film_gets_the_plain_theme(self):
        name = stage_footage.themes()[0]
        with tempfile.TemporaryDirectory() as empty, patch.dict(os.environ, KARAOKE_FILM_FOLDER=empty):
            self.assertEqual(stage_effects.assignment("theme", name), {"theme": name})   # The .oke is right all the same.
            show = self.show(stage_theme=name)
            self.assertEqual(show.scene(), stage_show.FIRST)
            show.session["stage_theme"] = "fighter"
            self.assertEqual(show.scene(), "fighter")
            show.written["theme"] = name
            self.assertEqual(show.scene(), stage_show.FIRST)
            (Path(empty) / f"{name}.mp4").touch()
            (Path(empty) / f"{name}.json").touch()
            show = self.show(stage_theme=name)
            self.assertEqual(show.scene(), name)
            show.session["stage_theme"] = stage_show.PLAIN
            self.assertEqual(show.scene(), stage_show.PLAIN)


if __name__ == "__main__":
    unittest.main()
