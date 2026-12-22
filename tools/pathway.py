"""Where each app's current version is on its one path (SYSTEM.md section 8).

idea, built, seen on a device, test build, store, announced. A stage is computed
from evidence, never typed: the next stage is the first one with no evidence, and
the version's stage is the one before it. Standard library only; writes nothing.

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
file committed in the repository, or an https address. `ship` is a copy of the
owner's ship record. This file is written by agents, so the copy is shown and
never taken as approval.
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


def number(text) -> str | None:
    """"1.42.6 (vc57)" and "v1.42.6" are both 1.42.6."""
    m = NUMBER.search(str(text or ""))
    return m.group(1) if m else None


def _names(platforms) -> str:
    names = [PLATFORM_NAMES.get(p, p) for p in platforms]
    return _join(names, "or")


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


def read_versions(text: str | None) -> tuple[dict, list[str]]:
    """The file's usable records, and one line for each thing that could not be used."""
    out: dict = {"seen": [], "cannot_see": [], "ship": []}
    if text is None:
        return out, []
    try:
        raw = json.loads(text)
        if not isinstance(raw, dict):
            raise ValueError
    except ValueError:
        return out, ["VERSIONS.json is not a JSON object, so none of it counts."]
    problems = []
    need = {"seen": RECORD_FIELDS, "cannot_see": ("version", "platform", "reason", "on"),
            "ship": ("version", "on")}
    for key, fields in need.items():
        rows = raw.get(key, [])
        if not isinstance(rows, list):
            problems.append(f"VERSIONS.json: {key} is not a list.")
            continue
        for i, row in enumerate(rows, 1):
            missing = [f for f in fields
                       if not (isinstance(row, dict) and isinstance(row.get(f), str) and row[f].strip())]
            if missing:
                problems.append(f"VERSIONS.json: {key} record {i} lacks {_join(missing)}.")
            elif not _is_date(row["on"]):
                problems.append(f"VERSIONS.json: {key} record {i} has no real date in `on`.")
            elif key == "seen" and not re.fullmatch(r"[0-9a-f]{7,40}", row["commit"]):
                problems.append(f"VERSIONS.json: seen record {i} has no commit sha.")
            else:
                out[key].append(row)
    return out, problems


def docs_only(paths) -> bool:
    """True when nothing in `paths` can change what a build does."""
    return all(p == "VERSIONS.json" or p.startswith("docs/") or p.endswith(".md") for p in paths)


def current(record_commit: str, targets: list[str], changed) -> bool:
    """Whether what was seen is the same code as one of `targets`. `changed(a, b)` lists the
    files that differ, or None when either commit cannot be read."""
    for target in targets:
        paths = changed(record_commit, target)
        if paths is not None and docs_only(paths):
            return True
    return False


def seen_platforms(doc: dict, version: str, platforms: list[str], targets: list[str], changed,
                   exists) -> list[dict]:
    """One row per platform the version ships on: seen, cannot (with the reason), or not_seen."""
    out = []
    for p in platforms:
        mine = [r for r in doc["seen"] if r["version"] == version and r["platform"] == p]
        row = {"platform": p, "name": PLATFORM_NAMES.get(p, p), "state": "not_seen",
               "detail": "No record that anyone saw it."}
        for r in sorted(mine, key=lambda r: r["on"], reverse=True):
            if not r["artifact"].startswith("https://") and not exists(r["artifact"]):
                row["detail"] = f"The record's artifact, {r['artifact']}, is not in the repository."
            elif not current(r["commit"], targets, changed):
                row["detail"] = f"Seen at {r['commit'][:7]} on {r['on']}; the code has changed since."
            else:
                row.update(state="seen", detail=f"Build {r['build']} on {r['device']}, {r['on']}.",
                           artifact=r["artifact"])
                break
        if row["state"] != "seen":
            why = next((c for c in doc["cannot_see"] if c["version"] == version and c["platform"] == p), None)
            if why:
                row.update(state="cannot", detail=why["reason"])
        out.append(row)
    return out


