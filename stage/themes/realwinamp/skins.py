"""Paints the four skins of the player and writes down where things move in them: python3 skins.py.
All names, shapes and layouts are made up."""
import json, math
import numpy as np
from scipy.ndimage import gaussian_filter
from relief import HERE, S, Plate, curve, noise, pack, single

WIDE = 276


SEGMENTS = ["abcdef", "bc", "abged", "abgcd", "fgbc", "afgcd", "afgedc", "abc", "abcdefg", "abcdfg", "g"]


def digits(w, h, tone, thin=1.7, lean=.08, thorn=0., halo=.5):
    """Ten numbers and a minus sign made of seven strokes. Thorns are thick in the middle and bent."""
    im = Plate(w * 11, h)
    m, x1, y1, y2 = thin * .5 + 1, w - 2.2 - thin * .5, h / 2, h - 1 - thin * .5
    ends = {"a": (m, m, x1, m), "b": (x1, m, x1, y1), "c": (x1, y1, x1, y2), "d": (m, y2, x1, y2), "e": (m, y1, m, y2), "f": (m, m, m, y1), "g": (m, y1, x1, y1)}
    ink = np.zeros_like(im.alpha)
    for n, on in enumerate(SEGMENTS):
        for key in on:
            ax, ay, bx, by = ends[key]
            pts, u = [], np.array((by - ay, ax - bx), float)
            u /= np.linalg.norm(u)
            for side in (1, -1):
                for t in np.linspace(.07, .93, 9)[::side]:
                    fat = thin * .5 * (1 if .12 < t < .88 else .3) if not thorn else thin * (math.sin(math.pi * t) * side * .8 + .3 * math.sin(math.pi * t)) + thorn * math.sin(math.pi * 2 * t) * .4
                    px, py = ax + (bx - ax) * t + u[0] * fat * (side if not thorn else 1), ay + (by - ay) * t + u[1] * fat * (side if not thorn else 1)
                    pts.append((n * w + px + (h - py) * lean, py))
            ink = np.maximum(ink, im.poly(*pts))
    im.a[:] = tone
    im.alpha = np.clip(ink + halo * gaussian_filter(ink, 1.6 * S), 0, 1)
    return im.done()


# ---- Red: a car stereo at night.

def plastic(im, tone=(37, 35, 38)):
    return (np.array(tone) * (1.25 - .5 * im.yy / im.h)[..., None]) * (1 + .035 * noise(im.h * S, im.w * S, 1.2))[..., None]


