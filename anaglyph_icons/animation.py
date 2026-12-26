"""Frame decoding, shared framing and GIF output for the app and CLI."""
from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageChops, ImageOps

from . import core
from .background import motion_masks

# Bound the decoded working set. Frames larger than the master are reduced
# before caching. Keep the original file and its timeline untouched.
MAX_FRAMES = 500
MAX_PIXELS = 32_000_000


def animated(path: Path) -> bool:
    if path.suffix.lower() not in {".gif", ".webp"} or not path.is_file():
        return False
    try:
        with Image.open(path) as image:
            return image.is_animated
    except (OSError, EOFError, ValueError):
        return False  # The normal loader reports unreadable files.


@dataclass
class Clip:
    frames: list[Image.Image]
    durations: list[int]
    plays: int  # zero means indefinitely, otherwise total number of plays


def decode(path: Path, size: int) -> Clip:
    frames, durations = [], []
    with Image.open(path) as image:
        count = image.n_frames
        if not 2 <= count <= MAX_FRAMES:
            raise core.RenderError(f"Choose an animation with 2 to {MAX_FRAMES} frames.")
        # GIF loop metadata counts repeats after the initial play. WebP counts plays.
        repeats = image.info.get("loop")
        plays = 1 if repeats is None else repeats + int(image.format == "GIF" and repeats > 0)
        extent = min(size, int((MAX_PIXELS / count) ** 0.5))
        for index in range(count):
            # Sequential seek lets Pillow composite changed rectangles and disposal
            # before copying each frame. WebP exposes duration only after load().
            image.seek(index)
            image.load()
            frame = image.convert("RGBA")
            if image.format == "WEBP":
                ImageOps.exif_transpose(frame, in_place=True)
            frame.thumbnail((extent, extent), Image.Resampling.LANCZOS)
            if frames and frame.size != frames[0].size:
                raise core.RenderError("Animation canvas changed size during playback.")
            frames.append(frame)
            durations.append(int(image.info.get("duration") or 100))
    return Clip(frames, durations, plays)


@dataclass
class Cutouts:
    masks: list[Image.Image]
    bounds: tuple[int, int, int, int]

    def normalized(self, frame: int, style: core.Style, canvas: bool,
                   placement: core.Placement = core.Placement()) -> Image.Image:
        mask = self.masks[frame]
        bounds = (0, 0, *mask.size) if canvas else self.bounds
        return core.fit_mask(mask, style, bounds, placement)


def cutouts(clip: Clip, mode: str, threshold: int, invert: bool, cutoff: int) -> Cutouts:
    if mode not in core.MASK_MODES:
        raise core.RenderError("Unknown background removal mode.")
    # Make the transparency and background decisions once for the clip. This
    # also keeps blank frames blank when a symbol blinks completely off.
    alpha = [frame.getchannel("A") for frame in clip.frames]
    if mode == "auto":
        masks = motion_masks(clip.frames, alpha)
    elif mode == "light":
        masks = [core.light_mask(*core.light_channels(frame), threshold) for frame in clip.frames]
    elif any(a.getextrema()[0] < 255 for a in alpha):
        masks = alpha
    else:
        # Use the same light/dark polarity even as artwork crosses the border.
        gray = [frame.convert("L") for frame in clip.frames]
        border = sum(sum(frame.crop((0, 0, frame.width, 1)).tobytes()) for frame in gray)
        light = border >= len(gray) * gray[0].width * 128
        masks = [ImageOps.invert(frame) for frame in gray] if light else gray
    if invert:
        masks = [ImageOps.invert(mask) for mask in masks]
    union = Image.new("L", clip.frames[0].size)
    for mask in masks:
        union = ImageChops.lighter(union, mask)
    return Cutouts(masks, core.find_visible_bounds(union, cutoff))


def gif(frames: Iterable[Image.Image], durations: list[int], plays: int) -> bytes:
    """Encode using one palette across the clip to keep gradients steady."""
    # Store compressed RGB while sampling the palette, then quantize a frame
    # at a time. Avoid holding hundreds of full-size RGB masters in memory.
    samples = Image.new("RGB", (64, 64 * len(durations)))
    encoded = []
    for index, frame in enumerate(frames):
        samples.paste(frame.resize((64, 64), Image.Resampling.NEAREST), (0, index * 64))
        buffer = io.BytesIO()
        frame.save(buffer, "PNG", compress_level=1)
        encoded.append(buffer.getvalue())
    if not encoded or len(encoded) != len(durations):
        raise core.RenderError("Missing frames while encoding the animation.")
    palette = samples.quantize(colors=256)

    def indexed():
        for data in encoded:
            with Image.open(io.BytesIO(data)) as frame:
                yield frame.convert("RGB").quantize(palette=palette, dither=Image.Dither.NONE)

    # Round cumulative time so WebP millisecond delays don't drift as they
    # become GIF centiseconds. Every displayed frame needs at least one tick.
    delays = []
    elapsed = written = 0
    for delay in durations:
        elapsed += delay
        ticks = max(1, (elapsed + 5) // 10 - written)
        if ticks > 65535:
            raise core.RenderError("A frame delay exceeds the GIF timing limit.")
        delays.append(ticks * 10)
        written += ticks
    options = {} if plays == 1 else {"loop": max(0, plays - 1)}
    stream = io.BytesIO()
    sequence = indexed()
    next(sequence).save(stream, "GIF", save_all=True, append_images=sequence, duration=delays,
                        optimize=False, disposal=1, **options)
    return stream.getvalue()


def render(path: Path, output: Path, style: core.Style, glow: bool, mode: str,
           framing: str, deck_output: Path | None) -> Path:
    if framing not in core.FRAME_MODES:
        raise core.RenderError("Unknown animation frame mode.")
    for destination in (output, deck_output):
        if destination is not None and destination.suffix.lower() != ".gif":
            raise core.RenderError("Animated artwork requires a .gif output path.")
    clip = decode(path, style.canvas_size)
    masks = cutouts(clip, mode, style.light_mask_threshold, False, style.mask_threshold)
    keys = []

    def masters():
        for index in range(len(clip.frames)):
            mask = masks.normalized(index, style, framing == "canvas")
            master = core.composite_anaglyph(mask, style, glow)
            if deck_output is not None:
                keys.append(core.optimize_for_streamdeck(master, style))
            yield master

    master_data = gif(masters(), clip.durations, clip.plays)
    key_data = gif(keys, clip.durations, clip.plays) if deck_output is not None else None
    for destination, data in ((output, master_data), (deck_output, key_data)):
        if destination is not None:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
    return output
