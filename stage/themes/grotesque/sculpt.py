#!/usr/bin/env python3
"""Carves every stone and oak face of this theme and writes them to carvings.bin. Run it after a change: ./sculpt.py [NAME...]

A face looks along +z, is about one unit wide and is carved with its mouth half open. The shader closes it."""
import json
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from clay import LIGHTS, Clay, smin, smooth

HERE = Path(__file__).resolve().parent


class Face(Clay):
    """Clay that knows where its eyes, mouth, teeth and leaves are."""

    def __init__(self, step):
        super().__init__(step)
        self.eyes, self.still, self.moving, self.leaves, self.hooks = [], [], [], [], None
        self.jaw_wide, self.jaw_low, self.hinge = .34, -.95, (-.12, -.05)

    def front(self, x, y):
        i, j = (round((v - low) / self.step) for v, low in zip((x, y), self.low))
        return self.low[2] + self.step * np.flatnonzero(self.d[i, j] < 0)[-1]

    def eye(self, x, y, r, wide, tall, tilt=0., rim=.022, deep=.62):
        """A socket cut like an almond, with a raised rim, for a ball that is put in later."""
        z = self.front(x, y) - r * deep
        u, v = np.abs(self.at[0]) - x, self.at[1] - y
        c, s = np.cos(np.radians(tilt)), np.sin(np.radians(tilt))
        u, v = c * u + s * v, -s * u + c * v
        almond = (np.abs(v) - tall * (1 - (u / wide) ** 2)) * .8
        near = np.maximum(almond, z - self.at[2])
        self.raise_(np.maximum(near - rim, z - self.at[2]), rim * .8)
        self.cut(np.maximum(near, z - r * 1.3 - self.at[2]), .012)
        self.cut(self.egg((x, y, z), (wide * .99, r * 1.17, r * 1.17), both=True), .008)
        self.eyes, self.lid_wide = [(x, y, z, r)], wide * .94

    def mouth(self, y, wide, gap, smile=0., lip=.03, back=.12, deep=.16):
        x, yy, z = self.at
        self.line = lambda x: y + smile * np.minimum(1, np.abs(x) / wide) ** 2
        self.mouth_wide, self.gap, self.back = wide, gap, back
        opening = np.abs(yy - self.line(x)) - gap * np.sqrt(np.maximum(0, 1 - (x / wide) ** 2)) + .05 * np.maximum(0, np.abs(x) / wide - 1)
        self.lips = np.maximum(opening, back - z)
        if lip:
            self.raise_(np.maximum(opening - lip, back - z), lip * .75, .03)
        self.cut(self.lips, .025)
        self.cut(self.egg((0, y, back + .1), (wide * .86, deep, .24)), .03)

    def tooth(self, d, moves=False):
        (self.moving if moves else self.still).append(d)
        self.add(d, .008)

    def teeth(self, n, wide, half, z, upper=True, lower=True):
        """Rows of square teeth on a curve, as a carver cuts them."""
        for side, use in ((1, upper), (-1, lower)):
            for k in range(n * use):
                x = (k + .5) / n * wide
                y = self.line(x) + side * (self.gap * (1 - .4 * (x / self.mouth_wide) ** 2) + half * .1)
                self.tooth(self.block((x, y, z - .35 * x * x / wide), (wide / n * .46, half, .035), both=True, soft=.012), side < 0)

    def sprout(self, *args, **more):
        d = self.leaf(*args, **dict(more, thick=max(more.get("thick", .022), 1.35 * self.step)))   # Thinner than the net, it would have holes.
        self.leaves.append((d, np.array(args[0]), args[1]))
        self.add(d, .012)

    def weights(self, p):
        """How far each point goes along with the jaw, the brow, the hooked fingers and a breeze."""
        x, y, z = np.abs(p[:, 0]), p[:, 1], p[:, 2]
        near = .02 + .20 * smooth(self.mouth_wide * .92, self.mouth_wide * 1.5, x)
        jaw = smooth(near, -near, y - self.line(x)) * smooth(self.hinge[1] - .05, self.hinge[1] + .16, z) * smooth(self.jaw_wide + .12, self.jaw_wide - .06, x)
        jaw = jaw * smooth(self.jaw_low - .05, self.jaw_low + .05, y)
        for group, to in ((self.still, 0), (self.moving, 1)):
            for d in group:
                jaw = np.where(self.sample(d, p) < self.step * .7, to, jaw)
        ex, ey, _, r = self.eyes[0]
        brow = smooth(r * .7, r * 1.5, y - ey) * smooth(r * 4.6, r * 2., y - ey) * smooth(r * 3.4, r * 1.4, np.abs(x - ex)) * smooth(.0, .15, z)
        hook = smooth(.16, .32, x) * smooth(.34, .16, np.abs(y - self.hooks)) * smooth(.1, .25, z) if self.hooks else 0 * x
        sway = np.zeros(len(p))
        for d, root, long in self.leaves:
            on = self.sample(d, p) < self.step * .6
            sway = np.where(on, np.maximum(sway, np.clip(np.linalg.norm(np.stack([x, y, z], 1) - np.abs(root) * [1, np.sign(root[1]), 1], axis=1) / long, 0, 1) ** 1.5), sway)
        deep = smooth(self.mouth_wide * 1.1, self.mouth_wide * .8, x) * smooth(.28, .18, np.abs(y - self.line(x)))
        throat = deep * smooth(self.back + .20, self.back + .02, z)
        return np.stack([jaw, brow, hook, sway], 1), throat


