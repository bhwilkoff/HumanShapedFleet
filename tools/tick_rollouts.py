#!/usr/bin/env python3
"""The fleet kit's tick_rollouts.py, run on this fleet (tools/_kit.py)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _kit  # noqa: E402

_kit.load(__name__, str(Path(__file__).resolve()))
