"""Linux installer must not delete the destination before a valid package is staged."""
from io import BytesIO
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
from unittest import mock
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools" / "setup"))
from linux_install import (  # noqa: E402
    InstallError,
    PACKAGE_ROOT,
    inspect_archive,
    install,
    write_package_metadata,
)


def _not_user_home(path):
    text = str(Path(path).resolve()).replace("/", "\\").lower()
    return "\\onedrive\\" not in text and "/onedrive/" not in text


class LinuxSetup(unittest.TestCase):
    def setUp(self):
        test = tempfile.TemporaryDirectory(prefix="stillseal-setup-")
        self.addCleanup(test.cleanup)
        self.root = Path(test.name)
        self.assertTrue(_not_user_home(self.root), self.root)

    def _archive(self, extra=None):
        pkg = self.root / "pkg" / PACKAGE_ROOT
        if pkg.exists():
            shutil.rmtree(pkg)
        pkg.mkdir(parents=True)
        (pkg / "Stillseal").write_bytes(b"#!/bin/sh\necho stillseal\n")
        internal = pkg / "_internal"
        internal.mkdir()
        (internal / "ok").write_text("marker", encoding="utf-8")
        if extra:
            extra(pkg)
        write_package_metadata(pkg)
        archive = self.root / "stillseal_linux.tar.xz"
        if archive.exists():
            archive.unlink()
        with tarfile.open(archive, "w:xz") as bundle:
            bundle.add(pkg, arcname=PACKAGE_ROOT)
        return archive

    def test_invalid_archive_does_not_delete_destination(self):
        dest = self.root / "keep-me"
        dest.mkdir()
        (dest / "Stillseal").write_bytes(b"previous-install")
        (dest / "_internal").mkdir()
        (dest / "_internal" / "ok").write_text("old", encoding="utf-8")
        sentinel = dest / "user-file.txt"
        sentinel.write_text("precious", encoding="utf-8")
        bogus = self.root / "bogus.tar.xz"
        payload = b"hello"
        info = tarfile.TarInfo("evil.txt")
        info.size = len(payload)
        with tarfile.open(bogus, "w:xz") as bundle:
            bundle.addfile(info, BytesIO(payload))

        seen = []
        real = shutil.rmtree

        def wrap(path, *args, **kwargs):
            resolved = Path(path).resolve()
            seen.append(resolved)
            if resolved == dest.resolve():
                raise AssertionError("installer rmtree of destination")
            return real(path, *args, **kwargs)

        with mock.patch("linux_install.shutil.rmtree", wrap):
            with self.assertRaises(InstallError):
                install(bogus, dest)
        self.assertTrue(sentinel.is_file())
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "precious")
        self.assertNotIn(dest.resolve(), seen)

    def test_non_stillseal_nonempty_destination_is_refused(self):
        dest = self.root / "photos"
        dest.mkdir()
        keep = dest / "vacation.jpg"
        keep.write_bytes(b"jpeg")
        archive = self._archive()
        inspect_archive(archive)
        with self.assertRaisesRegex(InstallError, "not a StillSeal"):
            install(archive, dest)
        self.assertTrue(keep.is_file())
        self.assertEqual(keep.read_bytes(), b"jpeg")

    def test_extract_failure_preserves_previous_install(self):
        dest = self.root / "stillseal"
        dest.mkdir()
        (dest / "Stillseal").write_bytes(b"previous-install")
        (dest / "_internal").mkdir()
        (dest / "_internal" / "ok").write_text("old", encoding="utf-8")
        archive = self._archive()
        with mock.patch.object(tarfile.TarFile, "extractall", side_effect=RuntimeError("extract failed")):
            with self.assertRaises(RuntimeError):
                install(archive, dest)
        self.assertEqual((dest / "Stillseal").read_bytes(), b"previous-install")
        self.assertEqual((dest / "_internal" / "ok").read_text(encoding="utf-8"), "old")

    def test_valid_package_installs_into_empty_folder(self):
        dest = self.root / "stillseal"
        archive = self._archive()
        installed = install(archive, dest)
        self.assertEqual(installed, dest)
        self.assertTrue((dest / "Stillseal").is_file())
        self.assertTrue((dest / "stillseal.package.json").is_file())
        self.assertTrue((dest / "_internal" / "ok").is_file())


if __name__ == "__main__":
    unittest.main()
