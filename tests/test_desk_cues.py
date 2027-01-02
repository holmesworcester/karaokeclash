"""Tests for .oke-exclusive lyric/bar cue points, 2-column Compose layout, search placeholder,
larger previews/text, flush icon-denoted IN/OUT cue bars, and cue-point skip."""
from __future__ import annotations

from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

_REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO / "linux-four"))
sys.path.insert(0, str(_REPO / "tests"))

import desk_cues  # noqa: E402
import desk_layout  # noqa: E402
import oke  # noqa: E402
from performance_playlist import PerformancePlaylist  # noqa: E402


def _pump(seconds=0.05):
    end = GLib.get_monotonic_time() + int(seconds * 1_000_000)
    while GLib.get_monotonic_time() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        GLib.usleep(5_000)


SAMPLE_OKE = """A leads Alpha.full
  cue in bar 2 "Intro" // Synth riff opens
  cue in 2 bars before "sweet dreams are made" "Runway" // 2-bar runway before verse
  cue out after "to the wall" "Early" // End of bar after Window/Wall
  cue out after "to the wall" #2 "Main" // End of bar after 2nd Window/Wall
  cue out bar 60 "Max" // Tight full-song end
"""


def _sample_recording():
    bars_64 = [i * 2.0 for i in range(65)]
    return dict(
        id="alpha",
        title="Alpha Song",
        artist="Artist A",
        bpm=120.0,
        start=0.0,
        end=128.0,
        loop=False,
        downbeats=bars_64,
        beats=[i * 0.5 for i in range(257)],
        track="",
        rows={
            "lead": [
                (["Sweet", "dreams", "are", "made"], [[12100, 12500], [12550, 12950], [13000, 13300], [13350, 13800]]),
                (["to", "the", "wall"], [[38100, 38400], [38450, 38750], [38800, 39400]]),
                (["to", "the", "wall"], [[78100, 78400], [78450, 78750], [78800, 79500]]),
            ]
        },
    )


