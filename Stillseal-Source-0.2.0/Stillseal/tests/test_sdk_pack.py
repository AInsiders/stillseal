"""The published SDK zip ships archive + engines and omits the app UI and vault."""

from pathlib import Path
import tempfile
import unittest
import zipfile

SOURCE = Path(__file__).resolve().parents[1]
REPO = Path(__file__).resolve().parents[3]
SDK = REPO / "sdk"
if str(SDK) not in __import__("sys").path:
    __import__("sys").path.insert(0, str(SDK))

import pack as sdk_pack  # noqa: E402


class SdkPack(unittest.TestCase):
    def test_zip_contains_engine_and_archive_not_app(self):
        windows = SOURCE / "bin" / "stillseal-engine.exe"
        linux = SOURCE / "bin" / "stillseal-engine"
        if not windows.is_file():
            self.skipTest("Windows engine is not in bin/")
        with tempfile.TemporaryDirectory(prefix="stillseal-sdk-pack-") as raw:
            out = Path(raw) / "stillseal_sdk.zip"
            sdk_pack.build(
                out,
                windows_engine=windows,
                linux_engine=linux if linux.is_file() else None,
            )
            self.assertTrue(out.is_file())
            self.assertTrue(Path(str(out) + ".sha256").is_file())
            with zipfile.ZipFile(out) as zf:
                names = set(zf.namelist())
            prefix = f"stillseal-sdk-{sdk_pack.VERSION}/"
            self.assertIn(prefix + "stillseal/archive.py", names)
            self.assertIn(prefix + "stillseal_sdk/__init__.py", names)
            self.assertIn(prefix + "bin/stillseal-engine.exe", names)
            self.assertIn(prefix + "LICENSE", names)
            self.assertIn(prefix + "stillseal_sdk/LICENSE", names)
            with zipfile.ZipFile(out) as zf:
                license_text = zf.read(prefix + "LICENSE").decode("utf-8")
                sdk_license = zf.read(prefix + "stillseal_sdk/LICENSE").decode("utf-8")
                init_text = zf.read(prefix + "stillseal_sdk/__init__.py").decode("utf-8")
            collapsed = " ".join(license_text.split())
            self.assertIn("Copyright (c) 2026 A.Insiders Network. All rights reserved.", license_text)
            self.assertIn("All rights reserved", sdk_license)
            self.assertIn("not a license to ship the StillSeal SDK", collapsed)
            self.assertTrue(init_text.startswith("# Copyright (c) 2026 A.Insiders Network. All rights reserved."))
            blocked = {
                "desktop.py", "vault.py", "service.py", "shred.py",
                "passwords.py", "passwords.js", "app.js",
            }
            self.assertFalse(any(Path(name).name in blocked for name in names))
            self.assertFalse(any("/ui/" in name or name.startswith(prefix + "android/") for name in names))
            self.assertNotIn(prefix + "stillseal/__main__.py", names)
