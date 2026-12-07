"""Open a saved web version through the GTK desk and render three physical mic inputs offline."""
import ctypes as C
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import wave

from gi.repository import GLib
import numpy as np

from audio import FP
from desk import Desk, Gtk
from desk_audio import DeskAudio
from song_builder_store import VersionStore, database_path


def database():
    path = database_path()
    store = VersionStore(path)
    rate = 24000
    axis = np.arange(4*rate)/rate
    stems = {}
    for role, signal in [('drums', (.5-.5*np.cos(2*np.pi*80*axis))*(axis%.5<.02)),
                         ('guide', np.sin(2*np.pi*450*axis)*(axis>3.25))]:
        dest = path.parent / (role+'.wav')
        with wave.open(str(dest),'wb') as f:
            f.setparams((1,2,rate,0,'NONE',''))
            f.writeframes((3500*signal).astype('<i2').tobytes())
        stems[role]=str(dest)
    song = dict(id='fixture',title='Library master',artist='Test',arrangement='score',seconds=4.,
                bars=[0.,2.,4.], _stems=stems, sections=[], parts=[], voices=[])
    song['detectedKeys'] = [dict(startMs=0,endMs=2000,key='E major',source='detected'),
                            dict(startMs=2000,endMs=4000,key='Ab major',source='detected')]
    draft = dict(song=song['id'], parts=[],keyChanges=[dict(startMs=2000,endMs=2500,key='E major')], name='Club rehearsal', arrangement='score', final=True)
    for i,(text, pitch) in enumerate([('Wait here',48),('I am going',62),('Goodbye',71)]):
        s = dict(id=str(i),startBar=0,endBar=1,start=0.,end=2.,
                 words=[[w,.06+j*.07,.115+j*.07] for j,w in enumerate(text.split())])
        song['sections'].append(s)
        song['voices'].append(dict(id=str(i),notes=[[.05,.22,72,100],[.64,.82,75,110]]))
        song['parts'].append(dict(id=str(i),notes=[[0.,.6,pitch,110],[.6,2,pitch+4,110]]))
        draft['parts'].append(dict(mic=i+1,startBar=0,endBar=1,sourceSong='fixture',
                                   section=str(i),voice=str(i),instruments=[str(i)],mode='gated',
                                   glideMs=100,delay=dict(beats=1,decay=.5,resetBar=1) if i==0 else {}))
    song['parts'].append(dict(song['parts'][0],id='in unison'))
    draft['parts'][0]['instruments'].append('in unison')
    return store,store.save(draft,{song['id']:song})


