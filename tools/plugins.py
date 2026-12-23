#!/usr/bin/env python3
"""Print the change each app's `.claude/settings.json` needs to load its own plugins.

fleet.json lists, per app, the plugins that app loads (`plugins`, as name@marketplace).
This tool manages only the owner's plugins and the Apple skills' plugins; any other
entry in an app's settings is left as it is. A managed plugin on the list is set to
true. One that is off the list is set to false where the app turns it on now, and
left out otherwise, so the user-level setting governs it.

Each list is the four core plugins plus the plugin of every skill the app `uses`, each with
the file that shows it. A named file that is gone is an error. Repositories that are not apps
are entries of kind `tool` like the rest.

It reads each app's settings from its local checkout at origin/<branch> (fetch first)
and writes nothing.

  python3 tools/plugins.py                  # every app
  python3 tools/plugins.py --only first-app
  python3 tools/plugins.py --root ~/code    # where the checkouts are
"""
from __future__ import annotations

import argparse
import os
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("FLEET_ROOT") or Path(__file__).resolve().parent.parent).resolve()   # the data
SETTINGS = ".claude/settings.json"


def managed(cfg: dict) -> set[str]:
    apple = [cfg["apple_plugin"], *cfg.get("apple_bundles", [])]
    return ({f"{n}@{cfg['marketplace']}" for n in cfg["plugins"]}
            | {f"{n}@{cfg['apple_marketplace']}" for n in apple})


def change(settings: dict, wanted: list[str], cfg: dict) -> dict:
    """The entries to set, as {"enabledPlugins": {...}, "extraKnownMarketplaces": {...}}.
    Both are empty when the app's settings already match its list."""
    unknown = sorted(set(wanted) - managed(cfg))
    if unknown:
        raise ValueError(f"not a plugin this fleet manages: {', '.join(unknown)}")
    now = settings.get("enabledPlugins") or {}
    enabled = {n: True for n in wanted if now.get(n) is not True}
    enabled.update({n: False for n in managed(cfg) - set(wanted) if now.get(n) is True})
    known = settings.get("extraKnownMarketplaces") or {}
    markets = {cfg["marketplace"]: cfg["repo"], cfg["apple_marketplace"]: cfg["apple_repo"]}
    register = {name: {"source": {"source": "github", "repo": repo}}
                for name, repo in markets.items()
                if name not in known and any(n.endswith(f"@{name}") for n in wanted)}
    return {"enabledPlugins": dict(sorted(enabled.items())), "extraKnownMarketplaces": register}


def read_settings(checkout: Path, branch: str) -> dict:
    """The app's settings on origin/<branch>; {} when it has no settings file.
    Raises when the checkout or branch cannot be read."""
    ref = f"origin/{branch}"
    def git(*args):
        return subprocess.run(["git", "-C", str(checkout), *args], capture_output=True, text=True)
    listed = git("ls-tree", "--name-only", ref, "--", SETTINGS)
    if listed.returncode:
        raise ValueError(f"cannot read {ref} in {checkout}: {listed.stderr.strip()}")
    if not listed.stdout.strip():
        return {}
    return json.loads(git("show", f"{ref}:{SETTINGS}").stdout)


def missing_plugins(entry: dict, cfg: dict) -> list[str]:
    """Skills the app uses whose plugin its list lacks, or that have no known plugin."""
    return sorted(s for s in entry.get("uses", {})
                  if cfg["skill_home"].get(s) not in entry["plugins"])


def gone_evidence(entry: dict, checkout: Path) -> list[str]:
    """Files named in `uses` that are no longer on origin/<branch>."""
    ref = f"origin/{entry['branch']}"
    return sorted(path for path in set(entry.get("uses", {}).values())
                  if subprocess.run(["git", "-C", str(checkout), "cat-file", "-e", f"{ref}:{path}"],
                                    capture_output=True).returncode)


def entries(manifest: dict) -> list[dict]:
    return [a for a in manifest["apps"] if "plugins" in a]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", help="comma-separated app ids")
    ap.add_argument("--root", type=Path, default=ROOT.parent, help="folder holding the app checkouts")
    args = ap.parse_args(argv)
    manifest = json.loads((ROOT / "fleet.json").read_text())
    only = set(args.only.split(",")) if args.only else None
    apps = entries(manifest)
    if only and only - {a["id"] for a in apps}:
        ap.error(f"no plugin list for: {', '.join(sorted(only - {a['id'] for a in apps}))}")
    failed = False
    for app in apps:
        if only and app["id"] not in only:
            continue
        head = f"{app['id']} ({app['repository']}, {app['branch']}, {SETTINGS})"
        try:
            checkout = args.root.expanduser() / app["local_dir"]
            settings = read_settings(checkout, app["branch"])
            if missing := missing_plugins(app, manifest["plugins"]):
                raise ValueError(f"the list lacks the plugin for: {', '.join(missing)}")
            if gone := gone_evidence(app, checkout):
                raise ValueError(f"`uses` names files that are gone: {', '.join(gone)}")
            diff = {k: v for k, v in change(settings, app["plugins"], manifest["plugins"]).items() if v}
        except (ValueError, json.JSONDecodeError) as e:
            print(f"{head}: ERROR {e}")
            failed = True
            continue
        print(f"{head}: " + (f"merge these keys\n{json.dumps(diff, indent=2)}" if diff else "no change"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
