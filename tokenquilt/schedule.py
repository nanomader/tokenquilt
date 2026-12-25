"""One user LaunchAgent. Its runner is the installed CLI, even after a brew upgrade."""

import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipapp
from pathlib import Path

LABEL = "io.github.nanomader.tokenquilt"
HOME = Path.home()
STATE = HOME / (
    "Library/Application Support/TokenQuilt" if sys.platform == "darwin" else ".local/share/tokenquilt"
)
PLIST = HOME / "Library/LaunchAgents" / f"{LABEL}.plist"
LOG = STATE / "error.log"


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(data)
            tmp.flush()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def runner_path():
    # Keep the symlink in bin, not its target in a versioned Homebrew Cellar.
    path = Path(sys.argv[0]).absolute()
    if not os.access(path, os.X_OK) or path.name == "__main__.py":
        raise ValueError("Install the tokenquilt command before scheduling, or use --manual.")
    if str(path).startswith("/Volumes/"):
        raise ValueError("Copy tokenquilt to a permanent folder before scheduling.")
    return path


def agent(source):
    if sys.platform != "darwin":
        raise ValueError(
            "Daily scheduling requires macOS. Add --manual and schedule tokenquilt sync yourself."
        )
    tools = ["gh"]
    if zipapp.get_interpreter(runner_path()) == "/usr/bin/env python3":
        tools.append("python3")
    if "codex" in source.split(","):
        tools.append("codex")
    paths = []
    for tool in tools:
        path = shutil.which(tool)
        if not path:
            raise ValueError(f"Install {tool} before enabling daily updates.")
        paths.append(str(Path(path).absolute().parent))
    paths.extend(["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"])
    return plistlib.dumps(
        {
            "Label": LABEL,
            "RunAtLoad": True,
            "StartCalendarInterval": {"Minute": 10},
            "ProgramArguments": [str(runner_path()), "daily"],
            "EnvironmentVariables": {"PATH": ":".join(dict.fromkeys(paths))},
            "StandardErrorPath": str(LOG),
        }
    )


def launchctl(*args, check=True):
    return subprocess.run(["launchctl", *args], check=check, capture_output=True, text=True, timeout=20)


def domain():
    return f"gui/{os.getuid()}"


def registration():
    return launchctl("print", f"{domain()}/{LABEL}", check=False)


def status():
    if sys.platform != "darwin" or not PLIST.exists():
        return {"scheduled": False, "runner": None, "last_exit": None}
    args = plistlib.loads(PLIST.read_bytes())["ProgramArguments"]
    job = registration()
    match = re.search(r"last exit code = (\d+)", job.stdout)
    return {
        "scheduled": job.returncode == 0,
        "runner": args[0] if len(args) == 2 and args[1] == "daily" else None,
        "last_exit": int(match[1]) if match else None,
    }


def stop():
    if sys.platform == "darwin" and PLIST.exists():
        if registration().returncode == 0:
            launchctl("bootout", f"{domain()}/{LABEL}")
        PLIST.unlink(missing_ok=True)


def apply(plist):
    if plist and PLIST.exists() and PLIST.read_bytes() == plist and registration().returncode == 0:
        return
    stop()
    if plist:
        write_atomic(PLIST, plist)
        launchctl("bootstrap", domain(), str(PLIST))
        if registration().returncode:
            raise ValueError("The LaunchAgent did not load.")
