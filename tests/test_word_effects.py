"""Effects written for single words, measured at the desk's output."""
from functools import partial
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

import oke
import song_builder_desk_native_test as native
import test_song_parts as fixture
from audio import FP
from desk import Desk
from desk_audio import DeskAudio
import oke_sounds
from oke_sounds import DELAY_TIMES
from oke_playback import MicCues
from song_parts import write_reviewed
import stage_effects
from test_singing import at_singing_level
import word_effects

RATE, SECONDS = fixture.RATE, fixture.SECONDS
BLOCK, TICK = 240, 7
# One pitch per word, so an echo says which word it came from. 120 BPM: a beat is half a second.
WORDS = [("say", 2., 2.4, 60), ("my", 2.5, 2.9, 62), ("name", 3., 3.4, 64), ("say", 3.5, 3.9, 65),
         ("never", 6., 6.4, 67), ("again", 6.5, 6.9, 69), ("say", 10., 10.4, 71), ("it", 10.5, 10.9, 72)]
# One of these fits every setting.
SAMPLES = ("on", "50%", "5%", "3st", "5ct", "1", "100ms", "2ms", "2s", "20ms", "-20dB", "3dB", "2:1", "120Hz", "-60dB", "-100dB", "1/8", "dry", "tunelet",
           '"Warm choir"', '"Balanced"', '"Short room"', "0")
DRY = """sound Quiet
  volume = 40%
A leads DuetFixture.pink
  voice = dry
  compressor = off
  limiter = off
  gate = off
"""


def sung(words=WORDS):
    """Each word as a tone with 20 ms edges, on the recording's clock."""
    pcm, t = np.zeros(SECONDS*RATE, "f4"), np.arange(SECONDS*RATE)/RATE
    for _, a, b, pitch in words:
        pcm += (.3*np.sin(2*np.pi*hz(pitch)*t) * np.clip(np.minimum(t-a, b-t)/.02, 0, 1)).astype("f4")
    return pcm


def hz(pitch):
    return 440 * 2**((pitch-69)/12)


def amplitude(pcm, pitch, start, end):
    """How loud one note is in a passage."""
    block = pcm[round(start*RATE):round(end*RATE)]
    window = np.hanning(len(block))
    t = np.arange(len(block))/RATE
    return 2*abs(np.sum(block*window*np.exp(-2j*np.pi*hz(pitch)*t)))/window.sum()


def level(pcm, start, end):
    return float(np.sqrt(np.mean(pcm[round(start*RATE):round(end*RATE)]**2)))


