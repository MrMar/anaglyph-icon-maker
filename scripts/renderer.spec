# Build Intel from Apple silicon. Use matching CPython versions on both sides so
# bytecode can be compiled locally. Never import Intel extensions on the host.
from pathlib import Path
import sys
import os
import sysconfig

root = Path(SPECPATH).parent
arch = os.environ["AIM_ARCH"]
if arch not in {"arm64", "x86_64"}:
    raise ValueError(arch)
intel = root / ".build/intel"
python = intel / "python/cpython-3.14.7-macos-x86_64-none/lib"
stdlib = Path(sysconfig.get_path("stdlib"))
packages = intel / "packages"
if arch == "x86_64" and sys.version_info[:3] != (3, 14, 7):
    raise RuntimeError("Intel packaging needs the matching CPython 3.14.7 build environment")

analysis = Analysis(
    [str(root / "scripts/renderer_entry.py")],
    pathex=[str(root)],
    binaries=[(str(root / ".build/sonoma/libcairo.2.dylib"), ".")] if arch == "arm64" else [],
    hookspath=[str(root / "scripts/hooks")],
    hiddenimports=["_cffi_backend"],
    excludes=["tkinter", "pytest", "setuptools"],
)
# PyInstaller's graph records dependencies for the running Mac. Map each
# native module to the matching Intel wheel or runtime before collection.
def intel_binary(name, source, kind):
    if kind == "SYMLINK":
        return name, source, kind
    if name == "libpython3.14.dylib":
        path = python / name
    elif name.startswith(("PIL/", "_cffi_backend.")):
        path = packages / name
    else:
        raise RuntimeError(f"No Intel mapping for {name}")
    if not path.is_file():
        raise FileNotFoundError(path)
    return name, str(path), kind

binaries = analysis.binaries
if arch == "x86_64":
    binaries = [intel_binary(*entry) for entry in analysis.binaries]
    binaries.append(("libcairo.2.dylib", str(intel / "libcairo.2.dylib"), "BINARY"))

# Use the target's Python configuration and standard library source.
def intel_source(path):
    if path and Path(path).is_relative_to(stdlib):
        candidate = python / "python3.14" / Path(path).relative_to(stdlib)
        if candidate.is_file():
            return str(candidate)
    return path

# uv embeds the absolute installation prefix in Python's build variables.
# Sanitize a staging copy before bytecode compilation, never the installed Python.
def source_for_package(name, path):
    if arch == "x86_64":
        path = intel_source(path)
    if name.startswith("_sysconfigdata_"):
        source = Path(path)
        clean = root / ".build" / arch / (name + ".py")
        clean.parent.mkdir(parents=True, exist_ok=True)
        text = source.read_text().replace(str(source.resolve().parents[2]), "/usr/local")
        clean.write_text(text)
        return str(clean)
    return path

pyz = PYZ([(name, source_for_package(name, path), kind) for name, path, kind in analysis.pure])
exe = EXE(pyz, analysis.scripts, [], exclude_binaries=True, name="IconRenderer",
          console=False, target_arch=arch, upx=False)
collection = COLLECT(exe, binaries, analysis.datas, name="IconRenderer", upx=False)
app = BUNDLE(collection, name="IconRenderer.app")
