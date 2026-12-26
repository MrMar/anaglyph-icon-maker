"""Exercise the same still images through the studio worker and the CLI."""
import base64
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw

from anaglyph_icons import core, studio


class FormatTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.sources = self.root / "artwork"
        self.sources.mkdir()
        self.image = Image.new("RGB", (96, 64), "#183955")
        ImageDraw.Draw(self.image).rectangle((16, 16, 79, 47), fill="white")

    def test_jpeg_and_webp_match_studio_and_batch_outputs(self):
        files = [self.sources / name for name in ("sun.JPG", "star.jpeg", "moon.WeBP")]
        for path in files:
            self.image.save(path, quality=92)
        originals = [path.read_bytes() for path in files]
        result = subprocess.run(
            [sys.executable, "scripts/render_folder.py", str(self.sources),
             "--output-dir", str(self.root / "masters"), "--streamdeck-dir", str(self.root / "keys"),
             "--mask-mode", "auto"],
            capture_output=True, text=True, cwd=studio.ROOT, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        for path, original in zip(files, originals):
            with self.subTest(path=path):
                source = studio.Source.open(str(path))
                info = studio.inspect_source(source)
                self.assertEqual(info["defaults"]["mode"], "auto")
                preview = studio.render(source, info["defaults"])
                with Image.open(io.BytesIO(base64.b64decode(preview["mask"]))) as mask:
                    self.assertEqual(mask.getpixel((0, 0)), 0)
                    self.assertGreater(mask.getpixel((256, 256)), 240)
                for key, directory, pixels in (("master", "masters", 512), ("deck", "keys", 128)):
                    with Image.open(self.root / directory / (path.stem + ".png")) as actual:
                        self.assertEqual((actual.format, actual.size), ("PNG", (pixels, pixels)))
                        with Image.open(io.BytesIO(base64.b64decode(preview[key]))) as expected:
                            self.assertEqual(actual.tobytes(), expected.tobytes())
                self.assertEqual(path.read_bytes(), original)

    def test_transparent_webp_preserves_partial_alpha_and_matches_png(self):
        image = self.image.convert("RGBA")
        alpha = Image.new("L", image.size)
        ImageDraw.Draw(alpha).ellipse((10, 4, 85, 59), fill=255, outline=128, width=3)
        image.putalpha(alpha)
        outputs = []
        for extension in ("png", "webp"):
            path = self.sources / ("transparent." + extension)
            image.save(path, lossless=True)
            self.assertEqual(core.load_source_mask(path, 512, 2).tobytes(), alpha.tobytes())
            source = studio.Source.open(str(path))
            outputs.append(studio.render(source, studio.inspect_source(source)["defaults"])["deck"])
        self.assertEqual(*outputs)

    def test_orientation_applies_to_original_and_mask(self):
        exif = Image.Exif()
        exif[274] = 6
        for ext in ("jpg", "webp"):
            with self.subTest(extension=ext):
                path = self.sources / ("rotated." + ext)
                self.image.save(path, exif=exif.tobytes())
                info = studio.inspect_source(studio.Source.open(str(path)))
                with Image.open(io.BytesIO(base64.b64decode(info["original"]))) as preview:
                    self.assertEqual(preview.size, (64, 96))
                self.assertEqual(core.load_source_mask(path, 512, 2).size, (64, 96))

    def test_animated_webp_cannot_silently_lose_frames(self):
        path = self.sources / "moving.webp"
        self.image.save(path, save_all=True, append_images=[Image.new("RGB", self.image.size, "black")],
                        duration=100, loop=0)
        info = studio.inspect_source(studio.Source.open(str(path)))
        self.assertEqual(info["durations"], [100, 100])
        output = self.root / "moving.png"
        with self.assertRaisesRegex(core.RenderError, "Animated artwork"):
            core.render_icon(path, output, studio.STYLE)
        self.assertFalse(output.exists())

    def test_invalid_images_report_the_correct_format(self):
        for ext in ("jpg", "webp"):
            path = self.sources / ("invalid." + ext)
            path.write_bytes(b"not an image")
            with self.assertRaisesRegex(core.RenderError, "Could not open " + ext.upper()):
                core.load_artwork(path, 512, 2)
