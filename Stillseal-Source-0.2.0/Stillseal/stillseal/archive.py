"""Stream the Stillseal USTAR profile through the pinned native MLA engine."""

from base64 import b64decode, b64encode
from contextlib import contextmanager
import ctypes
import errno
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import threading
import unicodedata
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "bin" / ("stillseal-engine.exe" if os.name == "nt" else "stillseal-engine")
CHUNK = 256 * 1024
PART = 1024 ** 3
MAX_FILE = 1024 ** 4
MAX_ROWS = 20000
MAX_MANIFEST = 8 * 1024 * 1024
START = "-----BEGIN MLA ARCHIVE-----"
END = "-----END MLA ARCHIVE-----"
FOLDER_ZIP = "stillseal.folder.zip"
RESERVED = re.compile(r"(?i)^(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:[.]|$)")
_ZIP_OK = {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
_REMOTE_TYPES = {"nfs", "nfs4", "cifs", "smb3", "smbfs", "9p", "afs", "ceph", "glusterfs", "ncpfs",
                 "autofs", "davfs", "fuse.sshfs", "fuse.rclone", "fuse.gvfsd-fuse", "fuse.davfs"}
_CLOUD_PARTS = {"onedrive", "dropbox", "google drive", "icloud drive", "icloud", "box", "pcloud drive"}
STAGE_PREFIX = ".stillseal-"
STAGE_DIR_NAME = ".stillseal-stage"


class ArchiveError(ValueError):
    """A local file or authentication error suitable for display."""


def _looks_cloud(path):
    try:
        parts = {part.lower() for part in Path(path).resolve().parts}
    except OSError:
        parts = {part.lower() for part in Path(path).parts}
    return bool(parts & _CLOUD_PARTS)


def _private_stage_dir(workdir):
    """Private local directory for plaintext zip staging. Never the archive destination parent."""
    candidates = []
    if workdir is not None:
        candidates.append(Path(workdir))
    candidates.append(Path(tempfile.gettempdir()))
    for base in candidates:
        try:
            checked = safe_local(base)
        except (OSError, ArchiveError):
            continue
        if _looks_cloud(checked):
            continue
        stage = checked / STAGE_DIR_NAME
        try:
            stage.mkdir(parents=True, exist_ok=True, mode=0o700)
            return stage
        except OSError:
            continue
    raise ArchiveError("StillSeal could not find a private local folder for temporary files.")


def cleanup_abandoned(directory):
    """Remove leftover plaintext staging files from a previous run."""
    if directory is None:
        return
    root = Path(directory)
    if not root.is_dir():
        return
    for item in list(root.iterdir()):
        name = item.name
        if not (name.startswith(STAGE_PREFIX) or name == STAGE_DIR_NAME or (
                name.startswith("stillseal-folder-") and name.endswith(".zip"))):
            continue
        try:
            if item.is_dir():
                shutil.rmtree(item)
            elif item.is_file():
                item.unlink()
        except OSError:
            pass


def _note(progress, done, total, message=None):
    if not progress:
        return
    try:
        progress(done, total, message)
    except TypeError:
        progress(done, total)


def _unique(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ArchiveError("The archive manifest contains duplicate fields.")
    return record


def fingerprint(key):
    return hashlib.sha256(key).hexdigest().upper()


def safe_local(value, *, missing=False):
    """Reject symlink and reparse components and Windows nonlocal volumes."""
    path = Path(os.path.abspath(value))
    if os.name == "nt":
        if path.drive.startswith("\\\\") or not path.drive or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in (2, 3):
            raise ArchiveError("Choose a path on a local drive.")
        if any(":" in component for component in path.parts[1:]):
            raise ArchiveError("Choose a regular local file.")
    elif os.name == "posix" and Path("/proc/self/mountinfo").is_file():
        # Check before inspecting the path so selecting an automount does not
        # cause the kernel to contact its backing service.
        mount, fs = "", ""
        for line in Path("/proc/self/mountinfo").read_text().splitlines():
            info, separator, details = line.partition(" - ")
            if separator:
                field = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), info.split()[4])
                if len(field) >= len(mount) and (str(path) == field or str(path).startswith(field.rstrip("/") + "/")):
                    mount, fs = field, details.split()[0]
        if fs in _REMOTE_TYPES:
            raise ArchiveError("Choose a path on a locally mounted filesystem.")
    for component in (*reversed(path.parents), path):
        try:
            info = component.lstat()
        except FileNotFoundError:
            if missing and component == path:
                break
            raise
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ArchiveError("Choose a path without symbolic links or reparse points.")
    return path


