"""Build the standalone Paths of Glory module with Russian card faces."""
import argparse
from base64 import b64encode
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from PIL import Image, ImageDraw, ImageFont
from localization.ru.aids.render_aids import render_aids
from render_panels import render_panels
from render_headers import translate_card_header

from module_version import effective_version, module_path

from localize_module import (
    configure_action_number_reports, configure_localization, native_bundle_payloads, russian_help_payloads,
)
from inventory_localization import localize_card_count_display
from hand_draw import configure_hand_draw, hand_draw_payloads
from region_menu import configure_region_menu
from scenario_region_menu import scenario_payloads

ROOT = Path(__file__).resolve().parent
CARD = re.compile(r"card_((?:ap|cp)\d\d[^.]*)\.(svg|png)")
COMBAT_MARK = re.compile(r"(?<!\w)БК(?!\w)")
COMBAT_MARK_INK = "#a51e26"
# These original faces put the event title above the usual y=222 baseline.
TEXT_TOP = {
    "ap09": 212, "ap17": 215, "ap30": 192, "ap45": 186,
    "ap46": 206, "ap48": 208, "ap48-RoyalTankCorps-Bitterwoods": 207,
    "ap51": 210, "ap54": 203, "cp02": 213, "cp10": 211,
    "cp24": 204, "cp26": 195, "cp29": 207, "cp31": 181,
    "cp45": 188, "cp47": 174, "cp52": 165, "cp55": 179, "cp60": 204,
}
TEXT_BOTTOM = {
    "ap27": 445, "ap27-GreatRetreat-Bitterwoods": 461,
    "ap48": 447, "ap48-RoyalTankCorps-Bitterwoods": 446,
    "ap57": 441, "ap62-Sixtus-Bitterwoods": 462,
    "cp05": 446, "cp44": 448,
}


