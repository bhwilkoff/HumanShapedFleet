const test = require("node:test");
const assert = require("node:assert");
const { attention, staleness, THRESHOLDS, versionTag, commitCount, storeLinks, upstreamSummary, storesLine, pulseLines, takesPlugins, syncLine, acceptedReport } = require("./kit.js").fleet();

const now = new Date("2026-12-17T12:00:00Z");
const daysAgo = (n) => new Date(now - n * 86400000).toISOString();
const base = (over = {}) => ({
  id: "a", name: "A", kind: "app", branch: "main", active: true,
  github: { last_commit: { date: daysAgo(1) } },
  workflows: { failing: [] },
  release: { tag: "v1.0", date: daysAgo(5) },
  drift: { agents_md: true, claude_md: true, skills: { differs: [], missing: [], template_total: 100 } },
  ...over,
});
const run = (app, errors = []) => attention({ apps: [app], errors }, now).map((i) => i.rule);

test("a healthy app raises nothing (negative control)", () => {
  assert.deepStrictEqual(run(base()), []);
});
test("a failing workflow is named", () => {
  const app = base({ workflows: { failing: [{ name: "Build" }] } });
  const items = attention({ apps: [app] }, now);
  assert.strictEqual(items[0].rule, "failing-workflow");
  assert.match(items[0].message, /Build/);
  assert.strictEqual(items[0].severity, "high");
});
test("a quiet branch is flagged only for an active app", () => {
  const quiet = { github: { last_commit: { date: daysAgo(45) } } };
  assert.deepStrictEqual(run(base(quiet)), ["quiet-branch"]);
  assert.deepStrictEqual(run(base({ ...quiet, active: false })), []);
  assert.deepStrictEqual(run(base({ ...quiet, kind: "template" })), []);
});
test("skills behind need more than the threshold", () => {
  const few = Array(THRESHOLDS.skillsBehind).fill("s");
  assert.deepStrictEqual(run(base({ drift: { agents_md: true, claude_md: true, skills: { differs: few, missing: [], template_total: 9 } } })), []);
  const many = Array(THRESHOLDS.skillsBehind + 1).fill("s");
  assert.deepStrictEqual(run(base({ drift: { agents_md: true, claude_md: true, skills: { differs: [], missing: many, template_total: 9 } } })), ["skills-behind"]);
});
test("outside skills are counted apart from the owner's", () => {
  const many = Array(THRESHOLDS.skillsBehind + 1).fill("s");
  const withOutside = (o) => base({ drift: { agents_md: true, claude_md: true, skills: { differs: [], missing: [], template_total: 9, outside: o } } });
  assert.deepStrictEqual(run(withOutside({ total: 90, differs: [], missing: [] })), []);
  assert.deepStrictEqual(run(withOutside({ total: 90, differs: many, missing: [] })), ["outside-skills-behind"]);
  assert.deepStrictEqual(run(base({ kind: "plugin", drift: { agents_md: true, claude_md: true, skills: { differs: [], missing: [], template_total: 9, outside: { total: 90, differs: many, missing: [] } } } })), []);
});
const dr = (agents_md, claude_md) => base({ drift: { agents_md, claude_md, skills: { differs: [], missing: [], template_total: 1 } } });
test("an app with only CLAUDE.md is a quiet watch item, not an alarm", () => {
  const items = attention({ apps: [dr(false, true)] }, now);
  assert.deepStrictEqual(items.map((i) => [i.rule, i.severity, i.message]), [["older-layout", "watch", "Uses the older CLAUDE.md layout."]]);
});
test("an app with neither file is a real decide item", () => {
  const items = attention({ apps: [dr(false, false)] }, now);
  assert.deepStrictEqual(items.map((i) => [i.rule, i.severity]), [["no-instructions", "decide"]]);
});
test("an app with AGENTS.md raises neither (negative control)", () => {
  assert.deepStrictEqual(run(dr(true, true)), []);
  assert.deepStrictEqual(run(dr(true, false)), []);
});
test("watch items sort after everything else", () => {
  const apps = [dr(false, true), base({ id: "b", name: "B", workflows: { failing: [{ name: "X" }] } })];
  assert.deepStrictEqual(attention({ apps }, now).map((i) => i.severity), ["high", "watch"]);
});
test("a version tag is shown as one; a data tag is not", () => {
  assert.ok(versionTag("v1.6.73-android") && versionTag("1.2.3") && versionTag("v2.0"));
  assert.ok(!versionTag("brand-assets") && !versionTag("radios-art-v3") && !versionTag(""));
});
test("commit counts at the cap read as more than 500", () => {
  assert.strictEqual(commitCount(500, true, "this month"), "more than 500 this month");
  assert.strictEqual(commitCount(70, false, "this month"), "70 this month");
});
test("store links come only from public identifiers", () => {
  const l = storeLinks({ apple_app_id: "6776697407", play_package: "com.archivewatch.app", apple_bundle_id: "app.x" });
  assert.deepStrictEqual(l.map((x) => x.href), ["https://apps.apple.com/app/id6776697407", "https://play.google.com/store/apps/details?id=com.archivewatch.app"]);
  assert.deepStrictEqual(storeLinks({ apple_bundle_id: "app.x" }), []);
  assert.deepStrictEqual(storeLinks({ apple_app_id: "x\"><script>" }), []);
});
test("a release far behind the commits is flagged; a data tag is not", () => {
  assert.deepStrictEqual(run(base({ release: { tag: "v1.0", date: daysAgo(200) } })), ["release-behind"]);
  assert.deepStrictEqual(run(base({ release: { tag: "brand-assets", date: daysAgo(200) } })), []);
});
test("a source that could not be read is flagged", () => {
  assert.deepStrictEqual(run(base(), [{ app: "a", source: "workflows", message: "x" }]), ["unreadable"]);
});
test("stale data is called stale after two days", () => {
  assert.strictEqual(staleness({ collected_at: daysAgo(1) }, now).stale, false);
  assert.strictEqual(staleness({ collected_at: daysAgo(3) }, now).stale, true);
  assert.strictEqual(staleness({}, now).stale, true);
});

