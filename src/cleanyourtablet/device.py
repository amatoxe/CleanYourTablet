"""Identify the tablet skin, the matching model list, and whether apply is safe."""

from __future__ import annotations

import json
from dataclasses import dataclass

from cleanyourtablet.adb import DeviceInfo
from cleanyourtablet.paths import lists_dir
from cleanyourtablet.schema import SchemaError

FIRE_REASON = (
    "Fire OS is not supported. Fire OS 8 can pair Wireless debugging, but the "
    "debug port changes, several Amazon packages refuse disable, and the Fire "
    "launcher and update services are not safe to treat like a Google tablet. "
    "CleanYourTablet will not apply a plan on Fire OS."
)

HYPEROS4_REASON = (
    "HyperOS 4 / Android 17 blocks both `pm disable-user` and "
    "`pm uninstall --user 0` for system packages from a PC ADB shell. "
    "CleanYourTablet will not pretend those commands worked. Use Canta with "
    "Shizuku on the tablet, or stay on HyperOS 3 / Android 16 where the "
    "uninstall fallback still works."
)

QUICK_START = {
    "oneui": (
        "Settings → About tablet → Software information → tap Build number "
        "seven times. Then Developer options → Wireless debugging."
    ),
    "zui": (
        "Settings → About tablet → tap Build number seven times. Then "
        "System → Developer options → Wireless debugging."
    ),
    "hyperos": (
        "Settings → About tablet → tap OS version seven times. Developer "
        "options is under Additional settings. Tapping Build number does "
        "nothing on HyperOS. Then turn on Wireless debugging."
    ),
    "fireos": (
        "Fire OS is refused. Do not follow the Google-tablet Wireless "
        "debugging steps and expect CleanYourTablet to apply a plan."
    ),
    "aosp": (
        "Settings → About tablet → tap Build number seven times. Then "
        "Developer options → Wireless debugging."
    ),
}


@dataclass
class DetectedDevice:
    info: DeviceInfo
    oem: str
    skin: str
    skin_version: str
    list_name: str | None
    support: str
    method: str
    reason: str
    quick_start: str

    @property
    def can_apply(self) -> bool:
        return self.support == "supported"


def load_catalog() -> list[dict]:
    path = lists_dir() / "devices.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SchemaError(f"Device catalog not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise SchemaError(f"Invalid JSON in {path}: {exc}") from exc
    models = data.get("models")
    if not isinstance(models, list):
        raise SchemaError(f"{path} must contain a 'models' list")
    return models


def _norm(value: str) -> str:
    return value.strip().upper().replace(" ", "")


def match_catalog(info: DeviceInfo, catalog: list[dict] | None = None) -> dict | None:
    rows = catalog if catalog is not None else load_catalog()
    tokens = {_norm(info.model), _norm(info.product), _norm(info.device)}
    tokens.discard("")
    for row in rows:
        numbers = {_norm(str(item)) for item in row.get("model_numbers", [])}
        if tokens & numbers:
            return row
    return None


def _sdk(info: DeviceInfo) -> int:
    try:
        return int(str(info.sdk).strip() or "0")
    except ValueError:
        return 0


