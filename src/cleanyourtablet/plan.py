"""Build a dry-run plan for standard or appliance mode."""

from __future__ import annotations

from dataclasses import dataclass, field

from cleanyourtablet.floor import Floor, assert_plan_respects_floor, build_floor
from cleanyourtablet.live import LiveRoles, PackageFacts, appliance_skip_reason, listener_keep_reason
from cleanyourtablet.schema import ModelList, Profile, load_keep_groups, resolve_keep_groups


STANDARD_SAFE = {"recommended", "unlisted"}
APPLIANCE_SAFE = {"recommended", "unlisted"}
APPLIANCE_ADVANCED = {"advanced", "expert"}


@dataclass
class PlanItem:
    package: str
    action: str
    reason: str
    name: str = ""
    safety: str = ""
    confidence: str = ""


@dataclass
class Plan:
    mode: str
    model: str
    profile: str | None
    disable: list[PlanItem] = field(default_factory=list)
    keep: list[PlanItem] = field(default_factory=list)
    skip: list[PlanItem] = field(default_factory=list)
    already_disabled: list[PlanItem] = field(default_factory=list)
    user_disable: list[PlanItem] = field(default_factory=list)
    missing_keep: list[str] = field(default_factory=list)
    floor: Floor | None = None
    method: str = "disable"
    oem: str = ""

    def disable_ids(self) -> list[str]:
        return [item.package for item in self.disable]


def _entry_map(model_list: ModelList | None) -> dict:
    if model_list is None:
        return {}
    return {entry.id: entry for entry in model_list.packages}


def _safety_for(entry) -> str:
    if entry is None or not entry.safety:
        return "advanced"
    return entry.safety


def plan_standard(
    installed: dict[str, str],
    model_list: ModelList,
    include_advanced: bool = False,
    oem: str | None = None,
    method: str = "disable",
) -> Plan:
    floor = build_floor(installed=set(installed), oem=oem)
    entries = _entry_map(model_list)
    plan = Plan(
        mode="standard",
        model=model_list.model,
        profile=None,
        floor=floor,
        method=method,
        oem=oem or "",
    )
    allowed = set(STANDARD_SAFE)
    if include_advanced:
        allowed.add("advanced")

    for package, state in sorted(installed.items()):
        entry = entries.get(package)
        if state == "disabled":
            plan.already_disabled.append(
                PlanItem(
                    package,
                    "already-disabled",
                    "Already disabled.",
                    name=entry.name if entry else "",
                    safety=entry.safety if entry else "",
                    confidence=entry.confidence if entry else "",
                )
            )
            continue
        if floor.is_protected(package):
            plan.keep.append(
                PlanItem(package, "keep", floor.reason(package), name=entry.name if entry else "")
            )
            continue
        if entry is None:
            plan.skip.append(PlanItem(package, "skip", "Not on the model list. Left alone in standard mode."))
            continue
        if not entry.standard:
            plan.keep.append(
                PlanItem(
                    package,
                    "keep",
                    entry.notes or "Kept in standard mode so the tablet stays usable.",
                    name=entry.name,
                    safety=entry.safety,
                    confidence=entry.confidence,
                )
            )
            continue
        if entry.safety not in allowed:
            plan.skip.append(
                PlanItem(
                    package,
                    "skip",
                    f"Safety is {entry.safety} ({entry.safety_source}). Standard mode leaves it.",
                    name=entry.name,
                    safety=entry.safety,
                    confidence=entry.confidence,
                )
            )
            continue
        plan.disable.append(
            PlanItem(
                package,
                "disable",
                entry.description,
                name=entry.name,
                safety=entry.safety,
                confidence=entry.confidence,
            )
        )

    assert_plan_respects_floor(plan.disable_ids(), floor)
    return plan


def _appliance_keep_packages(
    profile: Profile,
    extra_keep: list[str] | None,
    keep_groups: list[str] | None,
) -> dict[str, str]:
    kept: dict[str, str] = {}
    for package in profile.also_keep:
        kept[package] = f"also_keep in profile '{profile.name}'."
    for package in extra_keep or []:
        kept[package] = "Kept by --keep."
    if keep_groups:
        catalog = load_keep_groups()
        for name in keep_groups:
            for package in resolve_keep_groups([name], catalog):
                kept.setdefault(package, f"Kept by --keep-group {name}.")
    return kept


