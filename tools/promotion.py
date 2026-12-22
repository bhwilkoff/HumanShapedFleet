"""What an app's PROMOTION.md says about announcements, read as plain text.

Standard library only. The file is the owner's and the app's; this reads three
things from it and writes nothing: which versions have a row in the Announced
table, which carry a "not announced, on purpose" line, and how many of the
owner's slots still say "For the owner to write". Whether to announce is the
owner's choice, never a duty (strategy/PROMOTION.md, section "Who announces").
"""
from __future__ import annotations

import re

VERSION = re.compile(r"(?<![\w.])v?(\d+(?:\.\d+)+)(?![\w])")
ON_PURPOSE = re.compile(r"not announced, on purpose", re.I)
SLOT = re.compile(r"for the owner to write", re.I)
OWNER_SECTIONS = ("who it is for", "one line", "paragraph")


def sections(text: str) -> dict[str, str]:
    """Second-level headings and their bodies, outside code fences, keyed by lower-cased title."""
    out: dict[str, list[str]] = {}
    cur = None
    fenced = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        m = None if fenced else re.match(r"^##\s+(.*?)\s*$", line)
        if m:
            cur = m.group(1).lower()
            out[cur] = []
        elif cur is not None:
            out[cur].append(line)
    return {k: "\n".join(v) for k, v in out.items()}


def _quoted(line: str, m: re.Match) -> bool:
    before, after = line[: m.start()], line[m.end():]
    return before.rstrip().endswith(('"', "“")) and after.lstrip().startswith(('"', "”"))


def read(text: str) -> dict:
    secs = sections(text)
    body = next((v for k, v in secs.items() if k.startswith("announced")), None)
    announced: list[str] = []
    declined: list[str] = []
    dated: list[str] = []
    if body is not None:
        for line in body.splitlines():
            s = line.strip()
            if s.startswith("|") and not re.match(r"^\|[\s:|-]+\|?$", s):
                cells = [c.strip() for c in s.strip("|").split("|")]
                if len(cells) >= 2 and cells[0].lower() == "date":
                    continue
                v = VERSION.search(cells[1]) if len(cells) > 1 else None
                if v:
                    announced.append(v.group(1))
                    if re.search(r"\d", cells[0]):
                        dated.append(v.group(1))
                continue
            m = ON_PURPOSE.search(line)
            if m and not _quoted(line, m):
                declined.extend(v.group(1) for v in VERSION.finditer(line))
    slots = 0
    for k, v in secs.items():
        if any(k.startswith(n) for n in OWNER_SECTIONS) and SLOT.search(v):
            slots += 1
    return {"found_announced_section": body is not None, "announced": sorted(set(announced)),
            "declined": sorted(set(declined)), "dated": sorted(set(dated)), "owner_slots_open": slots}


def unannounced(parsed: dict, live: list[dict]) -> list[dict]:
    """Live versions with no Announced row and no 'on purpose' line, grouped by version, newest first.

    `live` rows are {store, platform, version, date}. A version carrying a build suffix such as
    "1.42.6 (vc57)" is matched on its number.
    """
    done = set(parsed["announced"]) | set(parsed["declined"])
    by: dict[str, dict] = {}
    for r in live:
        m = VERSION.search(r.get("version") or "")
        if not m:
            continue
        v = m.group(1)
        if v in done:
            continue
        g = by.setdefault(v, {"version": v, "date": None, "platforms": []})
        label = r.get("platform") or r.get("store")
        if label and label not in g["platforms"]:
            g["platforms"].append(label)
        if r.get("date") and (g["date"] is None or r["date"] > g["date"]):
            g["date"] = r["date"]
    key = lambda g: tuple(int(x) for x in g["version"].split("."))
    return sorted(by.values(), key=key, reverse=True)
