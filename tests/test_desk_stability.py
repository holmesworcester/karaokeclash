"""Fast unit and stress tests for desk software stability across native, .oke, UI, MIDI, and persistence layers."""
import ctypes as C
import json
import math
import os
from pathlib import Path
import struct
import tempfile
import threading
import unittest
from unittest import mock
import wave

import numpy as np

import clip_clock
import desk
import desk_audio
import desk_catalog
import desk_midi
import import_queue
import karaoke_files
import lyric_censor
import oke
import oke_fit
import oke_live
import oke_merge
import oke_sounds
import recording_timing
import session_log
import song_builder_desk
import song_builder_store


def _make_wav(path, frames=4800, rate=48000):
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(b"\x00\x00" * frames * 2)


class NativeEngineStability(unittest.TestCase):
    """Exercise the real native transport.so against adversarial controls, bounds, and concurrency."""

    def setUp(self):
        self.audio = desk_audio.DeskAudio()

    def tearDown(self):
        self.audio.close()

    def _render(self, n=256, mic_value=0.25):
        bufs = [np.full(n, mic_value, dtype=np.float32) for _ in range(4)]
        ptrs = (desk_audio.FP * 4)(*(b.ctypes.data_as(desk_audio.FP) for b in bufs))
        left = np.zeros(n, dtype=np.float32)
        right = np.zeros(n, dtype=np.float32)
        self.audio.call(
            "render",
            ptrs,
            left.ctypes.data_as(desk_audio.FP),
            right.ctypes.data_as(desk_audio.FP),
            n,
        )
        return left, right

    def test_bounds_and_invalid_inputs_never_crash(self):
        a = self.audio
        # Invalid pitches and durations
        a.call("note", b"bad", 0.0, 1.0, -5)
        a.call("note", b"bad", 0.0, 1.0, 200)
        a.call("note", b"bad", float("nan"), 1.0, 60)
        a.call("note", b"bad", 0.0, 1.0, 60)
        a.call("score", b"bad", -1.0, None, 100)
        # Missing score in score_grid (used to throw std::out_of_range across extern "C")
        a.call("score_grid", b"does-not-exist", 0.0, float("nan"), None, 0)
        # Out-of-bounds lanes, leader indices, and sample slots
        a.call("carrier_clock", -1, 99, float("nan"))
        a.call("carrier_clock", 0, 99, float("nan"))
        sample = np.full(64, 0.1, dtype=np.float32)
        a.call("sample", -1, sample.ctypes.data_as(desk_audio.FP), 64)
        a.call("sample", 99, sample.ctypes.data_as(desk_audio.FP), 64)
        self.assertEqual(a.call("hear", -1, 0), 0)
        self.assertEqual(a.call("hear", 0, 99), 0)
        # Unopened client routes & ports
        self.assertFalse(bool(a.call("ports", 1)))
        self.assertEqual(a.call("route", 1, 99, b"x"), -1)
        self.assertEqual(a.call("route", 0, 0, b""), -1)
        # Invalid prepare arguments (0 bpm, NaN bpm, negative frames, null guide with positive guideFrames)
        bed = np.full(48000 * 2, 1000, dtype=np.int16)
        self.assertEqual(a.call("prepare", bed.ctypes.data_as(desk_audio.SP), 48000, None, 100, 0, 48000, 1, 0.0, 0, 48000), 0)
        self.assertEqual(a.call("prepare", bed.ctypes.data_as(desk_audio.SP), 48000, None, 100, 0, 48000, 1, float("nan"), 0, 48000), 0)
        self.assertEqual(a.call("prepare", bed.ctypes.data_as(desk_audio.SP), -10, None, -5, 0, 48000, 1, 120.0, 0, 48000), 0)

    def test_degenerate_grid_and_null_next_pane_do_not_hang_render(self):
        a = self.audio
        bed = np.full(48000 * 2, 500, dtype=np.int16)
        self.assertGreater(a.call("prepare", bed.ctypes.data_as(desk_audio.SP), 48000, None, 0, 0, 48000, 1, 120.0, 0, 48000), 0)
        spec = (desk_audio.D * 11)(0.0, 1.0, 120.0, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0)
        bad_grid = (desk_audio.D * 4)(0.0, 0.0, 0.5, 0.5)
        a.call("stage_clock", spec, bad_grid, 4, b"", None, 0, None, 0, None, 0)
        # Finite boundary with q=None previously caused an RT infinite loop.
        a.call("pane_clock", 0, 0.01, spec, bad_grid, 4, b"", None, 0, None, 0, None, 0,
               None, None, 0, None, None, 0, None, 0, None, 0)
        a.call("launch_at", -1, 0)
        a.call("transport", 0, 1)
        for _ in range(25):
            left, right = self._render(256)
            self.assertTrue(np.all(np.isfinite(left)))
            self.assertTrue(np.all(np.isfinite(right)))

    def test_nan_controls_and_inputs_stay_finite_and_master_limiter_holds(self):
        a = self.audio
        a.call("note", b"s1", 0.0, 2.0, 60)
        a.call("note", b"s1", 0.0, 2.0, 64)
        a.call("score", b"s1", 2.0, None, 0)
        bed = np.full(48000 * 2, 12000, dtype=np.int16)
        a.call("prepare", bed.ctypes.data_as(desk_audio.SP), 48000, None, 0, 0, 48000, 1, 120.0, 0, 48000)
        a.call("launch_at", -1, 0)
        a.call("transport", 0, 1)
        bad_knobs = (desk_audio.F * 14)(
            float("nan"), -500.0, float("inf"), -1000.0, -5.0, 500.0, 500.0, 500.0,
            float("nan"), 0.0, 0.0, 0.0, float("inf"), float("nan"),
        )
        a.call("live", 0, 1)
        a.call("live", 1, 1)
        a.call("config", 0, -2, b"s1", 0xFFF, 1 | 2 | 4 | 8, bad_knobs)
        a.call("config", 1, 0, b"s1", 0xFFF, 1 | 2 | 4 | 8, bad_knobs)
        a.call("glide", 0, float("nan"))
        a.call("live_vocals", 1, float("nan"), 1, 0xFFF)
        a.call("reverb", 0, float("nan"))
        a.call("master", -6.0, 0)
        # NaN ceiling must be ignored instead of bypassing the master limiter.
        a.call("master", float("nan"), 0)
        a.call("tempo", float("nan"))
        a.call("tempo", 0.0)
        for c in range(4):
            a.call("dj", c, float("nan"))
        left, right = self._render(256, mic_value=float("nan"))
        self.assertTrue(np.all(np.isfinite(left)))
        self.assertTrue(np.all(np.isfinite(right)))
        # Subsequent clean block must not be poisoned and must obey the -6 dBFS ceiling (~0.501).
        left, right = self._render(256, mic_value=0.9)
        self.assertTrue(np.all(np.isfinite(left)))
        self.assertTrue(np.all(np.isfinite(right)))
        self.assertLessEqual(float(np.max(np.abs(left))), 0.55)
        self.assertLessEqual(float(np.max(np.abs(right))), 0.55)

    def test_concurrent_sample_config_and_pane_swaps_while_rendering(self):
        a = self.audio
        a.call("note", b"s1", 0.0, 2.0, 60)
        a.call("score", b"s1", 2.0, None, 0)
        bed = np.full(48000 * 4, 800, dtype=np.int16)
        a.call("prepare", bed.ctypes.data_as(desk_audio.SP), 48000 * 2, None, 0, 0, 48000 * 2, 1, 120.0, 0, 48000 * 2)
        a.call("launch_at", -1, 0)
        a.call("transport", 0, 1)
        stop = threading.Event()
        errors = []

        def render_loop():
            try:
                while not stop.is_set():
                    left, right = self._render(256, mic_value=0.15)
                    if not (np.all(np.isfinite(left)) and np.all(np.isfinite(right))):
                        errors.append("non-finite output")
                        return
            except Exception as exc:
                errors.append(str(exc))

        t = threading.Thread(target=render_loop)
        t.start()
        try:
            knobs = (desk_audio.F * 14)(50, 50, 50, 50, 2, 40, 30, 20, -20, 4, 10, 100, 12, -48)
            spec = (desk_audio.D * 11)(0.0, 2.0, 120.0, 0.0, 0.0, 0.0, 2.0, 1.0, 0.0, 0.0)
            sample = np.full(2048, 0.1, dtype=np.float32)
            for i in range(150):
                a.call("sample", 0, sample.ctypes.data_as(desk_audio.FP), 2048 - (i % 64))
                a.call("hear", i % 4, 0)
                a.call("config", i % 4, (i % 3) - 1, b"s1", 0xFFF, 1 | 2 | 4, knobs)
                a.call("pane_clock", i % 4, float("inf"), spec, None, 0, b"s1", None, 0, None, 0, None, 0,
                       None, None, 0, None, None, 0, None, 0, None, 0)
                if i % 10 == 0:
                    a.call("collect")
        finally:
            stop.set()
            t.join(timeout=5.0)
        a.call("collect")
        self.assertEqual(errors, [])

    def test_python_audio_bridge_guards(self):
        a = self.audio
        # Non-contiguous slice and wrong dtype should be coerced safely in prepare_track & test_source.
        stereo = np.zeros((4800, 2), dtype=np.int32)[::2].ravel()
        region = dict(start=0.0, end=0.04, bpm=120.0, loop=True, track="t1")
        self.assertGreater(a.prepare_track(stereo, None, region), 0)
        a.test_source(0, np.zeros(100, dtype=np.float32)[::2], region, region)
        # Out-of-range pan keys must not raise IndexError.
        song = dict(id="s", bpm=120.0, start=0.0, end=2.0)
        part = dict(source="test", duration=2.0, notes=[[0, 500, 60]], pan={"-5": -1.0, "200": 1.0, "60": 0.5})
        a.load_backing_score("s", song, "", part, False, "")
        # Empty versions in model_score raises ValueError (not UnboundLocalError).
        with self.assertRaises(ValueError):
            a.model_score(song, ("s", 0, 2.0, []))
        # Native MIDI C guards: null handle, negative index, negative capacity.
        lib = a.lib
        lib.desk_midi_source.argtypes, lib.desk_midi_source.restype = [C.c_void_p, C.c_int], C.c_char_p
        lib.desk_midi_read.argtypes, lib.desk_midi_read.restype = [C.c_void_p, C.c_char_p, C.c_void_p, C.c_int], C.c_int
        self.assertIsNone(lib.desk_midi_source(None, -1))
        self.assertEqual(lib.desk_midi_read(None, b"p", None, -10), -1)


