#!/usr/bin/env python3
"""Collect the facts hsFleet shows, for every app in fleet.json.

Reads public GitHub only. Writes data/fleet.json. Changes no other repository.
Each source is isolated: one that fails leaves a line in `errors` and never
blanks the rest. Standard library only.

  python3 tools/collect.py                 # collect and write data/fleet.json
  python3 tools/collect.py --dry-run       # collect, print a summary, write nothing
  python3 tools/collect.py --only first-app,second-app
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(os.environ.get("FLEET_ROOT") or Path(__file__).resolve().parent.parent).resolve()   # the data
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tiers  # noqa: E402
import handoffs
import pathway
import promotion
import rollouts
import standards
import statefiles
import surfaces
import sync_apps  # noqa: E402
import work  # noqa: E402
MANIFEST = ROOT / "fleet.json"
OUT = ROOT / "data" / "fleet.json"
API = "https://api.github.com"
SYNC_LIST_CAP = 80
LIST_CAP = 400
PR_CAP = 30          # open pull requests read in detail, per repository


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def iso(t: dt.datetime) -> str:
    return t.isoformat().replace("+00:00", "Z")


# ---------------------------------------------------------------- GitHub API

class GitHub:
    def __init__(self, token: str | None):
        self.token = token
        self.calls = 0

    def get(self, path: str, params: dict | None = None, allow_404: bool = False):
        url = path if path.startswith("http") else API + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "hsFleet-collector",
            "X-GitHub-Api-Version": "2022-11-28",
            **({"Authorization": f"Bearer {self.token}"} if self.token else {}),
        })
        self.calls += 1
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404 and allow_404:
                return None
            raise RuntimeError(f"GitHub answered {e.code} for {path}") from None
        except urllib.error.URLError as e:
            raise RuntimeError(f"could not reach GitHub for {path}: {e.reason}") from None


def count_commits(gh: GitHub, repo: str, branch: str, since: dt.datetime) -> tuple[int, bool]:
    total = 0
    for page in range(1, 6):
        rows = gh.get(f"/repos/{repo}/commits",
                      {"sha": branch, "since": iso(since), "per_page": 100, "page": page})
        total += len(rows)
        if len(rows) < 100:
            return total, False
    return total, True


# ------------------------------------------------------------------- sources

def src_github(gh: GitHub, entry: dict, t: dt.datetime) -> dict:
    repo, branch = entry["repository"], entry["branch"]
    info = gh.get(f"/repos/{repo}")
    last = gh.get(f"/repos/{repo}/commits", {"sha": branch, "per_page": 1})
    out = {
        "private": bool(info.get("private")),
        "last_commit": None,
    }
    if last:
        c = last[0]
        out["last_commit"] = {
            "sha": c["sha"][:7],
            "date": c["commit"]["committer"]["date"],
            "subject": c["commit"]["message"].splitlines()[0][:120],
            "url": c["html_url"],
        }
    out["commits_7d"], out["commits_7d_capped"] = count_commits(gh, repo, branch, t - dt.timedelta(days=7))
    out["commits_30d"], out["commits_30d_capped"] = count_commits(gh, repo, branch, t - dt.timedelta(days=30))
    prs = gh.get(f"/repos/{repo}/pulls", {"state": "open", "per_page": 100})
    out["open_prs"] = len(prs)
    out["open_issues"] = max(0, info.get("open_issues_count", 0) - len(prs))
    return out


def settings_before_after(gh: GitHub, repo: str, pr: dict, files: list[dict]) -> tuple[str | None, str | None] | None:
    """The settings file where the pull request branched off and at its head, or None when it
    is not changed or cannot be read. An unread one is the owner's (tools/tiers.py)."""
    row = next((f for f in files if f.get("filename") == tiers.SETTINGS_FILE), None)
    if not row or row.get("status") not in ("added", "modified", "removed"):
        return None

    def read(ref: str) -> str:
        got = gh.get(f"/repos/{repo}/contents/{tiers.SETTINGS_FILE}", {"ref": ref})
        return base64.b64decode(got["content"]).decode()
    try:
        head = pr["head"]["sha"]
        # The branch point, not the base branch now: only the pull request's own changes count.
        base = gh.get(f"/repos/{repo}/compare/{pr['base']['sha']}...{head}", {"per_page": 1})["merge_base_commit"]["sha"]
        return (None if row["status"] == "added" else read(base),
                None if row["status"] == "removed" else read(head))
    except (RuntimeError, KeyError, TypeError, ValueError):
        return None


def src_pulls(gh: GitHub, repo: str, is_template: bool, t: dt.datetime, guards_by_owner: bool = False,
              capped: list[int] | None = None) -> list[dict]:
    """The newest PR_CAP open pull requests in one repository, each with its tier from the files
    it changes. When there are more, their number goes into `capped`."""
    rows = gh.get(f"/repos/{repo}/pulls", {"state": "open", "per_page": 100})
    if len(rows) > PR_CAP and capped is not None:
        capped.append(len(rows))
    out = []
    for pr in rows[:PR_CAP]:
        n = pr["number"]
        files = gh.get(f"/repos/{repo}/pulls/{n}/files", {"per_page": 100})
        truncated = len(files) >= 100
        comments = gh.get(f"/repos/{repo}/issues/{n}/comments", {"per_page": 100})
        sha = pr["head"]["sha"]
        runs = gh.get(f"/repos/{repo}/commits/{sha}/check-runs", {"per_page": 100}).get("check_runs", [])
        statuses = gh.get(f"/repos/{repo}/commits/{sha}/status").get("statuses", [])
        row = tiers.summarize(pr, files, truncated, comments, tiers.checks_state(runs, statuses), is_template, iso(t),
                              settings_before_after(gh, repo, pr, files), guards_by_owner)
        row["repository"] = repo
        out.append(row)
    return out


def src_release(gh: GitHub, entry: dict) -> dict:
    repo = entry["repository"]
    rel = gh.get(f"/repos/{repo}/releases/latest", allow_404=True)
    if rel:
        return {"name": rel.get("name") or rel["tag_name"], "tag": rel["tag_name"],
                "date": rel.get("published_at") or rel.get("created_at"),
                "url": rel["html_url"], "kind": "release"}
    tags = gh.get(f"/repos/{repo}/tags", {"per_page": 1})
    if tags:
        tag = tags[0]
        c = gh.get(f"/repos/{repo}/commits/{tag['commit']['sha']}")
        return {"name": tag["name"], "tag": tag["name"],
                "date": c["commit"]["committer"]["date"],
                "url": f"https://github.com/{repo}/releases/tag/{urllib.parse.quote(tag['name'])}",
                "kind": "tag"}
    return {"none": True}


