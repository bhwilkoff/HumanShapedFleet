"""Hand-off files: what an agent leaves for the owner, written for a person.

One file per app, `handoffs/<app id>.json`, in the shape DESIGN.md section 0 gives.
This module checks a file's shape (the collector skips a file that fails, and says so),
checks how its titles are written (the tests hold every file to that), drops an item
whose pull request is no longer open, and marks a file not reread in fourteen days.

Standard library only. A hand-off's text is shown as text and its links must be https.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

KINDS = ("decide", "review", "do", "write")
MINUTES = (2, 5, 10, 30, 60)
STALE_DAYS = 14
TITLE_WORDS = 12

FILE_NAME = re.compile(r"\b[\w-]+\.(?:md|json|js|py|yml|yaml|html|css|swift|kt|txt|sh|xcconfig|toml)\b", re.I)
TICKET = re.compile(r"\b[A-Z]\d+[a-z]?\b")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SLUG = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
CHOICES = (2, 4)


def _text(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _link(v, where: str, out: list[str]) -> None:
    if not isinstance(v, dict) or not _text(v.get("label")) or not isinstance(v.get("url"), str):
        out.append(f"{where} needs a label and a url")
    elif not v["url"].startswith("https://"):
        out.append(f"{where} url is not https")


def _date(v) -> bool:
    if not isinstance(v, str) or not DATE.match(v):
        return False
    try:
        dt.date.fromisoformat(v)
    except ValueError:
        return False
    return True


def shape_problems(doc, app_id: str | None = None) -> list[str]:
    """Everything wrong with a file's shape, in plain words. Empty means the page can show it."""
    out: list[str] = []
    if not isinstance(doc, dict):
        return ["the file is not an object"]
    if not _text(doc.get("app")):
        out.append("app is missing")
    elif app_id is not None and doc["app"] != app_id:
        out.append(f"app says {doc['app']}, and the file is named for {app_id}")
    if not _date(doc.get("checked_on")):
        out.append("checked_on is not a date written as 2026-12-18")
    nx = doc.get("next")
    if nx is not None:
        if not isinstance(nx, dict) or not _text(nx.get("title")) or not _text(nx.get("why")):
            out.append("next needs a title and a why")
        else:
            _link(nx.get("source"), "next source", out)
    items = doc.get("for_you")
    if not isinstance(items, list):
        out.append("for_you is not a list")
        items = []
    seen = set()
    for n, it in enumerate(items, 1):
        where = f"for_you item {n}"
        if not isinstance(it, dict):
            out.append(f"{where} is not an object")
            continue
        if not _text(it.get("id")):
            out.append(f"{where} has no id")
        elif it["id"] in seen:
            out.append(f"{where} repeats the id {it['id']}")
        else:
            seen.add(it["id"])
        if it.get("kind") not in KINDS:
            out.append(f"{where} kind is not one of {', '.join(KINDS)}")
        choices = it.get("choices")
        for k in ("title", "why"):
            if not _text(it.get(k)):
                out.append(f"{where} has no {k}")
        if it.get("step") is None and choices:
            pass  # a decision that lists its choices may leave the step out
        elif not _text(it.get("step")):
            out.append(f"{where} has no step")
        if it.get("series") is not None and not (isinstance(it["series"], str) and SLUG.match(it["series"])):
            out.append(f"{where} series is not a lowercase name such as own-words")
        if choices is not None:
            if it.get("kind") != "decide":
                out.append(f"{where} has choices and is not a decision")
            if not isinstance(choices, list) or not CHOICES[0] <= len(choices) <= CHOICES[1]:
                out.append(f"{where} choices is not a list of two to four")
            elif not all(isinstance(c, dict) and _text(c.get("label")) and (c.get("note") is None or _text(c.get("note")))
                         and isinstance(c.get("recommended", False), bool) for c in choices):
                out.append(f"{where} has a choice without a label, or with a note or recommended mark of the wrong kind")
            elif sum(1 for c in choices if c.get("recommended")) > 1:
                out.append(f"{where} recommends more than one choice")
        m = it.get("minutes")
        if isinstance(m, bool) or m not in MINUTES:
            out.append(f"{where} minutes is not one of {', '.join(str(x) for x in MINUTES)}")
        if it.get("blocks") is not None and not _text(it.get("blocks")):
            out.append(f"{where} blocks is neither a sentence nor null")
        if not isinstance(it.get("optional", False), bool):
            out.append(f"{where} optional is not true or false")
        _link(it.get("link"), f"{where} link", out)
        _link(it.get("source"), f"{where} source", out)
        ch = it.get("check")
        if not isinstance(ch, dict) or ch.get("type") not in ("pr_open", "none"):
            out.append(f"{where} check type is not pr_open or none")
        elif ch["type"] == "pr_open" and not (
                isinstance(ch.get("repository"), str) and re.match(r"^[\w.-]+/[\w.-]+$", ch["repository"])
                and isinstance(ch.get("number"), int) and not isinstance(ch.get("number"), bool)):
            out.append(f"{where} check needs a repository and a pull request number")
    waits = doc.get("waiting_on_others", [])
    if not isinstance(waits, list):
        out.append("waiting_on_others is not a list")
        waits = []
    for n, w in enumerate(waits, 1):
        where = f"waiting_on_others item {n}"
        if not isinstance(w, dict) or not _text(w.get("title")) or not _text(w.get("who")):
            out.append(f"{where} needs a title and who")
            continue
        if w.get("since") is not None and not _date(w.get("since")):
            out.append(f"{where} since is not a date")
        _link(w.get("source"), f"{where} source", out)
    return out


