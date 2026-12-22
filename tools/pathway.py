"""Where each app's current version is on its one path (SYSTEM.md section 8).

idea, built, seen on a device, test build, store, announced. A stage is computed
from evidence, never typed. The version's stage is the furthest one with evidence;
every stage without it is marked, and a source that could not be read is "not
measured", never an absence. Standard library only; writes nothing.

VERSIONS.json, at the root of an app's repository, holds only what nothing else
can show. Every field shown is required.

    {
      "seen": [
        {"version": "1.3.13", "platform": "ios", "device": "iphone12",
         "build": "284", "commit": "<sha of what ran>", "on": "2026-12-22",
         "artifact": "docs/seen/1.3.13-ios.png"}
      ],
      "cannot_see": [
        {"version": "1.3.13", "platform": "roku",
         "reason": "The Roku on the bench is with the repair shop.", "on": "2026-12-22"}
      ],
      "ship": [{"version": "1.3.13", "on": "2026-12-23"}]
    }

`platform` is a name from the app's `platforms` in fleet.json. `artifact` is a
file committed in the repository, or an https address. `device` is a bench key.
`ship` is a copy of the owner's ship record; it is never taken as approval.

Agents write this file and the page is public, so none of its text is published.
What leaves here is picked from fixed lists (platform and device kinds), is a real
date, or is a commit git found in the repository. The page links to the file for
the rest, a `reason` above all.

A stage or a platform may say "no" only when everything that could have said "yes"
was read. `verdict` holds that rule, and every "no" below goes through it.
"""
from __future__ import annotations

import datetime as dt
import json
import re

STAGES = [("idea", "Idea"), ("built", "Built"), ("seen", "Seen on a device"),
          ("test_build", "Test build"), ("store", "Store"), ("announced", "Announced")]
# Web pages and the Cast receiver are deployed from main; no version of them is installed.
NOT_DEVICES = {"web", "cast"}
PLATFORM_NAMES = {"ios": "iPhone", "macos": "Mac", "tvos": "Apple TV", "watchos": "Apple Watch",
                  "android": "Android", "windows": "Windows", "roku": "Roku",
                  "webos": "LG TV", "tizen": "Samsung TV"}
APPLE = {"ios", "macos", "tvos", "watchos"}
FAMILY_NAMES = {"apple": "the App Store", "play": "Google Play"}
TEST_PLACES = {"apple": "TestFlight", "play": "Play testing"}
# The workflows that upload a build to a test track, by store family.
UPLOAD_WORKFLOWS = {"appstore-build.yml": "apple", "appstore-build-x27.yml": "apple",
                    "play-release.yml": "play", "android-build.yml": "play"}
# An app's Android check workflow also uploads in some apps, only when asked or on a release tag.
BUILD_AND_UPLOAD = "android-build.yml"
RELEASE_TAG = re.compile(r"^v.*-android$")
RECORD_FIELDS = ("version", "platform", "device", "build", "commit", "on", "artifact")
NUMBER = re.compile(r"(?<![\w.])v?(\d+(?:\.\d+)+)(?![\w]|\.\d)")
DATE = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b|\b(?:January|February|March|April|May|June|July|August|"
                  r"September|October|November|December) \d{1,2}, 20\d{2}\b")
IDEA_WORDS = 5
# A bench key starts with one of these, and only the words on the right are published.
DEVICE_KINDS = {"iphone": "an iPhone", "ipad": "an iPad", "mac": "a Mac", "macbook": "a Mac",
                "appletv": "an Apple TV", "watch": "an Apple Watch", "applewatch": "an Apple Watch",
                "pixel": "a Pixel", "android": "an Android device", "androidtv": "an Android TV",
                "googletv": "a Google TV", "firetv": "a Fire TV", "windows": "a Windows PC",
                "roku": "a Roku", "webos": "an LG TV", "tizen": "a Samsung TV"}
DEVICE = re.compile(r"([a-z]+)(?:[-\d].*)?", re.S)
# The workflows that build or test the app's code: any whose file name has one of these words,
# and these by name. Jobs that make or check data (covers, posters, takedowns) say nothing of a build.
CODE_WORDS = {"build", "test", "tests"}
CODE_CHECKS = {"android-radio-check", "android-read-frames", "apple-design-rules", "apple-plays-check",
               "apple-radio-check", "bundle-audit", "design-tokens", "web-fit"}
