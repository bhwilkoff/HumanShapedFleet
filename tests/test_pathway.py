import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import collect  # noqa: E402
import pathway  # noqa: E402
import promotion  # noqa: E402

A, B = "a" * 40, "b" * 40
ENTRY = {"repository": "o/a", "version_file": "AppVersion.xcconfig",
         "platforms": ["web", "ios", "tvos"], "stores": {"apple_bundle_id": "x.y"}}
IDEA = {"DECISIONS.md": "## 007: 1.3.13 lets a class record a play together (2026-12-01)\n"}


def record(platform, **over):
    return {"version": "1.3.13", "platform": platform, "device": "iphone12", "build": "284",
            "commit": A, "on": "2026-12-20", "artifact": f"docs/seen/{platform}.png", **over}


def versions(*seen, cannot=(), ship=()):
    return json.dumps({"seen": list(seen), "cannot_see": list(cannot), "ship": list(ship)})


BOTH = versions(record("ios"), record("tvos"))


def checks(passing=2, failing=(), no_result=()):
    return {"code": {"passing": passing, "failing": list(failing), "no_result": list(no_result)}}


def app(**over):
    return {"version": {"version": "1.3.13"}, "workflows": checks(),
            "surfaces": {"store": {"status": "ok", "version": "1.2.9"}}, "live_versions": [], "pulse_data": None,
            "promotion": {"declined": [], "dated": []}, **over}


def uploaded(version="1.3.13", sha=A):
    return {"apple": [{"sha": sha, "version": version, "url": "https://github.com/o/a/actions/runs/1"}]}


LIVE = [{"store": "App Store", "platform": "iPhone & iPad", "version": "1.3.13"}]


PULSE_PLAY = {"stores": [{"store": "Google Play", "platform": "Production"}]}


def path(a=None, files=IDEA, text=None, uploads=None, changed=None, exists=None, entry=ENTRY):
    return pathway.read_app(entry, a or app(), files, text, {"apple": []} if uploads is None else uploads, A,
                            changed or (lambda x, y: []), exists or (lambda p: True))


def stage(p, key):
    return next(s for s in p["stages"] if s["key"] == key)


class Stages(unittest.TestCase):
    def test_no_seen_record_is_built_and_names_the_devices(self):
        p = path()
        self.assertEqual((p["stage"], p["next"]), ("built", "seen"))
        self.assertEqual(p["line"], "1.3.13: built; not yet seen on iPhone or Apple TV.")

    def test_each_stage_opens_the_next(self):
        got = [path(files={})["next"], path(a=app(workflows=checks(1, ["Web tests"])))["next"],
               path()["next"], path(text=BOTH)["next"], path(text=BOTH, uploads=uploaded())["next"],
               path(a=app(live_versions=LIVE), text=BOTH, uploads=uploaded())["next"],
               path(a=app(live_versions=LIVE, promotion={"dated": ["1.3.13"]}), text=BOTH, uploads=uploaded())["next"]]
        self.assertEqual(got, ["seen", "built", "seen", "test_build", "store", "announced", None])
        done = path(a=app(live_versions=LIVE, promotion={"dated": ["1.3.13"]}), files={}, text=BOTH,
                    uploads=uploaded())
        self.assertEqual(done["next"], "idea")

    def test_nothing_typed_moves_the_stage(self):
        text = json.dumps({"stage": "announced", "seen": [], "ship": [{"version": "1.3.13", "on": "2026-12-20"}]})
        p = path(text=text)
        self.assertEqual((p["stage"], stage(p, "store")["state"]), ("built", "unmet"))

    def test_no_version_file_no_path_and_an_unread_version_says_so(self):
        for version in (None, {"missing": "AppVersion.xcconfig"}, {"version": "$(VERSION)"}):
            p = path(a=app(version=version))
            self.assertEqual((p["line"], p["stages"]), ("Its version could not be read.", []), version)
        self.assertIsNone(path(entry={**ENTRY, "version_file": None}))


