"""Sing the named parts of one recording from .oke, through the native desk."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

import mido
import numpy as np

import oke
import song_parts
import song_builder_desk_native_test as native
from audio import FP, decode
from desk import Desk
from desk_audio import DeskAudio
from desk_catalog import DeskCatalog
from song_builder_desk import prepare_version
from song_builder_playlist import FinishedRecordings
from song_key import vocal_scale_mask
from song_parts import write_reviewed
from test_singing import prepare_vocal

RATE = 48000
SECONDS = 16
KEY = "duet-fixture--1a2b3c"
SONG = "playlist-" + KEY
ROBOT = [[8000, 9000, 50], [8000, 9000, 57], [9000, 10000, 53], [14000, 15000, 55]]
DUET = """B sings DuetFixture.nate
C sings DuetFixture.robot
  sound = "doin-it-right"
A leads DuetFixture.pink
"""


def tone(pitch, start, end):
    t = np.arange(SECONDS * RATE) / RATE
    return .3 * np.sin(2*np.pi*440*2**((pitch-69)/12)*t) * ((t >= start) & (t < end))


def stem(path, pcm):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "f32le", "-ar", str(RATE), "-ac", "1",
                    "-i", "-", str(path)], input=pcm.astype("<f4").tobytes(), check=True)


def level(pcm, start, end):
    return np.std(pcm[round(start*RATE):round(end*RATE)].astype(float))


class DuetRecording(unittest.TestCase):
    """One recording with two singers, a robot and a harmony, each on its own seconds."""
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.zone = self.root / "tracks/midi-zone"
        (self.zone / "songs").mkdir(parents=True)
        (self.zone / "library.json").write_text("[]")
        (self.zone / "soundfont.sf2").symlink_to("/usr/share/sounds/sf2/TimGM6mb.sf2")
        self.recordings = self.root / "private/playlist-extraction/recordings"
        self.folder = self.recordings / KEY
        self.folder.mkdir(parents=True)
        self.enterContext(patch.dict(os.environ, KARAOKE_DATA=str(self.root), KARAOKE_MIDI_ZONE=str(self.zone),
                                     KARAOKE_SONG_BUILDER_DB=str(self.root / "takes/versions.sqlite3")))
        beat = (np.arange(SECONDS*RATE) % (RATE//2)) < RATE//50
        for name, pcm in (("backing", tone(48, 0, 16)), ("drums", .2*beat*tone(40, 0, 16)),
                          ("guide", tone(60, 2, 8) + tone(50, 8, 10))):
            stem(self.folder / (name + ".wv"), pcm)
        midi = mido.MidiFile()
        track = midi.add_track("vocals")
        track.extend([mido.Message("note_on", note=60, velocity=90, time=960),
                      mido.Message("note_off", note=60, time=480)])
        for name in ("vocals", "all-parts"):
            midi.save(self.folder / (name + ".mid"))
        self.extract()
        (self.folder / "complete.json").write_text("{}")
        self.finished = FinishedRecordings.for_zone(self.zone)

    def extract(self, **changes):
        """What a run of the playlist extractor leaves in the recording's own folder."""
        source = dict(seconds=SECONDS, sha256=sha256(b"master").hexdigest())
        (self.folder / "source.json").write_text(json.dumps(source))
        data = dict(title="Duet fixture", artist="Test", bpm=120, downbeats=[float(t) for t in range(0, 16, 2)],
                    rows=[[["Both", "of", "us"], [[2000, 2500], [2500, 3000], [3000, 4000]]],
                          [["Then", "alone"], [[6000, 6500], [6500, 7500]]]],
                    key="C major", keySource="provided", backingHarmonyMs=[],
                    backingHarmonyByLead={"vocals": [], "recorded-lead": []},
                    extraction=dict(lyricPart="vocals", parts={
                        "vocals": dict(role="mixed-vocals", label="Voice", midi="vocals.mid", audio="guide.wv")}))
        data.update(changes)
        (self.folder / "analysis.json").write_text(json.dumps(data))

    def review(self, offset=0, scale=1):
        """Write parts from an older copy, `offset` ms behind it and `scale` times its length."""
        def old(ms):
            return (ms-offset)/scale
        audio = {}
        for name, pitch, start, end in (("pink", 60, 2, 4), ("nate", 55, 4, 8), ("robot", 50, 8, 10)):
            audio[name] = self.root / (name + ".wav")
            stem(audio[name], tone(pitch, old(start*1000)/1000, old(end*1000)/1000))
        # The older accompaniment lacks the robot and stops before the recording does.
        stem(self.root / "without-robot.wav", tone(43, 0, 12)[:12*RATE])

        def late(rows):
            return [[old(a), old(b), *rest] for a, b, *rest in rows]
        return write_reviewed(self.recordings, KEY, dict(
            pink=dict(role="lead-vocal", label="P!nk", audio=audio["pink"],
                      rows=[[["Just", "a", "little"], late([[2000, 2500], [2500, 3000], [3000, 4000]])]]),
            nate=dict(role="lead-vocal", label="Nate", audio=audio["nate"],
                      rows=[[["Never", "broken"], late([[4000, 5000], [5000, 8000]])]]),
            robot=dict(role="backing-vocal-loop", label="Robot", audio=audio["robot"], notesMs=late(ROBOT),
                       backing=(self.root / "without-robot.wav", 0),
                       rows=[[["Doing", "it"], late([[8000, 9000], [9000, 10000]])],
                             [["Right"], late([[14000, 15000]])]]),
            harmony=dict(role="lead-harmony", label="Harmony", follows="lead",
                         intervalsMs=late([[2000, 4000, [4]]]), phraseSpansMs=late([[2000, 4000]])),
            **{"nate-harmony": dict(role="lead-harmony", label="Harmony for Nate", follows="nate",
                                    intervalsMs=late([[4000, 8000, [-5]]]), phraseSpansMs=late([[4000, 8000]]))},
        ), (scale, offset))

    def save(self, text):
        path = self.root / "take.oke"
        path.write_text(text)
        take = oke.save_performance(path, "Parts")
        return take, prepare_version(oke.database_path(), take["id"])


