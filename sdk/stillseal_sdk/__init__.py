# Copyright (c) 2026 A.Insiders Network. All rights reserved.
"""StillSeal SDK: encrypt and decrypt StillSeal archives from Python.

Uses the same stillseal-engine binary and payload format as the StillSeal app.
It does not open a vault, show UI, or store identities.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Sequence

from .errors import SdkError
from .qr import qr_parts, qr_read
from .runtime import bind, call

__version__ = "0.2.6"

Progress = Callable[..., None]


@dataclass(frozen=True)
class Identity:
    public: bytes
    private: bytes = field(repr=False)
    fingerprint: str


def generate_identity() -> Identity:
    """Create a new StillSeal identity (MLA public + private key)."""
    public, private = call(lambda archive: archive.make_keys())
    return Identity(public=public, private=private, fingerprint=fingerprint(public))


def fingerprint(key: bytes) -> str:
    """SHA-256 of the canonical public key, uppercase hex."""
    return call(lambda archive, value: archive.fingerprint(value), bytes(key))


def public_from_private(private: bytes) -> bytes:
    return call(lambda archive, value: archive.public_from_private(value), bytes(private))


def validate_public(public: bytes) -> bytes:
    return call(lambda archive, value: archive.validate_public(value), bytes(public))


def encrypt_text(
    text: str,
    recipients: Sequence[bytes],
    *,
    signer: bytes | None = None,
    destination: str | Path | None = None,
    progress: Progress | None = None,
    workdir: str | Path | None = None,
) -> str:
    """Encrypt UTF-8 text. Returns armored text, and optionally writes it to destination."""
    if not isinstance(text, str):
        raise SdkError("Provide text to encrypt.")
    archive = bind()
    import tempfile

    with tempfile.TemporaryDirectory(prefix=".stillseal-sdk-") as scratch:
        sealed = Path(scratch) / "text.mla"
        call(
            lambda _archive: _archive.encrypt(
                "text", text, sealed, list(recipients), signer, progress=progress, workdir=workdir,
            )
        )
        armored = archive.armor(sealed.read_bytes())
    if destination is not None:
        call(lambda _archive: _archive.put_new(Path(destination), armored.encode("ascii")))
    return armored


def encrypt_file(
    source: str | Path,
    destination: str | Path,
    recipients: Sequence[bytes],
    *,
    signer: bytes | None = None,
    progress: Progress | None = None,
    workdir: str | Path | None = None,
) -> Path:
    return call(
        lambda archive: archive.encrypt(
            "file", source, Path(destination), list(recipients), signer,
            progress=progress, workdir=workdir,
        )
    )


def encrypt_folder(
    source: str | Path,
    destination: str | Path,
    recipients: Sequence[bytes],
    *,
    signer: bytes | None = None,
    progress: Progress | None = None,
    workdir: str | Path | None = None,
) -> Path:
    """Zip the folder, then encrypt. Destination must be outside the source folder."""
    return call(
        lambda archive: archive.encrypt(
            "folder", source, Path(destination), list(recipients), signer,
            progress=progress, workdir=workdir,
        )
    )


def decrypt(
    source: str | Path | bytes,
    destination: str | Path | None,
    private: Sequence[bytes] | bytes,
    trusted: Sequence[bytes],
    *,
    progress: Progress | None = None,
    workdir: str | Path | None = None,
) -> dict:
    """Decrypt an archive or armored text bytes. Folder and file archives need destination."""
    keys = [private] if isinstance(private, (bytes, bytearray)) else list(private)
    return call(
        lambda archive: archive.decrypt(
            source, None if destination is None else Path(destination),
            keys, list(trusted), workdir, progress=progress,
        )
    )


def verify(
    source: str | Path,
    private: Sequence[bytes] | bytes,
    trusted: Sequence[bytes],
    *,
    progress: Progress | None = None,
    workdir: str | Path | None = None,
) -> str | None:
    """Prove an archive decrypts. Returns the signer fingerprint, or None if unsigned."""
    keys = [private] if isinstance(private, (bytes, bytearray)) else list(private)
    return call(
        lambda archive: archive.verify(
            source, keys, list(trusted), workdir, progress=progress,
        )
    )


def armor(data: bytes) -> str:
    return call(lambda archive, value: archive.armor(value), data)


def unarmor(text: str) -> bytes:
    return call(lambda archive, value: archive.unarmor(value), text)


def load_public(path: str | Path) -> bytes:
    archive = bind()
    with archive.read_file(path) as source:
        data = source.read(16385)
    if not data or len(data) > 16384:
        raise SdkError("Choose a StillSeal public key file.")
    return validate_public(data)


def load_private(path: str | Path) -> bytes:
    archive = bind()
    with archive.read_file(path) as source:
        data = source.read(16385)
    if not data or len(data) > 16384:
        raise SdkError("Choose a StillSeal private key file.")
    public_from_private(data)
    return data


def save_key(path: str | Path, data: bytes) -> Path:
    target = Path(path)
    call(lambda archive: archive.put_new(target, data))
    return target


__all__ = [
    "Identity",
    "SdkError",
    "armor",
    "decrypt",
    "encrypt_file",
    "encrypt_folder",
    "encrypt_text",
    "fingerprint",
    "generate_identity",
    "load_private",
    "load_public",
    "public_from_private",
    "qr_parts",
    "qr_read",
    "save_key",
    "unarmor",
    "validate_public",
    "verify",
    "__version__",
]
