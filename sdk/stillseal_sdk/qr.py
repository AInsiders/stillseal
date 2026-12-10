# Copyright (c) 2026 A.Insiders Network. All rights reserved.
"""Stillseal-Public QR parts. Protocol strings match the StillSeal app."""

from __future__ import annotations

from base64 import b64decode, urlsafe_b64encode
import re

from .errors import SdkError
from .runtime import bind, call

_PART = re.compile(
    r"Stillseal-Public/1/([A-F0-9]{64})/([1-9][0-9]?)/([1-9][0-9]?)/([A-Za-z0-9_-]{1,850})"
)


def qr_parts(public_key: bytes) -> list[str]:
    """Split a public key into Stillseal-Public QR payload strings."""
    archive = bind()
    if not isinstance(public_key, (bytes, bytearray)) or not public_key:
        raise SdkError("Provide a StillSeal public key.")
    encoded = urlsafe_b64encode(bytes(public_key)).decode("ascii").rstrip("=")
    fragments = [encoded[i:i + 850] for i in range(0, len(encoded), 850)]
    digest = archive.fingerprint(bytes(public_key))
    return [f"Stillseal-Public/1/{digest}/{i}/{len(fragments)}/{part}"
            for i, part in enumerate(fragments, 1)]


def qr_read(parts: list[str]) -> bytes:
    """Rebuild a public key from Stillseal-Public QR payload strings."""
    if not isinstance(parts, list) or not 1 <= len(parts) <= 20:
        raise SdkError("Scan every part of the public key.")
    ident = None
    collected = {}
    for text in parts:
        match = _PART.fullmatch(text) if isinstance(text, str) and len(text) <= 1200 else None
        if not match:
            raise SdkError("Invalid public key QR code.")
        digest, index, count, payload = match.groups()
        index = int(index)
        if int(count) != len(parts) or not 1 <= index <= len(parts) or index in collected or ident not in (None, digest):
            raise SdkError("The QR parts do not belong to the same key.")
        ident = digest
        collected[index] = payload
    encoded = "".join(collected[i] for i in range(1, len(parts) + 1))
    key = b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
    digest = call(lambda archive, value: archive.fingerprint(value), key)
    if digest != ident:
        raise SdkError("The reconstructed public key fingerprint did not match.")
    return key
