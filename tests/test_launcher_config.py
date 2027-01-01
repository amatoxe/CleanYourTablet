"""Launcher config parsing and missing-package skips."""

from pathlib import Path

import pytest

from cleanyourtablet.launcher_config import (
    columns_for,
    load_config,
    neutral_config_path,
    parse_config,
    visible_status_chips,
)
from cleanyourtablet.schema import SchemaError

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "launcher" / "configs" / "kimi-appliance" / "config.json"
NEUTRAL = ROOT / "launcher" / "configs" / "default" / "config.json"


def test_kimi_appliance_default_pins_dock_and_chips():
    config = load_config(DEFAULT)
    assert config.theme == "dark"
    assert config.pinned == [
        "com.moonshot.kimiclaw",
        "com.moonshot.kimichat",
        "com.android.chrome",
        "com.zui.camera",
        "com.google.android.apps.nbu.files",
        "com.android.settings",
    ]
    assert config.dock == ["com.tailscale.ipn", "moe.shizuku.privileged.api"]
    assert config.labels["com.zui.camera"] == "Camera"
    assert config.show_status is True
    assert [(chip.package, chip.label, chip.kind) for chip in config.status] == [
        ("com.tailscale.ipn", "Tailscale", "vpn"),
        ("moe.shizuku.privileged.api", "Shizuku", "shizuku"),
        ("com.moonshot.kimiclaw", "Claw", "accessibility"),
    ]


def test_neutral_default_has_no_agent_chips():
    config = load_config(NEUTRAL)
    assert config.name == "default"
    assert config.status == []
    assert "com.moonshot.kimiclaw" not in config.pinned
    assert neutral_config_path() == NEUTRAL


def test_missing_packages_are_skipped():
    config = load_config(DEFAULT)
    visible = config.present({"com.android.chrome", "com.android.settings", "com.tailscale.ipn"})
    assert visible.pinned == ["com.android.chrome", "com.android.settings"]
    assert visible.dock == ["com.tailscale.ipn"]
    assert [chip.package for chip in visible.status] == ["com.tailscale.ipn"]


def test_status_chips_hide_when_package_disabled_or_missing():
    config = load_config(DEFAULT)
    installed = {"com.tailscale.ipn", "moe.shizuku.privileged.api", "com.moonshot.kimiclaw"}
    enabled = {"com.tailscale.ipn", "com.moonshot.kimiclaw"}
    shown = visible_status_chips(config.status, installed, enabled)
    assert [chip.package for chip in shown] == ["com.tailscale.ipn", "com.moonshot.kimiclaw"]
    assert visible_status_chips(config.status, set(), set()) == []


def test_legacy_status_object_still_parses():
    config = parse_config(
        {
            "name": "kimi-appliance",
            "status": {
                "tailscale": "com.tailscale.ipn",
                "shizuku": "moe.shizuku.privileged.api",
                "kimi_claw": "com.example.agent",
            },
        }
    )
    assert config.status[2].package == "com.example.agent"
    assert config.status[2].kind == "accessibility"


def test_rejects_unknown_theme_pinned_and_status_kind():
    with pytest.raises(SchemaError, match="theme"):
        parse_config({"theme": "neon"})
    with pytest.raises(SchemaError, match="pinned"):
        parse_config({"pinned": "com.android.chrome"})
    with pytest.raises(SchemaError, match="kind"):
        parse_config({"status": [{"package": "com.example.app", "label": "X", "kind": "agent"}]})


def test_column_counts_for_phone_and_tablet():
    assert columns_for(400, False) == 3
    assert columns_for(400, True) == 4
    assert columns_for(700, False) == 4
    assert columns_for(700, True) == 5
    assert columns_for(920, False) == 4
    assert columns_for(1280, True) == 6
