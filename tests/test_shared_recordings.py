"""Exercise the same completed extraction in the builder and native operator desk."""
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import mido
import numpy as np

from test_desk_playlist import Desk, DeskAudio, decode, playback_files, pump, render
from song_builder import Builder
from test_singing import prepare_vocal


class SharedRecordings(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("desk.STATE", self.root / "session.json"))
        self.enterContext(patch("song_import.IMPORTS", self.root / "requests"))

    def desk(self):
        desk = Desk()
        self.addCleanup(desk.window.destroy)
        desk.open_audio = lambda: True
        pump()
        return desk

    def refresh(self, desk):
        desk.refresh_recordings()
        limit = time.monotonic() + 5
        while desk.library_scan is not None and time.monotonic() < limit:
            pump()
        self.assertIsNone(desk.library_scan, desk.info)

    def check_ids(self, desk, builder):
        rows = builder.catalog()
        ids = [desk.versions.recordings.get(k, k) for k in desk.library.items if k in desk.browser_songs]
        self.assertCountEqual(ids, [r["id"] for r in rows])
        return [r["id"] for r in rows if r.get("playlist")]

    def test_completed_recording_joins_running_desk_with_its_own_clock_and_scores(self):
        zone = self.root / "tracks/midi-zone"
        zone.mkdir(parents=True)
        subprocess.run([sys.executable, Path(__file__).with_name("midi_zone_fixture.py"), zone], check=True)
        db = self.root / "takes.sqlite3"
        self.enterContext(patch.dict(os.environ, KARAOKE_MIDI_ZONE=str(zone), KARAOKE_SONG_BUILDER_DB=str(db)))
        builder = Builder(zone, db)
        originals = {r["key"]: dict(id=r["key"], title=r["title"], artist=r["artist"], track=r["key"],
                                    label=r["title"], rows={}, bpm=100, start=0, end=8, loop=False)
                     for r in builder.catalog()}
        self.enterContext(patch("desk.catalog", return_value=originals))
        self.enterContext(patch.object(DeskAudio, "resources"))
        key = "playlist-fixture--123abc"
        folder = builder.finished.folder(key)
        folder.mkdir(parents=True)
        # Same displayed title and artist as a different recording in the original catalog.
        data = dict(title="Firework fixture", artist="Test", downbeats=[.1, 2.1, 4.1, 6.1], bpm=120,
                    rows=[[["signal"], [[250, 1100]]]], key="D major", backingHarmonyMs=[[320, 670, [3]]],
                    lyricRegions=[dict(kind="verse", startMs=250, endMs=1100)],
                    extraction=dict(lyricPart="vocals", arrangementMidi="all-parts.mid",
                                    parts={"vocals": dict(role="mixed-vocals", label="Voice", midi="vocals.mid")}))
        (folder / "analysis.json").write_text(json.dumps(data))
        (folder / "source.json").write_text('{"seconds":8}')
        for name, filename in (("backing", "recording"), ("guide", "vocal-source"), ("drums", "vocal-source")):
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", zone/"assets"/(filename+".wav"),
                            "-c:a", "wavpack", folder/(name+".wv")], check=True)
        assets = sorted((zone / "assets").glob("*.mid"))
        shutil.copyfile(assets[0], folder / "all-parts.mid")
        shutil.copyfile(assets[1], folder / "vocals.mid")
        desk = self.desk()
        self.assertEqual(self.check_ids(desk, builder), [])
        bad = folder.with_name("bad")
        bad.mkdir()
        (bad / "complete.json").write_text("{}")
        (bad / "analysis.json").write_text("{")
        (bad / "source.json").write_text("{}")
        (folder / "complete.json").write_text("{}")
        # A broken copy should neither block the other songs nor require a restart to repair.
        (folder / "drums.wv").rename(folder / "drums.next.wv")
        with self.assertLogs(level="WARNING"):
            self.refresh(desk)
        self.assertNotIn(key, desk.songs)
        (folder / "drums.next.wv").rename(folder / "drums.wv")
        self.refresh(desk)
        self.assertEqual(self.check_ids(desk, builder), [key])
        self.assertNotIn(key, desk.audio.backing_ids, "Browsing should not load a score into the mixer")
        (folder / "analysis.json").write_text(json.dumps(dict(data, key="E major")))
        self.refresh(desk)
        song = desk.songs[key]
        built = builder.finished.load(key, None)
        self.assertEqual(song["downbeats"], built["bars"])
        self.assertEqual(song["key"], "E major")
        self.assertEqual(song["backingHarmonyMs"], data["backingHarmonyMs"])
        self.assertEqual([p.suffix for p in playback_files(song)], [".wv", ".wv"])
        for recording in (key, "studio-firework/full"):
            self.assertEqual(desk.library.items[recording].get_accessible().get_name(), "Firework fixture · Test")
        desk.library.search.set_text("signal")
        pump()
        for recording in (key, "studio-firework/full"):
            self.assertFalse(desk.library.items[recording].get_child_visible())
        desk.library.search.set_text("firework")
        for recording in (key, "studio-firework/full"):
            self.assertTrue(desk.library.items[recording].get_child_visible())
        guide = prepare_vocal(song, source="extracted")
        self.assertTrue(np.any(guide[12000:48000]))
        self.assertFalse(np.any(guide[56000:]))
        q = desk.playlist
        q.enqueue(key)
        q.activate(q.entries[0]["id"], True)
        section = next(code for code, _ in desk.section_menu(key) if code.startswith("section/"))
        region = desk.slot_region(1, section)
        self.assertEqual((region["start"], region["end"]), (.25, 1.1))
        desk.install()
        self.assertTrue(desk.ready, desk.info)
        self.assertTrue(desk.audio.call("playing"))
        self.assertEqual(desk.active_path, folder / "backing.wv")
        self.assertTrue(all(desk.carrier_names))
        self.assertIn("all", desk.audio.version_labels[key])
        self.assertTrue(desk.audio.call("has_carrier", desk.backing["backingScoreId"].encode()))
        self.assertGreater(np.max(abs(render(desk, 8000))), .02)
        for pane in desk.stage.panes:
            self.assertTrue(pane.lines_at(song, desk.backing, .5, None)[0])
        desk.strips[desk.playing_slot - 1]["playback_mode"] = "stripped"
        desk.select_source()
        desk.install()
        self.assertEqual(desk.active_path, folder / "drums.wv")
        self.assertGreater(np.max(abs(render(desk, 8000))), .02)
        # Percussion is useful on the drum bus but cannot drive a pitched vocoder.
        kit = mido.MidiFile(assets[2])
        for track in kit.tracks:
            for msg in track:
                if hasattr(msg, "channel"):
                    msg.channel = 9
        kit.save(folder / "backing-only.mid")
        desk.configure()
        self.assertNotIn("backing-only", desk.audio.version_labels[key])
        self.assertTrue(all(desk.carrier_names))
        # A late-arriving transcription and a saved take keep the same identity.
        shutil.copyfile(assets[2], folder / "backing-only.mid")
        desk.configure()
        self.assertIn("backing-only", desk.audio.version_labels[key])
        built.pop("_soundfont")
        take = builder.store.save(dict(song=key, name="Soundcheck", parts=[]), {key: built})
        desk.refresh_versions()
        self.assertEqual(self.check_ids(desk, builder), [key])
        desk.compose_view.arrangements_btn.clicked()
        self.assertTrue(desk.library.items["arr:" + take["id"]].get_child_visible())
        self.assertFalse(desk.library.items[key].get_child_visible())
        desk.library.search.set_text("signal")
        self.assertFalse(desk.library.items["arr:" + take["id"]].get_child_visible())
        desk.library.search.set_text("firework")
        desk.compose_view.originals_btn.clicked()
        self.assertTrue(desk.library.items[key].get_child_visible())
        self.assertEqual(q.current["version"], "")
        self.assertTrue(desk.audio.call("playing"))
        desk.reload_songs()
        self.assertIn(key, desk.browser_songs)

    @unittest.skipUnless(os.environ.get("KARAOKE_TEST_INSTALLED_PLAYLIST"), "requires installed recordings")
    def test_all_installed_ids_and_playback_from_the_extraction_archive(self):
        desk = self.desk()
        builder = Builder(desk.audio.zone.site, self.root / "check.sqlite3")
        keys = self.check_ids(desk, builder)
        self.assertTrue(keys)
        markers = builder.finished.root.glob("*/complete.json")
        self.assertCountEqual(keys, ["playlist-" + marker.parent.name for marker in markers])
        for key in keys:
            song = desk.songs[key]
            folder = builder.finished.folder(key)
            self.assertEqual(playback_files(song), (folder / "backing.wv", folder / "drums.wv"))
            verified = json.loads((folder / "stems-verified.json").read_bytes())
            for stem in ("backing", "drums", "guide"):
                self.assertTrue((folder / (stem + ".wv")).stat().st_size, key)
                self.assertEqual(len(verified[stem]), 64, key)
            self.assertTrue((folder / "all-parts.mid").stat().st_size)
            for lane in song["rows"].values():
                for words, spans in lane:
                    self.assertEqual(len(words), len(spans), key)
                    self.assertTrue(all(0 <= a < b <= round(1000 * song["end"]) for a, b in spans), key)
            self.assertGreaterEqual(song["downbeats"][-1], song["end"])
            self.assertLessEqual(song["downbeats"][0], 0)
            self.assertEqual(desk.versions.default(key), "")
        key = next(k for k in keys if desk.songs[k]["playlistSections"] and not desk.versions.options(k))
        desk.playlist.enqueue(key)
        desk.playlist.activate(desk.playlist.entries[0]["id"], True)
        desk.install()
        self.assertTrue(desk.ready, desk.info)
        self.assertTrue(all(desk.carrier_names))
        song = desk.songs[key]
        cue = next(spans[0][0]/1000 for _, spans in song["rows"]["lead"] if spans and spans[0][0] > 3000)
        bars = song["downbeats"]
        bar = np.searchsorted(bars, cue)
        desk.tempo.set_value(240 / (bars[bar]-bars[bar-1]))
        desk.seek.set_value(cue)
        pcm = render(desk, 4096)
        ref = decode(song["bed"], 2, start=cue, seconds=.15).reshape(-1, 2)[:4096].T
        self.assertGreater(np.corrcoef(pcm.ravel(), ref.ravel())[0, 1], .93)
        self.assertTrue(desk.stage.panes[0].lines_at(song, desk.backing, cue, None)[0])
        print(f"Matched {len(desk.library.items)} recordings including {len(keys)} playlist originals", flush=True)

    @unittest.skipUnless(os.environ.get("KARAOKE_TEST_INSTALLED_PLAYLIST"), "requires installed recordings")
    def test_native_scores_for_each_installed_playlist_recording(self):
        with closing(DeskAudio()) as audio:
            _, songs = audio.zone.scan_library({})
        self.assertTrue(songs)
        keys = sorted(songs)
        # Discard each batch of native scores to bound memory as the archive grows.
        for start in range(0, len(keys), 32):
            with closing(DeskAudio()) as audio:
                for key in keys[start:start + 32]:
                    song = songs[key]
                    folder = song["bed"].parent
                    expected = {"all"}
                    if song["guide"] and (folder / "vocals.mid").is_file():
                        expected.add("melody")
                    if (folder / "backing-only.mid").is_file():
                        expected.add("backing-only")
                    main, label = audio.model_score(song, (key, 0, song["end"], []))
                    self.assertTrue(audio.call("has_carrier", main.encode()), key)
                    offered = audio.version_labels[label].keys()
                    if "backing-only" in expected and "backing-only" not in offered:
                        # Only a percussion-only file may be omitted from the carrier list.
                        events = [m for m in mido.MidiFile(folder / "backing-only.mid")
                                  if m.type == "note_on" and m.velocity]
                        self.assertTrue(events and all(m.channel == 9 for m in events), key)
                        expected.remove("backing-only")
                    self.assertLessEqual(expected, offered, key)
                    for mode in offered - {"all"}:
                        ident = audio.version_ids[label, mode]
                        self.assertTrue(audio.call("has_carrier", ident.encode()), (key, mode))
