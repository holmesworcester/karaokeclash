"""Metres around the statue, and the OpenStreetMap files in them."""
import json, os
from pathlib import Path
import numpy as np
ROOT = os.environ["RIO"].rstrip("/") + "/"      # Holds dem/, cover/ and osm/, and takes the heavy files in bake/.
TO = str(Path(__file__).resolve().parent.parent) + "/"
LAT, LON = -22.951914, -43.210460  # The middle of the pedestal.
KY, KX = 110755.0, 102540.0

def xy(lat, lon):
    return (np.asarray(lon) - LON) * KX, (np.asarray(lat) - LAT) * KY

def load(name):
    return json.load(open(ROOT + "osm/" + name))["elements"]

def line(e):
    g = [p for p in e["geometry"] if p]
    x, y = xy([p["lat"] for p in g], [p["lon"] for p in g])
    return np.stack([x, y], 1)
