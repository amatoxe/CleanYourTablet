"""Launcher config parsing and missing-package skips."""

from pathlib import Path

import pytest

from cleanmytablet.launcher_config import columns_for, load_config, parse_config
from cleanmytablet.schema import SchemaError

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "launcher" / "configs" / "kimi-appliance" / "config.json"


def test_kimi_appliance_default_pins_and_dock():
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


def test_missing_packages_are_skipped():
    config = load_config(DEFAULT)
    visible = config.present({"com.android.chrome", "com.android.settings", "com.tailscale.ipn"})
    assert visible.pinned == ["com.android.chrome", "com.android.settings"]
    assert visible.dock == ["com.tailscale.ipn"]


def test_rejects_unknown_theme_and_bad_pinned():
    with pytest.raises(SchemaError, match="theme"):
        parse_config({"theme": "neon"})
    with pytest.raises(SchemaError, match="pinned"):
        parse_config({"pinned": "com.android.chrome"})


def test_column_counts_for_phone_and_tablet():
    assert columns_for(400, False) == 3
    assert columns_for(400, True) == 4
    assert columns_for(700, False) == 4
    assert columns_for(700, True) == 5
    assert columns_for(920, False) == 4
    assert columns_for(1280, True) == 6
