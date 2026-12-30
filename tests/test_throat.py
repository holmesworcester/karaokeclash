"""Throat length, measured at the desk's output: the resonances move and the note stays."""
import unittest

import numpy as np
from scipy import signal

from performance_controls import MIC_EFFECTS
from test_word_effects import DRY, RATE, SECONDS, WordRecording

NOTE = 110.  # Hz
FORMANT = 900.


def vowel():
    """A pulse train through one resonance, so the formant is easy to find."""
    pulses = np.zeros(SECONDS*RATE)
    pulses[(np.arange(0, SECONDS*NOTE)/NOTE*RATE).astype(int)] = 1.
    r = np.exp(-np.pi*160/RATE)
    pcm = signal.lfilter([1], [1, -2*r*np.cos(2*np.pi*FORMANT/RATE), r*r], pulses)
    return (pcm*.2/np.abs(pcm).max()).astype("f4")


def resonance(pcm):
    """Where the envelope through the harmonics peaks."""
    spectrum = np.abs(np.fft.rfft(pcm*np.hanning(len(pcm)), 1 << 18))
    bins = np.fft.rfftfreq(1 << 18, 1/RATE)
    at = NOTE*np.arange(3, 20)
    peaks = [spectrum[(bins > f-8) & (bins < f+8)].max() for f in at]
    top = int(np.argmax(peaks))
    a, b, c = np.log(peaks[top-1:top+2])
    return at[top] + NOTE*.5*(a-c)/(a-2*b+c)


def note(pcm):
    x = pcm - pcm.mean()
    found = signal.correlate(x, x, "full", "fft")[len(x)-1:]
    lo, hi = int(RATE/400), int(RATE/60)
    return RATE/(lo + int(np.argmax(found[lo:hi])))


class Throat(WordRecording):
    def turn(self, throat):
        for key, *_, rest, _ in MIC_EFFECTS:
            self.desk.set_lane_control(3, key, throat if key == "throat" else rest)

    def settled(self, semitones):
        self.turn(throat=semitones)
        return self.play(vowel(), 1, 6)[0, 2*RATE:5*RATE]

    def test_longer_is_lower_and_shorter_is_higher_on_the_same_note(self):
        self.open(DRY)
        plain = self.settled(0)
        self.assertAlmostEqual(resonance(plain), FORMANT, delta=60)
        for semitones in (5, -5):
            heard = self.settled(semitones)
            self.assertAlmostEqual(resonance(heard)/resonance(plain), 2**(-semitones/12), delta=.08)
            self.assertAlmostEqual(note(heard), NOTE, delta=1)
            self.assertLess(abs(20*np.log10(np.std(heard)/np.std(plain))), 1.5)

    def test_a_word_can_change_it(self):
        take, _ = self.compile(DRY + '  on "say"\n    throat = -4st\n')
        self.assertIn(-4, [e["values"].get("throat") for e in take["micCues"]])


del WordRecording  # Its own tests run from their own module.

if __name__ == "__main__":
    unittest.main()
