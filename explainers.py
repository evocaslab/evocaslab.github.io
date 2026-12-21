"""The tool explainers: explainers/<name>.md rendered to HTML with a small Markdown subset (standard library only).

A file starts with YAML front matter (`name`, `status`, `summary`, flat `key: value` lines), then headings (`#` is the
page title, `##` and `###` sections), paragraphs, `-` lists, fenced code blocks and, inside text, `code`, **bold**,
*italic* and <https://...> links. Everything is escaped; only https links are made. build.py opens an outside link in a
new tab, like every other one.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from pathlib import Path

STATUSES = ("public", "seed", "coming")
_AUTOLINK = re.compile(r"&lt;(https://[^\s&]+)&gt;")
_CODE = re.compile(r"(`[^`]+`)")
_NAME = re.compile(r"[a-z][a-z0-9_-]*")


@dataclass(frozen=True)
class Explainer:
    name: str
    status: str
    summary: str
    title: str  # the `#` heading's text
    body: str  # HTML of everything after the title


def inline(text: str) -> str:
    """Escaped text with `code`, **bold**, *italic* and <https://...> links."""
    parts = _CODE.split(text)
    for i, part in enumerate(parts):
        if i % 2:
            parts[i] = f"<code>{html.escape(part[1:-1], quote=False)}</code>"
            continue
        part = html.escape(part, quote=False)
        part = _AUTOLINK.sub(lambda m: f'<a href="{m.group(1)}">{m.group(1)}</a>', part)
        part = re.sub(r"\*\*(\S(?:[^*]*\S)?)\*\*", r"<strong>\1</strong>", part)
        parts[i] = re.sub(r"(?<![\w*])\*(\S(?:[^*]*\S)?)\*(?![\w*])", r"<em>\1</em>", part)
    return "".join(parts)


def _blocks(lines: list[str]) -> list[str]:
    out: list[str] = []
    paragraph: list[str] = []
    items: list[str] = []

    def flush() -> None:
        if paragraph:
            out.append(f"<p>{inline(' '.join(paragraph))}</p>")
            paragraph.clear()
        if items:
            listed = "\n".join(f"<li>{inline(' '.join(item.split()))}</li>" for item in items)
            out.append(f"<ul>\n{listed}\n</ul>")
            items.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if line.startswith("```"):
            flush()
            code: list[str] = []
            while i < len(lines) and not lines[i].startswith("```"):
                code.append(lines[i])
                i += 1
            if i == len(lines):
                raise ValueError("a code block is not closed")
            i += 1
            out.append(f"<pre><code>{html.escape(chr(10).join(code), quote=False)}</code></pre>")
        elif heading := re.fullmatch(r"(#{2,3}) (.+)", line):
            flush()
            level = len(heading.group(1))
            out.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
        elif line.startswith("#"):
            raise ValueError(f"unsupported heading: {line}")
        elif line.startswith("- "):
            flush_paragraph = bool(paragraph)
            if flush_paragraph:
                flush()
            items.append(line[2:])
        elif line.startswith("  ") and items:
            items[-1] += " " + line.strip()
        elif not line.strip():
            flush()
        else:
            if items:
                flush()
            paragraph.append(line.strip())
    flush()
    return out


def parse(text: str, source: str = "explainer") -> Explainer:
    """The explainer in TEXT; a ValueError names what is wrong."""
    match = re.fullmatch(r"---\n(.*?)\n---\n(.*)", text, re.DOTALL)
    if not match:
        raise ValueError(f"{source}: no front matter")
    meta: dict[str, str] = {}
    for line in match.group(1).splitlines():
        key, sep, value = line.partition(":")
        if not sep:
            raise ValueError(f"{source}: front matter line without a colon: {line}")
        meta[key.strip()] = value.strip()
    for key in ("name", "status", "summary"):
        if not meta.get(key):
            raise ValueError(f"{source}: front matter has no {key}")
    if not _NAME.fullmatch(meta["name"]):
        raise ValueError(f"{source}: name {meta['name']!r} is not a plain lower-case name")
    if meta["status"] not in STATUSES:
        raise ValueError(f"{source}: status {meta['status']!r} is not one of {', '.join(STATUSES)}")
    lines = match.group(2).strip("\n").splitlines()
    if not lines or not lines[0].startswith("# "):
        raise ValueError(f"{source}: the first line is not a '# title'")
    try:
        body = "\n".join(_blocks(lines[1:]))
    except ValueError as error:
        raise ValueError(f"{source}: {error}") from None
    return Explainer(meta["name"], meta["status"], meta["summary"], lines[0][2:].strip(), body)


def load(folder: Path) -> dict[str, Explainer]:
    """Every <name>.md of FOLDER by name; the file name must equal the front matter's name."""
    found: dict[str, Explainer] = {}
    for file in sorted(folder.glob("*.md")):
        item = parse(file.read_text(encoding="utf-8"), file.name)
        if item.name != file.stem:
            raise ValueError(f"{file.name}: the name {item.name!r} differs from the file name")
        found[item.name] = item
    return found
