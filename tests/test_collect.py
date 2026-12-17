import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import collect  # noqa: E402


def write(root: Path, rel: str, text: str):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


class Drift(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name) / "template"
        self.a = Path(self.tmp.name) / "app"
        for n in ("alpha", "beta", "gamma"):
            write(self.t, f".claude/skills/{n}/SKILL.md", f"skill {n}")
        write(self.t, "tools/x.py", "x")
        write(self.t, "tools/y.py", "y")
        write(self.t, "docs/d.md", "d")
        write(self.t, ".github/workflows/ci.yml", "ci")
        write(self.t, "AGENTS.md", "rules")

    def tearDown(self):
        self.tmp.cleanup()

    def test_each_skill_state(self):
        write(self.a, ".claude/skills/alpha/SKILL.md", "skill alpha")
        write(self.a, ".claude/skills/beta/SKILL.md", "changed")
        write(self.a, ".claude/skills/extra/SKILL.md", "mine")
        r = collect.compare_trees(self.t, self.a)
        s = r["skills"]
        self.assertEqual(s["same"], 1)
        self.assertEqual(s["differs"], ["beta"])
        self.assertEqual(s["missing"], ["gamma"])
        self.assertEqual(s["only_in_app"], ["extra"])
        self.assertEqual(r["measure"], "1 of 3 skills current, 1 differ, 1 missing, 1 only here")

    def test_shared_files_and_agents(self):
        write(self.a, "tools/x.py", "x")
        write(self.a, "tools/y.py", "different")
        write(self.a, "tools/only_here.py", "z")
        write(self.a, ".github/workflows/ci.yml", "ci")
        r = collect.compare_trees(self.t, self.a)
        self.assertFalse(r["agents_md"])
        self.assertEqual(r["shared"]["tools"]["in_both"], 2)
        self.assertEqual(r["shared"]["tools"]["differs"], ["tools/y.py"])
        self.assertEqual(r["shared"]["workflows"]["same"], 1)
        self.assertEqual(r["shared"]["docs"]["in_both"], 0)
        write(self.a, "AGENTS.md", "anything")
        self.assertTrue(collect.compare_trees(self.t, self.a)["agents_md"])

    def test_negative_control_identical_tree_has_no_drift(self):
        for p in self.t.rglob("*"):
            if p.is_file():
                write(self.a, p.relative_to(self.t).as_posix(), p.read_text())
        r = collect.compare_trees(self.t, self.a)
        self.assertEqual(r["skills"]["differs"] + r["skills"]["missing"] + r["skills"]["only_in_app"], [])
        for part in r["shared"].values():
            self.assertEqual(part["differs_count"], 0)
        self.assertEqual(r["measure"], "3 of 3 skills current, 0 differ, 0 missing")

    def test_whitespace_only_change_is_the_same(self):
        for p in self.t.rglob("*"):
            if p.is_file():
                write(self.a, p.relative_to(self.t).as_posix(), p.read_text())
        (self.a / "tools/x.py").write_bytes(b"x   \r\n\r\n")
        (self.a / ".claude/skills/alpha/SKILL.md").write_bytes(b"skill alpha  \r\n")
        r = collect.compare_trees(self.t, self.a)
        self.assertEqual(r["skills"]["differs"], [])
        self.assertEqual(r["shared"]["tools"]["differs"], [])

    def test_a_real_change_still_differs_after_normalizing(self):
        for p in self.t.rglob("*"):
            if p.is_file():
                write(self.a, p.relative_to(self.t).as_posix(), p.read_text())
        (self.a / "tools/x.py").write_bytes(b"x   \r\n y\r\n")
        (self.a / ".claude/skills/beta/SKILL.md").write_bytes(b"skill  beta\r\n")
        r = collect.compare_trees(self.t, self.a)
        self.assertEqual(r["shared"]["tools"]["differs"], ["tools/x.py"])
        self.assertEqual(r["skills"]["differs"], ["beta"])

    def test_instruction_files_are_recorded(self):
        r = collect.compare_trees(self.t, self.a)
        self.assertEqual((r["agents_md"], r["claude_md"], r["claude_imports_agents"]), (False, False, False))
        write(self.a, "CLAUDE.md", "Project rules live here.")
        r = collect.compare_trees(self.t, self.a)
        self.assertEqual((r["agents_md"], r["claude_md"], r["claude_imports_agents"]), (False, True, False))
        write(self.a, "CLAUDE.md", "@AGENTS.md\n")
        write(self.a, "AGENTS.md", "rules")
        r = collect.compare_trees(self.t, self.a)
        self.assertEqual((r["agents_md"], r["claude_md"], r["claude_imports_agents"]), (True, True, True))

    def test_plugin_layout(self):
        write(self.a, "plugins/one/skills/alpha/SKILL.md", "skill alpha")
        write(self.a, "plugins/two/skills/beta/SKILL.md", "skill beta")
        r = collect.compare_trees(self.t, self.a, "plugin")
        self.assertEqual(r["skills"]["same"], 2)
        self.assertEqual(r["skills"]["missing"], ["gamma"])
        self.assertIn("2 of 2 packaged skills match", r["measure"])


