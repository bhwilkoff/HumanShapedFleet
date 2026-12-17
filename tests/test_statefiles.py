import datetime as dt
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import statefiles as sf  # noqa: E402

FX = ROOT / "tests" / "fixtures" / "state"


def fx(name):
    return (FX / name).read_text()


def read(files, **kw):
    return sf.read_app(files, "o/r", "abc123", **kw)


class Quotes(unittest.TestCase):
    def test_markdown_is_stripped_and_the_first_sentence_kept(self):
        q = sf.quotation("**1.46.0 IS IN REVIEW (iOS, macOS, tvOS)** with the new header, search asset and screenshots. Still open, nothing blocked.")
        self.assertEqual(q, "1.46.0 IS IN REVIEW (iOS, macOS, tvOS) with the new header, search asset and screenshots.")

    def test_an_item_id_is_not_a_sentence_end(self):
        self.assertEqual(sf.quotation("[~] C5. Test in Safari (Ben's browser), driving it from the terminal. Partly: see tick 28."),
                         "C5. Test in Safari (Ben's browser), driving it from the terminal.")

    def test_long_quotes_are_cut_at_a_word(self):
        q = sf.quotation("word " * 80)
        self.assertTrue(q.endswith("..."))
        self.assertLessEqual(len(q), 204)
        self.assertNotIn("wor...", q)

    def test_dates(self):
        self.assertEqual(sf.find_date("pulled 2026-07-03 from"), "2026-07-03")
        self.assertEqual(sf.find_date("on December 17, 2026."), "2026-12-17")
        self.assertIsNone(sf.find_date("no date here"))
        self.assertIsNone(sf.find_date("2026-13-45"))

    def test_verified_mark(self):
        self.assertEqual(sf.verified_date("Waiting on the store. Verified: 2026-12-10"), "2026-12-10")
        self.assertIsNone(sf.verified_date("Checked 2026-12-10"))
        today = dt.date(2026, 12, 17)
        self.assertTrue(sf.is_fresh("2026-12-10", today))
        self.assertTrue(sf.is_fresh("2026-12-03", today))
        self.assertFalse(sf.is_fresh("2026-12-02", today))
        self.assertFalse(sf.is_fresh(None, today))
        self.assertFalse(sf.is_fresh("2026-12-30", today))


