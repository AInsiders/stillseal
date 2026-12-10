"""Offline acceptance of real vault, signed archives, storage, and restart."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest

from stillseal import archive
from stillseal.service import Service, qr_parts, qr_read

PASSWORD = "fixture-only spruce opal 297"


class Release(unittest.TestCase):
    def setUp(self):
        test = tempfile.TemporaryDirectory(prefix="stillseal-release-")
        self.addCleanup(test.cleanup)
        self.root = Path(test.name)
        self.service = Service(self.root / "vault")
        self.call("createVault", {"password": PASSWORD})
        self.addCleanup(self.service.vault.lock)
        self.first = self.call("generateKey", {"name": "Recipient"})
        self.second = self.call("generateKey", {"name": "Sender"})

    def call(self, op, data=None, paths=None, **kw):
        return self.service.run(op, data or {}, paths or {}, **kw)

    def test_wrong_key_manual_and_retired_keys(self):
        packet = self.call("encrypt", {"mode": "text", "text": "Private ☀️\nFixture only",
              "recipientIds": [self.first], "signerId": self.second})["text"]
        retired = self.first
        new = self.call("rotateKey", {"id": retired})
        for selected in (self.second, new, "", True, "A" * 64):
            with self.subTest(selected=selected), self.assertRaises(ValueError):
                self.call("decrypt", {"mode": "text", "text": packet, "privateKeyId": selected})
        for selected in (None, retired):
            result = self.call("decrypt", {"mode": "text", "text": packet, "privateKeyId": selected})
            self.assertEqual(result["text"], "Private ☀️\nFixture only")
            self.assertEqual(result["signerFingerprint"], self.second)

    def test_corrupt_or_truncated_archive_releases_no_output(self):
        source = self.root / "sample.bin"
        source.write_bytes(b"file bytes" * 1024)
        sealed = self.root / "sealed.mla"
        dest = self.root / "output"
        dest.mkdir()
        out = {"source": source, "out": sealed}
        self.call("encrypt", {"mode": "file", "recipientIds": [self.first], "signerId": self.second}, out)
        originals = sealed.read_bytes()
        corrupted = bytearray(originals)
        corrupted[len(corrupted)//2] ^= 128
        for value in (corrupted, originals[:-1], originals[:500]):
            sealed.write_bytes(value)
            with self.assertRaises(ValueError):
                self.call("decrypt", {"mode": "file"}, {"source": sealed, "out": dest})
            self.assertEqual(list(dest.iterdir()), [])
        sealed.write_bytes(originals)
        result = self.call("decrypt", {"mode": "file"}, {"source": sealed, "out": dest})
        self.assertEqual(Path(result["path"]).read_bytes(), source.read_bytes())
        with self.assertRaises(FileExistsError):
            self.call("decrypt", {"mode": "file"}, {"source": sealed, "out": dest})

    def test_mixed_folders_and_multiple_recipients(self):
        source = self.root / "Archive test"
        sub = source / "Docs"
        sub.mkdir(parents=True)
        (sub / "empty").mkdir()
        if os.name == "nt":
            names = {"Case.txt": b"1", "case-lower.txt": b"2", "a_b.zip": b"archive bytes"}
        else:
            names = {"Case.txt": b"1", "case.txt": b"2", "a:b.zip": b"archive bytes"}
        sample = {"unknown.custom": bytes(range(256)), ".hidden": b"hidden", "README": b"notes",
                  **names, "nested.mla": b"opaque bytes"}
        for name, data in sample.items():
            (sub / name).write_bytes(data)
        sealed = self.root / "folder.mla"
        self.call("encrypt", {"mode": "folder", "recipientIds": [self.first, self.second]},
                  {"source": source, "out": sealed})
        for i, private in enumerate([self.first, self.second]):
            destination = self.root / str(i)
            destination.mkdir()
            result = self.call("decrypt", {"mode": "file", "privateKeyId": private}, {"source": sealed, "out": destination})
            written = Path(result["path"]) / "Docs"
            self.assertTrue(Path(result["path"]).is_dir())
            self.assertFalse((Path(result["path"]) / "stillseal.folder.zip").exists())
            self.assertEqual(list(self.root.glob(".stillseal-*")), [])
            self.assertTrue((written / "empty").is_dir())
            for name, data in sample.items():
                self.assertEqual((written / name).read_bytes(), data)

    def test_legacy_ustar_folder_still_decrypts(self):
        source = self.root / "LegacyTree"
        nested = source / "Docs"
        nested.mkdir(parents=True)
        (nested / "empty").mkdir()
        (nested / "note.txt").write_bytes(b"pre-zip folder archive")
        sealed = self.root / "legacy-folder.mla"
        public = self.service.vault.public(self.first)
        name, rows = archive._items("folder", source, None)
        manifest = json.dumps(
            {"version": 1, "kind": "folder", "name": name, "signedBy": None,
             "entries": [r[:3] for r in rows]},
            ensure_ascii=True, separators=(",", ":")).encode("ascii")
        with tempfile.TemporaryDirectory(prefix=".stillseal-", dir=sealed.parent) as temporary:
            stage = Path(temporary) / "archive"
            archive._run("encrypt", keys=[public], paths=(stage,),
                         feed=archive._writer(rows, manifest, None, None))
            archive.publish(stage, sealed)
        destination = self.root / "legacy-out"
        destination.mkdir()
        result = self.call("decrypt", {"mode": "file", "privateKeyId": self.first},
                           {"source": sealed, "out": destination})
        recovered = Path(result["path"])
        self.assertTrue(recovered.is_dir())
        self.assertTrue((recovered / "Docs" / "empty").is_dir())
        self.assertEqual((recovered / "Docs" / "note.txt").read_bytes(), b"pre-zip folder archive")

    def test_interruption_cleans_stage_and_retry(self):
        source = self.root / "source"
        source.write_bytes(b"\0" * (32 * 1024 ** 2))
        out = self.root / "sealed.mla"
        stop = threading.Event()
        request = {"mode": "file", "recipientIds": [self.first], "signerId": self.second}
        with self.assertRaisesRegex(ValueError, "canceled"):
            self.call("encrypt", request, {"source": source, "out": out}, cancel=stop,
                      progress=lambda *_: stop.set())
        self.assertFalse(out.exists())
        self.assertEqual(list(self.root.glob(".stillseal-*")), [])
        self.call("encrypt", request, {"source": source, "out": out})
        self.assertGreater(out.stat().st_size, source.stat().st_size)

    def test_vault_backup_password_categories_and_lock(self):
        category = self.call("savePasswordCategory", {"name": "Accounts 🚆"})
        item = self.call("savePassword", {"entry": {"title": "Mail", "categoryId": category,
                            "username": "demo", "password": "private fixture!", "favorite": True,
                            "notes": "secret note", "fields": [{"label": "Code", "value": "test"}]}})
        copy = self.root / "vault.ssvault"
        self.call("exportBackup", {"password": PASSWORD}, {"out": copy})
        data = copy.read_bytes()
        for secret in (b"Mail", b"private fixture!", b"secret note"):
            self.assertNotIn(secret, data)
        self.service.vault.lock()
        with self.assertRaisesRegex(ValueError, "Unlock"):
            self.call("listPasswords")
        new = Service(self.root / "restored")
        self.addCleanup(new.vault.lock)
        with self.assertRaises(ValueError):
            new.run("importBackup", {"password": PASSWORD + "-bad"}, {"source": copy})
        new.run("importBackup", {"password": PASSWORD}, {"source": copy})
        listing = new.run("listPasswords", {})
        self.assertEqual(listing["categories"], [{"id": category, "name": "Accounts 🚆"}])
        self.assertNotIn("password", listing["entries"][0])
        self.assertEqual(new.run("getPassword", {"id": item})["password"], "private fixture!")
        new.run("deletePasswordCategory", {"id": category})
        self.assertEqual(new.run("getPassword", {"id": item})["categoryId"], "")

    def test_stale_edit_checks_and_public_qr(self):
        another = Service(self.root / "vault")
        self.addCleanup(another.vault.lock)
        another.run("unlockVault", {"password": PASSWORD})
        self.call("savePasswordCategory", {"name": "Local"})
        with self.assertRaisesRegex(ValueError, "changed"):
            another.run("savePasswordCategory", {"name": "Stale"})
        self.assertTrue(another.vault.status()["locked"])
        public = self.service.vault.public(self.first)
        parts = qr_parts(public)
        self.assertGreater(len(parts), 1)
        self.assertEqual(qr_read(list(reversed(parts))), public)
        with self.assertRaises(ValueError):
            qr_read(parts[:-1])
        self.assertEqual(len(self.call("showQR", {"id": self.first})["images"]), len(parts))

    @unittest.skipUnless(os.environ.get("STILLSEAL_LARGE"), "Opt-in 1 GiB stream")
    def test_streams_across_gibibyte_boundary(self):
        source = self.root / "stream.bin"
        with source.open("wb") as f:
            f.write(b"start")
            f.seek(1024 ** 3 + 10 * 1024 ** 2)
            f.write(b"end")
        destination = self.root / "recv"
        destination.mkdir()
        archive_file = self.root / "large.mla"
        start = time.monotonic()
        self.call("encrypt", {"mode": "file", "recipientIds": [self.first], "signerId": self.second},
                  {"source": source, "out": archive_file})
        encrypted = time.monotonic()
        self.call("decrypt", {"mode": "file", "privateKeyId": self.first}, {"source": archive_file, "out": destination})
        decrypted = time.monotonic()
        with source.open("rb") as before, (destination / source.name).open("rb") as after:
            self.assertEqual(hashlib.file_digest(before, "sha256").digest(), hashlib.file_digest(after, "sha256").digest())
        print(f"1,034 MiB stream. Encrypt {encrypted-start:.2f}s. Decrypt {decrypted-encrypted:.2f}s.")


if __name__ == "__main__":
    unittest.main()
