"""Parse and validate launcher config.json files."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cleanyourtablet.paths import repo_root
from cleanyourtablet.schema import SchemaError

THEMES = {"dark", "light", "accent"}
STATUS_KINDS = {"vpn", "shizuku", "accessibility"}
DEFAULT_PINNED = (
    "com.android.chrome",
    "com.google.android.apps.nbu.files",
    "com.android.settings",
)
DEFAULT_DOCK: tuple[str, ...] = ()
KIMI_PINNED = (
    "com.moonshot.kimiclaw",
    "com.moonshot.kimichat",
    "com.android.chrome",
    "com.zui.camera",
    "com.google.android.apps.nbu.files",
    "com.android.settings",
)
KIMI_DOCK = (
    "com.tailscale.ipn",
    "moe.shizuku.privileged.api",
)
KIMI_STATUS = (
    {"package": "com.tailscale.ipn", "label": "Tailscale", "kind": "vpn"},
    {"package": "moe.shizuku.privileged.api", "label": "Shizuku", "kind": "shizuku"},
    {"package": "com.moonshot.kimiclaw", "label": "Claw", "kind": "accessibility"},
)
DEFAULT_LABELS = {
    "com.moonshot.kimiclaw": "Kimi Claw",
    "com.moonshot.kimichat": "Kimi",
    "com.android.chrome": "Chrome",
    "com.zui.camera": "Camera",
    "com.google.android.apps.nbu.files": "Files",
    "com.android.settings": "Settings",
    "com.tailscale.ipn": "Tailscale",
    "moe.shizuku.privileged.api": "Shizuku",
}


@dataclass
class StatusChip:
    package: str
    label: str
    kind: str


@dataclass
class LauncherConfig:
    name: str
    theme: str
    show_status: bool
    show_wallpaper: bool
    reduced_motion: bool
    pinned: list[str]
    dock: list[str]
    labels: dict[str, str] = field(default_factory=dict)
    status: list[StatusChip] = field(default_factory=list)
    path: Path | None = None

    def present(self, installed: set[str]) -> "LauncherConfig":
        """Drop packages that are not installed. Missing apps are skipped silently."""
        return LauncherConfig(
            name=self.name,
            theme=self.theme,
            show_status=self.show_status,
            show_wallpaper=self.show_wallpaper,
            reduced_motion=self.reduced_motion,
            pinned=[pkg for pkg in self.pinned if pkg in installed],
            dock=[pkg for pkg in self.dock if pkg in installed],
            labels=dict(self.labels),
            status=[chip for chip in self.status if chip.package in installed],
            path=self.path,
        )


def launcher_dir() -> Path:
    return repo_root() / "launcher"


def default_config_path() -> Path:
    return launcher_dir() / "configs" / "kimi-appliance" / "config.json"


def neutral_config_path() -> Path:
    return launcher_dir() / "configs" / "default" / "config.json"


def parse_config(data: Any, path: Path | None = None) -> LauncherConfig:
    if not isinstance(data, dict):
        raise SchemaError("Launcher config must be a JSON object")
    theme = str(data.get("theme", "dark")).strip().lower() or "dark"
    if theme not in THEMES:
        raise SchemaError(f"Unknown launcher theme '{theme}'. Use dark, light, or accent.")
    name = str(data.get("name") or "default")
    pinned_default = KIMI_PINNED if name == "kimi-appliance" else DEFAULT_PINNED
    dock_default = KIMI_DOCK if name == "kimi-appliance" else DEFAULT_DOCK
    pinned = _package_list(data.get("pinned"), pinned_default, "pinned")
    dock = _package_list(data.get("dock"), dock_default, "dock")
    labels_raw = data.get("labels") or {}
    if not isinstance(labels_raw, dict):
        raise SchemaError("labels must be an object of package names to titles")
    labels = {str(key): str(value) for key, value in labels_raw.items()}
    status = _status_chips(data.get("status"), name)
    return LauncherConfig(
        name=name,
        theme=theme,
        show_status=_bool(data.get("show_status"), True, "show_status"),
        show_wallpaper=_bool(data.get("show_wallpaper"), False, "show_wallpaper"),
        reduced_motion=_bool(data.get("reduced_motion"), False, "reduced_motion"),
        pinned=pinned,
        dock=dock,
        labels=labels,
        status=status,
        path=path,
    )


def load_config(path: Path | None = None) -> LauncherConfig:
    config_path = path or default_config_path()
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SchemaError(f"Launcher config not found: {config_path}") from exc
    except json.JSONDecodeError as exc:
        raise SchemaError(f"Invalid JSON in {config_path}: {exc}") from exc
    return parse_config(data, path=config_path)


def columns_for(width_dp: int, landscape: bool) -> int:
    if width_dp < 600:
        return 4 if landscape else 3
    if width_dp < 840:
        return 5 if landscape else 4
    return 6 if landscape else 4


def visible_status_chips(
    chips: list[StatusChip],
    installed: set[str],
    enabled: set[str] | None = None,
) -> list[StatusChip]:
    """Chips whose package is installed and, when known, enabled."""
    allowed = installed if enabled is None else installed & enabled
    return [chip for chip in chips if chip.package in allowed]


def _status_chips(raw: Any, name: str) -> list[StatusChip]:
    if raw is None:
        if name == "kimi-appliance":
            return [StatusChip(**item) for item in KIMI_STATUS]
        return []
    if isinstance(raw, dict):
        chips: list[StatusChip] = []
        legacy = (
            ("tailscale", "Tailscale", "vpn"),
            ("shizuku", "Shizuku", "shizuku"),
            ("kimi_claw", "Claw", "accessibility"),
        )
        for key, label, kind in legacy:
            package = str(raw.get(key) or "").strip()
            if package:
                chips.append(StatusChip(package=package, label=label, kind=kind))
        return chips
    if not isinstance(raw, list):
        raise SchemaError("status must be a list of {package, label, kind} objects")
    chips = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise SchemaError(f"status[{index}] must be an object")
        package = str(item.get("package") or "").strip()
        label = str(item.get("label") or package).strip()
        kind = str(item.get("kind") or "").strip()
        if not package:
            raise SchemaError(f"status[{index}] is missing package")
        if kind not in STATUS_KINDS:
            raise SchemaError(f"status[{index}] has unknown kind '{kind}'")
        if package in seen:
            continue
        seen.add(package)
        chips.append(StatusChip(package=package, label=label or package, kind=kind))
    return chips


def _package_list(raw: Any, default: tuple[str, ...], field_name: str) -> list[str]:
    if raw is None:
        return list(default)
    if not isinstance(raw, list):
        raise SchemaError(f"{field_name} must be a list of package names")
    out: list[str] = []
    for index, item in enumerate(raw):
        if not isinstance(item, str) or not item.strip():
            raise SchemaError(f"{field_name}[{index}] must be a package name")
        package = item.strip()
        if package not in out:
            out.append(package)
    return out


def _bool(raw: Any, default: bool, field_name: str) -> bool:
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    raise SchemaError(f"{field_name} must be true or false")