FAILED = {"failure", "timed_out", "startup_failure"}
# Stands for a file that could not be read. None is a file that is not there.
UNREAD = object()


def verdict(found: bool, all_read: bool) -> bool | None:
    """True, False, or None for "not measured": nothing found counts as "no" only when all was read."""
    return True if found else (False if all_read else None)


def device_kind(key: str) -> str | None:
    m = DEVICE.fullmatch(key)
    return DEVICE_KINDS.get(m.group(1)) if m else None


def is_code_check(path: str) -> bool:
    m = re.fullmatch(r"\.github/workflows/([^/]+)\.ya?ml", path)
    return bool(m) and (m.group(1) in CODE_CHECKS or bool(CODE_WORDS & set(re.split(r"[-_]", m.group(1)))))


def code_checks(runs) -> dict:
    """The build and test checks among each workflow's latest run, (path, name, conclusion)."""
    out: dict = {"passing": 0, "failing": [], "no_result": []}
    for path, name, conclusion in runs:
        if not is_code_check(path) or conclusion in ("skipped", "neutral"):
            continue
        if conclusion == "success":
            out["passing"] += 1
        else:
            out["failing" if conclusion in FAILED else "no_result"].append(name)
    return {**out, "failing": sorted(out["failing"]), "no_result": sorted(out["no_result"])}


def device_platforms(platforms) -> list[str]:
    return [p for p in platforms or [] if p not in NOT_DEVICES]


def families(stores) -> list[str]:
    stores = stores or {}
    out = []
    if stores.get("apple_app_id") or stores.get("apple_bundle_id"):
        out.append("apple")
    if stores.get("play_package"):
        out.append("play")
    return out


def uploads_a_build(name: str, workflow_text: str | None, run: dict) -> bool:
    """Whether a successful run of `name` put a build in a test track."""
    if name != BUILD_AND_UPLOAD:
        return True
    return "upload-google-play" in (workflow_text or "") and (
        run.get("event") == "workflow_dispatch" or bool(RELEASE_TAG.match(run.get("head_branch") or "")))


def uploads_read(uploads: dict | None, family: str) -> bool:
    """Whether every upload run of this family, and the version it built, could be read."""
    rows = (uploads or {}).get(family)
    return rows is not None and all(r.get("version") for r in rows)


def store_read(rows: list[dict], listing: dict | None = None) -> bool:
    """Whether a store's rows, or its public listing, say which version it serves."""
    if any(r.get("class") == "live" and not number(r.get("live") or r.get("version")) for r in rows):
        return False
    listing = listing or {}
    return bool(rows) or listing.get("status") == "not_listed" or (
        listing.get("status") == "ok" and bool(number(listing.get("version"))))


def number(text) -> str | None:
    """"1.42.6 (vc57)" and "v1.42.6" are both 1.42.6."""
    m = NUMBER.search(str(text or ""))
    return m.group(1) if m else None


def _names(platforms, last="or") -> str:
    return _join([PLATFORM_NAMES.get(p, p) for p in platforms], last)


def _join(words, last="and") -> str:
    if len(words) < 3:
        return f" {last} ".join(words)
    return f"{', '.join(words[:-1])}, {last} {words[-1]}"


# ------------------------------------------------------------- VERSIONS.json

def _is_date(text) -> bool:
    try:
        dt.date.fromisoformat(str(text))
    except ValueError:
        return False
    return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(text)))


