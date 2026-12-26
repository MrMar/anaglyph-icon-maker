"""Core image loading, normalization, and anaglyph compositing logic."""

from __future__ import annotations

import io
import json
import math
import re
from dataclasses import dataclass, fields, replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from .background import auto_mask

SUPPORTED_EXTENSIONS = {".png", ".svg", ".jpg", ".jpeg", ".webp", ".gif"}
SOURCE_SETTINGS_NAME = ".anaglyph.json"
SOURCE_OFFSETS = {"cyan_offset_x", "cyan_offset_y", "magenta_offset_x", "magenta_offset_y"}
SOURCE_FRACTIONS = {"detail_offset_scale", "color_overlap_opacity"}
SOURCE_STYLE_KEYS = SOURCE_OFFSETS | SOURCE_FRACTIONS | {"icon_scale"}
MASK_MODES = {"alpha", "light", "auto"}
FRAME_MODES = {"visible", "canvas"}


class RenderError(ValueError):
    """Raised when source artwork cannot be turned into a useful mask."""


@dataclass(frozen=True)
class BackgroundGlow:
    color: str
    x: float
    y: float
    spread: float

    def __post_init__(self) -> None:
        if not 0 <= self.x <= 1 or not 0 <= self.y <= 1 or not 0 < self.spread <= 1:
            raise ValueError("background glow positions must be in [0, 1] and spread in (0, 1]")
        ImageColor.getcolor(self.color, "RGB")


@dataclass(frozen=True)
class Style:
    canvas_size: int = 512
    icon_scale: float = 0.62
    background: str = "#010101"
    background_center: str = "#150B18"
    background_glows: tuple[BackgroundGlow, ...] = ()
    foreground: str = "#A2B9B5"
    foreground_end: str | None = None
    foreground_mode: str = "source"
    cyan: str = "#5BB6B0"
    magenta: str = "#AD458D"
    cyan_offset_x: int = -18
    cyan_offset_y: int = -11
    magenta_offset_x: int = 18
    magenta_offset_y: int = 11
    color_layer_opacity: float = 1.0
    interior_color_opacity: float = 1.0
    interior_offset_scale: float = 1.0
    color_overlap_opacity: float = 1.0
    detail_area_fraction: float = 0
    detail_offset_scale: float = 0.45
    foreground_opacity: float = 0.97
    glow_radius: float = 10.0
    glow_opacity: float = 0.07
    ambient_glow_radius: float = 58.0
    ambient_glow_opacity: float = 0.08
    center_glow_radius: float = 0.0
    center_glow_opacity: float = 0.0
    vignette_opacity: float = 1.0
    vignette_center_x: float = 0.50
    vignette_center_y: float = 0.69
    vignette_curve: float = 0.55
    mask_threshold: int = 2
    mask_contrast: float = 1.22
    mask_sharpen_radius: float = 1.5
    mask_sharpen_percent: int = 180
    mask_sharpen_threshold: int = 2
    svg_supersampling: float = 2.0
    light_mask_threshold: int = 200
    streamdeck_size: int = 128
    streamdeck_sharpen_radius: float = 0.65
    streamdeck_sharpen_percent: int = 150
    streamdeck_sharpen_threshold: int = 2

    def validate(self) -> None:
        if self.foreground_mode not in ("source", "overlap"):
            raise ValueError("foreground_mode must be 'source' or 'overlap'")
        if self.canvas_size <= 0:
            raise ValueError("canvas_size must be greater than zero")
        if not 0 < self.icon_scale <= 1.5:
            raise ValueError("icon_scale must be greater than 0 and at most 1.5")
        if self.glow_radius < 0 or self.ambient_glow_radius < 0 or self.center_glow_radius < 0:
            raise ValueError("glow radii cannot be negative")
        for name in (
            "color_layer_opacity",
            "interior_color_opacity",
            "interior_offset_scale",
            "color_overlap_opacity",
            "detail_area_fraction",
            "detail_offset_scale",
            "foreground_opacity",
            "glow_opacity",
            "ambient_glow_opacity",
            "center_glow_opacity",
            "vignette_opacity",
        ):
            value = getattr(self, name)
            if not 0 <= value <= 1:
                raise ValueError(f"{name} must be between 0 and 1")
        if not 0 <= self.mask_threshold <= 255:
            raise ValueError("mask_threshold must be between 0 and 255")
        if self.svg_supersampling < 1:
            raise ValueError("svg_supersampling must be at least 1")
        if self.mask_contrast <= 0:
            raise ValueError("mask_contrast must be greater than zero")
        if self.mask_sharpen_radius < 0 or self.mask_sharpen_percent < 0:
            raise ValueError("mask sharpening settings cannot be negative")
        if not 0 <= self.mask_sharpen_threshold <= 255:
            raise ValueError("mask_sharpen_threshold must be between 0 and 255")
        if not 0 <= self.light_mask_threshold < 255:
            raise ValueError("light_mask_threshold must be between 0 and 254")
        if self.streamdeck_size <= 0 or self.streamdeck_size > self.canvas_size:
            raise ValueError("streamdeck_size must be positive and no larger than canvas_size")
        if self.streamdeck_sharpen_radius < 0 or self.streamdeck_sharpen_percent < 0:
            raise ValueError("Stream Deck sharpening settings cannot be negative")
        if not 0 <= self.streamdeck_sharpen_threshold <= 255:
            raise ValueError("streamdeck_sharpen_threshold must be between 0 and 255")
        if not 0 <= self.vignette_center_x <= 1 or not 0 <= self.vignette_center_y <= 1:
            raise ValueError("vignette center coordinates must be between 0 and 1")
        if self.vignette_curve <= 0:
            raise ValueError("vignette_curve must be greater than zero")

    def with_overrides(self, **overrides: Any) -> "Style":
        clean = {key: value for key, value in overrides.items() if value is not None}
        updated = replace(self, **clean)
        updated.validate()
        return updated


