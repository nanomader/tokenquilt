"""Offline checks. No login, network, or actual launch agents required."""

import base64
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import card
import tokenquilt as tq


def sample():
    return {
        "summary": {
            "lifetimeTokens": 1234567890, "peakDailyTokens": 16000001,
            "longestRunningTurnSec": 7199, "longestStreakDays": 10, "currentStreakDays": 1,
        },
        "dailyUsageBuckets": [
            {"startDate": "2024-03-04", "tokens": 16000001},
            {"startDate": "2024-02-29", "tokens": 4111111},
        ],
        "threadUsage": {"title": "Private thread"},
    }


class Calendar(unittest.TestCase):
    def test_leap_year_and_missing_days(self):
        svg = card.render(sample())
        self.assertIn("Mar 4, 2024", svg)
        self.assertIn("2h 0m", svg)
        self.assertIn("1.2B", svg)
        self.assertIn("1 day<", svg)
        for private in ["1234567890", "16000001", "4111111", "Private thread"]:
            self.assertNotIn(private, svg)
        tiles = ET.fromstring(svg).findall("{*}use")
        self.assertEqual(len(tiles), 365)
        self.assertEqual(tiles[-1].get("y"), "104")
        self.assertEqual(tiles[-1].get("fill"), card.COLORS[-1])
        self.assertEqual(tiles[-2].get("fill"), card.COLORS[0])
        self.assertNotEqual(tiles[-5].get("fill"), card.COLORS[0])

    def test_missing_data_does_not_replace_card(self):
        for invalid in [None, [], sample()["dailyUsageBuckets"] * 2]:
            with self.assertRaises(ValueError):
                card.render(dict(sample(), dailyUsageBuckets=invalid))
        usage = sample()
        usage["summary"]["currentStreakDays"] = None
        with self.assertRaises(ValueError):
            card.render(usage)

    def test_workspace_switch_cancels_read(self):
        def reply(n, workspace):
            result = {"userId": "user", "workspaceRouting": {"chatgptAccountId": workspace}}
            return json.dumps({"id": n, "result": result}) + "\n"

        with patch("tokenquilt.subprocess.Popen") as popen:
            server = popen.return_value.__enter__.return_value
            server.stdin = io.StringIO()
            server.stdout = io.StringIO(reply(1, "") + reply(2, "one") + reply(3, "") + reply(4, "two"))
            with self.assertRaisesRegex(ValueError, "changed"):
                tq.activity()


@patch("tokenquilt.github")
class Publishing(unittest.TestCase):
    user = {"login": "dev", "id": 123}
    repo = {"full_name": "dev/dev", "private": False, "default_branch": "master"}

    def test_wrong_github_login(self, api):
        api.return_value = self.user
        with self.assertRaisesRegex(ValueError, "GitHub account"):
            tq.publish("different", "test")
        api.assert_called_once_with("user")

    def test_do_not_overwrite_unrelated_or_unchanged_files(self, api):
        svg = card.render(sample())
        for data in ["unrelated", svg]:
            old = {"type": "file", "content": base64.b64encode(data.encode())}
            api.reset_mock()
            api.side_effect = [self.user, self.repo, old]
            if data == svg:
                tq.publish("dev", svg)
            else:
                with self.assertRaisesRegex(ValueError, "Another"):
                    tq.publish("dev", svg)
            self.assertEqual(api.call_count, 3)

    def test_create_and_update_only_card(self, api):
        for old in [None, {"type": "file", "content": base64.b64encode(card.MARKER.encode()), "sha": "abc"}]:
            api.side_effect = [self.user, self.repo, old, {}]
            svg = card.render(sample())
            tq.publish("dev", svg)
            path, body = api.call_args.args
            self.assertEqual(path, "repos/dev/dev/contents/tokenquilt.svg")
            self.assertEqual(base64.b64decode(body["content"]).decode(), svg)
            self.assertEqual(body.get("sha"), "abc" if old else None)


class Schedule(unittest.TestCase):
    @patch("tokenquilt.activity", return_value=("id", "svg"))
    @patch("tokenquilt.publish", side_effect=[ValueError("offline"), "ok"])
    def test_retry_after_failure_then_stop_until_tomorrow(self, publish, activity):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.multiple(tq, CONFIG=root/"config", LAST=root/"last", LOG=root/"log"):
                tq.CONFIG.write_text('{"owner":"dev","account":"id"}')
                with self.assertRaisesRegex(ValueError, "offline"):
                    tq.sync(daily=True)
                self.assertFalse(tq.LAST.exists())
                with patch("sys.stdout", io.StringIO()):
                    tq.sync(daily=True)
                    tq.sync(daily=True)
                self.assertEqual(activity.call_count, 2)
                self.assertEqual(publish.call_count, 2)


if __name__ == "__main__":
    unittest.main()
