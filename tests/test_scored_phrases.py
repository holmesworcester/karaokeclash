from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from scored_phrases import complete_sung_line, sung_reference


class SungScore(unittest.TestCase):
    def test_measured_pitch_preserves_three_written_syllables_and_rejects_an_octave(self):
        t = np.arange(180) * 0.01
        f = np.where((t >= 0.18) & (t < 0.96), 440 * 2 ** ((68 - 69) / 12), 0.0)
        f[(t >= 1.12) & (t < 1.48)] = 440.0
        notes = [[150, 420, 68], [420, 685, 68], [685, 980, 68], [985, 1070, 80], [1090, 1500, 69]]
        got = [n for n, _ in sung_reference(notes, t, f)]
        self.assertEqual([n[2] for n in got], [68, 68, 68, 69])
        self.assertEqual([n[0] for n in got], [180, 420, 685, 1120])
        combined = complete_sung_line(got, [[195, 930, 68], [550, 790, 80], [1520, 1770, 71]])
        self.assertEqual(combined[:-1], got)
        self.assertEqual(combined[-1][2], 71)
        self.assertGreaterEqual(combined[-1][0], got[-1][1])

    def test_a_long_performed_hold_extends_the_last_syllable_up_to_the_next_attack(self):
        written = [[200, 400, 62], [400, 600, 62], [2450, 2600, 64]]
        measured = [[185, 2380, 62], [2440, 2585, 64]]
        self.assertEqual(complete_sung_line(written, measured),
                         [[185, 400, 62], [400, 2380, 62], [2440, 2600, 64]])


class EditedRecording(unittest.TestCase):
    def test_pickup_tie_and_six_bar_cut_on_a_variable_tempo_recording(self):
        from scored_phrases import map_score_sections

        score = [[-.25, .5, 50], [.75, 1.5, 62], [1.5, 2.5, 59], [3, 4, 71],
                 [7.75, 8.5, 55], [8.5, 9.5, 57]]
        actual = map_score_sections(score, [.4, 2.4, 4.6, 7, 9], [(0, 2, 0), (2, 4, 8)])
        self.assertEqual(actual, [[0, 1400, 50], [1900, 3500, 62], [3500, 4600, 59],
                                  [4600, 5800, 55], [5800, 8000, 57]])
