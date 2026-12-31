#!/usr/bin/env python3
"""Draws the kitten chorus props: a milk crate full of records, and a barking dog's head and jaw.

    python3 props.py        writes props/crate.png, props/dog.png and
                           props/jaw.png beside this file
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

OUT = Path(__file__).with_name("props")
K = 3  # Drawn large and shrunk, for smooth edges.
rng = np.random.default_rng(7)


def canvas(w, h):
    return Image.new("RGBA", (w * K, h * K))


def scaled(points):
    return [(x * K, y * K) for x, y in points]


def box(*b):
    return [v * K for v in b]


def smooth(points, times=3):
    """Round off a polygon's corners."""
    for _ in range(times):
        pairs = zip(points, points[1:] + points[:1])
        points = [(a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u) for a, b in pairs for u in (.25, .75)]
    return points


def shade(layer, top, bottom, noise=4.0):
    """Light from above over whatever is painted on a layer, with a little grain."""
    a = np.array(layer).astype("f4")
    ys = np.nonzero(a[..., 3].any(1))[0]
    if len(ys):
        ramp = np.interp(np.arange(a.shape[0]), [ys[0], ys[-1]], [top, bottom])
        a[..., :3] *= ramp[:, None, None]
        a[..., :3] += rng.normal(0, noise, a.shape[:2])[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype("u1"), "RGBA")


def paint(base, draw, top=1.12, bottom=.82, blur=0.0, noise=4.0):
    layer = Image.new("RGBA", base.size)
    draw(ImageDraw.Draw(layer))
    layer = shade(layer, top, bottom, noise)
    if blur:
        layer = layer.filter(ImageFilter.GaussianBlur(blur * K))
    base.alpha_composite(layer)


def shadow(base, points, blur, strength):
    layer = Image.new("RGBA", base.size)
    ImageDraw.Draw(layer).polygon(scaled(points), fill=(0, 0, 0, strength))
    base.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur * K)))


def vinyl(base, cx, cy, r, label):
    """A record: black, finely grooved, with two bright sheens and a paper label."""
    size = base.size[0], base.size[1]
    yy, xx = np.mgrid[0:size[1], 0:size[0]].astype("f4")
    dx, dy = xx - cx * K, yy - cy * K
    d = np.hypot(dx, dy) / K
    angle = np.arctan2(dy, dx)
    groove = 3.0 * np.sin(d * 2.6) + 2.0 * np.sin(d * .9)
    sheen = 70 * np.maximum(0, np.cos(angle * 2 + 2.1)) ** 14
    value = 17 + groove + sheen * np.clip((d - r * .36) / 8, 0, 1)
    value = np.where((d > r * .36) & (d < r * .40), 30, value)
    a = np.zeros((size[1], size[0], 4), "f4")
    a[..., 0], a[..., 1], a[..., 2] = value, value, value + 4
    a[d < r * .34, :3] = label
    a[(d < r * .34) & (d > r * .31), :3] = np.array(label) * .7
    a[d < r * .035, :3] = 220
    a[..., 3] = np.clip((r - d) * 2, 0, 1) * 255
    base.alpha_composite(Image.fromarray(np.clip(a, 0, 255).astype("u1"), "RGBA"))


