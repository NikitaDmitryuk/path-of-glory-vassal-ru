"""Render deterministic Russian overlays for the two player-panel images."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


CONFIG_PATH = Path(__file__).parent / "localization" / "ru" / "panels.json"


def _resolve_image_dir(upstream: str | Path) -> Path:
    path = Path(upstream)
    if (path / "images").is_dir():
        return path / "images"
    if path.name == "images" and path.is_dir():
        return path
    raise FileNotFoundError(f"cannot find upstream images under {path}")


def _font(path: str | Path | ImageFont.FreeTypeFont, size: int) -> ImageFont.FreeTypeFont:
    if isinstance(path, (str, Path)):
        return ImageFont.truetype(str(path), size=size)
    return ImageFont.truetype(path.path, size=size)


def _wrap_line(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if font.getlength(candidate) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _layout(text: str, font_path: str | Path | ImageFont.FreeTypeFont,
            rect: tuple[int, int, int, int], area: dict[str, Any]):
    x, y, width, height = rect
    pad = int(area.get("padding", 3))
    max_width = width - 2 * pad
    explicit = text.split("\n")
    for size in range(int(area["max_size"]), int(area["min_size"]) - 1, -1):
        font = _font(font_path, size)
        lines: list[str] = []
        for line in explicit:
            lines.extend(_wrap_line(line, font, max_width))
        boxes = [font.getbbox(line) for line in lines]
        heights = [max(1, b[3] - b[1]) for b in boxes]
        gap = int(area.get("line_gap", 1))
        total_height = sum(heights) + gap * max(0, len(lines) - 1)
        if total_height <= height - 2 * pad and all(font.getlength(line) <= max_width for line in lines):
            return font, lines, boxes, heights, gap, pad
    raise ValueError(f"text does not fit mask {rect}: {text!r}")


def _paint(image: Image.Image, area: dict[str, Any], fonts: dict[str, Any]) -> None:
    x, y, width, height = map(int, area["rect"])
    rect = (x, y, width, height)
    font_path = fonts[area.get("font", "regular")]
    font, lines, boxes, heights, gap, pad = _layout(area["text"], font_path, rect, area)
    draw = ImageDraw.Draw(image)
    draw.rectangle((x, y, x + width - 1, y + height - 1), fill=area["fill"])
    total_height = sum(heights) + gap * max(0, len(lines) - 1)
    cursor_y = y + (height - total_height) // 2
    align = area.get("align", "center")
    for line, bbox, line_height in zip(lines, boxes, heights):
        line_width = bbox[2] - bbox[0]
        if align == "left":
            cursor_x = x + pad - bbox[0]
        else:
            cursor_x = x + (width - line_width) // 2 - bbox[0]
        draw.text((cursor_x, cursor_y - bbox[1]), line, fill=area.get("ink", "#171512"), font=font)
        cursor_y += line_height + gap


def render_panels(upstream: str | Path,
                  regular: str | Path | ImageFont.FreeTypeFont,
                  bold: str | Path | ImageFont.FreeTypeFont) -> dict[str, bytes]:
    """Return archive paths mapped to fully rendered PNG bytes.

    ``upstream`` may be the module root or its ``images`` directory. ``regular``
    and ``bold`` are the font files used by the card renderer.
    """
    image_dir = _resolve_image_dir(upstream)
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    fonts = {"regular": regular, "bold": bold}
    payload: dict[str, bytes] = {}
    for filename, spec in config.items():
        source = Image.open(image_dir / filename)
        expected = tuple(spec["size"])
        if source.size != expected:
            raise ValueError(f"{filename}: expected {expected}, found {source.size}")
        image = source.copy()
        for area in spec["areas"]:
            _paint(image, area, fonts)
        output = io.BytesIO()
        image.save(output, format="PNG")
        png = output.getvalue()
        payload[f"images/{filename}"] = png
        payload[f"images_es/{filename}"] = png
    return payload
