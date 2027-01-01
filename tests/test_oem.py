import json
from pathlib import Path

from cleanyourtablet.adb import DeviceInfo
from cleanyourtablet.device import detect
from cleanyourtablet.floor import build_floor
from cleanyourtablet.paths import lists_dir
from cleanyourtablet.plan import plan_appliance, plan_standard
from cleanyourtablet.schema import load_list
from cleanyourtablet.cli import main

ROOT = Path(__file__).resolve().parents[1]
MOCK = Path(__file__).resolve().parent / "mock_adb.py"


def _info(**kwargs) -> DeviceInfo:
    base = dict(
        serial="mock",
        model="",
        product="",
        device="",
        android="16",
        sdk="36",
        fingerprint="",
    )
    base.update(kwargs)
    return DeviceInfo(**base)


def test_probe_matches_popular_models():
    cases = {
        "SM-X110": "samsung-galaxy-tab-a9",
        "SM-X210": "samsung-galaxy-tab-a9-plus",
        "SM-X133": "samsung-galaxy-tab-a11",
        "SM-X230": "samsung-galaxy-tab-a11-plus",
        "SM-X400": "samsung-galaxy-tab-s10-lite",
        "TB336FU": "lenovo-idea-tab",
        "24075RP89G": "xiaomi-redmi-pad-se-8-7",
        "25040RP0AG": "xiaomi-redmi-pad-2",
        "KFTUWI": "amazon-fire-hd-10",
        "KFRAPWI": "amazon-fire-hd-8",
    }
    for model, expected in cases.items():
        detected = detect(_info(model=model, brand=""))
        assert detected.list_name == expected


def test_samsung_floor_keeps_launcher_knox_and_account():
    floor = build_floor(oem="samsung")
    for package in (
        "com.sec.android.app.launcher",
        "com.samsung.android.kgclient",
        "com.samsung.android.knox.attestation",
        "com.osp.app.signin",
        "com.wssyncmldm",
        "com.samsung.android.honeyboard",
        "com.android.settings",
    ):
        assert floor.is_protected(package)
    assert floor.is_protected("com.samsung.android.knox.container")


def test_xiaomi_floor_keeps_security_stack_and_launcher():
    floor = build_floor(oem="xiaomi")
    for package in (
        "com.miui.home",
        "com.miui.securitycenter",
        "com.miui.securitycore",
        "com.lbe.security.miui",
        "com.xiaomi.account",
        "com.android.updater",
        "com.miui.powerkeeper",
    ):
        assert floor.is_protected(package)
    assert not floor.is_protected("com.miui.analytics")


def test_lenovo_oem_floor_still_keeps_zui_launcher():
    floor = build_floor(oem="lenovo")
    assert floor.is_protected("com.zui.launcher")
    assert floor.is_protected("com.lenovo.ota")


def test_samsung_standard_plan_uses_one_ui_floor():
    model = load_list(lists_dir() / "samsung-galaxy-tab-a11-plus.json")
    installed = {
        "com.sec.android.app.launcher": "enabled",
        "com.samsung.android.kgclient": "enabled",
        "com.samsung.android.app.spage": "enabled",
        "com.android.settings": "enabled",
    }
    plan = plan_standard(installed, model, oem="samsung")
    assert "com.samsung.android.app.spage" in plan.disable_ids()
    assert "com.sec.android.app.launcher" not in plan.disable_ids()
    assert "com.samsung.android.kgclient" not in plan.disable_ids()


def test_xiaomi_appliance_plan_keeps_security_center():
    from cleanyourtablet.paths import profiles_dir
    from cleanyourtablet.schema import load_profile

    profile = load_profile(profiles_dir() / "kimi-appliance.json")
    installed = {
        "com.miui.home": "enabled",
        "com.miui.securitycenter": "enabled",
        "com.miui.analytics": "enabled",
        "com.moonshot.kimichat": "enabled",
        "com.android.settings": "enabled",
    }
    plan = plan_appliance(installed, profile, oem="xiaomi", method="uninstall-fallback", include_advanced=True)
    assert "com.miui.analytics" in plan.disable_ids()
    assert "com.miui.securitycenter" not in plan.disable_ids()
    assert "com.miui.home" not in plan.disable_ids()


