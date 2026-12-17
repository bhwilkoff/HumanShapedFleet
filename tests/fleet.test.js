const test = require("node:test");
const assert = require("node:assert");
const f = require("../fleet.js");

const now = new Date("2026-12-17T20:00:00Z");
const daysAgo = (n) => new Date(now - n * 86400000).toISOString();
const app = (over = {}) => ({ id: "a", name: "A", kind: "app", repository: "o/a", branch: "main", active: true,
  github: { last_commit: { date: daysAgo(1) } }, workflows: { failing: [] },
  work: { last_agent_work: daysAgo(3), weeks: [0, 0, 0, 0, 2].map((hours) => ({ hours })) },
  next: { candidates: [], owner_items: [], read: ["SCRATCHPAD.md"], found: [], ref: "abc" }, ...over });
const data = (apps, over = {}) => ({ apps, errors: [], pull_requests: [], weeks: [{ start: "2026-12-16T12:00:00Z", end: "2026-12-23T12:00:00Z" }], week_config: { time_zone: "America/Denver" }, ...over });
const state = (text, extra = {}) => ({ kind: "state", who: "agent", text, quoted: true, file: "SCRATCHPAD.md", section: "Next up", source: { label: "SCRATCHPAD.md, Next up", url: "https://x/y#L3" }, ...extra });
const owner = (text, verified) => ({ kind: "owner", who: "you", text, quoted: true, verified, file: "SCRATCHPAD.md", source: { label: "SCRATCHPAD.md, Waiting", url: "u" } });

