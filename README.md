# StillSeal

StillSeal is an offline encryption and password-vault application for Windows, Linux, and Android.

## Downloads

Installers are published on the [Releases](https://github.com/AInsiders/stillseal/releases) page.

- **Windows:** [StillSeal-Setup.exe](https://github.com/AInsiders/stillseal/releases/latest/download/StillSeal-Setup.exe)
- **Android:** [StillSeal.apk](https://github.com/AInsiders/stillseal/releases/latest/download/StillSeal.apk) — uninstall **Stillseal Rebuilt** first. This build uses a new signer and package `org.stillseal.rebuilt`.
- **Linux:** [Stillseal-Setup](https://github.com/AInsiders/stillseal/releases/latest/download/Stillseal-Setup) graphical installer and [Stillseal-Linux-0.2.3-x86_64.tar.xz](https://github.com/AInsiders/stillseal/releases/latest/download/Stillseal-Linux-0.2.3-x86_64.tar.xz). Needs glibc 2.39 or later and `libseccomp2`. Download both files into the same folder, then run `Stillseal-Setup`.

Version 0.2.3 adds a Settings screen on Windows, Linux, and Android: choose an accent color (saved inside the encrypted key backup) and wipe the local vault after typing `WIPE ME`. Folder zip-then-encrypt, Gutmann shred-after-encrypt, and in-app progress bars remain from 0.2.2.

## Source

Application source is under [`Stillseal-Source-0.2.0/Stillseal`](Stillseal-Source-0.2.0/Stillseal).

## License

StillSeal original code is proprietary. Copyright 2026 AInsiders. All rights reserved.
You may view this public repository. Copying, modification, distribution, sublicensing, or sale is not granted except with written permission. A GitHub fork or clone is not a grant to ship StillSeal or derivatives. See [LICENSE](LICENSE). Third-party components keep their own licenses (see `Stillseal-Source-0.2.0/Stillseal/ui/licenses`).
