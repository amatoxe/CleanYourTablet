import json
from pathlib import Path

import pytest

from cleanyourtablet.floor import assert_plan_respects_floor, build_floor
from cleanyourtablet.paths import lists_dir, profiles_dir
from cleanyourtablet.plan import plan_appliance, plan_standard
from cleanyourtablet.schema import KeepApp, Profile, SchemaError, load_list, load_profile


FLOOR_SAMPLES = [
    "android",
    "com.android.systemui",
    "com.android.settings",
    "com.android.shell",
    "com.google.android.inputmethod.latin",
    "com.google.android.packageinstaller",
    "com.android.wifi",
    "com.zui.launcher",
    "com.lenovo.ota",
]


def _installed() -> dict[str, str]:
    fixture = json.loads(
        (Path(__file__).parent / "fixtures" / "mock_device.json").read_text(encoding="utf-8")
    )
    return {package: "enabled" for package in fixture["packages"]}


def test_standard_plan_never_disables_floor():
    model = load_list(lists_dir() / "lenovo-idea-tab.json")
    plan = plan_standard(_installed(), model)
    floor = build_floor(installed=set(_installed()))
    for package in plan.disable_ids():
        assert not floor.is_protected(package)
    for package in FLOOR_SAMPLES:
        assert package not in plan.disable_ids()


def test_appliance_plan_never_disables_floor_or_kept_apps():
    profile = load_profile(profiles_dir() / "kimi-appliance.json")
    model = load_list(lists_dir() / "lenovo-idea-tab.json")
    plan = plan_appliance(_installed(), profile, model)
    floor = build_floor(profile=profile, installed=set(_installed()))
    for package in plan.disable_ids():
        assert not floor.is_protected(package)
    for package in FLOOR_SAMPLES:
        assert package not in plan.disable_ids()
    assert "com.moonshot.kimichat" not in plan.disable_ids()
    assert "com.moonshot.kimiclaw" not in plan.disable_ids()
    assert "com.tailscale.ipn" not in plan.disable_ids()
    assert "com.google.android.webview" not in plan.disable_ids()
    assert "com.google.android.gms" not in plan.disable_ids()
    assert "com.android.vending" not in plan.disable_ids()
    assert "com.android.vpndialogs" not in plan.disable_ids()
    assert "com.google.android.youtube" in plan.disable_ids()


def test_profile_cannot_force_a_floor_package_off():
    profile = Profile(
        name="hostile",
        description="Tries to keep nothing.",
        keep=[KeepApp(package="com.example.app", name="Example", needs=[])],
    )
    installed = _installed()
    installed["com.example.app"] = "enabled"
    plan = plan_appliance(installed, profile, include_advanced=True)
    for package in FLOOR_SAMPLES:
        assert package not in plan.disable_ids()
    floor = build_floor(profile=profile, installed=set(installed))
    with pytest.raises(SchemaError, match="safety-floor"):
        assert_plan_respects_floor(["com.android.systemui"], floor)


def test_webview_stays_when_a_kept_app_needs_it():
    profile = load_profile(profiles_dir() / "kimi-appliance.json")
    floor = build_floor(profile=profile, installed=set(_installed()))
    assert floor.is_protected("com.google.android.webview")
    assert floor.is_protected("com.google.android.gms")


def test_webview_is_not_forced_when_no_kept_app_needs_it():
    profile = Profile(
        name="offline-notes",
        description="A kept app with no WebView or Play Services need.",
        keep=[KeepApp(package="com.example.notes", name="Notes", needs=[])],
    )
    floor = build_floor(profile=profile, installed={"com.example.notes", "com.google.android.webview"})
    assert not floor.is_protected("com.google.android.webview")
    assert floor.is_protected("com.android.settings")
