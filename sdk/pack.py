# Copyright (c) 2026 A.Insiders Network. All rights reserved.
"""Build stillseal_sdk.zip: Python SDK + engines, without the app UI or vault."""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import zipfile

REPO = Path(__file__).resolve().parents[1]
SOURCE = REPO / "Stillseal-Source-0.2.0" / "Stillseal"
SDK = Path(__file__).resolve().parent
VERSION = "0.2.7"
FORBIDDEN = {
    "desktop.py",
    "vault.py",
    "service.py",
    "shred.py",
    "decryption_keys.py",
    "passwords.py",
    "passwords.js",
    "password-generator.js",
    "app.js",
    "index.html",
}

PYPROJECT = """[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "stillseal-sdk"
version = "%s"
description = "Encrypt and decrypt StillSeal archives from Python or the command line"
readme = "README.md"
requires-python = ">=3.11"
license = { text = "Copyright (c) 2026 A.Insiders Network. All rights reserved." }
authors = [{ name = "A.Insiders Network" }]
classifiers = ["License :: Other/Proprietary License"]

[project.scripts]
stillseal-sdk = "stillseal_sdk.cli:main"

[project.urls]
Homepage = "https://github.com/AInsiders/stillseal"
Releases = "https://github.com/AInsiders/stillseal/releases"

[tool.setuptools.packages.find]
include = ["stillseal_sdk*", "stillseal"]

[tool.setuptools.package-data]
stillseal_sdk = ["bin/*", "LICENSE"]
""" % VERSION


def _copy_module(src: Path, dest: Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)


def build(destination: Path, *, windows_engine: Path, linux_engine: Path | None) -> Path:
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        destination.unlink()
    staging = destination.parent / f".stillseal-sdk-pack-{os.getpid()}"
    if staging.exists():
        shutil.rmtree(staging)
    root = staging / f"stillseal-sdk-{VERSION}"
    try:
        (root / "stillseal").mkdir(parents=True)
        (root / "stillseal" / "__init__.py").write_text(
            "# Copyright (c) 2026 A.Insiders Network. All rights reserved.\n", encoding="utf-8"
        )
        _copy_module(SOURCE / "stillseal" / "archive.py", root / "stillseal" / "archive.py")
        shutil.copytree(
            SDK / "stillseal_sdk",
            root / "stillseal_sdk",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "bin"),
        )
        shutil.copy2(SDK / "README.md", root / "README.md")
        shutil.copy2(SDK / "LICENSE", root / "LICENSE")
        shutil.copy2(SDK / "LICENSE", root / "stillseal_sdk" / "LICENSE")
        license_text = (root / "LICENSE").read_text(encoding="utf-8")
        if "All rights reserved" not in license_text or "A.Insiders Network" not in license_text:
            raise SystemExit("SDK LICENSE must state A.Insiders Network copyright and All rights reserved.")
        (root / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
        examples = root / "examples"
        examples.mkdir()
        shutil.copy2(SDK / "examples" / "encrypt_decrypt.py", examples / "encrypt_decrypt.py")

        bindir = root / "bin"
        bindir.mkdir()
        shutil.copy2(windows_engine, bindir / "stillseal-engine.exe")
        if linux_engine is not None:
            shutil.copy2(linux_engine, bindir / "stillseal-engine")
        packaged = root / "stillseal_sdk" / "bin"
        packaged.mkdir()
        shutil.copy2(windows_engine, packaged / "stillseal-engine.exe")
        if linux_engine is not None:
            shutil.copy2(linux_engine, packaged / "stillseal-engine")

        names = [path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()]
        blocked = [name for name in names if Path(name).name in FORBIDDEN]
        if blocked:
            raise SystemExit(f"SDK package contains app files that do not belong: {blocked}")
        if "stillseal/archive.py" not in names:
            raise SystemExit("SDK package is missing stillseal/archive.py")
        if "bin/stillseal-engine.exe" not in names:
            raise SystemExit("SDK package is missing the Windows engine")
        if any(name.startswith("ui/") or name.startswith("android/") for name in names):
            raise SystemExit("SDK package contains UI or Android app files")

        with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for path in sorted(root.rglob("*")):
                if not path.is_file():
                    continue
                rel = path.relative_to(staging).as_posix()
                info = zipfile.ZipInfo(rel)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                mode = 0o100755 if path.name == "stillseal-engine" else 0o100644
                info.external_attr = mode << 16
                zf.writestr(info, path.read_bytes())
        digest = hashlib.sha256(destination.read_bytes()).hexdigest()
        destination.with_suffix(destination.suffix + ".sha256").write_text(
            f"{digest}  {destination.name}\n", encoding="ascii"
        )
        return destination
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Package the StillSeal SDK zip")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--windows-engine",
        type=Path,
        default=SOURCE / "bin" / "stillseal-engine.exe",
    )
    parser.add_argument(
        "--linux-engine",
        type=Path,
        default=SOURCE / "bin" / "stillseal-engine",
    )
    args = parser.parse_args(argv)
    linux = args.linux_engine if args.linux_engine.is_file() else None
    if not args.windows_engine.is_file():
        raise SystemExit(f"Windows engine not found: {args.windows_engine}")
    path = build(args.out, windows_engine=args.windows_engine, linux_engine=linux)
    print(path)
    print(path.with_suffix(path.suffix + ".sha256"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
