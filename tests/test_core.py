from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from anaglyph_icons.core import (
    BackgroundGlow,
    RenderError,
    Style,
    composite_anaglyph,
    find_visible_bounds,
    load_source_mask,
    load_source_settings,
    load_style,
    map_output_path,
    normalize_mask,
    optimize_for_streamdeck,
    scaled_dimensions,
    source_style,
)


class CompositingTests(unittest.TestCase):
    def test_overlap_fill_requires_both_color_masks(self) -> None:
        mask = Image.new("L", (32, 32))
        mask.paste(255, (5, 6, 25, 16))
        mask.paste(255, (5, 24, 25, 26))
        style = Style(
            canvas_size=32, streamdeck_size=32, background="#000000",
            vignette_opacity=0, cyan="#00FFFF", magenta="#FF00FF", foreground="#FFFFFF",
            cyan_offset_x=0, cyan_offset_y=-3,
            magenta_offset_x=0, magenta_offset_y=3, foreground_opacity=1,
            foreground_mode="overlap",
        )
        icon = composite_anaglyph(mask, style, glow=False)
        self.assertEqual(icon.getpixel((14, 7)), (0, 255, 255))
        self.assertEqual(icon.getpixel((14, 10)), (255, 255, 255))
        self.assertEqual(icon.getpixel((14, 14)), (255, 0, 255))
        self.assertEqual(icon.getpixel((14, 22)), (0, 255, 255))
        self.assertEqual(icon.getpixel((14, 25)), (0, 0, 0))
        self.assertEqual(icon.getpixel((14, 27)), (255, 0, 255))

    def test_detached_details_can_use_a_tighter_color_offset(self) -> None:
        mask = Image.new("L", (32, 32))
        mask.paste(255, (9, 8, 21, 21))
        mask.paste(255, (25, 16, 27, 18))
        style = Style(
            canvas_size=32, streamdeck_size=32, background="#000000",
            vignette_opacity=0, cyan_offset_x=-4, cyan_offset_y=0,
            magenta_offset_x=4, magenta_offset_y=0, foreground_opacity=1,
        )
        regular = composite_anaglyph(mask, style, glow=False)
        refined = composite_anaglyph(
            mask,
            style.with_overrides(detail_area_fraction=0.06, detail_offset_scale=0.5),
            glow=False,
        )
        self.assertEqual(refined.getpixel((5, 14)), regular.getpixel((5, 14)))
        self.assertEqual(refined.getpixel((25, 16)), regular.getpixel((25, 16)))
        self.assertNotEqual(regular.getpixel((30, 16)), (0, 0, 0))
        self.assertEqual(refined.getpixel((30, 16)), (0, 0, 0))
        self.assertNotEqual(refined.getpixel((28, 16)), (0, 0, 0))

    def test_overlap_can_be_removed_from_an_open_gap(self) -> None:
        mask = Image.new("L", (32, 32))
        mask.paste(255, (10, 5, 22, 10))
        mask.paste(255, (10, 14, 22, 19))
        style = Style(
            canvas_size=32, background="#000000", vignette_opacity=0,
            cyan_offset_x=0, cyan_offset_y=-4,
            magenta_offset_x=0, magenta_offset_y=4,
        )
        regular = composite_anaglyph(mask, style, glow=False)
        protected = composite_anaglyph(
            mask, style.with_overrides(streamdeck_size=32, color_overlap_opacity=0), glow=False
        )
        self.assertNotEqual(regular.getpixel((16, 11)), (0, 0, 0))
        self.assertEqual(protected.getpixel((16, 11)), (0, 0, 0))
        self.assertEqual(protected.getpixel((16, 3)), regular.getpixel((16, 3)))

    def test_background_lighting_stays_in_place_for_different_artwork(self) -> None:
        style = Style(
            canvas_size=32, background="#000000",
            background_glows=(BackgroundGlow("#452600", 0.3, 0.3, 0.15),),
        )
        mask = Image.new("L", (32, 32))
        blank = composite_anaglyph(mask, style, glow=False)
        mask.paste(255, (25, 25, 30, 30))
        icon = composite_anaglyph(mask, style, glow=False)
        self.assertEqual(blank.getpixel((9, 9)), icon.getpixel((9, 9)))
        self.assertGreater(icon.getpixel((9, 9))[0], icon.getpixel((0, 0))[0])