def read_versions(text) -> tuple[dict, list[str]]:
    """The file's usable records, and one line for each thing that could not be used.

    `unusable` holds the version and platform of each seen record that could not be read, None
    where even that is not known, so that a broken record is never taken for no record."""
    out: dict = {"seen": [], "cannot_see": [], "ship": [], "unusable": []}
    if text is None:
        return out, []
    if text is UNREAD:
        return {**out, "unusable": [(None, None)]}, ["VERSIONS.json could not be read."]
    try:
        raw = json.loads(text)
        if not isinstance(raw, dict):
            raise ValueError
    except ValueError:
        return {**out, "unusable": [(None, None)]}, ["VERSIONS.json is not a JSON object, so none of it counts."]
    problems = []
    need = {"seen": RECORD_FIELDS, "cannot_see": ("version", "platform", "reason", "on"),
            "ship": ("version", "on")}
    for key, fields in need.items():
        rows = raw.get(key, [])
        if not isinstance(rows, list):
            problems.append(f"VERSIONS.json: {key} is not a list.")
            if key == "seen":
                out["unusable"].append((None, None))
            continue
        for i, row in enumerate(rows, 1):
            said = row if isinstance(row, dict) else {}
            version = number(said.get("version"))
            platform = said.get("platform")
            platform = platform if isinstance(platform, str) and platform in {*PLATFORM_NAMES, *NOT_DEVICES} else None
            missing = [f for f in fields if not (isinstance(said.get(f), str) and said[f].strip())]
            problem = (f"lacks {_join(missing)}" if missing else
                       "has no version number" if not version else
                       "has no known platform" if "platform" in fields and not platform else
                       "has no real date in `on`" if not _is_date(said["on"]) else
                       "has no commit sha" if key == "seen" and not re.fullmatch(r"[0-9a-f]{7,40}", said["commit"])
                       else None)
            if not problem:
                out[key].append({**said, "version": version})
                continue
            problems.append(f"VERSIONS.json: {key} record {i} {problem}.")
            if key == "seen":
                out["unusable"].append((version, platform))
    return out, problems


def docs_only(paths) -> bool:
    """True when nothing in `paths` can change what a build does."""
    return all(p == "VERSIONS.json" or p.startswith("docs/") or p.endswith(".md") for p in paths)


def current(record_commit: str, targets: list[str], all_targets: bool, changed) -> bool | None:
    """Whether what was seen is the same code as one of `targets`, or None when that cannot be
    told. `all_targets` is false when a commit that belongs in the list could not be read.
    `changed(a, b)` lists the files that differ, or None when git cannot compare."""
    diffs = [changed(record_commit, target) for target in targets]
    return verdict(any(d is not None and docs_only(d) for d in diffs), all_targets and None not in diffs)


def seen_platforms(doc: dict, version: str, platforms: list[str], targets: list[str], all_targets: bool,
                   changed, exists, url: str | None = None) -> list[dict]:
    """One row per platform the version ships on: seen, cannot (a reason is written), not_seen,
    or unread when something that could show it was seen could not be read."""
    out = []
    for p in platforms:
        row = {"platform": p, "name": PLATFORM_NAMES.get(p, p), "url": None}
        mine = [r for r in doc["seen"] if r["version"] == version and r["platform"] == p]
        broken = any(v in (None, version) and q in (None, p) for v, q in doc["unusable"])
        no, unread = "No record that anyone saw it.", "A record could not be read." if broken else None
        for r in sorted(mine, key=lambda r: r["on"], reverse=True):
            there = True if r["artifact"].startswith("https://") else exists(r["artifact"])
            same = current(r["commit"], targets, all_targets, changed)
            if there and same:
                kind = device_kind(r["device"])
                row.update(state="seen", detail=f"Seen{f' on {kind}' if kind else ''} on {r['on']}, "
                                                f"at commit {r['commit'][:7]}.")
                break
            if there is False:
                no = "The record's artifact is not in the repository."
            elif there is None or same is None:
                unread = unread or f"Whether the record of {r['on']} still holds could not be read."
            else:
                # git compared this commit, so it is one of the repository's and not some other hex.
                no = f"Seen at commit {r['commit'][:7]} on {r['on']}; the code has changed since."
        if "state" not in row:
            why = next((c for c in doc["cannot_see"] if c["version"] == version and c["platform"] == p), None)
            if verdict(False, not unread) is None:
                row.update(state="unread", detail=unread)
            elif why:
                row.update(state="cannot", detail=f"Could not be seen. The reason was written on {why['on']}.", url=url)
            else:
                row.update(state="not_seen", detail=no)
        out.append(row)
    return out


