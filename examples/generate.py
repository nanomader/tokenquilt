"""Rebuild README illustrations from a fixed, fictional data set."""

import sys
from datetime import date, timedelta
from pathlib import Path
from random import Random

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tokenquilt.card import render
from tokenquilt.claude_usage import ClaudeCode
from tokenquilt.codex_usage import ChatGPT


def sample(rng, end, peak, streak):
    result = {}
    for i in range(365):
        day = end - timedelta(days=i)
        if i == streak or (i > streak and rng.random() < 0.18):
            continue
        intensity = rng.uniform(0.10, 1) ** 2 * (0.36 if day.weekday() > 4 else 1)
        if (i // 18) % 4 == 2:
            intensity *= 0.09
        result[day] = int(peak * intensity)
    return result


def examples():
    end = date(2026, 11, 24)
    rng = Random(23)
    blue = sample(rng, end, 185_000_000, 42)
    orange = sample(rng, end, 86_000_000, 8)
    chat = ChatGPT(blue, sum(blue.values()) + 850_000_000, max(blue.values()), 315, 83, 42)
    claude = ClaudeCode(orange, sum(orange.values()) // 42)
    for mode in ("both", "codex", "claude"):
        for period in (365, 90):
            yield (
                f"{mode}-{period}.svg",
                render(
                    chat if mode != "claude" else None,
                    claude if mode != "codex" else None,
                    period=period,
                    today=end,
                ),
            )


if __name__ == "__main__":
    for name, svg in examples():
        Path(__file__).with_name(name).write_text(svg)