class Idea(unittest.TestCase):
    def test_needs_a_date_this_version_and_words(self):
        for line in ("1.3.13 lets a class record a play together",       # no date
                     "1.3.130 lets a class record a play together (2026-12-01)",  # another version
                     "1.3.13, 2026-12-01",                                        # says nothing
                     ):
            self.assertEqual(stage(path(files={"S.md": line}), "idea")["state"], "unmet", line)

    def test_links_the_line(self):
        self.assertTrue(stage(path(), "idea")["url"].endswith("/DECISIONS.md#L1"))


class Built(unittest.TestCase):
    def test_a_check_that_fails_or_never_ran_is_not_built(self):
        for flows, state in ((checks(1, ["Web tests"]), "unmet"), (checks(0), "unknown"), (None, "unknown"),
                             (checks(3, no_result=["Web tests"]), "unknown"), (checks(1), "met")):
            self.assertEqual(stage(path(a=app(workflows=flows)), "built")["state"], state, flows)

    def test_only_build_and_test_checks_count(self):
        at = ".github/workflows/{}.yml".format
        runs = [(at("cover-generation"), "Cover generation", "failure"), (at("takedown-check"), "Takedown", "failure"),
                (at("rebuild-catalog"), "Rebuild catalog", "failure"),
                ("dynamic/pages/pages-build-deployment", "pages-build-deployment", "failure"),
                (at("web-tests"), "Web tests", "success"), (at("appstore-build"), "App Store build", "success")]
        self.assertEqual(pathway.code_checks(runs), {"passing": 2, "failing": [], "no_result": []})
        p = path(a=app(workflows={"failing": [{"name": "Cover generation"}], "code": pathway.code_checks(runs)}))
        self.assertEqual(p["stage"], "built")
        self.assertNotIn("Cover generation", json.dumps(p))
        self.assertEqual(pathway.code_checks(runs[:4])["passing"], 0)
        for name in ("apple-build", "web-fit", "worker-test", "apple-radio-check"):
            self.assertEqual(pathway.code_checks([(at(name), name, "timed_out")])["failing"], [name])
        self.assertEqual(pathway.code_checks([(at("web-fit"), "Web fit", "cancelled")])["no_result"], ["Web fit"])

    def test_the_collector_sorts_the_checks(self):
        class Hub:
            def get(_, url, params=None, allow_404=False):
                if url.endswith("/actions/workflows"):
                    return {"workflows": [{"id": 1, "state": "active", "name": "Cover generation",
                                           "path": ".github/workflows/cover-generation.yml"},
                                          {"id": 2, "state": "active", "name": "Web tests",
                                           "path": ".github/workflows/web-tests.yml"}]}
                return {"workflow_runs": [{"workflow_id": i, "conclusion": c, "updated_at": "x", "html_url": "u"}
                                          for i, c in ((1, "failure"), (2, "success"))]}
        got = collect.src_workflows(Hub(), {**ENTRY, "branch": "main"})
        self.assertEqual(got["code"], {"passing": 1, "failing": [], "no_result": []})
        self.assertEqual([f["name"] for f in got["failing"]], ["Cover generation"])


