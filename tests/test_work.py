import datetime as dt
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import work  # noqa: E402

UTC = dt.timezone.utc
CFG = {"reset_weekday": "wednesday", "reset_time": "05:00", "time_zone": "America/Denver"}
SESSION = "https://claude.ai/code/session_AAA"
CLAUDE = "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"


def commit(repo, files, subject, when, author="Ben", body=""):
    for f in files:
        p = Path(repo) / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(p.read_text() + "x\n" if p.exists() else "x\n")
    env = {**os.environ, "GIT_AUTHOR_NAME": author, "GIT_AUTHOR_EMAIL": "a@x", "GIT_COMMITTER_NAME": author,
           "GIT_COMMITTER_EMAIL": "a@x", "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}
    subprocess.run(["git", "-C", repo, "add", "-A"], check=True, env=env)
    msg = subject + ("\n\n" + body if body else "")
    subprocess.run(["git", "-C", repo, "commit", "-q", "-m", msg], check=True, env=env)


class Weeks(unittest.TestCase):
    def test_week_starts_at_five_am_exactly(self):
        # December 16, 2026 5:00 AM MST is 12:00 UTC.
        at = dt.datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
        self.assertEqual(work.week_start(at, CFG), at)
        before = at - dt.timedelta(seconds=1)
        self.assertEqual(work.week_start(before, CFG), dt.datetime(2026, 12, 9, 12, 0, tzinfo=UTC))

    def test_five_weeks_oldest_first_and_contiguous(self):
        ws = work.weeks(dt.datetime(2026, 12, 17, 20, 0, tzinfo=UTC), CFG)
        self.assertEqual(len(ws), 5)
        self.assertEqual(ws[-1], {"start": "2026-12-16T12:00:00Z", "end": "2026-12-23T12:00:00Z"})
        for a, b in zip(ws, ws[1:]):
            self.assertEqual(a["end"], b["start"])

    def test_the_clock_change_of_march_14_2027_is_exact(self):
        # Wednesday March 10 5:00 AM is MST (UTC-7); Wednesday March 17 5:00 AM is MDT (UTC-6).
        ws = work.weeks(dt.datetime(2027, 3, 18, 0, 0, tzinfo=UTC), CFG)
        cur = ws[-1]
        self.assertEqual(cur["start"], "2027-03-17T11:00:00Z")
        self.assertEqual(ws[-2]["start"], "2027-03-10T12:00:00Z")
        self.assertEqual(ws[-2]["end"], "2027-03-17T11:00:00Z")


class Attribution(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        subprocess.run(["git", "init", "-q", "-b", "main", self.repo], check=True)
        T = "2026-12-17T09:%02d:00-07:00"
        commit(self.repo, ["src/a.swift"], "Design audit: every surface", T % 5, "Ben", f"{CLAUDE}\nClaude-Session: {SESSION}")
        commit(self.repo, ["src/b.swift"], "Second commit in the session", T % 20, "Ben", f"{CLAUDE}\nClaude-Session: {SESSION}")
        commit(self.repo, ["src/c.swift"], "Claude without a link", "2026-12-17T10:10:00-07:00", "Ben", CLAUDE)
        commit(self.repo, ["data/x.json"], "Fleet data collected", "2026-12-17T10:30:00-07:00", "github-actions[bot]")
        commit(self.repo, [".claude/skills/a/SKILL.md", "AGENTS.md"], "Shared files only, by hand", "2026-12-17T11:00:00-07:00")
        commit(self.repo, ["README.md"], "By hand", "2026-12-17T12:00:00-07:00")
        commit(self.repo, ["src/d.swift"], "Squash merge of an agent pull request (#7)", "2026-12-17T13:00:00-07:00")
        commit(self.repo, [".claude/skills/b/SKILL.md"], "Skills from plugins (#8)", "2026-12-17T14:00:00-07:00")
        self.now = dt.datetime(2026, 12, 17, 22, 0, tzinfo=UTC)
        self.weeks = work.weeks(self.now, CFG)
        self.prs = [
            {"number": 7, "title": "x", "merged_at": "2026-12-17T20:00:00Z", "head": {"ref": "claude/thing"},
             "user": {"login": "bhwilkoff", "type": "User"}, "body": "Generated with [Claude Code](https://claude.com/claude-code)",
             "merge_commit_sha": "none", "html_url": "u"},
            {"number": 8, "title": "Skills from plugins", "merged_at": "2026-12-17T21:00:00Z", "head": {"ref": "fleet/skills-from-plugins"},
             "user": {"login": "bhwilkoff", "type": "User"}, "body": "", "merge_commit_sha": "none", "html_url": "u"},
        ]

    def tearDown(self):
        self.tmp.cleanup()

    def run_it(self, prs=None):
        commits = work.read_commits(self.repo, 35)
        return work.summarize(commits, self.prs if prs is None else prs, self.weeks, "America/Denver", ["2026-12-17"])

    def test_counts_and_sessions(self):
        cur = self.run_it()["weeks"][-1]
        self.assertEqual(cur["agent_commits"], 4)
        self.assertEqual(cur["automated_commits"], 1)
        self.assertEqual(cur["upkeep_commits"], 2)
        self.assertEqual(cur["other_commits"], 1)
        self.assertEqual(cur["ticks"], 1)
        self.assertEqual(len(cur["sessions"]), 1)
        s = cur["sessions"][0]
        self.assertEqual((s["url"], s["commits"]), (SESSION, 2))
        self.assertEqual(s["name"], "Design audit: every surface")
        self.assertEqual(cur["no_session_link"], [{"day": "2026-12-17", "commits": 1}])
        self.assertEqual(cur["prs_merged"], {"agent": 1, "owner": 0, "bot": 0})

    def test_hours_count_distinct_clock_hours_in_the_owners_time_zone(self):
        # 9:05 and 9:20 share an hour; 10:10 and 13:00 are two more.
        self.assertEqual(self.run_it()["weeks"][-1]["hours"], 3)

    def test_bot_and_upkeep_commits_count_zero_hours(self):
        # Negative control: only bot, shared-files, and fleet commits.
        tmp = tempfile.TemporaryDirectory()
        r = tmp.name
        subprocess.run(["git", "init", "-q", "-b", "main", r], check=True)
        commit(r, ["data/x.json"], "Fleet data collected", "2026-12-17T10:30:00-07:00", "github-actions[bot]")
        commit(r, ["tools/a.py"], "By hand, shared files", "2026-12-17T11:00:00-07:00")
        commit(r, ["src/x.py"], "Skills (#8)", "2026-12-17T14:00:00-07:00")
        s = work.summarize(work.read_commits(r, 35), self.prs, self.weeks, "America/Denver")
        cur = s["weeks"][-1]
        self.assertEqual((cur["hours"], cur["agent_commits"]), (0, 0))
        self.assertIsNone(s["last_agent_work"])
        tmp.cleanup()

    def test_a_claude_commit_without_a_link_is_never_a_session(self):
        cur = self.run_it()["weeks"][-1]
        self.assertTrue(all(s["url"] == SESSION for s in cur["sessions"]))

    def test_the_fleet_pull_request_is_upkeep_not_app_work(self):
        up = work.upkeep({"o/app": self.prs})
        self.assertEqual([u["number"] for u in up], [8])
        cur = self.run_it()["weeks"][-1]
        self.assertEqual(cur["prs_merged"]["owner"] + cur["prs_merged"]["agent"], 1)

    def test_one_session_in_two_repositories_says_so(self):
        a = {"weeks": [{"sessions": [{"url": SESSION, "also_in": []}]}]}
        b = {"weeks": [{"sessions": [{"url": SESSION, "also_in": []}]}]}
        c = {"weeks": [{"sessions": [{"url": "other", "also_in": []}]}]}
        work.link_sessions({"a": a, "b": b, "c": c})
        self.assertEqual(a["weeks"][0]["sessions"][0]["also_in"], ["b"])
        self.assertEqual(c["weeks"][0]["sessions"][0]["also_in"], [])


if __name__ == "__main__":
    unittest.main()
