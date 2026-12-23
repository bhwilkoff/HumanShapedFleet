#!/usr/bin/env python3
"""Keep each app's shared files current with the template, one pull request per app.

The template's manifest (tools/template_sync.json on its main branch) names the
`synced` class. For every app made from the template, this tool finds the synced
files whose content differs from the template's main, prepares the branch
`fleet/template-sync` with those files and a `.template-version` stamp, and opens
or updates ONE pull request titled "Template sync". `--merge-ready` then squash-merges each
such pull request that is automatic, passed all its checks, and is not held.

It writes nothing outside the synced class, skips a path the app keeps on purpose
(`accepted` in fleet.json), and leaves alone a file the app has edited: an app copy
that is not any past version of the template's own file is the app's own work.

  python3 tools/sync_apps.py --dry-run                 # the plan for every app, writes nothing
  python3 tools/sync_apps.py --dry-run --json          # the same plan as JSON
  python3 tools/sync_apps.py --only first-app,second-app # really open or update the pull requests
  python3 tools/sync_apps.py --merge-ready             # merge the sync pull requests whose checks all passed

Pushing to another repository needs the person's own `gh` sign-in. The scheduled
workflow here cannot, and holds no credential that could: it only computes this
plan (tools/collect.py imports `plan_app`) and publishes it in data/fleet.json.
Standard library, git, and `gh api` only: every GitHub call is REST (tools/ghrest.py), because
cloud sessions block GraphQL.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tiers  # noqa: E402
import ghrest  # noqa: E402

ROOT = Path(os.environ.get("FLEET_ROOT") or Path(__file__).resolve().parent.parent).resolve()   # the data
FLEET = ROOT / "fleet.json"
STAMP = ".template-version"
BRANCH = "fleet/template-sync"
TITLE = "Template sync"
MANIFEST_PATH = "tools/template_sync.json"
TRAILER = "Fleet-Template-Sync"
CLASSES = ("synced", "seeded", "never")
CO_AUTHOR = "Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>"
# The fleet owner's own words for the sync commit, and the session to link: fleet.json
# "sync_commit" {"note", "session"}, both optional. main() fills this in.
COMMIT_EXTRA: dict = {}


# ------------------------------------------------------------- the manifest
# A second copy of tools/template_sync.py in the template. Both check the
# manifest's `examples`, so they cannot drift (tests/test_sync_apps.py).

@lru_cache(maxsize=None)
def glob_regex(pattern: str) -> re.Pattern:
    out, i = [], 0
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**", i):
            out.append(".*")
            i += 2
            continue
        out.append("[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c))
        i += 1
    return re.compile("^" + "".join(out) + "$")


def entry_matches(entry: dict, path: str) -> bool:
    return any(glob_regex(p).match(path) for p in entry["patterns"]) and \
        not any(glob_regex(p).match(path) for p in entry.get("exclude", []))


def matches(manifest: dict, path: str) -> list[tuple[str, int]]:
    return [(c, i) for c in CLASSES for i, e in enumerate(manifest["classes"][c]) if entry_matches(e, path)]


def classify(manifest: dict, path: str) -> str:
    found = {c for c, _ in matches(manifest, path)}
    if len(found) > 1:
        raise ValueError(f"{path} is in more than one class: {sorted(found)}")
    return next(iter(found), "never")


def adds_missing(manifest: dict, path: str) -> bool:
    return any(manifest["classes"]["synced"][i].get("add_missing", False) for c, i in matches(manifest, path) if c == "synced")


def why_for(manifest: dict, path: str) -> str:
    for c, i in matches(manifest, path):
        if c == "synced":
            return manifest["classes"]["synced"][i]["why"]
    return ""


def is_shared(manifest: dict, path: str) -> bool:
    """The merge policy's shared list: a path outside it would take the pull request
    out of the automatic tier, so it is never written."""
    s = manifest["shared"]
    low = "/" + path.lower()
    if not path or ".." in path.split("/") or path.startswith("/") or any(m in low for m in s["owner_marks"]):
        return False
    return path in s["files"] or path.startswith(tuple(s["folders"]))


# ---------------------------------------------------------------- git helpers

def git(root: Path, *args: str, check: bool = True, input: bytes | None = None) -> str:
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, input=input,
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:3])} failed: {r.stderr.decode(errors='replace').strip()[-300:]}")
    return r.stdout.decode(errors="replace")


def normalized(data: bytes) -> bytes:
    """Line endings and trailing whitespace do not count; a file with a NUL byte compares exactly."""
    if b"\0" in data:
        return data
    lines = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n").split(b"\n")
    text = b"\n".join(line.rstrip() for line in lines).rstrip(b"\n")
    return text + b"\n" if text else b""


def blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def clone(source: str, dest: Path, branch: str, partial: bool = True) -> Path:
    """`source` is a repository like owner/name, a URL, or a local path (the tests)."""
    url = source if (os.path.exists(source) or "://" in source) else f"https://github.com/{source}.git"
    cmd = ["git", "clone", "--quiet", *(["--filter=blob:none"] if partial and "://" in url else []), "--branch", branch, url, str(dest)]
    r = subprocess.run(cmd, capture_output=True, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"could not clone {source}@{branch}: {r.stderr.decode(errors='replace').strip()[-200:]}")
    return dest


class Template:
    """A clone of the template's main with its manifest and per-file history."""

    def __init__(self, root: Path):
        self.root = root
        self.manifest = json.loads((root / MANIFEST_PATH).read_text())
        self.commit = git(root, "rev-parse", "HEAD").strip()
        self.modes = {}
        for line in git(root, "ls-files", "-s").splitlines():
            meta, _, path = line.partition("\t")
            self.modes[path] = meta.split()[0]
        self._versions: dict[str, dict[str, str]] = {}

    def synced_paths(self) -> list[str]:
        """Paths only the synced class names. A path two classes name is left out: when
        the manifest contradicts itself, nothing is written."""
        out = []
        for p in self.modes:
            try:
                if classify(self.manifest, p) == "synced":
                    out.append(p)
            except ValueError:
                pass
        return sorted(out)

    def versions(self, path: str) -> dict[str, str]:
        """Every blob the template has held at this path, with the date it arrived."""
        if path not in self._versions:
            out = git(self.root, "log", "--no-renames", "--raw", "--no-abbrev", "--format=C %H %cs", "--", path, check=False)
            found, date = {}, ""
            for line in out.splitlines():
                if line.startswith("C "):
                    date = line.split()[2]
                elif line.startswith(":"):
                    meta = line.split("\t")[0].split()
                    new = meta[3]
                    if set(new) != {"0"}:
                        found.setdefault(new, date)
            self._versions[path] = found
        return self._versions[path]

    def latest(self, path: str) -> tuple[str, str]:
        out = git(self.root, "log", "-1", "--format=%cs%x09%s", "--", path, check=False).strip()
        date, _, subject = out.partition("\t")
        return date, subject

    def read(self, path: str) -> bytes:
        return (self.root / path).read_bytes()


