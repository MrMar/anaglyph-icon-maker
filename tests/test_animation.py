"""Small synthetic clips exercise decoding, fixed framing and both export paths."""
import base64
import io
from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageChops, ImageDraw

from anaglyph_icons import animation, core, studio


def moving(path, loop=0, delays=(40, 100, 160, 70)):
    frames = []
    for x in (4, 28, None, 52):
        frame = Image.new("RGBA", (80, 48))
        if x is not None:
            ImageDraw.Draw(frame).ellipse((x, 12, x + 20, 32), fill="white")
        frames.append(frame)
    options = {} if loop is None else {"loop": loop}
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=list(delays),
                   lossless=True, disposal=2, optimize=False, **options)


class AnimationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_motion_blank_frame_transparency_and_looping(self):
        for suffix, loop, plays in (("gif", None, 1), ("GIF", 2, 3), ("webp", 0, 0), ("WEBP", 2, 2)):
            with self.subTest(suffix=suffix, loop=loop):
                path = self.root / ("move." + suffix)
                moving(path, loop)
                original = path.read_bytes()
                src = studio.Source.open(str(path))
                info = studio.inspect_source(src)
                self.assertEqual(info["durations"], [40, 100, 160, 70])
                self.assertEqual(info["plays"], plays)
                responses = [studio.handle(dict(operation="render", path=str(path),
                                  controls=info["defaults"], frame=i)) for i in range(4)]
                bounds = []
                for item in responses:
                    with Image.open(io.BytesIO(base64.b64decode(item["mask"]))) as mask:
                        bounds.append(mask.getbbox())
                self.assertIsNone(bounds[2])
                self.assertTrue(bounds[0][0] < bounds[1][0] < bounds[3][0])
                self.assertLessEqual(abs((bounds[0][2] - bounds[0][0]) - (bounds[3][2] - bounds[3][0])), 1)
                for key, size in (("deck", 128), ("master", 512)):
                    data = studio.handle(dict(operation="encode", frames=[item[key] for item in responses],
                                              durations=info["durations"], plays=info["plays"]))["gif"]
                    out = self.root / f"{key}.gif"
                    out.write_bytes(base64.b64decode(data))
                    clip = animation.decode(out, 512)
                    self.assertEqual(clip.durations, info["durations"])
                    self.assertEqual(clip.plays, plays)
                    self.assertEqual(clip.frames[0].size, (size, size))
                    boxes = [ImageChops.difference(frame.convert("RGB"), clip.frames[2].convert("RGB")).getbbox()
                             for frame in clip.frames]
                    self.assertLess(boxes[0][0], boxes[3][0])
                    self.assertLess(boxes[0][2], boxes[3][2])
                self.assertEqual(original, path.read_bytes())

    def test_cli_and_frame_delay_rounding(self):
        source = self.root / "sample.webp"
        moving(source, 1, (33, 33, 33, 33))
        master = core.map_output_path(source, self.root)
        self.assertEqual(master.suffix, ".gif")
        key = self.root / "keys" / "sample.gif"
        core.render_icon(source, master, studio.STYLE, streamdeck_output=key)
        for path, size in [(master, 512), (key, 128)]:
            with Image.open(path) as output:
                self.assertEqual((output.format, output.size, output.n_frames), ("GIF", (size, size), 4))
                self.assertNotIn("loop", output.info)
            self.assertEqual(animation.decode(path, 512).durations, [30, 40, 30, 30])

    def test_single_frame_gif_stays_a_png_export(self):
        path = self.root / "still.gif"
        Image.new("RGBA", (32, 32), "white").save(path)
        self.assertFalse(animation.animated(path))
        info = studio.inspect_source(studio.Source.open(str(path)))
        self.assertNotIn("durations", info)
        output = core.map_output_path(path, self.root)
        self.assertEqual(output.suffix, ".png")
        core.render_icon(path, output, studio.STYLE)
        with Image.open(output) as image:
            self.assertEqual(image.format, "PNG")

    def test_same_file_and_static_paths_rejected(self):
        path = self.root / "safe.gif"
        moving(path)
        before = path.read_bytes()
        for target in (path, self.root / "still.png"):
            with self.assertRaises(core.RenderError):
                core.render_icon(path, target, studio.STYLE)
        self.assertEqual(before, path.read_bytes())

    def test_bad_frame_count_rejected(self):
        with self.assertRaises(core.RenderError):
            animation.gif([Image.new("RGB", (20, 20))], [100, 100], 0)

    def test_auto_on_a_colored_background_preserves_fade_and_blank(self):
        frames = []
        for brightness in (255, 170, 95, 30):
            frame = Image.new("RGBA", (64, 64), (30, 50, 80, 255))
            frame.paste((brightness, 50, 80, 255), (20, 20, 44, 44))
            frames.append(frame)
        clip = animation.Clip(frames, [100] * 4, 0)
        masks = animation.cutouts(clip, "auto", 200, False, 2)
        levels = [mask.getpixel((32, 32)) for mask in masks.masks]
        self.assertTrue(levels[0] > levels[1] > levels[2] > levels[3] == 0)
        self.assertEqual(masks.bounds, (20, 20, 44, 44))
        self.assertTrue(all(mask.getpixel((0, 0)) == 0 for mask in masks.masks))

    def test_near_white_invert_and_original_canvas(self):
        path = self.root / "moving.webp"
        moving(path)
        source = studio.Source.open(str(path))
        controls = dict(studio.inspect_source(source)["defaults"], mode="light", threshold=160)
        visible = studio.render(source, controls, frame=0)
        canvas = studio.render(source, dict(controls, canvas=True), frame=0)
        inverted = studio.render(source, dict(controls, invert=True), frame=0)
        self.assertNotEqual(visible["mask"], canvas["mask"])
        self.assertNotEqual(visible["mask"], inverted["mask"])
        self.assertEqual(visible["deck"], studio.render(source, controls, True, 0)["deck"])
