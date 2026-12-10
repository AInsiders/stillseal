"""Windows installer copy filters drop unused Qt Test / debug files."""
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools" / "windows"))
from package import IGNORE  # noqa: E402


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