class Seen(unittest.TestCase):
    def one(self, text, **kw):
        return {r["platform"]: r for r in path(text=text, **kw)["platforms"]}["ios"]

    def test_web_needs_no_device(self):
        self.assertEqual([r["platform"] for r in path()["platforms"]], ["ios", "tvos"])

    def test_another_versions_or_platforms_record_does_not_count(self):
        self.assertEqual(self.one(versions(record("ios", version="1.3.12")))["state"], "not_seen")
        self.assertEqual(self.one(versions(record("tvos")))["state"], "not_seen")

    def test_every_field_is_required(self):
        for field in pathway.RECORD_FIELDS:
            bad = record("ios")
            del bad[field]
            p = path(text=versions(bad))
            self.assertEqual(self.one(versions(bad))["state"], "unread", field)
            self.assertIn(field, p["problems"][0])

    def test_a_date_and_a_sha_are_checked(self):
        self.assertEqual(self.one(versions(record("ios", on="yesterday")))["state"], "unread")
        self.assertEqual(self.one(versions(record("ios", commit="HEAD")))["state"], "unread")

    def test_the_artifact_must_exist(self):
        self.assertEqual(self.one(BOTH, exists=lambda p: False)["state"], "not_seen")
        web = versions(record("ios", artifact="https://example.com/1.png"))
        self.assertEqual(self.one(web, exists=lambda p: False)["state"], "seen")

    def test_code_changed_since_undoes_it_and_docs_do_not(self):
        self.assertEqual(self.one(BOTH, changed=lambda x, y: ["apple/App.swift"])["state"], "not_seen")
        docs = ["VERSIONS.json", "SCRATCHPAD.md", "docs/seen/ios.png"]
        self.assertEqual(self.one(BOTH, changed=lambda x, y: docs)["state"], "seen")

    def test_seen_on_the_uploaded_commit_survives_later_code(self):
        changed = lambda x, y: [] if y == B else ["js/app.js"]
        self.assertEqual(self.one(BOTH, changed=changed, uploads=uploaded(sha=B))["state"], "seen")

    def test_a_written_reason_stands_in_and_is_linked(self):
        text = versions(record("ios"), cannot=[{"version": "1.3.13", "platform": "tvos",
                                                "reason": "The Apple TV is away.", "on": "2026-12-20"}])
        p = path(text=text)
        self.assertEqual(p["next"], "test_build")
        self.assertIn("Apple TV could not be seen; VERSIONS.json has why.", stage(p, "seen")["detail"])
        self.assertTrue(p["platforms"][1]["url"].endswith("/VERSIONS.json"))

    def test_an_unreadable_file_counts_for_nothing_and_says_so(self):
        for text in ("{oops", "[]", '{"seen": {}}', pathway.UNREAD):
            p = path(text=text)
            self.assertEqual((p["next"], stage(p, "seen")["state"]), ("seen", "unknown"), text)
            self.assertTrue(p["problems"])


UNREAD_RUN = {"sha": None, "url": None, "version": None}


