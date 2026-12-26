#!/usr/bin/env python3
"""Build a uniform visual review sheet from generated icons."""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--icons-dir", type=Path, default=PROJECT_ROOT / "streamdeck")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "previews" / "contact-sheet.png")
    parser.add_argument("--columns", type=int, default=5)
    parser.add_argument("--tile-size", type=int, default=180)
    parser.add_argument("--no-labels", action="store_true")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.columns <= 0 or args.tile_size < 80:
        print("Error: --columns must be positive and --tile-size must be at least 80", file=sys.stderr)
        return 1
    icons_dir = args.icons_dir.expanduser().resolve()
    files = sorted(path for path in icons_dir.rglob("*") if path.is_file() and path.suffix.lower() in {".png", ".gif"})
    if not files:
        print(f"Error: No PNG or GIF icons found under {icons_dir}", file=sys.stderr)
        return 1

    label_height = 34 if not args.no_labels else 0
    tile_height = args.tile_size + label_height
    rows = math.ceil(len(files) / args.columns)
    padding = 24
    sheet = Image.new(
        "RGB",
        (padding * 2 + args.columns * args.tile_size, padding * 2 + rows * tile_height),
        "#25282A",
    )
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()
    icon_extent = round(args.tile_size * 0.76)

    for index, path in enumerate(files):
        row, column = divmod(index, args.columns)
        tile_x = padding + column * args.tile_size
        tile_y = padding + row * tile_height
        with Image.open(path) as source:
            icon = source.convert("RGB")
        icon.thumbnail((icon_extent, icon_extent), Image.Resampling.LANCZOS)
        image_x = tile_x + (args.tile_size - icon.width) // 2
        image_y = tile_y + (args.tile_size - icon.height) // 2
        sheet.paste(icon, (image_x, image_y))
        if not args.no_labels:
            label = str(path.relative_to(icons_dir).with_suffix(""))
            max_chars = max(8, args.tile_size // 7)
            if len(label) > max_chars:
                label = "…" + label[-(max_chars - 1) :]
            bounds = draw.textbbox((0, 0), label, font=font)
            text_width = bounds[2] - bounds[0]
            draw.text(
                (tile_x + (args.tile_size - text_width) // 2, tile_y + args.tile_size + 7),
                label,
                fill="#D7D8CA",
                font=font,
            )

    output = args.output.expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output, format="PNG", optimize=True)
    print(f"Created {output} with {len(files)} icon(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
