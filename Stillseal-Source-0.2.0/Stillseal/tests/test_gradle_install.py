"""Android Studio install tasks must not uninstall the production package."""
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
GRADLE = ROOT / "android-studio" / "app" / "build.gradle.kts"
README = ROOT / "android-studio" / "README.md"


class GradleInstall(unittest.TestCase):
    def test_signer_mismatch_does_not_uninstall_production_package(self):
        text = GRADLE.read_text(encoding="utf-8")
        self.assertNotIn('adbOutput("-s", serial, "uninstall", "org.stillseal.rebuilt")', text)
        self.assertNotIn("uninstalling org.stillseal.rebuilt", text)
        self.assertIn("signer mismatch", text)
        self.assertIn("was NOT uninstalled", text)
        self.assertIn('applicationIdSuffix = ".debug"', text)
        self.assertIn("org.stillseal.rebuilt.debug", text)
        self.assertIn('applicationId = "org.stillseal.rebuilt"', text)
        readme = README.read_text(encoding="utf-8")
        self.assertNotIn("the build uninstalls it", readme)
        self.assertIn("does **not** uninstall", readme)


if __name__ == "__main__":
    unittest.main()
