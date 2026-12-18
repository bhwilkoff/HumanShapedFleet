"""Cloud sessions block GraphQL, and every `gh pr`, `gh issue`, `gh repo`, and `gh search`
subcommand uses it. No tool may call one; GitHub goes through tools/ghrest.py (REST)."""
import re
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
FORBIDDEN = re.compile(r"""(?:^|[\[("'\s])gh["',\s]+(pr|issue|repo|search)["'\s\]]|api\.github\.com/graphql|["']graphql["']|\bgh\s+auth\s+status""", re.I)


def offenders(text: str) -> list[str]:
    return [l.strip() for l in text.splitlines() if FORBIDDEN.search(l)]


class NoGraphQL(unittest.TestCase):
    def test_no_tool_calls_a_graphql_subcommand(self):
        found = {}
        for f in sorted(TOOLS.rglob("*.py")):
            if f.name == "ghrest.py" or "__pycache__" in f.parts:
                continue
            hit = offenders(f.read_text())
            if hit:
                found[str(f.relative_to(TOOLS))] = hit
        self.assertEqual(found, {})

    def test_the_check_catches_each_banned_form(self):  # negative control
        for bad in ['subprocess.run(["gh", "pr", "list"])', 'run([gh, "issue", "edit", n])',
                    "gh repo view", 'cmd = ["gh", "search", "prs"]', 'gh("api", "graphql")', "gh auth status"]:
            self.assertTrue(offenders(bad), bad)
        self.assertFalse(offenders('ghrest.api("repos/o/r/pulls")'))


if __name__ == "__main__":
    unittest.main()