def src_workflows(gh: GitHub, entry: dict) -> dict:
    repo = entry["repository"]
    wfs = gh.get(f"/repos/{repo}/actions/workflows", {"per_page": 100})
    active = {w["id"]: w for w in wfs.get("workflows", []) if w["state"] == "active"}
    latest: dict[int, dict] = {}
    for page in (1, 2, 3):
        runs = gh.get(f"/repos/{repo}/actions/runs",
                      {"per_page": 100, "page": page, "status": "completed",
                       "branch": entry["branch"]})
        rows = runs.get("workflow_runs", [])
        for r in rows:
            if r["workflow_id"] in active and r["workflow_id"] not in latest:
                latest[r["workflow_id"]] = r
        if len(rows) < 100 or len(latest) == len(active):
            break
    failing, passing, other = [], 0, 0
    for wid, r in latest.items():
        concl = r.get("conclusion")
        if concl in ("failure", "timed_out", "startup_failure"):
            failing.append({"name": active[wid]["name"], "path": active[wid]["path"],
                            "date": r["updated_at"], "url": r["html_url"]})
        elif concl == "success":
            passing += 1
        else:
            other += 1
    failing.sort(key=lambda f: f["date"], reverse=True)
    return {"total": len(active), "with_runs": len(latest), "passing": passing,
            "other": other, "failing": failing,
            "code": pathway.code_checks((active[wid]["path"], active[wid]["name"], r.get("conclusion"))
                                        for wid, r in latest.items())}


def src_version(gh: GitHub, entry: dict) -> dict | None:
    path = entry.get("version_file")
    if not path:
        return None
    f = gh.get(f"/repos/{entry['repository']}/contents/{urllib.parse.quote(path)}",
               {"ref": entry["branch"]}, allow_404=True)
    if not f:
        return {"missing": path}
    text = base64.b64decode(f["content"]).decode("utf-8", "replace")
    return parse_version(text, path)


def parse_version(text: str, path: str = "") -> dict:
    m = re.search(r"^\s*MARKETING_VERSION\s*=\s*(\S+)", text, re.M)
    b = re.search(r"^\s*CURRENT_PROJECT_VERSION\s*=\s*(\S+)", text, re.M)
    return {"version": m.group(1) if m else None, "build": b.group(1) if b else None, "file": path}


# --------------------------------------------------------------------- Pulse

PULSE_MAX_BYTES = 12_000_000
PULSE_STALE_HOURS = 48
NEW_REVIEW_DAYS = 14
LOW_REVIEW_STARS = 3
LOW_REVIEW_DAYS = 60


def fetch_json(url: str, max_bytes: int = PULSE_MAX_BYTES):
    """A public JSON file, no credentials, bounded in size."""
    if not url.startswith("https://"):
        raise RuntimeError("the address is not https")
    req = urllib.request.Request(url, headers={"User-Agent": "hsFleet-collector", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read(max_bytes + 1)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"it answered {e.code}") from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"could not be reached: {e.reason}") from None
    if len(raw) > max_bytes:
        raise RuntimeError("it is larger than expected")
    try:
        return json.loads(raw)
    except ValueError:
        raise RuntimeError("it is not valid JSON") from None


def _when(text) -> dt.datetime | None:
    try:
        t = dt.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def state_class(state: str) -> str:
    """The same reading Pulse gives a store state: negation first, then live, in flight, stopped."""
    u = (state or "").upper().replace("_", " ")
    if re.search(r"\bNOT\b|NONE|NEVER", u):
        return "idle"
    if re.search(r"READY FOR SALE|COMPLETED|LIVE|APPROVED", u):
        return "live"
    if re.search(r"REVIEW|PENDING|SUBMITT|PROCESS|PREPARE|DRAFT|INPROGRESS|UPLOAD", u):
        return "flight"
    if re.search(r"REJECT|REMOVED|INVALID", u):
        return "stop"
    return "idle"


def state_words(state: str) -> str:
    return (state or "").replace("_", " ").lower()


def _clip(text, n: int) -> str:
    t = " ".join(str(text or "").split())
    return t if len(t) <= n else t[: n - 3].rstrip() + "..."


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def summarize_pulse(raw, page_url: str | None, t: dt.datetime) -> dict:
    """What the fleet takes from one app's published Pulse data: store states, rating,
    new reviews, crash and vitals flags, and the items Pulse itself puts under Needs
    attention (the decide and watch rules of its own table that a reader of this page
    can act on). Reads only what that Pulse page already shows; no revenue, no author
    names. Anything missing is left out, never filled in."""
    if not isinstance(raw, dict):
        raise RuntimeError("it is not an object")
    gen = _when(raw.get("generatedAt"))
    out: dict = {"url": page_url, "generated_at": iso(gen) if gen else None}
    out["age_hours"] = round((t - gen).total_seconds() / 3600) if gen else None
    out["stale"] = bool(gen is None or (t - gen) > dt.timedelta(hours=PULSE_STALE_HOURS))

    stores = []
    for s in raw.get("stores") or []:
        if not isinstance(s, dict) or not s.get("store"):
            continue
        fl = s.get("inFlight") if isinstance(s.get("inFlight"), dict) else None
        stores.append({
            "store": str(s["store"]), "platform": str(s.get("platform") or ""),
            "state": str(s.get("state") or ""), "class": state_class(str(s.get("state") or "")),
            "version": s.get("version") if isinstance(s.get("version"), str) else None,
            "live": s.get("live") if isinstance(s.get("live"), str) else None,
            "in_flight": ({"version": fl.get("version"), "state": str(fl.get("state") or "")} if fl and fl.get("version") else None),
            "since": s.get("since") if isinstance(s.get("since"), str) else None,
        })
    out["stores"] = stores

    ratings = []
    for r in raw.get("ratings") or []:
        if isinstance(r, dict) and _num(r.get("average")) is not None:
            ratings.append({"store": str(r.get("store") or ""), "average": round(r["average"], 2),
                            "count": _num(r.get("count"))})
    out["ratings"] = ratings

    recent, low_open = [], []
    for v in raw.get("reviews") or []:
        if not isinstance(v, dict) or not _num(v.get("rating")):
            continue
        d = _when(v.get("date"))
        if not d:
            continue
        age = (t - d).days
        row = {"store": str(v.get("store") or ""), "rating": int(v["rating"]), "date": iso(d),
               "text": _clip(v.get("body") or v.get("title"), 90),
               "responded": bool(v.get("responded"))}
        if age <= NEW_REVIEW_DAYS:
            recent.append(row)
        if row["rating"] <= LOW_REVIEW_STARS and not row["responded"] and age <= LOW_REVIEW_DAYS:
            low_open.append(row)
    recent.sort(key=lambda r: (r["rating"], r["date"]))
    out["reviews"] = {"new": len(recent), "days": NEW_REVIEW_DAYS, "lowest": recent[0] if recent else None}

    health = raw.get("health") if isinstance(raw.get("health"), dict) else {}
    vit = health.get("playVitals") if isinstance(health.get("playVitals"), dict) else {}
    crashes = [c for c in (health.get("playCrashes") or []) if isinstance(c, dict)]
    prod = next((s for s in raw.get("stores") or [] if isinstance(s, dict)
                 and s.get("store") == "Google Play" and s.get("platform") == "Production"), {})
    live_vc = _num(health.get("playLiveBuild")) or _to_int(prod.get("build"))
    flight_vc = _to_int((prod.get("inFlight") or {}).get("build")) if isinstance(prod.get("inFlight"), dict) else None

    def crash_kind(c):
        f = c.get("fixedIn")
        if not isinstance(f, dict):
            return "open"
        vc = _to_int(f.get("versionCode"))
        if not vc:
            return "unknown"
        if live_vc and live_vc >= vc:
            return "shipped"
        if flight_vc and flight_vc >= vc:
            return "review"
        return "repo"

    live_crashes = [c for c in crashes if not c.get("stale") and crash_kind(c) in ("open", "unknown")]
    out["vitals"] = {"crash_rate": _num(vit.get("crashRate")), "anr_rate": _num(vit.get("anrRate")),
                     "live_clusters": len(live_crashes), "clusters": len(crashes)}

    needs = []

    def add(tier, text, kind):
        needs.append({"tier": tier, "text": text, "rule": kind})

    for c in live_crashes:
        what = "crash" if c.get("type") == "CRASH" else "ANR"
        loc = str(c.get("location") or "").split(".")[-1] or what
        add("decide", f"Live {what}: {_clip(loc, 60)}, {int(_num(c.get('users')) or 0)} users.", "crash-live")
    for c in crashes:
        if not c.get("stale") and crash_kind(c) == "repo":
            add("decide", f"A crash fix is in the repository but not released ({_clip((c.get('fixedIn') or {}).get('what') or '', 70)}).", "fix-unreleased")
    for r in sorted(low_open, key=lambda r: r["date"], reverse=True):
        add("decide", f"{r['rating']} stars on {r['store']}, not replied to: {_clip(r['text'], 70)}", "review-low")
    for s in stores:
        if s["class"] == "stop":
            add("decide", f"{s['store']}, {s['platform']}: {state_words(s['state'])}.", "store-rejected")
    roku = (health.get("rokuEngagement") or {}).get("headline", {}) if isinstance(health.get("rokuEngagement"), dict) else {}
    rc = _num(roku.get("Channel Crashes as % of Total Devices Streaming")) if isinstance(roku, dict) else None
    if rc is not None and rc > 2:
        add("decide", f"Roku channel crashes are {rc:g}% of streaming devices, over Pulse's 2% line.", "roku-crash")
    for s in stores:
        if s["in_flight"]:
            add("watch", f"{s['store']}, {s['platform']}: {s['in_flight']['version']} is {state_words(s['in_flight']['state'])}.", "inflight")
    ps = health.get("playDaily") if isinstance(health.get("playDaily"), dict) else {}
    rs = [q for q in (ps.get("ratings") or []) if isinstance(q, dict) and _num(q.get("total")) is not None]
    if rs and rs[-1]["total"] < 4:
        add("watch", f"The Google Play rating is {rs[-1]['total']:.2f}, under 4.", "play-rating")
    out["needs"] = needs
    return out


