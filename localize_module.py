"""Native VASSAL display translations; never rewrite game identifiers or piece types.

VASSAL 3.8.2 cannot select the root bundle through Translation: an empty
locale produces Module_.properties while Localization expects Module.properties.
Use Russian aliases for every supported engine language plus Russian instead.
The application's locale and the English gameplay identifiers remain untouched.
"""
from collections import Counter
import json
from pathlib import Path
import re
from xml.etree import ElementTree

from inventory_localization import COUNT_TITLE, ORIGINAL_NAME

ROOT = Path(__file__).resolve().parent
BUNDLE = ROOT / "localization/ru/Module_ru.properties"
# Verified against VASSAL 3.8.2 Resources constructor; the Java check detects drift.
NATIVE_LANGUAGES = ("da", "de", "en", "es", "fr", "it", "ja", "ko", "nl", "pl", "ru", "zh")
HELP_NAMES = ("HowToPlay.html", "notes.html", "updatingmodule.html")
TOKEN = re.compile(r"\$[^$]*\$|\{\d+(?:,[^{}]*)?\}")
TAG = re.compile(r"<[^>]*>")
CARD_REPORT_DETAIL = "<i><b>$BasicName$:</b> $CardText$</i>"
HAND_REVEAL_REPORTS = (
    '<span style="color:#4b4b4b;"><b>$Ops$ / $RevealName$ </b>- $Extra$$CardText$',
    '~<b>$Ops$ / $RevealName$ </b>- $Extra$$CardText$',
)
DECK_LABELS = {
    "Discard Pile": "Сброс",
    "Limited War Deck": "Ограниченная война",
    "Total War Deck": "Тотальная война",
    "Removed Cards": "Удалённые карты",
    "AP Combat Cards": "БК союзников",
    "CP Combat Cards": "БК ЦД",
}


def _unescape(value):
    def replace(match):
        token = match[1]
        if token.startswith("u"):
            return chr(int(token[1:], 16))
        return {"n": "\n", "r": "\r", "t": "\t", "f": "\f"}.get(token, token)
    return re.sub(r"\\(u[0-9a-fA-F]{4}|.)", replace, value)


def read_properties(path):
    """Read our deterministic Java Properties subset, rejecting duplicate keys.

    ISO-8859-1 plus Unicode escapes also reads the upstream Properties.store
    donor. Multiline entries are joined according to Java's continuation rule.
    """
    result = {}
    pending = ""
    for raw in Path(path).read_text(encoding="iso-8859-1").splitlines():
        line = pending + (raw.lstrip() if pending else raw)
        if (len(line) - len(line.rstrip("\\"))) % 2:
            pending = line[:-1]
            continue
        pending = ""
        if not line.strip() or line.lstrip().startswith(("#", "!")):
            continue
        match = re.search(r"(?<!\\)(?:\\\\)*[=:]", line)
        if not match:
            raise ValueError(f"Expected a Properties key/value pair: {line[:80]}")
        split = match.end() - 1
        key, value = _unescape(line[:split]), _unescape(line[split + 1:].lstrip())
        if key in result:
            raise ValueError(f"Duplicate native translation key: {key}")
        result[key] = value
    if pending:
        raise ValueError("Unfinished Properties continuation")
    return result


def _configure_name(node):
    tag = node.tag.rsplit(".", 1)[-1]
    attribute = {"Map": "mapName", "PlayerHand": "mapName", "DrawPile": "name",
                 "MassKeyCommand": "name", "Flare": "flareName", "ChessClock": "side", "CounterDetailViewer": "description",
                 "ToolbarMenu": "description", "BrowserPDFFile": "title", "HelpFile": "title",
                 "AboutScreen": "title", "Chart": "chartName", "HtmlChart": "chartName",
                 "TabWidget": "entryName", "PanelWidget": "entryName", "ListWidget": "entryName"}.get(tag, "name")
    return node.get(attribute, "")


