# The launcher

Install this small native home screen on a debloated Android tablet with the
[build and install commands](#build-install-restore). It is written in plain Java without Compose and has no ads, no analytics,
and no network permission. The release APK includes the official Shizuku client
libraries so the status chip can ping a running server without a grant. `minSdk` is
26 and `targetSdk` is 36.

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

The home screen shows these elements from top to bottom:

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

Tap a tile to open the app. Long-press a tile to see **Move**, **Remove from
Home**, and **App info**. Long-press empty space to open launcher settings.

Press Back to close the Apps drawer or cancel a move. On Home, Back leaves you
on the launcher. The Home button does the same and also scrolls the grid back to
the top. In the drawer, unpinned apps show **Add to Home**. Pinned apps show
**Remove from Home**.

The drawer lists every launchable app. **Add to Home** pins it. Long-press a
row to add it to the dock or open App info.

The launcher skips missing, disabled, or unlaunchable packages, including pinned tiles,
dock apps, and status chips. A real uninstall also drops that package from the saved
user pins. Pins that come only from the pushed `config.json` are hidden, not rewritten,
so they show again if the app is reinstalled. The APK ships the neutral profile [`launcher/configs/default/config.json`](../launcher/configs/default/config.json): Chrome,
Files, and Settings, with no status chips. An example Kimi appliance profile is
[`launcher/configs/kimi-appliance/config.json`](../launcher/configs/kimi-appliance/config.json): Kimi Claw, Kimi, Chrome, Camera (`com.zui.camera` on the Idea Tab Pro lists), Files, and
Settings on the grid; Tailscale and Shizuku in the dock; Tailscale, Shizuku, and
Claw chips.

| All three chips | No chips |
|---|---|
| ![Status strip with Tailscale, Shizuku, and Claw](launcher-status-all.png) | ![Home with the status strip hidden](launcher-status-none.png) |

## Themes and wallpaper

Choose **dark** (the default), **light**, or **accent** in launcher settings.
The system bars follow the tablet's dark or light setting. No photos ship with
the repo. Open launcher settings to **Choose wallpaper** from the tablet or
**Clear wallpaper**.

Reduced motion follows the **Reduced motion** option in launcher settings and
the tablet's animator scale.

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

`push-config` writes `config.json` through the launcher's content provider, the same pattern
CleanYourTV uses for themes. The adb shell holds `WRITE_SECURE_SETTINGS`. Ordinary apps do not have
this permission.

### Lenovo ZUI taskbar

On ZUI 17 (seen on the Idea Tab Pro, Android 16), the Lenovo taskbar is part of
ZUI Home. When another app is the default home, long-pressing a taskbar icon
crashes ZUI Home with "System Launcher has stopped". ZUI Home restarts on its
own, but the taskbar remains unreliable. Turn the taskbar off under Settings →
General settings → Taskbar, or over ADB:

```bash
adb shell settings put secure open_taskbar 0
```

The CleanYourTablet dock replaces the taskbar, and the back, home, and recents
buttons stay. `restore-home` does not turn the taskbar back on. To turn it back on, use the
Taskbar switch in Settings or run the same command with `1`.

## Build it yourself

Install JDK 17 or newer, Android SDK platform 36, and build-tools 36.

```bash
./cyt launcher build --yes
```

The APK lands in `launcher/app/build/outputs/apk/release/app-release.apk`.
