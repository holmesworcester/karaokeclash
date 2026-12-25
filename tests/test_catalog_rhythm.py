"""Recording-clock regressions for dense chords, short reattacks and authoritative score publication."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from catalog_rhythm import (
    align_attacks,
    anchors,
    hit_count,
    instrument_evidence,
    read_notes,
    stereo_pitch_review,
    transient_clock,
)
from carrier import read_score
from performance_midi import write_parts
from starred_arrangements import install_authored_midi


class CatalogRhythm(unittest.TestCase):
    def test_standalone_chart_keeps_its_own_clock_and_playable_asset(self):
        from midi_zone import add_standalone_charts

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            chart = root / "standalone" / "test-chart"
            chart.mkdir(parents=True)
            (root / "songs").mkdir()
            (root / "assets").mkdir()
            write_parts(chart / "band.mid", "Band", [("Bass", 33, 64, [[0, 500, 40, 90]])],
                        2, 120, [0])
            cut = dict(id="full", firstBar=0, bars=[0, 2], seconds=2,
                       versions=[dict(id="chart", midi="band.mid")])
            (chart / "song.json").write_text(json.dumps(dict(title="Test", artist="Band", cut=cut)))
            listing = [dict(id="existing")]
            add_standalone_charts(root, root, listing)
            self.assertEqual([row["id"] for row in listing], ["existing", "test-chart"])
            song = json.loads((root / "songs/test-chart.json").read_text())
            saved = song["cuts"][0]
            self.assertEqual(saved["bars"], [0, 2])
            asset_id = saved["versions"][0]["asset"]
            self.assertEqual((root / "assets" / (asset_id + ".mid")).read_bytes(),
                             (chart / "band.mid").read_bytes())
            notes = json.loads((root / "assets" / (asset_id + ".json")).read_text())
            self.assertEqual(notes["tracks"][0]["notes"], [[0, 500, 40, 90]])

    def test_roll_and_trimmed_midi_follow_the_same_offbeat_cut(self):
        from midi_zone import roll_grid, write_part_region
        from midi_reference import read_parts

        clock = {"downbeats": [.2, 2.2, 4.4, 6.4, 8.4], "bpm": 120}
        self.assertEqual(roll_grid(clock, 1.2, 5.4),
                         {"firstBar": 1, "bars": [-1., 1., 3.2, 5.2]})
        self.assertEqual(roll_grid({"beat_zero": .2, "bpm": 120}, 0, 3.2),
                         {"firstBar": 0, "bars": [-1.8, .2, 2.2, 4.2]})
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"chorus.mid"
            part=dict(name="Backing vocals",program=53,pan=78,
                      notes=[[.8,1.6,72,89],[2.2,2.55,72,81],[5.,6.,67,78],[6.1,6.4,67,78]])
            write_part_region(path,"Excerpt",[part],1.2,5.4,120,clock["downbeats"])
            lane,=read_parts(path)
            self.assertEqual((lane["name"],lane["program"],lane["pan"]),("Backing vocals",53,78))
            np.testing.assert_allclose(lane["notes"], [[0,.4,72,89],[1,1.35,72,81],[3.8,4.2,67,78]],atol=.001)

    def test_reviewed_recording_drives_desk_and_export_on_its_own_clock(self):
        from backing_loops import calibrated_catalog
        from clip_clock import grid_position
        from midi_zone import roll_grid

        with tempfile.TemporaryDirectory() as folder:
            backing = Path(folder) / "backing.wav"
            backing.write_bytes(b"original")
            st = backing.stat()
            backing.with_suffix(".reviewed-bars.json").write_text(json.dumps({
                "album": dict(audio=[st.st_size, st.st_mtime_ns], downbeats=[.4, 2.42, 4.46])
            }))
            raw = dict(carrierBacking=backing, downbeats=[0, 2, 4], bpm=120)
            catalog = calibrated_catalog({"album": raw, "other edition": raw})
            self.assertEqual(grid_position(catalog["album"], 2.42), 1)
            self.assertEqual(roll_grid(catalog["album"], .4, 4.46)["bars"], [0, 2.02, 4.06])
            self.assertEqual(catalog["other edition"]["downbeats"], [0, 2, 4])
            backing.write_bytes(b"replacement audio")
            self.assertEqual(calibrated_catalog({"album": raw})["album"]["downbeats"], [0, 2, 4])

    def test_reviewed_trim_does_not_shift_the_album_or_another_trim(self):
        from backing_loops import Loop, calibrated_catalog

        with tempfile.TemporaryDirectory() as folder:
            backing = Path(folder) / "backing.wav"
            backing.write_bytes(b"original")
            st = backing.stat()
            window = dict(window=[4.0, 4.0], downbeats=[.25, 2.25, 4.25, 6.25, 8.25])
            backing.with_suffix(".reviewed-bars.json").write_text(json.dumps({
                "album": dict(audio=[st.st_size, st.st_mtime_ns], windows=[window])
            }))
            original = [0, 2, 4, 6, 8, 10]
            song = calibrated_catalog({"album": dict(carrierBacking=backing, start=0, end=10,
                loop=False, downbeats=original, bpm=120)})["album"]
            for first, expected in [(1, original), (2, window["downbeats"])]:
                region = Loop("Main", "album", bars=2, first_bar=first).region(song, 10)
                self.assertEqual(region["start"], first*2)
                self.assertEqual(region["downbeats"], expected)
            self.assertEqual(song["downbeats"], original)

    def test_measured_bar_override_is_specific_to_the_backing_and_cut(self):
        from midi_zone import apply_recording_grid
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"backing.wav"
            path.write_bytes(b"fixture")
            st=path.stat()
            clocks={"main": dict(window=[12.,4.],audio=[st.st_size,st.st_mtime_ns],
                                 firstBar=0,bars=[-1.82,.18,2.18,4.18])}
            cut=dict(id="main", start=12., seconds=4., bars=[0,2,4], firstBar=1)
            for changed in [dict(cut,start=14.),dict(cut,seconds=3.)]:
                apply_recording_grid(changed,path,clocks)
                self.assertEqual(changed["bars"],[0,2,4])
            apply_recording_grid(cut,path,clocks)
            self.assertEqual((cut["firstBar"],cut["bars"]),(0,[-1.82,.18,2.18,4.18]))
            path.write_bytes(b"replacement master")
            other=dict(cut,bars=[0,2,4])
            apply_recording_grid(other,path,clocks)
            self.assertEqual(other["bars"],[0,2,4])

    def test_recorded_retriggers_and_drum_only_transient(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            sr = 16000
            kick = np.zeros(sr * 2)
            tail = np.arange(1600) / sr
            kick[19760:21360] = 0.8 * np.cos(2 * np.pi * 78 * tail) * np.exp(-tail * 45)
            keys = np.zeros_like(kick)
            times = [0.2, 0.45, 0.7, 0.95, 1.4]
            for t in times:
                u = np.arange(2720) / sr
                keys[round(t * sr) : round(t * sr) + len(u)] += (
                    0.32 * np.sin(2 * np.pi * 440 * u) * np.exp(-u * 7)
                )

            def save(file, data):
                with wave.open(str(file), "wb") as out:
                    out.setparams((1, 2, sr, len(data), "NONE", "PCM"))
                    out.writeframes((data * 30000).astype("<i2").tobytes())

            backing, drums = folder / "backing.wav", folder / "drums.wav"
            save(backing, keys + kick)
            save(drums, kick)
            actual, step = instrument_evidence(backing, drums, 0, 2)
            refs = [[round(t * 1000), round(t * 1000) + 80, 69] for t in times]
            self.assertEqual(hit_count(refs, anchors(actual, step), 45), len(times))
            self.assertEqual(hit_count(refs, [[200, 1500, 69]], 45), 1)
            beats = transient_clock(backing, drums, 0, 2)
            self.assertFalse(any(abs(b - 1235) < 40 for b in beats))
            chord = [
                dict(
                    name="Keys",
                    notes=[[222, 390, 69, 82], [226, 400, 73, 74], [467, 600, 69, 72]],
                )
            ]
            revised = align_attacks(chord, {"Keys": beats})[0]["notes"]
            self.assertLess(abs(revised[0][0] - 200), 15)
            self.assertEqual(revised[1][0] - revised[0][0], 4)
            self.assertEqual([n[-1] for n in revised], [82, 74, 72])

    def test_complete_review_keeps_legacy_extra_out_of_default_native_score(self):
        from desk_audio import DeskAudio
        from midi_zone import export_notes

        audio = DeskAudio()
        self.addCleanup(audio.close)
        song = dict(id="reviewed", bpm=120, start=0, end=2, loop=True)
        part = dict(
            source=[1],
            duration=2,
            notes=[[0, 1200, 83]],
            completeReview=True,
            previousAllParts=dict(notes=[[0, 1200, 83], [0, 1200, 82]]),
        )
        anchor = audio.load_arrangements("reviewed", song, "", part, dict(extra=[[0, 1200, 82]]), False, "")
        self.assertEqual({n[2] for n in export_notes(audio, anchor, "all")}, {83})
        self.assertEqual({n[2] for n in export_notes(audio, anchor, "previous")}, {82, 83})
        self.assertEqual({n[2] for n in export_notes(audio, anchor, "extra")}, {82})

    def test_stereo_fundamental_and_quiet_repeat_survive(self):
        mono = np.zeros((40, 128))
        stereo = np.zeros_like(mono)
        stereo[:, 60] = 1
        stereo[:8, 82] = 0.8
        parts = [
            dict(
                name="Keys",
                notes=[
                    [0, 240, 82, 90],
                    [350, 500, 82, 50],
                    [600, 800, 90, 64],
                    [600, 800, 44, 65],
                ],
            )
        ]
        revised, missing = stereo_pitch_review(parts, mono, 0.04, stereo, 0.04)
        self.assertEqual([n[2] for n in revised[0]["notes"]], [82, 82, 44])
        self.assertEqual([n[2] for n in missing], [90])

    def test_authored_violin_export_and_native_cut_share_the_same_attacks(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for name in ("backing", "drums"):
                with wave.open(str(folder / (name + ".wav")), "wb") as out:
                    out.setparams((2, 2, 48000, 0, "NONE", "PCM"))
                    out.writeframes(bytes(4 * 48000 * 4))
            chart = folder / "source.mid"
            write_parts(
                chart,
                "Artist – édition",
                [("Violin", 48, 81, [[2200, 2450, 80, 60], [2500, 2700, 83, 92]])],
                6,
                120,
            )
            from import_job import BAR

            cut = dict(end=2 * BAR, bars=2, bpm=126)
            install_authored_midi(chart, folder, cut, [2, 4, 6])
            midi = read_notes(folder / "all-parts.mid")[0]
            cache = read_score(folder / "backing.wav")
            self.assertTrue(cache["completeReview"])
            self.assertEqual([n[2:] for n in midi["notes"]], [[80, 60], [83, 92]])
            self.assertEqual([n[:3] for n in midi["notes"]], cache["notes"])
            self.assertLess(abs(midi["notes"][0][0] - 0.1 * BAR * 1000), 2)
