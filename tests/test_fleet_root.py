"""The tools work on a fleet that is not the one their code sits in."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CODE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CODE / "tools"))
import collect  # noqa: E402

# Runs the real collector as a person would, with GitHub and git made up.
RUN = """
import sys
sys.path.insert(0, sys.argv[1])
import collect

def get(self, path, params=None, allow_404=False):
    self.calls += 1
    if path.endswith("/releases/latest"):
        return None
    if path.endswith("/actions/workflows"):
        return {"workflows": []}
    if path.endswith("/actions/runs"):
        return {"workflow_runs": []}
    if path.count("/") == 3 and path.startswith("/repos/"):
        return {"private": False, "open_issues_count": 0}
    return []

def no_network(*a, **k):
    raise RuntimeError("no network in a test")

collect.GitHub.get = get
collect.history_clone = collect.shallow_clone = no_network
collect.token = lambda: None
sys.argv = ["collect.py"]
sys.exit(collect.main())
"""

FLEET = {"template": "someone/template", "fleet_repository": "someone/fleet", "apps": [
    {"id": "one", "name": "One", "kind": "app", "repository": "someone/one", "branch": "main", "platforms": ["web"]}]}


class ElsewhereFleet(unittest.TestCase):
    # MEASURES (feature): a fleet in its own folder gets its own apps on its page, and nothing of this fleet's
    # IF RED (3): stop the release; another person's page would show this owner's apps or words
    # SEEN RED: tools/collect.py: `os.environ.get("FLEET_ROOT") or ` -> ``
    def test_collect_writes_that_fleets_data_and_nothing_of_the_owners(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "theirs"
            root.mkdir()
            (root / "fleet.json").write_text(json.dumps(FLEET))
            r = subprocess.run([sys.executable, "-c", RUN, str(CODE / "tools")], capture_output=True, text=True,
                               timeout=120, env={**os.environ, "FLEET_ROOT": str(root)})
            self.assertEqual(r.returncode, 0, r.stderr)
            out = root / "data" / "fleet.json"
            self.assertTrue(out.is_file(), "the data was not written beside that fleet.json")
            text = out.read_text()
            self.assertEqual([a["id"] for a in json.loads(text)["apps"]], ["one"])
            self.assertNotIn("bhwilkoff", text)
            self.assertNotIn("America/Denver", text)


class Many(unittest.TestCase):
    class GH:
        def __init__(self, n):
            self.detail = []
            self.rows = [{"number": i, "title": "t", "html_url": "u", "user": {"login": "x", "type": "User"},
                          "head": {"sha": f"s{i}", "ref": "b"}, "base": {"sha": "b"}, "body": "",
                          "created_at": "2026-12-01T00:00:00Z", "updated_at": "2026-12-01T00:00:00Z",
                          "draft": False} for i in range(n)]

        def get(self, path, params=None, allow_404=False):
            if path.endswith("/pulls"):
                return self.rows
            if path.endswith("/files"):
                self.detail.append(path)
                return []
            if path.endswith("/check-runs"):
                return {"check_runs": []}
            if path.endswith("/status"):
                return {"statuses": []}
            return []

    # MEASURES (function): an app with a hundred open pull requests does not stall the whole fleet's update
    # IF RED (2): fix before merging; a stranger's first collection would time out
    # SEEN RED: tools/collect.py: `for pr in rows[:PR_CAP]:` -> `for pr in rows:`
    def test_a_hundred_open_pull_requests_read_thirty_and_say_so(self):
        gh, capped = self.GH(100), []
        out = collect.src_pulls(gh, "someone/one", False, collect.now(), capped=capped)
        self.assertEqual(len(gh.detail), 30)
        self.assertEqual(len(out), 30)
        self.assertEqual(capped, [100])


if __name__ == "__main__":
    unittest.main()
