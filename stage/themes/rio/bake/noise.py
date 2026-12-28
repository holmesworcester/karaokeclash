"""One tile of soft noise that repeats, for clouds, waves and mist."""
import numpy as np
from PIL import Image
from geo import TO
n = 512; rng = np.random.default_rng(11)
fx, fy = np.fft.fftfreq(n)[:, None] * n, np.fft.fftfreq(n)[None] * n
f = np.hypot(fx, fy); f[0, 0] = 1
def field(p, lo): 
    a = np.fft.ifft2(np.fft.fft2(rng.normal(size=(n, n))) * f ** -p * (f >= lo)).real; return (a - a.mean()) / a.std()
a = field(1.75, 3) + .25 * field(1.2, 12)
a = np.argsort(np.argsort(a.ravel())).reshape(n, n) / (n * n - 1)     # Every grey equally often, so a threshold is a share of sky.
Image.fromarray((a * 255).astype("u1")).save(TO + "noise.webp", quality=82, method=6)
# Which way small waves lean, for the water.
m = 256; fx, fy = np.fft.fftfreq(m)[:, None] * m, np.fft.fftfreq(m)[None] * m; f = np.hypot(fx * 1.25, fy); f[0, 0] = 1
h = np.fft.ifft2(np.fft.fft2(rng.normal(size=(m, m))) * f ** -1.55 * (f > 3) * np.exp(-(f / 60) ** 2)).real
dx, dy = np.roll(h, -1, 1) - np.roll(h, 1, 1), np.roll(h, -1, 0) - np.roll(h, 1, 0)
s = 1 / (3.2 * dx.std()); pic = np.stack([dx * s, dy * s, np.zeros_like(dx)], -1) * .5 + .5
Image.fromarray((255 * np.clip(pic, 0, 1)).astype("u1")).save(TO + "waves.webp", quality=92, method=6)
