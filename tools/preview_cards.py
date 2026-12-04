"""Export the actual built card faces for visual review; never re-render the text."""
import argparse
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


def export(module_path, output):
    output.mkdir(parents=True, exist_ok=True)
    cards = []
    resources = []
    with ZipFile(module_path) as module:
        names = sorted(name for name in module.namelist() if name.startswith("images/card_")
                       and Path(name).suffix in (".svg", ".png"))
        for name in names:
            data = module.read(name)
            if name.endswith(".svg"):
                element = next(iter(ElementTree.fromstring(data)))
                href = element.get("{http://www.w3.org/1999/xlink}href")
                if not href or not href.startswith("data:image/png;base64,"):
                    raise ValueError(f"Expected embedded PNG: {name}")
                data = b64decode(href.split(",", 1)[1], validate=True)
            key = Path(name).stem.removeprefix("card_")
            with Image.open(BytesIO(data)) as raw:
                image = raw.convert("RGB")
            image.save(output / f"{key}.png")
            cards.append((key, image))
        resource_dir = output / "resources"
        for name in sorted(module.namelist()):
            path = Path(name)
            if path.parent.as_posix() != "images" or path.name.startswith("card_"):
                continue
            data = module.read(name)
            source = ROOT / "upstream/PathsOfGlory" / name
            if source.is_file() and source.read_bytes() == data:
                continue
            try:
                with Image.open(BytesIO(data)) as raw:
                    image = raw.convert("RGBA")
            except Exception:
                continue
            resource_dir.mkdir(exist_ok=True)
            filename = path.name + ".png"
            image.save(resource_dir / filename)
            resources.append("resources/" + filename)
    if not cards:
        raise ValueError("No card faces found in the module")
    sheets = []
    for offset in range(0, len(cards), 16):
        page = cards[offset:offset + 16]
        sheet = Image.new("RGB", (4 * 400, ((len(page) + 3) // 4) * 560), "white")
        for index, (key, image) in enumerate(page):
            x, y = index % 4 * 400, index // 4 * 560
            ImageDraw.Draw(sheet).text((x + 10, y + 6), key, fill="black")
            sheet.paste(image, (x + 10, y + 28))
        filename = f"sheet-{offset // 16 + 1:02d}.png"
        sheet.save(output / filename)
        sheets.append(filename)
    manifest = {"module": module_path.name, "sha256": sha256(module_path.read_bytes()).hexdigest(),
                "card_count": len(cards), "cards": [key + ".png" for key, _ in cards],
                "sheets": sheets, "resources": resources, "resource_count": len(resources)}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"{output}: {len(cards)} cards, {len(sheets)} sheets; manifest.json records the module hash")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--module", type=Path, default=ROOT / "dist/Paths_of_Glory_10.8_ru.vmod")
    parser.add_argument("--output", type=Path, default=ROOT / "dist/previews")
    args = parser.parse_args()
    export(args.module, args.output)
