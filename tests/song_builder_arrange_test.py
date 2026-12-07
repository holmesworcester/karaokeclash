"""The web service and saved example generator share the multi-mic phrase arranger."""

from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from song_builder import Builder, validate
from song_builder_arrange import carrier_groups, choose_for_lanes, regions
from song_builder_audio import compile_draft
from song_builder_rhythm import donor_profile, rank_donors
from song_builder_rhythm_test import make_song


def recordings():
    lead = make_song("lead", [0, 1, 2, 3], bars=48, target=True)
    lead["revision"] = "lead-clock"
    # Give the arrangement an actual musical reason to change sections.
    original_lead = lead["sections"][0]
    lead["sections"] = []
    for label, first, end in [("Verse", 0, 24), ("Chorus", 24, 48)]:
        words = [w for w in original_lead["words"] if lead["bars"][first] <= w[1] < lead["bars"][end]]
        lead["sections"].append(dict(original_lead, id=label, label=label, words=words, startBar=first,
                                     endBar=end, start=lead["bars"][first], end=lead["bars"][end]))
    bass = lead["parts"][0]
    bells = dict(
        bass,
        id="bells",
        label="Bells",
        notes=[[a, b, key + 24, v] for i, (a, b, key, v) in enumerate(bass["notes"]) if i % 2 == 0],
    )
    lead["parts"] = [bass, bells]
    lead["patterns"] = [dict(length=8, hits=[11, 23, 35], instruments=["bells"])]
    donor = make_song("sung", [0, 1, 2, 3], bars=8, length=0.7)
    donor["revision"] = "vocal-clock"
    voice = donor["voices"][0]
    donor["voices"].append(
        dict(
            voice,
            id="reply",
            label="Response",
            notes=[[a, b, k + 7, v] for i, (a, b, k, v) in enumerate(voice["notes"]) if i % 2 == 0],
        )
    )
    original = donor["sections"][0]
    donor["sections"] = []
    for i, (first, end) in enumerate([(0, 4), (4, 8)]):
        words = [
            [f"{'answer' if i else 'call'}-{j}", a, b]
            for j, (_, a, b) in enumerate(original["words"])
            if donor["bars"][first] <= a < donor["bars"][end]
        ]
        donor["sections"].append(
            dict(
                id=f"s{i}",
                label=["Verse 1", "Chorus 1"][i],
                startBar=first,
                endBar=end,
                start=donor["bars"][first],
                end=donor["bars"][end],
                text=" ".join(w for w, _, _ in words),
                words=words,
            )
        )
    return lead, donor


