"""Optional Gutmann overwrite of the exact file that was encrypted."""
from dataclasses import dataclass
import ctypes
from ctypes import wintypes
import hashlib
import os
from pathlib import Path
import re
import secrets
import stat
import sys

from . import archive

CHUNK = archive.CHUNK
PASSES = 35
PARTIAL = (
    "The original file may be partially overwritten. The encrypted archive was kept. "
    "The original should not be treated as intact."
)

# Peter Gutmann, "Secure Deletion of Data from Magnetic and Solid-State Memory":
# four random passes, then these 27 patterns in randomized order, then four random.
GUTMANN_FIXED = (
    bytes([0x55]),
    bytes([0xAA]),
    bytes([0x92, 0x49, 0x24]),
    bytes([0x49, 0x24, 0x92]),
    bytes([0x24, 0x92, 0x49]),
    bytes([0x00]),
    bytes([0x11]),
    bytes([0x22]),
    bytes([0x33]),
    bytes([0x44]),
    bytes([0x55]),
    bytes([0x66]),
    bytes([0x77]),
    bytes([0x88]),
    bytes([0x99]),
    bytes([0xAA]),
    bytes([0xBB]),
    bytes([0xCC]),
    bytes([0xDD]),
    bytes([0xEE]),
    bytes([0xFF]),
    bytes([0x92, 0x49, 0x24]),
    bytes([0x49, 0x24, 0x92]),
    bytes([0x24, 0x92, 0x49]),
    bytes([0x6D, 0xB6, 0xDB]),
    bytes([0xB6, 0xDB, 0x6D]),
    bytes([0xDB, 0x6D, 0xB6]),
)

_COW_FS = {"btrfs", "zfs", "bcachefs", "overlay", "overlay2", "aufs", "nilfs2", "refs"}
_FLASH_FS = {"f2fs", "ubifs", "jffs2", "squashfs"}
_RAM_FS = {"tmpfs", "ramfs", "rootfs"}
_OK_LINUX_FS = {"ext2", "ext3", "ext4", "xfs", "jfs", "vfat", "exfat", "ntfs", "ntfs3", "msdos", "fat"}
_OK_WINDOWS_FS = {"NTFS", "FAT", "FAT32", "exFAT"}
_CLOUD_PARTS = {"onedrive", "dropbox", "google drive", "icloud drive", "icloud", "box", "pcloud drive"}
_CLOUD_ATTR = 0x00400000 | 0x00040000 | 0x00080000 | 0x00100000
_SPARSE_COMPRESSED = 0x200 | 0x800 | 0x4000


class ShredSkip(archive.ArchiveError):
    """The original must be left alone; the archive is already saved."""


class ShredInterrupted(archive.ArchiveError):
    """Overwrite started; the original may no longer be intact."""

    def __init__(self, message=PARTIAL):
        super().__init__(message)


@dataclass(frozen=True)
class FileId:
    path: str
    dev: int
    ino: int
    size: int
    nlink: int
    digest: bytes = b""


def supported_platform():
    return os.name == "nt" or sys.platform.startswith("linux")


def confirm_text(source, destination, flash_warning=False):
    text = (
        f"Source:\n{source}\n\nEncrypted archive:\n{destination}\n\n"
        "Overwriting is irreversible. Backups and snapshots may retain copies."
    )
    if flash_warning:
        text += "\n\nOn flash storage and SSDs, copies may remain after overwrite."
    return text


def gutmann_passes():
    patterns = list(GUTMANN_FIXED)
    secrets.SystemRandom().shuffle(patterns)
    return (None, None, None, None, *patterns, None, None, None, None)


def same_file(first, second):
    return (first.dev, first.ino, first.size, first.digest) == (
        second.dev, second.ino, second.size, second.digest)


def _hash_fd(fd):
    hasher = hashlib.sha256()
    os.lseek(fd, 0, os.SEEK_SET)
    while True:
        chunk = os.read(fd, CHUNK)
        if not chunk:
            break
        hasher.update(chunk)
    return hasher.digest()


def capture(path):
    path = archive.safe_local(path)
    fd = os.open(
        path,
        os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0),
    )
    try:
        info = os.fstat(fd)
        identity = _identity(path, info)
        digest = _hash_fd(fd)
        os.lseek(fd, 0, os.SEEK_SET)
        again = os.fstat(fd)
        if again.st_size != info.st_size or again.st_dev != info.st_dev or again.st_ino != info.st_ino:
            raise ShredSkip("The original file changed or was replaced. It was not overwritten.")
        return FileId(
            path=identity.path, dev=identity.dev, ino=identity.ino, size=identity.size,
            nlink=identity.nlink, digest=digest,
        )
    finally:
        os.close(fd)


def classify_storage(path):
    """Return a skip reason, or None when in-place Gutmann overwrite is supported."""
    path = archive.safe_local(path)
    fd = os.open(
        path,
        os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0),
    )
    try:
        info = os.fstat(fd)
        try:
            _identity(path, info)
        except ShredSkip as error:
            return str(error)
        if os.name == "nt":
            return _classify_windows(path, info)
        if sys.platform.startswith("linux"):
            return _classify_linux(path, info)
        return "Shredding is only available on Windows and Linux. The original file was kept."
    finally:
        os.close(fd)