# The four who lead. One for each mic.

def beast(step=.0155):
    """A lion that a carver knew from hearsay: a mane of flames, a broad muzzle and a tongue."""
    f = Face(step)
    x, y, z = f.at
    f.add(f.egg((0, .03, -.14), (.72, .74, .25)))
    a, r = np.arctan2(np.abs(x), y), np.hypot(x, y - .03)
    f.ripple((.030 * np.cos(a * 15 + 7 * r) + .012 * np.cos(a * 45 + 21 * r)) * smooth(.34, .5, r) + .10 * smooth(.45, .75, r) * np.cos(a * 7.5 + 3.5 * r) ** 2)
    f.add(f.egg((0, .10, .06), (.41, .37, .36)), .05)
    f.add(f.egg((.23, -.10, .18), (.19, .20, .20), both=True), .08)
    f.add(f.egg((0, -.12, .34), (.24, .18, .24)), .08)
    f.add(f.egg((0, -.38, .24), (.22, .15, .24)), .07)
    f.add(f.limb([(.05, .16, .43), (.20, .27, .37), (.35, .20, .22)], [.055, .075, .045], both=True), .05)
    f.add(f.limb([(0, .26, .36), (0, .0, .55)], [.06, .085]), .06)
    f.add(f.egg((.115, -.14, .52), (.125, .105, .11), both=True), .03)
    f.add(f.egg((0, -.015, .62), (.115, .068, .06)), .02)
    f.cut(f.egg((.052, -.035, .665), (.028, .022, .045), both=True), .012)
    f.add(f.egg((.37, .43, .04), (.14, .15, .09), (0, 0, -35), both=True), .04)
    f.cut(f.egg((.375, .43, .13), (.085, .095, .07), (0, 0, -35), both=True), .02)
    for k in range(3):
        f.engrave(np.maximum(np.abs(y - .36 - .055 * k + .5 * x * x) - .010, np.abs(x) - .17 + .03 * k), .022)
    for px, py in ((.09, -.10), (.15, -.12), (.115, -.165), (.18, -.17)):
        f.cut(f.egg((px, py, f.front(px, py)), (.012, .012, .02), both=True), .006)
    f.eye(.185, .125, .098, .135, .078, 12)
    f.mouth(-.265, .29, .085, .075, .022, .10)
    f.teeth(3, .17, .035, .50)
    f.tooth(f.limb([(.21, -.19, .44), (.205, -.285, .465)], [.036, .010], both=True))
    f.tooth(f.limb([(.135, -.37, .47), (.135, -.295, .49)], [.030, .009], both=True), True)
    tongue = smin(f.egg((0, -.335, .42), (.115, .032, .22)), f.limb([(0, -.335, .60), (0, -.40, .665), (0, -.50, .655)], [.06, .066, .042]), .08)
    f.tooth(tongue, True)
    f.leaves.append((tongue, np.array([0, -.335, .40]), .5))   # It wags.
    f.jaw_low = -.56
    return f