class WordRecording(fixture.DuetRecording):
    def setUp(self):
        super().setUp()
        self.review()

    def review(self):
        def sheet(words):
            return [[[w for w, *_ in words], [[round(a*1000), round(b*1000)] for _, a, b, _ in words]]]
        audio = self.root / "pink.wav"
        fixture.stem(audio, sung())
        for name, pitch in (("nate", 55), ("robot", 50)):
            fixture.stem(self.root / (name + ".wav"), fixture.tone(pitch, 8, 10))
        return write_reviewed(self.recordings, fixture.KEY, dict(
            pink=dict(role="lead-vocal", label="P!nk", audio=audio,
                      rows=sheet(WORDS[:4]) + sheet(WORDS[4:6]) + sheet(WORDS[6:])),
            nate=dict(role="lead-vocal", label="Nate", audio=self.root / "nate.wav",
                      rows=[[["One", "two"], [[4000, 5000], [5000, 6000]]], [["Three", "four"], [[8000, 9000], [9000, 10000]]]]),
            # Comes in while P!nk holds "name", and talks over the next "say".
            guest=dict(role="lead-vocal", label="Guest", audio=self.root / "nate.wav",
                       rows=[[["so", "say", "it"], [[3300, 3700], [3700, 4200], [4300, 4800]]]]),
            robot=dict(role="backing-vocal-loop", label="Robot", audio=self.root / "robot.wav", notesMs=[*fixture.ROBOT, [10000, 14000, 48], [15000, 16000, 48]],
                       rows=[[["Doing", "it"], [[8000, 9000], [9000, 10000]]], [["Right"], [[14000, 15000]]]])))

    def compile(self, text):
        draft, sources = oke.arrange(text, "Words", self.zone)
        return draft, sources

    def cues(self, text):
        return [(e["mic"], round(e["time"], 3), round(e["until"], 3)) for e in self.compile(text)[0].get("micCues", [])
                if "until" in e]

    def open(self, text):
        return self.load(self.save(text)[0])

    def load(self, take):
        if not hasattr(self, "desk"):
            self.enterContext(patch("desk.STATE", self.root / "state.json"))
            with patch("desk.catalog", return_value={}), patch.object(DeskAudio, "resources"):
                self.desk = Desk()
                self.desk.mic_mix.studio.set_active(True)  # Exact levels in, exact levels out.
            self.addCleanup(self.desk.close)
        self.desk.load_built_version(take["id"], playlist=True)
        native.BuiltDesk.wait_for(self, lambda: self.desk.ready and self.desk.preparing_version is None)
        self.desk.audio.call("backing_enabled", False)
        return self.desk

    def play(self, mic, start, seconds, lane=3, *, seek=True):
        """What leaves the desk while one mic hears `mic`, with the desk's control tick running."""
        desk = self.desk
        for i in range(4):
            desk.audio.call("live", i, int(mic is not None and i == lane))
        if seek:
            desk.seek_to(start)
        desk.tick()
        desk.audio.call("transport", 0, 1)
        out = np.zeros((2, round(seconds*RATE)), "f4")
        for n, at in enumerate(range(0, out.shape[1], BLOCK)):
            if n % TICK == 0:
                desk.tick()
            size = min(BLOCK, out.shape[1]-at)
            inputs, block = (FP*4)(), np.zeros(size, "f4")
            position = round((desk.backing["start"]+desk.elapsed())*RATE)
            if mic is not None:
                heard = mic[position:position+size]
                block[:len(heard)] = heard
                inputs[lane] = block.ctypes.data_as(FP)
            desk.audio.call("render", inputs, *(np.ascontiguousarray(x[at:]).ctypes.data_as(FP) for x in out), size)
        return out

    def gains(self, out, start, count, plain=None):
        """How loud each of the first words came back, against how it was sung."""
        plain = sung() if plain is None else plain
        return [round(level(out[0], a+.05-start, b-.05-start)/level(plain, a+.05, b-.05), 2)
                for _, a, b, _ in WORDS[:count]]


