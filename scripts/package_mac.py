"""Assemble the already-built UI and frozen renderer into a relocatable app."""
from importlib.metadata import distribution, distributions
from pathlib import Path
import marshal
from zipfile import ZipFile

from PyInstaller.archive.readers import CArchiveReader
import plistlib
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile

root = Path(__file__).resolve().parents[1]
arch = sys.argv[1] if len(sys.argv) > 1 else "arm64"
if arch not in {"arm64", "x86_64"}:
    raise ValueError(f"Unknown architecture {arch}")
intel = arch == "x86_64"
build = root / ".build/intel" if intel else root / ".build"
stage = Path(tempfile.mkdtemp(dir=root / ".build", prefix="standalone-"))
name = "Anaglyph Icon Maker"
app = stage / (name + ".app")
contents = app / "Contents"
resources = contents / "Resources"
frozen = build / "frozen/IconRenderer.app/Contents"
shutil.copytree((build if intel else root) / app.name, app, symlinks=True)
shutil.copy2(frozen / "MacOS/IconRenderer", contents / "MacOS")
shutil.copytree(frozen / "Frameworks", contents / "Frameworks", symlinks=True)
shutil.copytree(frozen / "Resources", resources, symlinks=True, dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("icon-windowed.icns"))
for path in ("style.json", "LICENSE"):
    shutil.copyfile(root / path, resources / path)
# Only include the published examples, even when building in a working checkout.
for slug in ("bolt", "focus", "headphones", "moon", "planet", "play", "sun", "waveform"):
    for path in (f"sources/examples/{slug}.svg", f"docs/samples/{slug}.png"):
        (resources / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / path, resources / path)
for path in (".anaglyph.json", "bolt.svg.anaglyph.json"):
    shutil.copyfile(root / "sources/examples" / path, resources / "sources/examples" / path)

notices = resources / "Third Party Notices"
notices.mkdir()
target_wheels = {dist.name.lower(): dist for dist in distributions(path=[str(build / "packages")])} if intel else {}
for package in ("CairoSVG", "cairocffi", "cffi", "cssselect2", "defusedxml", "Pillow",
                "pycparser", "PyInstaller", "tinycss2", "webencodings"):
    dist = target_wheels.get(package.lower()) or distribution(package)
    for entry in dist.files:
        if entry.name.lower().startswith(("license", "copying")):
            shutil.copyfile(entry.locate(), notices / f"{package}-{dist.version}-{entry.name}.txt")
python_license = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
if intel:
    python_license = build / "python/cpython-3.14.7-macos-x86_64-none/lib/python3.14/LICENSE.txt"
shutil.copyfile(python_license, notices / f"Python-{sys.version.split()[0]}.txt")
shutil.copytree((build if intel else build / "sonoma") / "licenses", notices, dirs_exist_ok=True)

# Scanning the outer executable alone misses compressed Python build metadata.
def check_private_paths(name, data):
    if b"/Users/" in data or str(Path.home()).encode() in data:
        raise ValueError(f"Local home path in {name}")

worker = CArchiveReader(str(contents / "MacOS/IconRenderer"))
for key in worker.toc:
    check_private_paths(key, worker.extract(key))
modules = worker.open_embedded_archive("PYZ.pyz")
for key in modules.toc:
    check_private_paths(key, marshal.dumps(modules.extract(key)))
with ZipFile(resources / "base_library.zip") as base:
    for key in base.namelist():
        check_private_paths(key, base.read(key))

# Refuse to package any newer binary, even if a later build tool chooses one.
target = (14, 0, 0)
checked = 0
macho = {bytes.fromhex(m) for m in ("cffaedfe", "cefaedfe", "cafebabe", "cafebabf")}
for binary in contents.rglob("*"):
    if binary.is_symlink():
        if not binary.resolve(strict=True).is_relative_to(contents):
            raise ValueError(f"External link in bundle: {binary}")
        continue
    if not binary.is_file():
        continue
    data = binary.read_bytes()
    if str(Path.home()).encode() in data:
        raise ValueError(f"Home path in {binary.name}")
    if data[:4] not in macho:
        continue
    checked += 1
    slices = subprocess.check_output(["lipo", "-archs", binary], text=True).split()
    if slices != [arch]:
        raise ValueError(f"Expected {arch} in {binary.name}, found {slices}")
    load = subprocess.check_output(["otool", "-arch", arch, "-l", binary], text=True)
    match = re.search(r"cmd LC_BUILD_VERSION\s+cmdsize \d+\s+platform (?:1|MACOS)\s+minos ([0-9.]+)", load)
    if not match:
        match = re.search(r"cmd LC_VERSION_MIN_MACOSX\s+cmdsize \d+\s+version ([0-9.]+)", load)
    if not match:
        raise ValueError(f"No macOS {arch} deployment target in {binary.name}")
    if tuple(map(int, match[1].split("."))) > target:
        raise ValueError(f"{binary.name} requires macOS {match[1]}, above the 14.0 target")
    deps = subprocess.check_output(["otool", "-L", binary], text=True)
    for line in deps.splitlines()[1:]:
        dep = line.strip().split(" (compatibility")[0]
        if dep.startswith(("/usr/lib/", "/System/Library/")):
            continue
        if not dep.startswith("@rpath/") or not (contents / "Frameworks" / dep[7:]).is_file():
            raise ValueError(f"Unresolved dependency in {binary.name}: {dep}")
info = contents / "Info.plist"
metadata = plistlib.loads(info.read_bytes())
if checked < 3 or metadata["LSMinimumSystemVersion"] != "14.0":
    raise ValueError("Check app metadata and the bundled renderer")
print(f"Verified {checked} {arch} binaries for macOS 14.0 or earlier", file=sys.stderr)
subprocess.run(["codesign", "--force", "--sign", "-", contents / "MacOS/IconRenderer"], check=True)
subprocess.run(["codesign", "--force", "--sign", "-", app], check=True)
subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
print(app)
