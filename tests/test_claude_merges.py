"""Claude merges every pull request: no page, policy, or hand-off may tell the owner to."""
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import _kit  # noqa: E402

KIT = _kit.kit()
FILES = ["MERGE-POLICY.md", "REVIEWER.md", "SYSTEM.md", "README.md", "DESIGN.md",
         *[str(KIT / p) for p in ("page/fleet.js", "page/index.html", "tools/tiers.py", "tools/digest.py")], *[f"handoffs/{p.name}" for p in sorted((ROOT / "handoffs").glob("*.json"))]]
TELLS_THE_OWNER = re.compile(
    r"owner merges|(then|either|and|or) merge it\b|merge it as it is|your own words and merge|"
    r"owner merges or closes|merging Ear Drama", re.I)


class ClaudeMerges(unittest.TestCase):
    def test_nothing_tells_the_owner_to_merge(self):
        hits = [f"{f}: {m.group(0)}" for f in FILES for m in TELLS_THE_OWNER.finditer((ROOT / f).read_text())]
        hits += [f"{f}: Yours" for f in FILES if re.search(r"\bYours\b", (ROOT / f).read_text())]
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
