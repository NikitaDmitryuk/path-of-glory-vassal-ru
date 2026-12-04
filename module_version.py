"""One version policy for VASSAL metadata, build paths and release names."""
import argparse
import os
from pathlib import Path
import re
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent
UPSTREAM = ROOT / "upstream/PathsOfGlory"
NUMBER = r"(?:0|[1-9][0-9]*)"


def upstream_version(upstream=UPSTREAM):
    version = ElementTree.parse(upstream / "moduledata").findtext("version")
    build_version = ElementTree.parse(upstream / "buildFile.xml").getroot().get("version")
    if version != build_version or not re.fullmatch(rf"{NUMBER}\.{NUMBER}(?:\.{NUMBER})?", version or ""):
        raise ValueError("Upstream metadata must agree on a two- or three-part version")
    return version if version.count(".") == 2 else version + ".0"


def effective_version(version=None, upstream=UPSTREAM, revision=None):
    base = upstream_version(upstream)
    if revision is not None:
        if not re.fullmatch(NUMBER, str(revision)):
            raise ValueError("Build revision must be a non-negative integer")
        version = f"{base}.{revision}"
    elif version is None:
        version = os.environ.get("MODULE_VERSION", f"{base}.0")
    if not re.fullmatch(rf"{NUMBER}\.{NUMBER}\.{NUMBER}\.{NUMBER}", version) or version.rsplit(".", 1)[0] != base:
        raise ValueError(f"Version must have four numeric parts and start with {base}.")
    return version


def module_filename(version):
    return f"Paths_of_Glory_{version}_ru.vmod"


def module_path(version=None, upstream=UPSTREAM):
    return ROOT / "dist" / module_filename(effective_version(version, upstream))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision")
    parser.add_argument("--filename", action="store_true")
    args = parser.parse_args()
    value = effective_version(revision=args.revision)
    print(module_filename(value) if args.filename else value)