class Unread(unittest.TestCase):
    """Nothing that could not be read is ever told as a no."""

    def test_every_source_unread_leaves_no_stage_unmet(self):
        # Each source alone, then all of them: the stages it feeds must turn from "unmet" to "unknown".
        old = lambda x, y: ["app.swift"]
        feeds = {
            "files": ({"files": {"DECISIONS.md": pathway.UNREAD}}, {"idea"}),
            "checks": ({"a": app(workflows=None)}, {"built"}),
            "records": ({"text": pathway.UNREAD}, {"seen"}),
            "uploads": ({"uploads": {}, "text": BOTH, "changed": old}, {"seen", "test_build"}),
            "an upload's version": ({"uploads": {"apple": [UNREAD_RUN]}, "text": BOTH, "changed": old},
                                    {"seen", "test_build"}),
            "git": ({"text": BOTH, "changed": lambda x, y: None}, {"seen"}),
            "the store": ({"a": app(surfaces=None)}, {"test_build", "store"}),
            "the promotion notes": ({"a": app(promotion=None)}, {"announced"}),
        }
        for name, (kw, stages) in feeds.items():
            p = path(**kw)
            for key in stages:
                self.assertEqual((stage(p, key)["state"], stage(p, key)["mark"]), ("unknown", "unknown"), (name, key))
        p = path(a=app(workflows=None, surfaces=None, promotion=None), files={"DECISIONS.md": pathway.UNREAD},
                 text=pathway.UNREAD, uploads={}, changed=lambda x, y: None, exists=lambda p: None)
        self.assertEqual({s["state"] for s in p["stages"]}, {"unknown"})
        self.assertEqual({r["state"] for r in p["platforms"]}, {"unread"})

    def test_an_unread_upload_is_not_called_changed_code(self):
        for uploads in ({}, {"apple": [UNREAD_RUN]}, {"apple": [{"sha": A, "url": "u", "version": None}]}):
            p = path(text=BOTH, uploads=uploads, changed=lambda x, y: ["app.swift"])
            self.assertNotIn("changed since", json.dumps(p), uploads)
            self.assertNotIn("ot yet seen", json.dumps(p), uploads)
        read = path(text=BOTH, uploads=uploaded("1.3.12", B), changed=lambda x, y: ["app.swift"])
        self.assertIn("changed since", json.dumps(read))

    def test_every_store_of_the_app_must_have_its_uploads_read(self):
        both = {**ENTRY, "stores": {"apple_bundle_id": "x", "play_package": "y"}}
        p = path(text=BOTH, entry=both, uploads={"apple": []}, changed=lambda x, y: ["app.swift"])
        self.assertEqual({r["state"] for r in p["platforms"]}, {"unread"})

    def test_a_broken_record_clouds_only_what_it_names(self):
        p = path(text=versions(record("ios", commit="HEAD")))
        self.assertEqual([r["state"] for r in p["platforms"]], ["unread", "not_seen"])
        p = path(text=versions(record("Someone's phone")))
        self.assertEqual({r["state"] for r in p["platforms"]}, {"unread"})
        p = path(text=versions(record("ios", commit="HEAD", version="1.3.12")))
        self.assertEqual({r["state"] for r in p["platforms"]}, {"not_seen"})

    def test_a_reason_does_not_hide_a_record_that_could_not_be_checked(self):
        why = [{"version": "1.3.13", "platform": "ios", "reason": "Away.", "on": "2026-12-20"}]
        p = path(text=versions(record("ios"), cannot=why), changed=lambda x, y: None)
        self.assertEqual(p["platforms"][0]["state"], "unread")

    def test_a_live_store_row_without_a_version_is_unread(self):
        row = {"store": "App Store", "platform": "Mac", "class": "live", "live": None, "version": None}
        p = path(a=app(pulse_data={"stores": [row]}, surfaces=None))
        self.assertEqual((stage(p, "store")["state"], stage(p, "test_build")["state"]), ("unknown", "unknown"))
        p = path(a=app(surfaces={"store": {"status": "ok", "version": None}}))
        self.assertEqual(stage(p, "store")["state"], "unknown")

    def test_unreadable_pulse_rows_are_not_used(self):
        a = app(surfaces=None, pulse_data={"unreadable": True, "stores": [{"store": "App Store", "platform": "Mac"}]})
        self.assertEqual(stage(path(a=a), "store")["state"], "unknown")

    def test_a_commit_git_cannot_compare_is_not_called_changed(self):
        p = path(text=BOTH, changed=lambda x, y: None, exists=lambda p: True)
        self.assertEqual(stage(p, "seen")["state"], "unknown")
        self.assertEqual({r["state"] for r in p["platforms"]}, {"unread"})
        self.assertNotIn("changed", json.dumps(p["platforms"]))

    def test_an_artifact_git_cannot_look_up_is_not_called_absent(self):
        p = path(text=BOTH, exists=lambda p: None)
        self.assertEqual({r["state"] for r in p["platforms"]}, {"unread"})


class Reasons(unittest.TestCase):
    def cannot(self, *platforms, reason="The device is away."):
        return [{"version": "1.3.13", "platform": p, "reason": reason, "on": "2026-12-20"} for p in platforms]

    def test_reasons_alone_are_not_sight(self):
        p = path(text=versions(cannot=self.cannot("ios", "tvos")))
        self.assertEqual(stage(p, "seen")["state"], "unmet")
        self.assertIn("Seen on 0 of 2 platforms.", stage(p, "seen")["detail"])
        self.assertEqual(p["line"], "1.3.13: built; seen on no device.")
        self.assertNotEqual(p["stage"], "seen")

    LEAKS = ["00008110-001A2B3C4D5E", "a4:83:e7:12:34:56", "bens-mbp.local", "C:\\Users\\someone\\shots",
             "www.example.com/private", "bens-iphone", "303-555-0142", "someone at 12 Maple Street"]

    def test_no_text_from_the_file_is_published(self):
        """Every field that takes free text, filled with each identifier, in good and in broken records."""
        for leak in self.LEAKS:
            for field in pathway.RECORD_FIELDS:
                text = versions({**record("ios"), field: leak}, cannot=[
                    {"version": "1.3.13", "platform": "tvos", "reason": "Away.", "on": "2026-12-20",
                     ("reason" if field in ("device", "build", "commit", "artifact") else field): leak}],
                    ship=[{"version": "1.3.13", "on": leak}])
                for changed in (None, lambda x, y: ["a.swift"], lambda x, y: None):
                    said = json.dumps(path(text=text, changed=changed))
                    self.assertNotIn(json.dumps(leak)[1:-1], said, field)

    def test_the_whole_published_row(self):
        p = path(text=versions(record("ios", device="iphone12"), cannot=self.cannot("tvos")))
        self.assertEqual([r["detail"] for r in p["platforms"]],
                         ["Seen on an iPhone on 2026-12-20, at commit aaaaaaa.",
                          "Could not be seen. The reason was written on 2026-12-20."])
        self.assertEqual(path(text=versions(record("ios", device="bens-iphone")))["platforms"][0]["detail"],
                         "Seen on 2026-12-20, at commit aaaaaaa.")

    def test_a_hash_git_does_not_know_is_not_published(self):
        udid = "00008110001a2b3c4d5e00008110001a2b3c4d5e"
        p = path(text=versions(record("ios", commit=udid)), changed=lambda x, y: None)
        self.assertNotIn(udid[:7], json.dumps(p))


