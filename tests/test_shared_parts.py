"""One written part for several singers, and other tracks under a sung part."""
import unittest

import mido
import numpy as np

import oke
from song_builder_desk import prepare_version
import song_builder_desk_native_test as native
import song_parts
import test_song_parts as fixture
from test_singing import prepare_vocal
from test_word_effects import DRY, RATE, WordRecording, amplitude, level

# Four lines, one second a word. The part has a note of its own for each.
LINES = [("work", "it"), ("make", "it"), ("do", "it"), ("makes", "us")]
STARTS = (4, 6, 8, 10)
PLAIN = "  compressor = off\n  limiter = off\n  gate = off\n"


class SharedRecording(WordRecording):
    def review(self):
        super().review()
        tracks = dict(vocals=dict(role="mixed-vocals", label="Voice", midi="vocals.mid", audio="guide.wv"))
        # The pad plays one short stab a bar. The bass changes note with it.
        for name, label, notes in (("pad", "Synth pad", (60, 62, 64, 65)), ("bass", "Bass", (36, 38, 40, 41))):
            midi = mido.MidiFile()
            track = midi.add_track(label)
            gap = 4*960
            for note in notes:
                track.append(mido.Message("note_on", note=note, velocity=100, time=gap))
                track.append(mido.Message("note_off", note=note, time=480))
                gap = 4*480-480
            midi.save(self.folder / f"{name}.mid")
            tracks[name] = dict(role="instrument", label=label, midi=f"{name}.mid")
        self.extract(extraction=dict(lyricPart="vocals", parts=tracks))
        rows = [[list(line), [[a*1000, a*1000+900], [a*1000+1000, a*1000+1900]]] for line, a in zip(LINES, STARTS)]
        sung = sum(fixture.tone(50+i, a, a+1.9) for i, a in enumerate(STARTS))
        fixture.stem(self.root / "crew.wav", sung)
        crew = dict(audio=self.root / "crew.wav", rows=rows)
        return song_parts.write_reviewed(self.recordings, fixture.KEY, dict(
            pink=dict(role="lead-vocal", label="P!nk", audio=self.root / "pink.wav",
                      rows=[[["Just"], [[2000, 2500]]]]),
            crew=dict(role="backing-vocal", label="Crew", **crew),
            robot=dict(role="backing-vocal-loop", label="Robot", **crew,
                       notesMs=[[a*1000, a*1000+2000, 50+i] for i, a in enumerate(STARTS)])))

    def songs(self, text):
        self.take, songs = self.save(text + DRY)
        return [songs[f"built-{self.take['id']}-mic-{i}"] for i in range(4)]

    def words(self, song):
        return [line[0] for line in song["rows"]["lead"]]


