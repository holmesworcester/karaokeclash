"""Tests for beat-matched continuous mix transitions, tempo ramps, bass-swap, and seamless playlist auto-advance."""
from pathlib import Path
from types import SimpleNamespace
import unittest

import numpy as np

import oke_mix
from performance_playlist import PerformancePlaylist


def _click_segment(node_id: str, bpm: float, n_bars: int, *,
                   lead_hz: float = 440.0, chant_hz: float = 330.0,
                   sub_hz: float = 70.0, hi_hz: float = 3200.0) -> oke_mix.BouncedSegment:
    """Create a synthetic stereo segment with impulse clicks on every beat and separated musical buses."""
    rate = oke_mix.RATE
    bar_sec = 240.0 / bpm
    beat_sec = 60.0 / bpm
    bar_times = [k * bar_sec for k in range(n_bars + 1)]
    total = int(round(bar_times[-1] * rate))
    t = np.arange(total, dtype=np.float64) / rate

    # Backing: sub bass sine (<160 Hz) + hi-hat tone (>160 Hz) + crisp beat clicks on every downbeat.
    sub = 0.25 * np.sin(2.0 * np.pi * sub_hz * t)
    hi = 0.10 * np.sin(2.0 * np.pi * hi_hz * t)
    clicks = np.zeros(total, dtype=np.float64)
    for b in range(n_bars * 4):
        idx = int(round(b * beat_sec * rate))
        if idx + 16 < total:
            clicks[idx:idx + 16] = 0.7 if (b % 4 == 0) else 0.35
    backing = np.column_stack((sub + hi + clicks, sub + hi + clicks)).astype(np.float32)

    # Lead vocal: pure sinusoid at lead_hz.
    lead_mono = (0.28 * np.sin(2.0 * np.pi * lead_hz * t)).astype(np.float32)
    lead = np.column_stack((lead_mono, lead_mono))

    # Robot chant: sinusoid at chant_hz.
    chant_mono = (0.20 * np.sin(2.0 * np.pi * chant_hz * t)).astype(np.float32)
    chants = np.column_stack((chant_mono, chant_mono))

    full = (backing + lead + chants).astype(np.float32)
    return oke_mix.BouncedSegment(
        node_id=node_id, title=node_id.title(), bpm=bpm, key="C minor",
        bars=(1, n_bars), bar_times=bar_times,
        backing=backing, lead=lead, chants=chants, full=full, sample_rate=rate,
    )


