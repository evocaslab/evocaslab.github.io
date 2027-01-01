"""Parsing rules and build guards that each need a test of their own: python3 -m unittest."""

from __future__ import annotations

import io
import json
import re
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from datetime import UTC, datetime
from email.message import Message
from pathlib import Path
from typing import Any
from unittest import mock

import build
import collect
import details

HERE = Path(__file__).parent
SVG = '<svg xmlns="http://www.w3.org/2000/svg">{}</svg>'


class ParsingTest(unittest.TestCase):
    def test_a_css_escape_in_an_attribute_is_refused(self) -> None:
        for bad in (
            '<rect style="fill:\\75rl(https://example.com/a)"/>',
            '<rect fill="u\\72l(https://example.com/a)"/>',
        ):
            self.assertIsNotNone(build.svg_problem(SVG.format(bad)), bad)
        self.assertIsNone(build.svg_problem(SVG.format('<rect data-name="a\\b" style="fill:url(#g)"/>')))

    def test_a_commit_reference_takes_only_its_own_brackets(self) -> None:
        self.assertEqual(details.plain_item("- Fix (abc1234) in the parser (twice)"), "Fix in the parser (twice)")
        self.assertEqual(details.plain_item("- Fix (#12, R-1) in the parser"), "Fix in the parser")

    def test_a_brand_word_in_braces_ends_at_the_comma(self) -> None:
        self.assertEqual(details.brand_word("tagline: {en: A, uk: B}\n", "tagline"), "A")
        self.assertEqual(details.brand_word("tagline:\n  en: One, two\n", "tagline"), "One, two")

    def test_search_leaves_a_handled_key_alone(self) -> None:
        script = (HERE / "static" / "search.js").read_text(encoding="utf-8")
        handler = script.split('document.addEventListener("keydown"', 1)[1].split("reset()", 1)[0]
        self.assertRegex(handler, r"if \(event\.defaultPrevented\b[^\n]*\) return;")
        # parts.js must have listened first, or it has not used the key yet.
        self.assertLess(build.SCRIPT.index("parts.js"), build.SCRIPT.index("search.js"))

    def test_the_readme_names_what_the_gate_downloads(self) -> None:
        source = (HERE / "og_card.py").read_text(encoding="utf-8")
        needed = re.findall(r'"([\w-]+)==', source.split("# ///")[1])
        readme = (HERE / "README.md").read_text(encoding="utf-8")
        gate = readme.split("`just q-check`, the gate", 1)[1].split("\n- ", 1)[0]
        for name in needed:
            self.assertIn(name, gate)


class GuardTest(unittest.TestCase):
    out: Path

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name) / "site"
        build.build(HERE / "testdata" / "data.json", self.out, datetime(2026, 1, 2, tzinfo=UTC))
        self.assertEqual(build.check(self.out), [])

    def test_a_missing_required_file_is_reported(self) -> None:
        for name in ("404.html", "robots.txt", "sitemap.xml", "llms.txt", "CNAME", ".well-known/security.txt", "search.js"):
            path = self.out / name
            kept = path.read_bytes()
            path.unlink()
            self.assertIn(f"{self.out}: {name} is missing", build.check(self.out))
            path.write_bytes(kept)

    def test_a_tampered_or_moved_csp_is_reported(self) -> None:
        front = self.out / "index.html"
        good = front.read_text(encoding="utf-8")
        tag = re.search(r'<meta http-equiv="Content-Security-Policy" content="[^"]*">', good)
        assert tag
        for broken in (
            good.replace("default-src", "default-src *", 1),
            good.replace(tag[0], "", 1).replace("</head>", f"{tag[0]}\n</head>", 1),
        ):
            self.assertNotEqual(broken, good)
            front.write_text(broken, encoding="utf-8")
            self.assertIn("index.html: the CSP meta tag is missing, changed or not first in <head>", build.check(self.out))


class SvgDeclarationTest(unittest.TestCase):
    def test_a_doctype_entity_or_stylesheet_instruction_is_refused(self) -> None:
        plain = SVG.format("")
        for text in (
            f"<!DOCTYPE svg>{plain}",
            # ENTITY only parses inside a DOCTYPE; in a comment it shows that the word alone is refused.
            SVG.format('<!-- <!ENTITY x "y"> -->'),
            f'<?xml-stylesheet href="a.css"?>{plain}',
        ):
            self.assertEqual(build.svg_problem(text), "a DOCTYPE, entity or stylesheet instruction", text)


class CollectGuardTest(unittest.TestCase):
    def run_main(self, tools: list[Any]) -> tuple[int, bool]:
        data = {"tools": tools, "releases": [], "changes": [], "schemas": [], "served_schemas": []}
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "data.json"
            with (
                mock.patch.object(collect, "collect", return_value=data),
                mock.patch.object(sys, "argv", ["collect.py", "--out", str(out)]),
                redirect_stdout(io.StringIO()),
                redirect_stderr(io.StringIO()),
            ):
                code = collect.main()
            return code, out.exists()

    def test_nothing_is_written_when_no_tool_is_found(self) -> None:
        self.assertEqual(self.run_main([]), (1, False))
        self.assertEqual(self.run_main([{"name": "a"}]), (0, True))

    def test_github_reads_json_and_takes_only_not_found_for_nothing(self) -> None:
        def failing(code: int) -> urllib.error.HTTPError:
            return urllib.error.HTTPError("https://api.github.com/x", code, "no", Message(), io.BytesIO())

        with mock.patch.dict("os.environ", {"GITHUB_TOKEN": "t"}), mock.patch("urllib.request.urlopen") as urlopen:
            urlopen.return_value = io.BytesIO(json.dumps({"a": 1}).encode())
            self.assertEqual(collect.github("repos/o/r"), {"a": 1})
            request = urlopen.call_args.args[0]
            self.assertEqual(request.full_url, f"{collect.API}/repos/o/r")
            self.assertEqual(request.get_header("Authorization"), "Bearer t")
            for code in (404, 409):
                urlopen.side_effect = failing(code)
                self.assertIsNone(collect.github("repos/o/r"))
            for code in (403, 500):
                urlopen.side_effect = failing(code)
                with self.assertRaises(urllib.error.HTTPError):
                    collect.github("repos/o/r")


if __name__ == "__main__":
    unittest.main()
