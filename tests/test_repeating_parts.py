from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from repeating_parts import recurring_cells


class RepeatingParts(unittest.TestCase):
    def test_identical_retriggers_survive_a_chord_and_a_silent_break(self):
        hop = .005
        times = np.arange(48) * .125 + .05
        pitched = np.zeros((1220, 3))
        flux = np.zeros(1220)
        for i, t in enumerate(times):
            at = round(t / hop)
            flux[at] = 1  # The drum loop continues through the silent instrument break.
            if 16 <= i < 24:
                continue
            key = [0, 0, 0, 1, 2, 1, 1, 2][i % 8]
            pitched[at:at+19, key] = 1
            pitched[at:at+19, 2] += .25
        notes = recurring_cells(pitched, flux, times, [60, 62, 67], 8,
                                hop=hop, floor=.3, gate=.62)
        self.assertEqual([n[2] for n in notes[:8]], [60, 60, 60, 62, 67, 62, 62, 67])
        self.assertEqual(len(notes), 40)
        self.assertTrue(all(a[1] < b[0] for a, b in zip(notes, notes[1:])))
        self.assertFalse(any(2050 <= n[0] < 3050 for n in notes))
