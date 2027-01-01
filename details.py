"""What a tool's card shows beyond GitHub's repository record: its title, its mark and its public numbers.

Everything is read from the public repository itself or from a public package registry. The title and the mark come
through GitHub and fail the run like every other GitHub fact; the numbers (CI state, downloads) are extras: a source
that does not answer is left out and never stops the build.
"""

from __future__ import annotations

import base64
import json
import re
import time
import tomllib
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

# GET <api path> on GitHub (collect.Api) and GET <url> of a package registry: decoded JSON, or None.
Api = Callable[[str], Any]
Web = Callable[[str], Any]

MANIFEST_LIMIT = 15
# Where the repos keep their marks, best first: hand-made and brandforge layouts, atlas's branding/, tgferry's assets/.
MARKS = (
    "brand/logo-mark.svg",
    "brand/masters/mark.svg",
    "brand/generated/mark.svg",
    "branding/mark.svg",
    "brand/masters/small-mark.svg",
    "brand/favicon.svg",
    "branding/favicon.svg",
    "assets/logo.svg",
)
# A square animation before a lockup (which build.py crops to its tile).
ANIMATED_MARKS = (
    "brand/logo-mark-animated.svg",
    "brand/generated/animated-mark.svg",
    "branding/mark-animated.svg",
    "brand/generated/opening.svg",
    "brand/logo-animated.svg",
    "brand/generated/animated.svg",
)
BRAND_FILES = ("brand/brand.yaml", "branding/brand.yaml")
WORDS = ("tagline", "mission", "vision")
_MANIFEST = re.compile(r"^((crates|packages)/[^/]+/)?(Cargo\.toml|pyproject\.toml|package\.json)$")
_NAME_BLOCK = re.compile(r"^name:[ \t]*(\{[^}\n]*\}|(?:\n[ \t]+[^\n]*)+)", re.MULTILINE)
_EN = re.compile(r"(?:^|[{,\n])[ \t]*en:[ \t]*([\"']?)([^\"'\n,}]+)\1")
_PACKAGE = re.compile(r"^(@[a-z0-9~-][a-z0-9._~-]*/)?[A-Za-z0-9~-][A-Za-z0-9._~-]*$")
_FAILED = frozenset({"failure", "timed_out", "startup_failure"})


RETRIES, MAX_WAIT = 4, 20  # tries and the longest pause, in seconds, when a registry answers 429


def web(url: str) -> Any:
    """GET a package registry's JSON. A generic User-Agent: no person or contact is named."""
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "docs-site-build"})
    for attempt in range(RETRIES):
        try:
            with urllib.request.urlopen(request, timeout=20) as answer:
                return json.load(answer)
        except urllib.error.HTTPError as error:
            # A busy statistics service (429) is asked again after its own Retry-After, so a count is not lost to one burst.
            if error.code != 429 or attempt == RETRIES - 1:
                raise
            asked = error.headers.get("Retry-After", "")
            time.sleep(min(int(asked) if asked.isdigit() else 2 ** (attempt + 1), MAX_WAIT))
    raise OSError("unreachable")  # pragma: no cover


def quiet[T](source: Callable[[], T]) -> T | None:
    """An extra's value, or None when its source fails or answers something unexpected."""
    try:
        return source()
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        # A package that is not published answers 404: nothing to report.
        if getattr(error, "code", None) != 404:
            print(f"collect: an extra was left out: {type(error).__name__}: {error}")
        return None


def text_of(api: Api, base: str, path: str) -> str | None:
    answer = api(f"{base}/contents/{path}")
    if not isinstance(answer, dict) or "content" not in answer:
        return None
    return base64.b64decode(answer["content"]).decode("utf-8", errors="replace")


def brand_name(text: str) -> str | None:
    """The English name in a brand.yaml: `name:` then `en:`, on lines below it or in braces."""
    block = _NAME_BLOCK.search(text)
    found = _EN.search(block.group(1)) if block else None
    return found.group(2).strip() if found else None


_EN_VALUE = re.compile(r"""(?:^[ \t]*|[{,][ \t]*)en:[ \t]*("(?:\\.|[^"\\\n])*"|'(?:''|[^'\n])*'|[^\n]*)""", re.MULTILINE)


