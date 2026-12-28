"""Makes stage/fonts/ShopLabel.ttf and ShopTitle.ttf out of Fira Sans. Run it as `letters.py FOLDER_WITH_FIRA`. Needs fontTools.

The shop builder set its little pictures in an older cousin of Fira. Beside the real buttons and titles Fira is a
twentieth too wide, and its small capitals are a touch too tall and too narrow."""
import sys
from pathlib import Path

from fontTools import subset
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

FROM, TO = Path(sys.argv[1]), Path(__file__).resolve().parents[2] / "fonts"
KEEP = [*range(0x20, 0x180), 0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2026]
WIDER = {"s.sc": 1.09, "o.sc": 1.03, "a.sc": 1.03}


def small_caps(font):
    """What each lowercase letter turns into."""
    table, small = font["GSUB"].table, {}
    for record in table.FeatureList.FeatureRecord:
        if record.FeatureTag == "smcp":
            for n in record.Feature.LookupListIndex:
                for part in table.LookupList.Lookup[n].SubTable:
                    small.update(getattr(getattr(part, "ExtSubTable", part), "mapping", {}))
    return small


def make(source, name, family, wide, caps=False):
    font = TTFont(FROM / source)
    glyf, metrics, shapes = font["glyf"], font["hmtx"].metrics, font.getGlyphSet()
    names, small = font.getBestCmap(), small_caps(font) if caps else {}
    new = {}
    for code in KEEP:
        if code in names:
            old = small.get(names[code], names[code])
            whole, pen = DecomposingRecordingPen(shapes), TTGlyphPen(None)
            shapes[old].draw(whole)
            own = wide * WIDER.get(old, 1)
            whole.replay(TransformPen(pen, (own, 0, 0, .95 if old != names[code] else 1, 0, 0)))
            new[names[code]] = pen.glyph(), round(metrics[old][0] * own)
    for glyph, (shape, width) in new.items():
        glyf[glyph] = shape
        shape.recalcBounds(glyf)
        metrics[glyph] = width, getattr(shape, "xMin", 0)
    cut = subset.Subsetter(subset.Options(hinting=False, layout_features=[], name_IDs=["*"], notdef_outline=True, drop_tables=["GDEF", "GPOS", "GSUB", "DSIG", "gasp"]))
    cut.populate(unicodes=KEEP)
    cut.subset(font)
    for entry in font["name"].names:
        text = {1: family, 3: name, 4: family, 6: name, 16: family}.get(entry.nameID)
        if text:
            entry.string = text
    font.save(TO / f"{name}.ttf")


make("FiraSans-SemiBold.ttf", "ShopLabel", "Shop Label", .94)
make("FiraSans-Regular.ttf", "ShopTitle", "Shop Title", .935, True)
