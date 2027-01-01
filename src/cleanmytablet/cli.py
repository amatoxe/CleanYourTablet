"""Command-line interface for cleanmytablet."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from cleanmytablet import __version__
from cleanmytablet.adb import Adb, AdbError
from cleanmytablet.backup import latest_backup, load_record, write_backup
from cleanmytablet.floor import assert_plan_respects_floor, build_floor
from cleanmytablet.paths import backup_dir, repo_root
from cleanmytablet.plan import format_plan, plan_appliance, plan_standard
from cleanmytablet.schema import SchemaError, find_list, find_profile, load_list, load_profile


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


def cmd_probe(args: argparse.Namespace) -> int:
    info = _adb(args).probe()
    print(f"serial:      {info.serial}")
    print(f"model:       {info.model}")
    print(f"product:     {info.product}")
    print(f"device:      {info.device}")
    print(f"android:     {info.android} (SDK {info.sdk})")
    print(f"fingerprint: {info.fingerprint}")
    return 0


def cmd_discover(args: argparse.Namespace) -> int:
    adb = _adb(args)
    info = adb.probe()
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
    payload = {
        "device": {
            "serial": info.serial,
            "model": info.model,
            "product": info.product,
            "device": info.device,
            "android": info.android,
            "sdk": info.sdk,
            "fingerprint": info.fingerprint,
        },
        "packages": rows,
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
    return 0


def _load_state(adb: Adb) -> dict[str, str]:
    installed = adb.list_packages()
    disabled = set(adb.list_packages("-d"))
    return {package: ("disabled" if package in disabled else "enabled") for package in installed}


def _build_plan(args: argparse.Namespace, adb: Adb):
    state = _load_state(adb)
    model_list = load_list(find_list(args.list)) if args.list else None
    if args.mode == "standard":
        if model_list is None:
            model_list = load_list(find_list("lenovo-idea-tab"))
        return plan_standard(state, model_list, include_advanced=args.include_advanced), model_list, None
    profile = load_profile(find_profile(args.profile))
    return plan_appliance(state, profile, model_list), model_list, profile


def cmd_plan(args: argparse.Namespace) -> int:
    adb = _adb(args)
    adb.ensure_device()
    plan, _, _ = _build_plan(args, adb)
    print(format_plan(plan))
    return 0


def cmd_apply(args: argparse.Namespace) -> int:
    adb = _adb(args)
    info = adb.probe()
    plan, _, _ = _build_plan(args, adb)
    print(format_plan(plan))
    if not args.yes:
        print("\nDry-run. Re-run with --yes to disable the packages above.")
        return 0
    floor = plan.floor or build_floor()
    assert_plan_respects_floor(plan.disable_ids(), floor)
    disabled_now = adb.list_packages("-d")
    path = write_backup(adb, info, disabled_now, plan.disable_ids(), plan.mode)
    print(f"\nBackup written to {path}")
    failed: list[str] = []
    for item in plan.disable:
        if floor.is_protected(item.package):
            failed.append(item.package)
            print(f"refused  {item.package}  (safety floor)")
            continue
        try:
            out = adb.disable_user(item.package).strip()
        except AdbError as exc:
            failed.append(item.package)
            print(f"failed   {item.package}  {exc}")
            continue
        print(f"disabled {item.package}  {out}")
    print("\nWait about 15 seconds before a reboot so Android can write package state.")
    print(f"Undo with: cmt restore --backup {path} --yes")
    return 1 if failed else 0


def cmd_restore(args: argparse.Namespace) -> int:
    path = Path(args.backup) if args.backup else latest_backup()
    record = load_record(path)
    packages = list(record.get("disabled_by_cmt", []))
    print(f"Restore from {path}")
    print(f"Would re-enable {len(packages)} packages:")
    for package in packages:
        print(f"  - {package}")
    if not args.yes:
        print("\nDry-run. Re-run with --yes to restore.")
        return 0
    adb = _adb(args)
    adb.ensure_device()
    failed = 0
    for package in packages:
        try:
            out = adb.enable(package).strip()
            print(f"enabled  {package}  {out}")
        except AdbError as exc:
            failed += 1
            print(f"failed   {package}  {exc}")
    return 1 if failed else 0


def cmd_check(args: argparse.Namespace) -> int:
    adb = _adb(args)
    adb.ensure_device()
    model_list = load_list(find_list(args.list))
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
        print("Re-apply with: cmt apply --mode standard --yes")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cmt",
        description="Debloat an Android tablet over ADB. Dry-run by default. Disable, never uninstall.",
    )
    parser.add_argument("--version", action="version", version=f"cleanmytablet {__version__}")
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

    sub.add_parser("probe", help="Print model, Android version, and fingerprint").set_defaults(func=cmd_probe)

    discover = sub.add_parser("discover", help="Dump the real package list from the tablet")
    discover.add_argument("--out", help="Write JSON to this file instead of stdout")
    discover.set_defaults(func=cmd_discover)

    def add_plan_flags(target: argparse.ArgumentParser) -> None:
        target.add_argument("--mode", choices=("standard", "appliance"), default="standard")
        target.add_argument("--list", default="lenovo-idea-tab", help="Model list name")
        target.add_argument("--profile", default="kimi-appliance", help="Appliance profile name")
        target.add_argument(
            "--include-advanced",
            action="store_true",
            help="In standard mode, also disable packages rated Advanced",
        )

    plan = sub.add_parser("plan", help="Print the dry-run plan")
    add_plan_flags(plan)
    plan.set_defaults(func=cmd_plan)

    apply_cmd = sub.add_parser("apply", help="Print the plan, and disable packages only with --yes")
    add_plan_flags(apply_cmd)
    apply_cmd.add_argument("--yes", action="store_true", help="Actually disable packages")
    apply_cmd.set_defaults(func=cmd_apply)

    restore = sub.add_parser("restore", help="Re-enable packages from a backup")
    restore.add_argument("--backup", help="Backup folder. Defaults to the latest backup.")
    restore.add_argument("--yes", action="store_true", help="Actually re-enable packages")
    restore.set_defaults(func=cmd_restore)

    check = sub.add_parser("check", help="See what a firmware update turned back on")
    check.add_argument("--list", default="lenovo-idea-tab")
    check.add_argument("--fix", action="store_true", help="Print the apply command if anything came back")
    check.set_defaults(func=cmd_check)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (AdbError, SchemaError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("stopped", file=sys.stderr)
        return 130


# Imported by tests that want the repo root without running a command.
ROOT = repo_root
BACKUP = backup_dir
