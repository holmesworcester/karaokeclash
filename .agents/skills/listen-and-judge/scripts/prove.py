#!/usr/bin/env python3
"""Test the listening measures the way hearing is tested: put known faults into a clip, from faint to blatant, and see what is noticed.

    prove.py [CLIP.wav] [--start S --end S]      with no clip, a robot voice made on the spot

For every fault: the measure that should notice it, its reading at each strength, and the first strength at which it stands clear of harmless changes
(volume, a 2 ms move, faint noise, half a dB of treble, re-saving). Exits 1 if a blatant fault goes unnoticed or a reading falls as the fault grows."""
import argparse, multiprocessing as mp, os, sys
import numpy as np, scipy.signal as ss
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ear import MEASURES, SR, STEP, compare, hear, line_up, load
from faults import FAULTS, HARMLESS
def robot(sec=3.6):
    """A buzz sung through moving vowels, with an s, a t and short gaps, a little different in each ear."""
    n = int(sec*SR); t = np.arange(n)/SR; r = np.random.default_rng(7); note = np.array([45, 52, 50, 57, 52, 48])[(t*6/sec).astype(int) % 6]; f = 440*2**((ss.lfilter([.002], [1, -.998], note-45)+45-69)/12); ph = np.cumsum(f)/SR; x = sum(np.cos(2*np.pi*k*ph+r.uniform(0, 6.3)*(k > 8))/k**.6*(k*f < 11000) for k in range(1, 90))
    V = np.array([[700, 1150, 2500], [320, 2200, 2900], [500, 900, 2400], [420, 1900, 2600]]); w = np.interp(t, np.arange(8)*sec/7, [0, 1, 2, 3, 0, 1, 2, 3]).round().astype(int) % 4; y = np.zeros(n)
    for v in range(4):
        z = sum(ss.lfilter([1-.985], [1, -2*.985*np.cos(2*np.pi*c/SR), .985**2], x) for c in V[v]); y += z*ss.oaconvolve((w == v).astype(float), np.hanning(1440)/np.hanning(1440).sum(), "same")
    y /= np.sqrt((y**2).mean()); g = np.ones(n); s = np.zeros(n)
    for i in range(1, 6): c = int(i*n/6); g[c-1900:c-300] = .03; k = 4300 if i % 2 else 1700; s[c-300:c-300+k] = np.hanning(k)
    g = np.convolve(np.minimum(g, 1-.93*np.minimum(1, 1.6*s)), np.ones(480)/480, "same"); h = ss.sosfilt(ss.butter(3, [4500, 12000], "band", fs=SR, output="sos"), r.standard_normal(n)); h *= .7/np.sqrt((h**2).mean()); y = y*g+h*s; late = lambda ms, d: np.interp(np.arange(n)-(ms+d*t)*SR/1000, np.arange(n), y, 0, 0); return np.stack([y+.3*late(9, -1), y+.3*late(17, 1)], 1)*.05
def run(a): kind, name, v = a; y = FAULTS[name][0](X, v) if kind == "fault" else HARMLESS[name](X); y, _ = line_up(X, y); return a, compare(hear(y), R)
def main():
    global X, R
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("clip", nargs="?"); p.add_argument("--start", type=float); p.add_argument("--end", type=float); p.add_argument("--jobs", type=int, default=min(6, os.cpu_count() or 1)); q = p.parse_args()
    X = load(q.clip, q.start, q.end) if q.clip else robot(); R = hear(X); J = [("fault", k, v) for k, f in FAULTS.items() for v in f[1]]+[("harmless", k, 0) for k in HARMLESS]
    with mp.get_context("fork").Pool(q.jobs) as P: O = dict(P.map(run, J, chunksize=1))
    floor = {m: max(abs(O[("harmless", k, 0)][m]) for k in HARMLESS) for m in MEASURES}; bad = []; lims = {m: floor[m]*1.5+dict(clicks=.5, holes=3, spikes=3, pitch=2.).get(m, .3) for m in MEASURES}
    print("harmless changes move each measure by up to:", "  ".join(f"{m} {v:.1f}" for m, v in floor.items())); print(f"\n{'fault':16s}{'heard by':10s}{'reading at each strength':48s}first noticed at  at its worst, also moves")
    for k, (_, V, m, sign) in FAULTS.items():
        y = [sign*O[("fault", k, v)][m] for v in V]; lim = lims[m]; also = sorted((-abs(O[("fault", k, V[-1])][a])/STEP[a], a) for a in MEASURES if a != m and abs(O[("fault", k, V[-1])][a]) > max(lims[a], .8*STEP[a]))[:3]; hit = [v for v, z in zip(V, y) if z > lim]; print(f"{k:16s}{m:10s}"+"".join(f"{v:g}: {sign*z:+.1f}".ljust(12) for v, z in zip(V, y))+(f"{hit[0]:g}" if hit else "NEVER").ljust(18)+", ".join(a for _, a in also))
        if y[-1] <= lim: bad.append(f"{k} at its strongest goes unnoticed")
        elif m != "clicks" and any(b < a-max(.1*abs(max(y)), lim*.5) for a, b in zip(y, y[1:])): bad.append(f"{k} reads lower as it gets worse")
    print("\n"+("PASS" if not bad else "FAIL: "+"; ".join(bad))); return bool(bad)
if __name__ == "__main__": sys.exit(main())
