"""Parse and validate launcher config.json files."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cleanmytablet.paths import repo_root
from cleanmytablet.schema import SchemaError

THEMES = {"dark", "light", "accent"}
DEFAULT_PINNED = (
    "com.moonshot.kimiclaw",
    "com.moonshot.kimichat",
    "com.android.chrome",
    "com.zui.camera",
    "com.google.android.apps.nbu.files",
    "com.android.settings",
)
DEFAULT_DOCK = (
    "com.tailscale.ipn",
    "moe.shizuku.privileged.api",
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
class LauncherConfig:
    name: str
    theme: str
    show_status: bool
    show_wallpaper: bool
    reduced_motion: bool
    pinned: list[str]
    dock: list[str]
    labels: dict[str, str] = field(default_factory=dict)
    tailscale: str = "com.tailscale.ipn"
    shizuku: str = "moe.shizuku.privileged.api"
    kimi_claw: str = "com.moonshot.kimiclaw"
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
            tailscale=self.tailscale,
            shizuku=self.shizuku,
            kimi_claw=self.kimi_claw,
            path=self.path,
        )


def launcher_dir() -> Path:
    return repo_root() / "launcher"


def default_config_path() -> Path:
    return launcher_dir() / "configs" / "kimi-appliance" / "config.json"


def parse_config(data: Any, path: Path | None = None) -> LauncherConfig:
    if not isinstance(data, dict):
        raise SchemaError("Launcher config must be a JSON object")
    theme = str(data.get("theme", "dark")).strip().lower() or "dark"
    if theme not in THEMES:
        raise SchemaError(f"Unknown launcher theme '{theme}'. Use dark, light, or accent.")
    pinned = _package_list(data.get("pinned"), DEFAULT_PINNED, "pinned")
    dock = _package_list(data.get("dock"), DEFAULT_DOCK, "dock")
    labels_raw = data.get("labels") or {}
    if not isinstance(labels_raw, dict):
        raise SchemaError("labels must be an object of package names to titles")
    labels = {str(key): str(value) for key, value in labels_raw.items()}
    status = data.get("status") or {}
    if status and not isinstance(status, dict):
        raise SchemaError("status must be an object")
    return LauncherConfig(
        name=str(data.get("name") or "kimi-appliance"),
        theme=theme,
        show_status=_bool(data.get("show_status"), True, "show_status"),
        show_wallpaper=_bool(data.get("show_wallpaper"), False, "show_wallpaper"),
        reduced_motion=_bool(data.get("reduced_motion"), False, "reduced_motion"),
        pinned=pinned,
        dock=dock,
        labels=labels,
        tailscale=str(status.get("tailscale") or "com.tailscale.ipn"),
        shizuku=str(status.get("shizuku") or "moe.shizuku.privileged.api"),
        kimi_claw=str(status.get("kimi_claw") or "com.moonshot.kimiclaw"),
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