const { pullSummary } = require("./kit.js").fleet();
const pr = (over = {}) => ({ app: "a", app_name: "A", repository: "o/a", number: 1, title: "T", tier: "owner", checks: "passing", held: false, held_reason: null, awaiting_claude: false, ...over });
test("no pull requests: nothing is waiting and raises nothing (negative control)", () => {
  const s = pullSummary({ apps: [] });
  assert.strictEqual(s.total, 0);
  assert.deepStrictEqual(attention({ apps: [base()], pull_requests: [] }, now), []);
});
test("a held pull request is a decide item carrying its reason", () => {
  const items = attention({ apps: [base()], pull_requests: [pr({ held: true, held_reason: "It adds a script.", tier: "claude" })] }, now);
  assert.deepStrictEqual(items.map((i) => [i.rule, i.severity]), [["held-pr", "decide"]]);
  assert.match(items[0].message, /It adds a script\./);
});
test("an automatic pull request is flagged only when its checks fail", () => {
  const rules = (checks) => attention({ apps: [base()], pull_requests: [pr({ tier: "automatic", checks })] }, now).map((i) => i.rule);
  assert.deepStrictEqual(rules("failing"), ["automatic-pr-failing"]);
  assert.deepStrictEqual(rules("passing"), []);
  assert.deepStrictEqual(rules("pending"), []);
  const owner = attention({ apps: [base()], pull_requests: [pr({ tier: "owner", checks: "failing" })] }, now);
  assert.deepStrictEqual(owner, []);
});
test("counts by tier and the waiting list", () => {
  const s = pullSummary({ pull_requests: [pr({ tier: "automatic" }), pr({ tier: "claude", awaiting_claude: true }), pr({ tier: "claude", held: true }), pr()] });
  assert.deepStrictEqual(s.byTier, { automatic: 1, claude: 2, owner: 1 });
  assert.strictEqual(s.awaiting.length, 1);
  assert.strictEqual(s.held.length, 1);
  assert.strictEqual(s.owner.length, 1);
});

const up = (o) => base({ drift: { agents_md: true, claude_md: true, skills: { differs: [], missing: [], template_total: 9, upstream: { newer_in_app: [], newer_in_template: [], changed_in_both: [], unknown: [], only_in_app: [], history: true, ...o } } } });
test("a skill newer in an app raises one fleet-wide count", () => {
  const items = attention({ apps: [up({ newer_in_app: [{ name: "x" }, { name: "y" }] }), { ...up({ newer_in_app: [{ name: "z" }] }), id: "b", name: "B" }] }, now);
  const u = items.filter((i) => i.rule === "skills-newer-in-app");
  assert.strictEqual(u.length, 1);
  assert.match(u[0].message, /^3 skills are newer in an app/);
  assert.match(u[0].message, /A 2, B 1/);
});
test("only-here, changed-in-both, newer-in-template and unknown skills do not raise it (negative control)", () => {
  const quiet = up({ only_in_app: [{ name: "o" }], changed_in_both: [{ name: "c" }], newer_in_template: [{ name: "t" }], unknown: [{ name: "u" }] });
  assert.deepStrictEqual(run(quiet), []);
  assert.deepStrictEqual(upstreamSummary({ apps: [quiet] }), [{ app: "a", name: "A", newer: 0, both: 1, only: 1 }]);
});

