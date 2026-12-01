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
from piano_attacks import decode
from rhythm_review import attack_clock, fast_pitch_arrivals, performed_melody, repeated_hook, restore_chart_voice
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

    def test_attack_clock_corrects_a_late_chart_without_splitting_fast_chords(self):
        # A chord on every sixteenth against a slow-moving harmony. Chroma alone
        # tolerates the 65 ms drift, which is half of one written subdivision.
        starts = np.arange(0.5, 21, 0.125)
        times = np.arange(0, 22, 0.005)
        envelope = np.zeros(len(times))
        envelope[np.rint((starts + 0.025) / 0.005).astype(int)] = 1
        knots = np.arange(0, 23, 2, dtype=float)
        coarse = dict(chart=knots, recording=knots + 0.09, transpose=0)
        result = attack_clock(coarse, [(starts, (times, envelope))])
        played = np.interp(starts, result["chart"], result["recording"])
        # Disambiguate the phase with a non-periodic entrance and syncopated gaps.
        irregular = starts[np.random.default_rng(20).random(len(starts)) > 0.45]
        envelope[:] = 0
        envelope[np.rint((irregular + 0.025) / 0.005).astype(int)] = 1
        fit = attack_clock(coarse, [(irregular, (times, envelope))])
        self.assertLess(
            np.max(abs(np.interp(irregular, fit["chart"], fit["recording"]) - irregular - 0.025)), 0.008
        )
        self.assertLess(np.max(abs(np.diff(played) - 0.125)), 0.008)

    def test_repeated_key_under_pedal_gets_separate_fast_attacks_and_accents(self):
        onset = np.zeros((80, 1))
        onset[[4, 16, 24, 40, 52], 0] = [0.95, 0.61, 0.82, 0.73, 0.9]
        frame = np.ones_like(onset)
        offset = np.zeros_like(onset)
        offset[64] = 1
        velocity = 0.85 * onset
        notes = decode(onset, offset, frame, velocity)
        self.assertEqual([n[0] for n in notes], [40, 160, 240, 400, 520])
        self.assertEqual([n[1] for n in notes], [160, 240, 400, 520, 640])
        self.assertGreater(notes[0][3], notes[1][3])

    def test_chart_vocal_rearticulates_and_keeps_pickup_and_final_rest(self):
        voice = np.zeros((40, 128))
        voice[4:13, 65] = 4
        voice[24:29, 67] = 4
        measured = [[50, 190, 63], [200, 650, 65]]
        chart = [[200, 400, 77], [400, 650, 77], [850, 1100, 76], [1200, 1700, 79]]
        result = restore_chart_voice(measured, chart, voice)
        self.assertEqual(result[:3], [[50, 190, 63], [200, 400, 65], [400, 650, 65]])
        self.assertEqual(result[-1], [1200, 1475, 67])
        self.assertEqual(len(result), 4)

    def test_fast_sung_pitch_changes_follow_the_singer_between_guide_attacks(self):
        # The chart leads the singer by 70 ms on one note and trails by 60 on the next.
        pitch = np.full(130, -1)
        for lo, hi, k in [(12, 36, 64), (36, 58, 67), (58, 84, 65), (84, 110, 65)]:
            pitch[lo:hi] = k
        frequency = np.where(pitch < 0, 0.0, 440 * 2 ** ((pitch - 69) / 12))
        level = np.where(pitch < 0, 0.0, 0.15)
        level[81:87] = [0.09, 0.06, 0.035, 0.025, 0.06, 0.10]
        guide = [[60, 110, 64], [110, 350, 67], [350, 420, 65], [420, 550, 65]]
        measured = [[65, 285, 64], [285, 540, 65]]
        result = performed_melody(measured, guide, frequency, level, [(60, 550)])
        self.assertEqual([n[2] for n in result], [64, 67, 65, 65])
        for note, t in zip(result, [60, 180, 290, 420]):
            self.assertAlmostEqual(note[0], t, delta=10)
        self.assertLessEqual(result[-1][1], 550)

    def test_fast_vocal_check_counts_quick_confident_changes_once(self):
        keys = np.array([60] * 28 + [62] * 22 + [64] * 30 + [65] * 5 + [64] * 15 + [67] * 40)
        t = np.arange(len(keys)) * 0.005
        hz = 440 * 2 ** ((keys - 69) / 12)
        confidence = np.ones(len(t))
        confidence[80:85] = 0.45
        changes = fast_pitch_arrivals(t, hz, confidence, np.ones(len(t)) * 0.1)
        self.assertEqual([(round(at * 1000), k) for at, k in changes], [(140, 62), (250, 64)])

    def test_wordless_hook_returns_over_a_new_lead_and_skips_unvoiced_bars(self):
        rng = np.random.default_rng(88)
        features = rng.normal(0, 0.02, (12, 510))
        template = rng.normal(size=(12, 90))
        features[:, 10:100] = template
        features[:, 312:402] = 0.6 * template + rng.normal(0, 0.25, template.shape)
        chart = [[150, 360, 69], [650, 840, 64], [150, 360, 57], [650, 840, 52]]
        notes, returns = repeated_hook(features, [0.1], chart, 1.0, minimum=0.55)
        self.assertEqual([a for a, _ in returns], [100, 3120])
        self.assertEqual([(a, k) for a, b, k in notes], [(100, 69), (600, 64), (3120, 69), (3620, 64)])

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
