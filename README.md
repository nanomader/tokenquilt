# TokenQuilt · Show AI token activity on GitHub

![A quilt of glowing squares forms the northern lights above a mountain cabin.](banner.jpg)

Show **ChatGPT**, **Claude Code**, **Antigravity CLI** and **Grok Build** activity in one GitHub profile banner. Choose any combination. Combine several ChatGPT accounts in one calendar. Your Mac updates the banner daily. No hosted service required.

**Paste this into your coding agent**

```text
Install TokenQuilt and set it up for my GitHub profile.
Follow https://github.com/nanomader/tokenquilt/blob/main/AGENTS.md
Ask which tools to include and whether to show 90 or 365 days.
Show me the banner and GitHub username. Once I approve, publish the
banner, add it to my profile README and enable daily updates.
```

[Setup](#setup) · [Use with an agent](#use-with-an-agent) · [Live ChatGPT example](https://github.com/nanomader)

## Pick a layout

**12 months** puts every calendar on the same timeline. Read down each week from Monday to Sunday.

![Four activity calendars with one timeline](examples/all-365.svg)

**90 days** shows recent activity. Each tool has its own color scale. Brighter squares mean more tokens.

![Recent totals and activity for all four tools](examples/all-90.svg)

<details>
<summary>See ChatGPT and Claude Code together</summary>

![ChatGPT in blue above Claude Code in orange, with a shared month axis](examples/both-365.svg)

![ChatGPT and Claude Code with separate totals, active days and peak days](examples/both-90.svg)

</details>

<details>
<summary>See ChatGPT or Claude Code on its own</summary>

**ChatGPT** · Codex and Work

![ChatGPT over 12 months](examples/codex-365.svg)
![ChatGPT over 90 days](examples/codex-90.svg)

**Claude Code** · Local sessions

![Claude Code over 12 months](examples/claude-365.svg)
![Claude Code over 90 days](examples/claude-90.svg)

</details>

All examples use fictional data.

## Setup

**Upgrading to version 3** Run setup again with the accounts and tools you want to share. Version 3 starts with fresh settings. Replace `--source both` with `--source codex,claude`. The current GitHub banner stays in place until you publish.

```sh
brew install nanomader/tap/tokenquilt
```

If Homebrew requests trust, review [the formula](https://github.com/nanomader/homebrew-tap/blob/main/Formula/tokenquilt.rb). To approve just TokenQuilt, run `brew trust --formula nanomader/tap/tokenquilt` and retry the install.

Homebrew installs Python and [GitHub CLI](https://cli.github.com/). Run `gh auth login` and create a public [profile repository](https://docs.github.com/en/account-and-profile/how-tos/profile-customization/managing-your-profile-readme) named after your GitHub login.

* **ChatGPT** needs [Codex CLI](https://learn.chatgpt.com/docs/codex/cli) signed in with `codex login`.
* **Claude Code** reads [local sessions](https://code.claude.com/docs/en/how-claude-code-works).
* **Antigravity CLI** reads usage from local `agy` conversation databases.
* **Grok Build** reads local `usage.json` files for completed turns.

Choose one or more sources from `codex,claude,agy,grok` and either `--days 365` or `--days 90`. The default is `codex` and 365 days. Later commands reuse your saved choices. Local sources can include sessions from every account on this Mac under your user profile.

Replace `octocat` with your GitHub login. These commands let you inspect the banner and check the destination before publishing.

```sh
tokenquilt preview --source codex,claude --days 90 -o preview.svg
open preview.svg
tokenquilt setup octocat --source codex,claude --days 90
```

When the preview looks right, publish it and start daily updates.

```sh
tokenquilt setup octocat --source codex,claude --days 90 --publish
```

Add this line to your profile README once.

```md
[![Token activity](tokenquilt.svg)](https://github.com/nanomader/tokenquilt)
```

Your Mac checks for a daily publication around 08:10 local time, catches up at login or wake and retries hourly on failure. Unchanged banners create no commits. For Linux or your own scheduler, add `--manual` to both setup commands and run `tokenquilt daily` hourly.

## Combine ChatGPT accounts

Set up the first account with `codex` among your sources. Sign in to the next account in Codex and run this once to approve its usage for the same public banner.

```sh
tokenquilt account add
```

Switch accounts normally from then on. Every hour TokenQuilt reads the active approved account and keeps the last known totals for the others. An unknown account or workspace pauses collection and publication. Use `tokenquilt status` to check the number of accounts and their last successful reads.

The next daily update combines their totals. A brief session between checks can appear later if Codex still reports those dates when you return. Days the service no longer returns before the first read can be missing.

<details>
<summary>What becomes public?</summary>

Only `tokenquilt.svg` goes to GitHub. Its labels, totals, dates and activity patterns remain visible in Git history. Chats, credentials and session files stay off GitHub.

**ChatGPT** uses the [Codex app server](https://learn.chatgpt.com/docs/app-server). For each approved account and workspace, TokenQuilt saves a local fingerprint, daily counts, lifetime total, longest task duration and last read time. New readings replace the counts for the dates returned. Missing dates keep their last values. The combined view adds lifetime totals, uses the longest single task and computes peak day and streaks from the available daily history. It stores no login credentials.

**Claude Code** counts input, output, cache reads and cache writes from all accounts in `~/.claude/projects`. Set `CLAUDE_CONFIG_DIR` before preview and setup to use another folder.

**Antigravity CLI** uses dated steps from `~/.gemini/antigravity-cli/conversations`. Input plus output follows the [CLI total](https://antigravity.google/docs/cli/headless/). Thinking is already included in output.

**Grok Build** uses each turn’s `totalTokens` under `~/.grok`. Sessions without a usage file are omitted. Cache reads and reasoning are already included in the turn total.

Local sources use the dates on your Mac. Dots mark days before the first available record. Missing logs or changes to local formats can leave gaps. The tools count tokens differently, so each has a separate total.

For local tools the updater saves hashed record IDs, dates and token counts on your Mac for up to 365 days. Switching sources keeps this archive. `tokenquilt uninstall` deletes it and stops updates. The public file stays in place.

</details>

## Use with an agent

```sh
tokenquilt status --json
tokenquilt preview -o preview.svg --json
tokenquilt setup octocat --json
```

Check the login, source, period and SVG. After approval, pass the `sha256` from **preview** to `tokenquilt setup octocat --publish --expected-preview SHA256 --json`. Keep the same source and period throughout. A changed banner stops publication. [See the agent guide](AGENTS.md).

| Command | Effect |
| --- | --- |
| `tokenquilt status` | Show saved options, account count, schedule and last successful update |
| `tokenquilt account add` | Include the active Codex account in future public updates |
| `tokenquilt sync --dry-run` | Check GitHub for a change without writing |
| `tokenquilt sync` | Publish now if the banner changed |
| `tokenquilt uninstall` | Stop updates and remove local settings and counts |

[MIT license](LICENSE) · [Build and test](DEVELOPMENT.md) · [Icon credits](tokenquilt/icons/README.md)
