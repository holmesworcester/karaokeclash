"""Unit and real-library integration tests for linux-four/oke_graph.py and scripts/oke-graph."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "linux-four"))

import oke_graph  # noqa: E402


TMP_BASE = Path("/mnt/storage/holmes-tmp")
if TMP_BASE.is_dir():
    tempfile.tempdir = str(TMP_BASE)


INLINE_SINGLE_FILE = """\
status = star
tags = prototype, inline

mix "Single-File Inline Mix"
  start = intro_groove
  description = "Self-contained single-file graph with inline .oke blocks and remerge"

node intro_groove "Intro Groove"
  role = opener
  difficulty = canonical
  bpm = 124
  key = "A minor"
  duration = 3:30
  hold = bars 1..8
  teaches = milkshake, get-low
  oke
    A leads IntroSong.full
      drums = -10 dB
    B loops "my milkshake" in Milkshake every 4 bars
      carrier = "synth bass"
      align downbeat

  * -> branch_a "Bright Lift"
      feel = ramp
      over = 4 bars
      carry = milkshake

  -> branch_b "Parallel Lift"
      feel = cut
      carry = milkshake, get-low

node branch_a "Branch A"
  role = groove
  difficulty = canonical
  bpm = 126
  key = "C major"
  duration = 3:00
  cast = AB
  chants = milkshake

  -> finale "Remerge A"
      feel = ramp
      over = 4 bars
      carry = milkshake

node branch_b "Branch B"
  role = groove
  difficulty = accessible
  bpm = 124
  key = "A major"
  duration = 3:10
  cast = ABCD
  chants = milkshake, get-low

  -> finale "Remerge B"
      feel = cut
      carry = milkshake

node finale "Grand Finale"
  role = closer
  difficulty = challenging
  bpm = 125
  key = "E minor"
  duration = 4:00
  cast = ABCD
  chants = milkshake, get-low
  expect
    max_bpm_ratio = 1.10
    max_camelot = 3
    require_warmed = milkshake
    cast_min = 2

variation path_a "Path A"
  pick intro_groove = branch_a

variation path_b "Path B"
  pick intro_groove = branch_b
"""


class TestMusicTheoryHelpers(unittest.TestCase):
    def test_camelot_and_harmonic_relations(self):
        self.assertEqual(oke_graph.camelot_code("C minor"), "5A")
        self.assertEqual(oke_graph.camelot_code("Eb minor"), "2A")
        self.assertEqual(oke_graph.camelot_code("Gb major"), "2B")
        self.assertEqual(oke_graph.camelot_code("E Mixolydian"), "11B")
        self.assertEqual(oke_graph.camelot_code("A major"), "11B")

        # Relative major/minor = 0 distance
        dist, rel = oke_graph.harmonic_distance("Eb minor", "Gb major")
        self.assertEqual((dist, rel), (0, "relative_key"))

        # Modal pitch-collection equivalence: E Mixolydian -> A major
        dist, rel = oke_graph.harmonic_distance("E Mixolydian", "A major")
        self.assertEqual((dist, rel), (0, "same_key"))

        # Parallel major/minor = parallel_lift
        dist, rel = oke_graph.harmonic_distance("A minor", "A major")
        self.assertEqual((dist, rel), (1, "parallel_lift"))

        # Adjacent fifth
        dist, rel = oke_graph.harmonic_distance("D minor", "A minor")
        self.assertEqual((dist, rel), (1, "adjacent_fifth"))

    def test_tempo_comparison_half_and_double_time(self):
        # Genuine double-time: 76.9 -> 150.0 (76.9 * 2 = 153.8, ~2.5% diff)
        ratio, pct, rel = oke_graph.tempo_comparison(76.92, 150.0)
        self.assertEqual(rel, "double_time")
        self.assertLess(pct, 3.0)
        self.assertLess(ratio, 1.03)

        # Genuine half-time: 150.0 -> 75.0
        ratio, pct, rel = oke_graph.tempo_comparison(150.0, 75.0)
        self.assertEqual(rel, "half_time")
        self.assertAlmostEqual(pct, 0.0, places=2)

        # Wide non-double-time jump: 88.2 -> 130.4 must NOT falsely report double_time
        ratio, pct, rel = oke_graph.tempo_comparison(88.2, 130.4)
        self.assertEqual(rel, "direct")
        self.assertGreater(pct, 40.0)


class TestParsingAndMultiFile(unittest.TestCase):
    def test_single_file_inline_oke_parsing_and_audit(self):
        graph = oke_graph.parse_graph(INLINE_SINGLE_FILE)
        self.assertEqual(graph.status, "star")
        self.assertEqual(graph.tags, ["prototype", "inline"])
        self.assertEqual(graph.start, "intro_groove")
        self.assertEqual(len(graph.nodes), 4)
        self.assertEqual(len(graph.variations), 2)

        report = oke_graph.audit_graph(graph, library=None)
        self.assertTrue(report.ok, [d.to_dict() for d in report.errors])
        self.assertEqual(len(report.warnings), 0, [d.to_dict() for d in report.warnings])

        intro = report.nodes["intro_groove"]
        self.assertTrue(intro.oke_valid)
        self.assertEqual(intro.cast, "AB")
        self.assertEqual(intro.stage_layout, "versus")
        self.assertIn("milkshake", intro.chants)
        self.assertEqual(intro.hold_bars, 8)

        self.assertEqual(len(report.remerges), 1)
        self.assertEqual(report.remerges[0].node_id, "finale")
        self.assertEqual(report.remerges[0].status, "ok")
        self.assertIn("milkshake", report.remerges[0].warmed_guaranteed)

    def test_invalid_inline_oke_is_rejected(self):
        bad = """\
