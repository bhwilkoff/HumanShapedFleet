#!/usr/bin/env python3
"""Collect the facts hsFleet shows, for every app in fleet.json.

Reads public GitHub only. Writes data/fleet.json. Changes no other repository.
Each source is isolated: one that fails leaves a line in `errors` and never
blanks the rest. Standard library only.

  python3 tools/collect.py                 # collect and write data/fleet.json
  python3 tools/collect.py --dry-run       # collect, print a summary, write nothing
  python3 tools/collect.py --only archive-watch,ear-drama
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tiers  # noqa: E402
MANIFEST = ROOT / "fleet.json"
OUT = ROOT / "data" / "fleet.json"
API = "https://api.github.com"
LIST_CAP = 400


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def iso(t: dt.datetime) -> str:
    return t.isoformat().replace("+00:00", "Z")


# ---------------------------------------------------------------- GitHub API

class GitHub:
    def __init__(self, token: str | None):
        self.token = token
        self.calls = 0

    def get(self, path: str, params: dict | None = None, allow_404: bool = False):
        url = path if path.startswith("http") else API + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "hsFleet-collector",
            "X-GitHub-Api-Version": "2022-11-28",
            **({"Authorization": f"Bearer {self.token}"} if self.token else {}),
        })
        self.calls += 1
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404 and allow_404:
                return None
            raise RuntimeError(f"GitHub answered {e.code} for {path}") from None
        except urllib.error.URLError as e:
            raise RuntimeError(f"could not reach GitHub for {path}: {e.reason}") from None


def count_commits(gh: GitHub, repo: str, branch: str, since: dt.datetime) -> tuple[int, bool]:
    total = 0
    for page in range(1, 6):
        rows = gh.get(f"/repos/{repo}/commits",
                      {"sha": branch, "since": iso(since), "per_page": 100, "page": page})
        total += len(rows)
        if len(rows) < 100:
            return total, False
    return total, True


# ------------------------------------------------------------------- sources

def src_github(gh: GitHub, entry: dict, t: dt.datetime) -> dict:
    repo, branch = entry["repository"], entry["branch"]
    info = gh.get(f"/repos/{repo}")
    last = gh.get(f"/repos/{repo}/commits", {"sha": branch, "per_page": 1})
    out = {
        "private": bool(info.get("private")),
        "last_commit": None,
    }
    if last:
        c = last[0]
        out["last_commit"] = {
            "sha": c["sha"][:7],
            "date": c["commit"]["committer"]["date"],
            "subject": c["commit"]["message"].splitlines()[0][:120],
            "url": c["html_url"],
        }
    out["commits_7d"], out["commits_7d_capped"] = count_commits(gh, repo, branch, t - dt.timedelta(days=7))
    out["commits_30d"], out["commits_30d_capped"] = count_commits(gh, repo, branch, t - dt.timedelta(days=30))
    prs = gh.get(f"/repos/{repo}/pulls", {"state": "open", "per_page": 100})
    out["open_prs"] = len(prs)
    out["open_issues"] = max(0, info.get("open_issues_count", 0) - len(prs))
    return out


def src_pulls(gh: GitHub, repo: str, is_template: bool, t: dt.datetime) -> list[dict]:
    """Every open pull request in one repository, with its tier from the files it changes."""
    rows = gh.get(f"/repos/{repo}/pulls", {"state": "open", "per_page": 100})
    out = []
    for pr in rows:
        n = pr["number"]
        files = gh.get(f"/repos/{repo}/pulls/{n}/files", {"per_page": 100})
        truncated = len(files) >= 100
        comments = gh.get(f"/repos/{repo}/issues/{n}/comments", {"per_page": 100})
        sha = pr["head"]["sha"]
        runs = gh.get(f"/repos/{repo}/commits/{sha}/check-runs", {"per_page": 100}).get("check_runs", [])
        statuses = gh.get(f"/repos/{repo}/commits/{sha}/status").get("statuses", [])
        row = tiers.summarize(pr, files, truncated, comments, tiers.checks_state(runs, statuses), is_template, iso(t))
        row["repository"] = repo
        out.append(row)
    return out


def src_release(gh: GitHub, entry: dict) -> dict:
    repo = entry["repository"]
    rel = gh.get(f"/repos/{repo}/releases/latest", allow_404=True)
    if rel:
        return {"name": rel.get("name") or rel["tag_name"], "tag": rel["tag_name"],
                "date": rel.get("published_at") or rel.get("created_at"),
                "url": rel["html_url"], "kind": "release"}
    tags = gh.get(f"/repos/{repo}/tags", {"per_page": 1})
    if tags:
        tag = tags[0]
        c = gh.get(f"/repos/{repo}/commits/{tag['commit']['sha']}")
        return {"name": tag["name"], "tag": tag["name"],
                "date": c["commit"]["committer"]["date"],
                "url": f"https://github.com/{repo}/releases/tag/{urllib.parse.quote(tag['name'])}",
                "kind": "tag"}
    return {"none": True}


def src_workflows(gh: GitHub, entry: dict) -> dict:
    repo = entry["repository"]
    wfs = gh.get(f"/repos/{repo}/actions/workflows", {"per_page": 100})
    active = {w["id"]: w for w in wfs.get("workflows", []) if w["state"] == "active"}
    latest: dict[int, dict] = {}
    for page in (1, 2, 3):
        runs = gh.get(f"/repos/{repo}/actions/runs",
                      {"per_page": 100, "page": page, "status": "completed",
                       "branch": entry["branch"]})
        rows = runs.get("workflow_runs", [])
        for r in rows:
            if r["workflow_id"] in active and r["workflow_id"] not in latest:
                latest[r["workflow_id"]] = r
        if len(rows) < 100 or len(latest) == len(active):
            break
    failing, passing, other = [], 0, 0
    for wid, r in latest.items():
        concl = r.get("conclusion")
        if concl in ("failure", "timed_out", "startup_failure"):
            failing.append({"name": active[wid]["name"], "path": active[wid]["path"],
                            "date": r["updated_at"], "url": r["html_url"]})
        elif concl == "success":
            passing += 1
        else:
            other += 1
    failing.sort(key=lambda f: f["date"], reverse=True)
    return {"total": len(active), "with_runs": len(latest), "passing": passing,
            "other": other, "failing": failing}


def src_version(gh: GitHub, entry: dict) -> dict | None:
    path = entry.get("version_file")
    if not path:
        return None
    f = gh.get(f"/repos/{entry['repository']}/contents/{urllib.parse.quote(path)}",
               {"ref": entry["branch"]}, allow_404=True)
    if not f:
        return {"missing": path}
    text = base64.b64decode(f["content"]).decode("utf-8", "replace")
    return parse_version(text, path)


def parse_version(text: str, path: str = "") -> dict:
    m = re.search(r"^\s*MARKETING_VERSION\s*=\s*(\S+)", text, re.M)
    b = re.search(r"^\s*CURRENT_PROJECT_VERSION\s*=\s*(\S+)", text, re.M)
    return {"version": m.group(1) if m else None, "build": b.group(1) if b else None, "file": path}


# --------------------------------------------------------------------- drift

def normalized(data: bytes) -> bytes:
    """Text compares by content: line endings and trailing whitespace do not count.
    A file with a NUL byte is binary and compares exactly."""
    if b"\0" in data:
        return data
    lines = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n").split(b"\n")
    text = b"\n".join(line.rstrip() for line in lines).rstrip(b"\n")
    return text + b"\n" if text else b""


def sha(p: Path) -> str:
    return hashlib.sha256(normalized(p.read_bytes())).hexdigest()


def tree_hashes(root: Path, patterns: list[str]) -> dict[str, str]:
    out = {}
    for pat in patterns:
        for p in sorted(root.glob(pat)):
            if p.is_file() and ".git" not in p.relative_to(root).parts:
                out[p.relative_to(root).as_posix()] = sha(p)
    return out


def skill_hashes(root: Path, pattern: str) -> dict[str, str]:
    out = {}
    for rel, h in tree_hashes(root, [pattern]).items():
        parts = rel.split("/")
        out[parts[-2]] = h
    return out


def outside_skill_names(template_root: Path) -> set[str]:
    """Skills other people wrote, as the template records them (OUTSIDE-SKILLS.json)."""
    f = template_root / ".claude/skills/OUTSIDE-SKILLS.json"
    if not f.is_file():
        return set()
    try:
        sources = json.loads(f.read_text()).get("sources", {})
    except ValueError:
        return set()
    return {n for src in sources.values() for n in src.get("skills", {})}


def formerly_copied_names(template_root: Path) -> set[str]:
    """Names of outside skills the template once copied and no longer does."""
    f = template_root / ".claude/skills/OUTSIDE-SKILLS.json"
    if not f.is_file():
        return set()
    try:
        sources = json.loads(f.read_text()).get("sources", {})
    except ValueError:
        return set()
    return {n for src in sources.values() for n in src.get("formerly_copied", [])}


def skill_description(path: Path) -> str:
    """The description line of a skill's front matter, unquoted and shortened."""
    try:
        text = path.read_text(errors="replace")
    except OSError:
        return ""
    m = re.match(r"---\s*\n(.*?)\n---", text, re.S)
    if not m:
        return ""
    d = re.search(r"^description:\s*(.*?)(?=^\S|\Z)", m.group(1), re.S | re.M)
    if not d:
        return ""
    desc = " ".join(d.group(1).split()).strip("\"'")
    return desc if len(desc) <= 280 else desc[:277].rstrip() + "..."


