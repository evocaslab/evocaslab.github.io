"""The catalog card and its details, checked on the generated HTML: python3 -m unittest."""

from __future__ import annotations

import copy
import json
import re
import tempfile
import unittest
from pathlib import Path

import build

HERE = Path(__file__).parent


class CardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        data = json.loads((HERE / "testdata/data.json").read_text(encoding="utf-8"))
        bare = copy.deepcopy(data["tools"][0])
        bare.update(name="bare", title="bare", tagline="", description="Has nothing but a repo.")
        for key in ("mission", "vision", "release", "tag", "released_at", "release_note", "releases", "install"):
            bare.pop(key, None)
        bare["downloads"] = []
        data["tools"].append(bare)
        # After the copy: "example" has a brand book to keep off the card, "bare" has none.
        data["tools"][0]["brand_book"] = "https://docs.evocaslab.com/example/brand/"
        (root / "data.json").write_text(json.dumps(data), encoding="utf-8")
        build.build(root / "data.json", root / "out")
        cls.index = (root / "out/index.html").read_text(encoding="utf-8")
        cls.script = (HERE / "static/search.js").read_text(encoding="utf-8")
        cls.css = (HERE / "static/style.css").read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def card(self, name: str) -> str:
        found = re.search(rf'<article class="ui-card tool-card" id="{name}".*?</article>', self.index, re.DOTALL)
        assert found
        return found.group(0)

    def card_without_dialog(self, name: str) -> str:
        return re.sub(r"<dialog.*?</dialog>", "", self.card(name), flags=re.DOTALL)

    def test_the_card_is_short(self) -> None:
        card = self.card_without_dialog("example")
        self.assertIn('class="tagline"', card)
        for gone in ("Mission", "Vision", "Show what a tool page holds", "Install", "Brand", "1 schema", "First release."):
            self.assertNotIn(gone, card)
            self.assertIn(gone, self.card("example"), "the dialog has it, so the card could show it")
        self.assertEqual(card.count('class="button'), 3, "two actions and the Details button")

    def test_the_details_hold_the_rest_at_a_stable_address(self) -> None:
        card = self.card("example")
        self.assertIn('id="example-details"', card)
        self.assertIn('commandfor="example-details"', card)
        for kept in ("<h4>Mission</h4>", "<h4>Vision</h4>", "Latest release", "First release."):
            self.assertIn(kept, card)

    def test_an_empty_block_is_hidden_or_says_where_it_is_filed(self) -> None:
        card = self.card("bare")
        self.assertNotIn("Mission", card)
        self.assertNotIn("Vision", card)
        self.assertRegex(card, r"No release yet\. Releases appear here after the first tag on")
        self.assertNotRegex(card, r"No release yet\.</p>")

    def test_every_link_with_a_known_kind_has_an_icon_and_its_text(self) -> None:
        page = (Path(self.tmp.name) / "out/projects/example/index.html").read_text(encoding="utf-8")
        for text in ("Atom feed of these releases", "v1.0.0 on GitHub", "Docs", "Source", "Watch releases on GitHub"):
            found = re.search(rf'<a [^>]*>(<svg class="mdi".*?</svg>)?{re.escape(text)}', page)
            self.assertTrue(found and found.group(1), f"{text} has no icon")
        self.assertEqual(len(re.findall(r'<svg class="mdi"[^>]*aria-hidden="true"', page)), page.count('<svg class="mdi"'))

    def test_every_menu_link_section_heading_and_disclosure_has_an_icon(self) -> None:
        bare: list[str] = []
        for page in sorted((Path(self.tmp.name) / "out").rglob("*.html")):
            html = page.read_text(encoding="utf-8")
            menu = re.search(r'<nav aria-label="Site">.*?</nav>', html, re.DOTALL)
            if 'http-equiv="refresh"' not in html:
                self.assertTrue(menu, f"{page}: no site menu")
            found = re.findall(r"<(?:h2|summary)\b[^>]*>(?!<svg)[^<]+", html)
            found += re.findall(r"<a [^>]*>(?!<svg)[^<]+", menu.group(0) if menu else "")
            bare += [f"{page.parent.name}/{page.name}: {tag}" for tag in found]
        self.assertEqual(bare, [])

    def test_the_script_opens_closes_and_restores_by_the_address(self) -> None:
        # Whole lines, so a name in a comment or in another listener does not count.
        lines = {line.strip() for line in self.script.splitlines()}
        for statement in (
            'const push = (dialog) => window.history.pushState({ quickLook: dialog.id }, "", `#${dialog.id}`);',
            "if (dialog.id === here() && !dialog.open) dialog.showModal();",
            "else if (dialog.id !== here() && dialog.open) dialog.close();",
            'button.addEventListener("click", () => dialog.showModal());',
            "dialog.showModal();",
            "if (window.history.state?.quickLook === dialog.id) window.history.back();",
            'else window.history.replaceState(null, "", window.location.pathname + window.location.search);',
            'window.addEventListener("hashchange", later);',
            'window.addEventListener("popstate", later);',
            'if (event.target === card && (event.key === "Enter" || event.key === " ")) {',
        ):
            self.assertIn(statement, lines)

    def test_the_highlight_moves_nothing_and_respects_reduced_motion(self) -> None:
        self.assertRegex(self.css, r"\.tool-card\.openable:hover,\s*\.tool-card\.openable:focus-within \{")
        self.assertIn(".tool-card.openable:active", self.css)
        motion = re.search(r"@media \(prefers-reduced-motion: no-preference\) \{\s*\.tool-card\.openable \{", self.css)
        self.assertTrue(motion, "the transition is only for users who accept motion")
        hover = re.search(r"\.tool-card\.openable:hover,.*?\{(.*?)\}", self.css, re.DOTALL)
        assert hover
        for shifting in ("margin", "padding", "transform", "border-width"):
            self.assertNotIn(shifting, hover.group(1))


