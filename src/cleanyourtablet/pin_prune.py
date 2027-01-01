"""Pin pruning rules shared with the launcher's PinLayout."""

from __future__ import annotations


def without_package(packages: list[str], removed: str) -> list[str]:
    return [package for package in packages if package != removed]


def should_prune_user_pins(replacing: bool) -> bool:
    """True only for a real uninstall. An update sets EXTRA_REPLACING."""
    return not replacing


def prune_missing_user_pins(
    pinned: list[str],
    dock: list[str],
    installed: set[str],
    has_user_layout: bool,
) -> tuple[list[str], list[str], bool]:
    """Drop uninstalled user pins. Disabled packages stay if still installed."""
    if not has_user_layout:
        return list(pinned), list(dock), False
    next_pinned = [package for package in pinned if package in installed]
    next_dock = [package for package in dock if package in installed]
    wrote = next_pinned != pinned or next_dock != dock
    return next_pinned, next_dock, wrote


def prune_user_pins(
    pinned: list[str],
    dock: list[str],
    removed: str,
    replacing: bool,
    has_user_layout: bool,
) -> tuple[list[str], list[str], bool]:
    """Return the pin lists after a PACKAGE_REMOVED event.

    Config-only pins are not rewritten. The third value says whether the
    saved user layout should be updated.
    """
    if not should_prune_user_pins(replacing) or not has_user_layout:
        return list(pinned), list(dock), False
    return without_package(pinned, removed), without_package(dock, removed), True
