"use strict";

/* The rules that make "Needs attention". One row per rule: edit here, nothing else.
   Each test gets (app, ctx) and returns a plain sentence, or null when all is well.
   ctx: { now: Date, errors: errors recorded for this app, thresholds }. */
const THRESHOLDS = { quietDays: 30, skillsBehind: 10, releaseGapDays: 60, staleHours: 26, oldNextDays: 60, reviewWaitDays: 14, verifiedDays: 14 };

const DAY = 86400000;
const days = (from, to) => Math.floor((to - new Date(from)) / DAY);
const monthsAgo = (d) => (d < 45 ? plural(d, "day", "days") : plural(Math.round(d / 30), "month", "months"));
const TZ = "America/Denver";
const shortDay = (iso, tz = TZ) => new Date(/^\d{4}-\d{2}-\d{2}$/.test(iso) ? iso + "T12:00:00Z" : iso).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: /^\d{4}-\d{2}-\d{2}$/.test(iso) ? "UTC" : tz });
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const versionLike = (s) => /^v?\d+(\.\d+)*$/.test(s || "");
const versionTag = (s) => /^v?\d+(\.\d+)+(-[a-z0-9]+)?$/i.test(s || "");
const PLATFORM_NAMES = { web: "Web", ios: "iOS", macos: "macOS", tvos: "tvOS", watchos: "watchOS", android: "Android", windows: "Windows", roku: "Roku", cast: "Cast", webos: "webOS", tizen: "Tizen" };
const platformName = (p) => PLATFORM_NAMES[p] || p;
const COMMIT_CAP = 500;
const commitCount = (n, capped, period) => (capped ? `more than ${COMMIT_CAP} ${period}` : `${n} ${period}`);
const storeLinks = (stores) => {
  const out = [];
  if (!stores) return out;
  if (/^\d{6,}$/.test(stores.apple_app_id || "")) out.push({ label: "App Store", href: `https://apps.apple.com/app/id${stores.apple_app_id}`, id: stores.apple_app_id });
  if (/^[A-Za-z][\w]*(\.[A-Za-z][\w]*)+$/.test(stores.play_package || "")) out.push({ label: "Google Play", href: `https://play.google.com/store/apps/details?id=${stores.play_package}`, id: stores.play_package });
  return out;
};

const takesPlugins = (app) => !!(app.drift && app.drift.plugins && app.drift.plugins.takes);
const hexish = (v) => /^[0-9a-f]{7,}$/.test(v || "") && /[a-f]/.test(v || "");
const shown = (v) => (v && !hexish(v) ? v : null);
const words = (s) => String(s || "").replace(/_/g, " ").toLowerCase();

/* One plain line for a store's state, from the app's own published Pulse data. */
function storesLine(p) {
  const order = [], by = {};
  for (const s of p.stores || []) {
    if (!by[s.store]) { by[s.store] = { live: [], flight: [], stop: [] }; order.push(s.store); }
    const b = by[s.store];
    const live = s.class === "live" ? shown(s.version) : shown(s.live);
    if (live && !b.live.includes(live)) b.live.push(live);
    if (s.class === "live" && !shown(s.version) && !b.live.length) b.live.push("");
    if (s.in_flight) b.flight.push(`${s.in_flight.version} ${words(s.in_flight.state)}`);
    else if (s.class === "flight" && shown(s.version)) b.flight.push(`${s.version} ${words(s.state)}`);
    if (s.class === "stop") b.stop.push(`${s.platform} ${words(s.state)}`);
  }
  const parts = [];
  for (const name of order) {
    const b = by[name], bits = [];
    if (b.live.length) bits.push(`live ${b.live.filter(Boolean).join(", ")}`.trim());
    bits.push(...b.flight, ...b.stop);
    if (bits.length) parts.push(`${name} ${bits.join(", ")}`);
  }
  return parts.length ? parts.join("; ") + "." : "No store state in its Pulse.";
}

function pulseLines(p) {
  const out = [];
  const rs = (p.ratings || []).map((r) => `${r.average.toFixed(1)} on ${r.store}${r.count ? ` (${r.count})` : ""}`);
  if (rs.length) out.push(`Rating ${rs.join(", ")}.`);
  const rv = p.reviews;
  if (rv) {
    out.push(rv.new
      ? `${plural(rv.new, "new review", "new reviews")} in ${rv.days} days; the lowest is ${plural(rv.lowest.rating, "star", "stars")} on ${rv.lowest.store}: ${rv.lowest.text}`
      : `No new reviews in ${rv.days} days.`);
  }
  const v = p.vitals;
  if (v && (v.crash_rate != null || v.anr_rate != null || v.live_clusters)) {
    const bits = [];
    if (v.crash_rate != null) bits.push(`crashes ${(v.crash_rate * 100).toFixed(2)}%`);
    if (v.anr_rate != null) bits.push(`ANRs ${(v.anr_rate * 100).toFixed(2)}%`);
    out.push(`Android ${bits.join(", ")}; ${v.live_clusters ? plural(v.live_clusters, "live crash cluster", "live crash clusters") : "no live crash clusters"}.`);
  }
  return out;
}

const pulseOk = (app) => !!(app.pulse_data && !app.pulse_data.unreadable);

