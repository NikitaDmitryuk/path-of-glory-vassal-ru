"""Render the audited Russian player aids for replacement inside a VASSAL archive."""
from __future__ import annotations

import json
from io import BytesIO
from hashlib import sha256
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
from xml.etree import ElementTree

from PIL import Image

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "manifest.json"


def _font_family(font: str | Path) -> str:
    path = Path(font)
    if not path.is_file():
        raise ValueError(f"Font file does not exist: {path}")
    family = subprocess.check_output(
        ["fc-scan", "--format", "%{family}", str(path)], text=True
    ).split(",", 1)[0].strip()
    if not family or any(c in family for c in "'\"{};"):
        raise ValueError(f"Could not identify a safe font family in {path}")
    return family


def _with_fonts(source: bytes, regular: str, bold: str) -> bytes:
    root = ElementTree.fromstring(source)
    style = root.find("{http://www.w3.org/2000/svg}defs/{http://www.w3.org/2000/svg}style")
    if style is None or style.text is None:
        raise ValueError("Aid SVG has no embedded style block")
    style.text = style.text.replace(
        "text{font-family:'Noto Serif','Liberation Serif',serif;",
        f"text{{font-family:'{regular}',serif;",
        1,
    )
    for selector in (".title", ".section", ".head"):
        style.text = style.text.replace(
            f"{selector}{{font-size:",
            f"{selector}{{font-family:'{bold}';font-size:",
            1,
        )
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)


def _png_size(data: bytes) -> tuple[int, int]:
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise ValueError("librsvg returned invalid PNG data")
    return struct.unpack(">II", data[16:24])


def _restore_terrain_icons(rendered, original):
    """Keep the original map symbols at native size in the translated rows."""
    boxes = ((85, 452, 171, 489), (104, 498, 152, 542),
             (104, 546, 152, 591), (104, 594, 152, 638),
             (104, 644, 152, 690), (104, 702, 152, 750),
             (104, 760, 152, 807))
    with Image.open(BytesIO(rendered)) as target, Image.open(original) as source:
        for box, center_y in zip(boxes, range(464, 777, 52)):
            icon = source.crop(box)
            target.paste(icon, (98 - icon.width // 2, center_y - icon.height // 2))
        output = BytesIO()
        target.save(output, "PNG")
        return output.getvalue()


def render_aids(upstream, regular, bold) -> dict[str, bytes]:
    """Return deterministic PNG overrides keyed by module archive path.

    Each Russian aid overrides the matching source asset under both `images/`
    and `images_es/`, so the same player aid appears in either module locale.
    `regular` and `bold` are font file paths, matching the builder API.
    """
    upstream = Path(upstream)
    converter = shutil.which("rsvg-convert")
    if converter is None:
        raise ValueError("rsvg-convert is required (install librsvg)")
    regular_family, bold_family = _font_family(regular), _font_family(bold)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    result: dict[str, bytes] = {}
    with tempfile.TemporaryDirectory(prefix="pog-aids-") as temp:
        temp = Path(temp)
        for item in manifest["assets"]:
            source_path = upstream / "images" / item["source"]
            if not source_path.is_file():
                raise ValueError(f"Pinned source aid is missing: {source_path}")
            if sha256(source_path.read_bytes()).hexdigest() != item["source_sha256"]:
                raise ValueError(f"Pinned source aid changed: {source_path}")
            svg_path = ROOT / item["svg"]
            svg_data = _with_fonts(svg_path.read_bytes(), regular_family, bold_family)
            render_path = temp / item["svg"]
            render_path.write_bytes(svg_data)
            image = subprocess.check_output([converter, str(render_path)])
            if item["source"] == "CombatTables.png":
                image = _restore_terrain_icons(image, source_path)
            if _png_size(image) != tuple(item["dimensions"]):
                raise ValueError(f"Rendered dimensions changed for {item['svg']}")
            for archive_path in item["archive_paths"]:
                if archive_path in result:
                    raise ValueError(f"Duplicate aid archive path: {archive_path}")
                result[archive_path] = image
    return result
