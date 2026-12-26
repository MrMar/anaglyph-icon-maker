from __future__ import annotations

import base64
import io
import json
import random
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageChops, ImageDraw, ImageOps

from anaglyph_icons import core, studio


def decode(data):
    with Image.open(io.BytesIO(base64.b64decode(data))) as image:
        return image.copy()


class StudioTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "coloured icon.png"
        image = Image.new("RGB", (96, 96), "#184690")
        draw = ImageDraw.Draw(image)
        draw.ellipse((18, 12, 78, 72), fill="white")
        draw.ellipse((30, 24, 66, 60), fill="#184690")
        image.save(self.path)
        self.source = studio.Source.open(str(self.path))
        self.info = studio.inspect_source(self.source)
        self.controls = self.info["defaults"]

    def test_auto_and_export_match_cli(self):
        self.assertEqual(self.controls["mode"], "auto")
        result = studio.render(self.source, self.controls)
        for key, size in (("master", 512), ("mask", 512), ("deck", 128), ("small", 72)):
            self.assertEqual(decode(result[key]).size, (size, size))
        master = self.path.with_name("master.png")
        deck = self.path.with_name("key.png")
        core.render_icon(self.path, master, studio.STYLE, mask_mode="auto", streamdeck_output=deck)
        for file, key in [(master, "master"), (deck, "deck")]:
            with Image.open(file) as expected:
                self.assertIsNone(ImageChops.difference(decode(result[key]), expected).getbbox())

    def test_adjustments_and_thumbnail_use_the_same_render(self):
        original = self.path.read_bytes()
        result = studio.render(self.source, self.controls)
        for setting, value in [("split", 2), ("size", 60), ("brightness", 115),
                               ("vignette", 35), ("protect", False), ("glow", True),
                               ("invert", True), ("canvas", True), ("mode", "alpha")]:
            with self.subTest(setting=setting):
                updated = {**self.controls, setting: value}
                preview = studio.render(self.source, updated, preview_only=True)
                self.assertNotEqual(result["deck"], preview["deck"])
                self.assertEqual(preview["deck"], studio.render(self.source, updated)["deck"])
        self.assertEqual(self.path.read_bytes(), original)

    def test_worker_handles_bad_file_then_valid_request(self):
        requests = [{"path": str(self.path) + ".missing", "operation": "inspect"},
                    {"path": str(self.path), "operation": "inspect"}]
        result = subprocess.run(
            [sys.executable, "-m", "anaglyph_icons.studio"],
            input="".join(json.dumps(obj) + "\n" for obj in requests),
            text=True, capture_output=True, check=True, timeout=15, cwd=studio.ROOT,
        )
        failed, valid = map(json.loads, result.stdout.splitlines())
        self.assertIn("error", failed)
        self.assertEqual(valid["identity"], self.info["identity"])

    def test_enclosed_pixels_match_full_canvas_fill(self):
        mask = Image.new("L", (65, 50))
        draw = ImageDraw.Draw(mask)
        draw.ellipse((0, 7, 37, 45), outline=255, width=3)
        draw.rectangle((38, 21, 64, 49), outline=255)
        draw.point((52, 21), fill=0)
        expected = ImageOps.expand(mask, 1)
        ImageDraw.floodfill(expected, (0, 0), 128)
        expected = ImageOps.crop(expected, 1).point(lambda value: 255 if value == 0 else 0)
        self.assertIsNone(ImageChops.difference(core._interior_cutouts(mask), expected).getbbox())

    def test_scanline_fill_matches_pillow_with_irregular_edges(self):
        rng = random.Random(42)
        for size in [(1, 1), (1, 19), (37, 1), (29, 43), (64, 64)]:
            for density in [0, 0.1, 0.4, 0.65, 1]:
                with self.subTest(size=size, density=density):
                    pixels = bytes(255 if rng.random() < density else 0
                                   for _ in range(size[0] * size[1]))
                    padded = ImageOps.expand(Image.frombytes("L", size, pixels), 1)
                    ImageDraw.floodfill(padded, (0, 0), 128)
                    expected = ImageOps.crop(padded, 1).point(lambda value: 255 if value == 0 else 0)
                    self.assertEqual(core._enclosed_pixels(size, pixels).tobytes(), expected.tobytes())

    def test_threshold_adjustments_reuse_source_channels(self):
        studio.light_channels.cache_clear()
        for threshold in (100, 160, 240):
            controls = {**self.controls, "mode": "light", "threshold": threshold}
            actual = decode(studio.render(self.source, controls)["mask"])
            expected = core.load_source_mask(self.path, 512, 1, "light", threshold)
            self.assertEqual(actual.tobytes(), core.normalize_mask(expected, studio.STYLE).tobytes())
        self.assertEqual(studio.light_channels.cache_info().misses, 1)