class SkillGit:
    """What a repository's own history says about one skill: when its last commit
    touched it, and every version of its SKILL.md it has ever held. Unknown, never
    guessed, when the clone has no full history."""

    def __init__(self, root: Path):
        self.root = root
        self.ok = self._git("rev-parse", "--is-shallow-repository") == "false"

    def _git(self, *args: str) -> str | None:
        r = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True, timeout=120)
        return r.stdout.strip() if r.returncode == 0 else None

    def date(self, name: str) -> dt.datetime | None:
        if not self.ok:
            return None
        out = self._git("log", "-1", "--format=%cI", "--", f".claude/skills/{name}/")
        try:
            return dt.datetime.fromisoformat(out) if out else None
        except ValueError:
            return None

    def current(self, name: str) -> str | None:
        return self._git("rev-parse", f"HEAD:.claude/skills/{name}/SKILL.md") if self.ok else None

    def versions(self, name: str) -> set[str]:
        out = self._git("log", "--format=", "--raw", "--no-abbrev", "--",
                        f".claude/skills/{name}/SKILL.md") if self.ok else None
        return {line.split()[3] for line in (out or "").splitlines() if line.startswith(":")}


DIRECTIONS = ("newer_in_app", "newer_in_template", "changed_in_both", "unknown")


def skill_direction(name: str, template: SkillGit | None, app: SkillGit | None) -> tuple[str, str, dict]:
    """Which side moved on, for one skill that differs. Content history decides first:
    an app copy that equals an older template version is only stale, and a template
    copy that equals an older app version means the app moved on. When neither
    contains the other, the date of the last commit that touched it on each side
    decides; a template that is later than an app that also changed is 'changed in both'."""
    if not template or not app or not template.ok or not app.ok:
        return "unknown", "history was not available for one side", {}
    td, ad = template.date(name), app.date(name)
    dates = {"template_date": td.date().isoformat() if td else None,
             "app_date": ad.date().isoformat() if ad else None}
    tc, ac = template.current(name), app.current(name)
    if not (tc and ac and td and ad):
        return "unknown", "a date or version could not be read", dates
    if ac in template.versions(name):
        return "newer_in_template", "the app's copy is an older version of the template's", dates
    if tc in app.versions(name):
        return "newer_in_app", "the template's copy is an older version of the app's", dates
    if ad > td:
        return "newer_in_app", "the app's last commit on it is later than the template's", dates
    return "changed_in_both", "each side changed it after they parted", dates


