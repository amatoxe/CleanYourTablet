"""Status chips hide when their package is missing, and the strip can collapse."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "launcher" / "app" / "src" / "main" / "java" / "com" / "cleanyourtablet" / "home" / "HomeActivity.java"
APPS = ROOT / "launcher" / "app" / "src" / "main" / "java" / "com" / "cleanyourtablet" / "home" / "Apps.java"


def test_home_hides_missing_chips_and_listens_for_package_changes():
    text = HOME.read_text(encoding="utf-8")
    assert "Apps.available" in text
    assert "statusRow.setVisibility(shown == 0 ? View.GONE : View.VISIBLE)" in text
    assert "ACTION_PACKAGE_ADDED" in text
    assert "ACTION_PACKAGE_REMOVED" in text
    assert "ACTION_PACKAGE_CHANGED" in text
    assert "bindStatus()" in text


def test_tiles_skip_disabled_packages():
    text = APPS.read_text(encoding="utf-8")
    assert "static boolean available" in text
    assert "COMPONENT_ENABLED_STATE_DISABLED" in text
    assert "available(context, packageName)" in text