const RULES = [
  {
    id: "failing-workflow", scope: "product", severity: "high",
    test(app) {
      const f = app.workflows && app.workflows.failing;
      if (!f || !f.length) return null;
      const names = f.slice(0, 3).map((w) => w.name).join(", ");
      return `${plural(f.length, "workflow is", "workflows are")} failing: ${names}${f.length > 3 ? ", and more" : ""}.`;
    },
  },
  {
    id: "quiet-branch", scope: "product", severity: "medium",
    test(app, ctx) {
      if (app.kind !== "app" || app.active === false) return null;
      const c = app.github && app.github.last_commit;
      if (!c) return null;
      const d = days(c.date, ctx.now);
      return d > ctx.thresholds.quietDays ? `No commit on ${app.branch} in ${d} days.` : null;
    },
  },
  {
    id: "skills-behind", scope: "fleet", severity: "medium",
    test(app, ctx) {
      const s = app.drift && app.drift.skills;
      if (!s || app.kind === "plugin" || takesPlugins(app)) return null;
      const n = s.differs.length + s.missing.length;
      return n > ctx.thresholds.skillsBehind
        ? `${plural(s.differs.length, "of the owner's skills differs", "of the owner's skills differ")} and ${s.missing.length} ${s.missing.length === 1 ? "is" : "are"} missing from the template's ${s.template_total}.`
        : null;
    },
  },
  {
    id: "outside-skills-behind", scope: "fleet", severity: "watch",
    test(app, ctx) {
      const o = app.drift && app.drift.skills && app.drift.skills.outside;
      if (!o || app.kind !== "app" || takesPlugins(app)) return null;
      const n = o.differs.length + o.missing.length;
      return n > ctx.thresholds.skillsBehind
        ? `${plural(o.differs.length, "outside skill differs", "outside skills differ")} and ${o.missing.length} ${o.missing.length === 1 ? "is" : "are"} missing from the template's ${o.total}.`
        : null;
    },
  },
  {
    id: "skill-shadows-plugin", scope: "fleet", severity: "watch",
    items(app) {
      const sh = app.drift && app.drift.skills && app.drift.skills.shadows;
      return takesPlugins(app) && sh && sh.length ? sh : null;
    },
    say: (sh) => `${plural(sh.length, "skill copy differs", "skill copies differ")} from the plugin's version and shadows it: ${sh.slice(0, 4).join(", ")}${sh.length > 4 ? ", and more" : ""}.`,
  },
  {
    id: "plugins-partial", scope: "fleet", severity: "watch",
    test(app) {
      const p = app.drift && app.drift.plugins;
      if (!p || !p.takes || p.enabled.length >= p.expected) return null;
      return `Only ${p.enabled.length} of the ${p.expected} plugins are turned on; off: ${p.not_enabled.join(", ")}.`;
    },
  },
  {
    id: "no-pulse", scope: "fact", severity: "watch",
    test(app) {
      if (app.kind !== "app" || !app.stores || app.pulse_data) return null;
      return "It has store identifiers and no Pulse yet.";
    },
  },
  {
    id: "pulse-unreadable", scope: "product", severity: "medium",
    test(app) {
      const p = app.pulse_data;
      return p && p.unreadable ? `Its Pulse data could not be read: ${p.unreadable}.` : null;
    },
  },
  {
    id: "pulse-stale", scope: "product", severity: "medium",
    test(app) {
      const p = app.pulse_data;
      if (!p || p.unreadable || !p.stale) return null;
      return p.age_hours == null ? "Its Pulse data has no reading time." : `Its Pulse data is ${plural(Math.floor(p.age_hours / 24), "day", "days")} old.`;
    },
  },
  {
    id: "plugin-behind", scope: "fleet", severity: "medium",
    test(app) {
      const s = app.drift && app.drift.skills;
      if (!s || app.kind !== "plugin") return null;
      return s.differs.length ? `${plural(s.differs.length, "packaged skill differs", "packaged skills differ")} from the template.` : null;
    },
  },
  {
    id: "older-layout", scope: "fleet", severity: "watch",
    test(app) {
      const d = app.drift;
      if (!d || app.kind !== "app" || d.agents_md !== false || d.claude_md === false) return null;
      return "Uses the older CLAUDE.md layout.";
    },
  },
  {
    id: "no-instructions", scope: "fleet", severity: "decide",
    test(app) {
      const d = app.drift;
      return d && app.kind === "app" && d.agents_md === false && d.claude_md === false ? "It has neither AGENTS.md nor CLAUDE.md." : null;
    },
  },
  {
    id: "release-behind", scope: "product", severity: "low",
    test(app, ctx) {
      const r = app.release, c = app.github && app.github.last_commit;
      if (!r || !r.date || !c || !versionLike(r.tag)) return null;
      const gap = days(r.date, new Date(c.date));
      return gap > ctx.thresholds.releaseGapDays ? `The newest commit is ${gap} days past ${r.tag}.` : null;
    },
  },
  {
    id: "old-next-line", scope: "product", severity: "watch",
    test(app, ctx) {
      const c = ((app.next && app.next.candidates) || []).find((x) => x.kind === "state");
      if (!c || !c.dated) return null;
      const d = days(c.dated, ctx.now);
      return d > ctx.thresholds.oldNextDays ? `Its next-work line is dated ${monthsAgo(d)} ago.` : null;
    },
  },
  {
    id: "store-review-waiting", scope: "product", severity: "watch",
    items(app, ctx) {
      const p = app.pulse_data;
      if (!p || p.unreadable) return null;
      const out = (p.stores || []).filter((x) => (x.class === "flight" || x.in_flight) && x.since && days(x.since, ctx.now) > ctx.thresholds.reviewWaitDays);
      return out.length ? out : null;
    },
    say: (list, app, ctx) => list.map((x) => `${x.platform} has been in review on ${x.store} since ${shortDay(x.since)}.`).join(" "),
  },
  {
    id: "unreadable", scope: "product", severity: "high",
    test(app, ctx) {
      if (!ctx.errors.length) return null;
      return `Could not read ${ctx.errors.map((e) => e.source).join(", ")}.`;
    },
  },
];

/* Differences kept on purpose (fleet.json "accepted"). An entry names an app and a rule, and,
   when it lists items, only those items are hidden: a new one beside them still shows. An
   entry whose items no longer appear is reported as no longer needed. */
