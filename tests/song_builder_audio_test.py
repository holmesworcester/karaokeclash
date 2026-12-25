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
                                load_song, render_original_part, render_phrase, render_preview,
                                render_source_phrase, singer_cues)


def read(path):
    with wave.open(str(path)) as stream:
        assert stream.getframerate() == SAMPLE_RATE and stream.getnchannels() == 2
        return np.frombuffer(stream.readframes(stream.getnframes()), '<i2').reshape(-1,2) / 32768


def fixture():
    voice = dict(id='voice', label='Solo', notes=[[.4, 1., 72, 100], [1.4, 3., 76, 95]])
    sec = dict(id='v', label='Verse', startBar=0, endBar=2, start=.4, end=3.,
               words=[['am', .4, 1.], ['calling', 1.4, 3.]])
    src = dict(id='source', bars=[0., 2., 4., 6.], seconds=6., voices=[voice], sections=[sec])
    track = dict(id='keys', label='Keys', bank=0, program=0, channel=0, notes=[[1., 1.85, 57, 110], [2., 3., 64, 110]])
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

    def test_singer_mode_keeps_sung_pitch_and_rhythm_across_carrier_rests(self):
        singer = dict(self.part, mode='singer')
        score = compile_draft(self.song, {'source': self.source}, {'parts':[singer]})
        self.assertEqual([e['pitch'] for e in score['events']], [72, 76])
        output = self.render([singer])
        intersection = self.render([self.part])
        self.assertGreater(np.max(abs(self.segment(output, .87, .99))), .003)
        self.assertEqual(np.max(abs(self.segment(intersection, .87, .99))), 0)
        self.assertEqual(np.max(abs(self.segment(output, .53, .65))), 0)

    def test_sustain_extends_gated_note_without_creating_late_words(self):
        gated = self.render([self.part])
        sustained = self.render([dict(self.part,sustainMs=110)])
        self.assertEqual(np.max(abs(self.segment(gated,.53,.58))),0)
        self.assertGreater(np.max(abs(self.segment(sustained,.53,.58))),.005)
        self.assertEqual(np.max(abs(self.segment(sustained,.635,.685))),0)

    def test_distinct_singer_snapshot_reads_its_own_cut_chart(self):
        from song_builder_audio import _other_leads
        root = Path(self.folder.name)
        zone, imports = root / "zone", root / "songs"
        (zone / "songs").mkdir(parents=True)
        master = imports / "primary/audio"
        other = imports / "answer/audio"
        master.mkdir(parents=True)
        other.mkdir(parents=True)
        (master / "backing.wav").touch()
        os.link(master / "backing.wav", other / "backing.wav")
        (zone / "library.json").write_text(json.dumps([dict(key="answer/full", id="answer")]))
        cut = dict(id="full", start=1., seconds=2., lyricLines=[[["Answer", 10, 900]]])
        (zone / "songs/answer.json").write_text(json.dumps(dict(title="Second singer", cuts=[cut])))
        manifest = dict(cuts=[dict(id="full", audio="audio", backingHarmonyMs=[[900, 1500, [-4]]])])
        (other.parent / "song.json").write_text(json.dumps(manifest))
        with patch.dict(os.environ, KARAOKE_DATA=str(root), KARAOKE_IMPORTS=str(imports)):
            sheets = _other_leads(zone, "primary/full", dict(cut, lyricLines=[]),
                                  dict(drums=str(master / "drums.wav")))
        self.assertEqual([s["backingHarmonyMs"] for s in sheets], [[[0, 500, [-4]]]])
        self.assertEqual(sheets[0]["words"][0]["text"], "Answer")

    def test_imported_vocal_score_uses_the_cut_clock_and_the_provided_key(self):
        from song_builder_audio import _find_stems
        root = Path(self.folder.name)
        imports = root / "songs"
        edition = imports / "test-edition"
        edition.mkdir(parents=True)
        manifest = dict(key="Db minor", keySource="provided", cuts=[dict(
            id="full", audio="audio", key="D major", keySource="detected",
            keyDetection=dict(key="D major", sections=[]),
            backingHarmonyMs=[[0, 850, [4]], [950, 1400, [7]], [1600, 2000, [-3]]])])
        (edition / "song.json").write_text(json.dumps(manifest))
        with patch.dict(os.environ, KARAOKE_IMPORTS=str(imports)):
            _, score = _find_stems(root, "test-edition/full", dict(start=.8, seconds=.8))
        self.assertEqual(score["backingHarmonyMs"], [[0, 50, [4]], [150, 600, [7]]])
        self.assertEqual(score["detectedKeys"], [dict(startMs=0, endMs=800, key="Db minor", source="provided")])

    def test_cut_harmony_preserves_detected_confidence_and_unknown_section(self):
        from song_builder_audio import vocal_score
        record = dict(key="G major", keySource="detected", backingHarmonyMs=[[400, 1100, [3]]],
                      keyDetection=dict(key="G major", confidence=.84, sections=[
                          dict(startMs=1000, endMs=1400, key="Unknown", confidence=.1)]))
        score = vocal_score(record, .5, 1.)
        self.assertEqual(score["backingHarmonyMs"], [[0, 600, [3]]])
        self.assertEqual(score["detectedKeys"], [
            dict(startMs=0, endMs=500, key="G major", source="detected", confidence=.84),
            dict(startMs=500, endMs=900, key="Unknown", source="unknown"),
            dict(startMs=900, endMs=1000, key="G major", source="detected", confidence=.84)])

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

    def test_lyrics_count_the_rest_between_real_carrier_notes(self):
        song, src, part = self.song, self.source, self.part
        song['parts'][0]['notes'] = [[0., .5, 65, 100], [3., 3.7, 65, 100]]
        src['voices'][0]['notes'] = [[0., 6., 70, 100]]
        src['sections'][0].update(start=0., end=6., startBar=0, endBar=3,
                                  words=[['sing', 0., .6], ['rest', 2., 3.], ['again', 4., 5.]])
        part.update(startBar=0, endBar=3, rate=1, delay={'beats': 2, 'decay': .8})
        song['parts'].append(dict(id='strings', notes=[[0., 4., 75, 100]]))
        score = compile_draft(song, {'source': src}, {'parts': [part, dict(part, mic=3, instruments=['strings'])]})
        cues = singer_cues(song, score)
        self.assertTrue(any(e['echo'] and .5 <= e['start'] < 3 for e in score['events']))
        self.assertIn(dict(start=.5, end=3., returns=True), cues['rests'][2])
        self.assertEqual([w['text'] for w in cues['words'] if w['mic'] == 2], ['sing', 'again'])
        self.assertEqual([w['text'] for w in cues['words'] if w['mic'] == 3], ['sing', 'rest', 'again'])

    def test_written_synth_release_is_per_note_and_crosses_preview_boundaries(self):
        self.song.update(bars=[0.,1.,2.,3.,4.,5.], seconds=5.)
        track = self.song['parts'][0]
        track.update(program=80, notes=[[.1,.25,70,110], [3.8,3.98,78,110]])
        def render(first=0, **opts):
            render_original_part(self.song, 'instrument', 'keys', first, self.path, **opts)
            return read(self.path)
        dry = render()
        self.assertGreater(np.max(abs(self.segment(dry,.12,.23))),.01)
        self.assertFalse(self.segment(dry,.25,.5).any())
        wet = render(release_ms=100)
        self.assertGreater(np.max(abs(self.segment(wet,.27,.32))),.001)
        self.assertFalse(self.segment(wet,.35,.5).any())
        next_clip = render(4,release_ms=100)
        self.assertGreater(np.max(abs(self.segment(next_clip,0,.05))),.001)
        self.assertFalse(next_clip[round(.08*SAMPLE_RATE):].any())
        track['notes'] = [[.1,.5,78,110]]
        long_only = render()
        track['notes'].append([.15,.25,70,110])
        chord = render()
        np.testing.assert_array_equal(self.segment(chord,.25,.5), self.segment(long_only,.25,.5))

    def test_original_part_solo_contains_only_its_written_notes(self):
        self.song['parts'].append(dict(id='other', notes=[[0., .3, 65, 90]]))
        render_original_part(self.song, 'instrument', 'keys', 0, self.path)
        solo = read(self.path)
        self.assertEqual(len(solo), SAMPLE_RATE * 4)
        self.assertEqual(np.max(abs(solo[:SAMPLE_RATE])), 0)
        self.assertGreater(np.max(abs(solo[SAMPLE_RATE:2*SAMPLE_RATE])), .01)

    def test_review_uses_written_program_velocity_and_drum_kit_without_changing_singer_vox(self):
        render_phrase(self.source,'v','voice',self.path)
        vox_before = read(self.path)
        notes = [[0, .35, 60, 115], [1, 1.35, 60, 36]]
        self.song["parts"] = [dict(id="p",label="Piano",channel=0,bank=0,program=0,notes=notes),
                              dict(id="b",label="Bass",channel=1,bank=0,program=38,notes=notes)]
        self.song["percussion"] = [dict(id="kit",label="Drums",channel=9,bank=128,program=0,
                                        notes=[[0,.05,36,110],[1,1.05,38,110]])]
        outputs = []
        for kind, identifier in [("instrument","p"),("instrument","b"),("percussion","kit")]:
            render_original_part(self.song,kind,identifier,0,self.path)
            outputs.append(read(self.path).mean(axis=1))
        piano,bass,drum = outputs
        self.assertGreater(np.max(np.abs(piano-bass)), .02)
        self.assertGreater(np.max(abs(piano[:SAMPLE_RATE//4])), 2*np.max(abs(piano[SAMPLE_RATE:5*SAMPLE_RATE//4])))
        # The bank-128 kick is bass-heavy; the snare is noisy in the upper bands.
        def high_fraction(samples):
            energy = abs(np.fft.rfft(samples*np.hanning(len(samples))))**2
            frequencies = np.fft.rfftfreq(len(samples),1/SAMPLE_RATE)
            return energy[frequencies > 1200].sum()/energy.sum()
        self.assertGreater(high_fraction(drum[SAMPLE_RATE:SAMPLE_RATE+2400]), high_fraction(drum[:2400])+.1)
        # A 50 ms MIDI drum event retains its real kit release.
        self.assertGreater(np.max(abs(drum[1500:2400])), .002)
        render_phrase(self.source,'v','voice',self.path)
        np.testing.assert_array_equal(vox_before, read(self.path))

    def test_old_snapshot_review_enrichment_keeps_saved_notes_and_checks_revision(self):
        from song_builder import Builder
        from song_builder_store import VersionStore
        folder = Path(self.folder.name)
        app = Builder(folder, folder/"versions.sqlite3")
        frozen = dict(self.song,arrangement="original",revision="A",leadWords=[dict(text="ab")],
                      voices=[],parts=[dict(id="keys",label="Saved keys",notes=[[0,1,60,80]])])
        current = dict(frozen,parts=[dict(id="keys",label="Current keys",notes=[[0,1,72,80]],
                                          channel=2,bank=0,program=12)],
                       percussion=[dict(id="kit",label="Drums",notes=[[0,1,36,99]],channel=9,bank=128,program=0)])
        store=VersionStore(folder/"archive.sqlite3")
        saved=store.save(dict(song="lead",name="Original score",parts=[]), {"lead":frozen})
        snapshot=store.sources(saved["id"],audio=False)
        original_source=app.source
        with patch.object(app, "source", return_value=current):
            enriched=original_source("lead",snapshots=snapshot,original_parts=True)
        self.assertEqual(enriched["parts"][0], dict(frozen["parts"][0],channel=2,bank=0,program=12))
        self.assertEqual(enriched["percussion"], current["percussion"])
        with patch.object(app, "source", return_value=dict(current,revision="B")):
            old=original_source("lead",snapshots=snapshot,original_parts=True)
        with self.assertRaisesRegex(ValueError,"written MIDI sound is unavailable"):
            render_original_part(old,"instrument","keys",0,self.path)
        self.assertNotIn("percussion",old)
        self.assertEqual(store.sources(saved["id"],audio=False)["lead"],frozen)

    def test_edge_audit_measures_late_release_and_ignores_masked_retriggers(self):
        from midi_edges import audit
        # Two distinct attacks measured every 2 ms, with a short quiet gap.
        levels = np.zeros((500, 128))
        levels[50:125, 70] = 1.0  # 100–250 ms
        levels[152:222, 70] = .8
        levels[:, 73] = 1.0
        rows = audit(levels, [[.110,.284,70,100], [.298,.426,70,100], [.11,.28,73,80]])
        self.assertEqual([(r['attackMs'], r['releaseMs']) for r in rows], [(10,34),(-6,-18)])
        self.assertEqual(audit(levels, [[.11,.28,72,80]]), [])

    def test_backing_arrangement_preserves_written_edges_and_separate_guide(self):
        import mido
        import backing_midi as bed
        from song_builder_playlist import FinishedRecordings
        root = Path(self.folder.name)
        job = root / 'kit'
        job.mkdir()
        midi = mido.MidiFile(ticks_per_beat=500)
        for name, channel, key in [('synth lead', 0, 61), ('voice', 1, 71), ('Drums', 9, 36)]:
            track = midi.add_track(name)
            track.extend([mido.Message('note_on', channel=channel, note=key, time=125),
                          mido.Message('note_off', channel=channel, note=key, time=145)])
        original = job / 'raw.mid'
        midi.save(original)
        raw = original.read_bytes()
        guide = mido.MidiFile(ticks_per_beat=500)
        guide.tracks.append(midi.tracks[1])
        guide.save(job / 'vocals.mid')
        parts = {'original': dict(label='Old', role='instrument', midi='raw.mid'),
                 'vocals': dict(label='Stem', role='mixed-vocals', midi='vocals.mid')}
        (job / 'analysis.json').write_text(json.dumps(dict(extraction=dict(parts=parts, lyricPart='vocals'))))
        library = FinishedRecordings(root, root)
        with patch.object(library, 'stamp', return_value=1), patch.object(library, 'metadata', return_value={}), \
             patch.object(library, 'sections', return_value={'seconds': 4}):
            with self.assertRaises(ValueError):
                library.load('playlist-kit', bed.OPTION)
            bed.publish(original, job / bed.SCORE)
            before = library.load('playlist-kit', None)
            song = library.load('playlist-kit', bed.OPTION)
        self.assertEqual(original.read_bytes(), raw)
        self.assertEqual(before['arrangement'], 'playlist-vocals')
        self.assertEqual(before['arrangements'][-1]['id'], bed.OPTION)
        self.assertEqual([t['label'] for t in song['parts']], ['synth lead'])
        self.assertEqual(song['parts'][0]['notes'], [[.125, .270, 61, 64]])
        self.assertEqual(song['voices'][0]['notes'], [[.125, .270, 71, 64]])
        self.assertEqual(song['percussion'][0]['notes'][0][2], 36)
        zone = root / 'tracks/midi-zone'
        (zone / 'songs').mkdir(parents=True)
        cut = dict(id='full', start=.2, seconds=1., bars=[0,1], versions=[dict(id='dettato',label='Original')])
        (zone / 'songs/test.json').write_text(json.dumps(dict(title='Test',cuts=[cut])))
        path = bed.guide_path(zone, 'test')
        path.parent.mkdir(parents=True)
        path.write_text('[[10, 80, 65, 100]]')
        with patch('song_builder_audio._find_stems', return_value=({'drums':str(job/'drums.wav')}, {})):
            legacy = load_song(zone, 'test', bed.OPTION)
        self.assertAlmostEqual(legacy['parts'][0]['notes'][0][1], .07)
        self.assertEqual(legacy['parts'][0]['notes'][0][0], 0)
        self.assertEqual(legacy['voices'][0]['notes'], [[.01,.08,65,100]])

    def test_playlist_keeps_percussion_and_bank_changes_out_of_the_carrier_choices(self):
        import mido
        from song_builder_playlist import FinishedRecordings
        library = Path(self.folder.name)
        job=library/"kit"
        job.mkdir()
        midi=mido.MidiFile()
        track=midi.add_track("Keyboard and kit")
        for channel, bank, program, pitch in [(0,0,0,60),(0,5,48,67),(9,0,0,36)]:
            track.extend([mido.Message("control_change",channel=channel,control=32,value=bank),
                          mido.Message("program_change",channel=channel,program=program),
                          mido.Message("note_on",channel=channel,note=pitch,velocity=100),
                          mido.Message("note_off",channel=channel,note=pitch,time=240)])
        midi.save(job/"parts.mid")
        analysis={"extraction":{"parts":{"keys":{"label":"Keys","role":"instrument","midi":"parts.mid"}}},
                  "backingHarmonyMs":[[50, 300, [3]]], "key":"F major", "keySource":"detected"}
        (job/"analysis.json").write_text(json.dumps(analysis))
        catalog=FinishedRecordings(library,library)
        with patch.object(catalog,"stamp",return_value=1), patch.object(catalog,"metadata",return_value={}), \
             patch.object(catalog,"sections",return_value={"seconds": 4}):
            song=catalog.load("playlist-kit",None)
        self.assertEqual(song["backingHarmonyMs"], [[50, 300, [3]]])
        self.assertEqual(song["detectedKeys"][0]["key"], "F major")
        self.assertEqual([row["id"] for row in song["parts"]],["keys"])
        self.assertEqual([n[2] for n in song["parts"][0]["notes"]],[60,67])
        self.assertEqual([(p["bank"],p["program"],p["indices"]) for p in song["parts"][0]["presets"]],
                         [(0,0,[0]),(5,48,[1])])
        self.assertEqual(song["percussion"][0]["bank"],128)
        self.assertEqual(song["percussion"][0]["notes"][0][2],36)
        self.assertEqual(song['voices'],[])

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
