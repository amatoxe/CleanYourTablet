import json
from pathlib import Path

import pytest

from cleanyourtablet.cli import build_parser
from cleanyourtablet.paths import lists_dir, profiles_dir
from cleanyourtablet.schema import SchemaError, load_list, load_profile


def test_cli_help_uses_cleanyourtablet_name():
    parser = build_parser()
    assert parser.prog == "cyt"
    assert "CleanYourTablet" in parser.description


def test_idea_tab_list_parses():
    model = load_list(lists_dir() / "lenovo-idea-tab.json")
    assert model.model == "lenovo-idea-tab"
    assert "TB336FU" in model.model_numbers
    assert model.packages
    ids = [entry.id for entry in model.packages]
    assert len(ids) == len(set(ids))
    for entry in model.packages:
        assert entry.safety_source
        assert entry.confidence in {"high", "medium", "low"}
        assert entry.confidence_source


def test_kimi_profile_parses():
    profile = load_profile(profiles_dir() / "kimi-appliance.json")
    packages = {app.package for app in profile.keep}
    assert packages == {
        "com.moonshot.kimichat",
        "com.moonshot.kimiclaw",
        "com.tailscale.ipn",
    }
    kimi = next(app for app in profile.keep if app.package == "com.moonshot.kimichat")
    assert "webview" in kimi.needs
    assert "play_services" in kimi.needs


def test_list_rejects_missing_safety_source(tmp_path: Path):
    raw = json.loads((lists_dir() / "lenovo-idea-tab.json").read_text(encoding="utf-8"))
    del raw["packages"][0]["safety_source"]
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(SchemaError, match="safety_source"):
        load_list(path)


def test_profile_rejects_unknown_need(tmp_path: Path):
    raw = json.loads((profiles_dir() / "kimi-appliance.json").read_text(encoding="utf-8"))
    raw["keep"][0]["needs"].append("telepathy")
    path = tmp_path / "bad-profile.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(SchemaError, match="unknown needs"):
        load_profile(path)
