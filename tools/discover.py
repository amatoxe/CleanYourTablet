#!/usr/bin/env python3
"""Dump the real package list from a connected tablet.

Same job as `cmt discover`. Kept here so a coding assistant can find it next to
the other scripts.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cleanmytablet.cli import main

raise SystemExit(main(["discover", *sys.argv[1:]]))
