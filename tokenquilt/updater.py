"""Share one collection and publication path across the CLI and the daily job."""

import fcntl
import hashlib
import json
import os
import subprocess
from contextlib import ExitStack, contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

from . import schedule
from .archive import local_session, observations
from .card import MARKER, PROVIDERS, render
from .codex_usage import WaitingForAccount, capture, combined
from .github_profile import publish, validate_owner
from .local_usage import agy_observations, grok_observations
from .schedule import LOG, STATE, write_atomic

CONFIG = STATE / "settings.json"
LAST = STATE / "last-success"
READERS = {"claude": observations, "agy": agy_observations, "grok": grok_observations}
SNIPPET = "[![Token activity](tokenquilt.svg)](https://github.com/nanomader/tokenquilt)"


@contextmanager
def exclusive(*, wait=False):
    """An agent and launchd may request an update at the same time."""
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    handle = os.open(STATE, os.O_RDONLY)
    try:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError as error:
            raise ValueError("Another TokenQuilt update is running. Retry shortly.") from error
        yield
    finally:
        os.close(handle)


def source_list(value):
    names = value.split(",")
    if len(set(names)) != len(names) or not set(names) <= PROVIDERS.keys():
        raise ValueError("Choose each source once from codex,claude,agy,grok.")
    return ",".join(key for key in PROVIDERS if key in names)


def load_settings():
    if not CONFIG.exists():
        return {}
    saved = json.loads(CONFIG.read_text())
    validate_owner(saved["owner"])
    sources = source_list(saved["source"]).split(",")
    if saved["days"] not in (90, 365):
        raise ValueError("Invalid calendar settings. Check the TokenQuilt configuration.")
    if "codex" in sources and not saved["accounts"]:
        raise ValueError("Missing Codex accounts. Set up TokenQuilt again.")
    if any(key not in saved["folders"] for key in sources if key in READERS):
        raise ValueError("Missing local records folder. Set up TokenQuilt again.")
    return saved


def save_settings(settings):
    write_atomic(CONFIG, json.dumps(settings).encode())


def public_settings(settings):
    # Never include workspace fingerprints, project paths or session data in JSON.
    return {key: settings.get(key) for key in ("owner", "source", "days")}


def period():
    return (datetime.now() - timedelta(hours=8)).date().isoformat()


def last_success():
    return LAST.read_text().strip() if LAST.exists() else None


def status():
    settings = load_settings()
    last = last_success() if settings else None
    accounts = settings.get("accounts", {})
    return dict(
        public_settings(settings),
        **schedule.status(),
        configured=bool(settings),
        last_success=last,
        due=bool(settings) and last != period(),
        codex_accounts=len(accounts),
        waiting_for_accounts=sum(not entry for entry in accounts.values()),
        last_reads=[entry["seen"] if entry else None for entry in accounts.values()],
    )


def add_account():
    settings = load_settings()
    if "codex" not in settings.get("source", "").split(","):
        raise ValueError("Set up a banner with codex before adding another account.")
    accounts = settings["accounts"]
    previous = len(accounts)
    capture(accounts, enroll=True)
    save_settings(settings)
    return {"added": len(accounts) > previous, "codex_accounts": len(accounts), "owner": settings["owner"]}


def folder(name, settings, scheduled):
    home = Path.home()
    custom = os.environ.get("CLAUDE_CONFIG_DIR") if name == "claude" else None
    roots = {
        "claude": Path(custom or home / ".claude") / "projects",
        "agy": home / ".gemini/antigravity-cli/conversations",
        "grok": home / ".grok",
    }
    default = roots[name].resolve()
    path = Path(settings["folders"].setdefault(name, str(default)))
    if (not scheduled and custom and path != default) or path.resolve() != path:
        raise ValueError(f"{name} folder changed. Switch back or uninstall before changing folders.")
    return path


