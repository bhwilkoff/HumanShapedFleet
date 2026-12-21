"""The same short list of standards, measured for every app (DESIGN.md section 0).

`compute` reads only what the collector has already gathered for one app and returns
one entry per column of the grid: {state, label, detail, link, who}.

  state   met | agent | you | waiting | na | unknown
  label   at most three words, shown in the cell
  detail  one plain sentence or two: what is so, and what is missing
  link    where to look, or None
  who     who acts next: "An agent", "You", a store's owner, or None

Standard library only. Nothing here reaches the network. A personal address is never
written into a sentence; only an app's own support address is named.
"""
from __future__ import annotations

import datetime as dt
import re

COLUMNS = [
    ("stores", "In the stores"),
    ("checks", "Checks"),
    ("health", "Health"),
    ("template", "Template"),
    ("pages", "Public pages"),
    ("address", "One address"),
    ("announced", "Announced"),
    ("words", "Your words"),
]
KEYS = [k for k, _ in COLUMNS]
STATES = ("met", "agent", "you", "waiting", "na", "unknown")
ADDRESS_ROLLOUT = "Store listings and review contacts name each app's one support address"
AGENT, YOU = "An agent", "You"
TEST_TRACKS = ("Internal", "Beta", "Alpha")
# Stores whose version is the repository's own version number. The others number releases their own way.
SAME_NUMBERING = ("App Store", "Google Play")
PARTY = {"App Store": "Apple", "Google Play": "Google", "Amazon Appstore": "Amazon", "Roku Channel Store": "Roku",
         "Samsung Apps TV": "Samsung", "LG Content Store": "LG", "Microsoft Store": "Microsoft"}
KIND_WORDS = {"support": "support page", "privacy": "privacy page", "terms": "terms page", "takedown": "takedown page",
              "refunds": "refunds page", "delete_account": "account deletion page"}
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def entry(state: str, label: str, detail: str, link: str | None = None, who: str | None = None) -> dict:
    return {"state": state, "label": label, "detail": detail, "link": link, "who": who}


def na(detail: str) -> dict:
    return entry("na", "", detail)


def join(items: list[str]) -> str:
    items = [i for i in items if i]
    if len(items) < 3:
        return " and ".join(items)
    return ", ".join(items[:-1]) + ", and " + items[-1]


def count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def day(text) -> str | None:
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", str(text or ""))
    return f"{MONTHS[int(m[2]) - 1]} {int(m[3])}" if m and 1 <= int(m[2]) <= 12 else None


def ver(text) -> tuple | None:
    m = re.match(r"^v?(\d+(?:\.\d+)+)$", str(text or "").strip())
    return tuple(int(x) for x in m[1].split(".")) if m else None


def the(store: str) -> str:
    return f"the {store}" if store.endswith((" Store", " Appstore")) else store


def kind_word(k: str) -> str:
    return KIND_WORDS.get(k) or f"{str(k).replace('_', ' ')} page"


def pulse_of(app: dict) -> dict | None:
    p = app.get("pulse_data")
    return p if p and not p.get("unreadable") else None


def is_app(app: dict) -> bool:
    return app.get("kind") == "app"


def not_an_app(app: dict) -> dict:
    return na(f"Does not apply: {app.get('name', 'this')} is not an app people install or visit.")


# ------------------------------------------------------------------ In the stores

def store_rows(app: dict) -> list[dict]:
    """One row per place people get the app: what is live there and what is waiting to be."""
    p = pulse_of(app)
    rows = []
    if p:
        for s in p.get("stores") or []:
            plat = s.get("platform") or ""
            if plat in TEST_TRACKS or str(s.get("store", "")).startswith("Web"):
                continue
            fl = s.get("in_flight")
            flight = fl.get("version") if fl else (s.get("version") if s.get("class") == "flight" else None)
            live = s.get("live") if s.get("class") in ("live", "flight") else None
            if not (live or flight or s.get("class") == "stop"):
                continue
            rows.append({"store": s["store"], "where": s["store"] if plat in ("", "Production") else plat,
                         "live": live, "flight": flight, "since": s.get("since") if flight else None,
                         "stopped": s.get("class") == "stop", "version": s.get("version")})
    else:
        for r in app.get("live_versions") or []:
            rows.append({"store": r["store"], "where": r.get("platform") or r["store"], "live": r.get("version"),
                         "flight": None, "since": None, "stopped": False, "version": r.get("version")})
    return rows