def brand_word(text: str, key: str) -> str | None:
    """The English text under a top-level key of a brand.yaml: `en:` below it or in braces, quoted, plain or folded."""
    block = re.search(rf"^{key}:[ \t]*(\{{[^\n]*\}}|(?:\n(?:[ \t]+[^\n]*)?)+)", text, re.MULTILINE)
    found = _EN_VALUE.search(block.group(1)) if block else None
    if not block or not found:
        return None
    body, value = block.group(1), found.group(1).strip()
    if value.startswith('"'):
        value = re.sub(r"\\(.)", r"\1", value[1:-1])
    elif value.startswith("'"):
        value = value[1:-1].replace("''", "'")
    elif value[:1] in (">", "|"):
        value = folded(body[found.end() :])
    else:
        value = re.sub(r"\s+#.*$", "", re.split(r"[,}]", value, maxsplit=1)[0] if body.startswith("{") else value)
    return value.strip() or None


def folded(rest: str) -> str:
    """The indented lines of a YAML block scalar, joined with spaces."""
    lines = rest.lstrip("\n").split("\n")
    indent = len(lines[0]) - len(lines[0].lstrip(" "))
    taken: list[str] = []
    for line in lines:
        if not indent or (line.strip() and len(line) - len(line.lstrip(" ")) < indent):
            break
        taken.append(line.strip())
    return " ".join(taken)


def brand_text(api: Api, base: str, paths: set[str]) -> str:
    path = next((p for p in BRAND_FILES if p in paths), None)
    return (text_of(api, base, path) or "") if path else ""


FEATURES_FILE = "docs/features.yaml"
FEATURE_STATUSES = ("built", "partial", "planned")
_FEATURE_KEY = re.compile(r"^[ \t]*(?:-[ \t]+)?([a-z_]+):[ \t]*(.*)$")


def yaml_scalar(value: str) -> str:
    value = value.strip()
    if value[:1] in ('"', "'") and value.endswith(value[:1]) and len(value) > 1:
        inner = value[1:-1]
        return re.sub(r"\\(.)", r"\1", inner) if value[0] == '"' else inner.replace("''", "'")
    return re.sub(r"\s+#.*$", "", value)


def features(text: str) -> list[dict[str, str]]:
    """The public features of a features.yaml: id, name, summary and status (built, partial or planned).

    Reads only the flat list under `features:`; an entry with `public: false`, an unknown status or no name is left out.
    """
    items: list[dict[str, str]] = []
    inside = False
    for line in text.splitlines():
        if re.match(r"^features:\s*$", line):
            inside = True
            continue
        if not inside or not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line.startswith((" ", "\t", "-")):
            break
        found = _FEATURE_KEY.match(line)
        if not found:
            continue
        key, value = found.groups()
        if line.lstrip().startswith("- "):
            items.append({})
        if items:
            items[-1][key] = yaml_scalar(value)
    return [
        {k: item.get(k, "") for k in ("id", "name", "summary", "status")}
        for item in items
        if item.get("name")
        and item.get("status") in FEATURE_STATUSES
        and item.get("public", "true").lower() != "false"
    ]


def feature_list(api: Api, base: str, paths: set[str]) -> list[dict[str, str]]:
    """The repo's features, or an empty list when it keeps no features.yaml (the page then says nothing)."""
    return features(text_of(api, base, FEATURES_FILE) or "") if FEATURES_FILE in paths else []


def words(api: Api, base: str, paths: set[str]) -> dict[str, str | None]:
    """The brand's tagline, mission and vision; None for what the repo does not state."""
    text = brand_text(api, base, paths)
    return {key: brand_word(text, key) for key in WORDS}


def heading(readme: str) -> str | None:
    """The first level-1 Markdown heading outside a code block, as plain text."""
    fenced = False
    for line in readme.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and line.startswith("# "):
            plain = re.sub(r"!\[[^\]]*\]\([^)]*\)|<[^>]*>|[`*]", "", line[2:])
            plain = re.sub(r"\[([^\]]*)\](\([^)]*\)|\[[^\]]*\])?", r"\1", plain)
            return plain.strip() or None
    return None


def title(api: Api, base: str, paths: set[str], repo: str) -> str:
    """brand.yaml's name, else the README's heading, else the repo name.

    A brand name written as an identifier (with "_") gives way to a README heading written as words.
    """
    named = brand_name(brand_text(api, base, paths))
    if named and "_" not in named:
        return named
    first = heading(text_of(api, base, "README.md") or "") if "README.md" in paths else None
    if named and not (first and " " in first):
        return named
    return first or repo


