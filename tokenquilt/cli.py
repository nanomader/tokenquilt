"""Publish coding agent activity on your GitHub profile."""

import argparse
import json
import os
import plistlib
import sqlite3
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path

from . import VERSION, updater


class UsageError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def parser():
    cli = Parser(prog="tokenquilt", description=__doc__, allow_abbrev=False)
    cli.add_argument("--version", action="store_true", help="Show the CLI version")
    cli.add_argument("--json", action="store_true", help="Return one JSON object, including on failure")
    commands = cli.add_subparsers(dest="action", metavar="COMMAND")

    def command(name, help_text):
        sub = commands.add_parser(name, help=help_text, description=help_text, allow_abbrev=False)
        sub.add_argument(
            "--json", action="store_true", default=argparse.SUPPRESS, help="Return a JSON object"
        )
        return sub

    preview = command("preview", "Render locally without contacting GitHub")
    preview.add_argument("-o", "--output", type=Path, help="Write an SVG file. JSON alone returns metadata.")
    setup = command("setup", "Check your profile and preview the change. Use --publish to apply it.")
    setup.add_argument("owner", metavar="LOGIN", help="GitHub login that owns the public profile repository")
    setup.add_argument(
        "--publish", action="store_true", help="Publish tokenquilt.svg and save these settings"
    )
    setup.add_argument("--expected-preview", metavar="SHA256", help="Require a matching preview digest")
    setup.add_argument("--manual", action="store_true", help="Use tokenquilt sync without a Mac schedule")
    for sub in (preview, setup):
        sub.add_argument(
            "--source",
            type=updater.source_list,
            metavar="LIST",
            help="Comma separated sources from codex,claude,agy,grok",
        )
        sub.add_argument("--days", type=int, choices=(365, 90), help="Saved period or 365")
    account = command("account", "Approve the current Codex workspace for the public banner")
    account.add_argument(
        "operation", choices=("add",), help="Save its counts and include them in future updates"
    )
    command("status", "Show saved options and schedule without reading usage or contacting GitHub")
    sync = command("sync", "Refresh the configured banner on GitHub")
    sync.add_argument("--dry-run", action="store_true", help="Report changes without publishing")
    command("daily", "Collect Codex usage now and publish only when due")
    command("uninstall", "Remove local settings, saved counts and schedule. Leave GitHub unchanged.")
    return cli


def run(args):
    action = args.action
    if args.version:
        return {}, VERSION
    if action == "status":
        result = updater.status()
        return result, "\n".join(f"{key}: {value}" for key, value in result.items())
    if action == "preview":
        result, svg = updater.preview(args.source, args.days, args.output)
        return result, f"Saved {args.output}" if args.output else svg
    if action == "account":
        with updater.exclusive():
            result = updater.add_account()
        return result, (
            f"Tracking {result['codex_accounts']} Codex accounts for {result['owner']}. "
            "The next publication will include their combined usage."
        )
    if action == "uninstall":
        with updater.exclusive():
            return updater.uninstall(), "Removed local updater and counts. GitHub is unchanged."
    apply = args.publish if action == "setup" else not getattr(args, "dry_run", False)
    with updater.exclusive(wait=action == "daily") if apply else nullcontext():
        if action == "setup":
            result = updater.setup(
                args.owner,
                args.source,
                args.days,
                apply=apply,
                manual=args.manual,
                expected=args.expected_preview,
            )
        else:
            result = updater.sync(daily=action == "daily", dry_run=not apply)
    if result["change"] == "waiting":
        return result, "Waiting for the other approved account. Your public banner is unchanged."
    if result["change"] == "skipped":
        return result, "Already refreshed today."
    label = {"unchanged": "Card already current", "create": "Created banner", "update": "Updated banner"}
    message = label[result["change"]] if apply else f"Preview only. Planned change: {result['change']}"
    message += f"\n{result['url']}"
    if action == "setup":
        if apply:
            message += "\nDaily updates enabled." if result["daily"] else "\nRun tokenquilt sync to refresh."
            message += f"\nAdd this to your profile README once.\n{result['readme']}"
        else:
            message += "\nRun the same command with --publish to apply."
    return result, message


def main():
    os.umask(0o077)
    cli = parser()
    action = None
    try:
        args = cli.parse_args()
        action = args.action or ("version" if args.version else None)
        if not action:
            if args.json:
                raise UsageError("Choose a command. Run tokenquilt --help for the list.")
            cli.print_help()
            return
        if args.version and args.action:
            raise UsageError("Use --version without a command.")
        result, message = run(args)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        sqlite3.Error,
        plistlib.InvalidFileException,
        subprocess.SubprocessError,
    ) as error:
        code = 2 if isinstance(error, UsageError) else 1
        message = str(error)
        if isinstance(error, FileNotFoundError) and error.filename in ("gh", "codex"):
            message = f"Install {error.filename} and sign in first."
        if "--json" in sys.argv[1:]:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "version": VERSION,
                        "command": action,
                        "error": {"code": "usage" if code == 2 else "runtime", "message": message},
                    }
                )
            )
        else:
            print(f"tokenquilt: {message}", file=sys.stderr)
        raise SystemExit(code) from None
    if args.json:
        print(json.dumps({"ok": True, "version": VERSION, "command": action, **result}))
    else:
        print(message, end="" if message.endswith("\n") else "\n")
