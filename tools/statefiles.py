"""Read an app's own notes for what is next, what waits on the owner, and what is asked.

Pure functions over text, standard library only. Nothing here writes a word of
its own: every item is a quotation of a line in a file (markdown stripped, first
sentence kept, never reworded) with the line number it came from, or a count.
DESIGN.md section 2 describes the rules; the tests cut their fixtures from each
app's real files.
"""
from __future__ import annotations

import datetime as dt
import re

DEFAULT_FILES = ["SCRATCHPAD.md", "AUTONOMOUS_PROGRESS.md"]
DEFAULT_OWNER_WORDS = ["you", "the owner"]    # fleet.json "owner_words" adds the owner's name
QUOTE_MAX = 200
VERIFIED_DAYS = 14

# Aliases, in priority order. {owner} takes each word of owner_words.
NEXT_ALIASES = ["next actions", "resume here", "next up", "next for *", "backlog",
                "batches", "round * batches", "queue", "steps"]
OWNER_ALIASES = ["waiting on {owner}", "blocked on {owner}", "needs {owner}", "for {owner}",
                 "open owner items", "owner: only you"]
QUESTION_ALIASES = ["open questions"]
DECLINED_ALIASES = ["out of scope"]

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"], 1)}

# Legend words decide meaning; marks are only how a file spells them.
DONE_WORDS = ("shipped", "verified", "complete", "done")
OPEN_WORDS = ("planned", "future", "open")
UNDER_WAY_WORDS = ("in progress", "built")
CLOSED_WORDS = ("out of scope", "deferred", "blocked", "n/a")
OWNER_WORDS_LEGEND = ("owner decision",)


# ------------------------------------------------------------------ cleaning

def strip_markdown(text: str) -> str:
    t = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"`+([^`]*)`+", r"\1", t)
    t = re.sub(r"(\*\*|__)(.*?)\1", r"\2", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"\1", t)
    t = re.sub(r"~~(.*?)~~", r"\1", t)
    t = re.sub(r"<[^>]+>", "", t)
    return " ".join(t.split())


def quotation(text: str, limit: int = QUOTE_MAX) -> str:
    """The first sentence of the item with markdown removed, cut at a word when long."""
    t = strip_markdown(text)
    t = re.sub(r"^(?:\[[ xX~]\]\s*)", "", t)
    cut_at = None
    for m in re.finditer(r"(?<=[.!?])\s+(?=[A-Z\"(\[])", t):
        token = t[: m.start()].rsplit(" ", 1)[-1]
        if len(token) <= 4 and re.search(r"\d", token):
            continue
        cut_at = m.start()
        break
    first = t[:cut_at] if cut_at is not None else t
    if len(first) <= limit:
        return first
    cut = first[:limit].rsplit(" ", 1)[0].rstrip(",;:- ")
    return cut + "..."


def find_date(text: str) -> str | None:
    m = re.search(r"\b(20\d{2})-(\d{2})-(\d{2})\b", text)
    if m:
        try:
            return dt.date(int(m[1]), int(m[2]), int(m[3])).isoformat()
        except ValueError:
            pass
    m = re.search(r"\b(" + "|".join(MONTHS) + r")\.?\s+(\d{1,2}),?\s+(20\d{2})\b", text, re.I)
    if m:
        try:
            return dt.date(int(m[3]), MONTHS[m[1].lower()], int(m[2])).isoformat()
        except ValueError:
            pass
    return None


VERIFIED_RE = re.compile(r"\bVerified:?\s*\**\s*(20\d{2}-\d{2}-\d{2})", re.I)


def verified_date(text: str) -> str | None:
    m = VERIFIED_RE.search(text)
    if not m:
        return None
    try:
        return dt.date.fromisoformat(m[1]).isoformat()
    except ValueError:
        return None


def is_fresh(verified: str | None, today: dt.date, days: int = VERIFIED_DAYS) -> bool:
    if not verified:
        return False
    try:
        d = dt.date.fromisoformat(verified)
    except ValueError:
        return False
    return 0 <= (today - d).days <= days


# ------------------------------------------------------------------ sections

CLOSED_HEADING = re.compile(r"^(?:closed|checked|done|resolved|answered|finished)\b", re.I)
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
LABEL = re.compile(r"^(\s*)[-*+]\s+\*\*(.+?)\*\*(.*)$")
FENCE = re.compile(r"^\s*(```|~~~)")


