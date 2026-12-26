#!/usr/bin/env python3
"""Recursively render supported artwork under sources/."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from anaglyph_icons.core import (
    MASK_MODES,
    SUPPORTED_EXTENSIONS,
    RenderError,
    load_source_settings,
    load_style,
    map_output_path,
    render_icon,
    source_style,
)


def is_fresh(
    output: Path, source: Path, style_path: Path, extra_dependencies: list[Path] | None = None
) -> bool:
    if not output.exists():
        return False
    output_time = output.stat().st_mtime
    dependencies = [source, style_path, *(extra_dependencies or [])]
    return all(output_time >= dependency.stat().st_mtime for dependency in dependencies)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_dir", nargs="?", type=Path, default=PROJECT_ROOT / "sources")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "icons")
    parser.add_argument(
        "--streamdeck-dir", type=Path, default=PROJECT_ROOT / "streamdeck"
    )
    parser.add_argument("--style", type=Path, default=PROJECT_ROOT / "style.json")
    parser.add_argument(
        "--mask-mode", choices=sorted(MASK_MODES),
        help="Rebuild using this mask mode in place of folder and file settings",
    )
    parser.add_argument("--force", action="store_true", help="Render even when outputs are current")
    parser.add_argument("--no-glow", action="store_true", help="Disable glow around the artwork")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        style = load_style(args.style)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    source_dir = args.source_dir.expanduser().resolve()
    if not source_dir.is_dir():
        print(f"Error: Source directory not found: {source_dir}", file=sys.stderr)
        return 1

    sources = sorted(
        path for path in source_dir.rglob("*") if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    )
    rendered = skipped = failed = 0
    for source in sources:
        output = map_output_path(source, PROJECT_ROOT, args.output_dir)
        streamdeck_output = map_output_path(source, PROJECT_ROOT, args.streamdeck_dir)
        try:
            source_settings, settings_paths = load_source_settings(
                source, PROJECT_ROOT / "sources"
            )
        except ValueError as exc:
            print(f"FAILED   {source}: {exc}", file=sys.stderr)
            failed += 1
            continue
        if (
            not args.force
            and args.mask_mode is None
            and is_fresh(output, source, args.style, settings_paths)
            and is_fresh(streamdeck_output, source, args.style, settings_paths)
        ):
            print(f"Current  {source.relative_to(source_dir)}")
            skipped += 1
            continue
        try:
            render_icon(
                source,
                output,
                source_style(style, source_settings),
                glow=not args.no_glow,
                mask_mode=args.mask_mode or source_settings.get("mask_mode", "alpha"),
                frame_mode=source_settings.get("frame_mode", "visible"),
                streamdeck_output=streamdeck_output,
            )
            print(f"Rendered {source.relative_to(source_dir)} -> {output.relative_to(args.output_dir.resolve())}")
            rendered += 1
        except (FileNotFoundError, RenderError, RuntimeError, ValueError) as exc:
            print(f"FAILED   {source}: {exc}", file=sys.stderr)
            failed += 1

    print(f"Done: {rendered} rendered, {skipped} current, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
