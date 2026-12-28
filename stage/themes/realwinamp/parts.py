"""Paints the parts of the desktop: python3 parts.py. The manner is that of a PC of 2001, the parts are nobody's."""
import gzip, json, math, sys
import numpy as np
from PIL import Image
from relief import HERE, S, Plate, pack, single

INK, PAPER = (34, 38, 50), (236, 233, 221)


def fall(im, *stops):
    """A color for every row."""
    at = [y for y, _ in stops]
    return np.stack([np.interp(im.yy[:, 0], at, [c[k] for _, c in stops]) for k in range(3)], -1)[:, None].repeat(im.w * S, 1)


def bar(im):
    im.lay(im.box(0, 0, im.w, 30), fall(im, (0, (24, 52, 104)), (1, (24, 52, 104)), (1.1, (150, 192, 240)), (2.2, (110, 162, 226)), (4, (66, 122, 200)), (15, (46, 98, 180)), (26, (40, 88, 168)), (29, (22, 54, 116)), (30, (16, 40, 92))))
    im.alpha[:] = 1


def tray(im):
    bar(im)
    im.sunk(im.box(3, 3, im.w, 24, 3), fall(im, (3, (28, 66, 136)), (27, (48, 98, 176))), 1.4)


def menu(im):
    """The button that everything starts from: green, flat on the left, with the sign that is on every switch."""
    bar(im)
    im.raised(im.box(-12, 1, 99, 28, 9), fall(im, (1, (126, 196, 120)), (4, (84, 170, 80)), (14, (56, 146, 58)), (26, (46, 128, 50)), (29, (34, 98, 40))), 3, .8, .5, shadow=1.5)
    im.raised(im.oval(18, 15, 9), (38, 104, 212), 6, .9, .9, 50, shadow=1)
    ring = im.oval(18, 15.4, 5) - im.oval(18, 15.4, 3.4)
    im.lay(np.clip(ring - im.box(15.8, 8, 4.4, 6), 0, 1), (255, 255, 255))
    im.lay(im.box(17.2, 9.2, 1.7, 6, .8), (255, 255, 255))
    im.words("start", 34, 20.5, "TitleBarBold", 18, (255, 255, 255), "ls", (24, 62, 28))


def task(kind):
    def paint(im):
        bar(im)
        tone = {"idle": ((214, 217, 224), (190, 194, 204)), "down": ((132, 150, 180), (164, 180, 206)), "flash": ((255, 214, 120), (240, 160, 40))}[kind]
        face = fall(im, (2, tone[0]), (27, tone[1]))
        (im.sunk(im.box(1, 3, im.w - 2, 24, 3), face, 1.6) if kind == "down" else im.raised(im.box(1, 3, im.w - 2, 24, 3), face, 2, .9, .4, shadow=1))
    return paint


def head(on):
    """The top of a window: its name, three keys and the row of menus."""
    def paint(im):
        im.raised(im.box(0, 0, im.w, 60, 5), np.array(PAPER), 2, .9, .3, solid=True)
        blue = ((1, (120, 172, 240)), (4, (70, 128, 220)), (14, (34, 88, 190)), (14.2, (26, 76, 176)), (25, (52, 112, 214))) if on else ((1, (188, 196, 210)), (14, (150, 160, 180)), (14.2, (142, 152, 174)), (25, (166, 176, 196)))
        im.sunk(im.box(4, 4, im.w - 8, 22, 3), fall(im, *blue), .7)
        for k in range(3):
            x = im.w - 66 + k * 20
            im.raised(im.box(x, 7, 17, 16, 2.5), np.array((240, 238, 230)) if on else np.array((214, 216, 220)), 2, 1, .4, shadow=1)
            tone = ((196, 32, 24) if k == 2 else INK) if on else (120, 126, 140)
            if k == 0:
                im.lay(im.box(x + 4, 17, 8, 2), tone)
            elif k == 1:
                im.lay(im.box(x + 4, 10.5, 9, 9) - im.box(x + 5, 13, 7, 5.5), tone)
            else:
                for lean in (1, -1):
                    im.lay(im.poly(*[(x + 8.5 + lean * u * 4 + v * .9, 15 + u * 4 - lean * v * .9) for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))]), tone)
        im.alpha[46 * S:] = 0
    return paint


# ---- Small pictures.