def format_oneui(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return "One UI"
    if text.isdigit() and len(text) >= 5:
        major = int(text) // 10000
        minor = (int(text) % 10000) // 100
        return f"{major}.{minor}" if minor else f"{major}.0"
    return text


def format_skin_version(skin: str, info: DeviceInfo) -> str:
    if skin == "zui":
        version = (info.zui or "").strip()
        return version or "ZUI"
    if skin == "oneui":
        return format_oneui(info.oneui)
    if skin == "hyperos":
        return (info.hyperos or info.miui or "HyperOS").strip()
    if skin == "fireos":
        return (info.fireos or info.android or "Fire OS").strip()
    return (info.android or "").strip()


def _hyperos_major(info: DeviceInfo) -> int:
    raw = (info.hyperos or info.miui or "").strip().upper()
    if raw.startswith("OS"):
        raw = raw[2:]
    digits = ""
    for char in raw:
        if char.isdigit():
            digits += char
        elif digits:
            break
    if digits:
        return int(digits)
    return 0


def detect(info: DeviceInfo, catalog: list[dict] | None = None) -> DetectedDevice:
    brand = (info.brand or "").strip().lower()
    manufacturer = (info.manufacturer or "").strip().lower()
    model = (info.model or "").strip().upper()
    fingerprint = (info.fingerprint or "").lower()
    matched = match_catalog(info, catalog)

    fire = (
        bool(info.fireos)
        or manufacturer == "amazon"
        or brand == "amazon"
        or model.startswith("KF")
        or "fire os" in fingerprint
        or (matched is not None and matched.get("oem") == "amazon")
    )
    if fire:
        return DetectedDevice(
            info=info,
            oem="amazon",
            skin="fireos",
            skin_version=info.fireos or info.android,
            list_name=matched.get("list") if matched else None,
            support="unsupported",
            method="none",
            reason=FIRE_REASON,
            quick_start=QUICK_START["fireos"],
        )

    hyperos = (
        bool(info.hyperos or info.miui)
        or brand in {"xiaomi", "redmi", "poco"}
        or manufacturer == "xiaomi"
        or (matched is not None and matched.get("oem") == "xiaomi")
    )
    samsung = (
        bool(info.oneui)
        or brand == "samsung"
        or manufacturer == "samsung"
        or (matched is not None and matched.get("oem") == "samsung")
    )
    lenovo = (
        brand == "lenovo"
        or manufacturer == "lenovo"
        or (matched is not None and matched.get("oem") == "lenovo")
    )

    if hyperos:
        oem, skin = "xiaomi", "hyperos"
        skin_version = format_skin_version("hyperos", info)
    elif samsung:
        oem, skin = "samsung", "oneui"
        skin_version = format_skin_version("oneui", info)
    elif lenovo:
        oem, skin = "lenovo", "zui"
        skin_version = format_skin_version("zui", info)
    else:
        oem, skin = "aosp", "aosp"
        skin_version = info.android

    list_name = matched.get("list") if matched else None
    if matched and matched.get("support") == "unsupported":
        return DetectedDevice(
            info=info,
            oem=oem,
            skin=skin,
            skin_version=skin_version,
            list_name=list_name,
            support="unsupported",
            method="none",
            reason=str(matched.get("reason") or "This model is not supported."),
            quick_start=QUICK_START.get(skin, QUICK_START["aosp"]),
        )

    if skin == "hyperos" and (_sdk(info) >= 37 or _hyperos_major(info) >= 4):
        return DetectedDevice(
            info=info,
            oem=oem,
            skin=skin,
            skin_version=skin_version,
            list_name=list_name,
            support="partial",
            method="none",
            reason=HYPEROS4_REASON,
            quick_start=QUICK_START["hyperos"],
        )

    if skin == "hyperos":
        return DetectedDevice(
            info=info,
            oem=oem,
            skin=skin,
            skin_version=skin_version,
            list_name=list_name,
            support="supported",
            method="uninstall-fallback",
            reason=(
                "HyperOS refuses `pm disable-user` for system packages. "
                "CleanYourTablet falls back to `pm uninstall -k --user 0` and "
                "restores with `cmd package install-existing --user 0`."
            ),
            quick_start=QUICK_START["hyperos"],
        )

    return DetectedDevice(
        info=info,
        oem=oem,
        skin=skin,
        skin_version=skin_version,
        list_name=list_name,
        support="supported",
        method="disable",
        reason="`pm disable-user --user 0` is the removal method on this skin.",
        quick_start=QUICK_START.get(skin, QUICK_START["aosp"]),
    )


def require_supported(detected: DetectedDevice) -> None:
    if detected.can_apply:
        return
    raise SchemaError(detected.reason)
