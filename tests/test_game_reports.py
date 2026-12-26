from collections import Counter
from pathlib import Path
import re
import sys
import unittest
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import localize_module

TOKEN = re.compile(r"\$[^$]*\$|\{\d+(?:,[^{}]*)?\}")
TAG = re.compile(r"<[^>]*>")
NUMBER = re.compile(r"\d+")


def _sequence_fields(text):
    r"""Split VASSAL's semicolon-encoded trait while retaining literal \; values."""
    fields, field = [], []
    i = 0
    while i < len(text):
        char = text[i]
        if char == ";":
            slashes = 0
            j = i - 1
            while j >= 0 and text[j] == "\\":
                slashes += 1
                j -= 1
            if slashes % 2:
                field.pop()
                field.append(";")
            else:
                fields.append("".join(field))
                field = []
        else:
            field.append(char)
        i += 1
    fields.append("".join(field))
    return fields


def _upstream_report_formats():
    """Read Report Action formats from serialized pieces in pinned buildFile.xml."""
    found = set()
    root = ElementTree.parse(ROOT / "upstream/PathsOfGlory/buildFile.xml").getroot()
    for node in root.iter():
        for trait in (node.text or "").removeprefix("+/null/").split("\t"):
            if not trait.startswith("report;"):
                continue
            fields = _sequence_fields(trait)
            if len(fields) > 2:
                # The containing piece sequence escapes slash characters.
                found.add(fields[2].replace("\\/", "/"))
    return found


def _expression_skeleton(value):
    """Replace quoted literals while preserving all executable expression text."""
    result = []
    in_string = False
    escaped = False
    for char in value:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
                result.append('"TEXT"')
        elif char == '"':
            in_string = True
        else:
            result.append(char)
    if in_string:
        raise AssertionError(f"Unterminated string in report expression: {value}")
    return "".join(result)


class GameReportTranslationsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.translations = localize_module.read_properties(
            ROOT / "localization/ru/game_reports.properties"
        )
        cls.formats = _upstream_report_formats()

    def test_hand_reveal_templates_match_both_upstream_prototypes(self):
        self.assertEqual(len(localize_module.HAND_REVEAL_REPORTS), 2)
        self.assertTrue(set(localize_module.HAND_REVEAL_REPORTS) <= self.formats)

    def test_all_upstream_action_reports_have_a_localized_template(self):
        pieces = {
            key[6:] for key in self.translations.keys() | localize_module.read_properties(localize_module.BUNDLE).keys()
            if key.startswith("Piece.")
        }
        pieces.update(localize_module.HAND_REVEAL_REPORTS)
        pieces.add(localize_module.CARD_REPORT_DETAIL)
        self.assertEqual({source for source in self.formats - pieces if re.search(r"[A-Za-z]", source)}, set())

    def test_hand_reveal_covers_serialized_reinforcement_lists(self):
        root = ElementTree.parse(ROOT / "upstream/PathsOfGlory/buildFile.xml")
        translations = localize_module.read_properties(localize_module.BUNDLE)
        lists = {
            entry.replace(r"\,", ",")
            for slot in root.iter("VASSAL.build.widget.CardSlot")
            if re.search(r"mark;Extra(?:[\\\t]|$)", slot.text or "")
            for entry in re.findall(r"\t(\([^\t]*?\))\\+\t", slot.text)
        }
        self.assertIn("(9th Army)", lists)
        self.assertEqual({entry for entry in lists if f"Piece.{entry}" not in translations}, set())

    def test_component_report_formats_match_upstream_contract(self):
        component = {
            key: value for key, value in self.translations.items()
            if not key.startswith("Piece.")
        }
        self.assertEqual(len(component), 13)
        self.assertTrue(all("reportFormat" in key for key in component))
        localize_module.validate_bundle(
            component, localize_module.source_catalog(ROOT / "upstream/PathsOfGlory")
        )

    def test_piece_reports_match_serialized_upstream_traits(self):
        piece_reports = {
            key[6:]: value for key, value in self.translations.items()
            if key.startswith("Piece.")
        }
        self.assertGreaterEqual(len(piece_reports), 50)
        self.assertTrue(set(piece_reports).issubset(self.formats))
        for source, translated in piece_reports.items():
            with self.subTest(source=source[:90]):
                expected = Counter(TOKEN.findall(source))
                if f"Piece.{source}" in localize_module.ACTION_NUMBER_REPORTS:
                    expected["$ActionNo$"] += 1
                self.assertEqual(expected, Counter(TOKEN.findall(translated)))
                self.assertEqual(TAG.findall(source), TAG.findall(translated))
                self.assertEqual(NUMBER.findall(source), NUMBER.findall(translated))
                if source[:1] in ("!", "?", "~", "`"):
                    self.assertEqual(source[0], translated[0])
                if source.startswith("{"):
                    self.assertEqual(_expression_skeleton(source), _expression_skeleton(translated))

    def test_dynamic_gameplay_report_expressions_are_localized_without_code_changes(self):
        dynamic = {
            key[6:]: value for key, value in self.translations.items()
            if key.startswith("Piece.") and key[6:].startswith("{")
        }
        self.assertEqual(len(dynamic), 8)
        self.assertTrue(any("активации" in value for value in dynamic.values()))
        self.assertTrue(any("резерв пуст" in value for value in dynamic.values()))

    def test_strategy_card_reports_include_action_number_but_combat_cards_do_not(self):
        bundle = localize_module.read_properties(localize_module.BUNDLE)
        self.assertEqual(len(localize_module.ACTION_NUMBER_REPORTS), 8)
        for key in localize_module.ACTION_NUMBER_REPORTS:
            self.assertEqual(bundle[key].count("$ActionNo$"), 1)
        combat_reports = [key for key in bundle
                          if key.startswith("Piece.<b>") and "combat card." in key]
        self.assertEqual(len(combat_reports), 2)
        self.assertTrue(all("$ActionNo$" not in bundle[key] for key in combat_reports))

    def test_action_number_property_is_added_beside_strategy_card_reports(self):
        source = (ROOT / "upstream/PathsOfGlory/buildFile.xml").read_bytes()
        patched = localize_module.configure_action_number_reports(source)
        self.assertEqual(patched.count(b"calcProp;ActionNo;"), 2)
        self.assertIn(b'{GetProperty(GetProperty("Side")+"_AR")}', patched)
        for prototype in ("CardAP", "CardCP"):
            self.assertIn(f'name="{prototype}"'.encode(), patched)

    def test_draw_and_hand_reports_are_russian(self):
        self.assertTrue(any("Союзники" in value for value in self.translations.values()))
        self.assertTrue(any("ЦД" in value for value in self.translations.values()))
        self.assertFalse(any("draw" in value.lower() for value in self.translations.values()))


if __name__ == "__main__":
    unittest.main()
