"""The picture the singers get. Godot draws a short performance with every theme, on the GPU or in
software, and the frames are compared: the words have to show, a landed word has to be seen, and
silence must look calm. Then the whole thing runs live inside the audience window."""
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import readable
from side_by_side import alone, by_theme
import stage_effects
import stage_film
import stage_footage
import stage_show
from stage_live import Room
from test_stage import LEAD, Singing, fixture

WIDE, HIGH, SECONDS = 480, 270, 5
WORKERS = int(os.environ.get("KARAOKE_STAGE_FILMS", 2))
EVIDENCE = Path(__file__).resolve().parents[1] / "build/evidence/stage"
BENDING = "shake", "glitch", "echo", "pixel", "mirror"
BURST = 2.45, 4.6   # From the first word to just after the first line.


def setUpModule():
    """Some themes play a film. Short stand-ins do, where the real ones are not here."""
    work = tempfile.TemporaryDirectory(prefix="stage-footage-")
    unittest.addModuleCleanup(work.cleanup)
    if stage_footage.stand_in(work.name):
        unittest.addModuleCleanup(os.environ.pop, "KARAOKE_FILM_FOLDER")


def every_theme():
    """All themes, or with KARAOKE_STAGE_THEMES=2/6 the second of six parts, for as many machines."""
    part, parts = map(int, os.environ.get("KARAOKE_STAGE_THEMES", "1/1").split("/"))
    return stage_effects.theme_info()[part-1::parts]


def frames(film):
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(film), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, "u1").reshape(-1, HIGH, WIDE, 3)


def changed(a, b, start, stop, over=24):
    """The largest share of the picture that differs at any moment between two times."""
    first, last = (round(t * stage_film.FPS) for t in (start, stop))
    apart = np.abs(a[first:last].astype("i2") - b[first:last]).max(axis=3) > over
    return float(apart.mean(axis=(1, 2)).max())


def hue_apart(pixels, color):
    """Degrees between each pixel's hue and a color's. Grey pixels have none, so they are far away."""
    rgb = np.concatenate([pixels, [color]]).astype(float)
    high, low = rgb.max(axis=1), rgb.min(axis=1)
    span = np.maximum(high - low, 1e-6)
    r, g, b = rgb.T
    hue = np.where(high == r, (g - b) / span % 6, np.where(high == g, (b - r) / span + 2, (r - g) / span + 4)) * 60
    apart = np.abs((hue[:-1] - hue[-1] + 180) % 360 - 180)
    return np.where((high - low)[:-1] > 14, apart, 180)


def around(letters):
    """The two dots around the letters."""
    near = np.zeros(np.add(letters.shape, 4), bool)
    for y, x in np.ndindex(5, 5):
        near[y:y+letters.shape[0], x:x+letters.shape[1]] |= letters
    return near[2:-2, 2:-2] & ~letters


def drowned(good, now):
    """How much of what lies around a word is as bright as its letters now, and is not in the good picture."""
    white, light = good.min(axis=2), good.mean(axis=2)
    letters = white > .8 * white.max()
    beside = around(letters)
    bright = (light[letters].mean() + light[beside].mean()) / 2
    return float((now.mean(axis=2)[beside] > bright).mean() - (light[beside] > bright).mean())


def printed(seen, behind):
    """Which pixels are letters: not the picture behind them, nor a darker shade of it."""
    seen, behind = seen.astype(float), behind.astype(float)
    shade = (seen * behind).sum(axis=-1, keepdims=True) / np.maximum((behind ** 2).sum(axis=-1, keepdims=True), 1)
    return (np.abs(seen - shade * behind).max(axis=-1) > 40) & (seen.max(axis=-1) > 130)


