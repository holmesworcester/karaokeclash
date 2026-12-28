"""A palette knife. Each slab has a load of paint that thins out toward its end, streaks that run along it, and
ridges where the paint was squeezed out at the sides. Light falls on all of it from the upper left."""
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates


def noise(shape, size, seed, wrap=False):
    """Smooth noise from 0 to 1 with blobs of `size` (rows, columns)."""
    n = np.random.default_rng(seed).random(shape).astype("f4")
    n = gaussian_filter(n, size, mode=["reflect", "wrap" if wrap else "reflect"])
    lo, hi = np.percentile(n, [1, 99])
    return np.clip((n - lo) / (hi - lo), 0, 1)


STREAKS = noise((512, 96), (.8, 14), 3) * .6 + noise((512, 96), (4, 20), 4) * .4   # Across the knife, then along it.
WEAVE = noise((512, 512), (.9, .9), 5)


class Canvas:
    """`wrap` makes a strip whose ends meet."""

    def __init__(self, wide, high, tone, seed, wrap=False):
        self.wide, self.high, self.wrap = wide, high, wrap
        self.tone = np.full((high, wide), tone, "f4")
        self.accent = np.zeros((high, wide), "f4")      # -1 cool, 0 the mic's own, 1 warm.
        self.height = np.zeros((high, wide), "f4")
        self.order = np.full((high, wide), .95, "f4")   # When this paint arrives, from 0 to 1.
        self.cover = np.zeros((high, wide), "f4")
        self.pick = np.random.default_rng(seed)

    def slab(self, a, b, wide, tone, accent=0., bow=0., load=.9, seed=0, when=0., takes=0., fresh=1.):
        a, b = np.asarray(a, "f4"), np.asarray(b, "f4")
        mid, half = (a + b) / 2, max(np.hypot(*(b - a)) / 2, 1.)
        dx, dy = (b - a) / 2 / half
        far_x = abs(dx) * half + abs(dy) * wide + abs(bow) * half + 2
        far_y = abs(dy) * half + abs(dx) * wide + abs(bow) * half + 2
        x0, x1 = int(mid[0] - far_x), int(mid[0] + far_x) + 2
        y0, y1 = max(0, int(mid[1] - far_y)), min(self.high, int(mid[1] + far_y) + 2)
        if not self.wrap:
            x0, x1 = max(0, x0), min(self.wide, x1)
        if x1 <= x0 or y1 <= y0:
            return
        rng = np.random.default_rng(seed)
        y, x = np.mgrid[y0:y1, x0:x1].astype("f4")
        u = ((x - mid[0]) * dx + (y - mid[1]) * dy) / half
        v = ((y - mid[1]) * dx - (x - mid[0]) * dy) / (wide / 2) - bow * half * 2 / wide * (1 - u * u) + bow * half / wide
        row = rng.integers(0, 380)
        streak = map_coordinates(STREAKS, [row + (v + 1.2) * min(60, wide * .6), (u + 1.2) * 30 + rng.integers(0, 20)], order=1, mode="reflect")
        ends = 1 - .42 * map_coordinates(STREAKS, [row + 90 + (v + 1.2) * 14, np.full_like(u, 40.)], order=1, mode="reflect")
        sides = 1 - .16 * map_coordinates(STREAKS, [np.full_like(v, float(row)), (u + 1.2) * 38], order=1, mode="reflect")
        inside = np.clip((ends - np.where(u > 0, u, -u * .82)) * half / 1.6, 0, 1) * np.clip((sides - np.abs(v)) * wide / 2 / 1.1, 0, 1)
        # Toward the end the knife runs dry and skips over the weave.
        dry = np.clip((u + 1) / 2, 0, 1) ** 1.6 * (1.25 - load)
        weave = WEAVE[np.ix_(np.arange(y0, y1) % 512, np.arange(x0, x1) % 512)]
        inside *= np.clip((streak * .55 + weave * .45 + .52 - dry * 1.35 - .25 * (1 - load)) * 5, 0, 1)
        ridge = np.clip(1 - np.abs(np.abs(v) - .84 * sides) / .14, 0, 1) * (.4 + .6 * streak)
        lip = np.clip(1 - np.abs(u - .8 * ends) / .08, 0, 1) * .8
        body = .35 + .65 * streak + .8 * np.maximum(ridge, lip * load)
        at = np.ix_(np.arange(y0, y1), np.arange(x0, x1) % self.wide)
        mix = lambda old, new: old[at] * (1 - inside) + new * inside
        self.tone[at] = mix(self.tone, tone + (streak - .5) * .2)
        self.accent[at] = mix(self.accent, accent * (.55 + .75 * streak if abs(accent) < 1 else 1))
        self.height[at] = self.height[at] * (1 - .8 * inside) + body * inside * load
        self.order[at] = np.where(inside > .4, when + takes * np.clip((u + 1) / 2, 0, 1), self.order[at])
        self.cover[at] = np.maximum(self.cover[at], inside)

    def ground(self, shape, tone, accent):
        """Thin paint in the shape of a woodcut, modelled a little by the light."""
        gy, gx = np.gradient(gaussian_filter(shape, 13))
        light = np.clip(.46 + (gx * .7 + gy) * 9, .1, .9)
        self.tone = np.clip(light * tone, 0, 1)
        self.accent = accent - .5 * np.clip(.35 - light, 0, 1)
        weave = WEAVE[np.ix_(np.arange(self.high) % 512, np.arange(self.wide) % 512)]
        blobs = noise((self.high, self.wide), (9, 26), 12, self.wrap)
        self.cover = shape * np.clip(.35 + 2.2 * blobs + weave * .5, 0, 1)
        self.height = shape * weave * .22

    def warp(self, far, size, seed):
        """Wet paint is never quite straight."""
        y, x = np.mgrid[:self.high, :self.wide].astype("f4")
        dx, dy = ((noise((self.high, self.wide), (size, size), seed + k) - .5) * 2 * far for k in (0, 1))
        for name in ("tone", "accent", "height", "order", "cover"):
            setattr(self, name, map_coordinates(getattr(self, name), [y + dy, x + dx], order=1, mode="nearest"))

    def lit(self, strong=1.):
        """Tone with the light in it."""
        h = gaussian_filter(self.height, .7, mode=["nearest", "wrap" if self.wrap else "nearest"])
        gy, gx = np.gradient(h)
        shine = np.clip((gx * .7 + gy * .75) * strong, -.45, .55)
        return np.clip(self.tone + shine * (.32 + .5 * self.tone), 0, 1)

    def picture(self, strong=1., alpha=None):
        """Red and green: tone. Blue: accent, with .5 for none. Alpha: cover, or whatever is given."""
        tone = self.lit(strong)
        return Image.merge("RGBA", [Image.fromarray((np.clip(it, 0, 1) * 255).astype("u1")) for it in
                                    (tone, tone, .5 + .5 * np.clip(self.accent, -1, 1), self.cover if alpha is None else alpha)])
