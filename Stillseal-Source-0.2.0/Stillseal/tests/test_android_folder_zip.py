"""Host folder checks and an optional round trip against a rebuilt APK on Android."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from uuid import uuid4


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
    @unittest.skipUnless(os.environ.get("STILLSEAL_TEST_SERIAL") and os.environ.get("STILLSEAL_TEST_APK"),
                         "Set STILLSEAL_TEST_SERIAL and STILLSEAL_TEST_APK for the Android runtime check.")
    def test_packed_payload_on_android(self):
        """Run against a built APK using the project SDK, without installing or opening the app."""
        sdk = Path(os.environ.get("ANDROID_SDK_ROOT") or os.environ["ANDROID_HOME"])
        platform = sdk / "platforms/android-36/android.jar"
        d8 = sdk / "build-tools/36.0.0" / ("d8.bat" if os.name == "nt" else "d8")
        adb = sdk / "platform-tools" / ("adb.exe" if os.name == "nt" else "adb")
        stub_source = HERE.parent / "android/stubs/org/stillseal/app"
        apk = Path(os.environ["STILLSEAL_TEST_APK"]).resolve(strict=True)
        remote = "/data/local/tmp/stillseal-folder-" + uuid4().hex

        def device(*args):
            subprocess.run([adb, "-s", os.environ["STILLSEAL_TEST_SERIAL"], *args], check=True, timeout=60)

        with tempfile.TemporaryDirectory(prefix="stillseal-android-art-") as raw:
            work = Path(raw)
            classes, stubs = work / "classes", work / "stubs"
            classes.mkdir()
            stubs.mkdir()
            compiler = [_java(), "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "11", "-target", "11"]
            subprocess.run([*compiler, "-cp", platform, "-d", stubs, stub_source / "FilesAPI.java",
                            stub_source / "Payload.java"], check=True, timeout=60)
            subprocess.run([*compiler, "-cp", os.pathsep.join(map(str, (platform, stubs))), "-d", classes,
                            HERE / "AndroidFolderPayloadHost.java"], check=True, timeout=60)
            dex = work / "fixture.jar"
            subprocess.run([d8, "--lib", platform, "--classpath", stubs, "--min-api", "30",
                            "--output", dex, *classes.rglob("*.class")], check=True, timeout=60)
            device("shell", "mkdir", remote)
            try:
                device("shell", "mkdir", remote + "/cache")
                device("push", dex, remote + "/fixture.jar")
                device("push", apk, remote + "/app.apk")
                device("shell", "chmod", "444", remote + "/fixture.jar", remote + "/app.apk")
                device("shell", f"CLASSPATH={remote}/fixture.jar:{remote}/app.apk", "app_process", "/system/bin",
                       "org.stillseal.app.AndroidFolderPayloadHost", remote + "/cache")
            finally:
                device("shell", "rm", "-rf", remote)

    def test_folder_destination_ancestry(self):
        sdk = Path(os.environ.get("ANDROID_SDK_ROOT") or os.environ.get("ANDROID_HOME")
                   or Path.home() / "AppData/Local/Android/Sdk")
        android_jar = next(iter(sorted((sdk / "platforms").glob("android-*/android.jar"), reverse=True)), None)
        if android_jar is None:
            self.skipTest("Android SDK platforms/android.jar is not installed")
        android = HERE.parent / "android"
        sources = [*sorted((android / "stubs").rglob("*.java")),
                   SOURCE.with_name("FolderPicker.java"), HERE / "FolderPickerHost.java"]
        with tempfile.TemporaryDirectory(prefix="stillseal-picker-host-") as classes:
            subprocess.run([_java(), "-m", "jdk.compiler/com.sun.tools.javac.Main",
                            "-cp", str(android_jar), "-d", classes, *sources],
                           check=True, timeout=60)
            subprocess.run([_java(), "-cp", os.pathsep.join((classes, str(android_jar))),
                            "org.stillseal.app.FolderPickerHost"], check=True, timeout=60)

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
        self.assertIn("ArchiveOps.temp(context)", text)
        self.assertIn("ArchiveOps.release(zip)", text)
        self.assertNotIn("java.io.tmpdir", text)
        self.assertNotIn('File.createTempFile("stillseal-folder-", ".zip");', text)

    def test_app_js_progress_and_folder_status(self):
        text = (HERE.parent / "ui" / "app.js").read_text(encoding="utf-8")
        self.assertIn('id="job-progress"', text)
        self.assertIn("Encrypting…", text)
        self.assertIn("Decrypting…", text)
        self.assertIn("job.percent = null", text)
        self.assertIn("opts = ['text', 'file']", text)
        self.assertNotIn("Use this folder", text)
        self.assertNotIn("All files and subfolders are included", text)
        desktop = (HERE.parent / "stillseal" / "desktop.py").read_text(encoding="utf-8")
        self.assertIn("Folder encryption is not available", desktop)
        self.assertNotIn("Choose the folder itself to encrypt", desktop)
        patches = (HERE.parent / "android" / "apply_patches.py").read_text(encoding="utf-8")
        self.assertIn("FolderZip;->jsonRecord", patches)
        self.assertIn("FolderZip;->parseManifest", patches)
        self.assertIn("FolderZip;->shouldUnpack", patches)
        folder_zip = (HERE.parent / "android" / "src" / "org" / "stillseal" / "app" / "FolderZip.java").read_text(
            encoding="utf-8"
        )
        self.assertIn("Folder encryption is not available", folder_zip)


if __name__ == "__main__":
    unittest.main()