class TestOkeExclusiveCues(unittest.TestCase):
    def test_oke_parse_cues_and_lyric_to_bar_resolution(self):
        ins, outs = oke.parse_cues(SAMPLE_OKE)
        self.assertEqual(len(ins), 2)
        self.assertEqual(len(outs), 3)
        self.assertEqual(ins[0]["bar"], 2)
        self.assertEqual(ins[0]["description"], "Synth riff opens")
        self.assertEqual(ins[1]["beforeBars"], 2)
        self.assertEqual(outs[1]["match"], 2)

        # Also verify full oke.parse() accepts `cue in` / `cue out` lines natively!
        lead, _, _, settings = oke.parse(SAMPLE_OKE)
        self.assertEqual(lead, "Alpha")
        self.assertEqual(len(settings.get("cueIns", [])), 2)
        self.assertEqual(len(settings.get("cueOuts", [])), 3)

        # Lyric resolution snaps OUT strictly to the END of the bar containing the last word!
        rec = _sample_recording()
        resolved = desk_cues.resolve_oke_cues(SAMPLE_OKE, rec)
        # "Sweet dreams..." starts at 12.1s (bar 7, 12..14s) -> 2 bars before = bar 5 (t=8.0s)
        self.assertEqual(resolved["cue_ins"][0]["bar"], 2)
        self.assertEqual(resolved["cue_ins"][0]["time_sec"], 2.0)
        self.assertEqual(resolved["cue_ins"][1]["bar"], 5)
        self.assertEqual(resolved["cue_ins"][1]["time_sec"], 8.0)

        # 1st "to the wall" ends at 39.4s -> inside bar 20 (38..40s) -> exits at end of bar 20 (40.0s)!
        self.assertEqual(resolved["cue_outs"][0]["bar"], 20)
        self.assertEqual(resolved["cue_outs"][0]["time_sec"], 40.0)
        # 2nd "to the wall" ends at 79.5s -> inside bar 40 (78..80s) -> exits at end of bar 40 (80.0s)!
        self.assertEqual(resolved["cue_outs"][1]["bar"], 40)
        self.assertEqual(resolved["cue_outs"][1]["time_sec"], 80.0)
        # Bar-anchored Max at bar 60 -> end of bar 60 (120.0s)
        self.assertEqual(resolved["cue_outs"][2]["bar"], 60)
        self.assertEqual(resolved["cue_outs"][2]["time_sec"], 120.0)

        # Short labels & tooltips
        self.assertEqual(desk_cues.short_cue_label(resolved["cue_ins"][0], "in"), "b2 Intro")
        self.assertEqual(desk_cues.short_cue_label(resolved["cue_outs"][0], "out"), "b20 Early")
        tip = desk_cues.cue_tooltip(resolved["cue_outs"][0], "out")
        self.assertIn("Bar 20", tip)
        self.assertIn("to the wall", tip)
        self.assertIn("End of bar after Window/Wall", tip)

    def test_ingestion_suggest_chorus_cues_works_on_real_songs(self):
        root = Path("/mnt/storage/holmes-karaoke/Karaoke/Songs")
        for song_dir in ("Kanye West — Stronger", "Beyoncé — Run the World (Girls)", "Oasis — Wonderwall"):
            af = root / song_dir / "analysis.json"
            if not af.is_file():
                continue
            analysis = json.loads(af.read_text(encoding="utf-8"))
            suggested = desk_cues.suggest_chorus_cues_oke(analysis)
            self.assertGreaterEqual(len(suggested), 2, f"Expected cue in + chorus cue outs for {song_dir}")
            ins, outs = oke.parse_cues("A leads Song.full\n" + "\n".join(suggested) + "\n")
            self.assertGreaterEqual(len(ins), 1)
            self.assertGreaterEqual(len(outs), 1, f"Expected at least 1 chorus-end cue out for {song_dir}")

    def test_skip_exits_on_next_oke_cue_out_and_double_skip_jumps_now(self):
        class FakeAudio:
            def __init__(self):
                self.playing = True

            def call(self, name, *args):
                if name == "playing":
                    return self.playing
                return None

        rec = _sample_recording()

        class FakeDesk:
            def __init__(self):
                self.session = {}
                self.ready = True
                self.audio = FakeAudio()
                self.songs = {"alpha": rec, "beta": dict(rec, id="beta", title="Beta Song")}
                self.backing = rec
                self.versions = type("V", (), {"extra": {}, "default": lambda self, k: ""})()
                self.master_clock = None
                self.duration = 128.0
                self.pos = 10.0  # bar 6
                self.info = ""
                self.loaded = []
                self.preparing_version = None
                self.builder_request = 0
                self.resume_playing = False
                self.version_autoplay = True

            def save(self):
                pass

            def playhead_position(self):
                return self.pos

            def load_playlist_item(self, item, play):
                self.loaded.append((item["id"] if item else None, play))
                if item:
                    self.backing = self.songs[item["song"]]

        desk = FakeDesk()
        pl = PerformancePlaylist(desk)
        i1 = pl.enqueue("alpha", text=SAMPLE_OKE)
        i2 = pl.enqueue("beta", text="A leads Beta.full\n")
        pl.activate(i1["id"], True)
        desk.loaded.clear()

        # 1st Skip while playing at t=10s -> arms exit at next .oke cue out (b20, t=40.0s)!
        pl.step(1)
        self.assertEqual(pl.current["id"], i1["id"])
        self.assertIsNotNone(pl.armed_cue_out)
        self.assertEqual(pl.armed_cue_out["bar"], 20)
        self.assertEqual(desk.loaded, [])

        # Before bar 20 end -> keeps playing
        desk.pos = 36.0
        self.assertFalse(pl.check_queued_advance())
        self.assertEqual(pl.current["id"], i1["id"])

        # Reaches bar 20 end (40.0s) -> automatically transitions to Beta!
        desk.pos = 40.0
        self.assertTrue(pl.check_queued_advance())
        self.assertEqual(pl.current["id"], i2["id"])
        self.assertIsNone(pl.armed_cue_out)
        self.assertEqual(desk.loaded[-1], (i2["id"], True))

        # Double-Skip escape hatch while already armed -> jumps immediately!
        pl.activate(i1["id"], True)
        desk.pos = 10.0
        desk.loaded.clear()
        pl.step(1)
        self.assertIsNotNone(pl.armed_cue_out)
        pl.step(1)
        self.assertEqual(pl.current["id"], i2["id"])
        self.assertEqual(desk.loaded[-1], (i2["id"], True))

    def test_base_desk_css_has_larger_text_and_cue_styles(self):
        self.assertIn(".pl-title {font-size:13.5px", desk_layout.DESK_CSS)
        self.assertIn("button.cue-btn.cue-past", desk_layout.DESK_CSS)


