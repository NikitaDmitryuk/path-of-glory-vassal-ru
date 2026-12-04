"""Audit and render the six Russian aid sheets against pinned source images."""
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import unittest
from xml.etree import ElementTree

from localization.ru.aids.render_aids import ROOT as AIDS, render_aids

REPO = Path(__file__).resolve().parents[1]
UPSTREAM = REPO / "upstream/PathsOfGlory"
MANIFEST = json.loads((AIDS / "manifest.json").read_text(encoding="utf-8"))


def png_size(data):
    return struct.unpack(">II", data[16:24])


class AidAuditTests(unittest.TestCase):
    def test_scoped_effects_and_fleet_exception(self):
        text = " ".join(ElementTree.parse(AIDS / "tables_back.svg").getroot().itertext())
        self.assertIn("следующее действие СО — не «Гранд-Флит»", text)
        self.assertIn("в этот ход, минимум 0", text)
        self.assertIn("завершать перемещение", text)
        self.assertIn("действия на ОП запрещены до конца хода", text)

    def test_manifest_binds_sources_dimensions_and_svg_sources(self):
        self.assertEqual(MANIFEST["upstream_revision"], "2bf54158a7eaa1127cf95f7f113f283de466ac72")
        self.assertIn("Visual transcription", MANIFEST["audit_method"])
        for item in MANIFEST["assets"]:
            with self.subTest(source=item["source"]):
                original = UPSTREAM / "images" / item["source"]
                self.assertEqual(sha256(original.read_bytes()).hexdigest(), item["source_sha256"])
                root = ElementTree.parse(AIDS / item["svg"]).getroot()
                self.assertEqual((int(root.get("width")), int(root.get("height"))), tuple(item["dimensions"]))
                self.assertTrue(item["numeric_audit"])
                self.assertEqual(item["archive_paths"], [f"images/{item['source']}", f"images_es/{item['source']}"])

    def test_renderer_returns_both_locale_overrides_at_source_dimensions(self):
        regular = subprocess.check_output(["fc-match", "-f", "%{file}", "Noto Sans:style=Regular"], text=True)
        bold = subprocess.check_output(["fc-match", "-f", "%{file}", "Noto Sans:style=Bold"], text=True)
        rendered = render_aids(UPSTREAM, regular, bold)
        expected = {p for item in MANIFEST["assets"] for p in item["archive_paths"]}
        self.assertEqual(set(rendered), expected)
        for item in MANIFEST["assets"]:
            with self.subTest(source=item["source"]):
                default, spanish = (rendered[p] for p in item["archive_paths"])
                self.assertEqual(default, spanish)
                self.assertEqual(png_size(default), tuple(item["dimensions"]))

    def test_numeric_audits_cover_all_tables_and_track_cells(self):
        audits = {x["source"]: x["numeric_audit"] for x in MANIFEST["assets"]}
        combat = audits["CombatTables.png"]
        self.assertEqual((len(combat["corps_fire"]), len(combat["army_fire"])), (6, 6))
        self.assertEqual([len(x) for x in combat["corps_fire"]], [9] * 6)
        self.assertEqual([len(x) for x in combat["army_fire"]], [10] * 6)
        self.assertEqual(audits["POG PAC-1 TablesBack.png"]["replacement_costs"], [1, 1, 1, 1, 1, 1, 2])
        status = audits["POG PAC-3 War Status.png"]
        self.assertEqual((sum(status["central_powers_ws"]), status["central_powers_total"]), (25, 25))
        self.assertEqual((sum(status["allied_powers_ws"]), status["allied_powers_total"]), (23, 23))
        self.assertEqual(len(audits["POG PAC-3-VP track.png"]["turns"]), 20)
        self.assertEqual(len(audits["POG PAC-3-VP track.png"]["event_changes"]), 19)
        peace = audits["PeaceTermsTable.png"]
        self.assertTrue(all(len(row) == 6 for row in peace["central_powers_offer"] + peace["allied_offer"]))
        vp = audits["vp_table.png"]
        self.assertEqual((len(vp["event_values"]), len(vp["action_attrition_siege_values"]), len(vp["war_status_phase_values"])), (12, 4, 5))


if __name__ == "__main__":
    unittest.main()