class ComposeAndOkeStability(unittest.TestCase):
    """Verify .oke parsing, merging, fitting, cues, and censoring handle edge cases cleanly."""

    def test_merge_handles_no_blank_lines_hyphenated_sounds_and_chant_choices(self):
        a = (
            'sound my-fx\n'
            '  reverb = 20%\n'
            'A leads SongOne.full\n'
            'B loops "hello" in SongTwo every 4 bars\n'
            '  carrier = vocals\n'
            'C loops "world" in SongThree every 4 bars\n'
            '  carrier = synth\n'
        )
        b = (
            'sound my-fx\n'
            '  reverb = 20%\n'
            'import shared-pad from "pad.sound"\n'
            'A leads SongFour.full\n'
            'C loops "other" in SongFive every 4 bars\n'
            '  carrier = piano\n'
            'D loops "bass" in SongSix every 4 bars\n'
            '  carrier = bass\n'
        )
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "pad.sound").write_text("sound shared-pad\n  reverb = 15%\n", encoding="utf-8")
            (d / "shared.sound").write_text("sound shared\n  reverb = 15%\n", encoding="utf-8")
            merged = oke_merge.merge_oke_texts([("First", a), ("Second", b)])
            # Must parse with zero errors, keep only one A leads, keep first C, adopt D, deduplicate my-fx.
            lead, _charts, loops, _levels = oke.parse(merged, directory=d)
            self.assertEqual(lead, "SongOne")
            mics = {loop.mic for loop in loops}
            self.assertEqual(mics, {1, 2, 3})
            self.assertEqual(merged.count("sound my-fx"), 1)

            # Colliding sound block vs .sound import must not emit duplicate active sound names.
            c1 = 'sound shared\n  reverb = 10%\nA leads SongOne.full\n'
            c2 = 'import shared from "shared.sound"\nA leads SongOne.full\n'
            merged2 = oke_merge.merge_oke_texts([("One", c1), ("Two", c2)])
            self.assertIn("// From Two (alternate import shared):", merged2)
            oke.parse(merged2, directory=d)

        # Orphaned chant choice whose mic collided must be commented out so oke.parse() succeeds.
        ch1 = (
            'list ChantsA\n'
            '  "one" in SongTwo every 4 bars\n'
            '  "two" in SongFour every 4 bars\n'
            '? PickA = ChantsA\n'
            'B loops $PickA\n'
            '  carrier = vocals\n'
            'A leads SongOne.full\n'
        )
        ch2 = (
            'list ChantsB\n'
            '  "three" in SongThree every 4 bars\n'
            '  "four" in SongFive every 4 bars\n'
            '? PickB = ChantsB\n'
            'B loops $PickB\n'
            '  carrier = piano\n'
            'A leads SongOne.full\n'
        )
        merged3 = oke_merge.merge_oke_texts([("Chant1", ch1), ("Chant2", ch2)])
        oke.parse(merged3)

    def test_oke_parser_and_math_reject_malformed_and_zero_duration_inputs(self):
        # Malformed numeric literal in continuous guide reports a clean Line N ValueError.
        with self.assertRaisesRegex(ValueError, r"^Line 2:"):
            oke.parse("A leads Song1.full\n  continuous guide ..s at bar 1 to 2s at bar 2\n")

        # Adversarial fuzzing of oke.parse must only raise ValueError (never IndexError/KeyError/etc.).
        for bad in (
            "",
            "\x00\x01",
            "B loops \"\" in S every 0 bars\nA leads X.full\n",
            "A leads X.full\n  drums = NaN dB\n",
            "A leads X.full\n  backing bars 5..2\n",
            "C + D sing \"a\" ... \"b\" ... \"c\" in S\nA leads X.full\n",
            "sound x\n  at bar 0\n    reverb = 9999%\nA leads X.full\n",
        ):
            try:
                oke.parse(bad)
            except ValueError:
                pass

        # Duplicate loops on the same mic reusing the same phrase get distinct section IDs.
        source = {
            "title": "Src",
            "bars": [0.0, 2.0, 4.0, 6.0],
            "leadWords": [{"text": "hello", "start": 0.0, "end": 0.5}],
        }
        loop = oke.Loop(1, "hello", "Src", 4)
        s0 = oke.phrase(source, loop, slot=0)
        s1 = oke.phrase(source, loop, slot=1)
        self.assertNotEqual(s0["id"], s1["id"])

        # Zero-duration bar spans raise ValueError instead of ZeroDivisionError.
        lead = {"bars": [0.0, 0.0, 2.0], "seconds": 2.0}
        with self.assertRaises(ValueError):
            list(oke.continuous_duet(source, s0, oke.Loop(1, "hello", "Src", None, partner=2), lead, 0, 1))
        with self.assertRaises(ValueError):
            oke_fit.fit_duet_warpmap(source, [], 0.0, 0.5, 0.0, 0.0, lead, [], 0, 1, loop)
        # Empty word list in refine_vocal_onsets with a real guide WAV must not raise IndexError.
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "guide.wav"
            _make_wav(wav, frames=4800, rate=48000)
            self.assertEqual(oke_fit.refine_vocal_onsets({"_stems": {"guide": str(wav)}}, [], 0.0, 0.1), (0.0, 0.1, []))

    def test_follow_guide_missing_cue_and_lyric_censor_none(self):
        draft = {"micCues": [{"time": 1.0, "mic": 0, "values": {}, "guideCue": 'at "absent"'}]}
        lead = {"leadWords": [{"text": "hello", "start": 0.0, "end": 0.5}]}
        with self.assertRaisesRegex(ValueError, "No match"):
            oke_sounds.follow_guide(draft, lead)
        self.assertEqual(lyric_censor.match_token(None), "")
        self.assertEqual(lyric_censor.match_token(""), "")

    def test_recalculate_cues_does_not_match_lead_mic_for_single_mic_loop(self):
        # Single-mic loop on B (mic=1, partner=0) must NOT pull in A's (mic=0) parts.
        draft = {
            "song": "lead",
            "okeLevels": {},
            "parts": [{"mic": 0, "startBar": 0, "endBar": 4, "sourceSong": "lead", "section": "s"}],
        }
        parsed = (("Lead", "full"), {}, [oke.Loop(1, "hi", "Src", 4, partner=0)], {})
        fake_store = mock.MagicMock()
        fake_store.read.return_value = draft
        with mock.patch.object(oke_live.builder, "VersionStore", return_value=fake_store):
            self.assertIsNone(oke_live.recalculate_cues(parsed, "v1"))


