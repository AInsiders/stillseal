"""Build an offline x86-64 desktop distribution from a prepared Python environment."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "setup"))
from linux_install import write_package_metadata

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("output", type=Path)
args = parser.parse_args()
with tempfile.TemporaryDirectory(prefix="stillseal-linux-") as temporary:
    work = Path(temporary)
    dist = work / "dist"
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--name", "Stillseal", "--onedir",
         "--distpath", dist, "--workpath", work / "build", "--specpath", work,
         "--add-data", f"{ROOT / 'ui'}:ui", "--add-binary", f"{ROOT / 'bin/stillseal-engine'}:bin",
         ROOT / "stillseal/__main__.py"], cwd=ROOT, check=True
    )
    write_package_metadata(dist / "Stillseal")
    with args.output.open("xb") as output:
        subprocess.run(["tar", "-C", dist, "-cJf", "-", "Stillseal"], stdout=output, check=True)
