"""Agent work per app per week, from commit trailers, merged pull requests, and loop ticks.

Standard library only. Everything is a count or a quotation of a commit's own
subject; tokens are not in git, so hours with an agent commit stand in for use
and the page says so. DESIGN.md section 3 sets the attribution rules.
"""
from __future__ import annotations

import datetime as dt
import re
import subprocess
from zoneinfo import ZoneInfo

import tiers

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DEFAULT_WEEK = {"reset_weekday": "wednesday", "reset_time": "05:00", "time_zone": "America/Denver"}
WEEKS_SHOWN = 5
WINDOW_DAYS = 35

SESSION_RE = re.compile(r"^Claude-Session:\s*(https://claude\.ai/code/\S+)\s*$", re.I | re.M)
CLAUDE_RE = re.compile(r"^Co-Authored-By:\s*Claude\b", re.I | re.M)
PR_SUBJECT = re.compile(r"\(#(\d+)\)\s*$")
BOT_AUTHORS = ("github-actions", "dependabot", "renovate", "hsfleet")


# ---------------------------------------------------------------------- weeks

def week_start(now: dt.datetime, cfg: dict | None = None) -> dt.datetime:
    """The most recent reset at or before `now`, as a UTC time. Computed on the wall
    clock of the owner's time zone, so a daylight-saving change is exact."""
    cfg = {**DEFAULT_WEEK, **(cfg or {})}
    tz = ZoneInfo(cfg["time_zone"])
    hh, mm = (int(x) for x in cfg["reset_time"].split(":"))
    local = now.astimezone(tz)
    target = WEEKDAYS.index(cfg["reset_weekday"].lower())
    back = (local.weekday() - target) % 7
    day = (local - dt.timedelta(days=back)).date()
    start = dt.datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz)
    if start > local:
        day = day - dt.timedelta(days=7)
        start = dt.datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz)
    return start.astimezone(dt.timezone.utc)


def weeks(now: dt.datetime, cfg: dict | None = None, n: int = WEEKS_SHOWN) -> list[dict]:
    """The current week and the n-1 before it, oldest first, each as UTC start and end."""
    cfg = {**DEFAULT_WEEK, **(cfg or {})}
    tz = ZoneInfo(cfg["time_zone"])
    hh, mm = (int(x) for x in cfg["reset_time"].split(":"))
    cur = week_start(now, cfg).astimezone(tz)
    out = []
    for k in range(n - 1, -1, -1):
        d = cur.date() - dt.timedelta(days=7 * k)
        s = dt.datetime(d.year, d.month, d.day, hh, mm, tzinfo=tz)
        e_d = d + dt.timedelta(days=7)
        e = dt.datetime(e_d.year, e_d.month, e_d.day, hh, mm, tzinfo=tz)
        out.append({"start": iso(s.astimezone(dt.timezone.utc)), "end": iso(e.astimezone(dt.timezone.utc))})
    return out


def iso(t: dt.datetime) -> str:
    return t.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def parse_time(text: str) -> dt.datetime:
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(dt.timezone.utc)


def week_index(when: dt.datetime, week_list: list[dict]) -> int | None:
    for i, w in enumerate(week_list):
        if parse_time(w["start"]) <= when < parse_time(w["end"]):
            return i
    return None


# -------------------------------------------------------------------- commits

FIELD, RECORD = "\x1f", "\x1e"


def read_commits(clone: str, since_days: int = WINDOW_DAYS, now: dt.datetime | None = None) -> list[dict]:
    """Commits on the checked-out branch in the window, newest first, with the files
    each touched. Raises when git cannot read the clone."""
    args = ["git", "-C", str(clone), "log", f"--since={since_days}.days",
            f"--format={RECORD}%H{FIELD}%aN{FIELD}%cI{FIELD}%s{FIELD}%B{FIELD}", "--name-only"]
    r = subprocess.run(args, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "git log failed")
    out = []
    for rec in r.stdout.split(RECORD):
        if not rec.strip():
            continue
        parts = rec.split(FIELD)
        if len(parts) < 6:
            continue
        sha, author, when, subject, body, files = parts[0], parts[1], parts[2], parts[3], parts[4], parts[5]
        out.append({"sha": sha, "author": author, "when": iso(dt.datetime.fromisoformat(when)),
                    "subject": subject, "body": body,
                    "files": [f for f in files.splitlines() if f.strip()]})
    return out


def pr_map(prs: list[dict]) -> dict:
    """Merged pull requests by merge commit and by number."""
    by_sha, by_num = {}, {}
    for p in prs:
        if not p.get("merged_at"):
            continue
        row = {"number": p["number"], "title": p.get("title", ""),
               "head": (p.get("head") or {}).get("ref", ""),
               "author": (p.get("user") or {}).get("login", ""),
               "type": (p.get("user") or {}).get("type"),
               "body": p.get("body") or "", "merged_at": p["merged_at"],
               "url": p.get("html_url", "")}
        row["kind"] = tiers.author_kind(row["author"], row["type"], row["body"], row["head"])
        if p.get("merge_commit_sha"):
            by_sha[p["merge_commit_sha"]] = row
        by_num[p["number"]] = row
    return {"sha": by_sha, "num": by_num}


