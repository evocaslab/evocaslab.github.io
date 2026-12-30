"""A small QR Code encoder for the build: byte mode, error correction L or M, versions 1 to 10 (ISO/IEC 18004).

Standard library only. `encode(text)` gives the module matrix (True = dark); `svg(matrix, label)` draws it as a
self-contained SVG (no script, no style, no outside reference), so a page shows the code without any script.
"""

from __future__ import annotations

from typing import NamedTuple

LEVELS = ("L", "M")
MAX_VERSION = 10
_FORMAT_BITS = {"L": 1, "M": 0}  # the two format-information bits of each level
# Per level and version 1..10: error correction codewords per block, and number of blocks (ISO 18004 table 9).
_ECC_PER_BLOCK = {"L": (7, 10, 15, 20, 26, 18, 20, 24, 30, 18), "M": (10, 16, 26, 18, 24, 16, 18, 22, 22, 26)}
_BLOCKS = {"L": (1, 1, 1, 1, 1, 2, 2, 2, 2, 4), "M": (1, 1, 1, 2, 2, 4, 4, 4, 5, 5)}

Matrix = list[list[bool]]


class Code(NamedTuple):
    version: int
    level: str
    mask: int
    modules: Matrix


def _raw_modules(version: int) -> int:
    """Modules that hold data or error correction bits: the symbol minus function patterns."""
    count = (16 * version + 128) * version + 64
    if version >= 2:
        aligns = version // 7 + 2
        count -= (25 * aligns - 10) * aligns - 55
        if version >= 7:
            count -= 36
    return count


def _data_codewords(version: int, level: str) -> int:
    index = version - 1
    return _raw_modules(version) // 8 - _ECC_PER_BLOCK[level][index] * _BLOCKS[level][index]


def _alignment_positions(version: int) -> list[int]:
    if version == 1:
        return []
    aligns = version // 7 + 2
    size = version * 4 + 17
    step = (version * 4 + aligns * 2 + 1) // (aligns * 2 - 2) * 2
    positions = [size - 7 - i * step for i in range(aligns - 1)]
    return [6, *reversed(positions)]


# Reed-Solomon over GF(256) with the QR polynomial 0x11D.
def _gf_multiply(x: int, y: int) -> int:
    product = 0
    for bit in range(7, -1, -1):
        product = (product << 1) ^ ((product >> 7) * 0x11D)
        product ^= ((y >> bit) & 1) * x
    return product


def _divisor(degree: int) -> list[int]:
    result = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for i in range(degree):
            result[i] = _gf_multiply(result[i], root)
            if i + 1 < degree:
                result[i] ^= result[i + 1]
        root = _gf_multiply(root, 2)
    return result


def _remainder(data: list[int], divisor: list[int]) -> list[int]:
    result = [0] * len(divisor)
    for byte in data:
        factor = byte ^ result.pop(0)
        result.append(0)
        for i, coefficient in enumerate(divisor):
            result[i] ^= _gf_multiply(coefficient, factor)
    return result


def _codewords(data: list[int], version: int, level: str) -> list[int]:
    """Split the data into blocks, add each block's error correction and interleave them."""
    index = version - 1
    blocks, ecc = _BLOCKS[level][index], _ECC_PER_BLOCK[level][index]
    short_blocks = blocks - _raw_modules(version) // 8 % blocks
    short_length = _raw_modules(version) // 8 // blocks
    divisor = _divisor(ecc)
    parts: list[list[int]] = []
    start = 0
    for number in range(blocks):
        length = short_length - ecc + (0 if number < short_blocks else 1)
        block = data[start : start + length]
        start += length
        parts.append([*block, *([0] if number < short_blocks else []), *_remainder(block, divisor)])
    out: list[int] = []
    for i in range(len(parts[0])):
        for number, block in enumerate(parts):
            # The padding slot of a short block is skipped.
            if i != short_length - ecc or number >= short_blocks:
                out.append(block[i])
    return out