class Shared(SharedRecording):
    def test_two_singers_trade_the_lines_of_one_part(self):
        for part, sound in (("crew", ""), ("robot", '  sound = "doin-it-right"\n')):
            with self.subTest(part):
                _, red, blue, _ = self.songs(f"B + C sing DuetFixture.{part}\n{sound}  split = lines\n")
                self.assertEqual(self.words(red), [["work", "it"], ["do", "it"]])
                self.assertEqual(self.words(blue), [["make", "it"], ["makes", "us"]])
                # Each test vocal sings only its own lines.
                for song, mine in ((red, (0, 2)), (blue, (1, 3))):
                    pcm = prepare_vocal(song).astype("f4") / 32768
                    for i, a in enumerate(STARTS):
                        self.assertAlmostEqual(level(pcm, a+.05, a+1.85), .212 if i in mine else 0, delta=.002)

    def test_singers_trade_lines_in_one_passage_and_join_in_the_next(self):
        lines = [list(line) for line in LINES]
        for text, mine in (
                ("  split = lines\n  at bar 5\n    split = unison\n", ((0, 2, 3), (1, 2, 3))),
                # Every passage of traded lines starts with the first singer.
                ("  at bar 4\n    split = lines\n", ((0, 1, 3), (0, 2))),
                ("  split = lines\n  at bar 4\n    split = lines\n    reverb = 5%\n", ((0, 1, 3), (2,)))):
            with self.subTest(text):
                _, *singers, _ = self.songs("B + C sing DuetFixture.crew\n" + text)
                for song, own in zip(singers, mine):
                    self.assertEqual(self.words(song), [lines[i] for i in own])
                    pcm = prepare_vocal(song).astype("f4") / 32768
                    for i, a in enumerate(STARTS):
                        self.assertAlmostEqual(level(pcm, a+.05, a+1.85), .212 if i in own else 0, delta=.002)

    def test_two_singers_share_every_line_by_default(self):
        for split in ("", "  split = unison\n"):
            _, red, blue, _ = self.songs('B + C sing DuetFixture.robot\n  sound = "doin-it-right"\n' + split)
            self.assertEqual(self.words(red), [list(line) for line in LINES])
            self.assertEqual(red["rows"], blue["rows"])
            self.assertEqual(red["builderNotes"], blue["builderNotes"])
            np.testing.assert_array_equal(prepare_vocal(red), prepare_vocal(blue))

    def test_three_singers_and_a_part_shorter_than_the_team(self):
        _, *others = self.songs("B + C + D sing DuetFixture.crew\n  split = lines\n")
        self.assertEqual([self.words(s) for s in others],
                         [[["work", "it"], ["makes", "us"]], [["make", "it"]], [["do", "it"]]])
        with self.assertRaisesRegex(ValueError, "fewer lines than singers"):
            self.songs("B + C sing DuetFixture.pink\n  split = lines\n")

    def test_settings_and_word_cues_reach_the_mic_that_sings_them(self):
        for split, expected in (
                ("lines", [("on", 2, "it", 6.95), ("at", 1, "do", 8.), ("at", 2, "do", 8.)]),
                ("unison", [("on", 1, "it", 6.95), ("on", 2, "it", 6.95), ("at", 1, "do", 8.), ("at", 2, "do", 8.)])):
            with self.subTest(split):
                draft, _ = self.compile(
                    f"B + C sing DuetFixture.crew\n  split = {split}\n  reverb = 20%\n  C.reverb = 5%\n"
                    '  on "it" #2\n    volume = 50%\n  at "do"\n    volume = 80%\n' + DRY)
                cues = [e for e in draft["micCues"] if e["mic"]]
                self.assertEqual([(e["mic"], e["values"]["reverb"]) for e in cues if e["time"] == 0], [(1, 20), (2, 5)])
                self.assertEqual(sorted(("on" if "until" in e else "at", e["mic"], round(e["time"], 3))
                                        for e in cues if e["time"]),
                                 sorted((kind, mic, t) for kind, mic, _, t in expected))

    def test_mistakes_name_the_line(self):
        for text, message in (
                ("B sings DuetFixture.crew\n  split = lines\n", "Line 2: Split one part between singers"),
                ("B + C sing DuetFixture.crew + DuetFixture.robot\n  split = lines\n", "Line 2: Split the lines of one part"),
                ("B + B sing DuetFixture.crew\n", "Line 1: B already sings a part"),
                ("B + C sing DuetFixture.crew\nC sings DuetFixture.robot\n", "Line 2: C already sings a part"),
                ("B + C sing DuetFixture.crew\n  D.reverb = 5%\n", "Line 2: D is outside this part"),
                ("B sings DuetFixture.crew\n  at bar 5\n    split = lines\n", "Line 3: Split one part between singers"),
                ('B + C sing DuetFixture.crew\n  on "it"\n    split = lines\n', "Line 3: Expected split = lines .* under at bar N"),
                ("B + C sing DuetFixture.crew\n  at bar 5\n    C.split = lines\n", "Line 3: Expected split = lines"),
                ("B + C sing DuetFixture.crew\n  at bar 50\n    split = lines\n", "ends before the split changes at bar 50"),
                ("B sings DuetFixture.crew\n  elide = 0%\n", "Give crew a sound or a carrier"),
                ('B sings DuetFixture.crew\n  carrier = "Flute"\n', "unique carrier named 'Flute'"),
                ('B sings DuetFixture.crew\n  on "it"\n    carrier = bass\n', "Line 3: Expected carrier"),
                ('B sings DuetFixture.crew\n  at bar 5\n    carrier = bass\n', "crew needs written notes or a carrier"),
                ('B sings DuetFixture.robot\n  at bar 50\n    carrier = bass\n', "ends before .* bar 50")):
            with self.subTest(text), self.assertRaisesRegex(ValueError, message):
                self.compile(text + DRY)


