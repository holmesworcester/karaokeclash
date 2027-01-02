"""Rehearsal timing, using a known consonant, vowel and release as the dry recording."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import connected_speech
import test_singing
import timed_speech as speech


def voice(words):
    # Repeatable 60 ms sibilant, 120 ms voiced vowel, then a final 40 ms burst.
    phones = [("s", 0, 1440), ("i", 1440, 4320), ("t", 4320, 5280)]
    t = np.arange(5280)/speech.RATE
    x = .13*np.sin(2*np.pi*200*t) + .04*np.sin(2*np.pi*400*t)
    x[:1440] = .08*np.sin(2*np.pi*5300*t[:1440])
    x[4320:] = .06*np.sin(2*np.pi*3700*t[4320:])
    return x.astype("f4"), [phones]*len(words)


class Timing(unittest.TestCase):
    def test_rehearsal_repeats_a_one_frame_flac_without_seeking_past_it(self):
        # A fast placed word can be shorter than the encoder's 4608-sample block.
        samples = (12000 * np.sin(np.arange(3989) * 2*np.pi*330/48000)).astype("<i2")
        duration = len(samples)/48000
        with tempfile.TemporaryDirectory() as work:
            guide = Path(work) / "meow.flac"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "s16le", "-ar", "48000", "-ac", "1",
                            "-i", "-", str(guide)], input=samples.tobytes(), check=True)
            phrases = [(guide, 0., duration, t, t+duration, t, t+duration) for t in (0., .25)]
            pcm = test_singing.recorded_vocal(dict(end=.5, recordedPhrases=phrases), None)
            for start in (0, 12000):
                np.testing.assert_array_equal(pcm[start:start+len(samples)], samples)
                self.assertFalse(pcm[start+len(samples):start+12000].any())

    def test_a_song_that_ends_early_cuts_the_loop_it_is_in_and_drops_later_ones(self):
        samples = (12000 * np.sin(np.arange(24000) * 2*np.pi*330/48000)).astype("<i2")
        with tempfile.TemporaryDirectory() as work:
            guide = Path(work) / "chant.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "s16le", "-ar", "48000", "-ac", "1",
                            "-i", "-", str(guide)], input=samples.tobytes(), check=True)
            # `end at bar` leaves passes that cross the end and passes wholly after it.
            phrases = [(guide, 0., .5, t, t+.5, t, t+.5) for t in (0., .5, 1.)]
            pcm = test_singing.recorded_vocal(dict(end=.75, recordedPhrases=phrases), None)
        self.assertEqual(len(pcm), 36000)
        np.testing.assert_array_equal(pcm[:24000], samples)
        np.testing.assert_array_equal(pcm[24000:], samples[:12000])

    def test_remove_bias_before_the_singers_are_added_together(self):
        # Pushed through the old 12 dB make-up, four biased holds can use the
        # entire master ceiling even in the absence of a musical signal.
        clock = np.arange(24000)/24000
        source = .065 + .08*np.sin(clock*2*np.pi*225)
        source[:2400] = source[21600:] = 0
        pcm = speech.finish(source, [(["hold"], [[100, 900]])]).astype(float)/32768
        self.assertFalse(pcm[:4800].any())
        self.assertFalse(pcm[43200:].any())
        hold = pcm[9600:38400]
        self.assertLess(abs(hold.mean()) * 4 * 10**(.6), .001)
        self.assertAlmostEqual(hold.std(), .08/np.sqrt(2), delta=.002)

    def test_connected_features_slow_down_in_the_vowel_and_keep_the_release(self):
        # A loud unvoiced burst, the centre of the vowel and a fading tail.
        f0 = np.zeros((1, 40), 'f4')
        f0[0, 12:24] = 200
        level = np.zeros(40)
        level[5:12], level[12:24], level[24:31] = .15, .08, .02
        wave = np.repeat(level, 300)*np.sin(np.arange(40*300)*np.pi/60)
        positions = connected_speech.timeline(["sit"], [[100, 1400]], np.array([5, 3, 3, 3, 6]), wave, f0)
        self.assertEqual(len(positions), 104)
        self.assertTrue(np.all(np.diff(positions) > 0))
        self.assertLess(positions[0], 6)
        self.assertGreater(positions[-1], 28)
        self.assertGreater(np.sum((positions >= 12) & (positions <= 24)), 75)

    def test_real_connected_reader_keeps_attacks_a_hold_and_a_rest(self):
        directory = Path(os.environ.get("KARAOKE_TTS_MODEL_DIR", speech.DATA / "private/linux-four/kokoro-v1"))
        if not (directory / "synth.onnx").exists() and not os.environ.get("KARAOKE_TEST_CONNECTED_SPEECH"):
            self.skipTest("Provisioned by mise run test-desk")
        styles = np.fromfile(directory / "am_echo.bin", "<f4").reshape(510, 1, 256)
        read = connected_speech.reader(directory, styles, 1.)
        rows = [(["you", "you", "you"], [[100, 550], [550, 1050], [1300, 2600]])]
        pcm = speech.finish(connected_speech.render(rows, 3., read, {}), rows)
        self.assertEqual(len(pcm), 144000)
        self.assertFalse(pcm[1050*48:1300*48].any())
        self.assertFalse(pcm[2600*48:].any())
        for a, b in [(140, 450), (650, 900), (1450, 1650), (2100, 2350)]:
            self.assertGreater(pcm[a*48:b*48].std(), 240)
        self.assertLess(abs(pcm.mean()), 5)

    def test_connected_take_recovers_an_unstressed_word_without_moving_the_next_one(self):
        calls = []

        def read(words, times):
            calls.append(words)
            rate = 265 if len(words) == 1 else 185
            t = np.arange(round((times[-1][1]-times[0][0])*24))/24000
            y = .08*np.sin(2*np.pi*rate*t)
            if len(words) == 2:
                y[:4800] = 0
            return (y + .05).astype("f4")

        rows = [(["the", "sun"], [[250, 450], [450, 950]])]
        pcm = speech.finish(connected_speech.render(rows, 1., read, {}), rows)
        self.assertEqual(calls, [["the", "sun"], ["the"]])
        for ms, pitch in [(270, 265), (470, 185)]:
            clip = pcm[ms*48:(ms+160)*48]
            self.assertGreater(clip.std(), 500)
            self.assertAlmostEqual(np.argmax(abs(np.fft.rfft(clip)))/.16, pitch, delta=5)

    def test_stretch_the_vowel_once_without_repeating_the_s_or_losing_the_t(self):
        pcm = speech.render([(["seat"], [[100, 1400]])], 1.5, voice)
        self.assertEqual(len(pcm), 72000)
        self.assertEqual(pcm.dtype, np.dtype("<i2"))
        self.assertFalse(pcm[:4700].any())
        self.assertFalse(pcm[-4700:].any())

        def peak(ms, length):
            a = pcm[ms*48:(ms+length)*48].astype(float)
            self.assertGreater(a.std(), 700)
            return np.argmax(abs(np.fft.rfft(a*np.hanning(len(a)))))*1000/length

        self.assertAlmostEqual(peak(115, 30), 5300, delta=40)
        for start in range(200, 1300, 100):
            self.assertAlmostEqual(peak(start, 100), 200, delta=5)
        self.assertAlmostEqual(peak(1365, 30), 3700, delta=40)

    def test_split_syllables_have_their_own_attacks_and_rests(self):
        def read(words):
            self.assertEqual(words, ("ree", "lee", "stop"))
            return voice(words)
        pcm = speech.render([(["Reeeee-", "LY", "stop"], [[50, 750], [750, 910], [1250, 1320]])],
                            1.5, read, {"reeeee-": "ree", "ly": "lee"})
        self.assertGreater(pcm[650*48:720*48].std(), 1000)
        self.assertGreater(pcm[760*48:810*48].std(), 1000)
        self.assertFalse(pcm[912*48:1248*48].any())
        self.assertGreater(pcm[1250*48:1320*48].std(), 700)
        self.assertFalse(pcm[1322*48:].any())

    def test_only_the_matching_rehearsal_uses_the_fitted_take(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(speech, "ROOT", folder/"fitted"))
        self.enterContext(patch.dict(os.environ, KARAOKE_TEST_VOCALS=""))
        guide = folder/"guide.wav"
        rows = [[["seat"], [[200, 1200]]]]
        song = dict(continuousGuide=guide, rows={"lead": rows}, recordedPhrases=[("unused",)])
        raw = np.zeros(72000, "<i2")
        raw[9600:14400] = 2500
        speech.install(guide, raw)
        key = speech.take_path(guide, rows)
        speech.install(key, speech.render(rows, 1.5, voice))
        archived = folder/"Media"/key.parent.name
        archived.parent.mkdir()
        archived.write_bytes(guide.read_bytes())
        self.assertEqual(speech.rehearsal_take(song), key)
        self.assertIsNone(speech.rehearsal_take(dict(song, rows={"lead": rows, "duet": rows})))
        self.assertIsNone(speech.rehearsal_take(dict(song, continuousGuide=None, guide=guide)))
        speech.install(guide, -raw)
        self.assertIsNone(speech.rehearsal_take(song))
        song["continuousGuide"] = archived
        self.assertGreater(test_singing.rehearsal_vocal(song)[30000:50000].std(), 500)
        np.testing.assert_array_equal(test_singing.prepare_vocal(song), raw)
        with patch.dict(os.environ, KARAOKE_TEST_VOCALS="original"):
            self.assertFalse(test_singing.rehearsal_vocal(song)[30000:50000].any())
        song["rows"]["lead"] = [[["seat"], [[200, 600]]]]
        self.assertIsNone(speech.rehearsal_take(song))
        self.assertFalse(test_singing.rehearsal_vocal(song)[30000:50000].any())

    def test_recover_a_quiet_cue_from_its_own_pronunciation(self):
        calls = []

        def read(words):
            calls.append(words)
            pcm, groups = voice(words)
            if len(words) > 1:
                groups[1] = []
            return pcm, groups

        rows = [(["seat", "it"], [[100, 450], [500, 650]])]
        pcm = speech.render(rows, .8, read)
        self.assertEqual(calls, [("seat", "it"), ("it",)])
        self.assertGreater(pcm[510*48:635*48].std(), 700)
        self.assertFalse(pcm[451*48:499*48].any())
        with self.assertRaisesRegex(ValueError, "overlapping cue"):
            speech.render([(["seat", "it"], [[100, 450], [400, 650]])], .8, read)

    def test_local_speech_model_holds_a_repeated_word_on_the_recording_clock(self):
        from neural_voice import installed_voice
        voice_model = installed_voice()
        if not voice_model:
            self.skipTest("Provisioned by mise run test-desk")
        read = lambda words: speech.speak(voice_model, voice_model.styles, words)
        rows = [(["you", "you", "you"], [[80, 540], [540, 1040], [1040, 2340]])]
        pcm = speech.render(rows, 2.5, read)
        for a, b in [(140, 390), (600, 840), (1300, 1600), (1900, 2200)]:
            self.assertGreater(pcm[a*48:b*48].std(), 350)
        self.assertFalse(pcm[2350*48:].any())
