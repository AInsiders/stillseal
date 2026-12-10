"""StillSeal SDK round-trips the same archives as the app, without vault or GUI."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1]
REPO = Path(__file__).resolve().parents[3]
SDK = REPO / "sdk"
if str(SDK) not in sys.path:
    sys.path.insert(0, str(SDK))
if str(SOURCE) not in sys.path:
    sys.path.insert(0, str(SOURCE))

from stillseal import archive  # noqa: E402
import stillseal_sdk  # noqa: E402
from stillseal_sdk import (  # noqa: E402
    SdkError,
    decrypt,
    encrypt_file,
    encrypt_text,
    generate_identity,
    qr_parts,
    qr_read,
    unarmor,
    verify,
)


def _pythonpath():
    return os.pathsep.join([str(SDK), str(SOURCE)])


class SdkArchives(unittest.TestCase):
    def setUp(self):
        test = tempfile.TemporaryDirectory(prefix="stillseal-sdk-")
        self.addCleanup(test.cleanup)
        self.root = Path(test.name)
        self.alice = generate_identity()
        self.bob = generate_identity()
        self.assertNotEqual(self.alice.fingerprint, self.bob.fingerprint)
        self.assertNotIn("private=", repr(self.alice))

    def test_file_round_trip_and_app_archive_module(self):
        source = self.root / "payload.bin"
        source.write_bytes(bytes(range(256)) * 32)
        sealed = self.root / "payload.mla"
        encrypt_file(
            source, sealed, recipients=[self.alice.public], signer=self.bob.private,
            workdir=self.root,
        )
        dest = self.root / "out"
        dest.mkdir()
        result = decrypt(sealed, dest, self.alice.private, trusted=[self.bob.public], workdir=self.root)
        self.assertEqual(Path(result["path"]).read_bytes(), source.read_bytes())
        self.assertEqual(result["signerFingerprint"], self.bob.fingerprint)
        self.assertEqual(
            verify(sealed, self.alice.private, [self.bob.public], workdir=self.root),
            self.bob.fingerprint,
        )
        app_dest = self.root / "app-out"
        app_dest.mkdir()
        app = archive.decrypt(
            sealed, app_dest, [self.alice.private], [self.bob.public], self.root,
        )
        self.assertEqual(Path(app["path"]).read_bytes(), source.read_bytes())

    def test_app_file_decrypts_with_sdk(self):
        source = self.root / "from-app.txt"
        source.write_bytes(b"created by archive.encrypt")
        sealed = self.root / "from-app.mla"
        archive.encrypt(
            "file", source, sealed, [self.alice.public], self.alice.private, workdir=self.root,
        )
        dest = self.root / "sdk-out"
        dest.mkdir()
        result = decrypt(sealed, dest, self.alice.private, trusted=[self.alice.public], workdir=self.root)
        self.assertEqual(Path(result["path"]).read_bytes(), b"created by archive.encrypt")

    def test_text_armor_and_legacy_folder_decrypt(self):
        armored = encrypt_text(
            "hello StillSeal", [self.alice.public], signer=self.alice.private, workdir=self.root,
        )
        self.assertIn("BEGIN MLA ARCHIVE", armored)
        text = decrypt(unarmor(armored), None, self.alice.private, [self.alice.public], workdir=self.root)
        self.assertEqual(text["text"], "hello StillSeal")

        folder = self.root / "tree"
        nested = folder / "Docs"
        nested.mkdir(parents=True)
        (nested / "empty").mkdir()
        (nested / "note.txt").write_bytes(b"nested")
        sealed = self.root / "tree.mla"
        archive.encrypt("folder", folder, sealed, [self.alice.public], None, workdir=self.root)
        dest = self.root / "unzipped"
        dest.mkdir()
        result = decrypt(sealed, dest, self.alice.private, [self.alice.public], workdir=self.root)
        restored = Path(result["path"])
        self.assertTrue((restored / "Docs" / "empty").is_dir())
        self.assertEqual((restored / "Docs" / "note.txt").read_bytes(), b"nested")
        self.assertFalse((restored / "stillseal.folder.zip").exists())
        self.assertFalse(hasattr(stillseal_sdk, "encrypt_folder"))

    def test_qr_protocol_string(self):
        parts = qr_parts(self.alice.public)
        self.assertTrue(parts[0].startswith("Stillseal-Public/1/"))
        self.assertEqual(qr_read(parts), self.alice.public)
        with self.assertRaises(SdkError):
            qr_read(["not-a-stillseal-qr"])

    def test_cli_generate_encrypt_decrypt(self):
        env = os.environ.copy()
        env["PYTHONPATH"] = _pythonpath()
        public = self.root / "cli.mlapub"
        private = self.root / "cli.mlapriv"
        subprocess.check_call(
            [sys.executable, "-m", "stillseal_sdk", "generate", "--public", str(public), "--private", str(private)],
            env=env, cwd=str(self.root),
        )
        source = self.root / "cli.bin"
        source.write_bytes(b"cli-bytes")
        sealed = self.root / "cli.mla"
        subprocess.check_call(
            [sys.executable, "-m", "stillseal_sdk", "encrypt", "--file", str(source),
             "--recipient", str(public), "--signer", str(private), "--output", str(sealed)],
            env=env, cwd=str(self.root),
        )
        dest = self.root / "cli-out"
        dest.mkdir()
        out = subprocess.check_output(
            [sys.executable, "-m", "stillseal_sdk", "decrypt", "--input", str(sealed),
             "--output", str(dest), "--private", str(private), "--trust", str(public)],
            env=env, cwd=str(self.root), text=True,
        )
        restored = Path(out.strip())
        self.assertEqual(restored.read_bytes(), b"cli-bytes")

    def test_cli_version_states_all_rights_reserved(self):
        env = os.environ.copy()
        env["PYTHONPATH"] = _pythonpath()
        out = subprocess.check_output(
            [sys.executable, "-m", "stillseal_sdk", "--version"],
            env=env, cwd=str(self.root), text=True, stderr=subprocess.STDOUT,
        )
        collapsed = " ".join(out.split())
        self.assertIn("stillseal-sdk 0.2.7", collapsed)
        self.assertIn("Copyright (c) 2026 A.Insiders Network. All rights reserved.", collapsed)

    def test_import_does_not_load_vault_or_gui(self):
        env = os.environ.copy()
        env["PYTHONPATH"] = _pythonpath()
        subprocess.check_call(
            [sys.executable, "-c",
             "import stillseal_sdk; "
             "import sys; "
             "assert 'stillseal.desktop' not in sys.modules; "
             "assert 'stillseal.vault' not in sys.modules; "
             "assert 'stillseal.service' not in sys.modules; "
             "assert 'PySide6' not in sys.modules"],
            env=env, cwd=str(SOURCE),
        )


if __name__ == "__main__":
    unittest.main()
