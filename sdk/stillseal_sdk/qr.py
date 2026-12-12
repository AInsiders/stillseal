# Copyright (c) 2026 A.Insiders Network. All rights reserved.
"""Public-key QR parts. Protocol strings match the StillSeal app.

Version 2 splits each public key into as many alphanumeric parts as that key
needs, keeping every symbol at or under QR version 13 (error correction Q)
unless the key is large enough to need a slightly denser code. Version 1
parts (``Stillseal-Public/1/...``) still read. Keep this file in lockstep
with ``stillseal/service.py``.
"""

from __future__ import annotations

from base64 import b32decode, b32encode, b64decode
import re

from .errors import SdkError
from .runtime import bind

PREFIX = "STILLSEAL-PUBLIC/2"
TARGET_VERSION = 13
MAX_VERSION = 20
MAX_PARTS = 99
_Q_ALPHA = {13: 352, 14: 376, 15: 426, 16: 470, 17: 531, 18: 574, 19: 644, 20: 702}
_ALPHA = set("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:")
_V1 = re.compile(
    r"Stillseal-Public/1/([A-F0-9]{64})/([1-9][0-9]?)/([1-9][0-9]?)/([A-Za-z0-9_-]{1,850})\Z"
)
_V2 = re.compile(
    r"STILLSEAL-PUBLIC/2/([A-F0-9]{64})/([0-9]{1,2})/([0-9]{1,2})/([A-Z2-7]+)\Z"
)


def _header_len(width):
    return len(PREFIX) + 1 + 64 + 1 + width + 1 + width + 1


def _plan(encoded_len):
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


def _b32(key: bytes) -> str:
    return b32encode(key).decode("ascii").rstrip("=")


def qr_parts(public_key: bytes) -> list[str]:
    """Split a public key into StillSeal QR payload strings."""
    archive = bind()
    if not isinstance(public_key, (bytes, bytearray)) or not public_key or len(public_key) > 16384:
        raise SdkError("Provide a StillSeal public key.")
    raw = bytes(public_key)
    encoded = _b32(raw)
    payload = _plan(len(encoded))
    if payload is None:
        raise SdkError("This public key is too large to share as a QR code.")
    chunks = [encoded[i:i + payload] for i in range(0, len(encoded), payload)]
    digest = archive.fingerprint(raw)
    count = len(chunks)
    width = len(str(count))
    parts = [f"{PREFIX}/{digest}/{index:0{width}d}/{count:0{width}d}/{chunk}"
             for index, chunk in enumerate(chunks, 1)]
    if any(len(part) > 1200 or any(char not in _ALPHA for char in part) for part in parts):
        raise SdkError("This public key is too large to share as a QR code.")
    return parts


def qr_read(parts: list[str]) -> bytes:
    """Rebuild a public key from StillSeal QR payload strings."""
    archive = bind()
    if not isinstance(parts, list) or not 1 <= len(parts) <= MAX_PARTS * 2:
        raise SdkError("Scan every part of the public key.")
    version = ident = count = None
    collected = {}
    for text in parts:
        if not isinstance(text, str) or len(text) > 1200:
            raise SdkError("Invalid public key QR code.")
        if text.startswith(PREFIX + "/"):
            found, match = 2, _V2.fullmatch(text)
        elif text.startswith("Stillseal-Public/1/"):
            found, match = 1, _V1.fullmatch(text)
        else:
            raise SdkError("Invalid public key QR code.")
        if version is None:
            version = found
        if found != version or not match:
            raise SdkError("Invalid public key QR code.")
        digest, index_text, count_text, payload = match.groups()
        index, part_count = int(index_text), int(count_text)
        limit = 20 if version == 1 else MAX_PARTS
        if (not 1 <= part_count <= limit or not 1 <= index <= part_count
                or ident not in (None, digest) or count not in (None, part_count)):
            raise SdkError("The QR parts do not belong to the same key.")
        previous = collected.get(index)
        if previous is not None and previous != payload:
            raise SdkError("The QR parts do not belong to the same key.")
        ident, count = digest, part_count
        collected[index] = payload
    if count is None or len(collected) != count:
        raise SdkError("Scan every part of the public key.")
    encoded = "".join(collected[i] for i in range(1, count + 1))
    try:
        if version == 1:
            key = b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
        else:
            key = b32decode(encoded + "=" * ((-len(encoded)) % 8), casefold=False)
    except ValueError:
        raise SdkError("Invalid public key QR code.") from None
    if not key or archive.fingerprint(key) != ident:
        raise SdkError("The reconstructed public key fingerprint did not match.")
    return key
