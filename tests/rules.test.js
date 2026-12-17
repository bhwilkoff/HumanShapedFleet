const test = require("node:test");
const assert = require("node:assert");
const { attention, staleness, THRESHOLDS, versionTag, commitCount, storeLinks, upstreamSummary } = require("../fleet.js");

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

const { pullSummary } = require("../fleet.js");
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
