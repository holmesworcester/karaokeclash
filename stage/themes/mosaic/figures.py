"""The drawings. Units: a mask is 1 high, x goes right and y goes down. Run this to set them all."""
from pathlib import Path

import numpy as np

from setter import KIND, Figure, along, curve, limb, oval, write

noise = np.random.default_rng(5)
# Parts of a mask that move. theme.gd knows them by the same numbers.
STILL, MOUTH, LIP, BROW, EYES, SWAY, LEAF = 0, 1, 2, 3, 4, 5, 6


def ramp(kinds, at, rough=.55):
    """A kind for each stone from a row of kinds, by a number from 0 to 1, with a rough edge as in real shading."""
    k = np.clip(np.asarray(at) * len(kinds) + noise.uniform(-.5, .5, np.shape(at)) * rough, 0, len(kinds) - .01).astype(int)
    return np.array([KIND[name] for name in kinds])[k]


def by_row(*kinds):
    """The edge row first, then the next one in, and the last kind for the rest."""
    return lambda x, y, row: np.array([KIND[k] for k in kinds])[np.clip(row, 0, len(kinds) - 1).astype(int)]


def flip(points):
    return [(-x, y) for x, y in points]


def both(points):
    """A shape from its right half, top to bottom."""
    return points + [(-x, y) for x, y in reversed(points) if abs(x) > 1e-6]


def mask(hair, brow, mouth, face=("white", "white", "cream", "cream", "tan", "ochre"), over=None, seed=1, chin=.43, wide=1.):
    """A theatre mask with its mouth wide open. The rig closes it."""
    f = Figure(.0275, seed)
    hair(f)
    shape = both([(0, -.30), (.15 * wide, -.285), (.25 * wide, -.20), (.285 * wide, -.04), (.275 * wide, .12), (.215 * wide, .30), (.115 * wide, chin - .02), (0, chin)])
    jaw = lambda x, y: np.clip((y - .17) / .2, 0, 1) * .8
    # Light from the left, as on the floors of Pella and Delos.
    light = lambda x, y, row: np.clip(.10 + x * 1.35 + np.abs(x) * .55 + .22 * (np.hypot((np.abs(x) - .13) / .10, (y + .06) / .075) < 1), 0, .99)
    f.add(curve(shape), lambda x, y, row: np.where(row < 1, KIND["clay"], ramp(face, light(x, y, row))), part=LIP, weight=jaw)
    for s in (-1, 1):
        f.add(oval(s * .19, .10, .05, .042), "blush", plate=False, part=LIP, weight=.12)
    # The nose: a lit ridge, a dark side and the nostrils.
    f.line([(-.012, -.13), (-.018, -.02), (-.03, .045)], "white", 1.)
    f.line([(.022, -.14), (.024, -.03), (.052, .045)], "clay", .9)
    f.line([(-.055, .066), (-.02, .084), (.025, .084), (.06, .066)], "brown", .8)
    for s in (-1, 1):
        f.line([(s * .05, .004), (s * .09, .026), (s * .16, .028), (s * .235, -.02)], "clay", 1.05)
        f.add(curve([(s * .044, -.045), (s * .09, -.112), (s * .165, -.116), (s * .235, -.052), (s * .165, .004), (s * .09, .004)]), "white", whole=True, size=.85)
        f.add(oval(s * .138, -.056, .050, .052), by_row("own_hot"), part=EYES, weight=1, plate=True, size=.8)
        f.add(oval(s * .138, -.056, .029, .031), "black", part=EYES, weight=1, plate=False, size=.75)
        f.add(oval(s * .138 - .016, -.074, .0125, .0125, sides=8), "white", part=EYES, weight=1, plate=False, size=.75)
        f.line([(s * .030, -.040), (s * .084, -.124), (s * .17, -.132), (s * .252, -.045)], "black", 1.0)
        f.line([(s * x, y) for x, y in brow], "black", 1.5, part=BROW, weight=1)
    mouth(f, lambda x, y, row: ramp(face, light(x, y, row)))
    if over:
        over(f)
    return f


def mouth(rx, ry, y=.235, lip="clay"):
    def add(f, skin):
        w = lambda px, py: np.clip((py - y) / ry, -1, 1)
        f.add(oval(0, y, rx * 1.3, ry * 1.28), skin, part=LIP, weight=.25, whole=True)
        f.add(curve([(rx * 1.25 * np.cos(a), y + ry * 1.25 * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 16, endpoint=False)]), by_row(lip, lip), part=MOUTH, weight=w)
        f.add(oval(0, y, rx * .95, ry * .95), "black", part=MOUTH, weight=w)
        f.line([(-rx * .66, y - ry * .54), (0, y - ry * .74), (rx * .66, y - ry * .54)], "white", 1., part=MOUTH, weight=w)
        f.add(oval(0, y + ry * .55, rx * .5, ry * .24), "clay", part=MOUTH, weight=w, plate=False)
    return add


