#!/bin/bash
# Cross-build an Intel archive on Apple silicon without running Intel code.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "$(uname -m)" == arm64 ]] || { echo "Run the cross-build on Apple silicon." >&2; exit 1; }
runtime=.build/sonoma/venv/bin/python
intel="$PWD/.build/intel"
mkdir -p "$intel"
"$runtime" -c 'import sys; assert sys.version_info[:3] == (3, 14, 7), "Use CPython 3.14.7"'
if [[ ! -f "$intel/python/cpython-3.14.7-macos-x86_64-none/lib/libpython3.14.dylib" ]]; then
    uv python install --no-config --no-bin --install-dir "$intel/python" cpython-3.14.7-macos-x86_64-none
fi
# Native wheels must match the pure Python modules used in the analysis.
pins=()
for package in Pillow cffi; do
    version="$("$runtime" -c 'import sys, importlib.metadata as m; print(m.version(sys.argv[1]))' "$package")"
    pins+=("$package==$version")
done
if ! "$runtime" - "$intel/packages" "${pins[@]}" <<'PY'
from importlib.metadata import distributions
import sys
installed = {f"{d.name}=={d.version}".lower() for d in distributions(path=[sys.argv[1]])}
sys.exit(not all(pin.lower() in installed for pin in sys.argv[2:]))
PY
then
    "$runtime" -m pip install --upgrade --target "$intel/packages" --no-deps --only-binary=:all: \
        --platform macosx_14_0_x86_64 "${pins[@]}"
fi
./scripts/build_gui.sh x86_64
./scripts/build_cairo.sh x86_64
export AIM_ARCH=x86_64
export PYINSTALLER_CONFIG_DIR="$intel/pyinstaller"
"$runtime" -m PyInstaller --noconfirm --clean --log-level WARN \
    --workpath "$intel/freeze" --distpath "$intel/frozen" scripts/renderer.spec
app="$("$runtime" scripts/package_mac.py x86_64)"
stage="$(dirname "$app")"
archive="$stage/Anaglyph-Icon-Maker-1.0-macOS-14.0-x86_64.zip"
# Include the hardware testing caveat even if the ZIP is shared on its own.
cp RELEASE_NOTES.md "$stage/Release Notes.txt"
ditto -c -k --norsrc --keepParent "$app" "$archive"
(cd "$stage" && /usr/bin/zip -q -X "$archive" "Release Notes.txt")
"$runtime" scripts/check_intel.py "$archive"
echo "Intel archive (untested on Intel hardware): $archive"
