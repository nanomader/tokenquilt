"""Run the actual updater in a temporary home. All external commands are fakes."""

import fcntl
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
from tools.build import build

INSTALLED = os.getenv("TOKENQUILT_TEST_BIN")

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


mac_only = unittest.skipUnless(sys.platform == "darwin", "Mac updater")


class Lifecycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.package = Path(temp.name) / "tokenquilt"
        if INSTALLED:
            cls.package = Path(INSTALLED).absolute()
        else:
            build(cls.package, f"{sys.executable} -I")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = self.home = Path(tmp.name)
        self.app = home / (
            "Library/Application Support/TokenQuilt"
            if sys.platform == "darwin"
            else ".local/share/tokenquilt"
        )
        self.card = home / "published"
        self.settings = self.app / "account.json"
        self.bin = home / "bin"
        self.bin.mkdir()
        (self.bin / "python3").symlink_to(sys.executable)
        self.command = self.bin / "tokenquilt"
        self.command.symlink_to(self.package)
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

    def invoke(self, *args, error=None, daily=False, code=None):
        env = {"HOME": str(self.home), "PATH": str(self.bin)}
        if daily:
            plist = Path((self.home / "loaded").read_text())
            config = plistlib.loads(plist.read_bytes())
            self.assertEqual(config["StartCalendarInterval"], {"Minute": 10})
            self.assertTrue(config["RunAtLoad"])
            self.assertTrue(config["EnvironmentVariables"]["PATH"].startswith(str(self.bin) + ":"))
            command = config["ProgramArguments"]
            self.assertEqual(command, [str(self.command), "daily"])
        else:
            env["CLAUDE_CONFIG_DIR"] = str(self.home / "custom")
            command = [str(self.command), *args]
        result = subprocess.run(
            command, env=env, cwd=self.home, text=True, capture_output=True, check=False, timeout=15
        )
        if code is not None:
            self.assertEqual(result.returncode, code, result.stderr)
            self.assertEqual(result.stderr, "")
        elif error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    @mac_only
    def test_preview_and_switch_sources(self):
        args = ["--source", "both", "--days", "90"]
        preview = self.invoke("preview", *args)
        self.assertFalse(self.app.exists())
        self.assertFalse(self.card.exists())
        digest = hashlib.sha256(preview.encode()).hexdigest()
        self.invoke("setup", "dev", "--publish", *args, "--expected-preview", "stale", error="Preview again")
        self.assertFalse(self.card.exists())
        self.assertFalse(self.settings.exists())
        self.invoke("setup", "dev", "--publish", *args, "--expected-preview", digest)
        self.assertEqual(self.card.read_text(), preview)
        self.assertIn("Claude Code", preview)
        self.assertIn("Codex + Work", preview)
        self.assertIn("Last 90 days", preview)
        self.assertNotIn("secret", preview)
        self.assertNotIn("private text", preview)
        self.invoke("setup", "other", "--publish", error="different GitHub login")
        self.logs.unlink()
        (self.app / "last-success").unlink()
        self.invoke(daily=True)
        self.assertEqual((self.home / "commits").read_text(), "x")
        self.logs.parent.rmdir()
        self.invoke("setup", "dev", "--publish", "--source", "codex", "--days", "365")
        self.assertNotIn("Claude", self.card.read_text())
        self.assertIn("Last 12 months", self.card.read_text())
        self.assertEqual((self.home / "commits").read_text(), "xx")

    @mac_only
    def test_claude_without_codex_and_uninstall(self):
        (self.bin / "codex").unlink()
        self.invoke("setup", "dev", "--publish", "--source", "claude")
        self.assertNotIn("Codex", self.card.read_text())
        existing = self.app / "unrelated"
        existing.touch()
        self.invoke("uninstall")
        self.assertTrue(self.card.exists())
        self.assertEqual(list(self.app.iterdir()), [existing])
        self.assertFalse((self.home / "loaded").exists())

    @mac_only
    def test_legacy_config_retries_until_success_then_skips(self):
        self.logs.unlink()
        self.logs.parent.rmdir()
        self.invoke("setup", "dev", "--publish", "--source", "codex", "--days", "365")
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
        self.assertEqual(self.invoke(daily=True), "Already refreshed today.\n")
        self.assertEqual((self.home / "commits").read_text(), "x")

    @mac_only
    def test_schedule_failure_reports_publication(self):
        (self.home / "denied").touch()
        self.invoke("setup", "dev", "--publish", error="The banner is public. Local setup failed")
        self.assertTrue(self.card.exists())
        self.assertFalse((self.home / "loaded").exists())

    @mac_only
    def test_json_plan_is_read_only_and_digest_controls_publication(self):
        plan = json.loads(self.invoke("--json", "setup", "dev", "--source", "both", code=0))
        self.assertTrue(plan["ok"] and plan["dry_run"])
        self.assertEqual(plan["change"], "create")
        self.assertFalse(self.app.exists())
        self.assertFalse(self.card.exists())
        target = self.home / "preview.svg"
        preview = json.loads(self.invoke("preview", "--json", "--source", "both", "-o", str(target), code=0))
        self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), plan["sha256"])
        self.assertEqual(plan["sha256"], preview["sha256"])
        self.assertFalse((self.home / "loaded").exists())
        self.logs.write_text(self.logs.read_text().replace("55", "77"))
        stale = json.loads(
            self.invoke(
                "setup",
                "dev",
                "--publish",
                "--source",
                "both",
                "--expected-preview",
                plan["sha256"],
                "--json",
                code=1,
            )
        )
        self.assertFalse(stale["ok"])
        self.assertFalse(self.card.exists())
        self.assertFalse((self.app / "claude.sqlite3").exists())

    @mac_only
    def test_status_daily_dry_run_and_upgrade(self):
        self.invoke("setup", "dev", "--publish", "--source", "claude", "--days", "90")
        status = json.loads(self.invoke("status", "--json", code=0))
        self.assertTrue(status["scheduled"])
        self.assertFalse(status["due"])
        self.assertEqual(status["runner"], str(self.command))
        self.assertEqual(status["days"], 90)
        self.assertNotIn("projects", status)
        self.assertNotIn("account", status)
        self.assertNotIn("custom", str(status))
        self.assertFalse((self.app / "tokenquilt.py").exists())
        self.assertEqual(json.loads(self.invoke("preview", "--json"))["source"], "claude")
        self.logs.write_text(self.logs.read_text().replace("55", "77"))
        before = self.card.read_bytes()
        last = self.app / "last-success"
        last.write_text("yesterday")
        report = json.loads(self.invoke("sync", "--dry-run", "--json", code=0))
        self.assertEqual(report["change"], "update")
        self.assertEqual(self.card.read_bytes(), before)
        self.assertEqual(last.read_text(), "yesterday")
        # Simulate Homebrew moving the symlink to a new version.
        self.command.unlink()
        self.command.write_text('#!/bin/sh\necho upgraded "$@"\n')
        self.command.chmod(0o755)
        self.assertEqual(self.invoke(daily=True), "upgraded daily\n")

    @mac_only
    def test_legacy_migration_replaces_only_the_agent(self):
        self.app.mkdir(parents=True)
        old = {"owner": "dev", "account": hashlib.sha256(b"dev\nteam").hexdigest()}
        self.settings.write_text(json.dumps(old))
        plist = self.home / "Library/LaunchAgents/io.github.nanomader.tokenquilt.plist"
        plist.parent.mkdir()
        plist.write_bytes(plistlib.dumps({"ProgramArguments": ["python3", "legacy.py", "daily"]}))
        (self.home / "loaded").write_text(str(plist))
        self.assertEqual(json.loads(self.invoke("status", "--json"))["runner"], "legacy")
        self.invoke("setup", "dev", "--publish")
        self.assertEqual(json.loads(self.settings.read_text()), dict(old, source="codex", days=365))
        self.assertEqual(self.invoke(daily=True), "Already refreshed today.\n")
        self.assertEqual(len(list(plist.parent.iterdir())), 1)
        self.assertFalse((self.app / "claude.sqlite3").exists())

    @mac_only
    def test_manual_schedule_and_locked_updates(self):
        self.invoke("setup", "dev", "--publish")
        self.invoke("setup", "dev", "--manual", "--publish")
        self.assertFalse((self.home / "loaded").exists())
        self.assertFalse(json.loads(self.invoke("status", "--json"))["scheduled"])
        fd = os.open(self.app, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            self.invoke("sync", error="Another TokenQuilt update")
        finally:
            os.close(fd)
        self.assertEqual(json.loads(self.invoke("sync", "--json"))["change"], "unchanged")
        self.assertEqual((self.home / "commits").read_text(), "x")

    def test_json_contract_no_prompt_or_raw_data(self):
        version = json.loads(self.invoke("--version", "--json", code=0))
        self.assertTrue(version["ok"])
        for args in [("setup", "dev", "--pub"), ("preview", "--days", "45"), ("unknown",)]:
            reply = json.loads(self.invoke(*args, "--json", code=2))
            self.assertFalse(reply["ok"])
            self.assertEqual(reply["error"]["code"], "usage")
        self.assertFalse(self.card.exists())
        (self.bin / "gh").unlink()
        (self.bin / "codex").unlink()
        self.assertFalse(json.loads(self.invoke("--json", "status", code=0))["configured"])
        response = self.invoke("preview", "--source", "claude", "--json", code=0)
        self.assertNotIn("secret", response)
        self.assertNotIn("private text", response)
        self.assertNotIn("<svg", response)
        problem = json.loads(self.invoke("preview", "--json", code=1))
        self.assertEqual(problem["error"]["code"], "runtime")
        self.assertIn("codex", problem["error"]["message"])

    def test_output_will_not_overwrite_foreign_files(self):
        dest = self.home / "existing.svg"
        dest.write_text("unrelated")
        link = self.home / "link.svg"
        link.symlink_to(dest)
        for path in [dest, link, self.home / "readme.md"]:
            self.invoke("preview", "-o", str(path), error="Choose a new .svg")
        self.assertEqual(dest.read_text(), "unrelated")
        self.assertFalse(self.app.exists())

    def test_manual_end_to_end_and_failed_github_write(self):
        plan = json.loads(self.invoke("setup", "dev", "--manual", "--source", "claude", "--json", code=0))
        self.assertFalse(plan["daily"])
        self.assertFalse(self.app.exists())
        offline = self.home / "offline"
        offline.touch()
        self.invoke("setup", "dev", "--manual", "--source", "claude", "--publish", error="HTTP 503")
        self.assertFalse(self.settings.exists())
        self.assertFalse((self.app / "claude.sqlite3").exists())
        offline.unlink()
        self.invoke("setup", "dev", "--manual", "--source", "claude", "--publish")
        self.assertEqual(hashlib.sha256(self.card.read_bytes()).hexdigest(), plan["sha256"])
        self.assertEqual(json.loads(self.invoke("sync", "--dry-run", "--json"))["change"], "unchanged")
        self.assertFalse((self.home / "loaded").exists())
        self.invoke("uninstall")
        self.assertFalse(self.app.exists())
        self.assertTrue(self.card.exists())

    def test_setup_fails_closed_when_workspace_changes(self):
        self.invoke("setup", "dev", "--manual", "--publish")
        config = json.loads(self.settings.read_text())
        config["account"] = "different"
        self.settings.write_text(json.dumps(config))
        result = json.loads(self.invoke("sync", "--json", code=1))
        self.assertIn("workspace changed", result["error"]["message"])
        self.assertEqual((self.home / "commits").read_text(), "x")