def title_problems(title: str, max_words: int | None = TITLE_WORDS) -> list[str]:
    """How a title must be written so a person who never opened the repository can read it."""
    out = []
    t = title.strip()
    if max_words is not None and len(t.split()) > max_words:
        out.append(f"is longer than {max_words} words")
    if not t[:1].isupper():
        out.append("does not start with a capital letter")
    if FILE_NAME.search(t):
        out.append("names a file")
    if TICKET.search(t):
        out.append("carries a ticket code")
    if "`" in t:
        out.append("has a backtick")
    return out


def style_problems(doc: dict) -> list[str]:
    """Run only on a file whose shape is sound. A next step may be a longer sentence; a card title may not."""
    out = []
    nx = doc.get("next")
    if isinstance(nx, dict) and _text(nx.get("title")):
        out += [f"next title {p}" for p in title_problems(nx["title"], None)]
    for it in doc.get("for_you", []):
        out += [f"{it.get('id')}: title {p}" for p in title_problems(it["title"])]
        for c in it.get("choices") or []:
            if len(c["label"].split()) > TITLE_WORDS:
                out.append(f"{it.get('id')}: a choice is longer than {TITLE_WORDS} words")
    return out


def series_problems(doc) -> list[str]:
    """handoffs/_series.json: the shared title, why, and step of a job that recurs across apps."""
    if not isinstance(doc, dict):
        return ["the file is not an object"]
    out = []
    for name, s in doc.items():
        if not SLUG.match(name):
            out.append(f"{name} is not a lowercase name such as own-words")
        if not isinstance(s, dict) or not _text(s.get("title")) or not _text(s.get("why")):
            out.append(f"{name} needs a title and a why")
            continue
        if s.get("kind") is not None and s["kind"] not in KINDS:
            out.append(f"{name} kind is not one of {', '.join(KINDS)}")
        if s.get("step") is not None and not _text(s.get("step")):
            out.append(f"{name} step is not a sentence")
    return out


def series_style_problems(doc: dict) -> list[str]:
    return [f"{name}: title {p}" for name, s in doc.items() for p in title_problems(s["title"])]


