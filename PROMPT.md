# The prompt

Paste this into a coding assistant with shell access on a computer that is on
the same Wi-Fi as the tablet. If you cloned this repo, say so: the assistant
should reuse `./cmt` instead of writing its own disable loop.

Before you start, on the tablet: Settings → About tablet → tap Build number
seven times → System → Developer options → Wireless debugging on. Keep the
tablet awake.

---

I want to debloat my Android tablet with the cleanmytablet repo. My tablet
model is: Lenovo Idea Tab (TB336FU unless the About screen says otherwise).
Work on the real device, step by step. Ask me before anything that depends on
my preferences. Use `./cmt` from this repo. Do not uninstall packages. Disable
with `pm disable-user --user 0` only through `cmt apply --yes`. Dry-run first.

Connect
- Ask me for the pairing IP:port and code from Developer options → Wireless
  debugging → Pair device with pairing code, then the separate IP:port on the
  Wireless debugging screen.
- Run `adb pair`, then `adb connect`. Tell me when the Allow debugging prompt
  will appear.
- If Wireless debugging is missing, USB debugging is fine.
- Run `./cmt probe` and tell me the model, Android version, and fingerprint.

Discover
- Run `./cmt discover --out discoveries/<model>.json`.
- Compare the dump with `lists/lenovo-idea-tab.json`. List packages on the
  tablet that the list does not mention, and list entries that are not on the
  tablet. Do not invent package names.

Back up first
- `cmt apply --yes` writes a backup under `backup/` before it disables
  anything. Do not skip that. Do not apply without showing me the plan.

Mode
- Ask me: standard (usable tablet, bloat off) or appliance (keep only the apps
  I name).
- Standard: `./cmt apply --mode standard`, show me the plan, wait for a yes,
  then `./cmt apply --mode standard --yes`.
- Appliance: ask which apps the tablet exists for. If I say Kimi, Kimi Claw,
  and Tailscale, use `--profile kimi-appliance`. Otherwise write a new profile
  under `profiles/` with package names from discover, and the needs of each
  app (WebView, Play Services, Play Store, VPN, Accessibility).
- Never disable the safety floor: boot, ADB, Wi-Fi, keyboard, Settings,
  package installer, lock screen, launcher, updater. If a kept app needs
  WebView or Play Services, those stay too.
- Never disable `com.android.systemui`, `com.android.settings`,
  `com.android.shell`, `com.google.android.inputmethod.latin`,
  `com.zui.launcher`, or `com.lenovo.ota`.

Apply
- Show the dry-run plan. Wait for my yes.
- Apply with `--yes`. One `pm` change at a time is already what `cmt` does.
- Wait about 15 seconds before a reboot. Android writes package state after a
  short delay.
- After reboot, run `./cmt probe` and confirm ADB still works, then ask me to
  unlock the tablet, open Settings, type on the keyboard, and open each kept
  app.

Undo
- If anything is wrong: `./cmt restore --yes`.

When you finish, tell me the backup path, what was disabled, and what I should
still verify on the tablet: pen, Wi-Fi, lock screen, Play Store, Kimi sign-in,
Kimi Claw accessibility, Tailscale VPN.

---

Expect one or two questions: standard or appliance, and which apps to keep.
Everything is reversible.
