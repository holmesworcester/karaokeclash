"""Sing at different levels into the production mixer and measure what leaves each mic."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
import wave
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from audio import FP
from desk import Desk, settings
from desk_audio import DeskAudio
import karaoke_files
from performance_controls import SUNG_DB, without_lift
from test_singing import at_singing_level

RATE = 48000


def db(samples):
    return 20 * np.log10(max(1e-9, float(np.sqrt(np.mean(np.square(samples))))))


def phrases(level, seconds=4, noise=-90):
    """Sung notes with a rest before each, at `level` dBFS RMS, over a steady room noise."""
    t = np.arange(round(seconds * RATE)) / RATE
    voice = sum(np.sin(2 * np.pi * 196 * k * t + k) / k for k in range(1, 9))
    voice *= (t % 1 >= .5)
    voice *= 10 ** (level / 20) / np.sqrt(np.mean(voice[t % 1 >= .5] ** 2))
    room = np.random.default_rng(4).normal(size=len(t)) * 10 ** (noise / 20)
    return (voice + room).astype("f4"), t


class MicChain(unittest.TestCase):
    def desk(self, session=None, defaults=None, songs={}):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        if session is not None:
            (folder / "session").write_text(json.dumps(session))
        if defaults is not None:
            (folder / "mic-defaults.json").write_text(json.dumps(defaults))
        # A desk saves its mixes. Without these it would find the operator's library and save them there.
        self.enterContext(patch.dict(os.environ, KARAOKE_SONG_BUILDER_DB=str(folder / "versions.sqlite3"),
                                     KARAOKE_STATE=str(folder / "session")))
        os.environ.pop("KARAOKE_LIBRARY", None)
        self.assertIsNone(karaoke_files.root())
        self.enterContext(patch("desk.STATE", folder / "session"))
        self.enterContext(patch("desk.catalog", return_value=songs))
        self.enterContext(patch.object(DeskAudio, "resources"))
        desk = Desk()
        desk.mic_mix.studio.set_active(True)  # Exact levels in, exact levels out.
        self.addCleanup(lambda: desk.closed or desk.window.destroy())
        for lane in range(4):
            desk.vocal_modes[lane].set_active_id("off")
            desk.audio.call("live", lane, 1)
        if songs:
            return desk
        desk.audio.prepare_track(np.zeros(2 * RATE, "i2"), None, dict(start=0, end=1, loop=True, bpm=120))
        desk.audio.call("launch_at", -1, 0)
        desk.audio.call("transport", 0, 1)
        return desk

    def sing(self, desk, signal, lane=0, line=True):
        desk.audio.call("mic_follow", lane, line)
        rows = np.zeros((4, len(signal)), "f4")
        rows[lane] = signal
        inputs = (FP * 4)(*(row.ctypes.data_as(FP) for row in rows))
        left, right = np.zeros((2, len(signal)), "f4")
        desk.audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), len(signal))
        return left

    def test_words_start_level_with_the_singing_at_every_fader_position(self):
        desk = self.desk(defaults={"gain_db": [0] * 4})
        signal, t = phrases(SUNG_DB, noise=-60)
        held, starts = (t % 1 > .8) & (t > 1), (t % 1 >= .5) & (t % 1 < .53) & (t > 1)
        room = (t % 1 > .1) & (t % 1 < .45) & (t > 1)
        levels = []
        for volume in (100, 11, 200):
            desk.mic_mix.volumes[0].set_value(volume)
            self.sing(desk, signal)
            heard = self.sing(desk, signal)
            burst = 20 * np.log10(abs(heard[starts]).max() / abs(heard[held]).max())
            self.assertLess(burst, 4, f"{burst:.1f} dB at {volume}%")
            self.assertLess(db(heard[room]), db(heard[held]) - 25)
            levels.append(db(heard[held]))
        # The fader is a volume control and nothing else.
        self.assertAlmostEqual(levels[0] - levels[1], 20 * np.log10(100 / 11), delta=.1)
        self.assertAlmostEqual(levels[0], -10, delta=2)

    def test_defaults_silence_the_room_and_cap_a_scream(self):
        desk = self.desk()
        self.assertEqual([s["gain"] for s in desk.strips], [12, 12, 26, 26])
        self.assertEqual({k: v.get_value() for k, v in desk.compressor_controls[0].items() if k != "enabled"},
                         dict(threshold=-26, ratio=3, attack=8, release=100, makeup=14, room_floor=-66))
        t = np.arange(RATE) / RATE
        tone = np.sin(2 * np.pi * 300 * t).astype("f4")
        self.assertLess(abs(self.sing(desk, tone * 10**(-85 / 20))[RATE // 2:]).max(), 1e-6)
        self.assertLessEqual(abs(self.sing(desk, tone)).max(), 10**(-1 / 20) + 1e-4)
        # The mic's own limiter caps the voice, and its fader still turns that down.
        desk.dynamics_controls[0]["limiter_db"].set_value(-12)
        desk.mic_mix.volumes[0].set_value(50)
        self.sing(desk, tone)
        self.assertAlmostEqual(abs(self.sing(desk, tone)[RATE // 2:]).max(), .5 * 10**(-12 / 20), delta=.002)

    def test_limiter_soft_knee_rounds_transient_overshoots_without_hard_clip_kinks(self):
        desk = self.desk()
        desk.compressor_controls[0]["enabled"].set_active(False)
        desk.dynamics_controls[0]["gate_db"].set_value(-80)
        desk.dynamics_controls[0]["limiter_db"].set_value(-6)
        desk.mic_mix.volumes[0].set_value(100)
        t = np.arange(RATE) / RATE
        # Smooth 15 ms ramp into a 3 dB overshoot over the -6 dB ceiling on a clean 400 Hz tone.
        ramp = np.clip((t - .25) / .015, 0.0, 1.0)
        ramp = .5 - .5 * np.cos(np.pi * ramp)
        lo_amp, hi_amp = 10**(-12 / 20), 10**(-3 / 20)
        env = lo_amp + (hi_amp - lo_amp) * ramp
        burst = (env * np.sin(2 * np.pi * 400 * t)).astype("f4")
        out = self.sing(desk, burst)
        ceil = 10**(-6 / 20)
        self.assertLessEqual(abs(out).max(), ceil + 1e-4)
        # Measure high-frequency (>6 kHz) crackle energy generated during the overshoot.
        from scipy.signal import butter, sosfilt
        hf = sosfilt(butter(4, 6000, fs=RATE, btype="highpass", output="sos"), out)
        steady = slice(round(.25 * RATE), round(.45 * RATE))
        self.assertLess(abs(hf[steady]).max(), .01 * ceil)

    def test_the_compressor_brings_loud_and_quiet_singers_to_one_level_by_itself(self):
        desk = self.desk()
        for lane, first, second in ((0, -24, -41), (3, -52, -38)):
            heard = []
            for level in (first, second, first):  # Another singer takes the mic, then hands it back.
                signal, t = phrases(level, seconds=12, noise=-95)
                out = self.sing(desk, signal, lane)
                self.assertAlmostEqual(desk.audio.call("mic_gain_now", lane), SUNG_DB - level, delta=1)
                heard.append(db(out[(t > 11) & (t % 1 > .8)]))
            self.assertLess(max(heard) - min(heard), 1, heard)

    def test_a_long_rest_or_the_others_in_the_speakers_never_turn_a_mic_up(self):
        desk = self.desk()
        signal, t = phrases(-32, seconds=10, noise=-62)
        self.sing(desk, signal)
        sung = desk.audio.call("mic_gain_now", 0)
        last = db(self.sing(desk, signal)[t % 1 > .8])
        room, _ = phrases(-150, seconds=30, noise=-62)
        others, _ = phrases(-59, seconds=60, noise=-62)
        # Its own lines go by unsung, then the others sing theirs, twice as loud.
        for quiet, line in ((room, True), (others, True), (2*others, False)):
            self.sing(desk, quiet, line=line)
            self.assertAlmostEqual(desk.audio.call("mic_gain_now", 0), sung, delta=.5)
        # The first word back is no louder than the ones before the rest.
        back = self.sing(desk, signal)
        first = (t >= .5) & (t < 1)
        self.assertAlmostEqual(db(back[first & (t > .8)]), last, delta=1)
        self.assertLess(20 * np.log10(abs(back[first]).max() / abs(back[(t % 1 > .8) & (t > 5)]).max()), 4)

    def test_the_level_moves_only_while_the_screen_shows_that_mic_a_line(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        backing = folder / "beat.wav"
        with wave.open(str(backing), "wb") as out:
            out.setparams((2, 2, RATE, 0, "NONE", ""))
            out.writeframes(np.zeros((8 * RATE, 2), "<i2").tobytes())
        song = dict(id="hook", track="hook", title="Hook", artist="Test", label="Hook", bpm=120, key="Test",
                    start=0, end=8, loop=False, rows={"lead": [[["Sing", "now"], [[2000, 3000], [3000, 6000]]]]})
        self.enterContext(patch("desk.playback_files", return_value=(backing, backing)))
        desk = self.desk(songs={"hook": song})
        desk.open_audio = lambda: True
        for lane in range(4):
            desk.set_song_assignment(lane, "anchor", "hook")
        desk.set_song_assignment(0, "lyrics", "hook")
        desk.tempo.set_value(120)
        desk.configure()
        desk.assignment_changed(1)
        desk.install()
        desk.audio.call("transport", 1, 0)
        desk.audio.call("transport", 0, 1)
        signal, _ = phrases(-40, seconds=8, noise=-95)
        rows = np.repeat(signal[None], 4, axis=0).copy()
        levels = []
        for at in range(0, len(signal) - 1600, 1600):
            desk.tick()
            levels.append([desk.audio.call("mic_gain_now", i) for i in range(2)])
            inputs = (FP * 4)(*(row[at:].ctypes.data_as(FP) for row in rows))
            left, right = np.zeros((2, 1600), "f4")
            desk.audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), 1600)
        red, silent = np.array(levels).T
        self.assertEqual(set(silent), {12})  # Singing just as loudly, with no words on screen.
        self.assertEqual(set(red[:60]), {12})  # Two seconds before the line.
        self.assertGreater(red[180], 14)
        self.assertEqual(len(set(red[190:])), 1)  # After its last word.

    def test_the_level_is_kept_for_next_time_and_leaves_with_the_compressor(self):
        desk = self.desk(defaults={"gain_db": [3, 0, 26, 26]})
        self.assertEqual([round(desk.audio.call("mic_gain_now", i)) for i in range(4)], [3, 0, 26, 26])
        signal, t = phrases(-35, seconds=8, noise=-95)
        self.sing(desk, signal)
        desk.flush()
        self.assertAlmostEqual(settings()["strips"][0]["gain"], 15, delta=1)
        chain = desk.chains_view.mic_chains[0]
        chain._toggle_fold(next(i for i, dev in enumerate(chain.devices) if dev["kind"] == "comp"))
        desk.tick()
        self.assertEqual(chain.auto_level.get_text(), f"{desk.audio.call('mic_gain_now', 0):+.0f} dB")
        desk.compressor_controls[0]["enabled"].set_active(False)
        desk.tick()
        self.assertEqual(chain.auto_level.get_text(), "Off")
        self.sing(desk, signal)
        np.testing.assert_allclose(self.sing(desk, signal)[t % 1 > .8], signal[t % 1 > .8], atol=1e-5)

    def test_reopen_legacy_oke_with_piano_decay_without_reinstating_lift(self):
        import oke
        from oke_playback import MicCues
        text = """status = draft
