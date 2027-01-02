"""The rules that must hold whatever GitHub answers: python3 -m unittest."""

from __future__ import annotations

import base64
import json
import re
import tempfile
import unittest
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
        self.assertEqual(collect.change_subject("fix: a thing (R-1, B-2)\n\nbody"), "A thing")
        self.assertEqual(collect.change_subject("feat(x): new (#3)"), "New")
        self.assertEqual(collect.change_subject("perf!: Faster start"), "Faster start")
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
        self.assertIsNotNone(details.published(mine, "crates.io", "tool", "tool"))
        self.assertIsNone(details.published(other, "crates.io", "tool", "tool"))

    def test_a_published_package_is_shown_whatever_its_number(self) -> None:
        def api(_path: str) -> Any:
            return {"content": "W3Byb2plY3RdCm5hbWUgPSAidG9vbCIK"}  # [project] name = "tool"

        def get(statistics: Any) -> Any:
            def answer(url: str) -> Any:
                if url.startswith("https://pypi.org/"):
                    return {"info": {"project_urls": {"Source": "https://github.com/evocaslab/tool"}}}
                if statistics is None:
                    raise OSError("down")
                return {"data": {"last_month": statistics}}

            return answer

        def counts(web: Any) -> list[int | None]:
            return [d["count"] for d in details.downloads(api, web, "repos/x/tool", {"pyproject.toml"}, "tool")]

        def nothing(_url: str) -> Any:
            raise OSError("not published")

        self.assertEqual((counts(get(0)), counts(get(None)), counts(nothing)), ([0], [None], []))
        shown = build.badges({"downloads": [{"registry": "PyPI", "count": 0, "url": "https://pypi.org/project/x/"}]})
        self.assertIn("<span>PyPI 0</span>", shown)

    def test_brand_words(self) -> None:
        text = (
            'name:\n  en: x\ntagline:\n  uk: "ні"\n  en: "Say: \\"hi\\", twice"\n'
            "mission: {en: 'It''s small', uk: x}\nvision:\n  en: >-\n    One line\n    and two.\n  uk: y\n"
        )
        self.assertEqual(
            [details.brand_word(text, key) for key in details.WORDS],
            ['Say: "hi", twice', "It's small", "One line and two."],
        )
        self.assertIsNone(details.brand_word("tagline:\n  uk: x\nvision:\n  en: y\n", "tagline"))

    def test_marks_are_found_in_every_layout(self) -> None:
        def api(path: str) -> Any:
            return {"content": base64.b64encode(path.encode()).decode()}

        def found(*paths: str) -> tuple[str | None, str | None]:
            still, animated = details.mark(api, "repos/x/y", set(paths))
            return (
                still and still.removeprefix("repos/x/y/contents/"),
                animated and animated.removeprefix("repos/x/y/contents/"),
            )

        # Listed here, not read from details.py: a layout removed there must fail.
        for path in (
            "brand/logo-mark-animated.svg",
            "brand/generated/animated-mark.svg",
            "branding/mark-animated.svg",
            "brand/generated/opening.svg",
            "brand/logo-animated.svg",
            "brand/generated/animated.svg",
        ):
            self.assertEqual(found(path), (path, path), path)
        for path in (
            "brand/logo-mark.svg",
            "brand/masters/mark.svg",
            "brand/generated/mark.svg",
            "branding/mark.svg",
            "brand/masters/small-mark.svg",
            "brand/favicon.svg",
            "branding/favicon.svg",
            "assets/logo.svg",
        ):
            self.assertEqual(found(path), (path, None), path)

    def test_a_lockup_is_cut_to_its_tile_and_plays_once(self) -> None:
        lockup = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 380 120" width="380">'
            '<style>a{animation:p 1s infinite}</style><rect width="120" height="120"/>'
            '<animate repeatCount="indefinite"/></svg>'
        )
        served = build.served_mark(lockup, animated=True)
        self.assertIn('viewBox="0 0 120 120" width="120"', served)
        self.assertIn('repeatCount="1"', served)
        self.assertNotIn("infinite", served)
        self.assertNotIn("indefinite", served)
        wide = '<svg viewBox="0 0 380 120"><path d="M0 0"/></svg>'
        self.assertEqual(build.served_mark(wide, animated=False), wide)

    def test_links_that_leave_the_site_open_in_a_new_tab(self) -> None:
        page = build.new_tabs(
            '<a href="https://github.com/x">out</a><a href="https://docs.evocaslab.com/x/">in</a>'
            '<a class="b" aria-label="3 stars" href="https://github.com/y">3</a>'
        )
        self.assertEqual(page.count('target="_blank" rel="noopener noreferrer"'), 2)
        self.assertIn('<a class="ext" href="https://github.com/x"', page)
        self.assertIn('<a class="ext b" aria-label=', page)
        self.assertIn('<a href="https://docs.evocaslab.com/x/">in</a>', page)
        self.assertIn('aria-label="3 stars (opens in a new tab)"', page)
        self.assertIn('out<span class="sr-only"> (opens in a new tab)</span></a>', page)

    def test_the_build_makes_a_page_per_tool_and_passes_its_own_check(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "site"
            build.build(Path(__file__).parent / "testdata" / "data.json", out, datetime(2026, 1, 2, tzinfo=UTC))
            self.assertEqual(build.check(out), [])
            page = (out / "projects" / "example" / "index.html").read_text(encoding="utf-8")
            for text in ("Small example", "A build check that sees every part."):
                self.assertIn(text, page)
            self.assertRegex(page, r'<h2><svg class="mdi"[^>]*><path d="[^"]+"/></svg>Mission</h2>')
            front = (out / "index.html").read_text(encoding="utf-8")
            for text in ('href="/projects/example/"',"Small example", 'id="period-months"', '{"slot":"2026-01","commits":1}', build.CHART_SCRIPT):
                self.assertIn(text, front)
            self.assertIn(f'content="{build.CHART_CSP}"', front)
            self.assertIn(f'content="{build.CSP}"', page)
            (out / "index.html").write_text(front.replace(build.NEW_TAB, ""), encoding="utf-8")
            self.assertTrue([p for p in build.check(out) if "new tab" in p])

    def test_every_button_shows_an_icon(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "site"
            build.build(Path(__file__).parent / "testdata" / "data.json", out, datetime(2026, 1, 2, tzinfo=UTC))
            for file in out.rglob("*.html"):
                text = file.read_text(encoding="utf-8")
                for button in re.findall(r"<button\b.*?</button>", text, re.DOTALL):
                    self.assertRegex(button, "<svg|<img", f"{file.name}: {button}")
        script = (Path(__file__).parent / "static" / "search.js").read_text(encoding="utf-8")
        for key in ("link", "copy", "install"):
            self.assertIn(f'"{build.MDI[key]}"', script)

    def test_release_notes_are_grouped_by_change_type(self) -> None:
        pull = "https://github.com/evocaslab/example/pull/2"
        body = (
            f"## What's Changed\n* feat(cli): diff two runs by @a in {pull}\n* fix: a crash\n* chore: pin\n"
            "* fix(security): refuse a bad path\n* dev-flow: tool 0.2.1\n* see the hq notes\n"
            "### Removed\n- docs: the old page\n\n**Full Changelog**: https://x\n"
        )
        groups = details.release_groups(body, collect._INTERNAL)
        self.assertEqual(
            [(g["type"], [i["text"] for i in g["items"]]) for g in groups],
            [
                ("Added", ["Diff two runs"]),
                ("Changed", ["Tool 0.2.1"]),
                ("Removed", ["The old page"]),
                ("Fixed", ["A crash"]),
                ("Security", ["Refuse a bad path"]),
            ],
        )
        self.assertEqual(groups[0]["items"][0]["pull"], pull)

    def test_the_project_list_dialog_and_feeds(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "site"
            build.build(Path(__file__).parent / "testdata" / "data.json", out, datetime(2026, 1, 2, tzinfo=UTC))
            front = (out / "index.html").read_text(encoding="utf-8")
            for text in (
                ">Projects</a>",
                "Search projects",
                'command="show-modal" commandfor="example-details" hidden',
                '<dialog class="quick-look" id="example-details"',
                'command="close"',
                'data-url="https://docs.evocaslab.com/projects/example/"',
                'rel="alternate" type="application/atom+xml" title="EvoCASLab releases" href="/releases.atom"',
            ):
                self.assertIn(text, front)
            page = (out / "projects" / "example" / "index.html").read_text(encoding="utf-8")
            for text in ('id="v1.0.0"', "<h4>Added</h4>", 'href="/projects/example/releases.atom"', "All projects"):
                self.assertIn(text, page)
            for feed in (out / "releases.atom", out / "projects" / "example" / "releases.atom"):
                text = feed.read_text(encoding="utf-8")
                self.assertIsNone(build.feed_problem(text))
                self.assertIn("An example tool v1.0.0", text)
                self.assertIn("&amp;lt;tags&amp;gt;", text)
            self.assertIsNotNone(build.feed_problem("<feed/>"))

    def test_share_sends_the_project_page_and_a_release_has_its_own_link(self) -> None:
        tool = {"name": "a", "title": "A [x]", "tagline": "one\nline", "install": "uv add a --x=1", "releases": []}
        button = build.share_button(tool, "text", "A [x]")
        for text in (
            'data-url="https://docs.evocaslab.com/projects/a/"',
            r'data-markdown="[A \[x\]](https://docs.evocaslab.com/projects/a/): one line"',
            'data-install="uv add a --x&#61;1"',
        ):
            self.assertIn(text, button)
        self.assertNotIn("data-install", build.share_button({"name": "a"}, "text", "a"))
        section = build.release_section({"name": "a", "releases": [{"tag": "v1.0.0", "date": "2026-01-01"}]})
        self.assertIn('data-url="https://docs.evocaslab.com/projects/a/#v1.0.0"', section)
        self.assertIn("<span>Copy link</span>", section)
        self.assertNotIn("Link to this release", section)
        self.assertIn('class="anchor" href="#v1.0.0"', section)

    def test_empty_release_points_to_github_and_lists_the_version_once(self) -> None:
        releases = [
            {"tag": "v2.0.0", "date": "2026-02-01", "url": "https://github.com/o/a/releases/tag/v2.0.0"},
            {"tag": "v1.0.0", "date": "2026-01-01"},
        ]
        section = build.release_section({"name": "a", "releases": releases})
        self.assertIn("No notes for this version. Release notes come from", section)
        self.assertIn('<a href="https://github.com/o/a/releases/tag/v2.0.0">the GitHub release</a>', section)
        self.assertNotIn("v2.0.0 on GitHub", section)
        self.assertIn("No notes for this version.</p>", section)
        self.assertEqual(section.count('class="button copy-link"'), 1)  # the newest release only

    def test_every_indexable_page_has_a_link_preview(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "site"
            build.build(Path(__file__).parent / "testdata" / "data.json", out, datetime(2026, 1, 2, tzinfo=UTC))
            front = out / "index.html"
            good = front.read_text(encoding="utf-8")
            self.assertEqual(build.social_problems(good, out), [])
            own = 'property="og:url" content="https://docs.evocaslab.com/"'
            for broken, why in (
                (good.replace('property="og:title"', 'property="x"'), "no og:title"),
                (good.replace(own, own.replace('.com/"', '.com/x"')), "differs from the canonical"),
                (good.replace('content="630"', 'content="600"'), "not 1200 x 630"),
                (good.replace("/og-card.png", "/gone.png"), "is not a file of this site"),
                (re.sub(r'(name="description" content=")[^"]*', r"\1Too short.", good), "has 10 characters"),
            ):
                front.write_text(broken, encoding="utf-8")
                self.assertTrue([p for p in build.check(out) if why in p], why)
            self.assertNotIn("og:", (out / "404.html").read_text(encoding="utf-8"))

    def test_every_project_has_a_card_of_its_own(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            data = json.loads((Path(__file__).parent / "testdata" / "data.json").read_text(encoding="utf-8"))
            data["tools"].append({**data["tools"][0], "name": "second", "title": "Second tool", "releases": []})
            source, out = Path(folder) / "data.json", Path(folder) / "site"
            source.write_text(json.dumps(data), encoding="utf-8")
            build.build(source, out, datetime(2026, 1, 2, tzinfo=UTC))
            self.assertEqual(build.check(out), [])
            first, second = out / "og" / "example.png", out / "og" / "second.png"
            self.assertEqual(build.png_size(first.read_bytes()), (1200, 630))
            page = (out / "projects" / "example" / "index.html").read_text(encoding="utf-8")
            self.assertIn(f'content="{build.card_url("og/example.png", first)}"', page)
            drawn = first.read_bytes()
            second.write_bytes(drawn)
            self.assertIn("projects/second/: the same card as projects/example/", build.check(out))
            second.unlink()
            self.assertTrue([p for p in build.check(out) if "not a file of this site" in p])
            build.build(source, out, datetime(2026, 1, 2, tzinfo=UTC))
            self.assertEqual(first.read_bytes(), drawn)

    def test_a_description_is_long_enough_and_says_only_what_the_data_does(self) -> None:
        low, high = build.DESCRIPTION_LENGTH
        for tool, text in (
            ({"name": "a"}, ""),
            ({"name": "a", "tagline": "Short"}, "Short"),
            ({"name": "a", "tagline": "Every gate tier wired, timed and checked."}, "Checks a flow offline."),
            ({"name": "a", "tagline": "A tag"}, "word " * 80),
            ({"name": "a"}, "x" * 90 + " " + "y" * 150),
        ):
            self.assertIn(len(build.description(tool, text)), range(low, high + 1), (tool, text))
        tierline = {"name": "tierline", "tagline": "Every gate tier wired, timed and checked."}
        self.assertEqual(
            build.description(tierline, "Checks a repo's development flow **offline**: gate tiers and time budgets."),
            "Every gate tier wired, timed and checked. Checks a repo's development flow offline: gate tiers and time "
            "budgets.",
        )
        self.assertNotIn("licence", build.description({"name": "a"}, ""))

    def test_old_tool_addresses_still_answer(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "site"
            build.build(Path(__file__).parent / "testdata" / "data.json", out, datetime(2026, 1, 2, tzinfo=UTC))
            for file, to in (("tools/example", "/projects/example/"), ("projects", "/")):
                moved = (out / file / "index.html").read_text(encoding="utf-8")
                self.assertIn(f'<meta http-equiv="refresh" content="0; url={to}">', moved)
                self.assertIn(f'<link rel="canonical" href="https://docs.evocaslab.com{to}">', moved)
            feed = (out / "projects" / "example" / "releases.atom").read_text(encoding="utf-8")
            self.assertEqual((out / "tools" / "example" / "releases.atom").read_text(encoding="utf-8"), feed)
            # A moved feed keeps its id; only its own address changes.
            self.assertIn("<id>https://docs.evocaslab.com/tools/example/releases.atom</id>", feed)
            self.assertIn('rel="self" type="application/atom+xml" href="https://docs.evocaslab.com/projects/', feed)
            sitemap = (out / "sitemap.xml").read_text(encoding="utf-8")
            self.assertIn("<loc>https://docs.evocaslab.com/projects/example/</loc>", sitemap)
            self.assertNotIn("/tools/", sitemap)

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
            '<a href="#x"><text>go</text></a>',
            '<set attributeName="href" to="javascript:x()"/>',
            '<animate attributeName="xlink:href" values="#a;#b"/>',
        ):
            self.assertIsNotNone(build.svg_problem(svg.format(bad)), bad)

    def test_every_page_counts_views_and_contacts_no_other_host(self) -> None:
        self.assertEqual(set(re.findall(r"https://[^\s;']+", build.CSP)), set(build.ANALYTICS_HOSTS))
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "site"
            build.build(Path(__file__).parent / "testdata" / "data.json", out, datetime(2026, 1, 2, tzinfo=UTC))
            for page in out.rglob("*.html"):
                self.assertEqual(page.read_text(encoding="utf-8").count(build.BEACON), 1, page)
            front = out / "index.html"
            good = front.read_text(encoding="utf-8")
            self.assertIn('<meta name="author" content="EvoCASLab">', good)
            for broken, why in (
                (good.replace(build.BEACON, ""), "analytics beacon"),
                (good.replace("</body>", f"{build.BEACON}\n</body>"), "analytics beacon"),
                (good.replace("</body>", "<script src='https://example.com/a.js'></script>\n</body>"), "inline script"),
                (good.replace("</body>", "<img src='https://example.com/a.png' alt=''>\n</body>"), "not served from"),
                (good.replace('name="author"', 'name="x"'), "no author"),
            ):
                front.write_text(broken, encoding="utf-8")
                self.assertTrue([p for p in build.check(out) if why in p], why)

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

    def test_features_are_read_from_features_yaml(self) -> None:
        text = (
            "schema: 1\nfeatures:\n"
            "  - id: f.a\n    name: Alpha\n    summary: 'It''s a `thing`.'\n    status: built\n    realised_by: [x]\n"
            "  - id: f.b\n    name: Beta\n    summary: Half done.\n    status: partial\n"
            "  - id: f.c\n    name: Gamma\n    summary: Later.\n    status: planned\n"
            "  - id: f.d\n    name: Hidden\n    status: built\n    public: false\n"
            "  - id: f.e\n    name: Odd\n    status: wip\n"
        )
        found = details.features(text)
        self.assertEqual([f["name"] for f in found], ["Alpha", "Beta", "Gamma"])
        self.assertEqual(found[0]["summary"], "It's a `thing`.")

        def api(path: str) -> Any:
            return {"content": base64.b64encode(text.encode()).decode()} if path.endswith("docs/features.yaml") else None

        self.assertEqual(len(details.feature_list(api, "b", {"docs/features.yaml"})), 3)
        self.assertEqual(details.feature_list(api, "b", {"README.md"}), [])

    def test_a_tool_page_groups_features_by_status_and_says_nothing_without_them(self) -> None:
        tool = {"name": "t", "features": []}
        self.assertEqual(build.feature_section(tool), "")
        self.assertEqual(build.feature_section({"name": "t"}), "")
        tool["features"] = [
            {"name": "Gamma <b>", "summary": "Later.", "status": "planned"},
            {"name": "Alpha", "summary": "Works.", "status": "built"},
            {"name": "Beta", "summary": "", "status": "partial"},
        ]
        html = build.feature_section(tool)
        self.assertLess(html.index("<h3>Built</h3>"), html.index("<h3>Partial</h3>"))
        self.assertLess(html.index("<h3>Partial</h3>"), html.index("<h3>Planned</h3>"))
        self.assertIn("&lt;b&gt;", html)
        built = html.split("<h3>Partial</h3>")[0]
        self.assertIn("Alpha", built)
        self.assertNotIn("Gamma", built)
        only = build.feature_section({"name": "t", "features": [tool["features"][1]]})
        self.assertIn("<h3>Built</h3>", only)
        self.assertNotIn("Planned", only)

    def test_release_note_and_weeks(self) -> None:
        body = "## What's changed\n\n- **New:** a [thing](https://x) (#4)\n"
        self.assertEqual(details.release_note(body, collect._INTERNAL), ("New: a thing", None))
        self.assertIsNone(details.release_note("**Full Changelog**: https://x", collect._INTERNAL))
        pull = "https://github.com/evocaslab/example/pull/20"
        generated = f"## What's Changed\n* feat(cli): diff two runs, and judge by part by @someone in {pull}\n"
        self.assertEqual(details.release_note(generated, collect._INTERNAL), ("Diff two runs, and judge by part", pull))
        ordered = "* dev-flow: tool 0.2.1 by @a in https://github.com/evocaslab/example/pull/1\n"
        self.assertEqual(details.release_note(ordered, collect._INTERNAL), ("Tool 0.2.1", pull[:-2] + "1"))
        self.assertEqual(details.release_note(ordered + generated, collect._INTERNAL)[1], pull)
        welcome = "* @new made their first contribution in https://github.com/evocaslab/example/pull/1\n"
        self.assertIsNone(details.release_note(welcome, collect._INTERNAL))
        credited = "- fix: cargo-deny runs again by @a, @b and @dependabot[bot] in [#3](https://github.com/o/r/pull/3)"
        self.assertEqual(details.release_note(credited, collect._INTERNAL), ("Cargo-deny runs again", None))

    def test_up_to_three_notes_features_first(self) -> None:
        body = "- Tool 0.2.1\n- fix: a\n- feat: b\n- feat: c\n- feat: d\n"
        shown = [text for text, _ in details.release_notes(body, collect._INTERNAL)]
        self.assertEqual(shown, ["A", "B", "C"])  # features and fixes before "Tool 0.2.1"
        self.assertEqual(details.release_notes("- Tool 0.2.1\n", collect._INTERNAL)[0][0], "Tool 0.2.1")

    def test_a_busy_registry_is_asked_again(self) -> None:
        import io
        import urllib.error
        from unittest import mock

        busy = urllib.error.HTTPError("u", 429, "busy", {"Retry-After": "1"}, io.BytesIO(b""))  # type: ignore[arg-type]
        ok = mock.MagicMock()
        ok.__enter__.return_value = io.BytesIO(b'{"n": 1}')
        with mock.patch("urllib.request.urlopen", side_effect=[busy, ok]), mock.patch("time.sleep") as slept:
            self.assertEqual(details.web("https://x"), {"n": 1})
        slept.assert_called_once_with(1)

    def test_ci_reads_runs_not_jobs(self) -> None:
        def api(runs: list[dict[str, object]]) -> collect.Api:
            return lambda path: {"workflow_runs": runs} if "/actions/runs?head_sha=abc" in path else None

        ok = {"workflow_id": 1, "event": "push", "head_branch": "main", "conclusion": "success"}
        bad = {**ok, "conclusion": "failure"}
        self.assertEqual(details.ci_state(api([ok]), "repos/o/r", "abc"), "passing")
        self.assertEqual(details.ci_state(api([ok, bad]), "repos/o/r", "abc"), "passing")
        self.assertEqual(details.ci_state(api([bad, ok]), "repos/o/r", "abc"), "failing")
        self.assertEqual(details.ci_state(api([ok, {**bad, "workflow_id": 2}]), "repos/o/r", "abc"), "failing")
        self.assertIsNone(details.ci_state(api([{**ok, "conclusion": None}]), "repos/o/r", "abc"))
        self.assertIsNone(details.ci_state(api([]), "repos/o/r", "abc"))
        week = details.activity(datetime(2026, 3, 1, tzinfo=UTC), ["2026-02-28T00:00:00Z", "2026-01-01T00:00:00Z"], [])
        self.assertEqual((week["commits_30d"], week["weeks"][-1]["commits"], len(week["weeks"])), (1, 1, 12))
        self.assertEqual((len(week["days"]), week["days"][-2]["start"], week["days"][-2]["commits"]), (30, "2026-02-28", 1))
        months = week["months"]
        self.assertEqual((len(months), months[0]["start"], months[-1]["start"]), (12, "2025-04-01", "2026-03-01"))
        self.assertEqual([m["commits"] for m in months[-3:]], [1, 1, 0])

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

    def test_a_bar_lists_the_releases_of_its_slot(self) -> None:
        week = next(p for p in build.PERIODS if p.key == "weeks")
        slots = [{"start": "2025-12-20"}, {"start": "2025-12-27"}]
        releases = [
            {"tool": "a", "tag": "v1", "date": "2025-12-26T10:00:00Z"},
            {"tool": "a", "tag": "v2", "date": "2025-12-27T00:00:00Z"},
            {"tool": "a", "tag": "v0", "date": "2025-12-01T00:00:00Z"},
        ]
        shown = build.period_releases(slots, week, releases)
        self.assertIn('data-period="2025-12-20">', shown)
        self.assertIn('data-period="2025-12-27">', shown)
        self.assertNotIn("v0", shown)

    def test_the_vendored_ui_files_are_the_tagged_ones(self) -> None:
        # src/static/manifest.json of evocaslab/ui v0.92.1
        for name, digest in (
            ("ui.js", "ef15b9e4856b6c0d84b704eef6f8ea224bfabaceec2957115c6680986bc2435c"),
            ("ui.css", "e64132243a6d9046b9aff8e5cfcd8b134f0aa7e5ad4b8eace5997cf3f595cb53"),
            ("tokens.css", "fec8d0af4aa9b0e1c79cc3d11f46a7770eb692199b8d544c125dac12f5ae5b4f"),  # gitleaks:allow (sha256 of a public file, not a key)
            ("parts.js", "7d574f22a6357df019079312200024dc06273d211e178122ce41214e5dc8b435"),
            ("parts.css", "0811670fc365254ba47283bb94d164e3ecf6c4bfd84706d8f0fe10343e4576a7"),
            ("chart.js", "09830ac6ebc768731973cc2f5a620d339f4d0afe769b006fbdad79141bb18f63"),
            ("chart.css", "a962f59115e2fc5130b3e0d8d55fa3149fc86354291a04a8cce5981759cfc9ad"),
            # The copy of src/static/layout.css at the commit its header names, header included.
            ("layout.css", "1ee3c3b53764fae936528d02262089c246f4e9a3e3e97da9085f0c03ec3e9487"),
        ):
            data = (Path(__file__).parent / "static" / "vendor" / name).read_bytes()
            self.assertEqual(sha256(data).hexdigest(), digest, name)


class BadgeNameTest(unittest.TestCase):
    def test_every_badge_name_contains_its_visible_text(self) -> None:
        url = "https://pypi.org/project/x/"
        shown = build.badges(
            {
                "repo": "https://github.com/evocaslab/x",
                "ci": "passing",
                "stars": 1234,
                "license": "MIT",
                "downloads": [{"registry": "PyPI", "count": 1234, "url": url}],
            }
        )
        pairs = re.findall(r'aria-label="([^"]*)"[^>]*><svg.*?</svg><span>([^<]*)</span>', shown)
        self.assertEqual(len(pairs), 5, shown)
        for name, text in pairs:
            self.assertIn(text.lower(), name.lower())
        self.assertIn('aria-label="unreleased: No release yet"', shown)
        self.assertIn('aria-label="MIT licence', shown)


if __name__ == "__main__":
    unittest.main()
