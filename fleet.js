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

/* One plain line for an app's shared files against the template's main, from its sync plan. */
function syncLine(sync) {
  if (!sync) return null;
  const n = sync.behind_count || 0;
  const head = n ? `Behind by ${plural(n, "file", "files")}.` : "Current.";
  const st = sync.stamp && sync.stamp.commit ? `Last sync: template ${sync.stamp.commit.slice(0, 9)}${sync.stamp.date ? ", " + sync.stamp.date : ""}.` : "Never synced.";
  const own = sync.edited_count ? ` ${plural(sync.edited_count, "synced file is", "synced files are")} the app's own edits and left alone.` : "";
  const only = sync.updates_only ? " Updates only: a file the app lacks is not added." : "";
  return `${head}${only} ${st}${own}`;
}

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
    id: "files-behind", scope: "fleet", severity: "watch",
    items(app) {
      const s = app.sync;
      if (!s || !s.files) return null;
      const list = [...s.files, ...(s.accepted || []).map((path) => ({ path }))];
      return list.length ? list : null;
    },
    say: (list, app) => {
      const n = Math.max(list.length, app.sync.behind_count || 0);
      return `${plural(n, "shared file is", "shared files are")} behind the template; the sync pull request brings ${n === 1 ? "it" : "them"} up to date.`;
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
  {
    id: "public-surfaces", scope: "product", severity: "watch",
    test(app, ctx) {
      const q = surfaceFacts(app, ctx.data, ctx.now).quiet;
      if (!q.length) return null;
      return q.length === 1 ? q[0] : `${q[0]} ${plural(q.length - 1, "more thing", "more things")} on its page.`;
    },
  },
  {
    id: "release-unannounced", scope: "product", severity: "watch",
    test(app) {
      const u = unannouncedRelease(app);
      if (!u.length) return null;
      const v = u[0];
      return `${v.version} is live${v.platforms.length ? " on " + joinList(v.platforms.slice(0, 3)) : ""} and not yet announced.`;
    },
  },
];

/* Public pages: what the collector read, sorted by whether a person could be stranded or a store could
   reject (`strand`, which reaches Needs you) or not (`quiet`, one line in Worth watching). A page the
   collector could not check is neither: the app's page says "could not check". The fleet writes no
   policy sentence; each line says what a page returned and links nothing it does not host. */
const KIND_WORDS = { support: "support page", privacy: "privacy page", terms: "terms page", takedown: "takedown page", refunds: "refunds page", delete_account: "account deletion page" };
const kindWord = (k) => KIND_WORDS[k] || `${String(k).replace(/_/g, " ")} page`;
const openPr = (data, ref) => !!ref && (data.pull_requests || []).some((p) => p.repository === ref.repository && p.number === ref.number);
const YEAR_DAYS = 365;
const joinList = (l) => (l.length < 3 ? l.join(" and ") : `${l.slice(0, -1).join(", ")}, and ${l[l.length - 1]}`);

function surfaceFacts(app, data, now = new Date()) {
  const s = app.surfaces;
  const out = { strand: [], quiet: [] };
  if (!s) return out;
  const pending = (s.pull_requests || []).filter((r) => openPr(data, r));
  const prWords = pending.length ? `pull request ${pending.map((r) => r.number).join(" and ")}` : null;
  for (const pg of s.pages || []) {
    if (pg.status === "not_found" && !openPr(data, pg.planned_in)) {
      out.strand.push({ text: `The ${kindWord(pg.kind)} at ${pg.url.replace(/^https:\/\//, "")} returns 404.`, url: pg.url });
    }
  }
  const st = s.store;
  if (st && st.support_status === "not_found") {
    out.strand.push({ text: `The App Store support link, ${st.support_url.replace(/^https:\/\//, "")}, returns 404.`, url: st.support_url });
  }
  for (const a of s.addresses || []) {
    if (a.live && a.mx === false && !a.personal) out.strand.push({ text: `A live page shows ${a.address}, and ${a.domain} has no mail route.`, url: null });
  }
  const d = s.deletion;
  if (d && d.required) {
    const host = d.page && (s.pages || []).find((p) => p.kind === d.page);
    if (!d.in_app && !d.page) out.strand.push({ text: "Account deletion has no route, in the app or on a page.", url: null });
    else if (host && host.status === "ok" && d.names_deletion === false) out.strand.push({ text: `The ${kindWord(d.page)} does not mention deleting an account.`, url: host.url });
    else if (d.in_app && !d.page) out.quiet.push("Account deletion is only inside the app; there is no page for it on the web.");
  }
  const support = s.support_address;
  const planned = (s.addresses || []).find((a) => !a.live && a.address === support);
  if (planned && planned.mx === false) {
    out.quiet.push(prWords ? `${support}, named in ${prWords}, has no mail route yet.` : `${support} is the support address and has no mail route yet.`);
  }
  if (st && st.support_status === "ok" && st.points_at_support === false) {
    out.quiet.push(`The App Store support link goes to ${st.support_url.replace(/^https:\/\//, "")}, not the support page.`);
  }
  if (!pending.length) {
    for (const pg of s.pages || []) {
      if (pg.status === "ok" && pg.updated_on && days(pg.updated_on, now) > YEAR_DAYS) out.quiet.push(`The ${kindWord(pg.kind)} says it was updated ${pg.updated}.`);
    }
    // A privacy page may name its own address on purpose, so only the other pages are compared.
    const live = (s.addresses || []).filter((a) => a.live && a.kinds.some((k) => k !== "privacy"));
    const shown = new Set(live.filter((a) => !a.personal).map((a) => a.address));
    const personal = live.filter((a) => a.personal).reduce((n, a) => n + a.count, 0);
    const kind = personal ? (personal === 1 ? "a personal address" : `${personal} personal addresses`) : null;
    if (kind) out.quiet.push(support && !shown.has(support) ? `Its pages show ${kind}, and not ${support}.` : `Its pages show ${kind}.`);
    else if (support && shown.size && !shown.has(support)) out.quiet.push(`Its pages show ${plural(shown.size, "address", "addresses")}, and not ${support}.`);
    else if (shown.size > 1) out.quiet.push(`Its pages show ${shown.size} different addresses.`);
  }
  return out;
}

/* Released and live in a store, with no row in PROMOTION.md's Announced table and no "not announced, on
   purpose" line. Announcing is the owner's choice, so this is only ever quiet. */
function unannouncedRelease(app) {
  const p = app.promotion;
  return p && p.unannounced && p.unannounced.length ? p.unannounced : [];
}

/* Rollouts: issues in the fleet repository, one box per app. */
function rolloutsBehind(app, data) {
  return (data.rollouts || []).filter((r) => r.state === "open" && r.items.some((i) => i.app === app.id && !i.done));
}

