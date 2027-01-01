"""Build a dry-run plan for standard or appliance mode."""

from __future__ import annotations

from dataclasses import dataclass, field

from cleanmytablet.floor import Floor, assert_plan_respects_floor, build_floor
from cleanmytablet.schema import ModelList, Profile


STANDARD_SAFE = {"recommended", "unlisted"}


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
        if state == "disabled":
            plan.skip.append(
                PlanItem(package, "skip", "Already disabled.", name=entry.name, safety=entry.safety)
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


def plan_appliance(
    installed: dict[str, str],
    profile: Profile,
    model_list: ModelList | None = None,
    oem: str | None = None,
    method: str = "disable",
) -> Plan:
    floor = build_floor(profile=profile, installed=set(installed), oem=oem)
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

    for package, state in sorted(installed.items()):
        entry = entries.get(package)
        name = entry.name if entry else ""
        if floor.is_protected(package):
            plan.keep.append(PlanItem(package, "keep", floor.reason(package), name=name))
            continue
        if state == "disabled":
            plan.skip.append(PlanItem(package, "skip", "Already disabled.", name=name))
            continue
        plan.disable.append(
            PlanItem(
                package,
                "disable",
                "Not needed for the kept apps or the safety floor.",
                name=name,
                safety=entry.safety if entry else "",
                confidence=entry.confidence if entry else "",
            )
        )

    assert_plan_respects_floor(plan.disable_ids(), floor)
    return plan


def format_plan(plan: Plan) -> str:
    lines = [
        f"Mode: {plan.mode}",
        f"Model list: {plan.model or '(none)'}",
        f"Profile: {plan.profile or '(none)'}",
        f"OEM floor: {plan.oem or '(generic)'}",
        f"Method: {plan.method}",
        "",
        f"Would change {len(plan.disable)} packages:",
    ]
    if not plan.disable:
        lines.append("  (none)")
    for item in plan.disable:
        label = f"{item.package}"
        if item.name:
            label = f"{item.package}  ({item.name})"
        extra = []
        if item.safety:
            extra.append(item.safety)
        if item.confidence:
            extra.append(f"confidence {item.confidence}")
        suffix = f" [{', '.join(extra)}]" if extra else ""
        lines.append(f"  - {label}{suffix}")
        lines.append(f"      {item.reason}")
    lines.append("")
    lines.append(f"Keeping {len(plan.keep)} packages (safety floor, kept apps, or standard keep).")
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