/* ---- apps that take skills from plugins ---- */
const plug = (over = {}, skills = {}) => base({
  drift: {
    agents_md: true, claude_md: true,
    plugins: { takes: true, expected: 7, enabled: Array(7).fill("p"), not_enabled: [], apple_registered: true },
    skills: { differs: [], missing: [], only_in_app: [], template_total: 100, outside: { total: 3, differs: [], missing: [] }, shadows: [], ...skills },
    ...over,
  },
});
test("a plugin app with removed copies is not 'skills far behind' (negative control for the old rule)", () => {
  const many = Array(THRESHOLDS.skillsBehind + 5).fill("s");
  assert.deepStrictEqual(run(plug({}, { missing: many })), []);
  const old = base({ drift: { agents_md: true, claude_md: true, plugins: { takes: false }, skills: { differs: [], missing: many, template_total: 9 } } });
  assert.deepStrictEqual(run(old), ["skills-behind"]);
});
test("outside skills missing never fire for a plugin app", () => {
  const many = Array(THRESHOLDS.skillsBehind + 1).fill("s");
  assert.deepStrictEqual(run(plug({}, { outside: { total: 9, differs: many, missing: many } })), []);
});
test("a copy that shadows the plugin is a quiet watch item naming the skill", () => {
  const items = attention({ apps: [plug({}, { shadows: ["catalog-experience-design"] })] }, now);
  assert.deepStrictEqual(items.map((i) => [i.rule, i.severity]), [["skill-shadows-plugin", "watch"]]);
  assert.match(items[0].message, /catalog-experience-design/);
  assert.deepStrictEqual(run(plug({}, { shadows: [] })), []);
});
test("some plugins off is a quiet watch item", () => {
  const app = plug({ plugins: { takes: true, expected: 7, enabled: ["a", "b"], not_enabled: ["c"], apple_registered: true } });
  assert.deepStrictEqual(run(app), ["plugins-partial"]);
  assert.strictEqual(takesPlugins(app), true);
  assert.strictEqual(takesPlugins(base()), false);
});

/* ---- store and product health ---- */
const pulse = (over = {}) => ({
  url: "https://x.test/pulse/", stale: false, age_hours: 5,
  stores: [
    { store: "App Store", platform: "iPhone", state: "READY_FOR_SALE", class: "live", version: "1.49.1", live: "1.49.1", in_flight: null },
    { store: "App Store", platform: "Apple TV", state: "READY_FOR_REVIEW", class: "flight", version: "1.52.23", live: "1.49.1", in_flight: { version: "1.52.23", state: "READY_FOR_REVIEW" } },
    { store: "Google Play", platform: "Production", state: "COMPLETED", class: "live", version: "1.52.23", live: "1.52.23", in_flight: null },
    { store: "Web (PWA)", platform: "site", state: "LIVE", class: "live", version: "7698cdd", live: null, in_flight: null },
  ],
  ratings: [{ store: "App Store", average: 4.36, count: 11 }],
  reviews: { new: 2, days: 14, lowest: { rating: 4, store: "Google Play", text: "Surprisingly good." } },
  vitals: { crash_rate: 0.00129, anr_rate: 0.01647, live_clusters: 0, clusters: 3 },
  needs: [],
  ...over,
});
const withPulse = (p, over = {}) => base({ stores: { apple_app_id: "123456" }, pulse: "https://x.test/pulse/", pulse_data: p, ...over });

