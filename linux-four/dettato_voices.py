"""Supplement Dettato's instrument tracks with polyphonic notes from an aligned vocal stem."""
from collections import defaultdict
from pathlib import Path
import subprocess

import mido
import numpy as np
from scipy import ndimage, signal

from carrier import activations, FIRST_KEY, HOP, SR
from midi_reference import read_parts


def _follows_harmonic(frames, energy, k, a, b):
    """A weak upper prediction that follows a lower vowel's overtone is usually the same voice."""
    upper = frames[a:b, k]
    for interval in (12, 19, 24, 28, 31, 34, 36):
        low = k - interval
        if low < 0:
            continue
        parent = frames[a:b, low]
        if np.mean((parent > .42) & (upper < .72 * parent)) < .78:
            continue
        # A second singer can enter on an octave while the first holds. Compare the
        # two partials before/after the entry. A change in their balance supports it.
        def balance(left, right):
            return np.median(energy[left:right, k] / np.maximum(.01, energy[left:right, low]))
        body = balance(a, b)
        for left, right in ((max(0, a-15), max(0, a-3)), (min(len(frames), b+3), min(len(frames), b+15))):
            if right-left >= 5 and np.median(frames[left:right, low]) > .45 and body > 1.75 * balance(left, right) + .025:
                break
        else:
            return True
    return False