def sleeve(base, x, y, w, h, lean, art):
    """One LP sleeve standing in the crate: card, printed cover, worn edges."""
    layer = Image.new("RGBA", (w * K, h * K))
    d = ImageDraw.Draw(layer)
    paper, ink, spot, kind = art
    d.rectangle(box(0, 0, w, h), fill=paper)
    if kind == 0:    # A sun over stripes.
        d.ellipse(box(w * .2, h * .12, w * .8, h * .12 + w * .6), fill=spot)
        for k in range(5):
            d.rectangle(box(0, h * (.5 + .08 * k), w, h * (.53 + .08 * k)), fill=ink)
    elif kind == 1:  # Big blocks.
        d.rectangle(box(w * .08, h * .08, w * .92, h * .34), fill=ink)
        d.polygon(scaled([(w * .1, h * .9), (w * .5, h * .4), (w * .9, h * .9)]), fill=spot)
    elif kind == 2:  # A target.
        for k, colour in enumerate((ink, spot, ink, spot)):
            r = w * (.42 - .1 * k)
            d.ellipse(box(w / 2 - r, h * .4 - r, w / 2 + r, h * .4 + r), fill=colour)
    else:            # A diagonal band.
        d.polygon(scaled([(0, h * .55), (w, h * .1), (w, h * .34), (0, h * .79)]), fill=spot)
        d.rectangle(box(w * .1, h * .1, w * .55, h * .17), fill=ink)
    d.rectangle(box(0, 0, w, h), outline=(255, 252, 240, 190), width=K * 2)
    d.rectangle(box(w - 4, 0, w, h), fill=(0, 0, 0, 90))
    layer = shade(layer, 1.08, .7, 6).rotate(lean, Image.Resampling.BICUBIC, expand=True)
    at = (int(x * K - layer.width / 2), int(y * K - layer.height))
    dark = Image.new("RGBA", base.size)
    dark.paste((0, 0, 0, 120), (at[0] + 8 * K, at[1] + 4 * K), layer)
    base.alpha_composite(dark.filter(ImageFilter.GaussianBlur(5 * K)))
    base.alpha_composite(layer, at)


def crate():
    W, H = 640, 520
    img = canvas(W, H)
    plastic, lit, deep = (30, 92, 190, 255), (92, 156, 238, 255), (12, 42, 98, 255)
    left, right, top, low = 70, 570, 250, 500
    # The far wall, seen over the near one.
    paint(img, lambda d: d.polygon(scaled([(left + 34, top - 46), (right - 34, top - 46), (right - 12, top + 40),
                                           (left + 12, top + 40)]), fill=deep))
    paint(img, lambda d: d.rounded_rectangle(box(left + 30, top - 56, right - 30, top - 34), 8 * K, fill=plastic))
    arts = [((226, 62, 74), (30, 22, 40), (250, 196, 60), 0), ((238, 226, 196), (40, 70, 92), (222, 96, 44), 1),
            ((24, 30, 46), (80, 200, 190), (240, 86, 150), 3), ((244, 186, 48), (52, 28, 60), (232, 240, 236), 2),
            ((96, 62, 150), (240, 230, 210), (90, 220, 140), 0), ((36, 120, 112), (250, 238, 214), (248, 120, 90), 3),
            ((232, 232, 228), (20, 20, 24), (200, 40, 48), 2), ((40, 44, 120), (246, 210, 90), (110, 190, 244), 1)]
    # The inside of the crate, so that the openings look into it and not through it.
    paint(img, lambda d: d.polygon(scaled([(left + 12, top + 30), (right - 12, top + 30), (right - 30, low),
                                           (left + 30, low)]), fill=deep), 1.0, .7)
    vinyl(img, 232, 132, 112, (216, 52, 60))
    for k, art in enumerate(arts):
        x = 182 + k * 40 + rng.integers(-4, 5)
        sleeve(img, x, 484, 196 - 10 * (k % 3), 326 + int(rng.integers(-22, 16)), float(rng.uniform(-7, 7)), art)
        if k == 5:
            vinyl(img, 438, 150, 104, (238, 170, 40))
            sleeve(img, 466, 488, 172, 266, -3.0, arts[1])
    # The near wall: moulded plastic with square openings, so the records show through.
    wall = Image.new("RGBA", img.size)
    d = ImageDraw.Draw(wall)
    d.polygon(scaled([(left, top), (right, top), (right - 18, low), (left + 18, low)]), fill=plastic)
    holes = Image.new("L", img.size, 0)
    cut = ImageDraw.Draw(holes)
    cols, rows = 7, 3
    for r in range(rows):
        y0 = top + 66 + r * 55
        inset = 18 * (y0 - top) / (low - top)
        lo, hi = left + 40 + inset, right - 40 - inset
        step = (hi - lo) / cols
        for c in range(cols):
            x0 = lo + c * step + 7
            x1 = lo + (c + 1) * step - 7
            d.rounded_rectangle(box(x0 - 3, y0 - 3, x1 + 3, y0 + 41), 9 * K, fill=deep)
            d.rounded_rectangle(box(x0 - 2, y0 + 1, x1 + 4, y0 + 43), 9 * K, outline=lit, width=2 * K)
            cut.rounded_rectangle(box(x0 + 1, y0 + 2, x1 - 1, y0 + 36), 6 * K, fill=255)
    wall.putalpha(ImageChops.subtract(wall.getchannel("A"), holes))
    img.alpha_composite(shade(wall, 1.15, .72, 3))
    # Rim with hand holds, corner posts and the foot.
    def rim(d):
        d.rounded_rectangle(box(left - 14, top - 10, right + 14, top + 46), 14 * K, fill=plastic)
        d.rounded_rectangle(box(left - 14, top - 10, right + 14, top + 4), 7 * K, fill=lit)
        d.rounded_rectangle(box(250, top + 13, 390, top + 33), 10 * K, fill=deep)
        for x in (left - 6, right - 26):
            d.polygon(scaled([(x, top + 30), (x + 32, top + 30), (x + (26 if x < 300 else 14), low),
                              (x + (18 if x < 300 else 6), low)]), fill=plastic)
        d.rounded_rectangle(box(left + 8, low - 18, right - 8, low + 12), 9 * K, fill=plastic)
        for x in range(left + 40, right - 30, 46):
            d.rectangle(box(x, low - 8, x + 20, low + 2), fill=deep)
    paint(img, rim, 1.18, .7)
    ImageDraw.Draw(img).line(scaled([(left - 8, top - 6), (right + 8, top - 6)]), fill=(190, 220, 255, 190), width=3 * K)
    return img.resize((W, H), Image.Resampling.LANCZOS)


