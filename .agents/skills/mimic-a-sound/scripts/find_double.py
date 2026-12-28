#!/usr/bin/env python3
"""Is there a second, slightly retuned copy hiding in each ear? (chorus, detuner, micro pitch shift, artificial double)

    find_double.py CLIP.wav [--start S --end S]

Slides a retuned copy of each side along itself and reports the retuning, delay and strength that match in window after window. A steady retuning
whose delay drifts at exactly that rate is a detuner; a chorus swings both ways and shows up weaker or not at all."""
import argparse, os, sys
import numpy as np, scipy.signal as ss
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../listen-and-judge/scripts"))
from ear import SR, load, rms
LO, HI, WIN, MOST = 1800, 9000, .11, .045
def white(x, n):
    X = np.fft.rfft(x*np.hanning(len(x)), n); f = np.fft.rfftfreq(n, 1/SR); w = max(3, int(260*n/SR)) | 1; A = np.sqrt(np.maximum(ss.oaconvolve(np.abs(X)**2, np.ones(w)/w, "same"), 0))+1e-9; X = X/A; X[(f < LO) | (f > HI)] = 0; return X
def matches(x, cents):
    """For each window and each retuning: the best match and its delay in ms."""
    W = int(WIN*SR); m = int(MOST*SR); n = 1 << 14; e = np.convolve(x*x, np.ones(W)/W, "same"); at = [c for c in range(m+W, len(x)-m-W, W//2) if e[c] > e.max()*.03]; out = np.zeros((len(at), len(cents), 2)); k = np.arange(len(x)); lo = int(.002*SR); band = np.fft.rfftfreq(n, 1/SR)
    for i, c in enumerate(at):
        A = white(x[c-W//2:c+W//2], n); na = np.sqrt(np.sum(np.abs(A)**2))
        for j, ct in enumerate(cents):
            p = np.arange(c-W//2-m, c+W//2); y = np.interp(c+(p-c)*2**(ct/1200), k, x); best = (0, 0)
            for d in range(lo, m, W//3):                                  # delays a third of a window at a time, so the window's own energy is what is compared
                B = white(y[m-d:m-d+W], n); q = np.abs(ss.hilbert(np.fft.irfft(A*np.conj(B))))[:W//3]*n/2/(na*np.sqrt(np.sum(np.abs(B)**2))+1e-12); z = int(np.argmax(q))
                if q[z] > best[0]: best = (q[z], (d+z)/48)
            out[i, j] = best
    return np.array(at)/SR, out
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("clip"); p.add_argument("--start", type=float); p.add_argument("--end", type=float); q = p.parse_args(); x = load(q.clip, q.start, q.end); cents = np.r_[np.arange(-25, -1.9, 1.), np.arange(2, 25.1, 1.)]; import multiprocessing as mp; J = [(s, part) for s in (0, 1) for part in np.array_split(cents, 4)]
    global X; X = x
    with mp.get_context("fork").Pool(min(8, os.cpu_count() or 1)) as P: R = P.map(job, J, chunksize=1)
    any_ = False
    for s in (0, 1):
        side = "left " if s == 0 else "right"; t = R[4*s][0]; O = np.concatenate([r[1] for r in R[4*s:4*s+4]], 1); score = np.median(O[..., 0], 0); 
        # a held note resembles itself a pitch cycle later, which leaks into the smallest retunings; a real copy stands up as a peak of its own
        peak = [i for i in range(1, len(cents)-1) if cents[i-1]*cents[i+1] > 0 and score[i] >= max(score[i-1], score[i+1]) and score[i]-min(score[max(0, i-3):i+4][np.sign(cents[max(0, i-3):i+4]) == np.sign(cents[i])]) > .05]
        if not peak: print(f"{side}: no steady retuned copy"); continue
        j = max(peak, key=lambda i: score[i]); rest = np.delete(score, range(max(0, j-1), min(len(score), j+2))); stands = score[j]-np.median(rest); noise = 1.4826*np.median(np.abs(rest-np.median(rest)))+.004; hit = O[:, j, 0] > np.median(rest)+4*noise
        if stands < 5*noise or stands < .05 or hit.mean() < .5: print(f"{side}: no steady retuned copy"); continue
        any_ = True; d = O[hit, j, 1]; tt = t[hit]; drift = -(2**(cents[j]/1200)-1)*1000; a = min(.99, float(np.median(O[hit, j, 0])))*1.12; g = (1-np.sqrt(max(0, 1-4*min(a, .5)**2)))/(2*min(a, .5)); print(f"{side}: a copy {cents[j]:+.0f} cents, {np.percentile(d, 5):.0f} to {np.percentile(d, 95):.0f} ms late, about {20*np.log10(g):.0f} dB under the voice, in {100*hit.mean():.0f}% of windows (match {score[j]:.2f}, others {np.median(rest):.2f})")
        steps = np.diff(d)-drift*np.diff(tt); print(f"       its delay drifts {drift:+.1f} ms a second as that retuning must" if np.median(np.abs(steps)) < .6 else "       its delay does not follow that drift: treat this as a hint, not a finding")
    if not any_: print("one voice each side, as far as this can tell")
    a, b = x[:, 0], x[:, 1]; print(f"left and right: {20*np.log10(rms(a-b)/rms(a+b)):.0f} dB of difference against the sum")
def job(a): s, c = a; return matches(X[:, s], c)
if __name__ == "__main__": main()
