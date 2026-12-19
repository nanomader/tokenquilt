"""Preview a GitHub activity banner or publish it daily from your Mac."""

import argparse
import hashlib
import json
import os
import plistlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

from card import render
from claude_usage import read_claude
from codex_usage import read_chatgpt
from github_profile import publish, validate_owner
from version import VERSION

HOME = Path.home()
APP = HOME / "Library/Application Support/TokenQuilt"
LABEL = "io.github.nanomader.tokenquilt"
PLIST = HOME / "Library/LaunchAgents" / f"{LABEL}.plist"
CONFIG = APP / "account.json"
LAST = APP / "last-success"
LOG = APP / "error.log"
ARCHIVE = APP / "claude.sqlite3"
FILES = (
    "card.py",
    "tokenquilt.py",
    "github_profile.py",
    "codex_usage.py",
    "claude_usage.py",
    "version.py",
    "icons/codex.svg",
    "icons/claude.svg",
    "icons/LICENSE",
    "LICENSE",
)
SOURCES = ("codex", "claude", "both")


def load_settings():
    if not CONFIG.exists():
        return {}
    settings = json.loads(CONFIG.read_text())
    # Installations before 1.1 only had an owner and a Codex account.
    settings.setdefault("source", "codex")
    settings.setdefault("days", 365)
    if settings["source"] not in SOURCES or settings["days"] not in (90, 365):
        raise ValueError("Invalid calendar settings. Run install again.")
    if settings["source"] != "claude" and not settings.get("account"):
        raise ValueError("Missing workspace binding. Uninstall and set up TokenQuilt again.")
    if settings["source"] != "codex" and not settings.get("projects"):
        raise ValueError("Missing Claude Code directory. Uninstall and set up TokenQuilt again.")
    return settings


def claude_projects():
    return (Path(os.environ.get("CLAUDE_CONFIG_DIR") or HOME / ".claude") / "projects").resolve()


def collect(source, days, previous, *, save=False, scheduled=False):
    """Select providers before reading any data. Never fall back to another source."""
    if source not in SOURCES:
        raise ValueError("Unknown source.")
    settings = dict(previous, source=source, days=days)
    codex = claude = None
    today = date.today()
    if source in ("codex", "both"):
        settings["account"], codex = read_chatgpt(previous.get("account"))
    if source in ("claude", "both"):
        # launchd may have a different environment from the original shell.
        projects = Path(previous["projects"]) if scheduled else claude_projects()
        if previous.get("projects", str(projects)) != str(projects):
            raise ValueError("Claude directory changed. Switch back or uninstall before changing sources.")
        settings["projects"] = str(projects)
        claude = read_claude(projects, today, ARCHIVE, save=save)
    return settings, render(codex, claude, period=days, today=today)


