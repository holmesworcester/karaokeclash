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


def room_mics(singers, length=None):
    """What all four mics hear in one room: each singer on their own mic, 24 dB quieter on the others."""
    length = length or len(next(iter(singers.values())))
    rows = np.random.default_rng(5).normal(size=(4, length)) * 10 ** (-78 / 20)
    for lane, voice in singers.items():
        rows += voice * np.where(np.arange(4) == lane, 1, 10 ** (-24 / 20))[:, None]
    return rows.astype("f4")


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
        return self.render(desk, rows)

    def render(self, desk, rows):
        rows = np.ascontiguousarray(rows, dtype="f4")
        inputs = (FP * 4)(*(row.ctypes.data_as(FP) for row in rows))
        left, right = np.zeros((2, rows.shape[1]), "f4")
        desk.audio.call("render", inputs, left.ctypes.data_as(FP), right.ctypes.data_as(FP), rows.shape[1])
        return left

    def gains(self, desk):
        return [desk.audio.call("mic_gain_now", lane) for lane in range(4)]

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

    def test_a_quiet_line_input_gets_its_own_gate(self):
        """A mic without a preamp arrives near the usual gate, so the gate would take its words for the room."""
        calibrated = dict(gain_db=[28, 26, 47, 42], gate_db=[-68, -68, -76, -76])
        quiet, t = phrases(-69, noise=-90)
        held = (t % 1 > .8) & (t > 1)
        for defaults, heard in ((dict(calibrated, gate_db=-60), False), (calibrated, True)):
            with self.subTest(gate=defaults["gate_db"]):
                desk = self.desk(defaults=defaults)
                self.sing(desk, quiet, lane=3)
                out = self.sing(desk, quiet, lane=3)
                self.assertEqual(db(out[held]) > -20, heard, f"{db(out[held]):.1f} dB")
        gate = [desk.dynamics_controls[lane]["gate_db"] for lane in range(4)]
        self.assertEqual([dial.get_value() for dial in gate], [-68, -68, -76, -76])
        gate[3].set_value(-40)
        desk.reset_mic_dynamics(3, "gate")
        self.assertEqual(gate[3].get_value(), -76)

    def test_a_songs_gate_hears_the_singer_and_not_the_cable(self):
        """Ten songs close the gate at -25 dB. Compared with the raw mic, that silenced everyone who sang."""
        calibrated = dict(gain_db=[28, 26, 47, 42], gate_db=[-68, -68, -76, -76])
        for lane, raw in ((0, -49), (1, -46), (2, -67), (3, -62)):
            with self.subTest(mic=lane + 1):
                desk = self.desk(defaults=calibrated)
                signal, t = phrases(raw, noise=-120)
                # Between the words, the speaker reaches this mic 20 dB under the singer.
                held, rest = (t % 1 > .8) & (t > 1), (t % 1 > .4) & (t % 1 < .48) & (t > 1)
                spill = 10 ** ((raw - 20) / 20) * 2 ** .5 * np.sin(2 * np.pi * 700 * np.arange(len(t)) / RATE)
                signal = (signal + spill * (t % 1 < .5)).astype("f4")
                self.sing(desk, signal, lane)
                plain = self.sing(desk, signal, lane)
                desk.version_rack.select("song", [dict(id=f"mic.{lane + 1}.gate_db", value=-25)])
                self.sing(desk, signal, lane)
                gated = self.sing(desk, signal, lane)
                self.assertAlmostEqual(db(gated[held]), db(plain[held]), delta=1)
                self.assertLess(db(gated[rest]), db(gated[held]) - 50)
                # The dial still shows the room's gate, and the next song starts without the written one.
                self.assertEqual(desk.dynamics_controls[lane]["gate_db"].get_value(), calibrated["gate_db"][lane])
                desk.version_rack.select("another")
                self.assertEqual(desk.song_gates, [-80] * 4)

    def test_a_song_follows_the_rooms_calibration_until_it_is_changed_there(self):
        session = {"version_sounds": {"song": {f"mic.{n}.gate_db": -64 for n in (1, 2, 3, 4)}}}
        desk = self.desk(defaults=dict(gate_db=[-68, -68, -76, -76]))
        desk.session.update(session)
        limiter = [desk.dynamics_controls[lane]["limiter_db"] for lane in range(4)]
        desk.version_rack.select("song")
        self.assertEqual([desk.dynamics_controls[lane]["gate_db"].get_value() for lane in range(4)], [-68, -68, -76, -76])
        limiter[1].set_value(-9)
        desk.version_rack.select()
        self.assertEqual([dial.get_value() for dial in limiter], [-1] * 4)
        kept = desk.session["version_sounds"]["song"]
        self.assertEqual({key: value for key, value in kept.items() if "limiter" in key}, {"mic.2.limiter_db": -9})
        for dial in limiter:
            dial.set_value(-3)  # The room is calibrated again.
        desk.version_rack.select("song")
        self.assertEqual([dial.get_value() for dial in limiter], [-3, -9, -3, -3])

    def test_a_gate_dial_goes_back_to_its_own_default(self):
        desk = self.desk(defaults=dict(gate_db=[-68, -68, -76, -76]))
        self.assertEqual([desk.dynamics_controls[lane]["gate_db"].default for lane in range(4)], [-68, -68, -76, -76])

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

    def test_the_master_volume_turns_everything_down_before_the_ceiling_can_squash_it(self):
        desk = self.desk(defaults={"gain_db": [0] * 4})
        signal, _ = phrases(SUNG_DB, noise=-90)
        rows = np.stack([signal] * 4)
        for lane in range(4):
            desk.audio.call("mic_follow", lane, True)
        crest = lambda x: 20 * np.log10(abs(x).max()) - db(x)
        heard = {}
        for volume in (100, 25, 12, 6, 0):
            desk.master_volume.set_value(volume)
            self.render(desk, rows)
            heard[volume] = self.render(desk, rows)
        self.assertAlmostEqual(20 * np.log10(abs(heard[100]).max()), -1, delta=.1)
        self.assertGreater(crest(heard[25]), crest(heard[100]) + 2, "Four loud singers at 100% are squashed. At 25% they aren't.")
        np.testing.assert_allclose(heard[6], heard[12] / 2, atol=.002)
        self.assertEqual(abs(heard[0][RATE:]).max(), 0)
        # The fader's meter shows what leaves the desk, and lets a peak fall slowly.
        for volume in (50, 0):
            desk.master_volume.set_value(volume)
            loudest = max(abs(self.render(desk, rows[:, at:at + 256])).max() for at in range(RATE, 2 * RATE, 256))
            self.assertAlmostEqual(desk.audio.call("output_peak"), loudest * (volume > 0), delta=.15)
        self.assertLess(desk.audio.call("output_peak"), 1e-3)
        desk.master_volume.set_value(25)
        desk.flush()
        again = Desk()
        self.addCleanup(again.window.destroy)
        self.assertEqual(again.master_volume.get_value(), 25)
        # No song and no fader of one singer moves it.
        again.mic_mix.volumes[0].set_value(60)
        self.assertEqual(again.master_volume.get_value(), 25)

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

    def test_a_singer_far_quieter_than_the_last_one_is_brought_up_in_seconds(self):
        for lane, quiet in ((0, -45), (1, -52), (3, -60)):
            desk = self.desk()
            loud, t = phrases(-20, seconds=6, noise=-78)
            held = (t > 5) & (t % 1 > .8)
            before = db(self.sing(desk, loud, lane)[held])
            self.assertAlmostEqual(self.gains(desk)[lane], 0, delta=1)
            soft, t = phrases(quiet, seconds=4, noise=-78)  # Two seconds of singing.
            out = self.sing(desk, soft, lane)
            self.assertAlmostEqual(self.gains(desk)[lane], SUNG_DB - quiet, delta=1.5)
            self.assertAlmostEqual(db(out[(t > 3) & (t % 1 > .8)]), before, delta=2)
            # The loud singer takes it back.
            self.sing(desk, loud, lane)
            self.assertAlmostEqual(self.gains(desk)[lane], 0, delta=1)

    def test_real_time_mic_switch_and_stance_changes_adapt_within_a_phrase(self):
        def sustained(level, seconds, noise=-78):
            t = np.arange(round(seconds * RATE)) / RATE
            voice = sum(np.sin(2 * np.pi * 196 * k * t + k) / k for k in range(1, 9))
            voice *= 10 ** (level / 20) / np.sqrt(np.mean(voice ** 2))
            room = np.random.default_rng(7).normal(size=len(t)) * 10 ** (noise / 20)
            return (voice + room).astype("f4")

        desk = self.desk()
        # Brief room silence before the first lyric, as before any song begins.
        self.sing(desk, np.random.default_rng(8).normal(size=round(.15 * RATE)).astype("f4") * 10 ** (-78 / 20), line=False)
        # Start with a loud singer at -20 dBFS, settled at 0 dB gain.
        before = db(self.sing(desk, sustained(-20, 2.0))[RATE:])
        self.assertAlmostEqual(self.gains(desk)[0], 0, delta=1)

        # Much quieter singer (-52 dBFS, 32 dB drop) takes the mic with zero gap: already mostly leveled
        # within 1.0 s, and locked within 1.5 dB by 1.8 s of continuous singing.
        self.sing(desk, sustained(-52, 1.0))
        self.assertGreater(self.gains(desk)[0], 25)
        out = self.sing(desk, sustained(-52, 0.8))
        self.assertAlmostEqual(self.gains(desk)[0], SUNG_DB + 52, delta=1.5)
        self.assertAlmostEqual(db(out[RATE // 4:]), before, delta=2)

        # Loud singer takes the mic back (-20 dBFS, +32 dB jump): tamed within 0.5 s.
        out = self.sing(desk, sustained(-20, 0.5))
        self.assertAlmostEqual(self.gains(desk)[0], 0, delta=1.5)
        self.assertAlmostEqual(db(out[RATE // 4:]), before, delta=2)

        # Mid-song singing stance changes: lean back (-26 -> -40 dBFS) and lean in (-40 -> -22 dBFS).
        self.sing(desk, sustained(-26, 1.5))
        self.assertAlmostEqual(self.gains(desk)[0], SUNG_DB + 26, delta=1)
        out_back = self.sing(desk, sustained(-40, 1.2))
        self.assertAlmostEqual(self.gains(desk)[0], SUNG_DB + 40, delta=1.5)
        self.assertAlmostEqual(db(out_back[round(.9 * RATE):]), before, delta=2)
        out_in = self.sing(desk, sustained(-22, 0.5))
        self.assertAlmostEqual(self.gains(desk)[0], SUNG_DB + 22, delta=1.5)
        self.assertAlmostEqual(db(out_in[RATE // 4:]), before, delta=2)

    def test_two_singers_swapping_mics_adapt_in_real_time(self):
        desk = self.desk(defaults={"gain_db": [12] * 4})
        loud, t = phrases(-22, seconds=6)
        soft, _ = phrases(-50, seconds=6)
        # Alternating 2-second turns, with mic_follow matching whose lines are on screen (as the desk drives it).
        def play_turns(assign):
            for sec in range(0, 6, 2):
                active = sec // 2 % 2
                desk.audio.call("mic_follow", 0, active == 0)
                desk.audio.call("mic_follow", 1, active == 1)
                sl = slice(sec * RATE, (sec + 2) * RATE)
                self.render(desk, room_mics({active: assign[active][sl]}))

        # Initial assignment: loud on Red (0), quiet on Gold (1).
        play_turns({0: loud, 1: soft})
        self.assertAlmostEqual(self.gains(desk)[0], SUNG_DB + 22, delta=1.5)
        self.assertAlmostEqual(self.gains(desk)[1], SUNG_DB + 50, delta=1.5)
        # Singers swap mics: quiet takes Red (0), loud takes Gold (1). Both flip within 6 s of alternating lines.
        play_turns({0: soft, 1: loud})
        self.assertAlmostEqual(self.gains(desk)[0], SUNG_DB + 50, delta=1.5)
        self.assertAlmostEqual(self.gains(desk)[1], SUNG_DB + 22, delta=1.5)

    def test_per_mic_auto_level_switches_control_each_mic_independently_and_persist(self):
        desk = self.desk(defaults={"gain_db": [12, 12, 26, 26]})
        # Every mic has a dedicated MIDI-mappable Auto-level switch starting ON.
        self.assertEqual(len(desk.mic_mix.auto_levels), 4)
        for lane, button in enumerate(desk.mic_mix.auto_levels):
            ident = f"mic.{lane + 1}.auto_level"
            self.assertEqual(button.get_name(), ident)
            self.assertTrue(button.get_active())
            self.assertIn(ident, desk.midi_map.maps.controls)
            self.assertIs(desk.midi_map.maps.controls[ident].w, button)

        chain0 = desk.chains_view.mic_chains[0]
        chain1 = desk.chains_view.mic_chains[1]
        for chain in (chain0, chain1):
            chain._toggle_fold(next(i for i, dev in enumerate(chain.devices) if dev["kind"] == "comp"))

        # Turn auto-level OFF on mic 0 only; mic 1 stays ON.
        desk.mic_mix.auto_levels[0].set_active(False)
        desk.tick()
        self.assertEqual(chain0.auto_level.get_text(), "Off")
        self.assertEqual(chain1.auto_level.get_text(), "+12 dB")

        # Quiet singer on mic 0 stays at fixed base gain (12 dB); quiet singer on mic 1 adapts to +30 dB.
        soft, _ = phrases(-50, seconds=6, noise=-78)
        self.sing(desk, soft, lane=0)
        self.sing(desk, soft, lane=1)
        desk.tick()
        self.assertAlmostEqual(self.gains(desk)[0], 12, delta=.1)
        self.assertAlmostEqual(self.gains(desk)[1], SUNG_DB + 50, delta=1.5)
        self.assertEqual(chain0.auto_level.get_text(), "Off")
        self.assertEqual(chain1.auto_level.get_text(), f"{self.gains(desk)[1]:+.0f} dB")

        # Re-enabling mic 0 mid-song immediately adapts it to the quiet singer without pumping room noise.
        desk.mic_mix.auto_levels[0].set_active(True)
        self.sing(desk, soft, lane=0)
        desk.tick()
        self.assertAlmostEqual(self.gains(desk)[0], SUNG_DB + 50, delta=1.5)
        self.assertEqual(chain0.auto_level.get_text(), f"{self.gains(desk)[0]:+.0f} dB")

        # Turning mic 0 OFF again returns it smoothly to its calibrated base gain (12 dB) instead of staying stuck at +30 dB.
        desk.mic_mix.auto_levels[0].set_active(False)
        desk.mic_mix.auto_levels[2].set_active(False)
        desk.tick()
        self.assertAlmostEqual(self.gains(desk)[0], 12, delta=.1)
        self.assertEqual(chain0.auto_level.get_text(), "Off")
        # Persist switch states across restart, and verify version selection leaves them alone.
        desk.flush()
        saved = json.loads(json.dumps(desk.session))
        self.assertEqual([s["auto_level"] for s in settings()["strips"]], [False, True, False, True])
        desk.window.destroy()

        desk = self.desk(saved)
        self.assertEqual([b.get_active() for b in desk.mic_mix.auto_levels], [False, True, False, True])
        desk.version_rack.select("original:Song")
        self.assertEqual([b.get_active() for b in desk.mic_mix.auto_levels], [False, True, False, True])

    def test_enabling_auto_level_mid_song_over_backing_never_pumps_the_backing(self):
        t = np.arange(16 * RATE) / RATE
        chord = sum(np.sin(2 * np.pi * f * (1 + (t // 1 % 4) / 8) * t) for f in (110, 220, 331, 442))
        beat = .06 * chord * (.4 + .6 * (t // 4 % 2)) + .3 * np.sin(2 * np.pi * 60 * t) * np.exp(-12 * (t % .5))
        desk = self.desk(defaults={"gain_db": [12] * 4})
        bed = np.repeat((beat * 32767).astype("<i2"), 2)
        desk.audio.prepare_track(bed, None, dict(start=0, end=16, loop=True, bpm=120))
        desk.audio.call("launch_at", -1, 0)
        desk.audio.call("transport", 1, 0)
        desk.audio.call("transport", 0, 1)
        for lane in range(4):
            desk.audio.call("mic_follow", lane, 1)
            desk.mic_mix.volumes[lane].set_value(0)
        # Start with mic 0 auto-level OFF while backing plays for 4 s (room & leak learn in background).
        desk.mic_mix.auto_levels[0].set_active(False)
        rows, late = room_mics({}, len(t)), round(.025 * RATE)
        rows[0, 10 * RATE:] += phrases(-36, seconds=6)[0]
        heard = np.zeros(late)
        for at in range(0, len(t), late):
            if at == 4 * RATE:
                # Flip mic 0 auto-level ON mid-song while only backing is playing (4..10 s).
                desk.mic_mix.auto_levels[0].set_active(True)
            heard = self.render(desk, rows[:, at:at + late] + heard * 10 ** (-30 / 20))
            if at == 10 * RATE - late:
                # Still no pumping during 6 s of backing-only after turning ON.
                self.assertAlmostEqual(self.gains(desk)[0], 12, delta=1)
        # Once the singer enters at 10..16 s, mic 0 locks onto them while others stay put.
        self.assertAlmostEqual(self.gains(desk)[0], SUNG_DB + 36, delta=2)
        for lane in (1, 2, 3):
            self.assertAlmostEqual(self.gains(desk)[lane], 12, delta=1)

    def test_a_mic_nobody_sings_into_never_turns_up_its_neighbour(self):
        for level in (-28, -50):
            desk = self.desk(defaults={"gain_db": [12] * 4})
            for lane in range(4):
                desk.audio.call("mic_follow", lane, 1)
            rows = room_mics({1: phrases(level, seconds=30)[0]})
            self.render(desk, rows)
            red, gold, green, blue = self.gains(desk)
            self.assertAlmostEqual(gold, SUNG_DB - level, delta=1.5)
            for gain in (red, green, blue):
                self.assertAlmostEqual(gain, 12, delta=.5)

    def test_a_quiet_singer_keeps_up_with_a_loud_one_in_a_duet(self):
        desk = self.desk(defaults={"gain_db": [0] * 4})
        loud, t = phrases(-24, seconds=32)
        soft, _ = phrases(-50, seconds=32)
        first = t % 8 < 4
        for lane in (0, 1):
            desk.audio.call("mic_follow", lane, 1)
        out = self.render(desk, room_mics({0: loud * first, 1: soft * ~first}))
        self.assertAlmostEqual(self.gains(desk)[0], SUNG_DB + 24, delta=1.5)
        self.assertAlmostEqual(self.gains(desk)[1], SUNG_DB + 50, delta=2)
        held = (t > 16) & (t % 1 > .8)
        self.assertAlmostEqual(db(out[held & ~first]), -10, delta=2)  # Like any singer at full volume.
        # Then both at once. The quiet one's mic now carries twice as much, and turns down by no more than that.
        self.render(desk, room_mics({0: loud, 1: soft}))
        self.assertAlmostEqual(self.gains(desk)[0], SUNG_DB + 24, delta=1.5)
        self.assertAlmostEqual(self.gains(desk)[1], SUNG_DB - db(room_mics({0: loud, 1: soft})[1][held]), delta=1.5)

    def test_the_backing_in_the_speakers_never_turns_a_mic_up_and_a_singer_over_it_does(self):
        t = np.arange(40 * RATE) / RATE
        # Chords that change each second, loud and soft, over a kick.
        chord = sum(np.sin(2 * np.pi * f * (1 + (t // 1 % 4) / 8) * t) for f in (110, 220, 331, 442))
        beat = .06 * chord * (.4 + .6 * (t // 4 % 2)) + .3 * np.sin(2 * np.pi * 60 * t) * np.exp(-12 * (t % .5))
        desk = self.desk(defaults={"gain_db": [12] * 4})
        bed = np.repeat((beat * 32767).astype("<i2"), 2)
        desk.audio.prepare_track(bed, None, dict(start=0, end=40, loop=True, bpm=120))
        desk.audio.call("launch_at", -1, 0)
        desk.audio.call("transport", 1, 0)
        desk.audio.call("transport", 0, 1)
        for lane in range(4):
            desk.audio.call("mic_follow", lane, 1)
            desk.mic_mix.volumes[lane].set_value(0)  # Only the backing comes out of the speakers.
        rows, late = room_mics({}, len(t)), round(.025 * RATE)
        rows[0, 20 * RATE:] += phrases(-34, seconds=20)[0]
        gains, heard = [], np.zeros(late)
        for at in range(0, len(t), late):  # The mics hear what the speakers played 25 ms ago.
            heard = self.render(desk, rows[:, at:at + late] + heard * 10 ** (-30 / 20))
            gains.append(self.gains(desk))
        half = len(gains) // 2
        for gain in gains[half - 1]:
            self.assertAlmostEqual(gain, 12, delta=1)
        red, *others = gains[-1]
        self.assertAlmostEqual(red, SUNG_DB + 34, delta=2)
        for gain in others:
            self.assertAlmostEqual(gain, 12, delta=1)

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

    def in_a_room(self, desk, coupling, seconds, seed=1, sung=None, lines=()):
        """The desk plays out of speakers that the mics hear, `coupling` dB down. Returns its output and every gain."""
        block, rng = 240, np.random.default_rng(seed)
        for lane in range(4):
            desk.audio.call("mic_follow", lane, lane in lines)
        # Sound takes 8 ms to arrive, then a quarter of a second to die away.
        echo = rng.normal(size=(4, RATE // 3)) * 10 ** (-3 * np.arange(RATE // 3) / (RATE / 4))
        echo *= (10 ** (np.array(coupling) / 20) / np.sqrt((echo ** 2).sum(1)))[:, None]
        echo = np.fft.rfft(np.pad(echo, ((0, 0), (384, 0))), 2 ** 15)
        length = round(seconds * RATE) // block * block
        mics = rng.normal(size=(4, length + 2 ** 15)) * 10 ** (-80 / 20)
        mics[:, 4800:9600] += .005 * rng.normal(size=4800)  # A bump on the floor sets it off.
        if sung is not None:
            mics[:, :length] += sung[:, :length]
        heard, gains = [], []
        for at in range(0, length, block):
            heard.append(self.render(desk, mics[:, at:at + block].clip(-1, 1)))
            mics[:, at:at + 2 ** 15] += np.fft.irfft(echo * np.fft.rfft(heard[-1], 2 ** 15))
            gains.append(self.gains(desk))
        return np.concatenate(heard), np.array(gains)

    def squealer(self, gain=44.8):
        """A mic whose preamp was turned up while the desk kept its gain for the old, quiet signal."""
        desk = self.desk(defaults={"gain_db": [7, gain, 7, 7], "gate_db": -68, "master_volume": 25})
        for lane, volume in enumerate((28, 35, 20, 50)):
            desk.mic_mix.volumes[lane].set_value(volume)
        return desk

    def test_a_squeal_is_turned_down_on_the_mic_that_makes_it_and_stays_gone(self):
        room = -40, -21, -40, -40
        for seed, lines in ((1, ()), (4, ()), (4, (1,))):  # Between lines, and while that mic has words.
            desk = self.squealer()
            out, gains = self.in_a_room(desk, room, 6, seed, lines=lines)
            self.assertGreater(db(out[RATE // 2:RATE]), -40)  # It does squeal.
            self.assertLess(db(out[4 * RATE:]), -60)
            np.testing.assert_allclose(gains[-1, [0, 2, 3]], 7, atol=.1)
            self.assertLess(gains[-1, 1], 25)
            # A singer on that mic comes through, and the squeal stays away.
            sung = np.zeros((4, 6 * RATE), "f4")
            sung[1], t = phrases(-30, 6)
            out, _ = self.in_a_room(desk, room, 6, seed + 1, sung, lines=(1,))
            self.assertGreater(db(out[(t > 4) & (t % 1 > .6)]), db(out[(t > 4) & (t % 1 > .45) & (t % 1 < .5)]) + 10)
            self.assertLess(db(self.in_a_room(desk, room, 2, seed + 2)[0][RATE:]), -60)

    def test_a_sound_that_outlasts_the_cut_is_a_person_and_keeps_its_level(self):
        t = np.arange(4 * RATE) / RATE
        wobble = 2 * np.pi * 440 * t + .5 * np.sin(2 * np.pi * 5.5 * t)
        held = .1 * (np.sin(wobble) + .5 * np.sin(2 * wobble) + .2 * np.sin(3 * wobble))  # A long held note.
        whistle = .1 * np.sin(2 * np.pi * 1500 * t)  # As pure and steady as a squeal, and no part of a loop.
        for sound, line in ((held, True), (held, False), (whistle, True), (whistle, False)):
            desk = self.desk(defaults={"gain_db": [0] * 4})
            rest = np.random.default_rng(3).normal(size=RATE).astype("f4") * 1e-4
            self.sing(desk, rest, line=line)
            heard = self.sing(desk, sound.astype("f4"), line=line)
            level = db(sound) - SUNG_DB if line else 0
            self.assertAlmostEqual(self.gains(desk)[0], -level, delta=1)
            # Any cut is over in half a second.
            quiet = sum(db(heard[at:at + 1200]) < db(heard) - 6 for at in range(0, len(heard), 1200))
            self.assertLess(quiet * .025, .5)
            if sound is held and line:
                self.assertEqual(quiet, 0)

    def test_a_mic_far_too_loud_comes_down_even_with_no_words_on_the_screen(self):
        desk = self.desk(defaults={"gain_db": [44.8, 12, 12, 12]})
        loud, _ = phrases(-12, seconds=2)
        self.sing(desk, loud, line=False)
        self.assertLess(self.gains(desk)[0], SUNG_DB + 12 + 12)  # No more than 12 dB over the singing level.
        self.assertEqual(self.gains(desk)[1:], [12] * 3)
        self.sing(desk, loud, line=True)  # Its next line settles the rest.
        self.assertAlmostEqual(self.gains(desk)[0], SUNG_DB + 12, delta=1)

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
