"""ADB client for USB, TCP port 5555, and paired Wireless debugging.

Uses the stock `adb` binary so Wireless debugging pairing works. Set CMT_ADB to
point at another executable, including the mock used by the tests.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass


class AdbError(RuntimeError):
    pass


@dataclass
class DeviceInfo:
    serial: str
    model: str
    product: str
    device: str
    android: str
    sdk: str
    fingerprint: str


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
                    "Accept the debugging prompt on the tablet, then run `cmt devices`."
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
                "No tablet connected. Pair Wireless debugging with `cmt pair`, "
                "or plug in USB debugging, then run `cmt devices`."
            )
        if len(devices) > 1:
            names = ", ".join(serial for serial, _ in devices)
            raise AdbError(f"More than one device is connected ({names}). Set CMT_SERIAL.")
        self.serial = devices[0][0]
        return self.serial

    def shell(self, command: str, timeout: int = 60) -> str:
        return self.run(["shell", command], timeout=timeout)

    def getprop(self, name: str) -> str:
        return self.shell(f"getprop {name}").strip()

    def probe(self) -> DeviceInfo:
        serial = self.ensure_device()
        return DeviceInfo(
            serial=serial,
            model=self.getprop("ro.product.model"),
            product=self.getprop("ro.product.name"),
            device=self.getprop("ro.product.device"),
            android=self.getprop("ro.build.version.release"),
            sdk=self.getprop("ro.build.version.sdk"),
            fingerprint=self.getprop("ro.build.fingerprint"),
        )

    def list_packages(self, flag: str = "") -> list[str]:
        cmd = "pm list packages"
        if flag:
            cmd = f"{cmd} {flag}"
        packages: list[str] = []
        for line in self.shell(cmd).splitlines():
            line = line.strip()
            if line.startswith("package:"):
                packages.append(line.split("package:", 1)[1].strip())
        return sorted(set(packages))

    def disable_user(self, package: str) -> str:
        return self.shell(f"pm disable-user --user 0 {package}")

    def enable(self, package: str) -> str:
        return self.shell(f"pm enable {package}")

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
