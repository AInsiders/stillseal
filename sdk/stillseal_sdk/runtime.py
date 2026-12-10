# Copyright (c) 2026 A.Insiders Network. All rights reserved.
"""Locate stillseal-engine without changing the app or the archive format."""

from __future__ import annotations

import os
from pathlib import Path
import shutil

from .errors import SdkError

_ENGINE_NAME = "stillseal-engine.exe" if os.name == "nt" else "stillseal-engine"


def bind():
    """Import stillseal.archive and point it at a local stillseal-engine binary."""
    try:
        from stillseal import archive
    except ImportError as error:
        raise SdkError(
            "The StillSeal archive module is missing. Extract the published SDK "
            "or add the StillSeal source tree to PYTHONPATH."
        ) from error

    env = os.environ.get("STILLSEAL_ENGINE")
    if env:
        path = Path(env)
        if not path.is_file():
            raise SdkError(f"STILLSEAL_ENGINE is not a file: {path}")
        archive.ENGINE = path
        return archive

    name = _ENGINE_NAME
    here = Path(__file__).resolve()
    candidates = [
        here.parent / "bin" / name,
        here.parents[1] / "bin" / name,
        Path(archive.ENGINE),
    ]
    found = shutil.which(name)
    if found:
        candidates.append(Path(found))
    for path in candidates:
        if path.is_file():
            archive.ENGINE = path
            return archive
    raise SdkError(
        "stillseal-engine was not found. Set STILLSEAL_ENGINE to the engine "
        "binary, or use the published SDK zip that includes bin/."
    )


def call(operation, *args, **kwargs):
    archive = bind()
    try:
        return operation(archive, *args, **kwargs)
    except archive.ArchiveError as error:
        raise SdkError(str(error)) from error