def std_stores(app: dict, manifest_entry: dict) -> dict:
    if not is_app(app):
        return not_an_app(app)
    rows = store_rows(app)
    p = pulse_of(app)
    listing = (app.get("surfaces") or {}).get("store") or {}
    link = app.get("pulse") or listing.get("track_url") or None
    if not manifest_entry.get("stores") and not rows:
        return na(f"Does not apply: {app['name']} is a website and is in no store.")
    stopped = [r for r in rows if r["stopped"]]
    if stopped:
        r = stopped[0]
        v = f" {r['version']}" if ver(r["version"]) else ""
        return entry("agent", "Rejected", f"{PARTY.get(r['store'], r['store'])} rejected{v} for {r['where']}. The rejection needs an answer or a fix before it can go back.", link, AGENT)
    repo = (app.get("version") or {}).get("version")
    blind = "" if p else " This app has no Pulse page, so the page cannot see whether a newer version is in review."
    if not rows:
        if listing.get("status") == "could_not_check":
            return entry("unknown", "Could not check", "The App Store's listing could not be read this time, and the app has no Pulse page to say what is live.")
        v = f"The code is at {repo}, and " if repo else ""
        text = f"{v}no store lists this app yet.".replace("no store", "No store" if not v else "no store")
        return entry("agent", "Not listed yet", text + blind, link, AGENT)
    if not ver(repo):
        return entry("unknown", "Not measured", "The page could not read the version in this app's code, so it cannot compare it with the stores.", link)
    waiting = [r for r in rows if r["flight"]]
    behind = [r for r in rows if r["store"] in SAME_NUMBERING and ver(r["live"]) and ver(r["live"]) < ver(repo) and not r["flight"]]
    own = [r for r in rows if r["store"] not in SAME_NUMBERING and r["live"] and not r["flight"]]
    own_text = f" {join([r['where'] for r in own])} {'numbers' if len(own) == 1 else 'number'} releases differently, so the page cannot compare {'it' if len(own) == 1 else 'them'}." if own else ""

    def wait_words(r):
        since = f" since {day(r['since'])}" if day(r["since"]) else ""
        now = f"; people there have {r['live']} until then" if r["live"] else ""
        return f"{r['flight']} for {r['where']} has been with {PARTY.get(r['store'], r['store'])}{since}{now}"

    wait_text = (" " + ". ".join(wait_words(r)[0].upper() + wait_words(r)[1:] for r in waiting) + ".") if waiting else ""
    if behind:
        places = join(sorted({f"{the(r['where'])} serves {r['live']}" for r in behind}))
        return entry("agent", f"{repo} not shipped", f"The code is at {repo}, and {places}.{wait_text}{blind}", link, AGENT)
    if waiting:
        who = join(sorted({PARTY.get(r["store"], r["store"]) for r in waiting}))
        rest = [r for r in rows if r["store"] in SAME_NUMBERING and ver(r["live"]) and not r["flight"]]
        rest_text = f" {join(sorted({the(r['store']) for r in rest}))} {'serves' if len({r['store'] for r in rest}) == 1 else 'serve'} {repo}." if rest else ""
        return entry("waiting", "In review", wait_text.strip() + rest_text + own_text, link, who)
    same = [r for r in rows if r["store"] in SAME_NUMBERING and ver(r["live"])]
    if not same:
        return entry("unknown", "Not measured", "None of its stores reports a version the page can compare with the code's." + own_text, link)
    newest = max(ver(r["live"]) for r in same)
    if newest > ver(repo):
        shown = ".".join(str(x) for x in newest)
        return entry("met", shown, f"The stores serve {shown}, which is newer than the {repo} written in the code's version file.{own_text}", link)
    return entry("met", repo, f"Every store it is in serves {repo}, the same version as the code.{own_text}{blind}", link)


# ------------------------------------------------------------------------ Checks