mix "Bad Inline"
  start = a

node a "Broken .oke"
  bpm = 120
  key = "C major"
  oke
    this is not valid oke syntax at all
"""
        report = oke_graph.audit_graph(oke_graph.parse_graph(bad))
        self.assertFalse(report.ok)
        self.assertTrue(any(d.code == "invalid_inline_oke" for d in report.errors))

    def test_multifile_include_and_external_arrangement(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Create a real external .oke arrangement
            (root / "opener.oke").write_text(
                'A leads OpenerSong.full\n'
                '  drums = -10 dB\n'
                'B loops "my milkshake" in Milkshake every 4 bars\n'
                '  carrier = "synth bass"\n'
                '  align downbeat\n',
                encoding="utf-8",
            )
            # Create an included sub-graph file
            (root / "closer_sub.oke").write_text(
                'node closer "Closer"\n'
                '  bpm = 122\n'
                '  key = "C major"\n'
                '  cast = AB\n'
                '  role = closer\n'
                '  difficulty = canonical\n',
                encoding="utf-8",
            )
            main_path = root / "set.oke"
            main_path.write_text(
                'mix "Multi-File Mix"\n'
                '  start = opener\n'
                'import OpenerArr from "opener.oke"\n'
                'include "closer_sub.oke"\n'
                'node opener "Opener"\n'
                '  use OpenerArr\n'
                '  bpm = 120\n'
                '  key = "A minor"\n'
                '  role = opener\n'
                '  difficulty = canonical\n'
                '  -> closer "To Closer"\n'
                '      feel = ramp\n'
                '      over = 4 bars\n',
                encoding="utf-8",
            )
            graph = oke_graph.load_graph(main_path)
            report = oke_graph.audit_graph(graph)
            self.assertTrue(report.ok, [d.to_dict() for d in report.errors])
            self.assertEqual(report.nodes["opener"].cast, "AB")
            self.assertIn("milkshake", report.nodes["opener"].chants)
            self.assertIn("closer", report.nodes)


class TestStructuralAndCoherenceChecks(unittest.TestCase):
    def test_structural_errors_caught(self):
        # Missing default on fork + unreachable node + unknown target
        bad = """\
mix "Broken Structure"
  start = a

node a "A"
  bpm = 120
  key = "A minor"
  -> b "To B"
  -> c "To C"

node b "B"
  bpm = 120
  key = "A minor"
  -> ghost "Missing"

node c "C"
  bpm = 120
  key = "A minor"

node orphan "Orphan"
  bpm = 120
  key = "A minor"
"""
        report = oke_graph.audit_graph(oke_graph.parse_graph(bad))
        codes = {d.code for d in report.errors}
        self.assertIn("missing_fork_default", codes)
        self.assertIn("unknown_edge_target", codes)
        self.assertIn("unreachable_node", codes)

    def test_unbounded_cycle_rejected_while_splice_allowed(self):
        cyclic = """\
mix "Cyclic"
  start = a

node a "A"
  bpm = 120
  key = "A minor"
  -> b "to B"
      feel = ramp

node b "B"
  bpm = 120
  key = "A minor"
  -> a "loop forever"
      feel = ramp
"""
        report = oke_graph.audit_graph(oke_graph.parse_graph(cyclic))
        self.assertTrue(any(d.code == "unbounded_cycle" for d in report.errors))

        spliced = """\
mix "Bounded Splice"
  start = main

