"""Shizuku Next install signer check, reapply script, and floor keep."""

from __future__ import annotations

import hashlib
import json
import stat
from pathlib import Path

import pytest

from cleanyourtablet.cli import main
from cleanyourtablet.floor import build_floor
from cleanyourtablet.paths import lists_dir, profiles_dir
from cleanyourtablet.plan import plan_appliance, plan_standard
from cleanyourtablet.schema import load_list, load_profile
from cleanyourtablet.shizuku import (
    SHIZUKU_PACKAGE,
    SignerMismatch,
    assert_signer_compatible,
    generate_reapply_script,
    last_applied_packages,
)


ROOT = Path(__file__).resolve().parents[1]
MOCK = Path(__file__).resolve().parent / "mock_adb.py"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "mock_device.json"

NEXT_SIGNER = "aa" * 32
OTHER_SIGNER = "bb" * 32


def _prepare(tmp_path: Path, monkeypatch, extra: dict | None = None) -> Path:
    state = tmp_path / "state.json"
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    if extra:
        data.update(extra)
        if "packages" in extra:
            data["packages"] = extra["packages"]
    state.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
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


def test_assert_signer_compatible_allows_same_or_missing_install():
    assert_signer_compatible(None, NEXT_SIGNER)
    assert_signer_compatible(NEXT_SIGNER, NEXT_SIGNER)
    assert_signer_compatible(NEXT_SIGNER.upper(), NEXT_SIGNER)


def test_assert_signer_compatible_refuses_different_signer():
    with pytest.raises(SignerMismatch, match="different signing key"):
        assert_signer_compatible(OTHER_SIGNER, NEXT_SIGNER)
    with pytest.raises(SignerMismatch, match="Uninstall"):
        assert_signer_compatible(OTHER_SIGNER, NEXT_SIGNER)


def test_install_refuses_other_shizuku_signer(tmp_path, monkeypatch, capsys):
    _prepare(
        tmp_path,
        monkeypatch,
        extra={
            "packages": json.loads(FIXTURE.read_text(encoding="utf-8"))["packages"]
            + [SHIZUKU_PACKAGE],
            "third": json.loads(FIXTURE.read_text(encoding="utf-8"))["third"] + [SHIZUKU_PACKAGE],
            "shizuku": {
                "installed": True,
                "version": "13.5.4",
                "signer_sha256": OTHER_SIGNER,
                "server_running": False,
                "granted": [],
            },
        },
    )
    apk = tmp_path / "shizuku-next.apk"
    apk.write_bytes(b"fake-apk")

    def fake_fetch(dest_dir: Path):
        target = dest_dir / "shizuku-next.apk"
        target.write_bytes(apk.read_bytes())
        return {
            "version": "v14.0.48-next",
            "apk_path": target,
            "sha256": hashlib.sha256(apk.read_bytes()).hexdigest(),
            "signer_sha256": NEXT_SIGNER,
        }

    monkeypatch.setattr("cleanyourtablet.shizuku.fetch_latest_release", fake_fetch)
    monkeypatch.setattr("cleanyourtablet.shizuku.read_installed_signer", lambda adb: OTHER_SIGNER)
    code = main(["shizuku", "install", "--yes"])
    captured = capsys.readouterr()
    text = captured.out + captured.err
    assert code != 0
    assert "different signing key" in text
    assert "Uninstall" in text
    state = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
    assert state["shizuku"]["signer_sha256"] == OTHER_SIGNER
    assert "install" not in state.get("adb_log", [])


def test_install_dry_run_does_not_install(tmp_path, monkeypatch, capsys):
    state_path = _prepare(tmp_path, monkeypatch)
    apk = tmp_path / "shizuku-next.apk"
    apk.write_bytes(b"fake-apk")

    def fake_fetch(dest_dir: Path):
        target = dest_dir / "shizuku-next.apk"
        target.write_bytes(apk.read_bytes())
        return {
            "version": "v14.0.48-next",
            "apk_path": target,
            "sha256": hashlib.sha256(apk.read_bytes()).hexdigest(),
            "signer_sha256": NEXT_SIGNER,
        }

    monkeypatch.setattr("cleanyourtablet.shizuku.fetch_latest_release", fake_fetch)
    monkeypatch.setattr("cleanyourtablet.shizuku.read_installed_signer", lambda adb: None)
    assert main(["shizuku", "install"]) == 0
    out = capsys.readouterr().out
    assert "v14.0.48-next" in out
    assert "Dry-run" in out
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert SHIZUKU_PACKAGE not in state["packages"]


def test_reapply_script_only_disables_listed_packages():
    packages = ["com.example.bloat", "com.example.ads"]
    script = generate_reapply_script(packages)
    assert "pm disable-user --user 0" in script
    assert "/sdcard/CleanYourTablet/reapply.log" in script
    for package in packages:
        assert package in script
    assert "com.example.keepme" not in script
    allow_block = script.split("cat > \"$LIST\" <<'EOF'\n", 1)[1].split("\nEOF", 1)[0]
    assert "moe.shizuku.privileged.api" not in allow_block
    assert allow_block.splitlines() == packages
    # The script must refuse to disable a package that is not on the list.
    assert "reapply.list" in script or "PACKAGES=" in script


def test_reapply_script_is_idempotent_and_rejects_unsafe_names():
    script = generate_reapply_script(["com.example.bloat"])
    lowered = script.lower()
    assert "already" in lowered or "disabled" in lowered
    assert "enabled" in lowered
    with pytest.raises(ValueError):
        generate_reapply_script(["com.example.bloat; reboot"])
    with pytest.raises(ValueError):
        generate_reapply_script(["../etc/passwd"])
    again = generate_reapply_script(["com.example.bloat"])
    assert again == script


def test_last_applied_packages_reads_backup_record(tmp_path, monkeypatch):
    backup = tmp_path / "backup" / "stamp-serial"
    backup.mkdir(parents=True)
    record = {
        "disabled_by_cmt": ["com.example.bloat", "com.example.ads"],
        "actions": {"com.example.bloat": "disable", "com.example.ads": "disable"},
    }
    (backup / "record.json").write_text(json.dumps(record) + "\n", encoding="utf-8")
    (tmp_path / "backup" / "latest").write_text(str(backup) + "\n", encoding="utf-8")
    monkeypatch.setenv("CMT_BACKUP_DIR", str(tmp_path / "backup"))
    assert last_applied_packages() == ["com.example.bloat", "com.example.ads"]


def test_floor_and_appliance_keep_shizuku_next():
    floor = build_floor()
    assert floor.is_protected(SHIZUKU_PACKAGE)
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    installed = {package: "enabled" for package in fixture["packages"]}
    installed[SHIZUKU_PACKAGE] = "enabled"
    model = load_list(lists_dir() / "lenovo-idea-tab.json")
    standard = plan_standard(installed, model)
    assert SHIZUKU_PACKAGE not in standard.disable_ids()
    profile = load_profile(profiles_dir() / "kimi-appliance.json")
    appliance = plan_appliance(
        installed,
        profile,
        model,
        user_packages=set(fixture["third"]) | {SHIZUKU_PACKAGE},
        include_advanced=True,
    )
    assert SHIZUKU_PACKAGE not in appliance.disable_ids()
    kept = {item.package: item.reason for item in appliance.keep}
    assert SHIZUKU_PACKAGE in kept
