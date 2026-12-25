# Build and test TokenQuilt

Python 3.9 or newer is enough for the renderer and offline tests. Run these commands from the repository root.

```sh
python3 -B -m unittest -v
python3 -B examples/generate.py
git diff --exit-code -- examples
```

The CLI tests use a temporary home and simulated Codex, GitHub and launchd commands. The examples use fictional data. Keep personal previews and local usage databases out of commits.

## Verify duplicate handling

Claude messages, Antigravity responses and Grok turns each have their own archive. For each ID in one archive, keep the observation with the largest total. Resolve ties by output count, then by date. This assumes a given message ID identifies one response.

[Replay.lean](verification/Replay.lean) proves that repetition, order and grouping cannot change the chosen observation, and that replaying a batch preserves the result. The checker compares the actual SQLite statement with that rule on 2,304 pairs of observations. The proof covers the rule only. Parsing and storage are tested separately.

With Lean 4.28.0 on your path, run `python3 -B verification/check.py`. Set `LEAN` to an absolute executable path if needed. The CLI does not require Lean.

## Check provider formats

Compare a completed Grok Build turn in `usage.json` with `grok usage SESSION_ID`. Use the saved total once. For Antigravity CLI, compare the sum of step input and output with `agy --output-format json` for the same conversation. The local protobuf fields are internal. See the [step metadata notes](https://github.com/volobado/antigravity-gemini-usage-widget/blob/main/docs/ARCHITECTURE.md#token-counts-are-in-antigravitys-conversation-files-not-in-the-quota-api). The reader checks that the two output parts equal the output total.

Codex reports dated totals. Replaying a date replaces its value for that account, including downward corrections. Missing dates retain their previous values. The combined current streak can end today or yesterday. A later gap resets it.

## Build the CLI

TokenQuilt uses only the Python standard library. The build script puts the package, SVG marks and licenses into one executable Python archive. Run the tests on macOS to include the LaunchAgent checks.

```sh
out=$(mktemp -d)
python3 -B tools/build.py "$out/tokenquilt"
"$out/tokenquilt" --version
TOKENQUILT_TEST_BIN="$out/tokenquilt" python3 -B -m unittest tests.test_lifecycle
```

For a local install without Homebrew, copy the executable to a permanent directory on your PATH before setup. A scheduled job invokes that same path. On Linux, use `setup LOGIN --manual --publish` and schedule `tokenquilt daily` hourly.

## Release checks

Build from a clean commit. Compare the public source archive checksum with the formula in [nanomader/tap](https://github.com/nanomader/homebrew-tap). Verify the installed command with `brew test nanomader/tap/tokenquilt` and run the lifecycle tests with `TOKENQUILT_TEST_BIN="$(command -v tokenquilt)"`. Keep signing credentials outside the repository.
