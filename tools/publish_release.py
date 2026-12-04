"""Publish the tested module once; reruns verify the immutable release."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from module_version import effective_version, module_filename


def gh(*args):
    return subprocess.run(["gh", *args], check=True, text=True, capture_output=True).stdout


def publish(version, sha, repository, directory):
    version = effective_version(version)
    filename = module_filename(version)
    module = directory / filename
    if not module.is_file():
        raise ValueError(f"Missing tested module: {module}")
    tag = f"ru-v{version}"
    try:
        release = json.loads(gh("api", f"repos/{repository}/releases/tags/{tag}"))
    except subprocess.CalledProcessError as error:
        # Only a missing release allows creation. Permission/network failures stay fatal.
        if "(HTTP 404)" not in error.stderr:
            raise
        release = None
    if release is not None:
        actual = json.loads(gh("api", f"repos/{repository}/commits/{tag}"))["sha"]
        if actual != sha or release.get("draft") or [a["name"] for a in release["assets"]] != [filename]:
            raise ValueError("Existing release does not match the tested commit and module asset")
        with TemporaryDirectory() as temp:
            gh("release", "download", tag, "--repo", repository, "--pattern", filename, "--dir", temp)
            if (Path(temp) / filename).read_bytes() != module.read_bytes():
                raise ValueError("Published module differs from the tested artifact; refusing replacement")
        print(f"Verified existing release {tag}")
        return
    # A tag without a release is not ours to retarget. Verify it if present.
    try:
        gh("api", f"repos/{repository}/git/ref/tags/{tag}")
    except subprocess.CalledProcessError as error:
        if "(HTTP 404)" not in error.stderr:
            raise
    else:
        actual = json.loads(gh("api", f"repos/{repository}/commits/{tag}"))["sha"]
        if actual != sha:
            raise ValueError("Existing tag points to another commit; refusing publication")
    gh("release", "create", tag, "--repo", repository, "--target", sha,
       "--title", f"Пути славы {version}", "--notes",
       "Неофициальная русская сборка. Откройте .vmod в VASSAL. "
       "Автоматические проверки пройдены; ручной игровой прогон не подтверждён этим workflow. "
       "Ограничения и порядок проверки описаны в README и CONTRIBUTING.", str(module))
    print(f"Published {tag} from {sha}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--repository", default=os.environ.get("GH_REPO"), required="GH_REPO" not in os.environ)
    parser.add_argument("--directory", type=Path, default=Path("dist"))
    args = parser.parse_args()
    publish(args.version, args.sha, args.repository, args.directory)
