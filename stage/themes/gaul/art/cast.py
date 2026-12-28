#!/usr/bin/env python3
"""Draws the cast as SVG files beside this one. The stage puts each mic's color in for OWN, DEEP and PALE."""
from pathlib import Path

from ink import INK, Part, line, oval

OWN, DEEP, PALE = "#00f001", "#00f002", "#00f003"
SKIN, BLUSH, NOSE = "#ffd3a4", "#f2a777", "#ffb487"
CREAM, SAND, WHITE = "#fff4dc", "#e6d2ab", "#ffffff"
WOOD, BARK = "#d49a58", "#a8703a"
BRONZE, RUST = "#f6bd3a", "#c98121"
STEEL, IRON = "#d6dfe6", "#98a8b8"
GREY, ASH = "#f1ece1", "#cbc4b6"
STRAW, HAY = "#f0cf78", "#c99a45"
LOAM, CLAY = "#ecd6ab", "#c7a676"
LEAF, MOSS = "#8fbb4b", "#5f8f38"
ROCK, SLATE = "#d3cdc0", "#9d9588"
FAR = "#453021"      # Ink for what stands far away.


def grandmother():
    # A bell of plaid, from the neck down to the hem.
    p = Part("granny-body", -95, -140, 100, 20)
    dress = "M -16 -122 C -44 -116 -56 -86 -58 -58 C -62 -34 -74 -16 -82 4 C -40 17 44 17 86 3 C 76 -18 62 -38 57 -62 C 53 -92 42 -114 16 -122 Z"
    plaid = "".join(line(f"M {x} -125 C {x * 1.2:.0f} -70 {x * 1.7:.0f} -30 {x * 2.1:.0f} 20", 5, PALE) for x in (-40, -22, -4, 14, 32, 50)) \
        + "".join(line(f"M -100 {y} C -40 {y + 14} 40 {y + 14} 100 {y}", 5, PALE) for y in (-104, -78, -50, -20))
    p.shape(dress, OWN, DEEP, 3.4, 9, plaid)
    apron = "M 4 -78 C 26 -80 46 -76 57 -66 C 62 -40 76 -18 80 -4 C 62 8 34 11 14 8 C 6 -16 0 -48 4 -78 Z"
    p.shape(apron, CREAM, SAND, 2.4, 7)
    p.brush("M 22 -66 C 20 -44 24 -22 28 -8", 4).brush("M 42 -62 C 44 -44 52 -26 58 -14", 4)
    p.shape("M -60 -74 C -30 -62 30 -62 59 -76 L 61 -62 C 30 -48 -30 -48 -62 -60 Z", BARK, "#7d4f26", 2.2, 3)
    p.shape(oval(30, -62, 10, 9), BRONZE, RUST, 2.2, 3)
    # A torc round the neck.
    p.shape("M -24 -124 C -20 -108 22 -106 28 -122 L 34 -116 C 26 -94 -26 -96 -32 -118 Z", BRONZE, RUST, 2.2, 3)
    p.shape(oval(31, -120, 6), BRONZE, RUST, 2.2, 2)

    p = Part("granny-head", -90, -165, 90, 20)
    p.shape(oval(-44, -118, 27, 25), GREY, ASH, 3.2, 7)
    p.brush("M -62 -124 C -52 -138 -34 -136 -28 -122", 4).brush("M -60 -112 C -46 -104 -36 -106 -28 -114", 4)
    p.shape("M -32 -14 C -50 -44 -50 -96 -6 -106 C 30 -112 54 -92 54 -62 C 56 -30 50 2 14 8 C -8 10 -24 0 -32 -14 Z", SKIN, BLUSH, 3.2, 7)
    # The chin, for a jaw that has bitten through harder things.
    p.shape("M 14 -12 C 30 -20 56 -16 54 0 C 50 14 22 16 14 6 Z", SKIN, BLUSH, 2.4, 4).flat("M 6 -22 L 52 -26 L 50 -6 L 10 2 Z", SKIN)
    p.shape("M 40 -96 C 22 -130 -40 -126 -58 -88 C -70 -58 -58 -24 -38 -8 C -32 -30 -28 -56 -8 -74 C 6 -86 26 -88 40 -96 Z", GREY, ASH, 3.2, 7)
    p.brush("M -48 -78 C -28 -100 0 -106 26 -98", 5).brush("M -50 -50 C -38 -78 -18 -90 2 -92", 5).brush("M -44 -26 C -44 -46 -36 -62 -26 -72", 4)
    p.shape("M -30 -52 C -44 -58 -46 -34 -30 -32 C -22 -32 -20 -48 -30 -52 Z", SKIN, BLUSH, 2.4, 3)
    p.brush("M -34 -46 C -30 -44 -30 -40 -34 -38", 3)
    p.flat(oval(10, -30, 11, 8), "#ffab8a")

    p = Part("ladle", -50, -240, 50, 30)
    p.shape("M -7 14 C -8 -50 -7 -120 -6 -176 L 7 -176 C 8 -120 8 -50 7 14 C 6 22 -6 22 -7 14 Z", WOOD, BARK, 3, 4)
    p.shape("M -34 -200 C -36 -226 36 -228 35 -200 C 34 -172 14 -160 0 -160 C -14 -160 -33 -174 -34 -200 Z", WOOD, BARK, 3.4, 7)
    p.flat(oval(0, -205, 26, 13), "#8a5626").brush("M -24 -202 C -14 -194 12 -192 24 -201", 4, WOOD)
    p.brush("M 0 -150 C 2 -120 1 -90 0 -60", 3, BARK)


