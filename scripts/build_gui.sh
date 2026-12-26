#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib:/usr/local/lib:/usr/lib
arch="${1:-$(uname -m)}"
destination="$PWD"
if [[ "$arch" != "$(uname -m)" ]]; then
    [[ "$arch" == x86_64 ]] || { echo "Unsupported target $arch" >&2; exit 1; }
    destination="$PWD/.build/intel"
fi
mkdir -p .build/modules "$destination"
stage="$(mktemp -d "$PWD/.build/gui.XXXXXX")"
name="Anaglyph Icon Maker.app"
app="$stage/$name/Contents"
mkdir -p "$app/MacOS" "$app/Resources"
.venv/bin/python - "$app/Resources/Anaglyph.icns" <<'PY'
from io import BytesIO
import sys
from PIL import Image
import cairosvg
mark = Image.open(BytesIO(cairosvg.svg2png(url="desktop/Mark.svg")))
mark.save(sys.argv[1])
PY
cp desktop/Info.plist "$app/Info.plist"
swiftc -swift-version 5 -file-prefix-map "$PWD"=. -module-cache-path "$PWD/.build/modules" \
    -target "${arch}-apple-macosx14.0" -j 4 desktop/*.swift -o "$app/MacOS/Anaglyph Icon Maker"
codesign --force --sign - "$stage/$name"
codesign --verify --strict "$stage/$name"
if [[ -e "$destination/$name" ]]; then
    mv "$destination/$name" "$stage/previous.app"
fi
mv "$stage/$name" "$destination/$name"
echo "Built $destination/$name"