def overwrite(path, identity, cancel=None, progress=None):
    path = archive.safe_local(identity.path if identity is not None else path)
    if identity is not None and os.path.normcase(os.path.abspath(path)) != os.path.normcase(os.path.abspath(identity.path)):
        raise ShredSkip("The original file changed or was replaced. It was not overwritten.")
    flags = os.O_RDWR | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    started = False
    try:
        info = os.fstat(fd)
        current = _identity(path, info)
        live_digest = _hash_fd(fd)
        os.lseek(fd, 0, os.SEEK_SET)
        after = os.fstat(fd)
        if after.st_size != info.st_size or after.st_dev != info.st_dev or after.st_ino != info.st_ino:
            raise ShredSkip("The original file changed or was replaced. It was not overwritten.")
        current = FileId(
            path=current.path, dev=current.dev, ino=current.ino, size=current.size,
            nlink=current.nlink, digest=live_digest,
        )
        if identity is not None and not same_file(identity, current):
            raise ShredSkip("The original file changed or was replaced. It was not overwritten.")
        if identity is not None and identity.digest and live_digest != identity.digest:
            raise ShredSkip("The original file changed or was replaced. It was not overwritten.")
        if current.nlink > 1:
            raise ShredSkip("The original file has multiple hard links. It was not overwritten.")
        reason = classify_storage(path)
        if reason:
            raise ShredSkip(reason)
        size = current.size
        for index, pattern in enumerate(gutmann_passes(), 1):
            if cancel and cancel.is_set():
                if started:
                    raise ShredInterrupted()
                raise archive.ArchiveError("Operation canceled.")
            os.lseek(fd, 0, os.SEEK_SET)
            remaining = size
            while remaining:
                if cancel and cancel.is_set():
                    raise ShredInterrupted()
                length = min(remaining, CHUNK)
                block = os.urandom(length) if pattern is None else _repeat(pattern, length)
                written = os.write(fd, block)
                if written <= 0:
                    raise ShredInterrupted()
                remaining -= written
                started = True
            if size == 0:
                started = True
            os.fsync(fd)
            if progress:
                progress(index, PASSES)
        if cancel and cancel.is_set():
            raise ShredInterrupted()
    except (ShredSkip, ShredInterrupted, archive.ArchiveError):
        os.close(fd)
        fd = None
        raise
    except OSError as error:
        os.close(fd)
        fd = None
        if started:
            raise ShredInterrupted() from error
        raise ShredSkip(
            "StillSeal could not overwrite the original file. It was not shredded."
        ) from error
    os.close(fd)
    fd = None
    try:
        os.unlink(path)
    except OSError as error:
        raise ShredInterrupted() from error


def _identity(path, info):
    if not stat.S_ISREG(info.st_mode):
        raise ShredSkip("Shredding applies to individual files only. The original was kept.")
    attrs = getattr(info, "st_file_attributes", 0)
    if stat.S_ISLNK(info.st_mode) or attrs & 0x400:
        raise ShredSkip("The original uses a symbolic link or reparse point. It was not overwritten.")
    if attrs & _CLOUD_ATTR:
        raise ShredSkip("The original is in a cloud-sync folder. It was not overwritten.")
    if attrs & _SPARSE_COMPRESSED:
        raise ShredSkip(
            "The original uses compressed, sparse, or encrypted storage that cannot be overwritten in place. "
            "It was not overwritten."
        )
    if info.st_nlink > 1:
        raise ShredSkip("The original file has multiple hard links. It was not overwritten.")
    return FileId(path=str(path), dev=info.st_dev, ino=info.st_ino, size=info.st_size, nlink=info.st_nlink)


