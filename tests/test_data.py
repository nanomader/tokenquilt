"""Provider and calendar regression tests. No account or network required."""

import io
import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

from examples.generate import examples
from tokenquilt import card
from tokenquilt.archive import LocalUsage, local_session, observations
from tokenquilt.codex_usage import parse_usage, read_chatgpt


def sample():
    return {
        "summary": {
            "lifetimeTokens": 1234567890,
            "peakDailyTokens": 16000001,
            "longestRunningTurnSec": 7199,
            "longestStreakDays": 10,
            "currentStreakDays": 1,
        },
        "dailyUsageBuckets": [
            {"startDate": "2024-03-04", "tokens": 16000001},
            {"startDate": "2024-02-29", "tokens": 4111111},
        ],
        "threadUsage": {"title": "Private thread"},
    }


class CalendarTests(unittest.TestCase):
    def test_leap_year_and_missing_days(self):
        activity = parse_usage(sample())
        svg = card.render(activity)
        for label in ["Mar 4, 2024", "2h 0m", "1.2B", "1 day<"]:
            self.assertIn(label, svg)
        for private in ["1234567890", "16000001", "4111111", "Private thread", "Claude"]:
            self.assertNotIn(private, svg)
        chart = card.calendar(activity, date(2024, 3, 4), 365)
        tiles = ElementTree.fromstring("<g>" + chart.grid(24, 104, 794) + "</g>")
        self.assertEqual(len(tiles), 365)
        self.assertEqual(tiles[-1].get("y"), "104")
        self.assertEqual(tiles[-1].get("fill"), card.CODEX.colors[-1])
        self.assertEqual(tiles[-2].get("fill"), "#263449")
        self.assertNotEqual(tiles[-5].get("fill"), "#263449")

    def test_every_day_fits_once_for_every_start_weekday(self):
        for weekday in range(7):
            end = date(2024, 3, 4) + timedelta(days=weekday)
            for period in (90, 365):
                chart = card.calendar(parse_usage(sample()), end, period)
                width = 234 if period == 90 else 636
                nodes = ElementTree.fromstring("<g>" + chart.grid(0, 0, width) + "</g>")
                coords = {(n.get("x"), n.get("y")) for n in nodes}
                self.assertEqual(len(coords), period)
                for tile in nodes:
                    self.assertLessEqual(float(tile.get("x")) + float(tile.get("width")), width)
                    self.assertLess(float(tile.get("y")), 7 * 18)

    def test_rolling_window_is_inclusive_and_sources_stay_separate(self):
        end = date(2024, 3, 4)
        counts = {end: 9_000_000, end - timedelta(days=89): 3_000_000, end - timedelta(days=90): 444_000_000}
        svg = card.render(parse_usage(sample()), LocalUsage(counts, 99), period=90, today=end)
        self.assertIn("Tokens in 90 days 12M", svg)
        self.assertIn("Tokens in 90 days 20.1M", svg)
        self.assertNotIn("444M", svg)
        self.assertNotIn("Lifetime", svg)

    def test_no_recent_activity_is_valid(self):
        chart = LocalUsage({date(2024, 1, 1): 3}, 1)
        svg = card.render(claude=chart, period=90, today=date(2024, 8, 1))
        self.assertIn("Active days 0", svg)
        self.assertNotIn("Codex", svg)
        self.assertEqual(svg.count('fill="#263449"'), 90)

    def test_examples_are_reproducible(self):
        for name, svg in examples():
            ElementTree.fromstring(svg)
            self.assertEqual((Path(__file__).parents[1] / "examples" / name).read_text(), svg)


class CodexTests(unittest.TestCase):
    def test_missing_data_does_not_replace_card(self):
        for invalid in [None, [], sample()["dailyUsageBuckets"] * 2]:
            with self.assertRaises(ValueError):
                parse_usage(dict(sample(), dailyUsageBuckets=invalid))
        for bad in [None, True, -1, "123"]:
            usage = sample()
            usage["summary"]["currentStreakDays"] = bad
            with self.assertRaises(ValueError):
                parse_usage(usage)

    def test_workspace_switch_cancels_read(self):
        def reply(n, workspace):
            result = {"userId": "user", "workspaceRouting": {"chatgptAccountId": workspace}}
            return json.dumps({"id": n, "result": result}) + "\n"

        with patch("tokenquilt.codex_usage.subprocess.Popen") as popen:
            server = popen.return_value.__enter__.return_value
            server.stdin = io.StringIO()
            server.stdout = io.StringIO(reply(1, "") + reply(2, "one") + reply(3, "") + reply(4, "two"))
            with self.assertRaisesRegex(ValueError, "changed"):
                read_chatgpt()


class ClaudeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.projects = self.root / "projects"
        self.projects.mkdir()
        self.log = self.projects / "first.jsonl"
        self.archive = self.root / "claude.sqlite3"
        self.today = date(2026, 8, 22)

    def line(self, ident="sensitive-id", output=9, **changes):
        row = {
            "type": "assistant",
            "timestamp": "2026-08-22T12:00:00",
            "message": {
                "id": ident,
                "content": "private text",
                "usage": {
                    "input_tokens": 1,
                    "output_tokens": output,
                    "cache_creation_input_tokens": 2,
                    "cache_read_input_tokens": 100,
                    "cache_creation": {"nested": 2},
                },
            },
        }
        row.update(changes)
        return json.dumps(row) + "\n"

    def read(self, save=False):
        with local_session(
            self.projects, self.today, self.archive, observations, "Claude Code", save=save
        ) as result:
            return result

    def test_preview_reads_subagents_once_and_does_not_persist(self):
        sub = self.projects / "session/subagents"
        sub.mkdir(parents=True)
        (sub / "sub.jsonl").write_text(self.line() + self.line("second"))
        self.log.write_text(self.line(output=2) + self.line() + '{"usage":')
        self.assertEqual(self.read(), LocalUsage({self.today: 224}, 18))
        self.assertFalse(self.archive.exists())

    def test_replay_expiration_and_private_storage(self):
        self.log.write_text(self.line())
        first = self.read(True)
        self.assertEqual(self.read(True), first)
        self.log.unlink()
        self.assertEqual(self.read(), first)
        for secret in [b"private text", b"sensitive-id"]:
            self.assertNotIn(secret, self.archive.read_bytes())
        self.today += timedelta(days=365)
        self.log.write_text(self.line("recent", timestamp="2027-08-22T12:00:00"))
        self.assertEqual(self.read(True).daily, {self.today: 112})

    def test_skips_bad_and_synthetic_messages_and_symlinks(self):
        outside = self.root / "outside"
        outside.write_text(self.line("outside"))
        self.log.symlink_to(outside)
        (self.projects / "other.jsonl").write_text(
            self.line(output=-1)
            + self.line(output=True)
            + self.line(type="user")
            + self.line(message={"model": "<synthetic>", "id": "test", "usage": {"input_tokens": 123}})
            + self.line(timestamp="invalid")
            + self.line("future", timestamp="2028-07-12T10:00:00Z")
        )
        with self.assertRaisesRegex(ValueError, "No Claude Code usage"):
            self.read()

    def test_mixing_folders_is_rejected(self):
        self.log.write_text(self.line())
        self.read(True)
        with (
            self.assertRaisesRegex(ValueError, "another folder"),
            local_session(self.root, self.today, self.archive, observations, "Claude Code"),
        ):
            self.fail("Mixed origins")