def clean_lines(text: str) -> list[tuple[int, str]]:
    """Numbered lines with fenced code, HTML comments, and blockquotes blanked out."""
    out, fence, comment = [], None, False
    for i, raw in enumerate(text.splitlines(), 1):
        line = raw
        m = FENCE.match(line)
        if fence:
            if m and m.group(1) == fence:
                fence = None
            out.append((i, ""))
            continue
        if m:
            fence = m.group(1)
            out.append((i, ""))
            continue
        if comment:
            if "-->" in line:
                comment = False
                line = line.split("-->", 1)[1]
            else:
                out.append((i, ""))
                continue
        while "<!--" in line:
            head, _, rest = line.partition("<!--")
            if "-->" in rest:
                line = head + rest.split("-->", 1)[1]
            else:
                line, comment = head, True
        if line.lstrip().startswith(">"):
            line = ""
        out.append((i, line.rstrip()))
    return out


def short_title(raw: str) -> str:
    t = strip_markdown(raw)
    t = re.split(r"\s[—–-]\s|[(:]", t, maxsplit=1)[0]
    return t.strip(" .:")


def parse_sections(text: str) -> list[dict]:
    """Sections of a file: headings, and bold labels that start a bullet. Each has
    `title` (short), `full` (as written), `level`, `kind`, `line`, and `body`, a list of
    (line number, text) up to the section's end."""
    lines = clean_lines(text)
    heads = []  # (index, kind, level, title, full, indent)
    for idx, (n, line) in enumerate(lines):
        h = HEADING.match(line)
        if h:
            heads.append((idx, "heading", len(h[1]), short_title(h[2]), strip_markdown(h[2]), 0))
            continue
        lb = LABEL.match(line)
        if lb:
            heads.append((idx, "label", 99, short_title(lb[2]), strip_markdown(lb[2]), len(lb[1])))
    sections = []
    for k, (idx, kind, level, title, full, indent) in enumerate(heads):
        end = len(lines)
        for idx2, kind2, level2, _t, _f, indent2 in heads[k + 1:]:
            if kind == "heading" and kind2 == "heading" and level2 <= level:
                end = idx2
                break
            if kind == "label":
                if kind2 == "heading":
                    end = idx2
                    break
                if kind2 == "label" and indent2 <= indent:
                    end = idx2
                    break
        # a label also ends at the next bullet at the same or lesser indent
        body = []
        for j in range(idx + 1, end):
            n, line = lines[j]
            hh, ll = HEADING.match(line), LABEL.match(line)
            if (hh and CLOSED_HEADING.match(short_title(hh[2]))) or (ll and CLOSED_HEADING.match(short_title(ll[2]))):
                break  # a heading named for closed or checked items ends the section
            if kind == "label" and line.strip():
                m = re.match(r"^(\s*)[-*+]\s", line)
                if m and len(m[1]) <= indent:
                    break
                if not line.startswith(" " * (indent + 1)) and not m and line.strip():
                    # a paragraph back at the left margin ends a label
                    if len(line) - len(line.lstrip()) <= indent:
                        break
            body.append((n, line))
        first = lines[idx]
        rest = LABEL.match(first[1])[3] if kind == "label" else ""
        sections.append({"title": title, "full": full, "level": level, "kind": kind,
                         "line": first[0], "rest": rest.lstrip(" :—-").strip(), "body": body})
    return sections


def matches(title: str, alias: str, owner_words: list[str]) -> bool:
    t = title.lower().strip()
    if "{owner}" in alias:
        return any(t == alias.replace("{owner}", w.lower()) for w in owner_words)
    if "*" in alias:
        pat = "^" + ".+".join(re.escape(p) for p in alias.split("*")) + "$"
        if alias.endswith("*"):
            pat = pat[:-1] + ".*$"
        return re.match(pat, t) is not None
    return t == alias


def find_sections(sections: list[dict], aliases: list[str], owner_words: list[str]) -> list[dict]:
    """Matching sections, in alias order and, within an alias, document order."""
    out, seen = [], set()
    for alias in aliases:
        for s in sections:
            if id(s) not in seen and matches(s["title"], alias, owner_words):
                seen.add(id(s))
                out.append(s)
    return out


# --------------------------------------------------------------------- items

BULLET = re.compile(r"^(\s*)(?:[-*+]|\d+[.)]|\d+-NEW-[\d-]+\.)\s+(.*)$")
TABLE_ROW = re.compile(r"^\s*\|(.+)\|\s*$")
SEPARATOR = re.compile(r"^\s*\|?[\s:|-]+\|?\s*$")
CLOSED_START = re.compile(r"^(?:\[[xX]\]|closed\b|done\b|resolved\b|answered\b|fixed\b|✅)", re.I)
ITEM_NUMBER = re.compile(r"^(?:\d+(?:-[A-Za-z]+(?:-[\w-]+)*)?[.)]|\(\d+\))\s+")