def compare_maps(template: dict[str, str], app: dict[str, str]) -> dict:
    same = sorted(k for k in template if k in app and template[k] == app[k])
    differs = sorted(k for k in template if k in app and template[k] != app[k])
    missing = sorted(k for k in template if k not in app)
    only = sorted(k for k in app if k not in template)
    return {"same": len(same), "differs": differs, "missing": missing, "only_in_app": only}


def compare_trees(template_root: Path, app_root: Path, kind: str = "app",
                  not_ours: set[str] | None = None, history: bool = False) -> dict:
    skill_glob = ".claude/skills/*/SKILL.md" if kind == "app" else "plugins/*/skills/*/SKILL.md"
    t_all = skill_hashes(template_root, ".claude/skills/*/SKILL.md")
    a_sk = skill_hashes(app_root, skill_glob)
    outside_names = outside_skill_names(template_root)
    t_sk = {k: v for k, v in t_all.items() if k not in outside_names}
    t_out = {k: v for k, v in t_all.items() if k in outside_names}
    skills = compare_maps(t_sk, a_sk)
    not_ours = not_ours or set()
    gone = formerly_copied_names(template_root)
    skills["only_in_app"] = sorted(k for k in a_sk if k not in t_all and k not in not_ours and k not in gone)
    skills["not_ours"] = sorted(k for k in a_sk if k in not_ours and k not in t_all)
    if kind == "app":
        skills["upstream"] = upstream(template_root, app_root, skills, skill_glob, history)
    skills["template_total"] = len(t_sk)
    skills["app_total"] = len(a_sk)
    out = compare_maps(t_out, a_sk)
    skills["outside"] = {"total": len(t_out), "same": out["same"],
                         "differs": out["differs"], "missing": out["missing"]}

    shared = {}
    for label, pats in (("tools", ["tools/**/*"]), ("docs", ["docs/**/*"]),
                        ("workflows", [".github/workflows/*"])):
        t = tree_hashes(template_root, pats)
        a = tree_hashes(app_root, pats)
        both = [k for k in t if k in a]
        differ = sorted(k for k in both if t[k] != a[k])
        shared[label] = {"in_both": len(both), "same": len(both) - len(differ),
                         "differs": differ[:LIST_CAP], "differs_count": len(differ),
                         "template_total": len(t), "app_total": len(a)}

    agents = (app_root / "AGENTS.md").is_file()
    claude = app_root / "CLAUDE.md"
    claude_md = claude.is_file()
    imports = claude_md and "@AGENTS.md" in claude.read_text(errors="replace")
    return {"skills": skills, "agents_md": agents, "claude_md": claude_md,
            "claude_imports_agents": bool(imports), "shared": shared,
            "measure": measure(skills, kind)}


