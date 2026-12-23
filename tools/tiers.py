"""Pull request tiers, hold state, and check state for hsFleet.

Pure functions, standard library only. MERGE-POLICY.md says what the tiers
mean; the lists below are the explicit "shared files" list that file names.
collect.py, review_queue.py, and the tests all import this one module so the
rules live in one place.
"""
from __future__ import annotations

import json

AUTOMATIC, CLAUDE, OWNER = "automatic", "claude", "owner"
TIERS = (AUTOMATIC, CLAUDE, OWNER)

# The shared files. A path is shared when it starts with one of these folders
# or is one of these files. Nothing else is: app source, project files, store
# metadata, and anything not listed here fall to the owner.
SHARED_FOLDERS = (
    ".claude/skills/",
    ".agents/skills/",
    "tools/",
    "docs/",
    ".github/workflows/",
)
SHARED_FILES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", ".template-version")

# A page built from shared files, and the files it is built from. A sync that changes a
# source has to rebuild the page with it, or the app's own check fails.
BUILT_FILES = {"press/index.html": ("docs/templates/press/page.html", "tools/press_page.py")}

# Even inside a shared folder, a path that mentions any of these is the
# owner's: credentials, signing, store setup, settings, and the files that
# decide who may merge.
OWNER_ONLY_MARKS = (
    ".env", "secret", "credential", "keychain", "token", "password",
    "entitlements", ".p8", ".p12", ".pem", ".mobileprovision", "fastlane",
    "settings.json", "settings.local", "approvals.yml", "codeowners",
    "/hooks/", "/classifiers/",
)

# What a Claude session may merge after reading it, and the automatic tier never may.
# The template's plugin folder: guards, agents, and commands that run on the owner's machine.
PLUGIN_FOLDER = "fleet-plugin/"
# One settings file is read by key. A diff confined to these keys is Claude's; any other
# key, permissions first of all, is the owner's.
SETTINGS_FILE = ".claude/settings.json"
CLAUDE_SETTINGS_KEYS = ("hooks", "enabledPlugins", "extraKnownMarketplaces")
# An app's own copies of hooks the plugin replaces. Claude's to remove, never to add or edit.
REPLACED_HOOKS = (".claude/hooks/session-start.sh", ".claude/hooks/device-guard.py")

# A real settings file nests about six deep. Past this it is not judged, and so is the owner's.
SETTINGS_DEPTH = 40

BIG_DIFF_LINES = 1500
# Hold and release comments count only from people who can write to the repository.
TRUSTED = ("OWNER", "MEMBER", "COLLABORATOR")
BOT_NAMES = ("github-actions", "dependabot", "renovate")


def is_shared(path: str) -> bool:
    p = path.strip().lstrip("/")
    if not p or ".." in p.split("/"):
        return False
    low = "/" + p.lower()
    if any(m in low for m in OWNER_ONLY_MARKS):
        return False
    return p in SHARED_FILES or p.startswith(SHARED_FOLDERS)


def is_plugin_file(path: str) -> bool:
    """A file of the template's plugin. Its hooks are Claude's to review; every other owner mark still holds."""
    if not path.startswith(PLUGIN_FOLDER) or ".." in path.split("/"):
        return False
    low = "/" + path.lower()
    return not any(m in low for m in OWNER_ONLY_MARKS if m != "/hooks/")


def _depth(value) -> int:
    """How deep the lists and objects go, counted without recursion."""
    deepest, level = 0, [value]
    while level := [v for v in level if isinstance(v, (dict, list))]:
        deepest += 1
        level = [x for v in level for x in (v.values() if isinstance(v, dict) else v)]
    return deepest


def _object(text: str | None) -> dict | None:
    """A settings file as an object. A missing file (None) is empty; a file that is not
    one plain object, names a key twice, or nests absurdly deep is None: it cannot be
    judged by key, and it must never raise, or one pull request would hide all the others."""
    if text is None:
        return {}

    def once(pairs):
        if len({k for k, _ in pairs}) != len(pairs):
            raise ValueError("a key appears twice")
        return dict(pairs)
    try:
        got = json.loads(text, object_pairs_hook=once)
    except (ValueError, RecursionError):
        return None
    return got if isinstance(got, dict) and _depth(got) <= SETTINGS_DEPTH else None


