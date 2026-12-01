"""Harmonic-rich instruments, vibrato and sweeps in a reviewed carrier."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'linux-four'))
from stem_score_review import corroborate_melody, pitch_strength, review_candidates, sung_melody, remove_bleed


class StemReview(unittest.TestCase):
    def test_octave_partial_and_independently_panned_high_note(self):
        sr = 12000
        t = np.arange(sr*2)/sr
        def tone(key):
            return np.sin(2*np.pi*440*2**((key-69)/12)*t)
        left = (.3*tone(58)+.12*tone(70)) * ((t>.1)&(t<1.8))
        right = .21*tone(70) * ((t>1.)&(t<1.8))
        levels = pitch_strength(np.column_stack((left, right)), sr)
        notes = [[110, 1790, 58], [120, 880, 70], [1020, 1780, 70]]
        self.assertEqual(review_candidates(notes, levels), [notes[0], notes[2]])

    def test_vowel_attack_vibrato_rest_and_pitched_sweep(self):
        t = np.arange(400)*.01
        key = np.where(t<1., 65+.32*np.sin(2*np.pi*5*t),
                       np.where(t<1.8, 69, 61+(t-2)*8))
        f = 440*2**((key-69)/12)
        f[(t<.10)|((t>.8)&(t<1.1))|((t>1.7)&(t<2.1))] = 0
        notes = sung_melody(f, np.full(len(f), .12), [(80, 3900)])
        self.assertEqual([n[2] for n in notes], [65, 69])
        self.assertLessEqual(abs(notes[0][0]-100), 20)
        self.assertLessEqual(abs(notes[1][1]-1710), 20)
        self.assertEqual(sung_melody(f, np.ones(len(f)), [(1850, 1950)]), [])

    def test_second_tracker_can_restore_a_short_syllable_without_adding_its_octave(self):
        f = np.zeros(100)
        f[8:18] = 440
        f[23:48] = 440*2**(2/12)
        candidates = [[70, 190, 69], [70, 190, 81], [220, 430, 71], [600, 800, 75]]
        notes = corroborate_melody([[260, 460, 71]], candidates, f, np.ones(len(f)), [(60, 700)])
        self.assertEqual(notes, [[80, 180, 69], [230, 460, 71]])

    def test_quiet_duplicate_needs_matching_timing_and_envelope(self):
        loud = np.zeros((100, 128))
        loud[10:70, 60] = .25+.12*np.sin(np.arange(60)*.08)
        own = .12*loud
        own[73:95, 60] = .08
        notes = [[210, 1380, 60], [1460, 1880, 60]]
        self.assertEqual(remove_bleed(notes, own, [(loud, [[200, 1400, 60]])]), notes[1:])


class ReviewedPublication(unittest.TestCase):
    def test_rebuild_preserves_previous_score_and_projects_only_sung_phrase(self):
        import json
        import tempfile
        import wave
        import mido
        from carrier import read_score, save_score, signature
        from import_job import BAR
        from performance_midi import write_parts
        from reviewed_arrangement import build

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base/'old'
            source.mkdir()
            clock = [0., 2., 4.]
            melody = [[330, 670, 64], [900, 1500, 67], [1710, 1950, 64]]
            backing = [[0, 1900, 55]]
            historical = [[0, 1200, 59]]
            parts = {'bass': {'notes': [[0, 2000, 43]], 'pan': {}},
                     'choir': {'notes': backing, 'pan': {'55': -.5}},
                     'lead': {'notes': [[*n, v] for n, v in zip(melody, [68, 92, 87])], 'pan': {}}}
            cuts = []
            for mode, relative, duration in [('full', '.', 4.), ('teaser', 'teaser', BAR)]:
                path = source/relative
                path.mkdir(exist_ok=True)
                audio = path/'backing.wav'
                with wave.open(str(audio), "wb") as wav:
                    wav.setparams((2, 2, 48000, 0, "NONE", "not compressed"))
                    wav.writeframes(bytes(4*round(duration*48000)))
                save_score(audio, dict(source=signature(audio), duration=duration,
                                       notes=historical, earlier=historical))
                write_parts(path/'all-parts.mid', 'Fixture', [('Keys', 1, 64, historical)], duration, 120)
                cuts.append(dict(id=mode, audio=relative, bars=1, end=duration, bpm=120,
                                 downbeats=clock if mode=='full' else [0, BAR],
                                 carrierNotesMs=backing))
            (source/'song.json').write_text(json.dumps(dict(title='Fixture', cuts=cuts)))
            meta = dict(downbeats=clock, teaser={'start_bar':0, 'bars':1, 'voice_ms':[800, 1600]})
            dest = base/'new'
            build(source, dest, meta, parts)
            self.assertEqual((source/'all-parts.mid').read_bytes(), (dest/'previous-all-parts.mid').read_bytes())
            self.assertNotIn('leadMelody', read_score(source/'backing.wav'))
            cut = read_score(dest/'teaser/backing.wav')
            self.assertEqual(cut['leadMelody'], [[round(.45*BAR*1000), round(.75*BAR*1000), 67]])
            self.assertEqual(cut['previousAllParts']['notes'], sorted(historical+backing))
            self.assertEqual(cut['earlier'], historical)
            midi = mido.MidiFile(dest/'teaser/all-parts.mid')
            self.assertAlmostEqual(midi.length, BAR, places=3)
            self.assertEqual([t.name for t in midi.tracks[1:]], ['Electric bass', 'Backing vocals', 'Lead vocal melody'])
            self.assertEqual([e.velocity for e in midi.tracks[-1] if e.type=='note_on'], [92])
            self.assertEqual([e.value for e in midi.tracks[-1] if e.type=='control_change' and e.control==7], [110])
