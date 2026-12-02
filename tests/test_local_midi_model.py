from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from local_midi_model import melodic_parts
from midi_reference import read_parts
from midi_zone import add_catalog_review
from performance_midi import write_parts


class LocalMidiModel(unittest.TestCase):
    def test_two_strikes_across_a_segment_boundary_and_a_drum_on_the_same_pitch(self):
        def note(a, b, program, drum=False):
            return SimpleNamespace(onset=a, offset=b, program=program, is_drum=drum, pitch=67)

        parts = melodic_parts(
            [note(1.94, 2.22, 40), note(1.946, 2.23, 48), note(2.16, 2.4, 48),
             note(.5, 2.5, 128, True), note(1, 3, 100)],
            {"40": [48, "Strings"], "48": [48, "Strings"], "100": [100, "Singing Voice"]}, 2.32)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            assets = root / "assets"
            assets.mkdir()
            trial = root / "yourmt3.mid"
            write_parts(trial, "Example", parts, 2.32, 120)
            (root / "review.json").write_text('{"status":"trial","findings":[],"musicStart":0.5}')
            cut = dict(versions=[dict(id="all", asset="prior"), dict(id="raw", asset="other")], seconds=2.32)
            add_catalog_review(root, {}, cut, assets)
            self.assertEqual([v["id"] for v in cut["versions"]], ["all", "yourmt3", "raw"])
            self.assertEqual(cut["musicStart"], .5)
            tracks = {p["name"]: p for p in read_parts(assets / (cut["versions"][1]["asset"] + ".mid"))}
            self.assertEqual(set(tracks), {"Strings", "Singing Voice"})
            self.assertEqual(tracks["Singing Voice"]["program"], 53)
            spans = [(round(a, 3), round(b, 3)) for a, b, *_ in tracks["Strings"]["notes"]]
            self.assertEqual(spans, [(1.94, 2.16), (2.16, 2.32)])
