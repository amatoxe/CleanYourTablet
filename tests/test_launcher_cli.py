"""Launcher CLI commands against the mocked adb."""

from __future__ import annotations

import json
import shutil
import stat
from pathlib import Path

from cleanyourtablet.cli import main
from cleanyourtablet.launcher import LAUNCHER_COMPONENT, parse_home_component

ROOT = Path(__file__).resolve().parents[1]
MOCK = Path(__file__).resolve().parent / "mock_adb.py"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "mock_tb373fu.json"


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
    apk = tmp_path / "cleanyourtablet-launcher.apk"
    apk.write_bytes(b"fake-launcher-apk")
    monkeypatch.setattr("cleanyourtablet.launcher.find_built_apk", lambda: apk)
    return state


def test_parse_home_component_from_brief_output():
    text = (
        "priority=0 preferredOrder=0 match=0x108000 specificIndex=-1 isDefault=true\n"
        "com.zui.launcher/.Launcher\n"
    )
    assert parse_home_component(text) == "com.zui.launcher/.Launcher"


def test_install_dry_run_prints_current_home(tmp_path, monkeypatch, capsys):
    _prepare(tmp_path, monkeypatch)
    assert main(["launcher", "install"]) == 0
    out = capsys.readouterr().out
    assert "Current home:" in out
    assert "com.zui.launcher" in out
    assert "Dry-run" in out
    state = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
    assert "com.cleanyourtablet.home" not in state["packages"]
    assert state["roles"]["android.app.role.HOME"] == ["com.zui.launcher"]


def test_install_and_restore_home(tmp_path, monkeypatch, capsys):
    state_path = _prepare(tmp_path, monkeypatch)
    assert main(["launcher", "install", "--yes"]) == 0
    out = capsys.readouterr().out
    assert "Current home:" in out
    assert "com.zui.launcher" in out
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert "com.cleanyourtablet.home" in state["packages"]
    assert "com.zui.launcher" in state["packages"]
    assert "com.zui.launcher" not in state["disabled"]
    assert state["home_component"] == LAUNCHER_COMPONENT
    record = json.loads((tmp_path / "backup" / "launcher-home.json").read_text(encoding="utf-8"))
    assert "com.zui.launcher" in record["previous_home"]

    assert main(["launcher", "restore-home"]) == 0
    dry = capsys.readouterr().out
    assert "Dry-run" in dry
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert state["home_component"] == LAUNCHER_COMPONENT

    assert main(["launcher", "restore-home", "--yes"]) == 0
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert "com.zui.launcher" in state["home_component"]
    assert "com.zui.launcher" not in state["disabled"]


def test_push_config_skips_missing_packages(tmp_path, monkeypatch, capsys):
    state_path = _prepare(tmp_path, monkeypatch)
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["packages"] = [pkg for pkg in state["packages"] if pkg != "com.moonshot.kimichat"]
    state_path.write_text(json.dumps(state), encoding="utf-8")
    assert main(["launcher", "push-config"]) == 0
    out = capsys.readouterr().out
    assert "Dry-run" in out
    assert "com.moonshot.kimichat" in out
    assert "Skipped" in out
    assert main(["launcher", "push-config", "--yes"]) == 0
    pushed = json.loads(state_path.read_text(encoding="utf-8"))
    uri = "content://com.cleanyourtablet.home.config/config.json"
    assert uri in pushed.get("files", {})
    payload = json.loads(pushed["files"][uri])
    assert payload["pinned"][0] == "com.moonshot.kimiclaw"
    assert "com.zui.camera" in payload["pinned"]


def test_build_is_dry_run_by_default(capsys):
    assert main(["launcher", "build"]) == 0
    out = capsys.readouterr().out
    assert "Dry-run" in out
    assert "assembleRelease" in out