def attribute(c: dict, prs: dict) -> dict:
    """The class of one commit: automated, upkeep, session, no_session, agent_pr, or other."""
    name = c["author"].lower()
    if name.endswith("[bot]") or name in BOT_AUTHORS:
        return {"class": "automated"}
    pr = prs["sha"].get(c["sha"])
    if not pr:
        m = PR_SUBJECT.search(c["subject"])
        pr = prs["num"].get(int(m[1])) if m else None
    if pr and pr["head"].startswith("fleet/"):
        return {"class": "upkeep", "pr": pr}
    sm = SESSION_RE.search(c["body"])
    if sm:
        return {"class": "session", "session": sm[1]}
    if CLAUDE_RE.search(c["body"]):
        return {"class": "no_session"}
    if c["files"] and all(tiers.is_shared(f) for f in c["files"]):
        return {"class": "upkeep"}
    if pr and pr["kind"] == "agent":
        return {"class": "agent_pr", "pr": pr}
    return {"class": "other"}


AGENT_CLASSES = ("session", "no_session", "agent_pr")


def summarize(commits: list[dict], prs: list[dict], week_list: list[dict], tz_name: str,
              ticks: list[str] | None = None, history: bool = True) -> dict:
    """Per-week counts and sessions for one app, plus the last agent commit."""
    tz = ZoneInfo(tz_name)
    pm = pr_map(prs)
    blank = lambda w: {"start": w["start"], "hours": 0, "agent_commits": 0, "other_commits": 0,
                       "automated_commits": 0, "upkeep_commits": 0, "ticks": 0, "sessions": [],
                       "no_session_link": [], "prs_merged": {"agent": 0, "owner": 0, "bot": 0}}
    rows = [blank(w) for w in week_list]
    hours: list[set] = [set() for _ in week_list]
    sessions: list[dict] = [{} for _ in week_list]
    nolink: list[dict] = [{} for _ in week_list]
    last_agent, last_any = None, None
    for c in sorted(commits, key=lambda c: c["when"]):
        when = parse_time(c["when"])
        last_any = c["when"]
        a = attribute(c, pm)
        i = week_index(when, week_list)
        cls = a["class"]
        if cls in AGENT_CLASSES:
            last_agent = c["when"]
        if i is None:
            continue
        row = rows[i]
        if cls == "automated":
            row["automated_commits"] += 1
        elif cls == "upkeep":
            row["upkeep_commits"] += 1
        elif cls == "other":
            row["other_commits"] += 1
        else:
            row["agent_commits"] += 1
            hours[i].add(when.astimezone(tz).strftime("%Y-%m-%dT%H"))
            if cls == "session":
                s = sessions[i].setdefault(a["session"], {"url": a["session"], "name": c["subject"], "commits": 0,
                                                          "first": c["when"], "last": c["when"], "also_in": []})
                s["commits"] += 1
                s["last"] = c["when"]
            elif cls == "no_session":
                day = when.astimezone(tz).date().isoformat()
                nolink[i][day] = nolink[i].get(day, 0) + 1
    for p in pm["num"].values():
        i = week_index(parse_time(p["merged_at"]), week_list)
        if i is None:
            continue
        if p["head"].startswith("fleet/"):
            continue
        k = {"agent": "agent", "workflow": "bot"}.get(p["kind"], "owner")
        rows[i]["prs_merged"][k] += 1
    for t in ticks or []:
        try:
            d = dt.date.fromisoformat(t)
        except ValueError:
            continue
        local = dt.datetime(d.year, d.month, d.day, 12, 0, tzinfo=tz)
        i = week_index(local, week_list)
        if i is not None:
            rows[i]["ticks"] += 1
    for i, row in enumerate(rows):
        row["hours"] = len(hours[i])
        row["sessions"] = sorted(sessions[i].values(), key=lambda s: s["last"], reverse=True)
        row["no_session_link"] = [{"day": d, "commits": n} for d, n in sorted(nolink[i].items(), reverse=True)]
    return {"last_agent_work": last_agent, "last_commit": last_any, "weeks": rows, "history": history,
            "window_days": WINDOW_DAYS}


def upkeep(prs_by_repo: dict[str, list[dict]]) -> list[dict]:
    """Merged pull requests from fleet/ branches, across the fleet, newest first."""
    out = []
    for repo, prs in prs_by_repo.items():
        for p in prs:
            head = (p.get("head") or {}).get("ref", "")
            if p.get("merged_at") and head.startswith("fleet/"):
                out.append({"repository": repo, "number": p["number"], "title": p.get("title", ""),
                            "merged": p["merged_at"], "url": p.get("html_url", "")})
    return sorted(out, key=lambda r: r["merged"], reverse=True)


def link_sessions(per_app: dict[str, dict]) -> None:
    """A session that touched several apps is listed in each, marked 'also in'."""
    seen: dict[str, set] = {}
    for app_id, w in per_app.items():
        for row in w["weeks"]:
            for s in row["sessions"]:
                seen.setdefault(s["url"], set()).add(app_id)
    for app_id, w in per_app.items():
        for row in w["weeks"]:
            for s in row["sessions"]:
                s["also_in"] = sorted(a for a in seen[s["url"]] if a != app_id)