def soldier():
    p = Part("legion-body", -50, -95, 50, 25)
    p.shape("M -34 -12 C -36 4 -38 12 -40 18 L -26 21 L -20 12 L -13 22 L -3 13 L 5 22 L 14 13 L 24 21 L 38 16 C 36 4 34 -4 33 -12 Z", OWN, DEEP, 2.6, 5)
    bands = "".join(line(f"M -50 {y} C -20 {y + 9} 20 {y + 9} 50 {y}", 3.4, INK) for y in (-62, -46, -30))
    p.shape("M -18 -84 C -38 -80 -42 -50 -38 -10 C -20 -2 20 -2 37 -10 C 41 -50 38 -80 18 -84 Z", STEEL, IRON, 3, 7, bands)
    p.shape("M -40 -14 C -20 -5 20 -5 39 -14 L 39 -4 C 20 5 -20 5 -40 -4 Z", BARK, "#7d4f26", 2.2, 2)
    p.shape(oval(6, -4, 7, 6), BRONZE, RUST, 2, 2)

    p = Part("legion-head", -80, -140, 85, 25)
    p.shape("M -26 -16 C -36 -44 -30 -74 6 -74 C 38 -74 46 -48 42 -24 C 38 4 20 10 4 9 C -12 8 -22 0 -26 -16 Z", SKIN, BLUSH, 3, 6)
    # The crest, the bowl, the neck guard and a cheek piece.
    p.shape("M -46 -78 C -66 -120 -18 -142 26 -124 C 44 -118 46 -104 34 -96 C 14 -108 -18 -106 -46 -78 Z", OWN, DEEP, 3, 7)
    p.brush("M -36 -98 C -28 -108 -20 -112 -14 -120", 4).brush("M -14 -108 C -8 -114 -4 -120 0 -128", 4).brush("M 8 -106 C 14 -112 16 -116 20 -124", 4)
    p.shape("M 48 -60 C 50 -96 14 -106 -12 -98 C -42 -90 -48 -60 -42 -34 C -54 -30 -64 -24 -66 -14 C -48 -14 -34 -18 -26 -26 C -26 -48 -14 -60 48 -60 Z", STEEL, IRON, 3.2, 8)
    p.shape("M -22 -62 C 0 -68 34 -70 58 -60 C 60 -54 54 -50 48 -52 C 24 -60 0 -58 -20 -50 Z", BRONZE, RUST, 2.4, 3)
    p.shape("M -26 -48 C -14 -52 -4 -48 0 -40 C 0 -18 -2 -4 -12 0 C -24 -8 -28 -28 -26 -48 Z", STEEL, IRON, 2.6, 4)
    p.shape(oval(-15, -36, 4.5), BRONZE, RUST, 2, 1)

    # Won helmets are stacked like bowls.
    p = Part("helmet", -70, -70, 70, 15)
    p.shape("M -48 0 C -48 -44 -24 -60 2 -60 C 30 -60 48 -40 48 0 Z", STEEL, IRON, 3.2, 8).brush("M -30 -16 C -30 -34 -20 -44 -8 -48", 6, WHITE)
    p.shape("M -60 -8 C -30 -2 30 -2 62 -8 C 64 2 60 8 52 8 C 20 4 -20 4 -52 8 C -62 8 -64 0 -60 -8 Z", BRONZE, RUST, 2.8, 3)
    p.shape(oval(1, -61, 7, 6), BRONZE, RUST, 2.4, 2)

    p = Part("shield", -50, -75, 50, 75)
    plate = "M -38 -60 C -20 -70 20 -70 38 -60 C 43 -24 43 24 38 60 C 20 69 -20 69 -38 60 C -43 24 -43 -24 -38 -60 Z"
    rim = "M -30 -52 C -16 -60 16 -60 30 -52 C 34 -20 34 20 30 52 C 16 59 -16 59 -30 52 C -34 20 -34 -20 -30 -52 Z"
    p.shape(plate, BRONZE, RUST, 3.4, 5).shape(rim, OWN, DEEP, 2, 9)
    for s in (-1, 1):
        for t in (-1, 1):
            p.flat(f"M {s * 6} {t * 14} C {s * 12} {t * 30} {s * 20} {t * 34} {s * 26} {t * 46} C {s * 14} {t * 46} {s * 4} {t * 40} {s * 2} {t * 16} Z", CREAM)
    p.shape(oval(0, 0, 14, 15), STEEL, IRON, 2.8, 5).brush("M -7 -4 C -4 -10 2 -10 5 -9", 3, WHITE)

    # The same shield held flat overhead.
    p = Part("roof", -85, -50, 85, 30)
    p.shape("M -72 6 C -70 -30 -34 -42 0 -42 C 34 -42 70 -30 72 6 C 40 -4 -40 -4 -72 6 Z", OWN, DEEP, 3.4, 9)
    p.shape("M -75 4 C -40 -8 40 -8 75 4 L 74 14 C 40 3 -40 3 -74 14 Z", BRONZE, RUST, 2.8, 3)
    p.flat("M -48 -14 C -40 -26 -28 -30 -18 -32 C -26 -24 -30 -18 -32 -12 Z", CREAM).flat("M 48 -14 C 40 -26 28 -30 18 -32 C 26 -24 30 -18 32 -12 Z", CREAM)
    p.shape("M -14 -39 C -12 -50 12 -50 14 -39 C 6 -36 -6 -36 -14 -39 Z", STEEL, IRON, 2.6, 3)

    # In the moment of the blow it folds round the weapon, and afterwards the dent stays.
    p = Part("roof-hit", -100, -80, 100, 40)
    p.shape("M -84 -24 C -76 -62 -46 -62 -26 -34 C -14 -16 14 -16 26 -34 C 46 -62 76 -62 84 -24 C 46 -16 24 14 0 16 C -24 14 -46 -16 -84 -24 Z", OWN, DEEP, 3.4, 9)
    p.shape("M -88 -28 C -50 -20 -28 8 0 9 C 28 8 50 -20 88 -28 L 86 -17 C 52 -8 28 20 0 21 C -28 20 -52 -8 -86 -17 Z", BRONZE, RUST, 2.8, 3)
    p.shape("M -14 -18 C -10 -28 12 -28 14 -18 C 8 -12 -8 -12 -14 -18 Z", STEEL, IRON, 2.6, 3)
    p.brush("M -20 -28 L -40 -38 L -48 -50", 5).brush("M 21 -28 L 38 -36 L 50 -52", 5).brush("M -60 -44 L -66 -30", 4)
    p = Part("roof-dent", -85, -50, 85, 30)
    p.shape("M -73 2 C -70 -30 -46 -44 -26 -36 C -14 -20 12 -18 24 -36 C 44 -44 70 -30 73 2 C 40 -4 24 4 0 5 C -24 4 -40 -4 -73 2 Z", OWN, DEEP, 3.4, 9)
    p.shape("M -76 0 C -44 -8 -26 0 0 1 C 26 0 44 -8 76 0 L 75 10 C 44 2 26 12 0 13 C -26 12 -44 2 -75 10 Z", BRONZE, RUST, 2.8, 3)
    p.flat("M -52 -14 C -46 -26 -38 -30 -30 -31 C -34 -22 -36 -16 -38 -11 Z", CREAM).flat("M 52 -14 C 46 -26 38 -30 30 -31 C 34 -22 36 -16 38 -11 Z", CREAM)
    p.shape("M -13 -21 C -10 -31 11 -31 13 -21 C 6 -16 -6 -16 -13 -21 Z", STEEL, IRON, 2.6, 3)
    p.brush("M -22 -28 L -34 -20 L -32 -8", 4).brush("M 20 -28 L 30 -18 L 42 -16", 4)
    p = Part("shield-hit", -50, -80, 50, 80)
    p.shape("M -34 -68 C -10 -66 12 -60 34 -70 C 30 -40 12 -24 10 0 C 12 24 30 40 34 70 C 12 62 -10 66 -34 68 C -44 24 -44 -24 -34 -68 Z", BRONZE, RUST, 3.4, 5)
    p.shape("M -28 -58 C -8 -56 8 -52 22 -58 C 16 -34 2 -22 1 0 C 2 22 16 34 22 58 C 8 52 -8 56 -28 58 C -35 20 -35 -20 -28 -58 Z", OWN, DEEP, 2, 9)
    p.flat("M -22 -16 C -16 -30 -8 -36 4 -46 C -8 -46 -20 -42 -26 -18 Z", CREAM).flat("M -22 16 C -16 30 -8 36 4 46 C -8 46 -20 42 -26 18 Z", CREAM)
    p.shape(oval(-10, 0, 13, 15), STEEL, IRON, 2.8, 5).brush("M 2 -14 L 14 -26 L 12 -40", 4).brush("M 2 16 L 12 28 L 10 42", 4)

    p = Part("sandal", -25, -20, 40, 15)
    p.shape("M -18 -6 C -20 6 -16 9 -4 9 L 24 9 C 34 8 34 0 26 -3 C 16 -6 10 -8 6 -10 Z", SKIN, BLUSH, 2.6, 4)
    p.shape("M -20 5 L 32 5 C 34 11 32 12 26 12 L -16 12 C -20 12 -21 9 -20 5 Z", BARK, "#7d4f26", 2.2, 2)
    p.brush("M -14 -8 L 4 6", 5, BARK).brush("M 4 -10 L 14 6", 5, BARK).brush("M -16 0 L 12 -8", 4, BARK)

    # What he leaves behind.
    p = Part("empty", -50, -50, 70, 16)
    for x in (22, -14):
        p.shape(f"M {x - 22} 4 L {x + 32} 4 C {x + 35} 11 {x + 32} 13 {x + 26} 13 L {x - 16} 13 C {x - 23} 13 {x - 24} 9 {x - 22} 4 Z", BARK, "#7d4f26", 2.4, 2)
        for loop in (f"M {x - 18} 4 C {x - 26} -40 {x + 2} -48 {x + 2} 4", f"M {x - 19} -16 C {x - 14} -8 {x - 6} -8 {x} -18", f"M {x + 6} 5 C {x + 8} -20 {x + 28} -16 {x + 28} 5"):
            p.out.append(line(loop, 10, INK).replace("/>", ' stroke-linecap="round"/>'))
            p.out.append(line(loop, 5, WOOD).replace("/>", ' stroke-linecap="round"/>'))


