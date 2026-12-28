"""Brush and ink for flat shapes: every outline is thin toward the light and swells away from it."""
import math, re

INK = "#17100d"
LEAN = (1.3, 2.1)      # Where the ink gathers.


def flat(d, steps=14):
    """The points of a path of M, L, C, Q and Z, all absolute."""
    nums = re.findall(r"[MLCQZ]|-?\d*\.?\d+", d)
    out, at, k, op = [], (0, 0), 0, "M"
    def take(n):
        nonlocal k
        got = [(float(nums[k + 2 * j]), float(nums[k + 2 * j + 1])) for j in range(n)]
        k += 2 * n
        return got
    while k < len(nums):
        if nums[k].isalpha():
            op = nums[k]
            k += 1
            if op == "Z":
                out.append(out[0])
                continue
        if op in "ML":
            at = take(1)[0]
            out.append(at)
            continue
        ends = [at] + take(3 if op == "C" else 2)
        n = len(ends) - 1
        for s in range(1, steps + 1):
            t = s / steps
            out.append(tuple(sum(math.comb(n, j) * (1 - t) ** (n - j) * t ** j * p[a] for j, p in enumerate(ends)) for a in (0, 1)))
        at = ends[-1]
    return out


def path(points):
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in points) + " Z"


def oval(x, y, rx, ry=None, turn=0):
    ry = ry or rx
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    k = .5523
    way = [(rx, 0), (rx, ry * k), (rx * k, ry), (0, ry), (-rx * k, ry), (-rx, ry * k), (-rx, 0), (-rx, -ry * k), (-rx * k, -ry), (0, -ry), (rx * k, -ry), (rx, -ry * k), (rx, 0)]
    p = [f"{x + a * c - b * s:.1f} {y + a * s + b * c:.1f}" for a, b in way]
    return f"M {p[0]} C {' '.join(p[1:4])} C {' '.join(p[4:7])} C {' '.join(p[7:10])} C {' '.join(p[10:13])} Z"


class Part:
    """One drawing, with its joint at 0, 0."""
    made = {}

    def __init__(self, name, left, top, right, bottom):
        self.box, self.out, self.clips = (left, top, right - left, bottom - top), [], 0
        Part.made[name] = self

    def flat(self, d, fill):
        self.out.append(f'<path d="{d}" fill="{fill}"/>')
        return self

    def shape(self, d, fill, dark=None, w=2.6, k=5, inside=""):
        """A filled shape with its ink, a crescent of shade and, inside it, a pattern."""
        self.out.append(f'<path d="{d}" fill="{INK}" stroke="{INK}" stroke-width="{2 * w}" stroke-linejoin="round" transform="translate({LEAN[0] * w / 2.6:.2f} {LEAN[1] * w / 2.6:.2f})"/>')
        if not dark and not inside:
            return self.flat(d, fill)
        self.clips += 1
        self.out.append(f'<clipPath id="c{self.clips}"><path d="{d}"/></clipPath><g clip-path="url(#c{self.clips})"><path d="{d}" fill="{dark or fill}"/>'
                        f'<path d="{d}" fill="{fill}" transform="translate({-k * .6:.1f} {-k:.1f})"/>{inside}</g>')
        return self

    def brush(self, d, w=5, color=INK, peak=.45):
        """One stroke that starts thin, swells and ends thin."""
        self.out.append(f'<path d="{stroke(d, w, peak)}" fill="{color}"/>')
        return self

    def add(self, name, x, y, size=1):
        """Another drawing, put on top of this one."""
        for mark in Part.made[name].out:
            self.out.append(f'<g transform="translate({x} {y}) scale({size})">{re.sub("(id=.|url.#)c", lambda m: m[1] + f"n{self.clips}c", mark)}</g>')
        self.clips += 1
        return self

    def svg(self):
        x, y, w, h = self.box
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {w} {h}" width="{w}" height="{h}">\n' + "\n".join(self.out) + "\n</svg>\n"


def stroke(d, w, peak=.45):
    points = flat(d)
    left, right = [], []
    for j, (x, y) in enumerate(points):
        a, b = points[max(0, j - 1)], points[min(len(points) - 1, j + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        size = math.hypot(dx, dy) or 1
        t = j / (len(points) - 1)
        half = w / 2 * (.16 + .84 * math.sin(math.pi / 2 * (t / peak if t < peak else (1 - t) / (1 - peak))))
        left.append((x - dy / size * half, y + dx / size * half))
        right.append((x + dy / size * half, y - dx / size * half))
    return path(left + right[::-1])


def line(d, w, color):
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{w}"/>'