def _repeat(pattern, length):
    if len(pattern) == 1:
        return pattern * length
    return (pattern * ((length // len(pattern)) + 1))[:length]


def _cloud_reason(path):
    parts = {part.lower() for part in Path(path).parts}
    if parts & _CLOUD_PARTS:
        return "The original is in a cloud-sync folder. It was not overwritten."
    roots = []
    for key in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        value = os.environ.get(key)
        if value:
            roots.append(Path(value))
    home = Path.home()
    for name in ("OneDrive", "Dropbox", "Google Drive", "iCloudDrive", "Box"):
        roots.append(home / name)
    try:
        resolved = Path(path).resolve()
    except OSError:
        resolved = Path(path)
    for root in roots:
        try:
            resolved.relative_to(Path(root).resolve(strict=False))
        except (ValueError, OSError):
            continue
        if Path(root).exists():
            return "The original is in a cloud-sync folder. It was not overwritten."
    return None


def _classify_windows(path, info):
    cloud = _cloud_reason(path)
    if cloud:
        return cloud
    kernel32 = ctypes.windll.kernel32
    drive = str(Path(path).anchor)
    if not drive.endswith("\\"):
        drive += "\\"
    kind = kernel32.GetDriveTypeW(drive)
    if kind == 4:
        return "The original is on a network share. It was not overwritten."
    if kind not in (2, 3):
        return "The original is not on a local disk that supports in-place overwrite. It was not overwritten."
    fs_name = ctypes.create_unicode_buffer(32)
    if not kernel32.GetVolumeInformationW(drive, None, 0, None, None, None, fs_name, 32):
        return "StillSeal could not confirm the filesystem. The original file was kept."
    name = fs_name.value
    if name.upper() == "REFS":
        return "The original is on copy-on-write storage (ReFS). It was not overwritten."
    if name not in _OK_WINDOWS_FS:
        return (
            f"The original is on {name or 'an unrecognized filesystem'}, which is not eligible for in-place overwrite. "
            "It was not overwritten."
        )
    magnetic = _windows_seek_penalty(drive)
    if magnetic is False:
        return "The original is on a solid-state drive. Gutmann overwriting is not used on SSDs. The original file was kept."
    if magnetic is None:
        return (
            "StillSeal could not confirm that the original is on a local magnetic disk. "
            "The original file was kept."
        )
    return None


def _windows_seek_penalty(drive):
    kernel32 = ctypes.windll.kernel32
    GENERIC_READ = 0x80000000
    FILE_SHARE = 0x1 | 0x2
    OPEN_EXISTING = 3
    IOCTL_STORAGE_QUERY_PROPERTY = 0x002D1400
    volume = r"\\.\%s" % drive.rstrip("\\")

    class Query(ctypes.Structure):
        _fields_ = [("PropertyId", ctypes.c_uint32), ("QueryType", ctypes.c_uint32),
                    ("AdditionalParameters", ctypes.c_ubyte * 1)]

    invalid = ctypes.c_void_p(-1).value
    handle = kernel32.CreateFileW(volume, GENERIC_READ, FILE_SHARE, None, OPEN_EXISTING, 0, None)
    if handle in (0, -1, invalid):
        handle = kernel32.CreateFileW(volume, 0, FILE_SHARE, None, OPEN_EXISTING, 0, None)
    if handle in (0, -1, invalid):
        return None
    try:
        query = Query(7, 0, (ctypes.c_ubyte * 1)())
        out = ctypes.create_string_buffer(64)
        returned = wintypes.DWORD()
        if not kernel32.DeviceIoControl(handle, IOCTL_STORAGE_QUERY_PROPERTY, ctypes.byref(query),
                                        ctypes.sizeof(query), out, 64, ctypes.byref(returned), None):
            return None
        if returned.value < 9:
            return None
        return bool(out.raw[8])
    finally:
        kernel32.CloseHandle(handle)


def _classify_linux(path, info):
    cloud = _cloud_reason(path)
    if cloud:
        return cloud
    fs = _linux_fs(path)
    if fs is None:
        return "StillSeal could not confirm the filesystem. The original file was kept."
    if fs in archive._REMOTE_TYPES or fs.startswith("fuse."):
        return "The original is on a network or remote filesystem. It was not overwritten."
    if fs in _COW_FS:
        return f"The original is on copy-on-write storage ({fs}). It was not overwritten."
    if fs in _FLASH_FS or fs in _RAM_FS:
        return "The original is not on a local magnetic disk. It was not overwritten."
    if fs not in _OK_LINUX_FS:
        return (
            f"The original is on {fs}, which is not eligible for in-place overwrite. "
            "It was not overwritten."
        )
    rotational = _linux_rotational(info.st_dev)
    if rotational is False:
        return "The original is on a solid-state drive. Gutmann overwriting is not used on SSDs. The original file was kept."
    if rotational is None:
        return (
            "StillSeal could not confirm that the original is on a local magnetic disk. "
            "The original file was kept."
        )
    return None


def _linux_fs(path):
    mountinfo = Path("/proc/self/mountinfo")
    if not mountinfo.is_file():
        return None
    mount, fs = "", ""
    text = mountinfo.read_text()
    target = str(Path(path))
    for line in text.splitlines():
        info, separator, details = line.partition(" - ")
        if not separator:
            continue
        field = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), info.split()[4])
        if len(field) >= len(mount) and (target == field or target.startswith(field.rstrip("/") + "/")):
            mount, fs = field, details.split()[0]
    return fs or None


def _linux_rotational(st_dev):
    try:
        node = Path(f"/sys/dev/block/{os.major(st_dev)}:{os.minor(st_dev)}")
    except (AttributeError, OverflowError, OSError):
        return None
    if not node.exists():
        return None
    seen = set()

    def walk(current):
        try:
            current = current.resolve()
        except OSError:
            return None
        if current in seen:
            return None
        seen.add(current)
        rot = current / "queue" / "rotational"
        if rot.is_file():
            try:
                return rot.read_text().strip() == "1"
            except OSError:
                return None
        slaves = current / "slaves"
        if slaves.is_dir():
            values = []
            try:
                entries = list(slaves.iterdir())
            except OSError:
                return None
            if entries:
                for slave in entries:
                    value = walk(Path("/sys/block") / slave.name)
                    if value is None:
                        value = walk(slave)
                    if value is None:
                        return None
                    values.append(value)
                if values:
                    return all(values)
        if (current / "partition").is_file():
            return walk(current.parent)
        return None

    return walk(node)
