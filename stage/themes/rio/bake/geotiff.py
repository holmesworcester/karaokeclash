"""Just enough of a GeoTIFF reader for tiled, deflated DEM and land cover files."""
import struct, zlib
import numpy as np

SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 12: 8, 16: 8}

class Tiff:
    def __init__(self, path):
        self.f = open(path, "rb")
        head = self.f.read(16)
        assert head[:2] == b"II"
        self.big = struct.unpack("<H", head[2:4])[0] == 43
        at = struct.unpack("<Q", head[8:16])[0] if self.big else struct.unpack("<I", head[4:8])[0]
        self.f.seek(at)
        n = struct.unpack("<Q", self.f.read(8))[0] if self.big else struct.unpack("<H", self.f.read(2))[0]
        size = 20 if self.big else 12
        raw = self.f.read(n * size)
        self.tags = {}
        for k in range(n):
            e = raw[k * size:(k + 1) * size]
            tag, kind = struct.unpack("<HH", e[:4])
            count = struct.unpack("<Q", e[4:12])[0] if self.big else struct.unpack("<I", e[4:8])[0]
            data = e[12:] if self.big else e[8:]
            need = SIZES.get(kind, 1) * count
            if need > len(data):
                self.f.seek(struct.unpack("<Q" if self.big else "<I", data)[0])
                data = self.f.read(need)
            code = {1: "u1", 2: "S1", 3: "<u2", 4: "<u4", 12: "<f8", 16: "<u8"}.get(kind)
            if code:
                self.tags[tag] = np.frombuffer(data[:need], code)
        t = self.tags
        self.w, self.h = int(t[256][0]), int(t[257][0])
        self.tw, self.th = int(t[322][0]), int(t[323][0])
        self.pred = int(t[317][0]) if 317 in t else 1
        self.bits = int(t[258][0])
        self.step = t[33550][:2]
        self.lon, self.lat = t[33922][3:5]

    def read(self, x0, y0, x1, y1):
        kind = "f4" if self.bits == 32 else "u1"
        out = np.zeros((y1 - y0, x1 - x0), kind)
        across = (self.w + self.tw - 1) // self.tw
        for ty in range(y0 // self.th, (y1 - 1) // self.th + 1):
            for tx in range(x0 // self.tw, (x1 - 1) // self.tw + 1):
                k = ty * across + tx
                size = int(self.tags[325][k])
                if size == 0:
                    continue
                self.f.seek(int(self.tags[324][k]))
                raw = zlib.decompress(self.f.read(size))
                a = np.frombuffer(raw, "u1").reshape(self.th, -1)
                if self.pred == 3:
                    a = np.cumsum(a, axis=1, dtype="u1").reshape(self.th, 4, self.tw)
                    a = a[:, ::-1].transpose(0, 2, 1).copy().view("<f4")[..., 0]
                elif self.pred == 2:
                    a = np.cumsum(a, axis=1, dtype="u1")
                elif self.bits == 32:
                    a = a.copy().view("<f4")
                ax, ay = tx * self.tw, ty * self.th
                sx0, sy0, sx1, sy1 = max(x0, ax), max(y0, ay), min(x1, ax + self.tw), min(y1, ay + self.th)
                out[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = a[sy0 - ay:sy1 - ay, sx0 - ax:sx1 - ax]
        return out

    def window(self, west, south, east, north):
        x0, x1 = round((west - self.lon) / self.step[0]), round((east - self.lon) / self.step[0])
        y0, y1 = round((self.lat - north) / self.step[1]), round((self.lat - south) / self.step[1])
        return self.read(max(0, x0), max(0, y0), min(self.w, x1), min(self.h, y1))
