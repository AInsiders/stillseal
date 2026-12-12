"""Local operation dispatch shared by the desktop bridge and tests."""

from base64 import b32decode, b32encode, b64decode, b64encode
from pathlib import Path
import re
import tempfile
import zlib

import qrcode

from . import archive, shred
from .vault import Vault, VaultError


def _skip_shred(result, reason):
    result["shredSkipped"] = reason
    return result


def _emit(progress, done, total, message=None):
    if progress is None:
        return
    try:
        progress(done, total, message)
    except TypeError:
        progress(done, total)


def read_key(path):
    with archive.read_file(path) as source:
        result = source.read(16385)
    if not result or len(result) > 16384:
        raise VaultError("Choose a Stillseal key file.")
    return result


def public_text(value):
    """Plain text a person pasted. The vault still checks that it is a public key."""
    if not isinstance(value, str) or len(value) > 20000:
        raise VaultError("Paste a StillSeal public key.")
    text = value.strip()
    if text.startswith("\ufeff"):
        text = text[1:].strip()
    try:
        raw = text.encode("ascii")
    except UnicodeEncodeError as error:
        raise VaultError("Paste a StillSeal public key.") from error
    if not raw or len(raw) > 16384:
        raise VaultError("Paste a StillSeal public key.")
    return raw


# Public keys are hybrid X25519+ML-KEM-1024 and Ed25519+ML-DSA-87 text, so a
# single symbol cannot hold one. Version 2 splits the key into as many parts as
# that key needs, and each symbol stays inside a screen-scannable QR version.
# Version 13 at error correction Q is the preferred ceiling (about 69 modules).
# Larger keys, up to the 16 KiB vault limit, step up only as far as version 20.
# Keep this protocol in lockstep with stillseal_sdk/qr.py. Version 1 parts still read.
PREFIX = "STILLSEAL-PUBLIC/2"
TARGET_VERSION = 13
MAX_VERSION = 20
MAX_PARTS = 99
_Q_ALPHA = {13: 352, 14: 376, 15: 426, 16: 470, 17: 531, 18: 574, 19: 644, 20: 702}
_ALPHA = set("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:")
_V1 = re.compile(r"Stillseal-Public/1/([A-F0-9]{64})/([1-9][0-9]?)/([1-9][0-9]?)/([A-Za-z0-9_-]{1,850})\Z")
_V2 = re.compile(r"STILLSEAL-PUBLIC/2/([A-F0-9]{64})/([0-9]{1,2})/([0-9]{1,2})/([A-Z2-7]+)\Z")


def _header_len(width):
    return len(PREFIX) + 1 + 64 + 1 + width + 1 + width + 1


def _plan(encoded_len):
    """Largest payload that keeps a full part inside the preferred QR version."""
    for version in range(TARGET_VERSION, MAX_VERSION + 1):
        cap = _Q_ALPHA[version]
        for width in (1, 2):
            header = _header_len(width)
            payload = cap - header
            if payload < 1:
                continue
            count = (encoded_len + payload - 1) // payload
            if 1 <= count <= MAX_PARTS and len(str(count)) == width and header + payload <= 1200:
                return payload
    return None


def _b32(key):
    return b32encode(key).decode("ascii").rstrip("=")


def qr_parts(key):
    if not isinstance(key, (bytes, bytearray)) or not key or len(key) > 16384:
        raise VaultError("Provide a StillSeal public key.")
    raw = bytes(key)
    encoded = _b32(raw)
    payload = _plan(len(encoded))
    if payload is None:
        raise VaultError("This public key is too large to share as a QR code.")
    chunks = [encoded[i:i + payload] for i in range(0, len(encoded), payload)]
    digest = archive.fingerprint(raw)
    count = len(chunks)
    width = len(str(count))
    parts = [f"{PREFIX}/{digest}/{index:0{width}d}/{count:0{width}d}/{chunk}"
             for index, chunk in enumerate(chunks, 1)]
    if any(len(part) > 1200 or any(char not in _ALPHA for char in part) for part in parts):
        raise VaultError("This public key is too large to share as a QR code.")
    return parts


def qr_read(parts):
    if not isinstance(parts, list) or not 1 <= len(parts) <= MAX_PARTS * 2:
        raise VaultError("Scan every part of the public key.")
    version = ident = count = None
    collected = {}
    for text in parts:
        if not isinstance(text, str) or len(text) > 1200:
            raise VaultError("Invalid public key QR code.")
        if text.startswith(PREFIX + "/"):
            found, match = 2, _V2.fullmatch(text)
        elif text.startswith("Stillseal-Public/1/"):
            found, match = 1, _V1.fullmatch(text)
        else:
            raise VaultError("Invalid public key QR code.")
        if version is None:
            version = found
        if found != version or not match:
            raise VaultError("Invalid public key QR code.")
        digest, index_text, count_text, payload = match.groups()
        index, part_count = int(index_text), int(count_text)
        limit = 20 if version == 1 else MAX_PARTS
        if (not 1 <= part_count <= limit or not 1 <= index <= part_count
                or ident not in (None, digest) or count not in (None, part_count)):
            raise VaultError("The QR parts do not belong to the same key.")
        previous = collected.get(index)
        if previous is not None and previous != payload:
            raise VaultError("The QR parts do not belong to the same key.")
        ident, count = digest, part_count
        collected[index] = payload
    if count is None or len(collected) != count:
        raise VaultError("Scan every part of the public key.")
    encoded = "".join(collected[i] for i in range(1, count + 1))
    try:
        if version == 1:
            key = b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
        else:
            key = b32decode(encoded + "=" * ((-len(encoded)) % 8), casefold=False)
    except ValueError:
        raise VaultError("Invalid public key QR code.") from None
    if not key or archive.fingerprint(key) != ident:
        raise VaultError("The reconstructed public key fingerprint did not match.")
    return key


