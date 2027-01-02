"""The singers' game screen, up to the picture itself: what an .oke asks for, whose window shows,
what the crowd shouts, the switches on the desk, and which sung words count."""
import ctypes as C
import json
import math
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import crowd
import oke
import stage_effects
from audio import FP
from oke_playback import MicCues
from stage_pages import Line, Windows
import test_word_effects as fixture
import stage_panel  # After the desk has chosen its GTK.

RATE, BLOCK = fixture.RATE, 240
LEAD = 3  # "A leads" is the blue mic.
ALL_OFF = {f"fx.{name}": 0 for name in stage_effects.NAMES}


class Mark(C.Structure):
    _fields_ = [("id", C.c_int64), ("bar", C.c_double), ("lane", C.c_int32), ("kind", C.c_int32), ("grade", C.c_int32),
                ("late", C.c_float), ("share", C.c_float), ("streak", C.c_uint32)]


SANG, TUNED, HELD, FINISHED = range(4)


class Markup(fixture.WordRecording):
    def events(self, text):
        return self.compile(text)[0].get("micCues", [])

    def test_arrangement_can_open_the_diamond_fountain(self):
        events = self.events("theme = kittens\ntheme_extra = on\n" + fixture.DRY)
        self.assertEqual([(e["mic"], e["values"]["theme_extra"]) for e in events if "theme_extra" in e["values"]], [(0, "on")])
        with self.assertRaisesRegex(ValueError, "choose on, off"):
            self.events("theme_extra = kittens\n" + fixture.DRY)

    def test_arrangement_can_select_optional_theme_effects(self):
        events = self.events("theme = laserdisc\ntheme_fx = blast\n" + fixture.DRY)
        self.assertEqual([(e["mic"], e["values"]["theme_fx"]) for e in events if "theme_fx" in e["values"]], [(0, ["blast"])])
        off_events = self.events("theme = laserdisc\ntheme_fx = off\n" + fixture.DRY)
        self.assertEqual([(e["mic"], e["values"]["theme_fx"]) for e in off_events if "theme_fx" in e["values"]], [(0, [])])
        with self.assertRaisesRegex(ValueError, "choose off or one or more of"):
            self.events("theme_fx = nonexistent_warp\n" + fixture.DRY)

    def test_settings_for_the_whole_song_reach_every_mic_and_a_part_may_differ(self):
        text = ("theme = fighter\npanes = 2\ncallouts = off\npointer = on\nfx = shake 30%\nhits = off\n" + fixture.DRY +
                "  hits = on\n  at bar 3\n    theme = classic\n    fx = echo + pixel 20%\n    look = homer\n    window = off\n"
                "B sings DuetFixture.nate\n  fx.glitch = 25%\n")
        events = self.events(text)
        first = {e["mic"]: e["values"] for e in events if e["time"] == 0}
        self.assertEqual({k: first[0][k] for k in ("theme", "panes", "callouts", "pointer", "fx.hits")},
                         dict(theme="fighter", panes="2", callouts="off", pointer="on", **{"fx.hits": 100}))
        self.assertEqual({k: v for k, v in first[0].items() if k in ALL_OFF}, {**ALL_OFF, "fx.shake": 30})
        self.assertEqual({k: v for k, v in first[1].items() if k.startswith("fx.")},
                         {**ALL_OFF, "fx.shake": 30, "fx.glitch": 25, "fx.hits": 0})
        self.assertNotIn("theme", first[1])
        later, = [e for e in events if e["time"]]
        self.assertEqual((later["time"], later["values"]), (4., {
            **ALL_OFF, "theme": "classic", "fx.echo": 100, "fx.pixel": 20, "look": "homer", "fx.window": 0}))

    def test_effects_on_words_go_to_the_screen_and_never_to_the_audio_engine(self):
        text = fixture.DRY + '  on "name"\n    fx.glitch = 0% -> 100%\n    fx.big = on\n    reverb = 30%\n  on "never"\n    fx = burst\n'
        cues = MicCues(self.open(text), self.events(text))
        seen = [(round(a, 2), round(b, 2), values) for a, b, values in cues.looks[LEAD]]
        self.assertEqual(seen, [(2.95, 3.45, {"fx.glitch": [0., 100.], "fx.big": 100}), (5.75, 6.45, {**ALL_OFF, "fx.burst": 100})])
        self.assertFalse([key for _, _, values in cues.words[LEAD] for key in values if stage_effects.owns(key)])
        self.assertTrue(cues)

    def test_a_crowd_line_is_laid_on_the_recordings_own_bars(self):
        text = fixture.DRY + ('crowd "Hey! . Hey! ." every 1 bar\n  during = bars 2..3, 6..6\n'
                              'crowd "Louder! . . ." every 2 beats\n  during = bars 5..5\n')
        calls = [e["crowd"] for e in self.events(text) if "crowd" in e]
        self.assertEqual([[(w, round(a, 2)) for w, a, _ in call] for call in calls],
                         [[("Hey!", 2.), ("Hey!", 3.)], [("Hey!", 4.), ("Hey!", 5.)], [("Louder!", 8.)], [("Louder!", 9.)],
                          [("Hey!", 10.), ("Hey!", 11.)]])

    def test_mistakes_name_the_line_and_the_choices(self):
        for line, message in (("theme = disco", "Line 1: .*choose .*classic.*fighter"), ("fx = wobble", "Line 1: .*big . burst"),
                              ("fx = shake 130%", "Line 1: .*0% to 100%"), ("panes = 5", "Line 1: .*auto, 1, 2, 3, 4"), ("callouts = loud", "Line 1: .*auto, on, off"),
                              ("pointer = big", "Line 1: .*auto, on, off"),
                              ('crowd "Hey"  every bar', "Line 1: Expected crowd"), ('crowd chants "No such chant"', "Line 1: No chant named"),
                              ('crowd "Hey"\n  during = bars 9..4', "Line 2: A range ends"),
                              ('crowd "Hey"\n  during = bars 300..301', "Line 1: The recording ends"),
                              ("theme = classic\ntheme = fighter", "Line 2: .*one theme")):
            with self.subTest(line), self.assertRaisesRegex(ValueError, message):
                self.events(line + "\n" + fixture.DRY)
        with self.assertRaisesRegex(ValueError, "theme can't change on one word"):
            self.events(fixture.DRY + '  on "name"\n    theme = classic\n')


