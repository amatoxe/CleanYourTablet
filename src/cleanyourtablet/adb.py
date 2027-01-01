"""ADB client for USB, TCP port 5555, and paired Wireless debugging.

Uses the stock `adb` binary so Wireless debugging pairing works. Set CMT_ADB to
point at another executable, including the mock used by the tests.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


class AdbError(RuntimeError):
    pass


def _looks_failed(output: str) -> bool:
    """`adb shell` often exits 0 even when pm prints a SecurityException."""
    lowered = output.lower()
    markers = (
        "failure",
        "exception",
        "error:",
        "cannot disable",
        "not allowed",
        "unknown package",
        "securityexception",
    )
    return any(marker in lowered for marker in markers)


PROBE_PROPS = (
    "ro.product.model",
    "ro.product.name",
    "ro.product.device",
    "ro.product.brand",
    "ro.product.manufacturer",
    "ro.build.version.release",
    "ro.build.version.sdk",
    "ro.build.fingerprint",
    "ro.build.version.oneui",
    "ro.build.version.oneui_version",
    "ro.mi.os.version.name",
    "ro.mi.os.version.code",
    "ro.miui.ui.version.name",
    "ro.com.zui.version",
    "ro.build.version.zui",
    "ro.build.version.fireos",
    "ro.build.mktg.fireos",
)


@dataclass
class DeviceInfo:
    serial: str
    model: str
    product: str
    device: str
    android: str
    sdk: str
    fingerprint: str
    brand: str = ""
    manufacturer: str = ""
    oneui: str = ""
    hyperos: str = ""
    miui: str = ""
    fireos: str = ""
    zui: str = ""


class Adb:
    def __init__(self, binary: str | None = None, serial: str | None = None) -> None:
        self.binary = binary or os.environ.get("CMT_ADB") or "adb"
        self.serial = serial or os.environ.get("CMT_SERIAL") or os.environ.get("ANDROID_SERIAL")

    def _base(self) -> list[str]:
        if self.binary != "adb" and not os.path.isabs(self.binary) and os.sep not in self.binary:
            resolved = shutil.which(self.binary)
            if resolved is None and not os.path.exists(self.binary):
                raise AdbError(
                    f"ADB executable not found: {self.binary}. Install Android platform-tools, "
                    "or set CMT_ADB to the adb binary."
                )
        cmd = [self.binary]
        if self.serial:
            cmd.extend(["-s", self.serial])
        return cmd

    def run(self, args: list[str], timeout: int = 60) -> str:
        cmd = self._base() + args
        try:
            proc = subprocess.run(
                cmd,
                check=False,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except FileNotFoundError as exc:
            raise AdbError(
                "adb is not installed. Install Android platform-tools and try again."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise AdbError(f"adb timed out: {' '.join(cmd)}") from exc
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            raise AdbError(err or f"adb exited {proc.returncode}: {' '.join(cmd)}")
        return proc.stdout

    def pair(self, endpoint: str, code: str) -> str:
        return self.run(["pair", endpoint, code], timeout=30)

    def connect(self, endpoint: str) -> str:
        out = self.run(["connect", endpoint], timeout=30)
        if "failed" in out.lower() or "unable" in out.lower():
            raise AdbError(out.strip())
        return out

    def devices(self) -> list[tuple[str, str]]:
        out = self.run(["devices"])
        found: list[tuple[str, str]] = []
        for line in out.splitlines()[1:]:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) >= 2:
                found.append((parts[0], parts[1]))
        return found

    def ensure_device(self) -> str:
        devices = [(serial, state) for serial, state in self.devices() if state == "device"]
        if self.serial:
            match = [serial for serial, _ in devices if serial == self.serial]
            if not match:
                raise AdbError(
                    f"No authorised device named {self.serial}. "
                    "Accept the debugging prompt on the tablet, then run `cyt devices`."
                )
            return self.serial
        if not devices:
            waiting = [serial for serial, state in self.devices() if state != "device"]
            if waiting:
                raise AdbError(
                    "A device is connected but not authorised. "
                    "Accept 'Allow USB debugging?' on the tablet."
                )
            raise AdbError(
                "No tablet connected. Pair Wireless debugging with `cyt pair`, "
                "or plug in USB debugging, then run `cyt devices`."
            )
        if len(devices) > 1:
            names = ", ".join(serial for serial, _ in devices)
            raise AdbError(f"More than one device is connected ({names}). Set CMT_SERIAL.")
        self.serial = devices[0][0]
        return self.serial

    def shell(self, command: str, timeout: int = 60) -> str:
        return self.run(["shell", command], timeout=timeout)

    def install(self, apk_path: str, replace: bool = True) -> str:
        args = ["install"]
        if replace:
            args.append("-r")
        args.append(apk_path)
        output = self.run(args, timeout=120)
        lowered = output.lower()
        if "failure" in lowered or "error" in lowered:
            raise AdbError(output.strip() or "adb install failed")
        return output

    def push(self, local: str, remote: str) -> str:
        return self.run(["push", local, remote], timeout=60)

    def content_write(self, uri: str, local: str | Path) -> str:
        """Write a local file through `adb shell content write`, as CleanYourTV themes do."""
        path = Path(local)
        cmd = self._base() + ["shell", f"content write --uri {uri}"]
        try:
            with path.open("rb") as handle:
                proc = subprocess.run(
                    cmd,
                    check=False,
                    stdin=handle,
                    capture_output=True,
                    timeout=60,
                )
        except FileNotFoundError as exc:
            raise AdbError(
                "adb is not installed. Install Android platform-tools and try again."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise AdbError(f"adb timed out: {' '.join(cmd)}") from exc
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            raise AdbError(err or f"adb exited {proc.returncode}: {' '.join(cmd)}")
        return proc.stdout

    def pull(self, remote: str, local: str) -> str:
        return self.run(["pull", remote, local], timeout=60)

    def getprop(self, name: str) -> str:
        return self.shell(f"getprop {name}").strip()

    def probe(self) -> DeviceInfo:
        serial = self.ensure_device()
        props = {name: self.getprop(name) for name in PROBE_PROPS}
        hyperos = props["ro.mi.os.version.name"] or props["ro.mi.os.version.code"]
        fireos = props["ro.build.version.fireos"] or props["ro.build.mktg.fireos"]
        oneui = props["ro.build.version.oneui"] or props.get("ro.build.version.oneui_version", "")
        zui = props.get("ro.com.zui.version", "") or props.get("ro.build.version.zui", "")
        return DeviceInfo(
            serial=serial,
            model=props["ro.product.model"],
            product=props["ro.product.name"],
            device=props["ro.product.device"],
            android=props["ro.build.version.release"],
            sdk=props["ro.build.version.sdk"],
            fingerprint=props["ro.build.fingerprint"],
            brand=props["ro.product.brand"],
            manufacturer=props["ro.product.manufacturer"],
            oneui=oneui,
            hyperos=hyperos,
            miui=props["ro.miui.ui.version.name"],
            fireos=fireos,
            zui=zui,
        )

    def list_packages(self, flag: str = "") -> list[str]:
        # --user 0 avoids Knox and work-profile users, which can make an
        # unscoped `pm list packages` fail on Samsung tablets.
        cmd = "pm list packages --user 0"
        if flag:
            cmd = f"pm list packages {flag} --user 0"
        packages: list[str] = []
        output = self.shell(cmd)
        if _looks_failed(output) and "package:" not in output:
            raise AdbError(output.strip() or f"{cmd} failed")
        for line in output.splitlines():
            line = line.strip()
            if line.startswith("package:"):
                packages.append(line.split("package:", 1)[1].strip())
        return sorted(set(packages))

    def disable_user(self, package: str) -> str:
        return self._package_cmd(f"pm disable-user --user 0 {package}", ok=("disabled",))

    def enable(self, package: str) -> str:
        return self._package_cmd(f"pm enable --user 0 {package}", ok=("enabled",))

    def uninstall_user(self, package: str) -> str:
        return self._package_cmd(f"pm uninstall -k --user 0 {package}", ok=("success",))

    def install_existing(self, package: str) -> str:
        try:
            return self._package_cmd(
                f"cmd package install-existing --user 0 {package}",
                ok=("installed", "success"),
            )
        except AdbError:
            return self._package_cmd(
                f"pm install-existing --user 0 {package}",
                ok=("installed", "success"),
            )

    def _package_cmd(self, command: str, ok: tuple[str, ...]) -> str:
        output = self.shell(command)
        lowered = output.lower()
        if _looks_failed(output) or not any(token in lowered for token in ok):
            raise AdbError(output.strip() or f"{command} failed")
        return output

    def package_state(self) -> dict[str, str]:
        installed = set(self.list_packages())
        disabled = set(self.list_packages("-d"))
        enabled = set(self.list_packages("-e"))
        system = set(self.list_packages("-s"))
        third = set(self.list_packages("-3"))
        state: dict[str, str] = {}
        for package in sorted(installed | disabled | enabled):
            if package in disabled:
                state[package] = "disabled"
            elif package in enabled or package in installed:
                state[package] = "enabled"
            else:
                state[package] = "unknown"
        self._system = system
        self._third = third
        return state
