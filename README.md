# TokenQuilt · Show ChatGPT and Claude Code activity on GitHub

![A quilt of glowing squares forms the northern lights above a mountain cabin.](banner.jpg)

Turn your token history into a GitHub profile banner. Choose **ChatGPT**, **Claude Code** or **both**. Your Mac updates it daily.

**[Download TokenQuilt for Mac](https://github.com/nanomader/tokenquilt/releases/latest/download/TokenQuilt.dmg)** · [Setup](#setup) · [Live ChatGPT example](https://github.com/nanomader)

Free and open source. Signed and notarized for macOS 13 or later on Apple silicon and Intel.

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

You need [Python 3.9 or newer](https://www.python.org/downloads/macos/), [GitHub CLI](https://cli.github.com/) with `gh auth login`, and a public [profile repository](https://docs.github.com/en/account-and-profile/how-tos/profile-customization/managing-your-profile-readme) named after your GitHub login.

* **ChatGPT** needs a recent [Codex CLI](https://learn.chatgpt.com/docs/codex/cli) signed in with `codex login`.
* **Claude Code** needs local [Claude Code sessions](https://code.claude.com/docs/en/how-claude-code-works). No API key or public Claude profile is needed.

1. Open the [disk image](https://github.com/nanomader/tokenquilt/releases/latest/download/TokenQuilt.dmg), drag TokenQuilt to Applications and open it.
2. Choose a source and period, then click **Preview**. Check the totals before sharing.
3. Enter your GitHub login and click **Publish and update daily**.
4. Paste this line into your profile README once.

```md
[![Token activity](tokenquilt.svg)](https://github.com/nanomader/tokenquilt)
```

To switch layouts or upgrade an existing updater, preview and publish again. The README link stays the same.

<details>
<summary>What becomes public?</summary>

Only `tokenquilt.svg` goes to GitHub. Its labels, totals, dates and activity patterns remain visible in Git history. Chats, credentials and session files stay off GitHub.

**ChatGPT** uses the [Codex app server](https://learn.chatgpt.com/docs/app-server) for workspace totals. The year view shows lifetime stats alongside 365 days of activity. Changing your Codex account or workspace pauses updates.

**Claude Code** counts input, output, cache reads and cache writes from all accounts in `~/.claude/projects`. Dots mark days before the first available record. Missing logs can leave gaps. These are local counts, so the two sources keep separate totals.

When enabled, the updater saves hashed message IDs, dates and token counts on your Mac to retain up to 365 days as logs expire. Switching sources keeps this archive. **Remove updater** deletes it and stops updates. The public file stays in place.

</details>

<details>
<summary>Use the command line</summary>

```sh
git clone https://github.com/nanomader/tokenquilt.git
cd tokenquilt
python3 tokenquilt.py preview --source both --days 90 > preview.svg
open preview.svg
```

Replace `octocat` with your GitHub login. This publishes immediately and enables daily updates on macOS.

```sh
python3 tokenquilt.py install octocat --source both --days 90
```

Both commands accept `--source codex|claude|both` and `--days 365|90`. The defaults are ChatGPT and 365 days. Set `CLAUDE_CONFIG_DIR` before preview and install to use a custom Claude folder.

* `python3 tokenquilt.py sync` refreshes the installed banner now.
* `python3 tokenquilt.py uninstall` removes the updater and saved counts.

</details>

Your Mac checks around 8:10 each morning, catches up at login or wake and retries hourly after failures. Unchanged banners create no commits. You can quit the app.

[MIT license](LICENSE) · [Build and test](DEVELOPMENT.md) · [Icon credits](icons/README.md)
