"""Safety floor: packages a plan is never allowed to disable.

The floor covers boot, ADB, Wi-Fi, the keyboard, Settings, the package
installer, the lock screen, the launcher, the updater, and anything a kept
app needs, such as WebView or Play Services.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from cleanyourtablet.paths import lists_dir
from cleanyourtablet.schema import Profile, SchemaError

# Prefixes and exact names that stay even when they are not in floor.json.
ALWAYS_PREFIXES = (
    "com.android.internal.",
    "android.",
)
ALWAYS_CONTAINS = (
    "overlay",
    ".rro",
    "_rro",
    "inputmethod",
)


@dataclass
class Floor:
    packages: set[str]
    reasons: dict[str, str]
    prefixes: tuple[str, ...]
    contains: tuple[str, ...]

    def is_protected(self, package: str) -> bool:
        if package in self.packages:
            return True
        if package.startswith(self.prefixes):
            return True
        lowered = package.lower()
        if any(token in lowered for token in self.contains):
            return True
        return lowered.endswith("_rro") or "_rro_" in lowered or lowered.endswith("_rro__")

    def reason(self, package: str) -> str:
        if package in self.reasons:
            return self.reasons[package]
        lowered = package.lower()
        if (
            package.startswith(self.prefixes)
            or any(token in lowered for token in self.contains)
            or lowered.endswith("_rro")
            or "_rro_" in lowered
        ):
            return "Matches a protected package pattern (overlay, resource overlay, or keyboard)."
        return "Protected by the safety floor."


def load_floor_file(path: Path | None = None) -> dict:
    floor_path = path or (lists_dir() / "floor.json")
    try:
        data = json.loads(floor_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SchemaError(f"Safety floor file not found: {floor_path}") from exc
    except json.JSONDecodeError as exc:
        raise SchemaError(f"Invalid JSON in {floor_path}: {exc}") from exc
    if not isinstance(data, dict) or "groups" not in data:
        raise SchemaError(f"{floor_path} must be an object with a 'groups' map")
    return data


def build_floor(
    profile: Profile | None = None,
    installed: set[str] | None = None,
    floor_data: dict | None = None,
    oem: str | None = None,
) -> Floor:
    data = floor_data or load_floor_file()
    groups: dict[str, list[dict]] = data["groups"]
    packages: set[str] = set()
    reasons: dict[str, str] = {}

    def add_group(name: str) -> None:
        entries = groups.get(name)
        if entries is None:
            raise SchemaError(f"Safety floor has no group named '{name}'")
        for entry in entries:
            package = entry["id"]
            packages.add(package)
            reasons[package] = entry.get("reason", f"Safety floor group '{name}'.")

    for name in data.get("always", []):
        add_group(name)

    oem_groups = data.get("oem", {})
    if oem:
        entries = oem_groups.get(oem)
        if entries is None:
            raise SchemaError(f"Safety floor has no OEM group named '{oem}'")
        for entry in entries:
            package = entry["id"]
            packages.add(package)
            reasons[package] = entry.get("reason", f"OEM safety floor for '{oem}'.")

    needs: set[str] = set()
    if profile is not None:
        for app in profile.keep:
            packages.add(app.package)
            reasons[app.package] = f"Kept by profile '{profile.name}' ({app.name})."
            needs.update(app.needs)
        for package in profile.extra_keep:
            packages.add(package)
            reasons[package] = f"Extra keep in profile '{profile.name}'."
        for package in profile.also_keep:
            packages.add(package)
            reasons[package] = f"also_keep in profile '{profile.name}'."

    need_groups = {
        "webview": "webview",
        "play_services": "play_services",
        "play_store": "play_store",
        "documents": "documents",
        "vpn": "vpn",
        "network": "network",
        "accessibility": "accessibility",
        "tts": "tts",
        "kimi": None,
    }
    for need in sorted(needs):
        group = need_groups.get(need)
        if group:
            add_group(group)

    if installed:
        for package in installed:
            if "inputmethod" in package.lower() or package.endswith(".latin"):
                packages.add(package)
                reasons.setdefault(package, "Installed keyboard / input method.")

    prefixes = tuple(data.get("prefixes", ALWAYS_PREFIXES))
    contains = list(data.get("contains", ALWAYS_CONTAINS))
    if oem == "samsung" and "knox" not in contains:
        contains.append("knox")
    return Floor(packages=packages, reasons=reasons, prefixes=prefixes, contains=tuple(contains))


def assert_plan_respects_floor(disable: list[str], floor: Floor) -> None:
    blocked = [package for package in disable if floor.is_protected(package)]
    if blocked:
        names = ", ".join(blocked)
        raise SchemaError(f"Plan would disable safety-floor packages: {names}")
