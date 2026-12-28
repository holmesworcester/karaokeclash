"""The live talk box: on its own first, then as a voice on the desk's own mixer."""
import ctypes as C
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from scipy import signal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "linux-four"))
from audio import FP
from desk import TALK_BOX
from side_by_side import alone
from song_builder_desk import dips
from test_held_effects import HeldEffects

RATE = 48000
DIALS = dict(dip=25., gap=-6., hold=350., hiss=0., bright=0., smooth=1., wide=1., scoop=0.)
REST = -1.


def hz(note):
    return 440 * 2**((note-69)/12)


def sing(seconds, f0=118., level=.1, hisses=(), silences=()):
    """A buzzing throat through a mouth that moves from "ah" to "ee", twice a second, with s sounds on top."""
    n = round(seconds*RATE)
    t = np.arange(n)/RATE
    rng = np.random.default_rng(4)
    pitch = f0 * (1 + .012*np.sin(2*np.pi*4.7*t))
    phase = np.cumsum(pitch)/RATE
    move = .5 - .5*np.cos(2*np.pi*2*t)
    out = np.zeros(n)
    for h in range(1, 40):
        f = h*pitch
        mouth = sum(g/(1 + ((f-c)/w)**2) for c, w, g in
                    ((700-400*move, 90, 1.), (1150+1100*move, 120, .5), (2600+300*move, 160, .25)))
        out += mouth*np.sin(2*np.pi*h*phase)/h**.5
    out *= level/np.sqrt(np.mean(out**2))
    hiss = signal.sosfilt(signal.butter(4, 5000, "hp", fs=RATE, output="sos"), rng.standard_normal(n))
    for a, b in hisses:
        inside = np.clip(np.minimum(t-a, b-t)/.004, 0, 1)
        out = out*(1-inside) + inside*hiss*level*.7
    for a, b in silences:
        out *= 1 - np.clip(np.minimum(t-a, b-t)/.004, 0, 1)
    return (out + 1e-5*rng.standard_normal(n)).astype("f4")


def loud(x, a, b):
    """dB between two times."""
    x = x[round(a*RATE):round(b*RATE)]
    return 10*np.log10(np.mean(np.square(x, dtype="f8")) + 1e-12)


def tone(x, a, b, f):
    x = x[round(a*RATE):round(b*RATE)]
    w = np.hanning(len(x))
    return 20*np.log10(abs(np.sum(x*w*np.exp(-2j*np.pi*f*np.arange(len(x))/RATE)))/w.sum()*2 + 1e-9)


