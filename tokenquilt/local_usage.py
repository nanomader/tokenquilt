"""Read local totals without collecting prompts, replies or credentials."""

import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path


def grok_observations(root, first, last):
    # Grok records a usage.json alongside each session. totalTokens already
    # includes cache reads and reasoning. Some profiles use a daemon store.
    for pattern in (
        "agent-host/sessions/*/usage.json",
        "agent-host-daemon/sessions/*/usage.json",
        "daemon/run/*/sessions/*/usage.json",
    ):
        for path in root.glob(pattern):
            if any(p.is_symlink() for p in (path, *path.parents) if p.is_relative_to(root)):
                continue
            try:
                data = json.loads(path.read_bytes())
            except FileNotFoundError:
                continue
            except (ValueError, RecursionError):
                raise ValueError("Cannot read Grok Build usage. Retry after the session finishes.") from None
            if not isinstance(data, dict) or not isinstance(data.get("turns"), list):
                raise TypeError("Unsupported Grok Build usage format. Check your Grok Build version.")
            for turn in data["turns"]:
                if not isinstance(turn, dict) or not turn.get("endedAt"):
                    continue
                try:
                    day = datetime.fromisoformat(turn["endedAt"].replace("Z", "+00:00")).astimezone().date()
                except (AttributeError, OverflowError, ValueError):
                    continue
                if not first <= day <= last:
                    continue
                ident = turn.get("turnId")
                if not ident and data.get("sessionId") and type(turn.get("turnNumber")) is int:
                    ident = f"{data['sessionId']}:{turn['turnNumber']}"
                total, output = turn.get("totalTokens"), turn.get("outputTokens")
                if (
                    not ident
                    or not isinstance(ident, str)
                    or type(total) is not int
                    or type(output) is not int
                ):
                    continue
                if total and 0 <= output <= total < 2**63:
                    yield hashlib.sha256(ident.encode()).digest(), total, output, day.isoformat()


def fields(data):
    """Decode only protobuf integers and length delimited fields in step metadata."""
    index = 0

    def integer():
        nonlocal index
        value = 0
        for shift in range(0, 64, 7):
            if index >= len(data):
                break
            b = data[index]
            index += 1
            value |= (b & 127) << shift
            if b < 128:
                return value
        raise ValueError("Invalid protobuf integer")

    if not isinstance(data, bytes):
        raise TypeError("Expected protobuf bytes")
    result = {}
    while index < len(data):
        tag, wire = divmod(integer(), 8)
        if not tag:
            raise ValueError("Invalid protobuf tag")
        if wire == 0:
            result[tag] = integer()
        elif wire in (1, 2, 5):
            size = integer() if wire == 2 else (8 if wire == 1 else 4)
            if index + size > len(data):
                raise ValueError("Truncated protobuf field")
            if wire == 2:
                result[tag] = data[index : index + size]
            index += size
        else:
            raise ValueError("Unsupported protobuf wire type")
    return result


def agy_observations(root, first, last):
    for path in root.glob("*.db"):
        if any(Path(str(path) + suffix).is_symlink() for suffix in ("", "-wal", "-shm", "-journal")):
            continue
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
            db.execute("PRAGMA trusted_schema = OFF")
            for idx, blob in db.execute("SELECT idx, metadata FROM steps WHERE metadata IS NOT NULL"):
                try:
                    step = fields(blob)
                    if 9 not in step:
                        continue
                    day = datetime.fromtimestamp(fields(step[1])[1]).date()
                    if not first <= day <= last:
                        continue
                    usage = fields(step[9])
                    # Match agy JSON total_tokens. Thinking is part of output.
                    incoming, output = usage.get(2, 0), usage.get(3, 0)
                    if type(incoming) is not int or type(output) is not int:
                        raise ValueError
                    if output != usage.get(9, 0) + usage.get(10, 0):
                        raise ValueError
                    total = incoming + output
                    if not 0 < total < 2**63:
                        continue
                    ident = usage.get(11) or f"{path.stem}:{idx}".encode()
                    yield hashlib.sha256(ident).digest(), total, output, day.isoformat()
                except (KeyError, ValueError, TypeError, OverflowError, OSError):
                    raise ValueError("Cannot decode Antigravity CLI usage. Check your agy version.") from None
