"""Render a scored neural phrase and measure the sounding notes of the comparison."""

import numpy as np
from scipy import signal

from song_voice_alignment import align_speech, speech_eq, speech_stages
from song_voice_render import RATE, render_voice


def render_phrase(voice, recipe, preset, *, takes=None):
    seconds = recipe["seconds"]
    t = np.arange(round(seconds * RATE)) / RATE
    if takes is None:
        _, _, words = speech_stages(voice, recipe["words"], RATE)
        dry = voice.perform(recipe["tail"])
        start = round(recipe["wordStart"] * RATE)
        dry[start : start + len(words)] += words
        pulse_mic = voice.perform(recipe["pulse"])
    else:
        dry, pulse_mic = takes
        if len(dry) != len(t) or len(pulse_mic) != len(t):
            raise ValueError("The lead and pulse need the complete song clock")
    sung = recipe.get("sungLead") if preset == "o-superman" else None
    if sung:
        from song_voice_regenerate import sing_pitch

        dry = align_speech(sing_pitch(dry, sung["pitchHz"]), RATE, sung["timeMap"])
        # Perform the dip and the voiced consonant in the independent microphone.
        # The live patch sees only the resulting samples and its written MIDI notes.
        low = signal.sosfiltfilt(signal.butter(4, 268, fs=RATE, output="sos"), dry)
        high = signal.sosfiltfilt(signal.butter(3, 2190, btype="highpass", fs=RATE, output="sos"), dry)
        controls = np.asarray(sung["micBandsDb"])
        dry = sum(band * 10**(np.interp(t, controls[:,0], db)/20)
                  for band, db in zip((low, dry-low-high, high), controls[:,1:].T)).astype("f4")
        lead = render_voice(dry, recipe["notes"], [(0, seconds, preset)], live_preset=preset)
    else:
        # The classic TAL keyboard patch uses the plug-in's original MIDI register.
        keys = [(a, b, key + recipe["carrierTranspose"]) for a, b, key in recipe["notes"]]
        shaped = speech_eq(dry, RATE, recipe["micEq"])
        lead = render_voice(shaped, keys, [(0, seconds, preset)])
        lead = np.stack([speech_eq(channel, RATE, recipe["leadEq"]) for channel in lead.T], axis=1)
        times, gains = np.asarray(recipe["leadLevel"]).T
        lead *= np.interp(t, times, gains)[:, None]

    loop = recipe["pulse"]
    pulse = render_voice(pulse_mic, [], [(0, seconds, loop["preset"])], bpm=loop["bpm"])
    offset = round(loop["offset"] * RATE)
    if not 0 <= offset < len(pulse):
        raise ValueError("Pulse offset outside phrase")
    pulse = np.pad(pulse, ((offset, 0), (0, 0)))[: len(dry)] * (sung["pulseGain"] if sung else loop["gain"])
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
    for check in recipe.get("glideChecks", []):
        start, end = check["window"]
        times = []
        for pcm in (reference, wet):
            a, b = round(start * RATE), round(end * RATE)
            freq, time, z = signal.stft(pcm[a:b], RATE, nperseg=2400, noverlap=2160,
                                        nfft=16384, boundary=None, padded=False)
            lo, hi = check["bandHz"]
            band = (freq >= lo) & (freq <= hi)
            track = freq[band][np.argmax(abs(z[band]), axis=0)]
            reached = np.flatnonzero(track >= check["crossingHz"])
            if not len(reached) or reached[0] == 0:
                raise ValueError(f"{check['label']} has no rising pitch crossing")
            times.append(start + time[reached[0]])
        difference = round(1000 * (times[1] - times[0]))
        if abs(difference) > check["toleranceMs"]:
            raise ValueError(f"{check['label']} bend differs by {difference} ms")
        attacks.append(dict(label=check["label"], referenceSeconds=round(times[0], 3),
                            deskSeconds=round(times[1], 3), differenceMs=difference))
    result = dict(pitches=pitches, attacks=attacks)
    if "minTimingCorrelation" in recipe:
        def envelopes(wave):
            hz, _, frames = signal.stft(wave, RATE, nperseg=960, noverlap=720)
            for lo, hi in [(100, 500), (500, 1600), (1600, 4000), (4000, 8500)]:
                level = np.sqrt(np.sum(abs(frames[(hz >= lo) & (hz < hi)]) ** 2, axis=0))
                yield np.log1p(9 * level / max(np.percentile(level, 90), 1e-8))

        bands = [np.corrcoef(a, b)[0, 1] for a, b in zip(envelopes(reference), envelopes(wet))]
        correlation = float(np.median(bands))
        if not np.isfinite(correlation) or correlation < recipe["minTimingCorrelation"]:
            raise ValueError(f"Phrase envelope timing differs on the shared clock ({correlation:.2f})")
        result["timingCorrelation"] = round(correlation, 3)
    return result
