"""Tune a wrong singer to the recorded one through the native float microphone input."""
import ctypes as C
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from scipy import signal

import lead_pitch
from audio import FP, PARAMS
from clip_clock import ClipClock
from desk_audio import DeskAudio
from library_songs import SongFolders
from song_builder_audio import vocal_score
from song_key import vocal_scale_mask

RATE = 48000
SECONDS = 6


def recorded(t):
    """A phrase in the manner of Song to the Siren: a slide up a fourth, a run down, a 6.2 Hz vibrato."""
    line = np.interp(t, (0, 1, 1.4, 2.6, 2.7, 2.8, 2.9, 6), (58, 58, 63, 63, 61.6, 60.3, 58.2, 58.2))
    return line + .55 * np.sin(2 * np.pi * 6.2 * t) * np.clip(t - .3, 0, 1)


def measured(sung=lambda t: True, seconds=SECONDS):
    steps = np.arange(0, seconds, lead_pitch.STEP_MS / 1000)
    return dict(stepMs=lead_pitch.STEP_MS, cents=[round(100 * recorded(t)) if sung(t) else None for t in steps])


def vowel(notes):
    phase = 2 * np.pi * np.cumsum(440 * 2 ** ((np.asarray(notes) - 69) / 12)) / RATE
    return sum(.12 / k * np.sin(k * phase) for k in range(1, 7)).astype("f4")


def pitch(pcm, near):
    """The note at every sample. `near` is roughly where it lies, to isolate the fundamental."""
    low, high = 440 * 2 ** ((near - 69 - 6) / 12), 440 * 2 ** ((near - 69 + 6) / 12)
    band = signal.sosfiltfilt(signal.butter(8, (low, high), "band", fs=RATE, output="sos"), pcm)
    hz = np.gradient(np.unwrap(np.angle(signal.hilbert(band)))) * RATE / (2 * np.pi)
    smooth = np.convolve(hz, np.hanning(481) / np.hanning(481).sum(), "same")
    return 69 + 12 * np.log2(np.maximum(smooth, 1) / 440)


def render(mic, sung, *, rubber=False, ms=0, follow=True, start=0., key="C major", chart=()):
    """Play a silent recording from `start` with this mic. The curve stays on the recording clock."""
    clip = dict(start=start, end=start + len(mic) / RATE, bpm=120, track="recording", leadPitch=sung,
                backingHarmonyMs=chart)
    audio = DeskAudio()
    try:
        audio.prepare_track(np.zeros(2 * round(clip["end"] * RATE), "i2"), None, clip)
        audio.call("stage_clock", *audio.clock_args(ClipClock(clip)))
        audio.call("launch_at", -1, 0)
        audio.call("transport", 0, 1)
        audio.call("live", 0, 1)
        mask = vocal_scale_mask(key)
        audio.call("config", 0, 0, b"", mask, 16 if rubber else 0, (C.c_float * len(PARAMS))(*(p[3] for p in PARAMS)))
        audio.call("live_vocals", 0, ms, bool(chart), mask)
        audio.call("mic_tone", 0, 0, 0, 0, 0, 0, 0, follow)
        audio.call("master", 0., 0)
        mic, out, inputs = np.ascontiguousarray(mic, "f4"), np.zeros((2, len(mic)), "f4"), (FP * 4)()
        for a in range(0, len(mic) - 255, 256):
            inputs[0] = mic[a:].ctypes.data_as(FP)
            audio.call("render", inputs, *(x[a:].ctypes.data_as(FP) for x in out), 256)
        return out.mean(0)
    finally:
        audio.close()