class Screen(unittest.TestCase):
    def line(self, *spans):
        return Line(0, tuple(("la", a, b, n, ()) for n, (a, b) in enumerate(spans)))

    def test_windows_follow_whoever_sings_about_now(self):
        lines = {0: [self.line((0, 1)), self.line((30, 31))], 1: [self.line((6, 7))], 3: [self.line((16, 40))]}
        windows = Windows()
        pick = lambda now, mode="auto": windows.choose(mode, [0, 1, 3], [0, 1, 2, 3], lines, now)  # noqa: E731
        self.assertEqual(pick(0), [0, 1])
        self.assertEqual(pick(2), [0, 1])
        self.assertEqual(pick(4), [1])           # Red is away until bar 30.
        self.assertEqual(pick(8), [1, 3])        # Blue's window opens eight bars early.
        self.assertEqual(pick(12), [3])          # One singer has the whole screen.
        self.assertEqual(pick(23), [0, 3])
        self.assertEqual(pick(50), [0, 3])       # After the last word the picture stays.

    def test_a_number_of_windows_is_kept_and_trading_lines_does_not_swap_places(self):
        lines = {i: [self.line((n + i / 2, n + i / 2 + .4)) for n in range(0, 40, 2)] for i in range(2)}
        lines |= {i: [self.line((30 * i, 30 * i + 1))] for i in (2, 3)}
        for count in range(2, 5):
            windows = Windows()
            shown = [windows.choose(str(count), [0, 1, 2, 3], [0, 1, 2, 3], lines, n / 8)[:] for n in range(160)]
            self.assertEqual({len(row) for row in shown}, {count})
            self.assertLessEqual(sum(a != b for a, b in zip(shown, shown[1:])), 1)
        # One window can't hold two singers who trade lines, so both have one.
        windows = Windows()
        self.assertEqual({tuple(windows.choose("1", [0, 1], [0, 1], lines, n / 8)) for n in range(160)}, {(0, 1)})
        # Three windows for one singer: the others are other mics that may show.
        self.assertEqual(Windows().choose("3", [2], [0, 1, 2], {2: lines[2]}, 0), [0, 1, 2])

    def test_nobody_is_due_without_words_whatever_the_number_says(self):
        lines = {0: [self.line((0, 40))], 2: [self.line((20, 21))]}
        windows = Windows()
        shown = {n / 8: windows.choose("1", [0, 2], range(4), lines, n / 8)[:] for n in range(240)}
        self.assertEqual(shown[10.], [0])
        # The first singer is in the middle of a long line, so the second window waits, but not too long.
        self.assertEqual(min(at for at, row in shown.items() if 2 in row), 17.5)
        # Nobody needs its room afterwards, so it closes when a line ends or after a while.
        self.assertEqual((shown[25.], shown[29.75]), ([0, 2], [0]))

    def test_windows_do_not_change_places_in_the_middle_of_a_line(self):
        lines = {0: [self.line((n, n + .75)) for n in range(0, 12, 1)], 1: [self.line((9.4, 10))]}
        windows = Windows()
        turned = [n / 16 for n in range(1, 160) if windows.shown[:] != windows.choose("auto", [0, 1], [0, 1], lines, n / 16)][1:]
        self.assertEqual(turned, [1.75])  # Wanted from bar 1.4 on, and free after the line that ends at 1.75.
        # Somebody who jumps in the song sees the right windows at once.
        self.assertEqual(windows.choose("auto", [0, 1], [0, 1], lines, .5), [0, 1])

    def desk(self, **session):
        return SimpleNamespace(session=session, save=lambda: None, chant_choice=SimpleNamespace(library_entries=lambda: []))

    def test_a_picked_call_starts_on_the_next_bar(self):
        room = crowd.Crowd(self.desk())
        room.pick("ho-hey")
        lines = room.lines(10.3, [])
        self.assertEqual([(w, a) for w, a, _ in lines[0]], [("Ho!", 11), ("Hey!", 11.5)])
        self.assertEqual([line[0][1] for line in lines], [11, 12, 13, 14])
        room.set_bars(4)
        self.assertEqual([line[0][1] for line in room.lines(20.5, [])], [21])
        self.assertEqual([line[0][1] for line in room.lines(21.5, [])], [21, 25])

    def test_a_long_call_comes_in_pieces_that_fill_the_screen(self):
        def cut(text, rests=()):
            words, at = [], 0.
            for n, word in enumerate(text.split()):
                at += .5 * (n in rests)
                words.append((word, at, at + .2))
                at += .25
            pieces = crowd.shouts(words)
            self.assertEqual([(a, b) for piece in pieces for _, a, b in piece], [(a, b) for _, a, b in words])  # Nothing is lost or moved.
            return [" ".join(word for word, *_ in piece) for piece in pieces]
        self.assertEqual(cut("Hey! Ho! Let's go!"), ["Hey!", "Ho!", "Let's go!"])
        self.assertEqual(cut("Put your hands up in the air"), ["Put your hands", "up in the air"])
        self.assertEqual(cut("one two three four", rests=[1]), ["one", "two three four"])
        self.assertEqual(cut("Extraordinarily"), ["Extraordinarily"])
        self.assertEqual(cut('Olé, "olé" (olé!)'), ["Olé olé olé!"])
        # A word that would be gone in a blink stays with its neighbours.
        self.assertEqual([len(piece) for piece in crowd.shouts([("I'm", 0, .05), ("hustlin", .06, .3), ("hustlin", .32, .6)])], [3])
        self.assertEqual(crowd.shouts([]), [])
        for key in [row[0] for row in crowd.CALLS]:
            words, _ = crowd.pattern(key)
            for piece in crowd.shouts([(w, a / 4, b / 4) for w, a, b in words]):
                self.assertLessEqual(sum(len(w) + 1 for w, *_ in piece), 21, key)

    def test_one_shout_ends_by_itself_and_is_not_remembered_as_a_choice(self):
        desk = self.desk()
        room = crowd.Crowd(desk)
        room.pick("noise")
        room.pick(room.SONG)
        room.shout()
        self.assertEqual(desk.session["crowd"]["choice"], room.SONG)
        self.assertEqual([len(room.lines(at, [])) for at in (4.2, 6., 6.9)], [1, 1, 1])
        room.lines(7.1, [])
        self.assertEqual(room.choice, room.SONG)
        written = [[("Hey!", 30., 30.2)], [("Hey!", 60., 60.2)]]
        self.assertEqual(room.lines(27., written), written[:1])
        self.assertEqual(room.message(27., written), dict(t="crowd", calls=[[["Hey!", 30., 30.2]]]))
        room.pick(room.OFF)
        self.assertEqual(room.lines(27., written), [])

    def test_every_call_and_library_chant_has_words_inside_its_pass(self):
        for key in [row[0] for row in crowd.CALLS]:
            words, beats = crowd.pattern(key)
            self.assertTrue(words and all(0 <= a < b for _, a, b in words) and words[-1][1] < beats, key)
        # Sparse crowd calls (e.g., one word every 2 beats) stay snappy (~1 beat max) instead of lingering across beats.
        sparse = crowd.slots(". SHAMEKA! KEISHA! TARA!", 8)
        self.assertTrue(all(b - a <= 1.0 for _, a, b in sparse))
        entry = dict(id="x", label="X", sourceBpm=120., fillLines=[10., 12., 14.], naturalBars=2, start=9.75, end=13.,
                     words=[["Go", 9.75, 10.], ["to", 10., 10.4], ["the", 11., 11.4], ["window", 12., 13.]])
        words, beats = crowd.from_library(entry)
        self.assertEqual(beats, 8)
        # Its pickup comes around at the end of the pass.
        self.assertEqual([(w, a) for w, a, _ in words], [("to", 0), ("the", 2), ("window", 4), ("Go", 7.5)])

    def test_saved_effects_that_make_no_sense_are_at_rest(self):
        saved = {"fx.shake": "loud", "fx.big": math.nan, "fx.echo": 400, "fx.pixel": True, "look": "bart", "fx.window": 0}
        # Only a song can hide a mic or pick its commercial, so neither may stay behind from the last time.
        self.assertEqual(stage_effects.strip_values({**saved, "look": "homer"}), {**stage_effects.REST, "fx.echo": 100})


