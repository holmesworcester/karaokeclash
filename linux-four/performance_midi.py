"""Export named, panned instrument parts on the desk recording's measured bar clock."""
from bisect import bisect_right
from collections import defaultdict
from io import BytesIO
from pathlib import Path

import mido

PPQ = 960


def write_parts(path, title, parts, duration, bpm, downbeats=(), *, levels=None):
    """Parts are (name, GM program, pan CC, notes in [start_ms, end_ms, pitch, optional velocity])."""
    mid = mido.MidiFile(type=1, ticks_per_beat=PPQ)
    punctuation = str.maketrans({"–": "-", "—": "-", "’": "'", "“": '"', "”": '"'})
    def label(text):
        return text.translate(punctuation).encode("latin-1", "replace").decode("latin-1")
    conductor = mid.add_track(label(title))
    conductor.append(mido.MetaMessage("time_signature", numerator=4, denominator=4))
    if duration <= 0 or bpm <= 0:
        raise ValueError("Expected a positive duration and tempo")
    bars = list(downbeats)
    if any(b <= a for a, b in zip(bars, bars[1:])) or any(t < 0 or t > duration + .001 for t in bars):
        raise ValueError("Downbeats must increase on the recording clock")
    initial = mido.bpm2tempo(bpm)
    tempos = {0.: initial}
    for a, b in zip(bars, bars[1:]):
        tempos[a] = round((b - a) * 1_000_000 / 4)
    starts = sorted(tempos)
    ticks = [0]
    for a, b in zip(starts, starts[1:]):
        ticks.append(ticks[-1] + round(mido.second2tick(b - a, PPQ, tempos[a])))
    previous = 0
    for t, tick in zip(starts, ticks):
        conductor.append(mido.MetaMessage("set_tempo", tempo=tempos[t], time=tick - previous))
        previous = tick

    def at(seconds):
        i = bisect_right(starts, seconds) - 1
        return ticks[i] + round(mido.second2tick(seconds - starts[i], PPQ, tempos[starts[i]]))

    end = at(duration)
    conductor.append(mido.MetaMessage("end_of_track", time=end - previous))
    channels = iter([*range(9), *range(10, 16)])
    for name, program, pan, notes in parts:
        if not notes:
            continue
        channel = next(channels, None)
        if channel is None:
            raise ValueError("A standard MIDI port has 15 melodic channels")
        track = mid.add_track(label(name))
        track.append(mido.Message("program_change", program=program, channel=channel))
        track.append(mido.Message("control_change", control=10, value=pan, channel=channel))
        if levels and name in levels:
            track.append(mido.Message("control_change", control=7, value=levels[name], channel=channel))
        by_key = defaultdict(list)
        for note in sorted(notes):
            a, b, key = note[:3]
            velocity = note[3] if len(note) > 3 else 82
            if not 0 <= a < b <= round(duration * 1000) or not 0 <= key <= 127:
                raise ValueError(f"Invalid note on {name}: {(a, b, key)}")
            lo = at(a / 1000)
            hi = min(end, max(lo + 1, at(b / 1000)))
            if lo >= hi:
                continue
            spans = by_key[key]
            if spans and lo < spans[-1][1]:
                spans[-1][1] = max(spans[-1][1], hi)
            else:
                spans.append([lo, hi, velocity])
        edges = [(tick, on, key, vel) for key, spans in by_key.items() for a, b, vel in spans
                 for tick, on in ((a, True), (b, False))]
        previous = 0
        for tick, on, key, vel in sorted(edges):
            track.append(mido.Message("note_on" if on else "note_off", note=key, channel=channel,
                                      velocity=vel if on else 0, time=tick - previous))
            previous = tick
        track.append(mido.MetaMessage("end_of_track", time=end - previous))
    encoded = BytesIO()
    mid.save(file=encoded)
    Path(path).write_bytes(encoded.getvalue())
