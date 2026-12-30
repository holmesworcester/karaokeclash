"""End-to-end native DSP, GTK Backing-row UI, and .oke tests for per-instrument backing muting."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from backing_instruments import BackingInstruments, discover_folder_stems
from desk_audio import DeskAudio, FP
import oke_sounds


SR = 48000


def _render_backing(audio: DeskAudio, frames: int) -> tuple[np.ndarray, np.ndarray]:
    left = np.zeros(frames, dtype=np.float32)
    right = np.zeros(frames, dtype=np.float32)
    zeros = [np.zeros(frames, dtype=np.float32) for _ in range(4)]
    ptrs = (FP * 4)(*(z.ctypes.data_as(FP) for z in zeros))
    block = 240
    for at in range(0, frames, block):
        n = min(block, frames - at)
        audio.call("render", ptrs, left[at:].ctypes.data_as(FP), right[at:].ctypes.data_as(FP), n)
    return left, right


def _band_rms(sig: np.ndarray, lo_hz: float, hi_hz: float, sr: int = SR) -> float:
    win = np.hanning(len(sig))
    spec = np.fft.rfft(sig * win)
    freqs = np.fft.rfftfreq(len(sig), 1.0 / sr)
    mask = (freqs >= lo_hz) & (freqs <= hi_hz)
    if not mask.any():
        return 0.0
    # Window-compensated Parseval RMS for the selected frequency band
    norm = float(np.sum(win ** 2)) * len(sig)
    power = 2.0 * float(np.sum(np.abs(spec[mask]) ** 2)) / max(norm, 1e-12)
    return float(np.sqrt(max(0.0, power)))


def _to_i16_stereo(mono: np.ndarray) -> np.ndarray:
    st = np.column_stack((mono, mono))
    return np.ascontiguousarray(np.clip(st, -1.0, 1.0) * 32767.0, dtype=np.int16).reshape(-1)


class BackingInstrumentsNativeTests(unittest.TestCase):
    """Verify real C++ multi-stem mixing, clickless live muting, and bass-safe StudioDrums."""

    def setUp(self):
        self.audio = DeskAudio()
        self.audio.call("master", -1.0, 0)
        self.audio.call("backing_volume", 1.0)
        self.audio.call("backing_enabled", 1)

    def tearDown(self):
        self.audio.close()

    def _stage_four_stems(self, dur: float = 1.2):
        n = int(dur * SR)
        t = np.arange(n, dtype=np.float64) / SR
        drums = (0.12 * np.sin(2.0 * np.pi * 3000.0 * t)).astype(np.float32)
        bass = (0.14 * np.sin(2.0 * np.pi * 90.0 * t)).astype(np.float32)
        fast_synth = (0.16 * np.sin(2.0 * np.pi * 1200.0 * t)).astype(np.float32)
        piano = (0.14 * np.sin(2.0 * np.pi * 440.0 * t)).astype(np.float32)
        bed = drums + bass + fast_synth + piano

        region = dict(start=0.0, end=dur, bpm=120.0, loop=False, track="test", beat_zero=0.0, downbeats=())
        self.assertTrue(self.audio.prepare_track(_to_i16_stereo(bed), None, region))
        count = self.audio.stage_backing_stems([
            (_to_i16_stereo(drums), True),
            (_to_i16_stereo(bass), False),
            (_to_i16_stereo(fast_synth), False),
            (_to_i16_stereo(piano), False),
        ])
        self.assertEqual(count, 4)
        self.audio.call("stage_lane", -1)
        self.audio.call("stage_backing_enabled", 1)
        self.audio.call("stage_backing_mix", 1, 0)
        self.audio.call("launch_at", -1, 0)
        self.audio.call("transport", 0, 1)
        return n

    def test_per_stem_muting_removes_only_muted_instrument_and_ramps_clicklessly(self):
        self.audio.set_backing_stem_mutes(0)
        self._stage_four_stems(dur=1.2)
        # Render 0.35s unmuted -> mute fast_synth (bit 2) -> render 0.35s -> unmute -> render 0.35s
        n_seg = int(0.35 * SR)
        l_all, _ = _render_backing(self.audio, n_seg)
        self.audio.set_backing_stem_mutes(1 << 2)
        l_muted, _ = _render_backing(self.audio, n_seg)
        self.audio.set_backing_stem_mutes(0)
        l_back, _ = _render_backing(self.audio, n_seg)

        # Steady-state slices (skip first 25ms ramp)
        s0 = slice(int(0.04 * SR), n_seg - int(0.02 * SR))
        self.assertGreater(_band_rms(l_all[s0], 1150, 1250), 0.08)
        self.assertLess(_band_rms(l_muted[s0], 1150, 1250), 0.0005)
        # Bass (90 Hz), Piano (440 Hz), and Drums (3000 Hz) stay completely intact!
        self.assertAlmostEqual(_band_rms(l_muted[s0], 70, 110), _band_rms(l_all[s0], 70, 110), delta=0.01)
        self.assertAlmostEqual(_band_rms(l_muted[s0], 410, 470), _band_rms(l_all[s0], 410, 470), delta=0.01)
        self.assertAlmostEqual(_band_rms(l_muted[s0], 2900, 3100), _band_rms(l_all[s0], 2900, 3100), delta=0.01)
        # Unmuting restores the 1200 Hz fast synth cleanly
        self.assertAlmostEqual(_band_rms(l_back[s0], 1150, 1250), _band_rms(l_all[s0], 1150, 1250), delta=0.01)

        # Clickless boundary check across mute/unmute transitions
        joined = np.concatenate([l_all, l_muted, l_back])
        self.assertTrue(np.all(np.isfinite(joined)))
        # Max single-sample step around the mute boundary stays smooth (no hard step discontinuity)
        boundary = joined[n_seg - 64 : n_seg + 64]
        self.assertLess(float(np.max(np.abs(np.diff(boundary)))), 0.14)

    def test_studio_drums_enhances_drums_without_highpassing_bass_and_respects_drum_mute(self):
        self.audio.set_backing_stem_mutes(0)
        n = self._stage_four_stems(dur=1.2)
        self.audio.set_drum_hits([(int(0.40 * SR), 0, 1.0), (int(0.80 * SR), 1, 1.0)])
        self.audio.call("drum_param", 0, 1.0)   # Studio Drums ON
        self.audio.call("drum_param", 1, 1.0)   # 909 kit
        self.audio.call("drum_param", 2, 1.0)   # kick = 100%
        self.audio.call("drum_param", 3, 0.9)   # snare = 90%
        self.audio.call("drum_param", 4, 0.9)   # orig >150 = 90%

        l_on, _ = _render_backing(self.audio, n)
        # 90 Hz bass stem MUST remain completely intact (NOT killed by StudioDrums's 150 Hz HPF!)
        pre = l_on[int(0.10 * SR) : int(0.32 * SR)]
        self.assertGreater(_band_rms(pre, 75, 105), 0.08)
        # Kick punch @ 0.40s must still fire loudly on top!
        kick_win = l_on[int(0.40 * SR) : int(0.48 * SR)]
        self.assertGreater(float(np.sqrt(np.mean(kick_win ** 2))), float(np.sqrt(np.mean(pre ** 2))) * 1.25)

        # Muting the Drums stem (bit 0) MUST mute both drums stem AND StudioDrums triggers!
        self.audio.set_backing_stem_mutes(1 << 0)
        self._stage_four_stems(dur=1.2)
        l_nodrums, _ = _render_backing(self.audio, n)
        kick_muted = l_nodrums[int(0.40 * SR) : int(0.48 * SR)]
        self.assertLess(_band_rms(kick_muted, 2900, 3100), 0.001)
        # Bass and piano still play cleanly while drums are muted
        self.assertGreater(_band_rms(kick_muted, 75, 105), 0.08)
        self.assertGreater(_band_rms(kick_muted, 410, 470), 0.08)


class BackingInstrumentsControlsAndUITests(unittest.TestCase):
    """Verify folder stem discovery, custom labels, mute state, and GTK Backing chain controls."""

    def test_discover_folder_stems_respects_custom_labels_and_requires_multiple_stems(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            (folder / "drums.wv").write_bytes(b"x" * 16)
            # Only 1 stem -> empty (no fake multi-instrument buttons)
            self.assertEqual(discover_folder_stems(folder), [])
            for name in ("bass.wv", "guitar.wv", "piano.wv", "other.wv"):
                (folder / name).write_bytes(b"x" * 16)
            (folder / "song.json").write_text(json.dumps({
                "stemLabels": {"guitar": "Fast synth", "other": "Held synths"}
            }), encoding="utf-8")
            stems = discover_folder_stems(folder)
            self.assertEqual(
                [(s["id"], s["label"], s["isDrums"]) for s in stems],
                [
                    ("drums", "Drums", True),
                    ("bass", "Bass", False),
                    ("guitar", "Fast synth", False),
                    ("piano", "Piano", False),
                    ("other", "Held synths", False),
                ],
            )

    def test_controller_matches_id_or_label_and_persists_session(self):
        masks = []

        class FakeAudio:
            def set_backing_stem_mutes(self, mask):
                masks.append(mask)

        session = {}
        saved = [0]
        ctrl = BackingInstruments(FakeAudio(), session, lambda: saved.__setitem__(0, saved[0] + 1))
        stems = [
            dict(id="drums", label="Drums", isDrums=True),
            dict(id="bass", label="Bass", isDrums=False),
            dict(id="guitar", label="Fast synth", isDrums=False),
            dict(id="piano", label="Piano", isDrums=False),
            dict(id="other", label="Held synths", isDrums=False),
        ]
        # Set mute BEFORE stems arrive (simulating .oke cue arriving before async decode finishes)
        ctrl.set_muted_names(("Fast synth",))
        ctrl.set_stems(stems, song_key="always-forever")
        self.assertEqual(ctrl.mute_mask(), 1 << 2)
        self.assertEqual(masks[-1], 1 << 2)

        # Power-dot bypass temporarily unmutes everything without losing mute memory
        ctrl.set_bypass(True)
        self.assertEqual(ctrl.mute_mask(), 0)
        ctrl.set_bypass(False)
        self.assertEqual(ctrl.mute_mask(), 1 << 2)

        # Reloading from session restores muted set
        ctrl2 = BackingInstruments(FakeAudio(), session, lambda: None)
        ctrl2.set_stems(stems)
        self.assertEqual(ctrl2.mute_mask(), 1 << 2)

        ctrl2.unmute_all()
        self.assertEqual(ctrl2.mute_mask(), 0)

    def test_backing_chain_ui_renders_instrument_buttons_and_toggles_mutes(self):
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
        from device_chain import ChannelChain

        masks = []

        class FakeAudio:
            def set_backing_stem_mutes(self, mask):
                masks.append(mask)

        class DummyDial(Gtk.Box):
            def __init__(self, name):
                super().__init__()
                self.set_name(name)
                self._val = 0.0
                self.lo, self.hi, self.neutral, self.unit, self.step, self.formatter = 0, 100, 0, "", 1, None
                self.title = name

            def get_value(self):
                return self._val

            def set_value(self, v):
                self._val = v

        class FakeDesk:
            closed = False
            session = {"chains": {"backing": [{"kind": "instruments", "folded": False}]}}
            def save(self):
                pass
            def mic_defaults(self):
                return {"ceiling_db": -1.0}

        desk = FakeDesk()
        desk.instruments = BackingInstruments(FakeAudio(), desk.session, desk.save)
        desk.instruments.set_stems([
            dict(id="drums", label="Drums", isDrums=True),
            dict(id="guitar", label="Fast synth", isDrums=False),
            dict(id="piano", label="Piano", isDrums=False),
            dict(id="other", label="Held synths", isDrums=False),
        ])

        chain = ChannelChain(desk, "backing", None)

        def find_widgets(w, out):
            out[w.get_name()] = w
            if isinstance(w, Gtk.Container):
                for c in w.get_children():
                    find_widgets(c, out)

        widgets = {}
        find_widgets(chain, widgets)
        self.assertIn("backing.instrument.drums", widgets)
        self.assertIn("backing.instrument.guitar", widgets)
        self.assertIn("backing.instrument.piano", widgets)
        self.assertIn("backing.instrument.other", widgets)

        # Toggle Fast synth OFF (mute it)
        btn = widgets["backing.instrument.guitar"]
        self.assertTrue(btn.get_active())
        btn.set_active(False)
        self.assertEqual(desk.instruments.mute_mask(), 1 << 1)
        self.assertEqual(masks[-1], 1 << 1)

        # Clicking Reset unmutes all instruments!
        widgets["chain.backing.instruments.reset"].clicked()
        self.assertEqual(desk.instruments.mute_mask(), 0)


class BackingInstrumentsOkeGrammarTests(unittest.TestCase):
    """Verify `.oke` grammar for `backing.mute = ...` and end-to-end bounce-oke stem muting."""

    def test_backing_mute_parsing_and_word_cue_guard(self):
        self.assertEqual(oke_sounds.assignment("backing.mute", '"Fast synth"'), {"backing.muted": ("fast synth",)})
        self.assertEqual(
            oke_sounds.assignment("backing.mute", '"Fast synth", Piano, "Held synths"'),
            {"backing.muted": ("fast synth", "piano", "held synths")},
        )
        self.assertEqual(oke_sounds.assignment("backing.mute", "off"), {"backing.muted": ()})
        with self.assertRaises(ValueError):
            oke_sounds.assignment("backing.mute", "")
        with self.assertRaisesRegex(ValueError, "can't change on one word"):
            oke_sounds.part_settings(
                ['A leads Song.full', '  on "hello"', '    backing.mute = "Fast synth"'],
                1, {}, [0],
            )

    def test_bounce_oke_mutes_requested_instrument_stem_and_keeps_others(self):
        import os
        import subprocess
        from scipy.io import wavfile
        from performance_midi import write_parts
        import oke_bounce

        with tempfile.TemporaryDirectory(prefix="test-backing-inst-") as td:
            root = Path(td)
            lib = root / "Karaoke"
            song_dir = lib / "Songs" / "SynthTest — Stem Song"
            song_dir.mkdir(parents=True)
            (lib / "Arrangements").mkdir(parents=True)
            (lib / "History").mkdir(parents=True)
            (lib / "Scores").mkdir(parents=True)
            (lib / "Scores" / "soundfont.sf2").write_bytes(b"RIFF")

            dur = 8.0  # 4 bars at 120 BPM (2.0 s/bar)
            n = int(dur * SR)
            t = np.arange(n, dtype=np.float64) / SR
            drums = (0.14 * np.sin(2.0 * np.pi * 2400.0 * t)).astype(np.float32)
            bass = (0.14 * np.sin(2.0 * np.pi * 95.0 * t)).astype(np.float32)
            fast_synth = (0.18 * np.sin(2.0 * np.pi * 1250.0 * t)).astype(np.float32)
            piano = (0.14 * np.sin(2.0 * np.pi * 440.0 * t)).astype(np.float32)
            held = (0.14 * np.sin(2.0 * np.pi * 700.0 * t)).astype(np.float32)
            backing = np.clip(drums + bass + fast_synth + piano + held, -0.99, 0.99)
            guide = (0.12 * np.sin(2.0 * np.pi * 330.0 * t)).astype(np.float32)

            def save_wv(mono, path):
                st = np.column_stack((mono, mono))
                pcm = np.rint(np.clip(st, -0.999, 0.999) * 32767.0).astype("<i2").tobytes()
                subprocess.run([
                    "ffmpeg", "-nostdin", "-v", "error", "-y",
                    "-f", "s16le", "-ar", str(SR), "-ac", "2", "-i", "-",
                    "-c:a", "wavpack", str(path),
                ], input=pcm, check=True)

            for name, arr in (
                ("drums.wv", drums), ("bass.wv", bass), ("guitar.wv", fast_synth),
                ("piano.wv", piano), ("other.wv", held), ("backing.wv", backing), ("guide.wv", guide),
            ):
                save_wv(arr, song_dir / name)

            write_parts(song_dir / "all-parts.mid", "Stem Song", [
                ("Lead", 80, 0, [[500, 1500, 60, 100], [2500, 3500, 64, 100]]),
            ], dur, 120.0)
            (song_dir / "analysis.json").write_text(json.dumps({
                "title": "Stem Song",
                "artist": "SynthTest",
                "bpm": 120.0,
                "meter": 4,
                "downbeats": [0.0, 2.0, 4.0, 6.0, 8.0],
                "rows": [[["hello", "world"], [[500, 1200], [2500, 3200]]]],
                "extraction": {"parts": {
                    "percussion": {"label": "Percussion", "role": "percussion", "audio": "drums.wv"},
                    "backing": {"label": "Backing", "role": "accompaniment", "audio": "backing.wv"},
                    "vocals": {"label": "Lead", "role": "mixed-vocals", "audio": "guide.wv"},
                }},
            }), encoding="utf-8")
            (song_dir / "song.json").write_text(json.dumps({
                "id": "playlist-synthtest-stem-song",
                "title": "Stem Song",
                "artist": "SynthTest",
                "chant": False,
                "seconds": dur,
                "analysis": "analysis.json",
                "backing": "backing.wv",
                "drums": "drums.wv",
                "guide": "guide.wv",
                "midi": "all-parts.mid",
                "stemLabels": {"guitar": "Fast synth", "other": "Held synths"},
                "revision": "1",
                "mediaRevision": "1",
            }), encoding="utf-8")

            oke_all = lib / "Arrangements" / "Stem Song — All.oke"
            oke_all.write_text(
                'A leads StemSong.full\n  drums = -3 dB\n  backing = full -3 dB\n',
                encoding="utf-8",
            )
            oke_muted = lib / "Arrangements" / "Stem Song — No Fast Synth.oke"
            oke_muted.write_text(
                'A leads StemSong.full\n  drums = -3 dB\n  backing = full -3 dB\n  backing.mute = "Fast synth"\n',
                encoding="utf-8",
            )

            old_env = {k: os.environ.get(k) for k in ("KARAOKE_LIBRARY", "KARAOKE_BOUNCE_CACHE", "KARAOKE_SONG_BUILDER_DB", "KARAOKE_STATE", "KARAOKE_IMPORTS")}
            try:
                os.environ["KARAOKE_LIBRARY"] = str(lib)
                os.environ["KARAOKE_BOUNCE_CACHE"] = str(root / "cache")
                out_all = root / "out_all"
                out_muted = root / "out_muted"
                # An already imported operator desk has its own mute state and player count.
                from unittest.mock import patch
                room = root / "room.json"
                with patch("desk.STATE", room):
                    oke_bounce.bounce(oke_all, out_all, bars=(2, 3))
                    oke_bounce.bounce(oke_muted, out_muted, bars=(2, 3))
                self.assertFalse(room.exists())
            finally:
                for k, v in old_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v

            sr_a, wav_a = wavfile.read(out_all / "backing.wav")
            sr_m, wav_m = wavfile.read(out_muted / "backing.wav")
            self.assertEqual(sr_a, SR)
            self.assertEqual(sr_m, SR)
            mid_a = wav_a[int(0.2 * SR) : int(1.8 * SR), 0]
            mid_m = wav_m[int(0.2 * SR) : int(1.8 * SR), 0]
            # Fast synth (1250 Hz) present in All (~0.057 RMS), completely removed when muted (< 0.001)!
            self.assertGreater(_band_rms(mid_a, 1200, 1300), 0.04)
            self.assertLess(_band_rms(mid_m, 1200, 1300), 0.001)
            # Drums (2400 Hz), Bass (95 Hz), Piano (440 Hz), Held synths (700 Hz) ALL stay intact!
            for lo, hi in ((75, 115), (410, 470), (670, 730), (2350, 2450)):
                self.assertGreater(_band_rms(mid_m, lo, hi), 0.03)
                self.assertAlmostEqual(_band_rms(mid_m, lo, hi), _band_rms(mid_a, lo, hi), delta=0.01)


if __name__ == "__main__":
    unittest.main()
