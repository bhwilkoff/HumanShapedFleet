"""Facts about each app's public pages, read over HTTPS, and never judged here.

Standard library only. The collector records what a page returned, the date the
page says it was last updated, which addresses it shows, and whether each
address's domain has a mail exchanger. Whether a fact is worth a person's
attention is decided in fleet.js (DESIGN.md, "Public surfaces"). A network
failure is recorded as "could_not_check", never as "not_found": only a definite
404 or 410 from the site itself says a page is missing.

Outside page content is untrusted data. It is read as text, matched against
fixed patterns, and never executed or obeyed.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "Mozilla/5.0 (compatible; link-check)"
PAGE_TIMEOUT = 15
MAX_BYTES = 800_000
# DNS over HTTPS at a public resolver, because Python's standard library cannot
# ask for MX records. Cloudflare's JSON endpoint answers with the record list.
DOH = "https://cloudflare-dns.com/dns-query"

MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]
DATE_WORDS = r"(?:last\s+updated|updated|effective(?:\s+date)?)"
DATE_FULL = re.compile(DATE_WORDS + r"[:\s· -]{0,12}(" + "|".join(m.title() for m in MONTHS) + r")\s+(\d{1,2}),?\s+(20\d{2})", re.I)
DATE_MONTH = re.compile(DATE_WORDS + r"[:\s· -]{0,12}(" + "|".join(m.title() for m in MONTHS) + r")\s+(20\d{2})", re.I)
DATE_ISO = re.compile(DATE_WORDS + r"[:\s· -]{0,12}(20\d{2})-(\d{2})-(\d{2})", re.I)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
ROLE_WORDS = {"support", "hello", "help", "privacy", "legal", "press", "contact", "meet", "info", "dmca", "takedown", "abuse", "security"}
NOT_TLDS = {"png", "jpg", "jpeg", "gif", "svg", "webp", "css", "js", "ico", "woff", "woff2", "json", "html", "map"}


# ------------------------------------------------------------------- fetching

def fetch(url: str, timeout: int = PAGE_TIMEOUT, max_bytes: int = MAX_BYTES, accept: str = "text/html,*/*") -> dict:
    """One HTTPS request, one retry after a network error or a server error.

    Returns {status, final_url, text, error}. `status` is None when nothing
    answered. Redirects are followed by urllib.
    """
    if not url.startswith("https://"):
        return {"status": None, "final_url": url, "text": "", "error": "only https addresses are read"}
    last: dict = {}
    for attempt in (1, 2):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read(max_bytes).decode("utf-8", "replace")
                return {"status": r.status, "final_url": r.geturl(), "text": body, "error": None}
        except urllib.error.HTTPError as e:
            last = {"status": e.code, "final_url": url, "text": "", "error": f"answered {e.code}"}
            if e.code < 500:
                return last
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            reason = getattr(e, "reason", e)
            last = {"status": None, "final_url": url, "text": "", "error": f"could not connect: {reason}"[:160]}
    return last


def classify(status, error=None) -> str:
    """ok, not_found, or could_not_check. Only the site saying 404 or 410 counts as missing."""
    if status is not None and 200 <= status < 300:
        return "ok"
    if status in (404, 410):
        return "not_found"
    return "could_not_check"


# ------------------------------------------------------------------- reading a page

def visible_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", raw)
    raw = re.sub(r"(?s)<!--.*?-->", " ", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(raw)).strip()


def stated_date(text: str) -> dict | None:
    """The page's own 'last updated' date, if it states one. Month-only dates read as the first of the month."""
    m = DATE_FULL.search(text)
    if m:
        mo = MONTHS.index(m.group(1).lower()) + 1
        d = _date(int(m.group(3)), mo, int(m.group(2)))
        return {"said": f"{m.group(1).title()} {int(m.group(2))}, {m.group(3)}", "date": d} if d else None
    m = DATE_ISO.search(text)
    if m:
        d = _date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        return {"said": f"{m.group(1)}-{m.group(2)}-{m.group(3)}", "date": d} if d else None
    m = DATE_MONTH.search(text)
    if m:
        mo = MONTHS.index(m.group(1).lower()) + 1
        return {"said": f"{m.group(1).title()} {m.group(2)}", "date": _date(int(m.group(2)), mo, 1)}
    return None


def _date(y: int, m: int, d: int) -> str | None:
    try:
        return dt.date(y, m, d).isoformat()
    except ValueError:
        return None


def addresses(raw: str) -> list[str]:
    """Every mail address a page shows, lower-cased, in order of first appearance."""
    seen: list[str] = []
    for m in EMAIL.finditer(html.unescape(raw)):
        a = m.group(0).strip(".").lower()
        if a.rsplit(".", 1)[-1] in NOT_TLDS or re.search(r"@\d+x\.", a):
            continue
        if a not in seen:
            seen.append(a)
    return seen


