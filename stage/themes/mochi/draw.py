#!/usr/bin/env python3
"""Draw the mochi kittens, one picture for each pose, into cats/. Original art for this theme."""
import math
from pathlib import Path
from PIL import Image, ImageDraw

S = 3                          # Drawn three times as large, then shrunk for a smooth line.
W = 420
INK = (74, 24, 70, 255)
PINK = (255, 122, 168, 255)
BLUSH = (255, 108, 150, 150)
WHITE = (255, 255, 255, 255)
CREAM = (255, 244, 224, 255)
PEACH = (255, 184, 112, 255)
MINT = (178, 240, 214, 255)
LILAC = (214, 190, 255, 255)
STRAW = (255, 190, 212, 255)
SMOKE = (198, 208, 232, 255)
COCOA = (176, 122, 108, 255)
GOLD = (255, 206, 44, 255)


class Picture:
    def __init__(self):
        self.im = Image.new("RGBA", (W * S, W * S))

    def paint(self, mask_of, fill, line=8, patches=()):
        """One part: an ink outline round a shape, its color, and patches that stay inside it."""
        mask = Image.new("L", self.im.size)
        mask_of(ImageDraw.Draw(mask), 0)
        ring = Image.new("L", self.im.size)
        mask_of(ImageDraw.Draw(ring), line)
        self.im.paste(INK, (0, 0), ring)
        body = Image.new("RGBA", self.im.size, fill)
        d = ImageDraw.Draw(body)
        for box, color in patches:
            d.ellipse([v * S for v in box], fill=color)
        self.im.paste(body, (0, 0), mask)

    def oval(self, cx, cy, rx, ry, fill, **kw):
        self.paint(lambda d, g: d.ellipse([(cx - rx - g) * S, (cy - ry - g) * S, (cx + rx + g) * S, (cy + ry + g) * S], fill=255), fill, **kw)

    def limb(self, a, b, r, fill, **kw):
        def mask(d, g):
            d.line([a[0] * S, a[1] * S, b[0] * S, b[1] * S], fill=255, width=int(2 * (r + g) * S))
            for x, y in (a, b):
                d.ellipse([(x - r - g) * S, (y - r - g) * S, (x + r + g) * S, (y + r + g) * S], fill=255)
        self.paint(mask, fill, **kw)

    def poly(self, points, fill, line=8):
        def mask(d, g):
            pts = [(x * S, y * S) for x, y in points]
            d.polygon(pts, fill=255)
            if g:
                d.line(pts + pts[:2], fill=255, width=int(2 * g * S), joint="curve")
        self.paint(mask, fill, line=line)

    def stroke(self, points, width=7, color=INK):
        d = ImageDraw.Draw(self.im)
        pts = [(x * S, y * S) for x, y in points]
        d.line(pts, fill=color, width=int(width * S), joint="curve")
        for x, y in (pts[0], pts[-1]):
            r = width * S / 2
            d.ellipse([x - r, y - r, x + r, y + r], fill=color)

    def glaze(self, cx, cy, rx, ry, color):
        over = Image.new("RGBA", self.im.size)
        ImageDraw.Draw(over).ellipse([(cx - rx) * S, (cy - ry) * S, (cx + rx) * S, (cy + ry) * S], fill=color)
        self.im.alpha_composite(over)

    def star(self, x, y, r, color=WHITE):
        d = ImageDraw.Draw(self.im)
        d.polygon([((x + math.cos(i * math.pi / 4) * (r if i % 2 == 0 else r * .28)) * S,
                    (y + math.sin(i * math.pi / 4) * (r if i % 2 == 0 else r * .28)) * S) for i in range(8)], fill=color)