def read_file(value):
    path = safe_local(value)
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    source = os.fdopen(fd, "rb")
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        source.close()
        raise ArchiveError("Choose a regular file.")
    return source


def put_new(target, data):
    target = safe_local(target, missing=True)
    with tempfile.TemporaryDirectory(prefix=".stillseal-", dir=target.parent) as temporary:
        stage = Path(temporary) / "output"
        with stage.open("xb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        publish(stage, target)


def publish(stage, target):
    safe_local(target, missing=True)
    if os.name == "nt":
        os.rename(stage, target)  # Windows fails if the destination exists.
    else:
        libc = ctypes.CDLL(None, use_errno=True)
        if not hasattr(libc, "renameat2"):
            raise ArchiveError("This system lacks atomic no-overwrite file publication.")
        result = libc.renameat2(-100, os.fsencode(stage), -100, os.fsencode(target), 1)
        if result:
            number = ctypes.get_errno()
            if number in (errno.EINVAL, errno.ENOSYS, errno.EOPNOTSUPP):
                raise ArchiveError("The destination does not support atomic no-overwrite publication.")
            raise OSError(number, os.strerror(number))
        fd = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def sync_published(path):
    """Flush a published archive to stable storage before any follow-on work."""
    path = safe_local(path)
    flags = os.O_RDWR | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    if os.name != "nt":
        parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)


class _Discard:
    def write(self, data):
        return len(data)

    def flush(self):
        return None

    def close(self):
        return None


class _HashWriter:
    def __init__(self, hasher):
        self.hasher = hasher

    def write(self, data):
        self.hasher.update(data)
        return len(data)

    def flush(self):
        return None

    def close(self):
        return None


def _run(operation, *, keys=(), other=(), paths=(), feed=None, cancel=None, progress=None):
    command = [str(ENGINE), operation, *(str(p) for p in paths)]
    def pack(values):
        return b",".join(b64encode(data) for data in values)

    metadata = pack(keys) + b"|" + pack(other) + b"\n"
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          creationflags=flags) as child:
        lines = []
        errors = []
        writing_error = []

        def receive():
            for raw in child.stdout:
                line = raw.decode("ascii").strip()
                if line.startswith("progress\t"):
                    if progress:
                        _, done, maximum = line.split("\t")
                        label = "Encrypting…" if operation == "encrypt" else "Decrypting…" if operation == "decrypt" else "Working…"
                        _note(progress, int(done), int(maximum), label)
                else:
                    lines.append(line)

        def stderr():
            errors.append(child.stderr.read().decode("utf-8", errors="replace").strip())

        def send():
            try:
                with child.stdin as out:
                    if operation != "generate":
                        out.write(metadata)
                        out.flush()
                    if feed:
                        feed(out)
            except BrokenPipeError:
                pass
            except Exception as failure:
                writing_error.append(failure)
                child.terminate()

        threads = [threading.Thread(target=action) for action in (receive, stderr, send)]
        for worker in threads:
            worker.start()
        while child.poll() is None:
            if cancel and cancel.wait(0.05):
                child.kill()
                break
            if cancel is None:
                child.wait()
        status = child.wait()
        for worker in threads:
            worker.join()
        if cancel and cancel.is_set():
            raise ArchiveError("Operation canceled.")
        if writing_error:
            raise writing_error[0]
        if status:
            message = errors[0]
            allowed = ("Choose", "The archive", "Archive authentication", "Import", "More than", "Only",
                       "Unsupported recipient", "Unlock", "Invalid", "This is", "The declared", "Payload")
            raise ArchiveError(message if message.startswith(allowed) else "The archive engine could not complete the operation.")
    return lines


def make_keys():
    public, private = _run("generate")
    return b64decode(public, validate=True), b64decode(private, validate=True)


def public_from_private(private):
    return b64decode(_run("derive", keys=[private])[0], validate=True)


def validate_public(public):
    return b64decode(_run("validate", keys=[public])[0], validate=True)


def _name(name, *, version=1):
    if (not isinstance(name, str) or name in {"", ".", ".."} or "/" in name
            or len(name) > 255 or any(unicodedata.category(char) in {"Cc", "Cf", "Cs"}
                                     and (version == 1 or char not in "\u200c\u200d") for char in name)):
        raise ArchiveError("An original filename contains unsupported characters.")
    if version == 1 and (len(name.encode("utf-8")) > 255 or any(c in name for c in "\\:")
                         or name.endswith((" ", ".")) or RESERVED.match(name)):
        raise ArchiveError("A filename needs extended name support on the receiving device.")
    return name