def replace_file(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(data)
            tmp.flush()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def update_period():
    # Keep retrying until the first success after 8 am local time.
    return (datetime.now() - timedelta(hours=8)).date().isoformat()


def sync(daily=False):
    period = update_period()
    if daily and LAST.exists() and LAST.read_text() == period:
        return
    settings = load_settings()
    if not settings:
        raise ValueError("Run install with your GitHub login first.")
    _, svg = collect(settings["source"], settings["days"], settings, save=True, scheduled=True)
    print(publish(settings["owner"], svg))
    replace_file(LAST, period.encode())
    LOG.write_text("")


def launchctl(*args, check=True):
    return subprocess.run(["launchctl", *args], check=check, capture_output=True)


def unload():
    domain = f"gui/{os.getuid()}"
    if launchctl("print", f"{domain}/{LABEL}", check=False).returncode == 0:
        launchctl("bootout", f"{domain}/{LABEL}")
    return domain


def agent_settings(source):
    executables = ["gh"] if source == "claude" else ["codex", "gh"]
    paths = []
    for executable in executables:
        path = shutil.which(executable)
        if not path:
            raise ValueError(f"Install {executable} and sign in first.")
        paths.append(str(Path(path).parent))
    # A stable Homebrew symlink survives patch upgrades of the same interpreter.
    python = shutil.which("python3")
    if not python or not Path(python).samefile(sys.executable):
        python = sys.executable
    paths.extend(["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"])
    return plistlib.dumps(
        {
            "Label": LABEL,
            "RunAtLoad": True,
            "StartCalendarInterval": {"Minute": 10},
            "ProgramArguments": [python, "-E", "-s", "-B", str(APP / "tokenquilt.py"), "daily"],
            "EnvironmentVariables": {"PATH": ":".join(dict.fromkeys(paths))},
            "StandardErrorPath": str(LOG),
        }
    )


def install(owner, source, days, expected=None):
    validate_owner(owner)
    previous = load_settings()
    if previous.get("owner", owner).lower() != owner.lower():
        raise ValueError("A different GitHub login is configured. Uninstall first.")
    plist = agent_settings(source)
    APP.mkdir(parents=True, mode=0o700, exist_ok=True)
    settings, svg = collect(source, days, previous, save=True)
    if expected and hashlib.sha256(svg.encode()).hexdigest() != expected:
        raise ValueError("Activity changed since the preview. Preview again before publishing.")
    settings["owner"] = owner
    root = Path(__file__).parent
    files = {name: (root / name).read_bytes() for name in FILES}
    print(publish(owner, svg))
    try:
        domain = unload()
        for name, contents in files.items():
            replace_file(APP / name, contents)
        replace_file(CONFIG, json.dumps(settings).encode())
        replace_file(LAST, update_period().encode())
        replace_file(PLIST, plist)
        launchctl("bootstrap", domain, str(PLIST))
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError(
            "The banner is public. Daily updates could not start. Check Login Items in System Settings "
            f"and publish again to retry. Details: {error}"
        ) from error
    print("Daily updates enabled. Add ![Token activity](tokenquilt.svg) to your profile README.")


def uninstall():
    unload()
    for path in [PLIST, CONFIG, LOG, LAST, ARCHIVE, *(APP / f for f in FILES)]:
        path.unlink(missing_ok=True)
    for folder in (APP / "icons", APP):
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    print("Local updates and saved counts removed. The GitHub card is unchanged.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    commands = parser.add_subparsers(dest="action", required=True)
    for command, help_text in (
        ("preview", "Print a local SVG"),
        ("install", "Publish and enable daily updates"),
    ):
        sub = commands.add_parser(command, help=help_text)
        if command == "install":
            sub.add_argument("owner", help="Your GitHub login")
            sub.add_argument("--expected-preview", help=argparse.SUPPRESS)
        sub.add_argument("--source", choices=SOURCES, default="codex", help="Default is codex (ChatGPT)")
        sub.add_argument("--days", type=int, choices=(365, 90), default=365)
    commands.add_parser("sync", help="Refresh the installed card now")
    commands.add_parser("daily", help="Refresh only if due")
    commands.add_parser("uninstall", help="Remove the local schedule and saved counts")
    args = parser.parse_args()
    if args.action == "preview":
        _, svg = collect(args.source, args.days, load_settings())
        print(svg, end="")
    elif sys.platform != "darwin":
        parser.error("The scheduled updater requires macOS.")
    elif args.action == "install":
        install(args.owner, args.source, args.days, args.expected_preview)
    elif args.action == "uninstall":
        uninstall()
    else:
        sync(args.action == "daily")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except FileNotFoundError as error:
        if error.filename in ("gh", "codex"):
            sys.exit(f"Install {error.filename} and sign in first. See the TokenQuilt setup guide.")
        sys.exit(f"TokenQuilt could not find a required file. Run install again. {error}")
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, subprocess.SubprocessError) as error:
        sys.exit(f"TokenQuilt ({datetime.now():%Y-%m-%d %H:%M}): {error}")