class Carrier(SharedRecording):
    def notes(self, song):
        return sorted((round(a, 2), round(b, 2), pitch) for a, b, pitch, *_ in song["builderNotes"])

    def test_a_backing_track_carries_a_part_that_has_no_notes(self):
        _, red, _, _ = self.songs('B sings DuetFixture.crew\n  carrier = "synth pad"\n')
        # Each stab holds until the next, so the whole line is sung.
        self.assertEqual(self.notes(red), [(4, 6, 60), (6, 8, 62), (8, 10, 64), (10, 12, 65)])
        self.assertFalse(red["builderLead"])

    def test_the_carrier_changes_at_a_bar_and_for_one_singer(self):
        _, red, blue, _ = self.songs(
            'B + C sing DuetFixture.robot\n  sound = "doin-it-right"\n'
            '  at bar 4\n    carrier = "Synth pad" + bass\n  at bar 5\n    C.carrier = bass\n    B.reverb = 10%\n')
        # The part's own notes play up to the change at 6 s.
        self.assertEqual(self.notes(red), [(4, 6, 50), (6, 8, 38), (6, 8, 62), (8, 10, 40), (8, 10, 64),
                                           (10, 12, 41), (10, 12, 65)])
        self.assertEqual(self.notes(blue), [(4, 6, 50), (6, 8, 38), (6, 8, 62), (8, 10, 40), (10, 12, 41)])

    def test_elide_opens_the_rests_between_the_notes(self):
        # At 0% a note rings for 22% of the time to the next one. At 100% it holds.
        _, own, pad, _ = self.songs(
            'B sings DuetFixture.robot\n  sound = "doin-it-right"\n  elide = 0%\n  elide at bar 5 = 100%\n'
            'C sings DuetFixture.crew\n  carrier = "synth pad"\n  elide = 0%\n')
        self.assertEqual(self.notes(own), [(4, 4.44, 50), (6, 6.44, 51), (8, 10, 52), (10, 12, 53)])
        self.assertEqual(self.notes(pad), [(4, 4.44, 60), (6, 6.44, 62), (8, 8.44, 64), (10, 10.44, 65)])

    def test_a_held_voice_falls_silent_in_the_open_rests(self):
        t = np.arange(fixture.SECONDS*RATE)/RATE
        voice = (.3*((t*110) % 1 - .5) * ((t > 4) & (t < 12))).astype("f4")
        for sound in ('  sound = "doin-it-right"\n', "  voice = vocoder\n"):
            for elide, low, high in (("", .5, 2), ("  elide = 0%\n", 0, .05)):
                with self.subTest(sound, elide=elide):
                    self.open("B sings DuetFixture.robot\n" + sound + elide + PLAIN + DRY)
                    out = np.concatenate((np.zeros(4*RATE, "f4"), self.play(voice, 4, 6, lane=0)[0]))
                    ratio = level(out, 7, 7.9)/level(out, 6.1, 6.4)
                    self.assertTrue(low <= ratio <= high, ratio)

    def test_the_voice_leaves_the_desk_on_the_new_notes(self):
        self.open('B sings DuetFixture.crew\n  carrier = "synth pad"\n  at bar 5\n    carrier = bass\n' + PLAIN + DRY)
        t = np.arange(fixture.SECONDS*RATE)/RATE
        # A buzzy voice, so the vocoder has something to shape at every note.
        voice = (.3*((t*110) % 1 - .5) * ((t > 4) & (t < 12))).astype("f4")
        out = np.concatenate((np.zeros(4*RATE, "f4"), self.play(voice, 4, 8, lane=0)[0]))
        for start, pitch, other in ((4.4, 60, 36), (6.4, 62, 38), (8.4, 40, 64), (10.4, 41, 65)):
            self.assertGreater(amplitude(out, pitch, start, start+1.5), 5*amplitude(out, other, start, start+1.5), start)

    def test_a_carrier_for_one_word_leaves_the_rest_natural(self):
        draft, _ = self.compile('B sings DuetFixture.crew\n  carrier = "synth pad"\n  on "us"\n    voice = vocoder\n' + DRY)
        start, word = (e for e in draft["micCues"] if e["mic"] == 1)
        self.assertEqual((start["time"], start["values"]), (0, {"voice": 0, "vocal_mode": "autotune"}))
        self.assertEqual((word["time"], word["values"]["voice"]), (10.95, 1))


del WordRecording

if __name__ == "__main__":
    unittest.main()