def is_closed_text(text: str) -> bool:
    """A note is closed when it begins with CLOSED, DONE, RESOLVED, or ANSWERED (bold or
    numbered or not), or when its title, the words it opens with, is struck through."""
    t = text.strip()
    t = ITEM_NUMBER.sub("", t)
    plain = strip_markdown(t) if not t.startswith("[") else t
    if CLOSED_START.match(plain):
        return True
    if "[done]" in t.lower():
        return True
    if re.match(r"^\**\s*~~.+?~~", t, re.S):
        return True
    s = strip_markdown(t.replace("**", ""))
    return bool(re.match(r"^(closed|done|resolved|answered|fixed)\b", s, re.I))


def cells(row: str) -> list[str]:
    return [c.strip() for c in row.strip().strip("|").split("|")]


def parse_legend(text: str) -> dict[str, str]:
    """Mark to word pairs, from legend lines: a `Legend` section, or any line that
    reads like `mark word, mark word` or `mark word | mark word` or `mark **Word**: ...`."""
    out: dict[str, str] = {}
    mark = r"(?P<mark>(?:[^\w\s|*`\-—:,·]|️)+|n/a)"
    pair = re.compile(mark + r"\s+\**(?P<word>[A-Za-z][A-Za-z ,]*?)\**(?=\s*(?:[(:—·|,;\-]|$|\*\*))")
    in_legend = False
    for raw in text.splitlines():
        line = raw.replace("`", "")
        if re.match(r"^#{1,6}\s+legend\b", line, re.I):
            in_legend = True
            continue
        if in_legend and re.match(r"^#{1,6}\s", line):
            in_legend = False
        seg_count = len(re.split(r"\s·\s|\s\|\s", line))
        cand = in_legend or seg_count >= 2 and not line.lstrip().startswith("|---")
        if not cand or line.lstrip().startswith("|") and not in_legend and "·" not in line:
            if not (in_legend and line.strip()):
                continue
        for seg in re.split(r"\s·\s|\s\|\s|(?<=\*\*)\s+(?=\S+\s+\*\*)", line.lstrip("-* ").strip()):
            m = pair.match(seg.strip())
            if m:
                out.setdefault(m["mark"].replace("️", ""), m["word"].strip().lower())
    return out


def meaning(word: str | None) -> str:
    """done, open, under_way, closed, owner, or unknown, from a legend word."""
    w = (word or "").lower()
    if not w:
        return "unknown"
    if any(w.startswith(x) for x in OWNER_WORDS_LEGEND):
        return "owner"
    if w.startswith("built"):
        return "under_way"
    for x in UNDER_WAY_WORDS:
        if w.startswith(x):
            return "under_way"
    for x in DONE_WORDS:
        if w.startswith(x):
            return "done"
    for x in CLOSED_WORDS:
        if w.startswith(x):
            return "closed"
    for x in OPEN_WORDS:
        if w.startswith(x):
            return "open"
    return "unknown"


def mark_state(cell: str, legend: dict[str, str]) -> str:
    """The meaning of the first legend mark in a table cell; a cell with no mark is open
    when the file has a legend at all, and a mark the legend lacks is unknown."""
    c = cell.replace("️", "")
    best = None
    for mk in sorted(legend, key=len, reverse=True):
        i = c.find(mk)
        if i >= 0 and (best is None or i < best[0]):
            best = (i, mk)
    if best:
        return meaning(legend[best[1]])
    if re.search(r"[←-⯿☀-➿\U0001F000-\U0001FFFF]", c):
        return "unknown"
    return "open"


def i_next_is_separator(body: list, k: int) -> bool:
    return k + 1 < len(body) and bool(SEPARATOR.match(body[k + 1][1])) and "-" in body[k + 1][1] and body[k + 1][1].strip().startswith("|")


