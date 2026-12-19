#!/usr/bin/env python3
"""Read a ChatGPT activity card locally and sync it to a GitHub profile."""

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
import threading
from datetime import datetime, timedelta

from card import MARKER, render

HOME = Path.home()
APP = HOME / "Library/Application Support/TokenQuilt"
LABEL = "io.github.nanomader.tokenquilt"
PLIST = HOME / "Library/LaunchAgents" / f"{LABEL}.plist"
CONFIG = APP / "account.json"
LAST = APP / "last-success"
LOG = APP / "error.log"
FILES = ("card.py", "tokenquilt.py")


def identity(response):
    user = response.get("userId")
    workspace = (response.get("workspaceRouting") or {}).get("chatgptAccountId")
    if not user or not workspace:
        raise ValueError("Update Codex CLI and sign in with ChatGPT using codex login.")
    return hashlib.sha256(f"{user}\n{workspace}".encode()).hexdigest()


def activity(expected=None):
    """Use Codex's own authentication. No prompts, conversations or token files."""
    with subprocess.Popen(
        ["codex", "app-server", "--stdio"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, text=True, cwd=HOME
    ) as server:
        def request(method, n=None, params=None):
            data = {"method": method}
            if n is not None:
                data["id"] = n
            if params is not None:
                data["params"] = params
            print(json.dumps(data), file=server.stdin, flush=True)
            if n is None:
                return
            for line in server.stdout:
                response = json.loads(line)
                if response.get("id") == n:
                    if "result" in response:
                        return response["result"]
                    break
            raise ValueError(f"Codex could not complete {method}. Check codex login status and your connection.")

        timer = threading.Timer(45, server.kill)
        timer.start()
        try:
            request("initialize", 1, {"clientInfo": {"name": "tokenquilt", "version": "1.0"}})
            request("initialized")
            account = identity(request("account/read", 2, {}))
            if expected and account != expected:
                raise ValueError("Codex account or workspace changed. Switch back before syncing.")
            usage = request("account/usage/read", 3)
            if account != identity(request("account/read", 4, {})):
                raise ValueError("Codex account changed while reading usage. Try again.")
            return account, render(usage)
        finally:
            timer.cancel()
            server.stdin.close()
            try:
                server.wait(timeout=3)
            except subprocess.TimeoutExpired:
                server.kill()


def github(path, body=None, optional=False):
    args = ["gh", "api", "--hostname", "github.com", path]
    if body is not None:
        args += ["--method", "PUT", "--input", "-"]
    result = subprocess.run(args, input=json.dumps(body) if body else None,
                            capture_output=True, text=True, timeout=40, cwd=HOME)
    if result.returncode:
        if optional and "HTTP 404" in result.stderr:
            return None
        status = re.search(r"HTTP \d{3}", result.stderr)
        code = status[0] if status else "request failed"
        raise ValueError(f"GitHub {code} at {path}. Check gh auth status and profile repository access.")
    return json.loads(result.stdout)


def publish(owner, svg):
    user = github("user")
    if user["login"].lower() != owner.lower():
        raise ValueError("GitHub account changed. Switch back with gh auth switch.")
    repo = f"repos/{owner}/{owner}"
    info = github(repo)
    if info["private"] or info["full_name"].lower() != f"{owner}/{owner}".lower():
        raise ValueError("Expected a public GitHub profile repository matching your login.")
    path = repo + "/contents/tokenquilt.svg"
    old = github(path, optional=True)
    committer = {"name": owner, "email": f"{user['id']}+{owner}@users.noreply.github.com"}
    author = {"name": "TokenQuilt", "email": "sync@tokenquilt.invalid"}
    body = {"message": "Update ChatGPT token activity", "author": author, "committer": committer,
            "content": base64.b64encode(svg.encode()).decode()}
    if old is not None:
        previous = base64.b64decode(old["content"]).decode()
        if previous == svg:
            return "Card already current"
        if old.get("type") != "file" or MARKER not in previous:
            raise ValueError("Another tokenquilt.svg exists. Move it before publishing.")
        body["sha"] = old["sha"]
    github(path, body)
    return f"Updated https://github.com/{owner}/{owner}/blob/{info['default_branch']}/tokenquilt.svg"


def sync(daily=False):
    # At login and ten minutes past each hour, skip work after the first success.
    period = (datetime.now() - timedelta(hours=8)).date().isoformat()
    if daily and LAST.exists() and LAST.read_text() == period:
        return
    if not CONFIG.exists():
        raise ValueError("Run install with your GitHub login first.")
    settings = json.loads(CONFIG.read_text())
    _, svg = activity(settings["account"])
    print(publish(settings["owner"], svg))
    LAST.write_text(period)
    LOG.write_text("")


def launchctl(*args, check=True):
    return subprocess.run(["launchctl", *args], check=check, capture_output=True)


def unload():
    domain = f"gui/{os.getuid()}"
    if launchctl("print", f"{domain}/{LABEL}", check=False).returncode == 0:
        launchctl("bootout", f"{domain}/{LABEL}")
    return domain


def install(owner):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}", owner):
        raise ValueError("Use your GitHub login, for example octocat.")
    previous = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    if previous.get("owner", owner).lower() != owner.lower():
        raise ValueError("A different GitHub login is configured. Uninstall first.")
    account, svg = activity(previous.get("account"))
    print(publish(owner, svg))
    APP.mkdir(parents=True, mode=0o700, exist_ok=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    domain = unload()
    for filename in FILES:
        shutil.copyfile(Path(__file__).with_name(filename), APP / filename)
    CONFIG.write_text(json.dumps({"owner": owner, "account": account}))
    paths = [str(Path(shutil.which(exe)).parent) for exe in ("codex", "gh")]
    python = shutil.which("python3") or sys.executable
    PLIST.write_bytes(plistlib.dumps({
        "Label": LABEL, "RunAtLoad": True, "StartCalendarInterval": {"Minute": 10},
        "ProgramArguments": [python, "-B", str(APP / "tokenquilt.py"), "daily"],
        "EnvironmentVariables": {"PATH": ":".join(paths + ["/usr/bin", "/bin", "/usr/sbin", "/sbin"])},
        "StandardErrorPath": str(LOG),
    }))
    launchctl("bootstrap", domain, str(PLIST))
    print("Daily updates enabled. Add ![ChatGPT token activity](tokenquilt.svg) to your profile README.")


def uninstall():
    unload()
    for path in [PLIST, CONFIG, LOG, LAST, *(APP / f for f in FILES)]:
        path.unlink(missing_ok=True)
    if APP.exists() and not any(APP.iterdir()):
        APP.rmdir()
    print("Daily updates disabled. The GitHub card is unchanged.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("preview", help="Print the SVG locally without publishing it")
    sub.add_parser("install", help="Publish the card and enable daily updates").add_argument("owner")
    sub.add_parser("sync", help="Refresh the installed card now")
    sub.add_parser("daily", help="Refresh only if due")
    sub.add_parser("uninstall", help="Remove the local schedule and settings")
    args = parser.parse_args()
    if args.action == "preview":
        print(activity()[1], end="")
    elif sys.platform != "darwin":
        parser.error("The scheduled updater requires macOS.")
    elif args.action == "install":
        install(args.owner)
    elif args.action == "uninstall":
        uninstall()
    else:
        sync(args.action == "daily")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        sys.exit(f"TokenQuilt ({datetime.now():%Y-%m-%d %H:%M}): {error}")
