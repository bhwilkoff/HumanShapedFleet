"""No tracked file may hold a personal mail address.

An address is allowed when it is a role address on one of the fleet's app domains, is on example.com or
example.org, or is Claude's or GitHub's no-reply address. This file names no real address: the allowed
domains come from fleet.json, and the negative controls are built from pieces.
"""
import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
ROLES = {"support", "hello", "help", "privacy", "legal", "press", "contact", "meet", "info", "dmca", "takedown", "abuse", "security"}
IGNORED_TLDS = {"png", "jpg", "jpeg", "gif", "svg", "webp", "css", "js", "ico", "woff", "woff2", "json", "html", "map"}


def app_domains():
    out = set()
    manifest = json.loads((ROOT / "fleet.json").read_text())
    for e in manifest.get("apps", manifest.get("entries", [])):
        pub = e.get("public") or {}
        for spec in pub.get("pages", []):
            m = re.match(r"https://(?:www\.)?([^/]+)", spec["url"])
            if m:
                out.add(m.group(1).lower())
        sa = pub.get("support_address") or ""
        if "@" in sa:
            out.add(sa.split("@")[1].lower())
    return out


def disallowed(text, domains):
    bad = []
    for m in EMAIL.finditer(text):
        a = m.group(0).strip(".").lower()
        local, domain = a.split("@")
        if domain.rsplit(".", 1)[-1] in IGNORED_TLDS or re.search(r"@\d+x\.", a):
            continue
        if domain in ("example.com", "example.org") or domain.endswith((".example.com", ".example.org")):
            continue
        if a == "noreply@anthropic.com" or domain == "users.noreply.github.com":
            continue
        if local in ROLES and domain in domains:
            continue
        bad.append(a)
    return bad


def tracked():
    out = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    return [f for f in out if f]


class NoPersonalAddresses(unittest.TestCase):
    def test_every_tracked_file(self):
        domains = app_domains()
        self.assertTrue(domains)
        found = {}
        for f in tracked():
            path = ROOT / f
            if not path.is_file():
                continue
            try:
                text = path.read_text()
            except UnicodeDecodeError:
                continue
            bad = disallowed(text, domains)
            if bad:
                found[f] = len(bad)
        self.assertEqual(found, {}, "these files hold an address that is not a role address on an app domain (counts only; open the file to find it)")

    def test_negative_control_the_scanner_catches_what_it_should(self):
        domains = {"app.org"}
        at = "@"
        self.assertTrue(disallowed("person" + at + "app.org", domains), "a non-role name on an app domain")
        self.assertTrue(disallowed("support" + at + "other.org", domains), "a role word on a domain that is not an app's")
        self.assertTrue(disallowed("someone" + at + "mail.example.net", domains))
        self.assertEqual(disallowed("support" + at + "app.org and a" + at + "example.com and noreply" + at + "anthropic.com", domains), [])


if __name__ == "__main__":
    unittest.main()
