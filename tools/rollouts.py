"""Rollouts: issues in this repository labeled `rollout`, one task-list box per app.

Standard library only. See ROLLOUTS.md. An issue's title and body are untrusted
text: titles are clipped, and only links to github.com are kept.
"""
from __future__ import annotations

import re

BOX = re.compile(r"^\s*[-*]\s+\[([ xX])\]\s+(.*?)\s*$")
LINK = re.compile(r"\((https://github\.com/[^\s)]+)\)|(?<![(\w])(https://github\.com/[^\s)]+)")


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def match_app(label: str, apps: list[dict]) -> dict | None:
    """The app whose name or id starts the box's text; longest match wins."""
    text = _norm(re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", label))
    best = None
    for a in apps:
        for k in (a.get("name"), a.get("id")):
            n = _norm(k or "")
            if n and text.startswith(n) and (best is None or len(n) > best[0]):
                best = (len(n), a)
    return best[1] if best else None


def parse(issue: dict, apps: list[dict]) -> dict:
    items, other = [], 0
    in_fence = False
    for line in (issue.get("body") or "").splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        if in_fence:
            continue
        m = BOX.match(line)
        if not m:
            continue
        app = match_app(m.group(2), apps)
        if not app:
            other += 1
            continue
        lk = LINK.search(m.group(2))
        items.append({"app": app["id"], "name": app["name"], "done": m.group(1) != " ",
                      "link": (lk.group(1) or lk.group(2)) if lk else None})
    labels = [l.get("name") if isinstance(l, dict) else l for l in issue.get("labels", [])]
    return {"number": issue["number"], "title": (issue.get("title") or "")[:140], "url": issue["html_url"],
            "state": issue["state"], "created_at": issue["created_at"], "closed_at": issue.get("closed_at"),
            "items": items, "unmatched_boxes": other, "labels": labels}


def read(rows: list[dict], apps: list[dict]) -> list[dict]:
    """Pull requests come back from the issues API too; they are not rollouts."""
    return [parse(r, apps) for r in rows if "pull_request" not in r and any(
        (l.get("name") if isinstance(l, dict) else l) == "rollout" for l in r.get("labels", []))]
