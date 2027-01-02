"""End-to-end native DSP, GTK Backing-row UI, and .oke tests for per-instrument backing muting."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import backing_instruments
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


class LibraryFolder(unittest.TestCase):
    def test_instruments_come_from_the_chosen_library(self):
        with tempfile.TemporaryDirectory() as root:
            song = Path(root) / "Songs/Private copy"
            song.mkdir(parents=True)
            (song / "song.json").write_text(json.dumps({"id": "playlist-oasis-wonderwall-causal-808"}))
            with patch.dict(os.environ, KARAOKE_LIBRARY=root), patch.object(backing_instruments, "_SONG_FOLDER_INDEX", None):
                self.assertEqual(backing_instruments._library_song_folder("playlist-oasis-wonderwall-causal-808"), song)


def stem_song(root):
    """A library with one four-bar song. Each of its instruments is a tone of its own, so a filter can tell them apart."""
    import subprocess
    from performance_midi import write_parts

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
    return lib, song_dir


def bounced_backing(lib, root, text, name, bars=(2, 3)):
    """What the desk's own engine plays as the backing of a chart, one level for each instrument."""
    import os
    from unittest.mock import patch
    from scipy.io import wavfile
    import oke_bounce

    chart = lib / "Arrangements" / f"{name}.oke"
    chart.write_text(text, encoding="utf-8")
    out = root / name
    with patch.dict(os.environ, KARAOKE_LIBRARY=str(lib), KARAOKE_BOUNCE_CACHE=str(root / "cache")), \
         patch("desk.STATE", root / "room.json"):
        oke_bounce.bounce(chart, out, bars=bars)
    rate, take = wavfile.read(out / "backing.wav")
    take = take[int(.2 * rate):int(1.8 * rate), 0]
    return {name: _band_rms(take, *band) for name, band in TONES.items()}


