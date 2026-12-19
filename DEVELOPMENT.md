# Build and test TokenQuilt

Python 3.9 or newer is enough for the renderer and offline tests. Run these commands from the repository root.

```sh
python3 -B -m unittest -v
python3 -B examples/generate.py
git diff --exit-code -- examples
```

The Mac tests use a temporary home and simulated Codex, GitHub and launchd commands. The examples use fictional data. Keep personal previews and local usage databases out of commits.

## Verify duplicate handling

A Claude message can appear in several files or several stages of streaming. For each message ID, keep the observation with the largest total. Resolve ties by output count, then by date. This assumes a given message ID identifies one response.

[Replay.lean](verification/Replay.lean) proves that repetition, order and grouping cannot change the chosen observation, and that replaying a batch preserves the result. The checker compares the actual SQLite statement with that rule on 2,304 pairs of observations. The proof covers the rule only. Parsing and storage are tested separately.

With Lean 4.28.0 on your path, run `python3 -B verification/check.py`. Set `LEAN` to an absolute executable path if needed. The app does not require Lean.

## Build the Mac app

Use Xcode on macOS. The build script creates an unsigned universal app in an empty directory.

```sh
out=$(mktemp -d)
macos/build.sh "$out"
"$out/TokenQuilt.app/Contents/MacOS/TokenQuilt" --version
TOKENQUILT_TEST_ROOT="$out/TokenQuilt.app/Contents/Resources" python3 -B -m unittest tests.test_lifecycle
```

For a public release, build from the tagged source, sign with Developer ID and the hardened runtime, then [notarize with Apple](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution). Staple and validate both the app and the disk image. Mount the final image, check Gatekeeper and run the lifecycle tests against its resources. Compute the checksum after stapling.