def curls(f, places, size, kinds=("own", "own_hot", "own_deep"), part=STILL, weight=None, halo=0):
    """Snail curls: rings of stones with a dark middle."""
    for x, y in places:
        f.add(oval(x, y, size, size, sides=20), by_row(*kinds), part=part, weight=weight(x, y) if weight else 0., halo=halo)


def arch(n, rx, ry, y, a0=200, a1=340):
    return [(rx * np.cos(np.radians(a)), y + ry * np.sin(np.radians(a))) for a in np.linspace(a0, a1, n)]


def leaf(f, x, y, turn, size=.07, kinds=("leaf", "leaf_hot"), part=STILL, weight=0., halo=.8, slim=1.):
    c, s = np.cos(turn), np.sin(turn)
    at = lambda u, v: (x + size * (u * c - v * s * slim), y + size * (u * s + v * c * slim))
    f.add(curve([at(1.3, 0), at(.5, .5), at(.05, .85), at(-.5, .45), at(-.95, 0), at(-.5, -.45), at(.05, -.85), at(.5, -.5)]), by_row(*kinds), halo=halo, part=part, weight=weight)


def grapes(f, x, y, size=.027):
    for r, row in enumerate([3, 2, 1]):
        for k in range(row):
            f.add(oval(x + (k - (row - 1) / 2) * size * 2.1, y + r * size * 1.8, size, size, sides=16), by_row("own_hot"), plate=False, halo=.6)


def locks(*kinds):
    """Hair in strands: a kind for each row from the edge."""
    return lambda x, y, row: np.array([KIND[k] for k in kinds])[row.astype(int) % len(kinds)]


def comic():
    """A cheeky servant with one brow up, a moustache and a short pointed beard."""
    def hair(f):
        f.add(curve(both([(0, -.46), (.16, -.45), (.30, -.36), (.36, -.18), (.355, .02), (.31, .16)])), locks("own_deep", "own", "own_hot", "own"), halo=1.9)
    def over(f):
        curls(f, arch(9, .285, .235, -.19, 190, 350), .047)
        jaw = lambda x, y: np.clip((y - .10) / .22, 0, 1) * .8
        f.add(curve(both([(0, .385), (.09, .372), (.165, .30), (.215, .19), (.250, .06), (.302, .05), (.292, .20), (.225, .35), (.12, .46), (.05, .535), (0, .56)])), locks("own_deep", "own", "own_hot"), part=LIP, weight=jaw, halo=1.6)
        for s in (-1, 1):
            f.add(limb([(s * .012, .108), (s * .075, .100), (s * .140, .135), (s * .185, .120)], [.030, .046, .036, .012]), by_row("own", "own_hot"), part=LIP, weight=.05)
    return mask(hair, [(.045, -.145), (.11, -.215), (.19, -.21), (.262, -.135)], mouth(.112, .100, .243), over=over, seed=2, wide=1.04)


def reveller():
    """A young god of the vine, with long curls, ivy and grapes."""
    def hair(f):
        f.add(curve(both([(0, -.45), (.19, -.43), (.33, -.32), (.385, -.12), (.40, .10), (.42, .28), (.36, .42), (.27, .40), (.26, .20)])), locks("own_deep", "own", "own_hot", "own"), halo=1.9)
    def over(f):
        curls(f, [(s * x, y) for s in (-1, 1) for x, y in ((.33, .02), (.345, .13), (.355, .24), (.335, .345))], .05, halo=.7)
        for s in (-1, 1):
            for x, y, turn in ((.06, -.335, -.25), (.17, -.31, .15), (.27, -.235, .75), (.10, -.42, -.5), (.215, -.40, .1), (.325, -.31, .7)):
                leaf(f, s * x, y, turn if s > 0 else np.pi - turn, .062)
        for s in (-1, 1):
            grapes(f, s * .30, -.19)
    return mask(hair, [(.045, -.155), (.11, -.195), (.19, -.19), (.255, -.145)], mouth(.115, .115), over=over, seed=3, wide=.96)