class SongParts(DuetRecording):

    def test_an_early_ending_leaves_out_the_line_it_cuts_off(self):
        self.extract(rows=[[["Both", "of", "us"], [[2000, 2500], [2500, 3000], [3000, 4000]]],
                           [["Nearly", "all", "of", "this"], [[4500, 5000], [5000, 5500], [5500, 5900], [6000, 6500]]],
                           [["Tryin'", "to", "make", "ends"], [[7500, 7900], [8000, 8400], [8400, 9000], [9000, 9500]]]])
        text = f"A leads {SONG}.full\n  drums = 0 dB\n"

        def lines(text):
            _, songs = self.save(text)
            lead = next(song for song in songs.values() if song["builderLead"])
            return [" ".join(row[0]) for row in lead["rows"]["lead"]]
        self.assertEqual(lines(text), ["Both of us", "Nearly all of this", "Tryin' to make ends"])
        # Bar 4 ends at 8 seconds, one word into the last line.
        self.assertEqual(lines(text + "  end at bar 4\n"), ["Both of us", "Nearly all of this"])

    def test_a_robot_part_marks_the_words_that_start_with_a_consonant(self):
        self.review()
        _, songs = self.save(DUET)
        robot = next(s for s in songs.values() if s["builderMic"] == 2)
        self.assertEqual(robot["builderDips"], [8., 14.])  # "Doing" and "Right", not "it".

    def test_bass_sits_between_kicks_on_full_and_leaves_stripped_alone(self):
        from playback import playback_files
        # The bass lands between drum hits, well after the last word. The
        # original instrumental has a continuous tone we must never hear.
        stem(self.folder / "bass.wv", tone(35, 11.15, 11.4)[:12*RATE])
        text = f"A leads {SONG}.full\n  drums = -10 dB\n"
        _, plain = self.save(text)
        take, mixed = self.save(text + "  bass = -13 dB\n")
        full, stripped = [decode(p, 1) for p in playback_files(next(iter(mixed.values())))]
        np.testing.assert_array_equal(stripped, decode(next(iter(plain.values()))["bed"], 1))
        self.assertEqual(len(full), SECONDS * RATE)
        self.assertGreater(level(full, 11.16, 11.39), 500)
        self.assertLess(level(stripped, 11.16, 11.39), 2)
        self.assertLess(level(full, 11.05, 11.12), 2)
        self.assertLess(level(full, 11.42, 11.48), 2)
        self.assertGreater(level(full, 15., 15.02), 50)
        np.testing.assert_allclose(full[15*RATE:], stripped[15*RATE:], atol=2)
        _, quieter = self.save(text + "  bass = -19 dB\n")
        reduced = decode(next(iter(quieter.values()))["bed"], 1)
        self.assertAlmostEqual(level(full, 11.16, 11.39)/level(reduced, 11.16, 11.39), 2., delta=.02)
        self.assertNotIn("full", take["okeLevels"])

    def test_bass_requires_its_own_stem_and_cannot_double_the_accompaniment(self):
        text = f"A leads {SONG}.full\n  bass = -13 dB\n"
        with self.assertRaisesRegex(ValueError, "no isolated bass stem"):
            self.save(text)
        for setting in ("backing = full -16 dB", "backing bars 1..2"):
            with self.subTest(setting=setting), self.assertRaisesRegex(ValueError, "already includes bass"):
                oke.parse(text + "  " + setting)

    def test_reviewed_parts_survive_extraction_and_keep_the_harmony_targets(self):
        before = self.finished.library()[0]["revision"]
        self.assertEqual(self.finished.load(SONG, None)["backingHarmonyMs"], [])
        path = self.review()
        self.assertNotEqual(self.finished.library()[0]["revision"], before)
        # A better separation replaces every automatic estimate, including its own harmony.
        automatic = [[2100, 2200, [7]]]
        self.extract(backingHarmonyMs=automatic,
                     backingHarmonyByLead={"vocals": automatic, "recorded-lead": automatic})
        self.assertEqual(self.finished.load(SONG, None)["backingHarmonyMs"], [[2000, 4000, [4]]])
        song = DeskCatalog(self.zone).playlist_song(self.finished.library()[0])
        # The desk sends these rows and the key to the tuner, four intervals to a row.
        spec, _, _, _, rows, count, *_ = DeskAudio.clock_args(
            SimpleNamespace(region=dict(song, backingScoreId=""), origin=0), SONG)
        self.assertEqual((list(rows), count), ([2000, 4000, 4, 128, 128, 128], 1))
        self.assertEqual(spec[9], vocal_scale_mask("C major"))
        nate = self.finished.part(SONG, "nate")
        self.assertEqual((nate["label"], nate["backingHarmonyMs"]), ("Nate", [[4000, 8000, [-5]]]))
        # A harmony singer reads the lead's words, only where the two sing together.
        harmony = self.finished.part(SONG, "harmony")
        self.assertEqual([w["text"] for w in harmony["words"]], ["Both", "of", "us"])
        # Parts timed on one master must not play over a different one.
        path.write_text(path.read_text().replace(sha256(b"master").hexdigest(), "0"*64))
        with self.assertRaisesRegex(ValueError, "another recording"):
            self.finished.load(SONG, None)

    def test_a_part_from_an_older_copy_lands_on_this_recordings_clock(self):
        for offset, scale in ((-1360, 1), (30, 1), (-1360, .996), (40, 1.004)):
            with self.subTest(offset=offset, scale=scale):
                self.review(offset, scale)
                nate = self.finished.part(SONG, "nate")
                self.assertEqual([(w["text"], w["start"], w["end"]) for w in nate["words"]],
                                 [("Never", 4., 5.), ("broken", 5., 8.)])
                self.assertEqual(nate["backingHarmonyMs"], [[4000, 8000, [-5]]])
                pcm = decode(nate["audio"], 1)
                self.assertEqual(len(pcm), SECONDS*RATE)
                self.assertGreater(level(pcm, 4.01, 4.2), 1000)
                self.assertGreater(level(pcm, 7.8, 7.99), 1000)
                self.assertLess(max(level(pcm, 3.8, 3.99), level(pcm, 8.01, 8.2)), 10)
                robot = next(v for v in self.finished.load(SONG, None)["voices"] if v["id"] == "robot")
                np.testing.assert_allclose([n[:3] for n in robot["notes"]],
                                           [[a/1000, b/1000, k] for a, b, k in sorted(ROBOT)], atol=.002)

    def test_each_mic_gets_its_own_words_guide_and_harmony_targets(self):
        self.review()
        # This test measures the instrumental with the robot removed and
        # its return to the original backing after the shorter edit ends.
        take, songs = self.save(DUET + "  backing = full 0 dB\n")
        gold, red, blue = (songs[f"built-{take['id']}-mic-{i}"] for i in (0, 1, 2))
        self.assertEqual([r[0] for r in gold["rows"]["lead"]], [["Just", "a", "little"]])
        self.assertEqual([r[0] for r in red["rows"]["lead"]], [["Never", "broken"]])
        self.assertEqual([r[0] for r in blue["rows"]["lead"]], [["Doing", "it"], ["Right"]])
        self.assertEqual([s["builderLead"] for s in (gold, red, blue)], [True, True, False])
        self.assertEqual([s["title"] for s in (gold, red, blue)], ["Parts · P!nk", "Parts · Nate", "Parts · Robot"])
        self.assertEqual([s["backingHarmonyMs"] for s in (gold, red, blue)], [[], [[4000, 8000, [-5]]], []])
        self.assertTrue(all(s["keyTimeline"][0]["key"] == "C major" for s in (gold, red, blue)))
        # The robot plays its own written notes.
        self.assertEqual([[round(a, 2), round(b, 2), k] for a, b, k, *_ in blue["builderNotes"]],
                         [[a/1000, b/1000, k] for a, b, k in sorted(ROBOT)])
        self.assertEqual(set(blue["builderPresets"]), {"doin-it-right"})
        self.assertEqual([(p.title, p.first_bar, p.last_bar) for p in songs[next(iter(songs))]["okeSections"]],
                         [("Robot", 5, 5), ("Robot", 8, 8)])
        # Test vocals plays each singer's own recording, with the others silent.
        for song, (start, end) in ((gold, (2, 4)), (red, (4, 8)), (blue, (8, 10))):
            pcm = prepare_vocal(song, source="extracted")
            self.assertGreater(level(pcm, start+.1, end-.1), 1000)
            self.assertLess(level(pcm, 0, start-.1), 10)
            self.assertLess(level(pcm, end+.1, 15), 10)
        # The robot leaves the accompaniment when somebody sings it, up to the end of the song.
        with wave.open(str(gold["bed"]), "rb") as bed:
            rate, channels = bed.getframerate(), bed.getnchannels()
            pcm = np.frombuffer(bed.readframes(bed.getnframes()), "<i2").reshape(-1, channels).mean(axis=1)

        def bed_level(note, start):
            block = pcm[start*rate:(start+2)*rate]
            spectrum = abs(np.fft.rfft(block*np.hanning(len(block))))
            return spectrum[abs(np.fft.rfftfreq(len(block), 1/rate) - 440*2**((note-69)/12)) < 2].max()
        self.assertGreater(bed_level(43, 8), 20*bed_level(48, 8))
        self.assertGreater(bed_level(48, 13), 20*bed_level(43, 13))
        # The saved take holds its own copies of the parts.
        for path in (self.recordings.parent / "parts" / KEY).iterdir():
            path.unlink()
        self.assertEqual(prepare_version(oke.database_path(), take["id"])[red["id"]]["rows"], red["rows"])

    def test_named_parts_resolve_their_own_mic_cues_and_keep_their_midi(self):
        self.review()
        take, songs = self.save("""sound Bright
  voice = tal
  tal.ess = 40%
B sings DuetFixture.nate
  at "broken"
    harmony_level = -3 dB
C sings DuetFixture.robot
  sound = Bright
  after "Doing it"
    delay = on
A leads DuetFixture.pink
  at "little"
    reverb = 25%
""")
        robot = songs[f"built-{take['id']}-mic-2"]
        self.assertFalse(robot["builderLead"])
        self.assertEqual([[round(a, 2), round(b, 2), k] for a, b, k, *_ in robot["builderNotes"]],
                         [[a/1000, b/1000, k] for a, b, k in sorted(ROBOT)])
        cues = next(iter(songs.values()))["micCues"]
        self.assertEqual([(c["mic"], c["time"]) for c in cues], [(2,0.), (0,3.), (1,5.), (2,10.)])
        self.assertEqual(cues[0]["values"]["tal.esserintensity"], .40)
        with self.assertRaisesRegex(ValueError, 'No match for at "broken"'):
            self.save('A leads DuetFixture.pink\n  at "broken"\n    reverb = 25%')

    def test_the_whole_lead_can_sing_beside_its_harmony(self):
        self.review()
        take, songs = self.save("A leads DuetFixture.lead\nB sings DuetFixture.harmony\n")
        gold, red = (songs[f"built-{take['id']}-mic-{i}"] for i in (0, 1))
        self.assertEqual([r[0] for r in gold["rows"]["lead"]], [["Both", "of", "us"], ["Then", "alone"]])
        self.assertEqual([r[0] for r in red["rows"]["lead"]], [["Both", "of", "us"]])
        # Handing the harmony to a singer leaves the lead's autoharmony targets in place.
        self.assertEqual(gold["backingHarmonyMs"], [[2000, 4000, [4]]])
        self.assertEqual(red["backingHarmonyMs"], [])

    def test_loop_uses_robot_chords_but_keeps_the_chosen_words_and_recording(self):
        self.review()
        text = (f'B loops "Both of us" in {SONG} every 1 bar\n'
                '  carrier = robot\n'
                'A leads DuetFixture.lead\n')
        take, songs = self.save(text)
        red = songs[f"built-{take['id']}-mic-1"]
        self.assertEqual([(round(a, 3), k) for a, _, k, *_ in red["builderNotes"]],
                         [(a/1000, k) for a, _, k in sorted(ROBOT)])
        self.assertEqual([r[0] for r in red["rows"]["lead"]], [["Both", "of", "us"]]*2)
        self.assertEqual([(p.title, p.first_bar, p.last_bar) for p in red["okeSections"]],
                         [("Robot", 5, 5), ("Robot", 8, 8)])
        self.assertEqual([(src, dst) for _, src, _, dst, *_ in red["recordedPhrases"]],
                         [(2., 8.), (2., 14.)])
        self.assertEqual(red["okeText"], text)
        # The take must reopen even if the reviewed vocal MIDI is later replaced.
        for path in (self.recordings.parent / "parts" / KEY).glob("*.mid"):
            path.unlink()
        reopened = prepare_version(oke.database_path(), take["id"])[red["id"]]
        self.assertEqual(reopened["builderNotes"], red["builderNotes"])

    def test_wordless_choir_can_share_a_carrier_with_an_instrument(self):
        self.review()
        song = self.finished.load(SONG, None)
        # An a cappella intro with no words on the choir track. The
        # instrument and voice have the same local ID in different groups.
        song["voices"].append(dict(id="intro", label="Backing vocals",
                                   notes=[[0., 1., 64, 88], [0., 1., 67, 88]]))
        song["voices"].insert(1, dict(id="unlabeled", notes=[[0., 1., 70, 80]]))
        song["parts"].append(dict(id="intro", label="Piano", notes=[[2., 3., 48, 90]]))
        song["percussion"].append(dict(id="kit", label="Kit", notes=[[0., 1., 36, 90]]))
        text = (f'B loops "Both of us" in {SONG} every 1 bar\n'
                '  carrier = "Backing vocals" + piano\n'
                f'A leads {SONG}.full\n')
        with patch.object(FinishedRecordings, "load", return_value=song):
            draft, sources = oke.arrange(text, "Intro", self.zone)
            score = oke.audio.compile_draft(song, sources, draft)
            self.assertEqual([(e["start"], e["pitch"]) for e in score["events"]],
                             [(0., 64), (0., 67), (2., 48)])
            self.assertEqual([t["label"] for t in song["parts"]], ["Piano"])
            for name in ("Kit", "Missing"):
                with self.assertRaisesRegex(ValueError, "unique carrier"):
                    oke.arrange(text.replace("Backing vocals", name), "Invalid", self.zone)
            song["voices"].append(dict(song["voices"][-1], id="second"))
            with self.assertRaisesRegex(ValueError, "unique carrier"):
                oke.arrange(text, "Ambiguous", self.zone)

    def test_one_window_can_hold_both_singers(self):
        self.review()
        # The two sing one line together, a hair apart as people do.
        path = self.recordings.parent / "parts" / KEY / "parts.json"
        saved = json.loads(path.read_text())
        together = ["Now", "we", "both"]
        saved["parts"]["pink"]["rows"].append([together, [[11000, 11500], [11500, 12000], [12000, 13000]]])
        saved["parts"]["nate"]["rows"].append([together, [[11040, 11530], [11530, 12040], [12040, 13050]]])
        path.write_text(json.dumps(saved))
        take, songs = self.save("A leads DuetFixture.pink + DuetFixture.nate\n")
        gold, red = (songs[f"built-{take['id']}-mic-{i}"] for i in (0, 1))
        self.assertEqual(gold["singers"], {"lead": "P!nk", "part:nate": "Nate"})
        self.assertEqual({k: [r[0] for r in rows] for k, rows in gold["rows"].items()},
                         {"lead": [["Just", "a", "little"], together], "part:nate": [["Never", "broken"]]})
        self.assertEqual(gold["title"], "Parts · P!nk + Nate")
        # The second window stays free, and the one mic follows whichever singer has a harmony.
        self.assertFalse(red["builderLead"])
        self.assertEqual(gold["backingHarmonyMs"], [[4000, 8000, [-5]]])
        pcm = prepare_vocal(gold, source="extracted")
        self.assertGreater(min(level(pcm, 2.1, 3.9), level(pcm, 4.1, 7.9)), 1000)
        self.assertLess(level(pcm, 8.1, 10), 10)
        # Where two charts overlap, the first singer's targets win.
        take, songs = self.save("A leads DuetFixture.lead + DuetFixture.nate\n")
        self.assertEqual(songs[f"built-{take['id']}-mic-0"]["backingHarmonyMs"],
                         [[2000, 4000, [4]], [4000, 8000, [-5]]])
        self.assertEqual(list(song_parts.gaps(0, 10, [(2, 4, 0), (3, 5, 0), (9, 12, 0)])), [(0, 2), (5, 9)])

    def test_mistakes_name_the_part_that_needs_attention(self):
        self.review()
        for text, message in (
            (DUET.replace("nate", "nobody"), "No sung part named 'nobody'. Choose .*nate"),
            (DUET.replace("DuetFixture.nate", "Firework.nate"), "Parts share one recording"),
            (DUET.replace("C sings", "B sings"), "B already sings a part"),
            (DUET.replace("doin-it-right", "tin-can"), "Unknown sound"),
            (DUET.replace("robot", "nate"), "nate needs written notes"),
            (DUET.replace("DuetFixture.robot", "DuetFixture.robot + DuetFixture.nate"), "one part"),
            ("A leads DuetFixture.pink + DuetFixture.pink\n", "same part twice"),
            ("A leads DuetFixture.full + DuetFixture.nate\n", "Name each singer"),
            ("A leads DuetFixture.pink + Firework.lead\n", "Parts share one recording"),
            (DUET.replace("DuetFixture", "Elsewhere"), "Use the full recording ID"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                self.save(text)

    def test_native_desk_harmonizes_and_tunes_each_singer(self):
        from test_backing_harmonies import hz, vowel
        self.review()
        take, _ = self.save(DUET)
        self.enterContext(patch("desk.STATE", self.root / "state.json"))
        with patch("desk.catalog", return_value={}), patch.object(DeskAudio, "resources"):
            self.desk = desk = Desk()
        self.addCleanup(desk.close)
        desk.load_built_version(take["id"], playlist=True)
        native.BuiltDesk.wait_for(self, lambda: desk.ready and desk.preparing_version is None)
        self.assertEqual([desk.vocal_modes[i].get_active_id() for i in (3, 0, 1)],
                         ["autoharmony", "autoharmony", "off"])

        def render(lane, note, start, end):
            voice = vowel(np.full(SECONDS*RATE, note)).astype("f4")
            inputs = (FP*4)()
            inputs[lane] = voice.ctypes.data_as(FP)
            for i in range(4):
                desk.audio.call("live", i, int(i == lane))
            desk.audio.call("backing_enabled", False)
            desk.audio.call("transport", 1, 0)
            desk.audio.call("transport", 0, 1)
            out = np.zeros((2, SECONDS*RATE), "f4")
            desk.audio.call("render", inputs, *(x.ctypes.data_as(FP) for x in out), out.shape[1])
            desk.audio.call("transport", 0, 0)
            block = out.sum(axis=0)[round(start*RATE):round(end*RATE)]
            spectrum = abs(np.fft.rfft(block*np.hanning(len(block))))
            freq = np.fft.rfftfreq(len(block), 1/RATE)
            return lambda pitch: spectrum[abs(freq-hz(pitch)) < 3].max()

        # Nate sings a slightly sharp G. The desk tunes it and adds the D below from Nate's chart.
        inside, outside = render(0, 67.3, 5, 7), render(0, 67.3, 11, 13)
        self.assertGreater(inside(67), 10*inside(67.6))
        self.assertGreater(inside(62), 15*outside(62))
        # The other lead has no harmony part, so Nate's chart stays off that mic.
        lead = render(3, 67.3, 5, 7)
        self.assertGreater(lead(67), 10*lead(67.6))
        self.assertGreater(inside(62)/inside(67), 15*lead(62)/lead(67))
        # The robot sings the written chord whatever pitch the singer speaks at.
        first, second = render(1, 61.4, 8.3, 8.9), render(1, 61.4, 9.3, 9.9)
        self.assertGreater(first(57)/first(53), 5*second(57)/second(53))


if __name__ == "__main__":
    unittest.main()
