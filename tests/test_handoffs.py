"""Hand-off files are written for a person, in one shape (DESIGN.md section 0).

Every file in handoffs/ and every fixture is held to the shape and to how titles are written.
Each rule has a planted failure, so a rule that stopped firing would fail here.
"""
import copy
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import handoffs  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "handoffs"
TODAY = dt.date(2026, 12, 21)


def good() -> dict:
    return json.loads((FIX / "river-app.json").read_text())


def files() -> list[Path]:
    real = sorted((ROOT / "handoffs").glob("*.json")) if (ROOT / "handoffs").is_dir() else []
    return [f for f in real + sorted(FIX.glob("*.json")) if f.name != "_series.json"]


class EveryFile(unittest.TestCase):
    def test_every_file_has_the_shape_and_plain_titles(self):
        self.assertTrue(files())
        found = {}
        for f in files():
            doc = json.loads(f.read_text())
            bad = handoffs.shape_problems(doc, f.stem) or handoffs.style_problems(doc)
            if bad:
                found[str(f.relative_to(ROOT))] = bad
        self.assertEqual(found, {})

    def test_every_series_file(self):
        for f in [ROOT / "handoffs" / "_series.json", FIX / "_series.json"]:
            if f.is_file():
                doc = json.loads(f.read_text())
                self.assertEqual(handoffs.series_problems(doc) or handoffs.series_style_problems(doc), [], str(f.relative_to(ROOT)))

    def test_the_planted_bad_fixture_is_caught(self):  # negative control, on disk
        doc = json.loads((FIX / "bad" / "planted.json").read_text())
        bad = " | ".join(handoffs.shape_problems(doc, "planted"))
        for words in ("checked_on", "next needs a title and a why", "kind is not one of", "has no step",
                      "minutes is not one of", "link url is not https", "source url is not https", "check type"):
            self.assertIn(words, bad)


