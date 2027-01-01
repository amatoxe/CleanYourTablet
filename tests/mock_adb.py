#!/usr/bin/env python3
"""Minimal adb stand-in for tests. State lives in CMT_MOCK_STATE."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def state_path() -> Path:
    return Path(os.environ["CMT_MOCK_STATE"])


def load() -> dict:
    return json.loads(state_path().read_text(encoding="utf-8"))


def save(data: dict) -> None:
    state_path().write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _strip_user(command: str) -> str:
    return command.replace(" --user 0", "").strip()


def shell(data: dict, command: str) -> str:
    command = command.strip()
    if command.startswith("getprop "):
        key = command.split(" ", 1)[1]
        return data["props"].get(key, "") + "\n"
    if command.startswith("pm list packages"):
        flag = _strip_user(command.replace("pm list packages", "")).strip()
        packages = data["packages"]
        disabled = set(data["disabled"])
        system = set(data.get("system", []))
        third = set(data.get("third", []))
        selected = list(packages)
        if flag == "-d":
            selected = [pkg for pkg in packages if pkg in disabled]
        elif flag == "-e":
            selected = [pkg for pkg in packages if pkg not in disabled]
        elif flag == "-s":
            selected = [pkg for pkg in packages if pkg in system]
        elif flag == "-3":
            selected = [pkg for pkg in packages if pkg in third]
        return "".join(f"package:{pkg}\n" for pkg in selected)
    if command.startswith("pm disable-user"):
        package = command.split()[-1]
        if data.get("disable_blocked"):
            return "SecurityException: Cannot disable system packages\n"
        if package not in data["packages"]:
            return f"Failure: package {package} not found\n"
        if package not in data["disabled"]:
            data["disabled"].append(package)
            save(data)
        return f"Package {package} new state: disabled-user\n"
    if command.startswith("pm enable"):
        package = command.split()[-1]
        if package in data.get("uninstalled", []):
            return f"Failure: package {package} not found\n"
        if package in data["disabled"]:
            data["disabled"].remove(package)
            save(data)
        return f"Package {package} new state: enabled\n"
    if command.startswith("pm uninstall"):
        package = command.split()[-1]
        if data.get("uninstall_blocked"):
            return "Failure [only root can delete system app for a particular user]\n"
        if package not in data["packages"]:
            return f"Failure [not installed for 0]\n"
        data["packages"].remove(package)
        if package in data["disabled"]:
            data["disabled"].remove(package)
        data.setdefault("uninstalled", []).append(package)
        save(data)
        return "Success\n"
    if "install-existing" in command:
        package = command.split()[-1]
        uninstalled = data.setdefault("uninstalled", [])
        if package in uninstalled:
            uninstalled.remove(package)
            if package not in data["packages"]:
                data["packages"].append(package)
            save(data)
            return f"Package {package} installed for user: 0\n"
        if package in data["packages"]:
            return f"Package {package} installed for user: 0\n"
        return f"Failure: package {package} not found\n"
    return f"mock adb: unknown shell command: {command}\n"


def main(argv: list[str]) -> int:
    args = argv[1:]
    if args[:1] == ["-s"]:
        args = args[2:]
    if not args:
        sys.stderr.write("mock adb: missing command\n")
        return 1
    data = load()
    if args[0] == "devices":
        sys.stdout.write("List of devices attached\n")
        sys.stdout.write(f"{data['serial']}\tdevice\n")
        return 0
    if args[0] == "pair":
        sys.stdout.write(f"Successfully paired to {args[1]}\n")
        return 0
    if args[0] == "connect":
        sys.stdout.write(f"connected to {args[1]}\n")
        return 0
    if args[0] == "shell":
        command = " ".join(args[1:])
        sys.stdout.write(shell(data, command))
        return 0
    sys.stderr.write(f"mock adb: unknown command {args}\n")
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
