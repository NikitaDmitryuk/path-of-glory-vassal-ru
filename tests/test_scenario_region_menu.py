"""Native-codec migration tests against all three pinned upstream scenarios."""
from io import BytesIO
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from region_menu import configure_region_menu
from scenario_region_menu import ROOT, SCENARIOS, scenario_payloads

LIBRARIES = Path(os.environ.get("VASSAL_LIB", "/usr/share/java/vassal/lib"))


class ScenarioDependencyTests(unittest.TestCase):
    def test_missing_native_runtime_fails_explicitly(self):
        with patch("scenario_region_menu.shutil.which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "VASSAL_LIB"):
                scenario_payloads(ROOT / "upstream/PathsOfGlory", b"unused")


@unittest.skipUnless(shutil.which("java") and (LIBRARIES / "Vengine.jar").is_file(),
                     "JDK and installed native VASSAL codecs required")
class NativeScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.upstream = ROOT / "upstream/PathsOfGlory"
        cls.source = (cls.upstream / "buildFile.xml").read_bytes()
        cls.configured = configure_region_menu(cls.source)
        cls.payloads = scenario_payloads(cls.upstream, cls.configured)

    def test_all_scenarios_are_migrated_with_reproducible_archive_metadata(self):
        self.assertEqual(set(self.payloads), set(SCENARIOS))
        for name, payload in self.payloads.items():
            with self.subTest(scenario=name), ZipFile(BytesIO(payload)) as archive:
                self.assertEqual(archive.namelist(), ["savedGame"])
                self.assertEqual(archive.getinfo("savedGame").date_time, (1980, 1, 1, 0, 0, 0))
                self.assertIsNone(archive.testzip())
                self.assertNotEqual(payload, (self.upstream / name).read_bytes())

    def test_repeated_migration_is_byte_reproducible(self):
        self.assertEqual(self.payloads, scenario_payloads(self.upstream, self.configured))

    def test_already_migrated_scenarios_are_idempotent(self):
        with TemporaryDirectory() as temporary:
            upstream = Path(temporary)
            (upstream / "buildFile.xml").write_bytes(self.source)
            for name, payload in self.payloads.items():
                (upstream / name).write_bytes(payload)
            self.assertEqual(self.payloads, scenario_payloads(upstream, self.configured))

    def test_rejects_configuration_without_adapter(self):
        import subprocess
        with self.assertRaises(subprocess.CalledProcessError):
            scenario_payloads(self.upstream, self.source)
