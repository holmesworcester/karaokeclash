"""Bakes the four sea maps: how far each point is from a coast, one ocean in each channel."""
import json, sys
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt

WIDE, HIGH, FINE, REACH = 1400, 560, 3, 20.
# Longitude and latitude of the middle, then degrees from there to the left edge.
SEAS = [(-152, 10, 112), (-30, 8, 104), (80, -18, 100), (10, -74, 112)]


def flat(land):
    """Land on a plain grid, ten points to a degree."""
    picture = Image.new("L", (3600, 1800))
    pen = ImageDraw.Draw(picture)
    for shape in land["features"]:
        for ring in shape["geometry"]["coordinates"]:
            pen.polygon([((lon + 180) * 10, (90 - lat) * 10) for lon, lat in ring], fill=255)
    return np.asarray(picture) > 127


def bake(land, sea):
    """Azimuthal equidistant: true distance and direction from the middle of the sea."""
    lon0, lat0, reach = np.radians(sea)
    x, y = np.meshgrid(np.arange(WIDE * FINE) + .5 - WIDE * FINE / 2, HIGH * FINE / 2 - np.arange(HIGH * FINE) - .5)
    far = np.maximum(np.hypot(x, y), 1e-6)
    c = np.minimum(far * reach / (WIDE * FINE / 2), np.pi)
    lat = np.arcsin(np.clip(np.cos(c) * np.sin(lat0) + y * np.sin(c) * np.cos(lat0) / far, -1, 1))
    lon = lon0 + np.arctan2(x * np.sin(c), far * np.cos(lat0) * np.cos(c) - y * np.sin(lat0) * np.sin(c))
    inside = land[np.clip((90 - np.degrees(lat)) * 10, 0, 1799).astype(int), ((np.degrees(lon) + 180) % 360 * 10).astype(int) % 3600]
    away = (distance_transform_edt(inside) - distance_transform_edt(~inside)) / FINE
    away = away.reshape(HIGH, FINE, WIDE, FINE).mean((1, 3))
    return np.clip(127.5 + away / REACH * 127.5, 0, 255).astype("u1")


land = flat(json.load(open(sys.argv[1])))
Image.fromarray(np.dstack([bake(land, sea) for sea in SEAS]), "RGBA").save(sys.argv[2], optimize=True)
