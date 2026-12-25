"""Regression cases for measured bars, immutable takes and the native room clock."""
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from clip_clock import ClipClock, grid_position
from recording_timing import analyze, at_phase, attach, passage_meter, phase_at, publish, read_timing, timing_path
from song_builder_audio import _project
from song_builder_match import musical_regions
from song_builder_playlist import FinishedRecordings
from song_builder_rhythm import _best


def fixture(counts, *, period=.5, attacks=True):
    beats = np.arange(sum(counts)+1) * period
    bars = beats[np.cumsum([0, *counts])].tolist()
    raw = dict(beats=beats.tolist(), downbeats=bars, beatsPerBar=counts)
    return analyze(bars[-1], bars, "test", raw, beats if attacks else []), raw


def variable():
    # First two measures are 4/4, followed by a three-count and a six-count.
    bars = [0., 2., 4.4, 6.2, 8.]
    beats = [0., .5, 1., 1.5, 2., 2.56, 3.2, 3.8, 4.4, 5., 5.6, 6.2, 6.5, 6.8, 7.1, 7.4, 7.7, 8.]
    return analyze(8., bars, "mix", dict(beats=beats, downbeats=bars), beats,
                   review=dict(bars=bars,meters={"0":"4/4","1":"4/4","2":"3/4","3":"6/8"}))


