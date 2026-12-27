"""Install the module's turn tracker and persistent, synchronized hand settings."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent


def configure_hand_draw(xml):
    tracker = b"VASSAL.build.module.turn.TurnTracker"
    if xml.count(b"<" + tracker + b" ") != 1 or xml.count(b"</" + tracker + b">") != 1:
        raise ValueError("Expected one native turn tracker")
    xml = xml.replace(b"<" + tracker + b" ", b"<pogru.TurnTracker ")
    xml = xml.replace(b"</" + tracker + b">", b"</pogru.TurnTracker>")
    marker = b'<VASSAL.build.module.properties.GlobalProperty description="" initialValue="1" isNumeric="true" max="20" min="1" name="Turn" wrap="false"/>'
    if xml.count(marker) != 1 or b'name="RuHandSize"' in xml:
        raise ValueError("Turn property or hand settings changed")
    properties = [marker]
    for name, value in (("RuHandSize", 7), ("RuReadyAP", 0), ("RuReadyCP", 0), ("RuLastDraw", 0)):
        properties.append(marker.replace(b'name="Turn"', f'name="{name}"'.encode())
                          .replace(b'initialValue="1"', f'initialValue="{value}"'.encode())
                          .replace(b'min="1"', b'min="0"'))
    return xml.replace(marker, b"\n        ".join(properties))


def hand_draw_payloads():
    libraries = Path(os.environ.get("VASSAL_LIB", "/usr/share/java/vassal/lib"))
    with TemporaryDirectory(prefix="pog-hand-") as directory:
        subprocess.run(["javac", "--release", "17", "-encoding", "UTF-8", "-cp", str(libraries / "*"),
                        "-d", directory, str(ROOT / "tools/pogru/TurnTracker.java")], check=True)
        return {p.relative_to(directory).as_posix(): p.read_bytes()
                for p in (Path(directory) / "pogru").glob("*.class")}