def elder():
    """Old Silenus: a bald head, ivy over the ears and a great beard."""
    def hair(f):
        f.add(curve(both([(0, -.44), (.16, -.42), (.27, -.31), (.335, -.12), (.35, .05), (.375, .22), (.33, .38), (.20, .50), (0, .54)])), locks("own_deep", "own", "own_hot", "own"), halo=1.9, part=LIP, weight=lambda x, y: np.clip((y - .1) / .3, 0, 1) * .8)
        f.add(curve(both([(0, -.42), (.15, -.40), (.25, -.29), (.27, -.15), (.2, -.1)])), lambda x, y, row: ramp(["white", "cream", "tan", "ochre"], np.clip(.15 + x * 1.4, 0, .99)))
    def over(f):
        # The beard comes up round the mouth in long strands.
        for s in (-1, 1):
            for x0, x1, y1 in ((.255, .30, .40), (.20, .215, .475), (.13, .12, .515), (.05, .04, .53)):
                f.add(limb([(s * x0, .20 + .16 * (1 - x0 / .255)), (s * (x0 * .6 + x1 * .4 + .015), (.36 + y1) / 2), (s * x1, y1)], [.05, .075, .02]), by_row("own", "own_hot"), part=LIP, weight=.8)
            f.add(limb([(s * .015, .10), (s * .10, .10), (s * .20, .165), (s * .245, .24)], [.035, .055, .05, .02]), by_row("own", "own_hot"), part=LIP, weight=.1)
            for x, y, turn in ((.16, -.36, .3), (.26, -.27, .8), (.32, -.15, 1.2), (.335, -.02, 1.5)):
                leaf(f, s * x, y, turn if s > 0 else np.pi - turn, .066)
    return mask(hair, [(.045, -.13), (.10, -.185), (.18, -.20), (.262, -.16)], mouth(.115, .095, .215), over=over, seed=4)


def heroine():
    """A tragic queen: high hair with a diadem, sad brows and ringlets."""
    def hair(f):
        f.add(curve(both([(0, -.56), (.17, -.53), (.31, -.40), (.37, -.20), (.385, .05), (.40, .30), (.37, .47), (.28, .47), (.25, .2)])), locks("own_deep", "own", "own_hot", "own"), halo=1.9)
    def over(f):
        f.add(np.concatenate([curve(arch(9, .29, .27, -.13, 188, 352), False), curve(arch(9, .315, .335, -.13, 188, 352), False)[::-1]]), by_row("gold"))
        for k, (x, y) in enumerate(arch(9, .325, .40, -.115, 200, 340)):
            f.add(oval(x, y, .036, .036, sides=20), by_row("own_hot", "white"), halo=.6)
        for s in (-1, 1):
            curls(f, [(s * x, y) for x, y in ((.325, .06), (.335, .165), (.34, .27), (.33, .375))], .049, ("own", "own_hot", "own_deep"), halo=.7)
    return mask(hair, [(.04, -.195), (.10, -.185), (.18, -.155), (.258, -.10)], mouth(.105, .125, .24), over=over, seed=5, wide=.95)


def dolphin(stone=.034, seed=6, body=("coal", "coal", "grey", "ash", "own", "white", "white", "cream"), rim="coal"):
    """As on Delos: a blunt brow, a beak, and a crest of a fin. Its parts: 1 the tail end, 2 the head, 3 the flipper."""
    f = Figure(stone, seed)
    spine = [(-.93, .17), (-.74, .10), (-.50, -.05), (-.18, -.17), (.16, -.14), (.46, .02), (.70, .24)]
    wide = [.05, .10, .30, .37, .34, .22, .09]
    path = along(spine)
    line = curve(spine, closed=False)
    tail = lambda x, y: np.clip((path(x, y) - .45) / .55, 0, 1) ** 1.3
    head = lambda x, y: np.clip((.45 - path(x, y)) / .45, 0, 1) ** 1.3
    bend = dict(part=1, weight=lambda x, y: tail(x, y) - head(x, y))
    def skin(x, y, row):
        u = path(x, y)
        k = np.round(u * (len(line) - 1)).astype(int)
        way = np.gradient(line, axis=0)[k]
        over = ((y - line[k, 1]) * way[:, 0] - (x - line[k, 0]) * way[:, 1]) / np.hypot(*way.T) / (np.interp(u, np.linspace(0, 1, len(wide)), wide) / 2)
        kinds = ramp(body, np.clip(.5 + .52 * over + .06 * np.sin(u * 9), 0, .99), .45)
        return np.where(row < 1, KIND[rim], kinds)
    f.add(curve([(.66, .19), (.80, .10), (.98, .02), (.92, .16), (.86, .26), (.90, .40), (.88, .55), (.76, .44), (.67, .31)]), by_row(rim, "own", "own_hot"), halo=1.7, **bend)
    f.add(curve([(-.14, -.32), (.02, -.50), (.22, -.55), (.17, -.42), (.20, -.27)]), by_row(rim, "own", "own_hot"), halo=1.7, **bend)
    f.add(limb(spine, wide), skin, halo=1.7, **bend)
    f.add(curve([(-.26, -.02), (-.10, .02), (.04, .20), (.08, .34), (-.10, .26), (-.24, .12)]), by_row(rim, "own", "own_hot"), halo=1.4, part=3, weight=1)
    f.line([(-.92, .165), (-.76, .145), (-.60, .10), (-.52, .11)], "black", .7, **bend)
    f.add(oval(-.53, -.01, .042, .038), by_row("white", "black"), size=.9, plate=False, **bend)
    f.add(oval(-.53, -.01, .018, .018), "black", plate=False, **bend)
    return f


