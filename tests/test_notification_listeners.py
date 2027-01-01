"""Appliance mode keeps notification listeners only when they are not recommended."""

from cleanyourtablet.live import LiveRoles, PackageFacts
from cleanyourtablet.paths import lists_dir, profiles_dir
from cleanyourtablet.plan import format_plan, plan_appliance
from cleanyourtablet.schema import load_list, load_profile


def _plan(installed, roles, extra_keep=None, keep_groups=None):
    profile = load_profile(profiles_dir() / "kimi-appliance.json")
    model = load_list(lists_dir() / "lenovo-idea-tab-pro.json")
    facts = {
        package: PackageFacts(package=package, partition="system", user_id=10100)
        for package in installed
    }
    return plan_appliance(
        installed,
        profile,
        model,
        oem="lenovo",
        facts=facts,
        roles=roles,
        extra_keep=extra_keep,
        keep_groups=keep_groups,
    )


def test_recommended_notification_listener_is_disabled():
    installed = {
        "com.android.settings": "enabled",
        "com.zui.launcher": "enabled",
        "com.motorola.mobiledesktop": "enabled",
        "com.motorola.mobiledesktop.core": "enabled",
        "com.moonshot.kimichat": "enabled",
    }
    roles = LiveRoles(
        home={"com.zui.launcher"},
        notification_listeners={"com.motorola.mobiledesktop"},
    )
    plan = _plan(installed, roles)
    assert "com.motorola.mobiledesktop" in plan.disable_ids()
    reason = next(item.reason for item in plan.disable if item.package == "com.motorola.mobiledesktop")
    assert "notification listener" in reason.lower()
    explained = format_plan(plan, explain=True)
    assert "com.motorola.mobiledesktop" in explained
    assert "notification listener" in explained.lower()


def test_unknown_notification_listener_is_kept():
    installed = {
        "com.android.settings": "enabled",
        "com.zui.launcher": "enabled",
        "com.example.unknownlistener": "enabled",
    }
    roles = LiveRoles(notification_listeners={"com.example.unknownlistener"})
    plan = _plan(installed, roles)
    assert "com.example.unknownlistener" not in plan.disable_ids()
    kept = {item.package: item.reason for item in plan.keep}
    assert "com.example.unknownlistener" in kept
    assert "notification listener" in kept["com.example.unknownlistener"].lower()


def test_keep_list_notification_listener_is_kept():
    installed = {
        "com.android.settings": "enabled",
        "com.zui.launcher": "enabled",
        "com.motorola.mobiledesktop": "enabled",
    }
    roles = LiveRoles(notification_listeners={"com.motorola.mobiledesktop"})
    plan = _plan(installed, roles, extra_keep=["com.motorola.mobiledesktop"])
    assert "com.motorola.mobiledesktop" not in plan.disable_ids()
    kept = {item.package: item.reason for item in plan.keep}
    assert "com.motorola.mobiledesktop" in kept


def test_stock_zui_launchers_stay_out_of_the_disable_plan():
    installed = {
        "com.android.settings": "enabled",
        "com.zui.launcher": "enabled",
        "com.zui.desktoplauncher": "enabled",
        "com.motorola.mobiledesktop": "enabled",
    }
    roles = LiveRoles(
        home={"com.zui.launcher"},
        notification_listeners={
            "com.zui.launcher",
            "com.zui.desktoplauncher",
            "com.motorola.mobiledesktop",
        },
    )
    plan = _plan(installed, roles)
    disabled = set(plan.disable_ids())
    assert "com.zui.launcher" not in disabled
    assert "com.zui.desktoplauncher" not in disabled
    assert "com.motorola.mobiledesktop" in disabled
