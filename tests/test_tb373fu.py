"""TB373FU mapping, safer appliance rules, live roles, and discover hints."""

from __future__ import annotations

import json
import shutil
import stat
from pathlib import Path

from cleanyourtablet.adb import DeviceInfo
from cleanyourtablet.cli import build_parser, main
from cleanyourtablet.device import detect
from cleanyourtablet.floor import build_floor
from cleanyourtablet.live import LiveRoles, PackageFacts, parse_component_packages
from cleanyourtablet.paths import lists_dir, profiles_dir
from cleanyourtablet.plan import plan_appliance, plan_standard
from cleanyourtablet.schema import load_list, load_profile

ROOT = Path(__file__).resolve().parents[1]
MOCK = Path(__file__).resolve().parent / "mock_adb.py"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "mock_tb373fu.json"


def _fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _installed() -> dict[str, str]:
    data = _fixture()
    disabled = set(data["disabled"])
    return {package: ("disabled" if package in disabled else "enabled") for package in data["packages"]}


def _facts() -> dict[str, PackageFacts]:
    facts = {}
    for package, raw in _fixture()["package_meta"].items():
        facts[package] = PackageFacts(
            package=package,
            partition=raw.get("partition", ""),
            persistent=bool(raw.get("persistent")),
            shared_uid=raw.get("shared_uid", ""),
            user_id=int(raw.get("user_id") or 0),
            code_path=raw.get("code_path", ""),
        )
    return facts


def _roles() -> LiveRoles:
    data = _fixture()
    settings = data["settings"]
    roles = data["roles"]
    return LiveRoles(
        home=set(roles["android.app.role.HOME"]),
        browsers=set(roles["android.app.role.BROWSER"]),
        assistants=set(roles["android.app.role.ASSISTANT"]),
        dialers=set(roles["android.app.role.DIALER"]),
        sms=set(roles["android.app.role.SMS"]),
        ime=parse_component_packages(settings["secure.default_input_method"]),
        tts=parse_component_packages(settings["secure.tts_default_synth"]),
        accessibility=parse_component_packages(settings["secure.enabled_accessibility_services"]),
        notification_listeners=parse_component_packages(settings["secure.enabled_notification_listeners"]),
        device_admins=set(data.get("device_admins") or []),
        vpn=set(data.get("vpn_packages") or []),
    )


def _prepare(tmp_path: Path, monkeypatch) -> Path:
    state = tmp_path / "state.json"
    shutil.copy(FIXTURE, state)
    wrapper = tmp_path / "adb"
    wrapper.write_text(f"#!/bin/sh\nexec python3 {MOCK} \"$@\"\n", encoding="utf-8")
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("CMT_ADB", str(wrapper))
    monkeypatch.setenv("CMT_MOCK_STATE", str(state))
    monkeypatch.setenv("CMT_ROOT", str(ROOT))
    monkeypatch.setenv("CMT_BACKUP_DIR", str(tmp_path / "backup"))
    monkeypatch.delenv("CMT_SERIAL", raising=False)
    monkeypatch.delenv("ANDROID_SERIAL", raising=False)
    return state


def test_tb373fu_maps_to_idea_tab_pro_list():
    detected = detect(
        DeviceInfo(
            serial="mock",
            model="TB373FU",
            product="TB373FU",
            device="TB373FU",
            android="16",
            sdk="36",
            fingerprint="Lenovo/TB373FU",
            brand="Lenovo",
            manufacturer="LENOVO",
            zui="17.5",
        )
    )
    assert detected.list_name == "lenovo-idea-tab-pro"
    assert detected.support == "supported"
    model = load_list(lists_dir() / "lenovo-idea-tab-pro.json")
    assert "TB373FU" in model.model_numbers
    confirmed = [entry for entry in model.packages if entry.confidence == "high"]
    assert confirmed
    assert all("TB373FU" in entry.confidence_source for entry in confirmed)


def test_probe_prints_zui_version_and_matches_pro_list(tmp_path, monkeypatch, capsys):
    _prepare(tmp_path, monkeypatch)
    assert main(["probe"]) == 0
    out = capsys.readouterr().out
    assert "TB373FU" in out
    assert "lenovo-idea-tab-pro" in out
    assert "17.5" in out
    assert "zui ZUI" not in out


def test_standard_plan_matches_pro_list_without_manual_list_flag(tmp_path, monkeypatch, capsys):
    _prepare(tmp_path, monkeypatch)
    assert main(["plan", "--mode", "standard"]) == 0
    out = capsys.readouterr().out
    assert "No model list matched" not in out
    assert "com.aura.oobe.lenovo" in out
    assert "com.lenovo.ue.device" not in out.split("Would disable", 1)[-1].split("Keeping", 1)[0]