def fool(step=.0155):
    """The mouth-puller: a fool in an eared hood who hooks his cheeks apart."""
    f = Face(step)
    x, y, z = f.at
    f.add(f.egg((0, .15, -.08), (.53, .56, .36)))
    f.add(f.egg((0, -.52, -.1), (.62, .26, .30)), .08)
    f.ripple(.016 * np.cos(np.arctan2(np.abs(x), y + .1) * 17) * smooth(.40, .55, np.hypot(x, y)))
    f.cut(f.egg((0, .02, .38), (.39, .47, .42)), .04)
    f.add(f.limb([(.30, .55, -.02), (.50, .76, .06), (.68, .70, .16), (.74, .54, .20)], [.12, .12, .085, .045], both=True), .05)
    f.cut(f.limb([(.36, .60, .12), (.52, .75, .19), (.67, .69, .26)], [.035, .06, .025], both=True), .03)
    f.add(f.egg((.755, .47, .21), (.07, .07, .07), both=True), .01)
    f.cut(f.block((.755, .44, .25), (.012, .04, .06), both=True), .01)
    f.add(f.egg((0, .06, .05), (.355, .42, .35)), .02)
    f.add(f.egg((.215, -.13, .25), (.16, .15, .15), both=True), .06)
    f.add(f.egg((0, -.38, .16), (.27, .18, .25)), .07)
    f.add(f.limb([(0, .16, .36), (0, .02, .47), (0, -.055, .53)], [.045, .062, .088]), .04)
    f.add(f.egg((.078, -.075, .465), (.052, .046, .06), both=True), .02)
    f.cut(f.egg((.042, -.12, .515), (.024, .025, .04), both=True), .01)
    f.add(f.limb([(.055, .22, .39), (.16, .30, .35), (.29, .23, .25)], [.034, .046, .026], both=True), .03)
    for k in range(3):
        f.engrave(np.maximum(np.abs(y - .345 - .05 * k - .02 * np.cos(x * 16)) - .008, np.abs(x) - .20 + .02 * k), .020)
    f.eye(.155, .115, .088, .118, .070, -10)
    for k in range(3):  # Crow's feet.
        f.engrave(np.maximum(np.abs((y - .10) - (np.abs(x) - .28) * (.5 - .5 * k)) - .006, np.maximum(.285 - np.abs(x), np.abs(x) - .36)), .016)
    f.mouth(-.275, .335, .088, .03, .026, .06)
    f.teeth(4, .20, .034, .405)
    tongue = smin(f.egg((0, -.345, .32), (.13, .035, .22)), f.limb([(0, -.345, .48), (0, -.405, .545), (0, -.475, .545)], [.062, .068, .05]), .08)
    f.tooth(tongue, True)
    f.leaves.append((tongue, np.array([0, -.345, .30]), .5))
    # His hands: three fingers in the corner of the mouth and a thumb under it.
    f.add(f.limb([(.56, -.36, .24), (.62, -.62, .12), (.62, -.98, .02)], [.075, .10, .13], both=True), .02)
    f.add(f.limb([(.585, -.50, .185), (.60, -.56, .16)], [.135, .14], both=True), .02)
    f.add(f.egg((.545, -.27, .29), (.095, .125, .095), (0, 0, 15), both=True), .03)
    for k in range(3):
        y0 = -.175 - .072 * k
        f.add(f.limb([(.55, y0, .34), (.49, y0 + .015, .425), (.395, y0 + .008, .425), (.315, -.235 - .036 * k, .335)], [.037, .039, .035, .030], both=True), .004)
    f.add(f.limb([(.54, -.36, .33), (.45, -.405, .40), (.36, -.39, .37)], [.042, .040, .034], both=True), .012)
    f.hooks, f.jaw_low = -.28, -.50
    return f


def leafman(step=.0155):
    """The Green Man: a face that is half oak tree, with branches growing out of his mouth."""
    f = Face(step)
    x, y, z = f.at
    f.add(f.egg((0, .04, .02), (.37, .44, .34)))
    f.add(f.egg((.205, -.08, .22), (.16, .15, .16), both=True), .06)
    f.add(f.egg((0, -.34, .16), (.25, .19, .25)), .07)
    f.add(f.limb([(0, .17, .35), (0, .02, .45), (0, -.06, .49)], [.048, .06, .07]), .04)
    f.add(f.egg((.075, -.075, .44), (.055, .045, .055), both=True), .02)
    f.cut(f.egg((.040, -.112, .475), (.022, .022, .035), both=True), .01)
    f.add(f.limb([(.05, .19, .38), (.17, .27, .35), (.30, .19, .24)], [.035, .05, .03], both=True), .03)
    for k in range(2):
        f.engrave(np.maximum(np.abs(y - .315 - .05 * k + .7 * x * x) - .009, np.abs(x) - .16), .022)
    f.eye(.16, .10, .088, .125, .068, 8)
    f.mouth(-.265, .20, .080, .02, .030, .06)
    f.teeth(3, .13, .030, .375)
    for c, long, wide, turn in [((.33, -.02, .10), .46, .17, (-30, 0, -88)), ((.31, -.20, .12), .44, .16, (-30, 0, -118)),
                                ((.33, .16, .08), .46, .17, (-30, 0, -62)), ((.24, .29, .12), .48, .17, (-32, 0, -36)),
                                ((.20, -.38, .18), .46, .15, (-18, 0, -146))]:
        f.sprout(c, long, wide, turn, both=True)
    f.sprout((0, .31, .22), .52, .18, (-28, 0, 0))
    f.sprout((.12, .29, .25), .36, .13, (-12, 0, -16), both=True, thick=.02)
    f.sprout((.09, -.41, .28), .42, .14, (-10, 0, -168), both=True)
    f.sprout((0, -.40, .33), .42, .14, (-4, 0, 180), thick=.024)
    f.add(f.limb([(.17, -.27, .36), (.24, -.29, .44), (.32, -.22, .43)], [.030, .030, .022], both=True), .012)
    f.sprout((.28, -.25, .43), .34, .12, (-22, 0, -58), both=True, thick=.02)
    f.sprout((.25, -.29, .43), .30, .11, (-14, 0, -128), both=True, thick=.02)
    f.jaw_wide = .30
    return f