class Order(unittest.TestCase):
    def test_a_missing_idea_line_hides_nothing_after_it(self):
        p = path(a=app(live_versions=LIVE), files={}, text=BOTH, uploads=uploaded())
        self.assertEqual((p["stage"], p["next"]), ("store", "announced"))
        self.assertEqual(p["line"], "1.3.13: in the store; not yet announced. No dated idea line.")

    def test_the_owners_rows_are_the_owners_wherever_the_first_gap_is(self):
        p = path()
        self.assertEqual(p["next"], "seen")
        self.assertEqual([stage(p, k)["mark"] for k in ("store", "announced")], ["you", "you"])


class Gate(unittest.TestCase):
    def gate(self, text, changed=lambda x, y: []):
        doc, _ = pathway.read_versions(text)
        return pathway.test_build_gate(doc, "1.3.13", ENTRY["platforms"], B, changed, lambda p: True)

    def test_refuses_without_a_record_for_each_platform(self):
        self.assertEqual(len(self.gate(None)), 2)
        self.assertEqual(len(self.gate(versions(record("ios")))), 1)

    def test_allows_when_seen_and_refuses_after_code_changes(self):
        self.assertEqual(self.gate(BOTH), [])
        self.assertEqual(len(self.gate(BOTH, lambda x, y: ["a.swift"])), 2)


class TestBuild(unittest.TestCase):
    def state(self, **kw):
        return stage(path(text=BOTH, **kw), "test_build")["state"]

    def test_only_this_versions_upload_counts(self):
        self.assertEqual(self.state(uploads=uploaded("1.3.12")), "unmet")
        self.assertEqual(self.state(uploads=uploaded()), "met")

    def test_every_store_the_app_is_in(self):
        entry = {**ENTRY, "stores": {"apple_bundle_id": "x", "play_package": "y"}}
        self.assertEqual(self.state(entry=entry, a=app(pulse_data=PULSE_PLAY),
                                    uploads={**uploaded(), "play": []}), "unmet")

    def test_nothing_unread_is_reported_as_no_build(self):
        unread = {"sha": None, "url": None, "version": None}
        play = {**ENTRY, "stores": {"play_package": "y"}}
        self.assertEqual(self.state(uploads={"apple": [unread]}), "unknown")           # a run
        self.assertEqual(self.state(uploads={}), "unknown")                            # no workflow
        self.assertEqual(self.state(entry=play, uploads={"play": []}), "unknown")      # no Pulse
        self.assertEqual(self.state(a=app(surfaces={"store": {"status": "could_not_check"}})), "unknown")
        pulse = app(surfaces=None, pulse_data=PULSE_PLAY)                              # Pulse, no App Store
        self.assertEqual(self.state(a=pulse), "unknown")
        self.assertEqual(stage(path(a=pulse, text=BOTH), "store")["state"], "unknown")

    def test_an_internal_track_or_a_served_version_is_a_build(self):
        entry = {**ENTRY, "stores": {"play_package": "y"}}
        pulse = {"stores": [{"store": "Google Play", "platform": "Internal", "version": "1.3.13"}]}
        self.assertEqual(self.state(entry=entry, a=app(pulse_data=pulse)), "met")
        self.assertEqual(self.state(a=app(live_versions=LIVE)), "met")


