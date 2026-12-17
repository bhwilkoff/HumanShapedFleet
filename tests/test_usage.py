import importlib.util, json, os, subprocess, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, "..", "tools", "local", name + ".py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
cap, pub = load("usage_capture"), load("usage_publish")

class Usage(unittest.TestCase):
    def test_reading_from_status_line(self):
        r = cap.reading({"rate_limits": {"seven_day": {"used_percentage": 41.26, "resets_at": 1798000000}}}, now=5)
        self.assertEqual(r, {"used_percentage": 41.3, "resets_at": 1798000000, "read_at": 5})
    def test_no_reading_when_absent_or_wrong(self):
        for bad in [{}, {"rate_limits": {}}, {"rate_limits": {"seven_day": {"used_percentage": "x", "resets_at": 1}}},
                    {"rate_limits": {"seven_day": {"used_percentage": 140, "resets_at": 1}}}]:
            self.assertIsNone(cap.reading(bad))
    def test_only_the_three_fields_are_kept(self):
        r = cap.reading({"rate_limits": {"seven_day": {"used_percentage": 5, "resets_at": 9, "tokens": 123}}, "cost": {"total_cost_usd": 4}, "session_id": "s"}, now=1)
        self.assertEqual(sorted(r), ["read_at", "resets_at", "used_percentage"])
    def test_stdin_passes_through_unchanged(self):
        raw = b'{"model":{"display_name":"X"},"odd":"\\u00e9"}'
        out = subprocess.run([sys.executable, os.path.join(HERE, "..", "tools", "local", "usage_capture.py")], input=raw, capture_output=True, env={**os.environ, "HOME": "/nonexistent-home-for-test"})
        self.assertEqual(out.stdout, raw)
        self.assertEqual(out.returncode, 0)
    def test_publish_only_on_a_point_or_a_new_week(self):
        last = {"used_percentage": 40.0, "resets_at": 9}
        self.assertFalse(pub.worth_publishing(last, {"used_percentage": 40.6, "resets_at": 9}))
        self.assertTrue(pub.worth_publishing(last, {"used_percentage": 41.0, "resets_at": 9}))
        self.assertTrue(pub.worth_publishing(last, {"used_percentage": 2.0, "resets_at": 10}))
        self.assertTrue(pub.worth_publishing(None, {"used_percentage": 2.0, "resets_at": 10}))
    def test_history_is_capped(self):
        h = [{"used_percentage": i, "resets_at": 1} for i in range(500)]
        self.assertEqual(len(pub.merged(h, {"used_percentage": 1, "resets_at": 2})), pub.KEEP)

if __name__ == "__main__":
    unittest.main()
