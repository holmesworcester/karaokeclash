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
    draft = dict(song=song['id'], parts=[], name='Club rehearsal', arrangement='score', final=True)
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

    def render(self,lane,enabled,seconds=2):
        d=self.desk
        for i in range(4):
            d.audio.call('live',i,i==lane and enabled)
        d.audio.call('transport',1,0)
        d.audio.call('transport',0,1)
        rate=48000
        sig=np.zeros(round(rate*seconds),'f4')
        t=np.arange(len(sig))/rate
        sig[:]=(.35*np.sin(2*np.pi*190*t)+.12*np.sin(2*np.pi*570*t))*(t<.30)
        inputs=(FP*4)()
        inputs[lane]=sig.ctypes.data_as(FP)
        out=np.empty(len(sig),'f4'); right=np.empty_like(out)
        d.audio.call('render',inputs,out.ctypes.data_as(FP),right.ctypes.data_as(FP),len(sig))
        d.audio.call('transport',0,0)
        return out

    def test_saved_lead_mode_drives_live_audio_and_reloads_after_a_desk_override(self):
        from test_backing_harmonies import RATE, hz, pitch, vowel
        sources = self.store.sources(self.version["id"])
        sources["fixture"]["backingHarmonyMs"] = [[0, 1000, [4]], [1000, 2000, [7]]]
        sources["fixture"]["detectedKeys"] = [dict(startMs=0, endMs=4000, key="C major")]
        # Save the same song twice with different performance defaults.
        off = self.store.save(dict(self.version, vocalMode="off"), sources)
        self.version = self.store.save(dict(self.version, vocalMode="autoharmony"), sources)
        self.choose()
        desk = self.desk
        desk.mic_setup.present()
        desk.rack_picker.set_active(3)
        control = desk.midi_map.maps.controls["mic.4.vocal_mode"].w
        self.assertTrue(control.get_mapped())
        self.assertEqual(control.get_active_id(), "autoharmony")
        mic = vowel(np.full(2 * RATE, 60.29))
        inputs = (FP * 4)()
        inputs[3] = mic.ctypes.data_as(FP)
        def render(stereo=False):
            desk.audio.call("backing_enabled", False)
            desk.audio.call("live", 3, True)
            desk.audio.call("transport", 1, 0)
            desk.audio.call("transport", 0, 1)
            out = np.zeros((2, len(mic)), "f4")
            desk.audio.call("render", inputs, *(x.ctypes.data_as(FP) for x in out), len(mic))
            desk.audio.call("transport", 0, 0)
            return out if stereo else out.mean(axis=0)
        def level(block, note):
            spectrum = abs(np.fft.rfft(block * np.hanning(len(block))))
            return max(spectrum[abs(np.fft.rfftfreq(len(block), 1 / RATE) - hz(note)) < 4])
        harmony = render()
        targets = desk.midi_map.maps.controls
        targets["mic.4.harmony_mix"].w.clicked()
        pan = targets["mic.4.harmony_pan"].w
        level_db = targets["mic.4.harmony_level_db"].w
        self.assertTrue(pan.get_mapped())
        pan.set_value(-100)
        left, right = render(stereo=True)
        section = slice(RATE//2, 3*RATE//4)
        self.assertGreater(level(left[section], 64), 15 * level(right[section], 64))
        level_db.set_value(-60)
        muted, _ = render(stereo=True)
        self.assertLess(level(muted[section], 64), .05 * level(left[section], 64))
        self.assertAlmostEqual(pitch(muted[section]), 60, delta=.07)
        pan.set_value(0)
        level_db.set_value(0)
        desk.harmony_mixes[3].popdown()
        control.set_active_id("autotune")
        self.assertEqual(desk.vocal_modes[3].get_active_id(), "autotune")
        tuned = render()
        for start, note in ((RATE // 2, 64), (3 * RATE // 2, 67)):
            window = slice(start, start + RATE // 3)
            self.assertGreater(level(harmony[window], note), 15 * level(tuned[window], note))
            self.assertAlmostEqual(pitch(tuned[window]), 60, delta=.07)
        desk.vocal_modes[3].set_active_id("off")
        self.assertEqual(control.get_active_id(), "off")
        self.assertAlmostEqual(pitch(render()[-RATE // 2:]), 60.29, delta=.07)
        self.assertEqual(self.store.read(self.version["id"])["vocalMode"], "autoharmony")
        for version in (self.version, off):
            desk.load_built_version(version["id"], playlist=True)
            self.wait_for(lambda: desk.preparing_version is None)
            self.assertEqual(control.get_active_id(), version["vocalMode"])

    def test_two_singers_render_independent_harmony_charts_and_controls(self):
        from test_backing_harmonies import RATE, hz, vowel
        desk = self.desk
        sources = self.store.sources(self.version["id"])
        song = sources["fixture"]
        song["detectedKeys"] = [dict(startMs=0, endMs=4000, key="C major", source="provided")]
        song["leadWords"] = [dict(text="Together", start=0., end=2., mic=0, line=0)]
        song["backingHarmonyMs"] = [[0, 2000, [4]]]
        song["otherLeads"] = [dict(words=[dict(song["leadWords"][0], text="Answer")],
                                   backingHarmonyMs=[[0, 2000, [-4]]])]
        self.version = self.store.save(dict(self.version, leadLayout="duet", keyChanges=[],
                                            vocalMode="autoharmony", vocalEngine="rubberband"), sources)
        for lane, mode in enumerate(("off", "autotune", "autotune", "off")):
            desk.vocal_modes[lane].set_active_id(mode)
        self.choose()
        def modes():
            return [widget.get_active_id() for widget in desk.vocal_modes]
        self.assertEqual(modes(), ["off", "autotune", "autoharmony", "autoharmony"])
        self.assertEqual([w.get_active_id() for w in desk.vocal_engines],
                         ["tunelet", "tunelet", "rubberband", "rubberband"])
        for mic, pan in ((4, -100), (3, 100)):
            desk.midi_map.maps.controls[f"mic.{mic}.harmony_pan"].w.set_value(pan)

        inputs = (FP * 4)()
        voices = [vowel(np.full(2 * RATE, note)) for note in (60., 69.)]
        for lane, voice in zip((3, 2), voices):
            inputs[lane] = voice.ctypes.data_as(FP)
            desk.audio.call("live", lane, True)
        def measure():
            desk.audio.call("backing_enabled", False)
            desk.audio.call("transport", 1, 0)
            desk.audio.call("transport", 0, 1)
            out = np.zeros((2, 2 * RATE), "f4")
            desk.audio.call("render", inputs, *(x.ctypes.data_as(FP) for x in out), out.shape[1])
            desk.audio.call("transport", 0, 0)
            section = out[:, RATE:3 * RATE // 2]
            spectrum = abs(np.fft.rfft(section * np.hanning(section.shape[1])))
            freq = np.fft.rfftfreq(section.shape[1], 1 / RATE)
            return np.array([spectrum[:, abs(freq - hz(note)) < 4].max(axis=1) for note in (64, 65)])
        both = measure()
        self.assertGreater(both[0, 0], 15 * both[0, 1])
        self.assertGreater(both[1, 1], 15 * both[1, 0])
        self.assertGreater(min(both[0, 0], both[1, 1]), 5.)
        for lane, muted, active in ((3, 0, 1), (2, 1, 0)):
            desk.vocal_modes[lane].set_active_id("autotune")
            levels = measure()
            self.assertLess(levels[muted, muted], both[muted, muted] * .04)
            self.assertAlmostEqual(levels[active, active] / both[active, active], 1., delta=.12)
            desk.vocal_modes[lane].set_active_id("autoharmony")
        desk.restore_builder_mix()
        self.assertEqual(modes(), ["off", "autotune", "autotune", "off"])
        self.assertEqual([w.get_active_id() for w in desk.vocal_engines], ["tunelet"] * 4)

    def test_a_spare_dry_mic_can_double_the_lead_in_a_shared_arrangement(self):
        from test_backing_harmonies import RATE, hz, vowel
        sources = self.store.sources(self.version["id"])
        sources["fixture"]["backingHarmonyMs"] = [[0, 2000, [4]]]
        sources["fixture"]["detectedKeys"] = [dict(startMs=0, endMs=4000, key="C major")]
        self.version = self.store.save(dict(self.version, parts=[], keyChanges=[]), sources)
        self.choose()
        desk = self.desk
        lane = 1
        mic = vowel(np.full(RATE, 60.))
        inputs = (FP * 4)()
        inputs[lane] = mic.ctypes.data_as(FP)
        def render():
            desk.audio.call("backing_enabled", False)
            desk.audio.call("live", lane, True)
            desk.audio.call("transport", 1, 0)
            desk.audio.call("transport", 0, 1)
            left, right = np.zeros((2, RATE), "f4")
            desk.audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), RATE)
            desk.audio.call("transport", 0, 0)
            return left[RATE // 2:]
        self.assertLess(np.max(abs(render())), .0001)
        desk.preset_controls[lane].set_control("voice", 0)
        self.assertEqual(desk.strips[lane]["voice"], 0)
        def harmony():
            output = render()
            spectrum = abs(np.fft.rfft(output * np.hanning(len(output))))
            return spectrum[abs(np.fft.rfftfreq(len(output), 1 / RATE) - hz(64)) < 4].max()
        generated = harmony()
        self.assertGreater(generated, 5.)
        desk.vocal_modes[lane].set_active_id("autotune")
        self.assertLess(harmony(), .04 * generated)

    def test_duet_without_a_second_sheet_shares_chart_but_an_uncharted_answer_stays_dry(self):
        from song_builder_desk import prepare_version
        sources = self.store.sources(self.version["id"])
        lead = sources["fixture"]
        lead["leadWords"] = [dict(text="Together", start=.1, end=.8, mic=0, line=0)]
        lead["backingHarmonyMs"] = [[100, 800, [7]]]
        for sheets, expected in (([], lead["backingHarmonyMs"]),
                                 ([dict(words=[dict(lead["leadWords"][0], text="Answer")])], [])):
            lead["otherLeads"] = sheets
            version = self.store.save(dict(self.version, leadLayout="duet"), sources)
            songs = prepare_version(database_path(), version["id"])
            tracks = {song["builderMic"]: song for song in songs.values()}
            self.assertEqual(tracks[3]["backingHarmonyMs"], expected)
            self.assertEqual(tracks[4]["backingHarmonyMs"], lead["backingHarmonyMs"])
            self.assertFalse(tracks[1]["backingHarmonyMs"])
            self.assertEqual(tracks[3]["rows"]["lead"][0][0], ["Answer" if sheets else "Together"])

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
        self.version = self.store.save(dict(self.version, leadLayout="trio", keyTimeline=timeline), sources)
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
        self.assertEqual(track["keyChanges"], timeline)
        d.audio.call("backing_enabled", False)
        backing = self.render(0, True)
        lead_audio = self.render(3, True)
        self.assertGreater(np.max(abs(lead_audio[:1920])), .02)
        self.assertLess(np.max(abs(backing[:1920])), .001)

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
