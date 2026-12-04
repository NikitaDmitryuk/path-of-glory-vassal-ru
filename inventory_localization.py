"""Display-only localization for the Card Count toolbar and card names."""
import re

CARD_SLOT_NAME = re.compile(rb"card_((?:ap|cp)\d\d[^.]*)\.(?:svg|png);([^/\n]+)/")
ORIGINAL_NAME = "Card Count"
COUNT_TITLE = "Подсчёт карт"
BUTTON_TEXT = COUNT_TITLE.encode("utf-8")
INVENTORY = re.compile(
    rb'<VASSAL\.build\.module\.Inventory\b(?=[^>]*\bname="(?:'
    + ORIGINAL_NAME.encode("ascii") + b"|" + BUTTON_TEXT + rb')")[^>]*>'
)
FORMATTED_SECURE_NAME = (
    '{SecureName.startsWith(Ops + " / " + PieceName) ? '
    'Ops + " / " + LocalizedPieceName + '
    'SecureName.substring((Ops + " / " + PieceName).length()) : SecureName}'
).encode('ascii')
FORMATTED_SECURE_NAME_XML = FORMATTED_SECURE_NAME.replace(b'"', b'&quot;')


def card_name_keys(upstream):
    """Return the Piece.* translation keys used by all 134 card faces."""
    source = (upstream / "buildFile.xml").read_bytes()
    names = {}
    for key, name in CARD_SLOT_NAME.findall(source):
        previous = names.setdefault(key, name)
        if previous != name:
            raise ValueError(f"Card {key.decode()} has conflicting original names: {previous.decode()!r}, {name.decode()!r}")
    ids = {key for key, _ in CARD_SLOT_NAME.findall(source)}
    if len(ids) != 134:
        raise ValueError(f"Expected 134 card faces, found {len(ids)}")
    return {f"Piece.{name.decode()}" for name in names.values()}


def localize_card_count_display(build_file):
    """Localize the count button and names while preserving SecureName gates.

    This edits Inventory's caption and leaf/sort display formats. Its existing
    SecureName property remains unchanged, so saved scenarios retain the same
    side/location privacy rules and hidden fallback. The visible branch
    localizes PieceName only when SecureName begins with its exact Ops prefix;
    unknown/malformed values pass through unchanged and any Extra suffix stays
    intact.
    """
    components = list(INVENTORY.finditer(build_file))
    if len(components) != 1:
        raise ValueError(f"Expected one Card Count Inventory component, found {len(components)}")
    component_match = components[0]
    component = component_match.group()
    for attribute in (b"leafFormat", b"sortFormat"):
        attr = re.search(rb"\b" + attribute + rb'="([^"]*)"', component)
        if not attr:
            raise ValueError(f"Card Count Inventory component has no {attribute.decode()} attribute")
        if attr.group(1) not in (b"$SecureName$", FORMATTED_SECURE_NAME_XML):
            raise ValueError(f"Unexpected Card Count {attribute.decode()}: {attr.group(1)!r}")
        if attr.group(1) == b"$SecureName$":
            component = component[:attr.start(1)] + FORMATTED_SECURE_NAME_XML + component[attr.end(1):]

    text_match = re.search(rb'\btext="([^"]*)"', component)
    if not text_match:
        raise ValueError("Card Count Inventory component has no text attribute")
    if text_match.group(1) not in (b"", BUTTON_TEXT):
        raise ValueError(f"Unexpected Card Count toolbar text: {text_match.group(1)!r}")
    if text_match.group(1) != BUTTON_TEXT:
        component = component[:text_match.start(1)] + BUTTON_TEXT + component[text_match.end(1):]
    # Inventory.addTo sets the window title directly from its configure name.
    component = component.replace(b' name="Card Count"', b' name="' + BUTTON_TEXT + b'"', 1)
    return build_file[:component_match.start()] + component + build_file[component_match.end():]
