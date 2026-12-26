# Anaglyph Icon Maker

Make a matching set of cyan and magenta icons for your Stream Deck. Drop in your artwork, adjust the effect, then arrange the keys to see how they look together. Rendering runs locally on your Mac.

<p>
  <img src="docs/samples/bolt.png" alt="Lightning bolt" width="92">
  <img src="docs/samples/headphones.png" alt="Headphones" width="92">
  <img src="previews/animation-samples/levels.gif" alt="Animated audio levels" width="92">
  <img src="docs/samples/planet.png" alt="Ringed planet" width="92">
  <img src="docs/samples/moon.png" alt="Crescent moon" width="92">
  <img src="previews/animation-samples/orbit.gif" alt="Animated orbit" width="92">
</p>

## Try it on macOS

This is a **source release** for macOS 14 or later. Building the app requires Apple's Command Line Tools, Python 3.11 or later and Cairo. The build downloads Python dependencies into a local virtual environment.

1. If you need the Command Line Tools, run `xcode-select --install` in Terminal and finish the installer.
2. Install Python and Cairo. If you use [Homebrew](https://brew.sh/), run `brew install python@3.13 cairo`.
3. Download **Code → Download ZIP** from [the repository](https://github.com/MrMar/anaglyph-icon-maker) and unzip it into a writable folder where you want to keep the project.
4. Double-click **Build and Run.command**. Alternatively, open Terminal in the unzipped folder and run `bash "Build and Run.command"`.
5. Click **Try 8 sample icons**, select one and change the colour separation. Open **Deck preview** to compare the results at key size.

After the first build, open **Anaglyph Icon Maker.app** directly. Keep it in the project folder alongside the renderer, virtual environment and style file. You can drag the app to the Dock for easy access.

## What you can do

- **Quick Drop** accepts SVG, PNG, JPEG, GIF and WebP files in the same batch. Auto tries to separate the symbol from its background.
- **Fine-tune** lets you inspect the cutout, adjust colour separation and brightness, move, rotate, mirror or flip the artwork, and save presets. The pale tint appears where the cyan and magenta layers overlap.
- **Deck preview** lets you drag icons between keys on a 5 × 3 grid. It works without connecting to a device or changing a live profile.
- **Export** creates 128 × 128 keys, 512 × 512 masters and a settings file. Stills become PNGs. Animated GIF and WebP files become animated GIFs, or you can export a single frame as PNG.

Try the [animated inputs](previews/animation-samples) with `-source` in their names. Clips are limited to 500 frames. For detailed logos, check the 72 px preview before exporting. Thin lines and low-contrast shapes may need manual adjustments.

## Guides and development

- [Using the app](docs/guide.md) covers positioning, presets, playback and export.
- [Command-line rendering](docs/cli.md) covers batch processing, contact sheets and style settings.
- Run `./scripts/test.sh` after building to exercise the Python renderer and Swift integration. Run `./scripts/build_gui.sh` to rebuild without launching.

SwiftUI code lives in `desktop/`. It talks to the Python renderer in `anaglyph_icons/` through a local pipe. Settings live in `.studio/settings.json`. If you work from a Git clone, keep personal artwork in a separate folder such as `sources/mine/` and leave `sources/examples/` for the shared samples.

## Credits and licence

Created by [MrMar](https://github.com/MrMar) and released under the [MIT License](LICENSE). If you share a project built with Anaglyph Icon Maker, a link back is appreciated.

Anaglyph Icon Maker is an independent project with no affiliation with Elgato.
