# Copyright (c) 2026 A.Insiders Network. All rights reserved.
"""Command-line interface for the StillSeal SDK."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from . import (
    SdkError,
    __version__,
    decrypt,
    encrypt_file,
    encrypt_folder,
    encrypt_text,
    fingerprint,
    generate_identity,
    load_private,
    load_public,
    qr_parts,
    save_key,
    unarmor,
    verify,
)


def _recipients(paths):
    if not paths:
        raise SdkError("Provide at least one --recipient public key.")
    return [load_public(path) for path in paths]


def _trusted(paths):
    if not paths:
        raise SdkError("Provide at least one --trust public key.")
    return [load_public(path) for path in paths]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="stillseal-sdk",
        description="Encrypt and decrypt StillSeal archives. Same format as the StillSeal app.",
        epilog="Copyright (c) 2026 A.Insiders Network. All rights reserved.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"stillseal-sdk {__version__}\nCopyright (c) 2026 A.Insiders Network. All rights reserved.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="Create a StillSeal identity key pair")
    gen.add_argument("--public", required=True, type=Path, help="Public key output path")
    gen.add_argument("--private", required=True, type=Path, help="Private key output path")

    fp = sub.add_parser("fingerprint", help="Print the SHA-256 fingerprint of a public key")
    fp.add_argument("key", type=Path)

    qr = sub.add_parser("qr", help="Print Stillseal-Public QR parts for a public key")
    qr.add_argument("key", type=Path)

    enc = sub.add_parser("encrypt", help="Encrypt text, a file, or a folder")
    kind = enc.add_mutually_exclusive_group(required=True)
    kind.add_argument("--text", help="Plaintext to encrypt (writes an armored message)")
    kind.add_argument("--file", type=Path, help="File to encrypt")
    kind.add_argument("--folder", type=Path, help="Folder to zip then encrypt")
    enc.add_argument("--recipient", action="append", default=[], help="Recipient public key file (repeatable)")
    enc.add_argument("--signer", type=Path, help="Optional sender private key")
    enc.add_argument("--output", "-o", type=Path, required=True, help="Archive or armored-text path")

    dec = sub.add_parser("decrypt", help="Decrypt an archive or armored message")
    dec.add_argument("--input", "-i", required=True, type=Path)
    dec.add_argument("--output", "-o", type=Path, help="Destination folder for file and folder archives")
    dec.add_argument("--private", required=True, type=Path, help="Recipient private key")
    dec.add_argument("--trust", action="append", default=[], help="Trusted sender public key (repeatable)")
    dec.add_argument("--armored", action="store_true", help="Treat --input as an armored text message")

    ver = sub.add_parser("verify", help="Prove an archive decrypts without writing files")
    ver.add_argument("--input", "-i", required=True, type=Path)
    ver.add_argument("--private", required=True, type=Path)
    ver.add_argument("--trust", action="append", default=[])

    args = parser.parse_args(argv)
    try:
        if args.command == "generate":
            identity = generate_identity()
            save_key(args.public, identity.public)
            save_key(args.private, identity.private)
            print(identity.fingerprint)
            return 0
        if args.command == "fingerprint":
            print(fingerprint(load_public(args.key)))
            return 0
        if args.command == "qr":
            for part in qr_parts(load_public(args.key)):
                print(part)
            return 0
        if args.command == "encrypt":
            recipients = _recipients(args.recipient)
            signer = load_private(args.signer) if args.signer else None
            if args.text is not None:
                encrypt_text(args.text, recipients, signer=signer, destination=args.output)
            elif args.file is not None:
                encrypt_file(args.file, args.output, recipients, signer=signer)
            else:
                encrypt_folder(args.folder, args.output, recipients, signer=signer)
            print(args.output)
            return 0
        private = load_private(args.private)
        trusted = _trusted(args.trust)
        if args.command == "decrypt":
            source = unarmor(args.input.read_text(encoding="utf-8")) if args.armored else args.input
            result = decrypt(source, args.output, private, trusted)
            if "text" in result:
                if args.output is not None:
                    args.output.write_text(result["text"], encoding="utf-8")
                else:
                    sys.stdout.write(result["text"])
            else:
                print(result["path"])
            return 0
        signer = verify(args.input, private, trusted)
        print(signer or "unsigned")
        return 0
    except SdkError as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
