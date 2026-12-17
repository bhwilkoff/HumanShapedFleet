import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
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
case "$1 $2" in
  "pr list") if [ -f "$GH_OPEN" ]; then echo '[{"number":5,"url":"https://github.com/o/app/pull/5"}]'; else echo '[]'; fi ;;
  "pr create") touch "$GH_OPEN"; echo "https://github.com/o/app/pull/5" ;;
  *) ;;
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

    def test_opens_one_pull_request_requests_auto_merge_then_updates_it(self):
        gh = self.dir / "gh"
        gh.write_text(FAKE_GH)
        gh.chmod(gh.stat().st_mode | stat.S_IXUSR)
        os.environ.update(GH_LOG=str(self.dir / "gh.log"), GH_OPEN=str(self.dir / "gh.open"))
        res, _ = self.apply(gh=str(gh))
        self.assertEqual((res["pr_action"], res["pr"], res["auto_merge"]), ("opened", 5, "requested"))
        log = (self.dir / "gh.log").read_text()
        self.assertIn("pr create --repo o/app --base main --head fleet/template-sync --title Template sync", log)
        self.assertIn("pr merge 5 --repo o/app --auto --squash", log)
        write(self.t, "docs/a.md", "a v3\n")
        commit(self.t, "v3")
        self.template = sync_apps.Template(self.t)
        import shutil
        shutil.rmtree(self.dir / "work")
        res, _ = self.apply(gh=str(gh))
        self.assertEqual(res["pr_action"], "updated")
        self.assertEqual((self.dir / "gh.log").read_text().count("pr create"), 1)

    def test_auto_merge_can_be_left_out(self):
        gh = self.dir / "gh"
        gh.write_text(FAKE_GH)
        gh.chmod(gh.stat().st_mode | stat.S_IXUSR)
        os.environ.update(GH_LOG=str(self.dir / "gh2.log"), GH_OPEN=str(self.dir / "gh2.open"))
        res, _ = self.apply(gh=str(gh), auto_merge=False)
        self.assertEqual(res["auto_merge"], "not requested")
        self.assertNotIn("--auto", (self.dir / "gh2.log").read_text())

    def test_the_pull_request_body_lists_every_file_with_a_reason_and_the_range(self):
        plan = sync_apps.plan_app(self.template, self.app, "x")
        body = sync_apps.pr_body("o/template", plan, "0123456789abcdef")
        for f in plan["files"]:
            self.assertIn(f"- `{f['path']}`: {f['reason']}", body)
        self.assertIn("https://github.com/o/template/compare/0123456789abcdef...", body)
        self.assertIn("Left alone because the app changed them: `docs/c.md`", body)


class Selection(unittest.TestCase):
    def test_only_apps_made_from_the_template(self):
        entries = [{"id": "a", "kind": "app"}, {"id": "b", "kind": "app", "drift": False}, {"id": "c", "kind": "template"},
                   {"id": "d", "kind": "plugin", "drift": "plugin"}, {"id": "e", "kind": "app", "template_sync": False}]
        self.assertEqual([e["id"] for e in sync_apps.syncable(entries)], ["a"])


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

    def test_a_synced_path_the_mirror_does_not_call_shared_would_be_caught(self):  # negative control
        m = json.loads(json.dumps(self.m))
        m["shared"]["folders"] = ["tools/"]
        self.assertFalse(sync_apps.is_shared(m, "docs/platforms/web.md"))
        self.assertTrue(sync_apps.is_shared(self.m, "docs/platforms/web.md"))


if __name__ == "__main__":
    unittest.main()
