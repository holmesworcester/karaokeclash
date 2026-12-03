from pathlib import Path
import json
import sys
import tempfile
from types import SimpleNamespace
import unittest

import mido

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from local_midi_model import melodic_parts
from midi_reference import read_parts
from midi_zone import add_catalog_review
from performance_midi import write_parts


class LocalMidiModel(unittest.TestCase):
    def test_dettato_trial_keeps_drums_and_original_clock_alongside_previous_options(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            assets = root / "assets"
            assets.mkdir()
            mid = mido.MidiFile()
            for name, channel, key in [("synth lead", 0, 67), ("Drums", 9, 42)]:
                track = mid.add_track(name)
                track.append(mido.Message("note_on", channel=channel, note=key, time=480))
                track.append(mido.Message("note_off", channel=channel, note=key, time=120))
            mid.save(root / "dettato.mid")
            (root / "dettato.json").write_text(json.dumps(
                dict(input="isolated backing", finding="Opening plucks measured separately.")))
            write_parts(root / "yourmt3.mid", "Earlier trial",
                        [("Keys", 0, 64, [[500, 620, 67]])], 1, 120)
            cut = dict(versions=[dict(id="all", asset="default"), dict(id="raw", asset="archive")])
            entry = {}
            add_catalog_review(root, entry, cut, assets)
            self.assertEqual([v["id"] for v in cut["versions"]], ["all", "dettato", "yourmt3", "raw"])
            self.assertTrue(entry["compared"])
            trial = cut["versions"][1]
            self.assertIn("isolated backing", trial["description"])
            self.assertIn("Opening plucks", trial["description"])
            self.assertEqual((assets / (trial["asset"] + ".mid")).read_bytes(), (root / "dettato.mid").read_bytes())
            tracks = json.loads((assets / (trial["asset"] + ".json")).read_text())["tracks"]
            self.assertEqual([(t["name"], t["channel"], t["notes"][0][:3]) for t in tracks],
                             [("synth lead", 0, [500, 625, 67]), ("Drums", 9, [500, 625, 42])])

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