def mark(api: Api, base: str, paths: set[str]) -> tuple[str | None, str | None]:
    """The (still, animated) SVG mark of the repo; either may be missing. An animation without a still mark is both."""
    still_path = next((p for p in MARKS if p in paths), None)
    animated_path = next((p for p in ANIMATED_MARKS if p in paths), None)
    still = text_of(api, base, still_path) if still_path else None
    animated = text_of(api, base, animated_path) if animated_path else None
    return still or animated, animated


def ci_state(api: Api, base: str, head: str) -> str | None:
    """ "failing" or "passing" from the workflow runs of the default branch's head commit; None when there are none or any
    still runs.

    Runs, not their jobs: a run that succeeds with a job allowed to fail has passed. Of the same workflow started the
    same way, only the newest run counts.
    """
    runs = (api(f"{base}/actions/runs?head_sha={head}&per_page=100") or {}).get("workflow_runs") or []
    latest: dict[tuple[Any, ...], Any] = {}
    for run in runs:  # newest first
        latest.setdefault((run.get("workflow_id"), run.get("event"), run.get("head_branch")), run.get("conclusion"))
    ended = list(latest.values())
    if any(c in _FAILED for c in ended):
        return "failing"
    if "success" in ended and all(c in ("success", "neutral", "skipped") for c in ended):
        return "passing"
    return None


def manifest_package(path: str, text: str) -> tuple[str, str] | None:
    """(registry, package name) of one manifest, unless it says it is not published."""
    file = path.rsplit("/", 1)[-1]
    if file == "package.json":
        data = json.loads(text)
        registry, section, private = "npm", data, bool(data.get("private"))
    elif file == "Cargo.toml":
        registry, section = "crates.io", tomllib.loads(text).get("package") or {}
        private = section.get("publish") is False
    else:
        registry, section, private = "PyPI", tomllib.loads(text).get("project") or {}, False
    name = section.get("name")
    if private or not isinstance(name, str) or not _PACKAGE.match(name):
        return None
    return registry, name


# The organisation, and the account its older repos moved from: releases published before the move still name it, and
# GitHub redirects that address to the repo.
OWNERS = "(evocaslab|Alirex)"


def ours(url: object, repo: str) -> bool:
    """A registry entry counts only when it names this repository: a name alone may be someone else's package."""
    return isinstance(url, str) and bool(
        re.search(rf"github\.com/{OWNERS}/{re.escape(repo)}(\.git)?($|[/#?])", url, re.IGNORECASE),
    )


def published(get: Web, registry: str, package: str, repo: str) -> dict[str, Any] | None:
    """The registry's entry of a package, when it exists and names this repository."""
    if registry == "crates.io":
        crate = get(f"https://crates.io/api/v1/crates/{package}")["crate"]
        return crate if ours(crate.get("repository"), repo) else None
    if registry == "PyPI":
        info = get(f"https://pypi.org/pypi/{package}/json")["info"]
        urls = [info.get("home_page"), *(info.get("project_urls") or {}).values()]
        return info if any(ours(u, repo) for u in urls) else None
    entry = get(f"https://registry.npmjs.org/{package}")
    return entry if ours((entry.get("repository") or {}).get("url"), repo) else None


def package_downloads(get: Web, registry: str, package: str, entry: dict[str, Any]) -> int:
    """Downloads of one published package: all time on crates.io, the last month on PyPI and npm."""
    if registry == "crates.io":
        return int(entry["downloads"])
    if registry == "PyPI":
        return int(get(f"https://pypistats.org/api/packages/{package.lower()}/recent")["data"]["last_month"])
    return int(get(f"https://api.npmjs.org/downloads/point/last-month/{package}")["downloads"])


# What a repo's own dossier.yaml says it is, as the page's label.
DECLARED = {"cli": "tool", "library": "library", "web": "app", "web-app": "app", "desktop-app": "app"}


def manifest_kind(path: str, text: str, paths: set[str]) -> str | None:
    """ "tool" when a manifest installs a command, "library" when it only offers code to import."""
    file, folder = path.rsplit("/", 1)[-1], path.rpartition("/")[0]
    prefix = f"{folder}/" if folder else ""
    if file == "Cargo.toml":
        data = tomllib.loads(text)
        if data.get("bin") or f"{prefix}src/main.rs" in paths:
            return "tool"
        return "library" if data.get("lib") or f"{prefix}src/lib.rs" in paths else None
    if file == "pyproject.toml":
        project = tomllib.loads(text).get("project")
        if not project:
            return None
        return "tool" if project.get("scripts") else "library"
    data = json.loads(text)
    if data.get("bin"):
        return "tool"
    return "library" if data.get("exports") else None


