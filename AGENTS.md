# TokenQuilt for coding agents

Use the installed `tokenquilt` command. Install with `brew install nanomader/tap/tokenquilt` if needed. If Homebrew needs trust, get approval for this formula alone before running `brew trust --formula nanomader/tap/tokenquilt`. TokenQuilt itself requires no desktop app or interactive input.

1. Read `tokenquilt status --json`. Confirm the owner and selected data sources. Select local sources only when requested. Claude Code, Antigravity CLI and Grok Build records can span accounts. Use a comma separated list from `codex,claude,agy,grok`. Version 3 requires fresh setup.
2. Run `tokenquilt preview --source codex --days 365 -o preview.svg --json` with the requested options. Inspect the SVG and retain the returned `sha256`.
3. Check `tokenquilt setup LOGIN --source codex --days 365 --json`. This reads GitHub and reports the planned change. Add `--manual` for external scheduling. Keep the options consistent across commands.
4. Only when public sharing is authorized, repeat setup with `--publish --expected-preview SHA256`. Use the digest from the reviewed SVG. If it changed, review a new preview.
5. Check `tokenquilt status --json` and `tokenquilt sync --dry-run --json`. A successful setup returns a `readme` snippet. Editing the profile README is a separate action.

Use `--json` before or after a command. Each operation writes one object to stdout with `ok`, `command` and `version`. Exit code 0 means success, 1 means an operation failed and 2 means invalid arguments. On failure inspect `error.code` and `error.message`. A setup error after GitHub accepted the file can leave it public. Check the schedule and retry with the same choices.

To combine ChatGPT accounts, set up the first one with `codex` selected. Only after explicit approval to include another account in future public updates, run `tokenquilt account add --json` while it is active. Verify the count in `status`. No manual step is needed on later switches. The hourly job collects Codex activity and publishes daily.

`sync` and `daily` can write to GitHub. `uninstall` deletes local counts, including records that may have expired from local tools or Codex. Never commit user previews, account settings, logs or credentials.

For source changes, run `python3 -B -m unittest -v`. Keep the fictional examples reproducible. See [DEVELOPMENT.md](DEVELOPMENT.md).
