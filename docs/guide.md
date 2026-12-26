# Using Anaglyph Icon Maker

After [building the app](../README.md#try-it-on-macos), open **Anaglyph Icon Maker.app** in the project folder. Keep the app here so it can find the Python environment, renderer, samples and style. No web service or Stream Deck connection is required.

1. **Quick Drop** accepts PNG, SVG, JPG/JPEG, GIF and WebP files from Finder in the same batch. Use **Choose files** (⌘O) or **Try 8 sample icons** as alternatives. New icons use Auto. Artwork under `sources/` inherits its existing folder and file settings, including the eight examples.
2. Click a result to **Fine-tune** it. Compare Auto, Default (transparency or brightness) and Near-white. Use **Show cutout** to see which areas survive. The white parts receive the effect. The preview shows the original, a 128 px export and a 72 px downsample. The magnifier displays the master at a larger size.
3. Adjust size, colour separation, brightness, vignette and glow. **Protect cutouts** reduces colour bleed into holes. **More controls** includes small detail offset, overlap in gaps, source canvas alignment and inversion. Size is relative to the selected frame. High values can crop artwork. Separation is the distance between the colour layers along the horizontal axis at 128 px.
4. **Presets** saves a named combination for reuse on other icons. Changes to a successfully rendered icon are remembered locally by file contents in `.studio/settings.json`. Identical copies share those preferences on import. **Reset to Auto**, **Reset to Near-white** or **Reset to Default** restores all starting controls for the file and clears its saved adjustments after a successful render. Named presets stay saved. The batch list lasts for the current session. These adjustments leave CLI settings and source files alone.
5. **Deck preview** shows the batch in 5 × 3 pages at 72 px per key. Drag to an empty key to move an icon or onto another icon to swap. To move between pages, right-click an icon, choose **Move key…**, change pages and click a destination. Click an icon to edit it. **Reset layout** restores batch order. The layout lasts for this session and leaves exports and live profiles unchanged.
6. **Export icon** (⌘E) or **Export all** (⇧⌘E) creates a fresh dated subfolder at your chosen destination. Use the PNGs and animated GIFs in **Stream Deck** on your device. **Masters** holds the 512 px renders and **Settings.json** records the controls. Broken inputs can be removed or corrected before exporting the remaining ready icons.

JPEG and WebP inputs respect embedded orientation. WebP transparency is preserved during background removal.

## Position & rotation

Drag the artwork in either key preview, the zoomed master or the cutout. Centre guides appear as you drag. The original stays unchanged for comparison. Open **Position & rotation** under **Icon size** for precise adjustments.

- Use the X and Y arrows to move one pixel at a time on the 128 px key. Positive X moves right and positive Y moves down. Each axis allows up to 64 pixels in either direction. Moving or rotating large artwork can crop its edges.
- **Mirror** swaps left and right. **Flip** swaps top and bottom. Turn the artwork 90° in either direction or use the angle slider and 1° buttons. The background and cyan/magenta direction stay fixed.
- **Centre** clears only the offsets. **Reset transforms** also clears rotation and reflections. Both preserve size and colour adjustments.
- Placement is saved with the icon, named presets and exported settings. One placement applies to all frames of an animation.

## Animated icons

Drop a GIF or animated WebP into Quick Drop. Each card shows rendering progress, then plays automatically. Click it to open Fine-tune.

Single-frame GIFs work like other stills. To take a still from an animation, scrub to the frame you want and click **Export frame as PNG…** beneath the timeline. This pauses playback and saves the edited 128 px key and 512 px master with the displayed frame number in both filenames. **Export icon** and **Export all** still export the entire animation.

- Pause or drag the timeline to inspect a frame. Play resumes from that frame. Replay restarts a finished animation. The original, both key sizes, zoom and cutout follow the same playhead.
- A slider change updates the selected frame first, then renders the rest. The shared crop includes movement across the entire clip. Enable **Preserve original canvas** for the source margins. **Deck preview** plays each key independently.
- Both output sizes use animated GIF for moving inputs and PNG for stills, including single-frame GIFs. The app preserves repeat behaviour and rounds cumulative timing to 10 ms GIF steps with at least one step per frame. Missing or zero delays use 100 ms. Identical consecutive images may combine into a longer hold. The GIF palette can introduce slight colour differences from the preview.
- Each clip can have up to 500 frames. To limit memory, decoding fits frames within the master size and a 32-million-pixel budget per clip. Long or high-resolution animations take longer to render and may lose fine detail.
