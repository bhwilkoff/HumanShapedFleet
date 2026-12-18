"""Tick the boxes of open rollout issues whose linked pull request has merged.

Standard library plus the `gh` command. A box is ticked only when its own line
links a pull request in this form, https://github.com/<owner>/<repo>/pull/<n>,
and GitHub says that pull request was merged. Nothing else in the body changes.
A box with no link is never ticked here: someone says it is done.

    python3 tools/tick_rollouts.py            # ticks, closes a finished rollout
    python3 tools/tick_rollouts.py --dry-run  # says what it would do
"""
from __future__ import annotations

import json
import re
import subprocess
import sys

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


def gh(*args: str) -> str:
    r = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "gh failed")
    return r.stdout


def merged_lookup(repo: str, number: int):
    try:
        d = json.loads(gh("pr", "view", str(number), "-R", repo, "--json", "mergedAt"))
    except Exception:
        return None  # could not check is not "not merged", and nothing is ticked on it
    return bool(d.get("mergedAt"))


def main() -> int:
    dry = "--dry-run" in sys.argv
    try:
        issues = json.loads(gh("issue", "list", "--label", "rollout", "--state", "open", "--json", "number,title,body", "--limit", "50"))
    except Exception as e:
        print(f"could not read rollouts: {e}")
        return 1
    if not issues:
        print("No open rollouts.")
        return 0
    for i in issues:
        body, ticked = plan(i["body"], merged_lookup)
        if not ticked:
            print(f"#{i['number']} {i['title']}: nothing to tick.")
            continue
        print(f"#{i['number']} {i['title']}: ticked {len(ticked)}.")
        for t in ticked:
            print(f"  {t}")
        if dry:
            continue
        gh("issue", "edit", str(i["number"]), "--body", body)
        if all_done(body):
            gh("issue", "close", str(i["number"]), "--comment", "Every box is ticked: each app's pull request has merged.")
            print(f"  closed #{i['number']}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