class MatchedArrangement(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = Builder(self.temp.name, Path(self.temp.name) / "versions.sqlite3")
        self.lead, self.donor = recordings()
        self.profile = donor_profile(self.donor)
        self.app.profile_cached = lambda key, revision: self.profile

    def test_web_entrypoint_changes_sections_on_all_three_real_microphones(self):
        draft = self.app.rhythm_draft(self.lead, self.donor, sequence="matched")
        sources = {s["id"]: s for s in (self.lead, self.donor)}
        validate(draft, self.lead, sources)
        compiled = compile_draft(self.lead, sources, draft)
        self.assertEqual(draft["sequence"], "matched")
        self.assertEqual({w["mic"] for w in compiled["words"]}, {1, 2, 3})
        self.assertEqual({e["mic"] for e in compiled["events"]}, {1, 2, 3})
        for mic in (1, 2, 3):
            lane = [p for p in draft["parts"] if p["mic"] == mic]
            self.assertEqual((lane[0]["startBar"], lane[-1]["endBar"]), (0, 48))
            self.assertEqual([p["endBar"] for p in lane[:-1]], [p["startBar"] for p in lane[1:]])
            self.assertEqual({p["section"] for p in lane}, {"s0", "s1"})
        # Two actual carrier instruments for three live mics. The additional mic
        # shares the first carrier but gets its other measured sung line.
        for mic in (1, 3):
            lane = [p for p in draft["parts"] if p["mic"] == mic]
            self.assertTrue(all(p["instruments"] == ["keys"] for p in lane))
        self.assertNotEqual(draft["parts"][0]["voice"], draft["parts"][2]["voice"])
        self.assertGreater(draft["summary"]["directNotes"], 20)
        legacy = self.app.rhythm_draft(self.lead, self.donor)
        self.assertEqual(legacy["sequence"], "loop")

    def test_auto_matches_each_mics_carrier_and_delivers_different_sung_paces(self):
        grid = list(range(0, 33, 2))
        def recording(key, beats, target=False):
            return dict(make_song(key, beats, bars=16, real_grid=grid, target=target), revision=key)
        lead = recording("lead", [0,2], True)
        donors = [recording("slow hook", [0,2]), recording("fast hook", [i/2 for i in range(8)])]
        slow = lead["parts"][0]
        fast = recording("keys", [i/2 for i in range(8)], True)["parts"][0]
        lead["parts"] = [dict(slow, id="bass"), dict(fast, id="arp", notes=[[a,b,k+24,v] for a,b,k,v in fast["notes"]])]
        library = {s["id"]:s for s in [lead, *donors]}
        self.app.source = lambda key, *args: library[key]
        self.app.catalog = lambda: [dict(id=s["id"], revision=s["revision"], chant=s is not lead) for s in library.values()]
        self.app.profile_cached = lambda key, revision: donor_profile(library[key])
        draft = self.app.chant_match(lead)
        validate(draft, lead, library)
        lanes = {r["mic"]:r for r in draft["micMatches"]}
        self.assertEqual((lanes[1]["id"],lanes[2]["id"]), ("slow hook","fast hook"))
        words = compile_draft(lead, library, draft, words_only=True)["words"]
        counts = [sum(w["mic"] == i for w in words) for i in (1,2)]
        self.assertEqual(counts, [32,128])
        for p in draft["parts"]:
            self.assertEqual(p["singerFit"]["originalSpeed"], 1.)
            self.assertEqual(p["instruments"],lanes[p["mic"]]["targetInstruments"])
        # Three mics can share one arp. One takes the eighths while another
        # keeps the easy two-word pulse, on the same native instrument.
        lead.update(parts=lead["parts"][1:], revision="just the arp")
        draft = self.app.chant_match(lead)
        lanes = {r["mic"]:r for r in draft["micMatches"]}
        self.assertEqual((lanes[1]["id"], lanes[3]["id"]), ("fast hook","slow hook"))
        self.assertEqual(lanes[1]["targetInstruments"],lanes[3]["targetInstruments"])

    def test_explicit_carrier_passage_preserves_exact_auditioned_fit(self):
        first, end = 17, 22
        top = rank_donors(self.lead, [self.profile], 1, ["bells"], first, end)[0]
        draft = self.app.rhythm_draft(
            self.lead, self.donor, sequence="matched", instrument="bells", first=first, end=end
        )
        focus = next(p for p in draft["parts"] if "bells" in p["instruments"] and p["startBar"] == first)
        self.assertEqual(focus["endBar"], end)
        self.assertEqual(
            [focus[k] for k in ("section", "voice", "rate", "offsetBeats")],
            [top[k] for k in ("section", "voice", "rate", "phaseBeats")],
        )
        self.assertGreater(len(draft["parts"]), 3)
        self.assertTrue(any(23 in window for window in regions(self.lead, ["bells"])))

    def test_exact_audition_on_shared_carrier_only_controls_its_own_singer(self):
        first, end = 17, 22
        top = rank_donors(self.lead, [self.profile], 1, ["keys"], first, end)[0]
        draft = self.app.rhythm_draft(
            self.lead, self.donor, sequence="matched", instrument="keys", first=first, end=end
        )
        active = [
            p for p in draft["parts"] if "keys" in p["instruments"] and p["startBar"] <= first < p["endBar"]
        ]
        self.assertEqual({p["mic"] for p in active}, {1, 3})
        self.assertEqual(len({p["voice"] for p in active}), 2)
        auditioned = [p for p in active if p["voice"] == top["voice"]]
        self.assertEqual(len(auditioned), 1)
        self.assertEqual(
            (auditioned[0]["startBar"], auditioned[0]["endBar"], auditioned[0]["section"]),
            (first, end, top["section"]),
        )

    def test_staged_saves_reload_idempotently_beside_a_members_own_version(self):
        script = Path(__file__).resolve().parents[1] / "scripts/seed-song-builder-examples.py"
        spec = importlib.util.spec_from_file_location("seed_examples", script)
        seed = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(seed)
        lead, donor = self.lead, self.donor
        lead["id"], donor["id"] = seed.SONGS["panda"]
        font = "/usr/share/sounds/sf2/TimGM6mb.sf2"
        for song in (lead, donor):
            song.update(_soundfont=font, _stems={}, leadWords=[dict(text="sing", start=0.1, end=0.5)])
        self.app.source = lambda key, *args: lead if key == lead["id"] else donor
        self.app.profile_cached = lambda key, revision: donor_profile(donor)
        for draft, sources in seed.arrange(self.app, lead, donor["id"], seed.STYLES):
            self.app.store.save(draft, sources)
        folder = Path(self.temp.name)
        db = seed.VersionStore(folder / "destination.sqlite")
        member = db.save(dict(song=lead["id"], name="My earlier arrangement", parts=[], final=True), {})
        archived = db.save(
            dict(
                song=lead["id"],
                name="Original take",
                parts=[],
                final=False,
                example={"collection": seed.PREVIOUS_COLLECTION, "style": "matched", "name": "Original take"},
            ),
            {},
        )
        report = folder / "published.json"
        cli = [
            str(script),
            "--db",
            str(db.path),
            "--from-db",
            str(self.app.store.path),
            "--zone",
            str(folder),
            "--song",
            "panda",
            "--manifest",
            str(report),
        ]
        with patch.object(sys, "argv", cli):
            with patch("builtins.print"):
                seed.main()
                before = json.loads(report.read_text())
                seed.main()
        self.assertEqual(before, json.loads(report.read_text()))
        self.assertEqual(member, db.read(member["id"]))
        self.assertEqual(archived, db.read(archived["id"]))
        self.assertEqual(len(db.list_versions()), 4)
        versions = before["songs"][0]["versions"]
        self.assertEqual([v["style"] for v in versions], ["matched", "ordered"])
        for version in versions:
            self.assertFalse(version["final"])
            self.assertEqual(version["speedViolations"], 0)
            self.assertTrue(
                all(
                    row["wordMinimumMs"] >= 125 and row["vocalMinimumMs"] >= 125
                    for row in version["measuredPace"]
                )
            )
            self.assertTrue(all(v["rms"] > 0.0001 for v in version["micChecks"]))
            self.assertEqual(
                db.sources(version["id"], audio=False)[lead["id"]]["leadWords"], lead["leadWords"]
            )

    def test_three_source_take_never_picks_two_editions_of_the_same_song(self):
        donors = []
        for i in range(4):
            source = deepcopy(self.donor)
            source.update(id=f"song-{i}", artist="One artist", title=f"Title {min(i, 2)}")
            donors.append(donor_profile(source))
        choices = choose_for_lanes(self.lead, carrier_groups(self.lead), donors)
        self.assertEqual(len({p["title"] for p, _ in choices}), 3)
        preferred = choose_for_lanes(self.lead, carrier_groups(self.lead), donors, chants={"song-3"})
        self.assertEqual(preferred[0][0]["id"], "song-3")
        self.assertEqual(len({p["title"] for p, _ in preferred}), 3)


if __name__ == "__main__":
    unittest.main()