def kinds(api: Api, base: str, paths: set[str]) -> list[str]:
    """The labels of a card, from the repo's own files; empty when they say nothing.

    A desktop app's configuration wins, then the kind the repo declares in dossier.yaml, then its manifests. A repo with
    an action.yml is an action as well.
    """
    main = None
    if any(p.endswith("tauri.conf.json") for p in paths):
        main = "app"
    if not main and "dossier.yaml" in paths:
        declared = re.search(r"^kind:[ \t]*([a-z-]+)", text_of(api, base, "dossier.yaml") or "", re.MULTILINE)
        main = DECLARED.get(declared.group(1)) if declared else None
    if not main:
        manifests = sorted(p for p in paths if _MANIFEST.match(p))[:MANIFEST_LIMIT]
        found = {quiet(lambda: manifest_kind(p, text_of(api, base, p) or "", paths)) for p in manifests}
        main = "tool" if "tool" in found else "library" if "library" in found else None
    action = ["action"] if paths & {"action.yml", "action.yaml"} else []
    return ([main] if main else []) + action


PAGES = {
    "crates.io": "https://crates.io/crates/{}",
    "PyPI": "https://pypi.org/project/{}/",
    "npm": "https://www.npmjs.com/package/{}",
}


def downloads(api: Api, get: Web, base: str, paths: set[str], repo: str) -> list[dict[str, Any]]:
    """One entry per registry that publishes a package of this repo, zero downloads included.

    The count is None when the registry's statistics do not answer: the package is still shown as published.
    """
    manifests = sorted((p for p in paths if _MANIFEST.match(p)), key=lambda p: (p.count("/"), p))
    totals: dict[str, dict[str, Any]] = {}
    for path in manifests[:MANIFEST_LIMIT]:
        found = quiet(lambda: manifest_package(path, text_of(api, base, path) or ""))
        if not found:
            continue
        registry, package = found
        listed = quiet(lambda: published(get, registry, package, repo))
        if listed is None:
            continue
        count = quiet(lambda: package_downloads(get, registry, package, listed))
        entry = totals.setdefault(
            registry, {"registry": registry, "count": None, "url": PAGES[registry].format(package)},
        )
        if count is not None:
            entry["count"] = (entry["count"] or 0) + count
    return list(totals.values())


_FENCE = re.compile(r"^```(?:bash|sh|shell|console)?[ \t]*\n(.*?)^```", re.MULTILINE | re.DOTALL)
_REGISTRY_COMMANDS = (
    ("crates.io", re.compile(r"^cargo (?:install|add)(?: --locked)* ([A-Za-z0-9_-]+)$")),
    ("PyPI", re.compile(r"^(?:uv tool install|pipx install|pip install|uv add) ([A-Za-z0-9_.-]+)$")),
    ("npm", re.compile(r"^(?:npm install|npm i|pnpm add)(?: -g)? ((?:@[a-z0-9_.-]+/)?[a-z0-9_.-]+)$")),
)
_GIT_COMMAND = re.compile(r"^(?:cargo (?:install|add)|uv tool install|pipx install|uv add|npm install|pnpm add) ")


def install_section(readme: str) -> str:
    """The text under the README's "Install" heading, up to the next heading of the same or a higher level."""
    found = re.search(r"^(##+)[^\n]*\binstall[^\n]*$", readme, re.MULTILINE | re.IGNORECASE)
    if not found:
        return ""
    rest = readme[found.end() :]
    fenced = False
    taken: list[str] = []
    for line in rest.split("\n"):
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and re.match(rf"^#{{1,{len(found.group(1))}}} ", line):
            break
        taken.append(line)
    return "\n".join(taken)


