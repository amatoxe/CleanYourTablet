"""Command-line interface for CleanYourTablet."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from cleanyourtablet import __version__
from cleanyourtablet.adb import Adb, AdbError
from cleanyourtablet.backup import latest_backup, load_record, update_actions, write_backup
from cleanyourtablet.device import DetectedDevice, detect, require_supported
from cleanyourtablet.floor import assert_plan_respects_floor, build_floor
from cleanyourtablet.launcher import LauncherError, cmd_launcher, refuse_disable_stock_while_cyt_home
from cleanyourtablet.live import collect_live_roles, collect_package_facts
from cleanyourtablet.paths import backup_dir, repo_root
from cleanyourtablet.plan import format_plan, plan_appliance, plan_standard
from cleanyourtablet.schema import SchemaError, find_list, find_profile, load_keep_groups, load_list, load_profile
from cleanyourtablet.shizuku import (
    ShizukuError,
    SignerMismatch,
    cmd_push_reapply,
    cmd_start,
    cmd_status,
)
from cleanyourtablet.shizuku import cmd_install as shizuku_install


def _adb(args: argparse.Namespace) -> Adb:
    return Adb(serial=getattr(args, "serial", None))


def cmd_devices(args: argparse.Namespace) -> int:
    adb = _adb(args)
    rows = adb.devices()
    if not rows:
        print("No devices. Pair Wireless debugging or plug in USB debugging.")
        return 1
    for serial, state in rows:
        print(f"{serial}\t{state}")
    return 0


def cmd_pair(args: argparse.Namespace) -> int:
    adb = Adb()
    print(adb.pair(args.endpoint, args.code).strip())
    if args.connect:
        print(adb.connect(args.connect).strip())
    return 0


def cmd_connect(args: argparse.Namespace) -> int:
    adb = Adb()
    print(adb.connect(args.endpoint).strip())
    return 0


def _print_probe(detected: DetectedDevice) -> None:
    info = detected.info
    print(f"serial:      {info.serial}")
    print(f"model:       {info.model}")
    print(f"product:     {info.product}")
    print(f"device:      {info.device}")
    print(f"brand:       {info.brand or '(unknown)'}")
    print(f"android:     {info.android} (SDK {info.sdk})")
    print(f"skin:        {detected.skin} {detected.skin_version}".rstrip())
    print(f"oem:         {detected.oem}")
    print(f"list:        {detected.list_name or '(none matched; pass --list)'}")
    print(f"support:     {detected.support}")
    print(f"method:      {detected.method}")
    print(f"fingerprint: {info.fingerprint}")
    print(f"pairing:     {detected.quick_start}")
    if detected.reason:
        print(f"note:        {detected.reason}")


def cmd_probe(args: argparse.Namespace) -> int:
    detected = detect(_adb(args).probe())
    _print_probe(detected)
    if not detected.can_apply:
        print(f"error: {detected.reason}", file=sys.stderr)
        return 2
    return 0


def _split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def _confidence_hints(model_list, installed: set[str]) -> list[dict[str, str]]:
    hints = []
    if model_list is None:
        return hints
    for entry in model_list.packages:
        if entry.id in installed:
            hints.append(
                {
                    "package": entry.id,
                    "current": entry.confidence,
                    "suggested": "high",
                    "reason": "Confirmed present on this tablet.",
                }
            )
    return hints


def cmd_discover(args: argparse.Namespace) -> int:
    adb = _adb(args)
    detected = detect(adb.probe())
    require_supported(detected)
    info = detected.info
    installed = adb.list_packages()
    disabled = set(adb.list_packages("-d"))
    system = set(adb.list_packages("-s"))
    third = set(adb.list_packages("-3"))
    rows = []
    for package in installed:
        rows.append(
            {
                "package": package,
                "state": "disabled" if package in disabled else "enabled",
                "kind": "system" if package in system else "user" if package in third else "unknown",
            }
        )
    profile_name = args.profile or "kimi-appliance"
    profile = load_profile(find_profile(profile_name))
    missing_profile = [app.package for app in profile.keep if app.package not in set(installed)]
    model_list = None
    list_name = detected.list_name
    if list_name:
        model_list = load_list(find_list(list_name))
    hints = _confidence_hints(model_list, set(installed))
    payload = {
        "device": {
            "serial": info.serial,
            "model": info.model,
            "product": info.product,
            "device": info.device,
            "android": info.android,
            "sdk": info.sdk,
            "fingerprint": info.fingerprint,
            "brand": info.brand,
            "skin": detected.skin,
            "skin_version": detected.skin_version,
            "oem": detected.oem,
            "list": detected.list_name,
            "support": detected.support,
            "method": detected.method,
        },
        "packages": rows,
        "profile": profile.name,
        "missing_profile_apps": missing_profile,
        "list_confidence_hints": hints,
    }
    text = json.dumps(payload, indent=2) + "\n"
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"Wrote {len(rows)} packages to {out}")
    else:
        sys.stdout.write(text)
    print(
        f"{info.model} Android {info.android}: {len(rows)} packages, {len(disabled)} already disabled.",
        file=sys.stderr,
    )
    if missing_profile:
        print(f"Profile '{profile.name}' apps that are not installed:", file=sys.stderr)
        for package in missing_profile:
            print(f"  - {package}", file=sys.stderr)
    if hints:
        print("List confidence hints for packages confirmed present:", file=sys.stderr)
        for hint in hints:
            print(
                f"  - {hint['package']}: {hint['current']} -> {hint['suggested']} ({hint['reason']})",
                file=sys.stderr,
            )
    return 0


def _load_state(adb: Adb) -> dict[str, str]:
    installed = adb.list_packages()
    disabled = set(adb.list_packages("-d"))
    return {package: ("disabled" if package in disabled else "enabled") for package in installed}


def _resolve_list(args: argparse.Namespace, detected: DetectedDevice):
    name = args.list or detected.list_name
    if not name:
        raise SchemaError(
            f"No model list matched {detected.info.model}. Pass --list with a known list name."
        )
    return load_list(find_list(name))


def _resolve_mode(args: argparse.Namespace) -> str:
    mode = args.mode
    profile_passed = bool(getattr(args, "profile_passed", False))
    if profile_passed and mode in {None, "standard"} and not getattr(args, "mode_passed", False):
        return "appliance"
    return mode or "standard"


def _build_plan(args: argparse.Namespace, adb: Adb, detected: DetectedDevice):
    state = _load_state(adb)
    mode = _resolve_mode(args)
    model_list = _resolve_list(args, detected) if (args.list or detected.list_name or mode == "standard") else None
    if mode == "standard":
        if model_list is None:
            model_list = _resolve_list(args, detected)
        return (
            plan_standard(
                state,
                model_list,
                include_advanced=args.include_advanced,
                oem=detected.oem,
                method=detected.method,
            ),
            model_list,
            None,
        )
    profile_name = args.profile or "kimi-appliance"
    profile = load_profile(find_profile(profile_name))
    facts = collect_package_facts(adb)
    roles = collect_live_roles(adb)
    extra_keep = _split_csv(getattr(args, "keep", None))
    keep_groups = _split_csv(getattr(args, "keep_group", None))
    user_packages = set(adb.list_packages("-3"))
    return (
        plan_appliance(
            state,
            profile,
            model_list,
            oem=detected.oem,
            method=detected.method,
            include_advanced=args.include_advanced,
            facts=facts,
            roles=roles,
            extra_keep=extra_keep,
            keep_groups=keep_groups,
            user_packages=user_packages,
        ),
        model_list,
        profile,
    )


def _change_package(adb: Adb, package: str, method: str) -> tuple[str, str]:
    if method == "disable":
        return "disable", adb.disable_user(package).strip()
    if method == "uninstall-fallback":
        try:
            return "disable", adb.disable_user(package).strip()
        except AdbError as disable_error:
            try:
                return "uninstall", adb.uninstall_user(package).strip()
            except AdbError as uninstall_error:
                raise AdbError(f"{disable_error}; uninstall fallback failed: {uninstall_error}") from uninstall_error
    raise SchemaError(f"No apply method for this tablet: {method}")


def cmd_plan(args: argparse.Namespace) -> int:
    adb = _adb(args)
    detected = detect(adb.probe())
    require_supported(detected)
    plan, _, _ = _build_plan(args, adb, detected)
    print(format_plan(plan, explain=bool(getattr(args, "explain", False))))
    return 0


def cmd_apply(args: argparse.Namespace) -> int:
    adb = _adb(args)
    detected = detect(adb.probe())
    require_supported(detected)
    info = detected.info
    plan, _, _ = _build_plan(args, adb, detected)
    print(format_plan(plan, explain=bool(getattr(args, "explain", False))))
    if not args.yes:
        verb = "change" if detected.method == "uninstall-fallback" else "disable"
        print(f"\nDry-run. Re-run with --yes to {verb} the packages above.")
        return 0
    floor = plan.floor or build_floor(oem=detected.oem)
    assert_plan_respects_floor(plan.disable_ids(), floor)
    disabled_now = adb.list_packages("-d")
    path = write_backup(adb, info, disabled_now, plan.disable_ids(), plan.mode)
    print(f"\nBackup written to {path}")
    failed: list[str] = []
    actions: dict[str, str] = {}
    for item in plan.disable:
        if floor.is_protected(item.package):
            failed.append(item.package)
            print(f"refused  {item.package}  (safety floor)")
            continue
        try:
            refuse_disable_stock_while_cyt_home(adb, item.package)
            action, out = _change_package(adb, item.package, detected.method)
        except (AdbError, SchemaError) as exc:
            failed.append(item.package)
            print(f"failed   {item.package}  {exc}")
            continue
        actions[item.package] = action
        print(f"{action:<8} {item.package}  {out}")
    update_actions(path, actions)
    print("\nWait about 15 seconds before a reboot so Android can write package state.")
    print(f"Undo with: cyt restore --backup {path} --yes")
    return 1 if failed else 0


def cmd_restore(args: argparse.Namespace) -> int:
    path = Path(args.backup) if args.backup else latest_backup()
    record = load_record(path)
    packages = list(record.get("disabled_by_cmt", []))
    actions = record.get("actions") or {package: "disable" for package in packages}
    print(f"Restore from {path}")
    print(f"Would restore {len(packages)} packages:")
    for package in packages:
        action = actions.get(package, "disable")
        verb = "reinstall" if action == "uninstall" else "re-enable"
        print(f"  - {package} ({verb})")
    if not args.yes:
        print("\nDry-run. Re-run with --yes to restore.")
        return 0
    adb = _adb(args)
    adb.ensure_device()
    failed = 0
    for package in packages:
        action = actions.get(package, "disable")
        try:
            if action == "uninstall":
                out = adb.install_existing(package).strip()
                print(f"reinstalled {package}  {out}")
            else:
                out = adb.enable(package).strip()
                print(f"enabled  {package}  {out}")
        except AdbError as exc:
            failed += 1
            print(f"failed   {package}  {exc}")
    return 1 if failed else 0


def cmd_shizuku(args: argparse.Namespace) -> int:
    adb = _adb(args)
    action = args.shizuku_command
    if action == "install":
        return shizuku_install(adb, yes=bool(args.yes))
    if action == "start":
        return cmd_start(adb, yes=bool(args.yes))
    if action == "status":
        return cmd_status(adb)
    if action == "push-reapply":
        backup = Path(args.backup) if getattr(args, "backup", None) else None
        return cmd_push_reapply(adb, yes=bool(args.yes), backup=backup)
    raise SchemaError(f"Unknown shizuku command: {action}")


def cmd_check(args: argparse.Namespace) -> int:
    adb = _adb(args)
    detected = detect(adb.probe())
    require_supported(detected)
    model_list = _resolve_list(args, detected)
    state = _load_state(adb)
    wanted = [
        entry
        for entry in model_list.packages
        if entry.standard and entry.safety in {"recommended", "unlisted"}
    ]
    back = []
    missing = []
    for entry in wanted:
        if entry.id not in state:
            missing.append(entry.id)
        elif state[entry.id] == "enabled":
            back.append(entry.id)
    print(f"Checked {model_list.model} against the standard list.")
    print(f"Still disabled or absent is fine. These standard packages are enabled again: {len(back)}")
    for package in back:
        print(f"  - {package}")
    if missing:
        print(f"On the list but not installed: {len(missing)}")
    if args.fix and back:
        print("Re-apply with: cyt apply --mode standard --yes")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cyt",
        description=(
            "CleanYourTablet: debloat an Android tablet over ADB. Dry-run by default. "
            "Disable where the skin allows it; HyperOS uses a restorable uninstall fallback."
        ),
    )
    parser.add_argument("--version", action="version", version=f"CleanYourTablet {__version__}")
    parser.add_argument("--serial", help="ADB serial, if more than one device is connected")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("devices", help="List connected ADB devices").set_defaults(func=cmd_devices)

    pair = sub.add_parser("pair", help="Pair Wireless debugging with a pairing code")
    pair.add_argument("endpoint", help="IP:pairing-port from Pair device with pairing code")
    pair.add_argument("code", help="Six-digit pairing code")
    pair.add_argument("--connect", help="IP:connection-port from the Wireless debugging screen")
    pair.set_defaults(func=cmd_pair)

    connect = sub.add_parser("connect", help="Connect to an already paired Wireless debugging port")
    connect.add_argument("endpoint", help="IP:port")
    connect.set_defaults(func=cmd_connect)

    sub.add_parser("probe", help="Print model, skin, matched list, and whether apply is supported").set_defaults(
        func=cmd_probe
    )

    discover = sub.add_parser("discover", help="Dump the real package list from the tablet")
    discover.add_argument("--out", help="Write JSON to this file instead of stdout")
    discover.add_argument(
        "--profile",
        default="kimi-appliance",
        help="Appliance profile whose keep apps should be checked. Defaults to kimi-appliance.",
    )
    discover.set_defaults(func=cmd_discover)

    def add_plan_flags(target: argparse.ArgumentParser) -> None:
        target.add_argument(
            "--mode",
            choices=("standard", "appliance"),
            default=None,
            help="Plan mode. Defaults to standard. Passing --profile implies appliance.",
        )
        target.add_argument("--list", default=None, help="Model list name. Defaults to the list matched by probe.")
        target.add_argument(
            "--profile",
            default=None,
            help="Appliance profile name. Passing --profile implies --mode appliance. Appliance defaults to kimi-appliance.",
        )
        target.add_argument(
            "--include-advanced",
            action="store_true",
            help="Also consider packages rated Advanced or Expert, and unrated packages. Unsafe packages are never disabled.",
        )
        target.add_argument(
            "--keep",
            default=None,
            help="Comma-separated packages to keep in appliance mode, in addition to the profile.",
        )
        groups = ", ".join(sorted(load_keep_groups()))
        target.add_argument(
            "--keep-group",
            default=None,
            help=f"Comma-separated opt-in keep groups for appliance mode. Known groups: {groups}.",
        )
        target.add_argument(
            "--explain",
            action="store_true",
            help="Print every kept package with the reason it is kept.",
        )

    plan = sub.add_parser(
        "plan",
        help="Print the dry-run plan. Defaults to standard mode unless --profile is passed.",
    )
    add_plan_flags(plan)
    plan.set_defaults(func=cmd_plan)

    apply_cmd = sub.add_parser(
        "apply",
        help="Print the plan, and disable packages only with --yes. Defaults to standard mode unless --profile is passed.",
    )
    add_plan_flags(apply_cmd)
    apply_cmd.add_argument("--yes", action="store_true", help="Actually disable packages")
    apply_cmd.set_defaults(func=cmd_apply)

    restore = sub.add_parser("restore", help="Re-enable packages from a backup")
    restore.add_argument("--backup", help="Backup folder. Defaults to the latest backup.")
    restore.add_argument("--yes", action="store_true", help="Actually re-enable packages")
    restore.set_defaults(func=cmd_restore)

    check = sub.add_parser("check", help="See what a firmware update turned back on")
    check.add_argument("--list", default=None, help="Model list name. Defaults to the list matched by probe.")
    check.add_argument("--fix", action="store_true", help="Print the apply command if anything came back")
    check.set_defaults(func=cmd_check)

    shizuku = sub.add_parser("shizuku", help="Optional Shizuku Next install, start, status, and on-device re-apply")
    shizuku_sub = shizuku.add_subparsers(dest="shizuku_command", required=True)
    shizuku_install_cmd = shizuku_sub.add_parser(
        "install",
        help="Download the latest Shizuku Next APK and install it. Dry-run unless --yes.",
    )
    shizuku_install_cmd.add_argument("--yes", action="store_true", help="Actually install the APK")
    shizuku_install_cmd.set_defaults(func=cmd_shizuku)
    shizuku_start = shizuku_sub.add_parser(
        "start",
        help="Start the Shizuku server over ADB with libshizuku.so. Dry-run unless --yes.",
    )
    shizuku_start.add_argument("--yes", action="store_true", help="Actually start the server")
    shizuku_start.set_defaults(func=cmd_shizuku)
    shizuku_sub.add_parser(
        "status",
        help="Show whether Shizuku Next is installed, its version, server state, and granted apps",
    ).set_defaults(func=cmd_shizuku)
    shizuku_push = shizuku_sub.add_parser(
        "push-reapply",
        help="Push the last applied package list and reapply.sh to the tablet. Dry-run unless --yes.",
    )
    shizuku_push.add_argument("--backup", help="Backup folder. Defaults to the latest backup.")
    shizuku_push.add_argument("--yes", action="store_true", help="Actually push the files")
    shizuku_push.set_defaults(func=cmd_shizuku)

    launcher = sub.add_parser("launcher", help="Build, install, and configure the tablet home launcher")
    launcher_sub = launcher.add_subparsers(dest="launcher_command", required=True)
    launcher_build = launcher_sub.add_parser(
        "build",
        help="Build the launcher APK with Gradle. Dry-run unless --yes.",
    )
    launcher_build.add_argument("--yes", action="store_true", help="Actually run the Gradle build")
    launcher_build.set_defaults(func=cmd_launcher)
    launcher_install = launcher_sub.add_parser(
        "install",
        help="Install the launcher and set it as the default home. Dry-run unless --yes.",
    )
    launcher_install.add_argument("--yes", action="store_true", help="Actually install and set the default home")
    launcher_install.set_defaults(func=cmd_launcher)
    launcher_restore = launcher_sub.add_parser(
        "restore-home",
        help="Set the previous home activity back. Dry-run unless --yes.",
    )
    launcher_restore.add_argument("--yes", action="store_true", help="Actually restore the previous home")
    launcher_restore.set_defaults(func=cmd_launcher)
    launcher_push = launcher_sub.add_parser(
        "push-config",
        help="Push a launcher config.json to the tablet. Dry-run unless --yes.",
    )
    launcher_push.add_argument(
        "--config",
        default=None,
        help="Path to config.json. Defaults to launcher/configs/kimi-appliance/config.json.",
    )
    launcher_push.add_argument("--yes", action="store_true", help="Actually push the config")
    launcher_push.set_defaults(func=cmd_launcher)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    raw = argv if argv is not None else sys.argv[1:]
    args.profile_passed = "--profile" in raw
    args.mode_passed = "--mode" in raw
    if getattr(args, "mode", None) is None and args.command in {"plan", "apply"}:
        args.mode = "appliance" if args.profile_passed else "standard"
    try:
        return args.func(args)
    except (AdbError, SchemaError, FileNotFoundError, ShizukuError, SignerMismatch, LauncherError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("stopped", file=sys.stderr)
        return 130


# Imported by tests that want the repo root without running a command.
ROOT = repo_root
BACKUP = backup_dir