def head(p, cx, cy, coat, spot, eyes="open", mouth="smile", look=0):
    for side in (-1, 1):
        p.poly([(cx + side * 46, cy - 76), (cx + side * 112, cy - 122), (cx + side * 114, cy - 28)], coat if side < 0 else spot)
        p.poly([(cx + side * 70, cy - 72), (cx + side * 101, cy - 100), (cx + side * 102, cy - 52)], PINK, line=0)
    p.oval(cx, cy, 118, 98, coat, patches=[((cx + 20, cy - 130, cx + 150, cy - 30), spot)])
    # A curl of fluff on the forehead.
    p.stroke([(cx - 6, cy - 96), (cx - 2, cy - 122), (cx + 16, cy - 126), (cx + 18, cy - 112)], 8)
    cx += look
    for side in (-1, 1):
        x, y = cx + side * 50, cy + 6
        if eyes == "open":
            p.oval(x, y, 29, 35, INK, line=0)
            p.oval(x, y + 13, 20, 17, (150, 62, 170, 255), line=0)
            p.oval(x, y - 2, 17, 20, (30, 8, 36, 255), line=0)
            p.oval(x - 9, y - 14, 11, 12, WHITE, line=0)
            p.oval(x + 11, y + 14, 5, 5, WHITE, line=0)
            p.star(x + 13, y - 8, 8)
        elif eyes == "happy":
            p.stroke([(x - 24, y + 8), (x - 12, y - 10), (x, y - 16), (x + 12, y - 10), (x + 24, y + 8)], 10)
        elif eyes == "squeeze":
            p.stroke([(x + side * 20, y - 18), (x - side * 16, y), (x + side * 20, y + 18)], 10)
        elif eyes == "serene":
            p.stroke([(x - 24, y - 2), (x, y + 8), (x + 24, y - 2)], 9)
        p.glaze(cx + side * 82, cy + 44, 24, 14, BLUSH)
    ny = cy + 36
    p.oval(cx, ny, 7, 5, PINK, line=0)
    if mouth == "meow":
        p.oval(cx, ny + 30, 25, 25, (150, 26, 76, 255), line=7)
        p.oval(cx, ny + 41, 15, 12, PINK, line=0)
    elif mouth == "o":
        p.oval(cx, ny + 19, 9, 11, (150, 26, 76, 255), line=5)
    else:
        p.stroke([(cx - 20, ny + 10), (cx - 11, ny + 18), (cx, ny + 8), (cx + 11, ny + 18), (cx + 20, ny + 10)], 6)
    for side in (-1, 1):
        for k in (-1, 1):
            p.stroke([(cx + side * 98, cy + 30 + k * 9), (cx + side * 136, cy + 28 + k * 20)], 4)


def bell(p, x, y):
    p.oval(x, y, 17, 16, GOLD, line=6)
    p.stroke([(x - 9, y + 2), (x + 9, y + 2)], 4)
    p.oval(x, y + 9, 4, 4, INK, line=0)
    p.glaze(x - 6, y - 6, 5, 4, (255, 255, 255, 200))


def paw(p, a, b, coat, r=25, beans=False):
    p.limb(a, b, r, coat)
    if beans:
        p.oval(b[0], b[1] + 5, 12, 10, PINK, line=0)
        for dx in (-13, 0, 13):
            p.oval(b[0] + dx, b[1] - 12, 6, 6, PINK, line=0)


def tail(p, points, coat):
    for a, b in zip(points, points[1:]):
        p.limb(a, b, 18, coat)


def sitting(p, coat, spot, **face):
    tail(p, [(270, 380), (340, 372), (366, 322), (340, 292)], spot)
    p.oval(210, 338, 90, 70, coat, patches=[((150, 330, 270, 440), CREAM)])
    for x in (160, 260):
        p.oval(x, 394, 36, 22, coat)
    for x in (188, 232):
        p.limb((x, 340), (x, 392), 20, coat)
    head(p, 210, 196, coat, spot, **face)
    bell(p, 210, 304)


def standing(p, coat, spot, left, right, eyes="happy", mouth="o", lean=0):
    tail(p, [(262, 360), (330, 350), (350, 290), (326, 252)], spot)
    for x, foot in ((182, 164), (240, 258)):
        p.limb((x, 344), (foot, 398), 26, coat)
    p.oval(210 + lean, 312, 64, 74, coat, patches=[((170, 290, 250, 390), CREAM)])
    head(p, 210 + lean * 2, 182, coat, spot, eyes=eyes, mouth=mouth)
    bell(p, 210 + lean, 286)
    paw(p, (164 + lean, 304), left, coat, beans=True)
    paw(p, (256 + lean, 304), right, coat, beans=True)


