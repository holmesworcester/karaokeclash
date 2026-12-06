"""Render a scored neural phrase and measure the sounding notes of the comparison."""

import numpy as np
from scipy import signal

from song_voice_alignment import speech_eq, speech_stages
from song_voice_render import RATE, render_voice


def render_phrase(voice, recipe, preset):
    seconds = recipe["seconds"]
    t = np.arange(round(seconds * RATE)) / RATE
    _, _, words = speech_stages(voice, recipe["words"], RATE)
    dry = voice.perform(recipe["tail"])
    start = round(recipe["wordStart"] * RATE)
    dry[start : start + len(words)] += words
    # TAL's oscillator mix has an audible lower octave. The score is in sounding pitch.
    keys = [(a, b, key + recipe["carrierTranspose"]) for a, b, key in recipe["notes"]]
    shaped = speech_eq(dry, RATE, recipe["micEq"])
    lead = render_voice(shaped, keys, [(0, seconds, preset)])
    lead = np.stack([speech_eq(channel, RATE, recipe["leadEq"]) for channel in lead.T], axis=1)
    times, gains = np.asarray(recipe["leadLevel"]).T
    lead *= np.interp(t, times, gains)[:, None]

    loop = recipe["pulse"]
    pulse = render_voice(voice.perform(loop), [], [(0, seconds, loop["preset"])], bpm=loop["bpm"])
    offset = round(loop["offset"] * RATE)
    if not 0 <= offset < len(pulse):
        raise ValueError("Pulse offset outside phrase")
    pulse = np.pad(pulse, ((offset, 0), (0, 0)))[: len(dry)] * loop["gain"]
    return dry, lead + pulse, lead, pulse


def _spectrum(pcm, bounds):
    start, end = np.rint(np.asarray(bounds) * RATE).astype(int)
    if not 0 <= start < end <= len(pcm) or end - start < RATE // 12:
        raise ValueError("Need at least 84 ms of recorded audio for each note")
    width = min(end - start, RATE // 6)
    return signal.welch(pcm[start:end], RATE, nperseg=width, noverlap=3 * width // 4, nfft=65536)


def _pitch(pcm, check):
    hz, power = _spectrum(pcm, check["window"])
    target = 440 * 2 ** ((check["midi"] - 69) / 12)

    def peak(pitch, semitones=2):
        # Search two semitones either side, so a neighboring key can win.
        lo, hi = np.searchsorted(hz, pitch * 2 ** (np.array([-semitones, semitones]) / 12))
        i = lo + int(np.argmax(power[lo : hi + 1]))
        left, mid, right = np.log(np.maximum(power[i - 1 : i + 2], 1e-30))
        bend = left - 2 * mid + right
        fraction = np.clip(0.5 * (left - right) / bend, -0.5, 0.5) if bend < 0 else 0
        return hz[i] + fraction * hz[1], power[i]

    frequency, strength = peak(target)
    loudest = np.max(power[(hz >= 70) & (hz <= 2000)])
    if loudest <= 1e-14 or strength < loudest * 10 ** (check["floorDb"] / 10):
        raise ValueError(f"{check['label']} is missing from the audio")
    if "maxLowerOctaveDb" in check:
        _, lower = peak(target / 2, 0.5)
        if lower > strength * 10 ** (check["maxLowerOctaveDb"] / 10):
            raise ValueError(f"{check['label']} has a strong extra lower octave")
    if abs(1200 * np.log2(frequency / target)) > check["cents"]:
        raise ValueError(f"{check['label']} sounds at {frequency:.1f} Hz")
    return frequency


def measure_phrase(reference, wet, recipe):
    pitches, attacks = [], []
    for check in recipe["pitchChecks"]:
        a, b = [_pitch(pcm, check) for pcm in (reference, wet)]
        cents = 1200 * np.log2(b / a)
        if abs(cents) > check["cents"]:
            raise ValueError(f"{check['label']} differs by {cents:.0f} cents")
        pitches.append(dict(label=check["label"], referenceHz=round(a, 1), deskHz=round(b, 1)))
    for check in recipe["attackChecks"]:
        # First quarter-amplitude crossing in the fundamental's band on the same clock.
        hz = check["bandHz"]
        sos = signal.butter(3, [hz * 0.93, hz * 1.07], fs=RATE, btype="bandpass", output="sos")
        a, b = np.rint(np.asarray(check["window"]) * RATE).astype(int)
        times = []
        for pcm in (reference, wet):
            band = signal.sosfiltfilt(sos, pcm)
            width = RATE // 50
            rms2 = signal.convolve(band * band, np.ones(width) / width, mode="same")[a:b]
            if not len(rms2) or rms2.max() < 1e-12 or rms2[0] >= 0.25**2 * rms2.max():
                raise ValueError(f"{check['label']} has no distinct attack in the window")
            times.append((a + np.flatnonzero(rms2 >= 0.25**2 * rms2.max())[0]) / RATE)
        difference = round(1000 * (times[1] - times[0]))
        if abs(difference) > check["toleranceMs"]:
            raise ValueError(f"{check['label']} attack differs by {difference} ms")
        attacks.append(dict(label=check["label"], referenceSeconds=round(times[0], 3),
                            deskSeconds=round(times[1], 3), differenceMs=difference))
    return dict(pitches=pitches, attacks=attacks)