class Singing(fixture.WordRecording):
    """The desk plays the song while one mic sings."""

    def rehearse(self, text=fixture.DRY):
        desk = self.open(text)
        desk.audio.call("stage_open", None)
        self.said = []
        desk.stage_show.connect(lambda raw: self.said.append(json.loads(raw)))
        desk.tick()
        fixture.native.BuiltDesk.wait_for(self, lambda: (desk.tick(), not desk.stage_show.studies.jobs)[1])
        desk.tick()
        return desk

    def sing(self, mic, start=0., seconds=12., lane=LEAD, beside=None):
        """`beside` is another mic, as (lane, what it hears)."""
        mics = {lane: mic, **dict([beside] if beside else [])}
        desk = self.desk
        for i in range(4):
            desk.audio.call("live", i, int(i in mics))
        desk.seek_to(start)
        desk.tick()
        desk.audio.call("transport", 0, 1)
        room, found, out = (Mark * 64)(), [], np.zeros((2, BLOCK), "f4")
        for n in range(round(seconds * RATE / BLOCK)):
            if n % 7 == 0:
                desk.tick()
            at = round((desk.backing["start"] + desk.elapsed()) * RATE)
            inputs, blocks = (FP * 4)(), {i: np.zeros(BLOCK, "f4") for i in mics}
            for i, block in blocks.items():
                heard = mics[i][at:at+BLOCK]
                block[:len(heard)] = heard
                inputs[i] = block.ctypes.data_as(FP)
            desk.audio.call("render", inputs, *(x.ctypes.data_as(FP) for x in out), BLOCK)
            desk.audio.call("stage_pump")
            found += [(m.kind, m.grade, round(m.late, 3), m.streak, m.lane) for m in room[:desk.audio.call("stage_marks", room, 64)]]
        desk.audio.call("transport", 0, 0)
        return found


