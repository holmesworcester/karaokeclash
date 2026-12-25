"""Exercise the desk's pitch controls through the native float microphone input."""

import ctypes as C
from pathlib import Path
import sys
import unittest

import numpy as np
from scipy import signal

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from audio import FP, PARAMS
from clip_clock import ClipClock
from desk_audio import DeskAudio
from song_key import vocal_scale_mask

RATE = 48000


def mic_render(
    mic,
    events,
    *,
    tune=True,
    harmonize=True,
    ms=40,
    key="C major",
    lane=0,
    key_change=None,
    key_fields=None,
    harmony_mix=None,
    return_stereo=False,
    rubber=False,
):
    duration = len(mic) / RATE
    clip = dict(start=0.0, end=duration, bpm=120, track="recording", backingHarmonyMs=events)
    clip.update(key_fields or {})
    audio = DeskAudio()
    try:
        audio.prepare_track(np.zeros(len(mic) * 2, "i2"), None, clip)
        audio.call("stage_clock", *audio.clock_args(ClipClock(clip)))
        audio.call("launch_at", -1, 0)
        audio.call("transport", 0, 1)
        audio.call("live", lane, 1)
        mask = vocal_scale_mask(key)
        values = (C.c_float * len(PARAMS))(*(p[3] for p in PARAMS))
        audio.call("config", lane, 0, b"", mask if tune else 0, 16 if rubber else 0, values)
        audio.call("live_vocals", lane, ms, harmonize, mask)
        if harmony_mix is not None:
            audio.call("harmony_mix", lane, *harmony_mix)
        audio.call("master", 0.0, 0)
        stereo = np.zeros((2, len(mic)), "f4")
        mic = np.ascontiguousarray(mic, dtype="f4")
        inputs = (FP * 4)()
        boundary = round(key_change[0] * RATE) if key_change else len(mic)
        for a, b in ((0, boundary), (boundary, len(mic))):
            if b <= a:
                continue
            if a:
                mask = vocal_scale_mask(key_change[1])
                audio.call("config", lane, 0, b"", mask if tune else 0, 16 if rubber else 0, values)
                audio.call("live_vocals", lane, ms, harmonize, mask)
            inputs[lane] = mic[a:].ctypes.data_as(FP)
            audio.call("render", inputs, *(x[a:].ctypes.data_as(FP) for x in stereo), b - a)
        return stereo if return_stereo else stereo.mean(axis=0)
    finally:
        audio.close()


def hz(note):
    return 440 * 2 ** ((note - 69) / 12)


def vowel(notes):
    phase = 2 * np.pi * np.cumsum(hz(np.asarray(notes))) / RATE
    return (0.13 * np.sin(phase) + 0.06 * np.sin(2 * phase) + 0.034 * np.sin(3 * phase)).astype("f4")


def fundamental(x):
    window = np.hanning(len(x))
    spec = np.abs(np.fft.rfft(x * window, n=32768))
    peaks = signal.find_peaks(spec[:1800], height=np.max(spec) * 0.20)[0]
    k = next((k for k in peaks if k * RATE / 32768 > 80), 1)
    a, b, c = np.log(np.maximum(1.0e-10, spec[k - 1 : k + 2]))
    return (k + 0.5 * (a - c) / (a - 2 * b + c)) * RATE / 32768


def pitch(x):
    return 69 + 12 * np.log2(fundamental(x) / 440)