class Timing(unittest.TestCase):
    def test_review_moves_desk_opening_and_section_launches_with_the_recording(self):
        import wave
        from backing_loops import Loop
        from desk_catalog import DeskCatalog
        from song_builder_audio import load_song

        with tempfile.TemporaryDirectory() as tmp:
            zone = Path(tmp) / "tracks/midi-zone"
            key, family = "legacy", "legacy/full"
            wav = Path(tmp) / "backing.wav"
            with wave.open(str(wav), "wb") as stream:
                stream.setparams((1, 2, 8000, 0, "NONE", ""))
                stream.writeframes(bytes(9*8000*2))
            raw = [-1., .77, 2.7, 4.65, 6.5, 8.4]
            bars = [-1., .08, 2., 3.9, 5.8, 7.1, 8.4]
            section = dict(label="Chorus", first=2, end=4, lyricStart=3150, lyricEnd=6100)
            cut = dict(id="full", firstBar=0, start=1., seconds=8., bars=raw,
                       lyricSections=[section], versions=[dict(id="dettato", label="Band", asset="fixture")])
            publish(zone/"songs/legacy.json", dict(key=family, title="Legacy", cuts=[cut]))
            publish(zone/"assets/fixture.json", dict(tracks=[]))
            publish(zone/"library.json", [dict(id=key, key=family, title="Legacy")])
            exported = dict(start=1., seconds=8., opening=.77, versions=[],
                            sections=[dict(label="Chorus", start=2.7, end=6.5)])
            publish(zone/"desk-library.json", {family: {"full": exported}})
            desk = DeskCatalog(zone)
            desk.recordings = {family: key}

            def launches():
                song = dict(id=family, start=1., end=9., carrierBacking=wav, loop=False,
                            downbeats=[t+1 for t in raw], bpm=125.)
                choices = {"full": Loop("Full", family)}
                desk.bind({family: song}, {family: choices})
                return {name: loop.region(song, 9.) for name, loop in choices.items()}

            original = launches()
            self.assertAlmostEqual(original["full"]["start"], 1.77)
            self.assertIn("section/3700-7500", original)
            t = analyze(8., raw, [family, 1.], {"beats": []}, [], legacy=True,
                        review=dict(bars=bars, meters={}))
            publish(timing_path(zone, key), t)
            reviewed = launches()
            self.assertAlmostEqual(reviewed["full"]["start"], 1.08)
            self.assertEqual(reviewed["full"]["end"], 9.)
            self.assertNotIn("section/3700-7500", reviewed)
            chorus = reviewed["section/3000-8100"]
            self.assertEqual((chorus["start"], chorus["end"]), (3., 8.1))
            song = load_song(zone, key, vocals_only=True)
            cue, = song["sections"]
            self.assertEqual((cue["start"], cue["end"]), (3.15, 6.1))
            self.assertEqual((cue["startBar"], cue["endBar"]), (2, 5))
            self.assertEqual(chorus["downbeats"], [t+1 for t in song["bars"]])
            self.assertEqual(desk.entries[family]["full"], exported)
            timing_path(zone, key).unlink()
            self.assertEqual(launches(), original)

    def test_repair_internal_boundaries_but_keep_raw_and_real_meter(self):
        for interval in ([2,2], [1,3], [8], [12], [2,2,2,2], [1,3,1,3]):
            counts = [4,4,*interval,4,4]
            timing,raw = fixture(counts)
            self.assertTrue(timing["changes"])
            np.testing.assert_allclose(np.diff(timing["bars"]), 2)
            self.assertEqual(raw["beatsPerBar"], counts)
            self.assertEqual(raw["downbeats"], (np.cumsum([0,*counts])*.5).tolist())
            self.assertFalse(fixture(counts,attacks=False)[0]["changes"])
        self.assertFalse(fixture([4,4,3,3,3,3,4,4])[0]["changes"])
        self.assertFalse(fixture([4,4,2,2,3,4,4])[0]["changes"])

    def test_single_missing_pulse_and_unhandled_half_time(self):
        bars=[0.,2.,4.,6.]
        raw={"beats":[0,.5,1,1.5,2,2.5,3.5,4,4.5,5,5.5,6],"downbeats":bars}
        record=analyze(6,bars,"raw",raw,raw["beats"])
        self.assertEqual(record["status"][1],"interpolated")
        self.assertEqual(at_phase(record,1.5),3)
        bars=[0.,2.,4.,8.,12.]
        times=[0,.5,1,1.5,2,2.5,3,3.5,4,5,6,7,8,9,10,11,12]
        t=analyze(12,bars,"raw",dict(beats=times,downbeats=bars),times)
        self.assertFalse(t["changes"])
        self.assertEqual(t["status"][2],"jump")
        song=attach(dict(bars=bars,sections=[]),t)
        self.assertIsNone(passage_meter(song,2,3))
        self.assertEqual(passage_meter(song,0,1),"4/4")
        self.assertAlmostEqual(grid_position(song,8),2*grid_position(song,4))
        self.assertIn((0,1),list(musical_regions(song,set())))

    def test_do_not_assume_a_sustained_three_count_is_four_or_a_chain_of_missed_beats(self):
        t,_=fixture([3]*12)
        song=attach(dict(bars=t["bars"]), t)
        self.assertTrue(song["tempoOriginal"])
        self.assertAlmostEqual(song["bpm"],120)
        self.assertIsNone(passage_meter(song,2,7))
        t,_=fixture([4]*6)
        t["status"][1:3]=["interpolated","interpolated"]
        self.assertIsNone(passage_meter({"timing":t},1,2))
        self.assertEqual(passage_meter({"timing":t},4,5),"4/4")

    def test_drift_is_different_from_fixed_offset(self):
        bars=np.arange(0,101,2).tolist()
        for scale, flagged in [(1,False),(1.025,True)]:
            beats=np.arange(.09,99,.5)*scale
            result=analyze(100,bars,"key",dict(beats=beats,downbeats=bars),beats,legacy=True)
            self.assertEqual(bool(result["drift"]),flagged)

    def test_oke_pickup_and_uncut_take_use_recorded_beats(self):
        timing = variable()
        song = dict(bars=timing["bars"], timing=timing, seconds=8.)
        source = dict(bars=[0., 2.])
        section = dict(startBar=0, endBar=1, start=-.25, end=2.)
        part = dict(startBar=1, endBar=2, pickup=-.125, stopOffset=-.2)
        pairs = [(-.25, .5, "pickup"), (1., 2., "release")]
        clipped = list(_project(source, song, part, section, pairs))
        full = list(_project(source, song, part, section, pairs, clip=False))
        np.testing.assert_allclose([p[:2] for p in clipped], [[1.875, 2.56], [3.2, 4.2]])
        np.testing.assert_allclose([p[:2] for p in full], [[1.75, 2.56], [3.2, 4.4]])

    def test_projection_and_rejection_use_local_meter(self):
        t=variable()
        song=dict(bars=t["bars"],timing=t,seconds=8.)
        self.assertEqual(passage_meter(song,2,3),"3/4")
        self.assertIsNone(passage_meter(song,1,3))
        self.assertIsNone(_best(dict(recordingMeter="3/4"), dict(recordingMeter="4/4")))
        for sec in np.arange(-.06,8.15,.017):
            self.assertAlmostEqual(at_phase(t,phase_at(t,sec)),sec)
        section=dict(startBar=0,endBar=1,start=0,end=2)
        word,=list(_project(dict(bars=[0,2]),song,dict(startBar=1,endBar=2),section,[(.5,1.,"id")]))
        self.assertAlmostEqual(word[0],2.56)
        self.assertAlmostEqual(word[1],3.2)
        with self.assertRaises(ValueError):
            analyze(8.,t["bars"],"mix",{"beats":[]},[],review=dict(bars=t["bars"],meters={"0":"0/0"}))

    def test_even_spacing_only_overrides_the_reviewed_interior_beats(self):
        # A steady outro with a plausible but displaced beat sequence. Both
        # measures still pass the detector's beat-count and timing checks.
        period = 60 / 87
        bars = [i * 4 * period for i in range(3)]
        detected = [i * period + (0, .081, .052, .082)[i % 4] for i in range(9)]
        review = dict(bars=bars, meters={"0":"4/4", "1":"4/4"})
        def measured(**options):
            return analyze(bars[-1], bars, "mix", {"beats":detected}, detected,
                           legacy=True, review=dict(review, **options))

        self.assertEqual(measured()["pulses"], detected)
        t = measured(evenBars=[1])
        self.assertEqual(t["pulses"][:5], detected[:5])
        np.testing.assert_allclose(t["pulses"][4:], np.arange(4, 9) * period)
        song = attach(dict(bars=bars, seconds=bars[-1]), t)
        np.testing.assert_allclose(song["eighths"][8:], np.arange(8, 17) * period / 2)
        section = dict(startBar=0, endBar=1, start=0, end=2)
        word, = _project(dict(bars=[0,2]), song, dict(startBar=1, endBar=2), section,
                         [(.5, 1.5, "word")])
        np.testing.assert_allclose(word[:2], [5 * period, 7 * period])
        for invalid in ([True], ["1"], [0], [2], "1", None):
            with self.subTest(evenBars=invalid), self.assertRaisesRegex(ValueError, "reviewed meter"):
                measured(evenBars=invalid, meters={"1":"4/4"})

    def test_review_preview_conflict_undo_and_meter_are_scoped_to_the_recording(self):
        from timing_review import Library, revision
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            zone=root/"tracks/midi-zone"
            key="playlist-test"
            folder=FinishedRecordings.for_zone(zone).folder(key)
            _,obs=fixture([4,4,2,2,4,4])
            obs["beats"][1] = .54
            t = analyze(10., obs["downbeats"], "test", obs, obs["beats"])
            self.assertEqual(t["pulses"][1],.54)
            t.update(seconds=10.,source="demo",offset=0,evidence=obs["beats"],detected=obs["beats"])
            data=dict(title="Example",artist="Singer",bpm=120,rows=[],downbeats=obs["downbeats"],
                      extraction=dict(detectedGrid=obs))
            for name,content in [("complete",{}),("analysis",data),("source",dict(seconds=10.,sha256="test"))]:
                publish(folder/(name+".json"),content)
            path=timing_path(zone,key)
            publish(path,t)
            original=path.read_bytes()
            library=Library(root)
            entry,=library.catalog()
            self.assertFalse(entry["unavailable"])
            self.assertEqual(entry["safe"],5)
            publish(path,dict(t,status=["count"]*5))
            blocked,=library.catalog()
            self.assertTrue(blocked["unavailable"])
            self.assertEqual(blocked["safe"],0)
            publish(path,t)
            edit=dict(revision=revision(original),
                      review=dict(bars=t["accepted"],meters={"0":"4/4","2":"3/4"},evenBars=[0]))
            preview=library.update(key,dict(edit,preview=True))
            self.assertEqual(path.read_bytes(),original)
            self.assertEqual(preview["meter"][2],"3/4")
            self.assertEqual(preview["pulses"][1],.5)
            result=library.update(key,edit)
            self.assertEqual(result["status"][2],"verified")
            self.assertEqual(result["pulses"][1],.5)
            self.assertEqual(result["detected"],t["detected"])
            self.assertEqual(json.loads(path.read_bytes())["review"]["evenBars"],[0])
            with self.assertRaisesRegex(ValueError,"revision"):
                library.update(key,edit)
            restored=library.update(key,dict(undo=True,revision=result["revision"]))
            self.assertEqual(restored["meter"],t["meter"])
            self.assertEqual(restored["bars"],t["bars"])
            self.assertEqual(restored["pulses"],t["pulses"])

    def test_rank_a_stable_passage_and_resume_after_an_uncertain_bar(self):
        from song_builder_rhythm_test import make_song
        from song_builder_rhythm import rank_donors, donor_profile, vocal_attack_pattern
        from song_builder_match import donor_draft
        lead=make_song("lead",[0,1,2,3],bars=6,target=True,real_grid=list(range(0,13,2)))
        donor=make_song("hook",[0,1,2,3],bars=1,real_grid=[0.,2.])
        lead["revision"]=donor["revision"]="v1"
        lead["timing"],_=fixture([4]*6)
        lead["timing"]["status"][2]="jump"
        profile=donor_profile(donor)
        best=rank_donors(lead,[profile])[0]
        self.assertEqual((best["measuredStartBar"],best["measuredEndBar"]),(3,6))
        self.assertFalse(rank_donors(lead,[profile],first_bar=1,end_bar=4))
        draft=donor_draft(lead,donor,best)
        self.assertEqual([(p["startBar"],p["endBar"]) for p in draft["parts"]],[(0,2),(3,6)])
        timing,_=fixture([4])
        timing["pulses"][1]=.55
        donor["timing"]=timing
        pattern=vocal_attack_pattern(donor,donor["sections"][0],donor["voices"][0])
        self.assertAlmostEqual(pattern["streams"][0][1][0],.5/.55/4)

    def test_new_revision_rebuilds_sections_and_keeps_previous_clock(self):
        with tempfile.TemporaryDirectory() as tmp:
            zone=Path(tmp)/"tracks/midi-zone"
            lib=FinishedRecordings.for_zone(zone)
            key="playlist-test"
            path=lib.folder(key)
            path.mkdir(parents=True)
            t,obs=fixture([4,4,2,2,4,4])
            data=dict(bpm=120,title="Example",rows=[[["word"],[[4600,4800]]]],
                      downbeats=obs["downbeats"],extraction=dict(detectedGrid=obs))
            for name,content in [("complete",{}),("analysis",data),("source",dict(seconds=10.,sha256="test"))]:
                publish(path/(name+".json"),content)
            old=lib.sections(key,lib.stamp(key))
            frozen=json.dumps(old)
            publish(timing_path(zone,key),t)
            new=lib.recording_cut(key)[1]
            self.assertEqual(new["bars"],[0,2,4,6,8,10])
            self.assertEqual(json.dumps(old),frozen)
            self.assertEqual(old["bars"],obs["downbeats"])
            self.assertIsNone(read_timing(timing_path(zone,key),10.,obs["downbeats"],"changed"))
            self.assertEqual(json.loads((path/"analysis.json").read_bytes()),data)