def _to_int(v):
    try:
        return int(str(v)) if v not in (None, "") else None
    except ValueError:
        return None


def src_pulse(entry: dict, t: dt.datetime, fetch=fetch_json) -> dict | None:
    """The fleet's reading of one app's published Pulse data, or None when the app
    publishes none. An unreadable or malformed file becomes {"unreadable": why} and
    never raises, so the rest of the app's card is untouched."""
    url = entry.get("pulse_data")
    if not url:
        return None
    try:
        return summarize_pulse(fetch(url), entry.get("pulse"), t)
    except Exception as e:
        return {"url": entry.get("pulse"), "unreadable": str(e)[:200]}


# --------------------------------------------------------------------- drift

def normalized(data: bytes) -> bytes:
    """Text compares by content: line endings and trailing whitespace do not count.
    A file with a NUL byte is binary and compares exactly."""
    if b"\0" in data:
        return data
    lines = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n").split(b"\n")
    text = b"\n".join(line.rstrip() for line in lines).rstrip(b"\n")
    return text + b"\n" if text else b""


def sha(p: Path) -> str:
    return hashlib.sha256(normalized(p.read_bytes())).hexdigest()


def tree_hashes(root: Path, patterns: list[str]) -> dict[str, str]:
    out = {}
    for pat in patterns:
        for p in sorted(root.glob(pat)):
            if p.is_file() and ".git" not in p.relative_to(root).parts:
                out[p.relative_to(root).as_posix()] = sha(p)
    return out


def skill_hashes(root: Path, pattern: str) -> dict[str, str]:
    out = {}
    for rel, h in tree_hashes(root, [pattern]).items():
        parts = rel.split("/")
        out[parts[-2]] = h
    return out


def outside_skill_names(template_root: Path) -> set[str]:
    """Skills other people wrote, as the template records them (OUTSIDE-SKILLS.json)."""
    f = template_root / ".claude/skills/OUTSIDE-SKILLS.json"
    if not f.is_file():
        return set()
    try:
        sources = json.loads(f.read_text()).get("sources", {})
    except ValueError:
        return set()
    return {n for src in sources.values() for n in src.get("skills", {})}


def formerly_copied_names(template_root: Path) -> set[str]:
    """Names of outside skills the template once copied and no longer does."""
    f = template_root / ".claude/skills/OUTSIDE-SKILLS.json"
    if not f.is_file():
        return set()
    try:
        sources = json.loads(f.read_text()).get("sources", {})
    except ValueError:
        return set()
    return {n for src in sources.values() for n in src.get("formerly_copied", [])}


def skill_description(path: Path) -> str:
    """The description line of a skill's front matter, unquoted and shortened."""
    try:
        text = path.read_text(errors="replace")
    except OSError:
        return ""
    m = re.match(r"---\s*\n(.*?)\n---", text, re.S)
    if not m:
        return ""
    d = re.search(r"^description:\s*(.*?)(?=^\S|\Z)", m.group(1), re.S | re.M)
    if not d:
        return ""
    desc = " ".join(d.group(1).split()).strip("\"'")
    return desc if len(desc) <= 280 else desc[:277].rstrip() + "..."


class SkillGit:
    """What a repository's own history says about one skill: when its last commit
    touched it, and every version of its SKILL.md it has ever held. Unknown, never
    guessed, when the clone has no full history."""

    def __init__(self, root: Path):
        self.root = root
        self.ok = self._git("rev-parse", "--is-shallow-repository") == "false"

    def _git(self, *args: str) -> str | None:
        r = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True, timeout=120)
        return r.stdout.strip() if r.returncode == 0 else None

    def date(self, name: str) -> dt.datetime | None:
        if not self.ok:
            return None
        out = self._git("log", "-1", "--format=%cI", "--", f".claude/skills/{name}/")
        try:
            return dt.datetime.fromisoformat(out) if out else None
        except ValueError:
            return None

    def current(self, name: str) -> str | None:
        return self._git("rev-parse", f"HEAD:.claude/skills/{name}/SKILL.md") if self.ok else None

    def versions(self, name: str) -> set[str]:
        out = self._git("log", "--format=", "--raw", "--no-abbrev", "--",
                        f".claude/skills/{name}/SKILL.md") if self.ok else None
        return {line.split()[3] for line in (out or "").splitlines() if line.startswith(":")}


