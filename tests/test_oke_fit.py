"""Tests for parameterized .oke rhythm fitting, key-frame warping, and Get Busy arrangements."""
import math
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import wave

import numpy as np

import oke
import oke_fit
from oke_recordings import prepare_turns
import song_builder_audio as audio


def _write_mono_wav(path, samples, rate=48000):
    pcm = np.clip(samples, -1.0, 1.0)
    with wave.open(str(path), "wb") as handle:
        handle.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        handle.writeframes(np.rint(pcm * 32767).astype("<i2").tobytes())


class OkeFitParsingTest(unittest.TestCase):
    def test_parses_parameterized_fit_and_quoted_rests(self):
        text = """
B loops "shake that ting" ... "miss annabella" in GetBusy every 2 bars
  carrier = "synth lead"
  align downbeat
  warp = tempo
  shift = auto
  fit = 70%
  articulation = 80%
  max_stretch = 1.5
  wet = 100%

C + D sing "to the window" ... in GetLow
  carrier = "acoustic guitar" + "electric bass"
  when "synth lead" rests
  align downbeat
  shift = +1/16
  fit = 45%
  articulation = 30%
  wet = 100%

A leads WeFoundLove.full
  meter = 4/4
  drums = -10 dB
  backing = full -16 dB
  guide = -2 dB
"""
        lead, _, loops, levels = oke.parse(text)
        self.assertEqual(lead, "WeFoundLove")
        self.assertEqual(levels["meter"], 4)
        self.assertEqual(len(loops), 2)
        b, cd = loops
        self.assertEqual(b.warp, "tempo")
        self.assertEqual(b.shift, "auto")
        self.assertAlmostEqual(b.fit, 0.70)
        self.assertAlmostEqual(b.articulation, 0.80)
        self.assertAlmostEqual(b.max_stretch, 1.5)
        self.assertEqual(cd.rests, "synth lead")
        self.assertAlmostEqual(cd.shift, 1.0 / 16.0)
        self.assertAlmostEqual(cd.fit, 0.45)
        self.assertAlmostEqual(cd.articulation, 0.30)

    def test_parse_shift_variants_and_rejects_bad_parameters(self):
        self.assertEqual(oke_fit.parse_shift("auto"), "auto")
        self.assertEqual(oke_fit.parse_shift("0"), 0.0)
        self.assertAlmostEqual(oke_fit.parse_shift("+1/16"), 0.0625)
        self.assertAlmostEqual(oke_fit.parse_shift("-1 beat"), -0.25)
        self.assertAlmostEqual(oke_fit.parse_shift("+0.5 bars"), 0.5)
        with self.assertRaises(ValueError):
            oke_fit.parse_shift("sideways")
        bad_conflict = """
B loops "hello" in Source every 2 bars
  carrier = "synth"
  fit off
  fit = 50%
A leads Lead.full
"""
        with self.assertRaises(ValueError):
            oke.parse(bad_conflict)
        bad_stretch = """
B loops "hello" in Source every 2 bars
  carrier = "synth"
  max_stretch = 0.9
A leads Lead.full
"""
        with self.assertRaises(ValueError):
            oke.parse(bad_stretch)

    def test_all_get_busy_examples_parse_cleanly(self):
        folder = Path(__file__).resolve().parents[1] / "examples" / "get-busy"
        files = sorted(folder.glob("*.oke"))
        self.assertEqual(len(files), 10)
        for path in files:
            lead, _, loops, levels = oke.parse(path.read_text(encoding="utf-8"))
            self.assertTrue(lead.startswith("playlist-"), path.name)
            self.assertEqual(levels["meter"], 4, path.name)
            self.assertEqual(len(loops), 2, path.name)
            self.assertEqual(loops[0].mic, 1)
            self.assertIsNotNone(loops[0].fit)
            self.assertEqual(loops[0].shift, "auto")
            self.assertEqual((loops[1].mic, loops[1].partner), (2, 3))
            self.assertIsNone(loops[1].period)
            self.assertIsNotNone(loops[1].fit)

    def test_parses_beat_period_loops(self):
        text = """
B loops "shake dat ting" in GetBusy every 2 beats
  carrier = "xylophone"
  align downbeat
  warp = tempo
  fit = 40%

A leads ShapeOfYou.full
"""
        _, _, loops, _ = oke.parse(text)
        self.assertEqual(loops[0].period_beats, 2)
        self.assertEqual(loops[0].period, 1)


