"""The rules that must hold whatever GitHub answers: python3 -m unittest."""

from __future__ import annotations

import unittest
from datetime import UTC, datetime
from typing import Any

import collect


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


if __name__ == "__main__":
    unittest.main()
