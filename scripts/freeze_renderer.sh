#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PYINSTALLER_CONFIG_DIR="$PWD/.build/sonoma/pyinstaller"
export DYLD_FALLBACK_LIBRARY_PATH="$PWD/.build/sonoma:/usr/lib"
export AIM_ARCH=arm64
.build/sonoma/venv/bin/python -m PyInstaller --noconfirm --clean --log-level WARN \
    --workpath .build/freeze --distpath .build/frozen scripts/renderer.spec