def load_style(path: Path) -> Style:
    """Load and validate a style file, rejecting misspelled/unknown settings."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Style configuration not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ValueError(f"Style configuration must be a JSON object: {path}")
    allowed = {field.name for field in fields(Style)}
    unknown = sorted(set(raw) - allowed)
    if unknown:
        raise ValueError(f"Unknown style setting(s): {', '.join(unknown)}")
    try:
        if "background_glows" in raw:
            if not isinstance(raw["background_glows"], list):
                raise ValueError("background_glows must be a list of glow settings")
            raw["background_glows"] = tuple(BackgroundGlow(**glow) for glow in raw["background_glows"])
        style = Style(**raw)
        if style.foreground_end is not None:
            ImageColor.getcolor(style.foreground_end, "RGB")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid style configuration in {path}: {exc}") from exc
    style.validate()
    return style


def _has_alpha(image: Image.Image) -> bool:
    return image.mode in {"LA", "RGBA"} or "transparency" in image.info


def _derive_opaque_mask(image: Image.Image) -> Image.Image:
    """Create a useful mask for RGB artwork on a light or dark background."""
    grayscale = ImageOps.grayscale(image.convert("RGB"))
    width, height = grayscale.size
    border = Image.new("L", (width, height), 0)
    pixels = []
    if width and height:
        pixels.extend(grayscale.crop((0, 0, width, 1)).tobytes())
        pixels.extend(grayscale.crop((0, height - 1, width, height)).tobytes())
        pixels.extend(grayscale.crop((0, 0, 1, height)).tobytes())
        pixels.extend(grayscale.crop((width - 1, 0, width, height)).tobytes())
    border_luma = sum(pixels) / len(pixels) if pixels else 0
    del border
    return ImageOps.invert(grayscale) if border_luma >= 128 else grayscale


def light_channels(image: Image.Image) -> tuple[Image.Image, Image.Image]:
    """Separate threshold-independent whiteness and alpha for repeated previews."""
    rgba = image.convert("RGBA")
    red, green, blue, alpha = rgba.split()
    # The minimum RGB channel is a compact measure of whiteness: saturated
    # cyan/orange backgrounds stay low while neutral white symbols stay high.
    whiteness = ImageChops.darker(ImageChops.darker(red, green), blue)
    return whiteness, alpha


def light_mask(whiteness: Image.Image, alpha: Image.Image, threshold: int) -> Image.Image:
    """Extract near-white details while rejecting colored backgrounds."""
    span = 255 - threshold
    extracted = whiteness.point(
        lambda value: 0 if value <= threshold else round((value - threshold) * 255 / span)
    )
    return ImageChops.multiply(extracted, alpha)


def source_style(style: Style, settings: dict[str, Any]) -> Style:
    """Apply artwork-specific geometry and overlap settings to the selected style."""
    return style.with_overrides(**{key: settings[key] for key in SOURCE_STYLE_KEYS if key in settings})


def load_source_settings(source: Path, sources_root: Path) -> tuple[dict[str, Any], list[Path]]:
    """Read settings from parent folders, then from an optional file beside the source."""
    source_parent = source.resolve().parent
    root = sources_root.resolve()
    try:
        source_parent.relative_to(root)
    except ValueError:
        return {}, []

    directories: list[Path] = []
    current = source_parent
    while True:
        directories.append(current)
        if current == root:
            break
        current = current.parent

    settings: dict[str, Any] = {}
    paths: list[Path] = []
    candidates = [directory / SOURCE_SETTINGS_NAME for directory in reversed(directories)]
    candidates.append(source_parent / (source.name + SOURCE_SETTINGS_NAME))
    for path in candidates:
        if not path.exists():
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in {path}: {exc}") from exc
        if not isinstance(raw, dict):
            raise ValueError(f"Source settings must be a JSON object: {path}")
        unknown = sorted(set(raw) - {"mask_mode", "frame_mode"} - SOURCE_STYLE_KEYS)
        if unknown:
            raise ValueError(f"Unknown source setting(s) in {path}: {', '.join(unknown)}")
        for key in SOURCE_OFFSETS.intersection(raw):
            if type(raw[key]) is not int:
                raise ValueError(f"{key} must be an integer in {path}")
        for key in SOURCE_FRACTIONS.intersection(raw):
            if type(raw[key]) not in (int, float) or not 0 <= raw[key] <= 1:
                raise ValueError(f"{key} must be between 0 and 1 in {path}")
        settings.update(raw)
        paths.append(path)

    mask_mode = settings.get("mask_mode", "alpha")
    if mask_mode not in MASK_MODES:
        raise ValueError(
            f"Invalid mask_mode '{mask_mode}'. Choose from: {', '.join(sorted(MASK_MODES))}"
        )
    frame_mode = settings.get("frame_mode", "visible")
    if frame_mode not in FRAME_MODES:
        raise ValueError(
            f"Invalid frame_mode '{frame_mode}'. Choose from: {', '.join(sorted(FRAME_MODES))}"
        )
    icon_scale = settings.get("icon_scale")
    if icon_scale is not None and (
        isinstance(icon_scale, bool)
        or not isinstance(icon_scale, (int, float))
        or not 0 < icon_scale <= 1.5
    ):
        raise ValueError("Source setting icon_scale must be greater than 0 and at most 1.5")
    return settings, paths


def load_artwork(source: Path, canvas_size: int, svg_supersampling: float) -> Image.Image:
    """Decode the original once using the same raster dimensions for GUI and CLI."""
    suffix = source.suffix.lower()
    if not source.exists():
        raise FileNotFoundError(f"Source file not found: {source}")
    if suffix not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise RenderError(f"Unsupported source type '{suffix}'. Supported: {supported}")

    if suffix == ".svg":
        try:
            import cairosvg
        except ImportError as exc:
            raise RuntimeError(
                "SVG support requires CairoSVG. Install dependencies with "
                "'python -m pip install -r requirements.txt'."
            ) from exc
        raster_size = max(canvas_size, round(canvas_size * svg_supersampling))
        try:
            # Supplying only one target dimension lets CairoSVG preserve the
            # source aspect ratio. Normalization fits the result to our square.
            with source.open("rb") as stream:
                png_bytes = cairosvg.svg2png(file_obj=stream, output_width=raster_size)
            image = Image.open(io.BytesIO(png_bytes))
            image.load()
        except Exception as exc:
            raise RenderError(f"Could not render SVG '{source}': {exc}") from exc
    else:
        try:
            with Image.open(source) as opened:
                if opened.format in {"GIF", "WEBP"} and opened.is_animated:
                    raise RenderError("Use the animation renderer for multi-frame files.")
                opened.load()
                if opened.format in {"JPEG", "WEBP"}:
                    # Match Finder's orientation for both previews and exports.
                    ImageOps.exif_transpose(opened, in_place=True)
                image = opened.convert("RGBA") if opened.format == "GIF" else opened
        except RenderError:
            raise
        except Exception as exc:
            raise RenderError(f"Could not open {suffix[1:].upper()} '{source}': {exc}") from exc

    return image


def load_source_mask(
    source: Path,
    canvas_size: int,
    svg_supersampling: float,
    mask_mode: str = "alpha",
    light_mask_threshold: int = 200,
) -> Image.Image:
    """Load artwork as an 8-bit mask without changing its source file."""
    if mask_mode not in MASK_MODES:
        raise RenderError(
            f"Invalid mask mode '{mask_mode}'. Choose from: {', '.join(sorted(MASK_MODES))}"
        )
    image = load_artwork(source, canvas_size, svg_supersampling)
    if mask_mode == "auto":
        return auto_mask(image)
    if mask_mode == "light":
        return light_mask(*light_channels(image), light_mask_threshold)
    if _has_alpha(image):
        rgba = image.convert("RGBA")
        alpha = rgba.getchannel("A")
        # A fully opaque alpha channel carries no shape information. In that
        # case, use luminance so common black-on-white RGB icons remain useful.
        extrema = alpha.getextrema()
        if extrema == (255, 255):
            luminance = ImageOps.grayscale(rgba.convert("RGB"))
            if luminance.getextrema()[0] != luminance.getextrema()[1]:
                return _derive_opaque_mask(rgba)
        return alpha
    return _derive_opaque_mask(image)


def find_visible_bounds(mask: Image.Image, threshold: int = 1) -> tuple[int, int, int, int]:
    """Return the non-transparent bounds or raise for an empty image."""
    if mask.mode != "L":
        mask = mask.convert("L")
    visible = mask.point(lambda value: 255 if value > threshold else 0)
    bounds = visible.getbbox()
    if bounds is None:
        raise RenderError("Source artwork is completely transparent or empty")
    return bounds


def scaled_dimensions(width: int, height: int, max_extent: int) -> tuple[int, int]:
    """Fit dimensions into a square extent while preserving aspect ratio."""
    if width <= 0 or height <= 0 or max_extent <= 0:
        raise ValueError("width, height, and max_extent must be greater than zero")
    factor = max_extent / max(width, height)
    return max(1, round(width * factor)), max(1, round(height * factor))


@dataclass(frozen=True)
class Placement:
    """Offsets in key pixels, rotation in clockwise degrees about the shared centre."""
    x: int = 0
    y: int = 0
    angle: int = 0
    mirror: bool = False
    flip: bool = False


def normalize_mask(mask: Image.Image, style: Style, frame_mode: str = "visible",
                   placement: Placement = Placement()) -> Image.Image:
    if frame_mode not in FRAME_MODES:
        raise RenderError(
            f"Invalid frame mode '{frame_mode}'. Choose from: {', '.join(sorted(FRAME_MODES))}"
        )
    # Always validate the actual artwork, even when its original canvas is the
    # alignment frame. This prevents an empty source from producing a blank PNG.
    visible_bounds = find_visible_bounds(mask, style.mask_threshold)
    bounds = (0, 0, mask.width, mask.height) if frame_mode == "canvas" else visible_bounds
    return fit_mask(mask, style, bounds, placement)


def fit_mask(mask: Image.Image, style: Style, bounds: tuple[int, int, int, int],
             placement: Placement = Placement()) -> Image.Image:
    """Scale around a fixed frame, including empty frames in an animation."""
    cropped = mask.crop(bounds)
    max_extent = max(1, round(style.canvas_size * style.icon_scale))
    target_size = scaled_dimensions(cropped.width, cropped.height, max_extent)
    resized = cropped.resize(target_size, Image.Resampling.LANCZOS)
    if style.mask_contrast != 1:
        resized = ImageEnhance.Contrast(resized).enhance(style.mask_contrast)
    if style.mask_sharpen_radius > 0 and style.mask_sharpen_percent > 0:
        resized = resized.filter(
            ImageFilter.UnsharpMask(
                radius=style.mask_sharpen_radius,
                percent=style.mask_sharpen_percent,
                threshold=style.mask_sharpen_threshold,
            )
        )
    # Keep oversized artwork intact until after the move. An even amount of
    # padding preserves the exact pixel grid used by the unadjusted renderer.
    size = style.canvas_size
    extent = math.hypot(*resized.size) if placement.angle % 90 else max(resized.size)
    pad = max(0, math.ceil((extent - size) / 2))
    side = size + 2 * pad
    normalized = Image.new("L", (side, side), 0)
    normalized.paste(resized, ((side - resized.width) // 2, (side - resized.height) // 2))
    if placement.mirror:
        normalized = ImageOps.mirror(normalized)
    if placement.flip:
        normalized = ImageOps.flip(normalized)
    if placement.angle:
        # Pillow uses exact transposes for multiples of 90 on a square.
        normalized = normalized.rotate(-placement.angle, resample=Image.Resampling.BICUBIC)
    if pad or placement.x or placement.y:
        scale = size / style.streamdeck_size
        left = pad - round(placement.x * scale)
        top = pad - round(placement.y * scale)
        normalized = normalized.crop((left, top, left + size, top + size))
    return normalized


def _shift_mask(mask: Image.Image, x: int, y: int) -> Image.Image:
    shifted = Image.new("L", mask.size, 0)
    shifted.paste(mask, (x, y))
    return shifted


def _detail_masks(mask: Image.Image, style: Style) -> tuple[Image.Image, Image.Image]:
    """Find detached small marks at the scale of the hardware export."""
    size = style.streamdeck_size
    sample = mask.resize((size, size), Image.Resampling.BOX)
    remaining = {
        (i % size, i // size) for i, value in enumerate(sample.tobytes()) if value >= 128
    }
    limit = len(remaining) * style.detail_area_fraction
    selected = Image.new("L", sample.size)
    draw = ImageDraw.Draw(selected)
    while remaining:
        start = remaining.pop()
        component = [start]
        for x, y in component:
            for neighbor in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if neighbor in remaining:
                    remaining.remove(neighbor)
                    component.append(neighbor)
        if len(component) <= limit:
            draw.point(component, fill=255)

    # Include the partial-coverage pixels around the selected marks.
    selected = selected.filter(ImageFilter.MaxFilter(3)).resize(mask.size, Image.Resampling.BILINEAR)
    detail = ImageChops.multiply(mask, selected)
    return ImageChops.subtract(mask, detail), detail


def _channel_masks(mask: Image.Image, style: Style) -> tuple[Image.Image, Image.Image]:
    offsets = (
        (style.cyan_offset_x, style.cyan_offset_y),
        (style.magenta_offset_x, style.magenta_offset_y),
    )
    if style.detail_area_fraction == 0 or style.detail_offset_scale == 1:
        return _shift_mask(mask, *offsets[0]), _shift_mask(mask, *offsets[1])

    body, detail = _detail_masks(mask, style)
    factor = style.detail_offset_scale
    cyan, magenta = (
        ImageChops.add(
            _shift_mask(body, x, y),
            _shift_mask(detail, round(x * factor), round(y * factor)),
        )
        for x, y in offsets
    )
    return cyan, magenta


def _tighten_cutout_offsets(
    mask: Image.Image,
    cutouts: Image.Image,
    cyan_mask: Image.Image,
    magenta_mask: Image.Image,
    style: Style,
) -> tuple[Image.Image, Image.Image]:
    """Reduce separation near enclosed gaps to keep their outlines legible."""
    export_size = (style.streamdeck_size, style.streamdeck_size)
    sample = cutouts.resize(export_size, Image.Resampling.BOX)
    offsets = (
        (style.cyan_offset_x, style.cyan_offset_y),
        (style.magenta_offset_x, style.magenta_offset_y),
    )
    max_offset = max(abs(value) for pair in offsets for value in pair)
    reach = min(12, math.ceil(max_offset * style.streamdeck_size / style.canvas_size) + 2)
    region = sample.filter(ImageFilter.MaxFilter(2 * reach + 1))
    region = region.filter(ImageFilter.GaussianBlur(2)).resize(mask.size, Image.Resampling.BILINEAR)
    factor = style.interior_offset_scale
    cyan, magenta = (
        Image.composite(_shift_mask(mask, round(x * factor), round(y * factor)), channel, region)
        for (x, y), channel in zip(offsets, (cyan_mask, magenta_mask))
    )
    return cyan, magenta


def _scaled_alpha(mask: Image.Image, opacity: float) -> Image.Image:
    if opacity >= 1:
        return mask
    return mask.point(lambda value: round(value * opacity))


def _color_layer(size: tuple[int, int], color: str, mask: Image.Image, opacity: float) -> Image.Image:
    layer = Image.new("RGBA", size, color)
    layer.putalpha(_scaled_alpha(mask, opacity))
    return layer


def _interior_cutouts(mask: Image.Image) -> Image.Image:
    """Find negative space enclosed by the unshifted artwork."""
    binary = mask.point(lambda value: 255 if value >= 128 else 0)
    bounds = binary.getbbox()
    result = Image.new("L", mask.size)
    if bounds:
        cropped = binary.crop(bounds)
        result.paste(_enclosed_pixels(cropped.size, cropped.tobytes()), bounds)
    return result


_BLANK_RUN = re.compile(rb"\x00+")


@lru_cache(maxsize=12)
def _enclosed_pixels(size: tuple[int, int], pixels: bytes) -> Image.Image:
    """Fill exterior space one horizontal run at a time in a binary mask."""
    padded = ImageOps.expand(Image.frombytes("L", size, pixels), border=1)
    data = bytearray(padded.tobytes())
    stride = padded.width
    # The blank border connects all exterior edges. Search only directly above
    # and below a filled run, preserving Pillow's four-connected fill rule.
    seeds = [0]
    while seeds:
        pos = seeds.pop()
        if data[pos]:
            continue
        row = pos - pos % stride
        left = max(row, data.rfind(b"\xff", row, pos) + 1)
        right = data.find(b"\xff", pos, row + stride)
        if right == -1:
            right = row + stride
        data[left:right] = b"\xff" * (right - left)
        for offset in (-stride, stride):
            if 0 <= row + offset < len(data):
                seeds.extend(run.start() for run in _BLANK_RUN.finditer(data, left + offset, right + offset))
    filled = Image.frombytes("L", padded.size, bytes(data))
    return ImageOps.invert(ImageOps.crop(filled, 1))


@lru_cache(maxsize=16)
def _radial_background(
    size: int,
    edge_color: str,
    center_color: str,
    center_x: float,
    center_y: float,
    curve: float,
    opacity: float,
) -> Image.Image:
    """Create the off-center plum-to-black gradient measured from the PSD."""
    edge = ImageColor.getrgb(edge_color)
    center = ImageColor.getrgb(center_color)
    cx = (size - 1) * center_x
    cy = (size - 1) * center_y
    max_distance = max(
        math.hypot(x - cx, y - cy)
        for x, y in ((0, 0), (size - 1, 0), (0, size - 1), (size - 1, size - 1))
    )
    pixels: list[tuple[int, int, int, int]] = []
    for y in range(size):
        for x in range(size):
            distance = min(1.0, math.hypot(x - cx, y - cy) / max_distance)
            weight = ((1.0 - distance) ** curve) * opacity
            pixels.append(
                (
                    round(edge[0] + (center[0] - edge[0]) * weight),
                    round(edge[1] + (center[1] - edge[1]) * weight),
                    round(edge[2] + (center[2] - edge[2]) * weight),
                    255,
                )
            )
    background = Image.new("RGBA", (size, size))
    background.putdata(pixels)
    return background


@lru_cache(maxsize=16)
def _lit_background(
    size: int, base: str, glows: tuple[BackgroundGlow, ...], opacity: float
) -> Image.Image:
    """Build reusable background lighting independently of the icon mask."""
    background = Image.new("RGB", (size, size), base)
    if opacity == 0:
        return background.convert("RGBA")

    def axis(center: float, spread: float) -> Image.Image:
        weights = bytes(
            round(255 * math.exp(-0.5 * ((p / max(1, size - 1) - center) / spread) ** 2))
            for p in range(size)
        )
        return Image.frombytes("L", (size, 1), weights).resize((size, size))

    for glow in glows:
        falloff = ImageChops.multiply(
            axis(glow.x, glow.spread),
            axis(glow.y, glow.spread).transpose(Image.Transpose.TRANSPOSE),
        )
        light = ImageOps.colorize(_scaled_alpha(falloff, opacity), "black", glow.color)
        background = ImageChops.add(background, light)
    return background.convert("RGBA")


def _foreground_layer(mask: Image.Image, style: Style) -> Image.Image:
    if style.foreground_end is None:
        return _color_layer(mask.size, style.foreground, mask, style.foreground_opacity)

    vertical = Image.linear_gradient("L").resize(mask.size)
    horizontal = vertical.transpose(Image.Transpose.TRANSPOSE)
    diagonal = ImageChops.add(vertical, horizontal, scale=2)
    # Reach both tints within the central portion where the symbol sits.
    gradient = diagonal.point(lambda value: max(0, min(255, (value - 64) * 2)))
    layer = ImageOps.colorize(gradient, style.foreground, style.foreground_end).convert("RGBA")
    layer.putalpha(_scaled_alpha(mask, style.foreground_opacity))
    return layer


def _blend_channels(
    canvas: Image.Image, cyan_mask: Image.Image, magenta_mask: Image.Image, style: Style
) -> Image.Image:
    """Interpolate four colors from the coverage of the two channels."""
    cyan_mask = _scaled_alpha(cyan_mask, style.color_layer_opacity)
    magenta_mask = _scaled_alpha(magenta_mask, style.color_layer_opacity)
    cyan = Image.new("RGBA", canvas.size, style.cyan)
    magenta = Image.new("RGBA", canvas.size, style.magenta)
    solid = Image.new("L", canvas.size, 255)
    pale = Image.alpha_composite(magenta, _foreground_layer(solid, style))

    # Each mask has its own coverage. The pale tint's contribution is their
    # product, so zero coverage from either channel leaves only the other color.
    cyan_present = Image.composite(pale, cyan, magenta_mask)
    cyan_absent = Image.composite(magenta, canvas, magenta_mask)
    return Image.composite(cyan_present, cyan_absent, cyan_mask)


def composite_anaglyph(mask: Image.Image, style: Style, glow: bool = True) -> Image.Image:
    """Composite crisp color separation over a softly lit tile."""
    size = (style.canvas_size, style.canvas_size)
    if style.background_glows:
        canvas = _lit_background(
            style.canvas_size, style.background, style.background_glows, style.vignette_opacity
        ).copy()
    else:
        canvas = _radial_background(
            style.canvas_size,
            style.background,
            style.background_center,
            style.vignette_center_x,
            style.vignette_center_y,
            style.vignette_curve,
            style.vignette_opacity,
        ).copy()
    cyan_mask, magenta_mask = _channel_masks(mask, style)
    cutouts = None
    if style.interior_color_opacity < 1 or style.interior_offset_scale < 1:
        cutouts = _interior_cutouts(mask)
        if style.interior_offset_scale < 1 and cutouts.getbbox():
            cyan_mask, magenta_mask = _tighten_cutout_offsets(
                mask, cutouts, cyan_mask, magenta_mask, style
            )

    if glow:
        # A broad, low-opacity wash survives Stream Deck downscaling and gives
        # the black tile the softly lit center seen in the visual reference.
        if style.ambient_glow_radius > 0 and style.ambient_glow_opacity > 0:
            cyan_ambient = cyan_mask.filter(ImageFilter.GaussianBlur(style.ambient_glow_radius))
            magenta_ambient = magenta_mask.filter(
                ImageFilter.GaussianBlur(style.ambient_glow_radius)
            )
            canvas.alpha_composite(
                _color_layer(size, style.cyan, cyan_ambient, style.ambient_glow_opacity)
            )
            canvas.alpha_composite(
                _color_layer(size, style.magenta, magenta_ambient, style.ambient_glow_opacity)
            )
        if style.glow_radius > 0 and style.glow_opacity > 0:
            cyan_glow = cyan_mask.filter(ImageFilter.GaussianBlur(style.glow_radius))
            magenta_glow = magenta_mask.filter(ImageFilter.GaussianBlur(style.glow_radius))
            canvas.alpha_composite(
                _color_layer(size, style.cyan, cyan_glow, style.glow_opacity)
            )
            canvas.alpha_composite(
                _color_layer(size, style.magenta, magenta_glow, style.glow_opacity)
            )
    if cutouts is not None and style.interior_color_opacity < 1:
        # Preserve legibility in small cutouts while leaving the outer color
        # separation full strength.
        visibility = ImageOps.invert(_scaled_alpha(cutouts, 1 - style.interior_color_opacity))
        cyan_mask = ImageChops.multiply(cyan_mask, visibility)
        magenta_mask = ImageChops.multiply(magenta_mask, visibility)

    if style.color_overlap_opacity < 1:
        # A gap can be lit by both shifted copies even when the artwork is
        # open. Suppress that overlap without reducing the single-color rims.
        overlap = ImageChops.multiply(cyan_mask, magenta_mask)
        overlap = ImageChops.multiply(overlap, ImageOps.invert(mask))
        visibility = ImageOps.invert(_scaled_alpha(overlap, 1 - style.color_overlap_opacity))
        cyan_mask = ImageChops.multiply(cyan_mask, visibility)
        magenta_mask = ImageChops.multiply(magenta_mask, visibility)

    if glow and style.center_glow_radius > 0 and style.center_glow_opacity > 0:
        center = mask
        if style.foreground_mode == "overlap":
            center = ImageChops.multiply(cyan_mask, magenta_mask)
            center = _scaled_alpha(center, style.color_layer_opacity ** 2)
        center_glow = center.filter(ImageFilter.GaussianBlur(style.center_glow_radius))
        if style.foreground_mode == "overlap":
            center_glow = ImageChops.multiply(center_glow, center)
        canvas.alpha_composite(
            _color_layer(size, style.foreground, center_glow, style.center_glow_opacity)
        )

    if style.foreground_mode == "overlap":
        return _blend_channels(canvas, cyan_mask, magenta_mask, style).convert("RGB")

    canvas.alpha_composite(
        _color_layer(size, style.cyan, cyan_mask, style.color_layer_opacity)
    )
    canvas.alpha_composite(
        _color_layer(size, style.magenta, magenta_mask, style.color_layer_opacity)
    )
    canvas.alpha_composite(_foreground_layer(mask, style))
    return canvas.convert("RGB")


def optimize_for_streamdeck(master: Image.Image, style: Style) -> Image.Image:
    """Downsample the master ourselves so hardware receives a crisp 128px asset."""
    optimized = master.convert("RGB").resize(
        (style.streamdeck_size, style.streamdeck_size), Image.Resampling.LANCZOS
    )
    if style.streamdeck_sharpen_radius > 0 and style.streamdeck_sharpen_percent > 0:
        optimized = optimized.filter(
            ImageFilter.UnsharpMask(
                radius=style.streamdeck_sharpen_radius,
                percent=style.streamdeck_sharpen_percent,
                threshold=style.streamdeck_sharpen_threshold,
            )
        )
    return optimized


def render_icon(
    source: Path,
    output: Path,
    style: Style,
    glow: bool = True,
    mask_mode: str = "alpha",
    frame_mode: str = "visible",
    streamdeck_output: Path | None = None,
) -> Path:
    from . import animation

    if any(target and target.resolve() == source.resolve() for target in (output, streamdeck_output)):
        raise RenderError("Choose an output path separate from the source file.")
    if animation.animated(source):
        return animation.render(source, output, style, glow, mask_mode, frame_mode, streamdeck_output)
    mask = load_source_mask(
        source,
        style.canvas_size,
        style.svg_supersampling,
        mask_mode=mask_mode,
        light_mask_threshold=style.light_mask_threshold,
    )
    normalized = normalize_mask(mask, style, frame_mode=frame_mode)
    result = composite_anaglyph(normalized, style, glow=glow)
    output.parent.mkdir(parents=True, exist_ok=True)
    result.save(output, format="PNG", optimize=True)
    if streamdeck_output is not None:
        streamdeck_output.parent.mkdir(parents=True, exist_ok=True)
        optimize_for_streamdeck(result, style).save(
            streamdeck_output, format="PNG", optimize=True
        )
    return output


def map_output_path(source: Path, project_root: Path, output_root: Path | None = None) -> Path:
    """Preserve subfolders, using GIF for animation and PNG for stills."""
    from . import animation

    project_root = project_root.resolve()
    source = source.resolve()
    sources_root = project_root / "sources"
    destination_root = output_root.resolve() if output_root else project_root / "icons"
    try:
        relative = source.relative_to(sources_root)
    except ValueError:
        relative = Path(source.name)
    return (destination_root / relative).with_suffix(".gif" if animation.animated(source) else ".png")


def files_differ(first: Path, second: Path) -> bool:
    """Useful in future tests/diagnostics without importing shell utilities."""
    return ImageChops.difference(Image.open(first), Image.open(second)).getbbox() is not None
