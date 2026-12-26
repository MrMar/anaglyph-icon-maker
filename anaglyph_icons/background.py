"""Estimate a foreground mask from an icon's transparency and edge colors."""

from __future__ import annotations

from collections import Counter

from PIL import Image, ImageChops, ImageFilter, ImageOps, ImageStat

Color = tuple[int, int, int]


def _edge_palette(tile: Image.Image) -> list[Color]:
    # Sample just inside the opacity boundary. This follows round badges as
    # well as rectangular backgrounds and avoids their antialiased fringe.
    sample = tile.copy()
    sample.thumbnail((96, 96))
    opaque = sample.getchannel("A").point(lambda x: 255 if x >= 238 else 0)
    inset = min(2, min(sample.size) // 12)
    padded = ImageOps.expand(opaque, inset + 1)
    inner = padded.filter(ImageFilter.MinFilter(2 * inset + 1)) if inset else padded
    ring = ImageChops.subtract(inner, inner.filter(ImageFilter.MinFilter(3)))
    ring = ImageOps.crop(ring, inset + 1)
    if not ring.getbbox():
        ring = opaque

    # Group similar tones so a gradient contributes multiple background
    # colors while isolated pixels touching the edge have little influence.
    bins: Counter[Color] = Counter()
    pixels = sample.load()
    for i, take in enumerate(ring.tobytes()):
        if take:
            r, g, b, _ = pixels[i % sample.width, i // sample.width]
            bins[(r // 16, g // 16, b // 16)] += 1
    minimum = sum(bins.values()) * 0.018
    return [
        (16 * r + 8, 16 * g + 8, 16 * b + 8)
        for (r, g, b), count in bins.most_common(16) if count >= minimum
    ]


def _distance(rgb: Image.Image, palette: list[Color]) -> Image.Image:
    """Closest background color, measured by the largest channel difference."""
    distance = Image.new("L", rgb.size, 255)
    for color in palette:
        delta = ImageChops.difference(rgb, Image.new("RGB", rgb.size, color))
        red, green, blue = delta.split()
        largest = ImageChops.lighter(red, ImageChops.lighter(green, blue))
        distance = ImageChops.darker(distance, largest)
    return distance


def _ramp(channel: Image.Image, low: float, high: float) -> Image.Image:
    return channel.point(lambda value: (value - low) * 255 / (high - low))


def _foreground(rgb: Image.Image, alpha: Image.Image, palette: list[Color]) -> Image.Image:
    visible = alpha.point(lambda n: 255 if n > 220 else 0)
    gray = rgb.convert("L")
    if (alpha.getextrema()[0] > 245 and len(palette) > 8
            and all(max(ch) - min(ch) > 96 for ch in zip(*palette))):
        # A photograph with highly variable borders has no stable backdrop.
        # Retain its tonal structure instead of extracting scattered fragments.
        return ImageOps.autocontrast(gray, cutoff=2)

    distance = _distance(rgb, palette)
    hist = distance.histogram(visible)
    total = sum(hist)
    # Estimate foreground contrast without letting a few outliers set it.
    count = 0
    for peak in range(255, -1, -1):
        count += hist[peak]
        if count > total * 0.008:
            break
    if peak < 28:
        return Image.new("L", rgb.size, 255)

    red, green, blue = rgb.split()
    if max(max(c) for c in palette) < 45:
        # A previously styled image can have two displaced silhouettes.
        # Green captures the cyan copy plus the pale overlap, without the
        # second magenta outline that would thicken the mark on re-render.
        cyan = ImageChops.subtract(ImageChops.darker(green, blue), red)
        pink = ImageChops.subtract(ImageChops.darker(red, blue), green)
        pale = ImageChops.darker(red, ImageChops.darker(green, blue))
        if (min(sum(c.histogram(visible)[42:]) for c in (cyan, pink)) > total * 0.005
                and sum(pale.histogram(visible)[130:]) > total * 0.003):
            return _ramp(green, 84, 157)

    if alpha.getextrema()[0] < 100:
        # A white glyph on a colored badge can be much lighter than its
        # edge, even when the background itself varies significantly.
        white = ImageChops.darker(red, ImageChops.darker(green, blue))
        if (min(max(c) - min(c) for c in palette) > 24
                and sum(white.histogram(visible)[247:]) > total * 0.04):
            # Keep strongly contrasting colored details inside the badge.
            detail = _ramp(distance, max(24, peak * 0.35), max(32, peak * 0.7))
            interior = ImageOps.expand(visible, 2).filter(ImageFilter.MinFilter(5))
            detail = ImageChops.multiply(detail, ImageOps.crop(interior, 2))
            return ImageChops.lighter(_ramp(white, 214, 250), detail)
        if len(palette) > 10 and peak < 100:
            # Shaded, metallic frames often contain the entire gray range.
            return _ramp(gray, 60, 150)

    if len(palette) == 1:
        bg = palette[0]
        luminance = gray.histogram(visible)
        if min(bg) > 155 and max(bg) < 235 and max(bg) - min(bg) <= 24:
            # A pale gray canvas may hold dark controls or light paper.
            if sum(luminance[:90]) > total * 0.05:
                return _ramp(ImageOps.invert(gray), 120, 207)
            return _ramp(distance, 16, 51)
        if (max(bg) - min(bg) > 85 and sum(luminance[:30]) > total * 0.003
                and sum(luminance[210:]) > total * 0.05 and min(bg) > 40):
            # Keep dark details cut into a lighter multicolor foreground.
            return ImageChops.darker(_ramp(distance, 14, 46), _ramp(gray, 25, 100))

    mask = _ramp(distance, max(13, peak * 0.28), peak * 0.70)
    if max(min(c) for c in palette) < 190:
        # A saturated accent may have greater contrast than a white glyph.
        white = ImageChops.darker(red, ImageChops.darker(green, blue))
        mask = ImageChops.lighter(mask, _ramp(white, 210, 252))
    return mask


def auto_mask(image: Image.Image) -> Image.Image:
    """Separate an icon without changing its source dimensions or frame."""
    rgba = image.convert("RGBA")
    alpha = rgba.getchannel("A")
    bounds = alpha.point(lambda n: 255 if n > 128 else 0).getbbox()
    # Sparse artwork on transparency already has a usable silhouette.
    if not bounds or ImageStat.Stat(alpha.crop(bounds)).mean[0] < 180:
        return alpha
    palette = _edge_palette(rgba.crop(bounds))
    if not palette:
        return alpha
    mask = ImageChops.multiply(_foreground(rgba.convert("RGB"), alpha, palette), alpha)
    return mask if mask.getbbox() else alpha

def motion_masks(frames: list[Image.Image], alpha: list[Image.Image]) -> list[Image.Image]:
    """Lock the edge colors and contrast across frames, including fade-outs."""
    # When a glyph moves on clear space, its edges belong to the glyph. Only
    # strip a translucent badge if the opaque shape stays fixed and dense.
    transparent = any(a.getextrema()[0] < 238 for a in alpha)
    samples = frames
    if transparent:
        bounds = alpha[0].getbbox()
        if (not bounds or ImageStat.Stat(alpha[0].crop(bounds)).mean[0] < 180
                or any(ImageChops.difference(a, alpha[0]).getbbox() for a in alpha[1:])):
            return alpha
        samples = (frame.crop(bounds) for frame in frames)

    colors = Counter(color for frame in samples for color in _edge_palette(frame))
    if not colors:
        return alpha
    palette = [color for color, count in colors.most_common(16) if count * 2 >= len(frames)]
    if not palette:
        palette = [colors.most_common(1)[0][0]]
    distances = []
    peak = 0
    for frame, opacity in zip(frames, alpha):
        distance = _distance(frame.convert("RGB"), palette)
        distances.append(distance)
        histogram = distance.histogram(opacity)
        # One consistent ramp keeps a fading symbol from popping back to full
        # brightness and keeps a plain background blank between flashes.
        count = 0
        minimum = sum(histogram) * 0.001
        for value in range(255, peak, -1):
            count += histogram[value]
            if count > minimum:
                peak = value
                break
    if peak < 24:
        return alpha if transparent else [frame.convert("L") for frame in frames]
    low, high = max(13, peak * 0.18), peak * 0.82
    return [ImageChops.multiply(_ramp(distance, low, high), opacity)
            for distance, opacity in zip(distances, alpha)]
