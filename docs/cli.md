# Command-line rendering

After the [first build](../README.md#try-it-on-macos), open Terminal in the project folder and activate the Python environment.

```bash
source .venv/bin/activate
export DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib:/usr/local/lib:/usr/lib
```

## One icon

```bash
python scripts/render_icon.py sources/examples/bolt.svg
```

Look for the 512 px master in `icons/examples/bolt.png` and the 128 px key in `streamdeck/examples/bolt.png`. Animated GIF or WebP inputs produce GIFs at both sizes. Use separate input and output folders. Repeat renders can replace previous outputs.

To change the scale for just this render and compare the results, set both output paths.

```bash
python scripts/render_icon.py sources/examples/bolt.svg --scale 0.75 \
  --output previews/small-master.png --streamdeck-output previews/small-key.png
```

## Batch processing

Put artwork in a folder such as `sources/mine/`. The batch renderer mirrors the directory structure in both output folders. It checks timestamps on the source, style and settings before skipping an existing output. Use `--force` to rebuild everything after removing a settings file or changing the renderer.

```bash
python scripts/render_folder.py
python scripts/make_contact_sheet.py --columns 4 --tile-size 150
```

Open `previews/contact-sheet.png` to compare keys. Animated GIFs show their first frame. If one input fails, the batch continues and returns a nonzero exit code when it finishes.

## Coloured backgrounds

The CLI defaults to transparency or brightness. The app starts with Auto. Both respect folder and per-file settings. To try automatic background removal in a separate output folder, run the following after adding your artwork.

```bash
python scripts/render_folder.py sources/mine --mask-mode auto \
  --output-dir previews/auto-masters --streamdeck-dir previews/auto-keys
```

Auto estimates the background from the edges and keeps contrasting shapes. The renderer recolours the resulting silhouette. If a detailed logo loses important features, inspect the cutout in Fine-tune.

To keep a shared centre for white symbols on coloured backgrounds, put a file named `.anaglyph.json` in the input folder.

```json
{
  "mask_mode": "light",
  "frame_mode": "canvas",
  "icon_scale": 0.96
}
```

Use `auto` for background detection or `alpha` for transparency or brightness. Use `visible` as the frame mode to centre each symbol on its visible bounds. Subfolders inherit settings. A file such as `bolt.svg.anaglyph.json` alongside `bolt.svg` overrides folder settings for that one file. Explicit CLI options take priority.

## Style

Edit `style.json` for collection-wide changes, then run `python scripts/render_folder.py` again.

- `canvas_size` and `icon_scale` control output size and visible artwork scale.
- `background` sets the base tile color. Each entry in `background_glows` sets the color, position, and spread of a fixed pool of light. Coordinates and spread are fractions of the tile size. Styles without those glows can use the single radial gradient defined by `background_center` and the vignette settings.
- `foreground` and `foreground_end` give the overlap its mint-to-lilac diagonal tint. With `foreground_mode: overlap`, both shifted masks must cover a pixel for it to receive the pale tint. Older presets use `foreground_mode: source`, which fills the unshifted symbol.
- `cyan` and `magenta` define the separated color layers.
- `*_offset_x` and `*_offset_y` control separation direction and distance in master-image pixels.
- `color_layer_opacity` and `foreground_opacity` balance the colored edges against the center symbol.
- `interior_color_opacity` controls color inside enclosed cutouts. `color_overlap_opacity` controls how much color remains where both shifted copies overlap outside the original symbol. Lower values keep tight lines and gaps more legible.
- `interior_offset_scale` reduces the offset around enclosed gaps while keeping the main silhouette's color separation. A value of `1` uses the full offset throughout.
- `detail_area_fraction` identifies detached marks by their share of the artwork at export size. `detail_offset_scale` reduces color separation on those marks so details such as stars and bulb threads read clearly. Set `detail_area_fraction` to `0` for uniform separation.
- `glow_radius` and `glow_opacity` control the colored halo.
- `ambient_glow_radius` and `ambient_glow_opacity` control the broad colored wash behind the symbol.
- `center_glow_radius` and `center_glow_opacity` add a faint neutral glow behind the symbol.
- `vignette_opacity` controls the strength of the background lighting. `vignette_center_x`, `vignette_center_y`, and `vignette_curve` apply to the single radial gradient.
- `mask_threshold` ignores nearly invisible edge pixels when measuring artwork bounds.
- `mask_contrast` and `mask_sharpen_*` keep normalized symbols crisp after scaling.
- `streamdeck_size` and `streamdeck_sharpen_*` control the final hardware export.
- `svg_supersampling` controls internal SVG rasterization quality.

For details that must remain separate at Stream Deck size, leave a source-space gap at least as wide as the detail's stroke. The renderer preserves clean source geometry, but no compositing method can restore gaps that already close during downscaling.
