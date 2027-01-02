"""Press Record on the real desk, play into its mixer and read back the files it saves."""
import json
from pathlib import Path
import threading
import time
import wave
from unittest.mock import patch

import numpy as np

from side_by_side import alone
import takes
import test_mic_chain
from test_mic_chain import RATE
import test_word_effects
from test_word_effects import DRY, amplitude, level, sung
import overdub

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


DUET = DRY + """B sings DuetFixture.nate
  voice = dry
  compressor = off
  limiter = off
  gate = off
"""
QUARTET = DUET + "".join(DUET[DUET.index("B sings"):].replace("B sings DuetFixture.nate", line)
                         for line in ("C sings DuetFixture.guest", "D sings DuetFixture.robot"))
RED, GOLD, GREEN, BLUE = range(4)


class Layers(Recorded, test_word_effects.WordRecording):
    """Arm, record, arm others: what comes back is measured where it leaves the desk."""

    def setUp(self):
        super().setUp()
        self.noise = np.random.default_rng(5)

    def load(self, take):
        desk = super().load(take)
        for lane in range(4):  # The room's gate opens over 5 ms.
            desk.dynamics_controls[lane]["gate_db"].set_value(-80)
        return desk

    def arm(self, desk, *lanes):
        """Leave just these mics armed, with plain clicks."""
        for lane, button in enumerate(desk.overdub.arms):
            if button.get_active() != (lane in lanes):
                button.clicked()
        self.assertEqual(desk.overdub.armed, sorted(lanes))

    def catch_up(self, desk):
        """Let the writer catch up with the song."""
        for _ in range(15):
            desk.tick()
            time.sleep(.02)

    def whole(self, desk, name):
        """This mic's part as the engine gets it, from the song's start."""
        pcm, step, loud = overdub.part(desk.overdub.folder, name, desk.overdub.parts[name])
        return pcm * loud / 32768

    def voice(self, seconds=16, loud=.2):
        """Noise: a recording that comes back one sample early or late doesn't match it anywhere."""
        return self.noise.uniform(-loud, loud, round(seconds * RATE)).astype("f4")

    def settle(self, desk):
        """Let the desk notice the new take and load it."""
        def loading():
            return any(desk.overdub.want[i] and desk.overdub.parts.get(name) and desk.overdub.loaded[i] != (
                desk.overdub.folder, *desk.overdub.parts[name]) for i, name in enumerate(overdub.MIC_NAMES))
        deadline = time.monotonic() + 8
        desk.tick()
        while loading() and time.monotonic() < deadline:
            time.sleep(.01)
            desk.tick()
        self.assertFalse(loading())

    def alike(self, played, sung):
        """The same sound to the sample. A recording fades in and out over 5 ms."""
        np.testing.assert_allclose(played[:, 480:-480], sung[:, 480:-480], atol=1e-4)

    def run_song(self, desk, start, seconds, mics={}, during=None, resume=False):
        """Play from `start`. Each mic hears its own sound, laid out on the song's clock."""
        for lane in range(4):
            desk.audio.call("live", lane, 1)
        if not resume:
            desk.seek_to(start)
            desk.tick()
        desk.audio.call("transport", 0, 1)
        out = np.zeros((2, round(seconds * RATE)), "f4")
        for n, at in enumerate(range(0, out.shape[1], BLOCK)):
            if n % 8 == 0:
                desk.tick()
            if during:
                during(at / RATE)
            size, inputs, held = min(BLOCK, out.shape[1] - at), (takes.FP * 4)(), []
            for lane, sound in mics.items():
                held.append(np.ascontiguousarray(sound[round(start * RATE) + at:][:size]))
                inputs[lane] = held[-1].ctypes.data_as(takes.FP)
            desk.audio.call("render", inputs, *(np.ascontiguousarray(x[at:]).ctypes.data_as(takes.FP) for x in out), size)
        desk.audio.call("transport", 0, 0)
        quiet = np.zeros((2, BLOCK), "f4")
        desk.audio.call("render", (takes.FP * 4)(), *(row.ctypes.data_as(takes.FP) for row in quiet), BLOCK)
        return out

    def record(self, desk, lane, start, seconds, sound, **others):
        """One pass as the operator makes it: arm the mic, press Record, play, stop."""
        if not desk.overdub.arms[lane].get_active():
            desk.overdub.arms[lane].clicked()
        desk.record_button.set_active(True)
        count = len(desk.takes.saved)
        self.settle(desk)
        out = self.run_song(desk, start, seconds, {lane: sound, **others.get("open_mics", {})})
        folder = self.saved(desk, count + 1)[-1]
        desk.record_button.set_active(False)
        self.settle(desk)
        return out, folder

    def test_each_mic_is_recorded_in_turn_and_hears_the_ones_before_it(self):
        desk = self.open(DUET)
        blue, red, room = self.voice(), self.voice(), self.voice()
        # Red's mic is open in the same room. Only the armed mic is recorded or heard.
        first, folder = self.record(desk, BLUE, 1, 4, blue, open_mics={RED: room})
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["Blue.wav", "Mix.wav", "take.json"])
        np.testing.assert_allclose(read(folder / "Blue.wav")[:, 0], blue[RATE:5 * RATE], atol=2**-23)
        gain = float(np.dot(first[0], blue[RATE:5 * RATE]) / np.dot(blue[RATE:5 * RATE], blue[RATE:5 * RATE]))
        self.assertGreater(gain, .05)
        np.testing.assert_allclose(first[0], gain * blue[RATE:5 * RATE], atol=1e-4)

        # With Red armed and Blue not, Blue's recording takes its place. Nobody hears Blue's open mic.
        self.arm(desk, RED)
        self.assertTrue(desk.overdub.plays[BLUE].get_active())
        self.settle(desk)
        alone = self.run_song(desk, 1, 4, {BLUE: room})
        self.alike(alone, first)

        # Starting the second pass somewhere else puts Blue in the same place in the song.
        both, folder = self.record(desk, RED, .5, 4, red, open_mics={BLUE: room})
        info = json.loads((folder / "take.json").read_text())
        self.assertEqual((info["armed"], info["recorded_parts"]), (["Red"], ["Blue"]))
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["Mix.wav", "Red.wav", "take.json"])
        rest, live = both[0].copy(), red[RATE // 2:][:4 * RATE]
        rest[RATE // 2:] -= first[0][:round(3.5 * RATE)]
        fit = np.dot(rest, live) / np.dot(live, live)
        self.assertGreater(fit, .05)
        passages = slice(480, RATE // 2), slice(RATE // 2 + 480, -480)  # Blue comes in between them.
        for passage in passages:
            np.testing.assert_allclose(rest[passage], fit * live[passage], atol=1e-3)

        # Nothing armed: the whole song plays back as it was sung, and Mix.wav has it.
        desk.overdub.arms[RED].clicked()
        self.settle(desk)
        self.assertEqual([b.get_active() for b in desk.overdub.plays], [True, False, False, True])
        again = self.run_song(desk, .5, 4, {BLUE: room, RED: room})
        for passage in passages:
            np.testing.assert_allclose(again[:, passage], both[:, passage], atol=1e-3)
        np.testing.assert_allclose(read(folder / "Mix.wav"), both.T, atol=2**-23)

        # Play turns off, and the singers have their mics back.
        for lane in (RED, BLUE):
            desk.overdub.plays[lane].clicked()
        live = self.run_song(desk, 1, 2, {BLUE: blue})
        self.alike(live, first[:, :2 * RATE])

    def test_a_new_recording_never_covers_an_older_one_and_either_can_play(self):
        desk = self.open(DUET)
        old, new = self.voice(), self.voice()
        _, first = self.record(desk, BLUE, 1, 5, old)
        stored = {p: p.read_bytes() for p in first.iterdir()}
        _, second = self.record(desk, BLUE, 2.5, 1.5, new)
        self.assertNotEqual(first, second)
        self.assertEqual({p: p.read_bytes() for p in first.iterdir()}, stored)
        self.arm(desk)

        def plays(*passages):
            """These stretches of sound and silence everywhere else."""
            want, sure = np.zeros(6 * RATE), np.ones(6 * RATE, "?")
            for sound, start, end in passages:
                start, end = round(start * RATE), round(end * RATE)
                want[start:end] = sound[start:end]
                sure[start:start + 240] = sure[end - 240:end] = False  # Each end fades over 5 ms.
            self.settle(desk)
            got = np.zeros(6 * RATE)
            whole = self.whole(desk, "Blue")[:6 * RATE]
            got[:len(whole)] = whole
            np.testing.assert_allclose(got[sure], want[sure], atol=2e-5)
        plays((new, 2.5, 4))  # Whole, with nothing of the old one around it.
        rows = self.menu(desk, BLUE)
        self.assertEqual([row.get_active() for row in rows.values()], [True, False])
        self.assertRegex([*rows.values()][0].get_label(), r"^\d\d:\d\d:\d\d · from 0:0[23], 0:02 long$")
        rows[first.name].clicked()
        self.assertEqual([row.get_active() for row in rows.values()], [False, True])
        plays((old, 1, 6))
        out = self.run_song(desk, 1, 4)[0]
        fit = np.dot(out, old[RATE:5 * RATE]) / np.dot(old[RATE:5 * RATE], old[RATE:5 * RATE])
        self.assertGreater(fit, .05)
        np.testing.assert_allclose(out[480:-480], fit * old[RATE + 480:5 * RATE - 480], atol=1e-3)
        rows[first.name].clicked()
        desk.tick()
        self.assertFalse(desk.overdub.plays[BLUE].get_sensitive())
        self.assertFalse(desk.overdub.plays[BLUE].get_active())
        # Both are still there to choose, from the arm button too, and choosing one is enough to hear it.
        self.menu(desk, BLUE)[second.name].clicked()
        self.assertTrue(desk.overdub.plays[BLUE].get_active())
        plays((new, 2.5, 4))
        self.assertEqual({p: p.read_bytes() for p in first.iterdir()}, stored)

    def test_pause_and_play_makes_another_recording_and_both_play(self):
        """Resumed on the very next sample, before the writer has seen the pause."""
        desk = self.open(DUET)
        blue = self.voice()
        self.arm(desk, BLUE)
        desk.record_button.set_active(True)
        self.run_song(desk, 1, 1.28, {BLUE: blue})
        self.run_song(desk, 2.28, 1.28, {BLUE: blue}, resume=True)
        folders = self.saved(desk, 2)
        info = [json.loads((folder / "take.json").read_text()) for folder in folders]
        self.assertEqual([(i["seconds"], round(i["position"], 2)) for i in info], [(1.28, 1), (1.28, 2.28)])
        self.assertTrue(all("continues" not in i for i in info), info)
        for folder, start in zip(folders, (1, 2.28)):
            np.testing.assert_allclose(read(folder / "Blue.wav")[:, 0], blue[round(start * RATE):][:round(1.28 * RATE)], atol=2**-23)
        self.settle(desk)
        rows = self.menu(desk, BLUE)
        self.assertEqual({take: row.get_active() for take, row in rows.items()}, {folder.name: True for folder in folders})
        rows[folders[0].name].clicked()
        self.assertEqual(desk.overdub.parts, {"Blue": [folders[1].name]})

    def menu(self, desk, lane):
        """Right-click the arm button. Its rows by the take each one plays, newest first."""
        button = desk.overdub.arms[lane]
        event = overdub.Gdk.Event.new(overdub.Gdk.EventType.BUTTON_PRESS)
        event.button.button = 3
        button.emit("button-press-event", event)
        box = button.menu.get_child().get_child().get_child()
        return {row.get_name().removeprefix(f"mic.{lane + 1}.recording."): row for row in box.get_children()}

    def test_a_recording_keeps_its_place_and_key_at_another_tempo(self):
        desk = self.open(DUET)
        self.assertEqual(desk.tempo.get_value(), 120)
        self.record(desk, BLUE, 1.5, 3, sung())
        desk.tempo.set_value(132)
        desk.overdub.arms[BLUE].clicked()
        self.settle(desk)
        out = self.run_song(desk, 1.5, 2.5)[0]
        early = 1.1
        for pitch, start, end in ((60, 2, 2.4), (62, 2.5, 2.9), (64, 3, 3.4), (65, 3.5, 3.9)):
            a, b = ((t - 1.5) / early for t in (start, end))
            self.assertGreater(amplitude(out, pitch, a + .03, b - .03), 5 * amplitude(out, pitch + 1.65, a + .03, b - .03), pitch)
            self.assertLess(level(out, b + .02, b + .07), .1 * level(out, a + .05, b - .05), pitch)
        # The next recording is made at the new tempo. The part has both, each in its place.
        clock = np.arange(16 * RATE) / RATE
        self.record(desk, BLUE, 5, 2, np.interp(5 + (clock - 5) * early, clock, sung()).astype("f4"))
        pcm, step, loud = overdub.part(desk.overdub.folder, "Blue", desk.overdub.parts["Blue"])
        self.assertAlmostEqual(step, early)
        for start, end in ((2, 2.4), (3.5, 3.9), (6, 6.4)):
            a, b = start / early, end / early
            self.assertGreater(level(pcm / 32768, a + .05, b - .05), 5 * level(pcm / 32768, b + .02, b + .07), start)

    def test_swapping_the_armed_mic_ends_the_take_and_a_silent_one_changes_nothing(self):
        desk = self.open(DUET)
        blue, red = self.voice(), self.voice()
        desk.overdub.arms[BLUE].clicked()
        desk.record_button.set_active(True)

        def switch(at):
            if at == 2.:
                self.arm(desk, RED)
            if at in (1.6, 3.6):
                self.catch_up(desk)
        self.run_song(desk, 1, 4, {BLUE: blue, RED: red}, during=lambda at: switch(round(at, 4)))
        first, second = (json.loads((f / "take.json").read_text()) for f in self.saved(desk, 2))
        self.assertEqual((first["armed"], second["armed"]), (["Blue"], ["Red"]))
        self.assertAlmostEqual(first["seconds"], 2, delta=.05)
        self.assertAlmostEqual(second["position"], 3, delta=.05)
        self.settle(desk)
        self.assertEqual(set(desk.overdub.parts), {"Blue", "Red"})
        before = desk.overdub.parts
        self.arm(desk, GOLD)
        self.record(desk, GOLD, 1, 1.5, np.zeros(16 * RATE, "f4"))
        self.assertEqual(desk.overdub.parts, before)
        self.assertIn("Nothing reached the Gold mic, so that part", desk.info)
        self.arm(desk, GOLD, GREEN)
        self.record(desk, GOLD, 1, 1.5, np.zeros(16 * RATE, "f4"))
        self.assertEqual(desk.overdub.parts, before)
        self.assertIn("Nothing reached the Gold and Green mics, so those parts", desk.info)

    def test_four_armed_mics_record_together_each_into_its_own_part(self):
        desk = self.open(QUARTET)
        sung = {lane: self.voice() for lane in (RED, GOLD, GREEN, BLUE)}
        for lane in sung:  # Plain clicks. Each button stays on.
            desk.overdub.arms[lane].clicked()
        self.assertEqual(desk.overdub.armed, [RED, GOLD, GREEN, BLUE])
        together, folder = self.record(desk, RED, 1, 3, sung[RED], open_mics=sung)
        info = json.loads((folder / "take.json").read_text())
        self.assertEqual((info["armed"], info["recorded_parts"]), (["Red", "Gold", "Green", "Blue"], []))
        for lane, sound in sung.items():
            name = overdub.MIC_NAMES[lane]
            np.testing.assert_allclose(read(folder / (name + ".wav"))[:, 0], sound[RATE:4 * RATE], atol=2**-23)
            np.testing.assert_allclose(self.whole(desk, name)[RATE + 240:4 * RATE - 240],
                                       sound[RATE + 240:4 * RATE - 240], atol=2e-5)
        # Every one of them is heard while they record, and the recordings sound the same together.
        gains = np.linalg.lstsq(np.stack([sound[RATE:4 * RATE] for sound in sung.values()]).T, together[0], rcond=None)[0]
        self.assertTrue((gains > .05).all(), gains)
        self.arm(desk)
        self.settle(desk)
        self.alike(self.run_song(desk, 1, 3), together)

        # Two of them go again. Only they play something new.
        before, again = desk.overdub.parts, {lane: self.voice() for lane in (GOLD, BLUE)}
        self.arm(desk, GOLD, BLUE)
        _, second = self.record(desk, GOLD, 1, 2, again[GOLD], open_mics=again)
        self.assertEqual(before, {name: [folder.name] for name in overdub.MIC_NAMES})
        self.assertEqual(desk.overdub.parts, {**before, "Gold": [second.name], "Blue": [second.name]})

    def test_arming_more_mics_mid_song_loses_nothing_of_those_already_singing(self):
        """Three quick presses while Blue sings. Each starts a take, and two of those last a fraction of a second."""
        desk = self.open(DUET)
        sung = {lane: self.voice() for lane in (RED, GOLD, BLUE)}
        self.arm(desk, BLUE)
        desk.record_button.set_active(True)
        presses = {125: (RED, BLUE), 225: (RED, GOLD, BLUE), 300: (RED, BLUE)}  # By block. The first is 0.67 s in.
        block = iter(range(10**6))

        def during(_):
            n = next(block)
            if n in presses:
                self.catch_up(desk)
                self.arm(desk, *presses[n])
                self.catch_up(desk)
        self.run_song(desk, 1, 4, sung, during=during)
        folders = self.saved(desk, 4)
        self.settle(desk)
        info = [json.loads((folder / "take.json").read_text()) for folder in folders]
        self.assertEqual([i["armed"] for i in info], [["Blue"], ["Red", "Blue"], ["Red", "Gold", "Blue"], ["Red", "Blue"]])
        self.assertEqual([i.get("continues") for i in info], [None, *(folder.name for folder in folders[:3])])
        self.assertTrue(all(i["seconds"] < 1 for i in info[:3]), info)
        self.assertEqual(sum(i["seconds"] for i in info), 4)
        # From the first sample to the last, with no gap and no dip where the takes meet.
        at = {n: RATE + n * BLOCK for n in presses}
        for name, lane, start, end in (("Blue", BLUE, RATE, 5 * RATE), ("Red", RED, at[125], 5 * RATE), ("Gold", GOLD, at[225], at[300])):
            np.testing.assert_allclose(self.whole(desk, name)[start + 240:end - 240], sung[lane][start + 240:end - 240], atol=2e-5)
        # It is one recording in Blue's list, and leaving it out changes nobody else's.
        row, = self.menu(desk, BLUE).values()
        self.assertTrue(row.get_active())
        self.assertIn("from 0:01, 0:04 long", row.get_label())
        row.clicked()
        self.assertEqual({name: len(t) for name, t in desk.overdub.parts.items()}, {"Red": 3, "Gold": 1})

    def test_a_slip_on_play_is_no_recording_and_stops_none_from_playing(self):
        desk = self.open(DUET)
        first = self.voice()
        _, folder = self.record(desk, BLUE, 1, 2, first)
        desk.record_button.set_active(True)
        self.run_song(desk, 1, .5, {BLUE: first})
        time.sleep(.3)
        self.saved(desk, 1)
        self.assertEqual(desk.overdub.parts, {"Blue": [folder.name]})

    def test_recording_without_arming_saves_every_mic_and_changes_no_part(self):
        desk = self.open(DUET)
        blue, red = self.voice(), self.voice()
        self.arm(desk, RED, BLUE)
        self.record(desk, BLUE, 1, 1.5, blue, open_mics={RED: red})
        self.assertEqual(set(desk.overdub.parts), {"Blue", "Red"})
        self.arm(desk)
        for button in desk.overdub.plays:
            button.set_active(False)
        desk.record_button.set_active(True)
        self.run_song(desk, 1, 1.5, {BLUE: blue, RED: red})
        folder = self.saved(desk, 2)[-1]
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["Blue.wav", "Mix.wav", "Red.wav", "take.json"])
        self.assertNotIn("armed", json.loads((folder / "take.json").read_text()))
        desk.tick()
        self.assertEqual({name: len(t) for name, t in desk.overdub.parts.items()}, {"Blue": 1, "Red": 1})

    def test_another_song_gets_live_mics_and_a_reopened_desk_still_has_the_recordings(self):
        desk = self.open(DUET)
        blue, other = self.voice(), self.voice()
        first, _ = self.record(desk, BLUE, 1, 2, blue)
        desk.overdub.arms[BLUE].clicked()
        desk.songs["fixture"] = dict(title="Something else")
        with patch.object(type(desk.playlist), "current", dict(song="fixture", label="Slow")):
            desk.tick()
            self.assertFalse(desk.overdub.plays[BLUE].get_sensitive())
            self.alike(self.run_song(desk, 1, 2, {BLUE: blue}), first)
            desk.overdub.refresh()
        self.settle(desk)
        self.assertTrue(desk.overdub.plays[BLUE].get_active())
        self.alike(self.run_song(desk, 1, 2, {BLUE: other}), first)

        # A desk opens with every mic live. One press brings the recording back.
        with patch.object(desk, "overdub", overdub.Overdub(desk)):
            self.addCleanup(desk.overdub.close)
            self.assertFalse(desk.overdub.plays[BLUE].get_active())
            desk.tick()
            self.assertTrue(desk.overdub.plays[BLUE].get_sensitive())
            self.alike(self.run_song(desk, 1, 2, {BLUE: blue}), first)
            desk.overdub.plays[BLUE].clicked()
            self.settle(desk)
            self.alike(self.run_song(desk, 1, 2, {BLUE: other}), first)

    def test_a_test_vocal_and_a_recording_never_share_a_mic(self):
        desk = self.open(DUET)
        self.record(desk, BLUE, 1, 1.5, self.voice())
        test = desk.test.buttons[BLUE]
        desk.tick()
        with patch.object(desk, "open_audio", return_value=True), patch.object(desk, "play_pause"):
            test.set_active(True)
            self.assertTrue(test.get_active())
            self.assertFalse(desk.overdub.arms[BLUE].get_active())
            self.assertFalse(desk.overdub.plays[BLUE].get_active())
            desk.overdub.plays[BLUE].clicked()
            self.assertFalse(test.get_active())
            test.set_active(True)
            desk.overdub.arms[BLUE].clicked()
            self.assertFalse(test.get_active())
        self.assertTrue({"mic.4.arm", "mic.4.recording"} <= set(desk.midi_map.maps.controls))


class RecordingLoad(Layers):
    """The desk at the audio server's own pace, 256 frames at a time, with and without four mics recording."""
    for name in [n for n in dir(Layers) if n.startswith("test_")]:
        locals()[name] = None
    del name

    @alone
    def test_recording_four_mics_costs_the_audio_thread_almost_nothing(self):
        desk = self.open(QUARTET)
        sung = np.stack([self.voice(4) for _ in range(4)])
        period, turns, seconds = BLOCK / RATE * 1000, 3, 2.5
        cost = {False: [], True: []}  # Processor milliseconds a callback, without and with recording.
        ticks = {False: [], True: []}

        def server(into, stop):
            out, mics = np.zeros((2, BLOCK), "f4"), [(takes.FP * 4)(*(row[at:].ctypes.data_as(takes.FP) for row in sung))
                                                     for at in range(0, sung.shape[1] - BLOCK + 1, BLOCK)]
            left, right = (row.ctypes.data_as(takes.FP) for row in out)
            begun = time.perf_counter()
            for n in range(10**6):
                if stop.is_set():
                    return
                time.sleep(max(0, begun + n * period / 1000 - time.perf_counter()))
                before = time.thread_time()
                desk.audio.call("render", mics[n % len(mics)], left, right, BLOCK)
                into.append((time.thread_time() - before) * 1000)

        for turn in range(turns):
            for recording in (False, True):  # By turns, so whatever else the machine does falls on both.
                self.arm(desk, *(range(4) if recording else ()))
                for button in desk.overdub.plays:
                    button.set_active(False)
                desk.record_button.set_active(recording)
                desk.seek_to(1)
                desk.tick()
                desk.audio.call("transport", 0, 1)
                stop = threading.Event()
                thread = threading.Thread(target=server, args=(cost[recording], stop))
                thread.start()
                end = time.monotonic() + seconds
                while time.monotonic() < end:
                    begun = time.perf_counter()
                    desk.tick()
                    ticks[recording].append((time.perf_counter() - begun) * 1000)
                    time.sleep(.035)
                desk.audio.call("transport", 0, 0)
                time.sleep(.05)
                stop.set()
                thread.join()
                if recording:
                    self.saved(desk, turn + 1)
        for folder in desk.takes.saved:
            info = json.loads((folder / "take.json").read_text())
            self.assertEqual(len(list(folder.glob("*.wav"))), 5)
            self.assertNotIn("lost_seconds", info)
            self.assertGreater(info["seconds"], .9 * seconds)
        report = {("recording" if on else "not recording"): {
            "callbacks": len(cost[on]),
            "audio_ms": dict(zip(("p50", "p99", "max"), np.percentile(cost[on], (50, 99, 100)).round(4).tolist())),
            "desk_tick_ms": dict(zip(("p50", "p99", "max"), np.percentile(ticks[on], (50, 99, 100)).round(2).tolist()))}
            for on in (False, True)}
        evidence = Path(__file__).resolve().parents[1] / "build/evidence"
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / "recording-load.json").write_text(json.dumps(dict(period_ms=period, **report), indent=1) + "\n")
        plain, recorded = np.median(cost[False]), np.median(cost[True])
        self.assertLess(recorded - plain, .02 * period, report)
        self.assertLess(np.percentile(cost[True], 99), .5 * period, report)


class LoopedTake(Recorded, test_mic_chain.MicChain):
    for name in [n for n in dir(test_mic_chain.MicChain) if n.startswith("test_")]:
        locals()[name] = None
    del name
    play, idle = Takes.play, Takes.idle

    def test_the_last_time_round_a_loop_is_the_one_that_stays(self):
        desk = self.desk()
        desk.audio.call("transport", 0, 0)
        desk.tick()
        desk.tempo.set_value(120)
        self.noise = np.random.default_rng(3)
        desk.overdub.arms[RED].clicked()
        desk.record_button.set_active(True)
        heard = self.play(desk, 2.6)[0][RED]  # The loop is one second long.
        folder, = self.saved(desk, 1)
        path = json.loads((folder / "take.json").read_text())["path"]
        self.assertEqual([round(beat, 1) for _, beat, _ in path], [0, 0, 0])
        pcm, step, loud = overdub.part(folder.parent, "Red", [folder.name])
        got = pcm * loud / 32768
        # A turn is noticed at the end of a block, and each join blends for 5 ms.
        for start, end, lap in ((.02, .58, 2), (.62, .98, 1)):
            a, b = round(start * RATE), round(end * RATE)
            np.testing.assert_allclose(got[a:b], heard[a + lap * RATE:b + lap * RATE], atol=2e-5)
