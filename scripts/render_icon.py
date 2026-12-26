#!/usr/bin/env python3
"""Render one SVG, PNG, JPEG, GIF or WebP as an anaglyph Stream Deck icon."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from anaglyph_icons.core import (
    MASK_MODES,
    FRAME_MODES,
    RenderError,
    load_source_settings,
    load_style,
    map_output_path,
    render_icon,
    source_style,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Source .svg, .png, .jpg, .jpeg, .gif or .webp file")
    parser.add_argument("--output", type=Path, help="Explicit output PNG or animated GIF path")
    parser.add_argument(
        "--streamdeck-output", type=Path, help="Explicit optimized Stream Deck PNG or animated GIF path"
    )
    parser.add_argument(
        "--no-streamdeck-export",
        action="store_true",
        help="Do not create the optimized 128px companion export",
    )
    parser.add_argument("--style", type=Path, default=PROJECT_ROOT / "style.json")
    parser.add_argument("--scale", type=float, help="Override icon_scale for this render")
    parser.add_argument("--cyan-offset-x", type=int)
    parser.add_argument("--cyan-offset-y", type=int)
    parser.add_argument("--magenta-offset-x", type=int)
    parser.add_argument("--magenta-offset-y", type=int)
    parser.add_argument("--no-glow", action="store_true", help="Disable glow around the artwork")
    parser.add_argument(
        "--mask-mode",
        choices=sorted(MASK_MODES),
        help="Choose alpha, near-white detail (light), or background separation (auto)",
    )
    parser.add_argument(
        "--frame-mode",
        choices=sorted(FRAME_MODES),
        help="Use visible artwork or the original canvas as the alignment frame",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        source = args.source.expanduser()
        source_settings, _ = load_source_settings(source, PROJECT_ROOT / "sources")
        style = source_style(load_style(args.style), source_settings).with_overrides(
            icon_scale=args.scale,
            cyan_offset_x=args.cyan_offset_x,
            cyan_offset_y=args.cyan_offset_y,
            magenta_offset_x=args.magenta_offset_x,
            magenta_offset_y=args.magenta_offset_y,
        )
        mask_mode = args.mask_mode or source_settings.get("mask_mode", "alpha")
        frame_mode = args.frame_mode or source_settings.get("frame_mode", "visible")
        output = args.output.expanduser() if args.output else map_output_path(source, PROJECT_ROOT)
        streamdeck_output = None
        if not args.no_streamdeck_export:
            streamdeck_output = (
                args.streamdeck_output.expanduser()
                if args.streamdeck_output
                else map_output_path(source, PROJECT_ROOT, PROJECT_ROOT / "streamdeck")
            )
        render_icon(
            source,
            output,
            style,
            glow=not args.no_glow,
            mask_mode=mask_mode,
            frame_mode=frame_mode,
            streamdeck_output=streamdeck_output,
        )
    except (FileNotFoundError, RenderError, RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Rendered {source} -> {output}")
    if streamdeck_output is not None:
        print(f"Optimized Stream Deck export -> {streamdeck_output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