def test_build_gate(doc: dict, version: str, platforms: list[str], commit: str, changed,
                    exists) -> list[str]:
    """Why a test build of `commit` may not go out; empty when it may (SYSTEM.md section 8)."""
    rows = seen_platforms(doc, version, device_platforms(platforms), [commit], True, changed, exists)
    return [f"{version} is not shown as seen on {r['name']}. {r['detail']}" for r in rows
            if r["state"] in ("not_seen", "unread")]


# --------------------------------------------------------------- each stage

def _stage(state: str, detail: str, url: str | None = None, mark: str | None = None,
           gap: str | None = None) -> dict:
    """`gap` is the few words the version's line says when this is the first stage not met.
    `state` is met, unmet, unknown, or declined (settled, and no evidence of getting there)."""
    return {"state": state, "detail": detail, "url": url, "gap": gap,
            "mark": mark or {"met": "met", "declined": "met", "unmet": "agent"}.get(state, "unknown")}


def idea(version: str, files: dict, url_of) -> dict:
    """A dated line that names the version and says something more about it."""
    for name, text in files.items():
        for n, line in enumerate((text if isinstance(text, str) else "").splitlines(), 1):
            if not DATE.search(line) or version not in NUMBER.findall(line):
                continue
            rest = NUMBER.sub(" ", DATE.sub(" ", line))
            if len(re.findall(r"[A-Za-z]{2,}", rest)) >= IDEA_WORDS:
                return _stage("met", f"{name}, line {n}.", url_of(name, n))
    unread = [name for name, text in files.items() if text is UNREAD]
    if verdict(False, not unread) is None:
        return _stage("unknown", f"{_join(unread)} could not be read.", gap="idea line not read")
    return _stage("unmet", f"No dated line in the state files or DECISIONS.md says what {version} is for.",
                  gap="no dated line says what it is for")


def built(version: str, version_file: str, workflows: dict | None, repo_url: str) -> dict:
    url = f"{repo_url}/actions"
    where = f"{version} is in {version_file} on main."
    checks = (workflows or {}).get("code")
    if checks is None:
        return _stage("unknown", f"{where} The build and test checks could not be read.", url, gap="checks not read")
    if checks["failing"]:
        names = _join(checks["failing"])
        return _stage("unmet", f"{where} Failing: {names}.", url, gap=f"not yet built, failing: {names}")
    if checks["no_result"]:
        return _stage("unknown", f"{where} No result from the last run of {_join(checks['no_result'])}.", url,
                      gap="a check has no result")
    if not checks["passing"]:
        return _stage("unknown", f"{where} No run of a build or test check was found.", url, gap="no check has run")
    passed = "The one build or test check" if checks["passing"] == 1 else f"The {checks['passing']} build and test checks"
    return _stage("met", f"{where} {passed} that ran here passed. The test standard is not measured yet.", url)


def seen(rows: list[dict], url: str | None) -> dict:
    if not rows:
        return _stage("unknown", "fleet.json names no device platform for this app.", gap="no device platform named")
    gone = [r for r in rows if r["state"] == "not_seen"]
    if gone:
        names = _names([r["platform"] for r in gone])
        return _stage("unmet", f"Not yet seen on {names}.", url, gap=f"not yet seen on {names}")
    cannot = [r for r in rows if r["state"] == "cannot"]
    said = f" {_names([r['platform'] for r in cannot], 'and')} could not be seen; VERSIONS.json has why." if cannot else ""
    unread = [r["platform"] for r in rows if r["state"] == "unread"]
    if unread:
        names = _join([PLATFORM_NAMES.get(p, p) for p in unread])
        return _stage("unknown", f"The records for {names} could not be checked.{said}", url,
                      gap="device records not checked")
    count = f"Seen on {len(rows) - len(cannot)} of {len(rows)} platforms.{said}"
    if len(cannot) == len(rows):
        # Written reasons let a test build go; they are not sight.
        return _stage("unmet", count, url, "unknown", gap="seen on no device")
    return _stage("met", count, url)


