"""Select the vault's recipient keys for one authenticated archive read."""

from collections.abc import Mapping
import re


class DecryptionKeyError(ValueError):
    """A key-selection error suitable for the local interface."""


_FINGERPRINT = re.compile(r"[0-9A-F]{64}")


def select(
    identities: Mapping[str, Mapping[str, str]], private_key_id: str | None
) -> list[bytes]:
    """Called by the unlocked vault under its lock. A choice is never widened."""
    if private_key_id is None:
        return [identity["private"].encode("ascii") for identity in identities.values()]
    if not isinstance(private_key_id, str) or _FINGERPRINT.fullmatch(private_key_id) is None:
        raise DecryptionKeyError("Choose a valid private key or use automatic matching.")
    identity = identities.get(private_key_id)
    if identity is None:
        raise DecryptionKeyError("The selected private key is unavailable. Choose another key.")
    return [identity["private"].encode("ascii")]