def own_domains(public: dict) -> set[str]:
    """The app's own site domains: the hosts of its listed pages, and the domain of its support address."""
    out = set()
    for spec in public.get("pages", []):
        host = urllib.parse.urlparse(spec["url"]).netloc.lower().removeprefix("www.")
        if host:
            out.add(host)
    sa = (public.get("support_address") or "").lower()
    if "@" in sa:
        out.add(sa.split("@")[1])
    return out


def on_domain(domain: str, domains: set[str]) -> bool:
    return any(domain == d or domain.endswith("." + d) for d in domains)


def sort_addresses(found: list[str], domains: set[str]) -> tuple[list[str], list[dict]]:
    """Splits what a page shows into role addresses kept verbatim and personal ones kept without their text.

    An address is kept only when it is on the app's own site domain and its local part is a role word.
    Anything else becomes {"kind", "domain"} where kind says whether the domain is the app's, and the
    domain is used once, to look up whether it receives mail, and is not stored.
    """
    roles, personal = [], []
    for a in found:
        local, domain = a.split("@")
        if on_domain(domain, domains) and local in ROLE_WORDS:
            roles.append(a)
        else:
            personal.append({"kind": "this_domain" if on_domain(domain, domains) else "other_domain", "domain": domain})
    return roles, personal


def has_anchor(raw: str, fragment: str) -> bool:
    f = re.escape(fragment)
    return bool(re.search(rf"""\b(?:id|name)\s*=\s*["']{f}["']""", raw))


def read_page(spec: dict, fetcher=fetch, domains: set[str] | None = None) -> dict:
    """One listed page: whether it resolves, its stated date, its addresses, and whether it names a word."""
    url = spec["url"]
    base, _, fragment = url.partition("#")
    got = fetcher(base)
    status = classify(got.get("status"), got.get("error"))
    out = {"kind": spec["kind"], "label": spec.get("label") or spec["kind"].replace("_", " ").capitalize(),
           "url": url, "status": status, "http": got.get("status"),
           "final_url": got.get("final_url") if got.get("final_url") != base else None,
           "planned_in": spec.get("planned_in"), "updated": None, "updated_on": None,
           "emails": [], "personal": [], "anchor_found": None, "error": got.get("error") if status == "could_not_check" else None}
    if status == "ok":
        raw = got.get("text") or ""
        text = visible_text(raw)
        sd = stated_date(text)
        if sd:
            out["updated"], out["updated_on"] = sd["said"], sd["date"]
        out["emails"], out["personal"] = sort_addresses(addresses(raw), domains if domains is not None else own_domains({"pages": [spec]}))
        if fragment:
            out["anchor_found"] = has_anchor(raw, fragment)
        out["_text"] = text.lower()
    return out


# ------------------------------------------------------------------- mail routes

def mx_lookup(domain: str, fetcher=fetch) -> bool | None:
    """True when the domain publishes a mail exchanger, False when it does not, None when the lookup failed."""
    url = f"{DOH}?name={urllib.parse.quote(domain)}&type=MX"
    got = fetcher(url, accept="application/dns-json")
    if got.get("status") != 200:
        return None
    try:
        d = json.loads(got["text"])
    except (ValueError, TypeError):
        return None
    status = d.get("Status")
    if status == 3:  # the name does not exist
        return False
    if status != 0:
        return None
    rows = [a for a in d.get("Answer") or [] if a.get("type") == 15]
    real = [a for a in rows if not re.match(r"^\s*\d+\s+\.?\s*$", str(a.get("data", "")))]  # "0 ." is a refusal of mail
    return bool(real)


# ------------------------------------------------------------------- an app

