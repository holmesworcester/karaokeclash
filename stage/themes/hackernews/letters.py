"""Makes stage/fonts/LinkSans.ttf and LinkSansBold.ttf out of DejaVu Sans. Needs fontTools and the DejaVu fonts.

A page that asked for Verdana got letters that DejaVu Sans nearly has: most widths agree to a thousandth. What gives
it away are the serifs on I, J and j, the wider punctuation and the wider space. Those are drawn and spaced anew here.
The license wants another name for a changed font."""
from pathlib import Path

from fontTools import subset
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

FROM, TO = Path("/usr/share/fonts/truetype/dejavu"), Path(__file__).resolve().parents[2] / "fonts"
KEEP = [*range(0x20, 0x250), *range(0x370, 0x530), *range(0x1E00, 0x2070), 0x20AC, 0x2122, 0x2190, 0x2191, 0x2192, 0x2193, 0x25B2, 0x25BC, 0x266A, 0x266B]
# Width of each character that differs, and how much wider and heavier its shape gets, in 1/2048 of the type size.
REGULAR = {" ": 720, "(": (930, 1.18), ")": (930, 1.18), ",": (745, 1.13), ".": (745, 1.13), ":": (930, 1.13), ";": (930, 1.13), "-": (930, 1.14),
           "/": (930, 1.12), "\\": (930, 1.12), "[": (930, 1.1), "]": (930, 1.1), "|": (930, 1.02), "_": (1302, 1.22), "*": (1302, 1.08), "%": (2204, 1.1),
           "a": 1230, "b": 1276, "c": (1067, 1.02), "d": 1276, "e": (1220, .98), "g": 1276, "k": 1212, "p": 1276, "q": 1276, "r": (874, 1.05), "i": 562, "l": 562,
           "S": (1400, 1.09), "K": 1419, "M": (1726, .97), "T": 1262, "?": 1117, "'": (550, 1.2), "&": (1488, 1.02)}
BOLD = {" ": 700, "(": (1113, 1.2), ")": (1113, 1.2), "|": (1113, 1.2), "-": (983, 1.2), "/": (1412, 1.2), "!": 824, "?": 1263, "%": (2605, 1.2),
        "a": 1368, "b": 1432, "d": 1432, "e": 1360, "g": 1432, "p": 1432, "q": 1432, "F": 1332, "M": (1941, .95), "Z": (1417, .96), "w": (2006, 1.09), "t": 933, "z": 1222}
REGULAR |= dict.fromkeys("0123456789", 1302)
BOLD |= dict.fromkeys("0123456789", 1456)


def outline(points):
    """One closed shape. A point is (x, y), or (x, y, 0) where a curve is only pulled towards it."""
    pen, curve = TTGlyphPen(None), []
    pen.moveTo(points[0][:2])
    for x, y, *off in points[1:]:
        curve.append((x, y))
        if not off:
            pen.qCurveTo(*curve) if len(curve) > 1 else pen.lineTo((x, y))
            curve = []
    pen.closePath()
    return pen.glyph()


def serifed(bold):
    """I, J and j the way a screen face for small sizes draws them, with bars that keep I apart from l."""
    if bold:
        return {"I": (1118, [(123, 1493), (995, 1493), (995, 1227), (752, 1227), (752, 266), (995, 266), (995, 0), (123, 0), (123, 266), (366, 266), (366, 1227), (123, 1227)]),
                "J": (1137, [(270, 1493), (966, 1493), (966, 480), (966, 230, 0), (690, -29, 0), (420, -29), (210, -29, 0), (42, 18), (42, 318), (90, 318), (210, 262, 0), (360, 262), (580, 262, 0), (580, 500), (580, 1227), (270, 1227)])}
    return {"I": (862, [(137, 1493), (725, 1493), (725, 1341), (532, 1341), (532, 152), (725, 152), (725, 0), (137, 0), (137, 152), (330, 152), (330, 1341), (137, 1341)]),
            "J": (931, [(290, 1493), (746, 1493), (746, 410), (746, 200, 0), (540, -29, 0), (310, -29), (170, -29, 0), (44, 6), (44, 194), (56, 194), (180, 141, 0), (292, 141), (420, 141, 0), (544, 270, 0), (544, 450), (544, 1332), (290, 1332)])}


