"""Build, install, restore, and configure the CleanYourTablet home launcher."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from cleanyourtablet.adb import Adb, AdbError
from cleanyourtablet.floor import build_floor
from cleanyourtablet.launcher_config import default_config_path, launcher_dir, load_config
from cleanyourtablet.paths import backup_dir
from cleanyourtablet.schema import SchemaError

LAUNCHER_PACKAGE = "com.cleanyourtablet.home"
LAUNCHER_ACTIVITY = "com.cleanyourtablet.home.HomeActivity"
LAUNCHER_COMPONENT = f"{LAUNCHER_PACKAGE}/{LAUNCHER_ACTIVITY}"
CONFIG_URI = f"content://{LAUNCHER_PACKAGE}.config/config.json"
STOCK_LAUNCHERS = (
    "com.zui.launcher",
    "com.sec.android.app.launcher",
    "com.miui.home",
    "com.android.launcher3",
    "com.google.android.apps.nexuslauncher",
    "com.amazon.firelauncher",
)
HOME_RECORD = "launcher-home.json"


class LauncherError(RuntimeError):
    pass


def apk_path(release: bool = True) -> Path:
    kind = "release" if release else "debug"
    name = "app-release.apk" if release else "app-debug.apk"
    return launcher_dir() / "app" / "build" / "outputs" / "apk" / kind / name


def home_record_path() -> Path:
    return backup_dir() / HOME_RECORD


def parse_home_component(output: str) -> str:
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    for line in reversed(lines):
        if "/" in line and " " not in line and not line.startswith("priority="):
            return line
        if "/" in line:
            token = line.split()[-1]
            if "/" in token:
                return token
    raise LauncherError(f"Could not read the current home activity from:\n{output.strip() or '(empty)'}")


def current_home(adb: Adb) -> str:
    output = adb.shell(
        "cmd package resolve-activity --brief -a android.intent.action.MAIN "
        "-c android.intent.category.HOME"
    )
    return parse_home_component(output)


def stock_launchers_on_device(adb: Adb) -> list[str]:
    installed = set(adb.list_packages())
    disabled = set(adb.list_packages("-d"))
    found = []
    for package in STOCK_LAUNCHERS:
        if package in installed or package in disabled:
            found.append(package)
    floor = build_floor()
    for package in sorted(floor.packages):
        if "launcher" in package and package not in found and (package in installed or package in disabled):
            found.append(package)
    return found


def assert_stock_launchers_kept(adb: Adb) -> None:
    """Keep the stock launcher installed and enabled as a fallback."""
    disabled = set(adb.list_packages("-d"))
    installed = set(adb.list_packages()) | disabled
    missing = []
    for package in stock_launchers_on_device(adb):
        if package not in installed:
            missing.append(package)
        elif package in disabled:
            missing.append(package)
    if missing:
        names = ", ".join(missing)
        raise LauncherError(
            f"Stock launcher fallback is missing or disabled: {names}. "
            "Re-enable it before changing the default home."
        )


def restore_disabled_stock(adb: Adb, yes: bool) -> list[str]:
    disabled = set(adb.list_packages("-d"))
    restored = []
    for package in stock_launchers_on_device(adb):
        if package in disabled:
            restored.append(package)
            if yes:
                adb.enable(package)
    return restored


def save_home_record(component: str) -> Path:
    path = home_record_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"previous_home": component, "launcher": LAUNCHER_COMPONENT}
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def load_home_record() -> dict:
    path = home_record_path()
    if not path.is_file():
        raise LauncherError(
            f"No saved home activity at {path}. Run `cyt launcher install --yes` first, "
            "or pass the stock component to `cmd package set-home-activity` yourself."
        )
    return json.loads(path.read_text(encoding="utf-8"))


def find_built_apk() -> Path:
    release = apk_path(True)
    debug = apk_path(False)
    if release.is_file():
        return release
    if debug.is_file():
        return debug
    raise LauncherError(
        "No launcher APK found. Run `cyt launcher build` first. "
        f"Expected {release} or {debug}."
    )


def cmd_build(args) -> int:
    root = launcher_dir()
    wrapper = root / "gradlew"
    if not wrapper.is_file():
        raise LauncherError(f"Gradle wrapper missing: {wrapper}")
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    local = root / "local.properties"
    if sdk and not local.is_file():
        local.write_text(f"sdk.dir={sdk}\n", encoding="utf-8")
    command = [str(wrapper), "assembleRelease", "--quiet"]
    print("Building the launcher with Gradle:")
    print(" ", " ".join(command))
    if not getattr(args, "yes", False):
        print("\nDry-run. Re-run with --yes to build the APK.")
        return 0
    env = os.environ.copy()
    if sdk:
        env.setdefault("ANDROID_HOME", sdk)
        env.setdefault("ANDROID_SDK_ROOT", sdk)
    proc = subprocess.run(command, cwd=root, env=env, check=False)
    if proc.returncode != 0:
        raise LauncherError(f"Gradle assembleRelease failed with exit {proc.returncode}")
    built = apk_path(True)
    if not built.is_file():
        built = apk_path(False)
    if not built.is_file():
        raise LauncherError("Gradle finished but no APK was produced.")
    print(f"Built {built} ({built.stat().st_size} bytes)")
    return 0


def cmd_install(adb: Adb, yes: bool) -> int:
    adb.ensure_device()
    previous = current_home(adb)
    print(f"Current home: {previous}")
    apk = None
    try:
        apk = find_built_apk()
        print(f"APK: {apk}")
    except LauncherError as exc:
        print(str(exc))
    print(f"Would install {LAUNCHER_PACKAGE} and set home to {LAUNCHER_COMPONENT}")
    print("Stock launcher stays installed and enabled as a fallback.")
    disabled_stock = restore_disabled_stock(adb, yes=False)
    if disabled_stock:
        print("Would re-enable stock launcher packages:")
        for package in disabled_stock:
            print(f"  - {package}")
    if not yes:
        print("\nDry-run. Re-run with --yes to install and change the default home.")
        return 0
    if apk is None:
        raise LauncherError("No launcher APK to install. Run `cyt launcher build --yes` first.")
    restore_disabled_stock(adb, yes=True)
    assert_stock_launchers_kept(adb)
    print(adb.install(str(apk)).strip())
    save_home_record(previous)
    print(adb.shell(f"cmd package set-home-activity --user 0 {LAUNCHER_COMPONENT}").strip())
    assert_stock_launchers_kept(adb)
    now = current_home(adb)
    print(f"Default home is now {now}")
    print(f"Restore the previous home with: cyt launcher restore-home --yes")
    print(f"Previous home saved: {previous}")
    return 0


def cmd_restore_home(adb: Adb, yes: bool) -> int:
    adb.ensure_device()
    current = current_home(adb)
    print(f"Current home: {current}")
    record = load_home_record()
    previous = record.get("previous_home")
    if not previous:
        raise LauncherError("Saved home record has no previous_home component.")
    print(f"Would restore home to {previous}")
    print("Stock launcher stays installed and enabled.")
    if not yes:
        print("\nDry-run. Re-run with --yes to restore the previous home.")
        return 0
    restore_disabled_stock(adb, yes=True)
    assert_stock_launchers_kept(adb)
    print(adb.shell(f"cmd package set-home-activity --user 0 {previous}").strip())
    now = current_home(adb)
    print(f"Default home is now {now}")
    return 0


def cmd_push_config(adb: Adb, config_path: Path | None, yes: bool) -> int:
    adb.ensure_device()
    path = config_path or default_config_path()
    config = load_config(path)
    installed = set(adb.list_packages())
    visible = config.present(installed)
    print(f"Config: {path}")
    print(f"Theme: {config.theme}")
    print("Pinned (missing packages skipped):")
    for package in visible.pinned:
        print(f"  - {package}")
    skipped = [package for package in config.pinned + config.dock if package not in installed]
    skipped.extend(chip.package for chip in config.status if chip.package not in installed)
    if skipped:
        print("Skipped, not installed:")
        for package in skipped:
            print(f"  - {package}")
    print("Dock:")
    for package in visible.dock:
        print(f"  - {package}")
    print("Status chips (missing packages skipped):")
    if not visible.status:
        print("  (none; the strip stays hidden)")
    for chip in visible.status:
        print(f"  - {chip.label} ({chip.kind}) {chip.package}")
    print(f"Would write {CONFIG_URI}")
    if not yes:
        print("\nDry-run. Re-run with --yes to push the config.")
        return 0
    remote = "/data/local/tmp/cyt-launcher-config.json"
    adb.push(str(path), remote)
    # Same content-provider write CleanYourTV uses for themes.
    output = adb.content_write(CONFIG_URI, path)
    if output.strip():
        print(output.strip())
    adb.shell(f"am force-stop {LAUNCHER_PACKAGE}")
    print("Pushed launcher config. Home will reload the new pins.")
    return 0


def refuse_disable_stock_while_cyt_home(adb: Adb, package: str) -> None:
    if package not in STOCK_LAUNCHERS and "launcher" not in package:
        return
    try:
        home = current_home(adb)
    except (AdbError, LauncherError):
        return
    if home.startswith(LAUNCHER_PACKAGE) and package in set(stock_launchers_on_device(adb)):
        raise SchemaError(
            f"Refusing to disable {package} while {LAUNCHER_COMPONENT} is the default home. "
            "The stock launcher must stay enabled as a fallback."
        )


def cmd_launcher(args) -> int:
    action = args.launcher_command
    if action == "build":
        return cmd_build(args)
    adb = Adb(serial=getattr(args, "serial", None))
    if action == "install":
        return cmd_install(adb, yes=bool(args.yes))
    if action == "restore-home":
        return cmd_restore_home(adb, yes=bool(args.yes))
    if action == "push-config":
        path = Path(args.config) if getattr(args, "config", None) else None
        return cmd_push_config(adb, path, yes=bool(args.yes))
    raise SchemaError(f"Unknown launcher command: {action}")
