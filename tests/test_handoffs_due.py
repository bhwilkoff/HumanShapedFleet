import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import ghrest  # noqa: E402
import handoffs_due  # noqa: E402

SOURCE = "https://github.com/o/r/blob/abc1234/NOTES.md#L3"
DOC = {"for_you": [{"id": "one", "source": {"url": SOURCE}},
                   {"id": "two", "source": {"url": "https://github.com/o/r/pull/4"}}]}


class Due(unittest.TestCase):
    def test_unchanged_file_is_not_due(self):
        self.assertEqual(handoffs_due.due(DOC, None, lambda path: {"sha": "same"}), [])

    def test_changed_file_on_the_apps_branch_is_due(self):
        def api(path):
            return {"sha": "old" if path.endswith("?ref=abc1234") else "new"}
        self.assertEqual(handoffs_due.due(DOC, "site", api), [("one", "NOTES.md has changed")])

    def test_a_failed_read_is_not_current(self):
        def api(path):
            raise ghrest.GhError("GET x: Not Found")
        self.assertEqual(handoffs_due.due(DOC, None, api), [("one", "could not check: GET x: Not Found")])


if __name__ == "__main__":
    unittest.main()
