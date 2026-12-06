"""Check audible gates, pitches, clock mapping, FX and recorded stems."""
import json
import os
from pathlib import Path
from unittest.mock import patch
import sys
import tempfile
import unittest
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'linux-four'))
from song_builder_audio import (SAMPLE_RATE, bar_phase, bar_time, catalog, compile_draft,
                                load_song, render_phrase, render_preview, render_source_phrase)


def read(path):
    with wave.open(str(path)) as stream:
        assert stream.getframerate() == SAMPLE_RATE and stream.getnchannels() == 2
        return np.frombuffer(stream.readframes(stream.getnframes()), '<i2').reshape(-1,2) / 32768


def fixture():
    voice = dict(id='voice', label='Solo', notes=[[.4, 1., 72, 100], [1.4, 3., 76, 95]])
    sec = dict(id='v', label='Verse', startBar=0, endBar=2, start=.4, end=3.,
               words=[['am', .4, 1.], ['calling', 1.4, 3.]])
    src = dict(id='source', bars=[0., 2., 4., 6.], seconds=6., voices=[voice], sections=[sec])
    track = dict(id='keys', label='Keys', notes=[[1., 1.85, 57, 110], [2., 3., 64, 110]])
    song = dict(id='lead', bars=[0., 1., 3., 4.], seconds=4., parts=[track])
    part = dict(mic=2, startBar=1, endBar=2, sourceSong='source', section='v', voice='voice',
                instruments=['keys'], rate=2, mode='gated')
    return song, src, part


