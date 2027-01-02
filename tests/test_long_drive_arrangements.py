"""Tests for approved Long Drive arrangements and packaged song invariants."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

import mido
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "linux-four"))

import oke  # noqa: E402

LIBRARY = Path("/mnt/storage/holmes-karaoke/Karaoke")
FOUR_SINGERS_DIR = LIBRARY / "Songs" / "Skrillex — With You, Friends (Long Drive) · Four singers"
WONDERWALL_808_DIR = LIBRARY / "Songs" / "Skrillex — With You, Friends (Long Drive) · Wonderwall 808"

FORBIDDEN_LEAD_FRAGMENTS = (
    "pussy",
    "ridin' dirty",
    "walk the dinosaur",
    "boots with the fur",
    "gucci",
    "louis",
    "work it harder",
    "sweat drop down",
)


def _midi_note_on_count(path: Path, t_lo: float, t_hi: float) -> int:
    mid = mido.MidiFile(str(path))
    tempo = 500000
    tpb = mid.ticks_per_beat
    count = 0
    for track in mid.tracks:
        t = 0.0
        for msg in track:
            if msg.time:
                t += mido.tick2second(msg.time, tpb, tempo)
            if msg.type == "set_tempo":
                tempo = msg.tempo
            elif msg.type == "note_on" and msg.velocity > 0 and t_lo <= t <= t_hi:
                count += 1
    return count


class TestLongDriveOkeArrangements(unittest.TestCase):
    def test_approved_arrangements_parse_and_wire_autotune_and_approved_cues(self):
        rehearsal = ROOT / "examples" / "library" / "long-drive-force-midi-rehearsal.oke"
        ww808 = ROOT / "examples" / "library" / "long-drive-wonderwall-808.oke"
        cm_ww808 = ROOT / "examples" / "continuous-mix" / "09b-long-drive-wonderwall-808.oke"

        for path, expected_id in (
            (rehearsal, "playlist-skrillex-with-you-friends-long-drive-four-singers"),
            (ww808, "playlist-skrillex-long-drive-wonderwall-808"),
            (cm_ww808, "playlist-skrillex-long-drive-wonderwall-808"),
        ):
            lead_id, _loops, _events, opts = oke.parse(path.read_text(encoding="utf-8"))
            self.assertEqual(lead_id, expected_id, f"{path} unexpected lead song ID")
            cues = {e["cue"]: e["targets"] for e in opts["micSettings"]}
            self.assertIn("start", cues)
            lead_fx = cues["start"]["0"]
            self.assertEqual(lead_fx.get("plugin"), "AutoTune Advanced")
            self.assertIs(lead_fx.get("midi_hold"), False)
            self.assertEqual(lead_fx.get("plugin.midi_perform"), 1)
            self.assertEqual(lead_fx.get("plugin.algorithm"), "Modern")
            self.assertEqual(lead_fx.get("plugin.retune_speed"), 1.0)
            self.assertIn('on every "You\'re my mom"', cues)
            # Outro "see you later" voice switch must happen at bar 186 (368.10s),
            # strictly after "I love my Mom" ends (366.44s) and before "Bye bye last song" (368.58s).
            self.assertIn("at bar 186", cues)
            self.assertNotIn("at bar 185", cues)
            singers_all = {s["parts"][0]: s for s in opts["singers"]}
            for part_key in ("red", "gold", "green"):
                pcues = {e["cue"]: e["targets"] for e in singers_all[part_key]["micSettings"]}
                self.assertIn("at bar 186", pcues, f"{path} {part_key} missing outro switch at bar 186")

        for path in (ww808, cm_ww808):
            _lead_id, _loops, _events, opts = oke.parse(path.read_text(encoding="utf-8"))
            lead_cues = {e["cue"]: e["targets"] for e in opts["micSettings"]}
            # Drop 1 Lead A tuck (bar 58), solo piano ease (bar 69), returning to full level at bar 77
            self.assertIn("at bar 58", lead_cues)
            self.assertIn("at bar 69", lead_cues)
            self.assertIn("at bar 77", lead_cues)
            self.assertLess(lead_cues["at bar 58"]["0"]["volume"], lead_cues["start"]["0"]["volume"])
            self.assertLess(lead_cues["at bar 69"]["0"]["volume"], lead_cues["at bar 58"]["0"]["volume"])

            singers_by_part = {s["parts"][0]: s for s in opts["singers"]}
            for part_key in ("gold", "green"):
                part_cues = {e["cue"]: e["targets"] for e in singers_by_part[part_key]["micSettings"]}
                # Drop 1 Real-Piano Vocoder + Solo Duck (bars 58, 69),
                # Drop 2 Single Ladies robot solo (bars 77..93), and Climax Split HBFS (bars 144..160)
                for cue in ("at bar 58", "at bar 69", "at bar 77", "at bar 93", "at bar 144", "at bar 160"):
                    self.assertIn(cue, part_cues, f"{path} {part_key} missing {cue}")
                mic_key = str(singers_by_part[part_key]["mic"])
                # Drop 1 uses real_vocoder on piano stem, ducking at bar 69 solo breakdown
                self.assertIn("piano", part_cues["at bar 58"][mic_key].get("realvoc_stems", ()))
                self.assertLess(
                    part_cues["at bar 69"][mic_key]["volume"],
                    part_cues["at bar 58"][mic_key]["volume"],
                )
                self.assertIs(part_cues["at bar 77"][mic_key].get("midi_hold"), False)
                self.assertIs(part_cues["at bar 144"][mic_key].get("midi_hold"), False)


@unittest.skipUnless(
    FOUR_SINGERS_DIR.is_dir() and WONDERWALL_808_DIR.is_dir(),
    "Local Karaoke library Long Drive songs not installed",
)
class TestPackagedLongDriveSongs(unittest.TestCase):
    def test_lead_a_is_pure_skrillex_and_guide_is_valid(self):
        for song_dir in (FOUR_SINGERS_DIR, WONDERWALL_808_DIR):
            ana = json.loads((song_dir / "analysis.json").read_text(encoding="utf-8"))
            rows = ana.get("rows", [])
            self.assertEqual(len(rows), 89, f"{song_dir.name} expected 89 pure Lead A rows")
            for words, _spans in rows:
                txt = " ".join(words).lower()
                for bad in FORBIDDEN_LEAD_FRAGMENTS:
                    self.assertNotIn(bad, txt, f"{song_dir.name} unexpected Lead A row: {txt!r}")

            guide = np.fromfile(song_dir / "guide.guide", dtype=np.float32)
            self.assertEqual(guide.size % 4, 0)
            frames = guide.reshape(-1, 4)
            self.assertGreater(frames.shape[0], 100_000)
            # Time, gate, throat columns are finite; pitch has no infs and abundant voiced frames
            self.assertTrue(bool(np.all(np.isfinite(frames[:, [0, 2, 3]]))))
            self.assertFalse(bool(np.any(np.isinf(frames[:, 1]))))
            self.assertGreater(int(np.isfinite(frames[:, 1]).sum()), 100_000)
            # Throat column contains repaired +1.6 st verse / +2.4 st "You're my mom" shifts
            self.assertAlmostEqual(float(frames[:, 3].max()), 2.4, places=2)
            self.assertGreater(int((frames[:, 3] > 1.5).sum()), 100_000)
            # 2 ms monotonic time step
            dt = np.diff(frames[:500, 0])
            self.assertTrue(bool(np.allclose(dt, 0.002, atol=1e-4)))

        ww_ana = json.loads((WONDERWALL_808_DIR / "analysis.json").read_text(encoding="utf-8"))
        self.assertEqual(ww_ana["carrySamples"]["preset"], "eg3-skrillex-A4")

    def test_drop2_single_ladies_and_climax_split_hbfs_baked_in(self):
        for song_dir in (FOUR_SINGERS_DIR, WONDERWALL_808_DIR):
            parts = json.loads((song_dir / "parts" / "parts.json").read_text(encoding="utf-8"))
            by_key = parts["parts"]

            # Red matches pure Skrillex (no mashup clutter)
            for words, _spans in by_key["red"]["rows"]:
                txt = " ".join(words).lower()
                for bad in FORBIDDEN_LEAD_FRAGMENTS:
                    self.assertNotIn(bad, txt, f"{song_dir.name} red row leaked: {txt!r}")

            # Drop 1 (114..152 s): 2-singer Get Low 3-6-9 Call (Gold) & Response 'You scared' (Green)
            gold_d1_text = " ".join(
                " ".join(w).lower()
                for w, sp in by_key["gold"]["rows"]
                if sp and 113.5 <= sp[0][0] / 1000.0 <= 152.0
            )
            green_d1_text = " ".join(
                " ".join(w).lower()
                for w, sp in by_key["green"]["rows"]
                if sp and 113.5 <= sp[0][0] / 1000.0 <= 152.0
            )
            self.assertIn("three, six, nine", gold_d1_text, f"{song_dir.name} gold missing Drop 1 Get Low 3-6-9")
            self.assertIn("window", gold_d1_text, f"{song_dir.name} gold missing Drop 1 window")
            self.assertIn("let me see you get low", gold_d1_text, f"{song_dir.name} gold missing Drop 1 bridge")
            self.assertIn("you scared", green_d1_text, f"{song_dir.name} green missing Drop 1 'you scared' response")
            self.assertTrue((song_dir / "piano.wv").is_file(), f"{song_dir.name} missing piano.wv carrier stem")

            # Gold & Green Drop 2 (152..184 s): alternating Single Ladies + dense solo MIDI
            for key in ("gold", "green"):
                drop2_text = " ".join(
                    " ".join(w).lower()
                    for w, sp in by_key[key]["rows"]
                    if sp and 152.0 <= sp[0][0] / 1000.0 <= 184.5
                )
                self.assertIn("if you like it", drop2_text, f"{song_dir.name} {key} missing Drop 2 Single Ladies")
                self.assertIn("ring on it", drop2_text, f"{song_dir.name} {key} missing Drop 2 Single Ladies")
                self.assertGreaterEqual(
                    _midi_note_on_count(song_dir / "parts" / f"{key}.mid", 152.0, 185.0),
                    180,
                    f"{song_dir.name} {key}.mid missing dense Drop 2 solo MIDI",
                )

                # Climax Break (285.8..318.5 s): continuous HBFS lyrics + split MIDI
                climax_text = " ".join(
                    " ".join(w).lower()
                    for w, sp in by_key[key]["rows"]
                    if sp and 285.5 <= sp[0][0] / 1000.0 <= 318.5
                )
                self.assertIn("work it harder", climax_text, f"{song_dir.name} {key} missing Climax HBFS")
                self.assertIn("never over", climax_text, f"{song_dir.name} {key} missing Climax HBFS")

            gold_climax_notes = _midi_note_on_count(song_dir / "parts" / "gold.mid", 285.5, 318.5)
            green_climax_notes = _midi_note_on_count(song_dir / "parts" / "green.mid", 285.5, 318.5)
            self.assertGreaterEqual(gold_climax_notes, 75, f"{song_dir.name} gold.mid missing Climax piano riff")
            self.assertGreaterEqual(green_climax_notes, 160, f"{song_dir.name} green.mid missing Climax backing pulse")
            self.assertGreater(green_climax_notes, gold_climax_notes)

    def test_repo_and_library_oke_files_match(self):
        pairs = (
            (
                ROOT / "examples" / "library" / "long-drive-force-midi-rehearsal.oke",
                LIBRARY / "Arrangements" / "Long Drive — Force MIDI rehearsal.oke",
            ),
            (
                ROOT / "examples" / "library" / "long-drive-wonderwall-808.oke",
                LIBRARY / "Arrangements" / "Long Drive — Wonderwall 808.oke",
            ),
            (
                ROOT / "examples" / "continuous-mix" / "09b-long-drive-wonderwall-808.oke",
                LIBRARY / "Arrangements" / "Continuous Mix" / "09b-long-drive-wonderwall-808.oke",
            ),
            (
                ROOT / "examples" / "continuous-mix" / "13a-two-weeks-finale.oke",
                LIBRARY / "Arrangements" / "Continuous Mix" / "13a-two-weeks-finale.oke",
            ),
        )
        for repo_path, lib_path in pairs:
            self.assertEqual(
                repo_path.read_text(encoding="utf-8"),
                lib_path.read_text(encoding="utf-8"),
                f"Drift between {repo_path} and {lib_path}",
            )

    def test_two_weeks_higher_than_a_motherfucker_placement(self):
        tw_path = ROOT / "examples" / "continuous-mix" / "13a-two-weeks-finale.oke"
        lead_id, _loops, events, _opts = oke.parse(tw_path.read_text(encoding="utf-8"))
        self.assertEqual(lead_id, "playlist-fka-twigs-two-weeks--cee78ab9ccfc16")
        self.assertEqual(len(events), 4)
        # Intro loops (B & C): bars 2..7 on synth bass (all-parts.mid: unbroken 6 bars 2-3, 4-5, 6-7; finishes at bar 8)
        for ev in events[:2]:
            self.assertEqual(ev.during, (1, 7))
            self.assertEqual(ev.period, 2)
            self.assertEqual(ev.carriers, ["synth bass"])
        # Main song loops (B & C): bars 14..111 (leaves bar 8 drop & bar 9 entry clear; hits Chorus 1 bar 26)
        for ev in events[2:]:
            self.assertEqual(ev.during, (13, 111))
            self.assertEqual(ev.period, 4)


if __name__ == "__main__":
    unittest.main()
