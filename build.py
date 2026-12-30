#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Build the docs.evocaslab.com root site from the data collect.py wrote, then check it.

Usage:
    python3 build.py --data data.json [--out _site]   build into OUT and run the checks (CI: pages.yml)
    python3 build.py --check-only DIR                 only check an already built DIR

Standard library only, no network. The project cards are drawn by og_card.py, run with `uv run --script` (uv fetches its
one pinned package the first time).

Every project also gets a page under /projects/<name>/ with its release notes grouped by change type, and the releases
are Atom feeds: /releases.atom (all projects) and /projects/<name>/releases.atom. A link that leaves the site opens in a
new tab, and a project's mark is served square and plays once.

The pages were under /tools/<name>/: each old address redirects to the new one (meta refresh and rel=canonical) and its
releases.atom is still served as a copy, because a feed reader does not follow a meta refresh.

Every page gets the same meta Content-Security-Policy first in <head> (GitHub Pages cannot send headers); every
indexable page gets a rel=canonical on https://docs.evocaslab.com (the 404 page gets noindex and no canonical). Every page
ends with the Cloudflare Web Analytics beacon (BEACON); ANALYTICS_HOSTS is the whole list of outside hosts a page may
contact. The check fails on a page without them, on any <script> other than the beacon and, on the front and project
pages, /vendor/ui.js and /search.js, on a <style> element, a style= attribute or an event handler, on a resource (src=,
srcset=, <link href=) that is not served from this site, on an outside link that stays in the tab, and on a copied mark
(logos/*.svg) that could run script or load anything.

Every indexable page also gets a description of 100 to 200 characters, an author and Open Graph and X card tags. A project page has
its own card (og/<name>.png, with its name and tagline), the other pages the site card (static/og-card.png). The check
fails on a page without the tags, with a description outside that length, with an og:url that differs from its canonical,
with a missing or wrong-sized card, or on a project that shares its card. Share sends a project's own page, and each
release has a link of its own.

Both scripts are progressive enhancement: the page is complete without them, and their controls stay hidden. How the
cards are grouped, pinned and ordered is in site.toml.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import tomllib
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import cache
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import explainers
import qr

HERE = Path(__file__).resolve().parent
HOST = "https://docs.evocaslab.com"
LAB = "https://evocaslab.com"
BRAND = "EvoCASLab"
SCHEMA_HOST = "https://schemas.evocaslab.com"
SECURITY_CONTACT = "mailto:security@evocaslab.com"
SECURITY_POLICY = "https://github.com/evocaslab/.github/blob/main/SECURITY.md"
# The allowlist of outside hosts, all for visit counting with Cloudflare Web Analytics (no cookies): host -> why.
BEACON_HOST = "https://static.cloudflareinsights.com"
REPORT_HOST = "https://cloudflareinsights.com"
ANALYTICS_HOSTS = {BEACON_HOST: "serves the beacon script", REPORT_HOST: "takes the beacon's page view report"}
CSP = (
    f"default-src 'none'; script-src 'self' {BEACON_HOST}; style-src 'self'; img-src 'self'; "
    f"connect-src {REPORT_HOST}; base-uri 'none'; form-action 'none'; upgrade-insecure-requests"
)
# The front page's charts: <ui-chart> writes style attributes into the SVG it draws (no <style> element, no inline script).
CHART_CSP = CSP.replace("style-src 'self';", "style-src 'self'; style-src-attr 'unsafe-inline';")
# The snippet Cloudflare gives for docs.evocaslab.com, kept as given; its token is public. Last on every page.
BEACON = (
    f"<script type='module' src='{BEACON_HOST}/beacon.min.js' "
    """data-cf-beacon='{"token": "6fab30e4fcc347219387cbeffeac610c"}'></script>"""
)
# vendor/ is the framework-free static layer of evocaslab/ui (static/vendor/README.md): tokens, the copy button, cards,
# badges with tooltips, filter chips, charts and the layout shared by the docs sites.
STYLES = ("vendor/tokens.css", "vendor/ui.css", "vendor/parts.css", "vendor/chart.css", "vendor/layout.css", "style.css")
STATIC = (
    *STYLES,
    "vendor/ui.js",
    "vendor/parts.js",
    "vendor/chart.js",
    "search.js",
    "mark-default.svg",
    "favicon.svg",
    "favicon.ico",
    "og-card.png",
)
# The picture a shared link shows (og_card.py draws it): the site card, and one per project under CARDS.
CARD = "og-card.png"
CARDS = "og"
CARD_SIZE = (1200, 630)
CARD_LIMIT = 1_000_000  # bytes
CARD_ALT = f"The {BRAND} mark, three crossed orbits around a sun, with the words {BRAND} docs"
# A preview below the lower bound is refused (LinkedIn Post Inspector asks for it); a longer one is cut off.
DESCRIPTION_LENGTH = (100, 200)
SOCIAL_TAGS = (
    "author",
    "og:title",
    "og:type",
    "og:url",
    "og:description",
    "og:site_name",
    "og:image",
    "og:image:width",
    "og:image:height",
    "og:image:type",
    "og:image:alt",
    "twitter:card",
    "twitter:title",
    "twitter:description",
    "twitter:image",
    "twitter:image:alt",
)
# The only scripts a page may load, and only the front and project pages (charts: the front page only).
SCRIPT = (
    '<script src="/vendor/ui.js" defer></script>\n<script src="/vendor/parts.js" defer></script>\n'
    '<script src="/search.js" defer></script>'
)
CHART_SCRIPT = '<script src="/vendor/chart.js" defer></script>'
# A chart's data (<ui-chart>): the browser does not run it, so it needs no script-src source; "<" is escaped inside it.
CHART_DATA = re.compile(r'<script type="application/json">[^<]*</script>')
SORTS = (
    ("curated", "Curated"),
    ("name", "Name"),
    ("released", "Latest release"),
    ("active", "Recent activity"),
    ("stars", "Stars"),
    ("downloads", "Downloads"),
)

# Line icons for tags, drawn on a 16 x 16 grid; a tag without one gets "tag".
ICONS = {
    "app": "M2 2.5h12v11H2zM2 5.5h12M4 4h.01M6 4h.01",
    "action": "M9 1.5L3.5 9H8l-1 5.5L12.500 7H8z",
    "tag": "M2 2h5.5L14 8.5 8.5 14 2 7.5zM5 5h.01",
    "cli": "M2 3h12v10H2zM4.5 6l2 2-2 2M8.5 10.5h3",
    "security": "M8 1.5l5.5 2v4c0 3.500-2.500 5.8-5.500 7-3-1.200-5.500-3.500-5.500-7v-4zM5.5 8l2 2 3-3.5",
    "docs": "M3 1.5h6.500L13 5v9.500H3zM9 2v3.5h3.5M5.5 8.5h5M5.5 11h5",
    "code": "M5.5 4L2 8l3.5 4M10.5 4L14 8l-3.5 4",
}
ICON_OF = {
    "cli": "cli",
    "tool": "cli",
    "app": "app",
    "desktop-app": "app",
    "action": "action",
    "library": "docs",
    "security": "security",
    "sanitizer": "security",
    "authentication": "security",
    "documentation": "docs",
    "static-site": "docs",
    "rust": "code",
    "python": "code",
    "typescript": "code",
    "vue": "code",
    "html": "code",
}

# Header, badge and button icons: Material Design Icons 7.4.47 (Apache-2.0), the set evocaslab/ui's components draw from; 24 x 24, filled.
MDI = {
    "release": (
        "M21.41 11.58L12.41 2.58A2 2 0 0 0 11 2H4A2 2 0 0 0 2 4V11A2 2 0 0 0 2.59 12.42L11.59 21.42A2 2 0 0 0"
        " 13 22A2 2 0 0 0 14.41 21.41L21.41 14.41A2 2 0 0 0 22 13A2 2 0 0 0 21.41 11.58M13 20L4 11V4H11L20 13"
        "M6.5 5A1.5 1.5 0 1 1 5 6.5A1.5 1.5 0 0 1 6.5 5Z"
    ),
    "copy": (
        "M19,21H8V7H19M19,5H8A2,2 0 0,0 6,7V21A2,2 0 0,0 8,23H19A2,2 0 0,0 21,21V7A2,2 0 0,0 19,5M16,1H4A2,2 0 0,"
        "0 2,3V17H4V3H16V1Z"
    ),
    "link": (
        "M10.59,13.41C11,13.8 11,14.44 10.59,14.83C10.2,15.22 9.56,15.22 9.17,14.83C7.22,12.88 7.22,9.71 9.17,7.76"
        "V7.76L12.71,4.22C14.66,2.27 17.83,2.27 19.78,4.22C21.73,6.17 21.73,9.34 19.78,11.29L18.29,12.78C18.3,11.96 "
        "18.17,11.14 17.89,10.36L18.36,9.88C19.54,8.71 19.54,6.81 18.36,5.64C17.19,4.46 15.29,4.46 14.12,5.64L10.59"
        ",9.17C9.41,10.34 9.41,12.24 10.59,13.41M13.41,9.17C13.8,8.78 14.44,8.78 14.83,9.17C16.78,11.12 16.78,14.29 "
        "14.83,16.24V16.24L11.29,19.78C9.34,21.73 6.17,21.73 4.22,19.78C2.27,17.83 2.27,14.66 4.22,12.71L5.71,11.22"
        "C5.7,12.04 5.83,12.86 6.11,13.65L5.64,14.12C4.46,15.29 4.46,17.19 5.64,18.36C6.81,19.54 8.71,19.54 9.88,18"
        ".36L13.41,14.83C14.59,13.66 14.59,11.76 13.41,10.59C13,10.2 13,9.56 13.41,9.17Z"
    ),
    "share": (
        "M18,16.08C17.24,16.08 16.56,16.38 16.04,16.85L8.91,12.7C8.96,12.47 9,12.24 9,12C9,11.76 8.96,11.53 8.91,"
        "11.3L15.96,7.19C16.5,7.69 17.21,8 18,8A3,3 0 0,0 21,5A3,3 0 0,0 18,2A3,3 0 0,0 15,5C15,5.24 15.04,5.47 "
        "15.09,5.7L8.04,9.81C7.5,9.31 6.79,9 6,9A3,3 0 0,0 3,12A3,3 0 0,0 6,15C6.79,15 7.5,14.69 8.04,14.19L15.1"
        "6,18.35C15.11,18.56 15.08,18.78 15.08,19C15.08,20.61 16.39,21.92 18,21.92C19.61,21.92 20.92,20.61 20.92,"
        "19A2.92,2.92 0 0,0 18,16.08Z"
    ),
    "docs": (
        "M19 1L14 6V17L19 12.5V1M21 5V18.5C19.9 18.15 18.7 18 17.5 18C15.8 18 13.35 18.65 12 19.5V6C10.55 4.9"
        " 8.45 4.5 6.5 4.5C4.55 4.5 2.45 4.9 1 6V20.65C1 20.9 1.25 21.15 1.5 21.15C1.6 21.15 1.65 21.1 1.75 2"
        "1.1C3.1 20.45 5.05 20 6.5 20C8.45 20 10.55 20.4 12 21.5C13.35 20.65 15.8 20 17.5 20C19.15 20 20.85 2"
        "0.3 22.25 21.05C22.35 21.1 22.4 21.1 22.5 21.1C22.75 21.1 23 20.85 23 20.6V6C22.4 5.55 21.75 5.25 21"
        " 5M10 18.41C8.75 18.09 7.5 18 6.5 18C5.44 18 4.18 18.19 3 18.5V7.13C3.91 6.73 5.14 6.5 6.5 6.5C7.86 "
        "6.5 9.09 6.73 10 7.13V18.41Z"
    ),
    "readme": (
        "M5,3C3.89,3 3,3.89 3,5V19C3,20.11 3.89,21 5,21H19C20.11,21 21,20.11 21,19V5C21,3.89 20.11,3 19,3H5M5"
        ",5H19V19H5V5M7,7V9H17V7H7M7,11V13H17V11H7M7,15V17H14V15H7Z"
    ),
    "passing": (
        "M12 2C6.5 2 2 6.5 2 12S6.5 22 12 22 22 17.5 22 12 17.5 2 12 2M12 20C7.59 20 4 16.41 4 12S7.59 4 12 4"
        " 20 7.59 20 12 16.41 20 12 20M16.59 7.58L10 14.17L7.41 11.59L6 13L10 17L18 9L16.59 7.58Z"
    ),
    "failing": (
        "M12,20C7.59,20 4,16.41 4,12C4,7.59 7.59,4 12,4C16.41,4 20,7.59 20,12C20,16.41 16.41,20 12,20M12,2C6."
        "47,2 2,6.47 2,12C2,17.53 6.47,22 12,22C17.53,22 22,17.53 22,12C22,6.47 17.53,2 12,2M14.59,8L12,10.59"
        "L9.41,8L8,9.41L10.59,12L8,14.59L9.41,16L12,13.41L14.59,16L16,14.59L13.41,12L16,9.41L14.59,8Z"
    ),
    "star": (
        "M12,15.39L8.24,17.66L9.23,13.38L5.91,10.5L10.29,10.13L12,6.09L13.71,10.13L18.09,10.5L14.77,13.38L15."
        "76,17.66M22,9.24L14.81,8.63L12,2L9.19,8.63L2,9.24L7.45,13.97L5.82,21L12,17.27L18.18,21L16.54,13.97L2"
        "2,9.24Z"
    ),
    "licence": (
        "M12,3C10.73,3 9.6,3.8 9.18,5H3V7H4.95L2,14C1.53,16 3,17 5.5,17C8,17 9.56,16 9,14L6.05,7H9.17C9.5,7.8"
        "5 10.15,8.5 11,8.83V20H2V22H22V20H13V8.82C13.85,8.5 14.5,7.85 14.82,7H17.95L15,14C14.53,16 16,17 18."
        "5,17C21,17 22.56,16 22,14L19.05,7H21V5H14.83C14.4,3.8 13.27,3 12,3M12,5A1,1 0 0,1 13,6A1,1 0 0,1 12,"
        "7A1,1 0 0,1 11,6A1,1 0 0,1 12,5M5.5,10.25L7,14H4L5.5,10.25M18.5,10.25L20,14H17L18.5,10.25Z"
    ),
    "close": (
        "M19,6.41L17.59,5L12,10.59L6.41,5L5,6.41L10.59,12L5,17.59L6.41,19L12,13.41L17.59,19L19,17.59L13.41,12L19,6.41Z"
    ),
    "download": (
        "M5,20H19V18H5M19,9H15V3H9V9H5L12,16L19,9Z"
    ),
    "brand": (
        "M12,22A10,10 0 0,1 2,12A10,10 0 0,1 12,2C17.5,2 22,6 22,11A6,6 0 0,1 16,17H14.2C13.9,17 13.7,17.2 13"
        ".7,17.5C13.7,17.6 13.8,17.7 13.8,17.8C14.2,18.3 14.4,18.9 14.4,19.5C14.5,20.9 13.4,22 12,22M12,4A8,8"
        " 0 0,0 4,12A8,8 0 0,0 12,20C12.3,20 12.5,19.8 12.5,19.5C12.5,19.3 12.4,19.2 12.4,19.1C12,18.6 11.8,1"
        "8.1 11.8,17.5C11.8,16.1 12.9,15 14.3,15H16A4,4 0 0,0 20,11C20,7.1 16.4,4 12,4M6.5,10C7.3,10 8,10.7 8"
        ",11.5C8,12.3 7.3,13 6.5,13C5.7,13 5,12.3 5,11.5C5,10.7 5.7,10 6.5,10M9.5,6C10.3,6 11,6.7 11,7.5C11,8"
        ".3 10.3,9 9.5,9C8.7,9 8,8.3 8,7.5C8,6.7 8.7,6 9.5,6M14.5,6C15.3,6 16,6.7 16,7.5C16,8.3 15.3,9 14.5,9"
        "C13.7,9 13,8.3 13,7.5C13,6.7 13.7,6 14.5,6M17.5,10C18.3,10 19,10.7 19,11.5C19,12.3 18.3,13 17.5,13C1"
        "6.7,13 16,12.3 16,11.5C16,10.7 16.7,10 17.5,10Z"
    ),
    "schema": (
        "M5,3H7V5H5V10A2,2 0 0,1 3,12A2,2 0 0,1 5,14V19H7V21H5C3.93,20.73 3,20.1 3,19V15A2,2 0 0,0 1,13H0V11H"
        "1A2,2 0 0,0 3,9V5A2,2 0 0,1 5,3M19,3A2,2 0 0,1 21,5V9A2,2 0 0,0 23,11H24V13H23A2,2 0 0,0 21,15V19A2,"
        "2 0 0,1 19,21H17V19H19V14A2,2 0 0,1 21,12A2,2 0 0,1 19,10V5H17V3H19M12,15A1,1 0 0,1 13,16A1,1 0 0,1 "
        "12,17A1,1 0 0,1 11,16A1,1 0 0,1 12,15M8,15A1,1 0 0,1 9,16A1,1 0 0,1 8,17A1,1 0 0,1 7,16A1,1 0 0,1 8,"
        "15M16,15A1,1 0 0,1 17,16A1,1 0 0,1 16,17A1,1 0 0,1 15,16A1,1 0 0,1 16,15Z"
    ),
    "install": (
        "M8 17V15H16V17H8M16 10L12 14L8 10H10.5V7H13.5V10H16M5 3H19C20.11 3 21 3.9 21 5V19C21 20.11 20.11 21 "
        "19 21H5C3.9 21 3 20.11 3 19V5C3 3.9 3.9 3 5 3M5 5V19H19V5H5Z"
    ),
    "tools": (
        "M20 8H17V6C17 4.9 16.1 4 15 4H9C7.9 4 7 4.9 7 6V8H4C2.9 8 2 8.9 2 10V20H22V10C22 8.9 21.1 8 20 8M9 6H15V"
        "8H9V6M20 18H4V15H6V16H8V15H16V16H18V15H20V18M18 13V12H16V13H8V12H6V13H4V10H20V13H18Z"
    ),
    "schemas": (
        "M5,3H7V5H5V10A2,2 0 0,1 3,12A2,2 0 0,1 5,14V19H7V21H5C3.93,20.73 3,20.1 3,19V15A2,2 0 0,0 1,13H0V11H1A2,"
        "2 0 0,0 3,9V5A2,2 0 0,1 5,3M19,3A2,2 0 0,1 21,5V9A2,2 0 0,0 23,11H24V13H23A2,2 0 0,0 21,15V19A2,2 0 0,1 "
        "19,21H17V19H19V14A2,2 0 0,1 21,12A2,2 0 0,1 19,10V5H17V3H19M12,15A1,1 0 0,1 13,16A1,1 0 0,1 12,17A1,1 0 "
        "0,1 11,16A1,1 0 0,1 12,15M8,15A1,1 0 0,1 9,16A1,1 0 0,1 8,17A1,1 0 0,1 7,16A1,1 0 0,1 8,15M16,15A1,1 0 0"
        ",1 17,16A1,1 0 0,1 16,17A1,1 0 0,1 15,16A1,1 0 0,1 16,15Z"
    ),
    "github": (
        "M12,2A10,10 0 0,0 2,12C2,16.42 4.87,20.17 8.84,21.5C9.34,21.58 9.5,21.27 9.5,21C9.5,20.77 9.5,20.14 9.5,"
        "19.31C6.73,19.91 6.14,17.97 6.14,17.97C5.68,16.81 5.03,16.5 5.03,16.5C4.12,15.88 5.1,15.9 5.1,15.9C6.1,1"
        "5.97 6.63,16.93 6.63,16.93C7.5,18.45 8.97,18 9.54,17.76C9.63,17.11 9.89,16.67 10.17,16.42C7.95,16.17 5.6"
        "2,15.31 5.62,11.5C5.62,10.39 6,9.5 6.65,8.79C6.55,8.54 6.2,7.5 6.75,6.15C6.75,6.15 7.59,5.88 9.5,7.17C10"
        ".29,6.95 11.15,6.84 12,6.84C12.85,6.84 13.71,6.95 14.5,7.17C16.41,5.88 17.25,6.15 17.25,6.15C17.8,7.5 17"
        ".45,8.54 17.35,8.79C18,9.5 18.38,10.39 18.38,11.5C18.38,15.32 16.04,16.16 13.81,16.41C14.17,16.72 14.5,1"
        "7.33 14.5,18.26C14.5,19.6 14.5,20.68 14.5,21C14.5,21.27 14.66,21.59 15.17,21.5C19.14,20.16 22,16.42 22,1"
        "2A10,10 0 0,0 12,2Z"
    ),
    "feed": (
        "M6.18,15.64A2.18,2.18 0 0,1 8.36,17.82C8.36,19 7.38,20 6.18,20C5,20 4,19 4,17.82A2.18,2.18 0 0,1 6.18,15."
        "64M4,4.44A15.56,15.56 0 0,1 19.56,20H16.73A12.73,12.73 0 0,0 4,7.27V4.44M4,10.1A9.9,9.9 0 0,1 13.9,20H11"
        ".07A7.07,7.07 0 0,0 4,12.93V10.1Z"
    ),
    "site": (
        "M16.36,14C16.44,13.34 16.5,12.68 16.5,12C16.5,11.32 16.44,10.66 16.36,10H19.74C19.9,10.64 20,11.31 20,12"
        "C20,12.69 19.9,13.36 19.74,14M14.59,19.56C15.19,18.45 15.65,17.25 15.97,16H18.92C17.96,17.65 16.43,18.93"
        " 14.59,19.56M14.34,14H9.66C9.56,13.34 9.5,12.68 9.5,12C9.5,11.32 9.56,10.65 9.66,10H14.34C14.43,10.65 14"
        ".5,11.32 14.5,12C14.5,12.68 14.43,13.34 14.34,14M12,19.96C11.17,18.76 10.5,17.43 10.09,16H13.91C13.5,17."
        "43 12.83,18.76 12,19.96M8,8H5.08C6.03,6.34 7.57,5.06 9.4,4.44C8.8,5.55 8.35,6.75 8,8M5.08,16H8C8.35,17.2"
        "5 8.8,18.45 9.4,19.56C7.57,18.93 6.03,17.65 5.08,16M4.26,14C4.1,13.36 4,12.69 4,12C4,11.31 4.1,10.64 4.2"
        "6,10H7.64C7.56,10.66 7.5,11.32 7.5,12C7.5,12.68 7.56,13.34 7.64,14M12,4.03C12.83,5.23 13.5,6.57 13.91,8H"
        "10.09C10.5,6.57 11.17,5.23 12,4.03M18.92,8H15.97C15.65,6.75 15.19,5.55 14.59,4.44C16.43,5.07 17.96,6.34 "
        "18.92,8M12,2C6.47,2 2,6.5 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0 12,2Z"
    ),
}


@dataclass(frozen=True)
class Page:
    path: str  # URL path, e.g. "/" or "/schemas/"
    file: str  # file under OUT
    title: str
    description: str
    body: str
    nav: str | None = None  # which nav entry is current
    index: bool = True  # false: noindex, no canonical, not in the sitemap
    script: bool = False  # true: loads the scripts in SCRIPT
    feeds: tuple[tuple[str, str], ...] = ()  # (URL path, title) of the Atom feeds it names
    image: str = ""  # the card's URL; empty: the site card
    image_alt: str = CARD_ALT


# Characters XML 1.0 does not allow, even escaped.
_NOT_XML = re.compile(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")
FEED_ENTRIES = 50
ALL_FEED = ("/releases.atom", f"{BRAND} releases")


def esc(text: object) -> str:
    return html.escape(str(text), quote=True)


def free(text: object) -> str:
    """Escape free text from GitHub; "=" too, so a quoted "onload=..." does not read as an event handler."""
    return esc(text).replace("=", "&#61;")


def day(stamp: str) -> str:
    return f'<time datetime="{esc(stamp)}">{esc(stamp[:10])}</time>'


def mdi(key: str) -> str:
    return f'<svg class="mdi" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="{MDI[key]}"/></svg>'


_CODE = re.compile(r"(`[^`]+`)")


def markdown(text: object) -> str:
    """A small safe subset for short texts: `code`, **bold** and *italic*. Everything is escaped first."""
    parts = _CODE.split(free(text))
    for i, part in enumerate(parts):
        if i % 2:
            parts[i] = f"<code>{part[1:-1]}</code>"
        else:
            part = re.sub(r"\*\*(\S(?:[^*]*\S)?)\*\*", r"<strong>\1</strong>", part)
            parts[i] = re.sub(r"(?<![\w*])\*(\S(?:[^*]*\S)?)\*(?![\w*])", r"<em>\1</em>", part)
    return "".join(parts)


def plain(text: object) -> str:
    """The same text without the markers, for the search index, llms.txt and tools.json."""
    return html.unescape(re.sub(r"<[^>]+>", "", markdown(text)))


def https(url: object) -> str | None:
    """An https URL from the data, else None (a value that is not one never reaches an href)."""
    return url if isinstance(url, str) and url.startswith("https://") and '"' not in url else None


_LINK = re.compile(r'<a (?P<attrs>[^>]*?href="(?P<url>https?://[^"]*)"[^>]*)>(?P<text>.*?)</a>', re.DOTALL)
NEW_TAB = ' target="_blank" rel="noopener noreferrer"'
NEW_TAB_NOTE = " (opens in a new tab)"


def outside(url: str) -> bool:
    return url != HOST and not url.startswith(f"{HOST}/")


def new_tabs(document: str) -> str:
    """Every link that leaves this site opens in a new tab and says so: an arrow (style.css) and a spoken note."""

    def one(found: re.Match[str]) -> str:
        if not outside(found["url"]):
            return found[0]
        attrs, text = found["attrs"], found["text"]
        if 'aria-label="' in attrs:
            attrs = re.sub(r'(aria-label="[^"]*)"', rf'\1{NEW_TAB_NOTE}"', attrs)
        else:
            text += f'<span class="sr-only">{NEW_TAB_NOTE}</span>'
        attrs = attrs.replace('class="', 'class="ext ', 1) if 'class="' in attrs else f'class="ext" {attrs}'
        return f"<a {attrs}{NEW_TAB}>{text}</a>"

    return _LINK.sub(one, document)


def card_url(path: str, file: Path) -> str:
    """A card's address. It carries a hash of the file: platforms keep a preview by URL, so a new card needs a new one."""
    return f"{HOST}/{path}?v={sha256(file.read_bytes()).hexdigest()[:8]}"


@cache
def site_card_url() -> str:
    return card_url(CARD, HERE / "static" / CARD)


def social_meta(page: Page) -> str:
    """Open Graph and X card tags of an indexable page (HQ web-metadata-and-link-previews)."""
    width, height = CARD_SIZE
    image = esc(page.image or site_card_url())
    tags = (
        # LinkedIn Post Inspector reports "No author found" without it; the organisation is the author.
        ("name", "author", BRAND),
        ("property", "og:title", free(page.title)),
        ("property", "og:type", "website"),
        ("property", "og:url", esc(HOST + page.path)),
        ("property", "og:description", free(page.description)),
        ("property", "og:site_name", f"{BRAND} docs"),
        ("property", "og:locale", "en_US"),
        ("property", "og:image", image),
        ("property", "og:image:width", width),
        ("property", "og:image:height", height),
        ("property", "og:image:type", "image/png"),
        ("property", "og:image:alt", free(page.image_alt)),
        ("name", "twitter:card", "summary_large_image"),
        ("name", "twitter:title", free(page.title)),
        ("name", "twitter:description", free(page.description)),
        ("name", "twitter:image", image),
        ("name", "twitter:image:alt", free(page.image_alt)),
    )
    return "".join(f'\n<meta {kind}="{key}" content="{value}">' for kind, key, value in tags)


def layout(page: Page) -> str:
    def nav_link(key: str, href: str, label: str) -> str:
        current = ' aria-current="page"' if page.nav == key else ""
        return f'<li><a href="{href}"{current}>{mdi(key)}{label}</a></li>'

    head_meta = (
        f'<link rel="canonical" href="{HOST}{page.path}">{social_meta(page)}'
        if page.index
        else '<meta name="robots" content="noindex">'
    )
    script = f"\n{SCRIPT}" if page.script else ""
    charted = "<ui-chart" in page.body
    if charted:
        script += f"\n{CHART_SCRIPT}"
    styles = "\n".join(f'<link rel="stylesheet" href="/{name}">' for name in STYLES)
    head_meta += "".join(
        f'\n<link rel="alternate" type="application/atom+xml" title="{free(title)}" href="{esc(href)}">'
        for href, title in page.feeds
    )
    return new_tabs(f"""<!doctype html>
<html lang="en">
<head>
<meta http-equiv="Content-Security-Policy" content="{CHART_CSP if charted else CSP}">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="strict-origin-when-cross-origin">
<meta name="color-scheme" content="light dark">
<title>{esc(page.title)}</title>
<meta name="description" content="{free(page.description)}">
{head_meta}
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
{styles}{script}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="site-header">
<a class="home" href="/"><img src="/favicon.svg" alt="" width="28" height="28"><span>{BRAND} <b>docs</b></span></a>
<nav aria-label="Site">
<ul>
{nav_link("tools", "/", "Projects")}
{nav_link("schemas", "/schemas/", "Schemas")}
{nav_link("github", "https://github.com/evocaslab", "GitHub")}
{nav_link("site", LAB, "evocaslab.com")}
</ul>
</nav>
</header>
<main id="main">
{page.body}
</main>
<footer class="site-footer">
<p>Docs for the public projects of <a href="{LAB}">{BRAND}</a> ·
<a href="/llms.txt">llms.txt</a> · <a href="/.well-known/security.txt">Security</a> ·
<a href="https://github.com/evocaslab/evocaslab.github.io">Source</a></p>
<p>Texts CC BY 4.0; the {BRAND} name and logo are not licensed. No cookies. Anonymous page-view statistics without
tracking individuals (Cloudflare Web Analytics). Links to other sites open in a new tab.</p>
</footer>
{BEACON}
</body>
</html>
""")


def badge(key: str, text: str, url: str | None, tip: str, ident: str, css: str = "") -> str:
    """One badge style for every status and number: an icon, a few characters and the full sentence as tooltip.

    The tooltip (evocaslab/ui's <ui-badge>: hover, focus, tap, Escape closes) is the accessible name too; a badge with
    nowhere to go is a button, so it can still be focused or tapped to read it. The name always contains the visible
    text (axe label-content-name-mismatch): where the sentence does not, the text leads it."""
    shown = f"{mdi(key)}<span>{esc(text)}</span>"
    spoken = tip if re.search(rf"(?<![\w.,]){re.escape(text)}(?![\w]|[.,]\w)", tip, re.IGNORECASE) else f"{text}: {tip}"
    named = f'class="ui-badge" aria-label="{free(spoken)}"'
    inner = f'<a {named} href="{esc(url)}">{shown}</a>' if url else f'<button type="button" {named}>{shown}</button>'
    tooltip = f'<span role="tooltip" id="tip-{esc(ident)}-{key}">{free(tip)}</span>'
    item = f"<ui-badge>{inner}{tooltip}</ui-badge>"
    return f'<li class="{css}">{item}</li>' if css else f"<li>{item}</li>"


def short(count: int) -> str:
    """2223 -> 2.2k"""
    for size, unit in ((1_000_000, "M"), (1_000, "k")):
        if count >= size:
            return f"{count / size:.1f}".removesuffix(".0") + unit
    return str(count)


def badges(tool: dict[str, Any]) -> str:
    """Release, CI and public numbers of a card; a zero or unknown one is not shown, except a published package."""
    found: list[str] = []
    name = str(tool.get("name") or "")
    release, tag = tool.get("release"), tool.get("tag")
    released = https(tool.get("release_url"))
    when = str(tool.get("released_at") or "")[:10]
    on = f" on {when}" if when else ""
    if isinstance(release, str) and release:
        found.append(badge("release", release, released, f"Released {release}{on}", name, "ok"))
    elif isinstance(tag, str) and tag:
        found.append(badge("release", tag, released, f"Tagged {tag}{on}", name, "ok"))
    else:
        found.append(badge("release", "unreleased", None, "No release yet", name, "pending"))
    repo = https(tool.get("repo"))
    if repo and (state := tool.get("ci")) in ("passing", "failing"):
        found.append(badge(state, "CI", f"{repo}/actions", f"CI {state} on the default branch", name, state))
    if repo and (stars := int(tool.get("stars") or 0)):
        # The repo page, not /stargazers: GitHub answers 404 there to a visitor who is not signed in.
        tip = f"{stars:,} {'star' if stars == 1 else 'stars'} on GitHub"
        found.append(badge("star", short(stars), repo, tip, name))
    if licence := str(tool.get("license") or ""):
        found.append(badge("licence", licence, https(tool.get("license_url")), f"{licence} licence", name))
    for entry in tool.get("downloads") or []:
        if url := https(entry.get("url")):
            registry, count = str(entry["registry"]), entry.get("count")
            ident = f"{name}-{registry}"
            if count is None:
                found.append(badge("download", registry, url, f"Published on {registry}; no download number", ident))
                continue
            period = "" if registry == "crates.io" else " last month"
            noun = "download" if count == 1 else "downloads"
            tip = f"{int(count):,} {noun} on {registry}{period}"
            found.append(badge("download", f"{registry} {short(int(count))}", url, tip, ident))
    return f'<ul class="badges" aria-label="Status and numbers">{"".join(found)}</ul>'


def icon(tag: str) -> str:
    path = ICONS[ICON_OF.get(tag.lower(), "tag")]
    return f'<svg class="icon" viewBox="0 0 16 16" aria-hidden="true" focusable="false"><path d="{path}"/></svg>'


_VIEWBOX = re.compile(r'viewBox="[\d.-]+ [\d.-]+ ([\d.]+) ')
_RECT = re.compile(r"<rect\b[^>]*>")


def has_tile(svg: str) -> bool:
    """True when the mark draws its own background square (at least 80 % of the width)."""
    box = _VIEWBOX.search(svg)
    if not box:
        return False
    for rect in _RECT.findall(svg):
        wide = re.search(r'\swidth="([\d.]+)(%?)"', rect)
        if wide and 'fill="none"' not in rect:
            full = 100.0 if wide[2] else float(box[1])
            if float(wide[1]) >= 0.8 * full:
                return True
    return False


_ROOT_BOX = re.compile(r'(<svg\b[^>]*?\sviewBox=")0 0 ([\d.]+) ([\d.]+)(")')
_SMIL_FOREVER = re.compile(r"""(\srepeatCount=["'])indefinite""")


def square_mark(svg: str) -> str:
    """A lockup (tile plus name) cut to its tile, so it reads in a square card slot; any other mark unchanged."""
    box = _ROOT_BOX.search(svg)
    if not box:
        return svg
    wide, tall = float(box[2]), float(box[3])
    side = re.escape(box[3])
    tiled = any(
        re.search(rf'\swidth="{side}"', rect) and re.search(rf'\sheight="{side}"', rect)
        for rect in _RECT.findall(svg)
    )
    if wide < 1.5 * tall or not tiled:
        return svg
    cut = _ROOT_BOX.sub(rf"\g<1>0 0 {box[3]} {box[3]}\g<4>", svg, count=1)
    # The root's own size would keep the lockup's shape.
    return re.sub(r'(<svg\b[^>]*?\swidth=")[\d.]+(?=")', rf"\g<1>{box[3]}", cut, count=1)


def served_mark(svg: str, *, animated: bool) -> str:
    """The SVG as this site serves it: square, and an animation plays once (WCAG 2.2.2; a click replays it)."""
    svg = square_mark(svg)
    if not animated:
        return svg
    return _SMIL_FOREVER.sub(r"\g<1>1", re.sub(r"\binfinite\b", "1", svg))


def mark_image(tool: dict[str, Any]) -> str:
    """The tool's mark: the animated one where there is one, the still one under reduced motion."""
    name = esc(tool["name"])
    still = f"/logos/{name}.svg" if tool.get("mark") else "/mark-default.svg"
    shown = f"/logos/{name}-animated.svg" if tool.get("mark_animated") else still
    # A mark with no tile and no dark colours of its own gets a light plate on a dark page (style.css). A tiled mark
    # must not: the plate's corners show around the tile's.
    svg = square_mark(str(tool.get("mark_animated") or tool.get("mark") or ""))
    plate = bool(svg) and "prefers-color-scheme" not in svg and not has_tile(svg)
    css = "mark light-only" if plate else "mark"
    animated = " data-animated" if shown != still else ""
    image = f'<img class="{css}" src="{shown}" alt="" width="48" height="48"{animated}>'
    if shown == still:
        return image
    return f'<picture><source media="(prefers-reduced-motion: reduce)" srcset="{still}">{image}</picture>'


def label(kind: str, value: str) -> str:
    """A kind, language or topic of a card. Plain text; search.js makes it a button that filters by it."""
    return f'<li data-filter="{kind}" data-value="{free(value)}">{icon(value)}{esc(value)}</li>'


def copy_line(text: str) -> str:
    """A line of text with evocaslab/ui's ui-copy button (the install command, the feed URL, a README snippet)."""
    return (
        f'<p class="install"><code>{free(text)}</code>\n<ui-copy data-text="{free(text)}">'
        f'<button type="button">{mdi("copy")}<span data-when="idle">Copy</span>'
        '<span data-when="copied" role="status">Copied</span>'
        '<span data-when="failed" role="status">Copy failed</span></button></ui-copy></p>'
    )


def install_line(command: str) -> str:
    """The install command with evocaslab/ui's ui-copy button."""
    return copy_line(command)


BADGE_LABEL_COLOR = "#3a3d4d"
BADGE_COLOR = "#a85f00"  # the brand primary of vendor/tokens.css, with white text (contrast 4.9)
BADGE_PENDING_COLOR = "#6b6f80"
CHAR_WIDTH = 6.6  # a rough width of one character of the badge's 11 px sans-serif text


def badge_path(tool: dict[str, Any]) -> str:
    return f"/badges/{tool['name']}.svg"


def badge_svg(tool: dict[str, Any]) -> str:
    """A static README badge, name and latest version in the brand colour. Plain shapes and text: no script, style or link."""
    name = str(tool["name"])
    version = str(tool.get("release") or tool.get("tag") or "unreleased")
    left = round(len(name) * CHAR_WIDTH + 14)
    right = round(len(version) * CHAR_WIDTH + 14)
    total = left + right
    color = BADGE_COLOR if tool.get("release") or tool.get("tag") else BADGE_PENDING_COLOR
    alt = esc(f"{name}: {version}")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total}" height="20" viewBox="0 0 {total} 20" role="img" '
        f'aria-label="{alt}"><title>{alt}</title>'
        f'<rect width="{left}" height="20" rx="3" fill="{BADGE_LABEL_COLOR}"/>'
        f'<rect x="{left}" width="{right}" height="20" rx="3" fill="{color}"/>'
        f'<rect x="{left}" width="4" height="20" fill="{color}"/>'
        '<g fill="#fff" font-family="Verdana,DejaVu Sans,sans-serif" font-size="11" text-anchor="middle">'
        f'<text x="{left / 2:g}" y="14">{esc(name)}</text>'
        f'<text x="{left + right / 2:g}" y="14">{esc(version)}</text></g></svg>'
    )


def badge_markdown(tool: dict[str, Any]) -> str:
    """The README snippet: the badge, linking to the project's page."""
    return f"[![{tool['name']} release]({HOST}{badge_path(tool)})]({HOST}{tool_path(tool)})"


def qr_path(tool: dict[str, Any]) -> str:
    return f"/qr/{tool['name']}.svg"


def qr_svg(tool: dict[str, Any]) -> str:
    """A QR code of the project page's canonical URL, drawn at build time (qr.py)."""
    url = HOST + tool_path(tool)
    return qr.svg(qr.encode(url, "M").modules, f"QR code of {url}")


def follow_block(tool: dict[str, Any]) -> str:
    """Follow (the Atom feed, GitHub's release watch) and the README badge, beside Share; plain HTML, no script."""
    parts: list[str] = []
    if tool.get("releases"):
        parts.append(
            f'<p>Atom feed of the releases:</p>\n{copy_line(HOST + feed_path(tool))}'
        )
    if repo := https(tool.get("repo")):
        parts.append(
            f'<p><a class="icon-link" href="{esc(repo)}/subscription">{mdi("github")}Watch releases on GitHub</a>'
            " (Watch, then Custom, then Releases)</p>"
        )
    follow = (
        f'\n<section class="follow" aria-labelledby="follow-title">\n<h2 id="follow-title">Follow</h2>\n{chr(10).join(parts)}\n</section>'
        if parts
        else ""
    )
    embed = (
        '\n<section class="embed" aria-labelledby="embed-title">\n<h2 id="embed-title">Badge for a README</h2>\n'
        f'<p><img class="badge-preview" src="{esc(badge_path(tool))}" alt="{esc(tool["name"])} release badge" '
        'height="20"></p>\n'
        f"{copy_line(badge_markdown(tool))}\n</section>"
    )
    return follow + embed


def card_details(tool: dict[str, Any]) -> str:
    """Install command and the latest release's first line, folded."""
    parts: list[str] = []
    if command := str(tool.get("install") or ""):
        parts.append(install_line(command))
    changes = [c for c in tool.get("release_changes") or [] if c.get("text")]
    if not changes and (note := str(tool.get("release_note") or "")):
        changes = [{"text": note, "pull": tool.get("release_pr")}]
    if changes:
        when = str(tool.get("released_at") or "")

        def line(change: dict[str, Any]) -> str:
            pull = https(change.get("pull"))
            number = pull.rsplit("/", 1)[-1] if pull else ""
            link = f' (<a href="{esc(pull)}">pull request #{free(number)}</a>)' if pull else ""
            return f"{markdown(change['text'])}{link}"

        head_line = f"<b>{free(tool.get('release') or '')}</b> ({day(when)})"
        if len(changes) == 1:
            parts.append(f"<p>{head_line}: {line(changes[0])}</p>")
        else:
            items = "".join(f"<li>{line(c)}</li>" for c in changes)
            parts.append(f"<p>{head_line}:</p><ul>{items}</ul>")
    if not parts:
        return ""
    head = f"{mdi('install')}Install" if command else f"{mdi('release')}What's new"
    return f'\n<details class="more"><summary class="button">{head}</summary>\n{"".join(parts)}\n</details>'


def action(key: str, href: str, text: str, css: str = "") -> str:
    return f'<a class="button{css}" href="{esc(href)}">{mdi(key)}{text}</a>'


def action_links(tool: dict[str, Any]) -> str:
    repo = https(tool.get("repo"))
    actions: list[str] = []
    if guide := https(tool.get("guide")):
        actions.append(action("docs", guide, "Docs", " primary"))
    elif repo:
        actions.append(action("readme", f"{repo}#readme", "README", " primary"))
    if repo:
        actions.append(action("github", repo, "Source"))
    if tool.get("intro"):
        actions.append(action("readme", f"{tool_path(tool)}#intro", "Intro"))
    return "".join(actions)


def extra_links(tool: dict[str, Any]) -> str:
    name = esc(tool["name"])
    links: list[str] = []
    if brand := https(tool.get("brand_book")):
        links.append(f'<li><a href="{esc(brand)}">{mdi("brand")}Brand book</a></li>')
    if count := int(tool.get("schemas") or 0):
        noun = "schema" if count == 1 else "schemas"
        links.append(f'<li><a href="/schemas/#{name}">{mdi("schema")}{count} {noun}</a></li>')
    return f'\n<ul class="links" aria-label="{name} links">{"".join(links)}</ul>' if links else ""


def kind_list(tool: dict[str, Any]) -> str:
    items = "".join(label("kind", str(k)) for k in tool.get("kinds") or [])
    return f'\n<ul class="tags" aria-label="Kind">{items}</ul>' if items else ""


def tag_list(tool: dict[str, Any]) -> str:
    language = str(tool.get("language") or "")
    items = (label("lang", language) if language else "") + "".join(label("tag", str(t)) for t in tool.get("tags") or [])
    return f'\n<ul class="tags" aria-label="Language and topics">{items}</ul>' if items else ""


def tool_path(tool: dict[str, Any]) -> str:
    return f"/projects/{tool['name']}/"


def old_path(tool: dict[str, Any]) -> str:
    """Where a project's page and feed were before /projects/; still answered."""
    return f"/tools/{tool['name']}/"


def summary(tool: dict[str, Any], text: str) -> str:
    """One line about a project: its tagline, else its card text, else that it is one of ours."""
    title = str(tool.get("title") or tool["name"])
    line = str(tool.get("tagline") or "") or plain(text)
    return " ".join(line.split()) or f"{title}, a {BRAND} project."


def shortened(text: str, limit: int) -> str:
    """TEXT cut at a word to at most LIMIT characters, with an ellipsis when something was cut."""
    if len(text) <= limit:
        return text
    return f"{text[: limit - 1].rsplit(' ', 1)[0].rstrip(',;:.')}…"


def words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def description(tool: dict[str, Any], text: str) -> str:
    """The link preview's text, from facts of the data only: the tagline and the card text, and where these are short,
    what the project is and what its page has. Within DESCRIPTION_LENGTH."""
    low, high = DESCRIPTION_LENGTH
    title = str(tool.get("title") or tool["name"])
    what = " ".join(filter(None, (str(tool.get("language") or ""), "/".join(str(k) for k in tool.get("kinds") or []))))
    released = str(tool.get("release") or tool.get("tag") or "")
    licence = str(tool.get("license") or "")
    facts = ", ".join(
        filter(None, (what, f"{licence} licence" if licence else "", f"latest release {released}" if released else ""))
    )
    listed = "Release notes, status and source code" if tool.get("releases") else "Status and source code"
    tagline, body = str(tool.get("tagline") or ""), plain(text)
    # A card text often opens with the tagline or says it again; a preview says it once.
    if (opening := words(tagline)) and words(body)[: len(opening)] == opening:
        tagline = ""
    elif (said := words(body)) and sum(word in words(tagline) for word in said) >= 0.8 * len(said):
        body = ""
    sentences: list[str] = []
    for part in (
        tagline,
        body,
        f"An {BRAND} project: {facts}." if facts else f"An {BRAND} project.",
        f"{listed} on {urlsplit(HOST).netloc}.",
        f"{title} has its own page on {BRAND} docs, the site for the public projects of {BRAND}.",
    ):
        line = " ".join(part.split())
        if line:
            sentences.append(line if line.endswith((".", "!", "?")) else f"{line}.")
    found = ""
    for sentence in sentences:
        joined = f"{found} {sentence}".strip()
        if len(joined) <= high:
            found = joined
        if len(found) >= low:
            return found
    # A long sentence that did not fit whole.
    return shortened(" ".join(sentences), high)


def card_job(tool: dict[str, Any], text: str | None) -> dict[str, str]:
    """What og_card.py draws on a project's card. A mark that may not be served is not drawn either."""
    mark = str(tool.get("mark") or "")
    return {
        "name": str(tool["name"]),
        "title": str(tool.get("title") or tool["name"]),
        "line": summary(tool, str(text or tool.get("description") or "")),
        "mark": square_mark(mark) if mark and not svg_problem(mark) else "",
    }


def draw_cards(jobs: list[dict[str, str]], folder: Path) -> None:
    subprocess.run(
        ["uv", "run", "--quiet", "--script", str(HERE / "og_card.py"), "--out", str(folder)],
        input=json.dumps(jobs),
        stdout=subprocess.DEVNULL,
        text=True,
        check=True,
    )


def share_button(tool: dict[str, Any], text: str, title: str) -> str:
    """Share sends the project's own page; search.js shows the button and, without a share sheet, a copy menu."""
    url = HOST + tool_path(tool)
    label = title.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
    markdown_link = f"[{label}]({url}): {summary(tool, text)}"
    command = str(tool.get("install") or "")
    install = f' data-install="{free(command)}"' if command else ""
    return (
        f'<button type="button" class="button share" data-title="{free(title)}" data-url="{free(url)}"'
        f' data-markdown="{free(markdown_link)}"{install} aria-label="Share {free(title)}" hidden>'
        f"{mdi('share')}Share</button>"
        '<span class="share-status" role="status"></span>'
    )


def qr_details(tool: dict[str, Any]) -> str:
    """The QR code of the canonical URL, folded in the details dialog; a served SVG that loads only when opened."""
    url = HOST + tool_path(tool)
    return (
        '<details class="qr"><summary class="button">QR code</summary>\n'
        f'<img src="{esc(qr_path(tool))}" width="232" height="232" loading="lazy" alt="QR code of {free(url)}">\n'
        f"<p>Scan to open <code>{free(url)}</code></p>\n</details>"
    )


def quick_look(tool: dict[str, Any], text: str, title: str) -> str:
    """The card's Details and Share buttons and the dialog Details opens; search.js shows the buttons."""
    name = esc(tool["name"])
    release = str(tool.get("release") or tool.get("tag") or "")
    repo = https(tool.get("repo"))
    # An empty block says what is missing and where it would come from, never a bare "No ...".
    where = f' Releases appear here after the first tag on <a class="icon-link" href="{esc(repo)}/releases">{mdi("github")}GitHub</a>.' if repo else ""
    latest = f'<p class="empty">No release yet.{where}</p>'
    if release:
        when = str(tool.get("released_at") or "")
        dated = f" ({day(when)})" if when else ""
        note = f": {markdown(tool.get('release_note'))}" if tool.get("release_note") else " (no release note)"
        notes = (
            f' <a class="icon-link" href="{esc(tool_path(tool))}#{free(release)}">{mdi("release")}All notes</a>'
            if tool.get("releases")
            else ""
        )
        latest = f"<p><b>{free(release)}</b>{dated}{note}{notes}</p>"
    stated = "".join(
        f"\n<h4>{heading}</h4>\n<p>{free(value)}</p>"
        for key, heading in (("mission", "Mission"), ("vision", "Vision"))
        if (value := str(tool.get(key) or ""))
    )
    install = ""
    if command := str(tool.get("install") or ""):
        install = f"\n<h4>Install</h4>\n{install_line(command)}"
    page = f'<a class="button" href="{esc(tool_path(tool))}">{mdi("docs")}Project page</a>'
    return (
        f'<button type="button" class="button quick" command="show-modal" commandfor="{name}-details" hidden>'
        f"{mdi('readme')}Details</button>"
        f"{share_button(tool, text, title)}"
        f"""
<dialog class="quick-look" id="{name}-details" aria-labelledby="{name}-details-title">
<div class="dialog-head">
<h4 id="{name}-details-title">{free(title)}</h4>
<button type="button" class="button" command="close" commandfor="{name}-details">{mdi("close")}Close</button>
</div>
<p>{markdown(text)}</p>{stated}{install}
<h4>Latest release</h4>
{latest}
<div class="actions">{page}{action_links(tool)}</div>{extra_links(tool)}
{qr_details(tool)}
</dialog>"""
    )


def tool_card(tool: dict[str, Any], order: int = 0, starters: tuple[tuple[str, str], ...] = ()) -> str:
    name = esc(tool["name"])
    title = str(tool.get("title") or tool["name"])
    language = str(tool.get("language") or "")
    topics = [str(t) for t in tool.get("tags") or []]
    kinds = [str(k) for k in tool.get("kinds") or []]
    tagline = str(tool.get("tagline") or "")
    repo_name = f'\n<p class="repo-name"><code>{name}</code></p>' if title != tool["name"] else ""
    text = str(tool.get("text") or tool["description"])
    # The card stays short: one line here; the full text, mission, vision, install and release are in its details.
    tagline_line = f'\n<p class="tagline">{free(shortened(summary(tool, text), 140))}</p>'
    searched = " ".join([title, str(tool["name"]), tagline, plain(text), language, *kinds, *topics]).lower()
    starter_items = "".join(label("starter", title_) for _, title_ in starters)
    starter_list = f'\n<ul class="tags" aria-label="Starter pack">{starter_items}</ul>' if starters else ""
    downloads = sum(int(d.get("count") or 0) for d in tool.get("downloads") or [])
    return f"""<article class="ui-card tool-card" id="{name}" aria-labelledby="{name}-title" data-search="{free(searched)}"
data-kind="{free(" ".join(kinds))}" data-lang="{free(language)}" data-tags="{free(" ".join(topics))}"
data-starter="{free("|".join(t for _, t in starters))}" data-order="{order}" data-name="{free(title.lower())}"
data-released="{free(tool.get("released_at") or "")}" data-active="{free(tool.get("active_at") or "")}"
data-stars="{int(tool.get("stars") or 0)}" data-downloads="{downloads}">
<div class="card-head">
{mark_image(tool)}
<div>
<h3 id="{name}-title"><a href="{esc(tool_path(tool))}">{free(title)}</a></h3>{repo_name}{kind_list(tool)}
</div>
</div>{tagline_line}
{badges(tool)}
<div class="actions">{action_links(tool)}{quick_look(tool, text, title)}</div>{starter_list}{tag_list(tool)}
</article>"""


def intro_section(item: explainers.Explainer) -> str:
    """A tool's explainer under its project page: what it is for, an example, when not to use it."""
    return (
        f'\n<section class="explainer" id="intro" aria-labelledby="intro-title">\n<h2 id="intro-title">Intro: '
        f"{explainers.inline(item.title)}</h2>\n{item.body}\n</section>"
    )


def coming_path(item: explainers.Explainer) -> str:
    return f"/tools/{item.name}/"


def coming_page(item: explainers.Explainer) -> Page:
    """The page of a tool with no public project yet (status coming or seed): its explainer, with a chip."""
    chip = f'<ul class="tags" aria-label="Status">{label("tag", item.status)}</ul>'
    body = f"""<p><a href="/#coming">All projects</a></p>
<article class="tool-page explainer" id="intro" aria-labelledby="intro-title">
<h1 id="intro-title">{explainers.inline(item.title)}</h1>
<p class="lead">{free(item.summary)}</p>
{chip}
{item.body}
</article>"""
    return Page(coming_path(item), f"{coming_path(item).lstrip('/')}index.html", f"{item.title} · {BRAND} docs",
                item.summary, body)


def coming_list(items: list[explainers.Explainer]) -> str:
    """The front page's list of tools that have an intro but no public project yet."""
    if not items:
        return ""
    rows = "\n".join(
        f'<li><a href="{coming_path(i)}">{explainers.inline(i.title)}</a> ({esc(i.status)}): {free(i.summary)}</li>'
        for i in items
    )
    return (
        '\n<section class="group" aria-labelledby="coming">\n<h2 id="coming">Coming</h2>\n'
        f"<ul>\n{rows}\n</ul>\n</section>"
    )


FEATURE_GROUPS = (
    ("built", "Built", "What works today."),
    ("partial", "Partial", "Started, not finished."),
    ("planned", "Planned", "The public roadmap: what is not built yet."),
)


def feature_section(tool: dict[str, Any]) -> str:
    """The tool's features by status; the Planned group is the roadmap, derived from the status and never typed.

    A tool without features says nothing (no heading, no empty list).
    """
    features = [f for f in tool.get("features") or [] if f.get("name")]
    groups = []
    for status, heading, lead in FEATURE_GROUPS:
        items = "".join(
            f"<li><b>{free(f['name'])}</b>{': ' + markdown(f['summary']) if f.get('summary') else ''}</li>\n"
            for f in features
            if f.get("status") == status
        )
        if items:
            groups.append(f'<section class="features {status}">\n<h3>{heading}</h3>\n<p>{lead}</p>\n<ul>\n{items}</ul>\n</section>')
    if not groups:
        return ""
    return "\n<h2>Features</h2>\n" + "\n".join(groups)


def tool_page(tool: dict[str, Any], text: str | None, card: Path, intro: explainers.Explainer | None = None) -> Page:
    """One tool: what its card shows, plus the brand's mission and vision."""
    name = esc(tool["name"])
    title = str(tool.get("title") or tool["name"])
    tagline = str(tool.get("tagline") or "")
    lead = f'\n<p class="lead">{free(tagline)}</p>' if tagline else ""
    repo_name = f'\n<p class="repo-name"><code>{name}</code></p>' if title != tool["name"] else ""
    text = str(text or tool.get("description") or "")
    share = share_button(tool, text, title)
    stated = "".join(
        f"\n<h2>{heading}</h2>\n<p>{free(value)}</p>"
        for key, heading in (("mission", "Mission"), ("vision", "Vision"))
        if (value := str(tool.get(key) or ""))
    )
    body = f"""<p><a href="/#{name}">All projects</a></p>
<article class="ui-card tool-card tool-page" id="{name}" aria-labelledby="{name}-title">
<div class="card-head">
{mark_image(tool)}
<div>
<h1 id="{name}-title">{free(title)}</h1>{repo_name}{kind_list(tool)}
</div>
</div>{lead}
{badges(tool)}
<p>{markdown(text)}</p>
<div class="actions">{action_links(tool)}{share}{card_details(tool)}</div>{follow_block(tool)}{extra_links(tool)}{stated}{feature_section(tool)}{tag_list(tool)}
</article>{intro_section(intro) if intro else ""}{release_section(tool)}"""
    feeds = ((feed_path(tool), f"{title} releases"),) if tool.get("releases") else ()
    return Page(
        tool_path(tool),
        f"{tool_path(tool).lstrip('/')}index.html",
        f"{title} · {BRAND} docs",
        description(tool, text),
        body,
        script=True,
        feeds=(*feeds, ALL_FEED),
        image=card_url(f"{CARDS}/{tool['name']}.png", card),
        image_alt=f"{title}: {summary(tool, text)}",
    )


def feed_path(tool: dict[str, Any]) -> str:
    return f"{tool_path(tool)}releases.atom"


def release_notes(release: dict[str, Any], heading: str) -> str:
    """The grouped changes of one release, each group under a HEADING element."""
    out: list[str] = []
    for group in release.get("groups") or []:
        items: list[str] = []
        for entry in group["items"]:
            pull = https(entry.get("pull"))
            link = f' (<a href="{esc(pull)}">pull request #{free(pull.rsplit("/", 1)[-1])}</a>)' if pull else ""
            items.append(f"<li>{free(entry['text'])}{link}</li>")
        out.append(f"<{heading}>{esc(group['type'])}</{heading}>\n<ul>\n{chr(10).join(items)}\n</ul>")
    return "\n".join(out)


def release_section(tool: dict[str, Any]) -> str:
    """Every release of a tool, newest first; a version's id is its tag, so #v0.3.1 links to it."""
    releases = tool.get("releases") or []
    if not releases:
        return ""
    versions: list[str] = []
    for number, release in enumerate(releases):
        tag = free(release["tag"])
        url = https(release.get("url"))
        notes = release_notes(release, "h4")
        link = f' · <a class="icon-link" href="{esc(url)}">{mdi("github")}{tag} on GitHub</a>' if url and notes else ""
        if not notes:
            more = f' Release notes come from <a href="{esc(url)}">the GitHub release</a>.' if url else ""
            notes = f'<p class="empty">No notes for this version.{more}</p>'
        address = free(f"{HOST}{tool_path(tool)}#{release['tag']}")
        anchor = f'<a class="anchor" href="#{tag}" aria-label="Link to {tag}">{mdi("link")}</a>'
        # The button is only on the newest release; every heading has the small anchor.
        button = (
            f'<p class="release-link"><button type="button" class="button copy-link" data-url="{address}"'
            f' aria-label="Copy link to this release: {tag}" hidden>{mdi("copy")}<span>Copy link</span></button>'
            '<span class="share-status" role="status"></span></p>\n'
            if number == 0
            else ""
        )
        versions.append(
            f'<section class="version" id="{tag}" aria-labelledby="{tag}-title">\n'
            f'<h3 id="{tag}-title"><a href="#{tag}">{tag}</a>{anchor}</h3>\n'
            f"<p>{day(release['date'])}{link}</p>\n"
            f"{button}{notes}\n</section>"
        )
    return (
        '\n<section class="releases" aria-labelledby="releases">\n<h2 id="releases">Releases</h2>\n'
        f'<p><a class="icon-link" href="{esc(feed_path(tool))}">{mdi("feed")}Atom feed of these releases</a></p>\n'
        f"{chr(10).join(versions)}\n</section>"
    )


def atom(
    path: str,
    title: str,
    page: str,
    entries: list[tuple[dict[str, Any], dict[str, Any]]],
    now: str,
    feed_id: str | None = None,
) -> str:
    """An Atom 1.0 feed of (tool, release) entries, newest first; PAGE is the HTML page it mirrors.

    FEED_ID is the path the feed's <id> names when it is not PATH: a moved feed keeps its id (RFC 4287, 4.2.6)."""

    def text(value: object) -> str:
        return esc(_NOT_XML.sub("", str(value)))

    out: list[str] = []
    for tool, release in entries:
        name = str(tool.get("title") or tool["name"])
        url = https(release.get("url")) or HOST + tool_path(tool)
        notes = release_notes(release, "h3") or "<p>No notes for this version.</p>"
        out.append(
            f"<entry>\n<id>{text(url)}</id>\n<title>{text(name)} {text(release['tag'])}</title>\n"
            f"<updated>{text(release['date'])}</updated>\n"
            f'<link rel="alternate" type="text/html" href="{text(HOST + tool_path(tool))}#{text(release["tag"])}"/>\n'
            f'<content type="html">{text(notes)}</content>\n</entry>'
        )
    updated = entries[0][1]["date"] if entries else now
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom">\n'
        f"<id>{HOST}{text(feed_id or path)}</id>\n<title>{text(title)}</title>\n<updated>{text(updated)}</updated>\n"
        f"<author><name>{BRAND}</name><uri>{LAB}</uri></author>\n"
        f'<link rel="self" type="application/atom+xml" href="{HOST}{text(path)}"/>\n'
        f'<link rel="alternate" type="text/html" href="{HOST}{text(page)}"/>\n'
        f"{''.join(e + chr(10) for e in out)}</feed>\n"
    )


def feeds(tools: list[dict[str, Any]], now: str) -> dict[str, str]:
    """File under OUT -> feed: one for all projects and one for each project that has a release, also at its old path."""

    def newest(entries: list[tuple[dict[str, Any], dict[str, Any]]]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
        return sorted(entries, key=lambda e: e[1]["date"], reverse=True)[:FEED_ENTRIES]

    every = [(tool, release) for tool in tools for release in tool.get("releases") or []]
    found = {ALL_FEED[0].lstrip("/"): atom(ALL_FEED[0], ALL_FEED[1], "/", newest(every), now)}
    for tool in tools:
        if releases := tool.get("releases"):
            path = feed_path(tool)
            title = f"{tool.get('title') or tool['name']} releases"
            old = f"{old_path(tool)}releases.atom"
            entries = newest([(tool, r) for r in releases])
            feed = atom(path, title, tool_path(tool), entries, now, feed_id=old)
            found[path.lstrip("/")] = found[old.lstrip("/")] = feed
    return found


def filter_group(kind: str, legend: str, values: list[str]) -> str:
    if not values:
        return ""
    buttons = "".join(
        f'<button type="button" class="ui-chip" data-filter="{kind}" data-value="{free(v)}" aria-pressed="false">'
        f"{icon(v)}{esc(v)}</button>"
        for v in values
    )
    return f'\n<fieldset><legend>{legend}</legend>{buttons}</fieldset>'


def load_layout(path: Path) -> dict[str, Any]:
    """site.toml: pinned names, groups in order and starter packs."""
    return tomllib.loads(path.read_text(encoding="utf-8"))


def sections(tools: list[dict[str, Any]], layout_: dict[str, Any]) -> list[tuple[str, str, list[dict[str, Any]]]]:
    """(id, title, tools) in page order: pinned, the groups, then whatever no group lists. Each tool appears once."""
    left = {t["name"]: t for t in tools}
    found: list[tuple[str, str, list[dict[str, Any]]]] = []
    pinned = {"id": "pinned", "title": "Pinned", "tools": layout_.get("pinned", [])}
    for group in [pinned, *layout_.get("group", [])]:
        members = [left.pop(name) for name in group["tools"] if name in left]
        if members:
            found.append((group["id"], group["title"], members))
    if left:
        found.append(("other", "Other", list(left.values())))
    return found


def tool_sections(tools: list[dict[str, Any]], layout_: dict[str, Any]) -> str:
    out: list[str] = []
    order = 0
    for key, title, members in sections(tools, layout_):
        cards: list[str] = []
        for tool in members:
            packs = tuple((p["id"], p["title"]) for p in layout_.get("starter", []) if tool["name"] in p["tools"])
            text = layout_.get("text", {}).get(tool["name"])
            cards.append(tool_card({**tool, "text": text}, order, packs))
            order += 1
        out.append(
            f'<section class="group" aria-labelledby="group-{key}">\n<h2 id="group-{key}">{esc(title)}</h2>\n'
            f'<div class="tools">\n{chr(10).join(cards)}\n</div>\n</section>'
        )
    return "\n".join(out) or "<p>No public project yet.</p>"


def starter_packs(tools: list[dict[str, Any]], layout_: dict[str, Any]) -> str:
    known = {t["name"]: str(t.get("title") or t["name"]) for t in tools}
    rows: list[str] = []
    for pack in layout_.get("starter", []):
        links = ", ".join(f'<a href="#{esc(n)}">{free(known[n])}</a>' for n in pack["tools"] if n in known)
        if links:
            rows.append(f"<li><b>{esc(pack['title'])}:</b> {links}</li>")
    if not rows:
        return ""
    return (
        '\n<section class="starter" aria-labelledby="starter">\n<h2 id="starter">Starter packs</h2>\n'
        f'<ul>\n{chr(10).join(rows)}\n</ul>\n</section>'
    )


def questions(tools: list[dict[str, Any]], layout_: dict[str, Any]) -> str:
    """What a visitor may want to check, each question with the tool that answers it."""
    known = {t["name"]: str(t.get("title") or t["name"]) for t in tools}
    rows = [
        f'<li>{free(question)} <a href="#{esc(name)}">{free(known[name])}</a></li>'
        for name, question in layout_.get("ask", {}).items()
        if name in known
    ]
    if not rows:
        return ""
    return (
        '\n<section class="starter" aria-labelledby="ask">\n<h2 id="ask">What do you want to check?</h2>\n'
        f'<ul>\n{chr(10).join(rows)}\n</ul>\n</section>'
    )


def counters(tools: list[dict[str, Any]], activity: dict[str, Any] | None) -> str:
    numbers = [(len(tools), "projects", None)]
    if activity:
        numbers.append((activity["releases_total"], "releases", "#activity"))
        numbers.append((activity["commits_30d"], "commits in 30 days", "#activity"))
    items = "".join(
        f'<li><a href="{url}"><b>{n:,}</b> {text}</a></li>' if url else f"<li><b>{n:,}</b> {text}</li>"
        for n, text, url in numbers
    )
    return f'<ul class="counters" aria-label="In numbers">{items}</ul>'


@dataclass(frozen=True)
class Period:
    key: str  # the activity list in the data
    name: str  # on the switch
    unit: str
    slot: str  # a slot's name; {} is its first day

    def x(self, start: str) -> str:
        """A slot's value on the axis; the releases of the slot carry it as data-period."""
        return start[:7] if self.key == "months" else start

    def label(self, start: str) -> str:
        return self.slot.format(self.x(start))


PERIODS = (
    Period("days", "30 days", "day", "{}"),
    Period("weeks", "12 weeks", "week", "Week from {}"),
    Period("months", "12 months", "month", "{}"),
)
CHECKED = "weeks"


def bar_chart(slots: list[dict[str, Any]], key: str, period: Period, releases: str) -> str:
    """One series and one axis: a bar per slot, drawn by <ui-chart>. A click on a bar lists its releases in RELEASES."""
    title = f"{key.capitalize()} per {period.unit}"
    values = [int(s[key]) for s in slots]
    best = period.label(slots[values.index(max(values))]["start"])
    spec = {
        "kind": "bar",
        "title": title,
        "summary": f"{title} over {period.name}: {sum(values)} in total, at most {max(values)} ({best}).",
        "x": {"field": "slot", "label": period.unit.capitalize(), "type": "category"},
        "y": {"field": key, "label": key.capitalize()},
    }
    rows = [{"slot": period.x(s["start"]), key: int(s[key])} for s in slots]
    data = json.dumps({"spec": spec, "rows": rows}, separators=(",", ":")).replace("<", "\\u003c")
    listed = f' data-list="#{releases}"' if releases else ""
    return (
        f'<ui-chart data-height="240"{listed}><figure><figcaption>{title}</figcaption>\n'
        f'<div data-ui-chart-plot></div>\n<script type="application/json">{data}</script></figure></ui-chart>'
    )


def period_releases(slots: list[dict[str, Any]], period: Period, releases: list[dict[str, str]]) -> str:
    """The releases inside the period's slots, newest first, each marked with its slot."""
    starts = [(str(s["start"]), period.x(s["start"])) for s in slots]
    items: list[str] = []
    for release in sorted(releases, key=lambda r: r["date"], reverse=True):
        when = str(release["date"])[:10]
        slot = next((x for start, x in reversed(starts) if start <= when), None)
        if slot is None:
            continue
        url = https(release.get("url"))
        name = f"{free(release['tool'])} {free(release['tag'])}"
        link = f'<a href="{esc(url)}">{name}</a>' if url else name
        items.append(f'<li data-period="{esc(slot)}">{day(release["date"])} · {link}</li>')
    if not items:
        return ""
    ident = f"released-{period.key}"
    return (
        f'<h3 id="{ident}-title">Releases, {period.name}</h3>\n'
        f'<p class="empty picked" role="status"></p>\n'
        f'<div class="period-releases" tabindex="0" role="group" aria-labelledby="{ident}-title">\n'
        f'<ul id="{ident}">{"".join(items)}</ul>\n</div>'
    )


def activity_period(slots: list[dict[str, Any]], period: Period, releases: list[dict[str, str]]) -> str:
    rows = "".join(
        f'<tr><td>{esc(period.label(s["start"]))}</td><td>{s["commits"]}</td><td>{s["releases"]}</td></tr>'
        for s in slots
    )
    listing = period_releases(slots, period, releases)
    target = f"released-{period.key}" if listing else ""
    return f"""<div class="period period-{period.key}">
<div class="charts">
{bar_chart(slots, "commits", period, target)}
{bar_chart(slots, "releases", period, target)}
</div>
{listing}
<details><summary>Data table, {period.name}</summary>
<table>
<thead><tr><th scope="col">{period.unit.capitalize()}</th><th scope="col">Commits</th>
<th scope="col">Releases</th></tr></thead>
<tbody>{rows}</tbody>
</table>
</details>
</div>"""


def activity_section(activity: dict[str, Any] | None, tools: list[dict[str, Any]]) -> str:
    if not activity:
        return ""
    shown = [p for p in PERIODS if activity.get(p.key)]
    switches = "".join(
        f'<label><input type="radio" name="period" id="period-{p.key}"{" checked" if p.key == CHECKED else ""}>'
        f"{p.name}</label>"
        for p in shown
    )
    releases = [
        {**release, "tool": str(tool.get("title") or tool["name"])}
        for tool in tools
        for release in tool.get("releases") or []
    ]
    charts = "\n".join(activity_period(activity[p.key], p, releases) for p in shown)
    return f"""
<section class="activity" aria-labelledby="activity">
<h2 id="activity">Activity</h2>
<p class="empty">All public repositories; merge commits not counted. Hover, focus or tap a bar for its number; a click
also lists that period's releases.</p>
<fieldset class="periods"><legend>Period</legend>{switches}</fieldset>
{charts}
</section>"""


def finder(tools: list[dict[str, Any]], layout_: dict[str, Any]) -> str:
    """Search and filter controls; hidden until search.js shows them."""
    kinds = sorted({str(k) for t in tools for k in t.get("kinds") or []})
    languages = sorted({str(t["language"]) for t in tools if t.get("language")})
    topics = sorted({str(tag) for t in tools for tag in t.get("tags") or []})
    names = {t["name"] for t in tools}
    packs = [p["title"] for p in layout_.get("starter", []) if names & set(p["tools"])]
    options = "".join(f'<option value="{key}">{text}</option>' for key, text in SORTS)
    return f"""<div class="finder" id="finder" role="search" aria-label="Find a project" hidden>
<p><label for="q">Search projects</label>
<input id="q" type="search" autocomplete="off" spellcheck="false" aria-describedby="keys" aria-keyshortcuts="/">
<span class="hint" id="keys">Press <kbd>/</kbd> to search, <kbd>Esc</kbd> to clear.</span></p>
<p class="sort"><label for="sort">Sort</label> <select id="sort">{options}</select></p>
<details id="filters">
<summary>Filters</summary>{filter_group("starter", "Starter pack", packs)}{filter_group("kind", "Kind", kinds)}{filter_group("lang", "Language", languages)}{
    filter_group("tag", "Topic", topics)}
</details>
<p class="result"><span id="count" role="status"></span>
<button type="button" id="clear" hidden>{mdi("close")}Clear</button></p>
</div>
<p class="empty" id="none" hidden>No project matches. Press <kbd>Esc</kbd> to see them all.</p>"""


def release_list(releases: list[dict[str, str]]) -> str:
    if not releases:
        return ""
    items = "\n".join(
        f'<li>{day(r["date"])} · <a href="{esc(https(r.get("url")) or "")}">{esc(r["tool"])} {esc(r["tag"])}</a></li>'
        for r in releases
    )
    return f"""
<section aria-labelledby="releases">
<h2 id="releases">Latest releases</h2>
<p><a class="icon-link" href="/releases.atom">{mdi("feed")}Atom feed of all releases</a></p>
<ul>
{items}
</ul>
</section>"""


def change_list(changes: list[dict[str, str]]) -> str:
    if not changes:
        return ""
    items = "\n".join(
        f'<li>{day(c["date"])} · <b>{esc(c["tool"])}</b> '
        f'<a href="{esc(https(c.get("url")) or "")}">{free(c["subject"])}</a></li>'
        for c in changes
    )
    return f"""
<section aria-labelledby="changes">
<h2 id="changes">Recent changes</h2>
<ul>
{items}
</ul>
</section>"""


def index_page(
    data: dict[str, Any], layout_: dict[str, Any], coming: list[explainers.Explainer] | None = None
) -> Page:
    tools = data["tools"]
    generated = data["generated"]
    updated = f'<time datetime="{esc(generated)}">{esc(generated[:10])} {esc(generated[11:16])} UTC</time>'
    body = f"""<h1>{BRAND} docs</h1>
<p class="lead">Guides, brand books and file-format schemas for the open-source projects of
<a href="{LAB}">{BRAND}</a>. Each project's own docs live at <code>docs.evocaslab.com/&lt;project&gt;/</code>.</p>
<p class="empty">Updated {updated} from public GitHub data and rebuilt every two hours, so a new public repository
appears here within about two hours.
See <a href="#releases">latest releases</a> and <a href="#changes">recent changes</a>.</p>
{counters(tools, data.get("activity"))}{starter_packs(tools, layout_)}{questions(tools, layout_)}
{finder(tools, layout_)}
<div id="tools">
{tool_sections(tools, layout_)}
</div>{coming_list(coming or [])}{activity_section(data.get("activity"), tools)}{release_list(data["releases"])}{change_list(data["changes"])}"""
    about = (
        f"Docs for the {BRAND} public projects: what each one does, its status and releases, with links to guides, "
        "source code and file-format schemas."
    )
    return Page("/", "index.html", f"{BRAND} docs", about, body, nav="tools", script=True, feeds=(ALL_FEED,))


def served_list(served: list[dict[str, str]]) -> str:
    if not served:
        return ""
    items = "\n".join(
        f'<li><b>{esc(s["tool"])}</b> <a href="{esc(https(s.get("url")) or "")}"><code>{esc(s["file"])}</code></a></li>'
        for s in served
    )
    return f"""
<h2>Served by a project's docs</h2>
<p>These follow the project's latest docs and may change; they have no versioned URL yet.</p>
<ul>
{items}
</ul>"""


def schemas_page(tools: list[dict[str, Any]], schemas: list[dict[str, Any]], served: list[dict[str, str]]) -> Page:
    groups: list[str] = []
    for tool in tools:
        rows = [s for s in schemas if s.get("tool") == tool["name"]]
        if not rows:
            continue
        name = esc(tool["name"])
        items = "\n".join(
            f'<tr><td>{esc(s["name"])}</td><td>{esc(s["version"])}</td>'
            f'<td><a href="{esc(https(s.get("url")) or "")}"><code>{esc(s["url"])}</code></a></td>'
            f'<td><a href="{esc(https(s.get("source")) or "")}">tagged file</a></td></tr>'
            for s in rows
        )
        groups.append(f"""<section id="{name}" aria-labelledby="{name}-schemas">
<h2 id="{name}-schemas">{name}</h2>
<table>
<thead><tr><th scope="col">Format</th><th scope="col">Version</th><th scope="col">Schema URL</th>
<th scope="col">Source</th></tr></thead>
<tbody>
{items}
</tbody>
</table>
</section>""")
    listing = "\n".join(groups) or (
        '<p class="empty">No schema has a versioned URL yet. The first one appears here when a project tags it.</p>'
    )
    body = f"""<h1>Schemas</h1>
<p class="lead">JSON Schemas (dialect 2020-12) for the file formats of the {BRAND} projects, for editors and validators.</p>
<h2>How the versions work</h2>
<ul class="rules">
<li>Every schema has one URL per version, which is also its <code>$id</code>:
<code>{SCHEMA_HOST}/&lt;project&gt;/&lt;format&gt;/&lt;major&gt;.&lt;minor&gt;.json</code>.</li>
<li>A published URL never changes. It redirects to the file at the git tag
<code>schema/&lt;format&gt;/&lt;major&gt;.&lt;minor&gt;</code> in the project's repo; a tag is never moved or deleted.</li>
<li>A file names its format and major version in a top-level key, for example <code>format: brand/1</code>.
The format version is independent of the project's own version.</li>
<li>A new minor only adds: a new optional key or value. Anything that makes a valid old file invalid or changes its
meaning is a new major; programs refuse a newer major and read older ones through <code>migrate</code>.</li>
</ul>
<h2>Published schemas</h2>
{listing}{served_list(served)}"""
    return Page(
        "/schemas/",
        "schemas/index.html",
        f"Schemas · {BRAND} docs",
        f"Versioned JSON Schemas of the {BRAND} projects for editors and validators: the published URLs and the rule "
        "that keeps each one unchanged.",
        body,
        nav="schemas",
    )


def not_found_page(tools: list[dict[str, Any]]) -> Page:
    links = "".join(
        f'<li><a href="{esc(g)}">{esc(t["name"])}</a></li>' for t in tools if (g := https(t.get("guide")))
    )
    docs = f'\n<p>Project docs:</p>\n<ul>{links}</ul>' if links else ""
    body = f"""<h1>Page not found</h1>
<p>This address has no page. The <a href="/">list of projects</a> links to every project's docs, and
<a href="/schemas/">Schemas</a> lists the published file formats.</p>{docs}"""
    return Page("/404.html", "404.html", f"Not found · {BRAND} docs", "Page not found.", body, index=False)


def sitemap(pages: list[Page], tools: list[dict[str, Any]]) -> str:
    urls = [f"{HOST}{p.path}" for p in pages if p.index]
    urls += [g for t in tools if (g := https(t.get("guide"))) and g.startswith(HOST + "/")]
    entries = "\n".join(f"  <url><loc>{esc(u)}</loc></url>" for u in urls)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{entries}\n</urlset>\n"
    )


def llms_txt(tools: list[dict[str, Any]], schemas: list[dict[str, Any]]) -> str:
    lines = [
        f"# {BRAND} docs",
        "",
        f"> Docs for the open-source projects of {BRAND} ({LAB}): one guide per project at "
        "https://docs.evocaslab.com/<project>/, brand books, and versioned JSON Schemas at "
        "https://schemas.evocaslab.com/<project>/<format>/<major>.<minor>.json (immutable, one git tag each).",
        "",
        "## Projects",
        "",
    ]
    for tool in tools:
        target = https(tool.get("guide")) or https(tool.get("repo")) or HOST + "/"
        lines.append(f"- [{tool['name']}]({target}): {tool['description']}")
    lines += ["", "## Schemas", ""]
    lines += [f"- [{s['tool']} {s['name']} {s['version']}]({s['url']})" for s in schemas] or [
        f"- [Schemas page]({HOST}/schemas/): none published yet",
    ]
    return "\n".join(lines) + "\n"


def robots_txt() -> str:
    # Open-source docs: search, AI input and training allowed, stated as content signals (HQ public-site-root-files).
    return (
        "User-agent: *\n"
        "Content-Signal: search=yes, ai-input=yes, ai-train=yes\n"
        "Allow: /\n\n"
        f"Sitemap: {HOST}/sitemap.xml\n"
    )


def security_txt(now: datetime) -> str:
    """RFC 9116 file; Expires 180 days after the build, so every deploy renews it."""
    expires = (now + timedelta(days=180)).strftime("%Y-%m-%dT00:00:00.000Z")
    return (
        f"Contact: {SECURITY_CONTACT}\n"
        f"Expires: {expires}\n"
        "Preferred-Languages: en\n"
        f"Canonical: {HOST}/.well-known/security.txt\n"
        f"Policy: {SECURITY_POLICY}\n"
    )


def tools_json(data: dict[str, Any], layout_: dict[str, Any]) -> str:
    """The same tools in the same groups as the front page, for other readers (the organisation profile README)."""
    keys = ("name", "title", "description", "repo", "guide", "release", "release_url", "released_at")
    found = [
        {"id": key, "title": title, "tools": [{k: tool.get(k) for k in keys} for tool in members]}
        for key, title, members in sections(data["tools"], layout_)
    ]
    return json.dumps({"generated": data.get("generated"), "sections": found}, indent=1, ensure_ascii=False) + "\n"


def moved_page(to: str) -> str:
    """The page left at an old address: GitHub Pages sends no redirect, so a meta refresh and rel=canonical do."""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Moved · {BRAND} docs</title>
<meta http-equiv="refresh" content="0; url={esc(to)}">
<link rel="canonical" href="{HOST}{esc(to)}">
</head>
<body>
<p>This page moved to <a href="{esc(to)}">{HOST}{esc(to)}</a>.</p>
{BEACON}
</body>
</html>
"""


def moves(tools: list[dict[str, Any]]) -> dict[str, str]:
    """File under OUT -> where it sends the reader. /projects/ itself is the front page's list."""
    return {"projects/index.html": "/"} | {f"{old_path(t).lstrip('/')}index.html": tool_path(t) for t in tools}


def build(data_file: Path, out: Path, now: datetime | None = None) -> None:
    data: dict[str, Any] = json.loads(data_file.read_text(encoding="utf-8"))
    # The "tool" kind (it installs a command) is shown as "cli": the site calls its entries projects.
    for tool in data["tools"]:
        tool["kinds"] = ["cli" if kind == "tool" else kind for kind in tool.get("kinds") or []]
    tools: list[dict[str, Any]] = data["tools"]
    schemas: list[dict[str, Any]] = data["schemas"]
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    hand = load_layout(HERE / "site.toml")
    intros = explainers.load(HERE / "explainers")
    names = {t["name"] for t in tools}
    for tool in tools:
        tool["intro"] = tool["name"] in intros
    coming = [i for i in intros.values() if i.name not in names]
    pages = [
        index_page(data, hand, coming),
        *map(coming_page, coming),
        schemas_page(tools, schemas, data["served_schemas"]),
        not_found_page(tools),
    ]
    texts = hand.get("text", {})
    cards = out / CARDS
    draw_cards([card_job(t, texts.get(t["name"])) for t in tools], cards)
    pages += [tool_page(t, texts.get(t["name"]), cards / f"{t['name']}.png", intros.get(t["name"])) for t in tools]
    for page in pages:
        target = out / page.file
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(layout(page), encoding="utf-8")
    for file, to in moves(tools).items():
        (out / file).parent.mkdir(parents=True, exist_ok=True)
        (out / file).write_text(moved_page(to), encoding="utf-8")
    (out / "vendor").mkdir()
    for name in STATIC:
        shutil.copy(HERE / "static" / name, out / name)
    shutil.copy(HERE / "CNAME", out / "CNAME")
    (out / "logos").mkdir()
    for tool in tools:
        for key, suffix in (("mark", ""), ("mark_animated", "-animated")):
            if svg := tool.get(key):
                served = served_mark(svg, animated=key == "mark_animated")
                (out / "logos" / f"{tool['name']}{suffix}.svg").write_text(served, encoding="utf-8")
    for folder, make in (("badges", badge_svg), ("qr", qr_svg)):
        (out / folder).mkdir()
        for tool in tools:
            (out / folder / f"{tool['name']}.svg").write_text(make(tool), encoding="utf-8")
    for name, feed in feeds(tools, data["generated"]).items():
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        (out / name).write_text(feed, encoding="utf-8")
    (out / "tools.json").write_text(tools_json(data, hand), encoding="utf-8")
    (out / "robots.txt").write_text(robots_txt(), encoding="utf-8")
    (out / "sitemap.xml").write_text(sitemap(pages, tools), encoding="utf-8")
    (out / "llms.txt").write_text(llms_txt(tools, schemas), encoding="utf-8")
    (out / ".well-known").mkdir()
    (out / ".well-known" / "security.txt").write_text(security_txt(now or datetime.now(UTC)), encoding="utf-8")


_HEAD_FIRST = re.compile(r"<head>\s*<meta http-equiv=\"Content-Security-Policy\" content=\"([^\"]*)\">")
_CANONICAL = re.compile(r'<link rel="canonical" href="https://docs\.evocaslab\.com/[^"]*">')
_NOINDEX = '<meta name="robots" content="noindex">'
_RESOURCE = re.compile(
    r"""\ssrc(?:set)?=["']([^"']*)["']|<link\s(?![^>]*rel="canonical")[^>]*href=["']([^"']*)["']""",
)
_OUTSIDE = re.compile(r"url\(\s*['\"]?(?!#)|@import", re.IGNORECASE)


def svg_problem(text: str) -> str | None:
    """Why an SVG from a tool's repo may not be served from the docs origin, else None."""
    if "<!DOCTYPE" in text or "<!ENTITY" in text or "<?xml-stylesheet" in text:
        return "a DOCTYPE, entity or stylesheet instruction"
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return "not well-formed XML"
    if root.tag != "{http://www.w3.org/2000/svg}svg":
        return "not an SVG"
    for element in root.iter():
        tag = element.tag.rsplit("}", 1)[-1].lower()
        # <a> is refused too: opened on its own an SVG is a document of this origin, and a link can carry a script URL.
        if tag in ("script", "foreignobject", "iframe", "handler", "listener", "a"):
            return f"a <{tag}> element"
        for key, value in element.attrib.items():
            attribute = key.rsplit("}", 1)[-1].lower()
            if attribute == "attributename" and value.rsplit(":", 1)[-1].strip().lower() in ("href", "src"):
                return "an animation of a link"
            if attribute.startswith("on"):
                return f"the event handler {attribute}"
            if attribute in ("href", "src") and not value.startswith("#"):
                return f"a reference to {value}"
            if _OUTSIDE.search(value):
                return "a reference outside the file"
        if tag == "style" and (_OUTSIDE.search(element.text or "") or "\\" in (element.text or "")):
            return "a style that loads something"
    return None


ATOM = "{http://www.w3.org/2005/Atom}"


def feed_problem(text: str) -> str | None:
    """Why a feed is not valid Atom (the parts RFC 4287 requires), else None."""
    try:
        root = ET.fromstring(text.encode("utf-8"))
    except ET.ParseError:
        return "not well-formed XML"
    if root.tag != f"{ATOM}feed" or root.find(f"{ATOM}author") is None:
        return "not an Atom feed with an author"
    entries = root.findall(f"{ATOM}entry")
    for element in (root, *entries):
        for required in ("id", "title", "updated"):
            if not element.findtext(f"{ATOM}{required}"):
                return f"an element without {required}"
    ids = [e.findtext(f"{ATOM}id") for e in entries]
    return "two entries with one id" if len(ids) != len(set(ids)) else None


class _Head(HTMLParser):
    """The metadata of a page: its meta tags by property or name, its canonical and whether it only redirects."""

    def __init__(self) -> None:
        super().__init__()
        self.meta: dict[str, str] = {}
        self.canonical = ""
        self.redirect = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        found = {key: value or "" for key, value in attrs}
        if tag == "meta":
            if key := found.get("property") or found.get("name"):
                self.meta[key] = found.get("content", "")
            self.redirect = self.redirect or found.get("http-equiv") == "refresh"
        elif tag == "link" and found.get("rel") == "canonical":
            self.canonical = found.get("href", "")


def png_size(data: bytes) -> tuple[int, int] | None:
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or data[12:16] != b"IHDR":
        return None
    return int.from_bytes(data[16:20]), int.from_bytes(data[20:24])


def social_problems(text: str, out: Path) -> list[str]:
    """What a page's link preview lacks. A noindex page and a redirect to another page need none."""
    head = _Head()
    head.feed(text)
    if head.redirect or "noindex" in head.meta.get("robots", ""):
        return []
    meta = head.meta
    problems = [f"no {key}" for key in SOCIAL_TAGS if not meta.get(key)]
    low, high = DESCRIPTION_LENGTH
    for key in ("description", "og:description", "twitter:description"):
        if not low <= (length := len(meta.get(key, ""))) <= high:
            problems.append(f"{key} has {length} characters, not {low} to {high}")
    if meta.get("og:url") and meta["og:url"] != head.canonical:
        problems.append(f"og:url {meta['og:url']} differs from the canonical {head.canonical or '(none)'}")
    for key in ("og:image", "twitter:image"):
        if not (url := meta.get(key)):
            continue
        image = out / urlsplit(url).path.lstrip("/")
        if not url.startswith(f"{HOST}/") or not image.is_file():
            problems.append(f"{key} {url} is not a file of this site")
            continue
        data = image.read_bytes()
        declared = (meta.get("og:image:width"), meta.get("og:image:height"))
        if png_size(data) != CARD_SIZE or declared != tuple(map(str, CARD_SIZE)):
            problems.append(f"{key}: the card and its tags are not {CARD_SIZE[0]} x {CARD_SIZE[1]} PNG")
        if len(data) >= CARD_LIMIT:
            problems.append(f"{key}: the card is {len(data)} bytes, at most {CARD_LIMIT - 1}")
    return problems


def card_problems(out: Path) -> list[str]:
    """Every project page shows its own card: og/<name>.png, unlike every other project's."""
    problems: list[str] = []
    seen: dict[bytes, str] = {}
    for page in sorted(out.glob("projects/*/index.html")):
        name = page.parent.name
        head = _Head()
        head.feed(page.read_text(encoding="utf-8"))
        if head.redirect:
            continue
        path = f"/{CARDS}/{name}.png"
        if any(urlsplit(head.meta.get(key, "")).path != path for key in ("og:image", "twitter:image")):
            problems.append(f"projects/{name}/: its card is not {path}")
            continue
        card = out / path.lstrip("/")
        if card.is_file() and (other := seen.setdefault(sha256(card.read_bytes()).digest(), name)) != name:
            problems.append(f"projects/{name}/: the same card as projects/{other}/")
    return problems


def check(out: Path) -> list[str]:
    problems = card_problems(out)
    if not (out / "releases.atom").is_file():
        problems.append(f"{out}: releases.atom is missing")
    for feed in sorted(out.rglob("*.atom")):
        if why := feed_problem(feed.read_text(encoding="utf-8")):
            problems.append(f"{feed.relative_to(out)}: {why}")
    pages = sorted(out.rglob("*.html"))
    if not pages:
        problems.append(f"{out}: no HTML page")
    for page in pages:
        where = page.relative_to(out)
        text = page.read_text(encoding="utf-8")
        head = _HEAD_FIRST.search(text)
        charted = where.as_posix() == "index.html" and "<ui-chart" in text
        if not head or head.group(1) != (CHART_CSP if charted else CSP):
            problems.append(f"{where}: the CSP meta tag is missing, changed or not first in <head>")
        if not _CANONICAL.search(text) and _NOINDEX not in text:
            problems.append(f"{where}: neither rel=canonical on {HOST} nor noindex")
        problems += [f"{where}: {why}" for why in social_problems(text, out)]
        if text.count(BEACON) != 1 or f"{BEACON}\n</body>" not in text:
            problems.append(f"{where}: the analytics beacon is missing, changed, repeated or not last in <body>")
        scripted = where.as_posix() == "index.html" or where.parts[0] == "projects"
        # What is left after the scripts a page may load.
        scanned = text.replace(BEACON, "", 1)
        scanned = scanned.replace(SCRIPT, "", 1) if scripted else scanned
        if charted:
            scanned = CHART_DATA.sub("", scanned.replace(CHART_SCRIPT, "", 1))
        problems += [
            f"{where}: {link['url']} does not open in a new tab"
            for link in _LINK.finditer(text)
            if outside(link["url"]) and NEW_TAB not in link["attrs"]
        ]
        if re.search(r"<script|<style|\sstyle=|\son[a-z]+=", scanned, re.IGNORECASE):
            problems.append(f"{where}: inline script, style or event handler")
        for m in _RESOURCE.finditer(scanned):
            url = m.group(1) or m.group(2)
            if not url.startswith("/") or url.startswith("//"):
                problems.append(f"{where}: resource {url} is not served from this site")
    for logo in sorted(out.glob("logos/*.svg")):
        if why := svg_problem(logo.read_text(encoding="utf-8")):
            problems.append(f"{logo.relative_to(out)}: {why}")
    # The badges and QR codes are drawn by this build, yet pass the same check as a mark from a tool's repo.
    for drawn in sorted([*out.glob("badges/*.svg"), *out.glob("qr/*.svg")]):
        if why := svg_problem(drawn.read_text(encoding="utf-8")):
            problems.append(f"{drawn.relative_to(out)}: {why}")
    for page in sorted(out.glob("projects/*/index.html")):
        name = page.parent.name
        for path in (f"badges/{name}.svg", f"qr/{name}.svg"):
            if not (out / path).is_file():
                problems.append(f"{page.relative_to(out)}: {path} is missing")
    required = ("404.html", "robots.txt", "sitemap.xml", "llms.txt", "CNAME", ".well-known/security.txt", *STATIC)
    for name in required:
        if not (out / name).is_file():
            problems.append(f"{out}: {name} is missing")
    security = out / ".well-known" / "security.txt"
    if security.is_file():
        fields = dict(
            line.split(": ", 1) for line in security.read_text(encoding="utf-8").splitlines() if ": " in line
        )
        if "Contact" not in fields or "Expires" not in fields:
            problems.append(f"{security}: Contact or Expires is missing")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=HERE / "_site", help="output directory (default _site)")
    parser.add_argument("--check-only", type=Path, metavar="DIR", help="only check a built site")
    parser.add_argument("--data", type=Path, help="data file from collect.py (needed to build)")
    args = parser.parse_args()
    out: Path = args.check_only or args.out
    if args.check_only is None:
        if args.data is None:
            parser.error("--data is required to build")
        build(args.data, out)
    problems = check(out)
    for line in problems:
        print(f"build: {line}", file=sys.stderr)
    if problems:
        return 1
    print(f"build: {out} ok ({len(list(out.rglob('*.html')))} pages)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
