# Copyright (c) 2026 A.Insiders Network. All rights reserved.
"""Encrypt a file with the StillSeal SDK and decrypt it again."""

from pathlib import Path
import tempfile

from stillseal_sdk import decrypt, encrypt_file, generate_identity, save_key


def main():
    with tempfile.TemporaryDirectory(prefix="stillseal-sdk-example-") as raw:
        root = Path(raw)
        identity = generate_identity()
        save_key(root / "me.mlapub", identity.public)
        save_key(root / "me.mlapriv", identity.private)
        source = root / "note.txt"
        source.write_text("StillSeal SDK example", encoding="utf-8")
        archive = root / "note.mla"
        encrypt_file(source, archive, recipients=[identity.public], signer=identity.private)
        dest = root / "out"
        dest.mkdir()
        result = decrypt(archive, dest, identity.private, trusted=[identity.public])
        restored = Path(result["path"])
        assert restored.read_text(encoding="utf-8") == "StillSeal SDK example"
        print(identity.fingerprint)
        print(restored)


if __name__ == "__main__":
    main()