def horned(step=.0155):
    """A gargoyle: ram's horns, ears like a bat's and a long snout."""
    f = Face(step)
    x, y, z = f.at
    f.add(f.egg((0, .10, -.02), (.34, .35, .34)))
    f.add(f.limb([(0, -.1, -.1), (0, -.62, -.16)], [.27, .40]), .08)
    f.ripple(.022 * np.cos(np.hypot(x, y - .2) * 40) * smooth(-.30, -.42, y))
    horn = f.limb([(.17, .34, .12), (.31, .58, .06), (.50, .72, .02), (.68, .66, .06), (.74, .50, .12)], [.105, .092, .072, .05, .016], both=True)
    along = np.arctan2(y - .42, np.abs(x) - .46)
    f.add(horn + .010 * np.cos(along * 26), .03)
    f.add(f.egg((.52, .13, -.02), (.29, .125, .045), (0, 25, 22), both=True), .03)
    f.cut(f.egg((.54, .135, .035), (.22, .08, .04), (0, 25, 22), both=True), .015)
    f.add(f.egg((.19, -.03, .20), (.16, .13, .15), both=True), .05)
    f.add(f.limb([(0, .08, .26), (0, -.02, .56)], [.17, .115]), .07)
    f.add(f.egg((.065, -.0, .63), (.075, .062, .07), both=True), .03)
    f.cut(f.egg((.072, .005, .695), (.034, .026, .05), both=True), .012)
    for k in range(3):
        f.engrave(np.maximum(np.abs(z - .40 - .06 * k + .25 * np.abs(x)) - .010, .04 - y), .018)
    f.add(f.limb([(.03, .13, .45), (.19, .27, .35), (.36, .37, .14)], [.055, .075, .035], both=True), .04)
    f.add(f.limb([(0, -.30, .12), (0, -.32, .46)], [.17, .095]), .06)
    f.add(f.limb([(0, -.38, .48), (0, -.50, .55), (0, -.60, .52)], [.06, .038, .008]), .03)
    f.add(f.limb([(.24, -.24, .14), (.38, -.36, .08), (.46, -.52, .06)], [.07, .045, .008], both=True), .04)
    f.eye(.175, .125, .090, .130, .064, 24)
    f.mouth(-.175, .235, .080, .055, .018, .02, .13)
    for k in range(4):
        zz = .56 - .10 * k
        f.tooth(f.limb([(.085 + .022 * k, -.085, zz), (.085 + .022 * k, -.165 if k else -.225, zz + .01)], [.037, .008], both=True))
        f.tooth(f.limb([(.075 + .024 * k, -.265, zz - .05), (.075 + .024 * k, -.195, zz - .045)], [.034, .008], both=True), True)
    tongue = smin(f.egg((0, -.255, .34), (.085, .034, .24)), f.limb([(0, -.25, .50), (0, -.255, .64), (0, -.315, .71)], [.055, .06, .035]), .06)
    f.tooth(tongue, True)
    f.leaves.append((tongue, np.array([0, -.255, .35]), .5))
    f.jaw_wide = .22
    return f


# The choir: smaller, plainer, and each of them somebody.
SMALL = .032


def monk():
    f = Face(SMALL)
    x, y, z = f.at
    f.add(f.egg((0, .10, -.08), (.56, .62, .38)))
    f.add(f.egg((0, -.55, -.1), (.66, .28, .32)), .10)
    f.cut(f.egg((0, .02, .40), (.37, .50, .42)), .04)
    f.ripple(.02 * np.cos(np.hypot(x, y - .1) * 44) * smooth(.42, .5, np.hypot(x, y - .1)))
    f.add(f.egg((0, .02, .06), (.34, .42, .34)), .02)
    f.add(f.egg((.19, -.12, .24), (.15, .14, .14), both=True), .06)
    f.add(f.limb([(0, .16, .36), (0, -.05, .49)], [.05, .08]), .04)
    f.add(f.limb([(.05, .29, .37), (.17, .29, .34), (.28, .20, .25)], [.035, .045, .03], both=True), .03)
    f.eye(.15, .11, .092, .125, .072, -10)
    f.mouth(-.27, .17, .085, .0, .036, .06)
    f.jaw_low, f.jaw_wide = -.40, .22
    return f


def pig():
    f = Face(SMALL)
    x, y, z = f.at
    f.add(f.egg((0, .02, .0), (.48, .47, .38)))
    f.add(f.egg((.27, -.12, .12), (.20, .22, .20), both=True), .08)
    f.add(f.limb([(0, .02, .25), (0, -.02, .56)], [.23, .155]), .06)
    f.add(f.egg((0, -.01, .66), (.185, .145, .05)), .02)
    f.cut(f.egg((.07, -.01, .72), (.036, .055, .06), both=True), .012)
    f.add(f.egg((.38, .46, .12), (.17, .26, .07), (35, 0, -38), both=True), .04)
    f.cut(f.egg((.38, .44, .20), (.10, .18, .06), (35, 0, -38), both=True), .02)
    f.add(f.limb([(0, -.34, .1), (0, -.34, .42)], [.20, .12]), .06)
    f.eye(.215, .17, .078, .105, .062, 10)
    f.mouth(-.235, .25, .075, .06, .022, .05)
    f.tooth(f.limb([(.17, -.31, .42), (.21, -.17, .47)], [.036, .012], both=True), True)
    return f


