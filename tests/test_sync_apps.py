import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import sync_apps  # noqa: E402
import tiers  # noqa: E402

os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")

MANIFEST = {
    "version": 1,
    "shared": {"folders": [".claude/skills/", "tools/", "docs/", ".github/workflows/"],
               "files": ["AGENTS.md", ".template-version"],
               "owner_marks": ["secret", "settings.json", "/hooks/"]},
    "classes": {
        "synced": [
            {"patterns": ["docs/**"], "add_missing": False, "why": "docs"},
            {"patterns": ["docs/new/**"], "add_missing": True, "why": "new docs"},
            {"patterns": ["tools/*.py"], "add_missing": False, "why": "tools"},
            {"patterns": [".claude/hooks/**", "tools/secret_thing.py"], "add_missing": True, "why": "a mistake: not shared"},
        ],
        "seeded": [{"patterns": ["AGENTS.md", "docs/path/**"], "why": "owned by the app"}],
        "never": [{"patterns": ["js/**"], "why": "app code"}],
    },
}


def g(root, *args, check=True):
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                       env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})
    if check and r.returncode:
        raise AssertionError(r.stderr)
    return r.stdout


def write(root, rel, text, mode=None):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    if mode:
        p.chmod(mode)


def commit(root, msg):
    g(root, "add", "-A")
    g(root, "commit", "-q", "-m", msg)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.t = self.dir / "template"
        g(self.dir, "init", "-q", "-b", "main", str(self.t))
        write(self.t, "tools/template_sync.json", json.dumps(MANIFEST))
        write(self.t, "docs/a.md", "a v1\n")
        write(self.t, "docs/b.md", "b v1\n")
        write(self.t, "docs/c.md", "c v1\n")
        write(self.t, "docs/new/d.md", "d v1\n")
        write(self.t, "docs/path/p.md", "path v1\n")
        write(self.t, "tools/run.py", "run v1\n", 0o755)
        write(self.t, "tools/secret_thing.py", "s\n")
        write(self.t, ".claude/hooks/start.sh", "h v1\n")
        write(self.t, "AGENTS.md", "rules v1\n")
        write(self.t, "js/app.js", "app v1\n")
        commit(self.t, "v1")
        # the app is made from v1, then the template moves on
        self.origin = self.dir / "origin.git"
        g(self.dir, "clone", "-q", "--bare", str(self.t), str(self.origin))
        for f, t in (("docs/a.md", "a v2\n"), ("docs/c.md", "c v2\n"), ("tools/run.py", "run v2\n"), ("docs/new/d.md", "d v2\n"),
                     ("docs/path/p.md", "path v2\n"), ("AGENTS.md", "rules v2\n"), ("js/app.js", "app v2\n"), (".claude/hooks/start.sh", "h v2\n")):
            write(self.t, f, t)
        write(self.t, "docs/new/e.md", "e v1\n")
        write(self.t, "docs/f.md", "f v1\n")
        commit(self.t, "Move on: docs a, c, d, tools run")
        self.app = self.dir / "app"
        g(self.dir, "clone", "-q", str(self.origin), str(self.app))
        write(self.app, "docs/c.md", "c edited by the app\n")
        write(self.app, "AGENTS.md", "the app's own rules\n")
        write(self.app, "docs/path/p.md", "the app's own path\n")
        write(self.app, "js/app.js", "the app's own code\n")
        write(self.app, "tools/mine.py", "only here\n")
        commit(self.app, "app edits")
        self.template = sync_apps.Template(self.t)

    def tearDown(self):
        self.tmp.cleanup()

    def paths(self, plan):
        return sorted(f["path"] for f in plan["files"])


