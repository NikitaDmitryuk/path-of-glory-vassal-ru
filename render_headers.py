"""Translate the phase bar and optional flag on Paths of Glory cards."""
from pathlib import Path
import re

from PIL import Image, ImageDraw, ImageFont

PHASES = {
    **{n: "МОБИЛИЗАЦИЯ" for n in list(range(1, 15)) + [56, 57]},
    **{n: "ОГРАНИЧЕННАЯ ВОЙНА" for n in list(range(15, 35)) + list(range(58, 62))},
    **{n: "ТОТАЛЬНАЯ ВОЙНА" for n in list(range(35, 56)) + list(range(62, 66))},
}


def _dominant_color(image, box):
    colors = image.crop(box).getcolors((box[2] - box[0]) * (box[3] - box[1]))
    opaque = [(count, color) for count, color in colors if color[3] > 200]
    return max(opaque or colors)[1]


def _fit_font(draw, text, font_path, width, height, maximum, minimum):
    for size in range(maximum, minimum - 1, -1):
        font = ImageFont.truetype(str(font_path), size)
        box = draw.textbbox((0, 0), text, font=font)
        if box[2] - box[0] <= width and box[3] - box[1] <= height:
            return font
    raise ValueError(f"Заголовок не помещается на карте: {text}")


def _draw(image, rect, text, font_path, size, fill, ink, min_size=6):
    draw = ImageDraw.Draw(image)
    x0, y0, x1, y1 = rect
    draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=fill)
    font = _fit_font(draw, text, font_path, x1 - x0, y1 - y0, size, min_size)
    draw.text(((x0 + x1) / 2, (y0 + y1) / 2), text, font=font, fill=ink, anchor="mm")


def translate_card_header(image, face, regular, bold):
    """Translate a card's war-commitment phase, preserving its left cost field.

    ``image`` is modified in place and returned. ``face`` may be an image path
    or a filename. Source coordinates use half-open rectangles.
    """
    name = Path(face).name
    match = re.fullmatch(r"card_(?:ap|cp)(\d{2})(?:[-_][^.]+)?\.(?:png|svg)", name)
    if not match:
        return image
    number = int(match.group(1))
    phase = PHASES.get(number)
    if phase is None:
        raise ValueError(f"Неизвестный этап войны у карты {name}")

    phase_box = (104, 49, 337, 80)
    _draw(image, phase_box, phase, bold, 20, _dominant_color(image, phase_box), "white", 11)
    if number >= 56 or "Bitterwoods" in name:
        optional_box = (286, 33, 336, 46)
        _draw(image, optional_box, "ВАРИАНТ", bold, 9, _dominant_color(image, optional_box), "#171512", 6)
    return image