def trumpeter():
    # Thin as his trumpet, in a checked cloak.
    p = Part("horn-body", -75, -165, 75, 25)
    checks = "".join(line(f"M {x} -160 C {x - 6} -100 {x * 1.5:.0f} -40 {x * 1.9:.0f} 40", 7, DEEP) for x in range(-60, 61, 20)) \
        + "".join(line(f"M -90 {y} C -30 {y + 12} 30 {y + 12} 90 {y}", 7, DEEP) for y in range(-140, 20, 24))
    p.shape("M -18 -146 C -34 -140 -36 -100 -34 -60 C -34 -30 -38 -8 -40 6 C -20 14 20 14 38 6 C 36 -20 34 -60 32 -100 C 30 -130 26 -142 14 -146 Z", CREAM, SAND, 3, 8)
    p.shape("M -35 -44 C -16 -36 16 -36 34 -46 L 35 -32 C 16 -23 -16 -23 -36 -30 Z", BARK, "#7d4f26", 2.2, 3).shape(oval(14, -34, 9, 8), BRONZE, RUST, 2.2, 3)
    p.shape("M 14 -150 C -10 -156 -34 -148 -42 -122 C -54 -84 -58 -30 -66 10 C -46 20 -30 14 -22 8 C -20 -40 -12 -90 20 -124 C 28 -134 24 -148 14 -150 Z", PALE, OWN, 3.2, 8, checks)
    p.shape("M -20 -150 C -14 -136 18 -134 26 -148 L 32 -140 C 22 -122 -20 -124 -28 -142 Z", BRONZE, RUST, 2.2, 3).shape(oval(24, -136, 8), BRONZE, RUST, 2.4, 2)

    p = Part("horn-head", -120, -150, 90, 95)
    # Hair stiff with lime, combed back as old writers describe it.
    p.shape("M 34 -92 C 20 -124 -10 -120 -34 -134 C -34 -120 -40 -116 -62 -122 C -58 -108 -66 -100 -88 -98 C -76 -88 -78 -78 -98 -66 C -78 -64 -72 -54 -86 -38 C -66 -40 -50 -36 -40 -10 C -30 -30 -20 -60 34 -92 Z", GREY, ASH, 3.2, 8)
    p.brush("M -30 -118 C -10 -108 4 -104 18 -94", 5).brush("M -60 -108 C -40 -98 -20 -96 -6 -86", 5).brush("M -78 -90 C -56 -82 -40 -78 -24 -70", 5).brush("M -84 -64 C -64 -62 -48 -58 -34 -50", 5)
    p.shape("M -30 -10 C -44 -40 -40 -88 0 -98 C 34 -100 46 -78 46 -52 C 48 -24 44 2 12 6 C -8 8 -22 2 -30 -10 Z", SKIN, BLUSH, 3.2, 6)
    p.shape("M -26 -52 C -40 -60 -44 -34 -28 -30 C -18 -30 -16 -48 -26 -52 Z", SKIN, BLUSH, 2.4, 3)
    # A beard in two plaits.
    p.shape("M -30 -22 C -18 -12 -4 -22 8 -20 C 24 -22 34 -26 46 -22 C 46 6 40 16 30 18 C 34 32 34 46 28 60 C 26 68 18 68 18 60 C 14 46 14 34 14 22 C 8 24 0 24 -4 22 C -2 36 -4 50 -10 64 C -14 72 -22 70 -20 60 C -20 44 -22 30 -22 14 C -30 4 -32 -10 -30 -22 Z", GREY, ASH, 3, 6)
    for x, y in ((24, 30), (24, 44), (-13, 32), (-14, 46)):
        p.brush(f"M {x - 8} {y - 4} C {x - 2} {y + 4} {x + 2} {y + 4} {x + 9} {y - 4}", 4)
    p.shape("M 16 54 L 32 54 L 31 62 L 17 62 Z", OWN, DEEP, 2, 2).shape("M -22 57 L -6 57 L -8 65 L -21 65 Z", OWN, DEEP, 2, 2)

    p = Part("horn", -60, -290, 130, 30)
    p.shape("M -6 6 L 6 6 C 8 -60 6 -150 10 -204 L -8 -204 C -6 -150 -8 -60 -6 6 Z", BRONZE, RUST, 3, 4)
    for y in (-14, -74, -134, -188):
        p.shape(f"M -11 {y - 5} L 12 {y - 5} L 12 {y + 5} L -11 {y + 5} Z", BRONZE, RUST, 2.4, 3)
    # The bell is a boar with its mouth open.
    p.shape("M -14 -206 C -34 -236 -20 -272 14 -272 C 30 -274 44 -266 56 -258 C 76 -262 96 -262 112 -252 C 118 -244 112 -238 100 -236 C 84 -236 74 -230 66 -224 C 78 -218 92 -214 100 -206 C 100 -196 84 -194 70 -198 C 48 -202 30 -196 12 -198 Z", BRONZE, RUST, 3.4, 8)
    p.flat("M 98 -238 C 82 -238 68 -232 58 -224 C 70 -216 84 -212 96 -206 C 88 -214 88 -228 98 -238 Z", INK).flat("M 60 -224 C 74 -230 88 -226 94 -220 C 84 -214 70 -218 60 -224 Z", "#e8604c")
    p.shape("M 78 -232 C 78 -246 82 -252 88 -258 C 90 -248 90 -240 88 -232 Z", CREAM, SAND, 2, 2).shape("M 80 -206 C 78 -214 80 -222 84 -226 C 88 -218 90 -212 88 -206 Z", CREAM, SAND, 2, 2)
    p.shape("M -18 -250 C -34 -276 -22 -288 -10 -288 C -4 -280 2 -286 10 -284 C 14 -278 22 -282 30 -278 C 34 -270 44 -272 50 -262 C 30 -270 0 -272 -18 -250 Z", OWN, DEEP, 2.8, 4)
    p.shape("M -8 -240 C -40 -262 -52 -240 -50 -226 C -34 -232 -20 -226 -6 -224 Z", BRONZE, RUST, 2.8, 4)
    p.shape(oval(34, -250, 8, 9), WHITE, None, 2.4).flat(oval(37, -249, 3.5, 5), INK).brush("M 20 -264 C 30 -266 40 -262 46 -254", 5)


