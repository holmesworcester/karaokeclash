"""The letters of Mammoth Works: the lyrics' face has what our languages need and sets no line wider than Besley, and the
crowd's drawn letters stay in their own room while their parts move."""
import json
import re
import subprocess
import unittest

from PIL import ImageFont

import stage_show

THEME = stage_show.PROJECT / "themes/mammoths"
BOOK = json.loads((THEME / "art/letters.json").read_text())
CAPITALS, FIGURES, POINTS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "0123456789", "!?'.,-&"
ACCENTS = "àâäæçéèêëîïôöœùûüÿñáíóúßÀÂÄÆÇÉÈÊËÎÏÔÖŒÙÛÜŸÑÁÍÓÚ"
PX, GAP = 200, .13            # The theme's own room between words.
SAY = ["Seven cogs and a rope go round, who is winding up the moon?", "Wood and iron, wheel and wire", "I will fill it till it is full", "Little bits of tin",
       "Où est la façade du château, près de la forêt?", "Mañana el señor sueña con el corazón", "Größe und Glück für schöne Mädchen", "Twenty by 1984, thirty by 2056"]


def face(name):
    return ImageFont.truetype(str(stage_show.PROJECT / f"fonts/{name}.ttf"), PX, layout_engine=ImageFont.Layout.BASIC)


def inked(font, letter):
    return font.getmask(letter).getbbox() is not None


class Letters(unittest.TestCase):
    def test_the_lyrics_have_every_letter(self):
        font = face("MammothParts")
        for letter in CAPITALS + CAPITALS.lower() + FIGURES + ACCENTS + POINTS + ":;\"()/–—…«»¿¡‘’“”":
            self.assertTrue(inked(font, letter), letter)

    def test_no_line_is_wider_than_it_was_in_besley(self):
        name, size = re.search(r'const TYPE := \["(\w+)", ([\d.]+)\]', (THEME / "theme.gd").read_text()).groups()
        def wide(font, line):
            space = max(font.getlength(" ") + GAP * PX, .30 * PX)
            return sum(font.getlength(word) for word in line.split()) + space * (len(line.split()) - 1)
        for line in SAY:
            self.assertLessEqual(wide(face(name), line) * float(size), wide(face("BesleyBold"), line), line)

    def test_the_crowd_has_a_drawing_or_a_plain_letter_for_everything(self):
        font = face("MammothShout")
        for letter in CAPITALS + FIGURES + POINTS:
            it = BOOK[letter]
            self.assertFalse(inked(font, letter), f"{letter} would be there twice")
            self.assertAlmostEqual(font.getlength(letter) / PX, (it["room"][0] + it["wide"] + it["room"][1]) * .007, 2)
        for letter in ":;\"()/":
            self.assertTrue(inked(font, letter), letter)

    @unittest.skipUnless(stage_show.godot(), "scripts/install-godot has not run")
    def test_every_letter_works_and_nothing_leaves_it(self):
        done = subprocess.run([str(stage_show.godot()), "--headless", "--path", str(stage_show.PROJECT), "-s", "tests/letters.gd"], capture_output=True, text=True, timeout=120)
        self.assertIn("REACH ", done.stdout, done.stderr)
        reach = json.loads(done.stdout.split("REACH ")[1].splitlines()[0])
        for name in [*CAPITALS, *FIGURES, *POINTS, "E2", "L2", "O2", "S2", "T2"]:
            left, top, right, foot, far, off = reach[name]
            slot = BOOK[name[0]]
            aside = (slot["wide"] - BOOK[name]["wide"]) / 2      # A second form stands in the middle of the first one's room.
            with self.subTest(letter=name):
                self.assertGreater(left + aside, -slot["room"][0] - 1)
                self.assertLess(right + aside, slot["wide"] + slot["room"][1] + 1)
                self.assertGreater(top, -20)
                self.assertLess(foot, 120)
                self.assertGreater(far, 1.5, "Nothing moves")
                self.assertLess(off, .8, "A wheel turns about a point beside its middle")


if __name__ == "__main__":
    unittest.main()
