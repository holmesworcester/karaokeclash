"""Exercise local unprompted recognition, time-local comparison and safe retry."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from transcript_audit import audit, compare, recognition_words


class TranscriptComparison(unittest.TestCase):
    def test_annotations_split_across_real_decoder_rows(self):
        fragments = ["", " (upbeat", " music)", "turn", "[no", "audio] up", "the audio"]
        rows = [dict(text=t, offsets={"from": i*100, "to": i*100+90}) for i,t in enumerate(fragments)]
        self.assertEqual(recognition_words(rows), [[300,390,"turn"],[500,590,"up"],
                                                   [600,690,"the"],[600,690,"audio"]])

    def test_missing_retrigger_and_wrong_chorus(self):
        expected = [[800, 1100, "go", "lead"], [1200, 1450, "home", "lead"],
                    [12800, 13100, "go", "lead"], [13500, 13800, "now", "lead"]]
        heard = [[790, 1000, "go"], [1130, 1300, "go"], [1370, 1500, "home"],
                 [12830, 13000, "go"], [13320, 13500, "home"]]
        result = compare(expected, heard)
        self.assertEqual(result, dict(matched=3, heardOnly=[heard[1], heard[-1]], scoreOnly=[expected[-1]]))

    def test_real_audio_blind_to_a_changed_sheet(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            subprocess.run(["espeak-ng", "-v", "en-us", "-s", "135", "-w", directory / "guide.wav",
                            "The quick brown fox jumps over the lazy dog."], check=True)
            # Deliberately omit one spoken word and score a different final word.
            words = "The quick fox jumps over the lazy cat".split()
            times = [[i*390, (i+1)*390] for i in range(len(words))]
            full = dict(rows=dict(lead=[[words, times]]))
            cache = directory / "cache"
            source, = audit(full, directory, cache)["sources"]
            self.assertIn("brown", [w for a, b, w in source["heardOnly"]], source)
            self.assertIn("dog", [w for a, b, w in source["heardOnly"]], source)
            self.assertIn("cat", [w for a, b, w, lane in source["scoreOnly"]], source)
            self.assertGreaterEqual(source["matched"], 5, source)
            words[-1] = "dog"
            with patch("transcript_audit.transcribe", side_effect=AssertionError("Redid inference")):
                corrected, = audit(full, directory, cache)["sources"]
            self.assertEqual(corrected["words"], source["words"])
            self.assertGreater(corrected["matched"], source["matched"])


if __name__ == "__main__":
    unittest.main()
