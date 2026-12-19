# TokenQuilt · Show ChatGPT activity on GitHub

![A quilt of glowing squares forms the northern lights above a mountain cabin.](banner.jpg)

Show a year of ChatGPT token activity on your GitHub profile. [See my calendar](https://github.com/nanomader).

## Try it locally

You need Python 3.9 or newer and a recent [Codex CLI](https://learn.chatgpt.com/docs/codex/cli) signed in with ChatGPT. No extra packages or API key required.

```sh
git clone https://github.com/nanomader/tokenquilt.git
cd tokenquilt
python3 tokenquilt.py preview > preview.svg
open preview.svg
```

Check that the totals match your ChatGPT workspace. Each square is one day. Brighter squares mean more tokens. The date comes from the [Codex app server](https://learn.chatgpt.com/docs/app-server).

## Publish on macOS

Sign in with [GitHub CLI](https://cli.github.com/). You need a public [profile repository](https://docs.github.com/en/account-and-profile/how-tos/profile-customization/managing-your-profile-readme). Replace `octocat` with your GitHub login.

```sh
python3 tokenquilt.py install octocat
```

Only `tokenquilt.svg` goes into `octocat/octocat`. Your totals, longest task duration, streaks and calendar are public in Git history. TokenQuilt never uploads chats, credentials or raw daily counts.

Add this line to your profile README.

```md
[![ChatGPT token activity](tokenquilt.svg)](https://github.com/nanomader/tokenquilt)
```

Your Mac updates the card daily around 8:10 local time. It catches up at login or on wake and retries hourly on failure. Switching accounts or workspaces pauses updates. Unchanged cards create no commits.

* `python3 tokenquilt.py sync` refreshes now and reports errors.
* `python3 tokenquilt.py uninstall` removes the local updater and leaves the published card in place.

[MIT license](LICENSE)