function evaluate(data, now, thresholds) {
  const out = [], seen = [];
  const accepted = data.accepted || [];
  for (const app of data.apps || []) {
    const errors = (data.errors || []).filter((e) => e.app === app.id);
    const ctx = { now, errors, thresholds };
    for (const rule of RULES) {
      let message = null, list = null;
      if (rule.items) {
        list = rule.items(app, ctx);
        if (!list) continue;
        const mine = accepted.filter((a) => a.app === app.id && a.rule === rule.id);
        for (const a of mine) {
          const key = (x) => (typeof x === "string" ? x : x && (x.name || x.platform));
          const hit = a.items ? list.filter((x) => a.items.includes(key(x))) : list;
          seen.push({ entry: a, matched: hit.length > 0 });
          list = list.filter((x) => !hit.includes(x));
        }
        if (!list.length) continue;
        message = rule.say(list, app, ctx);
      } else {
        message = rule.test(app, ctx);
        if (!message) continue;
        const mine = accepted.filter((a) => a.app === app.id && a.rule === rule.id && !a.items);
        for (const a of mine) seen.push({ entry: a, matched: true });
        if (mine.length) continue;
      }
      out.push({ app: app.id, name: app.name, rule: rule.id, scope: rule.scope || "product", severity: rule.severity, message, items: list });
    }
  }
  const extra = [...pullAttention(data), ...pulseAttention(data), ...upstreamAttention(data)]
    .map((i) => ({ scope: i.rule === "skills-newer-in-app" ? "fleet" : "product", ...i }));
  out.push(...extra);
  const order = { high: 0, decide: 1, medium: 2, low: 3, watch: 4 };
  out.sort((a, b) => order[a.severity] - order[b.severity]);
  const matched = new Set(seen.filter((x) => x.matched).map((x) => x.entry));
  const spent = accepted.filter((a) => !matched.has(a));
  return { shown: out, spent };
}

function attention(data, now = new Date(), thresholds = THRESHOLDS) {
  return evaluate(data, now, thresholds).shown;
}

function acceptedReport(data, now = new Date(), thresholds = THRESHOLDS) {
  const ev = evaluate(data, now, thresholds);
  return { entries: data.accepted || [], spent: ev.spent };
}

const TIER_NAMES = { automatic: "Automatic", claude: "Claude reviews", owner: "Yours" };

function pullSummary(data) {
  const prs = data.pull_requests || [];
  const byTier = { automatic: 0, claude: 0, owner: 0 };
  for (const p of prs) if (p.tier in byTier) byTier[p.tier] += 1;
  return {
    total: prs.length,
    byTier,
    held: prs.filter((p) => p.held),
    stuck: prs.filter((p) => p.tier === "automatic" && p.checks === "failing" && !p.held),
    awaiting: prs.filter((p) => p.awaiting_claude),
    owner: prs.filter((p) => p.tier === "owner" && !p.held),
  };
}

function pullAttention(data) {
  const s = pullSummary(data);
  const out = [];
  for (const p of s.held) {
    out.push({ app: p.app, name: p.app_name, rule: "held-pr", severity: "decide",
      message: `Held: ${p.repository} #${p.number}, ${p.title}. ${p.held_reason || "No reason given."}` });
  }
  for (const p of s.stuck) {
    out.push({ app: p.app, name: p.app_name, rule: "automatic-pr-failing", severity: "medium",
      message: `${p.repository} #${p.number} would merge itself but its checks are failing: ${p.title}.` });
  }
  return out;
}

function pulseAttention(data) {
  const out = [];
  for (const app of data.apps || []) {
    if (!pulseOk(app)) continue;
    for (const n of app.pulse_data.needs || []) {
      if (n.tier === "decide") out.push({ app: app.id, name: app.name, rule: `pulse-${n.rule}`, severity: "decide", message: `${n.text} (from its Pulse)` });
    }
  }
  return out;
}

function upstreamSummary(data) {
  const rows = [];
  for (const app of data.apps || []) {
    const u = app.drift && app.drift.skills && app.drift.skills.upstream;
    if (!u || app.kind !== "app") continue;
    rows.push({ app: app.id, name: app.name, newer: (u.newer_in_app || []).length, both: (u.changed_in_both || []).length, only: (u.only_in_app || []).length });
  }
  return rows;
}

function upstreamAttention(data) {
  const rows = upstreamSummary(data).filter((r) => r.newer > 0);
  if (!rows.length) return [];
  const total = rows.reduce((n, r) => n + r.newer, 0);
  const where = rows.map((r) => `${r.name} ${r.newer}`).join(", ");
  return [{ app: rows[0].app, name: "Fleet", rule: "skills-newer-in-app", severity: "medium",
    message: `${plural(total, "skill is", "skills are")} newer in an app than in the template (${where}) and could go upstream.` }];
}

function staleness(data, now = new Date(), thresholds = THRESHOLDS) {
  if (!data.collected_at) return { stale: true, days: null, hours: null };
  const hours = (now - new Date(data.collected_at)) / 3600000;
  return { stale: hours > thresholds.staleHours, days: Math.floor(hours / 24), hours: Math.floor(hours) };
}

/* ------------------------------------------------------- next, needs you, due */

const fmtIn = (iso, opts, tz = TZ) => new Date(iso).toLocaleString("en-US", { timeZone: tz, ...opts });
const fmtTime = (iso, tz) => fmtIn(iso, { hour: "numeric", minute: "2-digit" }, tz);
const fmtDay = (iso, tz) => fmtIn(iso, { month: "short", day: "numeric" }, tz);
const fmtDayTime = (iso, tz) => `${fmtDay(iso, tz)}, ${fmtTime(iso, tz)}`;
const fmtWeekday = (iso, tz) => fmtIn(iso, { weekday: "long" }, tz);
const localDate = (iso, tz = TZ) => new Date(iso).toLocaleDateString("en-CA", { timeZone: tz });
const dayWord = (iso, now, tz) => (localDate(iso, tz) === localDate(now.toISOString(), tz) ? "today" : `on ${fmtDay(iso, tz)}`);
const daysAgoWords = (d) => (d <= 0 ? "today" : `${plural(d, "day", "days")} ago`);

/* The week shown in the header and the week the usage reading belongs to. */
function currentWeek(data, now = new Date()) {
  const ws = data.weeks || [];
  return ws.find((w) => new Date(w.start) <= now && now < new Date(w.end)) || ws[ws.length - 1] || null;
}

