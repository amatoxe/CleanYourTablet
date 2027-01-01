"""Optional Shizuku Next support: install, start, status, and on-device re-apply.

Shizuku Next (https://github.com/rushiranpise/Shizuku-Next) keeps the package
name moe.shizuku.privileged.api. Official RikkaApps Shizuku and thedjchi's
fork use a different signing key and must be uninstalled first.

The PC start command is the one Shizuku Next documents in
manager/src/main/java/moe/shizuku/manager/starter/Starter.kt:

    adb shell <nativeLibraryDir>/libshizuku.so

start.sh is not used. The starter binary can find base.apk from its own path
when --apk is omitted.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from cleanyourtablet.adb import Adb, AdbError
from cleanyourtablet.apkcert import ApkCertError, apk_signer_sha256
from cleanyourtablet.backup import latest_backup, load_record

SHIZUKU_PACKAGE = "moe.shizuku.privileged.api"
GITHUB_LATEST = "https://api.github.com/repos/rushiranpise/Shizuku-Next/releases/latest"
DEVICE_DIR = "/sdcard/CleanYourTablet"
REAPPLY_SCRIPT = f"{DEVICE_DIR}/reapply.sh"
REAPPLY_LIST = f"{DEVICE_DIR}/reapply.list"
REAPPLY_LOG = f"{DEVICE_DIR}/reapply.log"
CONFIG_PATH = "/data/user_de/0/com.android.shell/shizuku.json"
FLAG_ALLOWED = 1 << 1
PACKAGE_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$")
STARTER_SOURCE = (
    "https://github.com/rushiranpise/Shizuku-Next/blob/master/"
    "manager/src/main/java/moe/shizuku/manager/starter/Starter.kt"
)


class ShizukuError(RuntimeError):
    pass


class SignerMismatch(ShizukuError):
    pass


def assert_signer_compatible(installed_sha256: str | None, apk_sha256: str) -> None:
    if not installed_sha256:
        return
    if installed_sha256.lower() == apk_sha256.lower():
        return
    raise SignerMismatch(
        "A Shizuku build with a different signing key is already installed "
        f"({SHIZUKU_PACKAGE}). Uninstall official RikkaApps Shizuku or "
        "thedjchi's fork first, then install Shizuku Next. Shizuku Next uses "
        "its own signing key, so Android will refuse an update over those builds."
    )


def _github_headers() -> dict[str, str]:
    headers = {
        "User-Agent": "CleanYourTablet",
        "Accept": "application/vnd.github+json",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _download(url: str, dest: Path) -> None:
    request = urllib.request.Request(url, headers=_github_headers())
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            dest.write_bytes(response.read())
    except urllib.error.URLError as exc:
        raise ShizukuError(f"Download failed: {url} ({exc})") from exc


def _pick_release_apk(assets: list[dict]) -> dict:
    apks = [
        asset
        for asset in assets
        if str(asset.get("name", "")).endswith(".apk")
        and "debug" not in str(asset.get("name", "")).lower()
    ]
    if not apks:
        raise ShizukuError("The latest Shizuku Next release has no release APK.")
    for asset in apks:
        if asset.get("name") == "shizuku-next.apk":
            return asset
    return apks[0]


def fetch_latest_release(dest_dir: Path) -> dict:
    dest_dir.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(GITHUB_LATEST, headers=_github_headers())
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise ShizukuError(f"Could not read the Shizuku Next releases API: {exc}") from exc
    version = payload.get("tag_name") or payload.get("name") or ""
    if not version:
        raise ShizukuError("The Shizuku Next releases API returned no version tag.")
    asset = _pick_release_apk(payload.get("assets") or [])
    apk_path = dest_dir / asset["name"]
    _download(asset["browser_download_url"], apk_path)
    digest = hashlib.sha256(apk_path.read_bytes()).hexdigest()
    expected = str(asset.get("digest") or "")
    if expected.startswith("sha256:"):
        wanted = expected.split(":", 1)[1].lower()
        if digest != wanted:
            raise ShizukuError(
                f"SHA-256 mismatch for {asset['name']}: got {digest}, release lists {wanted}."
            )
    try:
        signer = apk_signer_sha256(apk_path)
    except ApkCertError as exc:
        raise ShizukuError(f"Could not read the APK signing certificate: {exc}") from exc
    return {
        "version": version,
        "apk_path": apk_path,
        "sha256": digest,
        "signer_sha256": signer,
        "asset": asset["name"],
        "digest_checked": expected.startswith("sha256:"),
    }


def package_installed(adb: Adb) -> bool:
    return SHIZUKU_PACKAGE in set(adb.list_packages())


def package_version(adb: Adb) -> str:
    dump = adb.shell(f"dumpsys package {SHIZUKU_PACKAGE}")
    for line in dump.splitlines():
        stripped = line.strip()
        if stripped.startswith("versionName="):
            return stripped.split("=", 1)[1].strip()
    return ""


def apk_path_on_device(adb: Adb) -> str:
    output = adb.shell(f"pm path {SHIZUKU_PACKAGE}")
    for line in output.splitlines():
        line = line.strip()
        if line.startswith("package:") and line.endswith(".apk"):
            return line.split("package:", 1)[1]
    raise ShizukuError(f"{SHIZUKU_PACKAGE} is installed but pm path returned no APK.")


def read_installed_signer(adb: Adb) -> str | None:
    if not package_installed(adb):
        return None
    remote = apk_path_on_device(adb)
    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / "installed-shizuku.apk"
        adb.pull(remote, str(local))
        try:
            return apk_signer_sha256(local)
        except ApkCertError as exc:
            raise ShizukuError(
                f"Could not read the signing certificate of the installed {SHIZUKU_PACKAGE}: {exc}"
            ) from exc


def native_starter_path(adb: Adb) -> str:
    dump = adb.shell(f"dumpsys package {SHIZUKU_PACKAGE}")
    native_dir = ""
    for line in dump.splitlines():
        stripped = line.strip()
        if stripped.startswith("nativeLibraryDir="):
            native_dir = stripped.split("=", 1)[1].strip()
            break
    if not native_dir:
        remote_apk = apk_path_on_device(adb)
        abi = adb.getprop("ro.product.cpu.abi")
        abi_dir = {
            "arm64-v8a": "arm64",
            "armeabi-v7a": "arm",
            "x86_64": "x86_64",
            "x86": "x86",
        }.get(abi, "arm64")
        native_dir = str(Path(remote_apk).parent / "lib" / abi_dir)
    starter = f"{native_dir.rstrip('/')}/libshizuku.so"
    listed = adb.shell(f"ls {starter}").strip()
    if "No such file" in listed or not listed:
        raise ShizukuError(
            f"Shizuku Next starter not found at {starter}. "
            "Open the Shizuku Next app and confirm it is installed."
        )
    return starter


def start_command(starter_path: str) -> str:
    return starter_path


def server_running(adb: Adb) -> bool:
    output = adb.shell("pidof shizuku_server").strip()
    if output and output.split()[0].isdigit():
        return True
    processes = adb.shell("ps -A")
    return "shizuku_server" in processes


def granted_apps(adb: Adb) -> list[str]:
    try:
        raw = adb.shell(f"cat {CONFIG_PATH}")
    except AdbError:
        return []
    text = raw.strip()
    if not text or "No such file" in text or "Permission denied" in text:
        return []
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return []
    granted: list[str] = []
    for entry in payload.get("packages") or []:
        flags = int(entry.get("flags") or 0)
        if flags & FLAG_ALLOWED:
            granted.extend(entry.get("packages") or [])
    return sorted(set(granted))


def last_applied_packages(backup: Path | None = None) -> list[str]:
    path = backup or latest_backup()
    record = load_record(path)
    packages = list(record.get("disabled_by_cmt") or [])
    cleaned: list[str] = []
    for package in packages:
        if not PACKAGE_NAME.match(package):
            raise ShizukuError(f"Backup contains an invalid package name: {package}")
        if package == SHIZUKU_PACKAGE:
            continue
        cleaned.append(package)
    return cleaned


def generate_reapply_script(packages: list[str]) -> str:
    cleaned: list[str] = []
    for package in packages:
        if not PACKAGE_NAME.match(package):
            raise ValueError(f"Invalid package name: {package}")
        if package == SHIZUKU_PACKAGE:
            continue
        if package not in cleaned:
            cleaned.append(package)
    allow = "\n".join(cleaned)
    lines = [
        "#!/system/bin/sh",
        "# Re-disable only packages from the last CleanYourTablet apply.",
        "# Never touches a package that is not on reapply.list.",
        f'DIR="{DEVICE_DIR}"',
        'LIST="$DIR/reapply.list"',
        f'LOG="{REAPPLY_LOG}"',
        'mkdir -p "$DIR"',
        'touch "$LOG"',
        'if [ ! -f "$LIST" ]; then',
        '  cat > "$LIST" <<\'EOF\'',
        allow,
        "EOF",
        "fi",
        'stamp() { date "+%Y-%m-%dT%H:%M:%S" 2>/dev/null || echo now; }',
        'log() { echo "$(stamp) $*" >> "$LOG"; }',
        "allowed() {",
        '  grep -qx "$1" "$LIST"',
        "}",
        "enabled() {",
        '  pm list packages -e --user 0 "$1" 2>/dev/null | grep -qx "package:$1"',
        "}",
        'log "reapply start"',
        "changed=0",
        'while IFS= read -r pkg || [ -n "$pkg" ]; do',
        '  [ -z "$pkg" ] && continue',
        '  case "$pkg" in',
        '    \\#*) continue ;;',
        "  esac",
        '  if ! allowed "$pkg"; then',
        '    log "skip $pkg (not on allow list)"',
        "    continue",
        "  fi",
        f'  if [ "$pkg" = "{SHIZUKU_PACKAGE}" ]; then',
        '    log "skip $pkg (Shizuku Next stays enabled)"',
        "    continue",
        "  fi",
        '  if ! enabled "$pkg"; then',
        '    log "already disabled or absent $pkg"',
        "    continue",
        "  fi",
        '  pm disable-user --user 0 "$pkg" >> "$LOG" 2>&1',
        '  log "disabled $pkg"',
        "  changed=$((changed + 1))",
        'done < "$LIST"',
        'log "reapply done changed=$changed"',
        "exit 0",
        "",
    ]
    return "\n".join(lines)


def generate_reapply_list(packages: list[str]) -> str:
    cleaned: list[str] = []
    for package in packages:
        if not PACKAGE_NAME.match(package):
            raise ValueError(f"Invalid package name: {package}")
        if package == SHIZUKU_PACKAGE:
            continue
        if package not in cleaned:
            cleaned.append(package)
    return "".join(f"{package}\n" for package in cleaned)


def print_status(adb: Adb) -> None:
    installed = package_installed(adb)
    print(f"package:     {SHIZUKU_PACKAGE}")
    print(f"installed:   {'yes' if installed else 'no'}")
    if not installed:
        print("version:     (not installed)")
        print("server:      stopped")
        print("granted:     (none)")
        return
    version = package_version(adb) or "(unknown)"
    print(f"version:     {version}")
    running = server_running(adb)
    print(f"server:      {'running' if running else 'stopped'}")
    granted = granted_apps(adb)
    if granted:
        print("granted:")
        for package in granted:
            print(f"  - {package}")
    else:
        print("granted:     (none)")
    print(
        "note:        any app granted Shizuku gets ADB-level power. "
        "Grant Shizuku only to apps you trust. Do not grant it to AI agent apps by default."
    )


def cmd_install(adb: Adb, yes: bool) -> int:
    adb.ensure_device()
    with tempfile.TemporaryDirectory() as tmp:
        release = fetch_latest_release(Path(tmp))
        print(f"Shizuku Next {release['version']}")
        asset_name = release.get("asset") or Path(release["apk_path"]).name
        print(f"asset:       {asset_name}")
        print(f"sha256:      {release['sha256']}")
        if release.get("digest_checked"):
            print("digest:      matched the GitHub release SHA-256")
        else:
            print("digest:      release did not publish a SHA-256; computed locally")
        print(f"signer:      {release['signer_sha256']}")
        installed_signer = read_installed_signer(adb)
        if installed_signer:
            print(f"installed:   signer {installed_signer}")
        else:
            print("installed:   no")
        assert_signer_compatible(installed_signer, release["signer_sha256"])
        print(f"Would run:   adb install -r {release['apk_path'].name}")
        if not yes:
            print("\nDry-run. Re-run with --yes to install Shizuku Next.")
            return 0
        output = adb.install(str(release["apk_path"]), replace=True)
        print(output.strip() or "Success")
        print_status(adb)
        return 0


def cmd_start(adb: Adb, yes: bool) -> int:
    adb.ensure_device()
    if not package_installed(adb):
        raise ShizukuError(
            f"{SHIZUKU_PACKAGE} is not installed. Run `cyt shizuku install --yes` first."
        )
    starter = native_starter_path(adb)
    command = start_command(starter)
    print(f"Start method: {STARTER_SOURCE}")
    print(f"Would run:    adb shell {command}")
    if not yes:
        print("\nDry-run. Re-run with --yes to start the Shizuku server.")
        print_status(adb)
        return 0
    output = adb.shell(command, timeout=60)
    if output.strip():
        print(output.strip())
    print_status(adb)
    return 0 if server_running(adb) else 1


def cmd_status(adb: Adb) -> int:
    adb.ensure_device()
    print_status(adb)
    return 0


def cmd_push_reapply(adb: Adb, yes: bool, backup: Path | None = None) -> int:
    packages = last_applied_packages(backup)
    script = generate_reapply_script(packages)
    listing = generate_reapply_list(packages)
    print(f"Last applied plan: {len(packages)} packages")
    for package in packages:
        print(f"  - {package}")
    print(f"Would write: {REAPPLY_LIST}")
    print(f"Would write: {REAPPLY_SCRIPT}")
    print("On the tablet, after Shizuku Next is running and a terminal app is granted:")
    print("  export RISH_APPLICATION_ID=<terminal.package>")
    print(f"  rish -c 'sh {REAPPLY_SCRIPT}'")
    print("After an OTA, start Shizuku Next if needed, then run the same rish command.")
    print("cyt does not grant Shizuku to any other app.")
    if not yes:
        print("\nDry-run. Re-run with --yes to push the list and script.")
        return 0
    adb.ensure_device()
    adb.shell(f"mkdir -p {DEVICE_DIR}")
    with tempfile.TemporaryDirectory() as tmp:
        local_list = Path(tmp) / "reapply.list"
        local_script = Path(tmp) / "reapply.sh"
        local_list.write_text(listing, encoding="utf-8")
        local_script.write_text(script, encoding="utf-8")
        adb.push(str(local_list), REAPPLY_LIST)
        adb.push(str(local_script), REAPPLY_SCRIPT)
    adb.shell(f"chmod 755 {REAPPLY_SCRIPT}")
    print(f"Wrote {REAPPLY_LIST}")
    print(f"Wrote {REAPPLY_SCRIPT}")
    return 0
