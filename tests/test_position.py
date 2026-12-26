"""Artwork moves before compositing, in the same frame for every preview."""
import base64
import io
import unittest

from PIL import Image, ImageOps

from anaglyph_icons import animation, core, studio


def decode(encoded):
    with Image.open(io.BytesIO(base64.b64decode(encoded))) as image:
        return image.copy()


class PositionTests(unittest.TestCase):
    def setUp(self):
        self.source = studio.Source.open(str(studio.ROOT / "sources/examples/bolt.svg"))
        self.controls = studio.inspect_source(self.source)["defaults"]
        self.original = studio.render(self.source, self.controls)

    def test_bolt_inside_corners_match_sample_without_dark_notches(self):
        deck = decode(self.original["deck"])
        with Image.open(studio.ROOT / "docs/samples/bolt.png") as sample:
            self.assertEqual(deck.tobytes(), sample.tobytes())
        for point in [(73, 54), (52, 74)]:
            self.assertGreater(min(deck.getpixel(point)), 130)

    def test_old_settings_and_identity_render_the_same(self):
        self.assertEqual(self.original, studio.render(self.source, dict(self.controls, placement={})))
        self.assertEqual(self.original, studio.render(self.source, dict(self.controls, placement=None)))

    def test_one_key_pixel_is_four_master_pixels(self):
        controls = dict(self.controls, placement=dict(x=1, y=-1))
        actual = studio.render(self.source, controls)
        original = decode(self.original["mask"])
        expected = Image.new("L", original.size)
        expected.paste(original, (4, -4))
        self.assertEqual(decode(actual["mask"]).tobytes(), expected.tobytes())
        self.assertEqual(studio.render(self.source, controls, True)["deck"], actual["deck"])
        for name in ("master", "deck", "small"):
            self.assertNotEqual(actual[name], self.original[name])
            self.assertEqual(decode(actual[name]).getpixel((0, 0)), decode(self.original[name]).getpixel((0, 0)))

    def test_transform_is_exact_before_colour_separation(self):
        mask = decode(self.original["mask"])
        for placement, expected in (
            (dict(mirror=True), ImageOps.mirror(mask)),
            (dict(flip=True), ImageOps.flip(mask)),
            (dict(angle=90), mask.transpose(Image.Transpose.ROTATE_270)),
            (dict(angle=-90), mask.transpose(Image.Transpose.ROTATE_90)),
            (dict(angle=37), mask.rotate(-37, Image.Resampling.BICUBIC)),
        ):
            with self.subTest(placement=placement):
                result = studio.render(self.source, dict(self.controls, placement=placement))
                self.assertEqual(decode(result["mask"]).tobytes(), expected.tobytes())
                self.assertEqual(studio.render(self.source, self.controls), self.original)

    def test_can_recover_artwork_outside_the_key(self):
        mask = Image.new("L", (128, 128))
        mask.paste(255, (0, 48, 8, 80))
        style = core.Style(canvas_size=128, streamdeck_size=128, icon_scale=1.5)
        self.assertIsNone(core.normalize_mask(mask, style, "canvas").getbbox())
        moved = core.normalize_mask(mask, style, "canvas", core.Placement(x=48))
        self.assertIsNotNone(moved.getbbox())
        self.assertGreater(moved.getpixel((20, 64)), 230)

    def test_animation_uses_one_pivot_and_keeps_empty_frames(self):
        frames = [Image.new("RGBA", (80, 60)) for _ in range(3)]
        frames[0].paste("white", (4, 5, 16, 20))
        frames[2].paste("white", (60, 30, 72, 45))
        clip = animation.Clip(frames, [50, 80, 120], 0)
        masks = animation.cutouts(clip, "auto", 200, False, 2)
        for i in range(3):
            original = masks.normalized(i, studio.STYLE, False)
            placed = masks.normalized(i, studio.STYLE, False, core.Placement(4, -2, 90, True))
            expected = Image.new("L", original.size)
            expected.paste(ImageOps.mirror(original).transpose(Image.Transpose.ROTATE_270), (16, -8))
            self.assertEqual(placed.tobytes(), expected.tobytes())