def source_catalog(upstream, extra_keys=()):
    """Resolve native keys against the pinned English XML, not Spanish values.

    Piece keys contain their English source verbatim. Component keys come from
    the donor's native key inventory and current named XML ancestry. Stale or
    ambiguous donor entries are omitted rather than guessed.
    """
    upstream = Path(upstream)
    donor = read_properties(upstream / "Module_es.properties")
    root = ElementTree.parse(upstream / "buildFile.xml").getroot()
    ancestry = {}
    def visit(node, parents):
        ancestry[node] = parents
        for child in node:
            visit(child, parents + [node])
    visit(root, [])
    keys = set(donor) | set(extra_keys)
    keys.update(card_description_keys(root))
    keys.update(key.replace("Clear Move History (ALT CTRL M)", "Clear Move History (CTRL SHIFT M)")
                for key in donor if "Clear Move History" in key)
    keys.update(key.replace("..GlobalKeyCommand.", "..MassKeyCommand.")
                for key in donor if key.startswith("PlayerHand."))
    # The donor predates the current English PDF menu component.
    for node in root.iter("VASSAL.build.module.documentation.BrowserPDFFile"):
        keys.add(f"Documentation..BrowserPDFFile.{node.get('title')}.title")
    index = {}
    for node in root.iter():
        for attribute in node.attrib:
            index.setdefault((node.tag.rsplit(".", 1)[-1], attribute), []).append(node)
    catalog = {}
    for key in keys:
        if key.startswith("Piece."):
            catalog[key] = key[6:]
            continue
        if key in root.attrib:
            catalog[key] = root.get(key)
            continue
        parts = key.split("..")
        try:
            component, attr = parts[-1].rsplit(".", 1)
        except ValueError:
            # HidePiecesButton predates the usual class.attribute suffix and
            # concatenates its prefix with the attribute name.
            if parts[-1] != "HidePiecestooltip":
                continue
            component, attr = "HidePiecesButton", "tooltip"
        if component.startswith(("Map.", "PlayerHand.")) and attr in {"boardPrompt", "title"}:
            # BoardPicker has an empty native prefix, so its owning map supplies the key.
            segments = parts[:-1] + [component, "BoardPicker"]
            component = "BoardPicker"
        else:
            segments = parts[:-1] + [component]
        matches = []
        for node in index.get((component.split(".", 1)[0], attr), []):
            chain = ancestry[node][1:] + [node]
            pos = 0
            for item in chain:
                short = item.tag.rsplit(".", 1)[-1]
                segment = segments[pos]
                if segment == short or segment == short + "." + _configure_name(item):
                    pos += 1
                    if pos == len(segments):
                        if item is node:
                            matches.append(node.get(attr))
                        break
        if len(set(matches)) == 1:
            catalog[key] = matches[0]
    return catalog


def validate_bundle(translations, sources):
    """Catch typoed native keys and damaged executable/report placeholders."""
    for key, translated in translations.items():
        if key not in sources:
            raise ValueError(f"Native key absent or ambiguous in pinned English source: {key}")
        original = sources[key]
        for label, pattern in (("placeholders", TOKEN), ("HTML", TAG), ("numbers", re.compile(r"\d+"))):
            expected, actual = pattern.findall(original), pattern.findall(translated)
            if (Counter(expected) != Counter(actual) if label == "placeholders" else expected != actual):
                raise ValueError(f"Changed {label} in native translation: {key}")
        if original.startswith(("!", "~", "`")) and translated[:1] != original[:1]:
            raise ValueError(f"Changed custom chatter prefix in native translation: {key}")
        if not translated.strip():
            raise ValueError(f"Empty native translation: {key}")


def configure_localization(build_file):
    """Register Russian display bundles for each supported application language."""
    root = ElementTree.fromstring(build_file)
    languages = root.findall("VASSAL.i18n.Language")
    if len(languages) != 1:
        raise ValueError("Expected one native Language component in pinned buildFile.xml")
    language = languages[0]
    registrations = list(language)
    if any(n.tag != "VASSAL.i18n.Translation" for n in registrations):
        raise ValueError("Unexpected child in native Language component")
    locales = {n.get("locale") for n in registrations}
    if locales not in ({"es,"}, {code + "," for code in NATIVE_LANGUAGES}):
        raise ValueError(f"Unexpected source native locales: {sorted(locales)}")
    # Edit the small original element in place, avoiding XML reserialization of
    # serialized piece definitions, expressions and other immutable settings.
    replacement = ("<VASSAL.i18n.Language>\n" + "".join(
        f'        <VASSAL.i18n.Translation locale="{code},"/>\n'
        for code in NATIVE_LANGUAGES) + "    </VASSAL.i18n.Language>").encode("ascii")
    pattern = rb'<VASSAL\.i18n\.Language>.*?</VASSAL\.i18n\.Language>'
    result, count = re.subn(pattern, lambda _: replacement, build_file, flags=re.DOTALL)
    if count != 1:
        raise ValueError("Cannot locate native Language component")
    return result


