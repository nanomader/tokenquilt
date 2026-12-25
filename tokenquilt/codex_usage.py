"""Use the local Codex app server to read the ChatGPT workspace totals."""

import hashlib
import json
import subprocess
import threading
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from tokenquilt import VERSION


@dataclass(frozen=True)
class ChatGPT:
    daily: dict[date, int]
    lifetime: int
    peak: int
    longest_task_minutes: int
    longest_streak: int
    current_streak: int


def count(value):
    if type(value) is not int or value < 0:
        raise ValueError("Incomplete ChatGPT usage. Try again later.")
    return value


def parse_usage(response):
    if not isinstance(response, dict) or not isinstance(response.get("summary"), dict):
        raise TypeError("Invalid ChatGPT usage. Update Codex CLI and try again.")
    summary = response["summary"]
    daily = {}
    for bucket in response.get("dailyUsageBuckets") or []:
        day = date.fromisoformat(bucket["startDate"])
        if day in daily:
            raise ValueError("Duplicate activity date. Try again later.")
        daily[day] = count(bucket["tokens"])
    stats = ChatGPT(
        daily=daily,
        lifetime=count(summary.get("lifetimeTokens")),
        peak=count(summary.get("peakDailyTokens")),
        longest_task_minutes=(count(summary.get("longestRunningTurnSec")) + 30) // 60,
        longest_streak=count(summary.get("longestStreakDays")),
        current_streak=count(summary.get("currentStreakDays")),
    )
    if not any(daily.values()) or not stats.lifetime or not stats.peak:
        raise ValueError("No activity available. Check your Codex workspace.")
    return stats


def identity(response):
    user = response.get("userId") if isinstance(response, dict) else None
    routing = response.get("workspaceRouting") if user else None
    workspace = routing.get("chatgptAccountId") if isinstance(routing, dict) else None
    if not user or not workspace:
        raise ValueError("Update Codex CLI and sign in with ChatGPT using codex login.")
    return hashlib.sha256(f"{user}\n{workspace}".encode()).hexdigest()


def request(server, method, request_id=None, params=None):
    message = {"method": method}
    if request_id is not None:
        message["id"] = request_id
    if params is not None:
        message["params"] = params
    print(json.dumps(message), file=server.stdin, flush=True)
    if request_id is None:
        return
    for line in server.stdout:
        response = json.loads(line)
        if isinstance(response, dict) and response.get("id") == request_id:
            if "result" in response:
                return response["result"]
            break
    raise ValueError(f"Codex could not complete {method}. Check codex login status and your connection.")


def read_chatgpt(approved=None):
    with subprocess.Popen(
        ["codex", "app-server", "--stdio"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        cwd=Path.home(),
    ) as server:
        timer = threading.Timer(45, server.kill)
        timer.start()
        try:
            request(server, "initialize", 1, {"clientInfo": {"name": "tokenquilt", "version": VERSION}})
            request(server, "initialized")
            account = identity(request(server, "account/read", 2, {}))
            if approved is not None and account not in approved:
                raise ValueError(
                    "Codex account or workspace changed. Switch back or approve with tokenquilt account add."
                )
            usage = request(server, "account/usage/read", 3)
            if account != identity(request(server, "account/read", 4, {})):
                raise ValueError("Codex account changed while reading usage. Try again.")
            return account, parse_usage(usage)
        finally:
            timer.cancel()
            server.stdin.close()
            try:
                server.wait(timeout=3)
            except subprocess.TimeoutExpired:
                server.kill()


def capture(accounts, *, enroll=False):
    """Replace observed days for one identity. Missing dates are not corrections."""
    key, stats = read_chatgpt(None if enroll else accounts)
    previous = accounts.get(key) or {}
    daily = dict(previous.get("daily", {}))
    daily.update({day.isoformat(): n for day, n in stats.daily.items()})
    accounts[key] = {
        "daily": daily,
        "lifetime": stats.lifetime,
        "minutes": stats.longest_task_minutes,
        "seen": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    return stats


class WaitingForAccount(ValueError):
    """An approved account does not yet have a snapshot."""


def combined(accounts, today):
    """Compute peaks and streaks across known dates, including overlapping days."""
    daily = {}
    lifetime = minutes = 0
    for snapshot in accounts.values():
        if not snapshot:
            raise WaitingForAccount(
                "Waiting for each approved Codex account to be read once. Sign in to it and retry."
            )
        lifetime += count(snapshot["lifetime"])
        minutes = max(minutes, count(snapshot["minutes"]))
        for key, n in snapshot["daily"].items():
            day = date.fromisoformat(key)
            daily[day] = daily.get(day, 0) + count(n)
    previous = None
    longest = streak = 0
    for day in sorted(d for d, n in daily.items() if n and d <= today):
        streak = streak + 1 if previous == day - timedelta(days=1) else 1
        longest = max(longest, streak)
        previous = day
    if not previous or previous < today - timedelta(days=1):
        streak = 0
    return ChatGPT(daily, lifetime, max(daily.values()), minutes, longest, streak)
