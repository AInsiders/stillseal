"""Folder zip packing, extraction safety, and chosen-path round-trip."""
import os
from pathlib import Path
import stat
import tempfile
import unittest
import zipfile

from unittest import mock

from stillseal import archive
from stillseal.service import Service

PASSWORD = "fixture-only spruce opal 297"


def _tree(path):
    rows = []
    for current, dirs, files in os.walk(path, followlinks=False):
        rel = Path(current).relative_to(path)
        dirs.sort()
        files.sort()
        if rel != Path("."):
            rows.append(("d", rel.as_posix(), None))
        for name in files:
            item = Path(current) / name
            rows.append(("f", (rel / name).as_posix() if rel != Path(".") else name, item.read_bytes()))
    return rows


class FolderZipHelpers(unittest.TestCase):
    def test_zip_slip_and_absolute_names_are_rejected(self):
        unsafe = [
            "../escape.txt",
            "foo/../../etc/passwd",
            "/etc/passwd",
            "C:/Windows/notepad.exe",
            "//server/share/secret",
            "foo\\..\\bar",
            "foo//bar",
            "./hidden",
            "foo/../x",
            "..",
            "/",
            "foo/./bar",
        ]
        for name in unsafe:
            with self.subTest(name=name), self.assertRaises(archive.ArchiveError):
                archive._safe_zip_member(name)

    def test_relative_file_and_directory_names_are_accepted(self):
        self.assertEqual(archive._safe_zip_member("Docs/readme.txt"), (["Docs", "readme.txt"], False))
        self.assertEqual(archive._safe_zip_member("empty/"), (["empty"], True))
        self.assertEqual(archive._safe_zip_member("Docs/a:b.zip"), (["Docs", "a:b.zip"], False))

    def test_zip_slip_extract_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="stillseal-zip-slip-") as raw:
            root = Path(raw)
            zpath = root / "evil.zip"
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.writestr("../escape.txt", b"nope")
                zf.writestr("ok.txt", b"data")
            dest = root / "out"
            dest.mkdir()
            with self.assertRaises(archive.ArchiveError):
                archive._extract_folder_zip(
                    zpath, dest, [("ok.txt", "f", 4)], {"ok.txt": Path("ok.txt")}, None)
            self.assertEqual(list(dest.iterdir()), [])
            self.assertFalse((root / "escape.txt").exists())

    def test_symlink_zip_member_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="stillseal-zip-link-") as raw:
            root = Path(raw)
            zpath = root / "link.zip"
            with zipfile.ZipFile(zpath, "w") as zf:
                info = zipfile.ZipInfo("link")
                info.create_system = 3
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
                zf.writestr(info, b"target")
            dest = root / "out"
            dest.mkdir()
            with self.assertRaises(archive.ArchiveError):
                archive._extract_folder_zip(zpath, dest, [("link", "f", 6)], {"link": Path("link")}, None)
            self.assertEqual(list(dest.iterdir()), [])

    def test_extract_reports_unzip_progress(self):
        with tempfile.TemporaryDirectory(prefix="stillseal-unzip-progress-") as raw:
            root = Path(raw)
            zpath = root / "folder.zip"
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.writestr("empty/", b"")
                zf.writestr("notes.txt", b"hi")
            dest = root / "out"
            dest.mkdir()
            seen = []

            def progress(done, total, message=None):
                seen.append((done, total, message))

            archive._extract_folder_zip(
                zpath,
                dest,
                [("empty", "d", 0), ("notes.txt", "f", 2)],
                {"empty": Path("empty"), "notes.txt": Path("notes.txt")},
                None,
                progress,
            )
            self.assertTrue(any(message == "Unzipping folder…" for _, _, message in seen))
            self.assertTrue(any(total > 0 and done == total for done, total, _ in seen))
            self.assertEqual((dest / "notes.txt").read_bytes(), b"hi")
            self.assertTrue((dest / "empty").is_dir())