def _bits(data: bytes, version: int, level: str) -> list[int]:
    """Mode, count, data, terminator and pad bytes as codewords."""
    capacity = _data_codewords(version, level) * 8
    bits = "0100" + format(len(data), "016b" if version >= 10 else "08b") + "".join(format(b, "08b") for b in data)
    bits += "0" * min(4, capacity - len(bits))
    bits += "0" * (-len(bits) % 8)
    words = [int(bits[i : i + 8], 2) for i in range(0, len(bits), 8)]
    pad = (0xEC, 0x11)
    while len(words) < capacity // 8:
        words.append(pad[(len(words) - len(bits) // 8) % 2])
    return words


def _bch(value: int, polynomial: int, check_bits: int) -> int:
    remainder = value << check_bits
    top = polynomial.bit_length() - 1
    for shift in range(remainder.bit_length() - 1, top - 1, -1):
        if remainder >> shift & 1:
            remainder ^= polynomial << (shift - top)
    return remainder


def format_bits(level: str, mask: int) -> int:
    """The 15 format-information bits: level and mask, BCH(15,5) and the fixed XOR mask."""
    data = _FORMAT_BITS[level] << 3 | mask
    return (data << 10 | _bch(data, 0x537, 10)) ^ 0x5412


def version_bits(version: int) -> int:
    """The 18 version-information bits (versions 7 and up): the version and BCH(18,6)."""
    return version << 12 | _bch(version, 0x1F25, 12)


class _Grid:
    def __init__(self, version: int) -> None:
        self.size = version * 4 + 17
        self.dark = [[False] * self.size for _ in range(self.size)]
        self.function = [[False] * self.size for _ in range(self.size)]

    def set(self, x: int, y: int, dark: bool) -> None:
        self.dark[y][x] = dark
        self.function[y][x] = True


def _finder(grid: _Grid, cx: int, cy: int) -> None:
    for dy in range(-4, 5):
        for dx in range(-4, 5):
            x, y = cx + dx, cy + dy
            if 0 <= x < grid.size and 0 <= y < grid.size:
                distance = max(abs(dx), abs(dy))
                grid.set(x, y, distance not in (2, 4))


def _alignment(grid: _Grid, cx: int, cy: int) -> None:
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            grid.set(cx + dx, cy + dy, max(abs(dx), abs(dy)) != 1)


def _draw_format(grid: _Grid, level: str, mask: int) -> None:
    bits = format_bits(level, mask)

    def bit(i: int) -> bool:
        return bool(bits >> i & 1)

    for i in range(6):
        grid.set(8, i, bit(i))
    grid.set(8, 7, bit(6))
    grid.set(8, 8, bit(7))
    grid.set(7, 8, bit(8))
    for i in range(9, 15):
        grid.set(14 - i, 8, bit(i))
    for i in range(8):
        grid.set(grid.size - 1 - i, 8, bit(i))
    for i in range(8, 15):
        grid.set(8, grid.size - 15 + i, bit(i))
    grid.set(8, grid.size - 8, True)  # the always-dark module


def _function_patterns(grid: _Grid, version: int) -> None:
    for i in range(grid.size):
        grid.set(6, i, i % 2 == 0)
        grid.set(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (grid.size - 4, 3), (3, grid.size - 4)):
        _finder(grid, cx, cy)
    positions = _alignment_positions(version)
    last = len(positions) - 1
    for i, cx in enumerate(positions):
        for j, cy in enumerate(positions):
            if not ((i == 0 and j == 0) or (i == 0 and j == last) or (i == last and j == 0)):
                _alignment(grid, cx, cy)
    _draw_format(grid, "L", 0)  # reserves the areas; the real bits are drawn after the mask is chosen
    if version >= 7:
        bits = version_bits(version)
        for i in range(18):
            dark = bool(bits >> i & 1)
            a, b = grid.size - 11 + i % 3, i // 3
            grid.set(a, b, dark)
            grid.set(b, a, dark)


def _place(grid: _Grid, words: list[int]) -> None:
    """Zigzag the codeword bits up and down the column pairs, skipping the vertical timing column."""
    total = len(words) * 8
    i = 0
    # Column pairs from the right; the pair that would straddle the timing column 6 moves one to the left.
    pairs = [right if right > 6 else right - 1 for right in range(grid.size - 1, 0, -2)]
    for right in pairs:
        for vertical in range(grid.size):
            for j in range(2):
                x = right - j
                upward = (right + 1) & 2 == 0
                y = grid.size - 1 - vertical if upward else vertical
                if not grid.function[y][x] and i < total:
                    grid.dark[y][x] = bool(words[i >> 3] >> (7 - (i & 7)) & 1)
                    i += 1


_MASKS = (
    lambda x, y: (x + y) % 2 == 0,
    lambda x, y: y % 2 == 0,
    lambda x, y: x % 3 == 0,
    lambda x, y: (x + y) % 3 == 0,
    lambda x, y: (x // 3 + y // 2) % 2 == 0,
    lambda x, y: x * y % 2 + x * y % 3 == 0,
    lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0,
)


def _apply_mask(grid: _Grid, mask: int) -> None:
    for y in range(grid.size):
        for x in range(grid.size):
            if not grid.function[y][x] and _MASKS[mask](x, y):
                grid.dark[y][x] = not grid.dark[y][x]


_PATTERN = (True, False, True, True, True, False, True)


def _line_penalty(line: list[bool]) -> int:
    penalty = 0
    run = 1
    for i in range(1, len(line)):
        if line[i] == line[i - 1]:
            run += 1
            continue
        penalty += run - 2 if run >= 5 else 0
        run = 1
    penalty += run - 2 if run >= 5 else 0
    padded = [False] * 4 + line + [False] * 4
    for i in range(len(padded) - 6):
        if tuple(padded[i : i + 7]) == _PATTERN and (not any(padded[i - 4 : i]) or not any(padded[i + 7 : i + 11])):
            penalty += 40
    return penalty


def penalty(modules: Matrix) -> int:
    """The four mask penalty rules of the standard: runs, 2x2 blocks, finder-like patterns, dark balance."""
    size = len(modules)
    total = sum(_line_penalty(row) for row in modules)
    total += sum(_line_penalty([modules[y][x] for y in range(size)]) for x in range(size))
    for y in range(size - 1):
        for x in range(size - 1):
            if modules[y][x] == modules[y][x + 1] == modules[y + 1][x] == modules[y + 1][x + 1]:
                total += 3
    dark = sum(sum(row) for row in modules)
    total += abs(dark * 20 - size * size * 10) // (size * size) * 10
    return total


def encode(text: str, level: str = "M", mask: int | None = None) -> Code:
    """The smallest version (1 to 10) that holds TEXT as UTF-8 bytes at LEVEL; the lowest-penalty mask unless given."""
    if level not in LEVELS:
        raise ValueError(f"error correction level {level!r} is not one of {LEVELS}")
    data = text.encode("utf-8")
    for version in range(1, MAX_VERSION + 1):
        # 4 mode bits, the count field and the data must fit.
        if 4 + (16 if version >= 10 else 8) + 8 * len(data) <= _data_codewords(version, level) * 8:
            break
    else:
        raise ValueError(f"{len(data)} bytes do not fit version {MAX_VERSION} at level {level}")
    words = _codewords(_bits(data, version, level), version, level)
    best: Code | None = None
    best_penalty = 0
    for candidate in range(8) if mask is None else (mask,):
        grid = _Grid(version)
        _function_patterns(grid, version)
        _place(grid, words)
        _apply_mask(grid, candidate)
        _draw_format(grid, level, candidate)
        score = penalty(grid.dark)
        if best is None or score < best_penalty:
            best, best_penalty = Code(version, level, candidate, grid.dark), score
    assert best is not None
    return best


def svg(modules: Matrix, label: str, quiet: int = 4) -> str:
    """The code as an SVG: a white plate (the quiet zone) and one path of dark runs; no script, style or reference."""
    size = len(modules)
    runs: list[str] = []
    for y, row in enumerate(modules):
        x = 0
        while x < size:
            if row[x]:
                start = x
                while x < size and row[x]:
                    x += 1
                runs.append(f"M{start + quiet} {y + quiet}h{x - start}v1h-{x - start}z")
            else:
                x += 1
    total = size + 2 * quiet
    safe = label.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total} {total}" width="{total * 4}" '
        f'height="{total * 4}" role="img" aria-label="{safe}" shape-rendering="crispEdges">'
        f'<rect width="{total}" height="{total}" fill="#fff"/><path d="{"".join(runs)}" fill="#000"/></svg>'
    )