def boar():
    coat, shade, bristle = "#8b5a3c", "#643a29", "#4a2a20"
    p = Part("boar-body", -115, -95, 105, 75)
    p.shape("M -96 -30 C -100 -56 -92 -66 -84 -66 L -80 -76 L -68 -72 L -60 -84 L -48 -76 L -36 -88 L -24 -78 L -10 -90 L 2 -78 L 16 -88 L 26 -76 L 42 -82 L 48 -68 L 64 -70 L 66 -48 C 30 -60 -40 -60 -96 -30 Z", bristle, None, 3)
    p.shape("M -98 -8 C -100 -50 -50 -70 0 -70 C 50 -70 88 -46 88 -4 C 88 40 40 56 -8 56 C -58 56 -96 36 -98 -8 Z", coat, shade, 3.4, 12)
    # A curl of war paint, in the taste of the old bronzes.
    p.brush("M -78 14 C -88 -34 -34 -50 -18 -18 C -8 8 -46 22 -52 0 C -54 -12 -38 -18 -34 -6", 13, PALE, .4).brush("M -20 -14 C 0 -46 40 -38 44 -10", 12, PALE, .4)
    p.brush("M -30 44 C -10 50 14 48 30 42", 4).brush("M 62 -36 C 70 -20 70 6 62 22", 5)

    p = Part("boar-head", -60, -95, 125, 60)
    p.shape("M -26 -46 C -46 -86 -26 -90 -16 -88 C 0 -84 8 -70 10 -54 Z", coat, shade, 3, 6).flat("M -22 -56 C -30 -76 -22 -80 -14 -78 C -6 -74 -2 -66 0 -58 Z", "#c98a72")
    p.shape("M -44 -2 C -48 -44 -14 -64 22 -56 C 44 -50 56 -36 84 -36 C 98 -34 104 -22 102 -8 C 100 6 92 12 80 12 C 62 14 50 22 34 32 C 8 46 -40 38 -44 -2 Z", coat, shade, 3.4, 9)
    p.shape("M 84 -38 C 100 -44 112 -34 112 -14 C 112 4 104 16 90 12 C 80 6 78 -32 84 -38 Z", "#d58f78", "#a9604f", 3, 5).flat(oval(94, -20, 4, 6), INK).flat(oval(104, -16, 3.4, 5.4), INK)
    p.brush("M 78 14 C 62 14 46 22 30 14", 6)
    p.shape("M 58 18 C 50 4 56 -14 70 -22 C 70 -8 74 4 72 14 C 68 20 62 20 58 18 Z", CREAM, SAND, 2.6, 4)
    p.shape("M -46 -34 C -36 -8 -34 14 -30 36 L -42 38 C -56 16 -58 -12 -54 -34 Z", BRONZE, RUST, 2.6, 3)

    p = Part("hoof", -20, -20, 22, 12)
    p.shape("M -13 -12 L 12 -12 L 17 8 L -15 8 Z", "#3a2a26", INK, 2.4, 3).brush("M 2 -8 L 4 8", 4)


