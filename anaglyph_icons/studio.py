"""Local JSON-lines worker for the Mac editor. No server or network involved."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import sys
from collections import OrderedDict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageEnhance, ImageOps

from . import animation, core

ROOT = (Path(sys.executable).parent.parent / "Resources"
        if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1])
STYLE = core.load_style(ROOT / "style.json")


@dataclass(frozen=True)
class Source:
    path: Path
    modified: int
    size: int

    @classmethod
    def open(cls, name: str) -> "Source":
        path = Path(name).resolve(strict=True)
        if path.suffix.lower() not in core.SUPPORTED_EXTENSIONS or not path.is_file():
            raise ValueError("Choose a PNG, SVG, JPEG, GIF or WebP file.")
        stat = path.stat()
        return cls(path, stat.st_mtime_ns, stat.st_size)


def png(image: Image.Image) -> str:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", compress_level=3)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


# Round-robin batches need more than two small clips in cache. Bound the
# decoded pixel cost rather than continually decoding every frame of a batch.
_clips: OrderedDict[Source, animation.Clip] = OrderedDict()


@lru_cache(maxsize=256)
def is_motion(source: Source) -> bool:
    return animation.animated(source.path)


def clip_for(source: Source) -> animation.Clip | None:
    if not is_motion(source):
        return None
    if source in _clips:
        _clips.move_to_end(source)
        return _clips[source]
    clip = animation.decode(source.path, STYLE.canvas_size)
    _clips[source] = clip
    while sum(c.frames[0].width * c.frames[0].height * len(c.frames)
              for c in _clips.values()) > animation.MAX_PIXELS * 2:
        _clips.popitem(last=False)
    return clip


_mask_cache: OrderedDict[tuple, animation.Cutouts] = OrderedDict()


def clip_masks(source: Source, mode: str, threshold: int, invert: bool) -> animation.Cutouts:
    key = (source, mode, threshold, invert)
    if key in _mask_cache:
        _mask_cache.move_to_end(key)
        return _mask_cache[key]
    result = animation.cutouts(clip_for(source), mode, threshold, invert, STYLE.mask_threshold)
    _mask_cache[key] = result
    while sum(c.masks[0].width * c.masks[0].height * len(c.masks)
              for c in _mask_cache.values()) > animation.MAX_PIXELS * 3:
        _mask_cache.popitem(last=False)
    return result


def inspect_source(source: Source) -> dict:
    settings, _ = core.load_source_settings(source.path, ROOT / "sources")
    style = core.source_style(STYLE, settings)
    clip = clip_for(source)
    original = clip.frames[0].copy() if clip else core.load_artwork(
        source.path, style.canvas_size, style.svg_supersampling
    )
    original.thumbnail((384, 384), Image.Resampling.LANCZOS)
    with source.path.open("rb") as stream:
        identity = hashlib.file_digest(stream, "sha256").hexdigest()
    dx = style.magenta_offset_x - style.cyan_offset_x
    defaults = {
        "mode": settings.get("mask_mode", "auto"),
        "canvas": settings.get("frame_mode") == "canvas",
        "size": round(style.icon_scale * 100, 2),
        "split": dx * style.streamdeck_size / style.canvas_size,
        "brightness": 100,
        "vignette": style.vignette_opacity * 100,
        "detail": style.detail_offset_scale * 100,
        "overlap": style.color_overlap_opacity * 100,
        "threshold": style.light_mask_threshold,
        "glow": style.glow_opacity > 0,
        "protect": True,
        "invert": False,
    }
    result = {"original": png(original.convert("RGBA")), "identity": identity, "defaults": defaults}
    if clip:
        result.update(durations=clip.durations, plays=clip.plays)
    return result


@lru_cache(maxsize=2)
def light_channels(source: Source) -> tuple[Image.Image, Image.Image]:
    image = core.load_artwork(source.path, STYLE.canvas_size, STYLE.svg_supersampling)
    return core.light_channels(image)


@lru_cache(maxsize=32)
def source_mask(source: Source, mode: str) -> Image.Image:
    return core.load_source_mask(
        source.path, STYLE.canvas_size, STYLE.svg_supersampling, mode
    )


def render(source: Source, controls: dict, preview_only: bool = False, frame: int = 0) -> dict:
    settings, _ = core.load_source_settings(source.path, ROOT / "sources")
    base = core.source_style(STYLE, settings)
    # Keep the original direction and center of the color pair when changing
    # separation. A zero split collapses both channels onto the same mask.
    span = controls["split"] * base.canvas_size / base.streamdeck_size
    offsets = {}
    original = base.magenta_offset_x - base.cyan_offset_x
    for axis in ("x", "y"):
        left = getattr(base, "cyan_offset_" + axis)
        right = getattr(base, "magenta_offset_" + axis)
        delta = (right - left) * span / original if original else span
        offsets["cyan_offset_" + axis] = round((left + right - delta) / 2)
        offsets["magenta_offset_" + axis] = round((left + right + delta) / 2)
    if span == original:
        offsets = {}
    style = base.with_overrides(
        **offsets,
        icon_scale=controls["size"] / 100,
        vignette_opacity=controls["vignette"] / 100,
        color_overlap_opacity=controls["overlap"] / 100,
        detail_offset_scale=controls["detail"] / 100,
        interior_color_opacity=base.interior_color_opacity if controls["protect"] else 1,
        interior_offset_scale=base.interior_offset_scale if controls["protect"] else 1,
        glow_radius=base.glow_radius or 10,
        glow_opacity=base.glow_opacity or 0.28,
    )
    mode = controls["mode"]
    placement = core.Placement(**(controls.get("placement") or {}))
    clip = clip_for(source)
    if clip:
        threshold = int(controls["threshold"]) if mode == "light" else 0
        masks = clip_masks(source, mode, threshold, controls["invert"])
        normalized = masks.normalized(frame, style, controls["canvas"], placement)
    else:
        if mode == "light":
            mask = core.light_mask(*light_channels(source), int(controls["threshold"]))
        else:
            mask = source_mask(source, mode)
        if controls["invert"]:
            mask = ImageOps.invert(mask)
        if not mask.getbbox():
            raise ValueError("No detail found. Try another mode or lower the white threshold.")
        normalized = core.normalize_mask(mask, style, "canvas" if controls["canvas"] else "visible", placement)
    master = core.composite_anaglyph(normalized, style, glow=controls["glow"])
    if controls["brightness"] != 100:
        master = ImageEnhance.Brightness(master).enhance(controls["brightness"] / 100)
    deck = core.optimize_for_streamdeck(master, style)
    result = {"deck": png(deck)}
    if not preview_only:
        if clip:
            original = clip.frames[frame].copy()
            original.thumbnail((128, 128), Image.Resampling.LANCZOS)
            result["original"] = png(original)
        result.update(
            master=png(master), mask=png(normalized),
            small=png(deck.resize((72, 72), Image.Resampling.LANCZOS)),
        )
    return result


def handle(request: dict) -> dict:
    if request["operation"] == "encode":
        # Encode precisely the rendered frames held by the editor, even if the
        # input file changed or moved since the user previewed the animation.
        def images():
            for data in request["frames"]:
                with Image.open(io.BytesIO(base64.b64decode(data))) as image:
                    yield image.convert("RGB")
        encoded = animation.gif(images(), request["durations"], request["plays"])
        return {"gif": base64.b64encode(encoded).decode("ascii")}
    source = Source.open(request["path"])
    if request["operation"] == "inspect":
        return inspect_source(source)
    if request["operation"] in ("render", "thumbnail"):
        return render(source, request["controls"], request["operation"] == "thumbnail", request.get("frame", 0))
    raise ValueError("Unknown render request.")


def main() -> None:
    for line in sys.stdin:
        try:
            response = handle(json.loads(line))
        except Exception as exc:
            # One bad input must not stop the rest of a batch.
            response = {"error": str(exc)}
        print(json.dumps(response, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