def path_accepted(accepted: list[dict], app_id: str, path: str) -> bool:
    for a in accepted:
        if a.get("app") == app_id and a.get("rule") == "files-behind" and any(glob_regex(i).match(path) for i in a.get("items") or []):
            return True
    return False


def read_stamp(app_root: Path) -> dict | None:
    p = app_root / STAMP
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text())
        return data if isinstance(data, dict) else None
    except ValueError:
        return None


def clip(text: str, n: int = 90) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "..."


def plan_app(template: Template, app_root: Path, app_id: str, accepted: list[dict] | None = None, cap: int | None = None,
             add_new_files: bool = True, also_add: tuple | list = ()) -> dict:
    """What the sync would write into one app. Pure reading: nothing is changed.

    files: synced paths to write, each `behind` (the app holds an older template
    version) or `new` (the app lacks it and the manifest adds it). edited: synced
    paths the app changed itself, left alone. accepted: synced paths the owner keeps
    on purpose. Anything outside the synced class never appears. With `add_new_files`
    false (an app that was not made from the template) a file the app lacks is never added,
    except the paths named in `also_add`."""
    m = template.manifest
    accepted = accepted or []
    files, edited, kept = [], [], []
    for path in template.synced_paths():
        if not is_shared(m, path):
            continue
        target = app_root / path
        data = template.read(path)
        if not target.is_file():
            if (add_new_files or path in also_add) and adds_missing(m, path):
                if path_accepted(accepted, app_id, path):
                    kept.append(path)
                    continue
                first = min(template.versions(path).values() or [""])
                files.append({"path": path, "status": "new", "date": first,
                              "reason": f"the template has had it since {first} and this app does not have it yet"})
            continue
        app_data = target.read_bytes()
        if normalized(app_data) == normalized(data):
            continue
        if path_accepted(accepted, app_id, path):
            kept.append(path)
            continue
        held = template.versions(path).get(blob_id(app_data))
        if held is None:
            edited.append(path)
            continue
        date, subject = template.latest(path)
        files.append({"path": path, "status": "behind", "date": date, "held": held,
                      "reason": f"the app holds the template's version of {held}; the template changed it on {date}: {clip(subject, 70)}"})
    stamp = read_stamp(app_root)
    out = {"app": app_id, "updates_only": not add_new_files, "stamp": stamp, "template_commit": template.commit,
           "behind_count": len(files), "edited_count": len(edited), "accepted_count": len(kept),
           "current": not files, "files": files, "edited": edited, "accepted": kept}
    if cap is not None:
        out["files"], out["edited"], out["accepted"] = files[:cap], edited[:cap], kept[:cap]
    return out


