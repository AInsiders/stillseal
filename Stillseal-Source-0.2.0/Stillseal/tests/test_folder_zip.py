"""Folder zip packing, extraction safety, and chosen-path round-trip."""
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
import zipfile

from unittest import mock

from stillseal import archive
from stillseal.service import Service
from stillseal.vault import VaultError

PASSWORD = "fixture-only spruce opal 297"


def _seal_folder(service, source, dest, *idents, signer=None):
    keys = [service.vault.public(ident) for ident in idents]
    sign = service.vault.signing(signer) if signer else None
    return archive.encrypt("folder", source, dest, keys, sign, workdir=service.vault.directory)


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

    def test_extra_parent_directory_zip_entries_are_accepted(self):
        with tempfile.TemporaryDirectory(prefix="stillseal-extra-dir-") as raw:
            root = Path(raw)
            zpath = root / "nested.zip"
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.writestr("docs/", b"")
                zf.writestr("docs/deep/", b"")
                zf.writestr("docs/deep/leaf.bin", b"xy")
            dest = root / "out"
            dest.mkdir()
            archive._extract_folder_zip(
                zpath,
                dest,
                [("docs/deep", "d", 0), ("docs/deep/leaf.bin", "f", 2)],
                {"docs/deep": Path("docs") / "deep", "docs/deep/leaf.bin": Path("docs") / "deep" / "leaf.bin"},
                None,
            )
            self.assertEqual((dest / "docs" / "deep" / "leaf.bin").read_bytes(), b"xy")

    def test_manifest_accepts_header_with_different_mtime(self):
        body = json.dumps(
            {"version": 1, "kind": "file", "name": "a.txt", "signedBy": None,
             "entries": [["", "f", 1]]},
            ensure_ascii=True, separators=(",", ":")).encode("ascii")
        head = bytearray(archive._header("stillseal.json", len(body)))
        head[136:147] = b"00000000001"
        stream = io.BytesIO(bytes(head) + body + archive._padding(len(body)))
        kind, name, rows, packed = archive._manifest(stream, None)
        self.assertEqual((kind, name, packed), ("file", "a.txt", False))
        self.assertEqual(rows, [["", "f", 1]])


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
        _seal_folder(self.service, source, sealed, self.recipient)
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

    def test_service_rejects_folder_encrypt(self):
        source = self.root / "Project"
        source.mkdir()
        (source / "notes.txt").write_bytes(b"notes")
        sealed = self.root / "project.mla"
        with self.assertRaises(VaultError) as raised:
            self.service.run(
                "encrypt",
                {"mode": "folder", "recipientIds": [self.recipient]},
                {"source": source, "out": sealed},
            )
        self.assertIn("file or text", str(raised.exception).lower())
        self.assertFalse(sealed.exists())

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
                _seal_folder(self.service, source, sealed, self.recipient)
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

    def test_three_level_nested_folder_round_trip(self):
        source = self.root / "Outer"
        leaf = source / "mid" / "inner"
        leaf.mkdir(parents=True)
        (leaf / "note.txt").write_bytes(b"nested-ok")
        (source / "mid" / "empty").mkdir()
        sealed = self.root / "nested.mla"
        _seal_folder(self.service, source, sealed, self.recipient)
        destination = self.root / "nested-out"
        destination.mkdir()
        result = self.service.run("decrypt", {"mode": "file", "privateKeyId": self.recipient},
                                  {"source": sealed, "out": destination})
        recovered = Path(result["path"])
        self.assertEqual((recovered / "mid" / "inner" / "note.txt").read_bytes(), b"nested-ok")
        self.assertTrue((recovered / "mid" / "empty").is_dir())

    def test_zip_payload_without_pack_field_still_decrypts(self):
        source = self.root / "BareTree"
        nested = source / "a" / "b"
        nested.mkdir(parents=True)
        (nested / "c.txt").write_bytes(b"deep")
        name, rows = archive._items("folder", source, None)
        manifest = json.dumps(
            {"version": 1, "kind": "folder", "name": name, "signedBy": None,
             "entries": [r[:3] for r in rows]},
            ensure_ascii=True, separators=(",", ":")).encode("ascii")
        public = self.service.vault.public(self.recipient)
        sealed = self.root / "no-pack.mla"
        zip_stream = tempfile.SpooledTemporaryFile(max_size=1024 * 1024)
        try:
            zip_size = archive._write_folder_zip(rows, zip_stream, None)
            feed = archive._zip_feed(zip_stream, zip_size, manifest, None, None)
            with tempfile.TemporaryDirectory(prefix=".stillseal-", dir=sealed.parent) as temporary:
                stage = Path(temporary) / "archive"
                archive._run("encrypt", keys=[public], paths=(stage,), feed=feed)
                archive.publish(stage, sealed)
        finally:
            zip_stream.close()
        destination = self.root / "no-pack-out"
        destination.mkdir()
        result = self.service.run("decrypt", {"mode": "file", "privateKeyId": self.recipient},
                                  {"source": sealed, "out": destination})
        recovered = Path(result["path"])
        self.assertEqual((recovered / "a" / "b" / "c.txt").read_bytes(), b"deep")


if __name__ == "__main__":
    unittest.main()
