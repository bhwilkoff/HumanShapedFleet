"use strict";

/* The rules that make "Needs attention". One row per rule: edit here, nothing else.
   Each test gets (app, ctx) and returns a plain sentence, or null when all is well.
   ctx: { now: Date, errors: errors recorded for this app, thresholds }. */
const THRESHOLDS = { quietDays: 30, skillsBehind: 10, releaseGapDays: 60, staleDays: 2 };

const DAY = 86400000;
const days = (from, to) => Math.floor((to - new Date(from)) / DAY);
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const versionLike = (s) => /^v?\d+(\.\d+)*$/.test(s || "");

const RULES = [
  {
    id: "failing-workflow", severity: "high",
    test(app) {
      const f = app.workflows && app.workflows.failing;
      if (!f || !f.length) return null;
      const names = f.slice(0, 3).map((w) => w.name).join(", ");
      return `${plural(f.length, "workflow is", "workflows are")} failing: ${names}${f.length > 3 ? ", and more" : ""}.`;
    },
  },
  {
    id: "quiet-branch", severity: "medium",
    test(app, ctx) {
      if (app.kind !== "app" || app.active === false) return null;
      const c = app.github && app.github.last_commit;
      if (!c) return null;
      const d = days(c.date, ctx.now);
      return d > ctx.thresholds.quietDays ? `No commit on ${app.branch} in ${d} days.` : null;
    },
  },
  {
    id: "skills-behind", severity: "medium",
    test(app, ctx) {
      const s = app.drift && app.drift.skills;
      if (!s || app.kind === "plugin") return null;
      const n = s.differs.length + s.missing.length;
      return n > ctx.thresholds.skillsBehind
        ? `${plural(s.differs.length, "skill differs", "skills differ")} and ${s.missing.length} ${s.missing.length === 1 ? "is" : "are"} missing from the template's ${s.template_total}.`
        : null;
    },
  },
  {
    id: "plugin-behind", severity: "medium",
    test(app) {
      const s = app.drift && app.drift.skills;
      if (!s || app.kind !== "plugin") return null;
      return s.differs.length ? `${plural(s.differs.length, "packaged skill differs", "packaged skills differ")} from the template.` : null;
    },
  },
  {
    id: "no-agents", severity: "medium",
    test(app) {
      return app.drift && app.drift.agents_md === false && app.kind === "app" ? "It has no AGENTS.md." : null;
    },
  },
  {
    id: "release-behind", severity: "low",
    test(app, ctx) {
      const r = app.release, c = app.github && app.github.last_commit;
      if (!r || !r.date || !c || !versionLike(r.tag)) return null;
      const gap = days(r.date, new Date(c.date));
      return gap > ctx.thresholds.releaseGapDays ? `The newest commit is ${gap} days past ${r.tag}.` : null;
    },
  },
  {
    id: "unreadable", severity: "high",
    test(app, ctx) {
      if (!ctx.errors.length) return null;
      return `Could not read ${ctx.errors.map((e) => e.source).join(", ")}.`;
    },
  },
];

function attention(data, now = new Date(), thresholds = THRESHOLDS) {
  const out = [];
  for (const app of data.apps || []) {
    const errors = (data.errors || []).filter((e) => e.app === app.id);
    for (const rule of RULES) {
      const message = rule.test(app, { now, errors, thresholds });
      if (message) out.push({ app: app.id, name: app.name, rule: rule.id, severity: rule.severity, message });
    }
  }
  const order = { high: 0, medium: 1, low: 2 };
  return out.sort((a, b) => order[a.severity] - order[b.severity]);
}

function staleness(data, now = new Date(), thresholds = THRESHOLDS) {
  if (!data.collected_at) return { stale: true, days: null };
  const d = (now - new Date(data.collected_at)) / DAY;
  return { stale: d > thresholds.staleDays, days: Math.floor(d) };
}