class Plan(Base):
    def test_behind_new_edited_and_nothing_else(self):
        plan = sync_apps.plan_app(self.template, self.app, "x")
        self.assertEqual(self.paths(plan), ["docs/a.md", "docs/new/d.md", "docs/new/e.md", "tools/run.py"])
        self.assertEqual({f["path"]: f["status"] for f in plan["files"]},
                         {"docs/a.md": "behind", "docs/new/d.md": "behind", "docs/new/e.md": "new", "tools/run.py": "behind"})
        self.assertEqual(plan["edited"], ["docs/c.md"])
        self.assertFalse(plan["current"])
        self.assertEqual(plan["behind_count"], 4)

    def test_an_app_edited_file_is_never_in_the_plan(self):
        self.assertNotIn("docs/c.md", self.paths(sync_apps.plan_app(self.template, self.app, "x")))

    def test_seeded_and_never_files_are_never_in_the_plan(self):
        p = self.paths(sync_apps.plan_app(self.template, self.app, "x"))
        for bad in ("AGENTS.md", "docs/path/p.md", "js/app.js", "tools/mine.py"):
            self.assertNotIn(bad, p)

    def test_a_path_outside_the_shared_list_is_never_written_even_if_listed_as_synced(self):
        p = self.paths(sync_apps.plan_app(self.template, self.app, "x"))
        self.assertNotIn(".claude/hooks/start.sh", p)
        self.assertNotIn("tools/secret_thing.py", p)

    def test_files_missing_in_the_app_are_added_only_where_the_manifest_adds(self):
        p = self.paths(sync_apps.plan_app(self.template, self.app, "x"))
        self.assertIn("docs/new/e.md", p)
        self.assertNotIn("docs/f.md", p)

    def test_an_accepted_path_is_skipped_and_reported(self):
        acc = [{"app": "x", "rule": "files-behind", "items": ["docs/a.md", "docs/new/*"], "reason": "kept"}]
        plan = sync_apps.plan_app(self.template, self.app, "x", acc)
        self.assertEqual(self.paths(plan), ["tools/run.py"])
        self.assertIn("docs/a.md", plan["accepted"])

    def test_acceptance_is_per_app_and_per_rule(self):  # negative control
        other_app = [{"app": "y", "rule": "files-behind", "items": ["docs/a.md"]}]
        other_rule = [{"app": "x", "rule": "skill-shadows-plugin", "items": ["docs/a.md"]}]
        for acc in (other_app, other_rule):
            self.assertIn("docs/a.md", self.paths(sync_apps.plan_app(self.template, self.app, "x", acc)))

    def test_identical_apps_are_current(self):  # negative control
        clean = self.dir / "clean"
        g(self.dir, "clone", "-q", str(self.t), str(clean))
        plan = sync_apps.plan_app(self.template, clean, "x")
        self.assertTrue(plan["current"])
        self.assertEqual((plan["files"], plan["edited"]), ([], []))

    def test_whitespace_only_differences_do_not_count(self):
        write(self.app, "docs/a.md", "a v2   \r\n")
        self.assertNotIn("docs/a.md", self.paths(sync_apps.plan_app(self.template, self.app, "x")))

    def test_the_stamp_is_read(self):
        write(self.app, ".template-version", json.dumps({"commit": "abc", "date": "2026-12-01"}))
        self.assertEqual(sync_apps.plan_app(self.template, self.app, "x")["stamp"]["commit"], "abc")
        write(self.app, ".template-version", "not json")
        self.assertIsNone(sync_apps.plan_app(self.template, self.app, "x")["stamp"])

    def test_the_cap_limits_the_lists_but_not_the_count(self):
        plan = sync_apps.plan_app(self.template, self.app, "x", cap=2)
        self.assertEqual((len(plan["files"]), plan["behind_count"]), (2, 4))


FAKE_GH = """#!/bin/sh
echo "$@" >> "$GH_LOG"
case "$3 $4" in
  "GET repos/o/app/pulls?head=o:fleet/template-sync&state=open&per_page=10")
    if [ -f "$GH_OPEN" ]; then echo '[{"number":5,"html_url":"https://github.com/o/app/pull/5"}]'; else echo '[]'; fi ;;
  "POST repos/o/app/pulls") cat >> "$GH_LOG"; touch "$GH_OPEN"; echo '{"number":5,"html_url":"https://github.com/o/app/pull/5"}' ;;
  "PATCH repos/o/app/pulls/5") cat >> "$GH_LOG" ;;
  *) echo "unexpected: $@" >&2; exit 1 ;;
esac
"""

