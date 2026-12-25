"""Render real singer windows, builder words and vocoder returns on the installed recordings."""

import json
import os
from pathlib import Path
import sys
import unittest
import wave

import numpy as np

from backing_loops import calibrated_catalog
from desk_audio import DeskAudio
from playback import catalog
from prepare_vocal_leads import prepare_library, source_files
from song_builder_audio import load_song, compile_draft
from test_distinct_vocal_leads import Display, ink, render
from vocal_leads import colour


CASES = (
    ("studio-just-give-me-a-reason-pink/full", ("pink", "nate"), (60, 17)),
    ("studio-pretty-fly/main", ("lead", "call"), (4, 3)),
    ("studio-stronger/full", ("kanye", "sample"), (96, 50)),
)
MARKS = (
    (0, 1, 79.65, "thought"),
    (0, 0, 82.95, "Oh"),
    (1, 1, 0.25, "Give"),
    (1, 0, 2.63, "Uh"),
    (2, 0, 26.50, "(I"),
    (2, 1, 26.50, "makes"),
)


class Library(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["KARAOKE_DATA"])
        cls.imports = Path(os.environ["KARAOKE_IMPORTS"])
        cls.cache = Path(os.environ["KARAOKE_VOCAL_LEADS"])
        prepare_library(cls.imports, cls.cache)
        cls.songs = calibrated_catalog(catalog())

    def test_each_sung_line_in_the_rendered_views(self):
        for index, (key, ids, counts) in enumerate(CASES):
            song = self.songs[key]
            parts = song["vocalLeads"]
            self.assertEqual(tuple(parts), ids)
            self.assertEqual(tuple(len(p["rows"]) for p in parts.values()), counts)
            # Compare every word interval with the separately authored library charts.
            for side, ident in enumerate(ids):
                source_key = key
                if side and index in (0, 2):
                    source_key = (
                        "studio-just-give-me-a-reason-nate/full"
                        if index == 0
                        else "studio-stronger-daft-punk/full"
                    )
                reference = source_files(self.imports, source_key)[0]["rows"]["lead"]
                written = {(w, a, b) for words, spans in reference for w, (a, b) in zip(words, spans)}
                for words, spans in parts[ident]["rows"]:
                    self.assertTrue(all((w, a, b) in written for w, (a, b) in zip(words, spans)))
            for idx, side, at, expected in MARKS:
                if idx == index:
                    words = [
                        w
                        for labels, spans in parts[ids[side]]["rows"]
                        for w, (a, b) in zip(labels, spans)
                        if a <= at * 1000 < b
                    ]
                    self.assertIn(expected, words, (key, at, words))
            for lane in range(4):
                display = Display(song, lane)
                try:
                    for split in (False, True):
                        for side, ident in enumerate(ids):
                            name, _, swept = colour(side)
                            for words, spans in parts[ident]["rows"]:
                                # A seek directly into the row must show the same singer in every quadrant.
                                at = (sum(spans[0]) / 2) / 1000
                                label, pixels = display.frame(at, split)
                                self.assertIn(name + " " + " ".join(words), label, (key, at))
                                mask = ink(pixels, swept)
                                self.assertTrue(mask.any(), (key, words, at))
                                if split:
                                    y = np.where(mask)[0]
                                    self.assertTrue((y < 127).all() if side == 0 else (y > 127).all())
                        if index == 1:
                            first = display.frame(0.8, split)[1]
                            again = display.frame(0.8 + song["end"], split)[1]
                            before, after = (ink(p, colour(1)[2]) for p in (first, again))
                            if split:
                                self.assertTrue(np.array_equal(before, after))
                            else:
                                self.assertAlmostEqual(before.sum() / after.sum(), 1, delta=0.08)
                finally:
                    display.window.destroy()

    def test_real_duet_stem_detection_without_singer_labels(self):
        from vocal_leads import solo_words, stem_levels

        primary, front = source_files(self.imports, CASES[0][0])
        secondary, back = source_files(self.imports, "studio-just-give-me-a-reason-nate/full")
        # The detector gets one interleaved, anonymous word sheet. Check its assignments
        # against the independently authored singer sheets for the trading verse.
        rows = sorted(
            [
                row
                for cut in (primary, secondary)
                for row in cut["rows"]["lead"]
                if 74000 <= row[1][0][0] < 90500
            ],
            key=lambda row: row[1][0][0],
        )
        from backing_harmonies import singer_notes

        pitches = [[73000 + a, 73000 + b, k, v] for a, b, k, v in singer_notes(back / "guide.wav", 73, 19)]
        owned = solo_words(rows, stem_levels(front / "guide.wav"), stem_levels(back / "guide.wav"), pitches)
        result = {(rows[i][0][j], rows[i][1][j][0]) for i, j in owned}
        nate = {(w, a) for words, spans in secondary["rows"]["lead"] for w, (a, b) in zip(words, spans)}
        self.assertGreaterEqual(len(result), 8)
        self.assertTrue(result.issubset(nate), result - nate)
        self.assertIn(("thought", 79369), result)

    def test_native_mic_from_recorded_guides(self):
        # Times on the native cut clock; each includes a pitched syllable from just one singer.
        # Feed the same recorded PCM through both assignments at each landmark.
        cases = [
            (0, 0, 24.10, 0.34, 60),
            (0, 1, 79.56, 0.26, 64),
            (1, 0, 3.601, 0.095, 76),
            (1, 1, 0.62, 0.17, 67),
            (2, 0, 44.35, 0.34, 56),
            (2, 1, 25.63, 0.29, 61),
        ]
        metrics = []
        audio = DeskAudio()
        self.addCleanup(audio.close)
        for idx, side, at, seconds, pitch in cases:
            key, ids, _ = CASES[idx]
            song = self.songs[key]
            source = (
                key
                if not side or idx == 1
                else (
                    "studio-just-give-me-a-reason-nate/full"
                    if idx == 0
                    else "studio-stronger-daft-punk/full"
                )
            )
            _, path = source_files(self.imports, source)
            with wave.open(str(path / "guide.wav"), "rb") as wav:
                self.assertEqual(wav.getframerate(), 48000)
                wav.setpos(round(at * 48000))
                mic = (
                    np.frombuffer(wav.readframes(round(seconds * 48000)), "<i2")
                    .reshape(-1, wav.getnchannels())
                    .mean(axis=1)
                    / 32768
                )
            outputs = []
            rms = []
            for chosen in (side, 1 - side):
                y = render(audio, song, ids[chosen], mic, at, chosen)
                outputs.append(y)
                rms.append(float(np.mean(y[1200:] ** 2) ** 0.5))
            carrier = render(audio, song, ids[side], mic, at, side, monitor=True)[1000:]
            rest = render(audio, song, ids[1 - side], mic, at, side, monitor=True)[1000:]
            axis = np.arange(len(carrier)) / 48000
            amp = lambda k: abs(
                np.mean(
                    carrier
                    * np.hanning(len(axis))
                    * np.exp(-2j * np.pi * 440 * 2 ** ((k - 69) / 12) * axis)
                )
            )
            metric = dict(
                song=key,
                at=at,
                pitch=pitch,
                assignedRms=rms[0],
                otherRms=rms[1],
                tone=float(amp(pitch)),
                adjacent=float(max(amp(pitch - 3), amp(pitch + 3))),
            )
            metrics.append(metric)
            Path("build/evidence/vocal-leads/native.json").write_text(json.dumps(metrics, indent=2))
            self.assertGreater(rms[0], 0.00005, metric)
            # Clear lets the unshifted mic through a score rest. Measure that distinction
            # and check the isolated carrier itself is silent on the other assignment.
            self.assertGreater(np.std(outputs[0] - outputs[1]), 0.08 * rms[0], metric)
            self.assertLess(np.std(rest), 0.05 * np.std(carrier), metric)
            self.assertGreater(amp(pitch), max(0.0001, 2 * metric["adjacent"]), metric)

    def test_three_builder_mics_choose_words_with_midi(self):
        zone = self.root / "tracks/midi-zone"
        entry = next((zone / "songs").glob("studio-stronger-full-*.json"))
        song = load_song(zone, entry.stem)
        voices = song["voices"][:2]
        self.assertEqual([v["id"] for v in voices], ["part:kanye", "part:sample"])
        sec = next(
            s
            for s in song["sections"]
            if all(
                s["wordsByVoice"][v["id"]]
                and any(a < s["end"] and s["start"] < b for a, b, _, _ in v["notes"])
                for v in voices
            )
        )
        parts = [
            dict(
                mic=i + 1,
                sourceSong=song["id"],
                section=sec["id"],
                voice=voices[i % 2]["id"],
                startBar=sec["startBar"],
                endBar=sec["endBar"],
                instruments=[p["id"] for p in song["parts"]],
            )
            for i in range(3)
        ]
        score = compile_draft(song, {song["id"]: song}, dict(parts=parts))
        words = [[w["text"] for w in score["words"] if w["mic"] == i] for i in (1, 2, 3)]
        self.assertTrue(all(words))
        self.assertEqual(words[0], words[2])
        self.assertNotEqual(words[0], words[1])
        self.assertEqual(set(e["mic"] for e in score["events"]), {1, 2, 3})