class EachRule(unittest.TestCase):
    """One planted failure per rule, each made from the good fixture by one change."""

    def shape(self, change) -> str:
        doc = good()
        change(doc)
        return " | ".join(handoffs.shape_problems(doc, "river-app"))

    def style(self, change) -> str:
        doc = good()
        change(doc)
        self.assertEqual(handoffs.shape_problems(doc, "river-app"), [])
        return " | ".join(handoffs.style_problems(doc))

    def item(self, key, value, n=0):
        def change(doc):
            doc["for_you"][n][key] = value
        return change

    def test_the_good_fixture_is_clean(self):  # negative control
        self.assertEqual(handoffs.shape_problems(good(), "river-app"), [])
        self.assertEqual(handoffs.style_problems(good()), [])

    def test_kind_is_one_of_four(self):
        for kind in handoffs.KINDS:
            self.assertEqual(self.shape(self.item("kind", kind, 1)), "")
        self.assertIn("kind is not one of", self.shape(self.item("kind", "urgent")))

    def test_minutes_is_one_of_five(self):
        for m in (2, 5, 10, 30, 60):
            self.assertEqual(self.shape(self.item("minutes", m)), "")
        for m in (15, 0, "10", True, None):
            self.assertIn("minutes is not one of", self.shape(self.item("minutes", m)), m)

    def test_title_is_at_most_twelve_words(self):
        twelve = "Read " + " ".join(["word"] * 11)
        self.assertEqual(self.style(self.item("title", twelve)), "")
        self.assertIn("longer than 12 words", self.style(self.item("title", twelve + " more")))

    def test_title_starts_with_a_capital(self):
        self.assertIn("capital letter", self.style(self.item("title", "read the new sentence")))

    def test_title_names_no_file(self):
        for t in ("Update SCRATCHPAD.md with the answer", "Fix the entry in featured.json"):
            self.assertIn("names a file", self.style(self.item("title", t)), t)
        self.assertEqual(self.style(self.item("title", "Decide whether to announce version 1.10.0")), "")

    def test_title_carries_no_ticket_code(self):
        for t in ("Finish P4 on a real phone", "Close D15b before the release", "Do M17 next"):
            self.assertIn("ticket code", self.style(self.item("title", t)), t)
        self.assertEqual(self.style(self.item("title", "Join a Meet call from an iPhone 12")), "")

    def test_title_has_no_backtick(self):
        self.assertIn("backtick", self.style(self.item("title", "Set `minPerShelf` to nine")))

    def test_the_next_title_is_held_to_the_same_words_but_may_be_longer(self):
        def change(doc):
            doc["next"]["title"] = "Fix `P4` in NOTES.md"
        bad = self.style(change)
        for words in ("next title names a file", "next title carries a ticket code", "next title has a backtick"):
            self.assertIn(words, bad)

    def test_every_link_and_source_is_https(self):
        def at(path, url):
            def change(doc):
                node = doc
                for k in path:
                    node = node[k]
                node["url"] = url
            return change
        for path in (("for_you", 0, "link"), ("for_you", 0, "source"), ("next", "source"), ("waiting_on_others", 0, "source")):
            for url in ("http://example.com/x", "javascript:alert(1)", "example.com"):
                self.assertIn("url is not https", self.shape(at(path, url)), (path, url))

    def test_shape_title_why_step_link_check(self):
        self.assertIn("has no title", self.shape(self.item("title", "")))
        self.assertIn("has no why", self.shape(self.item("why", None)))
        self.assertIn("has no step", self.shape(self.item("step", " ")))
        self.assertIn("link needs a label", self.shape(self.item("link", {"url": "https://example.com"})))
        self.assertIn("check type", self.shape(self.item("check", {"type": "merged"})))
        self.assertIn("check needs a repository", self.shape(self.item("check", {"type": "pr_open", "number": 6})))
        self.assertIn("repeats the id", self.shape(self.item("id", "river-app-read-welcome", 1)))
        self.assertIn("checked_on", self.shape(lambda d: d.update(checked_on="December 18")))
        self.assertIn("the file is named for river-app", self.shape(lambda d: d.update(app="other")))
        self.assertIn("for_you is not a list", self.shape(lambda d: d.update(for_you={})))

    def test_waiting_on_is_free_text(self):
        self.assertEqual(self.shape(self.item("waiting_on", "Your one line comes first.")), "")

    def test_series_is_a_lowercase_slug(self):
        self.assertEqual(self.shape(self.item("series", "maker-line")), "")
        for s in ("Own Words", "own_words", "-own", "", 3):
            self.assertIn("series is not a lowercase name", self.shape(self.item("series", s)), s)

    def test_choices_two_to_four_one_recommended_short_labels_and_only_on_a_decision(self):
        c = lambda n, rec=0: [{"label": f"Choice {i}", "recommended": i < rec} for i in range(n)]
        for n in (2, 3, 4):
            self.assertEqual(self.shape(self.item("choices", c(n, 1), 2)), "")
        for n in (0, 1, 5):
            self.assertIn("choices is not a list of two to four", self.shape(self.item("choices", c(n), 2)), n)
        self.assertIn("recommends more than one", self.shape(self.item("choices", c(3, 2), 2)))
        self.assertIn("choice without a label", self.shape(self.item("choices", [{"label": ""}, {"label": "B"}], 2)))
        self.assertIn("has choices and is not a decision", self.shape(self.item("choices", c(2), 0)))
        long = [{"label": " ".join(["word"] * 13)}, {"label": "Short"}]
        self.assertIn("a choice is longer than 12 words", self.style(self.item("choices", long, 2)))

    def test_a_step_may_be_left_out_only_when_choices_are_listed(self):
        self.assertNotIn("step", good()["for_you"][2])
        self.assertIn("has no step", self.shape(lambda d: d["for_you"][0].pop("step")))

    def test_series_file_rules(self):
        ok = json.loads((FIX / "_series.json").read_text())
        self.assertEqual(handoffs.series_problems(ok), [])
        self.assertTrue(handoffs.series_problems({"Own Words": ok["own-words"]}))
        self.assertTrue(handoffs.series_problems({"own-words": {"title": "Write it"}}))
        self.assertTrue(handoffs.series_style_problems({"own-words": {**ok["own-words"], "title": "write NOTES.md"}}))
        self.assertEqual(handoffs.series_style_problems(ok), [])


