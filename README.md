# Anaglyph Icon Maker

Give your existing Stream Deck icons an anaglyph effect. Drop in an image or animation, adjust how far the colours shift apart, and preview it alongside your other icons at key size. Everything runs locally on your Mac.

![Fine-tune comparing the original lightning bolt with 128 px and 72 px previews, alongside colour and positioning controls](docs/screenshots/fine-tune.png)

In **Fine-tune**, compare the original with both key sizes as you adjust the colour separation, brightness and glow. Drag to reposition the artwork, rotate or flip it, then save your settings as a preset.

## Download for Mac

Choose the ZIP that matches your Mac in **Apple menu → About This Mac**. Both builds target macOS 14 Sonoma or later.

| Processor | Download | Testing status |
| --- | --- | --- |
| Apple silicon (M-series) | [Apple silicon ZIP](https://github.com/MrMar/anaglyph-icon-maker/releases/download/v1.0/Anaglyph-Icon-Maker-1.0-macOS-14.0-arm64.zip) | Tested on macOS 27 |
| Intel | [Intel ZIP](https://github.com/MrMar/anaglyph-icon-maker/releases/download/v1.0/Anaglyph-Icon-Maker-1.0-macOS-14.0-x86_64.zip) | **Untested on Intel Macs** |

Unzip the download and open **Anaglyph Icon Maker.app**. You can move the app to Applications. The renderer is included and preferences live in `~/Library/Application Support/Anaglyph Icon Maker/`. See the [release notes](RELEASE_NOTES.md) for testing and signing details.

## Quick Drop

Drop SVG, PNG, JPEG, GIF and WebP files into the same batch. Auto tries to separate each symbol from its background. Select any icon to inspect the cutout or adjust the result.

![Quick Drop with eight sample icons ready to export](docs/screenshots/quick-drop.png)

## Deck preview

Drag icons between keys to see which ones work well together at 72 px. The 5 × 3 preview works without a connected device and leaves your live profile unchanged.

<p align="center">
  <img src="docs/screenshots/deck-preview.png" width="530" alt="Deck preview with eight sample icons arranged around the centre key">
</p>

## Export stills and animations

<p>
  <img src="docs/samples/bolt.png" alt="Lightning bolt" width="92">
  <img src="docs/samples/headphones.png" alt="Headphones" width="92">
  <img src="previews/animation-samples/levels.gif" alt="Animated audio levels" width="92">
  <img src="docs/samples/planet.png" alt="Ringed planet" width="92">
  <img src="docs/samples/moon.png" alt="Crescent moon" width="92">
  <img src="previews/animation-samples/orbit.gif" alt="Animated orbit" width="92">
</p>

Export one icon or the whole batch. You get 128 × 128 keys, 512 × 512 masters and a settings file. Stills become PNGs. Animated GIF and WebP files become animated GIFs, or you can export a single frame as a PNG.

Try the [animated inputs](previews/animation-samples) with `-source` in their names. Clips are limited to 500 frames.

## Build from source

To build from source, use macOS 14 or later. Building the app requires Apple's Command Line Tools, Python 3.11 or later and Cairo. The build downloads Python dependencies into a local virtual environment.

1. If you need the Command Line Tools, run `xcode-select --install` in Terminal and finish the installer.
2. Install Python and Cairo. If you use [Homebrew](https://brew.sh/), run `brew install python@3.13 cairo`.
3. Download **Code → Download ZIP** from [the repository](https://github.com/MrMar/anaglyph-icon-maker) and unzip it into a writable folder where you want to keep the project.
4. Double-click **Build and Run.command**. Alternatively, open Terminal in the unzipped folder and run `bash "Build and Run.command"`.
5. Click **Try 8 sample icons**, select one and change the colour separation. Open **Deck preview** to compare the results at key size.

After the first source build, open **Anaglyph Icon Maker.app** directly. Keep it in the project folder alongside the renderer, virtual environment and style file. You can drag the app to the Dock for easy access.

## Guides and development

- [Using the app](docs/guide.md) covers positioning, presets, playback and export.
- [Command-line rendering](docs/cli.md) covers batch processing, contact sheets and style settings.
- Run `./scripts/test.sh` after building to exercise the Python renderer and Swift integration. Run `./scripts/build_gui.sh` to rebuild without launching.

SwiftUI code lives in `desktop/`. It talks to the Python renderer in `anaglyph_icons/` through a local pipe. Source build settings live in `.studio/settings.json`. If you work from a Git clone, keep personal artwork in a separate folder such as `sources/mine/` and leave `sources/examples/` for the shared samples.

### Packaging a local test build

Start from a working source build on Apple silicon. Use a separate packaging environment with a Python runtime that supports macOS 14 or earlier. The commands below use the arm64 Python 3.14.7 managed by uv. The regular source environment can keep its own Python and Cairo.

```bash
uv python install 3.14.7
"$(uv python find --managed-python 3.14.7)" -m venv .build/sonoma/venv
.build/sonoma/venv/bin/python -m pip install -r scripts/requirements-mac.txt
./scripts/package_mac.sh
```

The first packaging run downloads and verifies the Cairo, Pixman and libpng sources. It builds them with a macOS 14 deployment target and uses Quartz for SVG text. The standalone app includes the compiled renderer. The build rejects binaries that require a newer OS, verifies signatures and tests an extracted copy of the ZIP. It prints the archive path under `.build/`.

### Building the Intel download on Apple silicon

With the same uv-managed Python 3.14.7 packaging environment, run `./scripts/package_intel.sh`. Keep `uv` on your PATH. The script fetches the matching Intel Python and native wheels under `.build/intel/`, builds the graphics libraries and Swift interface for x86_64, and produces a separate ZIP with release notes. The Apple silicon download stays unchanged.

The Intel packaging check is static. On an Intel Mac, use `python3 scripts/test_standalone.py /path/to/Intel.zip` with Pillow installed. Also open the app, try the sample icons and check that stills and animations export correctly.

Check launch and export on a Mac running Sonoma before publishing the build as tested on macOS 14. Review bundled dependency notices before distributing binaries.

## Credits and licence

Created by [MrMar](https://github.com/MrMar) and released under the [MIT License](LICENSE). If you share a project built with Anaglyph Icon Maker, a link back is appreciated.

Anaglyph Icon Maker is an independent project with no affiliation with Elgato.