class Audio(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / 'render.wav'
        self.song, self.source, self.part = fixture()

    def render(self, parts, first=1, end=2, solo=2, **extra):
        render_preview(self.song, {'source': self.source}, dict(parts=parts, **extra), first, end, solo, self.path)
        return read(self.path).mean(axis=1)

    def segment(self, data, first, end):
        return data[round(first*SAMPLE_RATE):round(end*SAMPLE_RATE)]

    def test_long_sustained_audio_is_sample_continuous_across_buffer_boundaries(self):
        self.song.update(bars=[0, 2, 4, 6, 8, 10], seconds=10)
        self.song["parts"][0]["notes"] = [[0, 10, 64, 110]]
        self.source["voices"][0]["notes"] = [[.4,3.,72,100]]
        self.part.update(startBar=0, endBar=5, mode="hold", rate=1)
        full = self.render([self.part], first=0, end=5)
        interior = self.render([self.part], first=1, end=4)
        self.assertGreater(np.max(abs(full[4*SAMPLE_RATE:4*SAMPLE_RATE+20])), .001)
        np.testing.assert_array_equal(full[2*SAMPLE_RATE:8*SAMPLE_RATE], interior)

    def test_pitch_changes_under_held_syllable_and_gaps(self):
        output = self.render([self.part])
        self.assertEqual(len(output), 2*SAMPLE_RATE)
        self.assertEqual(0, np.max(abs(self.segment(output,.02,.18))))  # pickup on beat two survives
        self.assertEqual(0, np.max(abs(self.segment(output,.51,.69))))  # vocal rest
        self.assertEqual(0, np.max(abs(self.segment(output,.87,.99))))  # written carrier rest
        for a,b,key in [(.25,.45,57),(1.12,1.47,64)]:
            clip = self.segment(output,a,b)
            spectrum = abs(np.fft.rfft(clip*np.hanning(len(clip))))
            hz = np.fft.rfftfreq(len(clip),1/SAMPLE_RATE)
            f0 = 440*2**((key-69)/12)
            strongest = hz[np.argmax(spectrum)]
            harmonic = round(strongest/f0)
            self.assertIn(harmonic, range(1,10))
            self.assertLess(abs(strongest-harmonic*f0),5.5)
        held = self.render([dict(self.part, mode='hold')])
        for a,b in [(.52,.66),(.87,.98),(1.54,1.86)]:
            self.assertGreater(np.max(abs(self.segment(held,a,b))),.003)
        self.assertEqual(0,np.max(abs(self.segment(held,0,.18))))

    def test_mapped_words_half_time_glide_and_echo_on_measured_grid(self):
        song, src, part = self.song, self.source, self.part
        edits = {'2':{'1':180}}
        score = compile_draft(song,{'source':src},{'parts':[part], 'glideByBar':edits})
        self.assertEqual([w['text'] for w in score['words']], ['am','calling'])
        np.testing.assert_allclose([(w['start'],w['end']) for w in score['words']],[(1.2,1.5),(1.7,2.5)])
        half = dict(part, rate=.5, startBar=0, endBar=3)
        projected = compile_draft(song,{'source':src},{'parts':[half]})['words']
        np.testing.assert_allclose([w['start'] for w in projected], [.4,1.8])
        part.update(mode='hold')
        glide = self.render([part], glideByBar=edits)
        no_glide = self.render([part])
        self.assertGreater(np.mean(abs(self.segment(glide-no_glide,1.02,1.13))),.005)
        for pos in [-.5,.1,.99,1.3,2.75,3.4]:
            self.assertAlmostEqual(pos,bar_phase(song['bars'],bar_time(song['bars'],pos)))
        # Use a silent carrier gap so the second pulse is unequivocally an echo.
        song['parts'][0]['notes'] = [[1.2,1.32,57,100]]
        part.update(mode='gated', endBar=3, delay=dict(beats=1,decay=.5,resetBar=2))
        echo = self.render([part],end=3)
        direct = self.segment(echo,.215,.30)
        for at, level in [(.715,.5),(1.215,.25),(1.715,.125)]:
            tap = self.segment(echo,at,at+.085)
            self.assertAlmostEqual(np.linalg.norm(tap)/np.linalg.norm(direct),level,delta=.01)
        self.assertEqual(np.max(abs(echo[2*SAMPLE_RATE:])),0)

    def test_gapless_cannot_resurrect_a_carrier_from_before_the_chunk(self):
        self.song['parts'][0]['notes']=[[.1,.3,60,100],[2.,2.2,67,100]]
        held = self.render([dict(self.part, mode='hold')])
        self.assertEqual(np.max(abs(held[:SAMPLE_RATE])),0)
        self.assertGreater(np.max(abs(held[SAMPLE_RATE:])),.01)

    def test_sustain_extends_gated_note_without_creating_late_words(self):
        gated = self.render([self.part])
        sustained = self.render([dict(self.part,sustainMs=110)])
        self.assertEqual(np.max(abs(self.segment(gated,.53,.58))),0)
        self.assertGreater(np.max(abs(self.segment(sustained,.53,.58))),.005)
        self.assertEqual(np.max(abs(self.segment(sustained,.635,.685))),0)

    def test_original_drum_stem_cut_offset_and_guide_phrase(self):
        stem = Path(self.folder.name) / 'guide.wav'
        raw = np.zeros(8*SAMPLE_RATE,dtype='<i2')
        raw[round(2.92*SAMPLE_RATE):round(2.96*SAMPLE_RATE)] = 8000
        with wave.open(str(stem),'wb') as f:
            f.setparams((1,2,SAMPLE_RATE,0,'NONE','not compressed'));f.writeframes(raw.tobytes())
        self.song.update(cutStart=1.75, _stems={'drums':str(stem),'guide':str(stem)})
        blank = self.render([], solo=None)
        active = np.flatnonzero(abs(blank) > .01)
        self.assertAlmostEqual(active[0]/SAMPLE_RATE,.17,places=3)
        self.assertAlmostEqual(active[-1]/SAMPLE_RATE,.21,places=3)
        self.assertEqual(np.max(abs(self.render([], solo=1))),0)
        self.source.update(cutStart=1., _stems={'guide':str(stem)})
        self.source['voices'][0]['sourceAudioLabel']='Recorded guide'
        render_source_phrase(self.source,'v','voice',self.path)
        guide = read(self.path)
        self.assertAlmostEqual(np.flatnonzero(abs(guide[:,0])>.01)[0]/SAMPLE_RATE,1.52,places=3)
        render_phrase(self.source,'v','voice',self.path)
        phrase = read(self.path)
        self.assertEqual(len(phrase),round((3.-.4)*SAMPLE_RATE))
        self.assertGreater(np.max(abs(phrase)),.01)
        self.assertEqual(np.max(abs(self.segment(phrase,.7,.94))),0)

    def test_late_bar_preview_retains_echo_from_previous_bar(self):
        self.part.update(startBar=0, endBar=3, delay={'beats':.5, 'decay':.98})
        self.song['parts'][0]['notes']=[[.10,.18,64,100]]
        whole = self.render([self.part],first=0,end=3)
        tail = self.render([self.part],first=2,end=3)
        self.assertGreater(np.max(abs(tail)),.01)
        np.testing.assert_array_equal(tail,whole[3*SAMPLE_RATE:])
        with patch('song_builder_audio._note_events', side_effect=AssertionError('Rendered audio for lyric lookup')):
            timed = compile_draft(self.song, {'source':self.source}, {'parts':[self.part]}, words_only=True)
        self.assertTrue(timed['words'])

    def test_saved_arrangement_and_joined_preview_have_identical_pcm(self):
        self.part.update(mode='hold', startBar=0,endBar=3)
        self.song['parts'][0]['notes']=[[.1,2.,64,100],[2.,4.,67,110]]
        original = self.render([self.part],first=0,end=3)
        tail = self.render([json.loads(json.dumps(self.part))],first=1,end=3)
        self.assertGreater(np.max(abs(tail)),.01)
        np.testing.assert_array_equal(tail, original[SAMPLE_RATE:])

    @unittest.skipUnless(os.environ.get('KARAOKE_BUILDER_REAL_ZONE'), 'needs provisioned library')
    def test_provisioned_real_song_gate_pitch_guide_and_missing_voice(self):
        zone = os.environ['KARAOKE_BUILDER_REAL_ZONE']
        ids = {s['id'] for s in catalog(zone)}
        key = 'studio-closing-time-full-177665'
        self.assertIn(key,ids)
        song = load_song(zone,key)
        self.assertTrue(all(song['stemStatus'].values()))
        source = next(s for s in song['sections'] if s['label']=='Chorus 1')
        part = dict(mic=1, startBar=source['startBar'], endBar=source['endBar'], rate=1,
                    section=source['id'], sourceSong=key, voice=song['voices'][0]['id'],
                    instruments=[t['id'] for t in song['parts']], mode='gated')
        start, end = part['startBar'],part['startBar']+4
        draft = {'parts':[part]}
        render_preview(song,{key:song},draft,start,end,1,self.path)
        singing = read(self.path)
        self.assertGreater(np.max(abs(singing)),.02)
        mask = np.zeros(len(singing),bool)
        for note in song['voices'][0]['notes']:
            a = round((max(source['start'], note[0])-song['bars'][start])*SAMPLE_RATE)
            b = round((min(source['end'], note[1])-song['bars'][start])*SAMPLE_RATE)
            if b>0 and a<len(mask):
                mask[max(0,a):max(0,b)] = True
        self.assertTrue(mask.any() and (~mask).any())
        self.assertEqual(np.max(abs(singing[~mask])),0)
        part['mode']='hold'
        render_preview(song,{key:song},draft,start,end,1,self.path)
        self.assertGreater(np.max(abs(read(self.path)[~mask])),.01)
        render_preview(song,{key:song},{'parts':[]},start,end,None,self.path)
        self.assertGreater(np.mean(abs(read(self.path))),.01)
        render_phrase(song,source['id'],part['voice'],self.path)
        self.assertGreater(np.max(abs(read(self.path))),.01)
        # The Milkshake library key used to point at a 7.6 s loop.
        # Its present Full record is a separate 3:03 studio master in that family.
        milkshake = load_song(zone, 'milkshake-e60cc3')
        self.assertIn('studio-milkshake', milkshake['_stems']['drums'])
        render_preview(milkshake, {}, {'parts':[]}, 36, 38, None, self.path)
        self.assertGreater(np.mean(abs(read(self.path))),.01)
        instrumental = load_song(zone,'bellissima-2f0c9a')
        self.assertFalse(instrumental['voices'])


if __name__=='__main__':
    unittest.main()
