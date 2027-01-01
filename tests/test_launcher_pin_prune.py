"""Uninstalled apps leave the saved user pins, but config pins stay."""

from pathlib import Path

from cleanyourtablet.pin_prune import (
    prune_missing_user_pins,
    prune_user_pins,
    should_prune_user_pins,
    without_package,
)

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "launcher" / "app" / "src" / "main" / "java" / "com" / "cleanyourtablet" / "home" / "HomeActivity.java"
JAVA = ROOT / "launcher" / "app" / "src" / "main" / "java" / "com" / "cleanyourtablet" / "home" / "PinLayout.java"
APPS = ROOT / "launcher" / "app" / "src" / "main" / "java" / "com" / "cleanyourtablet" / "home" / "Apps.java"


def test_without_package_keeps_order():
    assert without_package(["a", "b", "c"], "b") == ["a", "c"]
    assert without_package(["a", "b"], "missing") == ["a", "b"]


def test_update_does_not_prune_but_uninstall_does():
    assert should_prune_user_pins(replacing=True) is False
    assert should_prune_user_pins(replacing=False) is True
    pinned, dock, wrote = prune_user_pins(
        ["com.android.chrome", "com.example.gone"],
        ["com.tailscale.ipn"],
        "com.example.gone",
        replacing=False,
        has_user_layout=True,
    )
    assert pinned == ["com.android.chrome"]
    assert dock == ["com.tailscale.ipn"]
    assert wrote is True


def test_config_pins_are_not_rewritten():
    pinned, dock, wrote = prune_user_pins(
        ["com.moonshot.kimichat"],
        ["com.tailscale.ipn"],
        "com.moonshot.kimichat",
        replacing=False,
        has_user_layout=False,
    )
    assert pinned == ["com.moonshot.kimichat"]
    assert dock == ["com.tailscale.ipn"]
    assert wrote is False


def test_replacing_keeps_user_pins():
    pinned, dock, wrote = prune_user_pins(
        ["com.example.app"],
        [],
        "com.example.app",
        replacing=True,
        has_user_layout=True,
    )
    assert pinned == ["com.example.app"]
    assert wrote is False


def test_missed_uninstall_prunes_user_pins_but_keeps_disabled():
    pinned, dock, wrote = prune_missing_user_pins(
        ["com.android.chrome", "com.example.gone", "com.example.disabled"],
        ["com.example.gone"],
        installed={"com.android.chrome", "com.example.disabled"},
        has_user_layout=True,
    )
    assert pinned == ["com.android.chrome", "com.example.disabled"]
    assert dock == []
    assert wrote is True


def test_missed_uninstall_does_not_rewrite_config_pins():
    pinned, dock, wrote = prune_missing_user_pins(
        ["com.example.gone"],
        ["com.tailscale.ipn"],
        installed=set(),
        has_user_layout=False,
    )
    assert pinned == ["com.example.gone"]
    assert dock == ["com.tailscale.ipn"]
    assert wrote is False


def test_launcher_hides_unlaunchable_pins_and_uses_not_exported_receiver():
    home = HOME.read_text(encoding="utf-8")
    apps = APPS.read_text(encoding="utf-8")
    java = JAVA.read_text(encoding="utf-8")
    assert "reload();" in home
    assert "EXTRA_REPLACING" in home
    assert "pruneUserPin" in home
    assert "pruneMissingUserPins" in home
    assert "RECEIVER_NOT_EXPORTED" in home
    assert "addDataScheme(\"package\")" in home
    assert "launchIntent(context, packageName) == null" in apps
    assert "shouldPruneUserPins" in java