def _chunk(tag, data):
    return len(data).to_bytes(4, "big") + tag + data + (zlib.crc32(tag + data) & 0xFFFFFFFF).to_bytes(4, "big")


def _png(matrix, scale=6):
    """Crisp black-on-white PNG. One module is `scale` pixels, with no transparency."""
    width = len(matrix) * scale
    black, white = b"\x00" * scale, b"\xff" * scale
    rows = []
    for row in matrix:
        line = bytearray(b"\x00")
        for cell in row:
            line += black if cell else white
        rows.extend([bytes(line)] * scale)
    ihdr = width.to_bytes(4, "big") + width.to_bytes(4, "big") + bytes((8, 0, 0, 0, 0))
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + _chunk(b"IEND", b""))


def _qr_image(text):
    code = qrcode.QRCode(error_correction=qrcode.ERROR_CORRECT_Q, border=4)
    code.add_data(text)
    code.make(fit=True)
    return _png(code.get_matrix()), code.version


def _dwell(version):
    """How long each code stays on screen, in milliseconds.

    Long enough for one camera frame to be read, short enough that a full
    public key finishes in one quick pass.
    """
    if version <= 9:
        return 220
    if version <= 13:
        return 280
    if version <= 16:
        return 360
    return 480


class Service:
    def __init__(self, directory):
        self.vault = Vault(directory)
        archive.cleanup_abandoned(self.vault.directory)

    def run(self, op, data, paths=None, cancel=None, progress=None):
        paths = paths or {}
        v = self.vault
        ident = data.get("id")
        match op:
            case "state":
                return v.status()
            case "createVault":
                v.create(data.get("password"))
            case "unlockVault":
                v.unlock(data.get("password"))
            case "generateKey":
                return v.add("identities", data.get("name"))
            case "importPrivate":
                return v.add("identities", data.get("name"), read_key(paths["source"]))
            case "importPublic":
                return v.add("contacts", data.get("name"), read_key(paths["source"]))
            case "importPublicQR":
                return v.add("contacts", data.get("name"), qr_read(data.get("parts")))
            case "importPublicText":
                try:
                    return v.add("contacts", data.get("name"), public_text(data.get("text")))
                except archive.ArchiveError as error:
                    raise VaultError("Paste a StillSeal public key.") from error
            case "publicText":
                return {"text": v.public(ident).decode("ascii")}
            case "rotateKey":
                return v.rotate(ident)
            case "revokeKey":
                v.revoke(ident)
            case "deleteIdentity":
                v.remove_identity(ident)
            case "renameContact":
                v.contact(ident, data.get("name", ""))
            case "removeContact":
                v.contact(ident)
            case "exportPublic":
                archive.put_new(paths["out"], v.public(ident))
                return {"path": str(paths["out"])}
            case "showQR":
                images = []
                version = 1
                for part in qr_parts(v.public(ident)):
                    image, part_version = _qr_image(part)
                    version = max(version, part_version)
                    images.append("data:image/png;base64," + b64encode(image).decode("ascii"))
                return {"images": images, "interval": _dwell(version), "parts": len(images)}
            case "exportBackup" | "exportIdentityBackup":
                v.backup(paths["out"], data.get("password"), ident if op == "exportIdentityBackup" else None)
                return {"path": str(paths["out"])}
            case "importBackup" | "importIdentityBackup":
                return v.restore(paths["source"], data.get("password"), merge=op == "importIdentityBackup")
            case "setAccent":
                v.set_accent(data.get("accent"))
            case "wipeVault":
                v.wipe(data.get("confirm"), data.get("revision"))
            case "saveText":
                v.touch()
                if not v.status()["unlocked"]:
                    raise VaultError("Unlock your vault first.")
                value = data.get("text")
                if not isinstance(value, str) or len(value) > 12 * 1024 ** 2:
                    raise VaultError("The text is too large.")
                archive.put_new(paths["out"], value.encode("utf-8"))
                return {"path": str(paths["out"])}
            case "encrypt":
                return self._encrypt(data, paths, cancel, progress)
            case "decrypt":
                return self._decrypt(data, paths, cancel, progress)
            case _:
                raise VaultError("This operation is unavailable on this build.")
        return True

    def _encrypt(self, data, paths, cancel, progress):
        ids = data.get("recipientIds")
        if not isinstance(ids, list) or not 1 <= len(ids) <= 128 or not all(isinstance(i, str) for i in ids):
            raise VaultError("Choose one or more recipients.")
        keys = [self.vault.public(i, active=True) for i in dict.fromkeys(ids)]
        signer = self.vault.signing(data["signerId"]) if data.get("signerId") else None
        kind = data.get("mode")
        if kind == "folder":
            raise VaultError("Folder encryption is not available. Encrypt a file or text.")
        if kind not in ("text", "file"):
            raise VaultError("Choose text or a file.")
        want_shred = data.get("shredOriginal") is True and kind == "file" and shred.supported_platform()
        identity = None
        capture_reason = None
        if want_shred:
            try:
                identity = shred.capture(paths["source"])
            except shred.ShredSkip as error:
                capture_reason = str(error)
            except (OSError, archive.ArchiveError) as error:
                capture_reason = (
                    str(error) if isinstance(error, archive.ArchiveError)
                    else "StillSeal could not bind to the original file. It was not overwritten."
                )
        if kind != "text":
            dest = archive.encrypt(
                kind, paths["source"], paths["out"], keys, signer, cancel, progress,
                workdir=self.vault.directory, source_id=identity if want_shred else None,
            )
            result = {"path": str(dest), "name": dest.name, "shredded": False}
            if want_shred:
                return self._maybe_shred(result, paths["source"], dest, identity, ids, cancel, progress, capture_reason)
            return result
        with tempfile.TemporaryDirectory(prefix=".stillseal-", dir=self.vault.directory) as scratch:
            dest = Path(scratch) / "text.mla"
            archive.encrypt(kind, data.get("text", ""), dest, keys, signer, cancel, progress,
                            workdir=self.vault.directory)
            return {"text": archive.armor(dest.read_bytes()), "name": "sealed.txt"}

    def _verifiable_keys(self, recipient_ids):
        owned = {row["id"] for row in self.vault.status()["identities"]}
        for ident in recipient_ids:
            if ident in owned:
                return self.vault.keys(ident)
        return None, None

    def _maybe_shred(self, result, source, dest, identity, recipient_ids, cancel, progress, capture_reason=None):
        if capture_reason:
            return _skip_shred(result, capture_reason)
        if identity is None or not identity.digest:
            return _skip_shred(result, "StillSeal could not bind to the original file. It was not overwritten.")
        try:
            archive.sync_published(dest)
        except OSError:
            return _skip_shred(result, "StillSeal could not flush the encrypted archive. The original file was kept.")
        private, trusted = self._verifiable_keys(recipient_ids)
        if not private:
            return _skip_shred(
                result,
                "No selected recipient can be verified from this unlocked vault. The original file was kept.",
            )
        _emit(progress, 0, 1, "Verifying encrypted archive…")
        try:
            payload_digest = archive.file_payload_digest(
                dest, private, trusted, self.vault.directory, cancel,
                lambda done, total: _emit(progress, done, total, "Verifying encrypted archive…"))
        except archive.ArchiveError as error:
            if str(error) == "Operation canceled.":
                raise
            return _skip_shred(
                result,
                "The encrypted archive could not be verified with a local recipient key. The original file was kept.",
            )
        if payload_digest != identity.digest:
            return _skip_shred(
                result,
                "The encrypted archive does not match the original file. The original file was kept.",
            )
        reason = shred.classify_storage(source)
        if reason:
            return _skip_shred(result, reason)
        try:
            current = shred.capture(source)
        except (OSError, archive.ArchiveError):
            return _skip_shred(result, "The original file changed or was replaced. It was not overwritten.")
        if not shred.same_file(identity, current):
            return _skip_shred(result, "The original file changed or was replaced. It was not overwritten.")

        def report(done, total):
            _emit(progress, done, total, f"Shredding original… pass {done} of {total}")

        try:
            shred.overwrite(source, identity, cancel, report)
        except shred.ShredInterrupted as error:
            result["shredWarning"] = str(error)
            return result
        except shred.ShredSkip as error:
            return _skip_shred(result, str(error))
        except archive.ArchiveError as error:
            if str(error) == "Operation canceled.":
                return _skip_shred(result, "Shredding was canceled. The original file was kept.")
            result["shredWarning"] = shred.PARTIAL
            return result
        result["shredded"] = True
        return result

    def _decrypt(self, data, paths, cancel, progress):
        private, trusted = self.vault.keys(data.get("privateKeyId"))
        source = archive.unarmor(data.get("text")) if data.get("mode") == "text" else paths["source"]
        result = archive.decrypt(source, paths.get("out"), private, trusted, self.vault.directory, cancel, progress)
        ident = result.get("signerFingerprint")
        if ident:
            state = self.vault.status()
            matched = next((r["name"] for group in ("contacts", "identities") for r in state[group]
                            if r["id"] == ident), ident)
            result["signature"] = matched
        return result
