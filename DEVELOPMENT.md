# Build and test TokenQuilt

Python 3.9 or newer is enough for the renderer and offline tests. Run these commands from the repository root.

```sh
python3 -B -m unittest -v
python3 -B examples/generate.py
git diff --exit-code -- examples
```

The CLI tests use a temporary home and simulated Codex, GitHub and launchd commands. The examples use fictional data. Keep personal previews and local usage databases out of commits.

## Verify duplicate handling

A Claude message can appear in several files or several stages of streaming. For each message ID, keep the observation with the largest total. Resolve ties by output count, then by date. This assumes a given message ID identifies one response.

[Replay.lean](verification/Replay.lean) proves that repetition, order and grouping cannot change the chosen observation, and that replaying a batch preserves the result. The checker compares the actual SQLite statement with that rule on 2,304 pairs of observations. The proof covers the rule only. Parsing and storage are tested separately.

With Lean 4.28.0 on your path, run `python3 -B verification/check.py`. Set `LEAN` to an absolute executable path if needed. The CLI does not require Lean.

## Build the CLI

TokenQuilt uses only the Python standard library. The build script puts the package, SVG marks and licenses into one executable Python archive. Run the tests on macOS to include the LaunchAgent checks.

```sh
out=$(mktemp -d)
python3 -B tools/build.py "$out/tokenquilt"
"$out/tokenquilt" --version
TOKENQUILT_TEST_BIN="$out/tokenquilt" python3 -B -m unittest tests.test_lifecycle
```

For a local install without Homebrew, copy the executable to a permanent directory on your PATH before setup. A scheduled job invokes that same path. On Linux, use `setup LOGIN --manual --publish` and schedule `tokenquilt daily` yourself.

## Release checks

Build from a clean commit. Compare the public source archive checksum with the formula in [nanomader/tap](https://github.com/nanomader/homebrew-tap). Verify the installed command with `brew test nanomader/tap/tokenquilt` and run the lifecycle tests with `TOKENQUILT_TEST_BIN="$(command -v tokenquilt)"`. Keep signing credentials outside the repository.