# -------------------------------------------------------------- applying one

def stamp_text(template: Template, count: int, today: str) -> str:
    return json.dumps({"template": TEMPLATE_REPO[0], "commit": template.commit, "date": today, "synced": count}, indent=1) + "\n"


TEMPLATE_REPO = [""]          # fleet.json "template"; main() fills it in


def compare_link(template_repo: str, old: str | None, new: str) -> str:
    base = f"https://github.com/{template_repo}"
    return f"{base}/compare/{old}...{new}" if old else f"{base}/commit/{new}"


def pr_body(template_repo: str, plan: dict, old_commit: str | None, rebuilt: bool = False) -> str:
    lines = [f"The template's shared files that this app is behind on, as of template commit "
             f"[{plan['template_commit'][:9]}]({compare_link(template_repo, old_commit, plan['template_commit'])})"
             + (f" (previous sync {old_commit[:9]})." if old_commit else ".")]
    lines += ["", f"{len(plan['files'])} file{'s' if len(plan['files']) != 1 else ''}:", ""]
    for f in plan["files"]:
        lines.append(f"- `{f['path']}`: {f['reason']}")
    if rebuilt:
        lines += ["", "`press/index.html` is rebuilt from these by the app's own `tools/press_page.py`."]
    if plan["edited"]:
        lines += ["", f"Left alone because the app changed them: {', '.join('`' + p + '`' for p in plan['edited'][:20])}"
                  + (f" and {len(plan['edited']) - 20} more." if len(plan["edited"]) > 20 else ".")]
    session = COMMIT_EXTRA.get("session")
    lines += ["", "Only files the template manifest calls synced are written, and each is a shared file under MERGE-POLICY, "
              "so the fleet merges this pull request once every check has passed. To keep a file different on purpose, list its path "
              "in `accepted` in the fleet's fleet.json. Opened by the fleet's `tools/sync_apps.py`.", "",
              "🤖 Generated with [Claude Code](https://claude.com/claude-code)"]
    lines += ["", session] if session else []
    return "\n".join(lines)


def run(cmd: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if check and r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd[:4])} failed: {(r.stderr or r.stdout).strip()[-300:]}")
    return r


