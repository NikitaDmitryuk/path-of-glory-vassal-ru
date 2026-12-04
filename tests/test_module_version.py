"""Version policy and release failures must not silently reuse a published version."""
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from module_version import effective_version, module_filename, module_path, upstream_version
from tools.publish_release import publish


class VersionTests(unittest.TestCase):
    def test_defaults_environment_and_explicit_version(self):
        base = upstream_version()
        self.assertEqual(base, "10.8.0")
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(effective_version(), base + ".0")
        with patch.dict(os.environ, {"MODULE_VERSION": base + ".23"}):
            self.assertEqual(effective_version(), base + ".23")
            self.assertEqual(effective_version(base + ".4"), base + ".4")
            self.assertEqual(effective_version(revision="81"), base + ".81")
            self.assertEqual(module_path().name, module_filename(base + ".23"))

    def test_rejects_bad_versions_and_foreign_upstream_base(self):
        for value in ("10.8", "10.8.1", "10.8.0.1.2", "10.8.1.1", "11.8.0.1",
                      "10.8.0.-1", "10.8.0.01", "10.8.0.x", "10.8.0.1\n"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                effective_version(value)
        for value in ("-1", "01", "1.1", "", "x"):
            with self.subTest(revision=value), self.assertRaises(ValueError):
                effective_version(revision=value)

    def test_normalizes_three_part_upstream_and_rejects_disagreement(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            (path / "moduledata").write_text("<data><version>11.2.3</version></data>")
            (path / "buildFile.xml").write_text('<module version="11.2.3"/>')
            self.assertEqual(effective_version(upstream=path, revision=2), "11.2.3.2")
            (path / "buildFile.xml").write_text('<module version="11.2.4"/>')
            with self.assertRaises(ValueError):
                upstream_version(path)


def missing():
    return subprocess.CalledProcessError(1, ["gh"], stderr="gh: Not Found (HTTP 404)")


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.version = "10.8.0.7"
        self.filename = module_filename(self.version)
        (self.path / self.filename).write_bytes(b"tested module")
        self.sha = "a" * 40

    def publish(self):
        publish(self.version, self.sha, "owner/repo", self.path)

    def test_new_release_uses_tested_sha_and_only_module(self):
        with patch("tools.publish_release.gh", side_effect=[missing(), missing(), ""]) as gh:
            self.publish()
        args = gh.call_args.args
        self.assertEqual(args[:3], ("release", "create", "ru-v" + self.version))
        self.assertEqual(args[args.index("--target") + 1], self.sha)
        self.assertEqual(args[-1], str(self.path / self.filename))
        self.assertFalse(any("sha256" in arg for arg in args))

    def test_network_and_permission_errors_do_not_create_release(self):
        for error in ("HTTP 403", "HTTP 500", "network timeout"):
            failure = subprocess.CalledProcessError(1, ["gh"], stderr=error)
            with self.subTest(error=error), patch("tools.publish_release.gh", side_effect=failure) as gh:
                with self.assertRaises(subprocess.CalledProcessError):
                    self.publish()
                self.assertEqual(gh.call_count, 1)

    def test_existing_tag_must_match_tested_sha(self):
        with patch("tools.publish_release.gh", side_effect=[missing(), "{}", json.dumps({"sha": "b" * 40})]) as gh:
            with self.assertRaises(ValueError):
                self.publish()
            self.assertEqual(gh.call_count, 3)

    def test_existing_release_is_verified_without_writes(self):
        def fake_gh(*args):
            if args[0] == "api":
                if "/releases/" in args[1]:
                    return json.dumps({"assets": [{"name": self.filename}], "draft": False})
                return json.dumps({"sha": self.sha})
            self.assertEqual(args[:2], ("release", "download"))
            (Path(args[-1]) / self.filename).write_bytes(b"tested module")
            return ""
        with patch("tools.publish_release.gh", side_effect=fake_gh) as gh:
            self.publish()
            self.assertEqual(gh.call_count, 3)

    def test_existing_release_mismatch_fails_without_overwrite(self):
        for sha, assets, draft in (("b" * 40, [self.filename], False),
                                    (self.sha, ["other.vmod"], False),
                                    (self.sha, [self.filename], True)):
            with self.subTest(sha=sha, assets=assets, draft=draft):
                release = {"assets": [{"name": name} for name in assets], "draft": draft}
                with patch("tools.publish_release.gh", side_effect=[json.dumps(release), json.dumps({"sha": sha})]) as gh:
                    with self.assertRaises(ValueError):
                        self.publish()
                    self.assertEqual(gh.call_count, 2)

    def test_release_creation_failure_is_not_masked(self):
        failure = subprocess.CalledProcessError(1, ["gh"], stderr="upload failed")
        with patch("tools.publish_release.gh", side_effect=[missing(), missing(), failure]):
            with self.assertRaises(subprocess.CalledProcessError):
                self.publish()