def _portable(name):
    try:
        _name(name)
    except ArchiveError:
        return False
    return True


def _fold(name):
    return unicodedata.normalize("NFC", name).casefold()


def _items(kind, source, cancel):
    if kind == "text":
        data = source.encode("utf-8")
        if not data or len(data) > MAX_MANIFEST:
            raise ArchiveError("Enter text no larger than 8 MiB.")
        return "", [("", "f", len(data), data)]
    source = safe_local(source)
    name = _name(source.name, version=2)
    if kind == "file":
        with read_file(source) as opened:
            size = os.fstat(opened.fileno()).st_size
        return name, [("", "f", size, source)]
    if kind != "folder" or not source.is_dir():
        raise ArchiveError("Choose a regular file or a folder.")
    rows = []

    def walk(parent, relative):
        if len(relative) >= 100:
            raise ArchiveError("The folder contains too many nested levels.")
        for path in sorted(parent.iterdir(), key=lambda entry: entry.name):
            if (cancel and cancel.is_set()) or len(rows) >= MAX_ROWS:
                raise ArchiveError("Operation canceled." if cancel and cancel.is_set() else "The folder contains too many entries.")
            info = path.lstat()
            if (stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400
                    or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode))):
                raise ArchiveError("Folder archives support regular files and directories.")
            parts = (*relative, _name(path.name, version=2))
            directory = stat.S_ISDIR(info.st_mode)
            rows.append(("/".join(parts), "d" if directory else "f", 0 if directory else info.st_size, path))
            if directory:
                walk(path, parts)

    walk(source, ())
    return name, rows


def _header(name, size):
    entry = tarfile.TarInfo(name)
    entry.size = size
    entry.mode = 0o600
    entry.mtime = 0
    return entry.tobuf(format=tarfile.USTAR_FORMAT)


def _ustar_name(head):
    if not isinstance(head, (bytes, bytearray)) or len(head) != 512:
        raise ArchiveError("Invalid archive data record.")
    raw = bytes(head[:100]).split(b"\0", 1)[0]
    try:
        return raw.decode("ascii")
    except UnicodeDecodeError as error:
        raise ArchiveError("Invalid archive data record.") from error


def _ustar_size(head):
    try:
        return int(head[124:135], 8)
    except (TypeError, ValueError) as error:
        raise ArchiveError("Invalid archive data record.") from error


def _looks_folder_zip(head):
    if not head or head == b"\0" * 512:
        return False
    try:
        name = _ustar_name(head)
    except ArchiveError:
        return False
    return name == FOLDER_ZIP or name.startswith(FOLDER_ZIP + ".")


def _detect_packed(stream, kind, packed):
    if packed or kind != "folder":
        return packed
    pos = stream.tell()
    peek = stream.read(512)
    stream.seek(pos)
    return _looks_folder_zip(peek)


def _parts(length):
    for start in range(0, max(1, length), PART):
        yield min(PART, max(0, length - start))


def _padding(length):
    return b"\0" * (-length % 512)


def _transfer(source, output, length, cancel=None, hasher=None):
    remaining = length
    while remaining:
        if cancel and cancel.is_set():
            raise ArchiveError("Operation canceled.")
        data = source.read(min(remaining, CHUNK))
        if not data:
            raise ArchiveError("The file ended before its declared size.")
        if hasher is not None:
            hasher.update(data)
        if output is not None:
            output.write(data)
        remaining -= len(data)


def _writer(rows, manifest, cancel, progress, source_id=None):
    def feed(output):
        goal = sum(row[2] for row in rows) + len(manifest)
        done = len(manifest)
        output.write(_header("stillseal.json", len(manifest)))
        output.write(manifest + _padding(len(manifest)))
        hasher = hashlib.sha256() if source_id is not None else None
        for index, (_, kind, size, source) in enumerate(rows):
            if kind == "d":
                continue
            with (io.BytesIO(source) if isinstance(source, bytes) else read_file(source)) as data:
                if source_id is not None and not isinstance(source, bytes):
                    info = os.fstat(data.fileno())
                    if (info.st_dev != source_id.dev or info.st_ino != source_id.ino
                            or info.st_size != source_id.size):
                        raise ArchiveError("The original file changed or was replaced.")
                for part, length in enumerate(_parts(size)):
                    record = f"items/{index}" + (f".{part}" if part else "")
                    output.write(_header(record, length))
                    _transfer(data, output, length, cancel, hasher)
                    output.write(_padding(length))
                    done += length
                    _note(progress, done, goal, "Encrypting…")
                if data.read(1):
                    raise ArchiveError("An input file changed during encryption.")
        if source_id is not None and hasher is not None and hasher.digest() != source_id.digest:
            raise ArchiveError("The original file changed during encryption.")
        output.write(b"\0" * 1024)
    return feed


