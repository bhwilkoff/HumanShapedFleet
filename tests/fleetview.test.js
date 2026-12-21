const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const f = require("../fleet.js");

const std = (state, label = "", extra = {}) => ({ state, label, detail: "A sentence.", link: null, who: null, ...extra });
const row = (states) => Object.fromEntries(f.STANDARDS.map((c, i) => [c.key, std(states[i] || "met")]));
const item = (id, kind, minutes, over = {}) => ({ id, kind, title: `Title ${id}`, why: `Why ${id}.`, step: `Step ${id}.`, minutes, blocks: null, optional: false,
  waiting_on: null, series: null, choices: null, link: { label: `Open ${id}`, url: `https://example.com/${id}` }, source: { label: "Notes", url: "https://example.com/notes" }, ...over });
const app = (id, over = {}) => ({ id, name: id.toUpperCase(), kind: "app", repository: `o/${id}`, branch: "main", active: true, ...over });
const handoff = (items, over = {}) => ({ checked_on: "2026-12-18", stale: false, next: null, for_you: items, waiting_on_others: [], ...over });

test("the columns are section 0's, in its order", () => {
  assert.deepStrictEqual(f.STANDARDS.map((c) => c.name), ["In the stores", "Checks", "Health", "Template", "Public pages", "One address", "Announced", "Your words"]);
});

test("the footer counts apps that meet a standard out of the apps it applies to; tooling rows never count", () => {
  const data = { apps: [
    app("a", { standards: row(["met", "met", "unknown"]) }),
    app("b", { standards: row(["na", "agent", "met"]) }),
    app("c", { standards: row(["you", "met", "waiting"]) }),
    app("t", { kind: "template", standards: row(["na", "agent"]) }),
  ] };
  const c = f.standardCounts(data);
  assert.deepStrictEqual(c.stores, { met: 1, of: 2 });
  assert.deepStrictEqual(c.checks, { met: 2, of: 3 });
  assert.deepStrictEqual(c.health, { met: 1, of: 3 });
  const rows = f.gridRows(data);
  assert.deepStrictEqual([rows.apps.map((a) => a.id), rows.tooling.map((a) => a.id)], [["a", "b", "c"], ["t"]]);
});

test("an app collected before standards existed reads as not collected, never as met (negative control)", () => {
  assert.strictEqual(f.standardOf(app("a"), "stores").state, "unknown");
  assert.deepStrictEqual(f.standardCounts({ apps: [app("a")] }).stores, { met: 0, of: 1 });
});

test("cards: what blocks other work first, then the shortest; optional ones are kept apart", () => {
  const data = { apps: [
    app("a", { handoff: handoff([item("long", "do", 60), item("short", "decide", 2), item("maybe", "decide", 2, { optional: true })]) }),
    app("b", { handoff: handoff([item("blocker", "write", 30, { blocks: "The release." }), item("mid", "review", 10)]) }),
  ] };
  const fy = f.forYouCards(data);
  assert.deepStrictEqual(fy.cards.map((c) => c.id), ["blocker", "short", "mid", "long"]);
  assert.deepStrictEqual(fy.optional.map((c) => c.id), ["maybe"]);
  assert.deepStrictEqual(f.groupCards(fy.cards).map((g) => [g.name, g.cards.map((c) => c.id)]),
    [["Decide", ["short"]], ["Review", ["mid"]], ["Do by hand", ["long"]], ["Write", ["blocker"]]]);
  assert.strictEqual(f.fleetSummary(data).forYou, 4);
});

test("only groups that hold something are shown", () => {
  const fy = f.forYouCards({ apps: [app("a", { handoff: handoff([item("x", "write", 5)]) })] });
  assert.deepStrictEqual(f.groupCards(fy.cards).map((g) => g.name), ["Write"]);
});