def upstream(template_root: Path, app_root: Path, skills: dict, skill_glob: str, history: bool) -> dict:
    """Skills the template could gain from this app: those only here, with their
    description line, and each differing skill sorted by which side is newer."""
    tg = SkillGit(template_root) if history else None
    ag = SkillGit(app_root) if history else None
    rows: dict[str, list] = {d: [] for d in DIRECTIONS}
    for name in skills["differs"]:
        direction, basis, dates = skill_direction(name, tg, ag)
        rows[direction].append({"name": name, "basis": basis, **dates})
    only = []
    for name in skills["only_in_app"]:
        d = ag.date(name) if ag else None
        only.append({"name": name, "description": skill_description(app_root / skill_glob.replace("*/SKILL.md", f"{name}/SKILL.md", 1)),
                     "date": d.date().isoformat() if d else None})
    return {**rows, "only_in_app": only, "history": bool(history and tg and ag and tg.ok and ag.ok)}


def measure(skills: dict, kind: str = "app") -> str:
    total = skills["template_total"]
    cur = skills["same"]
    out = skills.get("outside") or {"total": 0}
    if kind == "plugin":
        if out["total"]:
            own = f"holds all {total} of the owner's skills" if not skills["missing"] else \
                f"holds {total - len(skills['missing'])} of the owner's {total} skills, {len(skills['missing'])} not packaged"
            s = f"{own}, {cur} matching the template and {len(skills['differs'])} differing"
            return s + f"; the {out['total']} others in the template are outside authors' skills kept as reviewed copies"
        s = f"{cur} of {skills['app_total']} packaged skills match the template, {len(skills['differs'])} differ"
        return s + f", {len(skills['missing'])} template skills not packaged"
    if not out["total"]:
        s = f"{cur} of {total} skills current, {len(skills['differs'])} differ, {len(skills['missing'])} missing"
    else:
        s = f"{cur} of {total} of the owner's skills current, {len(skills['differs'])} differ, {len(skills['missing'])} missing"
        s += f"; {out['same']} of {out['total']} outside skills current, {len(out['differs'])} differ, {len(out['missing'])} missing"
    if skills["only_in_app"]:
        s += f", {len(skills['only_in_app'])} only here"
    return s


