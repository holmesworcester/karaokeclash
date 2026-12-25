"""Measure short pitched attacks and releases against an aligned backing, without editing it."""
import argparse
import json
import subprocess

import numpy as np
from scipy.fft import rfft

from midi_reference import read_parts


def envelopes(audio):
    # 40 ms Hann window, 2 ms stride. Retain the louder stereo channel at each pitch.
    raw = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-i", audio,
                                   "-ac", "2", "-ar", "8000", "-f", "f32le", "-"])
    samples = np.frombuffer(raw, "<f4").reshape(-1, 2)
    frames = np.lib.stride_tricks.sliding_window_view(
        np.pad(samples, ((160,160),(0,0))), 320, axis=0)[::16]
    bins = np.rint(440 * 2**((np.arange(128)-69)/12) * 1024 / 8000).astype(int).clip(0,512)
    win = np.hanning(320).astype('f')
    return np.concatenate([abs(rfft(frames[i:i+512]*win, 1024)[:,:,bins]).max(axis=1)
                           for i in range(0,len(frames),512)])


def measure(level, start, end):
    """Return MIDI minus acoustic edge times in ms. Reject indistinct or unstable edges."""
    a, b = round(start*500), round(end*500)
    if b-a < 35 or b-a > 175 or a < 0 or b > len(level):
        return
    lower = max(0, a-60)
    peak = a + int(np.argmax(level[a:b]))
    if level[peak] < .1:
        return
    edges = []
    for fraction in (.2, .35, .5):
        threshold = fraction * level[peak]
        left = np.flatnonzero(level[lower:peak] < threshold)
        right = np.flatnonzero(level[peak:b+60] < threshold)
        if not len(left) or not len(right):
            return
        on = lower + int(left[-1])+1
        off = peak + int(right[0])
        if off-on < .55*(b-a) or on >= b or off <= a:
            return
        edges.append([start*1000-on*2, end*1000-off*2])
    if np.max(np.ptp(edges, axis=0)) <= 36:
        return [round(x,1) for x in edges[1]]


def audit(levels, notes):
    results = []
    for a,b,k,v in notes:
        if 60 <= k <= 95:
            delta = measure(levels[:,k], a, b)
            if delta:
                results.append(dict(start=a, end=b, pitch=k, attackMs=delta[0], releaseMs=delta[1]))
    return results


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("audio")
    cli.add_argument("midi")
    args = cli.parse_args()
    levels = envelopes(args.audio)
    print(json.dumps([dict(track=t["name"], total=len(t["notes"]), edges=audit(levels, t["notes"]))
                      for t in read_parts(args.midi) if t["channel"] != 9]))