DIRECTIONS = ("newer_in_app", "newer_in_template", "changed_in_both", "unknown")


def skill_direction(name: str, template: SkillGit | None, app: SkillGit | None) -> tuple[str, str, dict]:
    """Which side moved on, for one skill that differs. Content history decides first:
    an app copy that equals an older template version is only stale, and a template
    copy that equals an older app version means the app moved on. When neither
    contains the other, the date of the last commit that touched it on each side
    decides; a template that is later than an app that also changed is 'changed in both'."""
    if not template or not app or not template.ok or not app.ok:
        return "unknown", "history was not available for one side", {}
    td, ad = template.date(name), app.date(name)
    dates = {"template_date": td.date().isoformat() if td else None,
             "app_date": ad.date().isoformat() if ad else None}
    tc, ac = template.current(name), app.current(name)
    if not (tc and ac and td and ad):
        return "unknown", "a date or version could not be read", dates
    if ac in template.versions(name):
        return "newer_in_template", "the app's copy is an older version of the template's", dates
    if tc in app.versions(name):
        return "newer_in_app", "the template's copy is an older version of the app's", dates
    if ad > td:
        return "newer_in_app", "the app's last commit on it is later than the template's", dates
    return "changed_in_both", "each side changed it after they parted", dates


def read_settings(app_root: Path) -> dict:
    """What .claude/settings.json on the default branch says: absent, unreadable, or its content."""
    f = app_root / ".claude/settings.json"
    if not f.is_file():
        return {"state": "missing", "data": {}}
    try:
        data = json.loads(f.read_text())
    except ValueError:
        return {"state": "unreadable", "data": {}}
    return {"state": "ok", "data": data if isinstance(data, dict) else {}}


def _registered(data: dict, key: str, repo: str) -> bool:
    known = data.get("extraKnownMarketplaces")
    if not isinstance(known, dict):
        return False
    for name, entry in known.items():
        src = entry.get("source") if isinstance(entry, dict) else None
        if name == key or (isinstance(src, dict) and src.get("repo") == repo):
            return True
    return False


def plugin_setup(settings: dict, cfg: dict, wanted: list[str] | None = None) -> dict:
    """Whether an app takes its skills from the owner's plugins: the marketplace is
    registered and some of the owner's plugins are enabled. Counts the plugins of the
    owner's set that are on, and says whether the Apple skills' author is registered."""
    data = settings.get("data") or {}
    enabled_all = data.get("enabledPlugins") if isinstance(data.get("enabledPlugins"), dict) else {}
    market = cfg["marketplace"]
    owners = list(cfg["plugins"])
    if wanted is not None:  # the app's own list in fleet.json: the others are off on purpose
        owners = [n for n in owners if f"{n}@{market}" in wanted]
    on = sorted(n for n in owners if enabled_all.get(f"{n}@{market}") is True)
    registered = _registered(data, market, cfg["repo"])
    apple = _registered(data, cfg["apple_marketplace"], cfg["apple_repo"])
    apple_on = enabled_all.get(f"{cfg['apple_plugin']}@{cfg['apple_marketplace']}") is True
    return {"state": settings.get("state", "missing"), "takes": bool(registered and on),
            "registered": registered, "enabled": on, "not_enabled": [n for n in owners if n not in on],
            "expected": len(owners), "apple_registered": apple, "apple_enabled": apple_on}


def compare_maps(template: dict[str, str], app: dict[str, str]) -> dict:
    same = sorted(k for k in template if k in app and template[k] == app[k])
    differs = sorted(k for k in template if k in app and template[k] != app[k])
    missing = sorted(k for k in template if k not in app)
    only = sorted(k for k in app if k not in template)
    return {"same": len(same), "differs": differs, "missing": missing, "only_in_app": only}


def compare_trees(template_root: Path, app_root: Path, kind: str = "app",
                  not_ours: set[str] | None = None, history: bool = False,
                  plugin_cfg: dict | None = None, plugin_hashes: dict[str, str] | None = None,
                  wanted: list[str] | None = None) -> dict:
    skill_glob = ".claude/skills/*/SKILL.md" if kind == "app" else "plugins/*/skills/*/SKILL.md"
    t_all = skill_hashes(template_root, ".claude/skills/*/SKILL.md")
    a_sk = skill_hashes(app_root, skill_glob)
    outside_names = outside_skill_names(template_root)
    t_sk = {k: v for k, v in t_all.items() if k not in outside_names}
    t_out = {k: v for k, v in t_all.items() if k in outside_names}
    skills = compare_maps(t_sk, a_sk)
    not_ours = not_ours or set()
    gone = formerly_copied_names(template_root)
    skills["only_in_app"] = sorted(k for k in a_sk if k not in t_all and k not in not_ours and k not in gone)
    skills["not_ours"] = sorted(k for k in a_sk if k in not_ours and k not in t_all)
    out = compare_maps(t_out, a_sk)
    plugins = None
    if kind == "app" and plugin_cfg:
        plugins = plugin_setup(read_settings(app_root), plugin_cfg, wanted)
    takes = bool(plugins and plugins["takes"])
    if takes:
        # The plugin supplies the skills: a skill the app does not carry is not missing.
        skills["missing"] = []
        out["missing"] = []
        theirs = plugin_hashes if plugin_hashes is not None else t_sk
        skills["shadows"] = sorted(k for k in a_sk if k in theirs and a_sk[k] != theirs[k])
    if kind == "app":
        up_in = {**skills, "differs": sorted(skills["differs"] + (out["differs"] if takes else []))}
        skills["upstream"] = upstream(template_root, app_root, up_in, skill_glob, history)
    skills["template_total"] = len(t_sk)
    skills["app_total"] = len(a_sk)
    skills["outside"] = {"total": len(t_out), "same": out["same"],
                         "differs": out["differs"], "missing": out["missing"]}

    shared = {}
    for label, pats in (("tools", ["tools/**/*"]), ("docs", ["docs/**/*"]),
                        ("workflows", [".github/workflows/*"])):
        t = tree_hashes(template_root, pats)
        a = tree_hashes(app_root, pats)
        both = [k for k in t if k in a]
        differ = sorted(k for k in both if t[k] != a[k])
        shared[label] = {"in_both": len(both), "same": len(both) - len(differ),
                         "differs": differ[:LIST_CAP], "differs_count": len(differ),
                         "template_total": len(t), "app_total": len(a)}

    agents = (app_root / "AGENTS.md").is_file()
    claude = app_root / "CLAUDE.md"
    claude_md = claude.is_file()
    imports = claude_md and "@AGENTS.md" in claude.read_text(errors="replace")
    return {"skills": skills, "agents_md": agents, "claude_md": claude_md,
            "claude_imports_agents": bool(imports), "shared": shared,
            "plugins": plugins, "measure": measure(skills, kind, plugins)}