def load_translations(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Повторный ключ перевода: {key}")
            if not isinstance(value, list) or len(value) != 2 or not all(
                isinstance(text, str) and text.strip() for text in value
            ):
                raise ValueError(f"Нужны непустые заголовок и текст: {key}")
            result[key] = value
        return result

    translations = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    if not isinstance(translations, dict):
        raise ValueError("Переводы должны быть JSON-объектом")
    return translations


def wrap(draw, text, font, width):
    lines = []
    line = ""
    for word in text.split():
        if draw.textlength(word, font=font) > width:
            raise ValueError(f"Слово не помещается в строку: {word}")
        candidate = f"{line} {word}".strip()
        if line and draw.textlength(candidate, font=font) > width:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    return lines


def text_bottom(image, face):
    """Pinned 10.8 layouts: keep the entire strip, including its pale bevel."""
    key = CARD.fullmatch(face.name)[1]
    return TEXT_BOTTOM.get(key, image.height - 82)


def normalize_svg_data_uris(source):
    """Repair the upstream ``data:img/...`` typo before rasterization.

    Some 10.8 cards use the nonstandard ``img`` media-type prefix. A few
    librsvg versions accept it while others silently discard the embedded
    illustration, so normalize data URIs before calling the external renderer.
    """
    return re.sub(rb"data:img/([A-Za-z0-9.+-]+);base64,",
                  rb"data:image/\1;base64,", source)


def validate_artwork(image, face):
    """Fail if source rasterization lost the card's illustration."""
    width, height = image.size
    artwork = image.crop((40, 95, width - 40, min(220, height - 82)))
    alpha = artwork.getchannel("A")
    opaque = sum(value == 255 for value in alpha.getdata()) / (artwork.width * artwork.height)
    colors = len(set(artwork.convert("RGB").getdata()))
    if opaque < 0.95 or colors < 100:
        raise ValueError(f"Не удалось прочитать иллюстрацию карты {face.name}")


def draw_card_heading(draw, line, font, center, top, ink):
    marker = COMBAT_MARK.search(line)
    if marker is None:
        draw.text((center, top), line, font=font, fill=ink, anchor="mt")
        return

    left = center - font.getlength(line) / 2
    # Keep one baseline for the title, marker and any following war status.
    y = top - font.getbbox(line)[1]
    start, end = marker.span()
    for offset, text, color in (
        (0, line[:start], ink),
        (start, marker.group(), COMBAT_MARK_INK),
        (end, line[end:], ink),
    ):
        draw.text((left + font.getlength(line[:offset]), y), text,
                  font=font, fill=color, anchor="la")


def render(face, title, body, regular, bold):
    if face.suffix == ".svg":
        source = BytesIO(subprocess.check_output(
            ["rsvg-convert"], input=normalize_svg_data_uris(face.read_bytes())
        ))
    else:
        source = face
    with Image.open(source) as source_image:
        image = source_image.convert("RGBA")
    validate_artwork(image, face)
    width, height = image.size
    draw = ImageDraw.Draw(image)
    background = image.getpixel((20, height // 2))
    ink = "#211e1a"
    # Clear the whole original text, including low lines on optional PNG faces.
    bottom = text_bottom(image, face)
    clear_top = TEXT_TOP.get(CARD.fullmatch(face.name)[1], 222)
    for size in range(17, 11, -1):
        heading_font = ImageFont.truetype(bold, size + 3)
        body_font = ImageFont.truetype(regular, size)
        headings = wrap(draw, title, heading_font, width - 58)
        lines = wrap(draw, body, body_font, width - 58)
        needed = (size + 8) * len(headings) + 10 + (size + 4) * len(lines)
        top = min(clear_top, bottom - needed - 14)
        if top >= 165:
            break
    else:
        raise ValueError(f"Мелкий текст или переполнение на карте {face.name}")

    draw.rectangle((13, top, width - 14, bottom - 1), fill=background)
    y = top + 8
    for line in headings:
        draw_card_heading(draw, line, heading_font, width / 2, y, ink)
        y += size + 8
    y += 10
    for line in lines:
        draw.text((width / 2, y), line, font=body_font, fill=ink, anchor="mt")
        y += size + 4

    translate_card_header(image, face, regular, bold)

    buffer = BytesIO()
    image.save(buffer, "PNG", optimize=True)
    return buffer.getvalue(), width, height


def card_bytes(asset, suffix):
    pixels, width, height = asset
    if suffix == ".png":
        return pixels
    encoded = b64encode(pixels).decode("ascii")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}">'
        f'<image width="{width}" height="{height}" '
        f'xlink:href="data:image/png;base64,{encoded}"/></svg>'
    ).encode()


def add_russian_rules(build_file):
    original = b'<VASSAL.build.module.documentation.BrowserPDFFile pdfFile="PoG-Deluxe Rules 2022 Final.pdf" title="Rulebook - Final Rules, Deluxe 2022 Edition"/>'
    if build_file.count(original) != 1:
        raise ValueError("Не найдена запись английских правил в buildFile.xml")
    russian = (
        '<VASSAL.build.module.documentation.BrowserPDFFile '
        'pdfFile="rules-ru.pdf" title="Правила игры на русском"/>'
    ).encode("utf-8")
    return build_file.replace(original, original + b"\n        " + russian, 1)


def localize_layer_tooltips(build_file):
    # Both unnamed LayerControl components share one native key in VASSAL 3.8.2.
    for source, translated in (
        ("Hide/Unhide units", "Показать или скрыть соединения"),
        ("Hide/Unhide Trenches", "Показать или скрыть траншеи"),
    ):
        pattern = rb'(<VASSAL\.build\.module\.map\.LayerControl\b[^>]*\btooltip=")' + source.encode("ascii") + rb'(?=")'
        build_file, count = re.subn(pattern, lambda match: match[1] + translated.encode("utf-8"), build_file)
        if count != 1:
            raise ValueError(f"Expected one LayerControl tooltip with text {source!r}")
    return build_file


def localized_graphics(upstream, regular, bold):
    result = {}
    for renderer in (render_aids, render_panels):
        additions = renderer(upstream, regular, bold)
        if result.keys() & additions.keys():
            raise ValueError("Повторяющийся ресурс локализации")
        result.update(additions)
    return result


def build(upstream, output, regular, bold, version=None):
    version = effective_version(version, upstream)
    if output.suffix.lower() != ".vmod":
        raise ValueError("Выходной файл должен иметь расширение .vmod")
    if not shutil.which("rsvg-convert"):
        raise ValueError("Не найден rsvg-convert; установите librsvg (см. README.md)")
    translations = load_translations(ROOT / "localization/ru/cards.json")
    faces = {}
    for path in sorted((upstream / "images").iterdir()):
        match = CARD.fullmatch(path.name)
        if match:
            if match[1] in faces:
                raise ValueError(f"Два исходных изображения карты: {match[1]}")
            faces[match[1]] = path
    if len(faces) != 134 or faces.keys() != translations.keys():
        missing = sorted(faces.keys() - translations.keys())
        extra = sorted(translations.keys() - faces.keys())
        raise ValueError(f"Несовпадение списка из 134 карт. Пропущены: {missing}. Лишние: {extra}.")

    rendered = {
        key: render(face, *translations[key], regular, bold)
        for key, face in faces.items()
    }
    build_file = (upstream / "buildFile.xml").read_bytes()
    build_file, count = re.subn(rb'(<VASSAL\.build\.GameModule\b[^>]*\bversion=")[^"]+(?=")',
                                lambda match: match[1] + version.encode(), build_file, count=1)
    if count != 1:
        raise ValueError("Missing module version in buildFile.xml")
    moduledata = (upstream / "moduledata").read_bytes()
    moduledata, count = re.subn(rb"<version>[^<]+</version>", f"<version>{version}</version>".encode(), moduledata)
    if count != 1:
        raise ValueError("Expected one module version in moduledata")
    build_file = configure_region_menu(localize_layer_tooltips(build_file))
    replacement = {"buildFile.xml": configure_action_number_reports(configure_localization(add_russian_rules(
                       localize_card_count_display(build_file)))),
                   "moduledata": moduledata}
    replacement["buildFile.xml"] = configure_hand_draw(replacement["buildFile.xml"])
    replacement.update(hand_draw_payloads())
    replacement.update(native_bundle_payloads(upstream))
    replacement.update(scenario_payloads(upstream, replacement["buildFile.xml"]))
    replacement.update(russian_help_payloads())
    replacement.update(localized_graphics(upstream, regular, bold))
    ElementTree.fromstring(replacement["buildFile.xml"])
    for folder in ("images", "images_es"):
        for path in (upstream / folder).iterdir():
            match = CARD.fullmatch(path.name)
            if match:
                name = path.relative_to(upstream).as_posix()
                replacement[name] = card_bytes(rendered[match[1]], path.suffix)

    files = [
        upstream / name
        for name in ("buildFile.xml", "moduledata", "Module_es.properties")
    ]
    for pattern in ("*.html", "*.vsav", "*.pdf"):
        files.extend(sorted(upstream.glob(pattern)))
    for directory in ("images", "images_es", "help", "help_es", "PathsOfGlory"):
        files.extend(sorted(p for p in (upstream / directory).rglob("*") if p.is_file()))
    payload = {file.relative_to(upstream).as_posix(): file for file in files}
    payload["rules-ru.pdf"] = ROOT / "docs/rules.pdf"
    for name in replacement:
        payload.setdefault(name, None)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        archive = Path(temp) / output.name
        with ZipFile(archive, "w", ZIP_DEFLATED, compresslevel=3) as module:
            for name, file in sorted(payload.items()):
                info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                data = replacement[name] if name in replacement else file.read_bytes()
                module.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=3)
        with ZipFile(archive) as module:
            invalid = module.testzip()
            if invalid:
                raise ValueError(f"Ошибка проверки архива: {invalid}")
        archive.replace(output)
    print(f"{output}: {len(faces)} русских лицевых сторон")


def system_font(family):
    return subprocess.check_output(["fc-match", "-f", "%{file}", family], text=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, default=ROOT / "upstream/PathsOfGlory")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--version", help="Four-part RU version (default: MODULE_VERSION or upstream base + .0)")
    parser.add_argument("--regular")
    parser.add_argument("--bold")
    args = parser.parse_args()
    if not (args.upstream / "buildFile.xml").is_file():
        parser.error("Исходники модуля не найдены. См. раздел «Сборка» в README.md.")
    build(
        args.upstream, args.output or module_path(args.version, args.upstream),
        args.regular or system_font("Noto Sans:style=Regular"),
        args.bold or system_font("Noto Sans:style=Bold"),
        version=args.version,
    )