def test_build(version: str, stores: list[str], uploads: dict | None, live: list[dict],
               pulse_stores: list[dict], read: dict) -> dict:
    """Evidence that the build exists in a test track of every store the app is in. A version
    a store already serves or reviews was necessarily built.

    `uploads[family]` is missing when no upload workflow was found, and holds a row with no
    version for each run or workflow that could not be read. `read[family]` is the store's."""
    if not stores:
        return _stage("unknown", "fleet.json names no store that takes test builds.", gap="test build not measured")
    have, missing, unknown, url = [], [], [], None
    for fam in stores:
        run = next((r for r in ((uploads or {}).get(fam) or []) if r.get("version") == version), None)
        store_name = "App Store" if fam == "apple" else "Google Play"
        rows = [s for s in pulse_stores if s.get("store") == store_name]
        in_store = any(number(s.get("live")) == version
                       or number((s.get("in_flight") or {}).get("version")) == version
                       or (s.get("platform") in ("Internal", "Beta", "Alpha") and number(s.get("version")) == version)
                       for s in rows) or any(x.get("store") == store_name and number(x.get("version")) == version
                                             for x in live)
        if run or in_store:
            have.append(TEST_PLACES[fam])
            url = url or (run or {}).get("url")
        elif verdict(False, bool(read.get(fam)) and uploads_read(uploads, fam)) is None:
            unknown.append(TEST_PLACES[fam])
        else:
            missing.append(TEST_PLACES[fam])
    if missing:
        return _stage("unmet", f"No upload of {version} to {_join(missing, 'or')} was found.", gap="no test build found")
    if unknown:
        return _stage("unknown", f"Whether {version} is in {_join(unknown, 'or')} could not be read.", gap="test build not read")
    return _stage("met", f"{version} was uploaded to {_join(have)}.", url)


def store(version: str, stores: list[str], platforms: list[str], live: list[dict],
          pulse_stores: list[dict], read: dict, shipped: dict | None, url: str | None) -> dict:
    """What people can get today. `read[family]` says whether that store could be read at all."""
    if not stores:
        return _stage("unknown", "fleet.json names no store for this app.", gap="no store named")
    have, missing, unknown, review = [], [], [], []
    for fam in stores:
        store_name = "App Store" if fam == "apple" else "Google Play"
        served = [number(x.get("version")) for x in live if x.get("store") == store_name]
        waiting = any(s.get("store") == store_name and s.get("platform") not in ("Internal", "Beta", "Alpha")
                      and number((s.get("in_flight") or {}).get("version")) == version for s in pulse_stores)
        other = any(v and v != version for v in served)
        here = verdict(bool(served) and all(v == version for v in served) and bool(read.get(fam)),
                       bool(read.get(fam)) or other)
        if here:
            have.append(FAMILY_NAMES[fam])
        elif here is None:
            unknown.append(FAMILY_NAMES[fam])
        else:
            missing.append(FAMILY_NAMES[fam])
            if waiting:
                review.append(FAMILY_NAMES[fam])
    word = f" The ship record is dated {shipped['on']}." if shipped else ""
    others = [p for p in platforms if p not in APPLE and not (p == "android" and "play" in stores)]
    unread = f" Not read: {_join([PLATFORM_NAMES.get(p, p) for p in others])}." if others else ""
    if missing:
        if review and review == missing and not unknown:
            return _stage("unmet", f"{version} is in review at {_join(review)}.{word}", url, "waiting",
                          gap=f"in review at {_join(review)}")
        return _stage("unmet", f"{version} is not yet in {_join(missing)}.{word}", url, "you",
                      gap=f"not yet in {_join(missing)}")
    if unknown:
        said = f"{_join(unknown)} could not be read."
        return _stage("unknown", f"{said[0].upper()}{said[1:]}{word}", url, gap=f"{_join(unknown)} not read")
    return _stage("met", f"{version} is in {_join(have)}.{unread}{word}", url)


def announced(version: str, promotion: dict | None, url: str | None) -> dict:
    """The owner's dated row in PROMOTION.md, or their "not announced, on purpose"."""
    if promotion is None:
        return _stage("unknown", "No PROMOTION.md could be read.", gap="announcement not read")
    if version in promotion.get("dated", []):
        return _stage("met", f"{version} has a dated row in the Announced table.", url)
    if version in promotion.get("declined", []):
        return _stage("declined", f"{version} is not announced, on purpose.", url)
    return _stage("unmet", f"{version} has no dated Announced row and no on-purpose line.", url,
                  "you", gap="not yet announced")