B loops "call" in donor every 2 bars
  carrier arp
  strike = +6 dB over 540 ms
  decay = -13 dB over 2800 ms
  compressor.max_lift = 45 dB
  compressor.threshold = -21 dB
A leads LibraryMaster.full
  compressor.max_lift = 45 dB
  volume = 182%
"""
        _, _, (piano,), levels = oke.parse(text)
        self.assertEqual(piano.decay, (-13, 2800))
        self.assertEqual(piano.mic_settings[0]["targets"]["1"], {"compressor.threshold": -21})
        self.assertNotIn("compressor.max_lift", str(levels))
        with self.assertRaisesRegex(ValueError, "max_lift"):
            oke.parse(text.replace("45 dB", "75 dB"))
        # Already compiled takes still carry the old setting in their cue events.
        d = self.desk()
        cues = MicCues(d, [dict(time=0, mic=1, values={"compressor.max_lift": 45, "volume": 104})])
        self.assertEqual(set(cues.tracks), {(0, "volume")})

    def test_songs_and_older_sessions_leave_the_level_alone_and_never_bring_the_lift_back(self):
        old = {f"mic.{n}.compressor.{key}": value for n in (1, 2, 3, 4) for key, value in
               dict(threshold=-8, ratio=8, attack=8, release=100, max_lift=45, room_floor=-62).items()}
        self.assertEqual(set(without_lift(old)), {f"mic.{n}.compressor.room_floor" for n in (1, 2, 3, 4)})
        authored = {"mic.1.compressor.threshold": -30, "mic.1.compressor.makeup": 10, "mic.1.limiter_db": -6}
        self.assertEqual(without_lift(authored), authored)

        desk = self.desk()
        today = list(desk.strips[0]["values"][8:13])
        desk.flush()
        session = json.loads(json.dumps(desk.session))
        for strip in session["strips"]:
            strip["values"][8:14] = [-8, 8, 8, 100, 45, -66]
            del strip["gain"]
        session["version_sounds"] = {"original:Song": dict(old, **{"mic.1.reverb": 12})}
        session["version_room_values"] = dict(old)
        desk.window.destroy()

        desk = self.desk(session)
        self.assertTrue(all(s["values"][8:13] == today for s in desk.strips))
        desk.audio.call("mic_gain", 0, 7)
        self.sing(desk, np.zeros(480, "f4"))
        desk.version_rack.select("original:Song")
        self.assertEqual(desk.strips[0]["values"][8:13], today)
        self.assertEqual(desk.strips[0]["reverb"], 12)
        desk.compressor_controls[0]["threshold"].set_value(-30)
        desk.version_rack.select()
        self.assertEqual(desk.strips[0]["values"][8], today[0])
        desk.version_rack.select("original:Song")
        self.assertEqual(desk.strips[0]["values"][8], -30)
        self.assertEqual(desk.audio.call("mic_gain_now", 0), 7)
        self.assertFalse(any("gain" in key for key in desk.session["version_sounds"]["original:Song"]))

    def test_every_songs_test_vocal_arrives_at_the_level_a_singer_does(self):
        for level in (-38, -27, -14):
            signal, t = phrases(level, noise=-100)
            arrived = at_singing_level((signal * 32768).astype("<i2")) / 32768
            self.assertAlmostEqual(db(arrived[t % 1 >= .5]), SUNG_DB, delta=.5)
        self.assertFalse(at_singing_level(np.zeros(9600, "<i2")).any())
        click = np.zeros(96000, "<i2")
        click[50000] = 9000
        self.assertLessEqual(abs(at_singing_level(click)).max(), 32000)


if __name__ == "__main__":
    unittest.main()
