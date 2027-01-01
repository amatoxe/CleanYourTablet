"""Read live package facts and role holders from a connected tablet."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from cleanyourtablet.adb import Adb, AdbError

COMPONENT_SPLIT = re.compile(r"[:;]")
SYSTEM_SHARED_UIDS = {
    "android.uid.system",
    "android.uid.phone",
    "android.uid.bluetooth",
    "android.uid.nfc",
    "android.uid.shell",
    "android.uid.log",
    "android.uid.networkstack",
    "android.media",
    "android.uid.media",
    "android.uid.systemui",
}
ROLE_NAMES = (
    "android.app.role.HOME",
    "android.app.role.BROWSER",
    "android.app.role.ASSISTANT",
    "android.app.role.DIALER",
    "android.app.role.SMS",
)


@dataclass
class PackageFacts:
    package: str
    partition: str = ""
    persistent: bool = False
    shared_uid: str = ""
    user_id: int = 0
    code_path: str = ""
    overlay: bool = False
    apex: bool = False

    def is_apex(self) -> bool:
        if self.apex or self.partition == "apex":
            return True
        path = self.code_path.lower()
        if path.startswith("/apex/") or "/apex/" in path:
            return True
        return self.package.startswith("com.google.mainline.")

    def is_overlay(self) -> bool:
        if self.overlay:
            return True
        lowered = self.package.lower()
        return (
            "overlay" in lowered
            or ".rro" in lowered
            or lowered.endswith("_rro")
            or "_rro_" in lowered
            or lowered.endswith("_rro__")
        )

    def has_system_shared_uid(self) -> bool:
        name = (self.shared_uid or "").strip()
        if not name:
            return False
        lowered = name.lower()
        if lowered in SYSTEM_SHARED_UIDS or lowered.startswith("android.uid."):
            return True
        return 0 < self.user_id < 10000 and bool(name)


@dataclass
class LiveRoles:
    home: set[str] = field(default_factory=set)
    browsers: set[str] = field(default_factory=set)
    assistants: set[str] = field(default_factory=set)
    dialers: set[str] = field(default_factory=set)
    sms: set[str] = field(default_factory=set)
    ime: set[str] = field(default_factory=set)
    tts: set[str] = field(default_factory=set)
    accessibility: set[str] = field(default_factory=set)
    notification_listeners: set[str] = field(default_factory=set)
    device_admins: set[str] = field(default_factory=set)
    vpn: set[str] = field(default_factory=set)

    def reasons_for(self, package: str) -> list[str]:
        reasons: list[str] = []
        mapping = (
            (self.home, "Currently the HOME launcher."),
            (self.browsers, "Currently the default browser."),
            (self.assistants, "Currently the default assistant."),
            (self.dialers, "Currently the default dialer."),
            (self.sms, "Currently the default SMS app."),
            (self.ime, "Currently the default input method."),
            (self.tts, "Currently the default TTS engine."),
            (self.accessibility, "Provides a currently enabled accessibility service."),
            (self.notification_listeners, "Provides a currently enabled notification listener."),
            (self.device_admins, "Currently an enabled device admin."),
            (self.vpn, "Currently provides a VPN."),
        )
        for holders, reason in mapping:
            if package in holders:
                reasons.append(reason)
        return reasons

    def protected_packages(self) -> set[str]:
        return (
            set(self.home)
            | set(self.browsers)
            | set(self.assistants)
            | set(self.dialers)
            | set(self.sms)
            | set(self.ime)
            | set(self.tts)
            | set(self.accessibility)
            | set(self.device_admins)
            | set(self.vpn)
        )

    def keep_role_reasons(self, package: str) -> list[str]:
        return [reason for reason in self.reasons_for(package) if "notification listener" not in reason.lower()]


PACKAGE_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$")
COMPONENT_NAME = re.compile(
    r"^([A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+)/(\.?[A-Za-z0-9._$]+):?$"
)
ADMIN_COMPONENT_LINE = re.compile(
    r"^\s{2,}([A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+)/(\.?[A-Za-z0-9._$]+):?\s*$"
)


def _valid_package(name: str) -> bool:
    return bool(PACKAGE_NAME.fullmatch(name or ""))


def parse_component_packages(raw: str) -> set[str]:
    found: set[str] = set()
    text = (raw or "").strip()
    if not text or text.lower() in {"null", "none"}:
        return found
    for part in COMPONENT_SPLIT.split(text):
        part = part.strip()
        if not part:
            continue
        match = COMPONENT_NAME.fullmatch(part)
        if match:
            found.add(match.group(1))
            continue
        package = part.split("/", 1)[0].strip()
        if _valid_package(package):
            found.add(package)
    return found


def _safe_shell(adb: Adb, command: str) -> str:
    try:
        return adb.shell(command)
    except AdbError:
        return ""


def _settings_get(adb: Adb, namespace: str, key: str) -> str:
    return _safe_shell(adb, f"settings get {namespace} {key}").strip()


def parse_role_holders(output: str) -> set[str]:
    holders: set[str] = set()
    for raw_line in (output or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        lowered = line.lower()
        if (
            lowered.startswith("cmd:")
            or "unknown" in lowered
            or "no holder" in lowered
            or "can't find" in lowered
            or "exception" in lowered
        ):
            continue
        holders.update(parse_component_packages(line.replace(" ", "")))
    return holders


def parse_home_activity(output: str) -> set[str]:
    holders: set[str] = set()
    for raw_line in (output or "").splitlines():
        line = raw_line.strip()
        if line.startswith("packageName="):
            package = line.split("=", 1)[1].split()[0].strip()
            if _valid_package(package):
                holders.add(package)
    return holders


def _role_holders(adb: Adb, role: str) -> set[str]:
    return parse_role_holders(_safe_shell(adb, f"cmd role get-role-holders {role}"))


def parse_dumpsys_packages(output: str) -> dict[str, PackageFacts]:
    facts: dict[str, PackageFacts] = {}
    current: PackageFacts | None = None
    header = re.compile(r"Package \[([^\]]+)\]")
    for raw_line in output.splitlines():
        line = raw_line.strip()
        match = header.search(line)
        if match:
            if current is not None:
                facts[current.package] = current
            current = PackageFacts(package=match.group(1))
            continue
        if current is None:
            continue
        if line.startswith("userId="):
            try:
                current.user_id = int(line.split("=", 1)[1].split()[0])
            except ValueError:
                pass
        elif line.startswith("appId="):
            try:
                current.user_id = current.user_id or int(line.split("=", 1)[1].split()[0])
            except ValueError:
                pass
        elif "sharedUser" in line or line.startswith("sharedUser="):
            uid_match = re.search(r"([A-Za-z0-9._]+)/(\d+)", line)
            if uid_match:
                current.shared_uid = uid_match.group(1)
                try:
                    current.user_id = int(uid_match.group(2))
                except ValueError:
                    pass
            else:
                name = line.split("=", 1)[-1].strip()
                if name and name.lower() not in {"null", "none"}:
                    current.shared_uid = name.split("/")[0]
        elif line.startswith("codePath="):
            current.code_path = line.split("=", 1)[1].strip()
            path = current.code_path.lower()
            if path.startswith("/apex/") or "/apex/" in path:
                current.apex = True
                current.partition = current.partition or "apex"
            elif path.startswith("/product/"):
                current.partition = current.partition or "product"
            elif path.startswith("/system_ext/"):
                current.partition = current.partition or "system_ext"
            elif path.startswith("/vendor/"):
                current.partition = current.partition or "vendor"
            elif path.startswith("/system/"):
                current.partition = current.partition or "system"
        elif "PERSISTENT" in line and ("pkgFlags=" in line or "flags=" in line or "privatePkgFlags=" in line):
            current.persistent = True
        elif "PERSISTENT" in line and line.startswith("pkgFlags"):
            current.persistent = True
        elif line.startswith("pkgFlags=") or line.startswith("flags="):
            if "PERSISTENT" in line:
                current.persistent = True
        if "overlay" in line.lower() and ("isOverlay" in line or "overlayTarget" in line or "mOverlay" in line):
            current.overlay = True
        if "apexPackageName=" in line:
            current.apex = True
            current.partition = "apex"
    if current is not None:
        facts[current.package] = current
    return facts


def parse_device_admins(output: str) -> set[str]:
    found: set[str] = set()
    in_block = False
    block_indent = 0
    for raw_line in (output or "").splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("Enabled Device Admins"):
            in_block = True
            block_indent = len(raw_line) - len(raw_line.lstrip(" "))
            continue
        if not in_block:
            continue
        if not stripped:
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        if indent <= block_indent and stripped.endswith(":"):
            break
        if stripped.startswith("mPasswordOwner=") or stripped.startswith("Constants:"):
            break
        match = ADMIN_COMPONENT_LINE.match(raw_line)
        if match:
            found.add(match.group(1))
    return found


def parse_enabled_admins_command(output: str) -> set[str]:
    found: set[str] = set()
    for raw_line in (output or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        lowered = line.lower()
        if any(
            token in lowered
            for token in ("no admin", "unknown", "can't find", "exception", "error", "mock adb")
        ):
            continue
        found.update(parse_component_packages(line.replace(" ", "")))
    return found


def parse_always_on_vpn(value: str) -> set[str]:
    text = (value or "").strip()
    if not text or text.lower() in {"null", "none"}:
        return set()
    if _valid_package(text):
        return {text}
    return parse_component_packages(text)


def parse_connectivity_vpn_owner(output: str) -> set[str]:
    found: set[str] = set()
    in_vpn = False
    for raw_line in (output or "").splitlines():
        line = raw_line.strip()
        lowered = line.lower()
        if "type: vpn" in lowered or lowered.startswith("vpn:") or "active vpn" in lowered:
            in_vpn = True
        owner_match = re.search(
            r"(?:mPackage|Active VPN package|VPN package|ownerPackage)\s*[:=]\s*([A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+)",
            line,
            flags=re.IGNORECASE,
        )
        if owner_match and (in_vpn or "vpn" in lowered):
            found.add(owner_match.group(1))
            continue
        if in_vpn:
            component = COMPONENT_NAME.fullmatch(line.rstrip(":"))
            if component:
                found.add(component.group(1))
    return found


def parse_vpn_packages(always_on: str = "", connectivity: str = "") -> set[str]:
    return parse_always_on_vpn(always_on) | parse_connectivity_vpn_owner(connectivity)


def collect_package_facts(adb: Adb) -> dict[str, PackageFacts]:
    dumpsys = _safe_shell(adb, "dumpsys package packages")
    facts = parse_dumpsys_packages(dumpsys) if dumpsys else {}
    paths = _safe_shell(adb, "pm list packages -f --user 0")
    for line in paths.splitlines():
        line = line.strip()
        if not line.startswith("package:"):
            continue
        body = line.split("package:", 1)[1]
        if "=" not in body:
            continue
        path, package = body.rsplit("=", 1)
        package = package.strip()
        path = path.strip()
        current = facts.get(package) or PackageFacts(package=package)
        current.code_path = current.code_path or path
        lowered = path.lower()
        if lowered.startswith("/apex/") or "/apex/" in lowered:
            current.apex = True
            current.partition = "apex"
        elif lowered.startswith("/product/"):
            current.partition = current.partition or "product"
        elif lowered.startswith("/system_ext/"):
            current.partition = current.partition or "system_ext"
        elif lowered.startswith("/vendor/"):
            current.partition = current.partition or "vendor"
        elif lowered.startswith("/system/"):
            current.partition = current.partition or "system"
        facts[package] = current
    for package, current in facts.items():
        if current.is_overlay():
            current.overlay = True
        if current.is_apex():
            current.apex = True
            current.partition = current.partition or "apex"
        facts[package] = current
    return facts


def collect_live_roles(adb: Adb) -> LiveRoles:
    roles = LiveRoles()
    roles.accessibility = parse_component_packages(
        _settings_get(adb, "secure", "enabled_accessibility_services")
    )
    roles.notification_listeners = parse_component_packages(
        _settings_get(adb, "secure", "enabled_notification_listeners")
    )
    roles.ime = parse_component_packages(_settings_get(adb, "secure", "default_input_method"))
    roles.tts = parse_component_packages(_settings_get(adb, "secure", "tts_default_synth"))
    roles.tts |= parse_component_packages(_settings_get(adb, "secure", "voice_recognition_service"))
    roles.home = _role_holders(adb, "android.app.role.HOME")
    roles.browsers = _role_holders(adb, "android.app.role.BROWSER")
    roles.assistants = _role_holders(adb, "android.app.role.ASSISTANT")
    roles.dialers = _role_holders(adb, "android.app.role.DIALER")
    roles.sms = _role_holders(adb, "android.app.role.SMS")
    if not roles.home:
        home = _safe_shell(
            adb,
            "cmd package resolve-activity -a android.intent.action.MAIN -c android.intent.category.HOME",
        )
        roles.home |= parse_home_activity(home)
    roles.device_admins = parse_device_admins(_safe_shell(adb, "dumpsys device_policy"))
    roles.device_admins |= parse_enabled_admins_command(_safe_shell(adb, "dpm list-owners"))
    roles.device_admins |= parse_enabled_admins_command(
        _safe_shell(adb, "cmd device_policy list-admins")
    )
    always_on = _settings_get(adb, "secure", "always_on_vpn_app")
    roles.vpn = parse_vpn_packages(
        always_on=always_on,
        connectivity=_safe_shell(adb, "dumpsys connectivity"),
    )
    return roles


def appliance_skip_reason(
    package: str,
    facts: PackageFacts | None,
    roles: LiveRoles | None,
) -> str | None:
    if facts is not None:
        if facts.persistent:
            return "Persistent package. Appliance mode leaves persistent processes alone by default."
        if facts.has_system_shared_uid():
            uid = facts.shared_uid or "system shared UID"
            return f"Shares {uid}. Appliance mode leaves system shared UIDs alone by default."
        if facts.is_apex():
            return "APEX / Mainline module package. Appliance mode leaves these alone by default."
        if facts.is_overlay():
            return "Resource overlay. Appliance mode leaves overlays alone by default."
    if package.startswith("com.google.mainline."):
        return "APEX / Mainline module package. Appliance mode leaves these alone by default."
    lowered = package.lower()
    if (
        "overlay" in lowered
        or ".rro" in lowered
        or lowered.endswith("_rro")
        or "_rro_" in lowered
        or lowered.endswith("_rro__")
    ):
        return "Resource overlay. Appliance mode leaves overlays alone by default."
    if roles is not None:
        reasons = roles.keep_role_reasons(package)
        if reasons:
            return reasons[0]
    return None


STOCK_ZUI_LAUNCHERS = (
    "com.zui.launcher",
    "com.zui.desktoplauncher",
)


def listener_keep_reason(package: str, safety: str | None, has_list_entry: bool) -> str | None:
    if package in STOCK_ZUI_LAUNCHERS:
        return "Stock ZUI launcher. Needed to restore Home."
    if not has_list_entry or (safety or "") != "recommended":
        return "Provides a currently enabled notification listener, and it is not rated recommended."
    return None
