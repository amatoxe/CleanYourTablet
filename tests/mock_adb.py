#!/usr/bin/env python3
"""Minimal adb stand-in for tests. State lives in CMT_MOCK_STATE."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def state_path() -> Path:
    return Path(os.environ["CMT_MOCK_STATE"])


def load() -> dict:
    return json.loads(state_path().read_text(encoding="utf-8"))


def save(data: dict) -> None:
    state_path().write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _strip_user(command: str) -> str:
    return command.replace(" --user 0", "").strip()


def shell(data: dict, command: str) -> str:
    command = command.strip()
    if command.startswith("getprop "):
        key = command.split(" ", 1)[1]
        return data["props"].get(key, "") + "\n"
    if command.startswith("pm list packages"):
        rest = _strip_user(command.replace("pm list packages", "")).strip()
        show_path = "-f" in rest.split()
        flag = " ".join(part for part in rest.split() if part != "-f")
        packages = data["packages"]
        disabled = set(data["disabled"])
        system = set(data.get("system", []))
        third = set(data.get("third", []))
        selected = list(packages)
        if flag == "-d":
            selected = [pkg for pkg in packages if pkg in disabled]
        elif flag == "-e":
            selected = [pkg for pkg in packages if pkg not in disabled]
        elif flag == "-s":
            selected = [pkg for pkg in packages if pkg in system]
        elif flag == "-3":
            selected = [pkg for pkg in packages if pkg in third]
        meta = data.get("package_meta") or {}
        lines = []
        for pkg in selected:
            if show_path:
                path = (meta.get(pkg) or {}).get("code_path") or f"/system/app/{pkg}"
                lines.append(f"package:{path}={pkg}\n")
            else:
                lines.append(f"package:{pkg}\n")
        return "".join(lines)
    if command.startswith("settings get "):
        parts = command.split()
        if len(parts) >= 4:
            key = f"{parts[2]}.{parts[3]}"
            settings = data.get("settings") or {}
            return (settings.get(key) or "null") + "\n"
        return "null\n"
    if command.startswith("cmd role get-role-holders "):
        role = command.split()[-1]
        holders = (data.get("roles") or {}).get(role) or []
        return "".join(f"{holder}\n" for holder in holders)
    if command.startswith("dumpsys package"):
        meta = data.get("package_meta") or {}
        wanted = command.split()[-1] if command.strip() != "dumpsys package" else ""
        chunks = ["Packages:\n"]
        shizuku = data.get("shizuku") or {}
        for pkg in data["packages"]:
            if wanted and wanted not in {"packages", pkg} and not wanted.startswith("-"):
                if pkg != wanted:
                    continue
            rec = meta.get(pkg) or {}
            chunks.append(f"  Package [{pkg}] (mock):\n")
            chunks.append(f"    userId={rec.get('user_id', 10000)}\n")
            if rec.get("shared_uid"):
                chunks.append(f"    sharedUser=SharedUserSetting{{mock {rec['shared_uid']}/{rec.get('user_id', 1000)}}}\n")
            flags = ["SYSTEM"] if pkg in set(data.get("system", [])) else []
            if rec.get("persistent"):
                flags.append("PERSISTENT")
            chunks.append(f"    pkgFlags=[ {' '.join(flags)} ]\n")
            if rec.get("code_path"):
                chunks.append(f"    codePath={rec['code_path']}\n")
            if rec.get("partition") == "apex":
                chunks.append(f"    apexPackageName={pkg}\n")
            if pkg == "moe.shizuku.privileged.api":
                version = shizuku.get("version") or rec.get("version") or "14.0.48-next"
                native = shizuku.get("native_library_dir") or (
                    "/data/app/mock/moe.shizuku.privileged.api/lib/arm64"
                )
                chunks.append(f"    versionName={version}\n")
                chunks.append(f"    nativeLibraryDir={native}\n")
        return "".join(chunks)
    if command.startswith("pm path "):
        package = command.split()[-1]
        if package not in data["packages"]:
            return ""
        shizuku = data.get("shizuku") or {}
        path = shizuku.get("apk_path") or f"/data/app/mock/{package}/base.apk"
        return f"package:{path}\n"
    if command.startswith("ps"):
        shizuku = data.get("shizuku") or {}
        if shizuku.get("server_running"):
            return "shell 4242 1 shizuku_server\n"
        return "shell 1 0 init\n"
    if command.startswith("pidof "):
        name = command.split()[-1]
        shizuku = data.get("shizuku") or {}
        if name == "shizuku_server" and shizuku.get("server_running"):
            return "4242\n"
        return ""
    if command.startswith("cat "):
        path = command.split(" ", 1)[1].strip()
        files = data.get("files") or {}
        if path in files:
            return files[path] if files[path].endswith("\n") else files[path] + "\n"
        if path.endswith("shizuku.json"):
            granted = (data.get("shizuku") or {}).get("granted") or []
            packages = [
                {"uid": 10100 + index, "flags": 2, "packages": [name]}
                for index, name in enumerate(granted)
            ]
            return json.dumps({"version": 2, "packages": packages}) + "\n"
        return f"cat: {path}: No such file or directory\n"
    if command.startswith("ls "):
        path = command.split(" ", 1)[1].strip()
        shizuku = data.get("shizuku") or {}
        starter = (shizuku.get("native_library_dir") or "/data/app/mock/moe.shizuku.privileged.api/lib/arm64") + "/libshizuku.so"
        if path == starter or path.endswith("/libshizuku.so"):
            if "moe.shizuku.privileged.api" in data["packages"]:
                return path + "\n"
            return f"ls: {path}: No such file or directory\n"
        return path + "\n"
    if command.startswith("mkdir "):
        return ""
    if command.startswith("chmod "):
        return ""
    if command.endswith("/libshizuku.so") or command.split()[0].endswith("/libshizuku.so"):
        shizuku = data.setdefault("shizuku", {})
        shizuku["server_running"] = True
        save(data)
        return "info: shizuku_starter exit with 0\n"
    if command.startswith("dumpsys device_policy"):
        if data.get("device_policy_dump"):
            return data["device_policy_dump"]
        admins = data.get("device_admins") or []
        lines = [
            "Current Device Policy Manager state:\n",
            "  Enabled Device Admins (User 0, provisioningState: 0):\n",
        ]
        for item in admins:
            component = item if "/" in item else f"{item}/.AdminReceiver"
            lines.append(f"    {component}:\n")
            lines.append("      uid=10000\n")
        lines.append("    mPasswordOwner=-1\n")
        lines.append("  Constants:\n")
        return "".join(lines)
    if command.startswith("dpm list-owners") or command.startswith("cmd device_policy list-admins"):
        admins = data.get("device_admins") or []
        return "".join(f"{item}\n" for item in admins)
    if command.startswith("dumpsys connectivity"):
        vpns = data.get("vpn_packages") or []
        if not vpns:
            return "Active default network: 100\n  ni{[type: WIFI]}\n"
        lines = ["Active default network: 101\n", "  ni{[type: VPN[] state: CONNECTED]}\n", "  Vpn:\n"]
        for item in vpns:
            lines.append(f"    mPackage={item}\n")
            lines.append(f"    Active VPN package: {item}\n")
        return "".join(lines)
    if command.startswith("dumpsys vpn"):
        vpns = data.get("vpn_packages") or []
        return "".join(f"VPN package {item}\n" for item in vpns)
    if command.startswith("cmd package resolve-activity"):
        holders = (data.get("roles") or {}).get("android.app.role.HOME") or []
        component = data.get("home_component")
        if not component and holders:
            holder = holders[0]
            component = holder if "/" in holder else f"{holder}/.Launcher"
        if "--brief" in command:
            if component:
                return (
                    "priority=0 preferredOrder=0 match=0x108000 specificIndex=-1 isDefault=true\n"
                    f"{component}\n"
                )
            return ""
        if holders:
            extra = f"{component}\n" if component else ""
            return extra + f"packageName={holders[0]}\n"
        if component:
            package = component.split("/", 1)[0]
            return f"{component}\npackageName={package}\n"
        return ""
    if command.startswith("cmd package set-home-activity"):
        component = command.split()[-1]
        data["home_component"] = component
        package = component.split("/", 1)[0]
        roles = data.setdefault("roles", {})
        roles["android.app.role.HOME"] = [package]
        save(data)
        return ""
    if command.startswith("content write"):
        uri = command.split("--uri", 1)[-1].strip()
        payload = sys.stdin.read()
        files = data.setdefault("files", {})
        files[uri] = payload
        data.setdefault("adb_log", []).append(f"content write {uri}")
        save(data)
        return ""
    if command.startswith("am force-stop"):
        return ""
    if command.startswith("pm disable-user"):
        package = command.split()[-1]
        if data.get("disable_blocked"):
            return "SecurityException: Cannot disable system packages\n"
        if package not in data["packages"]:
            return f"Failure: package {package} not found\n"
        if package not in data["disabled"]:
            data["disabled"].append(package)
            save(data)
        return f"Package {package} new state: disabled-user\n"
    if command.startswith("pm enable"):
        package = command.split()[-1]
        if package in data.get("uninstalled", []):
            return f"Failure: package {package} not found\n"
        if package in data["disabled"]:
            data["disabled"].remove(package)
            save(data)
        return f"Package {package} new state: enabled\n"
    if command.startswith("pm uninstall"):
        package = command.split()[-1]
        if data.get("uninstall_blocked"):
            return "Failure [only root can delete system app for a particular user]\n"
        if package not in data["packages"]:
            return f"Failure [not installed for 0]\n"
        data["packages"].remove(package)
        if package in data["disabled"]:
            data["disabled"].remove(package)
        data.setdefault("uninstalled", []).append(package)
        save(data)
        return "Success\n"
    if "install-existing" in command:
        package = command.split()[-1]
        uninstalled = data.setdefault("uninstalled", [])
        if package in uninstalled:
            uninstalled.remove(package)
            if package not in data["packages"]:
                data["packages"].append(package)
            save(data)
            return f"Package {package} installed for user: 0\n"
        if package in data["packages"]:
            return f"Package {package} installed for user: 0\n"
        return f"Failure: package {package} not found\n"
    return f"mock adb: unknown shell command: {command}\n"


def main(argv: list[str]) -> int:
    args = argv[1:]
    if args[:1] == ["-s"]:
        args = args[2:]
    if not args:
        sys.stderr.write("mock adb: missing command\n")
        return 1
    data = load()
    if args[0] == "devices":
        sys.stdout.write("List of devices attached\n")
        sys.stdout.write(f"{data['serial']}\tdevice\n")
        return 0
    if args[0] == "pair":
        sys.stdout.write(f"Successfully paired to {args[1]}\n")
        return 0
    if args[0] == "connect":
        sys.stdout.write(f"connected to {args[1]}\n")
        return 0
    if args[0] == "shell":
        command = " ".join(args[1:])
        sys.stdout.write(shell(data, command))
        return 0
    if args[0] == "install":
        apk = args[-1]
        data.setdefault("adb_log", []).append("install")
        data.setdefault("packages", [])
        lowered = apk.lower()
        if "shizuku" in lowered:
            if "moe.shizuku.privileged.api" not in data["packages"]:
                data["packages"].append("moe.shizuku.privileged.api")
            shizuku = data.setdefault("shizuku", {})
            shizuku["installed"] = True
            shizuku["apk"] = apk
        elif "launcher" in lowered or "cleanyourtablet" in lowered or lowered.endswith("app-release.apk") or lowered.endswith("app-debug.apk"):
            if "com.cleanyourtablet.home" not in data["packages"]:
                data["packages"].append("com.cleanyourtablet.home")
            data["launcher_apk"] = apk
        save(data)
        sys.stdout.write("Success\n")
        return 0
    if args[0] == "push":
        local, remote = args[1], args[2]
        files = data.setdefault("files", {})
        files[remote] = Path(local).read_text(encoding="utf-8")
        data.setdefault("adb_log", []).append(f"push {remote}")
        save(data)
        sys.stdout.write(f"{local}: 1 file pushed.\n")
        return 0
    if args[0] == "pull":
        remote, local = args[1], args[2]
        Path(local).write_bytes(b"mock-apk")
        sys.stdout.write(f"{remote}: 1 file pulled.\n")
        return 0
    sys.stderr.write(f"mock adb: unknown command {args}\n")
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