class Uploads(unittest.TestCase):
    def test_a_check_run_of_the_android_build_is_not_an_upload(self):
        source = "uses: r0adkll/upload-google-play@v1"
        push = {"event": "push", "head_branch": "main"}
        self.assertFalse(pathway.uploads_a_build("android-build.yml", source, push))
        self.assertTrue(pathway.uploads_a_build("android-build.yml", source, {"event": "push", "head_branch": "v1.2-android"}))
        self.assertTrue(pathway.uploads_a_build("android-build.yml", source, {"event": "workflow_dispatch"}))
        self.assertFalse(pathway.uploads_a_build("android-build.yml", "no upload", {"event": "workflow_dispatch"}))
        self.assertTrue(pathway.uploads_a_build("play-release.yml", None, push))


class Store(unittest.TestCase):
    def got(self, **kw):
        return stage(path(text=BOTH, uploads=uploaded(), **kw), "store")

    def test_a_repository_ahead_of_its_store(self):
        old = [{**LIVE[0], "version": "1.2.9"}]
        p = path(a=app(live_versions=old), text=BOTH, uploads=uploaded())
        self.assertEqual(p["line"], "1.3.13: in testing; not yet in the App Store.")
        self.assertEqual(stage(p, "store")["mark"], "you")

    def test_one_platform_behind_is_not_in_the_store(self):
        rows = LIVE + [{"store": "App Store", "platform": "Mac", "version": "1.2.9"}]
        self.assertEqual(self.got(a=app(live_versions=rows))["state"], "unmet")

    def test_in_review_waits(self):
        pulse = {"stores": [{"store": "App Store", "platform": "Mac", "in_flight": {"version": "1.3.13"}}]}
        self.assertEqual(self.got(a=app(pulse_data=pulse))["mark"], "waiting")

    def test_a_store_that_could_not_be_read_is_not_measured(self):
        self.assertEqual(self.got(a=app(surfaces={"store": {"status": "could_not_check"}}))["state"], "unknown")

    def test_a_store_that_serves_it_is_said_even_with_an_earlier_gap(self):
        self.assertEqual(path(a=app(live_versions=LIVE))["line"], "1.3.13: in the store; not yet seen on iPhone or Apple TV.")


class Announced(unittest.TestCase):
    TABLE = "## Announced\n\n| Date | Version | Where | Link |\n|---|---|---|---|\n| {} | 1.3.13 | Bluesky | x |\n"

    def state(self, text):
        a = app(live_versions=LIVE, promotion=promotion.read(text))
        return stage(path(a=a, text=BOTH, uploads=uploaded()), "announced")["state"]

    def test_a_dated_row_or_the_on_purpose_line(self):
        self.assertEqual(self.state(self.TABLE.format("December 21, 2026")), "met")
        self.assertEqual(self.state(self.DECLINED), "declined")

    DECLINED = "## Announced\n1.3.13: not announced, on purpose.\n"

    def test_declined_is_never_told_as_announced(self):
        notes = promotion.read(self.DECLINED)
        p = path(a=app(promotion=notes))
        self.assertEqual((p["stage"], p["line"]), ("built", "1.3.13: built; not yet seen on iPhone or Apple TV."))
        p = path(a=app(live_versions=LIVE, promotion=notes), text=BOTH, uploads=uploaded())
        self.assertEqual((p["stage"], p["next"], p["line"]),
                         ("store", None, "1.3.13: in the store; not announced, on purpose."))
        self.assertEqual(stage(p, "announced")["mark"], "met")
        p = path(a=app(live_versions=LIVE, promotion={"dated": ["1.3.13"]}), text=BOTH, uploads=uploaded())
        self.assertEqual(p["line"], "1.3.13: announced.")

    def test_an_undated_row_does_not_close_it(self):
        self.assertEqual(self.state(self.TABLE.format("")), "unmet")