class OkeTiming(unittest.TestCase):
    def test_downbeat_default_keeps_the_whole_pickup_and_cue_on_each_pass(self):
        import oke
        import song_builder_audio as audio
        text = ('B loops "a b" in Donor every 1 bar\n  carrier pad\n  fit off\n'
                'A leads Song.full\n  meter = recorded\n  tempo = original')
        _,_,(loop,),settings = oke.parse(text)
        self.assertEqual(loop.align,"downbeat")
        self.assertEqual(settings,dict(meter="recorded",tempoOriginal=True))
        source=dict(bars=[0.,2.,4.,6.],_stems={"guide":"unused"},
                    leadWords=[dict(text="a",start=1.87,end=2.),dict(text="b",start=3.,end=3.1)])
        for step in (1.6,2.,2.4):
            grid=[0.,2.,4.,6.,6.+step,6.+2*step]
            lead=dict(bars=grid, seconds=grid[-1])
            _,lane=next(oke.aligned_sections(source,oke.phrase(source,loop),loop,lead))
            source["sections"]=[lane]
            part=dict(mic=1,sourceSong="x",section=lane["id"],startBar=1,endBar=5,repeat=True)
            cues=[a for a,_,word in audio._project(source,lead,part,lane,
                  [(a,b,w) for w,a,b in lane["words"]]) if word=="b"]
            entrances=[t[3] for t in audio.recorded_phrases(lead,{"x":source},[part],1)]
            np.testing.assert_allclose(entrances,np.array(grid[1:-1])-.13)
            np.testing.assert_allclose(cues,np.array(entrances)+1.13)
        first=oke.parse(text.replace("fit off","align first word\n  fit off"))[2][0]
        _,lane=next(oke.aligned_sections(source,oke.phrase(source,first),first,lead))
        self.assertEqual(lane["clips"][0]["pickup"],0.)

    def test_fitted_first_word_follows_the_single_recorded_clip(self):
        import oke
        from song_builder_audio import recorded_phrases
        source=dict(bars=[0.,2.,4.], _stems={"guide":"unused"},
                    leadWords=[dict(text="a",start=0.,end=.1),dict(text="b",start=2.,end=4.)])
        lead=dict(bars=[0.,1.6,4.],seconds=4.)
        loop=oke.Loop(1,"a b","Donor",2,align=())
        _,lane=next(oke.aligned_sections(source,oke.phrase(source,loop),loop,lead))
        source["sections"]=[lane]
        p=dict(mic=1,sourceSong="x",section=lane["id"],startBar=0,endBar=2,repeat=True)
        take,=recorded_phrases(lead,{"x":source},[p],1)
        cue,=list(_project(source,lead,p,lane,[(2.,4.,"b")]))
        self.assertEqual(cue[0],(take[3]+take[4])/2)

    def test_accent_uses_the_measured_beat_and_meter_changes_need_consent(self):
        import oke
        from collections import defaultdict
        from song_builder_audio import turn_beat
        t=variable()
        song=dict(title="Lead",bars=t["bars"],timing=t,seconds=8.)
        self.assertAlmostEqual(turn_beat(song,1,1),2.56)
        self.assertAlmostEqual(turn_beat(song,2,3),6.2)
        self.assertAlmostEqual(turn_beat(song,3,5),7.7)
        loop=oke.Loop(1,"a","Test",1)
        donor=dict(title="Test",bars=[0,2])
        section=dict(startBar=0,endBar=1)
        with self.assertRaisesRegex(ValueError,"allow cross meter"):
            oke.check_timing(song,donor,section,loop,[(2,3)],defaultdict(set))
        loop.cross_meter=True
        oke.check_timing(song,donor,section,loop,[(2,3)],defaultdict(set))