def test_build_gate(doc: dict, version: str, platforms: list[str], commit: str, changed,
                    exists) -> list[str]:
    """Why a test build of `commit` may not go out; empty when it may (SYSTEM.md section 8)."""
    rows = seen_platforms(doc, version, device_platforms(platforms), [commit], changed, exists)
    return [f"{version} has not been seen on {r['name']}. {r['detail']}" for r in rows if r["state"] == "not_seen"]


# --------------------------------------------------------------- each stage

def _stage(state: str, detail: str, url: str | None = None, mark: str | None = None,
           gap: str | None = None) -> dict:
    """`gap` is the few words the version's line says when this is the first stage not met."""
    return {"state": state, "detail": detail, "url": url, "gap": gap,
            "mark": mark or {"met": "met", "unmet": "agent"}.get(state, "unknown")}


def idea(version: str, files: dict, url_of) -> dict:
    """A dated line that names the version and says something more about it."""
    for name, text in files.items():
        for n, line in enumerate((text or "").splitlines(), 1):
            if not DATE.search(line) or version not in NUMBER.findall(line):
                continue
            rest = NUMBER.sub(" ", DATE.sub(" ", line))
            if len(re.findall(r"[A-Za-z]{2,}", rest)) >= IDEA_WORDS:
                return _stage("met", f"{name}, line {n}.", url_of(name, n))
    return _stage("unmet", f"No dated line in the state files or DECISIONS.md says what {version} is for.",
                  gap="no dated line says what it is for")


def built(version: str, version_file: str, workflows: dict | None, repo_url: str) -> dict:
    url = f"{repo_url}/actions"
    where = f"{version} is in {version_file} on main."
    if workflows is None:
        return _stage("unknown", f"{where} The checks could not be read.", url, gap="checks not read")
    if workflows.get("failing"):
        names = _join([w["name"] for w in workflows["failing"]])
        return _stage("unmet", f"{where} Failing: {names}.", url, gap=f"not yet built, failing: {names}")
    if not workflows.get("passing"):
        return _stage("unknown", f"{where} No check has passed or failed here.", url, gap="no check has run")
    return _stage("met", f"{where} No check is failing. The test standard is not measured yet.", url)


def seen(rows: list[dict], url: str | None) -> dict:
    if not rows:
        return _stage("unknown", "fleet.json names no device platform for this app.", gap="no device platform named")
    gone = [r for r in rows if r["state"] == "not_seen"]
    if gone:
        names = _names([r["platform"] for r in gone])
        return _stage("unmet", f"Not yet seen on {names}.", url, gap=f"not yet seen on {names}")
    cannot = [r for r in rows if r["state"] == "cannot"]
    said = "".join(f" {r['name']} could not be seen: {r['detail']}" for r in cannot)
    return _stage("met", f"Seen on {len(rows) - len(cannot)} of {len(rows)} platforms.{said}", url)


def test_build(version: str, stores: list[str], uploads: dict | None, live: list[dict],
               pulse_stores: list[dict]) -> dict:
    """Evidence that the build exists in a test track of every store the app is in. A version
    a store already serves or reviews was necessarily built."""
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
        elif uploads is None or uploads.get(fam) is None:
            unknown.append(TEST_PLACES[fam])
        else:
            missing.append(TEST_PLACES[fam])
    if missing:
        return _stage("unmet", f"No {version} build in {_join(missing, 'or')}.", gap="no test build yet")
    if unknown:
        return _stage("unknown", f"The uploads to {_join(unknown)} could not be read.", gap="test build not read")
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
        if served and all(v == version for v in served):
            have.append(FAMILY_NAMES[fam])
        elif not read.get(fam):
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
        return _stage("unmet", f"{version} is not yet in {_join(missing)}.{word}", url,
                      gap=f"not yet in {_join(missing)}")
    if unknown:
        said = f"{_join(unknown)} could not be read."
        return _stage("unknown", f"{said[0].upper()}{said[1:]}{word}", url, gap=f"{_join(unknown)} not read")
    return _stage("met", f"{version} is in {_join(have)}.{unread}{word}", url)


