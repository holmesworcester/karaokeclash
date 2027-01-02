"""Realistic unit and integration tests for vocoded-chant cue-point selection."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

_REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO / "linux-four"))

import cue_points  # noqa: E402


def _make_bar(
    bar: int,
    *,
    bpm: float = 120.0,
    backing_norm: float = 0.65,
    low_norm: float = 0.60,
    perc_norm: float = 0.55,
    lead_active: bool = False,
    lead_norm: float = 0.0,
    lead_tail_db: float = -60.0,
    lead_head_db: float = -60.0,
    chant_active: bool = True,
    chant_norm: float = 0.55,
    primary_chant_norm: float | None = None,
    secondary_chant_norm: float = 0.0,
    active_chants: list[str] | None = None,
    mid_word_cut: bool = False,
    mid_line_cut: bool = False,
    vocal_clear_sec: float = 1.8,
    section_kind: str = "verse",
    section_label: str = "Verse 1",
    section_starts: bool = False,
    section_ends: bool = False,
    lyric_snippet: str = "",
    phrase_phase: int = 0,
    chant_period: int = 4,
    novelty_in: float = 0.0,
    novelty_out: float = 0.0,
) -> cue_points.BarFeature:
    bar_dur = 240.0 / bpm
    t0 = (bar - 1) * bar_dur
    t1 = bar * bar_dur
    return cue_points.BarFeature(
        bar=bar,
        wav_start=round(t0, 4),
        wav_end=round(t1, 4),
        rec_start=round(t0, 4),
        rec_end=round(t1, 4),
        backing_db=-16.0 if backing_norm > 0.2 else -48.0,
        backing_norm=backing_norm,
        low_norm=low_norm,
        perc_norm=perc_norm,
        lead_db=-18.0 if lead_active else -65.0,
        lead_norm=lead_norm if lead_active else 0.0,
        lead_tail_db=lead_tail_db,
        lead_head_db=lead_head_db,
        chant_db=-20.0 if chant_active else -65.0,
        chant_norm=chant_norm if chant_active else 0.0,
        chant_tail_db=-22.0 if chant_active else -65.0,
        primary_chant_norm=(primary_chant_norm if primary_chant_norm is not None else (chant_norm if chant_active else 0.0)),
        secondary_chant_norm=secondary_chant_norm,
        active_chants=(list(active_chants) if active_chants is not None else (["technologic"] if chant_active else [])),
        lead_active=lead_active,
        chant_active=chant_active,
        mid_word_cut=mid_word_cut,
        mid_line_cut=mid_line_cut,
        vocal_clear_sec=vocal_clear_sec,
        section_kind=section_kind,
        section_label=section_label,
        section_starts=section_starts,
        section_ends=section_ends,
        lyric_snippet=lyric_snippet,
        phrase_aligned_4=((bar - 1 - phrase_phase) % 4) == 0,
        phrase_aligned_8=((bar - 1 - phrase_phase) % 8) == 0,
        chant_cycle_end=(bar % chant_period) == 0,
        novelty_in=novelty_in,
        novelty_out=novelty_out,
    )


def _make_synthetic_song(
    node_id: str,
    *,
    bpm: float = 125.0,
    key: str = "C minor",
    n_bars: int = 80,
    intro_bars: int = 8,
    dead_intro_bars: int = 4,
    chants: list[str] | None = None,
    chant_period: int = 4,
    tight_vocal_start: bool = False,
) -> cue_points.TrackAnalysis:
    """Create a realistic pop/dance track:
    - bars 1..dead_intro_bars: quiet ambient intro
    - bars dead_intro+1..intro_bars: full riff + chant runway
    - alternating 16-bar Verse / 16-bar Chorus + 4-bar instrumental turnarounds
    """
    bars: list[cue_points.BarFeature] = []
    for b in range(1, n_bars + 1):
        if b <= dead_intro_bars and not tight_vocal_start:
            bars.append(_make_bar(
                b, bpm=bpm, backing_norm=0.04, low_norm=0.02, chant_active=False, chant_norm=0.0,
                section_kind="intro", section_label="Intro", section_starts=(b == 1),
                section_ends=(b == intro_bars), chant_period=chant_period,
            ))
        elif b <= intro_bars and not tight_vocal_start:
            bars.append(_make_bar(
                b, bpm=bpm, backing_norm=0.72, low_norm=0.75, chant_active=True, chant_norm=0.68,
                section_kind="intro", section_label="Intro",
                section_starts=(b == dead_intro_bars + 1),
                section_ends=(b == intro_bars),
                novelty_in=(0.55 if b == dead_intro_bars + 1 else 0.0),
                chant_period=chant_period,
            ))
        elif b > n_bars - 8:
            bars.append(_make_bar(
                b, bpm=bpm, backing_norm=0.35, low_norm=0.25, chant_active=True, chant_norm=0.50,
                section_kind="outro", section_label="Outro",
                section_starts=(b == n_bars - 7), section_ends=(b == n_bars),
                novelty_out=(0.45 if b == n_bars - 7 else 0.0),
                chant_period=chant_period,
            ))
        else:
            rel = (b - intro_bars - 1) if not tight_vocal_start else (b - 1)
            cycle = rel % 28
            if cycle < 12:
                kind, label = "verse", f"Verse {1 + rel // 28}"
                is_end = (cycle == 11)
                is_start = (cycle == 0)
                lead_act = True
                mid_word = not is_end and (cycle % 2 == 0)
                clear = 0.8 if is_end else 0.05
                nov_out = 0.0
            elif cycle < 24:
                kind, label = "chorus", f"Chorus {1 + rel // 28}"
                is_end = (cycle == 23)
                is_start = (cycle == 12)
                lead_act = True
                mid_word = not is_end and (cycle % 2 == 0)
                clear = 0.7 if is_end else 0.05
                nov_out = 0.42 if is_end else 0.0
            else:
                kind, label = "instrumental", "Instrumental"
                is_end = (cycle == 27)
                is_start = (cycle == 24)
                lead_act = False
                mid_word = False
                clear = 1.9
                nov_out = 0.25 if is_end else 0.0
            bars.append(_make_bar(
                b, bpm=bpm,
                backing_norm=0.85 if kind == "chorus" else 0.62,
                low_norm=0.80 if kind == "chorus" else 0.55,
                lead_active=lead_act,
                lead_norm=0.80 if lead_act else 0.0,
                lead_tail_db=-38.0 if clear >= 0.6 else -18.0,
                lead_head_db=-20.0 if lead_act else -55.0,
                chant_active=True,
                chant_norm=0.65,
                mid_word_cut=mid_word,
                mid_line_cut=mid_word,
                vocal_clear_sec=clear,
                section_kind=kind,
                section_label=label,
                section_starts=is_start,
                section_ends=is_end,
                lyric_snippet=(f"{label} line" if lead_act else ""),
                chant_period=chant_period,
                novelty_out=nov_out,
            ))

    return cue_points.TrackAnalysis(
        node_id=node_id,
        title=node_id.replace("_", " ").title(),
        recording_id=node_id,
        bpm=bpm,
        key=key,
        camelot="5A",
        duration=round(n_bars * (240.0 / bpm), 3),
        chants=chants or ["technologic"],
        chant_period=chant_period,
        phrase_phase=0,
        bars=bars,
        sections=[],
    )


class TestCuePointSelection(unittest.TestCase):
    def test_never_picks_mid_word_cut_on_cue_out(self) -> None:
        src = _make_synthetic_song("song_a", n_bars=84)
        dst = _make_synthetic_song("song_b", n_bars=84)
        for sid in cue_points.STRATEGIES:
            plan = cue_points.plan_transition(src, dst, sid)
            self.assertGreaterEqual(len(plan.cue_outs), 2, f"{sid} should offer multiple exit gates")
            for out in plan.cue_outs:
                bf = src.bar_by_num(out.bar)
                self.assertIsNotNone(bf)
                if out.bar < len(src.bars):
                    self.assertFalse(bf.mid_word_cut, f"{sid} cut mid-word at bar {out.bar}")

    def test_cue_in_skips_dead_ambient_intro_and_keeps_runway(self) -> None:
        # Bars 1..4 are quiet ambient; bars 5..12 are full riff + chant before lead starts at bar 13
        dst = _make_synthetic_song("song_b", intro_bars=12, dead_intro_bars=4)
        ins = cue_points.select_cue_ins(dst, "chant_bridge", shared_chants=["technologic"])
        primary = ins[0]
        self.assertGreaterEqual(primary.bar, 5, "Should skip near-silent bars 1..4")
        self.assertLessEqual(primary.bar, 10, "Should enter with runway before lead at bar 13")
        self.assertGreaterEqual(primary.runway_bars, 3)

    def test_vocal_breath_conditions_exit_on_target_tight_vocal_vs_open_runway(self) -> None:
        src = _make_synthetic_song("song_a", n_bars=84)
        dst_tight = _make_synthetic_song("song_tight", intro_bars=0, dead_intro_bars=0, tight_vocal_start=True)
        dst_open = _make_synthetic_song("song_open", intro_bars=12, dead_intro_bars=4, tight_vocal_start=False)

        plan_tight = cue_points.plan_transition(src, dst_tight, "vocal_breath")
        plan_open = cue_points.plan_transition(src, dst_open, "vocal_breath")

        self.assertEqual(plan_tight.cue_in.runway_bars, 0)
        self.assertGreaterEqual(plan_open.cue_in.runway_bars, 4)

        # Against tight-vocal B, vocal_breath should prefer instrumental turnaround bars on A (non-lead trailing rest >= 2b)
        def_tight = next(c for c in plan_tight.cue_outs if c.slot == plan_tight.default_out_slot)
        self.assertGreaterEqual(def_tight.breath_bars, 2.0, "Should add turnaround breathing room before tight vocal B")

    def test_ladder_is_strictly_ascending_and_quick_hit_maximizes_malleability(self) -> None:
        src = _make_synthetic_song("song_a", n_bars=112)
        dst = _make_synthetic_song("song_b", n_bars=96)
        plan_qh = cue_points.plan_transition(src, dst, "quick_hit")
        plan_cb = cue_points.plan_transition(src, dst, "chant_bridge")

        bars_qh = [c.bar for c in plan_qh.cue_outs]
        self.assertEqual(bars_qh, sorted(bars_qh))
        self.assertEqual(len(bars_qh), len(set(bars_qh)))
        self.assertGreaterEqual(len(plan_qh.cue_outs), len(plan_cb.cue_outs))
        self.assertGreaterEqual(plan_qh.malleability_score, 60.0)
        self.assertEqual(plan_qh.default_out_slot, "early")

    def test_parse_chant_period_from_oke(self) -> None:
        self.assertEqual(cue_points.parse_chant_period('B loops "a" ... "b" fills 4 bars'), 4)
        self.assertEqual(cue_points.parse_chant_period('C + D loop "window" every 2 bars'), 2)
        self.assertEqual(cue_points.parse_chant_period('A leads Song.full'), 4)

    def test_parse_mic_chants_separates_primary_synth_from_window_wall(self) -> None:
        oke_text = (
            'list OpeningChants\n'
            '  "buy it" ... "quick erase it" in technologic-cd4715 fills 4 bars\n'
            '  "my milkshake" ... "to charge" in milkshake-e60cc3 fills 4 bars\n'
            '? Chant = OpeningChants\n'
            'B loops $Chant\n'
            'C + D loop "to the window" ... "to the wall" in get-low-970afa every 2 bars\n'
        )
        mc = cue_points.parse_mic_chants(oke_text)
        self.assertEqual(mc["B"], "technologic")
        self.assertEqual(mc["C"], "get-low")
        self.assertEqual(mc["D"], "get-low")

    def test_cue_in_preserves_per_bar_chant_continuity_over_secondary_fill(self) -> None:
        # Bars 1..8: primary synth arp with Technologic (Mic B); bars 9..14: Window/Wall fill (Mics C+D); bar 15+: lead
        bars = []
        for b in range(1, 49):
            if b <= 8:
                bars.append(_make_bar(
                    b, bpm=125.0, backing_norm=0.95, low_norm=0.95,
                    primary_chant_norm=0.92, secondary_chant_norm=0.0,
                    active_chants=["technologic"], section_kind="intro", section_label="Intro",
                    novelty_in=(0.9 if b == 1 else 0.0),
                ))
            elif b <= 14:
                bars.append(_make_bar(
                    b, bpm=125.0, backing_norm=0.92, low_norm=0.92,
                    primary_chant_norm=0.0, secondary_chant_norm=0.92,
                    active_chants=["get-low"], section_kind="intro", section_label="Intro",
                ))
            else:
                bars.append(_make_bar(
                    b, bpm=125.0, backing_norm=0.95, low_norm=0.95,
                    lead_active=True, lead_norm=0.9, primary_chant_norm=0.85,
                    active_chants=["technologic"], section_kind="chorus", section_label="Chorus 1",
                    section_starts=(b == 15), lyric_snippet="Sweet dreams are made",
                ))
        tr = cue_points.TrackAnalysis(
            node_id="sweet_dreams", title="Sweet Dreams", recording_id="sd",
            bpm=125.0, key="C minor", camelot="5A", duration=92.0,
            chants=["technologic", "get-low"], chant_period=4, phrase_phase=0,
            bars=bars, sections=[], mic_chants={"B": "technologic", "C": "get-low", "D": "get-low"},
        )
        ins = cue_points.select_cue_ins(tr, "chant_bridge", outgoing_chants=["technologic"])
        self.assertLessEqual(ins[0].bar, 8, f"Expected Technologic synth intro (bars 1..8), got bar {ins[0].bar}")
        self.assertIn("technologic", ins[0].active_chants)

    def test_deployed_playground_data_integrity(self) -> None:
        pg_dir = Path("/mnt/storage/holmes-karaoke/tracks/cue-playground")
        data_file = pg_dir / "data/playground.json"
        if not data_file.is_file():
            self.skipTest("Playground has not been built yet")

        data = json.loads(data_file.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(data["tracks"]), 12)
        self.assertEqual(len(data["strategies"]), 6)
        self.assertEqual(len(data["styles"]), 18)
        self.assertIn("around_the_world_intro", data["tracks"])
        self.assertTrue((pg_dir / "examples/strat-bm-atc-funk-intro.mp3").is_file())
        self.assertTrue((pg_dir / "examples/style-atc-drag-beaman-beat.mp3").is_file())
        self.assertTrue((pg_dir / "audio/sfx_airhorn_pulsed.mp3").is_file())
        self.assertTrue((pg_dir / "audio/sfx_dj_bomb.mp3").is_file())
        self.assertTrue((pg_dir / "audio/doin_it_right_beat.mp3").is_file())
        self.assertTrue((pg_dir / "audio/bitter_sweet_chant_beat.mp3").is_file())
        self.assertTrue((pg_dir / "audio/always_forever_freek_callin.mp3").is_file())
        self.assertTrue((pg_dir / "audio/stronger_callin.mp3").is_file())
        self.assertTrue((pg_dir / "examples/strat-beaman-callin-stronger.mp3").is_file())
        self.assertGreaterEqual(len(data["tracks"]["right_here_right_now"]["bars"]), 150)
        self.assertGreaterEqual(len(data["showcase"]), 12)

        # Rule 1 & 2: Sweet Dreams -> Blue Monday under arp_reentry:
        #   - Early exit at bar 37 (right when arp returns after Window/Wall #2 b32..37)
        #   - RULE VIOLATION RECORDED (2027-01-01): NEVER exit Sweet Dreams on dominant G (b37 or b115)
        #     before returning to tonic Cm! ALWAYS complete the 4-bar tonic-resolved Technologic loop
        #     (b41 after b38..41, b109 after b106..109, or b119 after b116..119)!
        #   - Blue Monday Cue-In MUST establish the arp on a clean 4-bar pos-1 runway (b61/b65/b67; NEVER b57 mid-choir or b72/73 lyrics!)
        #   - Zero-fade clean_cut (no drum fade!)
        sd_bm = data["plans"]["arp_reentry"]["sweet_dreams->blue_monday"]
        early_out = next(o for o in sd_bm["cue_outs"] if o["slot"] == sd_bm["default_out_slot"])
        all_sd_bars = [o["bar"] for o in sd_bm["cue_outs"]]
        self.assertEqual(early_out["bar"], 41, f"Expected Sweet Dreams tonic-return b41 (never dominant b37!), got {early_out}")
        self.assertIn(119, all_sd_bars, f"Expected Sweet Dreams tonic-return b119 (never dominant b115!) in ladder {all_sd_bars}")
        self.assertTrue(61 <= sd_bm["cue_in"]["bar"] <= 67, f"Expected Blue Monday clean pos-1 arp runway b61..67 (never b57 mid-choir or b72/73!), got {sd_bm['cue_in']}")
        self.assertEqual(sd_bm["recommended_style"], "clean_cut")

        # Sweet Dreams -> Blue Monday across ALL strategies:
        #   - NEVER exit on dominant G (b37, b115) before returning to tonic Cm!
        #   - NEVER cut 2 bars into the returning 4-bar Technologic arp at b65!
        #   - NEVER cut halfway through the 16-bar synth solo (b94..108, e.g. b97 or b105)!
        #   - Pre-solo b93 should surface cleanly in mid!
        for sid in data["plans"]:
            sd_bars = [o["bar"] for o in data["plans"][sid]["sweet_dreams->blue_monday"]["cue_outs"]]
            self.assertNotIn(37, sd_bars, f"{sid} RULE VIOLATION: exited Sweet Dreams on dominant G at b37 without returning to tonic Cm: {sd_bars}")
            self.assertNotIn(115, sd_bars, f"{sid} RULE VIOLATION: exited Sweet Dreams on dominant G at b115 without returning to tonic Cm: {sd_bars}")
            self.assertNotIn(65, sd_bars, f"{sid} cut Sweet Dreams mid-4b-cycle at b65: {sd_bars}")
            for mid_solo_b in range(95, 109):
                self.assertNotIn(mid_solo_b, sd_bars, f"{sid} cut Sweet Dreams mid-synth-solo at b{mid_solo_b}: {sd_bars}")
        sd_cb_bars = [o["bar"] for o in data["plans"]["chant_bridge"]["sweet_dreams->blue_monday"]["cue_outs"]]
        self.assertIn(93, sd_cb_bars, f"Expected Sweet Dreams pre-solo exit b93 in chant_bridge {sd_cb_bars}")

        # Blue Monday × Kylie Minogue Classic Mashup -> Around the World (Rio Funk):
        #   - Blue Monday intro non-lyric synth choir stripped (bars 55, 66, 70 have ld < 0.05!)
        #   - Blue Monday Cue-In must be acclimatization (b56..73), NEVER bar 19 (54-bar wait!)
        #   - Kylie "Can't Get You Out Of My Head" classic mashup starts right after Blue Monday Verse 1
        #     (b109..116 La La La, b117..128 Can't Get You Out Of My Head, b129..136 Won't You Stay, b137..140 Forever & Ever)
        #   - Exits at Bar 140 ('forever and ever and ever and ever') with `kylie_forever_rio_bridge`
        #     carrying the 'and ever' loop across 4 exact measures into ATC Bar 1 (4-bar Rio Funk intro)!
        bm_bars = {b["b"]: b for b in data["tracks"]["blue_monday"]["bars"]}
        for choir_b in (55, 66, 70):
            self.assertLess(bm_bars[choir_b]["ld"], 0.05, f"Blue Monday choir bleed still present at b{choir_b}: {bm_bars[choir_b]}")
        self.assertEqual(bm_bars[109]["sl"], "Kylie · La La La")
        self.assertEqual(bm_bars[117]["sl"], "Kylie · Can't Get You Out Of My Head")
        self.assertEqual(bm_bars[140]["sl"], "Kylie · Forever & Ever")
        self.assertGreater(bm_bars[109]["ld"], 0.25, "Expected Kylie vocal active at Bar 109")
        self.assertGreater(bm_bars[140]["ld"], 0.25, "Expected Kylie 'forever and ever' active at Bar 140")

        for sid in data["plans"]:
            p_sd_bm = data["plans"][sid]["sweet_dreams->blue_monday"]
            self.assertGreaterEqual(p_sd_bm["cue_in"]["bar"], 56, f"{sid} entered Blue Monday too early at b{p_sd_bm['cue_in']['bar']}")
            self.assertLessEqual(p_sd_bm["cue_in"]["bar"], 73, f"{sid} skipped Blue Monday Verse 1 at b{p_sd_bm['cue_in']['bar']}")

            p_atc = data["plans"][sid]["blue_monday->around_the_world"]
            self.assertEqual(p_atc["recommended_style"], "kylie_forever_rio_bridge")
            self.assertEqual(p_atc["cue_in"]["bar"], 1, f"{sid} should enter Around the World at b1 (4 exact measures of Rio Funk intro)")
            self.assertGreaterEqual(p_atc["cue_in"]["runway_bars"], 4, f"{sid} Around the World should have 4 full measures of intro before lyrics!")
            for out in p_atc["cue_outs"]:
                self.assertGreaterEqual(out["bar"], 106, f"{sid} exited Blue Monday BEFORE Verse 1 finished (b{out['bar']})!")
                self.assertLessEqual(out["bar"], 140, f"{sid} dragged Blue Monday past Kylie Forever & Ever (b{out['bar']})!")

        # Around the World (La La La) -> Girls:
        #   - NEVER cut sloppily mid-Verse-2 (b49), off-grid no-man's-land (b76), or mid-Chorus-3 (b87 / b93)!
        #   - Clean post-Chorus-2 structural fade at b72/b73
        #   - Clean Early Out at b37 with post-Chorus-1 backing fade (b31..37)
        atc_girls = data["plans"]["chant_bridge"]["around_the_world->girls"]
        atc_mid = next((o for o in atc_girls["cue_outs"] if o["bar"] in (72, 73)), None)
        self.assertIsNotNone(atc_mid, f"Expected Around the World b72/b73 structural post-Chorus-2 fade out in {atc_girls['cue_outs']}")
        self.assertGreaterEqual(atc_mid.get("backing_fade_bars", 0), 2, f"Expected post-Chorus-2 backing fade >= 2b, got {atc_mid}")
        for sid in data["plans"]:
            atc_bars = [o["bar"] for o in data["plans"][sid]["around_the_world->girls"]["cue_outs"]]
            for bad_b in (49, 87, 93):
                self.assertNotIn(bad_b, atc_bars, f"{sid} cut Around the World sloppily/off-grid at b{bad_b}: {atc_bars}")

        # Verify Blue Monday × Kylie bridge assets & timing (4 exact measures gliding 130.4 -> 126 BPM, Rio switch at M3 Beat 1!)
        atc_tr = data["tracks"]["around_the_world"]
        self.assertTrue(atc_tr.get("kylie_rio_bridge_audio"))
        self.assertTrue((pg_dir / atc_tr["kylie_rio_bridge_audio"]).is_file())
        self.assertGreater(atc_tr.get("kylie_rio_switch_sec", 0.0), 3.2)
        self.assertGreater(atc_tr.get("kylie_rio_bridge_dur", 0.0), 7.0)
        self.assertTrue((pg_dir / "examples/strat-bm-kylie-forever-rio-atc.mp3").is_file())

        # Stronger (4x repeated HBFS intro, +6 bars) -> Doin' It Right:
        #   - Cue-In from Be a Man enters on the 4x repeated HBFS intro (runway >= 6 bars before Kanye!)
        #     and projects Stronger's clean Daft Punk chant into Be a Man (`next_chant_call_in`)!
        #   - Chorus 2 "on ya'" break b45 (avoids mushy tail), Chorus 4 "on ya'" break b97, tight Max Out b141!
        p_bm_st = data["plans"]["chant_bridge"]["be_a_man->stronger"]
        self.assertEqual(p_bm_st["recommended_style"], "next_chant_call_in", f"Expected Stronger chant projected into Be a Man, got {p_bm_st['recommended_style']}")
        self.assertGreaterEqual(p_bm_st["cue_in"]["runway_bars"], 6, f"Expected Stronger 4x HBFS intro runway >= 6b, got {p_bm_st['cue_in']}")
        st_arp = data["plans"]["arp_reentry"]["stronger->doin_it_right"]
        st_bars = [o["bar"] for o in st_arp["cue_outs"]]
        self.assertEqual(st_bars[0], 45, f"Expected Stronger Chorus 2 'on ya' early out b45, got {st_bars}")
        self.assertIn(97, st_bars, f"Expected Stronger Chorus 4 'on ya' break b97 in {st_bars}")
        self.assertEqual(st_bars[-1], 141, f"Expected Stronger tight Max Out b141 (no fade b142), got {st_bars}")

        # Doin' It Right x Beez -> Bitter Sweet: stay INSIDE the chant loop (Hook 1 b14 / Hook 2 b30 / Hook 3 b50),
        # NEVER exit outside the chant loop at b58 ("whole life")!
        beez_qh = data["plans"]["quick_hit"]["doin_it_right->bitter_sweet"]
        beez_bars = [o["bar"] for o in beez_qh["cue_outs"]]
        self.assertIn(14, beez_bars, f"Expected Beez early out after Hook 1 (b14), got {beez_bars}")
        self.assertIn(30, beez_bars, f"Expected Beez pre-2-Chainz out (b30), got {beez_bars}")
        self.assertIn(50, beez_bars, f"Expected Beez post-Hook-3 out (b50), got {beez_bars}")
        for sid in data["plans"]:
            for o in data["plans"][sid]["doin_it_right->bitter_sweet"]["cue_outs"]:
                self.assertNotEqual(o["bar"], 58, f"{sid} exited Beez outside chant loop at b58 ('whole life')!")

        # EVERY plan across ALL 6 strategies must end with a tight `max` (Maximal Out) gate (zero fade to silence!)
        for sid, pairs in data["plans"].items():
            for pair_key, plan in pairs.items():
                self.assertEqual(plan["cue_outs"][-1]["slot"], "max", f"{sid} {pair_key} missing maximal out: {plan['cue_outs']}")
                src = data["tracks"][plan["source_id"]]
                by_bar = {b["b"]: b for b in src["bars"]}
                max_bar_obj = by_bar[plan["cue_outs"][-1]["bar"]]
                if plan["source_id"] in ("die_hard", "cloud_atlas", "last_song_card", "global_deejays") or pair_key == "we_found_love->global_deejays":
                    continue
                self.assertTrue(
                    max_bar_obj["bk"] >= 0.30 or max_bar_obj["ch"] >= 0.30,
                    f"{sid} {pair_key} max out b{max_bar_obj['b']} faded to silence: {max_bar_obj}",
                )

        # Bitter Sweet Symphony:
        #   - Cue-In from Doin' It Right lands in the chill Beez string fade-in (b9..b14), NOT the off-beat b18 drum slam!
        #   - Cue-Outs NEVER cut mid-lyrics (b73 / b81 / b113 forbidden!) and stay on resolved D->A bars (b51 / b69 / b121)!
        self.assertIn(
            data["plans"]["chant_bridge"]["doin_it_right->bitter_sweet"]["cue_in"]["bar"],
            (9, 10, 13, 14),
            f"Expected Bitter Sweet chill string fade-in Cue-In (b9..14), got {data['plans']['chant_bridge']['doin_it_right->bitter_sweet']['cue_in']}",
        )
        for sid in data["plans"]:
            bs_outs = [o["bar"] for o in data["plans"][sid]["bitter_sweet->wonderwall"]["cue_outs"]]
            for bad_b in (52, 73, 81, 96, 108, 113):
                self.assertNotIn(bad_b, bs_outs, f"{sid} Bitter Sweet cut mid-lyrics/mid-loop at b{bad_b}: {bs_outs}")
            for b_num in bs_outs:
                self.assertEqual((b_num + 1 - 18) % 2, 0, f"{sid} Bitter Sweet exit b{b_num} is NOT on a resolved D->A chord loop!")

        # Wonderwall -> Two Weeks:
        #   - NEVER interrupt the iconic piano outro riff mid-way (b83..92)
        #   - SINGER-MOMENTUM PROTECTION: NEVER cut inside Verse 3 or Pre-chorus 2 (b43..58) once momentum restarts!
        #     Early exit must be right after Chorus 1 (b40 or b42), then ride to Outro 1 (b82) / max (b93)!
        #   - Gotye NEVER cuts at b99 (end of Verse 3 right into Chorus 2 "BUT YOU DIDN'T HAVE TO CUT ME OFF!")
        #   - Two Weeks -> We Found Love NEVER cuts mid-chorus/mid-verse (b27 / b51 / b83)!
        ww_plan = data["plans"]["chant_bridge"]["wonderwall->two_weeks"]
        for sid in data["plans"]:
            ww_outs = [o["bar"] for o in data["plans"][sid]["wonderwall->two_weeks"]["cue_outs"]]
            self.assertIn(ww_outs[0], (40, 42), f"{sid} Wonderwall early out should be right after Chorus 1 (b40/b42), got {ww_outs}")
            for bad_m in range(43, 59):
                self.assertNotIn(bad_m, ww_outs, f"{sid} Wonderwall violated singer momentum in Verse 3/Pre-chorus 2 at b{bad_m}: {ww_outs}")
            for bad_r in range(83, 93):
                self.assertNotIn(bad_r, ww_outs, f"{sid} Wonderwall interrupted iconic piano outro riff at b{bad_r}: {ww_outs}")
        self.assertEqual(ww_plan["cue_outs"][-1]["bar"], 93, f"Expected Wonderwall max out after complete outro riff (b93), got {ww_plan['cue_outs']}")

        for sid in data["plans"]:
            if "gotye_splice->teardrop" in data["plans"][sid]:
                g_outs = [o["bar"] for o in data["plans"][sid]["gotye_splice->teardrop"]["cue_outs"]]
                self.assertNotIn(99, g_outs, f"{sid} Gotye violated singer momentum cutting Verse 3->Chorus 2 at b99: {g_outs}")

        tw_plan = data["plans"]["chant_bridge"]["two_weeks->we_found_love"]
        self.assertIsNotNone(tw_plan.get("silence_out"), "Expected optional non-default ride-to-silence on Two Weeks")
        self.assertNotEqual(tw_plan["default_out_slot"], "silence")
        tw_cb_bars = [o["bar"] for o in tw_plan["cue_outs"]]
        self.assertEqual(tw_cb_bars[0], 39, f"Expected Two Weeks early out on 'Mouth open, you're HIGH' (b39), got {tw_cb_bars}")
        self.assertTrue(any(b in tw_cb_bars for b in (71, 72)), f"Expected Two Weeks mid out on 'Mouth open, you're HIGH' (b71/b72), got {tw_cb_bars}")
        for sid in data["plans"]:
            tw_outs = [o["bar"] for o in data["plans"][sid]["two_weeks->we_found_love"]["cue_outs"]]
            self.assertEqual(tw_outs[0], 39, f"{sid} Two Weeks early out should be b39 ('high'), got {tw_outs}")
            for bad_b in (27, 35, 51, 83, 87):
                self.assertNotIn(bad_b, tw_outs, f"{sid} Two Weeks cut mid-chorus/mid-verse at b{bad_b}: {tw_outs}")

        # Always Forever x Freek-A-Leek: main out right after last YOLANDA (b97), max out on bare outro chant (b100)!
        af_key = next((k for k in data["plans"]["chant_bridge"] if k.startswith("always_forever_freek->")), None)
        if af_key:
            af_outs = [(o["slot"], o["bar"]) for o in data["plans"]["chant_bridge"][af_key]["cue_outs"]]
            af_bars = [b for _, b in af_outs]
            self.assertIn(97, af_bars, f"Expected Always Forever post-YOLANDA exit b97 in {af_outs}")
            self.assertEqual(af_bars[-1], 100, f"Expected Always Forever outro-chant max exit b100 in {af_outs}")

        # We Found Love -> Always Forever: post-build exits at Chorus 1 build (b50 on arp_reentry/energy_drop)
        # and after the last Chorus 3 build (b110 across chant_bridge/arp_reentry/energy_drop)!
        wfl_cb = [o["bar"] for o in data["plans"]["chant_bridge"]["we_found_love->always_forever_freek"]["cue_outs"]]
        wfl_ed = [o["bar"] for o in data["plans"]["energy_drop"]["we_found_love->always_forever_freek"]["cue_outs"]]
        wfl_arp = [o["bar"] for o in data["plans"]["arp_reentry"]["we_found_love->always_forever_freek"]["cue_outs"]]
        self.assertIn(50, wfl_ed, f"Expected We Found Love Chorus 1 post-build exit b50 in energy_drop {wfl_ed}")
        self.assertIn(50, wfl_arp, f"Expected We Found Love Chorus 1 post-build exit b50 in arp_reentry {wfl_arp}")
        self.assertIn(110, wfl_cb, f"Expected We Found Love last post-build exit b110 in chant_bridge {wfl_cb}")
        self.assertIn(110, wfl_arp, f"Expected We Found Love last post-build exit b110 in arp_reentry {wfl_arp}")

        # We Found Love must never enter on dead-silent bar 1
        for sid in data["plans"]:
            if "two_weeks->we_found_love" in data["plans"][sid]:
                self.assertGreaterEqual(data["plans"][sid]["two_weeks->we_found_love"]["cue_in"]["bar"], 2)

        # Rule violation recorded (2027-01-01): Stronger b97 ("That's how long I been on ya'")
        # must NEVER have a pickup_cut_sec that chops off "ya'"!
        st_b97 = next(b for b in data["tracks"]["stronger"]["bars"] if b["b"] == 97)
        self.assertEqual(
            st_b97.get("pks", 0.0), 0.0,
            f"Rule violation: Stronger b97 must not mute 'ya' via pickup_cut_sec={st_b97.get('pks')}",
        )

        # Verify Blue Monday × Kylie cue-out ladder (Mashup Hook Completion Rule):
        # early b108 (skip Kylie), mid b128 (right after 'I just can't get you out of my head', right before
        # 'Won't you stay' — NEVER b116 right after 'La la la'!), default max b140 ('forever and ever')!
        for sid in data["plans"]:
            p_bm_atc = data["plans"][sid]["blue_monday->around_the_world"]
            bm_out_bars = [o["bar"] for o in p_bm_atc["cue_outs"]]
            self.assertNotIn(116, bm_out_bars, f"{sid} Rule violation: Blue Monday × Kylie must never exit early at b116")
            self.assertEqual(bm_out_bars, [108, 128, 140], f"{sid} Blue Monday × Kylie outs unexpected: {bm_out_bars}")
            self.assertEqual(p_bm_atc["default_out_slot"], "max")

            # Rule violation recorded (2027-01-01): Sweet Dreams -> Blue Monday must NEVER drop cold
            # onto lyrics at b73 ('How does it feel') without spacious arp runway before lyrics!
            p_sw_bm = data["plans"][sid]["sweet_dreams->blue_monday"]
            bm_in = p_sw_bm["cue_in"]["bar"]
            self.assertLessEqual(
                bm_in, 67,
                f"{sid} Rule violation: Sweet Dreams -> Blue Monday entered at b{bm_in} (too close/on lyrics b73 — must establish arp first!)",
            )
            self.assertGreaterEqual(
                p_sw_bm["cue_in"]["runway_bars"], 5,
                f"{sid} Rule violation: Sweet Dreams -> Blue Monday needs >= 5 bars of arp runway before lyrics",
            )

        # Rule violation recorded (2027-01-01): Global Deejays -> Always Forever must NEVER cut off
        # singers during final "San Francisco" (b119..b124 — forbidden negative example: b121!).
        # Max exit MUST finish "San Francisco" completely (>= b125, lead_norm == 0.0).
        if "global_deejays" in data["tracks"]:
            gd_bars = {b["b"]: b for b in data["tracks"]["global_deejays"]["bars"]}
            for sid in data["plans"]:
                if "global_deejays->always_forever_freek" in data["plans"][sid]:
                    p_gd_af = data["plans"][sid]["global_deejays->always_forever_freek"]
                    gd_out_bars = [o["bar"] for o in p_gd_af["cue_outs"]]
                    for forbidden_bar in range(119, 125):
                        self.assertNotIn(
                            forbidden_bar, gd_out_bars,
                            f"{sid} Rule violation: Global Deejays must never cut off 'San Francisco' at b{forbidden_bar}",
                        )
                    max_out = next(o for o in p_gd_af["cue_outs"] if o["slot"] == "max")
                    self.assertGreaterEqual(max_out["bar"], 125, f"{sid} Global Deejays max out must be >= b125 (post-San Francisco)")
                    self.assertEqual(gd_bars[max_out["bar"]]["ld"], 0.0, f"{sid} Global Deejays max out b{max_out['bar']} still has active vocals!")
                if "we_found_love->global_deejays" in data["plans"][sid]:
                    p_wg = data["plans"][sid]["we_found_love->global_deejays"]
                    self.assertNotEqual(
                        p_wg["recommended_style"], "spacious_silence",
                        f"{sid} We Found Love -> Global Deejays (128->130.4 BPM) must not insert needless spacious_silence",
                    )
                    wg_bars = [o["bar"] for o in p_wg["cue_outs"]]
                    self.assertNotIn(
                        126, wg_bars,
                        f"{sid} RULE VIOLATION: We Found Love -> Global Deejays must NEVER cut Rihanna mid-'place' at b126! outs={wg_bars}",
                    )
                    wg_max = next(o for o in p_wg["cue_outs"] if o["slot"] == "max")
                    self.assertGreaterEqual(
                        wg_max["bar"], 127,
                        f"{sid} We Found Love -> Global Deejays max out must wait until 'place' finishes (>= b127), got b{wg_max['bar']}",
                    )

        # Split Girls & Be a Man:
        #   - Girls (standalone) has early out at Chorus 3 snare->bass drop (b57, with Pon de Floor call-in!)
        #     and mid out at pre-Verse-3 (b65) -> Be a Man (b1 marching snare or b5 vocals)!
        #   - Be a Man (standalone) transitions cleanly into Stronger!
        self.assertIn("girls", data["tracks"])
        self.assertIn("be_a_man", data["tracks"])
        for sid in data["plans"]:
            p_gb = data["plans"][sid]["girls->be_a_man"]
            g_bars = [o["bar"] for o in p_gb["cue_outs"]]
            self.assertEqual(g_bars[0], 57, f"{sid} Girls first out should be Chorus 3 snare drop b57, got {g_bars}")
            self.assertIn(65, g_bars, f"{sid} Girls missing pre-Verse 3 (b65): {g_bars}")
            self.assertIn(p_gb["cue_in"]["bar"], (1, 2, 5), f"{sid} Be a Man Cue-In b{p_gb['cue_in']['bar']} unexpected!")
            p_bs = data["plans"][sid]["be_a_man->stronger"]
            self.assertEqual(p_bs["cue_outs"][-1]["slot"], "max")
            self.assertEqual(p_bs["cue_outs"][-1]["bar"], 90, f"{sid} Be a Man max out should finish final button chord at b90, got {p_bs['cue_outs']}")
        self.assertEqual(
            data["plans"]["arp_reentry"]["girls->be_a_man"]["recommended_style"],
            "next_chant_call_in",
            "Expected Pon de Floor call-in transition on Girls (b57) -> Be a Man (b1)",
        )

        # Verify 1-2 word verse pickup erasure on Doin' It Right x Beez ("Man, I'm" on b62, "Man, I" on b14, "Okay now" on b30)!
        beez_by_bar = {b["b"]: b for b in data["tracks"]["doin_it_right"]["bars"]}
        for bn, expect_sub in ((14, "Man"), (30, "Okay"), (50, "Damn"), (62, "Man")):
            self.assertGreater(beez_by_bar[bn].get("pks", 0), 0.0, f"Expected pickup cut timestamp on doin_it_right b{bn}")
            self.assertIn(expect_sub, beez_by_bar[bn].get("pk", ""), f"Expected {expect_sub!r} pickup on doin_it_right b{bn}, got {beez_by_bar[bn]}")

        # Every track full + 2-stem (bed + arp) audio file must exist
        for nid, tr in data["tracks"].items():
            self.assertTrue((pg_dir / tr["audio"]).is_file(), f"Missing audio for {nid}")
            self.assertTrue((pg_dir / tr["bed_audio"]).is_file(), f"Missing bed_audio for {nid}")
            self.assertTrue((pg_dir / tr["arp_audio"]).is_file(), f"Missing arp_audio for {nid}")
            if nid != "last_song_card":
                self.assertGreater(len(tr["bars"]), 10)

        # Every showcase clip must exist and have non-zero size
        for clip in data["showcase"]:
            p = pg_dir / clip["audio"]
            self.assertTrue(p.is_file() and p.stat().st_size > 10_000, f"Bad showcase clip {clip['id']}")

        # Right Here Right Now -> Sweet Dreams must land in the Technologic synth part (bars 2..9), NOT Window/Wall (10..15)
        for sid in ("chant_bridge", "vocal_breath", "energy_drop", "phrase_snap"):
            p = data["plans"][sid]["right_here_right_now->sweet_dreams"]
            self.assertLessEqual(
                p["cue_in"]["bar"], 9,
                f"{sid} picked Sweet Dreams bar {p['cue_in']['bar']} (Window/Wall) instead of synth/Technologic part!",
            )

        # Verify 1-word pickup ownership on real Continuous Mix tracks:
        # Girls b65 ("It's" -> Verse 3) & Stronger b91 ("Work" -> b92) have pickup_cut_sec > 0 and mw == 0!
        girls_bdir = Path("/mnt/storage/holmes-tmp/cue-playground-bounces/girls_be_a_man")
        if (girls_bdir / "bounce.json").is_file():
            g_tr = cue_points.analyze_bounced_track("girls_be_a_man", "Girls", girls_bdir)
            b65 = g_tr.bar_by_num(65)
            self.assertIsNotNone(b65)
            self.assertGreater(b65.pickup_cut_sec, b65.wav_start, "Expected Girls b65 1-word pickup ('It's') timestamp!")
            self.assertFalse(b65.mid_word_cut)
            self.assertFalse(b65.mid_line_cut)

        # Vanilla TLC — No Scrubs (Cat Meow Formant Talker, WHOLE SONG, Single Toms cats dating app)
        # followed by spacious silence into We Found Love meow build, Global Deejays (meow bassline +
        # Sideshow world cities), 4-bar unvocoded Booty -> Always Forever, spacious silence -> Cloud Atlas,
        # and pure black closing card ("This is the last song, no mics, thank you so much!")!
        self.assertIn("no_scrubs", data["tracks"])
        self.assertIn("global_deejays", data["tracks"])
        self.assertIn("cloud_atlas", data["tracks"])
        self.assertIn("last_song_card", data["tracks"])
        main_nodes = data["sets"][0]["nodes"]
        self.assertEqual(
            main_nodes,
            [
                "die_hard", "strange_days_rhrn", "sweet_dreams", "blue_monday",
                "around_the_world", "stronger", "doin_it_right", "bitter_sweet",
                "wonderwall", "long_drive", "two_weeks", "all_of_the_lights",
                "no_scrubs", "we_found_love", "global_deejays", "always_forever_freek",
                "cloud_atlas", "last_song_card",
            ],
        )
        # Stage theme assignments
        self.assertEqual(data["tracks"]["around_the_world"]["stage_theme"], "rio")
        self.assertEqual(data["tracks"]["no_scrubs"]["stage_theme"], "toms")
        self.assertEqual(data["tracks"]["global_deejays"]["stage_theme"], "sideshow")
        self.assertEqual(data["tracks"]["last_song_card"]["stage_theme"], "black")
        # Spacious transitions & 4-bar dry Booty -> Always Forever bridge
        self.assertEqual(data["plans"]["chant_bridge"]["no_scrubs->we_found_love"]["recommended_style"], "spacious_silence")
        self.assertEqual(data["plans"]["chant_bridge"]["no_scrubs->we_found_love"]["default_out_slot"], "max")
        self.assertEqual(data["plans"]["chant_bridge"]["no_scrubs->we_found_love"]["cue_in"]["bar"], 2)
        self.assertEqual(data["plans"]["chant_bridge"]["we_found_love->global_deejays"]["recommended_style"], "short_blend")
        self.assertEqual(data["plans"]["chant_bridge"]["global_deejays->always_forever_freek"]["recommended_style"], "booty_dry_to_vocoded")
        self.assertEqual(data["plans"]["chant_bridge"]["always_forever_freek->cloud_atlas"]["recommended_style"], "spacious_silence")
        self.assertEqual(data["plans"]["chant_bridge"]["cloud_atlas->last_song_card"]["recommended_style"], "spacious_silence")
        af_tr = data["tracks"]["always_forever_freek"]
        self.assertTrue(af_tr.get("booty_bridge_audio"))
        self.assertTrue((pg_dir / af_tr["booty_bridge_audio"]).is_file())
        self.assertGreater(af_tr.get("booty_bridge_dur", 0.0), 10.5)
        for clip_name in (
            "strat-noscrubs-silence-wfl-meow.mp3",
            "strat-wfl-global-deejays-meow.mp3",
            "strat-global-booty-dry-always.mp3",
            "strat-always-silence-cloud-atlas.mp3",
        ):
            self.assertTrue((pg_dir / "examples" / clip_name).is_file(), f"Missing showcase clip {clip_name}")
        # Verify "We gon' make it through" closing mic exists in both Die Hard & Cloud Atlas song.json
        for sname, spk in (
            ("Die Hard (1988) — Tell Her John Said Sorry", "c"),
            ("Cloud Atlas (2012) — Someone Already Does", "d"),
        ):
            sj = json.loads((Path("/mnt/storage/holmes-karaoke/Karaoke/Songs") / sname / "song.json").read_text())
            caps = [c for c in sj.get("captions", []) if c.get("speaker") == spk and "make it through" in c.get("en", "").lower()]
            self.assertTrue(caps, f"Missing 'We gon\\' make it through' mic {spk} on {sname}")

        # Keep existing wfl -> no_scrubs & no_scrubs -> always_forever checks intact
        p_wfl_ns = data["plans"]["chant_bridge"]["we_found_love->no_scrubs"]
        self.assertEqual(p_wfl_ns["cue_in"]["bar"], 2)
        p_ns_af = data["plans"]["chant_bridge"]["no_scrubs->always_forever_freek"]
        self.assertLessEqual(p_ns_af["cue_outs"][-1]["bar"], 84)

        # Stronger -> Doin' It Right: 4-measure DRY/UNTUNED 'Doin' It Right' call-in over Stronger's
        # final 4 bars, turning ON the tuned Daft Punk vocoder at Doin' It Right Bar 3!
        self.assertTrue((pg_dir / "audio/doin_it_right_callin.mp3").is_file())
        self.assertTrue((pg_dir / "examples/strat-stronger-doinitright-dry-callin.mp3").is_file())
        self.assertTrue((pg_dir / "examples/strat-wonderwall-longdrive.mp3").is_file())
        self.assertTrue((pg_dir / "examples/strat-strangedays-sweet.mp3").is_file())
        for sid in data["plans"]:
            p_sd = data["plans"][sid]["stronger->doin_it_right"]
            self.assertEqual(p_sd["recommended_style"], "next_chant_call_in")
            self.assertEqual(p_sd["cue_in"]["bar"], 3)
            p_wl = data["plans"][sid]["wonderwall->long_drive"]
            self.assertEqual(p_wl["cue_in"]["bar"], 2)

        # Teardrop (Soulja Boy V3) -> All Of The Lights (Crank That Horns):
        self.assertIn("teardrop", data["tracks"])
        self.assertIn("all_of_the_lights", data["tracks"])
        self.assertEqual(data["tracks"]["teardrop"]["mic_chants"].get("B"), "crank-that")
        self.assertEqual(data["tracks"]["all_of_the_lights"]["mic_chants"].get("B"), "crank-that")
        aotl_tr = data["tracks"]["all_of_the_lights"]
        self.assertTrue(aotl_tr.get("ramp_bridge_audio"))
        self.assertTrue((pg_dir / aotl_tr["ramp_bridge_audio"]).is_file())
        self.assertGreater(aotl_tr.get("ramp_shout_sec", 0.0), 30.0)
        self.assertGreater(aotl_tr.get("ramp_bridge_dur", 0.0), aotl_tr["ramp_shout_sec"] + 0.9)
        self.assertTrue((pg_dir / "examples/strat-teardrop-ramp-aotl.mp3").is_file())
        self.assertTrue((pg_dir / "examples/style-ab-teardrop-ramp-aotl.mp3").is_file())
        self.assertTrue((pg_dir / "examples/strat-beaman-teardrop-callin.mp3").is_file())
        self.assertTrue((pg_dir / "examples/strat-aotl-stronger.mp3").is_file())
        self.assertTrue((pg_dir / "examples/style-ab-aotl-stronger-workit.mp3").is_file())
        st_tr = data["tracks"]["stronger"]
        self.assertTrue(st_tr.get("workit_bridge_audio"))
        self.assertTrue((pg_dir / st_tr["workit_bridge_audio"]).is_file())
        self.assertGreater(st_tr.get("workit_vocoder_sec", 0.0), 13.0)
        self.assertGreater(st_tr.get("workit_bridge_dur", 0.0), st_tr["workit_vocoder_sec"] + 4.0)
        for sid in data["plans"]:
            p_bt = data["plans"][sid]["be_a_man->teardrop"]
            self.assertEqual(p_bt["cue_in"]["bar"], 2, f"{sid} Teardrop should start at Bar 2 epic Massive Attack intro, got {p_bt['cue_in']}")
            self.assertEqual(p_bt["recommended_style"], "space_cut")
            p_ta = data["plans"][sid]["teardrop->all_of_the_lights"]
            self.assertEqual(p_ta["recommended_style"], "chant_ramp_shout_drop")
            self.assertEqual(p_ta["cue_in"]["bar"], 2)
            self.assertIn("crank-that", p_ta["shared_chants"])
            p_as = data["plans"][sid]["all_of_the_lights->stronger"]
            self.assertEqual(p_as["recommended_style"], "work_it_hihat_surprise")
            self.assertEqual(p_as["cue_in"]["bar"], 8)
            as_bars = [o["bar"] for o in p_as["cue_outs"]]
            self.assertEqual(as_bars[0], 33, f"{sid} All Of The Lights early out expected b33, got {as_bars}")
            self.assertEqual(as_bars[-1], 85, f"{sid} All Of The Lights max out expected b85, got {as_bars}")
            if "all_of_the_lights->no_scrubs" in data["plans"][sid]:
                p_an = data["plans"][sid]["all_of_the_lights->no_scrubs"]
                self.assertEqual(
                    p_an["recommended_style"], "clean_cut",
                    f"{sid} AOTL->No Scrubs must use clean_cut (<=1 beat silence, no spacious_silence!), got {p_an['recommended_style']}"
                )
                an_bars = [o["bar"] for o in p_an["cue_outs"]]
                for b_num in an_bars:
                    self.assertNotIn(
                        b_num, (30, 31, 32, 33, 34, 35),
                        f"{sid} AOTL->No Scrubs RULE VIOLATION: cut during active vocals at b{b_num}! outs={an_bars}"
                    )
                self.assertGreaterEqual(an_bars[-1], 85, f"{sid} AOTL->No Scrubs max out must wait until Elton finishes (b85+), got {an_bars}")
            if "around_the_world->stronger" in data["plans"][sid]:
                p_atcs = data["plans"][sid]["around_the_world->stronger"]
                atcs_bars = [o["bar"] for o in p_atcs["cue_outs"]]
                for banned_b in (106, 107, 108, 109, 110):
                    self.assertNotIn(
                        banned_b, atcs_bars,
                        f"{sid} ATC->Stronger RULE VIOLATION: b{banned_b} cuts off 'La la la' chorus! outs={atcs_bars}"
                    )
            if "wonderwall->long_drive" in data["plans"][sid]:
                p_wl_chk = data["plans"][sid]["wonderwall->long_drive"]
                wl_bars = [o["bar"] for o in p_wl_chk["cue_outs"]]
                for banned_b in (75, 76):
                    self.assertNotIn(
                        banned_b, wl_bars,
                        f"{sid} Wonderwall->Long Drive RULE VIOLATION: b{banned_b} chops mid-Outro-Refrain! outs={wl_bars}"
                    )
            if "bitter_sweet->wonderwall" in data["plans"][sid]:
                p_bw = data["plans"][sid]["bitter_sweet->wonderwall"]
                self.assertGreaterEqual(
                    p_bw["cue_in"]["runway_bars"], 2,
                    f"{sid} Bitter Sweet->Wonderwall Pitch-Reference Rule violation: runway_bars={p_bw['cue_in']['runway_bars']} < 2 (singer needs guitar key-cue before 'Today'!)"
                )
                bw_bars = [o["bar"] for o in p_bw["cue_outs"]]
                self.assertNotIn(
                    69, bw_bars,
                    f"{sid} Bitter Sweet->Wonderwall RULE VIOLATION: b69 cuts off 'No change, I can\\'t change' pickup! outs={bw_bars}"
                )
                self.assertIn(85, bw_bars, f"{sid} Bitter Sweet->Wonderwall expected resolved D->A post-'No change' climax exit b85, got {bw_bars}")

        # Zero mid-word cuts across all planned default/early/main Cue-Outs (except final bar or audio-silent / downbeat-drop landings)
        for sid, pairs in data["plans"].items():
            for pair_key, plan in pairs.items():
                src = data["tracks"][plan["source_id"]]
                by_bar = {b["b"]: b for b in src["bars"]}
                max_bar = src["bars"][-1]["b"]
                for out in plan["cue_outs"]:
                    if out["bar"] < max_bar and plan["source_id"] != "two_weeks" and "downbeat drop" not in out.get("reason", ""):
                        self.assertEqual(
                            by_bar[out["bar"]]["mw"], 0,
                            f"{sid} {pair_key} selected mid-word cut at bar {out['bar']}",
                        )

    def test_pitch_reference_and_chant_monotonicity_rules(self) -> None:
        # Chant Progression Monotonicity Rule: once a borrowed chant is vocoded, never revert dry
        self.assertFalse(cue_points.allow_dry_chant_reversion(chant_already_vocoded=True))
        self.assertTrue(cue_points.allow_dry_chant_reversion(chant_already_vocoded=False))
        # Harmonic Key-Clash Carry Ban: never carry Gb major robots over E Mixolydian / A major strings
        self.assertFalse(cue_points.allow_pitched_robot_carry("Gb major", "E Mixolydian"))
        self.assertFalse(cue_points.allow_pitched_robot_carry("Gb major", "A major"))
        self.assertTrue(cue_points.allow_pitched_robot_carry("Eb minor", "Gb major"))
        self.assertTrue(cue_points.allow_pitched_robot_carry("E Mixolydian", "A major"))
        # Pitch-Reference / Key-Cue Entry Rule: sung tracks require >= 2 bars harmonic cue
        self.assertGreaterEqual(cue_points.min_pitch_cue_runway_bars("wonderwall"), 2)
        self.assertEqual(cue_points.min_pitch_cue_runway_bars("die_hard"), 0)

        # Synthetic bitter_sweet -> wonderwall verification (b69 banned, b51/b85/b125 resolved D->A allowed, runway >= 2)
        bs = _make_synthetic_song("bitter_sweet", bpm=85.7, n_bars=128, chants=["beez"])
        for b_num in (51, 85, 125):
            bf = bs.bar_by_num(b_num)
            if bf is not None:
                bf.mid_word_cut = False
                bf.mid_line_cut = False
        ww = _make_synthetic_song("wonderwall", bpm=88.2, n_bars=95, intro_bars=8, dead_intro_bars=0, chants=["beez"])
        plan = cue_points.plan_transition(bs, ww, "chant_bridge")
        out_bars = [o.bar for o in plan.cue_outs]
        self.assertNotIn(69, out_bars, "b69 must be banned (chops 'No change' pickup)")
        self.assertIn(51, out_bars)
        self.assertIn(85, out_bars)
        self.assertGreaterEqual(plan.cue_in.runway_bars, 2)


if __name__ == "__main__":
    unittest.main()