def section_items(section: dict, legend: dict[str, str] | None = None) -> list[dict]:
    """Top-level list items (or table rows, or paragraphs) of a section, each with its
    line, text, and whether it is closed. `state` is open, closed, under_way, or owner."""
    legend = legend or {}
    body = section["body"]
    items: list[dict] = []
    if section["rest"] and not section["rest"].startswith("("):
        items_inline = {"line": section["line"], "text": section["rest"]}
    else:
        items_inline = None
    bullets = [(n, ln, BULLET.match(ln)) for n, ln in body]
    idx_of = {n: k for k, (n, _l) in enumerate(body)}
    indents = [len(m[1]) for _n, _l, m in bullets if m]
    top = min(indents) if indents else None
    cur = None
    last = None
    for n, ln, m in bullets:
        tr = TABLE_ROW.match(ln)
        if tr and not SEPARATOR.match(ln):
            if i_next_is_separator(body, idx_of[n]):
                continue  # the header row of a table is never a note
            cs = cells(ln)
            if all(re.fullmatch(r"#|item|feature|state|tick|day|date|step|id|batch|name", c.strip(" *").lower()) for c in cs if c):
                continue
            state = mark_state(cs[-1], legend) if legend else ("closed" if is_closed_text(" ".join(cs)) else "open")
            if state == "open" and is_closed_text(cs[0] + " " + cs[-1]):
                state = "closed"
            if re.fullmatch(r"~~.*~~", cs[1].strip() if len(cs) > 1 else ""):
                state = "closed"
            text = " ".join(c for c in cs[:-1] if c) if len(cs) > 1 else cs[0]
            items.append({"line": n, "text": text, "full": " ".join(c for c in cs if c), "state": state, "table": True})
            cur = items[-1]
            continue
        if m and len(m[1]) == top:
            text = m[2]
            closed = is_closed_text(text)
            items.append({"line": n, "text": text, "state": "closed" if closed else "open", "table": None})
            cur = items[-1]
        elif cur is not None and cur.get("table") is None and ln.strip() and (not m or len(m[1]) > (top or 0)):
            cur["text"] += " " + ln.strip()
        elif (last is not None and last.get("table") is None and ln.strip() and not m
              and len(ln) - len(ln.lstrip()) > (top or 0)):
            last["text"] += " " + ln.strip()
            cur = last
        elif ln.strip() == "":
            if cur is not None and cur.get("table") is None:
                last = cur
            cur = None if not (cur and cur.get("table")) else cur
        if cur is not None and cur.get("table") is None and m and len(m[1]) == top:
            last = cur
    for it in items:
        if it["state"] == "open" and is_closed_text(it["text"]):
            it["state"] = "closed"
    if not items:
        paras, buf, start = [], [], None
        for n, ln in body:
            if ln.strip() and not HEADING.match(ln):
                if not buf:
                    start = n
                buf.append(ln.strip())
            elif buf:
                paras.append((start, " ".join(buf)))
                buf = []
        if buf:
            paras.append((start, " ".join(buf)))
        for n, t in paras:
            items.append({"line": n, "text": t, "state": "closed" if is_closed_text(t) else "open", "table": None})
    if items_inline and not items:
        items.append({**items_inline, "state": "open", "table": None})
    elif items_inline and items:
        items.insert(0, {**items_inline, "state": "closed" if is_closed_text(items_inline["text"]) else "open", "table": None})
    return items


# ------------------------------------------------------------------ one app

def blob_url(repo: str, ref: str, path: str, line: int | None) -> str:
    return f"https://github.com/{repo}/blob/{ref}/{path}" + (f"#L{line}" if line else "")


