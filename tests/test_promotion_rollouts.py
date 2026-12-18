import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import promotion  # noqa: E402
import rollouts  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "promotion"


def doc(name):
    return promotion.read((FIX / name).read_text())


class Announced(unittest.TestCase):
    def test_ear_drama_has_nothing_announced_and_a_quoted_phrase_is_not_an_answer(self):
        p = doc("ear-drama.md")
        self.assertEqual((p["announced"], p["declined"]), ([], []))

    def test_ear_drama_slots(self):
        self.assertEqual(doc("ear-drama.md")["owner_slots_open"], 3)

    def test_every_app_file_reads(self):
        for n in ("tidbits-trivia.md", "bsky-dreams.md", "archive-watch.md"):
            p = doc(n)
            self.assertTrue(p["found_announced_section"], n)
            self.assertEqual(p["announced"], [], n)

    def test_a_row_and_an_on_purpose_line(self):
        text = """## Announced

| Date | Version | Where | Link |
|---|---|---|---|
| December 20, 2026 | 1.2.9 | Bluesky | https://bsky.app/x |
| | | | |

Version 1.3.0 not announced, on purpose: a fix only.
"""
        p = promotion.read(text)
        self.assertEqual((p["announced"], p["declined"]), (["1.2.9"], ["1.3.0"]))

    def test_negative_control_version_in_another_section_is_not_announced(self):
        p = promotion.read("## One line\n1.2.9 is great\n\n## Announced\n\n| Date | Version | Where | Link |\n|---|---|---|---|\n")
        self.assertEqual(p["announced"], [])

    def test_a_heading_inside_a_fence_is_ignored(self):
        p = promotion.read("```\n## Announced\n| 1 | 9.9 |\n```\n## Announced\n")
        self.assertEqual(p["announced"], [])

    def test_a_slot_filled_in_is_not_counted(self):
        p = promotion.read("## One line\nA real line.\n\n## Paragraph\nFor the owner to write.\n")
        self.assertEqual(p["owner_slots_open"], 1)


class Unannounced(unittest.TestCase):
    LIVE = [{"store": "App Store", "platform": "iPhone", "version": "1.2.9", "date": "2026-12-07"},
            {"store": "App Store", "platform": "Mac", "version": "1.2.9", "date": "2026-12-08"},
            {"store": "Roku", "platform": "Roku", "version": "1.0.82", "date": None},
            {"store": "Web", "platform": "Web", "version": "64f50b4", "date": None},
            {"store": "Fire", "platform": "Fire TV", "version": "1.42.6 (vc57)", "date": None}]

    def test_grouped_by_version_with_platforms_and_newest_date(self):
        u = promotion.unannounced({"announced": [], "declined": []}, self.LIVE)
        self.assertEqual([g["version"] for g in u], ["1.42.6", "1.2.9", "1.0.82"])
        g = next(x for x in u if x["version"] == "1.2.9")
        self.assertEqual((g["platforms"], g["date"]), (["iPhone", "Mac"], "2026-12-08"))

    def test_announced_and_declined_versions_drop_out(self):
        u = promotion.unannounced({"announced": ["1.2.9"], "declined": ["1.0.82"]}, self.LIVE)
        self.assertEqual([g["version"] for g in u], ["1.42.6"])

    def test_a_commit_hash_is_not_a_version(self):
        u = promotion.unannounced({"announced": [], "declined": []}, [self.LIVE[3]])
        self.assertEqual(u, [])


APPS = [{"id": "ear-drama", "name": "Ear Drama"}, {"id": "tidbits-trivia", "name": "Tidbits Trivia"},
        {"id": "human-shaped", "name": "Human Shaped"}]


def issue(body, **kw):
    return {"number": 9, "title": "One support address", "html_url": "https://github.com/o/r/issues/9", "state": "open",
            "created_at": "2026-12-17T00:00:00Z", "closed_at": None, "labels": [{"name": "rollout"}], "body": body, **kw}


class Rollouts(unittest.TestCase):
    def test_boxes_by_app_with_links(self):
        r = rollouts.parse(issue("""Intro text.
- [ ] Ear Drama ([pull request 6](https://github.com/bhwilkoff/Ear-Drama/pull/6))
- [x] Tidbits Trivia https://github.com/bhwilkoff/Tidbits-Trivia/pull/5
- [ ] Human Shaped: nothing to do
- [ ] A made-up app
"""), APPS)
        self.assertEqual([(i["app"], i["done"], i["link"]) for i in r["items"]], [
            ("ear-drama", False, "https://github.com/bhwilkoff/Ear-Drama/pull/6"),
            ("tidbits-trivia", True, "https://github.com/bhwilkoff/Tidbits-Trivia/pull/5"),
            ("human-shaped", False, None)])
        self.assertEqual(r["unmatched_boxes"], 1)

    def test_a_link_off_github_is_dropped(self):
        r = rollouts.parse(issue("- [ ] Ear Drama [x](https://evil.example/a)"), APPS)
        self.assertIsNone(r["items"][0]["link"])

    def test_boxes_in_a_code_block_are_examples_not_boxes(self):
        r = rollouts.parse(issue("```\n- [x] Ear Drama\n```\n"), APPS)
        self.assertEqual(r["items"], [])

    def test_only_labeled_issues_that_are_not_pull_requests(self):
        rows = [issue("- [ ] Ear Drama"), issue("- [ ] Ear Drama", labels=[]), issue("- [ ] Ear Drama", pull_request={})]
        self.assertEqual(len(rollouts.read(rows, APPS)), 1)


if __name__ == "__main__":
    unittest.main()
