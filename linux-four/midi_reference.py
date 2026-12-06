"""Fit a sequenced performance to an edition using its recording, bass and bar clock."""

from collections import defaultdict
from bisect import bisect_right
from pathlib import Path
import subprocess

import mido
import numpy as np
from scipy import ndimage

STEP = 0.05


def read_parts(path, *, with_banks=False):
    """Split format 0 by channel and program. Respect tempo changes, velocities and pan."""
    midi = mido.MidiFile(path, clip=True)
    tempos = {0: 500000}
    for track in midi.tracks:
        tick = 0
        for msg in track:
            tick += msg.time
            if msg.type == "set_tempo":
                tempos[tick] = msg.tempo
    ticks = sorted(tempos)
    seconds = [0.0]
    for a, b in zip(ticks, ticks[1:]):
        seconds.append(seconds[-1] + mido.tick2second(b - a, midi.ticks_per_beat, tempos[a]))

    def at(t):
        i = bisect_right(ticks, t) - 1
        return seconds[i] + mido.tick2second(t - ticks[i], midi.ticks_per_beat, tempos[ticks[i]])

    result = []
    for track in midi.tracks:
        held, programs, pans, lanes = {}, defaultdict(int), defaultdict(lambda: 64), {}
        bank_msb, bank_lsb, selected_banks = defaultdict(int), defaultdict(int), {}
        tick = 0
        for msg in track:
            tick += msg.time
            if msg.is_meta:
                continue
            ch = msg.channel if hasattr(msg, "channel") else 0
            if msg.type == "program_change":
                programs[ch] = msg.program
                if with_banks:
                    selected_banks[ch] = 128 if ch == 9 else (bank_msb[ch] << 7) | bank_lsb[ch]
            elif with_banks and msg.type == "control_change" and msg.control in (0, 32):
                (bank_msb if msg.control == 0 else bank_lsb)[ch] = msg.value
            elif msg.type == "control_change" and msg.control == 10:
                pans[ch] = msg.value
            if msg.type not in ("note_on", "note_off"):
                continue
            key = ch, msg.note
            if key in held:
                start, pg, vel, bank = held.pop(key)
                if tick > start:
                    lane = lanes.setdefault(
                        (ch, pg, bank), dict(name=track.name, channel=ch, program=pg, pan=pans[ch], notes=[])
                    )
                    if with_banks:
                        lane["bank"] = bank
                    lane["notes"].append([at(start), at(tick), msg.note, vel])
            if msg.type == "note_on" and msg.velocity:
                held[key] = tick, programs[ch], msg.velocity, selected_banks.get(ch, 128 if ch == 9 else 0)
        result.extend(lanes.values())
    return result


