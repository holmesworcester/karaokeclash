#!/usr/bin/env python3
"""Compare how two recordings sound, as a list of plain differences. 0 means the same as the reference.

    ear.py REFERENCE ATTEMPT [ATTEMPT ...] [--start S --end S] [--picture OUT.png] [--json]

Each clip goes through a model of the inner ear (40 places along it, compressed the way hearing is). The measures:
  tone        average difference across the ear's 40 places while a note holds, dB
  treble      + brighter, - duller, dB (2-8 kHz against 200-1500 Hz)
  hiss        how far s, t, k and breath are from the reference's, dB
  gaps        + the quiet moments are filled in, - they are too empty, dB
  crackle     + more buzz and clicking inside held notes, - glassier, dB (30-400 flutters a second)
  waver       the same for slow beating and tremble, dB (4-30 a second)
  sides       + narrower or less doubled than the reference, - wider, points out of 100
  pitch       middle difference of the sung note, cents
  holes       ms where the reference is sounding and the attempt has dropped out
  spikes      ms where the attempt's top end shoots over anything the reference does nearby
  clicks      sudden joins or ticks, more (+) or fewer (-) than the reference
"""
import argparse, json, os, subprocess, sys
for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"): os.environ.setdefault(_k, "2")
import numpy as np, scipy.signal as ss
from scipy.linalg import solve_toeplitz
from scipy.ndimage import maximum_filter1d, median_filter, minimum_filter1d

SR, FS = 48000, 2000                      # sound, and what each place in the ear sends on
MEASURES = ("tone", "treble", "hiss", "gaps", "crackle", "waver", "sides", "pitch", "holes", "spikes", "clicks")
# What counts as one clearly audible step of each. Set with prove.py; used for the ranking only.
STEP = dict(tone=2., treble=1.5, hiss=3., gaps=3., crackle=2., waver=2., sides=8., pitch=12., holes=15., spikes=25., clicks=2.)
db = lambda x: 20*np.log10(np.maximum(x, 1e-9))
rms = lambda x: float(np.sqrt(np.mean(np.square(x))+1e-18))
erb = lambda f: 24.7*(4.37*f/1000+1)
_e = lambda f: 21.4*np.log10(.00437*f+1)
PLACES = (10**(np.linspace(_e(120), _e(12500), 40)/21.4)-1)/.00437

