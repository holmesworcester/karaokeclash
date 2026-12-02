"""Recording-clock regressions for held synths, pitched bass bends and repeated vocals."""

import json
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from stem_phrasing import (
    bass_gestures,
    phrases,
    recurring_attacks,
    salience,
    syllable_releases,
)


class StemPhrasing(unittest.TestCase):
    def test_harmonic_pad_with_tremolo_and_two_real_attacks(self):
        rate = 16000
        t = np.arange(rate * 3) / rate
        gate = ((t > 0.18) & (t < 1.5)) | ((t > 1.81) & (t < 2.65))
        tone = np.sin(2 * np.pi * 220 * t) + 0.38 * np.sin(2 * np.pi * 440 * t)
        x = 0.2 * tone * gate * (0.82 + 0.18 * np.cos(2 * np.pi * 6 * t))
        notes = phrases(salience(x, rate, 38, 85), voices=2, minimum_ms=115)
        self.assertEqual([n[2] for n in notes], [57, 57])
        for n, (start, end) in zip(notes, [(180, 1500), (1810, 2650)]):
            self.assertAlmostEqual(n[0], start, delta=55)
            self.assertAlmostEqual(n[1], end, delta=55)

    def test_repeated_guitar_attacks_follow_the_drifting_band(self):
        grid = [0.15, 2.15, 4.25, 6.45, 8.50]
        notes = [
            [650, 760, 56],
            [2675, 2785, 56],
            [4800, 4910, 56],
            [2990, 3070, 75],
            [7200, 7700, 64],
        ]
        strength = np.zeros((850, 128))
        strength[:, 52] = 0.8
        for a, b, k in notes:
            strength[a // 10 : b // 10, k] = 0.46
        self.assertEqual(recurring_attacks(notes, grid, strength), [notes[i] for i in (0, 1, 2, 4)])

    def test_deep_bass_attack_bends_down_to_one_held_pitch(self):
        t = np.arange(240) * 0.01
        key = 27 + 2.5 * np.exp(-np.maximum(0, t - 0.14) * 6)
        key[t > 1.5] = 32
        active = ((t >= 0.14) & (t < 1.2)) | ((t > 1.52) & (t < 2.17))
        notes = bass_gestures(
            np.where(active, 440 * 2 ** ((key - 69) / 12), 0), active * 0.35, slide=True
        )
        self.assertEqual([n[2] for n in notes], [27, 32])
        self.assertGreater(notes[0][1] - notes[0][0], 1000)
        self.assertGreater(notes[1][0] - notes[0][1], 280)

    def test_repeated_vowels_leave_short_breaths_even_with_a_reverb_tail(self):
        t = np.arange(180) * 0.01
        envelope = 0.06 + sum(
            0.48 * np.exp(-(((t - center) / 0.14) ** 4)) for center in (0.32, 0.89, 1.46)
        )
        notes = syllable_releases([[120, 1640, 72, 82]], envelope)
        self.assertEqual([n[2] for n in notes], [72, 72, 72])
        self.assertEqual(json.loads(json.dumps(notes)), notes)
        for n, center in zip(notes, [320, 890, 1460]):
            self.assertLess(n[0], center)
            self.assertGreater(n[1], center)
        self.assertTrue(all(b[0] - a[1] > 100 for a, b in zip(notes, notes[1:])))
