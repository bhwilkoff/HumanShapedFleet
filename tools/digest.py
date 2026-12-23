"""The weekly digest: digests/<ISO week>.md, from data/fleet.json, data/usage.json, and git history.

Standard library only (and `node`, to ask fleet.js for the verified Needs you
list, so that rule lives in one place). No model writes it: every line is a fact
taken from the data, with a link. Nothing is emailed, posted, or opened as an
issue; sending a message needs the owner's yes.

    python3 tools/digest.py               # the ISO week now ending (Monday: the week just ended)
    python3 tools/digest.py --week 2026-W51
"""
from __future__ import annotations

import argparse
import os
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(os.environ.get("FLEET_ROOT") or Path(__file__).resolve().parent.parent).resolve()   # the data
# The page's own rules (fleet.js) sit beside the tools: at the root, or in page/ in the template's kit.
PAGE = Path(__file__).resolve().parent.parent
PAGE = PAGE / "page" if (PAGE / "page" / "fleet.js").is_file() else PAGE
TIERS = [("automatic", "Automatic"), ("claude", "Claude reviews"), ("owner", "Ask first")]
SHOW = 8


def iso_week_name(d: dt.date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def week_window(name: str | None, now: dt.datetime, tz: ZoneInfo) -> tuple[str, dt.datetime, dt.datetime]:
    """Monday 12:00 AM to the next Monday, in the fleet's time zone; the current week ends at `now`."""
    if name:
        y, w = name.split("-W")
        monday = dt.date.fromisocalendar(int(y), int(w), 1)
    else:
        today = now.astimezone(tz).date()
        monday = today - dt.timedelta(days=today.weekday() + (7 if today.weekday() == 0 else 0))
    start = dt.datetime.combine(monday, dt.time(0, 0), tzinfo=tz)
    end = dt.datetime.combine(monday + dt.timedelta(days=7), dt.time(0, 0), tzinfo=tz)
    return iso_week_name(monday), start, min(end, now)


def clock(t: dt.datetime, tz: ZoneInfo) -> str:
    t = t.astimezone(tz)
    return f"{t.strftime('%B')} {t.day}, {t.year}, {t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"


def day(iso: str, tz: ZoneInfo | None = None) -> str:
    """A date as words. A timestamp is read in the fleet's zone; a bare date is taken as written."""
    d = parse(iso).astimezone(tz).date() if (tz and len(iso) > 10) else dt.date.fromisoformat(iso[:10])
    return f"{d.strftime('%B')} {d.day}"


def plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def parse(iso: str) -> dt.datetime:
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))


def needs_you(data_path: Path) -> list[dict] | None:
    """The verified Needs you items, as fleet.js computes them for the page."""
    script = ("const f=require('./fleet.js');const d=JSON.parse(require('fs').readFileSync(process.argv[1],'utf8'));"
              "const n=f.needsYou(d,new Date(d.collected_at));"
              "console.log(JSON.stringify(n.rows.flatMap(r=>r.items.map(i=>({app:r.name,text:i.text,source:i.source,verified:i.verified||null,dated:i.dated||null})))));")
    try:
        r = subprocess.run(["node", "-e", script, str(data_path)], capture_output=True, text=True, timeout=60, cwd=PAGE)
        return json.loads(r.stdout) if r.returncode == 0 else None
    except Exception:
        return None


def git_count(since: dt.datetime, until: dt.datetime) -> int | None:
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "log", "--oneline", f"--since={since.isoformat()}", f"--until={until.isoformat()}"],
                           capture_output=True, text=True, timeout=60)
        return len([l for l in r.stdout.splitlines() if l.strip()]) if r.returncode == 0 else None
    except Exception:
        return None


