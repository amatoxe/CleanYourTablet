"""The launcher Shizuku chip must use the official no-grant binder ping."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS = ROOT / "launcher" / "app" / "src" / "main" / "java" / "com" / "cleanyourtablet" / "home" / "Status.java"
MANIFEST = ROOT / "launcher" / "app" / "src" / "main" / "AndroidManifest.xml"
GRADLE = ROOT / "launcher" / "app" / "build.gradle"
JAVA_DIR = ROOT / "launcher" / "app" / "src" / "main" / "java"


def test_status_uses_official_ping_binder_not_manager_provider():
    text = STATUS.read_text(encoding="utf-8")
    assert "Shizuku.pingBinder()" in text
    assert "addBinderReceivedListenerSticky" in text
    assert "content://moe.shizuku.privileged.api.shizuku" not in text
    assert "requestPermission" not in text
    assert "checkSelfPermission" not in text


def test_manifest_declares_provider_and_never_requests_grant_ui():
    text = MANIFEST.read_text(encoding="utf-8")
    assert "rikka.shizuku.ShizukuProvider" in text
    assert "${applicationId}.shizuku" in text
    # Declaring API_V23 is what lets Shizuku Next deliver the binder.
    # The launcher still must not ask the user to grant it.
    assert "moe.shizuku.manager.permission.API_V23" in text
    java = "\n".join(path.read_text(encoding="utf-8") for path in JAVA_DIR.rglob("*.java"))
    assert "requestPermission" not in java
    assert "REQUEST_PERMISSION" not in java


def test_gradle_depends_on_official_shizuku_api():
    text = GRADLE.read_text(encoding="utf-8")
    assert "dev.rikka.shizuku:api:13.1.5" in text
    assert "dev.rikka.shizuku:provider:13.1.5" in text