@unittest.skipUnless(stage_show.godot(), "scripts/install-godot has not run")
class Films(Singing):
    def record(self, name, mic, change=None, seconds=SECONDS, beside=None):
        """Sing into the desk and keep what the stage is told. `change` may alter a message."""
        stem = self.root / name
        desk = self.rehearse_for(stem, change)
        self.sing(mic, seconds=seconds, beside=beside)
        desk.stage_show.sink = None
        self.tap.close()
        return stem, desk

    def rehearse_for(self, stem, change):
        test = self

        class Tap(stage_film.Tap):
            def say(self, raw):
                message = json.loads(raw)
                super().say(json.dumps(change(message) if change else message))
        self.tap = Tap(stem)
        self.tap.open(self.desk, lambda done, *_: fixture.native.BuiltDesk.wait_for(test, done))
        return self.desk

    def sing(self, mic, **options):
        call, tap, written = self.desk.audio.call, self.tap, 0

        def tapped(name, *args):
            nonlocal written
            if name == "stage_pump":
                tap.heard(written, 0, 240)
                written += 240
                return None
            return call(name, *args)
        real, self.desk.audio.call = self.desk.audio.call, tapped
        # The tap pumps through its own reference, so the engine still hears every block.
        tap.desk = type("Desk", (), {"audio": type("Audio", (), {"call": staticmethod(call)})})
        try:
            return super().sing(mic, **options)
        finally:
            self.desk.audio.call = real

    def film(self, stem, theme, callouts=None, pointer=None, seconds=SECONDS):
        out = self.root / f"{stem.name}-{theme}{callouts or pointer or ''}.avi"
        stage_film.draw(stem, out, (WIDE, HIGH), theme, seconds, out.with_suffix(".log"), callouts, pointer)
        return frames(out)

    def films(self, stems, themes):
        """Each theme with a film of every stem. One film is a hundred megabytes, so only a few themes at a time."""
        with ThreadPoolExecutor(WORKERS) as pool:
            for n in range(0, len(themes), WORKERS):
                jobs = {theme: [pool.submit(self.film, stem, theme) for stem in stems] for theme in themes[n:n+WORKERS]}
                for theme in list(jobs):
                    yield theme, [job.result() for job in jobs.pop(theme)]

    def read(self, stem, theme, bar=2.):
        """What a singer would have missed in a film."""
        log = self.root / f"{stem.name}-{theme}.log"
        said, lines = readable.problems(log, bar)
        self.assertGreaterEqual(lines, 1)
        if said:
            EVIDENCE.mkdir(parents=True, exist_ok=True)
            (EVIDENCE / log.name).write_bytes(log.read_bytes())
        self.assertEqual(said, [], theme)

    def keep(self, name, *pictures):
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        import cairo
        rows = np.concatenate([p for p in pictures], axis=1)
        pixels = np.zeros((*rows.shape[:2], 4), "u1")
        pixels[..., :3] = rows[..., ::-1]
        surface = cairo.ImageSurface.create_for_data(pixels, cairo.FORMAT_RGB24, rows.shape[1], rows.shape[0])
        surface.write_to_png(str(EVIDENCE / f"{name}.png"))

    def crowded(self, windows, look="theme"):
        """Every one of these windows gets the leader's page, and the crowd shouts on every half bar."""
        sheet = self.__dict__.setdefault("sheet", {})

        def change(m):
            if m["t"] == "page":
                sheet.setdefault("lines", m["lines"]) if m["lane"] == LEAD and m["lines"] else None
                # The others come in a little after the beat, each one later, as singers do.
                late = .03 * ((m["lane"] - LEAD) % 4)
                lines = [[role, [[w[0], w[1] + late, w[2] + late, *w[3:]] for w in words], row, at, until + late, *more]
                         for role, words, row, at, until, *more in sheet.get("lines", [])]
                return dict(m, lines=lines if m["lane"] in windows else [], rows=max(2, m["rows"]))
            if m["t"] == "panes":
                return dict(m, show=windows)
            if m["t"] == "fx":
                return dict(m, base=dict(m["base"], look=look))
            if m["t"] == "crowd":
                return dict(m, calls=[[["Hey!", n + k / 2, n + k / 2 + .2]] for n in range(1, 6) for k in range(2)])
            return m
        return change

    def test_kittens_come_for_meows_and_diamonds_for_their_name(self):
        if "kittens" not in {item["name"] for item in every_theme()}:
            self.skipTest("Another shard draws Kitten chorus")
        self.open(fixture.DRY)
        sheet = {}

        def cast(meows, gems):
            """The leader's page, retold: a meow mic beside it, and perhaps the word that brings the stones."""
            def change(m):
                if m["t"] != "page":
                    return m
                if m["lane"] == LEAD and m["lines"]:
                    sheet["lines"] = m["lines"]
                lines = sheet.get("lines", [])

                def said(word):
                    return [[role, [[word, *w[1:]] for w in words], row, at, until, *more] for role, words, row, at, until, *more in lines]
                if m["lane"] == LEAD:
                    return dict(m, lines=said("diamonds") if gems else m["lines"])
                return dict(m, lines=said("meow") if meows and m["lane"] == (LEAD + 1) % 4 else [])
            return change

        sung = fixture.sung()
        films = [self.film(self.record(name, sung, cast(meows, gems))[0], "kittens")
                 for name, meows, gems in (("quiet", False, False), ("meows", True, False), ("gems", True, True))]
        at = round(4.5 * stage_film.FPS)
        quiet, meows, gems = (film[at] for film in films)
        self.keep("kitten-chorus", quiet, meows, gems)
        # Kittens stand on the floor only once somebody has meowed.
        floor = slice(HIGH * 2 // 3, HIGH - 12)
        self.assertGreater((np.abs(meows[floor].astype("i2") - quiet[floor]).max(axis=2) > 40).mean(), .08)

        def yellow(frame):
            r, g, b = frame.transpose(2, 0, 1)
            return (r > 165) & (g > 130) & (b < 90)
        self.assertGreater(yellow(gems[HIGH // 3:]).mean() - yellow(meows[HIGH // 3:]).mean(), .008)

    @by_theme
    def test_every_theme_shows_the_words_and_answers_a_voice(self):
        self.open(fixture.DRY)
        quiet = np.zeros(16*fixture.RATE, "f4")
        sung, _ = self.record("sung", fixture.sung())
        silent, _ = self.record("silent", quiet)
        blank, _ = self.record("blank", quiet, lambda m: dict(m, lines=[]) if m["t"] == "page" else m)
        themes = [theme["name"] for theme in every_theme()]
        self.assertTrue(themes)
        for theme, (a, b, c) in self.films((sung, silent, blank), themes):
            with self.subTest(theme):
                at = round(3.5 * stage_film.FPS)
                self.keep(theme, a[at], b[at], c[at])
                self.assertGreater(changed(b, c, *BURST), .02, "The words don't show")
                answer = changed(a, b, *BURST)
                if theme in ("classic", "black", "slideshow"):  # An ordinary karaoke machine gives nothing away.
                    self.assertLess(answer, .005)
                else:
                    self.assertGreater(answer, .02, "A landed word looks the same as silence")
                if theme == "black":
                    self.assertLess(c[at].max(), 8, "There is something behind the words")
                else:
                    self.assertGreater(changed(b, np.roll(b, 6, axis=0), 1, 5), .002, "The picture stands still")
                self.assertGreater(b[at].std(), 8, "The picture is blank")
                self.read(sung, theme)

    @by_theme
    def test_every_word_is_there_in_time_stays_put_and_is_lit_as_it_is_sung(self):
        """Two and four windows, a chant that comes and goes over all of them, and the commercial."""
        self.open(fixture.DRY)
        quiet = np.zeros(16*fixture.RATE, "f4")
        self.record("first", quiet, self.crowded([LEAD]))  # Every mic gets the leader's page from here on.
        stems = {name: self.record(name, quiet, self.crowded(*how))[0] for name, how in
                 dict(two=([0, 3],), four=([0, 1, 2, 3],), homer=([0, 1, 2, 3], "homer")).items()}
        jobs = [(stems[name], theme["name"]) for theme in every_theme() for name in ("two", "four")]
        jobs.append((stems["homer"], "classic"))
        with ThreadPoolExecutor(WORKERS) as pool:
            list(pool.map(lambda job: len(self.film(*job)), jobs))
        for stem, theme in jobs:
            with self.subTest(theme, windows=stem.name):
                self.read(stem, theme)

    @by_theme
    def test_the_words_can_be_read_while_the_windows_change(self):
        """Two more windows open on a bar line, with a line already up. A theme may let them load, unfold or fly in,
        but around the words: they stand out as if there had been four windows all along."""
        self.open(fixture.DRY)

        def low(m):  # The line stands in the lowest row, which a page that loads from the top reaches last.
            if m["t"] == "page":
                return dict(m, rows=2, lines=[[role, words, 1, at, until, *more] for role, words, _, at, until, *more in m["lines"]])
            return dict(m, show=[0, 1, 2, 3]) if m["t"] == "panes" else m
        settled, _ = self.record("settled", np.zeros(16*fixture.RATE, "f4"), low)
        said = [json.loads(line) for line in settled.with_suffix(".jsonl").read_text(encoding="utf-8").splitlines()]
        opens = dict(next(m for m in said if m["t"] == "panes"), frame=round(1.5 * stage_film.FPS))
        said = sorted([dict(m, show=[0, LEAD]) if m["t"] == "panes" else m for m in said] + [opens], key=lambda m: m["frame"])
        joined = settled.with_name("joined")
        joined.with_suffix(".jsonl").write_text("\n".join(map(json.dumps, said)), encoding="utf-8")
        joined.with_suffix(".feed").write_bytes(settled.with_suffix(".feed").read_bytes())
        for theme, (a, b) in self.films((settled, joined), [theme["name"] for theme in every_theme()]):
            notes = readable.notes(self.root / f"joined-{theme}.log")
            change = next(n for n, frame in enumerate(notes) if frame["rate"] > 0 and frame["bar"] >= 1)
            hard = set()
            for n in range(change, change + stage_film.FPS):
                for line in notes[n]["lines"]:
                    for start, left, top, wide, _ in line["words"]:
                        box = np.s_[max(0, int(top)):int(top+line["tall"])+1, max(0, int(left)):int(left+wide)+1]
                        if start > notes[n]["bar"] + .1 and drowned(a[n][box], b[n][box]) > .15:
                            hard.add(n)
            with self.subTest(theme):
                self.keep(f"{theme}-change", a[change+5], b[change+5])
                self.assertNotEqual(notes[change-5]["lines"][0]["rect"], notes[change+5]["lines"][0]["rect"], "The windows stay as they are")
                self.assertLess(len(hard), stage_film.FPS / 8, "For longer than a blink the words can't be read")

    @by_theme
    def test_the_chant_covers_the_middle_on_its_beat_and_then_the_words_are_back(self):
        """In every theme, and in colors and shapes of its own. The singers' lines stay where they are under it."""
        self.open(fixture.DRY)
        quiet, calls = np.zeros(16*fixture.RATE, "f4"), [[["Hey!", .75, .95]], [["Come", 1.5, 1.62], ["on!", 1.75, 1.95]]]
        stems = [self.record(name, quiet, lambda m, calls=said: dict(m, calls=calls) if m["t"] == "crowd" else m)[0]
                 for name, said in (("hushed", []), ("chanted", calls))]
        bar = 2.
        shades = {}
        for theme, (without, chanted) in self.films(stems, [theme["name"] for theme in every_theme()]):
            notes = [readable.notes(self.root / f"{stem.name}-{theme}.log") for stem in stems]
            begins = next(n for n, frame in enumerate(notes[1]) if frame["rate"] > 0)

            def when(at):
                return next(n for n in range(begins, len(notes[1])) if notes[1][n]["bar"] >= at)

            # A shout that drives goes along the foot of the screen, so as to leave the singers be, and is smaller.
            chant = Path(__file__).resolve().parents[1] / "stage/themes" / theme / "chant.gd"
            drives = chant.exists() and 'MOVE := "drive"' in chant.read_text()
            middle = np.s_[HIGH//2:, :] if drives else np.s_[HIGH//4:HIGH*3//4, WIDE//4:WIDE*3//4]
            least_wide, least_tall = (.2, .17) if drives else (.3, .2)

            def ink(n):
                return np.abs(without[n][middle].astype("i2") - chanted[n][middle]).max(axis=2) > 24
            with self.subTest(theme):
                beat, second = when(.75), when(1.75)
                self.keep(f"{theme}-chant", without[beat+3], chanted[beat+3], chanted[second+3])
                for n in (beat + 1, second + 1):
                    shout = notes[1][n]["shout"]
                    _, _, wide, tall = shout["box"]
                    self.assertEqual(shout["solid"], 1, "It is late")
                    self.assertGreater(wide, least_wide * WIDE)
                    self.assertGreater(tall, least_tall * HIGH)
                    self.assertGreater(ink(n).mean(), .15, "It is small or thin")
                    # It has arrived on the beat: a moment later the letters are still in the same place.
                    self.assertLess(np.abs(np.subtract(shout["now"], notes[1][n+6]["shout"]["now"])).max(), .2 * tall, "It is still on its way")
                # A tenth of a second before the beat there is nothing yet, and soon after the last word nothing any more.
                for n in (when(.75 - .13 / bar), when(1.95 + .4 / bar), when(1.5 - .13 / bar)):
                    self.assertEqual(notes[1][n]["shout"], {})
                    # Sparks and birds fall differently in each film, so a little always differs.
                    self.assertLess(ink(n).mean(), ink(beat + 1).mean() / 2, "The middle is not free between two shouts")
                # Nobody's line moves or fades for it.
                for a, b in zip(*notes):
                    self.assertEqual([(line["id"], line["words"], line["alpha"]) for line in a["lines"]],
                                     [(line["id"], line["words"], line["alpha"]) for line in b["lines"]])
            shades[theme] = np.histogramdd(chanted[beat+1][middle][ink(beat+1)].astype(float), bins=6, range=[(0, 256)]*3)[0].ravel()
        for a, one in shades.items():
            for b, other in shades.items():
                if a < b:
                    self.assertLess(float(np.minimum(one / one.sum(), other / other.sum()).sum()), .92, f"The chant looks the same in {a} and {b}")

    def test_the_shout_in_the_yard_drives_in_under_the_words_and_off_again(self):
        self.open(fixture.DRY)
        said = {"truck": [[["Hey!", .75, .95]]],
                "convoy": [[["Put", .75, .85], ["your", .87, .97], ["hands", 1.0, 1.1], ["up!", 1.12, 1.3]]]}
        for name, calls in said.items():
            stem = self.record(name, np.zeros(8*fixture.RATE, "f4"), lambda m, calls=calls: dict(m, calls=calls) if m["t"] == "crowd" else m)[0]
            last, over = calls[0][-1][1], calls[0][-1][2]
            for theme, (film,) in self.films([stem], ["yard"]):
                notes = readable.notes(self.root / f"{stem.name}-{theme}.log")
                shouted = [(n, frame["shout"], frame["bar"], frame["lines"]) for n, frame in enumerate(notes) if frame["shout"]]
                held = [it for it in shouted if last + .03 <= it[2] < over]
                going = [(shout["now"][0] + shout["now"][2]) / 2 for _, shout, bar, _ in shouted if bar >= over + .03]
                self.keep(f"yard-{name}", film[held[0][0]], film[held[-1][0]], film[shouted[-4][0]])
                with self.subTest(name):
                    middles = [(shout["now"][0] + shout["now"][2]) / 2 for _, shout, _, _ in held]
                    self.assertLess(max(abs(x - WIDE/2) for x in middles), .09 * WIDE, "It is not in the middle while it is shouted")
                    self.assertLess(middles[-1], middles[0], "It creeps forward")
                    for _, shout, _, lines in held:
                        _, top, _, bottom = shout["now"]
                        self.assertGreater(top, HIGH/2, "It drives over the singers")
                        self.assertLessEqual(bottom, HIGH)
                    self.assertEqual(going, sorted(going, reverse=True), "It leaves forward")
                    self.assertLess(going[-1], .15 * WIDE, "It has not driven off")

    def test_the_yards_tornado_comes_only_for_a_hot_singer_and_only_now_and_then(self):
        """Its own script, run by the game screen's engine, with a hand on the bar and on the streak."""
        root = Path(__file__).resolve().parents[1]
        script = self.root / "twister_check.gd"
        script.write_text("""extends SceneTree
func _init() -> void:
	var twister = load("res://themes/yard/twister.gd").new()
	var lane := {streak = 0}
	var stage := {bar = 0.0, lanes = [lane, {streak = 0}, {streak = 0}, {streak = 0}]}
	var seen := []
	for step in [[1.0, 5], [2.0, 6], [3.0, 9], [6.9, 12], [7.5, 12], [16.0, 20], [17.5, 20], [18.0, 0]]:
		stage.bar = step[0]
		lane.streak = step[1]
		twister.watch(stage)
		seen.append([twister.through(stage, 0) > 0.0, twister.since[0], twister.through(stage, 1)])
	print("TWIST ", JSON.stringify(seen))
	quit()
""")
        run = subprocess.run([os.environ["KARAOKE_GODOT"], "--headless", "--path", str(root / "stage"), "--script", str(script)],
                             capture_output=True, text=True, timeout=60)
        said = [line for line in run.stdout.splitlines() if line.startswith("TWIST ")]
        self.assertTrue(said, run.stdout + run.stderr)
        up, since, other = zip(*json.loads(said[0][6:]))
        #                      cold, touching down, up, up, gone, resting, touching down, up with the streak broken
        self.assertEqual(list(up), [False, False, True, True, False, False, False, True])
        self.assertEqual(since[-1], 17.5, "One that is up stays up when the streak breaks")
        self.assertEqual(set(other), {0}, "A cold singer raises none")

    def test_the_more_words_a_singer_lands_in_the_yard_the_more_boys_come(self):
        """Its own script, run by the game screen's engine, with a hand on the bar and on the words."""
        root = Path(__file__).resolve().parents[1]
        script = self.root / "men_check.gd"
        script.write_text("""extends SceneTree
func _init() -> void:
	var men = load("res://themes/yard/men.gd").new()
	var stage := {bar = 0.0}
	var counts := []
	var count := func() -> void: counts.append(men.out.map(func(it): return it.size()))
	for tick in 161:   # 20 bars: mic 1 lands two words a bar, mic 2 one every other bar, the rest none.
		stage.bar = tick / 8.0
		if tick % 4 == 0 and tick > 0:
			men.word(0)
		if tick % 16 == 0 and tick > 0:
			men.word(1)
		men.gather(stage)
		if tick == 0:   # From the left, the right, and the whole of a row: who may come from where.
			counts.append([men.entry(Rect2(0, 0, 960, 540), 1920, 1), men.entry(Rect2(960, 0, 960, 540), 1920, -1),
				men.entry(Rect2(0, 540, 1920, 540), 1920, 1), men.entry(Rect2(0, 540, 1920, 540), 1920, -1)])
		if tick == 8 or tick == 160:
			count.call()
	for n in 30:   # A burst of words: they still set out one after another.
		men.word(2)
	stage.bar = 20.125
	men.gather(stage)
	count.call()
	stage.bar = 2.0   # Back to the start of the part.
	men.gather(stage)
	count.call()
	print("MEN ", JSON.stringify(counts))
	quit()
""")
        run = subprocess.run([os.environ["KARAOKE_GODOT"], "--headless", "--path", str(root / "stage"), "--script", str(script)],
                             capture_output=True, text=True, timeout=60)
        said = [line for line in run.stdout.splitlines() if line.startswith("MEN ")]
        self.assertTrue(said, run.stdout + run.stderr)
        ways, first, later, burst, again = json.loads(said[0][4:])
        self.assertEqual(ways, [-1, 1, 1, -1], "Somebody walks in from the middle of the screen")
        self.assertEqual(first, [0, 0, 0, 0], "The blender is not alone at first")
        many, few, none, also = later
        self.assertEqual((many, few), (17, 7), "Words do not bring them")
        self.assertEqual((none, also), (4, 4), "With nobody singing only a few happen by")
        self.assertLessEqual(burst[2] - none, 1, "They all set out at once")
        self.assertEqual(again, [0, 0, 0, 0])

    def test_the_yards_lightning_strikes_rarely_and_shows_the_bones_for_a_second(self):
        """Ten minutes of the game screen's clock, a sixtieth of a second at a time."""
        root = Path(__file__).resolve().parents[1]
        script = self.root / "zap_check.gd"
        script.write_text("""extends SceneTree
func _init() -> void:
	var zap = load("res://themes/yard/zap.gd")
	var strikes := []
	var was := false
	var shown := 0
	var switches := 0
	for tick in 36000:
		var clock := tick / 60.0
		var on: bool = zap.ago(clock) < zap.LASTS
		if on and not was:
			strikes.append(clock)
		was = on
		if zap.bones(clock) != zap.bones(clock - 1.0 / 60.0):
			switches += 1
		shown += int(zap.bones(clock))
	print("ZAP ", JSON.stringify([strikes, shown / 60.0, switches]))
	quit()
""")
        run = subprocess.run([os.environ["KARAOKE_GODOT"], "--headless", "--path", str(root / "stage"), "--script", str(script)],
                             capture_output=True, text=True, timeout=60)
        said = [line for line in run.stdout.splitlines() if line.startswith("ZAP ")]
        self.assertTrue(said, run.stdout + run.stderr)
        strikes, shown, switches = json.loads(said[0][4:])
        gaps = np.diff(strikes)
        self.assertGreater(strikes[0], 15, "It strikes as the song starts")
        self.assertGreater(gaps.min(), 35, "Too often")
        self.assertLess(gaps.max(), 120, "Too seldom to be seen in a song")
        self.assertAlmostEqual(shown / len(strikes), .95, delta=.1, msg="About a second of bones each time")
        self.assertLessEqual(switches, 4 * len(strikes), "It flickers")

    def test_the_lyrics_can_be_read_through_the_shout_of_the_terminal(self):
        """The crowd's words in the realtmux theme are signs in cells. Between their strokes the lyrics are still there."""
        self.open(fixture.DRY)
        quiet, alone = np.zeros(16*fixture.RATE, "f4"), self.crowded([LEAD])
        stems = [self.record(name, quiet, lambda m, calls=calls: dict(alone(m), calls=calls) if m["t"] == "crowd" else alone(m))[0]
                 for name, calls in (("silent", []), ("loud", [[["Hands", .75, 1.1], ["up!", .75, 1.1]]]))]
        size, films = (1920, 1080), [self.root / f"{stem.name}-full.avi" for stem in stems]
        with ThreadPoolExecutor(WORKERS) as pool:
            list(pool.map(lambda stem, film: stage_film.draw(stem, film, size, "realtmux", 3, film.with_suffix(".log")), stems, films))
        notes = readable.notes(films[1].with_suffix(".log"))
        now = next(n for n, frame in enumerate(notes) if frame["rate"] > 0 and frame["bar"] >= .8)
        self.assertEqual(notes[now]["shout"]["solid"], 1)
        without, chanted = (np.frombuffer(subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-i", str(film), "-vf", f"select=eq(n\\,{now})", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            capture_output=True, check=True).stdout, "u1").reshape(1080, 1920, 3).astype("i2") for film in films)
        self.keep("realtmux-through", without.astype("u1"), chanted.astype("u1"))
        # Only the terminal's cells, 11 by 22 points, that hold a sign of the shout and a part of a lyric.
        cells = lambda points: points[:1078, :1914].reshape(49, 22, 174, 11).swapaxes(1, 2)
        both = cells(np.abs(without - chanted).max(axis=2) > 40).any(axis=(2, 3)) & cells(without.min(axis=2) > 200).any(axis=(2, 3))
        self.assertGreater(both.sum(), 40, "The shout is not over the lyrics, so this shows nothing")
        # The lyrics' light and dark is still what one sees there. Of a word behind a solid shout nothing is left: 0.
        before, after = (cells(picture.min(axis=2))[both].ravel() for picture in (without, chanted))
        self.assertGreater(np.corrcoef(before, after)[0, 1], .6, "The shout hides the lyrics")

    def test_the_lyrics_can_be_read_through_the_flowers_shout_and_it_clears_fast(self):
        """In the laserdisc (cherry blossoms) theme, the hollow blossom-wreath chant leaves lyrics readable underneath
        and flashes for roughly one beat so it clears out of the singers' way fast."""
        self.open(fixture.DRY)
        quiet, four = np.zeros(16*fixture.RATE, "f4"), self.crowded([0, 1, 2, 3])
        self.record("first-fl", quiet, four)   # Every mic gets the leader's page from here on.
        calls = [[["KEISHA!", .75, .98]]]  # ~0.92 beats (one beat shout)
        stems = [self.record(name, quiet, lambda m, c=c: dict(four(m), calls=c) if m["t"] == "crowd" else four(m))[0]
                 for name, c in (("silent-fl", []), ("loud-fl", calls))]
        size, films = (1920, 1080), [self.root / f"{stem.name}-laserdisc.avi" for stem in stems]
        with ThreadPoolExecutor(WORKERS) as pool:
            list(pool.map(lambda stem, film: stage_film.draw(stem, film, size, "laserdisc", 3, film.with_suffix(".log")), stems, films))
        notes = readable.notes(films[1].with_suffix(".log"))
        # Verify snappy ~1-beat on-screen duration (solid frames span <= 1.3 beats total)
        shown = [fr["bar"] for fr in notes if fr["rate"] > 0 and (fr.get("shout") or {}).get("solid", 0) > 0.05]
        self.assertTrue(shown, "The shout never appeared")
        self.assertLessEqual((max(shown) - min(shown)) * 4.0, 1.4, "The shout lingered too long beyond ~1 beat")

        now = next(n for n, fr in enumerate(notes) if fr["rate"] > 0 and (fr.get("shout") or {}).get("solid", 0) >= .99)
        without, chanted = (np.frombuffer(subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-i", str(film), "-vf", f"select=eq(n\\,{now})", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            capture_output=True, check=True).stdout, "u1").reshape(1080, 1920, 3).astype("i2") for film in films)
        self.keep("laserdisc-through", without.astype("u1"), chanted.astype("u1"))
        fr = notes[now]
        sx, sy, sw, sh = fr["shout"]["box"]
        shout_mask = np.zeros((1080, 1920), bool)
        shout_mask[max(0, int(sy)):min(1080, int(sy + sh)), max(0, int(sx)):min(1920, int(sx + sw))] = True
        lyric_mask = np.zeros((1080, 1920), bool)
        for line in fr["lines"]:
            if line["alpha"] < .7:
                continue
            for _, lx, ly, lw, _ in line["words"]:
                lyric_mask[max(0, int(ly)):min(1080, int(ly + line["tall"]) + 1), max(0, int(lx)):min(1920, int(lx + lw) + 1)] = True
        overlap = shout_mask & lyric_mask
        self.assertGreater(int(overlap.sum()), 2000, "The 4-pane shout did not overlap top-pane lyrics")
        w_lum = .299 * without[:, :, 0] + .587 * without[:, :, 1] + .114 * without[:, :, 2]
        c_lum = .299 * chanted[:, :, 0] + .587 * chanted[:, :, 1] + .114 * chanted[:, :, 2]
        # Solid baseline dropped correlation to ~0.16; hollow cherry-blossom wreath keeps it well above 0.60 (matching realtmux)!
        self.assertGreater(float(np.corrcoef(w_lum[overlap], c_lum[overlap])[0, 1]), .60, "The flowers shout hides the lyrics")
        # Also verify the shout itself is genuinely visible in the middle (> 15% ink)
        diff = np.abs(chanted - without).max(axis=2)
        self.assertGreater(float((diff[270:810, 480:1440] > 24).mean()), .15, "The flowers shout is too faint")

    @by_theme
    def test_no_effect_touches_the_letters_that_somebody_has_to_read(self):
        """Every effect that bends a window, all at once and at full strength, in every theme and in the commercial."""
        self.open(fixture.DRY)
        quiet, stems = np.zeros(16*fixture.RATE, "f4"), {}
        for look in ("theme", "homer"):
            for name, much in (("still", 0.), ("bent", 100.)):
                def bend(m):
                    return dict(m, base=dict(m["base"], look=look, **dict.fromkeys(BENDING, much))) if m["t"] == "fx" else m
                stems[look, name], _ = self.record(f"{look}-{name}", quiet, bend)
        # Over a film the words to come are in the mic's color, and on the laserdisc one singer's are white. So is much of
        # the picture, so the words are told from it by a film without them.
        stems["film", "still"], stems["film", "bent"] = stems["theme", "still"], stems["theme", "bent"]
        stems["film", "bare"], _ = self.record("film-bare", quiet, lambda m: dict(m, lines=[]) if m["t"] == "page" else m)
        color = tuple(int(stage_show.COLORS[LEAD][k:k+2], 16) for k in (0, 2, 4))
        names, over_film = [theme["name"] for theme in every_theme()], stage_footage.themes()
        looks = {"theme": [name for name in names if name not in over_film],
                 "film": [name for name in names if name in over_film], "homer": ["classic"]}
        films = ((look, *film) for look, themes in looks.items()
                 for film in self.films([stem for (of, _), stem in stems.items() if of == look], themes))
        for look, theme, (still, bent, *bare) in films:
            notes = readable.notes(self.root / f"{stems[look, 'still'].name}-{theme}.log")
            kept = []
            for at in range(round(1.5 * stage_film.FPS), round(4.5 * stage_film.FPS), 3):
                for line in notes[at]["lines"]:
                    if line["alpha"] < .8:
                        continue
                    for start, left, top, wide, _ in line["words"]:
                        box = np.s_[max(0, int(top)):int(top+line["tall"])+1, max(0, int(left)):int(left+wide)+1]
                        ink, there = still[at][box].min(axis=2) > 200, bent[at][box].min(axis=2) > 150  # White: not sung yet.
                        if theme == "laserdisc":
                            ink &= printed(still[at][box], bare[0][at][box])
                        elif bare:
                            near = [hue_apart(movie[at][box].reshape(-1, 3).astype(float), color).reshape(ink.shape) for movie in (still, bent)]
                            ink, there = printed(still[at][box], bare[0][at][box]) & (near[0] < 24), (near[1] < 40) & (bent[at][box].max(axis=2) > 100)
                        if start > notes[at]["bar"] + .1 and ink.sum() > 8:
                            kept.append(float(there[ink].mean()))
            with self.subTest(theme, look=look):
                self.keep(f"{look}-{theme}-bent", still[at], bent[at])
                self.assertGreater(len(kept), 10)
                self.assertGreater(float(np.mean(kept)), .9, "The effects tear the words")
                self.assertGreater(changed(still, bent, 1.5, 4.5), .05, "The effects do nothing")

    def test_what_everybody_has_is_one_effect_and_what_one_mic_has_stays_in_its_window(self):
        self.open(fixture.DRY)
        quiet, four = np.zeros(16*fixture.RATE, "f4"), self.crowded([0, 1, 2, 3])

        def bent(lanes):
            def change(m):
                m = four(m)
                if m["t"] == "fx":
                    return dict(m, base=dict(m["base"], **dict.fromkeys(("pixel", "mirror"), 100. * (m["lane"] in lanes))))
                return dict(m, calls=[]) if m["t"] == "crowd" else m
            return change
        self.record("first", quiet, four)  # Every mic gets the leader's page from here on.
        stems = [self.record(name, quiet, bent(lanes))[0] for name, lanes in (("plain", ()), ("everybody", range(4)), ("one", (0,)))]
        windows = [np.s_[y:y+HIGH//2, x:x+WIDE//2] for y in (0, HIGH//2) for x in (0, WIDE//2)]
        # Pixel at full strength makes 64 rows of squares of what it covers. Here is where a square of the whole picture ends.
        square = np.floor((np.arange(WIDE) + .5) / WIDE * np.floor(64 * WIDE / HIGH))
        ends = np.diff(square) > 0
        free = np.s_[round(HIGH*.44):round(HIGH*.56)]  # No words here.

        def seams(picture):
            """What changes inside the squares, as a share of what changes from one to the next."""
            step = np.abs(np.diff(picture[free] @ (.299, .587, .114), axis=1))  # The film keeps light sharper than color.
            return float(step[:, ~ends].mean() / step[:, ends].mean())

        def own_color(picture, lane):
            color = tuple(int(stage_show.COLORS[lane][k:k+2], 16) for k in (0, 2, 4))
            return float((hue_apart(picture[windows[lane]].reshape(-1, 3), color) < 30).mean())
        for theme, (plain, everybody, one) in self.films(stems, ["fighter", "robots"]):
            at = round(3.5 * stage_film.FPS)
            with self.subTest(theme):
                self.keep(f"{theme}-whole", plain[at], everybody[at], one[at])
                self.assertGreater(seams(plain[at]), .5, "This picture cannot tell")
                self.assertLess(seams(everybody[at]), .4, "Each window has its own effect")
                for lane in range(4):
                    self.assertGreater(own_color(everybody[at], lane), .8 * own_color(plain[at], lane), "A window lost its mic's color")
                share = [float((np.abs(plain[at][w].astype("i2") - one[at][w]).max(axis=2) > 24).mean()) for w in windows]
                self.assertGreater(share[0], .05, "The mic's own effect does nothing")
                self.assertLess(max(share[1:]), share[0] / 5, "The mic's own effect leaves its window")

    def test_a_song_or_the_desk_puts_a_hand_on_the_screen(self):
        def drawn(name, text, choice=None):
            """The film as the desk asks for it, and what the hands did."""
            self.open(text)
            if choice:
                self.desk.stage_show.set_choice("pointer", choice)
            stem, _ = self.record(name, np.zeros(16*fixture.RATE, "f4"))
            return self.film(stem, "classic"), readable.notes(self.root / f"{name}-classic.log")
        auto, nobody = drawn("auto", fixture.DRY)
        asked, by_song = drawn("asked", "pointer = on\n" + fixture.DRY)
        refused, sent_off = drawn("refused", "pointer = on\n" + fixture.DRY, "off")
        wanted, by_hand = drawn("wanted", fixture.DRY, "on")
        self.assertFalse([frame for frame in nobody + sent_off if frame["hand"]])
        # The soft lights behind the words are never quite the same twice.
        self.assertEqual(changed(auto, refused, 0, SECONDS, over=120), 0)
        for film, notes in ((asked, by_song), (wanted, by_hand)):
            self.assertTrue(all(frame["hand"] for frame in notes[5:]))
            # White, with a black edge, wherever the notes say it is.
            for at in range(60, round(SECONDS * stage_film.FPS) - 5, 10):
                _, (left, top, right, low) = notes[at]["hand"]["parts"]
                box = np.s_[round(top):round(low), round(left):round(right)]
                self.assertGreater((film[at][box].min(axis=2) > 200).mean(), .25)
                self.assertGreater((film[at][box].max(axis=2) < 40).mean(), .05)
            # And nothing else is different.
            self.assertLess(0, changed(auto, film, 1, SECONDS - .1, over=120))
            self.assertLess(changed(auto, film, 1, SECONDS - .1), .02)

    @staticmethod
    def meet(one, other):
        """Two boxes, by more than half a point."""
        return all(min(one[k+2], other[k+2]) - max(one[k], other[k]) > .5 for k in (0, 1))

    def test_the_hand_runs_along_under_the_words_and_covers_no_letter_and_no_dot(self):
        self.open("pointer = on\n" + fixture.DRY)
        quiet = np.zeros(16*fixture.RATE, "f4")
        stems = [self.record("one", quiet, self.crowded([LEAD]))[0]]   # Every mic gets the leader's page from here on.
        stems += [self.record(name, quiet, self.crowded(windows))[0] for name, windows in (("two", [0, 3]), ("three", [0, 1, 3]), ("four", [0, 1, 2, 3]))]
        with ThreadPoolExecutor(WORKERS) as pool:
            list(pool.map(lambda stem: len(self.film(stem, "classic")), stems))
        for stem in stems:
            with self.subTest(windows=stem.name):
                self.read(stem, "classic")
                notes = [frame for frame in readable.notes(self.root / f"{stem.name}-classic.log") if frame["rate"] > 0]
                # However many sing the same words, there is one hand, and it is the lead's.
                self.assertEqual({frame["hand"]["lane"] for frame in notes}, {LEAD})
                # It goes straight from line to line, not by way of the window's edge.
                first = min(word[0] for frame in notes for line in frame["lines"] if line["lane"] == LEAD for word in line["words"])
                self.assertFalse([frame["bar"] for frame in notes if frame["bar"] > first and frame["hand"]["goal"].startswith("edge")])
                followed, crossing, clicks, counted = 0, 0, set(), set()
                for frame in notes:
                    hand = frame["hand"]
                    clicks.add(hand["clicked"])
                    # The crowd's words have the middle for themselves.
                    shout = frame["shout"]
                    if shout and shout["solid"] == 1 and any(self.meet(shout["now"], part) for part in hand["parts"]):
                        self.assertEqual(hand["solid"], 0)
                    self.keeps_off(frame)
                    for line in frame["lines"]:
                        if line["lane"] != LEAD:
                            continue
                        counted.update(dot[0] for dot in line["dots"] if notes[0]["bar"] < dot[0] < notes[-1]["bar"] - .1)
                        starts = [word[0] for word in line["words"]]
                        if starts[0] <= frame["bar"] <= starts[-1]:
                            # Within a letter of the light, and right below the letters over it. It is under the row that
                            # is sung, and on its way to the next row of a wrapped line only just before that one starts.
                            followed += 1
                            self.assertRegex(hand["goal"], rf"^{line['id']}/\d+$", (frame["bar"], hand))
                            row = int(hand["goal"].split("/")[1])
                            sung = max(word[4] for word in line["words"] if word[0] <= frame["bar"])
                            self.assertIn(row, (sung, sung + 1))
                            if row > sung:
                                self.assertLess(min(word[0] for word in line["words"] if word[4] == row) - frame["bar"], .3)
                            if row and hand["moving"]:
                                crossing += 1
                                continue
                            self.assertLess(abs(hand["tip"][0] - line["light"][row]), .7 * line["px"], (frame["bar"], hand))
                            self.assertGreater(hand["parts"][1][3] - hand["tip"][1], 12 * hand["big"], "Only a fingertip shows")
                            over = [d for a, b, c, d in line["ink"] if a <= hand["tip"][0] <= c and b < hand["tip"][1]]
                            if over and not hand["moving"]:
                                self.assertLess(0, hand["tip"][1] - max(over))
                                self.assertLess(hand["tip"][1] - max(over), .7 * line["px"])
                self.assertGreater(followed - crossing, 60)
                self.assertLess(crossing, .7 * stage_film.FPS, "It is too long on its way to the next row")
                # Nobody sang, so it clicked the count and nothing else.
                self.assertEqual(len(clicks - {-9}), len(counted))

    def keeps_off(self, frame):
        """It is never over a letter or a dot in any window, unless it has made itself faint."""
        hand = frame["hand"]
        if hand["solid"] > .5:
            for line in frame["lines"]:
                self.assertFalse(any(self.meet(ink, part) for ink in line["ink"] for part in hand["parts"]), (frame["bar"], hand, line["id"]))

    def test_the_hand_leaves_the_lead_only_in_a_long_rest(self):
        """The lead sings at bar 0.8, 2.2 and 7. Somebody else sings all the time."""
        self.open("pointer = on\n" + fixture.DRY)
        lines = lambda *starts: [[0, [[text, at + .1 * n, at + .1 * n + .08, round(at * 9600) * 8 + n, []] for n, text in enumerate(("work", "it", "harder", "now"))],  # noqa: E731
                                  k % 2, at - 1.5, at + .6] for k, at in enumerate(starts)]
        cases = dict(robot=({0: 2, 1: 2, 2: 2, 3: 0}, [0]), singer=({0: 2, 1: 1, 2: 2, 3: 0}, [0, 1]))

        def change(ranks, others):
            words = {LEAD: lines(.8, 2.2, 7), **{i: lines(*np.arange(0, 8, .5)) for i in others}}
            return lambda m: (dict(m, lines=words.get(m["lane"], []), rows=2) if m["t"] == "page" else dict(m, show=[0, 1, LEAD]) if m["t"] == "panes"
                              else dict(m, ranks=[ranks[i] for i in range(4)]) if m["t"] == "lead" else m)
        stems = {name: self.record(name, np.zeros(16*fixture.RATE, "f4"), change(*case), seconds=14.5)[0] for name, case in cases.items()}
        with ThreadPoolExecutor(WORKERS) as pool:
            list(pool.map(lambda stem: len(self.film(stem, "classic", seconds=14.5)), stems.values()))
        for name, (_, others) in cases.items():
            with self.subTest(name):
                notes = [frame for frame in readable.notes(self.root / f"{name}-classic.log") if frame["rate"] > 0]
                turns = [(lane, next(frames)["bar"]) for lane, frames in groupby(notes, lambda frame: frame["hand"]["lane"])]
                # It waits with the lead through a rest of one bar, and visits a real singer rather than a robot.
                self.assertEqual([lane for lane, _ in turns], [LEAD, others[-1], LEAD])
                self.assertAlmostEqual(turns[1][1], 2.58, delta=.1)
                self.assertTrue(4.5 < turns[2][1] < 5.5, turns)   # Back for the count, which starts at bar 6.
                for frame in notes:
                    self.keeps_off(frame)
                clicked = {frame["hand"]["clicked"] for frame in notes if 5.9 < frame["bar"] < 6.99}
                self.assertGreaterEqual(len(clicked), 4)
                # It really crosses over: there is a picture of it between the two windows, and no jump.
                tips = np.array([frame["hand"]["tip"] for frame in notes])
                self.assertLess(np.hypot(*np.diff(tips, axis=0).T).max(), WIDE / 4)

    def test_the_hand_clicks_the_words_that_land(self):
        self.open("pointer = on\n" + fixture.DRY)
        counts = {}
        for name, mic in (("silent", np.zeros(16*fixture.RATE, "f4")), ("sung", fixture.sung())):
            stem, _ = self.record(name, mic)
            self.film(stem, "classic")
            counts[name] = len({hand["clicked"] for frame in readable.notes(self.root / f"{name}-classic.log") for hand in [frame["hand"]] if hand})
        self.assertGreater(counts["sung"], counts["silent"] + 3)

    def test_a_theme_may_want_the_hand_and_name_a_place_worth_a_click(self):
        project = self.root / "project"
        theme = project / "themes/button"
        theme.mkdir(parents=True)
        for part in stage_show.PROJECT.iterdir():
            if part.name != "themes":
                (project / part.name).symlink_to(part)
        (project / "themes/classic").symlink_to(stage_show.PROJECT / "themes/classic")
        (theme / "theme.json").write_text('{"title": "Button", "about": "", "order": 99, "pointer": true}')
        (theme / "theme.gd").write_text('extends "res://themes/classic/theme.gd"\n\n'
                                        "func pointer_spot(_i):\n\treturn Vector2(400, 220) if stage.bar > 0.5 else null\n")
        self.open(fixture.DRY)
        stem, _ = self.record("button", np.zeros(16*fixture.RATE, "f4"))
        with patch("stage_show.PROJECT", project):
            self.film(stem, "button")
            notes = readable.notes(self.root / "button-button.log")
            self.film(stem, "button", pointer="off")
            refused = readable.notes(self.root / "button-buttonoff.log")
        self.assertFalse([frame for frame in refused if frame["hand"]])
        tips = [frame["hand"]["tip"] for frame in notes if frame["hand"]]
        self.assertGreater(max(math.dist(tip, (400, 220)) for tip in tips[:50]), 100)
        self.assertLess(max(math.dist(tip, (400, 220)) for tip in tips[150:]), 2)

    @by_theme
    def test_praise_and_cue_words_are_a_choice(self):
        self.open(fixture.DRY)

        def later(m):  # A longer wait, so that a theme has the time to say who is next.
            if m["t"] != "page":
                return m
            shift = lambda w: [w[0], w[1] + .7, w[2] + .7, *w[3:]]  # noqa: E731
            return dict(m, lines=[[role, list(map(shift, words)), row, at, until + .7, *more] for role, words, row, at, until, *more in m["lines"]])
        stem, _ = self.record("callouts", fixture.sung(), later)
        themes = {theme["name"]: theme.get("callouts", False) for theme in every_theme()}

        def words(theme, callouts):
            self.film(stem, theme, callouts)
            log = self.root / f"callouts-{theme}{callouts}.log"
            said = {text for line in log.read_text().splitlines() for text in json.loads(line)["said"]}
            return {text for text in said if re.search(r"[^\W\d]{2}", text) and text.casefold() not in ("parts", "test")}
        with ThreadPoolExecutor(WORKERS) as pool:
            jobs = {(theme, how): pool.submit(words, theme, how) for theme in themes for how in ("auto", "on", "off")}
            said = {key: job.result() for key, job in jobs.items()}
        for theme, talks in themes.items():
            with self.subTest(theme):
                self.assertEqual(said[theme, "off"], set())
                # Most themes keep quiet unless they are asked. What they write then is up to them.
                self.assertEqual(said[theme, "auto"], said[theme, "on"] if talks else set())
                if talks:
                    self.assertGreater(len(said[theme, "on"]), 1, said[theme, "on"])

    @by_theme
    def test_a_silent_window_still_wears_its_mics_color(self):
        """No words and no labels: the picture alone says whose window it is."""
        self.open(fixture.DRY)
        empty = lambda m: (dict(m, lines=[]) if m["t"] == "page" else dict(m, show=[0, 1, 2, 3]) if m["t"] == "panes" else m)  # noqa: E731
        stem, _ = self.record("empty", np.zeros(16*fixture.RATE, "f4"), empty)
        themes = [theme["name"] for theme in every_theme() if theme.get("color", True)]
        wanted = [tuple(int(color[k:k+2], 16) for k in (0, 2, 4)) for color in stage_show.COLORS]
        for theme, (film,) in self.films([stem], themes):
            picture = film[round(4 * stage_film.FPS)].astype(float)
            self.keep(f"{theme}-resting", film[round(4 * stage_film.FPS)])
            for lane, color in enumerate(wanted):
                y, x = lane // 2 * HIGH // 2, lane % 2 * WIDE // 2
                pane = picture[y:y+HIGH//2, x:x+WIDE//2].reshape(-1, 3)
                share = {n: float(np.mean(hue_apart(pane, other) < 20)) for n, other in enumerate(wanted)}
                with self.subTest(theme, mic=lane):
                    self.assertEqual(max(share, key=share.get), lane, share)
                    self.assertGreater(share[lane], .3, "Too little of the window wears the color")

    def test_singit_keeps_the_same_static_howl_logo_on_every_mic(self):
        if "singit" not in {theme["name"] for theme in every_theme()}:
            self.skipTest("Another shard draws Front page, live!")
        self.open(fixture.DRY)

        def four(m):
            # Use one header color here to compare the artwork independently of mic tint.
            if m["t"] == "song":
                return dict(m, colors=[m["colors"][LEAD]] * 4)
            return dict(m, show=[0, 1, 2, 3]) if m["t"] == "panes" else m

        stem, _ = self.record("mastheads", fixture.sung(), four)
        film = self.film(stem, "singit")
        start, end = stage_film.FPS, 4 * stage_film.FPS
        self.keep("singit-mastheads", film[start], film[end])
        self.assertGreater(changed(film, np.roll(film, 15, axis=0), 1, 4), .02)
        reference = None
        for i in range(4):
            with self.subTest(mic=i):
                # At 480x270 each window has 0.8 pixels per point. Stop before the wordmark.
                y, x = i // 2 * (HIGH // 2), i % 2 * (WIDE // 2)
                logo = film[start:end, y:y+17, x:x+25].astype("i2")
                red, green, blue = logo[0].transpose(2, 0, 1)
                self.assertGreater(((red > 150) & (red > blue + 40) & (red > green + 40)).sum(), 8, "Missing orange")
                self.assertGreater((logo[0].mean(axis=2) < 80).sum(), 15, "Missing ink")
                # The lower windows share JPEG chroma blocks with the scrolling posts above.
                # Compare luma inside the header to catch even a one-pixel bob.
                luma = logo[:, 1:] @ np.array([.299, .587, .114])
                if reference is None:
                    reference = luma[0]
                # The 135-pixel row offset changes JPEG block alignment between rows.
                self.assertLess(np.abs(luma[0] - reference).mean(), 10, "Different logo on this mic")
                self.assertLess(np.ptp(luma, axis=0).max(), 24)

    @by_theme
    def test_where_the_picture_has_no_mics_color_all_the_words_do(self):
        """Four windows of a film. Every word is in its mic's own color, and nearly white once it is sung.
        Two voices share each mic, and the colors that the record's voices have do not get in."""
        self.open(fixture.DRY)
        pages = {}

        def everybody(m):
            if m["t"] == "page":
                pages.setdefault("lines", m["lines"]) if m["lane"] == LEAD and m["lines"] else None
                return dict(m, lines=[[n % 2, *line[1:]] for n, line in enumerate(pages.get("lines", []))], rows=max(2, m["rows"]),
                            singers=[["Kanye West", 0x53b8cd, 0xbcf7ff], ["Kid Cudi", 0xdba34b, 0xffe8ad]])
            return dict(m, show=[0, 1, 2, 3]) if m["t"] == "panes" else m
        quiet = np.zeros(16*fixture.RATE, "f4")
        self.record("before", quiet, everybody)
        stem, _ = self.record("four-colors", quiet, everybody)
        empty, _ = self.record("no-words", quiet, lambda m: dict(everybody(m), lines=[]) if m["t"] == "page" else everybody(m))
        wanted = [tuple(int(color[k:k+2], 16) for k in (0, 2, 4)) for color in stage_show.COLORS]

        def ink(at, line, word):
            """The letters of one word: what is not the picture behind it, or a darker shade of that."""
            _, left, top, wide, _ = word
            box = np.s_[int(top + .25 * line["tall"]):int(top + .75 * line["tall"]) + 1, int(left):int(left + wide) + 1]
            seen = film[at][box]
            return seen[printed(seen, bare[at][box])].astype(float)
        for theme, (film, bare) in self.films([stem, empty], [theme["name"] for theme in every_theme() if theme["name"] in stage_footage.themes()]):
            notes = readable.notes(self.root / f"{stem.name}-{theme}.log")
            to_come, sung = {}, {}
            for at in range(round(1.5 * stage_film.FPS), round(4.8 * stage_film.FPS), 6):
                for line in notes[at]["lines"]:
                    if line["alpha"] < .8:
                        continue
                    for word in line["words"]:
                        start, left, _, wide, row = word
                        if start > line["bar"] + .1:
                            to_come.setdefault(line["lane"], []).append(ink(at, line, word))
                        elif line["light"][row] > left + wide + 1 and line["bar"] > start + .25:
                            sung.setdefault(line["lane"], []).append(ink(at, line, word))
            self.keep(f"{theme}-four-colors", film[round(2 * stage_film.FPS)], film[round(4 * stage_film.FPS)])
            for lane, color in enumerate(wanted):
                with self.subTest(theme, mic=lane):
                    before, after = (np.concatenate(found[lane]) for found in (to_come, sung))
                    self.assertGreater(min(len(before), len(after)), 400, "There is hardly a letter to see")
                    near = {n: float((hue_apart(before, other) < 24).mean()) for n, other in enumerate(wanted)}
                    self.assertEqual(max(near, key=near.get), lane, near)
                    self.assertGreater(near[lane], .55, "A word to come is not in the mic's color")
                    color_in = [float((np.ptp(letters, axis=1) / letters.max(axis=1)).mean()) for letters in (before, after)]
                    self.assertGreater(color_in[0], .42, "A word to come has too little of the mic's color")
                    self.assertGreater(color_in[0] - color_in[1], .2, "A sung word looks like one that is still to come")

    def test_the_laserdisc_has_the_discs_own_letters_and_a_switch_for_the_petals(self):
        """One mic: the letters are white with a black edge until the light reaches them, and in the mic's color from then on."""
        self.open(fixture.DRY)
        sung, _ = self.record("disc", fixture.sung())
        calm, _ = self.record("disc-calm", fixture.sung(), lambda m: dict(m, extra=False) if m["t"] == "theme" else m)
        bare, _ = self.record("disc-bare", fixture.sung(), lambda m: dict(m, lines=[]) if m["t"] == "page" else dict(m, extra=False) if m["t"] == "theme" else m)
        with ThreadPoolExecutor(WORKERS) as pool:
            with_petals, film, empty = pool.map(lambda stem: self.film(stem, "laserdisc"), (sung, calm, bare))
        self.keep("laserdisc-letters", film[round(3.5 * stage_film.FPS)], with_petals[round(3.5 * stage_film.FPS)])
        notes = readable.notes(self.root / f"{calm.name}-laserdisc.log")
        to_come, wiped, edges = [], [], []
        for at in range(round(2.4 * stage_film.FPS), round(4.6 * stage_film.FPS), 4):
            for line in notes[at]["lines"]:
                for start, left, top, wide, row in line["words"]:
                    box = np.s_[int(top + .2 * line["tall"]):int(top + .8 * line["tall"]) + 1, int(left):int(left + wide) + 1]
                    seen = film[at][box]
                    letters = printed(seen, empty[at][box])
                    light = line["light"][row]
                    if light > left + wide + 1 and letters.any():
                        wiped.append(seen[letters])
                    elif light < left - 1 and letters.any():
                        to_come.append(seen[letters])
                        edges.append(seen.max(axis=-1).min() < 40)
        before, after = (np.concatenate(found).astype(float) for found in (to_come, wiped))
        self.assertGreater(min(len(before), len(after)), 200)
        inside = lambda ink: ink[ink.max(axis=1) > 190]  # noqa: E731
        color = tuple(int(stage_show.COLORS[LEAD][k:k+2], 16) for k in (0, 2, 4))
        self.assertLess(float(np.median(np.ptp(inside(before), axis=1))), 25, "A word to come is not white")
        self.assertGreater(float((hue_apart(inside(after), color) < 14).mean()), .75, "A sung word is not in the mic's color")
        self.assertGreater(float(np.mean(edges)), .9, "There is no black edge")
        # The petals fly from the words. With the switch off there are none, and nothing else has changed.
        self.assertGreater(changed(with_petals, film, *BURST), .004, "No petals")
        self.assertLess(changed(with_petals, film, 0, 1), .001, "The switch changes more than the petals")

    def test_the_laserdisc_gravity_blast_reacts_to_bass_and_stays_calm_in_silence(self):
        """Gravity Blast stays calm in silence, warps the video fabric into spherical shockwaves on bass hits, and is off by default."""
        self.open(fixture.DRY)
        stem, _ = self.record("disc-blast", fixture.sung(), lambda m: dict(m, extra=False) if m["t"] == "theme" else m)
        # Inject realistic bass hits into the recorded feed after 1.2s while keeping the first second quiet.
        raw_feed = bytearray(stem.with_suffix(".feed").read_bytes())
        frame_size = stage_film.FRAME
        count = len(raw_feed) // frame_size
        import struct
        for n in range(count):
            t = n / stage_film.FPS
            if t < 1.2:
                bass, mid, treb, all_e = 0.0, 0.0, 0.0, 0.0
            else:
                phase = (t - 1.2) % 0.50
                bass = 0.92 * math.exp(-phase * 10.0) if phase < 0.25 else 0.14
                mid = 0.40
                treb = 0.35
                all_e = bass
            struct.pack_into("<4f", raw_feed, n * frame_size + 56, bass, mid, treb, all_e)
        stem.with_suffix(".feed").write_bytes(raw_feed)

        def render(item):
            label, fx_arg = item
            out = self.root / f"{stem.name}-{label}.avi"
            stage_film.draw(stem, out, (WIDE, HIGH), "laserdisc", SECONDS, theme_fx=fx_arg)
            return label, frames(out)

        with ThreadPoolExecutor(WORKERS) as pool:
            rendered = dict(pool.map(render, (("base", ""), ("blast", "blast"))))

        base, blasted = rendered["base"], rendered["blast"]
        self.keep("laserdisc-gravity-blast", base[round(2.5 * stage_film.FPS)], blasted[round(2.5 * stage_film.FPS)])
        self.assertLess(changed(blasted, base, 0.0, 1.0), 0.002, "Gravity Blast should stay calm in silence")
        self.assertGreater(changed(blasted, base, 1.2, 4.6), 0.025, "Gravity Blast should visibly warp video on bass")

    def test_the_commercial_the_crowd_and_every_effect_change_the_picture(self):
        self.open(fixture.DRY)
        plain, _ = self.record("plain", fixture.sung())
        settings = {"homer": "  look = homer\n", **{key: f"  fx = {key}\n" for key in stage_effects.NAMES},
                    "crowd": 'crowd "Hey! . Hey! ." every 1 bar\n'}
        stems = {}
        for name, text in settings.items():
            self.load(self.save(fixture.DRY + text)[0])
            stems[name], _ = self.record(name, fixture.sung())
        with ThreadPoolExecutor(WORKERS) as pool:
            jobs = {name: pool.submit(self.film, stem, "classic") for name, stem in dict(stems, plain=plain).items()}
            films = {name: job.result() for name, job in jobs.items()}
        at = round(3.5 * stage_film.FPS)
        for name in settings:
            with self.subTest(name):
                self.keep("with-" + name, films["plain"][at], films[name][at])
                self.assertGreater(changed(films[name], films["plain"], *BURST), .01)


@alone
@unittest.skipUnless(stage_show.godot(), "scripts/install-godot has not run")
class Live(Singing):
    def test_the_stage_fills_the_window_feeds_the_previews_and_survives_a_crash(self):
        desk = self.open(fixture.DRY)
        show = desk.stage_show
        desk.stage.resize(960, 540)
        desk.show_stage()
        room = Room(desk, None)
        self.addCleanup(show.stop)
        self.assertEqual(show.scene(), "classic")
        show.start()
        # Software Vulkan compiles its pipelines on the CPU.
        self.assertTrue(room.run(60, lambda: show.live), show.status + getattr(show, "log", ""))
        self.assertEqual(desk.stage.views.get_visible_child_name(), "game")
        for i in range(4):
            desk.audio.call("live", i, int(i == LEAD))
        room.play()
        self.assertTrue(room.run(20, lambda: show.preview_frame > 5), show.stats)
        self.assertTrue(desk.playing if hasattr(desk, "playing") else True)
        # One mic sings, so it has the whole screen, and its small picture in the dock is that screen.
        self.assertEqual([i for i in range(4) if show.rects[i]], [LEAD])
        pid = show.process.pid
        os.kill(pid, signal.SIGKILL)
        self.assertTrue(room.run(10, lambda: desk.stage.views.get_visible_child_name() == "plain"))
        self.assertTrue(room.run(60, lambda: show.live and show.process.pid != pid), show.status)
        self.assertEqual(desk.stage.views.get_visible_child_name(), "game")
        show.choose(stage_show.PLAIN)
        self.assertTrue(room.run(10, lambda: show.process is None or show.process.poll() is not None))
        self.assertEqual(desk.stage.views.get_visible_child_name(), "plain")

    def test_a_film_runs_live_and_no_decoder_outlives_the_stage(self):
        filmed = [theme["name"] for theme in stage_effects.theme_info() if theme["name"] in stage_footage.themes()]
        desk = self.open(fixture.DRY)
        show = desk.stage_show
        desk.stage.resize(960, 540)
        desk.show_stage()
        room = Room(desk, None)
        self.addCleanup(show.stop)
        show.session["stage_theme"] = filmed[0]
        show.start()

        def decoders(parent=None):
            """The ffmpeg processes of this film folder, or only the ones that the stage has started."""
            found = []
            for entry in Path("/proc").glob("[0-9]*"):
                try:
                    words = (entry / "cmdline").read_bytes().decode(errors="replace")
                    above = int((entry / "stat").read_text().rsplit(")", 1)[1].split()[1])
                except (OSError, ValueError):
                    continue
                if os.environ["KARAOKE_FILM_FOLDER"] in words and "pipe:1" in words and parent in (None, above):
                    found.append(int(entry.name))
            return found
        before = set(decoders())
        self.assertTrue(room.run(60, lambda: show.live), show.status + getattr(show, "log", ""))
        room.play()
        self.assertTrue(room.run(20, lambda: show.preview_frame > 5 and decoders(show.process.pid)), show.stats)

        def picture():
            seen = show.preview_frame
            self.assertTrue(room.run(10, lambda: show.preview_frame > seen + 2), show.stats)
            return np.array(np.frombuffer(show.pixels.get_data(), "u1"))
        first = picture()
        room.run(1.5)
        self.assertGreater(float((np.abs(first.astype("i2") - picture()) > 24).mean()), .02, "The film stands still")
        ours = set(decoders()) - before
        show.choose(filmed[1])   # Another film takes over, and the first one's decoder goes.
        self.assertTrue(room.run(20, lambda: decoders(show.process.pid) and not ours & set(decoders())))
        ours = set(decoders()) - before
        os.kill(show.process.pid, signal.SIGKILL)
        self.assertTrue(room.run(15, lambda: not ours & set(decoders())), "A decoder outlived the stage")
        show.choose(stage_show.PLAIN)
        self.assertTrue(room.run(15, lambda: not set(decoders()) - before))


class Scripts(unittest.TestCase):
    @unittest.skipUnless(stage_show.godot(), "scripts/install-godot has not run")
    def test_kitten_motion_and_diamond_collisions(self):
        done = subprocess.run([str(stage_show.godot()), "--headless", "--path", str(stage_show.PROJECT), "-s", "tests/kittens.gd"],
                              capture_output=True, text=True, timeout=15)
        self.assertIn("Kitten motion passed", done.stdout, done.stdout + done.stderr)

    @unittest.skipUnless(stage_show.godot(), "scripts/install-godot has not run")
    def test_every_script_and_shader_compiles(self):
        done = subprocess.run([str(stage_show.godot()), "--headless", "--path", str(stage_show.PROJECT), "-s", "tests/compile.gd"],
                              capture_output=True, text=True, timeout=120)
        self.assertRegex(done.stdout, r"scripts \d+ broken 0", done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
