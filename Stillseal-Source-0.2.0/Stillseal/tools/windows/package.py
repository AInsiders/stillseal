"""Build the Windows installer with an existing Windows runtime and native executable."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("runtime", type=Path)
parser.add_argument("engine", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--cc", default="x86_64-w64-mingw32-gcc")
args = parser.parse_args()
output = args.output.resolve()
if output.exists():
    parser.error("Choose a new output file.")
if not (args.runtime / "Lib/site-packages/PySide6/QtWebEngineProcess.exe").is_file():
    parser.error("The supplied runtime lacks the pinned Qt renderer.")
with tempfile.TemporaryDirectory(prefix="stillseal-windows-") as temporary:
    work = Path(temporary)
    payload = work / "app"
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(args.runtime, payload, ignore=ignore)
    for name in ("stillseal", "ui"):
        shutil.copytree(ROOT / name, payload / name, dirs_exist_ok=True, ignore=ignore)
    if (ROOT / "README.md").exists():
        shutil.copyfile(ROOT / "README.md", payload / "README.md")
    (payload / "bin").mkdir(exist_ok=True)
    shutil.copyfile(args.engine, payload / "bin/stillseal-engine.exe")
    (payload / "python313._pth").write_text("python313.zip\n.\nLib/site-packages\n")
    subprocess.run([args.cc, "-O2", "-municode", "-mwindows", "-o", payload / "Stillseal.exe",
                    HERE / "launcher.c", "-lfwpuclnt", "-lshell32", "-luser32", "-ladvapi32"], check=True)
    script = (HERE / "setup.nsi").read_text().replace("STILLSEAL_PAYLOAD", str(payload)).replace("STILLSEAL_OUTPUT", str(output))
    command = work / "setup.nsi"
    command.write_text(script)
    subprocess.run(["makensis", "-V2", command], check=True)
