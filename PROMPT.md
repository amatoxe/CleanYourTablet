# The prompt

Paste the prompt below into a coding assistant with shell access. Run the
assistant on a computer that is on the same Wi-Fi as the tablet. If you cloned
this repo, tell the assistant to reuse `./cyt` instead of writing its own disable
loop.

Before you start, keep the tablet awake. On Samsung or Lenovo, go to Settings →
About tablet → tap Build number seven times. On Xiaomi or Redmi HyperOS, tap OS
version seven times; Developer options is under Additional settings. Then turn
Wireless debugging on. If `./cyt probe` says Fire OS or HyperOS 4, stop.

---

I want to debloat my Android tablet with the CleanYourTablet repo. My tablet
model is the one on the About screen. Work on the real device, step by step.
Ask me before anything that depends on my preferences. Use `./cyt` from this
repo. Let `cyt apply --yes` choose the removal method: disable on One UI and
ZUI, and the restorable uninstall fallback on HyperOS 2 or 3. Do not run raw
`pm` commands. Dry-run first. If probe refuses Fire OS or HyperOS 4, stop.

Connect
- Ask me for the pairing IP:port and code from Developer options → Wireless
  debugging → Pair device with pairing code, then the separate IP:port on the
  Wireless debugging screen.
- Run `adb pair`, then `adb connect`. Tell me when the Allow debugging prompt
  will appear.
- If Wireless debugging is missing, USB debugging is fine.
- Run `./cyt probe` and tell me the model, Android version, and fingerprint.

Discover
- Run `./cyt discover --out discoveries/<model>.json`.
- Compare the dump with the list `probe` matched. List packages on the
  tablet that the list does not mention, and list entries that are not on the
  tablet. Do not invent package names.

Back up first
- `cyt apply --yes` writes a backup under `backup/` before it disables
  anything. Do not skip that. Do not apply without showing me the plan.

Mode
- Ask me which mode to use, standard (usable tablet, bloat off) or appliance
  (keep only the apps I name).
- Standard: `./cyt apply --mode standard`, show me the plan, wait for a yes,
  then `./cyt apply --mode standard --yes`.
- Appliance: ask which apps the tablet exists for. If I say Kimi, Kimi Claw,
  and Tailscale, use `--profile kimi-appliance`. Otherwise write a new profile
  under `profiles/` with package names from discover, and the needs of each
  app (WebView, Play Services, Play Store, VPN, Accessibility).
- Never disable the safety floor: boot, ADB, Wi-Fi, keyboard, Settings,
  package installer, lock screen, launcher, updater. If a kept app needs
  WebView or Play Services, those stay too.
- Never disable the OEM floor either: One UI Home, Samsung Account, Knox,
  HyperOS launcher, MIUI Security, Xiaomi Account, ZUI Home, or the updater.

Apply
- Show the dry-run plan. Wait for my yes.
- Apply with `--yes`. `cyt` already makes one `pm` change at a time.
- Wait about 15 seconds before a reboot. Android writes package state after a
  short delay.
- After reboot, run `./cyt probe` and confirm ADB still works, then ask me to
  unlock the tablet, open Settings, type on the keyboard, and open each kept
  app.

Shizuku Next (optional)
- Use [Shizuku Next](https://github.com/rushiranpise/Shizuku-Next), the maintained fork. If official RikkaApps Shizuku or thedjchi's fork
  is installed, tell me to uninstall it first. Shizuku Next uses a different
  signing key.
- Run `./cyt shizuku install`, then `./cyt shizuku install --yes`.
- Run `./cyt shizuku start --yes`. The start command is `adb shell <nativeLibraryDir>/libshizuku.so`, from Shizuku Next `Starter.kt`.
- Ask me to turn on Start on boot, Watchdog, and TCP mode in the Shizuku Next app.
- Run `./cyt shizuku status`.
- After apply, run `./cyt shizuku push-reapply --yes`. Show me how to run `rish -c 'sh /sdcard/CleanYourTablet/reapply.sh'` and how to run it again after an
  OTA.
- Any app granted Shizuku gets ADB-level power. Ask before granting. Do not
  grant Shizuku to AI agent apps by default. Do not grant Shizuku to any app
  yourself.

Undo
- If anything is wrong, run `./cyt restore --yes`.

Home launcher (optional)
- After the tablet is debloated, ask if I want the CleanYourTablet home screen.
- `./cyt launcher build --yes` needs JDK 17+ and Android SDK platform 36.
- `./cyt launcher install` prints the current home component. Show it to me.
- Wait for a yes, then `./cyt launcher install --yes`. That installs the APK
  and runs `cmd package set-home-activity`. The stock launcher stays installed
  and enabled. Never disable `com.zui.launcher` or the other stock launchers
  while this home is the default.
- `./cyt launcher push-config --yes` pushes the kimi-appliance pins: Kimi Claw,
  Kimi, Chrome, Camera (`com.zui.camera` on the Idea Tab Pro lists), Files,
  Settings, with Tailscale and Shizuku in the dock.
- If I want the old home back, run `./cyt launcher restore-home --yes`.

When you finish, tell me the backup path, what was disabled, and what I should
still verify on the tablet: pen, Wi-Fi, lock screen, Play Store, Kimi sign-in,
Kimi Claw accessibility, Tailscale VPN, and the home screen if we installed it.

---

The assistant asks whether you want standard or appliance mode. For appliance
mode, it also asks which apps to keep. Everything is reversible.
