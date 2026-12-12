"""Windows uses Explorer; Linux keeps Qt's native dialog; Android keeps the system picker."""
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


class PlatformChoosers(unittest.TestCase):
    def test_windows_explorer_linux_qt_android_system(self):
        desktop = (ROOT / "stillseal" / "desktop.py").read_text(encoding="utf-8")
        picker = (ROOT / "stillseal" / "windows_picker.py").read_text(encoding="utf-8")
        ui = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        patches = (ROOT / "android" / "apply_patches.py").read_text(encoding="utf-8")
        self.assertIn("pick_path", desktop)
        self.assertIn('if os.name == "nt"', desktop)
        self.assertIn("QFileDialog.getOpenFileName", desktop)
        self.assertIn("QFileDialog.getExistingDirectory", desktop)
        self.assertIn("QFileDialog.getSaveFileName", desktop)
        self.assertIn("_OPEN", picker)
        self.assertIn("_FOS_PICKFOLDERS", picker)
        self.assertIn("_FOS_FORCEFILESYSTEM", picker)
        self.assertNotIn("DontUseNativeDialog", desktop)
        self.assertIn("Open the Android file picker", ui)
        self.assertIn("android.intent.action.SEND", patches)
        self.assertIn("ShareIntake", patches)

    def test_explorer_dialog_can_be_created(self):
        from stillseal.windows_picker import _cancelled, probe
        self.assertTrue(probe("StillSeal"))
        self.assertTrue(_cancelled(OSError(0, "cancel", None, 1223)))
        self.assertTrue(_cancelled(OSError(0, "cancel", None, -2147023673)))
        self.assertFalse(_cancelled(OSError(0, "other", None, 5)))


if __name__ == "__main__":
    unittest.main()