def goose():
    p = Part("goose-body", -130, -95, 100, 75)
    p.shape("M -78 -34 C -100 -44 -116 -62 -122 -84 C -104 -78 -96 -80 -88 -88 C -80 -76 -66 -64 -48 -54 Z", WHITE, "#cddbe6", 3.2, 7)
    p.shape("M -88 -36 C -50 -56 -8 -60 32 -66 C 66 -72 88 -40 82 -4 C 76 40 30 60 -14 56 C -60 52 -92 10 -88 -36 Z", WHITE, "#cddbe6", 3.4, 13)
    p.brush("M 30 38 C 36 34 40 30 44 24", 4).brush("M 44 36 C 50 32 54 28 57 22", 4)
    p = Part("goose-wing", -120, -50, 40, 60)
    p.shape("M 26 -14 C 16 -40 -30 -42 -70 -34 C -90 -32 -104 -36 -112 -42 C -110 -28 -104 -20 -94 -16 C -102 -14 -106 -14 -108 -14 C -102 -2 -92 4 -80 6 C -84 8 -88 10 -92 10 C -80 24 -60 28 -44 26 C -46 30 -50 32 -52 34 C -24 46 26 34 26 -14 Z", WHITE, "#cddbe6", 3.2, 9)
    p.brush("M -78 -14 C -56 -12 -40 -16 -26 -22", 4).brush("M -62 8 C -40 10 -26 4 -14 -6", 4).brush("M -36 26 C -20 24 -8 16 0 6", 4)
    p = Part("goose-head", -50, -65, 110, 40)
    p.shape("M -34 14 C -46 -20 -30 -52 4 -52 C 34 -52 44 -30 40 -6 C 38 16 18 24 0 24 C -16 24 -28 24 -34 14 Z", WHITE, "#cddbe6", 3.2, 8)
    p.shape("M 26 -32 C 40 -44 54 -34 66 -22 C 82 -14 96 -10 98 -2 C 90 4 60 6 28 4 C 34 -8 34 -20 26 -32 Z", "#ff9d2e", "#d86a12", 3, 6).brush("M 60 -18 C 66 -16 70 -14 74 -12", 4)
    p = Part("goose-jaw", -15, -12, 70, 30)
    p.shape("M -4 -4 C 20 0 44 -2 62 -4 C 56 10 30 20 4 14 C -8 10 -10 0 -4 -4 Z", "#ff9d2e", "#d86a12", 2.8, 5).flat("M 6 0 C 24 2 38 2 48 0 C 36 8 20 10 6 0 Z", "#e8604c")
    p = Part("goose-foot", -22, -20, 46, 14)
    p.shape("M -12 -6 C -4 -14 4 -14 10 -8 L 40 4 C 42 9 38 11 32 9 L 24 7 L 18 11 L 10 7 L 2 11 L -8 8 C -16 6 -16 -2 -12 -6 Z", "#ff9d2e", "#d86a12", 2.6, 3)


