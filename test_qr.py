"""The QR encoder (qr.py): structure of the symbol, format and version bits, capacity, and known vectors."""

from __future__ import annotations

import unittest
import xml.etree.ElementTree as ET

import build
import qr

# Reference matrices computed offline with `uvx segno` (error level, byte mode, mask as noted); segno is never run here.
# Both strings fill their version exactly, so no pad codewords are involved: 17 bytes at L and 14 bytes at M, version 1.
REFERENCE = {
    ("0123456789abcdefg", "L", 2): (
        "#######.......#######", "#.....#.#####.#.....#", "#.###.#....##.#.###.#", "#.###.#.#####.#.###.#",
        "#.###.#.......#.###.#", "#.....#.#.###.#.....#", "#######.#.#.#.#######", ".........#..#........",
        "#####.####.###.#.#.#.", ".###...#.#...#..#.###", "..########.#####.##..", ".#..#...####...##.#..",
        "..###.##..#.###..#...", "........##....#.#.###", "#######.##.##..#.....", "#.....#...#.......##.",
        "#.###.#.#.#.###..#...", "#.###.#.###...#.#.##.", "#.###.#.######.#.#...", "#.....#.##.###.#..#..",
        "#######.#.#.#.#..#.#.",
    ),
    ("0123456789abcd", "M", 2): (
        "#######..##.#.#######", "#.....#..##.#.#.....#", "#.###.#.#.##..#.###.#", "#.###.#.#####.#.###.#",
        "#.###.#.###.#.#.###.#", "#.....#.#.#.#.#.....#", "#######.#.#.#.#######", "........#.#.#........",
        "#.#####....##.#####..", "#.#.##..###..#..#.###", "#.##.##.#.######.##..", "####.#..#.##...##.#..",
        "###.####.#..###..#...", "........###...#.#.###", "#######..#.##..#.....", "#.....#.#.........#.#",
        "#.###.#.#...###..#.##", "#.###.#.#.#...#.#.#..", "#.###.#.#.####.#.#...", "#.....#....###.#..#..",
        "#######.###.#.#..#.#.",
    ),
}


def picture(modules: qr.Matrix) -> tuple[str, ...]:
    return tuple("".join("#" if dark else "." for dark in row) for row in modules)


class QrTest(unittest.TestCase):
    def test_known_vectors_match_the_reference_symbols(self) -> None:
        for (text, level, mask), rows in REFERENCE.items():
            code = qr.encode(text, level, mask=mask)
            self.assertEqual((code.version, code.level, code.mask), (1, level, mask))
            self.assertEqual(picture(code.modules), rows, f"{text!r} at level {level}")

    def test_finder_timing_and_dark_module(self) -> None:
        for text, level in (("a", "L"), ("https://docs.evocaslab.com/projects/tierline/", "M"), ("x" * 150, "L")):
            modules = qr.encode(text, level).modules
            size = len(modules)
            finder = ("#######", "#.....#", "#.###.#", "#.###.#", "#.###.#", "#.....#", "#######")
            for left, top in ((0, 0), (size - 7, 0), (0, size - 7)):
                square = tuple("".join("#" if modules[top + y][left + x] else "." for x in range(7)) for y in range(7))
                self.assertEqual(square, finder)
            # The separators around the finder patterns are light.
            self.assertFalse(any(modules[7][x] for x in range(8)))
            self.assertFalse(any(modules[y][7] for y in range(8)))
            self.assertTrue(all(modules[6][i] == (i % 2 == 0) for i in range(8, size - 8)))
            self.assertTrue(all(modules[i][6] == (i % 2 == 0) for i in range(8, size - 8)))
            self.assertTrue(modules[size - 8][8])

    def test_format_bits_are_read_back_from_both_copies(self) -> None:
        self.assertEqual(qr.format_bits("L", 0), 0b111011111000100)
        self.assertEqual(qr.format_bits("M", 0), 0b101010000010010)
        for level in qr.LEVELS:
            for mask in range(8):
                code = qr.encode("https://docs.evocaslab.com/", level, mask=mask)
                modules, size = code.modules, len(code.modules)
                bits = qr.format_bits(level, mask)
                first = [modules[i][8] for i in (0, 1, 2, 3, 4, 5, 7)] + [modules[8][8]] + [modules[8][7]]
                first += [modules[8][x] for x in (5, 4, 3, 2, 1, 0)]
                second = [modules[8][size - 1 - i] for i in range(8)] + [modules[size - 15 + i][8] for i in range(8, 15)]
                self.assertEqual(sum(int(v) << i for i, v in enumerate(first)), bits, (level, mask))
                self.assertEqual(sum(int(v) << i for i, v in enumerate(second)), bits, (level, mask))

    def test_version_bits_and_alignment_patterns(self) -> None:
        self.assertEqual(qr.version_bits(7), 0x07C94)
        self.assertEqual(qr.version_bits(10), 0x0A4D3)
        code = qr.encode("y" * 140, "L")
        self.assertEqual(code.version, 7)
        modules, size = code.modules, len(code.modules)
        bits = qr.version_bits(7)
        read = sum(int(modules[i // 3][size - 11 + i % 3]) << i for i in range(18))
        self.assertEqual(read, bits)
        # An alignment pattern at 22,22: dark centre, light ring, dark border.
        self.assertTrue(modules[22][22])
        self.assertFalse(modules[21][22])
        self.assertTrue(modules[20][22])

    def test_smallest_version_that_fits_and_the_limits(self) -> None:
        self.assertEqual(qr.encode("a" * 17, "L").version, 1)
        self.assertEqual(qr.encode("a" * 18, "L").version, 2)
        self.assertEqual(qr.encode("a" * 14, "M").version, 1)
        self.assertEqual(qr.encode("a" * 15, "M").version, 2)
        self.assertEqual(qr.encode("a" * 271, "L").version, 10)  # the capacity of version 10 at L
        self.assertEqual(qr.encode("a" * 213, "M").version, 10)
        self.assertEqual(len(qr.encode("a", "L").modules), 21)
        self.assertEqual(len(qr.encode("a" * 271, "L").modules), 57)
        with self.assertRaises(ValueError):
            qr.encode("a" * 272, "L")
        with self.assertRaises(ValueError):
            qr.encode("a", "H")

    def test_the_chosen_mask_has_the_lowest_penalty(self) -> None:
        # By hand, an all-light 21x21: 42 lines of one run (19 each), 400 blocks (3 each), no dark module (100).
        self.assertEqual(qr.penalty([[False] * 21 for _ in range(21)]), 42 * 19 + 400 * 3 + 100)
        text = "https://docs.evocaslab.com/projects/tierline/"
        best = qr.encode(text, "M")
        scores = [qr.penalty(qr.encode(text, "M", mask=m).modules) for m in range(8)]
        self.assertEqual(scores[best.mask], min(scores))

    def test_the_svg_has_no_script_style_or_reference_and_passes_the_site_check(self) -> None:
        text = qr.svg(qr.encode("https://docs.evocaslab.com/projects/a/").modules, 'QR "code" <a>')
        self.assertIsNone(build.svg_problem(text))
        root = ET.fromstring(text)
        self.assertEqual(root.get("viewBox"), "0 0 37 37")  # version 3 (29 modules) and a quiet zone of 4 on each side
        self.assertEqual(root.get("aria-label"), 'QR "code" <a>')
        for banned in ("<script", "<style", "style=", "href", "url(", "http://www.w3.org/1999/xlink"):
            self.assertNotIn(banned, text)


if __name__ == "__main__":
    unittest.main()
