import unittest

import numpy as np
from scipy.signal import butter, coherence, find_peaks, sosfilt, sosfiltfilt, welch
from song_voice_presets import SOUNDS, effective_sound, validate_sounds
from song_voice_render import RATE, render_voice


class SongSounds(unittest.TestCase):
    def test_precedence_and_legacy(self):
        part = {"mic": 2}
        draft = {"parts": [part]}
        self.assertEqual(effective_sound(draft, part), "desk-clear")
        draft.update(globalVoice="hide-and-seek", micVoices={"2": "juno-poly"})
        self.assertEqual(effective_sound(draft, part), "juno-poly")
        part["voicePreset"] = "ems2000"
        draft["globalVoiceOn"] = True
        self.assertEqual(effective_sound(draft, part), "hide-and-seek")
        draft["globalVoiceOn"] = False
        self.assertEqual(effective_sound(draft, part), "ems2000")
        validate_sounds(draft)
        part["voicePreset"] = "unknown"
        with self.assertRaisesRegex(ValueError, "Unknown voice"):
            validate_sounds(draft)

    def test_recorded_mic_audition_uses_saved_effective_sound(self):
        import wave
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from song_builder_desk_native_test import database
        from song_voice_audition import render_mic_preview

        store, draft = database()
        sources = store.sources(draft["id"])
        song = sources["fixture"]
        # Use the existing aligned score and feed a vowel into its original source window.
        t = np.arange(RATE * 2) / RATE
        with TemporaryDirectory() as fixture:
            guide = Path(fixture) / "guide.wav"
            with wave.open(str(guide), "wb") as w:
                w.setparams((1, 2, RATE, 0, "NONE", ""))
                w.writeframes(np.rint(8000 * np.sin(2 * np.pi * 193 * t)).astype("<i2").tobytes())
            song["_stems"]["guide"] = str(guide)
            draft["parts"] = draft["parts"][:1]
            draft["micVoices"] = {"1": "microkorg"}
            draft["globalVoice"] = "vp330-strings"
            with TemporaryDirectory() as tmp:
                samples = []
                for enabled in (False, True):
                    draft["globalVoiceOn"] = enabled
                    path = Path(tmp) / "audition.wav"
                    render_mic_preview(song, sources, draft, 1, 0, path)
                    with wave.open(str(path)) as w:
                        self.assertEqual((w.getframerate(), w.getnchannels()), (RATE, 2))
                        samples.append(np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float))
                for pcm in samples:
                    self.assertGreater(np.std(pcm), 5)
                self.assertGreater(np.std(samples[0] - samples[1]), 5)

    def test_review_offers_individual_wavs_with_recording_credit(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from scipy.io.wavfile import write
        from song_voice_review import decode, recorded_voice, review

        t = np.arange(int(2.5 * RATE)) / RATE
        voice = np.sin(2 * np.pi * 200 * t + 2 * np.sin(2 * np.pi * 4 * t))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root / "take.wav", RATE, (voice * 5000).astype(np.int16))
            write(root / "narrow.wav", 22050, np.zeros(22050, np.int16))
            with self.assertRaisesRegex(ValueError, "22050"):
                recorded_voice(root / "narrow.wav")
            np.testing.assert_array_equal(recorded_voice(root / "take.wav"), decode(root / "take.wav"))
            key = "hide-and-seek"
            row = {
                "mic": "take.wav",
                "reference": "take.wav",
                "micSource": "Singer <one>",
                "micCredit": "Recorded by A & B",
                "micSourceUrl": "https://example.org/recording",
                "passage": "Opening phrase",
                "notes": [[0, 2.5, 57], [0, 2.5, 64]],
            }
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({key: row}))
            with patch("song_voice_review.SOUNDS", {key: SOUNDS[key]}):
                review(manifest, root)
            page = (root / "index.html").read_text()
            section = page.split(f'<section id="{key}">')[1]
            clips = [f"{key}-{label}.wav" for label in ("reference", "desk", "mic")]
            positions = [section.index(f'src="{name}"') for name in clips]
            self.assertEqual(positions, sorted(positions))
            for name in clips:
                self.assertEqual(section.count(f'href="{name}" download'), 1)
            self.assertLess(positions[-1], section.index("<details>"))
            self.assertIn("Singer &lt;one&gt;", section)
            self.assertIn("Recorded by A &amp; B", section)
            self.assertIn(row["micSourceUrl"], section)
            measurements = json.loads((root / "measurements.json").read_text())[key]
            self.assertEqual(measurements["micSource"], row["micSource"])
            self.assertNotEqual((root / clips[0]).read_bytes(), (root / clips[1]).read_bytes())

            stereo = np.stack([np.tile(voice, 2), np.tile(voice * .45, 2)], axis=1)
            write(root / "album.wav", RATE, (stereo * 5000).astype(np.int16))
            row.update(
                context={"audio": "album.wav", "cueSeconds": 2.8, "caption": "After the chorus",
                         "sourceUrl": "https://example.org/song?t=18"},
                previousRender="take.wav",
            )
            manifest.write_text(json.dumps({key: row}))
            with patch("song_voice_review.SOUNDS", {key: SOUNDS[key]}):
                review(manifest, root)
            section = (root / "index.html").read_text().split(f'<section id="{key}">')[1]
            self.assertLess(section.index("Solo focus"), section.index("Original in the song"))
            self.assertIn('data-cue="2.8"', section)
            self.assertIn("After the chorus", section)
            self.assertIn(row["context"]["sourceUrl"], section)
            self.assertIn(f'src="{key}-previous.wav"', section)
            context = decode(root / f"{key}-context.wav", channels=2)
            self.assertEqual(context.shape, (5 * RATE, 2))
            self.assertGreater(np.std(context[:, 0]), 1.8 * np.std(context[:, 1]))

            # A pitch-shifted synthetic reference has a different register from
            # its input. An opt-in match tolerance should reject that mismatch.
            row["maxPresenceErrorDb"] = 0.5
            manifest.write_text(json.dumps({key: row}))
            with patch("song_voice_review.SOUNDS", {key: SOUNDS[key]}):
                with self.assertRaisesRegex(ValueError, "speech-band balance"):
                    review(manifest, root)

    def test_matched_phrase_rejects_wrong_register_neighbor_and_late_entrance(self):
        from song_voice_phrase import measure_phrase

        t = np.arange(RATE) / RATE
        hz = 440 * 2 ** ((68 - 69) / 12)
        envelope = np.clip((t - 0.27) / 0.05, 0, 1)
        # Mix in a middle-C ha on both sides. Matching the pulse alone cannot pass.
        ha = 0.2 * np.sin(2 * np.pi * 261.6 * t) * (np.maximum(0, np.cos(2 * np.pi * 2.5 * t)) ** 4)

        def sung(note_hz):
            return (np.sin(2 * np.pi * note_hz * t) + 0.65 * np.sin(4 * np.pi * note_hz * t)) * envelope

        reference = sung(hz) + ha
        checks = {
            "pitchChecks": [dict(label="Upper A♭", window=[0.46, 0.86], midi=68, floorDb=-24,
                                 cents=30, maxLowerOctaveDb=-12)],
            "attackChecks": [dict(label="Entrance", window=[0.1, 0.45], bandHz=hz, toleranceMs=25)],
        }
        wet = 0.8 * sung(hz * 1.003) + ha
        result = measure_phrase(reference, wet, checks)
        self.assertAlmostEqual(result["pitches"][0]["deskHz"], hz * 1.003, delta=1)
        self.assertLess(abs(result["attacks"][0]["differenceMs"]), 4)
        for label, bad in [
            ("lower octave with an in-tune second harmonic", sung(hz / 2) + ha),
            ("adjacent key", sung(hz * 2 ** (1 / 12)) + ha),
            ("late lead over correct pulse", np.roll(wet - ha, RATE // 12) + ha),
            ("pulse only", ha),
        ]:
            with self.subTest(label=label), self.assertRaises(ValueError):
                measure_phrase(reference, bad, checks)

    def test_catalog_rejects_an_unrelated_guide_before_publishing(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from song_voice_review import review

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / "catalog.json"
            manifest.write_text(json.dumps({"hide-and-seek": {"mic": "unrelated-singer.wav"}}))
            with patch("song_voice_review.SOUNDS", {"hide-and-seek": SOUNDS["hide-and-seek"]}):
                with self.assertRaisesRegex(ValueError, "Missing matched performances: hide-and-seek"):
                    review(manifest, root / "output", require_matched=True)
            self.assertFalse((root / "output").exists())

    def test_korg_listening_pairs_follow_the_shared_chant_score(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from scipy.io.wavfile import write
        from song_voice_review import decode, review

        seconds = 5.4
        t = np.arange(round(RATE * seconds)) / RATE
        dry = (0.2 * np.sin(2 * np.pi * 129 * t) + 0.05 * np.random.default_rng(7).normal(size=t.size))
        dry *= 0.45 + 0.55 * np.sin(2 * np.pi * 2 * t) ** 2
        boundaries = [0, 0.506, 1.011, 1.517, 2.022, 2.697, 3.202, 3.708, 4.213, 4.719, seconds]
        bass = [32, 32, 32, 32, 34, 35, 35, 35, 35, 37]
        top = [58, 59, 58, 59, 61, 61, 63, 61, 63, 65]
        reference = np.zeros_like(t)
        notes = []
        for i, (lo, hi) in enumerate(zip(boundaries, boundaries[1:])):
            window = (t >= lo) & (t < hi)
            for midi in (bass[i], 54, top[i]):
                notes.append([lo, hi, midi])
                phase = 2 * np.pi * (440 * 2 ** ((midi - 69) / 12)) * t[window]
                reference[window] += 0.12 * np.sin(phase) + 0.025 * np.sin(2 * phase)
        presets = {k: SOUNDS[k] for k in ("vc10", "microkorg")}
        with TemporaryDirectory() as temp, patch("song_voice_review.SOUNDS", presets), patch(
            "song_voice_regenerate.SpeechMic"
        ) as speech:
            folder = Path(temp)
            speech.return_value.perform.return_value = dry.astype("f4")
            write(folder / "reference.wav", RATE, reference.astype("f4"))
            shared = {"seconds": seconds, "bpm": 89, "notes": notes, "auditionEnd": 5.065}
            score = folder / "score.json"
            score.write_text(json.dumps({"chant": shared}))
            # The oscillator reference exercises harmony; it has no spoken consonants.
            recipe = json.loads((Path(__file__).parent / "fixtures/song-voice/doin-it-right-korg.json").read_text())
            recipe.pop("minTimingCorrelation")
            recipe["attackChecks"] = []
            recipe_path = folder / "tone-checks.json"
            recipe_path.write_text(json.dumps(recipe))
            row = {"reference": "reference.wav", "matchedPhrase": str(recipe_path),
                   "performanceScore": {"manifest": score.name, "key": "chant"}, "speechModel": "test",
                   "passage": "Opening chant"}
            manifest = folder / "manifest.json"
            manifest.write_text(json.dumps(dict.fromkeys(presets, row)))
            result = review(manifest, folder)
            desk = {}
            for key in presets:
                self.assertEqual(result[key]["notes"], notes)
                self.assertEqual(len(result[key]["matchedPhrase"]["pitches"]), 15)
                first = decode(folder / f"{key}-reference.wav", channels=2).mean(axis=1)
                desk[key] = decode(folder / f"{key}-desk.wav", channels=2).mean(axis=1)
                import wave
                for label in ("reference", "desk"):
                    with wave.open(str(folder / f"{key}-{label}.wav")) as wav:
                        self.assertEqual((wav.getnchannels(), wav.getsampwidth(), wav.getframerate()), (2, 3, RATE))
                        self.assertEqual(wav.getnframes(), round(5.065 * RATE))
                self.assertFalse((folder / f"{key}-pair.mp3").exists())
                self.assertFalse((folder / f"{key}-switch.wav").exists())
                self.assertGreater(np.corrcoef(first, reference[:len(first)])[0, 1], .99)
            self.assertLess(np.corrcoef(*desk.values())[0, 1], .98)
            # The old two-chord example misses the opening bass and the upper voice changes.
            shared["notes"] = [[0, 2.7, n] for n in (44, 54, 58)] + [[2.7, seconds, n] for n in (44, 54, 59)]
            score.write_text(json.dumps({"chant": shared}))
            with self.assertRaisesRegex(ValueError, "G♯1|B3"):
                review(manifest, folder)

    def test_every_patch_renders_and_changes_the_mic(self):
        t = np.arange(RATE) / RATE
        dry = 0.15 * np.sin(2 * np.pi * 197 * t) + 0.06 * np.sin(2 * np.pi * 591 * t)
        dry += 0.04 * np.random.default_rng(34).normal(size=len(t)) * (t % 0.25 < 0.035)
        dry *= np.minimum(1, t / 0.02)
        notes = [(0, 1, k) for k in [55, 62, 67, 71]]
        spectra = {}
        for name in SOUNDS:
            with self.subTest(name=name):
                wet = render_voice(dry, notes, [(0, 1, name)]).mean(axis=1)
                self.assertTrue(np.isfinite(wet).all())
                self.assertGreater(np.std(wet), 0.001)
                self.assertLess(abs(np.corrcoef(wet, dry)[0, 1]), 0.98)
                _, density = welch(wet[int(0.2 * RATE) :], RATE, nperseg=2048)
                spectra[name] = np.sqrt(density / np.sum(density))
        for a, b in [
            ("microkorg", "vsm201"),
            ("juno-poly", "vp330-strings"),
            ("voice-of-energy", "fragments-of-time"),
            ("love-lockdown", "hide-and-seek"),
        ]:
            self.assertGreater(np.linalg.norm(spectra[a] - spectra[b]), 0.04, (a, b))

    def test_held_chant_controls_word_level_before_either_carrier(self):
        t = np.arange(2 * RATE) / RATE
        vowel = .38 * np.sin(2*np.pi*192*t) + .09 * np.sin(2*np.pi*576*t)
        mic = vowel * np.where(t < 1, .16, 1.)
        notes = [(0, 2, note) for note in (63, 68, 72)]
        for preset in ("doin-it-right", "vc10", "microkorg"):
            wet = render_voice(mic, notes, [(0, 2, preset)]).mean(axis=1)
            quiet = wet[RATE//2:9*RATE//10].std()
            loud = wet[3*RATE//2:19*RATE//10].std()
            self.assertGreater(quiet, .003)
            self.assertTrue(2 < 20*np.log10(loud/quiet) < 7, preset)

    def test_anderson_voiced_consonant_keeps_the_sung_dip_under_the_scored_chord(self):
        t = np.arange(RATE) / RATE
        source = np.where(t < .5, 192., 199.)
        phase = 2*np.pi*np.cumsum(source)/RATE
        mic = .14*np.sin(phase) + .03*np.sin(2*phase) + .005*np.sin(2*np.pi*2850*t)
        keys = [(0, 1, key) for key in [51, 56, 60]]
        part = [(0, 1, "o-superman")]
        saved = render_voice(mic, keys, part).mean(axis=1)
        live = render_voice(mic, keys, part, live_preset="o-superman").mean(axis=1)
        np.testing.assert_allclose(live, saved, atol=1e-5)
        for lo, expected in [(.13, 192.), (.64, 199.)]:
            sample = live[int(lo*RATE):int((lo+.26)*RATE)]
            hz, spectrum = welch(sample, RATE, nperseg=len(sample), nfft=65536)
            band = (hz>180) & (hz<218)
            self.assertAlmostEqual(hz[band][np.argmax(spectrum[band])], expected, delta=2.5)
            # The singer and the scored C4 remain audible on the same mic.
            self.assertGreater(spectrum[(hz>254)&(hz<268)].sum(), spectrum[band].sum()*.001)

    def test_ensemble_chords_leave_room_for_loud_vowels(self):
        t = np.arange(2 * RATE) / RATE
        mic = sum(g * np.sin(2*np.pi*178*h*t) for h, g in [(1,.24),(2,.20),(4,.17),(10,.12)])
        mic *= .8 + .2*np.sin(2*np.pi*3*t)
        notes = [(0, 2, key) for key in (63, 68, 72, 75)]
        for preset in ("vp330-strings", "juno-poly", "o-superman", "hide-and-seek"):
            wet = render_voice(mic, notes, [(0, 2, preset)])
            self.assertGreater(wet.std(), .02, preset)
            # The native mic fader is at -6 dB. Flat samples here indicate an
            # earlier full-scale clamp even when a delivery file is normalized.
            self.assertLess(np.max(abs(wet)), 10**(-6/20)-.001, preset)

    def test_fixed_voice_follows_the_carrier_as_the_speaker_changes_pitch(self):
        t = np.arange(3 * RATE) / RATE
        phase = 2*np.pi*np.cumsum(np.where(t < 1.5, 165, 212))/RATE
        mic = sum(.20/i * np.sin(i*phase) for i in range(1, 18))
        wet = render_voice(mic, [], [(0, 3, "voice-of-energy")]).mean(axis=1)
        for lo, hi in ((.65, 1.4), (2.1, 2.87)):
            window = (t >= lo) & (t < hi)
            def carrier_share(pcm):
                hz, energy = welch(pcm[window], RATE, nperseg=8192, nfft=32768)
                band = (hz >= 400) & (hz <= 2200)
                harmonic = hz / 57.33
                locked = abs(harmonic - np.rint(harmonic)) < .14
                return energy[locked & band].sum() / energy[band].sum()
            self.assertGreater(carrier_share(wet), .50)
            self.assertGreater(carrier_share(wet), carrier_share(mic) + .28)

    def test_harmonizer_keeps_the_sung_note_above_a_held_four_note_chord(self):
        t = np.arange(3 * RATE) / RATE
        phase = 2*np.pi*np.cumsum(np.where(t < 1.5, 440, 329.6276))/RATE
        mic = .16*np.sin(phase) + .055*np.sin(2*phase)
        notes = [(0, 3, note) for note in (59, 61, 64, 69)]
        wet = render_voice(mic, notes, [(0, 3, "hide-and-seek")]).mean(axis=1)
        for lo, hi, lead, supporting in ((.65, 1.4, 440, 329.6276), (2.1, 2.87, 329.6276, 440)):
            window = (t >= lo) & (t < hi)
            samples = wet[window] * np.hanning(window.sum())
            def amplitude(hz):
                return abs(np.mean(samples * np.exp(-2j*np.pi*hz*t[window])))
            balance = 20*np.log10(amplitude(lead) / amplitude(supporting))
            self.assertTrue(7 < balance < 22, balance)

    def test_fixed_vocoder_carries_speech_without_keyboard_notes(self):
        t = np.arange(2 * RATE) / RATE
        wave = .15*np.sin(2*np.pi*189*t) + .08*np.sin(2*np.pi*378*t)
        phrase = wave*((t > .20) & (t < .63) | (t > .9) & (t < 1.43))
        wet = render_voice(phrase, [], [(0, 2, "voice-of-energy")]).mean(axis=1)
        self.assertGreater(wet[RATE:RATE+RATE//4].std(), .01)
        self.assertLess(np.max(abs(wet[:RATE//6])), 1e-6)
        self.assertLess(np.max(abs(wet[-RATE//4:])), .0002)

    def test_talk_box_bends_to_the_top_note_and_adds_vibrato_only_on_the_hold(self):
        t = np.arange(2 * RATE) / RATE
        # A voiced mic with energy near the first two formants. Its fundamental
        # is independent of the simultaneous A4 and D3 on the keyboard.
        dry = sum(a * np.sin(2 * np.pi * 171 * n * t) for n, a in [(1, .10), (3, .08), (8, .04)])
        notes = [(0, 1.7, 50), (0, .25, 65), (.25, 1.7, 69, 65, .12, 1)]
        wet = render_voice(dry, notes, [(0, 2, "fragments-of-time")]).mean(axis=1)
        baseband = wet * np.exp(-2j * np.pi * 440 * t)
        low = sosfiltfilt(butter(4, 35, fs=RATE, output="sos"), baseband)
        hz = 440 + np.gradient(np.unwrap(np.angle(low))) * RATE / (2 * np.pi)
        cents = 1200 * np.log2(np.maximum(hz, 1) / 440)
        early = cents[(t > .40) & (t < .51)]
        self.assertLess(np.percentile(abs(early), 95), 5)
        sustain = (t > 1.02) & (t < 1.65)
        held = cents[sustain]
        self.assertGreater(np.mean(abs(low[sustain])), .001)
        self.assertGreater(np.percentile(held, 95), 30)
        self.assertLess(np.percentile(held, 5), -30)
        peaks, _ = find_peaks(held, prominence=25, distance=.14 * RATE)
        self.assertGreaterEqual(len(peaks), 2)
        self.assertAlmostEqual(RATE / np.diff(peaks).mean(), 4.9, delta=.3)
        self.assertLess(np.max(abs(wet[t > 1.75])), 1e-5)

    def test_chant_preserves_articulation_over_the_held_chord(self):
        t = np.arange(3 * RATE) / RATE
        phase = 2 * np.pi * 151 * t
        voiced = 0.10 * np.sin(phase) + 0.075 * np.sin(2 * phase) + 0.045 * np.sin(3 * phase)
        # Repeat a narrow burst of frication over a voiced vowel. Coherence
        # detects the singer's consonants even when synthesized hiss is equally loud.
        noise = np.random.default_rng(317).standard_normal(len(t))
        consonants = sosfilt(butter(3, [950, 2800], btype="bandpass", fs=RATE, output="sos"), noise)
        consonants *= 0.22 * np.maximum(0, np.sin(2 * np.pi * 3 * t)) ** 2
        notes = [(0.25, 1.4, key) for key in (55, 62)]
        wet = render_voice(voiced + consonants, notes, [(0, 3, "doin-it-right")]).mean(axis=1)
        self.assertLess(np.max(abs(wet[t < 0.24])), 1e-5)
        held = (t > 1.5) & (t < 2.95)
        hz, c = coherence(consonants[held], wet[held], RATE, nperseg=512)
        self.assertGreater(c[(hz > 1100) & (hz < 2600)].mean(), 0.25)

        # Both scored fundamentals remain stronger than the singer's own pitch.
        windowed = wet[held] * np.hanning(held.sum())

        def partial(hz):
            return abs(np.mean(windowed * np.exp(2j * np.pi * hz * t[held])))

        for key in (55, 62):
            self.assertGreater(partial(440 * 2 ** ((key - 69) / 12)), 2 * partial(151))

    def test_pitch_correction_and_four_note_harmony_on_the_same_sung_pitch(self):
        t = np.arange(2 * RATE) / RATE
        dry = sum(a * np.sin(2 * np.pi * 201 * h * t) for h, a in [(1, 0.2), (2, 0.09), (3, 0.05)])
        keys = [52, 55, 59, 62]
        notes = [(0, 2, k) for k in keys]

        def level(preset):
            wet = render_voice(dry, notes, [(0, 2, preset)]).mean(axis=1)[RATE:]
            return lambda hz: abs(np.dot(wet, np.hanning(RATE) * np.exp(2j * np.pi * hz * t[:RATE])))

        solo = level("love-lockdown")
        self.assertGreater(solo(196), 8 * solo(201))
        chord = level("hide-and-seek")
        for key in keys:
            hz = 440 * 2 ** ((key - 69) / 12)
            self.assertGreater(chord(hz), 10 * chord(hz + 6), key)

    def test_one_mic_syllable_repeats_in_silence_at_song_tempo(self):
        t = np.arange(RATE * 2) / RATE
        dry = np.sin(2 * np.pi * 165 * t) * 0.16 * (t > 0.04) * (t < 0.17)
        wet = render_voice(dry, [(0, 2, 60)], [(0, 2, "o-superman-ha")], bpm=150).mean(axis=1)
        for beat in (0, 0.4, 0.8, 1.2):
            a = wet[round((beat + 0.06) * RATE) : round((beat + 0.16) * RATE)]
            self.assertGreater(np.std(a), 0.02)
            self.assertLess(
                np.max(abs(wet[round((beat + 0.23) * RATE) : round((beat + 0.35) * RATE)])), 0.001
            )

    def test_ha_captures_the_voiced_vowel_after_a_click_and_keeps_its_timbre(self):
        from song_voice_review import describe_pulse

        t = np.arange(3 * RATE) / RATE
        outputs = []
        for hz, partial, bpm in [(145, 2, 128), (310, 3, 150)]:
            # A sharp handling noise, then one quiet h and a louder voiced vowel.
            mic = np.zeros_like(t)
            mic[100:105] = .35
            h = (t > .33) & (t < .37)
            mic[h] = .008 * np.random.default_rng(19).standard_normal(h.sum())
            voiced = (t >= .37) & (t <= .52)
            phase = 2 * np.pi * hz * t[voiced]
            mic[voiced] = .09 * np.sin(phase) + .08 * np.sin(partial * phase)
            wet = render_voice(mic, [], [(0, 3, "o-superman-ha")], bpm=bpm).mean(axis=1)
            self.assertLess(np.max(abs(wet[t < .3])), .0001)
            self.assertGreater(np.std(wet[t > 1]), .015)
            pulse = describe_pulse(wet, bpm)
            self.assertAlmostEqual(pulse["periodMs"], 60000 / bpm, delta=2)
            self.assertTrue(105 < pulse["widthMs"] < 134, pulse)
            self.assertAlmostEqual(pulse["pitchHz"], 260, delta=6)
            freq, energy = welch(wet[t > 1], RATE, nperseg=4096)
            outputs.append([energy[(abs(freq - h * 260) < 35)].sum() for h in [2, 3]])
        # Each capture still carries its own vowel harmonics.
        self.assertGreater(outputs[0][0], 2 * outputs[0][1])
        self.assertGreater(outputs[1][1], 2 * outputs[1][0])

    def test_captured_ha_has_a_bright_attack_and_rounded_release(self):
        from scipy import signal

        t = np.arange(2 * RATE) / RATE
        phase = 2 * np.pi * 167 * t
        mic = sum(a * np.sin(k * phase) for k, a in enumerate([0, .10, .06, .05, .025]))
        mic *= (t > .10) & (t < .31)
        wet = render_voice(mic, [], [(0, 2, "o-superman-ha")], bpm=150).mean(axis=1)
        bands = []
        for harmonic in (1, 2, 3):
            center = harmonic * 258
            sos = signal.butter(4, [center-70, center+70], fs=RATE, btype="bandpass", output="sos")
            bands.append(signal.hilbert(signal.sosfiltfilt(sos, wet)))
        fundamental = bands[0]
        after = round(.45 * RATE)
        onset = after + np.flatnonzero(abs(fundamental[after:]) > .45 * max(abs(fundamental)))[0]
        def window(ms):
            i = onset + round(ms * RATE / 1000)
            return slice(i, i + RATE // 100)
        attack, tail = window(30), window(110)
        for k, angle in ((2, 1.55), (3, -2.68)):
            upper = bands[k-1]
            early = np.median(abs(upper[attack] / fundamental[attack]))
            late = np.median(abs(upper[tail] / fundamental[tail]))
            self.assertGreater(early, 2.5 * late)
            phase = np.angle(np.mean(upper[attack] * np.exp(-1j * k * np.angle(fundamental[attack]))))
            self.assertAlmostEqual(phase, angle, delta=.35)

    def test_tempo_events_move_captured_pulses_during_a_silent_mic(self):
        from scipy.signal import find_peaks
        from scipy.ndimage import uniform_filter1d

        t = np.arange(3*RATE)/RATE
        mic = .19*np.sin(2*np.pi*173*t)*((t > .025) & (t < .19))
        wet = render_voice(mic, [], [(0, 4, "o-superman-ha")], bpm=150,
                           tempo_changes=[(1.0073, 200)]).mean(axis=1)
        energy = uniform_filter1d(wet.astype(float)**2, RATE//35)
        peaks, _ = find_peaks(energy, height=.3*energy.max(), distance=.22*RATE)
        gaps = np.diff(peaks)/RATE
        np.testing.assert_allclose(gaps[:2], .4, atol=.002)
        np.testing.assert_allclose(gaps[3:], .3, atol=.002)
        self.assertGreaterEqual(len(gaps), 7)

    def test_scored_fractional_talk_box_bend_survives_native_install(self):
        t = np.arange(RATE)/RATE
        dry = sum(.12/k * np.sin(2*np.pi*150*k*t) for k in range(1, 9))
        slices = np.arange(0, 1.01, .125)
        notes = [(a, b, 69.55, 69.55, b-a, 1) for a, b in zip(slices, slices[1:])]
        wet = render_voice(dry, notes, [(0, 1, "fragments-of-time")]).mean(axis=1)
        freqs, power = welch(wet[RATE//4:], RATE, nperseg=16384, nfft=65536)
        band = (freqs > 425) & (freqs < 475)
        hz = freqs[band][np.argmax(power[band])]
        self.assertAlmostEqual(hz, 440*2**(.55/12), delta=1.5)

    def test_time_map_moves_two_speech_attacks_without_moving_vowel_pitch(self):
        from song_voice_alignment import align_speech, speech_eq
        from scipy.signal import butter, sosfilt

        t = np.arange(RATE)/RATE
        bursts = .2*np.exp(-((t-.22)/.044)**2) + .17*np.exp(-((t-.66)/.05)**2)
        dry = bursts*(np.sin(2*np.pi*180*t)+.45*np.sin(2*np.pi*1980*t))
        aligned = align_speech(dry, RATE, [(0,0),(.22,.39),(.66,.88),(1,1.23)])
        self.assertEqual(len(aligned), round(1.23*RATE))
        for sec in [.39,.88]:
            win = aligned[round((sec-.08)*RATE):round((sec+.08)*RATE)]
            self.assertAlmostEqual(np.argmax(abs(win))/RATE, .08, delta=.026)
            freq, energy = welch(win, RATE, nperseg=4096, nfft=32768)
            self.assertAlmostEqual(freq[energy.argmax()], 180, delta=3)
        np.testing.assert_allclose(aligned, speech_eq(aligned, RATE, [[0,0,0,0,0]]), atol=1e-6)
        bright = speech_eq(aligned, RATE, [[0,-5,0,6,6]])
        filt = butter(3, 1200, fs=RATE, output="sos", btype="highpass")
        self.assertGreater(np.std(sosfilt(filt, bright)), 1.5*np.std(sosfilt(filt, aligned)))
        with self.assertRaises(ValueError):
            align_speech(dry, RATE, [(0,0),(.8,.6),(.7,1.)])

    def test_scored_carrier_follows_live_speech_bands_and_mutes_on_silence(self):
        t = np.arange(RATE)/RATE
        notes = [[0, 1, 57]]
        parts = [(0, 1, "doin-it-right")]
        # Same oscillator at 660 Hz. Only the energy in the chosen mic band
        # can excite it. Subtract the parallel speech path with a zero probe.
        score = [[0, 3, 5, 3, 0]]
        zero = [[0, 3, 5, 0, 0]]
        def added(mic):
            wet = render_voice(mic, notes, parts, carrier=score).mean(axis=1)
            baseline = render_voice(mic, notes, parts, carrier=zero).mean(axis=1)
            return wet-baseline
        silent = added(np.zeros_like(t))
        self.assertLess(np.max(abs(silent)), 1e-6)
        voiced = added(.14*np.sin(2*np.pi*200*t)*(t<.55))
        high = added(.14*np.sin(2*np.pi*2300*t)*(t<.55))
        self.assertGreater(np.std(voiced[:RATE//2]), 5*np.std(high[:RATE//2]))
        f,e = welch(voiced[:RATE//2], RATE, nperseg=8192, nfft=65536)
        self.assertAlmostEqual(f[e.argmax()], 660, delta=2)
        self.assertLess(np.max(abs(voiced[round(.85*RATE):])), 1e-4)
        with self.assertRaises(ValueError):
            render_voice(t, notes, parts, carrier=[[4, 1, 0, 1, 0]])

    def test_changing_reserved_audio_cannot_train_the_validation_carrier(self):
        from song_voice_fit_carrier import fit_carriers

        t = np.arange(round(1.6*RATE))/RATE
        mic = (.15*np.sin(2*np.pi*173*t)+.11*np.sin(2*np.pi*550*t))*(.7+.25*np.sin(2*np.pi*3*t))
        notes = [[0, 1.6, 57]]
        reference = .16*np.sin(2*np.pi*440*t)*(.7+.25*np.sin(2*np.pi*3*t))
        changed = reference.copy()
        word = (t>.68) & (t<1.06)
        changed[word] = .25*np.cos(2*np.pi*660*t[word])
        full, validation = fit_carriers(mic, reference, "doin-it-right", notes, 89, (.60, 1.15))
        other, still_reserved = fit_carriers(mic, changed, "doin-it-right", notes, 89, (.60, 1.15))
        np.testing.assert_allclose(validation, still_reserved, atol=1e-7)
        def output(carrier):
            return render_voice(mic, notes, [(0,1.6,"doin-it-right")], bpm=89, carrier=carrier)
        self.assertGreater(np.std(output(full)-output(other)), .01)

    def test_waveform_score_freezes_latency_gain_and_polarity(self):
        from song_voice_regenerate import compare_waveforms

        rng = np.random.default_rng(772)
        ref = rng.normal(0, .10, 2*RATE)
        delayed = np.concatenate((np.zeros(631), ref[:-631]))*.34
        clean, _ = compare_waveforms(ref, delayed, .7)
        self.assertEqual(clean["delaySamples"], 631)
        self.assertAlmostEqual(clean["correlation"], 1)
        self.assertLess(clean["relativeStftError"], 1e-8)
        delayed[RATE:] *= -1
        spoiled, _ = compare_waveforms(ref, delayed, .7)
        self.assertEqual(clean["delaySamples"], spoiled["delaySamples"])
        self.assertLess(spoiled["correlation"], -.65)
        self.assertLess(spoiled["residualSnrDb"], 0)

    def test_bar_boundary_and_seek_select_fixed_pitch(self):
        t = np.arange(2 * RATE) / RATE
        dry = 0.14 * np.sin(2 * np.pi * 193 * t) + 0.045 * np.sin(2 * np.pi * 579 * t)
        parts = [(0, 0.7333, "desk-clear"), (0.7333, 2, "voice-of-energy")]
        notes = [(0, 2, 67)]
        wet = render_voice(dry, notes, parts).mean(axis=1)
        seek = render_voice(dry[: RATE // 2], notes, parts, seek=1).mean(axis=1)

        def partial(x, hz):
            return abs(np.mean(x * np.exp(2j * np.pi * hz * np.arange(len(x)) / RATE)))

        for clip in (wet[RATE : RATE + RATE // 3], seek[6000:20000]):
            self.assertGreater(partial(clip, 171.8) + partial(clip, 229.1),
                               5 * (partial(clip, 141.2) + partial(clip, 282.4)))
        self.assertGreater(partial(wet[8000:24000], 392), 5 * partial(wet[8000:24000], 98))
