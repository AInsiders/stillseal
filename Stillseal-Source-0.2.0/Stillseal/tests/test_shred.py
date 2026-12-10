"""Gutmann shred-after-encrypt: disposable temp files only, never OneDrive documents."""
from pathlib import Path
from unittest import mock
import os
import tempfile
import threading
import unittest

from stillseal import archive, shred
from stillseal.service import Service
from stillseal.vault import VaultError

PASSWORD = "fixture-only spruce opal 297"


def _not_onedrive(path):
    text = str(Path(path).resolve()).replace("/", "\\").lower()
    needles = ["\\onedrive\\", "/onedrive/"]
    for key in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        root = os.environ.get(key)
        if root:
            needles.append(str(Path(root).resolve()).replace("/", "\\").lower())
    return not any(n and n in text for n in needles)


class GutmannSequence(unittest.TestCase):
    def test_35_passes_four_random_27_shuffled_four_random(self):
        passes = shred.gutmann_passes()
        self.assertEqual(len(passes), 35)
        self.assertEqual(passes[:4], (None, None, None, None))
        self.assertEqual(passes[-4:], (None, None, None, None))
        self.assertEqual(sorted(passes[4:31]), sorted(shred.GUTMANN_FIXED))
        self.assertEqual(len(shred.GUTMANN_FIXED), 27)

    def test_confirmation_names_paths_and_irreversibility(self):
        text = shred.confirm_text(r"C:\temp\secret.bin", r"D:\out\sealed.mla")
        self.assertIn(r"C:\temp\secret.bin", text)
        self.assertIn(r"D:\out\sealed.mla", text)
        self.assertIn("irreversible", text.lower())
        self.assertIn("Backups and snapshots may retain copies", text)
        self.assertNotIn("flash storage", text.lower())

    def test_android_confirmation_warns_about_flash(self):
        text = shred.confirm_text("/storage/emulated/0/Download/a.bin", "sealed.mla", flash_warning=True)
        self.assertIn("/storage/emulated/0/Download/a.bin", text)
        self.assertIn("sealed.mla", text)
        self.assertIn("irreversible", text.lower())
        self.assertIn("flash storage", text.lower())
        self.assertIn("copies may remain", text.lower())


