"""The rules that must hold whatever GitHub answers: python3 -m unittest."""

from __future__ import annotations

import unittest
from datetime import UTC, datetime
from typing import Any

import build
import collect
import details


def repo(name: str, **facts: Any) -> dict[str, Any]:
    return {"name": name, "private": False, "visibility": "public", "description": name, **facts}


class CollectTest(unittest.TestCase):
    def test_only_public_tools_are_asked_about_and_listed(self) -> None:
        asked: list[str] = []

        def api(path: str) -> Any:
            asked.append(path)
            if path.startswith("orgs/"):
                return [
                    repo("tool"),
                    repo("secret", private=True, visibility="private"),
                    repo("inner", visibility="internal"),
                    repo("old", archived=True),
                    repo(".github"),
                ]
            return None

        data = collect.collect(api, lambda _url: False, datetime(2026, 1, 1, tzinfo=UTC))

        self.assertEqual([t["name"] for t in data["tools"]], ["tool"])
        for name in ("secret", "inner", "old", ".github"):
            self.assertFalse([p for p in asked if f"/{name}/" in p], name)

    def test_change_subjects(self) -> None:
        self.assertEqual(collect.change_subject("fix: a thing (R-1, B-2)\n\nbody"), "fix: a thing")
        self.assertEqual(collect.change_subject("feat(x): new (#3)"), "feat(x): new")
        self.assertIsNone(collect.change_subject("chore: pin"))
        self.assertIsNone(collect.change_subject("fix: follow the HQ practice"))
        self.assertIsNone(collect.change_subject("Merge branch 'x'"))

    def test_highest_version(self) -> None:
        tags = [{"name": n} for n in ("v0.9.0", "v0.10.0", "archive/x", "v1.0.0-rc1")]
        self.assertEqual(collect.highest_version(tags), "v0.10.0")

    def test_titles(self) -> None:
        self.assertEqual(details.brand_name("name:\n  uk: x\n  en: dossier\ntagline:\n  en: no\n"), "dossier")
        self.assertEqual(details.brand_name('name: {en: "My Tool"}\n'), "My Tool")
        self.assertIsNone(details.brand_name("tagline:\n  en: no\n"))
        self.assertEqual(details.heading("```\n# no\n```\n# [Path](x) as `URI`\n"), "Path as URI")

    def test_kinds_come_from_the_repo(self) -> None:
        self.assertEqual(details.manifest_kind("Cargo.toml", "[package]", {"src/main.rs"}), "tool")
        self.assertEqual(details.manifest_kind("pyproject.toml", "[project]\nname = 'a'", set()), "library")
        self.assertEqual(details.kinds(lambda _p: None, "repos/x/y", {"action.yml", "app/tauri.conf.json"}), ["app", "action"])
        self.assertEqual(details.kinds(lambda _p: None, "repos/x/y", set()), [])

    def test_a_package_counts_only_when_it_names_the_repo(self) -> None:
        def get(repository: str) -> Any:
            return lambda _url: {"crate": {"downloads": 7, "repository": repository}}

        mine = get("https://github.com/evocaslab/tool")
        other = get("https://github.com/evocaslab/tool-two")
        self.assertEqual(details.package_downloads(mine, "crates.io", "tool", "tool"), 7)
        self.assertIsNone(details.package_downloads(other, "crates.io", "tool", "tool"))

    def test_a_failed_download_source_is_left_out(self) -> None:
        def api(_path: str) -> Any:
            return {"content": "W3BhY2thZ2VdCm5hbWUgPSAidG9vbCIK"}  # [package] name = "tool"

        def get(_url: str) -> Any:
            raise OSError("down")

        self.assertEqual(details.downloads(api, get, "repos/x/tool", {"Cargo.toml"}, "tool"), [])

    def test_marks_that_could_run_or_load_are_refused(self) -> None:
        svg = '<svg xmlns="http://www.w3.org/2000/svg">{}</svg>'
        self.assertIsNone(build.svg_problem(svg.format('<style>a{{fill:url(#g)}}</style><use href="#a"/>')))
        for bad in (
            "<script/>",
            "<foreignObject/>",
            '<rect onload="x()"/>',
            '<image href="https://example.com/a.png"/>',
            '<rect fill="url(https://example.com/a)"/>',
            "<style>@import 'a.css';</style>",
        ):
            self.assertIsNotNone(build.svg_problem(svg.format(bad)), bad)


if __name__ == "__main__":
    unittest.main()