test("items that share a series are one card, worded by the series file, with the time summed", () => {
  const words = (id, m, over) => item(id, "write", m, { series: "own-words", ...over });
  const data = { handoff_series: { "own-words": { kind: "write", title: "Write each app's words", why: "Shared why.", step: "Shared step." } },
    apps: [app("a", { handoff: handoff([words("a-words", 30, { blocks: "A's announcement." })]) }),
      app("b", { handoff: handoff([words("b-words", 60), item("b-other", "do", 5)]) }),
      app("c", { handoff: handoff([words("c-words", 60)]) })] };
  const fy = f.forYouCards(data);
  assert.strictEqual(fy.cards.length, 2);
  const card = fy.cards.find((c) => c.series === "own-words");
  assert.deepStrictEqual([card.many, card.title, card.why, card.step, card.minutes], [true, "Write each app's words", "Shared why.", "Shared step.", 150]);
  assert.deepStrictEqual(card.rows.map((r) => [r.name, r.item.link.label, r.item.blocks]), [["A", "Open a-words", "A's announcement."], ["B", "Open b-words", null], ["C", "Open c-words", null]]);
  assert.strictEqual(f.timeWords(card.minutes), "about 2.5 hours");
});

test("a series with no entry in the file falls back to its first item; a series of one is a normal card", () => {
  const data = { handoff_series: {}, apps: [
    app("a", { handoff: handoff([item("a1", "decide", 5, { series: "announce" }), item("solo", "review", 2, { series: "maker-line" })]) }),
    app("b", { handoff: handoff([item("b1", "decide", 5, { series: "announce" })]) })] };
  const fy = f.forYouCards(data);
  const many = fy.cards.find((c) => c.series === "announce");
  assert.deepStrictEqual([many.many, many.title, many.why, many.step], [true, "Title a1", "Why a1.", "Step a1."]);
  const solo = fy.cards.find((c) => c.id === "solo");
  assert.deepStrictEqual([solo.many, solo.title, solo.step], [false, "Title solo", "Step solo."]);
});

test("a one-item series keeps its own words even when the file has an entry (negative control)", () => {
  const data = { handoff_series: { "own-words": { title: "Shared", why: "Shared.", step: "Shared." } }, apps: [app("a", { handoff: handoff([item("a1", "write", 30, { series: "own-words" })]) })] };
  assert.strictEqual(f.forYouCards(data).cards[0].title, "Title a1");
});

test("choices stay with a single card", () => {
  const choices = [{ label: "Leave it", note: null, recommended: true }, { label: "Change it", note: "more work", recommended: false }];
  const fy = f.forYouCards({ apps: [app("a", { handoff: handoff([item("d", "decide", 5, { choices, step: null })]) })] });
  assert.deepStrictEqual([fy.cards[0].choices, fy.cards[0].step], [choices, null]);
});

test("waiting on others is listed oldest first, with the app's name; a stale file is marked and still shown", () => {
  const data = { apps: [
    app("a", { handoff: handoff([item("x", "do", 5)], { stale: true, checked_on: "2026-11-20", waiting_on_others: [{ title: "Later", who: "Google", since: "2026-12-18" }] }) }),
    app("b", { handoff: handoff([], { waiting_on_others: [{ title: "Earlier", who: "Apple", since: "2026-10-03" }] }) }), app("c")] };
  const fy = f.forYouCards(data);
  assert.deepStrictEqual(fy.waiting.map((w) => [w.who, w.name]), [["Apple", "B"], ["Google", "A"]]);
  assert.deepStrictEqual([fy.files, fy.staleFiles, fy.checked], [2, 1, { oldest: "2026-11-20", newest: "2026-12-18" }]);
  assert.strictEqual(fy.cards[0].rows[0].stale, true);
});

test("no hand-off files at all is told apart from nothing waiting", () => {
  assert.deepStrictEqual([f.forYouCards({ apps: [app("a")] }).files, f.forYouCards({ apps: [app("a", { handoff: handoff([]) })] }).files], [0, 1]);
  assert.strictEqual(f.forYouCards({ apps: [app("a")] }).checked, null);
});

