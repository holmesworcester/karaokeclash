import unittest

import numpy as np
from scipy.signal import welch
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

    def test_review_plays_dry_take_and_render_together_with_recording_credit(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from scipy.io.wavfile import write
        from song_voice_review import review

        t = np.arange(int(2.5 * RATE)) / RATE
        voice = np.sin(2 * np.pi * 200 * t + 2 * np.sin(2 * np.pi * 4 * t))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root / "take.wav", RATE, (voice * 5000).astype(np.int16))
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
            clips = [f"{key}-{label}.mp3" for label in ("mic", "desk", "reference")]
            positions = [section.index(f'src="{name}"') for name in clips]
            self.assertEqual(positions, sorted(positions))
            self.assertLess(positions[-1], section.index("<details>"))
            self.assertIn("Singer &lt;one&gt;", section)
            self.assertIn("Recorded by A &amp; B", section)
            self.assertIn(row["micSourceUrl"], section)
            measurements = json.loads((root / "measurements.json").read_text())[key]
            self.assertEqual(measurements["micSource"], row["micSource"])
            self.assertNotEqual((root / clips[0]).read_bytes(), (root / clips[1]).read_bytes())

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
            self.assertGreater(partial(clip, 141.2) + partial(clip, 282.4), 5 * partial(clip, 330))
        self.assertGreater(partial(wet[8000:24000], 392), 5 * partial(wet[8000:24000], 98))