if (typeof module !== "undefined") module.exports = { RULES, THRESHOLDS, attention, staleness, versionLike };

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
  const capped = (n, c) => (c ? `${n}+` : String(n));

  function factRows(app) {
    const g = app.github, w = app.workflows, rows = [];
    const add = (label, value) => value != null && rows.push([label, value]);
    if (app.version && app.version.version) add("Version", `${app.version.version}${app.version.build ? ` (build ${app.version.build})` : ""}`);
    if (g && g.last_commit) add("Last commit", h("span", {}, link(g.last_commit.url, ago(g.last_commit.date))));
    if (g) add("Commits", `${capped(g.commits_7d, g.commits_7d_capped)} this week, ${capped(g.commits_30d, g.commits_30d_capped)} this month`);
    if (g) add("Open work", `${plural(g.open_prs, "pull request", "pull requests")}, ${plural(g.open_issues, "issue", "issues")}`);
    if (app.release && !app.release.none) add("Latest release", h("span", {}, link(app.release.url, app.release.tag), ` on ${dateOnly(app.release.date)}`));
    if (app.release && app.release.none) add("Latest release", "None yet");
    if (w) add("Workflows", w.failing.length
      ? h("span", { class: "bad" }, `${w.failing.length} failing of ${w.total}`)
      : h("span", { class: "good" }, `None failing of ${w.total}`));
    if (app.drift) add("Skills", app.drift.measure);
    return rows;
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
      app.pulse && link(app.pulse, "Pulse"));
  }

  function card(app) {
    return h("article", { class: "card" },
      h("div", { class: "head" }, h("h3", {}, h("a", { href: `#/app/${app.id}` }, app.name)), h("span", { class: "tag", text: app.kind })),
      app.platforms && app.platforms.length ? h("p", { class: "tag", text: app.platforms.join(", ") }) : null,
      app.github ? facts(app) : h("p", { class: "bad", text: "Could not be read." }),
      links(app));
  }

  function attentionList(items) {
    if (!items.length) return h("p", { class: "clear", text: "Nothing needs attention." });
    return h("ul", { class: "attention" }, items.map((i) =>
      h("li", { class: `sev-${i.severity}` },
        h("a", { class: "app", href: `#/app/${i.app}`, text: i.name }),
        h("span", { text: i.message }))));
  }

  function home() {
    const items = attention(data);
    return h("div", {},
      h("h1", { text: "Fleet" }),
      h("h2", { text: "Needs attention" }),
      attentionList(items),
      h("h2", { text: "Every app" }),
      data.apps.length ? h("div", { class: "grid" }, data.apps.map(card)) : empty());
  }

  function empty() {
    return h("p", { class: "muted", text: "No apps are listed yet. Add one to fleet.json." });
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
      app.platforms && app.platforms.length ? h("p", { class: "muted", text: `${app.kind}: ${app.platforms.join(", ")}` }) : h("p", { class: "muted", text: app.kind }),
      links(app),
      items.length ? h("div", {}, h("h2", { text: "Needs attention" }), attentionList(items)) : null,
      h("h2", { text: "Facts" }),
      app.github ? facts(app) : h("p", { class: "bad", text: "Could not be read." }),
      app.workflows && app.workflows.failing.length ? h("div", {},
        h("h2", { text: "Failing workflows" }),
        h("ul", {}, app.workflows.failing.map((w) => h("li", {}, link(w.url, w.name), ` on ${dateOnly(w.date)}`)))) : null,
      h("h2", { text: "Drift from the template" }),
      d ? drift(app, d) : h("p", { class: "muted", text: app.kind === "template" ? "This is the template." : "Not measured for this entry." }),
      errs.length ? h("div", {}, h("h2", { text: "Could not read" }), h("ul", {}, errs.map((e) => h("li", { text: `${e.source}: ${e.message}` })))) : null);
  }

  function drift(app, d) {
    const s = d.skills, sh = d.shared;
    const plugin = app.kind === "plugin";
    const sharedLine = (label, x) => `${label}: ${x.same} of ${x.in_both} shared files match`;
    return h("div", {},
      h("p", { class: "measure", text: d.measure }),
      app.kind === "app" ? h("p", { class: d.agents_md ? "good" : "bad", text: d.agents_md ? "AGENTS.md is present." : "AGENTS.md is missing." }) : null,
      h("p", { class: "muted", text: [sharedLine("Tools", sh.tools), sharedLine("Docs", sh.docs), sharedLine("Workflows", sh.workflows)].join(". ") + "." }),
      listBlock("Skills that differ", s.differs, "The text is not the same as the template's."),
      listBlock(plugin ? "Template skills not packaged" : "Skills missing here", s.missing),
      listBlock("Skills only here", s.only_in_app, "The template does not have these."),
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
