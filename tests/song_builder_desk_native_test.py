"""Open a saved web version through the GTK desk and render three physical mic inputs offline."""
import ctypes as C
import json
import os
from pathlib import Path
import subprocess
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


class OkeArrangement(unittest.TestCase):
    def test_navigation_groups_duets_and_finds_the_first_actual_pass_after_a_short_fill(self):
        from song_builder_desk import performance_passages
        lead = dict(seconds=28., bars=[i*2. for i in range(15)],
                    parts=[dict(id="a", label="Arp"), dict(id="b", label="Bass")])
        choice = dict(id="take", start=1., end=7., startBar=0, endBar=4,
                      chantOffset=-.2, cycleBars=4, fitPeriod=True)
        duet = dict(id="reply", start=0., end=1., startBar=0, endBar=2, cycleBars=2)
        sources = {"d": dict(sections=[choice, duet])}
        arp = dict(mic=1, instruments=["a"], section="take", sourceSong="d", repeat=True, chantChoice=True)
        reply = dict(instruments=["b"], section="reply", sourceSong="d", repeat=True, startBar=6, endBar=10)
        draft = dict(parts=[dict(arp, startBar=0, endBar=2), dict(arp, startBar=2, endBar=10),
                            dict(reply, mic=2), dict(reply, mic=3)], okeLevels=dict(backing=[10,14]))
        sections, passes, checks = performance_passages(lead, sources, draft)
        self.assertEqual([(s.start, s.end, s.mics) for s in sections],
                         [(0.,4.,(1,)), (4.,12.,(1,)), (12.,20.,(1,2,3)), (20.,28.,())])
        self.assertEqual([s.start for s in passes], [0.,4.,12.,16.,20.])
        np.testing.assert_allclose(checks[1], (2,6,-.2))
        self.assertEqual(checks[2], checks[3])

    def test_a_filling_chant_follows_uneven_bars_without_a_rest(self):
        import oke
        from song_builder_desk import performance_passages
        text = """list Arps
  "work it" #2 ... "never over" in donor fills 4 bars
  "short" in donor every 3 bars
? Chant = Arps
B loops $Chant
  carrier = "Arp"
A leads playlist-lead.full
"""
        _, _, (loop,), _ = oke.parse(text)
        self.assertEqual([tuple(c) for c in loop.choices],
                         [("work it ... never over", "donor", 4, 2, True), ("short", "donor", 3, 1, False)])
        # Two runs on a two-second bar. The sheet is .1 s ahead of the voice,
        # and the first run stops early, as in the Stronger recording.
        def run(first, count):
            texts = ["work", "it", "harder", "make", "do", "it", "faster", "makes", "more", "than",
                     "ever", "hour", "our", "work", "never", "over"][:count]
            return [dict(text=t, start=first*2+i*.5-.1, end=first*2+i*.5+.35, line=first+i//4)
                    for i, t in enumerate(texts)]
        words = run(2, 12) + run(8, 16)
        donor = dict(id="donor", title="Donor", seconds=40., bars=[i*2. for i in range(21)], leadWords=words,
                     _stems={"guide": "voice.wav"})
        chant = loop.choices[0]
        take = oke.phrase(donor, oke.replace(loop, phrase=chant.phrase, period=chant.period), chant.match)
        section = oke.fill_bars(donor, take)
        self.assertEqual((section["start"], section["end"]), (16., 24.))

        # Bars slow from 2.4 to 3.6 seconds, and the last passage has room for only half a phrase.
        bars = [0.]
        for i in range(10):
            bars.append(bars[-1] + 2.4 + i*.12)
        lead = dict(seconds=bars[-1], bars=bars, parts=[dict(id="arp", label="Arp")])
        part = dict(mic=1, instruments=["arp"], section=section["id"], sourceSong="donor", repeat=True,
                    chantChoice=True, startBar=0, endBar=10)
        sources = {"donor": dict(donor, sections=[section])}
        clips = list(oke.audio.recorded_phrases(lead, sources, [part], 1))
        np.testing.assert_allclose([c[5] for c in clips], bars[:-1])
        np.testing.assert_allclose([c[6] for c in clips], bars[1:])
        np.testing.assert_allclose([c[1] for c in clips], [16., 18., 20., 22.]*2 + [16., 18.])
        spans = [(a, b, t) for t, a, b in section["words"]]
        sung = list(oke.audio._project(donor, lead, part, section, spans))
        beats = [oke.audio.bar_time(bars, i/4) for i in range(40)]
        np.testing.assert_allclose([a for a, _, _ in sung], beats)
        self.assertEqual(sung[-1][2], "makes")

        windows = {}
        _, _, checks = performance_passages(lead, sources, dict(parts=[part]), chant_windows=windows)
        self.assertEqual(checks[1][:2], (0, 4))
        self.assertEqual(set(windows), {c[5] for c in clips})  # A live switch can enter at any clip.
        # A singer with room for only part of the phrase still gets a passage to check.
        _, _, checks = performance_passages(lead, sources, dict(parts=[dict(part, startBar=8)]))
        self.assertEqual(checks[1][:2], (8, 10))

        with self.assertRaisesRegex(ValueError, "No match 3 for"):
            oke.phrase(donor, oke.replace(loop, phrase=chant.phrase), 3)
        late = oke.phrase(donor, oke.replace(loop, phrase="harder ... faster", period=1))
        with self.assertRaisesRegex(ValueError, "doesn't start on a downbeat"):
            oke.fill_bars(donor, late)

    def test_a_filling_chant_preserves_a_leading_pickup_into_the_main_bar(self):
        import oke
        from chant_choice import splice
        from song_builder_desk import performance_passages

        # 4-bar chorus at 2.0 s/bar with a 1/8-bar (-0.25 s) pickup word "My"
        # finishing before bar 2 (4.0 s), main downbeats on bars 2..5, and final
        # word "charge" ending at 11.75 s right before the next pass's "My".
        words = [
            dict(text="My", start=3.75, end=3.95, line=0),
            dict(text="milkshake", start=4.0, end=4.5, line=0),
            dict(text="they're", start=6.0, end=6.5, line=1),
            dict(text="Damn", start=8.0, end=8.5, line=2),
            dict(text="teach", start=10.0, end=10.5, line=3),
            dict(text="charge", start=11.3, end=11.75, line=3),
            dict(text="My", start=11.75, end=11.95, line=4),
            dict(text="milkshake", start=12.0, end=12.5, line=4),
        ]
        donor = dict(id="milk", title="Milkshake", seconds=20., bars=[i * 2. for i in range(11)],
                     leadWords=words, _stems={"guide": "milk.wav"})
        loop = oke.Loop(1, "my milkshake ... charge", "milk", 4, align="downbeat")
        take = oke.phrase(donor, loop, 1)
        section = oke.fill_bars(donor, take)
        self.assertEqual(section["fillLines"], [4., 6., 8., 10., 12.])
        self.assertAlmostEqual(section["start"], 3.75)
        self.assertAlmostEqual(section["end"], 11.75)

        # Slower uneven backing starting after a partial intro bar (bars[0] < 0),
        # with 10 active bars (2 full 4-bar passes + 2-bar partial tail).
        bars = [-1.2, 1.5, 4.2, 6.94, 9.66, 12.4, 15.12, 17.84, 20.56, 23.3, 26.02, 28.76]
        lead = dict(seconds=bars[-1], bars=bars, parts=[dict(id="arp", label="Arp")])
        part = dict(mic=1, instruments=["arp"], section=section["id"], sourceSong="milk",
                    repeat=True, chantChoice=True, startBar=0, endBar=11)
        sources = {"milk": dict(donor, sections=[section])}
        clips = list(oke.audio.recorded_phrases(lead, sources, [part], 1))
        # Pass 0: pickup extends bar 1 backward by 1/8 of bar 1 (2.7 * 0.125 = 0.3375 s),
        # and bar 4 ends at 7/8 of bar 4 before pass 1's pickup.
        self.assertEqual(len(clips), 10)  # 4 + 4 + 2 bars
        self.assertAlmostEqual(clips[0][1], 3.75)
        self.assertAlmostEqual(clips[0][2], 2.25)  # pickup + bar 1 as one seamless clip
        self.assertAlmostEqual(clips[0][5], 1.5 - 0.125 * (4.2 - 1.5))
        self.assertAlmostEqual(clips[0][6], 4.2)
        self.assertAlmostEqual(clips[3][5], 9.66)
        self.assertAlmostEqual(clips[3][6], 9.66 + 0.875 * (12.4 - 9.66))
        self.assertAlmostEqual(clips[4][5], 12.4 - 0.125 * (15.12 - 12.4))
        self.assertLessEqual(clips[3][6], clips[4][5] + 1e-9)
        # Partial final pass keeps its pickup and stops cleanly at bar 11.
        self.assertAlmostEqual(clips[8][5], 23.3 - 0.125 * (26.02 - 23.3))
        self.assertAlmostEqual(clips[9][6], bars[11])

        spans = [(a, b, t) for t, a, b in section["words"]]
        sung = list(oke.audio._project(donor, lead, part, section, spans))
        self.assertEqual([t for _, _, t in sung[:6]], ["My", "milkshake", "they're", "Damn", "teach", "charge"])
        # Main downbeat words land exactly on Heartbeats-style backing downbeats.
        np.testing.assert_allclose([a for a, _, t in sung[:6] if t != "My" and t != "charge"],
                                   [1.5, 4.2, 6.94, 9.66])
        self.assertAlmostEqual(sung[0][0], clips[0][5])  # "My" starts at the pickup
        self.assertEqual(sung[-1][2], "they're")  # 2-bar tail stops after bar 2

        windows = {}
        _, _, checks = performance_passages(lead, sources, dict(parts=[part]), chant_windows=windows)
        self.assertEqual(checks[1][:2], (1, 5))
        self.assertAlmostEqual(checks[1][2], clips[0][5] - 1.5)
        self.assertEqual(set(windows), {c[5] for c in clips})

        # Live switch into the pickup-bearing chant lands on an exact chantWindows key.
        rows = [[[t], [[round(a * 1000), round(b * 1000)]]] for a, b, t in sung]
        selected_take = dict(rows={"lead": rows}, recordedPhrases=clips, bpm=88.2)
        _, _, handoff = splice(selected_take, selected_take, 2.0)
        self.assertIn(handoff, windows)

        # Edge case 1: backing starts at 0.0 s (pickup precedes 0.0 s). Tempo ratio
        # stays locked so bar 1 downbeat still lands at 0.0 s while audio clips at 0.
        zero_bars = [i * 2.5 for i in range(6)]
        zero_lead = dict(seconds=zero_bars[-1], bars=zero_bars, parts=[dict(id="arp", label="Arp")])
        zero_part = dict(part, startBar=0, endBar=5)
        zero_clips = list(oke.audio.recorded_phrases(zero_lead, sources, [zero_part], 1))
        self.assertLess(zero_clips[0][3], 0.)  # unclipped a preserves bar 1 tempo
        self.assertEqual(zero_clips[0][5], 0.)  # clip_a clamps at 0.0 s
        self.assertAlmostEqual(zero_clips[0][4], 2.5)
        zero_sung = list(oke.audio._project(donor, zero_lead, zero_part, section, spans))
        self.assertEqual(zero_sung[0][2], "milkshake")
        self.assertAlmostEqual(zero_sung[0][0], 0.)

        # Edge case 2: held final syllable running all the way to lines[-1] trims cleanly
        # at the next pass's pickup without compressing the final bar's tempo.
        long_tail = dict(section, end=12.0)
        long_sources = {"milk": dict(donor, sections=[long_tail])}
        long_clips = list(oke.audio.recorded_phrases(lead, long_sources, [part], 1))
        self.assertAlmostEqual(long_clips[3][4], 12.4)  # unclipped b keeps natural bar 4 speed
        self.assertAlmostEqual(long_clips[3][6], long_clips[4][5])  # clip_b trims at next pickup

    def test_meter_keeps_pulses_through_a_missing_beat_and_a_double_time_tail(self):
        import json
        from oke_recordings import four_beat_bars, playlist_edition
        grid = dict(beats=[0, .5, 1, 1.5, 2, 3, 3.5, 4, 4.5, 5, 5.5, 6, 6.25, 6.5, 6.75, 7],
                    downbeats=[0, 2, 4, 6, 6.5, 7])
        self.assertEqual(four_beat_bars(grid, 9), [0, 2, 4, 6, 8, 10])
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "analysis.json").write_text(json.dumps({"extraction": {"detectedGrid": grid}}))
            song = dict(id="test", seconds=9, timing={"bars": grid["downbeats"]},
                        eighths=grid["beats"], sections=[dict(start=6., end=7.)])
            playlist_edition(song, folder, {"meter": 4}, folder)
            self.assertEqual(song["bars"], [0, 2, 4, 6, 8, 10])
            self.assertEqual(song["sections"][0]["endBar"], 4)
            self.assertNotIn("timing", song)
            self.assertNotIn("eighths", song)

    def test_performance_examples_have_a_real_milkshake_alternative(self):
        import oke
        # Full-hook arrangements in the same folder sing one chant and have no picker.
        files = [file for file in (Path(__file__).resolve().parents[1]/"examples/arp").glob("*.oke")
                 if "? Chant = Arps" in file.read_text()]
        self.assertGreaterEqual(len(files), 39)
        songs = set()
        for file in files:
            song, _, parts, settings = oke.parse(file.read_text())
            self.assertNotIn(song, songs)
            songs.add(song)
            # Only a playlist recording takes a meter. An older import brings its own bars.
            if song.startswith("playlist-"):
                self.assertEqual(settings["meter"], 4)
            else:
                self.assertTrue(song.startswith("song-"))
                self.assertNotIn("meter", settings)
            self.assertTrue(all(p.vocal == 0 for p in parts))
            chants = parts[0].choices
            self.assertGreater(len(chants), 1)
            milkshake = [c for c in chants if c.recording == "milkshake-e60cc3"]
            self.assertEqual(len(milkshake), 1)
            self.assertTrue(milkshake[0].fills)
            # Eight bars where the beat tracker counts the song at double time.
            self.assertEqual(milkshake[0].period, 8 if file.stem == "paul-wall-feat-big-pokey-sittin-sidewayz" else 4)
            self.assertEqual(len(chants), len({c[1] for c in chants}))
            self.assertTrue(all(p.mic == 2 and p.partner == 3 and p.during for p in parts[1:]))

    def test_mics_carry_the_music_over_drums_alone(self):
        """With only drums in the Beat, a resting arp must hand over to the duet."""
        import oke
        root = Path(__file__).resolve().parents[1]/"examples"
        performances = {file.stem: oke.parse(file.read_text())
                        for folder in ("arp", "get-busy") for file in (root/folder).glob("*.oke")}
        self.assertGreaterEqual(len(performances), 49)
        for name, (_, _, parts, levels) in performances.items():
            with self.subTest(name):
                self.assertNotIn("full", levels)
                # Sweet Dreams brings in eight bars of its backing on purpose.
                if name != "eurythmics-sweet-dreams-full-hook":
                    self.assertNotIn("backing", levels)
                spans = [p.during for p in parts if p.mic == 2 and p.during]
                self.assertEqual(spans, sorted(spans))
                self.assertTrue(all(a[1] <= b[0] for a, b in zip(spans, spans[1:])))
        # One riff filed under several instrument labels, and a riff that really rests.
        arp = {name: parts[0].carriers for name, (_, _, parts, _) in performances.items()}
        self.assertEqual(arp["david-guetta-feat-sia-titanium"], ["synth lead", "electric guitar", "synth pad"])
        self.assertEqual(arp["rae-sremmurd-feat-gucci-mane-black-beatles"], ["synth lead", "acoustic guitar"])
        # KIDS' octave bass line has its low and high notes under different labels.
        kids = performances["fezzo-kids"][2]
        self.assertEqual(kids[0].carriers, ["synth lead", "electric bass", "synth bass"])
        self.assertTrue(all(p.carriers == ["electric guitar"] for p in kids[1:]))
        glue = performances["sean-paul-tony-cd-kelly-like-glue"][2][1:]
        self.assertGreater(len(glue), 1)
        self.assertTrue(all(p.carriers == ["synth bass", "organ"] for p in glue))

    def test_teardrop_and_heartbeats_play_their_own_instruments_over_drums_alone(self):
        import oke
        root = Path(__file__).resolve().parents[1]
        read = lambda name: oke.parse((root/"examples/arp"/(name+".oke")).read_text())
        _, charts, (arp, chords), levels = read("massive-attack-feat-elizabeth-fraser-teardrop")
        self.assertEqual(levels["drums"], -10)
        self.assertNotIn("full", levels)
        self.assertNotIn("backing", levels)
        self.assertEqual((arp.carriers, chords.carriers), (["harpsichord"], ["chords"]))
        self.assertEqual(arp.fade_bars, 6)
        self.assertLess(arp.elide, chords.elide)
        self.assertGreater(chords.strike[0], arp.strike[0])
        self.assertGreater(chords.strike[1], arp.strike[1])
        self.assertFalse(arp.decay)
        self.assertEqual(chords.decay, (-13, 2800))
        self.assertEqual(chords.accent_beats, (0, 2, 4, 5))
        pluck = arp.mic_settings[0]["targets"]["1"]
        self.assertEqual(pluck["vocoder.7"], 0)
        self.assertEqual(pluck["tal._portamento"], 0)
        self.assertFalse(pluck["midi_hold"])
        self.assertGreater(pluck["reverb"], 0)
        voices = chords.mic_settings[0]["targets"]
        self.assertGreater(voices["2"]["tal.suboscvolume"], voices["3"]["tal.suboscvolume"])
        for mic in ("2", "3"):
            piano = voices[mic]
            self.assertTrue(piano["midi_hold"])
            self.assertGreater(piano["tal.suboscvolume"], 0)
            self.assertGreater(piano["tal.vocoderband00"], .5)
            self.assertGreater(piano["tal.enveloperelease"], pluck["tal.enveloperelease"])
            self.assertGreater(piano["reverb"], pluck["reverb"])
        _, chart, (synth,), levels = read("the-knife-heartbeats-live")
        self.assertNotIn("full", levels)
        self.assertEqual(chart, {"arp": "heartbeats-live-arp"})
        self.assertEqual(synth.carriers, ["arp"])
        if not all((root/"linux-four"/(file+".json")).is_file() for file in charts.values()):
            self.skipTest("Teardrop's private charts are not installed")
        notes = {role: oke.chart_track(root/"linux-four"/(file+".json"), role, 330.781)["notes"]
                 for role, file in charts.items()}
        # The sequenced song runs at 77 BPM. The riff is eight even notes in every bar it plays.
        bar, start = 240/77.003, .541
        riff = {}
        for a, _, key, _ in notes["harpsichord"]:
            at = (a-start)/bar*8
            self.assertAlmostEqual(at, round(at), delta=.05)
            riff.setdefault(round(at)//8, []).append(key)
        self.assertEqual(len(riff), 65)
        for keys in riff.values():
            self.assertIn(keys, ([64,57,64,57,62,57,62,64], [57,57,64,57,62,57,62,57]))
        # One low chord on each downbeat, with rests where the piano rests.
        struck = {a for a, *_ in notes["chords"]}
        self.assertEqual(len(struck), 55)
        for a in struck:
            self.assertAlmostEqual((a-start)/bar, round((a-start)/bar), delta=.02)
            self.assertLess(min(n[2] for n in notes["chords"] if n[0] == a), 48)

    def test_later_fade_leaves_previous_part_alone_and_groups_chord_attacks(self):
        import oke
        from song_builder_desk import part_envelope
        part = dict(startBar=1, fadeBars=1, strikeDb=6, strikeMs=300)
        notes = [[3.0], [3.007], [3.02], [3.4]]
        points = part_envelope(part, [0, 1, 2.75, 4], notes, 4, first=False)
        times, gains = np.array(points).T
        self.assertEqual(np.interp(.85, times, gains), 1.)
        self.assertEqual(np.interp(1., times, gains), 0.)
        self.assertEqual(np.interp(2.75, times, gains), 1.)
        self.assertEqual([round(t, 3) for t, g in points if g > 1.9], [3.004, 3.404])
        self.assertEqual(gains[-1], 1.)
        for invalid in ("fade_in = 0 bars", "fade_in = 1 bar\n  fade_in = 2 bars",
                        "strike = +15 dB over 200 ms", "strike = +5 dB over 0 ms",
                        "decay = -61 dB over 200 ms", "decay = -9 dB over 0 ms",
                        "decay = -4 dB over 200 ms\n  decay = -5 dB over 400 ms",
                        'chant = "Test" every 5 bars at 1x', 'chant = "Test" every 2 bars at 9x'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                oke.parse('B loops "call" in donor every 2 bars\n  carrier arp\n  ' +
                          invalid + '\nA leads LibraryMaster.full')

    def test_decay_holds_at_floor_and_retriggers_per_chord(self):
        from song_builder_desk import part_envelope
        part = dict(startBar=0, decayDb=-12, decayMs=1000)
        notes = [[0.], [.013], [.022], [1.5], [1.507], [1.75]]
        points = part_envelope(part, [0, 2, 4], notes, 4, first=True, next_start=4.2)
        times, gains = np.array(points).T
        self.assertTrue(np.all(np.diff(times) > 0))
        for at, db in [(.504, -6), (1.004, -12), (1.5, -12), (1.504, 0),
                       (1.75, -2.952), (1.754, 0), (4.1, -12), (4.2, 0)]:
            with self.subTest(at=at):
                self.assertAlmostEqual(20*np.log10(np.interp(at, times, gains)), db, delta=.02)
        adjacent = part_envelope(part, [0, 2, 4], notes, 2, first=True, next_start=2)
        self.assertGreater(adjacent[-1][0], adjacent[-2][0])
        self.assertLess(adjacent[-2][1], .8)
        self.assertEqual(adjacent[-1], (2, 1.))
        times, gains = np.array(part_envelope(dict(part, tailMs=900), [0, 2, 4], notes, 4, first=True)).T
        self.assertAlmostEqual(np.interp(4.85, times, gains), 10**(-12/20))
        self.assertAlmostEqual(np.interp(5.2, times, gains), 1.)

    def test_live_chant_change_finishes_cued_pass_and_waits_for_a_free_pickup(self):
        from chant_choice import splice
        from audience import READING_LINES
        def sheet(word, offset):
            rows, clips = [], []
            for i in range(READING_LINES+3):
                t = offset + i*2
                clips.append(("guide", 0, 2, t, t+2, t, t+2))
                for start in (t, t+1):
                    rows.append(([word], [[round(start*1000), round((start+1)*1000)]]))
            return dict(rows={"lead": rows}, recordedPhrases=clips)
        old, new = sheet("call", .25), sheet("answer", 0)
        result, end, start = splice(old, new, 1.5)
        self.assertGreaterEqual(end, 1.25+READING_LINES)
        self.assertGreater(start, end)
        self.assertEqual(result["rows"]["lead"][:READING_LINES+1], old["rows"]["lead"][:READING_LINES+1])
        self.assertEqual(result["rows"]["lead"][-1], new["rows"]["lead"][-1])
        self.assertEqual(splice(old, new, None)[0], new)
        with self.assertRaisesRegex(ValueError, "No complete chant"):
            splice(old, new, 999)
        # During a musical break, do not treat lines after the break as already cued.
        rest_old = dict(
            bpm=120,
            rows={"lead": [
                (["call"], [[1000, 3000]]),
                (["call"], [[20000, 22000]]),
                (["call"], [[22000, 24000]]),
            ]},
            recordedPhrases=[("guide", 0, 2, 1.0, 3.0, 1.0, 3.0), ("guide", 0, 2, 20.0, 24.0, 20.0, 24.0)],
        )
        rest_new = dict(
            bpm=120,
            rows={"lead": [
                (["answer"], [[1000, 3000]]),
                (["answer"], [[20000, 22000]]),
                (["answer"], [[30000, 32000]]),
            ]},
            recordedPhrases=[("guide", 0, 2, 1.0, 3.0, 1.0, 3.0), ("guide", 0, 2, 20.0, 22.0, 20.0, 22.0),
                             ("guide", 0, 2, 30.0, 32.0, 30.0, 32.0)],
        )
        _, end_break, start_break = splice(rest_old, rest_new, 5.0)
        self.assertEqual(end_break, 5.0)
        self.assertEqual(start_break, 20.0)

    def test_chart_rests_and_short_last_pass_use_musical_boundaries(self):
        import oke
        chart = Path(self.enterContext(tempfile.TemporaryDirectory())) / "master-arp.json"
        # The second entrance anticipates the downbeat. Keep the whole
        # preceding bar available for a sustained chord on another mic.
        chart.write_text('{"duration": 4, "events": [[0, [48]], [1, []], [2.95, [50]], [4, []]]}')
        with self.assertRaisesRegex(ValueError, "different durations"):
            oke.chart_track(chart, "arp", 5)
        arp = oke.chart_track(chart, "arp", 4)
        grid = [0., 1., 2., 3., 4.]
        pad = dict(notes=[[0, 4, 62, 100]])
        self.assertEqual(list(oke.runs(grid, [pad], [arp])), [(1, 3)])
        self.assertEqual(list(oke.runs(grid, [arp], [])), [(0, 1), (3, 4)])
        source = dict(bars=grid, title="Call", _stems={"guide": "recording.wav"},
                      leadWords=[dict(text="Call", start=0, end=1.5), dict(text="again", start=1.5, end=3)])
        section = oke.phrase(source, oke.Loop(1, "call again", "Call", 2))
        source["sections"] = [section]
        part = dict(mic=1, startBar=0, endBar=3, sourceSong="call", section=section["id"], repeat=True)
        backing = dict(bars=grid, seconds=4.)
        takes = list(oke.audio.recorded_phrases(backing, {"call": source}, [part], 1))
        self.assertEqual([row[3:] for row in takes], [(0., 2., 0., 2.), (2., 4., 2., 3.)])
        self.assertEqual(list(oke.audio._project(source, backing, part, section,
                                                [(a, b, w) for w, a, b in section["words"]])),
                         [(0., 1., "Call"), (1., 2., "again"), (2., 3., "Call")])

    def test_implicit_duet_and_single_window_share_one_recorded_clock(self):
        import oke
        from oke_recordings import RATE, prepare_turns, read, write
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        guide = write(folder / "voices.flac", .15*np.sin(np.arange(10*RATE)[:,None]*.08))
        # Seven uneven lines, including a held call across its answer and
        # three lines with no repeated accents. There is a pickup before bar 2.
        source = dict(title="Test", bars=[0., 2., 4., 6., 8., 10.], sections=[], _stems={"guide":guide},
                      leadWords=[dict(text=f"word{i}", start=a, end=b, line=i)
                                 for i,(a,b) in enumerate([(1.8,3.6), (2.8,3.7), (3.8,4.6), (4.8,5.6),
                                                           (5.9,7.5), (7.4,7.9), (8.3,9.7)])])
        lead = dict(bars=[i*2.5 for i in range(10)], seconds=22.5)
        projections = []
        for singers in ("C + D loop", "C loops"):
            text = f'{singers} "word0" ... "word6" in Test\n  carrier piano\nA leads Master.full'
            _, _, (loop,), _ = oke.parse(text)
            section = oke.phrase(source, loop)
            self.assertEqual(section["cycleBars"], 4)
            parts = []
            for mic, lane in oke.aligned_sections(source, section, loop, lead):
                source["sections"].append(lane)
                parts.append(dict(mic=mic, section=lane["id"], sourceSong="donor", startBar=1, endBar=9,
                                  repeat=True))
            score = oke.audio.compile_draft(lead, {"donor": source | {"voices":[{"id":"v"}]}},
                                            {"leadLayout":"shared","parts":[dict(p, voice="v") for p in parts]}, words_only=True)
            words = score["words"]
            self.assertEqual([w["text"] for w in words], [f"word{i}" for i in range(7)] * 2)
            self.assertEqual([w["mic"] for w in words], ([2,3,2,3,2,3,2]*2 if loop.partner else [2]*14))
            self.assertGreater(words[0]["end"], words[1]["start"])
            self.assertAlmostEqual(words[0]["start"], 2.25)
            self.assertAlmostEqual(words[7]["start"] - words[0]["start"], 10.)
            projections.append([(w["start"], w["end"]) for w in words])
        self.assertEqual(projections[0], projections[1])
        prepare_turns(source, folder)
        call, reply, solo = (read(source["_stems"][s["clips"][0]["stem"]], 1)
                             for s in source["sections"])
        np.testing.assert_allclose(call+reply, solo, atol=2/32768)
        self.assertGreater(float(np.max(abs(reply))), .01)

    def test_duet_keeps_pickups_and_unstretched_answer_on_independent_mics(self):
        import oke
        # Source has 2.4 s bars. Two beats on the backing last just 1 s.
        # The release of the call overlaps the answer in one mono file.
        source = dict(title="Test", bars=[0., 2.4, 4.8, 7.2], sections=[], _stems={"guide":"mono.wav"},
                      leadWords=[dict(text=word, start=a, end=b, line=i)
                                 for i, word, a, b in [(0, "a", 2.1, 2.4), (0, "call", 2.4, 4.7),
                                                        (1, "an", 3.4, 3.6), (1, "answer", 3.6, 4.4)]])
        lead = dict(bars=[0., 2., 4., 6., 8.], seconds=8.)
        loop = oke.Loop(2, "a call ... answer", "Test", 1, partner=1, align=("call", "answer"), spacing=2)
        section = oke.phrase(source, loop)
        parts = []
        for mic, lane in oke.aligned_sections(source, section, loop, lead):
            source["sections"].append(lane)
            parts.append(dict(mic=mic, startBar=1, endBar=3, section=lane["id"], sourceSong="donor",
                              pickup=min(0., lane["clips"][0]["offset"]), repeat=True))
            words = [(a, b, w) for w, a, b in lane["words"]]
            cues = list(oke.audio._project(source, lead, parts[-1], lane, words))
            self.assertEqual([w for _, _, w in cues], (["a", "call"] if mic == 2 else ["an", "answer"]) * 2)
            np.testing.assert_allclose([a for a, _, _ in cues],
                                       [1.7, 2., 3.7, 4.] if mic == 2 else [2.8, 3., 4.8, 5.])
            takes = list(oke.audio.recorded_phrases(lead, {"donor": source}, parts, mic))
            self.assertEqual(len(takes), 2)
            for _, at, length, a, b, lo, hi in takes:
                self.assertAlmostEqual(length, b - a)
                self.assertAlmostEqual(hi - lo, length)
                self.assertAlmostEqual(at, 2.1 if mic == 2 else 3.4)
                self.assertAlmostEqual(length, 2. if mic == 2 else 1.)

    def test_earlier_final_answer_moves_recording_and_words_together_on_each_pass(self):
        import oke
        text = ('C + D loop "go cue" ... "final hit" in Duo every 2 bars\n'
                '  carrier piano\n  align "cue" + "hit" on beats 1, 3, 5, 6\nA leads Song.full')
        _, _, (loop,), _ = oke.parse(text)
        source = dict(title="Duo", bars=[0., 2., 4., 6., 8.], sections=[], _stems={"guide": "take.wav"})
        words = []
        for i, (pickup, accent) in enumerate([("go", "cue"), ("more", "cue"), ("next", "hit"), ("final", "hit")]):
            t = 1.0 + i
            words.extend([[pickup, t-.2, t-.02], [accent, t, t+.35]])
        section = dict(id="turns", originPhase=0, cycleBars=2, words=words, lineStarts=[0, 2, 4, 6])
        # Use unequal beat lengths so a fixed time offset cannot pass this check.
        pulses = [0., .74, 1.54, 2.33, 3.1, 3.92, 4.7, 5.46,
                  6.2, 6.94, 7.77, 8.55, 9.33, 10.03, 10.88, 11.65, 12.4]
        lead = dict(bars=pulses[::4], seconds=pulses[-1], timing=dict(starts=[0, 4, 8, 12, 16], pulses=pulses))
        for mic, lane in oke.aligned_sections(source, section, loop, lead):
            source["sections"].append(lane)
            part = dict(mic=mic, startBar=0, endBar=4, section=lane["id"], sourceSong="duo")
            cues = list(oke.audio._project(source, lead, part, lane, [(a,b,w) for w,a,b in lane["words"]]))
            takes = list(oke.audio.recorded_phrases(lead, {"duo":source}, [part], mic))
            expected = [0., 3.1, 6.2, 9.33] if mic == 2 else [1.54, 3.92, 7.77, 10.03]
            np.testing.assert_allclose([a for a, _, w in cues if w in loop.align], expected, atol=1e-9)
            np.testing.assert_allclose([take[3]+.2 for take in takes], expected, atol=1e-9)
            np.testing.assert_allclose([take[2] for take in takes], [.55]*4)
        for invalid in ("1, 3, 5", "1, 3, 5, 9", "1, 3, 5, 5"):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "beat"):
                _, _, (bad,), _ = oke.parse(text.replace("1, 3, 5, 6", invalid))
                list(oke.aligned_sections(source, section, bad, lead))

    def test_recorded_reply_and_cue_follow_each_performed_bar(self):
        import oke
        source = dict(title="Duo", bars=[0., 2., 4., 6.], sections=[], _stems={"guide":"guide"},
                      leadWords=[dict(text=w, start=a, end=b, line=i)
                                 for i, w, a, b in [(0, "call", 0, .5), (1, "the", 1.8, 2),
                                                    (1, "answer", 2, 2.6)]])
        lead = dict(bars=[0.,1.8,4.,6.,8.], seconds=8.)
        loop = oke.Loop(2, "call ... answer", "Duo", 2, partner=3, align=("call","answer"),
                        spacing=4, during=(0,4))
        section = oke.phrase(source,loop)
        _, lane = list(oke.aligned_sections(source,section,loop,lead))[1]
        source["sections"].append(lane)
        p = dict(mic=3,startBar=0,endBar=4,section=lane["id"],sourceSong="s",repeat=True)
        projected = list(oke.audio._project(source,lead,p,lane,[(a,b,w) for w,a,b in lane["words"]]))
        takes = list(oke.audio.recorded_phrases(lead,{"s":source},[p],3))
        np.testing.assert_allclose([a for a,_,_ in projected], [1.6,1.8,5.8,6.])
        np.testing.assert_allclose([t[3] for t in takes], [1.6,5.8])
        # The same saved turn can be sung to the source melody in the builder.
        # Only one held note spans both reply words. Exclude the caller's note.
        p["mode"] = "singer"
        voice = {"id":"v", "notes":[(0.,.5,60,100),(1.8,2.6,65,100)]}
        events = list(oke.audio._note_events(lead, {}, [(p,source,lane,voice)], 0, 8))
        np.testing.assert_allclose([e["start"] for e in events], [1.6,5.8])
        np.testing.assert_allclose([e["end"] for e in events], [2.4,6.6])

    def test_duet_reads_forward_for_six_or_fourteen_bars_until_the_arp_is_back(self):
        import oke
        from oke_recordings import RATE, prepare_turns, write, read
        example = Path(__file__).resolve().parents[1] / "examples/sweet-dreams-through.oke"
        _, _, (_, duet), _ = oke.parse(example.read_text())
        self.assertEqual((duet.mic, duet.partner, duet.rests, duet.period), (2, 3, "arp", None))
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (folder / "songs").mkdir()
        signal = np.random.default_rng(3).uniform(-.1, .1, (17*RATE, 1))
        guide = write(folder / "donor.flac", signal)
        # The source runs slower and the caller finishes a line after the reply starts.
        words = [dict(text="call" if i == 0 else str(i), start=i+.85, end=i+1.6, line=i)
                 for i in range(15)]
        words.insert(2, dict(text="held", start=1.9, end=2.2, line=0))
        donor = dict(id="donor", title="Donor", bars=list(range(18)), leadWords=words,
                     sections=[], voices=[dict(id="voice", notes=[])], _stems={"guide": guide})
        grid = [i*.8 for i in range(24)]
        pad = dict(id="pad", label="pad", notes=[[0., grid[-1], 52, 90]])
        arp = dict(id="arp", label="arp", notes=[[grid[i], grid[i+1], 72, 100] for i in (0,7,22)])
        song = dict(id="song", title="Song", bars=grid, seconds=grid[-1], arrangement="score",
                    sections=[], parts=[arp, pad], _stems={"guide": guide, "drums": guide})
        library = {"song": song, "donor": donor}
        for name in library:
            (folder / "songs" / (name + ".json")).touch()
        text = ('C + D sing "call" ... in Donor\n  carrier pad\n  when arp rests\n'
                '  align downbeat\nA leads Song.full')
        with patch.object(oke.audio, "catalog", return_value=library.values()), \
                patch.object(oke.audio, "load_song", side_effect=lambda zone, key: library[key]):
            draft, sources = oke.arrange(text, "Duet", folder)
        prepare_turns(donor, folder)
        score = oke.audio.compile_draft(song, sources, draft)
        for mic in (2, 3):
            parts = [p for p in draft["parts"] if p["mic"] == mic]
            self.assertEqual([(p["startBar"], p["endBar"], p["repeat"]) for p in parts],
                             [(1, 7, False), (8, 22, False)])
            takes = list(oke.audio.recorded_phrases(song, sources, parts, mic))
            self.assertEqual(len(takes), 2)
            for take, (first, end) in zip(takes, [(1, 7), (8, 22)]):
                path, _, length, _, _, a, b = take
                self.assertAlmostEqual(a, grid[first] - .15*.8)
                self.assertAlmostEqual(b, grid[end] - .4*.8)
                cues = [w for w in score["words"] if w["mic"] == mic and a <= w["start"] < b]
                selected = [w for w in words if w["line"] < end-first and w["line"] % 2 == mic-2]
                self.assertEqual([w["text"] for w in cues], [w["text"] for w in selected])
                np.testing.assert_allclose([w["start"] for w in cues],
                                           [grid[first] + (w["start"]-1)*.8 for w in selected])
                samples = read(path, 1)[:, 0]
                self.assertLessEqual(abs(len(samples) - round(length*RATE)), 1)
                self.assertGreater(samples[-RATE//4:].std() if mic == 3 else samples[:RATE//4].std(), .01)
            # A saved take switched to singer mode uses only its own turns.
            lane = oke.audio.find_section(donor, parts[0]["section"])
            notes = [(1., 1.5, "call"), (2.3, 2.6, "reply")]
            projected = list(oke.audio._project(donor, song, parts[0], lane, notes, notes=True))
            self.assertEqual([n for _, _, n in projected], ["call" if mic == 2 else "reply"])
            self.assertAlmostEqual(projected[0][0], grid[1] + (notes[mic-2][0]-1)*.8)

    def test_short_reply_returns_the_held_tail_to_the_caller(self):
        from oke_recordings import RATE, distribute_turns
        signal = np.random.default_rng(23).uniform(-.1, .1, RATE-1).astype("f4")
        blue, green = distribute_turns(signal, [(0., .1, 1.), (.4, .5, .7)])
        np.testing.assert_allclose(blue + green, signal, atol=1e-7)
        np.testing.assert_array_equal(blue[3*RATE//4:], signal[3*RATE//4:])
        self.assertGreater(green[RATE//2:3*RATE//5].std(), .005)

    def test_shared_recording_retains_the_vowel_beneath_the_answer(self):
        from oke_recordings import RATE, prepare_turns, write, read
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        # A sustained band continues below a different, pulsing response.
        t = np.arange(2*RATE)/RATE
        hold = .24*np.sin(2*np.pi*700*t)
        reply = .14*np.sin(2*np.pi*410*t)*(t>=1)*(.8+.2*np.cos(2*np.pi*6*t))
        mixed = write(folder/"shared.flac", (hold + reply)[:, None])
        overlap = [.25, 1., 2.]
        a = dict(start=0., end=1.7, release=2., hold=overlap)
        b = dict(start=1., end=2., reply=overlap)
        source = dict(_stems={"guide": mixed}, sections=[dict(id="turns", clips=[a,b])])
        prepare_turns(source, folder)
        blue, green = [read(source["_stems"][clip["stem"]], 1)[:,0] for clip in (a, b)]
        self.assertEqual((len(blue),len(green)),(round(1.7*RATE), RATE))
        self.assertGreater(blue[-RATE//4:].std(), .12)
        self.assertGreater(np.corrcoef(green,reply[RATE:])[0,1], .98)
        self.assertLess(abs(np.corrcoef(green,hold[RATE:])[0,1]), .05)

    def test_continuous_passages_keep_releases_in_both_repeats(self):
        from oke_recordings import RATE, continuous, read, write
        from scipy.io.wavfile import write as wav
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        samples = np.random.default_rng(7).uniform(-.08, .08, 6*RATE).astype("f4")
        wav(folder/"clean-vocal.wav", RATE, samples)
        (folder/"guide-timing.json").write_text("[[[1500,1900]],[[3000,3500]]]")
        silent = write(folder/"gated.flac", np.zeros((10*RATE,1)))
        song = dict(bars=list(range(11)), seconds=10., _stems={"guide":silent},
                    leadWords=[dict(text="phrase", start=t, end=t+.3, line=i)
                               for i,t in enumerate([1.5,3.,6.5,8.])])
        continuous(song, folder, [[1.,1,4.,4],[1.,6,4.,9]], 0., folder)
        out = read(song["_stems"]["guide"], 1)[:,0]
        for i in (2,7):  # silent in the old guide, well past the last word cue
            self.assertGreater(out[RATE*i:RATE*i+RATE//2].std(),.03)
        np.testing.assert_allclose(out[2*RATE:3*RATE],out[7*RATE:8*RATE], atol=1e-5)
        self.assertFalse(out[4*RATE:6*RATE].any())

    def test_continuous_guide_and_original_bed_span_sparse_bars_without_line_gates(self):
        import json
        import oke_recordings as recording
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        # A continuous noise recording makes an accidental cut, repeated
        # syllable or late restart detectable by exact sample comparison.
        rng = np.random.default_rng(4)
        rate = recording.RATE
        x = rng.uniform(-.1, .1, (6*rate, 1)).astype("f4")
        soundtrack = np.tile(x, (1, 2))
        from scipy.io.wavfile import write
        write(folder / "backing.wav", rate, soundtrack)
        stems = {k: recording.write(folder / (k+".flac"), np.zeros_like(track))
                 for k, track in [("guide", x), ("drums", soundtrack)]}
        data = folder / "chants-lbd/sources/Master"
        data.mkdir(parents=True)
        write(data / "clean-vocal.wav", rate, x)
        (data / "guide-timing.json").write_text(json.dumps([[[1100, 1200]], [[2700, 2800]], [[5100, 5200]]]))
        lead = dict(title="Master", seconds=6., bars=[0., 1., 2., 3., 4., 5., 6.], _stems=stems,
                    leadWords=[dict(text="Same", line=i, start=a, end=a+.1) for i,a in enumerate([1.1, 2.7, 5.1])])
        import oke
        import oke_sounds
        _, _, _, levels = oke.parse('A leads Master.full\n  continuous guide 1s at bar 1 to 5s at bar 5\n'
                                     '  at "Same" #2\n    delay = on\n  at bar 4\n    reverb = 18%')
        draft = dict(okeLevels=levels, parts=[])
        draft["micCues"] = oke_sounds.timeline(lead, draft, {}, [])
        self.assertAlmostEqual(draft["micCues"][0]["time"], 2.7)
        recording.prepare(lead, dict(continuous=[[1., 1, 5., 5]], interpolate=["Same", 2], backing=[1, 5]),
                          folder, folder)
        self.assertAlmostEqual(lead["leadWords"][1]["start"], 3.1)
        oke_sounds.follow_guide(draft, lead)
        self.assertEqual(draft["micCues"][0]["time"], 3.)
        self.assertAlmostEqual(draft["micCues"][1]["time"], 3.1)
        self.assertTrue(draft["micCues"][1]["values"]["delay.enabled"])
        guide = recording.read(stems["guide"], 1)
        bed = recording.read(stems["performance"], 2)
        for sample in (2, 3, 4):
            span = slice(sample*rate, sample*rate + rate//2)
            np.testing.assert_allclose(bed[span], soundtrack[span], atol=1e-6)
            self.assertGreater(guide[span].std(), .03)
        self.assertFalse(np.any(bed[:rate]) or np.any(bed[5*rate:]))
        self.assertGreater(guide[5*rate:].std(), .03)
        self.assertFalse(np.any(recording.read(stems["drums"], 2)))

    def test_example_rejects_an_ambiguous_edition_or_unknown_instruction(self):
        import oke
        text = (Path(__file__).resolve().parents[1] / "examples/sweet-dreams.oke").read_text()
        lead, charts, loops, levels = oke.parse(text)
        self.assertEqual((lead, charts), ("SweetDreams", {"arp": "sweet-dreams-arp"}))
        self.assertEqual((loops[0].period, loops[1].period, loops[1].rests), (4, 2, "arp"))
        self.assertEqual((levels["drums"], levels["guide"]), (-10, 3))
        self.assertEqual([loop.vocal for loop in loops], [0, 0])
        self.assertEqual(len(levels["continuous"]), 5)
        self.assertEqual((loops[0].recording, loops[0].mic, loops[0].partner), ("Technologic", 1, 0))
        self.assertEqual((loops[1].recording, loops[1].mic, loops[1].partner, loops[1].spacing),
                         ("GetLow", 2, 3, 2))
        with self.assertRaisesRegex(ValueError, "Unsupported loop setting"):
            oke.parse(text.replace("when arp rests", "when arp maybe"))
        editions = [dict(id=key, title="Sweet Dreams") for key in ("first", "second")]
        with patch.object(oke.audio, "catalog", return_value=editions):
            with self.assertRaisesRegex(ValueError, "unique local recording"):
                oke.arrange(text, "Test", Path("."))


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
        self.wait_for(lambda: any(vid == self.version["id"] for vid, _, _ in self.desk.versions.options("fixture")))
        q.enqueue("fixture")
        q.entries[-1]["version"] = self.version["id"]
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

    def test_robot_dial_controls_the_native_dry_path_and_reloads_per_version(self):
        from desk import TAL_VOCODER
        d = self.desk
        sources = self.store.sources(self.version["id"])
        parts = [dict(part, robotVocal=.45, mode="hold", delay=None) for part in self.version["parts"]]
        self.version = self.store.save(dict(self.version, parts=parts), sources)
        self.choose()
        d.audio.call("backing_enabled", False)
        key = "mic.1.vocoder.0"
        dial = d.chains_view.mic_chains[0].dials[key]
        self.assertEqual(dial.get_value(), 55)
        d.tab_audio.clicked()
        self.assertTrue(dial.get_mapped())
        # A noise probe identifies any original mic mixed with the carrier.
        probe = np.random.default_rng(32).normal(0, .05, 48000).astype("f4")
        def measure(value):
            dial.set_value(value)
            result = self.render(0, True, seconds=1, recording=probe)
            span = slice(6000, 22500)
            self.assertGreater(result[span].std(), .0005)
            return abs(np.corrcoef(probe[span],result[span])[0,1])
        self.assertGreater(measure(0), .94)
        self.assertLess(measure(100), .08)
        self.assertEqual(d.vocoder_panels[0].controls[0].get_value(), 100)
        self.assertEqual(d.vocoder_panels[1].controls[0].get_value(), 55)
        d.voice(0, TAL_VOCODER)
        source = d.chains_view.mic_chains[0].dials["mic.1.tal_source_level"]
        self.assertEqual(source.get_value(), 0)
        source.set_value(15)
        self.assertEqual(d.strips[0]["tal_source_level"], 15)
        d.voice(0, 1)
        self.assertNotIn("mic.1.tal_source_level", d.chains_view.mic_chains[0].dials)
        d.load_built_version(self.version["id"])
        self.wait_for(lambda: d.preparing_version is None and d.ready)
        self.assertEqual(d.chains_view.mic_chains[0].dials[key].get_value(), 100)
        self.assertEqual(d.strips[0]["tal_source_level"], 15)

    def test_separate_carrier_vst3_plays_score_into_tal_and_tail_releases(self):
        from desk import TAL_VOCODER
        from tal_controls import installed_instruments
        root = Path(__file__).resolve().parents[1]
        sdk = subprocess.check_output([root / "scripts/install-tal-vst3", "--headers"], text=True).strip()
        bundle = self.store.path.parent / "Carrier test.vst3"
        lib = bundle / "Contents/x86_64-linux/Carrier test.so"
        lib.parent.mkdir(parents=True)
        subprocess.run(["g++", "-std=c++17", "-shared", "-fPIC", "-I" + sdk,
                        root / "tests/carrier_instrument.cpp", "-o", lib], check=True)
        # The synth menu offers the synth, not an effect or a bundle that will not load.
        home = self.store.path.parent / "home"
        (home / ".vst3/Broken.vst3/Contents/x86_64-linux").mkdir(parents=True)
        (home / ".vst3/Broken.vst3/Contents/x86_64-linux/Broken.so").write_bytes(b"not a library")
        (home / ".vst3/Carrier test.vst3").symlink_to(bundle)
        (home / ".vst3/TAL-Vocoder-2.vst3").symlink_to(root / "build/tal-vst3/TAL-Vocoder-2.vst3")
        with patch.object(Path, "home", return_value=home):
            listed = installed_instruments(self.desk.audio.lib._name)
        self.assertEqual([p.stem for p in listed if p.is_relative_to(home)], ["Carrier test"])
        sources = self.store.sources(self.version["id"])
        parts = [dict(p, mode="hold", robotVocal=0., delay=None) for p in self.version["parts"]]
        self.version = self.store.save(dict(self.version, parts=parts, oke="// Synth rehearsal"), sources)
        self.choose()
        d = self.desk
        d.tab_audio.clicked()
        d.audio.call("backing_enabled", False)
        self.assertEqual(d.strips[0]["voice"], TAL_VOCODER)
        chain = d.chains_view.mic_chains[0]
        modules = [w.get_name() for w in chain.strip.get_children()]
        start = modules.index("chain.mic.1.synth")
        self.assertEqual(modules[start:start+3], ["chain.mic.1.synth", "chain.mic.1.voice", "chain.mic.1.envelope"])
        synth, voice = chain.strip.get_children()[start:start+2]
        tal = d.tal_panels[0]
        self.assertTrue(chain.dials[tal.by_name[b"sawvolume"].get_name()].is_ancestor(synth))
        self.assertTrue(chain.dials[tal.by_name[b"enveloperelease"].get_name()].is_ancestor(voice))
        chain.dials["mic.1.tal_source_level"].set_value(0)
        chain.dials["mic.1.vocoder.7"].set_value(0)
        tal.by_name[b"enveloperelease"].set_value(.9)
        tal.by_name[b"chorus"].set_value(0)
        with patch.object(Gtk.MessageDialog, "run"):
            chain._choose_instrument(str(bundle))
        self.assertEqual(tal.instrument, bundle)
        self.assertIsNone(d.tal_panels[1].instrument)
        self.assertEqual([title for title, _ in tal.instrument_dials], ["Octave"])
        # A failed replacement keeps the previous instrument playing.
        with self.assertRaises(ValueError):
            tal.select_instrument(bundle.parent / "missing.so")
        self.assertEqual(tal.instrument, bundle)
        t = np.arange(48000) / 48000
        mic = (.15*np.sin(2*np.pi*190*t) + .07*np.sin(2*np.pi*380*t)).astype("f4")
        def pitch(pcm):
            sample = pcm[4800:24000]
            self.assertGreater(sample.std(), .0001)
            return np.argmax(abs(np.fft.rfft(sample * np.hanning(len(sample))))) * 48000 / len(sample)

        self.assertAlmostEqual(pitch(self.render(0, True, recording=mic)), 130.81, delta=4)
        tal.instrument_dials[0][1].set_value(1)
        self.assertAlmostEqual(pitch(self.render(0, True, recording=mic)), 261.63, delta=4)
        # The carrier is never a backing track, even when it has a held note.
        self.assertLess(self.render(0, True, recording=np.zeros_like(mic))[4800:].std(), .00001)
        mic[14400:] = 0
        short = self.render(0, True, recording=mic)
        chain.dials["mic.1.notes.tailMs"].set_value(300)
        long = self.render(0, True, recording=mic)
        self.assertGreater(long[16800:19200].std(), .0001 + 2*short[16800:19200].std())
        self.assertLess(long[33600:].std(), .00001)
        chain._choose_instrument("")
        self.assertIsNone(tal.instrument)
        self.assertIn(tal.by_name[b"sawvolume"].get_name(), chain.dials)
        self.assertGreater(self.render(0, True, recording=mic)[4800:9600].std(), .0001)
        # The MIDI part ends at two seconds. Let the chord ring into the rest
        # even with a continuous vocal. No subsequent words can reopen it.
        held = (.12*np.sin(2*np.pi*190*np.arange(3*48000)/48000)).astype("f4")
        tail = chain.dials["mic.1.notes.tailMs"]
        tail.set_value(2)
        short = self.render(0, True, recording=held)
        tail.set_value(400)
        long = self.render(0, True, recording=held)
        self.assertGreater(long[98400:100800].std(), .0001 + 2*short[98400:100800].std())
        self.assertLess(long[120000:].std(), .00001)

    def test_robot_mics_load_tal_keep_edits_per_take_and_restore_the_room(self):
        from desk import TAL_VOCODER
        d = self.desk
        sources = self.store.sources(self.version["id"])
        parts = [dict(p, mode="hold", robotVocal=0., delay=None) for p in self.version["parts"]]
        first = self.store.save(dict(self.version, parts=parts, oke="// Arp rehearsal"), sources)
        second = self.store.save(dict(first, name="Another take"), sources)

        def load(version):
            d.load_built_version(version["id"])
            self.wait_for(lambda: d.preparing_version is None and d.ready)
            self.assertEqual(d.version_rack.scope, version["id"])

        red = d.tal_panels[0]
        chorus = next(i for i,p in enumerate(red.params) if p.name == b"chorus")
        red.apply_parameter(chorus, .15)
        original = dict(red.saved)
        # Older sessions captured all dials, even untouched native defaults.
        d.session.setdefault("version_sounds", {})[first["id"]] = {
            "mic.1.vocoder.0": 100, "mic.1.tal_source_level": 0,
            "mic.3.vocoder.0": 81, "mic.3.tal_source_level": 17,
        }
        load(first)
        self.assertEqual([m["voice"] for m in d.strips], [TAL_VOCODER]*3+[0])
        self.assertEqual([(m["vocoder"][0],m["tal_source_level"]) for m in d.strips],
                         [(73,24),(71,26),(81,17),(100,0)])
        self.assertEqual(red.value(chorus), 1.)
        self.assertAlmostEqual(d.tal_panels[1].value(chorus), .686)
        d.tab_audio.clicked()
        self.assertTrue(d.chains_view.mic_chains[0].dials["mic.1.tal_source_level"].get_mapped())
        # The native TAL return must be audible with no direct voice or backing.
        d.audio.call("backing_enabled", False)
        d.chains_view.mic_chains[0].dials["mic.1.tal_source_level"].set_value(0)
        self.assertGreater(self.render(0, True, seconds=1)[4800:12000].std(), .0001)
        red.apply_parameter(chorus, .42)
        d.chains_view.mic_chains[0].dials["mic.1.vocoder.0"].set_value(0)
        d.voice(1, 1)
        load(second)
        self.assertEqual(red.value(chorus), 1.)
        self.assertEqual(d.strips[0]["tal_source_level"], 24)
        self.assertEqual(d.strips[1]["voice"], TAL_VOCODER)
        self.assertEqual(d.strips[2]["tal_source_level"], 23)
        # A temporary plug-in outage must leave an audible native blend.
        # The chosen native voice on Blue still has its own saved mix.
        call = d.audio.call
        def offline(name, *args):
            return 0 if name == "tal_ready" else call(name, *args)
        with patch.object(d.audio, "call", side_effect=offline):
            load(first)
            self.assertEqual(d.strips[0]["voice"], 1)
            self.assertEqual(d.strips[0]["vocoder"][0], 100)
            self.assertEqual(d.strips[1]["vocoder"][0], 71)
            load(self.version)
        load(first)
        self.assertAlmostEqual(red.value(chorus), .42)
        self.assertEqual(d.strips[0]["tal_source_level"], 0)
        self.assertEqual(d.strips[0]["vocoder"][0], 0)
        self.assertEqual(d.strips[1]["voice"], 1)
        load(self.version)
        self.assertEqual(red.saved, original)
        self.assertEqual(d.strips[0]["voice"], 1)
        self.assertEqual(d.strips[0]["tal_source_level"], 0)
        explicit = [dict(p, voicePreset="desk-clear") for p in parts]
        load(self.store.save(dict(first, parts=explicit), sources))
        self.assertEqual(d.strips[0]["voice"], 1)
        self.assertEqual(d.strips[0]["vocoder"][0], 100)

    def test_chant_choice_changes_words_and_test_recording_on_one_running_version(self):
        from copy import deepcopy
        import oke
        master = self.store.sources(self.version["id"])["fixture"]
        master.update(sections=[], bars=[i/4 for i in range(17)],
                      leadWords=[dict(text="Lead", start=3.25, end=3.9, line=0)],
                      parts=[dict(id="arp", label="Arp", notes=[[0.,4.,60,100]])])
        def donor(key, title, start):
            return dict(master, id=key, title=title, voices=[dict(id="voice", notes=[[0.,4.,70,100]])],
                        leadWords=[dict(text=title, start=start, end=start+.5, line=0)])
        choices = {"donor":donor("donor","Call",.5), "reply":donor("reply","Reply",3.5)}
        zone = self.store.path.parent/"zone"
        (zone/"songs").mkdir(parents=True)
        for key in choices:
            (zone/"songs"/(key+".json")).touch()
        master.update(id="playlist-fixture", playlist=True, revision="1")
        path = zone/"choice.oke"
        path.write_text("""list Parts
  "Call" in donor every 2 bars
  "Reply" in reply every 4 bars
? Chant = Parts
B loops $Chant
  carrier = "Arp"
  align downbeat
  wet = 100%
  tal.source = 27%
  tal.wet = 66%
  at bar 5
    reverb = 34%
A leads playlist-fixture.full
""")
        with patch.dict(os.environ, KARAOKE_MIDI_ZONE=str(zone)), \
                patch.object(oke.audio,"catalog",return_value=choices.values()), \
                patch.object(oke.audio,"load_song",side_effect=lambda _, key: deepcopy(choices[key])), \
                patch.object(oke.FinishedRecordings,"load",return_value=master):
            version = oke.save_performance(path,"Options")
        from song_builder import Builder, validate
        builder = Builder(zone,self.store.path)
        lead, frozen = builder.resolve(version)
        release = deepcopy(frozen)
        reply = next(s for s in release["reply"]["sections"] if "chantOffset" in s)
        reply["cycleBars"] = 20
        with self.assertRaisesRegex(ValueError,"No complete pass of Reply"):
            validate(version,lead,release)
        self.assertEqual(len(self.store.list_versions("playlist-fixture")),1)
        version = self.store.save(dict(version,name="Reopened"), frozen)
        self.assertIn("reply",self.store.sources(version["id"]))
        d = self.desk
        d.load_built_version(version["id"])
        self.wait_for(lambda: d.ready and d.preparing_version is None)
        # Chant selector lives in Red's mic chain (Audio Chains), not in the top bar.
        self.assertTrue(d.chant_choice.is_enabled(0))
        self.assertEqual(d.chant_choice.active_label(0), "Call")
        self.assertEqual(d.chant_choice.arrangement_options(0), ["Call", "Reply"])
        from desk import TAL_VOCODER
        self.assertEqual([s["voice"] for s in d.strips], [TAL_VOCODER, 1, 1, 0])
        self.assertEqual(d.strips[0]["tal_source_level"], 27)
        d.audio.call("transport", 0, 0)
        red = d.strips[0]["lyrics"]
        old = d.songs[red]
        self.assertEqual(old["rows"]["lead"][0][0], ["Call"])
        with patch.object(d, "open_audio", return_value=True):
            d.test.all_button.clicked()
            self.wait_for(lambda: not any(d.test.pending))
        self.assertTrue(d.audio.call("playing"))
        d.chant_choice.select(0, "arrangement", "Reply")
        self.wait_for(lambda: d.chant_choice.selected == "Reply")
        rows = d.songs[red]["rows"]["lead"]
        self.assertEqual(rows[0][0], ["Call"])
        self.assertEqual(rows[-1][0], ["Reply"])
        start = next(times[0][0] for words,times in rows if words == ["Reply"])
        self.assertEqual(old["checkBars"][:2], (0, 2))
        first, last, _ = d.songs[red]["checkBars"]
        self.assertEqual((first, last), (start//250, start//250+4))
        self.assertEqual(d.sections.repeats[0].end, .5)
        self.assertEqual(d.sections.repeats[-1].start, 3.)
        pcm = d.test.dry_sources[red]
        self.assertFalse(np.any(pcm[:start*48]))
        self.assertTrue(np.any(pcm[start*48:]))
        # The picked chant is as loud as any other test vocal.
        from test_singing import at_singing_level
        np.testing.assert_allclose(abs(at_singing_level(pcm)).max(), abs(pcm).max(), rtol=.06)
        self.assertTrue(d.audio.call("playing"))
        d.audio.call("transport", 0, 0)
        d.chant_choice.select(0, "arrangement", "Call")
        self.wait_for(lambda: d.chant_choice.selected == "Call")
        d.seek_to(1.5)
        before = d.backing
        gold = d.test.dry_sources[d.strips[3]["lyrics"]]
        self.assertFalse(np.any(d.test.dry_sources[red]))
        d.chant_choice.select(0, "arrangement", "Reply")
        self.wait_for(lambda: d.chant_choice.selected == "Reply")
        self.assertEqual(d.songs[red]["rows"]["lead"][0][0], ["Reply"])
        self.assertEqual(d.songs[red]["builderNotes"], old["builderNotes"])
        self.assertTrue(np.any(d.test.dry_sources[red]))
        self.assertIs(d.test.dry_sources[d.strips[3]["lyrics"]], gold)
        self.assertIs(d.backing, before)
        self.assertEqual(d.strips[0]["voice"], TAL_VOCODER)
        self.assertEqual(d.strips[0]["vocoder"][0], 66)
        self.assertEqual(d.strips[0]["tal_source_level"], 27)
        self.assertEqual(d.strips[0]["reverb"], 34)
        self.assertAlmostEqual(d.playhead_position(),1.5,places=3)
        self.assertEqual(d.sections.repeats[0].end, 1.)
        # The four visible replies end halfway through their fourth pass.
        # Keep the part before a live switch back to a two-bar chant.
        d.seek_to(0)
        d.audio.call("transport", 0, 1)
        d.chant_choice.select(0, "arrangement", "Call")
        self.wait_for(lambda: d.chant_choice.selected == "Call")
        self.assertEqual([(r.start, r.end) for r in d.sections.repeats[-2:]], [(3., 3.5), (3.5, 4.)])
        self.assertIn("bars 13–14", d.sections.repeats[-2].label)
        # Seeking after a live switch promotes the selected chant across the whole song immediately.
        self.assertTrue(d.chant_choice.spliced)
        d.seek_to(0.5)
        self.assertFalse(d.chant_choice.spliced)
        self.assertEqual(d.songs[red]["rows"]["lead"][0][0], ["Call"])
        self.assertEqual(d.sections.repeats[0].end, .5)
        d.audio.call("transport", 0, 0)
        d.chant_choice.select(0, "arrangement", "Reply")
        self.wait_for(lambda: d.chant_choice.selected == "Reply")
        d.seek_to(1.5)
        # The compact desk loops a whole passage. Switching chants inside a
        # loop keeps the same section, playhead, live knobs and other singers.
        d.sections.loop.clicked()
        span = d.sections.window_span
        d.vocoder_panels[0].source.set_value(19)
        d.audio.call("transport", 0, 1)
        d.chant_choice.select(0, "arrangement", "Call")
        self.wait_for(lambda: d.chant_choice.selected == "Call")
        self.assertIs(d.sections.window_span, span)
        self.assertEqual(d.sections.repeats[0].end, .5)
        self.assertEqual(d.strips[0]["tal_source_level"], 19)
        self.assertEqual(d.strips[0]["reverb"], 34)
        self.assertTrue(d.audio.call("playing"))
        d.sections.loop.clicked()
        self.assertEqual(len(self.store.list_versions("playlist-fixture")),2)
        d.test.buttons[3].set_active(False)
        d.load_built_version(version["id"])
        self.wait_for(lambda: d.ready and d.preparing_version is None)
        self.assertEqual(d.chant_choice.selected, "Call")
        with patch.object(d, "open_audio", return_value=True):
            d.test.buttons[0].clicked()
            self.wait_for(lambda: not d.test.pending[0])
        self.assertFalse(np.any(d.test.dry_sources[red]))
        d.load_built_version(self.version["id"])
        self.wait_for(lambda: d.ready and d.preparing_version is None)
        self.assertFalse(d.chant_choice.is_enabled(0))
        self.assertEqual(d.chant_choice.arrangement_options(0), [])

    def oke_fixture(self, repeat=""):
        # Use a real WAV from the fixture. Its only signal is the last .75 s.
        # After the save the desk can only recover it from the archived source.
        master = self.store.sources(self.version["id"])["fixture"]
        master.update(sections=[], bars=[i / 2 for i in range(9)], leadWords=[
            dict(text="Lead", start=3.25, end=3.9, line=0)])
        master["parts"] = [
            dict(id="arp", label="Arp", notes=[[0., 1.5, 48, 100], [3., 4., 48, 100]]),
            dict(id="pad", label="Pad", notes=[[0., 3., 62, 100]])]
        donor = dict(master, id="donor", title="Test chant", bars=[0., 1., 2., 3., 4.],
                     voices=[dict(id="voice", notes=[[3.25, 3.95, 72, 100]])],
                     leadWords=[dict(text="Call", start=3.25, end=3.52, line=0),
                                dict(text="and", start=3.52, end=3.65, line=0),
                                dict(text="echo", start=3.65, end=4., line=1)])
        songs = {"fixture": master, "donor": donor}
        zone = self.store.path.parent / "zone"
        (zone / "songs").mkdir(parents=True)
        for key in songs:
            (zone / "songs" / (key + ".json")).touch()
        path = zone / "alternative.oke"
        path.write_text("""// Two logical singers, with the backing on Gold.
B loops "call" ... "echo" in TestChant every 2 bars
  align first word
  carrier arp
  during = bars 1..3
B loops "call" ... "echo" in TestChant every 2 bars
  align first word
  carrier arp
  during = bars 7..8
  robot 45% vocal
C loops "call and echo" in donor every 1 bar
  align first word
  carrier pad
  when arp rests
A leads LibraryMaster.full
  drums -6 dB
""" + repeat)
        return songs, path

    def test_opening_fade_and_chord_strikes_follow_live_and_rehearsal_audio(self):
        from copy import deepcopy
        import oke
        songs, path = self.oke_fixture()
        path.write_text("""B loops "call" ... "echo" in TestChant every 2 bars
  align first word
  carrier arp
  fade_in = 2 bars
  strike = +6 dB over 200 ms
  voice = dry
  compressor = off
  limiter = -24 dB
  reverb = off
A leads LibraryMaster.full
  drums -6 dB
""")
        with patch.dict(os.environ, KARAOKE_MIDI_ZONE=str(path.parent)), \
                patch.object(oke.audio, "catalog", return_value=songs.values()), \
                patch.object(oke.audio, "load_song", side_effect=lambda _, k: deepcopy(songs[k])):
            self.version = oke.save_performance(path, "Plucked")
        self.assertEqual([p.get("fadeBars") for p in self.version["parts"]], [2, None])
        d = self.desk
        d.open_audio = lambda: True
        d.refresh_versions()
        self.choose()
        d.backing_mute.set_active(True)
        # The strike would be flattened if the limiter came after it.
        tone = (.06*np.sin(2*np.pi*450*np.arange(4*48000)/48000)).astype("f4")
        live = self.render(0, True, recording=tone)

        def level(signal, at, duration=.04):
            return signal[round(at*48000):round((at+duration)*48000)].std()

        full = level(live, 1.23)
        self.assertGreater(full, .005)
        self.assertAlmostEqual(level(live, .23)/full, .25**3, delta=.005)
        self.assertAlmostEqual(level(live, .48)/full, .5**3, delta=.015)
        # A rest and a repeated pitch should give a new strike without another fade.
        self.assertGreater(level(live, 3.005, .02), 1.65*full)
        self.assertAlmostEqual(level(live, 3.23)/full, 1., delta=.04)
        d.seek_to(0)
        d.test.buttons[0].set_active(True)
        self.wait_for(lambda: not any(d.test.pending))
        guide = self.play_frames(3.5)
        self.assertGreater(level(guide, 1.23), .001)
        self.assertLess(level(guide, .23), .12*level(guide, 1.23))
        self.assertGreater(level(guide, 3.23), .5*level(guide, 1.23))
        d.seek_to(.2)
        self.assertLess(level(self.play_frames(.1), .03), .12*level(guide, 1.23))

    def test_saved_library_chant_and_piano_decay_on_live_and_test_singers(self):
        from copy import deepcopy
        import chant_library
        import oke
        songs, path = self.oke_fixture()
        songs["fixture"]["parts"][0]["notes"] = [
            [0., 2., 48, 100], [0., 2., 55, 100], [2., 4., 48, 100]]
        saved = deepcopy(songs["donor"])
        saved.update(id="saved", title="Spoken")
        guide = path.parent / "spoken.wav"
        guide.write_bytes(Path(saved["_stems"]["guide"]).read_bytes())
        saved["_stems"]["guide"] = str(guide)
        songs["saved"] = saved
        (path.parent / "songs/saved.json").touch()
        entry = dict(id="saved-chant", label="Spoken", recording="saved", artist="Demo",
                     start=3.25, end=4., fillLines=[3.25, 3.625, 4.], lineStarts=[0],
                     words=[["Saved", 3.25, 3.5], ["response", 3.625, 3.97]])
        path.write_text("""B loops "call" ... "echo" in TestChant every 2 bars
  align first word
  carrier arp
  chant = "Spoken" every 2 bars at 1x
  strike = +6 dB over 100 ms
  decay = -12 dB over 1000 ms
  voice = dry
  compressor = off
  reverb = off
A leads LibraryMaster.full
  drums -6 dB
""")
        with patch.dict(os.environ, KARAOKE_MIDI_ZONE=str(path.parent)), \
                patch.object(chant_library, "catalog_entries", return_value=[entry]), \
                patch.object(oke.audio, "catalog", return_value=songs.values()), \
                patch.object(oke.audio, "load_song", side_effect=lambda _, k: deepcopy(songs[k])):
            self.version = oke.save_performance(path, "Ringing chords")
        guide.unlink()
        d = self.desk
        d.open_audio = lambda: True
        d.refresh_versions()
        self.choose()
        self.assertEqual(d.chant_choice.active_label(0), "Spoken")
        self.assertEqual(d.chant_choice.effective_bars(0), 2)
        self.assertEqual(d.chant_choice.effective_speed(0), 1.)
        song = d.songs[d.strips[0]["lyrics"]]
        self.assertEqual(song["rows"]["lead"][0][0], ["Saved", "response"])
        d.backing_mute.set_active(True)
        tone = (.04*np.sin(2*np.pi*450*np.arange(4*48000)/48000)).astype("f4")
        live = self.render(0, True, recording=tone)

        def level(signal, at):
            return signal[round(at*48000):round((at+.04)*48000)].std()

        self.assertGreater(level(live, .23), .005)
        self.assertAlmostEqual(level(live, .73)/level(live, .23), 10**(-6/20), delta=.025)
        self.assertAlmostEqual(level(live, 1.23)/level(live, .23), 10**(-9/20), delta=.025)
        self.assertGreater(level(live, 2.005), 4*level(live, 1.23))
        d.seek_to(0)
        d.test.buttons[0].set_active(True)
        self.wait_for(lambda: not any(d.test.pending))
        test = self.play_frames(3.6)
        self.assertGreater(level(test, .23), .001)
        self.assertAlmostEqual(level(test, 1.23)/level(test, .23), 10**(-9/20), delta=.05)
        self.assertAlmostEqual(level(test, 2.23)/level(test, .23), 1., delta=.05)
        d.test.buttons[0].set_active(False)
        chain = d.chains_view.mic_chains[0]
        def knob(name):
            return chain.dials["mic.1.notes." + name]
        self.assertEqual([knob(k).get_value() for k in ("strikeDb", "strikeMs", "decayDb", "decayMs")],
                         [6, 100, 12, 1000])
        knob("decayMs").set_value(2000)
        knob("decayDb").set_value(8)
        knob("strikeDb").set_value(0)
        knob("strikeMs").set_value(400)
        softer = self.render(0, True, recording=tone)
        self.assertAlmostEqual(level(softer, 1.23)/level(softer, .23), 10**(-4/20), delta=.025)
        self.assertLess(level(softer, 2.005), .8*level(live, 2.005))
        self.assertEqual(self.store.read(self.version["id"])["oke"], path.read_text())
        d.load_built_version(self.version["id"])
        self.wait_for(lambda: d.preparing_version is None and d.ready)
        self.assertEqual([knob(k).get_value() for k in ("strikeDb", "strikeMs", "decayDb", "decayMs")],
                         [0, 400, 8, 2000])
        d.backing_mute.set_active(True)
        for key in ("strikeDb", "strikeMs", "decayDb", "decayMs"):
            knob(key).set_value(knob(key).default)
        restored = self.render(0, True, recording=tone)
        self.assertAlmostEqual(level(restored, 1.23)/level(restored, .23), 10**(-9/20), delta=.025)

    def test_editor_plays_saved_text_and_reopens_one_arrangement_from_its_snapshot(self):
        from copy import deepcopy
        import oke
        songs, path = self.oke_fixture()
        d = self.desk
        d.open_audio = lambda: True
        d.tab_compose.clicked()
        view = d.compose_view
        view.new_btn.clicked()
        view.piece_name.set_text("Two singers")
        text = path.read_text().replace("  during = bars 1..3", "  during = bars 1..3\n  sound = Space")
        text = text.replace("  during = bars 7..8", "  during = bars 7..8\n  reverb = off")
        path.write_text("sound Space\n  reverb = 28%\n\n" + text)
        view.editor.get_buffer().set_text(path.read_text())
        view.save_btn.clicked()
        key = view.selected_key
        self.assertTrue(key.startswith("oke:"))
        with patch.dict(os.environ, KARAOKE_MIDI_ZONE=str(path.parent)), \
                patch.object(oke.audio, "catalog", return_value=songs.values()), \
                patch.object(oke.audio, "load_song", side_effect=lambda _, k: deepcopy(songs[k])):
            d.play.clicked()
            self.wait_for(lambda: view._pending is None and d.preparing_version is None and d.ready)
        self.assertTrue(d.audio.call("playing"))
        version = d.playlist.current["version"]
        self.assertEqual(d.playlist.current["piece"], key)
        self.assertEqual(self.store.read(version)["oke"], path.read_text())
        self.assertEqual([p["mic"] for p in self.store.read(version)["parts"]], [1, 1, 2])
        self.assertEqual(len(self.store.list_versions("fixture")), 1)
        self.assertEqual(set(view.catalog.works), {key, "arr:" + self.version["id"]})
        self.assertEqual(d.strips[0]["reverb"], 28)
        d.lane_controls[0]["reverb"].set_value(19)
        d.flush()
        self.assertEqual(view.editor_text(), path.read_text())
        self.assertEqual(d.session["oke_pieces"][key]["text"], path.read_text())
        d.seek_to(3.1)
        self.assertEqual(d.strips[0]["reverb"], 0)
        d.seek_to(.1)
        self.assertEqual(d.strips[0]["reverb"], 28)
        # Reopening the saved row must work without a live catalog or a second render.
        view.new_btn.clicked()
        Path(songs["fixture"]["_stems"]["guide"]).unlink()
        with patch.object(oke, "save_text", side_effect=AssertionError("duplicate render")):
            view.open_entry(key)
            self.wait_for(lambda: d.preparing_version is None and d.audio.call("playing"))
        self.assertEqual(d.playlist.current["version"], version)
        self.assertEqual(view.editor_text(), path.read_text())
        self.assertEqual(len(d.playlist.entries), 1)

    def play_editor(self):
        from copy import deepcopy
        import oke
        songs, path = self.oke_fixture()
        self.enterContext(patch.dict(os.environ, KARAOKE_MIDI_ZONE=str(path.parent)))
        self.enterContext(patch.object(oke.audio, "catalog", return_value=songs.values()))
        self.enterContext(patch.object(oke.audio, "load_song", side_effect=lambda _, k: deepcopy(songs[k])))
        d = self.desk
        d.open_audio = lambda: True
        d.tab_compose.clicked()
        view = d.compose_view
        view.new_btn.clicked()
        text = path.read_text()
        view.editor.get_buffer().set_text(text)
        view.save_btn.clicked()
        d.play.clicked()
        self.wait_for(lambda: view._pending is None and d.preparing_version is None and d.ready)
        self.assertTrue(d.audio.call("playing"))
        return view, text

    def test_live_cues_wait_for_quiet_and_for_beat_recover_from_error_and_restore_dial(self):
        import oke_live
        d = self.desk
        view, text = self.play_editor()
        buf = view.editor.get_buffer()
        original = d.playlist.current["version"]
        d.seek_to(1.2)
        start = d.audio.call("active")
        d.lane_controls[3]["reverb"].set_value(12)
        with patch.object(oke_live, "build", wraps=oke_live.build) as compile_edit:
            for typo in ("  reverb =", "  reverb = 2", "  reverb = loud"):
                buf.set_text(text + typo)
            self.assertFalse(compile_edit.called)
            self.wait_for(lambda: "Line " in view.live.status.get_text())
            self.assertEqual(compile_edit.call_count, 1)
            self.assertEqual(d.strips[3]["reverb"], 12)
            self.assertTrue(d.audio.call("playing"))
            self.assertEqual(d.audio.call("active"), start)
            good = text + "  reverb = 28%\n"
            buf.set_text(good)
            buf.place_cursor(buf.get_iter_at_offset(19))
            self.wait_for(lambda: view.live.staged)
            self.assertFalse("Line " in view.live.status.get_text())
            self.assertEqual(d.strips[3]["reverb"], 12)
            self.play_frames(.18)
            d.tick()
            self.assertEqual(d.strips[3]["reverb"], 28)
            self.assertEqual(view._loaded_text, good)
            self.assertEqual(buf.get_property("cursor-position"), 19)
            self.assertEqual(d.audio.call("active"), start)
            self.assertEqual(d.playlist.current["version"], original)
            self.assertEqual(self.store.read(original)["oke"], text)
            self.assertEqual(d.session["oke_pieces"][view._piece]["text"], text)
            self.assertFalse(view.live.status.get_visible())
            d.play.clicked()
            pos = d.elapsed()
            buf.set_text(text)
            self.wait_for(lambda: view._loaded_text == text)
            self.assertFalse(d.audio.call("playing"))
            self.assertEqual(d.elapsed(), pos)
            self.assertEqual(d.strips[3]["reverb"], 12)

    def test_live_edit_replaces_recorded_singers_on_running_loop_with_implicit_duet(self):
        d = self.desk
        view, text = self.play_editor()
        d.seek_to(.3)
        d.sections.loop.clicked()
        d.test.all_button.clicked()
        self.wait_for(lambda: not any(d.test.pending))
        d.lane_controls[0]["reverb"].set_value(23)
        d.strips[2]["muted"] = True
        d.apply_mutes()
        original = d.audio.call("active")
        key = d.playlist.current["id"]
        duet = ('B + C loop "call" ... "echo" in donor\n  carrier arp\n  during = bars 1..3\n'
                'A leads LibraryMaster.full\n  drums -3 dB\n')
        buf = view.editor.get_buffer()
        buf.set_text(duet)
        self.wait_for(lambda: view.live.staged or view.live.status.get_text().startswith("⚠"))
        self.assertTrue(view.live.staged, view.live.status.get_text())
        self.assertEqual(d.audio.call("active"), original)
        self.assertTrue(d.audio.call("playing"))
        self.play_frames(.2)
        d.tick()
        self.assertNotEqual(d.audio.call("active"), original)
        self.assertTrue(d.audio.call("playing"))
        self.assertEqual(d.playlist.current["id"], key)
        self.assertEqual(len(d.playlist.entries), 1)
        self.assertEqual(view._loaded_text, duet)
        self.assertTrue(d.sections.loop.get_active())
        self.assertAlmostEqual(d.sections.position(), .5, places=4)
        self.assertEqual(d.strips[0]["reverb"], 23)
        self.assertTrue(d.strips[2]["muted"])
        self.assertEqual(d.test.active, [True, True, False, True])
        self.assertFalse(any(d.test.pending))
        for i, first in enumerate((["Call", "and"], ["echo"])):
            song = d.songs[d.strips[i]["lyrics"]]
            self.assertEqual(song["rows"]["lead"][0][0], first)
            self.assertTrue(np.any(d.test.dry_sources[song["id"]]))
        self.assertEqual(self.store.read(d.playlist.current["version"])["oke"], duet)
        self.assertTrue(np.any(self.play_frames(1.)))
        self.assertTrue(d.audio.call("playing"))

        # A single declaration owns both lanes. Use the new take's clocks
        # for mic-only edits, even after a pause and a playlist reload.
        d.play.clicked()
        tweaked = duet + "  reverb = 42%\n"
        with patch("oke.arrange", side_effect=AssertionError("Rebuilt recordings for a dial")):
            buf.set_text(tweaked)
            self.wait_for(lambda: view._loaded_text == tweaked or view.live.status.get_text().startswith("⚠"))
            self.assertEqual(view._loaded_text, tweaked, view.live.status.get_text())
        self.assertEqual(d.strips[3]["reverb"], 42)
        self.assertFalse(d.audio.call("playing"))
        d.playlist.activate(key, False)
        self.wait_for(lambda: d.preparing_version is None and d.ready)
        self.assertEqual(view.editor_text(), tweaked)
        self.assertEqual(d.strips[3]["reverb"], 42)
        self.assertEqual(self.store.read(d.playlist.current["version"])["oke"], duet)

    def test_live_preview_superseded_while_building_or_waiting_for_a_beat(self):
        import oke_live
        d = self.desk
        view, text = self.play_editor()
        start = d.audio.call("active")
        entered, release = threading.Event(), threading.Event()
        def late(*args):
            entered.set()
            release.wait(5)
            raise ValueError("obsolete error")
        buf = view.editor.get_buffer()
        with patch.object(oke_live, "build", side_effect=late):
            buf.set_text(text + "  reverb = 72%\n")
            self.wait_for(entered.is_set)
            buf.set_text(text)
            release.set()
        buf.set_text(text.replace("-6 dB", "-8 dB"))
        self.wait_for(lambda: view.live.staged)
        buf.set_text("invalid")
        self.play_frames(.45)
        d.tick()
        self.wait_for(lambda: "Unsupported instruction" in view.live.status.get_text())
        self.assertEqual(d.audio.call("active"), start)
        self.assertEqual(view._loaded_text, text)
        self.assertTrue(d.audio.call("playing"))
        with patch("oke.render_text", side_effect=OSError("Unavailable recording")):
            buf.set_text(text.replace("-6 dB", "-9 dB"))
            self.wait_for(lambda: "Unavailable recording" in view.live.status.get_text())
            self.assertEqual(d.audio.call("active"), start)
            self.assertEqual(view._loaded_text, text)
            self.assertTrue(d.audio.call("playing"))
        buf.set_text(text + "  reverb = 42%\n")
        self.wait_for(lambda: view.live.staged)
        view.new_btn.clicked()
        self.assertFalse(view.live.staged)
        self.assertIn("New piece", view.editor_text())
        self.assertFalse(d.audio.call("playing"))

    def open_oke(self, repeat=""):
        from copy import deepcopy
        import oke
        songs, path = self.oke_fixture(repeat)
        zone, master = path.parent, songs["fixture"]
        with patch.dict(os.environ, KARAOKE_MIDI_ZONE=str(zone)), \
                patch.object(oke.audio, "catalog", return_value=songs.values()), \
                patch.object(oke.audio, "load_song", side_effect=lambda _, key: deepcopy(songs[key])):
            self.version = oke.save_performance(path, "Recorded singers")
        self.assertEqual(len(self.store.list_versions("fixture")), 2)
        self.assertEqual(self.version["oke"], path.read_text())
        self.assertEqual([(p["mic"], p["startBar"], p["endBar"]) for p in self.version["parts"]],
                         [(1, 0, 3), (1, 6, 8), (2, 3, 6)])
        Path(master["_stems"]["guide"]).unlink()
        self.desk.vocal_modes[0].set_active_id("autotune")
        self.desk.vocal_modes[1].set_active_id("autotune")
        self.desk.refresh_versions()
        self.choose()
        self.desk.tick()

    def test_oke_mic_settings_validate_names_units_and_scope(self):
        import oke
        for setting, message in [
                ("C.tal.wet = 50%", "outside this part"), ("tal.ess = 120%", "100%"),
                ("tal.eq[12] = +0.1", "unknown mic setting"), ("tal.eq[1] = 20%", "-1 to 1"),
                ("hold_notes = maybe", "on, off"), ("sound = Missing", "Unknown sound"),
                ("compressor.threshold = -12ms", "dB"), ("delay.time = 1/3", "1/8"),
                ("volume = +9dB", "dB"), ("voice = wobble", "choose"),
                ("at bar 1", "Empty sound cue")]:
            with self.subTest(setting=setting), self.assertRaisesRegex(ValueError, "Line 2: .*" + message):
                oke.parse("A leads Fixture.full\n  " + setting)
        with self.assertRaisesRegex(ValueError, "Line 1"):
            oke.parse('import Soft from "../wrong.oke"\nA leads Fixture.full')
        _, _, _, settings = oke.parse('B sings Fixture.second\n  voice = pitch\n  pitch.shift = -3 st\n'
                                      'A leads Fixture.full\n  autoharmony = off')
        self.assertEqual(settings["singers"][0]["micSettings"][0]["targets"]["1"]["semitones"], -3)
        self.assertEqual(settings["micSettings"][0]["targets"]["0"]["vocal_mode"], "autotune")

    def test_oke_tal_duet_uses_imported_patch_per_mic_and_keeps_live_edits_out_of_text(self):
        import oke
        from copy import deepcopy
        from desk import TAL_VOCODER
        d = self.desk
        songs, path = self.oke_fixture()
        songs["donor"].update(bars=[i / 2 for i in range(9)], leadWords=[
            dict(text="Call", start=.85, end=1.75, line=0),
            dict(text="Reply", start=2., end=2.99, line=1)])
        library = path.with_name("sounds.oke")
        library.write_text("""sound Choir
  voice = tal
  tal.ess = 40%
  tal.chorus = 100%
  tal.release = 23%
  tal.pulse = 28%
  tal.harmonics = 10%
  tal.pulse_fine = +0.36
  tal.noise = 8%
  tal.eq[7] = +0.16
  tal.eq[8] = +0.36
  tal.eq[9] = +0.44
  tal.eq[10] = +0.20
  hold_notes = on
  tal.source = 31%
""")
        text = """import Choir from "sounds.oke"
C + D sing "call" ... in donor
  carrier pad
  during = bars 3..6
  D.tal.source = 28%
  sound = Choir
  C.tal.wet = 71%
  D.tal.wet = 74%
  at bar 2
    C.tal.source = 0%
    D.hold_notes = off
  at "Reply"
    delay = on
  after "Reply"
    delay = off
A leads LibraryMaster.full
  voice = autotune
  engine = rubberband
  volume = -3dB
  reverb = 15%
  at "Lead"
    reverb = 45%
"""
        path.write_text(text)
        with patch.dict(os.environ, KARAOKE_MIDI_ZONE=str(path.parent)), \
                patch.object(oke.audio, "catalog", return_value=songs.values()), \
                patch.object(oke.audio, "load_song", side_effect=lambda _, key: deepcopy(songs[key])):
            version = oke.save_performance(path, "Choir")
        library.unlink()
        original = deepcopy(d.strips)
        def load():
            d.load_built_version(version["id"])
            self.wait_for(lambda: d.ready and d.preparing_version is None)
            self.assertEqual(d.version_rack.scope, version["id"])
        call = d.audio.call
        def offline(name, *args):
            return 0 if name == "tal_ready" else call(name, *args)
        with patch.object(d.audio, "call", side_effect=offline):
            load()
            self.assertEqual(d.strips[1]["voice"], 1)
            self.assertEqual(d.strips[1]["vocoder"][0], 100)
            d.load_playlist_item(None, False)
        load()
        expected = {"esserintensity": .40, "chorus": 1., "enveloperelease": .23, "pulsevolume": .28,
                    "pulsefinetune": .68, "noisevolume": .08, "harmonics": .1, "vocoderband06": .58,
                    "vocoderband07": .68, "vocoderband08": .72, "vocoderband09": .60}
        for lane, wet, source in ((1, 71, 31), (2, 74, 28)):
            strip = d.strips[lane]
            self.assertEqual((strip["voice"], strip["midi_hold"]), (TAL_VOCODER, True))
            self.assertEqual((strip["vocoder"][0], strip["tal_source_level"]), (wet, source))
            panel = d.tal_panels[lane]
            for i, p in enumerate(panel.params):
                self.assertAlmostEqual(panel.value(i), expected.get(p.name.decode(), p.initial), places=5,
                                       msg=p.name.decode())
        lead = d.strips[3]
        self.assertEqual((lead["vocal_mode"], lead["vocal_engine"]), ("autotune", "rubberband"))
        self.assertAlmostEqual(lead["volume"], 100 * 10**(-3/20))
        self.assertEqual(lead["reverb"], 15)
        d.vocoder_panels[1].source.set_value(18)
        d.seek_to(1.49)
        d.tick()
        self.assertEqual(d.strips[1]["tal_source_level"], 18)
        d.seek_to(1.5)
        self.assertEqual(d.strips[1]["tal_source_level"], 0)
        self.assertFalse(d.strips[2]["midi_hold"])
        self.assertFalse(d.strips[1]["delay"])
        d.seek_to(2.1)
        self.assertTrue(d.strips[1]["delay"] and d.strips[2]["delay"])
        d.seek_to(3.25)
        self.assertEqual(lead["reverb"], 45)
        self.assertFalse(d.strips[2]["delay"])
        d.seek_to(0.)
        self.assertEqual((lead["reverb"], d.strips[1]["tal_source_level"]), (15, 31))
        self.assertTrue(d.strips[2]["midi_hold"])
        # A manual adjustment between cues reaches the native mixer, without changing the score.
        d.audio.call("backing_enabled", False)
        probe = np.random.default_rng(17).normal(0., .02, 48000).astype("f4")
        d.vocoder_panels[1].controls[0].set_value(0)
        d.vocoder_panels[1].source.set_value(80)
        audible = self.render(1, True, seconds=1, recording=probe)
        self.assertGreater(audible[8000:20000].std(), .001)
        d.flush()
        self.assertEqual(self.store.read(version["id"])["oke"], text)
        self.assertEqual(path.read_text(), text)
        load()
        self.assertEqual(d.strips[1]["tal_source_level"], 31)
        self.assertEqual(d.strips[1]["vocoder"][0], 71)
        d.load_playlist_item(None, False)
        for before, after in zip(original, d.strips):
            for key in ("volume", "reverb", "midi_hold", "delay", "tal_source_level", "tal_params",
                        "vocoder", "voice", "vocal_engine", "vocal_mode"):
                self.assertEqual(before[key], after[key], key)

    def test_oke_mic_controls_drive_the_actual_dials_and_restore_on_exit(self):
        from copy import deepcopy
        from oke_sounds import TAL
        d = self.desk
        original = deepcopy(d.strips[3])
        self.open_oke("""  voice = chord
  chord.sound = "Warm choir"
  chord.formants = off
  width = 66%
  vocoder.preset = "Tight speech"
  vocoder.glide = 25ms
  retune = 120 ms
  harmony_level = +3dB
  harmony_width = 55%
  harmony_pan = -10%
  compressor = off
  compressor.ratio = 3:1
  compressor.threshold = -14dB
  compressor.attack = 30ms
  compressor.release = 220ms
  compressor.room_floor = -55dB
  compressor.makeup = 21dB
  delay = on
  delay.time = 1/8.
  delay.feedback = 45%
  delay.mix = 28%
  pulse = on
  pulse.length = 70%
  pulse.depth = 89%
  pulse.tone = 23%
  pulse.blend = 76%
  pulse.echo = 90%
  gate = off
  limiter = -8 dB
  pitch.formants = off
  pitch.shift = +4 st
  pitch.wet = 64%
  at bar 4
    voice = pitch
    mute = on
""")
        s = d.strips[3]
        self.assertEqual(s["values"], [89,70,76,23,3,45,28,90, -14,3,30,220,21,-55])
        self.assertTrue(s["delay"] and s["pulse"] and not s["compressor"])
        self.assertEqual(s["chord_sound"], dict(wet=95, voices=4, tone=-4, detune=7, drive=12, formants=False))
        self.assertEqual(s["vocoder"], [100,75,2,20,0,80,0,25])
        self.assertEqual((s["gate_db"], s["limiter_db"], s["stereo_width"], s["retune_ms"]), (-80,-8,66,120))
        self.assertEqual((s["harmony_level_db"], s["harmony_pan"], s["harmony_width"]), (3,-10,55))
        self.assertEqual({name.decode() for name in d.tal_panels[3].by_name} - {"panic"}, set(TAL.values()))
        d.seek_to(1.6)
        self.assertTrue(s["mic_muted"])
        self.assertEqual((s["voice"], s["preserve_formants"], s["pitch_wet"], s["semitones"]), (-5,False,64,4))
        d.load_playlist_item(None, False)
        for key in ("voice", "vocal_mode", "vocoder", "chord_sound", "gate_db", "limiter_db", "compressor",
                    "delay", "pulse", "retune_ms", "values", "harmony_level_db", "harmony_width", "harmony_pan",
                    "pitch_wet", "semitones", "preserve_formants", "mic_muted", "stereo_width"):
            self.assertEqual(original[key], s[key], key)

    def test_queued_singer_repaint_never_queries_a_closed_transport(self):
        import cairo
        self.choose()
        d = self.desk
        pane = d.stage.panes[0]
        ctx = cairo.Context(cairo.ImageSurface(cairo.FORMAT_RGB24, 320, 180))
        self.assertTrue(d.window.get_realized())
        d.close()
        self.assertFalse(d.window.get_realized())
        with patch.object(d.audio, "call", return_value=0) as native:
            self.assertFalse(pane.draw_pane(pane, ctx))
            native.assert_not_called()

    def test_oke_version_rehearses_its_recordings_on_the_saved_word_clock(self):
        self.open_oke()
        d = self.desk
        red, blue, spare, gold = d.builder_songs.values()
        self.assertEqual([row[0] for row in red["rows"]["lead"]], [["Call", "and"], ["echo"]] * 3)
        self.assertEqual([spans[0][0] for _, spans in blue["rows"]["lead"]],
                         [1500, 1700, 2000, 2200, 2500, 2700])
        self.assertEqual(gold["rows"]["lead"][0][0], ["Lead"])
        self.assertEqual(spare["rows"]["lead"], [])
        d.test.refresh()
        self.assertEqual(d.strips[0]["vocal_mode"], "off")
        # Red has an explicit native blend. Blue omitted the setting entirely.
        from desk import TAL_VOCODER
        self.assertEqual(d.strips[0]["voice"], 1)
        self.assertEqual(d.strips[0]["vocoder"][0], 55)
        self.assertEqual(d.strips[1]["voice"], TAL_VOCODER)
        self.assertEqual(d.strips[1]["vocal_mode"], "off")
        self.assertEqual(d.strips[1]["tal_source_level"], 26)
        self.assertTrue(all(button.get_mapped() for button in d.mic_mix.test_buttons))
        self.assertTrue(d.backing_test_all.get_mapped())
        with patch.object(d, "open_audio", return_value=True):
            d.test.all_button.clicked()
            self.wait_for(lambda: not any(d.test.pending))
        self.assertEqual(d.test.active, [True, True, False, True])
        self.assertEqual([b.get_active() for b in d.mic_mix.test_buttons], d.test.active)
        self.assertEqual(d.test.messages, ["Test vocal", "Test vocal", "", "Test vocal"])
        r, b, g = [d.test.dry_sources[pane["id"]] for pane in (red, blue, gold)]
        from test_singing import at_singing_level, prepare_vocal
        for pane, actual in ((red, r), (blue, b), (gold, g)):
            np.testing.assert_array_equal(actual, at_singing_level(prepare_vocal(pane, source="extracted")))
        self.assertGreater(np.std(g[-2400:]), 500)  # after the last highlighted word
        with wave.open(str(gold["bed"]), "rb") as bed:
            backing = np.frombuffer(bed.readframes(bed.getnframes()), "<i2")
            self.assertFalse(np.any(backing[-4800:]))  # no second copy of the vocal
        self.assertEqual(len(r), 4 * 48000)
        self.assertFalse(np.any(r[72000:144000]))
        self.assertFalse(np.any(b[:72000]) or np.any(b[144000:]))
        # Half-second bars, source at double the length. The phrase repeats
        # after two bars on Red, one on Blue. Silence stays in each period.
        for pcm, starts in [(r, [0, 1, 3]), (b, [1.5, 2, 2.5])]:
            for start in starts:
                at = round(start * 48000)
                self.assertGreater(np.std(pcm[at + 2400:at + 14400]), 500)
                self.assertFalse(np.any(pcm[at + 18000:at + 24000]))
        d.audio.call("backing_enabled", False)
        for i in range(4):
            d.audio.call("live", i, 1)
        audio = np.empty(4 * 48000, "f4")
        right = np.empty_like(audio)
        d.audio.call("render", (FP * 4)(), audio.ctypes.data_as(FP), right.ctypes.data_as(FP), len(audio))
        self.assertGreater(np.std(audio[4800:14400]), .001)
        self.assertGreater(np.std(audio[76800:86400]), .001)
        self.assertLess(np.std(audio[40200:46000]), .0001)
        self.assertGreater(np.std(audio[-2400:]), .001)
        for i in (0, 3):
            d.mic_mix.mutes[i].clicked()
        d.audio.call("transport", 1, 0)
        d.audio.call("transport", 0, 1)
        d.audio.call("render", (FP * 4)(), audio.ctypes.data_as(FP), right.ctypes.data_as(FP), len(audio))
        self.assertLess(np.std(audio[4800:14400]), .0001)
        self.assertGreater(np.std(audio[76800:86400]), .001)
        self.assertLess(np.std(audio[-2400:]), .0001)
        d.test.all_button.clicked()
        self.assertFalse(any(d.test.active))
        self.assertFalse(any(b.get_active() for b in d.mic_mix.test_buttons))
        self.assertEqual([strip["mic_muted"] for strip in d.strips], [True, False, False, True])
        d.restore_builder_mix()
        self.assertEqual(d.strips[0]["vocal_mode"], "autotune")
        self.assertEqual(d.strips[1]["vocal_mode"], "autotune")

    def play_frames(self, seconds):
        left, right = np.zeros((2, round(seconds*48000)), "f4")
        self.desk.audio.call("render", (FP*4)(), left.ctypes.data_as(FP), right.ctypes.data_as(FP), len(left))
        return left

    def test_continuous_duet_loop_overlaps_the_next_pickup_with_the_last_reply(self):
        from copy import deepcopy
        from oke_recordings import RATE, write
        import oke

        d = self.desk
        original = self.version["id"]
        master = self.store.sources(original)["fixture"]
        master.update(sections=[], bars=[i / 2 for i in range(9)], leadWords=[],
                      parts=[dict(id="pad", label="Pad", notes=[[1., 3., 62, 100]]),
                             dict(id="arp", label="Arp", notes=[[0., 1., 48, 100]])])
        zone = self.store.path.parent / "zone"
        (zone / "songs").mkdir(parents=True)
        signal = np.random.default_rng(3).uniform(-.1,.1,(4*RATE,1))
        guide = write(zone / "probe.flac", signal)
        donor = dict(master, id="donor", title="Donor", _stems={"guide": guide},
                     voices=[dict(id="voice", notes=[[.85,1.75,72,100]])],
                     leadWords=[dict(text="Call", start=.85, end=1.75, line=0),
                                dict(text="Reply", start=2., end=2.99, line=1)])
        songs = {"fixture": master, "donor": donor}
        for key in songs:
            (zone / "songs" / (key + ".json")).touch()
        path = zone / "continuous.oke"
        path.write_text('B loops "call" in Donor every 1 bar\n  carrier arp\n'
                        'C + D sing "call" ... in Donor\n  carrier pad\n  during = bars 3..6\n'
                        '  align downbeat\nA leads LibraryMaster.full\n')
        with patch.dict(os.environ, KARAOKE_MIDI_ZONE=str(zone)), \
                patch.object(oke.audio, "catalog", return_value=songs.values()), \
                patch.object(oke.audio, "load_song", side_effect=lambda _, key: deepcopy(songs[key])):
            self.version = oke.save_performance(path, "Continuous duet")
        d.refresh_versions()
        self.choose()
        d.tick()
        self.assertEqual([m["midi_hold"] for m in d.strips], [False, True, True, False])
        d.open_audio = lambda: True
        for i in range(4):
            d.audio.call("live", i, 1)
        nav = d.sections
        d.seek_to(.1)
        nav.next.clicked()
        self.assertAlmostEqual(nav.position(), .85)
        self.assertEqual(nav.choice.get_active(), 1)
        nav.loop.clicked()
        self.assertAlmostEqual(d.duration, 2.)
        d.backing_mute.set_active(True)
        for i in (1, 2):
            d.vocoder_panels[i].source.set_value(0)
            d.vocoder_panels[i].controls[0].set_value(100)
        d.test.all_button.clicked()
        self.wait_for(lambda: not any(d.test.pending))
        d.mic_mix.solo_mic(1)
        self.assertGreater(self.play_frames(.14)[2400:].std(), .001)
        d.mic_mix.solo_mic(2)
        d.seek_to(0.)
        signal = self.play_frames(4.2)
        # No previous reply at launch. Each repeat has the answer underneath
        # the next pickup, even though the only MIDI attack was two seconds ago.
        self.assertLess(signal[2400:6000].std(), .0001)
        for lap in (2,4):
            self.assertGreater(signal[lap*48000+1200:lap*48000+6000].std(), .001)
        self.assertAlmostEqual(nav.position(), 1.05, places=4)
        nav.previous.clicked()
        d.mic_mix.solo_mic(1)
        # The pickup belongs to the following duet, even though the arp
        # keeps its full last beat while it loops.
        self.assertAlmostEqual(d.duration, 1.)
        self.assertLess(self.play_frames(1.)[-4800:].std(), .0001)
        nav.next.clicked()
        self.assertGreater(self.play_frames(.14)[2400:].std(), .001)
        nav.loop.clicked()
        d.test.all_button.clicked()
        d.mic_mix.solo_mic(None)
        d.audio.call("transport", 0, 0)
        for slot in (1,2,3):
            d.active_source_slot = slot
            d.select_source()
            self.wait_for(lambda: d.playing_slot == slot and not d.pending)
            nav.jump(nav.stops[1])
            nav.loop.clicked()
            d.test.buttons[2].clicked()
            self.wait_for(lambda: not any(d.test.pending))
            self.assertAlmostEqual(nav.position(), .85, places=4)
            d.mic_mix.solos[2].clicked()
            signal = self.play_frames(2.2)
            self.assertLess(signal[2400:6000].std(), .0001)
            self.assertGreater(signal[97200:102000].std(), .001)
            d.mic_mix.solos[2].clicked()
            d.test.buttons[2].clicked()
            d.audio.call("transport", 0, 0)
            nav.loop.clicked()
        d.set_lane_control(1, "midi_hold", False)
        for version, expected in [(original, [False,False]), (self.version["id"], [False,True])]:
            d.load_built_version(version)
            self.wait_for(lambda: d.preparing_version is None and d.ready)
            self.assertEqual([m["midi_hold"] for m in d.strips[1:3]], expected)

    def test_oke_sections_step_and_loop_on_the_actual_recording_and_restore_song_time(self):
        self.open_oke()
        d = self.desk
        d.open_audio = lambda: True
        nav = d.sections
        d.tab_compose.clicked()
        self.assertTrue(nav.get_mapped())
        self.assertEqual([(r.start, r.end, r.mics) for r in nav.stops],
                         [(0., 1.5, (1,)), (1.5, 3., (2,)), (3., 4., (1,))])
        self.assertFalse(d.backing["loop"])
        from gi.repository import Gdk
        from types import SimpleNamespace
        event = SimpleNamespace(keyval=Gdk.KEY_Right, state=Gdk.ModifierType.CONTROL_MASK)
        d.play.grab_focus()
        self.assertTrue(d.transport_key(d.window, event))
        self.assertAlmostEqual(d.playhead_position(), 1.5)
        self.assertFalse(d.audio.call("playing"))
        nav.loop.clicked()
        self.assertTrue(d.backing["loop"])
        self.assertTrue(nav.loop.get_mapped())
        self.assertEqual((d.backing["start"], d.duration), (1.5, 1.5))
        for i in range(4):
            d.audio.call("live", i, 1)
        d.backing_mute.set_active(True)
        d.test.all_button.clicked()
        self.wait_for(lambda: not any(d.test.pending))
        self.assertTrue(d.audio.call("playing"))
        signal = self.play_frames(3.25)
        for t in (.1, 1.6, 3.1):
            self.assertGreater(signal[round(t*48000):round((t+.1)*48000)].std(), .001)
        self.assertAlmostEqual(nav.position(), 1.75, places=4)
        # The compact desk steps by section. A single repeat can still be
        # staged on the native clock using the same saved passage boundaries.
        section = nav.window_span
        passes = [p for p in nav.repeats if section.start <= p.start < section.end]
        nav.apply(passes[0], nav.position())
        self.assertAlmostEqual(d.duration, .5)
        self.assertAlmostEqual(nav.position(), 1.75, places=4)
        nav.jump(passes[1])
        self.assertEqual(d.backing["start"], 2.)
        nav.jump(section)
        nav.next.clicked()
        self.assertEqual(d.backing["start"], 3.)
        self.assertTrue(d.audio.call("playing"))
        self.play_frames(1.4)
        self.assertFalse(d.playlist.ended)
        nav.loop.clicked()
        self.assertFalse(d.backing["loop"])
        self.assertAlmostEqual(d.playhead_position(), 3.4, places=4)
        self.assertEqual(d.duration, 4.)
        self.assertTrue(d.audio.call("playing"))
        self.assertEqual(d.test.active, [True, True, False, True])
        self.play_frames(.8)
        self.assertFalse(d.audio.call("playing"))
        nav.choice.set_active(0)
        self.assertAlmostEqual(d.playhead_position(), 0.)

    def test_the_top_bar_loops_the_passage_from_both_views(self):
        from gi.repository import Gdk
        from types import SimpleNamespace
        d = self.desk
        nav = d.sections
        self.assertFalse(nav.loop.get_sensitive())  # No song, nothing to loop.
        self.open_oke()
        d.open_audio = lambda: True
        self.assertTrue(nav.loop.get_sensitive())
        for tab in (d.tab_audio, d.tab_compose):
            tab.clicked()
            self.assertTrue(nav.loop.get_mapped())
            d.seek_to(1.7)
            d.audio.call("transport", 0, 1)
            nav.loop.clicked()
            self.assertEqual((d.backing["loop"], d.backing["start"], d.duration), (True, 1.5, 1.5))
            # Once around the passage and .2 s in again. Without the loop this would be 3.4 s.
            self.play_frames(1.7)
            self.assertAlmostEqual(nav.position(), 1.9, places=4)
            nav.loop.clicked()
            self.assertEqual((d.backing["loop"], d.duration), (False, 4.))
            self.play_frames(1.5)
            self.assertAlmostEqual(nav.position(), 3.4, places=4)
        d.tab_audio.clicked()
        d.play.grab_focus()
        key = SimpleNamespace(keyval=Gdk.KEY_l, state=Gdk.ModifierType.CONTROL_MASK)
        self.assertTrue(d.transport_key(d.window, key))
        self.assertTrue(nav.loop.get_active())
        nav.reset()
        self.assertEqual((nav.loop.get_active(), nav.loop.get_sensitive()), (False, False))

    def test_dock_solos_isolate_each_real_recording_while_stepping_loops(self):
        self.open_oke()
        d = self.desk
        d.open_audio = lambda: True
        d.sections.next.clicked()
        d.sections.loop.clicked()
        d.seek_to(.4)
        d.backing_mute.set_active(True)
        for i in range(4):
            d.audio.call("live", i, 1)
        # The dock keeps all four test inputs and solos available while looping.
        for button in d.mic_mix.test_buttons[:2]:
            button.clicked()
        self.wait_for(lambda: not any(d.test.pending))
        self.assertEqual(d.test.active, [True, True, False, False])
        for i in (0, 1):
            d.sections.jump(d.sections.stops[i])
            control = d.midi_map.maps.controls[f"mic.{i+1}.solo"]
            self.assertIs(control.w, d.mic_mix.solos[i])
            control.w.clicked()
            self.assertEqual([s["mic_solo"] for s in d.strips], [j == i for j in range(4)])
            self.assertGreater(self.play_frames(1.).std(), .001)
        d.mic_mix.test_buttons[1].clicked()
        self.assertFalse(d.test.active[1])
        self.assertTrue(d.audio.call("playing"))
        self.assertLess(self.play_frames(1.)[-12000:].std(), .0001)
        d.mic_mix.solos[1].clicked()
        d.mic_mix.test_buttons[0].clicked()
        d.play.clicked()
        d.seek_to(.4)
        self.assertFalse(any(s["mic_solo"] for s in d.strips))
        self.assertFalse(any(d.test.active))
        self.assertFalse(d.audio.call("playing"))
        self.assertTrue(d.sections.loop.get_active())
        self.assertAlmostEqual(d.sections.position(), 1.9, places=4)
        self.assertTrue(d.backing_mute.get_active())

    def test_repeat_forever_stays_in_playlist_item_until_loop_is_released(self):
        self.open_oke("  repeat forever\n")
        d = self.desk
        self.assertTrue(d.sections.loop.get_active())
        d.audio.call("transport", 0, 1)
        self.play_frames(8.25)
        d.tick()
        self.assertTrue(d.audio.call("playing"))
        self.assertAlmostEqual(d.playhead_position(), .25, places=4)
        d.sections.loop.clicked()
        self.assertAlmostEqual(d.playhead_position(), .25, places=4)
        self.play_frames(4.)
        self.assertFalse(d.audio.call("playing"))

    def test_repeat_bars_is_one_based_and_inclusive(self):
        self.open_oke("  repeat bars 4..6 forever\n")
        d = self.desk
        self.assertEqual((d.backing["start"], d.backing["end"]), (1.5, 3.))
        d.audio.call("transport", 0, 1)
        self.play_frames(4.7)
        self.assertAlmostEqual(d.sections.position(), 1.7, places=4)
        d.sections.next.clicked()
        self.assertEqual((d.backing["start"], d.backing["end"]), (3., 4.))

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
        desk.tab_audio.clicked()
        control = desk.midi_map.maps.controls["mic.4.vocal_mode"].w
        self.assertTrue(desk.chains_view.mic_chains[3].get_mapped())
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
        targets = desk.chains_view.mic_chains[3].dials
        pan = targets["mic.4.harmony_pan"]
        level_db = targets["mic.4.harmony_level_db"]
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
            # Compare the two harmony charts without compressor attack or release.
            desk.compressor_controls[mic-1]["enabled"].set_active(False)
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
        desk.set_lane_control(lane, "voice", 0)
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
            d.set_lane_control(0,k,v)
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
        d.tab_compose.clicked()
        d.compose_view.arrangements_btn.clicked()
        d.library.search.set_text("Library master")
        key = "arr:" + latest["id"]
        self.wait_for(lambda: key in d.library.items and d.library.items[key].get_child_visible())
        self.assertTrue(d.library.items["arr:" + self.version["id"]].get_child_visible())
        d.library.rows.select_row(d.library.items[key])
        self.assertEqual(d.compose_view.inspect_title.get_text(), "New revision")
        self.assertEqual(d.compose_view.piece_name.get_text(), self.version["name"])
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
        d.audio.prepare_track(np.zeros(2 * 48000, "i2"), None, dict(start=0, end=1, loop=True, bpm=120))
        d.audio.call("launch_at", -1, 0)
        score = b"two catalog notes"
        d.audio.call("note", score, 0., .4, 57)
        d.audio.call("note", score, .4, .8, 64)
        d.audio.call("score", score, 0., None, 0)
        values = (C.c_float * len(PARAMS))(*(p[3] for p in PARAMS))
        d.audio.call("config", 0, VOICE_IDS["fragments-of-time"], score, 0, 0, values)
        t = np.arange(38400) / 48000
        vowel = (.2*np.sin(2*np.pi*180*t) + .08*np.sin(2*np.pi*540*t)).astype("f4")
        out = self.render(0, True, recording=vowel, playing=True)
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
        from device_chain import _active_voice_spec, _select_voice_plugin
        from test_desk_chains import walk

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
        # Compare the picker signals without the compressors’ gain history.
        for strip in d.strips:
            strip["compressor"] = False
        names = ["doin-it-right", "fragments-of-time", "voice-of-energy", "hide-and-seek"]
        for i, name in enumerate(names):
            chain = d.chains_view.mic_chains[i]
            picker = next(w for w in walk(chain.strip) if w.get_name() == f"chain.mic.{i+1}.voice_picker")
            self.assertTrue(picker.get_mapped())
            with patch("device_chain._popover_menu") as menu:
                picker.clicked()
                _, groups, _, choose = menu.call_args.args
                ident = f"song:{VOICE_IDS[name]}"
                self.assertIn(ident, [k for group in groups for k, *_ in group])
                choose(ident)
            self.assertEqual(_active_voice_spec(d, i)[1], SOUNDS[name].label)
        def capture(lane, playing=True):
            return self.render(lane, True, recording=recording, playing=playing)
        first, second = capture(0), capture(1)
        _select_voice_plugin(d, 0, "song:" + str(VOICE_IDS["voice-of-energy"]))
        changed, unchanged = capture(0), capture(1)
        self.assertGreater(np.std(changed-first), .001)
        self.assertGreater(np.std(second), .001)
        np.testing.assert_allclose(second, unchanged, atol=3e-5)
        # With playback stopped, even the unscored lead mic stays silent.
        np.testing.assert_array_equal(capture(3, False), 0)
        self.assertGreater(np.std(capture(3, True)), .001)
        from desk import settings
        self.wait_for(lambda: not d.dirty)
        self.assertEqual([s["voice"] for s in settings()["strips"]],
                         [VOICE_IDS[k] for k in ["voice-of-energy", *names[1:]]])
        self.assertNotIn("micVoices", self.store.read(self.version["id"]))
        _select_voice_plugin(d, 0, "clear")
        self.assertEqual(_active_voice_spec(d, 0)[0], "clear")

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
            self.assertEqual(bool(self.desk.songs[self.desk.strips[0]["lyrics"]]["builderGlobalVoice"]), enabled)
            if enabled:
                self.desk.voice(0, -104)  # A hardware control must respect the global override.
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
        d.strips[0]['playback_mode'] = 'carrier'
        d.select_source()
        self.wait_for(lambda: d.selected_mix[2] == 'carrier')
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
        d.strips[0]['playback_mode'] = 'carrier'
        d.select_source()
        self.wait_for(lambda: d.selected_mix[2] == 'carrier')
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


class FolderLibrary(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.home / "Karaoke"
        self.works = self.root / "Arrangements"
        self.works.mkdir(parents=True)
        self.enterContext(patch.dict(os.environ, KARAOKE_LIBRARY=str(self.root),
                                     KARAOKE_SONG_BUILDER_DB=str(self.home/"cache.sqlite3")))
        self.enterContext(patch("desk.STATE", self.home/"session.json"))

    def desk(self):
        with patch("desk.catalog", return_value={}), patch.object(DeskAudio,"resources"):
            desk = Desk()
        self.addCleanup(desk.close)
        desk.tab_compose.clicked()
        desk.compose_view.arrangements_btn.clicked()
        return desk

    def test_folder_replaces_session_overlays_and_stale_takes(self):
        store, old = database()
        full = "A leads fixture.full\n  reverb = 20%\n"
        take = store.save(dict(old, name="Full hook", oke=full), store.sources(old["id"]))
        store.save(dict(old, name="Temporary", oke=full, deskRender=True), store.sources(old["id"]))
        path, = self.works.glob("*Full hook.oke")
        d = self.desk()
        d.session["oke_pieces"] = {"arr:"+take["id"]:dict(title="Full hook", text="A leads Other.full")}
        d.refresh_song_browser()
        view = d.compose_view
        def work():
            return next(row for row in view.catalog.works.values() if row["title"] == "Full hook")
        self.assertEqual(work()["version"], take["id"])
        self.assertEqual(work()["text"], full)
        self.assertEqual(len(view.catalog.works), 2)
        folder = self.works / "Set one"
        folder.mkdir()
        new = path.rename(folder / "Full hook.oke")
        d.refresh_versions()
        self.assertEqual(work()["version"], take["id"])
        self.assertEqual(work()["path"], new)
        key = "oke:Set one/Full hook.oke"
        for query in ("Set one", "Full hook", "reverb"):
            view.search.set_text(query)
            self.assertFalse(d.library.items[key].get_child_visible(), query)
        view.search.set_text("Library master")
        self.assertTrue(d.library.items[key].get_child_visible())
        view.search.set_text("")
        new.write_text("A leads fixture.full\n  reverb = 25%\n")
        d.refresh_versions()
        self.assertIsNone(work()["version"])
        self.assertIn("25%", work()["text"])
        view._set_now_playing_text("Full hook",work()["text"],key)
        new.write_text("// outside edit\n"+full)
        view.editor.get_buffer().set_text("// editor change\n"+full)
        d.refresh_versions()
        view._save_piece()
        self.assertIn("changed on disk",d.info)
        self.assertEqual(new.read_text(),"// outside edit\n"+full)
        view._save_piece(copy_name="Keep my changes")
        self.assertEqual((self.works / "Keep my changes.oke").read_text(), view.editor_text())
        view.editor.get_buffer().set_text(full)
        view._save_piece()
        self.assertEqual(next((self.root/"History/Edits").rglob("*.*oke/*")).read_text(),"// editor change\n"+full)
        new.write_text("broken arrangement")
        d.refresh_versions()
        self.assertIn("Line 1", work()["error"])
        self.assertIn(key,d.library.items)
        new.unlink()
        d.refresh_versions()
        self.assertNotIn(key,d.library.items)
        d.flush()
        self.assertNotIn("Full hook", [p.stem for p in self.works.rglob("*.oke")])
        self.assertEqual(len(view.catalog.works), 2)

    def test_playing_another_recording_cannot_overwrite_the_previous_piece(self):
        import oke
        source = self.works / "First.oke"
        source.write_text("A leads First.full\n  drums -3 dB\n")
        d = self.desk()
        view = d.compose_view
        key = "oke:First.oke"
        view.catalog.works[key]["song"] = "one"
        view._set_now_playing_text("First",source.read_text(),key)
        replacement = "A leads Second.full\n  drums -6 dB\n"
        view.editor.get_buffer().set_text(replacement)
        with patch.object(oke,"save_text",return_value=dict(song="two",id="temporary")), \
                patch.object(d.playlist,"perform") as play:
            view.play_edits()
            end = time.monotonic() + 5
            while not play.called and time.monotonic() < end:
                GLib.MainContext.default().iteration(False)
                time.sleep(.005)
        self.assertIsNone(play.call_args.args[2])
        view._set_now_playing_text(play.call_args.args[3],replacement,None,"temporary")
        view._save_piece()
        self.assertEqual(source.read_text(),"A leads First.full\n  drums -3 dB\n")
        self.assertCountEqual([p.read_text() for p in self.works.glob("*.oke")],
                              [source.read_text(),replacement])

    def test_saving_a_pasted_song_before_playing_it_leaves_the_old_arrangement_alone(self):
        original = "A leads First.full\n  drums -3 dB\n"
        source = self.works / "First.oke"
        source.write_text(original)
        d = self.desk()
        view = d.compose_view
        key = "oke:First.oke"
        view.catalog.works[key]["song"] = "one"
        songs = dict(two=dict(id="two", title="Second", label="Second", track="two", artist="", bpm=120,
                              start=0, end=4, loop=False, rows={}))
        pasted = "A leads Second.full\n  drums -6 dB\n"
        with patch.dict(d.songs, songs), patch.object(type(view.catalog), "resolve", return_value="two"):
            view._set_now_playing_text("First", original, key)
            view.editor.get_buffer().set_text(pasted)
            view._save_piece()
        self.assertEqual(source.read_text(), original)
        self.assertEqual((self.works / "Second.oke").read_text(), pasted)
        self.assertEqual(view.piece_name.get_text(), "Second")
        # An edit on the same recording still saves to its own file.
        edited = original + "  guide -2 dB\n"
        with patch.object(type(view.catalog), "resolve", return_value="one"):
            view.catalog.works[key]["song"] = "one"
            view._set_now_playing_text("First", original, key)
            view.editor.get_buffer().set_text(edited)
            view._save_piece()
        self.assertEqual(source.read_text(), edited)
        self.assertCountEqual([p.name for p in self.works.glob("*.oke")], ["First.oke", "Second.oke"])

    def test_rebuild_from_copied_folder_uses_archived_audio_without_old_paths(self):
        import shutil
        import song_builder_desk
        store, version = database()
        store.favorite("fixture", True)
        files = store.sources(version["id"])["fixture"]["_stems"]
        expected = Path(files["guide"]).read_bytes()
        dest = self.home / "Another machine"
        self.root.rename(dest)
        for audio in self.home.glob("*.wav"):
            audio.unlink()
        with patch.dict(os.environ,KARAOKE_LIBRARY=str(dest),KARAOKE_SONG_BUILDER_DB=str(self.home/"new/cache.db")):
            second = VersionStore(database_path(),read_only=True)
            self.assertEqual(second.favorites(),{"fixture"})
            self.assertEqual(second.read(version["id"])["name"],version["name"])
            guide = Path(second.sources(version["id"])["fixture"]["_stems"]["guide"])
            self.assertTrue(guide.is_relative_to(dest))
            self.assertEqual(guide.read_bytes(),expected)
            reopened = song_builder_desk.prepare_version(database_path(),version["id"])
            self.assertEqual(len(reopened),4)

    def test_an_old_version_can_be_forced_to_its_own_vocal_once_that_is_measured(self):
        import lead_pitch
        from song_builder_desk import prepare_version
        store, version = database()
        def pitches():
            return [song["leadPitch"] for song in prepare_version(database_path(), version["id"]).values()]
        self.assertEqual(pitches(), [None]*4)
        guide, = lead_pitch.saved_vocals()
        snapshot = store.sources(version["id"], audio=False)
        archive = {p: p.read_bytes() for p in (self.root/"History").rglob("*") if p.is_file()}
        def measure(todo, work, workers):
            for name, path in todo.items():
                self.assertEqual(str(path), guide)
                (work/(name+".json")).write_text(json.dumps([None, *[6012]*50]))
        with patch.object(lead_pitch, "measure", measure):
            self.assertEqual(lead_pitch.measure_library(self.root, self.home/"none", [guide], self.home/"work", 1), {})
        # The singer's own mic gets it. The three robots keep their written notes.
        sung = [p["cents"] for p in pitches() if p]
        self.assertEqual(sung, [[None, *[6012]*50]])
        self.assertEqual(store.sources(version["id"], audio=False), snapshot)
        for path, content in archive.items():
            self.assertEqual(path.read_bytes(), content)

    def test_sound_and_chant_imports_are_live_and_do_not_add_library_rows(self):
        import oke, karaoke_files
        (self.root/"Sounds").mkdir()
        (self.root/"Chants").mkdir()
        preset = self.root/"Sounds/Synth Choir.sound"
        preset.write_text((Path(__file__).resolve().parents[1]/"examples/sounds/Synth Choir.sound").read_text())
        (self.root/"Chants/Late Set.chant").write_text('list Voices\n  "one" in First every 2 bars\n  "two" in Second every 4 bars\n')
        nested = self.works/"Tour"/"Set"
        nested.mkdir(parents=True)
        path = nested/"Song.oke"
        text = ('import SynthChoir from "Synth Choir.sound"\nimport Voices from "Late Set.chant"\n'
                '? Chant = Voices\nB loops $Chant\n  sound = SynthChoir\n  carrier bass\nA leads fixture.full\n')
        path.write_text(text)
        _,_,loops,_ = oke.parse(text,directory=nested)
        self.assertEqual(len(loops[0].choices),2)
        self.assertEqual(loops[0].mic_settings[0]["targets"]["1"]["tal.esserintensity"],.4)
        details = {"live": dict(text=text,lead="fixture",sources=["fixture"])}
        karaoke_files.remember(self.root,path,"live",text)
        def only():
            row, = karaoke_files.scan(self.root,details).values()
            return row
        self.assertEqual(only()["version"],"live")
        preset.write_text(preset.read_text().replace("40%", "44%"))
        self.assertIsNone(only()["version"])
        preset.unlink()
        self.assertIn("Cannot import", only()["error"])
        with self.assertRaises(ValueError):
            oke.parse(text.replace("Synth Choir.sound","../outside.sound"),directory=nested)

    def test_original_manifest_appears_updates_and_disappears_without_a_database_import(self):
        import json, mido
        folder = self.root / "Songs" / "Artist" / "Record"
        folder.mkdir(parents=True)
        d = self.desk()
        def refresh():
            d.recordings_ready(d.pool.submit(d._scan_recordings, d.playlist_songs))
        path = folder/"song.json"
        path.write_text('{"title":"unfinished"}')
        refresh()
        self.assertEqual(len(d.broken_songs),1)
        self.assertIn(next(iter(d.broken_songs)),d.library.items)
        for role in ("backing","drums","guide"):
            with wave.open(str(folder/(role+".wav")),"wb") as f:
                f.setparams((1,2,48000,0,"NONE",""))
                f.writeframes(np.zeros(4*48000,"i2").tobytes())
        midi = mido.MidiFile()
        track = midi.add_track("Keys")
        track.extend([mido.Message("note_on", note=61),mido.Message("note_off",note=61,time=480)])
        midi.save(folder/"score.mid")
        manifest = dict(id="studio",title="Signal",artist="A",backing="backing.wav",guide="guide.wav",
                        drums="drums.wav",midi="score.mid",bpm=120,seconds=4,rows=[[["Start"],[[100,600]]]])
        path.write_text(json.dumps(manifest))
        refresh()
        self.assertFalse(d.broken_songs)
        self.assertEqual(d.songs["playlist-studio"]["title"],"Signal")
        self.assertEqual(d.audio.zone.finished.load("playlist-studio",None)["parts"][0]["notes"][0][2],61)
        path.write_text(json.dumps(dict(manifest,title="Edited")))
        refresh()
        self.assertEqual(d.songs["playlist-studio"]["title"],"Edited")
        path.unlink()
        refresh()
        self.assertNotIn("playlist-studio",d.library.items)


if __name__=='__main__':
    unittest.main()