test("rough times", () => {
  assert.deepStrictEqual([2, 10, 60, 90, 120].map(f.timeWords), ["about 2 minutes", "about 10 minutes", "about an hour", "about 1.5 hours", "about 2 hours"]);
});

test("the summary counts apps, met cells out of cells that apply, and cards", () => {
  const data = { collected_at: "2026-12-21T21:39:00Z", apps: [app("a", { standards: row(["na", "agent"]), handoff: handoff([item("x", "do", 5)]) }), app("t", { kind: "plugin", standards: row([]) })] };
  assert.deepStrictEqual(f.fleetSummary(data), { apps: 1, met: 6, of: 7, forYou: 1, collected: "2026-12-21T21:39:00Z" });
});

test("the next-step prompt carries the title, the why, and the source, and nothing else from the file", () => {
  const a = app("ear", { name: "Ear Drama", repository: "o/Ear", handoff: handoff([], { next: { title: "Fix the join page", why: "People cannot find it.", source: { label: "Audit, part 2", url: "https://github.com/o/Ear/blob/main/AUDIT.md" } } }) });
  assert.strictEqual(f.handoffPrompt(a, { fleet_repository: "o/fleet" }), [
    "Work on Ear Drama (o/Ear, branch main).",
    "The fleet page lists this as next:",
    "Fix the join page",
    "Why: People cannot find it.",
    "Source: Audit, part 2, https://github.com/o/Ear/blob/main/AUDIT.md",
    "Read AGENTS.md (or CLAUDE.md where there is none) and SCRATCHPAD.md first.",
    "Check first that this is still true. Do this one item, verify it the way the",
    "app's docs say, and record it in SCRATCHPAD.md.",
    "If this leaves something only the owner can do, write it for a person in handoffs/ear.json",
    "in o/fleet, in the shape its DESIGN.md gives, and set a new next step there.",
  ].join("\n"));
  assert.strictEqual(f.handoffPrompt(app("x"), {}), null);
});

test("a grid cell's prompt quotes the cell's sentence and its link", () => {
  const p = f.standardPrompt(app("a", { name: "A" }), "Checks", std("agent", "1 failing", { detail: "The Social post check failed on December 18.", link: "https://github.com/o/a/actions/runs/1" }));
  assert.match(p, /^Work on A \(o\/a, branch main\)\.\nThe fleet page shows this under "Checks":\nThe Social post check failed on December 18\.\nhttps:\/\/github\.com\/o\/a\/actions\/runs\/1\nRead AGENTS\.md/);
});

test("words the owner asked never to see are in no sentence the page can show", () => {
  const strip = (src) => src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
  const js = strip(fs.readFileSync(path.join(__dirname, "..", "fleet.js"), "utf8"));
  const shown = [...js.matchAll(/text: (["`])((?:(?!\1).)*)\1/g)].map((m) => m[2])
    .concat([...js.matchAll(/h\("(?:h[1-4]|p|summary|li|span|strong)", \{[^}]*\}, (["`])((?:(?!\1).)*)\1/g)].map((m) => m[2]));
  assert.ok(shown.length > 100);
  const bad = shown.filter((s) => /\b(drift(ed)?|tiers?|surfaces|hand-?offs?)\b/i.test(s.replace(/\$\{[^}]*\}/g, "")));
  assert.deepStrictEqual(bad, []);
  const py = fs.readFileSync(path.join(__dirname, "..", "tools", "standards.py"), "utf8").split("\n").filter((l) => /entry\(|na\(/.test(l) && /\b(drift|tier|surfaces|hand-?off)\b/i.test(l.replace(/\.get\("[^"]*"\)|app\["[^"]*"\]/g, "")));
  assert.deepStrictEqual(py, []);
});
