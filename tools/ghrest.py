"""GitHub through REST only, by way of `gh api`.

Claude Code cloud sessions block GitHub's GraphQL endpoint (HTTP 403), and every
`gh pr`, `gh issue`, `gh repo`, and `gh search` subcommand uses it. Every tool the
reviewer runs reads and writes GitHub through this module instead, so none of them
needs GraphQL. tests/test_no_graphql.py fails when a subcommand creeps back in.

A failed call raises GhError with one plain line. Callers say "could not check"
and never read a failure as "nothing waiting" or "ready".
"""
from __future__ import annotations

import json
import shutil
import subprocess


class GhError(RuntimeError):
    pass


def plain(text: str, limit: int = 160) -> str:
    lines = [l.strip() for l in (text or "").strip().splitlines() if l.strip()]
    return (lines[-1] if lines else "no reason given")[:limit]


def api(path: str, *, gh: str | None = None, method: str = "GET", body: dict | None = None,
        accept: str | None = None, raw: bool = False):
    """Call one REST endpoint. Returns parsed JSON (or text when `raw`); an empty answer is None."""
    exe = gh or shutil.which("gh")
    if not exe:
        raise GhError("gh is not installed here")
    cmd = [exe, "api", "-X", method, path.lstrip("/")]
    if accept:
        cmd += ["-H", f"Accept: {accept}"]
    if body is not None:
        cmd += ["--input", "-"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120,
                           input=json.dumps(body) if body is not None else None)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise GhError(f"{method} {path}: {plain(str(e))}") from None
    if r.returncode != 0:
        raise GhError(f"{method} {path}: {plain(r.stderr or r.stdout)}")
    if raw:
        return r.stdout
    out = r.stdout.strip()
    if not out:
        return None
    try:
        return json.loads(out)
    except ValueError:
        raise GhError(f"{method} {path}: GitHub did not answer with JSON") from None
