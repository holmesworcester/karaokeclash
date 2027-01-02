"""The levels a song file asks for, measured on the sound that the desk plays."""
from pathlib import Path
import tempfile
import unittest

import numpy as np

from oke_recordings import RATE, prepare, read, write

TONE, DRUM = 440, 3000


def strength(samples, hz):
    return abs(np.fft.rfft(samples[:, 0])[round(hz * len(samples) / RATE)]) * 2 / len(samples)


class BackingAndDrumLevels(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        t = np.arange(2 * RATE) / RATE
        self.tone, self.drum = (.1 * np.repeat(np.sin(2 * np.pi * hz * t)[:, None], 2, 1).astype("f4") for hz in (TONE, DRUM))

    def play(self, beat, **settings):
        """A recording whose instrumental is a tone and its drums, as a separator leaves them."""
        folder = Path(tempfile.mkdtemp(dir=self.folder))
        output = folder / "output"
        output.mkdir()
        song = dict(seconds=2, _stems=dict(drums=write(folder / "drums.flac", beat),
                                           backing=write(folder / "backing.flac", self.tone + beat)))
        prepare(song, settings, folder, output)
        return read(Path(song["_stems"]["performance"]), 2)

    def test_either_of_the_two_can_be_louder(self):
        for full, drums in ((-16, -10), (0, 0), (3, 0), (6, -6)):
            with self.subTest(full=full, drums=drums):
                heard = self.play(self.drum, full=full, drums=drums)
                for hz, level in ((TONE, full), (DRUM, drums)):
                    self.assertAlmostEqual(20 * np.log10(strength(heard, hz) / .1), level, delta=.1)

    def test_a_film_scene_without_drums_plays_at_its_own_level(self):
        heard = self.play(np.zeros_like(self.drum), full=3, drums=0)
        self.assertAlmostEqual(20 * np.log10(strength(heard, TONE) / .1), 3, delta=.1)


if __name__ == "__main__":
    unittest.main()
