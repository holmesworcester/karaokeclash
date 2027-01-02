#!/usr/bin/env python3
"""Would this hurt to listen to? Looks at one clip alone, with no reference, for the three things that make a sound hard on the ears.

    hurts.py CLIP [CLIP ...] [--start S --end S]

sharp   where the loudness sits, in acum, weighted as DIN 45692 does: the top of the ear counts for more. People say shrill, piercing.
bite    the share of the sound in 2 to 5.5 kHz, where the ear is most sensitive and where Kumar et al. (2008, 2012) found the worst sounds.
rough   ECMA-418-2 roughness, in asper: beating at 30 to 150 Hz, which screams and alarms share (Arnal et al. 2015). Buzz, crackle, overdrive.
flat    how far the peaks stand over the level in each 50 ms, in dB. Low means squashed or clipped.

Measure a voice on its own, before the mix: drums are rough and bright too, and they hide it."""
import argparse, concurrent.futures as cf, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from scipy.io import wavfile
import ear, judge

def sharpness(x):
    z = 13*np.arctan(.00076*ear.PLACES)+3.5*np.arctan((ear.PLACES/7500)**2); n = ear.cochlea(x.mean(1)); n = n[:, n.sum(0) > n.sum(0).max()*.2].mean(1)*np.gradient(z)
    return .11*float((n*z*np.where(z <= 15.8, 1, .15*np.exp(.42*(z-15.8))+.85)).sum()/n.sum())
def bite(x): m = x.mean(1); P = np.abs(np.fft.rfft(m))**2; f = np.fft.rfftfreq(len(m), 1/ear.SR); return 10*float(np.log10(P[(f > 2000) & (f < 5500)].sum()/P[f > 20].sum()+1e-9))
def flat(x): m = x.mean(1); w = m[:len(m)//2400*2400].reshape(-1, 2400); r = np.sqrt((w**2).mean(1)+1e-12); w, r = w[r > r.max()*.1], r[r > r.max()*.1]; return 20*float(np.log10(np.median(np.abs(w).max(1)/r)))
def hurts(path, start=None, end=None):
    x = ear.load(path, start, end); x = x/ear.loudness(x)*.08
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp: wavfile.write(tmp+"/x.wav", ear.SR, x.astype("f4")); r = judge.standard(tmp+"/x.wav") if (judge.HOME/"standard/bin/python").exists() else None
    return dict(sharp=sharpness(x), bite=bite(x), rough=r and r[0], flat=flat(x))
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("clips", nargs="+"); p.add_argument("--start", type=float); p.add_argument("--end", type=float); q = p.parse_args(); os.nice(5)
    with cf.ThreadPoolExecutor(6) as T:
        for c, h in zip(q.clips, T.map(lambda c: hurts(c, q.start, q.end), q.clips)): print(f"{os.path.basename(os.path.dirname(c))+'/'+os.path.basename(c):40s} sharp {h['sharp']:.2f}  bite {h['bite']:6.1f} dB  "+(f"rough {h['rough']:.2f}" if h["rough"] is not None else "rough not measured (the standard isn't installed)")+f"  flat {h['flat']:.1f} dB")
if __name__ == "__main__": main()
