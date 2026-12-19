"""Use the local Codex app server to read the ChatGPT workspace totals."""

import hashlib
import json
import subprocess
import threading
from dataclasses import dataclass
from datetime import date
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


def read_chatgpt(expected=None):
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
            if expected and account != expected:
                raise ValueError("Codex account or workspace changed. Switch back before syncing.")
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
