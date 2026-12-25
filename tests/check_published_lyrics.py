"""Check the same word-audit entry points used by the playlist and the desk."""
from pathlib import Path
import json
import os
import sqlite3
import zlib
import tempfile
import unittest
from unittest.mock import patch

from import_queue import read, save
from catalog_words import find_words, instrumental_credit
from song_models import sung_rows
from published_lyrics import check, playlist_check
from published_clock import alignment_language, apply_clock, corroboration, recover_clock, select_clock
from labeled_lyrics import local_sheet, locate, LyricContainers


def sheet(ident, words, artist="The Singers"):
    return dict(id=ident, trackName="Our Song", artistName=artist, plainLyrics=words)


class PublishedLyrics(unittest.TestCase):
    words = [[i*500, (i+1)*500, w] for i, w in enumerate("we can here you sing again".split())]

    def test_instrumental_evidence_must_match_edition_duration(self):
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder)
            row = dict(artistName="Da Hool", trackName="Meet Her (Radio Edit)", id=5, duration=247, instrumental=True)
            save(job / "lrclib-search-fixture.json", [row])
            self.assertEqual(instrumental_credit(job, "Da Hool", row["trackName"], 246.9), "LRCLIB 5")
            self.assertIsNone(instrumental_credit(job, "Da Hool", "Meet Her", 246.9))
            self.assertIsNone(instrumental_credit(job, "Da Hool", row["trackName"], 575))

    def test_mashup_reference_uses_vocal_work_and_rechecks_new_transcript(self):
        text = "in the day in the night say it right say it all"
        def search(job, artist, title):
            if (artist, title) == ("Singer", "Say It Right"):
                return [dict(id=9, artistName=artist, trackName=title, plainLyrics=text)]
            return []
        with tempfile.TemporaryDirectory() as folder, patch("catalog_words.local_sheet", return_value=None), patch("catalog_words.get", return_value="{}"):
            args = Path(folder), "Band & Singer", "Glue × Say It Right (Dance Edit)"
            hit = find_words(*args, [[text.split(), []]], search, {})
            self.assertTrue(hit["verified"])
            self.assertIn("LRCLIB 9", hit["source"])
            other = find_words(*args, [[["music"] * 12, []]], search, {})
            self.assertFalse(other["verified"])

    def test_live_medley_keeps_individual_sources_and_skips_instrumental(self):
        artist = "Trio"
        def search(job, performer, title):
            if title == "Opening":
                return [dict(id=8, artistName=artist, trackName=title, instrumental=True)]
            if title == "Finale":
                return [dict(id=9, artistName=artist, trackName=title, plainLyrics="sing together until the end")]
            return []
        with tempfile.TemporaryDirectory() as folder, patch("catalog_words.get", return_value="{}"):
            hit = find_words(Path(folder), artist, "Opening / Finale (Live)", [[["music"], []]], search, {})
            self.assertEqual(hit["source"], "LRCLIB 9 (Finale)")
            self.assertFalse(hit["verified"])

    def test_genius_header_is_excluded_from_plain_lyrics(self):
        parser = LyricContainers()
        parser.feed('<meta property="og:description" content="[Instrumental]">')
        self.assertTrue(parser.instrumental)
        parser.feed('<div data-lyrics-container="true"><div data-exclude-from-selection="true">'
                    '<div>Song Lyrics</div><button>Read More</button></div>Real <a>word</a><br>Next</div>')
        self.assertEqual("".join(parser.parts).strip(), "Real word\nNext")

    def test_model_keeps_the_recording_clock_for_music_and_punctuation(self):
        rows = [(1.25,["♪"]),(4.5,["say","-","it","again!"]),(8.0,["you","&","me"])]
        self.assertEqual(sung_rows(rows,"en"),[(1.25,[]),(4.5,["say","it","again!"]),(8.0,["you","&","me"])])

    def test_acoustic_upgrade_preserves_spoken_intro_and_outro_and_rejects_wrong_clock(self):
        words = [f"word{i}" for i in range(40)]
        aligned = [[[w], [[2000+i*500,2400+i*500]]] for i,w in enumerate(words)]
        outside = [[["intro"],[[100,500]]],[["outro"],[[22500,23000]]]]
        heard = [(ws[0][0],ws[0][1],w[0]) for w,ws in aligned]
        evidence = corroboration(aligned,heard)
        self.assertEqual([q["matched"] for q in evidence["windows"]],[10]*4)
        self.assertEqual(apply_clock([outside[0],*aligned,outside[1]],aligned,
                                     evidence["startMs"],evidence["endMs"]), [outside[0],*aligned,outside[1]])
        wrong = [(a,b,word if i<30 else "different") for i,(a,b,word) in enumerate(heard)]
        with self.assertRaises(ValueError):
            corroboration(aligned,wrong)

    def test_use_printed_english_only_when_the_candidate_agrees(self):
        line = "we can hear the music playing from the window in the morning"
        english = {"text":"[Verse]\n"+line+"\n"+line}
        candidate = dict(duration=40,syncedLyrics="[00:03.00] "+line+"\n[00:20.00] "+line)
        self.assertEqual(alignment_language("la",candidate,english),"en")
        self.assertEqual(alignment_language("es",candidate,{"text":"otra canción diferente " * 20}),"es")
        self.assertEqual(alignment_language("cy",candidate,None),"cy")

    def test_lookup_selects_the_recorded_edition_and_rejects_unrelated_audio(self):
        words = [f"token{i}" for i in range(48)]
        heard = [(i*500,i*500+400,w) for i,w in enumerate(words)]
        text = "\n".join(f"[00:{i*3:02d}.00] "+" ".join(words[i*6:i*6+6]) for i in range(8))
        matched = dict(id=17,artistName="Singer",trackName="Station",duration=24,syncedLyrics=text)
        rows = [dict(matched,id=19,duration=70),dict(matched,id=20,artistName="Cover band"),matched]
        self.assertEqual(select_clock(rows,"Singer","Station",24,heard)["id"],17)
        self.assertEqual(select_clock(rows,"Singer","Station (Radio Edit)",24,heard)["id"],17)
        unrelated = [[a,b,"different"] for a,b,w in heard]
        self.assertIsNone(select_clock(rows,"Singer","Station",24,unrelated))
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder)
            def fail(*_):
                raise TimeoutError("provider temporarily unavailable")
            result = recover_clock(job,"Singer","Station",24,"en",heard,job/"guide.wav","hash",search=fail)
            self.assertEqual(result,"lookup or model unavailable")
            saved = read(job/"published-clock-review.json")
            self.assertGreater(saved["retryAfter"],0)
            with patch("published_clock.align_candidate",side_effect=AssertionError("accepted a rejected edition")):
                saved["retryAfter"]=0
                save(job/"published-clock-review.json",saved)
                result = recover_clock(job,"Singer","Station",24,"en",heard,job/"guide.wav","hash",
                                       search=lambda *_:[dict(matched,duration=90)])
                self.assertEqual(result,"no corroborated synced edition")
                self.assertFalse((job/"published-clock.json").exists())

    def test_offline_labeled_edition_and_ambiguous_artist(self):
        with tempfile.TemporaryDirectory() as folder:
            index = Path(folder)/"lyrics.sqlite3"
            db = sqlite3.connect(index)
            with db:
                db.execute("create table sheets (artist,title,credit,name,lyrics)")
                db.execute("create table provenance (source)")
                db.execute("insert into provenance values ('fixture edition')")
                lyric = "[Verse 1]\nWe wait here together"
                row = ("yazoo","onlyyou","Yazoo","Only You",zlib.compress(lyric.encode()))
                db.execute("insert into sheets values (?,?,?,?,?)", row)
            with patch.dict(os.environ,KARAOKE_LYRIC_INDEX=str(index)):
                self.assertEqual(local_sheet("Yaz","Only You (Radio Edit)")["text"], lyric)
                self.assertIsNone(local_sheet("Different Artist","Only You"))
                with db:
                    db.execute("insert into sheets values (?,?,?,?,?)", row)
                self.assertIsNone(local_sheet("Yaz","Only You"))
            db.close()

    def test_plain_text_edit_and_missing_word_keep_recording_clock(self):
        calls = []

        def lookup(artist, title):
            calls.append((artist, title))
            if title != "Our Song":
                return []
            return [sheet(5, "We can hear you sing again tonight"),
                    sheet(7, "we can here you sing again", artist="Other Singer")]

        report = check("The Singers feat. Lee", "Our Song (Radio Edit)", self.words, lookup=lookup)
        self.assertEqual(calls[-1], ("The Singers", "Our Song"))
        self.assertEqual(report["referenceId"], 5)
        self.assertEqual(report["differences"], [
            dict(startMs=1000, endMs=1500, heard=["here"], published=["hear"]),
            dict(startMs=3000, endMs=3000, heard=[], published=["tonight"])])

    def test_accepted_edition_beats_catalog_ambiguity(self):
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder)
            save(job/"analysis.json", dict(artist="Singer", title="Our Song", rows=[],
                                          lyricTiming=dict(method="Forced alignment with release estimates")))
            (job/"reference.lrc").write_text("[ar:Singer]\n[00:01.00] We can hear you sing again")
            save(job/"lyric-edition.json", ["Our Song", "Singer", "en", "LRCLIB 123"])
            cache = job/"transcript-observations"
            cache.mkdir()
            save(cache/"guide.json", dict(words=self.words))
            with patch("published_lyrics.search", side_effect=AssertionError("already have edition")):
                self.assertEqual(playlist_check(job), "compared")
            report = read(job/"published-lyrics-check.json")
            self.assertEqual(report["source"], "LRCLIB 123")
            self.assertEqual(report["differences"][0]["published"], ["hear"])

    def test_conflicting_editions_and_unrelated_text(self):
        for texts in [["we can hear you sing again", "we can feel you sing again"],
                      ["a completely different refrain"]]:
            candidates = [sheet(i+1, text) for i, text in enumerate(texts)]
            report = check("The Singers", "Our Song", self.words, lookup=lambda *_: candidates)
            self.assertEqual(report["status"], "reference needs review")

    def test_recording_clock_disagrees_with_sheet_order_and_repeat_count(self):
        phrase = "here we go through the station"
        verse = "my ticket says today is sunday"
        text = f"[Verse 1]\n{verse}\n[Chorus: Lead]\n{phrase}"
        words = (phrase+" "+verse+" "+phrase).split()
        times = [(i*500, i*500+400, w) for i,w in enumerate(words)]
        regions = locate(text, times, "fixture edition")
        self.assertEqual([(r["kind"],r["startMs"],r["endMs"]) for r in regions],
                         [("chorus",0,2900),("verse",3000,5900),("chorus",6000,8900)])
        self.assertFalse(locate(text, [(0,400,"station")], "fixture edition"))
        page = LyricContainers()
        page.feed('ignored<div data-lyrics-container="true">[Chorus]<br>here <a>we go</a></div>ignored')
        self.assertEqual(page.parts, ["\n", "[Chorus]", "\n", "here ", "we go", "\n"])

    def test_playlist_corrects_repeated_mishearings_and_keeps_raw_clock(self):
        published = "i get knocked down but i get up again"
        sung = "i get no towel but i get up again"
        other = "and now we call out danny boy danny boy danny boy"
        sheet = f"[Chorus]\n{published}\n[Verse]\n{other}"
        heard = (sung+" "+other.replace("danny","tiny")+" "+sung+" towel but i get up again").split()
        rows = [[[w], [[i*430, i*430+400]]] for i,w in enumerate(heard)]
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder)
            meta = dict(title="Recording", artist="Singer", rows=rows,
                        lyricTiming=dict(method="Whisper word-timing estimates"))
            save(job/"analysis.json", meta)
            save(job/"rows.json", rows)
            with patch("published_lyrics.search", return_value=[]), \
                 patch("published_lyrics.labeled_sheet", return_value=dict(source="fixture",text=sheet)):
                self.assertEqual(playlist_check(job), "no published match")
                playlist_check(job)
            applied = read(job/"analysis.json")
            words = [ws[0] for ws, _ in applied["rows"]]
            self.assertNotIn("tiny", words)
            self.assertNotIn("towel", words)
            self.assertEqual(words.count("knocked"), 2)
            self.assertEqual([r[1] for r in applied["rows"]], [r[1] for r in rows])
            self.assertEqual(read(job/"rows.json"), rows)
            self.assertTrue(applied["publishedLyrics"]["wordEdits"])

    def test_playlist_retry_from_actual_disk_shape(self):
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder)
            rows = [[[w], [[a,b]]] for a,b,w in self.words]
            save(job/"analysis.json", dict(title="Our Song", artist="The Singers", rows=rows,
                                          lyricTiming=dict(method="Whisper word-timing estimates")))
            save(job/"rows.json", rows)
            with patch("published_lyrics.labeled_sheet", return_value=None), \
                 patch("catalog_words.get", return_value="{}"), patch("published_lyrics.search", side_effect=TimeoutError("provider timeout")):
                self.assertEqual(playlist_check(job), "lookup unavailable")
            candidate = sheet(1, "we can hear you sing again")
            with patch("published_lyrics.get", return_value=json.dumps(candidate)), \
                 patch("published_lyrics.search", return_value=[candidate]) as fetch:
                self.assertEqual(playlist_check(job), "compared")
                self.assertEqual(playlist_check(job), "compared")
                fetch.assert_called_once()
            self.assertEqual(read(job/"analysis.json")["rows"][2][0], ["hear"])
            self.assertEqual(read(job/"rows.json"), rows)


if __name__ == "__main__":
    unittest.main()
