const test = require("node:test");
const assert = require("node:assert");
const { attention, staleness, THRESHOLDS, versionTag, commitCount, storeLinks } = require("../fleet.js");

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