class BuiltDesk(unittest.TestCase):
    def setUp(self):
        work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, KARAOKE_SONG_BUILDER_DB=str(work / "builder.sqlite3")))
        self.enterContext(patch("desk.STATE", work / "state.json"))
        self.store,self.version=database()
        with patch('desk.catalog',return_value={}), patch.object(DeskAudio,'resources'):
            self.desk=Desk()
        self.addCleanup(self.desk.close)

    def choose(self):
        q = self.desk.playlist
        self.assertIn("fixture", self.desk.library.items)
        q.enqueue("fixture")
        self.desk.versions.show_song("fixture", q.entries[-1])
        self.wait_for(lambda: any(row[0] == self.version["id"] for row in self.desk.versions.store))
        it = next(row.iter for row in self.desk.versions.store if row[0] == self.version["id"])
        self.desk.versions.rows.get_selection().select_iter(it)
        q.activate(q.entries[-1]["id"], False)
        self.wait_for(lambda: self.desk.ready)

    def wait_for(self, condition):
        end=time.monotonic()+10
        ctx=GLib.MainContext.default()
        while not condition() and time.monotonic()<end:
            while ctx.pending():
                ctx.iteration(False)
            time.sleep(.015)
        self.assertTrue(condition(),self.desk.info)

    def render(self,lane,enabled,seconds=2,*,recording=None,playing=True):
        d=self.desk
        for i in range(4):
            d.audio.call('live',i,i==lane and enabled)
        d.audio.call('transport',1,0)
        d.audio.call('transport',0,int(playing))
        rate=48000
        sig=np.zeros(round(rate*seconds),'f4')
        t=np.arange(len(sig))/rate
        sig[:]=(.35*np.sin(2*np.pi*190*t)+.12*np.sin(2*np.pi*570*t))*(t<.30)
        if recording is not None:
            sig = recording
        inputs=(FP*4)()
        inputs[lane]=sig.ctypes.data_as(FP)
        out=np.empty(len(sig),'f4'); right=np.empty_like(out)
        d.audio.call('render',inputs,out.ctypes.data_as(FP),right.ctypes.data_as(FP),len(sig))
        d.audio.call('transport',0,0)
        return out

    def test_saved_version_to_three_native_mics_and_song_clock(self):
        d=self.desk
        for k,v in [('pulse.enabled',True),('delay.enabled',True),('reverb',25)]:
            d.preset_controls[0].set_control(k,v)
        self.choose()
        self.assertFalse(d.strips[0]['delay'] or d.strips[0]['pulse'] or d.strips[0]['reverb'])
        keys=[s['lyrics'] for s in d.strips[:3]]
        self.assertEqual(len(set(keys)),3)
        self.assertEqual([d.stage.panes[i].song_for(d.backing,None)['rows']['lead'][0][0][0]
                          for i in range(3)],['Wait','I','Goodbye'])
        for i,key in enumerate(keys):
            self.assertEqual(d.strips[i]['voice'],1)
            out=np.empty((4 if i==0 else 2,6),'i4')
            count=d.audio.call('export_notes',key.encode(),0,out.ctypes.data_as(C.POINTER(C.c_int)),len(out))
            self.assertEqual(count,len(out))
            self.assertEqual(sorted(set(out[:,0])),[50,640])
            self.assertEqual(sorted(set(out[:,2])),[[48,52],[62,66],[71,75]][i])
        data=d.songs[keys[0]]
        self.assertEqual(data['downbeats'],[0,2,4])
        with wave.open(str(data['bed'])) as f:
            mix=np.frombuffer(f.readframes(f.getnframes()),'<i2').reshape(-1,2)
            self.assertGreater(np.max(abs(mix[23990:24100])),1000)
            self.assertGreater(np.max(abs(mix[85000:85100])),1000)
        # Simulate physical inputs through the native callback with the saved backing muted.
        d.audio.call('backing_enabled',False)
        self.assertLess(np.max(abs(self.render(0,False))),1e-6)
        for i in range(3):
            out=self.render(i,True)
            energy=lambda a,b: np.max(abs(out[round(a*48000):round(b*48000)]))
            self.assertGreater(energy(.08,.19),.002)
            self.assertLess(energy(.31,.49),.0002)
            if i==0:
                self.assertGreater(energy(.57,.64),.001) # earlier singer repeats after mic silence
            else:
                self.assertLess(energy(.54,.62),.0002)
        # New saves are visible in the picker without changing the loaded version.
        latest = self.store.save(dict(self.version,name='New revision'),self.store.sources(self.version['id']))
        d.library.search.set_text("New revision")
        self.wait_for(lambda: d.library.items["fixture"].get_child_visible() and
                      any(row[0] == latest["id"] for row in d.versions.store))
        self.assertEqual(d.versions.title.get_text(), "Library master")
        self.assertEqual(d.playlist.current["version"], self.version["id"])
        self.assertEqual([s['lyrics'] for s in d.strips[:3]],keys)

    def test_trio_plays_the_builder_lead_sheets_and_only_the_remaining_backing_part(self):
        sources = self.store.sources(self.version["id"])
        lead = sources["fixture"]
        word = dict(text="Main",start=.1,end=.8,mic=0,line=0)
        lead["leadWords"] = [word]
        lead["otherLeads"] = [dict(words=[dict(word, text=name)]) for name in ("Answer", "Together")]
        timeline = [dict(startMs=0, endMs=2000, key="D major"),
                    dict(startMs=2000, endMs=4000, key="G minor")]
        lead["detectedKeys"] = [dict(row, source="detected") for row in timeline]
        self.version = self.store.save(dict(self.version, leadLayout="trio", keyChanges=[]), sources)
        self.choose()
        d = self.desk
        d.show_stage()
        for lane, text in [(1,"Together"), (2,"Answer"), (3,"Main")]:
            track = d.stage.panes[lane].song_for(d.backing, None)
            self.assertEqual(track["rows"]["lead"][0][0], [text])
            self.assertEqual(track["builderNotes"], [])
            self.assertEqual(d.strips[lane]["voice"], 0)
        track = d.stage.panes[0].song_for(d.backing, None)
        self.assertTrue(track["builderNotes"])
        self.assertEqual(track["keyTimeline"], lead["detectedKeys"])
        d.audio.call("backing_enabled", False)
        backing = self.render(0, True)
        lead_audio = self.render(3, True)
        self.assertGreater(np.max(abs(lead_audio[:1920])), .02)
        self.assertLess(np.max(abs(backing[:1920])), .001)

    def test_duet_puts_the_saved_singers_in_separate_audience_panes(self):
        sources = self.store.sources(self.version["id"])
        lead = sources[self.version["song"]]
        word = dict(text="Together",start=.1,end=.8,mic=0,line=0)
        lead["leadWords"] = [word]
        lead["otherLeads"] = [dict(label="Second singer",words=[dict(word,text="Answer")])]
        self.version = self.store.save(dict(self.version,leadLayout="duet"),sources)
        self.choose()
        d = self.desk
        for lane, text in [(2,"Answer"),(3,"Together")]:
            track = d.stage.panes[lane].song_for(d.backing,None)
            self.assertEqual(track["rows"]["lead"][0][0],[text])
            self.assertEqual(track["builderNotes"],[])
            self.assertEqual(d.strips[lane]["voice"],0)

    def test_performance_reads_the_frozen_musical_key_at_a_seek(self):
        from library import scale_mask
        self.choose()
        d = self.desk
        self.assertFalse(hasattr(d, 'key_editor_button'))
        d.strips[0]['anchor'] = 'autotune'
        d.configure()
        for when, expected in [(2.25,'E major'), (2.5,'Ab major'), (1.5,'E major')]:
            d.audio.call('transport', 1, round(when*48000))
            d.tick()
            self.assertEqual(d.pitch_mask(0), scale_mask(expected))
        self.assertEqual(d.songs[d.strips[0]['lyrics']]['keyTimeline'], self.version['keyTimeline'])

    def test_live_preset_follows_an_ordinary_catalog_score(self):
        from audio import PARAMS
        from song_voice_presets import VOICE_IDS
        d = self.desk
        score = b"two catalog notes"
        d.audio.call("note", score, 0., .4, 57)
        d.audio.call("note", score, .4, .8, 64)
        d.audio.call("score", score, 0., None, 0)
        values = (C.c_float * len(PARAMS))(*(p[3] for p in PARAMS))
        d.audio.call("config", 0, VOICE_IDS["fragments-of-time"], score, 0, 0, values)
        t = np.arange(38400) / 48000
        vowel = (.2*np.sin(2*np.pi*180*t) + .08*np.sin(2*np.pi*540*t)).astype("f4")
        out = self.render(0, True, recording=vowel, playing=False)
        from scipy.signal import periodogram
        for offset, pitch in [(5000,220.), (25000,329.63)]:
            hz, power = periodogram(out[offset:offset+9000], 48000, nfft=32768)
            # The mouth can emphasize an upper harmonic. Compare the energy of
            # each candidate fundamental below its second harmonic.
            def level(f):
                return power[(hz>f-5) & (hz<f+5)].sum()
            self.assertGreater(level(pitch), 4*level(329.63 if pitch==220. else 220.))

    def test_live_picker_routes_recorded_voice_to_each_mic_and_keeps_the_saved_take(self):
        from subprocess import check_output
        from song_voice_presets import SOUNDS, VOICE_IDS
        from test_voice_state import choose

        d = self.desk
        # The rehearsal voice ships in the release runtime. Feed its samples to
        # the capture inputs and collect the native stereo mix without JACK.
        guide = Path(os.environ["KARAOKE_RUNTIME"]) / "assets/voice-check.flac"
        pcm = check_output(["ffmpeg", "-v", "error", "-i", str(guide), "-t", "2",
                            "-ac", "1", "-ar", "48000", "-f", "f32le", "-"])
        recording = np.frombuffer(pcm, "<f4")
        self.assertGreater(np.std(recording), .005)
        self.choose()
        d.audio.call("backing_enabled", False)
        names = ["doin-it-right", "fragments-of-time", "voice-of-energy", "hide-and-seek"]
        d.mic_setup.show_all()
        for i, name in enumerate(names):
            d.rack_picker.set_active_id(str(i))
            picker = d.cells[i][2]
            self.assertEqual(picker.get_name(), f"mic.{i+1}.voice")
            choose(picker, VOICE_IDS[name])
            self.assertEqual(picker.get_label(), SOUNDS[name].label)
        def capture(lane, playing=True):
            return self.render(lane, True, recording=recording, playing=playing)
        first, second = capture(0), capture(1)
        choose(d.cells[0][2], VOICE_IDS["voice-of-energy"])
        changed, unchanged = capture(0), capture(1)
        self.assertGreater(np.std(changed-first), .001)
        self.assertGreater(np.std(second), .001)
        np.testing.assert_allclose(second, unchanged, atol=3e-5)
        # The lead mic has no scored backing part and works even while stopped.
        self.assertGreater(np.std(capture(3, False)), .001)
        from desk import settings
        self.wait_for(lambda: not d.dirty)
        self.assertEqual([s["voice"] for s in settings()["strips"]],
                         [VOICE_IDS[k] for k in ["voice-of-energy", *names[1:]]])
        self.assertNotIn("micVoices", self.store.read(self.version["id"]))
        choose(d.cells[0][2], 1)
        self.assertEqual(d.cells[0][2].get_label(), SOUNDS["desk-clear"].label)

    def test_saved_global_reaches_physical_mics_and_releases_to_local(self):
        # Two immutable takes share the same scores and local voices.
        take=dict(self.version,globalVoice="voice-of-energy",globalVoiceOn=True,
                  micVoices={"1":"vc10"})
        take["parts"][1]["voicePreset"]="juno-poly"
        sources=self.store.sources(self.version["id"])
        def load(enabled):
            self.version=self.store.save(dict(take,globalVoiceOn=enabled),sources)
            self.desk.load_built_version(self.version["id"])
            self.wait_for(lambda: self.desk.ready and self.desk.songs.get(
                self.desk.strips[0]['lyrics'], {}).get("builderVersion") == self.version["id"])
            self.desk.audio.call("backing_enabled",False)
            self.assertEqual(self.desk.cells[0][2].get_sensitive(), not enabled)
            if enabled:
                self.desk.voice(0, -104)  # A hardware control can call a disabled picker.
                self.assertEqual(self.desk.strips[0]["voice"], 1)
            return [self.render(i,True) for i in range(3)]
        overridden,local=load(True),load(False)
        for i in range(3):
            wet=overridden[i][4000:8500]
            self.assertGreater(np.std(wet),.001)
            self.assertGreater(np.std(wet-local[i][4000:8500]),.001)
        self.assertEqual(self.store.read(take["id"])["parts"][1].get("voicePreset"),None)

    def test_dry_monitor_and_true_unison_pitch(self):
        self.choose()
        d=self.desk
        d.mix_controls[1].set_active_id('carrier')
        d.strips[0]['voice']=0
        d.configure()
        carrier=self.render(0,False)
        voiced=self.render(0,True)
        # At .25 s the carrier is gated off; a Dry mic must pass in monitor mode.
        self.assertGreater(np.max(abs(voiced[12000:13500]-carrier[12000:13500])),.04)
        self.assertLess(np.max(abs(carrier[12000:13500])),.0003)
        # Two written instruments share C3; doubling oscillator phase would produce C4 here.
        clip=carrier[round(.075*48000):round(.209*48000)]
        spectrum=abs(np.fft.rfft(clip*np.hanning(len(clip))))
        freqs=np.fft.rfftfreq(len(clip),1/48000)
        strength=lambda f: np.max(spectrum[abs(freqs-f)<8])
        self.assertGreater(strength(130.813),.05*np.max(spectrum))
        self.assertGreater(strength(130.813),10*strength(102))

    def test_bar_glide_and_delay_reset_on_the_native_clock(self):
        sources=self.store.sources(self.version['id'])
        lead=sources['fixture']
        lead['sections'][0].update(startBar=0,endBar=2,start=0,end=4)
        lead['voices'][0]['notes']=[[0,4,70,105]]
        lead['parts'][0]['notes']=[[0,2,60,110],[2,4,72,110]]
        take=dict(self.version,glideByBar={'1':{'1':500}},parts=[
            dict(self.version['parts'][0],endBar=2,instruments=['0'])])
        self.version=self.store.save(take,sources)
        self.choose()
        d=self.desk
        d.mix_controls[1].set_active_id('carrier')
        carrier=self.render(0,False,4)
        def tone_at(a,b):
            clip=carrier[round(48000*a):round(48000*b)]
            spectrum=abs(np.fft.rfft(clip*np.hanning(len(clip))))
            freq=np.fft.rfftfreq(len(clip),1/48000)
            low=(freq>215)&(freq<570)
            return freq[low][np.argmax(spectrum[low])]
        self.assertAlmostEqual(tone_at(1.65,1.95),261.6,delta=8)
        self.assertGreater(tone_at(2.21,2.30),315)
        self.assertLess(tone_at(2.21,2.30),465)
        self.assertAlmostEqual(tone_at(2.62,2.92),523.25,delta=8)
        d.audio.call('backing_enabled',False)
        wet=self.render(0,True,4)
        self.assertGreater(np.max(abs(wet[round(1.54*48000):round(1.77*48000)])),.001)
        self.assertLess(np.max(abs(wet[round(2.54*48000):round(2.77*48000)])),.0001)
        # Empty saved lanes silence the live mic even while another mic has scored notes.
        self.assertLess(np.max(abs(self.render(1,True))),.0001)

    def test_slow_load_loses_to_a_newer_operator_choice(self):
        began=threading.Event(); release=threading.Event()
        def wait_for_decoder(*args):
            began.set()
            release.wait(2)
            return {}
        with patch('song_builder_desk.prepare_version',side_effect=wait_for_decoder), patch('song_builder_desk.activate') as install:
            self.desk.load_built_version(self.version['id'])
            self.assertTrue(began.wait(2))
            self.desk.set_song_assignment(0,'anchor','natural')
            release.set()
            self.desk.pool.submit(lambda:None).result(2)
            ctx=GLib.MainContext.default()
            while ctx.pending():
                ctx.iteration(False)
            install.assert_not_called()


if __name__=='__main__':
    unittest.main()
