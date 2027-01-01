import json
import os
import shutil
import stat
from pathlib import Path

from cleanyourtablet.cli import main


ROOT = Path(__file__).resolve().parents[1]
MOCK = Path(__file__).resolve().parent / "mock_adb.py"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "mock_device.json"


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


def _disabled(state: Path) -> set[str]:
    return set(json.loads(state.read_text(encoding="utf-8"))["disabled"])


def test_discover_probe_and_dry_run(tmp_path, monkeypatch, capsys):
    _prepare(tmp_path, monkeypatch)
    assert main(["probe"]) == 0
    out = capsys.readouterr().out
    assert "TB336FU" in out
    assert main(["discover", "--out", str(tmp_path / "packages.json")]) == 0
    dumped = json.loads((tmp_path / "packages.json").read_text(encoding="utf-8"))
    assert dumped["device"]["model"] == "TB336FU"
    assert any(row["package"] == "com.lenovo.rt" for row in dumped["packages"])
    assert main(["apply", "--mode", "standard"]) == 0
    plan = capsys.readouterr().out
    assert "Dry-run" in plan
    assert "com.lenovo.rt" in plan
    disable_section = plan.split("Would disable", 1)[1].split("Keeping", 1)[0]
    assert "com.android.systemui" not in disable_section


def test_standard_apply_and_restore(tmp_path, monkeypatch, capsys):
    state = _prepare(tmp_path, monkeypatch)
    assert main(["apply", "--mode", "standard", "--yes"]) == 0
    disabled = _disabled(state)
    assert "com.lenovo.rt" in disabled
    assert "com.google.android.apps.mediahome.launcher" in disabled
    assert "com.facebook.services" in disabled
    assert "com.google.android.youtube" not in disabled
    assert "com.android.systemui" not in disabled
    assert "com.google.android.gms" not in disabled
    capsys.readouterr()
    assert main(["restore"]) == 0
    assert "Dry-run" in capsys.readouterr().out
    assert "com.lenovo.rt" in _disabled(state)
    assert main(["restore", "--yes"]) == 0
    assert "com.lenovo.rt" not in _disabled(state)
    assert "com.facebook.services" not in _disabled(state)


def test_appliance_apply_keeps_floor_and_profile_apps(tmp_path, monkeypatch):
    state = _prepare(tmp_path, monkeypatch)
    assert main(["apply", "--mode", "appliance", "--profile", "kimi-appliance", "--yes"]) == 0
    disabled = _disabled(state)
    assert "com.google.android.youtube" in disabled
    assert "com.tblenovo.center" in disabled
    assert "com.moonshot.kimichat" not in disabled
    assert "com.moonshot.kimiclaw" not in disabled
    assert "com.tailscale.ipn" not in disabled
    assert "com.android.systemui" not in disabled
    assert "com.android.settings" not in disabled
    assert "com.google.android.inputmethod.latin" not in disabled
    assert "com.google.android.webview" not in disabled
    assert "com.google.android.gms" not in disabled
    assert "com.android.vending" not in disabled
    assert "com.zui.launcher" not in disabled
    assert "com.lenovo.ota" not in disabled
    assert "com.android.wifi" not in disabled
    assert "com.android.vpndialogs" not in disabled
    assert main(["restore", "--yes"]) == 0
    assert _disabled(state) == set()