test("a failing workflow beats a scratchpad item, and the first state item is the fallback", () => {
  const a = app({ workflows: { failing: [{ name: "Social post", date: now.toISOString(), url: "w" }] }, next: { candidates: [state("Do X")], owner_items: [] } });
  const n = f.nextFor(a, data([a]), now);
  assert.match(n.first.text, /^The Social post workflow failed at .* today\.$/);
  assert.strictEqual(n.others[0].text, "Do X");
  const b = app({ next: { candidates: [state("Do X")], owner_items: [] } });
  assert.strictEqual(f.nextFor(b, data([b]), now).first.text, "Do X");
});
test("a 'you' item never reaches Next", () => {
  const a = app({ next: { candidates: [], owner_items: [owner("Approve it", "2026-12-16")], read: ["S.md"], found: [] } });
  const n = f.nextFor(a, data([a]), now);
  assert.strictEqual(n.first, null);
  assert.match(n.none.text, /^No next-work section/);
});
test("Needs you shows only verified items: fresh mark, live pull request", () => {
  const a = app({ next: { candidates: [], owner_items: [owner("Fresh", "2026-12-10"), owner("Old mark", "2026-11-01"), owner("No mark", null)] } });
  const prs = [{ app: "a", app_name: "A", repository: "o/a", number: 3, title: "Change", tier: "owner", held: false, checks: "passing", created_at: daysAgo(2) }];
  const n = f.needsYou(data([a], { pull_requests: prs }), now);
  assert.deepStrictEqual(n.rows[0].items.map((i) => i.text), ["Change", "Fresh"]);
  assert.strictEqual(n.unverifiedCount, 2);
});
test("nothing verified is an empty list, never the unverified notes (negative control)", () => {
  const a = app({ next: { candidates: [], owner_items: [owner("No mark", null), owner("Stale", "2026-01-01")] } });
  const n = f.needsYou(data([a]), now);
  assert.deepStrictEqual(n.rows, []);
  assert.strictEqual(n.unverifiedCount, 2);
});
test("a stale Pulse is not a live fact", () => {
  const p = (stale) => app({ pulse_data: { stale, stores: [], needs: [{ tier: "decide", text: "Rejected" }], vitals: { live_clusters: 0 } } });
  assert.strictEqual(f.needsYou(data([p(false)]), now).rows.length, 1);
  assert.strictEqual(f.needsYou(data([p(true)]), now).rows.length, 0);
});
test("the prompt equals the template, character for character", () => {
  const a = app({ name: "A", repository: "o/a", branch: "main" });
  const next = { first: state("Do X"), others: [{ text: "Fail", source: { url: "u1" } }, { text: "Two", source: { url: "u2" } }] };
  assert.strictEqual(f.promptFor(a, next), [
    "Work on A (o/a, branch main).",
    'The fleet page lists this as next, from SCRATCHPAD.md, "Next up":',
    '"Do X"',
    "https://x/y#L3",
    "Also open in this app: Fail (u1); Two (u2).",
    "Read AGENTS.md (or CLAUDE.md where there is none) and SCRATCHPAD.md first.",
    "If this item is already done, correct SCRATCHPAD.md and take the next open item",
    "there. Do this one item, verify it the way the app's docs say, and record it",
    "in SCRATCHPAD.md.",
  ].join("\n"));
  assert.ok(!f.promptFor(a, { first: state("Do X"), others: [] }).includes("Also open"));
});
test("the nothing-known prompt, and the verify-first step for unverified notes", () => {
  const a = app({ next: { read: ["SCRATCHPAD.md"], candidates: [] } });
  assert.strictEqual(f.promptFor(a, { first: null, others: [] }), [
    "Work on A (o/a, branch main).",
    "The fleet page found no open next item in SCRATCHPAD.md.",
    "Read SCRATCHPAD.md, the parity file, and the open issues, then ask me which",
    "to do next as one multiple-choice question, recommendation first. Write my",
    'answer as the first item under "Next actions" in SCRATCHPAD.md\'s Current',
    "state, then do it.",
  ].join("\n"));
  const withStep = f.promptFor(a, { first: null, others: [] }, { unverified: [owner("x")], today: "2026-12-17" });
  assert.match(withStep.split("\n")[1], /^First, check each waiting-on-the-owner item in SCRATCHPAD\.md against reality/);
  assert.match(withStep, /Verified: 2026-12-17/);
});
test("the due order: days plus waiting, owner-only items change nothing", () => {
  const old = app({ id: "o", name: "Old", work: { last_agent_work: daysAgo(24), weeks: [] } });
  const mid = app({ id: "m", name: "Mid", work: { last_agent_work: daysAgo(10), weeks: [] }, workflows: { failing: [{ name: "x", date: now.toISOString() }] } });
  const owned = app({ id: "w", name: "Owned", work: { last_agent_work: daysAgo(10), weeks: [] }, next: { owner_items: [owner("a", "2026-12-16"), owner("b", null)], candidates: [] } });
  const o = f.dueOrder(data([mid, old, owned]), now).map((r) => [r.app.name, r.due.score]);
  assert.deepStrictEqual(o, [["Old", 24], ["Mid", 12], ["Owned", 10]]);
  const cap = app({ work: { last_agent_work: daysAgo(90), weeks: [] } });
  assert.strictEqual(f.dueScore(cap, now).score, 28);
});
test("a store rejection adds 7 days and an inactive app is left out", () => {
  const r = app({ pulse_data: { stale: false, stores: [{ store: "App Store", platform: "Apple TV", state: "REJECTED", class: "stop", version: "1.5" }], vitals: { live_clusters: 0 } } });
  assert.strictEqual(f.dueScore(r, now).waiting, 7);
  assert.strictEqual(f.nextFor(r, data([r]), now).first.text, "App Store rejected 1.5 for Apple TV.");
  assert.deepStrictEqual(f.dueOrder(data([app({ active: false })]), now), []);
});
test("usage shows only a reading that belongs to the current week", () => {
  const d = data([]);
  const end = Date.parse("2026-12-23T12:00:00Z") / 1000;
  const ok = { readings: [{ used_percentage: 19, resets_at: end, read_at: Date.parse("2026-12-17T22:00:00Z") / 1000 }] };
  assert.strictEqual(f.usageThisWeek(ok, d, now).percent, 19);
  const old = { readings: [{ used_percentage: 80, resets_at: end - 7 * 86400, read_at: end - 9 * 86400 }] };
  assert.strictEqual(f.usageThisWeek(old, d, now), null);
  assert.strictEqual(f.usageThisWeek({ readings: [] }, d, now), null);
});
test("accepted: hides only its items, a new one shows, a spent entry is listed, another rule hides nothing", () => {
  const shadow = (list) => app({ drift: { agents_md: true, claude_md: true, plugins: { takes: true, expected: 7, enabled: Array(7).fill("p"), not_enabled: [] }, skills: { differs: [], missing: [], template_total: 9, shadows: list } } });
  const acc = (over) => ({ app: "a", rule: "skill-shadows-plugin", items: ["x", "y"], reason: "r", since: "2026-12-17", ...over });
  const run = (list, accepted) => f.evaluate({ ...data([shadow(list)]), accepted }, now, f.THRESHOLDS);
  assert.deepStrictEqual(run(["x", "y"], [acc()]).shown, []);
  const beside = run(["x", "z"], [acc()]).shown;
  assert.strictEqual(beside.length, 1);
  assert.deepStrictEqual(beside[0].items, ["z"]);
  assert.strictEqual(run(["z"], [acc()]).spent.length, 1);
  assert.strictEqual(run(["x"], [acc({ rule: "other-rule" })]).shown.length, 1);
  assert.strictEqual(run(["x"], [acc({ items: undefined })]).shown.length, 0);
});
test("every rule is scoped; fleet and fact rules never reach Worth watching", () => {
  assert.ok(f.RULES.every((r) => ["product", "fleet", "fact"].includes(r.scope)));
  const a = app({ stores: { apple_app_id: "123456" } });
  assert.deepStrictEqual(f.evaluate(data([a]), now, f.THRESHOLDS).shown.filter((i) => i.scope === "product"), []);
});
test("reviews to consider are only 3 stars or fewer", () => {
  const a = app({ pulse_data: { reviews: { lowest: { rating: 4, store: "S", text: "t" } } } });
  assert.strictEqual(f.featuresFor(a).reviews.length, 0);
  a.pulse_data.reviews.lowest.rating = 2;
  assert.strictEqual(f.featuresFor(a).reviews.length, 1);
});
test("the stale line counts hours", () => {
  assert.strictEqual(f.staleness({ collected_at: new Date(now - 25 * 3600000).toISOString() }, now).stale, false);
  assert.strictEqual(f.staleness({ collected_at: new Date(now - 27 * 3600000).toISOString() }, now).stale, true);
});