def settings_keys(settings: tuple[str | None, str | None] | None) -> set[str] | None:
    """The top-level keys that differ between the settings file before and after, or None
    when either side could not be read."""
    if settings is None:
        return None
    before, after = _object(settings[0]), _object(settings[1])
    if before is None or after is None:
        return None
    # Compared as text, because Python calls 1 and true equal and a settings file does not.
    text = lambda d, k: json.dumps(d[k], sort_keys=True) if k in d else None
    return {k for k in before.keys() | after.keys() if text(before, k) != text(after, k)}


def removes_hook_entry(path: str, settings: tuple[str | None, str | None] | None) -> bool:
    """The settings before the change ran this hook file, and the settings after do not name it."""
    if settings is None:
        return False
    before, after = _object(settings[0]), _object(settings[1])
    if before is None or after is None:
        return False
    return path in json.dumps(before.get("hooks")) and path not in json.dumps(after)


SYNC_BRANCH = "fleet/template-sync"


def author_kind(login: str, user_type: str | None, body: str | None, branch: str | None = None) -> str:
    """A workflow, an agent, or a person. The fleet's own sync branch, in the app's own
    repository, counts as a workflow: the sync tool opens it from a person's sign-in."""
    name = (login or "").lower()
    if (branch or "") == SYNC_BRANCH:
        return "workflow"
    if (user_type or "").lower() == "bot" or name.endswith("[bot]") or name in BOT_NAMES:
        return "workflow"
    text = (body or "").lower()
    if "claude.ai/code/session" in text or "generated with [claude code]" in text \
            or (branch or "").lower().startswith(("claude/", "agent/")):
        return "agent"
    return "person"


def tier_for(files: list[str], kind: str, is_template: bool, truncated: bool = False,
             settings: tuple[str | None, str | None] | None = None, removed: tuple[str, ...] = (),
             guards_by_owner: bool = False, same_repository: bool = False) -> tuple[str, str]:
    """The tier and a plain reason. A pull request is automatic only when every
    changed file is shared, a workflow opened it, and it goes into an app.
    One file outside the shared list makes it the owner's, except the guard files:
    the template's plugin, the three settings keys, and a replaced hook's removal.
    Those are Claude's, or the owner's in an app marked `guards_by_owner`, or when the
    pull request comes from a fork (or nothing says it does not).

    `settings` is the text of SETTINGS_FILE before and after (None on a side: no file
    there); leaving it out means it was not read, and an unread one is the owner's."""
    if truncated or not files:
        return OWNER, "the list of changed files is incomplete or empty"
    guards, outside = [], []
    keys = settings_keys(settings) if SETTINGS_FILE in files else None
    for f in files:
        if is_shared(f):
            continue
        if kind == "workflow" and not is_template and any(s in files for s in BUILT_FILES.get(f, ())):
            continue
        if f == SETTINGS_FILE:
            if keys is None:
                return OWNER, f"changes {f}, which could not be read by key"
            other = sorted(keys - set(CLAUDE_SETTINGS_KEYS))
            if other:
                return OWNER, f"changes {', '.join(other)} in {f}"
            guards.append(f)
        elif (is_template and is_plugin_file(f)) or (
                f in REPLACED_HOOKS and f in removed and keys is not None and removes_hook_entry(f, settings)):
            guards.append(f)
        else:
            outside.append(f)
    if outside:
        more = f" and {len(outside) - 1} more" if len(outside) > 1 else ""
        return OWNER, f"changes {outside[0]}{more}, which is not a shared file"
    if guards and not same_repository:
        return OWNER, f"changes {guards[0]} from outside this repository"
    if guards and guards_by_owner:
        return OWNER, f"changes {guards[0]}, which is asked about before it merges in this app"
    if guards:
        return CLAUDE, f"changes {guards[0]}, which is always read before it merges"
    if kind == "workflow" and not is_template:
        return AUTOMATIC, "a workflow changed only shared files in an app"
    if is_template:
        return CLAUDE, "changes only shared files in the template"
    return CLAUDE, f"changes only shared files, opened by {'an agent' if kind == 'agent' else 'a person'}"


