"""Compile SettingsRecords against the Android JSON stubs used by other host tests."""
import os
from pathlib import Path
import subprocess
import unittest

HERE = Path(__file__).resolve().parent
ANDROID = HERE.parent / "android"


def _java():
    home = os.environ.get("JAVA_HOME")
    candidates = []
    if home:
        candidates.append(Path(home))
    candidates += [
        Path(r"C:\Program Files\Android\Android Studio\jbr"),
        Path(os.environ.get("LOCALAPPDATA", ""), "Programs", "Android", "Android Studio", "jbr"),
        Path(r"C:\Program Files\JetBrains\Android Studio\jbr"),
    ]
    for root in candidates:
        for name in ("java.exe", "java"):
            exe = root / "bin" / name
            if exe.is_file():
                return str(exe)
    return "java"


def _android_jar():
    sdk = os.environ.get("ANDROID_SDK_ROOT") or os.environ.get("ANDROID_HOME")
    if not sdk:
        sdk = str(Path.home() / "AppData" / "Local" / "Android" / "Sdk")
    for api in ("android-36", "android-35", "android-34"):
        jar = Path(sdk) / "platforms" / api / "android.jar"
        if jar.is_file():
            return jar
    return None


class AndroidSettingsHost(unittest.TestCase):
    def test_settings_records_on_host(self):
        android_jar = _android_jar()
        if android_jar is None:
            self.skipTest("Android SDK platforms/android.jar is not installed")
        sources = [
            ANDROID / "src" / "org" / "stillseal" / "app" / "SettingsRecords.java",
            ANDROID / "src" / "org" / "stillseal" / "app" / "IdentityRecords.java",
            HERE / "SettingsRecordsHost.java",
        ]
        java = _java()
        if java == "java":
            self.skipTest("JAVA_HOME / Android Studio JBR is not available")
        import tempfile
        with tempfile.TemporaryDirectory(prefix="stillseal-settings-host-") as raw:
            classes = Path(raw) / "classes"
            classes.mkdir()
            subprocess.run(
                [
                    java,
                    "-m",
                    "jdk.compiler/com.sun.tools.javac.Main",
                    "-source",
                    "11",
                    "-target",
                    "11",
                    "-cp",
                    str(android_jar),
                    "-d",
                    str(classes),
                    *[str(path) for path in sources],
                ],
                check=True,
                timeout=60,
            )
            self.assertTrue((classes / "org" / "stillseal" / "app" / "SettingsRecords.class").is_file())
            self.assertTrue((classes / "org" / "stillseal" / "app" / "IdentityRecords.class").is_file())
            self.assertFalse((ANDROID / "src" / "org" / "stillseal" / "app" / "PasswordRecords.java").is_file())

    def test_shared_ui_has_settings_chrome(self):
        text = (HERE.parent / "ui" / "app.js").read_text(encoding="utf-8")
        self.assertIn("settings: 'Settings'", text)
        self.assertIn("wipe-vault", text)
        self.assertIn("WIPE ME", text)
        self.assertIn("local vault/database file", text)
        self.assertIn("revoke-key", text)
        self.assertIn("delete-identity", text)
        self.assertIn("Delete contact", text)
        self.assertIn("opts = ['text', 'file']", text)
        self.assertNotIn("mode-folder", text)
        self.assertIn("Folder encryption is not available", text)
        css = (HERE.parent / "ui" / "app.css").read_text(encoding="utf-8")
        self.assertIn(".accent-picker", css)
        mobile = (HERE.parent / "ui" / "mobile.css").read_text(encoding="utf-8")
        self.assertIn("repeat(5,", mobile)


if __name__ == "__main__":
    unittest.main()
