#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "$(uname -m)" == arm64 ]] || { echo "This build targets Apple silicon." >&2; exit 1; }
runtime=.build/sonoma/venv/bin/python
if [[ ! -x "$runtime" ]]; then
    echo "Prepare the macOS 14 packaging environment first. See README.md." >&2
    exit 1
fi
./scripts/build_gui.sh
./scripts/build_cairo.sh
./scripts/freeze_renderer.sh
app="$("$runtime" scripts/package_mac.py)"
minimum="$(plutil -extract LSMinimumSystemVersion raw "$app/Contents/Info.plist")"
archive="$(dirname "$app")/Anaglyph-Icon-Maker-1.0-macOS-${minimum}-arm64.zip"
ditto -c -k --norsrc --keepParent "$app" "$archive"
"$runtime" scripts/test_standalone.py "$archive"

# Use a second extraction to test the app's Swift-to-renderer connection.
# The distributable ZIP keeps the original UI and signature.
temp="$(mktemp -d "$PWD/.build/Check.XXXXXX")"
ditto -x -k "$archive" "$temp"
bundle="$temp/Anaglyph Icon Maker.app"
swiftc -swift-version 5 -module-cache-path "$PWD/.build/modules" -target arm64-apple-macosx14.0 \
    desktop/Studio.swift desktop/DeckLayout.swift tests/BundleChecks.swift -o "$temp/check"
mv "$temp/check" "$bundle/Contents/MacOS/Anaglyph Icon Maker"
codesign --force --sign - "$bundle"
(cd "$temp" && env -i HOME="$temp" PATH=/usr/bin:/bin "$bundle/Contents/MacOS/Anaglyph Icon Maker")
echo "Tested archive: $archive"
