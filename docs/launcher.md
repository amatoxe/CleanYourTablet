# The launcher

A small native home screen for a debloated Android tablet. Plain Java, no
Compose, no ads, no analytics, and no network permission. The release APK
includes the official Shizuku client libraries so the status chip can ping a
running server without a grant. `minSdk` is 26 and `targetSdk` is 36.

The idea comes from [CleanYourTV](https://github.com/Gathin23/cleanyourtv)'s
launcher: a clock, a short list of apps, a dock, and a `config.json` the CLI
can push without a rebuild. This launcher is redesigned for touch. There is no
D-pad focus ring. Tiles are at least 96 dp, long-press opens a menu, and a
swipe up opens the app drawer.

The Idea Tab Pro (TB373FU, 12.7 inch, 2944×1840) is the reference layout. It works in portrait and landscape.

| Portrait preview | Landscape preview |
|---|---|
| ![Portrait home](launcher-home-portrait.png) | ![Landscape home](launcher-home-landscape.png) |

## Home

Top to bottom:

- An optional status strip. Each chip is a `{package, label, kind}` entry in
  `config.json`. A chip appears only when that package is installed and
  enabled. If none qualify, the strip is hidden and the clock moves up. Home
  rechecks on resume and when a package is added, removed, or changed.
  Kinds: `vpn` (Tailscale-style VPN transport), `shizuku` (official
  `pingBinder()`), and `accessibility` (the package is in
  `enabled_accessibility_services`). Swap the accessibility chip to another
  agent app by changing its package and label. The Shizuku chip does not need
  a grant. The launcher never calls `Shizuku.requestPermission()`.
- A large clock and the date.
- A grid of pinned apps. Column count follows width and orientation: 3 or 4
  on a phone, 4 or 5 on a small tablet, 4 portrait or 6 landscape on a large
  tablet.
- A dock row.
- An **Apps** button. Swipe up does the same thing.

Tap opens the app. Long-press a tile for **Move**, **Remove from Home**, and
**App info**. Long-press empty space for launcher settings.

Back closes the Apps drawer, or cancels a move. On Home it does nothing and
does not leave the launcher. The Home button does the same, and also scrolls
the grid back to the top. In the drawer, **Add to Home** is shown only for
apps that are not already pinned. Pinned apps show **Remove from Home**.

The drawer lists every launchable app. **Add to Home** pins it. Long-press a
row to add it to the dock or open App info.

Missing or disabled packages in `config.json` are skipped, including pinned
tiles, dock apps, and status chips. The APK ships the neutral profile
[`launcher/configs/default/config.json`](../launcher/configs/default/config.json):
Chrome, Files, and Settings, with no status chips. An example Kimi appliance profile is
[`launcher/configs/kimi-appliance/config.json`](../launcher/configs/kimi-appliance/config.json):
Kimi Claw, Kimi, Chrome, Camera (`com.zui.camera` on the Idea Tab Pro lists),
Files, and Settings on the grid; Tailscale and Shizuku in the dock; Tailscale,
Shizuku, and Claw chips.

| All three chips | No chips |
|---|---|
| ![Status strip with Tailscale, Shizuku, and Claw](launcher-status-all.png) | ![Home with the status strip hidden](launcher-status-none.png) |

## Themes and wallpaper

Three themes: **dark** (the default), **light**, and **accent**. The launcher
also follows the tablet's dark or light setting when it paints system bars.
No photos ship with the repo. Settings can pick a wallpaper from the tablet
and turn it off again.

Reduced motion follows the launcher setting and the system animator scale.

## Settings

Long-press empty space on Home. The page has theme, status strip, wallpaper,
reduced motion, the system home picker, and tablet Settings.

## Build, install, restore

Dry-run is the default. Pass `--yes` to change the tablet.

```bash
./cyt launcher build --yes
./cyt launcher install
./cyt launcher install --yes
./cyt launcher push-config --yes
./cyt launcher restore-home --yes
```

`install` prints the current home component first, for example
`com.zui.launcher/.Launcher`, then installs the APK and runs
`cmd package set-home-activity`. It saves that previous component under
`backup/launcher-home.json`. `restore-home` sets that component back.

The stock launcher stays installed and enabled. `install` re-enables it if it
was disabled, and refuses to continue if the fallback is missing. `cyt apply`
will not disable the stock launcher while CleanYourTablet is the default home.

### Lenovo ZUI taskbar

On ZUI 17 (seen on the Idea Tab Pro, Android 16), the Lenovo taskbar lives in
ZUI Home. When another app is the default home, long-pressing a taskbar icon
crashes it with "System Launcher has stopped". It restarts on its own, but
the bar is unreliable. Turn the taskbar off under Settings → General settings
→ Taskbar, or over ADB:

```bash
adb shell settings put secure open_taskbar 0
```

The CleanYourTablet dock replaces it, and the back, home, and recents buttons
stay. `restore-home` does not turn the taskbar back on. Use the same setting
with `1`, or the Settings switch.

`push-config` writes `config.json` through the launcher's content provider,
the same pattern CleanYourTV uses for themes. The adb shell holds
`WRITE_SECURE_SETTINGS`; ordinary apps do not.

## Build it yourself

JDK 17 or newer and Android SDK platform 36 with build-tools 36.

```bash
./cyt launcher build --yes
```

The APK lands in `launcher/app/build/outputs/apk/release/app-release.apk`.
