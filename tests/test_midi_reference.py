"""Check the recording clock and pitches, including errors that a plausible-sounding chord hides."""

from pathlib import Path
import sys
import tempfile
import unittest
import mido
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from midi_patterns import fill_melody, comparisons, matched_chart, repeat_patterns
from midi_reference import align, fitted, read_parts
from midi_zone import write_region


class MidiReference(unittest.TestCase):
    def test_recovers_clock_key_and_excerpt_from_sounding_recording(self):
        pitches = [60, 65, 67, 62, 71, 69, 64, 70, 61, 66, 63, 68, 65, 60, 71, 67, 69, 62, 64, 61]
        notes = [[i * 0.55, (i + 1) * 0.55 - 0.075, k, 88] for i, k in enumerate(pitches)]
        part = dict(channel=0, name="Bass", program=33, pan=64, notes=notes)
        source = np.zeros((360, 128), "f4")
        for a, b, k, _ in notes:
            source[round((3.2 + a * 1.02) / 0.05) : round((3.2 + b * 1.02) / 0.05), k + 3] = 1.0
        mapping = align([part], source, source)
        self.assertEqual(mapping["transpose"], 3)
        result = fitted(
            [part, dict(part, channel=9), dict(part, program=124)], mapping, len(source) * 0.05
        )
        self.assertEqual(len(result), 1)
        for (a, b, k, velocity), note in zip(result[0]["notes"], notes, strict=True):
            self.assertEqual(k, note[2] + 3)
            self.assertEqual(velocity, note[3])
            self.assertAlmostEqual(a / 1000, 3.2 + note[0] * 1.02, delta=0.13)
            self.assertAlmostEqual(b / 1000, 3.2 + note[1] * 1.02, delta=0.13)

    def test_bar_vote_restores_missing_riff_and_rejects_lone_high_partial(self):
        pitches = [48, 55, 52, 55]
        source = np.zeros((161, 128), "f4")
        observed = []
        for i in range(8):
            for j, k in enumerate(pitches):
                a, b = i + j / 4, i + (j + 1) / 4
                source[round(a * 20) : round(b * 20), k] = 2.0
                if (i, j) != (4, 2):
                    observed.append([round(a * 1000), round(b * 1000), k])
        observed.append([4100, 4210, 89])
        expected = repeat_patterns(observed, source, np.arange(9), 8)
        self.assertTrue(any(abs(a - 4500) < 60 and k == 52 for a, b, k in expected))
        self.assertFalse(any(k == 89 for a, b, k in expected))
        confirmed = matched_chart([[4500, 4750, 52], [4500, 4750, 89]], [], source, 8)
        self.assertEqual(confirmed, [[4500, 4750, 52]])

    def test_new_guide_notes_fit_between_exact_vocal_attacks(self):
        sung = [[1000, 1210, 64], [1390, 1570, 68]]
        filled = fill_melody(sung, [[1200, 1280, 65], [1260, 1405, 67], [1410, 1425, 69]])
        self.assertEqual(filled, [sung[0], [1210, 1280, 65], [1280, 1390, 67], sung[1]])

    def test_density_reports_extra_notes_and_missing_chord_members(self):
        reference = [[0, 1000, 60]] + [[1000, 2000, k] for k in (48, 52, 55, 60)]
        detected = reference[:3] + [[1000, 2000, 90]]
        row = comparisons(reference, {"First pass": detected}, 0, 2)[0]
        self.assertEqual(row["sparse"]["precision"], 1.0)
        self.assertEqual(row["dense"], dict(frames=20, precision=0.667, recall=0.5))

    def test_crop_carries_velocity_and_stereo_across_tempo_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cut.mid"
            write_region(
                path,
                "Two parts",
                [[500, 1300, 48, 0, 0, 45], [1500, 2500, 64, 1, 127, 90]],
                1,
                2,
                120,
                [0, 1, 1.8],
            )
            parts = read_parts(path)
            self.assertEqual(
                [(p["pan"], p["notes"][0][2:]) for p in parts], [(0, [48, 45]), (127, [64, 90])]
            )
            for p, (a, b) in zip(parts, [(0, 0.3), (0.5, 1.0)]):
                self.assertAlmostEqual(p["notes"][0][0], a, places=3)
                self.assertAlmostEqual(p["notes"][0][1], b, places=3)
            self.assertAlmostEqual(mido.MidiFile(path).length, 1, places=3)