class TalkBox(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.work.cleanup)
        library = Path(cls.work.name) / "box.so"
        subprocess.run(["g++", "-O3", "-ffast-math", "-march=x86-64-v2", "-std=c++20", "-fPIC", "-shared",
                        str(ROOT / "tests/talk_box_bench.cpp"), "-o", str(library)], check=True)
        cls.box = C.CDLL(str(library)).talk_box
        cls.box.restype = None
        cls.box.argtypes = [FP]*4 + [C.c_uint]*2 + [C.c_double, FP, C.c_float, C.POINTER(C.c_double)]

    def play(self, mic, notes=46., block=128, room=-60., **dials):
        """notes: one number, or an array with a row of up to four for every sample."""
        n = len(mic)
        keys = np.full((n, 4), REST, "f4")
        notes = np.asarray(notes, "f4")
        if notes.ndim == 0:
            keys[:, 0] = notes
        else:
            notes = notes.reshape(n, -1)
            keys[:, :notes.shape[1]] = notes
        mid, side = np.zeros((2, n), "f4")
        dial = np.array(list({**DIALS, **dials}.values()), "f4")
        load = (C.c_double*2)()
        self.box(*(x.ctypes.data_as(FP) for x in (np.ascontiguousarray(mic, "f4"), keys, mid, side)),
                 n, block, RATE, dial.ctypes.data_as(FP), room, load)
        self.load = tuple(load)
        self.assertTrue(np.isfinite(mid).all() and np.isfinite(side).all())
        return mid, side

    def test_what_it_plays_never_depends_on_what_comes_next(self):
        mic = sing(2, hisses=[(.9, 1.)])
        other = mic.copy()
        cut = round(1.2*RATE)
        other[cut:] = sing(2, f0=205, level=.3)[cut:]
        for a, b in zip(self.play(mic), self.play(other)):
            np.testing.assert_array_equal(a[:cut], b[:cut])
            self.assertGreater(np.abs(a[cut:]-b[cut:]).max(), .001)

    def test_it_speaks_within_a_few_hundredths_of_a_second(self):
        mic = sing(2, silences=[(0, 1)])
        mid, _ = self.play(mic)
        self.assertLess(loud(mid, .5, 1.), -90)
        self.assertGreater(loud(mid, 1.03, 1.06), loud(mid, 1.5, 1.9) - 6)

    def test_the_block_size_changes_nothing(self):
        mic = sing(1, hisses=[(.5, .6)])
        want = self.play(mic, block=128)
        for block in (31, 64, 480, 4096):
            for a, b in zip(want, self.play(mic, block=block)):
                np.testing.assert_allclose(a, b, atol=2e-6)

    def test_a_quiet_and_a_loud_singer_give_the_same_robot(self):
        levels = [loud(self.play(sing(3, level=level))[0], 1, 3) for level in (.02, .08, .3)]
        self.assertLess(max(levels)-min(levels), 1.)
        deep, high = (loud(self.play(sing(3, f0=f0))[0], 1, 3) for f0 in (90, 240))
        self.assertLess(abs(deep-high), 2.5)

    @staticmethod
    def mouth(x):
        """The shape of the sound over time: 14 wide bands, each against its own average."""
        f, _, z = signal.stft(x, RATE, nperseg=1536, noverlap=1056, boundary=None)
        edges = np.geomspace(300, 4000, 16)
        bands = np.array([np.interp(f, e, (0, 1, 0)) for e in zip(edges, edges[1:], edges[2:])])
        shape = 10*np.log10(bands @ np.abs(z)**2 + 1e-10).T
        shape -= shape.mean(1, keepdims=True)
        return shape - shape.mean(0)

    def test_the_mouth_keeps_moving_when_a_singer_sinks_to_the_level_of_the_room(self):
        follows = {}
        for over in (30, 0):
            # A clear first word, then the rest of the line, on a mic the desk has turned up.
            mic = sing(4, level=10**((over-38)/20))
            mic[:RATE] *= 10**(max(0, 10-over)/20)
            a, b = (self.mouth(x[RATE:]) for x in (mic[:-480], self.play(mic, room=-38.)[0][480:]))
            follows[over] = np.sum(a*b)/np.sqrt(np.sum(a*a)*np.sum(b*b))
        print("\ntalk box: follows a clear voice", *(f"{v:.2f}" for v in follows.values()), "a quiet one")
        self.assertGreater(follows[30], .75)
        self.assertGreater(follows[0], follows[30]-.1)

    def test_low_notes_hum_instead_of_crackling(self):
        """A plain buzz gives the ear one click for each cycle of a low note."""
        def crackle(note, **dials):
            y = self.play(sing(3), note, **dials)[0][RATE:]
            band = signal.sosfiltfilt(signal.butter(3, (1500, 5000), "band", fs=RATE, output="sos"), y)
            loudness = np.convolve(np.abs(signal.hilbert(band)), np.ones(96)/96, "same")
            return np.std(loudness)/np.mean(loudness)
        found = {note: (crackle(note), crackle(note, smooth=0.)) for note in (27, 39, 51)}
        print("\ntalk box: crackle, and as a plain buzz", {n: tuple(round(float(v), 2) for v in f) for n, f in found.items()})
        for note, (smooth, plain) in found.items():
            self.assertLess(smooth, .44, note)
            self.assertLess(smooth, plain, note)

    def test_a_raspy_singer_gets_a_clean_robot(self):
        """Grit is sound between a held note's overtones, in dB against the overtones."""
        def grit(x, note):
            power = np.abs(np.fft.rfft(x*np.hanning(len(x))))**2
            f = np.fft.rfftfreq(len(x), 1/RATE)
            off = np.abs((f/hz(note) + .5) % 1 - .5)*hz(note)
            band = (f > 400) & (f < 4000)
            return 10*np.log10(power[band & (off > 25)].sum()/power[band & (off < 15)].sum())
        def rasp(seconds, uneven):
            """Throat pulses about 90 a second through a steady mouth, each a little early or late, strong or weak."""
            rng = np.random.default_rng(4)
            x, at = np.zeros(seconds*RATE), 0.
            while at < len(x) - 1:
                x[int(at)] = 1 + uneven*rng.uniform(-.8, .8)
                at += RATE/90*(1 + uneven*rng.uniform(-.12, .12))
            for centre, width in ((600, 90), (1100, 110), (2500, 170)):
                r = np.exp(-np.pi*width/RATE)
                x = x + 4*signal.lfilter([1-r], [1, -2*r*np.cos(2*np.pi*centre/RATE), r*r], x)
            return (x*.1/np.sqrt(np.mean(x**2))).astype("f4")
        found = [np.median([grit(robot[i:i+RATE//4], 46.08) for i in range(RATE, 4*RATE-RATE//4, RATE//8)])
                 for robot in (self.play(rasp(4, uneven), wide=0.)[0] for uneven in (0, 1))]
        print("\ntalk box: grit from a clean voice and a raspy one", *(f"{v:.1f} dB" for v in found))
        self.assertLess(found[1], -18)

    def test_a_held_note_has_breath_between_its_overtones(self):
        """The record's robot does, 20 to 24 dB under the overtones and more at the top. Without it ours sounded dry
        and close. It is part of the voice, so it stops when the singer does, where a reverb would ring."""
        mic = sing(4, silences=[(3, 4)])
        mid, _ = self.play(mic, 56.)
        x = mid[RATE:round(2.9*RATE)]
        power = np.mean([np.abs(np.fft.rfft(x[i:i+RATE//5]*np.blackman(RATE//5)))**2 for i in range(0, len(x)-RATE//5, RATE//10)], 0)
        f = np.arange(len(power))*5
        off = np.abs((f/hz(56.08) + .5) % 1 - .5)
        def between(low, high):
            band = (f > low) & (f < high)
            return 10*np.log10(power[band & (off > .4)].mean()/power[band & (off < .16)].mean())
        found = between(500, 2000), between(6000, 8500)
        print("\ntalk box: breath against the overtones", *(f"{v:.1f} dB" for v in found))
        self.assertTrue(-29 < found[0] < -17, found)
        self.assertTrue(-22 < found[1] < -8, found)
        # It swells once a cycle. A steady hiss is heard as a second sound on top of the voice.
        f = np.fft.rfftfreq(len(x), 1/RATE)
        rest = np.fft.rfft(x)
        rest[(np.abs((f/hz(56.08) + .5) % 1 - .5)*hz(56.08) < 22) | (f < 1000) | (f > 8000)] = 0
        swell = np.abs(signal.hilbert(np.fft.irfft(rest, len(x))))**2
        def beat(rate):
            return abs(np.sum(swell*np.hanning(len(x))*np.exp(-2j*np.pi*rate*np.arange(len(x))/RATE)))/np.sum(swell*np.hanning(len(x)))
        pulse = beat(hz(56.08)), max(beat(hz(56.08)*r) for r in (.62, .7, .78, 1.25, 1.33, 1.41))
        print(f"talk box: the breath swells {pulse[0]:.2f} with the note, {pulse[1]:.2f} by chance")
        self.assertGreater(pulse[0], 2*pulse[1])
        self.assertLess(loud(mid, 3.5, 3.9), -80)

    def test_a_leap_down_two_octaves_does_not_pop(self):
        notes = np.full(4*RATE, 54., "f4")
        notes[2*RATE:] = 27
        mid = np.abs(self.play(sing(4), notes)[0])
        before, leap, after = (mid[round(a*RATE):round(b*RATE)].max() for a, b in ((1, 2), (2, 2.15), (2.5, 4)))
        self.assertLess(leap, 1.25*max(before, after))

    def test_the_music_in_an_empty_mic_stays_far_under_a_singer(self):
        t = np.arange(4*RATE)/RATE
        music = sum(np.sin(2*np.pi*hz(n)*t)/3 for n in (45, 57, 64))
        music += np.random.default_rng(2).standard_normal(len(t)) * np.exp(-(t % .29)/.03)
        music *= 10**(-43/20)/np.sqrt(np.mean(music**2))
        mid, _ = self.play(music.astype("f4"), room=-38.)
        self.assertLess(loud(mid, 1, 4), loud(self.play(sing(4))[0], 1, 4)-15)

    def test_the_level_holds_steady_while_somebody_sings(self):
        mid, _ = self.play(sing(4))
        steps = [loud(mid, a, a+.03) for a in np.arange(1, 3.9, .03)]
        self.assertGreater(min(steps), np.median(steps)-7, "a hole in the robot")
        self.assertLess(max(steps), np.median(steps)+5)

    def test_it_sings_the_songs_note_and_not_the_singers(self):
        mid, _ = self.play(sing(3, f0=118), 50.08 - .08, wide=0)
        note, own = hz(50.08), 118.
        self.assertGreater(max(tone(mid, 1, 3, note*k) for k in (2, 3, 4)),
                           max(tone(mid, 1, 3, own*k) for k in (2, 3, 4)) + 25)

    def test_it_plays_four_notes_at_once(self):
        chord = (58., 46., 51., 54.)
        mic = sing(3)
        mid, _ = self.play(mic, np.tile(chord, (len(mic), 1)), wide=0)
        floor = np.median([tone(mid, 1, 3, f) for f in np.arange(105, 480, 3.7)])
        for note in chord:
            self.assertGreater(tone(mid, 1, 3, 2*hz(note+.08)), floor+15, note)
        self.assertLess(abs(loud(mid, 1, 3)-loud(self.play(mic)[0], 1, 3)), 4)

    def test_a_short_rest_in_the_notes_dips_and_comes_straight_back(self):
        mic = sing(3)
        t = np.arange(len(mic))/RATE
        notes = np.where((t >= 2) & (t < 2.03), REST, 46)
        with_dip, without = self.play(mic, notes)[0], self.play(mic)[0]
        usual = loud(without, 1.98, 2.02)
        self.assertLess(min(loud(with_dip, a, a+.006) for a in np.arange(2, 2.05, .003)), usual-14)
        self.assertGreater(loud(with_dip, 2.07, 2.12), loud(without, 2.07, 2.12)-1.5)
        self.assertLess(abs(loud(with_dip, 1.9, 1.99)-loud(without, 1.9, 1.99)), .1)

    def test_a_breath_between_words_is_a_wait_and_a_long_one_is_silence(self):
        mic = sing(4, silences=[(1.5, 1.62), (2.5, 3.4)])
        mid, _ = self.play(mic)
        self.assertGreater(loud(mid, 1.55, 1.6), loud(mid, 1.2, 1.45)-12)
        self.assertLess(loud(mid, 3.1, 3.35), -80)

    def test_an_s_is_heard_and_its_dial_works(self):
        mic = sing(3, hisses=[(2, 2.15)])
        high = signal.butter(4, 5000, "hp", fs=RATE, output="sos")
        plain, softer = (signal.sosfilt(high, self.play(mic, hiss=db)[0]) for db in (0, -10))
        self.assertGreater(loud(plain, 2.03, 2.12), loud(plain, 1.5, 1.9)+10)
        self.assertAlmostEqual(loud(plain, 2.03, 2.12)-loud(softer, 2.03, 2.12), 10, delta=2)

    def test_the_note_makes_way_for_a_consonant(self):
        """A note that buzzes on under an s blurs the word. The record drops it 6 to 14 dB, more for a louder s."""
        mic = sing(3.5, hisses=[(1.5, 1.6), (2.5, 2.6)])
        mic[round(2.5*RATE):round(2.6*RATE)] *= .12
        note = signal.butter(4, (200, 900), "band", fs=RATE, output="sos")
        held, broken = (signal.sosfiltfilt(note, self.play(x)[0]) for x in (sing(3.5), mic))
        drop = lambda a, b: loud(held, a, b) - loud(broken, a, b)
        loudly, softly = drop(1.55, 1.59), drop(2.55, 2.59)
        after = [drop(a, a+.03) for s in (1.6, 2.6) for a in (s+.04, s+.07, s+.12)]
        print(f"\ntalk box: the note drops {loudly:.1f} dB under a loud s, {softly:.1f} dB under a soft one,",
              "then", *(f"{v:.1f}" for v in after))
        self.assertGreater(loudly, 10)
        self.assertLess(loudly, 20)
        self.assertGreater(softly, 2)
        self.assertLess(softly, loudly-1)
        self.assertLess(max(after), 3, "the vowel comes straight back")

    def test_the_low_end_does_not_cover_the_words(self):
        """A robot heavy below 200 Hz sounds dull next to the record, however much treble it has."""
        def under(note):
            y = self.play(sing(3), note)[0][RATE:]
            low, words = (signal.sosfiltfilt(signal.butter(4, b, "band", fs=RATE, output="sos"), y) for b in ((90, 200), (400, 3500)))
            return loud(low, 0, 2) - loud(words, 0, 2)
        found = [under(n) for n in (46, 49, 51)]
        print("\ntalk box: the lowest overtone against the words", *(f"{v:.1f} dB" for v in found))
        self.assertLess(np.mean(found), -13)

    def test_a_scoop_starts_the_word_low_and_ends_on_the_note(self):
        mic = sing(3)
        t = np.arange(len(mic))/RATE
        notes = np.where((t >= 1.5) & (t < 1.53), REST, 58)
        mid, _ = self.play(mic, notes, wide=0, scoop=-2)
        third = [3*hz(n + .08) for n in (56, 58)]
        early, late = ([tone(mid, a, b, f) for f in third] for a, b in ((1.525, 1.585), (1.7, 1.8)))
        self.assertGreater(early[0], early[1]+3)
        self.assertGreater(late[1], late[0]+20)

    @alone
    def test_it_is_light_enough_for_four_mics(self):
        mic = sing(4)
        average = min((self.play(mic, np.tile((58., 46., 51., 54.), (len(mic), 1))), self.load[0])[1] for _ in range(3))
        print(f"\ntalk box: {100*average:.1f}% of a core for four notes")
        self.assertLess(average, .22)


class OnTheDesk(HeldEffects):
    """The same voice behind the desk's mixer, on a part's own notes."""

    def voiced(self, load=None, mic=None, seconds=1, **options):
        def score(audio):
            for a, b, note in ((.0, .488, 46), (.5, .988, 48)):
                audio.call("note", b"robot", a, b, note)
            audio.call("score", b"robot", 1, None, 0)
            if load:
                load(audio)
            return b"robot"
        return self.render(TALK_BOX, load_score=score, input_signal=mic or (lambda t: sing(1.5)[:len(t)]),
                           stereo=True, backing_seconds=seconds, **options)

    def test_the_part_sets_the_note_and_the_singer_the_words(self):
        left, right = self.voiced()
        mid = (left+right)/2
        for a, b, on, off in ((.2, .46, 46, 48), (.7, .96, 48, 46)):
            self.assertGreater(tone(mid, a, b, 3*hz(on+.08)), tone(mid, a, b, 3*hz(off+.08))+6)
        self.assertGreater(np.abs(left-right).max(), .003, "the second voice should be wide")
        # The 12 ms between two written syllables is no hole.
        self.assertGreater(loud(mid, .485, .515), loud(mid, .3, .45)-6)

    def test_words_that_start_with_a_consonant_dip(self):
        def cut(audio):
            times = np.array([.7])
            audio.call("score_dips", b"robot", times.ctypes.data_as(C.POINTER(C.c_double)), 1)
        plain, dipped = (np.add(*self.voiced(load=f))/2 for f in (None, cut))
        at = min(np.arange(.69, .76, .003), key=lambda a: loud(dipped, a, a+.006))
        self.assertLess(loud(dipped, at, at+.006), loud(plain, at, at+.006)-15)
        np.testing.assert_array_equal(plain[:round(.69*RATE)], dipped[:round(.69*RATE)])
        self.assertLess(abs(loud(plain, .8, .95)-loud(dipped, .8, .95)), 1)

    def test_talking_in_a_long_rest_stays_out(self):
        def score(audio):
            audio.call("note", b"late", 0., .4, 46)
            audio.call("note", b"late", 2.4, 2.8, 46)
            audio.call("score", b"late", 3, None, 0)
            return b"late"
        out = self.render(TALK_BOX, load_score=score, stereo=True, backing_seconds=3,
                          input_signal=lambda t: sing(1.5, hisses=[(.9, 1.1)])[:len(t)])
        mid = np.add(*out)/2
        self.assertGreater(loud(mid, .2, .38), -45)
        self.assertLess(loud(mid, .85, 1.4), -80)

    def test_only_words_that_start_with_a_consonant_are_marked(self):
        words = [dict(text=w, start=i) for i, w in enumerate(
            ("Work", "it", "harder,", "“make", "over", "hour", "'bout", "you", "honest", "Do", "24"))]
        self.assertEqual(dips(words), [2, 3, 6, 9])


# Only this file's own cases: the inherited ones run in test_held_effects.
for name in [n for n in dir(HeldEffects) if n.startswith("test_")]:
    setattr(OnTheDesk, name, None)
del HeldEffects

if __name__ == "__main__":
    unittest.main()