def read_app(files: dict[str, str | None], repo: str, ref: str, owner_words: list[str] | None = None,
             errors: dict[str, str] | None = None) -> dict:
    """What an app's notes hold. `files` maps a path to its text, or None when it is
    missing or could not be read (`errors` says why). Returns candidates for the next
    work, the owner's items with any `Verified:` date, the questions, a count of what
    was declined, and `found` and `missing` to say what was and was not there."""
    owner_words = owner_words or DEFAULT_OWNER_WORDS
    errors = errors or {}
    out = {"candidates": [], "owner_items": [], "questions": [], "declined": 0,
           "found": [], "missing": [], "errors": [], "read": [], "ticks": []}
    legend_all: dict[str, str] = {}
    parsed = {}
    for path, text in files.items():
        if text is None:
            out["errors"].append({"file": path, "message": errors.get(path, "it is not in the repository")})
            continue
        out["read"].append(path)
        legend_all.update(parse_legend(text))
        parsed[path] = (text, parse_sections(text))
    roles = {"next": NEXT_ALIASES, "owner": OWNER_ALIASES, "questions": QUESTION_ALIASES, "declined": DECLINED_ALIASES}
    got = {r: False for r in roles}

    def src(path, section, line):
        label = f"{path}, {section['title']}"
        return {"label": label, "url": blob_url(repo, ref, path, line)}

    for role, aliases in roles.items():
        done_next = False
        for path, (text, sections) in parsed.items():
            legend = {**legend_all, **parse_legend(text)}
            for sec in find_sections(sections, aliases, owner_words):
                if role == "next" and sec["title"].lower().startswith("next version"):
                    continue
                items = section_items(sec, legend)
                opens = [i for i in items if i["state"] in ("open", "owner")]
                out["found"].append({"file": path, "section": sec["title"], "role": role,
                                     "line": sec["line"], "open": len(opens)})
                got[role] = True
                if role == "next" and not done_next:
                    live = [i for i in items if i["state"] == "open"]
                    for it in live[:4]:
                        out["candidates"].append(candidate(it, path, sec, repo, ref, "state"))
                    if live:
                        done_next = True
                    for it in items:
                        if it["state"] == "owner":
                            out["owner_items"].append(owner_item(it, path, sec, repo, ref))
                elif role == "owner":
                    for it in items:
                        if it["state"] in ("open", "owner"):
                            out["owner_items"].append(owner_item(it, path, sec, repo, ref))
                elif role == "questions":
                    for it in items:
                        if it["state"] == "open":
                            out["questions"].append(candidate(it, path, sec, repo, ref, "question"))
                elif role == "declined":
                    out["declined"] += len(items)
    out["missing"] = [{"next": "next-work section", "owner": "owner section",
                       "questions": "Open questions"}[r] for r in ("next", "owner", "questions") if not got[r]]
    for path, (text, _s) in parsed.items():
        out["ticks"].extend(tick_dates(text))
    return out


def candidate(it: dict, path: str, sec: dict, repo: str, ref: str, kind: str) -> dict:
    full = it["text"]
    return {"kind": kind, "who": "agent", "text": quotation(full), "quoted": True,
            "dated": find_date(full) or find_date(sec["full"]),
            "source": {"label": f"{path}, {sec['title']}", "url": blob_url(repo, ref, path, it["line"])},
            "file": path, "section": sec["title"]}


def owner_item(it: dict, path: str, sec: dict, repo: str, ref: str) -> dict:
    full = it.get("full", it["text"])
    m = VERIFIED_RE.search(it["text"])
    shown = {**it, "text": it["text"][: m.start()].rstrip(" ,;:.-") + "." if m and m.start() > 0 else it["text"]}
    c = candidate(shown, path, sec, repo, ref, "owner")
    c["who"] = "you"
    c["verified"] = verified_date(full)
    return c


TICK = re.compile(r"\bTick\s+\d+[a-z]?\s*(?:[—–:,-]+\s*|\(\s*)([^.\n]{6,40})", re.I)


def tick_dates(text: str) -> list[str]:
    out = []
    for m in TICK.finditer(text):
        d = find_date(m[1])
        if d:
            out.append(d)
    return out


# ------------------------------------------------------------------- parity

def parity_rows(text: str, heading: str | None = None, limit: int = 400) -> dict:
    """Rows of a parity table with a cell whose legend word is planned. Returns
    {planned: [{feature, platforms, line}], under_way: count, unknown_marks: count}."""
    legend = parse_legend(text)
    lines = text.splitlines()
    start, end = 0, len(lines)
    if heading:
        for i, ln in enumerate(lines):
            h = HEADING.match(ln)
            if h and short_title(h[2]).lower() == heading.lower():
                start = i + 1
                lvl = len(h[1])
                for j in range(i + 1, len(lines)):
                    h2 = HEADING.match(lines[j])
                    if h2 and len(h2[1]) <= lvl:
                        end = j
                        break
                break
    planned, under_way, header = [], 0, None
    fence = False
    for i in range(start, end):
        ln = lines[i]
        if FENCE.match(ln):
            fence = not fence
        if fence or not TABLE_ROW.match(ln):
            if not TABLE_ROW.match(ln):
                header = None
            continue
        if SEPARATOR.match(ln):
            continue
        cs = cells(ln)
        if header is None:
            header = cs
            continue
        names = []
        for col, c in zip(header[1:], cs[1:]):
            if col.strip().lower() in ("notes", "note", "feature"):
                continue
            st = mark_state(c, legend)
            if st == "open" and any(m in c for m in legend):
                names.append(strip_markdown(col))
            elif st == "under_way":
                under_way += 1
        if names:
            planned.append({"feature": strip_markdown(cs[0]), "platforms": names, "line": i + 1})
    return {"planned": planned[:limit], "under_way": under_way}