def machine(im):
    im.raised(im.box(1, 3, 21, 18, 2.5), (226, 220, 200), 2, 1, .4, solid=True)
    im.sunk(im.box(3.5, 5.5, 16, 12, 1.5), fall(im, (5, (70, 170, 220)), (18, (10, 70, 140))), 1.5)
    im.raised(im.box(7, 21, 9, 4, 1), (190, 184, 166), 1, 1, .3, solid=True)
    im.raised(im.box(3, 24.5, 17, 4, 1.5), (226, 220, 200), 1.5, 1, .4, solid=True)
    im.raised(im.box(22.5, 5, 9, 24, 1.5), (226, 220, 200), 1.6, 1, .4, solid=True)
    im.lay(im.box(24, 8, 6, 2), (120, 116, 104))
    im.lay(im.box(24, 11.5, 6, 1.4), (150, 146, 132))
    im.lay(im.oval(27, 24, 1.6), (40, 190, 70))


def folder(im):
    im.raised(im.box(2, 6, 13, 8, 2), (206, 160, 74), 1.5, 1, .3, solid=True)
    im.raised(im.box(2, 9, 28, 19, 1.5), (222, 178, 92), 1.6, 1, .3, solid=True)
    im.raised(im.poly((5, 7), (27, 5.5), (28, 20), (6, 20)), (250, 250, 246), .8, .6, .1, solid=True)
    im.raised(im.box(1, 13, 30, 15.5, 2), fall(im, (13, (250, 214, 132)), (28, (232, 178, 80))), 2, 1, .4, solid=True)
    im.raised(im.box(8, 17, 15, 6, 1), (255, 252, 240), .8, .6, .1, shadow=.6)


def page(im):
    im.raised(im.box(5, 4, 22, 26, 1), fall(im, (4, (255, 252, 214)), (30, (246, 234, 160))), 1, .6, .2, solid=True)
    for k in range(6):
        im.lay(im.box(8, 11 + k * 3, 16 if k % 3 != 2 else 10, .9), (70, 84, 140))
    im.lay(im.box(5, 4, 22, 3), (196, 60, 48))
    for k in range(6):
        im.raised(im.box(6.6 + k * 3.4, 1.4, 1.5, 5, .7), (200, 204, 214), .7, 1, .6, solid=True)


def disc(im):
    far, turn = np.hypot(im.xx - 16, im.yy - 16), np.arctan2(im.yy - 16, im.xx - 16)
    rainbow = np.stack([.5 + .5 * np.cos(3 * turn + k * 2.1) for k in range(3)], -1)
    fan = (.5 + .5 * np.cos(2 * (turn + .9)))[..., None]
    im.raised(im.oval(16, 16, 14.5), 176 + 60 * fan + (rainbow - .5) * 100 * (1 - fan), 1, .6, .3, solid=True)
    im.lay(im.oval(16, 16, 5), (226, 232, 242))
    im.words("mp3", 16, 10.5, "TitleBarBold", 7, (30, 50, 140), "ms")
    im.sunk(im.oval(16, 16, 2.2), (90, 98, 118), .6)
    im.lay(np.clip(im.oval(16, 16, 5) - im.oval(16, 16, 4.4), 0, 1), (140, 150, 172))


def basket(im):
    """Wire, with yesterday's ideas in it."""
    for x, y, r in ((12, 9, 5), (19, 8, 5.5), (15, 6, 4)):
        im.raised(im.poly(*[(x + (r + .9 * math.sin(k * 2.7)) * math.cos(k * .7), y + (r + .9 * math.cos(k * 3.1)) * math.sin(k * .7)) for k in range(9)]), (250, 250, 246), 2.5, 1.1, .1, solid=True)
    for k in range(7):
        x = 6 + k * 3.4
        im.raised(im.poly((x - .7, 10), (x + .7, 10), (16 + (x - 16) * .72 + .7, 30), (16 + (x - 16) * .72 - .7, 30)), (118, 128, 146), .7, 1, .6, solid=True)
    for y in (15, 20, 25):
        w = 21 - (y - 10) * .3
        im.raised(im.box(16 - w / 2, y, w, 1.4, .6), (134, 144, 162), .7, 1, .6, solid=True)
    im.raised(im.box(4.5, 9, 23.5, 2.6, 1.2), (150, 160, 178), 1.2, 1, .7, solid=True)
    im.raised(im.box(8, 28.4, 16, 2.4, 1.2), (120, 130, 148), 1.2, 1, .6, solid=True)


