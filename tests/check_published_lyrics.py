"""Check the same word-audit entry points used by the playlist and the desk."""
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit
import io
import json
import os
import sqlite3
import time
import zlib
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from import_queue import read, save
from catalog_words import find_words, instrumental_credit
from song_models import sung_rows
from published_lyrics import check, guide_stem, playlist_check
from published_clock import (SHEETS, UNANSWERED, apply_clock, base_title, corroborated, fill_passages, fitting_sheets,
                             latin_words, quarters, recover_clock, sung_language)
from voice_fit import FRAMES, backwards, gain, left_out, score, sung_here, voice_fit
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
        evidence = quarters(aligned,heard)
        self.assertEqual([q["matched"] for q in evidence["windows"]],[10]*4)
        self.assertTrue(corroborated(evidence["windows"]))
        self.assertEqual(apply_clock([outside[0],*aligned,outside[1]],aligned,
                                     evidence["startMs"],evidence["endMs"]), [outside[0],*aligned,outside[1]])
        wrong = [(a,b,word if i<30 else "different") for i,(a,b,word) in enumerate(heard)]
        self.assertFalse(corroborated(quarters(aligned,wrong)["windows"]))

    def test_an_english_sheet_overrules_a_detector_confused_by_the_intro(self):
        english = dict(syncedLyrics="[00:03.00] we can hear the music playing\n[00:20.00] and you know it is for me")
        spanish = dict(syncedLyrics="[00:03.00] cuando escucho la música de tu corazón")
        self.assertEqual(sung_language("cy",[english]),"en")
        self.assertEqual(sung_language("es",[spanish]),"es")

    # One recording and the sheets a catalog search returns for it.
    lyric = [f"token{i}" for i in range(48)]
    clock = [(i*500,i*500+400,f"token{i}") for i in range(48)]

    def listing(self, ident, words=None, *, late=0, **changes):
        words = words or self.lyric
        text = "\n".join(f"[00:{i*3+late:02d}.00] "+" ".join(words[i*6:i*6+6]) for i in range(8))
        return dict(dict(id=ident,artistName="Singer",trackName="Station",duration=24,syncedLyrics=text),**changes)

    def test_only_sheets_for_this_song_and_length_reach_the_voice(self):
        rows = [self.listing(19,duration=70),self.listing(20,artistName="Cover band"),self.listing(17)]
        for title in ("Station","Station (Radio Edit)"):
            self.assertEqual([s["id"] for s in fitting_sheets(rows,"Singer",title,24,self.clock)],[17])
        misheard = [(a,b,"different") for a,b,_ in self.clock]
        self.assertEqual([s["id"] for s in fitting_sheets(rows,"Singer","Station",24,misheard)],[17])

    def test_a_popular_song_keeps_its_versions_and_drops_the_copies(self):
        other = ["alternate",*self.lyric[1:]]
        rows = [self.listing(1,other),self.listing(2),self.listing(3),self.listing(4,late=1)]
        self.assertEqual([s["id"] for s in fitting_sheets(rows,"Singer","Station",24,self.clock)],[2,1])
        short = self.listing(9,["hey","x8",*self.lyric[2:]])
        self.assertEqual([s["id"] for s in fitting_sheets([short,*rows],"Singer","Station",24,self.clock)],[2,1])
        self.assertEqual([s["id"] for s in fitting_sheets([short],"Singer","Station",24,self.clock)],[9])
        doubled = self.listing(8,["can''t",*self.lyric[1:]])
        self.assertIn("] can't token1",fitting_sheets([doubled],"Singer","Station",24,self.clock)[0]["syncedLyrics"])
        many = [self.listing(i,[f"v{i}",*self.lyric[1:]]) for i in range(1,40)]
        self.assertEqual(len(fitting_sheets(many,"Singer","Station",24,self.clock)),SHEETS)

    def recover(self, job, heard, fits, chosen):
        """Run the recovery with a timing model that answers `fits` and picks the sheet numbered `chosen`."""
        def model(command):
            dest = Path(command[3])
            save(dest/"rows.json",[[[w],[[i*500,i*500+400]]] for i,w in enumerate(self.lyric)])
            save(dest/"fit.json",dict(chosen=chosen,sheets=fits))
            save(dest/"ctc.json",[])
            save(dest/"releases.json",[])
            self.compared = [Path(f).read_text() for f in command[command.index("--lrc")+1:]]
        stage = SimpleNamespace(HERE=job,KIT=job,model_command=model)
        (job/"guide.wav").touch()
        with patch.dict("sys.modules",scripted_song=stage):
            return recover_clock(job,"Singer","Station",24,"en",heard,job/"guide.wav","hash",
                                 search=lambda *_,**__:[self.listing(5),self.listing(6,["alternate",*self.lyric[1:]])])

    def test_the_voice_settles_what_recognition_misheard(self):
        misheard = [(a,b,"different") for a,b,_ in self.clock]
        sung = dict(words=48,sure=.6,covered=.97,quarters=[.6]*4,gain=1.1,quarterGains=[1.2,.9,1.3,1.0])
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder)
            self.assertEqual(self.recover(job,misheard,[dict(sung,sure=.3),sung],1),"aligned")
            self.assertEqual(len(self.compared),2)
            clock = read(job/"published-clock.json")
            self.assertEqual(clock["source"],"LRCLIB 6")
            # No misheard word stays before or after the sheet's.
            self.assertEqual((clock["startMs"],clock["endMs"]),(0,24000))
            self.assertEqual(read(job/"published-clock-review.json")["referenceId"],6)

    def test_a_sung_passage_the_sheet_skips_keeps_its_recognized_words(self):
        sung = dict(words=48,sure=.6,covered=.8,quarters=[.6]*4,gain=1.1,quarterGains=[1.2,.9,1.3,1.0])
        misheard = [(a,b,"different") for a,b,_ in self.clock]
        ending = misheard[-1][1]
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder)
            self.assertEqual(self.recover(job,misheard,[dict(sung,leftOut=[[ending-9000,ending]])],0),"aligned")
            self.assertEqual(read(job/"published-clock.json")["kept"],[[ending-9000,ending]])
        # Recognition heard nothing there either, or only noise in another alphabet, so there is nothing to keep.
        noise = [(a,b,"роджер") for a,b,_ in self.clock]
        for words,passage in ((misheard,[ending+1000,ending+9000]),(noise,[ending-9000,ending])):
            with tempfile.TemporaryDirectory() as folder:
                job = Path(folder)
                self.assertEqual(self.recover(job,words,[dict(sung,leftOut=[passage])],0),"aligned")
                self.assertEqual(read(job/"published-clock.json")["kept"],[])
        # Recognition confirms the sheet, and its words before the sheet's first one stay anyway.
        with tempfile.TemporaryDirectory() as folder:
            job, before = Path(folder), [(-9000+i*900,-8500+i*900,"intro") for i in range(9)]
            self.assertEqual(self.recover(job,before+list(self.clock),[dict(sung,leftOut=[[-9000,0]])],0),"aligned")
            self.assertEqual(read(job/"published-clock.json")["kept"],[])

    def test_kept_words_fill_the_skipped_passage_and_nothing_else(self):
        chorus = ["jump","for","my","love"]
        line = lambda start,words: [words,[[start+i*500,start+i*500+400] for i in range(len(words))]]
        sheet = [line(0,chorus),line(20000,["when","you","are","next"])]
        # One word per row, as recognition writes them, over the whole recording.
        words = [(100,"jam"),(1900,"love"),(2300,"jump"),(9000,"four"),(9500,"my"),(12000,"валерий"),(19900,"when"),(20600,"you")]
        heard = [[[w],[[t,t+400]]] for t,w in words]
        filled = fill_passages(sheet,heard,[[1900,20000]])
        # "love" and "when" cross an edge: each stays on the side its middle is on.
        self.assertEqual([ws for ws,_ in filled],[chorus,["love"],["jump"],["four"],["my"],["when","you","are","next"]])
        self.assertEqual([s for ws,s in filled if ws in (chorus,sheet[1][0])],[sheet[0][1],sheet[1][1]])
        late = [[["when"],[[19700,20200]]]]
        self.assertEqual(fill_passages(sheet,late,[[1900,20000]])[1],[["when"],[[19700,20000]]])
        self.assertEqual(fill_passages(sheet,heard,[]),sheet)

    def test_the_song_gets_the_sheet_and_its_own_words_where_the_sheet_is_silent(self):
        line = lambda start,words: [words,[[start+i*500,start+i*500+400] for i in range(len(words))]]
        sheet = [line(0,["hold","me","tonight"]),line(20000,["when","you","are","next"])]
        heard = [[[w],[[t,t+400]]] for t,w in [(0,"old"),(500,"knee"),(9000,"jump"),(9500,"for"),(10000,"валерий"),
                                               (20000,"went"),(20500,"shoe")]]
        clock = dict(rows=sheet,startMs=0,endMs=24000,windows=[],source="LRCLIB 6",recordingSha256="hash")
        for kept,middle in (([[1900,20000]],[["jump"],["for"]]),([],[])):
            with tempfile.TemporaryDirectory() as folder:
                job = Path(folder)
                save(job/"analysis.json",dict(title="Station",artist="Singer",rows=heard,
                                              lyricTiming=dict(method="Whisper word-timing estimates",language="en")))
                save(job/"rows.json",heard)
                save(job/"source.json",dict(sha256="hash",seconds=24))
                save(job/"published-clock.json",dict(clock,kept=kept))
                with patch("published_lyrics.search",return_value=[]), patch("published_lyrics.labeled_sheet",return_value=None), \
                     patch("catalog_words.get",return_value="{}"):
                    playlist_check(job)
                song = read(job/"analysis.json")
                self.assertEqual([ws for ws,_ in song["rows"]],[sheet[0][0],*middle,sheet[1][0]])
                self.assertEqual(song["publishedLyrics"]["publishedAlignment"].get("kept",[]),kept)
                self.assertEqual(read(job/"rows.json"),heard)

    def test_singing_without_words_is_found_and_instruments_are_not(self):
        vocab = {"<pad>":0,"|":1,"a":2}
        scores = np.full((40*FRAMES,3),np.log(.01)); scores[:,0] = np.log(.98)
        def sing(a,b):
            for i in range(a*FRAMES,b*FRAMES,5):
                scores[i,2], scores[i,0] = np.log(.98), np.log(.01)
        sing(0,10); sing(18,30)
        words = lambda *parts: [[[t*1000,t*1000+1000] for t in range(a,b)] for a,b in parts]
        self.assertEqual(left_out(scores,words((0,10),(18,30)),vocab),[])
        self.assertEqual(left_out(scores,words((0,10)),vocab),[[10000,40000]])
        self.assertEqual(left_out(scores,words((0,10),(21,30)),vocab),[])
        self.assertEqual(left_out(scores,words((0,10),(24,30)),vocab),[[10000,24000]])

    def test_a_sheet_nobody_sings_is_refused(self):
        misheard = [(a,b,"different") for a,b,_ in self.clock]
        fit = dict(words=48,sure=.2,covered=.9,quarters=[.2]*4)
        for proof in (dict(gain=.1,quarterGains=[.1]*4),             # another song's words
                      dict(gain=.9,quarterGains=[1.4,1.2,1.1,-.1]),  # the last quarter is not sung
                      dict(gainError="no baseline")):
            with tempfile.TemporaryDirectory() as folder:
                job = Path(folder)
                self.assertEqual(self.recover(job,misheard,[dict(fit,**proof),fit],0),"alignment needs review")
                self.assertFalse((job/"published-clock.json").exists())

    def test_recognition_can_still_confirm_a_voice_the_model_cannot_read(self):
        robot = dict(words=48,sure=.1,covered=.9,quarters=[.1]*4,gain=.1,quarterGains=[.1]*4)
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder)
            self.assertEqual(self.recover(job,self.clock,[robot,robot],0),"aligned")
            clock = read(job/"published-clock.json")
            self.assertEqual((clock["startMs"],clock["endMs"]),(0,47*500+400))

    def test_a_failed_lookup_is_retried_and_another_length_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder)
            def fail(*_,**__):
                raise TimeoutError("provider temporarily unavailable")
            result = recover_clock(job,"Singer","Station",24,"en",self.clock,job/"guide.wav","hash",search=fail)
            self.assertEqual(result,"lookup or model unavailable")
            saved = read(job/"published-clock-review.json")
            self.assertGreater(saved["retryAfter"],0)
            with patch("published_clock.align_candidate",side_effect=AssertionError("accepted a rejected edition")):
                saved["retryAfter"]=0
                save(job/"published-clock-review.json",saved)
                result = recover_clock(job,"Singer","Station",24,"en",self.clock,job/"guide.wav","hash",
                                       search=lambda *_,**__:[self.listing(5,duration=90)])
                self.assertEqual(result,"no corroborated synced edition")
                self.assertFalse((job/"published-clock.json").exists())

    def test_a_sheet_that_skips_a_verse_loses_to_the_full_one(self):
        vocab = {"<pad>":0,"|":1,"A":2}
        scores = np.full((400,3),np.log(.05))
        scores[:,0] = np.log(.9)
        sung = [(i*.5,i*.5+.2) for i in range(16)]
        for start,end in sung:
            scores[int(start*FRAMES):int(end*FRAMES)] = np.log([.05,.05,.9])
        full = voice_fit(scores,[[[a,b,.6] for a,b in sung]],vocab)
        short = voice_fit(scores,[[[a,b,.65] for a,b in sung[:12]]],vocab)
        self.assertEqual(full["covered"],1)
        self.assertLess(short["covered"],.85)
        self.assertGreater(score(full),score(short))

    def test_the_same_words_backwards_are_the_baseline(self):
        rows = [(1.0,["one","two"]),(4.0,[]),(6.0,["three","four","five"])]
        self.assertEqual(backwards(rows),[(1.0,["five","four"]),(4.0,[]),(6.0,["three","two","one"])])
        line = lambda c: [[[i,i+.2,c] for i in range(12)]]
        self.assertTrue(sung_here(gain(line(.6),line(.1))))
        self.assertFalse(sung_here(gain(line(.12),line(.1))))
        half = [[[i,i+.2,.6 if i<8 else .1] for i in range(12)]]
        self.assertFalse(sung_here(gain(half,line(.1))))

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


