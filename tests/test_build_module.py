"""Regression checks against the pinned upstream module, not a mock archive."""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree
from zipfile import ZipFile

from PIL import Image, ImageChops, ImageDraw, ImageFont

import build_module as builder
from module_version import effective_version, module_filename


def card_image(data, suffix):
    if suffix == ".svg":
        svg = ElementTree.fromstring(data)
        href = next(iter(svg)).get("{http://www.w3.org/1999/xlink}href")
        if not href.startswith("data:image/png;base64,"):
            raise ValueError("Expected an embedded PNG")
        data = b64decode(href.split(",", 1)[1], validate=True)
    return Image.open(BytesIO(data))


def source_card_image(path):
    if path.suffix == ".svg":
        # Render the upstream pixels with a valid MIME type even on strict librsvg.
        source = path.read_bytes().replace(b"data:img/png;base64,", b"data:image/png;base64,")
        return Image.open(BytesIO(subprocess.check_output(["rsvg-convert"], input=source)))
    return Image.open(path)


class TranslationValidationTests(unittest.TestCase):
    def test_combat_marker_coloring_stops_before_war_status(self):
        image = Image.new("RGB", (380, 60), "white")
        font = ImageFont.truetype(builder.system_font("Noto Sans:style=Bold"), 20)
        title = "МЕСТО КАЗНИ* БК (1)"
        builder.draw_card_heading(ImageDraw.Draw(image), title, font, 190, 8, "#211e1a")
        red_columns = {i % image.width for i, (red, green, _) in enumerate(image.getdata())
                       if red > green + 35}
        left = 190 - font.getlength(title) / 2
        marker_left = left + font.getlength("МЕСТО КАЗНИ* ")
        marker_right = left + font.getlength("МЕСТО КАЗНИ* БК")
        self.assertTrue(red_columns)
        self.assertTrue(all(marker_left - 1 <= x < marker_right + 1 for x in red_columns))

    def test_normalizes_nonstandard_svg_image_mime_types(self):
        upstream = builder.ROOT / "upstream/PathsOfGlory/images"
        for key in ("cp05", "cp08"):
            source = (upstream / f"card_{key}.svg").read_bytes()
            self.assertIn(b"data:img/png;base64,", source)
            normalized = builder.normalize_svg_data_uris(source)
            self.assertIn(b"data:image/png;base64,", normalized)
            self.assertNotIn(b"data:img/", normalized)

    def test_rejects_duplicate_keys_and_invalid_entries(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "cards.json"
            for text in ('{"ap01":["A","B"],"ap01":["C","D"]}',
                         '{"ap01":["A"]}', '{"ap01":["A",""]}', '[]'):
                with self.subTest(text=text):
                    path.write_text(text)
                    with self.assertRaises(ValueError):
                        builder.load_translations(path)

    def test_rejects_word_wider_than_text_box(self):
        draw = ImageDraw.Draw(Image.new("RGB", (100, 100)))
        with self.assertRaises(ValueError):
            builder.wrap(draw, "unbreakable" * 10, ImageFont.load_default(), 100)

    def test_rules_injection_fails_if_upstream_structure_changes(self):
        with self.assertRaises(ValueError):
            builder.add_russian_rules(b"<changed/>")


class BuiltModuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.upstream = builder.ROOT / "upstream/PathsOfGlory"
        cls.version = effective_version()
        cls.output = Path(cls.temp.name) / module_filename(cls.version)
        cls.regular = builder.system_font("Noto Sans:style=Regular")
        cls.bold = builder.system_font("Noto Sans:style=Bold")
        from localize_module import native_bundle_payloads, russian_help_payloads
        cls.replacements = {
            **native_bundle_payloads(cls.upstream), **russian_help_payloads(),
            **builder.localized_graphics(cls.upstream, cls.regular, cls.bold),
        }
        source = (cls.upstream / "buildFile.xml").read_bytes()
        cls.replacements.update(builder.hand_draw_payloads())
        cls.replacements.update(builder.scenario_payloads(cls.upstream, builder.configure_region_menu(source)))
        builder.build(cls.upstream, cls.output, cls.regular, cls.bold)
        cls.module = ZipFile(cls.output)
        cls.addClassCleanup(cls.module.close)

    def test_preserves_runtime_resources_and_scenarios(self):
        count = 0
        for name in self.module.namelist():
            if name in ("rules-ru.pdf", "buildFile.xml", "moduledata") or builder.CARD.fullmatch(Path(name).name):
                continue
            if name in self.replacements:
                self.assertEqual(self.module.read(name), self.replacements[name])
                continue
            with self.subTest(name=name):
                self.assertEqual(self.module.read(name), (self.upstream / name).read_bytes())
            count += 1
        self.assertGreater(count, 400)
        for name in ("Classic10-8.vsav", "DeluxeHistorical10-8.vsav", "Historical10-8.vsav",
                     "PathsOfGlory/POGChatter.class", "Module_es.properties"):
            self.module.getinfo(name)
        self.assertFalse(any(name.startswith((".git/", "docs/", "localization/"))
                             for name in self.module.namelist()))

    def test_adds_rules_without_changing_game_configuration(self):
        source = ElementTree.fromstring(builder.configure_hand_draw(builder.localize_card_count_display(
            builder.configure_region_menu((self.upstream / "buildFile.xml").read_bytes()))))
        target = ElementTree.fromstring(self.module.read("buildFile.xml"))
        self.assertEqual(target.get("version"), self.version)
        target.set("version", source.get("version"))
        rules = [node for node in target.iter() if node.get("pdfFile") == "rules-ru.pdf"]
        self.assertEqual(len(rules), 1)
        for parent in target.iter():
            if rules[0] in list(parent):
                parent.remove(rules[0])
        layers = "VASSAL.build.module.map.LayerControl"
        tooltips = {"Hide/Unhide units": "Показать или скрыть соединения",
                    "Hide/Unhide Trenches": "Показать или скрыть траншеи"}
        for original, localized in zip(source.iter(layers), target.iter(layers), strict=True):
            self.assertEqual(localized.get("tooltip"), tooltips[original.get("tooltip")])
            localized.set("tooltip", original.get("tooltip"))
        for name in ("CardAP", "CardCP"):
            original = next(node for node in source.iter("VASSAL.build.module.PrototypeDefinition")
                            if node.get("name") == name)
            localized = next(node for node in target.iter("VASSAL.build.module.PrototypeDefinition")
                             if node.get("name") == name)
            trait = '\tcalcProp;ActionNo;{GetProperty(GetProperty("Side")+"_AR")};'
            self.assertEqual(localized.text.count(trait), 1)
            localized.text = localized.text.replace(trait, "", 1)
        for tree in (source, target):
            for child in list(tree):
                if child.tag == "VASSAL.i18n.Language":
                    tree.remove(child)
            for node in tree.iter():
                node.tail = None
                if node.text and not node.text.strip():
                    node.text = None
        self.assertEqual(ElementTree.tostring(source), ElementTree.tostring(target))
        self.assertEqual(self.module.read("rules-ru.pdf"),
                         (builder.ROOT / "docs/rules.pdf").read_bytes())

    def test_moduledata_changes_only_version_and_matches_filename(self):
        source = ElementTree.parse(self.upstream / "moduledata").getroot()
        target = ElementTree.fromstring(self.module.read("moduledata"))
        self.assertEqual(target.findtext("version"), self.version)
        self.assertEqual(self.output.name, module_filename(self.version))
        target.find("version").text = source.findtext("version")
        self.assertEqual(ElementTree.tostring(source), ElementTree.tostring(target))

    def test_all_card_faces_replaced_and_decodable(self):
        counts = {"images": 0, "images_es": 0}
        for name in self.module.namelist():
            path = Path(name)
            if path.parent.name not in counts or not builder.CARD.fullmatch(path.name):
                continue
            with self.subTest(name=name):
                data = self.module.read(name)
                self.assertNotEqual(data, (self.upstream / name).read_bytes())
                with card_image(data, path.suffix) as image:
                    image.verify()
            counts[path.parent.name] += 1
        self.assertEqual(counts, {"images": 134, "images_es": 130})

    def test_race_to_sea_and_entrench_keep_their_source_artwork(self):
        # These two often-used faces have the same photo-to-text layout. Keep
        # their source illustration intact while replacing the text and phase.
        for key in ("cp08", "ap12", "cp06"):
            name = f"images/card_{key}.svg"
            with self.subTest(card=key):
                with source_card_image(self.upstream / name) as original:
                    source = original.convert("RGBA")
                with card_image(self.module.read(name), ".svg") as rendered:
                    localized = rendered.convert("RGBA")
                artwork = (36, 90, 337, 222)
                self.assertIsNone(ImageChops.difference(
                    source.crop(artwork).convert("RGB"),
                    localized.crop(artwork).convert("RGB"),
                ).getbbox())
                self.assertGreater(len(set(localized.crop(artwork).getdata())), 100)

    def test_optional_card_old_text_is_erased_and_strip_preserved(self):
        name = "images/card_ap62-Sixtus-Bitterwoods.png"
        with Image.open(self.upstream / name) as raw:
            source = raw.convert("RGBA")
        with card_image(self.module.read(name), ".png") as raw:
            target = raw.convert("RGBA")
        bottom = builder.text_bottom(source, Path(name))
        background = source.getpixel((20, source.height // 2))
        self.assertEqual(set(target.crop((30, bottom - 9, source.width - 30, bottom)).getdata()),
                         {background})
        self.assertIsNone(ImageChops.difference(
            source.crop((0, bottom, source.width, source.height)).convert("RGB"),
            target.crop((0, bottom, target.width, target.height)).convert("RGB")).getbbox())
        with card_image(self.module.read("images/card_cp52.svg"), ".svg") as image:
            self.assertLess(max(image.getpixel((x, 170))[0] - image.getpixel((x, 170))[2]
                                for x in range(40, image.width - 40)), 30)

    def test_replacement_points_are_preserved_on_every_card(self):
        # Fixed coordinates measured on upstream 10.8, independent of text_bottom.
        # Protect the complete digits and strip, including all optional variants.
        special = {"ap27-GreatRetreat-Bitterwoods": 467,
                   "ap48-RoyalTankCorps-Bitterwoods": 449,
                   "ap62-Sixtus-Bitterwoods": 463}
        for source in sorted((self.upstream / "images").iterdir()):
            match = builder.CARD.fullmatch(source.name)
            if not match:
                continue
            with self.subTest(card=source.name):
                with source_card_image(source) as raw:
                    original = raw.convert("RGB")
                # Standard SVG strip starts at y=450; optional PNG strips vary.
                top = special.get(match[1], 450 if source.suffix == ".svg" else 445)
                with card_image(self.module.read("images/" + source.name), source.suffix) as raw:
                    translated = raw.convert("RGB")
                self.assertIsNone(ImageChops.difference(
                    original.crop((25, top, original.width - 25, original.height)),
                    translated.crop((25, top, translated.width - 25, translated.height))).getbbox())

    def test_original_english_descenders_are_removed_above_strips(self):
        # Independent coordinates of English letter tails on the pinned originals.
        for key, suffix, top, bottom in (
            ("ap27", ".svg", 443, 445),
            ("ap48", ".svg", 443, 447),
            ("ap48-RoyalTankCorps-Bitterwoods", ".png", 442, 446),
            ("ap57", ".png", 438, 441),
            ("cp05", ".svg", 443, 446),
            ("cp44", ".svg", 443, 448),
        ):
            with self.subTest(card=key), card_image(
                self.module.read(f"images/card_{key}{suffix}"), suffix
            ) as image:
                background = image.getpixel((20, image.height // 2))
                self.assertEqual(set(image.crop((25, top, image.width - 25, bottom)).getdata()),
                                 {background})

    def test_archive_is_reproducible(self):
        second = Path(self.temp.name) / "second.vmod"
        builder.build(self.upstream, second, self.regular, self.bold)
        self.assertEqual(sha256(self.output.read_bytes()).digest(), sha256(second.read_bytes()).digest())
        self.assertEqual(len(self.module.namelist()), len(set(self.module.namelist())))
        self.assertIsNone(self.module.testzip())


if __name__ == "__main__":
    unittest.main()
