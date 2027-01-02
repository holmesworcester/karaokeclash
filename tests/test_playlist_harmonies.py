"""Recording-clock harmony recovery, archive retries and publication to Song Builder."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import numpy as np
from scipy.io import wavfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
import fake_tracker
import playlist_harmonies as harmony
from harmony_word_alignment import word_pairs
from import_queue import read, save
from published_clock import UNANSWERED
from song_builder_audio import vocal_score


class PlaylistHarmonies(unittest.TestCase):
    def test_real_audio_pitch_changes_only_within_shared_words(self):
        rate = 24000
        t = np.arange(rate * 3) / rate

        def write(path, notes):
            hz = 440 * 2 ** ((np.asarray(notes) - 69) / 12)
            phase = 2 * np.pi * np.cumsum(hz) / rate
            wavfile.write(
                path,
                rate,
                (
                    0.23 * np.sin(phase)
                    + 0.07 * np.sin(2 * phase)
                    + 0.03 * np.sin(3 * phase)
                ).astype("f4"),
            )

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            lead, back = folder / "lead.wav", folder / "backing.wav"
            write(lead, np.full(len(t), 60))
            write(back, np.where(t < 1.5, 64, 67))
            guide = [[0, 3000, 60, 90], [0, 1500, 64, 82], [1500, 3000, 67, 83]]
            line = harmony.pitch_chart(lead, back, 3, [[420, 2400]], guide)
            for lo, hi, pitch in ((600, 1400, 4), (1600, 2300, 7)):
                sounding = sum(
                    max(0, min(b, hi) - max(a, lo))
                    for a, b, keys in line
                    if pitch in keys
                )
                self.assertGreater(sounding, (hi - lo) * 0.90)
            self.assertTrue(all(420 <= a < b <= 2400 for a, b, _ in line))
            from test_backing_harmonies import RATE, mic_render, pitch, vowel

            mic = vowel(np.full(RATE * 3, 60.08))
            harmony_only = mic_render(mic, line) - mic_render(
                mic, line, harmonize=False
            )
            for a, b, key in ((0.65, 1.3, 64), (1.7, 2.26, 67)):
                self.assertAlmostEqual(
                    pitch(harmony_only[int(a * RATE) : int(b * RATE)]), key, delta=0.35
                )
            self.assertLess(np.max(np.abs(harmony_only[round(2.65 * RATE) :])), 0.001)

            self.assertEqual(
                harmony.pitch_chart(
                    lead,
                    lead,
                    3,
                    [[420, 2400]],
                    [[0, 3000, 60, 90], [0, 3000, 72, 86], [0, 3000, 79, 82]],
                ),
                [],
            )

    def test_two_fundamentals_are_not_their_virtual_bass_note(self):
        from harmony_pitch_evidence import pitched_backing

        rate = 24000
        t = np.arange(rate * 2) / rate

        def note(k):
            return 0.2 * np.sin(2 * np.pi * 440 * 2 ** ((k - 69) / 12) * t)

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            lead, back = folder / "lead.wav", folder / "back.wav"
            wavfile.write(lead, rate, note(64).astype("f4"))
            wavfile.write(back, rate, (note(60) + note(67)).astype("f4"))
            guide = [[0, 2000, k, 80] for k in (48, 60, 64, 67)]
            detected = pitched_backing(lead, back, 0, 2000, guide)
            self.assertEqual({k for a, b, k, v in detected if b - a > 1500}, {60, 67})

    def test_one_singers_bright_formants_and_an_independently_sung_octave(self):
        from harmony_pitch_evidence import pitched_backing

        rate = 24000
        t = np.arange(3 * rate) / rate

        def phase(note, vibrato, hz, offset):
            contour = note + vibrato * np.sin(2 * np.pi * hz * t + offset)
            return 2 * np.pi * np.cumsum(440 * 2 ** ((contour - 69) / 12)) / rate

        base = phase(57, 0.23, 4.8, 0)
        upper = phase(69, 0.30, 6.4, 1.5)
        guide = [[0, 3000, k, 88] for k in (57, 69, 76, 81, 85, 88)]
        with tempfile.TemporaryDirectory() as tmp:
            lead, back = Path(tmp) / "lead.wav", Path(tmp) / "backing.wav"

            def write(path, gains):
                wavfile.write(
                    path,
                    rate,
                    sum(g * np.sin((i + 1) * base) for i, g in enumerate(gains)).astype(
                        "f4"
                    ),
                )

            write(lead, [0.22, 0.025, 0.01, 0.005, 0.04, 0.012])
            # Same singer on both outputs of a frequency-selective separator.
            # The second through sixth harmonics can be louder than the fundamental.
            write(back, [0.025, 0.20, 0.15, 0.08, 0.02, 0.06])
            self.assertEqual(
                harmony.pitch_chart(lead, back, 3, [[100, 2900]], guide), []
            )
            wavfile.write(
                back,
                rate,
                (
                    0.18 * np.sin(base)
                    + 0.17 * np.sin(upper)
                    + 0.035 * np.sin(2 * upper)
                ).astype("f4"),
            )
            measured = pitched_backing(lead, back, 0, 3000, guide)
            self.assertGreater(max(b - a for a, b, k, v in measured if k == 69), 2800)

    def test_low_quality_lyric_clock_requires_three_independently_matching_words(self):
        def lane(words, shift=0):
            return [
                [[w], [[i * 350 + shift, (i + 1) * 350 + shift]]]
                for i, w in enumerate(words)
            ]

        broken = lane(["unrelated"])
        lead = lane(["all", "night", "long"])
        back = lane(["all", "night", "long"], 40)
        self.assertTrue(
            harmony.matching_phrases(broken, lead, back, estimated_clock=True)
        )
        self.assertFalse(harmony.matching_phrases(broken, lead, back))
        self.assertFalse(
            harmony.matching_phrases(broken, lead, back[:2], estimated_clock=True)
        )
        self.assertFalse(
            harmony.matching_phrases(
                broken, lead, lane(["let", "me", "go"], 40), estimated_clock=True
            )
        )

    def test_independent_lyric_evidence_rejects_response_and_ignores_instrumental_noise(
        self,
    ):
        labels = {
            k: i
            for i, k in enumerate(
                ["<pad>", "|", "S", "I", "N", "G", "L", "O", "W", "Y", "E", "A", "H"]
            )
        }
        rows = [[["sing", "low"], [[800, 1150], [1150, 1500]]]]

        def observation(text, offset):
            em = np.full((180, len(labels)), -11.0, dtype="f4")
            em[:, 0] = 0
            for i, ch in enumerate(text):
                at = 40 + i * 4 + offset
                em[at, 0], em[at, labels[ch]] = -11.0, 0.0
            return em

        lead = observation("SING|LOW", 0)
        spans = word_pairs(
            rows, lead, observation("SING|LOW", 1), labels, [[700, 1550]]
        )
        self.assertEqual(len(spans), 1)
        self.assertGreater(spans[0][1] - spans[0][0], 500)
        for other in (observation("YEAH|YEAH", 0), observation("SING|LOW", 27)):
            self.assertEqual(word_pairs(rows, lead, other, labels, [[700, 1550]]), [])
        self.assertEqual(
            harmony.candidate_spans([[0, 400, 62, 87], [12, 490, 63, 90]]), []
        )

    def test_partial_utf8_in_whisper_tokens_preserves_the_timed_words(self):
        from transcript_audit import transcribe

        def decode(command, **kwargs):
            if "-of" in command:
                path = Path(command[command.index("-of") + 1]).with_suffix(".json")
                path.write_bytes(
                    b'{"result":{"language":"es"},"transcription":['
                    b'{"text":"dime","offsets":{"from":100,"to":290},"tokens":[{"text":"\xc3"}]},'
                    b'{"text":"ahora","offsets":{"from":300,"to":780}}]}'
                )

        with patch("transcript_audit.subprocess.run", side_effect=decode):
            result = transcribe(Path("guide.flac"), "whisper", "model", "es")
        self.assertEqual(result["words"], [[100, 290, "dime"], [300, 780, "ahora"]])

    def test_catalog_preparation_publishes_a_chart_and_rejects_a_different_cut(self):
        from prepare_backing_harmonies import (
            prepare_catalog_guide,
            recorded_guide_chart,
        )

        rate = 24000
        t = np.arange(3 * rate) / rate

        def vowel(midi):
            phase = 2 * np.pi * 440 * 2 ** ((midi - 69) / 12) * t
            return (0.24 * np.sin(phase) + 0.06 * np.sin(2 * phase)).astype("f4")

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            guide, bed = folder / "guide.wav", folder / "backing.wav"
            first, second = vowel(60), vowel(64)
            wavfile.write(guide, rate, first + second)
            wavfile.write(bed, rate, vowel(48))
            rows = [[["stay", "here"], [[400, 900], [900, 1600]]]]
            song = dict(id="Studio", guide=guide, rows={"lead": rows})

            def split(_guide, dest):
                wavfile.write(dest / "lead.wav", rate, first)
                wavfile.write(dest / "backing-vocals.wav", rate, second)

            with (
                patch(
                    "dettato_voices.hear_voices",
                    return_value=[[0, 3000, 60, 90], [0, 3000, 64, 86]],
                ),
                patch.object(harmony, "separate_guide", side_effect=split),
                patch.object(
                    harmony.harmony_word_alignment, "tools", return_value=True
                ),
                patch.object(
                    harmony.harmony_word_alignment,
                    "corroborate",
                    return_value=[[400, 1600]],
                ),
            ):
                result = prepare_catalog_guide(song, bed, folder, "en")
            line = recorded_guide_chart(folder, "Studio", guide, bed, rows)
            self.assertEqual(line, result["backingHarmonyMs"])
            self.assertGreater(sum(b - a for a, b, notes in line if 4 in notes), 1000)
            wavfile.write(bed, rate, vowel(48)[:rate])
            with self.assertRaisesRegex(ValueError, "different playback clocks"):
                prepare_catalog_guide(song, bed, folder, "en")
            self.assertEqual(
                recorded_guide_chart(folder, "Studio", guide, bed, rows), []
            )

    def test_base_desk_and_builder_use_only_the_matching_recorded_guide(self):
        from prepare_backing_harmonies import lyric_stamp, recorded_guide_chart
        from song_key import audio_stamp
        from song_builder_audio import _find_stems

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "private/linux-four/playback/Artist take"
            folder.mkdir(parents=True)
            bed, guide = folder / "backing.wav", folder / "guide.wav"
            for path in (bed, guide):
                wavfile.write(path, 16000, np.zeros(32000, dtype="i2"))
            rows = [[["one", "two"], [[100, 400], [400, 770]]]]
            line = [[100, 770, [4]]]
            save(
                folder / "recorded-vocal-harmony.json",
                dict(
                    id="Artist take",
                    lyricStamp=lyric_stamp(rows),
                    bedStamp=audio_stamp(bed),
                    guideStamp=audio_stamp(guide),
                    backingHarmonyMs=line,
                ),
            )
            self.assertEqual(
                recorded_guide_chart(folder, "Artist take", guide, bed, rows), line
            )
            _, score = _find_stems(root, "Artist take", dict(start=0.25, seconds=0.4))
            self.assertEqual(score["backingHarmonyMs"], [[0, 400, [4]]])
            self.assertEqual(
                recorded_guide_chart(folder, "Artist take", guide, bed, []), []
            )
            wavfile.write(guide, 16000, np.zeros(48000, dtype="i2"))
            self.assertEqual(
                _find_stems(root, "Artist take", dict(start=0, seconds=2))[1][
                    "backingHarmonyMs"
                ],
                [],
            )

    def test_duet_words_are_reserved_for_the_assigned_singer(self):
        lead = [[["sing", "now"], [[50, 270], [270, 520]]]]
        answer = [[["I", "will"], [[250, 400], [400, 480]]]]
        data = dict(
            rows={"lead": lead, "part:guest": answer},
            extraction=dict(
                lyricPart="vocals",
                parts={
                    "guest": dict(role="lead-vocal", rows=answer),
                    "recorded-lead-harmony": dict(
                        role="lead-harmony", phraseSpansMs=[[50, 520]]
                    ),
                },
            ),
        )
        self.assertEqual(harmony.lead_rows(data), lead)
        reserved = harmony.independent_passages(data)
        self.assertEqual(reserved, [[250, 480]])
        self.assertEqual(
            harmony.split_notes([[50, 520]], reserved)[1], [[50, 250], [480, 520]]
        )

    def test_playlist_worker_completes_archived_recording_with_key_and_harmony_status(
        self,
    ):
        from contextlib import ExitStack
        import playlist_extraction as worker
        from performance_midi import write_parts
        from transcript_audit import digest
        from song_key import METHOD

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "playlist-extraction"
            master = root / "song.wav"
            wavfile.write(master, 16000, np.zeros(32000, dtype="i2"))
            item = {"file": "song.wav", "source_id": "take", "status": "ready"}
            row = "Band - Song"
            with ExitStack() as stack:
                for name, value in (("ROOT", queue), ("DOWNLOADS", root)):
                    stack.enter_context(patch.object(worker, name, value))
                job = worker.output(row, item)
                job.mkdir(parents=True)
                # A retry has all seven archived stems, word observations, and raw MIDI.
                for stem in worker.STEMS:
                    (job / (stem + ".wv")).touch()
                save(job / "source.json", {"sha256": digest(master), "seconds": 2})
                save(job / "stems-verified.json", {"guide": "abc"})
                save(job / "rows.json", [])
                save(
                    job / "lyric-timing.json",
                    {"method": "Instrumental edition", "language": "en"},
                )
                save(
                    job / "detected-bars.json",
                    dict(beats=[0, 0.5, 1, 1.5], downbeats=[0], beatSource="fixture"),
                )
                write_parts(
                    job / "dettato-raw.mid",
                    "Song",
                    [("piano", 0, 64, [[0, 500, 60, 84]])],
                    2,
                    120,
                )
                save(
                    job / "vocals-notes.json", [[100, 900, 60, 80], [100, 900, 64, 78]]
                )
                keys = root / "playlist-keys"
                keys.mkdir()
                save(
                    keys / (job.name + ".json"),
                    dict(
                        method=METHOD,
                        key="Db minor",
                        confidence=0.9,
                        sections=[
                            dict(startMs=0, endMs=2000, key="Db minor", confidence=0.9)
                        ],
                        audioSha256=digest(master),
                    ),
                )

                def published(folder):
                    save(folder / "published-form.json", {"checked": True})
                    metadata = read(folder / "analysis.json")
                    metadata["publishedLyrics"] = {
                        "publishedAlignment": {"source": "timed sheet"}
                    }
                    save(folder / "analysis.json", metadata)

                stack.enter_context(
                    patch.object(worker, "playlist_check", side_effect=published)
                )
                stack.enter_context(
                    patch.object(
                        worker,
                        "model_command",
                        side_effect=AssertionError("Already extracted"),
                    )
                )
                stack.enter_context(
                    patch.object(
                        worker,
                        "KeyDetector",
                        side_effect=AssertionError("Existing key"),
                    )
                )
                tracker = fake_tracker.install(root)
                stack.enter_context(patch.dict(os.environ, tracker))

                def turn(minutes):
                    """One pass of the importer's loop, so long after the start."""
                    now = start + 60 * minutes
                    with patch("time.time", lambda: now):
                        for song, entry in worker.available({row: item}, set()):
                            try:
                                worker.attempt(song, entry)
                            except worker.LyricsPending as error:
                                worker.failed_attempt(song, entry, error)

                # The lyric website is down for an hour. The desk copies a song once, when it is
                # finished, so this one must wait, and not be given up after three tries.
                start = time.time()
                review = dict(status=UNANSWERED, reason="the website is down")

                def unreachable(folder):
                    published(folder)
                    save(folder / "published-clock-review.json", review)

                with patch.object(worker, "playlist_check", side_effect=unreachable) as tries:
                    for minutes in range(0, 60, 3):
                        turn(minutes)
                        self.assertFalse((job / "complete.json").exists())
                    self.assertEqual(tries.call_count, 10)
                self.assertEqual(len(read(job / "error.json")), 1)
                save(job / "published-clock-review.json", dict(status="aligned"))
                turn(66)
                a = read(job / "analysis.json")
                self.assertNotIn("leadPitch", a)
                self.assertEqual(Path(tracker["TRACKED"]).read_text(), "")
                self.assertEqual(a["harmonyExtraction"]["status"], "instrumental")
                self.assertEqual((a["key"], a["keySource"]), ("Db minor", "detected"))
                self.assertEqual(
                    a["extraction"]["parts"]["vocals"]["audio"], "guide.wv"
                )
                self.assertEqual(
                    read(job / "complete.json")["publishedAlignment"],
                    {"source": "timed sheet"},
                )
                self.assertTrue(worker.verified(row, item))
                # Its words are checked again during another outage: it is open again.
                finished = read(job / "complete.json")
                save(job / "complete.json", dict(finished, lyrics="Whisper word-timing estimates", wordCount=1))
                self.assertTrue(worker.verified(row, item))
                save(job / "published-clock-review.json", review)
                self.assertFalse(worker.verified(row, item))
                save(job / "published-clock-review.json", dict(status="aligned"))
                save(job / "complete.json", finished)
                self.assertTrue((job / "vocals.mid").is_file())
                self.assertTrue((job / "all-parts.mid").is_file())
                # The same recording with a singer on it.
                (job / "complete.json").unlink()
                tone = (8000 * np.sin(np.arange(32000) / 12)).astype("i2")
                wavfile.write(root / "sung.wav", 16000, tone)
                subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", root / "sung.wav", job / "guide.wv"],
                               check=True)
                save(job / "rows.json", [[["sing"], [[100, 900]]]])
                save(job / "lyric-timing.json", {"method": "Edition sheet", "language": "en"})
                stack.enter_context(patch.object(worker, "recover_harmonies"))
                worker.attempt(row, item)
                a = read(job / "analysis.json")
                self.assertEqual(a["leadPitch"]["cents"], [6200] * 200)
                self.assertEqual(a["publishedLyrics"], {"publishedAlignment": {"source": "timed sheet"}})
                self.assertTrue((job / "complete.json").is_file())

    def test_archive_resume_preserves_key_and_lyrics_and_invalidates_changed_inputs(
        self,
    ):
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp)
            data = dict(
                rows=[[["sing", "low"], [[0, 400], [400, 800]]]],
                extraction={"lyricPart": "vocals"},
                key="D minor",
                keySource="provided",
                lyricTiming={"method": "test"},
            )
            save(job / "analysis.json", data)
            save(job / "source.json", dict(sha256="master", seconds=2))
            save(job / "stems-verified.json", dict(guide="decoded"))
            save(job / "vocals-notes.json", [[0, 800, 60, 88], [0, 800, 64, 78]])
            chart = [[50, 710, [4]]]
            evidence = dict(input=harmony.input_stamp(job, data), status="detected")

            def measured(*args):
                latest = read(job / "analysis.json")
                latest["key"] = "C major"
                latest["publishedLyrics"] = {"checked": True}
                save(job / "analysis.json", latest)
                return evidence, chart

            with patch.object(harmony, "analyze", side_effect=measured) as analyze:
                self.assertEqual(harmony.recover(job), "detected")
                self.assertEqual(harmony.recover(job), "detected")
                analyze.assert_called_once()
            updated = read(job / "analysis.json")
            self.assertEqual(updated["key"], "C major")
            self.assertTrue(updated["publishedLyrics"]["checked"])
            self.assertEqual(updated["backingHarmonyByLead"]["vocals"], chart)
            self.assertEqual(
                vocal_score(updated, 0.2, 0.4)["backingHarmonyMs"], [[0, 400, [4]]]
            )
            updated["rows"] = []
            with self.assertRaisesRegex(ValueError, "changed"):
                harmony.publish(job, updated, evidence, [])
            self.assertEqual(read(job / "analysis.json")["backingHarmonyMs"], chart)
            updated["lyricTiming"]["method"] = "Instrumental edition"
            save(job / "analysis.json", updated)
            self.assertEqual(harmony.recover(job), "instrumental")
            self.assertEqual(read(job / "analysis.json")["backingHarmonyMs"], [])


if __name__ == "__main__":
    unittest.main()
