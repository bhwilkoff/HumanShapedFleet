#!/usr/bin/env python3
"""Publish the latest weekly usage reading to the fleet repository.

Run by a Claude Code SessionEnd hook on the owner's Mac. Reads the local
reading saved by usage_capture.py and, when it is newer than the published
one by at least one point or a new week, appends it to data/usage.json in
the fleet repository (fleet.json "fleet_repository") through GitHub's API (the `gh` sign-in already on
this Mac; no token is read or stored here). Keeps the last 400 readings.
Silent and never blocks a session: any failure exits 0.
"""
import base64, json, os, subprocess, sys
from pathlib import Path

LOCAL = os.path.expanduser("~/.humanshaped/fleet/usage-latest.json")
PATH = "data/usage.json"
KEEP = 400


def repository():
    root = Path(os.environ.get("FLEET_ROOT") or Path(__file__).resolve().parents[2])
    return json.loads((root / "fleet.json").read_text()).get("fleet_repository")


def worth_publishing(last, new):
    if not last:
        return True
    if last.get("resets_at") != new["resets_at"]:
        return True
    return new["used_percentage"] - last.get("used_percentage", 0) >= 1.0


def merged(history, new):
    out = [h for h in history if isinstance(h, dict) and "resets_at" in h]
    out.append(new)
    return out[-KEEP:]


def gh(*args, stdin=None):
    return subprocess.run(["gh", "api", *args], input=stdin, capture_output=True, text=True, timeout=25)


def main():
    try:
        new = json.load(open(LOCAL))
        repo = repository()
        if not repo:
            return
        r = gh(f"repos/{repo}/contents/{PATH}")
        sha, history = None, []
        if r.returncode == 0:
            body = json.loads(r.stdout)
            sha = body.get("sha")
            history = json.loads(base64.b64decode(body["content"]).decode() or "{}").get("readings", [])
        last = history[-1] if history else None
        if not worth_publishing(last, new):
            return
        doc = json.dumps({"note": "Weekly usage readings from the owner's Claude Code status line. A percentage and a reset time only.", "readings": merged(history, new)}, indent=1)
        payload = {"message": "Usage reading\n\nPublished by the owner's session-end hook (tools/local/usage_publish.py).", "content": base64.b64encode(doc.encode()).decode()}
        if sha:
            payload["sha"] = sha
        gh("-X", "PUT", f"repos/{repo}/contents/{PATH}", "--input", "-", stdin=json.dumps(payload))
    except Exception:
        pass


if __name__ == "__main__":
    main()
    sys.exit(0)