def evidence(path):
    """Pitch and chroma evidence measured directly on a stem, on a 50 ms frame clock."""
    rate = 11025
    samples = np.frombuffer(
        subprocess.check_output(
            ["ffmpeg", "-v", "error", "-i", str(path), "-ar", str(rate), "-ac", "1", "-f", "f32le", "-"]
        ),
        "<f4",
    )
    fft, width = 8192, 1792
    t = np.arange(0, len(samples) / rate, STEP)
    padded = np.pad(samples, width // 2)
    pos = np.rint(t * rate).astype(int).clip(0, len(samples) - 1)
    frames = np.lib.stride_tricks.sliding_window_view(padded, width)
    keys = np.arange(24, 97)
    bins = 440 * 2 ** ((keys - 69) / 12) * fft / rate
    out = np.zeros((len(t), 128), np.float32)
    for a in range(0, len(t), 128):
        spec = abs(np.fft.rfft(frames[pos[a : a + 128]] * np.hanning(width), fft))
        at = lambda offset: spec[:, np.rint(bins * 2 ** (offset / 12)).astype(int)]
        center = np.maximum.reduce([at(-0.2), at(0), at(0.2)])
        local = np.maximum(0, center - 0.5 * (at(-0.9) + at(0.9)))
        out[a : a + len(spec), keys] = np.sqrt(local * center)
    return out


def chroma(energy):
    out = np.stack([np.max(energy[:, k::12], axis=1) for k in range(12)], axis=1)
    norm = np.linalg.norm(out, axis=1, keepdims=True)
    return (out / np.maximum(norm, np.percentile(norm, 85) * 0.05 + 1e-7)).astype("f4")


def chart_features(parts, duration):
    layers = [np.zeros((int(np.ceil(duration / STEP)) + 1, 128), "f4") for _ in range(2)]
    for part in parts:
        if part["channel"] == 9 or part["program"] >= 112:
            continue
        bass = 32 <= part["program"] <= 39 or "bass" in part["name"].lower()
        for a, b, k, v in part["notes"]:
            i, j = round(a / STEP), max(round(a / STEP) + 1, round(b / STEP))
            layers[0][i:j, k] = np.maximum(layers[0][i:j, k], 0.6 + 0.4 * v / 127)
            if bass:
                layers[1][i:j, k] = 1
    return [chroma(x) for x in layers]


def align(parts, recording, bass, *, vocal=None, lead_channel=None):
    """Global key/speed/section search, then monotone local corrections at two-second knots."""
    duration = max(n[1] for p in parts for n in p["notes"])
    source = [chroma(recording), chroma(bass)]
    raw = chart_features(parts, duration)
    weights = [1.0, 0.55]
    if vocal is not None and lead_channel is not None:
        lead = [part for part in parts if part["channel"] == lead_channel]
        raw.append(chart_features(lead, duration)[0])
        source.append(chroma(vocal))
        weights.append(1.4)
    frames = min(map(len, source))
    length = len(raw[0])
    active = np.flatnonzero(raw[0].sum(1) > 0)[::7]
    # Include shorter reference passages anywhere in the recording.
    offsets = np.arange(-min(10.0, duration * 0.22), max(9.0, frames * STEP - duration + 10.0), 0.15)
    best = (-np.inf, None)
    for trans in range(-5, 7):
        chart = [np.roll(x, trans, axis=1) for x in raw]
        for scale in (0.96, 0.98, 0.99, 1.0, 1.01, 1.02, 1.04):
            idx = np.rint(active[None, :] * scale + offsets[:, None] / STEP).astype(int)
            valid = (idx >= 0) & (idx < frames)
            idx = idx.clip(0, frames - 1)
            val = sum(
                weight * np.einsum("ijk,jk->ij", x[idx], y[active])
                for x, y, weight in zip(source, chart, weights)
            )
            scores = np.mean(val * valid, axis=1)
            j = scores.argmax()
            if scores[j] > best[0]:
                best = (scores[j], (trans, scale, offsets[j]))
    trans, scale, offset = best[1]
    chart = [np.roll(x, trans, axis=1) for x in raw]
    knots = np.unique(np.r_[np.arange(0, duration, 2.0), duration])
    shifts = np.arange(-2.5, 2.51, STEP)
    costs = []
    for k in knots:
        ix = np.arange(max(0, round((k - 1.1) / STEP)), min(length, round((k + 1.1) / STEP) + 1), 2)
        ref = np.rint(ix[None, :] * scale + (offset + shifts[:, None]) / STEP).astype(int)
        valid = (ref >= 0) & (ref < frames)
        ref = ref.clip(0, frames - 1)
        values = sum(
            w * np.einsum("ijk,jk->ij", x[ref], y[ix]) for x, y, w in zip(source, chart, weights)
        )
        costs.append(np.mean(values * valid, axis=1))
    last = costs[0] - 0.018 * abs(shifts)
    paths = []
    for i in range(1, len(knots)):
        change = shifts[:, None] - shifts[None, :]
        transitions = last[:, None] - 0.7 * abs(change)
        transitions[abs(change) > min(0.35, (knots[i] - knots[i - 1]) * 0.4) + 1e-6] = -np.inf
        prev = transitions.argmax(0)
        last = transitions[prev, np.arange(len(shifts))] + costs[i]
        paths.append(prev)
    idx = [int(last.argmax())]
    for prev in reversed(paths):
        idx.append(int(prev[idx[-1]]))
    target = knots * scale + offset + shifts[idx[::-1]]
    return dict(
        chart=knots.tolist(), recording=target.tolist(), transpose=int(trans), coarse=float(best[0])
    )


def fitted(parts, mapping, duration):
    output = []
    for part in parts:
        if part["channel"] == 9 or part["program"] >= 112:
            continue
        notes = []
        for a, b, k, v in part["notes"]:
            start, end = np.interp([a, b], mapping["chart"], mapping["recording"]).clip(0, duration)
            key = k + mapping["transpose"]
            if end - start >= 0.03 and 0 <= key < 128:
                notes.append([round(1000 * start), round(1000 * end), key, v])
        if notes:
            output.append(dict(part, notes=sorted(notes)))
    return output
