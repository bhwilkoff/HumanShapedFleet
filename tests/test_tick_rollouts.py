import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import tick_rollouts as t  # noqa: E402

BODY = """Text.
- [ ] Ear Drama ([pull request 6](https://github.com/bhwilkoff/Ear-Drama/pull/6))
- [ ] Tidbits Trivia https://github.com/bhwilkoff/Tidbits-Trivia/pull/5
- [ ] CentMemo: nothing needed, no link
- [x] Human Shaped
```
- [ ] Bsky Dreams https://github.com/bhwilkoff/Bsky-Dreams/pull/131
```
"""


class Tick(unittest.TestCase):
    def test_a_failed_lookup_is_recorded_and_ticks_nothing(self):  # negative control
        import ghrest
        old = ghrest.api
        def refuse(*a, **k):
            raise ghrest.GhError("GET repos/o/r/pulls/6: HTTP 403")
        ghrest.api = refuse
        try:
            t.FAILED.clear()
            self.assertIsNone(t.merged_lookup("o/r", 6))
            self.assertEqual(len(t.FAILED), 1)
        finally:
            ghrest.api = old
            t.FAILED.clear()

    def test_only_merged_linked_boxes_are_ticked(self):
        seen = {("bhwilkoff/Ear-Drama", 6): True, ("bhwilkoff/Tidbits-Trivia", 5): False}
        body, ticked = t.plan(BODY, lambda r, n: seen.get((r, n)))
        self.assertEqual(len(ticked), 1)
        self.assertIn("- [x] Ear Drama", body)
        self.assertIn("- [ ] Tidbits Trivia", body)
        self.assertIn("- [ ] CentMemo", body)  # no link, never ticked here
        self.assertIn("- [ ] Bsky Dreams", body)  # inside a code block, an example

    def test_could_not_check_ticks_nothing(self):
        body, ticked = t.plan(BODY, lambda r, n: None)
        self.assertEqual((body, ticked), (BODY.rstrip("\n") + "\n" if False else BODY, []))

    def test_only_the_box_changes(self):
        body, _ = t.plan(BODY, lambda r, n: True)
        a, b = BODY.split("\n"), body.split("\n")
        self.assertEqual(len(a), len(b))
        self.assertEqual([x for x, y in zip(a, b) if x != y].__len__(), 2)

    def test_all_done(self):
        self.assertFalse(t.all_done(BODY))
        self.assertTrue(t.all_done("- [x] A\n- [X] B\n"))
        self.assertFalse(t.all_done("no boxes"))


if __name__ == "__main__":
    unittest.main()
