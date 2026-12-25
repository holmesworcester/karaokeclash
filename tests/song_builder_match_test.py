"""Exercise full arrangement generation on a tempo-changing scored recording."""
import copy
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from song_builder_match import suggest, annotate_sections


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


def sing_text(section, text):
    """Put the words on the scored vocal beats of this section."""
    first, span = section["start"], section["end"] - section["start"]
    tokens = text.split()
    section["text"] = text
    section["words"] = [[word, first+span*(.25+.5*i/(len(tokens)-1)),
                         first+span*(.34+.5*i/(len(tokens)-1))] for i,word in enumerate(tokens)]


class SameSongArranger(unittest.TestCase):
    def test_auto_match_keeps_each_duet_part_on_its_own_words(self):
        from song_builder_audio import find_section, section_voice
        from song_builder_match import _clips
        from song_builder_rhythm import donor_profile

        song = score()
        song["sections"] = [song["sections"][0]]
        section = song["sections"][0]
        # A long instrumental tail causes the matcher to trim the section.
        section.update(endBar=3, end=song["bars"][3])
        song["voices"].append(dict(song["voices"][0], id="answer", label="Answer"))
        section["wordsByVoice"] = {
            "lead": section["words"],
            "answer": [[text, a, b] for text, (_, a, b) in zip("We will be there soon".split(), section["words"])],
        }
        phrases = donor_profile(song)["phrases"]
        self.assertEqual({p["voice"] for p in phrases}, {"lead", "answer"})
        for phrase in phrases:
            self.assertTrue(phrase["section"].startswith("match-"))
            passage = find_section(song, phrase["section"])
            self.assertEqual(section_voice(passage, phrase["voice"])["words"],
                             section["wordsByVoice"][phrase["voice"]])
        clips = _clips(song)
        self.assertEqual({c.voice for c in clips}, {"lead", "answer"})
        for clip in clips:
            self.assertEqual(clip.section["words"], section["wordsByVoice"][clip.voice])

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
            sing_text(section, section["text"])
        words = suggest(song, {"relationship": "words"})[0]["parts"][0]
        answer = suggest(song, {"relationship": "opposite"})[0]["parts"][0]
        self.assertEqual(words["section"], "s0")
        self.assertEqual(answer["section"], "s1")
        self.assertEqual((words["rate"], words["mode"]), (answer["rate"], answer["mode"]))
        self.assertIn("contrasting closeness", answer["reason"])
        theme = suggest(song, {"relationship": "themes"})[0]["parts"][0]
        self.assertIn("shared theme", theme["reason"])

    def test_recording_trains_theme_matches_beyond_word_overlap(self):
        song = score()
        # The lead line has no scored source voice here. Two candidate sung
        # parts elsewhere have identical notes. A third lyric passage supplies
        # the recording-specific association between otherwise unrelated words.
        for section, text in zip(song["sections"], ("capsule beacon", "candy toffee",
                                                    "launchpad rocket", "capsule beacon launchpad rocket")):
            section["label"] = "Verse"
            sing_text(section, text)
        a, b = song["bars"][3], song["bars"][7]
        song["voices"][0]["notes"] = [n for n in song["voices"][0]["notes"] if a <= n[0] < b]
        basic = suggest(song, {"optionCount": 1})[0]["parts"][0]
        model = suggest(song, {"relationship": "themes", "optionCount": 1})[0]["parts"][0]
        self.assertEqual(basic["section"], "s1")
        self.assertEqual(model["section"], "s2")
        self.assertIn("related words in this song", model["reason"])
        song["sections"][3]["text"] = "capsule beacon candy toffee"
        changed = suggest(song, {"relationship": "themes", "optionCount": 1})[0]["parts"][0]
        self.assertEqual(changed["section"], "s1")

    def test_operator_review_controls_same_song_ranking(self):
        song = score()
        moods = [["calm"], ["calm"], ["tense"], []]
        themes = [["late-night calls"], [], ["late-night calls"], []]
        for s, mood, tags in zip(song["sections"], moods, themes):
            sing_text(s, "I am happy")
            s["review"] = {"mood": mood, "themes": tags}
        # The lead text and pitches are identical. Only the listening review
        # distinguishes the intended ironic interpretation and recurring topic.
        # Keep the lead as the comparison target, but not an eligible donor.
        song["voices"][0]["notes"] = [n for n in song["voices"][0]["notes"] if n[0] >= song["bars"][3]]
        for pref in ("themes", "opposite"):
            top = suggest(song, {"relationship": pref, "optionCount": 1})[0]["parts"][0]
            self.assertEqual(top["section"], "s2")
        tags = annotate_sections(song)
        self.assertEqual(tags["s1"]["themes"], [])
        self.assertEqual(tags["s2"]["mood"], ["tense"])
        self.assertEqual(tags["s3"]["mood"], [])
        self.assertTrue(tags["s1"]["themesReviewed"])
        self.assertEqual(tags["s3"]["confidence"], "reviewed")
        # A later review is read fresh and the newly generated choices change.
        song["sections"][1]["review"]["mood"] = ["tense"]
        song["sections"][2]["review"]["mood"] = ["calm"]
        changed = suggest(song, {"relationship": "opposite", "optionCount": 1})[0]["parts"][0]
        self.assertEqual(changed["section"], "s1")

    def test_mood_negation_intensity_and_uncertainty(self):
        song = score()
        for s, text in zip(song["sections"], ("not happy, stay calm", "not sad but very afraid", "capsule rocket", "glad but very sad")):
            s.update(text=text, words=[])
        notes = annotate_sections(song)
        self.assertEqual(set(notes["s0"]["mood"]), {"sad", "calm", "affectionate"})
        self.assertEqual(set(notes["s1"]["mood"]), {"joyful", "tense"})
        self.assertEqual(notes["s2"]["confidence"], "uncertain")
        self.assertEqual(notes["s3"]["mood"], ["sad"])

    def test_reviewed_example_labels_an_unrated_return_and_can_be_suppressed(self):
        song = score()
        for s in song["sections"]:
            s.update(text="capsule launch orbit", words=[])
        song["sections"][0]["review"] = {"mood": ["hopeful"], "themes": ["space flight"]}
        song["sections"][2]["review"] = {"mood": [], "themes": []}
        reviewed = annotate_sections(song)
        self.assertEqual(reviewed["s1"]["mood"], ["hopeful"])
        self.assertEqual(reviewed["s1"]["themes"], ["space flight"])
        self.assertIn("Mood inferred from reviewed Chorus 1", reviewed["s1"]["evidence"])
        self.assertFalse(reviewed["s1"]["moodReviewed"])
        self.assertEqual(reviewed["s2"]["mood"], [])
        self.assertEqual(reviewed["s2"]["themes"], [])

    def test_dense_carriers_cannot_force_half_or_double_original_singer_speed(self):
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
            self.assertTrue(all(part["rate"] == 1 for part in draft["parts"]))
            self.assertLess(draft["summary"]["directNotes"], 3)

    def test_same_song_suggestions_respect_real_singer_speed(self):
        song = score()
        song.update(bars=[0, 2], seconds=2)
        section = song["sections"][0]
        song["sections"] = [section]
        song["parts"][0]["notes"] = [[i / 16, i / 16 + .05, 52, 100] for i in range(24)]
        song["parts"] = song["parts"][:1]
        for spacing in (.125, .04):
            attacks = [.25 + i * spacing for i in range(8)]
            section["words"] = [["hold" if j % 2 else "on", t, t + .03] for j,t in enumerate(attacks)]
            song["voices"][0]["notes"] = [[t, t + .03, 60, 100] for t in attacks]
            options = suggest(song)
            if spacing == .125:
                self.assertTrue(options)
                for draft in options:
                    for part in draft["parts"]:
                        self.assertGreaterEqual(spacing / part["rate"], .125)
            else:
                # Even half-time would require another word after only 80 ms.
                self.assertEqual(options, [])

    def test_contrasting_pitch_contours_are_distinguished(self):
        song = score()
        song["sections"] = song["sections"][:2]
        for section in song["sections"]:
            sing_text(section, "follow my voice")
        # The first source line descends. The later one ascends over identical accents.
        for row in song["voices"][0]["notes"][:3]:
            row[2] = 127 - row[2]
        # No competing lead contour during these bars. Compare each sung
        # option against the ascending carrier alone.
        song["voices"].insert(0, dict(id="lead-rest", label="Lead", notes=[]))
        top = suggest(song, {"optionCount": 1})[0]
        self.assertEqual(top["parts"][0]["section"], "s1")

    def test_unknown_moods_do_not_invent_a_relationship(self):
        song = score()
        for s in song["sections"]:
            sing_text(s, "Vuela luna")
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

    def test_four_bar_passage_keeps_one_singer_through_the_phrase(self):
        song = score()
        song["bars"] = song["bars"][:5]
        song["seconds"] = song["bars"][-1]
        song["sections"] = song["sections"][:1]
        song["parts"] = song["parts"][:1]
        song["sections"][0].update(end=song["seconds"], endBar=4)
        draft = suggest(song, {"optionCount": 1})[0]
        self.assertEqual([(p["mic"],p["startBar"],p["endBar"]) for p in draft["parts"]], [(1,0,4)])

    def test_sections_and_returning_hook_on_an_uneven_bar_grid(self):
        from song_builder_audio import compile_draft
        from song_builder_match import musical_regions
        song = score()
        song["bars"] += [26, 28.3, 30, 32, 34.2, 36]
        song["seconds"] = song["bars"][-1]
        sec = song["sections"][0]
        hook = [["Gucci", .50, .77], ["Gucci", 1.0, 1.29]]
        sec.update(startBar=0, endBar=1, start=0, end=2, words=hook, text="Gucci Gucci")
        song["sections"] = [sec] + [dict(sec,id=str(bar),startBar=bar,endBar=bar+1,
                                      start=song["bars"][bar],end=song["bars"][bar+1],
                                      label=label,words=[]) for bar,label in [(5,"Verse"),(11,"Chorus 2")]]
        song["patterns"] = [dict(length=4,hits=[0,11],instruments=["bass"])]
        self.assertEqual(list(musical_regions(song, {"bass"})), [(0,5),(5,11),(11,18)])
        song["voices"][0]["notes"] = [[a,b,60,90] for _,a,b in hook]
        for t in song["parts"]:
            t["notes"] = [[a+(b-a)*.25, a+(b-a)*.68, 50, 100] for a,b in zip(song["bars"],song["bars"][1:])]
        draft = suggest(song,{"optionCount":1})[0]
        lane = [p for p in draft["parts"] if p["mic"] == 1]
        self.assertEqual([(p["startBar"],p["endBar"]) for p in lane], [(0,5),(5,11),(11,18)])
        self.assertTrue(all(p["repeat"] for p in lane))
        self.assertEqual((lane[0]["section"],lane[0]["rate"]),(lane[-1]["section"],lane[-1]["rate"]))
        words = compile_draft(song, {song["id"]:song}, {"parts":[lane[0]]})["words"]
        self.assertGreaterEqual(len(words), 6)
        self.assertEqual({word["text"] for word in words}, {"Gucci"})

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
            sing_text(section, section["text"])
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
    def test_borrowed_sections_enter_with_the_carrier_in_rendered_audio(self):
        import tempfile
        import wave
        import numpy as np
        from song_builder import Builder
        from song_builder_arrange import mic_reference
        from song_builder_audio import compile_draft, find_section, render_preview

        with tempfile.TemporaryDirectory() as folder:
            app = Builder(os.environ["SONG_BUILDER_TEST_ZONE"], Path(folder)/"versions.sqlite")
            lead = app.source("around-the-world-9fed42", "dettato")
            ids = ("hello-185f8d", "studio-teenage-dream-katy-perry-full-0af860", "technologic-cd4715")
            for mic, key in enumerate(ids,1):
                donor = app.source(key)
                reference = mic_reference(lead,mic)
                parts = app.match_lane(lead,donor,mic,reference)
                first = parts[0]["startBar"]
                edge = max(0,lead["bars"][first])
                beat = (lead["bars"][first+1]-lead["bars"][first])/4
                carrier = min(n[0] for t in lead["parts"] if t["id"] in reference[0]
                              for n in t["notes"] if n[3] and n[0] >= edge)
                sources = {key:donor}
                draft = {"parts": parts}
                source = find_section(donor, parts[0]["section"])
                self.assertGreater(source["start"], beat)
                self.assertLess(source["end"]-source["start"],donor["seconds"]/2)
                word = compile_draft(lead,sources,draft,words_only=True)["words"][0]
                wav = Path(folder)/f"mic-{mic}.wav"
                render_preview(lead,sources,draft,first,first+4,mic,wav)
                with wave.open(str(wav)) as audio:
                    samples = np.frombuffer(audio.readframes(audio.getnframes()),dtype="<i2").reshape(-1,2)
                    sounding = np.flatnonzero(np.abs(samples.astype(float)).max(axis=1) > .001*32768)
                    self.assertTrue(len(sounding))
                    onset = edge+sounding[0]/audio.getframerate()
                self.assertLessEqual(abs(word["start"]-carrier), beat+.025)
                self.assertLessEqual(abs(onset-carrier), beat+.05)
                print(f"{donor['title']} / {source['label']}: first word {word['start']-carrier:+.3f}s, "
                      f"rendered onset {onset-carrier:+.3f}s from carrier")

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