class Apps(unittest.TestCase):
    def test_archive_watch_numbered_owner_items_and_a_table_backlog(self):
        r = read({"SCRATCHPAD.md": fx("archive-watch-scratchpad.md"), "AUTONOMOUS_PROGRESS.md": fx("archive-watch-progress.md")})
        owner = r["owner_items"]
        first = next(o for o in owner if o["text"].startswith("1.46.0 IS IN REVIEW"))
        self.assertTrue(first["text"].startswith("1.46.0 IS IN REVIEW (iOS, macOS, tvOS) with the new header"))
        self.assertIsNone(first["verified"])
        self.assertEqual(first["who"], "you")
        self.assertIn("SCRATCHPAD.md#L", first["source"]["url"])
        texts = [c["text"] for c in r["candidates"]]
        self.assertEqual(texts, ["D12 An open row the page must list"])
        self.assertTrue(any(o["text"] == "D13 A row only the owner can settle" for o in owner))

    def test_a_mark_the_legend_lacks_is_never_listed(self):
        r = read({"AUTONOMOUS_PROGRESS.md": fx("archive-watch-progress.md")})
        self.assertFalse(any("legend lacks" in c["text"] for c in r["candidates"] + r["owner_items"]))

    def test_ear_drama_checkbox_batches_and_a_label_section(self):
        r = read({"SCRATCHPAD.md": fx("ear-drama-scratchpad.md"), "BACKLOG-LOOP.md": fx("ear-drama-batches.md")})
        owner = [o["text"] for o in r["owner_items"]]
        self.assertTrue(owner[0].startswith("Play the listening apps locally (1.0.13; built, not yet played)"))
        self.assertFalse(any(t.startswith("(most valuable first") for t in owner))
        self.assertEqual(r["candidates"], [])
        batches = [f for f in r["found"] if f["role"] == "next"]
        self.assertEqual(batches[0]["open"], 0)

    def test_tidbits_next_up_paragraphs_and_next_version_is_not_next_work(self):
        r = read({"SCRATCHPAD.md": fx("tidbits-scratchpad.md")})
        self.assertEqual([c["text"] for c in r["candidates"]][0],
                         "macOS app — THE next major scope (Decision 042, pulled from the 5th-gen template 2026-07-03).")
        self.assertEqual(r["candidates"][0]["dated"], "2026-07-03")
        self.assertFalse(any("joker" in c["text"] for c in r["candidates"]))
        self.assertIn("owner section", r["missing"])

    def test_bsky_next_for_web_and_struck_or_resolved_questions(self):
        r = read({"SCRATCHPAD.md": fx("bsky-scratchpad.md")})
        self.assertTrue(r["candidates"][0]["text"].startswith("M17: Text Shot Builder"))
        self.assertEqual([q["text"] for q in r["questions"]], ["Which RSS feeds are allowed?"])

    def test_centmemo_resume_here(self):
        r = read({"AUTONOMOUS_PROGRESS.md": fx("centmemo-progress.md")})
        self.assertTrue(r["candidates"][0]["text"].startswith("D15b SettingUITests/testFindOnTheMapNearHere"))
        self.assertTrue(r["candidates"][0]["source"]["label"].endswith("Resume here"))

    def test_site_for_ben_is_an_owner_section(self):
        r = read({"BUILDER-LOOP.md": fx("site-for-ben.md")})
        self.assertTrue(r["owner_items"][0]["text"].startswith("Decided while you were away (C3)"))

    def test_closed_forms_are_skipped_and_fenced_headings_ignored(self):
        r = read({"BUILDER-LOOP.md": fx("site-backlog.md")})
        self.assertEqual([c["text"] for c in r["candidates"]],
                         ["C5. Test in Safari (Ben's browser), driving it from the terminal.",
                          "P4. A real iPhone and Android phone in a call (needs Ben or someone with a phone)."])
        self.assertFalse(any("fence" in c["text"] for c in r["candidates"]))
        self.assertEqual([f["section"] for f in r["found"]], ["Backlog"])

    def test_no_section_is_missing_never_an_item(self):
        r = read({"SCRATCHPAD.md": "# Title\n\nSome prose.\n"})
        self.assertEqual(r["candidates"], [])
        self.assertEqual(r["owner_items"], [])
        self.assertEqual(r["missing"], ["next-work section", "owner section", "Open questions"])

    def test_a_file_that_could_not_be_read_says_so(self):
        r = read({"SCRATCHPAD.md": None}, errors={"SCRATCHPAD.md": "the clone failed"})
        self.assertEqual(r["errors"], [{"file": "SCRATCHPAD.md", "message": "the clone failed"}])

    def test_a_verified_owner_item_carries_its_date(self):
        text = "## Waiting on you\n\n- Approve the store listing. Verified: 2026-12-15\n- Another thing.\n"
        r = read({"SCRATCHPAD.md": text})
        self.assertEqual([o["verified"] for o in r["owner_items"]], ["2026-12-15", None])

    def test_tick_lines(self):
        text = "- **Tick 7, December 17, 2026, 6:05 PM.** Found.\n### Tick 17 — 2026-07-19 — RELEASE\n"
        self.assertEqual(sf.tick_dates(text), ["2026-12-17", "2026-07-19"])


class Parity(unittest.TestCase):
    TABLE = """## Legend
- ✅ **Shipped** · 🚧 **In progress** · ⏳ **Planned (committed)** · 🔮 **Future (agreed, no date)** · 🚫 **Out of scope (with reason)**

| Feature | tvOS | iOS | Web | Notes |
|---|---|---|---|---|
| Profile interaction graph | ✅ | ⏳ | ✅ | x |
| Done thing | ✅ | ✅ | ✅ | |
| Built thing | 🚧 | ✅ | ✅ | |
| Unmarked thing | ✅ | 🧪 | ✅ | |
"""

    def test_planned_cells_are_listed_and_others_are_not(self):
        r = sf.parity_rows(self.TABLE)
        self.assertEqual(r["planned"], [{"feature": "Profile interaction graph", "platforms": ["iOS"], "line": 6}])
        self.assertEqual(r["under_way"], 1)

    def test_bsky_style_legend_line(self):
        text = "## Feature Parity Status\n\n✅ Complete on both | 🌐 Web only | 📱 iOS only | ⏳ Planned | ❌ Deferred\n\n| Feature | Web | iOS | Notes |\n|---|---|---|---|\n| Quotes | ⏳ | ✅ | |\n| Auth | ✅ | ✅ | |\n"
        r = sf.parity_rows(text, "Feature Parity Status")
        self.assertEqual([p["feature"] for p in r["planned"]], ["Quotes"])


if __name__ == "__main__":
    unittest.main()
