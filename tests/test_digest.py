import datetime as dt
import sys
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import digest  # noqa: E402

TZ = ZoneInfo("America/Denver")
UTC = dt.timezone.utc


def data():
    app = {"id": "a", "name": "Alpha", "kind": "app", "active": True, "repository": "o/a", "repository_url": "https://github.com/o/a", "branch": "main",
           "live_versions": [{"platform": "App Store", "version": "2.0", "date": "2026-12-16"}, {"platform": "App Store", "version": "1.9", "date": "2026-12-01"}],
           "merged": [{"number": 3, "title": "Fix it", "merged_at": "2026-12-15T18:00:00Z", "url": "https://github.com/o/a/pull/3"},
                      {"number": 2, "title": "Template sync", "merged_at": "2026-12-16T18:00:00Z", "url": "https://github.com/o/a/pull/2"},
                      {"number": 1, "title": "Old", "merged_at": "2026-12-01T18:00:00Z", "url": "https://github.com/o/a/pull/1"}],
           "work": {"weeks": [{"hours": 1, "sessions": [], "agent_commits": 2}, {"hours": 5, "sessions": [{}], "agent_commits": 9}]},
           "sync": {"behind_count": 2, "stamp": {"commit": "abcdef0123456789"}}}
    return {"collected_at": "2026-12-18T01:00:00Z", "apps": [app], "weeks": [{"start": "2026-12-09T12:00:00Z", "end": "2026-12-16T12:00:00Z"}, {"start": "2026-12-16T12:00:00Z", "end": "2026-12-23T12:00:00Z"}],
            "pull_requests": [{"tier": "owner", "app_name": "Alpha", "number": 9, "url": "https://github.com/o/a/pull/9", "title": "Pages", "checks": "passing", "held": False}],
            "rollouts": [{"number": 1, "state": "open", "url": "https://github.com/o/r/issues/1", "title": "One thing", "items": [{"name": "Alpha", "done": False}, {"name": "Beta", "done": True}]}]}


class Window(unittest.TestCase):
    def test_a_week_name_gives_monday_to_monday_in_the_fleet_zone(self):
        name, s, e = digest.week_window("2026-W51", dt.datetime(2027, 1, 20, tzinfo=UTC), TZ)
        self.assertEqual((name, s.date().isoformat(), e.date().isoformat()), ("2026-W51", "2026-12-14", "2026-12-21"))

    def test_the_current_week_ends_now_and_a_monday_run_covers_the_week_just_ended(self):
        thu = dt.datetime(2026, 12, 17, 22, 0, tzinfo=UTC)
        name, s, e = digest.week_window(None, thu, TZ)
        self.assertEqual((name, e), ("2026-W51", thu))
        mon = dt.datetime(2026, 12, 21, 13, 0, tzinfo=UTC)
        self.assertEqual(digest.week_window(None, mon, TZ)[0], "2026-W51")

    def test_twelve_hour_times(self):
        self.assertEqual(digest.clock(dt.datetime(2026, 12, 17, 20, 30, tzinfo=UTC), TZ), "December 17, 2026, 1:30 PM")
        self.assertEqual(digest.clock(dt.datetime(2026, 12, 17, 7, 5, tzinfo=UTC), TZ), "December 17, 2026, 12:05 AM")


class Text(unittest.TestCase):
    def make(self, needs):
        name, s, e = digest.week_window("2026-W51", dt.datetime(2026, 12, 18, 1, 0, tzinfo=UTC), TZ)
        return digest.build(data(), {"readings": [{"used_percentage": 21.4, "resets_at": 1798027200, "read_at": 1797545807}]}, name, s, e, TZ, needs, 12, "o/r")

    def test_shipped_items_are_this_week_only_with_links(self):
        t = self.make([])
        self.assertIn("Version 2.0 live on App Store, December 16.", t)
        self.assertNotIn("1.9", t)
        self.assertIn("[#3](https://github.com/o/a/pull/3)", t)
        self.assertNotIn("Old", t)
        self.assertIn("1 template sync pull request merged.", t)

    def test_each_section_is_there(self):
        t = self.make([{"app": "Alpha", "text": "Approve it", "source": {"label": "o/a #9", "url": "https://github.com/o/a/pull/9"}}])
        for h in ("## What shipped", "## Agent work", "## Waiting on the owner", "## Rollouts open", "## Pull requests waiting", "## Template sync", "## Usage"):
            self.assertIn(h, t)
        self.assertIn("5 hours", t)
        self.assertIn("Alpha: Approve it ([o/a #9](https://github.com/o/a/pull/9))", t)
        self.assertIn("1 of 2 done; open for Alpha.", t)
        self.assertIn("Ask first: 1 pull request:", t)
        self.assertIn("behind by 2 files, last synced to template abcdef012.", t)
        self.assertIn("21% of the week used", t)

    def test_a_failed_needs_lookup_says_so_and_empty_says_nothing_waits(self):
        self.assertIn("Could not compute the verified list", self.make(None))
        self.assertIn("Nothing confirmed is waiting.", self.make([]))

    def test_no_emojis_or_twenty_four_hour_times(self):
        t = self.make([])
        self.assertTrue(t.isascii() or all(ord(c) < 0x2600 for c in t))
        self.assertNotRegex(t, r"\b(1[3-9]|2[0-3]):\d\d\b")


if __name__ == "__main__":
    unittest.main()
