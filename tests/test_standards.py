"""The grid's standards, from small made-up inputs: every state of every column, and its negative control."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import standards as st  # noqa: E402

ROLLOUT = {"title": st.ADDRESS_ROLLOUT, "state": "open", "url": "https://github.com/o/fleet/issues/2",
           "items": [{"app": "a", "done": False}, {"app": "b", "done": True}]}


def app(**over) -> dict:
    base = {"id": "a", "name": "A", "kind": "app", "branch": "main", "repository_url": "https://github.com/o/a",
            "version": {"version": "1.2.0"}, "live_versions": [{"store": "App Store", "platform": "App Store", "version": "1.2.0"}],
            "pulse_data": None, "pulse": None,
            "workflows": {"total": 3, "with_runs": 3, "passing": 3, "failing": []},
            "sync": {"behind_count": 0, "files": [], "stamp": {"date": "2026-12-17"}},
            "surfaces": surfaces(), "promotion": {"owner_slots_open": 0, "unannounced": []}}
    base.update(over)
    return base


def surfaces(**over) -> dict:
    page = lambda kind: {"kind": kind, "label": kind.title(), "url": f"https://a.example.com/{kind}", "status": "ok", "names_support_address": True}
    base = {"support_address": "support@a.example.com", "pages": [page("support"), page("privacy")],
            "addresses": [{"address": "support@a.example.com", "mx": True, "kinds": ["support", "privacy"], "live": True}],
            "deletion": {"required": False}, "store": None}
    base.update(over)
    return base


def pulse(stores=(), needs=(), **over) -> dict:
    base = {"stale": False, "age_hours": 1, "stores": list(stores), "needs": list(needs),
            "ratings": [{"store": "App Store", "average": 4.36}, {"store": "Google Play", "average": 4.11}]}
    base.update(over)
    return base


def row(store, platform, state_class, live=None, flight=None, since=None, version=None):
    return {"store": store, "platform": platform, "class": state_class, "live": live, "version": version or flight or live,
            "in_flight": {"version": flight, "state": "WAITING_FOR_REVIEW"} if flight and live else None, "since": since}


ENTRY = {"stores": {"apple_app_id": "1"}}


class Shape(unittest.TestCase):
    def test_every_column_every_row_and_short_labels(self):
        self.assertEqual([k for k, _ in st.COLUMNS], ["stores", "checks", "health", "template", "pages", "address", "announced", "words"])
        self.assertEqual([n for _, n in st.COLUMNS], ["In the stores", "Checks", "Health", "Template", "Public pages", "One address", "Announced", "Your words"])
        for a, e in ((app(), ENTRY), (app(kind="template"), {}), (app(kind="plugin"), {}), ({"id": "x", "name": "X", "kind": "app"}, {})):
            got = st.compute(a, e, [ROLLOUT], [])
            self.assertEqual(list(got), st.KEYS)
            for key, s in got.items():
                self.assertEqual(sorted(s), ["detail", "label", "link", "state", "who"])
                self.assertIn(s["state"], st.STATES, key)
                self.assertLessEqual(len(s["label"].split()), 3, (key, s["label"]))
                self.assertTrue(s["detail"].endswith((".", ")")), (key, s["detail"]))

    def test_a_column_that_throws_is_unknown_and_the_rest_stand(self):
        got = st.compute(app(workflows="not a dict"), ENTRY, [], [])
        self.assertEqual(got["checks"]["state"], "unknown")
        self.assertEqual(got["words"]["state"], "met")

    def test_the_template_and_skills_rows_get_only_what_applies(self):
        t = st.compute(app(kind="template"), {}, [], [])
        self.assertEqual({k for k, s in t.items() if s["state"] != "na"}, {"checks"})
        p = st.compute(app(kind="plugin", drift={"skills": {"differs": 0, "missing": 0, "template_total": 84}}), {}, [], [])
        self.assertEqual({k for k, s in p.items() if s["state"] != "na"}, {"checks", "template"})


class Stores(unittest.TestCase):
    def s(self, a, entry=ENTRY):
        return st.std_stores(a, entry)

    def test_met_when_every_store_serves_the_code_version(self):
        got = self.s(app())
        self.assertEqual((got["state"], got["label"]), ("met", "1.2.0"))

    def test_code_ahead_of_live_is_agent_with_the_version(self):
        got = self.s(app(version={"version": "1.2.13"}, live_versions=[{"store": "App Store", "platform": "App Store", "version": "1.2.9"}]))
        self.assertEqual((got["state"], got["label"], got["who"]), ("agent", "1.2.13 not shipped", "An agent"))
        self.assertIn("the App Store serves 1.2.9", got["detail"])
        self.assertIn("cannot see whether a newer version is in review", got["detail"])

    def test_in_review_is_waiting_on_the_store(self):
        p = pulse([row("App Store", "iPhone & iPad", "live", live="1.2.0"), row("App Store", "Mac", "flight", live="1.1.0", flight="1.2.0")])
        got = self.s(app(pulse_data=p))
        self.assertEqual((got["state"], got["label"], got["who"]), ("waiting", "In review", "Apple"))
        self.assertIn("people there have 1.1.0 until then", got["detail"])

    def test_a_first_submission_in_review_with_nothing_live_is_waiting(self):
        p = pulse([row("App Store", "iPhone", "live", live="1.2.0"), row("Samsung Apps TV", "Tizen", "flight", flight="1.1.0", since="2026-10-03")])
        got = self.s(app(pulse_data=p))
        self.assertEqual((got["state"], got["who"]), ("waiting", "Samsung"))
        self.assertIn("since October 3", got["detail"])

    def test_code_ahead_with_nothing_in_review_beats_a_review_elsewhere(self):
        p = pulse([row("App Store", "iPhone", "live", live="1.1.0"), row("App Store", "Mac", "flight", live="1.0.0", flight="1.2.0")])
        self.assertEqual(self.s(app(pulse_data=p))["state"], "agent")

    def test_rejected_comes_first(self):
        p = pulse([row("App Store", "Apple TV", "stop", version="1.2.0"), row("App Store", "Mac", "flight", live="1.0.0", flight="1.2.0")])
        got = self.s(app(pulse_data=p))
        self.assertEqual((got["state"], got["label"]), ("agent", "Rejected"))

    def test_test_tracks_and_other_numbering_are_not_compared(self):  # negative control
        p = pulse([row("App Store", "iPhone", "live", live="1.2.0"), row("Google Play", "Internal", "live", live="1.0.0"),
                   row("Google Play", "Beta", "flight"), row("Roku Channel Store", "Roku", "live", live="1.0.82"),
                   row("Web (PWA)", "a.example.com", "live", live="abc1234")])
        got = self.s(app(pulse_data=p))
        self.assertEqual(got["state"], "met")
        self.assertIn("Roku numbers releases differently", got["detail"])

    def test_web_only_is_na_and_not_listed_is_agent(self):
        self.assertEqual(self.s(app(live_versions=[], version=None), {})["state"], "na")
        got = self.s(app(live_versions=[]))
        self.assertEqual((got["state"], got["label"]), ("agent", "Not listed yet"))

    def test_unknown_when_the_listing_or_the_version_cannot_be_read(self):
        self.assertEqual(self.s(app(live_versions=[], surfaces=surfaces(store={"status": "could_not_check"})))["state"], "unknown")
        self.assertEqual(self.s(app(version=None))["state"], "unknown")

    def test_live_newer_than_the_code_is_met_and_says_so(self):
        got = self.s(app(version={"version": "1.50"}, live_versions=[{"store": "App Store", "platform": "App Store", "version": "1.51"}]))
        self.assertEqual((got["state"], got["label"]), ("met", "1.51"))


class Checks(unittest.TestCase):
    def test_states(self):
        self.assertEqual(st.std_checks(app())["state"], "met")
        f = {"name": "Social post", "date": "2026-12-18T02:00:16Z", "url": "https://github.com/o/a/actions/runs/1"}
        got = st.std_checks(app(workflows={"total": 3, "with_runs": 3, "failing": [f, f]}))
        self.assertEqual((got["state"], got["label"], got["link"]), ("agent", "2 failing", f["url"]))
        self.assertIn("The Social post check failed on December 18. 1 other is failing too.", got["detail"])
        self.assertEqual(st.std_checks(app(workflows=None))["state"], "unknown")
        self.assertEqual(st.std_checks(app(workflows={"total": 2, "with_runs": 0, "failing": []}))["state"], "unknown")


class Health(unittest.TestCase):
    def test_no_pulse_is_not_measured(self):
        got = st.std_health(app())
        self.assertEqual((got["state"], got["label"]), ("unknown", "Not measured"))
        self.assertEqual(st.std_health(app(pulse_data={"unreadable": "it answered 500"}))["state"], "unknown")

    def test_nothing_over_the_line_is_met_with_the_lowest_rating(self):
        got = st.std_health(app(pulse_data=pulse(needs=[{"rule": "inflight", "tier": "watch", "text": "x"}])))
        self.assertEqual((got["state"], got["label"]), ("met", "4.1 stars"))

    def test_a_live_crash_is_agent_a_low_review_is_you_and_stale_is_agent(self):
        crash = {"rule": "crash-live", "tier": "decide", "text": "Live crash: Player, 12 users."}
        review = {"rule": "review-low", "tier": "decide", "text": "1 stars on Google Play, not replied to: It froze."}
        got = st.std_health(app(pulse_data=pulse(needs=[review, crash])))
        self.assertEqual((got["state"], got["label"]), ("agent", "1 crash"))
        self.assertIn("1 other reading is over the line too.", got["detail"])
        got = st.std_health(app(pulse_data=pulse(needs=[review])))
        self.assertEqual((got["state"], got["who"]), ("you", "You"))
        self.assertEqual(st.std_health(app(pulse_data=pulse(stale=True, age_hours=72)))["label"], "Report is old")

    def test_a_store_rejection_is_not_a_health_reading(self):  # negative control: it belongs to In the stores
        got = st.std_health(app(pulse_data=pulse(needs=[{"rule": "store-rejected", "tier": "decide", "text": "x"}])))
        self.assertEqual(got["state"], "met")


class Template(unittest.TestCase):
    def test_states(self):
        self.assertEqual(st.std_template(app(), {})["label"], "Current")
        got = st.std_template(app(sync={"behind_count": 3, "files": [{"path": "tools/a.py"}, {"path": "tools/b.py"}, {"path": "docs/c.md"}]}), {})
        self.assertEqual((got["state"], got["label"]), ("agent", "Behind 3"))
        self.assertIn("tools/a.py, tools/b.py, and docs/c.md", got["detail"])
        self.assertEqual(st.std_template(app(sync=None), {})["state"], "unknown")
        self.assertEqual(st.std_template(app(sync=None), {"drift": False})["state"], "na")
        self.assertEqual(st.std_template(app(kind="template"), {})["state"], "na")
        got = st.std_template(app(kind="plugin", drift={"skills": {"differs": 1, "missing": 0, "template_total": 84}}), {})
        self.assertEqual((got["state"], got["label"]), ("agent", "Behind 1"))


class Pages(unittest.TestCase):
    def p(self, s, pulls=()):
        return st.std_pages(app(surfaces=s), list(pulls))

    def test_met_counts_the_pages(self):
        got = self.p(surfaces())
        self.assertEqual((got["state"], got["label"]), ("met", "2 pages"))

    def test_a_missing_page_is_agent_unless_an_open_pull_request_adds_it(self):
        s = surfaces()
        s["pages"][0].update(status="not_found", planned_in={"repository": "o/a", "number": 6})
        self.assertEqual(self.p(s)["label"], "Support missing")
        got = self.p(s, [{"repository": "o/a", "number": 6}])
        self.assertEqual((got["state"], got["label"]), ("agent", "Page on its way"))

    def test_could_not_check_is_never_missing(self):  # negative control
        s = surfaces()
        s["pages"][1]["status"] = "could_not_check"
        self.assertEqual(self.p(s)["state"], "unknown")

    def test_no_privacy_page_listed_and_deletion(self):
        s = surfaces()
        s["pages"].pop()
        self.assertEqual(self.p(s)["label"], "No privacy page")
        self.assertEqual(self.p(surfaces(deletion={"required": True, "in_app": True, "page": None}))["label"], "No deletion page")
        self.assertEqual(self.p(surfaces(deletion={"required": True, "page": "support", "page_ok": "ok", "names_deletion": False}))["label"], "Deletion not named")
        self.assertEqual(self.p(surfaces(deletion={"required": True, "page": "support", "page_ok": "ok", "names_deletion": True}))["state"], "met")
        self.assertEqual(st.std_pages(app(surfaces=None), [])["state"], "unknown")


class Address(unittest.TestCase):
    def test_unticked_in_the_open_rollout_is_next_release_and_ticked_is_met(self):
        got = st.std_address(app(), [ROLLOUT], ENTRY)
        self.assertEqual((got["state"], got["label"], got["link"]), ("agent", "Next release", ROLLOUT["url"]))
        got = st.std_address(app(id="b"), [ROLLOUT], ENTRY)
        self.assertEqual((got["state"], got["label"]), ("met", "Same everywhere"))

    def test_a_rollout_with_another_title_decides_nothing(self):  # negative control
        other = {**ROLLOUT, "title": "Something else"}
        self.assertEqual(st.std_address(app(), [other], ENTRY)["label"], "Same on site")

    def test_the_site_disagreeing_comes_before_the_rollout(self):
        s = surfaces()
        s["addresses"].append({"address": "hello@a.example.com", "mx": True, "kinds": ["terms"], "live": True})
        got = st.std_address(app(surfaces=s), [ROLLOUT], ENTRY)
        self.assertEqual((got["state"], got["label"]), ("agent", "Site differs"))

    def test_a_privacy_page_may_name_its_own_address(self):  # negative control
        s = surfaces()
        s["addresses"].append({"address": "privacy@a.example.com", "mx": True, "kinds": ["privacy"], "live": True})
        self.assertEqual(st.std_address(app(id="b", surfaces=s), [ROLLOUT], ENTRY)["state"], "met")

    def test_no_mail_route_is_yours_and_a_personal_address_is_never_printed(self):
        s = surfaces()
        s["addresses"][0]["mx"] = False
        got = st.std_address(app(surfaces=s), [ROLLOUT], ENTRY)
        self.assertEqual((got["state"], got["label"]), ("you", "No mail route"))
        s = surfaces()
        s["addresses"].append({"address": None, "personal": "other_domain", "mx": True, "kinds": ["support"], "live": True, "count": 1})
        got = st.std_address(app(surfaces=s), [ROLLOUT], ENTRY)
        self.assertEqual(got["label"], "Site differs")
        self.assertNotIn("None", got["detail"])
        self.assertEqual(got["detail"].count("@"), 1)

    def test_a_store_link_that_is_not_the_support_page_is_said(self):
        s = surfaces(store={"status": "ok", "support_url": "https://github.com/o/a/issues", "points_at_support": False})
        self.assertIn("goes to github.com/o/a/issues", st.std_address(app(surfaces=s), [ROLLOUT], ENTRY)["detail"])
        self.assertEqual(st.std_address(app(surfaces=s), [], ENTRY)["label"], "Store link differs")
        self.assertEqual(st.std_address(app(surfaces=None), [], ENTRY)["state"], "unknown")


class AnnouncedAndWords(unittest.TestCase):
    def test_announced(self):
        self.assertEqual(st.std_announced(app())["state"], "met")
        todo = [{"version": "1.2.0", "platforms": ["App Store"]}, {"version": "1.0.82", "platforms": ["Roku"]}]
        got = st.std_announced(app(promotion={"unannounced": todo}))
        self.assertEqual((got["state"], got["label"], got["who"]), ("you", "2 not announced", "You"))
        self.assertEqual(st.std_announced(app(live_versions=[]))["state"], "na")
        self.assertEqual(st.std_announced(app(promotion=None))["state"], "unknown")

    def test_words(self):
        self.assertEqual(st.std_words(app())["state"], "met")
        got = st.std_words(app(promotion={"owner_slots_open": 2}))
        self.assertEqual((got["state"], got["label"]), ("you", "2 to write"))
        self.assertEqual(st.std_words(app(promotion=None))["state"], "unknown")
        self.assertEqual(st.std_words(app(kind="template"))["state"], "na")


if __name__ == "__main__":
    unittest.main()