def std_checks(app: dict) -> dict:
    w = app.get("workflows")
    link = f"{app.get('repository_url')}/actions" if app.get("repository_url") else None
    if not w:
        return entry("unknown", "Could not read", "The page could not read this repository's automated checks this time.", link)
    failing = w.get("failing") or []
    if not failing:
        if not w.get("with_runs"):
            return entry("unknown", "No runs yet", "None of its automated checks has run on this branch yet.", link)
        if w["with_runs"] == 1:
            return entry("met", "Passing", "Its one automated check is passing.", link)
        return entry("met", "Passing", f"None of the {w['with_runs']} automated checks that ran here is failing.", link)
    first = failing[0]
    when = f" on {day(first.get('date'))}" if day(first.get("date")) else ""
    rest = f" {count(len(failing) - 1, 'other is', 'others are')} failing too." if len(failing) > 1 else ""
    return entry("agent", f"{len(failing)} failing", f"The {first['name']} check failed{when}.{rest}", first.get("url") or link, AGENT)


# ------------------------------------------------------------------------ Health

def std_health(app: dict) -> dict:
    if not is_app(app):
        return not_an_app(app)
    raw = app.get("pulse_data")
    link = app.get("pulse") or None
    if not raw:
        return entry("unknown", "Not measured", "This app has no Pulse page yet, so its ratings and crashes are not read.")
    if raw.get("unreadable"):
        return entry("unknown", "Could not read", "The app's Pulse data could not be read this time.", link)
    if raw.get("stale"):
        age = raw.get("age_hours")
        old = count(age // 24, "day", "days") + " old" if isinstance(age, int) and age >= 48 else "out of date"
        return entry("agent", "Report is old", f"The app's Pulse data is {old}, so its ratings and crashes may have changed since.", link, AGENT)
    needs = raw.get("needs") or []
    crashes = [n for n in needs if n.get("rule") in ("crash-live", "roku-crash", "fix-unreleased")]
    reviews = [n for n in needs if n.get("rule") == "review-low"]
    rating = [n for n in needs if n.get("rule") == "play-rating"]
    over = len(crashes) + len(reviews) + len(rating)
    more = f" {count(over - 1, 'other reading is', 'other readings are')} over the line too." if over > 1 else ""
    if crashes:
        return entry("agent", count(len(crashes), "crash", "crashes"), crashes[0]["text"] + more, link, AGENT)
    if reviews:
        return entry("you", count(len(reviews), "review", "reviews"), f"A low review has no reply. {reviews[0]['text']}{more}", link, YOU)
    if rating:
        return entry("agent", "Rating under 4", rating[0]["text"] + more, link, AGENT)
    ratings = [r for r in raw.get("ratings") or [] if isinstance(r.get("average"), (int, float))]
    if not ratings:
        return entry("met", "Nothing over", "Pulse reports no crash, review, or rating over its line. No store has given a rating yet.", link)
    low = min(r["average"] for r in ratings)
    said = join([f"{r['average']:.1f} on {the(r['store'])}" for r in ratings])
    return entry("met", f"{low:.1f} stars", f"Rated {said}, and no crash or review is over its line.", link)


# ---------------------------------------------------------------------- Template

def std_template(app: dict, manifest_entry: dict) -> dict:
    kind = app.get("kind")
    if kind == "template":
        return na("Does not apply: this is the template itself.")
    if kind == "plugin":
        s = (app.get("drift") or {}).get("skills")
        if not s:
            return entry("unknown", "Could not read", "The page could not compare the packaged skills with the template this time.", "#/template")
        off = (s.get("differs") or 0) + (s.get("missing") or 0)
        total = s.get("template_total") or 0
        if not off:
            return entry("met", "Current", f"All {total} of the owner's skills match the template.", "#/template")
        return entry("agent", f"Behind {off}", f"{count(off, 'skill does', 'skills do')} not match the template, out of {total}. The package is rebuilt from the template each day.", "#/template", AGENT)
    if manifest_entry.get("drift", True) is False:
        return na(f"Does not apply: {app.get('name')} is kept inside the template's own repository and takes no shared files.")
    s = app.get("sync")
    if not s:
        return entry("unknown", "Could not read", "The page could not compare this app's shared files with the template this time.", "#/template")
    n = s.get("behind_count") or 0
    if not n:
        when = f" It last took them on {day((s.get('stamp') or {}).get('date'))}." if day((s.get("stamp") or {}).get("date")) else ""
        return entry("met", "Current", f"Every shared file it takes from the template is current.{when}", "#/template")
    names = [f.get("path") for f in (s.get("files") or [])[:3] if f.get("path")]
    listed = f": {join(names)}{', and more' if n > len(names) else ''}" if names else ""
    return entry("agent", f"Behind {n}", f"{count(n, 'shared file is', 'shared files are')} behind the template{listed}.", "#/template", AGENT)


# ------------------------------------------------------------------ Public pages

def pr_open(pulls: list[dict], ref: dict | None) -> bool:
    return bool(ref) and any(p.get("repository") == ref.get("repository") and p.get("number") == ref.get("number") for p in pulls)


def std_pages(app: dict, pulls: list[dict]) -> dict:
    if not is_app(app):
        return not_an_app(app)
    s = app.get("surfaces")
    link = f"#/app/{app['id']}"
    if not s:
        return entry("unknown", "Not measured", "The page has no list of this app's public pages, or could not read them this time.", link)
    pages = s.get("pages") or []
    kinds = {p["kind"] for p in pages}
    for need in ("support", "privacy"):
        if need not in kinds:
            return entry("agent", f"No {need} page", f"No {kind_word(need)} is listed for this app's own site.", link, AGENT)
    gone = [p for p in pages if p.get("status") == "not_found"]
    for p in gone:
        if not pr_open(pulls, p.get("planned_in")):
            return entry("agent", f"{p.get('label') or p['kind'].title()} missing"[:40], f"The {kind_word(p['kind'])} at {p['url'].replace('https://', '')} answers that it does not exist.", p["url"], AGENT)
    if gone:
        ref = gone[0]["planned_in"]
        return entry("agent", "Page on its way", f"The {kind_word(gone[0]['kind'])} is not live yet; pull request {ref['number']} adds it and is still open.",
                     f"https://github.com/{ref['repository']}/pull/{ref['number']}", AGENT)
    d = s.get("deletion") or {}
    if d.get("required"):
        if not d.get("page"):
            where = "People can delete their account inside the app, and no page on its site says how." if d.get("in_app") else "There is no way to delete an account, in the app or on a page."
            return entry("agent", "No deletion page", where, link, AGENT)
        if d.get("page_ok") == "ok" and d.get("names_deletion") is False:
            return entry("agent", "Deletion not named", f"The {kind_word(d['page'])} is meant to say how to delete an account, and does not mention it.", link, AGENT)
    unsure = [p for p in pages if p.get("status") != "ok"]
    if unsure:
        return entry("unknown", "Could not check", f"The {join([kind_word(p['kind']) for p in unsure])} could not be reached this time, which is not the same as missing.", link)
    has = join([kind_word(k).replace(" page", "") for k in dict.fromkeys(p["kind"] for p in pages)])
    dele = "" if d.get("required") else " It has no accounts of its own, so it needs no deletion page."
    return entry("met", count(len(pages), "page", "pages"), f"Its {has} pages all answer on its own site.{dele}", link)


# ------------------------------------------------------------------- One address

def std_address(app: dict, rollouts: list[dict], manifest_entry: dict | None = None) -> dict:
    if not is_app(app):
        return not_an_app(app)
    s = app.get("surfaces")
    link = f"#/app/{app['id']}"
    if not s or not s.get("support_address"):
        return entry("unknown", "Not measured", "No support address is recorded for this app, or its pages could not be read this time.", link)
    addr = s["support_address"]
    found = next((a for a in s.get("addresses") or [] if a.get("address") == addr), None)
    if found and found.get("mx") is False:
        return entry("you", "No mail route", f"{addr} is the support address, and its domain does not accept mail yet, so a message to it is lost. Mail forwarding is set where the domain is registered.", link, YOU)
    # A privacy page may name its own address on purpose, so only the other pages are compared.
    others = [a for a in s.get("addresses") or [] if a.get("live") and any(k != "privacy" for k in a.get("kinds") or []) and a.get("address") != addr]
    if others:
        where = join(sorted({kind_word(k) for a in others for k in a.get("kinds") or [] if k != "privacy"}))
        return entry("agent", "Site differs", f"Its {where} {'shows' if ' and ' not in where else 'show'} an address other than {addr}.", link, AGENT)
    silent = [p for p in s.get("pages") or [] if p.get("kind") == "support" and p.get("status") == "ok" and p.get("names_support_address") is False]
    if silent:
        return entry("agent", "Site differs", f"Its support page does not show {addr}.", link, AGENT)
    listing = s.get("store") or {}
    off = ""
    if listing.get("support_url") and listing.get("points_at_support") is False:
        off = f" The App Store's support link goes to {listing['support_url'].replace('https://', '')}, not its support page."
    roll = next((r for r in rollouts or [] if r.get("title", "").strip() == ADDRESS_ROLLOUT), None)
    box = next((i for i in (roll or {}).get("items", []) if i.get("app") == app["id"]), None)
    if box and not box.get("done") and roll.get("state") == "open":
        return entry("agent", "Next release", f"Its site names {addr}. The store listing and the review contact change with its next release, which is when they can be edited.{off}", roll.get("url"), AGENT)
    if off:
        return entry("agent", "Store link differs", f"Its site names {addr}.{off}", link, AGENT)
    if box and box.get("done"):
        if not (manifest_entry or {}).get("stores"):
            return entry("met", "Same everywhere", f"Every page on its site names {addr}, and it has no store listing to differ.", roll.get("url"))
        return entry("met", "Same everywhere", f"Its site, store listing, and review contact all name {addr}.", roll.get("url"))
    return entry("met", "Same on site", f"Every page on its site names {addr}. No store listing is recorded to compare.", link)


# ------------------------------------------------------- Announced and Your words

def promotion_link(app: dict) -> str | None:
    return f"{app['repository_url']}/blob/{app.get('branch', 'main')}/PROMOTION.md" if app.get("repository_url") else None


def std_announced(app: dict) -> dict:
    if not is_app(app):
        return not_an_app(app)
    live = app.get("live_versions") or []
    p = app.get("promotion")
    if not live:
        return na("Does not apply yet: no store serves a release of this app, so there is nothing to announce.")
    if not p:
        return entry("unknown", "Not measured", "This app has no promotion notes on its main branch, so the page cannot tell what was announced.")
    todo = p.get("unannounced") or []
    if not todo:
        return entry("met", "Up to date", "Every release people can get is either announced or marked as not announced on purpose.", promotion_link(app))
    said = join([f"{v['version']} ({join(v.get('platforms') or [])})" for v in todo[:3]]) + (", and more" if len(todo) > 3 else "")
    return entry("you", f"{len(todo)} not announced", f"{said} {'is' if len(todo) == 1 else 'are'} live and neither announced nor marked as not announced on purpose. Announcing is your choice.", promotion_link(app), YOU)


def std_words(app: dict) -> dict:
    if not is_app(app):
        return not_an_app(app)
    p = app.get("promotion")
    if not p:
        return entry("unknown", "Not measured", "The page reads your words from the promotion notes on an app's main branch, and this app has none there.")
    n = p.get("owner_slots_open") or 0
    if not n:
        return entry("met", "Written", "Your one line, your paragraph, and who the app is for are all written.", promotion_link(app))
    return entry("you", f"{n} to write", f"{count(n, 'of your three pieces is', 'of your three pieces are')} still blank: the one line, the paragraph, and who the app is for. Only you write these.", promotion_link(app), YOU)


# ----------------------------------------------------------------------- compute

def compute(app: dict, manifest_entry: dict | None = None, rollouts: list[dict] | None = None, pulls: list[dict] | None = None) -> dict:
    """One entry per column, in COLUMNS order. A column that throws is 'unknown', never a blank grid."""
    e = manifest_entry or {}
    makers = {
        "stores": lambda: std_stores(app, e),
        "checks": lambda: std_checks(app),
        "health": lambda: std_health(app),
        "template": lambda: std_template(app, e),
        "pages": lambda: std_pages(app, pulls or []),
        "address": lambda: std_address(app, rollouts or [], e),
        "announced": lambda: std_announced(app),
        "words": lambda: std_words(app),
    }
    out = {}
    for key in KEYS:
        try:
            out[key] = makers[key]()
        except Exception as err:  # one column never blanks the row
            out[key] = entry("unknown", "Could not work out", f"The page could not work this out from what it collected ({type(err).__name__}).")
    return out
