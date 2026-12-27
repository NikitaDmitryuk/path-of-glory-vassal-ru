"""Contract checks for the native troop-to-region adapter."""
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

import region_menu as menu


class RegionMenuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = Path("upstream/PathsOfGlory/buildFile.xml").read_bytes()
        cls.updated = menu.configure_region_menu(cls.source)

    def test_only_unit_main_is_wrapped_and_reapplying_is_safe(self):
        def prototypes(xml):
            return {n.get("name"): n.text for n in ET.fromstring(xml).iter(menu.PROTOTYPE)}

        old, new = prototypes(self.source), prototypes(self.updated)
        original = old.pop("Unit_MAIN")
        wrapped = new.pop("Unit_MAIN")
        self.assertEqual(old, new)
        self.assertEqual(menu._traits(wrapped)[17:], menu._traits(original))
        self.assertEqual(menu.configure_region_menu(self.updated), self.updated)

    def test_missing_native_permission_fails_the_build(self):
        changed = self.source.replace(b"hideCmd;Forts;Hide;", b"other;Forts;Hide;")
        with self.assertRaisesRegex(ValueError, "restrictions changed"):
            menu.configure_region_menu(changed)