def ours(work: Path, base: str, branch_ref: str) -> bool:
    """True when every commit on the remote branch beyond the base carries our trailer."""
    out = git(work, "log", "--format=%H%x1f%B%x1e", f"{base}..{branch_ref}")
    commits = [c for c in out.split("\x1e") if c.strip()]
    return all(f"{TRAILER}:" in c for c in commits)


def rebuild_press(work: Path, written: list[str]) -> tuple[bool, str]:
    """Rebuild the app's press page with its own script when the sync wrote a file the page
    is built from. Returns whether the page changed, and what the script said if it failed."""
    page = "press/index.html"
    if not any(p in written for p in tiers.BUILT_FILES[page]):
        return False, ""
    if not ((work / "press/_press.json").is_file() and (work / "tools/press_page.py").is_file()):
        return False, ""
    r = subprocess.run([sys.executable, "tools/press_page.py"], cwd=work, capture_output=True, text=True, timeout=300)
    problem = "" if r.returncode == 0 else clip(r.stderr or r.stdout or f"exit {r.returncode}", 300)
    if not git(work, "status", "--porcelain", "--", page).strip():
        return False, problem
    git(work, "add", "--", page)
    return True, problem


def apply_plan(template: Template, plan: dict, repo: str, branch: str, work: Path, today: str,
               push: bool = True, gh: str | None = "gh") -> dict:
    """Write the plan into a clone of the app and push the branch. Returns what happened."""
    old = (plan.get("stamp") or {}).get("commit")
    remote = git(work, "ls-remote", "--heads", "origin", BRANCH).strip()
    lease = None
    if remote:
        git(work, "fetch", "--quiet", "origin", BRANCH)
        if not ours(work, f"origin/{branch}", f"origin/{BRANCH}"):
            return {"action": "skipped", "why": f"{BRANCH} has commits that are not the fleet's; left alone"}
        lease = remote.split()[0]
    git(work, "checkout", "--quiet", "-B", BRANCH, f"origin/{branch}")
    for f in plan["files"]:
        dest = work / f["path"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(template.read(f["path"]))
        dest.chmod(0o755 if template.modes.get(f["path"]) == "100755" else 0o644)
    (work / STAMP).write_text(stamp_text(template, len(plan["files"]), today))
    written = [f["path"] for f in plan["files"]]
    git(work, "add", "--", STAMP, *written)
    rebuilt, press_problem = rebuild_press(work, written)
    if not git(work, "status", "--porcelain").strip():
        return {"action": "nothing", "why": "the branch already matches"}
    msg = (f"{TITLE}: {len(plan['files'])} shared file{'s' if len(plan['files']) != 1 else ''} from the template\n\n"
           + (f"{COMMIT_EXTRA['note']}\n\n" if COMMIT_EXTRA.get("note") else "")
           + f"Template commit {template.commit}.\n\n{TRAILER}: {template.commit}\n{CO_AUTHOR}\n"
           + (f"Claude-Session: {COMMIT_EXTRA['session']}\n" if COMMIT_EXTRA.get("session") else ""))
    git(work, "commit", "--quiet", "-m", msg)
    if lease and git(work, "rev-parse", "HEAD^{tree}").strip() == git(work, "rev-parse", f"origin/{BRANCH}^{{tree}}").strip() \
            and git(work, "rev-parse", f"origin/{BRANCH}~1", check=False).strip() == git(work, "rev-parse", f"origin/{branch}").strip():
        return {"action": "nothing", "why": "the branch already holds exactly this"}
    note = {"press_problem": press_problem} if press_problem else {}
    if not push:
        return {"action": "prepared", **note}
    git(work, "push", "--quiet", *([f"--force-with-lease={BRANCH}:{lease}"] if lease else []), "origin", BRANCH)
    result = {"action": "pushed", **note}
    if not gh:
        return result
    body = pr_body(TEMPLATE_REPO[0], plan, old, rebuilt)
    owner = repo.split("/")[0]
    prs = ghrest.api(f"repos/{repo}/pulls?head={owner}:{BRANCH}&state=open&per_page=10", gh=gh) or []
    if prs:
        number = prs[0]["number"]
        ghrest.api(f"repos/{repo}/pulls/{number}", gh=gh, method="PATCH", body={"title": TITLE, "body": body})
        result.update(pr=number, url=prs[0]["html_url"], pr_action="updated")
    else:
        made = ghrest.api(f"repos/{repo}/pulls", gh=gh, method="POST",
                          body={"title": TITLE, "head": BRANCH, "base": branch, "body": body})
        result.update(url=made["html_url"], pr=made["number"], pr_action="opened")
    return result


# ----------------------------------------------------------------- merging

NO_GH = ("gh (the GitHub command line) is not installed or not signed in here, so no sync pull request "
         "was opened or merged; run this where gh is signed in.")


def find_gh() -> str | None:
    """The gh to use, or None. A signed-in gh is a token in the environment or a stored login."""
    exe = shutil.which("gh")
    if not exe:
        return None
    if os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN"):
        return exe
    r = subprocess.run([exe, "api", "rate_limit"], capture_output=True, text=True)
    return exe if r.returncode == 0 else None


def check_rollup(rollup: list[dict]) -> str:
    """passing, failing, pending, or none, from gh's statusCheckRollup."""
    runs, statuses = [], []
    for c in rollup or []:
        if c.get("__typename") == "StatusContext" or ("state" in c and "status" not in c):
            statuses.append({"state": (c.get("state") or "").lower()})
        else:
            runs.append({"status": (c.get("status") or "").lower(), "conclusion": (c.get("conclusion") or "").lower()})
    return tiers.checks_state(runs, statuses)


QUIET_MINUTES = 10
RACE_PAUSE = 4


def minutes_since(iso: str | None, now: dt.datetime | None = None) -> float | None:
    if not iso:
        return None
    try:
        t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None
    return ((now or dt.datetime.now(dt.timezone.utc)) - t).total_seconds() / 60


def merge_verdict(pr: dict, repo_has_checks: bool, now: dt.datetime | None = None) -> tuple[bool, str]:
    """Whether a sync pull request may be merged now, and a plain reason either way.
    `pr` is one entry of `gh pr list --json ...`. Every doubt is a no."""
    if pr.get("isCrossRepository"):
        return False, "it comes from a fork, not the app's own repository"
    if pr.get("isDraft"):
        return False, "it is a draft"
    files = [f.get("path", "") for f in pr.get("files") or []]
    truncated = len(files) >= 100
    tier, why = tiers.tier_for(files, "workflow", False, truncated)
    if tier != tiers.AUTOMATIC:
        return False, f"it is not in the automatic tier: {why}"
    hold = tiers.hold_state([{"author_association": c.get("authorAssociation"), "body": c.get("body")}
                             for c in pr.get("comments") or []])
    if hold["held"]:
        return False, f"it is held: {hold['reason']}"
    state = check_rollup(pr.get("statusCheckRollup") or [])
    if state == "failing":
        return False, "a check failed"
    if state == "pending":
        return False, "a check is still running"
    if state == "none":
        if not repo_has_checks:
            return True, "this repository has no checks, so there is nothing to wait for"
        commits = pr.get("commits") or []
        age = minutes_since(commits[-1].get("committedDate") if commits else None, now)
        if age is not None and age >= QUIET_MINUTES:
            return True, (f"no check started in {QUIET_MINUTES} minutes, so this repository runs none on pull requests, "
                          "and there is nothing to wait for")
        return False, "its checks have not started yet"
    return True, "every check finished and passed"


def failed_checks(rollup: list[dict]) -> list[str]:
    """The names of the checks that failed."""
    return sorted({c.get("name") or "a check with no name" for c in rollup or [] if check_rollup([c]) == "failing"})


def read_pull(repo: str, number: int, gh: str) -> dict:
    """One pull request in the shape merge_verdict reads, from REST calls only."""
    base = f"repos/{repo}/pulls/{number}"
    pr = ghrest.api(base, gh=gh)
    sha = pr["head"]["sha"]
    files = ghrest.api(f"{base}/files?per_page=100", gh=gh) or []
    comments = ghrest.api(f"repos/{repo}/issues/{number}/comments?per_page=100", gh=gh) or []
    runs = (ghrest.api(f"repos/{repo}/commits/{sha}/check-runs?per_page=100", gh=gh) or {}).get("check_runs", [])
    statuses = (ghrest.api(f"repos/{repo}/commits/{sha}/status", gh=gh) or {}).get("statuses", [])
    commits = ghrest.api(f"{base}/commits?per_page=100", gh=gh) or []
    head_repo = (pr["head"].get("repo") or {}).get("full_name")
    return {
        "number": number,
        "url": pr["html_url"],
        "isDraft": bool(pr.get("draft")),
        "isCrossRepository": head_repo != (pr["base"].get("repo") or {}).get("full_name"),
        "files": [{"path": p} for p in tiers.changed_paths(files)],
        "statusCheckRollup": [{"__typename": "CheckRun", "name": r.get("name"), "status": r.get("status"), "conclusion": r.get("conclusion")} for r in runs]
                             + [{"__typename": "StatusContext", "name": s.get("context"), "state": s.get("state")} for s in statuses],
        "comments": [{"authorAssociation": c.get("author_association"), "body": c.get("body")} for c in comments],
        "commits": [{"committedDate": ((c.get("commit") or {}).get("committer") or {}).get("date")} for c in commits],
        "head_ref": pr["head"]["ref"],
    }


def merge_ready(entries: list[dict], gh: str, out=print) -> int:
    """Squash-merge and delete the branch of every open sync pull request that may merge now.
    Any failed read is reported as could not check and the pull request stays open."""
    code = 0
    for e in entries:
        repo = e["repository"]
        owner = repo.split("/")[0]
        try:
            listed = ghrest.api(f"repos/{repo}/pulls?head={owner}:{BRANCH}&state=open&per_page=10", gh=gh) or []
            if not listed:
                out(f"{e['name']}: no sync pull request is open")
                continue
            try:
                wf = ghrest.api(f"repos/{repo}/actions/workflows?per_page=1", gh=gh) or {}
                has_checks = int(wf.get("total_count", 1)) != 0
            except ghrest.GhError:
                has_checks = True
            for item in listed:
                n = item["number"]
                pr = read_pull(repo, n, gh)
                ok, why = merge_verdict(pr, has_checks)
                failed = failed_checks(pr["statusCheckRollup"])
                if failed:
                    also = "" if why == "a check failed" else f", and {why}"
                    out(f"{e['name']} #{n}: FAILED CHECK ({', '.join(failed)}), left open{also}: {pr['url']}")
                    continue
                if not ok:
                    out(f"{e['name']} #{n}: left open, {why}")
                    continue
                merged = False
                for attempt in (1, 2):
                    try:
                        ghrest.api(f"repos/{repo}/pulls/{n}/merge", gh=gh, method="PUT", body={"merge_method": "squash"})
                        merged = True
                        break
                    except ghrest.GhError as err:
                        if attempt == 1 and "modified" in str(err):
                            time.sleep(RACE_PAUSE)  # someone pushed to the base a moment ago; once more is enough
                            continue
                        out(f"{e['name']} #{n}: left open, the merge was refused: {err}")
                        code = 1
                        break
                if not merged:
                    continue
                try:
                    ghrest.api(f"repos/{repo}/git/refs/heads/{pr['head_ref']}", gh=gh, method="DELETE")
                    out(f"{e['name']} #{n}: merged ({why}); branch deleted")
                except ghrest.GhError as err:
                    out(f"{e['name']} #{n}: merged ({why}); the branch stays: {err}")
        except Exception as ex:  # one app never stops the rest
            code = 1
            out(f"{e['name']}: could not check: {ex}")
    return code


# --------------------------------------------------------------------- main

def syncable(entries: list[dict]) -> list[dict]:
    """Apps and tools that take the template's files: not marked drift:false, not marked template_sync:false."""
    return [e for e in entries if e.get("kind") in ("app", "tool") and e.get("drift", True) is not False
            and e.get("template_sync", True) is not False]


def print_plan(entry: dict, plan: dict) -> None:
    stamp = plan["stamp"]
    n = plan["behind_count"]
    head = f"{entry['name']}: " + ("current" if plan["current"] else f"behind by {n} file{'s' if n != 1 else ''}")
    head += "; updates only" if plan.get("updates_only") else ""
    head += f"; stamp {stamp['commit'][:9] + ' ' + stamp.get('date', '') if stamp else 'none'}"
    print(head + f"; {plan['edited_count']} edited by the app and left alone; {plan['accepted_count']} accepted")
    for f in plan["files"]:
        if f["status"] == "behind":
            print(f"  behind {f['path']}  ({f['reason']})")
    groups: dict[str, int] = {}
    for f in plan["files"]:
        if f["status"] == "new":
            groups[f["path"].rsplit("/", 1)[0] + "/"] = groups.get(f["path"].rsplit("/", 1)[0] + "/", 0) + 1
    if groups:
        print("  new    " + ", ".join(f"{k} ({v})" for k, v in sorted(groups.items())))
    if plan["edited"]:
        print("  app-edited, not written: " + ", ".join(plan["edited"][:8]) + (f" and {len(plan['edited']) - 8} more" if len(plan["edited"]) > 8 else ""))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="print the plan; push and open nothing")
    ap.add_argument("--json", action="store_true", help="print the plans as JSON")
    ap.add_argument("--only", help="comma-separated app ids")
    ap.add_argument("--merge-ready", action="store_true",
                    help="squash-merge each open sync pull request that is automatic, passed every check, and is not held")
    ap.add_argument("--fleet", default=str(FLEET))
    args = ap.parse_args(argv)
    fleet = json.loads(Path(args.fleet).read_text())
    TEMPLATE_REPO[0] = fleet["template"]
    COMMIT_EXTRA.update(fleet.get("sync_commit") or {})
    only = set(args.only.split(",")) if args.only else None
    entries = [e for e in syncable(fleet["apps"]) if not only or e["id"] in only]
    gh = None
    if args.merge_ready or not args.dry_run:
        gh = find_gh()
        if not gh:
            print(NO_GH)
            return 0
    if args.merge_ready:
        return merge_ready(entries, gh)
    tmp = Path(tempfile.mkdtemp(prefix="hssync-"))
    code, plans = 0, []
    try:
        template = Template(clone(fleet["template"], tmp / "template", "main"))
        for e in entries:
            try:
                work = clone(e["repository"], tmp / e["id"], e["branch"])
                plan = plan_app(template, work, e["id"], fleet.get("accepted", []),
                                add_new_files=(e.get("sync") or {}).get("add_new_files", True),
                                also_add=(e.get("sync") or {}).get("also_add", []))
                plans.append({"name": e["name"], **plan})
                if not args.json:
                    print_plan(e, plan)
                if args.dry_run or (plan["current"] and plan["stamp"]):
                    continue
                today = dt.date.today().isoformat()
                res = apply_plan(template, plan, e["repository"], e["branch"], work, today, gh=gh)
                print(f"  -> {res['action']}" + (f": {res['why']}" if res.get("why") else "")
                      + (f"; pull request {res['url']} {res['pr_action']}" if res.get("pr") else ""))
                if res.get("press_problem"):
                    print(f"  -> press page: {res['press_problem']}")
            except Exception as ex:  # one app never stops the rest
                code = 1
                print(f"{e['name']}: could not sync: {ex}", file=sys.stderr)
        if args.json:
            print(json.dumps(plans, indent=1))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