node main "Main Track"
  bpm = 130
  key = "Gb major"
  cast = ABCD
  -> det "Bridge Splice"
      feel = splice
      return = main
      key_shift = dramatic
  * -> end "Exit"
      feel = ramp
      over = 4 bars
      key_shift = dramatic

node det "Bridge Detour"
  bpm = 130
  key = "D minor"
  cast = ABCD
  role = splice

node end "Closer"
  bpm = 126
  key = "C major"
  cast = ABCD
  role = closer

variation with_splice "With Splice"
  pick main = det
  pick main@return = end
"""
        rep = oke_graph.audit_graph(oke_graph.parse_graph(spliced))
        self.assertTrue(rep.ok, [d.to_dict() for d in rep.errors])
        paths = oke_graph.enumerate_paths(rep)
        self.assertEqual(len(paths), 2)
        resolved = oke_graph.resolve_path(rep, variation="with_splice")
        self.assertEqual([s.node_id for s in resolved.steps], ["main", "det", "main", "end"])
        self.assertTrue(resolved.steps[2].is_splice_return)

    def test_tempo_shock_cold_challenging_cast_whiplash_and_remerge_contract(self):
        harsh = """\
mix "Harsh Mix"
  start = open

node open "Opener"
  bpm = 126
  key = "C minor"
  cast = A
  role = opener
  difficulty = canonical

  * -> fast_drop "Harsh Drop"
      feel = sharp
  -> slow_side "Slow Side"
      feel = loose

node fast_drop "Fast Rap Cold Drop"
  bpm = 90
  key = "E major"
  cast = ABCD
  difficulty = challenging
  lyric_pace = fast
  chants = hbfs

  -> join "To Join"
      feel = ramp

node slow_side "Slow Side"
  bpm = 80
  key = "D minor"
  cast = A
  difficulty = canonical

  -> join "To Join"
      feel = ramp

node join "Join"
  bpm = 125
  key = "A minor"
  cast = ABCD
  expect
    max_bpm_ratio = 1.20
    require_warmed = milkshake
    cast_min = 2
"""
        rep = oke_graph.audit_graph(oke_graph.parse_graph(harsh))
        err_codes = {d.code for d in rep.errors}
        warn_codes = {d.code for d in rep.warnings}
        self.assertIn("sharp_tempo_shock", err_codes)
        self.assertIn("remerge_bpm_contract", err_codes)
        self.assertIn("remerge_warmup_contract", err_codes)
        self.assertIn("remerge_cast_min", err_codes)
        self.assertIn("cold_challenging_drop", warn_codes)
        self.assertIn("cast_whiplash", warn_codes)
        self.assertIn("abrupt_key_shift", warn_codes)

    def test_synthetic_library_cyrillic_and_whole_line_detection(self):
        with tempfile.TemporaryDirectory() as td:
            lib = Path(td) / "Karaoke"
            song_dir = lib / "Songs" / "Test — Pesenka"
            song_dir.mkdir(parents=True)
            (song_dir / "song.json").write_text(json.dumps({
                "id": "pesenka-test",
                "title": "Pesenka",
                "artist": "Test",
                "key": "Pesenka",
                "score": "score.json",
                "editions": [{"id": "Pesenka"}],
            }), encoding="utf-8")
            (song_dir / "score.json").write_text(json.dumps({
                "seconds": 190.0,
                "bars": [i * (240.0 / 126.0) for i in range(100)],
                "detectedKeys": [{"key": "C major", "confidence": 0.95}],
                "leadWords": [
                    {"text": "Что произошло, сама не понимаю", "start": 7.8, "end": 11.7},
                    {"text": "Песенку одну весь день я напеваю", "start": 11.7, "end": 15.7},
                ],
            }), encoding="utf-8")

            graph_text = """\
mix "Cyrillic Check"
  start = p

node p "Pesenka"
  song = "pesenka-test"
  cast = A