class LiveHarmonies(unittest.TestCase):
    def test_relative_harmony_and_rests_reach_the_live_mic_return(self):
        events = [[200, 850, [4]], [950, 1550, [-3]]]
        mic = vowel(np.r_[np.full(48000, 60.15), np.full(48000, 64.12)])
        dry = mic_render(mic, events, tune=False, harmonize=False)
        wet = mic_render(mic, events, tune=False) - dry
        for a, b, expected in ((0.35, 0.80, 64), (1.16, 1.5, 60)):
            self.assertAlmostEqual(pitch(wet[int(a * RATE) : int(b * RATE)]), expected, delta=0.35)
        for a, b in ((0.02, 0.18), (0.865, 0.94), (1.57, 1.95)):
            self.assertLess(np.max(abs(wet[int(a * RATE) : int(b * RATE)])), 0.0001)

    def test_rubber_band_follows_section_keys_retune_and_chart_rests(self):
        # One flat D. The key change moves the correction target from C# to D.
        mic = vowel(np.full(2 * RATE, 61.35))
        song = dict(rubber=True, key="D major", key_change=(1.0, "C major"), lane=2)
        snap = mic_render(mic, [], ms=0, **song)
        slow = mic_render(mic, [], ms=100, **song)
        self.assertAlmostEqual(pitch(snap[24000:42000]), 61, delta=.12)
        self.assertAlmostEqual(pitch(snap[50000:52500]), 62, delta=.15)
        self.assertLess(pitch(slow[50000:52500]), 61.65)
        self.assertAlmostEqual(pitch(slow[-12000:]), 62, delta=.12)
        chart = [[150, 750, [3]], [1100, 1750, [7]]]
        backing = mic_render(mic, chart, ms=0, **song) - snap
        self.assertAlmostEqual(pitch(backing[12000:30000]), 64, delta=.15)
        self.assertAlmostEqual(pitch(backing[60000:78000]), 69, delta=.15)
        self.assertLess(np.max(abs(backing[38000:47000])), .0001)

    def test_rubber_band_autotune_starts_a_new_phrase_in_tune_even_with_slow_retune(self):
        # Two flat D notes an octave apart should both start on D# after a
        # breath, even when retuning within a phrase is deliberately slow.
        silence = np.zeros(round(.35 * RATE), "f4")
        length = round(.65 * RATE)
        mic = np.concatenate([part for note in (50.15, 62.15)
                              for part in (silence, vowel(np.full(length, note)))])
        wet = mic_render(mic, [], ms=40, key="E major", rubber=True, lane=2)
        attack = round(.024 * RATE)
        for onset, target in ((len(silence), 51.), (2 * len(silence) + length, 63.)):
            with self.subTest(target=target):
                # The former lookahead delayed the entire attack by 24 ms.
                audible = np.flatnonzero(np.abs(wet[onset:onset + attack]) > .02)
                self.assertGreater(len(audible), 0)
                first = onset + int(audible[0])
                self.assertAlmostEqual(pitch(wet[first:first + attack]), target, delta=.30)
                self.assertAlmostEqual(pitch(wet[first + round(.030 * RATE):first + round(.120 * RATE)]),
                                       target, delta=.2)

    def test_harmony_level_pan_and_width_on_the_stereo_return(self):
        # A lead with a changing recorded interval and silence at both ends.
        mic = .45 * vowel(np.full(RATE, 60.12))
        events = [[120, 460, [4]], [460, 850, [7]]]
        def render(mix, enabled=True):
            return mic_render(mic, events, lane=2, harmonize=enabled, harmony_mix=mix, return_stereo=True)

        dry = render((0, 0, 0), False)
        center = render(None) - dry
        np.testing.assert_allclose(center[0], center[1], atol=1e-7)
        self.assertGreater(np.max(abs(center)), .005)
        for db in (-12, 6, 12):
            np.testing.assert_allclose(render((db, 0, 0)) - dry, center * 10**(db/20), atol=2e-6)
        np.testing.assert_allclose(render((-60, .5, 1)), dry, atol=1e-7)
        np.testing.assert_allclose(render((12, 1, 1), False), dry, atol=1e-7)
        for position, audible in ((-1, 0), (1, 1)):
            wet = render((0, position, 1)) - dry
            np.testing.assert_allclose(wet[1-audible], 0, atol=1e-7)
            np.testing.assert_allclose(wet[audible], np.sqrt(2) * center[0], atol=2e-6)
        wide = render((0, 0, 1)) - dry
        np.testing.assert_allclose(wide.mean(axis=0), center[0], atol=2e-7)
        self.assertGreater(np.linalg.norm(wide[1] - wide[0]), .3 * np.linalg.norm(center[0]))
        for channel in wide:
            np.testing.assert_allclose(channel[:RATE//10], 0, atol=1e-7)
            np.testing.assert_allclose(channel[-RATE//10:], 0, atol=1e-7)

    def test_consonant_keeps_its_backing_note_and_quiet_breath_keeps_its_rest(self):
        from tempfile import TemporaryDirectory
        from scipy.io import wavfile
        from backing_harmonies import singer_notes

        # The same held E continues across an unpitched /s/ and starts a
        # separate syllable after an equally long, genuinely silent breath.
        mic = vowel(np.full(RATE, 64))
        fricative = slice(round(0.25 * RATE), round(0.33 * RATE))
        noise = np.random.default_rng(43).normal(0, .035, fricative.stop - fricative.start)
        mic[fricative] = signal.sosfilt(signal.butter(3, 3000, fs=RATE, btype="highpass", output="sos"), noise)
        mic[round(.57 * RATE):round(.65 * RATE)] = 0
        with TemporaryDirectory() as folder:
            path = Path(folder) / "singer.wav"
            wavfile.write(path, RATE, mic)
            notes = singer_notes(path, 0, 1)
        self.assertTrue(any(a <= 290 < b and key == 64 for a, b, key, _ in notes), notes)
        self.assertFalse(any(a <= 610 < b for a, b, _, _ in notes), notes)

    def test_word_final_hiss_admitted_before_the_gate_reaches_the_render_once(self):
        from harmony_matching import consonant_losses, word_endings

        mic = vowel(np.full(RATE, 60.0)) * (np.arange(RATE) < .48*RATE)
        rng = np.random.default_rng(42)
        hiss = signal.sosfilt(signal.butter(4, 3800, btype="highpass", fs=RATE, output="sos"),
                              rng.normal(0, .08, round(.12*RATE)))
        for start in (.50, .80):
            i = round(start*RATE)
            mic[i:i+len(hiss)] = hiss
        dry = mic_render(mic, [], tune=False, harmonize=False)
        wet = mic_render(mic, [[0, 620, [4]]], tune=False) - dry
        # The second /s/ is an independent response outside the owned word.
        self.assertLess(np.max(abs(wet[round(.82*RATE):])), .0001)
        stop = round(.70*RATE)
        muted = wet.copy()
        muted[round(.53*RATE):stop] = 0
        self.assertTrue(consonant_losses(mic[:stop], muted[:stop], RATE, 33))
        self.assertFalse(consonant_losses(mic[:stop], wet[:stop], RATE, 33))
        label = [("ends", 0, 620)]
        bad = word_endings(mic[:stop], mic[:stop], muted[:stop], RATE, 33, label)[0]
        fixed = word_endings(mic[:stop], mic[:stop], wet[:stop], RATE, 33, label)[0]
        self.assertGreaterEqual(bad["missingBothMs"], 100)
        self.assertLessEqual(fixed["missingBothMs"], 10)

    def test_word_report_detects_a_lost_voiced_release(self):
        from harmony_matching import consonant_losses, word_endings

        # A low, resonant nasal ending lacks the high-band noise of an /s/.
        mic = vowel(np.full(RATE, 59.0))
        cut = round(.62*RATE)
        mic[cut:] = signal.sosfilt(signal.butter(3, 650, fs=RATE, output="sos"), mic[cut:])*.42
        mic[round(.79*RATE):] = 0
        clipped = mic.copy()
        clipped[cut:] = 0
        self.assertFalse(consonant_losses(mic, clipped, RATE, 0))
        ending = word_endings(mic, mic, clipped, RATE, 0, [("sing", 250, 790)])[0]
        self.assertGreaterEqual(ending["missingBothMs"], 150)

    def test_pitch_review_finds_local_wobble_without_flagging_a_shared_octave_leap(self):
        from harmony_matching import pitch_excursions

        t = np.arange(2*RATE)/RATE
        notes = np.where(t<1.1, 60., 72.)
        studio = vowel(notes)
        delay = round(.05*RATE)
        clean = np.r_[np.zeros(delay), studio]
        self.assertFalse(pitch_excursions(studio, clean, RATE, 50)["flags"])
        shaking = (t>.35) & (t<.92)
        wet = np.r_[np.zeros(delay), vowel(notes+.85*np.sin(2*np.pi*6*t)*shaking)]
        review = pitch_excursions(studio, wet, RATE, 50)
        self.assertLess(abs(review["medianOffsetCents"]), 10)
        self.assertTrue(any(250 <= row["startMs"] < 850 and row["renderedSwingCents"] > 100
                            for row in review["flags"]))
        self.assertTrue(all(row["endMs"] < 1200 for row in review["flags"]))

    def test_vibrato_near_a_semitone_boundary_keeps_the_backing_note(self):
        time = np.arange(2 * RATE) / RATE
        center = np.where(time < .30, 60., np.where(time < 1.40, 60.32, 62.))
        mic = vowel(center + .30 * np.sin(2 * np.pi * 5.4 * time))
        off = mic_render(mic, [], tune=False, harmonize=False)
        for ms in (0, 40):
            wet = mic_render(mic, [[0, 2000, [4]]], tune=False, ms=ms) - off
            held = [pitch(wet[round((t-.016)*RATE):round((t+.016)*RATE)])
                    for t in np.arange(.40, 1.39, .01)]
            lo, hi = np.percentile(held, [5, 95])
            if ms == 0:
                self.assertGreater(lo, 63.85)
                self.assertLess(hi, 64.15)
            else:
                # Natural tuning keeps some sung vibrato on the same E.
                self.assertLess(hi - lo, .8)
                self.assertGreater(hi - lo, .25)
                self.assertAlmostEqual(np.median(held), 64, delta=.15)
            self.assertAlmostEqual(pitch(wet[-16000:]), 65, delta=.2)

    def test_held_backing_note_survives_a_moving_lead_in_a_whole_tone_gap(self):
        # On "Fire" the lead rises from Db toward D on a held F backing.
        # The recorded interval narrows from four semitones to three. Rounding
        # both pitches down made the backing dip a whole tone to Eb.
        time = np.arange(2 * RATE) / RATE
        middle = (time >= .55) & (time < 1.40)
        source = vowel(61.0 + .75 * middle + .10 * np.sin(2 * np.pi * 5 * time))
        chart = [[0, 550, [4]], [550, 1400, [3]], [1400, 2000, [4]]]
        tuned = mic_render(source, chart, key="Gb major", harmonize=False)
        backing = mic_render(source, chart, key="Gb major") - tuned
        for start, end in ((.20, .45), (.85, 1.20), (1.65, 1.90)):
            self.assertAlmostEqual(pitch(backing[round(start * RATE):round(end * RATE)]), 65, delta=.25)

    def test_retune_time_reaches_the_isolated_backing_without_delaying_its_entry(self):
        mic = vowel(np.full(RATE * 2, 61.35))
        chart = [[150, 2000, [5]]]
        # This scale change moves only the requested backing target, F# to F.
        # Bypass lead tuning and subtract the dry mic to measure the return.
        options = dict(tune=False, key="D major", key_change=(1., "C major"))
        dry = mic_render(mic, chart, harmonize=False, **options)
        crossings = {}
        for ms in (0, 20, 40, 80):
            wet = mic_render(mic, chart, ms=ms, **options) - dry
            self.assertAlmostEqual(pitch(wet[round(.18*RATE):round(.22*RATE)]), 66, delta=.45)
            self.assertAlmostEqual(pitch(wet[-12000:]), 65, delta=.10)
            centers = np.arange(.975, 1.40, .001)
            notes = np.array([pitch(wet[round((t-.012)*RATE):round((t+.012)*RATE)])
                              for t in centers])
            crossings[ms] = [round(1000*(centers[np.flatnonzero(notes < target)[0]] - 1))
                             for target in (65.9, 65.5, 65.1)]
        self.assertLess(crossings[0][2] - crossings[0][0], 14)
        for ms in (20, 40, 80):
            self.assertAlmostEqual(crossings[ms][1] - crossings[0][1], ms, delta=5)
        print("Backing retune 10%, 50%, 90% crossing times (ms)", crossings)

    def test_gate_releases_smoothly_without_dipping_at_adjacent_notes(self):
        mic = vowel(np.full(RATE, 60.0))
        chart = [[120, 400, [4]], [400, 713, [3]]]
        dry = mic_render(mic, [], tune=False, harmonize=False)
        wet = mic_render(mic, chart, tune=False) - dry
        peak = np.max(abs(wet))
        release = round(.713 * RATE)
        self.assertGreater(peak, .02)
        self.assertLess(np.max(abs(wet[release-12:release+12])), .08 * peak)
        for t in (.398, .400, .402):
            window = wet[round((t-.001)*RATE):round((t+.001)*RATE)]
            self.assertGreater(np.max(abs(window)), .12 * peak)

    def test_glide_half_life_from_rendered_pitch(self):
        for rubber in (False, True):
            with self.subTest(rubber=rubber):
                self.check_glide_half_life(rubber)

    def check_glide_half_life(self, rubber):
        mic = vowel(np.full(RATE * 2, 61.35))
        crossings = {}
        for ms in (0, 15, 40, 80):
            y = mic_render(mic, [], ms=ms, key="D major", key_change=(1.0, "C major"), rubber=rubber)
            ts = np.arange(0.995, 1.34, 0.001)
            pitches = np.asarray(
                [pitch(y[round((t - 0.010) * RATE) : round((t + 0.010) * RATE)]) for t in ts]
            )
            self.assertAlmostEqual(pitch(y[-12000:]), 62.0, delta=0.10)
            crossings[ms] = [
                float((ts[np.flatnonzero(pitches >= v)[0]] - 1) * 1000) for v in (61.1, 61.5, 61.9)
            ]
        snap = crossings[0][1]
        self.assertLess(crossings[0][2] - crossings[0][0], 14)
        for ms in (15, 40, 80):
            self.assertAlmostEqual(crossings[ms][1] - snap, ms, delta=5)
        print("Retune 10%, 50%, 90% crossing times (ms) from a live key change", crossings)

    def test_authored_short_key_drives_both_mic_and_harmony(self):
        self.assertEqual(vocal_scale_mask("B♭"), vocal_scale_mask("Bb major"))
        self.assertEqual(vocal_scale_mask("F#m"), vocal_scale_mask("F# minor"))
        self.assertEqual(vocal_scale_mask("A-flat major"), vocal_scale_mask("Ab major"))
        self.assertEqual(vocal_scale_mask("Unknown"), 4095)
        self.assertNotEqual(vocal_scale_mask("G Mixolydian (+ B♭)"), 4095)
        source = vowel(np.full(RATE, 60.26))
        line = [[0, 1000, [7]]]
        short = mic_render(source, line, key="B", key_fields={"key": "B", "keySource": "provided"})
        explicit = mic_render(source, line, key="B major", key_fields={"key": "B major", "keySource": "provided"})
        np.testing.assert_allclose(short, explicit, atol=1e-6)
        lead = mic_render(source, line, key="B", harmonize=False)
        chromatic = mic_render(source, line, key="Unknown", harmonize=False)
        self.assertAlmostEqual(pitch(lead[RATE//2:]), 61, delta=.24)
        self.assertAlmostEqual(pitch(chromatic[RATE//2:]), 60, delta=.24)
        self.assertAlmostEqual(pitch((short-lead)[RATE//2:]), 68, delta=.35)

    def test_authored_modulation_uses_only_measurements_of_the_written_keys(self):
        from song_key import key_timeline, vocal_key_source
        sections = [dict(startMs=i * 500, endMs=(i + 1) * 500, key=key, confidence=.8)
                    for i, key in enumerate(["C minor", "G major", "Ab major", "E major"])]
        fields = dict(key="G → A♭", keySource="provided", keyDetection=dict(sections=sections))
        resolved = key_timeline(vocal_key_source(fields), 2000)
        self.assertEqual([(x["startMs"], x["endMs"], x["key"], x["source"]) for x in resolved],
                         [(0, 1000, "G", "provided"), (1000, 2000, "A♭", "provided")])
        source = vowel(np.full(RATE * 2, 65.1))
        lead = mic_render(source, [], key_fields=fields, harmonize=False)
        self.assertAlmostEqual(pitch(lead[22000:40000]), 66, delta=.24)
        self.assertAlmostEqual(pitch(lead[65000:85000]), 65, delta=.24)

    def test_detected_sections_tune_the_mic_and_harmony_and_an_authored_key_wins(self):
        mic = vowel(np.full(RATE * 2, 61.35))
        chart = [[0, 2000, [5]]]
        sections = [
            dict(startMs=0, endMs=1000, key="D major"),
            dict(startMs=1000, endMs=2000, key="C major"),
        ]
        for source, lead_end, harmony_end in (("detected", 62, 67), ("provided", 61, 66)):
            fields = dict(key="D major", keySource=source, keyDetection=dict(sections=sections))
            tuned = mic_render(mic, chart, key_fields=fields, harmonize=False)
            harmony = mic_render(mic, chart, key_fields=fields) - tuned
            self.assertAlmostEqual(pitch(tuned[24000:42000]), 61, delta=0.15)
            self.assertAlmostEqual(pitch(tuned[-20000:]), lead_end, delta=0.15)
            self.assertAlmostEqual(pitch(harmony[-20000:]), harmony_end, delta=0.25)

    def test_live_singer_onset_and_note_change_latency(self):
        from scipy.ndimage import uniform_filter1d

        t = np.arange(2 * RATE) / RATE
        mic = vowel(np.where(t < 1, 60.0, 62.0)) * (t >= 0.35)
        dry = mic_render(mic, [], tune=False)
        wet = mic_render(mic, [[0, 2000, [4]]], tune=False) - dry

        def onset(pcm):
            energy = np.sqrt(np.maximum(0.0, uniform_filter1d(pcm.astype(float) ** 2, 240)))
            return np.argmax(energy >= 0.3 * np.mean(energy[30000:36000])) / RATE

        delay = 1000 * (onset(wet) - onset(dry))
        self.assertTrue(0 < delay < 50, delay)
        # The singer moves C -> D. Its recorded major third becomes E -> F in C major.
        self.assertAlmostEqual(pitch(wet[25000:43000]), 64.0, delta=0.2)
        self.assertAlmostEqual(pitch(wet[62000:85000]), 65.0, delta=0.2)
        centers = np.arange(0.99, 1.14, 0.001)
        tracking = [pitch(wet[round((c - 0.014) * RATE) : round((c + 0.014) * RATE)]) for c in centers]
        landed = np.flatnonzero(np.abs(np.array(tracking) - 65.0) < 0.25)
        self.assertTrue(len(landed))
        change = 1000 * (centers[landed[0]] - 1)
        self.assertTrue(0 < change < 65, change)
        print(f"Vocal onset delay {delay:.1f} ms, live note change {change:.1f} ms")

    def test_import_splits_the_actual_backing_stem_at_the_change_of_lyrics(self):
        from scipy.io import wavfile
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from backing_harmonies import recording_lines
        from import_queue import save
        from scripted_song import vocal_scores

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            job = root / "job"
            job.mkdir()
            lead_rows = [[["Come", "home"], [[140, 540], [545, 1000]]]]
            backing_rows = [*lead_rows, [["My", "answer"], [[1120, 1390], [1400, 1850]]]]
            save(job / "rows.json", lead_rows)
            t = np.arange(2 * RATE) / RATE
            lead = vowel(np.full(len(t), 60)) * ((t >= 0.14) & (t < 1.0))
            backing = (vowel(np.full(len(t), 64)) + 0.9 * vowel(np.full(len(t), 67))) * (
                (t >= 0.14) & (t < 1.0)
            )
            backing += vowel(np.full(len(t), 69)) * ((t >= 1.12) & (t < 1.85))
            wavfile.write(root / "song.lead.wav", RATE, lead)
            wavfile.write(root / "song.backing-vocals.wav", RATE, backing)
            (root / "song.backing-vocals.lrc").write_text("[00:00.14]Come home\n[00:01.12]My answer")

            # Supply the forced aligner's word times. All note transcription,
            # audio partitioning, MIDI writing and chart generation run here.
            def align(args):
                save(args[3] / "rows.json", backing_rows)

            # A resumed import must replace the old per-hop transcription.
            save(job / "lead-singer-notes.json", [[0, 2000, 40, 100]])
            save(job / "backing-vocals-backing-notes.json", [[0, 2000, 41, 100]])
            parts = {}
            with patch("scripted_song.model_command", side_effect=align):
                primary, _ = vocal_scores(job, root / "song.wav", parts, 2.0, 120, "en", lambda _: None)
            line = recording_lines(dict(parts=parts), job, 2.0)[primary]
            self.assertTrue(any(a <= 500 < b and {4, 7}.issubset(chord) for a, b, chord in line), line)
            self.assertTrue(all(140 <= a < b <= 1000 for a, b, _ in line))
            owned = parts["backing-vocals-double"]
            other = parts["backing-vocals"]
            self.assertEqual(owned["follows"], primary)
            self.assertEqual(other["rows"], backing_rows[1:])
            _, doubled = wavfile.read(job / owned["audio"])
            _, remaining = wavfile.read(job / other["audio"])
            np.testing.assert_array_equal(doubled + remaining, backing)
            self.assertFalse(np.any(doubled[round(1.12 * RATE) :]))
            self.assertFalse(np.any(remaining[:RATE]))

            # The full-song sheet also contains the duet response. On an
            # unsupervised import only the independently heard lead may own it.
            (root / "song.backing-vocals.lrc").unlink()
            save(job / "rows.json", backing_rows)

            def observation(path):
                rows = lead_rows if path.name == "lead.wav" else backing_rows
                return dict(
                    words=[[a, b, word] for labels, times in rows for word, (a, b) in zip(labels, times)]
                )

            parts = {}
            with patch("transcript_audit.recognizer", return_value=(observation, None, None)):
                vocal_scores(job, root / "song.wav", parts, 2.0, 120, "en", lambda _: None)
            self.assertEqual(parts["backing-vocals-double"]["phraseSpansMs"], [[140, 1000]])
            self.assertEqual(parts["backing-vocals"]["role"], "backing-vocal")
            self.assertEqual(parts["backing-vocals"]["rows"], backing_rows[1:])
            self.assertEqual(parts["lead"]["rows"], lead_rows)

    def test_phrase_ownership_polyphonic_notes_and_repeated_cut(self):
        from backing_harmonies import shared_words, split_notes, intervals, project_lines
        from import_job import projection_cycles, BAR

        lead = [[["Come", "home"], [[0, 420], [450, 1000]]]]
        back = [
            [["Come", "home"], [[25, 405], [465, 920]]],
            [["Come", "home"], [[1100, 1550], [1560, 2000]]],
            [["new", "line"], [[0, 450], [450, 920]]],
        ]
        self.assertEqual(shared_words(lead, back), [])  # Conflicting words in the same stem.
        spans = shared_words(lead, back[:2])
        self.assertEqual(spans, [[25, 920]])
        owned, other = split_notes([[0, 600, 64, 90], [400, 1200, 67, 82]], spans)
        self.assertEqual(other, [[0, 25, 64, 90], [920, 1200, 67, 82]])
        chart = intervals([[0, 500, 60, 90], [500, 800, 62, 95]], owned)
        self.assertEqual(
            chart, [[25, 400, [4]], [400, 500, [4, 7]], [500, 600, [2, 5]], [600, 800, [5]]]
        )
        projected = project_lines(chart, projection_cycles([0, 1], 2, [200, 750]))
        self.assertEqual(projected[0][0], round(0.2 * BAR * 1000))
        self.assertEqual(projected[-1][1], round(1.75 * BAR * 1000))


if __name__ == "__main__":
    unittest.main()
