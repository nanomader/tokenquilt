"""Run the actual updater in a temporary home. All external commands are fakes."""

import hashlib
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

from tests.test_data import sample

ROOT = Path(os.environ.get("TOKENQUILT_TEST_ROOT", Path(__file__).resolve().parents[1]))

# These scripts see only the temporary home. A missing command fails closed.
CODEX = """
for line in sys.stdin:
    call = json.loads(line)
    if 'id' not in call:
        continue
    result = {}
    if call['method'] == 'account/read':
        result = {'userId':'dev', 'workspaceRouting':{'chatgptAccountId':'team'}}
    if call['method'] == 'account/usage/read':
        result = json.loads((home / 'usage').read_text())
    print(json.dumps({'id':call['id'], 'result':result}), flush=True)
"""
GH = """
path = sys.argv[4]
card = home / 'published'
if (home / 'offline').exists():
    sys.exit('HTTP 503')
if path == 'user':
    print('{"login":"dev","id":123}')
elif path == 'repos/dev/dev':
    print('{"full_name":"dev/dev","private":false,"default_branch":"main"}')
elif path == 'repos/dev/dev/contents/tokenquilt.svg':
    if 'PUT' in sys.argv:
        body = json.load(sys.stdin)
        assert body.get('sha') == ('old' if card.exists() else None)
        card.write_bytes(base64.b64decode(body['content']))
        with (home / 'commits').open('a') as f:
            f.write('x')
        print('{}')
    elif card.exists():
        print(json.dumps({'type':'file','sha':'old','content':base64.b64encode(card.read_bytes()).decode()}))
    else:
        sys.exit('HTTP 404')
else:
    sys.exit('unexpected API call')
"""
LAUNCHCTL = """
loaded = home / 'loaded'
if sys.argv[1] == 'print':
    sys.exit(0 if loaded.exists() else 1)
elif sys.argv[1] == 'bootout':
    loaded.unlink()
elif sys.argv[1] == 'bootstrap':
    if (home / 'denied').exists():
        sys.exit(1)
    loaded.write_text(sys.argv[3])
else:
    sys.exit(2)
"""


@unittest.skipUnless(sys.platform == "darwin", "Mac updater")
class Lifecycle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = self.home = Path(tmp.name)
        self.app = home / "Library/Application Support/TokenQuilt"
        self.card = home / "published"
        self.settings = self.app / "account.json"
        self.bin = home / "bin"
        self.bin.mkdir()
        (self.bin / "python3").symlink_to(sys.executable)
        for name, script in [("codex", CODEX), ("gh", GH), ("launchctl", LAUNCHCTL)]:
            file = self.bin / name
            file.write_text(
                f"#!{sys.executable}\nimport sys, base64, json, pathlib\nhome = pathlib.Path.home()\n"
                + script
            )
            file.chmod(0o700)
        usage = sample()
        usage["dailyUsageBuckets"][0]["startDate"] = date.today().isoformat()
        (home / "usage").write_text(json.dumps(usage))
        self.logs = home / "custom/projects/a.jsonl"
        self.logs.parent.mkdir(parents=True)
        self.logs.write_text(
            json.dumps(
                {
                    "type": "assistant",
                    "timestamp": date.today().isoformat() + "T12:00:00",
                    "message": {"id": "secret", "usage": {"input_tokens": 55}, "content": "private text"},
                }
            )
        )

    def invoke(self, *args, error=None, daily=False):
        env = {"HOME": str(self.home), "PATH": str(self.bin)}
        if daily:
            plist = Path((self.home / "loaded").read_text())
            config = plistlib.loads(plist.read_bytes())
            self.assertEqual(config["StartCalendarInterval"], {"Minute": 10})
            self.assertTrue(config["RunAtLoad"])
            self.assertTrue(config["EnvironmentVariables"]["PATH"].startswith(str(self.bin) + ":"))
            command = config["ProgramArguments"]
            self.assertEqual(command[-2:], [str(self.app / "tokenquilt.py"), "daily"])
        else:
            env["CLAUDE_CONFIG_DIR"] = str(self.home / "custom")
            command = [sys.executable, "-B", str(ROOT / "tokenquilt.py"), *args]
        result = subprocess.run(
            command, env=env, cwd=self.home, text=True, capture_output=True, check=False, timeout=15
        )
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_preview_and_switch_sources(self):
        args = ["--source", "both", "--days", "90"]
        preview = self.invoke("preview", *args)
        self.assertFalse(self.app.exists())
        self.assertFalse(self.card.exists())
        digest = hashlib.sha256(preview.encode()).hexdigest()
        self.invoke("install", "dev", *args, "--expected-preview", "stale", error="Preview again")
        self.assertFalse(self.card.exists())
        self.assertFalse(self.settings.exists())
        self.invoke("install", "dev", *args, "--expected-preview", digest)
        self.assertEqual(self.card.read_text(), preview)
        self.assertIn("Claude Code", preview)
        self.assertIn("Codex + Work", preview)
        self.assertIn("Last 90 days", preview)
        self.assertNotIn("secret", preview)
        self.assertNotIn("private text", preview)
        self.invoke("install", "other", error="different GitHub login")
        self.logs.unlink()
        (self.app / "last-success").unlink()
        self.invoke(daily=True)
        self.assertEqual((self.home / "commits").read_text(), "x")
        self.logs.parent.rmdir()
        self.invoke("install", "dev")
        self.assertNotIn("Claude", self.card.read_text())
        self.assertIn("Last 12 months", self.card.read_text())
        self.assertEqual((self.home / "commits").read_text(), "xx")

    def test_claude_without_codex_and_uninstall(self):
        (self.bin / "codex").unlink()
        self.invoke("install", "dev", "--source", "claude")
        self.assertNotIn("Codex", self.card.read_text())
        existing = self.app / "unrelated"
        existing.touch()
        self.invoke("uninstall")
        self.assertTrue(self.card.exists())
        self.assertEqual(list(self.app.iterdir()), [existing])
        self.assertFalse((self.home / "loaded").exists())

    def test_legacy_config_retries_until_success_then_skips(self):
        self.logs.unlink()
        self.logs.parent.rmdir()
        self.invoke("install", "dev")
        old = json.loads(self.settings.read_text())
        self.settings.write_text(json.dumps({"owner": "dev", "account": old["account"]}))
        self.assertFalse((self.app / "claude.sqlite3").exists())
        last = self.app / "last-success"
        last.write_text("yesterday")
        offline = self.home / "offline"
        offline.touch()
        self.invoke(daily=True, error="HTTP 503")
        self.assertEqual(last.read_text(), "yesterday")
        offline.unlink()
        self.assertIn("already current", self.invoke(daily=True))
        self.assertNotEqual(last.read_text(), "yesterday")
        offline.touch()
        self.assertEqual(self.invoke(daily=True), "")
        self.assertEqual((self.home / "commits").read_text(), "x")

    def test_schedule_failure_reports_publication(self):
        (self.home / "denied").touch()
        self.invoke("install", "dev", error="Daily updates could not start")
        self.assertTrue(self.card.exists())
        self.assertFalse((self.home / "loaded").exists())