class FolderZipRoundTrip(unittest.TestCase):
    def setUp(self):
        test = tempfile.TemporaryDirectory(prefix="stillseal-folder-zip-")
        self.addCleanup(test.cleanup)
        self.root = Path(test.name)
        self.service = Service(self.root / "vault")
        self.service.run("createVault", {"password": PASSWORD})
        self.addCleanup(self.service.vault.lock)
        self.recipient = self.service.run("generateKey", {"name": "Recipient"})

    def test_nested_folder_with_empty_dir_decrypts_to_chosen_path(self):
        source = self.root / "Project"
        docs = source / "docs"
        nested = docs / "deep"
        empty = docs / "empty"
        nested.mkdir(parents=True)
        empty.mkdir()
        (source / "README").write_bytes(b"top")
        (docs / "notes.txt").write_bytes(b"notes")
        (nested / "leaf.bin").write_bytes(bytes(range(256)))
        sealed = self.root / "project.mla"
        self.service.run("encrypt", {"mode": "folder", "recipientIds": [self.recipient]},
                         {"source": source, "out": sealed})
        destination = self.root / "chosen-restore"
        destination.mkdir()
        result = self.service.run("decrypt", {"mode": "file", "privateKeyId": self.recipient},
                                  {"source": sealed, "out": destination})
        recovered = Path(result["path"])
        self.assertEqual(recovered, destination / "Project")
        self.assertTrue(recovered.is_dir())
        self.assertFalse((recovered / "stillseal.folder.zip").exists())
        self.assertFalse(any(p.name.endswith(".zip") for p in recovered.rglob("*")))
        self.assertEqual(_tree(recovered), _tree(source))
        self.assertEqual(list(self.root.glob(".stillseal-*")), [])

    def test_file_and_text_are_not_zipped(self):
        source = self.root / "plain.bin"
        source.write_bytes(b"PK\x03\x04 not a folder")
        sealed = self.root / "file.mla"
        self.service.run("encrypt", {"mode": "file", "recipientIds": [self.recipient]},
                         {"source": source, "out": sealed})
        destination = self.root / "file-out"
        destination.mkdir()
        result = self.service.run("decrypt", {"mode": "file", "privateKeyId": self.recipient},
                                  {"source": sealed, "out": destination})
        self.assertEqual(Path(result["path"]).read_bytes(), source.read_bytes())
        packet = self.service.run("encrypt", {"mode": "text", "text": "hello folder zip",
                                              "recipientIds": [self.recipient]})
        restored = self.service.run("decrypt", {"mode": "text", "text": packet["text"],
                                                "privateKeyId": self.recipient})
        self.assertEqual(restored["text"], "hello folder zip")

    def test_failed_folder_encrypt_leaves_no_zip_beside_destination(self):
        source = self.root / "Project"
        source.mkdir()
        (source / "notes.txt").write_bytes(b"notes")
        dest_dir = self.root / "publish"
        dest_dir.mkdir()
        sealed = dest_dir / "project.mla"
        with mock.patch(
            "stillseal.archive._run",
            side_effect=archive.ArchiveError("The archive engine could not complete the operation."),
        ):
            with self.assertRaises(archive.ArchiveError):
                self.service.run(
                    "encrypt",
                    {"mode": "folder", "recipientIds": [self.recipient]},
                    {"source": source, "out": sealed},
                )
        self.assertFalse(sealed.exists())
        self.assertEqual(list(dest_dir.glob("*.zip")), [])
        self.assertEqual(list(dest_dir.glob(".stillseal-*")), [])
        self.assertFalse(any(path.suffix == ".zip" for path in dest_dir.rglob("*")))

    def test_abandoned_staging_is_removed_on_startup(self):
        leftover = self.root / "vault" / ".stillseal-stage"
        leftover.mkdir()
        junk = leftover / "stillseal-folder-abandoned.zip"
        junk.write_bytes(b"PK leftover")
        archive.cleanup_abandoned(self.root / "vault")
        self.assertFalse(junk.exists())
        self.assertFalse(leftover.exists())


if __name__ == "__main__":
    unittest.main()
