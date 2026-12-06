from pathlib import Path
import json
import sys
import subprocess
import tempfile
from types import SimpleNamespace
import unittest

import mido
import numpy as np
from scipy.io import wavfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from local_midi_model import melodic_parts
from split_dettato import split_dettato
from midi_reference import read_parts
from midi_zone import add_catalog_review, add_model_trials, model_directory
from dettato_voices import SR, clip_voices, combine_voices, hear_voices, voice_edition
from performance_midi import write_parts


class LocalMidiModel(unittest.TestCase):
    def test_split_preserves_tempo_changes_retriggers_and_one_percussion_track(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "model.mid"
            midi = mido.MidiFile(ticks_per_beat=220)
            clock = midi.add_track()
            clock.append(mido.MetaMessage("set_tempo", tempo=510000))
            clock.append(mido.MetaMessage("set_tempo", tempo=485000, time=130))
            for name, ch, key in [("voice", 1, 64), ("synth voice", 2, 60), ("kick", 9, 36), ("hat", 9, 42)]:
                track = midi.add_track(name)
                track.append(mido.Message("control_change", channel=ch, control=10, value=25))
                for gap in [89, 7]:
                    track.append(mido.Message("note_on", channel=ch, note=key, time=gap, velocity=98))
                    track.append(mido.Message("note_off", channel=ch, note=key, time=128))
            midi.save(source)
            out = root / "job"
            result = split_dettato(source, out)
            self.assertEqual((out / result["rawMidi"]).read_bytes(), source.read_bytes())
            self.assertEqual([p["role"] for p in result["parts"].values()], ["mixed-vocals", "instrument", "percussion"])
            expected = sorted((p["channel"], n) for p in read_parts(source) for n in p["notes"])
            actual = sorted((p["channel"], n) for part in result["parts"].values()
                            for p in read_parts(out / part["midi"]) for n in p["notes"])
            self.assertEqual(actual, expected)
            drums = mido.MidiFile(out / result["parts"]["percussion"]["midi"])
            self.assertEqual(len(drums.tracks), 2)
            self.assertTrue(any(m.type == "control_change" and m.value == 25 for m in drums.tracks[1]))

    def test_dettato_trial_keeps_drums_and_original_clock_alongside_previous_options(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            assets = root / "assets"
            assets.mkdir()
            mid = mido.MidiFile()
            for name, channel, key in [("synth lead", 0, 67), ("Drums", 9, 42)]:
                track = mid.add_track(name)
                track.append(mido.Message("note_on", channel=channel, note=key, time=480))
                track.append(mido.Message("note_off", channel=channel, note=key, time=120))
            mid.save(root / "dettato.mid")
            (root / "dettato.json").write_text(json.dumps(
                dict(input="isolated backing", finding="Opening plucks measured separately.")))
            write_parts(root / "yourmt3.mid", "Earlier trial",
                        [("Keys", 0, 64, [[500, 620, 67]])], 1, 120)
            cut = dict(versions=[dict(id="all", asset="default"), dict(id="raw", asset="archive")])
            entry = {}
            add_catalog_review(root, entry, cut, assets)
            self.assertEqual([v["id"] for v in cut["versions"]], ["all", "dettato", "yourmt3", "raw"])
            self.assertTrue(entry["compared"])
            trial = cut["versions"][1]
            self.assertIn("isolated backing", trial["description"])
            self.assertIn("Opening plucks", trial["description"])
            self.assertEqual((assets / (trial["asset"] + ".mid")).read_bytes(), (root / "dettato.mid").read_bytes())
            tracks = json.loads((assets / (trial["asset"] + ".json")).read_text())["tracks"]
            self.assertEqual([(t["name"], t["channel"], t["notes"][0][:3]) for t in tracks],
                             [("synth lead", 0, [500, 625, 67]), ("Drums", 9, [500, 625, 42])])

    def test_quiet_wide_backing_singers_survive_a_centered_lead_and_held_vowel(self):
        t = np.arange(2 * SR) / SR

        def singer(key, start, end):
            fundamental = 440 * 2**((key-69)/12)
            phase = 2*np.pi*fundamental*t + .1*np.sin(2*np.pi*5.1*t)
            envelope = np.clip((t-start)*30, 0, 1) * np.clip((end-t)*24, 0, 1)
            return envelope * sum(np.sin(i*phase)*gain for i, gain in
                                  enumerate([0, .8, .44, .29, .2, .13, .1]))

        lead = singer(64, .12, .77) + singer(67, .82, 1.63)
        backing = .10*(singer(47, .35, 1.82) + singer(59, .82, 1.54))
        # The two background voices cancel completely in mono.
        stereo = np.stack([lead+backing, lead-backing], axis=1)*.29
        with tempfile.TemporaryDirectory() as folder:
            stem = Path(folder) / "singers.wav"
            wavfile.write(stem, SR, (32767*stereo).astype("int16"))
            notes = hear_voices(stem, 0, 2)
        sounding = lambda ms: {k for a,b,k,v in notes if a <= ms < b}
        self.assertTrue({47, 64} <= sounding(530))
        self.assertTrue({47, 59, 67} <= sounding(1050))
        self.assertFalse({92, 95} & {k for a,b,k,v in notes})  # upper partials of the lead
        self.assertEqual(sum(k == 67 for a,b,k,v in notes), 1)

    def test_practice_cut_preserves_pickup_drums_repeated_chant_and_separate_solo_channels(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            assets = root / "assets"
            assets.mkdir()
            midi = mido.MidiFile(ticks_per_beat=500)
            for name, channel, key in [("Synth", 0, 67), ("Drums", 9, 42)]:
                track = midi.add_track(name)
                track.append(mido.Message("note_on", channel=channel, note=key, time=300, velocity=90))
                track.append(mido.Message("note_off", channel=channel, note=key, time=600))
            raw = root / "full.mid"
            midi.save(raw)
            cut = dict(id="choir/wordless chorus", versions=[dict(id="all", asset="reviewed")])
            d = model_directory(root, cut["id"])
            d.mkdir(parents=True)
            vocal = combine_voices([[200, 700, 48, 86], [720, 950, 48, 84]],
                                   [[225, 675, 48, 60], [580, 760, 48, 64], [550, 830, 55, 72]])
            stems = {"Backing vocals": clip_voices(vocal, .5, .4),
                     "Lead vocal": [[0,400,64,88]]}
            voice_edition(raw, d/"dettato.mid", .5, .4, stems)
            voice_edition(raw, d/"dettato-raw.mid", .5, .4, {})
            (d/"dettato.json").write_text(json.dumps(dict(voices={"Backing vocals":3,"Lead vocal":1})))
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                            "sine=frequency=246:duration=0.4", str(d/"dettato-input.mp3")], check=True)
            add_model_trials(root, {}, cut, assets)
            self.assertEqual([v["id"] for v in cut["versions"]], ["all", "dettato", "dettato-raw"])
            self.assertIn("vocals", cut["versions"][1]["label"])
            reference = cut["versions"][1]["recording"]
            self.assertEqual(reference, cut["versions"][2]["recording"])
            self.assertEqual((root/reference).read_bytes(), (d/"dettato-input.mp3").read_bytes())
            self.assertNotIn("recording", cut["versions"][0])
            def published(i):
                return {t["name"]: t for t in json.loads(
                    (assets/(cut["versions"][i]["asset"]+".json")).read_text())["tracks"]}
            with_voices, native = published(1), published(2)
            self.assertEqual({k: with_voices[k] for k in native}, native)
            self.assertEqual(native["Drums"]["channel"], 9)
            self.assertEqual(native["Synth"]["notes"][0][:3], [0, 400, 67])
            self.assertEqual([n[:3] for n in with_voices["Backing vocals"]["notes"]],
                             [[0, 200, 48], [50, 330, 55], [220, 400, 48]])
            self.assertEqual(len({t["channel"] for t in with_voices.values()}), 4)

    def test_full_model_note_ringing_past_the_audio_stops_on_its_last_sample(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            midi = mido.MidiFile(ticks_per_beat=220)
            tr = midi.add_track("Guitar")
            tr.append(mido.Message("control_change", channel=3, control=10, value=27))
            tr.append(mido.Message("note_on", channel=3, note=48, velocity=83, time=12))
            tr.append(mido.Message("note_off", channel=3, note=48, time=800))
            raw = root / "native.mid"
            midi.save(raw)
            output = root / "with-vocals.mid"
            counts = voice_edition(raw, output, 0, 1, {"Choir": [[100,240,61,70], [999,1000,62,80]]},
                                   whole=True)
            self.assertEqual(counts, {"Choir": 1})
            native, edited = read_parts(raw)[0], read_parts(output)[0]
            self.assertGreater(native["notes"][0][1], 1.8)
            self.assertEqual(edited["notes"][0], [native["notes"][0][0], 1, 48, 83])
            self.assertEqual((edited["channel"], edited["pan"]), (3, 27))

    def test_two_strikes_across_a_segment_boundary_and_a_drum_on_the_same_pitch(self):
        def note(a, b, program, drum=False):
            return SimpleNamespace(onset=a, offset=b, program=program, is_drum=drum, pitch=67)

        parts = melodic_parts(
            [note(1.94, 2.22, 40), note(1.946, 2.23, 48), note(2.16, 2.4, 48),
             note(.5, 2.5, 128, True), note(1, 3, 100)],
            {"40": [48, "Strings"], "48": [48, "Strings"], "100": [100, "Singing Voice"]}, 2.32)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            assets = root / "assets"
            assets.mkdir()
            trial = root / "yourmt3.mid"
            write_parts(trial, "Example", parts, 2.32, 120)
            (root / "review.json").write_text('{"status":"trial","findings":[],"musicStart":0.5}')
            cut = dict(versions=[dict(id="all", asset="prior"), dict(id="raw", asset="other")], seconds=2.32)
            add_catalog_review(root, {}, cut, assets)
            self.assertEqual([v["id"] for v in cut["versions"]], ["all", "yourmt3", "raw"])
            self.assertEqual(cut["musicStart"], .5)
            tracks = {p["name"]: p for p in read_parts(assets / (cut["versions"][1]["asset"] + ".mid"))}
            self.assertEqual(set(tracks), {"Strings", "Singing Voice"})
            self.assertEqual(tracks["Singing Voice"]["program"], 53)
            spans = [(round(a, 3), round(b, 3)) for a, b, *_ in tracks["Strings"]["notes"]]
            self.assertEqual(spans, [(1.94, 2.16), (2.16, 2.32)])