def shallow_clone(repo: str, branch: str, dest: Path) -> None:
    r = subprocess.run(
        ["git", "clone", "--quiet", "--depth", "1", "--branch", branch,
         f"https://github.com/{repo}.git", str(dest)],
        capture_output=True, text=True, timeout=300,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if r.returncode != 0:
        raise RuntimeError(f"could not clone {repo}@{branch}: {r.stderr.strip().splitlines()[-1] if r.stderr.strip() else r.returncode}")


def history_clone(repo: str, branch: str, dest: Path) -> bool:
    """A clone with every commit and tree but no old file contents, enough to ask which
    commit last touched a skill and which versions it has held. Falls back to a shallow
    clone, with no history, when the host refuses a partial one."""
    r = subprocess.run(
        ["git", "clone", "--quiet", "--filter=blob:none", "--branch", branch,
         f"https://github.com/{repo}.git", str(dest)],
        capture_output=True, text=True, timeout=600,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if r.returncode == 0:
        return True
    shutil.rmtree(dest, ignore_errors=True)
    shallow_clone(repo, branch, dest)
    return False


# ---------------------------------------------------------------------- main

def isolated(errors: list, app_id: str, source: str, fn):
    try:
        return fn()
    except Exception as e:  # one source never blanks the page
        errors.append({"source": source, "app": app_id, "message": str(e)[:300]})
        return None


def collect(manifest: dict, gh: GitHub, only: set[str] | None = None, with_drift: bool = True) -> dict:
    t = now()
    entries = [e for e in manifest["apps"] if not only or e["id"] in only]
    errors: list[dict] = []
    work = Path(tempfile.mkdtemp(prefix="hsfleet-"))
    apps = []
    pulls: list[dict] = []
    seen_repos: set[str] = set()
    template_history: list[bool] = []
    try:
        template_dir = None
        if with_drift:
            tdir = work / "template"
            ok = isolated(errors, "template", "drift", lambda: (
                template_history.append(history_clone(manifest["template"], "main", tdir)), True)[1])
            template_dir = tdir if ok else None
        for e in entries:
            a = {k: e[k] for k in ("id", "name", "kind", "repository", "branch", "platforms",
                                   "site", "pulse", "stores", "platforms_basis", "active") if k in e}
            a["repository_url"] = f"https://github.com/{e['repository']}"
            a["github"] = isolated(errors, e["id"], "github", lambda: src_github(gh, e, t))
            if e["repository"] not in seen_repos:
                seen_repos.add(e["repository"])
                got = isolated(errors, e["id"], "pull requests", lambda: src_pulls(
                    gh, e["repository"], e["repository"] == manifest["template"], t))
                for row in got or []:
                    row["app"] = e["id"]
                    row["app_name"] = e["name"]
                    pulls.append(row)
            a["release"] = isolated(errors, e["id"], "release", lambda: src_release(gh, e))
            a["workflows"] = isolated(errors, e["id"], "workflows", lambda: src_workflows(gh, e))
            a["version"] = isolated(errors, e["id"], "version", lambda: src_version(gh, e))
            a["drift"] = None
            if with_drift and e.get("drift", True) is not False and template_dir:
                def do_drift(e=e):
                    d = work / e["id"]
                    kind = "plugin" if e.get("drift") == "plugin" else "app"
                    full = history_clone(e["repository"], e["branch"], d) if kind == "app" else \
                        (shallow_clone(e["repository"], e["branch"], d), False)[1]
                    return compare_trees(template_dir, d, kind, set(e.get("skills_not_ours", [])),
                                         bool(full and template_history and template_history[0]))
                a["drift"] = isolated(errors, e["id"], "drift", do_drift)
            apps.append(a)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return {"collected_at": iso(t), "template": manifest["template"],
            "api_calls": gh.calls, "errors": errors, "apps": apps,
            "pull_requests": pulls}


def token() -> str | None:
    return os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only")
    ap.add_argument("--no-drift", action="store_true")
    args = ap.parse_args()
    manifest = json.loads(MANIFEST.read_text())
    only = set(args.only.split(",")) if args.only else None
    data = collect(manifest, GitHub(token()), only, not args.no_drift)
    for a in data["apps"]:
        d = a["drift"]["measure"] if a.get("drift") else "no drift measure"
        lc = (a.get("github") or {}).get("last_commit") or {}
        print(f"{a['name']}: last commit {lc.get('date', 'unknown')}; {d}")
    for e in data["errors"]:
        print(f"error: {e['app']} {e['source']}: {e['message']}", file=sys.stderr)
    readable = sum(1 for a in data["apps"] if a.get("github"))
    if not args.dry_run:
        OUT.parent.mkdir(exist_ok=True)
        if readable == 0:
            print("nothing could be collected; data/fleet.json left as it was", file=sys.stderr)
            return 1
        OUT.write_text(json.dumps(data, indent=1, sort_keys=False) + "\n")
        print(f"wrote {OUT.relative_to(ROOT)}: {len(data['apps'])} apps, {len(data['errors'])} errors, {data['api_calls']} API calls")
    return 0


if __name__ == "__main__":
    sys.exit(main())
