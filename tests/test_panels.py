"""Regression checks for localized player-panel artwork."""

from __future__ import annotations

import io
import json
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

from build_module import system_font
from render_panels import CONFIG_PATH, render_panels


ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT / "upstream" / "PathsOfGlory"
REGULAR = system_font("Noto Sans:style=Regular")
BOLD = system_font("Noto Sans:style=Bold")
EXPECTED = {"permelim.png", "prefs.png"}


class PanelRenderingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        cls.payload = render_panels(UPSTREAM, REGULAR, BOLD)

    def test_only_requested_assets_and_exact_dimensions(self) -> None:
        self.assertEqual(set(self.config), EXPECTED)
        self.assertEqual(set(self.payload), {
            f"{locale}/{filename}"
            for locale in ("images", "images_es")
            for filename in EXPECTED
        })
        for filename, spec in self.config.items():
            for archive_path in (f"images/{filename}", f"images_es/{filename}"):
                with Image.open(io.BytesIO(self.payload[archive_path])) as rendered:
                    self.assertEqual(rendered.size, tuple(spec["size"]))
            self.assertEqual(self.payload[f"images/{filename}"], self.payload[f"images_es/{filename}"])

    def test_only_pixels_inside_declared_text_masks_change(self) -> None:
        for filename, spec in self.config.items():
            with self.subTest(filename=filename):
                original = Image.open(UPSTREAM / "images" / filename).convert("RGBA")
                rendered = Image.open(io.BytesIO(self.payload[f"images/{filename}"])).convert("RGBA")
                diff = ImageChops.difference(original, rendered).convert("RGB")
                changed = diff.load()
                allowed = Image.new("1", original.size, 0)
                draw = ImageDraw.Draw(allowed)
                for area in spec["areas"]:
                    x, y, width, height = area["rect"]
                    draw.rectangle((x, y, x + width - 1, y + height - 1), fill=1)
                mask = allowed.load()
                for y in range(original.height):
                    for x in range(original.width):
                        if not mask[x, y] and changed[x, y] != (0, 0, 0):
                            self.fail(f"{filename}: changed pixel outside masks at {(x, y)}")

    def test_translated_text_and_mask_bounds(self) -> None:
        perm = self.config["permelim.png"]
        prefs = self.config["prefs.png"]
        self.assertEqual(tuple(perm["size"]), (1391, 583))
        self.assertEqual(tuple(prefs["size"]), (1391, 583))
        texts = "\n".join(area["text"] for area in prefs["areas"])
        self.assertIn("Определяет места, дающие ПО", texts)
        self.assertIn("поддерживается только на классической карте", texts)
        self.assertIn("маркеры перемещаются только при розыгрыше карт", texts)
        self.assertIn("активации соединений", texts)
        self.assertIn("БЕЗВОЗВРАТНО УНИЧТОЖЕННЫЕ СОЕДИНЕНИЯ", "\n".join(
            area["text"] for area in perm["areas"]
        ))
        for filename, spec in self.config.items():
            width, height = spec["size"]
            for area in spec["areas"]:
                x, y, w, h = area["rect"]
                self.assertGreaterEqual(x, 0)
                self.assertGreaterEqual(y, 0)
                self.assertGreater(w, 0)
                self.assertGreater(h, 0)
                self.assertLessEqual(x + w, width, filename)
                self.assertLessEqual(y + h, height, filename)


if __name__ == "__main__":
    unittest.main()
