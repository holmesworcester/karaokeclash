"""The status line of the realtmux theme, read as text: funny words for what a singer is doing, that stay readable and never judge."""
import colorsys
import json
import re
import subprocess
import unittest

import stage_show


@unittest.skipUnless(stage_show.godot(), "scripts/install-godot has not run")
class Status(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        done = subprocess.run([str(stage_show.godot()), "--headless", "--path", str(stage_show.PROJECT), "-s", "tests/status.gd"],
                              capture_output=True, text=True, timeout=60)
        heard = dict(line.split(" ", 1) for line in done.stdout.splitlines() if line.startswith(("STATUS ", "LONG ")))
        if len(heard) < 2:
            raise AssertionError(done.stdout[-500:] + done.stderr[-2000:])
        cls.shown = {it["voice"]: it["shown"] for it in json.loads(heard["STATUS"])}
        cls.long = json.loads(heard["LONG"])
        cls.words = [it["pair"][0] for it in cls.long["words"]]

    def lines(self, voice, part):
        return [s["text"] for s in self.shown[voice] if s["part"] == part]

    def verbs(self, voice, part="again"):
        return [re.match(r"\S (.+)… \((?:\d+m )?\d+s(?: · ↓ \d+(?: notes)?)?\)$", text).group(1) for text in self.lines(voice, part)]

    def changes(self, voice, part="again"):
        verbs = self.verbs(voice, part)
        return [k for k in range(1, len(verbs)) if verbs[k] != verbs[k - 1]]

    def test_every_word_comes_up_whatever_the_voice(self):
        self.assertEqual(len(set(self.words)), len(self.words))
        self.assertEqual(set().union(*(self.verbs(voice) for voice in self.shown)), set(self.words))
        for voice in self.shown:   # Loud, high, low and silent mics all get their share, in no order of merit.
            self.assertGreater(len(set(self.verbs(voice))), 14, voice)

    def test_no_two_mics_show_the_same_word(self):
        for now in zip(*(self.verbs(voice) for voice in self.shown)):
            self.assertEqual(len(set(now)), 4, now)

    def test_a_word_stays_long_enough_to_read(self):
        for voice in self.shown:
            for part in ("singing", "again"):
                changes = self.changes(voice, part)
                self.assertTrue(changes, voice)
                for since, at in zip([0] + changes, changes):
                    self.assertGreaterEqual(at - since, 80, (voice, part))   # Tenths of a second.

    def test_a_word_changes_only_where_a_line_begins(self):
        for voice in self.shown:
            lines = [s["line"] for s in self.shown[voice] if s["part"] == "again"]
            for k in self.changes(voice):
                self.assertNotEqual(lines[k], lines[k - 1], voice)

    def test_time_and_notes_count_from_the_start_of_the_turn(self):
        lines = self.lines("loud", "singing")
        self.assertRegex(lines[0], r"\(0s · ↓ 0( notes)?\)")   # A long word leaves no room for "notes".
        self.assertRegex(lines[-1], r"\((19|20)s · ↓ 19( notes)?\)")

    def test_it_waits_before_and_sums_up_afterwards(self):
        over = {now: then for now, then in (it["pair"] for it in self.long["words"])}
        for voice in self.shown:
            for text in self.lines(voice, "before"):
                self.assertRegex(text, r"^\S .+… \(in 6\)$")
            after = re.match(r"✻ (.+) for (?:19|20)s( · done 12:59 PM)?$", self.lines(voice, "after")[0])
            self.assertEqual(after.group(1), over[self.verbs(voice, "singing")[-1]])

    def test_each_popup_is_named_after_its_color(self):
        self.assertEqual(len(self.long["titles"]), len(stage_show.COLORS))
        for (large, small), (name, hue), color in zip(self.long["titles"], (("lady in red", 0), ("black and yellow", 45), ("green velvet", 140), ("blue babadee", 215)), stage_show.COLORS):
            self.assertRegex(large, rf"^┌─ {name} ─+┐$")
            self.assertEqual((len(large), len(small)), (83, 48), name)   # The corner stays in its place.
            own = 360 * colorsys.rgb_to_hsv(*(int(color[k:k+2], 16) / 255 for k in (0, 2, 4)))[0]
            self.assertLess(abs((own - hue + 180) % 360 - 180), 30, f"The {name} popup has another color")

    def test_the_longest_line_stays_inside_the_window(self):
        for it in self.long["words"]:
            with self.subTest(it["pair"][0]):
                self.assertTrue(it["now"].endswith(")"))
                self.assertLessEqual(max(len(it["now"]), len(it["over"])), self.long["room"])
                self.assertLessEqual(len(it["small"]), self.long["small_room"])


if __name__ == "__main__":
    unittest.main()
