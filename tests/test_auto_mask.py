import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

from anaglyph_icons.background import auto_mask
from anaglyph_icons.core import load_source_mask, load_source_settings


class AutoMaskTests(unittest.TestCase):
    def test_nearly_opaque_gradient_is_removed_but_color_and_white_survive(self):
        tile = Image.new("RGBA", (96, 96))
        for y in range(96):
            tile.paste((50 + y, 150, 230, 254 + y % 2), (0, y, 96, y + 1))
        tile.paste("white", (20, 20, 32, 72))
        tile.paste("red", (46, 34, 72, 60))
        mask = auto_mask(tile)
        self.assertEqual(mask.getbbox(), (20, 20, 72, 72))
        self.assertEqual(mask.getpixel((25, 30)), 255)
        self.assertEqual(mask.getpixel((55, 45)), 255)

    def test_removes_colored_disc_and_preserves_cutout_inside_white_symbol(self):
        tile = Image.new("RGBA", (128, 128))
        draw = ImageDraw.Draw(tile)
        draw.ellipse((1, 1, 126, 126), fill="#E07520")
        draw.ellipse((32, 32, 95, 95), fill="white")
        draw.ellipse((44, 44, 83, 83), fill="#E07520")
        mask = auto_mask(tile)
        self.assertEqual(mask.getbbox(), (32, 32, 96, 96))
        self.assertEqual(mask.getpixel((64, 64)), 0)
        self.assertEqual(mask.getpixel((40, 64)), 255)

    def test_colored_mark_on_white_has_no_square_background(self):
        tile = Image.new("RGB", (72, 72), "white")
        tile.paste("#AE4331", (15, 20, 55, 50))
        self.assertEqual(auto_mask(tile).getbbox(), (15, 20, 55, 50))

    def test_alpha_and_empty_canvas_are_preserved(self):
        tile = Image.new("RGBA", (60, 60), (50, 20, 10, 0))
        self.assertIsNone(auto_mask(tile).getbbox())
        tile.paste((200, 30, 50, 255), (8, 8, 52, 52))
        self.assertIsNone(ImageChops.difference(auto_mask(tile), tile.getchannel("A")).getbbox())

    def test_opt_in_via_source_settings_leaves_default_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "icon.png"
            tile = Image.new("RGBA", (64, 64), (10, 75, 235, 254))
            tile.paste("white", (16, 16, 48, 48))
            tile.save(source)
            (root / ".anaglyph.json").write_text('{"mask_mode":"auto"}')
            settings, _ = load_source_settings(source, root)
            self.assertEqual(load_source_mask(source, 128, 2).getbbox(), (0, 0, 64, 64))
            self.assertEqual(load_source_mask(source, 128, 2, **settings).getbbox(), (16, 16, 48, 48))

    def test_svg_with_dark_shape_on_colored_background(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "icon.svg"
            path.write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64">'
                '<rect width="64" height="64" fill="#ffb331"/>'
                '<rect x="20" y="12" width="24" height="40" fill="#141414"/></svg>'
            )
            mask = load_source_mask(path, 64, 2, mask_mode="auto")
            self.assertEqual(mask.getbbox(), (40, 24, 88, 104))
