"""Locate the repo data files whether cyt is run from a clone or installed."""

from __future__ import annotations

import os
from pathlib import Path


def repo_root() -> Path:
    override = os.environ.get("CMT_ROOT")
    if override:
        return Path(override).resolve()
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "lists").is_dir() and (parent / "profiles").is_dir():
            return parent
    return Path.cwd()


def lists_dir() -> Path:
    return repo_root() / "lists"


def profiles_dir() -> Path:
    return repo_root() / "profiles"


def backup_dir() -> Path:
    override = os.environ.get("CMT_BACKUP_DIR")
    if override:
        return Path(override).resolve()
    return repo_root() / "backup"
