"""Four tree crowns seen a little from above: which way each spray of leaves faces, how open it lies, and its broken outline."""
import numpy as np
from PIL import Image
n, ss = 256, 3
def crown(seed):
    rng = np.random.default_rng(seed); N = n * ss; ax = (np.arange(N) + .5) / N * 2.12 - 1.06
    best = np.full((N, N), -9.0); pic = np.zeros((N, N, 3)); pic[..., :2] = .5; tilt = np.radians(20)
    boughs = []
    while len(boughs) < 34:                               # Boughs reach out unevenly, so sky shows between them.
        d = rng.normal(size=3); d /= np.linalg.norm(d)
        if d[1] > -.45: boughs.append((d * rng.uniform(.38, .78) * [1.0, .82, 1.0], rng.uniform(.17, .30), rng.uniform(.75, 1.15)))
    for c, r, light in boughs:
        for _ in range(int(900 * r * r) + 40):            # Sprays of leaves lie on each bough like shingles.
            d = rng.normal(size=3); d /= np.linalg.norm(d); p = c + d * r * rng.uniform(.78, 1.22) * [1.1, .8, 1.1]
            y, z = p[1] * np.cos(tilt) + p[2] * np.sin(tilt) * .35, p[2] * np.cos(tilt) + p[1] * np.sin(tilt)
            a, long = rng.uniform(0, np.pi), rng.uniform(.026, .058); thin = long * rng.uniform(.35, .7)
            i0, i1 = np.searchsorted(ax, [p[0] - long, p[0] + long]); j0, j1 = np.searchsorted(ax, [-y - long, -y + long])
            X, Y = np.meshgrid(ax[i0:i1] - p[0], ax[j0:j1] + y); u, v = X * np.cos(a) + Y * np.sin(a), Y * np.cos(a) - X * np.sin(a)
            ok = ((u / long) ** 2 + (v / thin) ** 2 < 1) & (z + long > best[j0:j1, i0:i1])
            whole = p / (np.linalg.norm(p) + 1e-6); m = .55 * d + .6 * whole + .45 * rng.normal(size=3); m /= np.linalg.norm(m)
            hull = np.linalg.norm(p / [1.0, .85, 1.0]); open_ = np.clip((hull - .30) / .65, 0, 1) * np.clip(.60 + .55 * p[1] + .30 * d[1], .10, 1) * light * rng.uniform(.65, 1.25)
            best[j0:j1, i0:i1][ok] = z + long; pic[j0:j1, i0:i1][ok] = [m[0] * .5 + .5, m[1] * .5 + .5, open_]
    solid = (best > -8).astype(float)[..., None]; cell = lambda q: q.reshape(n, ss, n, ss, -1).mean((1, 3)); w = cell(solid); body = cell(pic * solid) / np.maximum(w, 1e-3)
    body[w[..., 0] < .02] = [.5, .5, .15]; return np.concatenate([body, w], -1)
if __name__ == "__main__":
    from geo import TO
    a = np.vstack([np.hstack([crown(1), crown(2)]), np.hstack([crown(3), crown(4)])])
    Image.fromarray((255 * np.clip(a, 0, 1)).astype("u1"), "RGBA").save(TO + "leaves.webp", quality=82, alpha_quality=70, method=6, exact=True)
