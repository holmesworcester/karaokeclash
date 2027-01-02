"""Minimal pure-Python QR Code (Model 2, Byte mode, ECC Level M) matrix generator.

Supports Versions 1 through 10 (up to 213 UTF-8 bytes at ECC Level M), which easily covers
local, LAN, and Tailscale HTTPS URLs with zero external dependencies.
"""

from __future__ import annotations

# (total_data_codewords, ec_codewords_per_block, group1_blocks, group1_data, group2_blocks, group2_data)
_VERSION_SPECS: dict[int, tuple[int, int, int, int, int, int]] = {
    1: (16, 10, 1, 16, 0, 0),
    2: (28, 16, 1, 28, 0, 0),
    3: (44, 26, 1, 44, 0, 0),
    4: (64, 18, 2, 32, 0, 0),
    5: (86, 24, 2, 43, 0, 0),
    6: (108, 16, 4, 27, 0, 0),
    7: (124, 18, 4, 31, 0, 0),
    8: (154, 22, 2, 38, 2, 39),
    9: (182, 22, 3, 36, 2, 37),
    10: (216, 26, 4, 43, 1, 44),
}

_ALIGNMENT_CENTERS: dict[int, list[int]] = {
    1: [],
    2: [6, 18],
    3: [6, 22],
    4: [6, 26],
    5: [6, 30],
    6: [6, 34],
    7: [6, 22, 38],
    8: [6, 24, 42],
    9: [6, 26, 46],
    10: [6, 28, 50],
}

# Precomputed GF(256) exp/log tables with primitive polynomial 0x11d.
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        root = _GF_EXP[i]
        nxt = [0] * (len(poly) + 1)
        for j, coef in enumerate(poly):
            nxt[j] ^= coef
            nxt[j + 1] ^= _gf_mul(coef, root)
        poly = nxt
    return poly


def _rs_remainder(data: list[int], ec_len: int) -> list[int]:
    gen = _rs_generator(ec_len)
    buf = data + [0] * ec_len
    for i in range(len(data)):
        factor = buf[i]
        if factor != 0:
            for j in range(1, len(gen)):
                buf[i + j] ^= _gf_mul(gen[j], factor)
    return buf[len(data):]


def _bch_format_info(mask: int) -> int:
    # ECC Level M = 0b00
    data = (0b00 << 3) | mask
    rem = data << 10
    for i in range(4, -1, -1):
        if rem & (1 << (i + 10)):
            rem ^= 0x537 << i
    return ((data << 10) | rem) ^ 0x5412


def _bch_version_info(version: int) -> int:
    rem = version << 12
    for i in range(5, -1, -1):
        if rem & (1 << (i + 12)):
            rem ^= 0x1F25 << i
    return (version << 12) | rem


def _choose_version(byte_len: int) -> int:
    for version in range(1, 11):
        total_data = _VERSION_SPECS[version][0]
        count_bits = 8 if version <= 9 else 16
        needed_bits = 4 + count_bits + byte_len * 8
        if needed_bits <= total_data * 8:
            return version
    raise ValueError(f"QR payload too long ({byte_len} bytes; max 213 at Version 10-M)")


def _encode_codewords(payload: bytes, version: int) -> list[int]:
    total_data, ec_len, g1_n, g1_d, g2_n, g2_d = _VERSION_SPECS[version]
    count_bits = 8 if version <= 9 else 16

    bits: list[int] = []

    def push(val: int, width: int) -> None:
        for i in range(width - 1, -1, -1):
            bits.append((val >> i) & 1)

    push(0b0100, 4)  # Byte mode
    push(len(payload), count_bits)
    for b in payload:
        push(b, 8)

    capacity = total_data * 8
    term = min(4, capacity - len(bits))
    bits.extend([0] * term)
    while len(bits) % 8 != 0:
        bits.append(0)

    data_bytes: list[int] = []
    for i in range(0, len(bits), 8):
        v = 0
        for j in range(8):
            v = (v << 1) | bits[i + j]
        data_bytes.append(v)

    pad_cycle = (0xEC, 0x11)
    idx = 0
    while len(data_bytes) < total_data:
        data_bytes.append(pad_cycle[idx % 2])
        idx += 1

    # Split into RS blocks
    blocks: list[list[int]] = []
    ec_blocks: list[list[int]] = []
    pos = 0
    for count, size in ((g1_n, g1_d), (g2_n, g2_d)):
        for _ in range(count):
            blk = data_bytes[pos:pos + size]
            pos += size
            blocks.append(blk)
            ec_blocks.append(_rs_remainder(blk, ec_len))

    # Interleave data then ECC codewords
    out: list[int] = []
    max_data = max(len(b) for b in blocks)
    for i in range(max_data):
        for blk in blocks:
            if i < len(blk):
                out.append(blk[i])
    for i in range(ec_len):
        for ec in ec_blocks:
            out.append(ec[i])
    return out


