"""Home back, Home intent, and drawer pin labels."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "launcher" / "app" / "src" / "main" / "java" / "com" / "cleanyourtablet" / "home" / "HomeActivity.java"
MANIFEST = ROOT / "launcher" / "app" / "src" / "main" / "AndroidManifest.xml"
THEME = ROOT / "launcher" / "app" / "src" / "main" / "res" / "values" / "styles.xml"
THEME_V31 = ROOT / "launcher" / "app" / "src" / "main" / "res" / "values-v31" / "styles.xml"


def test_back_uses_predictive_callback_and_does_not_finish():
    text = HOME.read_text(encoding="utf-8")
    back = (ROOT / "launcher" / "app" / "src" / "main" / "java" / "com" / "cleanyourtablet" / "home" / "BackCompat.java").read_text(encoding="utf-8")
    assert "OnBackInvokedDispatcher.PRIORITY_DEFAULT" in back
    assert "registerOnBackInvokedCallback" in back
    assert "handleBack()" in text
    assert "finish()" not in text
    manifest = MANIFEST.read_text(encoding="utf-8")
    assert 'android:enableOnBackInvokedCallback="true"' in manifest


def test_home_intent_closes_drawer_and_cancels_move():
    text = HOME.read_text(encoding="utf-8")
    assert "onNewIntent" in text
    assert "returnToHomeSurface()" in text
    assert "CATEGORY_HOME" in text
    assert "homeScroller.scrollTo(0, 0)" in text


def test_drawer_pin_action_depends_on_whether_app_is_pinned():
    text = HOME.read_text(encoding="utf-8")
    assert "isOnHome(entry.packageName)" in text
    assert "R.string.remove_from_home" in text
    assert "R.string.add_to_home" in text
    assert "refreshAfterPinChange()" in text


def test_window_and_splash_background_are_dark():
    theme = THEME.read_text(encoding="utf-8")
    splash = THEME_V31.read_text(encoding="utf-8")
    assert "@color/home_bg" in theme
    assert "windowSplashScreenBackground" in splash
    assert "@color/home_bg" in splash
