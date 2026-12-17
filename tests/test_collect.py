import json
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

    def test_no_secrets_in_manifest(self):
        text = (ROOT / "fleet.json").read_text().lower()
        for word in ("token", "secret", "password", "apikey", "api_key"):
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
