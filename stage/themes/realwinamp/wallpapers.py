"""Paints the four desktop backgrounds: python3 wallpapers.py HIM HER SCRIPT. What is worth seeing is at the lower
right, where the windows leave a gap. The two photos and the script typeface are named in CREDITS.md."""
import math, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent
W, H, S = 1920, 540, 3
rng = np.random.default_rng(2001)


def face(name, px):
    return ImageFont.truetype(str(HERE.parents[1] / "fonts" / f"{name}.ttf"), px)


def noise(w, h, cell, octaves=5):
    out, much = np.zeros((h, w)), 1.
    for k in range(octaves):
        c = max(1, cell >> k)
        small = Image.fromarray((rng.random((h // c + 2, w // c + 2)) * 255).astype("u1"))
        out += much * np.asarray(small.resize(((w // c + 2) * c, (h // c + 2) * c), Image.BICUBIC))[:h, :w] / 255.
        much *= .55
    out -= out.min()
    return out / out.max()


def ramp(v, *stops):
    at = [s[0] for s in stops]
    return np.stack([np.interp(v, at, [s[1][k] for s in stops]) for k in range(3)], -1)


def picture(a):
    return Image.fromarray(np.clip(a, 0, 255).astype("u1"))


def big(w=W, h=H, mode="RGBA"):
    im = Image.new(mode, (w * S, h * S), 0)
    return im, ImageDraw.Draw(im)


def put(under, over, at=(0, 0)):
    over = over.resize((over.width // S, over.height // S), Image.LANCZOS)
    under.paste(over, at, over)


def nails():
    n, fine = noise(W, H, 160, 7), noise(W, H, 24, 4)
    a = ramp(n * .75 + fine * .25, (0, (12, 3, 3)), (.38, (52, 8, 7)), (.55, (122, 20, 14)), (.68, (168, 38, 22)), (.8, (92, 14, 12)), (1, (24, 6, 6)))
    a *= (.72 + .5 * noise(W, H, 6, 2))[..., None]
    im = picture(a)
    over, d = big()
    for _ in range(150):   # Scratches, all more or less one way.
        x, y, long, lean = rng.random() * W, rng.random() * H, 30 + rng.random() ** 3 * 500, rng.normal(.5, .12)
        tone = int(rng.choice([235, 20])), int(rng.integers(20, 110))
        d.line([(x * S, y * S), ((x + long * math.cos(lean)) * S, (y + long * math.sin(lean)) * S)], fill=(tone[0], tone[0] * 4 // 5, tone[0] * 3 // 4, tone[1]), width=int(rng.integers(1, 5)))
    # Nine nails, nine inches each, and the ruler that proves it.
    top, foot, left = 396, 498, 1652
    inch = (foot - top) / 9
    for k in range(9):
        x, lean, y0 = left + k * 25, rng.normal(0, 1.6), top + rng.normal(0, 1.5)
        at = lambda dx, y: ((x + dx + lean * (y - y0) / 160) * S, y * S)  # noqa: E731
        d.polygon([at(3, y0 + 6), at(9, y0 + 6), at(9, foot - 12), at(6, foot + 4), at(3, foot - 12)], fill=(0, 0, 0, 120))
        for dx in np.arange(-3.4, 3.4, .33):   # Round, so light on one side.
            v = 40 + 170 * math.exp(-((dx + 1.2) / 1.5) ** 2)
            end = foot - 13 + 13 * (1 - abs(dx) / 3.4)
            d.line([at(dx, y0 + 4), at(dx, end)], fill=(int(v), int(v * .80), int(v * .74), 255), width=2)
        for g in range(5):
            d.line([at(-3.4, y0 + 9 + g * 3), at(3.4, y0 + 9 + g * 3)], fill=(28, 14, 12, 210), width=2)
        d.ellipse([*at(-8, y0 - 1), *at(8, y0 + 5)], fill=(66, 48, 44, 255))
        d.ellipse([*at(-8, y0 - 3), *at(8, y0 + 3)], fill=(176, 146, 136, 255), outline=(34, 18, 16, 255), width=2)
        for _ in range(7):
            y, r = rng.uniform(y0 + 24, foot - 16), rng.uniform(1, 3)
            d.ellipse([*at(-r, y - r * 2), *at(r, y + r * 2)], fill=(134, 44, 18, 170))
    d.rectangle([1884 * S, (top - 8) * S, 1908 * S, (foot + 8) * S], fill=(196, 160, 104, 255), outline=(48, 26, 14, 255), width=3)
    for k in range(37):
        y = (top + k * inch / 4) * S
        d.line([(1884 * S, y), ((1884 + (12 if k % 4 == 0 else 5)) * S, y)], fill=(40, 20, 12, 255), width=3)
        if k % 4 == 0 and k:
            d.text((1902 * S, y - 2 * S), str(k // 4), font=face("ShareTechMono", 11 * S), fill=(40, 20, 12, 255), anchor="ms")
    put(im, over)
    # A stencil on the crate, half worn off.
    words, d = big()
    d.text((1640 * S, 356 * S), "NINE INCH NAILS", font=face("SairaSemiCondensed", 34 * S), fill=(236, 214, 200, 255), anchor="lm")
    d.text((1642 * S, 377 * S), "QTY 9   LGTH 9 IN.   RUST: YES", font=face("ShareTechMono", 13 * S), fill=(236, 200, 186, 255), anchor="lm")
    small = words.resize((W, H), Image.LANCZOS)
    small.putalpha(ImageChops.multiply(small.getchannel("A"), Image.fromarray(np.where(noise(W, H, 10, 4) > .34, 235, 90).astype("u1"))))
    im.paste(small, (0, 0), small)
    return im


def beach(him, her, script):
    y = np.linspace(0, 1, H)[:, None].repeat(W, 1)
    a = ramp(y, (0, (120, 52, 12)), (.35, (226, 128, 16)), (.62, (255, 190, 48)), (.70, (255, 226, 130)), (.701, (176, 104, 20)), (1, (92, 50, 10)))
    yy, xx = np.mgrid[0:H, 0:W]
    sun = np.hypot(xx - 1530, yy - 372)
    a += np.exp(-sun / 150)[..., None] * (90, 80, 40)
    a[sun < 62] = (255, 240, 170)
    sea = yy > 378
    shine = (np.abs(xx - 1530) < 34 + (yy - 378) * .7 + 26 * np.sin(yy * 1.9)) & (np.sin(yy * .8 + np.sin(xx * .05)) > .1) & sea
    a[sea & (sun < 62)] = (190, 112, 24)
    a[shine] = (255, 214, 104)
    im = picture(a)
    over, d = big()
    dark = (58, 26, 6, 255)
    d.rectangle([0, 384 * S, 1010 * S, 392 * S], fill=dark)   # The pier.
    for x in range(20, 1010, 62):
        d.line([(x * S, 388 * S), ((x - 8) * S, 520 * S)], fill=dark, width=5 * S)
        d.line([(x * S, 372 * S), (x * S, 388 * S)], fill=dark, width=S)
    d.line([(0, 373 * S), (1010 * S, 373 * S)], fill=dark, width=S)
    for x, y0, tall, lean in ((1290, 540, 330, 26), (1400, 560, 420, -34), (250, 560, 430, 22)):
        trunk = [(x + lean * (k / 20) ** 2, y0 - tall * k / 20) for k in range(21)]
        for p, q, k in zip(trunk, trunk[1:], range(20)):
            d.line([(p[0] * S, p[1] * S), (q[0] * S, q[1] * S)], fill=dark, width=int((9 - k * .22) * S))
        cx, cy = trunk[-1]
        for f in range(11):
            turn = math.pi * (1.0 + f / 10) + rng.normal(0, .08)
            long = 92 + rng.normal(0, 8)
            spine = [(cx + math.cos(turn) * long * t, cy + math.sin(turn) * long * .62 * t + 74 * t * t) for t in np.linspace(0, 1, 16)]
            for (px, py), t in zip(spine, np.linspace(0, 1, 16)):
                hang = 20 * math.sin(math.pi * min(1, t * .9 + .1))
                d.polygon([(px * S, (py - 2) * S), ((px + 7) * S, py * S), ((px + math.cos(turn) * 9) * S, (py + hang) * S)], fill=dark)
            d.line([(px * S, py * S) for px, py in spine], fill=dark, width=2 * S)
    put(im, over)
    # What a fan would have made: two photos, each in its own white frame, and their names. No photo is changed but
    # for the crop and the one wash of gold that lies over everything.
    for photo, crop, at, turn in ((her, (143, 8, 337, 294), (1843, 405), -3.5), (him, (222, 84, 696, 783), (1704, 407), 3)):
        shot = ImageOps.exif_transpose(Image.open(photo)).convert("RGB").crop(crop).resize((130 * S, 192 * S), Image.LANCZOS)
        gray = np.asarray(shot.convert("L")).astype(float) / 255
        shot = Image.blend(shot, picture(ramp(gray, (0, (34, 16, 2)), (.5, (206, 128, 34)), (1, (255, 238, 176)))), .42)
        card = Image.new("RGBA", (150 * S, 212 * S), 0)
        ImageDraw.Draw(card).rectangle([4 * S, 4 * S, 146 * S, 208 * S], fill=(255, 251, 238, 255))
        card.paste(shot, (10 * S, 10 * S))
        card = card.rotate(turn, Image.BICUBIC, expand=True)
        card = card.resize((card.width // S, card.height // S), Image.LANCZOS)
        x, y = at[0] - card.width // 2, at[1] - card.height // 2
        shade = Image.new("L", (W, H), 0)
        shade.paste(card.getchannel("A").point(lambda v: v * 6 // 10), (x + 4, y + 5))
        im.paste((40, 18, 2), (0, 0), shade.filter(ImageFilter.GaussianBlur(4)))
        im.paste(card, (x, y), card)
    glow, d = big(mode="L")
    name, spot = ImageFont.truetype(script, 42 * S), (1773 * S, 291 * S)
    d.text(spot, "Ryan & Marissa", font=name, fill=255, anchor="ms", stroke_width=4 * S)
    glow = glow.resize((W, H), Image.LANCZOS)
    im.paste((96, 34, 0), (0, 0), glow.filter(ImageFilter.GaussianBlur(6)))
    im.paste((112, 40, 0), (0, 0), glow)
    front, d = big(mode="L")
    d.text(spot, "Ryan & Marissa", font=name, fill=255, anchor="ms")
    fill = picture(ramp(np.linspace(0, 1, H)[:, None].repeat(W, 1), (.485, (255, 255, 236)), (.52, (255, 224, 120)), (.528, (255, 176, 24)), (.565, (255, 232, 150))))
    im.paste(fill, (0, 0), front.resize((W, H), Image.LANCZOS))
    yy, xx = np.mgrid[0:H, 0:W].astype(float)   # And a sparkle, since the program had one.
    flare = np.zeros((H, W))
    for cx, cy, r in ((1902, 312, 1.), (1646, 318, .7)):
        near = np.hypot(xx - cx, yy - cy)
        flare += r * (np.exp(-near / 3) + .8 * np.exp(-np.abs(yy - cy) / .8 - np.abs(xx - cx) / 9) + .8 * np.exp(-np.abs(xx - cx) / .8 - np.abs(yy - cy) / 9))
    return picture(np.asarray(im).astype(float) + flare[..., None] * 230)


def dolphin():
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    a = ramp(yy / H, (0, (2, 6, 34)), (.5, (8, 44, 128)), (.695, (70, 160, 255)), (.70, (4, 24, 92)), (1, (2, 8, 40)))
    stars = rng.random((H, W)) > .9988
    a[stars & (yy < 300)] = (190, 220, 255)
    deep = np.maximum(yy - 378, .5)   # A floor of light, off to the horizon.
    lines = np.minimum(np.abs((xx - 1500) / deep * 1.1 % 1 - .5), 1) > .5 - .02 - .3 / deep
    rows = np.abs((900 / deep) % 1 - .5) > .5 - np.minimum(.45, 14 / deep ** 1.3)
    a[(lines | rows) & (yy > 380)] += (36, 110, 190)
    for cx, cy, r in ((1652, 384, 16), (1100, 300, 60), (640, 400, 40), (1900, 484, 17)):   # Glass balls, of course.
        dx, dy = (xx - cx) / r, (yy - cy) / r
        q = dx * dx + dy * dy
        z = np.sqrt(np.maximum(0, 1 - q))
        lit = np.clip(-.5 * dx - .6 * dy + .62 * z, 0, 1)
        ball = ramp(np.clip(.25 + .5 * lit + .35 * (1 - z) ** 2, 0, 1), (0, (4, 22, 90)), (.5, (40, 128, 240)), (1, (200, 236, 255))) + (lit ** 26)[..., None] * 255
        a[q < 1] = ball[q < 1]
    im = picture(a)
    # The caller. An outline through these points, light from above, and a flip phone at its ear.
    back = [(1676, 442), (1700, 404), (1738, 372), (1782, 352), (1822, 348), (1848, 356), (1866, 372), (1880, 381), (1902, 390), (1905, 397), (1899, 402), (1874, 403)]
    belly = [(1852, 410), (1826, 416), (1792, 420), (1752, 432), (1718, 452), (1696, 474)]
    tail = [(1690, 490), (1664, 505), (1672, 484), (1668, 470), (1646, 462), (1660, 450)]
    def smooth(pts):  # noqa: E306
        out = []
        for k in range(len(pts)):
            p = [np.array(pts[(k + j) % len(pts)], float) for j in (-1, 0, 1, 2)]
            for t in np.linspace(0, 1, 9)[:-1]:
                out.append(tuple(.5 * (2 * p[1] + (p[2] - p[0]) * t + (2 * p[0] - 5 * p[1] + 4 * p[2] - p[3]) * t ** 2 + (3 * p[1] - p[0] - 3 * p[2] + p[3]) * t ** 3)))
        return out
    mask, m = big(mode="L")
    m.polygon([(x * S, y * S) for x, y in smooth(back + belly + tail)], fill=255)
    m.polygon([(x * S, y * S) for x, y in smooth([(1768, 362), (1762, 330), (1744, 316), (1786, 326), (1806, 352)])], fill=255)
    shape = mask.resize((W, H), Image.LANCZOS)
    inside = np.asarray(shape).astype(float) / 255
    light = np.asarray(Image.fromarray((np.clip(inside, 0, 1) * 255).astype("u1")).filter(ImageFilter.GaussianBlur(13))).astype(float) / 255
    up = np.gradient(light, axis=0) * 26
    pale = np.clip((yy - (404 + (1860 - xx) * .10 + ((1860 - xx) / 60) ** 2 * 2.2)) / 7, 0, 1)
    skin = ramp(np.clip(.36 + up * .62, 0, 1), (0, (14, 44, 116)), (.5, (62, 132, 220)), (1, (212, 238, 255)))
    skin = skin * (1 - pale[..., None] * .75) + np.array((206, 228, 250)) * pale[..., None] * .75 * (.65 + .35 * np.clip(.7 + up, 0, 1))[..., None]
    caller = Image.fromarray(np.clip(np.dstack([skin, inside * 255]), 0, 255).astype("u1"))
    over, d = big()
    p = lambda *pts: [(x * S, y * S) for x, y in pts]  # noqa: E731
    d.polygon(p(*smooth([(1800, 412), (1788, 440), (1768, 456), (1774, 432), (1776, 414)])), fill=(34, 88, 176, 255), outline=(12, 40, 104, 255), width=2)
    d.line(p((1903, 396), (1884, 397), (1868, 394), (1858, 388)), fill=(16, 46, 112, 255), width=4)
    d.ellipse([*p((1849, 374))[0], *p((1857, 382))[0]], fill=(6, 14, 40, 255))
    d.ellipse([*p((1851, 375))[0], *p((1854, 378))[0]], fill=(255, 255, 255, 255))
    d.polygon(p((1816, 356), (1826, 352), (1843, 380), (1833, 385)), fill=(196, 206, 222, 255), outline=(30, 44, 80, 255), width=3)   # The phone.
    d.polygon(p((1833, 385), (1843, 380), (1858, 401), (1850, 407)), fill=(156, 170, 196, 255), outline=(30, 44, 80, 255), width=3)
    d.line(p((1817, 355), (1810, 336)), fill=(210, 222, 240, 255), width=5)
    d.ellipse([*p((1807, 332))[0], *p((1812, 337))[0]], fill=(255, 255, 255, 255))
    for k in range(3):
        d.arc([*p((1794 - k * 7, 320 - k * 7))[0], *p((1824 + k * 7, 350 + k * 7))[0]], 190, 262, fill=(200, 236, 255, 230 - 60 * k), width=5)
    caller = Image.alpha_composite(caller, over.resize((W, H), Image.LANCZOS)).crop((1620, 306, 1920, 510)).resize((246, 167), Image.LANCZOS)
    im.paste(caller, (1674, 344), caller)
    fit = lambda x, y: (1674 + (x - 1620) * .82, 344 + (y - 306) * .82)  # noqa: E731
    flare = np.zeros((H, W, 3))
    for (cx, cy, r, much) in ((*fit(1809, 334), 4, 1.), (*fit(1809, 334), 38, .5), (*fit(1730, 372), 12, .13), (*fit(1684, 418), 18, .12)):
        flare += (np.exp(-np.hypot(xx - cx, yy - cy) / r) * much)[..., None] * (200, 226, 255)
    cx, cy = fit(1809, 334)
    flare += (np.exp(-np.abs(yy - cy) / 1.4) * np.exp(-np.abs(xx - cx) / 60))[..., None] * (170, 206, 255)
    return picture(np.asarray(im).astype(float) + flare)


def visitors():
    """One small tile, repeated, as on every home page of the time."""
    T = 72
    tile, d = big(T, T)
    d.rectangle([0, 0, T * S, T * S], fill=(9, 74, 30, 255))
    for x, y in ((8, 10), (62, 8), (10, 60), (60, 50), (36, 4)):
        d.line([((x - 3) * S, y * S), ((x + 3) * S, y * S)], fill=(92, 220, 120, 255), width=S)
        d.line([(x * S, (y - 3) * S), (x * S, (y + 3) * S)], fill=(92, 220, 120, 255), width=S)
    head = [(36 + 17 * math.cos(t) * (1 - .30 * max(0, math.sin(t))), 34 + 21 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 60)]
    flat = lambda pts, dx=0., dy=0.: [((x + dx) * S, (y + dy) * S) for x, y in pts]  # noqa: E731
    d.polygon(flat(head, 2, 2), fill=(3, 36, 14, 255))
    d.polygon(flat(head), fill=(52, 201, 84, 255), outline=(4, 48, 18, 255), width=4)
    d.ellipse([25 * S, 16 * S, 38 * S, 23 * S], fill=(150, 246, 164, 255))
    for side in (-1, 1):   # Tinted lenses, since this is the year 2000.
        d.ellipse([(36 + side * 8.4 - 8) * S, 27 * S, (36 + side * 8.4 + 8) * S, 40 * S], fill=(4, 22, 10, 255), outline=(206, 255, 206, 255), width=3)
        d.line([((36 + side * 8.4 - 4) * S, 31 * S), ((36 + side * 8.4) * S, 29.6 * S)], fill=(220, 255, 220, 255), width=4)
    d.arc([31 * S, 43 * S, 42 * S, 51 * S], 15, 150, fill=(4, 48, 18, 255), width=5)
    d.line([(18.5 * S, 32 * S), (14 * S, 24 * S), (17 * S, 11 * S), (30 * S, 9 * S)], fill=(4, 48, 18, 255), width=4)   # Headphones.
    d.arc([17 * S, 8 * S, 55 * S, 46 * S], 180, 360, fill=(14, 40, 20, 255), width=9)
    for x in (18, 54):
        d.rounded_rectangle([(x - 4) * S, 26 * S, (x + 4) * S, 40 * S], 3 * S, fill=(14, 40, 20, 255), outline=(120, 240, 140, 255), width=3)
    small = tile.resize((T, T), Image.LANCZOS).convert("RGB")
    im = Image.new("RGB", (W, H))
    for y in range(0, H, T):
        for x in range(0, W, T):
            im.paste(small, (x + W % T - T, y))
            im.paste(small, (x + W % T, y))
    return im


for name, im in (("nails", nails()), ("beach", beach(*sys.argv[1:4])), ("dolphin", dolphin()), ("visitors", visitors())):
    im.save(HERE / f"{name}.webp", quality=90, method=6)