def fur(base, mask_points, colour, many, length):
    """Short strokes across a shape, growing outward from the middle of the face."""
    mask = Image.new("L", base.size, 0)
    ImageDraw.Draw(mask).polygon(scaled(mask_points), fill=255)
    layer = Image.new("RGBA", base.size)
    d = ImageDraw.Draw(layer)
    ys, xs = np.nonzero(np.array(mask))
    for k in rng.integers(0, len(xs), many):
        x, y = xs[k] / K, ys[k] / K
        way = np.array([x - 260, y - 250])
        way = way / (np.linalg.norm(way) + 1) * length * rng.uniform(.5, 1.3)
        tone = rng.uniform(.78, 1.22)
        d.line(scaled([(x, y), (x + way[0], y + way[1])]),
               fill=tuple(int(min(255, c * tone)) for c in colour) + (170,), width=K)
    base.alpha_composite(layer)


def dog():
    """An original floppy-eared scruffy dog, without its lower jaw."""
    W, H = 520, 460
    img = canvas(W, H)
    brown, dark, cream, ear = (176, 112, 60), (60, 36, 24), (238, 214, 178), (112, 68, 40)
    head = [(150, 70), (214, 44), (300, 44), (368, 72), (414, 140), (420, 230), (392, 290), (330, 322),
            (260, 330), (190, 322), (128, 290), (100, 228), (106, 140)]
    head = smooth(head)
    paint(img, lambda d: d.polygon(scaled(head), fill=brown + (255,)), 1.22, .76)
    fur(img, head, brown, 2600, 13)
    for side in (-1, 1):
        flap = [(260 + side * x, y) for x, y in ((112, 82), (190, 62), (236, 130), (244, 240), (206, 288),
                                                 (160, 262), (146, 180), (110, 128))]
        flap = smooth(flap)
        shadow(img, [(x - side * 10, y + 14) for x, y in flap], 9, 100)
        paint(img, lambda d, f=flap: d.polygon(scaled(f), fill=ear + (255,)), 1.2, .7)
        fur(img, flap, ear, 800, 15)
    blaze = [(248, 52), (272, 52), (286, 190), (330, 222), (358, 270), (330, 300), (260, 306), (190, 300),
             (162, 270), (190, 222), (234, 190)]
    blaze = smooth(blaze, 2)
    paint(img, lambda d: d.polygon(scaled(blaze), fill=cream + (255,)), 1.08, .84, blur=1.5)
    fur(img, blaze, cream, 900, 9)
    d = ImageDraw.Draw(img)
    for x in (196, 324):
        d.ellipse(box(x - 30, 144, x + 30, 196), fill=(246, 244, 236, 255), outline=dark + (255,), width=4 * K)
        d.ellipse(box(x - 17, 152, x + 17, 190), fill=(96, 54, 22, 255))
        d.ellipse(box(x - 10, 160, x + 10, 182), fill=(14, 8, 8, 255))
        d.ellipse(box(x + 1, 156, x + 12, 167), fill=(255, 255, 255, 255))
    d.line(scaled([(160, 136), (192, 122), (228, 134)]), fill=dark + (255,), width=11 * K, joint="curve")
    d.line(scaled([(292, 134), (328, 122), (360, 136)]), fill=dark + (255,), width=11 * K, joint="curve")
    shadow(img, [(214, 232), (306, 232), (290, 290), (230, 290)], 8, 90)
    paint(img, lambda d: d.polygon(scaled([(218, 222), (240, 212), (280, 212), (302, 222), (300, 244), (272, 266),
                                           (248, 266), (220, 244)]), fill=(34, 24, 26, 255)), 1.5, .7)
    d = ImageDraw.Draw(img)
    d.ellipse(box(236, 220, 268, 232), fill=(150, 138, 142, 220))
    d.line(scaled([(260, 264), (260, 290)]), fill=dark + (255,), width=5 * K)
    d.line(scaled([(176, 286), (214, 304), (260, 290), (306, 304), (344, 286)]), fill=dark + (255,),
           width=6 * K, joint="curve")
    for x in (202, 214, 306, 318):
        d.ellipse(box(x, 270 + abs(260 - x) % 9, x + 6, 276 + abs(260 - x) % 9), fill=dark + (255,))
    return img.resize((W, H), Image.Resampling.LANCZOS)