def shared():
    Part("dot", -34, -34, 34, 34).flat(oval(0, 0, 32), WHITE)
    # Dust, as one cloud of lumps with a curl or two inside.
    p = Part("puff", -66, -58, 66, 56)
    lumps = ((-34, 6, 20), (-20, -20, 22), (10, -26, 24), (36, -6, 21), (30, 18, 19), (2, 22, 23), (-24, 22, 17), (0, 0, 28))
    for fill, more, x, y in ((INK, 4, 1.5, 2.5), ("#e2cfa6", 0, 0, 0), ("#fff6e2", -1.5, -2, -4)):
        for a, b, r in lumps:
            p.flat(oval(a + x, b + y, r + more), fill)
    p.brush("M -40 -4 C -36 -16 -22 -18 -16 -8 C -14 -2 -22 2 -26 -4", 5).brush("M 14 -34 C 26 -34 32 -22 24 -14", 5).brush("M 2 18 C 10 26 24 22 24 12", 5)
    p = Part("nose", -40, -30, 42, 32)
    p.shape(oval(0, 0, 32, 22), NOSE, "#e98a62", 3.2, 6).brush("M -16 -8 C -10 -15 0 -16 8 -14", 5, "#ffe3cc")
    p = Part("eye", -14, -20, 16, 22)
    p.shape(oval(0, 0, 10, 15), WHITE, "#dfe6ea", 2.2, 3)
    p = Part("fist", -30, -28, 32, 30)
    p.shape("M -20 -14 C -10 -24 14 -24 20 -14 C 26 -2 24 14 14 19 C 0 24 -18 22 -22 8 C -24 0 -24 -8 -20 -14 Z", SKIN, BLUSH, 3, 6)
    p.brush("M -4 -20 C -2 -14 -2 -10 -4 -5", 4).brush("M 7 -20 C 9 -14 9 -10 8 -5", 4)
    p.shape("M -20 0 C -10 -8 6 -8 13 -2 C 16 6 6 10 -6 8 C -14 8 -20 6 -20 0 Z", SKIN, BLUSH, 2.4, 3)
    p = Part("palm", -32, -42, 36, 28)
    p.shape("M -18 8 C -26 -4 -30 -12 -24 -16 C -18 -18 -14 -10 -11 -6 C -14 -20 -14 -34 -7 -35 C 0 -36 1 -22 2 -14 C 5 -26 10 -36 17 -32 C 22 -28 16 -16 13 -9 C 18 -16 26 -22 29 -16 C 32 -10 22 4 16 14 C 8 22 -10 22 -18 8 Z", SKIN, BLUSH, 3, 5)
    p = Part("clog", -28, -24, 44, 14)
    p.shape("M -20 -14 C -22 -4 -22 4 -18 8 L 30 8 C 38 6 38 -4 28 -8 C 18 -10 14 -20 4 -19 C -4 -19 -12 -18 -20 -14 Z", BARK, "#7d4f26", 3, 5)


