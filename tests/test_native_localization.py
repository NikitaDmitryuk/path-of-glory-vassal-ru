"""Native bundle contracts against the pinned module; optional real VASSAL API proof."""
from pathlib import Path
import os
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree
from zipfile import ZipFile

import localize_module as native

UPSTREAM = native.ROOT / "upstream/PathsOfGlory"


class NativeLocalizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.translations = native.read_properties(native.BUNDLE)
        cls.sources = native.source_catalog(UPSTREAM, cls.translations)

    def test_native_keys_preserve_tokens_html_and_numbers(self):
        native.validate_bundle(self.translations, self.sources)
        descriptions = set(native.card_description_keys(
            ElementTree.parse(UPSTREAM / "buildFile.xml").getroot()))
        self.assertTrue(descriptions)
        self.assertFalse(descriptions - self.translations.keys())
        self.assertGreater(len(self.translations), 800)
        self.assertEqual(self.translations["Piece.Guns of August"], "АВГУСТОВСКИЕ ПУШКИ")
        self.assertEqual(self.translations["Piece.Zimmermann Telegram"], "ДЕПЕША ЦИММЕРМАНА")
        self.assertEqual(self.translations["PredefinedSetup.Scenarios.name"], "Сценарии")
        self.assertNotIn("PlayerRoster.sides", self.translations)
        self.assertNotIn("name", self.translations)
        # Numeric war status remains distinct from commitment levels.
        self.assertEqual(self.translations["Piece.AP War Status"], "Состояние войны союзников")
        self.assertEqual(self.translations["Piece.Limited War Deck"], "Колода ограниченной войны")

    def test_rejects_unknown_key_or_changed_executable_report_contract(self):
        key = "TurnTracker.Turn.reportFormat"
        text = self.translations[key]
        for broken in (text.replace("$Turn$", "$ChangedTurn$"), text.replace("<b>", "<i>")):
            with self.subTest(broken=broken):
                with self.assertRaises(ValueError):
                    native.validate_bundle({key: broken}, self.sources)
        with self.assertRaises(ValueError):
            native.validate_bundle({"Piece.not-a-real-source-key": "Пример"}, self.sources)
        with self.assertRaises(ValueError):
            native.validate_bundle({"Piece.Turn 20": "Ход 21"}, self.sources)

    def test_current_xml_keys_reject_stale_donor_names(self):
        self.assertNotIn("Map.Map..MassKeyCommand.Clear Move History (ALT CTRL M).tooltip", self.sources)
        self.assertIn("Map.Map..MassKeyCommand.Clear Move History (CTRL SHIFT M).tooltip", self.sources)
        self.assertIn("PlayerHand.Allied Powers..MassKeyCommand.Draw 1 AP.buttonText", self.sources)
        self.assertNotIn("PlayerHand.Allied Powers..GlobalKeyCommand.Draw 1 AP.buttonText", self.sources)

    def test_only_native_language_registration_changes_in_build_file(self):
        original = (UPSTREAM / "buildFile.xml").read_bytes()
        translated = native.configure_localization(original)
        self.assertEqual(translated, native.configure_localization(translated))
        source = ElementTree.fromstring(original)
        target = ElementTree.fromstring(translated)
        registrations = target.find("VASSAL.i18n.Language")
        self.assertEqual([n.get("locale") for n in registrations],
                         [code + "," for code in native.NATIVE_LANGUAGES])
        for root in (source, target):
            root.remove(root.find("VASSAL.i18n.Language"))
        self.assertEqual(ElementTree.tostring(source), ElementTree.tostring(target))
        self.assertEqual([n.text for n in target.find("VASSAL.build.module.PlayerRoster")],
                         ["Central Powers", "Allied Powers", "Solitaire"])
        with self.assertRaises(ValueError):
            native.configure_localization(b"<changed/>")

    def test_language_aliases_and_original_spanish_resource(self):
        payload = native.native_bundle_payloads(UPSTREAM)
        russian = payload["Module_ru.properties"]
        for code in native.NATIVE_LANGUAGES:
            self.assertEqual(payload[f"Module_{code}.properties"], russian)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Module_ru.properties"
            path.write_bytes(russian)
            keys = native.read_properties(path)
        self.assertIn("Inventory.Подсчёт карт.nonLeafFormat", keys)
        self.assertNotIn("Inventory.Card Count.nonLeafFormat", keys)
        self.assertEqual(payload["original-localization/Module_es.properties"],
                         (UPSTREAM / "Module_es.properties").read_bytes())
        self.assertNotIn("Module.properties", payload)  # Not selected by VASSAL 3.8.2.

    def test_translated_help_in_both_locale_paths(self):
        payload = native.russian_help_payloads()
        for name in native.HELP_NAMES:
            source = (native.ROOT / "localization/ru/help" / name).read_bytes()
            self.assertEqual(payload[f"help/{name}"], source)
            self.assertEqual(payload[f"help_es/{name}"], source)
        for name in ("notes.html", "updatingmodule.html"):
            self.assertEqual(payload[name], payload[f"help/{name}"])

    def test_properties_reject_duplicate_keys(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "test.properties"
            path.write_text("Piece.Test=one\nPiece.Test=two\n")
            with self.assertRaises(ValueError):
                native.read_properties(path)

    def test_installed_vassal_native_loader(self):
        library = Path(os.environ.get("VASSAL_LIB", "/usr/share/java/vassal/lib"))
        if not (library / "Vengine.jar").is_file() or not all(shutil.which(x) for x in ("java", "javac")):
            self.skipTest("Optional VASSAL engine/JDK not installed; set VASSAL_LIB to enable")
        with TemporaryDirectory() as temp:
            temp = Path(temp)
            module = temp / "native-fixture.vmod"
            with ZipFile(module, "w") as archive:
                archive.writestr("buildFile.xml", native.configure_localization(
                    (UPSTREAM / "buildFile.xml").read_bytes()))
                for name, data in native.native_bundle_payloads(UPSTREAM).items():
                    archive.writestr(name, data)
            compile_result = subprocess.run([
                "javac", "-encoding", "UTF-8", "-cp", str(library / "*"), "-d", str(temp),
                str(native.ROOT / "tools/CheckVassalLocalization.java")],
                capture_output=True, text=True, timeout=60)
            self.assertEqual(compile_result.returncode, 0, compile_result.stderr)
            result = subprocess.run([
                "java", "-Djava.awt.headless=true", "-cp", f"{temp}:{library / '*'}",
                "CheckVassalLocalization", str(module)], capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            for locale in (*native.NATIVE_LANGUAGES, "en-US", "ru-RU", "es-ES"):
                self.assertIn(f"PASS locale={locale} ", result.stdout)


if __name__ == "__main__":
    unittest.main()
