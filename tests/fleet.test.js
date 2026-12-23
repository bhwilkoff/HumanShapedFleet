const test = require("node:test");
const assert = require("node:assert");
const f = require("./kit.js").fleet();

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
test("the copied prompt is the same bytes whatever was collected, and across apps but for the name", () => {
  const quiet = app({ name: "A" });
  const busy = app({ name: "A", repository: "o/other", branch: "site", workflows: { failing: [{ name: "Social post", date: now.toISOString(), url: "w" }] },
    next: { candidates: [state("Do X")], owner_items: [owner("Approve it", null)], read: ["OTHER.md"] },
    handoff: { checked_on: "2026-12-18", next: { title: "Fix the join page", why: "People cannot find it.", source: { label: "Audit", url: "https://x/y" } } } });
  assert.strictEqual(f.promptFor(busy), f.promptFor(quiet));
  assert.strictEqual(f.promptFor(app({ name: "Ear Drama" })), f.promptFor(quiet).replace("Work on A.", "Work on Ear Drama."));
});
test("the prompt reads nothing of the app but its name, and takes nothing else", () => {
  const only = new Proxy({ name: "A" }, { get: (t, k) => { assert.strictEqual(k, "name", `the prompt read ${String(k)}`); return t[k]; } });
  f.promptFor(only);
  assert.strictEqual(f.promptFor.length, 1);
  assert.strictEqual(f.promptFor({ name: "A" }, { first: state("Do X"), others: [] }, { today: "2026-12-17" }), f.promptFor({ name: "A" }));
});
test("the prompt sends a session to the live repository, with or without a brief", () => {
  const p = f.promptFor({ name: "A" });
  assert.match(p, /^Work on A\.\nStart from this session's brief/);
  assert.match(p, /no brief, run git fetch, then read AGENTS\.md/);
  assert.doesNotMatch(p, /https?:|\d/);
});
test("every Copy prompt button copies that one text", () => {
  const js = require("node:fs").readFileSync(require("node:path").join(require("./kit.js").page, "fleet.js"), "utf8");
  assert.deepStrictEqual(js.match(/clipboard\.writeText\([^)]*\)/g), ["clipboard.writeText(text)"]);
  // One writer; the prompt button gives it the fixed prompt, and the only other one gives it a kit command.
  assert.deepStrictEqual(js.match(/copyText\("[^"]*", \(\) => [^,]*, /g), ['copyText("Copy prompt", () => promptFor(app), ', 'copyText("Copy", () => s.command, ']);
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

/* ---------------------------------------------------------------- public pages, releases, rollouts */

const page = (kind, over = {}) => ({ kind, label: kind, url: `https://example.org/${kind}`, status: "ok", http: 200, planned_in: null, updated: null, updated_on: null, emails: [], names_support_address: null, anchor_found: null, ...over });
const surf = (over = {}) => ({ checked_on: "2026-12-17", support_address: "support@example.org", pages: [page("support"), page("privacy")], addresses: [], deletion: { required: false, in_app: false, page: null }, pull_requests: [], store: null, ...over });
const withSurf = (s, over = {}) => app({ surfaces: s, ...over });
const strand = (a, d) => f.surfaceFacts(a, d || data([a]), now).strand.map((x) => x.text);
const quiet = (a, d) => f.surfaceFacts(a, d || data([a]), now).quiet;

test("a listed page that returns 404 reaches Needs you", () => {
  const a = withSurf(surf({ pages: [page("support", { status: "not_found" }), page("privacy")] }));
  assert.deepStrictEqual(strand(a), ["The support page at example.org/support returns 404."]);
  const n = f.needsYou(data([a]), now);
  assert.strictEqual(n.rows[0].items[0].kind, "surface");
});
test("could not check is never missing (negative control)", () => {
  const a = withSurf(surf({ pages: [page("support", { status: "could_not_check" })], store: { status: "ok", support_url: "https://example.org/s", support_status: "could_not_check" } }));
  assert.deepStrictEqual(strand(a), []);
  assert.deepStrictEqual(f.needsYou(data([a]), now).rows, []);
});
test("a 404 on a page that an open pull request adds is quiet; once the pull request is gone it is not", () => {
  const ref = { repository: "o/a", number: 6 };
  const a = withSurf(surf({ pull_requests: [ref], pages: [page("support", { status: "not_found", planned_in: ref })] }));
  const open = data([a], { pull_requests: [{ app: "a", repository: "o/a", number: 6, tier: "owner", held: false, title: "Pages", checks: "passing", created_at: daysAgo(1) }] });
  assert.deepStrictEqual(strand(a, open), []);
  assert.strictEqual(strand(a, data([a])).length, 1);
});
test("a dead App Store support link strands; one that resolves but is not the support page is quiet", () => {
  const dead = withSurf(surf({ store: { status: "ok", support_url: "https://example.org/credits/", support_status: "not_found", support_path: "/credits/" } }));
  assert.match(strand(dead)[0], /^The App Store support link, example\.org\/credits\/, returns 404\.$/);
  const odd = withSurf(surf({ store: { status: "ok", support_url: "https://example.org/credits/", support_status: "ok", points_at_support: false, support_path: "/credits/" } }));
  assert.deepStrictEqual(strand(odd), []);
  assert.deepStrictEqual(quiet(odd), ["The App Store support link goes to example.org/credits/, not the support page."]);
});
test("an address on a live page with no mail route strands; the same address not yet live is quiet", () => {
  const live = withSurf(surf({ addresses: [{ address: "support@example.org", domain: "example.org", mx: false, kinds: ["privacy"], live: true }] }));
  assert.match(strand(live)[0], /^A live page shows support@example\.org, and example\.org has no mail route\.$/);
  const planned = withSurf(surf({ addresses: [{ address: "support@example.org", domain: "example.org", mx: false, kinds: [], live: false }] }));
  assert.deepStrictEqual(strand(planned), []);
  assert.deepStrictEqual(quiet(planned), ["support@example.org is the support address and has no mail route yet."]);
  const unknown = withSurf(surf({ addresses: [{ address: "support@example.org", domain: "example.org", mx: null, kinds: ["privacy"], live: true }] }));
  assert.deepStrictEqual(strand(unknown), []);
});
test("deletion: no route strands, in the app only is quiet, not needed is silent", () => {
  assert.deepStrictEqual(strand(withSurf(surf({ deletion: { required: true, in_app: false, page: null } }))), ["Account deletion has no route, in the app or on a page."]);
  const inApp = withSurf(surf({ deletion: { required: true, in_app: true, page: null } }));
  assert.deepStrictEqual(strand(inApp), []);
  assert.strictEqual(quiet(inApp).length, 1);
  const none = withSurf(surf({ deletion: { required: false, in_app: false, page: null } }));
  assert.deepStrictEqual([strand(none), quiet(none)], [[], []]);
  const hollow = withSurf(surf({ pages: [page("delete_account")], deletion: { required: true, in_app: true, page: "delete_account", names_deletion: false } }));
  assert.match(strand(hollow)[0], /does not mention deleting an account/);
});
test("old pages and disagreeing addresses are quiet lines, and one line per app", () => {
  const a = withSurf(surf({ pages: [page("privacy", { updated: "March 2025", updated_on: "2025-03-01" }), page("support")],
    addresses: [{ address: "a@example.com", domain: "example.com", mx: true, kinds: ["support"], live: true }, { address: "b@example.com", domain: "example.com", mx: true, kinds: ["privacy"], live: true }] }));
  assert.deepStrictEqual(strand(a), []);
  assert.strictEqual(quiet(a).length, 2);
  const rows = f.attention(data([a]), now).filter((i) => i.rule === "public-surfaces");
  assert.strictEqual(rows.length, 1);
  assert.match(rows[0].message, /^The privacy page says it was updated March 2025\. 1 more thing on its page\.$/);
  assert.strictEqual(f.needsYou(data([a]), now).rows.length, 0);
});
test("a personal address is a quiet line that never names it", () => {
  const p = withSurf(surf({ addresses: [{ address: null, personal: "other_domain", domain: null, count: 1, mx: true, kinds: ["privacy", "support"], live: true }] }));
  assert.deepStrictEqual(quiet(p), ["Its pages show a personal address, and not support@example.org."]);
  assert.deepStrictEqual(strand(withSurf(surf({ addresses: [{ address: null, personal: "other_domain", domain: null, count: 1, mx: false, kinds: ["support"], live: true }] }))), []);
});
test("a page dated within the year is silent, and quiet lines wait while a pages pull request is open", () => {
  const fresh = withSurf(surf({ pages: [page("privacy", { updated: "March 2026", updated_on: "2026-03-01" })] }));
  assert.deepStrictEqual(quiet(fresh), []);
  const ref = { repository: "o/a", number: 6 };
  const old = withSurf(surf({ pull_requests: [ref], pages: [page("privacy", { updated: "March 2024", updated_on: "2024-03-01" })] }));
  const open = data([old], { pull_requests: [{ app: "a", repository: "o/a", number: 6, tier: "owner", held: false, title: "Pages", checks: "passing", created_at: daysAgo(1) }] });
  assert.deepStrictEqual(quiet(old, open), []);
  assert.strictEqual(quiet(old).length, 1);
});
test("released, not yet announced: one quiet line per app, never in Needs you", () => {
  const a = app({ promotion: { announced: [], declined: [], owner_slots_open: 3, unannounced: [{ version: "1.2.9", date: "2026-12-07", platforms: ["iPhone", "Mac"] }, { version: "1.2.8", date: null, platforms: ["Apple TV"] }] } });
  const rows = f.attention(data([a]), now).filter((i) => i.rule === "release-unannounced");
  assert.strictEqual(rows.length, 1);
  assert.strictEqual(rows[0].message, "1.2.9 is live on iPhone and Mac and not yet announced.");
  assert.deepStrictEqual(f.needsYou(data([a]), now).rows, []);
  const done = app({ promotion: { announced: ["1.2.9"], declined: [], owner_slots_open: 0, unannounced: [] } });
  assert.deepStrictEqual(f.attention(data([done]), now).filter((i) => i.rule === "release-unannounced"), []);
  assert.deepStrictEqual(f.attention(data([app()]), now).filter((i) => i.rule === "release-unannounced"), []);
});
test("rollouts behind: only open rollouts with this app's box unticked", () => {
  const r = (state, done, n = 1) => ({ number: n, state, items: [{ app: "a", done }, { app: "b", done: false }] });
  const d = data([app()], { rollouts: [r("open", false, 1), r("open", true, 2), r("closed", false, 3)] });
  assert.deepStrictEqual(f.rolloutsBehind(app(), d).map((x) => x.number), [1]);
});