class Summary(unittest.TestCase):
    def test_a_closed_pull_request_drops_its_item_and_an_open_one_keeps_it(self):
        s = handoffs.summarize(good(), TODAY, lambda repo, n: False)
        self.assertNotIn("river-app-read-welcome", [i["id"] for i in s["for_you"]])
        self.assertEqual(s["counts"], {"for_you": 1, "optional": 1, "waiting_on_others": 1, "dropped": 1})
        s = handoffs.summarize(good(), TODAY, lambda repo, n: True)
        self.assertEqual(s["counts"]["for_you"], 2)

    def test_a_pull_request_that_cannot_be_checked_is_kept(self):  # negative control
        s = handoffs.summarize(good(), TODAY, lambda repo, n: None)
        self.assertEqual(s["counts"]["dropped"], 0)

    def test_only_a_pr_open_check_is_ever_asked(self):
        asked = []
        handoffs.summarize(good(), TODAY, lambda repo, n: asked.append((repo, n)) or True)
        self.assertEqual(asked, [("example/river-app", 6)])

    def test_stale_after_fourteen_days_and_not_on_the_fourteenth(self):
        day = dt.date(2026, 12, 18)
        self.assertFalse(handoffs.is_stale("2026-12-18", day + dt.timedelta(days=14)))
        self.assertTrue(handoffs.is_stale("2026-12-18", day + dt.timedelta(days=15)))
        doc = json.loads((FIX / "hill-app.json").read_text())
        s = handoffs.summarize(doc, TODAY, lambda r, n: None)
        self.assertTrue(s["stale"])
        self.assertEqual(len(s["for_you"]), 1, "a stale file is marked, never hidden")

    def test_what_the_page_gets(self):
        s = handoffs.summarize(good(), TODAY, lambda r, n: True)
        self.assertEqual(sorted(s), ["checked_on", "counts", "for_you", "next", "stale", "waiting_on_others"])
        tv = s["for_you"][2]
        self.assertEqual(tv["choices"][0], {"label": "Leave it off televisions for now", "note": "nobody has asked for it", "recommended": True})
        self.assertIsNone(tv["step"])
        self.assertEqual(tv["waiting_on"], "The welcome sentence comes first.")
        self.assertEqual(s["for_you"][1]["series"], "own-words")
        self.assertNotIn("retired", s)
        self.assertNotIn("check", s["for_you"][0])


class Load(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "handoffs").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, name, text):
        (self.root / "handoffs" / name).write_text(text)

    def test_no_file_is_none_and_no_error(self):
        errors = []
        self.assertIsNone(handoffs.load(self.root, "river-app", TODAY, lambda r, n: True, errors))
        self.assertEqual(errors, [])

    def test_a_good_file_loads(self):
        self.put("river-app.json", (FIX / "river-app.json").read_text())
        errors = []
        got = handoffs.load(self.root, "river-app", TODAY, lambda r, n: True, errors)
        self.assertEqual(got["counts"]["for_you"], 2)
        self.assertEqual(errors, [])

    def test_a_bad_file_is_reported_and_skipped_never_raised(self):
        for name, text in (("planted.json", (FIX / "bad" / "planted.json").read_text()), ("broken.json", "{not json"), ("list.json", "[]")):
            self.put(name, text)
            errors = []
            self.assertIsNone(handoffs.load(self.root, name[:-5], TODAY, lambda r, n: True, errors))
            self.assertEqual(len(errors), 1, name)
            self.assertEqual(errors[0]["app"], name[:-5])
            self.assertIn(f"handoffs/{name}", errors[0]["message"])

    def test_series_file_loads_and_a_bad_one_is_skipped(self):
        errors = []
        self.assertEqual(handoffs.load_series(self.root, errors), {})
        self.put("_series.json", (FIX / "_series.json").read_text())
        self.assertEqual(handoffs.load_series(self.root, errors)["own-words"]["kind"], "write")
        self.put("_series.json", '{"Bad Name": {}}')
        self.assertEqual(handoffs.load_series(self.root, errors), {})
        self.assertEqual(len(errors), 1)


if __name__ == "__main__":
    unittest.main()