class NativeClock(unittest.TestCase):
    def test_section_with_an_opening_pickup_repeats_on_the_bar_before_and_after_export(self):
        import wave
        from backing_loops import Loop
        from desk_audio import DeskAudio, FP
        from desk_catalog import DeskCatalog

        rate = 48000
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = root/"backing.wav"
        bed = np.zeros((5*rate, 2), dtype="i2")
        guide = np.zeros_like(bed)
        # The recording starts halfway through a bar. A pickup on the
        # right must precede the first recorded downbeat on the left.
        guide[rate//2:rate//2+4800, 1] = 5000
        bed[rate:rate+4800, 0] = 5000
        with wave.open(str(path), "wb") as out:
            out.setparams((2, 2, rate, 0, "NONE", ""))
            out.writeframes(bed.tobytes())
        song = dict(id="new", track="new", start=0., end=5., loop=False, bpm=120.,
                    downbeats=[1.,3.,5.], carrierBacking=path, loopScheme="song-sections-v1",
                    rows={"lead": [(["Up"], [[500,600]])]},
                    lyricRegions=[dict(kind="chorus", startMs=500, endMs=2600)])
        for published, tempo in [(False, 120.), (True, 150.)]:
            if published:
                cut = dict(start=0., seconds=5., opening=1., versions=[],
                           sections=[dict(label="Chorus 1", start=0., end=3.)])
                publish(root/"desk-library.json", {"new": {"full": cut}})
            choices = {"full": Loop("Full", "new")}
            DeskCatalog(root).bind({"new": song}, {"new": choices})
            self.assertEqual(choices["full"].begin, -1.)
            region = choices["section/-1000-3000"].region(song, 5.)
            clock = ClipClock(region)
            self.assertEqual(clock.bar(400), 200)
            audio = DeskAudio()
            self.addCleanup(audio.close)
            self.assertTrue(audio.prepare_track(bed.ravel(), guide.ravel(), region))
            audio.call("stage_clock", *audio.clock_args(clock))
            self.assertTrue(audio.call("launch_at", -1, 0))
            audio.call("tempo", tempo)
            audio.call("transport", 2, 1)
            audio.call("transport", 0, 1)
            for lap in range(2):
                frames = round(4 * rate * 120 / tempo)
                left, right = np.zeros((2, frames), dtype="f4")
                audio.call("render", None, left.ctypes.data_as(FP), right.ctypes.data_as(FP), frames)
                for signal, onset in [(right, 1.5), (left, 2.)]:
                    hit = np.flatnonzero(np.abs(signal) > .02)[0]
                    self.assertAlmostEqual(hit / rate, onset * 120 / tempo, delta=.025)
                self.assertAlmostEqual(audio.call("clock")/rate, (lap+1)*4, delta=1/rate)

    def test_measured_pulse_variable_meter_and_original_speed(self):
        from desk_audio import DeskAudio, FP
        audio=DeskAudio()
        t=variable()
        for original in (False,True):
            r=attach(dict(start=0,end=8,loop=False,track="mixed",downbeats=t["bars"]),t,original)
            self.assertTrue(audio.prepare_track(np.zeros(8*48000*2,np.int16),None,r))
            audio.call("stage_clock",*audio.clock_args(ClipClock(r)))
            self.assertTrue(audio.call("launch_at",-1,0))
            audio.call("tempo",120.)
            audio.call("transport",0,1)
            left=np.zeros(24000,dtype="f4")
            right=left.copy()
            for i,expected in enumerate([.5,1,1.5,2,2.56,3.2,3.8,4.4,5,5.6,6.2,6.8,7.4],1):
                audio.call("render",None,left.ctypes.data_as(FP),right.ctypes.data_as(FP),len(left))
                source=audio.call("clock")/48000
                if original:
                    expected=i*60/r["bpm"]
                self.assertAlmostEqual(source,expected,delta=1/48000)
                self.assertAlmostEqual(ClipClock(r).bar(source),i/4,delta=.00003)
            audio.call("collect")


if __name__ == "__main__":
    unittest.main()
