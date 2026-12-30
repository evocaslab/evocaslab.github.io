#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Collect the site's data from public GitHub facts into data.json, for build.py.

Usage:
    python3 collect.py [--out data.json]

Reads only the organisation's public repositories (and, for download counts, the public package registries; a registry
that does not answer is left out, see details.py). GITHUB_TOKEN (optional, needed for the rate limit) raises the
limit; a repository that is not public is dropped whatever the token can see. Standard library only. Any answer other
than "found" or "not there" stops the run, so a half-collected site is never published.
"""

from __future__ import annotations

import argparse
import functools
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import details

HERE = Path(__file__).resolve().parent
ORG = "evocaslab"
HOST = "https://docs.evocaslab.com"
SCHEMA_HOST = "https://schemas.evocaslab.com"
API = "https://api.github.com"
# Public repos that are not tools: the organisation profile and this site.
EXCLUDE = frozenset({".github", "evocaslab.github.io"})
RELEASES, CHANGES = 10, 12  # entries on the front page
RELEASES_PER_TOOL, CHANGES_PER_TOOL = 2, 2

_VERSION_TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
_SCHEMA_REF = re.compile(r"^refs/tags/schema/([a-z0-9][a-z0-9-]*)/(\d+(?:\.\d+)*)$")
# What a reader of a changelog cares about: features, fixes and speed, not chores, CI or backlog notes.
_CHANGE = re.compile(r"^(feat|fix|perf)(\([^)]*\))?!?: ")
# Trailing work-item references such as "(R-..., B-...)" or "(#12)" say nothing to a reader.
_REFS = re.compile(r"\s*\((?:[RB]-|#|[a-z]+#)[^()]*\)\s*$")
# A subject naming a repository that is not public is left out.
_INTERNAL = re.compile(r"\bhq\b", re.IGNORECASE)

# GET <api path>: the decoded JSON, or None when there is nothing there (404, or 409 for an empty repository).
Api = Callable[[str], Any]
# HEAD <url>: True when it answers 200.
Probe = Callable[[str], bool]


def github(path: str) -> Any:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "docs-site-build"}
    if token := os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{API}/{path}", headers=headers), timeout=30) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        if error.code in (404, 409):
            return None
        raise


def served(url: str) -> bool:
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "docs-site-build"})
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            return answer.status == 200
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return False
        raise


def public_repos(api: Api) -> list[dict[str, Any]]:
    repos: list[dict[str, Any]] = []
    page = 1
    while batch := api(f"orgs/{ORG}/repos?type=public&per_page=100&page={page}"):
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return sorted(
        (
            r
            for r in repos
            # Both facts must say public: nothing else may ever reach the site.
            if r.get("private") is False
            and r.get("visibility") == "public"
            and not r.get("archived")
            and r["name"] not in EXCLUDE
        ),
        key=lambda r: r["name"],
    )


def change_subject(message: str) -> str | None:
    """The first line of a commit message as a changelog line, else None."""
    subject = message.split("\n", 1)[0].strip()
    if not _CHANGE.match(subject):
        return None
    while (shorter := _REFS.sub("", subject)) != subject:
        subject = shorter
    if _INTERNAL.search(subject):
        return None
    # The type prefix ("feat(x): ") is for people who read commits; a reader of the site gets a plain sentence.
    sentence = _CHANGE.sub("", subject, count=1).strip()
    return sentence[:1].upper() + sentence[1:] if sentence else None


def highest_version(tags: list[dict[str, Any]]) -> str | None:
    found = [(tuple(map(int, m.groups())), t["name"]) for t in tags if (m := _VERSION_TAG.match(t["name"]))]
    return max(found)[1] if found else None


def paged(api: Api, path: str, pages: int = 10) -> list[dict[str, Any]]:
    """Every item of a listing, up to PAGES pages of 100."""
    items: list[dict[str, Any]] = []
    for page in range(1, pages + 1):
        batch = api(f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}") or []
        items.extend(batch)
        if len(batch) < 100:
            break
    return items


def collect(api: Api, probe: Probe, now: datetime, get: details.Web = lambda _url: None) -> dict[str, Any]:
    tools: list[dict[str, Any]] = []
    schemas: list[dict[str, str]] = []
    served_schemas: list[dict[str, str]] = []
    releases: list[dict[str, str]] = []
    changes: list[dict[str, str]] = []
    committed: list[str] = []
    released: list[str] = []
    since = details.month_start(now, details.MONTHS - 1).strftime("%Y-%m-%dT%H:%M:%SZ")
    # A file is often read for two facts: ask once, to stay within the token's hourly limit.
    api = functools.cache(api)
    for repo in public_repos(api):
        name = repo["name"]
        base = f"repos/{ORG}/{name}"
        web = f"https://github.com/{ORG}/{name}"

        guide = f"{HOST}/{name}/" if repo.get("has_pages") else None
        if guide and not probe(guide):
            guide = None

        published = [r for r in paged(api, f"{base}/releases") if not r["draft"] and not r["prerelease"]]
        published.sort(key=lambda r: r["published_at"], reverse=True)
        releases += [
            {"tool": name, "tag": r["tag_name"], "date": r["published_at"], "url": r["html_url"]}
            for r in published[:RELEASES_PER_TOOL]
        ]
        released += [r["published_at"] for r in published]
        committed += [
            c["commit"]["committer"]["date"]
            for c in paged(api, f"{base}/commits?since={since}", pages=50)
            if len(c["parents"]) <= 1
        ]
        release = published[0]["tag_name"] if published else None
        tag = None if release else highest_version(api(f"{base}/tags?per_page=100") or [])
        release_url = published[0]["html_url"] if release else f"{web}/releases/tag/{tag}" if tag else None

        found: list[dict[str, str]] = []
        for ref in api(f"{base}/git/matching-refs/tags/schema/") or []:
            if m := _SCHEMA_REF.match(ref["ref"]):
                fmt, version = m.groups()
                found.append(
                    {
                        "tool": name,
                        "name": fmt,
                        "version": version,
                        "url": f"{SCHEMA_HOST}/{name}/{fmt}/{version}.json",
                        "source": f"{web}/blob/schema/{fmt}/{version}/schemas/{fmt}.json",
                    },
                )
        found.sort(key=lambda s: (s["name"], tuple(map(int, s["version"].split(".")))))
        schemas += found

        branch = repo.get("default_branch") or "main"
        tree = api(f"{base}/git/trees/{branch}?recursive=1") or {}
        paths = {entry["path"] for entry in tree.get("tree", [])}

        # Schema files a tool's own docs site serves (no versioned URL yet).
        if guide and not found:
            files = {path.rsplit("/", 1)[-1] for path in paths if path.endswith(".schema.json")}
            served_schemas += [
                {"tool": name, "file": f, "url": f"{guide}schemas/{f}"}
                for f in sorted(files)
                if probe(f"{guide}schemas/{f}")
            ]

        taken = 0
        recent = api(f"{base}/commits?per_page=50") or []
        for commit in recent:
            if len(commit["parents"]) > 1:
                continue
            if subject := change_subject(commit["commit"]["message"]):
                changes.append(
                    {
                        "tool": name,
                        "subject": subject,
                        "date": commit["commit"]["committer"]["date"],
                        "url": commit["html_url"],
                    },
                )
                taken += 1
                if taken == CHANGES_PER_TOOL:
                    break

        brand = api(f"{base}/contents/docs/brand.md")
        readme = (details.text_of(api, base, "README.md") if "README.md" in paths else None) or ""
        listed = details.release_notes(published[0].get("body") or "", _INTERNAL) if published else []
        note, pull = listed[0] if listed else (None, None)
        head = recent[0]["sha"] if recent else None
        mark, mark_animated = details.mark(api, base, paths)
        licence = (repo.get("license") or {}).get("spdx_id")
        tools.append(
            {
                "name": name,
                "title": details.title(api, base, paths, name),
                **details.words(api, base, paths),
                "mark": mark,
                "mark_animated": mark_animated,
                "language": repo.get("language"),
                "stars": repo.get("stargazers_count") or 0,
                "license": licence if licence != "NOASSERTION" else None,
                "license_url": next(
                    (f"{web}/blob/{branch}/{p}" for p in sorted(paths) if p.upper().startswith("LICEN") and "/" not in p),
                    None,
                ),
                "kinds": details.kinds(api, base, paths),
                "features": details.quiet(lambda: details.feature_list(api, base, paths)) or [],
                "release_url": release_url,
                "ci": details.quiet(lambda: details.ci_state(api, base, head)) if head else None,
                "downloads": details.downloads(api, get, base, paths, name),
                "description": repo.get("description") or "",
                "repo": web,
                "guide": guide,
                "brand_book": brand["html_url"] if brand else None,
                "release": release,
                "released_at": published[0]["published_at"] if published else None,
                "release_note": note,
                "release_pr": pull,
                "release_changes": [{"text": t, "pull": p} for t, p in listed],
                "releases": [
                    {
                        "tag": r["tag_name"],
                        "date": r["published_at"],
                        "url": r["html_url"],
                        "groups": details.release_groups(r.get("body") or "", _INTERNAL),
                    }
                    for r in published
                ],
                "active_at": recent[0]["commit"]["committer"]["date"] if recent else None,
                "install": details.install_command(get, readme, name),
                "tag": tag,
                "schemas": len(found),
                "tags": repo.get("topics") or [],
            },
        )
    return {
        "generated": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tools": tools,
        "schemas": schemas,
        "served_schemas": served_schemas,
        "activity": details.activity(now, committed, released),
        "releases": sorted(releases, key=lambda r: r["date"], reverse=True)[:RELEASES],
        "changes": sorted(changes, key=lambda c: c["date"], reverse=True)[:CHANGES],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=HERE / "data.json", help="output file (default data.json)")
    args = parser.parse_args()
    data = collect(github, served, datetime.now(UTC), details.web)
    if not data["tools"]:
        print("collect: no public tool found; nothing written", file=sys.stderr)
        return 1
    args.out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"collect: {len(data['tools'])} tool(s), {len(data['releases'])} release(s), "
        f"{len(data['changes'])} change(s), {len(data['schemas'])} tagged and "
        f"{len(data['served_schemas'])} served schema(s) -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
