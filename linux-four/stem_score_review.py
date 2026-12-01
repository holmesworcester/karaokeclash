"""Offline second pass for reviewing pitched MIDI against isolated recording stems."""
import numpy as np
from scipy import ndimage


def pitch_strength(samples, rate, hop_ms=20):
    """Estimate fundamental amplitudes after accounting for louder notes' upper partials.

    The time axis stays on the recording clock. Compete within each stereo channel
    before combining evidence so an instrument on the other side can keep its octave.
    """
    samples = np.asarray(samples)
    if samples.ndim == 1:
        samples = samples[:, None]
    hop = round(rate * hop_ms / 1000)
    width = round(rate * .12)
    fft = 1 << (width * 3 - 1).bit_length()
    freq = 440 * 2 ** ((np.arange(128) - 69) / 12)
    bins = freq * fft / rate
    keys = np.flatnonzero((freq >= 53) & (freq < rate * .42))
    padded = np.pad(samples, ((width // 2, width), (0, 0)))
    windows = np.lib.stride_tricks.sliding_window_view(padded, width, axis=0)[::hop]
    frames = (len(samples) + hop - 1) // hop
    out = np.zeros((frames, 128), dtype='f4')
    taper = np.hanning(width)
    offsets = np.array([-.30, -.15, 0, .15, .30])
    peaks = np.rint(bins[keys, None] * 2 ** (offsets / 12)).astype(int)
    for first in range(0, frames, 128):
        batch = windows[first:min(first + 128, frames)]
        spectrum = abs(np.fft.rfft(batch * taper, fft)) * (2 / taper.sum())
        level = spectrum[..., peaks].max(axis=-1)
        # Interpolate the flanks outside the pitch region to discount broadband attacks.
        sides = [np.rint(bins[keys] * 2 ** (s / 12)).astype(int) for s in (-.80, .80)]
        floor = np.minimum(spectrum[..., sides[0]], spectrum[..., sides[1]])
        on_peak = level >= .95 * np.maximum(spectrum[..., sides[0]], spectrum[..., sides[1]])
        residual = np.maximum(level - floor, 0) * on_peak
        clean = residual.copy()
        for delta, ratio in ((12, .64), (19, .45), (24, .30), (28, .20), (31, .15)):
            # A partial is weak evidence by itself. A separate louder octave survives.
            clean[..., delta:] -= ratio * residual[..., :-delta]
        out[first:first+len(batch), keys] = np.maximum(clean, 0).max(axis=1)
    return out


def review_candidates(notes, strength, *, hop_ms=20, voices=3, relative=.15, minimum_ms=105):
    """Keep entire supported attacks, including repeated notes. Never write per-frame winner changes."""
    if not notes:
        return []
    frames = len(strength)
    peak = np.max(strength, axis=1)
    floor = max(.0006, .025 * np.percentile(peak, 94))
    candidates = []
    for start, end, key in notes:
        if end - start < minimum_ms:
            continue
        a = min(frames - 1, max(0, round((start + 15) / hop_ms)))
        b = min(frames, max(a+1, round((end - 12) / hop_ms)))
        amplitude = strength[a:b, key]
        ratio = amplitude / np.maximum(peak[a:b], floor)
        if np.mean((ratio >= relative) & (amplitude > floor)) < .54:
            continue
        candidates.append((float(np.median(ratio)), start, end, key))
    busy = np.zeros(frames+1, dtype=int)
    retained = []
    for _, start, end, key in sorted(candidates, reverse=True):
        a, b = max(0, round(start/hop_ms)), min(frames, max(round(start/hop_ms)+1, round(end/hop_ms)))
        if a < b and np.mean(busy[a:b] >= voices) < .28:
            busy[a:b] += 1
            retained.append([start, end, key])
    return sorted(retained)


def sung_melody(f0, rms, lyric_ranges, *, hop_ms=10):
    """Turn a solo F0 estimate into settled notes inside the singer's actual phrases."""
    t = np.arange(len(f0)) * hop_ms
    active = np.zeros(len(t), dtype=bool)
    for a, b in lyric_ranges:
        active |= (t >= a-65) & (t < b+85)
    voiced = (f0 > 0) & active & (rms > max(.0025, .033*np.percentile(rms, 95)))
    midi = 69 + 12 * np.log2(np.maximum(f0, 1) / 440)
    # Track a local plateau through vibrato, bridging only brief unvoiced consonants.
    # A continuous slide offers no plateau and generates no chromatic staircase.
    idx = np.flatnonzero(voiced)
    if not len(idx):
        return []
    smooth = ndimage.median_filter(np.interp(t, t[idx], midi[idx]), size=9, mode='nearest')
    notes = []
    for key in range(38, 91):
        core = voiced & (abs(smooth-key) < .56) & (abs(midi-key) < .85)
        segments = ndimage.binary_closing(core, structure=np.ones(6, bool))
        edges = np.flatnonzero(np.diff(np.r_[False, segments, False]))
        for a, b in edges.reshape(-1, 2):
            center = core[a:b]
            if center.sum()*hop_ms < 85 or np.mean(center) < .66:
                continue
            stable = midi[a:b][center]
            third = max(1, len(stable)//3)
            drift = abs(np.median(stable[-third:]) - np.median(stable[:third]))
            if np.percentile(abs(stable-key), 60) > .44 or drift > .56:
                continue
            notes.append([int(a*hop_ms), int(b*hop_ms), key])
    result = []
    for start, end, key in sorted(notes):
        if result and start < result[-1][1]:
            result[-1][1] = start
        result.append([start, end, key])
    return result


def corroborate_melody(melody, candidates, f0, rms, lyric_ranges):
    """Recover short syllables and note edges where the network and solo F0 agree."""
    t = np.arange(len(f0))*10
    phrase = np.zeros(len(t), bool)
    for a, b in lyric_ranges:
        phrase |= (t >= a-65) & (t < b+85)
    midi = 69+12*np.log2(np.maximum(f0, 1)/440)
    voiced = (f0>0) & phrase & (rms > max(.0025, .033*np.percentile(rms, 95)))
    keys = np.full(len(t), -1)
    for a, b, k in melody:
        keys[a//10:b//10] = k
    for start, end, key in sorted(candidates):
        a, b = max(0, round(start/10)), min(len(t), round(end/10))
        if b-a < 7:
            continue
        near = voiced[a:b] & (abs(midi[a:b]-key) < .65)
        supported = np.flatnonzero(near)
        if len(supported) < 6 or len(supported) < .55*(b-a):
            continue
        if np.median(abs(midi[a:b][near]-key)) > .35:
            continue
        # Fill only the portion where a fundamental was measured. A gap crossed
        # by the singer or a polyphonic guess in the guide cannot replace a note.
        lo, hi = a+supported[0], a+supported[-1]+1
        free = keys[lo:hi] < 0
        keys[lo:hi][free] = key
    edges = np.r_[0, np.flatnonzero(np.diff(keys))+1, len(keys)]
    return [[int(a*10), int(b*10), int(keys[a])] for a, b in zip(edges, edges[1:])
            if keys[a]>=0 and b-a>=6]


def remove_bleed(notes, strength, references, hop_ms=20):
    """Drop a quiet duplicate only when a louder scored part explains the same envelope."""
    if not references:
        return notes
    explanation = np.zeros_like(strength)
    for other, pitches in references:
        for a, b, key in pitches:
            lo, hi = max(0, a//hop_ms), min(len(other), len(explanation), b//hop_ms+1)
            if lo < hi:
                explanation[lo:hi, key] = np.maximum(explanation[lo:hi, key], other[lo:hi, key])
    kept = []
    for note in notes:
        a, b, key = note
        lo, hi = a//hop_ms, max(a//hop_ms+1, b//hop_ms)
        own = strength[lo:hi, key]
        source = explanation[lo:hi, key]
        if len(own) and np.mean(source > 3.5 * np.maximum(.0004, own)) > .80:
            if np.std(own) > 0 and np.std(source) > 0 and np.corrcoef(own, source)[0, 1] > .65:
                continue
        kept.append(note)
    return kept


def review_stems(source, vocal_ensemble=False):
    """Review a private separated recording on its original timeline before cutting loops."""
    import json
    import subprocess
    import pyworld

    def wave(name, rate, channels):
        data = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(source / (name+'.wav')),
                                       '-ar', str(rate), '-ac', str(channels), '-f', 'f32le', '-'])
        return np.frombuffer(data, dtype='<f4').reshape(-1, channels)

    def part(role):
        file = source / ('tidy-'+role+'.json')
        if not file.exists():
            file = source / ('part-'+role+'.json')
        return json.loads(file.read_text())

    rows = json.loads((source/'rows.json').read_text())
    x = wave('lead-voice', 16000, 1).ravel().astype(float)
    f0, times = pyworld.dio(x, 16000, f0_floor=82., f0_ceil=830., channels_in_octave=3,
                            frame_period=10., allowed_range=.12)
    f0 = pyworld.stonemask(x, f0, times, 16000)
    energy = np.sqrt(np.maximum(0, ndimage.uniform_filter1d(x*x, 480)))
    rms = energy[np.minimum((times*16000).astype(int), len(x)-1)]
    lyric_ranges = [(spans[0][0], spans[-1][1]) for _, spans in rows]
    melody = sung_melody(f0, rms, lyric_ranges)
    first_pass = part('lead')
    melody = corroborate_melody(melody, first_pass['notes'], f0, rms, lyric_ranges)
    # Preserve same-pitch syllables when the first pass found a new attack and the
    # isolated voice dips between them. Vibrato on a held vowel alone cannot split it.
    attacks = {}
    for start, _, key in first_pass['notes']:
        attacks.setdefault(key, []).append(start)
    lead = []
    for start, end, key in melody:
        for attack in attacks.get(key, []):
            if attack-start < 105 or end-attack < 105:
                continue
            i = round(attack/10)
            if rms[i-5:i+2].min() < .55 * min(rms[i-10:i-4].max(), rms[i+1:i+9].max()):
                lead.append([start, attack, key])
                start = attack
        lead.append([start, end, key])

    result = {'lead': {'notes': lead, 'pan': first_pass['pan']}, 'bass': part('bass')}
    references = []
    roles = [('choir', 'background-voices', 3, .18, 105 if vocal_ensemble else 145)]
    if not vocal_ensemble:
        roles.extend([('guitar', 'six-guitar', 2, .19, 106),
                      ('piano', 'six-piano', 3, .20, 115),
                      ('other', 'six-other', 2, .26, 160)])
    for role, stem, voices, relative, minimum in roles:
        layer = part(role)
        strength = pitch_strength(wave(stem, 12000, 2), 12000)
        notes = review_candidates(layer['notes'], strength, voices=voices, relative=relative, minimum_ms=minimum)
        notes = remove_bleed(notes, strength, references)
        result[role] = {'notes': notes, 'pan': layer['pan']}
        references.append((strength, notes))
    if vocal_ensemble:
        # Low ensemble singers and the isolated vocal-bass estimate share one part.
        choir = result['choir']['notes']
        result['bass'] = {'notes': sorted([n for n in result['bass']['notes'] if n[2]<51] +
                                          [n for n in choir if n[2]<53]), 'pan': result['choir']['pan']}
        result['choir']['notes'] = [n for n in choir if n[2]>=53]
    return result


if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Prepared source with stems, rows.json and part-*.json')
    parser.add_argument('output', type=Path, help='New file for reviewed recording-clock parts')
    parser.add_argument('--vocal-ensemble', action='store_true')
    args = parser.parse_args()
    parts = review_stems(args.source, args.vocal_ensemble)
    with args.output.open('x') as stream:
        json.dump(parts, stream, separators=(',', ':'))