class Collected(unittest.TestCase):
    """src_pathway against a real repository: git answers, and a GitHub that knows one run."""

    def git(self, *args):
        return subprocess.run(["git", "-C", self.d, "-c", "user.name=t", "-c", "user.email=t@example.com",
                               *args], check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, name, text):
        p = Path(self.d, name)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        self.git("add", "-A")
        self.git("commit", "-qm", name)
        return self.git("rev-parse", "HEAD")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = tmp.name
        self.git("init", "-q", "-b", "main")
        self.built = self.commit("AppVersion.xcconfig", "MARKETING_VERSION = 1.3.13\n")

    def run_path(self, sha):
        class Hub:
            def get(_, url, params=None, allow_404=False):
                if "appstore-build.yml" not in url:
                    return None
                if sha is None:
                    raise RuntimeError("502")
                return {"workflow_runs": [{"head_sha": sha, "html_url": "u"}]}
        return collect.src_pathway(Hub(), ENTRY, app(pulse_data=PULSE_PLAY), Path(self.d))

    def test_reads_the_upload_the_records_and_the_diff(self):
        self.commit("docs/seen/ios.png", "png")
        self.commit("VERSIONS.json", versions(record("ios", commit=self.built),
                                              record("tvos", commit=self.built)))
        rows = {r["platform"]: r["state"] for r in self.run_path(self.built)["platforms"]}
        self.assertEqual(rows, {"ios": "seen", "tvos": "not_seen"})  # tvos.png is not committed
        self.assertEqual(stage(self.run_path(self.built), "test_build")["state"], "met")
        self.commit("app.swift", "x")
        old = self.commit("AppVersion.xcconfig", "MARKETING_VERSION = 1.3.12\n")
        self.assertEqual({r["state"] for r in self.run_path(old)["platforms"]}, {"not_seen"})
        for unread in (B, None):  # a commit the clone lacks, and a run list GitHub would not give
            self.assertEqual({r["platform"]: r["state"] for r in self.run_path(unread)["platforms"]},
                             {"ios": "unread", "tvos": "not_seen"})

    def test_a_file_git_could_not_read_is_unread(self):
        real = collect.git_show
        self.addCleanup(setattr, collect, "git_show", real)

        def broken(clone, name, ref="HEAD"):
            if name in ("VERSIONS.json", "DECISIONS.md"):
                raise RuntimeError("fetch failed")
            return real(clone, name, ref)
        collect.git_show = broken
        p = self.run_path(self.built)
        self.assertEqual((stage(p, "idea")["state"], stage(p, "seen")["state"]), ("unknown", "unknown"))

    def test_no_clone_or_a_failure_says_the_version_was_not_read(self):
        entry, errors = {**ENTRY, "id": "a"}, []
        for clone in (None, Path(self.d, "gone")):
            got = collect.pathway_or_unread(errors, None, entry, app(), clone)
            self.assertEqual(got["line"], "Its version could not be read.")
        self.assertEqual(len(errors), 1)

    def test_no_upload_workflow_leaves_the_family_unknown(self):
        class Hub:
            def get(_, url, params=None, allow_404=False):
                return None
        self.assertEqual(collect.src_uploads(Hub(), ENTRY, Path(self.d)), {})

    def test_an_upload_commit_the_clone_lacks_is_unread_not_missing(self):
        self.assertEqual(stage(self.run_path(B), "test_build")["state"], "unknown")

    def test_past_versions_are_fetched_in_one_request(self):
        second = self.commit("AppVersion.xcconfig", "MARKETING_VERSION = 1.3.14\n")
        self.git("config", "uploadpack.allowFilter", "true")
        self.git("config", "uploadpack.allowAnySHA1InWant", "true")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        subprocess.run(["git", "clone", "-q", "--filter=blob:none", "--no-checkout", f"file://{self.d}", tmp.name],
                       check=True, capture_output=True)
        asked, real = [], collect.fetch_objects
        collect.fetch_objects = lambda clone, oids: (asked.append(len(oids)), real(clone, oids))
        self.addCleanup(setattr, collect, "fetch_objects", real)
        got = collect.versions_at(Path(tmp.name), "AppVersion.xcconfig", {self.built, second, B})
        self.assertEqual(got, {self.built: "1.3.13", second: "1.3.14"})
        self.assertEqual(asked, [2])


if __name__ == "__main__":
    unittest.main()