def octopus():
    """After the sea jars of Knossos: two great eyes and eight arms that curl. Its parts: 1 to 8 the arms, 9 the head."""
    f = Figure(.034, 7)
    arms = [
        [(-.10, -.02), (-.30, -.14), (-.52, -.20), (-.70, -.12), (-.72, .03), (-.60, .06), (-.57, -.03)],
        [(-.11, .04), (-.34, .04), (-.55, .16), (-.78, .22), (-.93, .12), (-.90, -.02), (-.80, .01)],
        [(-.08, .09), (-.24, .20), (-.40, .34), (-.60, .42), (-.76, .36), (-.72, .26), (-.63, .28)],
        [(-.03, .11), (-.10, .28), (-.18, .44), (-.34, .52), (-.44, .44), (-.35, .38), (-.31, .43)]]
    for k, arm in enumerate(arms + [flip(a) for a in arms]):
        path = along(arm)
        flow = lambda x, y, path=path: path(x, y) ** 1.2
        out = np.sign(arm[3][0])
        line = curve(arm, closed=False)
        f.add(limb(arm, [.13, .115, .10, .085, .07, .055, .035]), by_row("own", "own_hot", "own_pale"), part=k + 1, weight=flow, halo=1.5)
        for u in np.linspace(.12, .86, 11):
            x, y = line[int(u * (len(line) - 1))]
            f.add(oval(x, y, .015, .015, sides=12), "white", part=k + 1, weight=flow, plate=False)
    f.add(curve(both([(0, -.55), (.10, -.53), (.19, -.42), (.20, -.27), (.14, -.12), (.15, .02), (.08, .12), (0, .14)])), lambda x, y, row: np.where(row < 1, KIND["own_deep"], ramp(["own_pale", "own_hot", "own", "own"], np.clip(.35 + x * 2.2, 0, .99))), part=9, weight=lambda x, y: np.clip((-.0 - y) / .5, 0, 1), halo=1.9)
    for s in (-1, 1):
        f.add(oval(s * .098, -.10, .094, .098), "black", plate=True)
        f.add(oval(s * .098, -.10, .070, .074), "white", whole=True, size=.7)
        f.add(oval(s * .090, -.095, .040, .044), "black", plate=False, part=10, weight=1, size=.7)
        f.add(oval(s * .090 - .018, -.118, .014, .014, sides=8), "white", plate=False, part=10, weight=1, size=.6)
    return f


