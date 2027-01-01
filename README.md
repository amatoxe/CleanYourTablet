# cleanmytablet

Debloat an Android tablet over Wi-Fi. A small Python client talks to the tablet
through ADB, including paired Wireless debugging. It disables vetted packages
with `pm disable-user --user 0`, takes a backup first, and puts everything back
with one restore command.

**No root, nothing uninstalled, dry-run by default, and a one-line undo.**

Inspired by [CleanYourTV](https://github.com/Gathin23/cleanyourtv) ([cleanyour.tv](https://cleanyour.tv)):
same idea, tablets instead of TVs. This repo does not copy CleanYourTV code.
See [NOTICE](NOTICE).

On-device alternative: [Canta](https://github.com/samolego/Canta) with Shizuku,
which uses the Universal Debloat List on the tablet itself.

## Quick start

You need a computer on the same Wi-Fi as the tablet, Python 3.10 or newer, and
Android platform-tools (`adb`).

| Where | What to do |
|---|---|
| **1. On the tablet** | Settings → About tablet → tap **Build number** seven times. Back → System → Developer options → turn on **Wireless debugging**. Open it → **Pair device with pairing code**. Note the pairing IP:port, the six-digit code, and the separate IP:port on the Wireless debugging screen. |
| **2. Pair** | `adb pair 192.168.1.50:37123` then the code. Then `adb connect 192.168.1.50:41234` with the port from the main Wireless debugging screen. Accept the prompt on the tablet. |
| **3. Look first** | `./cmt probe` and `./cmt discover --out discoveries/idea-tab.json`. The Idea Tab list was built without the tablet in hand. Discover is how the real package names get checked. |
| **4. Plan, then apply** | `./cmt apply --mode standard` prints the plan and changes nothing. `./cmt apply --mode standard --yes` disables the packages. |

USB debugging works too: plug in, accept the prompt, skip pairing.

A coding assistant can do the same job from [`PROMPT.md`](PROMPT.md).

## Modes

### Standard

Removes OEM and Google bloat, trackers, ads, and promo apps, and leaves a
normal usable tablet: Settings, the keyboard, Chrome, Gmail, Photos, the
camera, the pen, and the updater stay.

```bash
./cmt apply --mode standard
./cmt apply --mode standard --yes
```

The first supported model is the **Lenovo Idea Tab** (`TB336FU` Wi-Fi,
`TB336ZU` 5G). The list is [`lists/lenovo-idea-tab.json`](lists/lenovo-idea-tab.json).
Each entry cites where its safety call comes from, usually
[Universal Android Debloater Next Generation](https://github.com/Universal-Debloater-Alliance/universal-android-debloater-next-generation),
and how sure we are that the package is on this tablet.

Standard mode applies only `recommended` and `unlisted` entries marked for
standard. `advanced`, `expert`, and `unsafe` stay. UAD-NG rates Lenovo User
Experience (`com.lenovo.ue.device`) **Unsafe**, so standard mode leaves it.

### Appliance / keep-only

The tablet exists for the apps you name. Everything else is disabled, except
the safety floor: boot, ADB, Wi-Fi, the keyboard, Settings, the package
installer, the lock screen, the launcher, the updater, and whatever a kept app
needs (WebView, Play Services, Play Store, the file picker, VPN dialogs).

```bash
./cmt apply --mode appliance --profile kimi-appliance
./cmt apply --mode appliance --profile kimi-appliance --yes
```

The example profile is the owner's tablet: **Kimi**, **Kimi Claw**, and
**Tailscale**. See [`profiles/kimi-appliance.json`](profiles/kimi-appliance.json).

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
./cmt restore
./cmt restore --yes
```

Restore re-enables only the packages this tool disabled. Packages you had
already turned off stay off.

## After a firmware update

```bash
./cmt check
./cmt apply --mode standard --yes
```

`check` lists standard packages the update turned back on.

## Commands

| Command | What it does |
|---|---|
| `./cmt pair IP:PORT CODE --connect IP:PORT` | Pair Wireless debugging, then connect. |
| `./cmt probe` | Model, Android version, fingerprint. |
| `./cmt discover` | Dump the real package list. |
| `./cmt plan` | Dry-run plan. |
| `./cmt apply` | Plan, and disable only with `--yes`. |
| `./cmt restore` | Undo from the latest backup, only with `--yes`. |
| `./cmt check` | Compare the tablet with the standard list. |

`python3 -m cleanmytablet` works after `pip install -e .`. `tools/discover.py`
is the same dump as `cmt discover`.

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

## Later

A small launcher is a possible add-on. It is not in this repo.

## Tests

```bash
python3 -m pytest
```

## License

MIT. CleanYourTV is the inspiration, not a code dependency. UAD-NG ratings are
cited, and the UAD-NG database is not redistributed here.