def _safe_zip_member(filename):
    """Return (path parts, is_dir) for a zip name, or reject slip/absolute/dot paths."""
    if not isinstance(filename, str) or "\0" in filename or "\\" in filename:
        raise ArchiveError("The folder zip contains an unsafe path.")
    is_dir = filename.endswith("/")
    body = filename[:-1] if is_dir else filename
    if not body or body.startswith("/") or "//" in body or re.match(r"^[A-Za-z]:($|/)", body):
        raise ArchiveError("The folder zip contains an unsafe path.")
    parts = body.split("/")
    if any(part in ("", ".", "..") for part in parts) or len(parts) > 100:
        raise ArchiveError("The folder zip contains an unsafe path.")
    return parts, is_dir


def _zip_forbidden(info):
    if info.flag_bits & 0x1:
        return True
    is_dir = info.filename.endswith("/") or bool(info.external_attr & 0x10)
    if info.compress_type not in _ZIP_OK and not is_dir:
        return True
    mode = info.external_attr >> 16
    if not mode:
        return False
    if stat.S_ISLNK(mode) or stat.S_ISFIFO(mode) or stat.S_ISCHR(mode) or stat.S_ISBLK(mode) or stat.S_ISSOCK(mode):
        return True
    return stat.S_ISDIR(mode) and not is_dir


