"""Keep localized card actions tied to real VASSAL translation keys."""

from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

from localize_module import BUNDLE, read_properties, source_catalog, validate_bundle


ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "upstream/PathsOfGlory/buildFile.xml"
UPSTREAM = ROOT / "upstream/PathsOfGlory"
HAND_BUTTONS = ROOT / "localization/ru/hand_buttons.properties"


class CardActionTranslationsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.translations = read_properties(BUNDLE)

    def test_all_serialized_card_return_menu_labels_are_translated(self):
        labels = set()
        root = ET.parse(MODULE).getroot()
        for component in root.iter():
            if component.tag.endswith("PrototypeDefinition") and not component.attrib.get("name", "").startswith("Card"):
                continue
            if component.tag.endswith("CardSlot") and component.attrib.get("entryName") not in {"Italy", "Romania"}:
                continue
            if not (component.tag.endswith("PrototypeDefinition") or component.tag.endswith("CardSlot")):
                continue

            serialized = (component.text or "") + " " + " ".join(component.attrib.values())
            labels.update(
                match.group(1)
                for match in re.finditer(r"(?:^|\\\\|\t)return;([^;]*);", serialized)
                if match.group(1).strip()
            )

        self.assertTrue(labels)
        missing = {f"Piece.{label}" for label in labels} - self.translations.keys()
        self.assertEqual(missing, set())

    def test_common_card_actions_are_translated(self):
        expected = {
            "Piece.Play as Combat Card",
            "Piece.Play as Event",
            "Piece.Play for OPS",
            "Piece.Play for RPs",
            "Piece.Play for SR",
            "Piece.Remove from Play",
        }
        self.assertTrue(expected.issubset(self.translations))
        self.assertTrue(all(self.translations[key] for key in expected))

    def test_hand_button_translations_match_component_keys_and_sources(self):
        additions = read_properties(HAND_BUTTONS)
        self.assertEqual(self.translations.keys() & additions.keys(), set())
        expected = {
            f"PlayerHand.{side} Powers..MassKeyCommand.{action}.{attribute}"
            for side in ("Allied", "Central")
            for action in ("Reveal Hand", "Arrange Hand")
            for attribute in ("buttonText", "tooltip")
        }
        self.assertEqual(set(additions), expected)
        sources = source_catalog(UPSTREAM, additions)
        validate_bundle(additions, sources)


if __name__ == "__main__":
    unittest.main()
