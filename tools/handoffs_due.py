#!/usr/bin/env python3
"""Which hand-offs need rereading: those whose source file has changed since it was quoted.

A hand-off's source is a file pinned to a commit. This compares that version of the file
with the one on the app's branch today, so only changed ones are reread. REST only.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ghrest  # noqa: E402

ROOT = Path(os.environ.get("FLEET_ROOT") or Path(__file__).resolve().parent.parent).resolve()   # the data
PINNED = re.compile(r"^https://github\.com/([^/]+/[^/]+)/blob/([0-9a-f]{7,40})/([^#?]+)")


def branches(manifest: dict) -> dict[str, str | None]:
    """App id to the branch that app is read from. Two apps can share a repository."""
    return {a["id"]: a.get("branch") for a in manifest.get("apps", [])}


def blob(repo: str, path: str, ref: str | None, api=ghrest.api) -> str:
    query = f"?ref={ref}" if ref else ""
    return api(f"repos/{repo}/contents/{path}{query}")["sha"]


def due(doc: dict, branch: str | None, api=ghrest.api) -> list[tuple[str, str]]:
    """(hand-off id, why) for each one to reread. A failed read is "could not check", never "current"."""
    out = []
    seen: dict[tuple[str, str, str | None], str] = {}

    def read(repo, path, ref):
        key = (repo, path, ref)
        if key not in seen:
            seen[key] = blob(repo, path, ref, api)
        return seen[key]

    for item in doc.get("for_you", []):
        m = PINNED.match(item.get("source", {}).get("url", ""))
        if not m:
            continue
        repo, sha, path = m.groups()
        try:
            if read(repo, path, sha) != read(repo, path, branch):
                out.append((item["id"], f"{path} has changed"))
        except ghrest.GhError as e:
            out.append((item["id"], f"could not check: {e}"))
    return out


def main() -> int:
    manifest = json.loads((ROOT / "fleet.json").read_text())
    branch_of = branches(manifest)
    total = 0
    for f in sorted((ROOT / "handoffs").glob("[!_]*.json")):
        for item_id, why in due(json.loads(f.read_text()), branch_of.get(f.stem)):
            print(f"{f.stem}: {item_id}: {why}")
            total += 1
    print(f"{total} to reread." if total else "Nothing to reread.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
