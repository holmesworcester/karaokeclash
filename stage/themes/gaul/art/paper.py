#!/usr/bin/env python3
"""Makes paper.png beside this file: the tooth of cheap paper, clear except for darker and lighter fibers. It tiles."""
from pathlib import Path

import numpy as np
from PIL import Image

SIZE = 512
rng = np.random.default_rng(24)
fx, fy = np.meshgrid(np.fft.fftfreq(SIZE) * SIZE, np.fft.fftfreq(SIZE) * SIZE)


def cloud(width, height):
    """Noise whose grains are about this many points wide and high."""
    keep = np.exp(-(fx * width / SIZE) ** 2 * 6 - (fy * height / SIZE) ** 2 * 6)
    out = np.fft.ifft2(np.fft.fft2(rng.normal(size=(SIZE, SIZE))) * keep).real
    return out / out.std()


tooth = .5 * cloud(1.6, 1.6) + .3 * cloud(12, 1.5) + .3 * cloud(1.5, 12) + .5 * cloud(70, 70)
dark = tooth < 0
picture = np.zeros((SIZE, SIZE, 4), "u1")
picture[..., :3] = np.where(dark[..., None], (70, 40, 20), (255, 246, 222))
picture[..., 3] = np.clip(np.abs(tooth) * np.where(dark, 13, 11), 0, 40)
Image.fromarray(picture).save(Path(__file__).with_name("paper.png"), optimize=True)
