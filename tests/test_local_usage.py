"""Small synthetic records with the same fields as the two local CLIs."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, datetime
from pathlib import Path
from xml.etree import ElementTree

from tokenquilt.archive import LocalUsage, local_session
from tokenquilt.card import render
from tokenquilt.local_usage import agy_observations, fields, grok_observations


def integer(n):
    if n < 128:
        return bytes([n])
    return bytes([128 | (n & 127)]) + integer(n >> 7)


def field(tag, value):
    if isinstance(value, bytes):
        return integer(tag * 8 + 2) + integer(len(value)) + value
    return integer(tag * 8) + integer(value)


def make_agy(path, bad=False):
    stamp = field(1, int(datetime(2026, 8, 22, 12).timestamp()))
    usage = (
        field(2, 10000)
        + field(3, 600)
        + field(9, 425)
        + field(10, 175 if not bad else 176)
        + field(11, b"private-response")
    )
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE steps(idx INTEGER,metadata BLOB,step_payload TEXT)")
        for i, data in enumerate([field(1, stamp), (field(1, stamp) + field(9, usage))]):
            db.execute("INSERT INTO steps VALUES (?,?,?)", (i, data, "private text"))


class Agents(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.archive = self.root / "archive.sqlite3"
        self.today = date(2026, 8, 22)

    def test_agy_duplicate_response_and_thinking(self):
        for db in ["a.db", "b.db"]:
            make_agy(self.root / db)
        with local_session(
            self.root, self.today, self.archive, agy_observations, "Antigravity", save=True
        ) as stats:
            self.assertEqual(stats, LocalUsage({self.today: 10600}, 600))
        for value in [b"private-response", b"private text"]:
            self.assertNotIn(value, self.archive.read_bytes())

    def test_agy_rejects_bad_totals_and_corrupt_metadata(self):
        make_agy(self.root / "a.db", bad=True)
        with self.assertRaisesRegex(ValueError, "Antigravity"):
            list(agy_observations(self.root, self.today, self.today))
        for value in (b"\x00", b"\x0a\x7f", b"\x80" * 50, b"\x0f"):
            with self.assertRaises(ValueError):
                fields(value)

    def test_grok_uses_turn_timestamp_and_authoritative_total_once(self):
        turn = {
            "turnId": "private-turn",
            "totalTokens": 15800,
            "inputTokens": 15000,
            "outputTokens": 800,
            "reasoningTokens": 450,
            "cachedReadTokens": 7000,
            "endedAt": "2026-08-22T12:23:34.112233",
        }
        for store in ["agent-host", "agent-host-daemon", "daemon/run/strict"]:
            path = self.root / store / "sessions/demo/usage.json"
            path.parent.mkdir(parents=True)
            path.write_text(
                json.dumps(
                    {
                        "turns": [turn, dict(turn, totalTokens=True), dict(turn, endedAt="bad"), {}],
                        "session": {"totalTokens": 15800},
                    }
                )
            )
        with local_session(
            self.root, self.today, self.archive, grok_observations, "Grok Build", save=True
        ) as stats:
            self.assertEqual(stats, LocalUsage({self.today: 15800}, 800))
        self.assertNotIn(b"private-turn", self.archive.read_bytes())
        path.write_text("{")
        with self.assertRaisesRegex(ValueError, "Grok Build"):
            list(grok_observations(self.root, self.today, self.today))

    def test_local_combinations_keep_all_rows(self):
        usage = LocalUsage({self.today: 12345}, 1000)
        for period in (90, 365):
            for count in range(1, 4):
                providers = ["grok", "agy", "claude"][:count]
                banner = render(**dict.fromkeys(providers, usage), period=period, today=self.today)
                title = ElementTree.fromstring(banner).find("{*}title").text
                self.assertEqual(title.count("12.3K"), count * 2)
                for label in ["Grok Build", "Antigravity", "Claude Code"][:count]:
                    self.assertIn(label, title)
                self.assertNotIn("ChatGPT", banner)