class OutsideSkills(unittest.TestCase):
    """Skills other people wrote are counted apart from the owner's own."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name) / "template"
        self.a = Path(self.tmp.name) / "app"
        for n in ("mine", "mine2", "theirs", "theirs2"):
            write(self.t, f".claude/skills/{n}/SKILL.md", f"skill {n}")
        write(self.t, ".claude/skills/OUTSIDE-SKILLS.json",
              json.dumps({"sources": {"s": {"skills": {"theirs": {}, "theirs2": {}}}}}))

    def tearDown(self):
        self.tmp.cleanup()

    def test_counted_separately(self):
        write(self.a, ".claude/skills/mine/SKILL.md", "skill mine")
        write(self.a, ".claude/skills/theirs/SKILL.md", "old version")
        write(self.a, ".claude/skills/extra/SKILL.md", "app only")
        s = collect.compare_trees(self.t, self.a)["skills"]
        self.assertEqual((s["same"], s["differs"], s["missing"], s["template_total"]), (1, [], ["mine2"], 2))
        self.assertEqual(s["outside"], {"total": 2, "same": 0, "differs": ["theirs"], "missing": ["theirs2"]})
        self.assertEqual(s["only_in_app"], ["extra"])
        self.assertEqual(collect.compare_trees(self.t, self.a)["measure"],
                         "1 of 2 of the owner's skills current, 0 differ, 1 missing; 0 of 2 outside skills current, 1 differ, 1 missing, 1 only here")

    def test_outside_skills_in_an_app_are_not_only_here(self):
        for n in ("mine", "mine2", "theirs", "theirs2"):
            write(self.a, f".claude/skills/{n}/SKILL.md", f"skill {n}")
        r = collect.compare_trees(self.t, self.a)
        self.assertEqual(r["skills"]["only_in_app"], [])
        self.assertIn("2 of 2 outside skills current, 0 differ, 0 missing", r["measure"])

    def test_plugin_holds_all_the_owners_skills(self):
        write(self.a, "plugins/one/skills/mine/SKILL.md", "skill mine")
        write(self.a, "plugins/one/skills/mine2/SKILL.md", "skill mine2")
        m = collect.compare_trees(self.t, self.a, "plugin")["measure"]
        self.assertIn("holds all 2 of the owner's skills", m)
        self.assertIn("the 2 others in the template are outside authors' skills kept as reviewed copies", m)
        self.assertNotIn("missing", m)

    def test_plugin_missing_one_is_said(self):
        write(self.a, "plugins/one/skills/mine/SKILL.md", "skill mine")
        m = collect.compare_trees(self.t, self.a, "plugin")["measure"]
        self.assertIn("holds 1 of the owner's 2 skills, 1 not packaged", m)


def git(root: Path, *args: str, date: str | None = None):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    if date:
        env["GIT_COMMITTER_DATE"] = env["GIT_AUTHOR_DATE"] = date + "T12:00:00+00:00"
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, env=env)


def commit_skill(root: Path, name: str, text: str, date: str):
    if not (root / ".git").exists():
        root.mkdir(parents=True, exist_ok=True)
        git(root, "init", "-q", "-b", "main")
    write(root, f".claude/skills/{name}/SKILL.md", text)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", f"{name} {date}", date=date)


class Upstream(unittest.TestCase):
    """Which side moved on, from each repository's own history."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name) / "template"
        self.a = Path(self.tmp.name) / "app"
        for n in ("stale", "ahead", "both", "same"):
            commit_skill(self.t, n, f"{n} one", "2026-01-01")
            commit_skill(self.a, n, f"{n} one", "2026-01-02")
        commit_skill(self.t, "stale", "stale two", "2026-03-01")
        commit_skill(self.a, "ahead", "ahead two with the app's lesson", "2026-03-01")
        commit_skill(self.a, "both", "both, the app's edit", "2026-02-01")
        commit_skill(self.t, "both", "both, the template's edit", "2026-03-01")
        commit_skill(self.a, "mine", "---\nname: mine\ndescription: \"Use when a thing happens.\"\n---\nbody", "2026-04-01")

    def tearDown(self):
        self.tmp.cleanup()

    def up(self, **kw):
        return collect.compare_trees(self.t, self.a, history=True, **kw)["skills"]["upstream"]

    def names(self, rows):
        return [r["name"] for r in rows]

    def test_each_direction(self):
        u = self.up()
        self.assertTrue(u["history"])
        self.assertEqual(self.names(u["newer_in_template"]), ["stale"])
        self.assertEqual(self.names(u["newer_in_app"]), ["ahead"])
        self.assertEqual(self.names(u["changed_in_both"]), ["both"])
        self.assertEqual(u["unknown"], [])
        self.assertEqual(u["newer_in_app"][0]["app_date"], "2026-03-01")
        self.assertEqual(u["newer_in_app"][0]["template_date"], "2026-01-01")

    def test_stale_copy_is_not_newer_even_when_its_commit_is_later(self):
        commit_skill(self.t, "late", "late one", "2026-01-01")
        commit_skill(self.t, "late", "late two", "2026-02-01")
        commit_skill(self.a, "late", "late one", "2026-05-01")
        u = self.up()
        row = [r for r in u["newer_in_template"] if r["name"] == "late"][0]
        self.assertEqual((row["app_date"], row["template_date"]), ("2026-05-01", "2026-02-01"))
        self.assertNotIn("late", self.names(u["newer_in_app"]))

    def test_only_in_app_carries_its_description(self):
        u = self.up()
        self.assertEqual(u["only_in_app"], [{"name": "mine", "description": "Use when a thing happens.", "date": "2026-04-01"}])

    def test_not_ours_is_left_out(self):
        self.assertEqual(self.up(not_ours={"mine"})["only_in_app"], [])

    def test_without_history_everything_that_differs_is_unknown_and_says_so(self):
        s = collect.compare_trees(self.t, self.a, history=False)["skills"]["upstream"]
        self.assertFalse(s["history"])
        self.assertEqual(sorted(self.names(s["unknown"])), ["ahead", "both", "stale"])
        self.assertEqual(s["newer_in_app"], [])

    def test_shallow_clone_is_unknown_not_guessed(self):
        shallow = Path(self.tmp.name) / "shallow"
        subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{self.a}", str(shallow)], check=True, capture_output=True)
        s = collect.compare_trees(self.t, shallow, history=True)["skills"]["upstream"]
        self.assertFalse(s["history"])
        self.assertEqual(s["newer_in_app"], [])

    def test_negative_control_identical_skills_raise_nothing(self):
        t2, a2 = Path(self.tmp.name) / "t2", Path(self.tmp.name) / "a2"
        for r in (t2, a2):
            commit_skill(r, "x", "x", "2026-01-01")
        u = collect.compare_trees(t2, a2, history=True)["skills"]["upstream"]
        self.assertEqual([u[k] for k in ("newer_in_app", "newer_in_template", "changed_in_both", "unknown", "only_in_app")], [[]] * 5)

    def test_plugin_has_no_upstream_section(self):
        self.assertNotIn("upstream", collect.compare_trees(self.t, self.a, "plugin")["skills"])

    def test_formerly_copied_outside_skills_are_not_only_here(self):
        write(self.t, ".claude/skills/OUTSIDE-SKILLS.json",
              json.dumps({"sources": {"s": {"formerly_copied": ["mine"]}}}))
        self.assertEqual(self.up()["only_in_app"], [])


