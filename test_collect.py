"""The rules that must hold whatever GitHub answers: python3 -m unittest."""

from __future__ import annotations

import unittest
import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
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

    def test_an_install_command_is_shown_only_when_it_can_be_proven(self) -> None:
        def get(url: str) -> Any:
            if url.endswith("/mine"):
                return {"crate": {"repository": "https://github.com/evocaslab/tool"}}
            raise OSError("not published")

        readme = "# x\n## Install\n```bash\ncargo install ghost\ncargo install --locked mine  # note\n```\n"
        self.assertEqual(details.install_command(get, readme, "tool"), "cargo install --locked mine")
        git = "## Install\n```\npnpm add github:evocaslab/tool#v1\n```\n"
        self.assertEqual(details.install_command(get, git, "tool"), "pnpm add github:evocaslab/tool#v1")
        self.assertIsNone(details.install_command(get, git, "too"))
        self.assertIsNone(details.install_command(get, "## Usage\n```\ncargo install mine\n```\n", "tool"))

    def test_release_note_and_weeks(self) -> None:
        body = "## What's changed\n\n- **New:** a [thing](https://x) (#4)\n"
        self.assertEqual(details.release_note(body, collect._INTERNAL), "New: a thing")
        self.assertIsNone(details.release_note("**Full Changelog**: https://x", collect._INTERNAL))
        week = details.activity(datetime(2026, 3, 1, tzinfo=UTC), ["2026-02-28T00:00:00Z", "2026-01-01T00:00:00Z"], [])
        self.assertEqual((week["commits_30d"], week["weeks"][-1]["commits"], len(week["weeks"])), (1, 1, 12))

    def test_every_tool_appears_once_and_unlisted_ones_under_other(self) -> None:
        layout = {"pinned": ["b"], "group": [{"id": "g", "title": "G", "tools": ["a", "b", "gone"]}]}
        found = build.sections([{"name": n} for n in ("a", "b", "c")], layout)
        self.assertEqual(
            [(key, [t["name"] for t in tools]) for key, _, tools in found],
            [("pinned", ["b"]), ("g", ["a"]), ("other", ["c"])],
        )

    def test_tools_json_follows_the_page_groups_and_leaves_marks_out(self) -> None:
        tools = [{"name": "a", "release": "v1", "mark": "<svg/>"}]
        found = json.loads(build.tools_json({"tools": tools}, {"pinned": ["a"]}))["sections"]
        self.assertEqual((found[0]["id"], found[0]["tools"][0]["release"]), ("pinned", "v1"))
        self.assertNotIn("mark", found[0]["tools"][0])

    def test_markdown_escapes_first_and_only_knows_three_marks(self) -> None:
        self.assertEqual(
            build.markdown("<b> `a_*b*` and **bold**, *it* in *.just"),
            "&lt;b&gt; <code>a_*b*</code> and <strong>bold</strong>, <em>it</em> in *.just",
        )
        self.assertEqual(build.plain("`x` & **y**"), "x & y")

    def test_only_a_mark_without_a_tile_gets_a_light_plate(self) -> None:
        tiled = '<svg viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#000"/></svg>'
        bare = '<svg viewBox="0 0 64 64"><path d="M0 0h8"/></svg>'
        self.assertNotIn("light-only", build.mark_image({"name": "a", "mark": tiled}))
        self.assertIn("light-only", build.mark_image({"name": "a", "mark": bare}))

    def test_the_vendored_ui_files_are_the_tagged_ones(self) -> None:
        # src/static/manifest.json of evocaslab/ui v0.66.1
        for name, digest in (
            ("ui.js", "8e82577f5f6f987e9917cbd6d05e8a0ede3b9f8e3c96dcc728af96e10427318e"),
            ("ui.css", "e64132243a6d9046b9aff8e5cfcd8b134f0aa7e5ad4b8eace5997cf3f595cb53"),
        ):
            data = (Path(__file__).parent / "static" / "vendor" / name).read_bytes()
            self.assertEqual(sha256(data).hexdigest(), digest, name)


if __name__ == "__main__":
    unittest.main()