def recruit():
    # One of the cohort on the hill, in one piece.
    p = Part("recruit", -75, -285, 80, 20)
    for x in (-17, 17):
        p.out += [line(f"M {x} -50 L {x} -8", 24, INK), line(f"M {x} -50 L {x} -8", 16, SKIN)]
        p.add("sandal", x, -8)
    p.add("legion-body", 0, -48).add("legion-head", 2, -128)
    for x, y in ((19, -176), (40, -177)):
        p.add("eye", x, y, 1.1).flat(oval(x + 1, y + 1, 4.6), INK)
    p.add("nose", 44, -154, .72).add("shield", 4, -66)


def scenery():
    p = Part("hut", -150, -215, 150, 15)
    p.shape("M -84 -70 C -88 -40 -88 -20 -86 6 L 86 6 C 88 -20 88 -40 84 -70 Z", LOAM, CLAY, 3.2, 8)
    for x in (-66, -44, 48, 68):
        p.brush(f"M {x} -52 C {x + 2} -34 {x - 2} -18 {x} 2", 6, BARK)
    p.shape("M -24 6 C -28 -30 -26 -54 0 -56 C 26 -54 28 -30 24 6 Z", "#5b3d28", None, 2.8)
    p.shape("M -134 -58 C -96 -92 -40 -140 -10 -196 C -4 -204 6 -204 11 -196 C 40 -140 96 -92 134 -58 C 120 -44 108 -56 96 -46 C 84 -40 74 -54 60 -46 C 46 -38 34 -52 20 -46 C 6 -38 -8 -50 -22 -46 C -36 -40 -48 -52 -62 -46 C -76 -40 -88 -54 -100 -46 C -112 -42 -126 -46 -134 -58 Z", STRAW, HAY, 3.6, 13)
    for a in ("M -6 -176 C -24 -138 -56 -104 -84 -80", "M 2 -170 C -4 -136 -18 -104 -30 -74", "M 8 -172 C 14 -136 24 -104 36 -76", "M 14 -176 C 34 -138 60 -108 88 -82", "M -40 -112 C -52 -96 -66 -86 -80 -76", "M 58 -98 C 70 -88 82 -80 94 -72"):
        p.brush(a, 5)
    p.shape("M -16 -186 C -8 -178 8 -178 17 -186 C 14 -200 6 -212 0 -212 C -6 -212 -14 -200 -16 -186 Z", OWN, DEEP, 2.8, 4)
    p = Part("menhir", -50, -190, 55, 15)
    p.shape("M -34 6 C -42 -50 -40 -110 -16 -160 C -8 -180 12 -182 22 -160 C 40 -110 44 -50 36 6 Z", ROCK, SLATE, 3.4, 12)
    p.brush("M -8 -130 C -12 -112 -10 -100 -14 -88", 5).brush("M 16 -78 C 18 -62 14 -50 16 -38", 5).brush("M -20 -44 C -14 -40 -8 -40 -2 -44", 4)
    p = Part("oak", -120, -250, 125, 15)
    p.shape("M -20 6 C -10 -30 -12 -70 -14 -104 L 18 -104 C 16 -70 16 -30 28 6 C 10 0 -4 0 -20 6 Z", WOOD, BARK, 3.2, 6)
    p.shape("M -86 -92 C -124 -104 -112 -152 -82 -152 C -90 -190 -46 -214 -22 -194 C -6 -226 50 -218 52 -184 C 90 -190 112 -150 90 -128 C 108 -100 70 -78 46 -92 C 26 -74 -10 -74 -26 -90 C -46 -74 -76 -76 -86 -92 Z", LEAF, MOSS, 3.6, 14)
    p.brush("M -58 -128 C -48 -118 -36 -118 -28 -126", 5).brush("M 6 -152 C 16 -142 30 -142 38 -150", 5).brush("M 36 -116 C 44 -110 54 -110 62 -116", 5).brush("M -24 -166 C -16 -160 -8 -160 0 -166", 4)
    p = Part("tuft", -46, -46, 46, 10)
    for x, y, lean in ((-20, -20, -14), (-9, -32, -6), (2, -38, 2), (13, -30, 9), (24, -18, 16)):
        p.brush(f"M {x * .6:.0f} 4 C {x * .7:.0f} {y * .5:.0f} {x} {y * .8:.0f} {x + lean} {y}", 9, MOSS, .3)
    p.flat(oval(-26, -24, 5), CREAM).flat(oval(30, -21, 5), CREAM).flat(oval(-26, -24, 2), BRONZE).flat(oval(30, -21, 2), BRONZE)
    # What stands far away is inked in brown and not in black.
    for name in ("hut", "menhir", "oak", "recruit"):
        Part.made[name].out = [mark.replace(INK, FAR) for mark in Part.made[name].out]


