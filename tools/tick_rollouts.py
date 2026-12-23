"""Tick the boxes of open rollout issues whose linked pull request has merged.

Standard library plus `gh api` (REST only; cloud sessions block GraphQL). A box is ticked only when its own line
links a pull request in this form, https://github.com/<owner>/<repo>/pull/<n>,
and GitHub says that pull request was merged. Nothing else in the body changes.
A box with no link is never ticked here: someone says it is done.

    python3 tools/tick_rollouts.py            # ticks, closes a finished rollout
    python3 tools/tick_rollouts.py --dry-run  # says what it would do
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ghrest  # noqa: E402

ROOT = Path(os.environ.get("FLEET_ROOT") or Path(__file__).resolve().parent.parent).resolve()   # the data

BOX = re.compile(r"^(\s*[-*]\s+)\[ \](\s+.*)$")
PR = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/pull/(\d+)")


def plan(body: str, merged) -> tuple[str, list[str]]:
    """New body text and the list of ticked lines. `merged(repo, number)` answers True, False, or None."""
    out, ticked, fenced = [], [], False
    for line in (body or "").split("\n"):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        m = None if fenced else BOX.match(line)
        pr = PR.search(line) if m else None
        if m and pr and merged(pr.group(1), int(pr.group(2))) is True:
            line = f"{m.group(1)}[x]{m.group(2)}"
            ticked.append(line.strip())
        out.append(line)
    return "\n".join(out), ticked


def all_done(body: str) -> bool:
    boxes = [l for l in (body or "").split("\n") if re.match(r"^\s*[-*]\s+\[[ xX]\]", l)]
    return bool(boxes) and all(re.match(r"^\s*[-*]\s+\[[xX]\]", l) for l in boxes)


def this_repo() -> str:
    """The repository that holds the rollout issues: GITHUB_REPOSITORY, else this checkout's origin."""
    env = os.environ.get("GITHUB_REPOSITORY")
    if env:
        return env
    r = subprocess.run(["git", "-C", str(ROOT), "remote", "get-url", "origin"], capture_output=True, text=True)
    m = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", (r.stdout or "").strip())
    if not m:
        raise ghrest.GhError("could not tell which repository holds the rollouts")
    return m.group(1)


FAILED: list[str] = []


def merged_lookup(repo: str, number: int):
    try:
        d = ghrest.api(f"repos/{repo}/pulls/{number}") or {}
    except ghrest.GhError as e:
        FAILED.append(f"{repo}#{number}: {e}")
        return None  # could not check is not "not merged", and nothing is ticked on it
    return bool(d.get("merged") or d.get("merged_at"))


def main() -> int:
    dry = "--dry-run" in sys.argv
    try:
        repo = this_repo()
        rows = ghrest.api(f"repos/{repo}/issues?labels=rollout&state=open&per_page=50") or []
        issues = [i for i in rows if "pull_request" not in i]
    except ghrest.GhError as e:
        print(f"could not read rollouts: {e}")
        return 1
    if not issues:
        print("No open rollouts.")
        return 0
    code = 0
    for i in issues:
        FAILED.clear()
        body, ticked = plan(i["body"], merged_lookup)
        if FAILED:
            print(f"#{i['number']} {i['title']}: could not check {len(FAILED)} linked pull request{'s' if len(FAILED) != 1 else ''}: {FAILED[0]}")
            code = 1
        if not ticked:
            if not FAILED:
                print(f"#{i['number']} {i['title']}: nothing to tick.")
            continue
        print(f"#{i['number']} {i['title']}: ticked {len(ticked)}.")
        for t in ticked:
            print(f"  {t}")
        if dry:
            continue
        try:
            ghrest.api(f"repos/{repo}/issues/{i['number']}", method="PATCH", body={"body": body})
            if all_done(body):
                ghrest.api(f"repos/{repo}/issues/{i['number']}/comments", method="POST",
                           body={"body": "Every box is ticked: each app's pull request has merged."})
                ghrest.api(f"repos/{repo}/issues/{i['number']}", method="PATCH", body={"state": "closed"})
                print(f"  closed #{i['number']}.")
        except ghrest.GhError as e:
            print(f"  could not update #{i['number']}: {e}")
            code = 1
    return code


if __name__ == "__main__":
    sys.exit(main())
