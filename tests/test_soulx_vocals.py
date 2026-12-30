"""Exercise the desk's dry mic path and the optional local SoulX renderer."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
from unittest import TestCase
from unittest.mock import patch

import mido
import numpy as np
from scipy.io import wavfile

import soulx_vocals as sv
import timed_speech
import test_singing


class Singing(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(timed_speech, "ROOT", self.root / "private/linux-four/timed-speech"))
        self.enterContext(patch.dict(os.environ, KARAOKE_TEST_VOCALS=""))
        self.rows = [[["see", "you"], [[200, 600], [600, 1200]]],
                     [["see", "you"], [[1600, 2000], [2000, 2600]]]]
        self.guide = self.root / "guide.wav"
        self.song = {"guide": self.guide, "rows": {"lead": self.rows}}
        y = np.zeros(3*48000, "<i2")
        y[10000:20000] = 700
        timed_speech.install(self.guide, y)
        self.speech = timed_speech.take_path(self.guide, self.rows)

    def test_chord_unison_tempo_change_and_gap(self):
        file = mido.MidiFile(ticks_per_beat=480)
        track = file.add_track()
        track.extend([mido.Message("note_on", note=60),
                      mido.Message("note_on", note=60, channel=1),
                      mido.Message("note_on", note=64),
                      mido.Message("note_off", note=64, time=120),
                      mido.Message("note_off", note=60, channel=1, time=120),
                      mido.MetaMessage("set_tempo", tempo=1000000),
                      mido.Message("note_off", note=60, time=240)])
        file.save(self.root / "guide.mid")
        notes = sv.read_notes(self.root / "guide.mid")
        self.assertEqual(notes, [(0, 125, 64), (0, 250, 60), (0, 750, 60)])
        meta = sv.metadata([("see", 100, 600)], notes, 0, 1100, lambda _: "en_S-IY1")
        self.assertEqual(meta["note_pitch"], "0 60 0")
        self.assertEqual(meta["note_type"], "1 2 1")
        self.assertEqual(meta["phoneme"], "<SP> en_S-IY1 <SP>")
        self.assertEqual(meta["duration"], "0.1 0.5 0.5")
        with self.assertRaisesRegex(ValueError, "No matching MIDI note"):
            sv.metadata([("you", 850, 1000)], notes, 0, 1100, str)

    def test_partial_audition_stays_on_clock_and_is_opt_in(self):
        raw = np.rint(2400*np.sin(2*np.pi*180*np.arange(144000)/48000)).astype("<i2")
        timed_speech.install(self.speech, raw)
        batches = list(sv.phrases(self.rows, (1500, 2700)))
        self.assertEqual([len(cues) for cues in batches], [2])

        def generate(meta):
            seconds = sum(float(s) for s in meta["duration"].split())
            y = .02 + 1.4*np.sin(2*np.pi*240*np.arange(round(seconds*24000))/24000)
            return y.astype("f4")

        pcm = sv.render(3., batches, [(1600, 2600, 59)], str, generate)
        self.assertFalse(pcm[:48000].any())
        self.assertLessEqual(abs(pcm).max(), 32000)
        mixed = sv.audition(self.speech, pcm, 1500, 2700)
        np.testing.assert_array_equal(mixed[:72000], raw[:72000])
        np.testing.assert_array_equal(mixed[129600:], raw[129600:])
        self.assertGreater(mixed[84000:108000].std(), 1000)
        self.assertLess(abs(mixed[84000:108000].mean()), 10)
        alt = self.speech.with_suffix(".soulx.wav")
        timed_speech.install(alt, mixed)
        self.assertEqual(timed_speech.rehearsal_take(self.song), self.speech)
        with patch.dict(os.environ, KARAOKE_TEST_VOCALS="soulx"):
            self.assertEqual(timed_speech.rehearsal_take(self.song), alt)
            mic = test_singing.rehearsal_vocal(self.song)
            self.assertEqual(np.argmax(abs(np.fft.rfft(mic[84000:108000])))*2, 240)
            self.song["rows"]["lead"][0][1][0][0] += 1
            self.assertIsNone(timed_speech.rehearsal_take(self.song))

    def test_local_singer(self):
        if not os.environ.get("KARAOKE_TEST_SOULX"):
            self.skipTest("Provisioned by mise run test-soulx")
        from neural_voice import installed_voice
        voice = installed_voice()
        self.assertIsNotNone(voice)
        def read(words):
            return timed_speech.speak(voice, voice.styles, words)
        spoken = timed_speech.render(self.rows, 3., read)
        timed_speech.install(self.speech, spoken)
        midi = mido.MidiFile(ticks_per_beat=480)
        midi.add_track().extend([mido.Message("note_on", note=60),
                                 mido.Message("note_off", note=60, time=2880)])
        midi.save(self.root / "test.mid")
        (self.root / "song.json").write_text(json.dumps(dict(analysis="words.json", guide="guide.wav",
                                                            midi="test.mid", seconds=3)))
        (self.root / "words.json").write_text(json.dumps(dict(rows=self.rows)))
        cmd = ["scripts/sing-test-vocals", str(self.root), "--reference", "200..1200",
               "--span", "1500..2700", "--device", "cpu", "--steps", "6"]
        env = dict(os.environ, KARAOKE_DATA=str(self.root), OMP_NUM_THREADS="4")
        subprocess.run(cmd, check=True, env=env, timeout=300)
        rate, mic = wavfile.read(self.speech.with_suffix(".soulx.wav"))
        self.assertEqual((rate, len(mic)), (48000, len(spoken)))
        np.testing.assert_array_equal(mic[:72000], spoken[:72000])
        self.assertGreater(mic[80000:120000].std(), 500)
        self.assertGreater((mic.astype(float)-spoken)[80000:120000].std(), 500)
        replay = subprocess.run(cmd, check=True, env=env, timeout=60, stdout=subprocess.PIPE, text=True)
        self.assertNotIn("Rendered ", replay.stdout)
        np.testing.assert_array_equal(wavfile.read(self.speech.with_suffix(".soulx.wav"))[1], mic)
