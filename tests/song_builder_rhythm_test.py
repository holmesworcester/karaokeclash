"""Donor ranking uses recorded articulation against the actual target bar map."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from song_builder_audio import bar_time, compile_draft
from song_builder_match import donor_draft
from song_builder_rhythm import donor_profile, draft_speed_violations, rank_donors, rank_phrases, singable_preview_parts, singer_window, speed_window, vocal_attack_pattern


def make_song(identifier, beats, length=.2, *, bars=4, target=False, words=True, real_grid=None):
    # Vary tempo significantly: measuring either song on a fixed BPM clock fails.
    grid = real_grid or [sum([1.6, 2.3, 1.9, 2.15][i % 4] for i in range(b)) for b in range(bars+1)]
    times = [(bar_time(grid, b + beat / 4), bar_time(grid, b + (beat+length) / 4))
             for b in range(bars) for beat in beats]
    notes = [[a, z, 48 + j % 3, 100] for j, (a, z) in enumerate(times)]
    track = dict(id="keys" if target else "singer", label="Keys" if target else "Singer", notes=notes)
    lyric = [["stay" if i % 2 else "close", a, z] for i,(a,z) in enumerate(times)] if words else [["held", grid[0], grid[-1]]]
    return dict(id=identifier, artist="Singer", title=identifier, arrangement="score",
                bars=grid, seconds=grid[-1], parts=[track] if target else [], voices=[] if target else [track],
                sections=[dict(id="phrase", label="Chorus", start=grid[0], end=grid[-1], startBar=0,
                               endBar=bars, words=lyric, text=" ".join(w[0] for w in lyric))])


class DonorRhythm(unittest.TestCase):
    def test_tempo_buffer_checks_each_sung_pass_on_the_recording_clock(self):
        donor = make_song("hook", [0,1,2,3], bars=1, real_grid=[0,2])
        pattern = vocal_attack_pattern(donor, donor["sections"][0], donor["voices"][0])
        for seconds, safe in [(3., True), (3.02, False), (4.,False), (4/3,True), (1.32,False)]:
            target = make_song("lead", [0,1], bars=4, target=True, real_grid=[0,2,4,4+seconds,6+seconds])
            # Whole-song median tempo is identical in every case. Only the third pass changes.
            with self.subTest(seconds=seconds):
                self.assertEqual(singer_window(target, pattern, 0,4, repeat=True) is not None, safe)
                self.assertIsNotNone(singer_window(target, pattern, 0,4, repeat=False))
        slow_grid = make_song("half-time map", [0,1], bars=2, target=True, real_grid=[0,4,8])
        self.assertIsNotNone(singer_window(slow_grid, pattern, 0,2,rate=2,repeat=True))
        self.assertIsNone(singer_window(slow_grid, pattern, 0,2,rate=1,repeat=True))

    def test_live_preview_applies_the_same_tempo_bounds_to_loops_and_continuations(self):
        donor = make_song("hook", [0, 1, 2, 3], bars=1, real_grid=[0, 2])
        target = make_song("lead", [0, 1], bars=3, target=True, real_grid=[0, 2, 6, 7])
        source = {"hook": donor}
        base = dict(sourceSong="hook", section="phrase", voice="singer", mic=1, repeat=True)
        normal = dict(base, startBar=0, endBar=1)
        slow = dict(base, startBar=1, endBar=2)
        fast = dict(base, startBar=2, endBar=3)
        for outside, rate in [(slow, 2), (fast, .5)]:
            with self.assertRaisesRegex(ValueError, "pace"):
                singable_preview_parts(target, source, [normal, outside])
            self.assertEqual(singable_preview_parts(target, source, [normal, dict(outside, continuation=True)]), [normal])
            corrected = dict(outside, rate=rate)
            self.assertEqual(singable_preview_parts(target, source, [normal, corrected]), [normal, corrected])

    def test_recognizable_word_rhythm_and_competing_lead_contour_break_ties(self):
        grid = [0,2,4,6,8]
        lead = make_song("lead", [0,1,2,3], target=True, real_grid=grid)
        hook = make_song("returning hook", [0,1,2,3], real_grid=grid)
        notes = hook["voices"][0]["notes"]
        for i, n in enumerate(notes):
            n[2] = (60,64,67,64)[i%4]
        lead["voices"] = deepcopy(hook["voices"])
        opposing = deepcopy(hook)
        opposing["id"] = "contrary"
        for n in opposing["voices"][0]["notes"]:
            n[2] = 130 - n[2]
        novel = deepcopy(hook)
        novel["id"] = "new words each beat"
        for i, w in enumerate(novel["sections"][0]["words"]):
            w[0] = f"word{i}"
        results = rank_donors(lead, [donor_profile(s) for s in (novel, opposing, hook)])
        self.assertEqual(results[0]["id"], hook["id"])
        contrasting = next(r for r in results if r["id"] == "contrary")
        fresh = next(r for r in results if r["id"] == novel["id"])
        self.assertGreater(contrasting["leadConflict"], results[0]["leadConflict"])
        self.assertGreater(results[0]["repetition"], fresh["repetition"])
        self.assertEqual(results[0]["meterFit"], 1)
        lead["voices"] = []
        self.assertEqual(rank_phrases(lead,donor_profile(opposing))[0]["leadConflict"], 0)

    def test_smallest_loop_is_a_phrase_in_the_original_performance(self):
        donor = make_song("source", [0, .5, 1, 1.5], bars=1, real_grid=[0,2])
        sec = donor["sections"][0]
        donor["voices"][0]["notes"] = [[0,2,60,100]]
        for words, accepted in [
            ([["know",0,2]], False),
            ([["know",0,2],["know",0,2]], False),
            ([["one",0,.06],["two",.08,.14]], False),
            ([["Gucci",0,.21],["Gucci",.25,.50]], True),
            ([["work",0,.24],["it",.25,.48],["make",.5,.74],["it",.75,1]], True),
        ]:
            sec["words"] = words
            with self.subTest(words=words):
                self.assertEqual(bool(donor_profile(donor)["phrases"]), accepted)

        isolated = make_song("three isolated downbeats", [0], bars=3)
        for word in isolated["sections"][0]["words"]:
            word[0] = "know"
        self.assertEqual(donor_profile(isolated)["phrases"], [])

    def test_sixteenths_choose_articulated_double_time_over_long_vowels(self):
        # Straight sixteenths here remain at or below the 120-BPM limit.
        grid = [sum([2., 2.3, 2.1, 2.15][i % 4] for i in range(n)) for n in range(68)]
        target = make_song("target", [i/4 for i in range(16)], .18, bars=67, target=True, real_grid=grid)
        fast = make_song("real syllables", [i/2 for i in range(8)], .35, bars=1, real_grid=[0, 1.2])
        long = make_song("sustained vowel", [0], 4, bars=2)
        ranked = rank_donors(target, [donor_profile(long), donor_profile(fast)])
        top, held = ranked
        self.assertEqual((top["id"],top["rate"],top["offsetBeats"]), (fast["id"],2,0))
        self.assertEqual(top["targetSubdivision"], "sixteenth notes")
        self.assertEqual(top["targetAttacks"], 16*67)
        self.assertEqual((top["attackCoverage"],top["wordCoverage"],top["shortCoverage"]), (1, 1, 1))
        self.assertGreater(top["score"], held["score"]+.25)
        self.assertGreaterEqual(held["directCoverage"], .99)
        self.assertLess(held["attackCoverage"], .2)
        # The suggested placement really repeats across an irregular 67-bar performance.
        part = dict(mic=1, startBar=0, endBar=67, sourceSong=fast['id'], section=top['section'],
                    voice=top['voice'], mode='gated', rate=top['rate'], offsetBeats=top['offsetBeats'],
                    repeat=top['repeat'], instruments=top['targetInstruments'])
        heard = compile_draft(target, {fast['id']: fast}, {'parts':[part]})['events']
        self.assertEqual(len(heard), 16*67)
        for event, note in zip(heard, target["parts"][0]["notes"]):
            self.assertAlmostEqual(event["start"], note[0], places=6)
            self.assertEqual(event["pitch"], note[2])

    def test_fast_source_can_slow_down_and_offbeat_keeps_its_phase(self):
        target = make_song("backing", [0.5,1.5,2.5,3.5], .2, bars=12, target=True)
        natural = make_song("offbeat", [.5,1.5,2.5,3.5], .2, bars=1)
        fast = make_song("double at source", [.25,.75,1.25,1.75,2.25,2.75,3.25,3.75], .1, bars=1, real_grid=[0, 3.15])
        straight = make_song("downbeats", [0,1,2,3], .2, bars=1)
        rows = rank_donors(target, map(donor_profile, (straight, fast, natural)), limit=None)
        self.assertLess([r["id"] for r in rows].index("offbeat"), [r["id"] for r in rows].index("downbeats"))
        per_song = {r["id"]: r for r in rows}
        self.assertEqual((per_song["double at source"]["rate"], per_song["double at source"]["phaseBeats"]), (.5, 0))
        self.assertEqual(per_song["downbeats"]["phaseBeats"], .5)
        self.assertGreater(per_song["offbeat"]["meterFit"], per_song["downbeats"]["meterFit"])
        self.assertEqual(rows[0]["targetSubdivision"], "quarter notes")

    def test_eighth_notes_are_distinguished_from_sixteenths_and_chords(self):
        target = make_song("backing", [i/2 for i in range(8)], .27, bars=14, target=True)
        pad = make_song("dummy", [0], 4, bars=14, target=True)["parts"][0]
        pad.update(id="pad", label="Wide string ensemble")
        pad['notes'] = sorted([a+j*.003,b,k+j,90] for a,b,k,_ in pad['notes'] for j in range(7))
        target["parts"].insert(0, pad)
        donor = make_song("donor", [i/2 for i in range(8)], .27, bars=1)
        long = make_song("held", [0], 4, bars=2)
        profiles = list(map(donor_profile, (donor,long)))
        winner = rank_donors(target,profiles)[0]
        self.assertEqual(winner['id'], "donor")
        self.assertEqual(winner['targetInstruments'], ['keys'])
        self.assertEqual(winner['targetSubdivision'], 'eighth notes')
        pad_match = rank_donors(target,profiles,instrument_ids=['pad'])[0]
        self.assertEqual(pad_match['id'], 'held')
        self.assertEqual(pad_match['targetAttacks'], 14)
        self.assertGreater(pad_match['durationCoverage'], .98)

    def test_nonfour_beat_evidence_uses_bar_fractions_in_the_measured_range(self):
        target = make_song("mixed", [i/4 for i in range(16)], .19, target=True)
        target['observedBeatsByBar'] = {"0": 3, "1": 4, "2": 4, "3": 5}
        profile = donor_profile(make_song("phrases", [0,1,2,3]))
        whole = rank_phrases(target, profile)[0]
        middle = rank_phrases(target, profile, first_bar=1, end_bar=3)[0]
        self.assertEqual(whole['targetSubdivision'], '1/16 of a measured bar')
        self.assertEqual(whole['observedBeatsPerBar'], [3,4,5])
        self.assertEqual(middle['targetSubdivision'], 'sixteenth notes')
        self.assertEqual(middle['observedBeatsPerBar'], [4])
        self.assertEqual(whole['phaseUnit'], 'quarter of a measured bar')

    def test_distinguishes_a_sung_word_from_a_pitch_tracker_attack(self):
        target = make_song("keys", [i/4 for i in range(16)], .19, target=True, real_grid=[0, 2., 4.1, 6.3, 8.4])
        voiced = make_song("one vowel per hit", [i/4 for i in range(16)], .19, bars=1)
        tracking = make_song("fragmented sustained vowel", [i/4 for i in range(16)], .19, bars=1, words=False)
        # Two long sung words suffice for a phrase, even when tracking splits them into many notes.
        split=tracking["bars"][1]/2
        tracking["sections"][0]["words"]=[["hold",0,split],["on",split,tracking["seconds"]]]
        a,b = rank_donors(target, list(map(donor_profile,(tracking,voiced))))
        self.assertEqual(a["id"], voiced["id"])
        self.assertGreater(a["wordCoverage"], b["wordCoverage"]+.7)
        self.assertGreater(a["score"], b["score"]+.12)

    def test_source_word_evidence_survives_speed_changes_and_real_rests(self):
        source = make_song("chant", [0], bars=2, real_grid=[0, 2, 4])
        source["voices"][0]["notes"] = [[.245, .44, 60, 100], [2.05, 2.19, 62, 90], [3.08, 3.28, 64, 95]]
        source["sections"][0]["words"] = [
            ["strike", .20, .43], ["echo", .235, .35], ["again", .255, .42], ["back", 2.05, 2.19],
            ["silent", 1.0, 1.2], ["before", 2.95, 3.18], ["ended", 3.04, 3.06],
        ]
        variants = {v["rate"]: v for v in donor_profile(source)["phrases"][0]["variants"]}
        for rate, variant in variants.items():
            self.assertEqual((variant["observedWordHits"], variant["distinctWords"], variant["activeSourceBars"]), (4,4,2))
            expected = {round(s * 48 / rate) for s in (.20, .235, .255, 2.05)}
            self.assertEqual(int(variant["masks"][1], 16), sum(1 << tick for tick in expected))
        # "echo" and "again" share a destination grid point only at double
        # speed. The model still knows both were observed in the source.
        self.assertEqual(int(variants[2]["masks"][1], 16).bit_count(), 3)
        target = make_song("held", [0], 4, bars=2, target=True, real_grid=[0, 2, 4])
        part = dict(mic=1, startBar=0, endBar=2, sourceSong=source["id"], section="phrase",
                    voice="singer", instruments=["keys"], rate=1, mode="gated")
        events = compile_draft(target, {source["id"]: source}, {"parts": [part]})["events"]
        self.assertAlmostEqual(events[0]["start"], .245)  # Actual audio still waits for the scored vowel.

    def test_profiles_are_portable_and_scored_per_selected_source_line(self):
        target = make_song("lead", [i/2 for i in range(8)], .25, bars=4, target=True)
        song = make_song("other song", [0], 1.5, bars=2)
        right = make_song("unused", [i/2 for i in range(8)], .25, bars=2)
        song["voices"].append(dict(right["voices"][0], id="second", label="Second singer"))
        song["sections"][0].update(words=right["sections"][0]["words"])
        profile = json.loads(json.dumps(donor_profile(song)))
        out = rank_phrases(target,profile,first_bar=1,end_bar=3)
        self.assertEqual(out[0]["voiceLabel"], "Second singer")
        self.assertEqual(out[0]["sectionLabel"], "Chorus")
        self.assertEqual(out[0]["strongestStartBar"],1)
        self.assertEqual(out[0]["strongestEndBar"],3)
        renamed = deepcopy(profile)
        renamed.update(title="Top song",artist="Named singer")
        self.assertEqual(rank_phrases(target,renamed)[0]["score"],rank_phrases(target,profile)[0]["score"])

    def test_whole_song_coverage_weights_original_source_evidence(self):
        target = make_song("pulse", [0,.5,1,1.5,2,2.5,3,3.5], .22, bars=24, target=True)
        one = make_song("one pass", [0,.5,1,1.5,2,2.5,3,3.5], .22, bars=1)
        repeated = make_song("four real bars", [0,.5,1,1.5,2,2.5,3,3.5], .22, bars=4)
        for i, word in enumerate(repeated["sections"][0]["words"]):
            word[0] = ["make", "it", "break", "it", "take", "it", "play", "it"][i % 8]
        rows = rank_donors(target,[donor_profile(one),donor_profile(repeated)])
        self.assertEqual([r["id"] for r in rows], ["four real bars", "one pass"])
        self.assertEqual(rows[0]["rawScore"],rows[1]["rawScore"])
        self.assertGreater(rows[0]["sourceConfidence"],rows[1]["sourceConfidence"])
        self.assertEqual([r["observedWordHits"] for r in rows],[32,8])
        self.assertGreater(rows[1]["score"],.8, "a genuinely precise short loop remains competitive")
        local = rank_phrases(target,donor_profile(one),first_bar=4,end_bar=5)[0]
        self.assertEqual(local["rawScore"],local["score"])

    def test_real_clock_limit_words_notes_and_the_gap_between_them(self):
        target = make_song("fast lead", [i/4 for i in range(16)], target=True, real_grid=[0, 2., 4., 5.6, 7.6])
        singer = make_song("singer", [i/2 for i in range(8)], bars=1, real_grid=[0, 2.])
        section, voice = singer["sections"][0], singer["voices"][0]
        pattern = vocal_attack_pattern(singer, section, voice)
        # 2x reaches exactly 125 ms in the first two bars; then the measured grid accelerates.
        self.assertIsNotNone(speed_window(target, pattern, 0, 2, 2, repeat=True))
        self.assertIsNone(speed_window(target, pattern, 0, 4, 2, repeat=True))
        self.assertEqual(rank_donors(target, [donor_profile(singer)])[0]["rate"], 1)
        # One held source note can still carry several words that are too fast.
        voice["notes"] = [[0, 2., 60, 95], [0, 2., 64, 85], [.05, 1.8, 67, 88]]
        section["words"] = [["one", .0, .059], ["two", .060, .20]]
        self.assertEqual(rank_phrases(target, donor_profile(singer)), [], "even half-time is too fast")
        part = dict(mic=1, startBar=0, endBar=2, sourceSong=singer["id"], section="phrase", voice="singer",
                    instruments=["keys"], rate=1)
        bad = draft_speed_violations(target, {"singer": singer}, [part])
        self.assertEqual({x["kind"] for x in bad}, {"word", "combined"})
        self.assertAlmostEqual(bad[0]["gap"], .060)
        # One timed word with two actual vocal re-entries, while the carrier keeps playing.
        section["words"] = [["long", .0, 1.]]
        voice["notes"] = [[0, .04, 60, 90], [.12, .5, 72, 88]]
        self.assertIsNone(speed_window(target, vocal_attack_pattern(singer, section, voice), 0, 1))
        # A vowel aligned 30 ms after its word counts once. A later separate
        # voiced consonant and a subsequent unpitched word cannot be 100 ms apart.
        voice["notes"] = [[.03, .09, 60, 95], [.20, .24, 60, 88]]
        section["words"] = [["now", 0, .1], ["later", .30, .45]]
        bad = draft_speed_violations(target, {"singer": singer}, [part])
        self.assertEqual([(x["kind"], round(x["gap"],3)) for x in bad], [("combined", .1)])
        section["words"][1][1] = .325
        self.assertEqual(draft_speed_violations(target, {"singer": singer}, [part]), [])

    def test_limit_detects_repeats_and_cross_donor_seams_exactly_on_the_playback_clock(self):
        lead = make_song("lead", [0, .1, 1], target=True, real_grid=[0, 2., 4., 6., 8.])
        first = make_song("first", [0, 3.8], bars=1, real_grid=[0, 2.])
        second = make_song("second", [.02], bars=1, real_grid=[0, 2.])
        a = dict(mic=1, startBar=0, endBar=1, sourceSong="first", section="phrase",
                 voice="singer", instruments=["keys"], rate=1)
        b = dict(a, sourceSong="second", startBar=1, endBar=2)
        sources = {"first":first, "second":second}
        self.assertEqual(draft_speed_violations(lead, sources, [a]), [])
        self.assertEqual(draft_speed_violations(lead, sources, [b]), [])
        self.assertEqual(draft_speed_violations(lead, sources, [a, dict(b, mic=2)]), [])
        bad = draft_speed_violations(lead, sources, [a,b])
        self.assertAlmostEqual(min(x["gap"] for x in bad), .11)
        self.assertAlmostEqual(min(x["gap"] for x in draft_speed_violations(lead, sources,
                               [dict(a, endBar=3, repeat=True)])), .1)
        # The only rate that clears the fast seam would halve the singer's
        # original tempo. The arrangement must discard it instead.
        self.assertEqual(rank_phrases(lead, donor_profile(first)), [])
        expected_words = compile_draft(lead, sources, {"parts":[a,b]}, words_only=True)["words"]
        self.assertEqual([round(w["start"], 3) for w in expected_words], [0, 1.9, 2.01])

    def test_ordered_progression_inserts_a_short_rest_for_a_tight_phrase_transition(self):
        target = make_song("dance", [0, 1, 2, 3], target=True, real_grid=[0, 2, 4, 6, 8])
        singer = make_song("vocal", [0], bars=2, real_grid=[0, 2, 4])
        target["revision"] = singer["revision"] = "1"
        sec = singer["sections"][0]
        singer["sections"] = [
            dict(sec, id="verse", label="Verse", startBar=0, endBar=1, start=0, end=2,
                 words=[["verse", .50, .6], ["end", 1.94, 1.99]]),
            dict(sec, id="chorus", label="Chorus", startBar=1, endBar=2, start=2, end=4,
                 words=[["chorus", 2.01, 2.12], ["end", 3.5, 3.60]]),
        ]
        singer["voices"][0]["notes"] = [[a, b, 60, 100] for section in singer["sections"]
                                         for _, a, b in section["words"]]
        match = dict(voice="singer", section="verse", rate=1, phaseBeats=0, reason="verse fit")
        result = donor_draft(target, singer, match, "ordered")
        self.assertEqual(result["sequence"], "ordered")
        lane = [p for p in result["parts"] if p["mic"] == 1]
        self.assertEqual([(p["section"], p["rate"]) for p in lane[:2]], [("verse", 1), ("chorus", 1)])
        self.assertGreater(lane[1]["offsetBeats"], 0)
        self.assertEqual(lane[-1]["endBar"], 4)
        sources = {target["id"]:target, singer["id"]:singer}
        self.assertEqual(draft_speed_violations(target, sources, result["parts"]), [])
        words = compile_draft(target, sources, result, words_only=True)["words"]
        self.assertTrue(all(b["start"]-a["start"] >= .125-1e-8 for a,b in zip(words, words[1:])))

    def test_missing_material_is_ineligible(self):
        target = make_song("same", [0,1], target=True)
        no_voice = make_song("no track", [0])
        no_voice["voices"] = []
        silence = make_song('silence', [0])
        silence["sections"][0]["text"] = ""
        self.assertEqual(rank_donors(target,[donor_profile(s) for s in (no_voice,silence,target)]), [])
        donor = donor_profile(make_song('another', [0,1]))
        self.assertEqual(rank_donors(target,[donor],instrument_ids=['missing']), [])
        with self.assertRaises(ValueError):
            rank_phrases(target,donor,first_bar=3,end_bar=2)


if __name__ == "__main__":
    unittest.main()
