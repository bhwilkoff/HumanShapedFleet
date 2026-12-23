"""The code is the template's fleet-plugin/kit/; this folder keeps the owner's data.

The files beside this one stand where the tools used to be, so a session brief, the weekly
reviewer, and these tests keep working. The kit is read from a small checkout of the
template's main in ~/.cache/hsfleet-kit, refreshed at most once an hour. FLEET_KIT names
another copy, such as one a test job checked out.
"""
import importlib.util
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = "https://github.com/bhwilkoff/UniversalAppTemplate.git"
CACHE = Path(os.environ.get("FLEET_KIT_CACHE") or Path.home() / ".cache" / "hsfleet-kit")
FRESH = 3600


def git(*args, timeout=60):
    subprocess.run(["git", *args], check=True, capture_output=True, timeout=timeout,
                   env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})


def kit() -> Path:
    if os.environ.get("FLEET_KIT"):
        return Path(os.environ["FLEET_KIT"]).resolve()
    stamp = CACHE / ".git" / "hsfleet-fetched"
    try:
        if not (CACHE / "fleet-plugin" / "kit").is_dir():
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            new = Path(tempfile.mkdtemp(dir=CACHE.parent))
            try:
                git("clone", "-q", "--depth", "1", "--filter=blob:none", "--sparse", TEMPLATE, str(new))
                git("-C", str(new), "sparse-checkout", "set", "fleet-plugin/kit")
                shutil.rmtree(CACHE, ignore_errors=True)
                new.rename(CACHE)
            finally:
                shutil.rmtree(new, ignore_errors=True)
            stamp.touch()
        elif not stamp.exists() or time.time() - stamp.stat().st_mtime > FRESH:
            stamp.touch()                     # a fetch that fails is not retried for an hour
            git("-C", str(CACHE), "fetch", "-q", "--depth", "1", "origin", "main", timeout=15)
            git("-C", str(CACHE), "reset", "-q", "--hard", "FETCH_HEAD")
    except (subprocess.SubprocessError, OSError) as err:
        if not (CACHE / "fleet-plugin" / "kit").is_dir():
            raise SystemExit(f"The fleet kit could not be fetched: {err}")
        print(f"(the fleet kit was not refreshed: {type(err).__name__})", file=sys.stderr)
    return CACHE / "fleet-plugin" / "kit"


def load(name: str, stand_in: str) -> None:
    """Run the kit's tool of the same file name as `stand_in`, or hand the import its module."""
    os.environ.setdefault("FLEET_ROOT", str(ROOT))
    tools = kit() / "tools"
    target = tools / Path(stand_in).relative_to(ROOT / "tools")
    sys.path.insert(0, str(tools))
    if name == "__main__":
        sys.argv[0] = str(target)
        runpy.run_path(str(target), run_name="__main__")
        return
    spec = importlib.util.spec_from_file_location(name, target)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
