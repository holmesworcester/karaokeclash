"""Exercise full arrangement generation on a tempo-changing scored recording."""
import copy
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from song_builder_match import suggest


def score():
    bars = [0, 2, 3.8, 6.2, 8.0, 10.0, 11.9, 14.0, 16.0, 18.0, 20.0, 22.0, 24.0]
    sections = []
    texts = [("Chorus 1", "Stay close and call tonight"), ("Chorus 2", "Leave me alone tonight"),
             ("Verse 1", "The phone is quiet"), ("Bridge", "Walk until dawn")]
    voice = []
    for index, (label, text) in enumerate(texts):
        start_bar = index * 3
        start, end = bars[start_bar], bars[start_bar + 1]
        words = text.split()
        # Every phrase begins on beat two. Measurement varies with tempo,
        # so retaining an absolute-second offset would mistime later bars.
        timed_words = []
        for j, token in enumerate(words):
            phase = .25 + .65 * j / len(words)
            when = start + (end - start) * phase
            stop = when + (end - start) * .09
            timed_words.append([token, when, stop])
        for phase, pitch in ((.25, 60), (.5, 64), (.75, 67)):
            voice.append([start + (end-start)*phase, start + (end-start)*(phase+.15), pitch, 95])
        sections.append(dict(id=f"s{index}", label=label, startBar=start_bar, endBar=start_bar+1,
                             start=start, end=end, text=text, words=timed_words))
    parts = []
    for name, base in (("bass", 40), ("keys", 60), ("strings", 72), ("counter", 77)):
        notes = [[start + (end-start)*phase, start + (end-start)*(phase+.08), base+delta, 100]
                 for start, end in zip(bars, bars[1:]) for phase, delta in ((.25, 0), (.5, 4), (.75, 7))]
        parts.append(dict(id=name, label=name, notes=notes))
    return dict(id="fixture", title="Home", artist="Quartet", arrangement="keys", bars=bars, seconds=bars[-1],
                voices=[dict(id="lead", label="Lead", notes=voice)], sections=sections, parts=parts)