def _pitch_energy(component, count):
    """Measure the energy at each sung fundamental, on the same 256-sample grid as Basic Pitch."""
    width = 4096
    padded = np.pad(component, (width//2, width//2))
    windows = np.lib.stride_tricks.sliding_window_view(padded, width)[::HOP]
    bins = np.rint(440 * 2**((np.arange(FIRST_KEY, FIRST_KEY+88)-69)/12) * width/SR).astype(int)
    result = np.empty((count, len(bins)), dtype="f4")
    window = np.hanning(width)
    for a in range(0, count, 128):
        spectra = abs(np.fft.rfft(windows[a:min(a+128, count)]*window, axis=1))
        result[a:a+len(spectra)] = np.maximum.reduce([spectra[:, bins+i] for i in (-1, 0, 1)])
    return result


def vocal_events(frames, attacks, energy=None):
    """Follow each pitch independently, including untexted harmonies and bass voices."""
    events = []
    for k in range(frames.shape[1]):
        level = frames[:, k]
        active = ndimage.binary_closing(level >= .15, structure=np.ones(3), border_value=0)
        edges = np.flatnonzero(np.diff(np.r_[False, active, False]))
        for a, b in edges.reshape(-1, 2):
            if b-a < 5 or level[a:b].max() < .24:
                continue
            if energy is not None and _follows_harmonic(frames, energy, k, a, b):
                continue
            peaks = signal.find_peaks(attacks[a:b, k], height=.34, prominence=.16, distance=6)[0] + a
            starts = [a]
            for i in peaks:
                if i < a+5 or i > b-5:
                    continue
                # Vibrato can trigger the onset head repeatedly on one held vowel.
                # Keep an internal attack when the pitch or its acoustic envelope reattacks.
                if energy is None or (level[i-5:i].min() < .62*level[i:i+5].max()
                        or energy[i-5:i,k].min() < .66*energy[i:i+5,k].max()):
                    starts.append(int(i))
            starts.append(b)
            for lo, hi in zip(starts, starts[1:]):
                velocity = int(np.clip(38+63*level[lo:hi].max(), 1, 127))
                events.append([round(lo*HOP*1000/SR), round(hi*HOP*1000/SR), FIRST_KEY+k, velocity])
    return sorted(events)


def hear_voices(path, start, seconds):
    """Analyze the center and, for wide voices, the difference of the two stereo channels."""
    data = subprocess.check_output([
        "ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-ss", str(start), "-i", str(path),
        "-t", str(seconds), "-vn", "-ar", str(SR), "-ac", "2", "-f", "f32le", "-",
    ])
    x = np.frombuffer(data, "<f4").reshape(-1, 2)
    if not len(x):
        return []
    mid, side = (x[:, 0]+x[:, 1])*.5, (x[:, 0]-x[:, 1])*.5
    components = [mid]
    if np.max(abs(side)) >= .0008 and np.linalg.norm(side[::12]) > .015*np.linalg.norm(mid[::12]):
        components.append(side)
    estimates = []
    for component in components:
        peak = np.max(abs(component))
        if peak < .0008:
            continue
        gain = min(8., .85 / max(.01, np.quantile(abs(component[::8]), .995)))
        normalized = np.clip(component * gain, -1, 1).astype("f4")
        frames, attacks = activations(normalized)
        estimates.append(vocal_events(frames, attacks, _pitch_energy(normalized, len(frames))))
    if not estimates:
        return []
    return estimates[0] if len(estimates) == 1 else combine_voices(estimates[0], estimates[1])


def combine_voices(anchors, extra):
    """Keep authored attacks, including retriggers, and add pitches and phrases from the stem."""
    by_pitch = defaultdict(list)
    for n in anchors:
        by_pitch[n[2]].append(list(n))
    additional = []
    for n in extra:
        if any(abs(a[0]-n[0]) <= 50 or a[0] <= n[0] < a[1]
               for a in by_pitch.get(n[2], [])):
            continue
        additional.append(list(n))
    lanes = defaultdict(list)
    for n in sorted([*anchors, *additional]):
        spans = lanes[n[2]]
        if spans and spans[-1][0] == n[0]:
            spans[-1][1] = max(spans[-1][1], n[1])
            continue
        if spans:
            spans[-1][1] = min(spans[-1][1], n[0])
        spans.append(list(n))
    return sorted(n for spans in lanes.values() for n in spans if n[1] > n[0])


def _note_track(mid, name, channel, program, pan, spans):
    track = mid.add_track(name.encode("latin1", "replace").decode("latin1"))
    track.append(mido.Message("program_change", channel=channel, program=program))
    track.append(mido.Message("control_change", channel=channel, control=10, value=pan))
    events = []
    for a, b, key, vel in spans:
        events.extend([(a, 1, key, vel), (b, 0, key, 0)])
    prev = 0
    for tick, on, key, velocity in sorted(events):
        track.append(mido.Message("note_on" if on else "note_off", channel=channel, note=key,
                                  velocity=velocity, time=tick-prev))
        prev = tick


def _end_on_recording(track, end):
    """Keep native controls and attacks and release held notes at the recording boundary."""
    if sum(msg.time for msg in track) <= end:
        return
    clipped, held = [], set()
    tick = previous = 0
    for msg in track:
        tick += msg.time
        if tick > end:
            break
        if msg.type == "end_of_track":
            continue
        if msg.type in ("note_on", "note_off"):
            key = (msg.channel, msg.note)
            if msg.type == "note_on" and msg.velocity:
                if tick == end:
                    continue
                held.add(key)
            else:
                held.discard(key)
        clipped.append(msg.copy(time=tick-previous))
        previous = tick
    for channel, key in sorted(held):
        clipped.append(mido.Message("note_off", channel=channel, note=key, velocity=0, time=end-previous))
        previous = end
    clipped.append(mido.MetaMessage("end_of_track", time=end-previous))
    track[:] = clipped


def voice_edition(source, target, start, seconds, voices, *, whole=False):
    """Keep every Dettato part, including GM drums. Added lanes receive independent solo channels.

    Dettato 2 writes a constant 120 BPM clock. Full editions keep its events up to the recording boundary.
    Practice cuts on that same performance can start inside a sustained note.
    """
    original = mido.MidiFile(source)
    if any(msg.tempo != 500000 for t in original.tracks for msg in t if msg.type == "set_tempo"):
        raise ValueError("Expected a Dettato performance on its native 120 BPM timebase")
    mid = original if whole else mido.MidiFile(type=1, ticks_per_beat=original.ticks_per_beat)
    rate = 2*mid.ticks_per_beat
    end = round(seconds*rate)
    if whole and start:
        raise ValueError("A whole performance starts at zero")
    if whole:
        for track in mid.tracks:
            _end_on_recording(track, end)
    else:
        mid.add_track("Recording clock").append(mido.MetaMessage("set_tempo", tempo=500000))
        for p in read_parts(source):
            spans = []
            for a, b, k, v in p["notes"]:
                lo = max(0, round((a-start)*rate))
                hi = min(end, round((b-start)*rate))
                if hi > lo:
                    spans.append((lo, hi, k, v))
            if spans:
                _note_track(mid, p["name"], p["channel"], p["program"], p["pan"], spans)
    used = {msg.channel for track in mid.tracks for msg in track if hasattr(msg, "channel")}
    channels = iter(ch for ch in range(16) if ch != 9 and ch not in used)
    rendered = {}
    for name, notes in voices.items():
        spans = []
        for a, b, k, *velocity in notes:
            lo, hi = max(0, round(a*rate/1000)), min(end, round(b*rate/1000))
            if hi > lo:
                spans.append((lo, hi, k, velocity[0] if velocity else 82))
        if spans:
            channel = next(channels, None)
            if channel is None:
                raise ValueError("No unused MIDI channel for the vocal part")
            _note_track(mid, name, channel, 52, 64, spans)
            rendered[name] = len(spans)
    conductor = mid.tracks[0]
    if conductor and conductor[-1].type == "end_of_track":
        conductor.pop()
    conductor.append(mido.MetaMessage("end_of_track", time=max(0, end-sum(msg.time for msg in conductor))))
    mid.save(Path(target))
    return rendered


def clip_voices(notes, start, seconds):
    """Project recording-clock notes onto a cut, including notes held at its opening."""
    left, right = round(start * 1000), round((start + seconds) * 1000)
    return [[max(0, a-left), min(right, b)-left, key, *velocity]
            for a, b, key, *velocity in notes if a < right and b > left]


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, help="Unmodified Dettato MIDI")
    parser.add_argument("output", type=Path)
    parser.add_argument("--start", type=float, default=0, help="Start on the common recording clock, seconds")
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--whole", action="store_true", help="Retain the full native model event stream")
    parser.add_argument("--stem", metavar=("PART", "AUDIO"), nargs=2, action="append", default=[])
    parser.add_argument("--score", metavar=("PART", "MIDI"), nargs=2, action="append", default=[],
                        help="Reviewed single-part vocal MIDI on the same clock")
    args = parser.parse_args()
    if args.model.resolve() == args.output.resolve():
        parser.error("Choose a separate output to preserve the native model transcription")
    anchors, extra = defaultdict(list), defaultdict(list)
    for name, path in args.score:
        for part in read_parts(path):
            notes = [[round(a*1000), round(b*1000), k, v] for a, b, k, v in part["notes"]]
            anchors[name].extend(clip_voices(notes, args.start, args.seconds))
    for name, path in args.stem:
        extra[name].extend(hear_voices(path, args.start, args.seconds))
    voices = {name: combine_voices(anchors[name], extra[name]) for name in dict.fromkeys([*anchors, *extra])}
    voice_edition(args.model, args.output, args.start, args.seconds, voices, whole=args.whole)


if __name__ == "__main__":
    main()
