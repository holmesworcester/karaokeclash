"""Exercise repeat voting and the live desk switch with an instrument missing on one pass."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

import mido
import numpy as np

from desk import Desk
from desk_audio import DeskAudio
from midi_zone import export_notes
from repeat_fill import fill_repeats
from song_builder_store import VersionStore, database_path
from test_desk_playlist import render
import test_song_parts as fixture


def parts():
    # Shared chord attacks on every pass. A second instrument drops out in the third bar.
    return [dict(id="keys", notes=[[a, a+.18, pitch, 80] for t in (0, 2, 4)
                                   for a, pitch in [(t+.25, 52), (t+1.5, 59)]]),
            dict(id="bell", notes=[[.75, 1.25, 69, 90], [2.75, 3.25, 69, 90]])]


class RepeatVotes(TestCase):
    def test_matching_ignores_track_labels_and_preserves_the_patch_and_vocal(self):
        lanes = parts()
        lanes[1].update(presets=[dict(program=7, indices=[0, 1])])
        lanes += [dict(name="Voice", notes=[[0., 1., 61, 90], [2., 3., 61, 90]]),
                  dict(channel=9, notes=[[0., 1., 36, 90], [2., 3., 36, 90]])]
        # The last pass slows down. A single ornament should stay local.
        lanes[0]["notes"][-2:] = [[4.3, 4.5, 52, 80], [5.8, 6., 59, 80]]
        lanes[0]["notes"].insert(1, [.5, .6, 53, 90])
        original = deepcopy(lanes)
        filled, count = fill_repeats(lanes, [0, 2, 4, 6.4], 6.4)
        self.assertEqual(count, 1)
        np.testing.assert_allclose(filled[1]["notes"][-1], [4.9, 5.5, 69, 90])
        self.assertEqual(filled[1]["presets"][0]["indices"], [0, 1, 2])
        self.assertEqual(filled[2:], original[2:])
        self.assertEqual(lanes, original)

    def test_flanking_bars_find_an_entirely_masked_bar_but_not_a_different_passage(self):
        notes = [[start+dt, start+dt+.2, pitch, 94] for start, key in
                 enumerate([55, 60, 66, 55, 60, 66, 55, None, 66, 50, None, 58])
                 if key for dt, pitch in ((.1, key), (.5, key+3))]
        filled, count = fill_repeats([dict(notes=notes)], list(range(13)), 12)
        self.assertEqual(count, 2)
        self.assertEqual([p for a,b,p,v in filled[0]["notes"] if 7 <= a < 8], [60, 63])

    def test_sustains_near_attacks_and_a_unison_are_not_missing_notes(self):
        lanes = parts()
        lanes[1]["notes"] += [[4.1, 5.1, 69, 90]]
        lanes.append(dict(notes=[[.25, .4, 64, 100], [.26, .4, 64, 100],
                                 [1., 1.1, 73, 100], [3., 3.1, 73, 100], [5.04, 5.2, 73, 100]]))
        self.assertEqual(fill_repeats(lanes, [0, 2, 4, 6], 6), (lanes, 0))

    def test_two_hits_among_many_unrelated_or_rare_occurrences_do_not_spread(self):
        lanes = parts()
        for i in range(3, 10):
            lanes[0]["notes"].extend([[i*2+.25, i*2+.4, 52, 80], [i*2+1.5, i*2+1.7, 59, 80]])
        self.assertEqual(fill_repeats(lanes, list(range(0, 21, 2)), 20), (lanes, 0))
        other = parts()
        other[0]["notes"][-2:] = [[4.25, 4.4, 49, 80], [5.5, 5.7, 60, 80]]
        self.assertEqual(fill_repeats(other, [0, 2, 4, 6], 6), (other, 0))


class RepeatDesk(fixture.DuetRecording):
    def open_desk(self):
        self.enterContext(patch("desk.STATE", self.root / "session.json"))
        with patch("desk.catalog", return_value={}), patch.object(DeskAudio, "resources"):
            self.desk = Desk()
        self.addCleanup(self.desk.close)
        self.desk.open_audio = lambda: True
        return self.desk

    def test_switch_changes_native_midi_carrier_at_the_same_song_position(self):
        midi = mido.MidiFile(ticks_per_beat=500)
        for channel, lane in enumerate(parts()):
            track = midi.add_track(lane["id"])
            previous = 0
            for a,b,p,v in lane["notes"]:
                track.append(mido.Message("note_on", note=p, channel=channel, velocity=v, time=round(a*1000)-previous))
                track.append(mido.Message("note_off", note=p, channel=channel, time=round((b-a)*1000)))
                previous = round(b*1000)
        path = self.folder / "all-parts.mid"
        midi.save(path)
        original = path.read_bytes()
        desk = self.open_desk()
        self.assertFalse(desk.repeat_button.get_active())
        desk.playlist.enqueue(fixture.SONG)
        desk.playlist.activate(desk.playlist.entries[0]["id"], True)
        desk.install()
        desk.strips[desk.playing_slot-1]["playback_mode"] = "carrier"
        desk.select_source()
        desk.install()
        score = desk.backing["backingScoreId"]
        raw = export_notes(desk.audio, score, "all")
        self.assertEqual(len(raw), 8)
        levels = []
        for enabled in (False, True, False, True):
            desk.seek_to(4.8)
            desk.repeat_button.set_active(enabled)
            desk.tick()
            self.assertEqual(desk.repeat_button.get_label(), "Fill repeats +1" if enabled else "Fill repeats")
            self.assertTrue(desk.audio.call("playing"))
            self.assertAlmostEqual(desk.sections.position(), 4.8, places=2)
            out = render(desk, 12000)[0]
            levels.append(np.max(np.abs(out[2400:])))
        self.assertGreater(min(levels[1::2]), .001)
        self.assertLess(max(levels[::2]), min(levels[1::2])*.1)
        self.assertEqual(len(export_notes(desk.audio, score, "repeat-fill")), 9)
        self.assertEqual(export_notes(desk.audio, score, "all"), raw)
        self.assertEqual(path.read_bytes(), original)

    def test_saved_arrangement_recompiles_the_selected_part_and_restores_the_original(self):
        song = self.finished.load(fixture.SONG, None)
        song.pop("_soundfont")
        song.update(parts=parts(), sections=[dict(id="line", start=0., end=6., startBar=0, endBar=3,
                                                  words=[["Test", 0., 6.]])],
                    voices=[dict(id="singer", notes=[[0., 6., 64, 90]])])
        part = dict(mic=1, startBar=0, endBar=3, sourceSong=fixture.SONG, section="line",
                    voice="singer", instruments=["bell"], mode="gated", glideMs=0, delay=None)
        store = VersionStore(database_path())
        take = store.save(dict(song=fixture.SONG, parts=[part], name="Bell"), {fixture.SONG: song})
        desk = self.open_desk()
        desk.prestage_version(take["id"])
        desk.load_built_version(take["id"])
        def wait():
            fixture.native.BuiltDesk.wait_for(self, lambda: desk.ready and not desk.loading and not desk.preparing_version)
        wait()
        desk.seek_to(3.75)
        for enabled in (False, True, False):
            desk.repeat_button.set_active(enabled)
            wait()
            desk.tick()
            self.assertEqual(desk.repeat_button.get_label(), "Fill repeats +1" if enabled else "Fill repeats")
            mic = next(s for s in desk.builder_songs.values() if s["builderMic"] == 1)
            notes = export_notes(desk.audio, mic["id"], "all")
            self.assertEqual([n[:3] for n in notes], [[750, 1250, 69], [2750, 3250, 69]] +
                             ([[4750, 5250, 69]] if enabled else []))
            self.assertAlmostEqual(desk.sections.position(), 3.75, places=2)
        self.assertEqual(store.sources(take["id"])[fixture.SONG]["parts"], parts())
