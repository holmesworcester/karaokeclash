"""How the horse stands, rears and gallops. The gallop is traced, joint by joint, from Eadweard Muybridge,
Animal Locomotion, plate 626 (1887, public domain). Units are the pixels of that trace; the ground is at 424."""
import numpy as np

GROUND = 424.
# Twelve frames of one stride. Trunk: rump x, croup y, withers y, chest x, poll, muzzle.
TRUNK = [[102, 228, 203, 357, 375, 152, 445, 206], [108, 227, 205, 355, 372, 158, 446, 213], [113, 223, 208, 352, 370, 163, 441, 217],
         [120, 222, 212, 347, 366, 166, 439, 221], [123, 224, 217, 344, 360, 168, 435, 223], [127, 225, 220, 342, 355, 170, 429, 227],
         [130, 227, 222, 345, 352, 172, 427, 229], [130, 229, 222, 349, 354, 172, 427, 229], [127, 232, 222, 352, 363, 173, 430, 230],
         [121, 236, 219, 354, 379, 175, 440, 238], [117, 239, 214, 360, 393, 175, 446, 244], [112, 236, 208, 363, 392, 165, 450, 232]]
# Hock or knee, fetlock, toe.
HIND_A = [[75, 338, 40, 380, 12, 384], [78, 328, 45, 372, 17, 370], [87, 313, 63, 360, 38, 367], [105, 318, 108, 366, 82, 377],
          [125, 328, 153, 366, 139, 390], [143, 341, 188, 383, 192, 402], [178, 352, 226, 386, 238, 402], [188, 364, 234, 404, 257, 419],
          [167, 370, 190, 409, 215, 424], [123, 370, 134, 409, 156, 424], [95, 366, 89, 405, 101, 422], [83, 353, 60, 396, 46, 417]]
HIND_B = [[86, 362, 83, 404, 101, 420], [76, 364, 58, 404, 63, 424], [94, 336, 62, 379, 34, 392], [101, 312, 76, 365, 49, 375],
          [103, 311, 106, 366, 80, 384], [116, 315, 144, 362, 129, 387], [140, 337, 184, 373, 184, 396], [166, 346, 216, 370, 226, 388],
          [186, 359, 248, 386, 265, 400], [204, 356, 254, 399, 276, 413], [178, 374, 201, 410, 228, 424], [130, 369, 145, 406, 166, 424]]
FORE_A = [[398, 320, 424, 352, 433, 375], [377, 345, 424, 377, 449, 387], [368, 361, 397, 405, 416, 424], [317, 374, 325, 406, 347, 422],
          [284, 371, 273, 408, 290, 424], [274, 366, 239, 404, 228, 424], [290, 384, 246, 404, 216, 401], [318, 379, 275, 385, 249, 375],
          [350, 360, 315, 377, 289, 363], [374, 341, 351, 366, 325, 368], [388, 321, 383, 364, 368, 379], [406, 321, 412, 374, 402, 392]]
FORE_B = [[318, 356, 328, 401, 350, 414], [290, 357, 288, 405, 309, 420], [262, 361, 244, 401, 255, 420], [264, 376, 217, 405, 206, 419],
          [285, 380, 245, 392, 216, 385], [317, 374, 274, 381, 250, 372], [350, 356, 321, 379, 298, 374], [371, 335, 361, 370, 337, 382],
          [382, 326, 387, 374, 379, 393], [380, 338, 409, 382, 418, 400], [370, 355, 414, 394, 438, 401], [351, 366, 380, 409, 396, 422]]
GALLOP = [np.array(a + b + c + d + e, float) for a, b, c, d, e in zip(TRUNK, HIND_A, HIND_B, FORE_A, FORE_B)]

