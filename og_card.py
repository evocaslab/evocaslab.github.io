#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["resvg_py==0.5.0"]
# ///
"""Draw the cards (1200x630 PNG) a shared link shows.

Usage:
    just dev-og-card                        the site card, static/og-card.png; commit the result
    uv run --script og_card.py --out DIR    one card per project: a JSON list of {name, title, line, mark} on stdin

build.py runs the second form for every build, so it stays standard library only. A card holds a mark (the project's
own, else static/favicon.svg), the name, one line about it and the address, large and dark on the light background of
style.css, inside the central 1000x470. The same input gives the same bytes: the text uses DejaVu Sans from its usual
Linux files and no other system font where they exist (else any sans-serif).
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import sys
from pathlib import Path

import resvg_py

HERE = Path(__file__).resolve().parent
TARGET = HERE / "static" / "og-card.png"
FAVICON = HERE / "static" / "favicon.svg"
FONTS = [Path("/usr/share/fonts/truetype/dejavu") / f"DejaVuSans{weight}.ttf" for weight in ("", "-Bold")]
WIDTH = 1000  # the text-safe width
# The code point ranges XML 1.0 allows; any other character is not allowed, even escaped.
_XML_RANGES = ((0x9, 0xA), (0xD, 0xD), (0x20, 0xD7FF), (0xE000, 0xFFFD), (0x10000, 0x10FFFF))


def xml(text: str) -> str:
    kept = "".join(c for c in text if any(low <= ord(c) <= high for low, high in _XML_RANGES))
    return html.escape(kept, quote=True)


def width(text: str, size: int) -> float:
    """A generous estimate of the text's width in DejaVu Sans Bold, so that a fitted line never runs over."""

    def em(char: str) -> float:
        if char in "ijl.,:;'|! ":
            return 0.39
        if char in "ftr-()/`":
            return 0.52
        if char in "mw":
            return 1.05
        if char in "MW@":
            return 1.12
        return 0.8 if char.isupper() else 0.72

    return sum(map(em, text)) * size


def wrap(text: str, size: int, room: float) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        if lines and width(f"{lines[-1]} {word}", size) <= room:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    return lines


def fit(text: str, sizes: range, room: float, most: int) -> tuple[int, list[str]]:
    """The largest size at which TEXT takes at most MOST lines of ROOM; at the smallest one it is cut with an ellipsis."""
    for size in sizes:
        lines = wrap(text, size, room)
        if len(lines) <= most and all(width(line, size) <= room for line in lines):
            return size, lines
    size = sizes[-1]
    lines = wrap(text, size, room)[:most]
    last = lines[-1]
    while last and width(f"{last} …", size) > room:
        last = last.rsplit(" ", 1)[0] if " " in last else last[:-1]
    lines[-1] = f"{last.rstrip(',;:.')} …"
    return size, lines


def card(title: str, line: str, address: str, mark: str = "") -> str:
    source = mark.encode() if mark else FAVICON.read_bytes()
    image = base64.b64encode(source).decode()
    name_size, name = fit(title, range(104, 55, -4), WIDTH - 240, 2)
    # Two large lines where they do, else three smaller ones, so the last one stays clear of the address.
    two = len(wrap(line, 48, WIDTH)) <= 2
    line_size, lines = fit(line, range(60, 47, -4), WIDTH, 2) if two else fit(line, range(48, 39, -4), WIDTH, 3)
    if width(address, 36) > WIDTH:
        address = address.split("/", 1)[0]
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630">',
        '<rect width="1200" height="630" fill="#fbfbf8"/>',
        '<rect width="1200" height="16" fill="#0a6b4a"/>',
        f'<image x="100" y="90" width="190" height="190" href="data:image/svg+xml;base64,{image}"/>',
        '<g font-family="DejaVu Sans, sans-serif" font-weight="700">',
    ]
    # The name is centred on the mark's height; the line starts under both.
    first = 185 + name_size * 0.36 - (len(name) - 1) * name_size * 0.6
    parts += [
        f'<text x="340" y="{first + i * name_size * 1.2:.0f}" font-size="{name_size}" fill="#1c1d1f">{xml(text)}</text>'
        for i, text in enumerate(name)
    ]
    parts += [
        f'<text x="100" y="{372 + i * line_size * 1.25:.0f}" font-size="{line_size}" fill="#1c1d1f">'
        f"{xml(text)}</text>"
        for i, text in enumerate(lines)
    ]
    address_size = next(size for size in range(40, 27, -2) if width(address, size) <= WIDTH)
    parts.append(f'<text x="100" y="564" font-size="{address_size}" fill="#0a6b4a">{xml(address)}</text>')
    parts.append("</g>\n</svg>")
    return "\n".join(parts)


def draw(svg: str) -> bytes:
    if all(font.is_file() for font in FONTS):
        return bytes(resvg_py.svg_to_bytes(svg_string=svg, skip_system_fonts=True, font_files=list(map(str, FONTS))))
    return bytes(resvg_py.svg_to_bytes(svg_string=svg))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, help="draw one card per project of the JSON list on stdin into this folder")
    out: Path | None = parser.parse_args().out
    if out is None:
        TARGET.write_bytes(draw(card("EvoCASLab docs", "Open-source projects", "docs.evocaslab.com")))
        print(f"og_card: {TARGET.relative_to(HERE)} {TARGET.stat().st_size} bytes")
        return
    out.mkdir(parents=True, exist_ok=True)
    jobs = json.load(sys.stdin)
    for job in jobs:
        address = f"docs.evocaslab.com/projects/{job['name']}/"
        (out / f"{job['name']}.png").write_bytes(draw(card(job["title"], job["line"], address, job["mark"])))
    print(f"og_card: {len(jobs)} project cards in {out}")


if __name__ == "__main__":
    main()