# -------------------------------------------------------------- the version

def compute(version: str, stages: dict) -> dict:
    """`stage` is the furthest stage with evidence, `next` the first without. A missing idea
    line is marked and hides nothing measured after it."""
    rows = [{"key": k, "name": n, **stages[k]} for k, n in STAGES]
    met = [r for r in rows if r["state"] == "met"]
    missing = [r for r in rows[1:] + rows[:1] if r["state"] not in ("met", "declined")]
    reached, gap = (met[-1] if met else None), (missing[0] if missing else None)
    word = reached and {"seen": "seen", "test_build": "in testing", "store": "in the store"}.get(
        reached["key"], reached["name"].lower())
    then = gap["gap"] if gap else "not announced, on purpose" if rows[-1]["state"] == "declined" else None
    line = f"{version}: {'; '.join(w for w in (word, then) if w)}."
    if gap and gap["key"] != "idea" and rows[0]["state"] != "met":
        line += " No dated idea line." if rows[0]["state"] == "unmet" else " Idea line not read."
    for r in rows:
        del r["gap"]
    return {"version": version, "stage": reached and reached["key"],
            "next": gap and gap["key"], "line": line, "stages": rows}


def not_read(entry: dict) -> dict | None:
    """The path of an app whose version could not be read, so the page says so."""
    if not entry.get("version_file"):
        return None
    return {"version": None, "stage": None, "next": None, "line": "Its version could not be read.",
            "stages": [], "platforms": [], "problems": []}


def read_app(entry: dict, app: dict, files: dict, versions_text, uploads: dict | None,
             head: str, changed, exists) -> dict | None:
    """One app's path from what the collector already holds, or None when it has no version file.

    `files` maps the state files and DECISIONS.md to their text on the branch, None when the branch
    has no such file, or UNREAD; `versions_text` is VERSIONS.json the same way. `uploads` maps a
    store family to its successful upload runs ({sha, version, url}), or None when unread.
    """
    version = number((app.get("version") or {}).get("version"))
    if not version or not entry.get("version_file"):
        return not_read(entry)
    repo_url = f"https://github.com/{entry['repository']}"
    blob = f"{repo_url}/blob/{head}"
    platforms = device_platforms(entry.get("platforms"))
    stores = families(entry.get("stores"))
    doc, problems = read_versions(versions_text)
    pulse = app.get("pulse_data") or {}
    pulse_stores = [] if pulse.get("unreadable") else pulse.get("stores") or []
    listing = (app.get("surfaces") or {}).get("store") or {}
    live = app.get("live_versions") or []
    read = {"apple": store_read([s for s in pulse_stores if s.get("store") == "App Store"], listing),
            "play": store_read([s for s in pulse_stores if s.get("store") == "Google Play"])}
    targets = [r["sha"] for rows in (uploads or {}).values() for r in rows or []
               if r.get("version") == version] + [head]
    versions_url = f"{blob}/VERSIONS.json" if versions_text is not None else None
    on = seen_platforms(doc, version, platforms, targets, all(uploads_read(uploads, f) for f in stores),
                        changed, exists, versions_url)
    shipped = next((r for r in doc["ship"] if r["version"] == version), None)
    stages = {
        "idea": idea(version, files, lambda name, line: f"{blob}/{name}#L{line}"),
        "built": built(version, entry["version_file"], app.get("workflows"), repo_url),
        "seen": seen(on, versions_url),
        "test_build": test_build(version, stores, uploads, live, pulse_stores, read),
        "store": store(version, stores, platforms, live, pulse_stores, read, shipped,
                       listing.get("track_url") or app.get("pulse")),
        "announced": announced(version, app.get("promotion"),
                               f"{blob}/PROMOTION.md" if app.get("promotion") is not None else None),
    }
    return {**compute(version, stages), "platforms": on, "problems": problems}