def build(data: dict, usage: dict | None, name: str, start: dt.datetime, end: dt.datetime, tz: ZoneInfo,
          needs: list[dict] | None, commits: int | None, repo: str) -> str:
    apps = [a for a in data["apps"] if a.get("kind") == "app" and a.get("active") is not False]
    out = [f"# Fleet digest, {name}", "",
           f"From {clock(start, tz)} to {clock(end, tz)}, {tz.key} time, a Monday to Monday week. "
           f"Read from `data/fleet.json`, collected {clock(parse(data['collected_at']), tz)}. "
           "No model wrote this page: each line is a fact from the data, with a link.", ""]

    out += ["## What shipped", ""]
    any_shipped = False
    for a in apps:
        lines = []
        grouped: dict[tuple, list[str]] = {}
        for v in a.get("live_versions") or []:
            if v.get("date") and start.date().isoformat() <= v["date"] <= end.date().isoformat():
                grouped.setdefault((v["version"], v["date"]), []).append(v["platform"])
        for (ver, d), plats in grouped.items():
            lines.append(f"- Version {ver} live on {', '.join(plats[:-1]) + ', and ' + plats[-1] if len(plats) > 2 else ' and '.join(plats)}, {day(d)}.")
        merged = [m for m in a.get("merged") or [] if start <= parse(m["merged_at"]) < end]
        sync = [m for m in merged if m["title"].lower().startswith("template sync")]
        rest = [m for m in merged if m not in sync]
        for m in rest[:SHOW]:
            lines.append(f"- Merged [#{m['number']}]({m['url']}), {m['title']}, {day(m['merged_at'], tz)}.")
        if len(rest) > SHOW:
            lines.append(f"- {plural(len(rest) - SHOW, 'more merged pull request', 'more merged pull requests')}, in [{a['repository']}]({a['repository_url']}/pulls?q=is%3Apr+is%3Amerged).")
        if sync:
            lines.append(f"- {plural(len(sync), 'template sync pull request', 'template sync pull requests')} merged.")
        if lines:
            any_shipped = True
            out += [f"### [{a['name']}]({a['repository_url']})", ""] + lines + [""]
    if not any_shipped:
        out += ["Nothing shipped this week that the data records.", ""]

    out += ["## Agent work", ""]
    cur = next((w for w in data.get("weeks", []) if parse(w["start"]) <= end <= parse(w["end"])), (data.get("weeks") or [None])[-1])
    if cur:
        idx = data["weeks"].index(cur)
        out += [f"Hours with an agent commit in the fleet's own week, {clock(parse(cur['start']), tz)} to {clock(parse(cur['end']), tz)}. "
                "This is a proxy: tokens are not in git.", ""]
        total = 0
        for a in apps:
            w = (a.get("work") or {}).get("weeks")
            if not w or idx >= len(w):
                continue
            row = w[idx]
            total += row["hours"]
            out.append(f"- [{a['name']}]({a['repository_url']}/commits/{a['branch']}): {plural(row['hours'], 'hour', 'hours')}, {plural(len(row['sessions']), 'session', 'sessions')}, {plural(row['agent_commits'], 'agent commit', 'agent commits')}.")
        out += ["", f"{plural(total, 'hour', 'hours')} across the fleet."]
    else:
        out += ["The collected data has no weeks."]
    out += [""]

    out += ["## Waiting on the owner", ""]
    if needs is None:
        out += ["Could not compute the verified list (`node` did not answer). Open the page's Now view.", ""]
    elif not needs:
        out += ["Nothing confirmed is waiting.", ""]
    else:
        out += ["Only items that are confirmed against a live fact or carry a recent Verified date.", ""]
        for n in needs:
            src = n.get("source") or {}
            link = f"[{src['label']}]({src['url']})" if src.get("url") and src["url"].startswith("http") else (src.get("label") or "")
            out.append(f"- {n['app']}: {n['text']} ({link})")
        out += [""]

    rolls = [r for r in data.get("rollouts") or [] if r["state"] == "open"]
    out += ["## Rollouts open", ""]
    if rolls:
        for r in rolls:
            done = sum(1 for i in r["items"] if i["done"])
            behind = ", ".join(i["name"] for i in r["items"] if not i["done"])
            out.append(f"- [#{r['number']}]({r['url']}), {r['title']}: {done} of {len(r['items'])} done" + (f"; open for {behind}." if behind else "."))
    else:
        out.append("None open.")
    out += [""]

    out += ["## Pull requests waiting", ""]
    prs = data.get("pull_requests") or []
    for key, label in TIERS:
        mine = [p for p in prs if p["tier"] == key]
        out.append(f"- {label}: {plural(len(mine), 'pull request', 'pull requests')}" + (":" if mine else "."))
        for p in mine[:SHOW]:
            note = " (held)" if p.get("held") else ""
            out.append(f"  - {p['app_name']} [#{p['number']}]({p['url']}), {p['title']}{note}, checks {p['checks']}.")
        if len(mine) > SHOW:
            out.append(f"  - {len(mine) - SHOW} more.")
    out += [""]

    out += ["## Template sync", ""]
    for a in apps:
        s = a.get("sync")
        if not s:
            continue
        behind = s.get("behind_count") or 0
        stamp = (s.get("stamp") or {}).get("commit")
        out.append(f"- {a['name']}: " + ("current" if not behind else f"behind by {plural(behind, 'file', 'files')}")
                   + (f", last synced to template {stamp[:9]}." if stamp else ", never synced."))
    out += [""]

    out += ["## Usage", ""]
    reads = (usage or {}).get("readings") or []
    if reads:
        last = max(reads, key=lambda r: r["read_at"])
        when = dt.datetime.fromtimestamp(last["read_at"], dt.timezone.utc)
        resets = dt.datetime.fromtimestamp(last["resets_at"], dt.timezone.utc)
        out.append(f"{round(last['used_percentage'])}% of the week used, as last read {clock(when, tz)}; that week resets {clock(resets, tz)}. "
                   "Source: [`data/usage.json`](https://github.com/" + repo + "/blob/main/data/usage.json).")
    else:
        out.append("No reading has been recorded.")
    out += [""]

    out += ["## This repository", ""]
    out.append((f"{plural(commits, 'commit', 'commits')} to" if commits is not None else "Commits could not be counted for") + f" [{repo}](https://github.com/{repo}/commits/main) this week.")
    out += [""]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--week")
    ap.add_argument("--stdout", action="store_true")
    args = ap.parse_args(argv)
    data_path = ROOT / "data" / "fleet.json"
    data = json.loads(data_path.read_text())
    usage_path = ROOT / "data" / "usage.json"
    usage = json.loads(usage_path.read_text()) if usage_path.exists() else None
    tz = ZoneInfo((data.get("week_config") or {}).get("time_zone", "UTC"))
    now = dt.datetime.now(dt.timezone.utc)
    name, start, end = week_window(args.week, now, tz)
    text = build(data, usage, name, start, end, tz, needs_you(data_path), git_count(start, end),
                 data.get("fleet_repository") or os.environ.get("GITHUB_REPOSITORY", ""))
    if args.stdout:
        print(text)
        return 0
    out = ROOT / "digests" / f"{name}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(text + "\n")
    print(f"wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