class FollowTheRecord(unittest.TestCase):
    t = np.arange(SECONDS * RATE) / RATE

    def distance(self, out, wanted, octave, inside=slice(RATE // 2, -RATE // 2)):
        return 100 * np.abs(pitch(out, 60 + octave) - octave - wanted)[inside]

    def test_the_meter_reads_the_written_line(self):
        for octave in (-12, 0, 12):
            self.assertLess(np.median(self.distance(vowel(recorded(self.t) + octave), recorded(self.t), octave)), 2)

    def test_a_steady_wrong_note_becomes_every_slide_and_wave_of_the_record(self):
        mic = vowel(np.full(len(self.t), 46.6))
        for rubber, typical, most in ((False, 3, 6), (True, 5, 25)):
            for ms in (0, 40, 200):
                with self.subTest(rubber=rubber, ms=ms):
                    off = self.distance(render(mic, measured(), rubber=rubber, ms=ms), recorded(self.t), -12)
                    self.assertLess(np.median(off), typical)
                    self.assertLess(np.percentile(off, 95), most)

    def test_the_key_flattens_the_same_phrase(self):
        mic = vowel(recorded(self.t) - 12)
        kept = self.distance(render(mic, measured()), recorded(self.t), -12)
        snapped = self.distance(render(mic, measured(), follow=False), recorded(self.t), -12)
        self.assertGreater(np.median(snapped), 5 * np.median(kept))

    def test_a_moving_singer_who_drifts_and_comes_late_is_corrected(self):
        late = recorded(np.maximum(0, self.t - .06)) - .55 * np.sin(2 * np.pi * 6.2 * (self.t - .06))
        sung = late - 12 + .8 * np.sin(2 * np.pi * .7 * self.t) + .25 * np.sin(2 * np.pi * 4.9 * self.t)
        for rubber, typical in ((False, 5), (True, 12)):
            with self.subTest(rubber=rubber):
                before = self.distance(vowel(sung), recorded(self.t), -12)
                after = self.distance(render(vowel(sung), measured(), rubber=rubber), recorded(self.t), -12)
                self.assertGreater(np.median(before), 45)
                self.assertLess(np.median(after), typical)

    def test_harmonies_sit_on_the_recorded_note_and_not_on_the_wrong_one_sung(self):
        def level(pcm, note):
            settled = pcm[2 * RATE:4 * RATE] * np.hanning(2 * RATE)
            spectrum, hz = abs(np.fft.rfft(settled)), np.fft.rfftfreq(len(settled), 1 / RATE)
            return spectrum[abs(hz - 440 * 2 ** ((note - 69) / 12)) < 4].max()
        # The record holds a C with a third above it. The singer is on a D, whose third would be an F.
        held = dict(stepMs=10, cents=[6000] * (SECONDS * 100))
        for octave in (0, -12):
            mic = vowel(np.full(len(self.t), 61.8 + octave))
            for rubber in (False, True):
                with self.subTest(octave=octave, rubber=rubber):
                    forced = render(mic, held, rubber=rubber, chart=[[0, 6000, [4]]])
                    third, wrong = level(forced, 64 + octave), level(forced, 65 + octave)
                    self.assertGreater(third, 20 * wrong)
                    self.assertGreater(third, .05 * level(forced, 60 + octave))
                    snapped = render(mic, held, rubber=rubber, chart=[[0, 6000, [4]]], follow=False)
                    self.assertGreater(level(snapped, 65 + octave), 20 * level(snapped, 64 + octave))

    def test_every_singer_keeps_their_own_octave(self):
        for octave in (-12, 0, 12):
            for rubber in (False, True):
                with self.subTest(octave=octave, rubber=rubber):
                    out = render(vowel(np.full(len(self.t), 59.4 + octave)), measured(), rubber=rubber)
                    self.assertLess(np.median(self.distance(out, recorded(self.t), octave)), 6)

    def test_the_line_stays_on_the_recording_clock_when_a_cut_starts_late(self):
        out = render(vowel(np.full(4 * RATE, 58.)), measured(), start=1.5)
        self.assertLess(np.median(self.distance(out, recorded(1.5 + self.t[:4 * RATE]), 0)), 3)

    def test_the_key_takes_over_in_a_long_rest(self):
        out = render(vowel(np.full(len(self.t), 60.4)), measured(lambda t: t < 1))
        rest = slice(round(4 * RATE), round(5.5 * RATE))
        self.assertLess(np.median(self.distance(out, np.full(len(self.t), 60.), 0, rest)), 5)


class Curve(unittest.TestCase):
    def test_a_phrase_waits_for_a_late_singer_and_is_ready_for_an_early_one(self):
        cents = [None] * 100 + [6000] * 50 + [None] * 40 + [6300] * 50 + [None] * 400
        curve = lead_pitch.curve(dict(stepMs=10, cents=cents))
        sung = np.array([c is not None for c in cents])
        np.testing.assert_allclose(curve[sung], [c / 100 for c in cents if c])
        self.assertTrue(np.isnan(curve[:50]).all())
        self.assertTrue((curve[50:170] == 60).all())  # Half a second early, then halfway through the short rest.
        self.assertTrue((curve[170:390] == 63).all())
        self.assertTrue(np.isnan(curve[390:]).all())

    def test_a_recording_without_a_measurement_has_no_curve(self):
        self.assertEqual(len(lead_pitch.curve(None)), 0)
        with self.assertRaisesRegex(ValueError, "10 ms"):
            lead_pitch.curve(dict(stepMs=5, cents=[6000]))

    def test_cleaning_drops_octave_slips_and_specks_and_bridges_short_losses(self):
        hz = np.full(200, 220.)
        strength, other = np.full(200, .9), hz.copy()
        hz[40:60] = 440.                       # An octave slip that WORLD does not share.
        strength[100:103] = 0                  # A dropout inside a held note.
        strength[150:190] = 0
        strength[165:169] = .9                 # A speck.
        cents = lead_pitch.cleaned(hz, strength, other)
        self.assertEqual({c for c in cents if c is not None}, {5700})
        silent = {i for i, c in enumerate(cents) if c is None}
        self.assertEqual(silent, {*range(40, 60), *range(150, 190)})

    def test_a_saved_cut_takes_its_own_part_of_the_line(self):
        record = dict(leadPitch=dict(stepMs=10, cents=list(range(600))))
        self.assertEqual(vocal_score(record, 1.5, 2)["leadPitch"]["cents"], list(range(150, 350)))
        self.assertNotIn("leadPitch", vocal_score({}, 1.5, 2))


TRACKER = """#!{python}
# Stands in for the analysis environment, which CI lacks. A guide holds the note it is asked for.
import json, os, sys
from pathlib import Path
_, script, flag, *jobs = sys.argv
assert flag == "--track"
for guide, output in zip(jobs[::2], jobs[1::2]):
    with open(os.environ["TRACKED"], "a") as log:
        print(guide, file=log)
    note = Path(guide).read_text()
    if note != "broken":
        Path(output).write_text(json.dumps([None] * 100 if note == "silent" else [None, *[int(note)] * 99]))
"""


class WholeLibrary(unittest.TestCase):
    """Songs in both of the library's formats, a recording's own folder and a saved version's vocal."""
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.library, self.recordings = self.root / "Karaoke", self.root / "recordings"
        for title, guide, extra in (("Slow", "6000", {}), ("Hummed", "silent", {}), ("Damaged", "broken", {}),
                                    ("Known", "6100", dict(leadPitch=dict(stepMs=10, cents=[1]))),
                                    ("No singer", "6200", dict(lyricTiming=dict(method="Instrumental edition")))):
            self.song(self.library / "Songs" / title, title, guide, extra)
        self.song(self.recordings / "slow", "Slow", "6000", {})
        folder = self.library / "Songs/Old"
        folder.mkdir()
        for name, guide in (("guide.wav", "6400"), ("hook.wav", "6500")):
            (folder / name).write_text(guide)
        (folder / "song.json").write_text(json.dumps(dict(id="old-1", key="old/full", title="Old", editions=[
            dict(id="old/full", guide="guide.wav"), dict(id="old/hook", guide="hook.wav"), dict(id="old/beat")]), indent=2))
        self.vocal = self.library / "History/Media/abc123"
        self.vocal.parent.mkdir(parents=True)
        self.vocal.write_text("6600")
        tracker = self.root / "python"
        tracker.write_text(TRACKER.format(python=sys.executable))
        tracker.chmod(0o755)
        self.log = self.root / "tracked"
        self.enterContext(patch.dict(os.environ, KARAOKE_ANALYSIS_PYTHON=str(tracker), TRACKED=str(self.log)))

    def song(self, folder, title, guide, extra):
        folder.mkdir(parents=True)
        (folder / "guide.wv").write_text(guide)
        (folder / "analysis.json").write_text(json.dumps(dict(title=title, **extra)))
        (folder / "song.json").write_text(json.dumps(dict(id=title.lower().replace(" ", "-"), title=title,
                                                          guide="guide.wv", analysis="analysis.json")))

    def run_it(self):
        self.log.write_text("")
        failed = lead_pitch.measure_library(self.library, self.recordings, [str(self.vocal)], self.root / "work", 2)
        return {str(p.relative_to(self.root)): why for p, why in failed.items()}, self.log.read_text().splitlines()

    def cents(self, path):
        pitch = json.loads((self.root / path).read_text()).get("leadPitch")
        return pitch and pitch["cents"][-1]

    def test_every_vocal_is_measured_once_and_the_failures_are_named(self):
        failed, tracked = self.run_it()
        self.assertEqual(failed, {"Karaoke/Songs/Hummed/guide.wv": "No sung pitch in the guide stem",
                                  "Karaoke/Songs/Damaged/guide.wv": "The trackers failed"})
        # Slow is in the library and in its recording folder. Known and No singer need nothing.
        self.assertEqual(len(tracked), 6)
        self.assertEqual(self.cents("Karaoke/Songs/Slow/analysis.json"), 6000)
        self.assertEqual(self.cents("recordings/slow/analysis.json"), 6000)
        self.assertEqual(self.cents("Karaoke/Songs/Known/analysis.json"), 1)
        for title in ("Hummed", "Damaged", "No singer"):
            self.assertIsNone(self.cents(f"Karaoke/Songs/{title}/analysis.json"))
        full, hook, beat = SongFolders(self.library).editions().values()
        self.assertEqual((full["leadPitch"]["cents"][-1], hook["leadPitch"]["cents"][-1]), (6400, 6500))
        self.assertNotIn("leadPitch", beat)
        self.assertEqual(lead_pitch.curve(full["leadPitch"])[50], 64)
        # The saved version finds the pitch of the vocal it was saved with, and keeps its own files.
        self.assertEqual(lead_pitch.archived(str(self.vocal))["cents"][-1], 6600)
        self.assertEqual(self.vocal.read_text(), "6600")
        self.assertIsNone(lead_pitch.archived(self.library / "Songs/Slow/guide.wv"))
        self.assertIsNone(lead_pitch.archived(None))

    def test_a_second_run_only_tries_what_is_left(self):
        self.run_it()
        (self.library / "Songs/Damaged/guide.wv").write_text("6700")
        failed, tracked = self.run_it()
        self.assertEqual([Path(p).parent.name for p in tracked], ["Damaged"])
        self.assertEqual(list(failed), ["Karaoke/Songs/Hummed/guide.wv"])
        self.assertEqual(self.cents("Karaoke/Songs/Damaged/analysis.json"), 6700)

    def test_an_edit_made_during_the_run_survives_and_a_new_vocal_is_left_for_the_next_one(self):
        measure = lead_pitch.measure

        def meanwhile(*args):
            result = measure(*args)
            path = self.library / "Songs/Slow/analysis.json"
            path.write_text(json.dumps(dict(json.loads(path.read_text()), rows=["a corrected lyric"])))
            (self.library / "Songs/Old/hook.wav").write_text("6900 ")
            return result

        with patch.object(lead_pitch, "measure", meanwhile):
            failed, _ = self.run_it()
        self.assertEqual(json.loads((self.library / "Songs/Slow/analysis.json").read_text())["rows"], ["a corrected lyric"])
        self.assertEqual(self.cents("Karaoke/Songs/Slow/analysis.json"), 6000)
        self.assertEqual(failed["Karaoke/Songs/Old/hook.wav"], "The guide stem changed while it was measured")
        full, hook, _ = SongFolders(self.library).editions().values()
        self.assertIn("leadPitch", full)
        self.assertNotIn("leadPitch", hook)


if __name__ == "__main__":
    unittest.main()
