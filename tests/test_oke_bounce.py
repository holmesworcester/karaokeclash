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
from test_talk_box import hz, sing, tone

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

    def test_singers_stand_out_and_a_robot_stays_with_the_music_unless_studio_mics_are_on(self):
        # C is a robot. In the second take it drops the effect and sings its line plainly.
        plain = fixture.DUET.replace('  sound = "doin-it-right"', "  voice = autotune\n  autotune = off")
        for text, robot in ((fixture.DUET, -4), (plain, 2)):
            _, studio = run(self, text, "--studio-mics")
            _, forward = run(self, text)
            for name, start, end, change in (("mic-A", 2, 4, 2), ("mic-B", 4, 8, 2), ("mic-C", 8, 10, robot), ("backing", 0, 2, -4)):
                moved = 20*np.log10(level(forward[name], start+.2, end-.2) / level(studio[name], start+.2, end-.2))
                self.assertAlmostEqual(moved, change, delta=.1, msg=name)

    def test_an_overdriven_synth_is_reported_and_a_turned_down_one_is_clean(self):
        # Hips Don't Lie, 2027-01-01: boosted TAL bands bent a quarter of the samples, and nothing said so.
        loud = "".join(f"\n  tal.eq[{band}] = +0.85" for band in range(1, 8))
        robot = fixture.DUET.replace('  sound = "doin-it-right"', "  voice = tal\n  tal.voices = poly\n  tal.output = 100%" + loud)
        hot, _ = run(self, robot, "--bars", "4..6", "--mic", "C")
        self.assertGreater(hot["voices"]["C"]["bent"], .02, hot["voices"])
        self.assertIn("C is overdriven", " ".join(hot["warnings"]))
        cool, audio = run(self, robot.replace("output = 100%", "output = 10%"), "--bars", "4..6", "--mic", "C")
        self.assertEqual((cool["voices"]["C"]["bent"], cool["warnings"]), (0, []))
        self.assertGreater(float(np.abs(audio["mic-C"]).max()), .01)

    def test_a_live_recording_goes_through_the_gate_and_the_talk_box_sings_its_part(self):
        text = fixture.DUET.replace('  sound = "doin-it-right"', "  voice = talkbox\n  compressor.ratio = 1:1\n  compressor.makeup = 6dB")
        mic = self.root / "mic.wav"
        voice = np.zeros(fixture.SECONDS*RATE)
        voice[6*RATE:12*RATE] = sing(6, level=.05)
        voice[14*RATE:15*RATE] = sing(1, level=2e-4)  # Too quiet to open the gate.
        fixture.stem(mic, voice)
        report, audio = run(self, text, "--bars", "4..8", "--mic", "C", "--live", f"C={mic}")
        self.assertIn("live mic", report["sung"]["C"])
        robot = audio["mic-C"].mean(1)[-10*RATE:]  # From 6 seconds on.
        self.assertGreater(level(robot, 2.2, 2.9), .01)
        for a, b, notes, not_sung in ((2.2, 2.95, (50, 57), 53), (3.2, 3.95, (53,), 57)):
            for note in notes:
                self.assertGreater(tone(robot, a, b, 2*hz(note+.08)), tone(robot, a, b, 2*hz(not_sung+.08))+6)
        self.assertLess(level(robot, 4.5, 6), 1e-3, "It has no notes there, whatever the singer does")
        self.assertLess(level(robot, 8.1, 8.9), 1e-3)

    def test_a_mic_that_follows_the_record_sings_its_measured_pitch(self):
        text = f"A leads {fixture.SONG}.full\n  voice = autotune\n  retune = 0ms\n  tune.follow = on\n"
        path = self.library / "Songs/Duet/analysis.json"
        analysis = json.loads(path.read_text())
        with self.assertRaisesRegex(AssertionError, "needs the measured pitch of Duet fixture"):
            run(self, text)
        # A quarter tone above C4, where no key has a note, and then a slide.
        steps = np.arange(fixture.SECONDS * 100) / 100
        line = np.interp(steps, (0, 5, 6, 16), (60.5, 60.5, 62.5, 62.5))
        path.write_text(json.dumps(dict(analysis, leadPitch=dict(stepMs=10, cents=[round(100*n) for n in line]))))
        dry = self.root / "dry.wav"
        fixture.stem(dry, fixture.tone(59, 2, 8))
        _, audio = run(self, text, "--mic", "A", "--input", f"A={dry}")
        for at, wanted in ((3, 60.5), (5.5, 61.5), (7, 62.5)):
            heard = audio["mic-A"][round((at-.05)*RATE):round((at+.05)*RATE)].mean(1)
            spectrum = np.abs(np.fft.rfft(heard * np.hanning(len(heard)), 1 << 19))
            self.assertAlmostEqual(69 + 12*np.log2(spectrum.argmax() * RATE / (1 << 19) / 440), wanted, delta=.1)


if __name__ == "__main__":
    unittest.main()