def panther():
    """The vine god's animal, from the floors of Pella and Delos. Its parts: 1 to 4 the legs, 5 the tail, 6 the head, 7 its jaw."""
    f = Figure(.034, 8)
    def fur(x, y, row):
        return np.where(row < 1, KIND["brown"], ramp(["gold", "gold", "ochre", "tan", "cream"], np.clip(.42 + y * 1.5, 0, .99)))
    tail = [(.62, -.16), (.78, -.20), (.90, -.34), (.84, -.50), (.72, -.52), (.72, -.44)]
    path = along(tail)
    f.add(limb(tail, [.085, .075, .07, .07, .065, .05]), lambda x, y, row: np.where((path(x, y) * 13).astype(int) % 2 == 0, KIND["ochre"], KIND["black"]), part=5, weight=lambda x, y: path(x, y), halo=1.6)
    legs = [([(-.34, .02), (-.42, .20), (-.56, .33), (-.66, .44)], [.20, .13, .09, .10], (-.72, .47)), ([(-.24, .04), (-.20, .22), (-.24, .36), (-.28, .47)], [.22, .13, .09, .10], (-.33, .50)),
            ([(.44, .00), (.36, .18), (.42, .32), (.32, .45)], [.26, .15, .09, .10], (.27, .48)), ([(.54, -.02), (.62, .17), (.76, .29), (.74, .44)], [.27, .16, .09, .10], (.69, .48))]
    for k in (0, 2, 1, 3):
        path_, widths, paw = legs[k]
        rig = dict(part=k + 1, weight=1, whole=True)
        far = k in (0, 2)
        shade = by_row("brown", "clay") if far else by_row("ochre", "gold", "cream")
        f.add(limb(path_, widths), shade, halo=1.6, **rig)
        f.add(oval(paw[0], paw[1], .08, .042), by_row("brown" if far else "ochre", "cream"), halo=1.4, **rig)
    f.add(curve([(-.46, -.20), (-.30, -.24), (-.02, -.20), (.26, -.24), (.50, -.25), (.65, -.16), (.66, .02), (.52, .13), (.26, .09), (.02, .13), (-.22, .17), (-.42, .10), (-.52, -.04)]), fur, halo=1.8)
    for x, y in [(-.33, -.13), (-.18, -.12), (-.03, -.11), (.12, -.13), (.27, -.15), (.42, -.16), (.55, -.10), (-.39, -.02), (-.25, -.01), (-.10, .0), (.05, -.01), (.20, -.03),
                 (.35, -.05), (.49, -.01), (-.30, .09), (-.17, .10), (-.02, .06), (.13, .04), (.42, .06)]:
        f.add(oval(x, y, .040, .034, .3), by_row("black", "brown"), plate=False, size=.72)
    # The head looks out at the room, over a collar of vine leaves.
    rig = dict(part=6, weight=1)
    at = lambda points: [(-.60 + 1.18 * x, -.02 + 1.18 * y) for x, y in points]
    for s in (-1, 1):
        f.add(curve(at([(s * .075, -.375), (s * .115, -.455), (s * .175, -.44), (s * .185, -.355), (s * .15, -.30)])), by_row("brown", "blush"), halo=1.6, **rig)
    face = lambda x, y, row: np.where(row < 1, KIND["brown"], ramp(["gold", "gold", "ochre", "tan", "cream"], np.clip((y + .46) / .44, 0, .99)))
    f.add(curve(at(both([(0, -.40), (.10, -.385), (.165, -.28), (.17, -.17), (.12, -.06), (.05, -.01), (0, .0)]))), face, halo=1.8, size=.85, **rig)
    for x, y in ((0, -.35), (-.045, -.325), (.045, -.325), (-.09, -.34), (.09, -.34)):
        f.add(oval(*at([(x, y)])[0], .016, .024), "black", plate=False, size=.7, **rig)
    for s in (-1, 1):
        f.add(curve(at([(s * .028, -.215), (s * .06, -.262), (s * .115, -.268), (s * .14, -.225), (s * .09, -.195)])), "white", whole=True, size=.65, **rig)
        f.add(oval(*at([(s * .082, -.230)])[0], .027, .031), "black", plate=False, size=.7, **rig)
        f.line(at([(s * .018, -.205), (s * .055, -.272), (s * .12, -.282), (s * .155, -.225)]), "black", .75, **rig)
        f.add(oval(*at([(s * .046, -.105)])[0], .058, .044), "white", plate=False, size=.75, **rig)
        f.line(at([(s * .020, -.20), (s * .026, -.165)]), "clay", .7, **rig)
    f.add(curve(at([(-.036, -.160), (.036, -.160), (0, -.115)])), "clay", plate=False, size=.8, **rig)
    f.add(curve(at([(-.055, -.065), (0, -.08), (.055, -.065), (.04, -.03), (0, -.018), (-.04, -.03)])), by_row("black", "clay"), plate=False, size=.8, part=7, weight=1)
    for x, y, turn in ((-.45, -.02, 1.9), (-.51, .055, 2.2), (-.60, .085, 1.57), (-.69, .055, .9)):
        leaf(f, x, y, turn, .055, slim=.8)
    return f