def fox():
    f = Face(SMALL)
    x, y, z = f.at
    f.add(f.egg((0, .08, .0), (.42, .36, .34)))
    f.add(f.egg((.30, -.08, .04), (.22, .22, .16), (0, 0, 30), both=True), .06)
    f.ripple(.018 * np.cos(np.arctan2(np.abs(x), -y + .3) * 26) * smooth(.30, .42, np.hypot(x, y)) * smooth(.1, -.1, y))
    f.add(f.limb([(0, .06, .25), (0, -.06, .66)], [.17, .075]), .08)
    f.add(f.egg((0, -.03, .745), (.05, .04, .045)), .01)
    f.add(f.limb([(.24, .32, .02), (.36, .74, .0)], [.17, .02], both=True), .04)
    f.cut(f.limb([(.25, .36, .17), (.35, .66, .06)], [.09, .01], both=True), .02)
    f.add(f.limb([(0, -.24, .1), (0, -.25, .55)], [.13, .05]), .05)
    f.add(f.limb([(.05, .20, .34), (.26, .29, .22)], [.04, .035], both=True), .03)
    f.eye(.165, .115, .082, .13, .058, 24)
    f.mouth(-.165, .24, .060, .07, .016, .02, .10)
    for k in range(3):
        f.tooth(f.limb([(.05 + .025 * k, -.11, .62 - .11 * k), (.05 + .025 * k, -.18, .62 - .11 * k)], [.024, .006], both=True))
    f.jaw_wide = .22
    return f


def ram():
    f = Face(SMALL)
    x, y, z = f.at
    f.add(f.egg((0, .10, .0), (.32, .36, .34)))
    turns = np.linspace(-.3, 1.55, 16) * 2 * np.pi
    path = [(.42 + .27 * (1 - .55 * k / 15) * np.sin(a), .10 + .30 * (1 - .55 * k / 15) * np.cos(a), .02 + .16 * k / 15) for k, a in enumerate(turns)]
    coil = f.limb(path, [.115 - .085 * k / 15 for k in range(16)], both=True)
    f.add(coil + .012 * np.cos(np.arctan2(y - .10, np.abs(x) - .42) * 18), .02)
    f.add(f.limb([(0, .10, .24), (0, -.20, .46)], [.19, .135]), .07)
    f.ripple(.022 * np.cos(x * 34) * np.cos(y * 34) * smooth(.20, .30, y) * smooth(.3, .2, np.abs(x)))
    f.cut(f.egg((.06, -.17, .60), (.035, .022, .04), (0, 0, 30), both=True), .012)
    f.add(f.egg((0, -.24, .04), (.27, .30, .25)), .06)
    f.add(f.limb([(0, -.36, .1), (0, -.38, .36)], [.17, .115]), .06)
    f.eye(.175, .12, .080, .115, .058, -8)
    f.mouth(-.295, .19, .060, .02, .022, .04)
    f.teeth(3, .10, .03, .44, upper=False)
    f.jaw_wide = .24
    return f


def owl():
    f = Face(SMALL)
    x, y, z = f.at
    f.add(f.egg((0, .02, -.02), (.52, .56, .36)))
    r = np.hypot(np.abs(x) - .20, y - .12)
    f.add(f.egg((.20, .12, .26), (.25, .25, .10), both=True), .03)
    f.ripple(.012 * np.cos(np.arctan2(y - .12, np.abs(x) - .20) * 18) * smooth(.12, .16, r) * smooth(.27, .24, r))
    row = np.floor(y / .11)
    f.ripple(-.02 * np.abs(np.cos((x + .07 * (row % 2)) * np.pi / .14)) * (1 - (y / .11 - row)) * smooth(-.12, -.2, y - .35 * np.abs(x)))
    f.add(f.limb([(.30, .44, .10), (.46, .78, .04)], [.13, .015], both=True), .05)
    f.add(f.limb([(0, .20, .32), (0, .04, .52), (0, -.12, .60), (0, -.20, .56)], [.05, .105, .06, .012]), .02)
    f.eye(.20, .12, .115, .135, .118, 0, .026, .5)
    f.mouth(-.175, .135, .055, .05, .0, .16, .09)
    f.add(f.limb([(0, -.27, .30), (0, -.25, .46)], [.07, .03]), .03)
    f.jaw_wide = .13
    return f


def wildman():
    f = Face(SMALL)
    x, y, z = f.at
    f.add(f.egg((0, .02, -.08), (.60, .66, .32)))
    f.add(f.egg((0, -.50, .08), (.36, .42, .26)), .10)
    a, r = np.arctan2(np.abs(x), y), np.hypot(x, y)
    f.ripple((.034 * np.cos(a * 16 + 5 * np.sin(r * 9)) + .012 * np.cos(a * 38 + 9 * np.sin(r * 9))) * smooth(.28, .42, r))
    f.add(f.egg((0, .06, .08), (.33, .34, .34)), .02)
    f.add(f.egg((.18, -.05, .27), (.14, .12, .14), both=True), .05)
    f.add(f.limb([(0, .16, .38), (0, -.03, .52)], [.05, .085]), .04)
    f.add(f.limb([(.04, .20, .41), (.17, .27, .37), (.31, .17, .25)], [.05, .06, .035], both=True), .02)
    f.add(f.limb([(.03, -.13, .47), (.16, -.17, .42), (.30, -.28, .28)], [.05, .06, .02], both=True), .02)
    f.eye(.155, .095, .086, .115, .064, 6)
    f.mouth(-.265, .18, .075, .0, .02, .06)
    f.teeth(3, .11, .028, .37, lower=False)
    return f