class AskTest(unittest.TestCase):
    """`[ask]` of site.toml: one question per tool, linked to its card."""

    tools = [{"name": "docker-checks", "title": "Docker checks"}, {"name": "other", "title": "other"}]

    def test_the_real_layout_groups_and_asks_for_docker_checks(self) -> None:
        layout = build.load_layout(HERE / "site.toml")
        groups = {key: [t["name"] for t in members] for key, _, members in build.sections(self.tools, layout)}
        self.assertEqual(groups, {"checkers": ["docker-checks"], "other": ["other"]})
        self.assertIn("docker-checks", layout["ask"])

    def test_a_question_links_to_the_card_and_a_name_that_is_no_public_tool_is_left_out(self) -> None:
        page = build.questions(self.tools, {"ask": {"docker-checks": "Is it safe?", "gone": "Is it here?"}})
        self.assertIn('Is it safe? <a href="#docker-checks">Docker checks</a>', page)
        self.assertNotIn("gone", page)
        self.assertNotIn("Is it here?", page)

    def test_without_a_question_there_is_no_section(self) -> None:
        for layout in ({}, {"ask": {}}, {"ask": {"gone": "Is it here?"}}):
            self.assertEqual(build.questions(self.tools, layout), "")

    def test_a_question_is_escaped(self) -> None:
        page = build.questions(self.tools, {"ask": {"other": '<img src=x onerror="y">'}})
        self.assertNotIn("<img", page)
        self.assertIn("&lt;img src&#61;x", page)

    def test_the_front_page_shows_the_questions(self) -> None:
        data = json.loads((HERE / "testdata/data.json").read_text(encoding="utf-8"))
        for tool in data["tools"]:
            tool["kinds"] = []
        page = build.index_page(data, {"ask": {"example": "Does it work?"}})
        self.assertIn('Does it work? <a href="#example">', page.body)


if __name__ == "__main__":
    unittest.main()