class BoundsTests(unittest.TestCase):
    def test_visible_bounds_ignore_transparent_padding(self) -> None:
        mask = Image.new("L", (100, 80), 0)
        mask.paste(255, (20, 10, 70, 60))
        self.assertEqual(find_visible_bounds(mask), (20, 10, 70, 60))

    def test_transparent_image_is_rejected(self) -> None:
        with self.assertRaisesRegex(RenderError, "transparent or empty"):
            find_visible_bounds(Image.new("L", (20, 20), 0))

    def test_transparent_png_preserves_its_alpha_shape(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "transparent.png"
            artwork = Image.new("RGBA", (40, 30), (255, 0, 0, 0))
            artwork.paste((12, 34, 56, 255), (8, 6, 28, 22))
            artwork.save(source)
            mask = load_source_mask(source, canvas_size=100, svg_supersampling=2)
        self.assertEqual(find_visible_bounds(mask), (8, 6, 28, 22))

    def test_rgb_png_uses_luminance_when_alpha_is_absent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "opaque.png"
            artwork = Image.new("RGB", (40, 30), "white")
            artwork.paste("black", (8, 6, 28, 22))
            artwork.save(source)
            mask = load_source_mask(source, canvas_size=100, svg_supersampling=2)
        self.assertEqual(find_visible_bounds(mask), (8, 6, 28, 22))

    def test_light_mode_extracts_white_detail_from_colored_disc(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "scene.png"
            artwork = Image.new("RGBA", (40, 30), (80, 210, 230, 255))
            artwork.paste((255, 255, 255, 255), (8, 6, 28, 22))
            artwork.save(source)
            mask = load_source_mask(
                source,
                canvas_size=100,
                svg_supersampling=2,
                mask_mode="light",
                light_mask_threshold=200,
            )
        self.assertEqual(find_visible_bounds(mask), (8, 6, 28, 22))


class SizingTests(unittest.TestCase):
    def test_resize_preserves_landscape_aspect_ratio(self) -> None:
        self.assertEqual(scaled_dimensions(400, 200, 200), (200, 100))

    def test_streamdeck_export_has_configured_dimensions(self) -> None:
        style = Style(canvas_size=512, streamdeck_size=128)
        result = optimize_for_streamdeck(Image.new("RGB", (512, 512), "black"), style)
        self.assertEqual(result.size, (128, 128))
        self.assertEqual(result.mode, "RGB")

    def test_normalization_centers_content(self) -> None:
        mask = Image.new("L", (200, 100), 0)
        mask.paste(255, (20, 20, 180, 80))
        normalized = normalize_mask(mask, Style(canvas_size=100, icon_scale=0.6))
        left, top, right, bottom = find_visible_bounds(normalized)
        self.assertAlmostEqual((left + right) / 2, 50, delta=1)
        self.assertAlmostEqual((top + bottom) / 2, 50, delta=1)
        self.assertEqual(right - left, 60)

    def test_canvas_frame_preserves_position_and_relative_scale(self) -> None:
        mask = Image.new("L", (100, 100), 0)
        mask.paste(255, (10, 40, 30, 60))
        normalized = normalize_mask(
            mask, Style(canvas_size=100, icon_scale=0.6), frame_mode="canvas"
        )
        left, top, right, bottom = find_visible_bounds(normalized)
        self.assertAlmostEqual((left + right) / 2, 32, delta=1)
        # Lanczos edge ringing can add one antialiased pixel on either side.
        self.assertLessEqual(right - left, 14)


class PathTests(unittest.TestCase):
    def test_output_path_preserves_source_hierarchy(self) -> None:
        root = Path("/tmp/anaglyph-test-root")
        source = root / "sources" / "apps" / "example.svg"
        self.assertEqual(
            map_output_path(source, root),
            root.resolve() / "icons" / "apps" / "example.png",
        )


class ConfigTests(unittest.TestCase):
    def test_config_loading(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "style.json"
            path.write_text(json.dumps({"canvas_size": 256, "icon_scale": 0.7}))
            style = load_style(path)
        self.assertEqual(style.canvas_size, 256)
        self.assertEqual(style.icon_scale, 0.7)
        self.assertEqual(style.background, "#010101")

    def test_unknown_config_key_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "style.json"
            path.write_text(json.dumps({"icon_sclae": 0.5}))
            with self.assertRaisesRegex(ValueError, "Unknown style"):
                load_style(path)

    def test_artwork_settings_affect_only_the_named_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            folder_settings = root / ".anaglyph.json"
            folder_settings.write_text('{"icon_scale": 1.08, "mask_mode": "light"}')
            override = root / "up.svg.anaglyph.json"
            override.write_text('{"cyan_offset_x": -8, "color_overlap_opacity": 1}')
            settings, paths = load_source_settings(root / "up.svg", root)
            other, other_paths = load_source_settings(root / "up.png", root)
            self.assertEqual(paths, [folder_settings, override])
            self.assertEqual(other_paths, [folder_settings])
            base = Style(color_overlap_opacity=0.2)
            tuned = source_style(base, settings)
            self.assertEqual(tuned.icon_scale, 1.08)
            self.assertEqual(tuned.cyan_offset_x, -8)
            self.assertEqual(tuned.color_overlap_opacity, 1)
            self.assertEqual(source_style(base, other).color_overlap_opacity, 0.2)
            for bad in ({"cyan_offset_x": 1.2}, {"detail_offset_scale": True},
                        {"color_overlap_opacity": 1.5}):
                override.write_text(json.dumps(bad))
                with self.assertRaises(ValueError):
                    load_source_settings(root / "up.svg", root)

    def test_folder_source_settings_are_inherited(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "sources"
            folder = root / "lights"
            folder.mkdir(parents=True)
            (folder / ".anaglyph.json").write_text(
                '{"mask_mode": "light", "frame_mode": "canvas", "icon_scale": 1.20}'
            )
            settings, paths = load_source_settings(folder / "scene.png", root)
        self.assertEqual(
            settings,
            {"mask_mode": "light", "frame_mode": "canvas", "icon_scale": 1.20},
        )
        self.assertEqual(len(paths), 1)


if __name__ == "__main__":
    unittest.main()
