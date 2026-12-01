"""Round-trip the named parts and changing tempo used by downloaded desk scores."""
from pathlib import Path
import sys
import tempfile
import unittest

import mido

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from performance_midi import write_parts


class PerformanceMidi(unittest.TestCase):
    def test_live_tempo_pickup_harmonies_and_trailing_rest(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "full.mid"
            write_parts(path, "Song", [
                ("Piano", 0, 34, [[100, 730, 64], [530, 800, 64], [800, 1010, 64]]),
                ("Backing vocals", 52, 88, [[1830, 4030, 64], [1830, 6150, 71]]),
            ], 7.2, 120, [.32, 2.4, 4.4, 6.32])
            mid = mido.MidiFile(path)
            self.assertEqual([t.name for t in mid.tracks], ["Song", "Piano", "Backing vocals"])
            self.assertAlmostEqual(mid.length, 7.2, delta=.001)
            self.assertEqual([msg.tempo for msg in mid.tracks[0] if msg.type == "set_tempo"],
                             [500000, 520000, 500000, 480000])
            active = {}
            pan = {}
            notes = []
            time = 0
            for msg in mid:
                time += msg.time
                if msg.type == "control_change" and msg.control == 10:
                    pan[msg.channel] = msg.value
                if msg.type == "note_on":
                    self.assertNotIn((msg.channel, msg.note), active)
                    active[msg.channel, msg.note] = time
                if msg.type == "note_off":
                    notes.append((msg.channel, msg.note, active.pop((msg.channel, msg.note)), time))
            self.assertEqual(active, {})
            self.assertEqual(pan, {0: 34, 1: 88})
            expected = [(0, 64, .1, .8), (0, 64, .8, 1.01), (1, 64, 1.83, 4.03), (1, 71, 1.83, 6.15)]
            self.assertEqual(len(notes), len(expected))
            for got, want in zip(sorted(notes), expected):
                self.assertEqual(got[:2], want[:2])
                for a, b in zip(got[2:], want[2:]):
                    self.assertAlmostEqual(a, b, delta=.001)