def bug(im):
    """The player's own animal: a beetle with a loudspeaker on each wing."""
    for side in (1, -1):
        for k in range(3):
            im.lay(im.poly((16, 15 + k * 4), (16 + side * 14, 11 + k * 7), (16 + side * 14, 12.8 + k * 7), (16, 18 + k * 4)), INK)
            im.alpha = np.maximum(im.alpha, im.poly((16, 15 + k * 4), (16 + side * 14, 11 + k * 7), (16 + side * 14, 12.8 + k * 7), (16, 18 + k * 4)))
        feeler = im.mask(lambda d: d.arc([(16 + side * 5 - 5) * S, 0, (16 + side * 5 + 5) * S, 12 * S], 180 if side > 0 else 270, 270 if side > 0 else 360, fill=255, width=int(1.7 * S)))
        im.lay(feeler, INK)
        im.alpha = np.maximum(im.alpha, feeler)
    im.raised(im.oval(16, 8.5, 6, 5), (52, 54, 66), 4, 1, .8, solid=True)
    im.raised(im.oval(16, 19, 10.5, 11.5), (240, 96, 24), 8, 1, .9, solid=True)
    im.lay(im.box(15.4, 8, 1.2, 23) * im.oval(16, 19, 10.5, 11.5), (90, 26, 6))
    for x in (10.8, 21.2):
        im.sunk(im.oval(x, 19, 3.7), (40, 34, 36), 1)
        im.lay(im.oval(x, 19, 1.4), (230, 230, 236))


def globe(im):
    im.raised(im.oval(16, 16, 14), (52, 132, 226), 11, .9, .7, solid=True)
    for pts in (((8, 7), (15, 4), (18, 8), (14, 12), (15, 16), (10, 17), (5, 13)), ((18, 15), (25, 14), (27, 19), (22, 27), (18, 24))):
        im.raised(im.blob(*pts), (112, 196, 84), 2, .6, .3, shadow=0)


def singer(im):
    im.raised(im.poly((13, 13), (19, 19), (6, 31), (1, 26)), (70, 74, 92), 3, 1, .7, solid=True)
    im.raised(im.poly((10.5, 13), (13, 10.5), (21.5, 19), (19, 21.5)), (206, 212, 226), 1.6, 1, .8, solid=True)
    im.raised(im.oval(21, 11, 9.6), np.array((206, 212, 226)) * (1 - .34 * ((im.xx % 2.6 < .8) | (im.yy % 2.6 < .8)))[..., None], 8, 1, .7, solid=True)


def speaker(im):
    im.raised(im.poly((3, 11), (9, 11), (17, 4), (17, 28), (9, 21), (3, 21)), (232, 234, 240), 2, 1, .5, solid=True)
    for r in (5, 9.4):
        arc = im.mask(lambda d: d.arc([(17 - r) * S, (16 - r) * S, (19 + r) * S, (16 + r) * S], -52, 52, fill=255, width=int(2 * S)))
        im.lay(arc, (255, 255, 255))
        im.alpha = np.maximum(im.alpha, arc)


ARROW = """X
XX
X.X
X..X
X...X
X....X
X.....X
X......X
X.......X
X........X
X.........X
X......XXXXX
X...X..X
X..XX..X
X.X  X..X
XX   X..X
X     X..X
      X..X
       XX"""


def arrow():
    im = Image.new("RGBA", (14, 21), 0)
    for shift, tones in ((1, {"X": (0, 0, 0, 70), ".": (0, 0, 0, 70)}), (0, {"X": (0, 0, 0, 255), ".": (255, 255, 255, 255)})):
        for y, row in enumerate(ARROW.split("\n")):
            for x, c in enumerate(row):
                if c != " ":
                    im.putpixel((x + shift, y + shift), tones[c])
    return im


def small(paint):
    return single(32, 32, paint).resize((16, 16), Image.LANCZOS)


def console(path):
    """The letters of a console typeface, 16 by 32 points each, in the order of their codes."""
    raw = gzip.open(path).read()
    im = Image.new("RGBA", (512, 96), 0)
    for code in range(32, 127):
        for y in range(32):
            row = int.from_bytes(raw[32 + code * 64 + y * 2:][:2], "big")
            for x in range(16):
                if row >> (15 - x) & 1:
                    im.putpixel(((code - 32) % 32 * 16 + x, (code - 32) // 32 * 32 + y), (255, 255, 255, 255))
    return im


sheet, places = pack({"bar": single(4, 30, bar), "tray": single(14, 30, tray), "menu": single(90, 30, menu), **{f"task_{k}": single(24, 30, task(k)) for k in ("idle", "down", "flash")},
                      "head_on": single(100, 46, head(True)), "head_off": single(100, 46, head(False)), "arrow": arrow(),
                      **{k.__name__: single(32, 32, k) for k in (machine, folder, page, disc, basket, bug)}, **{f"{k.__name__}16": small(k) for k in (bug, page, globe, singer, speaker)}}, 256)
sheet.save(HERE / "parts.png", optimize=True)
(HERE / "parts.json").write_text(json.dumps(places) + "\n")
if len(sys.argv) > 1:   # Only when the typeface is at hand, see CREDITS.md.
    console(sys.argv[1]).save(HERE / "console.png", optimize=True)