def announced(version: str, promotion: dict | None, url: str | None) -> dict:
    """The owner's dated row in PROMOTION.md, or their "not announced, on purpose"."""
    if promotion is None:
        return _stage("unknown", "There is no PROMOTION.md to read.", gap="announcement not read")
    if version in promotion.get("declined", []):
        return _stage("met", f"{version} is not announced, on purpose.", url)
    if version in promotion.get("dated", []):
        return _stage("met", f"{version} has a dated row in the Announced table.", url)
    return _stage("unmet", f"{version} has no dated Announced row and no on-purpose line.", url,
                  gap="not yet announced")


# -------------------------------------------------------------- the version

def compute(version: str, stages: dict) -> dict:
    """`stage` is the last stage reached in order, `next` the first with no evidence."""
    rows = [{"key": k, "name": n, **stages[k]} for k, n in STAGES]
    gap = next((i for i, r in enumerate(rows) if r["state"] != "met"), None)
    reached = rows[-1] if gap is None else (rows[gap - 1] if gap else None)
    if gap is None:
        line = f"{version}: {'not announced, on purpose' if 'on purpose' in rows[-1]['detail'] else 'announced'}."
    else:
        said = rows[gap]["gap"]
        if reached:
            word = {"seen": "seen", "test_build": "in testing", "store": "in the store"}.get(
                reached["key"], reached["name"].lower())
            line = f"{version}: {word}; {said}."
        else:
            line = f"{version}: {said}."
        if gap < 4 and rows[4]["state"] == "met":
            line += " The store already serves it."
        # The owner's word opens the store, and only the owner announces.
        if rows[gap]["state"] == "unmet" and rows[gap]["mark"] == "agent" and rows[gap]["key"] in ("store", "announced"):
            rows[gap]["mark"] = "you"
    for r in rows:
        del r["gap"]
    return {"version": version, "stage": reached["key"] if reached else None,
            "next": None if gap is None else rows[gap]["key"], "line": line, "stages": rows}


def read_app(entry: dict, app: dict, files: dict, versions_text: str | None, uploads: dict | None,
             head: str, changed, exists) -> dict | None:
    """One app's path from what the collector already holds, or None when it has no version number.

    `files` maps the state files and DECISIONS.md to their text on the branch; `uploads` maps a
    store family to its successful upload runs ({sha, version, url}), or None when unread.
    """
    version = number((app.get("version") or {}).get("version"))
    if not version or not entry.get("version_file"):
        return None
    repo_url = f"https://github.com/{entry['repository']}"
    blob = f"{repo_url}/blob/{head}"
    platforms = device_platforms(entry.get("platforms"))
    stores = families(entry.get("stores"))
    doc, problems = read_versions(versions_text)
    pulse = app.get("pulse_data") or {}
    pulse_stores = pulse.get("stores") or []
    listing = (app.get("surfaces") or {}).get("store") or {}
    live = app.get("live_versions") or []
    read = {"apple": bool(pulse_stores) or listing.get("status") in ("ok", "not_listed"),
            "play": any(s.get("store") == "Google Play" for s in pulse_stores)}
    targets = [r["sha"] for rows in (uploads or {}).values() for r in rows or []
               if r.get("version") == version] + [head]
    on = seen_platforms(doc, version, platforms, targets, changed, exists)
    versions_url = f"{blob}/VERSIONS.json" if versions_text is not None else None
    shipped = next((r for r in doc["ship"] if r["version"] == version), None)
    stages = {
        "idea": idea(version, files, lambda name, line: f"{blob}/{name}#L{line}"),
        "built": built(version, entry["version_file"], app.get("workflows"), repo_url),
        "seen": seen(on, versions_url),
        "test_build": test_build(version, stores, uploads, live, pulse_stores),
        "store": store(version, stores, platforms, live, pulse_stores, read, shipped,
                       listing.get("track_url") or app.get("pulse")),
        "announced": announced(version, app.get("promotion"),
                               f"{blob}/PROMOTION.md" if app.get("promotion") is not None else None),
    }
    return {**compute(version, stages), "platforms": on, "problems": problems}