def spout():
    """The one that carries the rain away. Long in the neck, with a pipe for a throat."""
    f = Face(SMALL)
    x, y, z = f.at
    f.add(f.limb([(0, -.30, -.40), (0, -.22, -.1), (0, .0, .1)], [.36, .30, .26]))
    f.ripple(.02 * np.cos(z * 42 + 8 * np.abs(x)) * smooth(.05, -.1, z))
    f.add(f.egg((0, .10, .14), (.31, .29, .34)), .05)
    f.add(f.limb([(0, .08, .34), (0, -.0, .66)], [.18, .13]), .07)
    f.add(f.egg((.07, .06, .74), (.07, .055, .06), both=True), .03)
    f.cut(f.egg((.075, .065, .79), (.03, .022, .04), both=True), .01)
    f.add(f.limb([(.24, .22, .08), (.46, .40, -.12), (.62, .44, -.30)], [.10, .085, .02], both=True), .04)
    f.cut(f.limb([(.28, .24, .17), (.50, .42, -.04)], [.05, .02], both=True), .02)
    f.add(f.limb([(.05, .20, .44), (.20, .31, .36), (.32, .32, .16)], [.05, .06, .03], both=True), .04)
    f.add(f.limb([(0, .30, .2), (0, .40, -.05), (0, .30, -.3)], [.03, .06, .04]), .03)
    f.add(f.limb([(0, -.24, .18), (0, -.27, .60)], [.17, .10]), .06)
    f.eye(.165, .155, .078, .108, .058, 18)
    f.mouth(-.115, .23, .090, .03, .02, .06, .13)
    for k in range(3):
        f.tooth(f.limb([(.10 + .02 * k, -.03, .66 - .12 * k), (.10 + .02 * k, -.11, .67 - .12 * k)], [.028, .006], both=True))
    f.jaw_wide = .22
    return f


# What they hang on. A ledge is a piece of one that goes on and on.

def ledge(oak):
    f = Clay(.034, (-.75, -.40, -.2), (.75, .34, .52))
    f.endless = True
    x, y, z = f.at
    slope = lambda top, low, y0, y1: top + (low - top) * np.clip((y1 - y) / (y1 - y0), 0, 1)
    f.add(np.maximum(np.maximum(z - .42, y - .28), .12 - y) * .9)
    f.add(np.maximum(np.maximum(z - slope(.38, .10, -.30, .12), y - .14), -.30 - y) * .8, .01)
    f.add(np.hypot(y - .095, z - .39) - .042, .015)
    f.add(np.hypot(y + .29, z - .10) - .045, .02)
    zag = np.abs((x * 4 + .5) % 1 - .5) * 2          # Four to a piece.
    if oak:
        f.engrave(np.maximum(np.abs(y - .02) - .030, .06 - np.abs((x * 12) % 1 - .5) / 6), .06)
        near = np.hypot(((x * 4) % 1 - .5) / 4, y + .13)
        f.raise_(near - .075 - .016 * np.cos(5 * np.arctan2(y + .13, ((x * 4) % 1 - .5) / 4)), .035, .02)
        f.engrave(near - .022, .03)
    else:
        line = np.abs(y + .095 - .115 * (zag * 2 - 1))
        f.raise_(line * .55 - .021, .040, .02)
        f.engrave(np.abs(line * .55 - .045) - .006, .016)
        f.cut(f.block((0, .285, .44), (.9, .02, .02)), .01)
    return f


def block():
    """A corbel stone, dressed at the edges and left rough in the middle."""
    f = Clay(.055, (-.66, -.66, -.2), (.66, .66, .26))
    x, y, z = f.at
    f.add(f.block((0, 0, -.05), (.56, .56, .19), soft=.03))
    f.raise_(np.maximum(np.abs(x), np.abs(y)) - .44, .035, .03)
    f.ripple(.007 * np.sin(x * 37 + y * 21) * np.sin(y * 45 - x * 13))
    return f


def shard(oak, seed):
    """What the wall breaks into: a lump with flat fresh faces, or a splintered board."""
    f = Clay(.045, (-.95, -.6, -.4), (.95, .6, .4))
    x, y, z = f.at
    rng = np.random.default_rng(seed)
    if oak:
        f.add(f.block((0, 0, 0), (.85, .21, .075), soft=.02))
        tear = lambda v: np.abs((v * 5.3 + .3 * seed) % 1 - .5) * .7 + np.abs((v * 13.7 + .2 * seed) % 1 - .5) * .35
        f.cut((.40 + .8 * tear(y + .15 * z) - x) * .5, .01)
        f.cut((.62 + .4 * tear(y + 3) + x) * .5, .01)
        f.engrave(np.abs(y - .04 * np.sin(x * 5) - .05) - .012, .03)
    else:
        f.add(f.block((0, 0, 0), (.70, .46, .25), soft=.03))
        for _ in range(7):
            way = rng.normal(size=3) * [1, 1, .8]
            way /= np.linalg.norm(way)
            f.cut(-(x * way[0] + y * way[1] + z * way[2] - rng.uniform(.27, .42)), .02)
        f.ripple(.010 * np.sin(x * 23 + y * 17) * np.sin(y * 29 - z * 19))
    return f