def steed(f, coat, mane, edge="clay", big=1., to=(0, 0), legs=(1, 2, 3, 4), tail=5, neck=6, size=1.):
    """A horse at a gallop, looking left. The numbers say which part moves each leg, the tail, and the neck with the head."""
    at = lambda points: [(to[0] + big * x, to[1] + big * y) for x, y in points]
    wide = lambda widths: [big * w for w in widths]
    spot = lambda x, y, r, q, turn=0.: oval(*at([(x, y)])[0], big * r, big * q, turn)
    skin = lambda x, y, row: np.where(row < 1, KIND[edge], ramp(coat, np.clip(.25 + (y - to[1]) / big * 1.5 + noise.uniform(-.1, .1, len(x)), 0, .99)))
    line = at([(.52, -.12), (.68, -.17), (.82, -.08), (.94, -.14)])
    path = along(line)
    f.add(limb(line, wide([.09, .15, .13, .03])), locks(*mane), part=tail, weight=lambda x, y: path(x, y), halo=1.6, size=size)
    bones = [([(-.30, .04), (-.48, .16), (-.66, .10), (-.76, .20)], (-.79, .24)), ([(-.24, .06), (-.38, .24), (-.58, .28), (-.66, .40)], (-.69, .44)),
             ([(.38, .02), (.48, .18), (.68, .24), (.78, .36)], (.82, .38)), ([(.46, -.02), (.60, .12), (.80, .14), (.92, .24)], (.95, .26))]
    for k in (0, 2, 1, 3):
        line, hoof = at(bones[k][0]), bones[k][1]
        part = along(line)
        rig = dict(part=legs[k], weight=lambda x, y, part=part: .55 + .45 * part(x, y), whole=True, size=size)
        f.add(limb(line, wide([.26 if k > 1 else .20, .13, .075, .06])), by_row(edge, *(coat[-1:] + coat[-2:-1] if k in (0, 2) else coat[:2])), halo=1.6, **rig)
        f.add(spot(*hoof, .05, .034, .8 if k > 1 else -.8), "brown", halo=1.3, **rig)
    f.add(curve(at([(-.40, -.10), (-.26, -.18), (-.02, -.16), (.24, -.20), (.46, -.20), (.57, -.08), (.54, .07), (.38, .12), (.14, .07), (-.10, .13), (-.30, .15), (-.42, .04)])), skin, halo=1.8, size=size)
    rig = dict(part=neck, weight=1, whole=True, size=size)
    f.add(curve(at([(-.22, -.16), (-.26, -.32), (-.38, -.47), (-.52, -.55), (-.56, -.47), (-.46, -.34), (-.40, -.20), (-.34, -.08)])), locks(*mane), halo=1.6, **rig)
    f.add(curve(at([(-.26, -.08), (-.34, -.26), (-.46, -.41), (-.55, -.48), (-.66, -.40), (-.80, -.27), (-.86, -.18), (-.80, -.13), (-.70, -.17), (-.60, -.22), (-.56, -.14), (-.48, .02), (-.36, .10)])), skin, halo=1.8, **rig)
    f.add(curve(at([(-.53, -.46), (-.55, -.60), (-.61, -.47)])), by_row(edge, coat[1]), halo=1.4, **rig)
    f.add(spot(-.625, -.335, .030, .026), "black", plate=False, **rig)
    f.line(at([(-.845, -.165), (-.79, -.175), (-.75, -.19)]), edge, .8, **rig)
    f.line(at([(-.68, -.43), (-.66, -.29), (-.60, -.20)]), "own", .8, **rig)


def horse():
    """The winged horse of the floor at Olynthos, at a gallop. Its parts: 1 to 4 the legs, 5 the tail, 6 the neck and head, 7 the wing."""
    f = Figure(.036, 13)
    steed(f, ["white", "white", "cream", "tan"], ("own_deep", "own", "own_hot"))
    # The wing: long feathers behind, short ones over them.
    feather = lambda x, y: np.clip(np.hypot(x + .12, y + .12) / .8, 0, 1)
    for k, (x, y) in enumerate([(.62, -.38), (.55, -.53), (.42, -.66), (.26, -.74), (.08, -.74)]):
        f.add(limb([(-.10, -.10), ((x - .10) * .5 + .02, (y - .10) * .5 - .03), (x, y)], [.12, .18, .05]), by_row("own" if k % 2 else "own_hot", "own_pale", "white"), part=7, weight=feather, halo=1.5, whole=True)
    f.add(curve([(-.20, -.10), (-.14, -.26), (.0, -.32), (.09, -.24), (.05, -.12), (-.08, -.04)]), by_row("own_deep", "own_hot", "own_pale", "white"), part=7, weight=feather, whole=True)
    return f


