# Copyright (c) 2026 A.Insiders Network. All rights reserved.
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
if str(root) not in sys.path:
    sys.path.insert(0, str(root))

from stillseal_sdk.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