class OkeFitAlgorithmTest(unittest.TestCase):
    def _tresillo_profile(self):
        # 2-bar repeating 3-3-3-3-2-2 syncopated riff (0, 3, 6, 9, 12, 14 in each bar)
        bars = [i * 2.0 for i in range(9)]
        slots = [0, 3, 6, 9, 12, 14]
        notes = []
        for bar in range(8):
            for s in slots:
                t = bars[bar] + (s / 16.0) * 2.0
                notes.append([t, t + 0.18, 60, 100])
                notes.append([t, t + 0.18, 64, 100])
        return oke_fit.carrier_profile(bars, [dict(notes=notes)], [(0, 8)], period=2)

    def test_kde_peak_detection_does_not_chain_dense_jittered_notes(self):
        bars = [i * 2.0 for i in range(17)]
        rng = np.random.default_rng(7)
        notes = []
        for bar in range(16):
            for beat in range(4):
                jitter = float(rng.normal(0.0, 0.015))
                t = max(0.0, bars[bar] + beat * 0.5 + jitter)
                notes.append([t, t + 0.15, 60, 100])
                # Add sparse weak passing notes in between to stress chaining resistance.
                if bar % 4 == 0:
                    tp = t + 0.12
                    notes.append([tp, tp + 0.08, 62, 70])
        prof = oke_fit.carrier_profile(bars, [dict(notes=notes)], [(0, 16)], period=1)
        # Should resolve the 4 dominant quarter-note beats cleanly rather than collapsing.
        strong = [phi for phi, s in prof.attacks if s >= 0.6]
        self.assertEqual(len(strong), 4)
        for expected in (0.0, 0.25, 0.5, 0.75):
            dist = min(min(abs(phi - expected), 1.0 - abs(phi - expected)) for phi in strong)
            self.assertLess(dist, 0.025)

    def test_fit_convexity_monotonicity_and_syncopation_snapping(self):
        prof = self._tresillo_profile()
        # Straight-ish vocal phrase slightly off the tresillo hits.
        attacks = [0.02, 0.24, 0.41, 0.53, 0.77, 0.89, 1.02, 1.23, 1.40, 1.54, 1.76, 1.88]
        ends = [a + 0.14 for a in attacks]

        r0 = oke_fit.fit_word_phases(prof, attacks, attacks, ends, fit=0.0, articulation=0.9, shift=0.0, max_stretch=1.5)
        r50 = oke_fit.fit_word_phases(prof, attacks, attacks, ends, fit=0.5, articulation=0.9, shift=0.0, max_stretch=1.5)
        r100 = oke_fit.fit_word_phases(prof, attacks, attacks, ends, fit=1.0, articulation=0.9, shift=0.0, max_stretch=1.5)

        self.assertEqual(r0.fitted, attacks)
        self.assertGreater(r100.metrics["snappedWords"], 6)
        self.assertLess(r100.metrics["meanErrorAfterBars"], r100.metrics["meanErrorBeforeBars"] * 0.5)
        self.assertLessEqual(r100.metrics["maxStretch"], 1.501)
        # Strict monotonicity and exact linear midpoint at fit=50%.
        for i in range(len(attacks)):
            self.assertAlmostEqual(r50.fitted[i], 0.5 * (r0.fitted[i] + r100.fitted[i]), places=9)
            if i > 0:
                self.assertGreater(r100.fitted[i], r100.fitted[i - 1])

    def test_auto_shift_recovers_whole_phrase_offset(self):
        prof = self._tresillo_profile()
        # Shift a matching tresillo phrase late by +1/8 bar (+0.125).
        true_slots = [0, 3, 6, 9, 12, 14]
        shifted = [s / 16.0 + 0.125 for s in true_slots]
        ends = [a + 0.10 for a in shifted]
        res = oke_fit.fit_word_phases(prof, shifted, shifted, ends, fit=0.0, articulation=0.9, shift="auto")
        self.assertAlmostEqual(res.shift, -0.125, delta=0.025)

    def test_low_articulation_prefers_carrier_coverage(self):
        # Carrier sounds solidly from bar 0.50 to 1.00 and rests on 0.00..0.50.
        bars = [i * 2.0 for i in range(5)]
        notes = [[bars[b] + 1.0, bars[b] + 2.0, 60, 100] for b in range(4)]
        prof = oke_fit.carrier_profile(bars, [dict(notes=notes)], [(0, 4)], period=1)
        attacks = [0.35, 0.55]
        ends = [0.50, 0.70]
        res = oke_fit.fit_word_phases(prof, attacks, attacks, ends, fit=1.0, articulation=0.0, shift="auto")
        self.assertGreater(res.metrics["coverageAfter"], 0.9)


