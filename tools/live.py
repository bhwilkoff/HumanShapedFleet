#!/usr/bin/env python3
"""The fleet page's rules run over local, just-fetched checkouts, for a session brief.

  python3 tools/live.py --app <id> --brief --dir <checkout> --ref <ref>
  python3 tools/live.py --all

State files are read with `git show <ref>:<file>` by tools/statefiles.py, the one
reader of those files. GitHub adds failing checks and open pull requests by tier
(2 seconds at most, skipped with --offline). The owner's hand-offs come from this
checkout. Pull request titles are untrusted text and are never printed.
Standard library only; this script writes nothing.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(os.environ.get("FLEET_ROOT") or Path(__file__).resolve().parent.parent).resolve()   # the data
sys.path.insert(0, str(Path(__file__).resolve().parent))
import handoffs  # noqa: E402
import pathway  # noqa: E402
import statefiles  # noqa: E402
import tiers  # noqa: E402

API = "https://api.github.com"
GITHUB_LIMIT, PR_LIMIT, LINES = 2.0, 8, 5
FAILED = {"failure", "timed_out", "startup_failure", "action_required"}
DEADLINE = [float("inf")]           # --budget as one clock, git calls included


def git(clone: Path, *args: str, timeout: float = 2.0, env=None) -> str | None:
    timeout = min(timeout, DEADLINE[0] - time.monotonic())
    if timeout <= 0.02:
        return None
    try:
        r = subprocess.run(["git", "-C", str(clone), *args], capture_output=True, text=True,
                           errors="replace", timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def manifest() -> dict:
    return json.loads((ROOT / "fleet.json").read_text())


def checkout_of(app: dict) -> Path | None:
    p = ROOT.parent / app.get("local_dir", "")
    return p if app.get("local_dir") and (p / ".git").exists() else None


# ------------------------------------------------------------------- sources

def notes(app: dict, clone: Path, ref: str, owner_words) -> dict:
    files, why = {}, {}
    unread = False
    for name in app.get("state_files") or statefiles.DEFAULT_FILES:
        files[name] = git(clone, "show", f"{ref}:{name}")
        unread = unread or (files[name] is None and time.monotonic() >= DEADLINE[0] - 0.02)
        # In the template itself an unfilled file is a new app's first steps, not work here.
        if app.get("kind") == "template" and files[name] and "[APP NAME]" in files[name].split("\n", 1)[0]:
            files[name] = ""
    return {**statefiles.read_app(files, app["repository"], ref, owner_words, why), "unread": unread}


def state_lines(found: dict) -> list[str]:
    return [f"- {c['text']} ({c['file']}, {c['section']})" for c in found["candidates"]]


def next_lines(app_id: str) -> list[str]:
    """The hand-off's next step, which the page shows ahead of the state files."""
    doc = handoffs.load(ROOT, app_id, dt.date.today(), lambda *_: None, [])
    nx = (doc or {}).get("next")
    return [f"- {nx['title']} (hand-off, read {doc['checked_on']})"] if nx else []


def handoff_lines(app_id: str, today: dt.date, pr_is_open) -> list[str]:
    doc = handoffs.load(ROOT, app_id, today, pr_is_open, [])
    items = (doc or {}).get("for_you") or []
    if not items:
        return []
    stale = " (not reread in two weeks)" if doc.get("stale") else ""
    return [f"- Waiting on the owner: {len(items)}. First: {items[0]['title']}{stale}"]


def version_lines(app: dict, clone: Path, ref: str) -> list[str]:
    """The version pathway's line as last collected (data/fleet.json). Computing it takes
    far more GitHub calls than a brief has time for, so it is read and dated, and the
    version at `ref` is checked against it."""
    if not app.get("version_file"):
        return []
    found = []
    for text in (git(ROOT, "show", "origin/main:data/fleet.json"), read_text(ROOT / "data" / "fleet.json")):
        try:
            data = json.loads(text or "")
            when = dt.datetime.fromisoformat(data["collected_at"].replace("Z", "+00:00"))
            line = next(a for a in data["apps"] if a["id"] == app["id"])["pathway"]
            found.append((when, line["version"], line["line"]))
        except (ValueError, KeyError, TypeError, AttributeError, StopIteration):
            continue
    if not found:
        return []
    when, version, line = max(found, key=lambda f: f[0])
    when = when.astimezone(ZoneInfo((data.get("week_config") or {}).get("time_zone", "UTC")))
    said = f"{when:%b} {when.day}, {when.strftime('%I:%M %p').lstrip('0')}"
    source = git(clone, "show", f"{ref}:{app['version_file']}")
    m = re.search(r"^\s*MARKETING_VERSION\s*=\s*(\S+)", source or "", re.M)
    here = pathway.number(m[1]) if m else None
    if not here:
        return [f"- Version path (collected {said}; the version here was not read): {line}"]
    if here != version:
        return [f"- Version path: {here} is here; the collection of {said} saw {line}"]
    return [f"- Version path (collected {said}): {line}"]