def jaw():
    """The mouth and lower jaw, drawn on the head's own canvas so that both line up."""
    W, H = 520, 460
    img = canvas(W, H)
    mouth = [(184, 288), (336, 288), (330, 368), (292, 414), (228, 414), (190, 368)]
    paint(img, lambda d: d.polygon(scaled(mouth), fill=(92, 20, 34, 255)), .7, 1.15)
    paint(img, lambda d: d.ellipse(box(218, 330, 302, 424), fill=(232, 104, 120, 255)), 1.1, .85)
    d = ImageDraw.Draw(img)
    d.line(scaled([(260, 344), (260, 404)]), fill=(180, 60, 84, 255), width=4 * K)
    for x in (200, 222, 286, 308):
        d.polygon(scaled([(x, 288), (x + 14, 288), (x + 7, 312 if x in (200, 308) else 302)]), fill=(250, 246, 232, 255))
    chin = [(172, 318), (188, 372), (226, 420), (294, 420), (332, 372), (348, 318), (332, 366), (294, 394),
            (226, 394), (188, 366)]
    paint(img, lambda d: d.polygon(scaled(chin), fill=(226, 196, 158, 255)), 1.1, .72)
    fur(img, chin, (226, 196, 158), 500, 9)
    return img.resize((W, H), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, make in (("crate", crate), ("dog", dog), ("jaw", jaw)):
        make().save(OUT / f"{name}.png", optimize=True)
