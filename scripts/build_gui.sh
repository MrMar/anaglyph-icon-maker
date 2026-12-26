#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib:/usr/local/lib:/usr/lib
app="$PWD/Anaglyph Icon Maker.app/Contents"
mkdir -p "$app/MacOS" "$app/Resources" .build/modules .build/gui
.venv/bin/python - <<'PY'
from io import BytesIO
from PIL import Image
import cairosvg
mark = Image.open(BytesIO(cairosvg.svg2png(url="desktop/Mark.svg")))
mark.save("Anaglyph Icon Maker.app/Contents/Resources/Anaglyph.icns")
PY
cp desktop/Info.plist "$app/Info.plist"
swiftc -swift-version 5 -file-prefix-map "$PWD"=. -module-cache-path "$PWD/.build/modules" \
    -target "$(uname -m)-apple-macosx14.0" -j 4 desktop/*.swift -o .build/gui/Anaglyph
mv -f .build/gui/Anaglyph "$app/MacOS/Anaglyph"
codesign --force --sign - "$PWD/Anaglyph Icon Maker.app"
codesign --verify --strict "$PWD/Anaglyph Icon Maker.app"
echo "Built $PWD/Anaglyph Icon Maker.app"
