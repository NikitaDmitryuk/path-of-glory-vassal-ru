"""Update pinned scenarios with the installed native VASSAL codecs at build time.

Java is used for VASSAL's own serialization, not to launch the GUI or execute
scenario commands. All output ZIP metadata and native stream settings are fixed.
"""
from io import BytesIO
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
SCENARIOS = ("Classic10-8.vsav", "DeluxeHistorical10-8.vsav", "Historical10-8.vsav")


def scenario_payloads(upstream, build_file):
    """Return reproducible replacement archives; preserve originals on disk.

    ``build_file`` must already contain configure_region_menu's Unit_MAIN adapter.
    Set VASSAL_LIB to the directory containing Vengine.jar and its dependencies.
    Fail before archive publication when the native runtime or input contract is missing.
    """
    upstream = Path(upstream)
    libraries = Path(os.environ.get("VASSAL_LIB", "/usr/share/java/vassal/lib"))
    if not shutil.which("java") or not (libraries / "Vengine.jar").is_file():
        raise RuntimeError("Scenario migration requires JDK 17+ and VASSAL_LIB containing Vengine.jar")
    with TemporaryDirectory(prefix="pog-region-scenarios-") as temporary:
        temporary = Path(temporary)
        updated = temporary / "buildFile.xml"
        updated.write_bytes(build_file)
        command = ["java", "-Djava.awt.headless=true", f"-Duser.home={temporary}",
                   "--class-path", str(libraries / "*"),
                   str(ROOT / "tools/UpdateRegionScenarios.java"),
                   str(upstream / "buildFile.xml"), str(updated)]
        for name in SCENARIOS:
            command.extend([str(upstream / name), str(temporary / name)])
        subprocess.run(command, check=True)
        result = {}
        for name in SCENARIOS:
            buffer = BytesIO()
            with ZipFile(buffer, "w") as archive:
                info = ZipInfo("savedGame", date_time=(1980, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, (temporary / name).read_bytes(),
                                 compress_type=ZIP_DEFLATED, compresslevel=3)
            result[name] = buffer.getvalue()
        return result
