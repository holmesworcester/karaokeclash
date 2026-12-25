"""Independent voice ownership, operator controls, encoded pixels and native mic MIDI."""

import ctypes as C
import json
import sys
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cairo
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))

from audio import F, FP, PARAMS
from audience import Gtk, Pane, PANE_BACKGROUNDS, rgb
from backing_loops import family_key
from clip_clock import ClipClock
from desk import Desk
from desk_audio import DeskAudio
from vocal_leads import apply_leads, colour, independently_heard, make_leads, project_leads


def phrase(text, *times):
    return [text.split(), list(times)]


def fixture():
    call = phrase("Come home", [100, 330], [350, 550])
    echo = phrase("Come home", [890, 1090], [1100, 1300])
    contrast = phrase("Stay here", [1500, 1700], [1700, 1900])
    first = [call, phrase("Come back", [1500, 1700], [1700, 1900])]
    parts = {
        "left": dict(rows=first, notes=[[100, 550, 60, 100], [1500, 1900, 60, 100]]),
        "right": dict(
            rows=[call, echo, contrast],
            notes=[[100, 550, 64, 100], [890, 1300, 67, 100], [1500, 1900, 67, 100]],
        ),
    }
    lead = make_leads("left", first, parts)
    song = dict(
        id="duet",
        title="Duet",
        label="Duet",
        track="duet",
        start=0,
        end=2,
        loop=True,
        bpm=120,
        rows={},
        score=dict(events=[[0, [50]]], duration=2),
    )
    apply_leads(song, lead)
    return song


class Display:
    def __init__(self, song, lane):
        self.desk = SimpleNamespace(
            songs={song["id"]: song},
            strips=[dict(lyrics=song["id"])] * 4,
            backing=song,
            session={"splitVocalViews": {}},
            elapsed=lambda: 0,
        )
        self.pane = Pane(self.desk, lane)
        self.window = Gtk.OffscreenWindow()
        self.pane.set_size_request(440, 224)
        self.window.add(self.pane)
        self.window.show_all()
        self.song = song

    def frame(self, at, split):
        self.desk.session["splitVocalViews"][family_key(self.song)] = split
        self.desk.elapsed = lambda: at
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 440, 224)
        self.pane.draw(cairo.Context(surface))
        pixels = np.frombuffer(surface.get_data(), np.uint8).reshape(224, 440, 4)
        return self.pane.get_accessible().get_name(), pixels[:, :, :3].copy()


def ink(frame, shade):
    return (frame == [shade & 255, (shade >> 8) & 255, shade >> 16]).all(axis=2)


def render(audio, song, ident, mic, at, lane, monitor=False):
    source = audio.bind_vocal_leads(song, song.get("backingScoreId"))
    region = dict(song, backingScoreId=source)
    frames = min(round(song["end"] * 48000), round(at * 48000) + len(mic) + 4800)
    assert audio.prepare_track(np.zeros(2 * frames, "i2"), None, region)
    audio.call("stage_clock", *audio.clock_args(ClipClock(region)))
    audio.call("mute_lanes", 15 ^ (1 << lane))
    audio.call("stage_lane", lane)
    audio.call("stage_carrier_backing", monitor)
    audio.call("launch_at", -1, 0)
    audio.call("config", lane, 1, source.encode(), 0, 0, (F * len(PARAMS))(*(p[3] for p in PARAMS)))
    audio.call("midi_version", lane, audio.voice_slots[ident])
    audio.call("glide", lane, 0)
    audio.call("live", lane, not monitor)
    audio.call("tempo", song["bpm"])
    audio.call("transport", 1, round(at * 48000))
    audio.call("transport", 0, 1)
    mic = np.ascontiguousarray(mic, dtype="f4")
    inputs = (FP * 4)()
    inputs[lane] = mic.ctypes.data_as(FP)
    left, right = np.zeros((2, len(mic)), dtype="f4")
    audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), len(mic))
    return (left + right) / 2