class Apply(Base):
    def prepare(self):
        work = self.dir / "work"
        sync_apps.clone(str(self.origin), work, "main")
        return work

    def apply(self, gh=None, **kw):
        work = self.prepare()
        plan = sync_apps.plan_app(self.template, work, "x")
        return sync_apps.apply_plan(self.template, plan, "o/app", "main", work, "2026-12-17", gh=gh, **kw), work

    def test_pushes_the_branch_with_only_synced_files_and_the_stamp(self):
        # the app's own main on origin is the v1 clone: nothing of the app's edits is there
        with mock.patch.dict(sync_apps.COMMIT_EXTRA, {"note": "The owner, December 17, 2026: \"keep every app up to date\""}):
            res, _ = self.apply()
        self.assertEqual(res["action"], "pushed")
        tree = g(self.origin, "ls-tree", "-r", "--name-only", "fleet/template-sync").split()
        diff = g(self.origin, "diff", "--name-only", "main", "fleet/template-sync").split()
        self.assertEqual(sorted(diff), [".template-version", "docs/a.md", "docs/c.md", "docs/new/d.md", "docs/new/e.md", "tools/run.py"])
        self.assertNotIn("docs/f.md", tree)
        stamp = json.loads(g(self.origin, "show", "fleet/template-sync:.template-version"))
        self.assertEqual(stamp["commit"], self.template.commit)
        msg = g(self.origin, "log", "-1", "--format=%B", "fleet/template-sync")
        self.assertIn("The owner, December 17, 2026:", msg)
        self.assertIn(f"Fleet-Template-Sync: {self.template.commit}", msg)
        self.assertEqual(g(self.origin, "rev-parse", "main"), g(self.t, "rev-parse", "HEAD~1"))  # main was not touched

    def test_executable_mode_is_kept(self):
        self.apply()
        self.assertIn("100755", g(self.origin, "ls-tree", "fleet/template-sync", "tools/run.py"))

    def test_running_again_with_the_same_state_changes_nothing(self):
        self.apply()
        shutil_work = self.dir / "work"
        import shutil
        shutil.rmtree(shutil_work)
        res, _ = self.apply()
        self.assertEqual(res["action"], "nothing")

    def test_our_own_branch_is_updated_when_the_template_moves(self):
        self.apply()
        first = g(self.origin, "rev-parse", "fleet/template-sync").strip()
        write(self.t, "docs/a.md", "a v3\n")
        commit(self.t, "v3")
        self.template = sync_apps.Template(self.t)
        import shutil
        shutil.rmtree(self.dir / "work")
        res, _ = self.apply()
        self.assertEqual(res["action"], "pushed")
        self.assertNotEqual(first, g(self.origin, "rev-parse", "fleet/template-sync").strip())
        self.assertEqual(g(self.origin, "show", "fleet/template-sync:docs/a.md"), "a v3\n")

    def test_a_branch_someone_else_changed_is_never_overwritten(self):  # negative control
        self.apply()
        other = self.dir / "other"
        g(self.dir, "clone", "-q", "-b", "fleet/template-sync", str(self.origin), str(other))
        write(other, "docs/mine.md", "a person's commit\n")
        commit(other, "A person edits the sync branch")
        g(other, "push", "-q", "origin", "fleet/template-sync")
        before = g(self.origin, "rev-parse", "fleet/template-sync").strip()
        import shutil
        shutil.rmtree(self.dir / "work")
        res, _ = self.apply()
        self.assertEqual(res["action"], "skipped")
        self.assertEqual(g(self.origin, "rev-parse", "fleet/template-sync").strip(), before)

    def test_opens_one_pull_request_never_requests_auto_merge_then_updates_it(self):
        gh = self.dir / "gh"
        gh.write_text(FAKE_GH)
        gh.chmod(gh.stat().st_mode | stat.S_IXUSR)
        os.environ.update(GH_LOG=str(self.dir / "gh.log"), GH_OPEN=str(self.dir / "gh.open"))
        res, _ = self.apply(gh=str(gh))
        self.assertEqual((res["pr_action"], res["pr"]), ("opened", 5))
        log = (self.dir / "gh.log").read_text()
        self.assertIn("POST repos/o/app/pulls", log)
        self.assertIn('"head": "fleet/template-sync"', log)
        self.assertIn('"base": "main"', log)
        self.assertNotIn("/merge", log)
        self.assertNotIn("auto_merge", log)
        self.assertNotIn("--auto", log)
        write(self.t, "docs/a.md", "a v3\n")
        commit(self.t, "v3")
        self.template = sync_apps.Template(self.t)
        import shutil
        shutil.rmtree(self.dir / "work")
        res, _ = self.apply(gh=str(gh))
        self.assertEqual(res["pr_action"], "updated")
        self.assertEqual((self.dir / "gh.log").read_text().count("POST repos/o/app/pulls"), 1)
        self.assertIn("PATCH repos/o/app/pulls/5", (self.dir / "gh.log").read_text())

    def test_the_pull_request_body_lists_every_file_with_a_reason_and_the_range(self):
        plan = sync_apps.plan_app(self.template, self.app, "x")
        body = sync_apps.pr_body("o/template", plan, "0123456789abcdef")
        for f in plan["files"]:
            self.assertIn(f"- `{f['path']}`: {f['reason']}", body)
        self.assertIn("https://github.com/o/template/compare/0123456789abcdef...", body)
        self.assertIn("Left alone because the app changed them: `docs/c.md`", body)


