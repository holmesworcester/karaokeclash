"""Press Record on the real desk, play into its mixer and read back the files it saves."""
import json
import time
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np

import takes
import test_mic_chain
from test_mic_chain import RATE
import test_word_effects
from test_word_effects import DRY, sung

BLOCK = 256


def read(path):
    with wave.open(str(path)) as file:
        raw = np.frombuffer(file.readframes(file.getnframes()), "u1").reshape(-1, 3)
        whole = np.zeros((len(raw), 4), "u1")
        whole[:, 1:] = raw
        return whole.view("<i4").ravel().astype("f8").reshape(-1, file.getnchannels()) / 2**31


class Recorded:
    def saved(self, desk, count):
        """Tick the desk, as its window does, until the takes are on disk."""
        deadline = time.monotonic() + 8
        while len(desk.takes.saved) < count and time.monotonic() < deadline:
            desk.tick()
            time.sleep(.02)
        self.assertEqual(len(desk.takes.saved), count)
        return desk.takes.saved


class Takes(Recorded, test_mic_chain.MicChain):
    # The base class's own tests already run in test_mic_chain.
    for name in [n for n in dir(test_mic_chain.MicChain) if n.startswith("test_")]:
        locals()[name] = None
    del name

    def open(self):
        desk = self.desk()
        desk.audio.call("transport", 0, 0)
        self.noise = np.random.default_rng(8)
        return desk

    def play(self, desk, seconds, lanes=(0,), stop=True):
        """Sing separate noise into some mics. Returns what each heard and what left the desk."""
        n = round(seconds * RATE)
        heard = np.zeros((4, n), "f4")
        for lane in lanes:
            heard[lane] = self.noise.uniform(-.3, .3, n)
        out = np.zeros((2, n), "f4")
        desk.audio.call("transport", 0, 1)
        for at in range(0, n, BLOCK):
            size = min(BLOCK, n - at)
            inputs = (takes.FP * 4)(
                *(np.ascontiguousarray(row[at:]).ctypes.data_as(takes.FP) for row in heard))
            desk.audio.call("render", inputs, *(np.ascontiguousarray(row[at:]).ctypes.data_as(
                takes.FP) for row in out), size)
        if stop:
            desk.audio.call("transport", 0, 0)
            self.idle(desk)
        return heard, out

    def idle(self, desk):
        silence = np.zeros((6, BLOCK), "f4")
        pointers = [row.ctypes.data_as(takes.FP) for row in silence]
        desk.audio.call("render", (takes.FP * 4)(*pointers[:4]), *pointers[4:], BLOCK)

    def test_each_play_with_record_on_is_a_take_with_every_mic_in_its_own_file(self):
        desk = self.open()
        self.play(desk, 1.5)  # Record is off when the desk opens.
        desk.record_button.clicked()
        self.assertTrue(desk.takes.active)
        self.idle(desk)  # Recording but not playing.
        first = self.play(desk, 2, lanes=(0, 1))
        second = self.play(desk, 1.25, lanes=(3,))
        self.play(desk, .3)  # A slip on the play button.
        folders = self.saved(desk, 2)
        desk.record_button.clicked()
        self.play(desk, 1.5)
        time.sleep(.4)
        self.assertEqual(len(self.saved(desk, 2)), 2)
        self.assertEqual([p.name for p in sorted(folders[0].iterdir())], ["Gold.wav", "Mix.wav", "Red.wav", "take.json"])
        self.assertEqual([p.name for p in sorted(folders[1].iterdir())], ["Blue.wav", "Mix.wav", "take.json"])
        self.assertEqual(len(list(folders[0].parent.iterdir())), 2)
        for folder, (heard, out), names in zip(folders, (first, second), ({0: "Red", 1: "Gold"}, {3: "Blue"})):
            for lane, name in names.items():
                # Sample for sample what the mic heard: no gate, level, effect or fader.
                np.testing.assert_allclose(read(folder / (name + ".wav"))[:, 0], heard[lane], atol=2**-23)
            np.testing.assert_allclose(read(folder / "Mix.wav"), out.T, atol=2**-23)

    def test_a_jump_starts_another_take_and_its_place_in_the_song_is_kept(self):
        desk = self.open()
        desk.record_button.set_active(True)
        self.play(desk, 1.2, stop=False)
        desk.audio.call("transport", 1, RATE // 2)
        self.play(desk, 1.1)
        folders = self.saved(desk, 2)
        info = [json.loads((f / "take.json").read_text()) for f in folders]
        self.assertEqual([round(i["seconds"], 2) for i in info], [1.2, 1.1])
        self.assertEqual([i["position"] for i in info], [0, .5])
        self.assertEqual(set(info[0]["mic_peaks_db"]), {"Red"})

    def test_record_can_start_mid_song_and_closing_the_desk_keeps_the_take(self):
        desk = self.open()
        self.play(desk, .4, stop=False)
        desk.record_button.set_active(True)
        heard, _ = self.play(desk, 1.4, stop=False)
        time.sleep(.3)
        desk.close()
        folder, = desk.takes.saved
        np.testing.assert_allclose(read(folder / "Red.wav")[:, 0], heard[0], atol=2**-23)

    def test_a_disk_that_cannot_be_written_turns_the_button_off_and_says_why(self):
        desk = self.open()
        desk.record_button.set_active(True)
        with patch.object(takes.Take, "write", side_effect=OSError(28, "No space left on device")):
            self.play(desk, 1.2)
            deadline = time.monotonic() + 5
            while desk.record_button.get_active() and time.monotonic() < deadline:
                desk.tick()
                time.sleep(.02)
        self.assertFalse(desk.record_button.get_active())
        self.assertIn("No space left", desk.info)
        # It works again once there is room.
        desk.record_button.set_active(True)
        self.play(desk, 1.2)
        self.saved(desk, 1)


class NamedTakes(Recorded, test_word_effects.WordRecording):
    def test_a_take_is_filed_under_the_song_and_arrangement_that_played(self):
        desk = self.open(DRY)
        desk.record_button.set_active(True)
        self.sing(desk)
        song = desk.backing["title"]
        # Opening a row in Arrangements makes it the current one.
        desk.songs["fixture"] = dict(title="Duet: one/two")
        with patch.object(type(desk.playlist), "current", dict(song="fixture", label="Slow")):
            self.sing(desk)
            folders = self.saved(desk, 2)
        self.assertEqual(folders[0].parent, Path(desk.takes.folder) / song)
        self.assertEqual(folders[1].parent.parent, Path(desk.takes.folder))
        self.assertTrue(folders[1].parent.name.endswith(" — Slow"))
        info = json.loads((folders[1] / "take.json").read_text())
        self.assertEqual((info["song"], info["arrangement"], round(info["position"])), ("Duet: one/two", "Slow", 1))

    def sing(self, desk):
        self.play(sung(), 1, 2)
        desk.audio.call("transport", 0, 0)
        out = np.zeros((2, 512), "f4")
        desk.audio.call("render", (takes.FP * 4)(), *(row.ctypes.data_as(takes.FP) for row in out), 512)
        for _ in range(15):  # The writer starts a take within a few of the desk's ticks.
            desk.tick()
            time.sleep(.02)
