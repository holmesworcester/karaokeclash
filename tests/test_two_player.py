"""One saved performance, with two active inputs and the same recorded clock."""
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

import backing_instruments
from audience import Pane
from desk import Desk
import karaoke_files
import oke
from oke_library import ComposeCatalog
import test_word_effects as fixture
import two_player


PAIR = """B + D sing DuetFixture.robot
  sound = "doin-it-right"
  split = lines
C sings DuetFixture.nate
""" + fixture.DRY


class TwoPlayerDesk(fixture.WordRecording):
    def switch(self, enabled):
        d = self.desk
        d.duo_button.set_active(enabled)
        fixture.native.BuiltDesk.wait_for(self, lambda: d.ready and not d.loading and d.preparing_version is None)
        d.window.show_all()
        d.tick()
        return list(d.builder_songs.values())

    def test_one_robot_takes_both_lines_and_the_lead_takes_the_guest_verse(self):
        d = self.open(PAIR)
        d.seek_to(5.5)
        originals = list(d.builder_songs.values())
        self.assertEqual(len(originals), 4)
        red, blue = self.switch(True)
        self.assertEqual(d.test.assigned, [0, 3])
        self.assertEqual(d.stage.shown, [0, 3])
        self.assertTrue(d.screen_menu.choices["panes", "2"].get_active())
        for widgets in (d.mic_mix.mic_rows, d.chains_view.mic_chains, d.device_choices[:4]):
            self.assertEqual([i for i, w in enumerate(widgets) if w.get_visible()], [0, 3])
        self.assertAlmostEqual(d.sections.position(), 5.5, places=2)
        self.assertEqual([s["title"].split(" · ")[-1] for s in (red, blue)], ["Red", "Blue"])
        self.assertEqual([w for w, _ in two_player.lines(red)], [["Doing", "it"], ["Right"]])
        self.assertEqual([a[0] for a, _ in two_player.lines(blue)], ["say", "One", "never", "Three", "say"])
        self.assertEqual(red["builderDips"], [8., 14.])
        self.assertTrue(red["builderNotes"])
        self.assertTrue(all(set(p.mics) <= {1, 4} and not p.replies for p in red["okeSections"]))
        self.assertTrue(red["recordedPhrases"])
        restored = self.switch(False)
        self.assertEqual([s["rows"] for s in restored], [s["rows"] for s in originals])
        self.assertAlmostEqual(d.sections.position(), 5.5, places=2)
        self.assertTrue(all(w.get_visible() for w in d.mic_mix.mic_rows))

    def test_an_uncached_graph_builds_the_next_arrangement_and_follows_the_switch(self):
        d = self.open(PAIR)
        d.open_audio = lambda: True
        folder = self.root / "Arrangements"
        folder.mkdir()
        (folder / "first.oke").write_text(PAIR)
        (folder / "second.oke").write_text("duo drop C\n" + PAIR)
        (folder / "set.graph.oke").write_text("""mix "Set"
  start = first
node first "First"
  use "first.oke"
  -> second "Last"
node second "Second"
  use "second.oke"
""")
        catalog = d.compose_view.catalog
        catalog.works = karaoke_files.scan(self.root, {})
        d.duo_button.set_active(True)
        self.assertTrue(d.compose_view.open_entry("oke:set.graph.oke"))
        q = d.playlist
        self.assertTrue(q.auto_advance)
        self.assertEqual([i["piece"] for i in q.entries], ["oke:first.oke", "oke:second.oke"])
        wait = fixture.native.BuiltDesk.wait_for
        wait(self, lambda: d.ready and not d.preparing_version and q.next_item["version"])
        self.assertEqual([s["builderMic"] for s in d.builder_songs.values()], [1, 4])
        self.assertEqual(d.backing["builderVersion"], q.current["version"])
        self.assertFalse(d.backing["duoReturns"])
        q.step(1, play=False)
        wait(self, lambda: d.ready and not d.preparing_version)
        self.assertEqual(d.backing["builderVersion"], q.current["version"])
        self.assertEqual(d.backing["duoReturns"][0]["role"], "voice")
        self.assertEqual(len(self.switch(False)), 4)

    def test_switch_preserves_the_active_hold_and_its_release(self):
        d = self.open(PAIR + '  hold bars 1..2 "Warmup"\n')
        d.seek_to(2.5)
        self.switch(True)
        self.assertEqual(d.sections.active_hold, 0)
        self.assertEqual(d.backing["end"], 4.)
        self.assertAlmostEqual(d.sections.position(), 2.5, places=2)
        d.sections.loop_off_button.clicked()
        self.switch(False)
        self.assertEqual(d.sections.released_holds, {0})
        self.assertIsNone(d.sections.active_hold)
        self.assertEqual(d.backing["end"], 16.)
        self.assertAlmostEqual(d.sections.position(), 2.5, places=2)

    def test_dropped_singer_returns_on_the_backing_bus(self):
        d = self.open("duo drop C\n" + PAIR)
        red, blue = self.switch(True)
        self.assertEqual([w[0] for w, _ in two_player.lines(blue)], ["say", "never", "say"])
        self.assertEqual([s["role"] for s in red["duoReturns"]], ["voice"])
        _, bus = backing_instruments.load_backing_with_stems(red, Path(red["bed"]))
        meta, samples = bus[-1]
        self.assertEqual(meta["label"], "Backing vocals")
        recorded = samples.reshape(-1, 2)[:, 0].astype(np.float32)
        self.assertGreater(fixture.level(recorded, 8.1, 9.9), 1000)
        self.assertLess(fixture.level(recorded, 2., 3.), 1)