def draw_j(font, bold):
    """The stem of j gets a bar to the left of its head."""
    glyf, metrics = font["glyf"], font["hmtx"].metrics
    old = list(glyf["j"].getCoordinates(glyf)[0])
    push, bar, low = (106, -10, 870) if bold else (150, 118, 977)
    stem, tall = old[0][0] + push, old[0][1]
    pen = TTGlyphPen(None)
    pen.moveTo((bar, tall))
    pen.lineTo((old[1][0] + push, tall))
    pen.lineTo((old[2][0] + push, old[2][1]))
    pen.qCurveTo((old[3][0] + push, old[3][1]), (old[4][0] + push, old[4][1]), (old[5][0] + push, old[5][1]))
    for x, y in old[6:9]:
        pen.lineTo((x + push, y))
    pen.qCurveTo((old[9][0] + push, old[9][1]), (old[10][0] + push, old[10][1]), (old[11][0] + push, old[11][1]))
    pen.lineTo((stem, low))
    pen.lineTo((bar, low))
    pen.closePath()
    pen.moveTo((old[12][0] + push, old[12][1]))
    for x, y in old[13:16]:
        pen.lineTo((x + push, y))
    pen.closePath()
    glyf["j"] = pen.glyph()
    metrics["j"] = (825 if bold else 705, 0)


def widen(font, name, width, wider):
    """A shape `wider` than it was, in the middle of its new width as it was in the old one."""
    glyf, metrics, shapes = font["glyf"], font["hmtx"].metrics, font.getGlyphSet()
    old = metrics[name][0]
    pen = TTGlyphPen(None)
    shapes[name].draw(TransformPen(pen, (wider, 0, 0, 1, (width - old * wider) / 2, 0)))
    glyf[name] = pen.glyph()
    metrics[name] = (width, 0)


def make(source, name, bold):
    font = TTFont(FROM / source)
    options = subset.Options(hinting=False, layout_features=[], name_IDs=["*"], notdef_outline=True, drop_tables=["FFTM", "GDEF", "GPOS", "GSUB", "MATH", "kern", "gasp"])
    cut = subset.Subsetter(options)
    cut.populate(unicodes=KEEP)
    cut.subset(font)
    names = font.getBestCmap()
    for letter, how in (BOLD if bold else REGULAR).items():
        width, wider = how if isinstance(how, tuple) else (how, 1.)
        widen(font, names[ord(letter)], width, wider)
    for letter, (width, points) in serifed(bold).items():
        font["glyf"][letter] = outline(points)
        font["hmtx"].metrics[letter] = (width, 0)
    draw_j(font, bold)
    for glyph in font["glyf"].keys():
        shape = font["glyf"][glyph]
        shape.recalcBounds(font["glyf"])
        font["hmtx"].metrics[glyph] = (font["hmtx"].metrics[glyph][0], getattr(shape, "xMin", 0))
    note = "\nChanged for a karaoke screen: I, J, j, the punctuation and the spacing. Not made or endorsed by the authors of DejaVu."
    for entry in list(font["name"].names):
        text = {1: "Link Sans", 2: "Bold" if bold else "Regular", 3: name, 4: "Link Sans Bold" if bold else "Link Sans", 6: name, 16: "Link Sans", 17: "Bold" if bold else "Regular"}.get(entry.nameID)
        if entry.nameID == 0:
            text = entry.toUnicode() + note
        if text:
            entry.string = text
    font.save(TO / f"{name}.ttf")


make("DejaVuSans.ttf", "LinkSans", False)
make("DejaVuSans-Bold.ttf", "LinkSansBold", True)
