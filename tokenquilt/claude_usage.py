"""Local Claude Code counts, including subagents and prompt cache activity."""

import hashlib
import json
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

TOKEN_FIELDS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


@dataclass(frozen=True)
class ClaudeCode:
    daily: dict[date, int]
    output: int


# A message can appear in several transcripts and in partial streaming updates.
# Keep one complete observation. Summing rows or taking each field's maximum
# separately can overcount a single response. The final two fields break ties.
UPSERT = """
    INSERT INTO usage VALUES (?, ?, ?, ?)
    ON CONFLICT(message) DO UPDATE SET
        tokens = excluded.tokens, output = excluded.output, day = excluded.day
    WHERE (excluded.tokens, excluded.output, excluded.day) > (tokens, output, day)
"""


def observations(projects, first_day, last_day):
    for path in projects.rglob("*.jsonl"):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            stream = path.open("rb")
        except FileNotFoundError:
            continue  # Claude may expire a session while we scan.
        with stream:
            for line in stream:
                if b'"usage"' not in line:
                    continue
                try:
                    row = json.loads(line)
                except (ValueError, RecursionError):
                    continue  # An active session may still be writing its final line.
                if not isinstance(row, dict) or row.get("type") != "assistant":
                    continue
                message = row.get("message")
                if not isinstance(message, dict) or message.get("model") == "<synthetic>":
                    continue
                usage, message_id = message.get("usage"), message.get("id")
                if not isinstance(usage, dict) or not isinstance(message_id, str) or not message_id:
                    continue
                values = [usage.get(field, 0) for field in TOKEN_FIELDS]
                if not all(type(v) is int and v >= 0 for v in values) or not sum(values):
                    continue
                try:
                    timestamp = datetime.fromisoformat(str(row.get("timestamp")).replace("Z", "+00:00"))
                    day = timestamp.astimezone().date()
                except (OverflowError, ValueError):
                    continue
                if first_day <= day <= last_day:
                    digest = hashlib.sha256(message_id.encode()).digest()
                    yield digest, sum(values), values[-1], day.isoformat()


@contextmanager
def claude_session(projects: Path, today: date, archive: Path, *, save=False):
    """Retain one year of counts through transcript cleanup. Previews never write."""
    if not projects.is_dir():
        raise ValueError("No Claude Code projects folder. Run Claude Code on this Mac first.")
    first_day = today - timedelta(days=364)
    db = sqlite3.connect(":memory:")
    try:
        if archive.is_file():
            source = sqlite3.connect(archive.as_uri() + "?mode=ro", uri=True)
            try:
                source.backup(db)
            finally:
                source.close()
        with db:
            # Even a failed installation can leave a cache. Never mix roots.
            db.execute("CREATE TABLE IF NOT EXISTS origin (folder TEXT)")
            origin = db.execute("SELECT folder FROM origin").fetchone()
            if origin is None:
                db.execute("INSERT INTO origin VALUES (?)", (str(projects),))
            elif origin[0] != str(projects):
                raise ValueError(
                    "Saved Claude counts belong to another folder. Uninstall before changing it."
                )
            db.execute("""CREATE TABLE IF NOT EXISTS usage (
                message BLOB PRIMARY KEY, tokens INTEGER, output INTEGER, day TEXT
            ) WITHOUT ROWID""")
            db.execute("DELETE FROM usage WHERE day < ?", (first_day.isoformat(),))
            db.executemany(UPSERT, observations(projects, first_day, today))
            daily = {}
            output = 0
            for day, tokens, generated in db.execute(
                "SELECT day, SUM(tokens), SUM(output) FROM usage WHERE day <= ? GROUP BY day",
                (today.isoformat(),),
            ):
                daily[date.fromisoformat(day)] = tokens
                output += generated
            if not daily:
                raise ValueError("No Claude Code usage found in the last year. Check your local sessions.")
        # Do not persist new observations until the caller has checked the exact
        # preview and the destination repository has accepted the banner.
        yield ClaudeCode(daily, output)
        if save:
            with closing(sqlite3.connect(archive)) as destination:
                db.backup(destination)
    finally:
        db.close()
