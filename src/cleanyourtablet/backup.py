"""Write a backup before changing the tablet, and restore from it."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from cleanyourtablet.adb import Adb, DeviceInfo
from cleanyourtablet.paths import backup_dir


def new_backup_path(serial: str) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe = serial.replace(":", "_").replace("/", "_")
    path = backup_dir() / f"{stamp}-{safe}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_backup(
    adb: Adb,
    info: DeviceInfo,
    disabled_now: list[str],
    plan_disable: list[str],
    mode: str,
) -> Path:
    path = new_backup_path(info.serial)
    packages = adb.list_packages()
    (path / "packages.txt").write_text("\n".join(packages) + "\n", encoding="utf-8")
    (path / "disabled-before.txt").write_text("\n".join(disabled_now) + "\n", encoding="utf-8")
    props = {
        "serial": info.serial,
        "model": info.model,
        "product": info.product,
        "device": info.device,
        "android": info.android,
        "sdk": info.sdk,
        "fingerprint": info.fingerprint,
        "brand": info.brand,
        "manufacturer": info.manufacturer,
        "mode": mode,
        "disabled_by_cmt": plan_disable,
        "already_disabled": disabled_now,
        "actions": {package: "disable" for package in plan_disable},
    }
    (path / "record.json").write_text(json.dumps(props, indent=2) + "\n", encoding="utf-8")
    write_restore_script(path, props["actions"])
    latest = backup_dir() / "latest"
    latest.write_text(str(path) + "\n", encoding="utf-8")
    return path


def write_restore_script(path: Path, actions: dict[str, str]) -> None:
    lines = ["#!/bin/sh", "# Restore packages that cleanyourtablet changed."]
    for package, action in actions.items():
        if action == "uninstall":
            lines.append(f"adb shell cmd package install-existing --user 0 {package}")
        else:
            lines.append(f"adb shell pm enable --user 0 {package}")
    (path / "restore.sh").write_text("\n".join(lines) + "\n", encoding="utf-8")


def update_actions(path: Path, actions: dict[str, str]) -> None:
    record = load_record(path)
    record["actions"] = actions
    record["disabled_by_cmt"] = list(actions)
    (path / "record.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    write_restore_script(path, actions)


def latest_backup() -> Path:
    pointer = backup_dir() / "latest"
    if pointer.is_file():
        path = Path(pointer.read_text(encoding="utf-8").strip())
        if path.is_dir():
            return path
    dirs = sorted(path for path in backup_dir().iterdir() if path.is_dir())
    if not dirs:
        raise FileNotFoundError("No backup found. Apply a plan first, or pass --backup.")
    return dirs[-1]


def load_record(path: Path) -> dict:
    record = path / "record.json"
    return json.loads(record.read_text(encoding="utf-8"))