def test_rro_overlays_are_protected():
    floor = build_floor(oem="lenovo")
    for package in (
        "com.android.phone.auto_generated_characteristics_rro",
        "com.android.companiondevicemanager.auto_generated_characteristics_rro",
        "com.android.providers.telephony.auto_generated_characteristics_rro",
        "android.auto_generated_rro_product__",
    ):
        assert floor.is_protected(package), package


def test_appliance_never_disables_unsafe_even_with_include_advanced():
    profile = load_profile(profiles_dir() / "kimi-appliance.json")
    model = load_list(lists_dir() / "lenovo-idea-tab-pro.json")
    plan = plan_appliance(
        _installed(),
        profile,
        model,
        oem="lenovo",
        include_advanced=True,
        facts=_facts(),
        roles=_roles(),
    )
    assert "com.lenovo.ue.device" not in plan.disable_ids()
    assert "com.motorola.android.providers.settings" not in plan.disable_ids()
    skipped = {item.package: item.reason for item in plan.skip}
    assert "com.lenovo.ue.device" in skipped
    assert "unsafe" in skipped["com.lenovo.ue.device"].lower()


def test_appliance_skips_advanced_and_unrated_unless_flagged():
    profile = load_profile(profiles_dir() / "kimi-appliance.json")
    model = load_list(lists_dir() / "lenovo-idea-tab-pro.json")
    plan = plan_appliance(
        _installed(),
        profile,
        model,
        oem="lenovo",
        facts=_facts(),
        roles=_roles(),
    )
    assert "com.android.chrome" not in plan.disable_ids()
    assert "com.zui.camera" not in plan.disable_ids()
    assert "com.example.notes" not in plan.disable_ids()
    flagged = plan_appliance(
        _installed(),
        profile,
        model,
        oem="lenovo",
        include_advanced=True,
        facts=_facts(),
        roles=_roles(),
    )
    assert "com.example.notes" in flagged.disable_ids()
    assert "com.lenovo.ue.device" not in flagged.disable_ids()


def test_appliance_skips_live_roles_persistent_system_uid_and_apex():
    profile = load_profile(profiles_dir() / "kimi-appliance.json")
    model = load_list(lists_dir() / "lenovo-idea-tab-pro.json")
    plan = plan_appliance(
        _installed(),
        profile,
        model,
        oem="lenovo",
        facts=_facts(),
        roles=_roles(),
    )
    disabled = set(plan.disable_ids())
    assert "com.motorola.mobiledesktop" in disabled
    assert "com.zui.desktoplauncher" not in disabled
    assert "com.zui.launcher" not in disabled
    assert "com.example.a11yhelper" not in disabled
    assert "com.android.chrome" not in disabled
    assert "com.google.android.googlequicksearchbox" not in disabled
    assert "com.google.android.tts" not in disabled
    assert "com.google.android.inputmethod.latin" not in disabled
    assert "com.zui.launcher" not in disabled
    assert "com.debug.loggerui" not in disabled
    assert "com.factory.mmigroup" not in disabled
    assert "com.android.traceur" not in disabled
    assert "com.google.android.adservices.api" not in disabled
    assert "com.google.mainline.adservices" not in disabled
    assert "com.android.bluetooth" not in disabled
    assert "com.android.phone.auto_generated_characteristics_rro" not in disabled


def test_already_disabled_packages_are_reported_separately():
    profile = load_profile(profiles_dir() / "kimi-appliance.json")
    model = load_list(lists_dir() / "lenovo-idea-tab-pro.json")
    plan = plan_appliance(
        _installed(),
        profile,
        model,
        oem="lenovo",
        facts=_facts(),
        roles=_roles(),
    )
    keep_ids = {item.package for item in plan.keep}
    already = {item.package for item in plan.already_disabled}
    assert "com.android.nfc" in already
    assert "com.android.nfc" not in keep_ids
    assert "com.android.nfc" not in plan.disable_ids()


def test_profile_also_keep_and_cli_keep_and_groups():
    profile = load_profile(profiles_dir() / "kimi-appliance.json")
    model = load_list(lists_dir() / "lenovo-idea-tab-pro.json")
    plan = plan_appliance(
        _installed(),
        profile,
        model,
        oem="lenovo",
        facts=_facts(),
        roles=_roles(),
        extra_keep=["com.google.android.youtube"],
        keep_groups=["files", "browser"],
    )
    assert "com.google.android.youtube" not in plan.disable_ids()
    assert "com.google.android.apps.nbu.files" not in plan.disable_ids()
    assert "com.android.chrome" not in plan.disable_ids()