class TestDeskCuesUI(unittest.TestCase):
    def test_two_column_compose_search_placeholder_larger_previews_and_oke_cue_bars(self):
        import desk as desk_mod
        from desk_audio import DeskAudio

        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, KARAOKE_SONG_BUILDER_DB=str(directory / "takes.sqlite3")))
        self.enterContext(patch("desk.STATE", directory / "session.json"))
        rec = _sample_recording()
        self.enterContext(patch("desk.catalog", return_value={
            "alpha": rec,
            "beta": dict(rec, id="beta", title="Beta Song", artist="Artist B"),
        }))
        self.enterContext(patch.object(DeskAudio, "resources"))
        windows = self.enterContext(ExitStack())

        d = desk_mod.Desk()
        windows.callback(d.window.destroy)
        d.set_screen("compose")
        _pump(0.08)

        # 1. Column 2 (.oke lyrics inspector) is removed — clean 2-column Paned layout!
        comp = d.compose_view
        self.assertFalse(hasattr(comp, "oke_view_box"))
        self.assertFalse(hasattr(comp, "preview_scroll"))
        self.assertEqual(len(comp._panes), 1)

        # 2. Magnifying glass is the placeholder INSIDE the search field (no external primary icon!)
        self.assertIsNone(d.library.search.get_icon_name(Gtk.EntryIconPosition.PRIMARY))
        self.assertIn("🔍", d.library.search.get_placeholder_text() or "")

        # 3. Preview windows are larger (>= 210px wide, >= 120px tall)
        pw, ph = d.mic_mix.previews[0].get_size_request()
        self.assertGreaterEqual(pw, 210)
        self.assertGreaterEqual(ph, 120)

        # 4. Expand a playlist row -> IN/OUT cue bars read EXCLUSIVELY from .oke text!
        i1 = d.playlist.enqueue("alpha", text=SAMPLE_OKE)
        d.playlist.enqueue("beta", text="A leads Beta.full\n")
        d.playlist.state["current"] = i1["id"]
        comp.toggle_expand(i1["id"])
        _pump(0.1)

        self.assertTrue(comp.cue_in_bar.get_visible())
        self.assertTrue(comp.cue_out_bar.get_visible())
        in_children = comp.cue_in_bar.get_children()
        out_children = comp.cue_out_bar.get_children()
        self.assertIsInstance(in_children[0], Gtk.DrawingArea)
        self.assertIsInstance(out_children[0], Gtk.DrawingArea)
        self.assertIsInstance(in_children[1], Gtk.FlowBox)
        self.assertIsInstance(out_children[1], Gtk.FlowBox)

        stage_kids = comp.editor_stage.get_children()
        self.assertLess(stage_kids.index(comp.cue_in_bar), stage_kids.index(comp._stage_row))
        self.assertLess(stage_kids.index(comp._stage_row), stage_kids.index(comp.cue_out_bar))

        self.assertEqual([b.get_label() for _, b in comp._cue_in_buttons], ["b2 Intro", "b5 Runway"])
        self.assertEqual([b.get_label() for _, b in comp._cue_out_buttons], ["b20 Early", "b40 Main", "b60 Max"])
        self.assertIn("Synth riff opens", comp._cue_in_buttons[0][1].get_tooltip_text())
        self.assertIn("End of bar after Window/Wall", comp._cue_out_buttons[0][1].get_tooltip_text())

        # 5. Playhead moving past a cue point greys it out (.cue-past) live!
        d.ready = True
        d.backing = d.songs["alpha"]
        d.duration = 128.0
        with patch.object(d, "playhead_position", return_value=50.0):
            comp.sync_playhead()
        self.assertTrue(comp._cue_in_buttons[0][1].get_style_context().has_class("cue-past"))
        self.assertTrue(comp._cue_out_buttons[0][1].get_style_context().has_class("cue-past"))
        self.assertFalse(comp._cue_out_buttons[1][1].get_style_context().has_class("cue-past"))
        self.assertTrue(comp._cue_out_buttons[1][1].get_style_context().has_class("cue-next"))
        self.assertFalse(comp._cue_out_buttons[2][1].get_style_context().has_class("cue-past"))


if __name__ == "__main__":
    unittest.main()
