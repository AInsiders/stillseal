"""Linux archive validation and atomic publication for StillSeal Setup.

Extraction is staged in a private directory. The user-selected folder is never
removed until a verified StillSeal package is ready to publish.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import tarfile
import tempfile

VERSION = "0.2.4"
PRODUCT = "StillSeal"
PACKAGE_ROOT = "Stillseal"
PACKAGE_FORMAT = "stillseal-linux-package/1"
PACKAGE_META = f"{PACKAGE_ROOT}/stillseal.package.json"
PROGRAM = f"{PACKAGE_ROOT}/Stillseal"
ARCHIVE_NAMES = (
    "stillseal_linux.tar.xz",
    f"Stillseal-Linux-{VERSION}-x86_64.tar.xz",
)

try:
    FilterError = tarfile.FilterError
except AttributeError:  # pragma: no cover - Python < 3.12
    FilterError = tarfile.ExtractError


class InstallError(RuntimeError):
    """An install-time error suitable for the setup UI."""


def _norm_name(name: str) -> str:
    name = name.replace("\\", "/").lstrip("/")
    while name.startswith("./"):
        name = name[2:]
    return name


def product_tar_filter(member, dest_path):
    """Constrain entries to the StillSeal product directory, not only dest parent."""
    checked = tarfile.data_filter(member, dest_path)
    if checked is None:
        return None
    name = _norm_name(checked.name)
    parts = Path(name).parts
    if not parts or parts[0] != PACKAGE_ROOT or ".." in parts:
        raise FilterError("Archive entry is outside the StillSeal product directory.")
    if name != PACKAGE_ROOT and not name.startswith(PACKAGE_ROOT + "/"):
        raise FilterError("Archive entry is outside the StillSeal product directory.")
    return checked


def default_archive(program_directory: Path) -> Path | None:
    chosen = os.environ.get("STILLSEAL_ARCHIVE")
    if chosen and Path(chosen).is_file():
        return Path(chosen)
    for name in ARCHIVE_NAMES:
        sibling = program_directory / name
        if sibling.is_file():
            return sibling
    return None


def is_stillseal_install(path: Path) -> bool:
    if not path.is_dir():
        return False
    meta = path / "stillseal.package.json"
    if meta.is_file():
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeError):
            return False
        return data.get("product") == PRODUCT and data.get("format") == PACKAGE_FORMAT
    return (path / "Stillseal").is_file() and (path / "_internal").is_dir()


def destination_allowed(path: Path) -> None:
    if not path.exists():
        return
    if not path.is_dir():
        raise InstallError("Choose an install folder.")
    try:
        empty = not any(path.iterdir())
    except OSError as error:
        raise InstallError("StillSeal could not read the install folder.") from error
    if empty:
        return
    if is_stillseal_install(path):
        return
    raise InstallError(
        "That folder is not a StillSeal installation. Choose an empty folder or an existing StillSeal install."
    )


def _inspect_bundle(bundle: tarfile.TarFile) -> dict:
    members = bundle.getmembers()
    by_name = {}
    for item in members:
        name = _norm_name(item.name)
        parts = Path(name).parts
        if not parts or parts[0] != PACKAGE_ROOT or ".." in parts:
            raise InstallError("This archive is not a StillSeal package.")
        if name in by_name:
            raise InstallError("This archive contains duplicate paths.")
        by_name[name] = item
    program = by_name.get(PROGRAM)
    if program is None or not program.isfile():
        raise InstallError("This archive does not contain the StillSeal program.")
    meta_member = by_name.get(PACKAGE_META)
    if meta_member is None or not meta_member.isfile():
        raise InstallError("This archive is missing authenticated StillSeal package metadata.")
    raw = bundle.extractfile(meta_member)
    if raw is None:
        raise InstallError("This archive is missing authenticated StillSeal package metadata.")
    try:
        data = json.loads(raw.read().decode("utf-8"))
    except (ValueError, UnicodeError) as error:
        raise InstallError("This archive is missing authenticated StillSeal package metadata.") from error
    if (
        not isinstance(data, dict)
        or data.get("format") != PACKAGE_FORMAT
        or data.get("product") != PRODUCT
        or data.get("packageRoot") != PACKAGE_ROOT
        or data.get("program") != PROGRAM
    ):
        raise InstallError("This archive is not an authenticated StillSeal package.")
    files = data.get("files")
    if not isinstance(files, dict) or PROGRAM not in files:
        raise InstallError("This archive is missing authenticated StillSeal package metadata.")
    for rel, digest in files.items():
        if not isinstance(rel, str) or not isinstance(digest, str):
            raise InstallError("Package metadata does not match the archive.")
        name = _norm_name(rel)
        if name != rel or not name.startswith(PACKAGE_ROOT + "/") or ".." in Path(name).parts:
            raise InstallError("Package metadata lists an unsafe path.")
        item = by_name.get(name)
        if item is None or not item.isfile():
            raise InstallError("Package metadata does not match the archive.")
        handle = bundle.extractfile(item)
        if handle is None:
            raise InstallError("Package metadata does not match the archive.")
        got = hashlib.sha256(handle.read()).hexdigest()
        if got != digest:
            raise InstallError("Package metadata does not match the archive.")
    return data


def inspect_archive(archive: Path) -> dict:
    if not archive.is_file():
        raise InstallError("Choose the StillSeal Linux archive.")
    try:
        bundle = tarfile.open(archive, "r:xz")
    except (OSError, tarfile.TarError) as error:
        raise InstallError("This file is not a StillSeal Linux archive.") from error
    with bundle:
        return _inspect_bundle(bundle)


def write_package_metadata(package_dir: Path, version: str = VERSION) -> dict:
    """Write authenticated package metadata into a built StillSeal directory."""
    files = {}
    for path in sorted(package_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = f"{PACKAGE_ROOT}/{path.relative_to(package_dir).as_posix()}"
        files[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    data = {
        "format": PACKAGE_FORMAT,
        "product": PRODUCT,
        "packageRoot": PACKAGE_ROOT,
        "program": PROGRAM,
        "version": version,
        "files": files,
    }
    (package_dir / "stillseal.package.json").write_text(
        json.dumps(data, sort_keys=True, separators=(",", ":")),
        encoding="utf-8",
    )
    return data


def _publish(extracted_root: Path, destination: Path) -> None:
    backup = None
    if destination.exists():
        if not any(destination.iterdir()):
            destination.rmdir()
        else:
            backup = destination.with_name(destination.name + ".stillseal-previous")
            if backup.exists():
                raise InstallError("A previous StillSeal backup folder is in the way. Remove it and try again.")
            destination.rename(backup)
    try:
        shutil.move(str(extracted_root), str(destination))
    except Exception:
        if backup is not None and backup.exists() and not destination.exists():
            backup.rename(destination)
        raise
    if backup is not None and backup.exists():
        shutil.rmtree(backup)


def install(archive: Path, destination: Path) -> Path:
    archive = Path(archive)
    destination = Path(destination).expanduser()
    if not archive.is_file():
        raise InstallError("Choose the StillSeal Linux archive.")
    destination_allowed(destination)
    staging = Path(tempfile.mkdtemp(prefix=".stillseal-install-"))
    try:
        try:
            bundle = tarfile.open(archive, "r:xz")
        except (OSError, tarfile.TarError) as error:
            raise InstallError("This file is not a StillSeal Linux archive.") from error
        with bundle:
            _inspect_bundle(bundle)
            destination_allowed(destination)
            bundle.extractall(staging, filter=product_tar_filter)
        extracted = staging / PACKAGE_ROOT
        if not extracted.is_dir() or not (extracted / "Stillseal").is_file():
            raise InstallError("This archive does not contain the StillSeal program.")
        meta = extracted / "stillseal.package.json"
        if not meta.is_file():
            raise InstallError("This archive is missing authenticated StillSeal package metadata.")
        data = json.loads(meta.read_text(encoding="utf-8"))
        if data.get("product") != PRODUCT or data.get("format") != PACKAGE_FORMAT:
            raise InstallError("This archive is not an authenticated StillSeal package.")
        (extracted / "Stillseal").chmod(0o755)
        destination.parent.mkdir(parents=True, exist_ok=True)
        _publish(extracted, destination)
        return destination
    finally:
        shutil.rmtree(staging, ignore_errors=True)