/* The owner's own reading (data/usage.json), only when it belongs to the current week. */
function usageThisWeek(usage, data, now = new Date()) {
  const week = currentWeek(data, now);
  const list = usage && Array.isArray(usage.readings) ? usage.readings : [];
  if (!week || !list.length) return null;
  const end = new Date(week.end).getTime() / 1000, start = new Date(week.start).getTime() / 1000;
  const mine = list.filter((r) => r && typeof r.used_percentage === "number" && typeof r.resets_at === "number"
    && Math.abs(r.resets_at - end) <= 3600 && r.read_at >= start - 3600)
    .sort((a, b) => a.read_at - b.read_at);
  if (!mine.length) return null;
  const last = mine[mine.length - 1];
  return { percent: last.used_percentage, resetsAt: new Date(last.resets_at * 1000).toISOString(),
    readAt: new Date(last.read_at * 1000).toISOString(),
    series: mine.map((r) => ({ at: new Date(r.read_at * 1000).toISOString(), percent: r.used_percentage })) };
}

const lastAgentDate = (app) => (app.work && app.work.last_agent_work) || null;
function daysSinceAgent(app, now) {
  const a = lastAgentDate(app);
  if (a) return { days: days(a, now), none: false };
  const c = (app.work && app.work.last_commit) || (app.github && app.github.last_commit && app.github.last_commit.date);
  return { days: c ? days(c, now) : 28, none: true };
}

const isActiveApp = (a) => a.kind === "app" && a.active !== false;
const pulseFresh = (app) => !!(app.pulse_data && !app.pulse_data.unreadable && !app.pulse_data.stale);
const prUrl = (p) => p.url || `https://github.com/${p.repository}/pull/${p.number}`;

/* Everything an agent could do next in this app, in DESIGN.md's priority order. The first
   sentence of rows 1 to 4, 6, 7, and 8 is a fixed template filled with data; row 5 is a quotation. */
function candidates(app, data, now = new Date()) {
  const tz = (data.week_config && data.week_config.time_zone) || TZ;
  const out = [];
  const p = app.pulse_data;
  const pulseSrc = { label: "Pulse", url: app.pulse || (p && p.url) || null };
  if (pulseFresh(app)) {
    for (const s of p.stores || []) {
      if (s.class === "stop") out.push({ kind: "pulse", prio: 1, text: `${s.store} ${words(s.state)} ${shown(s.version) || ""} for ${s.platform}.`.replace(/\s+/g, " ").replace(" for", " for"), quoted: false, source: pulseSrc });
    }
    if (p.vitals && p.vitals.live_clusters > 0) out.push({ kind: "pulse", prio: 2, text: `${plural(p.vitals.live_clusters, "live crash cluster", "live crash clusters")} on Android.`, quoted: false, source: pulseSrc });
  }
  for (const w of (app.workflows && app.workflows.failing) || []) {
    out.push({ kind: "workflow", prio: 3, text: `The ${w.name} workflow failed at ${fmtTime(w.date, tz)} ${dayWord(w.date, now, tz)}.`, quoted: false, source: { label: "Workflow run", url: w.url } });
  }
  for (const pr of (data.pull_requests || []).filter((x) => x.app === app.id && x.tier === "automatic" && x.checks === "failing" && !x.held)) {
    out.push({ kind: "pr", prio: 4, text: `Pull request #${pr.number} would merge itself but its checks fail.`, quoted: false, source: { label: `${pr.repository} #${pr.number}`, url: prUrl(pr) } });
  }
  for (const c of (app.next && app.next.candidates) || []) {
    if (c.who === "agent") out.push({ ...c, prio: 5 });
  }
  const par = app.next && app.next.parity;
  if (par && par.planned && par.planned.length) {
    const r = par.planned[0];
    out.push({ kind: "parity", prio: 6, text: r.text, quoted: false, source: r.source });
  }
  const iss = (app.issues || [])[0];
  if (iss) out.push({ kind: "issue", prio: 7, text: iss.title, quoted: true, source: { label: `Issue #${iss.number}`, url: iss.url }, dated: iss.created_at.slice(0, 10) });
  const r = app.release, c = app.github && app.github.last_commit;
  if (r && r.date && c && versionLike(r.tag)) {
    const gap = days(r.date, new Date(c.date));
    if (gap > THRESHOLDS.releaseGapDays) out.push({ kind: "release", prio: 8, text: `The newest commit is ${gap} days past ${r.tag}.`, quoted: false, source: { label: "Release", url: r.url } });
  }
  return out;
}

/* What the row says when nothing is known, and which file said so. */
function nothingKnown(app) {
  const n = app.next;
  if (!n) return { text: "Could not read this app's notes.", source: null };
  const sections = (n.found || []).filter((f) => f.role === "next");
  if (sections.length) {
    const f = sections[0];
    return { text: `Nothing open in ${f.file}'s ${f.section}.`, source: { label: f.file, url: `https://github.com/${app.repository}/blob/${n.ref}/${f.file}#L${f.line}` } };
  }
  if ((n.errors || []).length && !(n.read || []).length) return { text: `Could not read ${n.errors[0].file}: ${n.errors[0].message}.`, source: null };
  return { text: `No next-work section in ${(n.read || []).join(" or ") || "its notes"}.`, source: null };
}

function nextFor(app, data, now = new Date()) {
  const all = candidates(app, data, now).sort((a, b) => a.prio - b.prio);
  return { first: all[0] || null, others: all.slice(1), none: all.length ? null : nothingKnown(app) };
}

