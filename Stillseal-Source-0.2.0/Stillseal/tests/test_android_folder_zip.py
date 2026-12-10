"""Compile and run Android folder-zip safety checks without an emulator."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


def _java():
    home = os.environ.get("JAVA_HOME")
    if home:
        for name in ("java.exe", "java"):
            candidate = Path(home) / "bin" / name
            if candidate.is_file():
                return str(candidate)
    return "java"

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "android" / "src" / "org" / "stillseal" / "app" / "ZipSafety.java"
HOST = HERE / "FolderZipHost.java"


class AndroidFolderZipHost(unittest.TestCase):
    def test_zip_slip_and_round_trip(self):
        self.assertTrue(SOURCE.is_file(), SOURCE)
        self.assertTrue(HOST.is_file(), HOST)
        with tempfile.TemporaryDirectory(prefix="stillseal-android-folder-zip-") as raw:
            root = Path(raw)
            text = str(root.resolve()).replace("/", "\\").lower()
            self.assertNotIn("\\onedrive\\", text)
            classes = root / "classes"
            classes.mkdir()
            subprocess.run(
                [
                    _java(),
                    "-m",
                    "jdk.compiler/com.sun.tools.javac.Main",
                    "-source",
                    "11",
                    "-target",
                    "11",
                    "-d",
                    str(classes),
                    str(SOURCE),
                    str(HOST),
                ],
                check=True,
                timeout=60,
            )
            work = root / "work"
            work.mkdir()
            subprocess.run(
                [_java(), "-cp", str(classes), "org.stillseal.app.FolderZipHost", str(work)],
                check=True,
                timeout=60,
            )

    def test_folder_zip_uses_private_staging(self):
        text = (HERE.parent / "android" / "src" / "org" / "stillseal" / "app" / "FolderZip.java").read_text(
            encoding="utf-8"
        )
        self.assertIn("stillseal-rebuilt-stage", text)
        self.assertIn("cleanupAbandoned", text)
        self.assertIn("privateStaging", text)
        self.assertNotIn('File.createTempFile("stillseal-folder-", ".zip");', text)

    def test_app_js_progress_and_folder_status(self):
        text = (HERE.parent / "ui" / "app.js").read_text(encoding="utf-8")
        self.assertIn('id="job-progress"', text)
        self.assertIn("Zipping folder…", text)
        self.assertIn("Decrypting…", text)
        self.assertIn("job.percent = null", text)
        self.assertIn("the folder itself", text)
        desktop = (HERE.parent / "stillseal" / "desktop.py").read_text(encoding="utf-8")
        self.assertIn("Choose the folder itself to encrypt", desktop)
        patches = (HERE.parent / "android" / "apply_patches.py").read_text(encoding="utf-8")
        self.assertIn("choose the folder itself", patches)
        self.assertIn("FolderZip;->jsonRecord", patches)
        self.assertIn("FolderZip;->parseManifest", patches)
        self.assertIn("FolderZip;->shouldUnpack", patches)


if __name__ == "__main__":
    unittest.main()