def load_series(root: Path, errors: list) -> dict:
    f = root / "handoffs" / "_series.json"
    if not f.is_file():
        return {}
    try:
        doc = json.loads(f.read_text())
    except (ValueError, OSError) as e:
        errors.append({"source": "hand-off file", "app": "fleet", "message": f"handoffs/_series.json could not be read: {str(e)[:160]}"})
        return {}
    bad = series_problems(doc)
    if bad:
        errors.append({"source": "hand-off file", "app": "fleet", "message": f"handoffs/_series.json was skipped: {'; '.join(bad[:3])}"})
        return {}
    return {k: {x: v.get(x) for x in ("kind", "title", "why", "step")} for k, v in doc.items()}


def is_stale(checked_on: str, today: dt.date) -> bool:
    return (today - dt.date.fromisoformat(checked_on)).days > STALE_DAYS


def summarize(doc: dict, today: dt.date, pr_is_open) -> dict:
    """What the page shows for one app. `pr_is_open(repository, number)` answers True, False, or
    None when it cannot tell; only a definite False drops an item."""
    kept, dropped = [], 0
    for it in doc["for_you"]:
        ch = it["check"]
        if ch["type"] == "pr_open" and pr_is_open(ch["repository"], ch["number"]) is False:
            dropped += 1
            continue
        kept.append({k: it.get(k) for k in ("id", "kind", "title", "why", "step", "link", "minutes", "blocks", "source", "series")}
                    | {"optional": bool(it.get("optional", False)),
                       "waiting_on": it["waiting_on"] if _text(it.get("waiting_on")) else None,
                       "choices": [{"label": c["label"], "note": c.get("note"), "recommended": bool(c.get("recommended", False))}
                                   for c in it["choices"]] if it.get("choices") else None})
    waits = [{"title": w["title"], "who": w["who"], "since": w.get("since"), "source": w.get("source")}
             for w in doc.get("waiting_on_others", [])]
    nx = doc.get("next")
    return {
        "checked_on": doc["checked_on"],
        "stale": is_stale(doc["checked_on"], today),
        "next": {"title": nx["title"], "why": nx["why"], "source": nx["source"]} if nx else None,
        "for_you": kept,
        "waiting_on_others": waits,
        "counts": {"for_you": sum(1 for i in kept if not i["optional"]),
                   "optional": sum(1 for i in kept if i["optional"]),
                   "waiting_on_others": len(waits), "dropped": dropped},
    }


def retired_notes(root: Path, app_id: str) -> list[str]:
    """The notes a hand-off file retired: stale or done, and not to be offered as work again."""
    try:
        rows = json.loads((root / "handoffs" / f"{app_id}.json").read_text()).get("retired")
        return [r["was"] for r in rows or [] if _text(r.get("was"))]
    except (OSError, ValueError, AttributeError, TypeError):
        return []


def still_current(candidates: list[dict], retired: list[str]) -> list[dict]:
    """The candidates no retired note quotes. A quote ending in three periods matches its start."""
    def quotes(was: str, text: str) -> bool:
        return text == was or (was.endswith("...") and text.startswith(was[:-3]))
    return [c for c in candidates if not any(quotes(w, c["text"]) for w in retired)]


def load(root: Path, app_id: str, today: dt.date, pr_is_open, errors: list) -> dict | None:
    """The app's hand-off, or None when it has no file or the file is bad. A bad file leaves one
    line in `errors` and never stops the collection."""
    f = root / "handoffs" / f"{app_id}.json"
    if not f.is_file():
        return None
    try:
        doc = json.loads(f.read_text())
    except (ValueError, OSError) as e:
        errors.append({"source": "hand-off file", "app": app_id, "message": f"handoffs/{app_id}.json could not be read: {str(e)[:160]}"})
        return None
    bad = shape_problems(doc, app_id)
    if bad:
        more = f", and {len(bad) - 3} more" if len(bad) > 3 else ""
        errors.append({"source": "hand-off file", "app": app_id, "message": f"handoffs/{app_id}.json was skipped: {'; '.join(bad[:3])}{more}"})
        return None
    return summarize(doc, today, pr_is_open)