class Catalog:
    """Stands in for the lyric websites. LRCLIB's search wants every word of the query somewhere in a listing."""
    def __init__(self, *rows):
        self.rows, self.down, self.asked = list(rows), False, []

    def open(self, request, timeout=None):
        url = urlsplit(request.full_url)
        if self.down:
            raise URLError("the website is down")
        if url.hostname != "lrclib.net":
            return io.BytesIO(json.dumps(dict(response=dict(sections=[]))).encode())
        if "/get/" in url.path:
            return io.BytesIO(json.dumps(next(r for r in self.rows if r["id"]==int(url.path.split("/")[-1]))).encode())
        query = {name:value for name,(value,) in parse_qs(url.query).items()}
        self.asked.append(query)
        from transcript_audit import tokens
        def has(row, field, *names):
            return set(tokens(query.get(field,""))) <= {w for name in names for w in tokens(row[name])}
        found = [row for row in self.rows if has(row,"track_name","trackName") and has(row,"artist_name","artistName")
                 and has(row,"q","trackName","artistName","albumName")]
        return io.BytesIO(json.dumps(found[:20]).encode())


class FindingTheSheet(unittest.TestCase):
    """A song may keep its machine-heard words only when the catalog has really been asked and has no sheet for it."""
    lyric = [f"token{i}" for i in range(48)]
    misheard = [[[f"noise{i}"],[[i*500,i*500+400]]] for i in range(48)]
    sung = dict(words=48,sure=.6,covered=.97,quarters=[.6]*4,gain=1.1,quarterGains=[1.2,.9,1.3,1.0])

    def sheet(self, title, artist, **changes):
        text = "\n".join(f"[00:{i*3:02d}.00] "+" ".join(self.lyric[i*6:i*6+6]) for i in range(8))
        return dict(dict(id=7,trackName=title,artistName=artist,albumName="",duration=24,syncedLyrics=text,
                         plainLyrics=" ".join(self.lyric)),**changes)

    def model(self, command):
        """The timing model: it reads the stem it is given and times the words of the first sheet."""
        guide, dest = Path(command[2]), Path(command[3])
        self.assertTrue(guide.is_file(),guide)
        words = [w for line in Path(command[command.index("--lrc")+1]).read_text().splitlines()
                 for w in line.partition("]")[2].split()]
        save(dest/"rows.json",[[[w],[[i*500,i*500+400]]] for i,w in enumerate(words)])
        save(dest/"fit.json",dict(chosen=0,sheets=[self.fit]))
        save(dest/"ctc.json",[])
        save(dest/"releases.json",[])

    @contextmanager
    def song(self, title, artist, *rows, guide="guide.opus"):
        """A recording as the importer leaves it: recognition misheard all of it, and no sheet was found yet."""
        self.fit, catalog = self.sung, Catalog(*rows)
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder)
            save(job/"analysis.json",dict(title=title,artist=artist,rows=self.misheard,
                                          lyricTiming=dict(method="Whisper word-timing estimates",language="en")))
            save(job/"rows.json",self.misheard)
            save(job/"source.json",dict(sha256="hash",seconds=24))
            if guide:
                (job/guide).touch()
            stage = SimpleNamespace(HERE=job,KIT=job,model_command=self.model)
            with patch.dict("sys.modules",scripted_song=stage), patch("labeled_lyrics.urlopen",catalog.open), \
                 patch("labeled_lyrics.time.sleep"), patch.dict(os.environ,KARAOKE_LYRIC_INDEX=str(job/"none")):
                os.environ.pop("KARAOKE_LYRICS_OFFLINE",None)
                yield job, catalog

    def words(self, job):
        playlist_check(job)
        return [w for ws,_ in read(job/"analysis.json")["rows"] for w in ws]

    def later(self, job, days):
        """Let the saved answers age."""
        for path in job.glob("*.json"):
            then = path.stat().st_mtime-days*86400
            os.utime(path,(then,then))
        review = read(job/"published-clock-review.json")
        save(job/"published-clock-review.json",dict(review,retryAfter=review["retryAfter"]-days*86400))

    def test_a_song_is_found_under_every_name_catalogs_give_it(self):
        cases = {
            "its own name": ("Station","Singer",self.sheet("Station","Singer")),
            "the film in brackets": ("Station","Singer",self.sheet('Station (From "The Long Film (1993)")',"Singer")),
            "the film after a dash": ("Station","Singer",self.sheet('Station - From "The Long Film"',"Singer")),
            "a note of our own": ("Station (Radio Edit)","Singer",self.sheet("Station","Singer")),
            "the film as the artist": ("Station","The Long Film",
                                       self.sheet("Station","Singer",albumName="The Long Film (Soundtrack)")),
            "both": ("Station","The Long Film",self.sheet('Station - From "The Long Film"',"Singer")),
        }
        for name,(title,artist,row) in cases.items():
            with self.subTest(name), self.song(title,artist,row) as (job,_):
                self.assertEqual(self.words(job),self.lyric)
                self.assertEqual(read(job/"published-clock.json")["source"],"LRCLIB 7")

    def test_another_song_length_or_voice_is_still_refused(self):
        for name,row in {"another song":self.sheet("Station to Station","Singer"),
                         "another length":self.sheet("Station","Singer",duration=90)}.items():
            with self.subTest(name), self.song("Station","Singer",row) as (job,_):
                self.assertEqual(self.words(job),[w for ws,_ in self.misheard for w in ws])
                self.assertEqual(read(job/"published-clock-review.json")["status"],"no corroborated synced edition")
        # A stranger's song of the same name and length. Only the voice can tell.
        with self.song("Station","The Long Film",self.sheet("Station","Singer",albumName="The Long Film")) as (job,_):
            self.fit = dict(self.sung,gain=.1,quarterGains=[.1]*4)
            self.assertEqual(self.words(job),[w for ws,_ in self.misheard for w in ws])
            self.assertEqual(read(job/"published-clock-review.json")["status"],"alignment needs review")

    def test_an_empty_answer_is_asked_again_the_next_day(self):
        useless = self.sheet("Station","Singer",id=3,duration=90)
        for name,first in {"nothing":[],"only another edition":[useless]}.items():
            with self.subTest(name), self.song("Station","Singer",*first) as (job,catalog):
                self.assertNotEqual(self.words(job),self.lyric)
                asked = len(catalog.asked)
                self.assertEqual(asked,len({json.dumps(q) for q in catalog.asked}),"asked the same thing twice")
                catalog.rows.append(self.sheet("Station","Singer"))
                self.words(job)
                self.assertEqual(len(catalog.asked),asked,"asked again within the hour")
                self.later(job,1.1)
                self.assertEqual(self.words(job),self.lyric)

    def test_an_answer_with_the_sheet_is_kept(self):
        with self.song("Station","Singer",self.sheet("Station","Singer")) as (job,catalog):
            self.assertEqual(self.words(job),self.lyric)
            (job/"published-clock.json").unlink()
            (job/"published-clock-review.json").unlink()
            for path in job.glob("lrclib-search-*.json"):
                os.utime(path,(time.time()-20*86400,)*2)
            asked = len(catalog.asked)
            self.assertEqual(self.words(job),self.lyric)
            self.assertEqual(len(catalog.asked),asked)

    def test_the_voice_is_read_in_every_stem_format(self):
        for ending in (".wv",".flac",".wav",".opus"):
            with self.subTest(ending), self.song("Station","Singer",self.sheet("Station","Singer"),
                                                 guide="guide"+ending) as (job,_):
                self.assertEqual(guide_stem(job).suffix,ending)
                self.assertEqual(self.words(job),self.lyric)
        # Without the voice nothing was compared, which is not the same as a sheet that does not fit.
        with self.song("Station","Singer",self.sheet("Station","Singer"),guide=None) as (job,_):
            self.words(job)
            self.assertEqual(read(job/"published-clock-review.json")["status"],UNANSWERED)

    def test_a_failed_lookup_is_not_an_answer(self):
        """The importer holds a song with this status back. See test_playlist_harmonies."""
        with self.song("Station","Singer",self.sheet("Station","Singer")) as (job,catalog):
            catalog.down = True
            self.assertNotEqual(self.words(job),self.lyric)
            self.assertEqual(read(job/"published-clock-review.json")["status"],UNANSWERED)
            self.assertEqual(list(job.glob("lrclib-search-*.json")),[])
            catalog.down = False
            with patch("time.time",return_value=time.time()+301):
                self.assertEqual(self.words(job),self.lyric)

    def test_song_names(self):
        for title,short in {
                "What's This? (From \"The Nightmare Before Christmas (1993)\")":"What's This?",
                'Bring Him Home - From "Les Misérables" (Live)':"Bring Him Home",
                "Glue (Reprise) [Mono]":"Glue", "Anti-Hero":"Anti-Hero", "7/11":"7/11",
                "(I Can't Get No) Satisfaction":"(I Can't Get No) Satisfaction", "(Intro)":"(Intro)",
                "Oops)":"Oops)"}.items():
            self.assertEqual(base_title(title),short)

    def test_a_hidden_cyrillic_letter_does_not_cost_the_sheet(self):
        self.assertEqual(latin_words("no mor\u0435, You'v\u0435"),"no more, You've")
        self.assertEqual(latin_words("я хочу more, Москва"),"я хочу more, Москва")
        row = self.sheet("Station","Singer")
        with self.song("Station","Singer",dict(row,syncedLyrics=row["syncedLyrics"].replace("token7 ","tok\u0435n7 "))) as (job,_):
            self.assertEqual(self.words(job),self.lyric)


if __name__ == "__main__":
    unittest.main()