class Menu(Singing):
    def test_every_theme_is_one_click_away_on_a_small_screen(self):
        desk = self.open(fixture.DRY)
        menu, show = desk.screen_menu, desk.stage_show
        names = [theme["name"] for theme in stage_effects.theme_info()]
        self.assertGreaterEqual(len(names), 29)
        _, size = menu.get_child().get_preferred_size()
        self.assertLess(size.height, 560)
        self.assertLess(size.width, 900)
        # The chosen theme is blue, like every switch of the screen that is on.
        look = {k: b.get_style_context().get_background_color(b.get_state_flags()) for k, b in menu.themes.items()}
        self.assertEqual([k for k, color in look.items() if color.blue > .8 and color.alpha == 1], [show.theme])
        with patch.object(show, "start"):
            for name in names:
                menu.themes[name].clicked()
                self.assertEqual((show.theme, [k for k, b in menu.themes.items() if b.get_active()]), (name, [name]))
        places = {(b.get_parent().child_get_property(b, "left-attach"), b.get_parent().child_get_property(b, "top-attach"))
                  for b in menu.themes.values()}
        self.assertEqual(len(places), len(menu.themes))

    def test_the_theme_menu_has_room_for_many_more(self):
        desk = self.open(fixture.DRY)
        for many in (len(desk.stage_show.themes), 47, 60, 80):
            made_up = [dict(name=f"made-up-{n}", title="The far side of the wall") for n in range(many)]
            with self.subTest(themes=many), patch.object(desk.stage_show, "themes", made_up):
                menu = stage_panel.ScreenMenu(desk, desk.look_button)
                _, size = menu.get_child().get_preferred_size()
                self.assertLess(size.height, 560)
                self.assertLess(size.width, 900)
                self.assertEqual(len(menu.themes), many + 2)
                menu.destroy()