class SameSongArranger(unittest.TestCase):
    def test_full_arrangements_and_source_identity(self):
        song = score()
        original = copy.deepcopy(song)
        options = suggest(song)
        self.assertEqual(3, len(options))
        self.assertEqual(song, original)
        self.assertEqual(options, suggest(song))
        for draft in options:
            self.assertEqual(draft["song"], song["id"])
            self.assertEqual(draft["arrangement"], "keys")
            parts = draft["parts"]
            for mic in range(1, 4):
                lane = [p for p in parts if p["mic"] == mic]
                self.assertTrue(lane)
                self.assertEqual(lane[0]["startBar"], 0)
                self.assertEqual(lane[-1]["endBar"], len(song["bars"]) - 1)
                self.assertTrue(all(p["endBar"] == n["startBar"] for p, n in zip(lane, lane[1:])))
            for p in parts:
                self.assertEqual(p["sourceSong"], "fixture")
                self.assertEqual(p["voice"], "lead")
                self.assertIn(p["section"], {"s0", "s1", "s2", "s3"})
                self.assertIn(p["rate"], (1., .5, 2.))
            # All four instruments play three notes on each of twelve bars.
            total = draft["summary"]
            self.assertEqual(total["noteCount"], 4 * 3 * 12)
            self.assertEqual(total["coveredNotes"] + total["uncoveredNotes"], total["noteCount"])
            self.assertEqual(total["directNotes"] + total["assistedNotes"], total["coveredNotes"])
        self.assertGreaterEqual(options[0]["summary"]["directNotes"], 140)

    def test_relationship_changes_words_with_identical_music(self):
        song = score()
        # Eliminate inconsistent word-accent cueing between these two variants;
        # the target lyric still supplies the first line.
        for section in song["sections"]:
            section["words"] = []
        words = suggest(song, {"relationship": "words"})[0]["parts"][0]
        answer = suggest(song, {"relationship": "opposite"})[0]["parts"][0]
        self.assertEqual(words["section"], "s0")
        self.assertEqual(answer["section"], "s1")
        self.assertEqual((words["rate"], words["mode"]), (answer["rate"], answer["mode"]))
        self.assertIn("contrasting closeness", answer["reason"])
        theme = suggest(song, {"relationship": "themes"})[0]["parts"][0]
        self.assertIn("shared theme", theme["reason"])

    def test_density_can_pick_half_or_double_speed(self):
        song = score()
        song["sections"] = song["sections"][:1]
        song["voices"][0]["notes"] = [[.5, .65, 60, 100], [1., 1.15, 64, 100], [1.5, 1.65, 67, 100]]
        for rate in (.5, 2.):
            length = 4 if rate == .5 else 2
            song["bars"] = [0, 2, 4] if length == 4 else [0, 2]
            song["seconds"] = length
            song["parts"] = [{"id": "keys", "label": "Keys", "notes":
                [[t/rate, (t+.12)/rate, pitch, 100] for t, pitch in ((.5, 60), (1., 64), (1.5, 67))]}]
            draft = suggest(song, {"optionCount": 1})[0]
            self.assertEqual(draft["parts"][0]["rate"], rate)
            self.assertEqual(draft["summary"]["directNotes"], 3)

    def test_contrasting_pitch_contours_are_distinguished(self):
        song = score()
        song["sections"] = song["sections"][:2]
        for section in song["sections"]:
            section["words"] = []
        # The first source line descends. The later one ascends over identical accents.
        for row in song["voices"][0]["notes"][:3]:
            row[2] = 127 - row[2]
        top = suggest(song, {"optionCount": 1})[0]
        self.assertEqual(top["parts"][0]["section"], "s1")

    def test_unknown_moods_do_not_invent_a_relationship(self):
        song = score()
        for s in song["sections"]:
            s.update(text="Vuela luna", words=[])
        draft = suggest(song, {"relationship": "opposite"})[0]
        self.assertTrue(all("contrasting" not in p["reason"] for p in draft["parts"]))

    def test_fewer_instruments_trade_lyrics_and_count_unfilled_attacks(self):
        song = score()
        song["parts"] = song["parts"][:1]
        song["sections"] = song["sections"][:1]
        for lo, hi in zip(song["bars"], song["bars"][1:]):
            song["parts"][0]["notes"].append([lo, lo+(hi-lo)*.1, 40, 95])
        draft = suggest(song)[0]
        covered = draft["summary"]
        self.assertEqual({p["mic"] for p in draft["parts"]}, {1, 2, 3})
        self.assertTrue(covered["uncoveredBars"])
        self.assertGreater(covered["uncoveredNotes"], 0)
        self.assertTrue(all(p["startBar"] < p["endBar"] for p in draft["parts"]))
        self.assertEqual(len(song["parts"][0]["notes"]), covered["noteCount"])

    def test_one_instrument_four_bars_makes_room_for_each_singer(self):
        song = score()
        song["bars"] = song["bars"][:5]
        song["seconds"] = song["bars"][-1]
        song["sections"] = song["sections"][:1]
        song["parts"] = song["parts"][:1]
        song["sections"][0].update(end=song["seconds"], endBar=4)
        draft = suggest(song, {"optionCount": 1})[0]
        self.assertEqual({p["mic"] for p in draft["parts"]}, {1, 2, 3})
        self.assertEqual(draft["parts"][-1]["endBar"], 4)

    def test_missing_source_data_returns_no_automatch(self):
        for key in ("parts", "sections", "voices"):
            song = score()
            song[key] = []
            self.assertEqual(suggest(song), [])
        song = score()
        song["voices"][0]["notes"] = []
        self.assertEqual(suggest(song), [])

    def test_top_song_tie_does_not_switch_recordings(self):
        top = suggest(score(), {"relationship": "favorites"})
        self.assertEqual([a["parts"] for a in top], [a["parts"] for a in suggest(score())])

    def test_variety_and_voicing_can_be_selected_independently(self):
        song = score()
        for section in song["sections"]:
            section["words"] = []
        options = {setting: suggest(song, {"musicalVariation": setting, "lyricVariety": "varied"})
                   for setting in ("fixed", "varied")}
        def chains(draft):
            return {p["mic"]: tuple(p["instruments"]) for p in draft["parts"]}
        a, b, _ = options["fixed"]
        self.assertEqual(chains(a), chains(b))
        self.assertNotEqual([p["section"] for p in a["parts"]], [p["section"] for p in b["parts"]])
        self.assertNotEqual(chains(a), chains(options["varied"][1]))

    def test_gaps_reported_against_exact_playback_clock(self):
        song = score()
        song["parts"] = song["parts"][:1]
        song["bars"], song["seconds"] = [0, 2], 2
        song["sections"] = song["sections"][:1]
        song["voices"][0]["notes"] = [[.54, 1.95, 60, 100]]
        song["parts"][0]["notes"] = [[.51, .75, 40, 100], [.80, 1.5, 43, 100]]
        # Both first attacks fall in the same 1/32 bar used by the ranker,
        # but the first actual carrier attack precedes the sung syllable.
        draft = suggest(song, {"optionCount": 1})[0]
        self.assertEqual(draft["parts"][0]["rate"], 1)
        self.assertEqual(draft["summary"]["directNotes"], 1)
        self.assertEqual(draft["summary"]["uncoveredBars"], [0])


@unittest.skipUnless(os.environ.get("SONG_BUILDER_TEST_ZONE"), "Provisioned recording library")
class RealLibraryMatch(unittest.TestCase):
    def test_sweet_dreams_and_blue_complete_three_real_lanes(self):
        from song_builder_audio import compile_draft, load_song
        for key in ("sweet-dreams-0fe24f", "blue-da-ba-dee-d3c63f"):
            song = load_song(Path(os.environ["SONG_BUILDER_TEST_ZONE"]), key)
            draft = suggest(song, {"lyricVariety": "varied", "relationship": "themes"})[0]
            self.assertGreater(draft["summary"]["noteCount"], 100)
            self.assertGreater(draft["summary"]["coverage"], .50)
            heard = compile_draft(song, {key: song}, draft)
            self.assertEqual({event["mic"] for event in heard["events"]}, {1, 2, 3})
            self.assertTrue(heard["words"])
            self.assertTrue(all(0 <= e["start"] < e["end"] <= song["seconds"] for e in heard["events"]))
            self.assertEqual({p["sourceSong"] for p in draft["parts"]}, {key})



if __name__ == "__main__":
    unittest.main()