FAKE_PRESS = """from pathlib import Path
root = Path(__file__).resolve().parent.parent
(root / "press/index.html").write_text("built from " + (root / "docs/templates/press/page.html").read_text())
"""


class PressPageSync(Base):
    def setUp(self):
        super().setUp()
        app = self.dir / "seed"
        g(self.dir, "clone", "-q", str(self.origin), str(app))
        for root in (self.t, app):
            write(root, "docs/templates/press/page.html", "skeleton v1\n")
            write(root, "tools/press_page.py", FAKE_PRESS)
        write(app, "press/_press.json", "{}")
        write(app, "press/index.html", "built from skeleton v1\n")
        commit(self.t, "press v1")
        commit(app, "press v1")
        g(app, "push", "-q", "origin", "main")

    def test_a_changed_skeleton_brings_the_rebuilt_page_and_still_merges_itself(self):
        write(self.t, "docs/templates/press/page.html", "skeleton v2\n")
        commit(self.t, "the template changes the press skeleton")
        template = sync_apps.Template(self.t)
        work = self.dir / "work"
        sync_apps.clone(str(self.origin), work, "main")
        plan = sync_apps.plan_app(template, work, "x")
        self.assertEqual(sync_apps.apply_plan(template, plan, "o/app", "main", work, "2026-12-22", gh=None)["action"], "pushed")
        self.assertEqual(g(self.origin, "show", "fleet/template-sync:press/index.html"), "built from skeleton v2\n")
        diff = g(self.origin, "diff", "--name-only", "main", "fleet/template-sync").split()
        ok, why = sync_apps.merge_verdict(pr(files=[{"path": p} for p in diff]), True)
        self.assertTrue(ok, why)

    def test_the_built_page_is_automatic_only_with_its_source_from_the_sync(self):  # negative control
        both = ["press/index.html", "docs/templates/press/page.html"]
        self.assertEqual(tiers.tier_for(both, "workflow", False)[0], tiers.AUTOMATIC)
        for files, kind, is_template in ((["press/index.html", "docs/a.md"], "workflow", False), (both, "agent", False),
                                         (both, "workflow", True), (both + ["press/_owner.md"], "workflow", False)):
            self.assertEqual(tiers.tier_for(files, kind, is_template)[0], tiers.OWNER, (files, kind, is_template))


