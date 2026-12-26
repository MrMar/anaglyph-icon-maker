from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from scripts.render_folder import is_fresh


class FreshnessTests(unittest.TestCase):
    def test_output_must_be_newer_than_source_and_style(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, style, output = root / "icon.svg", root / "style.json", root / "icon.png"
            source.touch()
            style.touch()
            time.sleep(0.01)
            output.touch()
            self.assertTrue(is_fresh(output, source, style))
            time.sleep(0.01)
            style.touch()
            self.assertFalse(is_fresh(output, source, style))


if __name__ == "__main__":
    unittest.main()
