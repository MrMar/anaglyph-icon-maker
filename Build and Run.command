#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
export DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib:/usr/local/lib:/usr/lib

if [[ "$(uname -s)" != Darwin ]] || (( $(sw_vers -productVersion | cut -d. -f1) < 14 )); then
    echo "Anaglyph Icon Maker requires macOS 14 or later." >&2
    exit 1
fi
if ! xcrun --find swiftc >/dev/null 2>&1; then
    echo "Install the Apple Command Line Tools with xcode-select --install and try again." >&2
    exit 1
fi

if [[ ! -x .venv/bin/python ]]; then
    for candidate in python3 python3.13 python3.12 python3.11; do
        if "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
            "$candidate" -m venv .venv
            break
        fi
    done
fi
if ! .venv/bin/python -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
    echo "Python 3.11 or newer is required. See README.md for setup instructions." >&2
    exit 1
fi

.venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
if ! .venv/bin/python -c 'import cairosvg; from PIL import features; assert features.check("webp")'; then
    echo "Check that Cairo is installed and Pillow supports WebP. See README.md." >&2
    exit 1
fi

./scripts/build_gui.sh
if [[ "${1:-}" != "--build-only" ]]; then
    open "Anaglyph Icon Maker.app"
fi
