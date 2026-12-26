#!/bin/bash
# Build the small set of graphics libraries needed by the standalone renderer.
set -euo pipefail
cd "$(dirname "$0")/.."
base="$PWD/.build/sonoma"
output="$base"
export PATH="$base/venv/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export MACOSX_DEPLOYMENT_TARGET=14.0
export CFLAGS="-mmacosx-version-min=14.0 -O2"
export LDFLAGS="-mmacosx-version-min=14.0"
if [[ "${1:-}" == x86_64 ]]; then
    output="$PWD/.build/intel"
fi
mkdir -p "$base/downloads" "$output/licenses"
# Keep the pkg-config prefix free of spaces even if the checkout contains them.
work="$(mktemp -d /private/tmp/aim-deps.XXXXXXXX)"
trap 'rm -rf -- "$work"' EXIT
cd "$work"
prefix="$work/local"
export PKG_CONFIG_PATH="$prefix/lib/pkgconfig"
export PKG_CONFIG_LIBDIR="$PKG_CONFIG_PATH"
# The SDK has zlib but no pkg-config metadata for libpng's private dependency.
mkdir -p "$PKG_CONFIG_PATH"
zversion="$(awk -F '"' '/^#define ZLIB_VERSION / {print $2}' "$(xcrun --show-sdk-path)/usr/include/zlib.h")"
printf 'Name: zlib\nDescription: macOS SDK zlib\nVersion: %s\nLibs: -lz\n' "$zversion" > "$PKG_CONFIG_PATH/zlib.pc"

extract() {
    local file="$base/downloads/${1##*/}"
    if [[ ! -f "$file" ]]; then
        curl --fail --location --retry 2 --output "$work/download" "$1"
        mv "$work/download" "$file"
    fi
    printf '%s  %s\n' "$2" "$file" | shasum -a 256 -c -
    tar -xf "$file"
}
extract https://cairographics.org/releases/pixman-0.46.4.tar.gz d09c44ebc3bd5bee7021c79f922fe8fb2fb57f7320f55e97ff9914d2346a591c
extract https://downloads.sourceforge.net/project/libpng/libpng16/1.6.58/libpng-1.6.58.tar.xz 28eb403f51f0f7405249132cecfe82ea5c0ef97f1b32c5a65828814ae0d34775
extract https://cairographics.org/releases/cairo-1.18.4.tar.xz 445ed8208a6e4823de1226a74ca319d3600e83f6369f99b14265006599c32ccb
common=(--prefix "$prefix" --libdir lib --buildtype release --wrap-mode=nofallback -Dtests=disabled)
png_flags=(--disable-shared --enable-static --disable-dependency-tracking)
if [[ "${1:-}" == x86_64 && "$(uname -m)" == arm64 ]]; then
    cat > "$work/intel.ini" <<'MESON'
[binaries]
c = ['clang', '-arch', 'x86_64']
ar = 'ar'
strip = 'strip'
pkg-config = 'pkg-config'
[host_machine]
system = 'darwin'
cpu_family = 'x86_64'
cpu = 'x86_64'
endian = 'little'
[properties]
needs_exe_wrapper = true
[built-in options]
c_args = ['-mmacosx-version-min=14.0']
c_link_args = ['-mmacosx-version-min=14.0']
MESON
    common+=(--cross-file "$work/intel.ini")
    png_flags+=(--build=aarch64-apple-darwin --host=x86_64-apple-darwin "CC=clang -arch x86_64")
fi
meson setup pixman-build pixman-0.46.4 "${common[@]}" --default-library=static \
    -Ddemos=disabled -Dgtk=disabled -Dlibpng=disabled -Dopenmp=disabled
meson compile -C pixman-build -j 4
meson install -C pixman-build
(
    cd libpng-1.6.58
    ./configure "${png_flags[@]}" --prefix="$prefix"
    make -j 4 install
)
meson setup cairo-build cairo-1.18.4 "${common[@]}" --default-library=shared \
    -Dauto_features=disabled -Dquartz=enabled -Dpng=enabled -Dzlib=enabled
meson compile -C cairo-build -j 4
meson install -C cairo-build
cp -L "$prefix/lib/libcairo.2.dylib" "$output/libcairo.2.dylib"
cp pixman-0.46.4/COPYING "$output/licenses/pixman-0.46.4.txt"
cp libpng-1.6.58/LICENSE "$output/licenses/libpng-1.6.58.txt"
for notice in cairo-1.18.4/COPYING*; do
    cp "$notice" "$output/licenses/cairo-1.18.4-${notice##*/}.txt"
done
otool -L "$output/libcairo.2.dylib"