class RenamedFiles(unittest.TestCase):
    def test_an_app_file_renamed_into_docs_never_merges_itself(self):
        def api(path, gh=None, **kw):
            if "/files" in path:
                return [{"filename": "docs/app.js", "previous_filename": "js/app.js", "status": "renamed"}]
            if "/comments" in path or "/commits?" in path:
                return []
            if "/check-runs" in path:
                return {"check_runs": [{"status": "completed", "conclusion": "success"}]}
            if path.endswith("/status"):
                return {"statuses": []}
            repo = {"full_name": "o/app"}
            return {"html_url": "u", "head": {"sha": "s", "ref": "fleet/template-sync", "repo": repo}, "base": {"repo": repo}}
        old, sync_apps.ghrest.api = sync_apps.ghrest.api, api
        try:
            ok, why = sync_apps.merge_verdict(sync_apps.read_pull("o/app", 1, "gh"), True)
        finally:
            sync_apps.ghrest.api = old
        self.assertFalse(ok)
        self.assertIn("js/app.js", why)


class Selection(unittest.TestCase):
    def test_only_apps_made_from_the_template(self):
        entries = [{"id": "a", "kind": "app"}, {"id": "b", "kind": "app", "drift": False}, {"id": "c", "kind": "template"},
                   {"id": "d", "kind": "plugin", "drift": "plugin"}, {"id": "e", "kind": "app", "template_sync": False}, {"id": "f", "kind": "tool"}]
        self.assertEqual([e["id"] for e in sync_apps.syncable(entries)], ["a", "f"])


TEMPLATE_CHECKOUT = ROOT.parent / "UniversalAppTemplate" / "tools" / "template_sync.json"


@unittest.skipUnless(TEMPLATE_CHECKOUT.is_file(), "the template checkout is not beside this repository")
class WithTheRealManifest(unittest.TestCase):
    def setUp(self):
        self.m = json.loads(TEMPLATE_CHECKOUT.read_text())

    def test_this_matcher_agrees_with_the_manifests_own_examples(self):
        for ex in self.m["examples"]:
            self.assertEqual(sync_apps.classify(self.m, ex["path"]), ex["class"], ex["path"])

    def test_the_manifests_shared_mirror_equals_tiers(self):
        s = self.m["shared"]
        self.assertEqual(tuple(s["folders"]), tiers.SHARED_FOLDERS)
        self.assertEqual(tuple(s["files"]), tiers.SHARED_FILES)
        self.assertEqual(tuple(s["owner_marks"]), tiers.OWNER_ONLY_MARKS)
        g = self.m["guards"]
        self.assertEqual(g["plugin_folder"], tiers.PLUGIN_FOLDER)
        self.assertEqual(g["settings_file"], tiers.SETTINGS_FILE)
        self.assertEqual(tuple(g["settings_keys"]), tiers.CLAUDE_SETTINGS_KEYS)
        self.assertEqual(tuple(g["replaced_hooks"]), tiers.REPLACED_HOOKS)

    def test_a_synced_path_the_mirror_does_not_call_shared_would_be_caught(self):  # negative control
        m = json.loads(json.dumps(self.m))
        m["shared"]["folders"] = ["tools/"]
        self.assertFalse(sync_apps.is_shared(m, "docs/platforms/web.md"))
        self.assertTrue(sync_apps.is_shared(self.m, "docs/platforms/web.md"))


if __name__ == "__main__":
    unittest.main()


class UpdatesOnly(Base):
    def setUp(self):
        Plan.setUp(self)

    def tearDown(self):
        Plan.tearDown(self)

    def test_an_app_not_made_from_the_template_gets_no_new_files(self):
        full = self.paths(sync_apps.plan_app(self.template, self.app, "x"))
        only = sync_apps.plan_app(self.template, self.app, "x", add_new_files=False)
        self.assertIn("docs/new/e.md", full)
        self.assertNotIn("docs/new/e.md", self.paths(only))
        self.assertTrue(only["updates_only"])
        self.assertIn("docs/a.md", self.paths(only))  # a file it has, behind, is still updated

    def test_a_named_path_is_added_to_a_tool_and_no_other(self):
        plan = sync_apps.plan_app(self.template, self.app, "x", add_new_files=False, also_add=["docs/new/e.md"])
        only = sync_apps.plan_app(self.template, self.app, "x", add_new_files=False)
        self.assertEqual(set(self.paths(plan)) - set(self.paths(only)), {"docs/new/e.md"})

    def test_the_default_adds_new_files(self):  # negative control
        plan = sync_apps.plan_app(self.template, self.app, "x")
        self.assertFalse(plan["updates_only"])
        self.assertIn("docs/new/e.md", self.paths(plan))