class TimingPersistenceMidiAndUiStability(unittest.TestCase):
    """Verify corrupt config/persistence recovery, timing edge cases, MIDI mutation safety, and widget guards."""

    def test_corrupt_session_and_mixes_json_fall_back_safely(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = root / "session.json"
            lib = root / "library"
            lib.mkdir()
            (lib / "Mixes.json").write_text("null", encoding="utf-8")
            bad_payloads = [
                "{truncated",
                "[]",
                json.dumps({"strips": [], "routes": "abcdef", "ceiling": None, "bpm": "fast"}),
                json.dumps({
                    "strips": [{
                        "voice": 0, "values": [float("nan")] * 14, "retune_ms": True,
                        "vocoder": [float("nan")] * 8, "tal_params": {"1": float("nan"), "2": True},
                        "volume": float("inf"), "stereo_width": False, "tal_source_level": float("nan"),
                        "lead": float("nan"), "gate_db": True, "limiter_db": float("nan"),
                    } for _ in range(4)],
                    "routes": [""] * 6,
                    "ceiling": None,
                    "bpm": float("nan"),
                    "playlist": [],
                    "chains": 123,
                }),
            ]
            with mock.patch.object(desk, "STATE", state), mock.patch.object(karaoke_files, "root", return_value=lib):
                for payload in bad_payloads:
                    state.write_text(payload, encoding="utf-8")
                    loaded = desk.settings()
                    self.assertEqual(len(loaded["strips"]), 4)
                    self.assertEqual(len(loaded["routes"]), 6)
                    self.assertTrue(math.isfinite(loaded["ceiling"]))
                    if "bpm" in loaded:
                        self.assertTrue(math.isfinite(loaded["bpm"]))
                    for s in loaded["strips"]:
                        self.assertTrue(all(math.isfinite(v) for v in s["values"]))
                        self.assertTrue(math.isfinite(s["retune_ms"]))
                        self.assertTrue(math.isfinite(s["volume"]))

    def test_wave_duration_rejects_zero_framerate(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad_wav = Path(tmp) / "zero.wav"
            _make_wav(bad_wav, frames=10, rate=48000)
            data = bytearray(bad_wav.read_bytes())
            # Overwrite sample rate (offset 24, 4-byte LE uint32) with 0.
            data[24:28] = struct.pack("<I", 0)
            bad_wav.write_bytes(data)
            with self.assertRaises(wave.Error):
                desk.Desk.wave_duration(bad_wav)
            with self.assertRaises(wave.Error):
                desk_catalog.duration(bad_wav)

    def test_timing_and_clip_clock_edge_cases_never_hang_or_zero_divide(self):
        # Infinite / negative sourceBpm must not infinite-loop in clock_bpm.
        base = {"bars": [0.0, 2.0, 4.0], "meter": ["4/4", "4/4"], "status": ["drift", "ok"]}
        self.assertAlmostEqual(recording_timing.clock_bpm({**base, "sourceBpm": float("inf")}), 120.0)
        self.assertAlmostEqual(recording_timing.clock_bpm({**base, "sourceBpm": -60.0}), 120.0)
        self.assertAlmostEqual(recording_timing.clock_bpm({**base, "sourceBpm": float("nan")}), 120.0)
        # Degenerate starts / duplicate pulses / NaN
        with self.assertRaises(ValueError):
            recording_timing.at_phase({"starts": [0], "pulses": [0.0], "bars": [0.0]}, 0.5)
        with self.assertRaises(ValueError):
            recording_timing.phase_at({"starts": [0], "pulses": [0.0], "bars": [0.0]}, 0.5)
        dup_pulse = {"starts": [0, 2], "pulses": [0.0, 0.0, 1.0], "bars": [0.0, 1.0]}
        self.assertTrue(math.isfinite(recording_timing.phase_at(dup_pulse, 0.0)))
        # Corrupt timing.json returns None cleanly.
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "timing.json"
            p.write_text("{broken", encoding="utf-8")
            self.assertIsNone(recording_timing.read_timing(p, 10.0, [0.0, 2.0], "id"))
        # ClipClock & grid_position with flat downbeats / 0 bpm / 0 duration / NaN
        flat = {"start": 0.0, "end": 0.0, "bpm": 0, "downbeats": [1.0, 1.0, 2.0]}
        self.assertEqual(clip_clock.grid_position(flat, 0.5), 0.25)
        self.assertEqual(clip_clock.grid_position(flat, 1.0), 1.0)
        self.assertEqual(clip_clock.grid_position(flat, float("nan")), 0.0)
        cc = clip_clock.ClipClock(flat)
        self.assertEqual(cc.bar(0.5), 0.0)
        self.assertEqual(cc.seconds(0.5), 0.0)
        self.assertEqual(cc.next_edge(1.0, "cycle"), 1.0)
        self.assertEqual(cc.next_edge(1.0, 0.0), 1.0)

    def test_midi_dispatch_handles_dict_mutation_and_stale_held_keys(self):
        session = {
            "midi_mappings": {
                "btn.switch": {"source": ["dev", 1, "note", 60], "mode": "momentary", "min": 0.0, "max": 1.0},
                "btn.other": {"source": ["dev", 1, "note", 60], "mode": "momentary", "min": 0.0, "max": 1.0},
            }
        }
        maps = desk_midi.Mappings(session, lambda: None)

        class SwitchControl:
            action = True
            smooth = False
            def available(self): return True
            def read(self): return 0.0
            def write(self, v): pass
            def trigger(self):
                # Mutate entries mid-dispatch (simulating version switch / clear)!
                maps.clear("btn.other")
                maps.use_version({}, keys=("btn.switch",))

        maps.controls["btn.switch"] = SwitchControl()
        maps.controls["btn.other"] = SwitchControl()
        ev = desk_midi.Event(("dev", 1, "note", 60), 127)
        maps.event(ev, 1.0)  # Must not raise RuntimeError: dictionary changed size during iteration.
        # Stale held key not in entries must not raise KeyError on disconnect or CC 123.
        maps.held.add("stale.key")
        maps.disconnect("dev")
        maps.held.add("stale.key")
        maps.event(desk_midi.Event(("dev", 1, "cc", 123), 0), 2.0)
        self.assertNotIn("stale.key", maps.held)

    def test_version_store_rebuild_and_karaoke_files_scan_survive_corrupt_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lib = root / "Karaoke"
            (lib / "History" / "Versions").mkdir(parents=True)
            (lib / "History" / "Scores").mkdir(parents=True)
            (lib / "History" / "Links").mkdir(parents=True)
            (lib / "Arrangements").mkdir(parents=True)
            # One damaged version archive + one valid arrangement + one malicious link entry
            (lib / "History" / "Versions" / "broken.json").write_text("{corrupt", encoding="utf-8")
            (lib / "History" / "Links" / "bad.json").write_text(
                json.dumps({"file": "../../etc/passwd", "version": "v1", "signature": "abc"}), encoding="utf-8"
            )
            (lib / "Arrangements" / "Good.oke").write_text("A leads SongOne.full\n", encoding="utf-8")

            db_path = root / "versions.sqlite3"
            with mock.patch.object(karaoke_files, "root", return_value=lib), \
                 mock.patch.object(song_builder_store, "database_path", return_value=db_path):
                store = song_builder_store.VersionStore(db_path, read_only=True)
                self.assertEqual(store.list_versions(), [])
            # Malicious link entry must not poison valid .oke scan.
            rows = karaoke_files.scan(lib, {"v1": {"lead": "s1", "sources": ["s1"], "text": None}})
            self.assertIn("oke:Good.oke", rows)
            self.assertNotIn("error", rows["oke:Good.oke"])
            # link_media when dest already exists succeeds cleanly.
            src = root / "src.bin"
            dst = root / "dst.bin"
            src.write_bytes(b"abc")
            dst.write_bytes(b"abc")
            karaoke_files.link_media(src, dst)

    def test_desk_catalog_and_import_queue_survive_corrupt_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            site = root / "midi-zone"
            site.mkdir()
            (site / "desk-library.json").write_text("{corrupt", encoding="utf-8")
            cat = desk_catalog.DeskCatalog(site)
            self.assertEqual(cat.entries, {})
            # Import queue with corrupt status.json & missing-file delete race
            imports = root / "imports"
            job = imports / ".requests" / "job1"
            job.mkdir(parents=True)
            (job / "request.json").write_text(json.dumps({
                "source": "Song", "notes": "", "model": "m", "created": 1.0, "bars": 8, "sections": False
            }), encoding="utf-8")
            (job / "status.json").write_text("{broken", encoding="utf-8")
            recs = import_queue.requests(imports)
            self.assertEqual(recs[job]["state"], "failed")
            # job_progress on corrupt status.json returns fallback without crashing.
            frac, stage = import_queue.job_progress(job, "running")
            self.assertIsNotNone(frac)
            self.assertIsInstance(stage, str)

    def test_audience_and_widgets_edge_cases(self):
        from gi.repository import Gtk
        import audience
        import dial
        import number_field
        import tal_pad

        # audience.bar_at / loop_position / lyric_transport on zero-bpm and flat grids
        bad_song = {"bpm": 0, "downbeats": [1.0, 1.0], "start": 0.0, "end": 0.0, "loop": True}
        self.assertEqual(audience.bar_at(bad_song, 1.5), 0)
        self.assertEqual(audience.bar_at(bad_song, float("nan")), 0)
        self.assertEqual(audience.loop_position(bad_song, float("nan")), (0, 0.0))
        b, e, p = audience.lyric_transport(bad_song, float("nan"), None, 120)
        self.assertEqual(e, 0.0)
        # Dial with non-positive step & TalPad.move() before begin() & update_label(None)
        d = dial.Dial("Test", 0, 1, 0.5, 0.5, "", step=0)
        self.assertGreater(d.get_adjustment().get_step_increment(), 0)
        pad = tal_pad.TalPad("Red")
        pad.move(None, 5, 5)
        lbl = Gtk.Label()
        desk.update_label(lbl, None)
        self.assertEqual(lbl.get_label(), "")
        # number_field.repeat must not leak a timer when action() calls unmap/destroy.
        btn = Gtk.Button()
        called = []
        def action(_fine):
            called.append(1)
            btn.emit("unmap")
        number_field.repeat(btn, action)
        # session_log.busiest / memory_work tolerate zero elapsed & missing files
        self.assertIsInstance(session_log.memory_work(), dict)

    def test_compose_open_entry_save_and_desk_close_error_resilience(self):
        from types import SimpleNamespace
        from gi.repository import Gtk
        import oke_compose

        # Verify _save_piece clears stale version when audio text changes and open_entry doesn't corrupt playlist.current.
        cur = {"id": "p1", "song": "s1", "piece": "oke:one", "pieceTitle": "One", "pieceText": "A leads S1.full\n", "version": "v1"}
        fake_desk = SimpleNamespace(
            closed=False,
            info="",
            broken_songs={},
            songs={"s1": {"title": "S1"}},
            session={},
            audio=SimpleNamespace(call=lambda *a: 0),
            versions=SimpleNamespace(library=None, details={}, extra={}),
            playlist=SimpleNamespace(
                current=cur,
                item_by_id=lambda i: cur if i == "p1" else None,
                perform=lambda *a, **kw: True,
            ),
            save=lambda: None,
            refresh_song_browser=lambda: None,
        )
        view = oke_compose.OkeComposeView.__new__(oke_compose.OkeComposeView)
        Gtk.Box.__init__(view)
        view.desk = fake_desk
        view.live = SimpleNamespace(stop=lambda: None)
        view.catalog = SimpleNamespace(
            works={
                "oke:one": {"title": "One", "text": "A leads S1.full\n", "version": "v1", "song": "s1"},
                "oke:broken": {"title": "Broken", "text": "bad\n", "error": "Line 1: Bad syntax", "version": None, "song": None},
            },
            by_id={},
            directory=lambda _p: None,
            resolve=lambda _l: "s1",
            write=lambda key, title, text, version, prev: "oke:one",
        )
        view._piece = "oke:one"
        view._version = "v1"
        view._file_text = "A leads S1.full\n"
        view._loaded_text = "A leads S1.full\n"
        view._focused_id = "p1"
        view._expanded_id = "p1"
        view._playing_item = "p1"
        view._pending = None
        view._scratch = False
        view._next_offset = 0
        view._syncing_editor = False
        view._active_line = None
        view._active_span = None
        view.piece_name = Gtk.Entry(text="One")
        view.editor = Gtk.TextView()
        view.editor.get_buffer().set_text("A leads S1.full\n  drums = -6 dB\n")
        view.editor_scroll = Gtk.ScrolledWindow()
        view.save_btn = Gtk.Button()
        view.render_playlist = lambda: None
        view.sync_playhead = lambda: None
        view.switch = lambda *a, **kw: None

        # Saving audio-changing edits must clear stale version IDs.
        view._save_piece()
        self.assertIsNone(view._version)
        self.assertEqual(cur["version"], "")

        # Opening a broken arrangement must NOT mutate playlist.current in place.
        before = dict(cur)
        self.assertFalse(view.open_entry("oke:broken"))
        self.assertEqual(cur, before)
        self.assertEqual(view._piece, "oke:broken")
        self.assertEqual(view.editor_text(), "bad\n")

    def test_live_desk_chains_stage_compose_and_disk_full_shutdown(self):
        from gi.repository import Gtk
        import device_chain

        def pump(limit=25):
            for _ in range(limit):
                if not Gtk.events_pending():
                    break
                Gtk.main_iteration_do(False)

        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "session.json"
            with mock.patch.object(desk, "STATE", state):
                app = desk.Desk()
                try:
                    pump(30)
                    for step in range(4):
                        app.set_screen("compose" if step % 2 else "audio")
                        app.play_pause()
                        app.tick()
                        pump(3)
                    # Voice plugin switches + out-of-bounds chain edits
                    chain = app.chains_view.mic_chains[0]
                    for choice in ("autoharmony", "autotune", "clear", "tal", "chord", "pitch", "dry"):
                        device_chain._select_voice_plugin(app, 0, choice)
                    chain._add_device("reverb")
                    chain._toggle_fold(999)
                    chain._remove_device(999)
                    chain._reorder(0, 1, after=True)
                    # Stage resize to tiny 1x1 + corrupt selected_mix resilience in tick()
                    app.show_stage()
                    app.stage.resize(1, 1)
                    app.selected_mix = ("missing-family", "missing-choice", "full")
                    app.backing_slot = 1
                    app.tick()
                    pump(5)
                    # Disk-full error during flush() must still release audio engine & close cleanly.
                    def fail_flush():
                        raise OSError("No space left on device")
                    app.flush = fail_flush
                    app.close()
                    self.assertTrue(app.closed)
                    self.assertIsNone(app.audio.ptr)
                    # Post-close idempotency & timer guards
                    app.close()
                    self.assertFalse(app.tick())
                    self.assertFalse(app.midi_map.poll())
                    app.midi_map.start()
                    self.assertIsNone(app.midi_map.timer)
                finally:
                    if not app.closed:
                        app.close()


if __name__ == "__main__":
    unittest.main()