class ShredEncrypt(unittest.TestCase):
    def setUp(self):
        test = tempfile.TemporaryDirectory(prefix="stillseal-shred-")
        self.addCleanup(test.cleanup)
        self.root = Path(test.name)
        self.assertTrue(_not_onedrive(self.root), self.root)
        self.service = Service(self.root / "vault")
        self.call("createVault", {"password": PASSWORD})
        self.addCleanup(self.service.vault.lock)
        self.first = self.call("generateKey", {"name": "Recipient"})
        self.source = self.root / "disposable.bin"
        self.source.write_bytes(os.urandom(8192))
        self.original = self.source.read_bytes()
        self.out = self.root / "sealed.mla"

    def call(self, op, data=None, paths=None, **kw):
        return self.service.run(op, data or {}, paths or {}, **kw)

    def encrypt(self, **extra):
        request = {"mode": "file", "recipientIds": [self.first], **extra}
        return self.call("encrypt", request, {"source": self.source, "out": self.out})

    def test_default_off_leaves_source(self):
        result = self.encrypt()
        self.assertTrue(self.source.exists())
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertFalse(result.get("shredded"))
        self.assertTrue(Path(result["path"]).is_file())

    def test_explicit_false_leaves_source(self):
        result = self.encrypt(shredOriginal=False)
        self.assertTrue(self.source.exists())
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertFalse(result.get("shredded"))

    def test_successful_verification_and_shred(self):
        with mock.patch("stillseal.shred.classify_storage", return_value=None):
            result = self.encrypt(shredOriginal=True)
        self.assertTrue(result["shredded"])
        self.assertFalse(self.source.exists())
        self.assertTrue(Path(result["path"]).is_file())
        dest = self.root / "restored"
        dest.mkdir()
        recovered = self.call("decrypt", {"mode": "file", "privateKeyId": self.first},
                              {"source": self.out, "out": dest})
        self.assertEqual(Path(recovered["path"]).read_bytes(), self.original)

    def test_encryption_cancel_leaves_source(self):
        stop = threading.Event()
        request = {"mode": "file", "recipientIds": [self.first], "shredOriginal": True}
        with self.assertRaisesRegex(ValueError, "canceled"):
            self.call("encrypt", request, {"source": self.source, "out": self.out},
                      cancel=stop, progress=lambda *_a, **_k: stop.set())
        self.assertTrue(self.source.exists())
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertFalse(self.out.exists())

    def test_verification_without_local_private_key_leaves_source(self):
        public, _private = archive.make_keys()
        pub = self.root / "outside.mlapub"
        pub.write_bytes(public)
        contact = self.call("importPublic", {"name": "Outside"}, {"source": pub})
        with mock.patch("stillseal.shred.classify_storage", return_value=None):
            result = self.call(
                "encrypt",
                {"mode": "file", "recipientIds": [contact], "shredOriginal": True},
                {"source": self.source, "out": self.out},
            )
        self.assertTrue(self.source.exists())
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertFalse(result.get("shredded"))
        self.assertIn("verified", result["shredSkipped"].lower())
        self.assertTrue(Path(result["path"]).is_file())

    def test_verify_failure_leaves_source(self):
        with mock.patch("stillseal.shred.classify_storage", return_value=None), mock.patch(
            "stillseal.archive.file_payload_digest",
            side_effect=archive.ArchiveError("Archive authentication failed."),
        ):
            result = self.encrypt(shredOriginal=True)
        self.assertTrue(self.source.exists())
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertFalse(result.get("shredded"))
        self.assertIn("verified", result["shredSkipped"].lower())
        self.assertTrue(self.out.exists())

    def test_source_bytes_change_skips_shred(self):
        def classify_then_mutate(path):
            target = Path(path)
            data = bytearray(target.read_bytes())
            data[0] ^= 0xFF
            target.write_bytes(bytes(data))
            return None

        with mock.patch("stillseal.shred.classify_storage", side_effect=classify_then_mutate):
            result = self.encrypt(shredOriginal=True)
        self.assertTrue(self.source.exists())
        self.assertNotEqual(self.source.read_bytes(), self.original)
        self.assertFalse(result.get("shredded"))
        self.assertIn("replaced", result["shredSkipped"].lower())
        self.assertTrue(self.out.exists())

    def test_payload_digest_mismatch_skips_shred(self):
        with mock.patch("stillseal.archive.file_payload_digest", return_value=b"\x00" * 32):
            result = self.encrypt(shredOriginal=True)
        self.assertTrue(self.source.exists())
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertFalse(result.get("shredded"))
        self.assertIn("match", result["shredSkipped"].lower())
        self.assertTrue(self.out.exists())

    def test_source_replacement_skips_shred(self):
        replacement = b"this is a different file"

        def classify_then_replace(path):
            target = Path(path)
            target.unlink()
            target.write_bytes(replacement)
            return None

        with mock.patch("stillseal.shred.classify_storage", side_effect=classify_then_replace):
            result = self.encrypt(shredOriginal=True)
        self.assertTrue(self.source.exists())
        self.assertEqual(self.source.read_bytes(), replacement)
        self.assertFalse(result.get("shredded"))
        self.assertIn("replaced", result["shredSkipped"].lower())
        self.assertTrue(self.out.exists())

    def test_unsupported_storage_skips_and_explains(self):
        reason = (
            "The original is on a solid-state drive. Gutmann overwriting is not used on SSDs. "
            "The original file was kept."
        )
        with mock.patch("stillseal.shred.classify_storage", return_value=reason):
            result = self.encrypt(shredOriginal=True)
        self.assertTrue(self.source.exists())
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertFalse(result.get("shredded"))
        self.assertEqual(result["shredSkipped"], reason)
        self.assertTrue(self.out.exists())

    def test_real_temp_path_storage_classification(self):
        reason = shred.classify_storage(self.source)
        self.assertTrue(reason is None or isinstance(reason, str))
        if reason:
            self.assertTrue(self.source.exists())
            self.assertRegex(
                reason,
                r"solid-state|magnetic|cloud-sync|network|copy-on-write|filesystem|confirm",
            )

    def test_interrupt_during_overwrite_keeps_archive(self):
        stop = threading.Event()

        def progress(done, total, message=None):
            if total == shred.PASSES and done >= 1:
                stop.set()

        with mock.patch("stillseal.shred.classify_storage", return_value=None):
            result = self.call(
                "encrypt",
                {"mode": "file", "recipientIds": [self.first], "shredOriginal": True},
                {"source": self.source, "out": self.out},
                cancel=stop,
                progress=progress,
            )
        self.assertTrue(self.out.exists())
        self.assertFalse(result.get("shredded"))
        self.assertIn("partially overwritten", result["shredWarning"])
        self.assertTrue(self.out.stat().st_size > 0)

    def test_folder_mode_is_rejected(self):
        folder = self.root / "tree"
        folder.mkdir()
        (folder / "note.txt").write_text("keep")
        sealed = self.root / "folder.mla"
        with self.assertRaises(VaultError) as raised:
            self.call(
                "encrypt",
                {"mode": "folder", "recipientIds": [self.first], "shredOriginal": True},
                {"source": folder, "out": sealed},
            )
        self.assertIn("file or text", str(raised.exception).lower())
        self.assertTrue((folder / "note.txt").exists())
        self.assertFalse(sealed.exists())


if __name__ == "__main__":
    unittest.main()