def chariot():
    """Two horses, a chestnut behind a white one, and a driver with a flying cloak. Its parts: 1 and 2 the near horse's legs, 3 and 4
    the far one's, 5 the tails, 6 and 7 the necks, 8 the wheel, 9 the driver, 10 the cloak."""
    f = Figure(.042, 14)
    steed(f, ["ochre", "clay", "clay", "brown"], ("black", "coal"), edge="brown", big=.72, to=(-.50, .06), legs=(3, 3, 4, 4), neck=7, size=.9)
    # The cloak, the driver in a long robe, and the car in front of the feet.
    cloak = [(.62, -.36), (.80, -.42), (.98, -.32), (1.16, -.40)]
    path = along(cloak)
    f.add(limb(cloak, [.10, .20, .24, .10]), locks("own_deep", "own", "own_hot"), part=10, weight=lambda x, y: path(x, y), halo=1.6)
    rig = dict(part=9, weight=1, whole=True)
    f.add(curve([(.50, -.41), (.64, -.45), (.74, -.35), (.75, -.16), (.84, .10), (.50, .12), (.53, -.14), (.47, -.30)]), lambda x, y, row: np.where(row < 1, KIND["own_deep"], ramp(["white", "white", "own_pale", "own_hot"], np.clip((x - .50) / .30, 0, .99))), halo=1.7, size=.85, **rig)
    f.add(limb([(.55, -.52), (.585, -.37)], [.08, .10]), "cream", size=.7, **rig)
    f.add(oval(.545, -.535, .092, .100), locks("brown", "clay"), halo=1.7, size=.7, **rig)
    f.add(curve([(.53, -.625), (.47, -.61), (.452, -.555), (.425, -.525), (.455, -.505), (.465, -.465), (.52, -.455), (.55, -.52)]), "cream", size=.65, **rig)
    f.add(oval(.482, -.552, .015, .015, sides=8), "black", plate=False, size=.55, **rig)
    f.line([(.55, -.635), (.52, -.575), (.60, -.52), (.64, -.50)], "gold", .7, **rig)
    f.line([(.26, -.235), (-.10, -.16), (-.52, -.10), (-.80, -.02)], "brown", .62)
    f.add(limb([(.60, -.36), (.45, -.27), (.28, -.24)], [.10, .075, .055]), by_row("clay", "cream"), halo=1.2, size=.75, **rig)
    f.line([(.40, .20), (.10, .17), (-.20, .12)], "brown", 1.2, halo=1.2)
    f.add(curve([(.36, -.10), (.42, -.14), (.52, -.05), (.74, -.02), (.92, .04), (.96, .14), (.90, .24), (.46, .25), (.36, .12)]), by_row("brown", "gold", "own_hot", "own"), halo=1.7)
    steed(f, ["white", "white", "cream", "tan"], ("own_deep", "own", "own_hot"), big=.72, to=(-.40, .14), legs=(1, 1, 2, 2), size=.9)
    # The wheel, with eight spokes in it.
    x, y, r = .66, .31, .27
    rig = dict(part=8, weight=1)
    f.add(oval(x, y, r, r), "ground", halo=1.6, **rig)
    for k in range(4):
        a = np.pi * k / 4
        f.line([(x - .8 * r * np.cos(a), y - .8 * r * np.sin(a)), (x, y), (x + .8 * r * np.cos(a), y + .8 * r * np.sin(a))], "ochre" if k % 2 else "gold", .95, **rig)
    ring = np.concatenate([oval(x, y, r, r), oval(x, y, r, r)[:1], oval(x, y, r - .078, r - .078)[:1], oval(x, y, r - .078, r - .078)[::-1]])
    f.add(ring, by_row("gold"), size=.93, **rig)
    f.add(oval(x, y, .06, .06), by_row("gold", "clay"), size=.8, **rig)
    return f