class Version(unittest.TestCase):
    def test_parse(self):
        v = collect.parse_version("// c\nMARKETING_VERSION = 1.52.23\nCURRENT_PROJECT_VERSION = 2250\n")
        self.assertEqual((v["version"], v["build"]), ("1.52.23", "2250"))
        self.assertIsNone(collect.parse_version("nothing here")["version"])


class Isolation(unittest.TestCase):
    def test_one_failing_source_is_recorded_not_raised(self):
        errors = []
        self.assertIsNone(collect.isolated(errors, "a", "github", lambda: 1 / 0))
        self.assertEqual(collect.isolated(errors, "a", "release", lambda: 5), 5)
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["source"], "github")


class Manifest(unittest.TestCase):
    def setUp(self):
        self.m = json.loads((ROOT / "fleet.json").read_text())

    def test_valid(self):
        ids = set()
        for a in self.m["apps"]:
            for key in ("id", "name", "kind", "repository", "branch", "platforms"):
                self.assertIn(key, a, f"{a.get('id')} lacks {key}")
            self.assertIn(a["kind"], ("app", "template", "plugin"))
            self.assertRegex(a["repository"], r"^[\w.-]+/[\w.-]+$")
            self.assertRegex(a["id"], r"^[a-z0-9-]+$")
            self.assertNotIn(a["id"], ids)
            ids.add(a["id"])
            for url in (a.get("site"), a.get("pulse")):
                if url:
                    self.assertTrue(url.startswith("https://"))
            self.assertIsInstance(a["platforms"], list)
            if a["platforms"]:
                self.assertTrue(a.get("platforms_basis"), f"{a['id']} must say how its platforms were found")
        self.assertRegex(self.m["template"], r"^[\w.-]+/[\w.-]+$")
        for a in self.m["apps"]:
            if a.get("skills_not_ours"):
                self.assertTrue(a.get("skills_not_ours_basis"), f"{a['id']} must say why those skills are not the owner's")

    def test_no_secrets_in_manifest(self):
        text = (ROOT / "fleet.json").read_text().lower()
        for word in ("token", "secret", "password", "apikey", "api_key"):
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