def read_text(path: Path) -> str | None:
    try:
        return path.read_text()
    except OSError:
        return None


def token() -> str | None:
    found = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if found:
        return found
    try:                                    # the owner's signed-in connection; never printed
        r = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=1)
        return r.stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        return None


def get(path: str, tok: str | None, timeout: float):
    base = os.environ.get("FLEET_GITHUB_API") or API
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "hsFleet-brief"}
    if tok and base == API:
        headers["Authorization"] = f"Bearer {tok}"
    try:
        with urllib.request.urlopen(urllib.request.Request(base + path, headers=headers), timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as err:
        err.close()         # an answer that is an error still holds its connection
        raise


def github(repo: str, sha: str, is_template: bool, limit: float) -> tuple[dict, list[str]]:
    """Whatever GitHub answers inside `limit` seconds, and what did not."""
    out: dict = {}
    end = time.monotonic() + limit
    tok = token()

    def left():
        return max(end - time.monotonic(), 0.05)

    def checks():
        runs = get(f"/repos/{repo}/commits/{sha}/check-runs?per_page=100", tok, left())["check_runs"]
        out["failing"] = sorted({r["name"] for r in runs if r.get("conclusion") in FAILED})

    def one_check(p, failed: dict):
        sha_ = (p.get("head") or {}).get("sha")
        if sha_:
            runs = get(f"/repos/{repo}/commits/{sha_}/check-runs?per_page=100", tok, left())["check_runs"]
            failed[p["number"]] = any(r.get("conclusion") in FAILED for r in runs)

    def pulls():
        rows = get(f"/repos/{repo}/pulls?state=open&per_page=30", tok, left())
        out["open"] = [p["number"] for p in rows]
        tiered = {}

        def one(p):
            files = get(f"/repos/{repo}/pulls/{p['number']}/files?per_page=100", tok, left())
            user = p.get("user") or {}
            kind = tiers.author_kind(user.get("login", ""), user.get("type"), p.get("body"),
                                     (p.get("head") or {}).get("ref"))
            tiered[p["number"]] = tiers.tier_for([f["filename"] for f in files], kind, is_template,
                                                 len(files) >= 100)[0]

        out["tiers"] = tiered
        out["pr_failed"] = failed = {}
        run_all([lambda p=p: one(p) for p in rows[:PR_LIMIT]]
                + [lambda p=p: one_check(p, failed) for p in rows[:PR_LIMIT]], end)

    missed = run_all([checks, pulls], end)
    return out, (["no answer from GitHub"] if missed else [])


def run_all(jobs, end: float) -> int:
    """Run jobs together until `end`; returns how many failed or did not finish."""
    done = []

    def wrap(job):
        try:
            job()
            done.append(1)
        except Exception:  # noqa: BLE001  one source never hides the rest
            pass

    threads = [threading.Thread(target=wrap, args=(j,), daemon=True) for j in jobs]
    for t in threads:
        t.start()
    for t in threads:
        t.join(max(end - time.monotonic(), 0))
    return len(jobs) - len(done)


def github_lines(data: dict, branch: str) -> list[str]:
    lines = []
    if data.get("failing"):
        lines.append(f"- Failing checks on {branch}: {', '.join(data['failing'][:4])}")
    if data.get("open"):
        by: dict[str, list[str]] = {}
        for n in data["open"]:
            failed = data.get("pr_failed", {}).get(n)
            checks = ", checks failed" if failed else ", checks not read" if failed is None else ""
            by.setdefault(data.get("tiers", {}).get(n, "tier not read") + checks, []).append(f"#{n}")
        lines.append("- Open pull requests: " + "; ".join(f"{t}: {' '.join(ns[:6])}" for t, ns in by.items()))
    return lines


# --------------------------------------------------------------------- brief

def app_brief(app: dict, data: dict, clone: Path, ref: str, budget: float, offline: bool) -> list[str]:
    owner_words = data.get("owner_words") or statefiles.DEFAULT_OWNER_WORDS
    found = notes(app, clone, ref, owner_words)
    found["candidates"] = handoffs.still_current(found["candidates"], handoffs.retired_notes(ROOT, app["id"]))
    state = next_lines(app["id"]) + state_lines(found)
    hub, missed = {}, []
    sha = (git(clone, "rev-parse", ref) or "").strip()
    if not offline and budget > 0.2 and sha:
        hub, missed = github(app["repository"], sha, app["repository"] == data.get("template"),
                             min(GITHUB_LIMIT, budget - 0.2))
    open_prs = set(hub.get("open", []))

    def pr_is_open(repository: str, number: int):
        """True, False, or None when this brief cannot tell; only False drops an item."""
        if "open" not in hub or repository != app["repository"] or len(open_prs) >= 30:
            return None
        return number in open_prs

    extra = github_lines(hub, app.get("branch", "main"))
    extra += handoff_lines(app["id"], dt.date.today(), pr_is_open)
    if missed:
        extra.append("- GitHub did not answer in time: checks and pull requests are not all shown.")
    # One line is always left for the app's own next item.
    extra += version_lines(app, clone, ref)[:max(LINES - 1 - len(extra), 0)]
    # The app's own first item leads; the rest of its list fills what the other sources leave.
    room = max(LINES - len(extra), 1)
    if found["unread"]:
        extra.insert(0, "- The state files were not all read in time.")
        room = max(LINES - len(extra), 1)
    return (state[:room] + extra)[:LINES] or ["- Nothing is listed in the state files."]


def fetch_all(clones: list[Path], limit: float) -> None:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_SSH_COMMAND": "ssh -o BatchMode=yes"}
    run_all([lambda c=c: git(c, "fetch", "--quiet", "origin", timeout=limit, env=env) for c in clones],
            time.monotonic() + limit)


def all_brief(data: dict, budget: float, offline: bool) -> list[str]:
    owner_words = data.get("owner_words") or statefiles.DEFAULT_OWNER_WORDS
    apps = [(a, checkout_of(a)) for a in data["apps"]]
    if not offline and budget > 1:
        fetch_all(sorted({c for _, c in apps if c}), budget - 0.6)
    out = []
    for app, clone in apps:
        if not clone:
            out.append(f"- {app['name']}: no local checkout")
            continue
        found = notes(app, clone, f"origin/{app.get('branch', 'main')}", owner_words)
        state = [n.removeprefix("- ") for n in next_lines(app["id"])] + [
            c["text"] for c in handoffs.still_current(found["candidates"], handoffs.retired_notes(ROOT, app["id"]))]
        nothing = "not read in time" if found["unread"] else "no next item listed"
        out.append(f"- {app['name']}: {state[0][:110] if state else nothing}")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    which = ap.add_mutually_exclusive_group(required=True)
    which.add_argument("--app")
    which.add_argument("--all", action="store_true")
    ap.add_argument("--brief", action="store_true", help="short lines for a session (the only form)")
    ap.add_argument("--dir", help="the app's checkout (default: beside this one)")
    ap.add_argument("--ref", help="what to read state files from (default: origin/<branch>)")
    ap.add_argument("--budget", type=float, default=GITHUB_LIMIT + 0.5)
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args(argv)
    DEADLINE[0] = time.monotonic() + a.budget
    data = manifest()
    if a.all:
        print("\n".join(all_brief(data, a.budget, a.offline)))
        return 0
    app = next((x for x in data["apps"] if x["id"] == a.app), None)
    if not app:
        print(f"live.py: no app named {a.app}", file=sys.stderr)
        return 1
    clone = Path(a.dir) if a.dir else checkout_of(app)
    if not clone:
        print(f"live.py: no checkout of {a.app}", file=sys.stderr)
        return 1
    ref = a.ref or f"origin/{app.get('branch', 'main')}"
    print("\n".join(app_brief(app, data, clone, ref, a.budget, a.offline)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
