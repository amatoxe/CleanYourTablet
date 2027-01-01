# CleanYourTablet

Debloat an Android tablet over Wi-Fi. A small Python client talks to the tablet
through ADB, including paired Wireless debugging. It disables vetted packages
with `pm disable-user --user 0` where the skin allows that, takes a backup
first, and puts everything back with one restore command. HyperOS refuses
disable, so those tablets use `pm uninstall -k --user 0` and restore with
`cmd package install-existing --user 0`.

**No root, dry-run by default, and a one-line undo.**

Inspired by [CleanYourTV](https://github.com/Gathin23/cleanyourtv) ([cleanyour.tv](https://cleanyour.tv)):
same idea, tablets instead of TVs. The home launcher borrows CleanYourTV's
config-push and content-provider pattern under the MIT license, then redesigns
the screen for touch. See [NOTICE](NOTICE).

On-device alternative: [Canta](https://github.com/samolego/Canta) with Shizuku,
which uses the Universal Debloat List on the tablet itself.

## Supported tablets

| Tablet | Model numbers | Status |
|---|---|---|
| Samsung Galaxy Tab A9 / A9+ | SM-X110, SM-X115, SM-X210, SM-X216 | Supported |
| Samsung Galaxy Tab A11 / A11+ | SM-X133, SM-X135, SM-X230, SM-X236 | Supported |
| Samsung Galaxy Tab S10 Lite | SM-X400, SM-X406 | Supported |
| Lenovo Idea Tab | TB336FU, TB336ZU | Supported |
| Lenovo Idea Tab Pro | TB373FU | Supported, tested on a real device |
| Xiaomi Redmi Pad 2 / Redmi Pad SE 8.7 | see [`lists/devices.json`](lists/devices.json) | Supported on HyperOS 2 and 3, refused on HyperOS 4 |
| Amazon Fire HD 8 / HD 10 | | Refused: Fire OS is not supported |

Other Android tablets work with `./cyt discover` and `--list`. See [Popular tablets](#popular-tablets-2025-and-2026) for why these models.

## Quick start

You need a computer on the same Wi-Fi as the tablet, Python 3.10 or newer, and
Android platform-tools (`adb`).

| Where | What to do |
|---|---|
| **1. On the tablet** | On Samsung and Lenovo: Settings → About tablet → tap **Build number** seven times. On Xiaomi / Redmi HyperOS: tap **OS version** seven times; Developer options is under **Additional settings**, and Build number does nothing. Then turn on **Wireless debugging** → **Pair device with pairing code**. Note the pairing IP:port, the six-digit code, and the separate IP:port on the Wireless debugging screen. `./cyt probe` prints the path for the connected tablet. |
| **2. Pair** | `adb pair 192.168.1.50:37123` then the code. Then `adb connect 192.168.1.50:41234` with the port from the main Wireless debugging screen. Accept the prompt on the tablet. |
| **3. Look first** | `./cyt probe` and `./cyt discover --out discoveries/<model>.json`. Probe names the skin, the matched list, and whether apply is supported. The lists were built without the tablets in hand. Discover is how the real package names get checked. |
| **4. Plan, then apply** | `./cyt apply --mode standard` prints the plan and changes nothing. `./cyt apply --mode standard --yes` applies it. |

USB debugging works too: plug in, accept the prompt, skip pairing.

A coding assistant can do the same job from [`PROMPT.md`](PROMPT.md).

## Security notes

- Wireless debugging only lets in computers you've paired. Leaving it on is fine. If you're on a shared network and don't need it, you can switch it off between sessions.
- `cyt` never needs root and never sends anything off your computer. It only talks to the tablet over ADB.
- The launcher has no INTERNET permission. Its config provider only accepts writes from callers holding `WRITE_SECURE_SETTINGS`, which in practice means the ADB shell, and it only reads and writes `config.json` and `wallpaper.jpg`.
- Shizuku is optional. The launcher uses it only to read status and never asks for a Shizuku grant. Grant Shizuku only to apps you trust, because a granted app gets ADB-level access.

## Modes

### Standard

Removes OEM and Google bloat, trackers, ads, and promo apps, and leaves a
normal usable tablet: Settings, the keyboard, Chrome, Gmail, Photos, the
camera, the pen, and the updater stay.

```bash
./cyt apply --mode standard
./cyt apply --mode standard --yes
```

`probe` picks the list from the model number. TB336FU and TB336ZU use `lenovo-idea-tab`. TB373FU uses `lenovo-idea-tab-pro`, built from a real Idea Tab Pro package scan. Pass `--list` to override it.
Each entry cites where its safety call comes from, usually
[Universal Android Debloater Next Generation](https://github.com/Universal-Debloater-Alliance/universal-android-debloater-next-generation),
and how sure we are that the package is on this tablet. Confidence is
**medium** or **low** until discover confirms the package on that tablet.

Standard mode applies only `recommended` and `unlisted` entries marked for
standard. `advanced`, `expert`, and `unsafe` stay. UAD-NG rates Lenovo User
Experience (`com.lenovo.ue.device`) **Unsafe**, so standard mode leaves it.

### Appliance / keep-only

The tablet exists for the apps you name. Appliance mode disables packages rated
`recommended` or `unlisted` on the matched model list, except the safety floor
and anything the live tablet is using: boot, ADB, Wi-Fi, the keyboard, Settings,
the package installer, the lock screen, the launcher, the updater, and whatever
a kept app needs (WebView, Play Services, Play Store, the file picker, VPN
dialogs). Unsafe packages are never disabled. Advanced, Expert, and unrated
packages stay unless you pass `--include-advanced`. Persistent packages, system
shared UIDs, APEX / Mainline modules, resource overlays, and packages that
currently provide HOME, the default browser, assistant, dialer, SMS, IME, TTS,
an enabled accessibility service, device admin, or VPN also stay. An enabled
notification listener stays only when it is on the keep list or another keep
role, or when it has no list entry or its list safety is not `recommended`.
A recommended listener such as Smart Connect is disabled, and the plan notes
that it was an active notification listener. Stock ZUI launchers stay so Home
can be restored. User-installed third-party apps that are not kept are disabled
and listed in their own plan section. `cyt plan --explain` prints every kept
package with the reason it stayed, and the disable reasons.

`./cyt plan` defaults to standard mode. Passing `--profile` implies appliance
mode.

```bash
./cyt apply --profile kimi-appliance
./cyt apply --profile kimi-appliance --yes
./cyt apply --mode appliance --profile kimi-appliance --keep-group browser,files
```

The example profile is a Kimi appliance: **Kimi**, **Kimi Claw**, and
**Tailscale**. See [`profiles/kimi-appliance.json`](profiles/kimi-appliance.json).

**Referral link:** new to Kimi? You can sign up with [my Kimi invite link](https://www.kimi.ai/activities/en/invite/share?scenario=subscribe&from=share_poster&invitation_code=W9ZDT8&sharetype=link). It's a referral link: if you subscribe through it, I may get Kimi membership credits. It costs you nothing extra, and the toolkit works the same without it.

<a href="https://www.kimi.ai/activities/en/invite/share?scenario=subscribe&from=share_poster&invitation_code=W9ZDT8&sharetype=link"><img src="docs/images/kimi-invite.jpg" alt="Kimi invite poster (referral link)" width="260"></a>

| App | Package | What the floor keeps for it |
|---|---|---|
| Kimi | `com.moonshot.kimichat` | WebView, Play Services, Play Store, file picker |
| Kimi Claw | `com.moonshot.kimiclaw` | The same, plus Settings for Accessibility. Confirmed from Play-index listings; the Play page itself was removed in July 2026, so check with discover. |
| Tailscale | `com.tailscale.ipn` | VPN dialogs and the network stack |

A profile can never disable a floor package. The plan is printed before
anything is touched.

## Undo

Keep the backup folder `apply --yes` writes under `backup/`.

```bash
./cyt restore
./cyt restore --yes
```

Restore re-enables packages this tool disabled, and reinstalls packages it
removed with the HyperOS fallback. Packages you had already turned off stay off.

## After a firmware update

```bash
./cyt check
./cyt apply --mode standard --yes
```

`check` lists standard packages the update turned back on.

If Shizuku Next is installed and running, `./cyt shizuku push-reapply --yes` also
writes an on-device script that can put the last applied plan back without a PC.
See [Shizuku Next](#shizuku-next).

## Commands

| Command | What it does |
|---|---|
| `./cyt pair IP:PORT CODE --connect IP:PORT` | Pair Wireless debugging, then connect. |
| `./cyt probe` | Model, skin, matched list, and whether apply is supported. Fire OS and HyperOS 4 exit non-zero. |
| `./cyt discover` | Dump the real package list. |
| `./cyt plan` | Dry-run plan. Defaults to standard. `--profile` implies appliance. |
| `./cyt apply` | Plan, and change packages only with `--yes`. |
| `./cyt restore` | Undo from the latest backup, only with `--yes`. |
| `./cyt check` | Compare the tablet with the standard list. |
| `./cyt shizuku install` | Download the latest Shizuku Next APK and install it with `--yes`. |
| `./cyt shizuku start` | Start the Shizuku server over ADB with `--yes`. |
| `./cyt shizuku status` | Installed version, server state, and apps granted Shizuku. |
| `./cyt shizuku push-reapply` | Push the last applied package list and `reapply.sh` with `--yes`. |
| `./cyt launcher build` | Build the home launcher APK with Gradle. Dry-run unless `--yes`. |
| `./cyt launcher install` | Print the current home, then install the launcher and set it as Home with `--yes`. |
| `./cyt launcher restore-home` | Set the previous home activity back with `--yes`. |
| `./cyt launcher push-config` | Push `launcher/configs/kimi-appliance/config.json` to the launcher with `--yes`. |

`python3 -m cleanyourtablet` works after `pip install -e .`. `tools/discover.py`
is the same dump as `cyt discover`.

## The Idea Tab Pro

| | |
|---|---|
| Product | Lenovo Idea Tab Pro, 12.7 inch |
| Model | **TB373FU** |
| SoC | MediaTek Dimensity 8300 (MT6897) |
| Android | The scanned unit runs Android 16, ZUI 17.5 |
| List | [`lists/lenovo-idea-tab-pro.json`](lists/lenovo-idea-tab-pro.json) |

The Pro list was built from a read-only package scan of a real TB373FU. Entries
confirmed on that tablet are marked high confidence. 17 of the 71 Idea Tab
(TB336FU) list entries are not on this tablet.

## The Idea Tab

| | |
|---|---|
| Product | Lenovo Idea Tab, 11 inch |
| Model | **TB336FU** (Wi-Fi), **TB336ZU** (5G). US example SKU ZAFR0912US, machine type ZAFR. |
| SoC | MediaTek Dimensity 6300 |
| Android | Android 15 or later, Lenovo ZUI 17. Some later builds report Android 16. |
| Sources | [Lenovo US page](https://www.lenovo.com/us/en/p/tablets/android-tablets/idea-tab-series/lenovo-idea-tab/len103l0028), [PSREF](https://psref.lenovo.com/Detail/Idea_Tab?M=ZAFR0912US) |

This list has not been applied to a real TB336FU in this repo. Run discover,
read the plan, then apply.

## Popular tablets, 2025 and 2026

IDC, Omdia, and Canalys publish tablet shipments by vendor, not by model.
The model list below uses the strongest named-model sources found for each
year, then drops duplicates. iPads are left out. Close calls that did not
make the ten: Lenovo Tab M8 4th Gen (Japan Android ranking, January 2025),
Redmi Pad SE 11-inch (same ranking), and Galaxy Tab S10 FE+ (US sales rank,
October 2026).

Vendor context: [IDC 4Q25](https://www.idc.com/resource-center/blog/global-tablet-shipments-rise-1-9-in-4q25-as-seasonal-demand-offsets-cooling-replacement-cycle/)
and [Omdia 2025](https://omdia.tech.informa.com/pr/2026/feb/global-tablet-shipments-grew-10percent-in-2025-as-market-nears-slowdown)
rank Samsung, Lenovo, and Xiaomi among the Android vendors. Amazon is a
retail leader even when its shipment rank is lower.

| Year | Model | Why it is on the list |
|---|---|---|
| 2025 | Galaxy Tab A9 | [Counterpoint India 2025](https://counterpointresearch.com/en/reports/India-Tablet-Market-Grows-2-percent-YoY-in-2025); [SamMobile](https://www.sammobile.com/news/samsung-led-indias-tablet-market-in-2025/) names Tab A9 as a top performer. |
| 2025 | Galaxy Tab A9+ | [ITmedia Japan Android ranking, January 2025](https://nlab.itmedia.co.jp/research/articles/3146121/) #1; [BCN Japan POS, May 2025](https://www.bcnretail.com/research/detail/20250602_521273.html) top Android tablet that week. |
| 2025 | Fire HD 10 (2023) | [Amazon Japan tablet ranking, October 2025](https://ipodtouching.info/?p=23892) #1. |
| 2025 | Fire HD 8 | Same Amazon Japan ranking #2. Also [ASInsight US Android tablets, July 2026](https://www.asinsight.com/report/US/android-tablet) #1. |
| 2025 | Redmi Pad SE 8.7 | Same Amazon Japan ranking #3. |
| 2025 | Redmi Pad 2 | Same Amazon Japan ranking lists “Redmi Pad SE 2” at #5, treated here as Redmi Pad 2. [Kakaku Japan, December 2026](https://kakaku.com/pc/pda/ranking_0030/) later ranks Redmi Pad 2 high among tablets. |
| 2026 | Galaxy Tab A11+ | [Ranked by Sales, October 2026](https://rankedbysales.com/smart-speakers-streaming/tablets/) #1 tablet; ASInsight July 2026 #2 Android tablet. |
| 2026 | Galaxy Tab A11 | Ranked by Sales October 2026 #4 and #5. |
| 2026 | Lenovo Idea Tab | ASInsight July 2026 #3; Ranked by Sales October 2026 #10. |
| 2026 | Galaxy Tab S10 Lite | ASInsight July 2026 #4; Ranked by Sales October 2026 #9. |

Fire HD 8 is the duplicate across the two years, so the set is ten models.

### What the tool does on each skin

| Skin | Wireless debugging | Removal | Restore |
|---|---|---|---|
| One UI (Galaxy Tab) | Build number, then Wireless debugging. Pairing matches the quick start. `pm` commands use `--user 0` so a Knox user does not break the package list. | `pm disable-user --user 0`. Android 17 still allows disable on Samsung; this tool does not uninstall there. | `pm enable --user 0` |
| ZUI (Lenovo Idea Tab) | Build number, then Wireless debugging. | `pm disable-user --user 0` | `pm enable --user 0` |
| HyperOS 2 / 3 | Tap **OS version**, not Build number. Developer options is under Additional settings. | Disable is refused (`SecurityException: Cannot disable system packages`). Fallback: `pm uninstall -k --user 0`. | `cmd package install-existing --user 0` |
| HyperOS 4 / Android 17 | Same HyperOS pairing path. | Probe reports partial support and apply refuses. PC ADB cannot disable or uninstall system packages on these builds. | Nothing is changed. |
| Fire OS | Fire OS 8 has Wireless debugging, but the port changes and the session drops. Older Fire OS builds lack it. | **Unsupported.** Probe, discover, plan, and apply refuse. | Not applicable. |

### Fire OS

Fire HD 8 and Fire HD 10 are popular, and CleanYourTablet does **not** support
them. Fire OS is not a Google tablet: the launcher, lock-screen offers, and
several Amazon services refuse disable or are unsafe to remove, Play Services
is absent, and Wireless debugging on Fire OS 8 is unreliable. The lists
[`lists/amazon-fire-hd-8.json`](lists/amazon-fire-hd-8.json) and
[`lists/amazon-fire-hd-10.json`](lists/amazon-fire-hd-10.json) exist only so
probe can name the model. `./cyt probe` exits with an error instead of
printing a plan.

### Safety floor additions

[`lists/floor.json`](lists/floor.json) now has OEM groups:

- Samsung: One UI Home, Samsung Keyboard, Samsung Account, Knox / Knox Guard, Find My Mobile, and the update agents.
- Xiaomi: HyperOS launcher, Security Center and the permission manager, Xiaomi Account, Find device, power keeper, and the updater.
- Lenovo: ZUI Home, the updater, Lenovo ID, and the pen service.
- Amazon: Fire launcher and updater, used only if a floor is built. Apply never reaches that point.

None of these lists has been applied to a real tablet in this repo.

## Shizuku Next

[Shizuku Next](https://github.com/rushiranpise/Shizuku-Next) is the maintained
Shizuku fork. It keeps the package name `moe.shizuku.privileged.api` and the
Shizuku API, and it can start on boot, run a watchdog, use TCP mode, and pair
Wireless debugging on Android 11–16. CleanYourTablet uses it so a tablet can
keep an ADB-level shell after sleep or a reboot: debloat can be re-applied on
the device after an OEM update turns packages back on, and the PC can reconnect
over TCP mode.

Wireless debugging from a PC still drops after sleep or a reboot. Shizuku Next
is the optional way to keep a privileged shell on the tablet itself. The
tradeoff is power: any app granted Shizuku gets ADB-level access. Grant it
deliberately. Do not grant it to AI agent apps by default. `cyt` never grants
Shizuku to another app.

Shizuku Next uses a different signing key from official RikkaApps Shizuku and
from thedjchi's fork. Uninstall those builds before `cyt shizuku install`.

### Setup

1. Pair or plug in ADB as in the quick start.
2. `./cyt shizuku install` prints the latest version. `./cyt shizuku install --yes` downloads the release APK from the GitHub releases API, checks the published SHA-256 when the release provides one, and runs `adb install -r`. If another Shizuku build with a different signer is installed, install refuses and asks you to uninstall that build first.
3. `./cyt shizuku start --yes` starts the server with the command Shizuku Next documents in [`Starter.kt`](https://github.com/rushiranpise/Shizuku-Next/blob/master/manager/src/main/java/moe/shizuku/manager/starter/Starter.kt): `adb shell <nativeLibraryDir>/libshizuku.so`. Then it prints status.
4. Open Shizuku Next and turn on **Start on boot**, **Watchdog**, and **TCP mode**.
5. `./cyt shizuku status` shows whether the package is installed, its version, whether `shizuku_server` is running, and which apps are granted.

The safety floor keeps `moe.shizuku.privileged.api` once it is on the keep list,
including its accessibility and notification components, so appliance mode
cannot disable it.

### On-device re-apply after an OTA

After `./cyt apply --yes`, keep the backup folder. Then:

```bash
./cyt shizuku push-reapply
./cyt shizuku push-reapply --yes
```

That writes `/sdcard/CleanYourTablet/reapply.list` from the last applied plan
and `/sdcard/CleanYourTablet/reapply.sh`. The script runs
`pm disable-user --user 0` only for packages on that list that are enabled
again, logs to `/sdcard/CleanYourTablet/reapply.log`, and leaves every other
package alone.

Export `rish` and `rish_shizuku.dex` from Shizuku Next into a terminal app,
set `RISH_APPLICATION_ID` to that terminal's package name, grant that terminal
Shizuku, then:

```bash
rish -c 'sh /sdcard/CleanYourTablet/reapply.sh'
```

After an OTA: start Shizuku Next if the server is not running, then run the
same `rish` command. Check `/sdcard/CleanYourTablet/reapply.log`.

## The launcher

A clean home screen for a tablet that is already an appliance. Large clock and
date, big rounded tiles, a dock, and an app drawer. Touch first: tap opens,
long-press moves or removes, swipe up lists every app. Details are in
[`docs/launcher.md`](docs/launcher.md).

The APK starts with a neutral profile: Chrome, Files, and Settings, and no
status chips. Push [`launcher/configs/kimi-appliance/config.json`](launcher/configs/kimi-appliance/config.json)
for the kimi-appliance set for the Idea Tab Pro: Kimi Claw, Kimi, Chrome, Camera
(`com.zui.camera` from the Lenovo lists), Files, and Settings, with Tailscale
and Shizuku in the dock. Status chips are a list of `{package, label, kind}`.
A chip shows only when that package is installed and enabled. If none do, the
strip is hidden and the clock moves up. Missing packages are skipped on the
grid and the dock too.

| All three chips | No chips |
|---|---|
| ![Status strip with Tailscale, Shizuku, and Claw](docs/launcher-status-all.png) | ![Home with the status strip hidden](docs/launcher-status-none.png) |

| Portrait | Landscape |
|---|---|
| ![Launcher home in portrait](docs/launcher-home-portrait.png) | ![Launcher home in landscape](docs/launcher-home-landscape.png) |

These README images are layout previews. The build VM has no KVM. A software
emulator did boot and install the launcher, but every framebuffer capture came
back black, including Settings. On a tablet, `./cyt launcher install --yes` is
the real check.

```bash
./cyt launcher build --yes
./cyt launcher install          # prints the current home, changes nothing
./cyt launcher install --yes    # install, keep the stock launcher, set Home
./cyt launcher push-config --yes
./cyt launcher push-config --config launcher/configs/default/config.json --yes
./cyt launcher restore-home --yes
```

`install` prints the current home component first so it can be restored, for
example `com.zui.launcher/.Launcher`. It never disables ZUI Home or the other
stock launchers. `restore-home` puts that saved component back.

On Lenovo ZUI tablets, turn the Lenovo taskbar off after switching Home. With another home set, long-pressing a taskbar icon crashes ZUI's launcher. See [docs/launcher.md](docs/launcher.md#lenovo-zui-taskbar).

Credit: the launcher idea, the small Java APK, and the pushed `config.json`
come from [CleanYourTV](https://github.com/Gathin23/cleanyourtv) (MIT).

## Tests

```bash
python3 -m pytest
```

## FAQ

**How do I debloat an Android tablet without root?**
Turn on Wireless debugging, pair your computer with `./cyt pair`, then run `./cyt apply --mode standard` to see the plan and add `--yes` to apply it. Everything is disabled for your user only, not deleted, and `./cyt restore` puts it back.

**Is it safe?**
It dry-runs by default, backs up before every change, and never touches a safety floor (boot, ADB, Wi-Fi, keyboard, Settings, launcher, updater). Safety ratings come from Universal Android Debloater Next Generation.

**Will a system update undo it?**
Sometimes. Run `./cyt apply` again after an update, or use the optional Shizuku Next re-apply script on the tablet.

**Can I turn a tablet into a single-purpose device?**
Yes. Appliance mode keeps only the apps you name plus what they need, and the optional launcher gives it a simple touch home screen.

## License

MIT. CleanYourTV is the inspiration. The launcher borrows its theme-push
pattern under MIT, with credit in [NOTICE](NOTICE). UAD-NG ratings are
cited, and the UAD-NG database is not redistributed here.
