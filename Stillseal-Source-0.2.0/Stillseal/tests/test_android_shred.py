"""Compile and run the Android Gutmann helper against disposable temp files."""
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
SOURCE = HERE.parent / "android" / "src" / "org" / "stillseal" / "app" / "GutmannShred.java"
HOST = HERE / "GutmannShredHost.java"


class AndroidGutmannHost(unittest.TestCase):
    def test_overwrite_success_skip_interrupt(self):
        self.assertTrue(SOURCE.is_file(), SOURCE)
        self.assertTrue(HOST.is_file(), HOST)
        with tempfile.TemporaryDirectory(prefix="stillseal-android-shred-") as raw:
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
                [_java(), "-cp", str(classes), "org.stillseal.app.GutmannShredHost", str(work)],
                check=True,
                timeout=60,
            )

    def test_app_js_shows_shred_on_android_file_encrypt(self):
        text = (HERE.parent / "ui" / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("!onAndroid() && d.mode === 'file'", text)
        self.assertIn("data.shredOriginal = d.mode === 'file' && !!d.shredOriginal", text)
        self.assertIn("Shred original after encryption (Gutmann, 35 passes)", text)
        self.assertIn("Off by default. This destroys the original file.", text)


if __name__ == "__main__":
    unittest.main()