def upstream(template_root: Path, app_root: Path, skills: dict, skill_glob: str, history: bool) -> dict:
    """Skills the template could gain from this app: those only here, with their
    description line, and each differing skill sorted by which side is newer."""
    tg = SkillGit(template_root) if history else None
    ag = SkillGit(app_root) if history else None
    rows: dict[str, list] = {d: [] for d in DIRECTIONS}
    for name in skills["differs"]:
        direction, basis, dates = skill_direction(name, tg, ag)
        rows[direction].append({"name": name, "basis": basis, **dates})
    only = []
    for name in skills["only_in_app"]:
        d = ag.date(name) if ag else None
        only.append({"name": name, "description": skill_description(app_root / skill_glob.replace("*/SKILL.md", f"{name}/SKILL.md", 1)),
                     "date": d.date().isoformat() if d else None})
    return {**rows, "only_in_app": only, "history": bool(history and tg and ag and tg.ok and ag.ok)}


def plugin_measure(skills: dict, plugins: dict) -> str:
    on = f"{len(plugins['enabled'])} of {plugins['expected']}"
    apple = "the Apple skills' author is registered" if plugins["apple_registered"] else "the Apple skills' author is not registered"
    out = skills["outside"]
    same = skills["same"] + out["same"]
    differ = len(skills["differs"]) + len(out["differs"])
    only = len(skills["only_in_app"])
    carried = skills["app_total"]
    head = f"Takes its skills from the owner's plugins ({on} on; {apple})."
    if not carried:
        return head + " Carries no skill files."
    bits = [f"{same} match{'es' if same == 1 else ''} the template"] if same else []
    if differ:
        bits.append(f"{differ} differ")
    if only:
        bits.append(f"{only} only here")
    return f"{head} Carries {plural_s(carried, 'skill file', 'skill files')}: {', '.join(bits)}."


