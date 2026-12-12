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
            ANDROID / "src" / "org" / "stillseal" / "app" / "PublicKeyText.java",
            ANDROID / "stubs" / "org" / "stillseal" / "app" / "Vault.java",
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
            self.assertTrue((classes / "org" / "stillseal" / "app" / "PublicKeyText.class").is_file())
            self.assertFalse((ANDROID / "src" / "org" / "stillseal" / "app" / "PasswordRecords.java").is_file())

    def test_shared_ui_has_settings_chrome(self):
        text = (HERE.parent / "ui" / "app.js").read_text(encoding="utf-8")
        self.assertIn("settings: 'Settings'", text)
        self.assertIn("wipe-vault", text)
        self.assertIn("WIPE ME", text)
        self.assertIn("Erase this device’s vault", text)
        self.assertIn("Save or load a backup", text)
        self.assertIn("export-backup", text)
        self.assertIn("import-backup", text)
        self.assertIn("Save a backup file", text)
        self.assertIn("Load a backup file", text)
        self.assertIn("This phone or computer does not change.", text)
        self.assertIn(
            "The keys, contacts, and settings on this phone or computer will be removed",
            text,
        )
        self.assertIn("How to use StillSeal", text)
        self.assertIn("Write this password down", text)
        self.assertIn("Load this backup file?", text)
        self.assertIn("Load backup file", text)
        self.assertIn("The backup file itself is not deleted.", text)
        self.assertIn("the password for that backup file", text)
        self.assertIn("Save a copy of this key", text)
        self.assertIn("Load a key backup", text)
        self.assertIn("restore && !single && vault.exists && !confirmed", text)
        self.assertNotIn("Use this backup on this device?", text)
        self.assertNotIn("Use this backup", text)
        self.assertNotIn("Replace everything on this device?", text)
        self.assertNotIn("Replace vault", text)
        self.assertNotIn("replace everything", text.lower())
        self.assertNotIn("this device will then use", text.lower())
        self.assertNotIn("Restore backup", text)
        self.assertIn("password-toggle", text)
        self.assertIn("Make my key", text)
        self.assertIn("vault: 'Keys'", text)
        self.assertNotIn("vault-backups", text)
        self.assertNotIn("open-passwords", text)
        self.assertNotIn("StillsealPasswords", text)
        self.assertNotIn("Manage passwords", text)
        html = (HERE.parent / "ui" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("passwords.js", html)
        self.assertNotIn("password-generator.js", html)
        self.assertFalse((HERE.parent / "tools" / "update_ui.py").is_file())
        self.assertIn("revoke-key", text)
        self.assertIn("delete-identity", text)
        self.assertIn("Delete contact", text)
        self.assertIn("opts = ['text', 'file']", text)
        self.assertNotIn("mode-folder", text)
        self.assertIn("Folder encryption is not available", text)
        css = (HERE.parent / "ui" / "app.css").read_text(encoding="utf-8")
        self.assertIn(".accent-picker", css)
        self.assertIn(".backup-panel", css)
        self.assertIn(".password-wrap", css)
        self.assertIn(".how-to", css)
        patches = (HERE.parent / "android" / "apply_patches.py").read_text(encoding="utf-8")
        self.assertIn('"qr.js"', patches)
        self.assertIn("jsQR.js", patches)
        self.assertIn("replaceFresh", patches)
        self.assertIn("restore_create", patches)
        self.assertIn("android.intent.action.SEND", patches)
        self.assertIn("android.intent.action.SEND_MULTIPLE", patches)
        self.assertIn("ShareIntake", patches)
        self.assertIn("PublicKeyText", patches)
        self.assertIn("consumeShare", patches)
        self.assertIn("takeShareMark", patches)
        self.assertIn("share-text", text)
        self.assertIn("Share as text", text)
        self.assertIn("Paste public key", text)
        self.assertIn("importPublicText", text)
        self.assertIn("publicText", text)
        self.assertIn("share-encrypt", text)
        self.assertIn("share-decrypt", text)
        self.assertIn("Encrypt or decrypt?", text)
        self.assertIn("consumeShare", text)
        self.assertIn("takeShareMark", text)
        self.assertIn("Password manager UI must not ship", patches)
        self.assertIn('android:debuggable="true"', patches)
        self.assertIn('package_id.endswith(".debug")', patches)
        mobile = (HERE.parent / "ui" / "mobile.css").read_text(encoding="utf-8")
        self.assertIn("repeat(5,", mobile)


if __name__ == "__main__":
    unittest.main()