class Performance(Singing):
    def test_the_words_land_when_they_are_sung_and_nothing_is_said_when_they_are_not(self):
        self.rehearse()
        marks = self.sing(fixture.sung())
        self.assertEqual({lane for *_, lane in marks}, {LEAD})
        sang = [m for m in marks if m[0] == SANG]
        self.assertEqual(len({m[3] for m in sang}), len(fixture.WORDS), marks)
        self.assertGreaterEqual(sum(m[1] == 3 for m in sang), len(fixture.WORDS) - 1, marks)
        # Praise for a finished line comes with the lines that are on the screen.
        lines = [line for line in self.desk.stage_show.pages[LEAD].lines if line.words[-1][1] < 6]
        self.assertEqual([m[1] for m in marks if m[0] == FINISHED], [3] * len(lines))
        self.assertGreaterEqual(sum(m[0] == TUNED for m in marks), 6, marks)
        # Going back to the top brings every word back, and the streak goes on.
        again = [m[3] for m in self.sing(fixture.sung()) if m[0] == SANG]
        self.assertEqual(again, [n + len(fixture.WORDS) for n in range(1, len(fixture.WORDS) + 1)])
        self.assertEqual(self.sing(np.zeros(16*RATE, "f4")), [])
        # Room noise well under a voice is not singing either.
        self.assertEqual(self.sing(np.random.default_rng(1).normal(0, .001, 16*RATE).astype("f4")), [])

    def test_a_steady_hum_is_not_the_words_and_another_octave_is_the_same_tune(self):
        self.rehearse()
        hum = (.3*np.sin(2*np.pi*fixture.hz(62.4)*np.arange(16*RATE)/RATE)).astype("f4")
        self.assertLessEqual(sum(m[0] == SANG for m in self.sing(hum)), 1)
        low = fixture.sung([(w, a, b, p - 12) for w, a, b, p in fixture.WORDS])
        self.assertGreaterEqual(sum(m[0] == TUNED for m in self.sing(low)), 6)
        sour = self.sing(fixture.sung([(w, a, b, p + 3.5) for w, a, b, p in fixture.WORDS]))
        self.assertEqual(sum(m[0] == TUNED for m in sour), 0)
        self.assertEqual(len([m for m in sour if m[0] == SANG]), len(fixture.WORDS))  # Still in time, so still praised.

    def test_a_voice_that_does_not_follow_the_words_soon_earns_nothing(self):
        self.rehearse()
        # Always near a word and never on one, now early and now late.
        astray = fixture.sung([(w, a + off, b + off, p + 3.5) for (w, a, b, p), off in zip(fixture.WORDS, (.15, -.15) * 4)])
        times = [sum(m[0] == SANG for m in self.sing(astray)) for _ in range(3)]
        self.assertLessEqual(sum(times), 2, times)
        # Whoever finds the words again is praised again, within a line or so.
        self.assertGreaterEqual(sum(m[0] == SANG for m in self.sing(fixture.sung())), 4)
        self.assertGreaterEqual(sum(m[0] == SANG for m in self.sing(fixture.sung())), 7)

    def test_a_mic_that_only_overhears_a_singer_earns_nothing(self):
        desk = self.rehearse()
        empty, page = 0, desk.stage_show.pages[LEAD]
        page.index = empty  # The same words are expected at a mic that nobody holds.
        page.judge()
        page.index = LEAD
        marks = self.sing(fixture.sung(), beside=(empty, .1 * fixture.sung()))
        landed = [sum(m[0] == SANG and m[4] == lane for m in marks) for lane in (LEAD, empty)]
        self.assertEqual(landed, [len(fixture.WORDS), 0])
        # Two who sing the same words are both heard, also when one of them is quieter.
        page.index = empty
        page.judge()
        page.index = LEAD
        marks = self.sing(fixture.sung(), beside=(empty, .4 * fixture.sung()))
        landed = [sum(m[0] == SANG and m[4] == lane for m in marks) for lane in (LEAD, empty)]
        self.assertEqual(landed, [len(fixture.WORDS)] * 2)

    def test_a_singer_who_is_always_a_little_late_is_not_marked_down(self):
        self.rehearse()
        late = np.roll(fixture.sung(), round(.07*RATE))
        sang = [m for m in self.sing(late) if m[0] == SANG]
        self.assertEqual(len({m[3] for m in sang}), len(fixture.WORDS))
        self.assertTrue(all(m[1] >= 2 for m in sang[-3:]), sang)

    def test_the_stage_is_told_who_leads(self):
        """For the hand: A leads, B sings along, and the free mics are robots. Without an .oke only the voices tell."""
        desk = self.rehearse(fixture.DRY.replace("pink", "nate") + "B sings DuetFixture.pink\n")
        ranks = [m["ranks"] for m in self.said if m["t"] == "lead"][-1]
        self.assertEqual(ranks, [1, 2, 2, 0])
        for voice, rank in ((0, 1), (1, 2)):
            desk.strips[1]["voice"] = voice
            self.assertEqual(desk.stage_show.rank(1, dict(title="From the library")), rank)

    def test_the_screen_is_told_the_words_the_windows_and_the_songs_wishes(self):
        desk = self.rehearse("theme = casino\npanes = 4\ncallouts = off\npointer = on\n" + fixture.DRY + '  on "name"\n    fx = shake\n'
                             'crowd "Hey! . . ." every 1 bar\n  during = bars 2..2\n')
        def last(kind, **match):
            return [m for m in self.said if m["t"] == kind and all(m.get(k) == v for k, v in match.items())][-1]
        page = last("page", lane=LEAD)
        lines = [words for _, words, *_ in page["lines"]]
        self.assertEqual([w[0] for words in lines for w in words][:len(fixture.WORDS)], [w for w, *_ in fixture.WORDS])
        self.assertGreater(min(map(len, lines)), 1)
        # Every line has a row of its own from bars before its first word until after its last.
        for _, words, row, at, until, *_ in page["lines"]:
            self.assertTrue(0 <= row < page["rows"] and at <= words[0][1] - 1 and until > words[-1][2] or at <= 0, page)
        # Two seconds to a bar, and the recording's own attack within a few milliseconds of the sheet's.
        for (_, a, *_), heard in zip(fixture.WORDS, [w for words in lines for w in words]):
            self.assertAlmostEqual(heard[1], a / 2, delta=.02)
        self.assertEqual([last("theme")[k] for k in ("name", "callouts", "pointer")] + last("panes")["show"], ["casino", "off", "on", 0, 1, 2, 3])
        self.assertEqual(last("lead")["ranks"], [2, 2, 2, 0])
        self.assertEqual(last("song")["title"], "Parts")
        span = last("fx", lane=LEAD)["spans"][0]
        self.assertAlmostEqual(span[0], 2.95 / 2, places=2)
        self.assertEqual(span[2]["shake"], 100)
        self.assertEqual([[w for w, *_ in words] for words in last("crowd")["calls"][:1]], [["Hey!"]])
        # A hand on the control wins until the next cue, and the song's wish ends with the song.
        show = desk.stage_show
        buttons = {name: desk.screen_menu.choices["pointer", name] for name in stage_effects.POINTER}
        desk.screen_menu.sync()
        self.assertEqual([name for name, button in buttons.items() if button.get_active()], ["on"])
        buttons["off"].clicked()
        self.assertIn("stage.pointer.off", desk.midi_map.maps.controls)
        desk.tick()
        self.assertEqual((last("theme")["callouts"], last("theme")["pointer"]), ("off", "off"))
        show.write_choice("pointer", "on")
        show.choose("fighter")
        self.assertEqual(show.scene(), "fighter")
        show.write_choice("theme", "casino")
        show.set_follow(False)
        self.assertEqual((show.scene(), show.panes), ("fighter", "auto"))
        show.set_follow(True)
        self.assertEqual((show.scene(), show.panes, show.callouts, show.pointer), ("casino", "4", "off", "on"))
        show.set_choice("callouts", "on")
        show.set_choice("pointer", "off")
        self.assertEqual((show.callouts, show.pointer), ("on", "off"))
        self.load(self.save(fixture.DRY)[0])
        desk.tick()
        self.assertEqual((show.scene(), show.panes), ("fighter", "auto"))

    def test_one_switch_for_everybody_and_a_song_may_differ(self):
        desk = self.rehearse()
        effects = desk.stage_effects
        glitch = effects.switches["glitch"]
        now = lambda: [strip["fx.glitch"] for strip in desk.strips]
        glitch.set_active(True)
        self.assertEqual(now(), [100] * 4)
        # A song gives one mic less of it, and another none. The switch is on while anybody has it.
        effects.set(1, "fx.glitch", 35)
        effects.set(2, "fx.glitch", 0)
        self.assertEqual((now(), glitch.get_active()), ([100, 35, 0, 100], True))
        glitch.set_active(False)
        self.assertEqual(now(), [0] * 4)
        effects.set(1, "fx.glitch", 35)
        self.assertTrue(glitch.get_active())
        glitch.set_active(False)
        glitch.set_active(True)
        self.assertEqual(now(), [35] * 4)  # Back to where it was, for everybody.
        self.assertTrue(effects.switches["hits"].get_active())
        effects.switches["hits"].set_active(False)
        self.assertEqual([strip["fx.hits"] for strip in desk.strips], [0] * 4)
        desk.flush()
        saved = json.loads((self.root / "state.json").read_text())["strips"]
        self.assertEqual([(strip["fx.glitch"], strip["fx.hits"]) for strip in saved], [(35, 0)] * 4)
        # Next and Random stand beside the picture. They start from what is on the screen, also when a song chose it.
        show = desk.stage_show
        names = [theme["name"] for theme in show.themes]
        after, other = (desk.midi_map.maps.controls[f"stage.{key}"].w for key in ("next", "random"))
        with patch.object(show, "start"):
            show.choose(names[0])
            show.write_choice("theme", names[3])
            after.clicked()
            self.assertEqual((show.theme, show.scene()), (names[4], names[4]))
            show.choose(names[-1])
            after.clicked()
            self.assertEqual(show.scene(), names[0])
            seen = [show.scene()]
            for _ in range(2 * len(names)):
                other.clicked()
                seen.append(show.scene())
            self.assertFalse([a for a, b in zip(seen, seen[1:]) if a == b])
            self.assertEqual(set(seen[:len(names)]), set(names))
            self.assertNotEqual(seen[1:len(names)], names[1:])
            show.choose("plain")
            after.clicked()
            self.assertEqual(show.scene(), names[0])
        # The crowd's row lists calls and chants, and its choice shows in the dock.
        row = desk.stage_show.crowd
        row.pick("ole")
        self.assertTrue(desk.crowd_switch.get_active())
        row.pick(row.OFF)
        self.assertFalse(desk.crowd_switch.get_active())

    def test_the_vocals_are_studied_on_a_desk_that_runs_in_the_background(self):
        done = subprocess.run(["nice", "-n", "15", sys.executable, "-c",
                               "import stage_study; print(stage_study.Studies(None).pool.submit(int, '7').result(20))"],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stdout.strip(), "7", done.stderr)

    def test_plain_lyrics_give_empty_windows_away_too(self):
        desk = self.rehearse()
        stage = desk.stage
        for shown, places in (([3], {3: (0, 0, 2)}), ([1, 3], {1: (0, 0, 1), 3: (1, 0, 1)}),
                              ([0, 1, 3], {0: (0, 0, 1), 1: (1, 0, 1), 3: (0, 1, 2)}),
                              ([0, 1, 2, 3], {0: (0, 0, 1), 1: (1, 0, 1), 2: (0, 1, 1), 3: (1, 1, 1)})):
            stage.show_panes(shown)
            got = {i: tuple(stage.grid.child_get_property(p, k) for k in ("left-attach", "top-attach", "width"))
                   for i, p in enumerate(stage.panels) if p.get_parent()}
            self.assertEqual(got, places)


if __name__ == "__main__":
    unittest.main()