def car():
    lit, dim = (255, 58, 52), (120, 24, 24)
    im = Plate(WIDE, 114)
    im.raised(im.box(1, 1, 274, 112, 9), plastic(im), 6, .9, .5, solid=True)
    im.raised(im.box(66, 5, 204, 104, 6), plastic(im, (28, 27, 30)), 2, .7, .4, shadow=1)
    im.sunk(im.box(84, 11, 150, 4, 2), (6, 5, 6), 1)
    im.words("GASKET", 77, 104, "Michroma", 6.5, (206, 206, 214))
    im.words("GX-200", 264, 104, "Michroma", 5, lit, "rs")
    im.raised(im.box(242, 9, 22, 8, 3), (58, 56, 60), 2)
    im.sign("out", 253, 13, 2.4, lit)
    im.sunk(im.box(74, 21, 166, 50, 4), np.array((44, 5, 7)) * (1 - .22 * ((im.xx % 2 < .5) | (im.yy % 2 < .5)))[..., None], 2.5)
    for x, name in ((80, "ST"), (95, "LOUD"), (118, "DISC")):
        im.words(name, x, 69.4, "BarlowCondensed", 7.4, lit if x != 95 else dim)
    for k, kind in enumerate(("up", "down")):
        im.raised(im.box(246, 23 + k * 25, 20, 22, 4), (52, 50, 54), 3, 1, .5)
        im.sign(kind, 256, 34 + k * 25, 4, lit)
    for k in range(6):
        im.raised(im.box(75 + k * 32, 77, 29, 16, 3), (58, 55, 59), 2.4, 1, .5)
        im.glow(im.box(84 + k * 32, 81, 11, 8, 3), lit, .22, 3)
        im.words(str(k + 1), 89.5 + k * 32, 88.8, "ChakraPetch", 10, lit, "ms")
    im.glow(im.oval(34, 58, 30) - im.oval(34, 58, 26), lit, .95, 2.2)
    im.lay(np.clip(im.oval(34, 58, 29.5) - im.oval(34, 58, 27.5), 0, 1), lit)
    im.knob(34, 58, 26, (92, 90, 96), .74, .5, 48)
    im.words("VOLUME", 34, 102, "BarlowCondensed", 8, lit, "ms")
    amp = Plate(WIDE, 88)
    amp.raised(amp.box(3, 1, 270, 86, 4), plastic(amp), 3, .9, .5, solid=True)
    for k in range(9):   # Cooling fins at both ends.
        for x in (7, 240):
            amp.raised(amp.box(x, 6 + k * 8.8, 30, 5, 2), (62, 60, 65), 2.2, 1.2, .5, shadow=1.4)
    amp.sunk(amp.box(42, 7, 192, 74, 4), (19, 17, 19), 2)
    amp.words("BASS BOOSTER", 48, 16.5, "Michroma", 5.4, (200, 200, 208))
    amp.words("200 W", 228, 16.5, "Michroma", 5.4, lit, "rs")
    for k, name in enumerate(("60", "150", "400", "1K", "2K5", "6K", "15K")):
        amp.sunk(amp.box(56 + k * 26, 22, 6, 48, 3), (5, 4, 5), 1.4)
        amp.words(name, 59 + k * 26, 78, "BarlowCondensed", 7.4, (190, 60, 56), "ms")
    def screen(h):  # noqa: E306
        it = Plate(WIDE, h)
        it.raised(it.box(1, 6, 274, h - 7, 10), plastic(it), 6, .9, .5, solid=True)
        for x in (34, 206):   # The hinge it folds out on.
            it.raised(it.box(x, 1, 36, 9, 4), (150, 148, 156), 4, 1.1, .7, solid=True)
        it.raised(it.box(9, 13, 258, h - 30, 5), (14, 13, 15), 1.5, .8, .4, shadow=0)
        it.words("NIGHTVIEW", 14, h - 6.4, "Michroma", 5, (196, 196, 204))
        for k in range(4):
            it.raised(it.box(196 + k * 17, h - 12.5, 13, 6, 2), (70, 67, 72), 2, 1, .5, shadow=1)
        it.glow(it.oval(188, h - 9.5, 1.6), lit, 1.6, .8)
        it.hole(it.box(12, 16, 252, h - 36, 4))
        return it.done()
    rows = Plate(WIDE, 302)
    rows.raised(rows.box(1, 1, 274, 300, 9), plastic(rows), 6, .9, .5, solid=True)
    rows.words("DISC CHANGER", 14, 15, "Michroma", 6, (206, 206, 214))
    rows.sunk(rows.box(11, 21, 254, 260, 4), (30, 5, 7), 2.5)
    for k in range(6):
        rows.raised(rows.box(12 + k * 43, 285, 38, 10, 3), (58, 55, 59), 2.4, 1, .5)
        rows.words(f"D{k + 1}", 31 + k * 43, 292.6, "ChakraPetch", 7.5, lit, "ms")
    cap = lambda it: (it.raised(it.box(1, 1, 16, 9, 2.5), (120, 116, 124), 2.5, 1.1, .7, solid=True), it.lay(it.box(3, 4.6, 12, 1.8), lit))  # noqa: E731
    return {"main": im.done(), "eq": amp.done(), "view": screen(126), "wide": screen(214), "list": rows.done(), "digits": digits(13, 22, (255, 74, 64), 2.6), "cap": single(18, 11, cap)}, {
        "hole": [12, 16, 252, -36], "clock": [["main", 77, 39]] + [["main", x, 39] for x in (89, 102, 119, 132)], "colon": ["main", 116, 45, 54], "ink": "ff4a40",
        "crawl": ["main", 79, 35, 156, "VT323", 20], "bars": ["main", 152, 65, 10, 6, 2, 22, 2, "b81f1c", "ff5a48"], "peak": "ffc0a8",
        "sliders": ["eq", 50, 21, 26, 38, 7], "fill": ["ff3a34", 2, 69], "rows": [17, 28, 242, 248], "list": ["d8463e", "ffffff", "8a1a18"], "lamp": ["main", 229, 13, 1.6]}


