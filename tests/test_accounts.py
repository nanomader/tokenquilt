"""Aggregates use only the last observation for each account and date."""

import unittest
from datetime import date
from unittest.mock import patch

from tokenquilt.codex_usage import ChatGPT, WaitingForAccount, capture, combined


class Accounts(unittest.TestCase):
    def test_returning_account_replaces_corrected_days_and_keeps_omissions(self):
        a, b, c = [date(2026, 8, i) for i in (1, 2, 3)]
        updates = [
            ("one", ChatGPT({a: 70, c: 4}, 74, 70, 5, 1, 1)),
            ("two", ChatGPT({a: 36, b: 81}, 117, 81, 7, 2, 2)),
            ("one", ChatGPT({a: 60}, 64, 60, 5, 1, 1)),
        ]
        snapshots = {}
        with patch("tokenquilt.codex_usage.read_chatgpt", side_effect=updates + updates[-1:]):
            for _ in range(4):
                capture(snapshots)
        self.assertEqual(combined(snapshots, c), ChatGPT({a: 96, b: 81, c: 4}, 181, 96, 7, 3, 3))
        self.assertEqual(combined(snapshots, date(2026, 8, 4)).current_streak, 3)
        self.assertEqual(combined(snapshots, date(2026, 8, 5)).current_streak, 0)
        snapshots["three"] = None
        with self.assertRaises(WaitingForAccount):
            combined(snapshots, c)
