"""Known faults, each from barely there to blatant, for testing whether a listening measure notices them."""
import numpy as np, scipy.signal as ss
from ear import SR, band, rms
def shelf(x, f, gain): X = np.fft.rfft(x, axis=0); q = np.fft.rfftfreq(len(x), 1/SR); return np.fft.irfft(X*(10**(gain/20*np.clip(np.log2(np.maximum(q, 1)/f)+.5, 0, 1)))[:, None], len(x), axis=0)
def seconds(x): return len(x)/SR
def loudest(x, n):
    """n moments spread over the clip where it is sounding."""
    e = np.convolve(x.mean(1)**2, np.ones(4800)/4800, "same"); out = []
    for i in range(n): a, b = int(len(x)*(i+.15)/n), int(len(x)*(i+.85)/n); out.append(a+int(np.argmax(e[a:b])))
    return out
def dropout(x, ms):
    y = x.copy(); w = int(ms*SR/1000); r = 96
    for c in loudest(x, 3): g = np.ones(len(x)); g[c-w//2:c+w//2] = 0; y *= np.convolve(g, np.ones(r)/r, "same")[:, None]
    return y
def tick(x, size):
    y = x.copy(); pk = np.percentile(np.abs(x), 99.5)
    for c in loudest(x, 4): y[c:c+3] += size*pk*np.array([1, -.8, .3])[:, None]
    return y
def splice(x, ms):
    """A join that skips a little, the way a bad edit does."""
    y = x.copy()
    for c in loudest(x, 4): k = int(ms*SR/1000); y[c:] = np.r_[y[c+k:], y[-k:]]
    return y
def chorus(x, amount):
    t = np.arange(len(x))/SR; out = []
    for k, (c, d) in enumerate(((1, .012), (-1, .024))): n = np.arange(len(x)); p = n-(d+.0035*np.sin(2*np.pi*.6*t+k*2.))*SR; out.append(x[:, k]+amount*np.interp(p, n, x[:, k], 0, 0))
    return np.stack(out, 1)
def pulse(x, k):
    """Sharpen every pitch pulse and hollow out what is between them."""
    hi = ss.sosfiltfilt(ss.butter(2, 900, "high", fs=SR, output="sos"), x, axis=0); m = hi.mean(1); e = np.abs(ss.hilbert(m)); a = np.sqrt(ss.oaconvolve(m*m, np.ones(960)/960, "same")+1e-10); g = np.clip(e/a, .05, 3)**k; z = hi*g[:, None]; return x-hi+z*rms(hi)/rms(z)
def tremble(x, d): return x*(1+d*np.sin(2*np.pi*9*np.arange(len(x))/SR))[:, None]
def room(x, amount): n = int(.5*SR); h = np.random.default_rng(1).standard_normal((n, 2))*np.exp(-np.arange(n)/SR/.09)[:, None]; h /= np.sqrt((h**2).sum(0)); return x+amount*np.stack([ss.oaconvolve(x[:, k], h[:, k])[:len(x)] for k in (0, 1)], 1)
def repitch(x, cents): r = 2**(cents/1200); n = np.arange(len(x)); return np.stack([np.interp((n-len(x)/2)*r+len(x)/2, n, x[:, k], 0, 0) for k in (0, 1)], 1)
def hiss_off(x, gain):
    y = band(x, 3500, 16000, 2); m = np.sqrt(ss.oaconvolve(y.mean(1)**2, np.ones(720)/720, "same")+1e-14); l = np.sqrt(ss.oaconvolve(band(x.mean(1), 150, 3000)**2, np.ones(720)/720, "same")+1e-14); w = ss.oaconvolve((m > l*.9).astype(float), np.ones(480)/480, "same"); return x+y*(10**(gain/20)-1)*np.clip(w, 0, 1)[:, None]
def burst(x, size):
    y = x.copy(); r = np.random.default_rng(2); n = int(.03*SR)
    for c in loudest(x, 3): y[c:c+n] += band(np.pad(r.standard_normal((n, 2)), ((2000, 2000), (0, 0))), 4000, 14000)[2000:-2000]*np.hanning(n)[:, None]*size*rms(x)
    return y
FAULTS = dict(   # name: (what does it, strengths, the measure that should notice, which way it should go)
 dull=(lambda x, v: shelf(x, 2500, -v), (1, 3, 6, 12), "treble", -1), harsh=(lambda x, v: shelf(x, 2500, v), (1, 3, 6, 12), "treble", 1),
 weak_consonants=(lambda x, v: hiss_off(x, -v), (3, 6, 12, 24), "hiss", 1), room=(room, (.05, .12, .25, .5), "gaps", 1), crackle=(pulse, (.15, .4, .8, 1.5), "crackle", 1), tremble=(tremble, (.05, .12, .25, .5), "waver", 1),
 chorus=(chorus, (.1, .25, .5, .9), "sides", -1), narrowed=(lambda x, v: x*(1-v)+x.mean(1, keepdims=True)*v, (.2, .45, .7, 1.), "sides", 1), out_of_tune=(repitch, (8, 20, 45, 90), "pitch", 1),
 dropout=(dropout, (15, 30, 60, 120), "holes", 1), stray_hiss=(burst, (.15, .4, 1., 2.5), "spikes", 1), ticks=(tick, (.08, .2, .5, 1.), "clicks", 1), bad_joins=(splice, (1.3, 2.7, 5.3, 9.1), "clicks", 1))
HARMLESS = dict(turned_down=lambda x: x*.5, moved_2_ms=lambda x: np.roll(x, 96, 0), faint_noise=lambda x: x+np.random.default_rng(4).standard_normal(x.shape)*rms(x)*1e-3, half_db_brighter=lambda x: shelf(x, 2500, .5), resaved=lambda x: np.round(x*32767*.7/np.abs(x).max())/32767)