"""
            lib_idx = oke_graph.LibraryIndex(lib)
            rep = oke_graph.audit_graph(oke_graph.parse_graph(graph_text), lib_idx)
            self.assertTrue(rep.ok)
            nd = rep.nodes["p"]
            self.assertAlmostEqual(nd.bpm, 126.0, places=1)
            self.assertEqual(nd.key, "C major")
            self.assertFalse(nd.word_level)
            self.assertTrue(nd.has_cyrillic)
            self.assertTrue(any(d.code == "stage_cyrillic_font" for d in rep.warnings))
            self.assertTrue(any(d.code == "stage_whole_line_lyrics" for d in rep.infos))


class TestExportsRenderersAndCLI(unittest.TestCase):
    def test_playlist_export_and_renderers(self):
        graph = oke_graph.parse_graph(INLINE_SINGLE_FILE)
        report = oke_graph.audit_graph(graph)
        resolved = oke_graph.resolve_path(report, variation="path_a")

        playlist = oke_graph.export_playlist(report, resolved)
        self.assertIn("entries", playlist)
        self.assertIn("current", playlist)
        self.assertEqual(len(playlist["entries"]), 3)
        self.assertEqual(playlist["current"], playlist["entries"][0]["id"])
        required_keys = {"id", "song", "label", "targets", "version", "piece", "pieceTitle", "pieceText", "sourceTitle", "bpm"}
        for entry in playlist["entries"]:
            self.assertTrue(required_keys.issubset(entry.keys()))
        # First entry had an inline .oke block -> pieceText populated
        self.assertIn("A leads IntroSong.full", playlist["entries"][0]["pieceText"])

        mmd = oke_graph.render_mermaid(report)
        self.assertIn("flowchart TD", mmd)
        self.assertIn('intro_groove["', mmd)

        dot = oke_graph.render_dot(report)
        self.assertIn("digraph", dot)
        self.assertIn("intro_groove -> branch_a", dot)

        html_out = oke_graph.render_html(report)
        self.assertIn("<!DOCTYPE html>", html_out)
        self.assertIn("Single-File Inline Mix", html_out)
        self.assertIn("const GRAPH =", html_out)

    def test_cli_end_to_end(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            gfile = root / "mini.oke"
            gfile.write_text(INLINE_SINGLE_FILE, encoding="utf-8")
            cli = [sys.executable, str(ROOT / "scripts" / "oke-graph")]

            r_val = subprocess.run(
                [*cli, "validate", str(gfile), "--library", "", "--json"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_val.returncode, 0, r_val.stderr)
            payload = json.loads(r_val.stdout)
            self.assertTrue(payload["ok"])

            r_paths = subprocess.run(
                [*cli, "paths", str(gfile), "--library", "", "--json"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_paths.returncode, 0, r_paths.stderr)
            paths = json.loads(r_paths.stdout)
            self.assertEqual(len(paths), 2)

            out_pl = root / "out.json"
            out_md = root / "out.md"
            r_res = subprocess.run(
                [*cli, "resolve", str(gfile), "--library", "", "--variation", "path_b",
                 "--export-playlist", str(out_pl), "--out-md", str(out_md)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_res.returncode, 0, r_res.stderr)
            self.assertTrue(out_pl.is_file() and out_md.is_file())
            self.assertEqual(len(json.loads(out_pl.read_text(encoding="utf-8"))["entries"]), 3)

            out_mmd = root / "g.mmd.md"
            out_dot = root / "g.dot"
            out_html = root / "g.html"
            r_ren = subprocess.run(
                [*cli, "render", str(gfile), "--library", "",
                 "--mermaid", str(out_mmd), "--dot", str(out_dot), "--html", str(out_html)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_ren.returncode, 0, r_ren.stderr)
            self.assertTrue(out_mmd.is_file() and out_dot.is_file() and out_html.is_file())


@unittest.skipUnless(
    oke_graph.DEFAULT_LIBRARY.is_dir() and (oke_graph.DEFAULT_LIBRARY / "Songs").is_dir(),
    "Local Karaoke library not installed",
)
class TestRealLibraryContinuousMixPrototype(unittest.TestCase):
    def test_prototype_graph_validates_against_real_library(self):
        proto_path = ROOT / "examples" / "graphs" / "continuous-mix-prototype.oke"
        graph = oke_graph.load_graph(proto_path)
        library = oke_graph.LibraryIndex(oke_graph.DEFAULT_LIBRARY)
        report = oke_graph.audit_graph(graph, library)

        self.assertTrue(report.ok, [d.to_dict() for d in report.errors])
        self.assertEqual(len(report.nodes), 24)
        # Every single node resolves against the real library!
        for nid, nd in report.nodes.items():
            self.assertTrue(nd.library_matched, f"Node {nid} did not match real library")
            self.assertIsNotNone(nd.bpm, f"Node {nid} missing BPM from library")
            self.assertTrue(nd.key, f"Node {nid} missing key from library")

        # All 5 remerges pass their contracts
        remerge_map = {r.node_id: r for r in report.remerges}
        for join_id in ("blue_monday", "stronger", "bitter_sweet", "two_weeks", "midnight_sun"):
            self.assertIn(join_id, remerge_map)
            self.assertEqual(remerge_map[join_id].status, "ok", remerge_map[join_id].to_dict())

        # Real-library Cyrillic & whole-line detection on Pesenka
        self.assertTrue(report.nodes["pesenka"].has_cyrillic)
        self.assertFalse(report.nodes["pesenka"].word_level)

        # Resolve all 5 named variations and verify distinct coherent shows
        seen_seqs = set()
        for vid in ("crowd_classic", "arena_splice", "wildcard_doubletime", "warm_singalong", "festival_sprint"):
            res = oke_graph.resolve_path(report, variation=vid)
            seq = tuple((s.node_id, s.is_splice_return) for s in res.steps)
            self.assertNotIn(seq, seen_seqs)
            seen_seqs.add(seq)
            self.assertGreaterEqual(res.score, 90.0)
            pl = oke_graph.export_playlist(report, res)
            self.assertGreaterEqual(len(pl["entries"]), 11)

        # Verify Teardrop -> Midnight Sun genuine double-time + parallel-major lift
        wild = oke_graph.resolve_path(report, variation="wildcard_doubletime")
        ms_step = next(s for s in wild.steps if s.node_id == "midnight_sun")
        self.assertEqual(ms_step.edge_from_prev.tempo_relation, "double_time")
        self.assertEqual(ms_step.edge_from_prev.harmonic_relation, "parallel_lift")
        self.assertLess(ms_step.edge_from_prev.bpm_delta_pct, 3.0)

        # Verify We Found Love <-> Gotye splice has 0.0% tempo lock and returns cleanly
        arena = oke_graph.resolve_path(report, variation="arena_splice")
        gotye_step = next(s for s in arena.steps if s.node_id == "gotye_splice")
        self.assertEqual(gotye_step.edge_from_prev.feel, "splice")
        self.assertAlmostEqual(gotye_step.edge_from_prev.bpm_delta_pct, 0.0, places=1)
        ret_steps = [s for s in arena.steps if s.is_splice_return]
        self.assertEqual(len(ret_steps), 1)
        self.assertEqual(ret_steps[0].node_id, "we_found_love")

    def test_production_continuous_mix_graph_and_holding_loops_integration(self):
        prod_path = ROOT / "examples" / "continuous-mix" / "continuous-mix.graph.oke"
        graph = oke_graph.load_graph(prod_path)
        library = oke_graph.LibraryIndex(oke_graph.DEFAULT_LIBRARY)
        report = oke_graph.audit_graph(graph, library)

        self.assertTrue(report.ok, [d.to_dict() for d in report.errors])
        self.assertEqual(len(report.nodes), 22)
        for nid, nd in report.nodes.items():
            self.assertTrue(nd.library_matched, f"Production node {nid} failed library match")

        # Verify real `hold bars A..B` inside external .oke chapters are extracted automatically
        sd_text = (ROOT / "examples" / "continuous-mix" / "01-sweet-dreams-milkshake-warmup.oke").read_text(encoding="utf-8")
        sd_info = oke_graph.inspect_oke_text(sd_text, directory=prod_path.parent)
        self.assertTrue(sd_info["valid"], sd_info["error"])
        # 2..9 (8 bars) + 10..15 (6 bars) = 14 hold bars
        self.assertEqual(sd_info["hold_bars"], 14)

        for vid in ("mainline_classic", "gotye_arena_epic", "club_doubletime_fire", "wildcard_party_fork"):
            res = oke_graph.resolve_path(report, variation=vid)
            self.assertGreaterEqual(res.score, 90.0)
            pl = oke_graph.export_playlist(report, res)
            self.assertGreaterEqual(len(pl["entries"]), 12)

    def test_donor_chant_uses_reviewed_lyric_edition(self):
        import oke
        zone = oke_graph.DEFAULT_LIBRARY.parent / "tracks" / "midi-zone"
        p = ROOT / "examples" / "continuous-mix" / "13b-midnight-sun-closer.oke"
        # The test script keeps the desk's state private, and then the desk only opens a library it is given.
        with patch.dict(os.environ, KARAOKE_LIBRARY=str(oke_graph.DEFAULT_LIBRARY)):
            _draft, sources = oke.arrange(p.read_text(encoding="utf-8"), p.stem, zone, directory=p.parent)
        tw = sources["playlist-fka-twigs-two-weeks--cee78ab9ccfc16"]
        self.assertTrue(tw.get("okeLyricSource"))
        self.assertTrue(any("motherfucker" in s.get("text", "").lower() for s in tw.get("sections", ())))


if __name__ == "__main__":
    unittest.main()