def _write_folder_zip(rows, zip_file, cancel, progress=None):
    goal = sum(size for _, kind, size, _ in rows if kind == "f") or 1
    done = 0
    _note(progress, 0, goal, "Zipping folder…")
    close = False
    if not hasattr(zip_file, "write"):
        zip_file = Path(zip_file).open("wb")
        close = True
    try:
        with zipfile.ZipFile(zip_file, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
            for rel, kind, size, source in rows:
                if cancel and cancel.is_set():
                    raise ArchiveError("Operation canceled.")
                if kind == "d":
                    info = zipfile.ZipInfo(rel + "/")
                    info.create_system = 3
                    info.external_attr = (0o40700 << 16) | 0x10
                    zf.writestr(info, b"")
                    continue
                info = zipfile.ZipInfo(rel)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = 0o100600 << 16
                with read_file(source) as data, zf.open(info, "w") as dest:
                    _transfer(data, dest, size, cancel)
                    if data.read(1):
                        raise ArchiveError("An input file changed during encryption.")
                done += size
                _note(progress, done, goal, "Zipping folder…")
        zip_file.flush()
        try:
            os.fsync(zip_file.fileno())
        except (OSError, AttributeError, io.UnsupportedOperation):
            pass
        zip_file.seek(0, io.SEEK_END)
        return zip_file.tell()
    finally:
        if close:
            zip_file.close()


def _zip_feed(zip_stream, zip_size, manifest, cancel, progress):
    def feed(output):
        goal = zip_size + len(manifest)
        done = len(manifest)
        output.write(_header("stillseal.json", len(manifest)))
        output.write(manifest + _padding(len(manifest)))
        zip_stream.seek(0)
        for part, length in enumerate(_parts(zip_size)):
            record = FOLDER_ZIP + (f".{part}" if part else "")
            output.write(_header(record, length))
            _transfer(zip_stream, output, length, cancel)
            output.write(_padding(length))
            done += length
            _note(progress, done, goal, "Encrypting…")
        if zip_stream.read(1):
            raise ArchiveError("An input file changed during encryption.")
        output.write(b"\0" * 1024)
    return feed


def _skip_zero_tail(stream):
    while True:
        extra = stream.read(CHUNK)
        if not extra:
            return
        if extra.rstrip(b"\0"):
            raise ArchiveError("Invalid archive termination.")


def _restore_zip_payload(stream, target, cancel):
    part = 0
    total = 0
    while True:
        head = stream.read(512)
        if head == b"\0" * 512:
            rest = stream.read(512)
            if rest not in (b"", b"\0" * 512):
                raise ArchiveError("Invalid archive termination.")
            if part == 0:
                raise ArchiveError("Invalid archive data record.")
            _skip_zero_tail(stream)
            return
        if len(head) != 512:
            raise ArchiveError("Invalid archive data record.")
        size = _ustar_size(head)
        record = FOLDER_ZIP + (f".{part}" if part else "")
        if not 0 <= size <= PART or _ustar_name(head) != record:
            raise ArchiveError("Invalid archive data record.")
        if total + size > MAX_FILE:
            raise ArchiveError("The restored content exceeds the allowed size.")
        _transfer(stream, target, size, cancel)
        if stream.read(-size % 512) != _padding(size):
            raise ArchiveError("Invalid archive data padding.")
        total += size
        part += 1


def _extract_folder_zip(zip_path, root, rows, mapped, cancel, progress=None):
    try:
        zf = zipfile.ZipFile(zip_path, "r")
    except zipfile.BadZipFile as error:
        raise ArchiveError("The folder zip is invalid.") from error
    with zf:
        members = {}
        for info in zf.infolist():
            if _zip_forbidden(info):
                raise ArchiveError("The folder zip contains an unsupported entry.")
            parts, is_dir = _safe_zip_member(info.filename)
            path = "/".join(parts)
            if is_dir and info.file_size:
                raise ArchiveError("The folder zip contains an unsafe path.")
            prior = members.get(path)
            if prior and not prior[1]:
                raise ArchiveError("The folder zip contains an unsafe path.")
            if prior and is_dir:
                continue
            members[path] = (info, is_dir)
        expected = {path: mode for path, mode, _ in rows}
        missing = set(expected) - set(members)
        extra_files = {path for path, (_, is_dir) in members.items() if not is_dir} - {
            path for path, mode, _ in rows if mode == "f"
        }
        extra_dirs = {path for path, (_, is_dir) in members.items() if is_dir} - {
            path for path, mode, _ in rows if mode == "d"
        }
        if missing or extra_files or any(
                not any(item == path or item.startswith(path + "/") for item in expected)
                for path in extra_dirs):
            raise ArchiveError("The folder zip does not match the archive manifest.")
        goal = len(rows) or 1
        done = 0
        _note(progress, 0, goal, "Unzipping folder…")
        for path, mode, size in rows:
            if cancel and cancel.is_set():
                raise ArchiveError("Operation canceled.")
            info, is_dir = members[path]
            if (mode == "d") != is_dir:
                raise ArchiveError("The folder zip does not match the archive manifest.")
            rel = mapped[path]
            if rel.is_absolute() or any(part in ("..", "") for part in rel.parts):
                raise ArchiveError("The folder zip contains an unsafe path.")
            target = root / rel
            try:
                target.relative_to(root)
            except ValueError as error:
                raise ArchiveError("The folder zip contains an unsafe path.") from error
            if mode == "d":
                target.mkdir(mode=0o700, parents=True, exist_ok=True)
            else:
                if info.file_size != size:
                    raise ArchiveError("The folder zip does not match the archive manifest.")
                target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with zf.open(info, "r") as src, target.open("xb") as dest:
                    _transfer(src, dest, size, cancel)
                    if src.read(1):
                        raise ArchiveError("The folder zip did not match its declared size.")
                    dest.flush()
                    os.fsync(dest.fileno())
            done += 1
            _note(progress, done, goal, "Unzipping folder…")


def encrypt(kind, source, destination, recipients, signer, cancel=None, progress=None,
            workdir=None, source_id=None):
    name, rows = _items(kind, source, cancel)
    if sum(row[2] for row in rows) > MAX_FILE:
        raise ArchiveError("The archive exceeds 1 TiB.")
    paths = [r[0] for r in rows if r[0]]
    portable = ((not name or _portable(name)) and all(_portable(c) for p in paths for c in p.split("/"))
                and len({_fold(p) for p in paths}) == len(paths))
    data = {"version": 1 if portable else 2, "kind": kind, "name": name,
            "signedBy": fingerprint(public_from_private(signer)) if signer else None,
            "entries": [r[:3] for r in rows]}
    if kind == "folder":
        data["pack"] = "zip"
    manifest = json.dumps(data, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    if len(manifest) > MAX_MANIFEST:
        raise ArchiveError("The folder manifest is too large.")
    destination = safe_local(destination, missing=True)
    if kind == "folder" and destination.is_relative_to(safe_local(source)):
        raise ArchiveError("Choose a destination outside the source folder.")
    zip_stream = None
    try:
        if kind == "folder":
            stage_dir = _private_stage_dir(workdir)
            zip_stream = tempfile.SpooledTemporaryFile(
                max_size=32 * 1024 * 1024, dir=stage_dir, prefix=".stillseal-zip-")
            zip_size = _write_folder_zip(rows, zip_stream, cancel, progress)
            if zip_size > MAX_FILE:
                raise ArchiveError("The archive exceeds 1 TiB.")
            feed = _zip_feed(zip_stream, zip_size, manifest, cancel, progress)
        else:
            feed = _writer(rows, manifest, cancel, progress, source_id=source_id if kind == "file" else None)
        with tempfile.TemporaryDirectory(prefix=".stillseal-", dir=destination.parent) as temporary:
            stage = Path(temporary) / "archive"
            _run("encrypt", keys=recipients, other=[signer] if signer else [], paths=(stage,),
                 feed=feed, cancel=cancel, progress=progress)
            if cancel and cancel.is_set():
                raise ArchiveError("Operation canceled.")
            publish(stage, destination)
        return destination
    finally:
        if zip_stream is not None:
            zip_stream.close()


def _manifest(stream, signer):
    head = stream.read(512)
    try:
        size = _ustar_size(head)
        record = _ustar_name(head)
    except ArchiveError as error:
        raise ArchiveError("Invalid archive manifest header.") from error
    if not 1 <= size <= MAX_MANIFEST or record != "stillseal.json":
        raise ArchiveError("Invalid archive manifest header.")
    data = stream.read(size)
    if stream.read(-size % 512) != _padding(size):
        raise ArchiveError("Invalid archive manifest padding.")
    try:
        manifest = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
    except (UnicodeError, ValueError, RecursionError) as error:
        raise ArchiveError("Invalid encrypted manifest.") from error
    if not isinstance(manifest, dict):
        raise ArchiveError("Invalid encrypted manifest.")
    keys = set(manifest)
    if keys != {"version", "kind", "name", "signedBy", "entries"} and keys != {
            "version", "kind", "name", "signedBy", "entries", "pack"}:
        raise ArchiveError("Invalid encrypted manifest.")
    kind, name, version = manifest["kind"], manifest["name"], manifest["version"]
    if type(version) is not int or version not in (1, 2) or kind not in ("text", "file", "folder"):
        raise ArchiveError("Unsupported archive payload format.")
    packed = False
    if "pack" in manifest:
        if manifest["pack"] != "zip" or kind != "folder":
            raise ArchiveError("Unsupported archive payload format.")
        packed = True
    if manifest["signedBy"] != signer:
        raise ArchiveError("The encrypted sender identity did not match the verified signature.")
    if kind == "text":
        if name != "":
            raise ArchiveError("Invalid text manifest.")
    else:
        _name(name, version=version)
    rows = manifest["entries"]
    if not isinstance(rows, list) or len(rows) > MAX_ROWS or (kind != "folder" and len(rows) != 1):
        raise ArchiveError("Invalid archive entries.")
    seen, dirs = set(), {""}
    total = 0
    for row in rows:
        if (not isinstance(row, list) or len(row) != 3 or not isinstance(row[0], str)
                or row[1] not in ("d", "f") or type(row[2]) is not int or row[2] < 0
                or (row[1] == "d" and row[2])):
            raise ArchiveError("Invalid archive entry.")
        path, mode, size = row
        total += size
        if kind == "folder":
            pieces = path.split("/")
            if len(pieces) > 100:
                raise ArchiveError("Too many nested folders.")
            for word in pieces:
                _name(word, version=version)
            key = _fold(path) if version == 1 else path
            if key in seen or path.rpartition("/")[0] not in dirs:
                raise ArchiveError("Archive paths conflict or lack a parent folder.")
            seen.add(key)
            if mode == "d":
                dirs.add(path)
        elif path or mode != "f":
            raise ArchiveError("Invalid standalone item manifest.")
    if total > MAX_FILE or (kind == "text" and total > MAX_MANIFEST):
        raise ArchiveError("The restored content exceeds the allowed size.")
    return kind, name, rows, packed


def _output_names(root, rows):
    limit = (lambda name: len(name.encode("utf-16-le")) // 2) if os.name == "nt" else (lambda name: len(name.encode("utf-8")))
    mapped = {}
    occupied = {}
    reserved = {}
    groups = [("", root)] + [(p.rpartition("/")[0], p.rpartition("/")[2]) for p, _, _ in rows if p]
    for original, name in groups[1:]:
        reserved.setdefault(original, set()).add(_fold(name))
    renamed = 0

    def choose(name, index, used, blocked):
        nonlocal renamed
        fold = _fold(name)
        invalid = os.name == "nt" and (
            name.endswith((" ", ".")) or RESERVED.match(name) or any(c in name for c in '\\:<>"|?*')
        )
        if invalid or limit(name) > 255 or (os.name == "nt" and fold in used):
            extension = re.search(r"\.[A-Za-z0-9]{1,12}$", name)
            extension = extension.group() if extension else ""
            candidate = f"restored-{index}{extension}"
            suffix = 1
            while _fold(candidate) in used or _fold(candidate) in blocked:
                candidate = f"restored-{index}-{suffix}{extension}"
                suffix += 1
            name = candidate
            renamed += 1
        used.add(_fold(name))
        return name

    root = choose(root, 0, set(), set()) if root else ""
    for index, (path, _, _) in enumerate(rows, 1):
        if path:
            parent, _, name = path.rpartition("/")
            mapped[path] = Path(mapped.get(parent, "")) / choose(
                name, index, occupied.setdefault(parent, set()), reserved[parent]
            )
    return root, mapped, renamed


@contextmanager
def _stage(workdir):
    with tempfile.TemporaryDirectory(prefix=".stillseal-", dir=workdir) as temporary:
        yield Path(temporary)


def decrypt(source, output, private, trusted, workdir, cancel=None, progress=None):
    if not private:
        raise ArchiveError("Generate or import a private identity first.")
    with _stage(workdir) as work:
        pinned = work / "ciphertext"
        with pinned.open("xb") as copy:
            if isinstance(source, bytes):
                copy.write(source)
            else:
                with read_file(source) as incoming:
                    size = os.fstat(incoming.fileno()).st_size
                    if size > MAX_FILE + 512 * 1024 ** 2:
                        raise ArchiveError("The archive is too large.")
                    _transfer(incoming, copy, size, cancel)
                    if incoming.read(1):
                        raise ArchiveError("The selected archive changed during reading.")
        payload = work / "payload"
        reply = _run("decrypt", keys=private, other=trusted, paths=[pinned, payload], cancel=cancel, progress=progress)
        index = int(reply[-1].split("\t", 1)[1])
        signer = fingerprint(trusted[index]) if index >= 0 else None
        with payload.open("rb") as stream:
            kind, name, rows, packed = _manifest(stream, signer)
            packed = _detect_packed(stream, kind, packed)
            if kind == "text":
                text_file = io.BytesIO()
                _restore_records(stream, rows, lambda _: text_file, lambda _: None, cancel, close=False)
                try:
                    return {"text": text_file.getvalue().decode("utf-8"), "signerFingerprint": signer}
                except UnicodeDecodeError as error:
                    raise ArchiveError("The text result is not valid UTF-8.") from error
            if output is None:
                raise ArchiveError("Choose a destination folder for this archive.")
            output = safe_local(output)
            name, mapped, renamed = _output_names(name, rows)
            with _stage(output) as staging:
                root = staging / "result"
                if kind == "folder":
                    root.mkdir(mode=0o700)
                if packed:
                    zip_path = work / "folder.zip"
                    with zip_path.open("xb") as zip_out:
                        _restore_zip_payload(stream, zip_out, cancel)
                        zip_out.flush()
                        os.fsync(zip_out.fileno())
                    try:
                        _extract_folder_zip(zip_path, root, rows, mapped, cancel, progress)
                    finally:
                        zip_path.unlink(missing_ok=True)
                else:
                    def resolve(path):
                        return root / mapped[path] if path else root
                    def file(path):
                        return resolve(path).open("xb")
                    _restore_records(stream, rows, file, lambda p: resolve(p).mkdir(mode=0o700), cancel)
                if cancel and cancel.is_set():
                    raise ArchiveError("Operation canceled.")
                publish(root, output / name)
            return {"name": name, "path": str(output / name), "renamed": renamed, "signerFingerprint": signer}


def file_payload_digest(source, private, trusted, workdir, cancel=None, progress=None):
    """SHA-256 of the original file bytes inside a verified single-file archive."""
    if not private:
        raise ArchiveError("Generate or import a private identity first.")
    hasher = hashlib.sha256()
    with _stage(workdir) as work:
        pinned = work / "ciphertext"
        with pinned.open("xb") as copy:
            with read_file(source) as incoming:
                size = os.fstat(incoming.fileno()).st_size
                if size > MAX_FILE + 512 * 1024 ** 2:
                    raise ArchiveError("The archive is too large.")
                _transfer(incoming, copy, size, cancel)
                if incoming.read(1):
                    raise ArchiveError("The selected archive changed during reading.")
            copy.flush()
            os.fsync(copy.fileno())
        payload = work / "payload"
        reply = _run("decrypt", keys=private, other=trusted, paths=[pinned, payload], cancel=cancel, progress=progress)
        index = int(reply[-1].split("\t", 1)[1])
        signer = fingerprint(trusted[index]) if index >= 0 else None
        with payload.open("rb") as stream:
            kind, _name, rows, packed = _manifest(stream, signer)
            if packed or kind != "file":
                raise ArchiveError("Shred verification applies to a single file archive.")
            _restore_records(stream, rows, lambda _: _HashWriter(hasher), lambda _: None, cancel, close=False)
        if payload.exists():
            try:
                size = payload.stat().st_size
                with payload.open("r+b") as wipe:
                    remaining = size
                    while remaining:
                        block = b"\0" * min(remaining, CHUNK)
                        wipe.write(block)
                        remaining -= len(block)
                    wipe.flush()
                    os.fsync(wipe.fileno())
            except OSError:
                pass
            payload.unlink(missing_ok=True)
    return hasher.digest()


def verify(source, private, trusted, workdir, cancel=None, progress=None):
    """Prove a published archive decrypts without restoring files to a destination."""
    if not private:
        raise ArchiveError("Generate or import a private identity first.")
    source = safe_local(source)
    try:
        reply = _run("verify", keys=private, other=trusted, paths=(source,), cancel=cancel, progress=progress)
        index = int(reply[-1].split("\t", 1)[1])
        return fingerprint(trusted[index]) if index >= 0 else None
    except ArchiveError as error:
        if str(error) != "Invalid encryption engine request.":
            raise
    return _verify_via_decrypt(source, private, trusted, workdir, cancel, progress)


def _verify_via_decrypt(source, private, trusted, workdir, cancel, progress):
    with _stage(workdir) as work:
        pinned = work / "ciphertext"
        with pinned.open("xb") as copy:
            with read_file(source) as incoming:
                size = os.fstat(incoming.fileno()).st_size
                if size > MAX_FILE + 512 * 1024 ** 2:
                    raise ArchiveError("The archive is too large.")
                _transfer(incoming, copy, size, cancel)
                if incoming.read(1):
                    raise ArchiveError("The selected archive changed during reading.")
            copy.flush()
            os.fsync(copy.fileno())
        payload = work / "payload"
        reply = _run("decrypt", keys=private, other=trusted, paths=[pinned, payload], cancel=cancel, progress=progress)
        index = int(reply[-1].split("\t", 1)[1])
        signer = fingerprint(trusted[index]) if index >= 0 else None
        with payload.open("rb") as stream:
            _kind, _name, rows, packed = _manifest(stream, signer)
            packed = _detect_packed(stream, _kind, packed)
            if packed:
                _restore_zip_payload(stream, _Discard(), cancel)
            else:
                _restore_records(stream, rows, lambda _: _Discard(), lambda _: None, cancel, close=False)
        if payload.exists():
            try:
                size = payload.stat().st_size
                with payload.open("r+b") as wipe:
                    remaining = size
                    while remaining:
                        block = b"\0" * min(remaining, CHUNK)
                        wipe.write(block)
                        remaining -= len(block)
                    wipe.flush()
                    os.fsync(wipe.fileno())
            except OSError:
                pass
            payload.unlink(missing_ok=True)
        return signer


def _restore_records(stream, rows, file, directory, cancel, close=True):
    for index, (path, mode, size) in enumerate(rows):
        if cancel and cancel.is_set():
            raise ArchiveError("Operation canceled.")
        if mode == "d":
            directory(path)
            continue
        target = file(path)
        try:
            for part, length in enumerate(_parts(size)):
                record = f"items/{index}" + (f".{part}" if part else "")
                if stream.read(512) != _header(record, length):
                    raise ArchiveError("Invalid archive data record.")
                _transfer(stream, target, length, cancel)
                if stream.read(-length % 512) != _padding(length):
                    raise ArchiveError("Invalid archive data padding.")
            if close:
                target.flush()
                os.fsync(target.fileno())
        finally:
            if close:
                target.close()
    if stream.read(1024) != b"\0" * 1024 or stream.read(1):
        raise ArchiveError("Invalid archive termination.")


def armor(data):
    value = b64encode(data).decode("ascii")
    return "\n".join([START, *(value[i:i + 76] for i in range(0, len(value), 76)), END])


def unarmor(text):
    if not isinstance(text, str) or len(text) > 12 * 1024 ** 2:
        raise ArchiveError("Paste a Stillseal message up to 12 MiB or use a file.")
    lines = text.strip().splitlines()
    if len(lines) < 3 or lines[0] != START or lines[-1] != END:
        raise ArchiveError("Paste the complete encrypted message, including the BEGIN and END lines.")
    try:
        return b64decode("".join(lines[1:-1]), validate=True)
    except ValueError as error:
        raise ArchiveError("The encrypted message contains invalid Base64.") from error