# ---- Gold: brushed metal, needles and piano keys.

def brushed(im, tone=(214, 184, 122)):
    streak = noise(im.h * S, im.w * S, .5, 60) * .055 + noise(im.h * S, im.w * S, .3, 14) * .02
    sheen = .92 + .16 * np.exp(-((im.xx - im.w * .3 + im.yy * .5) / 46) ** 2) - .08 * im.yy / im.h
    return np.array(tone) * (sheen + streak)[..., None]


def screw(im, x, y, turn):
    im.sunk(im.oval(x, y, 4.2), (90, 70, 38), 1)
    im.knob(x, y, 3.6, (214, 198, 160), .9, .4)
    c, s = math.cos(turn), math.sin(turn)
    im.lay(im.poly((x - 3 * c + .5 * s, y - 3 * s - .5 * c), (x + 3 * c + .5 * s, y + 3 * s - .5 * c), (x + 3 * c - .5 * s, y + 3 * s + .5 * c), (x - 3 * c - .5 * s, y - 3 * s + .5 * c)), (52, 38, 18))


def deck():
    ink, light = (74, 50, 16), (255, 240, 200)
    im = Plate(WIDE, 146)
    im.raised(im.box(1, 1, 274, 144, 3), brushed(im), 2.4, 1, .6, solid=True)
    for k, (x, y) in enumerate(((9, 9), (267, 9), (9, 137), (267, 137))):
        screw(im, x, y, .5 + k * 1.3)
    for x, name in ((18, "BAND"), (102, "VOICE")):
        im.raised(im.box(x - 3, 9, 84, 58, 4), (46, 36, 22), 2.6, 1, .6)
        dial = np.array((255, 226, 146)) * (1.06 - .5 * np.clip(np.hypot(im.xx - x - 39, im.yy - 70) / 62, 0, 1) ** 2)[..., None]
        im.sunk(im.box(x, 12, 78, 52, 2), dial, 2)
        for k in range(11):
            a = math.radians(-138 + k * 9.6)
            for r in np.arange(40, 46 if k % 5 else 49, .3):
                im.lay(im.oval(x + 39 + r * math.cos(a), 72 + r * math.sin(a), .5), (176, 26, 14) if k > 7 else (50, 30, 10))
        for k in range(110):
            a = math.radians(-138 + k * .88)
            im.lay(im.oval(x + 39 + 40 * math.cos(a), 72 + 40 * math.sin(a), .55 if k < 72 else 1.1), (176, 26, 14) if k > 71 else (50, 30, 10))
        im.words("VU", x + 39, 47, "Poppins", 8, (60, 36, 12), "ms")
        im.words(name, x + 39, 61, "BarlowCondensed", 7.4, (110, 70, 24), "ms")
    im.words("GOLDENROD", 228, 17, "Righteous", 8, ink, "ms", light)
    im.sunk(im.oval(228, 48, 28), (120, 92, 46), 2)
    im.knob(228, 48, 25, (226, 196, 132), .84, .6, 60)
    im.sunk(im.box(17, 76, 64, 19, 2), (16, 11, 6), 2)
    im.sunk(im.box(88, 76, 170, 19, 2), (42, 22, 4), 2)
    for k, kind in enumerate(("back", "play", "pause", "stop", "next", "out")):
        x, low = 20 + k * 40, 2 if kind == "play" else 0
        im.sunk(im.box(x - 1, 102, 38, 34, 2), (40, 28, 12), 1.5)
        im.raised(im.box(x, 103 + low, 36, 32 - low, 2), np.array((236, 226, 204)) * (1.05 - .3 * (im.yy - 103) / 32)[..., None] * (.86 if low else 1), 3, 1, .8, shadow=0)
        im.sign(kind, x + 18, 117 + low, 5, (150, 82, 6) if low else ink, light)
        im.lay(im.box(x + 8, 129 + low, 20, 1.4), (255, 170, 30) if low else (150, 128, 84))
    def screen(h):  # noqa: E306
        it = Plate(WIDE, h)
        it.raised(it.box(1, 1, 274, h - 2, 3), brushed(it), 2.4, 1, .6, solid=True)
        for k, (x, y) in enumerate(((7, 7), (269, 7), (7, h - 7), (269, h - 7))):
            screw(it, x, y, .9 + k)
        it.raised(it.box(13, 6, 250, h - 12, 4), (46, 36, 22), 2.6, 1, .6)
        it.hole(it.box(16, 9, 244, h - 18, 2))
        return it.done()
    rows = Plate(WIDE, 358)
    rows.raised(rows.box(1, 1, 274, 356, 3), brushed(rows), 2.4, 1, .6, solid=True)
    for k, (x, y) in enumerate(((9, 9), (267, 9), (9, 349), (267, 349))):
        screw(rows, x, y, .2 + k * .8)
    rows.words("PROGRAM", 138, 14, "Righteous", 8, ink, "ms", light)
    rows.sunk(rows.box(14, 20, 248, 318, 2), np.array((250, 236, 196)) * (1 - .08 * (rows.yy / 358))[..., None], 2)
    rows.words("STEREO  TAPE  DECK", 138, 351, "BarlowCondensed", 8, ink, "ms", light)
    drums = Plate(12 * 11, 17)
    for n, letter in enumerate("0123456789-"):
        shade = np.sin(np.clip((drums.yy - .5) / 16, 0, 1) * math.pi)[..., None]
        drums.lay(drums.box(n * 12 + .5, 0, 11, 17), np.array((58, 50, 40)) * (.25 + shade))
        drums.words(letter, n * 12 + 6, 13.6, "BarlowCondensed", 15, (255, 246, 222), "ms")
        drums.a *= 1 - .35 * drums.box(n * 12, 0, 12, 3)[..., None]
        drums.a *= 1 - .35 * drums.box(n * 12, 14, 12, 3)[..., None]
    drums.alpha[:] = 1
    return {"main": im.done(), "view": screen(108), "wide": screen(208), "list": rows.done(), "digits": drums.done()}, {
        "hole": [16, 9, 244, -18], "clock": [["main", 19 + k * 12, 77] for k in range(5)], "ink": "ffb52e", "crawl": ["main", 93, 90, 162, "VT323", 20],
        "needles": [["main", 57, 72, 47], ["main", 141, 72, 47]], "dial": ["main", 228, 48, 19],
        "rows": [20, 26, 236, 306], "list": ["5a3a10", "7a2c00", "f0cc78"], "lamp": ["main", 198, 24, 1.8]}