def check_app(public: dict, today: dt.date, fetcher=fetch) -> dict:
    """Facts for one app from its manifest block (fleet.json "public")."""
    pages = []
    domains = own_domains(public)
    for spec in public.get("pages", []):
        p = read_page(spec, fetcher, domains)
        pages.append(p)
    mx_cache: dict[str, bool | None] = {}

    def mx(domain: str):
        if domain not in mx_cache:
            mx_cache[domain] = mx_lookup(domain, fetcher)
        return mx_cache[domain]

    support = (public.get("support_address") or "").lower() or None
    live_addresses: dict[str, list[str]] = {}
    personal: dict[str, dict] = {}
    counted: set[str] = set()
    for p in pages:
        for a in p["emails"]:
            live_addresses.setdefault(a, []).append(p["kind"])
        found = p.pop("personal")
        p["personal"] = [q["kind"] for q in found]
        base = p["url"].partition("#")[0]
        if base in counted:
            continue
        counted.add(base)
        for q in found:
            e = personal.setdefault(q["kind"], {"address": None, "personal": q["kind"], "domains": set(), "count": 0, "kinds": []})
            e["count"] += 1
            e["domains"].add(q["domain"])
            if p["kind"] not in e["kinds"]:
                e["kinds"].append(p["kind"])
    addrs = []
    for a, kinds in live_addresses.items():
        addrs.append({"address": a, "domain": a.split("@")[1], "mx": mx(a.split("@")[1]), "kinds": kinds, "live": True})
    for kind in ("other_domain", "this_domain"):
        e = personal.get(kind)
        if e:
            results = [mx(d) for d in sorted(e.pop("domains"))]
            e["mx"] = False if results and all(r is False for r in results) else True if any(r is True for r in results) else None
            e["domain"] = None
            e["live"] = True
            addrs.append(e)
    if support and support not in live_addresses:
        addrs.append({"address": support, "domain": support.split("@")[1], "mx": mx(support.split("@")[1]), "kinds": [], "live": False})
    for p in pages:
        p["names_support_address"] = (support in p["emails"]) if (support and p["status"] == "ok") else None
    dele = dict(public.get("deletion") or {})
    if dele.get("page"):
        host = next((p for p in pages if p["kind"] == dele["page"]), None)
        if host is None:
            dele["page_ok"], dele["names_deletion"] = None, None
        else:
            dele["page_ok"] = host["status"]
            if host["status"] == "ok":
                anchor = host.get("anchor_found")
                dele["names_deletion"] = ("delet" in host.get("_text", "")) and anchor is not False
            else:
                dele["names_deletion"] = None
    for p in pages:
        p.pop("_text", None)
    return {"checked_on": today.isoformat(), "support_address": support,
            "support_address_note": public.get("support_address_note"),
            "pages": pages, "addresses": addrs, "deletion": dele or None,
            "pull_requests": public.get("pull_requests", [])}


# ------------------------------------------------------------------- the store listing

APPLE_LOOKUP = "https://itunes.apple.com/lookup"
SUPPORT_LINK = re.compile(r'"text":"Support","clickAction":\{.{0,600}?"url":"(https?://[^"]+)"', re.S)


def apple_listing(stores: dict, fetcher=fetch) -> dict | None:
    """What the App Store's public listing says: live version and date, and its Support link.

    Reads the public lookup service and the public listing page; no credential.
    """
    if not stores or not (stores.get("apple_app_id") or stores.get("apple_bundle_id")):
        return None
    q = {"id": stores["apple_app_id"]} if stores.get("apple_app_id") else {"bundleId": stores["apple_bundle_id"]}
    got = fetcher(f"{APPLE_LOOKUP}?{urllib.parse.urlencode({**q, 'country': 'us'})}", accept="application/json")
    if got.get("status") != 200:
        return {"status": "could_not_check", "error": got.get("error") or f"lookup answered {got.get('status')}"}
    try:
        res = json.loads(got["text"]).get("results") or []
    except (ValueError, TypeError):
        return {"status": "could_not_check", "error": "the lookup did not answer in a form that could be read"}
    if not res:
        return {"status": "not_listed"}
    r = res[0]
    out = {"status": "ok", "store": "App Store", "track_url": (r.get("trackViewUrl") or "").split("?")[0],
           "version": r.get("version"), "released": (r.get("currentVersionReleaseDate") or "")[:10] or None,
           "support_url": None, "support_status": None, "support_http": None}
    page = fetcher(f"https://apps.apple.com/us/app/id{r.get('trackId')}", accept="text/html")
    if page.get("status") == 200:
        m = SUPPORT_LINK.search(page.get("text") or "")
        if m:
            out["support_url"] = m.group(1)
    else:
        out["support_error"] = "the listing page could not be read"
    if out["support_url"]:
        s = fetcher(out["support_url"].split("#")[0])
        out["support_status"] = classify(s.get("status"), s.get("error"))
        out["support_http"] = s.get("status")
    return out


def normal(url: str | None) -> str:
    if not url:
        return ""
    u = urllib.parse.urlparse(url.split("#")[0])
    path = u.path.rstrip("/")
    if path.endswith("/index.html"):
        path = path[: -len("/index.html")]
    return f"{u.netloc.lower().removeprefix('www.')}{path}"


def support_points(listing: dict, pages: list[dict]) -> None:
    """Says whether the store's Support link is the app's own support page, by comparing addresses."""
    url = listing.get("support_url")
    if not url:
        return
    support = [p for p in pages if p["kind"] == "support"]
    listing["points_at_support"] = any(normal(p["url"]) == normal(url) or normal(p.get("final_url")) == normal(url) for p in support)
    listing["support_path"] = urllib.parse.urlparse(url).path or "/"
