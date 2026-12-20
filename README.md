# TokenQuilt · Show AI token activity on GitHub

![A quilt of glowing squares forms the northern lights above a mountain cabin.](banner.jpg)

Show activity from **ChatGPT**, **Claude Code** or both in one GitHub profile banner. Preview it locally, then let your Mac refresh it daily. Free, with no hosted service.

**Paste this into your coding agent**

```text
Install TokenQuilt and set it up for my GitHub profile.
Follow https://github.com/nanomader/tokenquilt/blob/main/AGENTS.md
Ask me to choose ChatGPT, Claude Code or both, and 90 or 365 days.
Show me the banner and GitHub username. Once I approve, publish the
banner, add it to my profile README and enable daily updates.
```

[Setup](#setup) · [Use with an agent](#use-with-an-agent) · [Live ChatGPT example](https://github.com/nanomader)

## Pick a layout

**12 months** puts both calendars on the same timeline. Read down each week from Monday to Sunday.

![ChatGPT in blue above Claude Code in orange, with a shared month axis](examples/both-365.svg)

**90 days** puts recent activity side by side. Each source has its own color scale. Brighter squares mean more tokens.

![ChatGPT and Claude Code with separate totals, active days and peak days](examples/both-90.svg)

<details>
<summary>See ChatGPT or Claude Code on its own</summary>

**ChatGPT** · Codex and Work

![ChatGPT over 12 months](examples/codex-365.svg)
![ChatGPT over 90 days](examples/codex-90.svg)

**Claude Code** · Local sessions

![Claude Code over 12 months](examples/claude-365.svg)
![Claude Code over 90 days](examples/claude-90.svg)

</details>

All six examples use fictional data.

## Setup

```sh
brew install nanomader/tap/tokenquilt
```

If Homebrew requests trust, review [the formula](https://github.com/nanomader/homebrew-tap/blob/main/Formula/tokenquilt.rb). To approve just TokenQuilt, run `brew trust --formula nanomader/tap/tokenquilt` and retry the install.

Homebrew installs Python and [GitHub CLI](https://cli.github.com/). Run `gh auth login` and create a public [profile repository](https://docs.github.com/en/account-and-profile/how-tos/profile-customization/managing-your-profile-readme) named after your GitHub login.

* **ChatGPT** needs [Codex CLI](https://learn.chatgpt.com/docs/codex/cli) signed in with `codex login`.
* **Claude Code** reads [local sessions](https://code.claude.com/docs/en/how-claude-code-works). It needs no public profile or API key.

Choose `--source codex`, `--source claude` or `--source both` and `--days 365` or `--days 90`. New installations default to ChatGPT and 365 days. Later commands reuse your saved choices.

Replace `octocat` with your GitHub login. These commands let you inspect the banner and check the destination before publishing.

```sh
tokenquilt preview --source both --days 90 -o preview.svg
open preview.svg
tokenquilt setup octocat --source both --days 90
```

When the preview looks right, publish it and start daily updates.

```sh
tokenquilt setup octocat --source both --days 90 --publish
```

Add this line to your profile README once.

```md
[![Token activity](tokenquilt.svg)](https://github.com/nanomader/tokenquilt)
```

Your Mac checks around 8:10 each morning, catches up at login or wake and retries hourly on failure. Unchanged banners create no commits. Add `--manual` to both setup commands on Linux or to manage your own schedule.

<details>
<summary>What becomes public?</summary>

Only `tokenquilt.svg` goes to GitHub. Its labels, totals, dates and activity patterns remain visible in Git history. Chats, credentials and session files stay off GitHub.

**ChatGPT** uses the [Codex app server](https://learn.chatgpt.com/docs/app-server) for workspace totals. The year view shows lifetime stats alongside 365 days of activity. Changing your Codex account or workspace pauses updates.

**Claude Code** counts input, output, cache reads and cache writes from all accounts in `~/.claude/projects`. Set `CLAUDE_CONFIG_DIR` before preview and setup to use another folder. Dots mark days before the first available record. Missing logs can leave gaps. These are local counts, so the two sources keep separate totals.

When enabled, the updater saves hashed message IDs, dates and token counts on your Mac to retain up to 365 days as logs expire. Switching sources keeps this archive. `tokenquilt uninstall` deletes it and stops updates. The public file stays in place.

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
| `tokenquilt status` | Show saved options, schedule and last successful update |
| `tokenquilt sync --dry-run` | Check GitHub for a change without writing |
| `tokenquilt sync` | Publish now if the banner changed |
| `tokenquilt uninstall` | Stop updates and remove local settings and counts |

**Upgrading from 1.x** Run `tokenquilt setup YOUR_LOGIN` to check your saved choices, then repeat with `--publish`. This replaces the old job. You can remove the desktop app. The daily job uses the new version after each `brew upgrade tokenquilt`.

[MIT license](LICENSE) · [Build and test](DEVELOPMENT.md) · [Icon credits](tokenquilt/icons/README.md)