def candle():
    f = Clay(.04, (-.4, -.1, -.4), (.4, 1.15, .4))
    f.add(f.limb([(0, .05, 0), (0, .95, 0)], [.16, .145]))
    f.cut(f.egg((0, 1.13, 0), (.125, .10, .125)), .03)
    for a, low in ((.4, .45), (1.7, .22), (2.6, .60), (3.9, .35), (5.2, .5)):
        c, s = .155 * np.sin(a), .155 * np.cos(a)
        f.add(f.limb([(c, 1.0, s), (c * 1.06, low, s * 1.06)], [.035, .05]), .04)
    f.add(f.egg((0, .0, 0), (.33, .07, .33)), .03)
    return f


CARVINGS = dict(ledge=lambda: ledge(False), rail=lambda: ledge(True), block=block, candle=candle,
                stone1=lambda: shard(False, 3), stone2=lambda: shard(False, 8), board1=lambda: shard(True, 1), board2=lambda: shard(True, 4), beast=beast, fool=fool, leafman=leafman, horned=horned,
                monk=monk, pig=pig, fox=fox, ram=ram, owl=owl, wildman=wildman, spout=spout)


def ball(r, wide):
    """An eye with a drilled pupil, and the two lids over it: points, faces and which part each point is."""
    points, faces, part = [], [], []

    def sheet(rows, cols, f, what):
        base = len(points)
        points.extend(f(v / rows, 2 * np.pi * u / cols) for v in range(rows + 1) for u in range(cols + 1))
        part.extend([what] * ((rows + 1) * (cols + 1)))
        faces.extend(q[::-1] if what > 1 else q for v in range(rows) for u in range(cols) for k in [base + v * (cols + 1) + u] for q in ((k, k + 1, k + cols + 1), (k + 1, k + cols + 2, k + cols + 1)))

    def eye(v, a):
        t = v * 1.9
        deep = r * (.70 if t < .30 else .965 if .60 < t < .68 else 1.)
        return deep * np.sin(t) * np.cos(a), deep * np.sin(t) * np.sin(a), deep * np.cos(t)

    def lid(up):
        def shell(v, a):
            t = min(v / .9, 1) * np.pi / 2
            s = r * (1.13 if v < .95 else 1.0)
            return s * np.sin(t) * np.cos(a) * wide / (r * 1.13), up * s * np.cos(t), up * s * np.sin(t) * np.sin(a)
        return shell
    sheet(19, 26, eye, 1)
    sheet(10, 26, lid(1), 2)
    sheet(10, 26, lid(-1), 3)
    return np.array(points, "f4"), np.array(faces, "i4"), np.array(part)


def coarser(p, faces, kind, cell):
    """The same net with fewer triangles: all points in one cell become the one nearest their middle."""
    _, home = np.unique(np.c_[np.floor(p / cell), kind].astype("i4"), axis=0, return_inverse=True)
    home = home.ravel()
    count = np.bincount(home)
    mid = np.stack([np.bincount(home, p[:, a]) / count for a in range(3)], -1)
    order = np.lexsort((((p - mid[home]) ** 2).sum(1), home))
    first = np.r_[0, np.cumsum(count)[:-1]]
    faces = order[first][home[faces]]
    faces = faces[(faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 2] != faces[:, 0])]
    return faces[np.sort(np.unique(np.sort(faces, 1), axis=0, return_index=True)[1])]


