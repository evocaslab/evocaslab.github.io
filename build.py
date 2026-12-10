#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Build the docs.evocaslab.com root site from the data collect.py wrote, then check it.

Usage:
    python3 build.py --data data.json [--out _site]   build into OUT and run the checks (CI: pages.yml)
    python3 build.py --check-only DIR                 only check an already built DIR

Standard library only, no network.

Every page gets the same meta Content-Security-Policy first in <head> (GitHub Pages cannot send headers); every
indexable page gets a rel=canonical on https://docs.evocaslab.com (the 404 page gets noindex and no canonical). The
check fails on a page without them, on any <script> other than the front page's /vendor/ui.js and /search.js, on a <style> element, a
style= attribute or an event handler, on a resource (src=, srcset=, <link href=) that is not served from this site, and
on a copied mark (logos/*.svg) that could run script or load anything.

Both scripts are progressive enhancement: the page is complete without them, and their controls stay hidden. How the
cards are grouped, pinned and ordered is in site.toml.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
import tomllib
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
HOST = "https://docs.evocaslab.com"
LAB = "https://evocaslab.com"
BRAND = "EvoCASLab"
SCHEMA_HOST = "https://schemas.evocaslab.com"
SECURITY_CONTACT = "mailto:security@evocaslab.com"
SECURITY_POLICY = "https://github.com/evocaslab/.github/blob/main/SECURITY.md"
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'; "
    "upgrade-insecure-requests"
)
# vendor/ is the framework-free static layer of evocaslab/ui (static/vendor/README.md): the copy button.
STATIC = ("vendor/ui.css", "style.css", "vendor/ui.js", "search.js", "mark-default.svg", "favicon.svg", "favicon.ico")
# The only scripts a page may load, and only the front page.
SCRIPT = '<script src="/vendor/ui.js" defer></script>\n<script src="/search.js" defer></script>'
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


def esc(text: object) -> str:
    return html.escape(str(text), quote=True)


def free(text: object) -> str:
    """Escape free text from GitHub; "=" too, so a quoted "onload=..." does not read as an event handler."""
    return esc(text).replace("=", "&#61;")


def day(stamp: str) -> str:
    return f'<time datetime="{esc(stamp)}">{esc(stamp[:10])}</time>'


def https(url: object) -> str | None:
    """An https URL from the data, else None (a value that is not one never reaches an href)."""
    return url if isinstance(url, str) and url.startswith("https://") and '"' not in url else None


def layout(page: Page) -> str:
    def nav_link(key: str, href: str, label: str) -> str:
        current = ' aria-current="page"' if page.nav == key else ""
        return f'<li><a href="{href}"{current}>{label}</a></li>'

    head_meta = (
        f'<link rel="canonical" href="{HOST}{page.path}">'
        if page.index
        else '<meta name="robots" content="noindex">'
    )
    script = f"\n{SCRIPT}" if page.script else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="strict-origin-when-cross-origin">
<meta name="color-scheme" content="light dark">
<title>{esc(page.title)}</title>
<meta name="description" content="{esc(page.description)}">
{head_meta}
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/vendor/ui.css">
<link rel="stylesheet" href="/style.css">{script}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="site-header">
<a class="home" href="/"><img src="/favicon.svg" alt="" width="28" height="28"><span>{BRAND} <b>docs</b></span></a>
<nav aria-label="Site">
<ul>
{nav_link("tools", "/", "Tools")}
{nav_link("schemas", "/schemas/", "Schemas")}
<li><a href="https://github.com/evocaslab">GitHub</a></li>
<li><a href="{LAB}">evocaslab.com</a></li>
</ul>
</nav>
</header>
<main id="main">
{page.body}
</main>
<footer class="site-footer">
<p>Docs for the public tools of <a href="{LAB}">{BRAND}</a> ·
<a href="/llms.txt">llms.txt</a> · <a href="/.well-known/security.txt">Security</a> ·
<a href="https://github.com/evocaslab/evocaslab.github.io">Source</a></p>
<p>Texts CC BY 4.0; the {BRAND} name and logo are not licensed. No cookies, no trackers.</p>
</footer>
</body>
</html>
"""


def chip(css: str, url: str | None, text: str) -> str:
    """A status label; a link where there is somewhere to go."""
    inner = f'<a href="{esc(url)}">{esc(text)}</a>' if url else f"<span>{esc(text)}</span>"
    return f'<li class="{css}">{inner}</li>'


def status_chips(tool: dict[str, Any]) -> str:
    """Status line of a card: release and docs state, from the collected facts only."""
    chips: list[str] = []
    release, tag = tool.get("release"), tool.get("tag")
    released = https(tool.get("release_url"))
    if isinstance(release, str) and release:
        chips.append(chip("ok", released, f"Released {release}"))
    elif isinstance(tag, str) and tag:
        chips.append(chip("ok", released, f"Tagged {tag}"))
    else:
        chips.append(chip("pending", None, "No release yet"))
    repo = https(tool.get("repo"))
    if guide := https(tool.get("guide")):
        chips.append(chip("ok", guide, "Docs live"))
    else:
        chips.append(chip("pending", f"{repo}#readme" if repo else None, "Docs in the README"))
    return f'<ul class="status" aria-label="Status">{"".join(chips)}</ul>'


def icon(tag: str) -> str:
    path = ICONS[ICON_OF.get(tag.lower(), "tag")]
    return f'<svg class="icon" viewBox="0 0 16 16" aria-hidden="true" focusable="false"><path d="{path}"/></svg>'


def mark_image(tool: dict[str, Any]) -> str:
    """The tool's mark: the animated one where there is one, the still one under reduced motion."""
    name = esc(tool["name"])
    still = f"/logos/{name}.svg" if tool.get("mark") else "/mark-default.svg"
    shown = f"/logos/{name}-animated.svg" if tool.get("mark_animated") else still
    # A mark with no dark colours of its own gets a light plate on a dark page (style.css).
    svg = str(tool.get("mark_animated") or tool.get("mark") or "")
    css = "mark" if not svg or "prefers-color-scheme" in svg else "mark light-only"
    image = f'<img class="{css}" src="{shown}" alt="" width="48" height="48">'
    if shown == still:
        return image
    return f'<picture><source media="(prefers-reduced-motion: reduce)" srcset="{still}">{image}</picture>'


def fact_list(tool: dict[str, Any]) -> str:
    """Public numbers of a tool; a zero or unknown one is not shown."""
    facts: list[str] = []
    repo = https(tool.get("repo"))
    if repo and (stars := int(tool.get("stars") or 0)):
        # The repo page, not /stargazers: GitHub answers 404 there to a visitor who is not signed in.
        facts.append(f'<li><a href="{esc(repo)}">{stars} {"star" if stars == 1 else "stars"}</a></li>')
    if repo and (state := tool.get("ci")) in ("passing", "failing"):
        facts.append(f'<li class="{state}"><a href="{esc(repo)}/actions">CI {state}</a></li>')
    if licence := tool.get("license"):
        text = f"{esc(licence)} licence"
        if url := https(tool.get("license_url")):
            text = f'<a href="{esc(url)}">{text}</a>'
        facts.append(f"<li>{text}</li>")
    for entry in tool.get("downloads") or []:
        if url := https(entry.get("url")):
            period = "" if entry["registry"] == "crates.io" else " last month"
            noun = "download" if entry["count"] == 1 else "downloads"
            text = f"{int(entry['count']):,} {noun} on {entry['registry']}{period}"
            facts.append(f'<li><a href="{esc(url)}">{esc(text)}</a></li>')
    return f'\n<ul class="facts" aria-label="Numbers">{"".join(facts)}</ul>' if facts else ""


def label(kind: str, value: str) -> str:
    """A kind, language or topic of a card. Plain text; search.js makes it a button that filters by it."""
    return f'<li data-filter="{kind}" data-value="{free(value)}">{icon(value)}{esc(value)}</li>'


def card_details(tool: dict[str, Any]) -> str:
    """Install command and the latest release's first line, folded; the copy button is evocaslab/ui's ui-copy."""
    parts: list[str] = []
    if command := str(tool.get("install") or ""):
        parts.append(
            f'<p class="install"><code>{free(command)}</code>\n<ui-copy data-text="{free(command)}">'
            '<button type="button"><span data-when="idle">Copy</span>'
            '<span data-when="copied" role="status">Copied</span>'
            '<span data-when="failed" role="status">Copy failed</span></button></ui-copy></p>'
        )
    if note := str(tool.get("release_note") or ""):
        when = str(tool.get("released_at") or "")
        parts.append(f"<p><b>{free(tool.get('release') or '')}</b> ({day(when)}): {free(note)}</p>")
    if not parts:
        return ""
    head = "Install" if command else "Latest release"
    head += " and latest release" if command and len(parts) > 1 else ""
    return f'\n<details class="more"><summary>{head}</summary>\n{"".join(parts)}\n</details>'


def tool_card(tool: dict[str, Any], order: int = 0, starters: tuple[tuple[str, str], ...] = ()) -> str:
    name = esc(tool["name"])
    title = str(tool.get("title") or tool["name"])
    language = str(tool.get("language") or "")
    topics = [str(t) for t in tool.get("tags") or []]
    links: list[str] = []
    if guide := https(tool.get("guide")):
        links.append(f'<li><a href="{esc(guide)}">Docs</a></li>')
    if brand := https(tool.get("brand_book")):
        links.append(f'<li><a href="{esc(brand)}">Brand book</a></li>')
    count = int(tool.get("schemas") or 0)
    if count:
        noun = "schema" if count == 1 else "schemas"
        links.append(f'<li><a href="/schemas/#{name}">{count} {noun}</a></li>')
    if repo := https(tool.get("repo")):
        links.append(f'<li><a href="{esc(repo)}">Source on GitHub</a></li>')
    kinds = [str(k) for k in tool.get("kinds") or []]
    kind_items = "".join(label("kind", k) for k in kinds)
    kind_list = f'\n<ul class="tags" aria-label="Kind">{kind_items}</ul>' if kinds else ""
    tags = (label("lang", language) if language else "") + "".join(label("tag", t) for t in topics)
    tag_list = f'\n<ul class="tags" aria-label="Language and topics">{tags}</ul>' if tags else ""
    repo_name = f'\n<p class="repo-name"><code>{name}</code></p>' if title != tool["name"] else ""
    searched = " ".join([title, str(tool["name"]), str(tool["description"]), language, *kinds, *topics]).lower()
    starter_items = "".join(label("starter", title_) for _, title_ in starters)
    starter_list = f'\n<ul class="tags" aria-label="Starter pack">{starter_items}</ul>' if starters else ""
    downloads = sum(int(d["count"]) for d in tool.get("downloads") or [])
    return f"""<article class="tool-card" id="{name}" aria-labelledby="{name}-title" data-search="{free(searched)}"
data-kind="{free(" ".join(kinds))}" data-lang="{free(language)}" data-tags="{free(" ".join(topics))}"
data-starter="{free("|".join(t for _, t in starters))}" data-order="{order}" data-name="{free(title.lower())}"
data-released="{free(tool.get("released_at") or "")}" data-active="{free(tool.get("active_at") or "")}"
data-stars="{int(tool.get("stars") or 0)}" data-downloads="{downloads}">
<div class="card-head">
{mark_image(tool)}
<div>
<h3 id="{name}-title">{free(title)}</h3>{repo_name}{kind_list}
</div>
</div>
{status_chips(tool)}{fact_list(tool)}
<p>{free(tool["description"])}</p>
<ul class="links" aria-label="{name} links">{"".join(links)}</ul>{card_details(tool)}{starter_list}{tag_list}
</article>"""


def filter_group(kind: str, legend: str, values: list[str]) -> str:
    if not values:
        return ""
    buttons = "".join(
        f'<button type="button" data-filter="{kind}" data-value="{free(v)}" aria-pressed="false">'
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
            cards.append(tool_card(tool, order, packs))
            order += 1
        out.append(
            f'<section class="group" aria-labelledby="group-{key}">\n<h2 id="group-{key}">{esc(title)}</h2>\n'
            f'<div class="tools">\n{chr(10).join(cards)}\n</div>\n</section>'
        )
    return "\n".join(out) or "<p>No public tool yet.</p>"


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


def bar_chart(weeks: list[dict[str, Any]], key: str, title: str) -> str:
    """One series per chart and one axis: a bar per week, its value in a tooltip, the peak and the last one labelled."""
    values = [int(w[key]) for w in weeks]
    top = max(values) or 1
    width, base, tall = 360, 112, 92
    step = width / len(values)
    bars: list[str] = []
    for i, (week, value) in enumerate(zip(weeks, values, strict=True)):
        x, w = i * step + 1, step - 2
        h = max(value * tall / top, 2) if value else 0
        tip = f"<title>Week from {esc(week['start'])}: {value} {key}</title>"
        r = min(4.0, h, w / 2)
        if h:
            bars.append(
                f'<path class="bar" d="M{x:.1f} {base}v{r - h:.1f}q0 {-r:.1f} {r:.1f} {-r:.1f}h{w - 2 * r:.1f}'
                f'q{r:.1f} 0 {r:.1f} {r:.1f}v{h - r:.1f}z">{tip}</path>'
            )
        else:
            bars.append(f'<rect class="none" x="{x:.1f}" y="{base - 1}" width="{w:.1f}" height="1">{tip}</rect>')
        if value and (i == values.index(max(values)) or i == len(values) - 1):
            bars.append(f'<text x="{x + w / 2:.1f}" y="{base - h - 5:.1f}" text-anchor="middle">{value}</text>')
    peak = weeks[values.index(max(values))]["start"]
    summary = (
        f"{title} over {len(values)} weeks: {sum(values)} in total, at most {max(values)} in the week from {peak}, "
        f"{values[-1]} in the last 7 days."
    )
    return (
        f'<figure><figcaption>{title}</figcaption>\n'
        f'<svg class="chart" viewBox="0 0 {width} 132" role="img" aria-label="{esc(summary)}">'
        f'<line x1="0" y1="{base}" x2="{width}" y2="{base}"/>{"".join(bars)}'
        f'<text x="0" y="128">{esc(weeks[0]["start"])}</text>'
        f'<text x="{width}" y="128" text-anchor="end">{esc(weeks[-1]["start"])}</text></svg>\n</figure>'
    )


def activity_section(activity: dict[str, Any] | None) -> str:
    if not activity:
        return ""
    weeks = activity["weeks"]
    rows = "".join(
        f'<tr><td>{day(w["start"])}</td><td>{w["commits"]}</td><td>{w["releases"]}</td></tr>' for w in weeks
    )
    return f"""
<section aria-labelledby="activity">
<h2 id="activity">Activity, last {len(weeks)} weeks</h2>
<p class="empty">All public repositories; merge commits not counted.</p>
<div class="charts">
{bar_chart(weeks, "commits", "Commits per week")}
{bar_chart(weeks, "releases", "Releases per week")}
</div>
<details><summary>Data table</summary>
<table>
<thead><tr><th scope="col">Week from</th><th scope="col">Commits</th><th scope="col">Releases</th></tr></thead>
<tbody>{rows}</tbody>
</table>
</details>
</section>"""


def finder(tools: list[dict[str, Any]], layout_: dict[str, Any]) -> str:
    """Search and filter controls; hidden until search.js shows them."""
    kinds = sorted({str(k) for t in tools for k in t.get("kinds") or []})
    languages = sorted({str(t["language"]) for t in tools if t.get("language")})
    topics = sorted({str(tag) for t in tools for tag in t.get("tags") or []})
    names = {t["name"] for t in tools}
    packs = [p["title"] for p in layout_.get("starter", []) if names & set(p["tools"])]
    options = "".join(f'<option value="{key}">{text}</option>' for key, text in SORTS)
    return f"""<div class="finder" id="finder" role="search" aria-label="Find a tool" hidden>
<p><label for="q">Search tools</label>
<input id="q" type="search" autocomplete="off" spellcheck="false" aria-describedby="keys" aria-keyshortcuts="/">
<span class="hint" id="keys">Press <kbd>/</kbd> to search, <kbd>Esc</kbd> to clear.</span></p>
<p class="sort"><label for="sort">Sort</label> <select id="sort">{options}</select></p>
<details id="filters">
<summary>Filters</summary>{filter_group("starter", "Starter pack", packs)}{filter_group("kind", "Kind", kinds)}{filter_group("lang", "Language", languages)}{
    filter_group("tag", "Topic", topics)}
</details>
<p class="result"><span id="count" role="status"></span>
<button type="button" id="clear" hidden>Clear</button></p>
</div>
<p class="empty" id="none" hidden>No tool matches. Press <kbd>Esc</kbd> to see them all.</p>"""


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


def index_page(data: dict[str, Any], layout_: dict[str, Any]) -> Page:
    tools = data["tools"]
    generated = data["generated"]
    updated = f'<time datetime="{esc(generated)}">{esc(generated[:10])} {esc(generated[11:16])} UTC</time>'
    body = f"""<h1>{BRAND} docs</h1>
<p class="lead">Guides, brand books and file-format schemas for the open-source tools of
<a href="{LAB}">{BRAND}</a>. Each tool's own docs live at <code>docs.evocaslab.com/&lt;tool&gt;/</code>.</p>
<p class="empty">Updated {updated} from public GitHub data; rebuilt every six hours.
See <a href="#releases">latest releases</a> and <a href="#changes">recent changes</a>.</p>
{counters(tools, data.get("activity"))}{starter_packs(tools, layout_)}
{finder(tools, layout_)}
<div id="tools">
{tool_sections(tools, layout_)}
</div>{activity_section(data.get("activity"))}{release_list(data["releases"])}{change_list(data["changes"])}"""
    return Page("/", "index.html", f"{BRAND} docs", f"Docs for the {BRAND} public tools.", body, nav="tools", script=True)


def served_list(served: list[dict[str, str]]) -> str:
    if not served:
        return ""
    items = "\n".join(
        f'<li><b>{esc(s["tool"])}</b> <a href="{esc(https(s.get("url")) or "")}"><code>{esc(s["file"])}</code></a></li>'
        for s in served
    )
    return f"""
<h2>Served by a tool's docs</h2>
<p>These follow the tool's latest docs and may change; they have no versioned URL yet.</p>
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
        '<p class="empty">No schema has a versioned URL yet. The first one appears here when a tool tags it.</p>'
    )
    body = f"""<h1>Schemas</h1>
<p class="lead">JSON Schemas (dialect 2020-12) for the file formats of the {BRAND} tools, for editors and validators.</p>
<h2>How the versions work</h2>
<ul class="rules">
<li>Every schema has one URL per version, which is also its <code>$id</code>:
<code>{SCHEMA_HOST}/&lt;tool&gt;/&lt;format&gt;/&lt;major&gt;.&lt;minor&gt;.json</code>.</li>
<li>A published URL never changes. It redirects to the file at the git tag
<code>schema/&lt;format&gt;/&lt;major&gt;.&lt;minor&gt;</code> in the tool's repo; a tag is never moved or deleted.</li>
<li>A file names its format and major version in a top-level key, for example <code>format: brand/1</code>.
The format version is independent of the tool's own version.</li>
<li>A new minor only adds: a new optional key or value. Anything that makes a valid old file invalid or changes its
meaning is a new major; tools refuse a newer major and read older ones through <code>migrate</code>.</li>
</ul>
<h2>Published schemas</h2>
{listing}{served_list(served)}"""
    return Page(
        "/schemas/",
        "schemas/index.html",
        f"Schemas · {BRAND} docs",
        f"Versioned JSON Schemas of the {BRAND} tools and the rule for their URLs.",
        body,
        nav="schemas",
    )


def not_found_page(tools: list[dict[str, Any]]) -> Page:
    links = "".join(
        f'<li><a href="{esc(g)}">{esc(t["name"])}</a></li>' for t in tools if (g := https(t.get("guide")))
    )
    docs = f'\n<p>Tool docs:</p>\n<ul>{links}</ul>' if links else ""
    body = f"""<h1>Page not found</h1>
<p>This address has no page. The <a href="/">list of tools</a> links to every tool's docs, and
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
        f"> Docs for the open-source tools of {BRAND} ({LAB}): one guide per tool at "
        "https://docs.evocaslab.com/<tool>/, brand books, and versioned JSON Schemas at "
        "https://schemas.evocaslab.com/<tool>/<format>/<major>.<minor>.json (immutable, one git tag each).",
        "",
        "## Tools",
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


def build(data_file: Path, out: Path, now: datetime | None = None) -> None:
    data: dict[str, Any] = json.loads(data_file.read_text(encoding="utf-8"))
    tools: list[dict[str, Any]] = data["tools"]
    schemas: list[dict[str, Any]] = data["schemas"]
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    pages = [index_page(data, load_layout(HERE / "site.toml")), schemas_page(tools, schemas, data["served_schemas"]), not_found_page(tools)]
    for page in pages:
        target = out / page.file
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(layout(page), encoding="utf-8")
    (out / "vendor").mkdir()
    for name in STATIC:
        shutil.copy(HERE / "static" / name, out / name)
    shutil.copy(HERE / "CNAME", out / "CNAME")
    (out / "logos").mkdir()
    for tool in tools:
        for key, suffix in (("mark", ""), ("mark_animated", "-animated")):
            if svg := tool.get(key):
                (out / "logos" / f"{tool['name']}{suffix}.svg").write_text(svg, encoding="utf-8")
    (out / "robots.txt").write_text(robots_txt(), encoding="utf-8")
    (out / "sitemap.xml").write_text(sitemap(pages, tools), encoding="utf-8")
    (out / "llms.txt").write_text(llms_txt(tools, schemas), encoding="utf-8")
    (out / ".well-known").mkdir()
    (out / ".well-known" / "security.txt").write_text(security_txt(now or datetime.now(UTC)), encoding="utf-8")


_HEAD_FIRST = re.compile(r"<head>\s*<meta http-equiv=\"Content-Security-Policy\" content=\"([^\"]*)\">")
_CANONICAL = re.compile(r'<link rel="canonical" href="https://docs\.evocaslab\.com/[^"]*">')
_NOINDEX = '<meta name="robots" content="noindex">'
_RESOURCE = re.compile(r'\ssrc(?:set)?="([^"]*)"|<link\s(?![^>]*rel="canonical")[^>]*href="([^"]*)"')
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
        if tag in ("script", "foreignobject", "iframe", "handler", "listener"):
            return f"a <{tag}> element"
        for key, value in element.attrib.items():
            attribute = key.rsplit("}", 1)[-1].lower()
            if attribute.startswith("on"):
                return f"the event handler {attribute}"
            if attribute in ("href", "src") and not value.startswith("#"):
                return f"a reference to {value}"
            if _OUTSIDE.search(value):
                return "a reference outside the file"
        if tag == "style" and (_OUTSIDE.search(element.text or "") or "\\" in (element.text or "")):
            return "a style that loads something"
    return None


def check(out: Path) -> list[str]:
    problems: list[str] = []
    pages = sorted(out.rglob("*.html"))
    if not pages:
        problems.append(f"{out}: no HTML page")
    for page in pages:
        where = page.relative_to(out)
        text = page.read_text(encoding="utf-8")
        head = _HEAD_FIRST.search(text)
        if not head or head.group(1) != CSP:
            problems.append(f"{where}: the CSP meta tag is missing, changed or not first in <head>")
        if not _CANONICAL.search(text) and _NOINDEX not in text:
            problems.append(f"{where}: neither rel=canonical on {HOST} nor noindex")
        scanned = text.replace(SCRIPT, "", 1) if where.as_posix() == "index.html" else text
        if re.search(r"<script|<style|\sstyle=|\son[a-z]+=", scanned, re.IGNORECASE):
            problems.append(f"{where}: inline script, style or event handler")
        for m in _RESOURCE.finditer(text):
            url = m.group(1) or m.group(2)
            if not url.startswith("/") or url.startswith("//"):
                problems.append(f"{where}: resource {url} is not served from this site")
    for logo in sorted(out.glob("logos/*.svg")):
        if why := svg_problem(logo.read_text(encoding="utf-8")):
            problems.append(f"{logo.relative_to(out)}: {why}")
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
