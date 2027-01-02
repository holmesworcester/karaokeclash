"""Realistic tests for the Causal 808 Studio popup, loopback server, and shipped Wonderwall arrangement."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "linux-four"))

TMP_BASE = Path("/mnt/storage/holmes-tmp")
if TMP_BASE.is_dir():
    tempfile.tempdir = str(TMP_BASE)

import causal_808_popup  # noqa: E402
import oke  # noqa: E402
import oke_graph  # noqa: E402


class TestCausal808Server(unittest.TestCase):
    def test_serves_static_range_and_save_rebuild_api(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            studio = root / "wonderwall-full-edm"
            studio.mkdir(parents=True)
            (studio / "index.html").write_text("<html><body>Causal 808 Test</body></html>", encoding="utf-8")
            audio_bytes = bytes(range(256)) * 16  # 4096 bytes
            (studio / "stem-tambourine.mp3").write_bytes(audio_bytes)
            sibling = root / "wonderwall-808"
            sibling.mkdir()
            (sibling / "manifest.json").write_text('{"beats": [{"t": 0.0}]}', encoding="utf-8")

            marker = root / "rebuilt.json"
            stub_builder = root / "stub_builder.py"
            stub_builder.write_text(
                "import argparse, json, pathlib\n"
                "ap = argparse.ArgumentParser()\n"
                "ap.add_argument('--arrangement', required=True)\n"
                "ap.add_argument('--update-web', action='store_true')\n"
                "args = ap.parse_args()\n"
                "data = json.loads(pathlib.Path(args.arrangement).read_text())\n"
                f"pathlib.Path({str(marker)!r}).write_text(json.dumps({{'hits': len(data['hits']), 'update_web': args.update_web}}))\n",
                encoding="utf-8",
            )

            shipped_event = threading.Event()
            srv = causal_808_popup.Causal808Server(
                tracks_root=root,
                builder_script=stub_builder,
                on_shipped=shipped_event.set,
            )
            try:
                url = srv.start()
                self.assertIn("127.0.0.1:", url)

                # 1. Serves HTML studio root
                with urlopen(url, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertIn("Causal 808 Test", resp.read().decode("utf-8"))

                # 2. Serves sibling manifest.json
                with urlopen(f"{srv.base_url}/wonderwall-808/manifest.json", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertEqual(json.loads(resp.read().decode("utf-8"))["beats"][0]["t"], 0.0)

                # 3. Supports HTTP Range requests (206 Partial Content) on audio files
                req = Request(
                    f"{srv.base_url}/wonderwall-full-edm/stem-tambourine.mp3",
                    headers={"Range": "bytes=100-355"},
                )
                with urlopen(req, timeout=5) as resp:
                    self.assertEqual(resp.status, 206)
                    self.assertEqual(resp.headers.get("Content-Range"), f"bytes 100-355/{len(audio_bytes)}")
                    body = resp.read()
                    self.assertEqual(body, audio_bytes[100:356])

                # 4. Blocks path traversal outside tracks_root
                with self.assertRaises(HTTPError) as ctx:
                    urlopen(f"{srv.base_url}/../../etc/passwd", timeout=5)
                self.assertEqual(ctx.exception.code, 404)

                # 5. Status endpoint reports builder availability
                with urlopen(f"{srv.base_url}/api/status", timeout=5) as resp:
                    st = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(st["ok"])
                    self.assertTrue(st["has_builder"])

                # 6. Rejects malformed save payload
                bad_req = Request(
                    f"{srv.base_url}/api/save-arrangement",
                    data=b'{"not_lanes": true}',
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(HTTPError) as ctx:
                    urlopen(bad_req, timeout=5)
                self.assertEqual(ctx.exception.code, 400)

                # 7. Saves valid arrangement atomically and triggers rebuild + callback
                payload = {
                    "state": {
                        "v": 3,
                        "knobs": {"kick": 38, "echo": 39, "fmSub": 88, "fmPad": 56},
                        "lanes": [{"id": "feels-the", "t0": 13.7, "dur": 0.8}],
                        "hits": [{"laneId": "feels-the", "step": 21, "vel": 0.96}],
                    },
                    "rebuild": True,
                }
                save_req = Request(
                    f"{srv.base_url}/api/save-arrangement",
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(save_req, timeout=5) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(res["ok"])
                    self.assertEqual(res["hits"], 1)
                    self.assertTrue(res["rebuilding"])

                self.assertTrue(shipped_event.wait(timeout=5.0), "Rebuild callback did not fire")
                rebuilt = json.loads(marker.read_text(encoding="utf-8"))
                self.assertEqual(rebuilt, {"hits": 1, "update_web": True})

                with urlopen(f"{srv.base_url}/api/build-status", timeout=5) as resp:
                    bst = json.loads(resp.read().decode("utf-8"))
                    self.assertFalse(bst["building"])
                    self.assertTrue(bst["last_ok"])
            finally:
                srv.close()

    def test_multi_channel_lyric_detection_and_dynamic_song_manifest(self):
        class _FakeDesk:
            def __init__(self, song_dir: Path, song_id: str):
                self.backing = {"id": song_id}
                self.strips = [
                    {"lyrics": song_id},
                    {"lyrics": ""},
                    {"lyrics": "chan_c"},
                    {"lyrics": ""},
                ]
                self.songs = {
                    song_id: {"id": song_id, "title": "Custom Track", "artist": "Tester", "bpm": 120.0, "key": "C minor", "folder": str(song_dir), "rows": {"lead": [[["hello", "world"], [[2000, 2500], [2500, 3000]]]]}},
                    "chan_c": {"id": "chan_c", "title": "Harmony Chant", "artist": "Choir", "bpm": 120.0, "key": "C minor", "folder": str(song_dir), "rows": {"lead": [[["yeah"], [[4000, 4500]]]]}},
                }

            def pane_transport(self, lane):
                sid = self.strips[lane]["lyrics"]
                return (self.songs.get(sid), 0.0, None)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            song_dir = root / "SongFolder"
            song_dir.mkdir()
            (song_dir / "analysis.json").write_text(json.dumps({
                "title": "Custom Track",
                "artist": "Tester",
                "bpm": 120.0,
                "key": "C minor",
                "downbeats": [0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 12.0, 14.0],
                "rows": [
                    [["hello", "world", "tonight"], [[2000, 2400], [2400, 2900], [2900, 3500]]],
                    [["fire", "burns", "bright"], [[6000, 6500], [6500, 7000], [7000, 7600]]],
                ],
                "lyricRegions": [{"kind": "verse", "startMs": 2000, "endMs": 8000}],
            }), encoding="utf-8")

            desk = _FakeDesk(song_dir, "custom-song-123")
            self.assertTrue(causal_808_popup.channel_has_lyrics(desk, 0))
            self.assertFalse(causal_808_popup.channel_has_lyrics(desk, 1))
            self.assertTrue(causal_808_popup.channel_has_lyrics(desk, 2))
            self.assertFalse(causal_808_popup.channel_has_lyrics(desk, 3))

            srv = causal_808_popup.Causal808Server(desk=desk, tracks_root=root, karaoke_root=root, cache_root=root / "cache")
            try:
                srv.start()
                with urlopen(f"{srv.base_url}/api/channels", timeout=5) as resp:
                    chs = json.loads(resp.read().decode("utf-8"))["channels"]
                    self.assertEqual([c["has_lyrics"] for c in chs], [True, False, True, False])

                with urlopen(f"{srv.base_url}/api/channel/0/manifest", timeout=5) as resp:
                    man = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(man["songId"], "custom-song-123")
                    self.assertEqual(man["key"], "C minor")
                    self.assertFalse(man["isWonderwall"])
                    self.assertGreaterEqual(len(man["lyrics"]), 2)
                    self.assertGreaterEqual(len(man["lanes"]), 2)
                    self.assertGreaterEqual(len(man["loops"]), 1)
            finally:
                srv.close()

    def test_backing_vocal_fx_and_non_dissonant_chord_harmony_dsp(self):
        import importlib.machinery
        import importlib.util
        import numpy as np

        builder_p = ROOT / "scripts" / "build-wonderwall-causal-808"
        loader = importlib.machinery.SourceFileLoader("bwc808_test", str(builder_p))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)

        # Verify non-dissonant chord intervals follow chord quality
        fx_choir = {"harmonyMode": "chord_choir", "harmonyMix": 60, "tuneAmt": 80}
        self.assertEqual([x[0] for x in mod._chord_harmony_spec("F#m7", fx_choir)], [3.0, 7.0, 12.0])
        self.assertEqual([x[0] for x in mod._chord_harmony_spec("A", fx_choir)], [4.0, 7.0, 12.0])
        self.assertEqual([x[0] for x in mod._chord_harmony_spec("Esus4", fx_choir)], [5.0, 7.0, 12.0])
        self.assertEqual([x[0] for x in mod._chord_harmony_spec("B7sus4", {"harmonyMode": "safe_5th_oct", "harmonyMix": 50, "tuneAmt": 60})], [7.0, 12.0])

        # Verify distortion + polish + decaying delay creates audible delayed tail cleanly
        n = mod.SR * 2
        dry = np.zeros((n, 2), dtype=np.float32)
        t = np.arange(int(0.15 * mod.SR), dtype=np.float32) / mod.SR
        burst = np.sin(2 * np.pi * 440.0 * t) * np.hanning(len(t)).astype(np.float32) * 0.4
        dry[: len(burst), 0] = burst
        dry[: len(burst), 1] = burst
        wet = mod.apply_backing_vocal_fx(
            dry,
            {"echoMix": 85, "dist": 50, "distTone": 3500, "polish": 70, "delayDiv": 0.5, "delayDecay": 60, "delayMix": 75},
            bpm=120.0,
        )
        self.assertTrue(np.all(np.isfinite(wet)))
        # At 120 BPM, 1/2 beat = 0.25s -> delayed echo should be audible around 0.25s..0.85s where dry is zero!
        self.assertEqual(float(np.max(np.abs(dry[int(0.22 * mod.SR) :]))), 0.0)
        self.assertGreater(float(np.sqrt(np.mean(wet[int(0.24 * mod.SR) : int(0.85 * mod.SR)] ** 2))), 0.01)

    def test_autocompose_non_dissonance_arc_and_api(self):
        import numpy as np
        import causal_808_autocompose as ac

        # 1. Verify non-dissonance harmonic checks (consonant chord tones vs semitone clash snap)
        root, mode, scale = ac.parse_key("A major")
        self.assertEqual((root, mode), (9, "major"))
        self.assertEqual(ac.harmonic_check(9, 9, scale), ("consonant", 0))   # unison
        self.assertEqual(ac.harmonic_check(4, 9, scale), ("consonant", 0))   # perfect 5th
        self.assertEqual(ac.harmonic_check(10, 9, scale), ("snap", -1))      # minor-2nd clash -> snap -1 st
        self.assertEqual(ac.harmonic_check(8, 9, scale), ("snap", +1))       # maj-7th rub against root -> snap +1 st

        # 2. Verify section-aware arced intensity + strict causality on a synthetic multi-section song
        with tempfile.TemporaryDirectory() as td:
            root_dir = Path(td)
            song_dir = root_dir / "SynthSong"
            song_dir.mkdir()
            # 64 beats at 120 BPM (0.5s per beat = 32s)
            beats = [round(i * 0.5, 4) for i in range(64)]
            downbeats = beats[::4]
            # Simulated leadPitch at 10ms (A4 = 6900 cents, with one Bb4=7000c phrase to trigger pitch snap)
            cents = [6900] * 3500
            for idx in range(1200, 1400):
                cents[idx] = 7000
            rows = [
                [["Today", "is", "gonna", "be", "fire"], [[1000, 1400], [1400, 1700], [1700, 2000], [2000, 2300], [2300, 2900]]],
                [["Every", "shadow", "starts", "to", "glow"], [[5000, 5400], [5400, 5800], [5800, 6100], [6100, 6400], [6400, 7100]]],
                [["Rising", "up", "into", "the", "night"], [[9000, 9500], [9500, 9800], [9800, 10200], [10200, 10500], [10500, 11200]]],
                [["Hold", "me", "closer", "saves", "me"], [[13000, 13400], [13400, 13800], [13800, 14300], [14300, 14800], [14800, 15500]]],
                [["Never", "let", "the", "fire", "die"], [[18000, 18500], [18500, 18900], [18900, 19300], [19300, 19800], [19800, 20500]]],
                [["Hold", "me", "closer", "saves", "me"], [[22000, 22400], [22400, 22800], [22800, 23300], [23300, 23800], [23800, 24500]]],
                [["Fading", "into", "ambient", "light"], [[27000, 27500], [27500, 28000], [28000, 28600], [28600, 29500]]],
            ]
            (song_dir / "analysis.json").write_text(json.dumps({
                "title": "Arc Test",
                "artist": "Synth",
                "bpm": 120.0,
                "key": "A major",
                "downbeats": downbeats,
                "extraction": {"beats": beats, "downbeats": downbeats},
                "rows": rows,
                "leadPitch": {"stepMs": 10, "cents": cents},
                "lyricRegions": [
                    {"kind": "verse", "startMs": 1000, "endMs": 8500},
                    {"kind": "pre-chorus", "startMs": 8500, "endMs": 12500},
                    {"kind": "chorus", "startMs": 12500, "endMs": 17500},
                    {"kind": "verse", "startMs": 17500, "endMs": 21500},
                    {"kind": "chorus", "startMs": 21500, "endMs": 26500},
                    {"kind": "outro", "startMs": 26500, "endMs": 31000},
                ],
            }), encoding="utf-8")

            arr = ac.auto_compose_arrangement(song_dir, measure_bass=False)
            self.assertGreater(len(arr["lanes"]), 4)
            self.assertGreater(len(arr["hits"]), 12)
            self.assertGreater(len(arr["evocativePhrases"]), 3)
            # Autogenerated evocative picks must be crisp single words (no corny multi-word slices)
            for ev in arr["evocativePhrases"]:
                self.assertEqual(len(ev["phrase"].split()), 1, f"Expected single word, got {ev['phrase']!r}")
            # Ingest persistence helper writes evocativePhrases cleanly into analysis.json
            persisted = ac.write_evocative_phrases_to_analysis(song_dir)
            self.assertGreater(len(persisted), 3)
            reloaded_a = json.loads((song_dir / "analysis.json").read_text(encoding="utf-8"))
            self.assertEqual(len(reloaded_a["evocativePhrases"]), len(persisted))
            # Strict causality: EVERY placed hit must be >= its lane's step_unlock!
            lane_map = {l["id"]: l for l in arr["lanes"]}
            for h in arr["hits"]:
                self.assertGreaterEqual(h["step"], lane_map[h["laneId"]]["step_unlock"])
            # Arced intensity: Peak Chorus 2 intensity > Verse 1 intensity > Outro intensity
            by_lbl = {s["label"]: s["intensity"] for s in arr["sectionsSummary"]}
            self.assertGreater(by_lbl["Chorus 2"], by_lbl["Verse 1"])
            self.assertGreater(by_lbl["Chorus 2"], by_lbl["Outro 1"])
            # Simple kick produces clean triggers and finite audio
            kick_buf, triggers = ac.render_simple_kick(ac.SR * 4, beats[:8], 0.0)
            self.assertEqual(len(triggers), 8)
            self.assertTrue(bool(np.all(np.isfinite(kick_buf))))
            self.assertGreater(float(np.max(np.abs(kick_buf))), 0.5)

            # 3. Verify POST /api/channel/0/autocompose endpoint works end-to-end
            class _FakeDesk:
                backing = {"id": "arc-test"}
                strips = [{"lyrics": "arc-test"}, {"lyrics": ""}, {"lyrics": ""}, {"lyrics": ""}]
                songs = {"arc-test": {"id": "arc-test", "title": "Arc Test", "folder": str(song_dir), "rows": {"lead": rows}}}
                def pane_transport(self, lane):
                    return (self.songs.get(self.strips[lane]["lyrics"]), 0.0, None)

            srv = causal_808_popup.Causal808Server(desk=_FakeDesk(), tracks_root=root_dir, karaoke_root=root_dir)
            try:
                srv.start()
                req = Request(f"{srv.base_url}/api/channel/0/autocompose", data=b"{}", method="POST")
                with urlopen(req, timeout=10) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(res["ok"])
                    self.assertGreater(len(res["arrangement"]["hits"]), 12)
            finally:
                srv.close()

    @unittest.skipUnless(
        (oke_graph.DEFAULT_LIBRARY / "Songs" / "Fleetwood Mac — Dreams" / "guitar.kfm").is_file(),
        "Real Dreams .kfm stems not installed",
    )
    def test_wavetable_ambient_pad_is_crackle_free(self):
        import numpy as np
        import causal_808_autocompose as ac

        sdir = oke_graph.DEFAULT_LIBRARY / "Songs" / "Fleetwood Mac — Dreams"
        pad = ac.render_wavetable_ambient_pad(sdir, t0_anchor=16.0, n_samples=ac.SR * 4, bpm=120.0)
        self.assertEqual(pad.shape, (ac.SR * 4, 2))
        self.assertTrue(bool(np.all(np.isfinite(pad))))
        self.assertGreater(float(np.sqrt(np.mean(pad[ac.SR:] ** 2))), 0.02)
        # Anti-crackle guard: block=256 + damping filter must produce zero high-slew clicks
        max_diff = float(np.max(np.abs(np.diff(pad[ac.SR:], axis=0))))
        self.assertLess(max_diff, 0.08, f"Detected wavetable crackle spike: max_diff={max_diff:.4f}")

        # Global C++ PartialSynth guard: even calling desk_render with block=2048 must produce ZERO crackles!
        from desk_audio import DeskAudio, FP
        from stem_wavetable import DIRECT_PARAM_DEFAULTS, DIRECT_PARAM_SPECS, SYNTH_MODE_BY_ID
        n_s = ac.SR * 2
        g_arr = ac.read_audio_f32(sdir / "guitar.wv")[:n_s]
        i16 = lambda x: np.ascontiguousarray(np.rint(np.clip(x, -1, 1) * 32767.0), dtype=np.int16).reshape(-1)
        by_id = {x["id"]: x["idx"] for x in DIRECT_PARAM_SPECS}
        p = list(DIRECT_PARAM_DEFAULTS)
        for k, v in dict(cutoff=0.62, drive=0.42, unison=0.0, shimmer=0.56, pad_blur=0.84, reverb=0.76).items():
            p[by_id[k]] = v
        audio = DeskAudio()
        try:
            audio.call("master", -1.0, 0); audio.call("backing_volume", 1.0); audio.call("backing_enabled", 1)
            audio.set_backing_stem_mutes(1); audio.reset_stem_synths()
            audio.prepare_track(i16(g_arr), None, dict(start=0.0, end=2.0, bpm=120.0, loop=False, track="t", beat_zero=0.0, downbeats=()))
            audio.stage_backing_stems([(i16(np.zeros_like(g_arr)), True), (i16(g_arr), False)])
            audio.stage_stem_partials(1, sdir / "guitar.kfm")
            audio.set_stem_mode(1, SYNTH_MODE_BY_ID["direct"]["code"], 0)
            audio.set_stem_params(1, p)
            audio.set_stem_xy(1, 0.0, 1.0, 0.96)
            audio.call("stage_lane", -1); audio.call("stage_backing_enabled", 1); audio.call("stage_backing_mix", 1, 0)
            audio.call("launch_at", -1, 0); audio.call("transport", 0, 1)
            left, right = np.zeros(n_s, dtype=np.float32), np.zeros(n_s, dtype=np.float32)
            zeros = [np.zeros(2048, dtype=np.float32) for _ in range(4)]
            ptrs = (FP * 4)(*(z.ctypes.data_as(FP) for z in zeros))
            for at in range(0, n_s, 2048):
                n = min(2048, n_s - at)
                audio.call("render", ptrs, left[at:].ctypes.data_as(FP), right[at:].ctypes.data_as(FP), n)
            d2048 = np.abs(np.diff(np.column_stack((left, right))[ac.SR // 2 :], axis=0))
            self.assertEqual(int(np.sum(d2048 > 0.10)), 0, f"Global block=2048 crackle regression: max={float(np.max(d2048)):.4f}")
        finally:
            audio.close()


class TestCausal808PopupUI(unittest.TestCase):
    def test_popup_toggle_lifecycle_and_cairo_icon(self):
        import cairo
        import desk_layout

        # Verify Cairo icon draws cleanly without error
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 15, 13)
        ctx = cairo.Context(surf)
        ctx.set_source_rgba(0.9, 0.9, 0.9, 1.0)
        desk_layout._draw_causal_808_icon(ctx, 15, 13)

        # Verify Causal808Popup opens, tracks visibility, hides cleanly, and shuts down server
        if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
            self.skipTest("No display available for Gtk.Window creation")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "wonderwall-full-edm").mkdir()
            (root / "wonderwall-full-edm" / "index.html").write_text("<html>ok</html>", encoding="utf-8")

            events: list[bool] = []
            popup = causal_808_popup.Causal808Popup(desk=None, tracks_root=root, use_webkit=False)
            popup.on_visibility_changed(events.append)
            try:
                self.assertFalse(popup.visible)
                popup.toggle(True)
                self.assertIsNotNone(popup.window)
                self.assertTrue(popup.visible)
                self.assertGreater(popup.server.port, 0)

                popup.toggle(False)
                self.assertFalse(popup.visible)
                # Window persists across hide/show so sequencer state survives
                self.assertIsNotNone(popup.window)
            finally:
                popup.close()
                self.assertIsNone(popup.window)


@unittest.skipUnless(
    oke_graph.DEFAULT_LIBRARY.is_dir() and (oke_graph.DEFAULT_LIBRARY / "Songs").is_dir(),
    "Local Karaoke library not installed",
)
class TestShippedWonderwallCausal808(unittest.TestCase):
    def test_packaged_song_and_arrangement_are_installed_and_valid(self):
        song_dir = oke_graph.DEFAULT_LIBRARY / "Songs" / "Oasis — Wonderwall (Causal 808)"
        self.assertTrue(song_dir.is_dir(), f"Missing packaged song directory: {song_dir}")
        for fname in ("song.json", "analysis.json", "timing.json", "causal-808.json", "backing.wv", "drums.wv", "bass.wv", "guitar.wv", "other.wv", "guide.wv"):
            fpath = song_dir / fname
            self.assertTrue(fpath.is_file(), f"Missing {fpath}")
            self.assertGreater(fpath.stat().st_size, 0, f"Empty {fpath}")

        meta = json.loads((song_dir / "song.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["id"], "playlist-oasis-wonderwall-causal-808")

        # Arrangement in repo, Continuous Mix library folder, and top-level Arrangements browser
        repo_arr = ROOT / "examples" / "continuous-mix" / "09-wonderwall-causal-808.oke"
        lib_cm_arr = oke_graph.DEFAULT_LIBRARY / "Arrangements" / "Continuous Mix" / "09-wonderwall-causal-808.oke"
        lib_top_arr = oke_graph.DEFAULT_LIBRARY / "Arrangements" / "Wonderwall — Causal 808 FM Organ.oke"
        # In the mix the song opens four bars early, out of Bitter Sweet Symphony. On its own it starts at "Today".
        for p, start in ((repo_arr, 5), (lib_cm_arr, 5), (lib_top_arr, 9)):
            self.assertTrue(p.is_file(), f"Missing arrangement: {p}")
            text = p.read_text(encoding="utf-8")
            oke.parse(text)
            self.assertIn("playlist-oasis-wonderwall-causal-808.full", text)
            self.assertIn(f"start at bar {start}\n", text)

        # The record's guitar plays those four bars, in the instrument the desk plays and in the full backing.
        bars = json.loads((song_dir / "timing.json").read_text(encoding="utf-8"))["bars"]
        for stem in ("guitar.wv", "backing.wv"):
            pcm = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", str(bars[5]), "-t", str(bars[9] - bars[5]),
                                  "-i", str(song_dir / stem), "-ac", "1", "-ar", "8000", "-f", "f32le", "-"],
                                 capture_output=True, check=True).stdout
            quarters = np.frombuffer(pcm, "<f4")[:80000].reshape(4, -1)
            self.assertGreater(np.sqrt(np.square(quarters).mean(axis=1)).min(), .08, stem)

        # Real studio assets are served cleanly over loopback
        srv = causal_808_popup.Causal808Server()
        try:
            url = srv.start()
            with urlopen(url, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                html = resp.read().decode("utf-8")
                self.assertIn("shipDeckBtn", html)
            with urlopen(f"{srv.base_url}/wonderwall-full-edm/user-master-arrangement.json", timeout=5) as resp:
                arr = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(len(arr["hits"]), 300)
        finally:
            srv.close()


if __name__ == "__main__":
    unittest.main()
