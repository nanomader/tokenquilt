import base64
import unittest
from unittest.mock import patch

from tests.test_data import sample
from tokenquilt import card
from tokenquilt.codex_usage import parse_usage
from tokenquilt.github_profile import publish


@patch("tokenquilt.github_profile.github")
class Publishing(unittest.TestCase):
    def setUp(self):
        self.user = {"login": "dev", "id": 123}
        self.repo = {"full_name": "dev/dev", "private": False, "default_branch": "master"}

    def test_wrong_github_login(self, api):
        api.return_value = self.user
        with self.assertRaisesRegex(ValueError, "GitHub account"):
            publish("different", "test")
        api.assert_called_once_with("user")

    def test_do_not_overwrite_unrelated_or_unchanged_files(self, api):
        svg = card.render(parse_usage(sample()))
        for data in ["unrelated", svg]:
            old = {"type": "file", "content": base64.b64encode(data.encode())}
            api.reset_mock()
            api.side_effect = [self.user, self.repo, old]
            if data == svg:
                publish("dev", svg)
            else:
                with self.assertRaisesRegex(ValueError, "Another"):
                    publish("dev", svg)
            self.assertEqual(api.call_count, 3)

    def test_directory_or_link_is_never_replaced(self, api):
        for old in [[], {"type": "symlink"}, {"type": "file", "content": "", "symlink_target": "other"}]:
            api.reset_mock()
            api.side_effect = [self.user, self.repo, old]
            with self.assertRaisesRegex(ValueError, "Another"):
                publish("dev", "test")
            self.assertEqual(api.call_count, 3)

    def test_create_and_update_only_card(self, api):
        for old in [None, {"type": "file", "content": base64.b64encode(card.MARKER.encode()), "sha": "abc"}]:
            api.side_effect = [self.user, self.repo, old, {}]
            svg = card.render(parse_usage(sample()))
            publish("dev", svg)
            path, body = api.call_args.args
            self.assertEqual(path, "repos/dev/dev/contents/tokenquilt.svg")
            self.assertEqual(base64.b64decode(body["content"]).decode(), svg)
            self.assertEqual(body.get("sha"), "abc" if old else None)

    def test_private_or_renamed_repo(self, api):
        for repo in [dict(self.repo, private=True), dict(self.repo, full_name="dev/renamed")]:
            api.side_effect = [self.user, repo]
            with self.assertRaisesRegex(ValueError, "public GitHub profile"):
                publish("dev", "test")
