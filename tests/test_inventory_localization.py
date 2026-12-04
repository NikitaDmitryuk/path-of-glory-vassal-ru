import re
import unittest
from pathlib import Path
from xml.etree import ElementTree

from inventory_localization import card_name_keys, localize_card_count_display
from localize_module import BUNDLE, read_properties

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT / "upstream/PathsOfGlory"


class InventoryLocalizationTest(unittest.TestCase):
    def test_existing_native_bundle_covers_all_card_piece_names(self):
        keys = card_name_keys(UPSTREAM)
        translations = read_properties(BUNDLE)
        self.assertEqual(len(keys), 103)
        self.assertTrue(keys <= translations.keys(), sorted(keys - translations.keys()))
        self.assertTrue(all(translations[key].strip() for key in keys))

    def test_inventory_formats_secure_names_with_localized_visible_prefix_only(self):
        original = (UPSTREAM / "buildFile.xml").read_bytes()
        localized = localize_card_count_display(original)
        root = ElementTree.fromstring(localized)
        component = root.find("VASSAL.build.module.Inventory")
        expected = ('{SecureName.startsWith(Ops + " / " + PieceName) ? '
                    'Ops + " / " + LocalizedPieceName + '
                    'SecureName.substring((Ops + " / " + PieceName).length()) : SecureName}')
        self.assertEqual(component.get("leafFormat"), expected)
        self.assertEqual(component.get("sortFormat"), expected)
        self.assertIn('SecureName.startsWith(Ops + " / " + PieceName)', expected)
        self.assertIn("LocalizedPieceName", expected)
        self.assertIn(": SecureName}", expected)  # Fail closed for hidden/unexpected names.
        self.assertIn("SecureName.substring", expected)  # Preserve operation/card suffix.
        self.assertEqual(localize_card_count_display(localized), localized)

    def test_button_localization_changes_only_inventory_display_attributes(self):
        original = (UPSTREAM / "buildFile.xml").read_bytes()
        localized = localize_card_count_display(original)
        root = ElementTree.fromstring(localized)
        component = root.find("VASSAL.build.module.Inventory")
        self.assertEqual(component.get("text"), "Подсчёт карт")
        self.assertEqual(component.get("name"), "Подсчёт карт")
        # The SecureName trait definitions are byte-identical, including all
        # AP/CP side, location, operation, Extra, and hidden fallback logic.
        before = re.findall(rb"calcProp;SecureName;[^;]+", original)
        after = re.findall(rb"calcProp;SecureName;[^;]+", localized)
        self.assertEqual(before, after)

    def test_piece_translation_key_inventory_covers_134_faces(self):
        source = (UPSTREAM / "buildFile.xml").read_bytes()
        faces = re.findall(rb"card_((?:ap|cp)\d\d[^.]*)\.(?:svg|png);([^/\n]+)/", source)
        self.assertEqual(len({card_id for card_id, _ in faces}), 134)
        self.assertEqual(len(card_name_keys(UPSTREAM)), 103)


if __name__ == "__main__":
    unittest.main()