def _mask_bit(mask: int, r: int, c: int) -> bool:
    if mask == 0:
        return (r + c) % 2 == 0
    if mask == 1:
        return r % 2 == 0
    if mask == 2:
        return c % 3 == 0
    if mask == 3:
        return (r + c) % 3 == 0
    if mask == 4:
        return (r // 2 + c // 3) % 2 == 0
    if mask == 5:
        return ((r * c) % 2 + (r * c) % 3) == 0
    if mask == 6:
        return (((r * c) % 2 + (r * c) % 3) % 2) == 0
    return (((r + c) % 2 + (r * c) % 3) % 2) == 0


def _build_base(version: int) -> tuple[list[list[int]], list[list[bool]]]:
    size = 17 + 4 * version
    grid = [[0] * size for _ in range(size)]
    reserved = [[False] * size for _ in range(size)]

    def set_mod(r: int, c: int, val: int) -> None:
        if 0 <= r < size and 0 <= c < size:
            grid[r][c] = 1 if val else 0
            reserved[r][c] = True

    def finder(top: int, left: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if not (0 <= r < size and 0 <= c < size):
                    continue
                in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                on_border = dr in (0, 6) or dc in (0, 6)
                in_core = 2 <= dr <= 4 and 2 <= dc <= 4
                set_mod(r, c, 1 if (in_outer and (on_border or in_core)) else 0)

    finder(0, 0)
    finder(0, size - 7)
    finder(size - 7, 0)

    # Timing patterns
    for i in range(8, size - 8):
        val = 1 if i % 2 == 0 else 0
        if not reserved[6][i]:
            set_mod(6, i, val)
        if not reserved[i][6]:
            set_mod(i, 6, val)

    # Alignment patterns
    centers = _ALIGNMENT_CENTERS[version]
    for cr in centers:
        for cc in centers:
            if reserved[cr][cc]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    d = max(abs(dr), abs(dc))
                    set_mod(cr + dr, cc + dc, 1 if d in (0, 2) else 0)

    # Reserve format info areas & dark module
    for i in range(9):
        if i != 6:
            reserved[8][i] = True
            reserved[i][8] = True
    for i in range(8):
        reserved[8][size - 1 - i] = True
        reserved[size - 1 - i][8] = True
    set_mod(size - 8, 8, 1)

    # Version info for v >= 7
    if version >= 7:
        vinfo = _bch_version_info(version)
        for i in range(18):
            bit = (vinfo >> i) & 1
            a = size - 11 + (i % 3)
            b = i // 3
            set_mod(b, a, bit)
            set_mod(a, b, bit)

    return grid, reserved


def _place_data(grid: list[list[int]], reserved: list[list[bool]], codewords: list[int]) -> None:
    size = len(grid)
    bits: list[int] = []
    for cw in codewords:
        for i in range(7, -1, -1):
            bits.append((cw >> i) & 1)

    bit_idx = 0
    col = size - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for c in (col, col - 1):
                if not reserved[r][c]:
                    grid[r][c] = bits[bit_idx] if bit_idx < len(bits) else 0
                    bit_idx += 1
        upward = not upward
        col -= 2


def _apply_format(grid: list[list[int]], mask: int) -> None:
    size = len(grid)
    bits = _bch_format_info(mask)
    for i in range(15):
        val = (bits >> i) & 1
        # Vertical copy (left) & horizontal copy (top)
        if i < 6:
            grid[i][8] = val
        elif i < 8:
            grid[i + 1][8] = val
        else:
            grid[size - 15 + i][8] = val

        if i < 8:
            grid[8][size - 1 - i] = val
        elif i < 9:
            grid[8][15 - i] = val
        else:
            grid[8][14 - i] = val


def _penalty(grid: list[list[int]]) -> int:
    size = len(grid)
    score = 0

    # Runs in rows and columns
    for r in range(size):
        run = 1
        for c in range(1, size):
            if grid[r][c] == grid[r][c - 1]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)

    for c in range(size):
        run = 1
        for r in range(1, size):
            if grid[r][c] == grid[r - 1][c]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)

    # 2x2 blocks
    for r in range(size - 1):
        for c in range(size - 1):
            v = grid[r][c]
            if v == grid[r][c + 1] == grid[r + 1][c] == grid[r + 1][c + 1]:
                score += 3

    # Dark balance
    dark = sum(sum(row) for row in grid)
    total = size * size
    pct = (dark * 100) // total
    score += (abs(pct - 50) // 5) * 10
    return score


def encode_qr(text: str) -> list[list[bool]]:
    """Encode ``text`` into a square boolean QR matrix (True = dark module, no quiet zone)."""
    payload = text.encode("utf-8")
    version = _choose_version(len(payload))
    codewords = _encode_codewords(payload, version)
    base, reserved = _build_base(version)
    _place_data(base, reserved, codewords)
    size = len(base)

    best_grid: list[list[int]] | None = None
    best_score = 1 << 30
    for mask in range(8):
        cand = [row[:] for row in base]
        for r in range(size):
            for c in range(size):
                if not reserved[r][c] and _mask_bit(mask, r, c):
                    cand[r][c] ^= 1
        _apply_format(cand, mask)
        sc = _penalty(cand)
        if sc < best_score:
            best_score = sc
            best_grid = cand

    assert best_grid is not None
    return [[bool(cell) for cell in row] for row in best_grid]
