import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

import mido

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from desk import Desk
from desk_audio import DeskAudio
from import_job import BAR, cut_lyric_form
from lyric_sections import bridge_candidates, lyric_patterns, recording_regions, section_sheet
from midi_catalog import CURRENT_PLAN, archive_catalog
from midi_zone import export_notes


class CatalogTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.site = self.root / "site"
        self.archive = self.root / "private"
        (self.site / "assets").mkdir(parents=True)
        (self.site / "songs").mkdir()
        self.library = []
        self.assets = []
        for pitch in (91, 61, 52):
            mid = mido.MidiFile()
            for name, channel, key in (("Lead vocal melody",0,pitch), ("Backing vocals",1,pitch+4), ("Drums",9,36)):
                tr = mid.add_track(name)
                tr.append(mido.Message("note_on", channel=channel, note=key, velocity=96, time=1200))
                tr.append(mido.Message("note_off", channel=channel, note=key, time=240))
            path = self.root / "part.mid"
            mid.save(path)
            data = path.read_bytes()
            name = hashlib.sha256(data).hexdigest()[:24]
            (self.site / "assets" / (name+".mid")).write_bytes(data)
            (self.site / "assets" / (name+".json")).write_text('{"tracks":[]}')
            self.assets.append(name)

    def song(self, title, artist, ids, key=None):
        key = key or title
        entry = dict(id=str(len(self.library)), key=key, title=title, artist=artist)
        self.library.append(entry)
        (self.site / "library.json").write_text(json.dumps(self.library))
        versions = [dict(id=v, label=v, asset=self.assets[i]) for i,v in enumerate(ids)]
        cut = dict(id="full", bars=[0,1,2,3,4], start=1, seconds=4, versions=versions,
                   lyricSections=[dict(label="Intro", first=0,end=1),dict(label="Chorus 1",first=1,end=4)])
        file = self.site / "songs" / (entry["id"] + ".json")
        file.write_text(json.dumps(dict(entry, cuts=[cut])))
        return file

    def test_archive_exceptions_provenance_and_repeated_exports(self):
        file = self.song("Around the World","ATC",["all","dettato","dettato-raw"])
        source = file.read_bytes()
        daft = self.song("Technologic","Daft Punk",["all","original"])
        kanye = self.song("Stronger · Kanye West","Kanye West",["all","earlier"])
        chart = self.song("Only You","Yazoo",["chart"])
        new = self.song("New","Singer",["all","original"])
        song = json.loads(new.read_bytes())
        for v in song["cuts"][0]["versions"]:
            v["sourcePlan"] = CURRENT_PLAN
        new.write_text(json.dumps(song))
        saved = [f.read_bytes() for f in (daft,kanye)]
        for _ in range(2):
            archive_catalog(self.site,self.archive)
            self.assertEqual([v["id"] for v in json.loads(file.read_bytes())["cuts"][0]["versions"]],
                             ["dettato","dettato-raw"])
            self.assertEqual([f.read_bytes() for f in (daft,kanye)],saved)
            self.assertFalse(chart.exists())
            self.assertEqual([v["id"] for v in json.loads(new.read_bytes())["cuts"][0]["versions"]], ["all"])
        self.assertEqual(next((self.archive/"songs/0").glob("*.json")).read_bytes(),source)
        self.assertEqual((self.archive/"assets"/(self.assets[0]+".mid")).read_bytes(),
                         (self.site/"assets"/(self.assets[0]+".mid")).read_bytes())

    def test_retired_practice_is_recoverable_but_absent_from_the_active_cut_index(self):
        file = self.song("Recording","Artist",["dettato"])
        song = json.loads(file.read_bytes())
        song["cuts"].extend(dict(song["cuts"][0],id=i,label=l) for i,l in
                            (("main","Main"),("edition/teaser","Teaser"),("edition/hook-1","Chorus")))
        file.write_text(json.dumps(song))
        listing = archive_catalog(self.site,self.archive)
        self.assertEqual(listing[0]["activeCuts"],["full"])
        cuts = json.loads(file.read_bytes())["cuts"]
        self.assertTrue(all(c.get("retiredPractice") for c in cuts[1:]))
        self.assertTrue((self.archive/"assets"/(self.assets[0]+".mid")).is_file())
        file.write_text(json.dumps(dict(song, cuts=cuts[1:])))
        self.assertEqual(archive_catalog(self.site,self.archive),[])
        self.assertFalse(file.exists())

    def test_section_dropdown_launches_model_on_absolute_recording_clock(self):
        self.song("Recording","Artist",["all","dettato","dettato-raw"])
        archive_catalog(self.site,self.archive)
        wav = self.root/"backing.wav"
        with wave.open(str(wav),"wb") as f:
            f.setparams((2,2,48000,0,"NONE",""))
            f.writeframes(bytes(5*48000*4))
        isolated = mido.MidiFile(ticks_per_beat=500)
        synth = isolated.add_track("Synth lead")
        synth.append(mido.Message("note_on", note=70, time=2182))
        synth.append(mido.Message("note_off", note=70, time=154))
        isolated.save(self.root/"backing-only.mid")
        song = dict(id="Recording", title="Recording", artist="Artist", track="Recording", label="Recording",
                    carrierBacking=wav, bpm=240, beat_zero=0, start=0, end=5, fullStartMs=1000,
                    downbeats=list(range(6)), loop=False, rows={})
        with patch.dict(os.environ,KARAOKE_MIDI_ZONE=str(self.site)), patch("desk.catalog",return_value={"Recording":song}), \
                patch("desk.STATE",self.root/"state"), patch.object(DeskAudio,"resources"), \
                patch("desk.playback_files",return_value=(wav,wav)):
            desk = Desk()
            self.addCleanup(desk.window.destroy)
            desk.cells[0][0].assign("Recording")
            desk.source_buttons[1].clicked()
            desk.install()
            select = desk.loop_controls[1][0]
            self.assertEqual([r[0] for r in select.get_model()],["Full song","Chorus 1","Intro"])
            self.assertTrue(select.set_active_id("section/2000-5000"))
            desk.install()
            self.assertEqual((desk.backing["start"],desk.backing["end"]), (2,5))
            score = desk.backing["backingScoreId"]
            self.assertEqual({tuple(r[:3]) for r in export_notes(desk.audio,score,"all")},
                             {(2250,2500,61),(2250,2500,65)})
            self.assertEqual({r[2] for r in export_notes(desk.audio,score,"dettato-raw")},{52,56})
            self.assertEqual({r[2] for r in export_notes(desk.audio,score,"earlier")},{61,65})
            self.assertTrue(desk.midi_controls[0].set_active_id("backing-only"))
            self.assertEqual([row[:3] for row in export_notes(desk.audio,score,"backing-only")],
                             [[2182,2336,70]])
            desk.close()

    def test_edition_headings_are_silent_and_an_instrumental_change_can_support_a_bridge(self):
        sheet = "[ar:Singer]\n[Verse 1]\n[00:01.00]Start\n[00:09.00][Chorus]\n[00:09.10]Return\n[Bridge]\n[00:17.00]Change"
        cleaned, labels = section_sheet(sheet)
        self.assertEqual(labels, [("verse",1000),("chorus",9000),("bridge",17000)])
        self.assertNotIn("[Chorus]",cleaned)
        self.assertIn("[00:09.10]Return",cleaned)
        regions = recording_regions([],24,120,labels,None)
        self.assertEqual([r["kind"] for r in regions],["intro","verse","chorus","bridge"])
        self.assertTrue(all(not r["estimated"] for r in regions))
        mid = mido.MidiFile()
        tr = mid.add_track("Piano")
        tr.append(mido.Message("note_on",note=60))
        tr.append(mido.Message("note_off",note=60,time=480*32))
        tr = mid.add_track("Strings")
        tr.append(mido.Message("note_on",note=84,time=480*32))
        tr.append(mido.Message("note_off",note=84,time=480*8))
        path=self.root/"bridge.mid"
        mid.save(path)
        forms=[dict(kind=k,startMs=i*4000,endMs=(i+1)*4000) for i,k in enumerate(
            ["verse","chorus","verse","chorus","verse","chorus"])]
        bridge_candidates(forms,path,2000)
        self.assertEqual([r["kind"] for r in forms],["verse","chorus","verse","chorus","bridge","chorus"])

    def test_loop_repeats_preserve_source_lyric_identity_and_gates(self):
        lead = [[[w], [[1000*i+100,1000*i+800]]] for i,w in enumerate(
            ["Alone","Sing","Again","Middle","Sing","Again"])]
        patterns = lyric_patterns({"lead":lead, "backing":[lead[1], lead[4]]},1000)
        self.assertEqual({p["lane"] for p in patterns},{"lead","backing"})
        form = dict(lyricRegions=[dict(label="Verse 1",kind="verse",startMs=100,endMs=800),
                                  dict(label="Chorus 1",kind="chorus",startMs=1100,endMs=2800)],
                    lyricPatterns=patterns)
        cut = cut_lyric_form(form,[0,1],3,None)
        self.assertEqual([r["label"] for r in cut["lyricRegions"]],["Verse 1"]*3)
        self.assertEqual(cut["lyricPatterns"],[])
        cut = cut_lyric_form(form,[1,2,3],4,[1100,1900])
        self.assertTrue(all(len(p["lines"])==1 for p in cut["lyricPatterns"]))
        hits=cut["lyricPatterns"][0]["occurrences"]
        self.assertEqual([h["sourceStartMs"] for h in hits],[1100]*2)
        self.assertAlmostEqual(hits[1]["startMs"]-hits[0]["startMs"],2*BAR*1000,delta=1)