def native_bundle_payloads(upstream, bundle=BUNDLE):
    """Russian aliases, plus the untouched donor bundle under an archival path."""
    paths = [Path(bundle)]
    if Path(bundle) == BUNDLE:
        paths.extend(BUNDLE.with_name(name) for name in
                     ("game_reports.properties", "hand_buttons.properties"))
    translations = {}
    for path in paths:
        entries = read_properties(path)
        if translations.keys() & entries.keys():
            raise ValueError(f"Duplicate translation across bundles: {path.name}")
        translations.update(entries)
    validate_bundle(translations, source_catalog(upstream, translations))
    data = b"\n".join(path.read_bytes() for path in paths)
    if Path(bundle) == BUNDLE:
        localize_report_fields(translations)
        # Inventory's native keys follow its display name in the built module.
        original_prefix = f"Inventory.{ORIGINAL_NAME}."
        localized_prefix = f"Inventory.{COUNT_TITLE}."
        for key in tuple(translations):
            if key.startswith(original_prefix):
                translations[localized_prefix + key[len(original_prefix):]] = translations.pop(key)
        # Labeler renders localized HTML even for labels embedded in saved scenarios.
        for key, label in DECK_LABELS.items():
            translations[f"Piece.{key}"] = f'<html><span style="font-size: 28pt">{label}</span></html>'
        data = "\n".join(
            f"{_property_escape(key, key_field=True)}={_property_escape(value)}"
            for key, value in translations.items()
        ).encode("ascii") + b"\n"
    result = {f"Module_{code}.properties": data for code in NATIVE_LANGUAGES}
    result["original-localization/Module_es.properties"] = (Path(upstream) / "Module_es.properties").read_bytes()
    return result


def _property_escape(value, *, key_field=False):
    parts = []
    for i, char in enumerate(value):
        if char in "\\=:#! " and (key_field or char == "\\" or i == 0):
            parts.append("\\" + char)
        elif not " " <= char <= "~":
            units = char.encode("utf-16-be")
            parts.extend(f"\\u{units[j:j+2].hex()}" for j in range(0, len(units), 2))
        else:
            parts.append(char)
    return "".join(parts)


def localize_report_fields(translations):
    """Resolve visible report values through native lookup despite the raw Report Action properties."""
    body = "Piece." + CARD_REPORT_DETAIL
    translations[body] = CARD_REPORT_DETAIL
    for template in HAND_REVEAL_REPORTS:
        translations["Piece." + template] = template
    hand_reveals = {"Piece." + template for template in HAND_REVEAL_REPORTS}
    for key, template in list(translations.items()):
        marker = key.startswith(("Piece.!<b>$BasicName$ marker placed at ",
                                 "Piece.?<b>$BasicName$ marker placed at Turn "))
        card_play = key.startswith(("Piece.<b>Allied Powers play #$CardNum$",
                                    "Piece.<b>Central Powers play #$CardNum$",
                                    "Piece.Central Powers play #$CardNum$"))
        if not (key == body or key in hand_reveals or card_play or marker):
            continue
        terms = []
        for i, part in enumerate(re.split(r"\$([^$]+)\$", template)):
            if i % 2 == 0:
                terms.append(json.dumps(part, ensure_ascii=False))
            elif part in {"BasicName", "CardText"}:
                terms.append(f'VASSAL.i18n.Localization.getInstance().translate("Piece." + {part}, {part})')
            elif part == "Extra" and key in hand_reveals:
                terms.append(
                    'VASSAL.i18n.Localization.getInstance().translate("Piece." + Extra, Extra) + '
                    '((Extra != "" && CardText != "" && !Extra.endsWith(" ")) ? " " : "")'
                )
            elif part == "RevealName":
                # The prototype appends war status and combat markers to BasicName.
                terms.append(
                    '(RevealName.startsWith(BasicName) ? '
                    'VASSAL.i18n.Localization.getInstance().translate("Piece." + BasicName, BasicName) + '
                    'RevealName.substring(BasicName.length()).replace(" (CC)", " (БК)") : RevealName)'
                )
            elif part == "location":
                terms.append('(location.matches("Turn [0-9]+") ? "ячейку хода " + location.substring(5) : location)')
            else:
                terms.append(part)
        translations[key] = "{" + " + ".join(terms) + "}"


def card_description_keys(root):
    """Read the actual translatable CardText traits, including keys absent in the donor."""
    for slot in root.iter("VASSAL.build.widget.CardSlot"):
        match = re.search(r"(?:^|[\t/])locmsg;CardText;;([^\t]+)", slot.text or "")
        if match:
            yield "Piece." + match[1].rstrip("\\").replace("\\/", "/")


def russian_help_payloads():
    """Replace both native HTML paths, preserving their embedded resource URLs."""
    result = {}
    for name in HELP_NAMES:
        data = (ROOT / "localization/ru/help" / name).read_bytes()
        for prefix in ("", "help/", "help_es/"):
            result[prefix + name] = data
    return result
