#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib:/usr/local/lib:/usr/lib
.venv/bin/python -m unittest discover -s tests -q
mkdir -p .build/modules
swiftc -swift-version 5 -module-cache-path "$PWD/.build/modules" \
    -target "$(uname -m)-apple-macosx14.0" desktop/Studio.swift desktop/DeckLayout.swift \
    tests/StudioChecks.swift -o .build/StudioChecks
.build/StudioChecks