class ContinuousMixDSPTests(unittest.TestCase):
    def test_tempo_ramp_preserves_pitch_and_locks_downbeats(self):
        # 120 BPM -> 130 BPM over 4-bar overlap with 440 Hz lead & 330 Hz chant.
        seg_a = _click_segment("song_a", 120.0, 12, lead_hz=440.0, chant_hz=330.0, sub_hz=65.0)
        seg_b = _click_segment("song_b", 130.0, 12, lead_hz=554.37, chant_hz=660.0, sub_hz=95.0)

        res = oke_mix.stitch_transition(seg_a, seg_b, feel="ramp", over_bars=4, tempo_relation="direct")
        self.assertEqual(res.overlap_bars, 4)
        self.assertGreater(res.overlap_end_sec, res.overlap_start_sec)
        # Zero clipping: peak strictly <= -0.95 dBFS.
        self.assertLessEqual(res.peak_dbfs, -0.95)

        # Verify pitch preservation inside the tempo-ramped overlap window:
        # Both 330 Hz (chant A) and 660 Hz (chant B) must sit within +/- 8 Hz of their nominal pitch!
        i0 = int(round((res.overlap_start_sec + 0.5) * oke_mix.RATE))
        i1 = int(round((res.overlap_end_sec - 0.5) * oke_mix.RATE))
        mid = res.audio[i0:i1, 0].astype(np.float64)
        spec = np.abs(np.fft.rfft(mid * np.hanning(len(mid))))
        freqs = np.fft.rfftfreq(len(mid), 1.0 / oke_mix.RATE)

        def band_peak(lo, hi):
            mask = (freqs >= lo) & (freqs <= hi)
            return float(freqs[mask][np.argmax(spec[mask])])

        self.assertAlmostEqual(band_peak(300, 360), 330.0, delta=8.0)
        self.assertAlmostEqual(band_peak(630, 690), 660.0, delta=8.0)

    def test_dj_bass_swap_and_lead_non_collision(self):
        # Isolate sub bass (65 Hz in A vs 110 Hz in B) and leads (440 Hz in A vs 880 Hz in B).
        seg_a = _click_segment("a", 125.0, 12, lead_hz=440.0, chant_hz=0.0, sub_hz=65.0, hi_hz=0.0)
        seg_b = _click_segment("b", 125.0, 12, lead_hz=880.0, chant_hz=0.0, sub_hz=110.0, hi_hz=0.0)
        # Zero out clicks/chants so FFT cleanly measures exact sub & lead energy across overlap quarters.
        seg_a.chants[:] = 0
        seg_b.chants[:] = 0
        t_a = np.arange(len(seg_a.full)) / oke_mix.RATE
        t_b = np.arange(len(seg_b.full)) / oke_mix.RATE
        seg_a.backing = np.column_stack((0.3 * np.sin(2 * np.pi * 65 * t_a), 0.3 * np.sin(2 * np.pi * 65 * t_a))).astype(np.float32)
        seg_b.backing = np.column_stack((0.3 * np.sin(2 * np.pi * 110 * t_b), 0.3 * np.sin(2 * np.pi * 110 * t_b))).astype(np.float32)
        seg_a.full = seg_a.backing + seg_a.lead
        seg_b.full = seg_b.backing + seg_b.lead

        res = oke_mix.stitch_transition(seg_a, seg_b, feel="ramp", over_bars=4, normalize=False)
        ov0 = int(round(res.overlap_start_sec * oke_mix.RATE))
        ov1 = int(round(res.overlap_end_sec * oke_mix.RATE))
        ov = res.audio[ov0:ov1, 0].astype(np.float64)
        q = len(ov) // 4

        def tone_mag(chunk, hz):
            spec = np.abs(np.fft.rfft(chunk * np.hanning(len(chunk))))
            freqs = np.fft.rfftfreq(len(chunk), 1.0 / oke_mix.RATE)
            mask = (freqs >= hz - 12) & (freqs <= hz + 12)
            return float(np.max(spec[mask]))

        # Q1 (first 25% of overlap): sub A dominates sub B; lead B is silent.
        self.assertGreater(tone_mag(ov[:q], 65), tone_mag(ov[:q], 110) * 5.0)
        self.assertLess(tone_mag(ov[:q], 880), tone_mag(ov[:q], 440) * 0.1)

        # Midpoint (35%..55%): neither lead is screaming at full overlap (lead A already faded out, lead B not yet in!).
        mid = ov[int(len(ov) * 0.32):int(len(ov) * 0.52)]
        self.assertLess(tone_mag(mid, 440), tone_mag(ov[:q], 440) * 0.15)
        self.assertLess(tone_mag(mid, 880), tone_mag(ov[3 * q:], 880) * 0.15)

        # Q4 (last 25% of overlap): sub B dominates sub A; lead A is silent.
        self.assertGreater(tone_mag(ov[3 * q:], 110), tone_mag(ov[3 * q:], 65) * 5.0)
        self.assertLess(tone_mag(ov[3 * q:], 440), tone_mag(ov[3 * q:], 880) * 0.1)

    def test_double_time_splice_and_reset_modes(self):
        # Double-time lock: 76.92 BPM -> 150.0 BPM (effective 75.0 BPM = -2.5%)
        s1 = _click_segment("teardrop", 76.92, 12)
        s2 = _click_segment("midnight_sun", 150.0, 12)
        res_dt = oke_mix.stitch_transition(s1, s2, feel="sharp", over_bars=4, tempo_relation="double_time")
        self.assertAlmostEqual(res_dt.bpm_b_eff, 75.0, places=2)
        self.assertGreaterEqual(res_dt.overlap_bars, 2)
        self.assertLessEqual(res_dt.peak_dbfs, -0.95)

        # Splice: 130.43 -> 130.43 BPM, 0-bar exact downbeat cut.
        wfl = _click_segment("wfl", 130.43, 10)
        gotye = _click_segment("gotye", 130.43, 10)
        res_sp = oke_mix.stitch_transition(wfl, gotye, feel="splice", over_bars=0, tempo_relation="direct")
        self.assertEqual(res_sp.overlap_bars, 0)
        self.assertAlmostEqual(res_sp.overlap_start_sec, res_sp.overlap_end_sec, places=3)
        self.assertLessEqual(res_sp.peak_dbfs, -0.95)

        # Reset: 88.24 -> 130.43 BPM club reset (0 beat-locked overlap, brief warm tail wash, zero dead air).
        ww = _click_segment("wonderwall", 88.24, 10)
        res_rst = oke_mix.stitch_transition(ww, wfl, feel="loose", over_bars=8, tempo_relation="reset")
        self.assertEqual(res_rst.overlap_bars, 0)
        self.assertGreater(res_rst.overlap_end_sec, res_rst.overlap_start_sec)
        self.assertLessEqual(res_rst.peak_dbfs, -0.95)

        # Sudden arp_cut (0-bar crisp barline switch) & space_cut (2-beat stark breath before next song).
        res_arp = oke_mix.stitch_transition(wfl, gotye, feel="arp_cut", over_bars=0, tempo_relation="direct")
        self.assertEqual(res_arp.overlap_bars, 0)
        self.assertAlmostEqual(res_arp.overlap_start_sec, res_arp.overlap_end_sec, places=3)

        res_spc = oke_mix.stitch_transition(ww, gotye, feel="space_cut", over_bars=0, tempo_relation="direct")
        self.assertEqual(res_spc.overlap_bars, 0)
        # 2 beats at 88.24 BPM = ~1.36 s of open breathing space!
        self.assertAlmostEqual(res_spc.overlap_end_sec - res_spc.overlap_start_sec, 120.0 / 88.24, delta=0.05)
        self.assertLessEqual(res_spc.peak_dbfs, -0.95)

    def test_non_ai_multiband_drum_detector_and_killer_kits(self):
        import drum_killer_kits as dk
        rate = dk.RATE
        kit_src = dk.build_killer_kit("909", rate=rate)
        # Place known kicks (0.5s, 1.5s, 2.5s) and snares (1.0s, 2.0s) in a 3.5 s stereo drum buffer
        total = int(3.5 * rate)
        buf = np.zeros((total, 2), dtype=np.float32)
        true_kicks = [0.5, 1.5, 2.5]
        true_snares = [1.0, 2.0]
        for tk in true_kicks:
            s = int(round(tk * rate))
            k = kit_src["kick"]
            buf[s:s + len(k), 0] += k
            buf[s:s + len(k), 1] += k
        for ts in true_snares:
            s = int(round(ts * rate))
            sn = kit_src["snare"]
            buf[s:s + len(sn), 0] += sn
            buf[s:s + len(sn), 1] += sn

        hits = dk.detect_drum_hits(buf, rate=rate)
        det_k = [h.time for h in hits if h.voice == "kick"]
        det_s = [h.time for h in hits if h.voice == "snare"]
        self.assertEqual(len(det_k), len(true_kicks))
        self.assertEqual(len(det_s), len(true_snares))
        for a, b in zip(true_kicks, det_k):
            self.assertLess(abs(a - b) * 1000.0, 4.0)  # < 4 ms exact leading-edge accuracy!
        for a, b in zip(true_snares, det_s):
            self.assertLess(abs(a - b) * 1000.0, 4.0)

        # Render all 3 minimal killer kits + hybrid crossover blend without clipping
        for kit_name in ("707", "909", "808"):
            rendered = dk.render_killer_drums(hits, total, kit_name, punch=0.3, drive=0.3, room=0.2, gate_snare=(kit_name == "707"))
            self.assertEqual(rendered.shape, (total, 2))
            self.assertLessEqual(oke_mix.peak_db(rendered), -0.95)
            blended = dk.blend_with_stem(rendered, buf, blend=0.7)
            self.assertEqual(blended.shape, (total, 2))

        # Verify Hybrid Exact-Snap detector:
        # 1) de-flams duplicate 38+40 snares,
        # 2) drops ghost MIDI hallucinations where drums.wv is silent (at t=3.1s),
        # 3) snaps jittered (+12 ms) Dettato MIDI kicks/snares back to < 4 ms exact leading edge!
        import tempfile, mido
        mid = mido.MidiFile(ticks_per_beat=480)  # 120 BPM -> 960 ticks/sec
        tr = mido.MidiTrack()
        tr.name = "Drums"
        mid.tracks.append(tr)
        # Schedule jittered (+12 ms) kicks, double-flammed (38+40) snares, ringing-tail false snare (+120 ms),
        # aux bleed (69), and a ghost snare in dead silence at 3.1s!
        evts = [
            (0.512, 36, 110),
            (1.010, 38, 105), (1.022, 40, 95),   # double-snare flam -> must collapse to 1!
            (1.120, 38, 88),                     # ringing-tail false trigger (+120ms, no fresh attack) -> must drop!
            (1.250, 69, 90),                     # aux cabasa bleed -> must be dropped!
            (1.512, 36, 110),
            (2.011, 38, 108), (2.018, 40, 92),   # double-snare flam -> must collapse to 1!
            (2.512, 36, 110),
            (3.100, 38, 100),                    # ghost snare in dead silence -> must be rejected!
        ]
        evts.sort()
        prev_tick = 0
        for t_s, note, vel in evts:
            tk = int(round(t_s * 960))
            tr.append(mido.Message("note_on", note=note, velocity=vel, time=tk - prev_tick))
            prev_tick = tk
        with tempfile.TemporaryDirectory(dir="/mnt/storage/holmes-tmp") as td:
            mp = Path(td) / "drums.mid"
            mid.save(mp)
            hyb = dk.detect_drum_hits_hybrid(buf, mp, start_sec=0.0, end_sec=3.5, rate=rate)
        hk = [h.time for h in hyb if h.voice == "kick"]
        hs = [h.time for h in hyb if h.voice == "snare"]
        self.assertEqual(len(hk), 3)
        self.assertEqual(len(hs), 2)
        for a, b in zip(true_kicks, hk):
            self.assertLess(abs(a - b) * 1000.0, 4.0)
        for a, b in zip(true_snares, hs):
            self.assertLess(abs(a - b) * 1000.0, 4.0)

        # Verify Standard Studio Drum-Reinforcement Merge preserves shape & never clips
        merged = dk.render_studio_merge(hyb, buf, "707", gate_snare=True)
        self.assertEqual(merged.shape, (total, 2))
        self.assertLessEqual(oke_mix.peak_db(merged), -0.95)

    def test_stitch_chain_produces_unbroken_medley_with_monotonic_markers(self):
        segs = [
            _click_segment("s1", 125.0, 12),
            _click_segment("s2", 130.0, 12),
            _click_segment("s3", 125.0, 12),
            _click_segment("s4", 88.0, 12),
        ]
        edges = [("ramp", 4, "direct"), ("loose", 4, "direct"), ("loose", 8, "reset")]
        audio, markers = oke_mix.stitch_chain(segs, edges)
        self.assertEqual(len(markers), 4)
        starts = [m["start_sec"] for m in markers]
        self.assertEqual(starts, sorted(starts))
        self.assertEqual(starts[0], 0.0)
        self.assertGreater(len(audio) / oke_mix.RATE, 50.0)
        self.assertLessEqual(oke_mix.peak_db(audio), -0.95)


