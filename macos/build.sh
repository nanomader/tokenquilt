#!/bin/bash
# Build the app from a clean source tree. No signing material belongs in the tree.
set -euo pipefail
cd "$(dirname "$0")/.."
dest=${1:?pass an empty output directory}
mkdir -p "$dest"
dest=$(cd "$dest" && pwd)
if [[ -n $(ls -A "$dest") ]]; then echo "Use an empty output directory." >&2; exit 1; fi
bundle="$dest/TokenQuilt.app/Contents"
version=$(python3 -B tokenquilt.py --version)
mkdir -p "$bundle"/{MacOS,Resources/icons} "$dest/Icon.iconset"
cp tokenquilt.py github_profile.py card.py codex_usage.py claude_usage.py version.py LICENSE "$bundle/Resources/"
cp icons/{codex.svg,claude.svg,LICENSE} "$bundle/Resources/icons/"
xcrun swift macos/Icon.swift "$dest/Icon.iconset"
iconutil -c icns "$dest/Icon.iconset" -o "$bundle/Resources/TokenQuilt.icns"
cat > "$bundle/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>TokenQuilt</string>
<key>CFBundleExecutable</key><string>TokenQuilt</string>
<key>CFBundleIdentifier</key><string>io.github.nanomader.tokenquilt.app</string>
<key>CFBundleIconFile</key><string>TokenQuilt</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>$version</string>
<key>CFBundleVersion</key><string>$version</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
for arch in arm64 x86_64; do
    xcrun swiftc -O -target "$arch-apple-macos13.0" macos/main.swift macos/TokenQuilt.swift -o "$dest/$arch"
done
lipo -create "$dest"/{arm64,x86_64} -output "$bundle/MacOS/TokenQuilt"
plutil -lint "$bundle/Info.plist"
"$bundle/MacOS/TokenQuilt" --version