# The instruments of `stem_song` and where each one sounds, in Hz.
TONES = {"drums": (2350, 2450), "bass": (75, 115), "guitar": (1200, 1300), "piano": (410, 470), "other": (670, 730)}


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

    def test_robots_replace_only_what_they_sing_in_the_running_order(self):
        """What the robots sing comes out of the record. Its bassline and piano always stay."""
        import oke
        folder = Path(__file__).resolve().parents[1] / "examples" / "continuous-mix"
        robots_have = {
            "01-sweet-dreams-milkshake-warmup.oke": {"start": {"guitar", "other"}, "at bar 122": set(),
                                                     "at bar 130": {"guitar", "other"}},
            "02-blue-monday-technologic.oke": {"start": {"guitar", "other"}},
            "03a-around-the-world-bright.oke": {"start": {"other"}},
            # The record's strings come back for the last bar, which hands over to Wonderwall.
            "08-bitter-sweet-symphony.oke": {"start": {"other"}, "at bar 85": set()},
        }
        for name, expected in robots_have.items():
            with self.subTest(name):
                levels = oke.parse((folder / name).read_text(encoding="utf-8"), directory=folder)[3]
                muted = {cue["cue"]: set(target["backing.muted"]) for cue in levels["micSettings"]
                         for target in cue["targets"].values() if "backing.muted" in target}
                self.assertEqual(muted, expected)
                self.assertFalse(set().union(*muted.values()) & {"bass", "piano"})
                # A mute has nothing to act on unless the record plays in full under it.
                self.assertIn("full", levels)

    def test_a_chart_that_asks_for_drums_gets_only_drums(self):
        with tempfile.TemporaryDirectory(prefix="test-backing-inst-") as td:
            lib, _ = stem_song(Path(td))
            heard = bounced_backing(lib, Path(td), "A leads StemSong.full\n  drums = -3 dB\n", "drums only")
        self.assertGreater(heard.pop("drums"), .03)
        self.assertLess(max(heard.values()), .001, heard)

    def test_a_song_with_only_drums_and_bass_apart_still_plays_the_rest_of_its_band(self):
        with tempfile.TemporaryDirectory(prefix="test-backing-inst-") as td:
            lib, song = stem_song(Path(td))
            for name in ("guitar", "piano", "other"):
                (song / f"{name}.wv").unlink()
            heard = bounced_backing(lib, Path(td), "A leads StemSong.full\n  drums = 0 dB\n  backing = full 0 dB\n", "riff")
        self.assertGreater(min(heard.values()), .03, heard)

    def test_an_older_song_folder_can_mute_one_instrument(self):
        """Sweet Dreams and Bitter Sweet Symphony keep a finished score instead of an analysis to build one from."""
        with tempfile.TemporaryDirectory(prefix="test-backing-inst-") as td:
            lib, song = stem_song(Path(td))
            words = [["hello", .5, 1.2], ["world", 2.5, 3.2]]
            track = dict(channel=0, program=80, bank=0, notes=[[.5, 1.5, 60, 100], [2.5, 3.5, 64, 100]])
            (song / "score.json").write_text(json.dumps(dict(
                id="studio-stem-song", title="Stem Song", artist="SynthTest", bars=[0., 2., 4., 6., 8.], firstBar=0,
                seconds=8., bpm=120., cutStart=0, key="studio-stem-song", asset="stem", patterns=[], percussion=[],
                arrangement="dettato", arrangements=[dict(id="dettato", label="Dettato")],
                parts=[dict(track, id="stem:1", label="Lead")], voices=[dict(track, id="stem:2", label="Voices")],
                sections=[dict(id="all", label="All", startBar=0, endBar=4, start=0., end=8., words=words,
                               text="hello world")],
                words=words, backingHarmonyMs=[],
                stems={name: f"{name}.wv" for name in ("guide", "drums", "backing")})), encoding="utf-8")
            (song / "analysis.json").unlink()
            (song / "song.json").write_text(json.dumps(dict(
                id="studio-stem-song", key="studio-stem-song", title="Stem Song", artist="SynthTest", seconds=8.,
                score="score.json", revision="1", mediaRevision="1",
                editions=[dict(id="studio-stem-song", guide="guide.wv", bed="backing.wv", drums="drums.wv")])),
                encoding="utf-8")
            heard = bounced_backing(lib, Path(td), "A leads StemSong.full\n  drums = 0 dB\n  backing = full 0 dB\n"
                                    "  backing.mute = other\n", "older")
        self.assertLess(heard.pop("other"), .001)
        self.assertGreater(min(heard.values()), .03, heard)

    def test_a_part_that_brings_its_own_backing_is_not_overruled_by_the_separate_instruments(self):
        """Stronger's robot is taken out of its own backing. The separate instruments still hold the record's robot."""
        with tempfile.TemporaryDirectory(prefix="test-backing-inst-") as td:
            lib, song = stem_song(Path(td))
            (song / "parts").mkdir()
            (song / "source.json").write_text(json.dumps(dict(seconds=8., sha256="stem")), encoding="utf-8")
            shutil.copyfile(song / "drums.wv", song / "parts" / "robot-backing.wv")
            shutil.copyfile(song / "guide.wv", song / "parts" / "robot.wv")
            (song / "parts" / "parts.json").write_text(json.dumps(dict(sha256="stem", parts=dict(
                singer=dict(role="lead-vocal", label="Singer", audio="robot.wv",
                            rows=[[["hello"], [[500, 1200]]], [["world"], [[2500, 3200]]]]),
                robot=dict(role="backing-vocal", label="Robot", audio="robot.wv", backing="robot-backing.wv",
                           notesMs=[[500, 1200, 60], [2500, 3200, 64]],
                           rows=[[["hello"], [[500, 1200]]], [["world"], [[2500, 3200]]]])))), encoding="utf-8")
            heard = bounced_backing(lib, Path(td), "A leads StemSong.singer\n  drums = 0 dB\n  backing = full 0 dB\n"
                                    "B sings StemSong.robot\n", "own backing")
        self.assertGreater(heard.pop("drums"), .03)
        self.assertLess(max(heard.values()), .001, heard)

    def test_bounce_oke_mutes_requested_instrument_stem_and_keeps_others(self):
        import os
        from scipy.io import wavfile
        import oke_bounce

        with tempfile.TemporaryDirectory(prefix="test-backing-inst-") as td:
            root = Path(td)
            lib, song_dir = stem_song(root)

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

    def test_load_backing_with_stems_decodes_bed_and_stems_in_parallel(self):
        import threading
        import time
        from unittest.mock import patch
        import wave
        import backing_instruments as bi

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            samples = np.zeros((4800, 2), dtype="<i2")
            paths = {}
            for idx, name in enumerate(("backing", "drums", "bass", "guitar", "piano")):
                p = root / f"{name}.wav"
                arr = samples.copy()
                arr[:] = (idx + 1) * 1000
                with wave.open(str(p), "wb") as wav:
                    wav.setparams((2, 2, SR, 0, "NONE", ""))
                    wav.writeframes(arr.tobytes())
                paths[name] = p

            song = dict(
                id="parallel-test",
                instrumentStems=[
                    dict(id=role, label=role.title(), path=str(paths[role]), isDrums=(role == "drums"), gain=1.0)
                    for role in ("drums", "bass", "guitar", "piano")
                ],
            )
            lock = threading.Lock()
            in_flight = 0
            max_in_flight = 0
            real_decode = bi.decode

            def slow_decode(path, channels, **kwargs):
                nonlocal in_flight, max_in_flight
                with lock:
                    in_flight += 1
                    max_in_flight = max(max_in_flight, in_flight)
                try:
                    time.sleep(0.12)
                    return real_decode(path, channels, **kwargs)
                finally:
                    with lock:
                        in_flight -= 1

            with patch.object(bi, "decode", side_effect=slow_decode):
                t0 = time.monotonic()
                bed, loaded = bi.load_backing_with_stems(song, paths["backing"], stripped=False)
                elapsed = time.monotonic() - t0

            self.assertGreaterEqual(max_in_flight, 3, f"Expected parallel stem decode, peak concurrency={max_in_flight}")
            self.assertLess(elapsed, 0.45, f"Parallel decode took too long: {elapsed:.2f}s")
            self.assertEqual([m["id"] for m, _ in loaded], ["drums", "bass", "guitar", "piano"])
            self.assertEqual(int(bed[0]), 1000)
            self.assertEqual([int(pcm[0]) for _, pcm in loaded], [2000, 3000, 4000, 5000])


if __name__ == "__main__":
    unittest.main()
