"""Rebuild and sign the recovered Android app, preserving the original native engine."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
BASE_SHA256 = "ca340d468e9a6192f29de6aaa86fc48093224d7b08d80964ad16b0956097fff8"
APKTOOL_SHA256 = "dbf930b076c6b9be08d57c449cacefc3bdd6b71ebd59b3066fc0e1f5b14f9423"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build(args):
    build_tools = args.build_tools.resolve(strict=True)
    android_jar = args.android_jar.resolve(strict=True)
    apktool = args.apktool.resolve(strict=True)
    original = args.base.resolve(strict=True)
    if sha(original) != BASE_SHA256:
        raise ValueError("The original Android APK does not match the recovered 0.1.3 base.")
    if sha(apktool) != APKTOOL_SHA256:
        raise ValueError("The Apktool JAR does not match version 3.0.3.")
    with tempfile.TemporaryDirectory(prefix="stillseal-apk-") as temporary:
        work = Path(temporary)
        framework = work / "framework"
        tree = work / "base"
        addon_classes = work / "classes"
        addon_classes.mkdir()
        extra = work / "extra"
        extra.mkdir()

        def tool(name):
            path = build_tools / name
            if os.name == "nt":
                for ext in (".bat", ".cmd", ".exe"):
                    candidate = path.with_suffix(ext)
                    if candidate.exists():
                        return candidate
            return path

        def command(*items):
            argv = [str(item) for item in items]
            if os.name == "nt" and argv[0].lower().endswith((".bat", ".cmd")):
                argv = ["cmd", "/c", *argv]
            subprocess.run(argv, cwd=work, check=True, timeout=180)

        command("java", "-jar", apktool, "d", "-p", framework, "-o", tree, original)
        for patch in ("apply_patches.py", "apply_filename_patches.py"):
            command(sys.executable, HERE / patch, tree)
        stub_classes = work / "stub-classes"
        stub_classes.mkdir()
        stubs = sorted((HERE / "stubs").rglob("*.java"))
        sources = sorted((HERE / "src").rglob("*.java"))
        command("java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "11",
                "-target", "11", "-cp", android_jar, "-d", stub_classes, *stubs)
        command("java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "11",
                "-target", "11", "-cp", os.pathsep.join((str(android_jar), str(stub_classes))),
                "-d", addon_classes, *sources)
        classes = list(addon_classes.rglob("*.class"))
        command(tool("d8"), "--lib", android_jar, "--min-api", "30", "--output", extra, *classes)
        patched, input_apk, aligned = (work / p for p in ("patched.apk", "merged.apk", "aligned.apk"))
        command("java", "-jar", apktool, "b", "-p", framework, "-o", patched, tree)
        with ZipFile(patched) as source, ZipFile(input_apk, "w") as merged:
            for entry in source.infolist():
                merged.writestr(entry, source.read(entry))
            merged.write(extra / "classes.dex", "classes2.dex", ZIP_DEFLATED)
        command(tool("zipalign"), "-P", "16", "-f", "4", input_apk, aligned)
        signed = work / "signed.apk"
        command(tool("apksigner"), "sign", "--ks", args.keystore.resolve(strict=True),
                "--ks-pass", f"file:{args.password_file.resolve(strict=True)}", "--ks-key-alias", args.alias,
                "--v4-signing-enabled", "false", "--out", signed, aligned)
        command(tool("apksigner"), "verify", "--verbose", signed)
        command(tool("zipalign"), "-c", "-P", "16", "4", signed)
        with ZipFile(signed) as apk, ZipFile(original) as base:
            if apk.testzip() is not None or not all(apk.read(name) == base.read(name) for name in
                    ("lib/arm64-v8a/libstillseal_mla.so", "lib/x86_64/libstillseal_mla.so")):
                raise ValueError("The signed APK does not contain the original native libraries.")
        output = args.output.resolve()
        with output.open("xb") as dest:
            dest.write(signed.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=HERE / "original-0.1.3.apk")
    for key in ("apktool", "build-tools", "android-jar", "keystore", "password-file", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--alias", required=True)
    build(parser.parse_args())


if __name__ == "__main__":
    main()
