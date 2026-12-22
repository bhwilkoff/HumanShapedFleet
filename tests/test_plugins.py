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
        self.assertEqual(got["extraKnownMarketplaces"], {})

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
        self.apps = {a["id"]: a for a in self.manifest["apps"]}

    def test_every_app_and_the_template_has_a_list_of_managed_plugins(self):
        known = plugins.managed(self.manifest["plugins"])
        for app in self.apps.values():
            if app["kind"] in ("app", "template"):
                self.assertTrue(app.get("plugins"), app["id"])
                self.assertEqual(set(app["plugins"]) - known, set(), app["id"])

    def test_web_only_apps_load_no_apple_or_tv_skills(self):
        for app in self.apps.values():
            if app["platforms"] == ["web"]:
                extra = [n for n in app["plugins"] if n.endswith("@swift-ios-skills") or n.startswith("app-tv@")]
                self.assertEqual(extra, [], app["id"])


if __name__ == "__main__":
    unittest.main()