def test_every_model_list_parses():
    for path in sorted(lists_dir().glob("*.json")):
        if path.stem in {"floor", "devices", "keep-groups"}:
            continue
        model = load_list(path)
        assert model.packages
        for entry in model.packages:
            assert entry.safety_source
            assert entry.confidence in {"high", "medium", "low"}
            assert entry.confidence_source


def _prepare(tmp_path: Path, monkeypatch, fixture: str) -> Path:
    import shutil
    import stat

    state = tmp_path / "state.json"
    shutil.copy(Path(__file__).parent / "fixtures" / fixture, state)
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


def test_samsung_probe_and_disable(tmp_path, monkeypatch, capsys):
    state = _prepare(tmp_path, monkeypatch, "mock_samsung.json")
    assert main(["probe"]) == 0
    out = capsys.readouterr().out
    assert "samsung-galaxy-tab-a11-plus" in out
    assert "oneui" in out
    assert main(["apply", "--mode", "standard", "--yes"]) == 0
    data = json.loads(state.read_text(encoding="utf-8"))
    assert "com.samsung.android.app.spage" in data["disabled"]
    assert "com.sec.android.app.launcher" not in data["disabled"]
    assert "com.samsung.android.kgclient" not in data["disabled"]
    assert main(["restore", "--yes"]) == 0
    data = json.loads(state.read_text(encoding="utf-8"))
    assert "com.samsung.android.app.spage" not in data["disabled"]


def test_hyperos_uninstall_fallback_and_restore(tmp_path, monkeypatch, capsys):
    state = _prepare(tmp_path, monkeypatch, "mock_hyperos.json")
    assert main(["probe"]) == 0
    out = capsys.readouterr().out
    assert "xiaomi-redmi-pad-2" in out
    assert "uninstall-fallback" in out
    assert main(["apply", "--mode", "standard"]) == 0
    plan = capsys.readouterr().out
    assert "uninstall -k --user 0" in plan
    assert main(["apply", "--mode", "standard", "--yes"]) == 0
    data = json.loads(state.read_text(encoding="utf-8"))
    assert "com.miui.analytics" in data["uninstalled"]
    assert "com.miui.analytics" not in data["packages"]
    assert "com.miui.securitycenter" in data["packages"]
    assert "com.miui.home" in data["packages"]
    backup = next((tmp_path / "backup").glob("*/record.json"))
    record = json.loads(backup.read_text(encoding="utf-8"))
    assert record["actions"]["com.miui.analytics"] == "uninstall"
    restore_sh = (backup.parent / "restore.sh").read_text(encoding="utf-8")
    assert "install-existing --user 0 com.miui.analytics" in restore_sh
    capsys.readouterr()
    assert main(["restore", "--yes"]) == 0
    data = json.loads(state.read_text(encoding="utf-8"))
    assert "com.miui.analytics" in data["packages"]
    assert "com.miui.analytics" not in data.get("uninstalled", [])


def test_fire_probe_refuses(tmp_path, monkeypatch, capsys):
    _prepare(tmp_path, monkeypatch, "mock_fire.json")
    assert main(["probe"]) == 2
    captured = capsys.readouterr()
    assert "Fire OS is not supported" in captured.out or "Fire OS is not supported" in captured.err
    assert main(["apply", "--mode", "standard", "--yes"]) == 2
    assert main(["discover"]) == 2


def test_hyperos4_probe_refuses_apply(tmp_path, monkeypatch, capsys):
    state = _prepare(tmp_path, monkeypatch, "mock_hyperos4.json")
    assert main(["probe"]) == 2
    captured = capsys.readouterr()
    assert "HyperOS 4" in captured.out or "HyperOS 4" in captured.err
    assert main(["apply", "--mode", "standard", "--yes"]) == 2
    data = json.loads(state.read_text(encoding="utf-8"))
    assert "com.miui.analytics" in data["packages"]