class Placement(WordRecording):
    def test_a_window_opens_and_closes_halfway_into_the_gaps(self):
        text = DRY + '  on "my"\n    reverb = 30%\n'
        self.assertEqual(self.cues(text), [(0, 2.45, 2.95)])
        # With nobody singing nearby it opens half a beat early and stays a beat longer.
        self.assertEqual(self.cues(DRY + '  on "never again"\n    reverb = 30%\n'), [(0, 5.75, 7.4)])

    def test_counted_repeated_listed_and_spanned_words(self):
        effect = "\n    reverb = 30%\n"
        self.assertEqual(self.cues(DRY + '  on "say" #2' + effect), [(0, 3.45, 4.4)])
        self.assertEqual([a for _, a, _ in self.cues(DRY + '  on every "say"' + effect)], [1.75, 3.45, 9.75])
        self.assertEqual([a for _, a, _ in self.cues(DRY + '  on "name", "say" #3, "never"' + effect)],
                         [2.95, 5.75, 9.75])
        self.assertEqual(self.cues(DRY + '  on "my" ... "never"' + effect), [(0, 2.45, 6.45)])
        self.assertEqual(self.cues(DRY + '  on "say" #2 ... "it"' + effect), [(0, 3.45, 11.4)])

    def test_two_singers_who_share_a_window_are_matched_one_at_a_time(self):
        plain = "\n  compressor = off\n"
        for mic, text in ((0, "A leads DuetFixture.pink + DuetFixture.guest" + plain),
                          (1, DRY.replace("pink", "nate") + "B sings DuetFixture.pink + DuetFixture.guest" + plain)):
            for cue, spans in (
                    # It opens on the word, because P!nk is still singing the last one.
                    ('on "so say it"', [(3.3, 5.3)]),
                    ('on "so"', [(3.3, 3.7)]),
                    # P!nk's "name" ends at 3.4 s, over the guest's "so".
                    ('on "name"', [(2.95, 3.4)]),
                    # Counted by time, whoever sings it.
                    ('on "say" #3', [(3.7, 4.25)]),
                    ('on every "say"', [(1.75, 2.45), (3.5, 3.9), (3.7, 4.25), (9.75, 10.45)]),
                    ('on "name" ... "it"', [(2.95, 5.3)]),
                    ('at "so"', [3.3]), ('at "say" #3', [3.7]), ('after "so say it"', [4.8])):
                with self.subTest(cue, mic=mic):
                    draft, _ = self.compile(f"{text}  {cue}\n    reverb = 30%\n")
                    events = [e for e in draft["micCues"] if e["mic"] == mic and e["time"]]
                    self.assertEqual([(round(e["time"], 3), round(e["until"], 3)) if "until" in e else round(e["time"], 3)
                                      for e in events], spans)
            with self.assertRaisesRegex(ValueError, 'No match for "name so"'):
                self.compile(text + '  on "name so"\n    reverb = 30%\n')

    def test_mistakes_name_the_line_and_the_word(self):
        for cue, message in (('on "nobody", "my"', 'Line 8: No match for "nobody" in this part'),
                             ('on "say" #4', 'Line 8: No match for "say" #4'),
                             ("on my", 'Line 8: Expected on "word"'),
                             ('on every "say" #2', 'Line 8: Expected on "word"')):
            with self.subTest(cue), self.assertRaisesRegex(ValueError, message):
                self.compile(DRY + f"  {cue}\n    reverb = 30%\n")
        with self.assertRaisesRegex(ValueError, "A has none"):
            self.compile(DRY + '  on "my"\n    voice = chord\n')
        with self.assertRaisesRegex(ValueError, "character can't change on one word"):
            self.compile(DRY + '  on "my"\n    voice = "Homer Simpson"\n')
        for setting, message in (("lowpass = 600Hz", "lowpass can't change on one word. Use filter.high$"),
                                 ("tune.notes = G", "tune.notes can't change on one word$")):
            with self.subTest(setting), self.assertRaisesRegex(ValueError, message):
                self.compile(DRY + f'  on "my"\n    {setting}\n')

    def test_a_take_without_word_cues_has_none_in_its_draft(self):
        draft, _ = self.compile(DRY + '  at "my"\n    reverb = 30%\n')
        self.assertFalse(any("until" in e or "line" in e for e in draft["micCues"]))
        self.assertEqual(json.dumps(draft["micCues"]).count("time"), 2)


