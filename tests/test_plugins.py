import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import collect  # noqa: E402
import plugins  # noqa: E402

CFG = {"repo": "o/skills", "marketplace": "mine", "plugins": ["method", "tv"],
       "apple_repo": "a/apple", "apple_marketplace": "apple", "apple_plugin": "all",
       "apple_bundles": ["swiftui"]}


class Change(unittest.TestCase):
    def test_off_list_plugins_are_turned_off_and_others_left_alone(self):
        now = {"enabledPlugins": {"method@mine": True, "tv@mine": True, "all@apple": True, "x@other": True},
               "extraKnownMarketplaces": {"mine": {}, "apple": {}}}
        got = plugins.change(now, ["method@mine", "swiftui@apple"], CFG)
        self.assertEqual(got["enabledPlugins"], {"all@apple": False, "swiftui@apple": True, "tv@mine": False})
        self.assertEqual(got["extraKnownMarketplaces"], {"mine": {"autoUpdate": True}})

    def test_a_web_app_with_no_settings_gets_no_apple_entries(self):
        got = plugins.change({}, ["method@mine"], CFG)
        self.assertEqual(got["enabledPlugins"], {"method@mine": True})
        self.assertEqual(list(got["extraKnownMarketplaces"]), ["mine"])

    def test_a_misspelled_plugin_is_an_error(self):
        with self.assertRaises(ValueError):
            plugins.change({}, ["metod@mine"], CFG)

    def test_the_card_expects_only_the_apps_own_plugins(self):
        settings = {"data": {"enabledPlugins": {"method@mine": True}}}
        self.assertEqual(collect.plugin_setup(settings, CFG, ["method@mine"])["not_enabled"], [])


class FleetLists(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((ROOT / "fleet.json").read_text())
        self.cfg = self.manifest["plugins"]
        self.entries = {e["id"]: e for e in plugins.entries(self.manifest)}

    def test_every_app_template_and_swift_tool_has_a_list(self):
        wanted = {a["id"] for a in self.manifest["apps"] if a["kind"] in ("app", "tool", "template")}
        self.assertEqual(set(self.entries), wanted)
        self.assertLessEqual({"garage-door", "acr-helper"}, wanted)

    def test_every_skill_an_app_uses_has_its_plugin(self):
        for i, e in self.entries.items():
            self.assertEqual(plugins.missing_plugins(e, self.cfg), [], i)

    # MEASURES (feature): every app, and this repository, turns on the fleet plugin and every skill plugin
    # IF RED (2): hold the merge; a cloud session, another computer, or a copy would work without the guards and skills
    # SEEN RED: fleet.json: `"fleet@universal-app-skills",` -> ``
    def test_every_app_turns_on_the_fleet_plugin_and_every_skill_plugin(self):
        own = {f"{n}@{self.cfg['marketplace']}" for n in self.cfg["plugins"]}
        self.assertIn(f"fleet@{self.cfg['marketplace']}", own)
        for i, e in self.entries.items():
            self.assertLessEqual(own, set(e["plugins"]), i)
        here = json.loads((ROOT / ".claude" / "settings.json").read_text())["enabledPlugins"]
        self.assertEqual({n for n, on in here.items() if on}, own)

    def test_dropping_a_used_skills_plugin_is_caught(self):
        e = dict(self.entries["archive-watch"])
        e["plugins"] = [p for p in e["plugins"] if not p.startswith("app-learning@")]
        self.assertEqual(plugins.missing_plugins(e, self.cfg), ["claude-connector-mcp"])

    def test_each_list_is_core_plus_what_is_used_and_nothing_else(self):
        for i, e in self.entries.items():
            used = {self.cfg["skill_home"][s] for s in e["uses"]}
            self.assertEqual(set(e["plugins"]), set(self.cfg["core"]) | used, i)
            self.assertLessEqual(set(e["plugins"]), plugins.managed(self.cfg), i)


if __name__ == "__main__":
    unittest.main()
