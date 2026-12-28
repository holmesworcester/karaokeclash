"""Draws every picture of this theme again: python3 bake.py. Needs numpy, scipy and Pillow, and takes a minute."""
import sys
from multiprocessing import Pool
from pathlib import Path

from PIL import Image

sys.dont_write_bytecode = True
import horse
import pose
import scene

HERE = Path(__file__).resolve().parent


def frame(p):
    wood = horse.cut_in_wood(*p)
    return wood, horse.laid_on(*p, wood)


def stack(pictures, gap=8):
    """Strips above each other, with their edges drawn on into the gap."""
    whole = Image.new(pictures[0].mode, (pictures[0].width, sum(it.height + gap for it in pictures)))
    y = 0
    for it in pictures:
        whole.paste(it.crop((0, it.height - 1, it.width, it.height)).resize((it.width, gap)), (0, y + it.height))
        whole.paste(it, (0, y))
        y += it.height + gap
    return whole


def save(picture, name, paint):
    picture.save(HERE / f"{name}.webp", quality=82 if paint else 100, alpha_quality=88, lossless=not paint, method=6, exact=True)


def main():
    with Pool(6) as pool:
        frames = pool.map(frame, pose.poses())
    wide, high = horse.CELL
    for k, name in enumerate(("horse-wood", "horse-paint")):
        sheet = Image.new("RGBA", (wide * 8, high * 8))
        for n, pair in enumerate(frames):
            sheet.paste(pair[k], (n % 8 * wide, n // 8 * high))
        save(sheet, name, k)
    save(scene.sky_in_wood(), "sky-wood", False)
    save(scene.sky_in_paint(), "sky-paint", True)
    save(stack([scene.sea_in_wood(), scene.sand_in_wood()]), "strand-wood", False)
    save(stack([scene.sea_in_paint(), scene.sand_in_paint()]), "strand-paint", True)
    folk = scene.folk_in_wood()
    save(folk, "folk-wood", False)
    save(scene.folk_in_paint(folk), "folk-paint", True)
    save(scene.dabs(), "dabs", True)


if __name__ == "__main__":
    main()