class Placed(WordRecording):
    """Words on the other mics, and words that change while the take plays."""
    def test_each_singer_of_a_duet_loop_has_their_own_words(self):
        loop = (f'B + C loop "say" ... "again" in {fixture.SONG} every 4 bars\n'
                '  carrier = Robot\n')
        # B sings the first line from bar 5 and C answers from bar 7, each with their own setting.
        self.assertEqual(self.cues(loop + '  on "my", "again"\n    reverb = 40%\n    C.reverb = 10%\n' + DRY),
                         [(1, 8.45, 8.95), (2, 12.45, 13.4)])
        draft, _ = self.compile(loop + '  on "my", "again"\n    reverb = 40%\n    C.reverb = 10%\n' + DRY)
        self.assertEqual([e["values"] for e in draft["micCues"] if "until" in e], [{"reverb": 40}, {"reverb": 10}])

    def test_the_engine_holds_every_setting_the_language_has(self):
        self.open(DRY)
        sounds = {}
        for key in sorted((oke_sounds.MIC_KEYS | {"tal." + k for k in oke_sounds.TAL}) - set(oke_sounds.TONE) - stage_effects.KEYS):
            for value in SAMPLES:
                try:
                    sounds[key] = value, oke_sounds.assignment(key, value)
                    break
                except ValueError:
                    continue
        # delay.hold names a word instead of a value.
        self.assertEqual(set(oke_sounds.MIC_KEYS) - set(sounds), {"sound", "delay.hold", *oke_sounds.TONE, *stage_effects.KEYS})
        sounds["delay.hold"] = "until", {"delay_hold": 4.5}
        for name, values in oke_sounds.VOICES.items():
            if values <= 2:
                sounds["voice " + name] = name, oke_sounds.assignment("voice", name)
        for key, (value, settings) in sounds.items():
            for lane in range(4):
                with self.subTest(key, value=value, lane=lane):
                    held = dict(MicCues(self.desk, []).settings(lane, settings))
                    word_effects.publish(self.desk, SimpleNamespace(words={lane: [[2., 3., held]]}))

    def test_a_carrier_voice_on_one_word_leaves_the_singer_natural_around_it(self):
        lines = '  compressor = off\n  limiter = off\n  gate = off\n'
        self.open('B sings DuetFixture.robot\n' + lines + '  on "it"\n    voice = vocoder\n' + DRY)
        mic = fixture.tone(50, 8, 10).astype("f4") + fixture.tone(50, 14, 15).astype("f4")
        out = np.concatenate((np.zeros(7*RATE, "f4"), self.play(mic, 7, 9, lane=0)[0]))
        # The singer holds D2. Only "it" plays the part's own F2.
        for start, end, sung in ((8.2, 8.9, True), (9.2, 9.7, False), (14.2, 14.9, True)):
            self.assertEqual(amplitude(out, 50, start, end) > .1, sung, start)
        self.assertGreater(amplitude(out, 53, 9.2, 9.7), 4*amplitude(out, 53, 8.2, 8.9))

    def test_words_move_with_a_live_edit_and_leave_with_it(self):
        desk = self.open(DRY)
        desk.open_audio = lambda: True
        view = desk.compose_view
        desk.tab_compose.clicked()
        view.new_btn.clicked()
        buffer = view.editor.get_buffer()
        wait = partial(native.BuiltDesk.wait_for, self)
        first, second = (DRY + f'  on "{word}"\n    volume = 10%\n' for word in ("my", "name"))
        buffer.set_text(first)
        view.save_btn.clicked()
        desk.play.clicked()
        wait(lambda: view._pending is None and desk.preparing_version is None and desk.ready)
        desk.audio.call("backing_enabled", False)
        for text, gain in ((first, [1, .1, 1]), (second, [1, 1, .1]), (DRY, [1, 1, 1])):
            desk.audio.call("transport", 0, 0)
            buffer.set_text(text)
            wait(lambda: view._loaded_text == text or view.live.status.get_text().startswith("⚠"))
            self.assertEqual(view._loaded_text, text, view.live.status.get_text())
            self.assertEqual(self.gains(self.play(sung(), 1.9, 1.7), 1.9, 3), gain)

    def test_a_saved_take_and_its_test_vocal_keep_their_words(self):
        first = self.save(DRY + '  on "my"\n    volume = 10%\n')[0]
        self.open(DRY + '  on "name"\n    volume = 10%\n')
        self.assertEqual(self.gains(self.play(sung(), 1.9, 1.7), 1.9, 3), [1, 1, .1])
        # The desk closes, and an earlier take comes back from the archive.
        self.desk.close()
        del self.desk
        self.load(first)
        self.assertEqual(self.gains(self.play(sung(), 1.9, 1.7), 1.9, 3), [1, .1, 1])
        self.desk.test.set_inputs([False, False, False, True], start=False)
        native.BuiltDesk.wait_for(self, lambda: (self.desk.tick(), not any(self.desk.test.pending))[1])
        vocal = at_singing_level((sung()*32768).astype("<i2")) / 32768
        self.assertEqual(self.gains(self.play(None, 1.9, 1.7), 1.9, 3, vocal), [1, .1, 1])


