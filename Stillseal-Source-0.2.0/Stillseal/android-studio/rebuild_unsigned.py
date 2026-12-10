"""Rebuild an unsigned, zipaligned StillSeal APK via the existing apktool pipeline.

Android Studio / Gradle signs this APK (debug keystore for Run/Play, or the
keystore chosen in Build > Generate Signed Bundle / APK). Keep this script's
unsigned steps aligned with android/build.py; do not sign here.
"""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent
ANDROID = HERE.parent / "android"
BASE_SHA256 = "ca340d468e9a6192f29de6aaa86fc48093224d7b08d80964ad16b0956097fff8"
APKTOOL_SHA256 = "dbf930b076c6b9be08d57c449cacefc3bdd6b71ebd59b3066fc0e1f5b14f9423"
NATIVE_LIBS = (
    "lib/arm64-v8a/libstillseal_mla.so",
    "lib/x86_64/libstillseal_mla.so",
)


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def java_executable(explicit: Path | None) -> Path | str:
    if explicit is not None:
        return explicit
    home = os.environ.get("JAVA_HOME")
    if home:
        name = "java.exe" if os.name == "nt" else "java"
        candidate = Path(home) / "bin" / name
        if candidate.exists():
            return candidate
        # Gradle's java.home can already be the JRE/JDK root or its jre subfolder.
        nested = Path(home) / "jre" / "bin" / name
        if nested.exists():
            return nested
    return "java"


def tool_path(build_tools: Path, name: str) -> Path:
    path = build_tools / name
    if os.name == "nt":
        for ext in (".exe", ".bat", ".cmd"):
            candidate = path.with_suffix(ext)
            if candidate.exists():
                return candidate
    return path


def command(java: Path | str, cwd: Path, timeout: int, *items) -> None:
    argv = [str(item) for item in items]
    if argv and argv[0] != str(java) and argv[0].lower() == "java":
        argv[0] = str(java)
    if os.name == "nt" and argv[0].lower().endswith((".bat", ".cmd")):
        argv = ["cmd", "/c", *argv]
    print("+", *argv, flush=True)
    subprocess.run(argv, cwd=cwd, check=True, timeout=timeout)


def rebuild(args: argparse.Namespace) -> None:
    java = java_executable(args.java)
    build_tools = args.build_tools.resolve(strict=True)
    android_jar = args.android_jar.resolve(strict=True)
    apktool = args.apktool.resolve(strict=True)
    original = args.base.resolve(strict=True)
    android = args.android_dir.resolve(strict=True)
    output = args.output.resolve()
    if sha(original) != BASE_SHA256:
        raise ValueError("The original Android APK does not match the recovered 0.1.3 base.")
    if sha(apktool) != APKTOOL_SHA256:
        raise ValueError("The Apktool JAR does not match version 3.0.3.")
    output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="stillseal-studio-") as temporary:
        work = Path(temporary)
        framework = work / "framework"
        tree = work / "base"
        stub_classes = work / "stub-classes"
        addon_classes = work / "classes"
        extra = work / "extra"
        stub_classes.mkdir()
        addon_classes.mkdir()
        extra.mkdir()

        def run(*items, timeout=180):
            command(java, work, timeout, *items)

        run("java", "-jar", apktool, "d", "-p", framework, "-o", tree, original, timeout=600)
        run(sys.executable, android / "apply_patches.py", tree, args.application_id, timeout=300)
        run(sys.executable, android / "apply_filename_patches.py", tree, timeout=300)
        stubs = sorted((android / "stubs").rglob("*.java"))
        sources = sorted((android / "src").rglob("*.java"))
        run(
            "java",
            "-m",
            "jdk.compiler/com.sun.tools.javac.Main",
            "-source",
            "11",
            "-target",
            "11",
            "-cp",
            android_jar,
            "-d",
            stub_classes,
            *stubs,
        )
        run(
            "java",
            "-m",
            "jdk.compiler/com.sun.tools.javac.Main",
            "-source",
            "11",
            "-target",
            "11",
            "-cp",
            os.pathsep.join((str(android_jar), str(stub_classes))),
            "-d",
            addon_classes,
            *sources,
        )
        classes = list(addon_classes.rglob("*.class"))
        run(tool_path(build_tools, "d8"), "--lib", android_jar, "--min-api", "30", "--output", extra, *classes)
        patched, merged, aligned = (work / name for name in ("patched.apk", "merged.apk", "aligned.apk"))
        run("java", "-jar", apktool, "b", "-p", framework, "-o", patched, tree, timeout=600)
        with ZipFile(patched) as source, ZipFile(merged, "w") as dest:
            for entry in source.infolist():
                dest.writestr(entry, source.read(entry))
            dest.write(extra / "classes.dex", "classes2.dex", ZIP_DEFLATED)
        run(tool_path(build_tools, "zipalign"), "-P", "16", "-f", "4", merged, aligned)
        with ZipFile(aligned) as apk, ZipFile(original) as base:
            if apk.testzip() is not None:
                raise ValueError("The unsigned APK failed zip integrity checks.")
            for name in NATIVE_LIBS:
                if apk.read(name) != base.read(name):
                    raise ValueError("The unsigned APK does not contain the original native libraries.")
        output.write_bytes(aligned.read_bytes())
        print(f"Wrote unsigned APK {output}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=ANDROID / "original-0.1.3.apk")
    parser.add_argument("--android-dir", type=Path, default=ANDROID)
    parser.add_argument("--apktool", type=Path, required=True)
    parser.add_argument("--build-tools", type=Path, required=True)
    parser.add_argument("--android-jar", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--java", type=Path)
    parser.add_argument("--application-id", default="org.stillseal.rebuilt")
    rebuild(parser.parse_args())


if __name__ == "__main__":
    main()
