#!/usr/bin/env python3
"""Save the weekly usage reading Claude Code hands its status line.

Claude Code pipes a JSON object to the status line command. For Pro and Max
sign-ins it may hold rate_limits.seven_day.used_percentage and resets_at
(documented at code.claude.com/docs/en/statusline). This reads that object
on stdin, saves the weekly reading to a local file when it changed, and
writes the same bytes to stdout so the real status line script can follow
in a pipe. It never fails the status line: any error is swallowed.

The owner, December 17, 2026: "Capture it and show it on the fleet page."
Only the percentage, the reset time, and when it was read are kept. No
tokens, cost, account, or session details.
"""
import json, os, sys, time

LOCAL = os.path.expanduser("~/.humanshaped/fleet/usage-latest.json")


def reading(obj, now=None):
    """The weekly reading in a status line object, or None."""
    try:
        week = obj["rate_limits"]["seven_day"]
        pct = float(week["used_percentage"])
        resets = int(week["resets_at"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (0 <= pct <= 100) or resets <= 0:
        return None
    return {"used_percentage": round(pct, 1), "resets_at": resets, "read_at": int(now or time.time())}


def changed(old, new):
    if not old:
        return True
    return old.get("resets_at") != new["resets_at"] or abs(old.get("used_percentage", -1) - new["used_percentage"]) >= 0.1


def main():
    raw = sys.stdin.buffer.read()
    try:
        r = reading(json.loads(raw or b"{}"))
        if r:
            old = None
            try:
                old = json.load(open(LOCAL))
            except (OSError, ValueError):
                pass
            if changed(old, r):
                os.makedirs(os.path.dirname(LOCAL), exist_ok=True)
                tmp = LOCAL + ".tmp"
                with open(tmp, "w") as f:
                    json.dump(r, f)
                os.replace(tmp, LOCAL)
    except Exception:
        pass
    sys.stdout.buffer.write(raw)


if __name__ == "__main__":
    main()
