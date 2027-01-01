"""The Follow block, the README badge and the QR code of a project page: python3 -m unittest."""

from __future__ import annotations

import re
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

import build
import qr

DATA = Path(__file__).parent / "testdata" / "data.json"
TOOL = {"name": "a", "release": "v1.2.3", "repo": "https://github.com/evocaslab/a", "releases": [{"tag": "v1.2.3"}]}


class FollowTest(unittest.TestCase):
    def built(self) -> Path:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        out = Path(folder.name) / "site"
        build.build(DATA, out, datetime(2026, 1, 2, tzinfo=UTC))
        return out

    def test_the_project_page_follows_the_feed_and_the_github_watch(self) -> None:
        block = build.follow_block(TOOL)
        feed = "https://docs.evocaslab.com/projects/a/releases.atom"
        self.assertIn(f"<code>{feed}</code>", block)
        self.assertIn(f'<ui-copy data-text="{feed}">', block)  # the kit's copy button, plain text without script
        self.assertIn('href="https://github.com/evocaslab/a/subscription"', block)
        self.assertEqual(build.feed_path(TOOL), "/projects/a/releases.atom")
        # No release, no feed to offer; no repo, no watch link; the badge is there either way.
        bare = build.follow_block({"name": "b"})
        self.assertNotIn("releases.atom", bare)
        self.assertNotIn("subscription", bare)
        self.assertNotIn("Follow", bare)
        self.assertIn("/badges/b.svg", bare)

    def test_the_badge_shows_name_and_version_in_the_brand_colour(self) -> None:
        svg = build.badge_svg(TOOL)
        self.assertIsNone(build.svg_problem(svg))
        for text in (">a</text>", ">v1.2.3</text>", f'fill="{build.BADGE_COLOR}"', 'aria-label="a: v1.2.3"'):
            self.assertIn(text, svg)
        self.assertIn(">unreleased</text>", build.badge_svg({"name": "n"}))
        self.assertIn(build.BADGE_PENDING_COLOR, build.badge_svg({"name": "n"}))
        # A tag stands in for a release; markup in a version is escaped, never drawn.
        self.assertIn(">v0.9</text>", build.badge_svg({"name": "n", "tag": "v0.9"}))
        self.assertNotIn("<b>", build.badge_svg({"name": "n", "release": "<b>"}))
        self.assertEqual(
            build.badge_markdown(TOOL),
            "[![a release](https://docs.evocaslab.com/badges/a.svg)](https://docs.evocaslab.com/projects/a/)",
        )

    def test_the_build_serves_each_badge_and_qr_and_the_page_offers_them(self) -> None:
        out = self.built()
        page = (out / "projects" / "example" / "index.html").read_text(encoding="utf-8")
        for text in ('<section class="follow"', 'href="/projects/example/releases.atom"', 'src="/badges/example.svg"'):
            self.assertIn(text, page)
        self.assertIn(">v1.0.0</text>", (out / "badges" / "example.svg").read_text(encoding="utf-8"))
        self.assertTrue((out / "qr" / "example.svg").is_file())
        self.assertEqual(build.check(out), [])
        # The check refuses a badge that could run script, and a project whose badge is missing.
        (out / "badges" / "example.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', encoding="utf-8"
        )
        self.assertTrue([p for p in build.check(out) if p.startswith("badges/example.svg") and "script" in p])
        (out / "qr" / "example.svg").unlink()
        self.assertTrue([p for p in build.check(out) if "qr/example.svg is missing" in p])

    def test_the_details_dialog_has_a_qr_of_the_canonical_url_without_script_or_outside_request(self) -> None:
        out = self.built()
        front = (out / "index.html").read_text(encoding="utf-8")
        dialog = front[front.index('<dialog class="quick-look"') :]
        dialog = dialog[: dialog.index("</dialog>")]
        self.assertRegex(dialog, r'<details class="qr"><summary class="button"><svg class="mdi"[^>]*><path d="[^"]+"/></svg>QR code</summary>')
        self.assertIn('<img src="/qr/example.svg"', dialog)
        self.assertIn("<code>https://docs.evocaslab.com/projects/example/</code>", dialog)
        svg = (out / "qr" / "example.svg").read_text(encoding="utf-8")
        self.assertIsNone(build.svg_problem(svg))
        self.assertEqual(svg, build.qr_svg({"name": "example"}))
        # The drawn modules are those of the encoder for the canonical URL.
        url = "https://docs.evocaslab.com/projects/example/"
        self.assertEqual(svg, qr.svg(qr.encode(url, "M").modules, f"QR code of {url}"))
        self.assertIsNone(re.search(r"<script|\sstyle=|href=", svg))

    def test_the_page_stays_complete_without_script(self) -> None:
        page = (self.built() / "projects" / "example" / "index.html").read_text(encoding="utf-8")
        # The feed URL and the snippet are plain text; the copy buttons are an extra on top.
        self.assertIn("<code>[![example release](https://docs.evocaslab.com/badges/example.svg)]", page)
        self.assertIn("<code>https://docs.evocaslab.com/projects/example/releases.atom</code>", page)


if __name__ == "__main__":
    unittest.main()