def banquet():
    p = Part("table", -330, -95, 330, 60)
    cloth = "".join(line(f"M {x} -40 L {x} 60", 9, OWN) for x in range(-310, 311, 62)) + line("M -330 6 L 330 6", 9, OWN)
    p.shape("M -306 -30 C -200 -24 200 -24 306 -30 L 314 34 C 290 44 280 26 256 40 C 232 50 222 28 196 42 C 172 50 160 30 134 42 C 108 52 98 30 72 42 C 46 52 34 30 8 42 C -18 52 -28 30 -54 42 C -80 52 -92 30 -118 42 C -144 52 -152 30 -178 42 C -204 50 -214 30 -240 42 C -264 50 -290 40 -312 34 Z", CREAM, SAND, 3.4, 9, cloth)
    p.shape("M -318 -44 C -200 -38 200 -38 318 -44 L 320 -28 C 200 -20 -200 -20 -320 -28 Z", WOOD, BARK, 3.2, 5)
    # Bread, a cheese, turnips and apples.
    p.shape("M -262 -44 C -266 -76 -190 -80 -184 -44 Z", "#e7a24c", "#b56a24", 3, 7).brush("M -240 -66 L -230 -50", 5).brush("M -222 -70 L -212 -52", 5).brush("M -204 -66 L -198 -50", 4)
    p.shape("M 176 -44 L 176 -72 C 200 -84 240 -84 262 -72 L 262 -44 Z", "#ffe08a", "#e0ac3c", 3, 6).flat(oval(200, -58, 6, 4), "#c98a28").flat(oval(232, -54, 7, 5), "#c98a28").flat(oval(246, -66, 4, 3), "#c98a28")
    for x in (-128, -104):
        p.shape(f"M {x - 14} -56 C {x - 14} -72 {x + 14} -72 {x + 14} -56 C {x + 12} -46 {x + 4} -44 {x} -40 C {x - 4} -44 {x - 12} -46 {x - 14} -56 Z", "#fbeef4", "#c983ac", 2.6, 7).brush(f"M {x} -68 C {x - 4} -78 {x - 10} -82 {x - 14} -82", 6, "#3f8f3a").brush(f"M {x} -68 C {x + 4} -80 {x + 8} -84 {x + 12} -84", 6, "#3f8f3a")
    for x, y in ((108, -54), (132, -54), (120, -70)):
        p.shape(oval(x, y, 12), "#e8503c", "#a92f2a", 2.6, 4).brush(f"M {x} {y - 10} L {x + 4} {y - 18}", 4)
    p = Part("mug", -22, -40, 34, 14)
    p.shape("M 12 -18 C 32 -22 32 4 12 2 L 12 -4 C 22 -4 22 -14 12 -12 Z", WOOD, BARK, 2.4, 3)
    p.shape("M -15 -26 L 14 -26 L 12 8 L -13 8 Z", WOOD, BARK, 2.8, 5).brush("M -14 -12 L 13 -12", 5, BRONZE)
    p.shape("M -18 -26 C -20 -36 -8 -38 -4 -34 C 2 -40 12 -36 14 -32 C 20 -30 18 -22 12 -24 C 6 -18 2 -22 -2 -22 C -8 -18 -16 -20 -18 -26 Z", CREAM, SAND, 2.4, 3)


for draw in (grandmother, soldier, trumpeter, boar, goose, shared, recruit, scenery, banquet):
    draw()
here = Path(__file__).resolve().parent
for name, part in Part.made.items():
    (here / f"{name}.svg").write_text(part.svg())