def refresh(settings, *, save=False):
    accounts = settings["accounts"]
    current = capture(accounts, enroll=not accounts)
    if save:
        save_settings(settings)
    if len(accounts) == 1:
        return current
    return combined(accounts, date.today())


@contextmanager
def collect(settings, *, save=False, scheduled=False, chat=None):
    stats = {}
    today = date.today()
    with ExitStack() as stack:
        for name in settings["source"].split(","):
            if name == "codex":
                stats[name] = chat or refresh(settings)
            else:
                stats[name] = stack.enter_context(
                    local_session(
                        folder(name, settings, scheduled),
                        today,
                        STATE / f"{name}.sqlite3",
                        READERS[name],
                        PROVIDERS[name].label,
                        save=save,
                    )
                )
        svg = render(**stats, period=settings["days"], today=today)
        yield svg, hashlib.sha256(svg.encode()).hexdigest()


def options(source, days):
    settings = load_settings() or {"accounts": {}, "folders": {}, "source": "codex", "days": 365}
    settings["source"] = source or settings["source"]
    settings["days"] = days or settings["days"]
    return settings


def preview(source, days, output):
    settings = options(source, days)
    with collect(settings) as (svg, digest):
        if output:
            if (
                output.suffix.lower() != ".svg"
                or output.is_symlink()
                or (
                    output.exists()
                    and (not output.is_file() or MARKER.encode() not in output.read_bytes()[:512])
                )
            ):
                raise ValueError("Choose a new .svg file or an existing TokenQuilt preview.")
            write_atomic(output, svg.encode())
        return dict(public_settings(settings), sha256=digest, output=str(output) if output else None), svg


def setup(owner, source, days, *, apply, manual, expected):
    validate_owner(owner)
    settings = options(source, days)
    if settings.get("owner", owner).lower() != owner.lower():
        raise ValueError("A different GitHub login is configured. Uninstall first.")
    settings["owner"] = owner
    plist = None if manual else schedule.agent(settings["source"])
    with collect(settings, save=apply) as (svg, digest):
        if expected is not None and digest != expected:
            raise ValueError("Activity changed since the preview. Preview again before publishing.")
        result = publish(owner, svg, dry_run=not apply)
    if apply:
        try:
            save_settings(settings)
            write_atomic(LAST, period().encode())
            write_atomic(LOG, b"")
            schedule.apply(plist)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            raise ValueError(
                "The banner is public. Local setup failed. Check Login Items and run setup again. "
                f"Details: {error}"
            ) from error
    return dict(
        public_settings(settings),
        **result,
        sha256=digest,
        dry_run=not apply,
        daily=bool(plist),
        readme=SNIPPET,
    )


def sync(*, daily=False, dry_run=False):
    settings = load_settings()
    if not settings:
        raise ValueError("Run tokenquilt setup LOGIN first. Version 3 requires a new setup.")
    window = period()
    chat = None
    if "codex" in settings["source"].split(","):
        # Capture even after today's publication or if GitHub is unavailable.
        try:
            chat = refresh(settings, save=not dry_run)
        except WaitingForAccount:
            if daily:
                return {"change": "waiting"}
            raise
    if daily and last_success() == window:
        return {"change": "skipped", "last_success": window}
    with collect(settings, save=not dry_run, scheduled=True, chat=chat) as (svg, digest):
        result = publish(settings["owner"], svg, dry_run=dry_run)
    if not dry_run:
        write_atomic(LAST, window.encode())
        write_atomic(LOG, b"")
    return dict(public_settings(settings), **result, sha256=digest, dry_run=dry_run)


def uninstall():
    schedule.stop()
    for path in (CONFIG, LOG, LAST, *(STATE / f"{name}.sqlite3" for name in READERS)):
        path.unlink(missing_ok=True)
    if STATE.is_dir() and not any(STATE.iterdir()):
        STATE.rmdir()
    return {"configured": False, "scheduled": False}
