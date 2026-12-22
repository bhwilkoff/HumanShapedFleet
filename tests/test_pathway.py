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


def app(**over):
    return {"version": {"version": "1.3.13"}, "workflows": {"passing": 2, "failing": []},
            "surfaces": {"store": {"status": "ok"}}, "live_versions": [], "pulse_data": None,
            "promotion": {"declined": [], "dated": []}, **over}


def uploaded(version="1.3.13", sha=A):
    return {"apple": [{"sha": sha, "version": version, "url": "https://github.com/o/a/actions/runs/1"}]}


LIVE = [{"store": "App Store", "platform": "iPhone & iPad", "version": "1.3.13"}]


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
        got = [path(files={})["next"], path(a=app(workflows={"passing": 1, "failing": [{"name": "Web"}]}))["next"],
               path()["next"], path(text=BOTH)["next"], path(text=BOTH, uploads=uploaded())["next"],
               path(a=app(live_versions=LIVE), text=BOTH, uploads=uploaded())["next"],
               path(a=app(live_versions=LIVE, promotion={"dated": ["1.3.13"]}), text=BOTH, uploads=uploaded())["next"]]
        self.assertEqual(got, ["idea", "built", "seen", "test_build", "store", "announced", None])

    def test_nothing_typed_moves_the_stage(self):
        text = json.dumps({"stage": "announced", "seen": [], "ship": [{"version": "1.3.13", "on": "2026-12-20"}]})
        p = path(text=text)
        self.assertEqual((p["stage"], stage(p, "store")["state"]), ("built", "unmet"))

    def test_no_version_number_no_path(self):
        self.assertIsNone(path(a=app(version=None)))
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
        for flows, state in (({"passing": 1, "failing": [{"name": "Web"}]}, "unmet"),
                             ({"passing": 0, "failing": []}, "unknown"), (None, "unknown")):
            self.assertEqual(stage(path(a=app(workflows=flows)), "built")["state"], state, flows)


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
            self.assertEqual(self.one(versions(bad))["state"], "not_seen", field)
            self.assertIn(field, p["problems"][0])

    def test_a_date_and_a_sha_are_checked(self):
        self.assertEqual(self.one(versions(record("ios", on="yesterday")))["state"], "not_seen")
        self.assertEqual(self.one(versions(record("ios", commit="HEAD")))["state"], "not_seen")

    def test_the_artifact_must_exist(self):
        self.assertEqual(self.one(BOTH, exists=lambda p: False)["state"], "not_seen")
        web = versions(record("ios", artifact="https://example.com/1.png"))
        self.assertEqual(self.one(web, exists=lambda p: False)["state"], "seen")

    def test_code_changed_since_undoes_it_and_docs_do_not(self):
        self.assertEqual(self.one(BOTH, changed=lambda x, y: ["apple/App.swift"])["state"], "not_seen")
        self.assertEqual(self.one(BOTH, changed=lambda x, y: None)["state"], "not_seen")
        docs = ["VERSIONS.json", "SCRATCHPAD.md", "docs/seen/ios.png"]
        self.assertEqual(self.one(BOTH, changed=lambda x, y: docs)["state"], "seen")

    def test_seen_on_the_uploaded_commit_survives_later_code(self):
        changed = lambda x, y: [] if y == B else ["js/app.js"]
        self.assertEqual(self.one(BOTH, changed=changed, uploads=uploaded(sha=B))["state"], "seen")

    def test_a_written_reason_stands_in_and_is_shown(self):
        text = versions(record("ios"), cannot=[{"version": "1.3.13", "platform": "tvos",
                                                "reason": "The Apple TV is away.", "on": "2026-12-20"}])
        p = path(text=text)
        self.assertEqual(p["next"], "test_build")
        self.assertIn("The Apple TV is away.", stage(p, "seen")["detail"])

    def test_an_unreadable_file_counts_for_nothing_and_says_so(self):
        p = path(text="{oops")
        self.assertEqual(p["next"], "seen")
        self.assertTrue(p["problems"])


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
        self.assertEqual(self.state(entry=entry, uploads={**uploaded(), "play": []}), "unmet")

    def test_unread_uploads_are_not_read_as_none(self):
        self.assertEqual(self.state(uploads={"apple": None}), "unknown")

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
        self.assertTrue(path(a=app(live_versions=LIVE))["line"].endswith("The store already serves it."))


class Announced(unittest.TestCase):
    TABLE = "## Announced\n\n| Date | Version | Where | Link |\n|---|---|---|---|\n| {} | 1.3.13 | Bluesky | x |\n"

    def state(self, text):
        a = app(live_versions=LIVE, promotion=promotion.read(text))
        return stage(path(a=a, text=BOTH, uploads=uploaded()), "announced")["state"]

    def test_a_dated_row_or_the_on_purpose_line(self):
        self.assertEqual(self.state(self.TABLE.format("December 21, 2026")), "met")
        self.assertEqual(self.state("## Announced\n1.3.13: not announced, on purpose.\n"), "met")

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
                return {"workflow_runs": [{"head_sha": sha, "html_url": "u"}]}
        return collect.src_pathway(Hub(), ENTRY, app(), Path(self.d))

    def test_reads_the_upload_the_records_and_the_diff(self):
        self.commit("docs/seen/ios.png", "png")
        self.commit("VERSIONS.json", versions(record("ios", commit=self.built),
                                              record("tvos", commit=self.built)))
        rows = {r["platform"]: r["state"] for r in self.run_path(self.built)["platforms"]}
        self.assertEqual(rows, {"ios": "seen", "tvos": "not_seen"})  # tvos.png is not committed
        self.assertEqual(stage(self.run_path(self.built), "test_build")["state"], "met")
        self.assertEqual(stage(self.run_path(B), "test_build")["state"], "unmet")  # unknown commit
        self.commit("app.swift", "x")
        self.assertEqual({r["state"] for r in self.run_path(B)["platforms"]}, {"not_seen"})

    def test_a_build_whose_version_cannot_be_fetched_is_unread_not_missing(self):
        real = collect.git_show

        def show(clone, path, ref="HEAD"):
            if ref == self.built and path.endswith(".xcconfig"):
                raise RuntimeError("could not fetch from promisor remote")
            return real(clone, path, ref)

        self.commit("notes.md", "x")
        collect.git_show = show
        self.addCleanup(setattr, collect, "git_show", real)
        self.assertEqual(stage(self.run_path(self.built), "test_build")["state"], "unknown")


if __name__ == "__main__":
    unittest.main()