def install_command(get: Web, readme: str, name: str) -> str | None:
    """The first command of the README's install section that can be proven: a git source naming this repository, or a
    registry package that exists and names it. A command for a package that is not published is never shown."""
    names_repo = re.compile(rf"(?:github:|github\.com/){OWNERS}/{re.escape(name)}(?![A-Za-z0-9_-]|\.[A-Za-z0-9])", re.I)
    for block in _FENCE.findall(install_section(readme)):
        for raw in block.split("\n"):
            line = re.sub(r"\s+#.*$", "", raw.strip().removeprefix("$ ")).strip()
            if _GIT_COMMAND.match(line) and names_repo.search(line):
                return line
            for registry, command in _REGISTRY_COMMANDS:
                if (m := command.match(line)) and quiet(lambda: published(get, registry, m.group(1), name)):
                    return line
    return None


# Lines that tell a reader nothing: housekeeping commits and pointers to somewhere else.
_NOISE = re.compile(r"^((chore|ci|docs|backlog|test|build|style|refactor)(\([^)]*\))?!?:|see\b|\**full changelog)", re.I)
_BULLET = re.compile(r"^(?:[-*+]|\d+\.) +")


# What GitHub's generated notes wrap around a change: the commit type or area before it, the author and pull request after
# it. "revert: x" keeps its word: without it the sentence says the opposite.
_TYPE = re.compile(r"^(?!revert)[a-z][a-z-]*(?:\([^)]*\))?!?: +")
_FEATURE = re.compile(r"^(?:feat|fix|perf)(?:\([^)]*\))?!?:")
_PULL = re.compile(rf"https://github\.com/{OWNERS}/[\w.-]+/pull/\d+")
_REFERENCE = re.compile(r"(?:\s+in)?\s*\(?https://github\.com/[\w.-]+/[\w.-]+/(?:pull|issues)/\d+\)?")
_CREDIT = re.compile(r"\s+by @[\w\[\]-]+(?:(?:,| and|, and) +@[\w\[\]-]+)*(?: +in +#\d+)?")
_GREETING = re.compile(r"^@|made their first contribution", re.I)


def sentence(line: str) -> str:
    """One change as a reader's sentence: no commit type, author or pull request address."""
    line = _CREDIT.sub("", _REFERENCE.sub("", _TYPE.sub("", line))).strip()
    # A plain first word gets its capital; a file name, a flag or an identifier keeps its spelling.
    return line[0].upper() + line[1:] if re.match(r"[a-z]+(?:-[a-z]+)*(?=[\s,;:]|$)", line) else line


def note_items(body: str) -> list[tuple[str, str]]:
    """The paragraphs and list items of a release's notes, each with the heading it stands under ("" for none)."""
    body = re.sub(r"<!--.*?-->|^```.*?^```", "", body.replace("\r", ""), flags=re.DOTALL | re.MULTILINE)
    # A paragraph or list item may be wrapped over several lines: join them first.
    items: list[tuple[str, str]] = []
    heading_ = ""
    joined = False
    for raw in body.split("\n"):
        line = raw.strip()
        if not line or line.startswith(("#", "|", "<", "---")):
            joined = False
            if line.startswith("#"):
                heading_ = line.strip("# *:")
        elif joined and not _BULLET.match(line):
            items[-1] = (items[-1][0], f"{items[-1][1]} {line}")
        else:
            items.append((heading_, line))
            joined = True
    return items


def plain_item(item: str) -> str:
    """An item without its bullet, Markdown marks and work-item references."""
    line = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", _BULLET.sub("", item))
    line = re.sub(r"\s*\((?:[0-9a-f]{7,40}\)|(?:[RB]-|#|[a-z]+#)[^()]*\)?)", "", line.replace("**", "").replace("`", ""))
    return line.strip()


# Keep a Changelog 1.1.0's change types, in its order.
GROUPS = ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security")
_HEADINGS = {g.lower(): g for g in GROUPS} | {"features": "Added", "new features": "Added", "bug fixes": "Fixed"}
_TYPED = re.compile(r"^([a-z][a-z-]*)(?:\(([^)]*)\))?!?: ")
_TYPES = {"feat": "Added", "fix": "Fixed", "security": "Security", "deprecate": "Deprecated", "remove": "Removed"}
_VERBS = {"add": "Added", "fix": "Fixed", "remove": "Removed", "drop": "Removed", "deprecate": "Deprecated"}
# Not a change even under a change heading: pointers elsewhere.
_POINTER = re.compile(r"^(see\b|\**full changelog)", re.I)