FAKE_REST_GH = """#!PYTHON
import json, os, sys
a = sys.argv[1:]
method, path = a[2], a[3]
log = open(os.environ["GH_LOG"], "a")
log.write(method + " " + path + "\\n")
routes = json.load(open(os.environ["GH_ROUTES"]))
if method == "PUT" and path.endswith("/merge"):
    log.write(sys.stdin.read() + "\\n")
    mode = os.environ.get("GH_MERGE", "ok")
    once = os.environ["GH_LOG"] + ".once"
    if mode == "refuse":
        sys.stderr.write("gh: Resource not accessible by integration (HTTP 403)\\n"); sys.exit(1)
    if mode == "modified-once" and not os.path.exists(once):
        open(once, "w").close()
        sys.stderr.write("gh: Base branch was modified. Review and try the merge again. (HTTP 405)\\n"); sys.exit(1)
    print(json.dumps({"merged": True})); sys.exit(0)
if method == "DELETE":
    sys.exit(0)
key = path.split("?")[0]
if key not in routes:
    sys.stderr.write("gh: Not Found (HTTP 404)\\n"); sys.exit(1)
print(json.dumps(routes[key]))
"""


def rest_routes(prs, workflows=2):
    """The REST answers that stand for the old gh-shaped fixtures."""
    r = {"repos/o/app/pulls": [{"number": p["number"]} for p in prs],
         "repos/o/app/actions/workflows": {"total_count": workflows}}
    for p in prs:
        n = p["number"]
        base = f"repos/o/app/pulls/{n}"
        fork = "x/fork" if p.get("isCrossRepository") else "o/app"
        r[base] = {"html_url": p["url"], "draft": p.get("isDraft"), "base": {"repo": {"full_name": "o/app"}},
                   "head": {"sha": "abc", "ref": "fleet/template-sync", "repo": {"full_name": fork}}}
        r[base + "/files"] = [{"filename": f["path"]} for f in p["files"]]
        r[f"repos/o/app/issues/{n}/comments"] = [{"author_association": c.get("authorAssociation"), "body": c.get("body")}
                                                 for c in p["comments"]]
        roll = p["statusCheckRollup"]
        r[f"repos/o/app/commits/abc/check-runs"] = {"check_runs": [
            {"name": c.get("name"), "status": c["status"].lower(), "conclusion": c["conclusion"].lower()} for c in roll if c["__typename"] == "CheckRun"]}
        r[f"repos/o/app/commits/abc/status"] = {"statuses": [
            {"state": c["state"].lower()} for c in roll if c["__typename"] == "StatusContext"]}
        r[base + "/commits"] = [{"commit": {"committer": {"date": c.get("committedDate")}}} for c in p.get("commits", [])]
    return r


GOOD_FILES = [{"path": "docs/a.md"}, {"path": ".template-version"}, {"path": "tools/x.py"}]
PASS = [{"__typename": "CheckRun", "status": "COMPLETED", "conclusion": "SUCCESS", "name": "build"}]


def pr(**kw):
    base = {"number": 7, "url": "https://github.com/o/app/pull/7", "isDraft": False, "isCrossRepository": False,
            "files": GOOD_FILES, "statusCheckRollup": PASS, "comments": []}
    base.update(kw)
    return base


