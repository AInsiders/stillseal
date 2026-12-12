"""Windows installer copy filters drop unused Qt Test / debug files."""
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools" / "windows"))
from package import IGNORE, replace_tree  # noqa: E402


class WindowsPackageIgnore(unittest.TestCase):
    def test_signalspy_and_qml_debug_plugins_are_not_copied(self):
        with tempfile.TemporaryDirectory(prefix="stillseal-win-ignore-") as raw:
            src = Path(raw) / "src"
            dest = Path(raw) / "dest"
            (src / "Lib/site-packages/PySide6/qml/QtTest").mkdir(parents=True)
            (src / "Lib/site-packages/PySide6/qml/QtTest/SignalSpy.qml").write_text(
                "not-spyware", encoding="utf-8"
            )
            (src / "Lib/site-packages/PySide6/QtTest.pyd").write_bytes(b"pyd")
            (src / "Lib/site-packages/PySide6/Qt6Test.dll").write_bytes(b"dll")
            (src / "Lib/site-packages/PySide6/plugins/qmltooling").mkdir(parents=True)
            (src / "Lib/site-packages/PySide6/plugins/qmltooling/qmldbg_tcp.dll").write_bytes(b"dbg")
            (src / "Lib/site-packages/PySide6/QtWebEngineProcess.exe").write_bytes(b"ok")
            shutil.copytree(src, dest, ignore=IGNORE)
            copied = {path.relative_to(dest).as_posix() for path in dest.rglob("*") if path.is_file()}
            self.assertEqual(copied, {"Lib/site-packages/PySide6/QtWebEngineProcess.exe"})
            self.assertFalse(any("SignalSpy" in name for name in copied))
            self.assertFalse(any("QtTest" in name for name in copied))
            self.assertFalse(any("qmltooling" in name for name in copied))

    def test_stale_password_manager_files_are_replaced(self):
        with tempfile.TemporaryDirectory(prefix="stillseal-win-replace-") as raw:
            src = Path(raw) / "src"
            dest = Path(raw) / "dest"
            src.mkdir()
            dest.mkdir()
            (src / "app.js").write_text("current", encoding="utf-8")
            (dest / "passwords.js").parent.mkdir(parents=True, exist_ok=True)
            (dest / "passwords.js").write_text("old-manager", encoding="utf-8")
            (dest / "password-generator.js").write_text("old-generator", encoding="utf-8")
            (dest / "app.js").write_text("stale", encoding="utf-8")
            replace_tree(src, dest)
            copied = {path.name for path in dest.rglob("*") if path.is_file()}
            self.assertEqual(copied, {"app.js"})
            self.assertEqual((dest / "app.js").read_text(encoding="utf-8"), "current")

    def test_nsis_installers_are_version_1_0(self):
        for name in ("setup.nsi", "setup-portable.nsi"):
            script = (ROOT / "tools" / "windows" / name).read_text(encoding="utf-8")
            with self.subTest(name=name):
                self.assertIn('DisplayVersion" "1.0"', script)
                self.assertIn('VIProductVersion "1.0.0.0"', script)
                self.assertIn('VIAddVersionKey "ProductVersion" "1.0"', script)