def change_group(heading_: str, line: str) -> str:
    """The Keep a Changelog type of one change: its heading, else its commit type, else its first word."""
    if group := _HEADINGS.get(heading_.lower()):
        return group
    if typed := _TYPED.match(line):
        if "security" in (typed[1], typed[2]):
            return "Security"
        if typed[1] in _TYPES:
            return _TYPES[typed[1]]
        if typed[1] in ("perf", "refactor", "revert"):
            return "Changed"
    words_ = _TYPE.sub("", line).split()
    return _VERBS.get(words_[0].lower() if words_ else "", "Changed")


def release_groups(body: str, skip: re.Pattern[str]) -> list[dict[str, Any]]:
    """A release's notes grouped by change type: [{"type": "Added", "items": [{"text", "pull"}]}], empty groups left out."""
    found: dict[str, list[dict[str, str | None]]] = {}
    for heading_, item in note_items(body):
        line = plain_item(item)
        noise = _POINTER if heading_.lower() in _HEADINGS else _NOISE
        if not line or noise.match(line) or _GREETING.search(line) or skip.search(line):
            continue
        if not (text := sentence(line)):
            continue
        pull = _PULL.search(item)
        entry = {"text": text, "pull": pull.group(0) if pull else None}
        found.setdefault(change_group(heading_, line), []).append(entry)
    return [{"type": g, "items": found[g]} for g in GROUPS if g in found]


NOTES_SHOWN = 3  # changes of a release shown under "What's new"


def release_notes(body: str, skip: re.Pattern[str], limit: int = NOTES_SHOWN) -> list[tuple[str, str | None]]:
    """Up to LIMIT sentences or items of a release's notes as plain text, each with its pull request: features and fixes
    first, then the other lines that say something, each kind in the order of the notes."""
    features: list[tuple[str, str | None]] = []
    others: list[tuple[str, str | None]] = []
    for _, item in note_items(body):
        line = plain_item(item)
        if not line or _NOISE.match(line) or _GREETING.search(line) or skip.search(line):
            continue
        if not (text := sentence(line)):
            continue
        pull = _PULL.search(item)
        short = text if len(text) <= 160 else text[:157].rsplit(" ", 1)[0] + "..."
        (features if _FEATURE.match(line) else others).append((short, pull.group(0) if pull else None))
    return (features + others)[:limit]


def release_note(body: str, skip: re.Pattern[str]) -> tuple[str, str | None] | None:
    """The first of the release's notes: the first feature or fix, else the first line that says something."""
    found = release_notes(body, skip, 1)
    return found[0] if found else None


DAYS, WEEKS, MONTHS = 30, 12, 12


def month_start(now: datetime, back: int) -> datetime:
    """Midnight of the first day of the month BACK months before NOW's."""
    year, month = divmod(now.year * 12 + now.month - 1 - back, 12)
    return now.replace(year=year, month=month + 1, day=1, hour=0, minute=0, second=0, microsecond=0)


def activity(now: datetime, commits: list[str], releases: list[str]) -> dict[str, Any]:
    """Commits and releases per calendar day, week of seven days and calendar month (oldest first), in NOW's zone.

    With them the 30-day commit count and the number of releases ever.
    """

    def moments(stamps: list[str]) -> list[datetime]:
        return [datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(now.tzinfo) for s in stamps]

    committed, released = moments(commits), moments(releases)

    def series(starts: list[datetime], place: Callable[[datetime], int]) -> list[dict[str, Any]]:
        """PLACE says how many slots back a moment lies; STARTS are the slots' first days, oldest first."""
        made, shipped = [place(m) for m in committed], [place(m) for m in released]
        return [
            {"start": start.strftime("%Y-%m-%d"), "commits": made.count(back), "releases": shipped.count(back)}
            for back, start in zip(reversed(range(len(starts))), starts, strict=True)
        ]

    def age(moment: datetime) -> int:
        return max((now.date() - moment.date()).days, 0)

    return {
        "days": series([now - timedelta(days=back) for back in reversed(range(DAYS))], age),
        "weeks": series(
            [now - timedelta(days=7 * back + 6) for back in reversed(range(WEEKS))], lambda m: age(m) // 7,
        ),
        "months": series(
            [month_start(now, back) for back in reversed(range(MONTHS))],
            lambda m: max((now.year - m.year) * 12 + now.month - m.month, 0),
        ),
        "commits_30d": sum(1 for m in committed if age(m) < DAYS),
        "releases_total": len(releases),
    }
