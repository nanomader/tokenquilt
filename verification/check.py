"""Run the Lean proofs and compare the verified rule with the shipped SQL."""

import os
import sqlite3
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tokenquilt.claude_usage import UPSERT


def reading(t, o, d):
    return t, o, date(2026, 1, d).isoformat()


def main():
    proof = Path(__file__).with_name("Replay.lean")
    output = subprocess.check_output([os.environ.get("LEAN", "lean"), "--run", str(proof)], text=True)
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE usage(message BLOB PRIMARY KEY, tokens INTEGER, output INTEGER, day TEXT)")
    for i, line in enumerate(output.splitlines()):
        numbers = list(map(int, line.split()))
        a, b, expected = (reading(*numbers[k : k + 3]) for k in (0, 3, 6))
        for value in (a, b, a, b):
            db.execute(UPSERT, (str(i), *value))
        actual = db.execute("SELECT tokens, output, day FROM usage WHERE message=?", (str(i),)).fetchone()
        if actual != expected:
            raise AssertionError((a, b, expected, actual))
    count = db.execute("SELECT COUNT(*) FROM usage").fetchone()[0]
    db.close()
    if count != 2304:
        raise AssertionError(f"Expected 2304 cases, got {count}")
    print("Lean proofs passed. All 2304 SQL comparisons passed.")


if __name__ == "__main__":
    main()