class TwoPlayer(unittest.TestCase):
    def test_the_mixer_disconnects_spare_ports_and_respects_blue_on_a_four_input_box(self):
        d = Desk.__new__(Desk)
        d.audio = Mock()
        d.audio.call.return_value = 0
        ports = [f"MOTU M4 In:capture_AUX{i}" for i in range(4)]
        d.audio.ports.side_effect = lambda capture: ports if capture else []
        d.session = dict(routes=[""] * 6)
        d.two_player = True
        d.routes = [*ports, "", ""]
        d.autoroute()
        self.assertEqual(d.routes[:4], [ports[0], "", "", ports[3]])
        del ports[2:]
        d.routes[3] = ""
        d.autoroute()
        self.assertEqual(d.routes[:4], [ports[0], "", "", ports[1]])
        self.assertEqual(d.session["routes"], [""] * 6)

    def test_switch_keeps_the_other_instrument_in_the_mix_without_doubling_drums(self):
        draft = dict(parts=[dict(section="verse", mic=i, startBar=0, endBar=4, instruments=[part])
                            for i, part in [(1, "bass"), (2, "pad")]],
                     okeLevels=dict(duo=dict(prefer=[(2, 4, 2)])))
        lead = dict(bars=[0, 1, 2, 3, 4], seconds=4, _stems={"backing": "instrumental.wav"})
        runs, missing = two_player.plan(draft, lead)
        self.assertEqual(runs, [(0, 2, (1,)), (2, 4, (2,))])
        self.assertEqual(missing, {"other": [0, 1], "bass": [2, 3]})
        songs = {1: {}, 2: dict(recordedPhrases=[("clip", 0, 1, 1.8, 2.8, 1.8, 2.8)])}
        windows = two_player.backing_windows(runs, draft, lead, songs)
        self.assertEqual(windows, [(0., 1.8, (1,)), (1.8, 4., (2,))])
        lead["_stems"].update(two_player.return_media(draft, lead))
        bed = np.full(4 * 48000 * 2, 500, np.int16)
        song = dict(duoReturns=two_player.backing_returns(draft, lead, missing))
        with patch.object(backing_instruments, "decode", return_value=bed + 1500):
            drums, rest = backing_instruments.returned_stems(song, bed, [])
        self.assertEqual(drums[1][1000] + rest[1][1000], 2000)
        lead["_stems"] = {"inst:other": "pad.wav", "inst:bass": "bass.wav"}
        returns = two_player.backing_returns(draft, lead, missing)
        self.assertEqual({r["path"]: r["spans"] for r in returns},
                         {"pad.wav": [(0., 2.)], "bass.wav": [(2., 4.)]})
        with patch.object(backing_instruments, "decode", return_value=bed):
            _, pad, bass = backing_instruments.returned_stems(dict(duoReturns=returns), bed, [])
        self.assertEqual((pad[1][96000], bass[1][96000]), (500, 0))
        self.assertEqual((pad[1][-96000], bass[1][-96000]), (0, 500))

    def test_an_original_shows_the_lyrics_once_and_leaves_red_free_for_a_chant(self):
        lead, chant = {"id": "song"}, {"id": "chant"}
        desk = SimpleNamespace(two_player=True, active_mics=(0, 3), songs={"song": lead},
                               strips=[dict(lyrics="song") for _ in range(4)])
        panes = [SimpleNamespace(desk=desk, index=i) for i in range(4)]
        self.assertEqual([Pane.song_for(p, lead, None) for p in panes], [None, None, None, lead])
        desk.chant_choice = SimpleNamespace(pane_song=lambda lane: chant if lane == 0 else None)
        self.assertEqual([Pane.song_for(p, lead, None) for p in panes], [chant, None, None, lead])

    def test_guests_keep_their_voice_between_lines_without_overwriting_a_lead(self):
        def part(*times):
            return dict(rows=dict(lead=[(["line"], [[a, b]]) for a, b in times]), continuousGuide="guide")
        songs = {0: part((2100, 2300)), 2: part((0, 900), (1200, 2000), (2400, 3000))}
        windows = two_player.lead_windows(songs, dict(parts=[], leadMics=[0, 2]), dict(seconds=3), [])
        self.assertEqual(windows, [(0., 2., (2,)), (2., 2.4, (0,)), (2.4, 3., (2,))])

    def test_switch_at_pickup_then_restore_the_original_mic_settings(self):
        events = [dict(mic=1, time=0, values=dict(volume=80)),
                  dict(mic=2, time=0, values=dict(volume=50, hold=True)),
                  dict(mic=1, time=4, values=dict(volume=70)),
                  dict(mic=2, time=5, until=7, values=dict(throw=True))]
        windows = [(0., 1.8, (1,)), (1.8, 6., (2, 3)), (6., 8., (1,))]
        mapped = two_player.cues(events, 1, windows)
        self.assertEqual([e["time"] for e in mapped], [0., 1.8, 5., 6.])
        self.assertEqual(mapped[1]["values"], dict(volume=50, hold=True, pan=0))
        self.assertEqual(mapped[2]["until"], 6.)
        self.assertEqual(mapped[3]["values"], dict(volume=70, hold=None, pan=None))

    def test_all_paths_use_the_same_nodes_including_the_splice_and_forks(self):
        root = Path(__file__).resolve().parents[1] / "examples/continuous-mix"
        import oke_graph
        graph = oke_graph.load_graph(root / "continuous-mix.graph.oke")
        catalog = ComposeCatalog(None)
        catalog.works = {p.name: dict(text=p.read_text(), path=p) for p in root.glob("[0-9]*.oke")}
        catalog.works["mix"] = dict(graph=graph)
        visited = set()
        for variation in graph.variations:
            entries = catalog.mix_entries("mix", variation)
            self.assertEqual(entries[0]["graphMeta"]["nodeId"], graph.start)
            for item in entries:
                self.assertEqual(item["pieceText"], catalog.works[item["piece"]]["text"])
                visited.add(item["piece"])
        graph_pieces = {Path(n.use).name for n in graph.nodes.values()}
        self.assertTrue(visited <= graph_pieces)
        self.assertEqual(len(visited), len(graph_pieces))

    def test_every_continuous_mix_node_parses_and_preferences_name_real_parts(self):
        pieces = sorted((Path(__file__).resolve().parents[1] / "examples/continuous-mix").glob("[0-9]*.oke"))
        self.assertGreaterEqual(len(pieces), 21)
        for piece in pieces:
            with self.subTest(piece=piece.name):
                oke.parse(piece.read_text(), directory=piece.parent)
        with self.assertRaisesRegex(ValueError, "declared"):
            oke.parse("duo drop D\n" + fixture.DRY)
        with self.assertRaisesRegex(ValueError, "overlapping"):
            oke.parse("duo prefer B bars 1..4\nduo prefer C bars 4..5\n" + PAIR)