test("the stores line says live and in review in plain words", () => {
  assert.strictEqual(storesLine(pulse()), "App Store live 1.49.1, 1.52.23 ready for review; Google Play live 1.52.23; Web (PWA) live.");
});
test("the Pulse lines carry rating, new reviews with the lowest, and vitals", () => {
  assert.deepStrictEqual(pulseLines(pulse()), [
    "Rating 4.4 on App Store (11).",
    "2 new reviews in 14 days; the lowest is 4 stars on Google Play: Surprisingly good.",
    "Android crashes 0.13%, ANRs 1.65%; no live crash clusters.",
  ]);
  assert.match(pulseLines(pulse({ reviews: { new: 0, days: 14, lowest: null } }))[1], /^No new reviews/);
});
test("a healthy Pulse raises nothing (negative control)", () => {
  assert.deepStrictEqual(run(withPulse(pulse())), []);
});
test("Pulse's decide items reach the fleet's list with the app's name; its watch items stay on the card", () => {
  const p = pulse({ needs: [
    { tier: "decide", rule: "review-low", text: "2 stars on App Store, not replied to: Broke" },
    { tier: "watch", rule: "inflight", text: "App Store, Apple TV: 1.52.23 is ready for review." }] });
  const items = attention({ apps: [withPulse(p)] }, now);
  assert.deepStrictEqual(items.map((i) => [i.name, i.severity, i.rule]), [["A", "decide", "pulse-review-low"]]);
  assert.match(items[0].message, /Broke/);
});
test("an app with store identifiers and no Pulse is a quiet watch item", () => {
  const items = attention({ apps: [base({ stores: { apple_app_id: "123456" } })] }, now);
  assert.deepStrictEqual(items.map((i) => [i.rule, i.severity, i.message]), [["no-pulse", "watch", "It has store identifiers and no Pulse yet."]]);
  assert.deepStrictEqual(run(base()), []);
  assert.deepStrictEqual(run(base({ kind: "template", stores: { apple_app_id: "123456" } })), []);
});
test("stale Pulse data says so, and fresh data does not", () => {
  const items = attention({ apps: [withPulse(pulse({ stale: true, age_hours: 80 }))] }, now);
  assert.deepStrictEqual(items.map((i) => i.rule), ["pulse-stale"]);
  assert.match(items[0].message, /3 days old/);
});
test("an unreadable Pulse is one medium item and never blanks the rest of the card (negative control)", () => {
  const app = withPulse({ url: "https://x.test/pulse/", unreadable: "it is not valid JSON" });
  const items = attention({ apps: [app] }, now);
  assert.deepStrictEqual(items.map((i) => [i.rule, i.severity]), [["pulse-unreadable", "medium"]]);
  assert.strictEqual(app.github.last_commit.date, daysAgo(1));
  assert.deepStrictEqual(attention({ apps: [withPulse({})] }, now).map((i) => i.rule), []);
});

const sync = (over = {}) => ({ stamp: null, template_commit: "abcdef123456", behind_count: 2, edited_count: 1, accepted_count: 0, current: false,
  files: [{ path: "docs/a.md", status: "behind", reason: "r" }, { path: "docs/b.md", status: "new", reason: "r" }], edited: ["tools/x.py"], accepted: [], ...over });
test("files behind the template are one watch item with a count", () => {
  const items = attention({ apps: [base({ sync: sync() })] }, now);
  assert.deepStrictEqual(items.map((i) => [i.rule, i.severity, i.scope]), [["files-behind", "watch", "fleet"]]);
  assert.match(items[0].message, /^2 shared files are behind the template/);
});
test("a current app raises no sync item (negative control)", () => {
  assert.deepStrictEqual(run(base({ sync: sync({ behind_count: 0, current: true, files: [], edited: [], edited_count: 0 }) })), []);
  assert.deepStrictEqual(run(base({ sync: null })), []);
});
test("an accepted path is hidden, a new one beside it still shows, and an unused entry is no longer needed", () => {
  const acc = [{ app: "a", rule: "files-behind", items: ["docs/a.md"], since: "2026-12-17", reason: "kept" }];
  const items = attention({ apps: [base({ sync: sync() })], accepted: acc }, now);
  assert.strictEqual(items.length, 1);
  assert.strictEqual(items[0].items.length, 1);
  assert.strictEqual(items[0].items[0].path, "docs/b.md");
  assert.deepStrictEqual(acceptedReport({ apps: [base({ sync: sync() })], accepted: acc }, now).spent, []);
  const gone = acceptedReport({ apps: [base({ sync: sync({ files: [], behind_count: 0 }) })], accepted: acc }, now);
  assert.strictEqual(gone.spent.length, 1);
});
test("the sync line says current or behind, and when the app last synced", () => {
  assert.strictEqual(syncLine(sync({ behind_count: 0, edited_count: 0 })), "Current. Never synced.");
  assert.strictEqual(syncLine(sync({ behind_count: 1, edited_count: 0, stamp: { commit: "0123456789abcdef", date: "2026-12-17" } })),
    "Behind by 1 file. Last sync: template 012345678, 2026-12-17.");
  assert.match(syncLine(sync()), /Behind by 2 files\. Never synced\. 1 synced file is the app's own edits and left alone\./);
  assert.strictEqual(syncLine(null), null);
  assert.strictEqual(syncLine(sync({ behind_count: 0, edited_count: 0, updates_only: true })),
    "Current. Updates only: a file the app lacks is not added. Never synced.");
  assert.doesNotMatch(syncLine(sync({ behind_count: 0, edited_count: 0, updates_only: false })), /Updates only/);
});
