"""Verify a freshly unzipped macOS app outside the source checkout."""
import base64
import io
import json
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops

root = Path(__file__).resolve().parents[1]
archive = Path(sys.argv[1]).resolve()

def check(worker, item, operation, **extra):
    request = dict(path=str(item), operation=operation, **extra)
    worker.stdin.write(json.dumps(request) + "\n")
    worker.stdin.flush()
    reply = json.loads(worker.stdout.readline())
    assert not reply.get("error"), reply.get("error")
    return reply

def decode(data):
    return Image.open(io.BytesIO(base64.b64decode(data)))

with tempfile.TemporaryDirectory(prefix="Mac App Test ") as folder:
    temp = Path(folder)
    subprocess.run(["ditto", "-x", "-k", archive, temp], check=True)
    name = "Anaglyph Icon Maker"
    app = temp / (name + ".app")
    subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
    contents = app / "Contents"
    metadata = plistlib.loads((contents / "Info.plist").read_bytes())
    assert metadata["LSMinimumSystemVersion"] == "14.0"
    for key in ["CFBundleName", "CFBundleDisplayName", "CFBundleExecutable"]:
        assert metadata[key] == name
    assets = contents / "Resources"
    samples = sorted((assets / "sources/examples").glob("*.svg"))
    assert len(samples) == 8
    # Exercise the Quartz font backend as well as the path-only sample icons.
    text_svg = temp / "text.svg"
    text_svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128">'
                        '<text x="20" y="90" font-family="Helvetica" font-size="80" fill="white">A</text></svg>')
    samples.append(text_svg)
    for ext in ["jpg", "gif", "webp", "png"]:
        path = temp / ("still." + ext)
        with Image.open(assets / "docs/samples/bolt.png") as original:
            original.save(path)
        samples.append(path)
    samples.extend(sorted((root / "previews/animation-samples").glob("*-source.*")))
    env = {"HOME": folder, "PATH": "/usr/bin:/bin", "DYLD_PRINT_LIBRARIES": "1"}
    with (temp / "loader.log").open("w") as log, subprocess.Popen(
        [contents / "MacOS/IconRenderer"], cwd=temp, env=env, text=True,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log
    ) as worker:
        for path in samples:
            info = check(worker, path, "inspect")
            controls = info["defaults"]
            rendered = check(worker, path, "render", controls=controls)
            assert decode(rendered["deck"]).size == (128, 128)
            assert decode(rendered["master"]).size == (512, 512)
            if path == text_svg:
                assert decode(rendered["mask"]).getbbox()
            elif path.suffix == ".svg":
                with Image.open(assets / "docs/samples" / (path.stem + ".png")) as expected:
                    assert not ImageChops.difference(decode(rendered["deck"]), expected).getbbox(), path
            if path.stem == "bolt":
                assert controls["overlap"] == 100
                assert min(decode(rendered["deck"]).getpixel((73, 54))) > 130
            if "durations" in info:
                frames = [check(worker, path, "render", controls=controls, frame=i)["deck"]
                          for i in range(len(info["durations"]))]
                result = check(worker, path, "encode", frames=frames, durations=info["durations"], plays=info["plays"])
                assert decode(result["gif"]).n_frames > 1
            print(path.name, "passed")
        worker.stdin.close()
        assert worker.wait(timeout=10) == 0
    libraries = (temp / "loader.log").read_text()
    assert "/opt/homebrew/" not in libraries and "/usr/local/" not in libraries
    print("Archive, names, samples, stills, animations and runtime paths passed.")