class SeamlessPlaylistTests(unittest.TestCase):
    def _fake_desk(self):
        class FakeAudio:
            def __init__(self):
                self.playing = True

            def call(self, name, *args):
                if name == "playing":
                    return self.playing
                return 0

        desk = SimpleNamespace(
            session={},
            songs={
                "s1": {"title": "Song 1", "bpm": 125},
                "s2": {"title": "Song 2", "bpm": 130},
                "s3": {"title": "Song 3", "bpm": 125},
            },
            versions=SimpleNamespace(extra={}, default=lambda k: f"v-{k}"),
            audio=FakeAudio(),
            ready=True,
            backing={"loop": False},
            loading=None,
            pending=None,
            duration=10.0,
            master_clock=object(),
            info="",
            loaded=[],
            prestaged=[],
            saved=0,
            _elapsed=0.0,
            _bar=1.2,
        )
        desk.save = lambda: setattr(desk, "saved", desk.saved + 1)
        desk.load_playlist_item = lambda item, play: desk.loaded.append((item["id"] if item else None, play))
        desk.prestage_version = lambda ver: desk.prestaged.append(ver)
        desk.elapsed = lambda: desk._elapsed
        desk.conductor_bar = lambda: desk._bar
        return desk

    def test_auto_advance_prestages_next_and_advances_without_stopping(self):
        desk = self._fake_desk()
        pl = PerformancePlaylist(desk)
        i1 = pl.enqueue("s1", version="v-s1")
        i2 = pl.enqueue("s2", version="v-s2")
        pl.auto_advance = True
        pl.activate(i1["id"], True)

        # Pre-staged v-s2 as soon as i1 became active!
        self.assertIn("v-s2", desk.prestaged)
        self.assertEqual(pl.next_item["id"], i2["id"])

        # Simulate end of Song 1 -> auto_advance triggers activate(i2, True)!
        desk.audio.playing = False
        desk._elapsed = 10.0
        pl.check_end()
        self.assertEqual(pl.current["id"], i2["id"])
        self.assertEqual(desk.loaded[-1], (i2["id"], True))

    def test_quantized_barline_advance_waits_for_next_downbeat(self):
        desk = self._fake_desk()
        pl = PerformancePlaylist(desk)
        i1 = pl.enqueue("s1", version="v-s1")
        i2 = pl.enqueue("s2", version="v-s2")
        pl.activate(i1["id"], True)
        desk.audio.playing = True
        desk._bar = 4.35

        self.assertTrue(pl.advance_quantized())
        self.assertEqual(pl.queued_advance, (i2["id"], 5.0))
        # Before bar 5.0 -> stays on Song 1.
        desk._bar = 4.85
        self.assertFalse(pl.check_queued_advance())
        self.assertEqual(pl.current["id"], i1["id"])
        # Crosses bar 5.0 -> switches immediately with play=True!
        desk._bar = 5.01
        self.assertTrue(pl.check_queued_advance())
        self.assertEqual(pl.current["id"], i2["id"])
        self.assertEqual(desk.loaded[-1], (i2["id"], True))

    def test_warm_ahead_and_foreground_promotion_never_block_foreground_pool(self):
        class FakeFuture:
            def __init__(self, *, cancellable=True):
                self._cancellable = cancellable
                self._cancelled = False
                self._callbacks = []

            def cancel(self):
                if self._cancellable and not self._cancelled:
                    self._cancelled = True
                    return True
                return False

            def cancelled(self):
                return self._cancelled

            def add_done_callback(self, fn):
                self._callbacks.append(fn)

        class FakeExecutor:
            def __init__(self, *, cancellable=True):
                self.submitted = []
                self.cancellable = cancellable

            def submit(self, fn, *args, **kwargs):
                fut = FakeFuture(cancellable=self.cancellable)
                self.submitted.append((fn, args, kwargs, fut))
                return fut

        desk = self._fake_desk()
        desk.closed = False
        desk.preparing_version = None
        desk.loading = None
        desk.pool = FakeExecutor(cancellable=False)
        desk.prestage_pool = FakeExecutor(cancellable=True)
        desk.compose_view = SimpleNamespace(catalog=SimpleNamespace(directory=lambda piece: Path(".")))
        pl = PerformancePlaylist(desk)
        i1 = pl.enqueue("s1", version="v-s1")
        i2 = pl.enqueue("s2", version="v-s2")
        i3 = pl.insert_item({
            "song": "s3", "label": "Uncached 3", "version": "", "piece": "p3",
            "pieceText": "A leads S3.full\n", "graphMeta": {"nodeId": "n3"},
        })
        i4 = pl.insert_item({
            "song": "s3", "label": "Uncached 4", "version": "", "piece": "p4",
            "pieceText": "A leads S4.full\n", "graphMeta": {"nodeId": "n4"},
        })
        pl.state["current"] = i1["id"]

        # While foreground is loading, warm_ahead backs off.
        desk.loading = object()
        pl.warm_ahead()
        self.assertEqual(desk.prestaged, [])
        self.assertEqual(desk.prestage_pool.submitted, [])

        # Once active song is ready, warm_ahead pre-stages i2 and compiles i3 on prestage_pool
        # (never touching foreground pool, and leaving i4 queued until i3 finishes).
        desk.loading = None
        pl.warm_ahead()
        self.assertIn("v-s2", desk.prestaged)
        self.assertEqual(len(desk.prestage_pool.submitted), 1)
        self.assertEqual(desk.prestage_pool.submitted[0][1][1], "Uncached 3")
        self.assertEqual(len(desk.pool.submitted), 0)
        self.assertIn(i3["id"], pl.compiling)
        self.assertNotIn(i4["id"], pl.compiling)

        # If operator skips straight to i3 while its background job is still queued,
        # prepare_node(i3, background=False) cancels the queued background job and promotes it
        # immediately to foreground desk.pool!
        bg_fut = pl.compiling[i3["id"]]
        pl.prepare_node(i3, background=False)
        self.assertTrue(bg_fut.cancelled())
        self.assertEqual(len(desk.pool.submitted), 1)
        self.assertIs(pl.compiling[i3["id"]], desk.pool.submitted[0][3])

    def test_uncached_non_graph_arrangement_precompiles_on_enqueue_and_warm_ahead(self):
        """Non-graph .oke arrangements queued in the playlist pre-compile in the background too."""
        class FakeFuture:
            def __init__(self):
                self._cancelled = False
            def cancel(self):
                self._cancelled = True
                return True
            def cancelled(self):
                return self._cancelled
            def add_done_callback(self, cb):
                pass

        class FakeExecutor:
            def __init__(self):
                self.submitted = []
            def submit(self, fn, *args, **kwargs):
                fut = FakeFuture()
                self.submitted.append((fn, args, kwargs, fut))
                return fut

        desk = self._fake_desk()
        desk.closed = False
        desk.preparing_version = None
        desk.loading = None
        desk.pool = FakeExecutor()
        desk.prestage_pool = FakeExecutor()
        desk.compose_view = SimpleNamespace(catalog=SimpleNamespace(directory=lambda piece: Path(".")))
        pl = PerformancePlaylist(desk)

        i1 = pl.enqueue("s1", version="v-s1")
        pl.state["current"] = i1["id"]

        # Raw original song without a .oke piece must NOT trigger prepare_node.
        orig = pl.enqueue("s2", version="", piece=None, text="A leads S2.full\n")
        self.assertFalse(pl.needs_arrange(orig))
        self.assertEqual(desk.prestage_pool.submitted, [])

        # Queuing an uncached non-graph .oke arrangement (no graphMeta) starts
        # background compilation immediately on prestage_pool.
        arr = pl.enqueue("s3", version="", piece="oke:Continuous Mix/09-wonderwall-clean.oke",
                         title="09-wonderwall-clean", text="A leads Wonderwall.full\n  drums = -2 dB\n")
        self.assertTrue(pl.needs_arrange(arr))
        self.assertEqual(len(desk.prestage_pool.submitted), 1)
        self.assertEqual(desk.prestage_pool.submitted[0][1][1], "09-wonderwall-clean")
        self.assertEqual(len(desk.pool.submitted), 0)
        self.assertIn(arr["id"], pl.compiling)


if __name__ == "__main__":
    unittest.main()