class OkeFitAudioWarpTest(unittest.TestCase):
    def test_keyframe_audio_warp_moves_acoustic_bursts_accurately(self):
        sr = 48000
        x = np.zeros(2 * sr, dtype=np.float32)
        for pos in (0.30, 1.00, 1.60):
            i = int(pos * sr)
            x[i : i + 2400] = np.sin(2 * np.pi * 440 * np.arange(2400) / sr) * np.hanning(2400)

        src_kf, dst_kf = oke_fit.build_warpmap([0.30, 1.00, 1.60], [0.20, 1.20, 1.50], 2.0, 1.8)
        y = oke_fit.warp_audio_keyframes(x, src_kf, dst_kf, sample_rate=sr)
        self.assertEqual(len(y), int(round(1.8 * sr)))
        self.assertTrue(np.isfinite(y).all())
        env = np.convolve(np.abs(y), np.ones(480) / 480, mode="same")
        for expected in (0.225, 1.225, 1.525):
            lo, hi = int((expected - 0.15) * sr), int((expected + 0.15) * sr)
            peak_t = (lo + int(np.argmax(env[lo:hi]))) / sr
            self.assertAlmostEqual(peak_t, expected, delta=0.025)

    def test_end_to_end_fitted_loop_prepares_stem_and_locks_lyrics_to_audio(self):
        sr = 48000
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            # Build a donor guide WAV with 4 crisp syllable bursts in bar 1..2 (2s/bar)
            guide = np.zeros(6 * sr, dtype=np.float32)
            word_times = [("one", 2.00, 2.40), ("two", 2.50, 2.90), ("three", 3.00, 3.40), ("four", 3.50, 3.90)]
            for _, a, _ in word_times:
                i = int(a * sr)
                guide[i : i + 3600] = 0.6 * np.sin(2 * np.pi * 300 * np.arange(3600) / sr) * np.hanning(3600)
            guide_path = tmp / "donor.wav"
            _write_mono_wav(guide_path, guide, sr)

            donor = dict(
                id="donor", title="Donor", bars=[0.0, 2.0, 4.0, 6.0], seconds=6.0,
                sections=[], _stems={"guide": str(guide_path)},
                voices=[dict(id="v1", notes=[[a, b, 60, 100] for _, a, b in word_times])],
                leadWords=[dict(text=w, start=a, end=b, line=0) for w, a, b in word_times],
            )
            # Target backing at faster tempo (1.6s/bar) with syncopated attacks (0, 3, 6, 11 sixteenths).
            lead_bars = [i * 1.6 for i in range(9)]
            carrier_notes = []
            for bar in range(8):
                for s in (0, 3, 6, 11):
                    t = lead_bars[bar] + (s / 16.0) * 1.6
                    carrier_notes.append([t, t + 0.15, 64, 100])
            lead = dict(
                id="lead", title="Lead", bars=lead_bars, seconds=lead_bars[-1],
                parts=[dict(id="synth", label="synth lead", notes=carrier_notes)],
            )
            loop = oke.Loop(1, "one ... four", "donor", 1, carriers=["synth lead"],
                            warp="tempo", fit=0.8, articulation=0.9, shift="auto")
            sec = oke.phrase(donor, loop)
            lane = oke_fit.fit_loop_section(donor, sec, loop, lead, lead["parts"], [(0, 8)])
            donor["sections"].append(lane)
            prepare_turns(donor, tmp)

            clip = lane["clips"][0]
            self.assertIn("stem", clip)
            self.assertTrue(Path(donor["_stems"][clip["stem"]]).is_file())
            self.assertLess(clip["fitMetrics"]["meanErrorAfterBars"], clip["fitMetrics"]["meanErrorBeforeBars"])

            part = dict(mic=1, sourceSong="donor", section=lane["id"], startBar=0, endBar=8,
                        repeat=True, rate=1, mode="hold", instruments=["synth"], voice="v1")
            phrases = list(audio.recorded_phrases(lead, {"donor": donor}, [part], 1))
            self.assertEqual(len(phrases), 8)
            for rec, offset, dur, a, b, lo, hi in phrases:
                self.assertEqual(rec, donor["_stems"][clip["stem"]])
                self.assertEqual(offset, 0.0)
                self.assertAlmostEqual(b - a, dur, places=5)

    def test_trailing_bleed_trim_and_sub_bar_two_beat_loop(self):
        sr = 48000
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            # 1-second phrase with 3 syllables (0.00, 0.37, 0.74) plus a sharp next-word bleed spike at 0.94..1.00s.
            guide = np.zeros(4 * sr, dtype=np.float32)
            for pos in (2.00, 2.37, 2.74):
                i = int(pos * sr)
                guide[i : i + 6000] = 0.65 * np.sin(2 * np.pi * 320 * np.arange(6000) / sr) * np.hanning(6000)
            # Simulate Whisper including 80 ms of the next word's attack at the tail (2.94..3.02s).
            bleed = int(2.94 * sr)
            guide[bleed : bleed + 3800] = 0.70 * np.sin(2 * np.pi * 380 * np.arange(3800) / sr) * np.hanning(3800)
            guide_path = tmp / "bleed.wav"
            _write_mono_wav(guide_path, guide, sr)

            words = [["shake", 2.00, 2.37], ["dat", 2.37, 2.74], ["ting", 2.74, 3.02]]
            donor = dict(
                id="donor", title="Donor", bars=[0.0, 2.0, 4.0], seconds=4.0,
                sections=[], _stems={"guide": str(guide_path)},
                voices=[dict(id="v1", notes=[[a, b, 60, 100] for _, a, b in words])],
                leadWords=[dict(text=w, start=a, end=b, line=0) for w, a, b in words],
            )
            trim_s, trim_e, attacks = oke_fit.refine_vocal_onsets(donor, words, 2.00, 3.02)
            self.assertLess(trim_e, 2.94)
            self.assertGreater(trim_e, 2.82)

            # Fit as an `every 2 beats` loop onto a 0, 3, 6 | 8, 11, 14 tresillo carrier.
            lead_bars = [i * 2.0 for i in range(5)]
            carrier_notes = [
                [lead_bars[b] + (s / 16.0) * 2.0, lead_bars[b] + (s / 16.0) * 2.0 + 0.15, 64, 100]
                for b in range(4) for s in (0, 3, 6, 8, 11, 14)
            ]
            lead = dict(
                id="lead", title="Lead", bars=lead_bars, seconds=lead_bars[-1],
                parts=[dict(id="xylo", label="xylophone", notes=carrier_notes)],
            )
            loop = oke.Loop(1, "shake dat ting", "donor", 1, carriers=["xylophone"],
                            warp="tempo", fit=0.6, articulation=0.8, shift="auto", period_beats=2)
            sec = oke.phrase(donor, loop)
            lane = oke_fit.fit_loop_section(donor, sec, loop, lead, lead["parts"], [(0, 4)])
            self.assertEqual(lane["cycleBars"], 1)
            self.assertEqual([c["accentBeats"] for c in lane["clips"]], [0, 2])
            self.assertEqual(len(lane["words"]), 6)
            donor["sections"].append(lane)
            prepare_turns(donor, tmp)
            # Both half-bar clips share one deduplicated warped FLAC stem.
            self.assertEqual(lane["clips"][0]["stem"], lane["clips"][1]["stem"])

    def test_single_word_tracks_the_recorded_stabs_across_irregular_bars(self):
        text = 'A leads Lead.full\nB loops "meow" in Donor\n  carrier = "keys"\n  place = each attack\n'
        _, _, (loop,), _ = oke.parse(text)
        self.assertTrue(loop.each_attack)
        with self.assertRaisesRegex(ValueError, "without a loop period"):
            oke.parse(text.replace("in Donor", "in Donor every 2 bars"))
        lead = dict(bars=[0., 2., 3.71, 5.65, 7.65], seconds=7.65)
        starts = [2.02, 2.35, 2.46, 3.8, 4.03]
        keys = dict(notes=[[t, t+.08, 60, 100] for t in [1., *starts, 6.]])
        chords = dict(notes=[[t+.012, t+.09, 64, 80] for t in starts])
        source = dict(bars=[0., 2.], leadWords=[dict(text="Meow", start=.2, end=.44)])
        lane = oke_fit.each_attack(oke.phrase(source, loop), lead, [keys, chords], 1, 3)
        self.assertEqual(lane["lineStarts"], [0, 3])
        part = dict(mic=1, sourceSong="donor", section=lane["id"], startBar=1, endBar=3, repeat=False, rate=1)
        source["sections"] = [lane]
        with tempfile.TemporaryDirectory() as tmp:
            guide = Path(tmp) / "guide.wav"
            _write_mono_wav(guide, .4*np.sin(2*np.pi*330*np.arange(48000)/48000))
            source["_stems"] = {"guide": str(guide)}
            prepare_turns(source, Path(tmp))
            clips = list(audio.recorded_phrases(lead, {"donor": source}, [part], 1))
            cues = list(audio._project(source, lead, part, lane, [(a, b, w) for w, a, b in lane["words"]]))
            np.testing.assert_allclose([c[0] for c in cues], starts)
            np.testing.assert_allclose([c[3] for c in clips], starts)
            for clip, next_at in zip(clips, starts[1:] + [5.65]):
                self.assertLess(clip[4], next_at)
                self.assertGreater(np.max(np.abs(oke_fit._read_mono_slice(*clip[:3]))), .1)

    def test_written_words_and_syllables_land_on_the_carriers_attacks(self):
        sr, bar = 48000, 2.4
        guide = np.zeros(12 * sr, dtype=np.float32)
        words = []
        def say(text, at, length, *bursts):
            """One word, with a burst of its own pitch for each syllable."""
            words.append(dict(text=text, start=at, end=at + length, line=len(words) // 5))
            for offset, hz in bursts:
                i, n = round((at + offset) * sr), round(.13 * sr)
                guide[i:i+n] += .5 * np.sin(2 * np.pi * hz * np.arange(n) / sr) * np.minimum(1, np.arange(n)[::-1] / 1500)
        for start, hz in ((1., 200), (6., 300)):  # The second take is higher.
            say("Yuuu", start, .5, (0, hz))
            say("crank", start + 1.5, .2, (0, hz * 1.5))
            say("dat,", start + 1.75, .2, (0, hz * 2))
            say("Soulja", start + 2., .4, (0, hz * 2.5), (.17, hz * 3))
            say("Boy", start + 2.45, .3, (0, hz * 3.5))
        horns = (0, 2, 3, 4, 5, 6)
        lead = dict(id="lead", title="Lead", bars=[i * bar for i in range(5)], seconds=4 * bar, parts=[dict(
            id="horns", label="horns", notes=[[(b + s / 16) * bar, (b + s / 16) * bar + .08, 60, 100]
                                              for b in range(4) for half in (0, 8) for s in (half + h for h in horns)])])
        source = dict(id="donor", title="Donor", bars=[i * 2. for i in range(7)], seconds=12., sections=[], leadWords=words)
        _, _, (loop,), _ = oke.parse("""A leads Lead.full
B loops "yuuu" #1 + "crank" #2 ... "boy" in Donor every 2 beats
  carrier = "horns"
  place = "yuuu crank dat soul-ja boy"
""")
        with tempfile.TemporaryDirectory() as tmp:
            _write_mono_wav(Path(tmp) / "guide.wav", guide)
            source["_stems"] = {"guide": str(Path(tmp) / "guide.wav")}
            quoted = [oke.phrase(source, loop, 1), oke.phrase(source, oke.replace(loop, phrase="crank ... boy"), 2)]
            lane = oke_fit.place_on_attacks(source, quoted, loop, lead, lead["parts"], [(0, 4)])
            source["sections"].append(lane)
            prepare_turns(source, Path(tmp))
            part = dict(mic=1, sourceSong="donor", section=lane["id"], startBar=0, endBar=4, repeat=True, rate=1)
            heard = np.zeros(round(5 * bar * sr))  # With a second of silence in front.
            for stem, offset, duration, a, *_ in audio.recorded_phrases(lead, {"donor": source}, [part], 1):
                clip = oke_fit._read_mono_slice(stem, offset, duration)
                i = round((1 + a) * sr)
                heard[i:i+len(clip)] += clip
            cues = list(audio._project(source, lead, part, lane, [(a, b, w) for w, a, b in lane["words"]]))
        self.assertEqual(lane["text"], "Yuuu crank dat, Soulja Boy")
        # The first quote comes from the first take and the rest from the second.
        pitches = (200, 450, 600, 750, 900, 1050)
        t = np.arange(round(.02 * sr)) / sr
        for half in range(8):
            for attack, hz in zip(horns, pitches):
                at = (half / 2 + attack / 16) * bar
                def level(start):
                    i = round((1 + start) * sr)
                    return abs(np.dot(heard[i:i+len(t)], np.exp(-2j * np.pi * hz * t)))
                levels = np.array([level(at + d) for d in np.arange(-.05, .08, .005)])
                rise = np.flatnonzero(levels > .5 * levels.max())[0] * .005 - .05 + .01
                self.assertAlmostEqual(rise, 0, delta=.02, msg=(half, hz))
            starts = [a for a, _, _ in cues[5*half:5*half+5]]
            np.testing.assert_allclose(starts, [(half / 2 + s / 16) * bar for s in (0, 2, 3, 4, 6)], atol=.012)

    def test_place_says_what_does_not_fit(self):
        head = 'A leads Lead.full\nB loops "yuuu" + "crank dat" in Donor every 2 beats\n  carrier = "horns"\n'
        for text, message in ((head, "place"), (head + '  place = "yuuu crank dat"\n  fit = 50%\n', "Leave out fit"),
                              (head.replace(" every 2 beats", "") + '  place = "yuuu crank dat"\n', "every")):
            with self.assertRaisesRegex(ValueError, message):
                oke.parse(text)
        *_, (loop,), _ = oke.parse(head + '  place = "yuuu crank dat"\n')
        words = [dict(text=w, start=a, end=a + .3, line=0) for w, a in (("Yuuu", 0.), ("crank", .5), ("dat", 1.))]
        source = dict(id="d", title="Donor", bars=[0., 2., 4.], seconds=4., sections=[], leadWords=words, _stems={})
        lead = dict(bars=[0., 2., 4.], parts=[dict(notes=[[b + s, b + s + .1, 60, 100] for b in range(4) for s in (0, .25, .5, .75)])])
        def place(written):
            quoted = [oke.phrase(source, oke.replace(loop, phrase=p)) for p in ("yuuu", "crank dat")]
            return oke_fit.place_on_attacks(source, quoted, oke.replace(loop, place=written), lead, lead["parts"], [(0, 2)])
        with self.assertRaisesRegex(ValueError, "has 4 attacks every 2 beats, on sixteenths 0 2 4 6. place has 3"):
            place("yuuu crank dat")
        with self.assertRaisesRegex(ValueError, "'soulja' in place isn't the next word"):
            place("yuuu crank dat soulja")
        with self.assertRaisesRegex(ValueError, "no room for 'dat'"):
            place("yuuu . . crank")
        # A dot leaves an attack to the instrument.
        lane = place("yuuu . crank dat")
        starts = [clip["pickup"] + clip["accentBeats"] / 2 + w[0] for clip in lane["clips"][:2] for w in clip["wordOffsets"]]
        np.testing.assert_allclose(starts, [0, .5, .75], atol=1e-6)

    def test_place_on_beats_preserves_unwarped_linear_rhythm(self):
        text = (
            'A leads Lead.full\n'
            'B loops "yuuu" + "crank dat" in Donor every 2 bars\n'
            '  carrier = "horns"\n'
            '  place = beats 1, 5\n'
            '  warp = tempo\n'
        )
        *_, (loop,), _ = oke.parse(text)
        self.assertEqual(loop.place_beats, (0.0, 4.0))
        words = [
            dict(text="Yuuu", start=0.0, end=0.6, line=0),
            dict(text="crank", start=1.0, end=1.4, line=0),
            dict(text="dat", start=1.4, end=1.8, line=0),
        ]
        source = dict(id="d", title="Donor", bars=[0.0, 3.2, 6.4], seconds=6.4, sections=[], leadWords=words, _stems={})
        lead = dict(bars=[0.0, 2.72, 5.44, 8.16], seconds=8.16)
        quoted = [oke.phrase(source, oke.replace(loop, phrase=p)) for p in ("yuuu", "crank dat")]
        sec = oke_fit.place_on_beats(source, quoted, loop, lead, [(0, 2)])
        self.assertEqual(len(sec["clips"]), 2)
        for clip in sec["clips"]:
            # Strictly 2-point linear warpmap: zero internal syllable warping.
            self.assertEqual(len(clip["warpMap"][0]), 2)
            self.assertAlmostEqual(clip["warpMap"][1][1] / clip["warpMap"][0][1], 2.72 / 3.2, places=3)
        # Reject mismatched beat counts or out-of-period beats.
        with self.assertRaisesRegex(ValueError, "lists 1 beats for 2 quotes"):
            oke.parse(text.replace("beats 1, 5", "beats 1"))
        with self.assertRaisesRegex(ValueError, "within the loop period"):
            oke.parse(text.replace("beats 1, 5", "beats 1, 9"))

    def test_single_short_outlier_bar_does_not_squash_final_word(self):
        # 8 bars at 2.0s/bar, except one glitchy short bar (1.4s) at bar 7.
        bars = [0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 12.0, 13.4, 15.4]
        donor = dict(
            id="donor", title="Donor", bars=[0.0, 2.0, 4.0, 6.0], seconds=6.0,
            sections=[], _stems={},
            voices=[dict(id="v1", notes=[[2.0, 2.5, 60, 100], [3.4, 3.95, 60, 100]])],
            leadWords=[
                dict(text="start", start=2.0, end=2.5, line=0),
                dict(text="mid", start=2.8, end=3.3, line=0),
                dict(text="finish", start=3.4, end=3.95, line=0),
            ],
        )
        notes = [[bars[b], bars[b] + 0.2, 60, 100] for b in range(8)]
        lead = dict(id="lead", title="Lead", bars=bars, seconds=bars[-1],
                    parts=[dict(id="s", label="synth", notes=notes)])
        loop = oke.Loop(1, "start ... finish", "donor", 1, carriers=["synth"],
                        warp="tempo", fit=0.0, shift=0.0)
        sec = oke.phrase(donor, loop)
        lane = oke_fit.fit_loop_section(donor, sec, loop, lead, lead["parts"], [(0, 8)])
        last_a, last_b = lane["clips"][0]["wordOffsets"][-1]
        # Final word (~0.55s in source) must stay close to 0.55s, never squashed by the 1.4s outlier bar.
        self.assertGreater(last_b - last_a, 0.45)

    def test_elide_parsing_and_carrier_note_staccato_to_legato(self):
        text = """
B loops "shake dat ting" in donor every 2 beats
  carrier = "xylophone"
  align downbeat
  warp = tempo
  fit = 100%
  elide = 25%
  elide at bar 5 = 75%
  elide at bar 9 = 100%
  wet = 100%

A leads target.full
"""
        _, _, loops, _ = oke.parse(text)
        self.assertAlmostEqual(loops[0].elide, 0.25)
        self.assertEqual(loops[0].elide_by_bar, [(4, 0.75), (8, 1.0)])

        # Synthetic ringing xylophone chords (90% written duty) + an isolated hit before a 2-bar rest.
        bars = [i * 2.0 for i in range(13)]
        # Tresillo hits in bars 0..3, 4..7, 8..10; single isolated 0.15s hit at bar 11 before rest.
        notes = []
        for b in range(10):
            for s in (0, 3, 6, 8, 11, 14):
                a = bars[b] + s * (2.0 / 16.0)
                notes.append([a, a + 0.34, 69, 110])
                notes.append([a + 0.005, a + 0.35, 73, 110])
        notes.append([bars[11], bars[11] + 0.15, 69, 110])
        track = dict(id="xylo", label="xylophone", notes=notes)

        # Monotonicity across elide = 0%, 25%, 50%, 75%, 100% on bar 0..2:
        med_durs = []
        for e in (0.0, 0.25, 0.50, 0.75, 1.0):
            out = list(audio._carrier_notes(track, 0.0, 4.0, hold=False, bars=bars, elide=e))
            durs = [b - a for a, b, _, _ in out]
            med_durs.append(float(np.median(durs)))
        for lo_d, hi_d in zip(med_durs, med_durs[1:]):
            self.assertLessEqual(lo_d, hi_d + 1e-9)
        # Tight staccato at elide=25% must cut ringing 0.34s xylophone notes well below 0.20s.
        self.assertLess(med_durs[1], 0.19)
        # Full elide=100% must stretch notes to the next chord onset (~0.375s).
        self.assertGreater(med_durs[-1], 0.35)

        # Isolated 0.15s hit before a 2-bar rest must NOT be stretched into a drone at elide=25% or 50%.
        for e in (0.25, 0.50):
            iso = [n for n in audio._carrier_notes(track, bars[11], bars[12], hold=False, bars=bars, elide=e)]
            self.assertEqual(len(iso), 1)
            self.assertLessEqual(iso[0][1] - iso[0][0], 0.151)

        # Bar-varying elideByBar changes durations mid-song (bar 0 staccato < bar 5 semi-elided < bar 9 hold).
        varied = list(audio._carrier_notes(
            track, 0.0, bars[10], hold=False, bars=bars, elide=0.25, elide_by_bar=[(4, 0.75), (8, 1.0)]
        ))
        b0 = [b - a for a, b, _, _ in varied if bars[0] <= a < bars[1]]
        b5 = [b - a for a, b, _, _ in varied if bars[5] <= a < bars[6]]
        b9 = [b - a for a, b, _, _ in varied if bars[9] <= a < bars[10]]
        self.assertLess(np.median(b0), np.median(b5))
        self.assertLess(np.median(b5), np.median(b9))

    def test_downbeat_phrase_stays_anchored_on_dense_strums(self):
        # Dense strum profile like Wonderwall: strong attacks at 0, 1, 2, 4, 6, 7 sixteenths (in 0.5-bar period).
        attacks = [(0.0 / 16, 0.92), (1.0 / 16, 0.73), (2.0 / 16, 0.88),
                   (3.0 / 16, 0.28), (4.0 / 16, 1.00), (6.0 / 16, 0.76), (7.0 / 16, 0.89)]
        prof = oke_fit.CarrierProfile(period=0.5, attacks=attacks,
                                      coverage=np.ones(32, dtype=np.float64), wrapped=True)
        # 3-word phrase starting on beat 1 (0, 3, 6 sixteenths).
        att = [0.0, 3.0 / 16, 6.0 / 16]
        starts = [0.0, 3.0 / 16, 6.0 / 16]
        ends = [2.0 / 16, 5.0 / 16, 7.5 / 16]
        res = oke_fit.fit_word_phases(prof, att, starts, ends,
                                      fit=1.0, articulation=0.8, shift="auto", max_stretch=1.25)
        # Must stay locked on the downbeat (within +/- 0.03 bars), never jumping onto the 2nd sixteenth (0.0625)!
        self.assertLess(abs(res.fitted[0]), 0.03)

    def test_acoustic_onsets_override_shifted_whisper_word_boxes(self):
        sr = 48000
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            # True acoustic syllables at 1.00, 1.45, 1.90, 2.35s (bar=2.40s -> 0, 3, 6, 9 sixteenths).
            guide = np.zeros(4 * sr, dtype=np.float32)
            for pos in (1.00, 1.45, 1.90, 2.35):
                i = int(pos * sr)
                guide[i : i + 7200] = 0.6 * np.sin(2 * np.pi * 300 * np.arange(7200) / sr) * np.hanning(7200)
            gpath = tmp / "shifted.wav"
            _write_mono_wav(gpath, guide, sr)

            # Corrupt Whisper boxes: word 0 sits in silence (0.30..0.99), word 1 sits on syllable 0 (0.99..1.25)!
            words = [
                ["shake", 0.30, 0.99],
                ["that", 0.99, 1.25],
                ["ting", 1.25, 1.85],
                ["miss", 1.85, 2.60],
            ]
            donor = dict(
                id="donor", title="Donor", bars=[-1.40, 1.00, 3.40], seconds=4.0,
                sections=[], _stems={"guide": str(gpath)},
                voices=[dict(id="v1", notes=[[a, b, 60, 100] for _, a, b in words])],
                leadWords=[dict(text=w, start=a, end=b, line=0) for w, a, b in words],
            )
            onsets = oke_fit.detect_acoustic_onsets(donor, 0.30, 2.60)
            self.assertEqual(len(onsets), 4)
            # P-centers (55% rise of 150ms Hann syllables) land ~35-55ms after each syllable start.
            for got, exp in zip(onsets, (1.04, 1.49, 1.94, 2.39)):
                self.assertAlmostEqual(got, exp, delta=0.035)

            # Mid-phrase selection immediately after a loud prior syllable must NOT drop word 0!
            guide_mid = np.zeros(4 * sr, dtype=np.float32)
            for pos in (0.75, 1.00, 1.45, 1.90):
                i = int(pos * sr)
                guide_mid[i : i + 7200] = 0.6 * np.sin(2 * np.pi * 300 * np.arange(7200) / sr) * np.hanning(7200)
            gpath_mid = tmp / "mid.wav"
            _write_mono_wav(gpath_mid, guide_mid, sr)
            donor_mid = dict(donor, _stems={"guide": str(gpath_mid)})
            mid_onsets = oke_fit.detect_acoustic_onsets(donor_mid, 0.98, 2.15)
            self.assertEqual(len(mid_onsets), 3)
            self.assertAlmostEqual(mid_onsets[0], 1.04, delta=0.035)

            # Also verify `midi = backing-only` parses cleanly in .oke.
            _, _, _, levels = oke.parse("""
B loops "shake" in donor every 1 bar
  carrier = "synth lead"
  align downbeat

A leads target.full
  meter = 4/4
  midi = backing-only
""")
            self.assertEqual(levels["midi"], "backing-only")

    def test_no_example_arrangements_include_full_studio_backing(self):
        import re
        root = Path(__file__).resolve().parents[1] / "examples"
        files = [
            p for p in sorted(root.rglob("*.oke"))
            if not p.name.endswith(".graph.oke") and "graphs" not in p.relative_to(root).parts
        ]
        self.assertGreaterEqual(len(files), 49)
        for path in files:
            text = path.read_text()
            _, _, loops, levels = oke.parse(text, directory=path.parent)
            if not re.search(r"^\s*backing\s*=\s*full\b", text, re.MULTILINE):
                self.assertNotIn("full", levels, f"{path.name} should not mix full studio backing")

        # Single-lead .oke songs also default to drums-only unless `backing = full` is requested.
        zone = Path("/mnt/storage/holmes-karaoke/tracks/midi-zone")
        if zone.is_dir():
            sid = "playlist-rihanna-calvin-harris-we-found-love--a8731ea1797dd6"
            draft, _ = oke.arrange(f"A leads {sid}.full\n  meter = 4/4\n  drums = -10 dB\n", "single", zone)
            self.assertNotIn("full", draft["okeLevels"])
            draft_opt, _ = oke.arrange(
                f"A leads {sid}.full\n  meter = 4/4\n  drums = -10 dB\n  backing = full -16 dB\n",
                "single-opt", zone,
            )
            self.assertEqual(draft_opt["okeLevels"]["full"], -16.0)

    def test_we_found_love_meows_follow_the_backing_score(self):
        from song_builder_playlist import FinishedRecordings
        example = Path(__file__).resolve().parents[1] / "examples/arp/rihanna-we-found-love-meow.oke"
        text = example.read_text()
        backing, _, loops, levels = oke.parse(text)
        self.assertGreaterEqual(len(loops), 1)
        self.assertTrue(all(loop.phrase == "meow" and loop.each_attack for loop in loops))
        self.assertEqual(levels["midi"], "backing-only")
        self.assertNotIn("full", levels)
        zone = Path("/mnt/storage/holmes-karaoke/tracks/midi-zone")
        available = FinishedRecordings.for_zone(zone)
        if not available.disk or not ({backing} | {loop.recording for loop in loops}) <= {r["id"] for r in available.library()}:
            self.skipTest("Requires the local recording and kitten chant")
        draft, sources = oke.arrange(text, example.stem, zone)
        lead = sources[backing]
        score = audio.compile_draft(lead, sources, draft)
        words = [w for w in score["words"] if w["mic"] in (1, 2, 3)]
        self.assertEqual({w["text"].lower() for w in words}, {"meow"})
        self.assertGreater(len(words), 600)
        self.assertLess(words[0]["start"], 1.5)

    def test_sequenced_arps_sing_through_their_full_recordings(self):
        """I Feel Love, Blue Monday and Smalltown Boy use full imports, not the older practice cuts."""
        from song_builder_playlist import FinishedRecordings
        data = Path("/mnt/storage/holmes-karaoke")
        zone = data / "tracks/midi-zone"
        if not zone.is_dir():
            self.skipTest("The song library is not on this computer")
        # Reads the installed recordings; saves nothing there.
        environment = mock.patch.dict(os.environ, KARAOKE_DATA=str(data),
                                      KARAOKE_IMPORTS=str(data / "private/linux-four/songs"))
        environment.start()
        self.addCleanup(environment.stop)
        arps = Path(__file__).resolve().parents[1] / "examples/arp"
        for name, bars in (("donna-summer-i-feel-love", 188), ("new-order-blue-monday", 246),
                           ("bronski-beat-smalltown-boy", 170)):
            with self.subTest(name):
                text = (arps / (name + ".oke")).read_text()
                recording = oke.parse(text)[0]
                self.assertTrue(recording.startswith("playlist-" + name))
                try:
                    timing = FinishedRecordings.for_zone(zone).analysis(recording)["lyricTiming"]
                except (KeyError, OSError):
                    self.skipTest("The three full recordings are not installed")
                # Words come from the published sheet, not from speech recognition.
                self.assertTrue(timing["source"].startswith("LRCLIB"))
                draft, sources = oke.arrange(text, "Arp", zone)
                lead = sources[draft["song"]]
                self.assertEqual(len(lead["bars"]) - 1, bars)
                bass = next(t for t in audio.carrier_tracks(lead) if t["label"] == "synth bass")
                played = {bar for a, b in oke.runs(lead["bars"], [bass], []) for bar in range(a, b)}
                for option in draft["chantOptions"]:
                    score = audio.compile_draft(lead, sources, audio.choose_chant(draft, option))
                    def sung(mics):
                        return {math.floor(audio.bar_phase(lead["bars"], (e["start"] + e["end"]) / 2))
                                for e in score["events"] if e["mic"] in mics}
                    self.assertGreater(len(sung({1}) & played), .97 * len(played), option["label"])
                    # Nobody waits more than ten bars for the first robot line.
                    self.assertLessEqual(min(sung({1, 2, 3})), 10)

    def test_ring_of_fire_sings_its_bassline_in_sixteenths(self):
        """The record's bass plays on the beat; the robot repeats each note four times."""
        from song_builder_playlist import FinishedRecordings
        data = Path("/mnt/storage/holmes-karaoke")
        zone = data / "tracks/midi-zone"
        if not zone.is_dir():
            self.skipTest("The song library is not on this computer")
        environment = mock.patch.dict(os.environ, KARAOKE_DATA=str(data),
                                      KARAOKE_IMPORTS=str(data / "private/linux-four/songs"))
        environment.start()
        self.addCleanup(environment.stop)
        path = Path(__file__).resolve().parents[1] / "examples/arp/johnny-cash-ring-of-fire.oke"
        text = path.read_text()
        try:
            FinishedRecordings.for_zone(zone).analysis(oke.parse(text)[0])
        except (KeyError, OSError):
            self.skipTest("Ring of Fire is not installed")
        draft, sources = oke.arrange(text, "Arp", zone)
        lead = sources[draft["song"]]
        for option in draft["chantOptions"]:
            with self.subTest(option["label"]):
                score = audio.compile_draft(lead, sources, audio.choose_chant(draft, option))
                notes = [e for e in score["events"] if e["mic"] == 1]
                step = [audio.bar_phase(lead["bars"], e["start"]) * 16 for e in notes]
                # The bar before the first measured downbeat is only an estimate.
                self.assertLess(max(abs(x - round(x)) for x in step if x > 15), .1)
                # No sixteenth is skipped or doubled between the band's entry and the fade.
                self.assertEqual({round(b - a) for a, b in zip(step, step[1:])}, {1})
                self.assertGreater(notes[-1]["end"], 150)
                # The gaps keep repeated notes apart.
                self.assertTrue(all(a["end"] < b["start"] for a, b in zip(notes, notes[1:])))
                # G, D, C and A: the roots and fifths of the song's three chords.
                self.assertEqual({e["pitch"] for e in notes}, {36, 38, 43, 45})


if __name__ == "__main__":
    unittest.main()