class MergeReady(Base):
    def verdict(self, **kw):
        has = kw.pop("has_checks", True)
        return sync_apps.merge_verdict(pr(**kw), has)

    def test_every_check_finished_and_passed_merges(self):
        ok, why = self.verdict()
        self.assertTrue(ok)
        self.assertIn("passed", why)

    def test_a_failing_check_never_merges(self):
        bad = PASS + [{"__typename": "CheckRun", "status": "COMPLETED", "conclusion": "FAILURE", "name": "tests"}]
        self.assertFalse(self.verdict(statusCheckRollup=bad)[0])

    def test_a_check_still_running_never_merges(self):
        run_ = PASS + [{"__typename": "CheckRun", "status": "IN_PROGRESS", "conclusion": "", "name": "tests"}]
        ok, why = self.verdict(statusCheckRollup=run_)
        self.assertFalse(ok)
        self.assertIn("still running", why)

    def test_no_checks_yet_waits_when_the_repository_has_workflows_and_merges_when_it_has_none(self):
        self.assertFalse(self.verdict(statusCheckRollup=[], has_checks=True)[0])
        ok, why = self.verdict(statusCheckRollup=[], has_checks=False)
        self.assertTrue(ok)
        self.assertIn("no checks", why)

    def test_no_check_after_ten_quiet_minutes_means_the_repository_runs_none_on_pull_requests(self):
        import datetime as dt
        now = dt.datetime(2026, 12, 17, 12, 0, tzinfo=dt.timezone.utc)
        new = [{"committedDate": "2026-12-17T11:55:00Z"}]
        old = [{"committedDate": "2026-12-17T11:30:00Z"}]
        self.assertFalse(sync_apps.merge_verdict(pr(statusCheckRollup=[], commits=new), True, now)[0])
        ok, why = sync_apps.merge_verdict(pr(statusCheckRollup=[], commits=old), True, now)
        self.assertTrue(ok)
        self.assertIn("runs none on pull requests", why)
        self.assertFalse(sync_apps.merge_verdict(pr(statusCheckRollup=[], commits=[]), True, now)[0])

    def test_a_legacy_status_that_failed_or_is_pending_never_merges(self):
        self.assertFalse(self.verdict(statusCheckRollup=PASS + [{"__typename": "StatusContext", "state": "FAILURE"}])[0])
        self.assertFalse(self.verdict(statusCheckRollup=PASS + [{"__typename": "StatusContext", "state": "PENDING"}])[0])

    def test_a_file_outside_the_shared_list_never_merges(self):
        ok, why = self.verdict(files=GOOD_FILES + [{"path": "js/app.js"}])
        self.assertFalse(ok)
        self.assertIn("js/app.js", why)

    def test_an_owner_only_path_inside_a_shared_folder_never_merges(self):
        self.assertFalse(self.verdict(files=[{"path": "tools/token_helper.py"}])[0])

    def test_a_hold_comment_from_a_member_stops_it_and_a_strangers_does_not(self):
        held = [{"authorAssociation": "OWNER", "body": "Held: the owner wants to read it"}]
        self.assertFalse(self.verdict(comments=held)[0])
        stranger = [{"authorAssociation": "NONE", "body": "Held: nope"}]
        self.assertTrue(self.verdict(comments=stranger)[0])
        released = held + [{"authorAssociation": "OWNER", "body": "Released"}]
        self.assertTrue(self.verdict(comments=released)[0])

    def test_a_fork_a_draft_and_a_truncated_file_list_never_merge(self):
        self.assertFalse(self.verdict(isCrossRepository=True)[0])
        self.assertFalse(self.verdict(isDraft=True)[0])
        self.assertFalse(self.verdict(files=[{"path": f"docs/{i}.md"} for i in range(100)])[0])

    def run_merge(self, prs, workflows=2, mode="ok"):
        gh = self.dir / "gh"
        gh.write_text(FAKE_REST_GH.replace("PYTHON", sys.executable))
        gh.chmod(gh.stat().st_mode | stat.S_IXUSR)
        (self.dir / "routes.json").write_text(json.dumps(rest_routes(prs, workflows)))
        os.environ.update(GH_LOG=str(self.dir / "m.log"), GH_ROUTES=str(self.dir / "routes.json"), GH_MERGE=mode)
        (self.dir / "m.log").write_text("")
        (self.dir / "m.log.once").unlink(missing_ok=True)
        lines = []
        code = sync_apps.merge_ready([{"name": "App", "repository": "o/app"}], str(gh), out=lines.append)
        return code, lines, (self.dir / "m.log").read_text()

    def test_a_ready_pull_request_is_squash_merged_and_its_branch_deleted(self):
        code, lines, log = self.run_merge([pr()])
        self.assertEqual(code, 0)
        self.assertIn("PUT repos/o/app/pulls/7/merge", log)
        self.assertIn('"merge_method": "squash"', log)
        self.assertIn("DELETE repos/o/app/git/refs/heads/fleet/template-sync", log)
        self.assertNotIn("auto", log)
        self.assertIn("merged", lines[0])

    def test_a_failed_check_is_named_with_the_link_even_when_the_tier_would_also_stop_it(self):
        bad = [{"__typename": "CheckRun", "status": "COMPLETED", "conclusion": "FAILURE", "name": "Press page"}]
        for files in (GOOD_FILES, [{"path": "js/app.js"}]):
            code, lines, log = self.run_merge([pr(statusCheckRollup=bad, files=files)])
            self.assertIn("App #7: FAILED CHECK (Press page), left open", lines[0])
            self.assertIn("https://github.com/o/app/pull/7", lines[0])
            self.assertNotIn("/merge", log)

    def test_a_moved_base_branch_is_tried_once_more(self):
        sync_apps.RACE_PAUSE = 0
        code, lines, log = self.run_merge([pr()], mode="modified-once")
        self.assertEqual(code, 0)
        self.assertIn("merged", lines[0])
        self.assertEqual(log.count("PUT repos/o/app/pulls/7/merge"), 2)

    def test_a_refused_merge_is_reported_plainly_and_the_pull_request_stays_open(self):
        code, lines, log = self.run_merge([pr()], mode="refuse")
        self.assertEqual(code, 1)
        self.assertIn("left open, the merge was refused", lines[0])
        self.assertNotIn("DELETE", log)

    def test_a_failed_read_says_could_not_check_and_never_merges(self):  # negative control
        gh = self.dir / "gh"
        gh.write_text(FAKE_REST_GH.replace("PYTHON", sys.executable))
        gh.chmod(gh.stat().st_mode | stat.S_IXUSR)
        (self.dir / "routes.json").write_text("{}")
        os.environ.update(GH_LOG=str(self.dir / "f.log"), GH_ROUTES=str(self.dir / "routes.json"), GH_MERGE="ok")
        lines = []
        self.assertEqual(sync_apps.merge_ready([{"name": "App", "repository": "o/app"}], str(gh), out=lines.append), 1)
        self.assertIn("could not check", lines[0])
        self.assertNotIn("PUT", (self.dir / "f.log").read_text())

    def test_a_failing_one_is_left_open_and_no_merge_command_runs(self):
        bad = [{"__typename": "CheckRun", "status": "COMPLETED", "conclusion": "FAILURE"}]
        _, lines, log = self.run_merge([pr(statusCheckRollup=bad)])
        self.assertNotIn("PUT", log)
        self.assertIn("left open", lines[0])

    def test_no_pull_request_open_says_so(self):
        _, lines, log = self.run_merge([])
        self.assertIn("no sync pull request is open", lines[0])
        self.assertNotIn("PUT", log)

    def test_without_gh_the_script_says_so_in_one_line_and_exits_zero(self):
        import io
        from contextlib import redirect_stdout
        old = os.environ.get("PATH")
        os.environ["PATH"] = str(self.dir)  # a folder with no gh in it
        try:
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = sync_apps.main(["--merge-ready"])
        finally:
            os.environ["PATH"] = old
        self.assertEqual(code, 0)
        self.assertEqual(len(buf.getvalue().strip().splitlines()), 1)
        self.assertIn("gh", buf.getvalue())
