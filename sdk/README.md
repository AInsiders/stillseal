# StillSeal SDK 1.0

Python API and CLI for StillSeal archives. It uses the same `stillseal-engine` binary and the same payload format as the StillSeal app. Archives created here decrypt in the app, and archives created in the app decrypt here.

The SDK does **not** open a vault, show UI, or store identities. Keep private keys in files you control.

This package is an extra developer surface. It does not replace the Windows, Linux, or Android apps.

## Install

Extract `stillseal_sdk.zip` from [Releases](https://github.com/AInsiders/stillseal/releases). The zip includes:

- `stillseal_sdk/` — public API and CLI
- `stillseal/archive.py` — the same archive format as the app
- `bin/stillseal-engine.exe` — Windows engine
- `bin/stillseal-engine` — Linux engine

From the extracted folder:

```sh
python -m stillseal_sdk generate --public alice.mlapub --private alice.mlapriv
python -m stillseal_sdk encrypt --file secret.pdf --recipient alice.mlapub --output secret.mla
python -m stillseal_sdk decrypt --input secret.mla --output restored --private alice.mlapriv --trust alice.mlapub
```

Optional: `pip install .` then `stillseal-sdk`. If the engine is not next to the package, set `STILLSEAL_ENGINE` to the engine binary.

Requires Python 3.11 or later. No extra pip packages. On Linux, `chmod +x bin/stillseal-engine` if the extracted binary is not executable.

## Python

```python
from pathlib import Path
from stillseal_sdk import generate_identity, encrypt_file, decrypt, save_key

alice = generate_identity()
save_key("alice.mlapub", alice.public)
save_key("alice.mlapriv", alice.private)

encrypt_file("secret.pdf", "secret.mla", recipients=[alice.public], signer=alice.private)
result = decrypt("secret.mla", Path("restored"), alice.private, trusted=[alice.public])
```

Public-key QR parts use the app’s `STILLSEAL-PUBLIC/2/...` strings (`qr_parts` / `qr_read`). Older `Stillseal-Public/1/...` parts still read. The number of parts follows the key. Folder encryption is not available; encrypt text or a file.

## License

**Copyright (c) 2026 A.Insiders Network. All rights reserved.**

The StillSeal SDK is proprietary. See [LICENSE](LICENSE). Viewing, cloning, forking, or downloading this package is not permission to copy, modify, distribute, sublicense, sell, or use it in another product except with written permission from A.Insiders Network.