/* Needs you holds only what is verified: a live fact, or a note carrying a recent `Verified:` date. */
function needsYou(data, now = new Date(), thresholds = THRESHOLDS) {
  const today = localDate(now.toISOString(), (data.week_config && data.week_config.time_zone) || TZ);
  const fresh = (v) => {
    if (!v) return false;
    const d = (Date.parse(today) - Date.parse(v)) / DAY;
    return d >= 0 && d <= thresholds.verifiedDays;
  };
  const by = {};
  const unverified = {};
  const add = (id, item) => ((by[id] = by[id] || []).push(item));
  for (const p of data.pull_requests || []) {
    if (p.held) add(p.app, { kind: "held", text: `Held: ${p.title}. ${p.held_reason || "No reason given."}`, quoted: false, source: { label: `${p.repository} #${p.number}`, url: prUrl(p) }, live: true, rank: 0 });
  }
  for (const app of data.apps || []) {
    if (pulseFresh(app)) {
      for (const n of app.pulse_data.needs || []) {
        if (n.tier === "decide") add(app.id, { kind: "pulse", text: n.text, quoted: false, source: { label: "Pulse", url: app.pulse || app.pulse_data.url }, live: true, rank: 1 });
      }
    }
  }
  for (const p of data.pull_requests || []) {
    if (p.tier === "owner" && !p.held) add(p.app, { kind: "pr", text: p.title, quoted: true, dated: (p.created_at || "").slice(0, 10) || null, source: { label: `${p.repository} #${p.number}`, url: prUrl(p) }, live: true, rank: 2 });
  }
  for (const app of data.apps || []) {
    for (const o of (app.next && app.next.owner_items) || []) {
      if (fresh(o.verified)) add(app.id, { ...o, live: false, rank: 3 });
      else (unverified[app.id] = unverified[app.id] || []).push(o);
    }
  }
  const rows = [];
  for (const app of data.apps || []) {
    const items = (by[app.id] || []).sort((a, b) => a.rank - b.rank);
    if (items.length) rows.push({ app: app.id, name: app.name, first: items[0], more: items.length - 1, items });
  }
  const count = Object.values(unverified).reduce((n, l) => n + l.length, 0);
  return { rows, unverified, unverifiedCount: count, unverifiedApps: Object.keys(unverified).length };
}

/* How soon an app is due: days since an agent last worked on it (28 at most), plus what is waiting. */
const DUE = {
  cap: 28,
  waiting: [
    { id: "stop", add: 7, label: "the store rejection or live crash" },
    { id: "review", add: 3, label: "the low review" },
    { id: "workflow", add: 2, label: "the failing workflow" },
    { id: "wait", add: 2, label: "the store review waiting" },
  ],
  rule: "In this order: longest since an agent worked on the app, with 7 days added for a store rejection or live crash, 3 for a 1 or 2 star review, and 2 for a failing workflow or a store review older than 14 days.",
};

function dueScore(app, now = new Date()) {
  const since = daysSinceAgent(app, now);
  const base = Math.min(since.days, DUE.cap);
  const hits = [];
  const p = app.pulse_data;
  const live = !!(p && !p.unreadable);
  if (live && ((p.stores || []).some((s) => s.class === "stop") || (p.vitals && p.vitals.live_clusters > 0))) hits.push("stop");
  if (live && p.reviews && p.reviews.lowest && p.reviews.lowest.rating <= 2) hits.push("review");
  if (app.workflows && app.workflows.failing && app.workflows.failing.length) hits.push("workflow");
  if (live && (p.stores || []).some((s) => (s.class === "flight" || s.in_flight) && s.since && days(s.since, now) > THRESHOLDS.reviewWaitDays)) hits.push("wait");
  const waiting = hits.reduce((n, id) => n + DUE.waiting.find((w) => w.id === id).add, 0);
  const reasons = hits.map((id) => {
    const w = DUE.waiting.find((x) => x.id === id);
    let what = w.label;
    if (id === "workflow") what = "the failure";
    if (id === "wait") {
      const s = p.stores.find((x) => (x.class === "flight" || x.in_flight) && x.since && days(x.since, now) > THRESHOLDS.reviewWaitDays);
      what = `${s.platform} in review since ${shortDay(s.since)}`;
    }
    return `${w.add} for ${what}`;
  });
  return { days: since.days, none: since.none, base, waiting, score: base + waiting, reasons };
}

function dueOrder(data, now = new Date()) {
  const rows = (data.apps || []).filter(isActiveApp).map((app) => ({ app, due: dueScore(app, now) }));
  const lastMs = (r) => (lastAgentDate(r.app) ? Date.parse(lastAgentDate(r.app)) : 0);
  return rows.sort((a, b) => b.due.score - a.due.score || lastMs(a) - lastMs(b) || a.app.name.localeCompare(b.app.name));
}

/* Bars: one shared scale across every app and week in view, so bars compare. */
function barScale(data) {
  let max = 0;
  for (const app of data.apps || []) for (const w of (app.work && app.work.weeks) || []) max = Math.max(max, w.hours || 0);
  return Math.max(max, 1);
}

/* ---------------------------------------------------------------- copy prompt */

function unverifiedStep(app, unverifiedList, today) {
  if (!unverifiedList || !unverifiedList.length) return null;
  const files = [...new Set(unverifiedList.map((o) => o.file))].join(" and ");
  return `First, check each waiting-on-the-owner item in ${files} against reality (the store, the repository, the released versions). Remove what is done, and mark what is still true with "Verified: ${today}".`;
}