def test_passing_profile_implies_appliance_mode():
    parser = build_parser()
    plan = parser._subparsers._group_actions[0].choices["plan"]
    mode_action = next(action for action in plan._actions if action.dest == "mode")
    profile_action = next(action for action in plan._actions if action.dest == "profile")
    assert mode_action.default is None
    assert "standard" in (mode_action.help or "").lower()
    assert "implies" in (profile_action.help or "").lower()


def test_plan_help_documents_defaults(capsys):
    parser = build_parser()
    try:
        parser.parse_args(["plan", "--help"])
    except SystemExit:
        pass
    out = capsys.readouterr().out
    assert "standard" in out
    assert "--profile" in out
    assert "appliance" in out.lower()


def test_cli_profile_runs_appliance_and_reports_counts(tmp_path, monkeypatch, capsys):
    _prepare(tmp_path, monkeypatch)
    assert main(["plan", "--profile", "kimi-appliance"]) == 0
    out = capsys.readouterr().out
    assert "Mode: appliance" in out
    assert "Would disable" in out
    assert "Already disabled" in out
    disable_section = out.split("Would disable", 1)[1].split("User-installed apps", 1)[0]
    assert "com.lenovo.ue.device" not in disable_section
    assert "com.android.nfc" in out.split("Already disabled", 1)[1]


def _user_packages() -> set[str]:
    return set(_fixture().get("third") or [])


def test_appliance_disables_unkept_user_apps_and_lists_them_separately():
    profile = load_profile(profiles_dir() / "kimi-appliance.json")
    model = load_list(lists_dir() / "lenovo-idea-tab-pro.json")
    plan = plan_appliance(
        _installed(),
        profile,
        model,
        oem="lenovo",
        facts=_facts(),
        roles=_roles(),
        user_packages=_user_packages(),
        keep_groups=["browser", "camera", "voice-typing", "files"],
    )
    disabled = set(plan.disable_ids())
    user_disabled = {item.package for item in plan.user_disable}
    assert "com.example.notes" in disabled
    assert "com.example.game" in disabled
    assert "com.example.browser" in disabled
    assert "com.example.vpnclient" in disabled
    assert "com.example.a11yhelper" not in disabled
    assert user_disabled == {
        "com.example.notes",
        "com.example.game",
        "com.example.browser",
        "com.example.vpnclient",
    }
    for package in (
        "com.google.android.youtube",
        "com.google.android.gm",
        "com.google.android.apps.maps",
        "com.google.android.apps.photos",
    ):
        assert package in disabled
    assert "com.google.android.apps.nbu.files" not in disabled
    assert "com.android.chrome" not in disabled
    assert "com.google.android.googlequicksearchbox" not in disabled
    assert "com.google.android.tts" not in disabled
    assert "com.google.android.inputmethod.latin" not in disabled


def test_cli_explain_prints_keep_reasons(tmp_path, monkeypatch, capsys):
    _prepare(tmp_path, monkeypatch)
    assert main(
        [
            "plan",
            "--profile",
            "kimi-appliance",
            "--keep-group",
            "browser,camera,voice-typing,files",
            "--explain",
        ]
    ) == 0
    out = capsys.readouterr().out
    assert "Keep reasons:" in out
    assert "com.android.chrome" in out.split("Keep reasons:", 1)[1]
    assert "User-installed apps" in out
    assert "com.example.notes" in out.split("User-installed apps", 1)[1].split("Keeping", 1)[0]
    assert "com.google.android.youtube" in out.split("Would disable", 1)[1].split("User-installed apps", 1)[0]
    assert "com.google.android.apps.nbu.files" not in out.split("Would disable", 1)[1].split("Keeping", 1)[0]


def test_discover_flags_missing_profile_apps_and_confidence_hints(tmp_path, monkeypatch, capsys):
    _prepare(tmp_path, monkeypatch)
    out_path = tmp_path / "discover.json"
    assert main(["discover", "--profile", "kimi-appliance", "--out", str(out_path)]) == 0
    captured = capsys.readouterr()
    text = captured.out + captured.err
    assert "com.moonshot.kimichat" in text
    assert "not installed" in text.lower() or "missing" in text.lower()
    dumped = json.loads(out_path.read_text(encoding="utf-8"))
    assert dumped["missing_profile_apps"]
    assert dumped["list_confidence_hints"]
    assert any(row["package"] == "com.aura.oobe.lenovo" for row in dumped["list_confidence_hints"])


def test_keep_groups_file_lists_common_opt_in_groups():
    from cleanyourtablet.schema import load_keep_groups

    groups = load_keep_groups()
    for name in ("browser", "camera", "voice-typing", "files", "accessibility"):
        assert name in groups
        assert groups[name]
