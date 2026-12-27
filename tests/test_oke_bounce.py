"""Bounce a performance from a folder library, the way an author checks an effect offline."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

import numpy as np
from scipy.io import wavfile

import oke_bounce
import test_song_parts as fixture

RATE = 48000


def folder_library(case):
    """The recording from the song parts tests, as one folder of a song library."""
    case.review()
    root = case.root / "Karaoke"
    song = root / "Songs/Duet"
    shutil.copytree(case.folder, song)
    shutil.copytree(case.recordings.parent / "parts" / fixture.KEY, song / "parts")
    (song / "song.json").write_text(json.dumps(dict(
        id=fixture.SONG, title="Duet fixture", artist="Test", backing="backing.wv", guide="guide.wv",
        drums="drums.wv", midi="all-parts.mid", analysis="analysis.json")))
    (root / "Arrangements").mkdir()
    (root / "Scores").mkdir()
    (root / "Scores/soundfont.sf2").symlink_to("/usr/share/sounds/sf2/TimGM6mb.sf2")
    return root


def run(case, text, *args):
    path = case.library / "Arrangements/take.oke"
    path.write_text(text)
    out = case.root / "out"
    env = dict(os.environ, KARAOKE_LIBRARY=str(case.library), KARAOKE_BOUNCE_CACHE=str(case.root / "cache"))
    done = subprocess.run([sys.executable, oke_bounce.__file__, path, out, *args], env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    case.assertEqual(done.returncode, 0, done.stdout)
    report = json.loads((out / "bounce.json").read_text())
    return report, {name: wavfile.read(file)[1] for name, file in report["files"].items()}


def level(pcm, start, end):
    return float(np.sqrt(np.mean(pcm[round(start*RATE):round(end*RATE)]**2)))


class Bounce(fixture.DuetRecording):
    def setUp(self):
        super().setUp()
        self.library = folder_library(self)

    def test_stems_cues_and_bar_range_follow_the_recording(self):
        def contents():
            return {p: p.stat().st_mtime_ns for p in self.library.rglob("*") if p.is_file() and p.name != "take.oke"}
        before = contents()
        text = fixture.DUET + '  at "little"\n    volume = 20%\n  on "Just"\n    filter.high = 8kHz -> 4kHz\n'
        report, audio = run(self, text)
        self.assertEqual(contents(), before)
        self.assertEqual(set(audio), {"full", "backing", "mic-A", "mic-B", "mic-C"})
        self.assertTrue(all(len(pcm) == fixture.SECONDS*RATE for pcm in audio.values()))
        # Each return holds one singer, only where that singer has words.
        for name, start, end in (("mic-A", 2, 4), ("mic-B", 4, 8), ("mic-C", 8, 10)):
            self.assertGreater(level(audio[name], start+.2, end-.2), .01)
            self.assertLess(level(audio[name], 0, start-.1), 1e-3)
        self.assertGreater(level(audio["backing"], .1, 1.9), .002)
        cue, = report["cues"]
        self.assertEqual((cue["mic"], cue["written"], cue["values"]), ("A", 3., {"volume": 20.}))
        self.assertTrue(0 <= cue["recording"] - 3 <= .036, cue)
        word, = report["words"]
        self.assertEqual((word["mic"], word["recording"], word["wav"]), ("A", [1.75, 2.5], [1.75, 2.5]))
        self.assertEqual(word["values"], {"filter_high": ["8000 Hz", "4000 Hz"]})
        self.assertLess(level(audio["mic-A"], 3.2, 3.9), .4*level(audio["mic-A"], 2.3, 2.9))

        report, part = run(self, text, "--bars", "2..3", "--mic", "A")
        self.assertEqual(set(part), {"full", "backing", "mic-A"})
        self.assertEqual(report["recording"], [2., 6.])
        self.assertEqual(report["words"][0]["wav"], [0., .5])
        self.assertEqual([(b["bar"], round(b["wav"], 2)) for b in report["barTimes"]], [(2, 0.), (3, 2.)])
        self.assertEqual(len(part["full"]), 4*RATE)
        np.testing.assert_allclose(part["backing"], audio["backing"][2*RATE:6*RATE], atol=1e-3)

        dry = self.root / "dry.wav"
        fixture.stem(dry, fixture.tone(72, 5, 6))
        _, part = run(self, text, "--mic", "B", "--input", f"B={dry}")
        self.assertGreater(level(part["mic-B"], 5.2, 5.9), .01)
        self.assertLess(level(part["mic-B"], 6.3, 8), 1e-3)


if __name__ == "__main__":
    unittest.main()
