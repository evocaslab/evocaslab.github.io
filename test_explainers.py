"""The tool explainers (explainers/<name>.md) and their pages: python3 -m unittest."""

from __future__ import annotations

import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

import build
import explainers

DATA = Path(__file__).parent / "testdata" / "data.json"
SAMPLE = """---
name: demo
status: coming
summary: Does one thing well.
---

# demo (coming)

## The problem

A `<b>` tag and **bold** and <https://example.com/x>.

- one
  more
- two

```bash
echo "<hi>"
```
"""


class ParseTest(unittest.TestCase):
    def test_renders_the_subset_and_escapes_the_rest(self) -> None:
        item = explainers.parse(SAMPLE)
        self.assertEqual((item.name, item.status, item.title), ("demo", "coming", "demo (coming)"))
        self.assertIn("<h2>The problem</h2>", item.body)
        self.assertIn("<code>&lt;b&gt;</code>", item.body)
        self.assertIn("<strong>bold</strong>", item.body)
        self.assertIn('<a href="https://example.com/x">https://example.com/x</a>', item.body)
        self.assertIn("<li>one more</li>", item.body)
        self.assertIn("<pre><code>echo \"&lt;hi&gt;\"</code></pre>", item.body)

    def test_refuses_a_bad_file(self) -> None:
        for text in (
            SAMPLE.replace("status: coming", "status: odd"),
            SAMPLE.replace("summary: Does one thing well.\n", ""),
            SAMPLE.replace("```bash", "```bash\n", 1).rsplit("```", 1)[0],
            SAMPLE.replace("## The problem", "#### deep"),
            "no front matter",
        ):
            with self.assertRaises(ValueError):
                explainers.parse(text)

    def test_the_shipped_explainers_parse(self) -> None:
        found = explainers.load(Path(__file__).parent / "explainers")
        self.assertTrue({"svgward", "dossier", "ui", "atlas", "ommascan", "belay"} <= set(found))


class PageTest(unittest.TestCase):
    def test_a_tool_without_a_project_gets_a_page_and_a_listing(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "site"
            build.build(DATA, out, datetime(2026, 1, 2, tzinfo=UTC))
            page = (out / "tools/belay/index.html").read_text(encoding="utf-8")
            self.assertIn('rel="canonical" href="https://docs.evocaslab.com/tools/belay/"', page)
            self.assertIn("belay (coming)", page)
            self.assertIn('href="/tools/belay/"', (out / "index.html").read_text(encoding="utf-8"))
            self.assertIn("https://docs.evocaslab.com/tools/belay/", (out / "sitemap.xml").read_text(encoding="utf-8"))
            self.assertEqual(build.check(out), [])
            page_file = out / "tools/belay/index.html"
            page_file.write_text(page.replace('<meta http-equiv="Content-Security-Policy"', "<meta "), encoding="utf-8")
            self.assertTrue(any("CSP" in problem for problem in build.check(out)))

    def test_a_project_shows_its_intro(self) -> None:
        item = explainers.parse(SAMPLE.replace("name: demo", "name: example"), "example.md")
        tool = {"name": "example", "repo": "https://github.com/evocaslab/example", "intro": True}
        page = build.tool_page(tool, "text", Path(__file__).parent / "static" / "og-card.png", item)
        self.assertIn('id="intro"', page.body)
        self.assertIn('href="/projects/example/#intro"', build.action_links(tool))


if __name__ == "__main__":
    unittest.main()
