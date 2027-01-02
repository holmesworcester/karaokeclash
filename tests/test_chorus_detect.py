"""Realistic tests for multi-layer chorus detection, Genius alignment fixes, and ingestion `.oke` cue auto-assignment."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import chorus_detect
import desk_cues
import labeled_lyrics
import oke
from import_queue import read, save
from oke_library import ComposeCatalog
from published_lyrics import playlist_check


def _mk_rows(lines: list[tuple[float, str]], word_dur: float = 0.35, one_word_per_row: bool = False):
    """Build timed `rows` from `(start_sec, line_text)` entries."""
    out = []
    for t0, text in lines:
        words = text.split()
        if one_word_per_row:
            for i, w in enumerate(words):
                a = int(round((t0 + i * (word_dur + 0.05)) * 1000))
                b = int(round((t0 + i * (word_dur + 0.05) + word_dur) * 1000))
                out.append([[w], [[a, b]]])
        else:
            spans = []
            for i in range(len(words)):
                a = int(round((t0 + i * (word_dur + 0.05)) * 1000))
                b = int(round((t0 + i * (word_dur + 0.05) + word_dur) * 1000))
                spans.append([a, b])
            out.append([words, spans])
    return out


class TestLabeledLyricsFixes(unittest.TestCase):
    def test_chorus_not_canceled_by_matching_outro(self):
        """When [Outro] repeats the [Chorus] lyrics (e.g. Everytime We Touch), interior choruses survive."""
        verse1 = "i still hear your voice when you sleep next to me"
        chorus = "cause every time we touch i get this feeling and every time we kiss i swear i could fly"
        verse2 = "your arms are my castle your heart is my sky they wipe away tears that i cry"
        sheet = f"[Verse 1]\n{verse1}\n[Chorus]\n{chorus}\n[Verse 2]\n{verse2}\n[Chorus]\n{chorus}\n[Outro]\n{chorus}"
        all_words = (verse1 + " " + chorus + " " + verse2 + " " + chorus + " " + chorus).split()
        timed = [(i * 450, i * 450 + 380, w) for i, w in enumerate(all_words)]
        regions = labeled_lyrics.locate(sheet, timed, "fixture-genius")
        kinds = [r["kind"] for r in regions]
        self.assertEqual(kinds.count("chorus"), 2, f"Expected 2 interior choruses, got {kinds}")
        self.assertEqual(kinds[-1], "outro")

    def test_partial_radio_edit_chorus_still_matches(self):
        """A long Genius chorus repeated 2x matches a radio edit singing only 1x."""
        half = "she is a fashion killa and i am a trendy nigga walking down the street tonight"
        full_chorus = half + " " + half
        verse = "early morning riding through the city with the top down looking at the lights"
        sheet = f"[Verse 1]\n{verse}\n[Chorus]\n{full_chorus}"
        sung = (verse + " " + half).split()
        timed = [(i * 420, i * 420 + 350, w) for i, w in enumerate(sung)]
        regions = labeled_lyrics.locate(sheet, timed, "fixture-genius")
        self.assertTrue(any(r["kind"] == "chorus" for r in regions), f"Missed half-chorus: {regions}")

    def test_repetitive_single_word_chorus_matches(self):
        """A chorus repeating one substantive word (e.g. Hallelujah x4) is accepted."""
        verse = "now i heard there was a secret chord that david played and it pleased the lord"
        chorus = "hallelujah hallelujah hallelujah hallelujah"
        sheet = f"[Verse 1]\n{verse}\n[Chorus]\n{chorus}"
        sung = (verse + " " + chorus).split()
        timed = [(i * 500, i * 500 + 420, w) for i, w in enumerate(sung)]
        regions = labeled_lyrics.locate(sheet, timed, "fixture-genius")
        self.assertTrue(any(r["kind"] == "chorus" for r in regions), f"Missed Hallelujah chorus: {regions}")


class TestChorusDetectAndIngestion(unittest.TestCase):
    def test_closing_phrase_never_bleeds_into_next_verse(self):
        """A next verse starting 150ms after a chorus end must never be swallowed into closingPhrase."""
        rows = _mk_rows([
            (10.0, "you are my wonderwall"),
            (11.7, "I said maybe tomorrow"),
        ])
        downbeats = [i * 2.0 for i in range(20)]
        # End of "wonderwall" is 10.0 + 3*0.4 + 0.35 = 11.55s; "I" starts at 11.7s (150ms later!)
        analysis = {
            "title": "Wonderwall",
            "bpm": 120.0,
            "downbeats": downbeats,
            "rows": rows,
            "lyricRegions": [{"kind": "chorus", "label": "Chorus 1", "startMs": 10000, "endMs": 11550}],
        }
        det = chorus_detect.detect_choruses(analysis)
        self.assertEqual(det["source"], "published-chorus")
        self.assertEqual(det["choruses"][0]["closingPhrase"], "you are my wonderwall")
        self.assertNotIn("I", det["choruses"][0]["closingPhrase"].split())

    def test_fuzzy_whisper_one_word_per_row_and_pre_chorus_demotion(self):
        """1-word-per-row Whisper rows with typos detect the true chorus and demote the pre-chorus."""
        lines = [
            # Verse 1 (bars 5..12)
            (8.0, "walking down the midnight avenue alone"),
            (12.0, "shadows stretching underneath the neon glow"),
            # Pre-chorus 1 (bars 13..16)
            (24.0, "and all the lights are turning bright"),
            (28.0, "we feel the rhythm start to climb"),
            # Chorus 1 (bars 17..24) - contains title "Starlight"
            (32.0, "dancing in the starlight tonight"),
            (36.0, "holding onto starlight so bright"),
            (40.0, "never let the starlight fade away"),
            # Verse 2 (bars 29..36)
            (56.0, "everybody moving to the bassline beat"),
            (60.0, "echoes bouncing off the crowded city street"),
            # Pre-chorus 2 (bars 37..40)
            (72.0, "and all the lights are turning bright"),
            (76.0, "we feel the rhythm start to climb"),
            # Chorus 2 (bars 41..48) - slight Whisper typo ("starlights" / "brigh")
            (80.0, "dancing in the starlights tonight"),
            (84.0, "holding onto starlight so brigh"),
            (88.0, "never let the starlight fade away"),
        ]
        analysis = {
            "title": "Starlight",
            "bpm": 120.0,
            "downbeats": [i * 2.0 for i in range(60)],
            "rows": _mk_rows(lines, one_word_per_row=True),
        }
        det = chorus_detect.detect_choruses(analysis)
        self.assertEqual(det["source"], "fuzzy-lyric-repeat")
        self.assertEqual(len(det["choruses"]), 2)
        self.assertIn("fade away", det["choruses"][0]["closingPhrase"].lower())
        self.assertIn("fade away", det["choruses"][1]["closingPhrase"].lower())
        # Pre-chorus was demoted rather than chosen over the chorus
        self.assertGreaterEqual(len(det["pre_choruses"]), 1)

        # Round-trip .oke cue generation & parsing
        cues_oke = desk_cues.suggest_chorus_cues_oke(analysis)
        oke_text = "A leads Starlight.full\n" + "\n".join(cues_oke) + "\n"
        resolved = desk_cues.resolve_oke_cues(oke_text, analysis)
        self.assertEqual(len(resolved["cue_ins"]), 1)
        self.assertEqual(len(resolved["cue_outs"]), 2)
        self.assertEqual([c["bar"] for c in resolved["cue_outs"]], [22, 46])

    def test_cue_out_before_avoids_same_bar_verse_collision_and_handles_pickups(self):
        """`cue out before` snaps before the next verse (handling beat-1 collisions and beat-4 pickups)."""
        downbeats = [i * 2.0 for i in range(40)]  # 2.0s/bar; bar 10 = [18..20], bar 11 = [20..22]
        # Chorus 1 ends at bar 11 beat 1.5 (20.25s); next verse starts at bar 11 beat 2.0 (20.5s) -> must cut at bar 10!
        # Chorus 2 ends at bar 22; pickup word "You've" at bar 22 beat 4.8 (43.9s) -> "got" at bar 23 beat 1.1 (44.05s) -> bar 22!
        rows = [
            [["hopeless", "place"], [[19500, 20000], [20000, 20250]]],
            [["Yellow", "diamonds", "shine"], [[20500, 20900], [20950, 21400], [21450, 21800]]],
            [["for", "you"], [[43100, 43400], [43450, 43750]]],
            [["You've", "got", "everything"], [[43900, 44020], [44050, 44400], [44450, 44900]]],
            [["closing", "final", "line", "tonight"], [[66000, 66400], [66500, 66900], [67000, 67400], [67500, 67900]]],
        ]
        analysis = {
            "title": "Collision Test",
            "bpm": 120.0,
            "downbeats": downbeats,
            "rows": rows,
            "lyricRegions": [
                {"kind": "chorus", "label": "Chorus 1", "startMs": 18000, "endMs": 20250},
                {"kind": "chorus", "label": "Chorus 2", "startMs": 42000, "endMs": 43750},
            ],
        }
        oke_text = (
            'A leads Song.full\n'
            '  cue out before "Yellow diamonds shine" "C1" // Before Verse 2\n'
            '  cue out before "You\'ve got everything" "C2" // Drops beat-4 pickup\n'
        )
        res = desk_cues.resolve_oke_cues(oke_text, analysis)
        self.assertEqual([c["bar"] for c in res["cue_outs"]], [10, 22])
        self.assertEqual([c["time_sec"] for c in res["cue_outs"]], [20.0, 44.0])
        # Verify suggest_chorus_cues_oke automatically picks `cue out auto before` for short-gap / same-bar exits
        cues = desk_cues.suggest_chorus_cues_oke(analysis)
        self.assertTrue(any('cue out auto before "Yellow diamonds' in line for line in cues), cues)
        self.assertTrue(any('cue out auto before "You\'ve got everything' in line for line in cues), cues)
        # Auto cues carry auto=True and "(A)" badge; hand-authored cues do not
        auto_res = desk_cues.resolve_oke_cues("A leads Song.full\n" + "\n".join(cues) + "\n", analysis)
        self.assertTrue(all(c.get("auto") for c in auto_res["cue_ins"] + auto_res["cue_outs"]))
        self.assertTrue(all("(A)" in desk_cues.short_cue_label(c, "out") for c in auto_res["cue_outs"]))
        self.assertTrue(all("Auto (A)" in desk_cues.cue_tooltip(c, "out") for c in auto_res["cue_outs"]))
        self.assertFalse(any(c.get("auto") for c in res["cue_outs"]))
        self.assertFalse(any("(A)" in desk_cues.short_cue_label(c, "out") for c in res["cue_outs"]))

    def test_ingestion_writes_auto_cues_oke_and_catalog_emits_them(self):
        """`published_lyrics.playlist_check` writes chorus `lyricRegions` + `autoCuesOke`,
        and `ComposeCatalog.text()` includes them directly in the default `.oke`."""
        lines = [
            (8.0, "first verse story rolling down the highway"),
            (16.0, "we shine like diamonds in the sky tonight"),
            (20.0, "shining bright like diamonds every night"),
            (32.0, "second verse memories fading in the rain"),
            (40.0, "we shine like diamonds in the sky tonight"),
            (44.0, "shining bright like diamonds every night"),
        ]
        rows = _mk_rows(lines, one_word_per_row=False)
        downbeats = [i * 2.0 for i in range(32)]
        with tempfile.TemporaryDirectory() as folder:
            job = Path(folder)
            meta = {
                "title": "Diamonds",
                "artist": "Test Artist",
                "bpm": 120.0,
                "downbeats": downbeats,
                "rows": rows,
                "lyricTiming": {"method": "Whisper word-timing estimates", "language": "en"},
            }
            save(job / "analysis.json", meta)
            save(job / "rows.json", rows)
            with patch("published_lyrics.search", return_value=[]), \
                 patch("published_lyrics.local_sheet", return_value=None), \
                 patch("published_lyrics.labeled_sheet", return_value=None), \
                 patch("catalog_words.get", return_value="{}"):
                playlist_check(job)
            updated = read(job / "analysis.json")
            self.assertTrue(any(r.get("kind") == "chorus" for r in updated.get("lyricRegions", [])))
            self.assertTrue(updated.get("autoCuesOke"), "Ingestion must populate autoCuesOke")

            # Verify ComposeCatalog.text() emits the ingestion-assigned `.oke` cues cleanly
            fake_desk = type("Desk", (), {
                "songs": {"diamonds": updated},
                "recordings": {"diamonds": "playlist-diamonds"},
                "browser_songs": ["diamonds"],
                "playlist_songs": None,
                "versions": type("V", (), {"library": None, "extra": {}})(),
            })()
            cat = ComposeCatalog(fake_desk)
            cat.by_id = {"playlist-diamonds": "diamonds"}
            cat.by_title = {"diamonds": ["diamonds"]}
            oke_text = cat.text("diamonds")
            self.assertIn("cue in auto ", oke_text)
            self.assertIn("cue out auto ", oke_text)
            # Must parse cleanly through real oke.parse() and resolve to bars!
            _, _, _, levels = oke.parse(oke_text)
            self.assertTrue(levels.get("cueIns"))
            self.assertTrue(levels.get("cueOuts"))
            resolved = desk_cues.resolve_oke_cues(oke_text, updated)
            self.assertEqual(len(resolved["cue_outs"]), 2)

    def test_real_library_hard_songs_detect_choruses_cleanly(self):
        """Spot-check real library songs that previously lacked chorus regions."""
        songs_root = Path("/mnt/storage/holmes-karaoke/Karaoke/Songs")
        if not songs_root.is_dir():
            self.skipTest("Local karaoke library not mounted")
        for folder, expected_min in [
            ("Beyoncé — Run the World (Girls)", 3),
            ("Donny Osmond — Be a Man (Pon de Floor drums)", 2),
            ("FKA twigs — Two Weeks", 2),
            ("Kanye West — Stronger", 3),
            ("Oasis — Wonderwall", 2),
        ]:
            ap = songs_root / folder / "analysis.json"
            if not ap.is_file():
                continue
            analysis = json.loads(ap.read_text())
            cues = desk_cues.suggest_chorus_cues_oke(analysis)
            oke_text = "A leads Song.full\n" + "\n".join(cues) + "\n"
            res = desk_cues.resolve_oke_cues(oke_text, analysis)
            self.assertGreaterEqual(len(res["cue_outs"]), expected_min, f"{folder}: {cues}")
            self.assertTrue(all(c["bar"] is not None for c in res["cue_outs"]), f"{folder}: unresolved bars {res}")


if __name__ == "__main__":
    unittest.main()
