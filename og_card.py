#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["resvg_py==0.5.0"]
# ///
"""Draw the site card (static/og-card.png, 1200x630), the picture a shared link shows, and commit the result.

Usage:
    just dev-og-card

The mark is static/favicon.svg, the bold version of the brand's mark; the colours are the light ones of style.css. The
words stay inside the central 1000x470, and the text uses this machine's DejaVu Sans (or another sans-serif). build.py
stays standard library only: it serves the committed file and checks its size.
"""

from __future__ import annotations

import base64
from pathlib import Path

import resvg_py

HERE = Path(__file__).resolve().parent
TARGET = HERE / "static" / "og-card.png"


def card() -> str:
    mark = base64.b64encode((HERE / "static" / "favicon.svg").read_bytes()).decode()
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630">
<rect width="1200" height="630" fill="#fbfbf8"/>
<image x="110" y="155" width="320" height="320" href="data:image/svg+xml;base64,{mark}"/>
<g font-family="DejaVu Sans, sans-serif">
<g font-size="88" font-weight="700">
<text x="480" y="245" fill="#1c1d1f">EvoCASLab</text>
<text x="480" y="350" fill="#0a6b4a">docs</text>
</g>
<g font-size="40" fill="#55595f">
<text x="480" y="430">Open-source projects</text>
<text x="480" y="485">docs.evocaslab.com</text>
</g>
</g>
</svg>"""


def main() -> None:
    TARGET.write_bytes(bytes(resvg_py.svg_to_bytes(svg_string=card())))
    print(f"og_card: {TARGET.relative_to(HERE)} {TARGET.stat().st_size} bytes")


if __name__ == "__main__":
    main()