class Sound(WordRecording):
    def test_a_word_without_the_echo_stays_out_of_the_mics_ping_pong(self):
        ping = DRY + ("  delay = on\n  delay.pingpong = on\n  delay.time = 1/4\n"
                      "  delay.feedback = 0%\n  delay.mix = 80%\n")
        # Only the repeats leave the centre, so the difference between the sides is the echo.
        start, end = next((a, b) for w, a, b, _ in WORDS if w == "again")
        heard = []
        for text in (ping, ping + '  on "never again"\n    delay.mix = 0%\n'):
            self.open(text)
            out = self.play(sung(), 5, 4)
            across = (out[0]-out[1])[None]
            heard.append(level(across[0], start-5+.1, end-5+.9))
        self.assertGreater(heard[0], .005)
        self.assertLess(heard[1], .02*heard[0])

    def wet(self, words, **where):
        """The difference one word cue makes to the same singing."""
        where = where or dict(start=1, seconds=14)
        mic = sung()
        self.open(DRY)
        plain = self.play(mic, **where)[0]
        self.open(DRY + words)
        changed = self.play(mic, **where)[0]
        # Index both by recording time.
        pad = np.zeros(round(where["start"]*RATE), "f4")
        return np.concatenate((pad, plain)), np.concatenate((pad, changed))

    def test_one_word_echoes_over_a_dry_line(self):
        plain, out = self.wet('  on "my"\n    delay.time = 1/2\n    delay.feedback = 50%\n    delay.mix = 40%\n')
        wet = out - plain
        # Every word is dry. The first echo falls one second after "my".
        self.assertEqual(abs(wet[:round(3.4*RATE)]).max(), 0)
        first = amplitude(wet, 62, 3.55, 3.85)
        self.assertAlmostEqual(first, .3*.4, delta=.01)
        for n in (2, 3, 4):
            self.assertAlmostEqual(amplitude(wet, 62, 2.55+n, 2.85+n)/first, .5**(n-1), delta=.04)
        # No other word is in the echo.
        for start, pitch in ((4., 64), (4.5, 65), (3.5, 60)):
            self.assertLess(amplitude(wet, pitch, start+.05, start+.35), .002)

    def test_an_echo_dies_completely(self):
        plain, out = self.wet('  on "my"\n    delay.time = 1/8\n    delay.feedback = 30%\n    delay.mix = 40%\n')
        wet = out - plain
        self.assertGreater(level(wet, 3., 3.1), .01)
        # Each repeat is 10 dB down, so the last one the desk keeps is about three seconds behind the word.
        self.assertEqual(abs(wet[round(6*RATE):]).max(), 0)

    def test_reverb_on_one_word_rings_out_and_leaves_the_next_word_dry(self):
        plain, out = self.wet('  on "again"\n    reverb = 60%\n')
        wet = out - plain
        self.assertEqual(abs(wet[:round(6.4*RATE)]).max(), 0)
        self.assertGreater(level(wet, 6.9, 7.0), .01)
        self.assertGreater(level(wet, 7.1, 7.2), 1e-4)
        self.assertEqual(abs(wet[round(9.9*RATE):]).max(), 0)

    def test_no_tail_survives_a_seek_a_stop_or_the_end_of_a_loop(self):
        echo = '  on "my"\n    delay.time = 1/4\n    delay.feedback = 80%\n    delay.mix = 80%\n    reverb = 50%\n'
        self.open(DRY + echo)
        mic, silence = sung(), np.zeros(SECONDS*RATE, "f4")
        self.assertGreater(level(self.play(mic, 2, 1.8)[0], 1.5, 1.8), .01)
        after = self.play(silence, 12, 2)[0]
        self.assertEqual(abs(after[round(.02*RATE):]).max(), 0)
        self.play(mic, 2, 1.8)
        self.desk.audio.call("transport", 0, 0)
        stopped = np.zeros((2, RATE), "f4")
        self.desk.audio.call("render", (FP*4)(), *(x.ctypes.data_as(FP) for x in stopped), RATE)
        self.desk.audio.call("transport", 0, 1)
        self.assertEqual(abs(self.play(silence, 0, 1, seek=False)[0]).max(), 0)
        # A loop of bars 1 and 2 ends at 4 s, in the middle of the echoes.
        self.open(DRY + "  repeat bars 1..2 forever\n" + echo)
        looped = self.play(mic, 2, 4)[0]
        self.assertGreater(level(looped, 1.6, 2.), .01)
        self.assertEqual(abs(looped[round(2.02*RATE):round(3.9*RATE)]).max(), 0)

    def test_each_word_keeps_its_own_echo_time(self):
        plain, out = self.wet(
            '  on "my"\n    delay.time = 1/2\n    delay.feedback = 60%\n    delay.mix = 50%\n'
            '  on "name"\n    delay.time = 1/4.\n    delay.feedback = 0%\n    delay.mix = 50%\n')
        wet = out - plain
        self.assertAlmostEqual(amplitude(wet, 64, 3.8, 4.1), .15, delta=.01)
        self.assertLess(amplitude(wet, 64, 4.55, 4.85), .002)
        # "my" goes on repeating every second under the other word's echo.
        for n in (1, 2, 3):
            self.assertAlmostEqual(amplitude(wet, 62, 2.55+n, 2.85+n), .15*.6**(n-1), delta=.012)

    def test_a_word_returns_to_the_setting_in_force_when_it_ends(self):
        plain, out = self.wet('  on "my name say"\n    volume = 50%\n  at "name"\n    volume = 20%\n'
                              '  on "name"\n    volume = 80%\n')
        gain = [level(out, a+.05, b-.05)/level(plain, a+.05, b-.05) for _, a, b, _ in WORDS]
        # Later written wins on "name". The cue inside the phrase waits until the phrase is over.
        np.testing.assert_allclose(gain, [1, .5, .8, .5, .2, .2, .2, .2], atol=.01)

    def test_a_pitch_shift_starts_on_its_word_and_finishes_it(self):
        # The voice holds one vowel through all four words, so any hole or click is the desk's.
        t = np.arange(SECONDS*RATE)/RATE
        held = (.3*np.sin(2*np.pi*hz(60)*t) * np.clip(np.minimum(t-2, 4-t)/.02, 0, 1)).astype("f4")
        for setting, low in (("pitch.shift = -5st", 55), ("pitch.shift = 7st", 67)):
            with self.subTest(setting):
                self.open(DRY + f'  on "my"\n    {setting}\n')
                out = np.concatenate((np.zeros(RATE, "f4"), self.play(held, 1, 4)[0]))
                # Dry outside 2.45 to 2.95 s, shifted inside, and no more than 45 ms late on either edge.
                for start, end, pitch, other in ((2.2, 2.44, 60, low), (2.5, 2.94, low, 60), (3., 3.4, 60, low)):
                    self.assertGreater(amplitude(out, pitch, start, end), .2)
                    self.assertLess(amplitude(out, other, start, end), .01)
                for edge in (2.45, 2.95):
                    near = [level(out, edge+k*.005, edge+(k+1)*.005) for k in range(-4, 24)]
                    self.assertGreater(min(near), .1, near)
                    # The shifter used to run dry about 70 ms into a word.
                    # A click has energy far above a 260 Hz tone.
                    block = out[round((edge-.02)*RATE):round((edge+.06)*RATE)] * np.hanning(round(.08*RATE))
                    high = abs(np.fft.rfft(block))[round(6000*.08):]
                    self.assertLess(high.max()*4/len(block), 3e-4)

    def test_a_shifted_voice_sings_together_with_the_dry_one_under_it(self):
        # Short bursts of a buzzy voice show when each half leaves the desk.
        t = np.arange(SECONDS*RATE)/RATE
        gate = sum(np.clip(np.minimum(t-a, b-t)/.003, 0, 1) for a, b in ((2.1, 2.3), (2.5, 2.62), (2.9, 3.2), (3.4, 3.5)))
        voice = (.1*gate*sum(np.sin(2*np.pi*140*k*t)/k for k in range(1, 20))).astype("f4")
        def envelope(x):
            shape = np.hanning(240)
            return np.convolve(abs(x), shape/shape.sum(), "same")
        def late(x):
            sung, heard = envelope(voice[2*RATE:4*RATE]), envelope(x)
            return np.argmax([np.corrcoef(sung[:-k or None], heard[k:])[0, 1] for k in range(0, 1920, 12)])/4
        for shift, dry_late in ((5, 12), (-3, 12), (-7, 22.5)):
            heard = {}
            for wet in (33, 100):
                self.open(DRY.replace("dry", "pitch") + f"  pitch.shift = {shift}st\n  pitch.wet = {wet}%\n")
                heard[wet] = self.play(voice, 2, 2)[0]
            dry = heard[33] - .33*heard[100]
            self.assertAlmostEqual(late(dry), dry_late, delta=.5)
            self.assertAlmostEqual(late(heard[100]), late(dry), delta=2.5, msg=shift)

    def test_a_blended_word_joins_a_held_note_without_a_hole_or_a_click(self):
        t = np.arange(SECONDS*RATE)/RATE
        held = (.3*np.sin(2*np.pi*hz(60)*t)).astype("f4")
        self.open(DRY + '  on "my"\n    pitch.shift = -7st\n    pitch.wet = 19%\n')
        out = np.concatenate((np.zeros(RATE, "f4"), self.play(held, 1, 4)[0]))
        self.assertAlmostEqual(amplitude(out, 60, 2.55, 2.9), .3*.81, delta=.01)
        self.assertAlmostEqual(amplitude(out, 53, 2.55, 2.9), .3*.19, delta=.01)
        for edge in (2.45, 2.95):
            near = [level(out, edge+k*.005, edge+(k+1)*.005) for k in range(-4, 24)]
            self.assertGreater(min(near), .08, near)
            self.assertLess(max(near), .33, near)
            block = out[round((edge-.02)*RATE):round((edge+.06)*RATE)] * np.hanning(round(.08*RATE))
            self.assertLess(abs(np.fft.rfft(block))[round(6000*.08):].max()*4/len(block), 3e-4)

    def test_a_named_sound_and_a_mute_hold_for_their_words(self):
        plain, out = self.wet('  on "name", "it"\n    sound = Quiet\n  on "never again"\n    mute = on\n',
                              start=1, seconds=11)
        gain = [level(out, a+.05, b-.05)/level(plain, a+.05, b-.05) for _, a, b, _ in WORDS]
        np.testing.assert_allclose(gain, [1, 1, .4, 1, 0, 0, 1, .4], atol=.01)

    def test_a_word_overrides_an_echo_that_is_already_on(self):
        base = '  delay = on\n  delay.time = 1/8\n  delay.feedback = 0%\n  delay.mix = 50%\n'
        self.open(DRY)
        plain = self.play(sung(), 1, 6)[0]
        self.open(DRY + base + '  on "name"\n    delay.time = 1/4\n    delay.mix = 100%\n'
                  '  on "never"\n    delay = off\n')
        wet = np.concatenate((np.zeros(RATE, "f4"), self.play(sung(), 1, 6)[0] - plain))
        # The line's own echo comes a quarter second after "say" and "my".
        for pitch, start in ((60, 2.), (62, 2.5), (65, 3.5)):
            self.assertAlmostEqual(amplitude(wet, pitch, start+.3, start+.6), .15, delta=.012)
        # "name" is only in its own echo, at half a second.
        self.assertAlmostEqual(amplitude(wet, 64, 3.55, 3.85), .3, delta=.012)
        self.assertLess(amplitude(wet, 67, 6.3, 6.6), .002)
        self.assertAlmostEqual(amplitude(wet, 69, 6.8, 6.99), .15, delta=.03)

    def test_every_length_on_the_echo_dial(self):
        # Beats of half a second. The mic says one word and nothing else.
        lengths = {"1/32": .125, "1/16": .25, "1/8": .5, "1/8.": .75, "1/4": 1, "1/2": 2, "1/8t": 1/3,
                   "1/16.": .375, "1/4t": 2/3, "1/4.": 1.5, "1/2.": 3, "1/1": 4}
        self.assertEqual(list(lengths), list(DELAY_TIMES))
        click = np.zeros(SECONDS*RATE, "f4")
        click[round(2.6*RATE)] = 1
        for name, beats in lengths.items():
            with self.subTest(name):
                self.open(DRY + f'  on "my"\n    delay.time = {name}\n    delay.feedback = 0%\n    delay.mix = 100%\n')
                out = self.play(click, 2.5, 2.6)[0]
                out[:round(.11*RATE)] = 0
                self.assertAlmostEqual(np.argmax(abs(out))/RATE, .1+beats/2, delta=.001)

    def test_a_knob_stays_live_between_the_words(self):
        desk = self.open(DRY + '  on "never"\n    volume = 10%\n')
        mic = sung()
        self.play(mic, 1, 4.9)
        desk.mic_mix.volumes[3].set_value(60)
        out = self.play(mic, 5.9, 6, seek=False)[0]
        plain = mic[round(5.9*RATE):]
        self.assertAlmostEqual(level(out, .15, .45)/level(plain, .15, .45), .1, delta=.01)
        self.assertAlmostEqual(level(out, .65, .95)/level(plain, .65, .95), .6, delta=.01)
        self.assertEqual(desk.mic_mix.volumes[3].get_value(), 60)


if __name__ == "__main__":
    unittest.main()