class DistinctVocalLeads(unittest.TestCase):
    def test_only_pitched_singer_owns_the_lead_when_the_separator_swaps_stems(self):
        from import_queue import save
        from midi_reference import read_parts
        from scripted_song import vocal_scores

        sheet = [phrase("Found", [500, 900])]
        inputs = [("lead", "lead-vocal", "lead.wav"), ("other", "backing-vocal", "other.wav")]
        with tempfile.TemporaryDirectory() as work:
            job = Path(work)
            save(job / "rows.json", sheet)
            save(job / "lead-singer-notes-v2.json", [[500, 900, 55, 50]])
            save(job / "other-backing-notes-v2.json", [[500, 900, 62, 90]])
            parts = {}
            with (
                patch("scripted_song.stem_levels", side_effect=[np.zeros(50), np.ones(50)]),
                patch("transcript_audit.recognizer", return_value=(lambda path: {"words": []}, None, None)),
            ):
                primary, voices = vocal_scores(job, None, parts, 1.0, 120, "en", lambda _: None, inputs)

            self.assertEqual(primary, "other")
            self.assertEqual(parts[primary]["role"], "lead-vocal")
            self.assertEqual(parts[primary]["rows"], sheet)
            self.assertEqual(voices["lead"], [])
            track, = read_parts(job / parts[primary]["midi"])
            self.assertEqual([key for _, _, key, _ in track["notes"]], [62])

    def test_delayed_echo_stays_and_double_is_owned_once(self):
        song = fixture()
        b = song["vocalLeads"]["right"]
        self.assertEqual([r[0] for r in b["rows"]], [["Come", "home"], ["Stay", "here"]])
        self.assertEqual([n[:2] for n in b["notes"]], [[890, 1300], [1500, 1900]])
        projected = project_leads(song["vocalLeads"], [0, 2], 2, None)["right"]
        self.assertEqual(len(projected["rows"]), 4)
        self.assertEqual(len(projected["notes"]), 4)
        self.assertEqual(projected["notes"][2][0], projected["rows"][2][1][0][0])
        fake = phrase("imagined words", [1970, 1980], [1980, 1990])
        self.assertEqual(
            independently_heard(b["rows"], b["rows"] + [fake], [], [], [], b["notes"]), b["rows"]
        )

    def test_third_voice_has_its_own_colour_and_builder_timing(self):
        from lyric_sections import karaoke_data

        song = fixture()
        extra = phrase("Still here", [1510, 1660], [1690, 1880])
        parts = dict(song["vocalLeads"], third=dict(rows=[extra], notes=[[1510, 1880, 72, 100]]))
        apply_leads(song, make_leads("left", parts["left"]["rows"], parts))
        song["rows"]["part:double"] = [extra]
        cut = karaoke_data(song, dict(start=0, seconds=2, bars=[0, 2], bpm=120))
        self.assertEqual(len([line for line in cut["lyricLines"] if line[0][0] == "Still"]), 1)
        self.assertEqual(cut["vocalLeads"][2]["words"], [["Still", 1.51, 1.66], ["here", 1.69, 1.88]])
        self.assertEqual(cut["vocalLeads"][2]["notes"], [[1.51, 1.88, 72, 100]])
        display = Display(song, 3)
        self.addCleanup(display.window.destroy)
        for split in (False, True):
            label, pixels = display.frame(1.62, split)
            for i, text in enumerate(("Come back", "Stay here", "Still here")):
                name, _, swept = colour(i)
                self.assertIn(name + " " + text, label)
                self.assertTrue(ink(pixels, swept).any())

    def test_coloured_words_and_split_position_in_all_four_windows(self):
        def luminance(shade):
            c = np.array(rgb(shade))
            return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4) @ [
                0.2126,
                0.7152,
                0.0722,
            ]

        song = fixture()
        for i, bg in enumerate(PANE_BACKGROUNDS):
            display = Display(song, i)
            self.addCleanup(display.window.destroy)
            for split in [False, True]:
                for t in [1.60, 1.82, 3.6, 1.60]:
                    label, frame = display.frame(t, split)
                    self.assertTrue(ink(frame, bg)[0, 0])
                    for j, expected in enumerate(["Come back", "Stay here"]):
                        name, ready, swept = colour(j)
                        self.assertIn(name + " " + expected, label)
                        self.assertGreater((luminance(ready) + 0.05) / (luminance(bg) + 0.05), 4.5)
                        mask = ink(frame, swept)
                        self.assertGreater(mask.sum(), 5)
                        if split:
                            y = np.nonzero(mask)[0]
                            self.assertTrue((y < 127).all() if j == 0 else (y > 127).all())
                    self.assertNotIn("part:right", label)
            _, before = display.frame(0.89, True)
            _, during = display.frame(1.01, True)
            self.assertGreater(ink(during, colour(1)[2]).sum(), ink(before, colour(1)[2]).sum())

    def test_operator_assignment_layout_and_real_native_scores(self):
        song = fixture()
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("desk.STATE", Path(tmp) / "session"))
        self.enterContext(patch("desk.catalog", return_value={"duet": song}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        d = Desk()
        self.addCleanup(d.window.destroy)
        for lane in range(4):
            d.set_song_assignment(lane, "lyrics", "duet")
        d.configure()
        for lane, (vocal, split) in enumerate(d.vocal_controls):
            self.assertEqual(vocal.get_name(), f"mic.{lane + 1}.vocal_part")
            self.assertTrue(vocal.set_active_id(("left", "right")[lane % 2]))
            self.assertEqual(vocal.get_active_text(), colour(lane % 2)[0])
        d.vocal_controls[1][1].set_active(True)
        self.assertTrue(all(s.get_active() for _, s in d.vocal_controls))
        d.flush()
        persisted = json.loads((Path(tmp) / "session").read_bytes())
        self.assertTrue(persisted["splitVocalViews"]["Duet"])
        self.assertEqual(persisted["strips"][1]["vocal_parts"]["Duet"], "right")
        mic = np.sin(2 * np.pi * 160 * np.arange(10080) / 48000)
        for lane, ident, k in ((0, "left", 60), (1, "right", 67), (2, "left", 60), (3, "right", 67)):
            y = render(d.audio, song, ident, mic, 1.52, lane, monitor=True)[2400:]

            def amplitude(note):
                t = np.arange(len(y)) / 48000
                return abs(
                    np.mean(
                        np.hanning(len(t)) * y * np.exp(-2j * np.pi * t * 440 * 2 ** ((note - 69) / 12))
                    )
                )

            self.assertGreater(amplitude(k), max(0.0001, 4 * amplitude(67 if k == 60 else 60)))


if __name__ == "__main__":
    unittest.main()
