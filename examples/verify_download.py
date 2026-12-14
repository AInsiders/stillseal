"""Example: compare a download with its SHA-256 sidecar, without running it."""

import argparse
from hashlib import sha256
from pathlib import Path
import re


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("download", type=Path)
    parser.add_argument("checksum", type=Path)
    args = parser.parse_args()
    try:
        with args.checksum.open("r", encoding="ascii") as stream:
            entry = stream.read(1025)
        match = re.fullmatch(r"([a-fA-F0-9]{64}) [ *]([^\r\n]+)\n?", entry)
        if len(entry) > 1024 or not match or match.group(2) != args.download.name:
            parser.error("Choose the checksum that names this download.")
        digest = sha256()
        with args.download.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
    except (OSError, UnicodeError) as error:
        parser.error(str(error))
    if digest.hexdigest() != match.group(1).lower():
        raise SystemExit("Checksum mismatch. Do not install this file.")
    print("Checksum matches.")


if __name__ == "__main__":
    main()