# ---- Green: something grown, not built.

def flesh(im, seed=0):
    """Bumps, and veins along the ridges of a noise."""
    n = noise(im.h * S, im.w * S, 9 * S)
    vein = np.exp(-(n / .09) ** 2) + .6 * np.exp(-(noise(im.h * S, im.w * S, 5 * S) / .08) ** 2)
    bump = noise(im.h * S, im.w * S, 1.6 * S) * .22 + noise(im.h * S, im.w * S, 3.5 * S) * .5 + gaussian_filter(vein, .5 * S) * 1.1
    tone = np.array((46, 128, 62)) * (1 + .16 * noise(im.h * S, im.w * S, 12 * S))[..., None] + gaussian_filter(vein, .6 * S)[..., None] * np.array((30, 70, 6))
    return tone, bump


def pod():
    slime = (150, 255, 90)
    im = Plate(WIDE, 234)
    tone, bump = flesh(im)
    body = im.blob((8, 60), (4, 26), (18, 2), (34, 22), (62, 26), (104, 14), (128, 26), (170, 20), (214, 16), (246, 22), (262, 2), (273, 30), (268, 70), (272, 120), (266, 168), (272, 206), (252, 230), (214, 222), (170, 231), (120, 222), (74, 231), (30, 226), (5, 206), (12, 160), (4, 112))
    im.raised(body, tone, 15, 1.1, .75, 26, bump, solid=True)
    # The eye. What moves in it is drawn by the player.
    im.raised(im.blob((26, 84), (40, 48), (74, 38), (108, 50), (120, 82), (104, 118), (72, 128), (38, 116)), tone * .8, 9, 1.2, .8, 26, bump * .6, 3)
    white = np.array((214, 226, 150)) * (1.05 - .5 * np.clip(np.hypot(im.xx - 68, im.yy - 78) / 40, 0, 1) ** 3)[..., None]
    red = np.exp(-(noise(im.h * S, im.w * S, 2.6 * S) / .10) ** 2) * np.clip((np.hypot(im.xx - 72, im.yy - 84) - 17) / 14, 0, 1)
    im.sunk(im.oval(72, 84, 33), white * (1 - .5 * red[..., None]) + red[..., None] * .5 * np.array((190, 60, 30)), 4)
    # A window of skin with the numbers behind it.
    im.raised(im.blob((126, 66), (134, 38), (180, 32), (238, 36), (258, 58), (254, 90), (212, 100), (160, 98), (132, 92)), tone * .8, 5, 1.1, .8, 26, bump * .5, 2)
    im.sunk(im.blob((133, 66), (140, 45), (182, 39), (234, 43), (250, 60), (246, 84), (210, 92), (162, 91), (138, 86)), np.array((6, 34, 12)) * (1 + .3 * noise(im.h * S, im.w * S, 6 * S))[..., None], 4)
    for (x, y, r), kind in zip(((132, 120, 9), (158, 116, 11), (187, 118, 14), (216, 117, 11), (241, 121, 9)), ("back", "pause", "play", "stop", "next")):
        im.sunk(im.oval(x, y, r + 2.4), (14, 44, 18), 2)
        im.raised(im.oval(x, y, r), np.array((120, 200, 70)) * (1.2 - .4 * np.hypot(im.xx - x, im.yy - y) / r)[..., None], r * .95, .8, 1., 60, shadow=0)
        im.sign(kind, x, y, r * .36, (14, 56, 16), (214, 255, 150))
    for k in range(10):   # Glands that fill with the music.
        x = 38 + k * 21.5
        im.raised(im.blob((x - 9, 180), (x - 7, 148), (x, 142), (x + 7, 148), (x + 9, 180), (x + 7, 207), (x, 213), (x - 7, 207)), tone * .85, 4, 1.2, .8, 26, bump * .4, 2)
        im.sunk(im.box(x - 5, 148, 10, 58, 5), (5, 26, 9), 2)
    def screen(h):  # noqa: E306
        it = Plate(WIDE, h)
        skin, rough = flesh(it)
        it.raised(it.blob((6, h * .5), (3, 12), (22, 6), (44, 1), (56, 9), (110, 5), (140, 8), (176, 4), (216, 9), (232, 1), (254, 6), (273, 16), (268, h * .4), (273, h * .72), (264, h - 10), (232, h - 3), (180, h - 8), (138, h - 2), (92, h - 8), (40, h - 2), (10, h - 12)), skin, 9, 1.2, .8, 26, rough, solid=True)
        gap = it.blob((15, h * .5), (18, 26), (36, 15), (90, 17), (138, 14), (190, 17), (240, 14), (257, 28), (261, h * .5), (257, h - 26), (238, h - 14), (186, h - 17), (138, h - 14), (88, h - 17), (38, h - 14), (18, h - 27))
        it.sunk(gap, (4, 20, 8), 3)
        for x, up, long in ((62, 1, 17), (92, 1, 11), (128, 1, 8), (178, 1, 13), (222, 1, 16), (46, 0, 10), (82, 0, 14), (150, 0, 9), (196, 0, 15), (232, 0, 9)):   # Teeth.
            y = 12 if up else h - 12
            gap *= 1 - it.poly(*curve([(x - 5, y), (x - 1, y + (long if up else -long)), (x + 1, y + (long if up else -long)), (x + 5, y)]))
        teeth = it.blob((15, h * .5), (18, 26), (36, 15), (90, 17), (138, 14), (190, 17), (240, 14), (257, 28), (261, h * .5), (257, h - 26), (238, h - 14), (186, h - 17), (138, h - 14), (88, h - 17), (38, h - 14), (18, h - 27)) - gap
        it.raised(np.clip(teeth, 0, 1), (206, 222, 150), 4, 1.1, .8, 40, shadow=2)
        it.hole(gap, .07)
        return it.done()
    rows = Plate(WIDE, 268)
    skin, rough = flesh(rows)
    rows.raised(rows.blob((6, 130), (3, 40), (8, 8), (60, 4), (138, 8), (214, 3), (268, 8), (273, 50), (268, 130), (273, 210), (266, 258), (200, 264), (138, 259), (70, 265), (10, 258), (3, 214)), skin, 11, 1.2, .8, 26, rough, solid=True)
    rows.sunk(rows.blob((17, 134), (15, 40), (22, 20), (80, 17), (138, 19), (200, 16), (254, 20), (261, 42), (258, 134), (261, 226), (252, 247), (196, 251), (138, 248), (78, 251), (24, 247), (15, 228)), (6, 30, 11), 4)
    def iris(it):  # noqa: E306
        far, turn = np.hypot(it.xx - 18, it.yy - 18), np.arctan2(it.yy - 18, it.xx - 18)
        ray = .75 + .25 * np.sin(turn * 23 + 2 * np.sin(turn * 5)) * np.clip(far / 17, 0, 1)
        it.lay(it.oval(18, 18, 17), (np.array((255, 214, 40)) * (1 - far / 17)[..., None] + np.array((36, 170, 40)) * (far / 17)[..., None]) * ray[..., None])
        it.lay(np.clip(it.oval(18, 18, 17.5) - it.oval(18, 18, 15.8), 0, 1), (10, 46, 14))
        it.alpha = it.oval(18, 18, 17.5)
    def lid(it):  # noqa: E306
        skin, rough = flesh(it)
        it.raised(it.oval(34, 34, 33.5), skin * .95, 26, .8, .8, 26, rough, solid=True)
        it.lay(np.clip(1 - np.abs(it.yy - 40 + 8 * ((it.xx - 34) / 33) ** 2) / 1.1, 0, 1) * it.oval(34, 34, 33), (10, 34, 12))
    return {"main": im.done(), "view": screen(146), "wide": screen(212), "list": rows.done(), "digits": digits(14, 24, slime, 2.4, .04, 1.4, .6), "iris": single(36, 36, iris), "lid": single(68, 68, lid)}, {
        "hole": [15, 13, 246, -26], "clock": [["main", x, 61] for x in (140, 151, 165, 184, 198)], "colon": ["main", 181, 68, 78], "ink": "96ff5a", "crawl": ["main", 144, 58, 96, "VT323", 20],
        "bars": ["main", 34, 205, 10, 8, 13.5, 56, 0, "2f9c2a", "b4ff5a"], "peak": "e6ffb0", "eye": ["main", 72, 84], "rows": [24, 28, 228, 214], "list": ["5fd84e", "e6ffb0", "17501c"], "lamp": ["main", 226, 74, 3]}