def load(path, start=None, end=None):
    cut = (["-ss", str(start)] if start is not None else [])+(["-t", str(end-(start or 0))] if end is not None else [])
    raw = subprocess.run(["ffmpeg", "-v", "error", *cut, "-i", str(path), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"], check=True, capture_output=True).stdout
    return np.frombuffer(raw, "<f4").reshape(-1, 2).astype("f8")

def band(x, lo, hi, order=3): return ss.sosfiltfilt(ss.butter(order, [lo, hi], "band", fs=SR, output="sos"), x, axis=0)

def loudness(x):
    """Level of the parts that are sounding, below 4 kHz, so a brighter or hissier clip isn't turned down for it."""
    y = band(x.mean(1), 120, 4000); e = np.sqrt(np.convolve(y*y, np.ones(2400)/2400, "same"))[::480]; return rms(e[e > e.max()*.18])

def level(m, lo, hi, w=720):
    y = band(m, lo, hi); return db(np.sqrt(np.maximum(ss.oaconvolve(y*y, np.hanning(w)/np.hanning(w).sum(), "same"), 0)))[::48]      # one value a ms

def line_up(ref, x, most=.25):
    """Slide the attempt onto the reference (up to most seconds) and trim or pad it to the same length."""
    a, b = (np.maximum(level(q.mean(1), 150, 6000), -60)+60 for q in (ref, x)); a, b = a-a.mean(), b-b.mean(); c = ss.correlate(a, b, "full"); lag = np.arange(len(c))-(len(b)-1); ok = np.abs(lag) <= most*1000
    k = int(lag[ok][np.argmax(c[ok])]); s = k*SR//1000; x = np.pad(x, ((max(0, s), 0), (0, 0)))[max(0, -s):]; return np.pad(x, ((0, max(0, len(ref)-len(x))), (0, 0)))[:len(ref)], k

def cochlea(x):
    """Loudness arriving at each place, FS times a second."""
    n = ss.fft.next_fast_len(len(x)+4096) if hasattr(ss, "fft") else 1 << int(np.ceil(np.log2(len(x)+4096))); X = np.fft.fft(x, n); f = np.fft.fftfreq(n, 1/SR); t = np.arange(4096)/SR; out = []; low = ss.butter(2, 770, fs=SR, output="sos")
    for c in PLACES:
        g = np.fft.fft(t**3*np.exp(-2*np.pi*1.019*erb(c)*t)*np.exp(2j*np.pi*c*t), n); y = np.abs(np.fft.ifft(X*g/np.abs(g).max()))[:len(x)]*2; out.append(np.maximum(ss.sosfilt(low, y), 1e-6)[::SR//FS]**.6)
    return np.array(out)

def clicks(x, order=24, W=2400):
    """What a smooth sound can't predict from its last samples, against the local pitch pulses, one value a ms."""
    e = np.zeros(len(x))
    for s in range(0, len(x)-W, W//2):
        z = x[s:s+W]*np.hanning(W); r = np.correlate(z, z, "full")[W-1:W+order]; r[0] = r[0]*1.0001+1e-12; a = solve_toeplitz(r[:-1], r[1:]); y = ss.lfilter(np.r_[1, -a], [1], x[max(0, s-order):s+W])[-W:]; e[s+W//4:s+3*W//4] = y[W//4:3*W//4]
    k = np.sqrt(np.maximum.reduceat(e*e, np.arange(0, len(e), 48))); return db(k/(median_filter(maximum_filter1d(k, 15), 101)+1e-5))

def sung(m, lo=60., hi=700.):
    """The sung note every 10 ms, in semitones, and how sure it is."""
    x = ss.resample_poly(m, 1, 4); fs = SR//4; W = 600; n = 2048; L = np.arange(int(fs/hi), int(fs/lo)); f, s = [], []
    for i in range(0, len(x)-2*W, fs//100):
        z = x[i:i+2*W]-x[i:i+2*W].mean(); a = np.fft.irfft(np.abs(np.fft.rfft(z*np.hanning(2*W), n))**2)[:n//2]; w = np.fft.irfft(np.abs(np.fft.rfft(np.hanning(2*W), n))**2)[:n//2]; q = a[L]/(a[0]+1e-12)/(w[L]/w[0]); top = q.max(); j = int(np.argmax(q > .93*top)); j += int(np.argmax(q[j:j+12])); 
        d = 0. if j in (0, len(L)-1) else .5*(q[j-1]-q[j+1])/(q[j-1]-2*q[j]+q[j+1]-1e-12); f.append(69+12*np.log2(fs/(L[j]+d)/440)); s.append(top)
    return np.array(f), np.array(s)

def hear(y):
    """Everything the measures need, worked out once per clip."""
    y = y/loudness(y)*.05; m = y.mean(1); E = [cochlea(y[:, k]) for k in (0, 1)]; C = (E[0]+E[1])/2
    slow = np.maximum(ss.sosfiltfilt(ss.butter(2, 40, fs=FS, output="sos"), C, axis=1)[:, ::20], 1e-4); own = ss.sosfiltfilt(ss.butter(2, 3, fs=FS, output="sos"), C, axis=1)+2e-3*C.max(); r = dict(tone=db(slow)/.6)
    for k, lo, hi in (("waver", 4, 30), ("crackle", 30, 400)): z = (ss.sosfiltfilt(ss.butter(2, [lo, hi], "band", fs=FS, output="sos"), E[0], axis=1)/own)**2; r[k] = ss.oaconvolve(z, np.ones((1, 100))/100, "same", axes=1)[:, ::20]
    n = 1 << int(np.ceil(np.log2(len(y)))); X, Y = (np.fft.fft(y[:, k], n) for k in (0, 1)); f = np.fft.fftfreq(n, 1/SR); co = []
    for c in PLACES: w = np.exp(-.5*((f-c)/(erb(c)*.6))**2); a, b = np.fft.ifft(X*w), np.fft.ifft(Y*w); co.append(np.abs(np.vdot(b, a))/np.sqrt(np.vdot(a, a).real*np.vdot(b, b).real+1e-18))
    r["sides"] = np.array(co); r["low"] = minimum_filter1d(maximum_filter1d(level(m, 150, 1500), 15), 15); r["high"] = level(m, 3500, 12000); r["clicks"] = [clicks(y[:, k]) for k in (0, 1)]; r["note"], r["sure"] = sung(m); return r

def compare(a, r, detail=False):
    """The attempt a against the reference r, both from hear()."""
    n = min(a["tone"].shape[1], r["tone"].shape[1]); base = np.percentile(r["tone"].max(0), 95)-55; A, R = (np.maximum(q["tone"][:, :n], base) for q in (a, r)); top = PLACES > 4500; mean = lambda q: 10*np.log10((10**(q/10)).mean(0))
    hissy = lambda Q: mean(Q[top]) > mean(Q[~top])-8; lv = R.max(0); hs = (hissy(R) | hissy(A)) & (np.maximum(lv, A.max(0)) > lv.max()-30); loud = (lv > lv.max()-22) & ~hs; quiet = (lv < lv.max()-22) & ~hs
    steady = loud & (np.abs(np.gradient(median_filter(lv, 5))) < 1.5); steady = steady if steady.sum() > 10 else loud
    near = np.min([np.abs(np.roll(A, k, 1)-R)+.25*abs(k) for k in range(-3, 4)], 0); out = {}
    out["tone"] = near[:, steady].mean(); D = (A-R)[:, loud]; out["treble"] = D[(PLACES > 2000) & (PLACES < 8000)].mean()-D[(PLACES > 200) & (PLACES < 1500)].mean(); out["hiss"] = near[:, hs][PLACES > 2000].mean() if hs.sum() > 2 else 0.; out["gaps"] = (A-R)[:, quiet].mean() if quiet.sum() > 2 else 0.
    for k in ("crackle", "waver"):
        q = [np.median(z[k][:, :n][:, steady], 1) for z in (a, r)]; v = 10*np.log10((q[0]+1e-6)/(q[1]+1e-6)); out[k] = np.median(v[PLACES > 1200]) if k == "crackle" else np.median(v)
    z = (PLACES > 300) & (PLACES < 9000); out["sides"] = 100*(a["sides"]-r["sides"])[z].mean()
    k = min(len(a["note"]), len(r["note"])); ok = (a["sure"][:k] > .6) & (r["sure"][:k] > .6); d = 100*(a["note"][:k]-r["note"][:k])[ok]; d = d-1200*np.round(d/1200); out["pitch"] = float(np.median(np.abs(d))) if ok.sum() > 10 else 0.
    n = min(len(a["low"]), len(r["low"])); was, now = minimum_filter1d(r["low"][:n], 50), a["low"][:n]; ref = np.percentile(r["low"], 80); H = (was > ref-12) & (now < was-10); cap = maximum_filter1d(r["high"][:n], 90); S = (a["high"][:n] > cap+7) & (a["high"][:n] > ref-24)
    tick = lambda q: [ss.find_peaks(c, height=9, distance=20)[0] for c in q["clicks"]]; ta, tr = tick(a), tick(r); out.update(holes=H.sum(), spikes=S.sum(), clicks=sum(map(len, ta))-sum(map(len, tr))); out = {k: round(float(out[k]), 2) for k in MEASURES}
    if not detail: return out
    runs = lambda q: [(round(int(i)/1000, 2), round(int(j)/1000, 2)) for i, j in zip(np.flatnonzero(np.diff(np.r_[0, q.astype(int)]) == 1), np.flatnonzero(np.diff(np.r_[q.astype(int), 0]) == -1)+1) if j-i > 5]
    return out, dict(holes=runs(H), spikes=runs(S), clicks=sorted({round(float(t)/1000, 2) for q in ta for t in q}), tone={int(c): round(float(v), 1) for c, v in zip(PLACES[::4], (A-R)[:, steady].mean(1)[::4])})

def worst(o): return sorted(((abs(v)/STEP[k], k) for k, v in o.items() if not (k == "clicks" and v < 0)), reverse=True)

def picture(clips, path):
    """Spectrum over time for every clip, then their levels on one graph: the quickest way to see holes, seams and spikes."""
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(len(clips)+2, 1, figsize=(24, 4.6*(len(clips)+2)), sharex=True)
    for a, (n, y) in zip(ax, clips):
        m = y.mean(1)/loudness(y)*.05; f, t, Z = ss.stft(m, SR, nperseg=480, noverlap=432, nfft=2048, boundary=None); a.imshow(db(np.abs(Z)), origin="lower", aspect="auto", extent=[0, len(m)/SR, 0, 24], vmin=-100, vmax=-40, cmap="magma"); a.set_ylim(0, 13); a.set_ylabel("kHz"); a.set_title(n, loc="left")
    for a, (lo, hi) in zip(ax[-2:], ((150, 1500), (3500, 12000))):
        for i, (n, y) in enumerate(clips): v = level(y.mean(1)/loudness(y)*.05, lo, hi, 480); a.plot(np.arange(len(v))/1000, v, color="k" if i == 0 else f"C{i-1}", lw=1.6 if i == 0 else 1.1, label=n)
        a.set_title(f"level, {lo} to {hi} Hz", loc="left"); a.set_ylabel("dB"); a.set_ylim(-85, -10); a.grid(alpha=.3); a.legend(loc="lower right"); a.xaxis.set_major_locator(plt.MultipleLocator(.25))
    ax[-1].set_xlabel("seconds"); plt.tight_layout(); plt.savefig(path, dpi=50); plt.close(fig)

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("reference"); p.add_argument("attempts", nargs="+"); p.add_argument("--start", type=float); p.add_argument("--end", type=float); p.add_argument("--picture"); p.add_argument("--json", action="store_true"); q = p.parse_args()
    ref = load(q.reference, q.start, q.end); R = hear(ref); clips = [("reference", ref)]
    for path in q.attempts:
        y, lag = line_up(ref, load(path, q.start, q.end)); o, d = compare(hear(y), R, True); clips.append((path.split("/")[-1], y)); w = worst(o)
        if q.json: print(json.dumps(dict(file=path, moved_ms=lag, **o, where=d, worst=[k for _, k in w[:3]]))); continue
        print(f"\n{path}  (moved {lag:+d} ms to line up)"); print("  "+"  ".join(f"{k} {v:+.1f}" for k, v in o.items())); print("  biggest differences:", ", ".join(f"{k} ({s:.1f} steps)" for s, k in w[:3]))
        for k in ("holes", "spikes", "clicks"):
            if d[k]: print(f"  {k} at", d[k][:12])
        print("  tone by pitch (Hz: dB):", d["tone"])
    if q.picture: picture(clips, q.picture); print("picture:", q.picture)
if __name__ == "__main__": main()