def finish(f):
    """One mesh for the whole face: what is carved, two eyes and four lids. See carving.gd for the layout."""
    p, faces = f.mesh()
    n = f.normals(p)
    for _ in range(2):
        p = p - n * f.sample(f.d, p)[:, None] * .8
        n = f.normals(p)
    face = isinstance(f, Face)
    keep = (p[faces][:, :, 2].max(1) > (-.36 if face else -.15)) & (n[faces][:, :, 2].min(1) > -.9)
    if f.endless:
        keep &= np.abs(p[faces][:, :, 0]).max(1) < .5 + f.step
    shade, open_, worn = f.bake(p, n)
    lit = open_ + shade.max(1)
    if face:  # The jaw drops further than it was carved, and then the throat shows.
        lit += (np.abs(p[:, 0]) < f.mouth_wide * 1.1) & (np.abs(p[:, 1] - f.line(p[:, 0])) < .26) & (p[:, 2] > -.2)
    keep &= lit[faces].max(1) > .06   # Nobody ever sees the rest.
    used, faces = np.unique(faces[keep], return_inverse=True)
    p, n, shade, open_, worn, faces = p[used], n[used], shade[used], open_[used], worn[used], faces.reshape(-1, 3)
    move, throat = f.weights(p) if face else (np.zeros((len(p), 4)), 0 * worn)
    part = np.zeros(len(p))
    sets = [(p, n, faces, shade, np.c_[open_, worn, throat, part], move)]
    for side in (1, -1) if face else ():
        x, y, z, r = f.eyes[0]
        ep, ef, kind = ball(r, f.lid_wide)
        en = ep / np.linalg.norm(ep, axis=1, keepdims=True)
        at = ep + np.array([side * x, y, z], "f4")
        s = f.bake(at + en * r * .10, en)
        kinds = (kind * 2 - 1 + (side < 0)) / 255
        light = np.clip(s[1] * 1.15 + .15, 0, 1) * np.where(kind > 1, .25 + .75 * smooth(.0, .30, np.abs(ep[:, 1]) / r), 1)   # A dark seam between shut lids.
        sets.append((at, en, ef, np.clip(s[0] * .8 + .2, 0, 1), np.c_[light, .5 + 0 * light, 0 * light, kinds], np.zeros((len(at), 4))))
    base = np.cumsum([0] + [len(s[0]) for s in sets])
    faces = np.concatenate([s[2] + b for s, b in zip(sets, base)])
    p, n, shade, more, move = (np.concatenate([s[k] for s in sets]) for k in (0, 1, 3, 4, 5))
    byte = lambda a: np.clip(np.round(a * 255), 0, 255).astype("u1")
    p, n, shade = np.round(p * 1024) / 1024, np.round(n * 62) / 62, np.round(shade * 32) / 32   # So that it packs well.
    parts = [p.astype("<f4"), n.astype("<f4"), byte(shade[:, :4]), byte(shade[:, 4:]), byte(more), byte(move), faces[:, ::-1].astype("<i4")]
    # Coarser nets for when it is small on the screen. What moves by itself, and front and back, stay apart.
    kind = np.c_[more[:, 3] * 255, n[:, 2] > 0, more[:, 2] > .5, np.round(move[:, 0] * 2)]
    nets = [coarser(p, parts[-1], kind, f.step * k) for k in (1.7, 2.9, 5.)]
    raw = b"".join(a.tobytes() for a in parts + [net.astype("<i4") for net in nets])
    about = dict(points=len(p), faces=len(faces), size=len(raw), nets=[[round(f.step * k * (.12 if f.step < SMALL else .27), 5), len(net)] for k, net in zip((1.7, 2.9, 5.), nets)])
    if face:
        lip = f.front(0, f.line(0.) - f.gap - .03) - f.hinge[1]
        about.update(lens=round(f.lid_wide / (f.eyes[0][3] * 1.13) * .95, 3), eye=[round(float(v), 4) for v in f.eyes[0]], hinge=list(f.hinge), shut=round(float(np.arctan2(2 * f.gap, lip)), 4))
    return about, zlib.compress(raw, 9)


def grain(oak, n=512):
    """A tile of skin for the carvings: its slopes in red and green, its stains in blue."""
    rng = np.random.default_rng(7 + oak)
    fx, fy = np.meshgrid(np.fft.fftfreq(n) * n, np.fft.fftfreq(n) * n)

    def noise(size, long=1.):
        wave = np.hypot(fx * size, fy * size * long) / n
        got = np.fft.ifft2(np.fft.fft2(rng.normal(size=(n, n))) * np.exp(-(wave * 2.2) ** 2) * wave).real
        return got / got.std()
    if oak:
        pores = np.minimum(0, noise(2.2, 22) + .9)
        high = .55 * noise(5, 26) + .5 * noise(13, 18) + 1.3 * pores
        stain = .5 + .13 * noise(18, 9) + .10 * pores + .05 * noise(4, 20)
    else:
        pits = np.minimum(0, noise(7) + 1.35) + .8 * np.minimum(0, noise(16) + 1.7)
        yy, xx = np.mgrid[:n, :n] / n * 2 * np.pi
        comb = np.cos(26 * xx + 17 * yy + .9 * noise(60)) * smooth(.1, 1.2, noise(90))
        high = .45 * noise(3) + .5 * noise(9) + 2.2 * pits + .55 * comb
        stain = .5 + .07 * noise(26) + .06 * noise(80) + .12 * pits
    slope = [(np.roll(high, -1, a) - np.roll(high, 1, a)) * .5 for a in (1, 0)]
    rgb = np.stack([.5 + slope[0] * .28, .5 + slope[1] * .28, stain], -1)
    return Image.fromarray((np.clip(rgb, 0, 1) * 255).round().astype("u1"))


def carve(name):
    return finish(CARVINGS[name]())


def main():
    store = HERE / "carvings"
    store.mkdir(exist_ok=True)
    for name, oak in (("stone", 0), ("oak", 1)):
        grain(oak).save(HERE / f"{name}.webp", lossless=True)
    index = json.loads((store / "index.json").read_text()) if (store / "index.json").exists() else {}
    index["lights"] = LIGHTS.round(4).tolist()
    names = sys.argv[1:] or list(CARVINGS)
    with ProcessPoolExecutor(3) as pool:
        for name, (about, packed) in zip(names, pool.map(carve, names)):
            index[name] = about
            (store / f"{name}.bin").write_bytes(packed)
            print(name, about["points"], "points", about["faces"], "faces", about["nets"], len(packed) // 1000, "kB", flush=True)
    (store / "index.json").write_text(json.dumps(index, indent=1) + "\n")


if __name__ == "__main__":
    main()
