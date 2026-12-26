"""Static checks only. Run test_standalone.py separately on an Intel Mac."""
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from PyInstaller.archive.readers import CArchiveReader

archive = Path(sys.argv[1]).resolve()
name = "Anaglyph Icon Maker"
with ZipFile(archive) as zipped:
    assert zipped.testzip() is None
    assert b"Untested on Intel Macs" in zipped.read("Release Notes.txt")
    assert all(n == "Release Notes.txt" or n.startswith(name + ".app/") for n in zipped.namelist())

with tempfile.TemporaryDirectory(prefix="Intel archive ") as folder:
    subprocess.run(["ditto", "-x", "-k", archive, folder], check=True)
    app = Path(folder).resolve() / (name + ".app")
    subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
    contents = app / "Contents"
    info = plistlib.loads((contents / "Info.plist").read_bytes())
    assert info["CFBundleExecutable"] == name and info["LSMinimumSystemVersion"] == "14.0"
    assert len(list((contents / "Resources/sources/examples").glob("*.svg"))) == 8
    worker = contents / "MacOS/IconRenderer"
    embedded = CArchiveReader(str(worker)).open_embedded_archive("PYZ.pyz")
    for module in ("anaglyph_icons.studio", "anaglyph_icons.core", "cairosvg", "PIL.Image", "cairocffi"):
        assert embedded.extract(module) is not None, module

    native = set()
    for path in contents.rglob("*"):
        if path.is_symlink():
            assert path.resolve(strict=True).is_relative_to(contents), path
            continue
        if not path.is_file():
            continue
        with path.open("rb") as stream:
            if stream.read(4) != bytes.fromhex("cffaedfe"):
                continue
        native.add(path.name)
        assert subprocess.check_output(["lipo", "-archs", path], text=True).strip() == "x86_64", path
        commands = subprocess.check_output(["otool", "-l", path], text=True)
        rpaths = re.findall(r"cmd LC_RPATH\s+cmdsize \d+\s+path (.*?) \(offset", commands)
        for dep in re.findall(r"cmd LC_(?:LOAD|REEXPORT)_DYLIB\s+cmdsize \d+\s+name (.*?) \(offset", commands):
            if dep.startswith(("/usr/lib/", "/System/Library/")):
                continue
            candidates = [dep.replace("@rpath", rp) for rp in rpaths] if dep.startswith("@rpath/") else [dep]
            files = [Path(c.replace("@loader_path", str(path.parent))) for c in candidates]
            assert any(f.is_file() and f.resolve().is_relative_to(contents) for f in files), (path, dep)
    assert {name, "IconRenderer", "libpython3.14.dylib", "libcairo.2.dylib"} <= native
    print(f"Verified the extracted Intel archive, signature, modules and library paths ({len(native)} binaries).")
