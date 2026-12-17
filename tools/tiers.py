"""Pull request tiers, hold state, and check state for hsFleet.

Pure functions, standard library only. MERGE-POLICY.md says what the tiers
mean; the lists below are the explicit "shared files" list that file names.
collect.py, review_queue.py, and the tests all import this one module so the
rules live in one place.
"""
from __future__ import annotations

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

# Even inside a shared folder, a path that mentions any of these is the
# owner's: credentials, signing, store setup, settings, and the files that
# decide who may merge.
OWNER_ONLY_MARKS = (
    ".env", "secret", "credential", "keychain", "token", "password",
    "entitlements", ".p8", ".p12", ".pem", ".mobileprovision", "fastlane",
    "settings.json", "settings.local", "approvals.yml", "codeowners",
    "/hooks/", "/classifiers/",
)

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


def tier_for(files: list[str], kind: str, is_template: bool, truncated: bool = False) -> tuple[str, str]:
    """The tier and a plain reason. A pull request is automatic only when every
    changed file is shared, a workflow opened it, and it goes into an app.
    One file outside the shared list makes it the owner's."""
    if truncated or not files:
        return OWNER, "the list of changed files is incomplete or empty"
    outside = [f for f in files if not is_shared(f)]
    if outside:
        more = f" and {len(outside) - 1} more" if len(outside) > 1 else ""
        return OWNER, f"changes {outside[0]}{more}, which is not a shared file"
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


def summarize(pr: dict, files: list[dict], truncated: bool, comments: list[dict],
              checks: str, is_template: bool, now_iso: str) -> dict:
    """One row for data/fleet.json from the raw pull request pieces."""
    user = pr.get("user") or {}
    head = pr.get("head") or {}
    same_repo = ((head.get("repo") or {}).get("full_name") or "").lower() == (((pr.get("base") or {}).get("repo") or {}).get("full_name") or "x").lower()
    kind = author_kind(user.get("login", ""), user.get("type"), pr.get("body"), None if head.get("ref") == SYNC_BRANCH and not same_repo else head.get("ref"))
    paths = [f["filename"] for f in files]
    tier, why = tier_for(paths, kind, is_template, truncated)
    lines = sum(f.get("additions", 0) + f.get("deletions", 0) for f in files)
    hold = hold_state(comments)
    draft = bool(pr.get("draft"))
    big = lines > BIG_DIFF_LINES
    return {
        "number": pr["number"], "title": (pr.get("title") or "")[:140], "url": pr["html_url"],
        "created_at": pr["created_at"], "author": user.get("login", "unknown"), "author_kind": kind,
        "draft": draft, "tier": tier, "tier_reason": why, "files": len(paths),
        "changed_lines": lines, "checks": checks, "held": hold["held"], "held_reason": hold["reason"],
        "awaiting_claude": tier == CLAUDE and not hold["held"] and not draft and not big,
    }
