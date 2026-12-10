"""Local operation dispatch shared by the desktop bridge and tests."""

from base64 import b64decode, b64encode, urlsafe_b64encode
import io
from pathlib import Path
import re
import tempfile

import qrcode
from qrcode.image.svg import SvgPathImage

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


def qr_parts(key):
    encoded = urlsafe_b64encode(key).decode("ascii").rstrip("=")
    fragments = [encoded[i:i + 850] for i in range(0, len(encoded), 850)]
    return [f"Stillseal-Public/1/{archive.fingerprint(key)}/{i}/{len(fragments)}/{part}"
            for i, part in enumerate(fragments, 1)]


def qr_read(parts):
    if not isinstance(parts, list) or not 1 <= len(parts) <= 20:
        raise VaultError("Scan every part of the public key.")
    ident = None
    collected = {}
    for text in parts:
        match = re.fullmatch(r"Stillseal-Public/1/([A-F0-9]{64})/([1-9][0-9]?)/([1-9][0-9]?)/([A-Za-z0-9_-]{1,850})",
                             text) if isinstance(text, str) and len(text) <= 1200 else None
        if not match:
            raise VaultError("Invalid public key QR code.")
        digest, index, count, payload = match.groups()
        index = int(index)
        if int(count) != len(parts) or not 1 <= index <= len(parts) or index in collected or ident not in (None, digest):
            raise VaultError("The QR parts do not belong to the same key.")
        ident = digest
        collected[index] = payload
    encoded = "".join(collected[i] for i in range(1, len(parts) + 1))
    key = b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
    if archive.fingerprint(key) != ident:
        raise VaultError("The reconstructed public key fingerprint did not match.")
    return key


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
                for part in qr_parts(v.public(ident)):
                    image = qrcode.make(part, image_factory=SvgPathImage, border=4)
                    stream = io.BytesIO()
                    image.save(stream)
                    images.append("data:image/svg+xml;base64," + b64encode(stream.getvalue()).decode("ascii"))
                return {"images": images}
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
