"""Build the Windows installer with an existing Windows runtime and native executable."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# Qt Test / QML debug pieces ship with PySide6. StillSeal does not import them.
# SignalSpy.qml is a unit-test helper; do not copy it into the installer.
IGNORE = shutil.ignore_patterns(
    "__pycache__",
    "*.pyc",
    "QtTest",
    "QtTest.*",
    "QtQuickTest",
    "QtQuickTest.*",
    "Qt6Test.dll",
    "Qt6QuickTest.dll",
    "SignalSpy.qml",
    "qmltooling",
    "qmldbg_*.dll",
)


def replace_tree(src: Path, dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest, ignore=IGNORE)


def pack(runtime: Path, engine: Path, output: Path, cc: str = "x86_64-w64-mingw32-gcc") -> None:
    output = output.resolve()
    if output.exists():
        raise SystemExit("Choose a new output file.")
    if not (runtime / "Lib/site-packages/PySide6/QtWebEngineProcess.exe").is_file():
        raise SystemExit("The supplied runtime lacks the pinned Qt renderer.")
    with tempfile.TemporaryDirectory(prefix="stillseal-windows-") as temporary:
        work = Path(temporary)
        payload = work / "app"
        shutil.copytree(runtime, payload, ignore=IGNORE)
        for name in ("stillseal", "ui"):
            replace_tree(ROOT / name, payload / name)
        if (ROOT / "README.md").exists():
            shutil.copyfile(ROOT / "README.md", payload / "README.md")
        (payload / "bin").mkdir(exist_ok=True)
        shutil.copyfile(engine, payload / "bin/stillseal-engine.exe")
        (payload / "python313._pth").write_text("python313.zip\n.\nLib/site-packages\n")
        subprocess.run(
            [cc, "-O2", "-municode", "-mwindows", "-o", payload / "Stillseal.exe",
             HERE / "launcher.c", "-lfwpuclnt", "-lshell32", "-luser32", "-ladvapi32"],
            check=True,
        )
        script = (HERE / "setup.nsi").read_text().replace("STILLSEAL_PAYLOAD", str(payload)).replace(
            "STILLSEAL_OUTPUT", str(output)
        )
        command = work / "setup.nsi"
        command.write_text(script)
        subprocess.run(["makensis", "-V2", command], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("engine", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cc", default="x86_64-w64-mingw32-gcc")
    args = parser.parse_args()
    pack(args.runtime, args.engine, args.output, args.cc)
