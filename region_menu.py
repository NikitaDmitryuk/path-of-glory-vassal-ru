"""Build-time, native VASSAL shortcuts to the pinned Empty Space actions.

Only Unit_MAIN is wrapped. Empty Space, piece IDs, scenarios and Java classes
are preserved. Saved games with already expanded unit traits need VASSAL's
Refresh Counters to acquire the new menu; loading alone is not an upgrade.
"""

import html
import re
from xml.etree import ElementTree as ET

PROTOTYPE = "VASSAL.build.module.PrototypeDefinition"
MENU = "Управление регионом"
# Labels are deliberately distinct from unit commands; physical shortcuts are
# sent ONLY to the region's invisible Empty Space counter, never to the unit.
ACTIONS = (
    ("Контроль Антанты", "65,130", "Place AP Control"),
    ("Контроль Центральных держав", "67,130", "Place CP Control"),
    ("Окоп Антанты", "65,520", "Place AP Trench"),
    ("Окоп Центральных держав", "67,520", "Place CP Trench"),
    ("Осада крепости", "83,130", "Place Besieged Marker"),
    ("Крепость разрушена", "70,130", "Place Fort Destroyed Marker"),
    ("Нет снабжения: Антанта", "79,130", "Place OOS Marker (AP)"),
    ("Нет снабжения: Центральные державы", "79,520", "Place OOS Marker (CP)"),
    ("Бросок на окоп", "84,130", "Place Trench Roll"),
    ("Удалить маркеры региона", "68,130", "Delete all markers here"),
)
PREFIX = "RU_Region_"
# Blank names distinguish the genuine invisible counters from named map-patch
# counters which also inherit Empty Space. CURLOC additionally limits the map.
# MenuDisplayer dispatches a popup action to every selected piece in KeyBuffer.
# The engine counts from one during that gesture and uses zero for direct events.
TARGET = '{Space=="Y" && BasicName=="" && UiPieceIndex<=1}'
UNAVAILABLE = '{CurrentMap!="Map" || (CurrentZone!="Europe" && CurrentZone!="Near East")}'


def _encode(tokens, delimiter):
    def escape(token):
        value = token.replace(delimiter, "\\" + delimiter)
        if token.startswith("\\") or (token.startswith("'") and token.endswith("'")):
            value = "'" + value + "'"
        return value
    return delimiter.join(escape(token) for token in tokens)


def _decode(value, delimiter):
    """The subset of SequenceEncoder used by serialized native piece traits."""
    result, token, index = [], [], 0
    while index < len(value):
        char = value[index]
        if char == "\\" and index + 1 < len(value) and value[index + 1] == delimiter:
            token.append(delimiter)
            index += 2
            continue
        if char == delimiter:
            text = "".join(token)
            result.append(text[1:-1] if text.startswith("'") and text.endswith("'") else text)
            token = []
        else:
            token.append(char)
        index += 1
    text = "".join(token)
    result.append(text[1:-1] if text.startswith("'") and text.endswith("'") else text)
    return result


def _traits(serialized):
    fields = _decode(serialized, "/")
    if len(fields) != 4 or fields[:2] != ["+", "null"]:
        raise ValueError("Unexpected serialized native prototype format")
    current = fields[2]
    result = []
    while True:
        parts = _decode(current, "\t")
        result.append(parts[0])
        if len(parts) == 1:
            return result
        if len(parts) != 2:
            raise ValueError("Unexpected native trait nesting")
        current = parts[1]


def _wrap(serialized, traits):
    fields = _decode(serialized, "/")
    if len(fields) != 4 or fields[:2] != ["+", "null"]:
        raise ValueError("Unexpected serialized native prototype format")
    for trait in reversed(traits):
        fields[2] = _encode([trait, fields[2]], "\t")
        fields[3] = _encode(["", fields[3]], "\t")
    return _encode(fields, "/")


def _restrictions(empty, keys):
    """Mirror native availability on troops, while the target still enforces it."""
    shortcuts = {key: named for (_, key, _), named in zip(ACTIONS, keys)}
    restricted = set()
    for trait in empty:
        if not trait.startswith("hideCmd;"):
            continue
        _, description, mode, condition, encoded = _decode(trait, ";")
        original = _decode(encoded, ",")
        if not all(key in shortcuts for key in original):
            raise ValueError(f"Unknown regional restriction: {description}")
        restricted.update(original)
        yield _encode(["hideCmd", description, mode, condition,
                       _encode([shortcuts[key] for key in original], ",")], ";")
    if restricted != {key for _, key, _ in ACTIONS[:6]}:
        raise ValueError("Native region command restrictions changed")


def region_traits(empty):
    keys = [f"63743,0,{PREFIX}{index}" for index in range(len(ACTIONS))]
    traits = [
        _encode(["hideCmd", "Region shortcuts only on playing map", "Hide", UNAVAILABLE,
                 _encode(keys, ",")], ";"),
        _encode(["submenu", MENU, _encode([action[0] for action in ACTIONS], ","), ""], ";"),
    ]
    traits.extend(_restrictions(empty, keys))
    for key, (label, original_key, _) in zip(keys, ACTIONS):
        traits.append(_encode([
            "globalkey", label, key, original_key, TARGET, "false", "1", "true", "true", "",
            "Forward unchanged Empty Space action", "-1",
            "COUNTER|true|CURLOC|||||0|0||true|Space|Y|EQUALS||", "false", "",
        ], ";"))
    return traits


def configure_region_menu(build_file):
    """Return XML bytes with a guarded submenu added to the unit prototype.

    This is an additive adapter, not a copy of upstream region mechanics. Fail
    when their commands or target-counter contract changes during an update.
    Applying it twice is supported; partially changed adapters are rejected.
    """
    root = ET.fromstring(build_file)
    prototypes = {}
    for node in root.iter(PROTOTYPE):
        name = node.get("name")
        if name in prototypes:
            raise ValueError(f"Duplicate prototype: {name}")
        prototypes[name] = node
    if not {"Empty Space", "Unit_MAIN"}.issubset(prototypes):
        raise ValueError("Missing native region/unit prototypes")
    empty = _traits(prototypes["Empty Space"].text or "")
    if "mark;Space" not in empty:
        raise ValueError("Empty Space marker contract changed")
    for _, key, label in ACTIONS:
        found = [trait for trait in empty if trait.startswith(("placemark;", "macro;"))
                 and _decode(trait, ";")[2:4] == [label, key]]
        # Place Marker has command label at index 1, key at index 2.
        found += [trait for trait in empty if trait.startswith("placemark;")
                  and _decode(trait, ";")[1:3] == [label, key]]
        if len(found) != 1:
            raise ValueError(f"Native region command changed: {label}")
    units = prototypes["Unit_MAIN"].text or ""
    traits = region_traits(empty)
    if PREFIX in units or MENU in units:
        if _traits(units)[:len(traits)] != traits:
            raise ValueError("Partial or changed region menu adapter")
        return build_file
    replacement = html.escape(_wrap(units, traits), quote=False).encode("utf-8")
    pattern = rb'(<VASSAL\.build\.module\.PrototypeDefinition\b[^>]*\bname="Unit_MAIN"[^>]*>)(.*?)(</VASSAL\.build\.module\.PrototypeDefinition>)'
    result, count = re.subn(pattern, lambda match: match[1] + replacement + match[3], build_file, flags=re.DOTALL)
    if count != 1:
        raise ValueError("Cannot locate one Unit_MAIN XML element")
    return result