def owl():
    """The bird on the coins of Athens, with a sprig of olive. Its parts: 1 the head, 2 the eyelids, 3 and 4 the wings, 5 the sprig."""
    f = Figure(.032, 9)
    sprig = [(.40, .42), (.46, .15), (.56, -.10), (.72, -.32)]
    path = along(sprig)
    f.line(sprig, "brown", 1., part=5, weight=lambda x, y: path(x, y), halo=1.2)
    line = curve(sprig, closed=False)
    for n, u in enumerate((.25, .42, .58, .74, .9)):
        x, y = line[int(u * (len(line) - 1))]
        for s in (-1, 1):
            turn = -1.15 + s * .8
            leaf(f, x + .10 * np.cos(turn), y + .10 * np.sin(turn), turn, .075, part=5, weight=u, slim=.5)
    f.add(oval(.43, -.02, .032, .036), by_row("coal", "own"), part=5, weight=.4, halo=.8)
    for s in (-1, 1):
        for k in range(3):
            f.add(limb([(s * .09 + (k - 1) * .045, .43), (s * .09 + (k - 1) * .065, .50)], [.045, .04]), "ochre", plate=False)
    def feathers(x, y, row):
        scale = np.hypot(((x * 11 + (np.round(y * 11) % 2) * .5) % 1) - .5, (y * 11 + .5) % 1 - .2)
        return np.where(row < 1, KIND["brown"], np.where(scale < .34, KIND["own"], ramp(["white", "cream", "cream", "tan"], np.clip(.3 + x * 1.6, 0, .99))))
    f.add(curve(both([(0, -.20), (.16, -.18), (.27, .0), (.26, .22), (.16, .40), (0, .46)])), feathers, halo=1.8)
    for s in (-1, 1):
        f.add(curve([(s * .20, -.14), (s * .31, .02), (s * .33, .22), (s * .27, .42), (s * .21, .50), (s * .19, .30), (s * .17, .10)]), locks("brown", "own", "own_hot", "tan"), part=2 + (s + 3) // 2, weight=1, halo=1.7)
    rig = dict(part=1, weight=1)
    f.add(curve(both([(0, -.47), (.12, -.485), (.245, -.50), (.265, -.36), (.255, -.24), (.17, -.12), (0, -.07)])), lambda x, y, row: np.where(row < 1, KIND["brown"], np.where((np.abs(np.sin(x * 40)) > .85) & (y < -.42), KIND["own"], ramp(["white", "cream", "tan", "ochre"], np.clip(.2 + x * 1.3 + (y < -.40) * .4, 0, .99)))), halo=1.9, **rig)
    for s in (-1, 1):
        f.add(oval(s * .122, -.295, .115, .115), by_row("own", "white", "gold", "gold"), whole=True, **rig)
        f.add(oval(s * .122, -.295, .056, .056), "black", plate=False, part=2, weight=1)
        f.add(oval(s * .122 - .02, -.32, .015, .015), "white", plate=False, part=2, weight=1)
    f.add(curve([(-.035, -.25), (0, -.27), (.035, -.25), (0, -.15)]), by_row("ochre", "gold"), plate=False, **rig)
    return f


def leaper():
    """The same dolphin in few stones, for when a word lands."""
    return dolphin(.052, 10, ("coal", "grey", "own_hot", "white", "white"))


def wave():
    """One curl of the running-dog border that goes round the stag hunt at Pella. It is one unit long."""
    f = Figure(.056, 11)
    sea = [(-.5, .55), (-.5, .16), (-.36, .13), (-.22, .02), (-.10, -.16), (.04, -.30), (.22, -.34), (.38, -.25), (.42, -.09), (.33, .04), (.20, .05), (.14, -.05), (.20, -.12),
           (.27, -.09), (.24, -.17), (.13, -.15), (.05, -.03), (.10, .12), (.26, .18), (.40, .17), (.5, .16), (.5, .55)]
    crest = by_row("white", "own_hot", "own", "own")
    deep = lambda x, y: np.array([KIND[k] for k in ("white", "own_hot", "own", "own", "own_deep", "own", "own_deep")])[np.clip((y - .13) / f.stone, 0, 6).astype(int)]
    f.add(np.concatenate([curve(sea[1:-1], False), sea[-1:], sea[:1]]), lambda x, y, row: np.where((y > .30) | (np.abs(x) > .36) & (y > .1), deep(x, y), crest(x, y, row)))
    return f


def number(n):
    """A count on a round stone. All four share the same rim, so only the middle turns over."""
    f = Figure(.047, 20)
    f.add(oval(0, 0, .52, .52), by_row("own_hot", "black"), halo=1.5)
    lines = {1: [[(-.10, -.20), (.0, -.27)], [(.03, -.29), (.03, .29)]], 2: [[(-.15, -.14), (-.10, -.26), (.03, -.29), (.15, -.19), (.12, -.04), (-.15, .26)], [(-.15, .25), (.17, .25)]],
             3: [[(-.14, -.24), (.02, -.29), (.14, -.19), (.10, -.06), (-.02, -.02)], [(-.02, -.02), (.14, .04), (.16, .18), (.04, .29), (-.15, .24)]], 4: [[(.02, -.28), (-.18, .10), (.18, .10)], [(.07, -.06), (.07, .29)]]}[n]
    f.add(oval(0, 0, .40, .40), "own_deep")
    for points in lines:
        f.add(limb(np.array(points) * 1.06, [.125, .125]), "white", plate=False)
    return f


def laurel():
    """Two branches that meet under the mask. The weight of a leaf is its turn to grow."""
    f = Figure(.022, 12)
    for s in (-1, 1):
        stem = [(s * .10, .57), (s * .36, .50), (s * .55, .28), (s * .61, .0), (s * .54, -.30)]
        path = along(stem)
        line = curve(stem, False)
        f.line(stem, "brown", 1.1, part=1, weight=lambda x, y, path=path: path(x, y))
        for k in range(15):
            u = .08 + .90 * k / 14
            n = int(u * (len(line) - 1))
            way = line[min(n + 2, len(line) - 1)] - line[max(n - 2, 0)]
            turn = np.arctan2(way[1], way[0]) + (.62 if k % 2 else -.62) * (k < 14)
            leaf(f, line[n, 0] + .094 * np.cos(turn), line[n, 1] + .094 * np.sin(turn), turn, .084, ("leaf", "leaf_hot"), part=1, weight=u, slim=.44)
    return f


ALL = {"comic": comic, "reveller": reveller, "elder": elder, "heroine": heroine, "panther": panther, "owl": owl, "octopus": octopus, "dolphin": dolphin, "horse": horse, "chariot": chariot,
       "leaper": leaper, "wave": wave, "one": lambda: number(1), "two": lambda: number(2), "three": lambda: number(3), "four": lambda: number(4), "laurel": laurel}

if __name__ == "__main__":
    figures = {name: make().set() for name, make in ALL.items()}
    print({name: len(stones) for name, stones in figures.items()})
    write(figures, Path(__file__).with_name("stones.bin"))
