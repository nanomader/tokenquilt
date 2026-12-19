"""Share one collection and publication path across the CLI and the daily job."""

import fcntl
import hashlib
import json
import os
import subprocess
from contextlib import contextmanager, nullcontext
from datetime import date, datetime, timedelta
from pathlib import Path

from . import schedule
from .card import MARKER, render
from .claude_usage import claude_session
from .codex_usage import read_chatgpt
from .github_profile import publish, validate_owner
from .schedule import LOG, STATE, write_atomic

CONFIG = STATE / "account.json"
LAST = STATE / "last-success"
ARCHIVE = STATE / "claude.sqlite3"
SOURCES = ("codex", "claude", "both")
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


def load_settings():
    if not CONFIG.exists():
        return {}
    saved = json.loads(CONFIG.read_text())
    # Version 1.0 stored only the owner and the workspace fingerprint.
    validate_owner(saved["owner"])
    saved.setdefault("source", "codex")
    saved.setdefault("days", 365)
    if saved["source"] not in SOURCES or saved["days"] not in (90, 365):
        raise ValueError("Invalid calendar settings. Check the TokenQuilt configuration.")
    if saved["source"] != "claude" and not saved.get("account"):
        raise ValueError("Missing workspace binding. Run tokenquilt uninstall and set up again.")
    if saved["source"] != "codex" and not saved.get("projects"):
        raise ValueError("Missing Claude directory. Run tokenquilt uninstall and set up again.")
    return saved


def public_settings(settings):
    # Never include workspace fingerprints, project paths or session data in JSON.
    return {key: settings.get(key) for key in ("owner", "source", "days")}


def period():
    # The first successful run after 8 am local time covers this update period.
    return (datetime.now() - timedelta(hours=8)).date().isoformat()


def last_success():
    return LAST.read_text().strip() if LAST.exists() else None


def status():
    settings = load_settings()
    last = last_success()
    return dict(
        public_settings(settings),
        **schedule.status(),
        configured=bool(settings),
        last_success=last,
        due=bool(settings) and last != period(),
    )


@contextmanager
def collect(previous, source=None, days=None, *, save=False, scheduled=False):
    selected = source or previous.get("source", "codex")
    settings = dict(previous, source=selected, days=days or previous.get("days", 365))
    chat = None
    session = nullcontext()
    today = date.today()
    if selected in ("codex", "both"):
        settings["account"], chat = read_chatgpt(previous.get("account"))
    if selected in ("claude", "both"):
        # launchd has no access to the user's shell environment.
        custom = os.environ.get("CLAUDE_CONFIG_DIR")
        default = (Path(custom or Path.home() / ".claude") / "projects").resolve()
        projects = Path(previous.get("projects", default))
        if (not scheduled and custom and projects != default) or projects.resolve() != projects:
            raise ValueError("Claude directory changed. Switch back or uninstall before changing sources.")
        settings["projects"] = str(projects)
        session = claude_session(projects, today, ARCHIVE, save=save)
    with session as claude:
        svg = render(chat, claude, period=settings["days"], today=today)
        yield settings, svg, hashlib.sha256(svg.encode()).hexdigest()


def preview(source, days, output):
    with collect(load_settings(), source, days) as (settings, svg, digest):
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
    previous = load_settings()
    if previous.get("owner", owner).lower() != owner.lower():
        raise ValueError("A different GitHub login is configured. Uninstall first.")
    selected = source or previous.get("source", "codex")
    plist = None if manual else schedule.agent(selected)
    with collect(previous, selected, days, save=apply) as (settings, svg, digest):
        if expected is not None and digest != expected:
            raise ValueError("Activity changed since the preview. Preview again before publishing.")
        settings["owner"] = owner
        result = publish(owner, svg, dry_run=not apply)
    if apply:
        try:
            write_atomic(CONFIG, json.dumps(settings).encode())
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
        raise ValueError("Run tokenquilt setup LOGIN first.")
    window = period()
    if daily and last_success() == window:
        return {"change": "skipped", "last_success": window}
    with collect(settings, save=not dry_run, scheduled=True) as (_, svg, digest):
        result = publish(settings["owner"], svg, dry_run=dry_run)
    if not dry_run:
        write_atomic(LAST, window.encode())
        write_atomic(LOG, b"")
    return dict(public_settings(settings), **result, sha256=digest, dry_run=dry_run)


def uninstall():
    schedule.stop()
    for path in (CONFIG, LOG, LAST, ARCHIVE):
        path.unlink(missing_ok=True)
    if STATE.is_dir() and not any(STATE.iterdir()):
        STATE.rmdir()
    return {"configured": False, "scheduled": False}
