# StillSeal

StillSeal is an offline encryption and password-vault application for Windows, Linux, and Android.

## Downloads

Installers are published on the [Releases](https://github.com/AInsiders/stillseal/releases) page.

- **Windows:** [stillseal_windows.exe](https://github.com/AInsiders/stillseal/releases/latest/download/stillseal_windows.exe)
- **Android:** [stillseal_android.apk](https://github.com/AInsiders/stillseal/releases/latest/download/stillseal_android.apk) — package `org.stillseal.rebuilt`. Uninstall first only if a different signer is already installed; the build never uninstalls the app for you.
- **Linux:** [stillseal_linux](https://github.com/AInsiders/stillseal/releases/latest/download/stillseal_linux) graphical installer and [stillseal_linux.tar.xz](https://github.com/AInsiders/stillseal/releases/latest/download/stillseal_linux.tar.xz). Needs glibc 2.39 or later and `libseccomp2`. Download both files into the same folder, then run `stillseal_linux`.

Version 0.2.4 keeps the Settings screen (accent color and typed `WIPE ME` wipe of the local vault/database file) and fixes installer, wipe, shred, folder-zip staging, and Android Studio install safety. Folder zip-then-encrypt, Gutmann shred-after-encrypt, and in-app progress bars remain.

## Source

Application source is under [`Stillseal-Source-0.2.0/Stillseal`](Stillseal-Source-0.2.0/Stillseal).

## License

StillSeal original code is proprietary. Copyright 2026 AInsiders. All rights reserved.
You may view this public repository. Copying, modification, distribution, sublicensing, or sale is not granted except with written permission. A GitHub fork or clone is not a grant to ship StillSeal or derivatives. See [LICENSE](LICENSE). Third-party components keep their own licenses (see `Stillseal-Source-0.2.0/Stillseal/ui/licenses`).