def checks_state(check_runs: list[dict], statuses: list[dict] | None = None) -> str:
    """passing, failing, pending, or none. Failing beats pending."""
    bad_c = {"failure", "timed_out", "cancelled", "action_required", "startup_failure", "stale"}
    ok_c = {"success", "neutral", "skipped"}
    failing = pending = seen = False
    for r in check_runs or []:
        seen = True
        if r.get("status") != "completed":
            pending = True
        elif r.get("conclusion") in bad_c:
            failing = True
        elif r.get("conclusion") not in ok_c:
            pending = True
    for s in statuses or []:
        seen = True
        st = s.get("state")
        if st in ("failure", "error"):
            failing = True
        elif st == "pending":
            pending = True
    if failing:
        return "failing"
    if pending:
        return "pending"
    return "passing" if seen else "none"


def hold_state(comments: list[dict]) -> dict:
    """Held until a trusted comment beginning 'Released' follows the last one
    beginning 'Held'. Comments from anyone else are ignored."""
    state = {"held": False, "reason": None}
    for c in comments:
        if c.get("author_association") not in TRUSTED:
            continue
        body = (c.get("body") or "").strip()
        first = body.splitlines()[0] if body else ""
        word = first.split(None, 1)[0].strip(":.,;-").lower() if first.split() else ""
        if word == "held":
            reason = first.split(None, 1)[1].lstrip(":.,;- ").strip() if len(first.split(None, 1)) > 1 else ""
            if not reason:
                rest = body.splitlines()[1:]
                reason = next((l.strip() for l in rest if l.strip()), "")
            state = {"held": True, "reason": reason[:300] or "no reason given"}
        elif word == "released":
            state = {"held": False, "reason": None}
    return state


def changed_paths(files: list[dict]) -> list[str]:
    """Every path a pull request touches. A rename touches two: the old one counts as well."""
    out = []
    for f in files:
        out += [p for p in (f.get("filename"), f.get("previous_filename")) if p]
    return out


def summarize(pr: dict, files: list[dict], truncated: bool, comments: list[dict],
              checks: str, is_template: bool, now_iso: str,
              settings: tuple[str | None, str | None] | None = None, guards_by_owner: bool = False) -> dict:
    """One row for data/fleet.json from the raw pull request pieces."""
    user = pr.get("user") or {}
    head = pr.get("head") or {}
    same_repo = ((head.get("repo") or {}).get("full_name") or "").lower() == (((pr.get("base") or {}).get("repo") or {}).get("full_name") or "x").lower()
    kind = author_kind(user.get("login", ""), user.get("type"), pr.get("body"), None if head.get("ref") == SYNC_BRANCH and not same_repo else head.get("ref"))
    removed = tuple(f["filename"] for f in files if f.get("status") == "removed")
    tier, why = tier_for(changed_paths(files), kind, is_template, truncated, settings, removed, guards_by_owner, same_repo)
    lines = sum(f.get("additions", 0) + f.get("deletions", 0) for f in files)
    hold = hold_state(comments)
    draft = bool(pr.get("draft"))
    big = lines > BIG_DIFF_LINES
    return {
        "number": pr["number"], "title": (pr.get("title") or "")[:140], "url": pr["html_url"],
        "created_at": pr["created_at"], "author": user.get("login", "unknown"), "author_kind": kind,
        "head_sha": head.get("sha"), "draft": draft, "tier": tier, "tier_reason": why, "files": len(files),
        "changed_lines": lines, "checks": checks, "held": hold["held"], "held_reason": hold["reason"],
        "awaiting_claude": tier == CLAUDE and not hold["held"] and not draft and not big,
    }
