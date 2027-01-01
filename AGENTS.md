# Notes for coding agents

This repo debloats Android tablets over ADB. If a user asks you to run it, follow [`PROMPT.md`](PROMPT.md).

- Use `./cyt` for every change. Never run raw `pm disable`/`pm uninstall` loops.
- Always dry-run first and show the user the plan. Only add `--yes` after they approve it.
- `cyt apply --yes` writes a backup under `backup/`. Never delete backups.
- Never disable anything in `lists/floor.json`.
- Stop if `./cyt probe` refuses the device (Fire OS, HyperOS 4).
- Run `python3 -m pytest -q` to test your changes.