# ---- Blue: dark steel with two corners cut off, and the green on black that the player had as it came.

def steel():
    ink, light, sea, key = (206, 216, 236), (14, 17, 26), (9, 12, 16), (112, 121, 142)
    lcd = lambda im: np.array(sea) * (1.15 - .35 * im.yy / im.h)[..., None] * (1 - .07 * (im.yy % 2 < 1))[..., None]  # noqa: E731
    def shell(w, h, title):  # noqa: E306
        im = Plate(w, h)
        im.raised(im.poly((11, 0), (w, 0), (w, h - 11), (w - 11, h), (0, h), (0, 11)), brushed(im, (86, 94, 113)), 2.4, 1, .6, solid=True)
        im.sunk(im.box(13, 4, w - 48, 11, 1), (22, 26, 38), 1)
        im.glow(im.box(13, 15.4, w - 48, .8), (70, 150, 255), 1.3, .5)
        im.words(title.upper(), 18, 12.8, "ChakraPetch", 9, (226, 240, 255))
        for k in range(2):
            im.raised(im.box(w - 28 + k * 12, 5.5, 10, 9, 1.5), key, 1.2, 1, .3, shadow=0)
        im.lay(im.box(w - 25.5, 11, 5, 1.4), ink)
        for a, b in (((w - 13.6, 7.6), (w - 8.4, 12.4)), ((w - 8.4, 7.6), (w - 13.6, 12.4))):
            im.lay(im.mask(lambda d: d.line([(a[0] * S, a[1] * S), (b[0] * S, b[1] * S)], fill=255, width=int(1.4 * S))), ink)
        return im
    im = shell(WIDE, 120, "Winamp")
    im.sunk(im.box(94, 22, 174, 60, 2), lcd(im), 2)
    im.raised(im.box(10, 24, 40, 40, 4), key, 2.4, 1, .5)   # One large key for what one does most.
    im.sign("play", 29, 44, 9, (120, 190, 255), light)
    for (x, y, w, h), kind in zip(((54, 24, 32, 18), (54, 46, 32, 18), (10, 68, 24, 16), (38, 68, 20, 16), (62, 68, 24, 16)), ("pause", "stop", "back", "out", "next")):
        im.raised(im.box(x, y, w, h, 2.5), key, 2, 1, .5)
        im.sign(kind, x + w / 2, y + h / 2, 3.6, ink, light)
    im.words("Volume", 10, 101, "Poppins", 7.5, ink, "ls", light)
    for k in range(14):
        im.lay(im.box(44 + k * 3.2, 104 - k * .8 - 3, 2, k * .8 + 3), (70, 214, 84) if k < 10 else (52, 58, 74))
    im.sunk(im.box(96, 91, 170, 5, 2.5), (20, 23, 34), 1.4)
    for k, name in enumerate(("Repeat", "Shuffle", "Equalizer")):
        x = 96 + k * 57
        im.lay(im.oval(x + 4, 108, 2.6), (60, 64, 78))
        im.lay(im.oval(x + 4, 108, 1.9), (70, 224, 84) if k != 1 else (40, 46, 62))
        im.words(name, x + 10, 111, "Poppins", 7.5, ink, "ls", light)
    eq = shell(WIDE, 98, "Winamp Equalizer")
    for k, name in enumerate(("Pre", "31", "62", "125", "250", "500", "1k", "2k", "4k", "8k", "16k")):
        x = 22 + k * 23 + (3 if k else -3)
        eq.sunk(eq.box(x - 1.5, 24, 4, 56, 2), (20, 23, 34), 1.2)
        for j in range(5):
            eq.lay(eq.box(x + 7, 26 + j * 13, 3, .8), (52, 58, 74))
        eq.words(name, x, 91, "Poppins", 7, ink, "ms", light)
    def screen(h):  # noqa: E306
        it = shell(WIDE, h, "Visuals")
        it.sunk(it.box(8, 20, 260, h - 28, 2), (4, 10, 30), 2)
        it.hole(it.box(8, 20, 260, h - 28, 2), .08)
        return it.done()
    rows = shell(WIDE, 286, "Winamp Playlist")
    rows.sunk(rows.box(8, 21, 260, 238, 2), (8, 10, 14), 1.6)
    for k, name in enumerate(("Add", "Remove", "Sort", "Save")):
        rows.raised(rows.box(8 + k * 66, 264, 61, 15, 2.5), key, 2, 1, .5)
        rows.words(name, 38.5 + k * 66, 274.8, "Poppins", 7.5, ink, "ms", light)
    cap = lambda it: (it.raised(it.box(1, 1, 14, 9, 2), (176, 186, 208), 2, 1, .5, solid=True), it.lay(it.box(3, 4.8, 10, 1.4), (120, 190, 255)))  # noqa: E731
    slide = lambda it: (it.raised(it.box(1, 1, 18, 11, 2), (176, 186, 208), 2, 1, .5, solid=True), it.lay(it.box(9.2, 3, 1.6, 7), (120, 190, 255)))  # noqa: E731
    return {"main": im.done(), "eq": eq.done(), "view": screen(128), "wide": screen(214), "list": rows.done(), "digits": digits(13, 23, (56, 236, 72), 2.4, .06, 0, .6), "cap": single(16, 11, cap), "slide": single(20, 13, slide)}, {
        "hole": [8, 20, 260, -28], "clock": [["main", x, 50] for x in (99, 110, 123, 141, 154)], "colon": ["main", 138, 57, 66], "ink": "38ec48", "crawl": ["main", 101, 38, 154, "VT323", 20],
        "bars": ["main", 178, 77, 14, 4, 2, 34, 2, "1fc034", "f0e040", "ff5030"], "peak": "c4c8d4", "sliders": ["eq", 12, 22, 23, 48, 11], "seek": ["main", 96, 87, 170], "lamp": ["main", 261, 29, 2], "rows": [13, 26, 250, 228], "list": ["38ec48", "ffffff", "1d4c9e"]}


book = {}
for name, make in (("car", car), ("deck", deck), ("pod", pod), ("steel", steel)):
    parts, moves = make()
    sheet, places = pack(parts, WIDE * 3)
    sheet.save(HERE / f"skin-{name}.png", optimize=True)
    book[name] = {"parts": places, **moves}
(HERE / "skins.json").write_text(json.dumps(book) + "\n")
