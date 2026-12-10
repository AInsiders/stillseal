# StillSeal

StillSeal is an offline encryption and password-vault application for Windows, Linux, and Android.

## Downloads

Installers are published on the [Releases](https://github.com/AInsiders/stillseal/releases) page.

- **Windows:** [StillSeal-Setup.exe](https://github.com/AInsiders/stillseal/releases/latest/download/StillSeal-Setup.exe)
- **Android:** [StillSeal.apk](https://github.com/AInsiders/stillseal/releases/latest/download/StillSeal.apk) — uninstall **Stillseal Rebuilt** first. This build uses a new signer and package `org.stillseal.rebuilt`.
- **Linux:** [Stillseal-Setup](https://github.com/AInsiders/stillseal/releases/latest/download/Stillseal-Setup) graphical installer and [Stillseal-Linux-0.2.1-x86_64.tar.xz](https://github.com/AInsiders/stillseal/releases/latest/download/Stillseal-Linux-0.2.1-x86_64.tar.xz). Needs glibc 2.39 or later and `libseccomp2`. Download both files into the same folder, then run `Stillseal-Setup`.

Version 0.2.2 keeps encryption running in an Android foreground service if you leave the app, and adds the same optional Gutmann shred-after-encrypt toggle on Android file Encrypt. Folder encrypt zips then encrypts; decrypt unzips into the folder you choose on Windows, Linux, and Android. Encrypt, decrypt, zip, unzip, and shred show a progress bar. The toggle is off by default. After the archive is saved and verified, StillSeal overwrites the original when it has a real file path. Desktop still limits overwrite to local magnetic disks; Android warns that copies may remain on flash/SSD but still performs the 35 passes when you confirm.

## Source

Application source is under [`Stillseal-Source-0.2.0/Stillseal`](Stillseal-Source-0.2.0/Stillseal).

## License

StillSeal original code is proprietary. Copyright 2026 AInsiders. All rights reserved.
You may view this public repository. Copying, modification, distribution, sublicensing, or sale is not granted except with written permission. A GitHub fork or clone is not a grant to ship StillSeal or derivatives. See [LICENSE](LICENSE). Third-party components keep their own licenses (see `Stillseal-Source-0.2.0/Stillseal/ui/licenses`).