# The rest are ours: at ease, head up, one foot in the air, sitting back, and in the air.
EASE = np.array([118, 226, 220, 352, 398, 196, 452, 262, 122, 357, 124, 402, 141, 423, 104, 355, 104, 401, 120, 423, 316, 364, 316, 404, 333, 423, 338, 363, 340, 404, 357, 423], float)
PROUD = np.array([118, 226, 212, 353, 374, 140, 440, 184, 122, 357, 124, 402, 141, 423, 104, 355, 104, 401, 120, 423, 316, 364, 316, 404, 333, 423, 338, 363, 340, 404, 357, 423], float)
PAW = np.array([118, 227, 212, 352, 380, 150, 442, 202, 122, 357, 124, 402, 141, 423, 104, 355, 104, 401, 120, 423, 368, 333, 376, 380, 366, 399, 336, 363, 338, 404, 355, 423], float)
REAR = np.array([136, 258, 172, 332, 336, 82, 404, 124, 118, 374, 138, 409, 158, 424, 98, 370, 114, 408, 134, 424, 368, 262, 346, 304, 322, 306, 352, 284, 318, 318, 296, 310], float)


def smooth(t):
    return t * t * (3 - 2 * t)


def around(frames, t):
    """A stride has no seam: Catmull-Rom through all twelve frames and back to the first."""
    n, u = int(np.floor(t)), t % 1
    a, b, c, d = (frames[(n + k) % len(frames)] for k in (-1, 0, 1, 2))
    return .5 * (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - d) * u * u + (3 * b - a - 3 * c + d) * u ** 3)


def poses():
    """64 frames, eight in a row: 24 of the gallop, 8 at ease, 16 that paw the ground, 16 from standing into the leap.
    Each is (joints, phase of mane and tail, how far the rider leans, how fast it all goes)."""
    out = [(around(GALLOP, k / 2), k / 24, 1., 1.) for k in range(24)]
    for k in range(8):
        breath = .5 - .5 * np.cos(np.pi * 2 * k / 8)
        out.append((EASE + (PROUD - EASE) * .16 * breath, k / 8, 0., 0.))
    for k in range(16):       # Slowly up, a moment there, and down hard.
        up = smooth(min(1, k / 6)) if k < 9 else max(0, 1 - ((k - 8) / 4) ** 2)
        out.append((PROUD + (PAW - PROUD) * up, k / 16, .15, .12))
    for k in range(16):       # Up by the seventh, a moment in the air, and down into the tenth frame of the stride.
        if k < 9:
            u = smooth(min(1, (k + .6) / 7))
            pose = PROUD + (REAR - PROUD) * u
        else:
            u = ((k - 8) / 8) ** 1.25
            pose = REAR + (GALLOP[10] - REAR) * u
        out.append((pose, k / 16, .15 + .053 * k, .12 + .055 * k))
    return out


def bend(a, c, first, second, side):
    """The joint between two points, for bones of these lengths."""
    d = c - a
    far = min(max(np.hypot(*d), 1e-3), (first + second) * .999)
    d = d / max(np.hypot(*d), 1e-3)
    x = (first ** 2 - second ** 2 + far ** 2) / (2 * far)
    return a + d * x + np.array([-d[1], d[0]]) * side * np.sqrt(max(first ** 2 - x ** 2, 0))


def joints(p):
    """Every point that the drawing needs, by name."""
    rump, croup, wither, chest = p[:4]
    j = dict(rump=rump, croup=croup, wither=wither, chest=chest, poll=p[4:6], muzzle=p[6:8])
    j["hip"] = np.array([rump + 44, croup + 36])
    j["shoulder"] = np.array([chest - 18, wither + 66])
    for n, name in enumerate(("hind_a", "hind_b", "fore_a", "fore_b")):
        low = p[8 + 6 * n:14 + 6 * n].reshape(3, 2)
        if name.startswith("hind"):
            top = j["hip"]
            j[name] = np.vstack([top, bend(top, low[0], 58, 66, -1), low])
        else:
            top = j["shoulder"]
            j[name] = np.vstack([top, bend(top, low[0], 40, 66, 1), low])
    j["seat"] = np.array([chest - 100, wither + 15])
    return j
