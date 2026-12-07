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
from published_lyrics import check, playlist_check
from published_clock import apply_clock, corroboration
from labeled_lyrics import local_sheet, locate, LyricContainers


def sheet(ident, words, artist="The Singers"):
    return dict(id=ident, trackName="Our Song", artistName=artist, plainLyrics=words)


class PublishedLyrics(unittest.TestCase):
    words = [[i*500, (i+1)*500, w] for i, w in enumerate("we can here you sing again".split())]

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
                 patch("published_lyrics.search", side_effect=TimeoutError("provider timeout")):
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
