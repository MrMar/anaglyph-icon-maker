"""Entry point for the private renderer process inside the standalone Mac app."""
from pathlib import Path
import ctypes.util
import sys

# Load the bundled Cairo even on a Mac with another installation in /usr/local.
find_library = ctypes.util.find_library
def bundled_library(name):
    if name in {"cairo", "cairo-2", "libcairo-2"}:
        return str(Path(sys._MEIPASS) / "libcairo.2.dylib")
    return find_library(name)

ctypes.util.find_library = bundled_library
try:
    import cairosvg
finally:
    ctypes.util.find_library = find_library

from anaglyph_icons.studio import main
main()
