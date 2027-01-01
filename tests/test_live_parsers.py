"""Live role parsers must not treat unrelated dumpsys text as holders."""

from cleanyourtablet.live import (
    parse_connectivity_vpn_owner,
    parse_device_admins,
    parse_enabled_admins_command,
    parse_home_activity,
    parse_role_holders,
    parse_vpn_packages,
)

EMPTY_DEVICE_POLICY = """
Current Device Policy Manager state:
  Immutable state:
    mHasFeature=true
    mIsWatch=false
    mIsAutomotive=false
    mHasTelephonyFeature=false
    mSafetyChecker=null



  Enabled Device Admins (User 0, provisioningState: 0):

    mPasswordOwner=-1
    mPasswordTokenHandle=0
    mAppsSuspended=false
    mUserSetupComplete=true
    mAffiliationIds={}
    mNewUserDisclaimer=null


  Constants:
    DAS_DIED_SERVICE_RECONNECT_BACKOFF_SEC: 3600
  ...
  Local Policies:
  ...
"""

NOISY_DEVICE_POLICY = (
    EMPTY_DEVICE_POLICY
    + """
  Device Owner Type:
  com.google.android.youtube/com.google.android.apps.youtube.app.watchwhile.WatchWhileActivity
  com.google.android.gm/.ConversationListActivityGmail
  com.google.android.apps.maps/com.google.android.maps.MapsActivity
"""
)

POSITIVE_DEVICE_POLICY = """
Current Device Policy Manager state:
  Enabled Device Admins (User 0, provisioningState: 0):
    com.example.admin/.AdminReceiver:
      uid=10123
      testOnlyAdmin=false
    com.example.other/com.example.other.PolicyReceiver:
      uid=10124
    mPasswordOwner=-1
  Constants:
    DAS_DIED_SERVICE_RECONNECT_BACKOFF_SEC: 3600
  com.google.android.youtube/com.google.android.youtube.HomeActivity
"""


def test_empty_device_policy_dump_has_no_admins():
    assert parse_device_admins(EMPTY_DEVICE_POLICY) == set()


def test_device_policy_ignores_component_lines_outside_enabled_admins_block():
    assert parse_device_admins(NOISY_DEVICE_POLICY) == set()


def test_device_policy_reads_only_enabled_admin_components():
    assert parse_device_admins(POSITIVE_DEVICE_POLICY) == {
        "com.example.admin",
        "com.example.other",
    }


def test_list_admins_command_parses_component_or_package_lines():
    output = "com.example.admin/.AdminReceiver\ncom.example.other\n"
    assert parse_enabled_admins_command(output) == {"com.example.admin", "com.example.other"}
    assert parse_enabled_admins_command("No admins\n") == set()


def test_vpn_parser_ignores_unrelated_vpn_tokens():
    dumpsys = """
VPN manager state:
  mAlwaysOnPackage=null
  NetworkAgentInfo{ ni{[type: WIFI]} } com.google.android.youtube
  something vpn related com.google.android.apps.maps
"""
    assert parse_vpn_packages(always_on="null", connectivity=dumpsys) == set()


def test_vpn_parser_uses_always_on_setting_and_connectivity_owner():
    connectivity = """
Active default network: 100
NetworkAgentInfo{network{100}  ni{[type: VPN[] state: CONNECTED]} }
  Vpn:
    mOwnerUid=10111
    mPackage=com.example.vpnclient
    Active VPN package: com.example.vpnclient
"""
    assert parse_connectivity_vpn_owner(connectivity) == {"com.example.vpnclient"}
    assert parse_vpn_packages(always_on="com.example.vpnclient", connectivity="") == {
        "com.example.vpnclient"
    }
    assert parse_vpn_packages(always_on="null", connectivity=connectivity) == {
        "com.example.vpnclient"
    }


def test_role_holders_ignore_error_text_and_keep_package_lines():
    output = "com.zui.launcher\ncmd: Can't find service: role\n"
    assert parse_role_holders(output) == {"com.zui.launcher"}
    assert parse_role_holders("No holder\n") == set()


def test_home_fallback_reads_package_name_only():
    output = """
priority=0 preferredOrder=0 match=0x108000 specificIndex=-1 isDefault=true
ActivityInfo:
  name=com.foo/.Bar
  packageName=com.zui.launcher
  applicationInfo=ApplicationInfo{com.google.android.youtube}
"""
    assert parse_home_activity(output) == {"com.zui.launcher"}