function promptFor(app, next, opts = {}) {
  const head = `Work on ${app.name} (${app.repository}, branch ${app.branch}).`;
  const step = unverifiedStep(app, opts.unverified, opts.today);
  const lines = [head];
  if (step) lines.push(step);
  const f = next.first;
  if (!f) {
    const read = ((app.next && app.next.read) || []).join(", ") || "its notes";
    lines.push(`The fleet page found no open next item in ${read}.`,
      "Read SCRATCHPAD.md, the parity file, and the open issues, then ask me which",
      "to do next as one multiple-choice question, recommendation first. Write my",
      "answer as the first item under \"Next actions\" in SCRATCHPAD.md's Current",
      "state, then do it.");
    return lines.join("\n");
  }
  const quote = f.quoted ? `"${f.text}"` : f.text;
  if (f.kind === "state") {
    lines.push(`The fleet page lists this as next, from ${f.file}, "${f.section}":`, quote, f.source.url);
  } else {
    lines.push(`The fleet page lists this as next, from ${f.source.label}:`, quote, f.source.url || "");
  }
  const also = next.others.slice(0, 3).map((c) => `${c.text} (${c.source.url})`);
  if (also.length) lines.push(`Also open in this app: ${also.join("; ")}.`);
  lines.push("Read AGENTS.md (or CLAUDE.md where there is none) and SCRATCHPAD.md first.");
  if (f.kind === "state") {
    lines.push(`If this item is already done, correct ${f.file} and take the next open item`,
      "there. Do this one item, verify it the way the app's docs say, and record it",
      "in SCRATCHPAD.md.");
  } else {
    lines.push("Check first that this is still true. Do this one item, verify it the way the", "app's docs say, and record it in SCRATCHPAD.md.");
  }
  return lines.filter((l) => l !== "").join("\n");
}

/* Features to consider, app page only: eight to a list, then "N more". */
function featuresFor(app) {
  const n = app.next || {};
  const par = n.parity && n.parity.planned ? n.parity.planned : [];
  const reviews = [];
  const lo = app.pulse_data && app.pulse_data.reviews && app.pulse_data.reviews.lowest;
  if (lo && lo.rating <= 3) reviews.push({ text: `${plural(lo.rating, "star", "stars")} on ${lo.store}: ${lo.text}`, source: { label: "Pulse", url: app.pulse || null } });
  const issues = (app.issues || []).map((i) => ({ text: i.title, quoted: true, source: { label: `Issue #${i.number}`, url: i.url }, created_at: i.created_at, opened_by: i.opened_by }));
  return { parity: par, questions: n.questions || [], reviews, issues, declined: n.declined || 0, underWay: (n.parity && n.parity.under_way) || 0 };
}

if (typeof module !== "undefined") module.exports = { currentWeek, usageThisWeek, candidates, nextFor, needsYou, dueOrder, dueScore, DUE, barScale, promptFor, featuresFor, acceptedReport, evaluate, fmtTime, fmtDay, fmtDayTime, shortDay, nothingKnown, storesLine, pulseLines, takesPlugins, upstreamSummary, pullSummary, TIER_NAMES, RULES, THRESHOLDS, attention, staleness, versionLike, versionTag, commitCount, storeLinks, platformName };

/* ------------------------------------------------------------------ page */