def plan_appliance(
    installed: dict[str, str],
    profile: Profile,
    model_list: ModelList | None = None,
    oem: str | None = None,
    method: str = "disable",
    include_advanced: bool = False,
    facts: dict[str, PackageFacts] | None = None,
    roles: LiveRoles | None = None,
    extra_keep: list[str] | None = None,
    keep_groups: list[str] | None = None,
    user_packages: set[str] | None = None,
) -> Plan:
    floor = build_floor(profile=profile, installed=set(installed), oem=oem)
    extra_kept = _appliance_keep_packages(profile, extra_keep, keep_groups)
    for package, reason in extra_kept.items():
        floor.packages.add(package)
        floor.reasons[package] = reason
    if roles is not None:
        for package in roles.protected_packages():
            if package in installed:
                floor.packages.add(package)
                reasons = roles.reasons_for(package)
                floor.reasons[package] = reasons[0] if reasons else "Protected by a live device role."
    entries = _entry_map(model_list)
    plan = Plan(
        mode="appliance",
        model=model_list.model if model_list else "",
        profile=profile.name,
        floor=floor,
        method=method,
        oem=oem or "",
    )
    for app in profile.keep:
        if app.package not in installed:
            plan.missing_keep.append(app.package)
    for package in extra_kept:
        if package not in installed and package not in plan.missing_keep:
            plan.missing_keep.append(package)

    allowed = set(APPLIANCE_SAFE)
    if include_advanced:
        allowed.update(APPLIANCE_ADVANCED)

    for package, state in sorted(installed.items()):
        entry = entries.get(package)
        name = entry.name if entry else ""
        safety = _safety_for(entry)
        confidence = entry.confidence if entry else ""
        if state == "disabled":
            plan.already_disabled.append(
                PlanItem(
                    package,
                    "already-disabled",
                    "Already disabled.",
                    name=name,
                    safety=entry.safety if entry else "",
                    confidence=confidence,
                )
            )
            continue
        if safety == "unsafe":
            plan.skip.append(
                PlanItem(
                    package,
                    "skip",
                    "Safety is unsafe. Appliance mode never disables unsafe packages.",
                    name=name,
                    safety=safety,
                    confidence=confidence,
                )
            )
            continue
        if floor.is_protected(package):
            plan.keep.append(PlanItem(package, "keep", floor.reason(package), name=name, safety=entry.safety if entry else "", confidence=confidence))
            continue
        skip_reason = appliance_skip_reason(package, (facts or {}).get(package), roles)
        if skip_reason:
            plan.keep.append(
                PlanItem(package, "keep", skip_reason, name=name, safety=entry.safety if entry else "", confidence=confidence)
            )
            continue
        if roles is not None and package in roles.notification_listeners:
            keep_listener = listener_keep_reason(package, entry.safety if entry else None, entry is not None)
            if keep_listener:
                plan.keep.append(
                    PlanItem(
                        package,
                        "keep",
                        keep_listener,
                        name=name,
                        safety=entry.safety if entry else "",
                        confidence=confidence,
                    )
                )
                continue
        user_installed = package in (user_packages or set())
        if safety not in allowed and not user_installed:
            label = "no safety rating" if entry is None else f"safety {safety}"
            plan.skip.append(
                PlanItem(
                    package,
                    "skip",
                    f"Counted as advanced ({label}). Pass --include-advanced to consider it.",
                    name=name,
                    safety=safety,
                    confidence=confidence,
                )
            )
            continue
        reason = (
            "User-installed app that is not in the profile or keep list."
            if user_installed
            else "Not needed for the kept apps or the safety floor."
        )
        if roles is not None and package in roles.notification_listeners:
            reason += " Was an active notification listener."
            companion = f"{package}.core"
            if companion in installed and installed.get(companion) != "disabled":
                reason += f" Companion engine {companion} is also in this plan."
        item = PlanItem(
            package,
            "disable",
            reason,
            name=name,
            safety=entry.safety if entry else safety,
            confidence=confidence,
        )
        plan.disable.append(item)
        if user_installed:
            plan.user_disable.append(item)

    assert_plan_respects_floor(plan.disable_ids(), floor)
    return plan


def _format_item(item: PlanItem) -> list[str]:
    label = f"{item.package}"
    if item.name:
        label = f"{item.package}  ({item.name})"
    extra = []
    if item.safety:
        extra.append(item.safety)
    if item.confidence:
        extra.append(f"confidence {item.confidence}")
    suffix = f" [{', '.join(extra)}]" if extra else ""
    return [f"  - {label}{suffix}", f"      {item.reason}"]


def format_plan(plan: Plan, explain: bool = False) -> str:
    user_ids = {item.package for item in plan.user_disable}
    system_disable = [item for item in plan.disable if item.package not in user_ids]
    lines = [
        f"Mode: {plan.mode}",
        f"Model list: {plan.model or '(none)'}",
        f"Profile: {plan.profile or '(none)'}",
        f"OEM floor: {plan.oem or '(generic)'}",
        f"Method: {plan.method}",
        "",
        f"Would disable {len(plan.disable)} packages:",
    ]
    if not system_disable:
        lines.append("  (none)")
    for item in system_disable:
        lines.extend(_format_item(item))
    if plan.mode == "appliance":
        lines.append("")
        lines.append(f"User-installed apps {len(plan.user_disable)}:")
        if not plan.user_disable:
            lines.append("  (none)")
        for item in plan.user_disable:
            lines.extend(_format_item(item))
    lines.append("")
    lines.append(f"Keeping {len(plan.keep)} packages (safety floor, kept apps, live roles, or standard keep).")
    if explain:
        lines.append("Keep reasons:")
        if not plan.keep:
            lines.append("  (none)")
        for item in plan.keep:
            lines.append(f"  - {item.package}")
            lines.append(f"      {item.reason}")
        lines.append("Disable reasons:")
        if not plan.disable:
            lines.append("  (none)")
        for item in plan.disable:
            lines.append(f"  - {item.package}")
            lines.append(f"      {item.reason}")
    lines.append(f"Already disabled {len(plan.already_disabled)} packages:")
    if not plan.already_disabled:
        lines.append("  (none)")
    for item in plan.already_disabled:
        lines.append(f"  - {item.package}")
    if plan.missing_keep:
        lines.append("")
        lines.append("Kept apps that are not installed yet:")
        for package in plan.missing_keep:
            lines.append(f"  - {package}")
        lines.append("Install them before or after apply. The floor still stays.")
    lines.append("")
    if plan.method == "uninstall-fallback":
        lines.append(
            "Dry-run only unless you pass --yes. This skin refuses disable, so "
            "apply uses `pm uninstall -k --user 0` and restore uses "
            "`cmd package install-existing --user 0`."
        )
    else:
        lines.append("Dry-run only unless you pass --yes. Packages are disabled, not uninstalled.")
    return "\n".join(lines)