/* Differences kept on purpose (fleet.json "accepted"). An entry names an app and a rule, and,
   when it lists items, only those items are hidden: a new one beside them still shows. An
   entry whose items no longer appear is reported as no longer needed. */
function evaluate(data, now, thresholds) {
  const out = [], seen = [];
  const accepted = data.accepted || [];
  for (const app of data.apps || []) {
    const errors = (data.errors || []).filter((e) => e.app === app.id);
    const ctx = { now, errors, thresholds, data };
    for (const rule of RULES) {
      let message = null, list = null;
      if (rule.items) {
        list = rule.items(app, ctx);
        if (!list) continue;
        const mine = accepted.filter((a) => a.app === app.id && a.rule === rule.id);
        for (const a of mine) {
          const key = (x) => (typeof x === "string" ? x : x && (x.name || x.platform || x.path));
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
      if (s.class === "stop") out.push({ kind: "pulse", prio: 1, text: `${s.store} ${words(s.state)} ${shown(s.version) || ""} for ${s.platform}.`.replace(/\s+/g, " "), quoted: false, source: pulseSrc });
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
  for (const app of data.apps || []) {
    for (const f of surfaceFacts(app, data, now).strand) {
      add(app.id, { kind: "surface", text: f.text, quoted: false, source: { label: "Public pages", url: `#/app/${app.id}` }, live: true, rank: 1.5 });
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

if (typeof module !== "undefined") module.exports = { surfaceFacts, unannouncedRelease, rolloutsBehind, currentWeek, usageThisWeek, candidates, nextFor, needsYou, dueOrder, dueScore, DUE, barScale, promptFor, featuresFor, acceptedReport, evaluate, fmtTime, fmtDay, fmtDayTime, shortDay, nothingKnown, storesLine, pulseLines, takesPlugins, syncLine, upstreamSummary, pullSummary, TIER_NAMES, RULES, THRESHOLDS, attention, staleness, versionLike, versionTag, commitCount, storeLinks, platformName };

/* ------------------------------------------------------------------ page */

if (typeof document !== "undefined") (function () {
  const main = document.getElementById("main");
  const weekEl = document.getElementById("weekline");
  const usageEl = document.getElementById("usageline");
  const tabsEl = document.getElementById("tabs");
  let data = null;
  let usage = { state: "none", doc: null };

  const VIEWS = [
    { id: "now", label: "Now", path: "#/", test: (h) => h === "" || h === "#/" || h === "#" },
    { id: "work", label: "Agent work", path: "#/work", test: (h) => /^#\/work(\/|$)/.test(h) },
    { id: "apps", label: "Apps", path: "#/apps", test: (h) => /^#\/apps?(\/|$)/.test(h) },
    { id: "prs", label: "Pull requests", path: "#/prs", test: (h) => /^#\/prs$/.test(h) },
    { id: "template", label: "Template", path: "#/template", test: (h) => /^#\/template$/.test(h) },
  ];
  const tz = () => (data && data.week_config && data.week_config.time_zone) || TZ;

  function h(tag, props, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (v == null || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "text") el.textContent = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat(Infinity)) {
      if (kid == null || kid === false) continue;
      el.append(kid.nodeType ? kid : document.createTextNode(kid));
    }
    return el;
  }
  const svgEl = (tag, attrs, ...kids) => {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attrs || {})) el.setAttribute(k, v);
    for (const kid of kids) if (kid) el.append(kid);
    return el;
  };
  const link = (href, text, cls) => h("a", { href, class: cls, target: href && href.startsWith("http") ? "_blank" : null, rel: "noopener" }, text);

  function ago(iso) {
    if (!iso) return "unknown";
    const mins = Math.round((Date.now() - new Date(iso)) / 60000);
    if (mins < 60) return plural(Math.max(mins, 1), "minute", "minutes") + " ago";
    if (mins < 2880) return plural(Math.round(mins / 60), "hour", "hours") + " ago";
    return plural(Math.round(mins / 1440), "day", "days") + " ago";
  }
  const dateOnly = (iso) => new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: tz() });
  const todayLocal = () => new Date().toLocaleDateString("en-CA", { timeZone: tz() });
  const srcLink = (s) => (s && s.url ? link(s.url, s.label) : s ? s.label : null);

  /* ----------------------------------------------------------- header and tabs */

  function weekLine() {
    const w = currentWeek(data);
    const parts = [];
    if (w) parts.push(`This week, ${fmtWeekday(w.start, tz())} ${fmtDayTime(w.start, tz())} to ${fmtWeekday(w.end, tz())} ${fmtDayTime(w.end, tz())}`);
    if (data.collected_at) parts.push(`Collected ${localDate(data.collected_at, tz()) === todayLocal() ? "" : fmtDay(data.collected_at, tz()) + ", "}${fmtTime(data.collected_at, tz())}`);
    weekEl.textContent = parts.join(" · ");
    if (data.digest) weekEl.append(" · ", link(data.digest.url, "This week's digest"));
  }

  function usageLine() {
    usageEl.replaceChildren();
    if (usage.state === "error") { usageEl.append(usage.message); return; }
    const u = usage.state === "ok" ? usageThisWeek(usage.doc, data) : null;
    if (!u) { usageEl.append("No reading yet this week."); return; }
    const pct = Math.round(u.percent);
    const reset = `${fmtWeekday(u.resetsAt, tz())} ${fmtTime(u.resetsAt, tz())}`;
    usageEl.append(h("strong", { text: `${pct}% of the week used` }), `, resets ${reset}. `,
      h("span", { class: "muted" }, `Read ${localDate(u.readAt, tz()) === todayLocal() ? "" : fmtDay(u.readAt, tz()) + ", "}${fmtTime(u.readAt, tz())}. `));
    if (u.series.length > 1) usageEl.append(spark(u.series));
  }

  function spark(series) {
    const W = 96, H = 18;
    const pts = series.map((r, i) => `${(i / (series.length - 1)) * (W - 4) + 2},${H - 2 - (Math.min(r.percent, 100) / 100) * (H - 4)}`).join(" ");
    const label = `Readings this week: ${series.map((r) => Math.round(r.percent) + "%").join(", ")}`;
    return svgEl("svg", { class: "spark", width: W, height: H, viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": label },
      svgEl("title", {}, document.createTextNode(label)),
      svgEl("polyline", { points: pts, fill: "none", stroke: "currentColor", "stroke-width": 1.5, "stroke-linejoin": "round", "stroke-linecap": "round" }));
  }

  function tabs(active) {
    tabsEl.replaceChildren(...VIEWS.map((v) => h("a", { href: v.path, class: v.id === active ? "on" : null, "aria-current": v.id === active ? "page" : null }, v.label)));
  }

  /* ------------------------------------------------------------------- pieces */

  function bars(app, scale) {
    const w = app.work;
    if (!w) return h("span", { class: "bad small", text: "Could not read commits." });
    const hrs = w.weeks.map((x) => x.hours);
    const bw = 8, gap = 3, H = 28;
    const label = `Hours with agent commits, oldest week first: ${hrs.join(", ")}`;
    const svg = svgEl("svg", { class: "bars", width: hrs.length * (bw + gap) - gap, height: H, viewBox: `0 0 ${hrs.length * (bw + gap) - gap} ${H}`, role: "img", "aria-label": label },
      svgEl("title", {}, document.createTextNode(label)),
      ...hrs.map((n, i) => {
        const bh = n ? Math.max(2, Math.round((n / scale) * H)) : 1;
        return svgEl("rect", { x: i * (bw + gap), y: H - bh, width: bw, height: bh, class: i === hrs.length - 1 ? "bar now" : "bar" });
      }));
    return svg;
  }

  const hoursLabel = (app) => (app.work ? `${plural(app.work.weeks[app.work.weeks.length - 1].hours, "hour", "hours")} this week` : "");

  const dialogHost = () => document.getElementById("promptdialog") || document.body.appendChild(h("dialog", { id: "promptdialog" }));

  function copyButton(app, next, unverified) {
    const btn = h("button", { type: "button", class: "copy" }, "Copy prompt");
    btn.addEventListener("click", async () => {
      const text = promptFor(app, next, { unverified, today: todayLocal() });
      try {
        await navigator.clipboard.writeText(text);
        btn.textContent = "Copied";
        setTimeout(() => (btn.textContent = "Copy prompt"), 2000);
      } catch (e) {
        const dlg = dialogHost();
        const ta = h("textarea", { readonly: true, rows: 14, "aria-label": "Prompt to copy" }, text);
        dlg.replaceChildren(h("p", { text: "The clipboard was refused. Select this text and copy it." }), ta,
          h("form", { method: "dialog" }, h("button", { text: "Close" })));
        dlg.showModal();
        ta.select();
      }
    });
    return btn;
  }

  function quoteBlock(item, clamp) {
    return h("p", { class: `quote${clamp ? " clamp" : ""}`, text: item.quoted ? `“${item.text}”` : item.text });
  }

  function sourceLine(item, extra) {
    const bits = [srcLink(item.source)];
    if (item.verified) bits.push(`verified ${shortDay(item.verified)}`);
    else if (item.dated) bits.push(h("span", { class: days(item.dated, new Date()) > THRESHOLDS.oldNextDays ? "old" : null }, `dated ${shortDay(item.dated)}`));
    return h("p", { class: "source muted" }, bits.flatMap((b, i) => (i ? [" · ", b] : [b])), extra || null);
  }

  /* ---------------------------------------------------------------------- Now */

  function needsYouBlock() {
    const n = needsYou(data);
    const checked = `Checked pull requests, Pulse, and ${plural((data.apps || []).filter(isActiveApp).length, "app's notes", "apps' notes")}.`;
    const ul = h("div", { class: "rows needs" });
    for (const r of n.rows) {
      r.items.forEach((item, i) => ul.append(h("div", { class: "row" },
        h("h3", { class: "who" }, i === 0 ? link(`#/app/${r.app}`, r.name) : ""),
        h("div", { class: "what" }, quoteBlock(item, true), sourceLine(item)))));
    }
    return h("section", {},
      h("h2", { text: "Needs you" }),
      h("p", { class: "lede muted", text: "Only what an agent cannot do, and only what is confirmed." }),
      n.rows.length ? ul : h("div", {}, h("p", { class: "clear", text: "Nothing is waiting for you." }), h("p", { class: "muted small", text: checked })),
      n.unverifiedCount ? h("p", { class: "muted small" },
        `${plural(n.unverifiedCount, "note says", "notes say")} something waits on you, in ${plural(n.unverifiedApps, "app", "apps")}, with no recent Verified date. Each app's page lists them.`) : null);
  }

  function nextRows() {
    const order = dueOrder(data);
    const scale = barScale(data);
    const need = needsYou(data);
    const out = h("div", { class: "rows next" });
    for (const { app, due } of order) {
      const nx = nextFor(app, data);
      const item = nx.first || { text: nx.none.text, quoted: false, source: nx.none.source };
      const row = h("div", { class: "row" },
        h("div", { class: "who" },
          h("h3", {}, link(`#/app/${app.id}`, app.name)),
          h("span", { class: "muted small", text: due.none ? "no agent work in 5 weeks" : daysAgoWords(due.days) })),
        h("div", { class: "what" }, quoteBlock(item, false), nx.first || item.source ? sourceLine(item, due.reasons.length ? [h("span", { class: "plus" }, ` · plus ${due.reasons.join(", ")}`)] : null) : null),
        h("div", { class: "meter" }, bars(app, scale), h("span", { class: "muted small", text: hoursLabel(app) })),
        h("div", { class: "act" }, copyButton(app, nx, need.unverified[app.id])));
      out.append(row);
    }
    return out;
  }

  function sessionLine(app, s, week) {
    return h("div", { class: "line" },
      h("strong", { text: app.name }), " · ", link(s.url, s.name), " ",
      h("span", { class: "muted" }, `${plural(s.commits, "commit", "commits")} · ${fmtDayTime(s.first, tz())} to ${fmtDayTime(s.last, tz())}`
        + (s.also_in && s.also_in.length ? ` · also in ${s.also_in.map((id) => (data.apps.find((a) => a.id === id) || {}).name || id).join(", ")}` : "")));
  }

  function weekSessions(wi) {
    const lines = [];
    for (const app of data.apps) {
      const wk = app.work && app.work.weeks[wi];
      if (!wk) continue;
      for (const s of wk.sessions) lines.push({ app, s, t: s.last });
    }
    return lines.sort((a, b) => (a.t < b.t ? 1 : -1));
  }

  function upkeepIn(wi) {
    const w = data.weeks[wi];
    return (data.upkeep || []).filter((u) => u.merged >= w.start && u.merged < w.end);
  }

  function upkeepLine(list) {
    const repos = [...new Set(list.map((u) => u.repository.split("/")[1]))];
    return h("div", { class: "line" }, h("strong", { text: "Fleet upkeep" }), " · ",
      `${plural(list.length, "pull request", "pull requests")} in ${repos.join(", ")}: `,
      list.slice(0, 3).map((u, i) => [i ? "; " : "", link(u.url, u.title)]), list.length > 3 ? `; and ${list.length - 3} more` : "", " ",
      h("span", { class: "muted", text: "not counted as app work" }));
  }

  function workBlock() {
    const wi = data.weeks.length - 1;
    const sess = weekSessions(wi);
    const up = upkeepIn(wi);
    const nolink = data.apps.flatMap((app) => ((app.work && app.work.weeks[wi].no_session_link) || []).map((x) => ({ app, ...x })));
    const body = h("div", { class: "lines" });
    for (const x of sess.slice(0, 8)) body.append(sessionLine(x.app, x.s));
    if (sess.length > 8) body.append(h("div", { class: "line muted" }, `${sess.length - 8} more sessions this week.`));
    for (const x of nolink) body.append(h("div", { class: "line" }, h("strong", { text: x.app.name }), " · ", `${plural(x.commits, "commit", "commits")} by Claude with no session link, ${shortDay(x.day)}`));
    if (up.length) body.append(upkeepLine(up));
    return h("section", {},
      h("h2", { text: "Agent work this week" }),
      sess.length || nolink.length || up.length ? body : h("p", { class: "muted", text: "No agent work this week." }),
      h("p", { class: "small" }, link("#/work", "Every session, pull request, and run")));
  }

  function watchRows() {
    const ev = evaluate(data, new Date(), THRESHOLDS);
    const keep = ["quiet-branch", "pulse-stale", "pulse-unreadable", "release-behind", "unreadable", "old-next-line", "store-review-waiting", "public-surfaces", "release-unannounced"];
    return ev.shown.filter((i) => i.scope === "product" && keep.includes(i.rule));
  }

  function watchBlock() {
    const rows = watchRows();
    const ar = acceptedReport(data);
    return h("section", {},
      h("h2", { text: "Worth watching" }),
      rows.length ? h("div", { class: "lines" }, rows.map((i) => h("div", { class: "line" }, h("strong", {}, link(`#/app/${i.app}`, i.name)), " ", h("span", { class: "muted", text: i.message })))) : h("p", { class: "muted", text: "Nothing to watch." }),
      ar.entries.length ? h("p", { class: "small" }, link("#/template", `Accepted on purpose (${ar.entries.length})`)) : null);
  }

  function viewNow() {
    if (!data.apps.length) return h("p", { class: "muted", text: "No apps in fleet.json." });
    return h("div", {}, needsYouBlock(),
      h("section", {}, h("h2", { text: "Next for each app" }),
        h("p", { class: "lede muted", text: DUE.rule }),
        h("p", { class: "muted small", text: "Bars are hours with an agent commit, five weeks, oldest first. A proxy: tokens are not in git." }),
        nextRows()),
      workBlock(), watchBlock());
  }

  /* --------------------------------------------------------------- Agent work */

  function weekTitle(w) {
    return `${fmtWeekday(w.start, tz())} ${fmtDay(w.start, tz())} to ${fmtWeekday(w.end, tz())} ${fmtDay(w.end, tz())}`;
  }

  function viewWork(arg) {
    const ws = data.weeks;
    let wi = ws.length - 1;
    if (arg) {
      const i = ws.findIndex((w) => localDate(w.start, tz()) === arg);
      if (i >= 0) wi = i;
    }
    const w = ws[wi];
    const nav = h("p", { class: "weeknav" },
      wi > 0 ? link(`#/work/${localDate(ws[wi - 1].start, tz())}`, "← Earlier") : h("span", { class: "muted", text: "← Earlier" }), " ",
      h("strong", { text: weekTitle(w) }), " ",
      wi < ws.length - 1 ? link(wi + 1 === ws.length - 1 ? "#/work" : `#/work/${localDate(ws[wi + 1].start, tz())}`, "Later →") : h("span", { class: "muted", text: "Later →" }));
    const rows = h("div", { class: "rows work" });
    const quiet = [];
    for (const app of data.apps) {
      const wk = app.work && app.work.weeks[wi];
      if (!app.work) { rows.append(h("div", { class: "row" }, h("h3", { class: "who" }, link(`#/app/${app.id}`, app.name)), h("p", { class: "bad small", text: "Could not read commits." }))); continue; }
      if (!wk.agent_commits && !wk.sessions.length && !wk.ticks && !wk.automated_commits && !wk.other_commits && !wk.upkeep_commits) { quiet.push(app.name); continue; }
      const prm = wk.prs_merged;
      const facts = [
        plural(wk.sessions.length, "session", "sessions"), plural(wk.agent_commits, "commit", "commits"),
        plural(wk.hours, "hour", "hours") + " with commits",
        `${plural(prm.agent, "pull request", "pull requests")} merged by an agent`,
        `${wk.automated_commits} automated ${wk.automated_commits === 1 ? "commit" : "commits"}`,
        `${plural(wk.ticks, "loop tick", "loop ticks")}`,
      ];
      if (wk.other_commits) facts.push(`${plural(wk.other_commits, "other commit", "other commits")}`);
      rows.append(h("div", { class: "row" },
        h("h3", { class: "who" }, link(`#/app/${app.id}`, app.name)),
        h("div", { class: "what" },
          h("p", { class: "muted small", text: facts.join(" · ") }),
          h("div", { class: "lines" },
            wk.sessions.map((s) => h("div", { class: "line" }, link(s.url, s.name), " ", h("span", { class: "muted" }, `${plural(s.commits, "commit", "commits")} · ${fmtDayTime(s.first, tz())} to ${fmtDayTime(s.last, tz())}${s.also_in.length ? " · also in " + s.also_in.map((id) => (data.apps.find((a) => a.id === id) || {}).name || id).join(", ") : ""}`))),
            wk.no_session_link.map((x) => h("div", { class: "line muted" }, `${plural(x.commits, "commit", "commits")} by Claude with no session link, ${shortDay(x.day)}`))))));
    }
    const up = upkeepIn(wi);
    const runs = ((data.fleet && data.fleet.scheduled_runs) || []).filter((r) => r.when >= w.start && r.when < w.end);
    const ticks = ((data.fleet && data.fleet.ticks) || []).filter((d) => d >= localDate(w.start, tz()) && d < localDate(w.end, tz()));
    return h("div", {},
      h("h1", { text: "Agent work" }), nav,
      h("p", { class: "muted small", text: "From commit trailers, merged pull requests, loop logs, and scheduled runs. Tokens are not in git, so hours with an agent commit stand in for use." }),
      rows.children.length ? rows : h("p", { class: "muted", text: "No agent work in this week." }),
      quiet.length ? h("p", { class: "muted small", text: `No work this week: ${quiet.join(", ")}.` }) : null,
      h("h2", { text: "Fleet upkeep" }),
      up.length ? h("div", { class: "lines" }, up.map((u) => h("div", { class: "line" }, link(u.url, `${u.repository.split("/")[1]} #${u.number}`), ` ${u.title} `, h("span", { class: "muted", text: `merged ${fmtDayTime(u.merged, tz())}` })))) : h("p", { class: "muted", text: "No upkeep pull requests this week." }),
      h("h2", { text: "Scheduled runs and fleet loop" }),
      h("p", { class: "muted", text: `${plural(ticks.length, "fleet loop tick", "fleet loop ticks")} this week.` }),
      runs.length ? h("div", { class: "lines" }, runs.map((r) => h("div", { class: "line" }, `${fmtDayTime(r.when, tz())} · ${r.task}: ${r.outcome}`))) : h("p", { class: "muted", text: "No scheduled runs this week." }),
      data.fleet && data.fleet.unparsed && data.fleet.unparsed.length ? h("p", { class: "bad small", text: `${plural(data.fleet.unparsed.length, "line", "lines")} of reviews/LOG.md could not be read.` }) : null);
  }

  /* -------------------------------------------------------------------- Apps */

  function viewApps() {
    if (!data.apps.length) return h("div", {}, h("h1", { text: "Apps" }), h("p", { class: "muted", text: "No apps in fleet.json." }));
    const scale = barScale(data);
    const rows = h("div", { class: "rows apps" });
    for (const app of data.apps) {
      const s = daysSinceAgent(app, new Date());
      const pl = app.platforms && app.platforms.length ? app.platforms.map(platformName).join(", ") : app.kind;
      rows.append(h("div", { class: "row" },
        h("div", { class: "who" }, h("h3", {}, link(`#/app/${app.id}`, app.name)), h("span", { class: "muted small", text: app.kind })),
        h("div", { class: "what" }, h("p", { class: "muted small", text: pl }),
          h("p", { class: "small", text: [app.version && app.version.version ? `Version ${app.version.version}` : null, app.work ? (s.none ? "No agent work in 5 weeks" : `Agent work ${daysAgoWords(s.days)}`) : null].filter(Boolean).join(" · ") })),
        h("div", { class: "meter" }, bars(app, scale), h("span", { class: "muted small", text: hoursLabel(app) }))));
    }
    return h("div", {}, h("h1", { text: "Apps" }), rows);
  }

  function featureList(title, list, render) {
    if (!list.length) return null;
    const first = list.slice(0, 8), more = list.length - first.length;
    return h("div", { class: "feat" }, h("h3", { text: title }),
      h("ul", {}, first.map(render), more ? h("li", { class: "muted", text: `${more} more in the source.` }) : null));
  }

  function appHasPlanned(f) { return f.parity.length || f.questions.length || f.reviews.length || f.issues.length; }

  function detail(id) {
    const app = data.apps.find((a) => a.id === id);
    if (!app) return h("div", {}, h("p", { class: "crumb" }, link("#/apps", "Apps")), h("h1", { text: "Not in the fleet" }), h("p", { class: "muted", text: "No app has that name." }));
    const nx = nextFor(app, data);
    const need = needsYou(data);
    const mine = need.rows.find((r) => r.app === id);
    const unv = need.unverified[id] || [];
    const f = featuresFor(app);
    const errs = (data.errors || []).filter((e) => e.app === id);
    const d = app.drift;
    const scale = barScale(data);
    const items = attention(data).filter((i) => i.app === id && (i.scope === "product" || i.scope === "fact"));
    const nextRows = [nx.first, ...nx.others].filter(Boolean);
    return h("div", { class: "detail" },
      h("p", { class: "crumb" }, link("#/apps", "Apps")),
      h("div", { class: "dhead" }, h("h1", { text: app.name }), copyButton(app, nx, unv)),
      h("p", { class: "muted", text: [app.platforms && app.platforms.length ? app.platforms.map(platformName).join(", ") : app.kind, app.local_dir ? `Local folder ~/Documents/GitHub/${app.local_dir}` : null].filter(Boolean).join(" · ") }),
      links(app),
      h("h2", { text: "Next" }),
      nextRows.length ? h("div", { class: "lines" }, nextRows.map((c) => h("div", { class: "line block" }, quoteBlock(c, false), sourceLine(c)))) : h("p", { class: "muted", text: nx.none.text }),
      h("h2", { text: "Needs you" }),
      mine ? h("div", { class: "lines" }, mine.items.map((c) => h("div", { class: "line block" }, quoteBlock(c, false), sourceLine(c)))) : h("p", { class: "muted", text: "Nothing confirmed is waiting for you." }),
      unv.length ? h("details", {}, h("summary", { text: `${plural(unv.length, "unverified note", "unverified notes")}` }),
        h("p", { class: "muted small", text: "These lines say something waits on you. None has a Verified date from the last 14 days, so none is shown as waiting. The copied prompt starts by checking them." }),
        h("ul", { class: "plain" }, unv.slice(0, 40).map((o) => h("li", {}, `“${o.text}” `, srcLink(o.source), o.dated ? h("span", { class: "muted", text: ` · dated ${shortDay(o.dated)}` }) : null)),
          unv.length > 40 ? h("li", { class: "muted", text: `${unv.length - 40} more in the source.` }) : null)) : null,
      items.length ? h("div", {}, h("h2", { text: "Worth watching" }), attentionList(items, "")) : null,
      h("h2", { text: "Features to consider" }),
      appHasPlanned(f) || f.declined ? h("div", {},
        featureList("Planned in the parity file", f.parity, (r) => h("li", {}, srcLink({ label: r.text, url: r.source.url }))),
        featureList("Open questions", f.questions, (q) => h("li", {}, `“${q.text}” `, srcLink(q.source))),
        featureList("From reviews", f.reviews, (r) => h("li", {}, r.text, " ", r.source.url ? link(r.source.url, "Pulse") : null)),
        featureList("Open issues", f.issues, (i) => h("li", {}, link(i.source.url, i.text), h("span", { class: "muted", text: ` · ${ago(i.created_at).replace(" ago", "")} old, opened by ${i.opened_by === "person" ? "a person" : i.opened_by === "form" ? "a form" : "a bot"}` }))),
        f.underWay ? h("p", { class: "muted small", text: `${plural(f.underWay, "cell is", "cells are")} built and not yet verified; they are counted, not listed.` }) : null,
        f.declined ? h("p", { class: "muted small", text: `${plural(f.declined, "idea", "ideas")} declined on purpose.` }) : null) : h("p", { class: "muted", text: "None found in its parity file, questions, reviews, or issues." }),
      rolloutsBlock(app),
      promotionBlock(app),
      h("h2", { text: "Five weeks of work" }),
      app.work ? workWeeks(app, scale) : h("p", { class: "bad", text: "Could not read commits." }),
      surfacesBlock(app),
      h("h2", { text: "Facts" }),
      app.github ? facts(app) : h("p", { class: "bad", text: "Could not be read." }),
      fromPulse(app, 0),
      identifiers(app),
      app.workflows && app.workflows.failing.length ? h("div", {}, h("h2", { text: "Failing workflows" }),
        h("ul", {}, app.workflows.failing.map((w) => h("li", {}, link(w.url, w.name), ` on ${dateOnly(w.date)}`)))) : null,
      d ? h("div", {}, h("h2", { text: "Skills and drift" }), drift(app, d)) : null,
      app.next && app.next.found && app.next.found.length ? h("details", {}, h("summary", { text: "Notes read" }),
        h("ul", { class: "plain" }, app.next.found.map((x) => h("li", {}, `${x.file}, ${x.section}: ${x.role}, ${x.open} open`)))) : null,
      errs.length ? h("div", {}, h("h2", { text: "Could not read" }), h("ul", {}, errs.map((e) => h("li", { text: `${e.source}: ${e.message}` })))) : null);
  }

  function workWeeks(app, scale) {
    const t = h("div", { class: "weekstable" });
    app.work.weeks.forEach((wk, i) => {
      const w = data.weeks[i];
      t.append(h("div", { class: "wrow" },
        h("span", { class: "muted", text: `${fmtDay(w.start, tz())}` + (i === app.work.weeks.length - 1 ? " (this week)" : "") }),
        h("span", { text: `${plural(wk.hours, "hour", "hours")} · ${plural(wk.sessions.length, "session", "sessions")} · ${plural(wk.agent_commits, "agent commit", "agent commits")}` + (wk.automated_commits ? ` · ${wk.automated_commits} automated` : "") })));
    });
    return h("div", {}, bars(app, scale), t, app.work.history === false ? h("p", { class: "muted small", text: "Only the newest commit could be read, so these counts are low." }) : null);
  }

  /* --------------------------------------------------------- shared old pieces */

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
      storeLinks(app.stores).map((x) => link(x.href, x.label)),
      link("https://claude.ai/code", "Claude Code on the web"));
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

  function viewPrs() {
    const s = pullSummary(data);
    const group = (title, rows) => rows.length ? h("div", {}, h("h3", { text: `${title} (${rows.length})` }), h("ul", { class: "prs" }, rows.map(prRow))) : null;
    return h("div", {}, h("h1", { text: "Pull requests" }),
      !s.total ? h("p", { class: "clear", text: "Nothing is waiting." }) : h("div", {},
        h("p", { class: "muted", text: `${plural(s.total, "pull request", "pull requests")} open: ${s.byTier.automatic} automatic, ${s.byTier.claude} for Claude to review, ${s.byTier.owner} for you.` }),
        group("Waiting for a Claude review", s.awaiting), group("Held", s.held),
        group("Automatic, stuck on a failing check", s.stuck), group("Yours to decide", s.owner)));
  }

  function identifiers(app) {
    const s = app.stores, basis = app.platforms_basis;
    if (!s && !basis) return null;
    const ls = storeLinks(s);
    const dl = h("dl", { class: "facts" });
    for (const x of ls) dl.append(h("dt", { text: x.label }), h("dd", {}, link(x.href, x.id)));
    if (s && s.apple_bundle_id) dl.append(h("dt", { text: "Bundle identifier" }), h("dd", { text: s.apple_bundle_id }));
    return h("div", {},
      ls.length || (s && s.apple_bundle_id) ? h("h3", { text: "Stores" }) : null,
      ls.length || (s && s.apple_bundle_id) ? dl : null,
      basis ? h("details", {}, h("summary", { text: "How the platforms were found" }), h("p", { text: basis })) : null);
  }

  function listBlock(title, names, note) {
    if (!names.length) return null;
    return h("details", {}, h("summary", { text: `${title} (${names.length})` }),
      note ? h("p", { class: "muted", text: note }) : null,
      h("ul", {}, names.map((n) => h("li", { text: n }))));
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

  function syncBlock(sync) {
    const more = (list, total) => (total > list.length ? ` and ${total - list.length} more` : "");
    return h("div", {},
      h("p", { class: sync.behind_count ? "small" : "small good", text: syncLine(sync) }),
      sync.files.length ? h("details", {}, h("summary", { text: `Files behind (${sync.behind_count})` }),
        h("ul", {}, sync.files.map((f) => h("li", { text: `${f.path}: ${f.reason}` })))) : null,
      sync.edited.length ? h("details", {}, h("summary", { text: `Edited in the app, left alone (${sync.edited_count})` }),
        h("p", { class: "muted", text: "The app's copy is not any past version of the template's, so it is the app's own work, and a candidate to go upstream." }),
        h("ul", {}, sync.edited.map((p) => h("li", { text: p })), more(sync.edited, sync.edited_count) ? h("li", { text: more(sync.edited, sync.edited_count).trim() }) : null)) : null);
  }

  function drift(app, d) {
    const s = d.skills, sh = d.shared;
    const plugin = app.kind === "plugin";
    const takes = takesPlugins(app);
    const sharedLine = (label, x) => `${label}: ${x.same} of ${x.in_both} shared files match`;
    return h("div", {},
      h("p", { class: "measure", text: d.measure }),
      app.sync ? syncBlock(app.sync) : null,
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

  /* ----------------------------------------------------------------- Template */

  /* ---------------------------------------------------- public pages, releases, rollouts */

  const checkedWord = (st) => (st === "ok" ? "Resolves" : st === "not_found" ? "Returns 404" : "Could not check");
  const stateClass = (st) => (st === "ok" ? "good" : st === "not_found" ? "bad" : "muted");
  const personalWord = (a) => (a.personal === "other_domain" ? "A personal address on another domain" : "A personal address on this domain");
  const mailWord = (mx) => (mx === true ? "Receives mail" : mx === false ? "No mail route" : "Could not check");

  function surfacesBlock(app) {
    const s = app.surfaces;
    if (!s) return null;
    const open = (s.pull_requests || []).filter((r) => (data.pull_requests || []).some((p) => p.repository === r.repository && p.number === r.number));
    const rows = (s.pages || []).map((pg) => {
      const planned = pg.planned_in && openPr(data, pg.planned_in);
      const status = pg.status === "not_found" && planned ? h("span", { class: "muted" }, "Not yet; ", link(`https://github.com/${pg.planned_in.repository}/pull/${pg.planned_in.number}`, `pull request ${pg.planned_in.number}`))
        : h("span", { class: stateClass(pg.status) }, checkedWord(pg.status));
      const names = pg.names_support_address === true ? "Yes" : pg.names_support_address === false ? ([...pg.emails, ...[...new Set(pg.personal || [])].map((k) => (k === "other_domain" ? "a personal address on another domain" : "a personal address on this domain"))].join(", ") || "No address") : "";
      return h("tr", {}, h("th", { scope: "row" }, link(pg.url, pg.label)), h("td", {}, status),
        h("td", { class: "muted", text: pg.updated || "" }), h("td", { class: "muted", text: names }));
    });
    const st = s.store;
    const mail = (s.addresses || []);
    return h("div", { class: "surfaces" },
      h("h2", { text: "Public pages" }),
      h("p", { class: "muted small", text: `Read ${shortDay(s.checked_on)} over HTTPS. The fleet hosts none of these pages and writes no policy.` }),
      rows.length ? h("div", { class: "tablewrap" }, h("table", { class: "surf" },
        h("thead", {}, h("tr", {}, ["Page", "Now", "Says it was updated", "Names the support address"].map((c) => h("th", { scope: "col", text: c })))),
        h("tbody", {}, rows))) : null,
      h("dl", { class: "facts" },
        s.support_address ? h("dt", { text: "Support address" }) : null,
        s.support_address ? h("dd", {}, `${s.support_address}. `, (() => { const a = mail.find((x) => x.address === s.support_address); return a ? h("span", { class: a.mx === false ? "bad" : a.mx ? "good" : "muted", text: mailWord(a.mx) + (a.live ? ", and shown on a live page." : ", and not yet on a live page.") }) : null; })(), s.support_address_note ? h("span", { class: "muted", text: ` ${s.support_address_note}` }) : null) : null,
        mail.filter((a) => a.personal || a.address !== s.support_address).length ? h("dt", { text: "Other addresses shown" }) : null,
        mail.filter((a) => a.personal || a.address !== s.support_address).length ? h("dd", {}, mail.filter((a) => a.personal || a.address !== s.support_address).map((a) => h("div", {}, a.personal ? `${personalWord(a)}${a.count > 1 ? `, ${a.count} times` : ""}, on ${joinList(a.kinds.map((k) => `the ${kindWord(k)}`))}. ` : `${a.address}: `, h("span", { class: a.mx === false ? "bad" : "muted", text: mailWord(a.mx) + (a.personal ? "." : "") }), a.personal ? "" : ` on the ${a.kinds.map(kindWord).join(", ")}`))) : null,
        st && st.status === "ok" ? h("dt", { text: "App Store" }) : null,
        st && st.status === "ok" ? h("dd", {}, link(st.track_url, `Version ${st.version}`), st.released ? ` released ${shortDay(st.released)}. ` : ". ",
          st.support_url ? h("span", {}, "Its support link is ", link(st.support_url, st.support_url.replace(/^https:\/\//, "")), ", which ",
            h("span", { class: stateClass(st.support_status), text: checkedWord(st.support_status).toLowerCase() }), st.points_at_support === false ? " and is not the support page." : st.points_at_support ? " and is the support page." : ".") : "The listing page did not name a support link.") : null,
        st && st.status === "could_not_check" ? h("dt", { text: "App Store" }) : null,
        st && st.status === "could_not_check" ? h("dd", { class: "muted", text: `Could not check: ${st.error}.` }) : null,
        st && st.status === "not_listed" ? h("dt", { text: "App Store" }) : null,
        st && st.status === "not_listed" ? h("dd", { class: "muted", text: "Not listed yet." }) : null,
        s.deletion ? h("dt", { text: "Account deletion" }) : null,
        s.deletion ? h("dd", { text: !s.deletion.required ? (s.deletion.why || "Not needed.") : [s.deletion.in_app ? "In the app" : null, s.deletion.page ? `on the ${kindWord(s.deletion.page)}` : null].filter(Boolean).join(", ") || "No route found." }) : null,
        open.length ? h("dt", { text: "Waiting on" }) : null,
        open.length ? h("dd", {}, open.map((r, i) => [i ? ", " : "", link(`https://github.com/${r.repository}/pull/${r.number}`, `pull request ${r.number}`)])) : null));
  }

  function promotionBlock(app) {
    const p = app.promotion;
    if (!p) return null;
    const u = p.unannounced || [];
    if (!u.length && !p.owner_slots_open) return null;
    const url = `${app.repository_url}/blob/${app.branch}/PROMOTION.md`;
    return h("div", {},
      h("h2", { text: "Announcing" }),
      u.length ? h("div", {}, h("p", { class: "muted small" }, "Released, not yet announced. Announcing is your choice; ", link(url, "PROMOTION.md"), " takes a row, or a line that says it was not announced, on purpose."),
        h("ul", { class: "plain" }, u.map((v) => h("li", { text: `${v.version}${v.date ? `, ${shortDay(v.date)}` : ""}, on ${joinList(v.platforms)}` })))) : null,
      p.owner_slots_open ? h("p", { class: "muted small" }, `${plural(p.owner_slots_open, "line", "lines")} of yours not written yet, in `, link(url, "PROMOTION.md"), ".") : null);
  }

  function rolloutsBlock(app) {
    const open = rolloutsBehind(app, data);
    if (!open.length) return null;
    return h("div", {},
      h("h2", { text: "Rollouts" }),
      h("p", { class: "muted small", text: `${plural(open.length, "rollout", "rollouts")} not yet here.` }),
      h("ul", { class: "plain" }, open.map((r) => { const it = r.items.find((i) => i.app === app.id); return h("li", {}, link(r.url, r.title), " ", it.link ? link(it.link, "its pull request") : null); })));
  }

  function rolloutGrid() {
    const list = data.rollouts || [];
    const apps = (data.apps || []).filter((a) => a.kind === "app" && a.active !== false);
    return h("div", {},
      h("h2", { text: `Rollouts (${list.filter((r) => r.state === "open").length} open)` }),
      list.length ? h("p", { class: "muted small" }, "A rollout is one change for every app. A box is done when that app's own pull request has merged. ", link(`https://github.com/${data.fleet_repository || "bhwilkoff/HumanShapedFleet"}/blob/main/ROLLOUTS.md`, "How rollouts work")) : h("p", { class: "muted", text: "No rollouts yet." }),
      list.length ? h("div", { class: "tablewrap" }, h("table", { class: "surf rollouts" },
        h("thead", {}, h("tr", {}, h("th", { scope: "col", text: "App" }), list.map((r) => h("th", { scope: "col" }, link(r.url, `#${r.number}`), h("div", { class: "small muted rtitle", text: `${r.title}${r.state === "closed" ? " (closed)" : ""}` }))))),
        h("tbody", {}, apps.map((a) => h("tr", {}, h("th", { scope: "row" }, link(`#/app/${a.id}`, a.name)),
          list.map((r) => { const it = r.items.find((i) => i.app === a.id);
            return h("td", {}, it ? [h("span", { class: it.done ? "good" : "warn", text: it.done ? "Done" : "Open" }), it.link ? [" ", link(it.link, "link")] : null] : h("span", { class: "muted", text: "None" })); })))))) : null);
  }

  function viewTemplate() {
    const ev = evaluate(data, new Date(), THRESHOLDS);
    const fleetItems = ev.shown.filter((i) => i.scope === "fleet");
    const ar = acceptedReport(data);
    const up = upstreamSummary(data);
    return h("div", {},
      h("h1", { text: "Template" }),
      h("p", { class: "muted", text: "How far each app has drifted from the template, and what is kept on purpose. This is the fleet loop's work, not yours." }),
      h("h2", { text: "Drift" }),
      fleetItems.length ? attentionList(fleetItems) : h("p", { class: "clear", text: "Nothing has drifted." }),
      data.apps.some((a) => a.sync) ? h("div", {}, h("h2", { text: "Shared files by app" }),
        h("p", { class: "muted", text: `The files the template owns for apps (tools/template_sync.json), against the template's main${data.template_commit ? " at " + data.template_commit.slice(0, 9) : ""}.` }),
        h("div", { class: "rows apps" }, data.apps.filter((a) => a.sync).map((a) => h("div", { class: "row" },
          h("h3", { class: "who" }, link(`#/app/${a.id}`, a.name)), h("div", { class: "what" }, syncBlock(a.sync)))))) : null,
      rolloutGrid(),
      h("h2", { text: "Skills and tools by app" }),
      h("div", { class: "rows apps" }, data.apps.filter((a) => a.drift).map((a) => h("div", { class: "row" },
        h("h3", { class: "who" }, link(`#/app/${a.id}`, a.name)), h("div", { class: "what" }, h("p", { class: "small", text: a.drift.measure }))))),
      up.length ? h("div", {}, h("h2", { text: "Could go upstream" }),
        h("div", { class: "lines" }, up.map((r) => h("div", { class: "line" }, h("strong", { text: r.name }), " ", h("span", { class: "muted", text: `${r.newer} newer here, ${r.both} changed in both, ${r.only} only here` }))))) : null,
      h("h2", { text: `Accepted on purpose (${ar.entries.length})` }),
      ar.entries.length ? h("div", { class: "lines" }, ar.entries.map((e) => {
        const spent = ar.spent.includes(e);
        const app = data.apps.find((a) => a.id === e.app);
        return h("div", { class: "line block" },
          h("strong", {}, link(`#/app/${e.app}`, app ? app.name : e.app)), ` · ${e.rule}${e.items ? ": " + e.items.join(", ") : ""}`,
          h("span", { class: "muted", text: ` · since ${shortDay(e.since)}` }),
          spent ? h("span", { class: "bad", text: " · no longer needed" }) : null,
          h("p", { class: "muted small", text: e.reason }));
      })) : h("p", { class: "muted", text: "Nothing is accepted yet." }));
  }

  /* ------------------------------------------------------------------- routing */

  function parseHash() {
    const hash = location.hash || "#/";
    const view = VIEWS.find((v) => v.test(hash));
    const m = hash.match(/^#\/app\/([\w-]+)/);
    if (m) return { view: "apps", app: m[1] };
    const w = hash.match(/^#\/work\/([\d-]+)/);
    return { view: view ? view.id : null, arg: w ? w[1] : null };
  }

  function showError(msg) {
    main.replaceChildren(h("div", { class: "banner err" }, msg, h("button", { type: "button", onclick: load }, "Try again")));
  }

  function banners() {
    const st = staleness(data);
    const box = h("div", {});
    if (st.stale) {
      box.append(h("div", { class: "banner warn" },
        st.hours == null ? "This data has no collection time. " : `Collected ${st.days >= 2 ? plural(st.days, "day", "days") : plural(st.hours, "hour", "hours")} ago; the schedule may have stopped. `,
        link("https://github.com/bhwilkoff/HumanShapedFleet/actions/workflows/collect.yml", "See the runs")));
    }
    const whole = (data.errors || []).filter((e) => !data.apps.some((a) => a.id === e.app));
    if (whole.length) box.append(h("div", { class: "banner warn", text: `Could not read: ${whole.map((e) => `${e.source} (${e.message})`).join("; ")}` }));
    return box;
  }

  function route() {
    if (!data) return;
    const r = parseHash();
    tabs(r.view);
    let title = "hsFleet", body;
    try {
      weekLine();
      usageLine();
      if (r.app) {
        body = detail(r.app);
        title = `${(data.apps.find((a) => a.id === r.app) || {}).name || "App"} - hsFleet`;
      } else if (r.view === "now") body = viewNow();
      else if (r.view === "work") { body = viewWork(r.arg); title = "Agent work - hsFleet"; }
      else if (r.view === "apps") { body = viewApps(); title = "Apps - hsFleet"; }
      else if (r.view === "prs") { body = viewPrs(); title = "Pull requests - hsFleet"; }
      else if (r.view === "template") { body = viewTemplate(); title = "Template - hsFleet"; }
      else body = h("div", {}, h("h1", { text: "Not found" }), h("p", {}, "There is no page at that address. ", link("#/", "Go to Now")));
      main.replaceChildren(banners(), body);
    } catch (e) {
      console.error(e);
      main.replaceChildren(h("div", { class: "banner err", text: "A bug in fleet.js, not a data problem." }));
    }
    document.title = title;
    window.scrollTo(0, 0);
  }

  async function loadUsage() {
    try {
      const r = await fetch("data/usage.json", { cache: "no-cache" });
      if (r.status === 404) { usage = { state: "none", doc: null }; return; }
      if (!r.ok) throw new Error(`it answered ${r.status}`);
      usage = { state: "ok", doc: await r.json() };
    } catch (e) {
      usage = { state: "error", message: `The usage reading could not be read: ${e.message}.` };
    }
  }

  async function load() {
    main.replaceChildren(h("p", { class: "muted", text: "Loading the fleet." }));
    try {
      const [r] = await Promise.all([fetch("data/fleet.json", { cache: "no-cache" }), loadUsage()]);
      if (!r.ok) throw new Error(`the data file answered ${r.status}`);
      data = await r.json();
      if (!Array.isArray(data.apps)) throw new Error("the data file has no apps");
    } catch (e) {
      showError(`The fleet data could not be loaded: ${e.message}.`);
      return;
    }
    route();
  }

  window.addEventListener("hashchange", route);
  load();
})();
