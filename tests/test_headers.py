"""Checks card phase labels and protects the card cost/number fields."""
from io import BytesIO
from pathlib import Path
import subprocess
import unittest

from PIL import Image

from render_headers import translate_card_header

ROOT = Path(__file__).resolve().parents[1]
IMAGES = ROOT / "upstream/PathsOfGlory/images"
PHASE_BOX = (104, 49, 337, 80)
OPTIONAL_BOX = (286, 33, 336, 46)


def get_fonts():
    return tuple(
        subprocess.check_output(["fc-match", "-f", "%{file}", family], text=True).strip()
        for family in ("Noto Sans:style=Regular", "Noto Sans:style=Bold")
    )


def open_card(path):
    if path.suffix == ".svg":
        payload = subprocess.check_output(["rsvg-convert", str(path)])
        return Image.open(BytesIO(payload)).convert("RGBA")
    return Image.open(path).convert("RGBA")


def assert_unchanged_outside(test, before, after, boxes, name):
    allowed = Image.new("1", before.size, 0)
    for box in boxes:
        allowed.paste(1, box)
    for old, new, permitted in zip(before.getdata(), after.getdata(), allowed.getdata()):
        test.assertTrue(old == new or permitted, f"unexpected change outside header: {name}")


class CardHeaderTests(unittest.TestCase):
    def test_phase_and_optional_headers_preserve_cost_and_all_other_pixels(self):
        regular, bold = get_fonts()
        cases = (
            "card_ap01.svg", "card_ap15.svg", "card_ap35.svg", "card_ap56.png",
            "card_cp58.png", "card_ap62-Sixtus-Bitterwoods.png",
            "card_cp65_PrinceMax_Bitterwoods.png",
        )
        for name in cases:
            with self.subTest(card=name):
                path = IMAGES / name
                before = open_card(path)
                after = before.copy()
                translate_card_header(after, path, regular, bold)
                boxes = [PHASE_BOX]
                if int(name[7:9]) >= 56 or "Bitterwoods" in name:
                    boxes.append(OPTIONAL_BOX)
                    self.assertNotEqual(before.crop(OPTIONAL_BOX).tobytes(), after.crop(OPTIONAL_BOX).tobytes())
                assert_unchanged_outside(self, before, after, boxes, name)
                self.assertEqual(before.crop((0, 0, 104, before.height)).tobytes(), after.crop((0, 0, 104, after.height)).tobytes())
                self.assertNotEqual(before.crop(PHASE_BOX).tobytes(), after.crop(PHASE_BOX).tobytes())


if __name__ == "__main__":
    unittest.main()