def running(p, coat, spot, legs, lift=0, eyes="open", mouth="o", tail_up=(318, 176)):
    """Seen from the side, running to the left with its big head turned to us."""
    tail(p, [(312, 296 - lift), (364, 250 - lift), tail_up], spot)
    far, near = legs[:2], legs[2:]
    for hip, foot in zip(((196, 326), (290, 320)), far):
        p.limb((hip[0], hip[1] - lift), foot, 21, spot)
    p.oval(248, 312 - lift, 98, 62, coat, patches=[((230, 240, 340, 312), spot)])
    for hip, foot in zip(((182, 336), (306, 330)), near):
        paw(p, (hip[0], hip[1] - lift), foot, coat, r=23)
    head(p, 156, 222 - lift, coat, spot, eyes=eyes, mouth=mouth, look=-8)
    bell(p, 178, 320 - lift)


def curled(p, coat, spot, belly):
    """Head over heels."""
    tail(p, [(270, 160), (340, 130), (352, 72)], spot)
    for a, b in (((250, 190), (322, 96)), ((286, 232), (382, 216))):
        paw(p, a, b, coat, beans=True)
    p.oval(230, 230, 88, 80, coat, patches=[((200, 170, 320, 280), CREAM if belly else spot)])
    for a, b in (((180, 190), (116, 110)), ((262, 290), (330, 354))):
        paw(p, a, b, coat, beans=True)
    head(p, 172, 266, coat, spot, eyes="squeeze", mouth="o" if belly else "meow")


COATS = [(CREAM, PEACH), (STRAW, WHITE), (SMOKE, WHITE), (MINT, CREAM), (LILAC, WHITE)]


def draw(name, coat, spot):
    p = Picture()
    if name == "sit":
        sitting(p, coat, spot)
    elif name == "meow":
        sitting(p, coat, spot, eyes="happy", mouth="meow")
    elif name == "ginger":
        sitting(p, coat, COCOA)
    elif name == "crouch":
        sitting(p, coat, spot, mouth="smile", eyes="happy")
    elif name == "wash":
        sitting(p, coat, spot, eyes="serene", mouth="smile")
        paw(p, (262, 332), (304, 214), coat, r=27, beans=True)
    elif name == "stand":
        standing(p, coat, spot, (92, 250), (132, 330), eyes="serene", mouth="smile", lean=-12)
    elif name == "tall":
        standing(p, coat, spot, (92, 190), (328, 190), lean=0)
    elif name == "reach":
        standing(p, coat, spot, (96, 300), (362, 236), eyes="serene", mouth="smile", lean=14)
    elif name == "trot":
        running(p, coat, spot, [(160, 394), (330, 370), (214, 374), (284, 398)])
    elif name == "pounce":
        running(p, coat, spot, [(90, 318), (296, 392), (112, 370), (348, 386)], lift=26, eyes="happy")
    elif name == "leap":
        running(p, coat, spot, [(84, 300), (382, 344), (96, 362), (372, 396)], lift=40, eyes="happy", mouth="meow", tail_up=(402, 214))
    elif name == "tumble":
        curled(p, coat, spot, False)
    elif name == "back":
        curled(p, coat, spot, True)
    im = p.im.resize((W, W), Image.LANCZOS)
    im = im.crop(im.getbbox())
    im.thumbnail((300, 300), Image.LANCZOS)
    return im


if __name__ == "__main__":
    out = Path(__file__).parent / "cats"
    out.mkdir(exist_ok=True)
    for old in out.glob("*.webp"):
        old.unlink()
    for name in ("sit meow wash stand trot crouch pounce tumble ginger reach tall back leap").split():
        for k, (coat, spot) in enumerate(COATS):
            draw(name, coat, spot).save(out / f"{name}_{k}.webp", quality=90, method=6)
    print("drawn")