def plural_s(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def measure(skills: dict, kind: str = "app", plugins: dict | None = None) -> str:
    if kind == "app" and plugins and plugins["takes"]:
        return plugin_measure(skills, plugins)
    total = skills["template_total"]
    cur = skills["same"]
    out = skills.get("outside") or {"total": 0}
    if kind == "plugin":
        if out["total"]:
            own = f"holds all {total} of the owner's skills" if not skills["missing"] else \
                f"holds {total - len(skills['missing'])} of the owner's {total} skills, {len(skills['missing'])} not packaged"
            s = f"{own}, {cur} matching the template and {len(skills['differs'])} differing"
            return s + f"; the {out['total']} others in the template are outside authors' skills kept as reviewed copies"
        s = f"{cur} of {skills['app_total']} packaged skills match the template, {len(skills['differs'])} differ"
        return s + f", {len(skills['missing'])} template skills not packaged"
    if not out["total"]:
        s = f"{cur} of {total} skills current, {len(skills['differs'])} differ, {len(skills['missing'])} missing"
    else:
        s = f"{cur} of {total} of the owner's skills current, {len(skills['differs'])} differ, {len(skills['missing'])} missing"
        s += f"; {out['same']} of {out['total']} outside skills current, {len(out['differs'])} differ, {len(out['missing'])} missing"
    if skills["only_in_app"]:
        s += f", {len(skills['only_in_app'])} only here"
    return s


def shallow_clone(repo: str, branch: str, dest: Path) -> None:
    r = subprocess.run(
        ["git", "clone", "--quiet", "--depth", "1", "--branch", branch,
         f"https://github.com/{repo}.git", str(dest)],
        capture_output=True, text=True, timeout=300,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if r.returncode != 0:
        raise RuntimeError(f"could not clone {repo}@{branch}: {r.stderr.strip().splitlines()[-1] if r.stderr.strip() else r.returncode}")


def history_clone(repo: str, branch: str, dest: Path, checkout: bool = True) -> bool:
    """A clone with every commit and tree but no old file contents, enough to ask which
    commit last touched a skill and which versions it has held. Falls back to a shallow
    clone, with no history, when the host refuses a partial one."""
    r = subprocess.run(
        ["git", "clone", "--quiet", "--filter=blob:none", *([] if checkout else ["--no-checkout"]),
         "--branch", branch, f"https://github.com/{repo}.git", str(dest)],
        capture_output=True, text=True, timeout=600,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if r.returncode == 0:
        return True
    shutil.rmtree(dest, ignore_errors=True)
    shallow_clone(repo, branch, dest)
    return False



# ---------------------------------------------------------- notes and work

def git_show(clone: Path, path: str, ref: str = "HEAD") -> str | None:
    """A file's text on the branch, or None when the branch does not have it."""
    r = subprocess.run(["git", "-C", str(clone), "show", f"{ref}:{path}"], capture_output=True, timeout=120)
    if r.returncode == 0:
        return r.stdout.decode("utf-8", "replace")
    err = r.stderr.decode("utf-8", "replace")
    if "does not exist" in err or "exists on disk, but not in" in err or "bad revision" in err and ":" in err:
        return None
    raise RuntimeError(err.strip().splitlines()[-1] if err.strip() else "git show failed")


def head_sha(clone: Path) -> str:
    r = subprocess.run(["git", "-C", str(clone), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise RuntimeError("could not read the branch's newest commit")
    return r.stdout.strip()


def src_notes(entry: dict, clone: Path, owner_words: list[str]) -> dict:
    """Quotations and counts from the app's own state files, and its parity file."""
    ref = head_sha(clone)
    names = entry.get("state_files") or statefiles.DEFAULT_FILES
    files, why = {}, {}
    for name in names:
        try:
            files[name] = git_show(clone, name, ref)
        except Exception as e:  # one unreadable file never hides the others
            files[name], why[name] = None, str(e)[:160]
    out = statefiles.read_app(files, entry["repository"], ref, owner_words, why)
    out["ref"] = ref
    par = entry.get("parity", {"file": "PARITY.md"})
    out["parity"] = None
    if par:
        try:
            text = git_show(clone, par["file"], ref)
        except Exception as e:
            out["parity"] = {"error": f"Could not read {par['file']}: {str(e)[:120]}"}
        else:
            if text is None:
                out["parity"] = {"missing": par["file"]}
            else:
                rows = statefiles.parity_rows(text, par.get("heading"))
                out["parity"] = {"file": par["file"], "under_way": rows["under_way"],
                                 "planned": [{"text": f"{r['feature']}: planned on {', '.join(r['platforms'])}.",
                                              "feature": r["feature"], "platforms": r["platforms"],
                                              "source": {"label": f"{par['file']}", "url": statefiles.blob_url(entry["repository"], ref, par["file"], r["line"])}}
                                             for r in rows["planned"]]}
    return out


def src_issues(gh: GitHub, entry: dict, t: dt.datetime) -> list[dict]:
    """Open issues, oldest first, with no author names: only whether a person, a form, or a bot opened it."""
    repo = entry["repository"]
    rows = gh.get(f"/repos/{repo}/issues", {"state": "open", "sort": "created", "direction": "asc", "per_page": 30})
    out = []
    for i in rows:
        if "pull_request" in i:
            continue
        kind = "bot" if (i.get("user") or {}).get("type") == "Bot" else \
            "form" if re.search(r"^### ", i.get("body") or "", re.M) else "person"
        out.append({"title": _clip(i.get("title"), 160), "url": i["html_url"], "number": i["number"],
                    "created_at": i["created_at"], "opened_by": kind})
    return out


def src_merged(gh: GitHub, repo: str) -> list[dict]:
    """Recently closed pull requests that were merged, the fields work.py reads."""
    rows = gh.get(f"/repos/{repo}/pulls", {"state": "closed", "sort": "updated", "direction": "desc", "per_page": 100})
    keep = ("number", "title", "merged_at", "merge_commit_sha", "html_url", "body")
    return [{**{k: r.get(k) for k in keep}, "head": {"ref": (r.get("head") or {}).get("ref", "")},
             "user": {"login": (r.get("user") or {}).get("login", ""), "type": (r.get("user") or {}).get("type")}}
            for r in rows if r.get("merged_at")]


def src_work(clone: Path, prs: list[dict], week_list: list[dict], tz: str, ticks: list[str], full: bool) -> dict:
    commits = work.read_commits(clone)
    return work.summarize(commits, prs, week_list, tz, ticks, full)


LOG_LINE = re.compile(r"^((?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, 20\d{2}, \d{1,2}:\d{2} [AP]M) \| (.+)$")


def fleet_runs(text: str, tz_name: str) -> tuple[list[dict], list[str]]:
    """Scheduled runs from reviews/LOG.md lines; a line that does not parse is reported, never guessed."""
    from zoneinfo import ZoneInfo
    runs, bad = [], []
    for line in text.splitlines():
        if not line.strip() or not re.match(r"^[A-Z][a-z]+ \d", line):
            continue
        m = LOG_LINE.match(line.strip())
        if not m:
            bad.append(line.strip()[:120])
            continue
        when = dt.datetime.strptime(m[1], "%B %d, %Y, %I:%M %p").replace(tzinfo=ZoneInfo(tz_name))
        runs.append({"when": iso(when.astimezone(dt.timezone.utc)), "task": "weekly reviewer", "outcome": m[2].strip()})
    return runs, bad


def src_fleet(root: Path, tz_name: str) -> dict:
    out = {"ticks": [], "scheduled_runs": [], "unparsed": []}
    loop = root / "LOOP.md"
    if loop.is_file():
        out["ticks"] = statefiles.tick_dates(loop.read_text())
    log = root / "reviews" / "LOG.md"
    if log.is_file():
        out["scheduled_runs"], out["unparsed"] = fleet_runs(log.read_text(), tz_name)
    return out


# ---------------------------------------------------------------------- main

def live_versions(pulse: dict | None, listing: dict | None) -> list[dict]:
    """Versions people can get now, from Pulse's store rows and the App Store's public listing.

    Test tracks (Internal, Beta) are not what people get. The listing supplies the date
    for an App Store version Pulse already names, and its own row when Pulse is silent.
    """
    out = []
    rows = (pulse or {}).get("stores", []) if pulse and not pulse.get("unreadable") else []
    for s in rows:
        v = s.get("live") if s.get("class") in ("live", "flight") else None
        plat = s.get("platform") or s["store"]
        if not v or plat in ("Internal", "Beta", "Alpha"):
            continue
        out.append({"store": s["store"], "platform": s["store"] if plat == "Production" else plat, "version": v, "date": s.get("since")})
    if listing and listing.get("status") == "ok" and listing.get("version"):
        apple = [r for r in out if r["store"] == "App Store"]
        if apple:
            for r in apple:
                if r["version"] == listing["version"] and not r["date"]:
                    r["date"] = listing.get("released")
        else:
            out.append({"store": "App Store", "platform": "App Store", "version": listing["version"], "date": listing.get("released")})
    return out


def src_surfaces(entry: dict, t: dt.datetime, fetcher=surfaces.fetch) -> dict | None:
    """Public-page facts, and the App Store listing's support link and live version."""
    public = entry.get("public")
    if not public:
        return None
    out = surfaces.check_app(public, t.date(), fetcher)
    listing = surfaces.apple_listing(entry.get("stores") or {}, fetcher)
    if listing and listing.get("support_url"):
        surfaces.support_points(listing, out["pages"])
    out["store"] = listing
    return out


def src_promotion(clone: Path, live: list[dict]) -> dict | None:
    text = git_show(clone, "PROMOTION.md", head_sha(clone))
    if text is None:
        return None
    parsed = promotion.read(text)
    parsed["unannounced"] = promotion.unannounced(parsed, live)
    return parsed


def src_uploads(gh: GitHub, entry: dict, clone: Path) -> dict:
    """Successful runs of the workflows that upload a test build, by store family, each with
    the version in the repository at the commit it built. A row with no version stands for
    something that could not be read; a family with no key has no upload workflow to read."""
    out: dict = {}
    runs: list[tuple[str, dict]] = []
    for name, family in pathway.UPLOAD_WORKFLOWS.items():
        unread = {"sha": None, "url": None, "version": None}
        try:
            got = gh.get(f"/repos/{entry['repository']}/actions/workflows/{name}/runs",
                         {"status": "success",
                          "per_page": 100 if name == pathway.BUILD_AND_UPLOAD else 20}, allow_404=True)
            source = git_show(clone, f".github/workflows/{name}", head_sha(clone)) if got else None
        except RuntimeError:
            out.setdefault(family, []).append(unread)
            continue
        if got is None:
            continue
        if name != pathway.BUILD_AND_UPLOAD:
            out.setdefault(family, [])
        runs += [(family, r) for r in got.get("workflow_runs", [])
                 if pathway.uploads_a_build(name, source, r)]
    versions = versions_at(clone, entry["version_file"], {r["head_sha"] for _, r in runs})
    for family, r in runs:
        sha = r["head_sha"]
        # An app whose only uploader also runs checks can prove a build, never that there is none.
        rows = out.setdefault(family, [{"sha": None, "url": None, "version": None}])
        rows.append({"sha": sha, "url": r["html_url"], "version": versions.get(sha)})
    return out


def _git(clone: Path, *args: str, text: str | None = None) -> subprocess.CompletedProcess:
    """git that never goes to the network for a missing object."""
    return subprocess.run(["git", "-C", str(clone), *args], capture_output=True, text=True, input=text,
                          errors="replace", timeout=300, env={**os.environ, "GIT_NO_LAZY_FETCH": "1"})


def fetch_objects(clone: Path, oids: list[str]) -> None:
    """Many missing file contents in one request, where a partial clone would ask once for each."""
    subprocess.run(["git", "-C", str(clone), "-c", "fetch.negotiationAlgorithm=noop", "fetch", "origin",
                    "--no-tags", "--no-write-fetch-head", "--recurse-submodules=no",
                    "--filter=blob:none", "--stdin"], input="".join(f"{o}\n" for o in oids),
                   capture_output=True, text=True, timeout=300,
                   env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})


def versions_at(clone: Path, path: str, shas: set[str]) -> dict[str, str | None]:
    """The version `path` held at each commit that the clone can answer for."""
    blobs = {}
    for sha in shas:
        row = _git(clone, "ls-tree", sha, "--", path).stdout.split()
        if len(row) > 2:
            blobs[sha] = row[2]
    wanted = sorted(set(blobs.values()))
    for _ in (1, 2):  # once more when the first request drops
        missing = [o for o in wanted if _git(clone, "cat-file", "-e", o).returncode != 0]
        if not missing:
            break
        fetch_objects(clone, missing)
    read = {}
    for oid in wanted:
        got = _git(clone, "cat-file", "blob", oid)
        read[oid] = pathway.number(parse_version(got.stdout)["version"]) if got.returncode == 0 else None
    return {sha: read[oid] for sha, oid in blobs.items()}


def changed_between(clone: Path, a: str, b: str) -> list[str] | None:
    r = subprocess.run(["git", "-C", str(clone), "diff", "--name-only", "--no-renames", a, b],
                       capture_output=True, text=True, timeout=120)
    return r.stdout.splitlines() if r.returncode == 0 else None


def in_repository(clone: Path, path: str) -> bool | None:
    r = subprocess.run(["git", "-C", str(clone), "ls-tree", "--name-only", "HEAD", "--", path],
                       capture_output=True, text=True, timeout=60)
    return bool(r.stdout.strip()) if r.returncode == 0 else None


def src_pathway(gh: GitHub, entry: dict, app: dict, clone: Path) -> dict | None:
    """The stage of the app's current version (tools/pathway.py)."""
    if not entry.get("version_file"):
        return None
    ref = head_sha(clone)
    names = list(entry.get("state_files") or statefiles.DEFAULT_FILES) + ["DECISIONS.md"]

    def text(name):
        try:
            return git_show(clone, name, ref)
        except (RuntimeError, subprocess.TimeoutExpired):
            return pathway.UNREAD
    return pathway.read_app(entry, app, {n: text(n) for n in names}, text("VERSIONS.json"),
                            src_uploads(gh, entry, clone), ref,
                            lambda a, b: changed_between(clone, a, b),
                            lambda p: in_repository(clone, p))


def pathway_or_unread(errors: list, gh: GitHub, entry: dict, app: dict, clone: Path | None) -> dict | None:
    """The app's path; with no clone, or a failure on the way, a path that says it was not read."""
    got = isolated(errors, entry["id"], "version path", lambda: src_pathway(gh, entry, app, clone)) if clone else None
    return got or pathway.not_read(entry)


def src_rollouts(gh: GitHub, repo: str, apps: list[dict], t: dt.datetime) -> list[dict]:
    rows = gh.get(f"/repos/{repo}/issues", {"labels": "rollout", "state": "all", "sort": "created", "direction": "desc", "per_page": 50})
    keep = []
    for r in rollouts.read(rows, apps):
        if r["state"] == "closed" and r["closed_at"] and (t - dt.datetime.fromisoformat(r["closed_at"].replace("Z", "+00:00"))).days > 60:
            continue
        keep.append(r)
    return keep


def latest_digest(root: Path, repo: str) -> dict | None:
    names = sorted(p.name for p in (root / "digests").glob("*.md")) if (root / "digests").is_dir() else []
    if not names:
        return None
    return {"name": names[-1][:-3], "url": f"https://github.com/{repo}/blob/main/digests/{names[-1]}"}


def isolated(errors: list, app_id: str, source: str, fn):
    try:
        return fn()
    except Exception as e:  # one source never blanks the page
        errors.append({"source": source, "app": app_id, "message": str(e)[:300]})
        return None


def collect(manifest: dict, gh: GitHub, only: set[str] | None = None, with_drift: bool = True,
            root: Path = ROOT) -> dict:
    t = now()
    entries = [e for e in manifest["apps"] if not only or e["id"] in only]
    errors: list[dict] = []
    tmp = Path(tempfile.mkdtemp(prefix="hsfleet-"))
    apps = []
    pulls: list[dict] = []
    merged_by_repo: dict[str, list[dict]] = {}
    issues_by_repo: dict[str, list[dict]] = {}
    seen_repos: set[str] = set()
    pulls_read: set[str] = set()
    template_history: list[bool] = []
    sync_template = None
    plugin_cfg = manifest.get("plugins")
    plugin_hashes = None
    week_cfg = {**work.DEFAULT_WEEK, **(manifest.get("week") or {})}
    week_list = work.weeks(t, week_cfg)
    owner_words = manifest.get("owner_words") or statefiles.DEFAULT_OWNER_WORDS
    per_app_work: dict[str, dict] = {}
    try:
        if plugin_cfg and with_drift:
            def read_plugin_hashes():
                d = tmp / "plugin-source"
                shallow_clone(plugin_cfg["repo"], plugin_cfg.get("branch", "main"), d)
                return skill_hashes(d, "plugins/*/skills/*/SKILL.md")
            plugin_hashes = isolated(errors, "universal-app-skills", "plugin skill list", read_plugin_hashes)
        template_dir = None
        if with_drift:
            tdir = tmp / "template"
            ok = isolated(errors, "template", "drift", lambda: (
                template_history.append(history_clone(manifest["template"], "main", tdir)), True)[1])
            template_dir = tdir if ok else None
            if template_dir and template_history and template_history[0]:
                sync_template = isolated(errors, "template", "sync manifest", lambda: sync_apps.Template(tdir))
        for e in entries:
            a = {k: e[k] for k in ("id", "name", "kind", "repository", "branch", "platforms",
                                   "site", "pulse", "stores", "platforms_basis", "active", "local_dir") if k in e}
            a["repository_url"] = f"https://github.com/{e['repository']}"
            a["github"] = isolated(errors, e["id"], "github", lambda: src_github(gh, e, t))
            if e["repository"] not in seen_repos:
                seen_repos.add(e["repository"])
                capped: list[int] = []
                got = isolated(errors, e["id"], "pull requests", lambda: src_pulls(
                    gh, e["repository"], e["repository"] == manifest["template"], t, bool(e.get("guards_by_owner")),
                    capped))
                if capped:
                    many = f"{capped[0]} or more" if capped[0] >= 100 else str(capped[0])
                    errors.append({"source": "pull requests", "app": e["id"],
                                   "message": f"only the newest {PR_CAP} of {many} open pull requests were read"})
                elif got is not None:     # a capped list cannot say that a pull request is closed
                    pulls_read.add(e["repository"])
                for row in got or []:
                    row["app"] = e["id"]
                    row["app_name"] = e["name"]
                    pulls.append(row)
                merged_by_repo[e["repository"]] = isolated(errors, e["id"], "merged pull requests",
                                                           lambda: src_merged(gh, e["repository"])) or []
                issues_by_repo[e["repository"]] = isolated(errors, e["id"], "issues",
                                                           lambda: src_issues(gh, e, t))
            a["issues"] = issues_by_repo.get(e["repository"]) if e["branch"] == "main" else None
            a["release"] = isolated(errors, e["id"], "release", lambda: src_release(gh, e))
            a["workflows"] = isolated(errors, e["id"], "workflows", lambda: src_workflows(gh, e))
            a["version"] = isolated(errors, e["id"], "version", lambda: src_version(gh, e))
            a["pulse_data"] = src_pulse(e, t)
            a["merged"] = [{k: r.get(k) for k in ("number", "title", "merged_at")} | {"url": r.get("html_url")}
                           for r in merged_by_repo.get(e["repository"], [])
                           if r.get("merged_at") and (t - dt.datetime.fromisoformat(r["merged_at"].replace("Z", "+00:00"))).days <= 35
                           ][:40] if e["branch"] == "main" else []
            a["surfaces"] = isolated(errors, e["id"], "public pages", lambda: src_surfaces(e, t))
            a["live_versions"] = live_versions(a["pulse_data"], (a["surfaces"] or {}).get("store"))
            a["drift"] = None
            drifts = with_drift and e.get("drift", True) is not False and template_dir
            clone = None
            full = False
            if e["id"] == "template" and template_dir:
                clone, full = template_dir, bool(template_history and template_history[0])
            else:
                def do_clone(e=e):
                    d = tmp / e["id"]
                    return d, history_clone(e["repository"], e["branch"], d, checkout=bool(drifts))
                got = isolated(errors, e["id"], "clone", do_clone)
                if got:
                    clone, full = got
            if drifts and clone:
                def do_drift(e=e, clone=clone, full=full):
                    kind = "plugin" if e.get("drift") == "plugin" else "app"
                    return compare_trees(template_dir, clone, kind, set(e.get("skills_not_ours", [])),
                                         bool(kind == "app" and full and template_history and template_history[0]),
                                         plugin_cfg, plugin_hashes, e.get("plugins"))
                a["drift"] = isolated(errors, e["id"], "drift", do_drift)
            a["sync"] = None
            if drifts and clone and sync_template and sync_apps.syncable([e]):
                a["sync"] = isolated(errors, e["id"], "template sync plan", lambda: sync_apps.plan_app(
                    sync_template, clone, e["id"], manifest.get("accepted", []), cap=SYNC_LIST_CAP,
                    add_new_files=(e.get("sync") or {}).get("add_new_files", True),
                    also_add=(e.get("sync") or {}).get("also_add", [])))
            a["next"] = None
            a["work"] = None
            a["promotion"] = None
            if clone:
                a["promotion"] = isolated(errors, e["id"], "PROMOTION.md", lambda: src_promotion(clone, a["live_versions"]))
            a["pathway"] = pathway_or_unread(errors, gh, e, a, clone)
            if clone:
                a["next"] = isolated(errors, e["id"], "notes", lambda: src_notes(e, clone, owner_words))
                ticks = (a["next"] or {}).get("ticks", [])
                a["work"] = isolated(errors, e["id"], "commits", lambda: src_work(
                    clone, merged_by_repo.get(e["repository"], []), week_list, week_cfg["time_zone"], ticks, full))
                if a["work"]:
                    per_app_work[e["id"]] = a["work"]
            apps.append(a)
        work.link_sessions(per_app_work)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    fleet = src_fleet(root, week_cfg["time_zone"])
    fleet_repo = manifest.get("fleet_repository")
    rollout_list = isolated(errors, "fleet", "rollouts", lambda: src_rollouts(
        gh, fleet_repo, [{"id": x["id"], "name": x["name"]} for x in apps if x.get("kind") == "app"], t)) if fleet_repo else None
    upkeep = work.upkeep(merged_by_repo)
    from zoneinfo import ZoneInfo
    today = t.astimezone(ZoneInfo(week_cfg["time_zone"])).date()
    asked: dict[tuple, bool | None] = {}

    def pr_is_open(repo: str, number: int):
        """From the open pull requests already read; one REST call for a repository not in the fleet.
        None when it cannot be told, which never drops an item."""
        if (repo, number) in asked:
            return asked[(repo, number)]
        if repo in pulls_read:
            ans = any(p["repository"] == repo and p["number"] == number for p in pulls)
        elif repo in seen_repos:
            ans = None
        else:
            got = isolated(errors, "fleet", "hand-off check", lambda: gh.get(f"/repos/{repo}/pulls/{number}", allow_404=True))
            ans = (got.get("state") == "open") if got else None
        asked[(repo, number)] = ans
        return ans

    by_id = {e["id"]: e for e in entries}
    for a in apps:
        a["handoff"] = handoffs.load(root, a["id"], today, pr_is_open, errors)
        if a.get("next"):
            a["next"]["candidates"] = handoffs.still_current(a["next"].get("candidates") or [], handoffs.retired_notes(root, a["id"]))
        a["standards"] = standards.compute(a, by_id.get(a["id"]), rollout_list or [], pulls)
    return {"collected_at": iso(t), "template": manifest["template"],
            "template_commit": sync_template.commit if sync_template else None,
            "api_calls": gh.calls, "errors": errors, "apps": apps,
            "pull_requests": pulls, "weeks": week_list, "week_config": week_cfg,
            "upkeep": upkeep, "fleet": fleet, "rollouts": rollout_list or [], "fleet_repository": fleet_repo,
            "digest": latest_digest(root, fleet_repo) if fleet_repo else None,
            "accepted": manifest.get("accepted", []), "owner_words": owner_words,
            **({"name": manifest["name"]} if manifest.get("name") else {}),
            "standard_columns": [{"key": k, "name": n} for k, n in standards.COLUMNS],
            "handoff_series": handoffs.load_series(root, errors)}


def token() -> str | None:
    found = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if found:
        return found
    try:                                    # the owner's signed-in connection; never printed
        r = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=5)
        return r.stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only")
    ap.add_argument("--no-drift", action="store_true")
    args = ap.parse_args()
    manifest = json.loads(MANIFEST.read_text())
    only = set(args.only.split(",")) if args.only else None
    data = collect(manifest, GitHub(token()), only, not args.no_drift)
    for a in data["apps"]:
        d = a["drift"]["measure"] if a.get("drift") else "no drift measure"
        lc = (a.get("github") or {}).get("last_commit") or {}
        print(f"{a['name']}: last commit {lc.get('date', 'unknown')}; {d}")
        if a.get("pathway"):
            print(f"  version path: {a['pathway']['line']}")
    for e in data["errors"]:
        print(f"error: {e['app']} {e['source']}: {e['message']}", file=sys.stderr)
    readable = sum(1 for a in data["apps"] if a.get("github"))
    if not args.dry_run:
        OUT.parent.mkdir(exist_ok=True)
        if readable == 0:
            print("nothing could be collected; data/fleet.json left as it was", file=sys.stderr)
            return 1
        OUT.write_text(json.dumps(data, indent=1, sort_keys=False) + "\n")
        print(f"wrote {OUT.relative_to(ROOT)}: {len(data['apps'])} apps, {len(data['errors'])} errors, {data['api_calls']} API calls")
    return 0


if __name__ == "__main__":
    sys.exit(main())