if (typeof document !== "undefined") (function () {
  const main = document.getElementById("main");
  const collectedEl = document.getElementById("collected");
  let data = null;

  function h(tag, props, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (v == null || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "text") el.textContent = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat()) {
      if (kid == null || kid === false) continue;
      el.append(kid.nodeType ? kid : document.createTextNode(kid));
    }
    return el;
  }
  const link = (href, text) => h("a", { href, target: href.startsWith("http") ? "_blank" : null, rel: "noopener" }, text);

  function ago(iso) {
    if (!iso) return "unknown";
    const mins = Math.round((Date.now() - new Date(iso)) / 60000);
    if (mins < 60) return plural(Math.max(mins, 1), "minute", "minutes") + " ago";
    if (mins < 2880) return plural(Math.round(mins / 60), "hour", "hours") + " ago";
    return plural(Math.round(mins / 1440), "day", "days") + " ago";
  }
  function when(iso) {
    return new Date(iso).toLocaleString("en-US", { month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit" });
  }
  function dateOnly(iso) {
    return new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
  }

  function factRows(app) {
    const g = app.github, w = app.workflows, rows = [];
    const add = (label, value) => value != null && rows.push([label, value]);
    if (app.version && app.version.version) add("Version", `${app.version.version}${app.version.build ? ` (build ${app.version.build})` : ""}`);
    if (g && g.last_commit) add("Last commit", h("span", {}, link(g.last_commit.url, ago(g.last_commit.date))));
    if (g) add("Commits", `${commitCount(g.commits_7d, g.commits_7d_capped, "this week")}, ${commitCount(g.commits_30d, g.commits_30d_capped, "this month")}`);
    if (g) add("Open work", `${plural(g.open_prs, "pull request", "pull requests")}, ${plural(g.open_issues, "issue", "issues")}`);
    if (app.release && !app.release.none) add("Latest release", versionTag(app.release.tag)
      ? h("span", {}, link(app.release.url, app.release.tag), ` on ${dateOnly(app.release.date)}`)
      : h("span", {}, "No version release. ", link(app.release.url, `Newest is ${app.release.tag}`), ` on ${dateOnly(app.release.date)}`));
    if (app.release && app.release.none) add("Latest release", "None yet");
    if (w) add("Workflows", w.failing.length
      ? h("span", { class: "bad" }, `${w.failing.length} failing of ${w.total}`)
      : h("span", { class: "good" }, `None failing of ${w.total}`));
    if (app.drift) add("Skills", app.drift.measure);
    const st = storesRow(app);
    if (st) add("Stores", st);
    return rows;
  }

  function storesRow(app) {
    const p = app.pulse_data;
    if (p && !p.unreadable) {
      return h("span", {}, storesLine(p), p.stale ? h("span", { class: "bad", text: ` Pulse data is ${p.age_hours == null ? "undated" : plural(Math.floor(p.age_hours / 24), "day", "days") + " old"}.` }) : null);
    }
    if (p && p.unreadable) return h("span", { class: "bad", text: `Pulse could not be read: ${p.unreadable}.` });
    if (app.kind === "app" && app.stores) return "No Pulse yet.";
    return null;
  }

  function fromPulse(app, limit) {
    const p = app.pulse_data;
    if (!p || p.unreadable) return null;
    const to = app.pulse || p.url;
    const rows = [...pulseLines(p), ...(p.needs || []).filter((n) => n.rule !== "inflight").map((n) => n.text)];
    if (!rows.length) return null;
    const shownRows = limit ? rows.slice(0, limit) : rows;
    return h("div", { class: "frompulse" },
      h("h4", {}, to ? link(to, "From Pulse") : "From Pulse"),
      h("ul", {}, shownRows.map((r) => h("li", {}, r)), rows.length > shownRows.length ? h("li", {}, to ? link(to, `${rows.length - shownRows.length} more in Pulse`) : `${rows.length - shownRows.length} more`) : null));
  }

  function facts(app) {
    const dl = h("dl", { class: "facts" });
    for (const [k, v] of factRows(app)) dl.append(h("dt", { text: k }), h("dd", {}, v));
    return dl;
  }

  function links(app) {
    return h("div", { class: "links" },
      link(app.repository_url, "Repository"),
      app.site && link(app.site, "Site"),
      app.pulse && link(app.pulse, "Pulse"),
      storeLinks(app.stores).map((x) => link(x.href, x.label)));
  }

  function card(app) {
    return h("article", { class: "card" },
      h("div", { class: "head" }, h("h3", {}, h("a", { href: `#/app/${app.id}` }, app.name)), h("span", { class: "tag", text: app.kind })),
      app.platforms && app.platforms.length ? h("p", { class: "tag", text: app.platforms.map(platformName).join(", ") }) : null,
      app.github ? facts(app) : h("p", { class: "bad", text: "Could not be read." }),
      fromPulse(app, 5),
      links(app));
  }

  function attentionList(items, emptyText = "Nothing needs attention.") {
    if (!items.length) return emptyText ? h("p", { class: "clear", text: emptyText }) : null;
    return h("ul", { class: "attention" }, items.map((i) =>
      h("li", { class: `sev-${i.severity}` },
        h("a", { class: "app", href: `#/app/${i.app}`, text: i.name }),
        h("span", { text: i.message }))));
  }

  function prRow(p) {
    const state = p.held ? "held" : p.awaiting_claude ? "waiting for Claude" : p.checks === "failing" ? "checks failing" : p.checks === "pending" ? "checks running" : "";
    return h("li", {},
      link(p.url, `${p.repository} #${p.number}`), ` ${p.title}, `,
      `${ago(p.created_at).replace(" ago", "")} old, by ${p.author_kind === "person" ? p.author : p.author_kind}`,
      state ? `, ${state}` : "");
  }

  function pullRequests() {
    const s = pullSummary(data);
    if (!s.total) return h("div", {}, h("h2", { text: "Pull requests" }), h("p", { class: "clear", text: "Nothing is waiting." }));
    const group = (title, rows) => rows.length ? h("div", {}, h("h3", { text: `${title} (${rows.length})` }), h("ul", { class: "prs" }, rows.map(prRow))) : null;
    return h("div", {},
      h("h2", { text: "Pull requests" }),
      h("p", { class: "muted", text: `${plural(s.total, "pull request", "pull requests")} open: ${s.byTier.automatic} automatic, ${s.byTier.claude} for Claude to review, ${s.byTier.owner} for you.` }),
      group("Waiting for a Claude review", s.awaiting),
      group("Held", s.held),
      group("Automatic, stuck on a failing check", s.stuck),
      group("Yours to decide", s.owner));
  }

  function home() {
    const all = attention(data);
    const items = all.filter((i) => i.severity !== "watch");
    const watch = all.filter((i) => i.severity === "watch");
    return h("div", {},
      h("h1", { text: "Fleet" }),
      h("h2", { text: "Needs attention" }),
      attentionList(items),
      watch.length ? h("h2", { text: "Worth watching" }) : null,
      attentionList(watch, ""),
      pullRequests(),
      h("h2", { text: "Every app" }),
      data.apps.length ? h("div", { class: "grid" }, data.apps.map(card)) : empty());
  }

  function empty() {
    return h("p", { class: "muted", text: "No apps are listed yet. Add one to fleet.json." });
  }

  function identifiers(app) {
    const s = app.stores, basis = app.platforms_basis;
    if (!s && !basis) return null;
    const links = storeLinks(s);
    const dl = h("dl", { class: "facts" });
    for (const x of links) dl.append(h("dt", { text: x.label }), h("dd", {}, link(x.href, x.id)));
    if (s && s.apple_bundle_id) dl.append(h("dt", { text: "Bundle identifier" }), h("dd", { text: s.apple_bundle_id }));
    return h("div", {},
      links.length || (s && s.apple_bundle_id) ? h("h2", { text: "Stores" }) : null,
      links.length || (s && s.apple_bundle_id) ? dl : null,
      basis ? h("details", {}, h("summary", { text: "How the platforms were found" }), h("p", { text: basis })) : null);
  }

  function listBlock(title, names, note) {
    if (!names.length) return null;
    return h("details", {}, h("summary", { text: `${title} (${names.length})` }),
      note ? h("p", { class: "muted", text: note }) : null,
      h("ul", {}, names.map((n) => h("li", { text: n }))));
  }

  function detail(id) {
    const app = data.apps.find((a) => a.id === id);
    if (!app) return h("div", {}, h("p", { class: "crumb" }, link("#/", "All apps")), h("h1", { text: "Not in the fleet" }), h("p", { class: "muted", text: "No app has that name." }));
    const items = attention(data).filter((i) => i.app === id);
    const d = app.drift;
    const errs = (data.errors || []).filter((e) => e.app === id);
    return h("div", { class: "detail" },
      h("p", { class: "crumb" }, link("#/", "All apps")),
      h("h1", { text: app.name }),
      app.platforms && app.platforms.length ? h("p", { class: "muted", text: `${app.kind}: ${app.platforms.map(platformName).join(", ")}` }) : h("p", { class: "muted", text: app.kind }),
      links(app),
      items.length ? h("div", {}, h("h2", { text: "Needs attention" }), attentionList(items)) : null,
      h("h2", { text: "Facts" }),
      app.github ? facts(app) : h("p", { class: "bad", text: "Could not be read." }),
      fromPulse(app, 0),
      identifiers(app),
      app.workflows && app.workflows.failing.length ? h("div", {},
        h("h2", { text: "Failing workflows" }),
        h("ul", {}, app.workflows.failing.map((w) => h("li", {}, link(w.url, w.name), ` on ${dateOnly(w.date)}`)))) : null,
      h("h2", { text: "Drift from the template" }),
      d ? drift(app, d) : h("p", { class: "muted", text: app.kind === "template" ? "This is the template." : "Not measured for this entry." }),
      errs.length ? h("div", {}, h("h2", { text: "Could not read" }), h("ul", {}, errs.map((e) => h("li", { text: `${e.source}: ${e.message}` })))) : null);
  }

  function instructionLine(d) {
    if (d.agents_md) return d.claude_imports_agents ? "AGENTS.md holds the instructions, and CLAUDE.md imports it." : "AGENTS.md holds the instructions.";
    if (d.claude_md !== false) return "The instructions are in CLAUDE.md, which Claude Code reads. The template now keeps them in AGENTS.md so other tools read them too.";
    return "Neither AGENTS.md nor CLAUDE.md is present.";
  }

  function upstreamSection(u) {
    const when = (r) => (r.app_date && r.template_date ? `, app ${r.app_date}, template ${r.template_date}` : "");
    const rows = (title, list, note) => list.length ? h("details", { open: title === "Newer in the app" },
      h("summary", { text: `${title} (${list.length})` }),
      note ? h("p", { class: "muted", text: note }) : null,
      h("ul", {}, list.map((r) => h("li", { text: `${r.name}${when(r)}` })))) : null;
    const total = u.newer_in_app.length + u.changed_in_both.length + u.only_in_app.length;
    return h("div", {},
      h("h3", { text: "Could go upstream" }),
      u.history ? null : h("p", { class: "muted", text: "The history of this repository or the template could not be read, so which side is newer is unknown." }),
      total || u.unknown.length ? null : h("p", { class: "clear", text: "Nothing here is newer than the template, and nothing is only here." }),
      rows("Newer in the app", u.newer_in_app, "Changed in the app after the template's copy."),
      rows("Changed in both", u.changed_in_both, "Each side changed it; merge by hand, keeping both."),
      u.only_in_app.length ? h("details", {}, h("summary", { text: `Only in the app (${u.only_in_app.length})` }),
        h("ul", {}, u.only_in_app.map((r) => h("li", {}, h("strong", { text: r.name }), r.description ? ` ${r.description}` : "")))) : null,
      rows("Newer in the template", u.newer_in_template, "The app's copy is behind; the sync brings it up to date."),
      rows("Unknown", u.unknown, "Which side is newer could not be told."));
  }

  function drift(app, d) {
    const s = d.skills, sh = d.shared;
    const plugin = app.kind === "plugin";
    const takes = takesPlugins(app);
    const sharedLine = (label, x) => `${label}: ${x.same} of ${x.in_both} shared files match`;
    return h("div", {},
      h("p", { class: "measure", text: d.measure }),
      app.kind === "app" ? h("p", { class: d.agents_md ? "good" : "muted", text: instructionLine(d) }) : null,
      h("p", { class: "muted", text: [sharedLine("Tools", sh.tools), sharedLine("Docs", sh.docs), sharedLine("Workflows", sh.workflows)].join(". ") + "." }),
      listBlock("Owner's skills that differ", s.differs, "The text is not the same as the template's."),
      takes ? null : listBlock(plugin ? "Owner's skills not packaged" : "Owner's skills missing here", s.missing),
      takes ? listBlock("Copies that shadow the plugin", s.shadows || [], "The plugin also provides these, and this app's copy differs, so the copy is the one Claude reads here.") : null,
      s.outside && !plugin ? listBlock("Outside skills that differ", s.outside.differs, "Written by other people; the template keeps reviewed copies.") : null,
      s.outside && !plugin && !takes ? listBlock("Outside skills missing here", s.outside.missing) : null,
      s.upstream ? upstreamSection(s.upstream) : listBlock("Skills only here", s.only_in_app, "The template does not have these."),
      listBlock("Tools that differ", sh.tools.differs),
      listBlock("Docs that differ", sh.docs.differs),
      listBlock("Workflows that differ", sh.workflows.differs));
  }

  function showError(msg) {
    main.replaceChildren(h("div", { class: "banner err" }, msg,
      h("button", { type: "button", onclick: load }, "Try again")));
  }

  function route() {
    if (!data) return;
    const m = location.hash.match(/^#\/app\/([\w-]+)/);
    main.replaceChildren(banners(), m ? detail(m[1]) : home());
    document.title = m ? `${(data.apps.find((a) => a.id === m[1]) || {}).name || "hsFleet"} - hsFleet` : "hsFleet";
    window.scrollTo(0, 0);
  }

  function banners() {
    const st = staleness(data);
    const box = h("div", {});
    if (st.stale) box.append(h("div", { class: "banner warn", text: st.days == null ? "This data has no collection time." : `This data is ${plural(st.days, "day", "days")} old. The twice-daily collection may have stopped.` }));
    const whole = (data.errors || []).filter((e) => !data.apps.some((a) => a.id === e.app));
    if (whole.length) box.append(h("div", { class: "banner warn", text: `Could not read: ${whole.map((e) => `${e.source} (${e.message})`).join("; ")}` }));
    return box;
  }

  async function load() {
    main.replaceChildren(h("p", { class: "muted", text: "Loading the fleet." }));
    try {
      const r = await fetch("data/fleet.json", { cache: "no-cache" });
      if (!r.ok) throw new Error(`the data file answered ${r.status}`);
      data = await r.json();
      if (!Array.isArray(data.apps)) throw new Error("the data file has no apps");
    } catch (e) {
      showError(`The fleet data could not be loaded: ${e.message}.`);
      return;
    }
    collectedEl.textContent = data.collected_at ? `Collected ${when(data.collected_at)}` : "";
    route();
  }

  window.addEventListener("hashchange", route);
  load();
})();
