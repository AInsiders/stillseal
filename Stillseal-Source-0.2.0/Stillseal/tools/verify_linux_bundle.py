"""Confirm the Linux archive carries the current desktop UI."""
from __future__ import annotations

import argparse
import hashlib
import tarfile
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    source_bytes = args.source.read_bytes()
    if b"shredOriginal" not in source_bytes:
        raise SystemExit("source ui/app.js is missing shredOriginal")
    if b"wipeVault" not in source_bytes or b"WIPE ME" not in source_bytes:
        raise SystemExit("source ui/app.js is missing Settings wipe")
    if b"setAccent" not in source_bytes:
        raise SystemExit("source ui/app.js is missing accent settings")
    want = hashlib.sha256(source_bytes).hexdigest()
    with tarfile.open(args.archive, "r:xz") as bundle:
        hits = [
            member
            for member in bundle.getmembers()
            if member.isfile() and member.name.replace("\\", "/").endswith("/ui/app.js")
        ]
        if len(hits) != 1:
            raise SystemExit("expected one ui/app.js, found: " + ", ".join(member.name for member in hits))
        got = hashlib.sha256(bundle.extractfile(hits[0]).read()).hexdigest()
        meta = [
            member
            for member in bundle.getmembers()
            if member.isfile() and member.name.replace("\\", "/").endswith("/stillseal.package.json")
        ]
        if len(meta) != 1:
            raise SystemExit("expected authenticated stillseal.package.json in the Linux archive")
    print(hits[0].name)
    print("source_ui_app_js", want)
    print("bundle_ui_app_js", got)
    if got != want:
        raise SystemExit("ui/app.js does not match the source tree")
    print("UI_APP_JS_MATCH")
    print("SHRED_UI_PRESENT")
    print("SETTINGS_UI_PRESENT")


if __name__ == "__main__":
    main()
