"""Filter, drive, double, flange, the settings of an echo, and space, measured at the desk's output."""
import unittest

import numpy as np
from scipy import signal

from audio import FP
from performance_controls import MIC_EFFECTS, octaves
from test_word_effects import DRY, RATE, SECONDS, WordRecording, amplitude, hz, level, sung

BARS = 2.  # Seconds in a bar.


def noise(start=0, end=SECONDS, size=.05):
    pcm = np.zeros(SECONDS*RATE, "f4")
    span = slice(round(start*RATE), round(end*RATE))
    pcm[span] = size*np.random.default_rng(4).standard_normal(SECONDS*RATE)[span]
    return pcm


def power(pcm, frequency, width=1.12):
    """The power in a narrow band."""
    size = min(4096, len(pcm))
    window = np.hanning(size)
    blocks = [abs(np.fft.rfft(pcm[i:i+size]*window))**2 for i in range(0, len(pcm)-size+1, max(1, size//2))]
    bins = np.fft.rfftfreq(size, 1/RATE)
    return np.mean(blocks, axis=0)[(bins > frequency/width) & (bins < frequency*width)].sum()


def decibels(ratio):
    return 10*np.log10(ratio)


class EffectRecording(WordRecording):
    def hear(self, text, mic, start=0, seconds=8):
        """Left and right on the recording's clock."""
        self.open(DRY + text)
        return np.pad(self.play(mic, start, seconds), ((0, 0), (round(start*RATE), 0)))

    def turn(self, **values):
        """Move the desk's own knobs instead of writing a take."""
        for key, *_, rest, _ in MIC_EFFECTS:
            self.desk.set_lane_control(3, key, values.get(key, rest))


class Filter(EffectRecording):
    def response(self, frequencies, **values):
        self.turn(**values)
        out = self.play(noise(), 1, 6)[0, RATE//2:]
        return [round(float(decibels(power(out, f)/power(self.plain, f))), 1) for f in frequencies]

    def test_both_cuts_fall_24_db_an_octave_and_the_bump_sits_at_2500_hz(self):
        self.open(DRY)
        plain = self.play(noise(), 1, 6)
        self.plain = plain[0, RATE//2:]
        low = self.response((150, 300, 1000, 4000), filter_low=octaves(300))
        np.testing.assert_allclose(low, [-24, -6, 0, 0], atol=1)
        high = self.response((300, 1000, 4000, 8000), filter_high=octaves(4000))
        np.testing.assert_allclose(high, [0, 0, -6, -27], atol=1)
        bump = self.response((300, 1000, 2500, 8000), filter_presence=8)
        np.testing.assert_allclose(bump, [0, 1.5, 8, 1], atol=.6)
        # Back at rest, nothing is left of any of them.
        self.turn()
        self.play(noise(), 1, 1)
        np.testing.assert_array_equal(self.play(noise(), 1, 6), plain)

    def test_resonance_rings_at_the_cut_and_the_voice_below_steps_back(self):
        self.open(DRY)
        self.plain = self.play(noise(), 1, 6)[0, RATE//2:]
        for ring in (12, 24):
            below, edge, above = self.response((150, 1000, 2000), filter_high=octaves(1000), filter_resonance=ring)
            self.assertAlmostEqual(below, -.6*ring, delta=1)
            # The peak is narrower than the band it is measured in.
            self.assertAlmostEqual(edge-below, ring, delta=2.5)
            self.assertLess(above, below-18)

    def test_a_cutoff_moves_evenly_in_octaves_over_its_word(self):
        # 50 Hz harmonics, all as loud as each other, show where the peak is.
        t = np.arange(SECONDS*RATE)/RATE
        comb = sum(np.cos(2*np.pi*50*k*t + k*k) for k in range(1, 200)).astype("f4")*.004
        out = self.hear('  on "my"\n    filter.high = 4kHz -> 500Hz\n    filter.resonance = 24dB\n', comb, 1, 4)[0]
        bins = np.fft.rfftfreq(RATE//10, 1/RATE)
        for part, expected in ((.2, 2639), (.5, 1414), (.8, 758)):
            centre = round((2.45 + .5*part)*RATE)
            heard = abs(np.fft.rfft(out[centre-RATE//20:centre+RATE//20]*np.hanning(RATE//10)))
            near = (bins > expected/2) & (bins < expected*2)
            peak = np.exp(np.average(np.log(bins[near]), weights=heard[near]**4))
            self.assertAlmostEqual(peak/expected, 1, delta=.06, msg=part)
        # The singing around the word is untouched.
        np.testing.assert_allclose(out[round(1.1*RATE):round(2.4*RATE)], comb[round(1.1*RATE):round(2.4*RATE)], atol=1e-6)

    def test_a_filter_opens_and_closes_without_a_click(self):
        t = np.arange(SECONDS*RATE)/RATE
        held = (.3*np.sin(2*np.pi*220*t)).astype("f4")
        out = self.hear('  on "my"\n    filter.low = 150Hz\n    filter.high = 5kHz -> 900Hz\n'
                        '  on "name"\n    filter.high = 4kHz\n    filter.presence = 8dB\n', held, 1, 4)[0]
        for edge in (2.45, 2.95, 3.45):
            block = out[round((edge-.04)*RATE):round((edge+.04)*RATE)]*np.hanning(round(.08*RATE))
            high = abs(np.fft.rfft(block))[round(6000*.08):]
            self.assertLess(high.max()*4/len(block), 3e-4, edge)

    def test_a_resonant_voice_is_not_much_louder_than_a_dry_one(self):
        # A buzzy voice sliding from 110 to 220 Hz passes a harmonic through the peak all the time.
        t = np.arange(SECONDS*RATE)/RATE
        phase = 2*np.pi*np.cumsum(110*2**(t/SECONDS))/RATE
        voice = sum(np.sin(k*phase)/k for k in range(1, 60)).astype("f4")*.06
        self.open(DRY)
        dry = abs(self.play(voice, 1, 6)).max()
        for cut in (500, 1000, 3000):
            self.turn(filter_high=octaves(cut), filter_resonance=24)
            self.assertLess(20*np.log10(abs(self.play(voice, 1, 6)).max()/dry), 4, cut)


class Moves(EffectRecording):
    def test_a_volume_can_fade_over_a_phrase(self):
        out = self.hear('  on "my name say"\n    volume = 0% -> 100%\n', noise(), 1, 5)[0]
        # The window runs from 2.45 s to a beat after the last word, at 4.4 s.
        gain = [level(out, t-.02, t+.02)/level(noise(), t-.02, t+.02) for t in (2.6, 3., 3.5, 4.2, 5.)]
        np.testing.assert_allclose(gain, [.077, .282, .538, .897, 1], atol=.03)
        # No steps: each 5 ms block starts where the last one ended.
        steady = self.hear('  on "my name say"\n    volume = 0% -> 100%\n',
                           np.full(SECONDS*RATE, .1, "f4"), 1, 5)[0]
        self.assertLess(abs(np.diff(steady[round(2.5*RATE):round(4.3*RATE)])).max(), .1/(1.9*RATE)*1.6)

    def test_a_word_inside_a_move_interrupts_it_and_the_move_carries_on(self):
        text = DRY + '  on "my" ... "again"\n    volume = 0% -> 100%\n  on "name"\n    volume = 100%\n'
        self.open(text)
        words = self.desk.version_rack.cues.words[3]
        self.assertEqual([[round(a, 2), round(b, 2)] for a, b, _ in words], [[2.45, 2.95], [2.95, 3.45], [3.45, 7.4]])
        before, name, after = (values["volume"] for *_, values in words)
        self.assertEqual(name, 100)
        np.testing.assert_allclose(before + after, [0, 10.1, 20.2, 100], atol=.1)

    def test_mistakes_name_the_line(self):
        for text, message in (
                ('  on "my"\n    delay.mix = 0% -> 50%\n', "Line 9: delay.mix = 0% -> 50%, -> works with volume, filter.low"),
                ('  filter.high = 4kHz -> 500Hz\n', "Line 8: .* needs words to move over"),
                ('  at "my"\n    drive = 0dB -> 6dB\n', "Line 9: .* needs words to move over"),
                ('  on "my"\n    drive = 0dB -> 3dB -> 6dB\n', "Line 9: .* expected one start and one end"),
                ('  on "my"\n    drive = 0dB -> 60dB\n', "Line 9: .* expected 0dB to 24dB"),
                ('  filter.high = 4\n', "Line 8: .* expected 20Hz to 20kHz"),
                ('  filter.low = 30kHz\n', "Line 8: .* expected 20Hz to 20kHz")):
            with self.subTest(text), self.assertRaisesRegex(ValueError, message):
                self.compile(DRY + text)


class DriveDouble(EffectRecording):
    def test_drive_breaks_up_a_quiet_mic_like_a_loud_one(self):
        t = np.arange(SECONDS*RATE)/RATE
        colour = []
        for size in (.5, .005):
            mic = (size*np.sin(2*np.pi*hz(60)*t)).astype("f4")
            self.open(DRY)
            self.turn(drive=12)
            # It forgets a loud singer over a few seconds.
            out = self.play(mic, 1, 12)[0]
            harmonics = [amplitude(out, 60+12*np.log2(k), 10, 11.9)/size for k in (1, 2, 3, 5)]
            colour.append(harmonics)
            # An odd shape: a third and a fifth, and no second.
            self.assertGreater(harmonics[2]/harmonics[0], .1)
            self.assertLess(harmonics[1]/harmonics[0], .002)
        np.testing.assert_allclose(colour[0], colour[1], atol=.002)

    def test_drive_narrows_the_range_and_keeps_the_level(self):
        self.open(DRY)
        t = np.arange(SECONDS*RATE)/RATE
        # Loud and quiet syllables of a buzzy voice.
        voice = (sum(np.sin(2*np.pi*150*k*t)/k for k in range(1, 40))*np.where(t % .5 < .25, .1, .025)).astype("f4")
        def range_and_level(out):
            loud, quiet = (level(out[0], 2+a, 2+a+.15) for a in (.05, .3))
            return 20*np.log10(loud/quiet), 20*np.log10(level(out[0], 2, 4))
        dry = range_and_level(self.play(voice, 1, 5))
        self.turn(drive=12)
        driven = range_and_level(self.play(voice, 1, 5))
        self.assertAlmostEqual(dry[0], 12, delta=.1)
        self.assertLess(driven[0], 9)
        self.assertAlmostEqual(driven[1], dry[1], delta=4)

    def test_a_double_is_two_late_detuned_copies(self):
        click = np.zeros(SECONDS*RATE, "f4")
        click[2*RATE] = .5
        self.open(DRY + "  double = 45%\n")
        left, right = self.play(click, 1.9, .2)[:, round(.1*RATE):]
        # One copy each side.
        for side, late in ((left, .015), (right, .026)):
            self.assertAlmostEqual((abs(side[1:]).argmax()+1)/RATE, late, delta=.0007)
            # The copy falls between two samples, so add up what the click became.
            self.assertAlmostEqual(side[1:].sum(), .5*.45**.75, delta=.005)
        t = np.arange(SECONDS*RATE)/RATE
        tone = (.2*np.sin(2*np.pi*1000*t)).astype("f4")
        out = self.play(tone, 1, 3)
        for side, cents in ((out[0], -8), (out[1], 8)):
            wet = (side - (1-.45**1.5)**.5*tone[RATE:4*RATE])[RATE//2:3*RATE//2]
            spectrum = abs(np.fft.rfft(wet*np.hanning(RATE), 8*RATE))
            peak = spectrum.argmax()/8
            self.assertAlmostEqual(1200*np.log2(peak/1000), cents, delta=1)

    def test_a_double_at_45_percent_puts_the_sides_7_db_under_the_middle(self):
        for voice in ("dry", "pitch"):
            with self.subTest(voice):
                self.open(DRY.replace("voice = dry", f"voice = {voice}") + "  double = 45%\n")
                left, right = self.play(sung(), 1, 6)
                ratio = 20*np.log10((left-right).std()/(left+right).std())
                self.assertAlmostEqual(ratio, -7.5, delta=1.5)

    def test_a_full_double_is_two_takes_with_nothing_in_the_middle(self):
        mic = noise()
        dry = self.hear("", mic, 1, 6)[:, 2*RATE:]
        for amount in (45, 80, 100):
            self.open(DRY + f"  double = {amount}%\n")
            out = self.play(mic, 1, 6)[:, RATE:]
            for side in out:
                self.assertAlmostEqual(20*np.log10(side.std()/dry.std()), 0, delta=1, msg=amount)
        self.assertLess(abs(np.corrcoef(*out)[0, 1]), .02)
        # Neither side has any of the voice as it was sung.
        self.assertLess(abs(np.corrcoef(out[0], mic[2*RATE:7*RATE])[0, 1]), .02)

    def test_a_held_note_goes_into_a_full_double_and_out_without_a_hole(self):
        t = np.arange(SECONDS*RATE)/RATE
        out = self.hear('  on "my"\n    double = 100%\n', (.3*np.sin(2*np.pi*220*t)).astype("f4"), 1, 4)
        for edge in (2.45, 2.95):
            for side in out:
                near = [level(side, edge+k*.01, edge+(k+1)*.01) for k in range(-2, 12)]
                self.assertGreater(min(near), .06, near)
                self.assertLess(max(near), .33, near)

    def test_the_copies_of_a_word_come_out_after_it(self):
        out = self.hear('  on "my"\n    double = 60%\n', sung(), 1, 4)
        side = (out[1]-out[0])/2
        self.assertEqual(abs(side[:round(2.45*RATE)]).max(), 0)
        self.assertGreater(level(side, 2.6, 2.9), .02)
        # The word ends at 2.9 s and the right copy 25 to 30 ms later.
        self.assertGreater(level(side, 2.9, 2.915), .02)
        self.assertEqual(abs(side[round(3.02*RATE):]).max(), 0)


class FlangeTone(EffectRecording):
    def swing(self, bars):
        """Check a flange's delay against the recording's bar lines."""
        out = self.play(noise(), 4, 11)[0]
        def delay(at):
            """The strongest echo within 4 ms, from a 60 ms window."""
            block = out[round((at-4-.03)*RATE):round((at-4+.03)*RATE)]
            spectrum = abs(np.fft.rfft(block*np.hanning(len(block)), 8192))**2
            lags = np.fft.irfft(np.log(spectrum+1e-9))[:round(.004*RATE)]
            return lags[14:].argmax()/RATE*1000 + 14/RATE*1000
        for bar, following in zip(bars, bars[1:]):
            for phase, expected in ((0, 2.6), (.25, 1.5), (.5, .4), (.75, 1.5)):
                self.assertAlmostEqual(delay(bar + phase*(following-bar)), expected, delta=.15, msg=(bar, phase))

    def test_a_flange_swings_once_a_bar_and_is_longest_on_the_bar_line(self):
        self.open(DRY + "  flange = 100%\n")
        self.swing([6, 8, 10])

    def test_a_flange_keeps_to_the_bar_lines_of_a_recording_that_slows_down(self):
        # At its original tempo the recording leaves the desk's steady count behind, by a third of a bar here.
        lines = [0., 2., 4., 6., 8., 10.3, 12.6, 14.9]
        self.extract(downbeats=lines)
        self.review()
        self.open(DRY + "  tempo = original\n  flange = 100%\n")
        self.swing(lines[3:])

    def test_a_flange_can_stand_still_upside_down(self):
        self.open(DRY)
        plain = self.play(noise(), 1, 6)[0]
        self.turn(flange=-40, flange_time=1)
        out = self.play(noise(), 1, 6)[0]
        # An inverted copy 1 ms late leaves dips at 1, 2 and 3 kHz and lifts what is between them.
        response = [float(decibels(power(out, f, 1.02)/power(plain, f, 1.02))) for f in (1000, 1500, 2000, 2500, 3000)]
        low, high = (20*np.log10(x/1.16**.5) for x in (.6, 1.4))
        np.testing.assert_allclose(response, [low, high, low, high, low], atol=.5)
        self.compile(DRY + '  on "my"\n    flange = -40%\n    flange.time = 1ms\n')

    def test_the_tone_of_an_echo_and_the_same_colour_on_every_repeat(self):
        echo = '  on "my"\n    delay.time = 1/2\n    delay.feedback = 50%\n    delay.mix = 50%\n'
        mic = noise(2.5, 2.9, .1)
        plain, toned = (self.hear(echo + extra, mic, 1, 6)[0] for extra in ("", "    delay.tone = 2kHz\n"))
        np.testing.assert_allclose(plain[:round(3.4*RATE)], toned[:round(3.4*RATE)], atol=1e-9)
        for repeat in (1, 2, 3):
            span = slice(round((2.55+repeat)*RATE), round((2.85+repeat)*RATE))
            drop = [float(decibels(power(toned[span], f)/power(plain[span], f))) for f in (500, 2000, 4000, 6000)]
            np.testing.assert_allclose(drop, [0, -3, -12.6, -20], atol=1.5)

    def test_a_desk_echo_has_a_tone_too(self):
        echo = "  delay = on\n  delay.time = 1/2\n  delay.feedback = 0%\n  delay.mix = 100%\n"
        mic = noise(2.5, 2.9, .1)
        plain, toned = (self.hear(echo + extra, mic, 1, 4)[0] for extra in ("", "  delay.tone = 1kHz\n"))
        span = slice(round(3.55*RATE), round(3.85*RATE))
        self.assertAlmostEqual(float(decibels(power(toned[span], 4000)/power(plain[span], 4000))), -24, delta=2)

    def test_a_held_word_repeats_at_full_level_until_the_next_one_it_names(self):
        mic = noise(2.5, 2.9, .1) + sung([("never", 6., 6.4, 67)])
        out = self.hear('  on "my"\n    delay.time = 1/8\n    delay.mix = 50%\n    delay.hold = until "never"\n', mic, 1, 8)[0]
        dry = self.hear("", mic, 1, 8)[0]
        # "my" goes round every quarter second, and nothing is lost on the way: ten turns later it is the same sound.
        turn = lambda k: out[round((3.2+.25*k)*RATE):round((3.45+.25*k)*RATE)]
        self.assertGreater(turn(0).std(), .04)
        for k in (1, 5, 9):
            np.testing.assert_allclose(turn(k), turn(0), atol=1e-6)
        # The first one starts an eighth note after the word, at the written level.
        np.testing.assert_allclose(out[round(2.8*RATE):round(2.85*RATE)],
                                   (mic + .5*np.roll(mic, RATE//4))[round(2.8*RATE):round(2.85*RATE)], atol=1e-6)
        # It goes on up to "never", which stays dry.
        self.assertGreater(level(out, 5.9, 5.99), .04)
        np.testing.assert_allclose(out[round(6.006*RATE):], dry[round(6.006*RATE):], atol=1e-7)

    HOLD = '  on "name"\n    delay.time = 1/8\n    delay.mix = 50%\n    delay.hold = until "never"\n'

    def test_the_words_before_a_held_one_stay_in_its_loop(self):
        # "my" ends a tenth of a second before "name", so half of it is still on its way round.
        before = '  on "my"\n    delay.time = 1/8\n    delay.mix = 50%\n    delay.feedback = 30%\n'
        desk = "  delay = on\n  delay.time = 1/8\n  delay.mix = 50%\n  delay.feedback = 30%\n"
        dry = self.hear("", sung(), 1, 6)[0]
        for name, text in (("a word's echo", before), ("the desk's echo", desk)):
            wet = self.hear(text + self.HOLD, sung(), 1, 6)[0] - dry
            # The second time round it is the same, once the desk's echo has forgotten the end of the first.
            again = self.play(sung(), 1, 6)[0]
            np.testing.assert_allclose(again[2*RATE:], (wet + dry)[3*RATE:], atol=1e-3)
            # Both are in every turn at one level, and nothing sung after "name" gets in. The desk's echo
            # goes on with the later words, a semitone away.
            for pitch, floor in ((62, .02), (64, .05)):
                turns = [amplitude(wet, pitch, 3.5+.25*k, 3.75+.25*k) for k in range(10)]
                self.assertGreater(min(turns), floor, (name, pitch))
                self.assertLess(20*np.log10(max(turns)/min(turns)), .1 if text == before else 1, (name, pitch))
            if text == before:
                self.assertLess(amplitude(wet, 65, 4, 5), .002)
                self.assertEqual(abs(wet[round(6.006*RATE):]).max(), 0)
        # An echo of another length has its own line and fades as written.
        wet = self.hear(before.replace("1/8", "1/16") + self.HOLD, sung(), 1, 6)[0] - dry
        self.assertLess(amplitude(wet, 62, 5, 5.5), .003)

    def test_a_hold_takes_a_running_echo_over_without_a_click(self):
        # A held low note, and a hold twice as loud as the echo before it.
        tone = (.2*np.sin(2*np.pi*110*np.arange(SECONDS*RATE)/RATE)).astype("f4")
        before = '  on "my"\n    delay.time = 1/8\n    delay.mix = 30%\n    delay.pan = 50%\n'
        for text in (before, "  delay = on\n  delay.time = 1/8\n  delay.mix = 30%\n"):
            out = self.hear(text + self.HOLD, tone, 1, 4)
            span = slice(round(2.9*RATE), round(3.3*RATE))
            # The steepest a sum of the voice and its echoes gets by itself is well under this.
            self.assertLess(abs(np.diff(out[:, span])).max(), .02, text)

    def test_a_held_word_never_gets_stuck(self):
        mic, silence = sung(), np.zeros(SECONDS*RATE, "f4")
        quiet = lambda out, after=.02: self.assertEqual(abs(out[:, round(after*RATE):]).max(), 0)
        def hold():
            """Play up to 4.5 s, in the middle of the loop."""
            out = self.play(mic, 2, 2.5)
            self.assertGreater(level(out[0], 2.2, 2.45), .02)
        self.open(DRY + self.HOLD)
        # Seek into the middle of it, past its end and back to before the word.
        for at in (5, 12, 0):
            hold()
            quiet(self.play(silence, at, 1.5))
        # Stop, then play on from the same place, also while an example keeps the mic's strip at work.
        for example in (False, True):
            hold()
            self.desk.audio.call("transport", 0, 0)
            if example:
                pcm = np.zeros(RATE, "f4")
                self.desk.audio.call("sample", 1, pcm.ctypes.data_as(FP), len(pcm))
                self.assertTrue(self.desk.audio.call("hear", 3, 1))
            stopped = np.zeros((2, RATE//2), "f4")
            self.desk.audio.call("render", (FP*4)(), *(x.ctypes.data_as(FP) for x in stopped), stopped.shape[1])
            quiet(stopped)
            quiet(self.play(silence, 0, 1, seek=False), 0)
        # Another take, while this one is held.
        hold()
        self.open(DRY)
        quiet(self.play(silence, 0, 3, seek=False))
        # A loop of bars 1 and 2 ends at 4 s, before the word that would end the hold.
        self.open(DRY + "  repeat bars 1..2 forever\n" + self.HOLD)
        out = self.play(mic, 2, 4)
        self.assertGreater(level(out[0], 1.7, 1.95), .02)
        quiet(out[:, :round(3.9*RATE)], 2.02)

    def test_a_word_is_held_up_to_the_first_match_after_it(self):
        def ends(text):
            return [(round(e["time"], 2), round(e["values"]["delay_hold"], 2)) for e in self.compile(DRY + text)[0]["micCues"]
                    if "until" in e]
        self.assertEqual(ends('  on "my", "never"\n    delay.hold = until "say"\n'), [(2.45, 3.5), (5.75, 10.)])
        self.assertEqual(ends('  on every "say"\n    delay.hold = until "it"\n'), [(1.75, 10.5), (3.45, 10.5), (9.75, 10.5)])
        for text, message in (
                ('  on "it"\n    delay.hold = until "say"\n', 'Line 8: No match for until "say" after the held word'),
                ('  delay.hold = until "say"\n', "Line 8: .* needs a word to hold"),
                ('  on "my"\n    delay.hold = 2 bars\n', 'Line 9: .* expected until "word"'),
                ('  on "my"\n    delay.hold = until 4s\n', 'Line 9: .* expected until "word"')):
            with self.subTest(text), self.assertRaisesRegex(ValueError, message):
                self.compile(DRY + text)

    def test_an_echo_can_sit_on_one_side(self):
        mic = noise(2.5, 2.9, .1)
        echo = "delay.time = 1/2\n    delay.feedback = 40%\n    delay.mix = 50%\n"
        middle = self.hear('  on "my"\n    ' + echo, mic, 1, 5)
        for pan, gains in ((100, (0, 2**.5)), (-100, (2**.5, 0)), (50, (np.cos(np.pi/8)-np.sin(np.pi/8), np.cos(np.pi/8)+np.sin(np.pi/8)))):
            for text in ('  on "my"\n    ' + echo + f"    delay.pan = {pan}%\n",
                         "  delay = on\n  " + echo.replace("    ", "  ") + f"  delay.pan = {pan}%\n"):
                out = self.hear(text, mic, 1, 5)
                # The word stays in the middle.
                np.testing.assert_allclose(out[:, :round(3.4*RATE)], middle[:, :round(3.4*RATE)], atol=1e-6)
                for side, plain, gain in zip(out, middle, gains):
                    self.assertAlmostEqual(level(side, 3.5, 3.9)/level(plain, 3.5, 3.9), gain, delta=.01)
                    self.assertAlmostEqual(level(side, 4.5, 4.9)/level(plain, 4.5, 4.9), gain, delta=.01)

    def test_an_echo_can_lose_its_lows(self):
        echo = '  on "my"\n    delay.time = 1/2\n    delay.feedback = 50%\n    delay.mix = 50%\n'
        mic = noise(2.5, 2.9, .1)
        plain, thin = (self.hear(echo + extra, mic, 1, 5)[0] for extra in ("", "    delay.low_cut = 1kHz\n"))
        np.testing.assert_allclose(plain[:round(3.4*RATE)], thin[:round(3.4*RATE)], atol=1e-6)
        for repeat in (1, 2):
            span = slice(round((2.55+repeat)*RATE), round((2.85+repeat)*RATE))
            drop = [float(decibels(power(thin[span], f)/power(plain[span], f))) for f in (250, 500, 1000, 3000)]
            np.testing.assert_allclose(drop, [-24, -12.3, -3, 0], atol=1.5)

    def test_a_throw_repeats_the_treated_word(self):
        mic = noise(2.5, 2.9, .1)
        out = self.hear('  on "my"\n    filter.high = 500Hz\n    double = 50%\n    delay.time = 1/2\n    delay.mix = 50%\n',
                        mic, 1, 4)
        word, echo = (out[:, round(a*RATE):round((a+.25)*RATE)] for a in (2.6, 3.6))
        self.assertGreater(decibels(power(word[0], 250)/power(word[0], 2000)), 35)
        self.assertGreater(decibels(power(echo[0], 250)/power(echo[0], 2000)), 35)
        # The echo is as wide as the word.
        width = [20*np.log10((x[1]-x[0]).std()/(x[1]+x[0]).std()) for x in (word, echo)]
        self.assertAlmostEqual(*width, delta=1)


class Space(EffectRecording):
    def test_a_long_reverb_takes_its_written_time_and_fills_both_sides(self):
        mic = noise(1, 2, .1)
        for seconds in (1, 3.5):
            out = self.hear(f"  reverb = 65%\n  reverb.time = {seconds}s\n", mic, 1, 5)
            # 60 dB in the written time, in the middle of a voice.
            a, b = (sum(power(side[round(t*RATE):round((t+.3)*RATE)], 700, 1.4) for side in out) for t in (2.2, 2.7))
            self.assertAlmostEqual(float(decibels(a/b)), 30/seconds, delta=30/seconds*.2, msg=seconds)
            left, right = out[:, round(2.1*RATE):round(3*RATE)]
            self.assertLess(abs(np.corrcoef(left, right)[0, 1]), .15)
            self.assertAlmostEqual(20*np.log10(left.std()/right.std()), 0, delta=1.5)

    def test_the_same_amount_is_as_loud_in_both_rooms(self):
        # A buzzy voice in short phrases.
        t = np.arange(SECONDS*RATE)/RATE
        voice = (sum(np.sin(2*np.pi*150*k*t)/k for k in range(1, 40))*.05*(t % 1 < .6)*(t < 8)).astype("f4")
        dry = self.hear("", voice, 1, 14)
        short, long = (np.sqrt(np.mean((self.hear("  reverb = 40%\n" + time, voice, 1, 14)-dry)**2))
                       for time in ("", "  reverb.time = 3s\n"))
        self.assertAlmostEqual(20*np.log10(long/short), 0, delta=2.5)

    def test_either_room_can_keep_the_lows_out(self):
        mic = noise(1, 2, .1)
        dry = self.hear("", mic, 1, 4)
        for room in ("", "  reverb.time = 2s\n"):
            plain, thin = (self.hear("  reverb = 40%\n" + room + cut, mic, 1, 4)-dry for cut in ("", "  reverb.low_cut = 2kHz\n"))
            drop = [float(decibels(power(thin[0], f)/power(plain[0], f))) for f in (500, 1000, 2000, 6000)]
            np.testing.assert_allclose(drop, [-24, -12.3, -3, 0], atol=2, err_msg=room)
            # The voice itself keeps its lows.
            self.assertLess(np.abs(thin[:, :round(1.02*RATE)]).max(), 1e-6)

    def test_the_robots_room_from_stronger_is_a_haze_on_the_s_sounds(self):
        """On the record a line of haze follows each s for a fifth of a second, 30 to 36 dB under it at 8 to 13 kHz. It
        rings about .9 seconds, as loud at the sides as in the middle, and leaves the gaps below 4 kHz clean."""
        starts = range(1, 9)
        mic = sum(noise(t, t+.08, .1) for t in starts)
        out = self.hear('  reverb.preset = "Stronger robot"\n', mic, 1, 9)
        middle, sides = (out[0]+out[1])/2, (out[1]-out[0])/2
        def band(x, low, high, a, b):
            """The average level between a and b seconds after each s begins."""
            y = signal.sosfiltfilt(signal.butter(4, (low, high), "band", fs=RATE, output="sos"), x)
            return 10*np.log10(np.mean([y[round((t+a)*RATE):round((t+b)*RATE)]**2 for t in starts]))
        s = band(middle, 8000, 13000, .02, .06)
        times = np.arange(.12, .30, .02)
        haze = [band(sides, 8000, 13000, t, t+.02)-s for t in times]
        rings = -60/np.polyfit(times, haze, 1)[0]
        print(f"\nStronger robot room: haze {haze[0]:.0f} to {haze[-1]:.0f} dB, rings {rings:.2f} s")
        self.assertTrue(-36 < haze[0] < -28, haze)
        self.assertAlmostEqual(rings, .9, delta=.25)
        self.assertAlmostEqual(haze[0], band(middle, 8000, 13000, .12, .14)-s, delta=4)
        self.assertLess(band(sides, 250, 1000, .12, .16)-band(middle, 250, 1000, .02, .06), -45)

    def test_a_word_rings_in_the_hall_while_the_next_ones_stay_dry(self):
        dry = self.hear("", sung(), 1, 9)[0]
        out = self.hear('  on "my"\n    reverb = 50%\n    reverb.time = 3s\n', sung(), 1, 9)
        both, wet = out - dry, out[0] - dry
        self.assertEqual(abs(wet[:round(2.45*RATE)]).max(), 0)
        # Two seconds later only "my" is still ringing, and nothing of "name" or "say".
        ring = {pitch: amplitude(wet, pitch, 4.4, 5.4) for pitch in (62, 64, 65)}
        self.assertGreater(ring[62], 20*max(ring[64], ring[65]))
        # It falls 60 dB in the written time. One pitch wavers on the way, so fit a line through both sides.
        times = np.arange(3.1, 5.2, .5)
        fall = [10*np.log10(sum(amplitude(side, 62, t, t+.5)**2 for side in both)) for t in times]
        self.assertAlmostEqual(-np.polyfit(times, fall, 1)[0], 20, delta=5)
        # The short room is gone by then.
        short = self.hear('  on "my"\n    reverb = 50%\n', sung(), 1, 9)[0] - dry
        self.assertLess(amplitude(short, 62, 4.4, 5.4), ring[62]/20)

    def test_a_mic_has_a_place_and_takes_its_echo_along(self):
        mic = noise(2.5, 2.9, .1)
        echo = "  delay = on\n  delay.time = 1/2\n  delay.mix = 50%\n"
        middle = self.hear(echo, mic, 1, 5)
        for pan in (-100, -40, 60):
            out = self.hear(echo + f"  pan = {pan}%\n", mic, 1, 5)
            angle = pan/100*np.pi/4
            for side, plain, gain in zip(out, middle, (np.cos(angle)-np.sin(angle), np.cos(angle)+np.sin(angle))):
                for a in (2.55, 3.55):
                    self.assertAlmostEqual(level(side, a, a+.3)/level(plain, a, a+.3), gain, delta=.01)

    def test_a_mic_can_cross_the_room_over_a_word(self):
        steady = np.full(SECONDS*RATE, .1, "f4")
        left, right = self.hear('  on "my"\n    pan = -100% -> 100%\n', steady, 1, 4)
        for t, expected in ((2.58, -.5), (2.7, 0), (2.82, .5)):
            at = round(t*RATE)
            position = 4/np.pi*np.arctan2(right[at]-left[at], right[at]+left[at])
            self.assertAlmostEqual(position, expected, delta=.08)
        self.assertLess(abs(np.diff(left[round(2.4*RATE):round(3*RATE)])).max(), .0005)


del WordRecording, EffectRecording

if __name__ == "__main__":
    unittest.main()
