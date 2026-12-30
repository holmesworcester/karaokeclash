"""Measure held carrier notes and harmonized vocal pitches in the desk's stereo output."""
import ctypes as C
import json
import os
import subprocess
from pathlib import Path
import sys
import tempfile
import time
import unittest
import wave

import numpy as np
from scipy import signal

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from audio import FP, PARAMS, SP
from desk import RUBBER_CHORD, CHORD_TUNE, TUNELET, TAL_VOCODER, VOCODER_HOLD
from desk_audio import DeskAudio


class HeldEffects(unittest.TestCase):
    rate = 48000

    def load_fixture(self, audio, key, score_notes, recorded):
        # D4/F4/A4, a long rest, then C4 (and another rest before wrap).
        notes = [(0.10, 0.23, 62), (0.10, 0.21, 65), (0.10, 0.20, 69),
                 (0.55, 0.68, 60)]
        if score_notes is not None:
            notes = score_notes
        axis = np.arange(self.rate) / self.rate
        side = np.zeros(self.rate)
        for start, end, pitch in notes:
            if recorded:
                hz = 440 * 2 ** ((pitch-69)/12)
                side += .12 * np.sin(2*np.pi*hz*axis) * ((axis >= start) & (axis < end))
            else:
                audio.call("note", key, start, end, pitch)
        stereo = np.repeat(np.rint(side * 32768).astype("i2"), 2)
        audio.call("score", key, 1, stereo.ctypes.data_as(SP) if recorded else None,
                   len(stereo) if recorded else 0)

    def render(self, voice, recorded=False, seek=0, rehearsal=False, controls=None, input_signal=None,
               score_notes=None, load_score=None, key=b"chords", stereo=False, backing_seconds=1,
               harmony_register=None, midi_hold=False):
        audio = DeskAudio()
        self.addCleanup(audio.close)
        song = dict(track="bed", start=0, end=backing_seconds, loop=True, bpm=120)
        if load_score is None:
            self.load_fixture(audio, key, score_notes, recorded)
        else:
            key = load_score(audio) or key
        audio.prepare_track(np.zeros(2*round(backing_seconds*self.rate), "i2"), None, song)
        audio.call("launch_at", -1, 0)
        values = (C.c_float * len(PARAMS))(*(p[3] for p in PARAMS))
        audio.call("config", 0, voice, key, 0, 8 if midi_hold else 0, values)
        if harmony_register is not None:
            audio.call("harmony_register", 0, harmony_register)
        if controls:
            for lane, knobs in controls.items():
                audio.call("vocoder", lane, *knobs[:4])
                if len(knobs) > 4:
                    audio.call("vocoder_shape", lane, *knobs[4:7])
                if len(knobs) > 7:
                    audio.call("glide", lane, knobs[7])
        t = np.arange(int(1.5*self.rate)) / self.rate
        vocal = (.075*np.sin(2*np.pi*190*t) + .025*np.sin(2*np.pi*380*t)).astype("f4")
        if input_signal is not None:
            vocal = input_signal(t).astype("f4")
        inputs = (FP * 4)()
        if rehearsal:
            pcm = np.rint(vocal[:self.rate] * 32768).astype("i2")
            audio.test_source(0, pcm, song, song)
            audio.call("test_lanes", 1)
        else:
            inputs[0] = vocal.ctypes.data_as(FP)
            audio.call("live", 0, 1)
        audio.call("transport", 1, round(seek*self.rate))
        audio.call("transport", 0, 1)
        left, right = np.zeros((2, len(t)), "f4")
        audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), len(t))
        if stereo:
            return left, right
        np.testing.assert_array_equal(left, right)
        return left

    def level(self, pcm, start, end, hz):
        segment = pcm[round(start*self.rate):round(end*self.rate)]
        t = np.arange(len(segment))/self.rate
        return abs(np.dot(segment*np.hanning(len(segment)), np.exp(-2j*np.pi*hz*t)))/len(t)

    @staticmethod
    def sung_vowel(t):
        # A voiced mic with energy across TAL's bass, mid and vowel bands.
        return sum(.085 * (.8/np.sqrt(h)*np.exp(-.5*((h*187-570)/370)**2)
                           + .4*np.exp(-.5*((h*187-1620)/210)**2))
                   * np.sin(2*np.pi*h*187*t) for h in range(1, 18))

    def test_reviewed_glide_follows_the_singer_under_a_stationary_high_chord(self):
        def load(audio):
            song = dict(bpm=120, start=0, end=1)
            layer = dict(source=[1], duration=1, notes=[[100, 700, 78]],
                         leadMelody=[[100, 300, 57], [300, 650, 64]])
            return audio.load_arrangements("reviewed", song, "", layer, {}, False, "").encode()

        def monitor(glide):
            return self.render(1, load_score=load, rehearsal=True,
                               controls={0: [100, 50, 5, 40, 0, 55, 0, glide]})

        bent, stepped = monitor(180), monitor(0)
        # An unchanged F-sharp5 must not steal the glide from the A3 to E4 phrase.
        self.assertGreater(self.level(bent, .20, .24, 277.18),
                           2*self.level(stepped, .20, .24, 277.18))
        for pcm in (bent, stepped):
            self.assertGreater(self.level(pcm, .38, .52, 329.63), .001)
            self.assertGreater(self.level(pcm, .38, .52, 739.99), .001)

    def test_default_midi_glide_joins_short_gaps_and_leaves_phrase_rests(self):
        # An ordinary imported score, with a drone under two short melody notes.
        notes = [(0, .16, 48), (.25, .55, 48), (0, .18, 69), (.25, .5, 76), (.85, .97, 67)]
        def breath(t):
            return np.random.default_rng(11).uniform(-.2,.2,t.size)
        for mode in (1, VOCODER_HOLD):
            default = self.render(mode, score_notes=notes, input_signal=breath)
            clipped = self.render(mode, score_notes=notes, input_signal=breath,
                                  controls={0: [100,50,5,40,0,55,0,0]})
            # The slide crosses C5 before the E5 onset. The input has no pitched notes.
            self.assertGreater(self.level(default,.178,.214,523.25),
                               2*self.level(clipped,.178,.214,523.25))
            self.assertGreater(self.level(default,.28,.44,659.25), .001)
            # The repeated C3 below the sliding notes also rings through its gap.
            self.assertGreater(self.level(default,.18,.245,130.81), .0008)
            if mode==1:
                np.testing.assert_allclose(default[30000:37000], clipped[30000:37000], atol=1e-7)

    def test_tal_keeps_scored_pitches_without_chromatic_stepping_over_bass_and_lead(self):
        # A held A2 under A4 followed by E5, with C#5 as an independent lead entry.
        # TAL accepts whole MIDI keys only, so default vocoder glide must not walk
        # chromatic keys like C5 through the gap in poly mode.
        def load(audio):
            for start, end, pitch in [(0,.60,45),(0,.20,69),(.30,.60,76)]:
                audio.call("note", b"chords", start, end, pitch)
            audio.call("lead_note", b"chords", .38, .56, 73)
            audio.call("score", b"chords", 1, None, 0)

        for rehearsal in (False, True):
            default = self.render(TAL_VOCODER, load_score=load, rehearsal=rehearsal, input_signal=self.sung_vowel)
            zero_glide = self.render(TAL_VOCODER, load_score=load, rehearsal=rehearsal, input_signal=self.sung_vowel,
                                     controls={0:[100,50,5,40,0,55,0,0]})
            # No chromatic C5 stair-stepping in the 100 ms gap before E5.
            self.assertAlmostEqual(self.level(default,.224,.266,523.25),
                                   self.level(zero_glide,.224,.266,523.25), delta=1e-4)
            self.assertGreater(self.level(default,.206,.295,110), .003)
            for hz in (110, 554.37, 659.25):
                self.assertGreater(self.level(default,.412,.544,hz), .001)
            self.assertLess(self.level(default,.64,.79,554.37), .0008)

    def test_tal_compensates_filterbank_delay_for_crisp_arps_and_chorus(self):
        # Fast 8th-note jump (D3 -> B4) with default 100 ms glide and both chorus off/on:
        # notes must arrive on the beat (not 12-20 ms late) with no pre-ring in rests
        # and no chromatic stair-stepping before the transition.
        rng = np.random.default_rng(7)
        mod = lambda t: (.12 * (2 * ((150 * t) % 1) - 1) + .06 * rng.standard_normal(len(t))).astype("f4")

        def band(sig, center, lo, hi):
            c = round(center * self.rate)
            h = round(.008 * self.rate)
            seg = sig[c - h:c + h] * np.hanning(2 * h)
            spec = abs(np.fft.rfft(seg, n=4096))
            freqs = np.fft.rfftfreq(4096, 1 / self.rate)
            return float(np.sqrt(np.sum(spec[(freqs >= lo) & (freqs <= hi)]**2)))

        for chorus_val in (0.0, 1.0):
            with self.subTest(chorus=chorus_val):
                def load(audio, ch=chorus_val):
                    audio.call("note", b"arp", .30, .54, 50)
                    audio.call("note", b"arp", .54, .78, 71)
                    audio.call("score", b"arp", 1, None, 0)
                    for i, p in enumerate(audio.tal_parameters(0)):
                        if p.name == b"chorus":
                            audio.call("tal_set", 0, i, ch)
                        elif p.name == b"enveloperelease":
                            audio.call("tal_set", 0, i, 0.0)
                    return b"arp"

                left, right = self.render(TAL_VOCODER, load_score=load, input_signal=mod, stereo=True)
                stereo_band = lambda center, lo, hi: float(np.hypot(band(left, center, lo, hi), band(right, center, lo, hi)))
                mono = .5 * (left + right)
                # No pre-ring during the rest before 0.30 s.
                self.assertLess(np.max(np.abs(mono[:round(.298 * self.rate)])), 1e-6)
                # Rest -> D3 onset reaches half steady-state RMS within 4 ms of 0.30 s.
                ref_rms = np.sqrt(np.mean(mono[round(.38 * self.rate):round(.48 * self.rate)]**2))
                on_ms = next((dt for dt in np.arange(-2, 25, .5)
                              if np.sqrt(np.mean(mono[round((.30 + dt/1000)*self.rate) - 48:
                                                      round((.30 + dt/1000)*self.rate) + 48]**2)) >= .5 * ref_rms), None)
                self.assertIsNotNone(on_ms)
                self.assertLessEqual(on_ms, 4.0)
                # D3 -> B4 crosses 50% B4 (470..520 Hz) within +-5 ms of 0.54 s.
                ref_b4 = stereo_band(.565, 470, 520)
                base_b4 = stereo_band(.515, 470, 520)
                cross_ms = next((dt for dt in np.arange(-12, 25, .5)
                                 if (stereo_band(.54 + dt/1000, 470, 520) - base_b4) / (ref_b4 - base_b4 + 1e-9) >= .5), None)
                self.assertIsNotNone(cross_ms)
                self.assertAlmostEqual(cross_ms, 0.0, delta=5.0)
                # D3's 2nd harmonic (275..315 Hz) stays strong right up to the beat (no 100 ms early glide collapse).
                self.assertGreater(stereo_band(.50, 275, 315), .6 * stereo_band(.42, 275, 315))

    def test_tal_mono_portamento_glides_across_short_gaps(self):
        # Mono mode still bridges short gaps so TAL's own continuous Portamento slides smoothly.
        def run(portamento):
            def load(audio):
                audio.call("note", b"mono", .10, .26, 57)
                audio.call("note", b"mono", .30, .65, 69)
                audio.call("score", b"mono", 1, None, 0)
                for i, p in enumerate(audio.tal_parameters(0)):
                    if p.name == b"polymode":
                        audio.call("tal_set", 0, i, 0.0)
                    elif p.name == b"_portamento":
                        audio.call("tal_set", 0, i, portamento)
                return b"mono"

            return self.render(TAL_VOCODER, load_score=load, input_signal=self.sung_vowel)

        snapped = run(0.0)
        glided = run(0.35)
        # Immediately after 0.30 s, snapped is already at A4 (440 Hz), while portamento
        # smoothly glides up through E4 (329.63 Hz) and settles on A4 by 0.50 s.
        self.assertGreater(self.level(snapped, .31, .36, 440.0), 10 * self.level(glided, .31, .36, 440.0))
        self.assertGreater(self.level(glided, .32, .42, 329.63), 10 * self.level(snapped, .32, .42, 329.63))
        self.assertGreater(self.level(glided, .50, .62, 440.0), .01)

    def test_tal_follows_a_change_of_vowel_across_octave_shifts(self):
        # Move the vocal resonance from 660 to 1760 Hz without changing the
        # singer's vibrato or the scored pitch.
        def vowel(t):
            cycles = 220*t + .09*np.sin(2*np.pi*5*t)
            center = np.where(t < .5, 660, 1760)
            return sum(.10*(.13/h + np.exp(-.5*((220*h-center)/170)**2))
                       * np.sin(2*np.pi*h*cycles) for h in range(1, 25))

        def vowel_ratio(segment):
            power = abs(np.fft.rfft(segment*np.hanning(len(segment))))**2
            hz = np.fft.rfftfreq(len(segment), 1/self.rate)
            return power[(hz>1450) & (hz<2050)].sum() / power[(hz>400) & (hz<1000)].sum()

        for pitch in (45, 69):
            wet = self.render(TAL_VOCODER, score_notes=[(0, 1, pitch)], input_signal=vowel)
            self.assertGreater(vowel_ratio(wet[32000:46000]), 20*vowel_ratio(wet[8000:22000]))
            self.assertGreater(self.level(wet,.2,.44,440*2**((pitch-69)/12)), .001)

    def test_vocoder_levels_the_mic_before_applying_the_output_fader(self):
        # The regular strip compressor is off in render(). Compare identical
        # vowels 24 dB apart, then check the actual stereo return sample by sample.
        from song_builder_desk import install_scores
        for mode, builder in ((1, False), (VOCODER_HOLD, False), (TAL_VOCODER, False), (1, True)):
            with self.subTest(mode=mode, builder=builder):
                def output(level, fader):
                    def setup(audio):
                        if builder:
                            install_scores(audio, {"chords": dict(builderNotes=[[0, 1, 62, 62, 0, .5]],
                                                                  builderEffects=[], downbeats=[0, 2], bpm=120)})
                        else:
                            self.load_fixture(audio, b"chords", [(0, 1, 62)], False)
                        audio.call("mic_volume", 0, fader)
                    pcm = self.render(mode, load_score=setup, stereo=True,
                                      input_signal=lambda t: level*self.sung_vowel(t))
                    return np.asarray(pcm)[:, 24000:43200]

                quiet = output(.125, 1)
                loud = output(2, 1)
                self.assertGreater(quiet.std(), .001)
                self.assertLess(abs(20*np.log10(loud.std()/quiet.std())), 2)
                np.testing.assert_allclose(output(.125, .25), quiet*.25, atol=1e-6)
                np.testing.assert_array_equal(output(2, 0), 0)
                # A signal below the default room floor must not be lifted.
                self.assertLess(output(.01, 1).std(), quiet.std()*.05)

    def test_tal_level_scales_only_the_wet_chord_and_scored_bass(self):
        def score(audio):
            for pitch in (55, 62, 65):
                audio.call("note", b"chords", 0, 1, pitch)
            audio.call("bass_note", b"chords", 0, 1, 38)
            audio.call("score", b"chords", 1, None, 0)

        for rehearsal in (False, True):
            def render(mode, mix):
                pcm = self.render(mode, load_score=score, rehearsal=rehearsal,
                                  controls={0: (mix, 50, 5, 40)})
                return pcm[self.rate//5:self.rate*4//5]
            dry = render(0, 100)
            wet = render(TAL_VOCODER, 100)
            self.assertGreater(np.std(wet-dry), .025)
            np.testing.assert_array_equal(render(TAL_VOCODER, 0), 0)
            np.testing.assert_allclose(render(TAL_VOCODER, 50), wet/2, atol=1e-6)

    def test_tal_source_vocal_mixes_the_selected_singer_independently_of_the_stereo_return(self):
        def output(voice, source, wet, rehearsal, *, lane=0, score=True):
            def setup(audio):
                if score:
                    self.load_fixture(audio, b"chords", [(0, 1, 69)], False)
                audio.call("tal_source_level", lane, source)
                chorus = next(i for i, p in enumerate(audio.tal_parameters(0)) if p.name == b"chorus")
                audio.call("tal_set", 0, chorus, 1)
            pcm = self.render(voice, rehearsal=rehearsal, input_signal=self.sung_vowel,
                              load_score=setup, controls={0: (wet, 50, 5, 40)}, stereo=True)
            return np.asarray(pcm)[:, 9600:33600]

        for rehearsal in (False, True):
            with self.subTest(rehearsal=rehearsal):
                dry = output(0, 0, 100, rehearsal)
                wet = output(TAL_VOCODER, 0, 100, rehearsal)
                self.assertGreater(dry.std(), .03)
                self.assertGreater((wet[0] - wet[1]).std(), .002)
                both = output(TAL_VOCODER, 65, 40, rehearsal)
                np.testing.assert_allclose(both, .65 * dry + .4 * wet, atol=2e-6)
                np.testing.assert_allclose(output(TAL_VOCODER, 100, 0, rehearsal), dry, atol=1e-6)
                np.testing.assert_allclose(output(TAL_VOCODER, 100, 100, rehearsal, lane=1), wet, atol=1e-6)
                np.testing.assert_allclose(output(TAL_VOCODER, 65, 100, rehearsal, score=False), .65 * dry, atol=1e-6)

    def test_strict_vst_excludes_dry_pitch_and_sibilants_on_live_and_test_vocals(self):
        def mic(t):
            return sum(a*np.sin(2*np.pi*f*t) for a, f in ((.1,193),(.05,579),(.025,6301)))

        for rehearsal in (False, True):
            args = dict(score_notes=[(0,1,69)], rehearsal=rehearsal)
            wet = self.render(TAL_VOCODER, input_signal=mic, **args)
            inverse = self.render(TAL_VOCODER, input_signal=lambda t: -mic(t), **args)
            # Inverting the mic inverts any dry path. TAL's band envelopes are
            # polarity invariant, including while its filters are opening.
            np.testing.assert_allclose(wet, inverse, atol=2e-6)
            self.assertGreater(self.level(wet,.2,.8,440), .001)
            dry = self.render(0, input_signal=mic, **args)
            for hz in (193, 579, 6301):
                self.assertLess(self.level(wet,.2,.8,hz), .001*self.level(dry,.2,.8,hz))
            np.testing.assert_array_equal(self.render(TAL_VOCODER, input_signal=np.zeros_like, **args), 0)
            np.testing.assert_array_equal(self.render(TAL_VOCODER, input_signal=mic,
                                                     score_notes=[], rehearsal=rehearsal), 0)

    def test_switch_from_dry_clears_delay_reverb_and_hear_bypass(self):
        audio = DeskAudio()
        self.addCleanup(audio.close)
        self.assertTrue(audio.call("tal_ready", 0))
        t = np.arange(self.rate)/self.rate
        mic = self.sung_vowel(t).astype("f4")
        inputs = (FP * 4)()
        inputs[0] = mic.ctypes.data_as(FP)
        values = (C.c_float * len(PARAMS))(*(p[3] for p in PARAMS))
        values[5], values[6], values[7] = 60, 70, 80

        def render():
            left, right = np.zeros((2, self.rate), "f4")
            audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), len(left))
            return left

        audio.call("config", 0, 0, b"missing", 0, 3, values)
        audio.prepare_track(np.zeros(2 * self.rate, "i2"), None, dict(start=0, end=1, loop=True, bpm=120))
        audio.call("launch_at", -1, 0)
        audio.call("transport", 0, 1)
        audio.call("live", 0, 1)
        audio.call("reverb", 0, .6)
        self.assertGreater(render().std(), .01)
        # A character audition still pending when the strip enters strict mode
        # must not overwrite the muted return with its recorded sample.
        audio.call("sample", 1, mic.ctypes.data_as(FP), len(mic))
        self.assertTrue(audio.call("hear", 0, 1))
        audio.call("config", 0, TAL_VOCODER, b"missing", 0, 3, values)
        np.testing.assert_array_equal(render(), 0)

    def test_stopped_transport_keeps_live_mics_and_scored_effects_silent(self):
        t = np.arange(self.rate) / self.rate
        # Both room pickup and active singing must stay silent while no song plays.
        room = np.random.default_rng(5).normal(0, 10**(-58/20), self.rate).astype("f4")
        sung = (room + self.sung_vowel(t)).astype("f4")
        for voice in (0, 1, VOCODER_HOLD, TAL_VOCODER, CHORD_TUNE):
            with self.subTest(voice=voice):
                audio = DeskAudio()
                self.addCleanup(audio.close)
                self.load_fixture(audio, b"chords", [(0, .95, 57), (0, .95, 64)], False)
                values = (C.c_float * len(PARAMS))(*(p[3] for p in PARAMS))
                audio.call("config", 0, voice, b"chords", 0, 4, values)
                audio.call("live", 0, 1)

                def render(mic):
                    left, right = np.zeros((2, self.rate), "f4")
                    inputs = (FP * 4)(mic.ctypes.data_as(FP))
                    audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), len(left))
                    return left

                np.testing.assert_array_equal(render(room), 0)
                np.testing.assert_array_equal(render(sung), 0)
                # Once playback starts, the live mic sounds on the score clock.
                audio.prepare_track(np.zeros(2 * self.rate, "i2"), None, dict(start=0, end=1, loop=True, bpm=120))
                audio.call("launch_at", -1, 0)
                audio.call("transport", 0, 1)
                self.assertGreater(render(sung)[12000:].std(), .005)
                # Stopping transport immediately silences the live mic again.
                audio.call("transport", 0, 0)
                np.testing.assert_array_equal(render(sung), 0)

    def test_tal_native_controls_reach_the_audio_processor_on_one_mic(self):
        def render(params, lane=0, stereo=False):
            def setup(audio):
                self.load_fixture(audio, b"chords", [(0, .9, 69)], False)
                for i, p in enumerate(audio.tal_parameters(lane)):
                    if p.name in params:
                        audio.call("tal_set", lane, i, params[p.name])
            pcm = self.render(TAL_VOCODER, load_score=setup, input_signal=self.sung_vowel, stereo=stereo)
            return np.asarray(pcm)[..., 12000:30000]
        base = render({})
        self.assertGreater(base.std(), .02)
        np.testing.assert_array_equal(render({b"volume": 0}), 0)
        np.testing.assert_array_equal(render({b"Bypass": 1}), 0)
        np.testing.assert_allclose(render({b"volume": 0}, lane=2), base, atol=1e-6)
        self.assertGreater((render({b"vocoderband04": 0})-base).std(), .002)
        left, right = render({b"chorus": 1}, stereo=True)
        self.assertGreater((left-right).std(), .002)
        # Even old client writes cannot route external audio into this patch.
        for mode in (1/3, 2/3, 1):
            np.testing.assert_allclose(render({b"inputmode": mode, b"sidechain": 1}), base, atol=1e-6)
        np.testing.assert_array_equal(render({b"sawvolume": 0}), 0)
        pulse = render({b"sawvolume": 0, b"pulsevolume": .45})
        self.assertGreater(pulse.std(), .01)
        self.assertGreater((pulse-base).std(), .02)
        self.assertGreater((render({b"sawtune": .25})-base).std(), .02)
        for transpose, pitch in ((0, 220), (1/3, 440), (2/3, 880), (1, 1760)):
            note = render({b"osctranspose": transpose})
            spectrum = abs(np.fft.rfft((note-note.mean())*np.hanning(len(note))))
            self.assertAlmostEqual(np.argmax(spectrum)*self.rate/len(note), pitch, delta=3)
        # Switching to mono in the block that starts a note must keep it sounding.
        self.assertGreater(render({b"polymode": 0}).std(), .02)

    def test_tal_modulator_highpass_rejects_plosives_without_ducking_vowel(self):
        # A close-mic'd singer's 55 Hz plosive or handling bump must neither open
        # TAL on its own nor trip the pre-TAL 20:1 leveler to duck the sung vowel.
        def plosive(t):
            burst = (t >= .35) & (t < .55)
            return np.where(burst, .55 * np.sin(2 * np.pi * 55 * t), 0.0)

        args = dict(score_notes=[(0, 1, 69)], rehearsal=False)
        vowel = self.render(TAL_VOCODER, input_signal=self.sung_vowel, **args)
        rumble = self.render(TAL_VOCODER, input_signal=plosive, **args)
        with_plosive = self.render(TAL_VOCODER, input_signal=lambda t: self.sung_vowel(t) + plosive(t), **args)
        window = slice(round(.40 * self.rate), round(.54 * self.rate))
        vowel_rms = float(np.sqrt(np.mean(vowel[window] ** 2)))
        rumble_rms = float(np.sqrt(np.mean(rumble[window] ** 2)))
        mixed_rms = float(np.sqrt(np.mean(with_plosive[window] ** 2)))
        self.assertGreater(vowel_rms, .02)
        self.assertLess(rumble_rms, .08 * vowel_rms)
        self.assertGreater(mixed_rms, .85 * vowel_rms)
        self.assertLess(mixed_rms, 1.15 * vowel_rms)

    def test_missing_tal_mutes_only_its_strip(self):
        # Load the desk in a fresh process, before the host opens its module.
        script = """
from test_held_effects import CHORD_TUNE, TAL_VOCODER, DeskAudio, HeldEffects, np
audio = DeskAudio()
assert not audio.call("tal_ready", 0)
audio.close()
h = HeldEffects()
try:
    assert np.max(abs(h.render(0))) > .05
    assert np.max(abs(h.render(TAL_VOCODER))) == 0
    assert np.max(abs(h.render(CHORD_TUNE))) > .01
finally:
    h.doCleanups()
"""
        subprocess.run([sys.executable, "-c", script], check=True,
                       env={**os.environ, "KARAOKE_TAL_VST3": "/missing/TAL-Vocoder-2.so"})

    def test_tal_obeys_midi_hold_for_repeated_stabs_over_a_continuous_vowel(self):
        # The first two short synth attacks on We Found Love, plus a closer
        # retrigger to check that Glide=0 also leaves short rests silent.
        notes = [(.182,.336,70), (.539,.677,70), (.76,.92,70)]
        for rehearsal in (False, True):
            args = dict(input_signal=self.sung_vowel, score_notes=notes, rehearsal=rehearsal,
                        controls={0:(100,50,5,0,0,55,0,0)})
            clipped = self.render(TAL_VOCODER, **args)
            held = self.render(TAL_VOCODER, midi_hold=True, **args)
            for start, end in ((.36,.52),(.69,.75)):
                gap = slice(round(start*self.rate), round(end*self.rate))
                np.testing.assert_array_equal(clipped[gap], 0)
                self.assertGreater(held[gap].std(), .001)
            for start in (.21,.56,.80):
                self.assertGreater(clipped[round(start*self.rate):round((start+.07)*self.rate)].std(), .001)

    def test_builder_hold_uses_each_parts_own_chord_on_pickup_and_releases_in_the_break(self):
        from song_builder_desk import install_scores

        def load(audio):
            # Two isolated attacks, each with a pickup and a long sung release.
            install_scores(audio, {"duet": dict(
                builderNotes=[[.20,.26,60,60,0.,1.], [.60,.68,67,67,0.,1.]],
                builderEffects=[[.05,.35,.35,0,0,0], [.46,.80,.80,0,0,0]],
                downbeats=[0.,1.], bpm=240)})
            return b"duet"

        for rehearsal in (False, True):
            args = dict(load_score=load, input_signal=self.sung_vowel, rehearsal=rehearsal,
                        controls={0:(100,50,5,0,0,55,0,80)})
            normal = self.render(TAL_VOCODER, **args)
            held = self.render(TAL_VOCODER, midi_hold=True, **args)
            for start, end in ((.09,.18), (.29,.34), (.49,.58), (.72,.79)):
                self.assertGreater(held[round(start*self.rate):round(end*self.rate)].std(), .001)
            for start, end in ((.38,.44), (.84,.97)):
                np.testing.assert_array_equal(held[round(start*self.rate):round(end*self.rate)], 0)
            np.testing.assert_array_equal(normal[:round(.18*self.rate)], 0)
            self.assertGreater(self.level(held,.49,.58,392), self.level(held,.49,.58,261.626))

    def test_tal_tied_notes_do_not_restart_the_carrier(self):
        single = [(0,.8,52),(0,.8,59),(0,.8,64)]
        repeated = [(a,b,p) for a,b in [(0,.295),(.30,.8)] for p in (52,59,64)]
        sustained = self.render(TAL_VOCODER, score_notes=single)
        retriggered = self.render(TAL_VOCODER, score_notes=repeated)
        np.testing.assert_allclose(sustained[9600:30000], retriggered[9600:30000], atol=1e-6)

    def test_vocoder_hold_keeps_the_chord_and_switches_on_the_next_attack(self):
        hold = self.render(VOCODER_HOLD)
        clear = self.render(1)
        for hz in (293.665, 349.228, 440):
            self.assertGreater(self.level(hold, .33, .49, hz), .00025)
            self.assertLess(self.level(clear, .33, .49, hz), .00003)
        for start, end in ((.75,.98), (1.005,1.095)):
            self.assertGreater(self.level(hold, start, end, 261.626), .00025)
        self.assertLess(self.level(hold,.8,.98,440), .00006)

    def test_midi_hold_voices_repeated_notes_as_one_sustain_with_a_live_vocoder(self):
        def listen(spans):
            notes = [(a, b, key) for a, b in spans for key in (57, 64)]
            return self.render(1, score_notes=notes, midi_hold=True)

        held = listen([(.1, .8)])
        pulsed_score = listen([(.1, .18), (.35, .43), (.6, .68)])
        np.testing.assert_allclose(pulsed_score, held, atol=1e-6)
        for hz in (220, 329.63):
            self.assertGreater(self.level(pulsed_score, .46, .58, hz), .00025)

    def test_harmonizers_sing_the_scored_chord_and_preserve_a_single_sibilant(self):
        t = np.arange(round(self.rate*1.5))/self.rate
        noise = np.random.default_rng(2).normal(size=len(t))
        hiss = .11*signal.sosfilt(signal.butter(3, (4900, 9200), fs=self.rate,
                                               btype="bandpass", output="sos"), noise)
        syllable = self.sung_vowel(t)*(t < .65) + hiss*((t > .66) & (t < .84))
        chord = [(0, 1, key) for key in (62, 65, 69)]
        for mode, rehearsal in ((TUNELET,False), (TUNELET,True), (CHORD_TUNE,False), (CHORD_TUNE,True),
                                (RUBBER_CHORD,False), (RUBBER_CHORD,True)):
            args = dict(score_notes=chord, input_signal=lambda _: syllable, rehearsal=rehearsal)
            wet = self.render(mode, **args)
            for hz in (293.665, 349.228, 440):
                self.assertGreater(self.level(wet, .2, .51, hz), .003 if mode==TUNELET else .001)
            self.assertLess(self.level(wet, .2, .51, 187), .0001)
            original = syllable[32160:38560]
            returned = wet[32160:41000]
            corr = signal.correlate(returned, original, "valid")
            lag = np.argmax(corr)
            similarity = corr[lag]/(np.linalg.norm(original)*np.linalg.norm(returned[lag:lag+len(original)]))
            self.assertGreater(similarity, .8)
            self.assertLess(np.max(abs(wet[45000:47500])), .00002)
            np.testing.assert_array_equal(self.render(mode, controls={0:(0,50,5,40)}, **args), 0)
            np.testing.assert_array_equal(self.render(mode, score_notes=[], rehearsal=rehearsal), 0)

    def test_rubber_chord_compare_and_blend_work_on_live_and_test_vocals(self):
        def render(mix, rehearsal, lane=0, score=True):
            def setup(audio):
                if score:
                    self.load_fixture(audio, b"chords", [(0, 1, k) for k in (55, 60, 64)], False)
                audio.call("rubber_chord", lane, mix, 3, 2, 10, 12, True)
            return np.asarray(self.render(RUBBER_CHORD, load_score=setup, rehearsal=rehearsal,
                                          input_signal=self.sung_vowel, stereo=True))[:, 12000:42000]

        for rehearsal in (False, True):
            with self.subTest(rehearsal=rehearsal):
                dry = render(0, rehearsal)
                original = self.render(0, rehearsal=rehearsal, input_signal=self.sung_vowel)[12000:42000]
                np.testing.assert_allclose(dry, np.stack((original, original)), atol=1e-6)
                wet = render(100, rehearsal)
                self.assertGreater(np.std(wet[0] - wet[1]), .005)
                np.testing.assert_allclose(render(35, rehearsal), .65*dry + .35*wet, atol=2e-6)
                np.testing.assert_array_equal(render(100, rehearsal, score=False), 0)
                np.testing.assert_allclose(render(0, rehearsal, score=False), dry, atol=1e-6)
        np.testing.assert_array_equal(render(0, False, lane=1), render(100, False, lane=1))

    def test_rubber_chord_voice_count_tone_spread_drive_and_formants_reach_audio(self):
        def output(voices=4, tone=0, spread=0, drive=0, preserve=True):
            def setup(audio):
                self.load_fixture(audio, b"chords", [(0, 1, k) for k in (55, 60, 64, 67)], False)
                audio.call("rubber_chord", 0, 100, voices, tone, spread, drive, preserve)
            return np.asarray(self.render(RUBBER_CHORD, input_signal=self.sung_vowel,
                                          load_score=setup, stereo=True))[:, 12000:42000]

        def treble(pair):
            x = pair.mean(axis=0)
            return np.linalg.norm(np.fft.rfft(np.hanning(len(x))*x, n=48000)[2250:])

        default = output()
        np.testing.assert_array_equal(default[0], default[1])
        solo = output(voices=1)
        self.assertGreater(self.level(solo[0], .1, .5, 196), .003)
        self.assertLess(self.level(solo[0], .1, .5, 329.63),
                        self.level(default[0], .1, .5, 329.63) / 10)
        self.assertGreater(treble(output(tone=9)), 2*treble(output(tone=-12)))
        wide = output(spread=15)
        self.assertGreater(np.std(wide[0] - wide[1]), .01)
        driven = output(drive=24)
        self.assertLess(np.max(abs(driven)), np.max(abs(default)))
        self.assertGreater(treble(driven), 2*treble(default))
        self.assertGreater(np.std(output(preserve=False) - default), .005)

    def test_rubber_band_changes_scored_voices_while_the_singer_moves(self):
        notes = [(0, .5, k) for k in (55, 60, 64, 67)] + [(.5, 1., k) for k in (57, 60, 65)]
        def singer(t):
            return self.sung_vowel(np.where(t < .5, t, .5 + (t - .5) * 1.2))
        pcm = self.render(RUBBER_CHORD, input_signal=singer, score_notes=notes)
        for start, stop, keys in ((.20, .47, (55, 60, 64, 67)), (.72, .99, (57, 60, 65))):
            for key in keys:
                hz = 440 * 2**((key - 69)/12)
                fundamental = self.level(pcm, start, stop, hz)
                self.assertGreater(fundamental, .0005, key)
                self.assertGreater(fundamental + self.level(pcm, start, stop, 2 * hz), .002, key)
        self.assertLess(self.level(pcm, .72, .99, 329.628), .0005)

    def test_rubber_chord_attacks_at_the_scored_pitch_after_silence_without_dry_onset(self):
        # Speaking/chanting phrases after silence (as in Technologic) must enter
        # directly on the scored pitch rather than leaking the normal voice first
        # and bending up once pitch tracking catches up.
        target_key = 55  # G3 (196 Hz), matching initialSpeechNote (worst-case 0 st fallback)
        target_hz = 440 * 2**((target_key - 69) / 12)
        for source_hz in (115.0, 77.0):
            with self.subTest(source_hz=source_hz):
                def phrase(t):
                    env = np.clip((t - .30) / .003, 0, 1) * (t < .75)
                    phase = 2 * np.pi * source_hz * np.maximum(0, t - .30)
                    return env * sum(.08 * np.sin(h * phase) / h for h in range(1, 14))

                pcm = self.render(RUBBER_CHORD, input_signal=phrase,
                                  score_notes=[(0, 1.0, target_key)],
                                  harmony_register=0,
                                  controls={0: (100, 50, 5, 40, 0, 55, 0, 0)})
                onset = round(.30 * self.rate)
                audible = np.flatnonzero(np.abs(pcm[onset:]) > .012)
                self.assertGreater(len(audible), 0)
                first = onset + int(audible[0])
                self.assertLess((first - onset) / self.rate, .045)

                def band_peaks(start):
                    seg = pcm[start:start + round(.024 * self.rate)]
                    spec = abs(np.fft.rfft(seg * np.hanning(len(seg)), n=16384))
                    hz = np.fft.rfftfreq(16384, 1 / self.rate)
                    dry = spec[(hz >= source_hz - 18) & (hz <= source_hz + 18)].max()
                    tuned = spec[(hz >= target_hz - 24) & (hz <= target_hz + 24)].max()
                    return dry, tuned

                attack_dry, attack_tuned = band_peaks(first)
                steady_dry, steady_tuned = band_peaks(round(.50 * self.rate))
                # The very first 24 ms of audible sound already matches steady state:
                # no dry-pitch burst before bending up to the chord.
                self.assertGreater(attack_tuned, attack_dry)
                self.assertGreater(attack_tuned, .85 * steady_tuned)
                self.assertLess(attack_dry, 1.25 * steady_dry)
                self.assertGreater(self.level(pcm, .36, .68, target_hz), .003)
                self.assertLess(self.level(pcm, .36, .68, source_hz), .0006)

    def test_harmony_speech_range_revoices_instrumental_octaves_once(self):
        # A low bass, its octave double, an inner voice and a high synth note.
        # The singer should produce the same chord as a vocal arrangement.
        def sing(effect, pitches, register):
            return self.render(effect, input_signal=self.sung_vowel,
                               score_notes=[(0, 1, p) for p in pitches],
                               controls={0: (100, 50, 5, 40, 0, 55, register)})
        for effect in (CHORD_TUNE, TUNELET):
            with self.subTest(effect=effect):
                scored = (28, 40, 56, 83)
                vocal = sing(effect, (52, 56, 71), 0)
                self.assertGreater(np.std(vocal[9600:33600]), .005)
                np.testing.assert_allclose(sing(effect, scored, 1), vocal, atol=2e-6)
                self.assertGreater(np.std(sing(effect, scored, 0) - vocal), .005)
                np.testing.assert_allclose(sing(effect, (64, 68, 83), -1), vocal, atol=2e-6)

    def test_score_harmony_keeps_the_written_bass_and_top_when_the_singer_changes_octave(self):
        # Three successive voicings from the Doin' It Right backing-vocal MIDI.
        chords = [(44, 54, 58), (44, 54, 59), (46, 54, 61)]
        notes = [(i*.48, (i+1)*.48, key) for i, chord in enumerate(chords) for key in chord]
        def score(audio):
            for start, end, key in notes:
                audio.call("note", b"chords", start, end, key)
            audio.call("score", b"chords", 0, None, 0)

        def singer(t):
            # An octave jump half way through every chord leaves the score alone.
            high = np.mod(t, .48) > .22
            phase = 2*np.pi*np.cumsum(np.where(high, 257., 128.5))/self.rate
            return sum(.08*np.sin(h*phase)/h for h in range(1, 12))
        for effect in (CHORD_TUNE, TUNELET):
            with self.subTest(effect=effect):
                wet = self.render(effect, load_score=score, input_signal=singer,
                                  harmony_register=2, backing_seconds=2,
                                  controls={0: (100, 50, 5, 40, 0, 55, 0, 0)})
                for i, chord in enumerate(chords):
                    for start, end in ((.12, .215), (.36, .46)):
                        for key in (chord[0], chord[-1]):
                            hz = 440*2**((key-69)/12)
                            level = self.level(wet, i*.48+start, i*.48+end, hz)
                            self.assertGreater(level, .0005, (effect, i, start, key))

    def test_singer_relative_midi_tracks_a_live_octave_change_against_the_same_score(self):
        def singer(t):
            phase = 2*np.pi*(144*t + 147*np.maximum(t-.55, 0))
            return sum(.075*np.sin(h*phase)/h for h in range(1, 12))

        # The score spans four octaves and doubles C. Near each sung D the
        # carrier should choose the adjacent C and E and leave out G and dry D.
        notes = [(0, 1, key) for key in (36, 60, 76, 91)]
        for effect in (CHORD_TUNE, TUNELET):
            with self.subTest(effect=effect):
                wet = self.render(effect, score_notes=notes, input_signal=singer, harmony_register=3,
                                  controls={0: (100, 50, 5, 40, 0, 55, -2, 0)})
                for start, end, octave, dry in ((.22, .51, 1, 144), (.76, .98, 2, 291)):
                    levels = [self.level(wet, start, end, f*octave) for f in (130.813, 164.814)]
                    self.assertGreater(min(levels), .0007)
                    self.assertLess(self.level(wet, start, end, dry), max(levels)*.20)
                    self.assertLess(self.level(wet, start, end, 97.999*octave), min(levels)*.3)
                silent = self.render(effect, score_notes=[], input_signal=singer, harmony_register=3)
                np.testing.assert_array_equal(silent, 0)

    def test_singer_relative_midi_resists_a_dominant_second_harmonic(self):
        # September's sustained vowel has a weak 440 Hz fundamental beneath
        # a loud second harmonic, with quieter odd harmonics at 1320 and 2200.
        def vowel(t):
            phase = 2*np.pi*440*t + .12*np.sin(2*np.pi*5*t)
            return .09*(.07*np.sin(phase) + np.sin(2*phase) + .13*np.sin(3*phase) + .2*np.sin(5*phase))
        for effect in (CHORD_TUNE, TUNELET):
            args = dict(input_signal=vowel, controls={0: (100, 50, 5, 40, 0, 55, 0, 0)})
            with self.subTest(effect=effect):
                # Compare the harmonic balance to both possible target octaves
                # through the same plugin, which can itself emphasize overtones.
                def spectrum(register, key):
                    wet = self.render(effect, score_notes=[(0,1,key)], harmony_register=register, **args)
                    freq, power = signal.welch(wet[11000:44000], fs=self.rate, nperseg=4096,
                                               scaling="spectrum")
                    centers = 391.995 * np.arange(1, 7)
                    return np.array([np.sqrt(power[abs(freq-hz) < max(30, .04*hz)].sum())
                                     for hz in centers])
                near = spectrum(3, 43)
                correct = spectrum(0, 67)
                octave_error = spectrum(0, 79)
                self.assertGreater(np.linalg.norm(correct-octave_error), .001)
                self.assertLess(np.linalg.norm(near-correct), .35*np.linalg.norm(correct-octave_error))

    def test_switching_vocal_midi_does_not_revoice_a_vocoder_carrier(self):
        args = dict(score_notes=[(0, 1, p) for p in (36, 55, 71)], input_signal=self.sung_vowel)
        for effect in (TAL_VOCODER, VOCODER_HOLD):
            with self.subTest(effect=effect):
                scored = self.render(effect, harmony_register=0, **args)
                self.assertGreater(np.std(scored[9600:33600]), .002)
                np.testing.assert_array_equal(self.render(effect, harmony_register=3, **args), scored)

    def test_chord_voicings_keep_initial_unvoiced_consonants(self):
        rng = np.random.default_rng(92)
        hiss = signal.sosfilt(signal.butter(4, 6500, fs=self.rate, btype="highpass", output="sos"),
                              rng.normal(0, .08, round(1.5*self.rate)))
        for effect in (CHORD_TUNE, TUNELET):
            for register in (2, 3):
                with self.subTest(effect=effect, register=register):
                    wet = self.render(effect, score_notes=[(0, 1, 40)], input_signal=lambda t: hiss,
                                      harmony_register=register)
                    original = hiss[8000:13000]
                    segment = wet[8000:18000]
                    corr = signal.correlate(segment, original, "valid")
                    lag = np.argmax(corr)
                    similarity = corr[lag]/(np.linalg.norm(original)*np.linalg.norm(segment[lag:lag+len(original)]))
                    self.assertGreater(similarity, .8)

    def test_chorale_tracks_low_sung_vowels_without_dropping_the_voiced_return(self):
        # A bass and a baritone sing the same scored D4. Energy alone cannot
        # distinguish a pitched harmony from dry leakage or a doubled hiss.
        for source_hz in (77, 98, 130):
            with self.subTest(source_hz=source_hz):
                def vowel(t):
                    phase = 2*np.pi*source_hz*t
                    return sum(.08*np.sin(h*phase)/h for h in range(1, 16))
                wet = self.render(CHORD_TUNE, input_signal=vowel, score_notes=[(0, 1, 62)])
                for start in (.18, .36, .54, .72):
                    target = self.level(wet, start, start+.12, 293.665)
                    self.assertGreater(target, .001)
                    self.assertLess(self.level(wet, start, start+.12, source_hz), target/8)

    @unittest.skipUnless(os.environ.get("KARAOKE_TEST_LIVE_DEADLINES"), "provisioned live desk")
    def test_four_live_chorale_strips_fit_the_default_audio_period(self):
        self.check_four_strips(CHORD_TUNE)

    @unittest.skipUnless(os.environ.get("KARAOKE_TEST_LIVE_DEADLINES"), "provisioned live desk")
    def test_four_live_rubber_band_strips_fit_the_default_audio_period(self):
        self.check_four_strips(RUBBER_CHORD)

    def check_four_strips(self, engine):
        audio = DeskAudio()
        self.addCleanup(audio.close)
        notes = [(start, start+.25, key+shift) for start, shift in
                 ((0, 0), (.25, 3), (.5, 5), (.75, 2)) for key in (48, 55, 60, 64)]
        self.load_fixture(audio, b"live", notes, False)
        audio.prepare_track(np.zeros(2*self.rate, "i2"), None,
                            dict(start=0, end=1, loop=True, bpm=120))
        audio.call("launch_at", -1, 0)
        values = (C.c_float * len(PARAMS))(*(p[3] for p in PARAMS))
        block = 256
        blocks = 750
        t = np.arange(block*blocks)/self.rate
        singers = []
        for lane, hz in enumerate((87, 110, 147, 196)):
            audio.call("config", lane, engine, b"live", 0, 4, values)
            audio.call("harmony_register", lane, 2)
            if engine == CHORD_TUNE:
                self.assertTrue(audio.call("chorale_ready", lane))
            elif engine == RUBBER_CHORD:
                audio.call("rubber_chord", lane, 80, 4, -2, 15, 18, True)
            audio.call("live", lane, 1)
            phase = 2*np.pi*hz*t + .15*np.sin(2*np.pi*5*t)
            singers.append(sum(.05*np.sin(h*phase)/h for h in range(1, 12)).astype("f4"))
        audio.call("transport", 0, 1)
        left, right = np.empty((2, block), "f4")
        outputs = left.ctypes.data_as(FP), right.ctypes.data_as(FP)
        costs, levels = [], []
        for pos in range(0, len(t), block):
            inputs = (FP*4)(*(s[pos:].ctypes.data_as(FP) for s in singers))
            start = time.thread_time_ns()
            audio.call("render", inputs, *outputs, block)
            costs.append(time.thread_time_ns() - start)
            levels.append(np.std(left))
        self.assertGreater(min(levels[20:]), .001)
        # Charge the callback's CPU work independently of CI scheduler stalls.
        budget = block/self.rate*1e9
        self.assertLess(np.percentile(costs[20:], 99.9), budget,
                        f"four live mics, callback CPU p99.9 vs {budget/1e6:.2f} ms")

    def test_live_singer_sustains_a_tied_note_across_a_backing_loop(self):
        # A continuous mic sings through a backing wrap. The same MIDI key
        # is held on both sides. A longer backing provides the reference.
        args = dict(score_notes=[(0, 1, 64)], input_signal=self.sung_vowel)
        for effect in (CHORD_TUNE, TUNELET, TAL_VOCODER):
            with self.subTest(effect=effect):
                wrapped = self.render(effect, **args)
                straight = self.render(effect, backing_seconds=2, **args)
                join = slice(self.rate, self.rate + 2400)
                self.assertGreater(np.std(straight[join]), .003)
                np.testing.assert_allclose(wrapped[join], straight[join], atol=2e-5)

    def test_chorale_releases_old_notes_through_a_fast_chord_progression(self):
        progression = [(0, .30, (52, 59, 64)), (.30, .56, (55, 62, 67)), (.56, .84, (57, 61, 69))]
        notes = [(start, end, key) for start, end, keys in progression for key in keys]
        wet = self.render(CHORD_TUNE, input_signal=self.sung_vowel, score_notes=notes)
        previous = ()
        for start, end, chord in progression:
            body = wet[round((start+.09)*self.rate):round((end-.01)*self.rate)]
            spectrum = abs(np.fft.rfft(body*np.hanning(len(body)), n=self.rate))/len(body)
            def fundamental(key):
                hz = round(440*2**((key-69)/12))
                return max(spectrum[hz-4:hz+5])
            quietest = min(map(fundamental, chord))
            self.assertGreater(quietest, .0006)
            for released in previous:
                self.assertLess(fundamental(released), quietest/6)
            previous = chord

    def test_missing_chorale_mutes_only_its_own_effect(self):
        script = """
from test_held_effects import CHORD_TUNE, TUNELET, HeldEffects, np
h = HeldEffects()
try:
    assert np.max(abs(h.render(CHORD_TUNE))) == 0
    assert np.max(abs(h.render(TUNELET))) > .01
finally:
    h.doCleanups()
"""
        subprocess.run([sys.executable, "-c", script], check=True,
                       env={**os.environ, "KARAOKE_CHORALE_VST3": "/missing/Chorale.so"})

    def test_tal_makes_all_three_pitches_from_one_voice(self):
        for rehearsal in (False, True):
            pcm = self.render(TAL_VOCODER, rehearsal=rehearsal, input_signal=self.sung_vowel, midi_hold=True)
            for hz in (293.665, 349.228, 440):
                self.assertGreater(self.level(pcm, .31, .51, hz), .005)
            self.assertLess(self.level(pcm,.31,.51,187), .001)
            self.assertGreater(self.level(pcm,.71,.94,261.626), .01)
            self.assertLess(self.level(pcm,.71,.94,440), .0005)

    def test_seeking_into_a_rest_recovers_notes_without_playing_the_attack(self):
        for mode in (TAL_VOCODER, VOCODER_HOLD):
            pcm = self.render(mode, seek=.3, input_signal=self.sung_vowel, midi_hold=mode==TAL_VOCODER)
            for hz in (293.665, 349.228, 440):
                self.assertGreater(self.level(pcm,.06,.21,hz), .00025)

    def test_audio_only_carrier_supplies_simultaneous_pitches(self):
        pcm = self.render(TAL_VOCODER, recorded=True, input_signal=self.sung_vowel, midi_hold=True)
        for hz in (293.665, 349.228, 440):
            self.assertGreater(self.level(pcm,.14,.18,hz), .004)
        self.assertGreater(self.level(pcm,.76,.92,261.626), .01)

    def test_clip_supplies_only_notes_and_clear_observes_its_rests(self):
        # An off-grid pitch reveals clip playback. Reversing the reference polarity
        # preserves its note events, but reverses a vocoded recording.
        axis = np.arange(self.rate) / self.rate
        reference = .22*np.sin(2*np.pi*404*axis) * (axis < .42)
        reference += .22*np.sin(2*np.pi*521*axis) * (axis >= .67)

        def score(polarity):
            def load(audio):
                pcm = np.repeat(np.rint(polarity*reference*32767).astype("i2"), 2)
                audio.call("score", b"chords", 1, pcm.ctypes.data_as(SP), len(pcm))
            return load

        for mode in (1, VOCODER_HOLD):
            wet = self.render(mode, load_score=score(1))
            np.testing.assert_array_equal(wet, self.render(mode, load_score=score(-1)))
            # 404 Hz rounds to G#4. The synth locks to that note on both sides of wrap.
            for start, end in ((.10, .38), (1.10, 1.38)):
                self.assertGreater(self.level(wet, start, end, 415.305),
                                   8*self.level(wet, start, end, 404))
            self.assertGreater(self.level(wet, .74, .96, 523.251), .001)
            rest = self.level(wet, .49, .61, 415.305)
            if mode == 1:
                self.assertLess(rest, .00005)
                self.assertGreater(self.level(wet, .49, .61, 190), .01)
            else:
                self.assertGreater(rest, .001)
            lower = self.render(mode, load_score=score(1), controls={0:(100,50,5,40,0,55,-1)})
            self.assertGreater(self.level(lower, .10, .38, 207.652), .001)

    def test_catalog_prefers_the_bundled_midi_score_to_the_prepared_clip(self):
        key = b"Legacy keyboard"
        notes = [(0, .3, 60), (.6, .8, 69)]
        with tempfile.TemporaryDirectory() as tmp:
            prepared, bundled = (Path(tmp) / name for name in ("prepared", "bundled"))
            prepared.mkdir()
            bundled.mkdir()
            (bundled / "scores.json").write_text(json.dumps({key.decode(): {
                "duration": 1, "events": [[0, [60]], [.3, []], [.6, [69]], [.8, []]]}}))
            (prepared / "scores.json").write_text(json.dumps({key.decode(): {"audio": "keyboard.wav"}}))
            with wave.open(str(prepared / "keyboard.wav"), "wb") as clip:
                clip.setparams((1, 2, self.rate, 0, "NONE", ""))
                # Different pitches and a different loop length from the MIDI.
                axis = np.arange(self.rate // 2) / self.rate
                clip.writeframes(np.rint(15000 * np.sin(2*np.pi*350*axis)).astype("<i2").tobytes())
            for mode in (1, VOCODER_HOLD):
                wet = self.render(mode, load_score=lambda a: a.load_catalog_scores(prepared, bundled), key=key)
                expected = self.render(mode, score_notes=notes, key=key)
                np.testing.assert_array_equal(wet, expected)

            # A legacy installation with just the clip still gets playable synth notes.
            (bundled / "scores.json").unlink()
            wet = self.render(1, load_score=lambda a: a.load_catalog_scores(prepared, bundled), key=key)
            self.assertGreater(self.level(wet, .4, .8, 349.228), .001)

    def test_silent_reference_without_a_score_passes_the_microphone_through(self):
        def silence(audio):
            pcm = np.zeros(2*self.rate, "i2")
            audio.call("score", b"chords", 1, pcm.ctypes.data_as(SP), len(pcm))
            self.assertFalse(audio.call("has_carrier", b"chords"))

        dry = self.render(0)
        for mode in (1, VOCODER_HOLD):
            np.testing.assert_array_equal(self.render(mode, load_score=silence), dry)

    def test_spoken_shout_has_each_harmony_without_dry_sibilants_in_the_return(self):
        t = np.arange(int(self.rate*1.5))/self.rate
        noise = np.random.default_rng(505).normal(size=len(t))
        def band(lo, hi):
            return signal.sosfilt(signal.butter(2, (lo, hi), fs=self.rate,
                                                btype="bandpass", output="sos"), noise)
        # An irregular, breathy vowel, a separate sibilant and a silent rest.
        voice = (.23*band(250, 1700) + .025*np.sin(2*np.pi*(115*t+80*t*t))) * (t < .55)
        voice += .13*band(6200, 9500) * ((t >= .6) & (t < .74))
        notes = [(0, 1., key) for key in (62, 65, 69)]
        for rehearsal in (False, True):
            wet = self.render(TAL_VOCODER, rehearsal=rehearsal, input_signal=lambda _: voice, score_notes=notes)
            frequencies, power = signal.welch(wet[2400:25000], fs=self.rate, nperseg=6144)
            for hz in (293.665, 349.228, 440):
                peak = max(power[abs(frequencies-hz) < 9])
                nearby = power[(abs(frequencies-hz)>15) & (abs(frequencies-hz)<26)].mean()
                self.assertGreater(peak, 1.45*nearby, (rehearsal, hz))
            hiss = slice(round(.63*self.rate), round(.73*self.rate))
            self.assertLess(abs(np.corrcoef(voice[hiss], wet[hiss])[0,1]), .05)
            self.assertLess(abs(wet[round(.84*self.rate):round(.98*self.rate)]).max(), 2e-5)

    def test_chorale_near_singer_picks_up_a_raspy_live_rap_without_a_dry_bypass(self):
        t = np.arange(round(self.rate * 1.5)) / self.rate
        noise = np.random.default_rng(505).normal(size=len(t))
        rasp = signal.sosfilt(signal.butter(2, (220, 1700), fs=self.rate, btype="bandpass", output="sos"), noise)
        on = ((.035 < t) & (t < .25)) | ((.32 < t) & (t < .56)) | ((.63 < t) & (t < .83))
        mic = (.18*rasp + .013*np.sin(2*np.pi*(115*t + 85*t*t))) * on
        for key in (53, 57):
            with self.subTest(key=key):
                wet = self.render(CHORD_TUNE, input_signal=lambda _: mic, harmony_register=3,
                                  score_notes=[(0, 1, key)])
                aligned = wet[2048:]
                lag = round(self.rate/(440*2**((key-69)/12)))
                for first, last in ((.10, .24), (.39, .55), (.70, .82)):
                    region = slice(round(first*self.rate), round(last*self.rate))
                    src, voice = mic[region], aligned[region]
                    self.assertGreater(np.std(voice), .2*np.std(src))
                    # A louder dry signal would retain the rasp's low periodicity at both targets.
                    self.assertGreater(np.corrcoef(voice[lag:], voice[:-lag])[0,1], .45)
                    self.assertLess(abs(np.corrcoef(src[lag:], src[:-lag])[0,1]), .2)
                self.assertLess(np.max(abs(wet[self.rate:])), 1e-5)

    def test_chorale_near_singer_keeps_get_low_syllables_audible(self):
        from audio import decode
        from library import catalog
        guide = catalog().get("Get Low", {}).get("guide")
        if guide is None or not guide.is_file():
            self.skipTest("Get Low guide available on the provisioned desk")
        band = signal.butter(3, (90, 1800), fs=self.rate, btype="bandpass", output="sos")
        def levels(x):
            body = signal.sosfilt(band, x)
            frames = np.lib.stride_tricks.sliding_window_view(body, 1920)[::960]
            return np.sqrt(np.mean(frames**2, axis=1))

        for start in (29.180, 96.026, 101.696, 222.5):
            with self.subTest(start=start):
                mic = decode(guide, 1, start=start, seconds=1.5, floating=True)
                wet = self.render(CHORD_TUNE, input_signal=lambda _: mic, harmony_register=3,
                                  score_notes=[(0, 1, 55)])
                dry, tuned = levels(mic[:67200]), levels(wet[2048:2048+67200])
                active = dry > .025
                self.assertGreater(active.sum(), 30)
                self.assertLess(np.mean(tuned[active] < .1*dry[active]), .12)

    def test_get_low_spoken_and_shouted_words_follow_a_held_note(self):
        from audio import decode
        from library import catalog
        song = catalog().get("Get Low", {})
        guide = song.get("guide")
        if guide is None or not guide.is_file():
            self.skipTest("Get Low guide available on the provisioned desk")
        # Analyze the body of each audible syllable against the target period.
        # Each excerpt begins at a word attack in the installed lyric score.
        for start in (24.470, 29.180, 96.026, 101.696):
            src = decode(guide, 1, start=start, seconds=1.5, floating=True)
            src = .35*src/max(abs(src))
            wet = self.render(TAL_VOCODER, input_signal=lambda _: src, score_notes=[(0, 1, 64)])
            filt = signal.butter(3, (85, 1700), fs=self.rate, btype="bandpass", output="sos")
            dry_body, wet_body = [signal.sosfilt(filt, x) for x in (src, wet)]
            frames = np.lib.stride_tricks.sliding_window_view(dry_body, 1920)[::960]
            active = np.mean(frames**2, axis=1) > max(.001, np.percentile(abs(dry_body),75)*.18)**2
            def periodicity(body):
                frames = np.lib.stride_tricks.sliding_window_view(body, 1920)[::960][active]
                lag = round(self.rate/329.628)
                a, b = frames[:,lag:], frames[:,:-lag]
                return np.sum(a*b, axis=1)/np.sqrt(np.sum(a*a, axis=1)*np.sum(b*b, axis=1)+1e-12)
            self.assertGreater(active.sum(), 15)
            self.assertGreater(np.mean(periodicity(wet_body)>.5), .64, start)
            self.assertGreater(np.median(periodicity(wet_body))-np.median(periodicity(dry_body)), .3, start)

    def test_release_controls_syllable_tails_even_on_held_and_builder_notes(self):
        # Keep the MIDI key down while the singer stops. An authored gate extension
        # must not override the singer's chosen release or add another 110 ms tail.
        def builder(audio):
            notes = (C.c_double*6)(0, 1, 65, 65, 0, .7)
            fx = (C.c_double*6)(0, 1, 1, 0, 0, .110)
            audio.call("builder_score", b"test", notes, 1, fx, 1, 120, (C.c_double*2)(0, 1), 2)
            return b"test"

        def with_bass(audio):
            audio.call("bass_note", b"bass", 0, 1, 43)
            self.load_fixture(audio, b"bass", [(0,1,65)], False)
            return b"bass"

        for mode, score in [(1, None), (VOCODER_HOLD, None), (1, builder), (1, with_bass)]:
            with self.subTest(mode=mode, score=score):
                tails = []
                for ms in (0, 5, 100):
                    samples = self.render(mode, score_notes=[(0,1,65)], load_score=score,
                                          controls={0:(100,0,5,ms)},
                                          input_signal=lambda t:self.sung_vowel(t)*(t < .32))
                    self.assertTrue(np.isfinite(samples).all())
                    body = samples[7200:14400].std()
                    self.assertGreater(body, .003)
                    tails.append(samples[15840:16320].std()/body)
                self.assertLess(tails[0], .12)
                self.assertLess(tails[0], .8*tails[1])
                self.assertGreater(tails[2], 2*tails[1])

    def test_vocoder_controls_change_the_signal_on_the_addressed_strip(self):
        def syllables(t):
            tone = .05*np.sin(2*np.pi*190*t) + .025*np.sin(2*np.pi*3800*t)
            return tone * ((t < .3) | ((t >= .5) & (t < .8)))
        def output(knobs, lane=0):
            return self.render(VOCODER_HOLD, controls={lane: knobs}, input_signal=syllables)
        neutral = output((100,50,5,40))
        np.testing.assert_array_equal(neutral, output((0,0,80,300), lane=2))
        dry = output((0,0,2,16))
        np.testing.assert_allclose(dry[1000:], syllables(np.arange(len(dry))/self.rate)[1000:], atol=1e-6)
        wet = output((100,0,2,16))
        clearer = output((100,100,2,16))
        def unvoiced_power(pcm):
            start, end = round(.14*self.rate), round(.25*self.rate)
            power = abs(np.fft.rfft(pcm[start:end]*np.hanning(end-start), n=self.rate))**2
            hz = np.arange(3300, 4600)
            between = np.ones(len(hz), dtype=bool)
            for note in (293.665, 349.228, 440):
                between &= abs(hz/note-np.rint(hz/note))*note > 21
            return power[hz[between]].mean()
        self.assertGreater(unvoiced_power(clearer), 3*unvoiced_power(wet))
        # Adding consonants must not reintroduce the raw 3800 Hz test tone.
        self.assertLess(self.level(clearer,.14,.25,3800), .15*self.level(dry,.14,.25,3800))
        slow = output((100,0,80,16))
        attack = slice(24100,24800)
        self.assertGreater(wet[attack].std(), 1.4*slow[attack].std())
        tail = slice(16500,18500)
        self.assertGreater(output((100,0,2,250))[tail].std(), 2*wet[tail].std())


    def test_fully_wet_vocal_shapes_the_carrier_and_dry_pitch_stays_out(self):
        def vowels(t):
            center = np.where(t < .55, 630., 1430.)
            return sum(.07*np.sin(2*np.pi*(h*139)*t)*
                       (.8*np.exp(-((h*139-center)/155)**2)+.12/h) for h in range(1,32))
        def render_formant(shift, register=0):
            return self.render(VOCODER_HOLD, controls={0:(100,100,5,40,shift,55,register)},
                               score_notes=[(0,1,64)], input_signal=vowels)
        wet = render_formant(0)
        def spectrum(pcm, start):
            v = pcm[start:start+14400]
            return abs(np.fft.rfft(v*np.hanning(len(v)), n=self.rate))
        first, second = (spectrum(wet, start) for start in (9600, 33600))
        def mid_to_low(spec):
            return (spec[1100:1750]**2).sum()/(spec[425:850]**2).sum()
        self.assertGreater(mid_to_low(second), 8*mid_to_low(first))
        dry = spectrum(vowels(np.arange(len(wet))/self.rate), 9600)
        for hz in (139, 278, 556):
            self.assertLess(first[hz], .04*dry[hz])
        self.assertGreater(first[659], 5)
        shifted = spectrum(render_formant(10), 9600)
        self.assertGreater(mid_to_low(shifted), 4*mid_to_low(first))
        lower = spectrum(render_formant(0, register=-1), 9600)
        self.assertGreater(lower[165], 10*first[165])
        # Speech range transposes the entire high melody together, including
        # notes on opposite sides of the register boundary.
        notes = [(0, .3, 69), (.3, .6, 67), (.6, 1., 72)]
        def register(value):
            return self.render(VOCODER_HOLD, score_notes=notes, input_signal=vowels,
                               controls={0:(100,55,4,30,0,60,value)})
        np.testing.assert_array_equal(register(1), register(-2))
        silent = self.render(VOCODER_HOLD, input_signal=np.zeros_like)
        np.testing.assert_array_equal(silent, 0)

    def test_synth_brightness_adds_upper_harmonics_to_a_transcribed_bass(self):
        # Only the bass pitch is present in the reference. The oscillator supplies the partials.
        def vowel(t):
            return .07*np.sin(2*np.pi*645*t)+.05*np.sin(2*np.pi*1240*t)
        def sound(bite):
            return self.render(1, recorded=True, score_notes=[(0, 1, 42)],
                               controls={0:(100,0,5,40,0,bite,0)}, input_signal=vowel)
        plain, rich = sound(0), sound(95)
        # F#2's thirteenth harmonic falls near the second vowel resonance.
        hz = 13*440*2**((42-69)/12)
        self.assertGreater(self.level(rich,.4,.8,hz), 4*self.level(plain,.4,.8,hz))
        self.assertLess(self.level(rich,.4,.8,1240), .001)
